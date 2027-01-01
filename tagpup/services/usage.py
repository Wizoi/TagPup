"""Recording which photos family look at away from this PC (docs/plans/usage-statistics-and-edit-audit.md, "What is
recorded", "Performance: browsing never waits on it").

The page counts (web/common/usage.js) and reports in batches; `report` checks a batch and puts it on this process's
queue, and answers at once: no request ever waits on the usage file. One writer thread a usage file, started by the
first report, folds the queue into the file every FLUSH_SECONDS in ONE transaction (tagpup.store.usage, written only
here): each photo's day row added to. A queue holding MOST_QUEUED items drops what comes and counts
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
is not in the data folder keeps its rows (it may be back; clearing them is the admin's).

The admin's reads (cut 2, "See"; the routes are ADMIN, tagpup.web.auth.NEEDS): every library at once, by the days
someone looked (looked: the Admin's Activity, docs/plans/admin-redesign.md, AR10); else one library in a period (PERIODS), each
answered from one read of the usage file and one of the library (its folders, read-only, at read time): a photo the
library no longer has, or has in no folder, is skipped. Nothing is withheld: the admin sees everything. A period is
grained by the day where the detail is kept and by the month before it, once the detail has folded: Last year (365 days,
past DETAIL_DAYS) counts its first month whole, from the monthly totals, so it may hold up to a month more than 365 days
(decided in the cut 2 review: the months keep no days to cut it by); its answer's `months_from` says the month, and the
page labels the period "since <Mon YYYY>". Everything kept has no start. `clear` deletes a
person's rows (or everyone's) in every library, after the writer's flush under way and with what is queued for them
let go, so a clear is not undone by a report already sent. A clear, and recording turned on or off, is an event of the
home's accounts file (tagpup.services.accounts.viewing_event: the admin who did it, when, what and how many rows), written after the change;
one that cannot be written is logged, and the answer still says what was changed.

What the server sent (docs/plans/door-hardening.md, DV4): `served` is told of each photo's bytes a person or a public
link was sent at a remote door (tagpup.web.bytes_served, read by one after_request of tagpup.web.app; never the admin
at the private door, never this PC; the admin's session capped at the public door is counted). It counts, in memory under one lock, the distinct things each took this UTC day, the file whole (FULL)
and any view (a FULL is a view too); past the home's most_full whole or most_views of any view (tagpup.services.
security_settings, read as each answer is counted: the admin may lower them) it tells the owner's phone
(tagpup.services.alerts.tell, MANY_DOWNLOADS or MANY_VIEWS) once that day, past MOST_LOUD again, louder
(MANY_DOWNLOADS_AGAIN, MANY_VIEWS_AGAIN), and refuses nothing. None of it is written
as a look: seen and opened in the usage file are the page's alone (web/common/usage.js: half on screen for a second,
shown large), never what the server sent (a grid fetches a row ahead it never shows, a browser's cache sends nothing,
and a fold of its own counted one look twice whenever it fell before the page's report). Each process counts its own
(two servers at once tell apart), and a restart starts the day's counts again: accepted for an alert, which refuses
nothing.

What was sent each day (docs/plans/door-hardening.md, DV8; DECISIONS 2026-12-31): every answer `served` is told of
also adds to the home's one total of the UTC day it is counted on, people and links together, by a counter of its own in
the usage file's writer: a FULL once and a VIEW once each answer (not the distinct sets above, which stop at their
MOST and start again with the process), for an answer from the file's first byte (a clip's later parts add their bytes
alone), and the answer's bytes; a ZIP adds its bytes alone, when it ends. Kept with recording off, and left by a clear.
The writer folds the counter into the file (every SERVED_SECONDS, and at a stop), each day's
delta added to its row in the write's own transaction and taken off the counter only once written, so two servers at
once (an update's hand-over) each add their own, and a write that fails keeps its delta for the next. The fold deletes
the days older than DETAIL_DAYS. The admin reads today and the last SENT_DAYS days (looked's `sent`), up to
SERVED_SECONDS behind.
"""
import atexit
import datetime
import logging
import os
import sqlite3
import threading
import time
from typing import NamedTuple, Optional, Tuple

from tagpup.core import dates
from tagpup.core.result import Refused, Unavailable
from tagpup.services import accounts as accounts_service
from tagpup.services import activity, alerts, security_settings, share_links
from tagpup.store import db, derived
from tagpup.store import journal as journal_store
from tagpup.store import library_view as view_store
from tagpup.store import usage as store

logger = logging.getLogger(__name__)

#: How often the writer folds the queue into the file, in seconds.
FLUSH_SECONDS = 5
#: The most items one report may carry: seen ids and opened views together.
MOST_ITEMS = 500
#: The most items the queue holds; what comes beyond is dropped and counted.
MOST_QUEUED = 10000
#: The most items one person's reports may hold of the queue: one person's flood drops only their own.
PER_PERSON = MOST_QUEUED // 8
#: The longest one view of a photo counts: five minutes.
MOST_VIEW_MS = 5 * 60 * 1000
#: The most ms one report may say a view lasted: a number past it is no page's.
MOST_COUNT = 24 * 60 * 60 * 1000
#: How many days of detail are kept before they fold into months (owner, 2026-12-12).
DETAIL_DAYS = 90
#: A full queue or a failed write is said in the log at most this often, in seconds.
SAY_EVERY = 60
#: How long a stop waits for a flush under way before it leaves the queue to be lost, in seconds.
STOP_WAIT = 2
#: The writer thread's name.
THREAD = "UsageWriterThread"

