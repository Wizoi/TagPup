"""Pictures out of a video file: `count` equally spaced frames, or one poster, decoded by ffmpeg on the CPU.

What Suggest's vectors and, later, the faces of a video are made from (DECISIONS 2026-11-02, "VIDEO IS MEDIA TAGPUP
MANAGES" 9 and 10, "THE OWNERS' PLANS" 5): five frames at equal spacing, never the whole stream. Each frame is one ffmpeg
run that seeks in the file before it decodes (`-ss` before `-i`), so a ten-gigabyte video on a share costs five short
reads, not a read of the whole file.

    tools = tagpup.config.locate_ffmpeg()          # which ffmpeg the machine has (found: a prerequisite)
    found = video_frames.frames(tools, path, 5)    # Frames(pictures=(jpeg bytes, ...), problem=None)
    found = video_frames.poster(tools, path)       # one picture: the sharpest of five moments that is not dark
    found = video_frames.streams(tools, path)      # Streams(video="h264", audio="aac", problem=None): what it holds

A frame is JPEG bytes, upright (ffmpeg applies a video's rotation matrix before any filter of ours: it autorotates by
default), its pixels made square (a DV or MPEG-2 video stores 720 wide for 4:3 and 16:9 alike), its longer side at most
`max_side`. Frame i of n is taken at (2i + 1) / 2n of the time from the first frame to the start of the last (the
duration less one frame, by the stream's frame rate): the middle of each n-th, so neither a black first frame nor a
moment after the last frame, where an exact seek decodes nothing (a clip of half a second, five frames asked). A video
with no duration (a raw stream) gives one frame, its first, read without a seek (ffmpeg cannot seek in one): there is
nothing to space them by, and decoding the whole stream to count its frames is the read this module exists to avoid.

How it fails, each as a plain `problem` and no picture (and `whose`: THE_FILE's, which another call would find
again, or THE_MOMENT's, which it might not; this module is the one place that says which), never an exception: the file not there, unreadable, or on a share that does not answer (one bounded look first,
tagpup.files.shares.stamp_of: a share asleep holds no ffmpeg); a file ffmpeg cannot read as a video (not a video, or cut
short before its index); ffmpeg past the call's deadline, `seconds` for the whole call (killed with its tree through
tagpup.core.processes, so a run blocked on a share that stopped answering half way ends too); the caller's `stop`, an
Event, set (a held clip let go: tagpup.files.holding.released), killed the same way within a quarter of a second
(STOPPED, the moment's). A file cut short after its
index gives the frames before the cut and no problem: fewer pictures than asked. Two calls at once share nothing: each
starts processes of its own. A problem names no file: a file's name can hold a person's name. ffmpeg itself is found:
it is a prerequisite of every process that asks (tagpup.config.ffmpeg_problem), and the one caller, thumbs.poster, is
reached only through a check that it is there (tagpup.services.thumbnails).

`reading_of` makes the options every run of ffprobe and ffmpeg over a video reads it with, here and in
tagpup.files.clip_convert. The input is read through the file protocol only (PROTOCOLS), and by one of the readers of the
library's video endings only (READERS), never by any other ffmpeg would guess from its bytes: a manifest or a list of
files, whatever its name, is not a video, and none of those readers opens another file a file names (a MOV's outside
references are off unless asked for). The readers are what bound that: on Windows the file protocol opens a UNC path too.
A file whose first bytes say it is a MOV or MP4 (containers.format_of; every held clip, which is taken only when they do,
gather_import) is read by that reader alone (`-f mov`). The look at those bytes is one bounded read (shares.read_span),
failing as the first look does: a file replaced between the two cannot be read, that moment.

`streams` is the one ffprobe read of what a clip holds, its picture's and its sound's codec names (what a browser needs
to play it is tagpup.files.convertible's to say) and its length (what a conversion is checked by, tagpup.files.
clip_convert): one ffprobe run, bounded as the frames are, failing as they do.

`poster` is the picture a clip is shown by (owner, 2026-12-11: the middle frame alone was often a blurred or dark
moment): the frames of CANDIDATES moments, taken as `frames` takes them and asked from the middle outward, and of them
the sharpest (the variance of its Laplacian, by Pillow) among those not darker than DARK, or the brightest when every
one is. The deadline passing, or a share going away, after one frame was had ends the asking and keeps the best of what
was had: a poster from a slow share is its middle frame at the least, as it was before.
"""
import io
import json
import logging
import subprocess
import time
from fractions import Fraction
from typing import NamedTuple, Optional, Tuple

