"""What the library views ask of the database (docs/ARCHITECTURE.md, phase 9a-2): which photos a source
holds, in what order, and the counts the navigator shows.

A SOURCE says which photos: all of them; a folder -- by its path, never an id -- and, when asked, its
subfolders; a keyword and everything under it, or its node alone (`keyword_only`); a person; a year; the
photos of a year whose date names no month of it (`year_other`); a month; the photos with no keyword (`untagged`); a
window of month-days across a span of years (`day`: On This Day, docs/plans/on-this-day.md); or
ANY OF a list of those (a
union: the rows a person selected in the navigator, phase 9 #672 -- one statement, a photo in two of
them once); or a SEARCH (phase 9e): the photos in ALL OF a list of sources, ANY OF another and NONE OF a third, and
-- once the library has its word index -- matching the words typed, again one statement. Every source is ordered by when the photo was taken and then by id, those with no date at
the end (by id), unless another order is asked (ORDERS: Date Taken, file name, caption or file size, either way).

`taken` is the text ExifTool gave ("2024:06:01 10:00:00", with a zone after it in a few), which sorts as
the time does; a few rows hold a date written with dashes, which sort apart from the rest and are paged
all the same. The plans are SEARCHes, never a SCAN of photos, on a library of photo_index's scale
(tests/test_library_view_plans.py): `idx_photos_taken` and `idx_photos_year` (migration 20) for the whole
library, a year and a month; the path index for a folder and its subfolders; `photo_folder` for a folder
alone; `photo_tags` through the tag tree's unique index for a keyword; `photo_people`'s tag index
(`idx_photo_people_tag`) for a person. A source whose photos are not in date order in an index is sorted -- a folder of 20,000 photos is
7 ms.

Reads only. Every function does nothing useful on a library that has not had migrations 19 and 20 (`ready`
says so); the service answers that in a sentence.

A viewer's connection (`withhold`: a viewer at the remote door, docs/plans/logins-roles-and-public-access.md, "The hidden
tag") leaves out the photos carrying the library's hidden tag or a tag under it, those naming a person filed there, and
the rows never read (whose files may carry it), from every list, count and row read here: the one place it is enforced.
"""
import collections
import itertools
import time

from tagpup.core import paths, vocabulary
from tagpup.store import db, derived, person_ids, search_index
from tagpup.store import roots as store_roots
from tagpup.store.people import PEOPLE_JSON
from tagpup.core.vocabulary import Ref

#: The kinds of source (Source.kind).
ALL, FOLDER, KEYWORD, PERSON, YEAR, MONTH = "all", "folder", "keyword", "person", "year", "month"
#: What one row of the navigator holds of its own, apart from the rows under it (phase 9, #672): a keyword's node without
#: the nodes under it, and the photos of a year whose date names no month of it (the "Other" row under the year).
KEYWORD_ONLY, YEAR_OTHER = "keyword_only", "year_other"
#: A union: the photos of any of a list of the sources above (Source.value is a tuple of them, none of them a union).
#: Phase 9e's search extends it: its `any_of` is this list (docs/ARCHITECTURE.md, phase 9 review, #672).
ANY_OF = "any_of"
#: A search (phase 9e): Source.value is a Search. Its lists hold sources of the kinds a union may hold, and its `all_of` a
#: union too (the navigator's selection, "within" which the search looks: docs/ARCHITECTURE.md, phase 9e-1).
SEARCH = "search"
#: The photos with no keyword (#2837): no row of photo_tags, as the owner rules it. A photo naming only a person is
#: tagged -- the person is a node of the tag tree, and the photo's row for it is in photo_tags --, so is one whose keyword
#: is a branch. Valueless, as ALL is.
UNTAGGED = "untagged"
#: A window of the year across the years (On This Day, docs/plans/on-this-day.md): Source.value is (md_from, md_to,
#: first_year, last_year), the month-days "MM-DD" both in, and the years both in. A window whose md_from is after its md_to
#: wraps the year end: Dec 27..Jan 2 of a year is its December and the next year's January (day_window).
DAY = "day"
#: A gathering's view (docs/plans/gather-redesign.md, V1): Source.value is the gathering's id. Its candidates are the gather
#: file's, not the library's: no Scope reads it here; tagpup.services.library_view answers it from the gather file, and it is
#: shown alone, never a member of a union or a search.
GATHERING = "gathering"
KINDS = (ALL, FOLDER, KEYWORD, PERSON, YEAR, MONTH, KEYWORD_ONLY, YEAR_OTHER, UNTAGGED, DAY, ANY_OF, SEARCH, GATHERING)
#: The kinds a union may hold.
MEMBER_KINDS = (ALL, FOLDER, KEYWORD, PERSON, YEAR, MONTH, KEYWORD_ONLY, YEAR_OTHER, UNTAGGED, DAY)
#: The kinds whose photos are a range of another index of photos (Scope.ranged): a union of only these is one too.
RANGED = (YEAR, MONTH, YEAR_OTHER, DAY)

#: Where a viewer's connection keeps what it withholds (withhold): the node ids of the hidden tag and of every node under it.
_WITHHELD = "tagpup_withheld"


def withhold(conn, tag):
    """`conn`, made a viewer's: every list, count and row this module reads through it leaves out the photos carrying the
    tag `tag` names, or naming a person whose node is one of those below (_withheld_photos) -- the library's hidden tag (services.settings HIDDEN_TAG), a full path found as a keyword source finds
    one (_Reads.tag: exactly, else without case) -- or a tag under it (derived.under: a range of the tree's tag index, never
    LIKE). The nodes are read now, on the request's own connection, so a photo tagged meanwhile is left out of the next
    request. A library with no such node is marked with none, its rows never read left out all the same. No `tag` marks
    nothing: the connection is anyone's."""
    if tag:
        sql, params = derived.under(_Reads(conn).tag(tag))
        setattr(conn, _WITHHELD, tuple(sorted(node_id for (node_id,) in conn.execute(sql, params))))
    return conn


def withheld_nodes(conn):
    """The tag-tree nodes a viewer's connection withholds (withhold): the hidden tag's and every node under it, a person
    among them no one to name to the viewer. An empty set on any other."""
    return frozenset(getattr(conn, _WITHHELD, ()))


#: The rows never read of `photos` (photos.ensure_row: the path alone, mtime NULL until the index reads the file), which a
#: viewer is not shown while their files may carry the hidden tag. Such a row has no Date Taken but a clip's, dated by its
#: name (dates.date_taken): two arms, idx_photos_taken's NULLs and idx_photos_clips, never a scan of photos (7 ms on the
#: largest library, 2,933 clips; a scan was 130 ms).
UNREAD = ("SELECT id FROM photos WHERE taken IS NULL AND mtime IS NULL"
          " UNION ALL SELECT id FROM photos WHERE kind = 'video' AND mtime IS NULL")


def _withheld_photos(conn, among=()):
    """(SQL selecting the ids of the photos a viewer's connection withholds -- of `among` alone, when given --, params), or
    None on any other connection: the photos carrying a withheld node (photo_tags) and those naming a person whose node is
    one (photo_people: a face named, its file keyworded or not), each one seek of its table's tag index for each node; and
    the rows never read (UNREAD; of `among`, each by its key)."""
    nodes = getattr(conn, _WITHHELD, None)
    if nodes is None:
        return None
    within, ids = (" AND photo_id IN (%s)" % _marks(among), tuple(among)) if among else ("", ())
    arms = ["SELECT photo_id FROM %s WHERE tag_id IN (%s)%s" % (table, _marks(nodes), within)
            for table in ("photo_tags", "photo_people")] if nodes else []
    params = (nodes + ids) * 2 if nodes else ()
    if among:
        arms.append("SELECT id FROM photos WHERE id IN (%s) AND mtime IS NULL" % _marks(among))
        params += ids
    else:
        arms.append(UNREAD)
    return " UNION ALL ".join(arms), params


def withheld_where(conn, column="p.id"):
    """(" AND `column` NOT IN (the photos withheld)", params) on a viewer's connection (withhold), ("", ())
    on any other: what a list of photos ANDs to its where. The photos (_withheld_photos) are made once a statement (an
    uncorrelated IN), never a scan of photos."""
    withheld = _withheld_photos(conn)
    if withheld is None:
        return "", ()
    return " AND %s NOT IN (%s)" % (column, withheld[0]), withheld[1]


def withheld_among(conn, photo_ids):
    """The ids of `photo_ids` a viewer's connection withholds (withhold), read in batches of CHUNK however many are
    asked (a collection holds up to 20,000). set(), with nothing read, on any other."""
    ids, found = sorted(set(photo_ids)), set()
    if getattr(conn, _WITHHELD, None) is None:
        return found
    for start in range(0, len(ids), CHUNK):
        found.update(photo_id for (photo_id,) in conn.execute(*_withheld_photos(conn, ids[start:start + CHUNK])))
    return found


def withheld_tags(conn, tags):
    """The tags of `tags` (full paths, as the tree or a photo spells them) a viewer's connection withholds (withhold): each
    that names one of its nodes -- the hidden tag or a tag under it -- found as a photo's keyword is (derived.Tree: exactly,
    else without case), so a list of names leaves out what the grid leaves out. set(), with nothing read, on any other."""
    nodes = set(getattr(conn, _WITHHELD, ()))
    if not nodes:
        return set()
    tree = derived.Tree.read(conn)
    return {tag for tag in tags if isinstance(tag, str) and tree.find(tag) in nodes}


