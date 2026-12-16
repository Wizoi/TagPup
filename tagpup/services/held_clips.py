"""A held clip in review: its poster and what a browser plays of it (docs/plans/event-gathering.md, F8; the held file is
tagpup.files.holding's, its candidate tagpup.services.gather_import's).

    folder = gather_import.holding_folder(gather_path)
    held = held_clips.ask(folder, candidate.held_name, ".mov", config.locate_ffmpeg)
    # HeldClip(poster=None, playable=None, media_type=None, converted=False, under_way=True, problem=None)
    held = held_clips.ask(folder, candidate.held_name, ".mov", config.locate_ffmpeg)   # later
    # HeldClip(poster="...\\made\\<hash>.jpg", playable="...\\<hash>", media_type="video/quicktime", ...)

**The contract** (for the routes, F5, and the review pages, F6 and F7). `ask` answers at once, never waiting on ffmpeg:
what is made so far, and whether more is under way. The first ask of a held clip starts its making on a thread of its
own; an ask while it runs, from any request, joins it (one making of a clip at a time in the process: two requests at once
start one); an ask after it ended answers what it made. `extension` is the candidate's file name's (`.mov`): the held
file is named by its hash alone, and what a browser opens is told by the container's name as well as its codecs.
- `poster`: the path of a JPEG of the clip, its sharpest bright moment (tagpup.files.thumbs.poster, at most thumbs.SIZE
  on a side, upright), once made; None before then or when none can be made.
- `playable`: the path a browser plays, once known: the held file itself when a browser plays it as it is
  (tagpup.files.convertible says, from its codecs: an HEVC phone .MOV plays as it is), else a copy converted to H.264
  and AAC (tagpup.files.clip_convert, the one writer of a clip by ffmpeg); `media_type` the type to send it as;
  `converted` True for the copy. None while it is worked out or converted, and when the clip cannot be played. A route
  streams it through `span`, a piece at a time, each read inside holding.reading and closed in that call: never a
  handle of its own, which would hold a release (Windows deletes no file a program has open) until the player let go.
- `under_way`: the making runs; ask again for more.
- `problem`: a sentence when something could not be made (it names no file); with `under_way` False and no poster or
  playable, nothing more will come of this file as it is.

Both made files belong to the held file: kept in the holding area's `made/` beside it, never in a library or an event
folder, and removed with it (holding.remove, every release's and import's removal). Import copies the held file itself,
never its converted copy: the original is what the library keeps.

How it fails. Only a file's own problem is remembered in this process, so that it is not tried again at every ask: a
clip ffmpeg cannot read as a video (not one, or cut short before its index, as a phone clip whose upload stopped part
way is), one of which no frame decodes, one ffmpeg cannot convert (clip_convert.the_files), and one whose converted
copy its check refuses (its length, its codecs, no picture of it decodes: clip_convert.verified). One cut short after its
index gives the poster of what is there and plays as it is, to where it stops. Every other problem is the moment's,
said once and made again at the next ask: no room for the copy or its room unknown, the copy's temp held by another
process or not begun, ffmpeg not started, stuck or past its deadline, a poster that took too long, the file no longer
held (the same bytes may be sent again). A clip released while it is made has its ffmpeg stopped (holding.reading's stop:
clip_convert kills its tree at its next progress line, ffprobe and a poster's ffmpeg within a quarter of a second,
video_frames), its release waiting for that a while (holding.released, after the gather file's transaction), and nothing
made of it kept. Interrupted part-way (the server closed, an update), what was made is whole or not there:
the poster renamed into place whole, the copy converted into a temp beside its name (clip_convert.temp_of) and renamed
into place once verified; a temp a crash left is removed by the next making of that clip, or with the held file. After a
restart the first ask finds the poster and the copy on the disk and makes only what is missing. Conversions run one at a
time in the process, with the library's Convert (clip_convert.CONVERSIONS; each uses every core), posters as many as thumbs lets, and the reads of what a clip
holds (video_frames.streams) STREAMS_AT_ONCE: a review of a Picker session's many clips starts no more ffprobes. The making is of this process:
the server answers the review; a second process asking for the same clip at once finds the temp claimed and says so.
An update's drain stops every making under way (stop_all: as a release does, through its reading's stop) and waits for
it to end (running, tagpup.web.lifecycle); a making so stopped keeps its poster when it made one whole, says STOPPED,
and is made again at the next ask. The halt holds until the server takes work again (reopen): a making asked meanwhile
(a request in flight while the drain waits) makes nothing and says STOPPED at once, so the drain never waits behind a
conversion it did not stop.
"""
import os
import threading
from typing import NamedTuple, Optional

