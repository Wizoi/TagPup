"""The bake the index writes on its own (docs/PLAN_KEEP_IN_STEP.md, cut 2): after an index has recorded its batches and
let the graphics card go, every photo of each folder it recorded a photo of that tagpup.services.baking.plan_photo marks
ToBake is written, the folder as one change of file_changes.write_fields, the one writer of photo files.

A bake is the index's values stamped on the file, never an operation the owner sees or undoes (owner, decision 2): its
change is internal (file_journal.INTERNAL), the record a crash needs while the write is under way -- the next start
settles a half-written file by what it holds -- and erased once the folder is finished, but for its files that ended
a conflict the doctor counts (file_journal.NOTES), kept with it (file_journal.finish; owner, 2026-11-03). Where the index's rows and the
file's bake differ the rows win (decision 3): a face deleted in TagPup is gone from the file at the folder's next index.

A folder is planned twice, on a read-only connection of its own: first every photo without its decode (the bake fields
of the folder's files read in one ExifTool read, the first time a photo asks), then only the photos to bake with their
fingerprint, the index's own decode's when it handed one over (`handed`) and the file is still at the stamp the index
recorded it under, so a photo it decoded is not decoded again; a file changed since is decoded. Its files are looked at
through one patient walk (baking.walk): a share slow to wake is waited for once, and only one that stays away has its
photos counted not answered -- nothing is called unreachable, and the next index bakes them.
Each file is read again just before its write (write_fields with no `held`): one changed outside since is a conflict,
never overwritten. A file that may be an incomplete copy (#407: images.incomplete of the zeros it ends in, as an
interrupted copy leaves one; the decode's count, the index's handed over or the bake's own, so no tail is read again)
is written nothing, neither its bake nor its identity, and counted (_incomplete). The index's line counts another
thing: the photos it recorded this run that may be incomplete copies, "indexed, and nothing was written to them" (and
so it is); the bake's counts the photos it would have written, recorded this run or not, and left as they are.

**A photo's identity** (its XMP-xmpMM:DocumentID, tagpup.files.identity) is a field of the bake (owner, DECISIONS
2026-11-26, decision 1): minted once, after a photo's second plan, for a photo whose picture decoded in full and whose
file holds no DocumentID. A photo the bake writes anyway (planned ToBake) gets it beside the bake's fields, whether or
not the index recorded it this run (DECISIONS 2026-11-27: no write and no decode more; a photo a stopped bake left is
minted by the next index's bake of it). One whose file holds its bake already (Current) is planned with the id alone,
its bake never rewritten (DECISIONS 2026-10-27), only when the index recorded it this run (`handed`) and its file is at
the stamp the index recorded it under (one changed since is read again by the next index, and minted then), and is
given its fingerprint row only once that write is done or found held, at the stamp it recorded (_adopt: the follower
puts a row only from a Fingerprint written); a write that failed or never ran leaves it owed. It is the folder's one internal
change: in no History, never undone, recorded in the photo's row (store.photos.follow_fields: DocumentID ->
document_id), and a done rename is carried over it (file_changes._follow_rename). A file that came to hold an id since
it was read (another library's bake of a folder both hold) keeps its own (_mint_kept). Not minted here: a Current photo
that holds no id and was not recorded this run (a write for the id alone: the one-off's, scripts/mint_identities.py,
which asks it of bake_folders by `mint_current`; never an index's, D1), one the bake cannot plan
(minted when it can be), and nothing under --skip-faces, which bakes nothing. A read or a write ExifTool does not answer in its deadline (a share gone away) ends the run at that
folder; the folders after it are baked by the next index. One snapshot of the library is taken before the first write
(snapshots.before_a_long_write: none when today's stands); if it fails nothing is written.

The one rule of a photo's fingerprint row here: a photo the run is handed -- one the index recorded this run (`handed`),
or one with no row (photo_fingerprints.NO_FINGERPRINT: what sync owes the index for a current vector whose picture was
never fingerprinted) -- holds a row after it only when its file was written (the row follows the write, in the
transaction that marks it done: baking.follower), was planned holding the library's current bake already (and, planned
with its identity alone, that write is done), may be an incomplete copy (_incomplete), or failed its write on a file marked read-only (file_changes' `read_only`, the one
failure no retry changes); the last three are given the decode's (_adopt, photo_fingerprints.adopt), so sync does not
queue their folder again for a write that cannot change. To hold it, the rows the index recorded this run are taken away before the first folder is planned (owe_first):
a row comes back only by one of those three. Every other photo has none and the next sync owes its folder to the index
again, however the run went: a write that failed otherwise (a file another program holds open; a packet ExifTool refuses
even with -m, which has no live instance since DECISIONS 2026-10-27 and is retried at each sync), a conflict, a photo not
answered (a share that stopped answering while its folder was read or written), a folder not reached (asked to stop, the
roots changed, an exception, a Ctrl+C), and a process killed or a power cut once the bake has begun. An index that ends
before the bake begins (an error, a Ctrl+C: tagpup_cli._owe_the_recorded) does the same; a process killed before it
begins leaves the index's rows, by design (0 instances). Left, the index's row would keep a new photo's unbaked file
from being owed until something else in its folder changed.

**A clip's identity** (DECISIONS 2026-11-28, A CLIP CARRIES AN IDENTITY; docs/plans/clip-identity.md, stage K): a clip
is never baked, but each folder's second pass (_give_clips) gives a clip directly in it whose row records no
DocumentID one, by the one rule (identity.to_give): under an index (`clips` "recorded") only a clip the index recorded
this run (`handed`), never an old clip of the folder it did not record (DECISIONS 2026-11-28, clips minted by the
index: only those it recorded); every such clip of the folder only when the one-off asks it ("all", stage K1); its guard its boxes as a patch understands them
(field_values.clip_whole): one internal change of the folder's clips, under the same operation, its XMP patched in
place (field_values._clip_written's `minting`: no page's write names the field). A clip the patch cannot place (by its
layout, before the plan or at the patch), one another program holds open, one away or in conflict is counted by its
reason and written nothing, its row unstamped by it, and keeps no id until a bake that hands it: an index hands only the
clips it records, and a clip, owed to an index by its stamp alone, has no fingerprint row to make it owed, so the next
index of its folder does not try it again. The one-off's bake of every clip (CLIPS_ALL, stage K1), or the file changing
so an index records it again, gives it its id. One that came to hold an id since its row was read keeps it, and its row
follows (_mint_kept), counted `clips_recorded` from the rows read again after. The one-off's dry run (not `write`) plans
each such clip as its write would, its boxes and packet read and nothing written (field_values.clip_planned), and reads
the folder's planned clips' DocumentID as the write reads it before it (one read of the folder): to give by how the patch
places it, its file's id to record in its row, or left by its layout; one held open is told by a write alone.
"""
import collections
import dataclasses
import logging
import os

