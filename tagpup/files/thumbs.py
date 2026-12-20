"""The thumbnail cache's files: a folder of small JPEGs, one for each photo and the state of its file.

Derived, never the source of anything: every entry can be made again from its photo, and a missing,
unreadable or wrong one only costs a thumbnail made again. Nothing here knows a library or a database;
tagpup.services.thumbnails decides what an entry is called and when one is made or dropped
(docs/ARCHITECTURE.md, phase 9a-2).

An entry is `<shard>/<id>_<path hash>_<mtime ms>_<size>.jpg`:

* `id`, the photo's id; the shard is `id // 1000`, so no folder holds more than a thousand files.
* `path hash`, eight hex digits of the photo's own path as its row holds it. Ids are reassigned when a
  library is restored from a snapshot or its photos are indexed again from nothing, so an id alone could
  serve another photo's picture; the id and the path together do not. A library moved to another place
  (every row's path unchanged, a root's map changed) keeps its entries; a photo renamed gets a new hash
  and so a new entry, made once, and the old one is dropped as it is made.
* `mtime ms` and `size`, the stamp of the file the picture was made from: a file changed is another entry,
  and the one it replaces is deleted.

**A second root, a clip's playable copy** (Library.playable; docs/plans/hevc-playable-copy.md): an H.264 copy of an
HEVC clip this browser does not decode, made by tagpup.services.clip_makings on the owner's click, `<shard>/<id>_<short
hash of its document id>.mp4` (copy_path). Keyed by the clip's picture (its XMP DocumentID, which a tag, title or date
save, a rename, a move, a snapshot restore and Convert keep), never by its file's stamp, so it is kept through a save; a
copy of an older document id is removed when the next is asked (remove_copies' `keep`), and every copy of a photo
with its row (tagpup.services.thumbnails.forget).

A clip's entry is its poster frame (`poster`: the sharpest of five frames that is not dark, through ffmpeg, tagpup.files.video_frames), kept
and named as a photo's is; a photo's is decoded by Pillow (`render`).

An entry is written to a temporary file in its shard and renamed over its name (`os.replace`), so a reader
never sees half of one and two writers of one entry leave one whole file. A crash between the two leaves a
`.tmp-` file, which `sweep_temporaries` removes once it is old. Nothing is bounded: the owner's decision
(about 20-40 KB a photo).
"""
import hashlib
import itertools
import os
import re
import threading
import time

from tagpup.core.result import Unavailable
from tagpup.files import images, video_frames

#: The long side of a thumbnail, in pixels.
SIZE = 300

#: Photos to a shard folder.
SHARD = 1000

#: A temporary file is only the work of a writer that crashed once it is this old, in seconds.
TEMPORARY_AGE = 3600

_ENTRY = re.compile(r"^(\d+)_([0-9a-f]{8})_(-?\d+)_(\d+)\.jpg$")
_COPY = re.compile(r"^(\d+)_([0-9a-f]{8})\.mp4$")
_TEMPORARY = ".tmp-"
_counter = itertools.count()


def short_hash(text):
    """Eight hex digits of `text`: a photo's own path, as the caller spells it."""
    return hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=4).hexdigest()


def stamp_key(mtime):
    """`mtime`, the file's, as whole milliseconds: what an entry's name holds."""
    return int(round(mtime * 1000))


def name_of(photo_id, path_hash, mtime, size):
    return "%d_%s_%d_%d.jpg" % (photo_id, path_hash, stamp_key(mtime), size)


#: Which way of making a picture the kept entries are of, told to the browser in a thumbnail's URL and ETag, so that a
#: picture the browser kept for a year is asked again when it changes: raised when how a picture is chosen changes
#: and the kept entries are made again (2: a clip's poster chosen of five moments, owner 2026-12-11).
MADE = 2


def etag_of(photo_id, path_hash, mtime, size):
    """What names an entry's picture to a browser: the entry's name without its extension, and MADE."""
    return "%s_m%d" % (name_of(photo_id, path_hash, mtime, size)[:-len(".jpg")], MADE)


