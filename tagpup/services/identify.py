"""Identify Faces, read: the photos still waiting, a photo's faces and who they resemble,
the queue of people with nameless faces, a person's grid of candidates, and the faces
ruled out. The Faces page's screen, which meets the real library head on: 225,000 faces.

These were the Faces page's handlers. Each opens the library read-only, reads what the screen
needs in one go, and returns it; the fingerprint of the faces table it read under comes
back beside anything worth caching (tagpup.jobs.identify keeps the caches). Every query
kept its shape: each was tuned against that library (docs/findings.md, #45, #49, #50).

`named()` is how a read gets every named face as unit vectors -- (ids, people, matrix), a Ref
(the node's id, the cached name) for each row --, built once per state of the table rather than per
click: reading all 35,758 of them from SQLite to answer one click cost half a second, every click.
People are told apart by the id of their node: two people called alike are two.
"""
import json
import logging
import math
import os

import numpy as np

from tagpup.core import clustering as face_rules
from tagpup.core import dates, vocabulary
from tagpup.core.result import NotFound
from tagpup.ml import grouping
from tagpup.services import people as people_service
from tagpup.services import photos as photos_service
from tagpup.services import roots as roots_service
from tagpup.store import db, faces, generations, people, person_ids, photos
from tagpup.store import library_view as view_store

logger = logging.getLogger(__name__)

#: How many unclustered faces a person's grid shows at once.
#:
#: They are capped because a person in many group photos can have tens of thousands of
#: unclustered candidates, and rendering a card for each one locks up the browser. The
#: cap keeps them reachable a screenful at a time; `has_more` tells the client there
#: are further faces behind it.
UNCLUSTERED_LIMIT = 500

# A photo's year as the Identify views show it: `photos.year`, or dates.UNKNOWN_YEAR.
shown_year = dates.shown_year


def _reading(library):
    return db.connect(db.readonly_uri(library.path), uri=True)


def _box(box_json):
    try:
        return json.loads(box_json) if box_json else []
    except Exception:
        return []


def fingerprint(library):
    """The faces table's fingerprint now (tagpup.store.faces.fingerprint)."""
    conn = _reading(library)
    try:
        return faces.fingerprint(conn)
    finally:
        conn.close()


def named_faces(library, key=None):
    """(fingerprint, (ids, people, matrix)): every face that carries a name, as unit
    vectors, with the person (a Ref) beside each; matrix None when nobody has been named yet.

    Not one averaged face per person: the diagnostics panel scores a candidate against
    the best single named face, and a suggestion that scored the same pair differently
    would be two numbers for one comparison on one screen. Averaging is also the more
    cautious of the two -- it drags down when somebody's named faces vary in light and
    angle, which at a cross-country meet they always do -- and that caution was costing
    real matches.

    The ids are carried so a caller can leave a particular face out of its own answer:
    the matrix is shared, so it cannot be rebuilt to exclude one row. The fingerprint is
    read first, on the same connection, so the matrix is stamped with a state no newer
    than its rows, in one read transaction with them: the photos stamp (decided_stamp), as each row carries its photo's era
    year, which Time Shift moves without touching a face. The rows carry the face model they were read under (FaceRows.key):
    the library's, or `key` (a Suggest run's, which its faces are compared by: a switch while it runs leaves it on the
    model it began with).
    """
    conn = _reading(library)
    try:
        db.begin(conn)
        stamp, key = _decided_stamp(conn), key or faces.model_key(conn)
        rows = face_rules.FaceRows.made(faces.for_named_matrix(conn, key), key)
    finally:
        conn.close()
    return stamp, rows


#: faces.name_source of a name a person gave a face, and so the only kind that stands for them.
DECIDED = "manual"


def decided_stamp(library):
    """What the named and decided faces and the queue are cached against: the faces fingerprint and the photos generation,
    which moves when a photo's keywords do (photo_people: the decided faces, the queue's people, docs/findings.md #58) or
    its Date Taken (each named face's era year). A person's grid is not: it takes up to a minute to build, and would be
    rebuilt after every photo written."""
    conn = _reading(library)
    try:
        return _decided_stamp(conn)
    finally:
        conn.close()


def _decided_stamp(conn):
    return (faces.fingerprint(conn), generations.value(conn, "photos"))


def decided_faces(library):
    """(stamp, (ids, people, matrix)): as named_faces, but only the faces a person decided --
    named by hand (name_source 'manual'), or on a photo whose keywords name the same person
    (photo_people, source 'keyword', compared by the node's id as people.rebuild lists them). A name
    automatch or clustering gave, that no keyword on its photo bears out, is a guess and is
    never what a later guess is compared with; automatch alone reads this matrix."""
    conn = _reading(library)
    try:
        db.begin(conn)   # one read transaction: the stamp, the keywords and the rows see one state
        stamp, key = _decided_stamp(conn), faces.model_key(conn)
        keywords = people.keyword_keys(conn)
        rows = face_rules.FaceRows.made(((face_id, person, blob, photo_id, year)
                           for face_id, person, blob, source, photo_id, year in faces.for_decided_matrix(conn, key)
                           if source == DECIDED or person.id in keywords.get(photo_id, ())), key)
    finally:
        conn.close()
    return stamp, rows


def _groups(people_of_rows):
    """{person id: (the id, [rows])} of a matrix's rows: a person is the node, so two people called alike are two groups."""
    groups = {}
    for row, person in enumerate(people_of_rows):
        groups.setdefault(person.id, (person.id, []))[1].append(row)
    return groups


def _closest_to_mean(ids, people_of_rows, matrix, skip=()):
    """{person: id of the face nearest the mean of that person's faces}, for each person not in `skip` (people as they travel:
    the id of their node). One pass over the matrix's rows: the people are grouped once and each
    group is read as a slice, so no group's mean is the size of the table. A tie goes to the lowest id."""
    if matrix is None or not len(ids):
        return {}
    ids = np.asarray(ids)
    chosen = {}
    for wire, rows in _groups(people_of_rows).values():
        if wire in skip:
            continue
        rows = np.asarray(rows)
        vectors = matrix[rows]
        centre = vectors.mean(axis=0)
        norm = np.linalg.norm(centre)
        scores = vectors @ (centre / norm) if norm else np.zeros(len(rows))
        best = np.flatnonzero(scores >= scores.max() - 1e-7)
        chosen[wire] = int(ids[rows[best]].min())
    return chosen