#: The settings of the usage file (store.usage settings): whether to record, and the day of the last fold.
RECORDING, FOLDED_ON = "recording", "folded_on"
ON, OFF = "on", "off"

MALFORMED = ('A report is {"seen": [photo id], "opened": [[photo id, ms, 1 or 0 (time only, a view resumed)]]}, '
             '%d items at most' % MOST_ITEMS)
NO_LIBRARY = "Name a library"

#: The admin's periods: the last 7, 30 or 365 days, or everything kept (the detail and the months before it).
PERIODS = {"7": 7, "30": 30, "365": 365, "all": None}
#: What Popular and Areas of interest rank by: photos opened, photos seen, or the time they were open.
RANKS = ("opened", "seen", "ms")
#: Popular's photos an ask answers; Show more asks the next.
POPULAR = 50
#: How many folders Areas of interest, Quiet areas and a person's folders list, and their recently opened lines.
AREAS, QUIET, RECENT_LINES = 20, 10, 60
#: How many days a person's bars show, ending today.
BAR_DAYS = 30
#: A person the usage file names: disabled in the accounts, or no longer in them.
DISABLED, GONE = "disabled", "gone"
BAD_PERIOD = "A period is 7, 30 or 365 days, or all"
BAD_RANK = "Rank by opened, seen or ms"
NO_FOLDERS = "The library could not be read for its folders (%s)"

_LAST_ID = 2 ** 63 - 1

#: What one answer sent (served): the file whole, or a view of it (a smaller copy, a thumbnail, a face's crop); or a
#: ZIP, which adds its bytes alone to the day's total.
VIEW, FULL, ZIP = "view", "full", "zip"
#: Whose a served answer is: the person signed in at a remote door, or a public link (by its token's hash).
PERSON, LINK = "person", "link"
#: Past this many, of either mark (security_settings' most_full and most_views, each at most its default, below it),
#: the phone is told again, louder, once that day (owner, 2026-12-31: "a second, louder mark at 5,000"); shown, not
#: changed (owner, 2027-01-01, Q5: "Show only").
MOST_LOUD = 5000
#: An alert alerts.tell did not queue is asked again no sooner than this, in seconds, at the next answer past it.
RETELL_SECONDS = 60
#: How often what was served is folded into the usage file, in seconds: memory between, never a write a read.
SERVED_SECONDS = 60
#: How many days, today the last, the admin's total of what was sent sums (owner, 2026-12-31: "30 days, kept").
SENT_DAYS = 30


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


class _Report(NamedTuple):
    who: str
    library: str        # the library's file name, case-folded, as a grant names it
    path: str           # the library's file
    withheld: Optional[str]
    at: datetime.datetime
    seen: Tuple[int, ...]
    opened: Tuple[Tuple[int, int, int], ...]   # (photo id, ms, 1 a view or 0 its time only)

    @property
    def size(self):
        return len(self.seen) + len(self.opened)


def _whole(value, most=_LAST_ID, least=0):
    return isinstance(value, int) and not isinstance(value, bool) and least <= value <= most


def _checked(batch):
    """(seen ids, (id, ms) of each view) of a report, or Refused with MALFORMED."""
    if not isinstance(batch, dict) or set(batch) - {"seen", "opened"}:
        raise Refused(MALFORMED)
    lists = [batch.get(key) or [] for key in ("seen", "opened")]
    if not all(isinstance(each, list) for each in lists) or sum(len(each) for each in lists) > MOST_ITEMS:
        raise Refused(MALFORMED)
    seen, opened = lists
    if not all(_whole(each, least=1) for each in seen):
        raise Refused(MALFORMED)
    if not all(isinstance(each, list) and len(each) in (2, 3) and _whole(each[0], least=1) and _whole(each[1], MOST_COUNT)
               and (len(each) == 2 or each[2] in (0, 1) and not isinstance(each[2], bool)) for each in opened):
        raise Refused(MALFORMED)
    views = {}
    for each in opened:   # one view a photo a report (none when every item is time only), its time summed under the cap
        was = views.get(each[0], (0, 0))
        views[each[0]] = (min(MOST_VIEW_MS, was[0] + each[1]), max(was[1], each[2] if len(each) == 3 else 1))
    return tuple(dict.fromkeys(seen)), tuple((photo_id, ms, view) for photo_id, (ms, view) in views.items())


def report(login, library, batch, withheld=None):
    """Queue what a page saw: `batch` as MALFORMED says, from the person `login` in `library` (a Library), who is not
    shown the photos of the tag `withheld` (tagpup.web.state.withheld). The items queued: 0 for this PC (no login), with
    recording off, or with the queue full. Refused for a malformed batch or no library."""
    seen, opened = _checked(batch)
    if login is None:
        return 0
    if library is None or not os.path.isfile(library.path):   # unbounded: a library's own file in the data folder
        raise Refused(NO_LIBRARY)
    found = _Report(login, library.file_key, library.path, withheld or None, _now(), seen, opened)
    return _writer(file_of(library)).put(found) if found.size else 0


