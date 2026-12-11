"""The write audit: a record of every photo or clip file a journaled write changed, kept to look back at
(docs/plans/write-audit-and-picture-scrub.md).

A write leaves a file whose size and modified time are what the index compares, and nothing else is kept of it: a
picture a write damaged was noticed by nothing for three weeks. Each file a write marks done (or an undo marks undone)
leaves one record here, made by tagpup.services.file_changes where the file's row is recorded: when, its change, its
path, its size and modified time before and after, the bytes of its header (a JPEG's start to its first scan) before
and after, or a clip's patched ranges, and the CRC32 of its picture (first scan to end) as the write's picture check
read it. The picture's bytes are not kept.

Where: `audit/` beside the library (Library.audit: data/audit for every library the program finds), files
`<library>-<n>.audit`, each at most FILE_BYTES; when a new file is started, the oldest are removed while the files
hold more than the library's cap (the setting audit.cap_gb, read at each new file: `cap()`), never the one being
written.

The format, binary and only this module's: a file starts with MAGIC and its version (u16); then records, each MARK,
the body's length (u32) and CRC32 (u32), and the body (_FIXED, the path as u32-length UTF-8, the spans as u16 count of
(at u64, old length u32, new length u32), then one u32-length blob of every span's old bytes then every span's new
bytes, zlib-compressed when that is smaller, the flag COMPRESSED saying so). A record is one write call, appended
under the library's audit lock (byte_lock: one process at a time; a lock per library in a process); a kill can leave
the last record cut short, and the next append goes after it. The reader checks each record's length and CRC: a
record that fails is skipped, said in `skipped` and the log, and reading goes on at the next MARK whose record
checks (a record's bytes may hold MARK; one that does not check is passed over), so neither a torn tail nor a flipped
byte stops what follows. A file of another version is refused by UnknownVersion's sentence.

A record is a write's (op DONE or UNDONE) or a review's (REVIEW: tagpup.services.picture_scrub, the daily review of the
files written since their last review), in the one body: a review's time is when its file was looked at, its `after`
the stamp it found, its picture CRC the one it read, and its result (RESULTS) is kept in the method byte, numbered
apart from METHODS. A kind this reader does not know -- a newer TagPup's -- is read as any record is and left out of
what is owed and reviewed (_latest), never raised: so a new kind needs no new VERSION, and a file of version 1 holds
both (an older TagPup's reader yields a review as a record of an op and method it shows as "?"). What is owed a review
is keyed by time and path, never by change id: a restored snapshot winds the journal's ids back (#3529). So is what a
review holds a JPEG's picture to (Owed.baseline): the newest record of its path that holds a CRC of its picture it can
trust -- a rewrite's picture check, or a review that found the file whole -- which a patch, leaving the picture
untouched and not reading it, does not change; a review that found it damaged or changed is never one. It holds only
while the chain of stamps from it to the newest write is unbroken (_holds): each later write's before-stamp the
after-stamp of the record before it. Another program's write between (its picture perhaps another) breaks it, and the
file is decoded, its review, found whole, the next baseline.

An audit that cannot be kept (a full disk, a folder that cannot be written, a lock not had in LOCK_SECONDS) is said at
WARNING and never raised: a photo's write is not stopped by its record.
"""
import logging
import math
import mmap
import os
import re
import struct
import threading
import zlib
from dataclasses import dataclass

from tagpup.core import byte_lock, paths
from tagpup.store import photos as store_photos

logger = logging.getLogger(__name__)

#: What a file of the audit starts with, then its format version (u16).
MAGIC = b"TPAUDIT\x00"
VERSION = 1
_HEADER = struct.Struct("<8sH")

#: What each record starts with: where a reader finds the next record after one that does not check.
MARK = b"\xa5TPr"
_FRAME = struct.Struct("<4sII")

#: A record's fixed fields: time (f64), change id (u64), op, method, bytes, picture, flags (u8 each), the picture's
#: CRC32 (u32), modified time (f64, NaN for none) and size (i64, -1 for none) before, then after.
_FIXED = struct.Struct("<dQBBBBBIdqdq")
_SPAN = struct.Struct("<QII")
_LENGTH = struct.Struct("<I")
_COUNT = struct.Struct("<H")

SUFFIX = ".audit"

