"""Folders waiting to be added to a library, and the one worker adding them.

Indexing is GPU-bound, so a library's folders are indexed one at a time: two at once do
not go twice as fast so much as make each other crawl. Asking for ten should still be
one action, not a wait beside the machine between each.

The Faces page had this queue. TagPup started a thread per folder, so two folders asked for
together were indexed at once. A runtime -- one a process -- has one queue per library file
(tagpup.runtime.Runtime.index_queues), which lasts as long as it: what waits is not saved
(docs/ARCHITECTURE.md, the `jobs` table).

Each run of the indexer has a tag (tagpup.core.runs.index_tag), held while it runs, so
its lines in this process's log and in the indexer's own (the CLI it starts writes
indexer-<library>-<run>.log) can be shown together. What became of a run is its row (below), never kept here: the
queue holds what waits and the run under way, as long as the process lives.

Each run of the indexer is a run of the job `index` (job_runs.INDEX) in the library's `job_runs` too (DECISIONS 2026-10-28, ACTIVITY REWORK),
a recorded run (tagpup.services.job_runs.run, whose lifecycle it is) claimed by this process as it takes the job -- under the run that queued it (a sync's), from the tags it was queued under
-- told how far it got from the indexer's lines (tagpup.services.job_runs.tell, through index_folder), and ended with its
counts and its message -- tried for job_runs.RECORD_WITHIN, as its claim is, so the next index never waits a writer out,
and one the library was being written for then written once it is free, on a thread of its own; every end that could
not be written is tried again as the queue's next index of the library is claimed (job_runs.run), and stays to be tried
at each after (so a run of this live server stays `running` only while the library cannot be
written); its row holds, from the claim on, the run's tag (`changed["run"]`), which the indexer's own log is named by, how
many folders it indexes (`folders`) and the tags of the syncs it is part of (`syncs`, tagpup.core.runs.syncs: a sync's
own record is written as it ends, so no parent names it), which the Activity page finds the run's lines by. Only
the claiming process writes a run's row: the indexer the queue starts claims none. A row that
cannot be written -- the library behind this version's schema, being written, gone -- is logged, and the index runs as
it would have.
"""
import collections
import logging
import os
import threading
import time

from tagpup.core import actor, gpu_turns, paths, runs
from tagpup.core.result import Result
from tagpup.services import bake_after_index, job_runs
from tagpup.services import indexing as indexing_service
from tagpup.services import photos as photo_actions

logger = logging.getLogger(__name__)

#: What a folder nobody has asked about reports.
READY = {"status": "completed", "percent": 100, "message": "Ready"}

#: What a folder queued once more after a run that began before its files arrived says.
AGAIN = "Indexing again: files arrived in it while it was being indexed..."

#: What the run of an index whose thread stopped before it said how it ended (a BaseException) says.
STOPPED = "The index stopped before it ended; the server's log says why."
#: How many of its last runs that ended a queue names in now() (`ended`): a page that heard none of them -- its asks
#: failing for up to a minute (web/common/poll.js), hidden meanwhile, or more ending inside one ask -- sees each end at its
#: next answer while no more than this many ran since, and of more, how many it did not hear: each end is numbered
#: (`seq`) and the queue says how many ended (`ended_count`, #4247).
ENDED_KEPT = 10

def _tell_to_stop(progress):
    """Write the stop file of the run `progress` reports (tagpup.services.indexing.STOP_FILE): whether it was written."""
    if not progress.stop_file:
        return False
    try:
        with open(progress.stop_file, "w", encoding="utf-8") as handle:
            handle.write("stop")
    except OSError as e:
        logger.warning("Could not tell the indexer to stop: %s", e)
        return False
    return True


def _folders_of(job):
    """The folders a job indexes: one, or a batch's (IndexQueue.start's `together`)."""
    return job.get("folders") or [job["folder"]]


