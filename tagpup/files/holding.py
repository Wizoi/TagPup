"""The holding area: the files a gathering's sources sent in, kept outside every library until the owner approves them
(docs/plans/event-gathering.md, F2). One folder of the home, beside the gather file (`data/gather/holding`, named by
tagpup.services.gather_import), never under a root: the index, sync and the watcher never see it.

A file is held under its content's SHA-256, lower-case hex, and nothing else: the name IS the claim. Every source -- a
drop upload, Google, OneDrive -- hands its bytes to `receive` as a stream (anything with
`read(size)`; a chunked upload hands one that reads its chunks in turn). They are written to a part file of their own
in `parts/`, hashed as they are written and flushed to the disk; `claim` then renames the part to its hash, whole. So
nothing is in holding until it is whole: an arrival cut off part way leaves only its part, which the next arrival
removes once it is a day old (a part younger than that may be another arrival still under way). Two arrivals of one
file at once each write a part; the first claim renames its part, the second finds the name taken and drops its own.

A held file is copied into a library folder by `copy_into`: to a part beside its target (a name no walk takes for a
photo), hashed as it is written and checked against the held name, flushed, then renamed to its target, which is never
overwritten. A copy that fails part way -- a share that stops answering -- leaves no file at the target.

What is made of a held file for the review -- a clip's poster and the copy a browser plays (tagpup.services.held_clips)
-- is the held file's: kept in `made/` under its name (made_path), never in a library folder, and removed with it. A
read of a held file that runs a while (ffmpeg's, for that poster and copy) is made inside `reading`, which hands it a
stop. `released` stops every such read of the names it is given, refuses new ones while it is held, and waits for them
to end (Windows will not delete a file a program has open) for RELEASE_WAIT seconds at most: it is entered after the
gather file's transaction that let the files go has committed, so nothing waits behind a read, and `remove` runs inside
it, for the names whose reads ended. So a clip released while it is converted ends its conversion, and nothing made of it
is left. A read that has not ended by then, another program holding the file open (`remove` raises the OSError Windows
gives), or a crash between that commit and `remove` leaves the file in holding: the sweep of the held files no candidate
wants (held_names, tagpup.services.gather_import.swept) removes it, at the end of every release and as the server starts.

Every look here is at the holding area, a folder of this PC's under the home, or at the import's own part file; the
read of a file in a library folder (hash_of) is the shares owner's, bounded (tagpup.files.shares.file_pieces).
"""
import contextlib
import hashlib
import os
import re
import threading
import time
import uuid
from typing import NamedTuple

from tagpup.core import paths
from tagpup.files import clip_convert, names, shares

#: The subfolder of the holding area that arrivals are written in until they are whole.
PARTS = "parts"
#: What a part is named with: not a photo's or a clip's extension, so no walk of a library folder takes it for one.
PART_SUFFIX = ".part"
#: A part older than this, in seconds, is an arrival that was cut off: the next arrival removes it.
PART_STALE = 24 * 60 * 60
#: How much is read and written at once.
PIECE = 1 << 20

#: The subfolder of the holding area that what is made of a held file is kept in (made_path).
MADE = "made"
#: What a held clip's poster and its playable copy are named with, after the held file's name.
POSTER = ".jpg"
PLAYABLE = ".mp4"

_HELD_NAME = re.compile(r"\A[0-9a-f]{64}\Z")

_reads = threading.Condition()
_reading = {}       # (paths.key of a holding area, held name): [the stop Event of each read of it under way]
_removing = {}      # the same keys: how many `released` hold them

#: Seconds `released` waits, at most, for the reads it stopped to end: a conversion ends at its next progress line, a
#: poster or ffprobe within a quarter of a second, a check of a converted copy's length within its own deadline.
RELEASE_WAIT = 10


class Part(NamedTuple):
    """An arrival written whole into its part file: where, its SHA-256 and its size in bytes."""
    path: str
    sha256: str
    size: int


def path_of(folder, name):
    """The held file `name` in the holding area `folder`. Raises ValueError for a name that is not a held file's."""
    if not _HELD_NAME.match(name or ""):
        raise ValueError("not a held file's name")
    return os.path.join(folder, name)


