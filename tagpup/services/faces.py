"""Naming faces, and taking them out of identity work: the Faces page's Identify Faces.

Each photo's people follow its faces through the faces store, which rebuilds them at
every write (tagpup.store.people.rebuild). Each action writes through the library's
write lock: most of them wrote on a connection of their own.

The Faces page caches its Identify Faces grids against a fingerprint of the faces table. The
actions that take faces out of the pool -- naming, excluding -- write through
tagpup.store.faces.accounted_write and return `fingerprints` (before, after) and
`face_ids` in details (`accounted` reads them), from which the page's server takes those
faces off its cached grids instead of rebuilding them. The rest move the fingerprint, and a
grid built before them is rebuilt.
"""
import collections
import functools
import json
import logging
import os

import numpy as np

from tagpup.core import clustering, orientation, paths, validation
from tagpup.files import images, shares
from tagpup.core.result import Conflict, NotFound, Refused, Result
from tagpup.services import days_changes, identify
from tagpup.services import people as people_service
from tagpup.services import photos as photo_files
from tagpup.services import thumbnails
from tagpup.store import db, face_tags, faces, faces_detected, person_ids, photos, removals
from tagpup.store import folders as store_folders
from tagpup.store import library_view as view_store

logger = logging.getLogger(__name__)

#: Why a face is excluded when no reason is given, why an ignored cluster's are, and every
#: reason one may be: the "exclusion reason" kind's (tagpup.core.validation).
DEFAULT_REASON = validation.DEFAULT_EXCLUSION_REASON
IGNORED_CLUSTER = validation.IGNORED_CLUSTER
EXCLUSION_REASONS = validation.EXCLUSION_REASONS


def who_is(library, person, result):
    """THE door of a face action for the person a request names: (the node's id, or -- for a typed name no person is filed
    under -- that name, which face_people.made makes the person of; the name to show) for `person`, the id of a node or a typed
    name. None, with `result` refused, for what is refused before anything else is asked: a name that is not a name, a name
    two people have, a group. NotFound for an id that is no person (merged or removed in another window; nobody is made of
    it)."""
    if isinstance(person, str) or person is None:
        # A name is a name: "People/Sam" is a tag, and names nobody (tagpup.core.validation).
        text = (person or "").strip()
        problem = validation.problem("name", text)
        if problem:
            result.refuse(problem)
            return None
        _library_there(library)
        try:
            found = people_service.resolve(library, text)
        except Refused as why:
            result.refuse(str(why))
            return None
        return (found.id, found.name) if found else (text, text)
    _library_there(library)
    try:
        found = people_service.resolve(library, person)
    except Refused as why:
        result.refuse(str(why))
        return None
    return found.id, found.name


def _decide(library, face_ids, write, label, accounted=False):
    """A person's face write of `write(conn)` on the faces `face_ids` (or `face_ids(conn)`), the photos of those it changed
    counted against their day (days_changes): a face write leaves no plan that would. What `write` returned; `accounted`,
    with the fingerprints either side (faces.accounted_write)."""
    def work(conn):
        if not accounted:
            db.begin(conn, immediate=True)
        ids = face_ids(conn) if callable(face_ids) else face_ids
        before = faces.planning(conn, ids)
        done = write(conn)
        after = faces.decisions_of(conn, ids)
        return done, [photo for face_id, (photo, _path, was) in before.items() if after.get(face_id) != was]

    if not accounted:
        done, changed = db.write_with_connection(library.path, work, label=label)
        days_changes.count(library.path, changed)
        return done
    (done, changed), before, after = faces.accounted_write(library.path, work, label)
    days_changes.count(library.path, changed)
    return done, before, after


def name_face(library, face_id, person):
    """Name one face as the person whose node is `person` (face_people.name_face makes a new person's node first, the tag
    first): an id that is no person is NotFound and makes nobody, a group is refused.

    A person chose this, so it is recorded as a manual decision: re-clustering re-derives
    every name from scratch and must not discard it -- also when the face already carries
    this person as an automatic one (a person confirming a guess: `changed` 1). Refused when
    somebody else's face in the photo already carries them; a Conflict for a face that
    has been excluded.
    """
    result = Result(attempted=1)
    who = who_is(library, person, result)
    if who is None:
        return result
    ref, person_name = who

    def name(conn):
        """(faces changed, why it is refused or None), decided in the write."""
        row = faces.rows(conn, [face_id]).get(face_id)
        if not row:
            raise NotFound("Face ID not found")
        photo_path, old, excluded = row
        # An excluded face has been ruled out of identity work; naming it leaves a face
        # that is both ruled out and claimed, which no view shows and no Undo reaches.
        if excluded:
            raise Conflict("Cannot match: this face is excluded. Restore it first to name it.")
        # Already this person: nothing to change but who decided -- an automatic name (clustering's, or a
        # photo's tag's, #788) a person now confirms becomes their decision, in the spelling it has.
        if old and person_ids.matches(old, person_ids.target(conn, ref)):
            return faces.confirm(conn, face_id), None
        if faces.named_elsewhere_in_photo(conn, photo_path, ref, face_id):
            return 0, "Cannot match: '%s' is already tagged on another face in this photo." % person_name
        faces.name(conn, [face_id], ref)
        return 1, None

    try:
        (changed, refused), before, after = _decide(library, [face_id], name, "name a face", accounted=True)
    except person_ids.PersonProblem as problem:
        people_service.translate(problem)
    if refused:
        result.refuse(refused)
        return result
    result.changed = changed
    result.details.update(face_ids=[face_id], fingerprints=(before, after))
    return result