#: Each audit file is at most this long (owner, 2026-11-29): a record that would pass it starts the next file.
FILE_BYTES = 1 << 30
#: A GB of the cap (the setting audit.cap_gb).
GB = 1 << 30
#: Records kept in memory before they are appended (a batch's), at most this many bytes.
FLUSH_BYTES = 4 << 20
#: Why a stretch was passed over: a record a kill cut short (said at INFO), or one whose bytes do not check (WARNING).
CUT_SHORT = "a record cut short"
NOT_CHECKED = "a record that does not check"
#: A body longer than this is no record's: a length a flipped byte made.
MAX_BODY = 64 << 20
#: Seconds an append waits for another process's.
LOCK_SECONDS = 10.0

#: What the write did: marked its file done (a change's write, or its settle) or undone (an undo's).
DONE, UNDONE = 1, 2
#: A review of the file (tagpup.services.picture_scrub): its result in the method byte.
REVIEW = 3
OPS = {DONE: "done", UNDONE: "undone", REVIEW: "review"}
#: The ops of a write.
WRITES = (DONE, UNDONE)
#: How it wrote: a rewrite moved over the photo (the library's, or ExifTool's when asked by name), the own writer's patch
#: of a JPEG's header, of a clip's XMP.
UNKNOWN, REWRITE, PATCH, CLIP_PATCH = 0, 1, 2, 3
METHODS = {UNKNOWN: "unknown", REWRITE: "rewrite", PATCH: "patch", CLIP_PATCH: "clip patch"}
#: What the record holds of the file's bytes: the spans the write saw (a JPEG's, a PNG's, a TIFF's: P1 cut 2); none, the
#: file one whose picture was not located (NOT_A_JPEG: ExifTool's unchecked write of a TIFF before P1 cut 2b; no writer
#: makes one now, every write's picture is checked, but the records are kept and the number is stored); none, the write
#: not seen (a file found holding what it was to hold: a write cut off before its row, settled at the next start, or one
#: another program made).
SEEN, NOT_A_JPEG, NOT_SEEN = 0, 1, 2
BYTES = {SEEN: "seen", NOT_A_JPEG: "not a JPEG", NOT_SEEN: "not seen"}
#: The picture's CRC: none; read by the rewrite's picture check; untouched by a patch, which does not read it.
NO_PICTURE, CHECKED, UNTOUCHED = 0, 1, 2
PICTURES = {NO_PICTURE: "none", CHECKED: "checked", UNTOUCHED: "untouched"}
#: The flag of a blob kept zlib-compressed.
COMPRESSED = 1
#: What a review found: its picture whole and the file as its write left it; its picture damaged (the CRC its write
#: read is not the picture's, the bytes its write left are not there, or it does not decode); changed since its write
#: (by a later write not yet recorded, or another program), and decoding; not reached (a share that did not answer, a
#: file busy, or gone from its path): not reviewed, still owed. Numbered apart from METHODS, so an older reader's
#: method of a review is "?".
OK, DAMAGED, CHANGED, NOT_REACHED = 11, 12, 13, 14
RESULTS = {OK: "ok", DAMAGED: "damaged", CHANGED: "changed since its write", NOT_REACHED: "not reached"}
#: The results of a file reviewed: what settles what it is owed.
REACHED = (OK, DAMAGED, CHANGED)


class UnknownVersion(Exception):
    """An audit file this TagPup does not read: not an audit file, or one of another format version."""


@dataclass(frozen=True)
class Record:
    """One file a write changed. `before` and `after` are (modified time, size) or None; `spans` are (at, old bytes,
    new bytes): a JPEG's header from its start (at 0), a clip's patched ranges."""
    time: float
    change_id: int
    op: int
    path: str
    before: tuple = None
    after: tuple = None
    method: int = UNKNOWN
    bytes: int = NOT_SEEN
    picture: int = NO_PICTURE
    picture_crc: int = None
    spans: tuple = ()
    #: A review's: one of RESULTS.
    result: int = None


@dataclass(frozen=True)
class Skipped:
    """A stretch of an audit file the reader passed over: its file's name, where it starts, and why."""
    file: str
    at: int
    why: str


def _stamp(stamp):
    if stamp is None:
        return math.nan, -1
    return float(stamp[0]), int(stamp[1])


def _unstamp(mtime, size):
    return None if size < 0 else (mtime, size)