from tagpup.core import fields as core_fields
from tagpup.core import paths
from tagpup.core import progress_line
from tagpup.files import bake, field_values, identity, images, in_place, shares
from tagpup.services import baking, file_changes, settings
from tagpup.services import snapshots as snapshot_service
from tagpup.store import db, derived, inspection, photo_fingerprints
from tagpup.store import photos as store_photos
from tagpup.store import roots as store_roots

logger = logging.getLogger(__name__)

#: The start of each line the index's bake says (Baked.said, and the CLI's when it stops), the sentence of its `baked`
#: fact (Baked.fact), which the index queue keeps in the job's message (tagpup.services.indexing).
SAID = "Bake: "

#: The start of the sentence the bake says as it begins each folder, and again as each chunk of the folder's files is
#: written (folder_told): which of how many, the run's counts of the folders done, how many of the folder's files are
#: reached when a chunk ends (written, found current, or left as a conflict or a failure: of the files to write), and
#: the folder (owner, DECISIONS 2026-10-28: the live line shows folder paths). The index queue shows it in the job's live
#: line (tagpup.services.indexing), and the run's log holds it: a long bake, and a long folder (759 files over 57
#: minutes, photo_index 2026-10-28), is seen to move.
FOLDER_SAID = "Bake folder "
_FOLDER_COUNTS = "%d of %d, %d written, %d current, %d conflicts"
_FOLDER_FILES = ", %d of %d of its files reached"


def folder_told(number, of, baked, folder, files=None):
    """The `phase` fact (tagpup.core.progress_line) of the `number`th folder of `of` as the bake begins it, with
    `baked`'s counts so far (Baked); with `files`, (done, of the folder's files to write), as a chunk of its write ends.
    Its counts are named as the run's row names them -- `folders_done` (before this one), `folders`, `written`,
    `current`, `conflicts`, `percent` (of the folders done before this one and this one's files reached, of all), and
    with `files`, `files_done` and `files` -- and its sentence names the folder whole."""
    done, total = files if files is not None else (None, None)
    percent = (number - 1) * 100 // of if files is None else ((number - 1) * total + done) * 100 // (of * total)
    sentence = (FOLDER_SAID + _FOLDER_COUNTS % (number, of, baked.written, baked.current, baked.conflicts)
                + (_FOLDER_FILES % files if files is not None else "") + ": " + folder)
    return progress_line.fact("phase", phase="bake", sentence=sentence, folders_done=number - 1, folders=of,
                              written=baked.written, current=baked.current, conflicts=baked.conflicts, percent=percent,
                              files_done=done, files=total)


#: The parts of a line Baked.said makes: the counts every line has, and the conflicts it adds when there are any.
_SAID_COUNTS = "%d file(s) written, %d already held it"
_SAID_CONFLICTS = "%d conflict(s), left as they are"
_SAID_REFUSED = "%d write(s) discarded for changing the picture and made again"
_SAID_INCOMPLETE = "%d photo(s) that may be incomplete copies left as they are"
_SAID_ALONE = "%d given only an identity"
_SAID_CLIPS = "clips given an identity %d, left %d (layout), held %d"
_SAID_CLIPS_GONE = "%d clip(s) gone from their folder (a sync's to remove)"


