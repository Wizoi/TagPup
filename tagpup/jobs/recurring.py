"""Recurring jobs: what each is, when it is due, and the one runner that runs what is due
inside whatever TagPup process is up (docs/ARCHITECTURE.md, phase 8, "Recurring jobs").

Each job declares its name, its period, why it is scheduled at all, whether it runs per
library, the service it calls and, when a Result that is ok can still mean the run did not
do its work, how to tell (`failed`); registering one is one line:

    @JOBS.job("sync", DAILY, reason=CATCH_UP)
    def _sync(library, run):
        return sync.run(library, ...)          # a Result

A job run per library is called with the Library and a Run (`now`, `forced`, and what
the entry point `given` the runner, the process's Runtime); one not run per library (the server's update check alone)
with the list of libraries, and its runs are recorded in none of them (Runner._run_for_the_home): it keeps its own
record in the home, and no library's state can stop it.

A job run per library has its runs recorded in the library (`job_runs`, tagpup.store.job_runs), so any
process knows what is due. A job is due when the last run that ended started a period
ago or more (an hour less, SLACK, for a period of a day or more) -- or, when that run
failed, RETRY_AFTER ago, if sooner -- so a missed
period runs once, not once per period missed. A run is claimed in the library before it
starts, so two processes, or two threads, never run one job for one library at once; a
claim left by a process that has ended is taken over. A library behind this version's
schema is left alone until an app opens it and migrates it: running a job never
migrates a library.

Only the web server runs them: it looks every CHECK_EVERY on
a thread of its own (Runner.start), stopped at shutdown (owner, 2026-09-26). The Activity page
lists them and runs one by hand; neither the CLI nor the MCP server
runs what is due as it starts. No Windows Task Scheduler. A server the tests started
runs none, unless a test asks (tagpup.runtime.runs_recurring_jobs).

The folder watcher's sync of a whole library is a run of the `sync` job too (sync_whole), claimed
and ended as this runner's are (run_claimed): one walk of a library at a time, whichever of the two
wants it (#2102), and a whole sync by either counts as the daily one. Its sync of one folder (sync_folder) records no
run; it and a run of the `sync` job take the library's walk in this process (walk), so neither starts while the other
walks: the one that asks second is told "running" and asked again later (#2755). A folder's Refresh in the pages
(refresh_folder) syncs that folder the same way, and starts a run of the `sync` job on this runner when it finds a file
gone: a sync of one folder never removes a row (DECISIONS 2026-10-28), the whole sync does.
"""
import contextlib
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from tagpup.core import runs
from tagpup.core.result import Result
from tagpup.services import job_runs, picture_scrub
from tagpup.services import photos as photo_service
from tagpup.services import snapshots as snapshot_service
from tagpup.services import sync as sync_service

logger = logging.getLogger(__name__)

HOUR = 3600
DAY = 24 * HOUR


@dataclass(frozen=True)
class Period:
    name: str
    seconds: int


DAILY = Period("daily", DAY)
WEEKLY = Period("weekly", 7 * DAY)
MONTHLY = Period("monthly", 30 * DAY)


def every_hours(hours):
    """A period of `hours` hours."""
    return Period("every %d hours" % hours, int(hours * HOUR))


def every_minutes(minutes):
    """A period of `minutes` minutes. The runner looks every CHECK_EVERY, each look starting that long after the last
    ended, so a job of CHECK_EVERY is due at each look."""
    return Period("every %d minutes" % minutes, int(minutes * 60))


#: Why a job runs on a schedule. Work that follows an event is done when the event
#: happens, never left for a schedule to find (docs/ARCHITECTURE.md, phase 8, "Event-driven
#: first"); a schedule is only for what no event announces -- the library's safety (the
#: snapshots) and a catch-up in case an event was missed (sync). A job that names none of these is refused as it is registered.
SAFETY, CATCH_UP = "safety", "catch-up"
REASONS = (SAFETY, CATCH_UP)

#: How much sooner than its period a job of a day or more is due. The server looks every
#: CHECK_EVERY, not on the second: a daily that started at 09:00 was not due at 08:55 the
#: next day, ran at 09:05, and slipped later every day. The snapshots allow the same
#: (tagpup.store.snapshots.SLACK), so the daily the job asks for is taken.
SLACK = HOUR