def withheld_under(conn, tag):
    """How many photos a viewer's connection withholds (withhold) carry the tag `tag` names (found as withhold finds the
    hidden tag) or a tag under it, or name a person whose node is one of those (photo_people: a face named, its file
    keyworded or not): those a rewrite or a delete of `tag`'s branch would leave under no node of the hidden tag, so they are
    shown to a viewer (services.tags refuses it). 0, with nothing read, on any other connection; else a range of the tree's
    tag index and one seek of each table's tag index for each node the two branches share."""
    nodes = set(getattr(conn, _WITHHELD, ()))
    if not nodes:
        return 0
    sql, params = derived.under(_Reads(conn).tag(tag))
    return _carrying(conn, nodes.intersection(node_id for (node_id,) in conn.execute(sql, params)))


def hides(conn, tag):
    """How many photos the tag `tag` would hide from a viewer as the library's hidden tag (withhold): those carrying it or a
    tag under it, or naming a person whose node is one of those. None when the tree holds no node `tag` names (found as
    withhold finds it), so it hides nothing. Reads `conn` without making it a viewer's."""
    sql, params = derived.under(_Reads(conn).tag(tag))
    nodes = {node_id for (node_id,) in conn.execute(sql, params)}
    return _carrying(conn, nodes) if nodes else None


def _carrying(conn, nodes):
    """How many photos carry one of the tag-tree nodes `nodes` (photo_tags) or name a person who is one (photo_people)."""
    shared = sorted(nodes)
    if not shared:
        return 0
    return conn.execute("SELECT COUNT(*) FROM (SELECT photo_id FROM photo_tags WHERE tag_id IN (%s)"
                        " UNION SELECT photo_id FROM photo_people WHERE tag_id IN (%s))" % (_marks(shared), _marks(shared)),
                        shared * 2).fetchone()[0]


def withheld_faces(conn, face_ids):
    """The ids of `face_ids` on a photo a viewer's connection withholds (withhold): what a list of faces leaves out, as
    each one's crop answers 404 (withholds). set(), with nothing read, on any other. A chunk of the faces' primary key at a
    time, their BLOBs unread: `+photo_id` keeps the planner off idx_faces_photo_id, which it otherwise walks for every
    withheld photo against the chunk (2.5 s a chunk of 500 on the largest library, a hidden branch of 44,573 photos;
    16 ms by the key)."""
    withheld, ids = _withheld_photos(conn), sorted({int(face_id) for face_id in face_ids})
    found = set()
    for start in range(0, len(ids) if withheld else 0, derived.CHUNK):
        chunk = tuple(ids[start:start + derived.CHUNK])
        found.update(face_id for (face_id,) in conn.execute(
            "SELECT id FROM faces WHERE id IN (%s) AND +photo_id IN (%s)" % (_marks(chunk), withheld[0]),
            chunk + withheld[1]))
    return found


def withholds(conn, tag, photo_id=None, face_id=None):
    """Is photo `photo_id` -- or the photo face `face_id` is on -- one a viewer not shown the photos of `tag` is not shown
    (withhold, which marks `conn`)? What its file, thumbnail, clip or crop answers 404 for, as an id the library has no
    photo or face of. False, with nothing read, for no tag. A face is one seek of its primary key, its BLOBs unread."""
    if not tag:
        return False
    if face_id is not None:
        row = conn.execute("SELECT photo_id FROM faces WHERE id = ?", (face_id,)).fetchone()
        photo_id = row[0] if row else None
    return photo_id is not None and photo_id in withheld_among(withhold(conn, tag), [photo_id])


def _seen(conn, scope):
    """`scope` less the photos a viewer's connection withholds, counted over the same rows (as _of_kind counts); `scope`
    itself, its SQL unchanged, on any other connection."""
    extra, params = withheld_where(conn)
    if scope is None or not extra:
        return scope
    where, params = "(%s)%s" % (scope.where, extra), tuple(scope.params) + params
    return scope._replace(where=where, params=params, count=("SELECT COUNT(*) FROM %s WHERE %s" % (scope.from_, where), params))


#: The where of UNTAGGED over `photos p`: one seek of photo_tags's primary key (photo_id, tag_id) for each photo, so a
#: list walks idx_photos_taken or the name index and a count scans a covering index of photos; never a BLOB.
UNTAGGED_WHERE = "NOT EXISTS (SELECT 1 FROM photo_tags pt WHERE pt.photo_id = p.id)"

#: A source: its kind, its value -- a folder's path (native), a keyword's tag as the tree spells it, a person's
#: name, a year as an integer, a month as "YYYY-MM", a union's tuple of Sources; None for all --, for a folder,
#: whether its subfolders are in, and `only`: the one kind of its photos it holds (PHOTO or VIDEO, the view's Photos / Videos
#: filter), None for both. Only the source a view or a selection names carries `only`, never a member of a union or a search.
Source = collections.namedtuple("Source", "kind value recursive only", defaults=(None, False, None))

#: What a search asks (Source.value of a SEARCH): the photos in every source of `all_of` (each a member kind or a union),
#: in at least one of `any_of` (none: no such condition), in none of `none_of`, and -- `words`, text, "" for none --
#: matching every word typed. Tuples, so a Source holding one is hashable as a union's members are.
Search = collections.namedtuple("Search", "all_of any_of none_of words", defaults=((), (), (), ""))


#: The orders a source is read in (phase 9, #671, #714): by Date Taken -- the photos with none AFTER the dated ones in both
#: directions, by id in the order's direction --, by file name, or by caption -- the photos with none after the captioned
#: ones in both directions, as the undated are --, the names and captions without case (NOCASE, as the indexes hold
#: them), either way --, or by file size in bytes (`photos.size`, the file as last read: the owner, 2026-11-12, to find the
#: largest clips), either way, a photo whose size was never read after those whose size was; ties broken by id, in the
#: order's direction.
TAKEN, TAKEN_DESC, NAME, NAME_DESC, CAPTION, CAPTION_DESC, SIZE, SIZE_DESC = (
    "taken", "taken-desc", "name", "name-desc", "caption", "caption-desc", "size", "size-desc")
ORDERS = (TAKEN, TAKEN_DESC, NAME, NAME_DESC, CAPTION, CAPTION_DESC, SIZE, SIZE_DESC)
#: The orders read last first.
DESCENDING = (TAKEN_DESC, NAME_DESC, CAPTION_DESC, SIZE_DESC)

#: The index migration 22 makes: the photos by file name, without case, then id.
NAME_INDEX = "idx_photos_name"
#: The index migration 23 makes: the photos by caption (caption_sql), without case, then id.
CAPTION_INDEX = "idx_photos_caption"
#: The characters of a caption an order by caption compares: two captions alike in their first CAPTION_KEY are in the
#: order of their ids. It bounds what a page token holds (the longest caption of photo_index is 616 characters).
CAPTION_KEY = 200


def name_sql(column="path"):
    """The file name of the path in `column`, in SQL: what follows its last separator ("/" in a row under a root, the
    machine's own in a native one). Built-in, deterministic functions only, so that it can be indexed (NAME_INDEX); a
    query names it with the same text, its column qualified as it likes, for SQLite to use the index."""
    return ("substr(%s, length(rtrim(%s, replace(replace(%s, '/', ''), char(92), ''))) + 1)"
            % (column, column, column))


def caption_sql(column="captions"):
    """The caption an order by caption reads of the captions JSON in `column`, in SQL: the first of the list (the one the
    page shows, tagpup.core.fields.extract_captions), its first CAPTION_KEY characters, NULL for a photo with none (an empty
    list, an empty text). Text that is not JSON is NULL too, never an error -- an index of an expression that raised would
    refuse the write of that row. Built-in, deterministic functions only, so that it can be indexed (CAPTION_INDEX), as
    name_sql is: nothing writes the index but SQLite and no writer of a caption has to know of it."""
    return ("NULLIF(substr(CASE WHEN json_valid(%s) THEN json_extract(%s, '$[0]') END, 1, %d), '')"
            % (column, column, CAPTION_KEY))


#: Ids read in one statement.
CHUNK = 500

#: A clip: the `photos.kind` of a video (migration 37); every other row is a photo, of kind PHOTO (never NULL).
VIDEO = "video"
PHOTO = "photo"

# ---- A source's photos -----------------------------------------------------------------------

def month_range(month):
    """(low, high) of the `taken` texts of month "YYYY-MM": "YYYY:MM" up to "YYYY:MM;", the character after the
    ":" that follows, so that every "YYYY:MM:DD ..." is in it and "YYYY:MM" alone, and nothing of the next month."""
    year, _sep, number = month.partition("-")
    low = "%s:%s" % (year, number)
    return low, low + chr(ord(":") + 1)


def month_of(taken):
    """The month "YYYY-MM" a Date Taken text names ("2019:06:14 10:00:00" -> "2019-06"; its first seven characters are
    enough), as month_range reads one: None for a text naming none (a date written with dashes, a month 00 or 13, no date).
    The one reading of a `taken` text's month: the navigator's months (date_counts) and the date strip's (month_runs)."""
    if taken is None or len(taken) < 7 or not taken[:7].isascii() or taken[4] != ":" or not taken[:4].isdigit() \
            or not taken[5:7].isdigit() or not 1 <= int(taken[5:7]) <= 12:
        return None
    return "%s-%s" % (taken[:4], taken[5:7])


