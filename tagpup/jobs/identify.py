"""What the Faces page keeps of Identify Faces between requests, per library: the grids and
the queue, the matrix of named faces, and how far along a grid being built has got.

Clustering a person's unmatched candidates is expensive (tens of thousands of
512-dimensional vectors for a large library), and the answer only changes when faces
are added or named, so it is cached against a cheap fingerprint of the faces table
rather than recomputed per request (tagpup.store.faces.fingerprint). The reads are
tagpup.services.identify's; this decides when to read again.

One GridCache and one BuildProgress per library, the process's (`grid_caches`, `build_progress`): the routes read
through them and the build ahead (BuildAhead) writes the Unknown Faces grid into the same one, so a click finds what was
built before it. The server kept them in dicts keyed by a thread-local "active library" (docs/findings.md, #44).

One build of a grid at a time (GridCache.one_build): a click that arrives while the build ahead, or another click,
builds the same grid waits for that build and is answered with it.
"""
import collections
import contextlib
import logging
import threading
import time

from tagpup.core import paths, vocabulary
from tagpup.core.per_library import PerLibrary
from tagpup.services import identify

logger = logging.getLogger(__name__)

#: Where faces are shown once they have grouped with nothing, and the cap on them.
UNCLUSTERED_LIMIT = identify.UNCLUSTERED_LIMIT

#: The stages of building a person's grid, and roughly what share of the wait each one
#: is. Taken from measuring the real library, where the whole pass is about a minute:
#: reading the candidates is a second or two, grouping them is most of it, and ranking
#: the leftovers against the person is the next biggest piece.
#:
#: They only have to be close. Their job is to keep the bar moving forward at a
#: believable rate, not to predict the finish.
BUILD_STAGES = (
    ("reading", 0.06),
    ("grouping", 0.70),
    ("suggesting", 0.04),
    ("ranking", 0.14),
    ("building", 0.06),
)


class BuildProgress:
    """How far along each grid being built has got, so the screen can say so instead of
    sitting blank for a minute. Written by the request doing the work and read by a
    status request on another thread. Keyed by what the request called the grid -- the id of
    the person's node (a page that has the person), a bucket's name, or the name an old page
    or an unresolved name sends -- because two people's grids can be built at once."""

    def __init__(self, clock=None):
        self._by_key = {}
        self._clock = clock or time.monotonic

    def report(self, key, stage, fraction, message):
        """`fraction` is progress within the stage, 0 to 1. The overall figure comes
        from the stage weights, so it only ever moves forward. The build's first report
        starts its clock: `seconds` says how long it has run, whoever asked for it."""
        done, step = 0.0, len(BUILD_STAGES)
        for number, (stage_name, weight) in enumerate(BUILD_STAGES, 1):
            if stage_name == stage:
                done += weight * max(0.0, min(1.0, fraction))
                step = number
                break
            done += weight
        before = self._by_key.get(key)
        self._by_key[key] = {
            "name": key,
            "stage": stage,
            "message": message,
            "percent": int(round(done * 100)),
            "step": step,
            "steps": len(BUILD_STAGES),
            "active": True,
            "updated": time.time(),
            "started": before["started"] if before else self._clock(),
        }

    def done(self, key):
        """However a build ended, nothing is being built for this person any more.
        Left behind, a stale entry would keep a progress bar on screen for good."""
        self._by_key.pop(key, None)

    def building(self):
        """Is a grid being built now?"""
        return bool(self._by_key)

    def of(self, key):
        """The progress the status route answers with: what was reported, with `seconds` since the build began, or
        idle."""
        reported = self._by_key.get(key)
        if not reported:
            return {"name": key, "active": False, "percent": 0}
        answer = dict(reported)
        answer["seconds"] = max(0, int(self._clock() - answer.pop("started")))
        return answer


class BuildStopped(Exception):
    """A build given up part-way because its process is ending (BuildAhead.stop): nothing is cached."""


