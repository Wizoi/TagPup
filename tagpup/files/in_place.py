"""The bytes of an in-place patch of a file's metadata: the record the journal saves before the first byte is written,
and what a file holds against it (DECISIONS 2026-11-02, "VIDEO: THE JPEG PATCH IS BUILT WITH THE VIDEOS'").

ExifTool rewrites a whole file beside it and renames it over the original, so the file holds what it held or what it
was to hold, never half of each. A patch overwrites a few ranges of the file where they are, and a crash part-way leaves
some ranges written and some not, or one cut in the middle. So the patcher (field_values.write's in-place path) builds
its record here first (`record`), gives it to the journal (`saving`, tagpup.store.file_journal.save_patch), and only
when that returns writes a byte; whoever meets the file next settles it by its bytes (`held`), putting back what this
process tore (`put_back`), never what another program wrote.

A record is JSON, as `change_files.patch` holds it: {"v": 2, "size": the file's size before, "size_after": its size
once written, "ranges": [{"at", "len", "after": the new bytes, base64}], "stale": [the fields the patch leaves holding
what they held]}; the bytes the ranges held before, those inside the old size, concatenated in the ranges' order, are
kept beside it (`change_files.patch_before`). A patch grows the file only by its last range (a clip's XMP box appended
at its end, or grown where it ends; DECISIONS 2026-11-05), so every byte past the old size is one the patch writes. `stale` (a keyword or
caption save that writes the XMP copy alone, fields.XMP_ONLY) is what a file holding every range as written holds of
the write: fields.as_patched, read back by `left_stale` when a crash leaves the file to be settled by its bytes. The new bytes are kept too, so a range this process tore is told from one another program
wrote. A patch checks only the bytes it changed, against those two (DECISIONS 2026-11-03, "AN IN-PLACE PATCH CHECKS ONLY
THE BYTES IT CHANGED"): no other byte of the file is read, nor any hash taken of it, for a photo or a clip. Reads are of
the open file, not looks at its path: the caller has the file's state already (tagpup.services.file_changes reads it
from the journal).

**A JPEG's patch** (`patch_jpeg`). A photo's EXIF, IPTC (Photoshop APP13) and XMP segments are rewritten at their old
length, and only the bytes of them that differ are written. The new header -- the photo's segments up to and including
the first scan's header, its EXIF, IPTC and XMP bodies changed and every other byte its own -- is the caller's
(`new_header`, field_values.write): TagPup's own writer (tagpup.files.segment_edits.new_header), which keeps each
segment at its old length (XMP by the whitespace before its packet's end, EXIF by zero bytes after its last data, IPTC
by a dummy 8BIM resource, containers.PAD_RESOURCE). It is not a patch's, and the caller rewrites the whole file, when
the file is no JPEG or holds two XMP segments, or two APP13 it does not tell apart (`_header_of`), or
the writer answers no header (segment_edits' rules: a change that does not fit, a segment it would have to make, a field
it does not write, a property its extended XMP holds at another value, which the rewrite joins into the packet). An
extended XMP's segments are never written by a patch: the main packet is patched and they keep their bytes (J3b). The photo is opened once, with no sharing on Windows, from the
read of its header to the last byte written, so no other program writes it, nor reads it half written, meanwhile; one
that holds it open already makes it the rewrite's. Every read and write of it is bounded (shares.bounded, SECONDS).

**A JPEG's or a PNG's rewrite** (`rewrite`; docs/plans/own-metadata-library.md, J3a, J3c, P1). A JPEG write the patch
does not fit, or given no `saving`, and every PNG write, is the library's rewrite where the writer makes its splices
(segment_edits.new_file's header, segment_edits.new_png's chunks), else a containers.Refusal saying why (NOT_REWRITTEN
for a layout _head_of refuses; the writer's sentence), nothing written, for the caller to refuse the write with: the
photo opened alone to read (no other program writes it meanwhile; one holding it open refuses the write at once,
OPEN_ELSEWHERE), and in ONE bounded call (shares.bounded, SECONDS) its bytes before its picture read, the splices made,
and the new file written beside it at the scratch name (`<photo>_exiftool_tmp`, scratch_of; made only
when none is there, so a second write of the photo, another process's included, never writes into this one's) -- each
splice's new bytes in place of the old, every other byte copied, flushed to the disk. Nothing is written over the photo here: field_values' picture check compares the new file
with it and moves it over it (os.replace). A share that does not answer leaves the photo as it was and the scratch
file as far as it was written, which the scratch rules settle (tagpup.services.file_changes.removed_scratch, #2180).

**The scratch file** (`scratch_of`, SCRATCH_SUFFIX): the new file of a photo's rewrite is written at the photo's path
with `_exiftool_tmp` after it, the name ExifTool gave its own temporary file (exiftool.pl: `"${file}_exiftool_tmp"`,
13.59), so one an older TagPup's ExifTool write left is the same file. One there already refuses the rewrite
(ScratchInTheWay, its words TEMPORARY_SENTENCE); file_changes.removed_scratch alone removes one, by the owner's four
rules (#2180, DECISIONS 2026-10-29), and tells the owner to wait when it may be another write's under way
(written_lately). An older ExifTool's left after a failure that deleted the original is the photo's only copy (#1410,
#1411): hence the second half of TEMPORARY_SENTENCE.

**A clip's patch** (`patch_clip`). A MOV/MP4/M4V's keyword and caption save is its XMP alone (fields.CLIP_FIELDS; every
copy outside XMP is left stale, segment_edits.clip_stale_of). The clip's boxes are walked (containers.read: their
headers only) and its one XMP box's packet read whole, of any size (owner, 2026-11-12: the one bound is the journal's,
file_journal.PATCH_CAP, its record and the old bytes, whose `saving` refuses a larger patch before a byte is written;
a box over it is read before it is refused, none live, the largest 206,986 bytes); the new packet is the caller's
(`new_packet`, segment_edits.new_packet, a blank one for a clip with none), placed by clip_patch: over the old box and
the free boxes after it, grown where it ends the file, or appended in a new box at the end (the file grows by its last
range, the record saying its size after). A cleared title also frees the clip's QuickTime title item, four bytes, and
an undo gives it back the same way (clip_patch, DECISIONS 2026-11-08): the free boxes of its item list are read for
that, at most clip_patch.FREED_MOST each. The move of a clip's Windows Tags into its XMP frees its Xtra box the same way,
and an undo gives it back (DECISIONS 2026-11-09): the Xtra, or the free boxes of udta, are read whole for that, at most
clip_patch.FREED_MOST each. No other byte is read, nor any hash taken, of a clip of any size (DECISIONS
2026-11-03). It is not a patch's, nothing written, for no MOV/MP4/M4V, two XMP boxes, a packet the
writer cannot make, or a clip clip_patch will not place (a tail, no moov, fragments): such a clip is not written until
the whole-file rewrite (owner, 2026-11-05, Q2). It is opened once, alone, as a photo is; one another program holds open
(a player, an editor) is refused at once with a sentence (tagpup.core.result.Refused, OPEN_ELSEWHERE; owner,
2026-11-05, Q7), never waited for, the sentence naming who holds it when this PC can tell (lock_owners.explain, #2969). A crash after its record is saved, part-way or after the last byte is settled by its bytes like a photo's
(held: OLD, TORN, NEW); a torn grown file is put back to its old bytes and size (put_back).

**A clip's packet read** (`packet_held`): the packet a patch would read and the clip's boxes (layout and moov,
clip_carry.held), from one bounded walk, for a conversion that carries the packet whole into its copy and its camera,
lens and location boxes beside it (field_values.packet_held and packet_given, the pair tagpup.services.convert calls;
owner 2026-11-13, #2938; #5708). Nothing is written.
"""
import base64
import contextlib
import logging
import os
import shutil
import threading