def month_runs(rows):
    """[{"month": "YYYY-MM", "count"}] of (photo id, the first seven characters of its `taken`) rows, in their order: one
    entry for each run of photos of one month (month_of). The rows are a list in an order by Date Taken, so each month is
    one run and the counts are the list's own, summing to its length: what the date strip jumps by, landing a month at the
    sum of the counts before it (docs/plans/timeline-scrubber.md). A run whose text names no month (a bare year, dashes)
    is counted in the run before it, or in the one after it when it is first: the reply never names a None month, and the
    months still sum to the rows, so every offset is right."""
    runs = []
    unread = 0
    for key, run in itertools.groupby(rows, key=lambda row: row[1]):
        count = sum(1 for _row in run)
        month = month_of(key)
        if month is None:
            if runs:
                runs[-1]["count"] += count
            else:
                unread += count
        elif runs and runs[-1]["month"] == month:
            runs[-1]["count"] += count + unread
            unread = 0
        else:
            runs.append({"month": month, "count": count + unread})
            unread = 0
    return runs


#: The photos a source holds, for the statements that read them: `from_` and `where` (the photos table is `p`),
#: the `params` of the where, the (SQL, parameters) that count them, whether every one has a date
#: (a month does: the undated photos are not looked for), and whether the where is a RANGE of another index of photos
#: (a month, a year, a year's Other, a folder with its subfolders, a union of months and years): such a source is read
#: by that range and sorted, never by walking the name or caption index past every photo of the library (#722).
Scope = collections.namedtuple("Scope", "from_ where params count dated ranged", defaults=(False, False))


def _months_of(year):
    """(SQL, params) true of a photo whose `taken` is in one of the twelve months of `year` (as month_range reads one)."""
    clauses = [("(p.taken >= ? AND p.taken < ?)", month_range("%04d-%02d" % (year, month))) for month in range(1, 13)]
    return _any(clauses)


#: A photo is BATCH-DATED when its `taken` is on the 1st of a month and the very same text is the `taken` of this many photos
#: or more (scans dated to a month: 1,291 of photo_index's, in 115 seconds, 2026-12-07). It stands for its month, not its
#: day: a window holds it only when it holds that whole month (the owner, 2026-12-07: the Month window keeps them, the day
#: and the week leave them out).
BATCH_DATED = 5
#: Only a pile dated BEFORE this year is batch-dated: a digital camera's own 1st is a day, from 2003 on (the owner, 2026-12-09).
BATCH_BEFORE_YEAR = 2003
#: The longest each month is in any year (February's 29th): a window holds a month whole when it holds its 1st and this day;
#: a month-day is one some year has (02-29 is: services.library_view.day_of).
LONGEST = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

#: What the owner hides from Today (tagpup.services.today.hidden_of, from the library's settings), the last part of a DAY
#: source's value: `photos` photo ids, `people` person node ids -- every photo whose photo_people names one --, `days`
#: month-days ("MM-DD") of every year. Sets. A DAY window is Today's, so it leaves them out wherever it is read: Today's
#: picks, its cloud, and the Library grid a card or a cloud item opens (#3942), which then hold what Today counted.
Hidden = collections.namedtuple("Hidden", "photos people days")
NOTHING_HIDDEN = Hidden(frozenset(), frozenset(), frozenset())


def _in_window(md, md_from, md_to):
    """Is month-day `md` ("MM-DD") in the window md_from..md_to, which wraps the year end when md_from is after md_to?"""
    if md_from <= md_to:
        return md_from <= md <= md_to
    return md >= md_from or md <= md_to


def day_window(conn, window):
    """(SQL over `p`, params) of the photos in a DAY window -- (md_from, md_to, first_year, last_year, hidden) --, or None when
    none of its years holds a photo. One `taken` range a year, OR'd as _months_of ORs a year's months, for the years idx_photos_year
    holds between first_year and last_year: "Y:MM:DD" of md_from up to the day after md_to, so a day ends at midnight as the
    stored text has it (no zone is shifted), and Feb 29 is in any range spanning "02:29" whether or not the year had one. A
    window that wraps is one range from md_from of the year to md_to of the next, read for each year whose December or whose
    next January holds a photo. The batch-dated 1sts (BATCH_DATED) of a month the window does not hold whole are left out,
    and what `hidden` (Hidden) hides from Today (_unhidden).

    The ranges are asked as `p.id IN (SELECT ...)`: ORDER BY p.taken over their OR'd bare form had SQLite walk
    idx_photos_taken from the first range's start to the end of the library to spare the sort (73 ms for Jun 14 on
    photo_index, 130 photos), where the subquery seeks each range (MULTI-INDEX OR, 0.1 ms) and sorts what it found."""
    md_from, md_to, first_year, last_year, hidden = window
    wraps = md_from > md_to
    held = [year for (year,) in conn.execute("SELECT DISTINCT year FROM photos WHERE year BETWEEN ? AND ?",
                                             (first_year, last_year + wraps))]
    years = sorted({each for year in held for each in ((year - 1, year) if wraps else (year,))
                    if first_year <= each <= last_year})
    if not years:
        return None

    def text(year, md, after=0):
        month, day = md.split("-")
        return "%04d:%s:%02d" % (year, month, int(day) + after)

    where, params = _any([("(d.taken >= ? AND d.taken < ?)", (text(year, md_from), text(year + wraps, md_to, 1)))
                          for year in years])
    firsts = ["%02d:01" % month for month in range(1, 13)
              if _in_window("%02d-01" % month, md_from, md_to)
              and not _in_window("%02d-%02d" % (month, LONGEST[month - 1]), md_from, md_to)]
    if firsts:
        # the photo's text is held by a BATCH_DATED-th photo: one seek of idx_photos_taken, never counting a whole pile
        batch = ("substr(d.taken, 6, 5) IN (%s) AND d.taken < '%04d' AND EXISTS (SELECT 1 FROM photos q WHERE q.taken = d.taken LIMIT 1 OFFSET %d)"
                 % (_marks(firsts), BATCH_BEFORE_YEAR, BATCH_DATED - 1))
        where, params = "(%s AND NOT (%s))" % (where, batch), tuple(params) + tuple(firsts)
    where, params = _unhidden(where, params, hidden)
    return "p.id IN (SELECT d.id FROM photos d WHERE %s)" % where, tuple(params)


def _unhidden(where, params, hidden):
    """(SQL over `d`, params): the photos of `where` that `hidden` does not hide. A hidden person is the node's id in
    photo_people (idx_photo_people_tag: their photos sought, never a scan); a month-day is the text of `taken`
    ("YYYY:MM:DD ...")."""
    clauses, params = [where], list(params)
    if hidden.photos:
        clauses.append("d.id NOT IN (%s)" % _marks(hidden.photos))
        params += sorted(hidden.photos)
    if hidden.people:
        clauses.append("d.id NOT IN (SELECT h.photo_id FROM photo_people h WHERE h.tag_id IN (%s))" % _marks(hidden.people))
        params += sorted(hidden.people)
    if hidden.days:
        clauses.append("substr(d.taken, 6, 5) NOT IN (%s)" % _marks(hidden.days))
        params += sorted(day.replace("-", ":") for day in hidden.days)
    return " AND ".join(clauses), tuple(params)


def _year_other(year):
    """(SQL, params) of the photos of `year` whose `taken` is no month of it: the year less its twelve month ranges, so a
    year is exactly its months and these, as the views read them."""
    months, params = _months_of(year)
    return "(p.year = ? AND (p.taken IS NULL OR NOT %s))" % months, (year,) + params


def _any(clauses):
    """(SQL, params) true when any of `clauses` -- [(SQL, params)] -- is: OR'd as a balanced tree, since SQLite refuses an
    expression nested 1,000 deep and a chain of ORs is nested as long as it is."""
    if len(clauses) == 1:
        return clauses[0]
    middle = len(clauses) // 2
    left, right = _any(clauses[:middle]), _any(clauses[middle:])
    return "(%s OR %s)" % (left[0], right[0]), tuple(left[1]) + tuple(right[1])


def _every(clauses):
    """(SQL, params) true when every one of `clauses` -- [(SQL, params)] -- is: AND'd as a balanced tree, as _any OR's them
    (a search of 1,000 sources ANDs as many)."""
    if len(clauses) == 1:
        return clauses[0]
    middle = len(clauses) // 2
    left, right = _every(clauses[:middle]), _every(clauses[middle:])
    return "(%s AND %s)" % (left[0], right[0]), tuple(left[1]) + tuple(right[1])


def _marks(items):
    return ",".join("?" * len(items))


def _words_clause(conn, words):
    """(SQL over `p`, params) of the photos holding every term of `words` (tagpup.store.search_index.clause: a set, never
    ranked), or None when no term says anything."""
    return search_index.clause(conn, words)