class GridCache:
    """The cached Identify Faces answers of one library, each stamped with the
    fingerprint of the faces table it was read under: "queue", "named_matrix",
    "unnamed_faces" (New Person's) and "matches:<name>" for each grid."""

    def __init__(self):
        self._entries = {}
        self._lock = threading.Lock()
        #: key -> the lock its one build holds (one_build).
        self._builds = {}
        #: key -> the removals (forget_faces) heard while its build ran, applied to what it built (built).
        self._missed = {}
        #: Serializes forget_faces with a build's put, so no removal falls between them.
        self._forgetting = threading.Lock()

    @contextlib.contextmanager
    def one_build(self, key):
        """Held while `key` is built: a second asker waits here for the first build, then finds its answer cached."""
        with self._lock:
            lock = self._builds.setdefault(key, threading.Lock())
        with lock:
            yield

    def hearing(self, key):
        """`key` is being built from a read about to begin: each removal from now on is kept for what it builds."""
        with self._forgetting:
            self._missed[key] = []

    def abandoned(self, key):
        """`key`'s build ended with nothing to cache."""
        with self._forgetting:
            self._missed.pop(key, None)

    def built(self, key, fingerprint, value):
        """Cache what a build read under `fingerprint`, with every removal made while it ran taken out of it, in the
        order they were made (each carries it from the state it began at to the one it left, as forget_faces does). A
        face named while Unknown Faces was being built is not on its cards, and the grid stays stamped with the table
        as it is. What it answers: the grid as cached, or as it would be when the removals wore it thin (dropped)."""
        with self._forgetting:
            missed = self._missed.pop(key, [])
            self.put(key, fingerprint, value)
            for removed, expected, after in missed:
                value = self._forget_in(key, removed, expected, after) or value
        return value

    def keep_only(self, keys):
        """Let go of every entry but `keys`: the idle release (release_caches). How many were let go."""
        with self._lock:
            going = [key for key in self._entries if key not in keys]
            for key in going:
                del self._entries[key]
        return len(going)

    def get(self, key, fingerprint):
        with self._lock:
            entry = self._entries.get(key)
        if entry and entry.get("fingerprint") == fingerprint:
            return entry.get("value")
        return None

    def put(self, key, fingerprint, value):
        with self._lock:
            self._entries[key] = {"fingerprint": fingerprint, "value": value}

    def entry(self, key):
        """The entry itself, {"fingerprint", "value"}, or None: for tests of what a
        write leaves stamped."""
        with self._lock:
            return self._entries.get(key)

    def keys(self):
        with self._lock:
            return list(self._entries)

    def clear(self):
        with self._lock:
            self._entries.clear()

    def drop(self, key):
        """Let go of one entry, before what replaces it is read."""
        with self._lock:
            self._entries.pop(key, None)

    def forget_faces(self, face_ids, expected_fingerprint, fingerprint_after):
        """Take faces out of the cached grids instead of discarding them.

        The per-person grid costs about fifty seconds to build on a real library,
        almost all of it DBSCAN over a hundred thousand candidates. It is cached
        against a fingerprint of the faces table -- which moves the instant anything
        is named or excluded, so every assignment and every ignored cluster threw the
        whole grid away and the next click paid for it again. That is the wrong shape
        for what actually happened: naming ten faces does not change what the other
        hundred thousand look like, it removes ten cards.

        So a removal is applied to the cached payloads, which are then re-stamped with
        `fingerprint_after`. Removals only -- a restored or unnamed face comes back
        into the pool with no cluster to belong to, and working out where it lands is
        the clustering pass itself, so those still invalidate.

        Two things are deliberately left to rebuild on their own: the queue listing,
        now 1.4s, and the named-face matrix, which genuinely changes when somebody is
        named. The suggestions already on the remaining cards keep the scores they
        were drawn with until the next full build; they were computed against a set
        of named faces that has since grown by the handful just assigned, which moves
        a score in the third decimal and never changes which card is in front of you.

        Both fingerprints come from the write itself, read inside its transaction
        (tagpup.store.faces.accounted_write): `expected_fingerprint` as it began and
        `fingerprint_after` just before its commit, so nothing another process wrote
        meanwhile is stamped as accounted for. An entry another write has re-stamped
        no longer carries `expected_fingerprint`, and is left to be rebuilt.
        """
        removed = {int(fid) for fid in face_ids}
        if not removed:
            return

        with self._forgetting:
            # A grid being built read the table at some state of its own: what it builds hears this too (built).
            for missed in self._missed.values():
                missed.append((removed, expected_fingerprint, fingerprint_after))

            # New Person's pool loses the faces too: its rows are masked, not read again
            # (docs/findings.md, #5). Only from the state the write began at, as below.
            pool = self.entry("unnamed_faces")
            if pool and pool.get("fingerprint") == expected_fingerprint:
                self.put("unnamed_faces", fingerprint_after, pool["value"].without(removed))

            for key in self.keys():
                if key.startswith("matches:"):
                    self._forget_in(key, removed, expected_fingerprint, fingerprint_after)

    def _forget_in(self, key, removed, expected_fingerprint, fingerprint_after):
        """forget_faces on the grid cached as `key`: re-stamped without `removed`, or dropped to be rebuilt. The grid it
        leaves (the one it dropped, as it would be), or None when it was none it could carry forward."""
        entry = self.entry(key)
        value = entry.get("value") if entry else None
        if not isinstance(value, dict) or not isinstance(value.get("faces"), list):
            return None

        # Only an entry describing the table as it was a moment ago can be carried
        # forward. An older one was built before something this code knows nothing
        # about changed the pool -- a folder removed, a batch of photos indexed,
        # faces restored -- and those change what the clustering would say, not
        # merely which cards to drop. Left alone, it stays stamped with a
        # fingerprint that no longer matches and is rebuilt on the next request,
        # which is the right answer. Re-stamping it would revive it.
        if entry.get("fingerprint") != expected_fingerprint:
            return None

        faces = value["faces"]
        kept = [f for f in faces if f.get("id") not in removed]
        if len(kept) == len(faces):
            # This person's grid is untouched, but the table moved. Re-stamp it so
            # it stays usable rather than being rebuilt for somebody else's edit.
            self.put(key, fingerprint_after, value)
            return value

        # Survivors of a group that has lost all but one member are no longer a
        # group, and the pile they belong in is the unclustered one.
        stranded_before = sum(1 for f in kept if f.get("cluster_id") == -1)
        kept = dissolve_stranded_clusters(kept)
        shown_unclustered = sum(1 for f in kept if f.get("cluster_id") == -1)
        newly_stranded = shown_unclustered - stranded_before

        gone_unclustered = sum(
            1 for f in faces if f.get("id") in removed and f.get("cluster_id") == -1)
        # Faces that just fell out of a group join the unclustered pool, so they
        # count towards its total as well as towards what is on screen.
        total_unclustered = max(
            0, int(value.get("unclustered_total") or 0) - gone_unclustered + newly_stranded)

        updated = dict(value)
        updated["faces"] = kept
        updated["total_count"] = len(kept)
        updated["unclustered_total"] = total_unclustered
        updated["unclustered_shown"] = shown_unclustered
        updated["has_more"] = total_unclustered > shown_unclustered

        # Unclustered faces are capped, so there can be more waiting behind the
        # ones on screen, and thinning the visible end without bringing the next
        # ones forward shrinks the grid towards empty while faces still need a
        # name. Only a removal that actually took unclustered faces can do that --
        # ignoring a cluster leaves the tail exactly as it was -- and even then it
        # is worth letting the tail wear down before paying for a rebuild, because
        # the rebuild is the whole minute this exists to avoid.
        #
        # An earlier version of this rule asked only whether more faces were
        # waiting, which is true from the moment the grid is built, so every
        # removal rebuilt and the cache never once got used.
        wearing_thin = shown_unclustered < UNCLUSTERED_LIMIT // 2
        if gone_unclustered and total_unclustered > shown_unclustered and wearing_thin:
            with self._lock:
                self._entries.pop(key, None)
            return updated
        self.put(key, fingerprint_after, updated)
        return updated