class _Taken:
    """The distinct things each person or link was sent this UTC day, by kind, in memory, and the marks each has passed
    (`marks`), each told once that day: a kind's set holds at most its last mark plus one, and every set is let go at a
    new day. One answer's things are all added before it asks (a ZIP tells what it held, not its mark plus one). An alert
    that was not queued (`untold`) is asked again at the first answer RETELL_SECONDS or more after it. Who passed a mark
    is recorded once, as the mark is first reached (`_recorded`, apart from `_passed`, which `untold` puts back)."""

    TELLS = {FULL: (alerts.MANY_DOWNLOADS, alerts.MANY_DOWNLOADS_AGAIN), VIEW: (alerts.MANY_VIEWS, alerts.MANY_VIEWS_AGAIN)}

    def __init__(self):
        self._lock = threading.Lock()
        self._day, self._things, self._passed, self._asked, self._recorded = None, {}, {}, {}, {}

    @staticmethod
    def marks(kind, values):
        """The counts past which `kind` is told, in order, each with its alert kind (TELLS): a mark is passed only
        once those before it are. `values`, the home's values now (security_settings.read)."""
        return (values["most_full"] if kind == FULL else values["most_views"], MOST_LOUD)

    def add(self, who, kind, things, values):
        """[(key, passed, reached, alert kind, n, ask, record)]: each kind the answer's `things` take `who` past a mark
        not yet told today (`ask`), or not yet recorded today (`record`: once, whatever the telling), the highest
        reached, with `n` the distinct things it counts (a ZIP's past the set's bound counted, not kept); an answer past
        both marks at once names the louder alone. Not asked for a key asked and not queued less than RETELL_SECONDS
        ago. `values`, the home's values now (marks)."""
        now = _now()
        tell = []
        with self._lock:
            if now.date() != self._day:
                self._day, self._things, self._passed, self._asked, self._recorded = now.date(), {}, {}, {}, {}
            for each in (VIEW, FULL) if kind == FULL else (VIEW,):
                key, marks = (who, each), self.marks(each, values)
                passed = self._passed.get(key, 0)
                if passed == len(marks):
                    continue
                held, past = self._things.setdefault(key, set()), 0
                for thing in things:
                    if thing in held:
                        continue
                    if len(held) <= marks[-1]:
                        held.add(thing)
                    else:
                        past += 1
                reached = next((i for i, mark in enumerate(marks) if len(held) <= mark), len(marks))   # in order
                ask = reached > passed and now >= self._asked.get(key, now)
                record = reached > self._recorded.get(key, 0)
                if ask:
                    self._passed[key] = reached
                if record:
                    self._recorded[key] = reached
                if ask or record:
                    tell.append((key, passed, reached, self.TELLS[each][reached - 1], len(held) + past, ask, record))
        return tell

    def untold(self, key, passed, reached):
        """`key`'s alert was not queued (alerts.tell answered False): its marks back at `passed`, asked again at its first
        answer RETELL_SECONDS from now. Nothing when the day turned, or another answer told it, in between."""
        with self._lock:
            if self._passed.get(key) == reached:
                self._passed[key] = passed
                self._asked[key] = _now() + datetime.timedelta(seconds=RETELL_SECONDS)


_taken = _Taken()


def _who_passed(home, who, alert, n):
    """The accounts event of the home `home` naming who passed the mark of `alert` at `n` (accounts.mark_event): the
    person, or the public link and its maker (a share row is never deleted: a counted link's hash always names one),
    whether or not the phone was told. Logged when the file cannot be written, never raised into the answer."""
    try:
        if who[0] == PERSON:
            accounts_service.mark_event(accounts_service.file_in(home), alert, n, who[1])
        else:
            link, maker = share_links.maker_of(home, who[1])
            accounts_service.mark_event(accounts_service.file_in(home), alert, n, maker, link=link)
    except Unavailable as error:
        logger.warning("Who set off the alert %r could not be written to the accounts file: %s", alert, error)


def served(who, kind, thing, *, home, library=None, sent=0, start=0, holds=()):
    """Count that `who`, (PERSON, a login) or (LINK, a link's token hash), was sent `thing` (("photo", id) or ("face", id),
    as tagpup.web.bytes_served names them) as `kind`, FULL, VIEW or ZIP, in `library` (a Library; None: none named), `sent` bytes from the
    file's byte `start` (a range's; 0 for an answer from the first): the answer added to the day's total of the home's
    usage file (the library's; for none, the one of the data folder `home`, which the caller names: tagpup.config is
    the web's), the day's photo or view counted only for an answer from the first byte (a clip's later parts add their
    bytes alone; a ZIP always does); and, for every part of a FULL or a VIEW, from whichever byte, the owner's phone told
    past the home's most_full or most_views distinct things, read now, and past MOST_LOUD, each once a day, at most once an answer (outside the counter's lock): a set
    by thing, so a clip's parts are one clip, and a script that never asks byte 0 is counted as any other. Nothing is written as seen or
    opened, recording on or off. A person's thing is their library's (its file key): ids start again in
    each library, so photo 7 of two libraries is two photos; a link's photos are its one album's. An alert alerts.tell did not queue (no sender yet, its queue full, the
    kind's budget spent) is asked again at the first answer RETELL_SECONDS after. A ZIP's `holds` (its photos, each a
    thing) are each taken whole toward the alert, as the answer begins, told once with the count after the last, never added to the day's photos: a ZIP adds
    its bytes alone, which its end tells in a call of its own. Each mark passed is an accounts event naming who passed it
    (_who_passed), written once a day as it is first reached, the alert queued or not (the owner's record, even when the
    phone was not told; a restart may write it again). Answers at once and refuses nothing. The alerts told (queued),
    [(alert kind, n)]."""
    taken = kind in (FULL, VIEW)
    told = []
    things = [thing] if taken else holds
    if things:
        mine = library is not None and who[0] == PERSON
        values = security_settings.read(accounts_service.file_in(home)).values   # read before the counter's lock
        asked = _taken.add(who, kind if taken else FULL, [(library.file_key,) + each if mine else each for each in things],
                           values)
        for key, passed, reached, alert, n, ask, record in asked:
            if ask and alerts.tell(alert, n):
                told.append((alert, n))
            elif ask:
                _taken.untold(key, passed, reached)
            if record:
                _who_passed(home, who, alert, n)
    _writer(file_of(library) if library is not None else store.file_in(home)).put_sent(
        kind if taken and start == 0 else None, sent)
    return told


