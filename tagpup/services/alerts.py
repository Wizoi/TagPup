"""A phone alert: one plain sentence sent to the owner's phone through ntfy (owner, 2026-12-30, Q-S2: "A";
docs/plans/door-hardening.md, DH4), the one place every kind of alert and its sentence lives.

- **tell(kind, n=None)**: every caller asks here, after its write committed (a write retried by `db.write_with_connection`
  tells once, after it), never inside it. Each kind (KINDS) has one fixed sentence, and one with a number for a kind
  that takes one: at most one integer, never a name, an address, a host, a library or a path. It answers at once: the
  sentence is queued for the server's sender (Sender, one of tagpup.runtime.Background's tasks) and nothing waits on
  ntfy. False when it was not queued: no sender runs in this process (a CLI run, a test), its kind's budget is spent, or
  the queue is full (dropped and counted, `Sender.dropped`).
- **A budget per kind**: at most the home's per_hour an hour and per_day a day of each kind (tagpup.services.
  security_settings, read as each is queued: the admin may lower them, never to none), so a flood of one kind (thirty requests
  to join) leaves another (a sign-in locked) its own. The last one a budget allows says that kind is paused
  (PAUSED_HOUR, PAUSED_DAY). A kind in UNBUDGETED has none: a security value changed is told each time, so changes
  made to spend a budget cannot silence the next (docs/plans/security-page.md, "What holds"). Budgets are this process's: two servers at once (a hand-over, a server run from the
  repository beside the installed one) each send their own.
- **Sending**: the sender's one thread posts each sentence as ntfy's JSON (`topic`, `message`, `title`, and
  `priority` HIGH for a kind in LOUD: a day's second mark) to the server's
  root through tagpup.services.https_json (https only, no redirect followed), within TIMEOUT, at most TRIES times. A
  failure is logged by its exception's class or its status alone: the server and the topic are the owner's values and
  are never logged. The settings are read at each send, so a change counts at once; with none set, nothing is sent.
- **The settings** (owner, 2026-12-30, Q-H10: "Through the server"): ALERTS_FILE beside the accounts file, written whole
  and renamed into place as tagpup.services.oauth_clients writes its file, written only by the server, through the
  routes only this PC's own browser reaches (tagpup.web.activity_routes, /api/alerts/*), which the CLI's
  `alerts set`, `remove` and `test` post to. What a page or the CLI is answered is shown(): "set" or "not set", never
  the server or the topic.
"""
import collections
import json
import logging
import os
import re
import threading
import time
import urllib.parse

from tagpup.core.result import Result, Unavailable
from tagpup.services import https_json, security_settings
from tagpup.store import accounts as accounts_store

logger = logging.getLogger(__name__)

# ---- The kinds and their sentences ---------------------------------------------------------------------------------

FAILED_SIGN_INS = "failed sign-ins"
SIGN_IN_LOCKED = "sign-in locked"
REQUEST_TO_JOIN = "request to join"
STRUGGLING = "server struggling"
DISK_LOW = "disk low"
NEW_PASSKEY = "new passkey"
LINK_MADE_PUBLIC = "link made public"
MANY_VIEWS = "a day of many views"
MANY_DOWNLOADS = "a day of many downloads"
#: The second, louder mark of a day of one person or link (tagpup.services.usage.MOST_LOUD; owner, 2026-12-31).
MANY_VIEWS_AGAIN = "a day of many views, again"
MANY_DOWNLOADS_AGAIN = "a day of many downloads, again"
MANY_CHANGES = "a day of many changes"
ADDRESS_CLOSED = "public address closed"
ADDRESS_OPENED = "public address opened"
ADDRESS_SILENT = "public address not answering"
#: A security value changed on Admin > Security (accounts.change_security_value), and the file that holds them turned
#: unreadable (tagpup.services.security_settings): neither sentence names a value or a setting, since it goes to ntfy.
SECURITY_CHANGED = "security value changed"
SECURITY_FILE_UNREADABLE = "security file unreadable"

