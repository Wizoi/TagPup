"""Which version answers, whether the server takes new work, and letting the work under
way finish before a launch or an install moves it onto a new version (docs/ARCHITECTURE.md,
"Updating a running server").

When a newer commit has been installed, the launcher asks the server to drain --
POST /api/server/drain, with the token in the server's record (`launcher_token`) -- and
moves it onto the new version only once the drain says it is done:

- A drain is refused at once, taking nothing away, while work runs beside the requests:
  a Suggest run, an index, a recurring job (the background tasks' busy(), tagpup.runtime),
  but a job that `stops` (Job.stops: the picture review) is busy only once asked to stop;
  and, asked for a quiet moment (`quiet`), while a request of somebody using the app ended
  that many seconds ago, or one is still in flight: at this PC any request, at the remote doors one whose session the
  Door named a person (`seen`; a request no person made resets nothing). The launcher asks
  again later. An update the launcher asks for never interrupts a write.
- Otherwise the server stops taking new work: each new request is answered 503 with
  Retry-After, which the pages wait out and send again (web/common/api.js). The
  background tasks are stopped, and the requests already in flight -- a journaled write
  among them -- are let finish. A batch of photo files (tagpup.services.batches) is asked to
  stop: it ends after its chunk, what it wrote applied and in History, and is started again
  by the person; one that waited is never begun. So is a video made ready to play, whoever asked
  (tagpup.services.clip_makings: a held clip in review): its ffmpeg stopped, made again at the next ask; one asked
  while the drain waits makes nothing until the server takes work again.
- When nothing is in flight and nothing runs, it is drained, and the launcher stops it.
  When the deadline passes first, it takes work again, and says what it waited for.

The token comes only from this machine (tagpup.launcher); drained, the launcher ends the
server and serves in its place.

A server drained and never stopped -- its launcher gone -- takes work again after
LEFT_DRAINED. GET /api/server says which version answers, which the Settings page shows, and every
response says it in X-TagPup-Version, by which a page left open learns that the server
was replaced (web/common/api.js).
"""
import hmac
import logging
import threading
import time
from typing import NamedTuple, Optional

from flask import Blueprint, current_app, jsonify, request

from tagpup.jobs import naming_faces as naming_faces_jobs
from tagpup.jobs import suggestions as suggestion_jobs
from tagpup import launcher
from tagpup import runtime as runtimes
from tagpup.services import batches
from tagpup.services import clip_makings
from tagpup.services import job_runs
from tagpup.services import libraries as library_actions
from tagpup.web import responses

logger = logging.getLogger(__name__)

#: The header on a refusal while draining, which tells a page to wait and send again.
UPDATING_HEADER = "X-TagPup-Updating"

#: How long a drain waits by default, and at most, for what is in flight.
DRAIN_SECONDS = 120
MAX_DRAIN_SECONDS = 1800

#: A drained server not stopped in this long takes work again: its launcher is gone.
LEFT_DRAINED = 180

#: The paths answered while draining, and not counted as work: asking how the server
#: is, and the drain itself -- as the gate sees them, before the library's middleware
#: takes /<library> off the path.
#:
#: The bare status (/api/server) is the launcher's. The pages ask it
#: under their library's address (/<library>/api/server: the Settings page's version, and
#: api.js's probe after an /api/ image failed), and that one is NOT exempt, on purpose:
#: while the server drains it is turned away 503 with X-TagPup-Updating, which is how the
#: probe learns the server is away. The drain is exempt under any library's address
#: too: counted, a drain would wait for itself.
STATUS, DRAIN = "/api/server", "/api/server/drain"
EXEMPT = frozenset({STATUS, DRAIN})


#: What only watches the server: the Activity page and its reads (tagpup.web.activity_routes),
#: which it asks every few seconds while open. Counted in flight like any request, but not
#: as somebody using the app: an open Activity page would otherwise never leave the
#: update its quiet moment (the drain's `quiet`), and hold it back for an hour.
WATCHING = ("/activity/", "/api/activity/")


def only_watches(method, path):
    """Is a request of `method` for `path`, as the gate sees it, a read that only watches?"""
    return method in ("GET", "HEAD") and path.startswith(WATCHING)


