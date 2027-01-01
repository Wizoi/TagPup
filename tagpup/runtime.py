"""The composition root: each library's settings, made into the process's long-lived
objects.

    runtime = Runtime()
    app = tagpup.web.app.create_app("tagpup", runtime=runtime)
    runtime.warm_up_in_background(libraries)

A library's settings are its own (tagpup.services.settings; docs/ARCHITECTURE.md, phase
7.6), and `library_settings` is where an entry point reads them: the first time a
library holding none is opened, it is stamped with the defaults. Nothing reads
config.ini (tests/test_config_single_owner.py).

A Runtime builds each CLIP model and each set of face models once per set of settings,
the first time a library with those settings asks: two libraries on one model share it,
and a library on another gets its own. A model no library it serves uses any more, and
no run holds, is unloaded; so is every model none has used for `idle_after` seconds
(the web server's `--release-models-after`), and the next Suggest loads them again.
It keeps each library's photo index for Suggest, brought up
to date when a run begins, and a run keeps the one it began with to its end.

A model is loaded onto the graphics card only with the process's turn on it
(tagpup.ml.gpu; docs/findings.md, #750): a Suggest run takes one the first time it uses a
model -- a run over photos the index has already read, their vectors kept and their
faces' detection recorded (tagpup.store.faces_detected, #773), uses none and never waits --
and holds it to its end; the CLI's index takes one for its run (gpu_turn); the warm-up only
when no one has to wait for it. The web server keeps its turn while its models stay
loaded between runs, and gives it up, unloading them, as soon as another process waits. Nothing below it builds a model or reads a
setting: a service that uses a model is given it (docs/ARCHITECTURE.md, "The layers,
revisited").

It replaces scripts/suggest_models.py, which the web launcher used to fill a module-level
slot in tagpup.jobs.suggestions with (docs/findings.md, #112), and the class attribute
every ClipEmbedder shared its model through. `tests/test_gpu_single_owner.py` fails a
module that builds a model anywhere else.

`background(runtime)` is what the web server runs beside its
requests (docs/ARCHITECTURE.md, phase 8): the recurring jobs, the release of idle caches,
the folder watcher (tagpup.jobs.watching) and the Unknown Faces grid built ahead (tagpup.jobs.identify.BuildAhead).
Each is registered once, in BACKGROUND.
"""
import collections
import logging
import os
import threading
import time

from tagpup import config as tagpup_config
from tagpup import deploy, logs
from tagpup.core import gpu_turns
from tagpup.core import library as libraries
from tagpup.core.idle import IdleCaches
from tagpup.core.library import Library
from tagpup.core.per_library import PerLibrary
from tagpup.deploy import updater
from tagpup.files import field_values, images, recycle_bin
from tagpup.ml import gpu
from tagpup.jobs import identify as identify_jobs
from tagpup.jobs import indexing as indexing_jobs
from tagpup.jobs import naming_faces
from tagpup.jobs import recurring, resource_watch as resource_watch_job, watching
from tagpup.services import activity, alerts, file_changes, gather_import, indexing, search
from tagpup.services import job_runs as recorded_runs
from tagpup.services import libraries as library_actions
from tagpup.services import resource_health
from tagpup.services import roots as roots_service
from tagpup.services import settings as library_settings_service
from tagpup.services import suggester
from tagpup.services import sync as sync_service
from tagpup.store import embeddings as store_embeddings
from tagpup.store import gather

logger = logging.getLogger(__name__)


def machine():
    """This machine's map of the roots (machine_roots.json in the TagPup home), as the services take it
    (tagpup.services.roots.Machine; they do not import tagpup.config): the one constructor, for the Faces page's Roots, the
    CLI's `roots` and a library made with its root (tagpup.web.libraries)."""
    return roots_service.Machine(tagpup_config.machine_roots, tagpup_config.add_machine_root,
                                 tagpup_config.machine_roots_path, tagpup_config.set_location)


def library_settings(library):
    """The library's settings (tagpup.services.settings.LibrarySettings), a library
    holding none stamped first, with the defaults. Reading them settles nothing: that is its own step
    (settle_before_writes)."""
    return library_settings_service.of(library)


def settle_before_writes(library):
    """The step an entry point takes as it opens `library`, before its first write: a change of photo files a kill left
    half done is settled (tagpup.services.file_changes.settle_once), once a process. The changes of rows were settled
    as the library was opened (schema.ensure). Never raises.

    The web server takes it for each request's library before the route runs (tagpup.web.libraries.attach_library),
    whatever the route reads, on a thread of its own (settle_on_a_thread): the request returns at once, the change's
    photos refused to a write until the thread reaches them. The runtime's applied sync takes it too (Runtime.sync: the
    server's recurring catch-up and folder watcher, which open a library no request may have, and the CLI's sync).
    Nothing else need: every write of photo files settles first, inline (file_changes.write_fields, a rename, a Delete,
    a Convert); an Undo settles nothing, and is refused instead by a newer change of the same files (journal.why_not);
    a look (the MCP server, a dry run) settles nothing."""
    file_changes.settle_once(library, on_a_thread=_settle_on_a_thread)


#: Does this process settle a change of photo files a kill left half done on a thread of its own (the web server), or in
#: the call that first opens the library (the CLI, a test)? DECISIONS 2026-11-07 (1), #2610.
_settle_on_a_thread = False


def settle_on_a_thread():
    """The web server, as it starts: each library's settle_before_writes runs its settle on a thread of its own
    (tagpup.services.file_changes.settle_once), so that page load returns at once while a killed long change is
    finished a chunk at a time, listed on the Activity page as a batch and cancelled from there. The CLI never asks: a
    daemon thread would die at its exit."""
    global _settle_on_a_thread
    _settle_on_a_thread = True


#: The name of the thread that sweeps the holding area as the web server starts (sweep_holding).
HOLDING_SWEEP = "holding sweep"


def sweep_holding():
    """As the web server starts: the held files of the home that no candidate wants (a crash between a release's commit
    and its removal left them) removed on a thread of its own (tagpup.services.gather_import.swept), so the start does not
    wait for it. Not waited for by a drain: cut off, each file is removed whole or left for the next sweep. The thread."""
    path = gather.file_in(tagpup_config.data_dir())

    def sweep():
        try:
            removed = gather_import.swept(path)
        except Exception:
            logger.exception("The sweep of the holding area failed; the next start sweeps it again.")
            return
        if removed:
            logger.info("Removed %d held file(s) no candidate wants.", removed)
    thread = threading.Thread(target=sweep, name=HOLDING_SWEEP, daemon=True)
    thread.start()
    return thread


def peek_settings(library):
    """The library's settings, writing nothing: for a read-only look (the MCP server's
    inspections, tools/doctor.py). A library never stamped reads as stamping would make it."""
    return library_settings_service.read(library)


#: Set, a process a test started runs the recurring jobs, which it otherwise never does;
#: set NO_JOBS, no process runs them (a sandbox measuring the app, say). The folder watcher
#: follows the same two: no watcher where no job runs.
RUN_JOBS = "TAGPUP_RUN_JOBS"
NO_JOBS = "TAGPUP_NO_JOBS"


