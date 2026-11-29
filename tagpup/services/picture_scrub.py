"""The daily review of the files a write changed since their last review (docs/plans/write-audit-and-picture-scrub.md,
cut 2): the recurring job `picture review` (tagpup.jobs.recurring), separate from the index, which it neither touches
nor slows (owner, 2026-11-29).

What is owed a review is the write audit's to say (tagpup.store.write_audit.owed): each path whose newest write is newer
than its last review that reached the file, by time and path, never by change id. Each is read through under the
shares' bounds (read_whole, read_span: nothing here opens or stats a photo itself), looked at through one patient
shares.Walk (a share asleep is slower than a look's wait to give its first answer: it is waited for once, as a sync and
a bake wait, never taken as away on it), one file at a time on the runner's thread at the background priority, holding
no lock a save takes:

- the file as its write left it (its stamp the record's after-stamp, store.photos.describes): the bytes the write left
  (its spans: a JPEG's header, a clip's patched ranges) must be there, and a JPEG with a baseline (write_audit's
  Owed.baseline: the CRC32 of its picture, its first scan to its end, as the audit last trusted it -- a rewrite's
  picture check, or a review that found it whole; a patch since leaves it untouched; it holds only while each write
  since began on the stamp the one before left, so another program's write between leaves none) must have that
  picture; a JPEG with none, a TIFF or a PNG must decode in full and not end in an incomplete copy's zeros (images.decoded, as the
  index's bake asks); a clip must read through to its end and its boxes walk whole (containers.read: no tail but a
  blank one). Else damaged.
- the file changed since (another stamp: a later write not yet recorded, or another program): it is reviewed as it is
  and said changed since its write; a JPEG whose picture is the length its newest write left is held to its baseline
  too (its picture unchanged by the change, or damaged), one whose picture is another length decoded alone.
- a first review of a JPEG with no baseline (only patched since the audit began) cannot know what its picture was
  before: it is decoded, and a decode does not see a few bytes flipped in a picture (25 at a 64-byte stride decode
  without an error). The CRC its review keeps is the baseline of the next.
- a share that does not answer, a file busy, or gone from its path (renamed, moved or deleted since): not reached. It
  is not damaged and stays owed; NOT_REACHED is recorded once for its write, and said once in the run's log with its
  path, which is how the owner finds a file renamed since: its new path's next write is owed on its own.

Each review is appended to the audit as it is made (write_audit.REVIEW), so a run stopped part way -- an update's
hand-over (Run.stopping, at the next file or a clip's next piece), the server ended, the machine asleep, the hour's
budget spent (BUDGET_SECONDS) -- has kept what it reviewed and leaves the rest owed for the next run; a kill between a
read and its append loses that path's review alone. Two reviews of a library never run at once: the second finds the
library's review lock (byte_lock: a process, or another thread) held and does nothing. It reports, and never writes a
photo: a damaged file is a WARNING in the run's log with its path, and the doctor's count (store.checks).
"""
import contextlib
import ctypes
import io
import logging
import os
import time
import zlib

from tagpup.core import byte_lock
from tagpup.core.result import Result, Unavailable
from tagpup.files import containers, images, shares
from tagpup.services import settings as library_settings
from tagpup.store import photos as store_photos
from tagpup.store import write_audit

logger = logging.getLogger(__name__)

#: The seconds a run reviews for at most: the rest is left owed for the next day's (a big first day's thousands).
BUDGET_SECONDS = 60 * 60

#: What the review lock of a library is called in its audit folder (Library.audit).
LOCK = "%s.review.lock"

#: What a run counts each result as (the Activity line's counts).
COUNTED = {write_audit.OK: "ok", write_audit.DAMAGED: "damaged", write_audit.CHANGED: "changed_since",
           write_audit.NOT_REACHED: "not_reached"}

#: Windows' background mode of a thread (SetThreadPriority): its disk and memory priority lowered, and put back.
_BACKGROUND_BEGIN, _BACKGROUND_END = 0x00010000, 0x00020000


class _NotRead(Exception):
    """The file was not read through: `why` is shares.why_not_read's word."""

    def __init__(self, why):
        super().__init__(why)
        self.why = why


class _Stopped(Exception):
    """Asked to stop, or the budget spent, part way through a clip: nothing is recorded of it."""