def dissolve_stranded_clusters(faces):
    """A cluster that has lost all but one member is not a cluster any more.

    Grouping needs `min_samples` faces that resemble each other -- two, here. Take
    faces out of a group and the survivors can fall below that, and re-running the
    clustering is exactly what the cached payload exists to avoid. Measured on this
    library: taking a tenth of the clustered faces out stranded 139 groups this way.

    It matters because of what the screen offers. A group is drawn with its own
    heading and a button that assigns every face under it to one person in a click;
    the Unclustered pile is drawn with a warning that these resembled nothing and
    have to be handled one at a time. A survivor left flying its old group's colours
    would get the first treatment while being, by the rule that built the group, the
    second thing.

    Only shrinking is possible, which is what makes this safe to do by hand. Removing
    faces can lower a neighbour count but never raise one, so a face that was not
    dense enough to anchor a group cannot become dense enough -- groups split, shrink
    and dissolve, and never merge or gain a member. Measured across removals of 10%,
    30% and 50% of the clustered faces: not one merge, and not one face pulled in from
    the unclustered pile.
    """
    survivors = collections.Counter(
        f.get("cluster_id") for f in faces if f.get("cluster_id") != -1)
    stranded = {cid for cid, count in survivors.items() if count < 2}
    if not stranded:
        return faces

    dissolved = []
    for face in faces:
        if face.get("cluster_id") in stranded:
            face = dict(face)
            face["cluster_id"] = -1
            face["cluster_name"] = "Unclustered"
            # Resemblance to the centroid of a group that no longer exists.
            face["similarity"] = 0.0
        dissolved.append(face)
    return dissolved