def accounted(result):
    """[(face ids, fingerprint before, fingerprint after)] of a face action's own accounted write (its Result's `face_ids` and
    `fingerprints`, tagpup.store.faces.accounted_write), when it changed any: a list of one run, or none. What
    GridCache.forget_faces takes, as tagpup.services.face_batch.Unpooled.extend does."""
    fingerprints = result.details.get("fingerprints")
    return [(result.details["face_ids"], *fingerprints)] if fingerprints and result.changed else []


def check_nameable(library, face_id, person, refused, guesses_yield=False):
    """What name_face would refuse, asked before anything else is written (face_people writes the photo's tag first): the
    photo's path and the person the face carries now (a Ref, or None) when `face_id` can be named `person` -- also when it carries
    them already -- and None when it cannot, `refused` (a Result) saying why. With `guesses_yield` a face carrying the person as a
    guess does not refuse it (the caller gives the guess back: face_people.name_face, for a page that wrote the tag first).
    NotFound for a face that is not there, Conflict for one excluded. Reads only; name_face asks again under the write lock,
    which is the check that holds."""
    who = who_is(library, person, refused)
    if who is None:
        return None
    ref, person_name = who
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        row = faces.rows(conn, [face_id]).get(face_id)
        if not row:
            raise NotFound("Face ID not found")
        photo_path, old, excluded = row
        if excluded:
            raise Conflict("Cannot match: this face is excluded. Restore it first to name it.")
        if (not (old and person_ids.matches(old, person_ids.target(conn, ref)))
                and faces.named_elsewhere_in_photo(conn, photo_path, ref, face_id, decided_only=guesses_yield)):
            refused.refuse("Cannot match: '%s' is already tagged on another face in this photo." % person_name)
            return None
        return photo_path, old
    except person_ids.PersonProblem as problem:
        people_service.translate(problem)
    finally:
        conn.close()


def _nameable(conn, face_ids, ref, person_name, result):
    """The faces among `face_ids` that naming them `ref` (the person, as _who gives it; `person_name` is what to call them) would
    name, in order, decided on `conn` -- every check name_faces makes, so that a caller who writes the people's tags first
    (face_people) asks them before a file is written. Sets `result.details["skipped_excluded"]` and `["photos"]` ({face id: photo
    path} of the faces returned); refuses `result` (and returns None) when two of the faces are in one photo, or the person is
    already on another face of one of the photos."""
    # Read the selected faces once. Their path and current person were fetched three
    # times over, one query per face per pass: a selection of fifty was a hundred and
    # fifty round trips for fifty rows.
    selected, excluded_ids = {}, set()
    for row_id, (photo_path, current, excluded) in faces.rows(conn, face_ids).items():
        if excluded:
            excluded_ids.add(row_id)
        else:
            selected[row_id] = (photo_path, current)
    # An excluded face is left alone. Naming one leaves a face both ruled out and
    # claimed -- a page acting on a stale list of faces did exactly that.
    result.details["skipped_excluded"] = [fid for fid in face_ids if fid in excluded_ids]
    target = person_ids.target(conn, ref)
    face_ids = [fid for fid in face_ids if fid in selected and not person_ids.matches(selected[fid][1], target)]
    result.details["photos"] = {fid: selected[fid][0] for fid in face_ids}
    if not face_ids:
        return face_ids

    in_photo = {}
    for fid in face_ids:
        in_photo.setdefault(selected[fid][0], []).append(fid)
    for photo_path, fids in in_photo.items():
        if len(fids) > 1:
            result.refuse("Cannot match: Multiple selected faces in photo '%s' are being "
                          "assigned to '%s'." % (os.path.basename(photo_path), person_name))
            return None
        # By equality only. A LIKE retry this used to fall back on scanned every face
        # row per selected face -- nineteen seconds for a selection of fifty -- and
        # read an underscore in a file name as a wildcard.
        if faces.named_elsewhere_in_photo(conn, photo_path, ref, fids[0]):
            result.refuse("Cannot match: '%s' is already tagged on another face in photo "
                          "'%s'." % (person_name, os.path.basename(photo_path)))
            return None
    return face_ids


def nameable(library, face_ids, person):
    """What name_faces would do, decided and nothing written: a Result refused for what name_faces refuses, else with details
    `matched_ids` (the faces it would name, which a selection of thousands is asked once, before the people's tags are written),
    `skipped_excluded` and `photos`. name_faces asks again under the write lock, which is the check that holds."""
    result = Result(attempted=len(face_ids))
    who = who_is(library, person, result)
    if who is None:
        return result
    ref, person_name = who
    result.details.update(matched=0, matched_ids=[], skipped_excluded=[], photos={})
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        ids = _nameable(conn, face_ids, ref, person_name, result)
    except person_ids.PersonProblem as problem:
        people_service.translate(problem)
    finally:
        conn.close()
    if ids is not None:
        result.details["matched_ids"] = ids
    return result


def unname_face(library, face_id):
    """Take a face's name off. Unmatching a face card: a decision -- "this is nobody" --
    recorded as manual, so re-clustering does not put a name back."""
    _library_there(library)
    result = Result(attempted=1)

    def unname(conn):
        row = faces.rows(conn, [face_id]).get(face_id)
        if not row:
            raise NotFound("Face ID not found")
        photo_path, was, _excluded = row
        if was is None:
            return 0
        faces.unname(conn, [face_id])
        return 1

    result.changed = _decide(library, [face_id], unname, "unname a face")
    return result


