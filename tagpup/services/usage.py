"""Recording which photos family look at away from this PC (docs/plans/usage-statistics-and-edit-audit.md, "What is
recorded", "Performance: browsing never waits on it").

The page counts (web/common/usage.js) and reports in batches; `report` checks a batch and puts it on this process's
queue, and answers at once: no request ever waits on the usage file. One writer thread a usage file, started by the
first report, folds the queue into the file every FLUSH_SECONDS in ONE transaction (tagpup.store.usage, written only
here): each photo's day row added to, each sitting a row. A queue holding MOST_QUEUED items drops what comes and counts
it, said in the log at most once a minute.

Best effort, said plainly: what is queued when the server stops is flushed if it can be (atexit, a bound wait), and is
lost when the process is ended (an update's hand-over ends it, tagpup.launcher): at most FLUSH_SECONDS of reports. The
thread is a daemon and holds no lock a drain waits for. A write that fails (the file locked past the busy timeout, the
disk full) is logged, at most once a minute, and its reports are lost; it is never raised into a request.

Who: the login of the person signed in at the remote door; this PC is never recorded (owner, 2026-12-12: the route
records nothing at the local door, and `report` nothing for no login). A photo the person is not shown (the library's
hidden tag, tagpup.web.state.withheld) is dropped before it is written, so the counts never say a withheld photo exists.

Retention: the first flush of a new UTC day folds the detail older than DETAIL_DAYS into months and deletes the rows of
photos the library no longer has (ids are AUTOINCREMENT, never reused), event-driven: no schedule. A library whose file
is not in the data folder keeps its rows (it may be back; clearing them is the admin's, cut 2).
"""
import atexit
import datetime
import logging
import os
import re
import sqlite3
import threading
import time
from typing import NamedTuple, Optional, Tuple

from tagpup.core.result import Refused, Unavailable
from tagpup.store import db
from tagpup.store import library_view as view_store
from tagpup.store import usage as store

logger = logging.getLogger(__name__)

#: How often the writer folds the queue into the file, in seconds.
FLUSH_SECONDS = 5
#: The most items one report may carry: seen ids, opened views and sittings together.
MOST_ITEMS = 500
#: The most items the queue holds; what comes beyond is dropped and counted.
MOST_QUEUED = 10000
#: The longest one view of a photo counts: five minutes.
MOST_VIEW_MS = 5 * 60 * 1000
#: How long a sitting's own counts and ms may be at most (a day): a number past it is no page's.
MOST_COUNT = 24 * 60 * 60 * 1000
#: How many days of detail are kept before they fold into months (owner, 2026-12-12).
DETAIL_DAYS = 90
#: A full queue or a failed write is said in the log at most this often, in seconds.
SAY_EVERY = 60
#: How long a stop waits for a flush under way before it leaves the queue to be lost, in seconds.
STOP_WAIT = 2
#: The writer thread's name.
THREAD = "UsageWriterThread"

#: Where a sitting was: a folder or a person by id, On This Day, or a search.
PLACE = re.compile(r"(?:folder|person):[1-9][0-9]{0,17}|today|search")
DEVICES = ("phone", "desktop")
#: The settings of the usage file (store.usage settings): whether to record, and the day of the last fold.
RECORDING, FOLDED_ON = "recording", "folded_on"
ON, OFF = "on", "off"

MALFORMED = ('A report is {"seen": [photo id], "opened": [[photo id, ms]], "visits": [[place, device, ms ago, ms long, '
             'seen, opened, ms]]}, %d items at most' % MOST_ITEMS)
NO_LIBRARY = "Name a library"

_INSTANT = "%Y-%m-%dT%H:%M:%SZ"
_LAST_ID = 2 ** 63 - 1


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


class _Report(NamedTuple):
    who: str
    library: str        # the library's file name, case-folded, as a grant names it
    path: str           # the library's file
    withheld: Optional[str]
    at: datetime.datetime
    seen: Tuple[int, ...]
    opened: Tuple[Tuple[int, int], ...]
    visits: tuple

    @property
    def size(self):
        return len(self.seen) + len(self.opened) + len(self.visits)


def _whole(value, most=_LAST_ID, least=0):
    return isinstance(value, int) and not isinstance(value, bool) and least <= value <= most