def representative_faces(decided, named):
    """{person: face id}: for each person the face most like them, to show beside the name (a person is the id of their node).

    The decided face (decided_faces: named by hand, or borne out by its photo's keyword)
    nearest the mean of that person's decided faces. A person none of whose faces is
    decided gets the face nearest the mean of their named ones; a person with neither
    (every named face unreadable or excluded) is absent. An excluded face is in neither
    matrix, so is never chosen. Both arguments are (ids, people, matrix) as the matrices
    are cached."""
    chosen = _closest_to_mean(*decided)
    chosen.update(_closest_to_mean(*named, skip=chosen))
    return chosen


#: How many faces of a person a hover shows (web/common/person-faces.js).
SAMPLE_FACES = 4


def _ranked_by_mean(ids, people_of_rows, matrix, limit):
    """{person: [up to `limit` face ids]}: each person's faces, the one nearest the mean of theirs
    first, as _closest_to_mean chooses it (a tie to the lowest id), the rest by the same
    closeness. One pass over the matrix, the people grouped once."""
    if matrix is None or not len(ids):
        return {}
    ids = np.asarray(ids)
    ranked = {}
    for wire, rows in _groups(people_of_rows).values():
        rows = np.asarray(rows)
        vectors = matrix[rows]
        centre = vectors.mean(axis=0)
        norm = np.linalg.norm(centre)
        scores = vectors @ (centre / norm) if norm else np.zeros(len(rows))
        # Closest first; faces as close as 1e-7 are one rank, the lowest id first.
        best = np.lexsort((ids[rows], -np.round(scores, 7)))
        ranked[wire] = [int(face_id) for face_id in ids[rows[best[:limit]]]]
    return ranked


def face_samples(decided, named, limit=SAMPLE_FACES):
    """{person: [face ids]}: up to `limit` faces to show of each person, the faces a person
    decided first (decided_faces: named by hand, or borne out by the photo's keyword), most
    like the person first, and, to fill the places left, their other named faces in the same
    order. A person with no readable face is absent. Both arguments are (ids, people, matrix)
    as the matrices are cached; an excluded face is in neither, so is never shown."""
    chosen = _ranked_by_mean(*decided, limit)
    for person, more in _ranked_by_mean(*named, limit).items():
        have = chosen.setdefault(person, [])
        have.extend(face_id for face_id in more if face_id not in have)
        del have[limit:]
    return chosen


def for_pages(library, by_person, withheld=None):
    """`by_person` ({person: value}, representative_faces' or face_samples') as the pages read it: keyed `id:<id>` by the id of
    the person's node, and only so (owner, 2026-10-10: the leaf is never identity). A name with no person node is nobody's and is
    left out, as is a person the tree no longer files. Read now from the tree. For a viewer (`withheld`,
    tagpup.web.state.withheld) a face on a photo of the hidden tag is left out (store.library_view.withheld_faces), as its
    crop answers 404, and a person left with none is absent, as one with no readable face is: the answers are cached for
    everyone, so the viewer's is taken from them, never kept."""
    everyone = people_service.directory(library)
    found = {"id:%d" % person: value for person, value in by_person.items() if everyone.of_id(person) is not None}
    if not withheld:
        return found
    conn = view_store.withhold(_reading(library), withheld)
    try:
        hidden = view_store.withheld_faces(conn, [face for value in found.values() for face in _faces_in(value)])
    finally:
        conn.close()
    shown = {}
    for person, value in found.items():
        kept = [face for face in _faces_in(value) if face not in hidden]
        if kept:
            shown[person] = kept if isinstance(value, list) else kept[0]
    return shown


def _faces_in(value):
    """The face ids of one person's value in for_pages: representative_faces' one id, face_samples' list."""
    return list(value) if isinstance(value, list) else [value]


# ---- The photos, and one photo ----------------------------------------------------------

def photos_waiting(library, show_matched=False):
    """Every photo with a face still unnamed, newest first, as the sidebar lists them;
    with `show_matched`, the photos whose faces are all named as well."""
    conn = _reading(library)
    try:
        rows = faces.photos_with_unnamed(conn, every=show_matched)
    finally:
        conn.close()
    listed = []
    for p_path, unmatched_count, matched_count, mtime, year_taken in rows:
        listed.append({
            "path": p_path,
            "filename": os.path.basename(p_path),
            "unmatched_count": unmatched_count,
            "matched_count": matched_count,
            "mtime": mtime if mtime is not None else 0.0,
            "year": shown_year(year_taken),
            "folder": os.path.dirname(p_path),
        })
    return listed


