"""The public address's switch (owner, 2026-12-30, Q-S4: "A", Q-H2: "B", Q-H10: "Through the server";
docs/plans/door-hardening.md, DH5a): closed, the public address answers one short sentence to every request, at once,
across restarts until it is opened again; this PC and the private address keep working.

- **The switch is a file** beside the accounts file (SWITCH_FILE), holding the sentence visitors are told. `closed()`
  is a stat a request, never a parse: the file there means closed, and so does a file that cannot be stat'ed (a read
  that fails closes, never opens). Every process of the home (a hand-over's two servers) stats the same file.
- **close(sentence)** writes the file first, then the one accounts write (accounts.public_address_switched) that ends
  every session opened at the public address (Q-H2: those sessions are a contributor's at the private address too, so
  ending them is what signs them out) and records the event. Killed between the two, the file holds: the address is
  closed, and the next start runs close again (`settle`), which ends what was left and records the event once.
  Run again, it changes nothing and records nothing.
- **reopen()** is the direction that lets the internet in again: the admin signed in at the private address confirms it
  is them first (accounts.unconfirmed); the CLI asks at the terminal. It records the event, then removes the file.
- **The sentence** a stranger is served is one line of printable characters, at most MOST of them, text/plain: the
  owner's (refused at close when longer or not one line) or CLOSED_SENTENCE. Read back capped whatever the file holds.
- Each close and reopen that changed something tells the owner's phone (alerts.ADDRESS_CLOSED, ADDRESS_OPENED), after
  its writes. The server is the switch's one writer: Admin (Status) and the CLI both ask its routes
  (tagpup.web.activity_routes, /api/activity/public-address/*); a lock serializes the two in it.
"""
import logging
import os
import threading

from tagpup.core.result import Result, Unavailable
from tagpup.services import accounts, alerts
from tagpup.store import accounts as accounts_store

logger = logging.getLogger(__name__)

#: The switch's file, beside the accounts file: there, the public address is closed.
SWITCH_FILE = "public-address-closed.txt"
#: The most characters the sentence visitors are told holds.
MOST = 200
#: What visitors are told when the owner gave no sentence of their own, or the file's cannot be read.
CLOSED_SENTENCE = "TagPup is closed at this address for now. Please try again later."
NOT_A_SENTENCE = "What visitors are told is one line of at most %d characters." % MOST
#: Why the admin at the private address confirms first: opening lets anyone on the internet reach the sign-in again.
CONFIRM_TO_OPEN = ("Confirm it's you first: the public address is opened again only in the 10 minutes after you sign "
                   "in or confirm.")

_switch = threading.Lock()
#: The sentence read back, by the file's path, kept while its stat says the same file: {path: ((mtime, size), said)}.
_kept = {}


def file_in(data_folder):
    """The switch's file of the home whose data folder is `data_folder`: beside its accounts file."""
    return os.path.join(os.path.dirname(accounts_store.file_in(data_folder)), SWITCH_FILE)


def closed(data_folder):
    """Is the public address closed? One stat: the file there, or one that cannot be stat'ed, is closed."""
    try:
        os.stat(file_in(data_folder))   # unbounded: the home's own switch file, not a photo
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def _one_line(text):
    return "".join(each for each in text if each.isprintable()).strip()[:MOST]


def sentence(data_folder):
    """What a visitor at the closed public address is told: the file's sentence, one line of at most MOST printable
    characters whatever the file holds, or CLOSED_SENTENCE when it is empty or cannot be read. Read again only when the
    file's stat changed."""
    path = file_in(data_folder)
    try:
        stamp = os.stat(path)   # unbounded: the home's own switch file, not a photo
        key = (stamp.st_mtime_ns, stamp.st_size)
        kept = _kept.get(path)
        if kept is not None and kept[0] == key:
            return kept[1]
        with open(path, "rb") as handle:
            raw = handle.read(MOST * 4)
    except OSError:
        return CLOSED_SENTENCE
    said = _one_line(raw.decode("utf-8", "replace")) or CLOSED_SENTENCE
    _kept[path] = (key, said)
    return said


