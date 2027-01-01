"""The thumbnail cache: a photo's small picture, made once and kept (docs/ARCHITECTURE.md, phase 9a-2).

Browsing the whole library shows thousands of photos at once, and a thumbnail made on every request
(`photos.page_copy`, still there for the folder view) decoded each photo's file again every time. Here
a photo's thumbnail is a file in `<library folder>/cache/<library>/thumbs` (`Library.thumbs`), made on
the first ask and served from then on. DERIVED: the owner decided it is not bounded (about 20-40 KB
a photo, 1.5-3 GB for photo_index), and nothing in it is the only copy of anything.

* **What an entry is keyed by** (tagpup.files.thumbs): the photo's id, a short hash of the path its ROW
  holds -- so a photo moved to another root place (the map changed, no row did) keeps its entries, and an id
  handed out again after a restore never serves another photo's picture -- and the stamp (modified time and
  size) of the file it was made from, read from the file at each ask. A file changed is a new entry and the
  old one is deleted as it is made; a photo renamed likewise.
* **Made on first ask**, by the request that asked, or ahead of time by `warm` (the CLI's `thumbs warm`).
  Two requests for one photo at once make it once: one waits for the other's lock and finds the entry.
  Another process making it too -- warm while the server runs -- is harmless: each writes the whole
  entry to a temporary file and renames it over the name.
* **Never by a schedule.** An entry goes when the code that takes its photo away says so (`forget`, from
  the services that delete a photo or remove a folder: event-driven, as everything here is), and `sweep`,
  called by what removes photos in bulk, takes any that remain for a photo that is no longer there or is
  somewhere else.
* **A damaged photo** (one that does not decode) is answered a placeholder, and nothing is kept for it. It is
  remembered in this process for as long as its stamp does not change, so a damaged file is not decoded again for
  each of the thousand cards that ask. Nothing is written to the library for it.
* **A cache that cannot be written** (folder missing and not makeable, read-only, disk full) costs
  only the cache: the thumbnail is made and answered, not kept, and the first time is logged. A file that cannot
  be read is `Unavailable`, a sentence, never a traceback and never a placeholder that looks like a verdict.
* **A clip** (a row of kind 'video') is drawn by its poster frame, the sharpest of five that is not dark, through ffmpeg
  (tagpup.files.thumbs.poster), never by Pillow (a decode that fails reads the whole file, and a clip can be gigabytes),
  and kept as a photo's thumbnail is; warming makes them too. ffmpeg is found by the caller (`find_ffmpeg`, the entry
  point's tagpup.config.locate_ffmpeg: config is not this layer's), asked only for a clip, so an install is seen without
  a restart. At most thumbs.POSTER_RUNS ffmpeg runs at once in a process, each within thumbs.POSTER_SECONDS (then killed
  with its tree; warm gives thumbs.WARM_POSTER_SECONDS, nothing waits on it). ffmpeg is a prerequisite: the server and
  the CLI's warm do not start without it (tagpup.config.ffmpeg_problem). Gone after the start-up check (uninstalled
  while the server runs): the UNREADABLE placeholder, nothing kept or remembered, said once in the log with the
  winget install. A clip ffmpeg cannot read (cut short, not a video): the UNREADABLE placeholder, remembered
  by its stamp as a damaged photo is. A poster past its deadline is the moment's, not the file's: Unavailable
  (503), nothing remembered, and `warm` counts it as "too_long", never damaged. A server stopped while a poster is made leaves its ffmpeg child to end by itself
  (thumbs.poster); nothing half made is kept.
"""
import logging
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor

from tagpup.core import paths
from tagpup.core.result import NotFound, Unavailable
from tagpup.files import images, shares, thumbs
from tagpup.store import db
from tagpup.store import library_view as store_view
from tagpup.store import photos as store_photos
from tagpup.store import roots as store_roots

logger = logging.getLogger(__name__)

#: What a thumbnail's entry is, for the page to read.
OK, DAMAGED, UNREADABLE, LAST_KNOWN = "ok", "damaged", "unreadable", "last known"

#: What a thumbnail of a photo or a clip is.
KINDS = (OK, DAMAGED, UNREADABLE, LAST_KNOWN)

#: What warming says of a thumbnail it made and could not keep.
UNWRITABLE = "unwritable"

#: What warming says of a clip whose poster passed the deadline: the moment's, retried by the next run.
TOO_LONG = "too long"

#: What warming says of a photo it did not make because the cache could not be written.
SKIPPED = "skipped"

#: What a thumbnail an average entry weighs when nothing is cached yet to say, in bytes: the owner's estimate.
ASSUMED_BYTES = 30_000