from tagpup.core.result import Refused
from tagpup.files import clip_carry, clip_fields, clip_patch, containers, lock_owners, segment_edits, shares

logger = logging.getLogger(__name__)

VERSION = 2

#: Seconds a read or write of the photo may take (shares.bounded): a share that does not answer in it is away (Away).
SECONDS = 30.0

#: What the new file of a photo's rewrite is named: the photo's path with this after it (scratch_of, the one place
#: that names it). A write that is interrupted (a share that drops, a crash) leaves it beside the photo.
SCRATCH_SUFFIX = "_exiftool_tmp"

#: What the owner is told when the scratch file of a photo is in the way of its write (ScratchInTheWay).
TEMPORARY_SENTENCE = (". A file named as the photo with _exiftool_tmp after it, left beside it by a write that failed, "
                      "is in the way; the server's log names both. If the photo is there and opens, delete that file; "
                      "if the photo is gone, that file is its only copy: rename it back. Then try again.")
#: What the owner is told instead when file_changes leaves the scratch file because it was written within the age it
#: leaves one for (file_changes.SCRATCH_STALE, in minutes here, twice): it may be another write's of the photo, under
#: way, and deleting it could lose that write (#2180).
LATELY_SENTENCE = (". A file named as the photo with _exiftool_tmp after it, written in the last %d minutes, is in the "
                   "way; another write of the photo may be under way. Leave it, and try again after %d minutes.")


def scratch_of(photo_path):
    """The scratch file the rewrite of `photo_path` writes its new file at (SCRATCH_SUFFIX)."""
    return photo_path + SCRATCH_SUFFIX


class ScratchInTheWay(Exception):
    """The rewrite (rewrite) found the photo's scratch file there already: it makes its new file only where none is,
    so a second write of the photo, another process's included, never writes into this one's."""

    def __init__(self):
        super().__init__("Its new file could not be made beside it" + TEMPORARY_SENTENCE)


def scratch_in_the_way(error):
    """Was a write refused because the photo's scratch file is there already (ScratchInTheWay)?"""
    return isinstance(error, ScratchInTheWay)