#: A folder whose write the library's roots, changed by another process, stopped (the run ends there).
ROOTS_CHANGED = "the library's roots were changed by another process"

#: The field a photo's identity is minted into, read beside the bake's (FolderRead) and written with them.
DOCUMENT_ID = identity.DOCUMENT_ID_FIELD
#: The fields a folder's write reads of each file before it (write_fields' `read`): the bake's and the identity.
_READ = list(bake.WRITTEN.values()) + [DOCUMENT_ID]


@dataclasses.dataclass
class Baked:
    """What a run did, counted from what each write reported: photos planned to bake, files written, found holding
    their bake already (planned or at the write's read), conflicts, failed, not answered (a share away), and the photos
    the library cannot plan, by baking's kind of Cannot; `refused`, the folders whose write was refused, by its sentence
    (counts only: too many photos, a batch ahead, the roots changed); `stalled`, a share stopped answering and ended the
    run; `roots_changed`, the library's roots were changed by another process and ended it; `pictures_refused`, the writes
    discarded because they changed the picture's bytes and made again (file_changes, the result's `pictures_refused`);
    `minted`, the photos whose write gave them an identity (counted from the write's report, logged, not said);
    `to_mint`, the photos planned one, `to_mint_alone` those of them holding their bake (counted only by a run that
    writes nothing); `to_record`, the photos holding their bake and an identity their row does not record (planned under
    `mint_current`), `recorded`, those whose row was given it (counted from the rows changed); `alone`,
    those of them whose file held its bake and was written its identity alone (said, and counted among the files that
    held it already, not among those written: no bake was); `incomplete`, the photos written nothing for their file may be an incomplete copy (_incomplete);
    `clips_given`, `clips_left`, `clips_held`, the clips whose write gave them an identity, left by their layout, held
    open by another program, `clips_recorded`, those whose row was given the id their file held, `clips_gone`, those whose
    file is no longer there, deleted outside the app, their row a sync's to remove (_give_clips); counted only
    by a run that writes nothing, `clips_to_give`, the clips planned one, by how their patch places it, and
    `clips_to_record`, those whose file holds one their row does not record."""
    planned: int = 0
    written: int = 0
    current: int = 0
    adopted: int = 0
    conflicts: int = 0
    failed: int = 0
    not_answered: int = 0
    cannot: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    refused: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    stalled: bool = False
    roots_changed: bool = False
    pictures_refused: int = 0
    minted: int = 0
    to_mint: int = 0
    to_mint_alone: int = 0
    to_record: int = 0
    recorded: int = 0
    alone: int = 0
    incomplete: int = 0
    clips_given: int = 0
    clips_left: int = 0
    clips_held: int = 0
    clips_recorded: int = 0
    clips_gone: int = 0
    clips_to_give: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    clips_to_record: int = 0

    def said(self):
        """The run in one line, counts only (the paths name people)."""
        line = SAID + _SAID_COUNTS % (self.written, self.current)
        more = [(_SAID_ALONE % self.alone) if self.alone else "",
                ("%d fingerprint(s) recorded with no write" % self.adopted) if self.adopted else "",
                (_SAID_CONFLICTS % self.conflicts) if self.conflicts else "",
                ("%d failed" % self.failed) if self.failed else "",
                ("%d not answered (a share away)" % self.not_answered) if self.not_answered else "",
                (_SAID_REFUSED % self.pictures_refused) if self.pictures_refused else "",
                (_SAID_INCOMPLETE % self.incomplete) if self.incomplete else "",
                (_SAID_CLIPS % (self.clips_given, self.clips_left, self.clips_held))
                if self.clips_given or self.clips_left or self.clips_held else "",
                (_SAID_CLIPS_GONE % self.clips_gone) if self.clips_gone else "",
                ", ".join("%d %s" % (n, kind) for kind, n in sorted(self.cannot.items())),
                ", ".join("%d folder(s) refused: %s" % (n, why.rstrip(".")) for why, n in sorted(self.refused.items()))]
        line += "".join("; " + each for each in more if each)
        if self.stalled:
            line += "; ended at a folder whose share stopped answering, the rest are baked by the next index"
        if self.roots_changed:
            line += "; ended where the library's roots changed, the rest are baked by the next index"
        return line + "."

    def fact(self):
        """The `baked` fact of the run (tagpup.core.progress_line): its line, and its counts written, current and
        conflicts."""
        return progress_line.fact("baked", sentence=self.said(), written=self.written, current=self.current,
                                  conflicts=self.conflicts)


#: The values of bake_folders' `clips`: no clip pass (None), the clips the index recorded this run, every clip.
CLIPS_RECORDED, CLIPS_ALL = "recorded", "all"


