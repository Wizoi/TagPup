"""A gathering's files taken into holding, and its approved ones imported into its event folder with where each came
from (docs/plans/event-gathering.md, F2; the holding area is tagpup.files.holding, the rows tagpup.store.gather).

    taken = gather_import.take_in(gather_path, gathering_id, contributor_id, "drop", stream, "IMG_0412.jpg")
    result = gather_import.import_approved(library, fields, gather_path, gathering_id, indexing=queue)

**Taking in** (take_in): every source hands its bytes here. They are written to a part, hashed as written, and claimed
under their hash in the transaction of the gather file that adds the candidate, so a release (release) cannot come
between the file held and the candidate that wants it. One sender's two arrivals of one file are one candidate; another
sender's same bytes are a candidate of their own, sharing the held file (the duplicate check, F3, stacks them).

**Importing** (import_approved), each approved candidate in three steps, each resumed by the next import if one is cut
off:
1. Placed, under the lock of changes of photo files (file_changes.exclusively): a name in the folder that no file and no
   row holds -- its sent name, else `name (2).jpg` and so on -- the held file copied to a part beside it and renamed
   into place whole (holding.copy_into), its row made unread (store.photos.ensure_row: the index reads it whole, its
   vectors and faces too), and the candidate recorded placed with that row's id (gather_imports.placed). A crash
   between the rename and that record leaves a file of the held bytes at the name: the next import takes it as its own
   (its hash) and places nothing again.
2. Its fields written, through the one write path (file_changes.write_fields, journaled as a save: undone as one): the
   approved tags added to those it holds, the approved title, the caption -- into a photo whose title, approved or its own, is not empty; a caption on a photo
   with none would be shown as its title (tagging.CAPTION_NEEDS_TITLE), and a clip's caption is not written
   (fields.CLIP_WRITES): either is said, kept in the candidate -- and its sent name as the name it had before
   (PreservedFileName), when it holds none.
3. Ended: the candidate imported and its provenance written, in one transaction of the gather file, once its file
   holds what it was to hold; the held file removed in that transaction when no other candidate wants it.

Refused, nothing placed: a gathering of another library; a backfill (no folder) with no folder named; a folder the
library does not hold; a folder not there (renamed or moved outside TagPup: the owner points the gathering at it again;
the plan's decision); one on a share that does not answer; one the index queue covers (`indexing`, the library's
IndexQueue: its index or bake writes the folder's files; the import is asked again once it ends). A share that stops
answering part way stops the import at that candidate: those before it are imported, it and the rest stay approved,
nothing half written at their names. Candidates are named by id in what is reported, never by path.
"""
import json
import logging
import os
import sqlite3
import time

from tagpup.core import fields as core_fields, paths, validation, vocabulary
from tagpup.core.result import Result
from tagpup.files import holding, images, names, shares
from tagpup.services import file_changes, tagging
from tagpup.store import db, folders, gather, gather_imports, photos
from tagpup.store import roots as store_roots

logger = logging.getLogger(__name__)

#: The holding area's folder, beside the gather file.
HOLDING = "holding"
#: The change the import's write of tags, caption and sent name is in the library's journal: a save's, undone as one.
OPERATION = "save photo"
#: What the write reads of a photo, and of a clip (fields.asked_of_a_clip: a clip's write is of its tags and name).
PHOTO_READ = tuple(dict.fromkeys(tagging.KEYWORD_READ + tuple(core_fields.title_fields(""))
                                 + core_fields.HELD_CAPTION_FIELDS + (core_fields.PRESERVED_NAME,)))
CLIP_READ = tuple(core_fields.asked_of_a_clip(tagging.KEYWORD_READ + tuple(core_fields.title_fields(""))
                                              + (core_fields.CLIP_TITLE, core_fields.PRESERVED_NAME)))

NO_GATHERING = "There is no such gathering."
OTHER_LIBRARY = "This gathering belongs to another library: open that library to import it."
NAME_A_FOLDER = "Choose the folder to import into: this gathering has no event folder."
NOT_HELD = "The folder is not one of the library's: add it to the library first."
FOLDER_GONE = ("The event folder is not where it was: it may have been renamed or moved outside TagPup. Point the "
               "gathering at the folder again, then import.")