def exempt(path):
    """Is `path`, as the gate sees it, answered while draining and not counted as work?"""
    if path in EXEMPT:
        return True
    # A URL's path, not a tag: what follows its first part, "/<library>".
    second = path.find("/", 1)
    return second > 0 and path[second:] == DRAIN

UPDATING_MESSAGE = "TagPup is moving to a new version; this is sent again in a moment."


#: What a piece of work under way is (Work.kind). The drain tells a batch of photo files and a video's making
#: (clip_makings), which it asks to stop, from the rest, which it waits for, by its kind.
INDEX, SUGGEST, NAMING, BATCH, MIGRATING, SYNC = "index", "suggest", "naming", "batch", "migrating", "sync"
MAKING = "making"
#: The kinds a drain asks to stop rather than refuses beside.
STOPPED_BY_A_DRAIN = (BATCH, MAKING)
#: The kinds an unattended update's drain asks to stop (drain_unattended): a bulk edit the owner began is waited for.
STOPPED_BY_AN_UPDATE = (MAKING,)

#: Which requests in flight a drain waits for (Lifecycle.drain's `requests`): EVERY one (the launcher's drain: somebody
#: at this PC asked for it); or A_PERSONS only (an update nobody started: a request no person made -- a scanner at the
#: public address, a link's visitor, a guest's drop -- is cut by the switch's end).
EVERY, A_PERSONS = "every", "a person's"


class Work(NamedTuple):
    """One piece of work under way in this process: its `kind`, the name of the library it is for (None for what is
    counted for the process: the naming of faces, the batches, the startup migrations) and the sentence that says it."""
    kind: str
    library: Optional[str]
    sentence: str


def under_way(queues, watcher=None):
    """The one list of what runs in this process beside its requests: [Work]. Each index queue busy (or its last run's
    end waiting for the library) and each Suggest run by its library, the naming of faces, the batches of photo files and the startup migrations (#664) counted, and
    the sync of `watcher` (the folder watcher this process runs, Lifecycle.watcher), when it is given. A drain reads it
    (long_work), and so do the Activity page, the roots' moves and Name faces from tags (Lifecycle.under_way)."""
    found = [Work(INDEX, queue.library, "an index run is running or queued")
             for queue in queues.values() if queue.busy()]
    # An index whose end waits for the library, after its queue is idle (#2200): once per library with an index.
    indexed = {work.library for work in found}
    found += [Work(INDEX, name, "an index's end waits for the library")
              for name in job_runs.ends_waiting() if name not in indexed]
    found += [Work(SUGGEST, run["library"], "Suggest is running") for run in suggestion_jobs.under_way()]
    naming = naming_faces_jobs.running()
    if naming:
        found.append(Work(NAMING, None, "%d naming of faces from tags" % naming))
    found += [Work(BATCH, None, sentence) for sentence in batches.sentences()]
    making = clip_makings.running()
    if making:
        found.append(Work(MAKING, None, "%d video(s) made ready to play" % making))
    bringing = library_actions.bringing_up_to_date()
    if bringing:
        found.append(Work(MIGRATING, None, "bringing %d library(ies) up to date" % bringing))
    syncing = watcher.status()["syncing"] if watcher is not None else None
    if syncing:
        found.append(Work(SYNC, syncing["library"], "a sync is running"))
    return found


#: The kinds a drain says counted over every library, and how.
COUNTED = {SUGGEST: "%d Suggest run(s)", INDEX: "indexing in %d library(ies)"}


def long_work(queues):
    """The work under way in this process beside its requests, by what it is: what a drain will not interrupt, [Work],
    the runs of one kind counted together (COUNTED); the index queues are `queues` (the runtime's, Lifecycle's). The
    folder watcher's sync is its background task's (Lifecycle.busy)."""
    found = under_way(queues)
    counted = []
    for kind, said in COUNTED.items():
        count = sum(1 for work in found if work.kind == kind)
        if count:
            counted.append(Work(kind, None, said % count))
    return counted + [work for work in found if work.kind not in COUNTED]


def running_for(library):
    """What runs for `library` in this process, as sentences (Lifecycle.under_way): what a move of a root and Name faces
    from tags are refused beside."""
    return [work.sentence for work in _lifecycle().under_way(library)]


