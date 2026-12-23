"""A gathering's files taken into holding, and its approved ones imported into its event folder with where each came
from (docs/plans/event-gathering.md, F2; the holding area is tagpup.files.holding, the rows tagpup.store.gather).

    taken = gather_import.take_in(gather_path, gathering_id, contributor_id, "drop", stream, "IMG_0412.jpg")
    result = gatherings.save(library, data_folder, gathering_id, fields, indexing=queue)   # asks, then import_approved

**Taking in** (take_in): every source hands its bytes here. They are written to a part, hashed as written, and claimed
under their hash in the transaction of the gather file that adds the candidate, so a release (release) cannot come
between the file held and the candidate that wants it. One sender's two arrivals of one file are one candidate -- found
before the claim, so a file sent again after its candidate was imported or rejected is not held again; another
sender's same bytes are a candidate of their own, sharing the held file (the duplicate check, F3, stacks them). The
name it was sent under is made one Windows takes, once, here (renaming.safe_file_name): the name as sent is kept as the candidate's
original name and written into the file as the name it had before (PreservedFileName).

**Importing** (import_approved), each approved candidate in three steps, each resumed by the next import if one is cut
off:
1. Placed, under the lock of changes of photo files (file_changes.exclusively), the candidate read again under it (one
   imported, or no longer approved, meanwhile is left alone): a name in the folder that no file and no row holds --
   its safe name, else `name (2).jpg` and so on -- recorded in the gather file first (gather_imports.placing), then the
   held file copied to a part beside it and renamed into place whole (holding.copy_into), its row made unread
   (store.photos.ensure_row: the index reads it whole, its vectors and faces too), and the candidate recorded placed
   with that row's id (gather_imports.placed). An import cut off at any step is carried on at the recorded name: a file
   there holding the held bytes is its own, adopted with its row or without one (an index made one meanwhile), never
   copied again to `name (2)`; so is one written since (step 2) whose folder was renamed and chosen again, when it holds
   the stamp its write left in its row (a file edited since is another's: NAME_HELD). A placed candidate whose file is gone (the shares owner says so) is placed again at its
   recorded name; one whose file cannot be looked at (a share that does not answer, a file that cannot be read) is
   never taken as gone: it stays approved, said. When another import recorded it placed first, its own copy is
   removed.
2. Its fields written, through the one write path (file_changes.write_fields, journaled as a save: undone as one, and
   read back whole as a save is, so its row holds what the file holds and the file's stamp: the stamp that tells its
   file, moved with its folder, from another's after an import cut off before its end): the
   approved tags added to those it holds, the approved title, the caption -- into a photo whose title, approved or its own, is not empty; a caption on a photo
   with none would be shown as its title (tagging.CAPTION_NEEDS_TITLE), and a clip's caption is not written
   (fields.CLIP_WRITES): either is said, kept in the candidate -- and its sent name as the name it had before
   (PreservedFileName), when it holds none.
3. Ended: the candidate imported and its provenance written, in one transaction of the gather file, once its file
   holds what it was to hold; the held file removed after it when no other candidate wants it (released).

**Released** (release, and an import's end): the held files no candidate wants any more are removed after the gather
file's transaction that let them go has committed, never inside it: their reads (a held clip's poster or conversion,
tagpup.services.held_clips) are stopped and waited for a while (holding.released, bounded), and then each is removed in a
write transaction of its own that asks again whether a candidate wants it -- an arrival of the same bytes meanwhile
claims it in its own transaction, so it is kept. So an arrival never waits behind a read. A file still read past the
bound, held open by another program, or left by a crash between that commit and its removal, is left in holding and
said (STILL_READ). **Swept** (swept): every held file no candidate wants, asked by the same rule (gather_imports.unwanted)
and removed the same way, at the end of every release and once as the server starts, on a thread of its own
(tagpup.runtime.sweep_holding); a sweep does not wait for a read it stops: the next sweep removes that file.

Refused, nothing placed: a gathering its caller's ask refuses (gatherings.save: not there, another library's, or
ended); a backfill (no folder) with no folder named; a folder the
library does not hold; a folder not there (renamed or moved outside TagPup: the owner points the gathering at it again;
the plan's decision); one on a share that does not answer; one the index queue covers (`indexing`, the library's
IndexQueue: its index or bake writes the folder's files; the import is asked again once it ends). A share that stops
answering part way stops the import at that candidate: those before it are imported, it and the rest stay approved,
nothing half written at their names; so does an index or bake that begins to cover the folder part way. Candidates
are named by id in what is reported, never by path.
"""
import json
import logging
import os
import sqlite3
import time