INDEXED_NOW = "The folder is being indexed: import again when the index has finished."
NOT_A_KIND = "Only photos and videos can be taken in."
NO_NAME = "A file is taken in with the name it was sent under."
SEEN = "This file was taken in already."
CAPTION_UNTITLED = "its caption was not written: a caption needs a title, and the photo has none"
CAPTION_OF_A_CLIP = "its caption was not written: TagPup does not write a video's caption"
COPY_FAILED = "it could not be copied into the folder (%s); it stays approved, to import again"
HELD_CHANGED = "its held file no longer holds what was received; it stays approved"
ROW_GONE = "its photo was taken out of the library before its import ended; import again to place it again"
NOT_WRITTEN = "its tags were not written (%s); it stays approved, to import again"


def holding_folder(gather_path):
    """The holding area of the home whose gather file is `gather_path`."""
    return os.path.join(os.path.dirname(gather_path), HOLDING)


def now():
    """This instant as the gather file keeps one."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---- taking in ----

def take_in(gather_path, gathering_id, contributor_id, source, stream, original_name, kind=None, remote_id=None,
            account_id=0, taken_at=None, at=None):
    """Take the bytes of `stream` into holding as a candidate of `gathering_id` sent by `contributor_id` through `source`
    under `original_name` (its kind, 'photo' or 'video', by that name unless given). A Result: details `candidate` (its
    id), `new` (False: this sender sent these bytes already), `sha256`, `size`. Refused, nothing held, for a name of
    no photo or clip, and for a remote id the gathering has from that source and account already (SEEN). Raises the
    OSError of a write to the holding area that failed, and whatever the stream raised."""
    result = Result(attempted=1)
    if not original_name:
        result.refuse(NO_NAME)
        return result
    kind = kind or images.kind_of(original_name)
    if kind is None:
        result.refuse(NOT_A_KIND)
        return result
    folder = holding_folder(gather_path)
    part = holding.receive(folder, stream)
    at = at or now()

    def work(conn):
        held_name = holding.claim(folder, part)
        found = gather_imports.taken_in(conn, gathering_id, contributor_id, part.sha256)
        if found is not None:
            return found, False
        return gather_imports.add_received(conn, gathering_id, contributor_id, source, held_name, part.sha256,
                                           part.size, kind, os.path.basename(original_name), at, remote_id=remote_id,
                                           account_id=account_id, taken_at=taken_at), True
    try:
        candidate_id, new = gather.write(gather_path, work)
    except sqlite3.IntegrityError:
        holding.drop(part.path)
        release(gather_path, [], [part.sha256])
        result.refuse(SEEN)
        return result
    result.changed = int(new)
    result.details.update(candidate=candidate_id, new=new, sha256=part.sha256, size=part.size)
    return result


def release(gather_path, candidate_ids, held_names=()):
    """Remove the held files of `candidate_ids` (rejected or imported ones), and `held_names`, that no candidate wants
    any more, in the gather file's write transaction: an arrival of the same bytes waits for it. The number removed."""
    folder = holding_folder(gather_path)

    def work(conn):
        unwanted = gather_imports.unwanted(conn, gather_imports.held_names_of(conn, candidate_ids) + list(held_names))
        return sum(holding.remove(folder, name) for name in unwanted)
    return gather.write(gather_path, work)


# ---- importing ----

class _Candidate:
    """An approved candidate as the import reads it (gather_imports.approved)."""

    def __init__(self, row):
        (self.id, self.contributor_id, self.source, self.remote_id, self.held_name, self.original_name, self.sha256,
         self.size, self.kind, tags, self.title, self.caption, self.library, self.photo_id, self.created_at) = row
        self.tags = json.loads(tags) if tags else []

    def label(self):
        return "candidate %d" % self.id


class _ShareStopped(Exception):
    """A share that stopped answering: the import stops at this candidate."""