#: Photos `warm` reads from the library at once, and decodes at once (threads: Pillow decodes outside the GIL).
BATCH = 500
WORKERS = 4


class Thumb:
    """One answer: `content` (JPEG bytes), `kind` (one of KINDS), `etag` (names this picture: None for a
    placeholder), `mtime` (the file's, None when it is not there), `kept` -- whether it is in the cache -- and
    `unwritable`: not kept because the cache could not be written (a picture not kept because its file could not be
    looked at again, or had changed, is not that). `copy`, set by serve: `content` as the images.Copy of a photo (its
    long side and the photo's, what photos.full_size asks), None for a placeholder or a clip's poster frame."""

    def __init__(self, content, kind, etag=None, mtime=None, kept=False, unwritable=False):
        self.content, self.kind, self.etag, self.mtime, self.kept = content, kind, etag, mtime, kept
        self.unwritable, self.copy = unwritable, None

    def is_version(self, version):
        """Is `version` -- the mtime a page was told of the file, in its url -- the file's (store.photos.same_mtime)?"""
        return store_photos.same_mtime(version, self.mtime)


# ---- Where a photo's entry is ---------------------------------------------------------------

def _hash_of(row_path):
    """The hash of a row's path, as the cache keys it: without case where the filesystem has none."""
    return thumbs.short_hash(store_roots.path_order(row_path))


def url(photo_id, mtime=None):
    """The URL a page asks a photo's thumbnail at, relative to the library (the page puts the library in front
    of /api/): by id, with the stamp the browser may cache it by (`v`: the photo's modified time as the row
    holds it) and `m`, thumbs.MADE: a picture made another way is another address."""
    return ("/api/photo-thumb?id=%d" % photo_id + ("&v=%s" % repr(float(mtime)) if mtime is not None else "")
            + "&m=%d" % thumbs.MADE)


def _look(library):
    return db.connect(db.readonly_uri(library.path), uri=True)


# ---- Making one ---------------------------------------------------------------------------------

#: Locks, one for each of a few dozen stripes of the entries: two requests for one photo wait for one another
#: and the second finds what the first made.
_locks = [threading.Lock() for _ in range(64)]

#: {(the library's cache folder, photo id, mtime ms, size): the kind of placeholder} of photos found not to
#: decode, as the process has them (two libraries have the same ids): bounded, so a library of broken files does not grow it without end.
_undecodable = {}
_undecodable_guard = threading.Lock()
UNDECODABLE_MOST = 5000

#: The cache folders this process has said it could not write, and whether it has said ffmpeg is missing.
_warned = set()
_NO_FFMPEG = "no ffmpeg"


def _remember_undecodable(key, kind):
    with _undecodable_guard:
        if len(_undecodable) >= UNDECODABLE_MOST:
            _undecodable.clear()
        _undecodable[key] = kind


def _warn_once(root, why):
    if root not in _warned:
        _warned.add(root)
        logger.warning("The thumbnail cache %s cannot be written (%s): thumbnails are made for each request until it can.",
                       root, why)


def _draw(kind, path, find_ffmpeg, seconds=None):
    """The JPEG bytes of the thumbnail of the file at `path`, a row of `kind` (photos.kind): a clip's poster frame, a
    photo's decode. Raises what thumbs.render and thumbs.poster raise, and NoFfmpeg."""
    if kind != "video":
        return thumbs.render(path)
    tools = find_ffmpeg()
    if tools.problem:
        raise NoFfmpeg(tools.problem)
    return thumbs.poster(path, tools, seconds)


class NoFfmpeg(Exception):
    """The machine has no ffmpeg (tagpup.config.FFMPEG_MISSING, the sentence that names the winget install)."""