def receive(folder, stream):
    """Write what `stream` holds into a part file of the holding area `folder`, hashing it as it is written, and flush
    it to the disk: the Part. Nothing is held yet (claim). Raises the OSError of a write that failed, and whatever the
    stream raised, its part removed."""
    parts = os.path.join(folder, PARTS)
    os.makedirs(parts, exist_ok=True)
    _clear_stale(parts)
    part = os.path.join(parts, uuid.uuid4().hex + PART_SUFFIX)
    digest, size = hashlib.sha256(), 0
    try:
        with open(part, "xb") as out:
            for piece in iter(lambda: stream.read(PIECE), b""):
                digest.update(piece)
                out.write(piece)
                size += len(piece)
            out.flush()
            os.fsync(out.fileno())
    except BaseException:
        drop(part)
        raise
    return Part(part, digest.hexdigest(), size)


def start_of(part, size):
    """The first `size` bytes of `part` (receive's), fewer for a smaller file: what tells its format by its bytes."""
    with open(part.path, "rb") as handle:
        return handle.read(size)


def claim(folder, part):
    """Hold `part` (receive's) under its hash in `folder`: renamed whole, or dropped when the same bytes are held
    already. The held name. Safe to run twice (a write of the gather file run again): a part claimed already is held.
    Raises FileNotFoundError when neither the part nor the held file is there."""
    target = path_of(folder, part.sha256)
    try:
        names.move(part.path, target)
    except FileExistsError:
        drop(part.path)
    except FileNotFoundError:
        if not os.path.isfile(target):   # unbounded: the holding area, a folder of this PC's under the home
            raise
    return part.sha256


def drop(path):
    """Remove a file this module wrote -- a part, or an import's own copy another import placed first -- if it is
    there."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


@contextlib.contextmanager
def released(folder, names, wait=None):
    """Stop every read under way (reading) of the held files `names` of `folder`, and refuse new ones while this is
    held: it yields the names whose reads all ended within `wait` seconds (RELEASE_WAIT when None), which `remove` may
    remove inside it; the others are still read (see the module). Entered outside any transaction: it waits."""
    keys = {name: (paths.key(folder), name) for name in set(names)}
    with _reads:
        for key in keys.values():
            _removing[key] = _removing.get(key, 0) + 1
            for stop in _reading.get(key, ()):
                stop.set()
        _reads.wait_for(lambda: not any(_reading.get(key) for key in keys.values()),
                        timeout=RELEASE_WAIT if wait is None else wait)
        ended = sorted(name for name, key in keys.items() if not _reading.get(key))
    try:
        yield ended
    finally:
        with _reads:
            for key in keys.values():
                _removing[key] -= 1
                if not _removing[key]:
                    del _removing[key]
            _reads.notify_all()


def held_names(folder):
    """The names of the files held in the holding area `folder`, sorted: neither its parts nor what is made of them. None
    when nothing was ever held there (no folder)."""
    try:
        entries = list(os.scandir(folder))   # unbounded: the holding area, a folder of this PC's under the home
    except FileNotFoundError:
        return []
    return sorted(entry.name for entry in entries if _HELD_NAME.match(entry.name) and entry.is_file())


def room_taken(folder):
    """What the holding area `folder` takes on its disk, by what it is: ({held name: the bytes of the held file and of what
    is made of it, in `made/` under its name}, the bytes of the arrivals under way in `parts/`). A file gone meanwhile is
    passed over; ({}, 0) when nothing was ever held there. Raises the OSError of a listing that failed."""
    held = {}
    for entry in _entries(folder):
        if _HELD_NAME.match(entry.name) and entry.is_file(follow_symlinks=False):
            held[entry.name] = held.get(entry.name, 0) + _bytes(entry)
    for entry in _entries(os.path.join(folder, MADE)):
        name = entry.name[:64]
        if _HELD_NAME.match(name):
            held[name] = held.get(name, 0) + _bytes(entry)
    return held, sum(_bytes(entry) for entry in _entries(os.path.join(folder, PARTS)))


def _entries(folder):
    try:
        with os.scandir(folder) as found:   # unbounded: the holding area, a folder of this PC's under the home
            return list(found)
    except FileNotFoundError:
        return []


def _bytes(entry):
    try:
        return entry.stat(follow_symlinks=False).st_size
    except FileNotFoundError:
        return 0


def remove(folder, name):
    """Remove the held file `name` from `folder`, and what was made of it (made_path), inside `released` once it said
    its reads ended: True when the held file was there. Raises the OSError of a removal that failed (a program of
    another process holding it open), what was made of it removed first."""
    made = made_path(folder, name, PLAYABLE)
    for path in (made_path(folder, name, POSTER), made_path(folder, name, POSTER) + PART_SUFFIX, made,
                 clip_convert.temp_of(made)):
        drop(path)
    try:
        os.remove(path_of(folder, name))
    except FileNotFoundError:
        return False
    return True


def made_path(folder, name, suffix):
    """Where what is made of the held file `name` of `folder` is kept: `made/<name><suffix>` (POSTER, PLAYABLE). Raises
    ValueError for a name that is not a held file's."""
    return os.path.join(folder, MADE, os.path.basename(path_of(folder, name)) + suffix)


