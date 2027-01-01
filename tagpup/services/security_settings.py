"""The security values the admin may change, each within its bounds: the one place their value, default and bounds live
(docs/plans/security-page.md, "The mechanisms" and "What holds"; the owner's answers Q1 to Q4, 2026-12-31).

- **The file**: FILE beside the home's accounts file, a JSON object of `version` and, by each value's key, a whole
  number: a length's seconds, a count's number; a value at its default is not in it. Written whole and renamed into place (`write`), its one caller
  accounts.change_security_value, which writes the account event and tells the phone. Each reader names the home by its
  accounts file, as every accounts function is given its path: one process a door, each reading the file of its own home.
- **Read at use** (`value`): every reader asks when it acts, never a copy taken at import. The file is read again only
  when its modification time or size changed (one stat a read, as public_door's switch), and what it holds is checked at
  every read by the same rules as the write: an entry unknown, of the wrong type (a bool, a float, a string) or out of
  bounds is ignored and listed (`read`), its default holding, never clamped; a rule across values broken (IN_ORDER) puts
  every value of it back to its default; a value given among a few (a public link's default, LINK_LIFETIMES) is one of
  them. A file that is not there: every default. A file that cannot be read or is not
  an object: the values last read well kept (at a start, none: every default), a warning logged and told once
  (`when_unreadable`, set by tagpup.services.alerts), the trouble said (`read`) until it reads well again. Never
  Unavailable to a reader: a session check that refused would lock the owner out. Windows refuses a rename over the
  file while a reader holds it open, and a reader's open while the rename is under way: each waits the other out
  (`_while_held`), so neither is a refused change nor trouble told; a file held for longer is waited on once.
- **Only tightening** (the owner's answer Q2): each value's most is its default, read when asked, so a test that needs a
  value below its bounds patches the default here, the one seam. The one exception is the phone's alert budget, whose
  most is above its default (PER_HOUR_MOST, PER_DAY_MOST, Q2's "3 to 10 [5]" and "10 to 40 [20]"): more alerts loosen
  nothing. Its least is above 0: none would silence the phone.

Imports only tagpup.core; every reader imports it: tagpup.services.accounts (the sessions and invites),
link_tokens, share_links and sources.drop (the links), usage, days_changes and alerts (the alarms), and
security_values (the catalogue) (docs/plans/security-page.md).
"""
import datetime
import json
import logging
import os
import threading
import time
from typing import Dict, NamedTuple, Optional, Tuple

from tagpup.core import durations
from tagpup.core.result import Unavailable

logger = logging.getLogger(__name__)

#: The file beside the accounts file (the owner's answer Q1).
FILE = "security-settings.json"
VERSION = 1
HOUR = datetime.timedelta(hours=1)
DAY = durations.DAY

#: The defaults, each the most its value may be set to but the alert budget's. A contributor's or an admin's session, sliding.
SHORT_SESSION = datetime.timedelta(hours=12)
#: A viewer's session, and anyone's who asked to stay signed in, sliding.
LONG_SESSION = datetime.timedelta(days=30)
#: The most a session lives from its sign-in, however often it is used (owner, 2026-12-11).
MOST_SESSION = datetime.timedelta(days=90)
#: How long an invite works, once.
INVITE_LIFETIME = datetime.timedelta(days=7)
#: The lifetimes a public link may be given besides none (until it is revoked), the Share sheet's choices: fixed, and
#: tagpup.services.share_links.EXPIRY_DAYS is made of them.
LINK_LIFETIMES = (DAY, 7 * DAY, 30 * DAY)
#: A public link's lifetime unless another is chosen: one of LINK_LIFETIMES (tagpup.services.share_links.default_days).
LINK_DEFAULT = 30 * DAY
#: The longest a link someone other than the admin gives may last (tagpup.services.link_tokens.may_give).
SHARER_LONGEST = 30 * DAY
#: The longest a drop link may stay open, from now (tagpup.services.sources.drop).
DROP_LONGEST = 30 * DAY
#: Past this many distinct photos sent whole in a day to one person or link, the owner's phone is told, once that day
#: (tagpup.services.usage; owner, 2026-12-30, Q-H11: "Alert only, never refuse"). Below usage.MOST_LOUD, the louder
#: mark, as its most is.
MOST_FULL = 500
#: Past this many distinct things of any view in a day, the same (owner, 2026-12-30: "Yes, count and alert").
MOST_VIEWS = 3000
#: A person's changes touching more photos than this in one day are told to the owner's phone
#: (tagpup.services.days_changes). The busiest day of photos changed by a person, over the six libraries, was 137
#: (counted 2026-12-31).
MANY_PHOTOS_A_DAY = 500
#: The most alerts of one kind the phone is sent in an hour and in a day (tagpup.services.alerts' budget).
PER_HOUR = 5
PER_DAY = 20
#: The most the alert budget may be raised to: more alerts loosen nothing (the owner's answer Q2).
PER_HOUR_MOST = 10
PER_DAY_MOST = 40