def _checked(batch):
    """(seen ids, (id, ms) of each view, sittings) of a report, or Refused with MALFORMED."""
    if not isinstance(batch, dict) or set(batch) - {"seen", "opened", "visits"}:
        raise Refused(MALFORMED)
    lists = [batch.get(key) or [] for key in ("seen", "opened", "visits")]
    if not all(isinstance(each, list) for each in lists) or sum(len(each) for each in lists) > MOST_ITEMS:
        raise Refused(MALFORMED)
    seen, opened, visits = lists
    if not all(_whole(each, least=1) for each in seen):
        raise Refused(MALFORMED)
    if not all(isinstance(each, list) and len(each) == 2 and _whole(each[0], least=1) and _whole(each[1], MOST_COUNT)
               for each in opened):
        raise Refused(MALFORMED)
    for each in visits:
        if not (isinstance(each, list) and len(each) == 7 and isinstance(each[0], str) and PLACE.fullmatch(each[0])
                and each[1] in DEVICES and all(_whole(number, MOST_COUNT) for number in each[2:])):
            raise Refused(MALFORMED)
    return (tuple(dict.fromkeys(seen)), tuple((photo_id, min(ms, MOST_VIEW_MS)) for photo_id, ms in opened),
            tuple(tuple(each) for each in visits))


def report(login, library, batch, withheld=None):
    """Queue what a page saw: `batch` as MALFORMED says, from the person `login` in `library` (a Library), who is not
    shown the photos of the tag `withheld` (tagpup.web.state.withheld). The items queued: 0 for this PC (no login), with
    recording off, or with the queue full. Refused for a malformed batch or no library."""
    seen, opened, visits = _checked(batch)
    if login is None:
        return 0
    if library is None or not os.path.isfile(library.path):   # unbounded: a library's own file in the data folder
        raise Refused(NO_LIBRARY)
    found = _Report(login, os.path.basename(library.path).casefold(), library.path, withheld or None, _now(),
                    seen, opened, visits)
    return _writer(file_of(library)).put(found) if found.size else 0


def file_of(library):
    """The usage file of the home `library` is in: data/usage/usage.db beside the libraries."""
    return store.file_in(library.folder)


def recording(place):
    """Is what family look at recorded (on unless the admin turned it off)?"""
    return store.read(place, lambda cursor: store.setting(cursor, RECORDING), nothing=None) != OFF


def set_recording(place, on):
    """Record, or stop recording, what family look at. Rows changed. Turned off, what is queued is let go unwritten."""
    changed = store.write(place, lambda conn: store.set_setting(conn, RECORDING, ON if on else OFF))
    _writer(place).recording = bool(on)
    return changed


def flush(place, wait=None):
    """Fold what is queued for the usage file `place` into it now, on this thread: what the writer thread does every
    FLUSH_SECONDS. Returns what it wrote (store counts), or None when nothing was queued or the write failed."""
    with _writers_guard:
        writer = _writers.get(place)
    return writer.flush(wait) if writer is not None else None


def dropped(place):
    """How many items a full queue dropped for the usage file `place` since this process started."""
    with _writers_guard:
        writer = _writers.get(place)
    return writer.dropped if writer is not None else 0


_writers = {}
_writers_guard = threading.Lock()


def _writer(place):
    with _writers_guard:
        writer = _writers.get(place)
        if writer is None:
            writer = _writers[place] = _Writer(place)
            atexit.register(writer.flush, STOP_WAIT)
        return writer