class _Reads:
    """What resolving the members of one source reads once however many members name it (#751): the people of the tag tree (a
    person is the node, docs/ARCHITECTURE.md "People by id, stage 2"), the tag tree's nodes (read only when a keyword is not
    spelled exactly as a node is), and the folders' parent ids. One for each statement a source is compiled into, never kept."""

    def __init__(self, conn):
        self.conn = conn
        self._nodes = self._children = self._known = None

    def persons(self, value):
        """[the id of the person `value` names]: an id, or the tag path of the node (a person at the top of the tree is the bare
        name of their node), exactly: the leaf is never identity (owner, 2026-10-11), so a name that is no person's path names
        nobody. A group is nobody."""
        if self._known is None:
            self._known = person_ids.read(self.conn)
        if isinstance(value, int) and not isinstance(value, bool):
            return [value] if value in self._known.by_id else []
        found = self._known.by_tag.get(vocabulary.normalize(str(value).strip()).lower())
        return [found.id] if found else []

    def tag(self, tag):
        if self.conn.execute("SELECT 1 FROM tag_taxonomy WHERE tag = ?", (tag,)).fetchone():
            return tag
        if self._nodes is None:
            nodes = self.conn.execute("SELECT id, tag FROM tag_taxonomy").fetchall()
            self._nodes = (derived.Tree(nodes), dict(nodes))
        tree, tag_of = self._nodes
        found = tree.find(tag)
        return tag_of.get(found, tag) if found is not None else tag

    def children(self):
        if self._children is None:
            self._children = collections.defaultdict(list)
            for folder_id, parent_id in self.conn.execute("SELECT id, parent_id FROM folders"):
                self._children[parent_id].append(folder_id)
        return self._children


def _member_clause(conn, member, reads):
    """(SQL over `p`, params, the member's Scope) of the photos of one source of a search, or None when it holds none: a
    union's own clause, a folder alone by photo_folder, every other kind the where its own Scope reads it by."""
    if member.kind == FOLDER and not member.recursive:
        scope = _union_scope(conn, (member,), reads)
    else:
        scope = _scope(conn, member, reads)
    if scope is None:
        return None
    if scope.from_ != "photos p":
        raise ValueError("a search's member is read over photos p, not %r" % (scope.from_,))
    return "(%s)" % scope.where, tuple(scope.params), scope


def member_where(conn, member):
    """(SQL over `photos p`, params) of the photos of `member`, a source of the kinds a search holds (a union's member), or
    None when it holds none: the clause its search's `all_of` ANDs, for a reader that ANDs it with a clause of its own
    (store.today.picks, Today narrowed to a cloud item)."""
    found = _member_clause(conn, member, _Reads(conn))
    return None if found is None else found[:2]


def holding_member(conn, ids, member):
    """The ids of `ids` whose photos hold `member` (a cloud item's source: a tag alone, a person), as member_where
    counts it: one statement over the ids, each photo by its key (a collection narrowed to an item of its cloud)."""
    narrowed = member_where(conn, member)
    if narrowed is None or not ids:
        return set()
    selected, params = selected_sql(conn, ids, None, ())
    return {photo_id for (photo_id,) in conn.execute(
        "SELECT p.id FROM photos p WHERE p.id IN (%s) AND %s" % (selected, narrowed[0]),
        tuple(params) + tuple(narrowed[1]))}


def _search_scope(conn, search, reads):
    """The Scope of a search: ONE where-clause over `photos p`, the AND of its parts -- the union of `any_of` (_union_scope's
    clause), each member of `all_of` (its own clause: an AND of gathered INs would be "any"), NOT the union of `none_of`,
    and the words -- so a photo is one row and the count counts it once. None when it can hold nothing: `any_of` or a
    member of `all_of` holds nothing, or `none_of` holds every photo. No part at all is every photo.

    NOT is of the clause's truth, NULL taken as false: a photo with no date is in none of the months of `none_of`, so it is
    kept, where NOT of the bare comparison would be NULL and drop it.

    `ranged` is always set: whether the name or caption index is walked for it is decided by counting it (_walks), since
    an AND of a small list and the whole library is either a handful or most of it."""
    parts, dated = [], False
    if search.any_of:
        scope = _union_scope(conn, search.any_of, reads)
        if scope is None:
            return None
        parts.append(("(%s)" % scope.where, tuple(scope.params)))
        dated = dated or scope.dated
    for member in search.all_of:
        if member.kind == ALL:
            continue
        found = _member_clause(conn, member, reads)
        if found is None:
            return None
        parts.append(found[:2])
        dated = dated or found[2].dated
    if search.none_of:
        if any(member.kind == ALL for member in search.none_of):
            return None
        scope = _union_scope(conn, search.none_of, reads)
        if scope is not None:
            parts.append(("NOT IFNULL((%s), 0)" % scope.where, tuple(scope.params)))
    if search.words:
        words = _words_clause(conn, search.words)
        if words is not None:
            parts.append(words)
    where, params = _every(parts) if parts else ("1", ())
    return Scope("photos p", where, params, ("SELECT COUNT(*) FROM photos p WHERE " + where, params), dated, True)


def _union_scope(conn, members, reads=None):
    """The Scope of the union of `members`: ONE where-clause over `photos p`, so a photo in two of them is one row and the
    count counts it once. The members are gathered by kind -- the folders' ids (a folder with its subfolders is its own and
    every folder under it, by the tree's parent ids), the tag tree's node ids, the people's ids, the years -- each
    gathering one IN (...), the months and the "Other" of years OR'd: a union of 400 people is one seek of the name index
    for each name, not 400 subqueries. None when no member holds anything.

    A folder with its subfolders is read through the derived folder tree and photo_folder, where the same source alone is a
    range of photos.path: the two agree while the derived tables are in step with the photos (the doctor checks them; #698)."""
    if any(member.kind == ALL for member in members):
        return _scope(conn, Source(ALL))
    reads = reads or _Reads(conn)
    folder_ids, tag_ids, person_tags, years, clauses = set(), set(), set(), set(), []
    months = []   # the months' ranges, asked together as one `p.id IN (SELECT ...)`, as a DAY window is (#3892)
    walked = set()   # the folders whose subfolders are in: apart from folder_ids, so a folder named alone first is still walked (#695)
    for member in members:
        kind = member.kind
        if kind == FOLDER:
            where, params = store_roots.sql_equals(conn, "path", member.value)
            row = conn.execute("SELECT id FROM folders WHERE " + where, params).fetchone()
            if row is None:
                continue
            folder_ids.add(row[0])
            if member.recursive:
                folders = reads.children()
                below = [row[0]]
                while below:
                    folder_id = below.pop()
                    if folder_id not in walked:
                        walked.add(folder_id)
                        folder_ids.add(folder_id)
                        below.extend(folders.get(folder_id, ()))
        elif kind in (KEYWORD, KEYWORD_ONLY):
            tag = reads.tag(member.value)
            sql, params = derived.under(tag) if kind == KEYWORD else ("SELECT id FROM tag_taxonomy WHERE tag = ?", (tag,))
            tag_ids.update(node_id for (node_id,) in conn.execute(sql, params))
        elif kind == PERSON:
            person_tags.update(reads.persons(member.value))
        elif kind == YEAR:
            years.add(int(member.value))
        elif kind == MONTH:
            months.append(("(d.taken >= ? AND d.taken < ?)", month_range(member.value)))
        elif kind == YEAR_OTHER:
            clauses.append(_year_other(int(member.value)))
        elif kind == DAY:
            found = day_window(conn, member.value)
            if found is not None:
                clauses.append(found)
        elif kind == UNTAGGED:
            clauses.append((UNTAGGED_WHERE, ()))
        else:
            raise ValueError("no such kind of source in a union: %r" % (kind,))
    for table, column, held in (("photo_folder", "folder_id", folder_ids), ("photo_tags", "tag_id", tag_ids),
                                ("photo_people", "tag_id", person_tags)):
        if held:
            ordered = sorted(held)
            clauses.append(("p.id IN (SELECT photo_id FROM %s WHERE %s IN (%s))" % (table, column, _marks(ordered)),
                            tuple(ordered)))
    if years:
        ordered = sorted(years)
        clauses.append(("p.year IN (%s)" % _marks(ordered), tuple(ordered)))
    if months:
        # ORDER BY p.taken over the bare OR of the ranges had SQLite walk idx_photos_taken from the first month's start to
        # the end of the library to spare the sort; the subquery seeks each range (MULTI-INDEX OR) and sorts what it found.
        inner, inner_params = _any(months)
        clauses.append(("p.id IN (SELECT d.id FROM photos d WHERE %s)" % inner, inner_params))
    if not clauses:
        return None
    where, params = _any(clauses)
    dated = all(member.kind in (MONTH, DAY) for member in members)
    ranged = all(member.kind in RANGED for member in members)
    return Scope("photos p", where, params, ("SELECT COUNT(*) FROM photos p WHERE " + where, params), dated, ranged)


def _scope(conn, source, reads=None):
    """The Scope of `source`, of its photos of one kind alone when `source.only` names one (_of_kind); None for a source
    that holds none whatever is asked. The list, the count, a selection's tally and folders and a bulk edit's resolve all
    read a source through here, so under the Photos / Videos filter they hold the same photos. A search's member is read
    through here too: its photos are then ANDed with the search's, seen once more, which holds the same photos."""
    return _seen(conn, _of_kind(_source_scope(conn, source, reads), source.only))


def _of_kind(scope, only):
    """`scope` holding only the photos whose `kind` is `only` -- the same from_, its where ANDed with `p.kind = ?` and counted
    over that from_ --, or `scope` itself, its SQL unchanged, when `only` is None (both kinds)."""
    if scope is None or only is None:
        return scope
    where, params = "(%s) AND p.kind = ?" % scope.where, tuple(scope.params) + (only,)
    return scope._replace(where=where, params=params, count=("SELECT COUNT(*) FROM %s WHERE %s" % (scope.from_, where), params))