def import_approved(library, fields, gather_path, gathering_id, folder=None, indexing=None):
    """Import the approved candidates of `gathering_id` into its event folder in `library` (the module's three steps).
    `fields` is the operation's Fields (field_values.opened); `folder`, the folder a backfill's (a gathering of no
    folder) are imported into, a path; `indexing`, the library's index queue of this process (a folder it covers is
    refused). A Result: `changed` the candidates imported, the rest each an error named by its candidate's id (or a
    skip: a caption not written), or refused whole (the module). details: `imported` {candidate id: photo id},
    `folder` the folder imported into (the index reads the new rows: tagpup.jobs.indexing, without subfolders),
    `files_written` the files whose fields the write changed, `not_imported` the ids left approved."""
    result = Result()
    found = gather.read(gather_path, lambda conn: (gather_imports.gathering(conn, gathering_id),
                                                  gather_imports.approved(conn, gathering_id)), (None, []))
    owner, rows = found
    if owner is None:
        result.refuse(NO_GATHERING)
        return result
    if owner[0] != library.file_key:
        result.refuse(OTHER_LIBRARY)
        return result
    folder = _folder_of(library, owner[1]) if owner[1] is not None else folder
    refused = _refusal(library, folder, indexing)
    if refused is not None:
        return refused
    candidates = [_Candidate(row) for row in rows]
    result.attempted = len(candidates)
    result.details.update(imported={}, folder=paths.stored(folder), files_written=0, not_imported=[])
    placed = {}
    for at, candidate in enumerate(candidates):
        try:
            path = _place(library, gather_path, folder, candidate, result)
        except _ShareStopped as stopped:
            for left in candidates[at:]:
                result.fail(left.label(), str(stopped) if left is candidate else COPY_FAILED % "the share stopped")
            break
        if path is not None:
            placed[paths.key(path)] = (path, candidate)
    for clips in (False, True):
        group = {key: each for key, each in placed.items() if images.is_clip(each[0]) == clips}
        if group:
            _write_and_end(library, fields, gather_path, group, clips, result)
    result.details["not_imported"] = [candidate.id for candidate in candidates
                                      if candidate.id not in result.details["imported"]]
    return result


def _folder_of(library, row_folder):
    """The event folder, native, from its row form as the gathering keeps it (store.roots.from_row)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return store_roots.from_row(conn, row_folder)
    finally:
        conn.close()


def _refusal(library, folder, indexing):
    """None when the import may place files in `folder`; else the Result refused whole (the module)."""
    result = Result(attempted=1)
    if not folder:
        result.refuse(NAME_A_FOLDER)
        return result
    state = shares.folder_state(folder)
    if state == "gone":
        result.refuse(FOLDER_GONE)
        return result
    if state != "there":
        return shares.folder_refusal(folder, state)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        held = folders.holds(conn, paths.stored(folder))
    finally:
        conn.close()
    if not held:
        result.refuse(NOT_HELD)
        return result
    if indexing is not None and indexing.covering(folder):
        result.refuse(INDEXED_NOW)
        return result
    return None


def _place(library, gather_path, folder, candidate, result):
    """Step 1 for `candidate`: the path its file is at in `folder`, placed now or by an import before; None when it
    could not be (its error in `result`). Raises _ShareStopped when the folder's share stopped answering."""
    if candidate.photo_id is not None:
        path = _placed_at(library, gather_path, candidate)
        if path is not None:
            return path
    with file_changes.exclusively():
        target = _free_name(library, folder, candidate)
        if target is None:
            raise _ShareStopped(COPY_FAILED % "the share did not answer")
        if not isinstance(shares.stamp_of(target), tuple):
            try:
                holding.copy_into(holding_folder(gather_path), candidate.held_name, target, candidate.id)
            except ValueError:
                result.fail(candidate.label(), HELD_CHANGED)
                return None
            except FileExistsError:
                result.fail(candidate.label(), COPY_FAILED % "a file came to its name meanwhile")
                return None
            except OSError as e:
                if shares.stamp_of(os.path.dirname(target)) is shares.UNANSWERED:
                    raise _ShareStopped(COPY_FAILED % (e.strerror or e)) from None
                result.fail(candidate.label(), COPY_FAILED % (e.strerror or e))
                return None
        photo_id = db.write_with_connection(library.path, lambda conn: photos.ensure_row(
            conn, target, kind=images.kind_of(target) or candidate.kind), label="an imported file's row")
        gather.write(gather_path, lambda conn: gather_imports.placed(conn, candidate.id, library.file_key, photo_id))
        candidate.photo_id = photo_id
    return target