def _make(root, photo_id, row_path, path, stamp, kind, find_ffmpeg, seconds=None):
    """The Thumb of the photo or clip (`kind`) at `path` whose file has `stamp` (mtime, size): from the cache, else
    made now and kept (a clip's poster within `seconds`, thumbs.POSTER_SECONDS when None). Raises Unavailable when the
    file cannot be read, thumbs.TookTooLong (an Unavailable) when a poster passed its deadline: neither is remembered."""
    path_hash = _hash_of(row_path)
    mtime, size = stamp
    etag = thumbs.etag_of(photo_id, path_hash, mtime, size)
    found = thumbs.read(root, photo_id, path_hash, mtime, size)
    if found is not None:
        return Thumb(found, OK, etag, mtime, kept=True)
    key = (root, photo_id, thumbs.stamp_key(mtime), size)
    with _undecodable_guard:
        known = _undecodable.get(key)
    if known is not None:
        return Thumb(thumbs.placeholder(), known)
    with _locks[photo_id % len(_locks)]:
        found = thumbs.read(root, photo_id, path_hash, mtime, size)
        if found is not None:
            return Thumb(found, OK, etag, mtime, kept=True)
        try:
            made = _draw(kind, path, find_ffmpeg, seconds)
        except NoFfmpeg as why:   # not remembered: an install is seen at the next ask
            if _NO_FFMPEG not in _warned:
                _warned.add(_NO_FFMPEG)
                logger.warning("Videos are shown a placeholder for want of ffmpeg: %s.", why)
            return Thumb(thumbs.placeholder(), UNREADABLE)
        except thumbs.NoPoster as why:
            logger.info("No poster of video %d: %s", photo_id, why.problem)
            _remember_undecodable(key, UNREADABLE)
            return Thumb(thumbs.placeholder(), UNREADABLE)
        except images.Unreadable:
            _remember_undecodable(key, DAMAGED)
            return Thumb(thumbs.placeholder(), DAMAGED)
        except OSError as why:
            raise Unavailable("The photo's file could not be read just now (%s): try again in a moment." % (
                why.strerror or type(why).__name__)) from why
        except Unavailable:   # a clip that cannot be reached just now (thumbs.poster): no verdict, try again
            raise
        except Exception as why:   # a picture Pillow gives up on in some way that is not damage: no verdict
            logger.warning("Could not make a thumbnail of photo %d: %s", photo_id, why)
            _remember_undecodable(key, UNREADABLE)
            return Thumb(thumbs.placeholder(), UNREADABLE)
        # The file changed while it was decoded: what was made is a picture of neither state, and is not kept.
        again = shares.stamp_of(path)
        kept = unwritable = False
        if again == stamp:
            try:
                thumbs.write(root, photo_id, path_hash, mtime, size, made)
                kept = True
            except OSError as why:
                unwritable = True
                _warn_once(root, why.strerror or type(why).__name__)
        return Thumb(made, OK, etag if kept else None, mtime, kept=kept, unwritable=unwritable)


def serve(library, photo_id, find_ffmpeg, withheld=None):
    """The Thumb of photo `photo_id` of `library` (a clip's: its poster frame; `find_ffmpeg`, tagpup.config.locate_ffmpeg,
    is asked only for a clip). Raises NotFound -- with its sentence -- for an id the library has no photo of, or one
    whose file is not there and was never shown; Unavailable when the file cannot be reached; paths.RootsError for a
    photo under a root this machine does not place. A photo a viewer is not shown (`withheld`, photos.photo_path's) is no
    photo to them, and so is one in the TagPup bin (paths.in_bin). A photo's thumbnail, made now or kept, carries its `copy` (images.kept_copy: its side from its
    header, the photo's from its row), so what is sent is counted by the rule every copy is (photos.full_size)."""
    # An id SQLite cannot hold names no photo: a sentence, not an overflow.
    row = None
    if 0 < photo_id < 2 ** 63:
        conn = _look(library)
        try:
            row = None if store_view.withholds(conn, withheld, photo_id) else store_photos.thumb_row(conn, photo_id)
        finally:
            conn.close()
    if row is None:
        raise NotFound("There is no photo %d in this library." % photo_id)
    if paths.in_bin(row.path):        # a row an older TagPup made in a kept folder: neither its file nor a kept thumb
        raise NotFound(paths.IN_THE_BIN)
    root = library.thumbs
    stamp = shares.reachable_stamp(row.path, "video" if row.kind == "video" else "photo")
    if stamp is None:
        last = thumbs.newest(root, photo_id, _hash_of(row.row_path))
        if last is None:
            raise NotFound("The file of photo %d (%s) is not there, and no thumbnail of it was kept." % (
                photo_id, os.path.basename(row.path)))
        thumb = Thumb(last, LAST_KNOWN)
    else:
        thumb = _make(root, photo_id, row.row_path, row.path, stamp, row.kind, find_ffmpeg)
    if row.kind == "photo" and thumb.kind in (OK, LAST_KNOWN):   # a clip's poster frame is never the clip: a view
        thumb.copy = images.kept_copy(thumb.content, row.size)
    return thumb


# ---- Taking one away -----------------------------------------------------------------------------

def forget(library, photo_ids):
    """Delete the entries of the photos `photo_ids`, which have left the library, under both of the cache's roots (a
    clip's playable copy too, Library.playable): called by the services that take a photo away -- the Delete's settle,
    a removed folder, sync's removal of a row -- with the ids read before the rows went. Never raises: a cache that
    cannot be cleared holds files nothing will serve (the id's rows are gone), which `sweep` takes. Returns the entries
    deleted."""
    removed = 0
    for photo_id in photo_ids:
        try:
            removed += thumbs.remove(library.thumbs, photo_id)[0] + thumbs.remove_copies(library.playable, photo_id)
        except OSError as why:
            logger.warning("Could not delete the thumbnail of photo %d: %s", photo_id, why)
    return removed