@roots_service.canonical_args("photo_path")
def photo_details(library, photo_path, named):
    """One photo for the panel: its people, tags, caption and year, and each face with
    how like the closest named face it is. A photo with no row still answers, with
    nothing on it: the panel opens on any file the page names. `size` is the pixel size
    the faces' boxes are in (_box_pixels). `id` is the photo's row's, by which the page asks for its file (at the remote
    door a path is refused, #4293), or None when it has none."""
    conn = _reading(library)
    try:
        key = faces.model_key(conn)
        photo_row = photos.details(conn, photo_path)
        face_rows = faces.in_photo_with_names(conn, photo_path, key)
        eras = faces.eras_of(conn, [row[0] for row in face_rows])   # where and when, for the years around it
        everyone = person_ids.Directory.read(conn)
    finally:
        conn.close()

    people, tags, caption, mtime, year_taken, photo_id = [], [], None, 0.0, None, None
    if photo_row:
        try:
            people = json.loads(photo_row[0]) if photo_row[0] else []
        except Exception:
            people = []
        try:
            tags = json.loads(photo_row[1]) if photo_row[1] else []
        except Exception:
            tags = []
        try:
            captions = json.loads(photo_row[2]) if photo_row[2] else []
            caption = captions[0] if captions else None
        except Exception:
            caption = None
        mtime = photo_row[3] if photo_row[3] is not None else 0.0
        year_taken, photo_id = photo_row[4], photo_row[5]

    # Every named face, from the matrix shared with face_matches. This read all of
    # them from SQLite on every click of a face card -- 35,826 rows, half a second --
    # for the one number per face shown beside it: how like the person it is most like each face is, asked of the one
    # gallery as the boxes and the strip ask it (FaceRows.likeness: of the years around its own, never a face of its own
    # photo, so never itself). It was a raw maximum over every named face: a named face showed 1.0, its own.
    known = face_rules.FaceRows.of(named()).under(key)
    asked = [(row[0], row[3]) for row in face_rows] if known[2] is not None else []
    alike = {}
    if asked:
        where = [eras.get(face_id, (None, None)) for face_id, _blob in asked]
        table = known.likeness(np.stack([face_rules.unit(np.frombuffer(blob, dtype=np.float32)) for _id, blob in asked]),
                               [year for _photo, year in where], [photo for photo, _year in where])
        alike = {face_id: float(value) for (face_id, _blob), value in zip(asked, table.max(axis=1, initial=-np.inf))
                 if np.isfinite(value)}

    found = []
    for fid, box_str, carried, _vector, excluded in face_rows:
        fname = carried.name if carried else None
        try:
            box = json.loads(box_str)
        except Exception:
            # Clean brackets and split if stored directly
            try:
                box = [int(x) for x in box_str.replace("[", "").replace("]", "").split(",")]
            except Exception:
                box = [0, 0, 0, 0]
        max_sim = alike.get(fid, 0.0)   # nobody named to compare: 0, as before
        # Excluded: the page counts a photo's unmatched faces from these, and an excluded
        # face is not one, as the list's counts say (docs/findings.md, #642, #655).
        found.append({"id": fid, "box": box, "name": fname,
                      "person": everyone.of_id(carried.id) if carried else None,
                      "max_similarity": max_sim, "excluded": bool(excluded)})

    return {
        "id": photo_id,
        "path": photo_path,
        "filename": os.path.basename(photo_path),
        "people": people,
        "tags": tags,
        "caption": caption,
        "faces": found,
        "year": shown_year(year_taken),
        "mtime": mtime,
        "size": photos_service.box_shape(photo_path)["size"],
    }


# ---- Who a face resembles -------------------------------------------------------------------

def _embedding_of(conn, face_id, key):
    """The face's vector under face model `key`; NotFound for no such face. Every face holds one under the library's
    model: a face is filed with its vector (store.faces.insert, journaled together), and none of the three libraries'
    faces lacks it (counted read-only 2026-10-28)."""
    row = faces.embedding_row(conn, face_id, key)
    if not row:
        raise NotFound("Face not found")
    return np.frombuffer(row[0], dtype=np.float32)


#: How many people a face's matches list (face_matches).
MATCHES = 5


def face_matches(library, face_id, named, withheld=None):
    """The five people a face most resembles, best first, each with the similarity and
    its band, and the `person` the name is (tagpup.services.people). Selecting a card asks this. For a viewer
    (`withheld`), a face on a photo of the hidden tag is NotFound, as an id the library has no face of, and a person filed
    under it is not among the five (store.library_view.withheld_nodes)."""
    conn = _reading(library)
    try:
        if view_store.withholds(conn, withheld, face_id=face_id):
            raise NotFound("Face not found")
        key = faces.model_key(conn)   # once: the face's vector, the named faces it is compared with and the cuts are its
        target_emb = _embedding_of(conn, face_id, key)
        where = faces.eras_of(conn, [face_id]).get(face_id, (None, None))
        everyone = person_ids.Directory.read(conn)
        unnamed = view_store.withheld_nodes(conn)
    finally:
        conn.close()
    cuts = face_rules.cuts_of(key)
    nearest = nearest_people(face_rules.FaceRows.of(named()).under(key), target_emb, face_id, limit=MATCHES + len(unnamed),
                             where=where)
    return [{"name": found.name, "person": everyone.of_id(found.id), "similarity": similarity,
             "band": cuts.band(similarity, margin)}
            for found, similarity, margin in nearest if found.id not in unnamed][:MATCHES]


def nearest_people(known, embedding, skip_id=None, limit=5, where=(None, None)):
    """[(person, similarity, margin)], the `limit` people most like `embedding`, best first, one entry a person, from `known`
    (named_faces' rows): each person's similarity is to their closest named face of the years around the face's own,
    never one of its own photo (`where`: its (photo id, year), faces.eras_of; clustering.FaceRows.likeness), and the
    margin is how much more like the face they are than the most alike of everyone else named
    (tagpup.core.clustering.margins: the best's over the second, the rest's behind the best). The boxes' list
    (face_matches) and the strip's suggestion (tagpup.services.faces.panel) both read it.

    The face `skip_id` is skipped rather than excluded from the matrix, which is shared and cannot be rebuilt per
    face; a face is not a suggestion for itself."""
    known = face_rules.FaceRows.of(known)
    _known_ids, known_people, matrix = known
    if matrix is None:
        return []
    by_person = known.by_person[0]
    photo, year = where
    table = known.likeness(np.asarray(embedding, dtype=np.float32)[None, :], [year], [photo], [skip_id])
    return [(known_people[by_person.first[column]], similarity, margin)
            for column, similarity, margin in face_rules.ranked(table[0].astype(np.float64), limit)]