def is_made(path):
    """Is the file made_path named there?"""
    return os.path.isfile(path)   # unbounded: the holding area, a folder of this PC's under the home


@contextlib.contextmanager
def reading(folder, name):
    """A read of the held file `name` of `folder` that runs a while, made inside this: it yields a threading.Event that
    `released` sets to stop it (the read ends soon after; released waits for it, a while), or None when the file is not
    held, or is being released: then nothing is to be read. The `made/` folder is there for it to write in."""
    key = (paths.key(folder), name)
    stop = threading.Event()
    with _reads:
        held = key not in _removing and os.path.isfile(path_of(folder, name))   # unbounded: the holding area
        if held:
            _reading.setdefault(key, []).append(stop)
    if not held:
        yield None
        return
    try:
        os.makedirs(os.path.join(folder, MADE), exist_ok=True)
        yield stop
    finally:
        with _reads:
            _reading[key].remove(stop)
            if not _reading[key]:
                del _reading[key]
            _reads.notify_all()


def keep_made(path, data):
    """Keep `data` (bytes) at `path` (made_path's) whole: written to a part beside it, flushed, renamed over it."""
    part = path + PART_SUFFIX
    try:
        with open(part, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(part, path)
    except BaseException:
        drop(part)
        raise


def keep_made_file(source, path):
    """Put the file at `source`, a temp made beside `path` (made_path's) and flushed by its maker, in place at `path`."""
    os.replace(source, path)


def _clear_stale(parts):
    now = time.time()
    try:
        entries = list(os.scandir(parts))   # unbounded: the holding area, a folder of this PC's under the home
    except OSError:
        return
    for entry in entries:
        try:
            if entry.name.endswith(PART_SUFFIX) and now - entry.stat().st_mtime > PART_STALE:
                os.remove(entry.path)
        except OSError:
            continue


def part_beside(target, tag):
    """The part file a copy to `target` is written to first: in its folder, named for `tag` (the candidate's id), so a
    copy cut off is found and removed by the next copy of the same candidate."""
    return os.path.join(os.path.dirname(target), ".tagpup-gather-%s%s" % (tag, PART_SUFFIX))


def copy_into(folder, name, target, tag):
    """Copy the held file `name` of `folder` to `target`, a path no file is at: written to part_beside(target, tag),
    hashed as it is written, flushed, checked against `name`, then renamed to `target`. Raises FileExistsError when a
    file came to `target` meanwhile, ValueError when the held file no longer hashes to its name, and the OSError of any
    other step (a share that stopped answering); the part is then removed when it can be, and nothing is at `target`."""
    part = part_beside(target, tag)
    drop(part)
    digest = hashlib.sha256()
    try:
        with open(path_of(folder, name), "rb") as source, open(part, "xb") as out:
            for piece in iter(lambda: source.read(PIECE), b""):
                digest.update(piece)
                out.write(piece)
            out.flush()
            os.fsync(out.fileno())
        if digest.hexdigest() != name:
            raise ValueError("the held file no longer holds what was received")
        names.move(part, target)
    except BaseException:
        try:
            drop(part)
        except OSError:
            pass
        raise


def hash_of(path, stamp):
    """The SHA-256 of the file at `path` in a library folder, stamped `stamp` (shares.stamp_of's), read whole a piece at
    a time through the shares owner (shares.file_pieces: each piece bounded on a share): what tells the import's own
    copy, placed before a crash, from any other file at its name. Raises what file_pieces raises: Unavailable for a
    share that did not answer, FileChanged, the OSError of a read."""
    digest = hashlib.sha256()
    for piece in shares.file_pieces(path, stamp):
        digest.update(piece)
    return digest.hexdigest()