def kept(library, rows):
    """{photo id: thumbnail bytes} of the photos `rows` names ({photo id: the path its row holds}) whose thumbnail the
    cache keeps: the newest entry of each, whatever its file's stamp now (thumbs.newest), so no file is looked at -- a
    photo on a share that is away is answered from the cache as when it was there. One with none kept is left out;
    nothing is made (Picked for you, tagpup.services.albums.suggest, scores it without). Each shard listed once a call."""
    return thumbs.newest_each(library.thumbs, {photo_id: _hash_of(row_path) for photo_id, row_path in rows.items()})


def ids_of(library, folder):
    """The ids of the photos under `folder` as the library holds them now: read before the folder's rows go, to say to
    `forget` afterwards (a photo's own Delete reads its id in its plan: tagpup.services.photos.plan_deletes). A library
    that cannot be read has none to name."""
    try:
        conn = _look(library)
    except Exception:
        return []
    try:
        return store_photos.ids_under(conn, folder)
    except Exception as why:
        logger.warning("Could not find the photos whose thumbnails go: %s", why)
        return []
    finally:
        conn.close()


def sweep(library):
    """Delete every entry of a photo the library does not hold, or holds at another path, and the
    temporary files a crashed writer left: what is called after photos are removed in bulk. One read
    of every photo's id and path. Returns {"removed", "bytes", "temporaries"}; zeros for a cache that is
    not there."""
    root = library.thumbs
    if not os.path.isdir(root):   # unbounded: the thumbnail cache, a folder of this PC's
        return {"removed": 0, "bytes": 0, "temporaries": 0}
    conn = _look(library)
    try:
        held = store_photos.row_paths(conn)
    finally:
        conn.close()
    hashes = {}
    removed = size = 0
    for photo_id, path_hash, _mtime, _size, entry, length in list(thumbs.entries(root)):
        row_path = held.get(photo_id)
        if row_path is not None:
            if photo_id not in hashes:
                hashes[photo_id] = _hash_of(row_path)
            if hashes[photo_id] == path_hash:
                continue
        try:
            os.remove(entry)
            removed, size = removed + 1, size + length
        except OSError:
            continue
    return {"removed": removed, "bytes": size, "temporaries": thumbs.sweep_temporaries(root)}


def clear(library):
    """Delete the whole cache of `library`, both of its roots (the thumbnails and the playable copies): it has been
    deleted, or made again from nothing. Returns whether a cache was there."""
    found = False
    for root in (library.thumbs, library.playable):
        if os.path.isdir(root):   # unbounded: the cache, a folder of this PC's
            shutil.rmtree(root, ignore_errors=True)
            found = True
    return found


def forget_copies(library, photo_ids):
    """Delete the playable copies of the clips `photo_ids` (Library.playable), which stay in the library: a clip
    replaced by its converted copy (tagpup.services.convert). Never raises. Returns the copies deleted."""
    removed = 0
    for photo_id in photo_ids:
        try:
            removed += thumbs.remove_copies(library.playable, photo_id)
        except OSError as why:
            logger.warning("Could not delete the playable copy of photo %d: %s", photo_id, why)
    return removed


# ---- Filling it ahead of time ------------------------------------------------------------------