class UnnamedFaces:
    """Every nameless face in play, for New Person: their ids, and their embeddings as a
    float16 matrix, the rows of faces named or excluded since it was read masked out.

    Opening New Person read all 190,000 of them from SQLite, 390 MB of embeddings, and
    took two to three seconds every time (docs/findings.md, #5). This is read once per
    state of the faces table and kept (tagpup.jobs.identify.unnamed_faces). float16
    halves what it holds, to about 190 MB for that library; it only chooses which faces
    to look at. Each is then scored from its row, in float32, as before.
    """

    #: Rows compared at once: a float32 copy of a slice, not of the whole matrix.
    SLICE = 8192

    def __init__(self, ids, matrix, largest_norm, key, gone=None):
        self.ids = ids
        self.matrix = matrix
        self.largest_norm = largest_norm
        #: The face model the vectors were read under (tagpup.store.faces.model_key): kept between requests, the pool is
        #: compared only with a face read under the same key (unnamed_like).
        self.key = key
        self.gone = gone if gone is not None else np.zeros(len(ids), dtype=bool)

    @classmethod
    def of(cls, rows, count=None, *, key):
        """From (id, embedding bytes) rows read under face model `key`, taken once and in order; `count` is how many
        there are, as counted before they were read.

        The float16 matrix is made to size and filled a slice at a time, so neither the
        rows nor a float32 copy of them are ever held whole. Built from a list of the rows
        through np.vstack and astype, a rebuild held about 1.15 GB of photo_index's
        190,000 faces at its peak, beside the pool it replaced. The rows hold a vector each
        (faces.unnamed_embeddings); one not as long as the first is left out."""
        if count is None:
            rows = list(rows)
            count = len(rows)
        ids = np.zeros(count, dtype=np.int64)
        matrix = None
        largest = 0.0
        filled = 0
        buffer, waiting = None, []

        def flush():
            nonlocal matrix, ids, filled, largest
            if not waiting:
                return
            part = buffer[:len(waiting)]
            largest = max(largest, float(np.max(np.linalg.norm(part, axis=1))))
            end = filled + len(waiting)
            if end > len(ids):   # more rows than counted: grow, rarely
                ids = np.concatenate([ids, np.zeros(end - len(ids), dtype=np.int64)])
                matrix = np.concatenate([matrix, np.zeros((end - len(matrix), matrix.shape[1]), dtype=np.float16)])
            ids[filled:end] = waiting
            matrix[filled:end] = part
            filled = end
            waiting.clear()

        for face_id, blob in rows:
            vector = np.frombuffer(blob, dtype=np.float32)
            if matrix is None:
                matrix = np.zeros((max(count, 1), len(vector)), dtype=np.float16)
                buffer = np.empty((cls.SLICE, len(vector)), dtype=np.float32)
            elif len(vector) != matrix.shape[1]:
                continue
            buffer[len(waiting)] = vector
            waiting.append(face_id)
            if len(waiting) == cls.SLICE:
                flush()
        if matrix is None:
            return cls(np.zeros(0, dtype=np.int64), np.zeros((0, 0), dtype=np.float16), 0.0, key)
        flush()
        if filled < len(ids):   # fewer than counted: faces without a vector under the library's model, or of another length
            ids, matrix = ids[:filled].copy(), matrix[:filled].copy()
        return cls(ids, matrix, largest, key)

    def without(self, face_ids):
        """The same faces less `face_ids`: those named or excluded since. The matrix is
        shared, not copied."""
        gone = self.gone | np.isin(self.ids, np.fromiter((int(f) for f in face_ids), dtype=np.int64))
        return UnnamedFaces(self.ids, self.matrix, self.largest_norm, self.key, gone)

    def near(self, target, might):
        """The ids of the faces whose likeness to `target` `might` accept (a function of
        the likenesses and the most they may be off by): every one it accepts, and
        perhaps a few just short. float16 rounds each value by at most one part in
        2,048, so a dot product moves by at most |row| |target| / 2,048; the slack is
        twice that, and a little for the smallest values."""
        if not len(self.ids):
            return []
        target = np.asarray(target, dtype=np.float32)
        slack = 2.0 ** -10 * self.largest_norm * float(np.linalg.norm(target)) + 1e-4
        likeness = np.empty(len(self.ids), dtype=np.float32)
        for start in range(0, len(self.ids), self.SLICE):
            part = self.matrix[start:start + self.SLICE].astype(np.float32)
            np.dot(part, target, out=likeness[start:start + len(part)])
        return self.ids[might(likeness, slack) & ~self.gone].tolist()


def unnamed_faces(library):
    """(fingerprint, UnnamedFaces) of the library now: the fingerprint read first, on
    the same connection, so the faces are stamped with a state no newer than theirs."""
    conn = _reading(library)
    try:
        # One read transaction: the fingerprint, the count and the rows see one state.
        db.begin(conn)
        stamp, key = faces.fingerprint(conn), faces.model_key(conn)
        count = faces.count_unnamed(conn)
        return stamp, UnnamedFaces.of(faces.unnamed_embeddings(conn, key), count, key=key)
    finally:
        conn.close()


def unnamed_like(library, face_id, unnamed=None, *, named):
    """{"matches": [...]}: the other nameless faces alike enough to be gathered for New
    Person without a look at each, best first (tagpup.core.clustering.Cuts.gathers_for_a_new_person, the library's
    face model's): as like the face as naming
    unasked asks, and by the margin a name is offered at more like it than like anyone named (`named()`, named_faces'
    matrix; the face is the new person's one face, everyone named the others it could be, tagpup.core.clustering.margins).

    `unnamed` gives the UnnamedFaces to look among, kept between requests
    (tagpup.jobs.identify.unnamed_faces); without it they are read now; `named` as face_matches'.
    Either way the faces it finds are read again by id and scored from their rows. Every vector compared is of one face
    model, the library's as the request began (`key`): a pool or named faces kept from before a switch gather nothing."""
    conn = _reading(library)
    try:
        key = faces.model_key(conn)
        target_emb = _embedding_of(conn, face_id, key)
    finally:
        conn.close()
    cuts = face_rules.cuts_of(key)
    pool = unnamed() if unnamed is not None else unnamed_faces(library)[1]
    if pool.key != key:   # read since under the other model: a switch committed during the request
        return {"matches": []}
    candidates = [fid for fid in pool.near(target_emb, cuts.might_name_unasked) if fid != face_id]
    if not candidates:
        return {"matches": []}
    conn = _reading(library)
    try:
        faces_rows = faces.unnamed_among(conn, candidates, key)
        eras = faces.eras_of(conn, [row[0] for row in faces_rows])
    finally:
        conn.close()

    known = face_rules.FaceRows.of(named()).under(key)
    vectors = np.stack([np.frombuffer(row[3], dtype=np.float32) for row in faces_rows]) if faces_rows else None
    margins = [math.inf] * len(faces_rows)   # nobody named: nobody else it could be
    if vectors is not None and known[2] is not None:
        where = [eras.get(row[0], (None, None)) for row in faces_rows]
        others = known.likeness(vectors, [year for _photo, year in where], [photo for photo, _year in where])
        margins = face_rules.margins(np.column_stack([vectors @ target_emb, others]))[:, 0].tolist()
    matches = []
    for (fid, photo_path, box_json, emb_bytes), margin in zip(faces_rows, margins):
        sim = float(np.dot(np.frombuffer(emb_bytes, dtype=np.float32), target_emb))
        if fid != face_id and cuts.gathers_for_a_new_person(sim, margin):
            matches.append({
                "id": fid,
                "photo_path": photo_path,
                "filename": os.path.basename(photo_path),
                "box": _box(box_json),
                "similarity": sim,
            })
    matches.sort(key=lambda match: (-match["similarity"], match["id"]))
    return {"matches": matches}