def runs_recurring_jobs():
    """Does this web server run the recurring jobs (tagpup.jobs.recurring)? Only the web
    server asks: the server runs them, nothing else (owner, 2026-09-26). Not
    when NO_JOBS is set, nor in a test run (tagpup.ml.under_test) unless RUN_JOBS is: a
    server a test starts would snapshot its library in the background."""
    if os.environ.get(NO_JOBS):
        return False
    if os.environ.get(RUN_JOBS):
        return True
    from tagpup.ml import under_test
    return not under_test()


def home_libraries(test_mode=False):
    """Every library in the home's data folder that is there: the test libraries in test
    mode, else the rest (tagpup.core.library.picker_names)."""
    folder = tagpup_config.data_dir()
    files = os.listdir(folder) if os.path.isdir(folder) else []
    found = [Library(tagpup_config.library_path(libraries.for_mode(name + ".db", test_mode)))
             for name in libraries.picker_names(files, test_mode)]
    return [library for library in found if os.path.exists(library.path)]


def retire_run_logs():
    """As the web server starts: the runs' logs beyond the last logs.KEEP_RUN_LOGS of each library and kind removed
    (tagpup.logs.retire_run_logs), never the log of a run any library in the home says is running (its `running` rows:
    an index the CLI runs while the server restarts), nor any of a library whose rows cannot be read now. A library no
    longer in the home has no rows to say so: its logs age out by the same rule. Returns how many files were removed."""
    spared, unread = set(), set()
    for library in home_libraries(False) + home_libraries(True):
        try:
            running = activity.under_way(library)
        except Exception as e:
            logger.warning("Kept every run log of %s: its runs could not be read (%s: %s)", library.name,
                           type(e).__name__, e)
            unread.add(library.name)
            continue
        spared.update(logs.run_log(indexing.INDEXER_LOG, run["run"]) for run in running
                      if run["job"] == recorded_runs.INDEX and run["run"])
    removed = logs.retire_run_logs(spared, unread)
    if removed:
        logger.info("Removed %d file(s) of the runs' logs beyond the last %d of each library and kind", removed,
                    logs.KEEP_RUN_LOGS)
    return removed


def recurring_jobs(runtime=None, libraries=None, clock=None):
    """The recurring jobs' runner (tagpup.jobs.recurring.Runner) over `libraries`, a
    callable read at each look -- by default every library in the home's data folder --
    handing each job the process's `runtime`, and the update check to the job `updates` where it is registered
    (host_jobs)."""
    return recurring.Runner(libraries or home_libraries, clock=clock or time.time,
                            given={"runtime": runtime, recurring.UPDATES: check_for_updates})


def check_for_updates(stopping):
    """The update check of this version, from the installed folder it runs in, for this home (tagpup.deploy.updater)."""
    return updater.check(updater.installed_of(), tagpup_config.home(), tagpup_config.code_version(), stopping=stopping)


def update_state():
    """What the update check of this version last found, for Admin's Status (tagpup.deploy.updater.state): read only."""
    return updater.state(updater.installed_of())


def hold_updates(on):
    """Hold this version's updates (`on`) or let them go on (tagpup.deploy.updater.hold): whether they are held now."""
    return updater.hold(updater.installed_of(), on)


def check_updates_now(runner):
    """Start the update check now on `runner`, this process's recurring jobs (tagpup.deploy.updater.check_now)."""
    return updater.check_now(runner)


def host_jobs(environ=os.environ, registry=recurring.JOBS):
    """The jobs of a server the host started (tagpup.deploy.UNDER_HOST "1"), registered in `registry`: the update check
    (recurring.register_updates). Asked once, as this module is imported; nowhere else does a process update itself."""
    if environ.get(deploy.UNDER_HOST) == "1":
        recurring.register_updates(registry)


host_jobs()


#: How long the models, the vectors and the other caches may go unused before the web
#: server lets them go (minutes): a ViT-H-14 keeps a few GB of GPU memory, photo_index's
#: vectors 270 MB, and the server would hold them all day.
RELEASE_MODELS_AFTER_MINUTES = 5

#: What the startup warm-up is called while it holds the models (Runtime.warm_up): to a Suggest refused beside it, on the
#: Activity page, and to another process waiting for the graphics card.
WARM_UP = "the warm-up of Suggest's models (TagPup server)"

#: The runtime's own entries in its idle registry (Runtime.idle).
MODELS, PHOTO_INDEXES = "models", "photo indexes"


# ---- What the server runs beside its requests ---------------------------------------------

class Every:
    """`call()` every `seconds` on a daemon thread of its own, until stop(): a background
    task (BACKGROUND). Never busy: what it calls is quick, and an update need not wait."""

    def __init__(self, name, call, seconds):
        self.name, self._call, self._seconds = name, call, seconds
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None:
            return self._thread
        stop = self._stop = threading.Event()

        def loop():
            while not stop.wait(self._seconds):
                try:
                    self._call()
                except Exception:
                    logger.exception("%s failed", self.name)

        self._thread = threading.Thread(target=loop, name=self.name, daemon=True)
        self._thread.start()
        return self._thread

    def stop(self, timeout=30):
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()

    def busy(self):
        return False


#: What the web server runs beside its requests, by name: each is make(runtime) -> a task
#: with start(), stop(timeout) -> whether it ended, and busy() -> whether it is doing work
#: an update must let finish; or None when this process runs no such thing. The web
#: server starts each as it starts and stops each as it stops (tagpup_web.main), and an
#: update stops them and waits for none to be busy before it moves the server onto a new
#: version (tagpup.web.lifecycle). One place, so sync's watcher (phase 8c) is one entry.
BACKGROUND = {}

#: The names of the background tasks others ask for by name (Background.task): the Activity page, the drain.
RECURRING_JOBS, FOLDER_WATCHER = "recurring jobs", "folder watcher"
GRIDS_AHEAD = "Unknown Faces built ahead"
GATHER_FETCH = "gathering fetch"
RESOURCE_WATCH = "resource watch"
PHONE_ALERTS = "phone alerts"
RESOURCE_WARNINGS_TOLD = "resource warnings told"

#: "1": a process a test started watches its resources too, which it otherwise never does; "0": no server does.
WATCH_RESOURCES = "TAGPUP_RESOURCE_WATCH"


def background_task(name):
    """Register the function it decorates as the background task `name`: make(runtime)."""
    def register(make):
        if name in BACKGROUND:
            raise ValueError("a background task named %r is registered already" % name)
        BACKGROUND[name] = make
        return make
    return register


@background_task(RECURRING_JOBS)
def _recurring_jobs_task(runtime):
    """The recurring jobs of every library in the data folder (tagpup.jobs.recurring), in
    the process that runs them (runs_recurring_jobs)."""
    return recurring_jobs(runtime) if runs_recurring_jobs() else None