class _Writer:
    """The queue of one usage file and the thread that writes it."""

    def __init__(self, place):
        self.place = place
        self._queue_lock = threading.Lock()
        self._flushing = threading.Lock()
        self._queue, self._queued = [], 0
        self.dropped = 0
        self._said = {}
        self._folded = None
        self._thread = None
        try:
            self.recording = recording(place)
        except Unavailable as error:
            self.recording = True   # the write says it again, and fails loudly in the log
            self._say("unreadable", "Usage: the usage file %s", error)

    def put(self, report):
        with self._queue_lock:
            if not self.recording:
                return 0
            if self._queued + report.size > MOST_QUEUED:
                self.dropped += report.size
                self._say("full", "Usage: the queue is full; %d items dropped since the server started", self.dropped)
                return 0
            self._queue.append(report)
            self._queued += report.size
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name=THREAD, daemon=True)
                self._thread.start()
        return report.size

    def _run(self):
        while True:
            time.sleep(FLUSH_SECONDS)
            self.flush()

    def _say(self, kind, message, *args):
        """Log a warning, at most once a SAY_EVERY for each kind."""
        now = time.monotonic()
        if kind not in self._said or now - self._said[kind] >= SAY_EVERY:
            self._said[kind] = now
            logger.warning(message, *args)

    def flush(self, wait=None):
        if not self._flushing.acquire(timeout=-1 if wait is None else wait):
            return None
        try:
            with self._queue_lock:
                reports, self._queue, self._queued = self._queue, [], 0
            if not reports:
                return None
            try:
                return self._write(reports)
            except Exception as error:   # best effort: lost, said, never raised into the writer thread or a stop
                self._say("failed", "Usage: %d reports could not be written (%s); they are lost", len(reports), error)
                return None
        finally:
            self._flushing.release()

    def _write(self, reports):
        now = _now()
        day = now.strftime("%Y-%m-%d")
        seen, visits = _rows(_shown(reports))
        # Once a day: this process's first flush of the day, unless another process (or this one before a restart) did.
        folding = self._folded != day and store.read(
            self.place, lambda cursor: store.setting(cursor, FOLDED_ON), nothing=None) != day
        gone = self._forgotten() if folding else {}
        before = (now - datetime.timedelta(days=DETAIL_DAYS)).strftime("%Y-%m-%d")

        def work(conn):
            said = {"seen": 0, "visits": 0, "folded": 0, "forgotten": 0}
            self.recording = store.setting(conn, RECORDING) != OFF
            if self.recording:
                said["seen"] = store.add_seen(conn, seen)
                said["visits"] = store.add_visits(conn, visits)
            if folding and store.setting(conn, FOLDED_ON) != day:
                said["folded"] = sum(store.fold(conn, before))
                said["forgotten"] = sum(store.forget(conn, library, ids) for library, ids in gone.items())
                store.set_setting(conn, FOLDED_ON, day)
            return said
        said = store.write(self.place, work)
        self._folded = day
        return said

    def _forgotten(self):
        """{library: the photo ids rows name that the library no longer has}, read before the write: each library in the
        data folder read once, read-only. A library not there, or that cannot be read, keeps its rows."""
        data = os.path.dirname(os.path.dirname(self.place))
        gone = {}
        for library in store.read(self.place, store.libraries, nothing=[]):
            path = os.path.join(data, library)
            if not os.path.isfile(path):   # unbounded: a library's own file in the data folder
                continue
            named = store.read(self.place, lambda cursor, of=library: store.photo_ids(cursor, of), nothing=set())
            try:
                there = db.read_with_connection(path, lambda cursor: view_store.existing_ids(cursor, named))
            except sqlite3.Error as error:
                self._say("library", "Usage: a library could not be read to fold its rows (%s); kept", error)
                continue
            if named - there:
                gone[library] = named - there
        return gone


def _shown(reports):
    """`reports`, each without the photos its person is not shown: one read of each library and withheld tag, of the ids
    asked. A report whose library cannot be read is dropped whole: what it may name is not known."""
    asked = {}
    for each in reports:
        if each.withheld:
            asked.setdefault((each.path, each.withheld), set()).update(each.seen, (i for i, _ms in each.opened))
    hidden = {}
    for (path, tag), ids in asked.items():
        try:
            hidden[(path, tag)] = db.read_with_connection(
                path, lambda cursor, t=tag, i=ids: view_store.withheld_among(view_store.withhold(cursor.connection, t), i))
        except sqlite3.Error as error:
            logger.warning("Usage: a library could not be read for what a viewer is not shown (%s); dropped", error)
    kept = []
    for each in reports:
        if not each.withheld:
            kept.append(each)
        elif (each.path, each.withheld) in hidden:
            out = hidden[(each.path, each.withheld)]
            kept.append(each._replace(seen=tuple(i for i in each.seen if i not in out),
                                      opened=tuple(v for v in each.opened if v[0] not in out)))
    return kept


def _rows(reports):
    """(day rows, sitting rows) for tagpup.store.usage: one row a photo, person and day, its counts summed."""
    days = {}
    visits = []
    for each in reports:
        day = each.at.strftime("%Y-%m-%d")
        for photo_id in each.seen:
            days.setdefault((each.library, photo_id, each.who, day), [0, 0, 0])[0] += 1
        for photo_id, ms in each.opened:
            counts = days.setdefault((each.library, photo_id, each.who, day), [0, 0, 0])
            counts[1] += 1
            counts[2] += ms
        for place, device, ago, long, seen, opened, ms in each.visits:
            started = each.at - datetime.timedelta(milliseconds=ago)
            ended = min(each.at, started + datetime.timedelta(milliseconds=long))
            visits.append((each.who, each.library, place, device, started.strftime(_INSTANT), ended.strftime(_INSTANT),
                           seen, opened, min(ms, long)))
    return [key + tuple(counts) for key, counts in days.items()], visits
