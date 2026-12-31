"""A clip made H.264 and AAC in an MP4, beside the original: the one module that runs ffmpeg to WRITE a file (DECISIONS
2026-11-09, 'A CLIP IS CONVERTED ONLY WHEN THE OWNER CLICKS CONVERT'; tagpup.files.convertible says which clip needs it).

    temp = clip_convert.temp_of(clip_convert.target_of(source))
    clip_convert.claimed(temp)                                          # True: the temp is this conversion's
    made = clip_convert.convert(tools, source, temp, streams, stop=threading.Event(), carry=(layout, moov))
    problem = clip_convert.verified(tools, source, streams, temp, camera=(record, fields))   # None: the temp is the clip, whole

What it writes: the picture re-encoded to H.264 on the graphics card where it encodes (NVENC at constant quality 23,
GPU_VIDEO; owner, 2026-12-23), else, or when the card failed on it, on the processor at CRF 23 (ffmpeg's default
quality, the owner's choice: about half the size of the old formats), 4:2:0 so every browser decodes it; the sound to AAC at 160 kb/s, or copied when it is AAC
already (the 11 .mp4 clips of photo_index whose picture is MPEG-4 Part 2 carry AAC sound, counted 2026-11-09); the
container's own metadata (`-map_metadata 0`: its title), its creation time cleared, always
(`-metadata creation_time=`: every mvhd, tkhd and mdhd of the copy zero, measured on a dated .mov 2026-11-13).
ffmpeg is never given a date: a creation_time spelled without a `Z` is stored as UTC plus the zone's offset (#3001),
and a .wmv's ASF creation time is when its file was made, not its Date Taken (DECISIONS 2026-11-09, item 6). The
Date Taken the library reads is carried by the caller into the copy's XMP and its QuickTime headers in one journaled
patch, as a clip's date is saved (tagpup.services.convert; DECISIONS 2026-11-13, A CLIP'S DATE TAKEN IS WRITTEN INTO
ITS QUICKTIME HEADERS). And the index at the front, so the player starts before the whole file has come over a share:
ffmpeg's `+faststart` for a playable copy (tagpup.services.clip_makings, `carry` None); for the copy that replaces its
original (Convert, Make smaller: `carry`, the original's layout and moov), the original's camera, lens and location
boxes, which ffmpeg does not keep (#5708), carried into the moov tagpup.files.clip_carry lays, and that moov put at the
front by this module (_carried): ffmpeg then writes no `+faststart`, no `loci` (`-metadata location=`: the carried
(c)xyz is the location) and no chapters (`-map_chapters -1`: the carried chpl is). The clip's XMP is not carried by ffmpeg: its caller puts the original's packet whole into the temp before it
is verified (tagpup.services.convert, #2938), and its tags, title and kept name are written over it into the MP4
afterwards by the journaled write of a clip. No
caption is carried: none of the 2,833 clips of photo_index holds one (its Description blank in every row, counted
2026-11-12), and a clip's journaled write names none (fields.CLIP_WRITES). An MP4 made
so takes that XMP by a patch in place: it holds no XMP box, its moov before mdat, so the packet is appended at its end in a uuid box (tagpup.files.clip_patch, case 4; measured on a
generated clip of each old format, 2026-11-12).

The temp's writers, in order: ffmpeg; the carry's rewrite (_carried: the moov written after the ftyp and the media moved
after it, from its end backwards, CHUNK bytes a bounded call, `stop` and the deadline asked between chunks; cut short,
the temp is removed as ffmpeg's is, and a crash leaves a temp no record names, which the settle removes); then the
caller's field_values.packet_given (the XMP packet, appended after the media). It is flushed once, after the rewrite.

Where: a temp file beside the original, on its volume (`<stem>.mp4.tagpup-convert`, temp_of), never over it: a rename
puts it in place once verified, and nothing but the conversion that made it, or the settle of one cut short, removes it
(tagpup.services.file_changes, the scratch rule). The temp is the caller's once it made it, empty and exclusively
(claimed: one create that fails when a file is there, on any process or library), and ffmpeg writes over that claim
(`-y`) and nothing else: two conversions of one clip never write, or remove, one temp.

How it fails, each as a plain problem (a sentence naming no file: a file's name can hold a person's name), never an
exception, and every failure removes the temp it made: ffmpeg cannot read the clip, or stops with an error (its last line
logged, unnamed); it makes no progress for STALL seconds (a share that stopped answering: ffmpeg blocked in a read), or
passes the caller's deadline, or the caller asks it to stop (`stop`, an Event: Cancel, an update's drain): killed with
its tree through tagpup.core.processes. ffmpeg ends with this process however it ends (processes.end_with_this_process:
the server closed, or killed, mid-conversion), so no ffmpeg is left writing, and holding open, a temp no process owns:
the next conversion of the clip finds it, removes it and claims it again; one that ended before it joined (it refused the
clip at once) is said FAILED by its exit code. An exception through the watch (a second Ctrl+C) ends ffmpeg's tree and removes the temp before it goes on up: no ffmpeg is left writing a temp nothing owns. A temp it could not remove (the share gone meanwhile) is said in the problem, so
the caller keeps its record for the settle to remove it. room_for refuses before anything runs when the volume has not
room for the temp: ROOM times the original, a guess (a re-encode at CRF 23 is about half an old format's size; an MPEG-4
Part 2 clip is already small, and its H.264 may be larger), plus a margin.

What `verified` compares the copy's length with is the clip's own: the end of its last packet less its start
(length_of), not the length its header gives. The two differ in real clips: each of the 62 photo_index .wmv of MPEG-4 v2
picture and MP3 sound says in its ASF header a length about 2.02 s short of its packets (its play duration written
without its 2 s preroll; ffmpeg converts every packet, so its copy came out exactly that much longer and was refused
every run), and the 108 of WMV 8 picture say 0.47 to 3.59 s MORE than their packets hold (refused as well); 159 of the
522 old clips read so were more than 0.5 s off their header (counted read-only, 2026-11-12). By its packets' end the copy
of a real clip of each of the 9 kinds of old clip was within 0.17 s (measured on copies, 2026-11-12). The packets are read
whole, not from a seek near the end: ffprobe's seek in an ASF file found no packet at random, about one run in eight, on
the share and on a local copy alike, where the whole read gave one answer every time; the whole read is a second read
of the original, after ffmpeg's (on the share, 1.8 GB in about 4 minutes cold, 2 s once read).

On its disk before it is the caller's: ffmpeg does not flush what it wrote, so once it ended the temp is flushed
(_flushed: one fsync, bounded on a share); one its disk will not take is a problem like any other (NOT_FLUSHED), the
temp removed. The caller records the copy (its file id and size, `made`) only after convert and verified answered None,
so a record of it names bytes on the disk: after a power cut, the next start's settle finds the temp it names whole, and
may put it in place and delete the original by its file id alone, without reading it again (tagpup.services.convert).

Two at once share nothing but the folder: a second conversion of the same clip finds the temp claimed and is refused by
its caller before ffmpeg runs (tagpup.services.convert). Conversions take turns in this process (CONVERSIONS: each
ffmpeg uses every core), the library's Convert and a held clip's alike (tagpup.services.held_clips): one waits for its
turn, its `stop` heard while it waits, and its deadline counts from when its turn came.
"""
import logging
import os
import queue
import shutil
import subprocess
import threading
import time
from typing import Optional