@background_task("release idle caches")
def _idle_caches_task(runtime):
    """Let go of each cache in the runtime's idle registry -- the models, the vectors, the
    web's caches -- once unused for the idle period (Runtime.idle)."""
    if runtime is None or not runtime.idle_after:
        return None
    return Every("ReleaseIdleCachesThread", runtime.release_idle, max(1.0, min(60.0, runtime.idle_after / 4)))


@background_task(FOLDER_WATCHER)
def _folder_watcher_task(runtime):
    """Each library's folders watched, and a folder synced, applied, by `runtime` when its notifications settle
    (tagpup.jobs.watching); the whole library at start. In the process that runs the
    recurring jobs, and never in one a test started unless it asks (runs_recurring_jobs):
    NO_JOBS means no watcher either."""
    if not runs_recurring_jobs():
        return None
    return folder_watcher(home_libraries, lambda library, folder: runtime.sync(library, folder=folder, apply=True))


@background_task(GRIDS_AHEAD)
def _grids_ahead_task(runtime):
    """Each library's Unknown Faces grid built before the Faces page asks for it (Runtime.grids_ahead): every library of
    the home as the server starts, and a library again when its index queue has nothing left waiting, its migration ends
    or the server writes its faces. Where the recurring jobs run
    (runs_recurring_jobs): never in a process a test started unless it asks, nor in a sandbox with NO_JOBS."""
    if runtime is None or not runs_recurring_jobs():
        return None
    return runtime.grids_ahead


@background_task(GATHER_FETCH)
def _gather_fetch_task(runtime):
    """The fetch job of event gathering (tagpup.jobs.gather_fetch): started by the owner's ask, in every server;
    an update's drain stops it after its item, each source's cursor keeping where Fetch again goes on."""
    from tagpup.jobs import gather_fetch
    return gather_fetch.FETCHER


@background_task(PHONE_ALERTS)
def _phone_alerts_task(runtime):
    """The server's one sender of phone alerts (tagpup.services.alerts.Sender), in every server: what alerts.tell queued,
    sent through ntfy by the settings beside the home's accounts file, asked at each send."""
    return alerts.Sender(tagpup_config.data_dir)


@background_task(RESOURCE_WARNINGS_TOLD)
def _resource_warnings_told_task(runtime):
    """Each new resource warning told to the owner's phone (resource_health.tell_new), a look a minute, where the
    server watches its resources (watches_resources): never in a server a test started unless it asks."""
    if not watches_resources():
        return None
    return Every("ResourceWarningsToldThread", resource_health.tell_new, resource_health.TELL_EVERY)


def watches_resources():
    """Does this server watch its own tree (tagpup.jobs.resource_watch)? Every server does, but one a test started
    (tagpup.ml.under_test), unless WATCH_RESOURCES says otherwise: a test's server would run netstat and nvidia-smi a
    minute beside its test."""
    asked = os.environ.get(WATCH_RESOURCES)
    if asked in ("0", "1"):
        return asked == "1"
    from tagpup.ml import under_test
    return not under_test()


def resource_watch(runtime, writer, *, ports, work, kept=dict, sweep_writer=None, checkout=None, related=(),
                   runners=dict, disks=list, **timings):
    """The server's resource watch (tagpup.jobs.resource_watch.Watch) over `runtime`'s process: a background task its
    start adds (RESOURCE_WATCH) where it watches (watches_resources). Handed in by the server's start,
    which reaches what this layer does not: `writer`, its records (tagpup.resource_records); `ports`, those it bound;
    `work()`, what runs now [(kind, subject)]; `kept()`, the servers of the registry, which the sweep keeps;
    `sweep_writer` and `checkout`, where the home is a checkout; `runners()`, the owners of the runs still running in
    its libraries; `disks()`, the disks it looks at (watched_disks). The card is tagpup.ml.gpu's; models kept loaded
    count as the server's work (MODELS_KEPT), so memory held by them is not growth, nor its context on the card within
    the idle release. A child past a ceiling is asked to stop by its index queue when it is one's indexer
    (IndexQueue.ask_to_stop), as Cancel asks."""
    def under_way():
        return list(work()) + ([(resource_watch_job.MODELS_KEPT, None)] if runtime.models_state()["loaded"] else [])

    def ask_to_stop(pid):
        return any(queue.ask_to_stop(pid) for queue in runtime.index_queues.values())
    return resource_watch_job.Watch(writer, ports=ports, work=under_way, card_use=gpu.card_use,
                                    card_holder=gpu.holder_now, card_turns=gpu.listen, kept=kept,
                                    sweep_writer=sweep_writer, checkout=checkout, related=related,
                                    runners=runners, ask_to_stop=ask_to_stop, disks=disks, **timings)


def watched_disks(data):
    """The resource watch's `disks()` (tagpup.jobs.resource_watch): [(word, folder)], the home's data folder `data` and,
    where the recycle copies (recycle_bin.mirror_root) are on another volume, Downloads, which holds them: one look a
    disk. Asked at each look, so a Downloads moved is followed. Downloads is handed as its nearest folder that is there,
    and handed in too when Windows cannot say a folder's volume: the home's look waits on no answer about Downloads, and a
    drive that is away is said by the look that cannot read it."""
    def disks():
        found = [(resource_watch_job.HOME, data)]
        if os.name != "nt":
            return found    # no copies waiting to be recycled off Windows: a delete is kept in the TagPup bin
        try:
            apart = recycle_bin.bin_volume(recycle_bin.mirror_root()) != recycle_bin.bin_volume(data)
        except (OSError, AttributeError, ValueError):   # bin_volume's: Windows cannot say
            apart = True
        if apart:
            found.append((resource_watch_job.DOWNLOADS, recycle_bin.nearest_existing(recycle_bin.downloads_folder())))
        return found
    return disks


def folder_watcher(libraries, sync_with, **timings):
    """The folder watcher (tagpup.jobs.watching.Watcher) over `libraries()`, each folder synced by `sync_with(library,
    folder)` -- a Runtime's sync, applied -- and a whole library's sync claimed as a run of the daily
    `sync` job (recurring.sync_whole), so the watcher and the recurring runner never walk one library at once (#2102);
    a folder's sync takes the library's walk (recurring.sync_folder), and waits for a run of the job to end (#2755).
    The catch-up at start is skipped for a library in step within CATCH_UP_SKIP, and a folder whose notifications were
    TagPup's own writes is not synced (sync.followed). `timings`: the Watcher's own (a test's shorter ones, its observer
    and clock)."""
    return watching.Watcher(libraries, watch_folders, sync_with, images.is_found,
                            recent=lambda library: sync_service.synced_whole_within(library, watching.CATCH_UP_SKIP),
                            whole=recurring.sync_whole, followed=sync_service.followed,
                            one_folder=recurring.sync_folder, **timings)


def watch_folders(library):
    """The folders to watch for `library`: its roots, from its settings read without
    stamping them, and the folders it holds photos in (tagpup.services.sync.watch_folders)."""
    return sync_service.watch_folders(library, peek_settings(library).roots)


#: The name of the thread each background task's stop runs on (Background.stop), followed by the task's.
STOPPING_THREAD = "Stopping "