def review(library, stopping=lambda: False, budget=BUDGET_SECONDS, clock=time.monotonic):
    """Review what `library`'s audit says is owed, the oldest write first, until it is done, `stopping()` says so or
    `budget` seconds of `clock` are spent. A Result: `attempted` the files reviewed, `changed` the reviews kept in the
    audit; details {"owed", "reviewed", "ok", "damaged", "changed_since", "not_reached", "left"} (counts; `left`, owed
    and not looked at this run); skipped, when another review of the library holds its lock."""
    result = Result(details={"owed": 0, "reviewed": 0, "ok": 0, "damaged": 0, "changed_since": 0, "not_reached": 0,
                             "left": 0})
    held = byte_lock.Lock(os.path.join(library.audit, LOCK % library.name))
    if not held.acquire(wait=0):
        logger.info("The picture review of %s was not started: another review of it is under way.", library.name)
        result.skip(library.name, "another review of this library is under way")
        return result
    try:
        with _low_priority():
            _review_held(library, result, stopping, budget, clock)
    finally:
        held.release()
    return result


def _review_held(library, result, stopping, budget, clock):
    counts = result.details
    owed = write_audit.owed(library)
    counts["owed"] = len(owed)
    started = clock()

    def spent():
        return stopping() or clock() - started >= budget

    walk = shares.Walk(patient=True, stop=spent)
    for n, each in enumerate(owed):
        try:
            if spent():
                raise _Stopped()
            found, why = _review_one(each, walk, spent)
        except _Stopped:
            counts["left"] = len(owed) - n
            break
        counts[COUNTED[found.result]] += 1
        if found.result == write_audit.NOT_REACHED:
            if each.unreached:
                continue
            logger.info("Not reached (%s), left owed: %s", why, found.path)
        else:
            result.attempted += 1
            counts["reviewed"] += 1
            if found.result == write_audit.DAMAGED:
                logger.warning("Damaged since its write: %s: %s", found.path, why)
            else:
                logger.debug("Reviewed (%s): %s", write_audit.RESULTS[found.result], found.path)
        # What it changed: the reviews kept (one that could not be is said at WARNING, and its file stays owed).
        result.changed += write_audit.keep(library, [found], lambda: library_settings.read(library).audit_cap_gb)
    logger.info("The picture review of %s: %d owed; %d reviewed (%d whole, %d damaged, %d changed since their write); "
                "%d not reached, left owed; %d left for the next run.", library.name, counts["owed"], counts["reviewed"],
                counts["ok"], counts["damaged"], counts["changed_since"], counts["not_reached"], counts["left"])


def _review_one(owed, walk, spent):
    """(the REVIEW record of the file `owed` (write_audit.Owed) names, looked at through `walk` (the run's patient
    shares.Walk), why it is damaged or was not reached: None when neither)."""
    write = owed.write
    looked = time.time()
    stamp = walk.stamp_of(write.path)
    crc, why = None, shares.not_stamped(stamp)
    if why is None:
        as_written = store_photos.describes(*(write.after or (None, None)), stamp)
        try:
            if images.is_clip(write.path):
                why = _clip_damage(write, stamp, as_written, spent)
            else:
                crc, why = _photo_damage(write, owed.baseline, stamp, as_written)
        except _NotRead as e:
            return _record(write, looked, None, write_audit.NOT_REACHED, None), e.why
        outcome = write_audit.DAMAGED if why else write_audit.OK if as_written else write_audit.CHANGED
    else:
        stamp, outcome = None, write_audit.NOT_REACHED
    return _record(write, looked, stamp, outcome, crc), why


def _record(write, looked, stamp, outcome, crc):
    return write_audit.Record(time=looked, change_id=0, op=write_audit.REVIEW, path=write.path, after=stamp,
                              bytes=write_audit.NOT_SEEN,
                              picture=write_audit.NO_PICTURE if crc is None else write_audit.CHECKED,
                              picture_crc=crc, result=outcome)


def _left_out(write, read):
    """Why the file does not hold the bytes its write left (`read(at, length)` gives the file's), or None."""
    for at, _old, new in write.spans:
        if read(at, len(new)) != new:
            return "it does not hold the bytes its write left at byte %d" % at
    return None