def warm(library, find_ffmpeg, folder=None, limit=None, apply=False, progress=None, workers=WORKERS):
    """Make the thumbnails of the library's photos and clips (a clip's: its poster frame; `find_ffmpeg`,
    tagpup.config.locate_ffmpeg, asked once) -- those under `folder`, at any depth, or all -- that have none for
    their file as it is now: a dry run unless `apply`, which only counts. `limit` stops after that many are
    made (a run can be repeated: what is there is found there, and the walk goes on from it). Reads the library
    and the files, writes only the cache.

    Returns {"photos": looked at (clips with them), "present": already cached, "to_make": without one, "made", "posters":
    of them, the clips', "damaged": not
    decoded (found not to), "missing": file not there, "failed": file not reachable, "too_long": clips whose poster
    passed thumbs.WARM_POSTER_SECONDS (the moment's, not damage: the next run tries them again),
    "unwritable": made and not kept (the cache cannot be written), "away": the shares found away (each asked once, its photos
    not walked: "skipped_away" counts them), "stopped_unwritable": the first unwritable cache ended the run, "swept": entries of photos the library no longer
    holds, deleted (with --apply only), "bytes_cached": what the cache holds before, "bytes_made", "estimate": bytes the missing ones would take
    (from the average entry, ASSUMED_BYTES when none is cached), "stopped": the limit was reached}. `progress`
    is called with the counts so far after each batch."""
    root = library.thumbs
    held, bytes_cached = thumbs.usage(root)
    average = bytes_cached // held if held else ASSUMED_BYTES
    tools = find_ffmpeg()
    counts = {"photos": 0, "present": 0, "to_make": 0, "made": 0, "posters": 0,
              "damaged": 0, "missing": 0, "failed": 0, "too_long": 0,
              "unwritable": 0, "away": [], "skipped_away": 0,
              "stopped_unwritable": False, "bytes_cached": bytes_cached, "bytes_made": 0, "estimate": 0, "stopped": False, "average": average}
    conn = _look(library)
    try:
        walk, stop = shares.Walk(), threading.Event()
        counts["away"] = walk.away
        after = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while not counts["stopped"]:
                batch = store_photos.thumb_rows(conn, folder, after, BATCH)
                if not batch:
                    break
                after = batch[-1][0]
                jobs = []
                for photo_id, row_path, path, kind, _size in batch:
                    counts["photos"] += 1
                    stamp = walk.stamp_of(path)   # a share found away is asked once, its photos skipped
                    if stamp is shares.UNANSWERED:
                        counts["skipped_away"] = walk.skipped
                        continue
                    if stamp is shares.CANNOT_READ:
                        counts["failed"] += 1
                        continue
                    if stamp is None:
                        counts["missing"] += 1
                        continue
                    path_hash = _hash_of(row_path)
                    if os.path.isfile(thumbs.entry_path(root, photo_id, path_hash, *stamp)):   # unbounded: the cache
                        counts["present"] += 1
                        continue
                    counts["to_make"] += 1
                    counts["estimate"] += average
                    if apply and (limit is None or counts["made"] + len(jobs) < limit):
                        jobs.append((photo_id, row_path, path, stamp, kind))
                results = pool.map(lambda job: _warm_one(root, *job, lambda: tools, stop), jobs)
                for job, result in zip(jobs, results):
                    if result is None:
                        counts["failed"] += 1
                    elif result == SKIPPED:
                        continue
                    elif result == UNWRITABLE:
                        counts["unwritable"] += 1
                        counts["stopped_unwritable"] = True
                    elif result == TOO_LONG:
                        counts["too_long"] += 1
                    elif result in (DAMAGED, UNREADABLE):
                        counts["damaged"] += 1
                        counts["to_make"] -= 1
                    else:
                        counts["made"] += 1
                        counts["posters"] += job[4] == "video"
                        counts["bytes_made"] += result
                if limit is not None and counts["made"] >= limit:
                    counts["stopped"] = True
                if stop.is_set():
                    break   # the cache cannot be written: decoding the rest would only be thrown away
                if progress is not None:
                    progress(dict(counts))
    finally:
        conn.close()
    counts["swept"] = 0
    if apply:
        # The explicit maintenance also takes what nothing owns: entries of photos taken out of the library by
        # something that did not say so (a restore, a delete outside the services), and a crashed writer's files.
        counts["swept"] = sweep(library)["removed"]
    return counts


def _warm_one(root, photo_id, row_path, path, stamp, kind, find_ffmpeg, stop):
    """Make one entry for `warm`: its size in bytes, or DAMAGED / UNREADABLE for a picture that does not decode,
    UNWRITABLE for one made and not kept because the cache could not be written (which sets `stop`: the rest are
    SKIPPED, not decoded), or None when the file could not be read, or could not be looked at again once it was
    decoded (a share that stopped answering, a file that changed: the next run makes it), or TOO_LONG for a clip whose
    poster passed even warm's deadline."""
    if stop.is_set():
        return SKIPPED
    try:
        made = _make(root, photo_id, row_path, path, stamp, kind, find_ffmpeg, thumbs.WARM_POSTER_SECONDS)
    except thumbs.TookTooLong:
        return TOO_LONG
    except Unavailable:
        return None
    if made.kind != OK:
        return made.kind
    if made.unwritable:
        stop.set()
        return UNWRITABLE
    if not made.kept:
        return None
    return len(made.content)


def stats(library):
    """(thumbnails, their bytes, playable copies, their bytes) the library's cache holds now: 35 4K copies are
    gigabytes on this PC's disk (docs/plans/hevc-playable-copy.md)."""
    return thumbs.usage(library.thumbs) + thumbs.copies_usage(library.playable)