from tagpup.core import processes
from tagpup.files import clip_carry, field_values, lock_owners, shares, video_frames
from tagpup.core.processes import unnamed

logger = logging.getLogger(__name__)

#: What a converted clip is named after its stem, and what its temp file adds to that name.
EXTENSION = ".mp4"
SUFFIX = ".tagpup-convert"

#: Conversions at once in this process, whoever asks: each ffmpeg uses every core.
CONVERSIONS = 1
_turns = threading.BoundedSemaphore(CONVERSIONS)
#: How often a conversion waiting for its turn asks its `stop`, in seconds.
TURN_POLL = 0.25

#: The picture on the graphics card, first (owner, 2026-12-23: "ffmpeg conversions should always use GPU"): decoded by
#: the card where it can (`-hwaccel cuda`; a codec it cannot decode is decoded by ffmpeg itself) and encoded by its
#: H.264 encoder (NVENC) at constant quality 23, its CRF's counterpart, 4:2:0 for every browser's decoder. NVENC and the
#: card's decoder are engines of their own beside the models' cores, a few hundred MB of the card's memory: no model is
#: loaded, so no turn of tagpup.ml.gpu is taken, and a conversion never waits behind Suggest or the indexer.
GPU_INPUT = ("-hwaccel", "cuda")
GPU_VIDEO = ("-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "23", "-b:v", "0",
             "-spatial-aq", "1", "-pix_fmt", "yuv420p")