def written_lately(error, seconds):
    """`error`, a refusal for a scratch file in the way (scratch_in_the_way), telling the owner to leave the file and try
    again after `seconds` (LATELY_SENTENCE; file_changes.SCRATCH_STALE) rather than what to do with a failed write's
    (TEMPORARY_SENTENCE)."""
    lately = LATELY_SENTENCE % (seconds // 60, seconds // 60)
    error.args = (str(error).replace(TEMPORARY_SENTENCE, lately),) + error.args[1:]
    return error


#: The segments a patch may rewrite, by containers.Segment.kind.
PATCHED_KINDS = ("exif", "xmp", "iptc")
#: The patched kind a photo holding two of is no patch's nor the library's rewrite: two EXIF are each written, of two
#: APP13 the one holding the IPTC block (segment_edits._segments).
_ONE_ONLY = ("xmp",)


class Away(OSError):
    """The share of the photo did not answer a read or write of it in SECONDS. What a write left is settled by its bytes
    against the record the journal saved (held), the next time."""


#: Why a clip open in another program when it is saved is refused at once, never waited for (owner, 2026-11-05).
OPEN_ELSEWHERE = ("it is open in another program (a player, an editor): close it there and save again; nothing was "
                  "written")


class OpenElsewhere(Refused):
    """A patch refused at once, nothing written, because another program holds the file open (OPEN_ELSEWHERE, who holds
    it when this PC can tell): its type, not its sentence, is what a caller tells it apart by
    (file_changes.WRITER_REFUSED; services.bake_after_index._give_clips counts the clip held, #3516)."""

#: Why `rewrite` refuses a photo whose layout _head_of answers nothing of (a Refusal's reason, as segment_edits.new_file's
#: sentences are).
NOT_REWRITTEN = ("Its layout is not one TagPup rewrites: no JPEG, PNG or TIFF by its first bytes (a BigTIFF among "
                 "them), no picture data found, two XMP segments, two APP13 segments that are not one Photoshop "
                 "stream, a TIFF holding more than %d MB beside its picture, or a file cut short."
                 % (containers.TIFF_HEAD_MOST >> 20))

#: What a file holds against its record (held).
NEW, OLD, TORN, NEITHER = "new", "old", "torn", "neither"


def _spans(record):
    return [(each["at"], each["len"], base64.b64decode(each["after"])) for each in record["ranges"]]


def _read_at(handle, at, length):
    handle.seek(at)
    return handle.read(length)


def record(handle, changes, stale=(), grow=False):
    """(record, before) of a patch writing `changes`, [(at, new bytes)], into the file open in `handle` (binary, read),
    leaving the fields `stale` as they were: the record as the journal saves it, and the bytes the ranges hold now inside
    the file, the only bytes of it read. Ranges are sorted and may not overlap or be empty; each lies inside the file,
    but the last of a patch that may `grow` the file, which starts inside it or at its end and may run past the end
    (the file is then `size_after` long). Writes nothing."""
    size = handle.seek(0, os.SEEK_END)
    changes = sorted((int(at), bytes(new)) for at, new in changes)
    end = 0
    for index, (at, new) in enumerate(changes):
        past = at + len(new) > size and not (grow and index == len(changes) - 1)
        if not new or at < end or at > size or past:
            raise ValueError("a patch's ranges are each some bytes inside the file, none overlapping another; only the"
                             " last of a patch that grows the file runs past its end")
        end = at + len(new)
    spans = [(at, len(new), new) for at, new in changes]
    before = b"".join(_read_at(handle, at, min(length, size - at)) for at, length, _new in spans)
    ranges = [{"at": at, "len": length, "after": base64.b64encode(new).decode("ascii")} for at, length, new in spans]
    return {"v": VERSION, "size": size, "size_after": max(size, end), "ranges": ranges, "stale": list(stale)}, before


def ranges(record, before):
    """[(at, the bytes it held, the bytes the patch writes)] of a patch's `record` and the bytes its ranges held `before`
    (record's answer): what a write saw of the file it patched, for its audit (field_values.Seen)."""
    spans = _spans(record)
    return [(at, old, new) for (at, _length, new), old in zip(spans, _old_parts(spans, record["size"], before))]


def left_stale(record):
    """The fields the patch of `record` leaves holding what they held (record's `stale`). A record saved by the version
    installed before the key (its patches wrote every field) has none: ()."""
    return tuple(record.get("stale", ()))


def _bounded(path, call):
    """What `call()` returned, on a thread bounded by SECONDS (shares.bounded); raises the OSError it raised, or Away. A
    look of a patch: the share's look under way, that the next look waits behind."""
    return _answer(shares.bounded(path, call, SECONDS))


def _read_bounded(path, call):
    """_bounded, for a read of a file's bytes that writes nothing (an index's, a bake's or a save's read of its fields):
    not waited behind (shares.bounded's `waited_behind`, as shares.read_span), so a page's look at the share (stamp_of,
    SHARE_WAIT) never waits behind it, nor takes the share as away for its slowness."""
    return _answer(shares.bounded(path, call, SECONDS, waited_behind=False))


def _answer(answered):
    """What shares.bounded's `answered` (answer, value) holds for _bounded: the value, or its OSError or Away raised."""
    answer, value = answered
    if answer == "away":
        raise Away("the photo's folder did not answer in %d s" % SECONDS)
    if answer == "error":
        raise value
    return value


def held(path, record, before):
    """What the file at `path` holds against its patch's `record` and the bytes its ranges held `before`: NEW, the size
    after and every range as the patch wrote it; OLD, the size before and every range as it was; TORN, a size from the
    one to the other and each byte of a range there one or the other, but not all of one (a write or a put back this
    process cut short); NEITHER, another size or a byte that is neither (another program wrote it, or the disk lost what
    this one wrote). A record of another version (v1, saved by the TagPup installed before record v2, which says no
    size after) is NEITHER without a look at the file: a conflict, never written over. Reads the file's size and its
    ranges, no other byte. Raises OSError when the file cannot be read (Away, when its share does not answer)."""
    return _bounded(path, lambda: _held(path, record, before))


def _held(path, record, before):
    if record.get("v") != VERSION:
        return NEITHER
    spans, size_before, size_after = _spans(record), record["size"], record["size_after"]
    with open(path, "rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        if not size_before <= size <= size_after:
            return NEITHER
        now = [_read_at(handle, at, min(length, size - at)) for at, length, _new in spans]
    if size == size_after and now == [after for _at, _length, after in spans]:
        return NEW
    if size == size_before and b"".join(now) == before:
        return OLD
    olds = _old_parts(spans, size_before, before)
    if all(_old_or_new(found, old, after) for found, old, (_at, _length, after) in zip(now, olds, spans)):
        return TORN
    return NEITHER


def _old_or_new(found, old, new):
    """Whether each byte of `found`, a range as the file holds it, is the byte `old` or `new` held at its place: `old` is
    shorter where the range runs past the file's old size, a place that held no byte before."""
    return all(byte == new[k] or (k < len(old) and byte == old[k]) for k, byte in enumerate(found))


def _old_parts(spans, size_before, before):
    """The bytes each range of `spans` held `before` (its part inside the file's old size, `size_before`)."""
    parts, at_old = [], 0
    for at, length, _new in spans:
        inside = max(0, min(length, size_before - at))
        parts.append(before[at_old:at_old + inside])
        at_old += inside
    return parts


def put_back(path, record, before):
    """Write the bytes the ranges held `before` back into the file at `path`, then cut it to the size it was, flushed to
    the disk, and read them back: raises OSError when the file cannot be written or does not then hold them (Away, when
    its share does not answer). The cut is last, so a put back cut short leaves the file TORN or OLD, never NEITHER:
    settled by its bytes as the patch's own crash is."""
    spans = _spans(record)
    changes = [(at, old) for (at, _length, _new), old in zip(spans, _old_parts(spans, record["size"], before)) if old]

    def put():
        with _alone(path) as handle:
            _write(handle, changes)
            _truncate(handle, record["size"])

    _bounded(path, put)
    if held(path, record, before) != OLD:
        raise OSError("the bytes put back did not read back")


def _alone(path, write=True):
    """The file at `path` open to read and write (binary; to read only, not `write`: a rewrite's), on Windows with no
    sharing: no other program may open it while this is open, and one that has it open already makes this fail (a
    sharing violation, winerror 32), a piece of a video being read (shares.read_span) too."""
    return lock_owners.opened(path, lock_owners.NO_SHARING, write=write)


def _write(handle, changes):
    """Write each (at, bytes) of `changes` into the open file, flushed to the disk."""
    for at, new in changes:
        handle.seek(at)
        handle.write(new)
    handle.flush()
    os.fsync(handle.fileno())


def _truncate(handle, size):
    """Cut the open file to `size` bytes, flushed to the disk."""
    handle.truncate(size)
    handle.flush()
    os.fsync(handle.fileno())


# --- a JPEG's patch -------------------------------------------------------------------------------------------------


def _head_of(handle):
    """(the layout of the JPEG, PNG or TIFF open in `handle`; the first bytes of the file a rewrite's splices edit, as
    read: a JPEG's _header_of, a PNG's bytes to its first IDAT, none of a TIFF's, whose splices lie anywhere outside
    its picture; the bytes outside its picture (containers.outside), as the picture check finds them unchanged) for its
    rewrite; None for no JPEG, PNG or TIFF by its first bytes, or one _header_of refuses, or a PNG or TIFF whose picture
    is not found (0 live), or a TIFF holding more than TIFF_HEAD_MOST beside its picture (0 of the 17: 27 to 138 KB,
    counted 2026-12-06). A TIFF whose read is refused is answered, so the write refuses it in the read's words."""
    layout = containers.read(handle, kept=segment_edits.TIFF_KEPT)
    if isinstance(layout, containers.TiffFile):
        gaps = containers.outside(layout.picture or (), layout.size)
        if layout.refused:
            return layout, b"", b""
        if not layout.picture or sum(end - start for start, end in gaps) > containers.TIFF_HEAD_MOST:
            return None
        return layout, b"", b"".join(_read_at(handle, start, end - start) for start, end in gaps)
    if not isinstance(layout, containers.Png):
        found = _header_of(handle, layout)
        return None if found is None else found + (found[1][:layout.picture[0][0]],)
    if layout.picture is None:
        return None
    header = _read_at(handle, 0, layout.picture[0][0])
    return layout, header, header


def outside_picture(handle):
    """The bytes outside the picture of the JPEG, PNG or TIFF open in `handle` as `rewrite` reads them (_head_of), which
    the picture check (field_values._landed) finds unchanged; None for a file whose layout the rewrite does not take.
    A stand-in for the rewrite (tests/files_table.py) gives the check these."""
    found = _head_of(handle)
    return None if found is None else found[2]


def _header_of(handle, layout=None):
    """(the JPEG's layout, its bytes up to its first scan's header's end) of the open file (`layout`, when read
    already), or None when it is not a patch's: no JPEG, no scan found, two XMP segments, or two APP13 segments that are
    not one Photoshop stream an edit of one keeps whole (_app13_kept). An extended XMP is the writer's to take or refuse
    (segment_edits: the main packet edited, the extension kept)."""
    layout = containers.read(handle) if layout is None else layout
    if not isinstance(layout, containers.Jpeg) or not layout.has_picture:
        return None
    if any(len(layout.of_kind(kind)) > 1 for kind in _ONE_ONLY):
        return None
    end = layout.segments[-1].end
    handle.seek(0)
    header = handle.read(end)
    if len(header) != end or not _app13_kept(layout, header):
        return None
    return layout, header


def _app13_kept(layout, header):
    """Whether the photo's APP13 segments are a write's: one, or none; or two or more whose bodies, joined after their
    heads as ExifTool's read joins them, walk to whole resources with no byte left (Photoshop's split, a resource cut
    where a segment ends: every live one, 0 / 2 / 0 / 3, a thumbnail split across two), holding at most one IPTC block,
    whole in one segment's own walk. That segment is the one an edit takes (segment_edits._segments); the edit keeps
    the bytes after its last resource at its end (iptc_block), so the join stays whole, and the others are kept byte
    for byte. An IPTC block a segment's walk does not find whole, or bytes the join leaves over, is ExifTool's."""
    app13 = layout.of_kind("iptc")
    if len(app13) < 2:
        return True
    joined = containers.joined_resources(layout, header)
    if joined is None or joined[1]:
        return False
    blocks = sum(each.iptc for each in joined[0])
    return blocks <= 1 and blocks == sum(segment.holds_iptc for segment in app13)


def _ranges(layout, header, new):
    """[(at, new bytes)] that make `header` (of `layout`) hold `new`, a header of its length: the bytes of each patched
    segment that differ, from the first to the last; [] when they are the same. A byte outside the patched segments that
    differs is a writer's fault, never written: ValueError."""
    if len(new) != len(header) or new[:layout.segments[0].offset] != header[:layout.segments[0].offset]:
        raise ValueError("a new header is not the photo's header with its metadata segments changed")
    changes = []
    for segment in layout.segments:
        before, after = header[segment.offset:segment.end], new[segment.offset:segment.end]
        if after == before:
            continue
        if segment.kind not in PATCHED_KINDS:
            raise ValueError("a new header changed a %s segment, which no patch writes" % segment.kind)
        first = next(at for at in range(segment.size) if after[at] != before[at])
        last = next(at for at in range(segment.size - 1, -1, -1) if after[at] != before[at])
        changes.append((segment.offset + first, after[first:last + 1]))
    return changes


def patch_jpeg(path, new_header, saving):
    """Write a journaled write's fields into the JPEG at `path` by a patch of its metadata segments (the module): the
    fields it left holding what they held (a tuple, () when it wrote every field) once the file holds them -- a patch
    saved by `saving(record, before)` (the journal's, which commits the record before this writes a byte, and raises
    when it will not, nothing then written) and written; or nothing to write, the segments already holding them, the
    fields left all the same. None when it is not a patch's, nothing written: the caller rewrites the file.

    `new_header(layout, header)` is the writer's: given the photo's layout (containers.Jpeg) and its header's bytes, it
    answers (the header with the fields written, the same length; the fields left stale), or None, no patch.
    Raises Away when the photo's share does not answer, the file as it was or as far as the patch wrote it (held settles
    it); an OSError that is no sharing violation or refusal to open; whatever `new_header` or `saving` raises."""
    try:
        lent = _opened(path)
    except Away:
        raise
    except OSError:
        return None         # held open by another program, read-only, gone: the rewrite's, which says why
    with lent:
        found = lent.bounded(path, lambda: _header_of(lent.handle))
        if found is None:
            return None
        layout, header = found
        made = new_header(layout, header)
        if made is None:
            return None
        new, stale = made
        changes = _ranges(layout, header, new)
        if changes:
            _written(lent, path, changes, stale, saving)
        return tuple(stale)


def _owners_alone(path, flags):
    """open()'s opener of a rewrite's new file: off Windows made 0600, so a copy of a photo others may not read is never
    theirs while it is written, checked or left for the scratch rules (field_values._given_the_photos_mode gives it the
    photo's mode before the move). On Windows the mode changes nothing."""
    return os.open(path, flags, 0o600)


def rewrite(path, scratch, splices_of):
    """Write the new file of the JPEG, PNG or TIFF at `path` beside it, at `scratch` (the module): (its bytes outside
    its picture as the rewrite read them, for the picture check to find them unchanged; the fields left stale; whether a
    new file was written -- False for no splice, nothing then written), or a containers.Refusal when the rewrite is not
    the library's (a layout _head_of refuses: NOT_REWRITTEN; `splices_of` answering one), nothing written.

    `splices_of(layout, header)` is the writer's, given the photo's layout and its bytes before its picture (a TIFF's:
    none): ([(start, end, new bytes)] in file order, each inside `header` or outside the picture: a JPEG's one (0, the
    header's length, the new header), a PNG's one a chunk, a TIFF's its tables, its old values zeroed and what it
    appends at its end (segment_edits.new_tiff); the fields left stale), or a containers.Refusal. Every other byte is
    copied as it lies, the picture's in blocks, never read whole. Splices out of file order or overlapping (two of one
    span: the second would shift every byte after it, each offset pointing past what it meant), or one reaching into the
    picture past the bytes read, are the writer's fault: ValueError, nothing written. Raises Refused(OPEN_ELSEWHERE) at once when
    another program holds the photo open; Away when its share does not answer, the photo as it was and the scratch file
    as far as it was written; FileExistsError when a scratch file is there already (another write's, or an interrupted
    one's: the caller's scratch rule); any other OSError of the open, a read or the write; whatever `splices_of`
    raises."""
    with _opened_to_patch(path, write=False) as lent:
        def written():
            found = _head_of(lent.handle)
            made = containers.Refusal(NOT_REWRITTEN) if found is None else splices_of(*found[:2])
            if isinstance(made, containers.Refusal):
                return made
            (layout, header, held), (splices, stale) = found, made
            if any(end < start or start < before for (_at, before, _new), (start, end, _new) in
                   zip([(0, 0, b"")] + list(splices), splices)):
                raise ValueError("a rewrite's splices overlap or are out of file order, which would shift the bytes after them")
            if any(end > len(header) and any(start < stop and at < end for at, stop in layout.picture)
                   for start, end, _new in splices):
                raise ValueError("a rewrite's splice reaches into the picture past the bytes it read, which it copies whole")
            if splices:
                # FileExistsError: another write's file, never removed here
                with open(scratch, "xb", opener=_owners_alone) as out:
                    try:
                        at = 0
                        for start, end, new in splices:
                            _copied(out, header, lent.handle, at, start)
                            out.write(new)
                            at = end
                        _copied(out, header, lent.handle, at, None)
                        out.flush()
                        os.fsync(out.fileno())
                    except Away:
                        raise           # left as far as it was written, for the scratch rules
                    except OSError:
                        out.close()     # this write's own: removed, or the next save is refused as one under way
                        with contextlib.suppress(OSError):
                            os.remove(scratch)
                        raise
            return held, tuple(stale), bool(splices)
        return lent.bounded(path, written)


def _copied(out, header, handle, start, stop):
    """Copy the photo's bytes from `start` to `stop` (None: its end) into `out`: those of `header`, its first bytes as
    read, from it, the rest from `handle` a block at a time. A photo that ends before `stop` raises OSError."""
    if start < len(header):
        out.write(header[start:stop])
        start = len(header) if stop is None else min(stop, len(header))
    if stop is not None and start >= stop:
        return
    handle.seek(start)
    if stop is None:
        shutil.copyfileobj(handle, out, 1 << 20)
        return
    while start < stop:
        block = handle.read(min(1 << 20, stop - start))
        if not block:
            raise OSError("the photo ends before byte %d, which its rewrite copies" % stop)
        out.write(block)
        start += len(block)


# --- a clip's patch ------------------------------------------------------------------------------------------------


def patch_clip(path, new_packet, saving, title=None, category=None, dates=None):
    """Write a journaled write's fields into the XMP of the clip (MOV/MP4/M4V) at `path` by a patch (the module): the
    fields it left holding what they held (a tuple) once the file holds them -- a patch saved by `saving(record, before)`
    (the journal's, which commits the record before this writes a byte, and raises when it will not, nothing then
    written) and written; or nothing to write, the packet already holding them, the fields left all the same. None when
    it is not a patch's (clip_patch says when, and new_packet), nothing written: the clip is not written.

    `new_packet(old)` is the writer's (segment_edits.new_packet, its values given): given the packet of the clip's one
    XMP box (bytes; None for a clip with none), it answers (the new packet, the fields left stale) or None for no patch.
    `title`, the write's QuickTime:Title (clip_patch.patch): None not written, "" freed, a text given back by an undo.
    `category`, the write's Windows Tags (fields.CLIP_CATEGORY; clip_patch.patch): None not written, () its Xtra freed,
    texts given back by an undo.
    `dates`, the write's QuickTime header dates ({field of fields.CLIP_HEADER_DATES: texts}; clip_patch.patch): None or
    {} not written; a box holding its date already is not written, so a save whose XMP holds the date and whose headers
    do not writes the headers (#3002).
    Raises Refused(OPEN_ELSEWHERE) at once when another program holds the
    clip open; Away when its share does not answer, the file as it was or as far as the patch wrote it (held settles
    it); any other OSError the open or a write raised; whatever `new_packet` or `saving` raises."""
    with _opened_to_patch(path) as lent:
        found = lent.bounded(path, lambda: _packet_of(lent.handle, title, category))
        planned = None if found is None else _patch_of(found, new_packet, title, category, dates)
        if planned is None:
            return None
        placed, stale = planned
        if placed.ranges:
            _written(lent, path, placed.ranges, stale, saving, grow=True, size=placed.size)
        return stale


def _patch_of(found, new_packet, title=None, category=None, dates=None):
    """(the clip_patch.Patch that writes `new_packet`'s packet, `title`, `category` and `dates` into the clip _packet_of
    `found` read -- no ranges: it holds them already --, the fields left stale, a tuple), or None when it is not a
    patch's: patch_clip's plan. Reads and writes nothing."""
    layout, old, freed, xtra_read = found
    made = new_packet(old)
    if made is None:
        return None
    packet, stale = made
    if packet == old and title is None and category is None and not dates:
        return clip_patch.Patch((), layout.file_size, clip_patch.IN_PLACE), tuple(stale)
    placed = clip_patch.patch(layout, None if packet == old else packet, title, freed, category, xtra_read, dates)
    return None if placed is None else (placed, tuple(stale))


def packet_held(path):
    """What a conversion carries of the clip at `path` into its copy (field_values.packet_held, its one caller), from one
    walk of its boxes: (the XMP packet it holds, as a patch reads it (clip_fields.packet): its bytes, None when it holds
    no XMP box, clip_fields.UNREAD when it holds XMP no patch reads (two XMP boxes, or an item list's XMP_ item that is
    not one data atom); its boxes, (its layout and its moov's bytes, clip_carry.held), None when it holds no moov). A
    file no MOV/MP4/M4V the walk reads (an old format, .wmv, .mpg or .avi, is containers.Unreadable) is (None, None):
    taken as holding nothing to carry, so its Convert goes on as before (decided by the main session 2026-11-13, #2938).
    Read with a plain open, bounded by SECONDS: the boxes' headers, the packet and the moov, no byte of its media; nothing
    written. Raises Away when its share does not answer, or the OSError of the open or a read."""
    def read():
        with open(path, "rb") as handle:
            layout, moov = clip_carry.held(handle)
            if layout is None:
                return None, None
            return clip_fields.packet(handle, layout), None if moov is None else (layout, moov)
    return _read_bounded(path, read)


def layout_held(path):
    """The layout of the clip at `path` (containers.Video), as a patch reads its boxes; None when it is no MOV/MP4/M4V
    the walk reads. Read with a plain open, bounded by SECONDS: the boxes' headers, no other byte; nothing written.
    Raises Away when its share does not answer, the OSError of the open or a read."""
    def read():
        with open(path, "rb") as handle:
            return containers.video_of(handle)
    return _read_bounded(path, read)


def header_held(path):
    """(the format of the file at `path` by its first bytes, containers.format_of: None for one of no format it tells;
    for a JPEG, a PNG, a TIFF or a clip (containers.FIELD_FORMATS), its layout -- containers.Jpeg, Png, TiffFile or
    Video, a PNG's and a TIFF's holding the bytes their fields are read from; a containers.Unreadable for a clip whose
    first box is not whole (one still being copied in) -- and a JPEG's bytes up to its first scan's header's end, or to
    its last whole segment's when it stops before one, a clip's metadata boxes read (clip_fields.read: its Held), None
    for the others; None and None for any other format), in one open, for field_values' read of a file's fields, its
    one caller. Read with a plain open, bounded by SECONDS: the first bytes and the metadata of the layout, no picture
    byte and no byte of a clip's mdat; nothing written. Raises Away when its share does not answer, the OSError of the
    open or a read."""
    def read():
        with open(path, "rb") as handle:
            start = handle.read(containers.START)
            kind = containers.format_of(start)
            if kind not in containers.FIELD_FORMATS:
                return kind, None, None
            # Its layout by the same first bytes: read again, another program's write meanwhile could make them no JPEG's.
            layout = containers.read(handle, start, segment_edits.TIFF_KEPT)
            if isinstance(layout, containers.Unreadable):
                if layout.error is not None:
                    raise layout.error  # told its format, it is Unreadable for a read that failed, or a clip cut short
                return kind, layout, None
            if kind == "clip":
                return kind, layout, clip_fields.read(handle, layout)
            if kind != "jpeg":
                return kind, layout, None
            return kind, layout, _read_at(handle, 0, layout.segments[-1].end if layout.segments else 2)
    return _read_bounded(path, read)


def _packet_of(handle, title=None, category=None):
    """(the clip's layout, the packet its one XMP box holds, None for none, the freed title boxes an undo giving `title`
    back reads: ((box, its bytes after its header), ...), clip_patch.freed_titles, the boxes a write of `category`
    reads: ((box, its bytes, header and all), ...), clip_patch.xtra_boxes) of the open file, or None when it is
    not a patch's: no MOV/MP4/M4V, or no XMP box a patch reads (clip_fields.packet). Raises the OSError of a read that
    failed on the way (containers.video_of). Reads the boxes' headers, the packet and those boxes, no other byte."""
    layout = containers.video_of(handle)
    if layout is None:
        return None
    packet = clip_fields.packet(handle, layout)
    if packet is clip_fields.UNREAD:
        return None
    freed = tuple((box, _read_at(handle, box.payload, box.end - box.payload))
                  for box in (clip_patch.freed_titles(layout) if title else ()))
    xtra_read = tuple((box, _read_at(handle, box.offset, box.size)) for box in clip_patch.xtra_boxes(layout, category))
    return layout, packet, freed, xtra_read


# --- the open file, shared by both patches ----------------------------------------------------------------------------


def _opened(path, write=True):
    """The file at `path` opened alone (_alone; to read only, not `write`: a rewrite's, which writes beside it) on a
    bounded call, lent to the patch's later calls (_Lent, a context manager that closes it). Raises Away, or the OSError
    the open raised."""
    return _Lent(_bounded(path, lambda: _alone(path, write)))


def _opened_to_patch(path, write=True):
    """_opened, but a file another program holds open (lock_owners.looks_held: a sharing or lock violation; an open's
    access denied never is, #2970) is OpenElsewhere(OPEN_ELSEWHERE and who holds it: lock_owners.explain) at once, never
    retried. Raises Away, or any other OSError the open raised."""
    try:
        return _opened(path, write)
    except Away:
        raise
    except OSError as error:
        if not lock_owners.looks_held(error):
            raise
        raise OpenElsewhere(lock_owners.explain(error, path, OPEN_ELSEWHERE)) from None


def _written(lent, path, changes, stale, saving, grow=False, size=None):
    """Write `changes`, [(at, new bytes)], into the file `lent` holds: its record made (record), saved by `saving` (the
    journal's, which commits it before a byte is written), then the bytes written and flushed. ValueError, nothing saved
    nor written, when the record's size after is not `size`, the size its writer worked out (None: not checked)."""
    saved, before = lent.bounded(path, lambda: record(lent.handle, changes, stale, grow))
    if size is not None and saved["size_after"] != size:
        raise ValueError("a patch's record says the file is %d bytes once written, its writer %d"
                         % (saved["size_after"], size))
    saving(saved, before)
    lent.bounded(path, lambda: _write(lent.handle, changes))


class _Raised:
    """What a bounded call raised that is no OSError (a writer's fault, a test's crash), carried out of shares.bounded,
    which would make it an OSError of its text, to be raised as itself."""

    def __init__(self, error):
        self.error = error


class _Lent:
    """The photo's open handle across the bounded calls of a patch (_bounded): closed by `close` at the patch's end,
    unless a call that did not answer (Away) may still be using it on its thread; then by that call's end, or at once
    when the call never started. Not left to the garbage collector: the Away's traceback holds the patch's frame, and
    with it the handle, which no other program, nor a settle of this process, could open meanwhile."""

    def __init__(self, handle):
        self.handle, self.gate = handle, threading.Lock()
        self.lent = self.started = self.ended = False

    def bounded(self, path, work):
        def call():
            with self.gate:
                if self.lent:
                    return None         # began after its wait ran out: the handle is closed already
                self.started, self.ended = True, False
            try:
                return work()
            except OSError:
                raise
            except Exception as error:
                return _Raised(error)
            finally:
                with self.gate:
                    self.ended = True
                    if self.lent:
                        self.handle.close()
        try:
            value = _bounded(path, call)
        except Away:
            with self.gate:
                self.lent = True
                if not self.started or self.ended:
                    self.handle.close()
            raise
        if isinstance(value, _Raised):
            raise value.error
        return value

    def __enter__(self):
        return self

    def __exit__(self, *_raised):
        self.close()
        return False

    def close(self):
        with self.gate:
            if not self.lent:
                self.handle.close()
