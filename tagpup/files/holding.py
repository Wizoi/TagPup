"""The holding area: the files a gathering's sources sent in, kept outside every library until the owner approves them
(docs/plans/event-gathering.md, F2). One folder of the home, beside the gather file (`data/gather/holding`, named by
tagpup.services.gather_import), never under a root: the index, sync and the watcher never see it.

A file is held under its content's SHA-256, lower-case hex, and nothing else: the name IS the claim. Every source -- a
drop upload, Google, OneDrive, a Takeout archive -- hands its bytes to `receive` as a stream (anything with
`read(size)`; a chunked upload hands one that reads its chunks in turn). They are written to a part file of their own
in `parts/`, hashed as they are written and flushed to the disk; `claim` then renames the part to its hash, whole. So
nothing is in holding until it is whole: an arrival cut off part way leaves only its part, which the next arrival
removes once it is a day old (a part younger than that may be another arrival still under way). Two arrivals of one
file at once each write a part; the first claim renames its part, the second finds the name taken and drops its own.

A held file is copied into a library folder by `copy_into`: to a part beside its target (a name no walk takes for a
photo), hashed as it is written and checked against the held name, flushed, then renamed to its target, which is never
overwritten. A copy that fails part way -- a share that stops answering -- leaves no file at the target.

Every look here is at the holding area, a folder of this PC's under the home, or at the import's own part file; the
read of a file in a library folder (hash_of) is the shares owner's, bounded (tagpup.files.shares.file_pieces).
"""
import hashlib
import os
import re
import time
import uuid
from typing import NamedTuple

from tagpup.files import shares

#: The subfolder of the holding area that arrivals are written in until they are whole.
PARTS = "parts"
#: What a part is named with: not a photo's or a clip's extension, so no walk of a library folder takes it for one.
PART_SUFFIX = ".part"
#: A part older than this, in seconds, is an arrival that was cut off: the next arrival removes it.
PART_STALE = 24 * 60 * 60
#: How much is read and written at once.
PIECE = 1 << 20

_HELD_NAME = re.compile(r"\A[0-9a-f]{64}\Z")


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


def claim(folder, part):
    """Hold `part` (receive's) under its hash in `folder`: renamed whole, or dropped when the same bytes are held
    already. The held name. Safe to run twice (a write of the gather file run again): a part claimed already is held.
    Raises FileNotFoundError when neither the part nor the held file is there."""
    target = path_of(folder, part.sha256)
    try:
        os.rename(part.path, target)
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


def remove(folder, name):
    """Remove the held file `name` from `folder`: True when it was there."""
    try:
        os.remove(path_of(folder, name))
    except FileNotFoundError:
        return False
    return True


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
        os.rename(part, target)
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