#: Each kind's sentence, and its sentence with a number (one %d) or None when the kind takes none. The words are
#: accounts.door_words': "public address", "private address", "this PC".
KINDS = {
    FAILED_SIGN_INS: ("Many sign-ins failed in a short time. If it goes on, open Admin at the private address and "
                      "choose Close the public address.",
                      "%d sign-ins failed in a short time. If it goes on, open Admin at the private address and "
                      "choose Close the public address."),
    SIGN_IN_LOCKED: ("A sign-in was locked after too many wrong tries.", None),
    REQUEST_TO_JOIN: ("Somebody asked to join TagPup: Admin, People shows the request.",
                      "%d requests to join TagPup wait on Admin, People."),
    STRUGGLING: ("TagPup's server needs attention: Admin, Needs attention says what and what to do.",
                 "TagPup's server needs attention, %d things: Admin, Needs attention says what and what to do."),
    DISK_LOW: ("A disk TagPup uses is running low.", "A disk TagPup uses is running low: %d GB free."),
    NEW_PASSKEY: ("A new passkey was added to an account.", None),
    LINK_MADE_PUBLIC: ("A link was made public.", "A link was made public; photos it shows: %d."),
    MANY_VIEWS: ("Somebody looked at far more photos and faces today than they normally do. Admin, Sign-in and addresses says who.",
                 "Somebody looked at %d photos and faces today, far more than they normally do. Admin, Sign-in and addresses says who."),
    MANY_DOWNLOADS: ("Somebody downloaded far more full-size photos today than they normally do. Admin, Sign-in and addresses says who.",
                     "Somebody downloaded %d full-size photos today, far more than they normally do. Admin, Sign-in and addresses says who."),
    # The louder kinds stand alone: a first alert may never have come (one ZIP past both marks, a budget spent).
    MANY_VIEWS_AGAIN: ("Somebody looked at many times more photos and faces today than they normally do."
                       " Admin, Sign-in and addresses says who.",
                       "Somebody looked at %d photos and faces today, many times more than they normally do."
                       " Admin, Sign-in and addresses says who."),
    MANY_DOWNLOADS_AGAIN: ("Somebody downloaded many times more full-size photos today than they normally do."
                           " Admin, Sign-in and addresses says who.",
                           "Somebody downloaded %d full-size photos today, many times more than they normally do."
                           " Admin, Sign-in and addresses says who."),
    MANY_CHANGES: ("A contributor made far more changes today than they normally do.",
                   "A contributor made %d changes today, far more than they normally do."),
    ADDRESS_CLOSED: ("The public address was closed: the private address and this PC still reach TagPup.", None),
    ADDRESS_OPENED: ("The public address was opened again.", None),
    ADDRESS_SILENT: ("The public address is not answering.", None),
    SECURITY_CHANGED: ("A security setting was changed: Admin, Security shows what it is now.", None),
    SECURITY_FILE_UNREADABLE: ("The security settings file cannot be read: the settings read before it hold. Admin, "
                               "Security says more.", None),
}

#: What the test sends (`alerts test`, /api/alerts/test): not a kind, never budgeted, sent at once.
TEST_SENTENCE = "TagPup's phone alerts reach this phone."

#: The title every alert carries on the phone.
TITLE = "TagPup"

#: ntfy's priority of the kinds sent louder than its default (3): 4, "high" (the main session, 2026-12-31: 5, "max",
#: breaks through do-not-disturb, too loud for a daily count). Every other kind is sent at the default.
HIGH = 4
LOUD = frozenset({MANY_VIEWS_AGAIN, MANY_DOWNLOADS_AGAIN})
#: The kinds outside every budget: each is told, whatever was sent before it.
UNBUDGETED = frozenset({SECURITY_CHANGED})

#: The last alert of one kind a budget allows (security_settings' per_hour and per_day) carries what it says of the pause.
HOUR, DAY = 3600.0, 86400.0
PAUSED_HOUR = " More alerts like this one are paused for up to an hour."
PAUSED_DAY = " More alerts like this one are paused for up to a day."


def sentence(kind, n=None):
    """The sentence of `kind`, with `n` (an integer, 0 or more) when given. ValueError for a kind not in KINDS, a number
    for a kind that takes none, or a number that is not an integer: a caller's mistake, never the owner's."""
    if kind not in KINDS:
        raise ValueError("not a kind of phone alert: %r" % (kind,))
    plain, counted = KINDS[kind]
    if n is None:
        return plain
    if counted is None or not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise ValueError("the alert %r takes no such number" % kind)
    return counted % n


# The phone told when the security settings file turns unreadable: the leaf imports no service, so it is given this.
security_settings.when_unreadable(lambda: tell(SECURITY_FILE_UNREADABLE))


# ---- The settings --------------------------------------------------------------------------------------------------

#: The file beside the accounts file that holds the ntfy server and topic.
ALERTS_FILE = "phone-alerts.json"
SET, NOT_SET = "set", "not set"

NOT_A_SERVER = "The ntfy server is an https address, like https://ntfy.example.org."
NOT_A_TOPIC = "A topic is 1 to 64 letters, digits, - or _."
NONE_SET = "Phone alerts are not set: set them first (tagpup_cli.py alerts set)."
#: What the owner is told when the test alert was not taken: by what they can act on, never the address.
NOT_ANSWERED = "The ntfy server did not answer the test alert: check its address, and that it is up."
NOT_TAKEN = "The ntfy server refused the test alert (status %d): check that its topic takes alerts with no login."

_TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}")
_file_lock = threading.Lock()


def file_in(data_folder):
    """The settings file of the home whose data folder is `data_folder`: beside its accounts file."""
    return os.path.join(os.path.dirname(accounts_store.file_in(data_folder)), ALERTS_FILE)


