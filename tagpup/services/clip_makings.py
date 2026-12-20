"""Making a clip ready to play into a folder: its poster and what a browser plays of it, made off the request thread, one
making a destination (docs/plans/hevc-playable-copy.md, H2a). Its caller says where the clip is, where what is made of it
goes, how its source is read and when what plays is a copy: tagpup.services.held_clips for an event gathering's held clip
in review (F8), tagpup.services.photos.playable_copy for a library's HEVC clip this browser does not decode (H2b: no
poster, a copy kept in the library's cache, tagpup.files.thumbs).

    asked = clip_makings.Asked(source, ".mov", poster, copy, reading, gone, clip_makings.unplayable)
    made = clip_makings.ask(asked, config.locate_ffmpeg)
    # Made(poster=None, playable=None, media_type=None, converted=False, under_way=True, problem=None)
    made = clip_makings.ask(asked, config.locate_ffmpeg)   # later
    # Made(poster="...\\made\\<hash>.jpg", playable="...\\<hash>", media_type="video/quicktime", ...)

**The contract.** `ask` answers at once, never waiting on ffmpeg: what is made so far, and whether more is under way. A
making is keyed by its DESTINATION (`Asked.copy`, the made folder and the copy's name), never by its source alone: two
destinations of one clip are two makings, whose conversions take turns (clip_convert.CONVERSIONS). The first ask of a
destination starts its making on a thread of its own; an ask while it runs, from any request, joins it (one making of a
destination at a time in the process: two requests at once start one); an ask after it ended answers what it made, and
a moment's problem it ended with (`again`) once: the ask after that makes it again, so a page that polls is told it.
`extension` is the clip's name's (`.mov`): what a browser opens is told by the container's name as well as its codecs.
- `poster`: the path of a JPEG of the clip, its sharpest bright moment (tagpup.files.thumbs.poster, at most thumbs.SIZE
  on a side, upright), once made; None before then, when none can be made, and when none is asked (`Asked.poster` None).
- `playable`: the path a browser plays, once known: the source itself when the caller's `Asked.copies` says no copy
  is needed from its codecs (held_clips: `unplayable`, tagpup.files.convertible's plan: an HEVC phone .MOV plays as it
  is), else a copy converted to H.264 and AAC (tagpup.files.clip_convert, the one writer of a clip by ffmpeg);
  `media_type` the type to send it as; `converted` True for the copy. None while it is worked out or converted, and
  when the clip cannot be played.
- `under_way`: the making runs; ask again for more.
- `problem`: a sentence when something could not be made (it names no file); with `under_way` False and no poster or
  playable, nothing more will come of this file as it is unless `again`: the problem is the moment's, the next ask
  makes it again (a route's 503).

**The caller's read guard** (`Asked.reading`): every read of the source, and every write of what is made of it, runs
inside it. It yields a threading.Event its owner sets to stop the making (held_clips: holding.reading, set by a release),
or None when the source is not there to read: the making then says the caller's sentence (`Asked.gone`) and the next
ask looks again. A making whose guard is stopped keeps nothing it made and says `gone`.

How it fails. Only a file's own problem is remembered in this process, so that it is not tried again at every ask: a
clip ffmpeg cannot read as a video (not one, or cut short before its index, as a phone clip whose upload stopped part
way is), one of which no frame decodes, one ffmpeg cannot convert (clip_convert.the_files), and one whose converted
copy its check refuses (its length, its codecs, no picture of it decodes: clip_convert.verified). One cut short after its
index gives the poster of what is there and plays as it is, to where it stops. Every other problem is the moment's,
said once and made again at the next ask: no room for the copy or its room unknown, the copy's temp held by another
process or not begun, ffmpeg not started, stuck or past its deadline, a poster that took too long, the source no longer
there (the caller's `gone`). A source let go while it is made has its ffmpeg stopped (its guard's stop: clip_convert
kills its tree at its next progress line, ffprobe and a poster's ffmpeg within a quarter of a second, video_frames).
Interrupted part-way (the server closed, an update), what was made is whole or not there: the poster renamed into place
whole, the copy converted into a temp beside its name (clip_convert.temp_of) and renamed into place once verified; a
temp a crash left is removed by the next making of that destination, and any other of its folder older than
thumbs.TEMPORARY_AGE that no making of this process claims when a conversion starts there (_swept). The room asked
for is on the copy's drive (clip_convert.room_for). A copy is kept only when the source's stamp (shares.stamp_of)
after its verify is the one read before its streams: a source written meanwhile (by this process or any other) has
its copy dropped and says CHANGED, made again at the next ask.

**A write of the source** (stop): the one door every write of a file passes calls stop(source) before it touches the
file (tagpup.services.file_changes: a field write's _carry, rename_all; file_only.send, a delete; convert, Convert and
Make smaller), so that ffmpeg lets the file go (Windows renames and deletes no file a program holds open) and nothing
is kept of the bytes before the write: every making of that source is stopped, waited for STOP_WAIT at most, says
CHANGED, and is made again at the next ask. After a restart the first ask finds the poster and
the copy on the disk and makes only what is missing. Conversions run one at a time in the process, with the library's
Convert (clip_convert.CONVERSIONS; each uses every core), posters as many as thumbs lets, and the reads of what a clip
holds (video_frames.streams) STREAMS_AT_ONCE: a review of a Picker session's many clips starts no more ffprobes. The
making is of this process: a second process asking for the same destination at once finds the temp claimed and says so.

An update's drain stops every making under way, whoever asked it (stop_all: as a release does, through its guard's
stop) and waits for it to end (running, tagpup.web.lifecycle); a making so stopped keeps its poster when it made one
whole, says STOPPED, and is made again at the next ask. The halt holds until the server takes work again (reopen): a
making asked meanwhile (a request in flight while the drain waits) makes nothing and says STOPPED at once, so the drain
never waits behind a conversion it did not stop.
"""
import os
import threading
import time
from typing import Callable, NamedTuple, Optional