def file_of(library):
    """The usage file of the home `library` is in: data/usage/usage.db beside the libraries."""
    return store.file_in(library.folder)


def recording(place):
    """Is what family look at recorded (on unless the admin turned it off)?"""
    return store.read(place, lambda cursor: store.setting(cursor, RECORDING), nothing=None) != OFF


def recorded(place, accounts):
    """The Recording tab's: {recording, detail_days, people: each login the usage file `place` names, in any library
    (whom a clear can name), {login, name, status} by the home's `accounts` (tagpup.services.accounts.people): status
    GONE when they no longer hold it, DISABLED when disabled}. Unavailable when the usage file cannot be read."""
    logins, setting = store.read(place, lambda cursor: (store.logins(cursor), store.setting(cursor, RECORDING)),
                                 nothing=([], None))
    return {"recording": setting != OFF, "detail_days": DETAIL_DAYS, "people": _named(sorted(logins), accounts)}


def _named(logins, accounts):
    """[{login, name, status}] of `logins`, by the home's `accounts` (tagpup.services.accounts.people): status GONE, and no
    name, when they no longer hold it, DISABLED when disabled."""
    known = {person["login"]: person for person in accounts}
    return [{"login": login, "name": known[login]["display_name"] if login in known else None,
             "status": GONE if login not in known else DISABLED if known[login]["disabled"] else ""} for login in logins]


def _traced(accounts_file, kind, detail, by, address):
    """The event of a change to recorded viewing, in the accounts file `accounts_file`: logged when it cannot be written."""
    try:
        accounts_service.viewing_event(accounts_file, kind, detail, by, address)
    except Unavailable as error:
        logger.warning("The event %r could not be written to the accounts file: %s", kind, error)


def set_recording(place, on, accounts_file, by=None, address=None):
    """Record, or stop recording, what family look at. Rows changed. Turned off, what is queued is let go unwritten.
    A change is an event of the accounts file `accounts_file`, made by the person id `by` (None: this PC) from
    `address`."""
    changed = store.write(place, lambda conn: store.set_setting(conn, RECORDING, ON if on else OFF))
    _writer(place).recording = bool(on)
    if changed:
        _traced(accounts_file, accounts_service.RECORDING_ON if on else accounts_service.RECORDING_OFF, None, by, address)
    return changed