def _source_scope(conn, source, reads=None):
    """The Scope of `source` whatever its photos' kind; None for a source that holds none whatever is asked (a folder the
    library has no row of, a person nobody is called)."""
    kind = source.kind
    if kind == ALL:
        return Scope("photos p", "1", (), ("SELECT COUNT(*) FROM photos", ()))
    if kind == UNTAGGED:
        return Scope("photos p", UNTAGGED_WHERE, (), ("SELECT COUNT(*) FROM photos p WHERE " + UNTAGGED_WHERE, ()))
    reads = reads or _Reads(conn)
    if kind == ANY_OF:
        return _union_scope(conn, source.value, reads)
    if kind == SEARCH:
        return _search_scope(conn, source.value, reads)
    if kind == YEAR_OTHER:
        where, params = _year_other(int(source.value))
        return Scope("photos p", where, params, ("SELECT COUNT(*) FROM photos p WHERE " + where, params), ranged=True)
    if kind == KEYWORD_ONLY:
        tag = (reads.tag(source.value),)
        inner = "SELECT photo_id FROM photo_tags WHERE tag_id IN (SELECT id FROM tag_taxonomy WHERE tag = ?)"
        return Scope("photos p", "p.id IN (%s)" % inner, tag, ("SELECT COUNT(DISTINCT photo_id) FROM (%s)" % inner, tag))
    if kind == YEAR:
        year = (int(source.value),)
        return Scope("photos p", "p.year = ?", year, ("SELECT COUNT(*) FROM photos WHERE year = ?", year), ranged=True)
    if kind == MONTH:
        bounds = month_range(source.value)
        return Scope("photos p", "p.taken >= ? AND p.taken < ?", bounds,
                     ("SELECT COUNT(*) FROM photos WHERE taken >= ? AND taken < ?", bounds), dated=True, ranged=True)
    if kind == DAY:
        found = day_window(conn, source.value)
        if found is None:
            return None
        where, params = found
        return Scope("photos p", where, params, ("SELECT COUNT(*) FROM photos p WHERE " + where, params), dated=True,
                     ranged=True)
    if kind == FOLDER:
        if source.recursive:
            where, params = store_roots.sql_under(conn, "p.path", source.value)
            return Scope("photos p", where, params, ("SELECT COUNT(*) FROM photos p WHERE " + where, params), ranged=True)
        where, params = store_roots.sql_equals(conn, "path", source.value)
        row = conn.execute("SELECT id FROM folders WHERE " + where, params).fetchone()
        if row is None:
            return None
        return Scope("photo_folder pf JOIN photos p ON p.id = pf.photo_id", "pf.folder_id = ?", (row[0],),
                     ("SELECT COUNT(*) FROM photo_folder WHERE folder_id = ?", (row[0],)))
    if kind == KEYWORD:
        sql, params = derived.under(reads.tag(source.value))
        # IN, not a join: a photo holding two tags under the keyword is one row, and the plan seeks
        # photo_tags's covering index once for each node and the photo by its primary key.
        return Scope("photos p", "p.id IN (SELECT photo_id FROM photo_tags WHERE tag_id IN (%s))" % sql, params,
                     ("SELECT COUNT(DISTINCT photo_id) FROM photo_tags WHERE tag_id IN (%s)" % sql, params))
    if kind == PERSON:
        found_ids = reads.persons(source.value)
        if not found_ids:
            return None
        inner, params = "SELECT photo_id FROM photo_people WHERE tag_id IN (%s)" % _marks(found_ids), tuple(sorted(found_ids))
        return Scope("photos p", "p.id IN (%s)" % inner, params,
                     ("SELECT COUNT(DISTINCT photo_id) FROM (%s)" % inner, params))
    raise ValueError("no such kind of source: %r" % (kind,))


#: The orders read by the index of an expression: {order: (the expression of `p`, the index, whether a photo may have
#: none)}. A photo with none comes after those that have one, by id in the order's direction, as an undated photo does.
_KEYED = {}
#: Those that have a key, in SQL of the key: a range of the index (a key is text and never empty: caption_sql), where `IS NOT
#: NULL` read every photo's row to compute it again -- 227 ms for the whole of photo_index, against 20.
_HAS_KEY = " AND %s COLLATE NOCASE >= ''"
for _orders, _key, _index, _nullable in (((NAME, NAME_DESC), name_sql("p.path"), NAME_INDEX, False),
                                         ((CAPTION, CAPTION_DESC), caption_sql("p.captions"), CAPTION_INDEX, True)):
    for _order in _orders:
        _KEYED[_order] = (_key, _index, _nullable)


#: Read every source by the name or caption index, as before #722: what a measurement compares against.
FORCE_ALWAYS = False

#: A range of another index holding at most 1/RANGE_SHARE of the library is read by that range and sorted; a larger one is
#: read by walking the name or caption index (#722). Measured on a sandbox copy of photo_index (68,324 photos; a page of 200,
#: the first and the eleventh, and the whole id list; caption and name, either way), by the range against by the walk: a
#: month of 1,201 photos 2-11 ms a page and 7-9 its ids, against 1-117 and 44-156; a year's Other of 50, 4-10 ms against
#: 45-149 every time; a folder with its subfolders of 3,573, 8-40 ms a page and 16-22 its ids, against 2-34 and 47-157. A
#: range of much of the library is walked: the top folder by its path range was 114-949 ms a page, walked 0.2-1.8 (7-9 with
#: the count that decides it), and a year of 5,579 (8 %) 8-97 ms against 0.2-33. 1/16 is 4,270 photos of photo_index.
RANGE_SHARE = 16


def _walks(conn, scope, index):
    """Is `scope` read in the order of `index` by walking the index (`INDEXED BY`)? The whole library and a source given by a
    list of ids -- a keyword, a person, a folder alone, a union holding one of those -- are: left to itself SQLite reads the
    list and sorts it. A range of another index (Scope.ranged: a month, a year, a year's Other, a folder with its
    subfolders, a union of months and years) is left to SQLite, which reads the range and sorts it, unless it holds more
    than 1/RANGE_SHARE of the library: forced, a small range walked every photo of the library for each page (#722). Both
    indexes are the baseline's (tagpup.store.schema)."""
    if FORCE_ALWAYS or not scope.ranged:
        return True
    held = conn.execute(*scope.count).fetchone()[0]
    return held * RANGE_SHARE > conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0]


def _by_index(conn, scope, index):
    """(FROM, WHERE, params) that read the photos of `scope` in the order of `index`: walking the index where `_walks` says
    so, else as SQLite chooses. A source joined to another table is asked as a subquery."""
    where = scope.where if scope.from_ == "photos p" else "p.id IN (SELECT p.id FROM %s WHERE %s)" % (scope.from_, scope.where)
    from_ = "photos p INDEXED BY %s" % index if _walks(conn, scope, index) else "photos p"
    return from_, "(%s)" % where, scope.params


def all_ids(conn, source, cap, order=TAKEN):
    """([photo id] of the whole source in the order asked, how many photos the source holds): at most `cap`
    ids, the total counted when the source holds more. Two statements at most, one per phase, each an index-ordered
    read of ids alone -- the keyset page's order without the keyset. By name, one: the name index walked in order. By
    caption, the caption index walked in order, the captioned and then those with none. By size, one, sorted: no index
    holds the size, and the source's rows are read and sorted (`NULLS LAST`: a row made before its file was read --
    store.photos.ensure_row, faces or a vector stored first -- has none)."""
    scope = _scope(conn, source)
    if scope is None:
        return [], 0
    return _ids_of(conn, scope, cap, order)[:2]


def _ids_of(conn, scope, cap, order, with_months=False):
    """(ids, total, months, undated): all_ids of a source's Scope, and in the two orders by Date Taken the months of the ids
    listed, in their order (month_runs), and how many of them are undated (after every dated); `[]` and 0 in another
    order, and unless `with_months` (view_ids alone: all_ids' other callers keep the statement of ids alone). The months
    are read beside the ids in the dated statement, so they are of the list itself: a viewer's, the one kind's, a cut
    list's of the ids it holds (docs/plans/timeline-scrubber.md)."""
    months, undated = [], 0
    if order in _KEYED:
        key, index, nullable = _KEYED[order]
        from_, where, params = _by_index(conn, scope, index)
        way = " DESC" if order in DESCENDING else ""
        ids = [photo_id for (photo_id,) in conn.execute(
            "SELECT p.id FROM %s WHERE %s%s ORDER BY %s COLLATE NOCASE%s, p.id%s LIMIT ?"
            % (from_, where, _HAS_KEY % key if nullable else "", key, way, way), list(params) + [cap + 1])]
        if nullable and len(ids) <= cap:
            ids += [photo_id for (photo_id,) in conn.execute(
                "SELECT p.id FROM %s WHERE %s AND %s IS NULL ORDER BY p.id%s LIMIT ?" % (from_, where, key, way),
                list(params) + [cap + 1 - len(ids)])]
    elif order in (SIZE, SIZE_DESC):
        way = " DESC" if order in DESCENDING else ""
        ids = [photo_id for (photo_id,) in conn.execute(
            "SELECT p.id FROM %s WHERE (%s) ORDER BY p.size%s NULLS LAST, p.id%s LIMIT ?"
            % (scope.from_, scope.where, way, way), list(scope.params) + [cap + 1])]
    else:
        way = " DESC" if order == TAKEN_DESC else ""
        dated = conn.execute(
            "SELECT p.id%s FROM %s WHERE (%s) AND p.taken IS NOT NULL ORDER BY p.taken%s, p.id%s LIMIT ?"
            % (", substr(p.taken, 1, 7)" if with_months else "", scope.from_, scope.where, way, way),
            list(scope.params) + [cap + 1]).fetchall()
        ids = [row[0] for row in dated]
        if with_months:
            months = month_runs(dated[:cap])
        if len(ids) <= cap and not scope.dated:
            ids += [photo_id for (photo_id,) in conn.execute(
                "SELECT p.id FROM %s WHERE (%s) AND p.taken IS NULL ORDER BY p.id%s LIMIT ?" % (scope.from_, scope.where, way),
                list(scope.params) + [cap + 1 - len(ids)])]
        undated = max(0, min(len(ids), cap) - len(dated))
    if len(ids) <= cap:
        return ids, len(ids), months, undated
    return ids[:cap], conn.execute(*scope.count).fetchone()[0], months, undated


