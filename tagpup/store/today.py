"""What On This Day asks of the database (docs/plans/on-this-day.md, cut 2): the photos of a window of month-days across
the years -- a DAY source, tagpup.store.library_view.day_window's clause -- each with what its card is chosen by, and the
few counts the fallback reads when a window holds nothing.

`picks` is two statements over the window's clause (one `taken` range a year, sought in idx_photos_taken): the photos'
id, `taken`, kind, picture size, file time, title and rating, and their faces that are not excluded (idx_faces_photo_id,
`+f.excluded` so that the plan keeps it), never a BLOB. The caller holds them in one read transaction (db.begin) with
whatever else it reads, so picks and faces agree while the indexer writes (services.today). Measured read-only on
photo_index (2026-12-07, warm): Jun 14 130 photos and 447 faces about 2 ms, the week of Dec 30 1,837 and 4,105 about
17 ms, June 5,919 and 19,338 about 60 ms.

`people` is the people of the picks a reply shows (#3977): one statement over their ids in photo_people's primary key
(photo_id, position), each photo's person nodes in the order its people list them, so the export says the names the
reply carried and asks nothing per photo.

What the owner hid from Today (cut 4, library_view.Hidden, the last part of the DAY source's value) is the window's own
clause (library_view.day_window): the photos by id, every photo whose `photo_people` names a hidden person
(idx_photo_people_tag, group photos too), the month-days of `taken`; so the Library grid of the window leaves them out too.
"""
import collections
import json

from tagpup.store import library_view
from tagpup.store import roots as store_roots

#: One photo of a window: `title` its first caption (library_view.caption_sql), None for none; `rating` its stars, 0 for
#: none; `faces` how many faces not excluded it holds and `box` the largest of them ([x1, y1, x2, y2] in the frame of
#: `width` x `height`, as detection records it) or None.
Pick = collections.namedtuple("Pick", "id path taken kind width height mtime title rating faces box")

#: A photo's stars as its read recorded them (core.fields.METADATA_FIELDS): XMP:Rating, else EXIF:Rating, else 0. Every
#: one photo_index holds is an integer, 0 to 5 (55,695 of 60,390 rows hold one; 1,862 a star or more; 2026-12-07).
RATING = ("COALESCE(json_extract(p.raw_metadata, '$.\"XMP:Rating\"'), "
          "json_extract(p.raw_metadata, '$.\"EXIF:Rating\"'), 0)")


def _area(box):
    """The pixels a box covers, then the box itself: the largest face, ties told apart by where they are."""
    x1, y1, x2, y2 = box
    return (x2 - x1) * (y2 - y1), box


def picks(conn, source, among=None):
    """[Pick] of every photo of the DAY window `source` (library_view.DAY), in no order; [] when none of its years holds a
    photo. The batch-dated 1sts and what the source's Hidden hides are left out: it is the window's own clause. `among`, a
    source of the kinds a search holds (a cloud item's: a tag alone, a person), keeps the photos it holds too: the clause
    the grid of the search of both ANDs (library_view.member_where), so a card counts what its grid opens."""
    found = library_view.day_window(conn, source.value)
    if found is None:
        return []
    return _picks_of(conn, *found, among)


def in_folders(conn, folder_ids, among=None):
    """{folder id: [Pick]} of every photo the folders `folder_ids` hold directly, dated or not, in no order (Recent's folders,
    each one's picks chosen as Today chooses a card's: services.today.best): photo_folder's index on folder_id, then the
    photos by key, and their faces as `picks` reads them. `among` keeps the photos holding it, as `picks`'s does."""
    if not folder_ids:
        return {}
    marks = ", ".join("?" * len(folder_ids))
    found = collections.defaultdict(list)
    held = dict(conn.execute("SELECT photo_id, folder_id FROM photo_folder WHERE folder_id IN (%s)" % marks, tuple(folder_ids)))
    for pick in _picks_of(conn, "p.id IN (SELECT photo_id FROM photo_folder WHERE folder_id IN (%s))" % marks,
                          tuple(folder_ids), among):
        found[held[pick.id]].append(pick)
    return dict(found)


