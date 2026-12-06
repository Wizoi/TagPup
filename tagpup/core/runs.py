"""Which run a line of the logs belongs to: a recurring job's run, an index of folders, a
sync (the Activity page's "Logs for this run"; docs/ARCHITECTURE.md, phase 8.5).

A run is named by a tag -- `job:photo_index:12`, `sync:photo_index:20260926T101500`,
`index:photo_index:20260926T101500-3` -- which the code doing the work holds while it
runs:

    with runs.running(runs.job_tag(library.name, run_id)):
        job.call(...)

and every line logged meanwhile, on that thread, carries it (tagpup.logs puts the tags
of the running context into each line of a program's log file). Runs nest: a sync the
daily job runs logs both tags, so the job's lines include its sync's; and a run of the
indexer a sync queues carries the sync's tag (and the job's) before its own, as does the
indexer it starts, so the sync's lines include its indexing's, in the indexer's own log.

A process started for a run -- the CLI's `index`, started by the index queue -- is told
its tags in its environment (ENV), and every line it logs carries them; LOG_TO tells it
which kind of log to write in data/logs, one file for its run (tagpup.logs.run_log).

A tag names what the Activity page already shows of the run: the library's name, and the
job run's id, the sync's start or the index's start, so the page can ask for its lines
without the log naming anything else.

A long step of a run -- a sync's walk and its read after, an index's phases, the daily picture review -- logs a line
as it begins, how far it has got as it goes, and a line as it ends (Paced says when the next is due), so the owner who
opens a run's log while it runs, or after it was killed, reads where it got to (#3646).
"""
import contextlib
import contextvars
import itertools
import os
import re
import time

#: The environment variable a child process is told its runs' tags in, comma-separated.
ENV = "TAGPUP_RUN_ID"

#: The environment variable a child process is told which log to write in: its kind
#: ("indexer"), the file being <kind>-<library>-<run>.log (tagpup.logs.run_log).
LOG_TO = "TAGPUP_LOG_TO"

#: What a tag may hold: a library's name holds nothing else (tagpup.core.validation).
_UNSAFE = re.compile(r"[^\w.-]")

#: A whole tag, as a log line or a request spells it.
TAG = re.compile(r"^(job|sync|index):[\w.-]+:[\w.-]+$")

#: How often a long step of a run logs how far it has got, at most (Paced): the owner reading its log finds where it is
#: within a minute, and an index of photo_index's 60,390 photos at under 2 a second (eight hours) adds a few hundred
#: lines, not one a photo.
LOG_EVERY = 60

_current = contextvars.ContextVar("tagpup_runs", default=())
_counter = itertools.count(1)


def _part(text):
    return _UNSAFE.sub("_", str(text if text not in (None, "") else "all"))


def tag(kind, library, ident):
    """`kind:library:ident`, each part only letters, digits, `_`, `.` and `-`."""
    return "%s:%s:%s" % (kind, _part(library), _part(ident))


def job_tag(library, run_id):
    """A recurring job's run, by its row in `job_runs`; `library` None for a job not run
    per library."""
    return tag("job", library, run_id)


def compact(stamp):
    """"2026-09-26 10:15:00" -> "20260926T101500": a time as a tag holds it."""
    return re.sub(r"[^0-9T]", "", str(stamp).replace(" ", "T"))


def sync_tag(library, started):
    """A sync of `library` that started at `started` (as its run in `job_runs` records it)."""
    return tag("sync", library, compact(started))


def index_tag(library, now=None):
    """A new run of the indexer for `library`: when it started, this process, and a number
    no other run of this process shares -- so no two processes' runs share a tag, nor the
    log file named for it."""
    return tag("index", library, "%s-%d-%d" % (time.strftime("%Y%m%dT%H%M%S", time.localtime(now)), os.getpid(),
                                               next(_counter)))


def is_tag(text):
    return isinstance(text, str) and bool(TAG.match(text))


def process_tags():
    """The tags this process was started for (ENV)."""
    return tuple(each for each in (os.environ.get(ENV) or "").split(",") if is_tag(each))


def current():
    """The tags of the runs under way on this thread: the process's, then each held."""
    return process_tags() + _current.get()


@contextlib.contextmanager
def running(*run_tags):
    """Hold `run_tags` -- a run's own last, after the runs it is part of -- while the block
    runs: every line logged on this thread meanwhile carries them, beside any held already."""
    token = _current.set(_current.get() + tuple(run_tags))
    try:
        yield run_tags[-1] if run_tags else None
    finally:
        _current.reset(token)


def parent_run(library):
    """The id of the run of `library` (a library's name) that what is claimed here is part of: parent_of the runs under
    way (`current`)."""
    return parent_of(library, current())


def parent_of(library, tags):
    """The id of the run of `library` (a library's name) that a run under `tags` is part of: the innermost job tag of that
    library among them, a row of its `job_runs`; None when there is none. A sync's tag names no row (its run is recorded
    as it ends) and a tag of another library names a row of another file: neither is a parent."""
    want = _part(library)
    for each in reversed(tuple(tags)):
        kind, of, ident = each.split(":", 2)
        if kind == "job" and of == want:
            return int(ident)
    return None


def syncs(library, tags):
    """The tags of syncs of `library` (a library's name) among `tags`, in their order: what a run's row names the syncs it
    is part of by, a sync's own run being recorded only as it ends (parent_run)."""
    want = _part(library)
    return [each for each in tags if is_tag(each) and each.split(":", 2)[:2] == ["sync", want]]


def held():
    """The tags held on this thread (not the process's): the runs something started here is
    part of -- a run of the indexer a sync queued is the sync's too (tagpup.jobs.indexing)."""
    return _current.get()


def child_environment(env, log_to=None):
    """`env` (a dict) told the runs under way here, and which log to write: for a process
    started for them."""
    found = current()
    if found:
        env[ENV] = ",".join(found)
    if log_to:
        env[LOG_TO] = log_to
    return env


class Paced:
    """When a long step's next progress line is due in its run's log: once `seconds` of `clock` have passed since the
    last (LOG_EVERY when None, read as it is made) and `count` more of its work is done (folders, photos), whichever is
    the rarer -- never a line an item. `said`: a progress line was due at least once (an end line then says how long it
    took: took()). One a step, made as it begins: two runs at once, or two steps, never share one."""

    def __init__(self, seconds=None, count=0, clock=time.monotonic):
        self._seconds = LOG_EVERY if seconds is None else seconds
        self._count, self._clock = count, clock
        self._began = self._at = clock()
        self._done = 0
        self.said = False

    def due(self, done=0):
        """Is a progress line due, `done` of the step's work done? When it is, the next is counted from here."""
        now = self._clock()
        if done - self._done < self._count or now - self._at < self._seconds:
            return False
        self._at, self._done, self.said = now, done, True
        return True

    def took(self):
        """The seconds since the step began."""
        return self._clock() - self._began