def _read(path):
    """{"server", "topic"} set, or None when the file is not there yet. Unavailable when it cannot be read."""
    try:
        with open(path, encoding="utf-8") as handle:   # unbounded: the home's own settings file, not a photo
            data = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Unavailable("The phone alerts file cannot be read (%s)." % type(e).__name__) from e
    if not isinstance(data, dict) or not isinstance(data.get("server"), str) or not isinstance(data.get("topic"), str):
        raise Unavailable("The phone alerts file is not one.")
    return {"server": data["server"], "topic": data["topic"]}


def _write(path, settings):
    """The file written whole beside its final name and renamed over it: a crash leaves the old one or the new one."""
    temporary = "%s.%d.tmp" % (path, os.getpid())
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(dict(settings, version=1), handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as e:
        raise Unavailable("The phone alerts file cannot be written (%s)." % type(e).__name__) from e
    finally:
        if os.path.exists(temporary):   # unbounded: the home's own settings file, not a photo
            os.remove(temporary)


def _server(text):
    """An https address that can be sent to: printable ASCII with no blank, a host whose every label is 1 to 63
    characters (what the idna codec http.client uses takes), a port that is a number or none, and no user, query or
    fragment; trimmed of the blanks around it and of a last /. None when it is not one: an address saved that a send
    then could not even spell would fail every alert."""
    text = text.strip() if isinstance(text, str) else ""
    if len(text) > 200 or not text.isascii() or not text.isprintable() or " " in text:
        return None
    try:
        parts = urllib.parse.urlsplit(text)
        if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query
                or parts.fragment):
            return None
        parts.port, parts.hostname.encode("idna")   # each raises for what a send could not spell
    except ValueError:   # an unclosed [ (urlsplit), a port not a number (.port), a label empty or too long (UnicodeError)
        return None
    return text.rstrip("/")


def shown(data_folder):
    """What a page or the CLI is told: SET or NOT_SET. Unavailable when the file cannot be read."""
    with _file_lock:
        return NOT_SET if _read(file_in(data_folder)) is None else SET


def save(data_folder, server, topic):
    """The ntfy server and topic written: a Result, changed 0 or 1, or refused with its sentence."""
    server, topic = _server(server), topic.strip() if isinstance(topic, str) else ""
    if server is None:
        return Result.refusing(NOT_A_SERVER)
    if not _TOPIC.fullmatch(topic):
        return Result.refusing(NOT_A_TOPIC)
    path = file_in(data_folder)
    now = {"server": server, "topic": topic}
    with _file_lock:
        if _read(path) == now:
            return Result(attempted=1)
        _write(path, now)
    logger.info("Phone alerts are set on this PC.")
    return Result(attempted=1, changed=1)


def remove(data_folder):
    """The settings removed: a Result, changed 1, or 0 when none were set."""
    path = file_in(data_folder)
    with _file_lock:
        if _read(path) is None:
            return Result(attempted=1)
        try:
            os.remove(path)
        except OSError as e:
            raise Unavailable("The phone alerts file cannot be removed (%s)." % type(e).__name__) from e
    logger.info("Phone alerts are removed on this PC.")
    return Result(attempted=1, changed=1)


def send_test(data_folder):
    """TEST_SENTENCE sent now, on the caller's thread (this PC's own request, which waits for it): a Result, changed 1
    when the ntfy server took it; refused NONE_SET with none set. Unavailable when it did not take it: NOT_TAKEN with
    the status it answered, NOT_ANSWERED when it gave none (no answer, a 5xx, an address it could not be asked at)."""
    with _file_lock:
        settings = _read(file_in(data_folder))
    if settings is None:
        return Result.refusing(NONE_SET)
    failure = _deliver(settings, TEST_SENTENCE)
    if failure is not None:
        raise Unavailable(NOT_TAKEN % failure if isinstance(failure, int) else NOT_ANSWERED)
    logger.info("A test phone alert was sent.")
    return Result(attempted=1, changed=1)


# ---- Sending -------------------------------------------------------------------------------------------------------

#: How long one try may take, in seconds, and how many tries a sentence gets.
TIMEOUT, TRIES = 10.0, 2
#: The most sentences waiting to be sent; one past it is dropped and counted.
MOST_QUEUED = 20
#: A full queue, or a failed send, is said in the log at most this often, in seconds.
SAY_EVERY = 60.0
THREAD = "PhoneAlertsThread"