#: The picture on the processor, the fallback where the card cannot encode (no NVIDIA card, its driver too old, or a
#: conversion on it that failed): H.264 at CRF 23, ffmpeg's default (owner, 2026-11-09).
VIDEO = ("-c:v", "libx264", "-crf", "23", "-preset", "medium", "-pix_fmt", "yuv420p")
#: Seconds the one look at whether this machine's card encodes (gpu_encodes) may take.
GPU_LOOK_SECONDS = 30
#: {ffmpeg's path: whether the card encodes with it}, looked at once a process (gpu_encodes).
_GPU = {}
_GPU_LOCK = threading.Lock()
#: The container's metadata carried: its title; its creation time cleared, every header's (the module).
METADATA = ("-map_metadata", "0", "-metadata", "creation_time=")
#: The sound, re-encoded; or copied when it is one of COPIED_AUDIO.
AUDIO = ("-c:a", "aac", "-b:a", "160k")
COPIED_AUDIO = frozenset({"aac"})

#: The picture and the sound a converted clip holds, as ffprobe names them (verified).
MADE_VIDEO, MADE_AUDIO = "h264", "aac"

#: How many times the original's size the volume must have free for the temp (a guess: see the module), and the margin.
ROOM = 1.5
SPARE_BYTES = 1024 * 1024 * 1024

#: Seconds with no progress after which ffmpeg is taken as stuck (a share that stopped answering) and killed. Not once
#: the whole length is converted: then ffmpeg moves the index to the front (+faststart), a pass over the whole file that
#: tells no progress, and only the deadline (deadline_for) bounds it.
STALL = 120
#: The deadline of a conversion (deadline_for): this many seconds, and a second for each READ_RATE bytes of the original.
DEADLINE_FLOOR = 600
READ_RATE = 1024 * 1024
#: How long a stopped or stuck ffmpeg is waited for once killed.
KILL_WAIT = 5
#: How long the temp of an ffmpeg that has ended is tried again while Windows still holds it for that ffmpeg, and how
#: often: one killed on the graphics card holds its files a moment after it is seen to end (every stop of a conversion
#: on NVENC, measured 2026-12-23), as its card's work is let go.
RELEASE_WAIT = 2
RELEASE_POLL = 0.05
#: Windows' error of a file another process holds open (ERROR_SHARING_VIOLATION).
SHARING_VIOLATION = 32
#: How far the temp's length may be from the original's, in seconds.
DURATION_SLACK = 0.5
#: Seconds a verification's ffprobe and poster may take, each.
VERIFY_SECONDS = 120

NO_LENGTH = "its length cannot be read, so its conversion could not be checked; nothing was converted"
STOPPED = "the conversion was stopped before it finished; the original is as it was"
STUCK = "ffmpeg made no progress for %d s (a share that stopped answering?) and was stopped; the original is as it was"
TOO_LONG = "the conversion passed its deadline and was stopped; the original is as it was"
FAILED = "ffmpeg could not convert it (%s); the original is as it was"
NOT_READ = "it could not be read (%s); the original is as it was"
NOT_STARTED = "ffmpeg could not be started (%s); the original is as it was"
NOT_FLUSHED = "its converted copy could not be written to its disk (%s); the original is as it was"
NOT_CARRIED = "its camera details could not be put into its converted copy (%s); the original is as it was"
NOT_ITS_CAMERA = "its converted copy does not hold the camera details the original holds (%s)"
#: The bytes the carry's rewrite moves in one bounded call, and the seconds one such call may take on a share.
CHUNK = 8 * 1024 * 1024
CHUNK_SECONDS = 60
#: Added to a problem (this module's, or convert's) when the copy could not be removed: a sentence of its own, after one
#: that claims no removal of the copy (#2884).
TEMP_LEFT = ". Its unfinished copy could not be removed just now (%s); it is removed when the change is settled."
NO_ROOM = ("there is not room for its converted copy on the drive it is made on: about {:,} MB needed, {:,} MB free "
           "(1 GB kept spare); nothing was converted")