class Editable(NamedTuple):
    """A value that may be changed: the constant of this module holding its default (its most unless `most` names
    another), its least, the step it is set in, what a sentence calls it, the few it is one of or None, and the constant
    holding its most where that is not its default (the alert budget's) or None. A length's least and step are
    timedeltas, a count's whole numbers."""
    default: str
    least: object
    step: object
    called: str
    among: Optional[tuple] = None
    most: Optional[str] = None


#: Each editable value by its key, the catalogue's (tagpup.services.security_values) and the file's.
EDITABLE = {
    "short_session": Editable("SHORT_SESSION", HOUR, HOUR, "an admin's or a contributor's session"),
    "long_session": Editable("LONG_SESSION", DAY, DAY, "a session that stays signed in"),
    "most_session": Editable("MOST_SESSION", 7 * DAY, DAY, "the longest session"),
    "invite_lifetime": Editable("INVITE_LIFETIME", DAY, DAY, "an invite"),
    "link_default_days": Editable("LINK_DEFAULT", DAY, DAY, "a public link's lifetime unless another is chosen",
                                  LINK_LIFETIMES),
    "sharer_days": Editable("SHARER_LONGEST", DAY, DAY, "the longest link someone other than the admin makes"),
    "drop_most_days": Editable("DROP_LONGEST", DAY, DAY, "the longest a drop link stays open"),
    "most_full": Editable("MOST_FULL", 50, 1, "the day's mark of full-size photos one person or link takes"),
    "most_views": Editable("MOST_VIEWS", 300, 1, "the day's mark of things one person or link views"),
    "many_photos_a_day": Editable("MANY_PHOTOS_A_DAY", 50, 1, "the day's mark of photos one contributor's changes touch"),
    "per_hour": Editable("PER_HOUR", 3, 1, "the phone's alerts of one kind in an hour", most="PER_HOUR_MOST"),
    "per_day": Editable("PER_DAY", 10, 1, "the phone's alerts of one kind in a day", most="PER_DAY_MOST"),
}
#: The rules across values: each tuple's values, in order, each at most the next.
IN_ORDER = (("short_session", "long_session", "most_session"),)

UNKNOWN = "not a value changed here"
NOT_WHOLE = "not a whole number"
OUT_OF_ORDER = "back to its default: %s is at most %s, and %s at most %s"
TROUBLE = "The security settings file %s: the values read before it hold, or the defaults."


class Bounds(NamedTuple):
    least: object
    most: object
    step: object
    among: Optional[tuple]


class Read(NamedTuple):
    """What holds now: `values` every editable value (a length a timedelta, a count a whole number), `set_here` the keys the file sets, `ignored` each
    (key, why) the file holds but does not set, `trouble` why the file cannot be read now, or None."""
    values: Dict[str, datetime.timedelta]
    set_here: frozenset
    ignored: Tuple[Tuple[str, str], ...]
    trouble: Optional[str]


class Written(NamedTuple):
    """A write's answer: `refused` why it was not made, else None and `was` the value before it."""
    refused: Optional[str]
    was: Optional[datetime.timedelta]


#: How long a rename over the file or a read of it waits out another handle on it (`_while_held`).
HELD_WAIT = 1.0

_lock = threading.Lock()
_write_lock = threading.Lock()
#: The last good read of each file, by its stamp: {file: (stamp, entries)}; a stamp None for a file not there.
_kept = {}
#: Each file that cannot be read now: {file: (its stamp, or None where it has none; why; whether it is read again
#: only once the stamp changes: true of content that is no object, false of a file that could not be opened)}.
_trouble = {}
#: What tells the phone the file cannot be read (when_unreadable): None where nothing is set to.
_tell = [None]


def beside(accounts_file):
    """The security file of the home whose accounts file is `accounts_file`."""
    return os.path.join(os.path.dirname(os.path.abspath(accounts_file)), FILE)