def bake_folders(library, fields, detector, folders, handed, stop=None, each=None, mint_current=False, write=True,
                 clips=None):
    """Bake the photos of each of `folders` (native folder paths, the photos directly in each) that plan ToBake, a
    folder at a time: Baked. `detector`, the name the library's face detector records its looks under
    (tagpup.services.faces.detector_named); `handed`, {paths.key(path): ((mtime, size), digest of the upright decode, or
    None: decoded here, zero bytes the file ends in)} the index took of the photos it recorded, with the stamp it
    recorded each under, and of each clip it recorded (its stamp; no digest, no zeros: tagpup_cli._index_clips);
    `stop()`, asked before each folder;
    `each(fact)`, the fact of each folder as it begins and as each chunk of its write ends (folder_told), whose sentence
    the run's log holds too: nothing between two is said, so a share that stops answering mid-chunk stops the lines.
    A handed photo keeps its row only when its file is written, holds the current bake or is read-only (owe_first).
    `mint_current`: a photo holding its bake and no DocumentID is planned its identity alone though the index did not
    record it this run (the one-off's, scripts/mint_identities.py; never an index's, D1), decoded here to be; and one
    holding its bake and a DocumentID its row does not record has its row given it (_record_held), its file written
    nothing. Not `write`: each folder is planned and counted (`planned`, `to_mint`, `to_mint_alone`, `to_record`,
    `current`, `incomplete`, `not_answered`, `cannot`, and its clips' `clips_to_give`, `clips_to_record` and
    `clips_left`), and nothing is written, a file or a row. `clips`, which clips
    of each written folder whose row records no identity are given theirs after its photos (_give_clips): None, none
    (the photos' one-off's); CLIPS_RECORDED, those `handed` (an index's); CLIPS_ALL, every one, and no photo planned,
    read or written (the clips' one-off's: a folder's photos are the run without --clips', or the next index's)."""
    baked, snapshot, walk, chunk_lines = Baked(), [], baking.walk(stop), [True]
    if write:
        owe_first(library, folders, handed)
    # One deadline for the run (Fields.together): a share away ends it at that folder, the rest baked by the next index.
    with fields.together():
        for number, folder in enumerate(folders, 1):
            if stop is not None and stop():
                break
            def say(files=None, number=number, folder=folder):
                told = folder_told(number, len(folders), baked, folder, files)
                logger.info("%s", told["sentence"])
                if each is not None:
                    each(told)
            say()

            def say_chunk(done, of, say=say):
                """A chunk's line is best effort: it is said inside the write, and a line that cannot be said (a repo-run
                server restarted on a .py save orphans its indexer, the stdout pipe's reader is gone) must not end the
                write with files still planned. Once one fails none is said for the rest of the bake."""
                if not chunk_lines:
                    return
                try:
                    say((done, of))
                except Exception as error:
                    chunk_lines.clear()
                    logger.warning("The bake's progress lines stop here, its writes go on: %s: %s", type(error).__name__, error)
            if clips != CLIPS_ALL:   # the clips' one-off reads no photo: its clips' pass looks for itself (stalled)
                to_bake, stored, unfingerprinted, id_alone, to_record = _planned(
                    library, fields, detector, folder, handed, baked, walk, mint_current, write)
                if not write:
                    baked.planned += len(to_bake)
                    baked.to_mint_alone += len(id_alone)
                else:
                    # A photo holding its bake already, and written nothing, has its row now: its file holds the bake.
                    _adopt(library, {key: (photo_id, decode, decode.stamp) for key, (photo_id, decode)
                                     in unfingerprinted.items() if key not in to_bake}, handed, baked)
                    written = None
                    if to_bake and not baked.stalled:
                        if not snapshot:
                            snapshot.append(snapshot_service.before_a_long_write(library))
                        written = _write(library, fields, stored, to_bake, baked, say_chunk, id_alone)
                    _adopt(library, _given_after(unfingerprinted, id_alone, written), handed, baked)
                    if to_record and not baked.stalled:
                        if not snapshot:
                            snapshot.append(snapshot_service.before_a_long_write(library))
                        baked.recorded += _record_held(library, to_record)
            if clips is not None and not (baked.stalled or fields.dead or baked.roots_changed):
                _give_clips(library, fields, folder, None if clips == CLIPS_ALL else handed, baked, snapshot, say_chunk,
                            write)
            if baked.stalled or fields.dead:
                baked.stalled = True
                break
            if baked.roots_changed:
                break
    return baked