from tagpup.core import fields as core_fields, paths, renaming, validation, vocabulary
from tagpup.core.result import CONFLICT, Result, Unavailable
from tagpup.files import containers, holding, images, in_place, names, shares
from tagpup.services import file_changes, gather_duplicates, tagging
from tagpup.store import db, folders, gather, gather_imports, photos
from tagpup.store import roots as store_roots

logger = logging.getLogger(__name__)

#: The holding area's folder, beside the gather file.
HOLDING = "holding"

#: Logged when a held file no candidate wants could not be removed: still read past holding.RELEASE_WAIT, or held open.
STILL_READ = ("%d held file(s) let go are still being read or held open; they stay in holding until a later release or "
              "the next start sweeps them.")
#: The change the import's write of tags, caption and sent name is in the library's journal: a save's, undone as one.
OPERATION = "save photo"
#: What the write reads of a photo, and of a clip (fields.asked_of_a_clip: a clip's write is of its tags and name).
PHOTO_READ = tuple(dict.fromkeys(tagging.KEYWORD_READ + tuple(core_fields.title_fields(""))
                                 + core_fields.HELD_CAPTION_FIELDS + (core_fields.PRESERVED_NAME,)))
CLIP_READ = tuple(core_fields.asked_of_a_clip(tagging.KEYWORD_READ + tuple(core_fields.title_fields(""))
                                              + (core_fields.CLIP_TITLE, core_fields.PRESERVED_NAME)))

NAME_A_FOLDER = "Choose the folder to import into: this gathering has no event folder."
NOT_HELD = "The folder is not one of the library's: add it to the library first."
FOLDER_GONE = ("The event folder is not where it was: it may have been renamed or moved outside TagPup. Choose the "
               "folder where it is now, then import.")
#: A folder the request named (a backfill's suggested folder, one Create folder made) not there: the gathering keeps no
#: folder to point again, so it is chosen again where the page offers it.
NAMED_GONE = ("The folder %s is not there: it may have been renamed or moved outside TagPup. Choose the folder to "
              "import into again.")
INDEXED_NOW = "The folder is being indexed: import again when the index has finished."
NOT_A_KIND = "Only photos and videos can be taken in."
#: A clip whose first bytes are no MP4 or MOV's (an .avi, .wmv, .mpg): the field writer cannot write it (field_values'
#: read raises OldFormat for it), so it could never be imported with the name it was sent under.
NOT_A_KEPT_CLIP = "This kind of video cannot be kept; send it as MP4 or MOV."
NO_NAME = "A file is taken in with the name it was sent under."
SEEN = "This file was taken in already."
#: take_in's refusal for a finished gathering: the one place that says a finished gathering takes nothing more, asked in
#: the write that would add its candidate, so a Finish that lands while a file is copied in is never lost behind it.
FINISHED = "This gathering is finished: it takes no more files."
CAPTION_UNTITLED = "its caption was not written: a caption needs a title, and the photo has none"
CAPTION_OF_A_CLIP = "its caption was not written: TagPup does not write a video's caption"
COPY_FAILED = "it could not be copied into the folder (%s); it stays approved, to import again"
HELD_CHANGED = "its held file no longer holds what was received; it stays approved"
NOT_WRITTEN = "its tags were not written (%s); it stays approved, to import again"
SETTLED = "it was imported, or is no longer approved, by the time its turn came; nothing was done to it"
ENDED_ELSEWHERE = "another import ended it first"
NOT_LOOKED_AT = ("its file in the folder could not be looked at just now (%s); it stays approved, to import again: "
                 "nothing is taken as gone that could not be seen")
