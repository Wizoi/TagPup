"""Reading and writing the fields a journaled bulk edit changes in a photo file.

A bulk edit records, for each file, the fields it found and the fields it leaves
(tagpup.services.file_changes; docs/ARCHITECTURE.md, phase 7.5): its keywords, its
captions, its dates, its identity. This reads those fields as the journal keeps them --
each a list of texts (tagpup.core.fields.field_values) -- and writes them, forward, again
after a crash, or back in an undo, through the one writer, so a file is written the same
way whichever of the three it is.

A field written with an empty value is cleared: ExifTool reads an empty list as "no
change", so a cleared field is an explicit '-FIELD=' (tagpup.core.fields), in the one
command that sets the rest. It was a second command, and a crash between the two left a
file holding neither what it held nor what it was to hold (docs/findings.md, #271). The
photo's identity goes in that command too (#282).

A struct field (tagpup.core.fields.STRUCT_FIELDS: a bake's regions) is one text, read with -struct and made the canonical
text of what ExifTool answers (tagpup.files.bake.region_text), written whole as that text by the library, which reads
it back into the structure it lays (bake.structure), and cleared whole. ExifTool is the tests' oracle alone
(tests/oracle.py: its read, its write, and the namespace it reads TagPup's bake fields by): nothing here starts it
(docs/plans/metadata-step-x.md, X5).

**The picture check** (#2377; DECISIONS 2026-11-03). Photo files rewritten through this PC had bytes of their picture
data changed, a few at a 64-byte stride, after an ordinary write. So a rewrite never writes over a photo: it writes the
new file beside it (at in_place.scratch_of), its picture bytes -- a JPEG's from its first scan to its end, a
PNG's from its first IDAT to its end, a TIFF's strips (containers.picture_of) -- are compared with the photo's, and only
when they are equal is the new file moved over the photo (os.replace of a file beside it, on its volume: a move, never a
copy). A new file whose picture differs is removed and the write raises PictureChanged, the photo untouched. What it
does not catch: a byte changed in the metadata the rewrite wrote (outside the picture), which only the read back of the
fields finds; a fault below the SMB client's cache, since the new file is read back through it (a warm re-read of a
share's file is a few ms against hundreds cold: #2388). A new file does not carry the photo's attributes: a photo marked
hidden or system loses the mark at its write (#2389).

**A patch in place** (DECISIONS 2026-11-02, "THE JPEG PATCH IS BUILT WITH THE VIDEOS'"; the own writer, on since 4d of
docs/PLAN_OWN_METADATA.md). A journaled write (one given `saving`) of a JPEG whose new fields fit its old EXIF, IPTC and
XMP segments writes only those bytes (tagpup.files.in_place.patch_jpeg). The new segments are TagPup's
own writer's (tagpup.files.segment_edits.new_header), given the journal's values by field, which writes a keyword or
caption save into the XMP copy alone and answers the copies it left (fields.XMP_ONLY). What does not fit
is the library's own rewrite (segment_edits.new_file, written beside the photo by in_place.rewrite, checked and
moved: docs/plans/own-metadata-library.md, J3a); so is every write given no `saving` (a just-look photo's). A PNG's
and a TIFF's write is the library's rewrite alone (segment_edits.new_png, new_tiff, P1 cut 2: a PNG's chunks replaced
where they stand, a TIFF's new values appended and their entries repointed, its picture compared and moved), never a
patch. Every write of a photo is the library's alone (J3c, P1): one it refuses -- a field no editor writes
(fields.EDITED_AS), a layout in_place._head_of refuses (no JPEG, PNG or TIFF by its first bytes: a WebP, a BigTIFF; no
picture, two XMP segments, two APP13 that are not one Photoshop stream), a block an editor refuses, a turn of a PNG
holding no eXIf, a value it cannot spell -- is Refused with its sentence (WRITE_REFUSED), nothing written.
ExifTool writes nothing of the app's: its rewrite is the tests' oracle's (tests/oracle.py, which
tools/metadata_check.py compares the library's writer with). The picture is
never read or written by a patch; the journal checks
the bytes it changed, and the fields read back, before the file is done (tagpup.services.file_changes._verified), and
reads no other byte of the file.

**A read** (docs/plans/own-metadata-library.md, J2, P1 and C1). A file is read by its first bytes, whatever its name says:
a JPEG, a PNG, a TIFF or a clip by the library's own reader, never by ExifTool: a JPEG's header by segment_edits.held, a
PNG's text chunks and eXIf and a TIFF's IFDs by segment_edits.held_in, a MOV's, an MP4's or an M4V's boxes by
clip_fields (its XMP, QuickTime dates, title, location, lens, camera and Windows Tags; a clip holds no copy outside XMP,
fields.asked_of_a_clip), each read in one open (in_place.header_held). A file whose name says a clip but whose first
bytes are no MOV's, MP4's or M4V's (an older format: .wmv, .mpg, .avi, .mod) is OldFormat, nothing of it read (owner,
2026-12-07): Convert makes it an MP4. A file whose first bytes are none of these (a WebP, a BigTIFF, a file of no format)
is Unreadable with NOT_A_PHOTO_READ, nothing of it read and no ExifTool started (owner, 2026-12-07; docs/plans/
metadata-step-x.md, X2): the index records it so, stamped, and reads it again only when it changes. A
photo the own reader refuses is Unreadable with its sentence; one it could not open (gone, held open by another
program) is Unreadable with the OS's words; one whose share does not answer is NotAnswered, and so is every file after
it in the call, unopened (one read waits one deadline).

**A clip** (DECISIONS 2026-11-05, M7). A clip's file is never ExifTool's to write: a journaled save of its tags, title,
name or Date Taken (fields.CLIP_FIELDS) patches its XMP alone (tagpup.files.in_place.patch_clip, its packet segment_edits.new_packet's),
on since the owner's trial on 20 copies (DECISIONS 2026-11-07, item 4); every other write of a clip is refused before a byte (a Refused, its sentence
the owner's), and so is one the patch cannot place (images.CLIP_NOT_PATCHED). Its Date Taken is written into its QuickTime
headers too, in the same patch (fields.CLIP_HEADER_DATES; DECISIONS 2026-11-13), never without its XMP date beside it
(clip_refused): the library reads a clip's XMP date first, so it never reads a header TagPup wrote. Those three fields are
read by TagPup's own walk of the clip, every box of each kind (clip_fields, _own_row): ExifTool answers one box of each, and a
write's before, its verify and its undo are of every box (#3004). A clip's identity (fields.CLIP_IDENTITY, its XMP
DocumentID) is written by one write alone, the index's bake's (Fields.write's `minting`, clip_refused; DECISIONS
2026-11-28): no page's write names it, and a later save edits the packet around it.
"""
import contextlib
import errno
import logging
import os
import stat
import zlib