from PIL import Image, ImageFilter, ImageStat

from tagpup.core import processes
from tagpup.core.result import Unavailable
from tagpup.files import containers, shares
from tagpup.core.processes import unnamed

logger = logging.getLogger(__name__)

#: The longer side of a frame, at most, in pixels.
MAX_SIDE = 1024

#: Seconds one call may take, every ffmpeg run of it together.
DEFAULT_SECONDS = 120

#: Seconds a killed ffmpeg is waited for, once killed; one blocked in a read of a share may outlive it.
KILL_WAIT = 5

#: JPEG quality ffmpeg encodes a frame at (2 best, 31 worst).
QUALITY = "3"

#: What a run may read its input through.
PROTOCOLS = ("-protocol_whitelist", "file")

#: The ffmpeg readers a run may read its input by, those of images.VIDEO_TYPES' endings: mov (.mp4 .m4v .mov), asf (.wmv),
#: avi (.avi), and for .mpg .mpeg .mod an MPEG program stream (mpeg), a transport stream (mpegts) or bare MPEG video
#: (mpegvideo).
READERS = ("-format_whitelist", "mov,asf,avi,mpeg,mpegts,mpegvideo")

#: Moments a poster is chosen from: the middle of each fifth of the video, as Suggest's five frames are.
CANDIDATES = 5

#: Mean brightness (0 to 255) below which a frame is too dark to be a poster while a brighter one is there.
DARK = 48

#: The Laplacian a frame's sharpness is the variance of; offset so its negative half is kept.
_LAPLACIAN = ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128)

NOT_THERE = "The video is not there."
CANNOT_READ = "The video cannot be read (permissions, or another program has it locked)."
SHARE_AWAY = "The share the video is on did not answer."
NOT_A_VIDEO = "ffmpeg cannot read this file as a video."
NO_FRAME = "ffmpeg decoded no frame of this video."
TOO_LONG = "ffmpeg took longer than %g s and was stopped."
STOPPED = "ffmpeg was stopped: the video was let go."
#: How often a run given a `stop` asks it, in seconds.
STOP_POLL = 0.25


#: A problem that is the file's as it is: another call finds it again until the file changes.
THE_FILE = "file"

#: A problem that is the moment's (a share away, ffmpeg not started, the deadline passed): a later call may succeed.
THE_MOMENT = "moment"

#: The deadline passed: the moment's, and told apart because a longer deadline is the remedy.
TOO_SLOW = "too slow"


class Frames(NamedTuple):
    """The pictures (JPEG bytes, in the video's order) and, when there are none, why (`problem`) and whose it is
    (`whose`: THE_FILE, THE_MOMENT or TOO_SLOW; None when there is no problem)."""
    pictures: Tuple[bytes, ...]
    problem: Optional[str]
    whose: Optional[str] = None


class Streams(NamedTuple):
    """What a video holds, by ffprobe's codec names: its first picture stream's (`video`; a cover picture is not one)
    and its first sound stream's (`audio`, None when it has none), and its length in seconds as its container gives it
    (`duration`, None when it gives none); when they could not be read, None and None and why (`problem`) and whose it
    is (`whose`), as Frames says them."""
    video: Optional[str]
    audio: Optional[str]
    problem: Optional[str]
    whose: Optional[str] = None
    duration: Optional[float] = None


def _refused(problem, whose=THE_MOMENT):
    return Frames((), problem, whose)


def reading_of(path):
    """(the options a run of ffprobe or ffmpeg reads the video at `path` with, to go before its input, None), or (None,
    (sentence, whose)) when it cannot be read just now or is not there, by one bounded look (shares.stamp_of: a share asleep holds no ffmpeg) and one bounded read of
    its first bytes."""
    stamp = shares.stamp_of(path)
    if stamp is None:
        return None, (NOT_THERE, THE_MOMENT)
    if stamp is shares.UNANSWERED:
        return None, (SHARE_AWAY, THE_MOMENT)
    if stamp is shares.CANNOT_READ:
        return None, (CANNOT_READ, THE_MOMENT)
    try:
        start = shares.read_span(path, 0, containers.HEAD, stamp)
    except Unavailable:
        return None, (SHARE_AWAY, THE_MOMENT)
    except OSError:
        return None, (CANNOT_READ, THE_MOMENT)
    return list(PROTOCOLS + READERS) + (["-f", "mov"] if containers.format_of(start) == "clip" else []), None