def encode(record):
    """A record's bytes as one append writes them: MARK, length, CRC, body."""
    path = record.path.encode("utf-8")
    olds = b"".join(old for _at, old, _new in record.spans)
    news = b"".join(new for _at, _old, new in record.spans)
    blob, flags = olds + news, 0
    packed = zlib.compress(blob, 6) if blob else blob
    if len(packed) < len(blob):
        blob, flags = packed, COMPRESSED
    crc = record.picture_crc if record.picture == CHECKED else None
    body = b"".join([
        _FIXED.pack(record.time, record.change_id or 0, record.op,
                    record.result if record.op == REVIEW else record.method, record.bytes,
                    CHECKED if crc is not None else record.picture if record.picture != CHECKED else NO_PICTURE,
                    flags, crc or 0,
                    *_stamp(record.before), *_stamp(record.after)),
        _LENGTH.pack(len(path)), path,
        _COUNT.pack(len(record.spans)),
        b"".join(_SPAN.pack(at, len(old), len(new)) for at, old, new in record.spans),
        _LENGTH.pack(len(blob)), blob])
    return _FRAME.pack(MARK, len(body), zlib.crc32(body)) + body


def _decode(body):
    (when, change_id, op, method, held, picture, flags, crc,
     mtime_before, size_before, mtime_after, size_after) = _FIXED.unpack_from(body, 0)
    at = _FIXED.size
    (length,) = _LENGTH.unpack_from(body, at)
    at += _LENGTH.size
    path = bytes(body[at:at + length]).decode("utf-8")
    at += length
    (count,) = _COUNT.unpack_from(body, at)
    at += _COUNT.size
    spans = []
    for _n in range(count):
        spans.append(_SPAN.unpack_from(body, at))
        at += _SPAN.size
    (length,) = _LENGTH.unpack_from(body, at)
    at += _LENGTH.size
    blob = bytes(body[at:at + length])
    if at + length != len(body):
        raise ValueError("a record's parts do not fill its body")
    if flags & COMPRESSED:
        blob = zlib.decompress(blob)
    if sum(old + new for _at, old, new in spans) != len(blob):
        raise ValueError("a record's spans do not fill its bytes")
    cut, olds = 0, []
    for _at, old, _new in spans:
        olds.append(blob[cut:cut + old])
        cut += old
    made = []
    for (where, _old, new), old_bytes in zip(spans, olds):
        made.append((where, old_bytes, blob[cut:cut + new]))
        cut += new
    result = None
    if op == REVIEW:
        result, method = method, UNKNOWN
    return Record(time=when, change_id=change_id, op=op, path=path, before=_unstamp(mtime_before, size_before),
                  after=_unstamp(mtime_after, size_after), method=method, bytes=held, picture=picture,
                  picture_crc=crc if picture == CHECKED else None, spans=tuple(made), result=result)


# ---- Where -------------------------------------------------------------------------------------------------------

def _files(library):
    """[(n, path)] of the library's audit files, oldest first."""
    folder = library.audit
    pattern = re.compile(r"%s-([0-9]+)%s\Z" % (re.escape(library.name), re.escape(SUFFIX)), re.IGNORECASE)
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return []
    found = [(int(match.group(1)), os.path.join(folder, name)) for name in names
             for match in [pattern.match(name)] if match]
    return sorted(found)


def _name(library, n):
    return os.path.join(library.audit, "%s-%d%s" % (library.name, n, SUFFIX))


# ---- Appending ---------------------------------------------------------------------------------------------------

_locks = {}
_locks_guard = threading.Lock()


def _process_lock(library):
    with _locks_guard:
        return _locks.setdefault(library.key, threading.Lock())


class Batch:
    """The records of one write, appended together (`flush`): at FLUSH_BYTES, and when the write says (a chunk's end,
    its own end). `cap()` is the library's cap in GB, asked only when a new file is started. Never raises."""

    def __init__(self, library, cap):
        self.library, self.cap = library, cap
        self._pending, self._size = [], 0

    def add(self, record):
        try:
            data = encode(record)
        except Exception as e:
            logger.warning("%s: a write's audit record could not be made, and is not kept: %s", self.library.path, e)
            return
        self._pending.append(data)
        self._size += len(data)
        if self._size >= FLUSH_BYTES:
            self.flush()

    def flush(self):
        """Append the records held; how many were kept (0 when they could not be, said at WARNING)."""
        pending, self._pending, self._size = self._pending, [], 0
        if not pending:
            return 0
        try:
            _append(self.library, pending, self.cap)
        except Exception as e:
            logger.warning("%s: %d write audit record(s) could not be kept (the photos were written): %s",
                           self.library.path, len(pending), e)
            return 0
        return len(pending)


def keep(library, records, cap):
    """Append `records` now (Batch, flushed); how many were kept."""
    batch = Batch(library, cap)
    for record in records:
        batch.add(record)
    return batch.flush()