def clear(place, who, accounts_file, by=None, address=None):
    """Delete the recorded viewing of the person `who` (a login), or of everyone (None), in every library: what is
    queued for them let go, after a flush under way (so a report sent before is not written after). Rows deleted: 0
    when there was nothing, or a second clear came first. Each clear is an event of the accounts file `accounts_file`,
    its count in it, made by the person id `by` (None: this PC) from `address`."""
    cleared = _writer(place).clear(who)
    _traced(accounts_file, accounts_service.VIEWING_CLEARED,
            "cleared %d rows of %s" % (cleared, who if who else "everyone"), by, address)
    return cleared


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
        self._theirs = {}
        self._sent = {}   # {UTC day: [full, views, bytes]} not yet written: the day's total, whatever recording is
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
            if self._queued + report.size > MOST_QUEUED or self._theirs.get(report.who, 0) + report.size > PER_PERSON:
                self.dropped += report.size
                self._say("full", "Usage: the queue is full; %d items dropped since the server started", self.dropped)
                return 0
            self._queue.append(report)
            self._queued += report.size
            self._theirs[report.who] = self._theirs.get(report.who, 0) + report.size
            if self._thread is None:
                self._thread = self._start()
        return report.size

    def put_sent(self, kind, sent):
        """Add one answer to today's total of what was sent: a FULL or a VIEW once (`kind`; None: its bytes alone, a
        later part or a ZIP) and its `sent` bytes, for the next fold of what was sent. Kept with recording off."""
        if kind not in (FULL, VIEW) and not sent:
            return
        day = _now().strftime("%Y-%m-%d")
        with self._queue_lock:
            counts = self._sent.setdefault(day, [0, 0, 0])
            counts[0] += kind == FULL
            counts[1] += kind == VIEW
            counts[2] += sent
            if self._thread is None:
                self._thread = self._start()

    def _start(self):
        thread = threading.Thread(target=self._run, name=THREAD, daemon=True)
        thread.start()
        return thread

    def _run(self):
        folded = time.monotonic()
        while True:
            time.sleep(FLUSH_SECONDS)
            now = time.monotonic()
            served = now - folded >= SERVED_SECONDS
            if served:
                folded = now
            self.flush(served=served)

    def _say(self, kind, message, *args):
        """Log a warning, at most once a SAY_EVERY for each kind."""
        now = time.monotonic()
        if kind not in self._said or now - self._said[kind] >= SAY_EVERY:
            self._said[kind] = now
            logger.warning(message, *args)

    def flush(self, wait=None, served=True):
        """Fold the queued reports into the file, and the day's total of what was sent too when `served` (the thread:
        once a SERVED_SECONDS)."""
        if not self._flushing.acquire(timeout=-1 if wait is None else wait):
            return None
        try:
            with self._queue_lock:
                reports, self._queue, self._queued, self._theirs = self._queue, [], 0, {}
                sent = {}
                if served:
                    sent = {day: tuple(counts) for day, counts in self._sent.items()}   # a copy: taken off once written
            if sent and not os.path.isdir(os.path.dirname(os.path.dirname(self.place))):   # unbounded: the home's own folder
                sent = {}   # a home gone (a test's, before a stop's flush): no data folder to make it in
            if not reports and not sent:
                return None
            try:
                said = self._write(reports, sent)
            except Exception as error:   # best effort: lost, said, never raised into the writer thread or a stop
                self._say("failed", "Usage: %d reports could not be written (%s); they are lost, what was sent is kept "
                          "for the next", len(reports), error)
                return None
            with self._queue_lock:
                for day, written in sent.items():
                    counts = self._sent[day]
                    counts[:] = [now - was for now, was in zip(counts, written)]
                    if not any(counts):
                        del self._sent[day]
            return said
        finally:
            self._flushing.release()

    def clear(self, who):
        with self._flushing:
            with self._queue_lock:
                self._queue = [each for each in self._queue if who is not None and each.who != who]
                self._queued = sum(each.size for each in self._queue)
                self._theirs = {}
                for each in self._queue:
                    self._theirs[each.who] = self._theirs.get(each.who, 0) + each.size
            if not os.path.isfile(self.place):   # unbounded: the home's usage file, not a photo
                return 0
            return store.write(self.place, lambda conn: store.clear(conn, who))

    def _write(self, reports, sent=None):
        now = _now()
        day = now.strftime("%Y-%m-%d")
        seen = _rows(_shown(reports))
        # Once a day: this process's first flush of the day, unless another process (or this one before a restart) did.
        folding = self._folded != day and store.read(
            self.place, lambda cursor: store.setting(cursor, FOLDED_ON), nothing=None) != day
        gone = self._forgotten() if folding else {}
        before = (now - datetime.timedelta(days=DETAIL_DAYS)).strftime("%Y-%m-%d")

        def work(conn):
            said = {"seen": 0, "folded": 0, "forgotten": 0, "sent": 0, "sent_deleted": 0}
            self.recording = store.setting(conn, RECORDING) != OFF
            if self.recording:
                said["seen"] = store.add_seen(conn, seen)
            said["sent"] = store.add_sent(conn, [(each,) + tuple(counts) for each, counts in (sent or {}).items()])
            if folding and store.setting(conn, FOLDED_ON) != day:
                said["folded"] = store.fold(conn, before)
                said["forgotten"] = sum(store.forget(conn, library, ids) for library, ids in gone.items())
                said["sent_deleted"] = store.forget_sent(conn, before)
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
    """`reports`, each holding only the photos its library has and its person is shown: one read of each library (and
    withheld tag) of the ids asked, a chunk at a time. Made-up ids write nothing. A report whose library cannot be read
    is dropped whole: what it names is not known."""
    asked = {}
    for each in reports:
        asked.setdefault((each.path, each.withheld), set()).update(each.seen, (v[0] for v in each.opened))
    kept_ids = {}
    for (path, tag), ids in asked.items():
        try:
            kept_ids[(path, tag)] = db.read_with_connection(path, lambda cursor, t=tag, i=ids: _kept(cursor, t, i))
        except sqlite3.Error as error:
            logger.warning("Usage: a library could not be read for the photos a report names (%s); dropped", error)
    kept = []
    for each in reports:
        ids = kept_ids.get((each.path, each.withheld))
        if ids is not None:
            kept.append(each._replace(seen=tuple(i for i in each.seen if i in ids),
                                      opened=tuple(v for v in each.opened if v[0] in ids)))
    return kept


def _kept(cursor, tag, ids):
    """The ids of `ids` the library has and a person not shown the photos of `tag` is shown."""
    there = view_store.existing_ids(cursor, ids)
    if not tag or not there:
        return there
    return there - view_store.withheld_among(view_store.withhold(cursor.connection, tag), there)


def _rows(reports):
    """The day rows for tagpup.store.usage: one row a photo, person and day, its counts summed."""
    days = {}
    for each in reports:
        day = each.at.strftime("%Y-%m-%d")
        for photo_id in each.seen:
            days.setdefault((each.library, photo_id, each.who, day), [0, 0, 0])[0] += 1
        for photo_id, ms, view in each.opened:
            counts = days.setdefault((each.library, photo_id, each.who, day), [0, 0, 0])
            counts[1] += view
            counts[2] += ms
    return [key + tuple(counts) for key, counts in days.items()]