NAME_HELD = "its name in the folder holds another file now; it stays approved, to import again"
#: What a name in the event folder leaves room for: an in-place write's scratch name, and a number (`name (12345)`).
NAME_ROOM = len(in_place.SCRATCH_SUFFIX) + len(" (12345)")


def holding_folder(gather_path):
    """The holding area of the home whose gather file is `gather_path`."""
    return os.path.join(os.path.dirname(gather_path), HOLDING)


def now():
    """This instant as the gather file keeps one."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---- taking in ----

def take_in(gather_path, gathering_id, contributor_id, source, stream, original_name, kind=None, remote_id=None,
            account_id=0, taken_at=None, at=None, late=False, admit=None, added_by=None):
    """Take the bytes of `stream` into holding as a candidate of `gathering_id` sent by `contributor_id` through `source`
    under `original_name` (its kind, 'photo' or 'video', by its safe name unless given); `late`, a guest's file a drop
    link took past its closing instant (tagpup.services.sources.drop), kept in the candidate's write, and of a new
    candidate alone (one sent again keeps what it had), as `added_by` is (the contributor who added an item its service
    credits to `contributor_id`: gather_fetch's album item). A Result: details `candidate`
    (its id), `new` (False: this sender sent these bytes already, whatever became of that candidate), `sha256`, `size`.
    Refused, nothing held, for a name of no photo or clip, for a clip the field writer cannot write (an older format by
    its first bytes: NOT_A_KEPT_CLIP), for a remote id the gathering has from that source and
    account already (SEEN), and for a finished gathering, asked in the write that adds the candidate (FINISHED: every
    source's one write of a candidate, so a Finish that lands while the bytes are copied in takes nothing), and for what
    `admit(conn)`, the source's own question asked in that write, refuses (None to take it; the drop's: its link still
    open, tagpup.services.sources.drop). Raises the OSError of a write to the holding area that failed, and whatever the
    stream raised."""
    result = Result(attempted=1)
    file_name = renaming.safe_file_name(os.path.basename(original_name or ""), spare=NAME_ROOM)
    if not file_name:
        result.refuse(NO_NAME)
        return result
    kind = kind or images.kind_of(file_name)
    if kind is None:
        result.refuse(NOT_A_KIND)
        return result
    folder = holding_folder(gather_path)
    part = holding.receive(folder, stream)
    # The writer's own telling of a clip it writes: a clip by its first bytes (containers.format_of), as field_values'
    # read asks it; one of an older format is refused here, never held.
    if kind == "video" and containers.format_of(holding.start_of(part, containers.START)) != "clip":
        holding.drop(part.path)
        result.refuse(NOT_A_KEPT_CLIP)
        return result
    at = at or now()

    def work(conn):
        if gather_imports.finished(conn, gathering_id):
            raise _NotTaken(FINISHED)
        refusal = admit(conn) if admit else None
        if refusal:
            raise _NotTaken(refusal)
        found = gather_imports.taken_in(conn, gathering_id, contributor_id, part.sha256)
        if found is not None:
            return found, False
        held_name = holding.claim(folder, part)
        return gather_imports.add_received(conn, gathering_id, contributor_id, source, held_name, part.sha256,
                                           part.size, kind, os.path.basename(original_name), file_name, at,
                                           remote_id=remote_id, account_id=account_id, taken_at=taken_at,
                                           late=late, added_by=added_by), True
    try:
        candidate_id, new = gather.write(gather_path, work)
        if not new:
            holding.drop(part.path)
    except sqlite3.IntegrityError:
        holding.drop(part.path)
        release(gather_path, [part.sha256])
        result.refuse(SEEN)
        return result
    except _NotTaken as stop:
        holding.drop(part.path)   # nothing claimed: the part alone, nothing left for the sweep
        result.refuse(stop.args[0])
        return result
    result.changed = int(new)
    result.details.update(candidate=candidate_id, new=new, sha256=part.sha256, size=part.size)
    return result


class _NotTaken(Exception):
    """take_in's write found the gathering finished, or its source refused the file (`admit`): its refusal; nothing is
    added, the part is removed."""


def release(gather_path, held_names):
    """Remove the held files `held_names` that no candidate wants any more (the module, Released). The number removed."""
    return _released(gather_path, list(held_names))


def swept(gather_path, but=()):
    """Remove every held file of the home whose gather file is `gather_path` that no candidate wants (the module, Swept),
    `but` the names a release just left. Its reads stopped, not waited for. The number removed."""
    left = set(but)
    names = [name for name in holding.held_names(holding_folder(gather_path)) if name not in left]
    if not names:
        return 0
    unwanted = gather.read(gather_path, lambda cursor: gather_imports.unwanted(cursor, names), [])
    return remove_unwanted(gather_path, unwanted, wait=0)[0]


def _released(gather_path, names):
    """Remove the held files `names` that no candidate wants (gather_imports.unwanted), once their reads ended
    (holding.released), in a write transaction that asks it again (the module, Released); then the sweep (swept). The
    number removed."""
    removed, left, _size = remove_unwanted(gather_path, names)
    return removed + swept(gather_path, but=left)


def remove_unwanted(gather_path, names, wait=None):
    """The one removal of held files: those of `names` no candidate wants (release_in, asked in its write), their
    reads stopped and waited for `wait` seconds first (holding.released, outside the write): (how many were removed,
    the names left in holding, said in the log, the removed ones' bytes). A release's, a sweep's and an ended
    gathering's (tagpup.services.gatherings.let_go_of_ended)."""
    if not names:
        return 0, [], 0
    folder = holding_folder(gather_path)
    with holding.released(folder, names, wait) as ended:
        removed, left, size = (gather.write(gather_path, lambda conn: release_in(conn, folder, ended)) if ended
                               else (0, [], 0))
    left = sorted(set(names) - set(ended)) + left
    if left:
        logger.warning(STILL_READ, len(left))
    return removed, left, size


def release_in(conn, folder, held_names):
    """The held files `held_names` that no candidate wants any more (gather_imports.unwanted, asked in this transaction)
    removed in the caller's write transaction of the gather file, whose reads have ended (holding.released): (how many
    were removed, the names whose removal failed, their bytes)."""
    unwanted = gather_imports.unwanted(conn, held_names)
    sizes = gather_imports.sizes_of(conn, unwanted)
    removed, left, size = 0, [], 0
    for name in unwanted:
        try:
            if holding.remove(folder, name):
                removed += 1
                size += sizes.get(name) or 0
        except OSError:
            left.append(name)
    return removed, left, size


# ---- importing ----

class _Candidate:
    """An approved candidate as the import reads it (gather_imports.approved)."""

    def __init__(self, row):
        (self.id, self.contributor_id, self.source, self.remote_id, self.held_name, self.original_name, self.file_name,
         self.sha256, self.size, self.kind, tags, self.title, self.caption, self.library, self.photo_id, self.import_name,
         self.created_at) = row
        self.tags = json.loads(tags) if tags else []

    def review(self, tags, title, caption):
        """Take the tags, title and caption as the review left them (gather_review.describe)."""
        self.tags, self.title, self.caption = json.loads(tags) if tags else [], title, caption

    def label(self):
        return "candidate %d" % self.id


class _Stopped(Exception):
    """A share that stopped answering, or an index that began to cover the folder: the import stops at this candidate."""


class _NotNow(Exception):
    """This candidate is not placed now, said in the sentence; it stays approved and the import goes on."""


class _Settled(Exception):
    """This candidate was imported, or is no longer approved, by another hand: nothing is done to it."""


def import_approved(library, fields, gather_path, gathering_id, kept, ask, folder=None, indexing=None, candidates=None):
    """Import the approved candidates of `gathering_id` into its event folder in `library` (the module's three steps).
    `kept`, (the gathering's folder in its row form, its approved candidates as gather_imports.approved gives them),
    read in one read with `ask`: the caller's question of the gathering (gatherings.save's, open_row), a function of the
    gather file's connection that raises for a gathering not to import, asked again in the write that records each
    candidate's name (placing), so an end landing between is raised by it, nothing placed (this module cannot import
    gatherings, which imports it).
    `fields` is the operation's Fields (field_values.opened); `folder`, a path: the folder named in the request wins,
    else the gathering's own (a backfill, a gathering of no folder, names one: a suggested folder's, or one Create folder
    made); `indexing`, the library's index queue of this process (a folder it covers is refused); `candidates`, ids:
    only the approved among them (a suggested folder's cluster), every approved one when None. A Result: `changed` the candidates imported, the rest each an error named by its candidate's id (or a
    skip: a caption not written), or refused whole (the module). details: `imported` {candidate id: photo id},
    `folder` the folder imported into (the index reads the new rows: tagpup.jobs.indexing, without subfolders),
    `files_written` the files whose fields the write changed, `not_imported` the ids left approved."""
    result = Result()
    row_folder, rows = kept
    own = not folder and row_folder is not None
    if own:
        folder = _folder_of(library, row_folder)
    if candidates is not None:
        wanted = set(candidates)
        rows = [row for row in rows if row[0] in wanted]
    refused = _refusal(library, folder, indexing, own=own)
    if refused is not None:
        return refused
    candidates = [_Candidate(row) for row in rows]
    result.attempted = len(candidates)
    result.details.update(imported={}, folder=paths.stored(folder), files_written=0, not_imported=[])
    placed, settled = {}, set()
    for at, candidate in enumerate(candidates):
        try:
            path = _place(library, gather_path, folder, candidate, indexing, ask)
        except _Stopped as stopped:
            for left in candidates[at:]:
                result.fail(left.label(), str(stopped) if left is candidate else COPY_FAILED % "the import stopped")
            break
        except _NotNow as why:
            result.fail(candidate.label(), str(why))
            continue
        except _Settled as why:
            result.skip(candidate.label(), str(why))
            settled.add(candidate.id)
            continue
        placed[paths.key(path)] = (path, candidate)
    if placed and indexing is not None and indexing.covering(folder):
        for _path, candidate in placed.values():
            result.fail(candidate.label(), INDEXED_NOW)
        placed = {}
    for clips in (False, True):
        group = {key: each for key, each in placed.items() if images.is_clip(each[0]) == clips}
        if group:
            settled |= _write_and_end(library, fields, gather_path, gathering_id, group, clips, result)
    result.details["not_imported"] = [candidate.id for candidate in candidates
                                      if candidate.id not in result.details["imported"] and candidate.id not in settled]
    return result


def _folder_of(library, row_folder):
    """The event folder, native, from its row form as the gathering keeps it (store.roots.from_row)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return store_roots.from_row(conn, row_folder)
    finally:
        conn.close()


def _refusal(library, folder, indexing, own=False):
    """None when the import may place files in `folder`; else the Result refused whole (the module). FOLDER_GONE only
    for the gathering's `own` event folder, the one Choose the folder points again (gatherings.point_at)."""
    result = Result(attempted=1)
    if not folder:
        result.refuse(NAME_A_FOLDER)
        return result
    state = shares.folder_state(folder)
    if state == "gone":
        result.refuse(FOLDER_GONE if own else NAMED_GONE % folder)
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
        result.refuse(INDEXED_NOW, kind=CONFLICT)   # under way: 409, as the contract says
        return result
    return None


def _place(library, gather_path, folder, candidate, indexing, ask):
    """Step 1 for `candidate`: the path its file is at in `folder`, placed now or by an import before. Raises _Stopped
    when the folder's share stopped answering or an index began to cover it, _NotNow (a sentence) when it is not placed
    now, _Settled when another import ended it or it is no longer approved."""
    with file_changes.exclusively():
        found = gather.read(gather_path, lambda conn: gather_imports.state(conn, candidate.id), None)
        if found is None or found[0] != gather.APPROVED:
            raise _Settled(SETTLED)
        _status, candidate.import_name, candidate.photo_id, candidate.copied = found
        if indexing is not None and indexing.covering(folder):
            raise _Stopped(INDEXED_NOW)
        if candidate.photo_id is not None:
            path = _placed_at(library, gather_path, candidate)
            if path is not None:
                return path
        return _placed_now(library, gather_path, folder, candidate, ask)


def _placed_at(library, gather_path, candidate):
    """The path of the photo an import before placed `candidate` as, when its file is there; None when it is to be
    placed again: its row gone (the candidate made unplaced), or its file gone, as the shares owner sees it. A file that
    could not be looked at is never gone: _Stopped (a share that does not answer), _NotNow (one that cannot be read)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        found = photos.path_and_kind(conn, candidate.photo_id)
    finally:
        conn.close()
    if found is None:
        gather.write(gather_path, lambda conn: gather_imports.unplaced(conn, candidate.id))
        candidate.photo_id, candidate.copied = None, 0
        return None
    stamp = shares.stamp_of(found[0])
    if isinstance(stamp, tuple):
        return found[0]
    if stamp is shares.UNANSWERED:
        raise _Stopped(NOT_LOOKED_AT % "its share did not answer")
    if stamp is None:   # gone from where its row says: its folder renamed, it may be at its name in the folder chosen
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            row = photos.stamps_of(conn, [found[0]]).get(paths.key(found[0]))
        finally:
            conn.close()
        candidate.written = (row[2], row[3]) if row and row[2] is not None and row[3] is not None else None
    if stamp is shares.CANNOT_READ:
        raise _NotNow(NOT_LOOKED_AT % "it cannot be read")
    return None


def _placed_now(library, gather_path, folder, candidate, ask):
    """Place `candidate` at its recorded name, or at a free one recorded first (the module, step 1): its path. The
    record asks `ask` in its write: an end landed since the import's read is raised by it, not taken as settled."""
    target, mine = None, False
    if candidate.import_name:
        target = os.path.join(paths.stored(folder), candidate.import_name)
        mine = _at(target, candidate, renamed=candidate.copied, written=getattr(candidate, "written", None))
        if mine is None and candidate.photo_id is None:
            target = None   # another file came to a name nothing was placed at: a free name instead
        elif mine is None:
            raise _NotNow(NAME_HELD)
    if target is None:
        target, mine = _free_name(library, folder, candidate)
        name = os.path.basename(target)

        def record(conn):
            ask(conn)
            return gather_imports.placing(conn, candidate.id, name, candidate.import_name)
        recorded = gather.write(gather_path, record)
        if recorded is None:
            raise _Settled(SETTLED)
        if recorded != name:   # another import recorded its name first: that one
            candidate.import_name = recorded
            return _placed_now(library, gather_path, folder, candidate, ask)
        candidate.import_name = name
    copied = False
    if not mine:
        copied = _copy(gather_path, target, candidate)
        gather.write(gather_path, lambda conn: gather_imports.copied(conn, candidate.id, candidate.import_name))
    photo_id = db.write_with_connection(library.path, lambda conn: photos.ensure_row(
        conn, target, kind=images.kind_of(target) or candidate.kind), label="an imported file's row")
    if photo_id == candidate.photo_id or gather.write(gather_path, lambda conn: gather_imports.placed(
            conn, candidate.id, library.file_key, photo_id, was=candidate.photo_id)):
        candidate.photo_id = photo_id
        return target
    now = gather.read(gather_path, lambda conn: gather_imports.state(conn, candidate.id), None)
    if now is not None and now[2] == photo_id:   # another import recorded this same file placed
        candidate.photo_id = photo_id
        return target
    if copied:   # another import owns the candidate: this copy and its row are no one's
        photos.forget_photo(library.path, target)
        holding.drop(target)
    raise _Settled(SETTLED)


def _copy(gather_path, target, candidate):
    """Copy the candidate's held file to `target` (holding.copy_into): True when this import copied it, False when
    another copied the same bytes there meanwhile."""
    try:
        holding.copy_into(holding_folder(gather_path), candidate.held_name, target, candidate.id)
    except ValueError:
        raise _NotNow(HELD_CHANGED) from None
    except FileExistsError:
        if _at(target, candidate):
            return False
        raise _NotNow(COPY_FAILED % "a file came to its name meanwhile") from None
    except OSError as e:
        if shares.stamp_of(os.path.dirname(target)) is shares.UNANSWERED:
            raise _Stopped(COPY_FAILED % (e.strerror or e)) from None
        raise _NotNow(COPY_FAILED % (e.strerror or e)) from None
    return True


def _at(target, candidate, renamed=False, written=None):
    """What is at `target`: False for nothing, True for a file of the candidate's held bytes -- or any file, when its
    import `renamed` its copy there (written since by another program, it is still its own), or a file holding the stamp
    `written` (mtime, size) its import's write left in its row, which a folder's rename keeps -- None for another file.
    Raises _Stopped for a share that did not answer, _NotNow for a file that could not be read: neither is nothing."""
    stamp = shares.stamp_of(target)
    if stamp is None:
        return False
    if isinstance(stamp, tuple) and (renamed or (written is not None and photos.describes(written[0], written[1], stamp))):
        return True
    if stamp is shares.UNANSWERED:
        raise _Stopped(COPY_FAILED % "the share did not answer")
    if stamp is shares.CANNOT_READ:
        raise _NotNow(NOT_LOOKED_AT % "it cannot be read")
    if stamp[1] != candidate.size:
        return None
    try:
        return True if holding.hash_of(target, stamp) == candidate.sha256 else None
    except Unavailable:
        raise _Stopped(COPY_FAILED % "the share did not answer") from None
    except OSError as e:
        raise _NotNow(NOT_LOOKED_AT % (e.strerror or e)) from None


def _free_name(library, folder, candidate):
    """(path, mine): the path in `folder` the candidate's file goes to -- its safe name, else `stem (2).ext` and on, the
    first that no file and no row holds, or one holding its held bytes and no row (mine: True) -- for an import that
    has recorded no name. Raises _Stopped when the share did not answer."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        n = 1
        while True:
            target = os.path.join(paths.stored(folder), names.numbered(candidate.file_name, n))
            if not photos.rows_of(conn, [target]):
                mine = _at(target, candidate)
                if mine is not None:
                    return target, mine
            n += 1
    finally:
        conn.close()


def _write_and_end(library, fields, gather_path, gathering_id, group, clips, result):
    """Steps 2 and 3 for the placed candidates of `group` ({paths.key: (path, candidate)}), all photos or all clips.
    The ids another import ended first. Their tags, title and caption are read again first: the review may change a
    candidate until it is placed (gather_review.describe), and each of `group` is placed by now, so what is written is what
    the review left."""
    unwritten = {}   # {candidate id: why its caption was not written}, said by the plan
    left = gather.read(gather_path, lambda conn: gather_imports.reviewed(conn, gathering_id), {})
    for _path, candidate in group.values():
        if candidate.id in left:
            candidate.review(*left[candidate.id])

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
        return set()
    paths_in = [path for path, _candidate in group.values()]
    written = file_changes.write_fields(library, OPERATION, fields, paths_in, list(CLIP_READ if clips else PHOTO_READ),
                                        plan_one, summary={"photos": len(paths_in)}, unreadable="fail", whole=True)
    result.details["files_written"] += written.changed
    done = {paths.key(path) for path in written.details.get("written", {})}
    done |= {paths.key(path) for path, _why in written.skipped}
    failed = dict((paths.key(path), why) for path, why in written.errors)
    at = now()
    settled = set()
    for key, (path, candidate) in group.items():
        if key not in done:
            result.fail(candidate.label(), NOT_WRITTEN % failed.get(key, written.message() or "the write stopped"))
            continue
        if candidate.id in unwritten:
            result.skip(candidate.label(), unwritten[candidate.id])
        if _ended(gather_path, candidate, at):
            result.changed += 1
            result.details["imported"][candidate.id] = candidate.photo_id
        else:
            result.skip(candidate.label(), ENDED_ELSEWHERE)
            settled.add(candidate.id)
    return settled


def _ended(gather_path, candidate, at):
    """Step 3: the placed `candidate` imported with its provenance; then its held file and those of its duplicates (its
    stack) released (_released): whether each is still wanted is asked again by hash in the removal's write, so a
    duplicate kept after all before this commit keeps its file. False when another import ended it first."""
    def work(conn):
        stack = gather_imports.duplicates_of(conn, candidate.id)
        became = gather_imports.imported(conn, candidate.id, at)
        if became is None:
            return None
        gather_duplicates.credit_import(conn, candidate.id, *became)
        return stack
    stack = gather.write(gather_path, work)
    if stack is None:
        return False
    _released(gather_path, [candidate.held_name] + [held for _id, held in stack])
    return True