class _Visit:
    """A request in flight: whether it only `watching` (only_watches), and `someone()`, whether a person made it -- the
    gate's `seen` of its environ, read when asked, since the Door names the person only after the gate counted the
    request in: None until it has. `someone` is None at a gate with no `seen` (this PC's), where every request is
    somebody using the app."""
    __slots__ = ("watching", "someone")

    def __init__(self, watching, someone):
        self.watching, self.someone = watching, someone

    def of_a_person(self, undecided=False):
        """Did a person make it? `undecided`: the answer while the Door has not said."""
        if self.someone is None:
            return True
        said = self.someone()
        return undecided if said is None else bool(said)


class Lifecycle:
    """One server process's: `version` (the installed version's name, or None from a
    checkout), `launcher_token` (the one in this
    server's record, tagpup.launcher, or None), `background` (tagpup.runtime.Background,
    stopped by a drain and started again by a resume), `work()` (long_work, or a test's: [Work])
    and `clock`."""

    def __init__(self, version=None, background=None, work=None, clock=time.monotonic,
                 launcher_token=None, *, runtime):
        self.version = version
        #: What X-TagPup-Version says: the version, or that it runs from a checkout.
        self.version_label = version or launcher.FROM_A_CHECKOUT
        #: When this server started (seconds since the epoch): the Activity page's "running since".
        self.started = time.time()
        self._launcher_token = launcher_token or None
        self._background = background
        #: The index queues of this process's runtime (tagpup.runtime.Runtime.index_queues).
        self._queues = runtime.index_queues
        self._work = work if work is not None else (lambda: long_work(self._queues))
        self._clock = clock
        self._changed = threading.Condition()
        self._in_flight = 0
        #: The threads carrying a request in flight, by ident, each with its requests ([_Visit]): a batch claimed on one
        #: of them is that request (the settle thread's is none).
        self._serving = {}
        self._closed = False
        self._drained_at = None
        #: When a request of somebody using the app last ended (not the status, the drain, a read that only watches or a
        #: request no person made): a quiet moment is some time after it.
        self._last_request = None
        #: A drain is under way: a second joins it.
        self._draining = False
        #: How long a drained server not stopped waits before it takes work again: the drain's `lease`.
        self._lease = LEFT_DRAINED

    # ---- What it says ---------------------------------------------------------------

    @property
    def background(self):
        """The background tasks this process runs (tagpup.runtime.Background), or None."""
        return self._background

    def watcher(self):
        """The folder watcher this process runs (tagpup.jobs.watching.Watcher), or None."""
        return self._background.task(runtimes.FOLDER_WATCHER) if self._background is not None else None

    def under_way(self, library=None):
        """under_way, with this process's watcher: [Work], only `library`'s when it is given."""
        found = under_way(self._queues, self.watcher())
        if library is None:
            return found
        return [work for work in found if work.library is not None and work.library.lower() == library.name.lower()]

    def busy(self, but=()):
        """What runs beside the requests now, but the kinds `but`: [what, ...]."""
        return ([work.sentence for work in self._work() if work.kind not in but]
                + (self._background.busy() if self._background is not None else []))

    def status(self):
        with self._changed:
            closed, in_flight = self._closed, self._in_flight
        return {"version": self.version, "taking_work": not closed,
                "requests": in_flight, "busy": self.busy()}

    def allows_launcher(self, token):
        """Is `token` the one in this server's record? Another machine is refused whatever it sends before
        it is asked (tagpup.web.security.THIS_PC_ONLY)."""
        return (self._launcher_token is not None and isinstance(token, str)
                and hmac.compare_digest(token, self._launcher_token))

    def authorizes(self, headers):
        """May a request with `headers` drain this server: a launcher's token?"""
        return self.allows_launcher(headers.get(launcher.HEADER))

    # ---- The gate every request passes ------------------------------------------------

    def wrap(self, app, seen=None):
        """The WSGI app `app` behind this gate: counted while in flight, refused 503 while
        draining. `seen(environ)`, when given, says whether a person made a request, as the Door inside the gate has
        named them (tagpup.web.auth.PERSON, at the remote doors), None while it has not: one no person made resets no
        quiet moment and is not waited for by an update nobody started. Without it every request is somebody's (this
        PC)."""
        return _Gate(self, app, seen)

    def _enter(self, watching, thread, someone=None):
        """Count a request in, carried by `thread` (an ident); False when it is to be refused. `watching` and
        `someone`: the request's _Visit. The quiet moment is reset as it leaves, once its person is known (_leave)."""
        with self._changed:
            left = self._closed and self._drained_at is not None and self._clock() - self._drained_at > self._lease
            if not left:
                if self._closed:
                    return False
                self._in_flight += 1
                self._serving.setdefault(thread, []).append(_Visit(watching, someone))
                return True
        logger.warning("Drained %ds ago and not stopped: taking work again.", self._lease)
        self.resume()
        return self._enter(watching, thread, someone)

    def _leave(self, thread, someone=None):
        """Count out a request `_enter` counted in on `thread` with `someone` (whichever thread its reply ends on): one a
        person made, not only watching, resets the quiet moment."""
        with self._changed:
            visits = self._serving[thread]
            visit = next(each for each in visits if each.someone is someone)
            visits.remove(visit)
            if not visits:
                del self._serving[thread]
            self._in_flight -= 1
            if not visit.watching and visit.of_a_person():
                self._last_request = self._clock()
            self._changed.notify_all()

    def _waited_for(self, requests, undecided=False):
        """How many requests in flight a drain of `requests` (EVERY, A_PERSONS) waits for, less a batch claimed on one's
        thread (that request: it is named once, with its photos). `undecided`: whether one the Door has not named yet
        counts as a person's. Under the lock."""
        threads, count = set(), 0
        for thread, visits in self._serving.items():
            theirs = sum(1 for visit in visits if requests == EVERY or visit.of_a_person(undecided))
            if theirs:
                threads.add(thread)
                count += theirs
        return count - batches.running_here(threads=threads)

    def _in_use_now(self):
        """Is a request of somebody using the app, not only watching, in flight? Under the lock."""
        return any(not visit.watching and visit.of_a_person() for visits in self._serving.values() for visit in visits)

    # ---- Draining ---------------------------------------------------------------------

    def drain_unattended(self, quiet, cut=False):
        """The drain of an update nobody started (tagpup.deploy.updater.Switch): refused at once beside a bulk edit too
        (STOPPED_BY_AN_UPDATE), and beside a person's request in flight or one ended within `quiet` seconds, nothing
        turned away. A request no person made (a scanner at the public address, a link's visitor, a guest's drop) is
        neither a reason nor waited for: the switch's end cuts it. `cut`: a person has held this update back a day
        (updater.DEFER_AT_MOST): no quiet moment is asked and a person's request in flight does not refuse it; the
        server is closed, what a person has in flight is waited for DRAIN_SECONDS as ever, and only what is left then
        is cut by the switch's end -- this drain, the unattended one with `cut`, is the only one that cuts a person's
        request; the launcher's (drain) waits for each. Other work refuses it as ever. Drained for the switch's own end,
        within the launcher's LEASE."""
        return self.drain(DRAIN_SECONDS, 0 if cut else quiet, lease=launcher.LEASE, stops=STOPPED_BY_AN_UPDATE,
                          requests=A_PERSONS, cut=cut)

    def drain(self, seconds=DRAIN_SECONDS, quiet=0, *, lease, stops=STOPPED_BY_A_DRAIN, requests=EVERY,
              cut=False):
        """Stop taking new work and wait up to `seconds` for what is under way to finish.
        {"drained": True}, or {"drained": False, "waiting_for": [...]}: refused at once,
        nothing turned away, while work runs beside the requests or a request came in
        the last `quiet` seconds or is still in flight (someone is using the app); or the deadline passed, and
        the server takes work again. Drained and not stopped within `lease` seconds
        (the launcher always says), it takes work again: a launcher's window closed
        between its drain and the end it would have made (tagpup.launcher). The kinds `stops` are asked to stop once
        it is closed rather than refused beside. `requests`: which requests in flight it waits for (EVERY, A_PERSONS);
        with A_PERSONS it is refused at once beside a person's, rather than closed to wait for it, unless `cut`: then
        it closes, waits for them, and at the deadline is drained whatever requests are left, if nothing else runs."""
        deadline = self._clock() + seconds
        with self._changed:
            if self._draining:
                # One at a time: this one waits for that one, and says how it ended.
                while self._draining and self._clock() < deadline:
                    self._changed.wait(min(0.2, max(0.0, deadline - self._clock())))
                if self._closed and self._drained_at is not None:
                    return {"drained": True}
                return {"drained": False, "waiting_for": ["another drain"]}
            if not self._closed:
                since = None if self._last_request is None else self._clock() - self._last_request
                if quiet and since is not None and since < quiet:
                    return {"drained": False, "waiting_for": ["a request %ds ago" % since]}
                theirs = self._waited_for(requests) if requests == A_PERSONS and not cut else 0
                if theirs > 0:
                    return {"drained": False, "waiting_for": ["%d request(s) in flight" % theirs]}
                if quiet and self._in_use_now():
                    return {"drained": False, "waiting_for": ["a request in flight"]}
                # A batch and a video's making are asked to stop once the server is closed, not refused beside.
                busy = self.busy(but=stops)
                if busy:
                    logger.info("An update waits: %s under way.", ", ".join(busy))
                    return {"drained": False, "waiting_for": busy}
                self._closed = True
                self._drained_at = None
                self._lease = lease
                # Under the lock a resume takes: a resume cannot reopen before the batches are told to stop.
                # Every drain closes the batches, so one claimed from here (the settle thread's) never begins and is
                # not cut by the end; one already running is a reason to refuse above unless BATCH is in `stops`.
                if batches.stop_all():
                    logger.info("Asked the batches of photo files to stop at their chunk.")
                if MAKING in stops and clip_makings.stop_all():
                    logger.info("Asked the videos being made ready to play to stop.")
            in_flight = self._in_flight
            self._draining = True
        try:
            return self._drain_until(deadline, seconds, in_flight, requests, cut)
        finally:
            with self._changed:
                self._draining = False
                self._changed.notify_all()

    def _drain_until(self, deadline, seconds, in_flight, requests, cut):
        logger.info("Draining for an update: taking no new work; %d request(s) in flight.", in_flight)
        # Bounded by the deadline whatever a task's stop does (runtime.Background.stop). A stop that has not returned by
        # it, with nothing in flight and nothing busy (every piece of work is in busy()), holds nothing an update waits
        # for: the drain ends drained and the server stays closed for the launcher to end -- taking work again would
        # start a new watch beside the hung one, drain after drain (2026-11-19, #3174). It is named in the log only.
        stopping = []
        if self._background is not None:
            stopping = self._background.stop(timeout=max(0.0, deadline - self._clock()))
        while True:
            with self._changed:
                if not self._closed:
                    # Taken back while it waited (a resume, or left drained too long).
                    return {"drained": False, "waiting_for": ["taken back"]}
                # A batch claimed on a request's thread is that request: it is named once, with its photos. The settle
                # thread's batch is no request.
                waited = self._waited_for(requests, undecided=True)
                waiting = (["%d request(s)" % waited] if waited > 0 else []) + self.busy()
                hung = ["%s (still stopping)" % name for name in stopping if name not in waiting]
                if not waiting:
                    self._drained_at = self._clock()
                    if hung:
                        logger.warning("Drained: nothing in flight, nothing running; %s, left to end with the "
                                       "server.", ", ".join(hung))
                    elif self._in_flight:
                        logger.info("Drained: nothing running; %d request(s) in flight end with the server.",
                                    self._in_flight)
                    else:
                        logger.info("Drained: nothing in flight, nothing running.")
                    return {"drained": True}
                left = deadline - self._clock()
                if left <= 0:
                    if cut and not self.busy():
                        self._drained_at = self._clock()
                        logger.warning("Drained: an update held back a day; %d request(s) in flight end with the "
                                       "server.", self._in_flight)
                        return {"drained": True}
                    break
                self._changed.wait(min(0.2, left))
        logger.warning("Could not drain in %ds (waiting for %s); taking work again.", seconds, ", ".join(waiting + hung))
        self.resume()
        return {"drained": False, "waiting_for": waiting}

    def end_drained(self, act):
        """The end of an unattended drain (tagpup.deploy.updater.Switch): `act()` done under the lock a resume takes, only
        while still drained within its lease, and the server kept closed after it, no lease taking work again (the
        serve is ending). True when done; False, `act` not done, when work was taken again or may be (the lease
        passed): a request since would be cut by the end."""
        with self._changed:
            if not self._closed or self._drained_at is None or self._clock() - self._drained_at > self._lease:
                return False
            act()
            self._drained_at = None
            return True

    def resume(self):
        """Take work again, and start the background tasks a drain stopped. Only the server's own: a drain's lease ended,
        or its time ran out (no route does it)."""
        with self._changed:
            was_closed = self._closed
            self._reopen()
        if was_closed and self._background is not None:
            self._background.start()
        return was_closed

    def _reopen(self):
        batches.reopen()
        clip_makings.reopen()
        self._closed = False
        self._drained_at = None
        self._changed.notify_all()