def _deliver(settings, text, priority=None):
    """Post `text` to the ntfy server of `settings`, at `priority` (HIGH; None: ntfy's default), at most TRIES times:
    None when it took it (a 2xx), else the last
    failure as it may be logged -- the exception's class, or the status it answered, never the address. Whatever a
    send raises is a failure like another: the sender's thread goes on to the next alert (_server refuses the addresses
    known to raise past https_json's Unavailable; this holds for any it does not know)."""
    failure = None
    body = {"topic": settings["topic"], "title": TITLE, "message": text}
    if priority is not None:
        body["priority"] = priority
    for _try in range(TRIES):
        try:
            status, _answer = https_json.ask(settings["server"] + "/", body=body, timeout=TIMEOUT)
        except Exception as e:   # Unavailable or Refused, or what http.client raises for an address it cannot spell
            failure = type(e).__name__
            continue
        if 200 <= status < 300:
            return None
        failure = status
    return failure


#: The sender started in this process, the one tell() queues for: None until a sender starts, and after it stops.
_sender = None
_sender_lock = threading.Lock()


def tell(kind, n=None):
    """Tell the owner's phone `kind`'s sentence (sentence: `n` its one number), after the write it is about committed:
    queued for the sender, answered at once. Whether it was queued: False with no sender running in this process, its
    kind's budget spent, or the queue full. ValueError for a kind or number that is not one (sentence)."""
    text = sentence(kind, n)
    with _sender_lock:
        sender = _sender
    return sender is not None and sender.put(kind, text)


class Sender:
    """The server's one sender of phone alerts (tagpup.runtime.Background's task PHONE_ALERTS): its queue, each kind's
    budget and the thread that sends. `data()` is the home's data folder, asked at each send (file_in). Never busy: an
    update waits for no alert, and its stop returns at once, a send under way ending on its daemon thread after at most
    TRIES * TIMEOUT, sending nothing more; what is queued waits for the next start, or goes with the process."""

    def __init__(self, data, clock=time.monotonic):
        self._data, self._clock = data, clock
        self._ready = threading.Condition()
        self._queue = collections.deque()
        self._spent = {}            # {kind: deque of the times its alerts were queued, the last day's}
        self._stop = None
        self._said = {}             # {what: when it was last logged}
        self.dropped = 0

    def start(self):
        global _sender
        with self._ready:
            if self._stop is not None:
                return
            stop = self._stop = threading.Event()
        threading.Thread(target=self._run, args=(stop,), name=THREAD, daemon=True).start()
        with _sender_lock:
            _sender = self

    def stop(self, timeout=30):
        global _sender
        with _sender_lock:
            if _sender is self:
                _sender = None
        with self._ready:
            if self._stop is not None:
                self._stop.set()
                self._stop = None
            self._ready.notify_all()
        return True

    def busy(self):
        return False

    def put(self, kind, text):
        """Queue `text`, of `kind`, within its budget (none for UNBUDGETED), HIGH for a kind in LOUD: whether it was
        queued."""
        budget = None if kind in UNBUDGETED else self._budget()
        with self._ready:
            if len(self._queue) >= MOST_QUEUED:
                self.dropped += 1
                self._say("full", "Phone alerts: the queue is full; %d dropped since the server started.", self.dropped)
                return False
            paused = "" if budget is None else self._spend(kind, *budget)
            if paused is None:
                return False
            self._queue.append((text + paused, HIGH if kind in LOUD else None))
            self._ready.notify_all()
        return True

    def _budget(self):
        """(per hour, per day): each kind's budget in the home now, read outside the queue's lock."""
        held = security_settings.read(accounts_store.file_in(self._data())).values
        return held["per_hour"], held["per_day"]

    def _spend(self, kind, per_hour, per_day):
        """One of `kind`'s budget taken: "", or what the last one allowed says of the pause; None when it is spent."""
        now = self._clock()
        times = self._spent.setdefault(kind, collections.deque())
        while times and now - times[0] >= DAY:
            times.popleft()
        this_hour = sum(1 for when in times if now - when < HOUR)
        if this_hour >= per_hour or len(times) >= per_day:
            return None
        times.append(now)
        return PAUSED_DAY if len(times) == per_day else PAUSED_HOUR if this_hour + 1 == per_hour else ""

    def _say(self, what, message, *args):
        now = self._clock()
        if now - self._said.get(what, -SAY_EVERY) >= SAY_EVERY:
            self._said[what] = now
            logger.warning(message, *args)

    def _run(self, stop):
        while True:
            with self._ready:
                while not self._queue and not stop.is_set():
                    self._ready.wait()
                if stop.is_set():
                    return
                text, priority = self._queue.popleft()
            self._send(text, priority)

    def _send(self, text, priority=None):
        try:
            with _file_lock:
                settings = _read(file_in(self._data()))
        except Unavailable as e:
            self._say("read", "A phone alert was not sent: %s", e)
            return
        if settings is None:
            return
        failure = _deliver(settings, text, priority)
        if failure is not None:
            self._say("send", "A phone alert was not sent: the ntfy server did not take it (%s).",
                      "status %d" % failure if isinstance(failure, int) else failure)