from tagpup.core import dates, fields, paths
from tagpup.core.result import Refused
from tagpup.files import (bake, clip_fields, clip_patch, containers, images, in_place, lock_owners, metadata,
                          segment_edits, shares)

logger = logging.getLogger(__name__)

#: Why a file the own reader could not open is Unreadable: the OS's words follow (a file gone since it was listed, one
#: held open by another program). It names no path.
NOT_OPENED = "its file could not be opened: %s"

#: What a whole read for the index asks beside METADATA_FIELDS (Fields.whole's `bakes`): a bake's fields, kept out of the
#: record's raw_metadata (the turn of its regions is the decode's: tagpup.services.bake_reading). The own reader answers
#: a structure as ExifTool's -struct does (segment_edits.held, held_in; tests/test_an_index_reads_a_bake.py).
BAKE_FIELDS = tuple(bake.FIELDS)


def _patched(photo_path):
    """Whether a journaled write of `photo_path` may be the own writer's patch in place (in_place.patch_jpeg), which
    leaves copies outside XMP as they were (left_as_they_were): a JPEG's alone, by its name; a PNG's or a TIFF's write is
    always the library's rewrite. The one statement of it: _write and left_as_they_were ask it."""
    return images.content_type(photo_path) == "image/jpeg"


#: Seconds the picture check may take to read the photo and its new file (shares.bounded): a share that does not answer
#: in it is away, and the write fails as a stalled share's does, the photo as it was.
CHECK_SECONDS = 30.0

#: The bytes the picture check reads at a time.
BLOCK = 1 << 20

#: Why a write is refused: the photo is a JPEG, a PNG or a TIFF whose picture cannot be found (no scan, no IDAT, no
#: strips: containers.picture_of), so a new file could not be checked against it.
NO_PICTURE = ("it holds no picture data that could be found (a JPEG's scan, a PNG's IDAT, a TIFF's strips), so a "
              "write of it could not be checked; nothing was written")

#: Why a write is refused: the photo's read for the picture check failed (a share erred part-way: Unreadable.error), so
#: whether it holds a picture is not known. Nothing was written; a second try may succeed.
UNREAD = "it could not be read for the picture check, so nothing was written; try again"

#: Why a write failed whose checked new file could not be moved over the photo (a photo marked read-only, copied off a
#: disc; one open in another program): the OS's own words, then this. It names no path: a photo is named by its id.
NOT_MOVED = ("its new file could not be put in place of it (%s): the photo may be marked read-only or open in another "
             "program; the new file was removed and the photo is as it was")

#: Why a write failed, off Windows, whose checked new file could not take the photo's group and mode before the move
#: (_given_the_photos_mode): the OS's words, then this; NOT_GROUPED when the group was refused. Neither names a path.
NOT_GIVEN = ("its new file could not be given the photo's group and mode (%s); the new file was removed and the photo "
             "is as it was")
NOT_GROUPED = ("its new file could not be given the photo's group (%s): TagPup's user is not in that group, so give the "
               "photo a group it is in and save again; the new file was removed and the photo is as it was")

#: Why the library's rewrite failed whose photo's folder did not answer in in_place.SECONDS: the photo is as it was, and
#: its new file, as far as it was written, is left beside it for the scratch rules (file_changes.removed_scratch).
REWRITE_NOT_ANSWERED = "its folder did not answer the write of its new file in %d s; the photo is as it was"

#: Why a rewrite's checked new file was not moved over a photo whose bytes before its picture are no longer those the
#: rewrite read: another process wrote it meanwhile (a patch of the server's while the CLI rewrote it). Removed.
CHANGED_MEANWHILE = ("it was written by another program while its new file was made; the new file was removed and the "
                     "photo is as that write left it")

#: Why a patch in place failed whose photo's folder did not answer (in_place.Away) in in_place.SECONDS: the file is
#: settled by its bytes (file_changes._by_bytes).
PATCH_NOT_ANSWERED = "its folder did not answer the patch of its fields in %d s; it is settled by its bytes the next time"

#: Why a JPEG's or a PNG's write the library refuses is not made (segment_edits.new_file's or new_png's sentence, or
#: in_place.NOT_REWRITTEN, follows): every such write is the library's alone, never ExifTool's
#: (docs/plans/own-metadata-library.md, J3c, P1), a keyword, a caption, a turn, a date and a bake alike.
WRITE_REFUSED = "TagPup could not write these fields into it, so nothing was written: %s"


class Seen:
    """What a journaled write saw of the bytes of the file it wrote, for its audit record (tagpup.store.write_audit),
    filled by write() when given one, from nothing but what the write reads anyway: `method`, REWRITE (a new file, the
    library's or ExifTool's, moved over the photo), PATCH (the own writer's patch of a JPEG's header) or CLIP_PATCH; `spans`, [(at, old
    bytes, new bytes)]: a rewritten photo's bytes outside its picture (containers.outside: a JPEG's or a PNG's before
    its first scan, its first IDAT; a TIFF's around its strips, what it appended among them) before and after, a clip's
    patched ranges; `picture_crc`, the CRC32 of a rewritten photo's picture (containers.picture_of) as the picture check
    read it, the photo's and the new file's being the same, or None: a patch leaves the picture untouched and does not
    read it."""

    def __init__(self):
        self.method, self.spans, self.picture_crc = None, (), None


#: How a write wrote its file (Seen.method).
REWRITE, PATCH, CLIP_PATCH = "rewrite", "patch", "clip patch"


class Unreadable(Exception):
    """A photo whose fields could not be read: missing, locked, or not a photo."""


class NotAnswered(Unreadable):
    """A photo of a batch ExifTool did not answer for in its deadline (a share gone away, a disk that stopped): nothing is
    known of the file, not even that it cannot be read, so a reader leaves it unread."""


class NotPatched(Refused):
    """A clip's write refused, nothing written, because the patch cannot place it (images.CLIP_NOT_PATCHED, its
    sentence): its type, not its sentence, is what a caller tells it apart by (file_changes.WRITER_REFUSED;
    services.bake_after_index._give_clips counts the clip left by its layout, #3516)."""


class PictureChanged(Exception):
    """The new file a rewrite wrote of a photo holds picture bytes other than the photo's (the picture check, #2377): it
    was removed, and the photo is as it was. Every writer of a photo writes once more (written_once_more)."""