def unname_faces(library, face_ids):
    """Take the names off many faces that carry none to write to a photo (a bulk assignment's plain faces): "this is nobody", a
    decision recorded as manual."""
    _library_there(library)
    result = Result(attempted=len(face_ids))

    def unname(conn):
        return faces.unname(conn, face_ids, "manual")

    result.changed = _decide(library, face_ids, unname, "unname faces")
    return result


def unname_photo(library, photo_path):
    """Take the names off every face in a photo. Unmatch All on a photo."""
    _library_there(library)
    result = Result(attempted=1)

    def unname(conn):
        return faces.unname_photo(conn, photo_path)

    result.changed = _decide(library, lambda conn: faces.ids_on(conn, photo_path), unname, "unname a photo's faces")
    return result


def exclude(library, face_ids, reason=None):
    """Take faces out of identity work: a crowd's passers-by, a crop that is no face.
    Ignoring a face or a cluster.

    Left in, they cluster, vote, and drag centroids around. Excluding is reversible and
    keeps the row, so the face still exists on the photo; it stops being a candidate for
    anyone. Any name it carried goes, with name_source left 'manual' so re-clustering
    cannot quietly put one back.

    `changed`: the rows excluded, not the ids sent. details: `face_ids`, `fingerprints`.
    Refused for a reason not in EXCLUSION_REASONS; none is DEFAULT_REASON.
    """
    _library_there(library)
    result = Result(attempted=len(face_ids))
    reason = (reason or "").strip().lower() or DEFAULT_REASON
    refused = validation.problem("exclusion reason", reason)
    if refused:
        result.refuse(refused)
        return result
    result.changed, before, after = _decide(
        library, face_ids, lambda conn: faces.exclude(conn, face_ids, reason), "exclude faces", accounted=True)
    result.details.update(face_ids=list(face_ids), fingerprints=(before, after))
    return result


def restore(library, face_ids):
    """Bring excluded faces back into identity work, unnamed and unclaimed.

    Only faces that are excluded: clearing name_source on any other face would unpin a
    manual name that re-clustering must not revise, and Undo after Ignore Cluster sends
    whatever ids it was given. `changed`: the faces restored.
    """
    _library_there(library)
    result = Result(attempted=len(face_ids))
    result.changed = _decide(library, face_ids, lambda conn: faces.restore(conn, face_ids), "restore faces")
    return result


def automatch_photo(library, photo_path, named):
    """Name each unnamed face in a photo that closely resembles one named face.
    Automatch on a photo. `named()` gives (ids, names, matrix) of the faces a person decided
    as unit vectors (tagpup.services.identify.decided_faces) -- never one automatch or
    clustering named that no keyword bears out, or a guess would be taken for a reference
    -- and is asked only when there are faces to match; a matrix of None names nobody.

    `changed`: the faces named. details as _automatch's."""
    return _automatch(library, named, photo_path=photo_path)


def automatch_folder(library, folder, named, rehearse=False):
    """Automatch every photo in a folder, and the folders under it. As automatch_photo.
    Re-examine this folder, in the Faces page.

    `rehearse`: decide by the same rules and write nothing -- what Re-examine asks before
    it names anyone. `changed` is then 0 and details say what would be named. Applying
    afterwards decides again: faces named, excluded or renamed in between change it.

    details: as _automatch's; applied, `remaining_counts` as well, each photo's faces still
    unnamed, keyed as stored.
    """
    result = _automatch(library, named, folder=folder, rehearse=rehearse)
    if rehearse:
        return result
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        result.details["remaining_counts"] = faces.unnamed_counts(conn, folder)
    finally:
        conn.close()
    return result


def remove_folder(library, folder, refused=None):
    """Take a folder's photos and faces out of the library -- the folders under it too.
    The photo files are never touched. This does discard face work for those photos,
    manual names and exclusions included, so the Result says what it cost.

    A folder a parent's add still covers (added with its subfolders: tagpup.store.folders)
    would stay the library's, and the next Suggest there would make it so again: it is put
    in the library's ignored folders, a journaled change of its settings, as the owner's
    own Ignore is (tagpup.services.settings.change). details["ignored"] says whether it was.

    `refused(conn)`, when given, is asked first inside the write, the library's write lock held: a sentence raises
    Conflict with it, nothing removed (tagpup.services.libraries.remove).

    details: `photos_removed`, `faces_removed`, `manual_lost`, `excluded_lost`, `ignored`.
    """
    from tagpup.services import settings   # settings reaches sync, which reaches the faces
    result = Result(attempted=1)

    def remove(conn):
        if refused is not None:
            db.begin(conn, immediate=True)
            why = refused(conn)
            if why:
                raise Conflict(why)
        return photos.remove_under(conn, folder)

    # Their thumbnails go with them (tagpup.services.thumbnails): the ids are read before the rows go.
    gone = thumbnails.ids_of(library, folder=folder)
    result.details.update(db.write_with_connection(library.path, remove, label="remove a folder"))
    result.changed = result.details["photos_removed"]
    thumbnails.forget(library, gone)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        still = store_folders.holds(conn, folder)
    finally:
        conn.close()
    result.details["ignored"] = False
    if still:
        change = settings.ignore_folder(library, folder)
        if change.ok:
            result.details["ignored"] = True
        else:
            result.fail(folder, "Removed, but a folder above it was added with its subfolders and it could not "
                                "be put in the ignored folders: %s" % change.message())
    logger.info("Removed %d photo(s) and %d face(s) under %s",
                result.details["photos_removed"], result.details["faces_removed"], folder)
    return result