class _Gate:
    """WSGI middleware: each request counted while in flight -- until its body has been
    sent or closed -- and, while the server drains, refused."""

    def __init__(self, lifecycle, app, seen=None):
        self.lifecycle = lifecycle
        self.app = app
        self.seen = seen

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO") or "/"
        label = (launcher.VERSION_HEADER, self.lifecycle.version_label)

        def start_response_saying_the_version(status, headers, exc_info=None):
            headers = [h for h in headers if h[0].lower() != label[0].lower()] + [label]
            if exc_info is None:
                return start_response(status, headers)
            return start_response(status, headers, exc_info)
        return self._call(environ, start_response_saying_the_version, path)

    def _call(self, environ, start_response, path):
        if exempt(path):
            return self.app(environ, start_response)
        thread = threading.get_ident()
        watching = only_watches(environ.get("REQUEST_METHOD", "GET"), path)
        someone = None if self.seen is None else (lambda: self.seen(environ))
        if not self.lifecycle._enter(watching, thread, someone):
            body = ('{"success": false, "updating": true, "error": "%s"}' % UPDATING_MESSAGE).encode("utf-8")
            start_response("503 SERVICE UNAVAILABLE", [
                ("Content-Type", "application/json"), ("Content-Length", str(len(body))),
                ("Retry-After", str(responses.RETRY_AFTER_SECONDS)), (UPDATING_HEADER, "1"),
                ("Cache-Control", "no-store")])
            return [body]
        try:
            body = self.app(environ, start_response)
        except BaseException:
            self.lifecycle._leave(thread, someone)
            raise
        return _Counted(body, lambda: self.lifecycle._leave(thread, someone))