def _append(library, pending, cap):
    os.makedirs(library.audit, exist_ok=True)
    held = byte_lock.Lock(os.path.join(library.audit, library.name + ".lock"))
    with _process_lock(library):
        if not held.acquire(wait=LOCK_SECONDS):
            raise OSError("another process held the audit's lock for %d s" % LOCK_SECONDS)
        try:
            _append_held(library, pending, cap)
        finally:
            held.release()


def _append_held(library, pending, cap):
    files = _files(library)
    size = sum(len(data) for data in pending)
    current = files[-1] if files else None
    length = os.path.getsize(current[1]) if current else 0
    started = current is None or length < _HEADER.size or (length > _HEADER.size and length + size > FILE_BYTES)
    if started:
        n = current[0] + 1 if current else 1
        path = _name(library, n)
        with open(path, "xb") as handle:
            handle.write(_HEADER.pack(MAGIC, VERSION))
        logger.info("%s: write audit file %d started", library.path, n)
        current = (n, path)
    with open(current[1], "ab") as handle:
        handle.write(b"".join(pending))
    if started:
        _within(library, current, cap)


def _within(library, current, cap):
    """Remove the oldest files while the library's hold more than `cap()` GB, never `current`."""
    gb = int(cap())
    limit = gb * GB
    files = [(n, path, os.path.getsize(path)) for n, path in _files(library)]
    total = sum(size for _n, _path, size in files)
    for n, path, size in files:
        if total <= limit or n >= current[0]:
            return
        try:
            os.remove(path)
        except OSError as e:
            logger.warning("%s: write audit file %d could not be removed past the cap: %s", library.path, n, e)
            return
        total -= size
        logger.info("%s: write audit file %d removed: the files held more than %d GB", library.path, n, gb)


# ---- Reading -----------------------------------------------------------------------------------------------------

def read(library, skipped=None):
    """The library's records, oldest first. A stretch that does not check is passed over (`skipped`, a list given,
    has a Skipped appended for it; the log says it too); raises UnknownVersion for a file of another format."""
    for _n, path in _files(library):
        yield from read_file(path, skipped)


def read_file(path, skipped=None):
    """The records of one audit file (read)."""
    name = os.path.basename(path)

    def passed(at, why, level=logging.WARNING):
        logger.log(level, "Write audit file %s: %s at byte %d was passed over", name, why, at)
        if skipped is not None:
            skipped.append(Skipped(name, at, why))

    with open(path, "rb") as handle:
        head = handle.read(_HEADER.size)
        if len(head) < _HEADER.size:
            passed(0, "a header cut short")
            return
        magic, version = _HEADER.unpack(head)
        if magic != MAGIC:
            raise UnknownVersion("%s is not a write audit file: it does not start as one does." % name)
        if version != VERSION:
            raise UnknownVersion("%s is a write audit file of format version %d; this TagPup reads version %d, so a newer "
                                 "TagPup wrote it." % (name, version, VERSION))
        size = handle.seek(0, os.SEEK_END)
        if size == _HEADER.size:
            return
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as held:
            yield from _records(held, size, passed)


def _records(held, size, passed):
    at, damaged = _HEADER.size, None
    while at < size:
        record, end = _record_at(held, at, size)
        if record is None:
            if damaged is None:
                damaged = at
            found = held.find(MARK, at + 1)
            if found < 0:
                if _cut_short(held, damaged, size):
                    passed(damaged, CUT_SHORT, logging.INFO)
                else:
                    passed(damaged, NOT_CHECKED)
                return
            at = found
            continue
        if damaged is not None:
            # A kill's record, cut short, and the next append's after it: its length runs past where they start.
            if _cut_short(held, damaged, at):
                passed(damaged, CUT_SHORT, logging.INFO)
            else:
                passed(damaged, NOT_CHECKED)
            damaged = None
        yield record
        at = end


def _cut_short(held, at, until):
    """Does the stretch from `at` to `until` look like one record a kill cut short: its frame, or the start of it, and
    a length past `until`?"""
    if at + _FRAME.size > until:
        return held[at:until] == MARK[:until - at] or held[at:at + len(MARK)] == MARK
    mark, length, _crc = _FRAME.unpack_from(held, at)
    return mark == MARK and at + _FRAME.size + length > until