class Background:
    """The background tasks one process runs: [(name, task)]."""

    def __init__(self, tasks):
        self._tasks = list(tasks)

    def names(self):
        return [name for name, _task in self._tasks]

    def task(self, name):
        """The task registered as `name` this process runs, or None: the Activity page asks
        the folder watcher what it watches and the recurring jobs' runner to run a job now."""
        for each, task in self._tasks:
            if each == name:
                return task
        return None

    def add(self, name, task):
        """Run `task` as `name` too: one the server's start makes with what only it has (RESOURCE_WATCH, its ports and
        its records), before start()."""
        if name in self.names():
            raise ValueError("a background task named %r runs already" % name)
        self._tasks.append((name, task))

    def start(self):
        for name, task in self._tasks:
            logger.info("Starting %s", name)
            task.start()

    def stop(self, timeout=30):
        """Stop each, waiting up to `timeout` in all -- one deadline, not one per task, so
        a drain's waits add up to what it was given. The names of those still running: a task
        whose stop said so, or whose stop had not returned by the deadline. Each stop runs on a
        daemon thread of its own, so one that never returns (a folder watch on a share that does
        not answer) cannot hold a drain past its deadline (2026-11-19); it is left to end on its own."""
        deadline = time.monotonic() + timeout
        stopping = []
        for name, task in self._tasks:
            said = []
            thread = threading.Thread(target=lambda task=task, said=said: said.append(task.stop(timeout)),
                                      name=STOPPING_THREAD + name, daemon=True)
            thread.start()
            stopping.append((name, thread, said))
        still = []
        for name, thread, said in stopping:
            thread.join(max(0.0, deadline - time.monotonic()))
            if thread.is_alive():
                logger.warning("The %s did not stop in %.3gs; left to stop on its own.", name, timeout)
                still.append(name)
            elif not said or not said[0]:
                still.append(name)
        return still

    def busy(self):
        """The names of those doing work now that an update must let finish."""
        return [name for name, task in self._tasks if task.busy()]


def background(runtime, registry=None):
    """The background tasks this process runs (BACKGROUND, or `registry`), made for `runtime`."""
    tasks = []
    for name, make in (BACKGROUND if registry is None else registry).items():
        task = make(runtime)
        if task is not None:
            tasks.append((name, task))
    return Background(tasks)


def fields(library):
    """The face for one operation's reads and writes of `library`'s photo files (tagpup.files.field_values.opened): an
    entry point's, in a `with` block, never kept. Opening it settles nothing: each write settles first, and the web
    server took settle_before_writes as the request opened the library."""
    return field_values.opened()


def index_folder(library, subfolders=True):
    """How this process adds a folder to `library` from its index queue: the CLI's `index`
    in a process of its own, from this code (tagpup.services.indexing.index_folder); with
    its subfolders unless not `subfolders`. The CLI matches the faces an index made with the named ones and writes
    nothing (tagpup.services.indexing.NEW_FACES): the same for every index route, TagPup's Add and sync's. Runs on
    the queue's thread, with the library it was handed. The
    rows it writes move the photos counter, which lets TagPup's cached scan of the folder go (FolderCache; #341)."""
    def index(folder, report):
        return indexing.index_folder(library, folder, tagpup_config.CODE_ROOT, report=report, subfolders=subfolders)
    return index


#: Why an applied sync did not run (see Runtime.sync).
NAMING_SAYS = "Names are being given from tags; a sync waits until it finishes."


def _frozen(settings):
    """A settings dict as a key: its items, a list as a tuple."""
    return tuple(sorted((key, tuple(value) if isinstance(value, list) else value)
                        for key, value in settings.items()))


def _build_clip(settings):
    # Here, not at the top: open_clip and torch take seconds to import.
    from tagpup.ml.clip import ClipModel
    return ClipModel(**settings)


def _build_faces(settings):
    """The face models of a library (LibrarySettings.faces): SCRFD and AdaFace, the one face model. MTCNN and FaceNet were
    deleted (2026-10-28, docs/OLD_MODEL_VESTIGES.md row 5): every library is on scrfd-adaface and holds no FaceNet
    vector, and the rule allows no other face model (tagpup.core.validation.FACE_MODELS)."""
    from tagpup.ml.scrfd_adaface import ScrfdAdaFace
    return ScrfdAdaFace()


#: The two parts of a library's settings that name a model, in the order of a model set.
PARTS = ("embedder", "faces")


def _set_of(settings):
    """The models a library's settings name, as one key: (its CLIP model's, its face models'), each _frozen. What a
    library uses, a run holds and a run is refused for are each this one key. A value a part cannot read is refused
    where it is set (tagpup.services.settings.change): none of the three libraries holds one."""
    return tuple(_frozen(getattr(settings, part)) for part in PARTS)


class RunModel:
    """What begin() hands a suggestion run: the run's model (tagpup.services.suggester.
    SuggestionModel), whatever it answers, and `end()`, which the run calls when it is
    done (tagpup.jobs.suggestions). Until then the runtime keeps what the run holds -- its
    photo index, its models -- however the library's settings change meanwhile."""

    def __init__(self, model, end):
        self._model = model
        self._end = end

    def __getattr__(self, name):
        return getattr(self._model, name)

    def end(self):
        self._end()


class _RunTurn:
    """One suggestion run's turn on the graphics card: taken the first time the run uses a
    model on the card (ensure), not before -- a run over photos whose vectors the library
    holds, and whose faces' detection it recorded (found or not: store.faces_detected),
    runs no model, and waits for no one -- and held until the run ends
    (close)."""

    def __init__(self, card, what, models, cancelled=None, report=None):
        self.card, self.what = card, what
        self.cancelled, self.report = cancelled, report
        self.needed = any(gpu.on_the_card(getattr(model, "device", None)) for model in models)
        self._hold = None
        self._closed = False
        self._lock = threading.Lock()

    def ensure(self):
        if not self.needed or self._hold is not None:
            return
        with self._lock:
            if self._hold is not None:
                return
            if self._closed:
                raise gpu.Cancelled("%s has ended" % self.what)
            waited = []

            def say(line):
                waited.append(line)
                if self.report is not None:
                    self.report(line)
            self._hold = self.card.hold(self.what, cancelled=self.cancelled, report=say)
            if waited and self.report is not None:
                self.report(None)

    def close(self):
        with self._lock:
            self._closed = True
            hold, self._hold = self._hold, None
        if hold is not None:
            hold.release()