class _Progress:
    """What a run of the indexer reports through: `report(message, percent)` into its
    status, with when it last reported (`progressed`: a run that stopped moving is told from a long one), and
    `stop_file`, set by tagpup.services.indexing while its indexer runs: the
    file that stops it while it waits for the graphics card; `child`, its indexer's process id then; and
    `past_a_ceiling`, true once the server asked it to stop for a resource ceiling (stopping): its message then says so
    whatever the indexer prints, and its end says why (indexing_service.STOPPED_PAST_A_CEILING)."""

    def __init__(self, status):
        self.status = status
        self.stop_file = None
        self.child = None
        self.past_a_ceiling = False
        self._lock = threading.Lock()   # the run's thread reports, the resource watch's asks it to stop

    def stopping(self):
        """Asked to stop for a resource ceiling: said in its message from now on."""
        with self._lock:
            self.past_a_ceiling = True
            self.status["message"] = "Stopping: the indexer went past a resource ceiling..."

    def __call__(self, message=None, percent=None):
        with self._lock:
            if message is not None and not self.past_a_ceiling:
                self.status["message"] = message
        if percent is not None:
            self.status["percent"] = percent
        if message is not None or percent is not None:
            self.status["progressed"] = job_runs.stamp(time.time())


class IndexQueue:
    """One library's folders: those waiting, the one being indexed, and what became of
    each.

    The waiting list and the worker are only changed under the lock. Start, cancel and
    the worker each rewrote the list without one, so a job the worker had just taken
    could be written back by a start and indexed twice; and a worker that had found the
    list empty still looked alive to a start in the moment before it cleared itself,
    leaving that start's folder with nothing to index it.
    """

    def __init__(self, library=None, recorded_in=None, on_idle=None):
        #: The library's name: what its runs' tags and the Activity page name it by.
        self.library = library
        #: Called with nothing once a pass of the worker (run_pending) has found nothing left waiting, its worker gone:
        #: the Runtime's ask for the library's Unknown Faces grid built ahead, once for a batch of 20 folders, not 20
        #: times. None for a queue made without a runtime.
        self._on_idle = on_idle
        #: The Library its runs of the indexer are recorded in (job_runs.INDEX); None for a queue made without one -- the tests of
        #: its scheduling alone -- which records none.
        self._recorded_in = recorded_in
        self._lock = threading.RLock()
        #: {"folder", "index", "new", ...}, in the order they will run (_place): the new ones (files with no row) first,
        #: then the rest, each group in the order asked. The worker takes the first; active() and now() list them so.
        self._pending = []
        self._runner = None
        #: Folder key -> where that folder has got.
        self._statuses = {}
        #: The run under way: {"run", "started", "folders", "paths", "name", "status"}, or None.
        self._current = None
        #: The last runs that ended, oldest first, each {"run", "paths", "seq"}: what now() names as `ended`.
        self._ended = collections.deque(maxlen=ENDED_KEPT)
        #: How many of this queue's runs ended (the `seq` of the last), and the tag of its first run, which they are counted
        #: from: a queue made again -- a server started again, the library let go -- counts from a run of its own, so a page
        #: that heard another queue's ends tells this one's from them (web/common/job-line.js endsHeard).
        self._ends = 0
        self._ends_from = None
        #: The folders of the run under way, and what it reports through (_Progress).
        self._current_folders = []
        self._progress = None
        #: Folder key -> the start that was skipped because that folder was being indexed:
        #: {"folder", "index", "together", "parents", "new"} (new when any ask of it was). Files that arrived after the run
        #: looked at the folder are not in it; the run's end queues the folder once more,
        #: unless a cancel dropped it meanwhile.
        self._missed = {}

    def start(self, folders, index, together=False, new=False):
        """Queue folders to be indexed by `index(folder, report)`, which returns
        a Result and calls `report(message, percent)` as it goes, and start the worker
        unless it is running. `together`: the folders queued are one job, and `index` is
        handed their list -- one run of the indexer for them all (sync's new files).

        A folder asked for twice, or already waiting, is queued once. One being indexed now
        is not queued, but remembered: files that arrived in it after the run began are
        not in that run, so when it ends completed the folder is queued once more (a
        watcher's sync queues the folder of what arrived during an index, #1565). One that
        is not a folder is reported, not queued. Refused when none is a folder.

        `new`: the folders hold files with no row -- a folder added, a sync's new files -- so the job waits ahead of
        every job that does not, behind the new ones asked before it; the run under way is never stopped (owner,
        2026-12-05; docs/plans/new-work-first.md). A folder already waiting in a job that is not new moves ahead (out
        of a batch alone, the rest of it keeping its place); one being indexed is queued once more as new when its run
        ends.

        details: `queued`, `already_queued` and `invalid`, the folders; `pending`, how
        many wait now.
        """
        # The runs this start is part of -- a sync queueing its new files' folders: the run
        # of the indexer that indexes them carries their tags before its own. Who asked: the run acts as them.
        return self._enqueue(folders, index, together, runs.held(), new=new, who=actor.current())

    def _enqueue(self, folders, index, together, parents, message=None, looked=False, new=False, who=None):
        """start's work, for `parents` (the runs the job is part of) and `who` asked it (tagpup.core.actor: the run, its
        row and the indexer's changes name them; a folder already waiting keeps its first asker); `message`, what the
        job's status says while it waits and as it starts, when it is not the usual. `looked`: the
        folders were read by the run that just ended, so they are not asked of the disk again
        (the caller holds the lock, and a share that is waking would hold it with the call)."""
        result = Result(attempted=len(folders))
        valid, invalid, away, in_bin, seen = [], [], [], [], set()
        for folder in folders:
            state = None if not folder or not isinstance(folder, str) else (
                "there" if looked else photo_actions.folder_state(folder))
            if state == "there" and photo_actions.kept_folder_refusal(folder) is not None:
                state = "in the bin"       # what the TagPup bin keeps is never indexed
                in_bin.append(folder)
            if state != "there":
                invalid.append(str(folder))
                if state == "unanswered":
                    away.append(folder)
                continue
            key = paths.key(folder)
            if key not in seen:
                seen.add(key)
                # The stored spelling: what the indexer is handed, and what the page is
                # shown for a waiting and a running folder alike.
                valid.append((paths.stored(folder), key))

        queued, already = [], []
        with self._lock:
            if valid:
                waiting = {paths.key(each) for job in self._pending for each in _folders_of(job)}
                for folder, key in valid:
                    if key in waiting or self._statuses.get(key, {}).get("status") == "running":
                        if key not in waiting:
                            asked = self._missed.get(key)
                            self._missed[key] = {"folder": folder, "index": index, "together": together,
                                                 "parents": parents, "new": new or bool(asked and asked["new"]),
                                                 "who": asked["who"] if asked else who}
                        elif new:
                            self._move_ahead(key)
                        already.append(folder)
                        result.skip(folder, "already waiting or being indexed")
                        continue
                    if not together:
                        self._place({"folder": folder, "index": index, "parents": parents, "message": message,
                                     "new": new, "who": who})
                    waiting.add(key)
                    self._statuses[key] = {"status": "queued", "percent": 0,
                                           "message": message or "Waiting to be indexed...", "folder": folder}
                    queued.append(folder)
                if together and queued:
                    self._place({"folder": queued[0], "folders": list(queued), "index": index,
                                 "parents": parents, "message": message, "new": new, "who": who})
                self._ensure_runner()
            pending = len(self._pending)

        if not valid and away:
            # None to queue, and a share did not answer: the share's sentence, a 503 (#2129), not "no valid folder".
            refusal = photo_actions.folder_refusal(away[0], "unanswered")
            result.refuse(refusal.refused, refusal.refused_kind)
        elif not valid and in_bin:
            result.refuse(photo_actions.kept_folder_refusal(in_bin[0]).refused)
        elif not valid:
            result.refuse("No valid folder path" + (": %s" % ", ".join(invalid[:3]) if invalid else ""))
        result.changed = len(queued)
        result.details.update(queued=queued, already_queued=already, invalid=invalid, pending=pending)
        return result

    def _place(self, job):
        """Put `job` in the waiting list where it is to run: a new one behind the new ones waiting and ahead of every
        other, any other last. So the list is the order of the runs, which run_pending takes from the front and active()
        and now() show."""
        with self._lock:
            at = len(self._pending)
            if job["new"]:
                at = next((i for i, each in enumerate(self._pending) if not each["new"]), at)
            self._pending.insert(at, job)

    def _move_ahead(self, key):
        """The job waiting that holds the folder `key`, asked for again as new: a job of that folder alone that is not
        new becomes new and waits behind the new ones (_place); a batch that is not new (a whole sync's re-checks) gives
        that folder up to a batch of its own, new, indexed as the batch's folders are (its `index`, its runs), and keeps
        the rest where it waits -- promoted whole, an Add after it waited behind every folder of it. A new job keeps its
        place."""
        with self._lock:
            at = next((i for i, job in enumerate(self._pending)
                       if any(paths.key(each) == key for each in _folders_of(job))), None)
            if at is None or self._pending[at]["new"]:
                return
            job = self._pending[at]
            if len(_folders_of(job)) == 1:
                self._pending.pop(at)
                job["new"] = True
                self._place(job)
                return
            asked = next(each for each in job["folders"] if paths.key(each) == key)
            job["folders"] = [each for each in job["folders"] if paths.key(each) != key]
            # Named by a folder it still holds: what now() and indexing() say of it.
            job["folder"] = job["folders"][0]
            self._place(dict(job, folder=asked, folders=[asked], new=True))

    def cancel(self, folders=(), everything=False):
        """Drop folders that have not started: those named, or `everything` waiting.

        The folder being indexed is left alone. It owns a subprocess partway through
        writing rows, and stopping that is a different and riskier thing than
        forgetting a folder that has not begun. A dropped folder reports "cancelled":
        with its status gone, asking about it answered "completed".

        A run still waiting for its turn on the graphics card has not begun either: named,
        or with `everything`, it is told to stop (tagpup.services.indexing.STOP_FILE),
        which it does within half a second, writing nothing, and its folders report
        "cancelled" then. Its indexer decides, so a run that took the card that same moment
        carries on (docs/findings.md, #750).

        A folder being indexed that was asked for again (start) is to run once more when
        its run ends; that run has not started either, and is dropped.

        details: `cancelled`, the folders dropped; `rerun_dropped`, the folders being
        indexed whose run once more was dropped; `stopping`, the folders of the run told
        to stop; `pending`, how many still wait.
        """
        targets = {paths.key(folder) for folder in folders if folder}
        cancelled, rerun_dropped = [], []
        stopping = self._stop_waiting_run(targets, everything)
        with self._lock:
            kept = []
            for job in self._pending:
                keys = [paths.key(each) for each in _folders_of(job)]
                if everything or targets.intersection(keys):
                    # A batch is one run of the indexer: naming one of its folders drops it.
                    for each, key in zip(_folders_of(job), keys):
                        cancelled.append(each)
                        self._statuses[key] = {"status": "cancelled", "percent": 0,
                                               "message": "Cancelled.", "folder": each}
                else:
                    kept.append(job)
            self._pending = kept
            pending = len(kept)
            for key in list(self._missed) if everything else targets.intersection(self._missed):
                rerun_dropped.append(self._missed.pop(key)["folder"])
        dropped = len(cancelled) + len(rerun_dropped)
        result = Result(attempted=dropped if everything else len(targets), changed=dropped)
        result.details.update(cancelled=cancelled, rerun_dropped=rerun_dropped, stopping=stopping, pending=pending)
        return result

    def _stop_waiting_run(self, targets, everything):
        """Tell the run under way to stop if it is named (or `everything`) and still waits
        for the graphics card: the folders told, or []."""
        with self._lock:
            progress, folders = self._progress, list(self._current_folders)
        if progress is None or not folders:
            return []
        if not everything and not targets.intersection(paths.key(each) for each in folders):
            return []
        if not gpu_turns.is_waiting(progress.status.get("message")) or not _tell_to_stop(progress):
            return []
        progress.status["message"] = "Cancelling: the run was waiting for the graphics card..."
        return folders

    def ask_to_stop(self, pid):
        """Ask the run whose indexer is process `pid` to stop, the way Cancel asks a run waiting for the card: its stop
        file, which the indexer reads at its wait for the card and between its bake's chunks. What the server's
        resource watch asks of an index child past a ceiling before it ends it (tagpup.jobs.resource_watch). Whether
        it was this queue's run, and was told."""
        with self._lock:
            progress = self._progress
        if progress is None or progress.child != pid or not _tell_to_stop(progress):
            return False
        progress.stopping()
        return True

    def indexing(self, folder):
        """The job that indexes `folder` -- it, or a folder above it -- running or waiting:
        {"status": "running" or "queued", "message", "folder"}; None when none does. What a
        Suggest of the folder waits for (tagpup.jobs.suggestions): the index writes the
        vectors and faces it would otherwise make itself. A run that has begun to bake has recorded
        its folders already (the bake follows the last batch), so it is not waited for (#2355)."""
        return self._job_of(folder, overlapping=False)

    def covering(self, folder):
        """The job that writes `folder`'s own files -- it, or a folder above it -- running or waiting, a run that has
        begun to bake included (the bake writes the folder's files, so `indexing`, which does not wait for it, is not
        this): {"status": "running" or "queued", "message", "folder"}; None when none does. What a Convert of a clip of
        the folder is refused for (tagpup.services.convert.start); a job of a folder below it does not touch the clip."""
        return self._job_of(folder, overlapping=False, bake=True)

    def overlaps(self, folder):
        """The job whose folders overlap `folder` -- it, a folder above it, or a folder below it, any folder of a batch
        (`together`) -- running, its bake included, or waiting: {"status": "running" or "queued", "message", "folder"},
        `folder` the job's folder that overlaps; None when none does. What a removal of the folder is refused for
        (tagpup.web.folder_routes): the index would be refused at its next batch (store.photos.record_indexed raises
        NotHeld; the batch makes no rows) and stop, failed, part-way, and its bake would write the files of photos whose
        rows are gone. A folder asked for again while it is indexed waits too (`_missed`). It sees only this queue: a
        run of another process's is its row's (tagpup.services.libraries.removal_refusal). active() lists
        folders, not who covers them, so it does not answer this."""
        return self._job_of(folder, overlapping=True)

    def _job_of(self, folder, overlapping, bake=False):
        """indexing's answer, or with `overlapping` overlaps', or with `bake` covering's."""
        key = paths.key(folder)

        def covers(each):
            return (paths.key(each) == key or paths.is_under(key, each)
                    or (overlapping and paths.is_under(each, key)))
        with self._lock:
            hit = next((each for each in self._current_folders if covers(each)), None)
            if hit is not None and self._progress is not None:
                status = self._progress.status
                if not overlapping and not bake and status.get("message", "").startswith(
                        (bake_after_index.FOLDER_SAID, bake_after_index.SAID)):
                    return None
                return {"status": "running", "message": status.get("message", ""),
                        "folder": hit if overlapping else status.get("folder")}
            for job in self._pending:
                hit = next((each for each in _folders_of(job) if covers(each)), None)
                if hit is not None:
                    return {"status": "queued", "message": "Waiting to be indexed...",
                            "folder": hit if overlapping else job["folder"]}
            # Asked for again while it was indexed: queued as that run ends (_queue_what_was_missed, in one hold of
            # this lock), so it waits from now on -- a removal between the run's end and that queueing was let by (#3228).
            hit = next((ask["folder"] for ask in self._missed.values() if covers(ask["folder"])),
                       None) if overlapping else None
            if hit is not None:
                return {"status": "queued", "message": "Waiting to be indexed...", "folder": hit}
        return None

    def status(self, folder):
        """Where a folder has got -- queued, running, completed, failed or cancelled --
        or READY, for one nobody has asked about."""
        return dict(self._statuses.get(paths.key(folder), READY))

    def busy(self):
        """Is a folder being indexed, or waiting to be?"""
        with self._lock:
            return bool(self._pending) or (self._runner is not None and self._runner.is_alive())

    def active(self):
        """What is being indexed now, and what waits behind it, each folder by its own path and name: a batch
        (`together`, one run of the indexer) names every folder it indexes, each with the run's percent and message, and
        every folder it will -- so a page marks each (the Folders tab: services/library_view.py _folders) and counts each
        ("Indexing N of M folders": web/tagpup/suggestions.js); `remaining` counts folders, not runs (now() counts runs).

        A page that has just loaded knows of no folder to ask about, so without this it
        could not tell that a folder is being indexed, nor how many are left.
        """
        # Both under the lock the worker takes a job under: read apart, a job taken between
        # the two reads was neither running nor waiting, and the queue said it was idle.
        with self._lock:
            current = [(each, self._statuses[paths.key(each)]) for each in self._current_folders]
            # In the order they will run: the waiting jobs are (_place). One asked for again while it was indexed is
            # listed from that moment, not only once the run's row is written (_queue_what_was_missed), or a page following
            # the queue saw it idle while the rerun was about to start; that run's end queues it at the end of its group.
            jobs = [(job["new"], _folders_of(job)) for job in self._pending]
            jobs += [(ask["new"], [ask["folder"]]) for ask in self._missed.values()]
            waiting = [each for new in (True, False) for is_new, folders in jobs if is_new == new for each in folders]
        # A run whose index has said how it ended is not running, though its folders are the run's until its row is.
        running = [{"folder": each, "name": os.path.basename(each), "percent": status.get("percent", 0),
                    "message": status.get("message", "")}
                   for each, status in current if status.get("status") == "running"]
        queued = [{"folder": each, "name": os.path.basename(each)} for each in waiting]
        return {"active": running, "queued": queued, "busy": bool(running or queued),
                "remaining": len(running) + len(queued)}

    def now(self):
        """What the Activity page shows of this queue: the run of the indexer under way --
        {"run", "parents", "started", "folders", "paths", "name", "percent", "message", "progressed"}, or None -- the jobs
        waiting, each {"name", "folders", "paths"} (a batch of sync's is one job, one run), and the last runs that ended
        (`ended`, oldest first, each {"run", "paths", "seq"}: `seq` its place among the queue's ends, from 1), with how many
        ended (`ended_count`) since the queue's first run (`ended_from`, its tag; None before any ran): a page that heard
        ends up to some `seq` of that run's count learns how many it did not hear beyond the ones named. `paths` are the
        folders a run indexes: what a page that follows the queue reads again at its end (web/tagpup/suggestions.js
        indexesHeard), and the first is the one its status is kept under (status())."""
        with self._lock:
            current = dict(self._current) if self._current else None
            waiting = [{"name": os.path.basename(job["folder"]), "folders": len(_folders_of(job)),
                        "paths": list(_folders_of(job))} for job in self._pending]
            ended = [dict(run) for run in self._ended]
            count, since = self._ends, self._ends_from
        if current is not None:
            status = current.pop("status")
            current.update(percent=status.get("percent", 0), message=status.get("message", ""),
                           progressed=status.get("progressed"))
        return {"running": current, "queued": waiting, "ended": ended, "ended_count": count, "ended_from": since}

    def wait(self):
        """Return once no worker is indexing: the waiting folders are done. For a program
        that queued folders and must not end before they are indexed (the CLI's `sync`)."""
        while True:
            with self._lock:
                runner = self._runner
            if runner is None or runner is threading.current_thread():
                return
            runner.join()
            with self._lock:
                if self._runner is runner:
                    # Joined, but not yet cleared by it: it has finished all the same.
                    return

    def run_pending(self):
        """Index the waiting folders one at a time until none is left: the worker.

        A folder that fails is recorded against itself and the rest still run. One
        unreadable folder should not cost the other nine. When nothing is left waiting, and the worker has said so,
        `on_idle` is called (however each run ended: one stopped part-way may have stored faces).
        """
        idle = False
        try:
            while True:
                with self._lock:
                    if not self._pending:
                        # Stop and say so in one step, so a start arriving now finds no
                        # worker and starts one.
                        if self._runner is threading.current_thread():
                            self._runner = None
                        idle = True
                        break
                    job = self._pending.pop(0)
                    status = {"status": "running", "percent": 0,
                              "message": job.get("message") or "Starting indexing...", "folder": job["folder"]}
                    self._current = {"run": runs.index_tag(self.library),
                                     "started": job_runs.stamp(time.time()),
                                     "folders": len(_folders_of(job)), "paths": list(_folders_of(job)),
                                     "name": os.path.basename(job["folder"]),
                                     "parents": list(job.get("parents") or ()), "status": status}
                    run = self._current["run"]
                    if self._ends_from is None:
                        self._ends_from = run
                    progress = self._progress = _Progress(status)
                    self._current_folders = list(_folders_of(job))
                    # A batch's folders share one status: they are one run.
                    for each in _folders_of(job):
                        self._statuses[paths.key(each)] = status
                # Every line the run logs here carries its tag, and the indexer it starts is
                # told it (tagpup.services.indexing).
                # What its row holds from the claim to its end, beside its counts.
                held = {"run": run, "folders": len(_folders_of(job))}
                syncs = runs.syncs(self.library, job.get("parents") or ())
                if syncs:
                    held["syncs"] = syncs
                try:
                    # As whoever asked it (a person at the remote door, or this PC): its row and the index's changes say so.
                    with runs.running(*(job.get("parents") or ()), run), actor.acting(job["who"]):
                        # Claimed here, under the tags it was queued under: its parent is the run that queued it. Not
                        # recorded (the library behind, written by another for longer than the claim tries: RECORD_WITHIN),
                        # it indexes all the same; another process's index under way is no reason (RECORDS_ONLY). Done
                        # when it completed or was cancelled (counted `cancelled`), its status's message the note; failed
                        # as job_runs.failure says, or STOPPED when its thread stopped (a BaseException).
                        with job_runs.run(self._recorded_in, job_runs.INDEX, self.library, changed=held,
                                          stopped=STOPPED) as recorded:
                            result, error = self._index(job, progress)
                            recorded.ends(result, error,
                                          counts={"cancelled": 1} if status["status"] == "cancelled" else None,
                                          note=status.get("message") or None)
                finally:
                    with self._lock:
                        if status["status"] == "running":
                            # Its thread stopped before the index said how it ended: its folders say so, not running on.
                            status.update(status="failed", percent=0, message=STOPPED)
                        self._progress, self._current_folders = None, []
                    # Gone from Now only once its row has ended: the page lists the row instead while it runs on.
                    # Named as ended in the same step, so an answer of Now holds it running or ended, never neither.
                    with self._lock:
                        self._ends += 1
                        self._ended.append({"run": run, "paths": list(_folders_of(job)), "seq": self._ends})
                        self._current = None
                self._queue_what_was_missed(job, status)
        finally:
            # Only this worker's own entry: a newer one may have started already.
            with self._lock:
                if self._runner is threading.current_thread():
                    self._runner = None
        # Outside the lock, the worker gone: what it calls may ask busy() and find the queue idle.
        if idle and self._on_idle is not None:
            self._on_idle()

    def _queue_what_was_missed(self, job, status):
        """After a run: queue once more the folders that were asked for while it ran, if
        it completed. A run that was cancelled or failed is not repeated: nothing says the
        next would do better. The re-run is skipped from only when something asks again
        during it, so the chain ends when the arrivals do.

        Taken and queued in one hold of the (re-entrant) lock, so a cancel cannot fall
        between them and miss the folder. The re-run is part of the runs that asked for it, and new when an ask of it
        was (a batch when any of its folders' was): it waits at the end of its group, as a start does. Each re-run is of
        whoever asked it first; a batch, of the first who asked any of its folders."""
        with self._lock:
            asked_order = list(self._missed.values())   # the order each folder was first asked in
            missed = [self._missed.pop(paths.key(each), None) for each in _folders_of(job)]
            missed = [each for each in missed if each]
            if status.get("status") != "completed":
                return
            batch = [each for each in missed if each["together"]]
            for ask in missed:
                if not ask["together"]:
                    self._enqueue([ask["folder"]], ask["index"], False, ask["parents"], AGAIN, looked=True,
                                  new=ask["new"], who=ask["who"])
            if batch:
                parents = tuple(dict.fromkeys(tag for each in batch for tag in each["parents"]))
                self._enqueue([each["folder"] for each in batch], batch[0]["index"], True, parents, AGAIN, looked=True,
                              new=any(each["new"] for each in batch),
                              who=min(batch, key=asked_order.index)["who"])

    def _ensure_runner(self):
        """Start the worker, unless one is already working through the queue."""
        with self._lock:
            if self._runner is not None and self._runner.is_alive():
                return
            self._runner = threading.Thread(target=self.run_pending, name="IndexQueueRunner",
                                            daemon=True)
            self._runner.start()

    @staticmethod
    def _index(job, report):
        """Run the job's index, its status said in `report.status`: (its Result, None), or (None, what it raised), the
        status then saying why as its run does (job_runs.failure)."""
        status = report.status
        try:
            result = job["index"](job["folders"] if "folders" in job else job["folder"], report)
        except Exception as e:
            logger.exception("Indexing %s failed", job["folder"])
            status.update(status="failed", percent=0, message=job_runs.failure(error=e).sentence)
            return None, e
        if result.details.get("cancelled"):
            status.update(status="cancelled", percent=0, message=result.details.get("message", "Cancelled."))
        elif result.ok:
            status.update(status="completed", percent=result.details.get("percent", 100),
                          message=result.details.get("message", "Folder indexed."))
            if result.details.get(indexing_service.REEXAMINE):
                # The folder its closing sentence offers Re-examine of: the pages' action (index_folder).
                status[indexing_service.REEXAMINE] = result.details[indexing_service.REEXAMINE]
        else:
            status.update(status="failed", percent=result.details.get("percent", 0),
                          message=result.message())
        return result, None