def newest_face(library):
    """The highest id a face of `library` holds now (tagpup.store.faces.newest_id), read on a read-only connection: what the
    CLI's index reads as its turn on the graphics card begins and again before it lets it go, the bounds of the faces it
    made (automatch_new)."""
    _library_there(library)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return faces.newest_id(conn)
    finally:
        conn.close()


def automatch_new(library, after, upto):
    """What Re-examine would name among the faces whose ids are above `after` and at most `upto` (newest_face, read as an
    index began and as it ended: the faces that index made), decided by Re-examine's own matcher against the faces a
    person decided (identify.decided_faces), and written nowhere: no face, no row, no file (owner, DECISIONS 2026-10-23).
    The cut is the library's face model's (clustering.Cuts.names_unasked).

    `attempted`: the new faces looked at; details as _automatch's rehearsed (`faces`, the faces it would name), and
    `keyword_photos`: how many of those faces' photos carry a person's keyword that no face of theirs has
    (tagpup.store.face_tags.plan, its photos to be named), whom Name faces from tags or cluster-faces names."""
    result = _automatch(library, lambda: identify.decided_faces(library)[1], ids=(after, upto), rehearse=True)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        result.details["keyword_photos"] = face_tags.plan(conn, faces.photos_of(conn, after, upto)).counts["photos"]
    finally:
        conn.close()
    return result


def _automatch(library, named, photo_path=None, folder=None, rehearse=False, ids=None):
    """Automatch the unnamed faces in a photo, or under a folder, or between two face ids (automatch_new). A face is given the name of the named
    face it most resembles, when it may be named unasked (clustering.Cuts.names_unasked of the library's face model: the
    likeness and the margin over the next person), unless that name is already
    in its photo or proposed for two faces there.

    The faces are compared before the write lock is taken -- building the named matrix
    can take half a second, comparing thousands of faces a few seconds more -- and a face
    named or excluded meanwhile is left as it is, as is a face whose name no face carries
    any longer by the time of the write: its person was renamed, or unnamed everywhere,
    after the matrix was read, and writing the old spelling would bring back somebody
    who no longer exists.

    `rehearse`: decide on a read-only connection and write nothing.

    details: `dry_run`; `faces`, the faces named (or that would be); `photos`, the photos
    they are in; `people`, {name: faces} (two people called alike are counted under the one name, as it is shown);
    `renamed`, the faces left because their person had gone. The same keys whether rehearsed or applied, so the page can
    say how the two differ. Applied, `named_ids` too, {face id: person} of the faces written (the person's id)."""
    _library_there(library)
    result = Result(details={"dry_run": bool(rehearse), "faces": 0, "photos": 0, "people": {}, "renamed": 0})
    looked_at, proposed = propose_guesses(library, named, photo_path=photo_path, folder=folder, ids=ids)
    result.attempted = looked_at
    if not proposed:
        return result
    if rehearse:
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            chosen, gone = decide_guesses(conn, proposed)
            shown = _shown(conn, [person for _fid, person, _photo in chosen])
        finally:
            conn.close()
        done = [(person, face_photo) for _fid, person, face_photo in chosen]
    else:
        def write(conn):
            written = _write_guesses(conn, proposed)
            return written, [photo for photo, _path, _was in faces.planning(conn, list(written[2])).values()]

        (done, gone, named_ids, shown), changed = db.write_with_connection(library.path, write, label="automatch faces")
        days_changes.count(library.path, changed)
        result.changed = len(done)
        result.details["named_ids"] = named_ids
    result.details.update(faces=len(done), photos=len({face_photo for _person, face_photo in done}),
                          people=dict(collections.Counter(shown[person] for person, _photo in done)), renamed=gone)
    if not rehearse:
        result.details["photos_named"] = sorted({face_photo for _person, face_photo in done})
    return result


def _shown(conn, persons, known=None):
    """{person: the name to show} for the persons (the ids of their nodes) of a guess."""
    names = (known or person_ids.read(conn)).node_names
    return {person: names.get(person, str(person)) for person in persons}


def written_report(library, face_ids, folder):
    """What a Re-examine wrote, read back: {"people": {name: faces}, "photos": [photo path] of the faces among `face_ids` that
    carry a name now, "remaining_counts": each photo's faces still unnamed under `folder`}."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        rows = faces.rows(conn, list(face_ids))
        remaining = faces.unnamed_counts(conn, folder)
    finally:
        conn.close()
    named = [(path, person.name) for path, person, _excluded in rows.values() if person]
    return {"people": dict(collections.Counter(name for _path, name in named)),
            "photos": sorted({path for path, _name in named}), "remaining_counts": remaining}


def propose_guesses(library, named, photo_path=None, folder=None, ids=None):
    """(the number of unnamed faces looked at, {photo path: [(face id, person)]}): each unnamed face in a photo, or under a
    folder at any depth, or between two face ids (`ids`, tagpup.store.faces.unnamed), that may be named unasked after the named face it most resembles (clustering.Cuts.names_unasked,
    the library's face model's: the model the unnamed faces' vectors were read under, and the decided faces compared with
    them, clustering.FaceRows.under); the person is their id. Reads only; the compare happens before any write lock is taken.
    `named()` gives the decided faces (_automatch)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        key = faces.model_key(conn)
        unnamed = faces.unnamed(conn, key, photo_path=photo_path, folder=folder, ids=ids)
        eras = faces.eras_of(conn, [row[0] for row in unnamed])
    finally:
        conn.close()
    if not unnamed:
        return 0, {}
    known = clustering.FaceRows.of(named()).under(key)
    if known[2] is None:
        return len(unnamed), {}
    return len(unnamed), _closest_named(unnamed, known, clustering.cuts_of(key), eras)