#: How soon a job whose last run failed is tried again, when its period is longer.
RETRY_AFTER = HOUR

#: How often the web server's thread looks for what is due, and how long after the
#: server starts it first looks: a server starting has enough to do.
CHECK_EVERY = 10 * 60
FIRST_CHECK_AFTER = 60


@dataclass(frozen=True)
class Job:
    name: str
    period: Period
    #: Why it is scheduled: one of REASONS.
    reason: str
    #: False: a job of the home, not of a library (the update check): called with every library, recorded in none, one
    #: run at a time in this process, due a period after its last start here (Runner._run_for_the_home).
    per_library: bool
    #: call(library, run) -> Result; for a job not run per library, call(libraries, run).
    call: Callable
    about: str = ""
    #: failed(result) -> why the run did not do its work although its Result is ok (a job_runs.Failure: its sentence the
    #: run's note), or None when it did: such a run ends failed, and is tried again RETRY_AFTER later, not a period later.
    failed: Optional[Callable] = None
    #: Does a run of it end at Run.stopping (between two pieces of its work, what it did kept, the rest left for its next
    #: run)? An update need not wait for such a run: it is busy only once asked to stop (Runner.busy).
    stops: bool = False
    #: Does its call log its own first line under the run's tag (the sync job's: tagpup.services.sync.sync, "Sync of the
    #: whole library began."; the snapshots' and the picture review's, #3646)? The runner's "Running the job ..." is then DEBUG, kept out of the log file: two lines
    #: saying one fact were all a stuck sync's log held (#3629).
    says_its_start: bool = False


@dataclass
class Run:
    """What a job is called with beside its library."""
    now: float
    #: Asked for now (the Activity page's Run now), not found due.
    forced: bool = False
    given: Dict[str, Any] = field(default_factory=dict)
    #: stopping() -> has the runner been asked to stop (an update's drain, the server's end)? Asked by a Job that `stops`.
    stopping: Callable = lambda: False


class Registry:
    """The recurring jobs, by name, in the order registered."""

    def __init__(self):
        self._jobs = {}

    def job(self, name, period, reason=None, per_library=True, about="", failed=None, stops=False, says_its_start=False):
        """Register the function it decorates as the job `name`, scheduled for `reason`,
        one of REASONS: ValueError for none, or another. `failed`: Job.failed; `stops`: Job.stops; `says_its_start`:
        Job.says_its_start."""
        if reason not in REASONS:
            raise ValueError("the job %r says no reason it is scheduled (%s), and what an event announces is"
                             " done when it happens, not on a schedule" % (name, ", ".join(REASONS)))

        def register(call):
            if name in self._jobs:
                raise ValueError("a job named %r is registered already" % name)
            self._jobs[name] = Job(name, period, reason, per_library, call, about or (call.__doc__ or "").strip(),
                                   failed, stops, says_its_start)
            return call
        return register

    def get(self, name):
        return self._jobs.get(name)

    def names(self):
        return list(self._jobs)

    def __iter__(self):
        return iter(list(self._jobs.values()))


JOBS = Registry()


@JOBS.job("snapshots", DAILY, reason=SAFETY, says_its_start=True)
def _snapshots(library, run):
    """A daily snapshot of the library, and from it the weekly and the monthly when theirs
    are due (tagpup.services.snapshots)."""
    return snapshot_service.take(library, now=run.now, force=run.forced)


#: The daily catch-up sync, and the job the folder watcher's sync of a whole library is claimed as (sync_whole).
SYNC = job_runs.SYNC


@JOBS.job(SYNC, DAILY, reason=CATCH_UP, failed=sync_service.could_not_look, says_its_start=True)
def _sync(library, run):
    """The whole library brought in step with its folders, applied (tagpup.services.sync,
    through the process's Runtime: its index queue). A catch-up
    check: the watcher syncs each folder as it changes (owner, 2026-09-26), and this finds
    what a missed notification left. The Runtime is the entry point's to give; a runner
    given none cannot sync. A sync that could not look at a folder (a share that did not
    answer) ends failed, and is tried again in an hour (#2103)."""
    runtime = run.given.get("runtime")
    if runtime is None:
        raise RuntimeError("the sync job needs the process's Runtime, which this runner was not given")
    result = runtime.sync(library, apply=True)
    if result.refused:
        # Refused before it began (the Runtime's, while names are given from tags): its own start line is never reached,
        # and the runner's is DEBUG for this job, so the run's tag would hold nothing for "Logs for this run".
        logger.info("The sync for %s did not run: %s", library.name, result.refused)
    return result