from tagpup.core import paths
from tagpup.core.result import Unavailable
from tagpup.files import clip_convert, convertible, holding, images, thumbs, video_frames

#: The makings of finished clips remembered, at most (a Picker session brings up to 2,000 items).
MOST_KEPT = 4000
MAKING_THREAD = "held clip"
#: Reads of what a held clip holds (video_frames.streams) at once in this process.
STREAMS_AT_ONCE = 2

NOT_HELD = "This video is no longer held: it was imported or let go."
CONVERTED_ELSEWHERE = "This video is being converted by another TagPup just now: ask again in a moment."
NOT_CONVERTED = "This video could not be made playable: %s."


def _not_converted(problem):
    """NOT_CONVERTED of `problem`, a clause of clip_convert's, said once (its own full stop dropped)."""
    return NOT_CONVERTED % problem.rstrip(".")
NO_POSTER = "No picture of this video could be made: %s"
STOPPED = "This video was not made ready: TagPup was updating. Ask again."


class HeldClip(NamedTuple):
    """What is made of a held clip so far (see the module)."""
    poster: Optional[str]
    playable: Optional[str]
    media_type: Optional[str]
    converted: bool
    under_way: bool
    problem: Optional[str]


class _Making:
    """One making of a held clip: its thread, and what it found."""

    def __init__(self):
        self.thread = None
        self.poster = None
        self.playable = None
        self.media_type = None
        self.converted = False
        self.problem = None
        self.again = False   # its problem is the moment's: the next ask makes it again (the module)
        self.stop = None     # its reading's stop (holding.reading), while it reads
        self.halted = False  # stopped by an update's drain (stop_all), not by a release

    def kept(self):
        """Is what it made still there (not released since)? A problem the file's is kept as said."""
        return all(holding.is_made(path) for path in (self.poster, self.playable) if path)

    def answer(self):
        """What it made so far. Whether it runs is read first: an answer read as it ends says what it ended with, never
        the fields from before its end beside "not under way"."""
        under_way = self.thread is not None and self.thread.is_alive()
        return HeldClip(self.poster, self.playable, self.media_type, self.converted, under_way, self.problem)


_lock = threading.Lock()
_makings = {}   # paths.key of the held file: its _Making, the newest last
_streams_turns = threading.BoundedSemaphore(STREAMS_AT_ONCE)
_halted = False   # an update's drain stopped every making (stop_all), until the server takes work again (reopen)


def ask(folder, name, extension, find_ffmpeg, wait=None):
    """HeldClip of the held file `name` in the holding area `folder`, a clip sent with a name ending in `extension`;
    its making started when nothing is made or under way (see the module). `find_ffmpeg` is tagpup.config.locate_ffmpeg.
    `wait`: seconds to wait for a making under way first (a test). Raises Unavailable without ffmpeg, ValueError for a
    name that is not a held file's."""
    held = paths.key(holding.path_of(folder, name))
    with _lock:
        making = _makings.get(held)
        if making is None or (not making.thread.is_alive() and (making.again or not making.kept())):
            tools = find_ffmpeg()
            if tools.problem:
                raise Unavailable(tools.problem)
            making = _makings[held] = _Making()
            making.thread = threading.Thread(target=_make, args=(folder, name, extension.lower(), tools, making),
                                             name=MAKING_THREAD, daemon=True)
            # Started under the lock: an ask a moment later finds it alive, never a making not begun taken as ended.
            making.thread.start()
            for old in [key for key, each in _makings.items() if not each.thread.is_alive()][:-MOST_KEPT]:
                del _makings[old]
    if wait:
        making.thread.join(wait)
    return making.answer()


def span(folder, name, converted, start, length):
    """`length` bytes from `start` of what a browser plays of the held clip `name` of the holding area `folder` (ask's
    `playable`: its converted copy when `converted`, else the held file itself), fewer at its end; None when it is no
    longer held (released meanwhile). Opened, read and closed inside holding.reading in this one call, so a release waits
    for one read at most. Raises the OSError of the open or the read (FileNotFoundError: no copy made)."""
    with holding.reading(folder, name) as stop:
        if stop is None:
            return None
        path = holding.made_path(folder, name, holding.PLAYABLE) if converted else holding.path_of(folder, name)
        with open(path, "rb") as handle:
            handle.seek(start)
            return handle.read(length)


def running():
    """How many makings run in this process (the update's drain waits for them, tagpup.web.lifecycle)."""
    with _lock:
        return sum(1 for making in _makings.values() if making.thread.is_alive())