def decide_guesses(conn, proposed):
    """([(face_id, person, photo)] to name, how many were left for a person gone) of `proposed`, decided on `conn`. A person is
    their id."""
    given = faces.people_given(conn, {person for found in proposed.values() for _fid, person in found})
    chosen, gone = [], 0
    for face_photo, faces_proposed in proposed.items():
        # Only the photos a person is proposed for, each by an index. Reading every
        # named face under the folder scanned the whole table inside the write lock,
        # and every other face action waited (docs/findings.md, #45).
        taken = {each.id for each in faces.people_in_photo(conn, face_photo)}
        # A person the owner took off this photo on purpose is not guessed onto another face of it (tagpup.store.removals).
        # By id, as face_tags._not_taken_off: two people called alike are two.
        taken_off = {each.id for each in removals.removed_people(conn, faces.nobody_in_photo(conn, face_photo)).values()}
        proposed_people = [person for _fid, person in faces_proposed]
        for face_id, person in faces_proposed:
            if proposed_people.count(person) > 1 or person in taken or person in taken_off:
                continue
            if person not in given:
                gone += 1
                continue
            chosen.append((face_id, person, face_photo))
    return chosen, gone


def _write_guesses(conn, proposed):
    """In a write: ([(person, photo)] named, how many left for a person gone, {face id: person} of the faces written, {person: the
    name to show})."""
    # The write lock first, then the reads it decides by: a rename committed by the
    # other app or the CLI between the guard and the first UPDATE was written under
    # the old spelling, the connection being in no transaction until it wrote
    # (docs/findings.md, #645).
    db.begin(conn, immediate=True)
    known = person_ids.read(conn)
    chosen, gone = decide_guesses(conn, proposed)
    # A bulk guess, not a per-face human decision, so it is left as an automatic
    # assignment that re-clustering may revise. Only the faces still unnamed and in
    # play are named, name_if_unnamed's guard, and only those are counted: in one write
    # whose photos are rebuilt once (faces.name_unnamed; docs/findings.md, #659).
    named = set(faces.name_unnamed(conn, {face_id: person for face_id, person, _photo in chosen}, known=known))
    return ([(person, face_photo) for face_id, person, face_photo in chosen if face_id in named], gone,
            {face_id: person for face_id, person, _photo in chosen if face_id in named},
            _shown(conn, [person for _fid, person, _photo in chosen], known))


#: How many unnamed faces are compared with every named face at once: a block of named x
#: this many similarities, 70 MB for 35,000 named faces.
COMPARE_BLOCK = 512


def _closest_named(unnamed, named, cuts, eras):
    """{photo: [(face_id, person)]} for each of `unnamed` (id, embedding, photo) whose closest
    named face of the years around its own, never one of its own photo (`eras`: faces.eras_of; FaceRows.likeness), it may
    be named after unasked (`cuts`, the face model's: clustering.Cuts). Compared a block at a time: one product per
    face made Re-examine on a folder of 2,600 photos and 9,400 unnamed faces, against
    36,000 named ones, take 32 to 47 seconds; a block at a time, 2 to 5. A face whose
    embedding is not the matrix's width is compared with nobody, where it failed the
    whole folder."""
    named = clustering.FaceRows.of(named)
    width = named[2].shape[1]
    usable = [(face_id, blob, face_photo) for face_id, blob, face_photo in unnamed
              if blob and len(blob) == width * 4]
    by_person = named.by_person[0]   # made once for the matrix (clustering.FaceRows)
    proposed = {}
    for start in range(0, len(usable), COMPARE_BLOCK):
        block = usable[start:start + COMPARE_BLOCK]
        vectors = np.stack([np.frombuffer(blob, dtype=np.float32) for _fid, blob, _photo in block])
        where = [eras.get(face_id, (None, None)) for face_id, _blob, _photo in block]
        # A row per unnamed face: the closest named face is found along a row, in memory
        # order. Down a column of the transposed product the argmax alone took 2.6 s.
        # Each face against each person's closest named face, and its best person's likeness and margin over the next.
        columns, likenesses, margins = clustering.best_of(named.likeness(
            vectors, [year for _photo, year in where], [photo for photo, _year in where]))
        for row, (face_id, _blob, face_photo) in enumerate(block):
            # As alike, and as far ahead of the next person, as naming a face with no one looking allows
            # (tagpup.core.clustering.Cuts).
            if cuts.names_unasked(float(likenesses[row]), float(margins[row])):
                proposed.setdefault(face_photo, []).append((face_id, by_person.keys[columns[row]]))
    return proposed


def _library_there(library):
    if not os.path.exists(library.path):
        raise NotFound("Database not found")


# ---- What TagPup's photo panel shows -------------------------------------------------------

#: What a photo's card says of its faces (web/tagpup/face-mark.js): each face in play is named, or one still waits for a
#: name. A photo with no face in play -- none, or only faces ruled out or in the background -- has no mark.
NAMED, UNNAMED = "named", "unnamed"