def folders_owed_an_identity(library, clips=False):
    """[(folder, photos, with no identity)]: each folder (native) directly holding a photo of a baked kind (with `clips`,
    a clip: store.photos.IDENTITY_ALONE_KINDS) whose row records no identity, with how many photos of that kind it holds
    directly and how many of them record none, in path order: the folders the one-off plans (scripts/mint_identities.py),
    the photos its line accounts for. Rows only: the file's own read decides each photo (_minted, _record_held, _give_clips),
    and a rerun finds the photos given one since recorded (follow_fields)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        held = {paths.key(path) for path in store_photos.identities(conn)}
        rows = store_photos.stamps(conn, with_kind=True)
    finally:
        conn.close()
    folders, kinds = {}, store_photos.IDENTITY_ALONE_KINDS if clips else store_photos.BAKED_KINDS
    for _id, path, _mtime, _size, kind in rows:
        if kind in kinds:
            key = paths.key(os.path.dirname(path))
            spelled, photos, no_id = folders.get(key, (os.path.dirname(path), 0, 0))
            folders[key] = (spelled, photos + 1, no_id + (paths.key(path) not in held))
    return [folders[key] for key in sorted(folders) if folders[key][2]]


def owe_first(library, folders, handed):
    """Take away the fingerprint rows the index recorded this run (`handed`'s photos of a baked kind, directly in
    `folders`: a clip `handed` has none, and is not baked) before the
    bake plans anything: each is then planned as a photo with no row, and has one again only by its file's write
    (baking.follower) or _adopt. Whatever ends the run after this -- a stop, a share away, an exception, a process killed -- the
    photos it did not bake are owed (NO_FINGERPRINT) and the next index bakes them, the index's decode lost (one decode
    each). Deleting a row only makes a photo owed: a writer racing it loses nothing."""
    if not handed:
        return
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        ids = [photo_id for folder in folders
               for photo_id, path in inspection.under(conn, folder, store_photos.BAKED_KINDS)
               if paths.key(path) in handed and paths.key(os.path.dirname(path)) == paths.key(folder)]
    finally:
        conn.close()
    if ids:
        db.write_with_connection(library.path, lambda conn: photo_fingerprints.forget_photos(conn, ids),
                                 label="the fingerprints the index recorded of the photos its bake is to write")


def _planned(library, fields, detector, folder, handed, baked, walk, mint_current=False, write=False):
    """({paths.key(path): (path, values)} of the photos of `folder` to write -- to bake, or holding their bake and to be
    given their identity alone --, the folder as the library stores it, {paths.key(path): (photo id, _Decode)} of those
    planned that have no fingerprint row, current or to bake, the keys of those to be given their identity alone, and
    {paths.key(path): (path, the DocumentID its file holds)} of those holding their bake and an identity their row does
    not record, under `mint_current` only: their row to be given it), counting into `baked` the photos current, to
    record, not answered and that cannot be planned. A photo's identity is minted here (_minted), once, after its second
    plan; with `mint_current`, one holding its bake and no id is decoded for it. `write`: a folder holding a photo
    ExifTool reads and writes (a PNG, a TIFF: 42 in 5 folders of the libraries, counted 2026-12-01) raises
    Refused(field_values.NOT_STARTED_TO_WRITE) before a photo of it is planned when no ExifTool will start, ending the
    run once (Fields.ready_to_write), never each such photo read as unreadable and its start tried again; a folder of
    JPEGs starts none (J3c)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        keys = baking.keys(conn, detector)
        stored = store_roots.to_row(conn, folder)
        # A clip's file is never baked: planned, it would be counted a photo that cannot be.
        group = [(photo_id, path) for photo_id, path in inspection.under(conn, folder, store_photos.BAKED_KINDS)
                 if paths.key(os.path.dirname(path)) == paths.key(folder)]
        fingerprinted = photo_fingerprints.fingerprinted(conn, [photo_id for photo_id, _path in group])
        if write and group:
            fields.ready_to_write([path for _id, path in group])
        read = baking.FolderRead(fields, [path for _id, path in group], also=(DOCUMENT_ID,))
        rows = store_photos.rows_of(conn, [path for _id, path in group]) if mint_current else {}
        to_bake, unfingerprinted, id_alone, to_record = {}, {}, set(), {}
        for photo_id, path in group:
            photo, decode = baking.PhotoAt(path, read, walk), _Decode(path, handed)
            plan = photo.plan(conn, keys)
            if isinstance(plan, baking.ToBake) or (isinstance(plan, baking.Current) and (
                    photo_id not in fingerprinted or (mint_current and _held_id(read, path) == ""))):
                plan = photo.plan(conn, keys, decode)
            if photo_id not in fingerprinted and decode.digest is not None and isinstance(
                    plan, (baking.ToBake, baking.Current)):
                unfingerprinted[paths.key(path)] = (photo_id, decode)
            minted = _minted(path, read, handed, decode, plan, mint_current)
            if (minted is not None or isinstance(plan, baking.ToBake)) and _incomplete(path, decode, baked):
                continue
            if minted is not None:
                baked.to_mint += 1
                to_bake[paths.key(path)] = (path, {**(plan.values if isinstance(plan, baking.ToBake) else {}),
                                                   DOCUMENT_ID: [minted]})
                if isinstance(plan, baking.Current):
                    id_alone.add(paths.key(path))
            elif isinstance(plan, baking.ToBake):
                to_bake[paths.key(path)] = (path, plan.values)
            elif mint_current and isinstance(plan, baking.Current) and paths.key(path) in rows and not rows[
                    paths.key(path)][2] and _held_id(read, path):
                to_record[paths.key(path)] = (path, _held_id(read, path))
                baked.to_record += 1
            elif isinstance(plan, baking.Current):
                baked.current += 1
            elif photo.not_answered:
                baked.not_answered += 1
            else:
                baked.cannot[plan.kind] += 1
    finally:
        conn.close()
    baked.stalled = baked.stalled or read.stalled
    return to_bake, stored, unfingerprinted, id_alone, to_record


