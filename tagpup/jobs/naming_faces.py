"""Name faces from tags, as one job with a question in the middle (docs/ARCHITECTURE.md, "Name faces from tags", #789).

A photo's person tag names its face on a save (#788), and this job and `cluster-faces` do it for the photos
already in a library, from the command line. The apps' button, here, does both, on a thread of its own in the process that
was asked, and the page asks how it is getting on. Nothing is run on the owner's data without an answer:

1. **Plan.** The plan of the naming (tagpup.services.faces_from_tags.plan) -- how many faces a photo's tag names alone,
   how many by looking like the person's confirmed faces, how many photos are left -- read from the library and written
   nowhere. On photo_index it is about 13 s, so it is the job's first step, with its progress and Cancel, never a request.
   The job then WAITS FOR AN ANSWER with the plan in memory and no claim held (a question left open for a day holds nothing up):
   the owner is asked "Name N faces in M photos ...?".
2. **Apply** (on Yes). The plan the question showed is applied by the service's apply
   (faces_from_tags.faces_from_tags, `planned=`): one journaled change of the library, which History undoes. It is
   all or nothing: a face named or ruled out since the plan was read refuses the whole change and nothing is written. A second
   apply of a library needs the question (#840): the question says "applied before", and the Yes is that.

**Only this folder (#994).** `start(only_folder=True)` limits the plan, and so the apply, to the photos under the folder the page
has open and its subfolders (tagpup.services.folder_scope): the plan is the whole-library plan restricted to those photos, the
people's decided faces are still the library's, and the plan the owner said Yes to is exactly what is applied, with the guards
unchanged. The scope is fixed at the start and shown in the question. A plan already waiting in the library for another scope is not handed back as if it were this one: the click is answered
`AlreadyWorking` with that plan's status, which says its own scope.

**What Cancel does.** In the plan: stops it, nothing changed. In the question: No, nothing changed. At the write of step 2:
the write is one SQLite transaction and cannot be stopped once begun; Cancel asked before it stops the job with nothing
written, asked during it lets the write finish (all of it). So Cancel never leaves a half change.

**One at a time.** A library has at most one of these jobs, and none while it is indexed, synced, being worked on by Suggest,
verified or edited in bulk; the claim is
in the library's `job_runs` (tagpup.services.job_runs) so another process is refused too, and each phase is a run of its own
(job_runs.run: claimed on the request, its block the phase's thread) that the Activity page lists with counts, never a name. The faces are held against writes from the Yes to the end: the Faces page's
assignments and TagPup's face writes are refused while names are being given (`writing`, which the web layer asks).

**A restart.** The thread dies with its process: the job is gone from memory, its run is `running` and the next claim marks it
`abandoned`. The change of step 2 either committed or did not (one transaction; the journal settles what was committed). The status of a job this process no longer knows says so, from the run.

The job holds its Library, not the page's: the page may switch library or be closed and the job goes on.
"""
import logging
import threading
import time

from tagpup.core import paths, runs
from tagpup.core.result import Conflict, NotFound, Refused, Result
from tagpup.services import batches
from tagpup.services import faces as face_service
from tagpup.services import faces_from_tags, folder_scope
from tagpup.services import roots as roots_service
from tagpup.services import job_runs as runs_service

logger = logging.getLogger(__name__)

#: The job's name in `job_runs`.
JOB = runs_service.NAME_FACES

PLANNING, ASKING, APPLYING = "planning", "asking", "applying"
DONE, CANCELLED, FAILED, EXPIRED, ABANDONED = "done", "cancelled", "failed", "expired", "abandoned"
#: The states in which a thread works.
WORKING = (PLANNING, APPLYING)

#: How long a plan waits for its answer, in seconds. Older, the faces are likely not what it read: ask again.
ASK_SECONDS = 15 * 60

#: Jobs remembered in this process for each library (the latest).
KEPT = 5