# ---- The reads, cached -------------------------------------------------------------------

def named_faces(library, cache):
    """(ids, people, matrix) of every named face (tagpup.services.identify.named_faces),
    built once per state of the faces table rather than once per request. Naming or
    excluding a face moves the fingerprint and the matrix is rebuilt, and so does any write
    of a photo (the photos generation): a Date Taken shifted moves its faces' era year."""
    cached = cache.get("named_matrix", identify.decided_stamp(library))
    if cached is not None:
        return cached
    stamp, value = identify.named_faces(library)
    cache.put("named_matrix", stamp, value)
    return value


def decided_faces(library, cache):
    """(ids, people, matrix) of the faces a person decided (tagpup.services.identify.decided_faces),
    for automatch alone. Cached against the faces fingerprint and the photos generation: a
    keyword written or removed changes which faces qualify without touching a face."""
    cached = cache.get("decided_matrix", identify.decided_stamp(library))
    if cached is not None:
        return cached
    stamp, value = identify.decided_faces(library)
    cache.put("decided_matrix", stamp, value)
    return value


def representative_faces(library, cache):
    """{person: face id} of the face most like each person, a person being the id of their node or the name of one no node
    is (tagpup.services.identify
    .representative_faces), cached against the decided matrix's stamp: a rename, a merge,
    an exclusion or a keyword changes it, and nothing else does."""
    stamp = identify.decided_stamp(library)
    cached = cache.get("representatives", stamp)
    if cached is not None:
        return cached
    value = identify.representative_faces(decided_faces(library, cache), named_faces(library, cache))
    cache.put("representatives", stamp, value)
    return value


def face_samples(library, cache):
    """{person: [face ids]} of the faces to show of each person (tagpup.services.identify.face_samples),
    cached against the decided matrix's stamp like representative_faces: one pass over every
    named face, read again when a name, a keyword or an exclusion changes it."""
    stamp = identify.decided_stamp(library)
    cached = cache.get("face_samples", stamp)
    if cached is not None:
        return cached
    value = identify.face_samples(decided_faces(library, cache), named_faces(library, cache))
    cache.put("face_samples", stamp, value)
    return value