def when_unreadable(tell):
    """`tell()` is called once each time the file turns unreadable: tagpup.services.alerts sets it to tell the phone."""
    _tell[0] = tell


def default(name):
    return globals()[EDITABLE[name].default]


def bounds(name):
    """`name`'s least, most (its default, read now, or the alert budget's own most), step, and the few it is one of
    (those up to its most) or None."""
    editable = EDITABLE[name]
    most = globals()[editable.most] if editable.most is not None else default(name)
    among = tuple(one for one in editable.among if one <= most) if editable.among is not None else None
    return Bounds(editable.least, most, editable.step, among)


def number(value):
    """`value` as the file writes it: a length its whole seconds, a count itself."""
    return durations.seconds_of(value) if isinstance(value, datetime.timedelta) else value


def change_said(was, now):
    """A change from `was` to `now` as its account event says it: "43200 to 7200 seconds", a count's "500 to 200"."""
    return "%d to %d%s" % (number(was), number(now), " seconds" if isinstance(now, datetime.timedelta) else "")


def _of(name, whole):
    """The value of `name` that the file's whole number `whole` is."""
    return datetime.timedelta(seconds=whole) if isinstance(default(name), datetime.timedelta) else whole


def _said(value):
    return durations.said(value) if isinstance(value, datetime.timedelta) else "{:,}".format(value)


def _whole(step):
    if not isinstance(step, datetime.timedelta):
        return "numbers"
    return next(more for size, _one, more in durations.UNITS if size == durations.seconds_of(step))


def _out_of_bounds(name, whole):
    """Why the file's whole number `whole` is no value of `name`, or None. Asked of the number, never of a length made
    of it first: a number too large for a length is out of bounds, not an error of every read."""
    least, most, step, among = bounds(name)
    called = EDITABLE[name].called.capitalize()
    if among is not None:
        if whole in [number(one) for one in among]:
            return None
        said = [_said(one) for one in among]
        return "%s is %s" % (called, " or ".join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said))
    if number(least) <= whole <= number(most) and not whole % number(step):
        return None
    return "%s is %s to %s, in whole %s" % (called, _said(least), _said(most), _whole(step))


def _checked(entries):
    """(the lengths `entries` set, by key; the (key, why) they hold but do not set), by the rules of the write."""
    lengths, ignored = {}, []
    for key, entry in entries.items():
        if key == "version":
            continue
        if key not in EDITABLE:
            ignored.append((key, UNKNOWN))
        elif type(entry) is not int:   # a bool is an int to isinstance: true is no number of seconds
            ignored.append((key, NOT_WHOLE))
        else:
            why = _out_of_bounds(key, entry)
            if why:
                ignored.append((key, why))
            else:
                lengths[key] = _of(key, entry)
    for rule in IN_ORDER:
        held = [lengths.get(key, default(key)) for key in rule]
        if any(shorter > longer for shorter, longer in zip(held, held[1:])):
            for key in rule:
                if key in lengths:
                    del lengths[key]
                    ignored.append((key, _order_said(rule)))
    return lengths, tuple(ignored)


def _order_said(rule):
    called = [EDITABLE[key].called for key in rule]
    return OUT_OF_ORDER % (called[0], called[1], called[1], called[2])


def _entries(file):
    """The file's object. ValueError when it is not JSON or not an object; OSError when it cannot be read."""
    with open(file, encoding="utf-8") as handle:   # unbounded: the home's own settings file, not a photo
        entries = json.load(handle)
    if not isinstance(entries, dict):
        raise ValueError("is not an object")
    return entries


def _while_held(action):
    """`action()` (a rename over the file, an open of it), tried again while Windows refuses it because another handle
    holds the file (PermissionError), for up to HELD_WAIT: a reader has it open, or a rename over it is under way."""
    deadline = time.monotonic() + HELD_WAIT
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def _troubled(file, stamp, why, until_changed=False):
    """The entries last read well of `file`, now that it cannot be read (`why`); told once as it turns so."""
    with _lock:
        kept = _kept.get(file)
        turned = file not in _trouble
        _trouble[file] = (stamp, TROUBLE % why, until_changed)
        tell = _tell[0]
    if turned:
        logger.warning(TROUBLE, why)
        if tell is not None:
            tell()
    return kept[1] if kept else {}