def frames(tools, path, count, max_side=MAX_SIDE, seconds=DEFAULT_SECONDS, stop=None):
    """`count` frames of the video at `path`, equally spaced (see the module); `tools` is what
    tagpup.config.locate_ffmpeg answered, with no problem; `stop`, an Event that ends it (STOPPED)."""
    count = max(1, int(count))
    return _taken(tools, path, range(count), count, max_side, seconds, keep_had=False, stop=stop)


def poster(tools, path, max_side=MAX_SIDE, seconds=DEFAULT_SECONDS, stop=None):
    """The frame the video at `path` is shown by (see the module): Frames with one picture, or the problem."""
    middle = (CANDIDATES - 1) / 2
    found = _taken(tools, path, sorted(range(CANDIDATES), key=lambda i: abs(i - middle)), CANDIDATES, max_side, seconds,
                   keep_had=True, stop=stop)
    return Frames((_best(found.pictures),), None) if found.pictures else found


def _taken(tools, path, which, count, max_side, seconds, keep_had, stop=None):
    """Frames `which` (in that order) of `count` taken at the middle of each n-th of the video, or its first frame
    unsought when it has no duration; with `keep_had`, a problem after a frame was had ends the asking and keeps what
    was had, else it is the answer."""
    reading, problem = reading_of(path)
    if problem:
        return _refused(*problem)
    deadline = time.monotonic() + seconds
    span, problem = _span(tools.ffprobe, reading, path, deadline, seconds, stop)
    if problem:
        return _refused(*problem)
    pictures = []
    for at in [None] if span is None else [span * (2 * i + 1) / (2 * count) for i in which]:
        picture, problem = _picture(tools.ffmpeg, reading, path, at, max_side, deadline, seconds, stop)
        if problem:
            if keep_had and pictures and problem[0] != STOPPED:
                break
            return _refused(*problem)
        if picture:
            pictures.append(picture)
    if not pictures:
        return _refused(NO_FRAME, THE_FILE)
    return Frames(tuple(pictures), None)


def _best(pictures):
    """Of `pictures` (JPEG bytes, the first the most wanted on a tie), the sharpest of those not darker than DARK, or
    the brightest when every one is."""
    looked = [(_looks(picture), -order, picture) for order, picture in enumerate(pictures)]
    lit = [one for one in looked if one[0][0] >= DARK]
    if lit:
        return max(lit, key=lambda one: (one[0][1], one[1]))[2]
    return max(looked, key=lambda one: (one[0][0], one[1]))[2]


def _looks(picture):
    """(mean brightness, 0 to 255; sharpness: the variance of its Laplacian) of a frame ffmpeg's own JPEG encoder
    made, with exit status 0: Pillow reads it."""
    with Image.open(io.BytesIO(picture)) as image:
        grey = image.convert("L")
    return ImageStat.Stat(grey).mean[0], ImageStat.Stat(grey.filter(_LAPLACIAN)).var[0]