def mark_of(named, unnamed):
    """The face mark of a photo with `named` faces named and `unnamed` waiting for a name, None for neither. The open
    photo's card is marked again from its strip (`panel`'s faces, the same faces: web/tagpup/face-mark.js markOf)."""
    return UNNAMED if unnamed else NAMED if named else None


def _marks(rows):
    """{key: mark} of `rows`, (key, box JSON, named, width, height) a face in play: a nameless face in the background of its
    picture (clustering.is_background, the stored size) is not counted, as the photo's own strip leaves it out (panel)."""
    held = {}
    for key, box, named, width, height in rows:
        counts = held.setdefault(key, [0, 0])
        if named:
            counts[0] += 1
        elif not clustering.is_background(json.loads(box), (width, height)):
            counts[1] += 1
    return {key: mark for key, mark in ((key, mark_of(*counts)) for key, counts in held.items()) if mark}


def marks(conn, photo_ids):
    """{photo id: mark} of those of `photo_ids` that have one (mark_of): a library card's (services.library_view.cards)."""
    return _marks(faces.mark_rows(conn, photo_ids))


def marks_under(library, folder):
    """{paths.key of a photo: mark} of the photos under `folder` that have one: a folder's cards, as the page is sent them
    (tagpup.web.tagpup_routes.folder_scan). Read now, never kept with the folder's records, which a naming does not touch."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        rows = faces.mark_rows_under(conn, folder)
    finally:
        conn.close()
    return _marks((paths.key(path), box, named, width, height) for path, box, named, width, height in rows)


def panel(library, photo_path, named, withheld=None):
    """The faces detected on one photo, for the strip under its details and the boxes over
    it: {"faces", "total", "unmatched", "size", "shown_size"}, each face with its box, shown_box, area, name,
    the `person` that name is (tagpup.services.people), prob, exclusion, and for an unnamed one the
    first of the people the boxes list (identify.nearest_people over `named`, the shared matrix: its
    `known` function is read only if a face needs it) and `suggestion_person`, the same of it, and how alike. `size` is
    [width, height] of the pixels the boxes are in (the file as stored), or None when the file was not read (no box is
    drawn); `shown_size` the same picture as it is shown, turned by its Orientation, and each face's `shown_box` its box
    on it (tagpup.core.orientation.to_upright), both from the one look at the file (photos.box_shape) -- what TagPup's
    page draws, over the upright picture it serves. `box` and `size` stay as stored: the Faces page draws over the stored picture.

    The similarity is to the nearest single named face of that person, from the matrix
    `/api/face-matches` reads, so the strip and the boxes cannot disagree (#828). Below the value every screen offers a name from
    (tagpup.core.clustering.Cuts.is_offered, the library's face model's) the nearest name is noise, not a candidate:
    it was 0.5 here, which two strangers in three reach (docs/findings.md, #75).
    Named first, then by confidence, then largest first: the faces needing attention
    are the ones the eye should land on. An unnamed face in the background (clustering.is_background, on the photo's
    stored size, as the jobs ask it: the file's size is for drawing only) is left out (the people behind the subject); the
    library keeps it.

    For a viewer (`withheld`, tagpup.web.state.withheld) a photo of the hidden tag answers as one with no face, as its
    crops answer 404 (store.library_view.withholds), and a person filed under it is suggested for no face
    (store.library_view.withheld_nodes).
    """
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        key = faces.model_key(conn)   # once: the faces' vectors are read under it, and compared by its cuts
        rows = faces.in_photo_for_panel(conn, photo_path, key)
        if not rows or view_store.withholds(conn, withheld, face_id=rows[0][0]):
            return {"faces": [], "total": 0, "unmatched": 0}
        everyone = person_ids.Directory.read(conn)
        eras = faces.eras_of(conn, [row[0] for row in rows])   # where and when, for the years around it (FaceRows.likeness)
        stored = photos.picture_size(conn, photo_path)
        unnamed = view_store.withheld_nodes(conn)   # a viewer's: the people filed under the hidden tag
    finally:
        conn.close()
    shape = photo_files.box_shape(photo_path)
    found = _faces_shown(rows, eras, everyone, key, _named_under(named, key), stored, shape)
    for face in found:
        if face["suggestion_person"] and face["suggestion_person"]["id"] in unnamed:
            face.update(suggestion=None, suggestion_person=None, similarity=None)
    found.sort(key=lambda f: (f["name"] is None, -(f["similarity"] or 0.0), -f["area"]))
    size, turn = shape["size"], shape["turn"]
    return {"faces": found, "total": len(found),
            "unmatched": sum(1 for f in found if f["name"] is None and not f["excluded"]),
            "size": size, "shown_size": list(orientation.upright_size(size[0], size[1], turn)) if size else None}


def selection_suggestions(library, photo_paths, named):
    """Who the unnamed faces of the selected photos look like, for Organize's Suggested People: {photo path: [{"person":
    {id, name, tag}, "name", "similarity"}]}, one entry a person a photo (its most alike face), the same people at the
    same cut the photo's own faces strip offers (`panel`'s faces, by one code). A face whose nearest is a name and no
    person is left out: a name alone is nobody to put on a photo. A photo with no such face is not in the answer.

    One read of the library for every photo, and the named faces read once, on the first face that needs them. No file
    is looked at: the faces left out of a photo's own strip (clustering.is_background) are left out here by the size its
    row stores."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        key = faces.model_key(conn)
        held = {}
        for path in photo_paths:
            rows = faces.in_photo_for_panel(conn, path, key)
            if rows:
                held[path] = (rows, faces.eras_of(conn, [row[0] for row in rows]), photos.picture_size(conn, path))
        everyone = person_ids.Directory.read(conn) if held else None
    finally:
        conn.close()
    known, answer = _named_under(named, key), {}
    for path, (rows, eras, stored) in held.items():
        best = {}
        for face in _faces_shown(rows, eras, everyone, key, known, stored):
            who = face["suggestion_person"]
            if who and (who["id"] not in best or face["similarity"] > best[who["id"]]["similarity"]):
                best[who["id"]] = {"person": who, "name": who["name"], "similarity": face["similarity"]}
        if best:
            answer[path] = list(best.values())
    return answer