def _minted(path, read, handed, decode, plan, mint_current=False):
    """A new identity for the photo at `path` (identity.to_give, the one rule), or None: for one whose picture decoded in full
    (`decode`: the index's, handed over, or the bake's own) and whose file holds no DocumentID (the folder's `read`),
    planned to bake (`plan` ToBake: written anyway, the index's this run or not), or holding its bake (Current: a write
    for the id alone) when the index recorded it this run (`handed`) at the stamp its file is at still, or, with
    `mint_current`, whether it did or not (the one-off's: bake_folders). A file that may
    be an incomplete copy is written nothing, its identity with the rest (_incomplete); one changed between the plan and
    the write is a conflict (write_fields' read just before it)."""
    if isinstance(plan, baking.Current):
        recorded = handed.get(paths.key(path))
        if not mint_current and (recorded is None or not _still_at(recorded[0], decode.stamp)):
            return None
    elif not isinstance(plan, baking.ToBake):
        return None
    return identity.to_give(_held_id(read, path), decode.digest is not None)


def _held_id(read, path):
    """The DocumentID the folder's `read` found the file at `path` holding: its text, "" for none, None for a file it
    could not read (no answer)."""
    held = read.of(path)
    return None if isinstance(held, Exception) else (core_fields.read_document_id(held) or "")


def _record_held(library, to_record):
    """Give each photo's row of `to_record` ({paths.key(path): (path, the DocumentID its file holds)}: holding its bake,
    planned Current) the identity its file holds, as a read of the file records it (store.photos.follow_fields with no
    stat: raw_metadata's XMP:DocumentID and document_id, the stamp kept, the derived rows rebuilt), in one transaction;
    how many rows went from recording no identity to the file's. A row that came to record one since its folder was
    planned (an index of it meanwhile) is left as it is, and a row gone is not counted: counted from the rows read
    again after, not from what was asked."""
    photo_paths = [path for path, _held in to_record.values()]

    def record(conn):
        before = store_photos.rows_of(conn, photo_paths)
        owed = [key for key in to_record if key in before and not before[key][2]]
        batch = derived.Batch(conn)   # the tag tree read once for the folder, in this transaction
        for key in owed:
            path, held = to_record[key]
            store_photos.follow_fields(conn, path, {DOCUMENT_ID: [held]}, batch=batch)
        after = store_photos.rows_of(conn, photo_paths)
        return sum(1 for key in owed if key in after and after[key][2] == to_record[key][1])
    recorded = db.write_with_connection(library.path, record,
                                        label="the identities %d photo(s) hold in their files" % len(to_record))
    if recorded:
        logger.info("%d photo(s) given in their row the identity their file holds", recorded)
    return recorded