#: Why a write failed whose new file's picture differed from the photo's in both of its tries (written_once_more).
CHANGED_TWICE = "its write changed the picture's bytes twice; the new file was discarded each time and the photo is as it was"


def _value(row, field):
    value = row.get(fields.read_key(field))
    if fields.is_struct(field) and value is not None:
        try:
            return [bake.region_text(value)]
        except ValueError as error:
            raise Unreadable("Its %s could not be read: %s" % (field, error)) from None
    return fields.field_values(value)


def _held(row, wanted):
    return {field: _value(row, field) for field in wanted}


def _read(photo_paths, wanted, also=(), records=None, stop=None, kinds=None):
    """{paths.key(path): {field: its values}} of each photo in `photo_paths`, for the fields in `wanted`; an Unreadable in
    place of the fields of a photo that could not be read (_own_row: NOT_A_PHOTO_READ of a file of no format the library
    reads), a NotAnswered of one whose share did not answer, and of every photo after it, unopened (one read waits one
    deadline). The one batch reader: an operation's reads (Fields.read, Fields.whole, Fields.read_one) go through it, each
    file opened once by the library's own reader. `also` are fields asked as well, answered only in `records`, when
    given: {paths.key(path): the row read} of each photo read (in ExifTool's shape: _own_row). `stop`, a threading.Event:
    once it is set nothing more is read, and the photos not reached are left out of the answer (a batch asked to stop
    while it plans, tagpup.services.file_changes). `kinds`: Fields.whole's."""
    wanted = list(dict.fromkeys(wanted))
    if records is None:
        records = {}
    found, away = {}, None
    asked = list(dict.fromkeys(wanted + list(also)))
    for path in photo_paths:
        if stop is not None and stop.is_set():
            break
        key = paths.key(path)
        if away is not None:
            found[key] = away
            continue
        try:
            row = _own_row(path, asked, (kinds or {}).get(path))
            found[key], records[key] = _held(row, wanted), row
        except NotAnswered as error:
            away = found[key] = error
            logger.warning("%s; the files after it were not read", error)
        except Unreadable as error:
            found[key] = error
    return found


def opened():
    """The face for one operation (a batch of the index, a refresh, a page's look, a journaled write, a bake run, a
    settle, an undo). Every read and write of it is the library's own, and opening never raises."""
    return Fields()


class Fields:
    """The reads and writes of one operation (opened). A read whose share does not answer leaves that file and every
    later file of the call unread (NotAnswered), and the next call reads again: a long-lived Fields never leaves every
    later photo unread after one share hiccup. Inside together(), for the whole block."""

    def __init__(self):
        # Inside together(): the NotAnswered of the block's first read whose share did not answer (_unless_away).
        self._together, self._away = False, None

    def __enter__(self):
        return self

    def __exit__(self, *problem):
        return False

    @contextlib.contextmanager
    def together(self):
        """One deadline across the reads of one operation: from the first read whose share did not answer to the block's
        end, every read fails at once (NotAnswered of every file after it, unopened), so the operation waits one deadline,
        never one a file, nor a second for the read that settles the file whose write timed out (#1927). One journaled
        write (file_changes.write_fields), one settle, one bake run; never a span that holds ffmpeg (Convert opens a
        Fields an operation). Inside another together(), the outer block's; after the block, the next read reads again."""
        if self._together:
            yield self
            return
        self._together = True
        try:
            yield self
        finally:
            self._together, self._away = False, None

    @property
    def dead(self):
        """Has a read of the together() block this is in gone unanswered in its deadline?"""
        return self._away is not None

    def _unless_away(self, photo_paths, read):
        """`read()`'s answer ({paths.key(path): fields or Unreadable}) of `photo_paths`; inside together(), once a read
        of the block met a share that did not answer, NotAnswered of each, none opened (one read waits one deadline)."""
        if self._away is not None:
            return {paths.key(path): self._away for path in photo_paths}
        found = read()
        if self._together:
            self._away = next((held for held in found.values() if isinstance(held, NotAnswered)), None)
        return found

    def read_one(self, photo_path, wanted, *, whole=False):
        """The fields `wanted` of one file, as read gives them; raises Unreadable (NotAnswered, of one not answered in its
        deadline). `whole`, (them, its raw_metadata in the shape the index records it, metadata.raw_metadata): the file
        read whole beside them."""
        key, records = paths.key(photo_path), {}

        def one():
            try:
                return {key: _read_one(photo_path, wanted)}
            except Unreadable as error:
                return {key: error}
        if not whole:
            held = self._unless_away([photo_path], one)[key]
            if isinstance(held, Exception):
                raise held
            return held
        held = self._unless_away([photo_path], lambda: _read([photo_path], wanted, fields.METADATA_FIELDS, records))[key]
        if isinstance(held, Exception):
            raise held
        return held, metadata.raw_metadata(records[key])

    def read_back(self, photo_path, wanted, *, whole=False):
        """What a write just made of the file (before it is done), or what a settle finds of one: read_one's answer,
        after the write path's own check of the bytes it wrote (in_place.held). A JPEG's, a PNG's or a TIFF's is the own
        reader's, whichever wrote it; a MOV's, an MP4's or an M4V's the clip reader's (clip_fields, _own_row); a file of no
        format the library reads is never written (docs/plans/own-metadata-library.md, Q10: the oracle confirms the
        reader in the suite)."""
        return self.read_one(photo_path, wanted, whole=whole)

    def write(self, photo_path, values, *, saving=None, scratch_written=None, again=None, minting=False, seen=None):
        """`values` into the file (write: a JPEG's the own patch where it fits, given `saving`, else the library's rewrite
        beside the photo, its picture checked, then moved; a PNG's or a TIFF's that rewrite); `minting`, the index's bake's write, which alone may give a clip its
        identity (clip_refused). `again()`, given, is called before a second write when the first's new
        file's picture differed, and that one is made (written_once_more). Returns the fields left holding what they
        held. `seen`, a Seen, is filled with what the write saw of the file's bytes. Every write is the library's alone (a
        patch, its rewrite, or Refused; a clip's patch: _write)."""
        options = {name: value for name, value in (("saving", saving), ("scratch_written", scratch_written),
                                                   ("minting", minting or None), ("seen", seen)) if value is not None}
        if again is None:
            return _write(photo_path, values, **options)
        return _written_once_more(photo_path, values, again, **options)

    def left_as_they_were(self, values, photo_path):
        """The fields of `values` a journaled write of `photo_path` leaves holding what they held (left_as_they_were)."""
        return left_as_they_were(values, photo_path)

    def read(self, photo_paths, wanted, *, stop=None):
        """{paths.key(path): {field: its values}} of each of `photo_paths`, for the fields in `wanted`, through the one
        batch reader (read): an Unreadable in place of a photo that could not be read, a NotAnswered of one whose share
        did not answer (it and every photo after it in this call). `stop`, a threading.Event, read's (a batch asked to
        stop while it plans)."""
        photo_paths = list(photo_paths)
        if not photo_paths:
            return {}
        return self._unless_away(photo_paths, lambda: _read(photo_paths, wanted, stop=stop))

    def whole(self, photo_paths, *, people=None, bakes=False, kinds=None):
        """A record of each of `photo_paths`, in order, as the index records it (tagpup.files.metadata.structure), read
        through the one batch reader (_read).

        A photo whose read failed is opened once (_why_unread): held open by another program (an editor: the OS's
        sharing violation) or on a share that does not answer, it is left UNREAD, as is a photo whose share did not answer
        its read, or whose stat failed: its record has no stamp (mtime and size None) and says why in `unread`
        (metadata.HELD, NOT_ANSWERED, NO_STAT), so nothing records it as read and the next index reads it. Any other photo
        the reader refuses (a layout it refuses, a file of no format it reads: NOT_A_PHOTO_READ) is a lasting failure:
        recorded holding nothing, with `read_error`, stamped, so a file that cannot be read is not read again every run,
        and its row keeps the fields it held (store.photos.record_indexed). `people` is what the library's tag tree says about people, read
        once for the batch; without it, only the usual face roots name anybody.

        `bakes` (the indexer's read) asks BAKE_FIELDS as well, in the same command, and puts what the file answers of them
        in the record's "baked" ({} for a file holding none), never in its raw_metadata.

        `kinds`, {path: 'photo' or 'video'}: the kind of a file of `photo_paths` whose name says none, as its own record
        keeps it (a held file of a gathering's holding area, named by its hash: its candidate's kind); every other file's
        is its name's (images.kind_of)."""
        photo_paths = list(photo_paths)
        if not photo_paths:
            return []
        # Each file's stamp before the read.
        stamps = [metadata.stamp_before_read(path) for path in photo_paths]
        records = {}
        found = self._unless_away(photo_paths, lambda: _read(
            photo_paths, [], list(fields.METADATA_FIELDS) + list(BAKE_FIELDS if bakes else ()), records, kinds=kinds))
        results = []
        for path, stamp in zip(photo_paths, stamps):
            held = found[paths.key(path)]
            if isinstance(held, NotAnswered):
                results.append(dict(metadata.empty(path, held, (None, None)), unread=metadata.NOT_ANSWERED))
            elif stamp == (None, None):
                results.append(dict(metadata.empty(path, held if isinstance(held, Exception) else "its stat failed",
                                                    stamp), unread=metadata.NO_STAT))
            elif isinstance(held, Exception):
                results.append(metadata.empty(path, held, stamp))
            else:
                # A bake is not the photo's metadata.
                record = records[paths.key(path)]
                baked = {key: record[key] for key in BAKE_FIELDS if key in record} if bakes else {}
                record = {key: value for key, value in record.items() if not (bakes and key in BAKE_FIELDS)}
                results.append(metadata.structure(path, record, people, stamp))
                if bakes:
                    results[-1]["baked"] = baked
            if "read_error" in results[-1] and "unread" not in results[-1]:
                why = _why_unread(path, stamp)
                if why:
                    results[-1] = dict(metadata.empty(path, results[-1]["read_error"], (None, None)), unread=why)
                else:
                    logger.error("Unreadable metadata, an existing row is kept as it was: %s (%s)", path, results[-1]["read_error"])
        return results