# --- what the admin reads ---

def _since(period):
    """The first day of `period` (PERIODS), '' for everything kept; Refused for another."""
    if period not in PERIODS:
        raise Refused(BAD_PERIOD)
    days = PERIODS[period]
    return "" if days is None else _first_day(days)


def _first_day(days):
    """The first of the last `days` UTC days, today the last."""
    return (_now() - datetime.timedelta(days=days - 1)).strftime("%Y-%m-%d")


def _recorded_from(since):
    """The UTC day `since` (_since) as the journal records a time (changes.created, local: dates.recorded), '' for
    everything kept: the period's edits counted from the same instant as its views."""
    if not since:
        return ""
    start = datetime.datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
    return dates.recorded(start.timestamp())


def _months_from(period, since):
    """The month (YYYY-MM) a period reaching past the detail kept starts at, counted whole; None for one that does not,
    and for everything kept."""
    days = PERIODS[period]
    return since[:7] if days is not None and days > DETAIL_DAYS else None


def _rank(rank):
    """Where `rank` is in a folder's counts, [seen, opened, ms]; Refused for one not offered."""
    if rank not in RANKS:
        raise Refused(BAD_RANK)
    return ("seen", "opened", "ms").index(rank)


def _of_library(library, work):
    """`work(cursor)` on the library, read-only; Unavailable when it cannot be read (locked past the busy timeout, gone,
    damaged), said as such: the page says so, with Try again."""
    try:
        return db.read_with_connection(library.path, work)
    except sqlite3.Error as error:
        raise Unavailable(NO_FOLDERS % type(error).__name__) from error


def _folders(cursor):
    """(the library's folders by id, {photo id: folder id}): its tree with counts (derived.folder_tree) and photo_folder."""
    return {each["id"]: each for each in derived.folder_tree(cursor)}, store.photo_folders(cursor)


def _direct(rows, folder_of):
    """{folder id: [seen, opened, ms]} of `rows` (photo_id, seen, opened, ms, ...) by each photo's own folder; a photo
    the library does not hold is skipped."""
    sums = {}
    for photo_id, seen, opened, ms, *_rest in rows:
        folder = folder_of.get(photo_id)
        if folder is not None:
            counts = sums.setdefault(folder, [0, 0, 0])
            counts[0], counts[1], counts[2] = counts[0] + seen, counts[1] + opened, counts[2] + ms
    return sums


def _opened_below(direct, folders):
    """The folders holding a photo opened, in them or in a subfolder: each such folder and every folder above it."""
    found = set()
    for folder, counts in direct.items():
        here = folder
        while counts[1] and here in folders and here not in found:   # a folder found had its parents found with it
            found.add(here)
            here = folders[here]["parent_id"]
    return found


def _folder(each, counts=None):
    """A folder as a line says it: with `counts`, its own photos' (`photos` those in it alone); without, a quiet
    branch's (`photos` those in it and below)."""
    if counts is None:
        return {"id": each["id"], "path": each["path"], "name": each["name"], "photos": each["recursive"]}
    return {"id": each["id"], "path": each["path"], "name": each["name"], "photos": each["direct"],
            "seen": counts[0], "opened": counts[1], "ms": counts[2]}


def summary(library, period, rank="opened"):
    """Popular's counts and folders for `library` (a Library) in `period`: {totals: {seen, opened, folders, people} (the
    photos seen and opened, the folders holding them, the people), areas: the AREAS folders ranked by `rank`, each by its
    OWN photos alone (never its subfolders', so the lines add up: owner-facing decision of the cut 2 review), quiet: the
    QUIET largest branches in which nothing was opened (the topmost folder of such a branch), recorded: whether anything
    is, in any period, popular: Popular's first photos (popular's answer at offset 0)}: ONE read of each file serves the
    view's first draw (B-1 of the cut 2 timing: two reads of a year's rows were 337-366 ms).
    Refused for a period or rank not offered; Unavailable when the usage file or the library cannot be read."""
    since, index, key = _since(period), _rank(rank), library.file_key
    rows, anything = store.read(file_of(library), lambda cursor: (
        store.by_photo(cursor, key, since), store.anything(cursor, key)), nothing=([], False))
    folders, folder_of = _of_library(library, _folders)
    held = [row for row in rows if row[0] in folder_of]
    direct = _direct(held, folder_of)
    areas = [folder_id for folder_id, counts in direct.items() if counts[index] > 0]
    areas.sort(key=lambda folder_id: (-direct[folder_id][index], -direct[folder_id][1], -direct[folder_id][0], folder_id))
    opened = _opened_below(direct, folders)
    quiet = [each for each in folders.values() if each["recursive"] > 0 and each["id"] not in opened
             and (each["parent_id"] in opened or each["parent_id"] not in folders)]
    quiet.sort(key=lambda each: (-each["recursive"], each["path"]))
    return {"period": period, "rank": rank, "recorded": bool(anything), "months_from": _months_from(period, since),
            "totals": {"seen": sum(1 for row in held if row[1]), "opened": sum(1 for row in held if row[2]),
                       "folders": len(direct), "people": len(set().union(*(row[4] for row in held)))},
            "areas": [_folder(folders[folder_id], direct[folder_id]) for folder_id in areas[:AREAS]],
            "quiet": [_folder(each) for each in quiet[:QUIET]],
            "popular": _ranked(library, held, folders, folder_of, index, 0)}