def _record_at(held, at, size):
    """(the record at `at`, where it ends), or (None, None) when none that checks starts there."""
    if at + _FRAME.size > size:
        return None, None
    mark, length, crc = _FRAME.unpack_from(held, at)
    end = at + _FRAME.size + length
    if mark != MARK or length > MAX_BODY or end > size:
        return None, None
    body = held[at + _FRAME.size:end]
    if zlib.crc32(body) != crc:
        return None, None
    try:
        return _decode(body), end
    except (struct.error, ValueError, UnicodeDecodeError, zlib.error):
        return None, None


# ---- What is owed a review, and what the reviews found ------------------------------------------------------------

@dataclass(frozen=True)
class Owed:
    """A path a write changed since its last review: `write`, its newest write's record; `unreached`, whether a review
    since could not reach the file (NOT_REACHED is recorded once for a write: a run that cannot reach it again adds
    none); `baseline`, the newest record of the path holding a CRC32 of its picture to hold it to (_trusted), or None
    when no rewrite and no whole review has read its picture, or the chain of stamps from it to `write` is broken
    (_holds)."""
    write: Record
    unreached: bool
    baseline: Record = None


def _trusted(record):
    """Does `record` hold a CRC32 of its file's picture a review can hold the file to: a rewrite's, read by its picture
    check, or a review's that found the file whole (never one that found it damaged, or changed since its write)?"""
    if record.picture_crc is None:
        return False
    if record.op in WRITES:
        return record.method == REWRITE and record.picture == CHECKED
    return record.op == REVIEW and record.result == OK


def _holds(baseline, stamps):
    """Does `baseline` (a _trusted record) still say what its path's picture is: is the chain of stamps from it to the
    newest write unbroken, each write after it (`stamps`, (time, before, after) of each of the path's writes) begun on
    the stamp the record before it left (store.photos.describes, the one rule of a stamp)? A write begun on another
    stamp -- another program wrote the file between, its picture perhaps another -- breaks it."""
    left = baseline.after
    for _time, before, after in sorted((each for each in stamps if each[0] > baseline.time), key=lambda each: each[0]):
        if left is None or not store_photos.describes(left[0], left[1], before):
            return False
        left = after
    return True


#: The slots of a path in _latest.
_WRITE, _REACHED, _UNREACHED, _BASELINE, _STAMPS = range(5)


def _latest(library, skipped=None):
    """{paths.key: [newest write, newest review that reached the file, newest review that did not, newest record
    holding a picture CRC it can trust (_trusted), [(time, before, after) of each write after that record, or of each
    write when there is none]]} of the library's records, by their time; a record of a kind this reader does not know is
    left out. Only the stamps the chain from the baseline needs (_holds) are held: a review reads the whole audit, up to
    its cap, and every write's would grow with it. A newer trusted record leaves out those up to its time (the records
    of two processes are not read in their time's order)."""
    found = {}
    for record in read(library, skipped):
        if record.op in WRITES:
            slot = _WRITE
        elif record.op == REVIEW:
            slot = _REACHED if record.result in REACHED else _UNREACHED
        else:
            continue
        held = found.setdefault(paths.key(record.path), [None] * 4 + [[]])
        if slot == _WRITE and (held[_BASELINE] is None or record.time > held[_BASELINE].time):
            held[_STAMPS].append((record.time, record.before, record.after))
        for each in (slot, _BASELINE) if _trusted(record) else (slot,):
            if held[each] is None or record.time >= held[each].time:
                held[each] = record
                if each == _BASELINE:
                    held[_STAMPS] = [stamps for stamps in held[_STAMPS] if stamps[0] > record.time]
    return found


def owed(library, skipped=None):
    """[Owed] of every path whose newest write is newer than its last review that reached the file, the oldest write
    first: what the daily review reads."""
    listed = []
    for write, reached, unreached, baseline, stamps in _latest(library, skipped).values():
        if write is not None and (reached is None or write.time > reached.time):
            holds = baseline is not None and _holds(baseline, stamps)
            listed.append(Owed(write, unreached is not None and unreached.time > write.time, baseline if holds else None))
    return sorted(listed, key=lambda each: each.write.time)


def last_review(library, path):
    """The newest review of `path` that reached its file (its result one of REACHED), or None."""
    return _latest(library).get(paths.key(path), [None] * 5)[_REACHED]


def damaged(library, skipped=None):
    """The paths whose last review that reached the file found it DAMAGED, sorted: a later write's review, or a
    repair's, that finds it whole takes it off."""
    return sorted(held[_REACHED].path for held in _latest(library, skipped).values()
                  if held[_REACHED] is not None and held[_REACHED].result == DAMAGED)