def unnamed_faces(library, cache):
    """Every nameless face in play (tagpup.services.identify.UnnamedFaces), read once per
    state of the faces table rather than each time New Person opens; naming or excluding
    faces masks them out (GridCache.forget_faces), anything else reads them again."""
    cached = cache.get("unnamed_faces", identify.fingerprint(library))
    if cached is not None:
        return cached
    # The stale pool goes first: holding it through the read was another 185 MB.
    cache.drop("unnamed_faces")
    stamp, value = identify.unnamed_faces(library)
    cache.put("unnamed_faces", stamp, value)
    return value


def queue(library, cache):
    """The Identify Faces queue (tagpup.services.identify.queue), cached against the
    faces fingerprint and the photos generation."""
    cached = cache.get("queue", identify.decided_stamp(library))
    if cached is not None:
        return cached
    stamp, value = identify.queue(library)
    cache.put("queue", stamp, value)
    return value


def grid(library, cache, progress, name, progress_key=None, stop=None):
    """A person's grid (tagpup.services.identify.grid; `name` is a bucket, or the id of the person's node), from the cache
    when the faces table has not moved since it was built; else built, its progress published under `progress_key` (what
    the request called it; `name` as text) from here until it is done, and cached. One build of a grid at a time: an ask
    while it is built waits for that build (GridCache.one_build) and is answered from the cache, or builds it again when
    the faces table moved meanwhile in a way the cached grid cannot follow (a face put back). `stop()`, true when the
    build is to be given up (its process is ending), is asked at each step: BuildStopped, nothing cached."""
    key = "matches:%s" % name
    shown = str(name) if progress_key is None else progress_key
    cached = cache.get(key, identify.fingerprint(library))
    if cached is not None:
        return cached
    with cache.one_build(key):
        # The build this waited for -- the one ahead of the click, another click -- left it here.
        cached = cache.get(key, identify.fingerprint(library))
        if cached is not None:
            return cached

        def report(stage, fraction, message):
            if stop is not None and stop():
                raise BuildStopped()
            progress.report(shown, stage, fraction, message)

        # Nothing was cached, so this is the slow path: reading every candidate and
        # grouping it. Say so, from here until the answer goes out.
        cache.hearing(key)
        try:
            stamp, value = identify.grid(library, name, lambda: named_faces(library, cache), on_progress=report)
            if stop is not None and stop():
                raise BuildStopped()        # stopped after its last report: nothing cached after a stop
        except BaseException:
            cache.abandoned(key)
            raise
        finally:
            progress.done(shown)
        return cache.built(key, stamp, value)


# ---- The process's caches, and the grid built before anyone asks ---------------------------------

#: Each library's cached Identify Faces answers and the progress of each grid being built: the process's, read by the
#: routes (tagpup.web.face_routes, tagpup.web.faces_page_routes) and written by them and by the build ahead.
grid_caches = PerLibrary(lambda library: GridCache())
build_progress = PerLibrary(lambda library: BuildProgress())

#: The grid built ahead of the click: Unknown Faces, the bucket that takes a minute and more on a real library (69,563
#: faces in 14,005 photos on photo_index, 2026-12-12), asked for as the page asks for it (by the bucket's name).
AHEAD = vocabulary.BUCKETS["unknown"]
AHEAD_KEY = "matches:%s" % AHEAD


def build_ahead(library, cache, progress, stop=None):
    """Build `library`'s Unknown Faces grid before anyone asks: the route's own call (grid), into `cache` (the library's
    GridCache, the one the routes read), its progress published in `progress` under the bucket's name as the page polls
    it. A grid cached and in step is left as it is. Needs no turn on the graphics card: it reads stored vectors and
    groups them on the processor."""
    return grid(library, cache, progress, AHEAD, stop=stop)


