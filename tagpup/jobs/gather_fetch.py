"""The fetch job of event gathering (docs/plans/event-gathering.md, F5): each source of a gathering pressed, fetched on
one thread of the process's own, never a request's (tagpup.services.gather_fetch), one source at a time, a run of the
job recorded in the gathering's library (job_runs.run: the Activity page lists it). A press names its one source
(plan gather-redesign, S4): no other source of the gathering is begun or started again by it, and it waits only
behind the run under way and those pressed before it.

It is one of the server's background tasks (tagpup.runtime, GATHER_FETCH): an update's drain stops it, and it is busy
only while stopping, which ends after the item under way; what it took in is kept and each source's cursor says where
Fetch again goes on. A source pressed twice while it waits is fetched once; pressed while it runs, once more after
(a Picker source started over mid-run fetches its new session then). Asked while stopped (the drain under way), it is refused with a sentence.

A gathering's settle (gather_fetch.settle: its candidates taken in and never settled dated and checked) is the same
queue's other item: a guest's drop asks it once a file is whole (`settle`; tagpup.web.drop_routes), never settling in
the guest's request. Once a gathering's fetch or settle has stopped and none waits, an ended gathering's held files
are let go (gatherings.let_go_of_ended): a Cancel while it ran wrote the end and left them to this. One per gathering: asked while it or the gathering's fetch waits it is that one (a fetch settles
first), asked while either runs it is one more after. It is not recorded as a run (a drop is many small ones): a failure
is the log's, and its candidates wait for the next settle. A settle is the gathering's fetching (`fetching`): Finish is
refused meanwhile, and the review reads the gathering again until it ends. Each settle logs how many it settled, and
what stopped it part way. A drain stops a settle between candidates and
forgets one asked, as it does a fetch; the next server's start settles what is left (`settle_left`).

A settle or fetch first takes in the gathering's guests' files received whole (drop.take_in_whole); one whose note,
part or copy could not be read or written just now is left whole, and the job asks the gathering's settle once more at
once (`_again_if_left`): its guest was told it was received, and once nothing waits Finish would remove it. Once only:
one that fails again waits for the next guest's file, a Fetch or the server's start, the log saying why each time.
"""
import collections
import logging
import threading

from tagpup.core.result import Conflict
from tagpup.services import gather_fetch, gatherings, job_runs
from tagpup.services.sources import drop

logger = logging.getLogger(__name__)

JOB = "gather fetch"
UPDATING = "TagPup is moving to a new version: Fetch again in a moment."


class Fetcher:
    """The process's fetch job: ask(), and the background task's start(), stop() and busy()."""

    def __init__(self):
        self._lock = threading.Lock()
        # (data folder, gathering id, the source's key) -> the library to fetch it in; (..., None) -> None: a settle
        self._asked = collections.OrderedDict()
        self._now = None
        self._again = set()   # (data folder, gathering id) of a settle the job asked once more itself (_again_if_left)
        self._thread = None
        self._stop = threading.Event()
        self._closed = False

    def ask(self, library, data_folder, gathering_id, keyed):
        """Fetch the gathering's source `keyed` (source, account_id, place), on the job's thread. Conflict while the
        server is being updated."""
        if not self._queue((data_folder, gathering_id, keyed), library):
            raise Conflict(UPDATING)

    def settle(self, data_folder, gathering_id):
        """Settle the gathering's candidates never settled, on the job's thread (the module). Let go while the server is
        being updated: the next start settles them."""
        self._queue((data_folder, gathering_id, None), None)

    def settle_left(self, data_folder, library):
        """Settle each open gathering of `library` holding candidates never settled: the server's start, once the
        library is brought up to date (tagpup_web)."""
        for gathering_id in gather_fetch.left_unsettled(data_folder, library):
            self.settle(data_folder, gathering_id)

    def _queue(self, key, library):
        """`key` asked for, a source's fetch when `library` is given, else the gathering's settle (none queued while a
        fetch of the gathering waits: it settles first): False while the server is being updated."""
        with self._lock:
            if self._closed:
                return False
            if library is not None or not any(asked[:2] == key[:2] and asked[2] is not None for asked in self._asked):
                self._asked[key] = library
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="GatherFetchThread", daemon=True)
                self._thread.start()
            return True

    def fetching(self, gathering_id):
        """Is the gathering's fetch or settle running or waiting?"""
        with self._lock:
            return (self._now is not None and self._now[1] == gathering_id) or any(
                key[1] == gathering_id for key in self._asked)

    def held(self, gathering_id):
        """The keys of the gathering's sources whose fetch runs or waits now (gatherings.one shows each fetching)."""
        with self._lock:
            return frozenset(key[2] for key in list(self._asked) + [self._now]
                             if key is not None and key[1] == gathering_id and key[2] is not None)

    def _loop(self):
        while True:
            with self._lock:
                if not self._asked or self._stop.is_set():
                    self._thread = None
                    return
                self._now, library = self._asked.popitem(last=False)
                data_folder, gathering_id, keyed = self._now
                again = (data_folder, gathering_id) in self._again
                self._again.discard((data_folder, gathering_id))
            what = "fetch"
            try:
                if library is not None and not gather_fetch.to_fetch(data_folder, gathering_id, keyed):
                    library = None   # a source done or gone by the time its turn came: no run, the files it took in settled
                what = "settle" if library is None else "fetch"
                if library is None:
                    settled = gather_fetch.settle(data_folder, gathering_id, self._stop.is_set)
                    logger.log(logging.WARNING if settled.errors else logging.INFO,
                               "The settle of gathering %d settled %d candidate(s)%s", gathering_id, settled.changed,
                               "; " + settled.message() if settled.errors or settled.refused else "")
                else:
                    with job_runs.run(library, JOB, library.name) as run:
                        run.ends(gather_fetch.fetch(library, data_folder, gathering_id, self._stop.is_set, keyed))
            except Exception:
                logger.exception("The %s of gathering %d failed", what, gathering_id)
            finally:
                with self._lock:
                    self._now = None
            if not again:
                self._again_if_left(data_folder, gathering_id)
            self._let_go_if_ended(data_folder, gathering_id)

    def _again_if_left(self, data_folder, gathering_id):
        """The gathering's settle asked once more when its pass left a guest's file whole (drop.waiting): the module."""
        try:
            left = gathering_id in drop.waiting(data_folder)
        except Exception:   # its notes not read just now: the next guest's file, a Fetch or the start passes again
            logger.exception("The drop uploads of gathering %d left by its pass were not read", gathering_id)
            return
        if left:
            with self._lock:
                self._again.add((data_folder, gathering_id))
            self.settle(data_folder, gathering_id)

    def _let_go_if_ended(self, data_folder, gathering_id):
        """The held files of the gathering let go when it ended while it was fetched (a Cancel: the module), once no
        fetch or settle of it waits."""
        if self.fetching(gathering_id):
            return
        try:
            files, size = gatherings.let_go_of_ended(data_folder, gathering_id)
        except Exception:   # the next start's sweep removes them by the same rule
            logger.exception("The held files of ended gathering %d were not let go", gathering_id)
            return
        if files:
            logger.info("Gathering %d ended while it was fetched: %d held file(s) let go, %d bytes", gathering_id,
                        files, size)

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
            self._again.clear()
            thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    def busy(self):
        thread = self._thread
        return self._stop.is_set() and thread is not None and thread.is_alive()


#: The process's one fetch job.
FETCHER = Fetcher()