def _shard(root, photo_id):
    return os.path.join(root, "%03d" % (photo_id // SHARD))


def entry_path(root, photo_id, path_hash, mtime, size):
    return os.path.join(_shard(root, photo_id), name_of(photo_id, path_hash, mtime, size))


def copy_path(root, photo_id, document_id):
    """Where the playable copy of clip `photo_id`, whose picture is `document_id`, is kept in the root `root`
    (Library.playable): `<shard>/<id>_<short_hash(document_id)>.mp4`."""
    return os.path.join(_shard(root, photo_id), "%d_%s.mp4" % (photo_id, short_hash(document_id)))


def remove_copies(root, photo_id, keep=None):
    """Delete every playable copy of `photo_id` in `root` but the one at `keep` (copy_path's). One held open now (a
    browser playing it) is left, for the next removal. Returns how many were deleted."""
    shard, removed = _shard(root, photo_id), 0
    for name in _listing(shard):
        match = _COPY.match(name)
        path = os.path.join(shard, name)
        if match and int(match.group(1)) == photo_id and (keep is None or path != keep):
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    return removed


def copies_usage(root):
    """(copies, bytes) the playable copies of `root` hold."""
    count = size = 0
    try:
        shards = os.listdir(root)
    except (FileNotFoundError, NotADirectoryError):
        return 0, 0
    for shard in shards:
        try:
            listing = os.scandir(os.path.join(root, shard))
        except (FileNotFoundError, NotADirectoryError):
            continue
        with listing:
            for entry in listing:
                if _COPY.match(entry.name):
                    try:
                        size += entry.stat().st_size
                    except OSError:
                        continue
                    count += 1
    return count, size


def _read(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return None


def read(root, photo_id, path_hash, mtime, size):
    """The bytes of the entry for this photo in this state, or None when there is none. Reads it whole
    and closes it, so nothing holds an entry open while another request replaces it."""
    return _read(entry_path(root, photo_id, path_hash, mtime, size))


def _listing(shard):
    try:
        return os.listdir(shard)
    except (FileNotFoundError, NotADirectoryError):
        return []


def _entries_of(root, photo_id):
    """[(name, hash, mtime ms, size)] of every entry of `photo_id` in its shard, whatever its hash."""
    found = []
    prefix = "%d_" % photo_id
    for name in _listing(_shard(root, photo_id)):
        if name.startswith(prefix):
            match = _ENTRY.match(name)
            if match and int(match.group(1)) == photo_id:
                found.append((name, match.group(2), int(match.group(3)), int(match.group(4))))
    return found


def _newest_of(shard, entries, path_hash):
    held = [each for each in entries if each[1] == path_hash]
    for name, _hash, _mtime, _size in sorted(held, key=lambda each: each[2], reverse=True):
        data = _read(os.path.join(shard, name))
        if data is not None:
            return data
    return None


def newest(root, photo_id, path_hash):
    """The bytes of the newest entry of this photo made from a file at this path, or None: what a photo
    whose file is not there now is shown, the last it looked like."""
    return _newest_of(_shard(root, photo_id), _entries_of(root, photo_id), path_hash)


def newest_each(root, hashes):
    """{photo id: `newest`'s bytes} of the photos `hashes` names ({photo id: path hash}), each shard listed once for them
    all (an album's 200 photos in one shard: one listing, not 200); one with none kept is left out."""
    shards = {}
    for photo_id in hashes:
        shards.setdefault(_shard(root, photo_id), []).append(photo_id)
    found = {}
    for shard, ids in shards.items():
        entries = {}
        for name in _listing(shard):
            match = _ENTRY.match(name)
            if match:
                entries.setdefault(int(match.group(1)), []).append(
                    (name, match.group(2), int(match.group(3)), int(match.group(4))))
        for photo_id in ids:
            data = _newest_of(shard, entries.get(photo_id, ()), hashes[photo_id])
            if data is not None:
                found[photo_id] = data
    return found


def write(root, photo_id, path_hash, mtime, size, data):
    """Keep `data` as the entry for this photo in this state, whole or not at all, and delete the entries
    it replaces (those of the photo under another stamp or path). Raises OSError when the folder cannot be
    made or written -- a folder that is read-only, a disk that is full -- having left no half entry."""
    shard = _shard(root, photo_id)
    os.makedirs(shard, exist_ok=True)
    final = os.path.join(shard, name_of(photo_id, path_hash, mtime, size))
    temporary = os.path.join(shard, "%s%d-%d-%d" % (_TEMPORARY, os.getpid(), threading.get_ident(), next(_counter)))
    try:
        with open(temporary, "wb") as handle:
            handle.write(data)
        try:
            os.replace(temporary, final)
        except PermissionError:
            # Windows will not replace a file another process holds open at this moment. If the entry is
            # there, whoever holds it put it there: the same picture, made the same way.
            if not os.path.isfile(final):
                raise
    finally:
        try:
            os.remove(temporary)
        except OSError:
            pass
    for name, _hash, _mtime, _size in _entries_of(root, photo_id):
        if name != os.path.basename(final):
            try:
                os.remove(os.path.join(shard, name))
            except OSError:
                pass   # one held open now is dropped by the next write


def remove(root, photo_id):
    """Delete every entry of `photo_id`. Returns (entries, bytes) deleted."""
    count = size = 0
    for name, _hash, _mtime, _size in _entries_of(root, photo_id):
        path = os.path.join(_shard(root, photo_id), name)
        try:
            length = os.path.getsize(path)
            os.remove(path)
        except FileNotFoundError:
            continue
        count, size = count + 1, size + length
    return count, size


def remove_all(root):
    """Delete the folder `root` and every entry in it (a public link's pictures, tagpup.services.share_links). One held
    open now is left, for the next removal."""
    try:
        listing = os.listdir(root)
    except (FileNotFoundError, NotADirectoryError):
        return
    for name in listing:
        path = os.path.join(root, name)
        if os.path.isdir(path):
            remove_all(path)
            continue
        try:
            os.remove(path)
        except OSError:
            pass
    try:
        os.rmdir(root)
    except OSError:
        pass


def entries(root):
    """(photo id, path hash, mtime ms, size, path, bytes) of every entry, shard by shard."""
    try:
        shards = sorted(os.listdir(root))
    except (FileNotFoundError, NotADirectoryError):
        return
    for shard in shards:
        folder = os.path.join(root, shard)
        try:
            listing = os.scandir(folder)
        except (FileNotFoundError, NotADirectoryError):
            continue
        with listing:
            for entry in listing:
                match = _ENTRY.match(entry.name)
                if match:
                    try:
                        length = entry.stat().st_size
                    except OSError:
                        continue
                    yield (int(match.group(1)), match.group(2), int(match.group(3)), int(match.group(4)),
                           entry.path, length)


def usage(root):
    """(entries, bytes) the cache holds."""
    count = size = 0
    for each in entries(root):
        count, size = count + 1, size + each[5]
    return count, size


def sweep_temporaries(root, older_than=TEMPORARY_AGE):
    """Delete the temporary files a writer that crashed left, those older than `older_than` seconds. Returns
    how many."""
    removed, cutoff = 0, time.time() - older_than
    try:
        shards = os.listdir(root)
    except (FileNotFoundError, NotADirectoryError):
        return 0
    for shard in shards:
        folder = os.path.join(root, shard)
        try:
            listing = os.scandir(folder)
        except (FileNotFoundError, NotADirectoryError):
            continue
        with listing:
            for entry in listing:
                if entry.name.startswith(_TEMPORARY):
                    try:
                        if entry.stat().st_mtime < cutoff:
                            os.remove(entry.path)
                            removed += 1
                    except OSError:
                        continue
    return removed


# ---- Making a picture --------------------------------------------------------------------------

def render(photo_path):
    """The thumbnail of the photo at `photo_path`: a JPEG no larger than SIZE on a side, turned upright by
    its Orientation. Raises images.Unreadable when the picture does not decode (the file is damaged) and the
    OSError the system raised when it cannot be read at all: a share gone for a moment is not a damaged
    photo."""
    try:
        return images.smaller_copy(photo_path, SIZE, upright=True)
    except Exception as error:
        if not images.is_damage(error):
            raise
        with open(photo_path, "rb") as handle:
            data = handle.read()
        raise images.damage(data, error) from error


#: Seconds a clip's poster may take, every ffmpeg run of it together: a card waits for it, so far less than
#: video_frames.DEFAULT_SECONDS; past it the run is killed with its tree (video_frames) and the card is told to try again.
POSTER_SECONDS = 15

#: The same for `thumbs warm`, where nothing waits on a card: a big clip on a share is made there.
WARM_POSTER_SECONDS = 120

#: Posters made at once in this process (each one ffprobe and up to video_frames.CANDIDATES ffmpeg runs, one after
#: another): a grid scrolled fast over a folder of clips starts no more, the rest wait their turn.
POSTER_RUNS = 3
_poster_runs = threading.BoundedSemaphore(POSTER_RUNS)


class NoPoster(Exception):
    """A clip whose file, as it is now, gives no picture: ffmpeg cannot read it as a video (not one, or cut short before
    its index) or decodes no frame of it. `problem` is video_frames' sentence, which names no file."""

    def __init__(self, problem):
        super().__init__(problem)
        self.problem = problem


class TookTooLong(Unavailable):
    """The deadline passed before the poster was made: the moment's, not the file's (contending ffmpeg runs, a slow
    share), so nothing is remembered and it is tried again."""


def poster(clip_path, tools, seconds=None, stop=None):
    """The thumbnail of the clip at `clip_path`: its poster frame (video_frames.poster), a JPEG no larger than SIZE on a
    side, upright. `tools` is what tagpup.config.locate_ffmpeg answered, with no problem. At most POSTER_RUNS at once
    in a process, within `seconds` (POSTER_SECONDS when None). Raises NoPoster for a file that gives no picture as it
    is, TookTooLong when the deadline passed, and Unavailable when it cannot be reached or read just now (a share
    asleep, a file another program holds, ffmpeg that could not be started, or `stop` set: an Event that ends its wait
    for its turn and its ffmpeg, a held clip let go).

    A process stopped while a poster is made (the server closed, Ctrl+C in the CLI) does not wait for its ffmpeg: the
    child is left to end by itself, which it does at once when it next writes to the pipe its parent no longer reads,
    or when a read of a share it is blocked in answers. Nothing is kept of it: an entry is written only after."""
    while not _poster_runs.acquire(timeout=None if stop is None else video_frames.STOP_POLL):
        if stop.is_set():
            raise Unavailable("The video's picture could not be made just now (%s): try again in a moment."
                              % video_frames.STOPPED.rstrip("."))
    try:
        found = video_frames.poster(tools, clip_path, max_side=SIZE, seconds=POSTER_SECONDS if seconds is None else seconds,
                                    stop=stop)
    finally:
        _poster_runs.release()
    if found.pictures:
        return found.pictures[0]
    if found.whose == video_frames.THE_FILE:
        raise NoPoster(found.problem)
    if found.whose == video_frames.TOO_SLOW:
        raise TookTooLong("The video's picture took too long just now (%s): try again in a moment." % found.problem.rstrip("."))
    raise Unavailable("The video's picture could not be made just now (%s): try again in a moment." % found.problem.rstrip("."))


_placeholder = None
_placeholder_guard = threading.Lock()


def placeholder():
    """A small grey picture with a cross, for a photo that cannot be shown: the same bytes every time."""
    global _placeholder
    with _placeholder_guard:
        if _placeholder is None:
            _placeholder = images.placeholder_jpeg()
        return _placeholder