def popular(library, period, rank="opened", offset=0):
    """Popular's photos for `library` in `period`: {photos: the POPULAR after the first `offset` ranked by `rank`, each
    {id, name, folder, mtime, seen, opened, ms, people}, more: whether more follow, next_offset: the offset of the next
    ask (past the photos ranked here, a photo the library has dropped since among them), total}. A photo with none of
    `rank` is not ranked. Show more's: the first are summary's. Refused for a period or rank not offered; Unavailable
    when either file cannot be read."""
    since, index, key = _since(period), _rank(rank), library.file_key
    rows = store.read(file_of(library), lambda cursor: store.by_photo(cursor, key, since), nothing=[])
    folders, folder_of = _of_library(library, _folders)
    return dict(_ranked(library, rows, folders, folder_of, index, max(0, int(offset))), period=period, rank=rank)


def _ranked(library, rows, folders, folder_of, index, offset):
    """Popular's photos of `rows` (store.by_photo) ranked by the count at `index`, from `offset` (popular)."""
    ranked = [row for row in rows if row[0] in folder_of and row[1 + index] > 0]
    ranked.sort(key=lambda row: (-row[1 + index], -row[2], -row[1], -len(row[4]), row[0]))
    page = ranked[offset:offset + POPULAR]
    shown = _of_library(library, lambda cursor: store.photos_shown(cursor, [row[0] for row in page]))
    photos = []
    for photo_id, seen, opened, ms, people in page:
        if photo_id in shown:
            path, mtime = shown[photo_id]
            photos.append({"id": photo_id, "name": os.path.basename(path), "folder": folders[folder_of[photo_id]]["path"],
                           "mtime": mtime, "seen": seen, "opened": opened, "ms": ms, "people": len(people)})
    return {"offset": offset, "photos": photos, "next_offset": offset + len(page),
            "more": len(ranked) > offset + POPULAR, "total": len(ranked)}


def _top_folder(rows, folder_of, folders):
    direct = _direct(rows, folder_of)
    if not direct:
        return None
    best = min(direct, key=lambda folder_id: (-direct[folder_id][2], -direct[folder_id][1], -direct[folder_id][0],
                                              folders[folder_id]["path"]))
    return {"path": folders[best]["path"], "name": folders[best]["name"]}


def people(library, period, accounts):
    """People for `library` in `period`: {days: the BAR_DAYS days ending today, people: each person granted the library
    or its admin (`accounts`, tagpup.services.accounts.people), and each login the usage file or the journal names whom
    the accounts no longer hold (status GONE; a disabled person DISABLED), with role, last_seen (a day, or a month when
    only the monthly totals hold them, or None), active_days (days with a row in the period, of the detail kept), bars
    (the photos seen and opened each day of `days`), seen, opened (the photos of the library they were shown and
    opened, each once, as Popular's totals), ms (the time they were open), every count of the photos the library still
    has, edits (their
    changes to the library in the period, changes.actor), top_folder (the folder they spent most time in, or None)},
    recording, detail_days. Refused for a period not offered; Unavailable when either file cannot be read."""
    since, key, place = _since(period), library.file_key, file_of(library)
    folders, folder_of, edits = _of_library(library, lambda cursor: _folders(cursor) + (
        journal_store.made_by_each(cursor, _recorded_from(since)),))
    by_day, by_photo, months = store.read(place, lambda cursor: (
        store.by_person_day(cursor, key, folder_of), store.by_person_photo(cursor, key, since),
        store.months_of(cursor, key)), nothing=([], [], {}))
    today = _now().date()
    days = [(today - datetime.timedelta(days=back)).strftime("%Y-%m-%d") for back in range(BAR_DAYS - 1, -1, -1)]
    listed = {}
    for person in accounts:
        if person["admin"] or key in person["grants"]:
            listed[person["login"]] = {"login": person["login"], "name": person["display_name"],
                                       "role": "admin" if person["admin"] else person["grants"][key],
                                       "status": DISABLED if person["disabled"] else ""}
    named = {row[0] for row in by_day} | {row[0] for row in by_photo} | set(months) | set(edits)
    listed.update((person["login"], dict(person, role=None)) for person in _named(named - set(listed), accounts))
    theirs, daily = {}, {}
    for row in by_photo:
        if row[1] in folder_of:
            theirs.setdefault(row[0], []).append(row[1:])
    for who, day, seen, opened in by_day:
        daily.setdefault(who, {})[day] = [seen, opened]
    found = []
    for login, person in listed.items():
        rows, on = theirs.get(login, []), daily.get(login, {})
        last = max(on) if on else months.get(login)
        person.update(last_seen=last, active_days=sum(1 for day in on if day >= since),
                      bars=[list(on.get(day, (0, 0))) for day in days],
                      seen=sum(1 for row in rows if row[1]), opened=sum(1 for row in rows if row[2]),
                      ms=sum(row[3] for row in rows),
                      edits=edits.get(login, 0), top_folder=_top_folder(rows, folder_of, folders))
        found.append(person)
    found.sort(key=lambda person: (person["last_seen"] is None, _descending(person["last_seen"] or ""), person["login"]))
    return {"period": period, "months_from": _months_from(period, since), "days": days, "people": found,
            "recording": recording(place),
            "detail_days": DETAIL_DAYS}