#: The daily review of the files a write changed since their last review (tagpup.services.picture_scrub).
PICTURE_REVIEW = "picture review"


@JOBS.job(PICTURE_REVIEW, DAILY, reason=SAFETY, stops=True, says_its_start=True)
def _picture_review(library, run):
    """Each photo or clip file a write changed since it was last reviewed, read through: a JPEG's picture against the
    CRC its write read, any other decoded or its boxes walked (tagpup.services.picture_scrub). Reads, never writes a
    photo; at most an hour a day, and an update stops it at its next file: what it did not reach is left for the next
    day. A damaged file is said in the run's log, and counted by the doctor."""
    return picture_scrub.review(library, stopping=run.stopping)


#: The TagPup bin's daily removal of what it kept past its days (docs/plans/linux-install.md, "The TagPup bin").
DELETED = "deleted photos"


@JOBS.job(DELETED, DAILY, reason=SAFETY)
def _deleted(library, run):
    """What the TagPup bin keeps in the library's root folders past deleted.keep_days is removed for good (each delete
    removes it too, on its own disk): a day folder only, by its name and its own modified time, no link followed, a
    root that does not answer skipped (tagpup.services.photos.expire_deleted). Nothing on Windows."""
    return photo_service.expire_deleted(library)


#: The owner's Empty of the TagPup bin from the Settings page, one file or all (tagpup.services.photos.empty_deleted): a
#: run of its own beside the daily removal's, recorded when it removes, never a job this runner starts.
EMPTIED = "bin emptied"


#: The server's check for a newer release, every ten minutes (tagpup.deploy.updater).
UPDATES = job_runs.UPDATES


def _updates(libraries, run):
    """A newer release of this server's channel found, downloaded, verified and staged (tagpup.deploy.updater.check,
    handed in by the runtime: jobs never import tagpup.deploy). Registered only in a server the host started
    (register_updates), so the owner's installed copy, a checkout and a test never update themselves. A catch-up: a
    release published is an event this machine is never told of. Not run per library: recorded in no library, so a
    library behind, damaged or not there yet never keeps the release that would bring it forward from being found; its
    record is the check's own (`updates\\state.json`, Admin's), and the check's lock there keeps two checks, of any
    process, from running at once. It stops when asked (Job.stops) between its steps, a step under way (a download, uv) finishing
    first, so it never holds a drain longer than that step; the switch to what it staged (U5b) is done after its run has
    ended, never inside it, so this run is not what that switch's drain waits for. A check logs only what it staged or
    why it failed (says_its_start): a line every ten minutes saying nothing was found would fill the server's log."""
    check = run.given.get(UPDATES)
    if check is None:
        raise RuntimeError("the updates job needs the update check, which this runner was not given")
    return check(run.stopping)