def release_caches():
    """The idle release of Identify Faces' caches (tagpup.web.faces_page_routes.idle_caches): every library's queue,
    matrices and grids let go but the grid built ahead, which is what spares the click its minute; New Person's pool
    has a release of its own. How many entries were let go: 0 when only the grids ahead were held."""
    return sum(cache.keep_only((AHEAD_KEY,)) for cache in grid_caches.values())


class BuildAhead:
    """The Unknown Faces grid of each library built on a thread of its own, one library at a time: a background task
    (tagpup.runtime.BACKGROUND). Asked (`ask`) after the server starts (every library of the home), when a library's index
    queue has nothing left waiting (IndexQueue's on_idle: once for a batch of folders), when its migration at start ends,
    and after the server's own face writes (tagpup.web.face_routes, the History's undo, Name faces from tags). Asked again
    while it builds, a library is built once more after; asked twice while it waits, once: repeated writes coalesce. A
    library whose index queue is busy, or which is being migrated, is passed over: its queue's end, or its migration's,
    asks it again. A library whose root this machine does not place is one line in the log; one that cannot be read is
    logged and passed over: its click builds it, and says why if it fails.

    Never busy: what it builds is a cache, and an update need not wait for it. Its stop sets the stop and returns at once,
    never joining the thread: the thread is a daemon, reads only, and the build hears the stop at its next progress report
    (each block of grouping and of ranking), gives up (BuildStopped) and caches nothing after it."""

    def __init__(self, libraries, caches, progress, indexing, updating):
        """`libraries()` the home's, asked as it starts; `caches` and `progress` each library's GridCache and
        BuildProgress (PerLibrary), which the routes read; `indexing(library)` whether its index queue is busy,
        `updating(library)` whether it is being migrated: handed in by the Runtime that holds the task."""
        self._libraries = libraries
        self._caches = caches
        self._progress = progress
        self._indexing = indexing
        self._updating = updating
        self._lock = threading.Lock()
        self._wanted = []
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        with self._lock:
            if self._thread is not None:
                return self._thread
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._stop,), name="BuildAheadThread", daemon=True)
        for library in self._libraries():
            self.ask(library)
        self._thread.start()
        return self._thread

    def ask(self, library):
        """Build `library`'s grid when its turn comes; nothing while the task is not running (a CLI, a test's runtime)."""
        with self._lock:
            if self._thread is None:
                return
            if all(each.key != library.key for each in self._wanted):
                self._wanted.append(library)
            self._wake.set()

    def waiting(self):
        """The libraries waiting for their build, in turn."""
        with self._lock:
            return list(self._wanted)

    def stop(self, timeout=None):
        """Give the build up at its next report, without waiting for it (the class's docstring): True, stopped. A click
        waiting on that build (GridCache.one_build) builds the grid itself, inside the drain's deadline."""
        with self._lock:
            self._thread = None
            self._wanted = []
            self._stop.set()
            self._wake.set()
        return True

    def busy(self):
        return False

    def _run(self, stop):
        while not stop.is_set():
            self._wake.wait()
            with self._lock:
                library = self._wanted.pop(0) if self._wanted else None
                if not self._wanted:
                    self._wake.clear()
            if library is None or stop.is_set():
                continue
            if self._updating(library):
                logger.info("The Unknown Faces grid of %s waits for the library's migration to end.", library.name)
                continue
            if self._indexing(library):
                continue        # its index queue asks again when nothing is left waiting
            started = time.monotonic()
            try:
                value = build_ahead(library, self._caches.of(library), self._progress.of(library), stop=stop.is_set)
            except BuildStopped:
                logger.info("The Unknown Faces grid of %s was not built ahead: the server is ending.", library.name)
                return
            except paths.UnmappedRoot as why:
                logger.warning("The Unknown Faces grid of %s was not built ahead: %s", library.name, why)
                continue
            except Exception:
                logger.exception("The Unknown Faces grid of %s could not be built ahead", library.name)
                continue
            logger.info("The Unknown Faces grid of %s is ready: %d card(s), %.1f s.", library.name,
                        len((value or {}).get("faces") or ()), time.monotonic() - started)