def _why_unread(path, stamp):
    """Why the file at `path`, stamped `stamp`, whose read failed is left unread, from one open of it now
    (shares.read_span: bounded on a share): metadata.HELD when another program holds it (lock_owners.looks_held),
    NOT_ANSWERED when its share does not answer; None when it opens, or fails otherwise: a lasting failure."""
    try:
        shares.read_span(path, 0, 1, stamp)
    except shares.Unavailable:
        return metadata.NOT_ANSWERED
    except OSError as error:
        return metadata.HELD if lock_owners.looks_held(error) else None
    return None


#: Why a file whose name says a clip (images.is_clip) but whose first bytes are no MOV's, MP4's or M4V's is not read: an
#: older format (.wmv, .mpg, .mpeg, .avi, .mod; 0 rows and 0 files under any root, counted 2026-12-07), whose metadata
#: TagPup does not read (owner, 2026-12-07; DECISIONS): Convert makes it an MP4, carrying none of it. It names no path.
NOT_READ_OLD_FORMAT = "TagPup reads no metadata from this format; convert it to an MP4 first."


class OldFormat(Unreadable):
    """A clip of an older format (NOT_READ_OLD_FORMAT): nothing of it read, never sent to ExifTool. Convert takes it
    so and carries no field into its copy (tagpup.services.convert._ready)."""


#: What the own reader refuses a file with that its first bytes tell a clip (an ftyp box first: a HEIC, an AVIF, a CR3 too)
#: and its name tells no clip (images.is_clip): a photo's name over a file that is none of the formats it reads.
NOT_A_CLIP_NAMED = "TagPup reads no metadata from this file; it is not a clip or a photo format it reads."


#: What the own reader refuses a file with that starts as no photo or clip it reads (_own_row): a WebP, a BigTIFF, a
#: file of no format (owner, 2026-12-07). It names no path.
NOT_A_PHOTO_READ = "It is no JPEG, PNG, TIFF or clip: it starts with none of their marks; nothing was read from it."