def _descending(text):
    return [-ord(each) for each in text]


def looked(libraries, accounts, who=None, days=30):
    """What people looked at in `libraries` in the last `days` days (DETAIL_DAYS at most: a month's totals keep no days),
    counted by days, not views: {days, detail_days, recording, people: each person who looked, {login, name, status}
    (_named, by the home's `accounts`) with `days`, how many days they looked at anything, one day in two libraries being
    one, and `last`, the newest; folders: the AREAS folders looked at on most days (by `who` alone, a login, when given;
    `people` is everyone all the same: whom `who` may name), {library, id, path, name, photos (in it alone), days, people:
    how many}, by its own photos and always with its library, since two may hold one folder; unread: [{name, error}];
    sent: what the home sent (_sent), whoever asked, whatever `who` and `days` say}. Only
    photos a library still holds count, so one that cannot be read counts for nothing here and is named in `unread`; one
    where nothing was looked at is not opened. Unavailable when the usage file cannot be read."""
    since, rows, setting, sent = _first_day(days), {}, None, []
    if libraries:   # a new home has none
        rows, setting, sent = store.read(file_of(libraries[0]), lambda cursor: (
            {library.file_key: store.days_looked(cursor, library.file_key, since) for library in libraries},
            store.setting(cursor, RECORDING), store.sent_since(cursor, _first_day(SENT_DAYS))), nothing=({}, None, []))
    answers, unread = activity.answering([library for library in libraries if rows.get(library.file_key)])
    theirs, found = {}, []
    for library in answers:
        try:
            folders, folder_of = _of_library(library, _folders)
        except Exception as e:
            logger.warning("Could not read what was looked at in %s: %s", library.name, e)
            unread.append({"name": library.name, "error": str(e)})
            continue
        on = {}
        for photo_id, login, day in rows[library.file_key]:
            folder = folder_of.get(photo_id)
            if folder is not None:
                theirs.setdefault(login, set()).add(day)
                if who in (None, login):
                    on.setdefault(folder, set()).add((day, login))
        for folder, looks in on.items():
            each = folders[folder]
            found.append({"library": library.name, "id": each["id"], "path": each["path"], "name": each["name"],
                          "photos": each["direct"], "days": len({day for day, _login in looks}),
                          "people": len({login for _day, login in looks})})
    found.sort(key=lambda folder: (-folder["days"], -folder["people"], folder["path"], folder["library"]))
    people = [dict(person, days=len(theirs[person["login"]]), last=max(theirs[person["login"]]))
              for person in _named(theirs, accounts)]
    people.sort(key=lambda person: (-person["days"], _descending(person["last"]), person["login"]))
    return {"days": days, "detail_days": DETAIL_DAYS, "recording": setting != OFF, "people": people,
            "folders": found[:AREAS], "unread": unread, "sent": _sent(sent)}


def _sent(rows):
    """{today: {full, views, bytes}, days: SENT_DAYS, last_days: the same summed over the SENT_DAYS days, today the last}
    of the (day, full, views, bytes) of those days the usage file holds (store.sent_since)."""
    today = _now().strftime("%Y-%m-%d")
    names = ("full", "views", "bytes")
    return {"today": dict(zip(names, next((row[1:] for row in rows if row[0] == today), (0, 0, 0)))), "days": SENT_DAYS,
            "last_days": dict(zip(names, (sum(row[n] for row in rows) for n in (1, 2, 3))))}


def person(library, period, login):
    """One person's detail in `library` and `period`: {login, folders: the AREAS folders they spent most time in, each
    {path, name, seen, opened, ms}, opened: their RECENT_LINES newest lines of a day and a folder in which they opened a
    photo, each {day, path, name, opened, seen, ms}} (the days kept in detail only). Refused for a period not offered or
    no login; Unavailable when either file cannot be read."""
    if not isinstance(login, str) or not login:
        raise Refused("Name a person")
    since, key, place = _since(period), library.file_key, file_of(library)
    rows, days = store.read(place, lambda cursor: (
        store.by_person_photo(cursor, key, since, who=login), store.opened_days(cursor, key, login, since)),
        nothing=([], []))
    folders, folder_of = _of_library(library, _folders)
    direct = _direct([row[1:] for row in rows], folder_of)
    ranked = sorted(direct, key=lambda folder_id: (-direct[folder_id][2], -direct[folder_id][1], folders[folder_id]["path"]))
    lines = {}
    for day, photo_id, seen, opened, ms in days:
        folder = folder_of.get(photo_id)
        if folder is not None:
            counts = lines.setdefault((day, folder), [0, 0, 0])
            counts[0], counts[1], counts[2] = counts[0] + seen, counts[1] + opened, counts[2] + ms
    newest = sorted(lines, key=lambda line: (_descending(line[0]), -lines[line][1], folders[line[1]]["path"]))
    return {"period": period, "login": login,
            "folders": [_folder(folders[folder_id], direct[folder_id]) for folder_id in ranked[:AREAS]],
            "opened": [{"day": day, "path": folders[folder]["path"], "name": folders[folder]["name"],
                        "seen": lines[(day, folder)][0], "opened": lines[(day, folder)][1], "ms": lines[(day, folder)][2]}
                       for day, folder in newest[:RECENT_LINES]]}