def _now(file):
    """The entries of `file` in force: read again when its stamp changed, else as last read. A file that could not be
    opened is looked at again by every read, and waited on (`_while_held`) only by the first: held for long, it does
    not hold up every request."""
    try:
        status = os.stat(file)   # unbounded: the home's own settings file, not a photo
    except FileNotFoundError:
        stamp = None
    except OSError as e:
        return _troubled(file, None, "cannot be looked at (%s)" % type(e).__name__)
    else:
        stamp = (status.st_mtime_ns, status.st_size)
    with _lock:
        kept, trouble = _kept.get(file), _trouble.get(file)
    if trouble is None and kept is not None and kept[0] == stamp:
        return kept[1]
    seen = trouble is not None and stamp is not None and trouble[0] == stamp
    if seen and trouble[2]:
        return kept[1] if kept else {}
    try:
        if stamp is None:
            entries = {}
        else:
            entries = _entries(file) if seen else _while_held(lambda: _entries(file))
    except ValueError as e:
        why = e if str(e) == "is not an object" else type(e).__name__
        return _troubled(file, stamp, "is not one (%s)" % why, until_changed=True)
    except OSError as e:
        return _troubled(file, stamp, "cannot be read (%s)" % type(e).__name__)
    with _lock:
        _kept[file] = (stamp, entries)
        was = _trouble.pop(file, None)
    if was is not None:
        logger.info("The security settings file can be read again.")
    return entries


def read(accounts_file):
    """What holds now in the home of `accounts_file` (Read), checked as the write checks."""
    file = beside(accounts_file)
    lengths, ignored = _checked(_now(file))
    with _lock:
        trouble = _trouble.get(file)
    return Read({name: lengths.get(name, default(name)) for name in EDITABLE}, frozenset(lengths), ignored,
                trouble[1] if trouble else None)


def value(name, accounts_file):
    """`name`'s value now in the home of `accounts_file` (a length a timedelta, a count a whole number): the file's,
    checked, else its default."""
    lengths, _ignored = _checked(_now(beside(accounts_file)))
    return lengths.get(name, default(name))


def _refusal(name, length, held):
    """Why `name` may not be `length` while the others are `held`, or None: its kind (a length or a count, as its
    default is), its bounds, then each rule across values."""
    if name not in EDITABLE or type(length) is not type(default(name)):
        return UNKNOWN.capitalize() + "."
    why = _out_of_bounds(name, number(length))
    if why:
        return why + "."
    for rule in IN_ORDER:
        if name not in rule:
            continue
        at = rule.index(name)
        for other in rule[:at]:
            if held[other] > length:
                return "That is shorter than %s, set to %s: change that first." % (
                    EDITABLE[other].called, durations.said(held[other]))
        for other in rule[at + 1:]:
            if held[other] < length:
                return "That is longer than %s, set to %s: change that first." % (
                    EDITABLE[other].called, durations.said(held[other]))
    return None


def _write_file(file, entries):
    """The file written whole beside its final name and renamed over it: a crash leaves the old one or the new one."""
    temporary = "%s.%d.tmp" % (file, os.getpid())
    try:
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(entries, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        _while_held(lambda: os.replace(temporary, file))
    except OSError as e:
        raise Unavailable("The security settings file cannot be written (%s)." % type(e).__name__) from e
    finally:
        if os.path.exists(temporary):   # unbounded: the home's own settings file, not a photo
            os.remove(temporary)


def write(accounts_file, name, length):
    """`name` set to `length` (a length, or a count: as its default is) in the home of `accounts_file`, asked by the rules of every read first (Written): the file
    written whole from the values it sets well and this one, so an entry it ignored goes with the write. Its one caller
    is accounts.change_security_value, inside the accounts file's write, which serializes two servers of a home.
    Unavailable when the file cannot be read (a hand edit is never written over) or written."""
    file = beside(accounts_file)
    with _write_lock:
        try:
            entries = _while_held(lambda: _entries(file))
        except FileNotFoundError:
            entries = {}
        except (OSError, ValueError) as e:
            raise Unavailable(TROUBLE % ("cannot be read (%s)" % type(e).__name__)
                              + " Put it right or remove it, then change the value again.") from e
        lengths, _ignored = _checked(entries)
        held = {key: lengths.get(key, default(key)) for key in EDITABLE}
        why = _refusal(name, length, held)
        if why:
            return Written(why, None)
        lengths[name] = length
        kept = {key: number(held) for key, held in lengths.items() if held != default(key)}
        _write_file(file, dict(kept, version=VERSION))
        with _lock:
            _kept.pop(file, None)
        return Written(None, held[name])