def _own_row(photo_path, wanted, kind=None):
    """The row of the JPEG, PNG, TIFF or clip at `photo_path` for the fields of `wanted`, in the shape ExifTool's read
    answers ({"SourceFile": its spelling, fields.read_key(field): value}; _read keeps it in `records`), read by the
    library's own reader in one open (in_place.header_held): a JPEG's header by segment_edits.held, a PNG's or a TIFF's
    blocks (containers.Png.blocks, TiffFile.blocks) by segment_edits.held_in, a clip's boxes by clip_fields.row, every
    box of each kind (its QuickTime header dates: #3004), asked none of the copies a clip does not hold
    (fields.asked_of_a_clip; any other field it does not read raises ValueError). Unreadable with NOT_A_PHOTO_READ
    for a file of another format by its first bytes, whatever its name says (containers.format_of); with NOT_A_CLIP_NAMED for a file told a clip whose name says none; raises OldFormat for a file whose
    name says a clip and whose first bytes are none (NOT_READ_OLD_FORMAT); Unreadable with the sentence of a layout it
    refuses, with the clip reader's sentences for boxes it did not read (clip_fields.Held.unread: a header whose time it
    does not read, boxes cut short or not fitting their parent, two XMP boxes, an Xtra it does not read), or NOT_OPENED
    and the OS's words for a file it could not open or read (gone, held open by another program); NotAnswered for one
    whose share does not answer: never fields that hold less than the file. `kind`: the file's ('photo' or 'video') when
    its name says none (Fields.whole's `kinds`), else asked of its name (images.is_clip)."""
    try:
        found, layout, header = in_place.header_held(photo_path)
    except in_place.Away:
        raise NotAnswered("its folder did not answer the read of its fields in %d s" % in_place.SECONDS) from None
    except OSError as error:
        raise Unreadable(NOT_OPENED % (error.strerror or error)) from error
    clip = images.is_clip(photo_path) if kind is None else kind == "video"
    if layout is None:
        if clip:
            raise OldFormat(NOT_READ_OLD_FORMAT)
        raise Unreadable(NOT_A_PHOTO_READ)
    if isinstance(layout, containers.Unreadable):
        raise Unreadable(layout.reason)
    if found == "clip":
        if not clip:
            raise Unreadable(NOT_A_CLIP_NAMED)
        if header.unread:
            raise Unreadable(" ".join(header.unread))
        try:
            row = clip_fields.row(header, fields.asked_of_a_clip(wanted))
        except ValueError as error:
            raise Unreadable(str(error)) from error
    elif found == "jpeg":
        row = segment_edits.held(layout, header, wanted)
    else:
        row = segment_edits.held_in(layout.blocks(), wanted)
    if isinstance(row, containers.Refusal):
        raise Unreadable(row.reason)
    return {"SourceFile": paths.exiftool_spelling(photo_path), **row}


def _read_one(photo_path, wanted):
    """The fields of one photo, as _read gives them; raises Unreadable."""
    held = _read([photo_path], wanted)[paths.key(photo_path)]
    if isinstance(held, Exception):
        raise held
    return held


def _write(photo_path, values, saving=None, scratch_written=None, minting=False, seen=None):
    """Write `values` ({field: value}) into a photo: a clip's by _clip_written; a JPEG's by the library alone --
    patched in place where it fits, given `saving`, else its rewrite (_rewritten) --, a PNG's and a TIFF's by that
    rewrite alone. A write the library refuses (a field no editor writes, a layout or a block it does not take: a WebP's,
    a BigTIFF's) raises Refused(WRITE_REFUSED), its sentence inside, nothing written (docs/plans/own-metadata-library.md,
    J3c, P1). The rewrite writes the new file beside the photo, which the picture
    check moves over it or removes (_landed; the module's docstring): PictureChanged, the photo untouched. `scratch_written()`, the journal's, is called once the new file is
    written and before it is checked (file_changes.STEPS). Nothing else beside the photo is deleted here (its own new
    file, when the picture differs or the move fails, is the write's): the scratch file an interrupted write left is
    removed only by file_changes, by the owner's rules (#2180); an old one, of a write before the picture check that
    failed after deleting the original, is the photo's only copy (#1410).

    `saving(record, before)` is the journal's (tagpup.services.file_changes): given, a JPEG whose fields fit is patched
    in place by the own writer (the module; not while a new file is beside the photo), which calls it
    with its record (tagpup.files.in_place.record) and writes no byte until it returns, nor at all when it raises. A
    rewrite never calls it: it leaves the file it held or the one it was to hold, whole. A JPEG patch is at most three
    segments of 64 KB, with its record under file_journal.PATCH_CAP, so the journal's PatchTooLarge (a Refused) is not
    met here; a clip's may be (_clip_written). A patch whose photo's share does not answer raises NotAnswered, the file
    settled by its bytes (file_changes._by_bytes).

    Returns the fields of `values` the write left holding what they held before (fields.XMP_ONLY: a keyword or caption
    save the own writer patches into the XMP alone), even when the patch had no byte to write; file_changes records the
    file as fields.as_patched says. () for every other write, which writes them all, and for no values.

    A clip (images.is_clip) is written by _clip_written, which patches its XMP or refuses it (`minting`: the index's
    bake's write, which may name its identity, clip_refused)."""
    if images.is_clip(photo_path):
        return _clip_written(photo_path, values, saving, minting, seen)
    if not values:
        return ()
    scratch = in_place.scratch_of(photo_path)
    # A new file beside the photo is the one sign another process's rewrite is under way: its os.replace would land over
    # a patched file (the tag lost), so a patch is made only when none is there, and the rewrite settles that one. A
    # patch is a JPEG's alone, by its name (_patched): a PNG's write is always the rewrite.
    if saving is not None and _patched(photo_path) and shares.stamp_of(scratch) is None:
        # The journal's values, by field (fields.EDITED_AS), never ExifTool's params by the name it is written as.
        def new_header(layout, header):
            made = segment_edits.new_header(layout, header, values)
            if made is not None and seen is not None:
                # The header the patch read, and the one it writes, the same length (in_place.patch_jpeg).
                seen.method, seen.spans, seen.picture_crc = PATCH, ((0, header, made[0]),), None
            return made
        try:
            stale = in_place.patch_jpeg(photo_path, new_header, saving)
        except in_place.Away:
            raise NotAnswered(PATCH_NOT_ANSWERED % in_place.SECONDS) from None
        if stale is not None:
            return stale
    stale = _rewritten(photo_path, values, scratch, scratch_written, seen)
    if isinstance(stale, containers.Refusal):
        logger.info("A write the library refuses is not made: %s", stale.reason)
        raise Refused(WRITE_REFUSED % stale.reason)
    return stale


def _splices(layout, header, values):
    """in_place.rewrite's splices of a write of `values`, and the fields left stale, or a containers.Refusal: a PNG's
    segment_edits.new_png, a TIFF's new_tiff, a JPEG's new header (segment_edits.new_file) in place of its old one."""
    if isinstance(layout, containers.Png):
        return segment_edits.new_png(layout, values)
    if isinstance(layout, containers.TiffFile):
        return segment_edits.new_tiff(layout, values)
    made = segment_edits.new_file(layout, header, values)
    if isinstance(made, containers.Refusal):
        return made
    return ([(0, len(header), made[0])] if made[0] != header else []), made[1]