from tagpup.core import paths
from tagpup.core.result import Unavailable
from tagpup.files import clip_convert, convertible, holding, images, shares, thumbs, video_frames

#: The makings of finished clips remembered, at most (a Picker session brings up to 2,000 items).
MOST_KEPT = 4000
MAKING_THREAD = "clip making"
#: Reads of what a clip holds (video_frames.streams) at once in this process.
STREAMS_AT_ONCE = 2
#: Seconds stop waits, at most, for the makings it stopped to end (holding.RELEASE_WAIT's reasoning: a conversion ends
#: at its next progress line, ffprobe and a poster within a quarter of a second, a check of a copy's length by its own
#: deadline).
STOP_WAIT = holding.RELEASE_WAIT

CONVERTED_ELSEWHERE = "This video is being converted by another TagPup just now: ask again in a moment."
NOT_CONVERTED = "This video could not be made playable: %s."
NO_POSTER = "No picture of this video could be made: %s"
STOPPED = "This video was not made ready: TagPup was updating. Ask again."
CHANGED = "This video was changed while its playable copy was made, so the copy was not kept: ask again."


def _not_converted(problem):
    """NOT_CONVERTED of `problem`, a clause of clip_convert's, said once (its own full stop dropped)."""
    return NOT_CONVERTED % problem.rstrip(".")


def unplayable(extension, video, audio):
    """Does a clip whose name ends in `extension`, of a picture `video` and a sound `audio` (ffprobe's codecs), play
    from a copy: convertible's plan of it is not NOTHING (held_clips' `Asked.copies`)."""
    return convertible.plan_for(extension, video, audio).action != convertible.NOTHING


class Asked(NamedTuple):
    """A clip asked to be made ready to play: `source` the clip, `extension` its name's; `poster` and `copy` where its
    poster (None: none asked) and its converted copy are kept (`copy` is the making's key); `reading` a callable giving
    the caller's read guard (see the module) and `gone` the sentence when it yields None; `copies`(extension, video,
    audio), does what plays need a copy (`unplayable`; photos.playable_copy: convertible.plays_from_a_copy)."""
    source: str
    extension: str
    poster: Optional[str]
    copy: str
    reading: Callable
    gone: str
    copies: Callable


class Made(NamedTuple):
    """What is made of a clip so far (see the module)."""
    poster: Optional[str]
    playable: Optional[str]
    media_type: Optional[str]
    converted: bool
    under_way: bool
    problem: Optional[str]
    again: bool = False