def streams(tools, path, seconds=DEFAULT_SECONDS, stop=None):
    """Streams of the video at `path`: its picture's and its sound's codec names, by one ffprobe run within `seconds`
    (`stop`, an Event that ends it: STOPPED); `tools` is what tagpup.config.locate_ffmpeg answered, with no problem. A
    file with no picture stream is NOT_A_VIDEO, the file's."""
    reading, problem = reading_of(path)
    if problem:
        return Streams(None, None, *problem)
    done, problem = _run([tools.ffprobe, "-v", "error"] + reading + ["-show_entries",
                          "stream=codec_type,codec_name:stream_disposition=attached_pic:format=duration", "-of", "json",
                          path],
                         time.monotonic() + seconds, seconds, stop)
    if problem:
        return Streams(None, None, *problem)
    code, out, err = done
    try:
        said = json.loads(out.decode("utf-8", "replace")) if code == 0 else {}
    except ValueError:
        said = {}
    found = said.get("streams") or []
    picture = [s.get("codec_name") for s in found
               if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")]
    if not picture or not picture[0]:
        _log("ffprobe", err, path)
        return Streams(None, None, NOT_A_VIDEO, THE_FILE)
    sound = [s.get("codec_name") for s in found if s.get("codec_type") == "audio"]
    try:
        length = float((said.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        length = None
    return Streams(picture[0], sound[0] if sound else None, None, duration=length if length and length > 0 else None)


def _rate(said):
    """Frames a second, from ffprobe's "30000/1001"; 0 when it says none ("0/0", or nothing)."""
    try:
        return float(Fraction(str(said)))
    except (ValueError, ZeroDivisionError):
        return 0.0


def _span(ffprobe, reading, path, deadline, seconds, stop=None):
    """(seconds from the first frame of the video's first picture stream to the start of its last, or None when it
    has no duration; problem: (sentence, whose) or None)."""
    done, problem = _run([ffprobe, "-v", "error"] + reading + ["-select_streams", "V:0",
                          "-show_entries", "stream=codec_type,duration,r_frame_rate:format=duration", "-of", "json",
                          path],
                         deadline, seconds, stop)
    if problem:
        return None, problem
    code, out, err = done
    try:
        said = json.loads(out.decode("utf-8", "replace")) if code == 0 else {}
    except ValueError:
        said = {}
    streams = said.get("streams") or []
    if not streams:
        _log("ffprobe", err, path)
        return None, (NOT_A_VIDEO, THE_FILE)
    for value in (streams[0].get("duration"), (said.get("format") or {}).get("duration")):
        try:
            found = float(value)
        except (TypeError, ValueError):
            continue
        if found > 0:
            rate = _rate(streams[0].get("r_frame_rate"))
            frame = 1 / rate if rate > 0 else 0
            return (found - frame if found > frame else found), None
    return None, None


def _picture(ffmpeg, reading, path, at, max_side, deadline, seconds, stop=None):
    """(JPEG bytes of the frame at `at` seconds -- the first frame, unsought, when None -- b"" when none decodes
    there; problem)."""
    bound = "scale='min(%d,iw)':'min(%d,ih)':force_original_aspect_ratio=decrease" % (max_side, max_side)
    seek = [] if at is None else ["-ss", "%.3f" % at]
    done, problem = _run([ffmpeg, "-hide_banner", "-nostdin", "-v", "error"] + seek + reading + ["-i", path,
                          "-map", "0:V:0", "-frames:v", "1", "-an", "-sn", "-dn",
                          "-vf", "scale='iw*sar':'ih',setsar=1," + bound,
                          "-c:v", "mjpeg", "-q:v", QUALITY, "-f", "image2pipe", "pipe:1"],
                         deadline, seconds, stop)
    if problem:
        return b"", problem
    code, out, err = done
    if code != 0:
        _log("ffmpeg", err, path)
        return b"", None
    return out, None


def _run(args, deadline, seconds, stop=None):
    """((exit code, stdout, stderr), None), or (None, (sentence, whose)): `args` run with whatever is left before
    `deadline`, both pipes drained together, killed with its tree when the time is up or `stop` is set (asked every
    STOP_POLL seconds)."""
    left = deadline - time.monotonic()
    if left <= 0:
        return None, (TOO_LONG % seconds, TOO_SLOW)
    if stop is not None and stop.is_set():
        return None, (STOPPED, THE_MOMENT)
    try:
        child = processes.start(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as problem:
        return None, ("ffmpeg could not be started: %s." % (problem.strerror or problem), THE_MOMENT)
    try:
        while True:
            try:
                out, err = child.communicate(timeout=left if stop is None else min(STOP_POLL, max(0.0, left)))
                break
            except subprocess.TimeoutExpired:
                left = deadline - time.monotonic()
                if stop is None or left <= 0:
                    raise
                if stop.is_set():
                    _end(child, args)
                    return None, (STOPPED, THE_MOMENT)
    except subprocess.TimeoutExpired:
        _end(child, args)
        return None, (TOO_LONG % seconds, TOO_SLOW)
    except BaseException as problem:
        _end(child, args)
        if not isinstance(problem, Exception):
            raise
        logger.warning("Waiting for %s failed: %s", args[0], problem)
        return None, ("ffmpeg could not be run to the end: %s." % (problem,), THE_MOMENT)
    return (child.returncode, out, err), None


def _end(child, args):
    """`child` and its tree ended, or as near as the system lets it; never an exception."""
    try:
        processes.kill_tree(child.pid)
    except Exception as problem:
        logger.warning("Ending the tree of %s failed: %s", args[0], problem)
    try:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=KILL_WAIT)
    except subprocess.TimeoutExpired:
        logger.warning("A killed %s has not ended after %s s; it is left to end when the system lets it.",
                       args[0], KILL_WAIT)
    except Exception as problem:
        logger.warning("Ending %s failed: %s", args[0], problem)


def _log(program, err, path):
    said = [line for line in err.decode("utf-8", "replace").splitlines() if line.strip()]
    logger.info("%s could not read a video: %s", program, unnamed(said[-1], [path]) if said else "it said nothing")