def _for_visitors(text):
    """The owner's sentence trimmed, CLOSED_SENTENCE for none, or None when it is not one line of at most MOST."""
    if text is None or (isinstance(text, str) and not text.strip()):
        return CLOSED_SENTENCE
    if not isinstance(text, str):
        return None
    text = text.strip()
    return text if len(text) <= MOST and text.isprintable() else None


def _stored(path):
    """The file's text, or None when it is not there. Unavailable when it is there and cannot be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read(MOST * 4)
    except FileNotFoundError:
        return None
    except OSError as e:
        raise Unavailable("The public address's switch cannot be read (%s)." % type(e).__name__) from e


def _write(path, text):
    """The file written whole beside its final name and renamed over it: a crash leaves the old one or the new one."""
    temporary = "%s.%d.tmp" % (path, os.getpid())
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as e:
        raise Unavailable("The public address's switch cannot be written (%s)." % type(e).__name__) from e
    finally:
        if os.path.exists(temporary):   # unbounded: the home's own switch file, not a photo
            os.remove(temporary)


def _switched(data_folder, closing, by, address):
    """The accounts write of a close or a reopen (accounts.public_address_switched), or nothing to write when the home
    has no accounts file yet: nobody has signed in anywhere, so nothing is signed out."""
    path = accounts.file_in(data_folder)
    if not accounts.is_there(path):
        return Result(attempted=1)
    return accounts.public_address_switched(path, closing, by=by, address=address)


def close(data_folder, said=None, by=None, address=None):
    """The public address closed: the file written with `said` (the sentence visitors are told; CLOSED_SENTENCE for
    none), then every session opened there ended and the event recorded, `by` the admin's person id (None: this PC).
    A Result: changed 1 when it was open or told another sentence before, details `ended` (sessions ended) and
    `recorded` (the event written); refused NOT_A_SENTENCE. Unavailable when the file or the accounts file cannot be
    written: the file written first, the address is closed all the same, and the next close or start ends the rest."""
    text = _for_visitors(said)
    if text is None:
        return Result.refusing(NOT_A_SENTENCE)
    path = file_in(data_folder)
    with _switch:
        was = _stored(path)
        if was != text:
            _write(path, text)
        switched = _switched(data_folder, True, by, address)
    recorded = bool(switched.details.get("recorded"))
    if was is None or recorded:
        logger.info("The public address was closed; %d sessions opened there ended.", switched.changed)
        alerts.tell(alerts.ADDRESS_CLOSED)
    return Result(attempted=1, changed=int(was != text), details={"ended": switched.changed, "recorded": recorded})


def reopen(data_folder, person=None, by=None, address=None):
    """The public address opened again. `person`, the admin signed in at the private address (None for this PC),
    confirms first (accounts.unconfirmed, CONFIRM_TO_OPEN). The event recorded, then the file removed: a Result,
    changed 1, or 0 when it was open already. Unavailable when either cannot be written."""
    if person is not None:
        refusal = accounts.unconfirmed(accounts.file_in(data_folder), person, CONFIRM_TO_OPEN)
        if refusal is not None:
            return refusal
    path = file_in(data_folder)
    with _switch:
        if not closed(data_folder):
            return Result(attempted=1)
        _switched(data_folder, False, by, address)
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError as e:
            raise Unavailable("The public address's switch cannot be removed (%s)." % type(e).__name__) from e
    logger.info("The public address was opened again.")
    alerts.tell(alerts.ADDRESS_OPENED)
    return Result(attempted=1, changed=1)


def settle(data_folder):
    """At a server's start: a public address found closed is closed again with its own sentence, so a close a crash cut
    between the file and the accounts write ends what it left. Nothing when open; a write that fails is logged, and
    the address stays closed."""
    if not closed(data_folder):
        return None
    try:
        return close(data_folder, sentence(data_folder))
    except Unavailable as e:
        logger.warning("The public address is closed; its sessions could not be ended at this start: %s", e)
        return None