class _Making:
    """One making of a destination: its thread, and what it found."""

    def __init__(self, source=None, copy=None):
        self.source = source   # paths.key of the clip it reads (stop)
        self.copy = copy       # where its copy goes (_swept: its temp is claimed)
        self.written = False   # its source is being written (stop): it keeps nothing
        self.said = False      # its moment's problem was answered once since it ended: the next ask makes it again
        self.thread = None
        self.poster = None
        self.playable = None
        self.media_type = None
        self.converted = False
        self.problem = None
        self.again = False   # its problem is the moment's: the next ask makes it again (the module)
        self.stop = None     # its guard's stop, while it reads
        self.halted = False  # stopped by an update's drain (stop_all), not by its guard's owner

    def kept(self):
        """Is what it made still there (not let go since)? A problem the file's is kept as said."""
        return all(holding.is_made(path) for path in (self.poster, self.playable) if path)

    def answer(self):
        """What it made so far. Whether it runs is read first: an answer read as it ends says what it ended with, never
        the fields from before its end beside "not under way"."""
        under_way = self.thread is not None and self.thread.is_alive()
        return Made(self.poster, self.playable, self.media_type, self.converted, under_way, self.problem,
                    bool(self.problem) and self.again)


_lock = threading.Lock()
_makings = {}   # paths.key of the destination (Asked.copy): its _Making, the newest last
_streams_turns = threading.BoundedSemaphore(STREAMS_AT_ONCE)
_halted = False   # an update's drain stopped every making (stop_all), until the server takes work again (reopen)


def ask(asked, find_ffmpeg, wait=None):
    """Made of `asked` (Asked); its making started when nothing is made or under way at its destination (see the
    module). `find_ffmpeg` is tagpup.config.locate_ffmpeg. `wait`: seconds to wait for a making under way first (a
    test). Raises Unavailable without ffmpeg."""
    destination = paths.key(asked.copy)
    with _lock:
        making = _makings.get(destination)
        if making is None or (not making.thread.is_alive() and ((making.again and making.said) or not making.kept())):
            tools = find_ffmpeg()
            if tools.problem:
                raise Unavailable(tools.problem)
            making = _makings[destination] = _Making(paths.key(asked.source), asked.copy)
            making.thread = threading.Thread(target=_make, args=(asked._replace(extension=asked.extension.lower()),
                                                                 tools, making),
                                             name=MAKING_THREAD, daemon=True)
            # Started under the lock: an ask a moment later finds it alive, never a making not begun taken as ended.
            making.thread.start()
            for old in [key for key, each in _makings.items() if not each.thread.is_alive()][:-MOST_KEPT]:
                del _makings[old]
    if wait:
        making.thread.join(wait)
    answer = making.answer()
    if answer.again and not answer.under_way:
        making.said = True
    return answer


def running():
    """How many makings run in this process, whoever asked them (the update's drain waits for them,
    tagpup.web.lifecycle)."""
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


def stop(source, wait=STOP_WAIT):
    """Before a write of the file at `source` (however its path is spelled): stop every making that reads it and wait
    `wait` seconds at most for each to end (the module, "A write of the source"); each keeps nothing and says CHANGED.
    How many were under way. Asks nothing of the file; a path that names no clip (images.is_clip) has no making, so every
    write door may call it for any file it writes (the one place the rule is written)."""
    if not images.is_clip(source):
        return 0
    key = paths.key(source)
    with _lock:
        under_way = [making for making in _makings.values() if making.source == key and making.thread.is_alive()]
        for making in under_way:
            making.written = True
            if making.stop is not None:
                making.stop.set()
    end = time.monotonic() + wait
    for making in under_way:
        making.thread.join(max(0.0, end - time.monotonic()))
    return len(under_way)