def source_ids(conn, source, cap, order=TAKEN):
    """all_ids, read in ONE transaction: the dated photos and the undated are two statements, and a photo dated
    between them (a bulk time shift of the library is under way, a sync) would be listed twice or not at all by two
    snapshots. The transaction is the connection's own and read-only; it ends with the connection."""
    db.begin(conn)
    return all_ids(conn, source, cap, order)


def view_ids(conn, source, cap, order=TAKEN):
    """(ids, total, video ids, of, months, undated) of a source, read in ONE transaction, as source_ids is: what a library
    view is told. `months` and `undated` are of the ids listed (_ids_of: the date strip's, by Date Taken alone). `of`
    is how many photos the source holds of either kind: `total` when it asks for both, else counted by the source's where
    without its kind, in the same transaction (a folder of photos alone under Videos is 0 of its photos). The
    video ids are those of the source's photos whose kind is VIDEO, every one of the source's whatever `cap` cut, by id:
    the view's count by kind is their number and `total` less it, from the same snapshot and the same where as the list,
    so the two cannot disagree (#2569). One more read of the source, of ids and kind alone; the whole library's reads the
    clips' own index, idx_photos_clips (migration 39): on a copy of photo_index (2,179 clips) 1 ms, against 47 as the scan
    of photos it was before. Counted warm on the live photo_index (2026-11-07, before the index): a top folder with
    subfolders about 196 -> 321 ms; a 14,838-photo keyword 92 -> 148 ms; a 14,838-photo person 33 -> 82 ms; a leaf
    folder, month, year unchanged."""
    db.begin(conn)
    whole = _seen(conn, _source_scope(conn, source))
    scope = _of_kind(whole, source.only)
    if scope is None:
        return [], 0, [], 0, [], 0
    ids, total, months, undated = _ids_of(conn, scope, cap, order, with_months=True)
    videos = [photo_id for (photo_id,) in conn.execute(
        "SELECT p.id FROM %s WHERE (%s) AND p.kind = ? ORDER BY p.id" % (scope.from_, scope.where),
        list(scope.params) + [VIDEO])]
    of = total if source.only is None else conn.execute(*whole.count).fetchone()[0]
    return ids, total, videos, of, months, undated


def count(conn, source):
    """How many photos `source` holds: its Scope's count, 0 for a source that holds none."""
    scope = _scope(conn, source)
    return 0 if scope is None else conn.execute(*scope.count).fetchone()[0]