ROOM_UNKNOWN = "how much room the drive its copy is made on has could not be read (%s); nothing was converted"


def target_of(source):
    """The path of the MP4 the clip at `source` is converted to: its stem with EXTENSION, in its folder."""
    return os.path.splitext(source)[0] + EXTENSION


def temp_of(target):
    """The temp file a conversion to `target` is written to, beside it (SUFFIX): what the scratch rule removes."""
    return target + SUFFIX


def room_for(beside, size):
    """None when the volume of the folder of `beside` (the clip itself, for a copy made beside it; the copy, for one made
    elsewhere: tagpup.services.clip_makings) has room for the converted copy of a clip of `size` bytes (ROOM times its
    size, SPARE_BYTES kept); else why not, a sentence. One bounded look (shares.bounded): a share asleep is said, not
    waited on."""
    folder = os.path.dirname(beside)
    state, free = shares.bounded(folder, lambda: shutil.disk_usage(folder).free, shares.LISTING_WAIT)
    if state != "ok":
        return ROOM_UNKNOWN % ("the share did not answer" if state == "away" else (free.strerror or free))
    needed = int(size * ROOM)
    if free >= needed + SPARE_BYTES:
        return None
    mb = 1024 * 1024
    return NO_ROOM.format(-(-needed // mb), free // mb)


def claimed(temp):
    """True when the temp file at `temp` was made now, empty, by this call (an exclusive create): the conversion's own from
    here on. False when a file is there already (another conversion's, or one cut short); else why it could not be made,
    a sentence (a share that did not answer: one bounded call, shares.bounded)."""
    def make():
        os.close(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    state, error = shares.bounded(os.path.dirname(temp), make, shares.LISTING_WAIT)
    if state == "ok":
        return True
    if state == "error" and isinstance(error, FileExistsError):
        return False
    return "its converted copy could not be begun (%s); nothing was converted" % (
        "the share did not answer" if state == "away" else (error.strerror or error))


def the_files(problem):
    """Is `problem`, convert's, the clip's own -- ffmpeg could not convert it (FAILED) -- which another conversion of the
    same file finds again? Every other is the moment's: room, a share, a deadline, a stop, a start that failed."""
    return problem.startswith(FAILED[:FAILED.index("%")])


def deadline_for(size):
    """The time.monotonic() a conversion of a clip of `size` bytes is stopped at, whatever its progress: DEADLINE_FLOOR
    and a second for each READ_RATE bytes (a 10 GB clip, about three hours)."""
    return time.monotonic() + DEADLINE_FLOOR + size / READ_RATE


def gpu_encodes(tools):
    """Does this machine's graphics card encode H.264 through `tools.ffmpeg` (NVENC)? One look a process, a tenth of a
    second of black encoded to nothing, kept: False where ffmpeg has no NVENC, there is no NVIDIA card, its driver is too
    old, or the look fails or passes GPU_LOOK_SECONDS."""
    with _GPU_LOCK:
        if tools.ffmpeg not in _GPU:
            try:
                looked = processes.run([tools.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                                        "color=c=black:s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       timeout=GPU_LOOK_SECONDS)
                _GPU[tools.ffmpeg] = looked.returncode == 0
            except (OSError, subprocess.SubprocessError):
                _GPU[tools.ffmpeg] = False
            logger.info("Clips are converted on the %s", "graphics card (NVENC)" if _GPU[tools.ffmpeg] else
                        "processor: this machine's card does not encode H.264 through ffmpeg")
        return _GPU[tools.ffmpeg]


def arguments(tools, reading, source, temp, audio, gpu=False, carry=False):
    """ffmpeg's arguments to convert `source`, read with the options `reading` (video_frames.reading_of), into `temp`
    (claimed: written over), whose sound is of codec `audio` (None: none): on the graphics card when `gpu` (GPU_INPUT, GPU_VIDEO), else on the processor (VIDEO). `carry`: the original's
    boxes are carried (the module): no +faststart, no location and no chapters of ffmpeg's."""
    sound = ("-c:a", "copy") if audio in COPIED_AUDIO else AUDIO
    return ([tools.ffmpeg, "-hide_banner", "-nostdin", "-nostats", "-v", "error", "-y"]
            + list(GPU_INPUT if gpu else ()) + list(reading) + ["-i", source,
             "-map", "0:V:0", "-map", "0:a:0?", "-sn", "-dn"] + list(GPU_VIDEO if gpu else VIDEO) + list(sound)
            + list(METADATA)
            + (["-metadata", "location=", "-map_chapters", "-1"] if carry else ["-movflags", "+faststart"])
            + ["-progress", "pipe:1", "-f", "mp4", temp])


def convert(tools, source, temp, streams, stop=None, deadline=None, stall=STALL, carry=None):
    """Convert the clip at `source` into `temp` (see the module). `streams` is video_frames.streams of the source, read
    by the caller (its sound decides copy or re-encode; its duration tells when ffmpeg is at the end). `stop` an Event asked between progress lines; `deadline` a
    time.monotonic() after which it is stopped. `temp` is claimed by the caller (claimed). `carry`: (the original's
    containers.Video, its moov's bytes) whose camera boxes the copy carries (the module, _carried); None for a playable
    copy, which carries none. Returns None when ffmpeg finished
    and the temp is on its disk (_flushed) to verify, else the problem,
    the temp removed (or TEMP_LEFT said)."""
    waited = time.monotonic()
    while not _turns.acquire(timeout=TURN_POLL):
        if stop is not None and stop.is_set():
            return STOPPED + (removed(temp) or "")
    try:
        if deadline is not None:
            deadline += time.monotonic() - waited
        problem = _converted(tools, source, temp, streams, stop, deadline, stall, carry is not None)
        if problem is None and carry is not None:
            problem = _carried(temp, carry, stop, deadline)
        if problem is None:
            problem = _flushed(temp)
            if problem:
                problem += removed(temp) or ""
        return problem
    finally:
        _turns.release()


def _converted(tools, source, temp, streams, stop, deadline, stall, carry):
    """convert, once its turn came: on the graphics card where it encodes (gpu_encodes), and once more on the processor
    when ffmpeg failed there (FAILED: a picture the card's encoder refuses, its sessions all taken), the temp claimed again
    first (claimed: the failure removed it; one another conversion took meanwhile is not written over). A source that
    cannot be read now (video_frames.reading_of) starts no ffmpeg: NOT_READ, the moment's."""
    reading, unread = video_frames.reading_of(source)
    if unread:
        return NOT_READ % unread[0] + (removed(temp) or "")
    if not gpu_encodes(tools):
        return _encoded(tools, reading, source, temp, streams, stop, deadline, stall, False, carry)
    problem = _encoded(tools, reading, source, temp, streams, stop, deadline, stall, True, carry)
    if problem is None or not the_files(problem) or claimed(temp) is not True:
        return problem
    logger.info("A clip the graphics card could not convert is converted on the processor")
    return _encoded(tools, reading, source, temp, streams, stop, deadline, stall, False, carry)


def _encoded(tools, reading, source, temp, streams, stop, deadline, stall, gpu, carry):
    """One ffmpeg of convert, on the card when `gpu`, its arguments carrying when `carry`."""
    args = arguments(tools, reading, source, temp, streams.audio, gpu, carry)
    try:
        child = processes.start(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as problem:
        return NOT_STARTED % (problem.strerror or problem)
    lines, said = queue.Queue(), []
    readers = [threading.Thread(target=_lines, args=(child.stdout, lines), daemon=True),
               threading.Thread(target=_lines, args=(child.stderr, said), daemon=True)]
    for reader in readers:
        reader.start()
    try:
        try:
            processes.end_with_this_process(child.pid)
        except OSError:
            # Windows puts no ended process in a job: an ffmpeg that refused the clip at once, ended before it joined.
            # Its exit is read as any other's (FAILED); one still running that cannot join is not converted.
            if child.poll() is None:
                raise
        return _watched(child, readers, lines, said, source, temp, streams, stop, deadline, stall)
    except BaseException:
        _end(child)
        removed(temp)
        raise
    finally:
        for reader in readers:
            reader.join(KILL_WAIT)
        for pipe in (child.stdout, child.stderr):
            pipe.close()


def _watched(child, readers, lines, said, source, temp, streams, stop, deadline, stall):
    """convert's watch of its ffmpeg `child` to its end: None, or the problem (the temp removed or TEMP_LEFT said). The
    caller closes the child's pipes once its readers ended."""
    problem, last, ending = None, time.monotonic(), False
    while True:
        try:
            line = lines.get(timeout=0.25)
        except queue.Empty:
            line = ""
        now = time.monotonic()
        if line is None:
            break
        if line.startswith("out_time_us=") or line.startswith("progress="):
            last = now
            try:
                done = max(0.0, int(line.split("=", 1)[1]) / 1e6) if line.startswith("out_time_us=") else None
            except ValueError:
                done = None
            if done is not None:
                ending = ending or (streams.duration is not None and done >= streams.duration - DURATION_SLACK)
        if stop is not None and stop.is_set():
            problem = STOPPED
        elif deadline is not None and now > deadline:
            problem = TOO_LONG
        elif now - last > stall and not ending:
            problem = STUCK % stall
        if problem:
            _end(child)
            break
    if problem is None:
        try:
            child.wait(timeout=KILL_WAIT)
        except subprocess.TimeoutExpired:
            _end(child)
            problem = TOO_LONG
    if problem is None and child.returncode != 0:
        for reader in readers:
            reader.join(KILL_WAIT)
        last_said = [text for text in said if text and text.strip()]
        logger.info("ffmpeg could not convert a clip: %s", unnamed(last_said[-1], [source, temp]) if last_said else
                    "it said nothing")
        problem = FAILED % ("exit code %s" % child.returncode)
    if problem:
        return problem + (removed(temp) or "")
    return None


def _carried(temp, carry, stop, deadline):
    """None once the temp at `temp`, as ffmpeg left it (ftyp, its media, its moov last), holds the moov clip_carry lays of
    it and `carry` (the original's layout and moov bytes) after its ftyp, its media moved after that moov; else the
    problem, the temp removed (or TEMP_LEFT said). The media moves from its end backwards, CHUNK bytes a call bounded by
    CHUNK_SECONDS (shares.bounded), `stop` and the deadline asked between chunks: no byte is written over before it is
    read, since every chunk moves on, past where it was."""
    folder = os.path.dirname(temp)

    def call(work, seconds=CHUNK_SECONDS):
        state, answer = shares.bounded(folder, work, seconds, waited_behind=False)
        if state == "ok":
            return None, answer
        return NOT_CARRIED % ("the share did not answer" if state == "away" else (answer.strerror or answer)), None

    why, handle = call(lambda: open(temp, "r+b"))
    if why:
        return why + (removed(temp) or "")
    try:
        why, laid = call(lambda: _laid(handle, carry))
        if not why and isinstance(laid, str):
            why = NOT_CARRIED % laid
        at = laid.media[1] if not why else None
        while not why and at > laid.media[0]:
            if stop is not None and stop.is_set():
                why = STOPPED
            elif deadline is not None and time.monotonic() > deadline:
                why = TOO_LONG
            else:
                count = min(CHUNK, at - laid.media[0])
                at -= count
                why = call(lambda at=at, count=count: _moved_on(handle, at, count, laid.shift))[0]
        if not why:
            why = call(lambda: _moved_on(handle, None, laid.moov, laid.start))[0]
    finally:
        closed = call(handle.close)[0]
    why = why or closed
    return why + (removed(temp) or "") if why else None


def _laid(handle, carry):
    """clip_carry's Carried of the temp open in `handle` (read by clip_carry.held, as the original was) and `carry`; a
    sentence when the temp is not laid out as ffmpeg lays one."""
    layout, moov = clip_carry.held(handle)
    if moov is None:
        return "its copy holds no moov"
    try:
        return clip_carry.carried(carry[0], carry[1], layout, moov)
    except ValueError as problem:
        return str(problem)


def _moved_on(handle, at, count, shift):
    """The `count` bytes of the file open in `handle` at `at` written `shift` bytes on; with `at` None, `count` (bytes)
    written at `shift`."""
    if at is None:
        handle.seek(shift)
        handle.write(count)
        return
    handle.seek(at)
    data = handle.read(count)
    if len(data) != count:
        raise OSError("its copy ended before its media did")
    handle.seek(at + shift)
    handle.write(data)


def _flushed(temp):
    """None once what ffmpeg wrote to the temp at `temp` is on its disk (os.fsync: ffmpeg flushes nothing, and a power cut
    would leave a temp of the recorded name, file id and length holding short or zeroed bytes); else NOT_FLUSHED. One
    bounded call (shares.bounded), not the share's look the next waits behind: its time is the file's size, so its bound is
    VERIFY_SECONDS and a second for each READ_RATE bytes, as the other looks at the copy are (a 1.8 GB clip is not refused
    for taking longer to reach a share's disk than a small one)."""
    def flush():
        with open(temp, "r+b") as handle:
            os.fsync(handle.fileno())
    stamp = shares.stamp_of(temp)
    if not isinstance(stamp, tuple):
        return NOT_FLUSHED % "the share did not answer"
    wait = VERIFY_SECONDS + stamp[1] / READ_RATE
    state, error = shares.bounded(os.path.dirname(temp), flush, wait, waited_behind=False)
    if state == "ok":
        return None
    return NOT_FLUSHED % ("the share did not answer" if state == "away" else (error.strerror or error))


def _lines(stream, into):
    """Every line of `stream`, decoded, put into `into` (a Queue, or a list kept to its last lines); a Queue is told
    None at the end."""
    try:
        for raw in iter(stream.readline, b""):
            text = raw.decode("utf-8", "replace").strip()
            if isinstance(into, list):
                into.append(text)
                del into[:-20]
            else:
                into.put(text)
    except (OSError, ValueError):
        pass
    finally:
        if not isinstance(into, list):
            into.put(None)


def _end(child):
    """ffmpeg and its tree ended, or as near as the system lets it; never an exception."""
    try:
        processes.kill_tree(child.pid)
    except Exception as problem:
        logger.warning("Ending ffmpeg's tree failed: %s", problem)
    try:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=KILL_WAIT)
    except Exception as problem:
        logger.warning("A stopped ffmpeg has not ended: %s", problem)


def removed(temp):
    """None when the temp file at `temp` is gone (removed now, or never made); else TEMP_LEFT, why it is still there.
    Only a conversion's own temp is passed here: never a listing's find, never the original. A "not found" is a temp gone
    only while its share answers (shares.bounded): of a share asleep it is "the share did not answer"; of a temp another
    program holds open (a scanner given the new file) for RELEASE_WAIT, who holds it (lock_owners.explain)."""
    def remove():
        until = time.monotonic() + RELEASE_WAIT
        while True:
            try:
                os.remove(temp)
                return
            except PermissionError as problem:
                if getattr(problem, "winerror", None) != SHARING_VIOLATION or time.monotonic() > until:
                    raise
            time.sleep(RELEASE_POLL)
    state, error = shares.bounded(os.path.dirname(temp), remove, shares.LISTING_WAIT)
    if state == "ok" or isinstance(error, FileNotFoundError):
        return None
    if state == "away":
        why = "the share did not answer"
    else:
        why = lock_owners.explain(error, temp, error.strerror or str(error))
    logger.warning("A conversion's unfinished copy could not be removed: %s", why)
    return TEMP_LEFT % why


def length_of(tools, path):
    """The length in seconds of the clip at `path` as its packets give it: the end of its last packet (its time and its
    own length) less the clip's start, by one ffprobe reading it whole (the module: not its header's length), within
    VERIFY_SECONDS and a second for each READ_RATE bytes. None when it cannot be read."""
    stamp = shares.stamp_of(path)
    if not isinstance(stamp, tuple):
        return None
    reading, unread = video_frames.reading_of(path)
    if unread:
        return None
    try:
        done = processes.run([tools.ffprobe, "-v", "error"] + reading + ["-show_entries",
                              "packet=pts_time,dts_time,duration_time:format=start_time", "-of", "compact=p=0", path],
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=VERIFY_SECONDS + stamp[1] / READ_RATE)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    ends, start = [], 0.0
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        said = dict(part.split("=", 1) for part in line.split("|") if "=" in part)
        try:
            if "start_time" in said:
                start = float(said["start_time"])
                continue
            at = said.get("pts_time") if said.get("pts_time") != "N/A" else said.get("dts_time")
            if at is not None and at != "N/A":
                ends.append(float(at) + (float(said["duration_time"]) if said.get("duration_time", "N/A") != "N/A" else 0))
        except ValueError:
            continue
    return max(ends) - start if ends else None


def verified(tools, path, source, temp, stop=None, camera=None):
    """None when the file at `temp` is the clip at `path` whose streams are `source` (video_frames.Streams of it), made
    whole: its picture H.264 and its sound AAC (or none, when the original has none), its length within DURATION_SLACK of
    the original's as its packets give it (length_of), and a picture of it decodes. Else why not, a sentence; the temp is
    the caller's to remove. `stop`, an Event: its ffprobe and its picture are ended by it (video_frames), and it is asked
    before the read of the length, which only its own deadline bounds. `camera`: (the original's camera record,
    field_values.camera_held, and the operation's Fields, which reads the temp's, field_values.camera_given): the temp's
    must equal it field for field; None for a copy that carries none. Raises field_values.NotAnswered when the temp's
    share does not answer the read of its camera: the caller's away, as every other of its operation. The camera is all
    it compares: the clip reader's five other fields, its three QuickTime header dates (fields.CLIP_HEADER_DATES) and its
    QuickTime:Title, which ffmpeg rewrites on purpose, and its Windows category (fields.CLIP_CATEGORY), which ffmpeg does
    not carry, are read back after the carry (services.convert._short_of), and an old format, of which nothing is read
    (1 .mpeg live, 2026-12-30), is given no record (None), since nothing read is no field lost: widen neither."""
    made = video_frames.streams(tools, temp, VERIFY_SECONDS, stop=stop)
    if made.problem:
        return "its converted copy could not be read back (%s)" % made.problem
    if made.video != MADE_VIDEO or made.audio != (MADE_AUDIO if source.audio else None):
        return "its converted copy holds %s and %s, not %s and %s" % (made.video, made.audio, MADE_VIDEO,
                                                                       MADE_AUDIO if source.audio else "no sound")
    if camera is not None:
        record, reader = camera
        try:
            given = field_values.camera_given(reader, temp)
        except field_values.NotAnswered:
            raise
        except field_values.Unreadable as problem:
            return "its converted copy's camera details could not be read back (%s)" % problem
        differ = [field for field in record if given.get(field, []) != record[field]]
        if differ:
            return NOT_ITS_CAMERA % ", ".join(differ)
    if stop is not None and stop.is_set():
        return STOPPED
    length = length_of(tools, path)
    if length is None or made.duration is None or abs(made.duration - length) > DURATION_SLACK:
        return "its converted copy is %s s long and the original %s s" % (_seconds(made.duration), _seconds(length))
    shown = video_frames.frames(tools, temp, 1, seconds=VERIFY_SECONDS, stop=stop)
    if not shown.pictures:
        return "no picture of its converted copy decodes (%s)" % shown.problem
    return None


def _seconds(value: Optional[float]):
    return "an unknown number of" if value is None else "%.2f" % value