def _make(asked, tools, making):
    """The making of `making`: the clip's streams read, its poster made, its playable answer found or converted."""
    try:
        with asked.reading() as stop:
            if stop is None:   # the source may be there again: a later ask looks again
                making.problem, making.again = asked.gone, True
                return
            with _lock:
                making.stop = stop
                making.halted = making.halted or _halted   # a drain asked before its reading began, or holds
            if making.halted or making.written:   # nothing made: the drain or the write waits for nothing it began
                making.problem, making.again = (STOPPED if making.halted else CHANGED), True
                return
            _made(asked, tools, making, stop)
            if stop.is_set() and making.halted:   # an update: a poster made whole is kept
                making.playable = making.media_type = None
                making.converted = False
                making.problem, making.again = STOPPED, True
            elif stop.is_set():   # let go or written meanwhile: what it made goes with its source
                making.poster = making.playable = making.media_type = None
                making.converted = False
                making.problem, making.again = (CHANGED if making.written else asked.gone), True
    except Exception as problem:   # told at the next ask, which makes it again
        making.problem, making.again = _not_converted(str(getattr(problem, "strerror", None) or problem)), True


def _made(asked, tools, making, stop):
    source = asked.source
    before = shares.stamp_of(source)   # the copy is kept only of these bytes (_converted)
    if not isinstance(before, tuple):
        making.problem, making.again = asked.gone, True
        return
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
    poster = asked.poster
    if poster is not None and not holding.is_made(poster):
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
    making.poster = poster if poster is not None and holding.is_made(poster) else None
    if not asked.copies(asked.extension, streams.video, streams.audio):
        making.playable, making.media_type = source, images.VIDEO_TYPES.get(asked.extension)
        return
    copy = asked.copy
    if not holding.is_made(copy):
        problem = _converted(tools, source, copy, streams, stop, before, asked.gone)
        if problem:
            if not stop.is_set():
                making.problem, making.again = problem
            return
    making.playable, making.media_type, making.converted = copy, images.VIDEO_TYPES[clip_convert.EXTENSION], True


def _converted(tools, source, copy, streams, stop, before, gone):
    """None once the clip at `source`, stamped `before` (shares.stamp_of), is converted into `copy`, verified, and
    still so stamped; else (the sentence said, is it the moment's: every problem but ffmpeg's refusal of the file,
    clip_convert.the_files, and a copy its verify refuses, as every conversion of the file would make it, unless the
    verify was stopped), stopped by `stop`; `gone`, the caller's sentence, when the source cannot be looked at after
    its verify (a share that stopped answering)."""
    if stop.is_set():
        return _not_converted(clip_convert.STOPPED), True
    size = before[1]
    _swept(os.path.dirname(copy))
    room = clip_convert.room_for(copy, size)
    if room:
        return _not_converted(room), True
    temp = clip_convert.temp_of(copy)
    claimed = clip_convert.claimed(temp)
    if claimed is False:
        # Not this process's (one making of a destination at a time): a crash's leftover, or another process converting
        # it, whose ffmpeg holds it open so that it cannot be removed.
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
        # The file's (remembered) only while its source still answers: a verify reads the original whole again, and a
        # share that stopped answering meanwhile is the moment's.
        moment = problem == clip_convert.STOPPED or not isinstance(shares.stamp_of(source), tuple)
        return _not_converted(problem + (clip_convert.removed(temp) or "")), moment
    after = None if stop.is_set() else shares.stamp_of(source)
    if after != before:   # stopped, or written meanwhile: not a copy of the file as it is, or not known to be
        clip_convert.removed(temp)
        return (_not_converted(clip_convert.STOPPED) if stop.is_set() else
                CHANGED if isinstance(after, tuple) else gone), True
    holding.keep_made_file(temp, copy)
    return None


def _swept(folder):
    """Remove the temps a crash left in `folder`, a folder of this PC's where copies are made (the library's cache, the
    holding area's made/): clip_convert.temp_of names older than thumbs.TEMPORARY_AGE that no making of this process
    claims. One another process's ffmpeg holds open is not removed (Windows) and is left to it."""
    with _lock:
        claimed = {paths.key(clip_convert.temp_of(making.copy)) for making in _makings.values()
                   if making.copy and making.thread.is_alive()}
    cutoff = time.time() - thumbs.TEMPORARY_AGE
    try:
        listing = os.scandir(folder)   # unbounded: a folder of this PC's (the cache, the holding area)
    except OSError:
        return
    with listing:
        for entry in listing:
            if not entry.name.endswith(clip_convert.SUFFIX) or paths.key(entry.path) in claimed:
                continue
            try:
                old = entry.stat().st_mtime < cutoff
            except OSError:
                continue
            if old:
                clip_convert.removed(entry.path)