def stop_all():
    """Stop every making under way (an update's drain): each ends soon after, said STOPPED; and every making begun until
    reopen says STOPPED at once, making nothing. How many under way were asked."""
    global _halted
    with _lock:
        _halted = True
        under_way = [making for making in _makings.values() if making.thread.is_alive()]
        for making in under_way:
            making.halted = True
            if making.stop is not None:
                making.stop.set()
    return len(under_way)


def reopen():
    """The server takes work again (a drain given up, tagpup.web.lifecycle): makings begin as usual."""
    global _halted
    with _lock:
        _halted = False


def _make(folder, name, extension, tools, making):
    """The making of `making`: the clip's streams read, its poster made, its playable answer found or converted."""
    try:
        with holding.reading(folder, name) as stop:
            if stop is None:   # the same bytes may be held again: a later ask looks again
                making.problem, making.again = NOT_HELD, True
                return
            with _lock:
                making.stop = stop
                making.halted = making.halted or _halted   # a drain asked before its reading began, or holds
            if making.halted:   # nothing made: the drain waits for no making it did not stop
                making.problem, making.again = STOPPED, True
                return
            _made(folder, name, extension, tools, making, stop)
            if stop.is_set() and making.halted:   # an update: a poster made whole is kept
                making.playable = making.media_type = None
                making.converted = False
                making.problem, making.again = STOPPED, True
            elif stop.is_set():   # released meanwhile: what it made is removed with it
                making.poster = making.playable = making.media_type = None
                making.problem, making.again = NOT_HELD, True
    except Exception as problem:   # told at the next ask, which makes it again
        making.problem, making.again = _not_converted(str(getattr(problem, "strerror", None) or problem)), True


def _made(folder, name, extension, tools, making, stop):
    source = holding.path_of(folder, name)
    while not _streams_turns.acquire(timeout=video_frames.STOP_POLL):
        if stop.is_set():
            return
    try:
        streams = video_frames.streams(tools, source, stop=stop)
    finally:
        _streams_turns.release()
    if streams.problem:
        making.problem, making.again = streams.problem, streams.whose != video_frames.THE_FILE
        return
    poster = holding.made_path(folder, name, holding.POSTER)
    if not holding.is_made(poster):
        try:
            picture = thumbs.poster(source, tools, seconds=thumbs.WARM_POSTER_SECONDS, stop=stop)
        except thumbs.NoPoster as e:
            making.problem = NO_POSTER % e.problem
            return
        except Unavailable as e:
            making.problem, making.again = str(e), True
            picture = None
        if picture is not None and not stop.is_set():
            holding.keep_made(poster, picture)
    making.poster = poster if holding.is_made(poster) else None
    plan = convertible.plan_for(extension, streams.video, streams.audio)
    if plan.action == convertible.NOTHING:
        making.playable, making.media_type = source, images.VIDEO_TYPES.get(extension)
        return
    copy = holding.made_path(folder, name, holding.PLAYABLE)
    if not holding.is_made(copy):
        problem = _converted(tools, source, copy, streams, stop)
        if problem:
            if not stop.is_set():
                making.problem, making.again = problem
            return
    making.playable, making.media_type, making.converted = copy, images.VIDEO_TYPES[holding.PLAYABLE], True


def _converted(tools, source, copy, streams, stop):
    """None once the clip at `source` is converted into `copy` and verified, else (the sentence said, is it the
    moment's: every problem but ffmpeg's refusal of the file, clip_convert.the_files, and a copy its verify refuses, as
    every conversion of the file would make it, unless the verify was stopped), stopped by `stop`."""
    if stop.is_set():
        return _not_converted(clip_convert.STOPPED), True
    size = os.path.getsize(source)   # unbounded: the holding area, a folder of this PC's under the home
    room = clip_convert.room_for(source, size)
    if room:
        return _not_converted(room), True
    temp = clip_convert.temp_of(copy)
    claimed = clip_convert.claimed(temp)
    if claimed is False:
        # Not this process's (one making of a clip at a time): a crash's leftover, or another process converting it,
        # whose ffmpeg holds it open so that it cannot be removed.
        if clip_convert.removed(temp):
            return CONVERTED_ELSEWHERE, True
        claimed = clip_convert.claimed(temp)
    if claimed is not True:
        return (CONVERTED_ELSEWHERE, True) if claimed is False else (_not_converted(claimed), True)
    problem = clip_convert.convert(tools, source, temp, streams, stop=stop,
                                   deadline=clip_convert.deadline_for(size))
    if problem:
        return _not_converted(problem), not clip_convert.the_files(problem)
    problem = clip_convert.verified(tools, source, streams, temp, stop=stop)
    if problem:
        return _not_converted(problem + (clip_convert.removed(temp) or "")), problem == clip_convert.STOPPED
    holding.keep_made_file(temp, copy)
    return None