# ---- One person's faces, and the faces ruled out ---------------------------------------------

def person_faces(library, person, limit=100, page=1):
    """A page of a person's faces (`person`: the id of their node, or a tag path or a name; a name two people have is
    refused, naming their paths), each scored against their closest other face of the years around it, never one of its own photo
    (tagpup.core.clustering, #71), and flagged when the name looks wrong. A face with no other face to be compared with is not
    scored, its similarity None. A negative limit is no limit."""
    offset = (page - 1) * limit
    conn = _reading(library)
    try:
        try:
            found = person_ids.target(conn, person)
        except person_ids.PersonProblem as problem:
            people_service.translate(problem)
        if found[0] is None:
            raise NotFound("No person is called %s: reload the page." % found[1])
        ref = key = found[0]
        key_of_vectors = faces.model_key(conn)   # once: both reads of vectors are under it, and judged by its cuts
        total_count = faces.count_named(conn, ref)
        theirs = face_rules.FaceRows.made(faces.for_named_matrix(conn, key_of_vectors, ref), key_of_vectors)
        rows = faces.person_page(conn, ref, limit, offset, key_of_vectors)
        cuts = face_rules.cuts_of(key_of_vectors)
    finally:
        conn.close()

    # The page's faces against the person's, in one pass: of the years around each, never one of its own photo (the one
    # gallery, FaceRows.likeness_of).
    likenesses = iter(theirs.likeness_of(key, np.stack([face_rules.unit(np.frombuffer(r[5], dtype=np.float32)) for r in rows]),
                                         [r[8] for r in rows], [r[7] for r in rows]).tolist() if rows else ())

    found = []
    for r in rows:
        similarity = next(likenesses)
        similarity = similarity if similarity is not None and math.isfinite(similarity) else None   # nobody to compare
        found.append({
            "id": r[0],
            "photo_id": r[7],
            "photo_path": r[1],
            "filename": os.path.basename(r[1]),
            "box": _box(r[2]),
            "prob": r[3],
            "mtime": r[4] if r[4] is not None else 0.0,
            "year": shown_year(r[6]),
            # Shown as it is; whether the name looks wrong is decided here, not on the
            # page (tagpup.core.clustering.Cuts.looks_wrong, the library's face model's).
            "similarity": similarity,
            "possibly_wrong": cuts.looks_wrong(similarity),
        })

    has_more = (offset + len(found)) < total_count if limit >= 0 else False
    return {"faces": found, "total_count": total_count, "has_more": has_more,
            "page": page, "limit": limit}


def excluded(library, default_reason):
    """Every face marked as not a person, with its reason, so exclusions can be reviewed
    and undone; `default_reason` stands in for a row that has none."""
    conn = _reading(library)
    try:
        rows = faces.excluded_for_review(conn)
    finally:
        conn.close()
    found = []
    for r in rows:
        found.append({
            "id": r[0],
            "photo_id": r[7],
            "photo_path": r[1],
            "filename": os.path.basename(r[1]) if r[1] else "",
            "box": _box(r[2]),
            "prob": r[3],
            "mtime": r[4] if r[4] is not None else 0.0,
            "year": shown_year(r[5]),
            "reason": r[6] or default_reason,
            "similarity": 0.0,
        })
    return {"faces": found, "total_count": len(found)}


# ---- The queue ---------------------------------------------------------------------------

def _listed(people_json):
    """[(node id, name)] of a photo's people (faces.identify_candidates' JSON, [[id, name]]); none for text that is not. A row
    with no id (from before ids) is no person."""
    if not people_json:
        return []
    try:
        return [(tag_id, name) for tag_id, name in json.loads(people_json) if tag_id is not None]
    except Exception:
        return []