def _give_clips(library, fields, folder, recorded, baked, snapshot, on_chunk, write=True):
    """Give each clip directly in `folder` whose row records no identity one (the module), of `recorded` alone ({paths.key:
    ...}, the clips the index recorded this run) unless it is None: planned by identity.to_give
    of the none its row records and its guard (field_values.clip_whole), written as the folder's second internal change
    (_write: each file read again just before, one holding an id since kept, _mint_kept, its row following; the first
    write of the run takes the run's snapshot, `snapshot`); counted in `baked` from what the write reported, never what
    was asked. A share that does not answer ends the run (stalled). Not `write`: each is planned as its write would be
    (field_values.clip_planned, its guard and its patch in one walk of its boxes; the DocumentID each holds read as the
    write reads it, core.fields.CLIP_IDENTITY) and
    counted (`clips_to_give` by how, `clips_to_record`, `clips_left`), nothing written."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        stored = store_roots.to_row(conn, folder)
        group = [path for _id, path in inspection.under(conn, folder, store_photos.IDENTITY_ALONE_KINDS)
                 if paths.key(os.path.dirname(path)) == paths.key(folder)]
        rows = store_photos.rows_of(conn, group)
    finally:
        conn.close()
    to_give, planned = {}, {}
    for path in group:
        if paths.key(path) not in rows or rows[paths.key(path)][2] or (recorded is not None
                                                                        and paths.key(path) not in recorded):
            continue
        try:
            if write:
                minted = identity.to_give("", field_values.clip_whole(path))
            else:   # a dry run walks its boxes once: its guard, to the one rule, and the patch of the id it gives
                minted, how = field_values.clip_planned(path, lambda whole: identity.to_give("", whole), DOCUMENT_ID)
        except field_values.NotAnswered:
            baked.not_answered += 1
            baked.stalled = True
            return
        except OSError as error:
            if isinstance(error, FileNotFoundError) and shares.stamp_of(path) is None:   # a share asleep is not gone
                baked.clips_gone += 1   # deleted outside the app: no failure, as the photos' pass counts one (baking)
                continue
            logger.info("A clip's boxes could not be read for its identity, written nothing: %s: %s", path, error)
            baked.failed += 1
            continue
        if minted is None:
            baked.clips_left += 1
        elif not write:
            planned[paths.key(path)] = (path, how)
        else:
            to_give[paths.key(path)] = (path, {DOCUMENT_ID: [minted]})
    if planned:
        _count_planned(fields, planned, baked)
    if not to_give:
        return
    if not snapshot:
        snapshot.append(snapshot_service.before_a_long_write(library))
    written = Baked()
    result = _write(library, fields, stored, to_give, written, on_chunk, read=core_fields.CLIP_IDENTITY, kind="clip(s)")
    why = {paths.key(path): str(sentence) for path, sentence in result.errors}
    refused = [why.get(paths.key(path), "") for path in result.details.get(file_changes.WRITER_REFUSED, [])]
    left = sum(1 for sentence in refused if images.CLIP_NOT_PATCHED in sentence)
    held = sum(1 for sentence in refused if in_place.OPEN_ELSEWHERE in sentence)
    baked.clips_given += written.minted
    baked.clips_recorded += _ids_recorded(library, [path for path, _values in to_give.values()]) - written.minted
    baked.clips_left += left
    baked.clips_held += held
    baked.conflicts += written.conflicts
    baked.not_answered += written.not_answered
    baked.failed += written.failed - left - held
    baked.pictures_refused += written.pictures_refused
    baked.refused.update(written.refused)
    baked.stalled = baked.stalled or written.stalled
    baked.roots_changed = baked.roots_changed or written.roots_changed


def _count_planned(fields, planned, baked):
    """Count in `baked` the clips of `planned` ({paths.key(path): (path, how its patch places an id: None, not at all)}),
    of a dry run: each whose file holds a DocumentID (read as the write reads it before it, its row to be given it:
    _mint_kept) `clips_to_record`, else each the patch places `clips_to_give` by how, else `clips_left`. A share that does
    not answer the read ends the run (stalled); a clip it could not read is counted failed."""
    read = fields.read([path for path, _how in planned.values()], list(core_fields.CLIP_IDENTITY))
    for key, (_path, how) in planned.items():
        held = read.get(key)
        if isinstance(held, field_values.NotAnswered):
            baked.not_answered += 1
            baked.stalled = True
        elif isinstance(held, Exception) or held is None:
            baked.failed += 1
        elif core_fields.read_document_id(held):
            baked.clips_to_record += 1
        elif how is None:
            baked.clips_left += 1
        else:
            baked.clips_to_give[how] += 1


def _ids_recorded(library, clip_paths):
    """How many of `clip_paths`, each recording no identity when its folder was read, record one now: rows only."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return sum(1 for _id, _path, document_id in store_photos.rows_of(conn, clip_paths).values() if document_id)
    finally:
        conn.close()


def _incomplete(path, decode, baked):
    """Is the file at `path`, planned to be written, to be written nothing: it may be an incomplete copy (#407:
    images.incomplete of the zeros its `decode` counted, the index's of the file at the stamp it is at, or the bake's
    own), counted in `baked.incomplete` and left in _planned's photos with no row for theirs (_adopt: no write would change
    it; a copy put back has another stamp and is read again). Asked only of a photo the bake would write, which its
    second plan decoded."""
    if not images.incomplete(decode.zeros):
        return False
    logger.info("Possibly an incomplete copy, not written: %s ends in %d zero bytes", path, decode.zeros)
    baked.incomplete += 1
    return True


def _mint_kept(path, held, values):
    """`values` to write into the file at `path` holding `held` just now, but for an identity planned where the file has
    come to hold one since its folder was read (another library's bake of a folder both hold, at once): that one is the
    photo's, never written over, and planned as it is, so the photo's row records it with the write."""
    found = core_fields.read_document_id(held)
    if DOCUMENT_ID not in values or not found:
        return values
    logger.info("Holds an identity given since its folder was read, kept: %s", path)
    return {**values, DOCUMENT_ID: [found]}


def _still_at(recorded, now):
    """Is the file whose look answered `now` (shares.stamp_of's) at `recorded`, the (mtime, size) the index recorded it
    under (None: not recorded)? The project's one rule of a stamp (photo_fingerprints.same_picture, as adopt asks it)."""
    return isinstance(now, tuple) and photo_fingerprints.same_picture(recorded, now) == photo_fingerprints.STAMPED


class _Decode:
    """The digest of the photo's upright decode, as plan_photo asks it: the index's, handed over, while the file is at
    the stamp the index recorded it under (a file changed since holds another picture, perhaps); or decoded now. Keeps
    the digest, the zero bytes the file ends in (images.ZERO_TAIL_INFO: the decode's count, read with it) and the stamp
    of the file it was taken of (`digest`, `zeros`, `stamp`; None until asked)."""

    def __init__(self, path, handed):
        self.path, self.handed, self.digest, self.zeros, self.stamp = path, handed, None, None, None

    def __call__(self):
        stamp, digest, zeros = self.handed.get(paths.key(self.path), (None, None, None))
        now = shares.stamp_of(self.path)
        if digest is None or not _still_at(stamp, now):
            picture = images.opened(self.path, upright=True)
            digest, zeros = images.fingerprint(picture), picture.info.get(images.ZERO_TAIL_INFO, 0)
        self.stamp, self.digest, self.zeros = now, digest, zeros
        return digest