class _Counted:
    """A response body that calls `done` once, when it has been sent or closed."""

    def __init__(self, body, done):
        self._body = body
        self._done = done
        self._finished = False
        self._lock = threading.Lock()

    def _finish(self):
        with self._lock:
            if self._finished:
                return
            self._finished = True
        self._done()

    def __iter__(self):
        try:
            yield from self._body
        finally:
            self._finish()

    def close(self):
        try:
            close = getattr(self._body, "close", None)
            if callable(close):
                close()
        finally:
            self._finish()


# ---- The routes, which every page uses -----------------------------------------------

routes = Blueprint("server", __name__)


def _lifecycle():
    return current_app.config["LIFECYCLE"]


@routes.get(STATUS)
def server_status():
    """Which version answers, whether it takes work, and what runs now."""
    return jsonify(_lifecycle().status())


@routes.post(DRAIN)
def drain():
    """Stop taking new work and let what is under way finish (Lifecycle.drain): a launcher's or an install's on this
    machine, before it serves another version in its place (tagpup.launcher)."""
    lifecycle = _lifecycle()
    if not lifecycle.authorizes(request.headers):
        return responses.error(403, "Only a launch or an install on this machine may drain this server")
    body = request.get_json(silent=True) or {}
    seconds = body.get("seconds", DRAIN_SECONDS)
    quiet = body.get("quiet", 0)
    lease = body.get("lease")
    if isinstance(lease, bool) or not isinstance(lease, (int, float)) or not 0 < lease <= LEFT_DRAINED:
        return responses.error(400, "lease must be a number of seconds, more than 0 and at most %d" % LEFT_DRAINED)
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 < seconds <= MAX_DRAIN_SECONDS:
        return responses.error(400, "seconds must be a number of seconds, more than 0 and at most %d"
                               % MAX_DRAIN_SECONDS)
    if isinstance(quiet, bool) or not isinstance(quiet, (int, float)) or quiet < 0:
        return responses.error(400, "quiet must be a number of seconds, 0 or more")
    return jsonify(dict(lifecycle.drain(seconds, quiet, lease=lease), success=True))