def queue(library):
    """(stamp, [{"name", "count", "unit", "photos", "person_id"}]): who is waiting to be identified,
    and how many faces. A person is the node of the tag tree: two people called alike are two entries, told
    apart by `person_id` (None for a bucket, and for a name no person is filed under). Counting only -- no clustering here.

    This used to run DBSCAN over every tag group and over the whole unknown group on
    each request. On a real library that is tens of thousands of 512-dimensional
    vectors per call, which made the queue effectively unopenable. Clustering is what
    the per-person view is for; the queue only needs to know who is waiting and how
    many photos they are waiting in.
    """
    conn = _reading(library)
    try:
        stamp = _decided_stamp(conn)
        unmatched_rows = faces.identify_candidates(conn)
        matched_by_photo = faces.names_by_photo(conn)
        excluded_count = faces.count_excluded(conn)
    finally:
        conn.close()

    tag_candidates, unknown_candidates, photo_unmatched_tags, labels = {}, [], {}, {}
    for r in unmatched_rows:
        # Only faces with a vector under the library's model are read (faces.identify_candidates): one without cannot take
        # part in identifying, so it is not waiting for anybody.
        photo_path, people_json = r[1], r[2]
        matched_keys = matched_by_photo.get(photo_path, set())
        unmatched_tags = []
        for tag_id, name in _listed(people_json):
            key = tag_id
            if key not in matched_keys:
                unmatched_tags.append(key)
                labels.setdefault(key, (tag_id, name))
        if unmatched_tags:
            photo_unmatched_tags.setdefault(photo_path, set()).update(unmatched_tags)
            for tag in unmatched_tags:
                tag_candidates.setdefault(tag, []).append(photo_path)
        else:
            unknown_candidates.append(photo_path)

    tag_photos = {tag: set(candidates) for tag, candidates in tag_candidates.items()
                  if len(candidates) >= 2}

    # Tags with a single unmatched candidate cannot form a group of their own. They
    # used to vanish from the UI entirely; they are surfaced under "Ungrouped" so that
    # every nameless face stays reachable. A face only belongs there when EVERY
    # unmatched tag on its photo is a single-candidate tag -- otherwise it is already
    # reachable under the tag that does form a group. This matches the rule the detail
    # view applies, so the count shown in the queue is the number of faces it opens.
    single_candidate_tags = {t for t, c in tag_candidates.items() if len(c) == 1}
    ungrouped_photos = set()
    for tag in single_candidate_tags:
        photo_path = tag_candidates[tag][0]
        photo_tags = photo_unmatched_tags.get(photo_path, set())
        if photo_tags and photo_tags <= single_candidate_tags:
            ungrouped_photos.add(photo_path)

    # Identify Faces counts faces throughout, because a face is the unit of work here:
    # one photo of a start line holds thirty, and clearing it is thirty decisions. The
    # sidebar used to count photos for people, faces for Excluded, and photos for
    # Unknown Faces -- three units in one list, so "710 photos" sat beside "4,739
    # faces" in the panel.
    people_counts = []
    for tag, candidates in tag_candidates.items():
        if len(tag_photos.get(tag, ())) > 0:
            tag_id, name = labels[tag]
            people_counts.append({"name": name, "count": len(candidates), "unit": "face",
                                  "photos": len(tag_photos[tag]), "person_id": tag_id})
    people_counts.sort(key=lambda x: x["count"], reverse=True)

    # Unknown Faces first, then Ungrouped, as the two catch-all buckets.
    if len(unknown_candidates) > 0:
        people_counts.insert(0, {
            "name": vocabulary.BUCKETS["unknown"],
            "count": len(unknown_candidates),
            "unit": "face",
            "photos": len(set(unknown_candidates)),
        })
    if len(ungrouped_photos) > 0:
        ungrouped_faces = sum(
            len(tag_candidates[tag]) for tag in single_candidate_tags
            if tag_candidates[tag][0] in ungrouped_photos)
        people_counts.append({
            "name": vocabulary.BUCKETS["ungrouped"],
            "count": ungrouped_faces or len(ungrouped_photos),
            "unit": "face",
            "photos": len(ungrouped_photos),
        })

    # Excluded faces take no part in identifying, but the bucket has to be reachable
    # from somewhere or an exclusion could never be reviewed or undone.
    if excluded_count:
        people_counts.append({
            "name": vocabulary.BUCKETS["excluded"], "count": excluded_count, "unit": "face"})
    return stamp, people_counts


# ---- One person's grid -----------------------------------------------------------------------

def _empty_grid():
    return {"faces": [], "total_count": 0, "has_more": False}


def is_bucket(name):
    """Is `name` one of the buckets of the queue (Unknown Faces, Ungrouped, Excluded) and not a person?"""
    return isinstance(name, str) and name in vocabulary.BUCKETS.values()