#: What each step of the plan says it is doing, and what share of its phase it is (reading to deciding). Only roughly right:
#: the bar has to keep moving forward at a believable rate, not predict the end. From photo_index, 2026-10-07: the plan is mostly
#: comparing faces.
STAGES = {
    "reading": ("Reading the photos' tags and faces", 0.0, 0.08),
    "checking": ("Checking the photos with one face and one person", 0.08, 0.17),
    "comparing": ("Comparing faces with the confirmed faces of the people", 0.25, 0.65),
    "deciding": ("Deciding which faces to name", 0.90, 0.10),
}
#: What the status says of a restart, and of a plan that was not answered.
RESTARTED = ("TagPup was closed before this finished. A change of the names is either written whole (History lists it, with "
             "Undo) or not at all.")
EXPIRED_SAYS = "The plan was not answered in %d minutes and was let go: the faces may have changed. Nothing was changed." % (
    ASK_SECONDS // 60)
REFUSED_SAYS = ("Something changed while the question was open (a name given, or a person's tag taken off, on the Faces page "
                "or in Browse, say): nothing was written. Ask again.")
APPLIED_MEANWHILE = ("The names were written by another run since this plan was read (in another window or process); they are "
                     "references for this one now. Nothing was written. Start again to see what can be named now.")
#: What the dialog says of a library this has been done to before (#872): the service's sentence (AGAIN) is for a refusal.
AGAIN_SAYS = ("Names were given from tags in this library before, and not undone. Those faces are references now, so this run can "
              "name faces that look like them: each run can name more, and a person's references can drift one step at a time. "
              "Identify Faces is where a drifted name is taken back. Yes does it again.")
NO_FACES = "This library holds no faces yet: index photos first. Nothing was changed."
NO_FACES_HERE = "This folder holds no faces yet: index its photos first. Nothing was changed."
_jobs = {}            # {library.key: {handle: Job}}
_lock = threading.Lock()


class Stopped(Exception):
    """Raised from the progress hook of a plan, to stop it before it has written anything."""


class AlreadyWorking(Conflict):
    """Another of these jobs is working in the library: `job` is its status, so a page that asked again can show it."""

    def __init__(self, message, job):
        super().__init__(message)
        self.job = job


def _number(count):
    return "{:,}".format(count)


def _plural(count, one, many=None):
    return "%s %s" % (_number(count), one if count == 1 else (many or one + "s"))


class Job:
    """One run of the button: what it is for, where it has got to, what it counted."""

    def __init__(self, library, run, folder, only_folder=False, written=None):
        #: Its handle is the id of the run of its plan; `run`, the run of the phase under way (job_runs.Recorded).
        self.library, self.handle, self.run = library, run.run_id, run
        #: Called with nothing once the apply has written names (start's `written`).
        self.written = written
        self.folder = folder
        #: The plan and the apply are limited to `folder` and its subfolders (see the module's docstring).
        self.only_folder = bool(only_folder and folder is not None)
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.thread = None
        self.state = PLANNING
        self.phase = PLANNING
        self.stage, self.done, self.total = "reading", 0, 1
        self.writing = False            # past the last place a Cancel can stop it
        self.message = None
        self.started = time.time()
        self.asked = None
        self.finished = None
        #: The plan in memory while it waits for an answer, and what was read of it.
        self.planned = None
        self.earlier = False
        self.plan = None
        #: What was written: the change and the faces of step 2.
        self.applied = None
        #: The open folder's named and unnamed faces before and after, if the page named a folder.
        self.in_folder = None
        self.library_before = None

    # ---- what the page reads ------------------------------------------------------------------

    def _expire(self):
        if self.state == ASKING and time.time() - self.asked > ASK_SECONDS:
            self.state, self.message, self.finished = EXPIRED, EXPIRED_SAYS, time.time()
            self.planned = None

    def _percent(self):
        """How far the phase has got, 0 to 100; None for a step with no count (the write of the names)."""
        if self.phase != PLANNING or self.stage not in STAGES:
            return None
        _label, start, width = STAGES[self.stage]
        within = max(0.0, min(1.0, self.done / self.total)) if self.total else 0.0
        return int(round((start + width * within) * 100))

    def status(self):
        """For the page: {job, state, phase, stage, label, percent, done, total, elapsed, cancelling, can_cancel, message,
        plan, applied, in_folder, folder, only_folder, library, started, finished}. `folder`: a folder was
        named; `only_folder`: the job is limited to it. An in-memory read; nothing is
        asked of the library. Counts only, never a name or a path."""
        with self.lock:
            self._expire()
            working = self.state in WORKING
            if self.phase == APPLYING:
                label = "Writing the names of the faces (one change, which History can undo)"
            else:
                label = STAGES.get(self.stage, (self.stage,))[0]
            return {"job": self.handle, "library": self.library.name, "state": self.state, "phase": self.phase,
                    "stage": self.stage, "label": label if working else None, "percent": self._percent() if working else None,
                    "done": self.done, "total": self.total, "started": self.started, "finished": self.finished,
                    "elapsed": round((self.finished or time.time()) - self.started),
                    "cancelling": working and self.cancel.is_set(),
                    "can_cancel": self.state == ASKING or (working and not self.writing),
                    "message": self.message, "plan": self.plan, "applied": self.applied,
                    "in_folder": self.in_folder, "folder": self.folder is not None,
                    "only_folder": self.only_folder, "ask_seconds": ASK_SECONDS if self.state == ASKING else None}

    def counts(self, what):
        """What the library's record of a run holds: numbers and one sentence, never a name."""
        found = {"what": what, "state": self.state, "job": self.handle}
        if self.only_folder:
            found["in_a_folder"] = True
        if self.plan:
            found.update(faces=self.plan["faces"], photos=self.plan["photos"], left=self.plan["left"])
        if self.applied:
            found.update(written=self.applied["changed"], change=self.applied["change"] or 0)
        return found

    # ---- the steps ----------------------------------------------------------------------------

    def _step(self, stage, done=0, total=1):
        """The hook of a plan: where it has got, and the place to stop."""
        if self.cancel.is_set():
            raise Stopped()
        with self.lock:
            self.stage, self.done, self.total = stage, done, total

    def _end_run(self, what, failed=None):
        """What the phase's run ends as, written as its block ends: done, or failed with `failed`, a job_runs.Failure the
        mapper made (job_runs.failure)."""
        self.run.ends(failed=failed, counts=self.counts(what))

    def _record(self, what):
        self.run.changed_so_far(self.counts(what))

    def _finish(self, state, message, what, failed=None):
        """End the job in `state`, saying `message`; `failed`, why its run failed (job_runs.failure, said as `message`)."""
        with self.lock:
            self.state, self.message, self.finished = state, message, time.time()
            self.planned = None
        self._end_run(what, failed)

    def _library_folder(self):
        """The open folder's named and unnamed faces, or None: not asked, or not readable (logged)."""
        if self.folder is None:
            return None
        try:
            return face_service.named_counts(self.library, self.folder)
        except Exception as problem:
            logger.warning("Could not count the faces of the open folder of %s: %s", self.library.name, problem)
            return None

    def run_plan(self):
        """Phase 1's thread: read the plan, then wait for the answer (or end, with nothing to ask)."""
        run = self.run
        with run:
            self._plan(run)

    def _plan(self, run):
        what = "name faces from tags: plan"
        # The run's tag held over its failure's line too: "Logs for this run" shows why it failed (#2301).
        with runs.running(runs.job_tag(self.library.name, run.run_id)):
            try:
                library_counts = face_service.named_counts(self.library)
                if not library_counts["named"] and not library_counts["unnamed"]:
                    self.in_folder = None
                    return self._finish(DONE, NO_FACES, what)
                self.library_before = library_counts
                self.in_folder = {"before": self._library_folder()}
                if self.only_folder and self.in_folder["before"] is not None and not any(self.in_folder["before"].values()):
                    self.in_folder = None
                    return self._finish(DONE, NO_FACES_HERE, what)
                planned = faces_from_tags.plan(self.library, on_step=self._step,
                                               **({"folder": self.folder} if self.only_folder else {}))
                if planned.refused:
                    self.in_folder = None
                    return self._finish(FAILED, planned.refused, what,
                                        runs_service.failure(result=Result(refused=planned.refused)))
                earlier = faces_from_tags.earlier_apply(self.library)
                where = faces_from_tags.earlier_sentence(faces_from_tags.earlier_applies(self.library)) if earlier else ""
                counts = planned.counts
                by_tag = counts["named_by_the_tag_alone"]
                with self.lock:
                    self.planned, self.earlier = planned, earlier
                    self.plan = {"faces": planned.size, "by_tag": by_tag, "by_comparison": planned.size - by_tag,
                                 "photos": by_tag + counts["photos_named_by_comparison"],
                                 "left": counts["photos_left_for_identify_faces"], "earlier_apply": earlier,
                                 "again": (AGAIN_SAYS + " " + where).strip() if earlier else None}
                    self.state, self.asked = ASKING, time.time()
                    self.done = self.total = 1
                self._end_run(what)
            except Stopped:
                self._finish(CANCELLED, "Cancelled: nothing was changed.", what)
            except BaseException as problem:   # a thread that raised leaves a job that says why, not one still 'planning'
                logger.exception("Name faces from tags in %s: the plan failed", self.library.name)
                said = "The plan could not be read (%s); the server's log says why. Nothing was changed." % (
                    type(problem).__name__)
                self._finish(FAILED, said, what, runs_service.failure(error=problem, sentence=said))

    def run_apply(self):
        """Phase 2's thread: the change of the names. Writes of faces are refused meanwhile (`writing`)."""
        with self.run:
            self._apply()

    def _apply(self):
        what = "name faces from tags"
        with runs.running(runs.job_tag(self.library.name, self.run.run_id)):
            try:
                written = 0
                if self.planned is not None and self.planned.size:
                    if self.cancel.is_set():
                        return self._finish(CANCELLED, "Cancelled before anything was written: nothing was changed.", what)
                    with self.lock:
                        self.phase, self.stage, self.writing = APPLYING, "writing", True
                    result = faces_from_tags.faces_from_tags(self.library, apply=True, again=self.earlier, planned=self.planned)
                    if result.refused or result.errors:
                        logger.warning("Name faces from tags in %s: the change was not written: %s", self.library.name,
                                       result.refused or result.errors)
                        said = (APPLIED_MEANWHILE if result.refused.startswith(faces_from_tags.AGAIN) else
                                REFUSED_SAYS if result.refused else
                                "The change could not be written; the server's log says why. Nothing was written.")
                        # A refusal is the dialog's to ask again (refused), not the next run's (the journal's waited).
                        return self._finish(FAILED, said, what, runs_service.failure(
                            result=Result(refused=said) if result.refused else result, sentence=said))
                    written = result.changed
                    with self.lock:
                        self.applied = {"changed": written, "change": result.details.get("change")}
                    self._record(what)
                    if written and self.written is not None:
                        self.written()
                self._after(what)
            except BaseException as problem:
                logger.exception("Name faces from tags in %s failed", self.library.name)
                said = "It could not go on (%s); the server's log says why. %s" % (
                    type(problem).__name__, self._said_written(""))
                self._finish(FAILED, said, what, runs_service.failure(error=problem, sentence=said))

    def _said_written(self, then):
        """What was written before the job stopped, then `then`."""
        if self.applied:
            return ("%s written as one change (History lists it, with Undo). %s"
                    % (_plural(self.applied["changed"], "face name was", "face names were"), then)).strip()
        return ("Nothing was changed. " + then).strip()

    def _after(self, what):
        """The job is over: what the open folder holds now, and the sentence."""
        if self.in_folder is not None and self.in_folder.get("before") is not None:
            self.in_folder["after"] = self._library_folder()
        parts = []
        where = " in the open folder" if self.only_folder else ""
        if self.applied:
            parts.append("%s given from the photos' tags%s (one change in History, which Undo takes back)."
                         % (_plural(self.applied["changed"], "face name"), where))
        if not parts:
            parts.append("Nothing needed naming.")
        self._finish(DONE, " ".join(parts), what)


# ---- The registry -------------------------------------------------------------------------------

def _held(library):
    return _jobs.setdefault(library.key, {})


def _working(library):
    return next((job for job in _held(library).values() if job.state in WORKING), None)


def _waiting(library):
    found = next((job for job in _held(library).values() if job.state == ASKING), None)
    if found is not None:
        found.status()          # lets an old one go
    return found if found is not None and found.state == ASKING else None


def other_work(library):
    """Why not now, as sentences, from what this module can see: a batch of photo files under way here. [] when none."""
    return ["a photo batch is running"] if batches.running_here() else []


def _refuse_if_working(library):
    job = _working(library)
    if job is not None:
        what = {PLANNING: "is reading its plan", APPLYING: "is writing the names"}[job.state]
        raise AlreadyWorking("Name faces from tags already %s in %s. Wait for it to finish, or cancel it."
                             % (what, library.name), job.status())


def _claim(library):
    """A phase's run (job_runs.run), claimed: what the claim raised raises (the request's answer logs it), and a run of
    the job anywhere, or a library behind this version's schema, is a Conflict saying so."""
    run = runs_service.run(library, JOB, library.name, raises=True)
    if not run:
        if run.why == "behind":
            raise Conflict("%s has not been brought up to date yet: open it in TagPup once and try again." % library.name)
        where = "in this TagPup" if batches.is_this_process(run.holder) else "in another TagPup process"
        raise Conflict("Name faces from tags is already running in %s, %s. Wait for it to finish." % (library.name, where))
    return run


def _refuse_if_busy(library, busy):
    said = list(busy() if busy is not None else []) + other_work(library)
    if said:
        raise Conflict("Not now in %s: %s. Naming faces reads and rewrites the library's faces and tags, so it waits for "
                       "that to finish (it needs no graphics card)." % (library.name, "; ".join(said)))


def _same_scope(job, folder, only_folder):
    """Is `job` limited to what a start asks for: the whole library, or this folder?"""
    if job.only_folder != only_folder:
        return False
    return not only_folder or paths.same(job.folder, folder)


def start(library, folder=None, busy=None, only_folder=False, written=None):
    """Begin the plan, on a thread of its own, and return the Job (its status is the page's). `folder`: the folder the page
    has open, whose faces are counted before and after. `only_folder`: and the plan and the apply are limited to it and its
    subfolders (#994; Refused when no folder is given or the library holds no photo under it, nothing begun). `busy`: a
    function giving the sentences for what runs in the library that this module cannot see (indexing, Suggest, a sync, a
    Verify). `written()` is called, on the job's thread, once its apply has written names: the server's ask for the
    library's Unknown Faces grid built ahead again (tagpup.jobs.identify.BuildAhead).

    A job already waiting for its answer in the library is returned as it is (the click came again, or from another page);
    Conflict, nothing begun, when one is planning or writing, or when the library is busy (here or in another
    process: the claim in the library says so before anything is read)."""
    if folder is not None:
        folder = paths.stored(roots_service.canonical(library, folder))
    if only_folder:
        if folder is None:
            raise Refused("Say which folder: naming faces in one folder needs the folder the page has open.")
        folder_scope.resolve(library, folder)       # NoPhotosThere (a Refused) before any claim is taken
    with _lock:
        _refuse_if_working(library)
        waiting = _waiting(library)
        if waiting is not None:
            return _the_waiting_one(waiting, folder, only_folder)
    _refuse_if_busy(library, busy)
    run = _claim(library)
    job = None
    try:
        with _lock:
            _refuse_if_working(library)
            waiting = _waiting(library)
            if waiting is not None:
                run.give_back()
                return _the_waiting_one(waiting, folder, only_folder)
            job = Job(library, run, folder, only_folder, written)
            _register(library, job)
        job._record("name faces from tags: plan")
        job.thread = threading.Thread(target=job.run_plan, name="NameFaces", daemon=True)
        job.thread.start()
    except BaseException:
        if job is not None:
            _unregister(library, job)
        run.give_back()
        raise
    return job


def _the_waiting_one(waiting, folder, only_folder):
    """The plan already waiting for its answer, when it is the scope asked for; else AlreadyWorking, whose status is that plan
    (it says its own scope): a question for the whole library is not handed back as the answer to "only this folder"."""
    if _same_scope(waiting, folder, only_folder):
        return waiting
    if waiting.only_folder and only_folder:
        raise AlreadyWorking("A plan for ANOTHER folder is waiting for its answer in this library (the status is counts only and "
                             "does not name it). Answer it (Yes or No) before reading one for this folder.", waiting.status())
    raise AlreadyWorking("A plan for %s is waiting for its answer in this library. Answer it (Yes or No) before reading one for "
                         "%s." % ("one folder" if waiting.only_folder else "the whole library",
                                  "this folder" if only_folder else "the whole library"), waiting.status())


def _register(library, job):
    held = _held(library)
    held[job.handle] = job
    while len(held) > KEPT:
        oldest = next((handle for handle, each in held.items() if each.state not in WORKING + (ASKING,)), None)
        if oldest is None:
            break
        del held[oldest]


def _unregister(library, job):
    with _lock:
        held = _held(library)
        if held.get(job.handle) is job:
            del held[job.handle]


def confirm(library, handle, busy=None):
    """The answer Yes to the plan of job `handle`: write its names, on a thread of its own. Returns the Job. NotFound for a job this process does not know (a restart took it); Conflict when the job is
    not waiting for an answer, another is working, or the library is busy; Refused when the plan was let go (EXPIRED_SAYS)
    or there is nothing to do."""
    with _lock:
        job = _held(library).get(handle)
    if job is None:
        raise NotFound("There is no plan %s in this TagPup: it was closed since the question was asked. Nothing was changed; "
                       "start again." % handle)
    status = job.status()
    if status["state"] == EXPIRED:
        raise Refused(EXPIRED_SAYS)
    if status["state"] != ASKING:
        raise Conflict("This plan is not waiting for an answer (it is %s)." % status["state"])
    if not job.plan["faces"]:
        raise Refused("There is nothing to write: no face %scan be named from its tag."
                      % ("in this folder " if job.only_folder else ""))
    _refuse_if_busy(library, busy)
    run = _claim(library)
    try:
        with _lock:
            _refuse_if_working(library)
            if job.state != ASKING:
                raise Conflict("This plan is not waiting for an answer (it is %s)." % job.state)
            job.state = job.phase = APPLYING
            job.run = run
            job.stage, job.done, job.total, job.message, job.writing = "writing", 0, 1, None, True
        job._record("name faces from tags")
        job.thread = threading.Thread(target=job.run_apply, name="NameFaces", daemon=True)
        job.thread.start()
    except BaseException:
        run.give_back()
        raise
    return job


def cancel(library, handle):
    """Ask job `handle` to stop, and return its status. A plan waiting for its answer is let go at once (nothing was changed). A
    working job stops at its next place to stop (see the module's docstring: what Cancel does at each step); `cancelling`
    says so. A job that has ended is no error: the click may have come as it ended. NotFound for one this process does not
    know and the library has no record of."""
    with _lock:
        job = _held(library).get(handle)
    if job is None:
        found = stored_status(library, handle)
        if found is None:
            raise NotFound("There is no name-faces job %s in this library." % handle)
        return found
    job.status()
    if job.state == ASKING:
        _let_go(job)
    elif job.state in WORKING:
        job.cancel.set()
    return job.status()


def _let_go(job):
    with job.lock:
        job.state, job.message, job.finished, job.planned = CANCELLED, "Cancelled: nothing was changed.", time.time(), None


def status(library, handle=None):
    """The status of job `handle` (the library's latest when None): from memory if this process runs or ran it, else from
    the library's record of the run. None when there is none."""
    with _lock:
        held = _held(library)
        job = held.get(handle) if handle is not None else (list(held.values())[-1] if held else None)
    if job is not None:
        return job.status()
    return stored_status(library, handle) if handle is not None else None


def stored_status(library, handle):
    """What the library's `job_runs` say of a job this process does not hold: a run whose process ended is `abandoned` (the
    status says what that means for the names), one that ended is as it ended. None when no run is the job's."""
    try:
        listed = runs_service.runs(library, JOB, 50)
    except Exception as problem:
        logger.warning("Could not read the runs of %s: %s", library.name, problem)
        return None
    chain = [run for run in listed if run.id == handle or (run.changed or {}).get("job") == handle]
    if not chain:
        return None
    latest = chain[0]
    counts = latest.changed or {}
    state = counts.get("state") if latest.outcome != "running" else (
        counts.get("state") if batches.process_alive(latest.owner) else ABANDONED)
    if latest.outcome == "abandoned":
        state = ABANDONED
    return {"job": handle, "library": library.name, "state": state or (DONE if latest.outcome == "done" else FAILED),
            "phase": None, "stage": None, "label": None, "percent": None, "done": 0, "total": 0, "started": None,
            "finished": None, "elapsed": None, "cancelling": False, "can_cancel": False,
            "message": RESTARTED if state == ABANDONED else counts.get("what"),
            "plan": None, "applied": None, "in_folder": None, "folder": False,
            "only_folder": bool(counts.get("in_a_folder")), "ask_seconds": None}


def current(library):
    """The job a page opening the library should pick up: one planning, waiting for its answer or writing in this
    process, else None."""
    with _lock:
        found = _working(library) or _waiting(library)
    return found.status() if found is not None else None


def scope(library, folder):
    """What the dialog's choice shows before a job is started (#994), counts only: the library's named and unnamed faces, and
    those under `folder` (and its photos), or `folder: None` with `why` when the library holds no photo under it; and `job`,
    the job a page opening the dialog should pick up (as `current`), which the choice does not hide. Reads only."""
    folder = paths.stored(roots_service.canonical(library, folder)) if folder else None
    found = {"library": face_service.named_counts(library), "folder": None, "why": None, "job": current(library)}
    if folder is None:
        found["why"] = "No folder is open."
        return found
    try:
        photos = len(folder_scope.resolve(library, folder).photo_ids)
    except folder_scope.NoPhotosThere as why:
        found["why"] = str(why)
        return found
    found["folder"] = dict(face_service.named_counts(library, folder), photos=photos)
    return found


def writing(library):
    """Is a job of this library writing names now? What the library's other writers of faces, tags and rows wait for
    (tagpup.web.faces_page_routes.naming_refusal): the plan was read, so a name given meanwhile would make it stale."""
    with _lock:
        return any(job.state == APPLYING for job in _held(library).values())


def running(library=None):
    """How many jobs are working in this process (the library's, or every one's): what an update waits for. A plan waiting for
    its answer is not work."""
    with _lock:
        every = [_jobs.get(library.key, {})] if library is not None else list(_jobs.values())
        return sum(1 for jobs in every for job in jobs.values() if job.state in WORKING)


def forget(library):
    """Drop what is remembered of a library's jobs in this process (the library was removed)."""
    with _lock:
        _jobs.pop(library.key, None)