def _placed_at(library, gather_path, candidate):
    """The path of the photo an import before placed `candidate` as, when its file is still there; None, the
    candidate made unplaced, when its row is gone. A row whose file is not there (taken away since) is placed again at
    its own name by the caller."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        found = photos.path_and_kind(conn, candidate.photo_id)
    finally:
        conn.close()
    if found is None:
        gather.write(gather_path, lambda conn: gather_imports.unplaced(conn, candidate.id))
        candidate.photo_id = None
        return None
    return found[0] if isinstance(shares.stamp_of(found[0]), tuple) else None


def _free_name(library, folder, candidate):
    """The path in `folder` the candidate's file goes to: its sent name, else `stem (2).ext` and on, the first that no
    file and no row holds -- or the one holding the held bytes already (an import cut off after its copy was renamed
    into place). None when the share did not answer."""
    sent = os.path.basename(candidate.original_name)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        n = 1
        while True:
            target = os.path.join(paths.stored(folder), names.numbered(sent, n))
            stamp = shares.stamp_of(target)
            if stamp is shares.UNANSWERED:
                return None
            if stamp is None:
                if not photos.rows_of(conn, [target]):
                    return target
            elif isinstance(stamp, tuple) and stamp[1] == candidate.size and not photos.rows_of(conn, [target]) \
                    and holding.hash_of(target) == candidate.sha256:
                return target
            n += 1
    finally:
        conn.close()


def _write_and_end(library, fields, gather_path, group, clips, result):
    """Steps 2 and 3 for the placed candidates of `group` ({paths.key: (path, candidate)}), all photos or all clips."""
    unwritten = {}   # {candidate id: why its caption was not written}, said by the plan

    def plan_one(path, held):
        candidate = group[paths.key(path)][1]
        wanted = {}
        held_tags = list(vocabulary.extract_tags({field: held.get(field) for field in core_fields.TAG_SOURCE_FIELDS}))
        if any(tag not in held_tags for tag in candidate.tags):
            wanted.update(tagging.keywords_planner(library, lambda _path, _held: (candidate.tags, ()))(path, held).after)
        if candidate.title and core_fields.own_title(held) != candidate.title:
            wanted.update(core_fields.title_fields(candidate.title))
        if candidate.caption and (clips or not (candidate.title or core_fields.own_title(held))):
            unwritten[candidate.id] = CAPTION_OF_A_CLIP if clips else CAPTION_UNTITLED
        elif candidate.caption and core_fields.caption_of(held) != candidate.caption:
            wanted.update(core_fields.caption_fields(candidate.caption))
        if candidate.original_name and not names.preserved_name(held):
            wanted[core_fields.PRESERVED_NAME] = os.path.basename(candidate.original_name)
        if not wanted:
            return file_changes.skip("it holds what it was to hold already")
        return file_changes.Plan(after=wanted, detail=sorted(wanted))

    for key, (path, candidate) in list(group.items()):
        problem = validation.first_problem("tag", candidate.tags) or (
            validation.problem("title", candidate.title) if candidate.title else None) or (
            validation.problem("caption", candidate.caption) if candidate.caption else None)
        if problem:
            result.fail(candidate.label(), problem)
            del group[key]
    if not group:
        return
    paths_in = [path for path, _candidate in group.values()]
    written = file_changes.write_fields(library, OPERATION, fields, paths_in, list(CLIP_READ if clips else PHOTO_READ),
                                        plan_one, summary={"photos": len(paths_in)}, unreadable="fail")
    result.details["files_written"] += written.changed
    done = {paths.key(path) for path in written.details.get("written", {})}
    done |= {paths.key(path) for path, _why in written.skipped}
    failed = dict((paths.key(path), why) for path, why in written.errors)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        documents = {key: row[2] for key, row in photos.rows_of(conn, [path for path, _c in group.values()]).items()}
    finally:
        conn.close()
    at = now()
    for key, (path, candidate) in group.items():
        if key not in done:
            result.fail(candidate.label(), NOT_WRITTEN % failed.get(key, written.message() or "the write stopped"))
            continue
        if candidate.id in unwritten:
            result.skip(candidate.label(), unwritten[candidate.id])
        if _ended(gather_path, candidate, documents.get(key), at):
            result.changed += 1
            result.details["imported"][candidate.id] = candidate.photo_id


def _ended(gather_path, candidate, document_id, at):
    """Step 3: the placed `candidate` imported with its provenance, and its held file removed in that transaction when
    no other candidate wants it. False when another import ended it first."""
    def work(conn):
        if not gather_imports.imported(conn, candidate.id, document_id, at):
            return False
        for name in gather_imports.unwanted(conn, [candidate.held_name]):
            holding.remove(holding_folder(gather_path), name)
        return True
    return gather.write(gather_path, work)



