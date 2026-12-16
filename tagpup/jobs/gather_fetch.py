"""The fetch job of event gathering (docs/plans/event-gathering.md, F5): each gathering asked for, fetched on one thread
of the process's own, never a request's (tagpup.services.gather_fetch), one gathering at a time, a run of the job
recorded in the gathering's library (job_runs.run: the Activity page lists it).

It is one of the server's background tasks (tagpup.runtime, GATHER_FETCH): an update's drain stops it, and it is busy
only while stopping, which ends after the item under way; what it took in is kept and each source's cursor says where
Fetch again goes on. A gathering asked for twice while it waits or runs is fetched once more at most (its sources not
done). Asked while stopped (the drain under way), it is refused with a sentence.
"""
import collections
import logging
import threading

from tagpup.core.result import Conflict
from tagpup.services import gather_fetch, job_runs

logger = logging.getLogger(__name__)

JOB = "gather fetch"
UPDATING = "TagPup is moving to a new version: Fetch again in a moment."


class Fetcher:
    """The process's fetch job: ask(), and the background task's start(), stop() and busy()."""

    def __init__(self):
        self._lock = threading.Lock()
        self._asked = collections.OrderedDict()   # (library path, gathering id) -> (library, data folder)
        self._now = None
        self._thread = None
        self._stop = threading.Event()
        self._closed = False

    def ask(self, library, data_folder, gathering_id):
        """Fetch the gathering's sources not done, on the job's thread. Conflict while the server is being updated."""
        with self._lock:
            if self._closed:
                raise Conflict(UPDATING)
            self._asked[(library.path, gathering_id)] = (library, data_folder)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="GatherFetchThread", daemon=True)
                self._thread.start()

    def fetching(self, gathering_id):
        """Is the gathering's fetch running or waiting?"""
        with self._lock:
            return self._now == gathering_id or any(key[1] == gathering_id for key in self._asked)

    def _loop(self):
        while True:
            with self._lock:
                if not self._asked or self._stop.is_set():
                    self._thread = None
                    return
                (_path, gathering_id), (library, data_folder) = self._asked.popitem(last=False)
                self._now = gathering_id
            try:
                with job_runs.run(library, JOB, library.name) as run:
                    run.ends(gather_fetch.fetch(library, data_folder, gathering_id, self._stop.is_set))
            except Exception:
                logger.exception("The fetch of gathering %d failed", gathering_id)
            finally:
                with self._lock:
                    self._now = None

    def wait(self, timeout=30):
        """Until nothing runs or waits (a test's); True when so."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return self._thread is None or not self._thread.is_alive()

    # --- the background task (tagpup.runtime) ---
    def start(self):
        with self._lock:
            self._closed = False
            self._stop.clear()

    def stop(self, timeout=30):
        """The drain: the run under way stops after its item; the gatherings asked for and not begun are forgotten (no
        automatic fetch after the update: the owner presses Fetch again), so `fetching` answers no for them."""
        with self._lock:
            self._closed = True
            self._stop.set()
            self._asked.clear()
            thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    def busy(self):
        thread = self._thread
        return self._stop.is_set() and thread is not None and thread.is_alive()


#: The process's one fetch job.
FETCHER = Fetcher()