class _OnTheCard:
    """A run's view of a model: each use takes the run's turn on the graphics card first
    (_RunTurn.ensure); everything else is the model's. `ready()` takes it without using
    the model: what PhotoEmbeddings and the suggester call before they look again for what
    an index may have written while they waited."""

    def __init__(self, model, turn):
        self._model, self._turn = model, turn

    def __getattr__(self, name):
        return getattr(self._model, name)

    def ready(self):
        self._turn.ensure()

    def load(self, *args, **kwargs):
        self._turn.ensure()
        return self._model.load(*args, **kwargs)

    def input_of(self, *args, **kwargs):
        # The processor's half, but it reads the loaded model's preprocessing, and the model loads on first use.
        self._turn.ensure()
        return self._model.input_of(*args, **kwargs)

    def embed_input(self, *args, **kwargs):
        self._turn.ensure()
        return self._model.embed_input(*args, **kwargs)

    def embed_inputs(self, *args, **kwargs):
        self._turn.ensure()
        return self._model.embed_inputs(*args, **kwargs)

    def embed_text(self, *args, **kwargs):
        self._turn.ensure()
        return self._model.embed_text(*args, **kwargs)

    def detect_and_embed_faces(self, *args, **kwargs):
        self._turn.ensure()
        return self._model.detect_and_embed_faces(*args, **kwargs)

    def detect_and_embed(self, *args, **kwargs):
        # The card's half of a detection; its other half, `picture`, uses no model and takes no turn.
        self._turn.ensure()
        return self._model.detect_and_embed(*args, **kwargs)


class _Lease:
    """One run's hold on a photo index and a set of models: `what` the run is ("Suggest Regatta (harbour)"), `models`
    the set it holds (_set_of) and `settings` its {part: settings} (PARTS), to name them to a run refused beside it.
    The startup warm-up holds one with no index (Runtime.warm_up).
    The runs under way are the runtime's leases, and nothing else: what is held is read from them."""

    def __init__(self, index, what, settings):
        self.index, self.what = index, what
        self.models, self.settings = _set_of(settings), {part: getattr(settings, part) for part in PARTS}
        self.ended = False


def _clip_name(embedder):
    """A CLIP model as the owner chose it: "ViT-SO400M-14-SigLIP2 (webli)"."""
    embedder = embedder or {}
    return "%s (%s)" % (embedder.get("model_name"), embedder.get("pretrained"))


def _differing(theirs, ours):
    """The settings two parts differ in, each as the run under way has it: "force_image_size 224". Two face models
    differing in their model differ in that alone: "model scrfd-adaface" (MTCNN's settings are not the other's)."""
    theirs, ours = theirs or {}, ours or {}
    keys = ["model"] if theirs.get("model") != ours.get("model") else sorted(set(theirs) | set(ours))
    return ", ".join("%s %s" % (key, theirs.get(key)) for key in keys if theirs.get(key) != ours.get(key))


def _unload(models):
    """Let each model's weights go: a model dropped still held its gigabytes on the GPU."""
    for model in models:
        unload = getattr(model, "unload", None)
        if callable(unload):
            try:
                unload()
            except Exception as e:
                logger.error("Could not unload a model: %s", e)


def on_the_card(models):
    """Does any of `models` (None for one not used) run on the graphics card? Else a turn is nothing to wait for, and
    what they work out is the processor's (the index's closing line says which)."""
    return any(gpu.on_the_card(getattr(model, "device", None)) for model in models if model is not None)