def _photo_damage(write, baseline, stamp, as_written):
    """(its picture's CRC32 when it is a JPEG with a scan, why it is damaged or None). Raises _NotRead.

    With a `baseline` (Owed.baseline), its picture must be the baseline's, as its write left it or, changed since, when
    its picture is the length its newest write left; else, and with none, it is decoded. A first review of a file with
    no baseline cannot know what its picture was before: a decode does not see a few bytes flipped."""
    why, data = shares.read_whole(write.path, stamp)
    if data is None:
        raise _NotRead(why)
    layout = containers.read(io.BytesIO(data))
    crc = None
    if isinstance(layout, containers.Jpeg) and layout.image_offset is not None:
        crc = zlib.crc32(memoryview(data)[layout.image_offset:])
    if as_written:
        left_out = _left_out(write, lambda at, length: data[at:at + length])
        if left_out:
            return crc, left_out
    if baseline is not None:
        if as_written or (crc is not None and len(data) - layout.image_offset == _picture_length(write)):
            if crc == baseline.picture_crc:
                return crc, None
            return crc, "its picture is not the one %s read (CRC32 %s, its %08x)" % (
                "its last whole review" if baseline.op == write_audit.REVIEW else "its rewrite",
                "none" if crc is None else "%08x" % crc, baseline.picture_crc)
        logger.debug("Changed since its write, its picture not the length its write left: decoded: %s", write.path)
    try:
        picture = images.decoded(data, upright=True)
    except images.Unreadable as e:
        return crc, str(e)
    zeros = picture.info[images.ZERO_TAIL_INFO]
    picture.close()
    return crc, images.DAMAGE["zero-filled"] if images.incomplete(zeros) else None


def _picture_length(write):
    """The length of the picture (first scan to end) a JPEG's write left: its size after less where its picture starts
    in the header its record holds (the span at 0: a patch's runs to its first scan's header's end, a rewrite's to the
    scan), or None when its record holds no header (a write not seen). A photo's span is always a JPEG's header."""
    if write.after is None or not write.spans:
        return None
    header = write.spans[0][2]
    starts = containers.read(io.BytesIO(header)).image_offset
    return write.after[1] - (len(header) if starts is None else starts)


class _Pieces:
    """A clip read a piece at a time against its stamp (shares.read_span), as containers.read reads a handle."""

    def __init__(self, path, stamp):
        self.path, self.stamp, self.at = path, stamp, 0

    def seek(self, offset, whence=0):
        self.at = self.stamp[1] + offset if whence == 2 else offset
        return self.at

    def read(self, length):
        found = self.read_at(self.at, length)
        self.at += len(found)
        return found

    def read_at(self, at, length):
        try:
            return shares.read_span(self.path, at, max(0, min(length, self.stamp[1] - at)), self.stamp)
        except (OSError, Unavailable) as e:
            raise _NotRead(shares.why_not_read(self.path, e)) from e


def _clip_damage(write, stamp, as_written, spent):
    """Why the clip is damaged, or None: read through to its end a piece at a time (stopping between two: _Stopped),
    the bytes its write left there, its boxes walked whole. Raises _NotRead."""
    clip = _Pieces(write.path, stamp)
    at = 0
    while at < stamp[1]:
        if spent():
            raise _Stopped()
        piece = clip.read_at(at, shares.READ_PIECE)
        if not piece:
            raise _NotRead(shares.CHANGED)
        at += len(piece)
    if as_written:
        left_out = _left_out(write, clip.read_at)
        if left_out:
            return left_out
    layout = containers.read(clip)
    if isinstance(layout, containers.Unreadable):
        if layout.error is not None:
            raise _NotRead(shares.why_not_read(write.path, layout.error))
        return layout.reason
    if layout.tail is not None and not layout.tail.blank:
        return "its boxes stop at byte %d of %d (%s)" % (layout.tail.offset, stamp[1], layout.tail.reason)
    return None


@contextlib.contextmanager
def _low_priority():
    """This thread at Windows' background priority while it reviews (a user's save on another thread goes first)."""
    kernel = ctypes.windll.kernel32
    kernel.SetThreadPriority(kernel.GetCurrentThread(), _BACKGROUND_BEGIN)
    try:
        yield
    finally:
        kernel.SetThreadPriority(kernel.GetCurrentThread(), _BACKGROUND_END)