def grid(library, name, named, on_progress=None):
    """(fingerprint, payload): the nameless faces that are candidates for `name` -- or
    for the Unknown Faces and Ungrouped buckets -- grouped by resemblance, each group
    offered the person it most resembles, and the leftovers ranked and capped. `name` is a bucket, or the id of a person's
    node.

    The slow path of the screen, the better part of a minute on a real library.
    `on_progress(stage, fraction, message)` hears each stage as it starts and, while
    grouping, how far along it is; the stages are tagpup.jobs.identify's.
    """
    report = on_progress or (lambda stage, fraction, message: None)
    report("reading", 0.0, "Reading the faces still unnamed")

    conn = _reading(library)
    try:
        db.begin(conn)   # one read transaction: the stamp and the rows see one state, one face model's
        stamp, key = faces.fingerprint(conn), faces.model_key(conn)
        cuts = face_rules.cuts_of(key)
        # A person's grid reads the faces on the photos that name them, and only those photos' names: every candidate
        # below is one of those (seeking_keys), and other_unaccounted_names reads a candidate's own photo. A bucket reads all.
        one = None if is_bucket(name) else name
        unmatched_rows = faces.unnamed_for_matching(conn, key, one)
        matched_by_photo = faces.names_by_photo(conn, one) if unmatched_rows else {}
    finally:
        conn.close()
    if not unmatched_rows:
        return stamp, _empty_grid()

    # How many unmatched candidates each tag has library-wide, so "Ungrouped" can
    # recognise the tags that cannot form a group. Mirrors the queue listing.
    seeking_keys = set() if is_bucket(name) else {name}
    tag_candidate_counts = {}
    if name == vocabulary.BUCKETS["ungrouped"]:
        for r in unmatched_rows:
            for tag_id, tag_name in _listed(r[7]):
                key = tag_id
                if key not in matched_by_photo.get(r[1], set()):
                    tag_candidate_counts[key] = tag_candidate_counts.get(key, 0) + 1

    candidate_rows = []
    for r in unmatched_rows:
        photo_path = r[1]
        matched_names = matched_by_photo.get(photo_path, set())
        unmatched_tags = [tag_id for tag_id, _name in _listed(r[7]) if tag_id not in matched_names]

        if name == vocabulary.BUCKETS["unknown"]:
            # Photos with no unmatched tags
            if not unmatched_tags:
                candidate_rows.append(r)
        elif name == vocabulary.BUCKETS["ungrouped"]:
            # Faces whose photo names someone, but where that name has only this one
            # unmatched candidate in the whole library, so it can never form a group
            # of its own. Without this bucket these faces are unreachable.
            if unmatched_tags and all(
                    tag_candidate_counts.get(tag, 0) <= 1 for tag in unmatched_tags):
                candidate_rows.append(r)
        elif seeking_keys.intersection(unmatched_tags):
            candidate_rows.append(r)

    if not candidate_rows:
        return stamp, _empty_grid()

    # A group is offered a name from the value every screen offers one from
    # (tagpup.core.clustering.Cuts.is_offered, the library's face model's): below it a suggestion is more distraction
    # than help. The number is always shown, and its band says how sure it is.
    report("reading", 0.7, "Reading the faces already named")
    known = face_rules.FaceRows.of(named()).under(key)
    _known_ids, known_people, known_matrix = known
    # Every named face by person, the matrix in their order, as kept with the matrix (tagpup.core.clustering.FaceRows).
    by_person, grouped = known.by_person

    def suggest_for_all(centroids, where=None):
        """Who does each of these groups most resemble? Scored against the best single
        named face, matching the diagnostics panel exactly, so the badge on a card and
        the number in the panel cannot disagree: of the years around the face's own and never of its own photo, for a lone
        face (`where`: its (photo id, year) each); a group of faces is of many photos and years, and is compared with all.

        Answered for every group in one pass. The per-group version ran a (35,758 x
        512) matrix against one vector at a time, once per cluster: on this library
        6,151 of those, measured at 8.4s, for arithmetic BLAS does in a fraction of a
        second when handed the whole batch. Chunked, because the full product is
        groups x named faces and nobody needs all of it at once -- only its row maxima.
        """
        results = [(None, 0.0, None)] * len(centroids)
        if known_matrix is None or not len(centroids):
            return results
        block = np.asarray(centroids, dtype=np.float32)
        norms = np.linalg.norm(block, axis=1)
        usable = norms > 0
        block = np.where(usable[:, None], block / np.where(norms > 0, norms, 1)[:, None], block)
        chunk = 512
        for start in range(0, len(block), chunk):
            stop = min(start + chunk, len(block))
            # Each group against each person's closest named face: its best person, the likeness and the margin over the next.
            asked = (None, None) if where is None else ([year for _photo, year in where[start:stop]],
                                                       [photo for photo, _year in where[start:stop]])
            columns, scores, margins = face_rules.best_of(known.likeness(block[start:stop], *asked))
            for offset in range(stop - start):
                i = start + offset
                if not usable[i]:
                    continue
                score, margin = float(scores[offset]), float(margins[offset])
                results[i] = (known_people[by_person.first[columns[offset]]] if cuts.is_offered(score, margin) else None,
                              score, margin)
        return results

    def other_unaccounted_names(row):
        """Which other people the candidate's photo still has no face for. A photo naming
        two unaccounted people offers both its faces under both names, which is right but
        reads as noise until you are told why."""
        matched = matched_by_photo.get(row[1], set())
        return [tag_name for tag_id, tag_name in _listed(row[7])
                if tag_id not in matched and tag_id not in seeking_keys]

    # Each holds a vector under the library's model (faces.unnamed_for_matching).
    valid_rows, embs = list(candidate_rows), []
    for r in valid_rows:
        emb = np.frombuffer(r[5], dtype=np.float32)
        norm = np.linalg.norm(emb)
        embs.append(emb / norm if norm > 0 else emb)
    if not embs:
        return stamp, _empty_grid()

    embs = np.array(embs)
    report("grouping", 0.0, "Grouping %s faces that look alike" % format(len(embs), ","))

    # Group the candidates. The slow part of this screen by a wide margin, and the
    # reason it reports progress at all (tagpup.ml.grouping).
    labels = grouping.cluster_candidates(
        embs, cuts,
        on_progress=lambda done, total: report(
            "grouping", done / total if total else 1.0,
            "Grouping %s faces that look alike" % format(total, ",")))

    # Noise (label == -1) is kept rather than discarded: those faces are real and
    # still need a name, and dropping them silently made them unreachable from
    # anywhere in the UI. They are emitted last, as singletons, so the confident
    # groups stay at the top.
    cluster_groups, noise_indices = {}, []
    for idx, label in enumerate(labels):
        if label == -1:
            noise_indices.append(idx)
        else:
            cluster_groups.setdefault(label, []).append(idx)
    sorted_labels = sorted(cluster_groups.keys(), key=lambda l: len(cluster_groups[l]), reverse=True)

    # Each cluster's centre, and how much each of its members looks like it.
    cluster_centroids, cluster_sims_by_label = [], {}
    for label in sorted_labels:
        cluster_embs = embs[cluster_groups[label]]
        centroid = np.mean(cluster_embs, axis=0)
        cnorm = np.linalg.norm(centroid)
        if cnorm > 0:
            centroid = centroid / cnorm
        cluster_centroids.append(centroid)
        cluster_sims_by_label[label] = np.dot(cluster_embs, centroid)

    # Who each group looks like, from the faces already named, for every group at
    # once. The queue itself is keyword-driven and can only offer a name the photo
    # mentions, which is no help at all for a photo naming nobody.
    report("suggesting", 0.0,
           "Working out who %s groups resemble" % format(len(cluster_centroids), ","))
    cluster_suggestions = suggest_for_all(cluster_centroids)

    def card(r, similarity, cluster_id, cluster_name, suggested, global_idx):
        suggested_person, suggested_sim, suggested_margin = suggested
        suggested_name = suggested_person.name if suggested_person else None
        return {
            "id": r[0],
            "photo_id": r[8],
            "photo_path": r[1],
            "filename": os.path.basename(r[1]),
            "box": _box(r[2]),
            "prob": r[3],
            "mtime": r[4] if r[4] is not None else 0.0,
            "year": shown_year(r[6]),
            "similarity": similarity,
            "cluster_id": cluster_id,
            "cluster_name": cluster_name,
            "other_names": other_unaccounted_names(r),
            "suggested_name": suggested_name,
            "suggested_person_id": suggested_person.id if suggested_person else None,
            "suggested_similarity": round(suggested_sim, 3),
            "suggestion_strength": cuts.band(suggested_sim, suggested_margin) if suggested_name else None,
            "_emb_idx": global_idx,
        }

    cards = []
    for cluster_idx, label in enumerate(sorted_labels):
        cluster_sims = cluster_sims_by_label[label]
        for local_idx, global_idx in enumerate(cluster_groups[label]):
            cards.append(card(valid_rows[global_idx], float(cluster_sims[local_idx]), int(label),
                              "Cluster %d" % (cluster_idx + 1), cluster_suggestions[cluster_idx],
                              global_idx))

    # The unclustered faces, flagged so the UI can rank them lowest. Capped -- see
    # UNCLUSTERED_LIMIT. The person being sought is needed before the cap rather than
    # after it: ranking has to see every candidate to choose the strongest 500.
    unclustered_total = len(noise_indices)
    sought = set(seeking_keys)
    sought_columns = [column for column, person in enumerate(by_person.keys) if person in sought]
    of_sought = {}   # a face's (likeness, margin) to the person sought, by its index in embs

    def against_sought(indexes):
        """Each face's likeness to the person sought and its margin over everyone else named, as the card shows them: the
        sought columns of the one gallery's table (FaceRows.likeness, the years around the face's own, never its own
        photo), every face against everyone in one product a block (tagpup.core.clustering.margins)."""
        wanted = [i for i in indexes if i not in of_sought]
        for start in range(0, len(wanted), 512):
            block = wanted[start:start + 512]
            table = known.likeness(embs[block], [valid_rows[i][9] for i in block], [valid_rows[i][8] for i in block])
            alike = np.max(table[:, sought_columns], axis=1)   # a name two people share: the nearer
            ahead = np.nanmax(face_rules.margins(table)[:, sought_columns], axis=1)
            for i, likeness, margin in zip(block, alike.tolist(), ahead.tolist()):
                # None to compare with (each of theirs on its own photo): 0, as a face with nobody named.
                of_sought[i] = (round(float(likeness), 3) if np.isfinite(likeness) else 0.0, margin)
        return [of_sought[i][0] for i in indexes]

    def ranking(done, total):
        """How far ranking has got, said a block at a time: the step is about 44 s for Unknown Faces on photo_index, and
        a build given up (tagpup.jobs.identify.BuildStopped) hears it at a report."""
        report("ranking", done / total if total else 1.0,
               "Ranking %s faces that grouped with nothing" % format(total, ","))

    def ranked_by_sought(indexes):
        """Each face's likeness to the person sought, as against_sought gives it, compared with their faces alone
        (FaceRows.likeness, `only`): ranking every unclustered face needs no margin, and the product with every named face
        was most of a large person's first open. The margins are worked out for the cards shown (against_sought)."""
        found = []
        for start in range(0, len(indexes), 512):
            ranking(start, len(indexes))
            block = indexes[start:start + 512]
            table = known.likeness(embs[block], [valid_rows[i][9] for i in block], [valid_rows[i][8] for i in block],
                                   only=sought_columns)
            alike = np.max(table, axis=1)
            found.extend(round(float(each), 3) if np.isfinite(each) else 0.0 for each in alike.tolist())
        return found

    def against_anyone(indexes):
        """Each face's likeness to the person it most resembles, by the same table (the years around its own, never its
        own photo): what a bucket's card shows as `suggested_similarity`. -inf where nobody is left to compare."""
        found = []
        for start in range(0, len(indexes), 512):
            ranking(start, len(indexes))
            block = indexes[start:start + 512]
            table = known.likeness(embs[block], [valid_rows[i][9] for i in block], [valid_rows[i][8] for i in block])
            found.extend(np.max(np.where(np.isfinite(table), table, -np.inf), axis=1).tolist())
        return found

    # Rank the whole set, then take the top of it. This used to slice the first 500
    # off an unordered list and sort those, so with 4,739 unclustered faces the 500 on
    # screen were an arbitrary sample that happened to be sorted -- the strongest
    # matches in the other 4,239 were never shown, and no amount of clearing the
    # queue reached them because the next pass sliced the same way. A person sought: by the likeness the card then shows
    # and sorts by, so the 500 chosen are the 500 it would rank first (it was a raw maximum over every face of theirs, any
    # year and the face's own photo included, which let a face like their child face take an adult face's slot). Nobody
    # sought: by its likeness to the person it most resembles, as the card's suggested_similarity gives it.
    report("ranking", 0.0,
           "Ranking %s faces that grouped with nothing" % format(len(noise_indices), ","))
    ranked = list(noise_indices)
    if len(ranked) and (sought_columns or known_matrix is not None):
        score = np.asarray(ranked_by_sought(ranked) if sought_columns else against_anyone(ranked))
        ranked = [ranked[i] for i in np.argsort(-score, kind="stable")]

    report("building", 0.0, "Building the grid")

    # Each unclustered face is its own group of one, so its centroid is itself.
    shown_unclustered = ranked[:UNCLUSTERED_LIMIT]
    lone_suggestions = suggest_for_all(
        [embs[i] for i in shown_unclustered], [valid_rows[i][8:10] for i in shown_unclustered]) if shown_unclustered else []
    for position, global_idx in enumerate(shown_unclustered):
        cards.append(card(valid_rows[global_idx], 0.0, -1, "Unclustered",
                          lone_suggestions[position], global_idx))

    # Rank against the person being sought, where there is anything to rank against.
    # Until now `similarity` meant similarity to a face's own cluster centroid -- a
    # number about the crowd it arrived with, not about this person -- so a hundred
    # candidates came back in no useful order. Ranked, not filtered: two candidates
    # can both be genuinely this person in different photos (measured here: 0.826 and
    # 0.822 for one), so a cutoff would discard a real match to tidy the list.
    if sought_columns:
        # The band says how sure a card is the person: by its likeness to them and its margin over everyone else named.
        # Against the best of this person's faces of the years around the face's own, never one of its own photo, as the
        # boxes and the panel score it (FaceRows.likeness): it was a raw maximum over every one of their faces.
        against_sought([face["_emb_idx"] for face in cards])
        for face in cards:
            face["person_similarity"], margin = of_sought[face.pop("_emb_idx")]
            face["band"] = cuts.band(face["person_similarity"], margin)
        cards.sort(key=lambda x: x["person_similarity"], reverse=True)
    else:
        # Nobody named yet: how like its own group a face is, in the same bands; nobody else it could be, so no margin.
        for face in cards:
            face.pop("_emb_idx", None)
            face["band"] = cuts.band(face["similarity"], math.inf)
        cards.sort(key=lambda x: x["similarity"], reverse=True)

    return stamp, {
        "faces": cards,
        "total_count": len(cards),
        "unclustered_total": unclustered_total,
        "unclustered_shown": min(unclustered_total, UNCLUSTERED_LIMIT),
        "has_more": unclustered_total > UNCLUSTERED_LIMIT,
        "page": 1,
        "limit": -1,
    }