def _given_after(unfingerprinted, id_alone, written):
    """The photos of `unfingerprinted` (_planned's) given their row after the folder's write (`written`, its Result; None:
    nothing written), {key: (photo id, _Decode, stamp)}: each planned with its identity alone (`id_alone`) whose file
    holds it now -- written, at the stamp the write recorded it under (its vector follows the write), or found holding it
    at the write's read, at its decode's -- and each whose write failed on a file marked read-only (file_changes'
    `read_only`: a write no retry changes). A write that failed otherwise, a conflict, a photo not answered or not
    reached leaves the photo owed."""
    if written is None:
        return {}
    done = {paths.key(path) for path in written.details.get("written", {})}
    stamps = written.details.get("stamps", {})
    read_only = {paths.key(path) for path in written.details.get("read_only", [])}
    return {key: (photo_id, decode, stamps.get(key) or decode.stamp) for key, (photo_id, decode) in unfingerprinted.items()
            if key in read_only or (key in id_alone and key in done)}


def _adopt(library, given, handed, baked):
    """Give its decode's fingerprint row (photo_fingerprints.adopt) to each photo of `given` ({key: (photo id, _Decode,
    the stamp of the file it describes)}, of _planned's photos with no row: the index's this run among them, owe_first),
    the caller's choice of them: before the write, those whose file holds the library's current bake and are written
    nothing; after it, _given_after's. Nothing else: a written file's row followed its write, and a photo not written
    for any other reason stays owed. Counted in `baked.adopted`, but for those whose fingerprint `handed` holds: the
    index recorded theirs this run, and given back it is nothing new to say."""
    # A file whose look did not answer when it was decoded has no stamp to hold the vector's against: no row.
    given = {key: found for key, found in given.items() if isinstance(found[2], tuple)}
    if not given:
        return

    def adopt(conn):
        photo_key = settings.photo_key_on(conn)
        return sum(photo_fingerprints.adopt(conn, photo_id, photo_key, stamp, (images.FINGERPRINT_KEY, decode.digest))
                   and handed.get(key, (None, None))[1] is None
                   for key, (photo_id, decode, stamp) in given.items())
    baked.adopted += db.write_with_connection(library.path, adopt, label="the fingerprints of the photos whose files hold their bake")


def _write(library, fields, stored, to_bake, baked, on_chunk, id_alone=frozenset(), read=_READ, kind="photo(s)"):
    """Write the photos of one folder to bake as one internal change, each file read again before its write, and count
    in `baked` what the write reported (its Result: the change is erased once it finishes, its conflicts of NOTES kept),
    a photo of `id_alone` (holding its bake, planned with its identity alone) given it counted `alone`, not `written`;
    `on_chunk(done, of)` as each chunk of its files ends (write_fields); `read`, the fields read of each file before its
    write (the bake's and the identity; a clip's, its identity alone); `kind`, what the log line names them."""
    kept = set()   # the photos that came to hold an identity since their folder was read (_mint_kept)

    def plan(path, held):
        planned = to_bake[paths.key(path)][1]
        values = _mint_kept(path, held, planned)
        if values is not planned:
            kept.add(paths.key(path))
        return file_changes.Plan(after=values)

    result = file_changes.write_fields(
        library, baking.INDEX_OPERATION, fields, [path for path, _values in to_bake.values()], list(read), plan,
        summary={"folder": stored}, on_chunk=on_chunk)
    unanswered = {paths.key(path) for path in result.details.get("not_answered", [])}
    conflicts = len(result.details.get("conflicts", []))
    # Minted: written, its id with it (in the stamps of the files written, not taken out by the read back).
    written = {paths.key(path) for path in result.details.get("written", {})} & set(result.details.get("stamps", {}))
    minted = {key for key, (_path, values) in to_bake.items() if DOCUMENT_ID in values and key not in kept and key in written}
    alone = len(minted & set(id_alone))
    baked.planned += len(to_bake)
    baked.written += result.changed - alone
    baked.current += len(result.details.get("written", {})) - result.changed + alone
    baked.alone += alone
    baked.conflicts += conflicts
    baked.not_answered += len(unanswered)
    baked.pictures_refused += result.details.get("pictures_refused", 0)
    if minted:
        logger.info("%d %s of %s given an identity", len(minted), kind, stored)
    baked.minted += len(minted)
    for path, why in result.errors:
        # The reason a write failed: the counts say how many, only this says why (#3526).
        logger.warning("Not written, %s: %s", path, why)
    baked.failed += max(0, len({paths.key(path) for path, _why in result.errors} - unanswered) - conflicts)
    if (result.details.get("stopped") or {}).get("share"):
        baked.stalled = True
    elif result.details.get("roots_stopped"):
        baked.roots_changed = True
        baked.refused[ROOTS_CHANGED] += 1
    elif result.refused:
        baked.refused[result.refused] += 1     # its sentences give counts, never a path (file_changes.too_many, batches.claim)
    return result