def _named_under(named, key):
    """The named faces under the face model `key`, read from `named` on the first call only (a photo whose faces are all
    named never reads them)."""
    return functools.cache(lambda: clustering.FaceRows.of(named()).under(key))


def _faces_shown(rows, eras, everyone, key, known, stored, shape=None):
    """The faces of one photo as the panel shows them (see `panel`), from its rows (faces.in_photo_for_panel) and
    their eras, `everyone` the people directory, `known` the named faces under `key` (_named_under), `stored` the photo's
    size as its row stores it (photos.picture_size): the unnamed faces in the background of it (clustering.is_background)
    are left out; and `shape`, the one look at the file (photo_files.box_shape), when the boxes are to be drawn."""
    cuts = clustering.cuts_of(key)
    size, turn = (shape["size"], shape["turn"]) if shape else (None, None)
    found = []
    for face_id, box_json, carried, prob, emb, excluded, reason in rows:
        name = carried.name if carried else None
        box = json.loads(box_json)   # four numbers, as detection records it (clustering.is_background)
        # A face nobody is named, behind the subject (clustering.is_background): not in the answer, so no box, no card and
        # no Add all for it. A named face stays whatever its size.
        if name is None and not excluded and clustering.is_background(box, stored):
            continue
        suggestion = suggested = similarity = None
        if name is None and not excluded:
            for suggested, alike, margin in identify.nearest_people(known(), np.frombuffer(emb, dtype=np.float32), face_id, 1,
                                                                    eras.get(face_id, (None, None))):
                if cuts.is_offered(alike, margin):
                    suggestion, similarity = suggested.name, round(alike, 4)
                else:
                    suggested = None
        found.append({
            "id": face_id, "box": box,
            "shown_box": orientation.to_upright(box, size[0], size[1], turn) if size else None,
            "area": (box[2] - box[0]) * (box[3] - box[1]),
            "name": name, "person": everyone.of_id(carried.id) if carried else None, "prob": prob,
            "excluded": bool(excluded), "excluded_reason": reason,
            "suggestion": suggestion if name is None else None,
            "suggestion_person": everyone.of_id(suggested.id) if name is None and suggested else None,
            "similarity": similarity if name is None else None,
        })
    return found


# ---- The faces detection finds ---------------------------------------------------------
#
# What indexing and Suggest record of the faces a face model found in a photo
# (tagpup.ml.scrfd_adaface), and the named faces a new one is compared with. PhotoIndex held a
# wrapper for each (docs/ARCHITECTURE.md, phase 5.5).

def vector_bytes(embedding):
    """A face model's vector as a face's vector is stored: float32 bytes (the index and Suggest)."""
    return np.array(embedding, dtype=np.float32).tobytes()


def _insert_detected(conn, photo_path, face, model):
    """A face as the face model found it: unnamed (a detection names nobody; its photo's tag may name it after: face_tags),
    its vector filed under `model`, the key of the face model that found it (its `key`). Refused for a clip, by its name
    (store.photos.refuse_faces_on)."""
    faces.insert(conn, photo_path, face.get("box", []), vector_bytes(face["embedding"]), model=model,
                 crop=face.get("crop_image"), prob=face.get("prob"), kind=images.kind_of(photo_path))


def detector_of(model):
    """The name the detections of face model `model` are recorded under (tagpup.store.faces_detected): the settings the
    model says (its `detector`: the model's key, tagpup.ml.scrfd_adaface.ScrfdAdaFace). The one name of it, for the
    write (the index, Suggest) and the read (Suggest's "detected before")."""
    return faces_detected.detector(model.detector())


def detector_named(faces):
    """The name detector_of gives the face model that the library settings `faces` (LibrarySettings.faces) name, with no
    model made: what the index asks which photos were never examined with, before it knows it has a photo to work out."""
    return faces_detected.detector(validation.face_detector(faces["model"]))


def ran(detected):
    """Did the detection that returned `detected` run to the end (tagpup.ml.scrfd_adaface.NotDetected)?"""
    return not getattr(detected, "failed", False)


def _record_detection(conn, photo_path, detector, detected):
    """Record that `detector` ran on the photo and what it found, unless it failed. The
    caller commits."""
    if detector is None or not ran(detected):
        return 0
    return faces_detected.record(conn, photo_path, detector, shares.read_stamp(photo_path), len(detected),
                                 kind=images.kind_of(photo_path))