def _rewritten(photo_path, values, scratch, scratch_written, seen):
    """The library's rewrite of the JPEG, PNG or TIFF at `photo_path` (in_place.rewrite of _splices): the fields
    it left as they were once its new file, beside the photo at `scratch`, is checked and moved over the photo (_landed,
    which also finds the photo's bytes outside its picture as the rewrite read them); a containers.Refusal, its sentence,
    when the library refuses the rewrite (a layout in_place._head_of refuses, the writer's), nothing written. Raises
    NotAnswered (REWRITE_NOT_ANSWERED) for a share that did not answer, the new file left as far as it was written;
    ScratchInTheWay for a scratch file there already; Refused(OPEN_ELSEWHERE) for a photo another program holds open;
    what _landed raises."""
    try:
        made = in_place.rewrite(photo_path, scratch, lambda layout, header: _splices(layout, header, values))
    except in_place.Away:
        raise NotAnswered(REWRITE_NOT_ANSWERED % in_place.SECONDS) from None
    except FileExistsError:
        raise in_place.ScratchInTheWay() from None
    if isinstance(made, containers.Refusal):
        return made
    held, stale, written = made
    if written:
        if scratch_written is not None:
            scratch_written()
        _landed(photo_path, scratch, seen, held)
    return stale


def writes(path):
    """What a journaled write may change of the file at `path`, by name: a photo's tags, title, Date Taken, turn, name
    and caption (fields.PHOTO_WRITES); a clip's tags, title, name and Date Taken (fields.CLIP_WRITES). The one
    statement of it: a page's record carries it (tagpup.services.photos.page_record), and the writer (clip_refused) and
    the journal (tagpup.services.file_changes.leave_out_clips) refuse what it leaves out. Whether a clip's folder is held
    is not said here: a clip of a folder the library does not hold is refused at its write (file_only), never in a record
    the folder cache keeps across an Add to the library. Nothing is read of the file."""
    if not images.is_clip(path):
        return fields.PHOTO_WRITES
    return fields.CLIP_WRITES


def clip_names(path, minting=False):
    """The fields a write of the clip at `path` may name: those writes(path) names (fields.fields_of), and its identity
    (fields.CLIP_IDENTITY) only when `minting`, the index's bake's write (DECISIONS 2026-11-28). The one statement of it,
    asked by clip_refused and by file_changes' admission of a clip (_clip_admitted)."""
    return fields.fields_of(writes(path)) | (frozenset(fields.CLIP_IDENTITY) if minting else frozenset())


def clip_refused(path, values, minting=False):
    """images.CLIP_NOT_EDITED when a write of `values` to the clip at `path` is refused before the clip is looked at --
    a field outside those clip_names(path, minting) names -- else None: the
    one rule, asked by _clip_written and, before anything is written, by an undo's rehearsal
    (tagpup.services.file_changes._undoable), so the change it refuses stays applied -- or one naming a QuickTime header
    date (fields.CLIP_HEADER_DATES) without the XMP date the library reads first (DECISIONS 2026-11-13): a header TagPup
    writes always has it beside it; an undo giving back a clip with no XMP date names it, cleared."""
    if not set(values) <= clip_names(path, minting):
        return images.CLIP_NOT_EDITED
    if any(field in values for field in fields.CLIP_HEADER_DATES) and dates.CLIP_XMP_DATE_FIELDS[0] not in values:
        return images.CLIP_NOT_EDITED
    return None


#: Why a clip's Date Taken is refused, nothing written: its QuickTime headers hold no such date (clip_date_refused).
CLIP_DATE_OUTSIDE = ("A video's Date Taken is written into its QuickTime header as well, which holds a date from 1904 to "
                     "early 2040 only; %s is outside that, and nothing was written")
CLIP_DATE_UNSPELLED = ("A video's Date Taken is written to the second (YYYY-MM-DD HH:MM:SS) into its QuickTime header as "
                       "well; %s is not spelled so, and nothing was written")


def clip_date_refused(date):
    """The sentence refusing a clip's Date Taken `date` (fields.date_taken_value's spelling) before anything is read or
    written, else None: its QuickTime headers are written with it (DECISIONS 2026-11-13), and a version 0 box holds no
    date before 1904 or after early 2040 (clip_patch.holds_date). The one check of it: no page or route checks a Date
    Taken; tagpup.services.tagging.save_photo asks it."""
    try:
        held = clip_patch.holds_date(date)
    except ValueError:
        return CLIP_DATE_UNSPELLED % date
    return None if held else CLIP_DATE_OUTSIDE % date


def _clip_written(photo_path, values, saving, minting=False, seen=None):
    """write() of a clip: the fields it left as they were (segment_edits.clip_stale_of) once its XMP holds `values`, by a
    patch of its XMP in place (in_place.patch_clip), saved by `saving` before a byte is written. Raises Refused, nothing
    written, for a write that is not the journal's (no `saving`: nothing could settle a
    patch a crash cut short), or one naming a field outside fields.CLIP_FIELDS (images.CLIP_NOT_EDITED); for a clip the
    patch cannot place (NotPatched, images.CLIP_NOT_PATCHED); a clip open in another program
    (in_place.OpenElsewhere); a patch more
    than the journal keeps (`saving` raises file_journal.PatchTooLarge, its own sentence). Raises Unreadable
    when it could not be read before a byte was written (NotAnswered: its share did not answer); a write that failed
    after its record was saved raises as it failed, the file settled by its bytes. ExifTool is not asked."""
    if saving is None or clip_refused(photo_path, values, minting):
        raise Refused(images.CLIP_NOT_EDITED)
    saved = []

    def saved_first(record, before):
        saving(record, before)
        saved.append(record)
        if seen is not None:
            seen.method, seen.spans, seen.picture_crc = CLIP_PATCH, tuple(in_place.ranges(record, before)), None

    # A clip's QuickTime title, freed by a clear or given back by its undo (clip_patch; DECISIONS 2026-11-08).
    title = None
    if fields.CLIP_TITLE in values:
        title = (fields.as_written(fields.CLIP_TITLE, values[fields.CLIP_TITLE]) or [""])[0]
    # A clip's Windows Tags, its Xtra freed by their move into its XMP or given back by its undo (clip_patch;
    # DECISIONS 2026-11-09).
    category = None
    if fields.CLIP_CATEGORY in values:
        category = tuple(fields.as_written(fields.CLIP_CATEGORY, values[fields.CLIP_CATEGORY]))
    # A clip's QuickTime header dates, set beside its XMP date or given back box by box by its undo (clip_patch;
    # DECISIONS 2026-11-13).
    headers = {field: fields.as_written(field, values[field]) for field in fields.CLIP_HEADER_DATES if field in values}
    try:
        stale = in_place.patch_clip(photo_path, lambda old: segment_edits.new_packet(old, values), saved_first,
                                    title=title, category=category, dates=headers)
    except in_place.Away:
        raise NotAnswered(PATCH_NOT_ANSWERED % in_place.SECONDS) from None
    except OSError as error:
        if saved:
            raise
        raise Unreadable("it could not be read or opened for its write (%s); nothing was written"
                         % (error.strerror or error)) from None
    if stale is None:
        raise NotPatched(images.CLIP_NOT_PATCHED)
    return stale