def existing_ids(conn, photo_ids):
    """The ids of `photo_ids` that have a photo, as a set: one primary-key read in batches of CHUNK."""
    found = set()
    ids = list(photo_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        found.update(photo_id for (photo_id,) in conn.execute(
            "SELECT id FROM photos WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk))
    return found


def paths_of(conn, photo_ids):
    """{photo id: path -- native --} of the photos `photo_ids` that have a row: one read in batches of CHUNK of ids
    and paths alone (a bulk edit resolves each chunk of its photos as it reaches them). Raises paths.RootsError for a
    root this machine does not place."""
    found = {}
    ids = list(photo_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        rows = conn.execute("SELECT id, path FROM photos WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk).fetchall()
        for photo_id, path in store_roots.natives(conn, rows, 1):
            found[photo_id] = path
    return found


def held_rows(conn, photo_ids):
    """{photo id: (path -- native --, photos.taken)} of the photos `photo_ids` that have a row: one primary-key read in
    batches of CHUNK of ids, paths and dates alone (a collection's photo items; a selection asked which collections hold
    it). Raises paths.RootsError for a root this machine does not place, as paths_of."""
    found, ids = {}, list(dict.fromkeys(photo_ids))
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        rows = conn.execute("SELECT id, path, taken FROM photos WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk).fetchall()
        for photo_id, path, taken in store_roots.natives(conn, rows, 1):
            found[photo_id] = (path, taken)
    return found


def source_taken(conn, source):
    """{photo id: photos.taken} of every photo `source` holds, less what the connection withholds, in no order: one read
    of ids and dates alone, for a list merged with others and put in order once (in_taken_order)."""
    scope = _scope(conn, source)
    if scope is None:
        return {}
    return dict(conn.execute("SELECT p.id, p.taken FROM %s WHERE (%s)" % (scope.from_, scope.where), scope.params))


def in_taken_order(taken, newest=False):
    """The ids of `taken` ({photo id: photos.taken}) in the views' order by Date Taken (TAKEN: the date, then id; the
    undated after every dated, by id; `newest`, TAKEN_DESC: both the other way, the undated still after every dated):
    what a list of ids from elsewhere (a collection's items) is shown in."""
    dated = sorted((photo_id for photo_id in taken if taken[photo_id] is not None),
                   key=lambda photo_id: (taken[photo_id], photo_id), reverse=newest)
    return dated + sorted((photo_id for photo_id in taken if taken[photo_id] is None), reverse=newest)


def taken_paths(conn, photo_ids):
    """[path -- native --] of the photos `photo_ids` that have a row, by their Date Taken as the index recorded it
    (photos.taken), then the file name (paths.name_order, as a folder's scan breaks a tie) and id, the undated after every
    dated by name then id (a folder's scan orders them by file time: not one rule, left): a view's order by Date Taken.
    One read in batches of CHUNK of ids, paths and dates alone."""
    found = []
    ids = list(photo_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        rows = conn.execute("SELECT id, path, taken FROM photos WHERE id IN (%s)" % ",".join("?" * len(chunk)),
                            chunk).fetchall()
        found += store_roots.natives(conn, rows, 1)
    found.sort(key=lambda row: (row[2] is None, row[2] or "", paths.name_order(row[1]), row[0]))
    return [path for _id, path, _taken in found]


def id_plans(conn, source, cap, order=TAKEN):
    """([(statement, [plan lines])] of every SELECT `all_ids` runs for `source`, the milliseconds it took): what the
    measurement script prints and a person reads to see that a source's id list searches an index, as SQLite plans it."""
    seen = []
    conn.set_trace_callback(seen.append)
    started = time.perf_counter()
    try:
        all_ids(conn, source, cap, order)
    finally:
        conn.set_trace_callback(None)
    elapsed = (time.perf_counter() - started) * 1000
    return [(sql, [row[-1] for row in conn.execute("EXPLAIN QUERY PLAN " + sql)])
            for sql in seen if sql.lstrip().upper().startswith("SELECT")], elapsed


# ---- The cards -------------------------------------------------------------------------------

def card_rows(conn, photo_ids):
    """{photo id: (path -- native --, mtime, size, taken, kind, captions)} of the photos `photo_ids` that have a row: one
    read in batches of CHUNK of the columns a card needs, never raw_metadata, tags or a BLOB; `captions` as stored (JSON
    text, the title first: store.photos writes it from fields.extract_captions). Raises paths.RootsError for a root this
    machine does not place."""
    found = {}
    ids = list(photo_ids)
    extra, withheld = withheld_where(conn, "id")
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        rows = conn.execute("SELECT id, path, mtime, size, taken, kind, captions FROM photos WHERE id IN (%s)%s"
                            % (",".join("?" * len(chunk)), extra), tuple(chunk) + withheld).fetchall()
        for photo_id, path, mtime, size, taken, kind, captions in store_roots.natives(conn, rows, 1):
            found[photo_id] = (path, mtime, size, taken, kind, captions)
    return found


def pick_rows(conn, photo_ids):
    """{photo id: (path as the row holds it, kind, width, height)} of those of `photo_ids` that have a row: what Picked
    for you reads of a photo besides its faces and vector (tagpup.services.albums.suggest), a chunk of CHUNK at a time
    by the primary key, never a BLOB. The path is the row's own spelling, which a kept thumbnail is found by
    (tagpup.services.thumbnails.kept), never looked at."""
    found = {}
    ids = list(photo_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        for photo_id, path, kind, width, height in conn.execute(
                "SELECT id, path, kind, width, height FROM photos WHERE id IN (%s)" % ",".join("?" * len(chunk)),
                chunk):
            found[photo_id] = (path, kind, width, height)
    return found


def photo_id_of(conn, photo_path):
    """The id of the photo whose row is at `photo_path` (any spelling the filesystem treats as one: paths.sql_equals), or
    None: one seek of the path index. None too for a photo a viewer's connection withholds."""
    found = next(iter(store_roots.photo_ids_at(conn, [photo_path])), None)
    return None if found in withheld_among(conn, [found] if found is not None else []) else found


def photo_row(conn, photo_id):
    """(path -- native --, mtime, size, tags JSON, people JSON, captions JSON, raw_metadata JSON, year, kind) of the photo
    `photo_id`, or None: one row by its primary key, what the details panel shows of a photo. Raises
    paths.RootsError for a root this machine does not place."""
    extra, withheld = withheld_where(conn)
    rows = conn.execute("SELECT p.path, p.mtime, p.size, p.tags, " + PEOPLE_JSON + ", p.captions, p.raw_metadata, p.year,"
                        " p.kind FROM photos p WHERE p.id = ?" + extra, (photo_id,) + withheld).fetchall()
    rows = store_roots.natives(conn, rows, 0, raw=(6,))
    return tuple(rows[0]) if rows else None


# ---- A selection's tally ---------------------------------------------------------------------

def selected_sql(conn, ids, source, excluded):
    """(SQL that selects the ids of the photos selected -- `SELECT p.id ...` --, its parameters): the photos `ids` that have
    a row, or those of `source` but the `excluded` ones. The ids are put in a TEMP table of this connection (`sel`, by primary
    key; a read-only connection may make one), so a selection of 20,000 is one statement and not forty."""
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS sel (id INTEGER PRIMARY KEY)")
    conn.execute("DELETE FROM sel")
    if source is None:
        conn.executemany("INSERT OR IGNORE INTO sel (id) VALUES (?)", ((photo_id,) for photo_id in ids))
        # CROSS JOIN fixes the order: the ids first, each photo by its key. Left to itself the planner scans the
        # library's index and looks each photo up in `sel`, which for one photo is 68,000 steps.
        extra, withheld = withheld_where(conn)
        return "SELECT p.id FROM sel CROSS JOIN photos p ON p.id = sel.id WHERE 1" + extra, withheld
    scope = _scope(conn, source)
    if scope is None:
        return None, ()
    conn.executemany("INSERT OR IGNORE INTO sel (id) VALUES (?)", ((photo_id,) for photo_id in excluded))
    return ("SELECT p.id FROM %s WHERE %s AND p.id NOT IN (SELECT id FROM sel)" % (scope.from_, scope.where),
            tuple(scope.params))


def tally(conn, ids=None, source=None, excluded=()):
    """({"total": photos selected, "tags": [(tag, photos)], "people": [(Ref, photos)]}) of a selection: `ids`, or every photo
    of `source` but `excluded`. From photo_tags (by tag-tree node: the tag the tree spells, exactly -- not the tags under it --
    so a keyword no node holds is not counted, as the navigator's counts) and photo_people, each a single grouped statement over
    the selection; a person is the node (the id, the name beside it: two people called alike are two). A tag that is a
    person's node (person_ids: a leaf of the tree that holds faces) is a person, listed under "people" and not here: left out
    BEFORE the service cuts the list, so the cut spends its slots on keywords (#865). "nameless" is the people among "people"
    that are no person node any more -- an id that became a group's (#866): not people to open a view of.
    Unsorted: the service orders and cuts them. One read transaction: the caller's when it holds one (On This Day reads the
    window's photos and both tallies in one, services.today.cloud), else its own."""
    if not conn.in_transaction:
        db.begin(conn)
    selected, params = selected_sql(conn, ids, source, excluded)
    if selected is None:
        return {"total": 0, "tags": [], "people": [], "nameless": []}
    total = conn.execute("SELECT COUNT(*) FROM (%s)" % selected, params).fetchone()[0]
    known = person_ids.read(conn)
    tags = [(tag, count) for tag_id, tag, count in conn.execute(
        "SELECT t.id, t.tag, COUNT(*) FROM photo_tags pt JOIN tag_taxonomy t ON t.id = pt.tag_id"
        " WHERE pt.photo_id IN (%s) GROUP BY pt.tag_id" % selected, params) if tag_id not in known.nodes]
    people = [(Ref(tag_id, name), count) for tag_id, name, count in conn.execute(
        "SELECT tag_id, name, COUNT(DISTINCT photo_id) FROM photo_people WHERE photo_id IN (%s) AND tag_id IS NOT NULL"
        " GROUP BY tag_id" % selected, params)]
    return {"total": total, "tags": tags, "people": people,
            "nameless": [ref for ref, _count in people if ref.id not in known.nodes]}


def dates_and_cameras(conn, ids=None, source=None, excluded=()):
    """({"min", "max", "undated"}, {camera: photos}, photos) of a selection (`ids`, or every photo of `source` but
    `excluded`), in the caller's read transaction: the earliest and latest Date Taken of its photos and clips (photos.taken,
    as the index recorded it; None for none) and how many have none; the cameras of its photos and clips, which a time
    shift moves alike (owner, 2026-12-16), as search_index.cameras_of names them; and how many it holds. Two
    statements over the selection, each photo by its key; ids and the date only, no metadata read."""
    selected, params = selected_sql(conn, ids, source, excluded)
    if selected is None:
        return {"min": None, "max": None, "undated": 0}, {}, 0
    low, high, undated = conn.execute(
        "SELECT MIN(t.taken), MAX(t.taken), COUNT(*) - COUNT(t.taken) FROM (%s) s CROSS JOIN photos t ON t.id = s.id"
        % selected, params).fetchone()
    photo_ids = [row[0] for row in conn.execute(
        "SELECT t.id FROM (%s) s CROSS JOIN photos t ON t.id = s.id" % selected, params)]
    return ({"min": low, "max": high, "undated": undated or 0}, search_index.cameras_of(conn, photo_ids),
            len(photo_ids))


# ---- The navigator's counts ------------------------------------------------------------------

def keyword_counts(conn):
    """[{"id", "tag", "name", "parent_id", "count"}] of every node of the tag tree: `count` the photos carrying the
    node's tag or a tag under it, each photo once for a node however many tags of it lie under it. The nodes
    are one read; the photos' tags one pass of photo_tags by photo (151,000 rows on photo_index) rolled up the
    tree's parent ids in Python -- not a range query for each node. Equal, node for node, to the photos a keyword source
    (`derived.under`) gives."""
    hidden = set(getattr(conn, _WITHHELD, ()))   # a viewer's: the hidden tag's nodes are not listed
    nodes = [node for node in conn.execute("SELECT id, tag, parent_id, name FROM tag_taxonomy") if node[0] not in hidden]
    parent = {node_id: parent_id for node_id, _tag, parent_id, _name in nodes}
    upward = {}   # each node and every node above it: a damaged tree that loops ends the walk, never the call
    for node_id in parent:
        walked, seen, here = [], set(), node_id
        while here is not None and here not in seen:
            seen.add(here)
            walked.append(here)
            here = parent.get(here)
        upward[node_id] = tuple(walked)
    counts = collections.Counter()
    # Photos for each distinct set of tags, counted by SQLite (the table is read in photo order, so a photo's ids
    # come out in one order): most photos share theirs, and Python then sees thousands of sets, not 68,000 photos.
    extra, withheld = withheld_where(conn, "photo_id")
    sets = conn.execute("SELECT tag_ids, COUNT(*) FROM (SELECT group_concat(tag_id) AS tag_ids FROM photo_tags WHERE 1%s"
                        " GROUP BY photo_id) GROUP BY tag_ids" % extra, withheld).fetchall()
    for tag_ids, photos in sets:
        reached = set()
        for tag_id in tag_ids.split(","):
            reached.update(upward.get(int(tag_id), ()))
        for node_id in reached:
            counts[node_id] += photos
    return [{"id": node_id, "tag": tag, "name": name, "parent_id": parent_id, "count": counts.get(node_id, 0)}
            for node_id, tag, parent_id, name in nodes]


def people_counts(conn):
    """[(Ref, photos)] of everyone in photo_people, most photos first, then by name: one pass of photo_people. A person is
    the node (their id, the cached name beside it), so two people called alike are two entries. Only a row with an id is
    counted: a name alone is nobody."""
    names = person_ids.read(conn).node_names
    found = []
    # The people the tree files: one row a photo each, by the covering index of the id; named by their node.
    extra, withheld = withheld_where(conn, "photo_id")
    for tag_id, count in conn.execute("SELECT tag_id, COUNT(*) FROM photo_people WHERE tag_id IS NOT NULL%s GROUP BY tag_id"
                                      % extra, withheld).fetchall():
        # No row names a node that is gone: the tree edit that removes one drops its listed people in its own
        # transaction (person_ids.follow_tree; tests/test_person_ids.py), so every id here has its node's name.
        found.append((Ref(tag_id, names[tag_id]), count))
    return sorted(found, key=lambda each: (-each[1], vocabulary.tag_sort_key(each[0].name)))


#: The group the navigator puts the people at the top of the tree in (not a node: its id is TOP).
TOP_LEVEL = "Top level"
TOP = -1


def people_groups(conn, counted):
    """The branches of the tag tree the people of `counted` -- people_counts's [(Ref, photos)] -- are filed under, as the
    navigator's People shows them (phase 9, #673): ({the person's id: the tag of the node above the person, or None},
    [{"id", "tag", "name", "parent_id", "count"}] of every branch above a person, `count` the photos naming anyone under it,
    each photo once), and how many photos name someone who is not filed (None above).

    A person is the tree's node (tagpup.store.person_ids: a `has_face` node with no node under it; a branch is never a person), by
    the id the rows hold. A person directly under the tree's root is in the group TOP_LEVEL (a pseudo-group, id -1) until the owner
    merges them into a branch. A name with no such node is not filed. The photos are one pass of photo_people grouped by photo in
    SQLite (Python sees the distinct sets of ids, not 68,000 photos) and rolled up the tree's parent ids, as the keywords'
    counts are."""
    known = person_ids.read(conn)
    nodes = {node_id: (tag, parent_id, name) for node_id, tag, parent_id, name in
             conn.execute("SELECT id, tag, parent_id, name FROM tag_taxonomy")}
    nodes[TOP] = (TOP_LEVEL, None, TOP_LEVEL)
    group_of, parent_of = {}, {}
    for person, _photos in counted:
        node = person.id if person.id in known.nodes else None
        parent = nodes[node][1] if node in nodes else None
        if node is not None and parent is None:
            parent = TOP   # a person at the top of the tree is filed there, not nowhere
        group_of[person.id] = nodes[parent][0] if parent in nodes else None
        if node is not None:
            parent_of[node] = parent if parent in nodes else None
    upward = {}   # each group and every node above it: a damaged tree that loops ends the walk, never the call
    for parent in set(parent_of.values()) - {None}:
        walked, seen, here = [], set(), parent
        while here is not None and here in nodes and here not in seen:
            seen.add(here)
            walked.append(here)
            here = nodes[here][1]
        upward[parent] = walked
    counts, unfiled = collections.Counter(), 0
    separator = chr(31)   # a name never holds a control character (vocabulary.textProblem refuses them)
    extra, withheld = withheld_where(conn, "photo_id")
    for listed, photos in conn.execute(
            "SELECT listed, COUNT(*) FROM (SELECT group_concat(COALESCE(tag_id, 0), char(31)) AS listed FROM photo_people"
            " WHERE 1%s GROUP BY photo_id) GROUP BY listed" % extra, withheld):
        reached, loose = set(), False
        for each in str(listed).split(separator):
            parent = parent_of.get(int(each))
            if parent is None:
                loose = True
            else:
                reached.update(upward[parent])
        for node_id in reached:
            counts[node_id] += photos
        unfiled += photos if loose else 0
    groups = [{"id": node_id, "tag": nodes[node_id][0], "name": nodes[node_id][2], "parent_id": nodes[node_id][1],
               "count": counts[node_id]} for node_id in sorted(set().union(*upward.values()) if upward else ())]
    return group_of, groups, unfiled


#: The first year a photo could be dated in: before it is a number from a file name or a scan's clock (photo_index
#: holds 1827, 1843, 1874 and 1888). The last is next year (a camera's clock a little ahead). The one place the rule
#: is, and the Dates navigator groups what falls outside it under "Other years" (docs/findings.md, #510).
FIRST_PLAUSIBLE_YEAR = 1900


def plausible_year(year, this_year=None):
    """Could a photo have been taken in `year`: FIRST_PLAUSIBLE_YEAR to next year."""
    this_year = time.localtime().tm_year if this_year is None else this_year
    return FIRST_PLAUSIBLE_YEAR <= year <= this_year + 1


def date_counts(conn, this_year=None):
    """{"years": [{"year", "count", "months": [{"month": "YYYY-MM", "count"}], "other", "implausible"}], "undated": n}:
    the photos of each year (`photos.year`, the year taken or else the one in its name), and of each month of it by
    `taken` (month_of); `other` is those of the year whose `taken` is no month of it (a date written with dashes, or
    none); `implausible` is a year before FIRST_PLAUSIBLE_YEAR or after next year (plausible_year). One statement, a
    scan of idx_photos_year, grouped. Years are in order, months in order."""
    years = {}
    undated = 0
    extra, withheld = withheld_where(conn, "id")
    for year, month, count in conn.execute(
            "SELECT year, substr(taken, 1, 7), COUNT(*) FROM photos WHERE 1%s GROUP BY year, substr(taken, 1, 7)" % extra,
            withheld):
        if year is None:
            undated += count
            continue
        entry = years.setdefault(year, {"year": year, "count": 0, "months": [], "other": 0,
                                        "implausible": not plausible_year(year, this_year)})
        entry["count"] += count
        month = month_of(month)
        if month is not None and month[:4] == "%04d" % year:
            entry["months"].append({"month": month, "count": count})
        else:
            entry["other"] += count
    for entry in years.values():
        entry["months"].sort(key=lambda each: each["month"])
    return {"years": [years[year] for year in sorted(years)], "undated": undated}


#: A folder of the Recent view (recent_folders): its id, path (native), name, how many photos it holds directly, the Date
#: Taken of its newest and oldest (None for a folder of undated photos alone, which the view never lists).
RecentFolder = collections.namedtuple("RecentFolder", "id path name count newest oldest")


def recent_folders(conn, limit, offset=0, among=None):
    """([RecentFolder], more): the `limit` folders holding the photos taken last after the first `offset` of them (owner,
    2026-12-11: "seeing recent folders"; 2026-12-12: "show last X", Show more), newest first, and whether a folder comes
    after them: the photos walked by Date Taken, last first, down idx_photos_taken, each one's folder by photo_folder's
    key, until one folder past them is seen -- a SEARCH that stops, never a scan of photos --; then, in one statement, the
    folders' counts and dates. A photo with no Date Taken is no folder's reason to be listed. `among` (member_where's
    member: a tag alone, a person) walks only the photos holding it, so only the folders holding such a photo are listed;
    the planner then reads the item's photos by its own index and sorts them, at most its photos. On a viewer's
    connection (withhold) the photos it withholds are left out of both, so a folder of them alone is not listed."""
    extra, params = withheld_where(conn)
    if among is not None:
        narrowed = member_where(conn, among)
        if narrowed is None:
            return [], False
        extra, params = extra + " AND " + narrowed[0], params + tuple(narrowed[1])
    seen, known = [], set()
    walk = conn.execute("SELECT pf.folder_id FROM photos p JOIN photo_folder pf ON pf.photo_id = p.id"
                        " WHERE p.taken IS NOT NULL%s ORDER BY p.taken DESC, p.id DESC" % extra, params)
    for (folder_id,) in walk:
        if folder_id not in known:
            known.add(folder_id)
            seen.append(folder_id)
            if len(seen) > offset + limit:
                break
    walk.close()
    more = len(seen) > offset + limit
    seen = seen[offset:offset + limit]
    if not seen:
        return [], more
    counted = {row.id: row for row in _folder_spans(conn, "f.id IN (%s)" % _marks(seen), tuple(seen))}
    rows = store_roots.natives(conn, [counted[folder_id] for folder_id in seen], 1)
    return [RecentFolder(*row) for row in rows], more


def _folder_spans(conn, which, params):
    """[RecentFolder] of the folders `which` (a clause on `f`) names, in one statement: each one's count of photos held
    directly and its newest and oldest Date Taken (photos.taken; MIN and MAX leave the undated out), its path as the
    library holds it. The one reading of a folder's dates: Recent's (recent_folders) and the time clusters'
    (folders_taken_within). On a viewer's connection (withhold) the photos it withholds are in no count or date."""
    extra, more = withheld_where(conn)
    return [RecentFolder(*row) for row in conn.execute(
        "SELECT f.id, f.path, f.name, COUNT(*), MAX(p.taken), MIN(p.taken) FROM folders f"
        " JOIN photo_folder pf ON pf.folder_id = f.id JOIN photos p ON p.id = pf.photo_id"
        " WHERE %s%s GROUP BY f.id" % (which, extra), tuple(params) + more)]


def folders_taken_within(conn, first, before):
    """[RecentFolder] of every folder holding a photo taken from `first` up to `before` (photos.taken's spelling,
    "2026:11:22 00:00:00"; `before` not included), each with its whole count and dates, not those of the span alone, its
    path as the library holds it (paths' row form, as a gathering names its folder): the folders a gathering's time
    clusters may be offered to (tagpup.services.gather_clusters). In one statement, however many folders the span
    touches: the span read by a SEARCH of idx_photos_taken, each folder's photos by idx_photo_folder_folder."""
    return _folder_spans(conn, "f.id IN (SELECT pf2.folder_id FROM photos p2 JOIN photo_folder pf2"
                               " ON pf2.photo_id = p2.id WHERE p2.taken >= ? AND p2.taken < ?)", (first, before))


def folders(conn):
    """The library's folder tree with counts (derived.folder_tree); on a viewer's connection, less the photos it withholds,
    and without a folder that then holds none though it held some (its name says what is in it)."""
    tree = derived.folder_tree(conn)
    withheld = _withheld_photos(conn)
    if withheld is None:
        return tree
    less = dict(conn.execute("SELECT folder_id, COUNT(*) FROM photo_folder WHERE photo_id IN (%s) GROUP BY folder_id"
                             % withheld[0], withheld[1]))
    if not less:
        return tree
    by_id = {each["id"]: each for each in tree}
    held = {each["id"]: each["recursive"] for each in tree}
    for folder_id, count in less.items():
        here, seen = folder_id, set()
        while here in by_id and here not in seen:   # a damaged tree that loops ends the walk, as folder_tree's
            seen.add(here)
            by_id[here]["recursive"] -= count
            if here == folder_id:
                by_id[here]["direct"] -= count
            here = by_id[here]["parent_id"]
    return [each for each in tree if each["recursive"] > 0 or held[each["id"]] == 0]