def register_updates(registry=JOBS):
    """Register the job `updates` in `registry`: the runtime's, in a server the host started alone
    (tagpup.runtime.host_jobs)."""
    registry.job(UPDATES, every_minutes(CHECK_EVERY // 60), reason=CATCH_UP, per_library=False, stops=True,
                 says_its_start=True)(_updates)


# ---- When a job is due -----------------------------------------------------------------

def wait_after(job, last):
    """How long after `last` (the last run that ended) `job` is due again."""
    if last is None:
        return 0
    if last.outcome == job_runs.DONE:
        return job.period.seconds - (SLACK if job.period.seconds >= DAY else 0)
    return min(RETRY_AFTER, job.period.seconds)


def is_due(job, last, now):
    """Is `job` due at `now`, its last run that ended `last` (a Run, or None)?"""
    return last is None or now - last.started_at >= wait_after(job, last)


def next_due(job, last):
    """When `job` is due next, seconds since the epoch: now for one never run."""
    return None if last is None else last.started_at + wait_after(job, last)


def status(library, registry=JOBS, now=None):
    """Each job's last run in `library`, and when it is due next: [{"name", "period",
    "reason", "per_library", "about", "last": {"started", "finished", "outcome", "changed"} or None,
    "running", "next_due"}]. Counts only (job_runs.shown_counts: never the id of a sync's record): a run's note, which
    can name a path, is left out.
    A job not run per library is no library's, and is not listed (the update check's state is Admin's, from
    tagpup.deploy.updater.state)."""
    now = time.time() if now is None else now
    # By name without case, as the library's runs are kept: `--db harbour` is Harbour.db.
    found = {(job, name.lower() if name else None): runs for (job, name), runs in job_runs.latest(library).items()}
    listed = []
    for job in (each for each in registry if each.per_library):
        last, ended = found.get((job.name, library.name.lower()), (None, None))
        due = next_due(job, ended)
        listed.append({
            "name": job.name, "period": job.period.name, "reason": job.reason, "per_library": job.per_library,
            "about": job.about,
            "last": None if last is None else {"started": last.started, "finished": last.finished,
                                               "outcome": last.outcome,
                                               "changed": job_runs.shown_counts(last.changed)},
            "running": last is not None and last.outcome == "running",
            "next_due": job_runs.stamp(max(now, due)) if due is not None else job_runs.stamp(now),
        })
    return listed


def overview(library, registry=JOBS, now=None, limit=10):
    """What the Activity page shows of each job for `library`: status()'s entry, with its
    last `limit` runs for the library, newest first -- {"id", "started", "finished",
    "seconds", "outcome", "changed", "error", "failure", "run"} (`error`, the note a failed or
    abandoned run left, which can name a path: for the page that answers this PC alone; `failure`, a failed run's kind,
    job_runs.FAILURES) -- and `failing`: it is one of Needs you (job_runs.needs_you: its newest run that ended failed,
    asking the owner to act; an abandoned one neither adds nor settles), read from the rows Needs you reads
    (job_runs.runs_of) whatever `limit` lists. It stays so until a later run is done."""
    listed = status(library, registry, now)
    for entry in listed:
        job = registry.get(entry["name"])
        found = job_runs.runs_of(library, job.name, library.name if job.per_library else None)
        entry["runs"] = [{"id": run.id, "started": run.started, "finished": run.finished,
                          "seconds": (int(max(0, job_runs.seconds(run.finished) - job_runs.seconds(run.started)))
                                      if run.finished else None),
                          "outcome": run.outcome, "changed": job_runs.shown_counts(run.changed), "error": run.note,
                          "failure": job_runs.kind_of(run), "run": runs.job_tag(run.library, run.id)}
                         for run in found[:limit]]
        entry["failing"] = bool(job_runs.needs_you(found))
    return listed


# ---- The runner ----------------------------------------------------------------------------

#: Why a run of a job was not started, as the pages say it (said): a claim's `why`, and "no runner" (a process that runs
#: no recurring jobs) and "not yet" (Runner.start_job answered None). Read by Run now (POST /api/activity/jobs/run) and by
#: the whole sync a folder's Refresh asks for (refresh_folder, POST /api/sync): one wording for both.
NOT_STARTED = {"running": "a run of it is under way already",
               "behind": "the library has not had this version's migrations; open it in an app first",
               "no library": "there is no library",
               "no runner": "This server runs no recurring jobs (one a test started, or TAGPUP_NO_JOBS is set)",
               "not yet": "it has not started yet; its run shows here once it does"}


def said(why):
    """Why a run was not started (an Outcome's `why`, or a key of NOT_STARTED), as the pages say it; a `why` it does not
    name, as it is."""
    return NOT_STARTED.get(why, why)


@dataclass
class Outcome:
    """What became of one job for one library: `result` when it ran, else `why` not
    ("running", "not due", "behind", "no library", "unclaimed"); `error` when its service
    raised. A run of a job not run per library has no `run_id`: it is recorded in no library (`home`)."""
    job: str
    library: Optional[str]
    run_id: Optional[int] = None
    result: Optional[Result] = None
    why: Optional[str] = None
    error: Optional[BaseException] = None
    home: bool = False

    @property
    def ran(self):
        return self.run_id is not None or self.home


#: {library key: Lock}: the walk of each library in this process, held by a run of the `sync` job and by the folder
#: watcher's sync of one folder (walk). Between processes the claim's row is what keeps a run of the job one at a time.
_walks = {}
_walks_guard = threading.Lock()


@contextlib.contextmanager
def walk(library):
    """True while this thread holds `library`'s walk, let go of as the block ends, an exception or a stop included;
    False, at once and nothing held, while another thread holds it: no thread waits on a walk, which can take an hour
    over a share. One walk of a library at a time in this process: a run of the `sync` job (run_claimed) and the
    folder watcher's sync of one folder (sync_folder), #2755. Two libraries holding one folder have a walk each."""
    with _walks_guard:
        held = _walks.setdefault(library.key, threading.Lock())
    if not held.acquire(blocking=False):
        yield False
        return
    try:
        yield True
    finally:
        held.release()


def sync_folder(library, call):
    """The folder watcher's sync of one folder of `library`: `call()`, its Result, while it holds the library's walk; None,
    not called, while a run of the `sync` job walks the library (the watcher asks again later, Watcher._folder_later). It
    records no run: a folder's sync is recorded by the sync itself, when worth it (tagpup.services.sync.worth_recording)."""
    with walk(library) as turn:
        return call() if turn else None


@dataclass
class Refreshed:
    """What a folder's Refresh did (refresh_folder). `result`: the folder's sync; None when it was not run, the library's
    walk another's in this process (a run of the `sync` job, the watcher's sync of a folder, another Refresh). `whole`:
    what became of the whole sync it asks for when the folder's found a file gone -- None (the folder was not synced),
    "not needed" (none gone), "started" (`run_id`, its run), "no runner", "not yet", or why its run was refused
    ("running": a run of it holds the claim, in this process or another)."""
    result: Optional[Result]
    whole: Optional[str] = None
    run_id: Optional[int] = None

    @property
    def why(self):
        """Why the whole sync was not started, as the pages say it (said); None when it started or was not needed."""
        return None if self.whole in (None, "started", "not needed") else said(self.whole)


def refresh_folder(library, folder, runner, sync):
    """A folder's Refresh (POST /api/sync with a `folder`, applied): `sync(library, folder=folder, apply=True)` -- the
    process's Runtime.sync -- through the library's walk (sync_folder), as the watcher syncs a folder: not run while a
    run of the `sync` job walks the library. A sync of one folder never removes a row (DECISIONS 2026-10-28): when it
    found a file gone (`counts.missing`), the whole sync, which removes it if it is gone from the whole library, is
    started on `runner` (Runner.start_job: its own thread, claimed as every run of the `sync` job is, so it starts once
    however often Refresh is pressed); `runner` None, a process that runs no recurring jobs, starts none. A Refreshed."""
    result = sync_folder(library, lambda: sync(library, folder=folder, apply=True))
    if result is None or not result.ok:
        return Refreshed(result)
    if not ((result.details or {}).get("counts") or {}).get("missing"):
        return Refreshed(result, "not needed")
    if runner is None:
        return Refreshed(result, "no runner")
    outcome = runner.start_job(SYNC, library)
    if outcome is None:
        return Refreshed(result, "not yet")
    if outcome.ran:
        return Refreshed(result, "started", outcome.run_id)
    return Refreshed(result, outcome.why)


def run_claimed(job, where, run_for, call, clock=time.time, due=None, started=None):
    """Run `job` once for `run_for` (a library's name: a job not run per library is not claimed), its run recorded in the
    library `where` (job_runs.run, which claims and ends it): refused while a live process holds a run of it, or when
    `due(last, now)`, asked with the last run that ended, says no; else `call(now)`, which returns the Result, and the
    run ended done, or failed when the call raised, its Result is not ok, or `job.failed` says why it did not do its
    work. `started(outcome, now)`, a context manager, is entered once the run is claimed and held while it runs. An
    Outcome. The runner's (Runner.run_job) and the folder watcher's sync of a whole library (sync_whole). A run of the
    `sync` job holds the library's walk from before its claim to its end: refused "running", no row written, while the
    watcher syncs a folder of it (walk)."""
    if job.name != SYNC:
        return _run_claimed(job, where, run_for, call, clock, due, started)
    with walk(where) as turn:
        if not turn:
            return Outcome(job.name, run_for, why="running")
        return _run_claimed(job, where, run_for, call, clock, due, started)


def _run_claimed(job, where, run_for, call, clock, due, started):
    with job_runs.run(where, job.name, run_for, clock, due) as run:
        if not run:
            return Outcome(job.name, run_for, why=run.why, error=run.error)
        outcome = Outcome(job.name, run_for, run_id=run.run_id)
        with (started or _nothing)(outcome, run.now):
            # Every line the run logs carries its tag, its first and its failure too: the Activity page's "Logs for this run".
            with runs.running(runs.job_tag(run_for, run.run_id)):
                logger.log(logging.DEBUG if job.says_its_start else logging.INFO, "Running the job %s for %s", job.name,
                           run_for or "every library")
                try:
                    outcome.result = call(run.now)
                except Exception as e:
                    logger.exception("The job %s for %s failed", job.name, run_for or "every library")
                    outcome.error = e
        run.ends(outcome.result, outcome.error,
                 job.failed(outcome.result) if job.failed is not None and outcome.result is not None else None)
    return outcome


def _nothing(outcome, now):
    return contextlib.nullcontext()


def covered_since(noted):
    """due(last, now) for a sync wanted at `noted` (time.time()): due unless the last run that ended was done and started
    since -- it looked at every folder after it was wanted (a run that could not ends failed, Job.failed). A run's
    start is kept to the second, so one that started in the second it was wanted covers it."""
    return lambda last, now: last is None or last.outcome != job_runs.DONE or last.started_at < int(noted)


def sync_whole(library, call, noted):
    """The folder watcher's sync of the whole of `library`: `call()`, its Result, as a run of the `sync` job, claimed
    and ended as the runner's, so the watcher and the runner never walk one library at once (#2102: photo_index's
    runs 94 and 95, two walks of the share at once). Not run when a run of it that ended done started since `noted`,
    when the watcher wanted it (covered_since); refused "running" while another holds it: the watcher asks again
    later. A run of it is the job's daily run."""
    return run_claimed(JOBS.get(SYNC), library, library.name, lambda now: call(), due=covered_since(noted))


class Runner:
    """Runs what is due of `registry` over the libraries `libraries()` returns, read at
    each look (a library made meanwhile is found), at the times `clock()` says. `given`
    is handed to every job (Run.given): the process's Runtime."""

    def __init__(self, libraries, registry=JOBS, clock=time.time, given=None):
        self._libraries = libraries
        self._registry = registry
        self._clock = clock
        self._given = dict(given or {})
        self._stop = threading.Event()
        self._thread = None
        #: How many jobs are running now, on any thread, and how many of them stop when asked (Job.stops): busy() while
        #: one that does not stop runs, or once stop() is asked while any runs.
        self._running = 0
        self._stopping = 0
        self._running_lock = threading.Lock()
        #: The jobs not run per library: {name: when its last run here started}, and the names running now.
        self._home_started = {}
        self._home_running = set()

    @property
    def registry(self):
        return self._registry

    def libraries(self):
        return list(self._libraries())

    def run_job(self, job, library=None, libraries=None, force=False, claimed=None):
        """Run `job` once, for `library` (a job run per library) or over `libraries` (one
        that is not): when it is due, or when `force`d, unless another run holds it. An
        Outcome. `claimed(outcome)` is told, once the run is claimed or refused, what the
        Outcome is so far: Run now's answer (start_job)."""
        told = claimed or (lambda outcome: None)
        libraries = self.libraries() if libraries is None else libraries
        if not job.per_library:
            return self._run_for_the_home(job, libraries, force, told)
        if library is None:
            told(Outcome(job.name, None, why="no library"))
            return Outcome(job.name, None, why="no library")
        outcome = run_claimed(job, library, library.name,
                              lambda now: job.call(library, self._run_of(now, force)),
                              self._clock, None if force else (lambda last, now: is_due(job, last, now)),
                              self._under_way(job, told))
        if not outcome.ran:
            told(outcome)
        return outcome

    def _run_of(self, now, force):
        return Run(now=now, forced=force, given=self._given, stopping=lambda: self._stop.is_set())

    def _under_way(self, job, told):
        """started(outcome, now) for a run of `job`: counted in busy() while it runs, `told` once it has started."""
        @contextlib.contextmanager
        def under_way(outcome, now):
            with self._running_lock:
                self._running += 1
                self._stopping += job.stops
            told(outcome)
            try:
                yield
            finally:
                with self._running_lock:
                    self._running -= 1
                    self._stopping -= job.stops
        return under_way

    def _run_for_the_home(self, job, libraries, force, told):
        """A run of `job`, not run per library, over `libraries` (none is fine), recorded in none of them: refused
        "running" while this runner runs it, "not due" until a period after its last start here (a restart runs it at the
        first look). What it did is its own record; between processes it serialises itself (the update check's lock)."""
        now = self._clock()
        with self._running_lock:
            last = self._home_started.get(job.name)
            why = ("running" if job.name in self._home_running else
                   "not due" if not force and last is not None and now - last < job.period.seconds else None)
            if why is None:
                self._home_running.add(job.name)
                self._home_started[job.name] = now
        if why is not None:
            told(Outcome(job.name, None, why=why))
            return Outcome(job.name, None, why=why)
        outcome = Outcome(job.name, None, home=True)
        try:
            with self._under_way(job, told)(outcome, now):
                logger.log(logging.DEBUG if job.says_its_start else logging.INFO, "Running the job %s", job.name)
                try:
                    outcome.result = job.call(libraries, self._run_of(now, force))
                except Exception as e:
                    logger.exception("The job %s failed", job.name)
                    outcome.error = e
        finally:
            with self._running_lock:
                self._home_running.discard(job.name)
        return outcome

    def run(self, name, library=None, force=True):
        """Run the job `name` now: for `library`, or for every library when it is None and
        the job runs per library. [Outcome]. KeyError for a name not registered."""
        job = self._registry.get(name)
        if job is None:
            raise KeyError(name)
        libraries = self.libraries()
        if not job.per_library:
            return [self.run_job(job, libraries=libraries, force=force)]
        return [self.run_job(job, each, libraries, force=force) for each in ([library] if library else libraries)]

    def start_job(self, name, library=None, wait=10.0):
        """Run the job `name` now, for `library` (or over every library, for a job not run
        per library), on a thread of its own: the Activity page's Run now. Returns once the
        run is claimed or refused, within `wait` seconds: the Outcome so far -- `run_id` when
        it started, else `why` not ("running": a run holds it) -- or None when neither came in
        time. KeyError for a name not registered."""
        job = self._registry.get(name)
        if job is None:
            raise KeyError(name)
        told = threading.Event()
        box = {}

        def claimed(outcome):
            box["outcome"] = outcome
            told.set()

        def work():
            try:
                self.run_job(job, library if job.per_library else None, None, force=True, claimed=claimed)
            except Exception:
                logger.exception("Running the job %s now failed", name)
            finally:
                told.set()

        threading.Thread(target=work, name="RunNowThread", daemon=True).start()
        told.wait(wait)
        return box.get("outcome")

    def run_due(self):
        """Run every job that is due, for every library. [Outcome], one per job and library
        looked at. Stops between jobs once stop() is called."""
        outcomes = []
        libraries = self.libraries()
        for job in self._registry:
            for library in (libraries if job.per_library else [None]):
                if self._stop.is_set():
                    return outcomes
                outcomes.append(self.run_job(job, library, libraries))
        return outcomes

    def _run_due_logged(self):
        try:
            self.run_due()
        except Exception:
            logger.exception("Looking for the recurring jobs that are due failed")

    def busy(self):
        """Is a job running now that an update waits for (tagpup.web.lifecycle)? One that stops when asked (Job.stops)
        is not, until stop() asks it: the drain then waits for it to end at its next piece of work."""
        with self._running_lock:
            return self._running > self._stopping or (self._running > 0 and self._stop.is_set())

    def start(self, every=CHECK_EVERY, first_after=FIRST_CHECK_AFTER):
        """Look for what is due every `every` seconds, the first time `first_after` from
        now, on a daemon thread, until stop(). Started again after stop() -- an update
        that could not finish its drain takes work again -- it looks again."""
        if self._thread is not None:
            return self._thread
        if self._stop.is_set():
            self._stop = threading.Event()
        stop = self._stop

        def loop():
            wait = first_after
            while not stop.wait(wait):
                self._run_due_logged()
                wait = every

        self._thread = threading.Thread(target=loop, name="RecurringJobsThread", daemon=True)
        self._thread.start()
        return self._thread

    def stop(self, timeout=30):
        """Stop looking, and wait up to `timeout` for a job under way to end. True when the
        thread has ended; one that has not is a daemon, and ends with the process: its run
        is taken over as abandoned by the next."""
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()