class Runtime:
    """What lives as long as the process: the models, one per set of settings a library
    it serves names, and each library's photo index for Suggest.

    `build_clip` and `build_faces` make a model from its settings (tagpup.ml.clip.ClipModel's
    keyword arguments; LibrarySettings.faces): a test's stand-ins are built so, one
    way, and are then held, kept and let go as a real model is. `read_only` reads
    each library's settings without stamping one that holds none (peek_settings): for a
    command that only looks.

    It lets go of what nothing uses. A model is kept while a library it has served names
    its settings, or a run holds it; when a library's settings change (seen at its next
    ask, or told by `settings_changed`) or it is forgotten, a model no longer so kept is
    dropped and unloaded -- it used to stay on the GPU beside its successor, one more for
    each change. A library's photo index replaced after its model changed is closed when
    the last run holding it ends, never under one.

    `idle_after`, seconds: what the process keeps only while it is used is registered in
    `idle` (tagpup.core.idle.IdleCaches) -- here the models, let go when none has been
    asked for in that long and no run holds one, and each library's photo index (its
    vectors), let go when not asked for in that long and no run holds it -- and
    release_idle() lets go of each so idle; the next Suggest builds them again. The web
    registers its own caches in the same `idle`. None keeps everything for the process's
    life (the CLI's, which is short). `clock` is time.monotonic, or a test's.
    """

    def __init__(self, build_clip=None, build_faces=None, read_only=False,
                 idle_after=None, clock=None, card=None, keep_models=False):
        #: The process's turn on the graphics card (tagpup.ml.gpu), or a test's: each model
        #: built is handed it. With `keep_models` -- the web server, which keeps its models
        #: between runs, for `idle_after` or, without one, for good (--release-models-after
        #: 0) -- the turn is kept with them and given up, every model unloaded first, when
        #: another process waits for it; without (the CLI), given up as each run ends (#774).
        self.card = card if card is not None else gpu.card()
        self.card.keep_when_idle = bool(keep_models)
        self.card.on_release = self._unload_every_model
        if keep_models:
            # What a waiter is told while no run holds it: given up within a second or two.
            self.card.idle_what = "the TagPup server's models, kept between runs (letting go)"
        self._build_clip = build_clip or _build_clip
        self._build_faces = build_faces or _build_faces
        self._read_only = read_only
        self.idle_after = idle_after
        #: What the process keeps only while it is used, and the one timer's registry.
        self.idle = IdleCaches(idle_after, clock=clock or time.monotonic)
        self.idle.register(MODELS, self._release_models, in_use=lambda: bool(self._leases))
        self.idle.register(PHOTO_INDEXES, self._release_indexes)
        self._clips = {}
        self._face_models = {}
        #: Guards the models, what each library uses, the indexes and the runs' leases.
        self._lock = threading.RLock()
        #: library.key -> the models it names (_set_of), as last asked.
        self._uses = {}
        #: library.key -> its photo index now.
        self._indexes = {}
        #: id(index) -> an index replaced while a run held it, closed when the last such run ends.
        self._retired = {}
        #: The runs under way: each its _Lease, until it ends. The models and the indexes held are theirs.
        self._leases = []
        #: Each library's index queue (tagpup.jobs.indexing.IndexQueue), one per library file (its key), made at its
        #: first ask and kept as long as this runtime: what the routes, the syncs, the watcher, Suggest's wait for an
        #: index and the drain (tagpup.web.lifecycle.under_way) reach. A test's runtime keeps its own.
        self.index_queues = PerLibrary(lambda library: indexing_jobs.IndexQueue(
            library.name, library, on_idle=lambda: self.grids_ahead.ask(library)))
        #: Each library's Unknown Faces grid built before anyone asks (tagpup.jobs.identify.BuildAhead): asked when its
        #: index queue has nothing left waiting (on_idle above), running only as the background task GRIDS_AHEAD, which
        #: the web server starts; never while the library is indexed or migrated.
        self.grids_ahead = identify_jobs.BuildAhead(
            home_libraries, identify_jobs.grid_caches, identify_jobs.build_progress,
            indexing=lambda library: self.index_queues.of(library).busy(),
            updating=lambda library: library_actions.updating(library.path))

    # ---- A library's settings --------------------------------------------------------

    def settings(self, library):
        """The library's settings, read now (library_settings; peek_settings for a
        read-only runtime): a change made in the dialog, or by another process, is seen
        by the next run."""
        return peek_settings(library) if self._read_only else library_settings(library)

    def model_key(self, library, settings=None):
        """The name the library's CLIP model's vectors are kept under (tagpup.store.embeddings)."""
        return store_embeddings.model_key(**(settings or self.settings(library)).embedder)

    def candidate_words(self, library):
        """The library's words CLIP is asked about a photo, before the tree's."""
        return self.settings(library).candidate_words

    def sync(self, library, folder=None, apply=False, index_new=True):
        """Bring `library` in step with its folders, or with `folder` (tagpup.services.sync):
        a dry run unless `apply`. A dry run reads the
        library's settings without stamping them, and writes nothing. Applied, the folders of
        new files go on this runtime's index queue for the library (index_queues),
        unless not `index_new`; they are indexed one at a time, after the sync returns. A sync that found files with no
        row queues them as new work, ahead of the jobs that only re-check (IndexQueue.start's `new`); one that only
        re-checks photos the index owes work does not (sync's own count, `new`, handed to its queue).

        What the entry points call -- the CLI's `sync`, the route --
        and what a recurring job calls as sync(library, apply=True), handed this Runtime by the entry point that runs
        the jobs, and the folder watcher.

        An applied sync is refused, nothing read or written, while "Name faces from tags" writes names in THIS process
        (naming_faces.writing): a sync that deletes, re-points or
        adds photos beside it changes what it read. Here, not in a route, so the run-now, the scheduled job and the watcher
        are closed alike whatever library the request named. The watcher's folder is brought in by its next notification
        or the daily catch-up. Another process's apply (the CLI) cannot see this process's job."""
        if apply and naming_faces.writing(library):
            return sync_service.not_run(NAMING_SAYS, apply, waited=True)
        settings = library_settings(library) if apply else peek_settings(library)
        if apply:
            settle_before_writes(library)
        queue = None
        if index_new:
            # A folder the library holds is indexed without its subfolders: they may be
            # folders to review, or ignored.
            # One job, one run of the indexer, for every folder of new files.
            def queue(folders, new=False):
                return self.index_queues.of(library).start(folders, index_folder(library, subfolders=False),
                                                           together=True, new=new)
        with fields(library) as opened:
            return sync_service.sync(library, folder, apply, opened, queue, roots=settings.roots, ignored=settings.ignored)

    def add(self, library, folders):
        """Add `folders` to `library` as the person asked (tagpup.services.libraries.add: TagPup's Add, the Faces page's
        folder manager), each queued on this runtime's index queue with its subfolders as new work: a folder added is
        new by definition, so its job waits ahead of any that only re-checks (IndexQueue.start's `new`;
        docs/plans/new-work-first.md)."""
        def queue(queued):
            return self.index_queues.of(library).start(queued, index_folder(library), new=True)
        return library_actions.add(library, folders, queue)

    def include(self, library, folder):
        """Add a folder to review to `library` (tagpup.services.sync.include): its own checks, then `add` as any folder is
        added, so the library holds it before its index starts."""
        settings = library_settings(library)
        return sync_service.include(library, folder, settings.roots, lambda folders: self.add(library, folders),
                                    settings.ignored)

    def settings_changed(self, library):
        """The library's settings have changed (tagpup.web.settings_routes, after a save):
        what it used and nothing else uses is let go now, not at its next ask -- the
        models unloaded, its photo index closed or, while a run holds it, closed when
        that run ends."""
        settings = self.settings(library)
        with self._lock:
            self._note(library, settings)
            index = self._indexes.get(library.key)
            if index is not None and index.model != self.model_key(library, settings):
                del self._indexes[library.key]
                self._retire(index)
            dropped = self._release()
        _unload(dropped)

    # ---- The models ------------------------------------------------------------------

    def clip(self, library, settings=None):
        """The CLIP model the library's settings name, built the first time any library
        on those settings asks for it. Its weights load on first use, or in warm_up."""
        settings = settings or self.settings(library)
        self.idle.used(MODELS)
        with self._lock:
            model = self._model(self._clips, self._build_clip, settings.embedder)
            dropped = self._note(library, settings) and self._release()
        _unload(dropped or ())
        return model

    def faces(self, library, settings=None):
        """The face models the library's settings name, built the first time any library
        on those settings asks for them. Their weights load on first use, or in warm_up.

        Every write of faces gets its face models here (the CLI's index, Suggest's begin, Just look included, the
        warm-up): tagpup.ml.scrfd_adaface.ScrfdAdaFace."""
        settings = settings or self.settings(library)
        self.idle.used(MODELS)
        with self._lock:
            model = self._model(self._face_models, self._build_faces, settings.faces)
            dropped = self._note(library, settings) and self._release()
        _unload(dropped or ())
        return model

    def _model(self, built, build, settings):
        key = _frozen(settings)
        if key not in built:
            model = built[key] = build(settings)
            model.gpu = self.card
        return built[key]

    def _unload_every_model(self):
        """Unload every model, keeping each built: the turn on the graphics card is being
        given up (tagpup.ml.gpu.Card.on_release), and the next use loads it again -- once
        this process has a turn again."""
        with self._lock:
            models = list(self._clips.values()) + list(self._face_models.values())
        _unload(models)

    def gpu_turn(self, what, models, cancelled=None, report=None):
        """A turn on the graphics card for `what` ("indexing Regatta (harbour)"), for as long
        as `models` are used: a Hold to release, waited for in order behind any other
        process (tagpup.ml.gpu.Card.hold, with `cancelled` and `report`); nothing to wait
        for when none of them runs on the card. What the CLI's index takes before its first
        photo."""
        if not on_the_card(models):
            return gpu.NoHold()
        return self.card.hold(what, cancelled=cancelled, report=report)

    def _note(self, library, settings):
        """Record which models `library` uses now. True when that changed from before."""
        if library is None:
            return False
        uses = _set_of(settings)
        before = self._uses.get(library.key)
        self._uses[library.key] = uses
        return before is not None and before != uses

    def _release(self):
        """Drop each model no library uses and no run holds; returns them, to unload
        outside the lock. Under the lock."""
        dropped = []
        for position, built in enumerate((self._clips, self._face_models)):
            kept = {uses[position] for uses in self._uses.values()} | {lease.models[position] for lease in self._leases}
            for key in list(built):
                if key not in kept:
                    dropped.append(built.pop(key))
        if dropped:
            logger.info("Letting go of %d model(s) no library uses any more.", len(dropped))
        return dropped

    def _drop_other_sets(self, models):
        """Drop each model built of another set than `models`, whichever library names it: what a run beginning on
        `models` does once no run holds another set (_refuse_another_set), so the process never has two sets on the
        graphics card, one after the other (#761). Those of `models` stay, kept for the next run. Returns them, to
        unload outside the lock. Under the lock."""
        dropped = []
        for position, built in enumerate((self._clips, self._face_models)):
            for key in list(built):
                if key != models[position]:
                    dropped.append(built.pop(key))
        if dropped:
            logger.info("Letting go of %d model(s) of another library's settings before a run on others.", len(dropped))
        return dropped

    def _holds(self, index):
        """Does a run under way hold `index`? Under the lock."""
        return any(lease.index is index for lease in self._leases)

    def release_idle(self):
        """Let go of what has not been used for `idle_after` seconds and nothing holds (the
        `idle` registry): the server otherwise keeps a few GB of GPU memory and
        each opened library's vectors all day for a Suggest that may not come. The names
        let go."""
        released = self.idle.release_idle()
        if released:
            logger.info("Let go of %s, unused for %d minutes; the next use makes them again.",
                        ", ".join(released), round(self.idle_after / 60))
        return released

    def models_state(self):
        """What the process has loaded: {"loaded": ["CLIP", "faces"] (those in memory), "in_use":
        a run holds one, "held_by": what each run holding them is (a Suggest, or the startup warm-up: WARM_UP), once each,
        "last_used": seconds since a model was last asked for, or None
        when none has been since they were let go, "release_after": the idle period in
        seconds, or None}. What the Activity page shows."""
        with self._lock:
            clips = list(self._clips.values())
            faces = list(self._face_models.values())
            held_by = list(dict.fromkeys(lease.what for lease in self._leases))

        def loaded(models):
            return any(callable(getattr(m, "loaded", None)) and m.loaded() for m in models)
        names = [name for name, models in (("CLIP", clips), ("faces", faces)) if loaded(models)]
        return {"loaded": names, "in_use": bool(held_by), "held_by": held_by,
                "last_used": self.idle.idle_for(MODELS) if names else None, "release_after": self.idle_after}

    def unload_models_now(self):
        """The owner's Unload models now: every model let go and the turn on the graphics
        card given up at once -- unless a run holds one, when nothing is touched.
        Returns {"unloaded": [names that were loaded], "busy": bool, "held_by": what holds them (models_state)}."""
        before = self.models_state()
        if not self.idle.release_now(MODELS):
            return {"unloaded": [], "busy": True, "held_by": self.models_state()["held_by"] or before["held_by"]}
        return {"unloaded": before["loaded"], "busy": False, "held_by": []}

    def _release_models(self):
        """Every model, when no run holds one (the registry asks in_use first). How many."""
        with self._lock:
            if self._leases:
                return 0
            dropped = list(self._clips.values()) + list(self._face_models.values())
            self._clips.clear()
            self._face_models.clear()
        _unload(dropped)
        # Nothing left on the card to keep the turn for.
        self.card.release_if_idle()
        return len(dropped)

    def _release_indexes(self):
        """Each library's photo index no run holds: closed, its vectors let go; the next
        ask makes and loads it again. How many."""
        with self._lock:
            idle = [(key, index) for key, index in self._indexes.items() if not self._holds(index)]
            for key, _index in idle:
                del self._indexes[key]
            for _key, index in idle:
                self._retire(index)
        return len(idle)

    def warm_up(self, libraries=()):
        """Load the CLIP model and the face models of one set of settings, so the first
        Suggest does not pay for them: those of `libraries` -- the startup library, or
        every library in the data folder -- that most of them share (the first, on a
        tie). One set, not one per distinct set: each is gigabytes on the GPU, and a set
        no one opens would sit there. It stamps no library: their settings are read as
        they are (peek_settings).

        The old server's warm-up made a PhotoIndex on the startup library and loaded it in
        the background, keeping it open until the process ended -- and a thread that
        started after the file had gone made an empty library in its place
        (docs/findings.md, #99). The models are the process's; a library is a request's.

        Only when no one has to wait for the graphics card (tagpup.ml.gpu.Card.try_hold):
        with an index or a Suggest holding it or waiting for it, the warm-up is skipped and
        the first Suggest loads the models (#750).

        While it loads it is a run under way, holding its set (a _Lease, ended in a finally): a Suggest in a library naming
        another set is refused until it ends, as beside any run (#1423); with a run of another set under way, it warms
        nothing.
        """
        counts, first = collections.Counter(), {}
        for library in libraries:
            try:
                settings = peek_settings(library)
                key = _set_of(settings)
            except Exception as e:
                logger.error("Could not read the settings of %s to warm its models: %s", library.name, e)
                continue
            counts[key] += 1
            first.setdefault(key, (library, settings))
        if not counts:
            return
        # most_common keeps the first seen of equal counts first.
        library, settings = first[counts.most_common(1)[0][0]]
        lease = _Lease(None, WARM_UP, settings)
        with self._lock:
            if self._another_set(lease.models) is not None:
                logger.info("Not warming the models: a Suggest on other models is under way.")
                return
            self._leases.append(lease)
        try:
            self._warm(library, settings, WARM_UP)
        finally:
            self._end(lease)

    def _warm(self, library, settings, what):
        """warm_up's loading, under its lease."""
        try:
            faces = self.faces(library, settings)
            models = (self.clip(library, settings), faces)
        except Exception as e:
            logger.error("Could not make the models to warm them up: %s", e)
            return
        hold = gpu.NoHold()
        if on_the_card(models):
            hold = self.card.try_hold(what)
            if hold is None:
                holder = gpu.read_holder(self.card.where)
                logger.info("Not warming the models: the graphics card is in use by %s, or a process waits "
                            "for it. The first Suggest loads them.",
                            (holder or {}).get("what") or "another TagPup program")
                return
        with hold:
            logger.info("Background thread starting CLIP model warmup...")
            try:
                clip = models[0]
                clip.load()
                clip.embed_text("warmup")
                logger.info("Background CLIP model warmup completed successfully.")
            except Exception as e:
                logger.error("Error warming up CLIP model: %s", e)

            try:
                logger.info("Background thread starting Face model warmup...")
                # Building the model loads nothing; its weights load on first use. So a
                # warm-up that only built it reported the face models warm while the first
                # Suggest still paid for loading them.
                models[1].load()
                logger.info("Background Face model warmup completed successfully.")
            except Exception as e:
                logger.error("Error warming up Face models: %s", e)

    def warm_up_in_background(self, libraries=()):
        """warm_up on a daemon thread; returns the thread."""
        thread = threading.Thread(target=self.warm_up, args=(list(libraries),), name="WarmupModelsThread",
                                  daemon=True)
        thread.start()
        return thread

    # ---- Each library's photo index ---------------------------------------------------

    def _index(self, library, model_key):
        """The library's photo index under `model_key`, made if it has none or its model
        has changed (the one replaced retired). Under the lock; not loaded here."""
        self.idle.used(PHOTO_INDEXES)
        index = self._indexes.get(library.key)
        if index is not None and index.model != model_key:
            del self._indexes[library.key]
            self._retire(index)
            index = None
        if index is None:
            index = self._indexes[library.key] = search.PhotoIndex(library.path, model_key)
        return index

    def _retire(self, index):
        """An index no longer the library's: closed now, or, while a run holds it, when
        the last such run ends. A run's connection was closed under it. Under the lock."""
        if self._holds(index):
            self._retired[id(index)] = index
        else:
            index.close()

    def photo_index(self, library, settings=None):
        """This library's photo index for Suggest, made once and brought up to date.

        The startup library's was made at startup and never reloaded, so photos indexed
        and tags saved since never reached Suggest. Every other library had none, and
        loaded its whole index again on every run. Each library keeps one, and it is
        loaded again only when the photos table has changed -- or made again when the
        library's CLIP model has, the old one closed once no run holds it.
        """
        model_key = self.model_key(library, settings)
        with self._lock:
            photo_index = self._index(library, model_key)
        photo_index.reload_if_changed()
        return photo_index

    def forget(self, library):
        """Drop a library: its photo index (closed, or when the last run holding it ends)
        and the models no other library uses."""
        with self._lock:
            self._uses.pop(library.key, None)
            index = self._indexes.pop(library.key, None)
            if index is not None:
                self._retire(index)
            dropped = self._release()
        _unload(dropped)

    # ---- What a suggestion run is given ----------------------------------------------

    def begin(self, library, remember=True, what=None, cancelled=None, report=None):
        """Ready the suggester for a run over `library`, on the run's thread: what
        tagpup.jobs.suggestions calls (tagpup.services.suggester.SuggestionModel). The
        library's settings are read once for the run, and what it is given -- its photo
        index, its models -- is held until it ends (RunModel.end): a model change
        meanwhile leaves the run on what it began with. Not `remember`: a run that only
        looks (Just look, a folder the library does not hold) reads the library and keeps
        nothing in it.

        The models it is given take the process's turn on the graphics card the first
        time the run uses one (_RunTurn), as `what` ("Suggest Regatta (harbour)"), and
        hold it until the run ends: `report(line)` hears the waiting line meanwhile, and
        None once the turn is had; `cancelled()` true stops the wait (gpu_turns.Cancelled).

        Refused, gpu_turns.OtherModelsInUse and nothing begun, while another run holds models of other settings: a
        library naming another CLIP model (or face settings) waits for the run before it to end (#761). Begun, the models
        of any other set, kept after the runs that used them, are let go before this run uses its own: one set on the
        card, at once or one after the other; those of its own set are kept, for the idle period. They are let go only
        once this run's are made and its lease held: a run whose models cannot be made lets go of nothing (#1424)."""
        settings = self.settings(library)
        model_key = self.model_key(library, settings)
        what = what or "Suggest in %s" % library.name
        with self._lock:
            self._refuse_another_set(library, settings)
            photo_index = self._index(library, model_key)
            faces = self.faces(library, settings)
            clip = self.clip(library, settings)
            lease = _Lease(photo_index, what, settings)
            self._leases.append(lease)
            dropped = self._drop_other_sets(lease.models)
        # Before the run's first use loads its own (a model built loads nothing until it is used).
        _unload(dropped)
        turn = _RunTurn(self.card, what, (clip, faces), cancelled, report)
        clip, faces = _OnTheCard(clip, turn), _OnTheCard(faces, turn)

        def end():
            turn.close()
            self._end(lease)
        try:
            photo_index.reload_if_changed()
            model = suggester.model_for_run(photo_index, clip, faces, settings.candidate_words, remember=remember,
                                            embeddings=self.embeddings(library, photo_index, clip, remember=remember))
        except BaseException:
            end()
            raise
        return RunModel(model, end)

    def text_vector(self, library, text, what, cancelled=None):
        """(model key, vector) of `text` under the library's photo model: Suggest's CLIP model (`clip`), its turn on the
        graphics card taken as `what` for this one call as a Suggest run takes it (_RunTurn), and given up after. The words
        of a fixed prompt, whose vector a caller keeps (tagpup.services.albums: Picked for you). `cancelled()` true stops
        the wait for the card (gpu_turns.Cancelled); refused, gpu_turns.OtherModelsInUse, while a run holds another set
        of models. A model that cannot be loaded raises as its load does."""
        settings = self.settings(library)
        with self._lock:
            self._refuse_another_set(library, settings)
            clip = self.clip(library, settings)
            lease = _Lease(None, what, settings)
            self._leases.append(lease)
            dropped = self._drop_other_sets(lease.models)
        _unload(dropped)
        turn = _RunTurn(self.card, what, (clip,), cancelled)
        try:
            return self.model_key(library, settings), _OnTheCard(clip, turn).embed_text(text)
        finally:
            turn.close()
            self._end(lease)

    def _another_set(self, models):
        """The run under way (its _Lease) holding other models than `models`, or None: this process holds one set at a
        time, whichever libraries name them (#761). Under the lock."""
        return next((other for other in self._leases if other.models != models), None)

    def _refuse_another_set(self, library, settings):
        """Raise gpu_turns.OtherModelsInUse when a run under way holds other models than `settings` name
        (_another_set). The sentence names the setting that differs. Under the lock."""
        models = _set_of(settings)
        other = self._another_set(models)
        if other is not None:
            clip = other.settings["embedder"]
            if other.models[0] == models[0]:
                theirs = "face models with %s; %s names other face settings" % (
                    _differing(other.settings["faces"], settings.faces), library.name)
            elif _clip_name(clip) != _clip_name(settings.embedder):
                theirs = "the CLIP model %s; %s names %s" % (_clip_name(clip), library.name, _clip_name(settings.embedder))
            else:
                theirs = "the CLIP model %s with %s; %s names it with %s" % (
                    _clip_name(clip), _differing(clip, settings.embedder), library.name,
                    _differing(settings.embedder, clip))
            raise gpu_turns.OtherModelsInUse(
                "%s is using %s, and TagPup holds one set of models at a time. Nothing was suggested: "
                "Suggest again once it has ended." % (other.what, theirs))

    def _end(self, lease):
        """A run is done: what it held, and nothing else uses, is let go."""
        with self._lock:
            if lease.ended:
                return
            lease.ended = True
            self._leases.remove(lease)
            self.idle.used(MODELS)
            self.idle.used(PHOTO_INDEXES)
            if not self._holds(lease.index):
                retired = self._retired.pop(id(lease.index), None)
                if retired is not None:
                    retired.close()
            dropped = self._release()
        _unload(dropped)

    def embeddings(self, library, photo_index, clip=None, remember=True):
        """The photos' vectors under a CLIP model, kept in `photo_index`: the one maker of a search.PhotoEmbeddings
        that makes vectors (#2603: Suggest's was built without ffmpeg and refused every clip). `clip` is the library's
        when not given; a run's (begin: on the card), embed-photos' (another model's) or a harness's is handed in.
        A clip's vector is made of the frames the machine's ffmpeg gives (tagpup.config.locate_ffmpeg, a prerequisite
        of every process that makes one: config.ffmpeg_problem, checked where it starts). Not `remember`: nothing made
        is kept (a Just look run)."""
        return search.PhotoEmbeddings(self.clip(library) if clip is None else clip, photo_index, remember=remember,
                                      ffmpeg=tagpup_config.locate_ffmpeg,
                                      ffmpeg_problem=tagpup_config.ffmpeg_problem)