def packet_held(path):
    """What the clip at `path` holds that a conversion carries into its copy (tagpup.services.convert), from one read of
    its boxes (in_place.packet_held): (its XMP packet, put whole into the copy by packet_given, its pair: its bytes, None
    when it holds none; its boxes, (its layout, containers.Video, and its moov's bytes), whose camera, lens and location
    boxes the copy carries (clip_convert.convert's `carry`, tagpup.files.clip_carry), None when it holds no moov). An old
    format the box walk does not read is (None, None). Nothing written. Raises Unreadable(clip_fields.NO_PACKET) for XMP
    no patch reads (two XMP boxes), as the clip's read does; NotAnswered when its share does not answer, the OSError of
    the open or a read (a moov read short)."""
    try:
        packet, boxes = in_place.packet_held(path)
    except in_place.Away:
        raise NotAnswered("its folder did not answer the read of its boxes in %d s" % in_place.SECONDS) from None
    if packet is clip_fields.UNREAD:
        raise Unreadable(clip_fields.NO_PACKET)
    return packet, boxes


def clip_whole(path):
    """Is the clip at `path` laid out as a patch understands it (clip_patch.understood, its boxes read as a patch reads
    them: in_place.layout_held): the guard of its identity (identity.to_give). False for a file the walk reads as no
    MOV/MP4/M4V. Nothing written. Raises NotAnswered when its share does not answer, the OSError of the open or a read."""
    try:
        layout = in_place.layout_held(path)
    except in_place.Away:
        raise NotAnswered("its folder did not answer the read of its boxes in %d s" % in_place.SECONDS) from None
    return layout is not None and clip_patch.understood(layout)


def camera_held(held):
    """The camera record of a clip from a read of its fields asked clip_fields.CAMERA_READ (Fields.read_one's answer):
    {field: its texts} of each field, [] for one it does not hold. Read of the original with Convert's read
    (tagpup.services.convert), never planned or written by a journal: a field the original holds and no reader reads is
    carried with its box, unchecked. Its pair, camera_given, is the copy's."""
    return {field: fields.field_values(held.get(field)) for field in clip_fields.CAMERA_READ}


def camera_given(reader, scratch):
    """The camera record (camera_held's) of `scratch`, a conversion's copy not yet recorded, read by `reader`, the
    operation's Fields, as the index will read it (Fields.whole, told a clip: its temp's name is no clip's). Raises
    Unreadable with why it was not read; NotAnswered, its subclass, when its share did not answer."""
    record, = reader.whole([scratch], kinds={scratch: "video"})
    if record.get("unread"):
        raise NotAnswered(record.get("read_error") or record["unread"])
    if record.get("read_error"):
        raise Unreadable(record["read_error"])
    raw = record["raw_metadata"]
    return {field: fields.field_values(raw.get(fields.read_key(field))) for field in clip_fields.CAMERA_READ}


def packet_given(scratch, packet):
    """Put `packet`, the XMP packet a clip held (packet_held, its pair), whole into `scratch`, the copy of it a conversion
    made and has not recorded (tagpup.services.convert), by a patch of its XMP in place (in_place.patch_clip), appended
    in a uuid box at its end: ffmpeg makes it with one moov, at the front, and one sized mdat (clip_convert), which a
    patch always places. Its `saving` is nothing, the one patch saved by no journal: sound only because a scratch
    nothing records yet is settled by its removal (tagpup.services.file_changes.removed_scratch, the scratch rule),
    never by its bytes, so a patch of it cut short needs no record to be put back. Raises NotAnswered when its share
    does not answer, Refused when another program holds it open or, as any clip's write, when the patch cannot place it
    (images.CLIP_NOT_PATCHED, nothing written), the OSError of the open or a write."""
    try:
        stale = in_place.patch_clip(scratch, lambda _old: (packet, ()), lambda _record, _before: None)
    except in_place.Away:
        raise NotAnswered("its folder did not answer the patch of its XMP in %d s" % in_place.SECONDS) from None
    if stale is None:
        raise NotPatched(images.CLIP_NOT_PATCHED)


def _written_once_more(photo_path, values, again, **options):
    """write(photo_path, values, **options), made once more when its new file's picture differed (PictureChanged:
    discarded, the photo as it was), for a held photo's write (tagpup.services.file_changes._carry) and a Just-look
    photo's (tagpup.services.file_only) alike (DECISIONS 2026-11-05, #2476). `again()`, the caller's, is called before
    the second write, to log it and count it (the result's `pictures_refused`). A second PictureChanged raises
    PictureChanged(CHANGED_TWICE); any other failure of either write is raised as it is, for the caller to settle.
    Returns what write returns. The photo is not looked at between the two: the picture check compares the second new
    file with the photo as it is then."""
    try:
        return _write(photo_path, values, **options)
    except PictureChanged:
        again()
    try:
        return _write(photo_path, values, **options)
    except PictureChanged:
        raise PictureChanged(CHANGED_TWICE) from None


def left_as_they_were(values, photo_path):
    """The fields of `values` a journaled write (one given `saving`) of `photo_path` leaves holding what they held: a
    JPEG's (by its name) keyword or caption group's copies outside XMP, while its XMP value is not empty, which the own
    writer's patch leaves (segment_edits.stale_of, fields.XMP_ONLY; _patched), and a clip's every copy outside XMP
    (segment_edits.clip_stale_of: a clip is written only by _clip_written, which patches its XMP alone); () for any
    other, whose rewrite (the library's of a PNG or a TIFF) writes every field. What the file holds after the write is fields.as_patched of these: file_changes asks it of a plan
    before writing anything, so a file holding that already is not written, journaled or counted (a Save repeated, a tag
    the photo has added again)."""
    if images.is_clip(photo_path):
        return segment_edits.clip_stale_of(values)
    if _patched(photo_path):
        return segment_edits.stale_of(values)
    return ()


def left_without_place(values, before):
    """The field a JPEG's rewrite of `values` leaves as it was where the photo's IFD0 has no place for it
    (segment_edits.LEFT_WITHOUT_PLACE: an XPKeywords), when `before`, what the file held, holds none of it and `values`
    gives it one; () else. Which it is the file's layout says, unread here: what a file a crash left unrecorded after
    such a rewrite is also read against (file_changes._leaves), the write's own answer lost with its process."""
    field = segment_edits.LEFT_WITHOUT_PLACE
    if fields.field_values(values.get(field)) and not fields.field_values(before.get(field)):
        return (field,)
    return ()