def _picks_of(conn, where, params, among):
    """[Pick] of the photos of `where` (SQL over `photos p`), less a viewer's withheld ones and kept to `among`'s."""
    extra, withheld = library_view.withheld_where(conn)   # a viewer's connection: the hidden tag's photos left out
    where, params = where + extra, tuple(params) + withheld
    if among is not None:
        narrowed = library_view.member_where(conn, among)
        if narrowed is None:
            return []
        where, params = "(%s) AND %s" % (where, narrowed[0]), tuple(params) + tuple(narrowed[1])
    faces = {}
    for photo_id, box in conn.execute(
            "SELECT f.photo_id, f.box FROM faces f WHERE f.photo_id IN (SELECT p.id FROM photos p WHERE %s)"
            " AND +f.excluded = 0" % where, params):
        box = json.loads(box)
        count, largest = faces.get(photo_id, (0, None))
        faces[photo_id] = (count + 1, box if largest is None else max(largest, box, key=_area))
    rows = conn.execute("SELECT p.id, p.path, p.taken, p.kind, p.width, p.height, p.mtime, %s, %s FROM photos p WHERE %s"
                        % (library_view.caption_sql("p.captions"), RATING, where), params).fetchall()
    # The path as this machine has it (a root placed by its map), what /api/photo-file reads the hero by.
    return [Pick(*row, *faces.get(row[0], (0, None))) for row in store_roots.natives(conn, rows, 1)]


def held(conn, ids):
    """{id: (kind, mtime)} of the photos of `ids` the library holds: a photo deleted since it was hidden is left out. By
    the primary key, one statement."""
    ids = sorted(set(ids))
    return {photo_id: (kind, mtime) for photo_id, kind, mtime in conn.execute(
        "SELECT id, kind, mtime FROM photos WHERE id IN (%s)" % ", ".join("?" * len(ids)), ids)}


def people(conn, ids):
    """{photo id: [person node id]} of the photos of `ids` that hold anyone, each photo's in the order its photo_people
    lists them (`position`): one statement, by photo_people's primary key (photo_id, position). A row is a person by its
    `tag_id` (person_ids.Directory reads the name), as library_view.tally counts them."""
    held = collections.defaultdict(list)
    ids = sorted(set(ids))
    for photo_id, tag_id in conn.execute(
            "SELECT photo_id, tag_id FROM photo_people WHERE photo_id IN (%s) AND tag_id IS NOT NULL"
            " ORDER BY photo_id, position" % ", ".join("?" * len(ids)), ids):
        held[photo_id].append(tag_id)
    return dict(held)


def first_year(conn):
    """The first plausible year a photo of the library is of (library_view.FIRST_PLAUSIBLE_YEAR), or None when no photo is
    dated: idx_photos_year walked from its first plausible year, stopped at the first photo. On a viewer's connection, of the
    photos it is shown (library_view.withheld_where), so the window Today offers a viewer starts at a year holding one."""
    extra, withheld = library_view.withheld_where(conn, "id")
    found = conn.execute("SELECT year FROM photos WHERE year >= ?%s ORDER BY year LIMIT 1" % extra,
                         (library_view.FIRST_PLAUSIBLE_YEAR,) + withheld).fetchone()
    return found[0] if found else None


def month_days(conn, first, last):
    """The month-days ("MM-DD") the photos of the years `first` to `last` were taken on, as a set: a range of
    idx_photos_year, which holds `taken`. What the fallback looks for the nearest of when a window holds nothing. On a
    viewer's connection, of the photos it is shown (library_view.withheld_where)."""
    extra, withheld = library_view.withheld_where(conn, "id")
    return {"%s-%s" % (taken[:2], taken[3:]) for (taken,) in conn.execute(
        "SELECT DISTINCT substr(taken, 6, 5) FROM photos WHERE year BETWEEN ? AND ? AND taken IS NOT NULL" + extra,
        (first, last) + withheld)}


def busiest(conn, first, last, count):
    """The `count` dates ("YYYY-MM-DD") of the years `first` to `last` holding the most photos -- clips not counted --, the
    busiest first (ties by date): a range of idx_photos_year, grouped. What a library with no photo of a past year shows in
    turn. On a viewer's connection, counted of the photos it is shown (library_view.withheld_where)."""
    extra, withheld = library_view.withheld_where(conn, "id")
    return ["%s-%s-%s" % (day[:4], day[5:7], day[8:10]) for (day, _held) in conn.execute(
        "SELECT substr(taken, 1, 10) AS day, COUNT(*) AS held FROM photos WHERE year BETWEEN ? AND ? AND taken IS NOT NULL"
        " AND kind = ?%s GROUP BY day ORDER BY held DESC, day LIMIT ?" % extra,
        (first, last, library_view.PHOTO) + withheld + (count,))]