def record_detected(db_path, photo_path, detected, *, model, detector=None):
    """Record the faces found in a photo only when it has none yet, their vectors under `model`, the key of the face model
    that found them (tagpup.ml.scrfd_adaface.ScrfdAdaFace.key): never the library's setting, which may have moved since. Returns rows
    inserted.

    Never deletes: record_batch(overwrite=True) clears the photo's rows first, which would discard
    manual names and exclusions. This is for callers that detected faces as a side
    effect of doing something else (the suggester) and want to keep the work without
    disturbing anything already recorded.

    Given the `detector` that ran (detector_of), that it ran is recorded -- faces found or
    not -- so the photo is not detected again (tagpup.store.faces_detected, #773); a
    detection that failed (ran) is not recorded.

    On a connection of its own: callers run inside worker pools, and sharing one sqlite
    connection across threads is how "objects created in a thread" errors and lock
    contention start. Raised on inside the write, not swallowed: its retry waits out a
    locked database, and returning 0 before the retry saw the error lost a photo's faces
    for good.
    """
    if not ran(detected):
        return 0
    if not detected:
        # Detection ran and found no face: no face to record; that it ran is recorded, given its detector.
        if detector is None:
            return 0

        def none_found(conn):
            _record_detection(conn, photo_path, detector, detected)
        db.write_with_connection(db_path, none_found, label="faces detected in %s" % os.path.basename(photo_path))
        return 0

    def insert(conn):
        _record_detection(conn, photo_path, detector, detected)
        if faces.count_for_photo(conn, photo_path) > 0:
            return 0  # already recorded; leave it alone
        inserted = 0
        for face in detected:
            if face.get("embedding") is None:
                continue
            _insert_detected(conn, photo_path, face, model)
            inserted += 1
        if inserted:
            face_tags.name_paths(conn, [photo_path])   # the photo's person tag names its face (#788)
        return inserted

    try:
        return db.write_with_connection(
            db_path, insert, label="recording faces for %s" % os.path.basename(photo_path))
    except Exception as e:
        # Only once the retries are spent. Losing the faces for a photo is not a
        # warning-shaped event: they are gone until it is indexed again.
        logger.error(
            "Detected faces for %s were NOT saved (%s). Re-index this folder to "
            "recover them.", photo_path, e
        )
        return 0

def forget_for_new_picture(db_path, photo_path):
    """Forget the faces of a photo whose picture changed -- a crop, any edit of its pixels, told by its decode's
    fingerprint differing from its fingerprint row (photo_fingerprints.same_picture): their crops and vectors and every
    record of a detector's look at it, as a quarter turn forgets them (tagpup.services.rotation), and here their rows
    too -- a turn keeps its rows and turns their boxes, but these boxes are another picture's, never kept on the new one
    (owner, 2026-10-27; docs/PLAN_KEEP_IN_STEP.md, scenario 4).

    The fingerprint's key (images.FINGERPRINT_KEY) is one today: a change of it makes every stale photo's decode
    another picture, and forgets its faces, so a key change must come with a migration decision (the owner's).

    In a write of its own, before its new vector is kept (and so before the new picture is detected, or with
    --skip-faces): a run stopped at any point after it, or a batch whose write fails, leaves the photo
    never examined, which the next index detects (photo_fingerprints.owed), and its batch's record_batch records the
    new faces as a photo with none. Kept first, a stop before this write would leave a current vector on the old
    faces, never owed again. Its person tags name them again (#788); a name or
    an exclusion given by hand goes with its face (accepted, owner 2026-10-27). Returns the face rows removed."""
    def forget(conn):
        removed = faces.remove_for_photo(conn, photo_path)
        faces_detected.forget(conn, photo_path)
        return removed
    return db.write_with_connection(db_path, forget, label="faces of the new picture of %s" % os.path.basename(photo_path))


def record_batch(conn, batch, *, model, overwrite=False, detector=None):
    """Record the faces found in a batch of photos ({path: faces}) in one transaction, their vectors under `model`, the key
    of the face model that found them (tagpup.ml.scrfd_adaface.ScrfdAdaFace.key).

    By default a photo that already has face rows is left alone. Those rows carry
    assigned names, manual overrides, exclusions and cached crops, and re-detection
    produces none of that -- so replacing them silently discards curation. Re-indexing
    a folder used to do exactly that, which mattered little while only tagged photos
    were indexed and matters a great deal now that every photo is.

    Pass overwrite=True to force re-detection, accepting the loss. Without a connection,
    nothing. Given the `detector` that ran (detector_of), that it ran on each photo is
    recorded, faces found or not (tagpup.store.faces_detected, #773), unless it failed.
    """
    if conn is None or not batch:
        return
    try:
        db.begin(conn)
        recorded = []
        for photo_path, detected in batch.items():
            if not overwrite and faces.count_for_photo(conn, photo_path) > 0:
                _record_detection(conn, photo_path, detector, detected)
                continue
            # Recorded after the old faces go: removing a photo's faces forgets that they were detected.
            faces.remove_for_photo(conn, photo_path)
            _record_detection(conn, photo_path, detector, detected)
            for face in detected:
                _insert_detected(conn, photo_path, face, model)
            if detected:
                recorded.append(photo_path)
        # The photos' person tags name their faces (#788), once the batch's faces are all there.
        face_tags.name_paths(conn, recorded)
        conn.commit()
    except Exception as e:
        logger.error(f"Error saving faces batch to SQLite: {e}")
        conn.rollback()
        raise e


def named_counts(library, folder=None):
    """{"named", "unnamed"}: the faces in play (not excluded) that have a name and those that have none, in the whole
    library or in the photos under `folder` at any depth. A look; a library that cannot be read raises."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        named, unnamed = faces.named_and_unnamed(conn, folder)
    finally:
        conn.close()
    return {"named": named, "unnamed": unnamed}