def _same_picture(photo_path, scratch, seen=None, held=None):
    """Do the photo and the new file beside it hold the same picture bytes (containers.picture_of: a JPEG's from its
    first scan to its end, a PNG's from its first IDAT to its end, a TIFF's strips or tiles), span for span of the same
    lengths, wherever each lies (a TIFF's write leaves its strips where they are, ExifTool's lays them anew)? NO_PICTURE
    for one whose picture is not found or not located (picture_of's None: the oracle's write of a BigTIFF or a WebP,
    which the library refuses), UNREAD for one whose read failed (an Unreadable holding its error); CHANGED_MEANWHILE for one whose bytes outside its picture are not
    `held` (given: the library's rewrite read them so). The same, `seen` (a Seen) is given the bytes outside the two
    pictures (containers.outside, paired in order) and the picture's CRC32 over its spans in order, made as it is
    compared: the picture is read once, a block at a time."""
    with open(photo_path, "rb") as photo, open(scratch, "rb") as written:
        layout = containers.read(photo)
        found = layout.picture
        if not found:
            return UNREAD if isinstance(layout, containers.Unreadable) and layout.error is not None else NO_PICTURE
        new_found = containers.picture_of(written)
        if not new_found or [end - start for start, end in found] != [end - start for start, end in new_found]:
            return False
        gaps = containers.outside(found, photo.seek(0, 2))
        if held is not None and _bytes_at(photo, gaps) != held:
            return CHANGED_MEANWHILE
        crc = 0
        for (start, end), (new_start, _new_end) in zip(found, new_found):
            photo.seek(start)
            written.seek(new_start)
            left = end - start
            while True:
                block = photo.read(min(BLOCK, left))
                if block != written.read(min(BLOCK, left)):
                    return False
                if not block:
                    break
                crc, left = zlib.crc32(block, crc), left - len(block)
        if seen is not None:
            new_gaps = containers.outside(new_found, written.seek(0, 2))
            seen.method, seen.picture_crc = REWRITE, crc
            seen.spans = tuple((new[0], _bytes_at(photo, [old]), _bytes_at(written, [new]))
                               for old, new in zip(gaps, new_gaps) if old[1] > old[0] or new[1] > new[0])
        return True


def _bytes_at(handle, spans):
    """The bytes of the file open in `handle` at `spans` ([(start, end)]), joined."""
    found = []
    for start, end in spans:
        handle.seek(start)
        found.append(handle.read(end - start))
    return b"".join(found)


def _given_the_photos_mode(photo_path, scratch):
    """Off Windows: the new file at `scratch` takes the photo's group and mode, its setuid and setgid left out, before it
    is moved over the photo, so the owner's file-share user, of the photo's group, reads and writes it as before. Its
    owner is TagPup's user, which only root could change (no CAP_CHOWN). Raises the OSError of the photo's look or of
    the change, which refuses the write, its `sentence` saying which (NOT_GROUPED: a group TagPup's user is not in;
    NOT_GIVEN: any other)."""
    grouping = False
    try:
        was = os.stat(photo_path)  # unbounded: its picture check read it just now, bounded; the move that follows is one rename
        handle = os.open(scratch, os.O_RDONLY)
        try:
            grouping = True
            os.fchown(handle, -1, was.st_gid)
            grouping = False
            os.fchmod(handle, stat.S_IMODE(was.st_mode) & ~(stat.S_ISUID | stat.S_ISGID))
        finally:
            os.close(handle)
    except OSError as e:
        e.sentence = NOT_GROUPED if grouping and e.errno == errno.EPERM else NOT_GIVEN
        raise


def _landed(photo_path, scratch, seen=None, held=None):
    """Move the new file the library's rewrite wrote at `scratch` over the photo, once its picture is
    the photo's (_same_picture),
    with os.replace: a move of a file beside it on its volume, never a copy. A picture that differs: the new file is
    removed and PictureChanged raised. The look is bounded (CHECK_SECONDS): a share that does not answer raises
    NotAnswered, the photo as it was and the new file left beside it for the scratch rules (file_changes.removed_scratch).
    `seen`, a Seen, is given what the check read once the photo is the new file (_same_picture). `held`, the library's
    rewrite's: the photo's bytes before its picture as it read them; a photo another process wrote since is not written
    over (CHANGED_MEANWHILE), the new file removed.
    Off Windows the new file first takes the photo's group and mode (_given_the_photos_mode).
    A move that fails (a photo marked read-only, one open in another program; off Windows, a photo whose look or mode
    fails) leaves the photo untouched -- os.replace is one rename -- so the write removes its own new file, which would
    otherwise make the next write of the photo wait out the scratch rules and fail the same way, and raises an OSError
    of the same winerror (lock_owners.explain still names a holder) saying NOT_MOVED, or the mode step's own sentence,
    no path in it. A kill between the new file and the move still leaves it to the rules."""
    # The check's own Seen: one a check that did not answer in time fills later is no write's.
    checked = Seen()
    answer, same = shares.bounded(photo_path, lambda: _same_picture(photo_path, scratch, checked, held), CHECK_SECONDS)
    if answer == "away":
        raise NotAnswered("its folder did not answer the picture check in %d s; the photo is as it was" % CHECK_SECONDS)
    if answer == "error":
        raise same
    if same in (NO_PICTURE, UNREAD, CHANGED_MEANWHILE):
        os.remove(scratch)
        raise RuntimeError(same)
    if same is False:
        try:
            os.remove(scratch)
        except OSError as e:
            logger.warning("The new file of a write whose picture changed could not be removed; it is left: %s", e)
        raise PictureChanged("its write changed the picture's bytes; the new file was discarded and the photo is as it was")
    try:
        if os.name != "nt":
            _given_the_photos_mode(photo_path, scratch)
        os.replace(scratch, photo_path)
    except OSError as e:
        try:
            os.remove(scratch)
        except OSError as left:
            logger.warning("The new file of a write that could not be moved over its photo could not be removed; it is "
                           "left: %s", left)
        # A refused rename on Windows always carries its winerror (5, access denied; 32, a sharing violation); a POSIX
        # OSError has none.
        said = getattr(e, "sentence", NOT_MOVED)
        raise OSError(e.errno, said % e.strerror, None, getattr(e, "winerror", None)) from None
    if seen is not None:
        seen.method, seen.spans, seen.picture_crc = checked.method, checked.spans, checked.picture_crc
