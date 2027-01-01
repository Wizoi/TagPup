"""Accounts: the people who may sign in, their role in each library, their sessions, invites and the sign-in limits.

The only writer of the accounts file (tagpup.store.accounts; docs/plans/logins-roles-and-public-access.md, "Accounts
and sign-in"). Every write returns a Result whose `changed` is the rows it changed; a refusal is a sentence. A read of
a file that is not there or cannot be read raises tagpup.core.result.Unavailable (a 503), never answers as if there
were no accounts.

What a caller is given: a token (a session's or an invite's) is in a Result's details once, when it is made, and only
its SHA-256 is kept. `session(path, token)` and `person_by_identity` answer a Person or None, read from the file on
every call: a disable, a grant taken away or a sign-out is seen by the next look.

Passwords are scrypt at OWASP's minimum (COST), its parameters stored with the hash and a hash of older ones made
again at the next sign-in. At most two are hashed at once (_HASHING), and the sign-in limits are asked before
hashing: 5 failures of one login from one address in 15 minutes lock that pair for 15 minutes, 20 from one address in
15 minutes refuse that address for an hour; a password sign-in from an address never signed in to its login is also held
by the login's budget of such failures (NEW_ADDRESS_LIMIT) and its door's ceiling (CEILING). The counters are this
process's, in memory; the locks are read back from their events at a restart (`_locks_kept`). Every failure, an unknown
login's too, says FAILED after one hash.

Passkeys (docs/plans/passkeys-and-google-sign-in.md): a person adds and removes their own; one signs in with no login
typed, under the same limits (its person's login, once the passkey names one, and its address) and into the same
`_open_session` as a password; an invite may be accepted with one, and the person then has no password. Each passkey
ceremony is a row of the file (a hashed random id, its purpose and challenge, five minutes, used once), so a restart
between the options and the answer loses nothing and a second answer to one is refused. Whether an answer is good is
tagpup.services.passkeys'.

A provider's sign-in ("Continue with Google", OpenID Connect) is a ceremony of the file too: its state the ceremony's id,
its nonce, PKCE verifier and where to go after kept in the row with the hash of the browser's binding cookie. Whether
the provider vouches for a verified email is the caller's to say (tagpup.web.identity.oidc, through `check`); the
email is matched case-folded to an account, under the address's limit, into the same `_open_session`. An email no account
has asks to join (docs/plans/ask-to-join-with-google.md): a person made with no library, their provider account bound and
`asked_at` set, at most ASKING_LIMIT waiting at once, ASKS_OF_AN_ADDRESS an address a day and ASKS_AN_HOUR from
everyone (`_asks_held`, counted from the file's own ASKED_TO_JOIN events, so two servers count alike), and no session; the admin lets them in (`let_in`) or turns them
away (`disable`). A request is kept ASKING_KEPT, waiting or turned away, then deleted by the next write that asks who
holds an email (`_expire`), and passed over by every read meanwhile. A ceremony begun from an invite's welcome page carries the invite's hash, and its way back binds that
provider account and its email to the invited person, spending the invite in the same write.

No library, no session: `_open_session`, where every way in ends, opens none for a person who is not an admin and holds
no library, answering `_Shut` (WAITING while they ask to join, NO_ACCESS otherwise) instead.
"""
import base64
import contextlib
import datetime
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import threading
import time
import unicodedata
from collections import deque
from dataclasses import dataclass, field, replace
from typing import Dict, NamedTuple, Optional

from tagpup.core import dates, durations
from tagpup.core import library as core_library
from tagpup.core import paths, serving
from tagpup.core.result import CONFIRM, Result, Unavailable
from tagpup.services import alerts, passkeys, security_settings
from tagpup.store import accounts as store
from tagpup.store import db

logger = logging.getLogger(__name__)

VIEWER = "viewer"
CONTRIBUTOR = "contributor"
ADMIN = "admin"
ROLES = (VIEWER, CONTRIBUTOR)

#: The one sentence every failed sign-in answers, whatever failed.
FAILED = "That login and password did not sign you in. Check them, or wait a while and try again."
#: What an invite link that cannot be used any more answers.
INVITE_GONE = "This invite link no longer works: ask for a new one."
#: What the admin's link to add a phone answers once it cannot be used: used, expired, replaced by a newer one, or ended
#: with the admin's ways in (`_ways_in_ended`).
PHONE_LINK_GONE = "This link no longer works: make a new one on My account at the private address."
#: Why a phone link is not taken anywhere but the public door, for the public name: a passkey it made elsewhere would
#: be for the private address's name, uncapped.
PHONE_LINK_AT_THE_PUBLIC_ADDRESS = "This link adds a passkey at the public address only: open it on the phone, as given."
#: Why anyone but an admin makes no phone link: anyone else adds a passkey at the public door directly.
PHONE_LINK_ADMINS_ONLY = "Only an admin makes a link to add a phone."
#: Why the last admin who can sign in is not disabled.
#: Changing one's own email or password asks for the password first, under the sign-in limits (`_confirmed`).
NOT_YOUR_PASSWORD = ("That is not your current password. After a few wrong tries, wait a while before trying again.")
EMAIL_TAKEN = "That email is someone else's already."
EMAIL_CHANGED = "Your email was changed meanwhile: reload the page and try again."
#: Why one with no password may not change their own email: it is their provider's way in, the admin's to change
#: (owner, 2026-12-30, Q-H8), and they have no password to confirm it by.
EMAIL_BY_THE_ADMIN = "Only the admin can change your email: ask them to."
SIGNED_OUT = "You are no longer signed in: sign in again."
LAST_ADMIN = "This is the last admin who can sign in: make another admin first, or accounts are managed from this PC alone."
#: Why a person turned off is given no invite and made no admin: they are turned on first (enable; an asker is let in).
DISABLED = "That person is disabled."

#: How recently a session must have been opened or confirmed to make a way in (confirmed_lately), and the same in words,
#: as every sentence below that states it says it (tagpup.core.durations; never typed: docs/plans/security-page.md).
RECENT_SIGN_IN = datetime.timedelta(minutes=10)
RECENTLY = durations.said(RECENT_SIGN_IN)

#: What adding a passkey while signed in answers when the passkey's answer does not check out (a cancel never posts).
#: A passkey begun past the address's BEGUN_LIMIT, the door's BEGUN_AT_A_DOOR, or while PENDING_CEREMONIES are
#: pending: no login was typed, so not FAILED, and no device is at fault, so not PASSKEY_NOT_ADDED.
BUSY = "Too many passkeys are being started from here just now. Wait a few minutes and try again."
PASSKEY_NOT_ADDED = "That passkey was not added. Try again: if it fails again, the device may not offer passkeys here."
#: Why a passkey is not added by a session that has a way to confirm it is them (confirm_ways) and did not confirm in
#: the last RECENT_SIGN_IN, however lately it was opened (`_passkeys_proven`; owner, 2026-12-30: "always confirm"): a
#: passkey is a way in that outlives Sign out everywhere and a new password. Refused as CONFIRM, so the page asks in
#: place.
CONFIRM_TO_ADD_A_PASSKEY = ("Confirm it's you first: a new passkey is added only in the %s after you confirm "
                            "it's you." % RECENTLY)
#: The same for one of their passkeys removed by the person themselves.
CONFIRM_TO_REMOVE_A_PASSKEY = ("Confirm it's you first: a passkey is removed only in the %s after you confirm "
                               "it's you." % RECENTLY)
#: What either sentence goes on to say to a session whose only way to confirm in place is a passkey (no password it
#: may type): the device in hand may hold no passkey of theirs, and the box that asks shows this sentence with Use a
#: passkey and Cancel only, so the sentence itself names the other way `_passkeys_proven` takes, a new sign-in.
OR_SIGN_IN_AGAIN = " No passkey of yours on this device? Sign out and sign in again, then try this again."
#: Why a session with no way to confirm in place (Google alone; the admin capped at the public door, who signed in
#: there by a passkey) adds or removes no passkey when it was not opened in the last RECENT_SIGN_IN: its sign-in is
#: its confirm (`_passkeys_proven`).
SIGN_IN_AGAIN = ("Sign out and sign in again first: a passkey is added or removed only in the %s after you "
                 "sign in." % RECENTLY)
#: The door a session opened at the public door is recorded with (sessions.door; tagpup.web.auth names the door it
#: answers): the remote door on a port of its own that a proxy open to the internet forwards to (Tailscale Funnel, a
#: tunnel). A session opened there is capped at every door (tagpup.web.auth.Door, Person.capped_here), and the admin
#: comes in there by a passkey alone (`_passkey_only`; owner, 2026-12-12 and 2026-12-18).
PUBLIC_DOOR = "public"


def door_words(door):
    """A door as a person reads it, in an event or a page (DECISIONS 2026-12-25: "address", never "door"). The pages' own
    are web/common/doors.js, which also turns the events written before."""
    return "public address" if door == PUBLIC_DOOR else "private address"


#: What the admin's password or Google sign-in answers at the public door (`_passkey_only`).
ADMIN_BY_PASSKEY = "At this address an admin signs in with a passkey."
#: Why the admin signed in at the public door adds no passkey: a passkey signs in as whoever it belongs to, so one
#: added by a capped session (a cookie stolen on the internet) would be the admin's, uncapped, wherever its name
#: also reaches the private door.
ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS = ("The admin adds a passkey at the private address, not this one: here a "
                                      "session is a contributor's. For a phone here, use Add a phone for the public "
                                      "address on My account at the private address.")
#: Why the admin's session not proven in the last RECENT_SIGN_IN does not set someone's email: an email is a way in
#: (Continue with Google), and a session left open on a shared device must not hand one out. Refused as CONFIRM.
SIGN_IN_TO_SET_AN_EMAIL = ("Confirm it's you first, or sign out and sign in again: an email is set only in the %s "
                           "after you sign in or confirm." % RECENTLY)
#: Why the admin's session not proven lately makes no invite (`invite` with an asker): a new invite resets the person's
#: ways in and hands over the one way in left, the link, so a session taken from the admin must not make one.
SIGN_IN_TO_INVITE = ("Confirm it's you first, or sign out and sign in again: an invite is made only in the %s "
                     "after you sign in or confirm." % RECENTLY)
#: Why a person's last way in is not removed (store.signs_in_without): a passkey of the private address, when they
#: have no password and no other; a phone's passkey for the public door signs in capped, so it is none.
LAST_WAY_IN = "This passkey is your only way to sign in: add another one first."
#: The same, said to an admin who removes another person's.
THEIR_LAST_WAY_IN = ("They have no password and no other passkey of the private address: make them a new invite, or "
                     "turn them off, instead.")
#: Why the admin signed in at the public door removes no passkey of the private address: a session there is a
#: contributor's, and a phone lost while signed in must not take the admin's ways in at the desk away.
#: Why a session capped at the public door is asked no confirm, and its confirm refused before anything is begun or
#: written: what a confirm opens (a passkey, a phone link, an email, the Google client) is the private address's.
CONFIRM_AT_THE_PRIVATE_ADDRESS = ("Here a session is a contributor's: what asks you to confirm it's you is done at the "
                                  "private address.")
#: What a passkey's answer to a confirm that does not check out says (a cancel never posts).
PASSKEY_NOT_CONFIRMED = "That passkey did not confirm it's you. Try again, or use your password."
REMOVE_PASSKEY_AT_THE_PRIVATE_ADDRESS = ("A passkey of the private address is removed there, not here: here a session "
                                         "is a contributor's.")

#: How long an invite works, and a session's lengths (SHORT_SESSION, LONG_SESSION, MOST_SESSION): the admin's to tighten,
#: each read when it is used (tagpup.services.security_settings, docs/plans/security-page.md).
#: How long the admin's link to add a phone works (make_phone_link): fixed, never shortened by them.
PHONE_LINK_LIFETIME = datetime.timedelta(minutes=10)
#: How long a ceremony (a passkey's options until its answer) may take.
CEREMONY_LIFETIME = datetime.timedelta(minutes=5)
#: How long a new passkey is shown to its person as one added lately (`_new_passkeys`): on My account, and in what Sign
#: out everywhere else and a new password answer, since neither ends it.
NEW_PASSKEY_SHOWN = datetime.timedelta(days=7)
#: A session's last sight is written at most this often.
SEEN_EVERY = datetime.timedelta(minutes=1)
EVENTS_KEPT = datetime.timedelta(days=365)
#: The events of recorded viewing (viewing_event): a clear, and recording turned on or off.
VIEWING_CLEARED, RECORDING_ON, RECORDING_OFF = "viewing cleared", "recording on", "recording off"
#: The event of a person or a public link taking past a day's mark (tagpup.services.usage; mark_event): its alert queued.
MARK_PASSED = "passed a day's mark"
#: The event of a security value changed on Admin > Security (change_security_value): its key, what it was and is, who.
SECURITY_VALUE_CHANGED = "security value changed"
#: What the admin at the private address is told who last proved it is them longer ago than RECENT_SIGN_IN.
CONFIRM_TO_CHANGE = ("Confirm it's you first: a security setting is changed only in the %s after you sign in or "
                     "confirm." % RECENTLY)

MIN_PASSWORD = 10
#: The commonest passwords of ten characters or more, refused whatever their case.
COMMON_PASSWORDS = frozenset("""
1234567890 0123456789 0987654321 1111111111 0000000000 1234512345 1q2w3e4r5t 1qaz2wsx3edc qwertyuiop qwerty1234
qwerty12345 asdfghjkl1 password12 password123 password1234 passw0rd12 iloveyou12 abcdefghij abc1234567 abcd123456
letmein123 welcome123 football12 baseball12 sunshine12 princess12 monkey1234 dragon1234 trustno123 changeme12
administrator 12345qwert zaq12wsxcde qazwsxedcr
""".split())


class Cost(NamedTuple):
    """scrypt's parameters, stored with each hash."""
    n: int
    r: int
    p: int


#: OWASP's minimum for scrypt. Tests make it cheap with cheap_hashing_for_tests, and only there.
COST = Cost(2 ** 17, 8, 1)
_SALT_BYTES = 16
_HASHING = threading.BoundedSemaphore(2)


@contextlib.contextmanager
def cheap_hashing_for_tests():
    """FOR TESTS ONLY: scrypt at a cost that takes microseconds, while the block runs. Nothing in tagpup/ calls it
    (tests/test_signing_in.py holds it to that); a test of the real cost hashes once at COST."""
    global COST
    was, COST = COST, Cost(2 ** 4, 1, 1)
    try:
        yield
    finally:
        COST = was


def _scrypt(password, salt, cost):
    """The derived key: scrypt needs 128 * n * r * p bytes, above Python's default limit at OWASP's cost."""
    with _HASHING:
        return hashlib.scrypt(password.encode("utf-8", errors="surrogatepass"), salt=salt, n=cost.n, r=cost.r, p=cost.p,
                              maxmem=256 * cost.n * cost.r * cost.p + (1 << 20), dklen=32)


def _b64(data):
    return base64.b64encode(data).decode("ascii")


def hash_password(password, cost=None):
    """`scrypt$n$r$p$salt$key`, salted, at `cost` (COST)."""
    cost = cost or COST
    salt = secrets.token_bytes(_SALT_BYTES)
    return "scrypt$%d$%d$%d$%s$%s" % (cost.n, cost.r, cost.p, _b64(salt), _b64(_scrypt(password, salt, cost)))


def _cost_of(stored):
    _kind, n, r, p, _salt, _key = stored.split("$")
    return Cost(int(n), int(r), int(p))


def _verifies(password, stored):
    _kind, _n, _r, _p, salt, key = stored.split("$")
    return hmac.compare_digest(_scrypt(password, base64.b64decode(salt), _cost_of(stored)), base64.b64decode(key))


_DECOYS = {}


def _decoy():
    """A hash of nothing anyone types, at today's cost: what an unknown login's password is checked against, so it
    takes the time a wrong password does."""
    if COST not in _DECOYS:
        _DECOYS[COST] = hash_password(secrets.token_urlsafe(16))
    return _DECOYS[COST]


# --- time: UTC instants stored as text; the limits count by the monotonic clock ---

def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _tick():
    return time.monotonic()


def _text(instant):
    return dates.instant(instant)


def _instant(text):
    return datetime.datetime.strptime(text, dates.INSTANT).replace(tzinfo=datetime.timezone.utc)


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --- who someone is ---

@dataclass(frozen=True)
class Person:
    """A person as a caller sees them: their role in each library they are granted (the library's file name,
    case-folded), or admin everywhere; `confirmed_at`, when the session they came by was last proven (session(): the
    later of its opening and its last confirm), else None."""
    id: int
    login: str
    display_name: str
    is_admin: bool
    roles: Dict[str, str] = field(default_factory=dict)
    confirmed_at: Optional[datetime.datetime] = None
    #: Whether that session was confirmed by the person since it was opened (sessions.confirmed_at set: confirm_by_password,
    #: confirm_by_passkey), so `confirmed_at` is that confirm's and not the opening's (`_passkeys_proven`).
    confirmed_in_place: bool = False
    #: The door the session was opened at, as its sign-in named it (sessions.door): a session opened at the public door
    #: is capped at every door (tagpup.web.auth.Door), whichever one its cookie is later presented at.
    door: Optional[str] = None
    #: An admin signed in at the public door (tagpup.web.auth.Door, capped): not an admin there, a contributor in
    #: every library; the admin's powers are the private address's and this PC's (owner, 2026-12-12).
    capped: bool = False
    #: Whether the admin lets this person make public links of their own collections (people.may_share; the admin's
    #: switch on a person's page, set_may_share).
    may_share: bool = False

    @property
    def shares_publicly(self):
        """May this person make, update, see the address of and revoke public links of their own collections: an
        admin, or one the admin allowed (may_share); never an admin capped at the public door, whose powers there are a
        contributor's (owner, 2026-12-12)."""
        return (self.is_admin or self.may_share) and not self.capped

    def role_in(self, library):
        """ADMIN, VIEWER or CONTRIBUTOR in the library of that file name, or None: not granted, so not there."""
        if self.is_admin:
            return ADMIN
        return CONTRIBUTOR if self.capped else self.roles.get(library.casefold())

    def capped_here(self):
        """This person at the public door: an admin as a contributor in every library (capped); anyone else as they are."""
        return replace(self, is_admin=False, capped=True) if self.is_admin else self


def _folded(text):
    """A login or an email as it is stored and looked up: trimmed and case-folded; None stays None."""
    return text.strip().casefold() if text is not None else None


def login_as_kept(login):
    """A login as typed, the way the accounts file keeps it and a change records its maker (tagpup.core.actor): _folded,
    the one rule, for a reader that looks a login up somewhere else (tagpup.services.journal.undo_by)."""
    return _folded(login)


def _person(cursor, row):
    if row is None or row["disabled_at"]:
        return None
    return Person(row["id"], row["login"], row["display_name"], bool(row["is_admin"]),
                  store.grants_of(cursor, row["id"]), may_share=bool(row["may_share"]))


def signed_in_by_door(path):
    """{door: how many sessions opened there are signed in now}; {} only when the file is not there yet (nobody has an
    account), Unavailable when it cannot be read within OWNER_READ_WAIT."""
    if not store.is_there(path):
        return {}
    return store.read(path, _signed_in_by_door, timeout=OWNER_READ_WAIT)


def _signed_in_by_door(cur):
    """signed_in_by_door's count of `cur`'s file: a session counts while it has not ended by its stored end nor by
    today's lengths (_ends), so one a lowered length ended is not counted though nobody used it since."""
    now, lengths, people, counted = _now(), security_settings.read(db.file_of(cur)).values, {}, {}
    for door, person_id, seen, created, keep, *_ in store.open_sessions(cur, _text(now)):
        if person_id not in people:
            people[person_id] = _person(cur, store.person(cur, person_id=person_id))
        person = people[person_id]
        if person is not None and now < _ends(lengths, _instant(seen), _instant(created), person, keep):
            counted[door] = counted.get(door, 0) + 1
    return counted


#: The events of the public address's switch (tagpup.services.public_door), by the admin of `by` or this PC.
PUBLIC_ADDRESS_CLOSED, PUBLIC_ADDRESS_OPENED = "public address closed", "public address opened"
#: The public address's switch, a file beside the accounts file: there, the public address is closed (public_door).
PUBLIC_SWITCH_FILE = "public-address-closed.txt"


def public_switch_in(path):
    """The public address's switch file of the accounts file at `path`: beside it."""
    return os.path.join(os.path.dirname(path), PUBLIC_SWITCH_FILE)


def public_address_closed(path):
    """Is the public address of the accounts file at `path` closed? One stat, never a parse: the switch file there, or
    one that cannot be stat'ed, is closed (a read that fails closes, never opens). Asked by the Door of every request
    there (public_door.closed) and by `_open_session` inside its write, so a sign-in that passed the Door before the
    close opens no session there after the close's accounts write."""
    try:
        os.stat(public_switch_in(path))   # unbounded: the home's own switch file, not a photo
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def public_address_switched(path, closed, by=None, address=None):
    """The one accounts write of the public address's switch: closed, every session opened at the public address
    (PUBLIC_DOOR) ended, expired or not, since one is a contributor's at the private address too (owner, 2026-12-30,
    Q-H2); and its event recorded, PUBLIC_ADDRESS_CLOSED or PUBLIC_ADDRESS_OPENED, unless the newest of the two kept
    says so already and no session ended (a start running a close again records nothing new). Changed: the sessions
    ended; details `recorded`, whether the event was written."""
    result = Result(attempted=1)
    now = _now()
    kind = PUBLIC_ADDRESS_CLOSED if closed else PUBLIC_ADDRESS_OPENED

    def run(conn):
        ended = store.end_sessions_at(conn, PUBLIC_DOOR) if closed else 0
        recorded = bool(ended) or store.newest_of_kinds(conn, (PUBLIC_ADDRESS_CLOSED, PUBLIC_ADDRESS_OPENED)) != kind
        if recorded:
            _event(conn, now, by, kind, address, "%s, %d sessions ended" % (_by(by), ended) if closed else _by(by))
        return ended, recorded
    result.changed, result.details["recorded"] = store.write(path, run)
    return result


def file_in(data_folder):
    """Where the home's accounts file is, given its data folder (tagpup.config.data_dir)."""
    return store.file_in(data_folder)


def is_there(path):
    """Is there an accounts file at `path` (store.is_there)?"""
    return store.is_there(path)


def upgrade(path):
    """The accounts file of an older version brought up to this one, adding tables only: what the remote door asks as
    it starts. The version it was, or None when there was nothing to do; Unavailable when it cannot be read."""
    return store.upgrade(path)


def has_people(path):
    """Has anyone an account? False when the file is not there, not made yet or holds nobody (store.anyone); Unavailable
    when it cannot be read. The one question a first admin is made by: the claim's route and the setup code's mint."""
    return store.anyone(path)


def people(path):
    """Everyone with an account, by login, for Admin, People: dicts of id, login, display_name, email, admin, grants
    ({library file name, case-folded: role}), disabled (when, or None), has_password, passkeys (how many), last_seen (or
    None), email_theirs (they set the email themselves: no provider's way in until the admin sets it) and locked (a
    way in of their own is held now, _held_out: Admin, People says "Locked for a while"), asked (when they asked to
    join, or None: not asking),
    may_share (the admin lets them make public links; an admin always may), last_admin (the last admin who can sign
    in, whom neither Turn off nor the Admin switch may lower: `_last_admin`, asked of each admin in the same read). []
    when the file is not there yet; Unavailable when it cannot be read."""
    if not store.is_there(path):
        return []

    def look(cur):
        rows = store.everyone(cur, _expired_before(_now()))
        return rows, store.every_grant(cur), {row[0] for row in rows if _last_admin(cur, row[0], row[4], row[5])}
    rows, grants, last = store.read(path, look)
    locked = _held_out(path, {row[1]: row[0] for row in rows})
    held = {}
    for person_id, library, role in grants:
        held.setdefault(person_id, {})[library] = role
    return [{"id": row[0], "login": row[1], "email": row[2], "display_name": row[3], "admin": bool(row[4]),
             "disabled": row[5], "has_password": bool(row[6]), "passkeys": row[8], "last_seen": row[7],
             "locked": row[1] in locked, "asked": row[9], "may_share": bool(row[4] or row[10]),
             "last_admin": row[0] in last, "email_theirs": bool(row[11]), "grants": held.get(row[0], {})}
            for row in rows]


def asking(path):
    """How many people are asking to join (an item of Needs attention): asked, not let in, not turned away. Read with
    this PC's owner, in the same read and kept as long (this_pcs_owner): every page's /api/me asks it. 0 when the file
    is not there yet, None when it cannot be read within OWNER_READ_WAIT."""
    return _owner_look(path)[1]


def person_by_identity(path, email=None, login=None):
    """The person an identity add-on names, by email or login, case-folded; None when there is none or they are
    disabled. It never makes an account."""
    if (email is None) == (login is None):
        raise ValueError("name a person by email or by login")
    return store.read(path, lambda cur: _person(cur, store.person(
        cur, email=_folded(email), login=_folded(login))))


#: How long the person this PC acts as is kept before the accounts file is read again (this_pcs_owner): every
#: request at the local door asks it, a page's thumbnails among them. A write of this process lets it go at once.
OWNER_KEPT = 5.0
#: How long that read waits for a lock on the file: a held file costs this PC's request this, never the busy timeout.
OWNER_READ_WAIT = 0.5
_owner_kept = {}
_owner_guard = threading.Lock()


def this_pcs_owner(path):
    """The person this PC acts as (tagpup.web.auth.acting; owner, 2026-12-12): the home's first admin made who is not
    disabled. None when there is none, the file is not there yet, or it cannot be read within OWNER_READ_WAIT
    (logged): this PC unnamed. Kept OWNER_KEPT seconds, or until this process writes an accounts file."""
    return _owner_look(path)[0]


def _owner_look(path):
    """(this PC's owner, how many ask to join), kept OWNER_KEPT seconds or until this process writes an accounts file."""
    home, now, writes = paths.key(path), _tick(), store.writes()
    with _owner_guard:
        kept = _owner_kept.get(home)
    if kept is not None and kept[0] == writes and kept[1] > now:
        return kept[2]
    try:
        found = (None, 0) if not store.is_there(path) else store.read(
            path, lambda cur: (_person(cur, store.first_admin(cur)), store.waiting(cur, _expired_before(_now()))),
            timeout=OWNER_READ_WAIT)
    except Unavailable as e:
        logger.warning("This PC acts as no one: %s", e)
        found = (None, None)
    with _owner_guard:
        _owner_kept[home] = (writes, now + OWNER_KEPT, found)
    return found


# --- what may be written ---

_LOGIN = re.compile(r"^[\w.@-]{1,64}$")
#: Characters a name may not hold: control and format (a right-to-left override would reorder the admin's questions),
#: and line or paragraph separators.
_UNSHOWN = frozenset({"Cc", "Cf", "Zl", "Zp"})


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+$")
NOT_AN_EMAIL = "That email address is not one."


def shown_only(text):
    """`text` without the characters a name may not hold (_UNSHOWN): what a name given elsewhere is kept as, a
    provider's account name or a drop link guest's file name (tagpup.services.sources.drop)."""
    return "".join(c for c in text if unicodedata.category(c) not in _UNSHOWN)


def display_name_refusal(display_name):
    """Why a name a person is shown by is refused, or None: a person's, and a drop link guest's
    (tagpup.services.sources.drop)."""
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name) > 100:
        return "A display name is 1 to 100 characters."
    if any(unicodedata.category(c) in _UNSHOWN for c in display_name):
        return "A display name is letters, digits, spaces and punctuation: no control characters."
    return None


def _person_refusal(login, display_name, email):
    if not _LOGIN.match(login or ""):
        return "A login is 1 to 64 letters, digits, dots, dashes, underscores or @."
    named = display_name_refusal(display_name or "")
    if named is not None:
        return named
    if email is not None and not _EMAIL.match(email):
        return NOT_AN_EMAIL
    return None


def password_refusal(password, login=""):
    """Why a password is refused, or None: at least MIN_PASSWORD characters, not a common one, not the login."""
    if len(password or "") < MIN_PASSWORD:
        return "A password is at least %d characters." % MIN_PASSWORD
    if password.casefold() in COMMON_PASSWORDS or password.casefold() == (login or "").casefold():
        return "That password is too easy to guess: choose another."
    return None


def _library_key(library):
    name = core_library.file_key(library or "")
    return name if name.endswith(".db") and not set(name) & set("/\\:") else None


def _event(conn, now, person_id, kind, address=None, detail=None, door=None):
    """An event written. `door` is a way in's alone ("signed in", "failed", "locked"): the request's own, as the server
    knows it (tagpup.web.auth.door_here)."""
    store.add_event(conn, _text(now), person_id, kind, address, detail, keep_after=_text(now - EVENTS_KEPT), door=door)


def _by(by):
    return "by person %d" % by if by is not None else "by this PC"


def mark_event(path, alert, n, login, link=None):
    """The event of the owner's phone told `alert` (tagpup.services.alerts) of `n` things taken today: by the person of
    `login`, theirs; or, with `link` (a share id), by that public link, nobody's, its detail naming the link and its
    maker `login` ("made by person N", which the page names). Rows written."""
    now = _now()

    def run(conn):
        found = store.person(conn, login=login)
        person_id = found["id"] if found else None   # user action: the admin removed them as their script ran
        said = "%s, %d" % (alert, n)
        if link is None:
            _event(conn, now, person_id, MARK_PASSED, detail=said)
        else:
            made = ", made by person %d" % person_id if person_id is not None else ""
            _event(conn, now, None, MARK_PASSED, detail="%s, through link %d%s" % (said, link, made))
        return 1
    return store.write(path, run)


def change_security_value(path, name, length, person=None, address=None):
    """The one write of a security value the admin may change (tagpup.services.security_settings; docs/plans/
    security-page.md, "The one write"): `name` set to `length` (a length, or a count: as its default is), asked by
    its bounds and the rules across values, the file
    written inside the accounts file's write (two servers of one home, one after the other), then its event
    (SECURITY_VALUE_CHANGED: its key, what it was and is, and who), then the owner's phone told outside every budget, in
    a sentence naming no value (alerts.SECURITY_CHANGED). `person`, the admin at the private address (None for this PC),
    confirms first when they did not lately (unconfirmed, CONFIRM_TO_CHANGE). In the same write every open session's
    and outstanding invite's stored end is brought down to where the new lengths end it (_end_by_today), so what a
    lowered length ended stays ended when it is raised again. A Result: changed 1, or 0 when it was that already (no
    event, nothing told); refused with why; details `told`, whether the alert was queued, and `ended`, how many sessions
    and invites it brought to an earlier end. Unavailable when
    the security file cannot be read or either file cannot be written: nothing changed then but, when the accounts
    file's commit itself fails after the file was renamed, the value without its event."""
    if person is not None:
        refusal = unconfirmed(path, person, CONFIRM_TO_CHANGE)
        if refusal is not None:
            return refusal
    by = person.id if person is not None else None
    now = _now()
    first = {}

    def run(conn):
        written = security_settings.write(path, name, length)
        if written.refused:
            return written.refused
        was = first.setdefault("was", written.was)   # a run again after a busy commit finds the file written already
        if was == length:
            return 0
        first["ended"] = _end_by_today(conn, now)
        _event(conn, now, by, SECURITY_VALUE_CHANGED, address, "%s, %s, %s" % (
            name, security_settings.change_said(was, length), _by(by)))
        return 1
    done = store.write(path, run)
    if isinstance(done, str):
        return Result.refusing(done)
    result = Result(attempted=1, changed=done)
    result.details["told"] = bool(done) and alerts.tell(alerts.SECURITY_CHANGED)
    result.details["ended"] = first.get("ended", 0) if done else 0
    if done:
        logger.info("A security value was changed: %s, %s; %d sessions and invites end sooner.", name, _by(by),
                    result.details["ended"])
    return result


def _end_by_today(conn, now):
    """Every open session's and outstanding invite's stored end brought down to where today's lengths end it (_ends;
    an invite's making + invite_lifetime, _invited), in change_security_value's write: a lowered length's end is then
    the stored one, which a raised length never moves later (it reaches a session at its next touch, _expiry), and
    which the write that spends an invite asks (store.use_invite). A phone link keeps the end it was made with. How
    many rows it brought down."""
    lengths, people, ended = security_settings.read(db.file_of(conn)).values, {}, 0
    for _door, person_id, seen, created, keep, token_hash, stored in store.open_sessions(conn, _text(now)):
        if person_id not in people:
            people[person_id] = _person(conn, store.person(conn, person_id=person_id))
        if people[person_id] is not None:   # a person turned off: their turning off ended their sessions
            ends = _text(_ends(lengths, _instant(seen), _instant(created), people[person_id], keep))
            ended += store.end_session_at(conn, token_hash, ends) if ends < stored else 0
    for token_hash, created, stored in store.open_invites(conn, _text(now), store.INVITE):
        ends = _text(_instant(created) + lengths["invite_lifetime"])
        ended += store.end_invite_at(conn, token_hash, ends) if ends < stored else 0
    return ended


def viewing_event(path, kind, detail=None, by=None, address=None):
    """An event of what is recorded of people's viewing (tagpup.services.usage): `kind` VIEWING_CLEARED, RECORDING_ON or
    RECORDING_OFF, with `detail` of what was done, the person the admin of person id `by` who did it (None: this PC's
    door, no person, its detail ending "by this PC"). Rows written."""
    now = _now()

    def run(conn):
        _event(conn, now, by, kind, address, detail if by is not None else "%s, %s" % (detail, _by(by)) if detail else _by(by))
        return 1
    return store.write(path, run)


def _expired_before(now):
    """The instant a request to join asked or turned away at or before has expired (ASKING_KEPT)."""
    return _text(now - ASKING_KEPT)


def _expire(conn, now):
    """Every request to join past ASKING_KEPT deleted with its rows (store.expire_askers), in the caller's write: the
    write of a request, of a Let in, of each change about one person (_change), so none lets in or brings back an expired
    request, and of each that asks who holds an email. One event, REQUESTS_EXPIRED, says how many. How many."""
    gone = store.expire_askers(conn, _expired_before(now))
    if gone:
        _event(conn, now, None, REQUESTS_EXPIRED, None, "%d removed, %s after they asked or were turned away"
               % (gone, durations.said(ASKING_KEPT)))
    return gone


def _asks_held(conn, now, address):
    """Is a request to join from `address` held, in `_add`'s write: ASKING_LIMIT waiting, ASKS_AN_HOUR asked in the
    last hour by everyone, or ASKS_OF_AN_ADDRESS in the last day from its address (address_key's). Counted from the
    ASKED_TO_JOIN events of the last day (at most a day's ceiling of them), never from memory: a restart or a second
    server counts the same. An invite is never held by it."""
    if store.waiting(conn, _expired_before(now)) >= ASKING_LIMIT:
        return True
    asked = store.events(conn, kind=ASKED_TO_JOIN, since=_text(now - datetime.timedelta(days=1)))
    hour, key = _text(now - datetime.timedelta(hours=1)), address_key(address)
    return (sum(1 for at, *_ in asked if at >= hour) >= ASKS_AN_HOUR
            or sum(1 for _at, _who, _kind, there, *_ in asked if address_key(there) == key) >= ASKS_OF_AN_ADDRESS)


#: The first admin's refusal once anyone has an account.
FIRST_ADMIN_MADE = "There is an account already: the first admin is made once."


def _add(path, login, display_name, email, is_admin, grants, password, make, by, address, subject=None,
         setup_code=None):
    """A person written. With `subject` (`<provider> <sub>`), one who asks to join by that account: their login `login`
    made unique, refused with a `_Shut` code in details["said"] when the email is someone's already (`waiting` while
    they ask, `turned-away` once disabled) and `full` while the requests are held (_asks_held); details["waiting"]
    how many wait once it is made. A request expired is deleted first (_expire), so its email and login are free again."""
    result = Result(attempted=1)
    login, email = _folded(login or ""), _folded(email) or None
    why = _person_refusal(login, display_name, email) or (password_refusal(password, login) if make else None)
    keys = {}
    for library, role in (grants or {}).items():
        if _library_key(library) is None or role not in ROLES:
            why = why or "A grant is a library's file name and viewer or contributor."
        keys[_library_key(library)] = role
    if why:
        result.refuse(why)
        return result
    hashed = hash_password(password) if make else None
    now = _now()
    told = {}

    def add(conn):
        if make and store.count_people(conn):
            return FIRST_ADMIN_MADE
        # The setup code spent in the write that found nobody: nothing after it refuses, so it is spent only by the
        # claim that makes the admin, or one whose commit then fails (the next start mints another).
        if setup_code is not None and not _SETUP.burn(setup_code):
            return SETUP_CODE_REFUSED
        _expire(conn, now)
        made = login
        if subject is not None:
            row = store.person(conn, email=email)   # two sign-ins of one new account at once: the second reads the first's
            if row is not None:
                return _Shut("turned-away" if row["disabled_at"]
                             else "waiting" if store.asked_at(conn, row["id"]) else "failed")
            if _asks_held(conn, now, address):
                return _Shut("full")
            made = store.free_login(conn, login)
        elif store.person(conn, login=login) or (email and store.person(conn, email=email)):
            return "That login or email is someone's already."
        person_id = store.add_person(conn, made, email, display_name.strip(), is_admin, _text(now), hashed, subject)
        for library, role in keys.items():
            store.set_grant(conn, person_id, library, role)
        if subject is None:
            _event(conn, now, person_id, "added", address, ("admin " if is_admin else "") + _by(by))
        else:
            _event(conn, now, person_id, ASKED_TO_JOIN, address, "by %s" % subject.partition(" ")[0])
            told["waiting"] = store.waiting(conn, _expired_before(now))
        return person_id
    answer = store.write(path, add, make=make)
    if isinstance(answer, _Shut):
        result.refuse(SAID[answer.code])
        result.details["said"] = answer.code
    elif isinstance(answer, str):
        result.refuse(answer)
    else:
        result.changed = 1
        result.details.update(person_id=answer, made_at=_text(now), **told)
    return result


def make_first_admin(path, login, display_name, password, email=None, code=None, address=None):
    """The first account, an admin with a password, making the accounts file when it is not there. Refused once anyone
    has an account. Details: person_id, made_at. With `code` (the private address's claim in a container), only by the
    setup code this server printed: compared, and a wrong one counted, before the password is hashed or judged; burned
    in the write that finds nobody has an account, so two claims at once make one admin. `address` is the claim's, kept
    in the "added" event."""
    if code is not None and not _SETUP.holds(code):
        result = Result(attempted=1)
        result.refuse(SETUP_CODE_REFUSED)
        return result
    return _add(path, login, display_name, email, True, None, password, True, None, address, setup_code=code)


# ---- The first admin by a setup code (docs/plans/linux-install.md, "The setup code", Q11) --------------------------

#: A setup code's length in bits; how long it works from the server's start; the wrong codes that end it until the
#: server starts again (counted from everyone: behind the sidecar an address may be missing or shared).
SETUP_CODE_BITS = 128
SETUP_CODE_LIFETIME = datetime.timedelta(hours=1)
SETUP_CODE_ATTEMPTS = 10
#: Every failure of a claim by code, at the remote door: wrong, past its time, ended by wrong codes, or never printed
#: alike, so a stranger learns nothing of the house; what to do, no length and no count (contract row 115).
SETUP_CODE_REFUSED = "That setup code does not work. Restart TagPup for a new one: it prints it in its log."
#: Why a server printed none, in its log: nothing of a code in it.
NO_CODE_ACCOUNTS = "No setup code: someone has an account in this home, so the admin signs in as before."
NO_CODE_LIBRARY = ("No setup code: this home holds a library, so the first admin is made on this PC itself "
                   "(docker exec).")
NO_CODE_DOOR = ("No setup code: TAGPUP_REMOTE_HOSTS names no private address to claim it at, so the first admin is "
                "made on this PC itself (docker exec).")
NO_CODE_UNREAD = "No setup code: the home's data folder could not be read (%s)."
NO_CODE_ACCOUNTS_UNREAD = ("No setup code: the home's accounts file could not be read (%s), so the first admin is made "
                           "on this PC itself (docker exec).")


def _digest(code):
    return hashlib.sha256(code.strip().encode("utf-8")).digest()


class _SetupCode:
    """The one setup code of this process, in its memory only: its SHA-256, when it ends, and the wrong codes counted
    (a count of its own, in none of the sign-in limits). Never written to the home; a restart mints another."""

    def __init__(self):
        self._lock = threading.Lock()
        self._held, self._ends, self._wrong = None, None, 0

    def mint(self):
        code = secrets.token_urlsafe(SETUP_CODE_BITS // 8)
        with self._lock:
            self._held, self._ends, self._wrong = _digest(code), _tick() + SETUP_CODE_LIFETIME.total_seconds(), 0
        return code

    def forget(self):
        with self._lock:
            self._held, self._ends, self._wrong = None, None, 0

    def _matches(self, code):
        """Is `code` the live code? Compared in constant time against a code's digest whether or not one is live."""
        given = _digest(code if isinstance(code, str) else "")
        live = self._held is not None and _tick() < self._ends
        return hmac.compare_digest(given, self._held if live else _digest("-")) and live

    def holds(self, code):
        """Is `code` the live code? A wrong one while one is live is counted, and the SETUP_CODE_ATTEMPTS-th ends it."""
        with self._lock:
            if self._matches(code):
                return True
            if self._held is not None and _tick() < self._ends:
                self._wrong += 1
                logger.warning("A wrong setup code was sent (%d of %d).", self._wrong, SETUP_CODE_ATTEMPTS)
                if self._wrong >= SETUP_CODE_ATTEMPTS:
                    self._held = None
                    logger.warning("The setup code ended after %d wrong codes: restart TagPup for a new one.",
                                   SETUP_CODE_ATTEMPTS)
            return False

    def burn(self, code):
        """Spend `code` if it is still the live code: True once, for the claim that spends it."""
        with self._lock:
            if not self._matches(code):
                return False
            self._held = None
            return True


_SETUP = _SetupCode()


def mint_setup_code(data_folder, door_address):
    """As a server starts: a new setup code for the first admin, (the code, None), or (None, why not: a sentence, or
    None outside a container). Minted only in a container (serving.in_a_container), with a private address to claim it
    at (`door_address`), in a home where nobody has an account (has_people: a claim whose write failed leaves a file
    with nobody in it, and the next start mints another) and no library; it replaces the one before, works
    SETUP_CODE_LIFETIME, once. Only its digest is kept, in this process's memory."""
    if not serving.in_a_container():
        return None, None
    if door_address is None:
        return None, NO_CODE_DOOR
    try:
        if has_people(file_in(data_folder)):
            return None, NO_CODE_ACCOUNTS
    except Unavailable as error:
        return None, NO_CODE_ACCOUNTS_UNREAD % error   # another version's file (an older release installed), or not one
    try:
        names = os.listdir(data_folder)   # unbounded: the home's data folder, not a photo's
    except FileNotFoundError:
        names = []   # a new home: nothing made in it yet
    except OSError as error:
        return None, NO_CODE_UNREAD % error
    # A library is a .db file of the data folder, as the release judges a home's (tagpup.deploy.release.libraries_judged).
    if any(name + ".db" in names for name in core_library.picker_names(names, False)):
        return None, NO_CODE_LIBRARY
    return _SETUP.mint(), None


def setup_code_said(code, door_address):
    """The one line a server prints its setup code in: where to paste it, how long it works and how many wrong codes
    end it, each from its constant."""
    return ("TagPup: the setup code for the first admin is %s . Open %s/signin#setup and paste it within %s, with the "
            "admin's login and password. It works once; %d wrong codes end it, and a restart prints a new one."
            % (code, door_address, durations.said(SETUP_CODE_LIFETIME), SETUP_CODE_ATTEMPTS))


def forget_setup_code():
    """The setup code forgotten, as a restart does (tests)."""
    _SETUP.forget()


def add_person(path, login, display_name, email=None, grants=None, is_admin=False, by=None, address=None):
    """A person added with no password yet (an invite gives them one) and their role per library ({file name: role}).
    `by` is the admin's person id, None for this PC. Details: person_id."""
    return _add(path, login, display_name, email, is_admin, grants, None, False, by, address)


def _change(path, person_id, change, by, address):
    """A write about one person who must be there, one whose request expired deleted first (_expire): `change(conn,
    now)` -> rows changed, or a refusal sentence."""
    result = Result(attempted=1)
    now = _now()

    def run(conn):
        _expire(conn, now)
        if store.person(conn, person_id=person_id) is None:
            return "There is no such person."
        return change(conn, now)
    answer = store.write(path, run)
    if isinstance(answer, str):
        result.refuse(answer)
    else:
        result.changed = answer
    return result


def set_grant(path, person_id, library, role, by=None, address=None):
    """The person's role in the library of that file name set to VIEWER or CONTRIBUTOR, or taken away (None). A role
    given to one asking to join ends their asking in the same write (one who asks holds no library), as Let in does,
    but a turned-away one stays disabled."""
    key = _library_key(library)
    if key is None or role not in ROLES + (None,):
        result = Result(attempted=1)
        result.refuse("A grant is a library's file name and viewer or contributor.")
        return result

    def change(conn, now):
        changed = store.set_grant(conn, person_id, key, role)
        if changed:
            ended = role is not None and store.let_in(conn, person_id, enable=False)
            _event(conn, now, person_id, "role changed", address, "%s %s %s%s" % (
                key, role or "removed", _by(by), ", no longer asking to join" if ended else ""))
        return changed
    return _change(path, person_id, change, by, address)


def still_shares(path, login, library):
    """May the person of `login` make a public link in the library of that file name now: not disabled, the admin or
    allowed (may_share), and holding a role there. What every request for a link they made asks
    (share_links.lookup), so a link stops answering once its maker is disabled, loses the library or the switch, and
    answers again if it is given back. False for a login nobody has."""
    key = _library_key(library)

    def look(cur):
        who = _person(cur, store.person(cur, login=_folded(login)))
        return who is not None and who.shares_publicly and key is not None and who.role_in(key) is not None
    return store.read(path, look)


#: Why the switch was refused for an admin: an admin always may make public links (Person.shares_publicly).
ADMIN_ALWAYS_SHARES = "An admin always may make public links."
NOT_A_SWITCH = "May share is true or false."


def set_may_share(path, person_id, may, by=None, address=None):
    """Whether the person may make public links of their own collections (Person.shares_publicly) set, `may` True or
    False, with an event. Refused for an admin, who always may. A link they made stops answering while it is off
    (still_shares) and answers again when it is turned back on. Changed: 0 when it already was so."""
    if not isinstance(may, bool):
        return Result.refusing(NOT_A_SWITCH)

    def change(conn, now):
        if store.person(conn, person_id=person_id)["is_admin"]:
            return ADMIN_ALWAYS_SHARES
        changed = store.set_may_share(conn, person_id, may)
        if changed:
            _event(conn, now, person_id, "public links allowed" if may else "public links taken away", address, _by(by))
        return changed
    return _change(path, person_id, change, by, address)


#: What the Admin switch answers for a value that is not true or false.
NOT_AN_ADMIN_SWITCH = "Admin is true or false."
#: Why one who asked to join and was not let in is not made an admin: one who asks is never an admin (remove_request
#: removes no admin; Users lists them apart, with Let in), so they are let in first.
LET_IN_FIRST = "They asked to join and are not let in yet: let them in first."


def _last_admin(conn, person_id, is_admin, disabled_at):
    """Is the person the last admin who can sign in (LAST_ADMIN): an admin, not disabled, and no other admin who is not
    disabled holds a password or a passkey. The one rule disable and set_admin ask inside the write that would lower
    them, so two admins doing so to each other at once leave one; people() asks it to show Admin, People."""
    return bool(is_admin) and not disabled_at and not store.admins_who_sign_in(conn, person_id)


def _ways_in_ended(conn, person_id):
    """Every session of the person ended and their unused phone link (make_phone_link) with them, in the caller's
    write: what lowering, disabling, a new invite and Sign out everywhere end. How many sessions ended."""
    store.replace_invites(conn, person_id, None, None, None, store.PHONE_LINK)
    return store.end_sessions_of(conn, person_id)


def set_admin(path, person_id, is_admin, by=None, address=None):
    """The person made an admin, `is_admin` True, or no longer one, False (owner, 2026-12-19), in one write: their
    sessions end in it, so they sign in again as what they now are (an admin's shorter session; at the public door a
    passkey alone, `_passkey_only`), and its event says who did it and how many sessions ended. One lowered keeps the
    roles they held before; once the write has committed, each of their connected accounts is removed
    (_connections_ended). Refused for the last admin who can sign in (LAST_ADMIN; an admin may lower themselves while
    another can sign in), for one asking to join (LET_IN_FIRST) and for one turned off raised (DISABLED), nothing
    removed then. Changed: 0, nothing written, when it already was so."""
    if not isinstance(is_admin, bool):
        return Result.refusing(NOT_AN_ADMIN_SWITCH)

    def change(conn, now):
        row = store.person(conn, person_id=person_id)
        if bool(row["is_admin"]) == is_admin:
            return 0
        if is_admin and store.asked_at(conn, person_id):
            return LET_IN_FIRST
        if is_admin and row["disabled_at"]:
            return DISABLED
        if not is_admin and _last_admin(conn, person_id, row["is_admin"], row["disabled_at"]):
            return LAST_ADMIN
        changed = store.set_admin(conn, person_id, is_admin)
        ended = _ways_in_ended(conn, person_id)
        _event(conn, now, person_id, "made admin" if is_admin else "admin taken away", address,
               "%s, %d sessions ended" % (_by(by), ended))
        return changed
    result = _change(path, person_id, change, by, address)
    if result.changed and not is_admin:
        _connections_ended(path, person_id, by, address, result)
    return result


def _connections_ended(path, person_id, by, address, result):
    """Each connected account of the person, lowered or turned off by a write that has committed, removed
    (connected_accounts.remove_every: revoked at the service where it can be, its token dropped whatever the service
    answers; owner, 2026-12-20), never inside the accounts write, and an event saying how many and which revocations the
    service did not confirm. result.details["connections_removed"]: how many. A gather file that cannot be read or
    written leaves them, said in the event and the log: usable by no one meanwhile, since a connection is read only by
    its own admin, which they no longer are."""
    from tagpup.services import connected_accounts   # it reaches this module: whose account a connection is
    try:
        ended = connected_accounts.remove_every(store.home_of(path), person_id)
        result.details["connections_removed"] = ended.changed
        if not ended.attempted:
            return
        not_revoked = ended.details["not_revoked"]
        detail = "%d removed, %s%s" % (ended.changed, _by(by), "; the service did not confirm the revocation of "
                                       "connection %s" % ", ".join(map(str, not_revoked)) if not_revoked else "")
    except Unavailable as e:
        logger.warning("The connected accounts of a person lowered or turned off were not removed: %s", e)
        result.details["connections_removed"] = 0
        detail = "not removed, the gather file could not be read: %s, %s" % (e, _by(by))
    store.write(path, lambda conn: _event(conn, _now(), person_id, "connected accounts removed", address, detail))


def set_email(path, person_id, email, by=None, address=None, asker=None):
    """The person's email set, trimmed and case-folded: the one a provider's sign-in matches; an empty one removes it,
    and with it their way in by a provider (a new invite leaves an email the admin set, so this is how the admin takes
    it away). Setting it, even to the one it was, forgets the provider account that first signed in by it, so another
    account holding the address now may sign in, and makes an email the person set themselves the admin's
    (store.SET_BY_THEMSELVES), a provider's way in again. Refused for one that is not an address, or is someone else's, and
    SIGN_IN_TO_SET_AN_EMAIL as CONFIRM when `asker`, the admin's Person at the remote door (None for this PC), was not
    proven in the last RECENT_SIGN_IN (`unconfirmed`). The event names the domain the email was at. Changed: 0 when it already was so, with no
    provider account to forget."""
    email = _folded(email if isinstance(email, str) else "") or None
    if email is not None and not _EMAIL.match(email):
        return Result.refusing(NOT_AN_EMAIL)
    refusal = unconfirmed(path, asker, SIGN_IN_TO_SET_AN_EMAIL) if asker is not None else None
    if refusal:
        return refusal

    def change(conn, now):
        was = store.person(conn, person_id=person_id)
        if was["email"] == email and store.subject_of(conn, person_id) is None:
            return 0
        if email is not None and was["email"] != email:
            if store.person(conn, email=email) is not None:
                return EMAIL_TAKEN
        changed = store.set_email(conn, person_id, email)
        kind = "email removed" if email is None else "email changed" if was["email"] != email else "email set again"
        domain = was["email"].rpartition("@")[2] if was["email"] else None
        _event(conn, now, person_id, kind, address, "%s, was %s" % (_by(by), "at " + domain if domain else "none"))
        return changed
    return _change(path, person_id, change, by, address)


def disable(path, person_id, by=None, address=None):
    """The person may no longer sign in: their sessions end and their invite no longer works, and once the write has
    committed each of their connected accounts is removed (_connections_ended). Refused for the last admin who can sign
    in (LAST_ADMIN): asked in the write, so two admins disabling each other at once leave one; nothing removed then."""
    def change(conn, now):
        found = store.person(conn, person_id=person_id)
        if _last_admin(conn, person_id, found["is_admin"], found["disabled_at"]):
            return LAST_ADMIN
        return _turned_off(conn, now, person_id, address, _by(by))
    result = _change(path, person_id, change, by, address)
    if result.changed:
        _connections_ended(path, person_id, by, address, result)
    return result


def _turned_off(conn, now, person_id, address, detail):
    """The person turned off in the caller's write: their sessions and invite ended, the event `disabled` saying
    `detail`. What Turn off and Turn away do, one person or every one waiting (turn_away_waiting). Rows changed: 0 when
    they were off already."""
    changed = store.disable(conn, person_id, _text(now))
    if changed:
        _ways_in_ended(conn, person_id)
        store.replace_invites(conn, person_id, None, None, None, store.INVITE)
        _event(conn, now, person_id, "disabled", address, detail)
    return changed


#: Why Turn away all waiting was refused: it names the newest request the page listed.
TURN_AWAY_WHICH = "Say which requests: \"through\", the newest \"asked\" the list gave."


def turn_away_waiting(path, through, by=None, address=None):
    """Every request to join waiting (store.waiting_through) that asked at `through` or before, the newest `asked` the
    admin's page listed, turned away in one write, each as Turn away turns one away (_turned_off, its own event); one
    asked after the page was read stays waiting. One who asks is never an admin, so no connected account is theirs to
    remove. Refused TURN_AWAY_WHICH for a `through` that is not an instant. Changed: how many (0 when none waits)."""
    try:
        _instant(through)
    except (TypeError, ValueError):
        return Result.refusing(TURN_AWAY_WHICH)
    now = _now()

    def run(conn):
        _expire(conn, now)
        return sum(_turned_off(conn, now, person_id, address, "%s, with every request waiting" % _by(by))
                   for person_id in store.waiting_through(conn, _expired_before(now), through))
    result = Result(attempted=1)
    result.changed = store.write(path, run)
    return result


def enable(path, person_id, by=None, address=None):
    """A person turned off may sign in again, by the password, passkeys and email they had: disable leaves those. Their
    ended sessions, invite and connected accounts stay gone. Changed: 0 when they are on already. One who asked to join
    and was turned away is let in (let_in), not turned on: refused."""
    def change(conn, now):
        if store.asked_at(conn, person_id):
            return LET_IN_FIRST
        changed = store.enable(conn, person_id)
        if changed:
            _event(conn, now, person_id, "turned on", address, _by(by))
        return changed
    return _change(path, person_id, change, by, address)


def let_in(path, person_id, grants, by=None, address=None):
    """The person who asked to join let in: their role in each library of `grants` ({library file name: VIEWER or
    CONTRIBUTOR}, at least one) set and their asking ended, in one write; one turned away (asked, then disabled) is let
    in the same way, the turn away undone. Changed: 0, nothing written, when they did not ask or are let in already (a
    second press, another admin) or their request was removed (remove_request) or has expired (ASKING_KEPT: deleted
    in this write, _expire)."""
    keys = {}
    for library, role in (grants.items() if isinstance(grants, dict) else ()):
        keys[_library_key(library) if isinstance(library, str) else None] = role
    if not keys or None in keys or any(role not in ROLES for role in keys.values()):
        return Result.refusing(LET_IN_WHERE)

    now = _now()

    def run(conn):
        _expire(conn, now)
        row = store.person(conn, person_id=person_id)
        if row is None or not store.let_in(conn, person_id):
            return 0
        for library, role in keys.items():
            store.set_grant(conn, person_id, library, role)
        _event(conn, now, person_id, "let in", address, "%s, %s%s" % (
            ", ".join("%s %s" % pair for pair in sorted(keys.items())), _by(by),
            ", turned away before" if row["disabled_at"] else ""))
        return 1
    result = Result(attempted=1)
    result.changed = store.write(path, run)
    return result


#: Why Remove was refused: only a request to join is removed, never a person let in nor an admin.
NOT_A_REQUEST = "Only someone who asked to join and was not let in can be removed."


def remove_request(path, person_id, by=None, address=None):
    """A request to join removed: one who asked, asking or turned away (asked_at set, never let in, never an admin),
    deleted with their sessions, invites, ceremonies, passkeys and grants, so their name and email are kept no longer
    (the privacy page's promise); the event `request removed` names only the domain their email was at. Asking again
    afterwards is a fresh request. Changed: 0, nothing written, when they are gone already (a second press, another
    admin); refused NOT_A_REQUEST for anyone else, a person let in in between among them."""
    now = _now()

    def run(conn):
        row = store.person(conn, person_id=person_id)
        if row is None:
            return 0
        if not store.remove_asker(conn, person_id):
            return NOT_A_REQUEST
        _event(conn, now, person_id, "request removed", address, "was at %s, %s" % (
            (row["email"] or "").rpartition("@")[2] or "none", _by(by)))
        return 1
    answer = store.write(path, run)
    result = Result(attempted=1)
    if isinstance(answer, str):
        result.refuse(answer)
    else:
        result.changed = answer
    return result


def invite(path, person_id, by=None, address=None, asker=None):
    """A one-time invite for the person, good for today's invite lifetime (security_settings, INVITE_LIFETIME), which a
    lowered one shortens at its use (_invited); an earlier one of theirs stops working, and so do their
    password, passkeys, sessions and the provider account bound to them, with an email they set themselves (an email the
    admin set is kept; owner, 2026-12-30): a new invite is how a way in is reset, a lost phone's passkey with it.
    Refused SIGN_IN_TO_INVITE as CONFIRM when `asker`, the admin's Person at the remote door (None for this PC and for a
    person's first invite as they are added), was not proven in the last RECENT_SIGN_IN (`unconfirmed`), as set_email
    is. Details: token (given once), expires_at, admin (whether the person is an admin, whose link is the private
    address's)."""
    refusal = unconfirmed(path, asker, SIGN_IN_TO_INVITE) if asker is not None else None
    if refusal:
        return refusal
    token = secrets.token_urlsafe(32)
    holder = {}

    def change(conn, now):
        row = store.person(conn, person_id=person_id)
        if row["disabled_at"]:
            return DISABLED
        holder["admin"] = bool(row["is_admin"])
        holder["expires_at"] = _text(now + security_settings.value("invite_lifetime", path))
        store.replace_invites(conn, person_id, _token_hash(token), _text(now), holder["expires_at"], store.INVITE)
        store.set_password(conn, person_id, None, _text(now))
        ended = _ways_in_ended(conn, person_id)
        removed = store.remove_passkeys(conn, person_id)
        theirs = store.subject_of(conn, person_id) == store.SET_BY_THEMSELVES
        forgot = store.forget_provider(conn, person_id)
        _event(conn, now, person_id, "invited", address, "%s, %d sessions ended, %d passkeys removed%s" % (
            _by(by), ended, removed, "" if not forgot else ", the email they set removed" if theirs
            else ", the provider account forgotten"))
        return 1
    result = _change(path, person_id, change, by, address)
    if result.ok:
        result.details.update(token=token, expires_at=holder["expires_at"], admin=holder["admin"])
    return result


def sign_out_everywhere(path, person_id, by=None, address=None, asker=None):
    """Every session of the person ended, and their phone link. Changed: how many sessions. Refused as
    `_may_end_others` says when `asker`, the admin's Person at the remote door (None for this PC), is the person: their
    other devices end as My account's Sign out everywhere else ends them; another person's end with nothing asked."""
    refusal = _may_end_others(path, asker) if asker is not None and asker.id == person_id else None
    if refusal:
        return refusal

    def change(conn, now):
        ended = _ways_in_ended(conn, person_id)
        _event(conn, now, person_id, "signed out everywhere", address, "%s, %d sessions" % (_by(by), ended))
        return ended
    return _change(path, person_id, change, by, address)


def _sessions(cur, person_id, token_hash, now):
    """The person's sessions that have not ended at `now`, as sessions_of gives them: past neither their stored end nor
    where today's lengths end them (_ends), so one a lowered length ended is not listed though nobody used it since.
    None for a person turned off, whose sessions their turning off ended."""
    person = _person(cur, store.person(cur, person_id=person_id))
    if person is None:
        return []
    lengths = security_settings.read(db.file_of(cur)).values
    return [{"id": row[0], "created_at": row[1], "last_seen_at": row[2], "expires_at": row[3], "keep": bool(row[4]),
             "door": row[5], "user_agent": row[6], "address": row[7], "yours": bool(row[8])}
            for row in store.sessions_of(cur, person_id, token_hash, _text(now))
            if now < _ends(lengths, _instant(row[2]), _instant(row[1]), person, row[4])]


def sessions_of(path, person_id, token=None):
    """The person's sessions that have not expired, the last seen first: dicts of id, created_at, last_seen_at,
    expires_at, keep, door, user_agent, address, and yours (the session of `token`, who asks)."""
    return store.read(path, lambda cur: _sessions(cur, person_id, _token_hash(token or ""), _now()))


def _another_of_yours(path, person_id, token_hash, session_id, created_at):
    """Is the session of `person_id` named by its id and created_at one that has not expired and is not `token_hash`'s,
    the one asking?"""
    return store.read(path, lambda cur: any(
        not each["yours"] for each in _sessions(cur, person_id, token_hash, _now())
        if (each["id"], each["created_at"]) == (session_id, created_at)))


def end_session(path, person_id, session_id, created_at, by=None, address=None, asker=None, token=None):
    """The one session of the person that sessions_of named (its id and created_at) ended, refused at its next request;
    nothing else of theirs ends (a phone link stays). Refused as `_may_end_others` says when `asker`, the admin's
    Person at the remote door by the session `token` (None for this PC), is the person and the session is another of
    theirs than `token`'s, as end_your_session asks; another person's ends with nothing asked. Changed: 0, and no
    event, when it is gone already (a second press, another admin, a row number used again)."""
    refusal = (_may_end_others(path, asker) if asker is not None and asker.id == person_id and _another_of_yours(
        path, person_id, _token_hash(token or ""), session_id, created_at) else None)
    if refusal:
        return refusal

    def change(conn, now):
        ended = store.end_session_named(conn, person_id, session_id, created_at)
        if ended:
            _event(conn, now, person_id, "signed out", address, "the session opened %s, %s" % (created_at, _by(by)))
        return ended
    return _change(path, person_id, change, by, address)


# --- one's own account: the signed-in person's, by their session (the My account page) ---

def _yours(cur, token_hash, now):
    """The person row of the session `token_hash`, or None: no such session, expired, or the person disabled."""
    row = store.session(cur, token_hash)
    if row is None or now >= _instant(row[2]):
        return None
    found = store.person(cur, person_id=row[0])
    return None if found is None or found["disabled_at"] else found


def your_account(path, token):
    """The signed-in person's own account, by their session token: login, display_name, email, admin, has_password
    (without one their email is the admin's to change: EMAIL_BY_THE_ADMIN) and new_passkeys, those added lately
    (`_new_passkeys`). None when the token is no session."""
    token_hash, now = _token_hash(token or ""), _now()

    def look(cur):
        found = _yours(cur, token_hash, now)
        if found is None:
            return None
        return {"login": found["login"], "display_name": found["display_name"], "email": found["email"],
                "admin": bool(found["is_admin"]), "has_password": bool(found["password_hash"]),
                "new_passkeys": _new_passkeys(cur, found["id"], now)}
    return store.read(path, look)


def _confirmed(path, found, password, address, door, why=None, login=None, ending=None, keys=None):
    """Is `password` the person's own? The one check of a password, a sign-in's and one asked again while signed in:
    `found` their row, or None when no one has the login typed (`login`). Asked under the login's and the address's
    limits (a key locked: False, nothing counted or written), so a session left open on a shared computer is no way to
    guess it; checked against a decoy when there is nothing to check (no such login, disabled, no password), so each
    takes as long. A wrong one is a failed sign-in at `door` in the events, `why` (else which it was). `keys` a password
    sign-in's (sign_in); else it is asked again while signed in, `ending` the token hash of the session that asked,
    counted by the login's key while signed in (whatever the address: _keys) and the address's, and that session is
    ended in the same write when the login locks: a session that guesses is taken to be stolen."""
    keys = keys or _keys(path, found["login"], address, signed_in=True)
    if not _admit(keys, decoy=True):
        return False
    back = _held_back(keys)
    usable = bool(found and found["password_hash"] and not found["disabled_at"]) and not back
    try:
        right = _verifies(password or "", found["password_hash"] if usable else _decoy()) and usable
    except BaseException:
        _settle(keys, failed=True)
        raise
    locked = _settle(keys, failed=not right)
    if not right:
        why = why or ("unknown login" if found is None else "locked, kept across a restart" if back else
                      "disabled" if found["disabled_at"] else "no password yet" if not found["password_hash"] else
                      "wrong password")
        _record_failure(path, found, address, door, why, locked, ending)
    return right


#: What a wrong password asked again while signed in is in the events (_confirmed's `why`).
_ASKED_AGAIN = "wrong password, asked again while signed in"


def _for_yourself(path, token, work):
    """A change to one's own account: `work(found, token_hash)` -> Result, with the session's person row read first;
    refused SIGNED_OUT when the token is no session."""
    token_hash = _token_hash(token or "")
    found = store.read(path, lambda cur: _yours(cur, token_hash, _now()))
    if found is None:
        result = Result(attempted=1)
        result.refuse(SIGNED_OUT)
        return result
    return work(found, token_hash)


def _written(path, run):
    """`run(conn, now)` in one write -> rows changed, or a refusal sentence, as a Result."""
    result, now = Result(attempted=1), _now()
    answer = store.write(path, lambda conn: run(conn, now))
    if isinstance(answer, str):
        result.refuse(answer)
    else:
        result.changed = answer
    return result


def change_your_details(path, token, display_name, email, door, password=None, address=None):
    """The signed-in person's display name and email. A new email is how an identity add-on finds them, so it asks for
    their password first, ends their other sessions (whoever changed it holds the one it was changed from) and its event
    names the old and the new; it is no provider's way in until the admin sets it (store.SET_BY_THEMSELVES), and one
    with no password, who has none to confirm it by, is refused EMAIL_BY_THE_ADMIN, nothing checked or counted
    (owner, 2026-12-30); one someone else has is refused EMAIL_TAKEN, asked in the write, at most TAKEN_LIMIT
    times. An email changed elsewhere meanwhile is refused EMAIL_CHANGED, never written back. Changed: 0 or 1. Details:
    elsewhere_ended."""
    email = _folded(email) or None
    display_name = (display_name or "").strip()

    def work(found, token_hash):
        asked = email != found["email"]
        why = _person_refusal(found["login"], display_name, email)
        if why is None and asked and not found["password_hash"]:
            why = EMAIL_BY_THE_ADMIN
        if why is None and asked and not _confirmed(path, found, password, address, door, _ASKED_AGAIN,
                                                    ending=token_hash):
            why = _still_signed_in(path, token_hash) or NOT_YOUR_PASSWORD
        taken = [(("email taken", paths.key(path), found["login"]), TAKEN_LIMIT)]
        if why is None and asked and not _admit(taken):
            why = NOT_YOUR_PASSWORD   # the lock's own: as many taken emails as wrong passwords
            taken = []
        elif why or not asked:
            taken = []
        if why:
            result = Result(attempted=1)
            result.refuse(why)
            return result
        ended = {"n": 0}

        def run(conn, now):
            row = _yours(conn, token_hash, now)
            if row is None or row["password_hash"] != found["password_hash"]:
                return SIGNED_OUT   # signed out, disabled or reset while the password was checked
            if row["email"] != found["email"]:
                return EMAIL_CHANGED
            if asked and email is not None:
                _expire(conn, now)
                other = store.person(conn, email=email)
                if other is not None and other["id"] != row["id"]:
                    return EMAIL_TAKEN
            changed = store.set_details(conn, row["id"], display_name, email)
            if changed and row["display_name"] != display_name:
                _event(conn, now, row["id"], "details changed", address, "name by themselves")
            if changed and asked:
                ended["n"] = store.end_sessions_of(conn, row["id"], but=token_hash)
                _event(conn, now, row["id"], "email changed", address, "by themselves, from %s to %s, %d other sessions "
                       "ended" % (row["email"] or "none", email or "none", ended["n"]))
            return changed
        try:
            result = _written(path, run)
        except BaseException:
            if taken:
                _settle(taken, failed=False)
            raise
        if taken:
            _settle(taken, failed=result.refused == EMAIL_TAKEN)
        if result.ok:
            result.details["elsewhere_ended"] = ended["n"]
        return result
    return _for_yourself(path, token, work)


def change_your_password(path, token, current, new, door, address=None):
    """The signed-in person's password changed, asked for the current one first; their other sessions end, this one
    stays. Changed: 1. Details: elsewhere_ended, and new_passkeys (`_new_passkeys`), which a new password does not end."""
    def work(found, token_hash):
        why = password_refusal(new, found["login"])
        if why is None and not _confirmed(path, found, current, address, door, _ASKED_AGAIN, ending=token_hash):
            why = _still_signed_in(path, token_hash) or NOT_YOUR_PASSWORD
        if why:
            result = Result(attempted=1)
            result.refuse(why)
            return result
        hashed = hash_password(new)
        ended = {}

        def run(conn, now):
            row = _yours(conn, token_hash, now)
            if row is None or not store.set_password(conn, row["id"], hashed, _text(now), was=found["password_hash"]):
                return SIGNED_OUT   # signed out, disabled, or the password changed meanwhile
            ended["n"] = store.end_sessions_of(conn, row["id"], but=token_hash)
            ended["new_passkeys"] = _new_passkeys(conn, row["id"], now)
            _event(conn, now, row["id"], "password changed", address,
                   "by themselves, %d other sessions ended" % ended["n"])
            return 1
        result = _written(path, run)
        if result.ok:
            result.details.update(elsewhere_ended=ended["n"], new_passkeys=ended["new_passkeys"])
        return result
    return _for_yourself(path, token, work)


def _shown_to_them(sessions):
    """A person's sessions as their own page is given them: the one that asks first, then the last seen; never an
    address, which would tell a stolen session where the others are (the admin's page of a person has it)."""
    return [{key: value for key, value in session.items() if key != "address"}
            for session in sorted(sessions, key=lambda session: not session["yours"])]


def your_sessions(path, token):
    """Where the signed-in person is signed in now, by their session token (_shown_to_them). None when the token is no
    session."""
    token_hash, now = _token_hash(token or ""), _now()

    def look(cur):
        found = _yours(cur, token_hash, now)
        return None if found is None else _shown_to_them(_sessions(cur, found["id"], token_hash, now))
    return store.read(path, look)


#: Why another device of the person is not signed out by a session not proven in the last RECENT_SIGN_IN: a session
#: taken from them must not sign the person out of the devices they would take it back from. Refused as CONFIRM, so
#: the page asks in place; a session capped at the public door, which confirms nothing there, is refused
#: SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE.
CONFIRM_TO_SIGN_OUT_ELSEWHERE = ("Confirm it's you first, or sign out and sign in again: another device is signed out "
                                 "only in the %s after you sign in or confirm." % RECENTLY)
#: The same, said to the admin capped at the public door: no box there, but a new sign-in there is proven as any is,
#: so the phone in hand still signs the other device out (a lost laptop while away from the private address).
SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE = ("Sign out and sign in again here first, or do this at the private address: "
                                       "another device is signed out only in the %s after you sign in, and "
                                       "here nothing asks you to confirm it's you." % RECENTLY)


def _may_end_others(path, asker):
    """Why the signed-in `asker` ends none of their other sessions now, as a refused Result, or None: their session was
    proven in the last RECENT_SIGN_IN (confirmed_lately); else SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE when it is capped, and
    CONFIRM_TO_SIGN_OUT_ELSEWHERE as CONFIRM (`unconfirmed`) otherwise. The one rule every write that ends another
    session of the one asking asks: end_your_session and sign_out_elsewhere (My account), end_session and
    sign_out_everywhere when the admin names themselves (Admin, People); the session one is using is ended freely."""
    if confirmed_lately(asker):
        return None
    if asker.capped:
        return Result.refusing(SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE)
    return unconfirmed(path, asker, CONFIRM_TO_SIGN_OUT_ELSEWHERE)


def end_your_session(path, asker, token, session_id, created_at, address=None):
    """The one session of the signed-in person that your_sessions named (its id and created_at) ended; another than
    `token`'s only when `asker`, the Person `token` is, may end others (_may_end_others), nothing written otherwise.
    Changed: 0, and no event, when it is no session of theirs: ended already, or another person's. Details: sessions,
    theirs now."""
    left = {}

    def work(found, token_hash):
        other = _another_of_yours(path, found["id"], token_hash, session_id, created_at)
        refusal = _may_end_others(path, asker) if other else None
        if refusal:
            return refusal

        def run(conn, now):
            if _yours(conn, token_hash, now) is None:
                return SIGNED_OUT
            named = {(each["id"], each["created_at"]): each
                     for each in _sessions(conn, found["id"], token_hash, now)}.get((session_id, created_at))
            door = named and named["door"]
            ended = store.end_session_named(conn, found["id"], session_id, created_at) if door else 0
            if ended:
                _event(conn, now, found["id"], "signed out", address, "by themselves, %s, signed in at the %s"
                       % ("this device" if named["yours"] else "another device", door_words(door)))
            left["sessions"] = _shown_to_them(_sessions(conn, found["id"], token_hash, now))
            return ended
        result = _written(path, run)
        if result.ok:
            result.details.update(left)
        return result
    return _for_yourself(path, token, work)


def sign_out_elsewhere(path, asker, token, address=None):
    """Every session of the signed-in person but this one ended, when `asker`, the Person `token` is, may end others
    (_may_end_others); nothing written otherwise. Changed: how many. Details: new_passkeys (`_new_passkeys`), which
    signing out does not end."""
    left = {}
    def work(found, token_hash):
        refusal = _may_end_others(path, asker)
        if refusal:
            return refusal

        def run(conn, now):
            if _yours(conn, token_hash, now) is None:
                return SIGNED_OUT
            ended = store.end_sessions_of(conn, found["id"], but=token_hash)
            _event(conn, now, found["id"], "signed out everywhere", address, "by themselves, %d other sessions" % ended)
            left["new_passkeys"] = _new_passkeys(conn, found["id"], now)
            return ended
        result = _written(path, run)
        if result.ok:
            result.details.update(left)
        return result
    return _for_yourself(path, token, work)


# --- sessions ---

def _lifetime(lengths, person, keep):
    """A session's sliding lifetime by role (owner, 2026-12-11, docs/plans/logins-roles-and-public-access.md, question 8),
    of `lengths` (security_settings.read's values): long_session for a viewer, and for anyone whose sign-in asked to stay
    signed in; short_session for an admin or a contributor otherwise. A viewer's invite, which asks no "keep", opens a
    long one."""
    if keep or not (person.is_admin or CONTRIBUTOR in person.roles.values()):
        return lengths["long_session"]
    return lengths["short_session"]


def _ends(lengths, seen, created, person, keep):
    """Where a session last seen at `seen` and opened at `created` ends by today's lengths (security_settings): its
    sliding lifetime on from `seen`, never past most_session from `created`. The one rule of a session's end: written
    when it is opened or seen (_expiry), brought down by a change of a length (_end_by_today) and asked again at each
    use (session), so a lowered length ends what is open at its next request, stays ended when it is raised again, and
    a raised one reaches it at its next touch."""
    return min(seen + _lifetime(lengths, person, keep), created + lengths["most_session"])


def _expiry(path, now, created, person, keep):
    """The stored end of a session seen at `now` (_ends)."""
    return _text(_ends(security_settings.read(path).values, now, created, person, keep))


class _Shut(NamedTuple):
    """No session: what the person is told, by its code (SAID). A way in that was right for a person who may not come
    in (`waiting`, `no-access`, `passkey-only`), or at the public address closed meanwhile (`address-closed`), or a
    request to join or an invite that went no further."""
    code: str


def _passkey_only(is_admin, door, way):
    """Is this way in refused as the admin's at this door: at the public door the admin signs in by a passkey alone,
    never by a password or a provider (owner, 2026-12-18), so the internet guesses no admin's password and a phished
    Google account is no way in. The one rule, asked by `_open_session`, where every way in ends, and by `sign_in`
    before the password is checked."""
    return bool(is_admin) and door == PUBLIC_DOOR and way != "passkey"


def _shut(conn, now, person, door, address, way):
    """Who comes in, the one rule: None when `person` may have a session by `way` at `door`, else the `_Shut` they get:
    a person who is not an admin and holds no library `waiting` while they ask to join (the admin has not let them in),
    else `no-access`, nothing written for it; the admin at the public door by any way but a passkey `passkey-only`
    (`_passkey_only`), its `failed` event written. Asked by `_open_session`, and first by a way in that writes before it
    opens one (`_accept_with_provider`), so the admin's refusal leaves nothing of it."""
    if not person.is_admin and not person.roles:
        return _Shut("waiting" if store.asked_at(conn, person.id) else "no-access")
    if _passkey_only(person.is_admin, door, way):
        _event(conn, now, person.id, "failed", address, "the admin, by %s" % way, door=door)
        return _Shut("passkey-only")
    return None


def _open_session(conn, now, person, keep, door, user_agent, address, way, public=False):
    """A new session's token, its row written and the person's expired ones removed; its event holds the door asked and
    the way in (`password`, `passkey`, the provider). The session is that door's, or with `public` the public door's
    wherever it was asked (a phone's passkey), which its event says. The one place every way in ends, so the one rule of
    who comes in is asked here (`_shut`): one it refuses gets its `_Shut`, no session. A session of the public door
    while the public address is closed is `_Shut` `address-closed`, nothing written: asked inside the write, after the
    switch file a close writes before its own accounts write, so a sign-in that passed the Door while it was open
    either committed before that write, which ends it, or sees the file (owner, 2026-12-30, Q-H2)."""
    session_door = PUBLIC_DOOR if public else door
    if session_door == PUBLIC_DOOR and public_address_closed(db.file_of(conn)):
        return _Shut("address-closed")
    shut = _shut(conn, now, person, door, address, way)
    if shut is not None:
        return shut
    token = secrets.token_urlsafe(32)
    store.end_sessions_of(conn, person.id, expired_before=_text(now))
    store.add_session(conn, _token_hash(token), person.id, _text(now), _expiry(db.file_of(conn), now, now, person, keep),
                      keep, session_door, user_agent, address)
    _event(conn, now, person.id, "signed in", address,
           "by %s%s" % (way, "" if session_door == door else ", as a public session"), door=door)
    return token


def session(path, token):
    """The Person a session token is, with when it was last proven (confirmed_at: the later of its opening and its last
    confirm) and at which door (door), or None: unknown, ended, expired or disabled. It has expired at the least of its
    stored end, its last sight + its lifetime and its opening + the most a session lives, those two by today's lengths
    (_ends), so a length the admin lowered ends it at this request. Its expiry slides on, from its opening (a confirm
    never moves it): written at most once a minute, and never by a clock that went back."""
    token_hash = _token_hash(token or "")
    now = _now()

    def look(cur):
        row = store.session(cur, token_hash)
        if row is None or now >= _instant(row[2]):
            return None, None
        person = _person(cur, store.person(cur, person_id=row[0]))
        if person is None or now >= _ends(security_settings.read(path).values, _instant(row[1]), _instant(row[4]),
                                          person, row[3]):
            return None, None
        return person, row
    person, row = store.read(path, look)
    if person is None:
        return None
    seen = _instant(row[1])
    if now - seen >= SEEN_EVERY:
        store.write(path, lambda conn: store.touch_session(
            conn, token_hash, row[1], _text(now), _expiry(path, now, _instant(row[4]), person, row[3])))
    opened = _instant(row[4])
    return replace(person, confirmed_at=max(opened, _instant(row[6])) if row[6] else opened,
                   confirmed_in_place=bool(row[6]), door=row[5])


def sign_out(path, token):
    """That one session ended."""
    result = Result(attempted=1)
    token_hash = _token_hash(token or "")
    now = _now()

    def end(conn):
        row = store.session(conn, token_hash)
        if row is None:
            return 0
        _event(conn, now, row[0], "signed out")
        return store.end_session(conn, token_hash)
    result.changed = store.write(path, end)
    return result


# --- the sign-in limits ---

class Limit(NamedTuple):
    """So many failures inside `window` seconds lock their key for `lock` seconds."""
    failures: int
    window: float
    lock: float


#: A login's failures from one address (address_key) lock that pair, not the login from every address: a stranger who
#: knows a login keeps nobody else out of it.
ACCOUNT_LIMIT = Limit(5, 15 * 60.0, 15 * 60.0)
ADDRESS_LIMIT = Limit(20, 15 * 60.0, 60 * 60.0)
#: A login's password failures from addresses never signed in to it, in an hour: past it a sign-in from a new address
#: is refused before its hash, one from an address it signed in from goes on. No lock: the window's oldest leaving lets
#: the next one in.
NEW_ADDRESS_LIMIT = Limit(20, 60 * 60.0, 0.0)
#: A door's password failures from addresses never signed in to their login (owner, 2026-12-30, Q-H3: "A"): so many in
#: a minute hold the door's sign-ins from new addresses for a minute, refused before the hash, while known addresses,
#: passkeys, providers and open sessions go on. The most event rows it lets a flood write at a door is CEILING.failures
#: failed events a minute and the locks they make (the ceiling's one, at most six pairs' and one address's): 38 a
#: minute, 54,720 a day at a door, 109,440 at the two remote doors, twice that while two servers hand over; Admin,
#: People (everyone()) read in 18 ms at 106,570 of them (timed 2026-12-31).
CEILING = Limit(30, 60.0, 60.0)
#: How long the addresses a person signed in from are kept before they are read again (_known): one read a minute of
#: each person's sign-ins, whatever the flood. A sign-in of this process forgets its person's at once.
KNOWN_KEPT = 60.0
#: The passkey ceremonies one address may begin before it signs in (a sign-in's or an invite's), in its window; each is
#: a row of the file. No lock: the window's oldest leaving lets the next one in.
BEGUN_LIMIT = Limit(30, 15 * 60.0, 0.0)
#: The most ceremonies of no person (a passkey sign-in's, a provider's) pending at once (unexpired, unused), from every
#: address and door: past it none more is begun. A person's own are held apart (PENDING_OF_ONE).
PENDING_CEREMONIES = 200
#: The ceremonies of one purpose one person holds pending at once (adding a passkey, a confirm, a welcome's, a phone
#: link's): a newer one replaces their oldest, in the one write, so a signed-in session's taps never fill
#: PENDING_CEREMONIES, and never refuse the real person their own newest (the plan's review).
PENDING_OF_ONE = 3
#: The ceremonies of no person one door may begin in a ceremony's lifetime, counted in this process beside BEGUN_LIMIT
#: (a start that then writes none gives its place back): the public address and every other address each half of
#: PENDING_CEREMONIES, so a crowd of addresses at the public
#: address leaves the private address and this PC room to sign in (owner, 2026-12-30, Q-S1: ceilings that hold whatever
#: the address count). The file's PENDING_CEREMONIES still holds across processes. No lock.
BEGUN_AT_A_DOOR = Limit(PENDING_CEREMONIES // 2, CEREMONY_LIFETIME.total_seconds(), 0.0)
#: How often a person may be told an email is someone else's: as often as a password may be guessed, so EMAIL_TAKEN is
#: no way to learn who has an account.
TAKEN_LIMIT = ACCOUNT_LIMIT

#: No Limit's window is longer: a counter whose newest failure is older than it counts nothing.
LONGEST_WINDOW = 60 * 60.0
#: Past this many counters, those whose window and lock are over are swept when a new one is kept, so a crowd of
#: addresses that each try once leaves nothing behind (the next sweep at twice what is left, so it costs no more).
MOST_KEYS = 10000

_limits_guard = threading.Lock()
_failures = {}     # key -> deque of ticks
_in_flight = {}    # key -> sign-ins being checked now
_locked_until = {}  # key -> tick
_sweep_at = [MOST_KEYS]
_kept_read = set()  # homes whose lock events were read back in this process (_locks_kept)
_read_back = set()  # pair keys whose lock was read back from its event, checked against a decoy while held (_admit)
_known_kept = {}    # (home, person id) -> (tick it is kept until, the address keys they signed in from)

#: The kind of the event a lock writes, and what its detail calls the key it locked, by the key's kind: the one table a
#: lock event is built from (_record_failure) and read back by (_locks_kept).
LOCKED = "locked"
_LOCKED_WHAT = {"login": "the login", "asked again": "the login while signed in", "address": "the address",
                "ceiling": "sign-ins from new addresses"}
_LOCKED_AFTER = ", after repeated failures"
_LOCKED_ENDING = ", and the session that asked ended"


def _lock_detail(what, ended=False):
    """A lock event's detail: the key's kind it locked, by _LOCKED_WHAT."""
    return _LOCKED_WHAT[what] + _LOCKED_AFTER + (_LOCKED_ENDING if ended else "")


def _lock_of(detail):
    """The kind of key a lock event's detail says it locked, by _LOCKED_WHAT; None for any other."""
    return next((what for what, said in _LOCKED_WHAT.items() if (detail or "").startswith(said + _LOCKED_AFTER)), None)


def _kept_limit(what):
    """The limit whose lock a lock event of `what` holds after a restart, None for a lock kept in memory alone."""
    return {"login": ACCOUNT_LIMIT, "asked again": ACCOUNT_LIMIT, "address": ADDRESS_LIMIT}.get(what)


#: The one key of every address given that is not an IP address (address_key).
NOT_AN_ADDRESS = "not an address"


def address_key(address):
    """The address a limit counts: an IPv6 address by its /64, as one phone or home holds the whole of one; an IPv4
    address as given; any other value given NOT_AN_ADDRESS, one key for them all (None for none)."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return NOT_AN_ADDRESS if address else None
    if ip.version == 6 and ip.ipv4_mapped is None:
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return address


def _seen(key, now):
    """The failures kept of `key`, under the guard: a new counter first sweeps the old ones past _sweep_at."""
    if key not in _failures and len(_failures) + len(_locked_until) >= _sweep_at[0]:
        for old in [old for old, until in _locked_until.items() if until <= now]:
            del _locked_until[old]
            _read_back.discard(old)
        for old in [old for old, seen in _failures.items() if not seen or seen[-1] <= now - LONGEST_WINDOW]:
            del _failures[old]
        _sweep_at[0] = max(MOST_KEYS, 2 * (len(_failures) + len(_locked_until)))
    return _failures.setdefault(key, deque())


def _keys(path, login, address, door=None, person_id=None, signed_in=False):
    """The counters a sign-in is limited by: its login's from its address (the pair) and its address's; a passkey that
    names no person, its address's alone. `signed_in`, a check asked again while signed in (a confirm, a password or
    an email change): the login's from every address in the pair's place, one key of ACCOUNT_LIMIT whose lock ends the
    session that asked (_record_failure), so a session held is no way to guess its person's password by moving address;
    its lock holds their checks while signed in, not their sign-ins. With `door`, a password sign-in's (sign_in's
    alone: an invite, a passkey, a provider and a confirm while signed in neither feed nor are refused by these), from
    an address `person_id` never signed in from (None: nobody's), also the login's NEW_ADDRESS_LIMIT and the door's
    CEILING. The home's kept locks are read back first (_locks_kept)."""
    _locks_kept(path)
    home, at = paths.key(path), address_key(address)
    own = ("asked again", home, login) if signed_in else ("login", home, login, at)
    keys = [(own, ACCOUNT_LIMIT)] if login is not None else []
    keys.append((("address", home, at), ADDRESS_LIMIT))
    if door is not None and not _known(path, person_id, at):
        if login is not None:
            keys.append((("new addresses", home, login), NEW_ADDRESS_LIMIT))
        keys.append((("ceiling", home, door), CEILING))
    return keys


def _known(path, person_id, at):
    """Has the person of `person_id` signed in from the address key `at` (address_key), by their "signed in" events?
    Read before the hash and kept KNOWN_KEPT seconds a person (_forget_known after this process signs them in)."""
    if person_id is None:
        return False
    key, now = (paths.key(path), person_id), _tick()
    with _limits_guard:
        kept = _known_kept.get(key)
    if kept is None or kept[0] <= now:
        found = store.read(path, lambda cur: store.signed_in_from(cur, person_id))
        kept = (now + KNOWN_KEPT, frozenset(address_key(address) for address in found))
        with _limits_guard:
            _known_kept[key] = kept
    return at in kept[1]


def _forget_known(path, person_id):
    """The addresses kept of a person this process just signed in: read again at their next sign-in."""
    with _limits_guard:
        _known_kept.pop((paths.key(path), person_id), None)


def _locks_kept(path):
    """The locks the home's lock events (LOCKED) still hold, read back once a home in this process: at its start and
    after forget_limits, as a restart is. A pair's key is its person's login (by person_id) and address_key(address), a
    login's while signed in its person's login, an address's its address_key; each is held its limit's lock less its
    age by the wall clock, never longer than the lock (a clock gone back). Two servers at once agree: each reads the
    events the other wrote before it started. A pair whose login nobody has is not read back (the login typed is kept
    nowhere), so a pair read back is held by a decoy (_read_back): a password asked at it is checked against a decoy and
    fails, counted, as the unknown login's is checked and counted afresh. At the limit either is refused before the
    hash: a login nobody has does the same work after a restart. The pair read back keeps the end it was read back with,
    no new lock, event or alert: a person retrying their own password is not held longer (the unknown login's fresh
    lock runs on past that end). Kept in memory alone and forgotten at a restart, by
    design: the ceiling (a minute of this process's own count: a server starting counts afresh), a login's
    NEW_ADDRESS_LIMIT (a budget, not a lock: a restart, which an install alone makes, hands a flood at most one more
    budget a login, while every pair and address lock is read back; its failures in the file could be told from a known
    address's only by reading each person's sign-ins at the start), a public link's passcode and unknown-token locks
    and an email-taken lock (each locks one address at one link or one person, and the person signs in again)."""
    home = paths.key(path)
    with _limits_guard:
        if home in _kept_read:
            return
    now, tick = _now(), _tick()
    since = _text(now - datetime.timedelta(seconds=max(ACCOUNT_LIMIT.lock, ADDRESS_LIMIT.lock)))
    rows = store.read(path, lambda cur: store.locks_since(cur, LOCKED, since))
    with _limits_guard:
        if home in _kept_read:
            return
        for at, login, address, detail in rows:
            what = _lock_of(detail)
            limit = _kept_limit(what)
            if limit is None or (what != "address" and login is None):
                continue
            left = min(limit.lock, limit.lock - (now - _instant(at)).total_seconds())
            key = {"login": ("login", home, login, address_key(address)), "asked again": ("asked again", home, login),
                   "address": ("address", home, address_key(address))}[what]
            if left > 0:
                _locked_until[key] = max(_locked_until.get(key, 0), tick + left)
                if what == "login":
                    _read_back.add(key)
        _kept_read.add(home)


def _held(key, now):
    """Is `key` locked at the tick `now`? Under the guard: the one reader of a lock, for _locked, _admit and people()."""
    return _locked_until.get(key, 0) > now


def _held_back(keys):
    """Is a pair among the keys held by a lock read back from its event (_locks_kept, _read_back)?"""
    now = _tick()
    with _limits_guard:
        return any(key in _read_back and _held(key, now) for key, _limit in keys)


def _held_out(path, ids):
    """The logins of `ids` ({login: person id}) kept out of a way in of their own now, for Admin, People: their checks
    while signed in locked, a pair of theirs locked at an address they signed in from (_known), or their sign-ins from
    new addresses past NEW_ADDRESS_LIMIT (a new device waits out the hour). A pair held at a stranger's address alone
    keeps nobody out, and is not said; nor is a door's ceiling, which is no person's."""
    _locks_kept(path)
    home, now = paths.key(path), _tick()
    since = now - NEW_ADDRESS_LIMIT.window
    with _limits_guard:
        held = [key for key in list(_locked_until) if key[1] == home and _held(key, now)]
        out = {key[2] for key, seen in _failures.items() if key[:2] == ("new addresses", home)
               and sum(1 for tick in seen if tick > since) >= NEW_ADDRESS_LIMIT.failures}
    out.update(key[2] for key in held if key[0] == "asked again")
    for key in held:
        if key[0] == "login" and key[2] not in out and key[2] in ids and _known(path, ids[key[2]], key[3]):
            out.add(key[2])
    return out


def _locked(keys):
    """Is any of the keys locked now? Asked before a ceremony is begun for a sign-in, which counts nothing."""
    now = _tick()
    with _limits_guard:
        return any(_held(key, now) for key, _limit in keys)


def _pruned(key, limit, now):
    """The key's failures inside its window; a key left with none, or whose lock is over, is dropped."""
    if limit.window > LONGEST_WINDOW:
        raise ValueError("a limit's window is at most LONGEST_WINDOW")
    if _locked_until.get(key, now + 1) <= now:
        del _locked_until[key]
        _read_back.discard(key)
    seen = _failures.get(key)
    while seen and seen[0] <= now - limit.window:
        seen.popleft()
    if seen is not None and not seen:
        del _failures[key]
        return 0
    return len(seen or ())


def _admit(keys, decoy=False):
    """Is a sign-in let through to its hash? One being checked counts as a failure until it is known, so two at once
    on a login one failure short of its lock are one guess, not two. `decoy`, a password's (_confirmed): a pair held by
    a lock read back is let through, to be checked against a decoy (_locks_kept)."""
    now = _tick()
    with _limits_guard:
        if any(_held(key, now) and not (decoy and key in _read_back) for key, _limit in keys):
            return False
        for key, limit in keys:
            if _pruned(key, limit, now) + _in_flight.get(key, 0) >= limit.failures:
                return False
        for key, _limit in keys:
            _in_flight[key] = _in_flight.get(key, 0) + 1
        return True


def _settle(keys, failed):
    """A checked sign-in counted: its failure kept, or the login's failures forgotten. The keys it locked."""
    now, locked = _tick(), []
    with _limits_guard:
        for key, limit in keys:
            _in_flight[key] -= 1
            if not _in_flight[key]:
                del _in_flight[key]
            if not failed:
                if key[0] in ("login", "asked again"):
                    _failures.pop(key, None)
                continue
            if _counted(key, limit, now):
                locked.append(key[0])
    return locked


def _counted(key, limit, now):
    """One failure of `key` kept, under the guard; True when it locked the key (a limit of no lock never does: its
    failures leave by its window alone)."""
    _seen(key, now).append(now)
    if limit.lock and len(_failures[key]) >= limit.failures:
        _failures[key].clear()
        if key in _read_back:
            _read_back.discard(key)   # no new lock: refused before the hash, until the end it was read back with
            return False
        _locked_until[key] = now + limit.lock
        return True
    return False


def locked(key):
    """Is the counter `key` locked now? The sign-in limits' code, asked by another door's own limit (a public link's
    unknown tokens, tagpup.services.share_links): a key of its own kind, counted by `failed`."""
    return _locked([(key, None)])


def failed(key, limit):
    """One failure counted against `key` under `limit` (pruned to its window first); True when it locked the key."""
    now = _tick()
    with _limits_guard:
        _pruned(key, limit, now)
        return _counted(key, limit, now)


def admitted(key, limit):
    """May one more go under `limit`, one with no lock (the window's oldest leaving lets the next in)? Counted when it
    may. A ceremony begun (BEGUN_LIMIT), and a public link's pictures to one address (tagpup.services.share_links)."""
    now = _tick()
    with _limits_guard:
        if _pruned(key, limit, now) >= limit.failures:
            return False
        _seen(key, now).append(now)
        return True


def _given_back(key):
    """One go `admitted` counted against `key` handed back: the one it let in did nothing."""
    with _limits_guard:
        seen = _failures.get(key)
        if seen:
            seen.pop()


def checked_under(keys, secret, stored):
    """Is `secret` the one `stored` hashes (hash_password's), asked under the limits `keys`, [(key, Limit)], as a
    password is: None while a key is locked (or the checks in flight would lock it), else True or False, a False
    counted against every key and True forgetting nothing. Another door's secret: a public link's passcode
    (tagpup.services.share_links)."""
    if not _admit(keys):
        return None
    try:
        right = _verifies(secret, stored)
    except BaseException:
        _settle(keys, failed=True)
        raise
    _settle(keys, failed=not right)
    return right


def _may_begin(path, address):
    """May the address begin one more ceremony before signing in (BEGUN_LIMIT)? Counted when it may."""
    return admitted(("begun", paths.key(path), address_key(address)), BEGUN_LIMIT)


def _door_has_room(path, door, full, purpose, invite_hash, challenge, options):
    """A ceremony of no person begun at `door` (_begin) while the door has room (BEGUN_AT_A_DOOR, the public door
    counted apart from every other), else refused `full`: its place counted when it may, and given back when the start
    writes no ceremony (the file's PENDING_CEREMONIES full, or it raised), so the share counts ceremonies begun."""
    key = ("begun at", paths.key(path), PUBLIC_DOOR if door == PUBLIC_DOOR else None)
    if not admitted(key, BEGUN_AT_A_DOOR):
        return Result.refusing(full)
    began = None
    try:
        began = _begin(path, purpose, None, invite_hash, challenge, options)
        return began
    finally:
        if began is None or began.refused:
            _given_back(key)


def forget_limits():
    """Every counter forgotten, as a restart does: the locks their events hold are read back at the next look
    (_locks_kept)."""
    with _limits_guard:
        _failures.clear()
        _in_flight.clear()
        _locked_until.clear()
        _kept_read.clear()
        _read_back.clear()
        _known_kept.clear()
        _sweep_at[0] = MOST_KEYS


def sign_in(path, login, password, door, keep=False, user_agent=None, address=None):
    """A session for the login and password, on `door` (the caller's name for it, recorded). Details: token (given
    once), person_id. Every failure is refused with FAILED; the events say which it was. At the public door
    (PUBLIC_DOOR) the admin's login is refused ADMIN_BY_PASSKEY before any password is checked (`_passkey_only`), so
    the internet learns nothing of the admin's password, counted against the address alone: strangers typing it lock out neither the
    admin's passkey there nor their password at the private address. A sign-in from an address the login never signed
    in from is counted by the login's NEW_ADDRESS_LIMIT and the door's CEILING too, and refused before its hash while
    either holds."""
    result = Result(attempted=1)
    login = _folded(login or "")
    if not _LOGIN.fullmatch(login):
        result.refuse(FAILED)   # no account has such a login: nothing counted, nothing written
        return result
    found = store.read(path, lambda cur: store.person(cur, login=login))
    person_id = found["id"] if found else None
    if found and _passkey_only(found["is_admin"], door, "password"):
        keys = _keys(path, None, address, door, person_id)
        if not _admit(keys):
            result.refuse(FAILED)   # the lock's own event was written when it locked
            return result
        _record_failure(path, found, address, door, "the admin, by password", _settle(keys, failed=True))
        result.refuse(ADMIN_BY_PASSKEY)
        return result
    keys = _keys(path, login if found is None else found["login"], address, door, person_id)
    if not _confirmed(path, found, password, address, door, login=login, keys=keys):
        result.refuse(FAILED)   # a locked key's own event was written when it locked
        return result
    stored = found["password_hash"]
    again = hash_password(password) if _cost_of(stored) != COST else None
    now = _now()

    def open_it(conn):
        row = store.person(conn, person_id=found["id"])
        person = _person(conn, row)
        if person is None or row["password_hash"] != stored:
            return None   # disabled, or reset, while the password was checked
        if again:
            store.set_password(conn, person.id, again, None, was=stored)
        return _open_session(conn, now, person, keep, door, user_agent, address, "password")
    token = store.write(path, open_it)
    if token is None or isinstance(token, _Shut):
        result.refuse(FAILED if token is None else SAID[token.code])
        return result
    _forget_known(path, found["id"])
    result.changed = 1
    result.details.update(token=token, person_id=found["id"])
    return result


def _record_failure(path, found, address, door, why, locked=(), ending=None):
    """A failed way in at `door` in the events (none when `why` is None: written already), with a LOCKED event for each
    key it locked (_lock_detail; the ceiling's names no person); with `ending`, the token hash of the session that
    asked, that session ended in the same write when the login's key while signed in locked. After the write, the owner's phone is told of a
    lock (alerts.SIGN_IN_LOCKED) and of the ceiling engaging (alerts.FAILED_SIGN_INS)."""
    now = _now()
    person_id = found["id"] if found else None

    def record(conn):
        if why is not None:
            _event(conn, now, person_id, "failed", address, why, door=door)
        for what in locked:
            ended = ending is not None and what == "asked again" and store.end_session(conn, ending)
            _event(conn, now, None if what == "ceiling" else person_id, LOCKED, address, _lock_detail(what, ended),
                   door=door)
    store.write(path, record)
    if "ceiling" in locked:
        alerts.tell(alerts.FAILED_SIGN_INS, CEILING.failures)
    if set(locked) - {"ceiling"}:
        alerts.tell(alerts.SIGN_IN_LOCKED)


# --- invites ---

def accept_invite(path, token, password, door, user_agent=None, address=None):
    """The invite's person given the password and signed in, once, before the invite expires. Details: token (the
    session's, given once), person_id."""
    result = Result(attempted=1)
    token_hash = _token_hash(token or "")
    now = _now()

    found = store.read(path, lambda cur: _invited(cur, token_hash, now, store.INVITE))
    if found is None or found["disabled_at"]:
        result.refuse(INVITE_GONE)
        return result
    why = password_refusal(password, found["login"])
    if why:
        result.refuse(why)
        return result
    hashed = hash_password(password)

    def accept(conn):
        if _invited(conn, token_hash, now, store.INVITE) is None or not store.use_invite(
                conn, token_hash, _text(now), store.INVITE):
            return None
        person = _person(conn, store.person(conn, person_id=found["id"]))
        if person is None:
            return None
        store.set_password(conn, person.id, hashed, _text(now))
        store.end_sessions_of(conn, person.id)
        _event(conn, now, person.id, "password set", address, "from an invite")
        return _open_session(conn, now, person, False, door, user_agent, address, "password")
    session_token = store.write(path, accept)
    if session_token is None or isinstance(session_token, _Shut):   # no library: the password is set, the invite used
        result.refuse(INVITE_GONE if session_token is None else SAID[session_token.code])
        return result
    result.changed = 1
    result.details.update(token=session_token, person_id=found["id"])
    return result


# --- passkeys ---

ADD_PASSKEY, PASSKEY_SIGN_IN, PASSKEY_WELCOME = "passkey add", "passkey sign-in", "passkey welcome"
#: A ceremony begun by the admin's phone link at the public door (phone_link_options), carrying the link's hash.
PASSKEY_PHONE = "passkey phone"
#: A ceremony begun by the signed-in person to confirm it is them (confirm_passkey_options), bound to them: it never
#: signs anyone in, and no sign-in's ceremony confirms.
PASSKEY_CONFIRM = "passkey confirm"
#: What a passkey is called when its person names it nothing.
PASSKEY = "Passkey"


def _passkey_name(name):
    """The name a person gives a passkey, trimmed, at most 60 characters; PASSKEY when they give none."""
    name = (name if isinstance(name, str) else "").strip()
    return name[:60] or PASSKEY


def _timeout_ms():
    return int(CEREMONY_LIFETIME.total_seconds() * 1000)


def _begin(path, purpose, person_id, invite_hash, challenge, options):
    """A ceremony of `purpose` written, carrying `challenge`: a Result whose details are the ceremony's id (given
    once) and the browser's options. One of `person_id` replaces their oldest of `purpose` past PENDING_OF_ONE; one
    of no person is refused BUSY, nothing written, while PENDING_CEREMONIES of no person are pending
    (store.add_ceremony)."""
    ceremony, now = secrets.token_urlsafe(32), _now()
    if not store.write(path, lambda conn: store.add_ceremony(
            conn, _token_hash(ceremony), purpose, person_id, invite_hash, challenge, _text(now),
            _text(now + CEREMONY_LIFETIME), PENDING_CEREMONIES, PENDING_OF_ONE)):
        return Result.refusing(BUSY)
    result = Result(attempted=1, changed=1)
    result.details.update(ceremony=ceremony, options=options)
    return result


def _used(path, ceremony, purpose, now):
    """The ceremony of that id and purpose marked used: (person_id, invite_hash, challenge), or None when it is
    unknown, expired, or answered already."""
    if not isinstance(ceremony, str) or not ceremony:
        return None
    return store.write(path, lambda conn: store.use_ceremony(conn, _token_hash(ceremony), purpose, _text(now)))


def confirmed_lately(person):
    """Was the session `person` came by opened or confirmed in the last RECENT_SIGN_IN? The one rule: what makes a way
    in asks it of a person signed in at the remote door: an email set (set_email), a passkey added or a phone link made
    (`_may_add_passkey`), the Google client set or removed (tagpup.services.oauth_clients), each through `unconfirmed`."""
    return person.confirmed_at is not None and _now() - person.confirmed_at < RECENT_SIGN_IN


def confirm_ways(path, person):
    """The ways the signed-in `person` may confirm it is them: `password` when they have one and the door of their
    session takes it from them (`_passkey_only`), `passkey` when they hold a passkey of the private address (door NULL;
    a phone's for the public door signs in capped, so it proves nothing here); [] when neither (a person who signs in by
    Google alone: they sign out and in again)."""
    def look(cur):
        row = store.person(cur, person_id=person.id)
        return row, any(key[5] is None for key in store.passkeys_of(cur, person.id))
    row, passkey = store.read(path, look)
    ways = ["password"] if row["password_hash"] and not _passkey_only(row["is_admin"], person.door, "password") else []
    return ways + (["passkey"] if passkey else [])


def unconfirmed(path, person, why):
    """None when the session the signed-in `person` came by was proven lately (confirmed_lately); else a Result refused
    `why` as CONFIRM, its details' `ways` the person may confirm by (confirm_ways): the page asks in place, then asks
    again."""
    if confirmed_lately(person):
        return None
    return Result.refusing(why, CONFIRM, confirm_ways(path, person))


def _passkeys_proven(path, person, why):
    """None when the signed-in `person` may add or remove a passkey of their own now, else its refusal. A passkey is a
    way in that outlives Sign out everywhere and a new password, so a session that has a way to confirm it is them
    (confirm_ways: their password, a passkey of theirs) confirms with it first, in the RECENT_SIGN_IN before, however
    lately it was opened (owner, 2026-12-30: "always confirm"): refused `why` as CONFIRM, with those ways. One with no
    password confirms by signing in again (Google asked again, or a passkey used), since the device in hand may hold no
    passkey of theirs (Google, then a passkey on the laptop, then the phone): it passes when opened lately, and when not
    is refused `why` and OR_SIGN_IN_AGAIN (the page's box shows the sentence, and offers only the passkey) with its
    passkey to confirm by, or SIGN_IN_AGAIN with none (Google alone). A session capped at the public door, which confirms nothing
    there and was opened by a passkey, SIGN_IN_AGAIN when not opened lately. Whoever holds the password passes, so a
    new passkey is also announced (`_passkey_added`). The one rule `_may_add_passkey` and remove_passkey ask."""
    if person.capped:
        return None if confirmed_lately(person) else Result.refusing(SIGN_IN_AGAIN)
    if person.confirmed_in_place and confirmed_lately(person):
        return None
    ways = confirm_ways(path, person)
    if "password" not in ways:
        if confirmed_lately(person):
            return None
        why = why + OR_SIGN_IN_AGAIN if ways else SIGN_IN_AGAIN
    return Result.refusing(why, CONFIRM, ways)


def _may_add_passkey(path, person):
    """Why the signed-in `person` makes no passkey now, as a refused Result, or None: ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS
    when their session is capped (a cookie stolen on the internet adds no way in, and is asked no confirm); else as
    `_passkeys_proven` says, CONFIRM_TO_ADD_A_PASSKEY. The one rule passkey_options, add_passkey and make_phone_link
    ask."""
    if person.capped:
        return Result.refusing(ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS)
    return _passkeys_proven(path, person, CONFIRM_TO_ADD_A_PASSKEY)


def passkey_options(path, person, party):
    """The options for the signed-in `person` to add a passkey (none of theirs made again); refused as
    `_may_add_passkey` says. Details: ceremony, options."""
    refusal = _may_add_passkey(path, person)
    if refusal:
        return refusal
    existing = [row[4] for row in store.read(path, lambda cur: store.passkeys_of(cur, person.id))]
    challenge, options = passkeys.options_to_add(party, person.id, person.login, person.display_name, existing,
                                                 _timeout_ms())
    return _begin(path, ADD_PASSKEY, person.id, None, challenge, options)


def add_passkey(path, person, ceremony, credential, name, party, address=None):
    """The passkey that answers the signed-in `person`'s ceremony added, named `name`; refused as passkey_options.
    Details: passkey_id. Any other failure is PASSKEY_NOT_ADDED."""
    refusal = _may_add_passkey(path, person)
    if refusal:
        return refusal
    person_id, now = person.id, _now()
    used = _used(path, ceremony, ADD_PASSKEY, now)
    made = passkeys.checked_new(party, used[2], credential) if used and used[0] == person_id else None
    if made is None:
        return Result.refusing(PASSKEY_NOT_ADDED)
    name = _passkey_name(name)

    def add(conn):
        if _person(conn, store.person(conn, person_id=person_id)) is None or store.passkey(conn, made.credential_id):
            return None
        return _passkey_added(conn, now, person_id, made, name, address, name)
    passkey_id = store.write(path, add)
    if passkey_id is None:
        return Result.refusing(PASSKEY_NOT_ADDED)
    result = Result(attempted=1, changed=1)
    result.details["passkey_id"] = passkey_id
    return _passkey_announced(result)


def _passkey_added(conn, now, person_id, made, name, address, detail, door=None):
    """The passkey `made` (passkeys.checked_new) written as the person's, named `name`, and its "passkey added" event,
    which Admin's events list, saying `detail`: the one write of a new passkey, which add_passkey, accept_invite_with_passkey
    and add_passkey_from_phone_link make inside their own write. Its id. The person's phone and the owner's are told by
    `_passkey_announced` once that write committed."""
    passkey_id = store.add_passkey(conn, person_id, made.credential_id, made.public_key, made.sign_count, name,
                                   _text(now), door=door)
    _event(conn, now, person_id, "passkey added", address, detail)
    return passkey_id


def _passkey_announced(result):
    """`result`, a passkey's add, told to the owner's phone (alerts.NEW_PASSKEY) when it added one: after its write
    committed, never inside it. Whoever holds the password passes the confirm, so the announcement, beside My account's
    and Admin's events, is the control."""
    if result.changed:
        alerts.tell(alerts.NEW_PASSKEY)
    return result


def _new_passkeys(cur, person_id, now):
    """The person's passkeys added in the last NEW_PASSKEY_SHOWN, oldest first: dicts of name, created, door (None for the
    private address's, PUBLIC_DOOR for one made by a phone link)."""
    since = now - NEW_PASSKEY_SHOWN
    return [{"name": row[1], "created": row[2], "door": row[5]} for row in store.passkeys_of(cur, person_id)
            if _instant(row[2]) >= since]


def passkeys_of(path, person_id):
    """The person's passkeys, oldest first: dicts of id, name, created, last_used (or None), door (None for the
    private address's, PUBLIC_DOOR for one made by a phone link)."""
    rows = store.read(path, lambda cur: store.passkeys_of(cur, person_id))
    return [{"id": row[0], "name": row[1], "created": row[2], "last_used": row[3], "door": row[5]} for row in rows]


def _may_remove_passkey(path, asker, passkey_id):
    """Why the signed-in `asker` removes their own passkey `passkey_id` not now, as a refused Result, or None:
    REMOVE_PASSKEY_AT_THE_PRIVATE_ADDRESS for one of the private address (door NULL; a passkey's door is never changed)
    when their session is capped, which no sign-in changes, so it is said before any confirm is asked; else as
    `_passkeys_proven` says, CONFIRM_TO_REMOVE_A_PASSKEY."""
    if asker.capped and any(key[0] == passkey_id and key[5] is None
                            for key in store.read(path, lambda cur: store.passkeys_of(cur, asker.id))):
        return Result.refusing(REMOVE_PASSKEY_AT_THE_PRIVATE_ADDRESS)
    return _passkeys_proven(path, asker, CONFIRM_TO_REMOVE_A_PASSKEY)


def remove_passkey(path, person_id, passkey_id, by=None, address=None, *, asker):
    """One of the person's passkeys removed, by themselves or by an admin (`by`); no session of theirs ends. `asker` is
    the signed-in Person asking at the remote door (None at this PC), named by every caller, Your passkeys and Admin's
    alike, with no default, so a route cannot leave it out and skip the confirm: when it is the person, refused as
    `_may_remove_passkey` says, nothing written, so the admin's own passkey asks at Admin what it asks at Your
    passkeys. Refused (LAST_WAY_IN, THEIR_LAST_WAY_IN) when without it they would have no way in
    (store.signs_in_without). Changed: 0 when it is not theirs, or gone."""
    refusal = _may_remove_passkey(path, asker, passkey_id) if asker is not None and asker.id == person_id else None
    if refusal:
        return refusal

    def change(conn, now):
        mine = {row[0]: row for row in store.passkeys_of(conn, person_id)}
        if passkey_id not in mine:
            return 0
        if not store.signs_in_without(conn, person_id, passkey_id):
            return LAST_WAY_IN if by == person_id else THEIR_LAST_WAY_IN
        removed = store.remove_passkeys(conn, person_id, passkey_id)
        _event(conn, now, person_id, "passkey removed", address, "%s, %s" % (mine[passkey_id][1], _by(by)))
        return removed
    return _change(path, person_id, change, by, address)


def passkey_sign_in_options(path, party, address=None, *, door):
    """The options to sign in with any passkey of this site, asked at `door`. Refused FAILED while the address is
    locked out, BUSY when it has begun BEGUN_LIMIT ceremonies, its door BEGUN_AT_A_DOOR, or PENDING_CEREMONIES are
    pending. Details: ceremony, options."""
    if _locked(_keys(path, None, address)):
        return Result.refusing(FAILED)
    if not _may_begin(path, address):
        return Result.refusing(BUSY)
    challenge, options = passkeys.options_to_sign_in(party, _timeout_ms())
    return _door_has_room(path, door, BUSY, PASSKEY_SIGN_IN, None, challenge, options)


def sign_in_with_passkey(path, ceremony, credential, party, door, keep=False, user_agent=None, address=None):
    """A session for the passkey that answers the ceremony, under the sign-in limits of its person's login and its
    address. Details: token (given once), person_id. Every failure is FAILED; the events say which it was. At the public
    door (PUBLIC_DOOR), the one way the admin comes in there, an admin's failures are counted under a login key of that
    door's own, so strangers on the internet cannot lock the admin out of the private address; signed in there, the
    admin is a contributor at every door (Person.capped_here, tagpup.web.auth.Door). A passkey made by a phone link
    (its door PUBLIC_DOOR) opens a public door's session wherever it is presented: capped, even where the private door
    would take its name."""
    credential_id = passkeys.credential_id_of(credential)

    def look(cur):
        row = store.passkey(cur, credential_id) if credential_id else None
        return row, (store.person(cur, person_id=row[1]) if row else None)
    row, found = store.read(path, look)
    apart = bool(door == PUBLIC_DOOR and found and found["is_admin"])
    login = found and ("%s at door %s" % (found["login"], door) if apart else found["login"])
    count = _asserted(path, _keys(path, login or None, address), PASSKEY_SIGN_IN, ceremony, credential, party, row,
                      found, address, door)
    if count is None:
        return Result.refusing(FAILED)   # a locked key's own event was written when it locked
    now = _now()

    def open_it(conn):
        person = _person(conn, store.person(conn, person_id=found["id"]))
        if person is None or not store.used_passkey(conn, row[0], count, _text(now)):
            return None   # disabled, the passkey removed, or a later count used, while it was checked
        return _open_session(conn, now, person, keep, door, user_agent, address, "passkey",
                             public=row[4] == PUBLIC_DOOR)
    token = store.write(path, open_it)
    if token is None or isinstance(token, _Shut):
        return Result.refusing(FAILED if token is None else SAID[token.code])
    result = Result(attempted=1, changed=1)
    result.details.update(token=token, person_id=found["id"])
    return result


def _asserted(path, keys, purpose, ceremony, credential, party, row, found, address, door, confirming=False,
              ending=None):
    """The one check of a passkey's answer to a ceremony, a sign-in's and a confirm's: the ceremony of `purpose` used
    (once), its passkey `row` (store.passkey) the person `found`'s, who is not disabled and whom its user handle names,
    and its signature over the ceremony's challenge; `confirming`, also a ceremony begun for that person and a passkey
    of the private address (door NULL). Asked under the limits `keys`. The authenticator's new sign count, or None: a
    key locked (nothing counted or written), or a failure, counted against every key, its event written with `door` and,
    with `ending`, that session ended when the login locks (`_record_failure`)."""
    if not _admit(keys):
        return None
    try:
        used = _used(path, ceremony, purpose, _now())
        usable = bool(used and row and found and not found["disabled_at"])
        theirs = usable and row[1] == found["id"] and passkeys.handle_of(credential) in (
            None, passkeys.user_handle(found["id"]))
        mine = theirs and (not confirming or (used[0] == found["id"] and row[4] is None))
        count = passkeys.checked_sign_in(party, used[2], credential, row[2], row[3]) if mine else None
    except BaseException:
        _settle(keys, failed=True)
        raise
    locked = _settle(keys, failed=count is None)
    if count is None:
        why = "passkey: " + ("ceremony unknown, expired or used" if not used else "unknown passkey" if not row or
                             not found else "disabled" if found["disabled_at"] else "another person's" if not theirs
                             else "not one of theirs of the private address" if not mine else "not verified")
        _record_failure(path, found, address, door, why, locked, ending)
    return count


def _invited(cur, token_hash, now, purpose):
    """The person row of a link of `purpose` (store.INVITE, store.PHONE_LINK) unused and unexpired at `now`, or None:
    an invite's ways never take a phone link, nor a phone link's an invite. An invite has expired at the lesser of its
    stored end and its making + today's invite lifetime (security_settings), so one the admin shortened is; a phone link
    keeps the end it was made with. Asked again in the write that spends an invite, so one shortened meanwhile (a
    hand edit, a passkey ceremony begun before) is not taken."""
    row = store.invite(cur, token_hash, purpose)
    if row is None or row[2] or now >= _instant(row[1]):
        return None
    if purpose == store.INVITE and now >= _instant(row[3]) + security_settings.value("invite_lifetime", db.file_of(cur)):
        return None
    return store.person(cur, person_id=row[0])


def welcome_options(path, token, party, address=None):
    """The options for an invite's person to accept it with a passkey. Refused INVITE_GONE for an invite that cannot
    be used; BUSY when the address has begun BEGUN_LIMIT ceremonies. The ceremony is the invite's person's, so a crowd
    of others' fills nothing it needs (PENDING_OF_ONE). Details: ceremony, options."""
    if not _may_begin(path, address):
        return Result.refusing(BUSY)
    token_hash = _token_hash(token or "")
    found = store.read(path, lambda cur: _invited(cur, token_hash, _now(), store.INVITE))
    if found is None or found["disabled_at"]:
        return Result.refusing(INVITE_GONE)
    challenge, options = passkeys.options_to_add(party, found["id"], found["login"], found["display_name"], [],
                                                 _timeout_ms())
    return _begin(path, PASSKEY_WELCOME, found["id"], token_hash, challenge, options)


def accept_invite_with_passkey(path, token, ceremony, credential, name, party, door, user_agent=None, address=None):
    """The invite accepted with the passkey that answers its ceremony: the passkey added, the person signed in, once,
    with no password. Details: token (the session's, given once), person_id. A passkey that does not check out is
    FAILED; an invite that cannot be used, INVITE_GONE."""
    token_hash, now = _token_hash(token or ""), _now()
    used = _used(path, ceremony, PASSKEY_WELCOME, now)
    made = passkeys.checked_new(party, used[2], credential) if used and used[1] == token_hash else None
    if made is None:
        return Result.refusing(FAILED)
    name = _passkey_name(name)

    def accept(conn):
        if store.passkey(conn, made.credential_id):
            return FAILED
        person = _person(conn, _invited(conn, token_hash, now, store.INVITE))
        if person is None or not store.use_invite(conn, token_hash, _text(now), store.INVITE):
            return INVITE_GONE
        store.end_sessions_of(conn, person.id)
        _passkey_added(conn, now, person.id, made, name, address, "%s, from an invite" % name)
        opened = _open_session(conn, now, person, False, door, user_agent, address, "passkey")
        return opened if isinstance(opened, _Shut) else {"token": opened}
    answer = store.write(path, accept)
    if isinstance(answer, (str, _Shut)):
        return Result.refusing(answer if isinstance(answer, str) else SAID[answer.code])
    result = Result(attempted=1, changed=1)
    result.details.update(token=answer["token"], person_id=used[0])
    return _passkey_announced(result)


# --- confirm in place: the signed-in person proves it is them again (docs/plans/confirm-in-place.md) ---

def _confirm_session(path, found, token_hash, address, how, used=None):
    """The session `token_hash` of the person row `found` marked confirmed now (store.confirm_session), its event
    saying `how`; with `used` (passkey id, sign count), that passkey's count moved in the same write. SIGNED_OUT when
    the session ended (or became another's) while it was checked; PASSKEY_NOT_CONFIRMED when the passkey was removed
    or a later count used meanwhile."""
    def run(conn, now):
        row = _yours(conn, token_hash, now)
        if row is None or row["id"] != found["id"]:
            return SIGNED_OUT
        if used and not store.used_passkey(conn, used[0], used[1], _text(now)):
            return PASSKEY_NOT_CONFIRMED
        changed = store.confirm_session(conn, token_hash, _text(now))
        _event(conn, now, row["id"], "confirmed", address, how)
        return changed
    return _written(path, run)


def _still_signed_in(path, token_hash):
    """The refusal after a confirm that failed: SIGNED_OUT when the session is gone (the login locked by it, or ended
    elsewhere), else None."""
    return None if store.read(path, lambda cur: _yours(cur, token_hash, _now())) else SIGNED_OUT


def confirm_by_password(path, person, token, password, door, address=None):
    """The signed-in `person`'s session, `token`, confirmed by their password (_confirmed, under the sign-in limits):
    for RECENT_SIGN_IN after it, the session makes a way in (confirmed_lately). Refused
    CONFIRM_AT_THE_PRIVATE_ADDRESS for a capped session, before anything is asked or written; NOT_YOUR_PASSWORD for a
    wrong one; SIGNED_OUT when the session is no more, as when the wrong one locked the login, which ends this session in
    the same write. Changed: 1. Its event: "confirmed", by password."""
    if person.capped:
        return Result.refusing(CONFIRM_AT_THE_PRIVATE_ADDRESS)

    def work(found, token_hash):
        if not _confirmed(path, found, password, address, door, "wrong password, confirming it's them",
                          ending=token_hash):
            return Result.refusing(_still_signed_in(path, token_hash) or NOT_YOUR_PASSWORD)
        return _confirm_session(path, found, token_hash, address, "by password")
    return _for_yourself(path, token, work)


def confirm_passkey_options(path, person, party):
    """The options for the signed-in `person` to confirm it is them with one of their passkeys of the private address
    (allowCredentials), the ceremony bound to them (PASSKEY_CONFIRM). Refused CONFIRM_AT_THE_PRIVATE_ADDRESS for a
    capped session, nothing begun. Details: ceremony, options."""
    if person.capped:
        return Result.refusing(CONFIRM_AT_THE_PRIVATE_ADDRESS)
    allowed = [row[4] for row in store.read(path, lambda cur: store.passkeys_of(cur, person.id)) if row[5] is None]
    if not allowed:
        return Result.refusing(PASSKEY_NOT_CONFIRMED)   # nothing of theirs could answer: no ceremony taking a slot
    challenge, options = passkeys.options_to_sign_in(party, _timeout_ms(), allowed)
    return _begin(path, PASSKEY_CONFIRM, person.id, None, challenge, options)


def confirm_by_passkey(path, person, token, ceremony, credential, party, door, address=None):
    """The signed-in `person`'s session, `token`, confirmed by the passkey that answers their confirm ceremony
    (_asserted: their own, of the private address, counted under their login's limits). Refused
    CONFIRM_AT_THE_PRIVATE_ADDRESS for a capped session, nothing used; PASSKEY_NOT_CONFIRMED for an answer that does
    not check out (a sign-in's ceremony, another's passkey, a phone's for the public door, one answered twice);
    SIGNED_OUT when the session is no more. Changed: 1. Its event: "confirmed", by passkey and its name."""
    if person.capped:
        return Result.refusing(CONFIRM_AT_THE_PRIVATE_ADDRESS)

    def work(found, token_hash):
        credential_id = passkeys.credential_id_of(credential)
        row = store.read(path, lambda cur: store.passkey(cur, credential_id)) if credential_id else None
        count = _asserted(path, _keys(path, found["login"], address, signed_in=True), PASSKEY_CONFIRM, ceremony,
                          credential, party, row, found, address, door, confirming=True, ending=token_hash)
        if count is None:
            return Result.refusing(_still_signed_in(path, token_hash) or PASSKEY_NOT_CONFIRMED)
        return _confirm_session(path, found, token_hash, address, "by passkey %s" % row[5], used=(row[0], count))
    return _for_yourself(path, token, work)


# --- the admin's phone link: a passkey for the public door, made on the phone (docs/plans/add-a-phone-passkey.md) ---

def make_phone_link(path, person, address=None):
    """The signed-in admin's one-time link to make a passkey on a phone at the public door, good for PHONE_LINK_LIFETIME
    and once; a new one ends their unused one, and so does whatever ends their sessions (`_ways_in_ended`). Refused as a
    passkey added (`_may_add_passkey`: capped, or not confirmed in the last RECENT_SIGN_IN), and PHONE_LINK_ADMINS_ONLY
    for anyone not an admin, nothing written. Its event names the admin's address, never the token. Details: token
    (given once; only its hash is kept), expires_at."""
    refusal = _may_add_passkey(path, person) or (None if person.is_admin else Result.refusing(PHONE_LINK_ADMINS_ONLY))
    if refusal:
        return refusal
    token, holder = secrets.token_urlsafe(32), {}

    def change(conn, now):
        row = store.person(conn, person_id=person.id)
        if not row["is_admin"] or row["disabled_at"]:
            return PHONE_LINK_ADMINS_ONLY
        holder["expires_at"] = _text(now + PHONE_LINK_LIFETIME)
        store.replace_invites(conn, person.id, _token_hash(token), _text(now), holder["expires_at"], store.PHONE_LINK)
        _event(conn, now, person.id, "phone link made", address, "good until %s" % holder["expires_at"])
        return 1
    result = _change(path, person.id, change, person.id, address)
    if result.ok:
        result.details.update(token=token, expires_at=holder["expires_at"])
    return result


def _at_the_public_name(party, door, public_name):
    """Is a phone link taken where it may be: at the public door (PUBLIC_DOOR) and for the public name (`public_name`,
    the host the caller declares public; None when none is), so the passkey it makes is for that name alone."""
    return door == PUBLIC_DOOR and public_name is not None and party.id == public_name


def phone_link_options(path, token, party, door, public_name, address=None):
    """The options for the phone that opened the admin's link to make a passkey for the public name. The link is not
    spent: a device that offers no passkey tries again within its minutes. Refused PHONE_LINK_AT_THE_PUBLIC_ADDRESS,
    nothing written, anywhere but the public door for the public name (`_at_the_public_name`); BUSY as welcome_options;
    PHONE_LINK_GONE for a link that cannot be used (lowering or disabling its admin ends it in that write,
    `_ways_in_ended`; the answer's write reads the admin again). Details: ceremony, options."""
    if not _at_the_public_name(party, door, public_name):
        return Result.refusing(PHONE_LINK_AT_THE_PUBLIC_ADDRESS)
    if not _may_begin(path, address):
        return Result.refusing(BUSY)
    token_hash = _token_hash(token or "")

    def look(cur):
        found = _invited(cur, token_hash, _now(), store.PHONE_LINK)
        return found, [row[4] for row in store.passkeys_of(cur, found["id"]) if row[5] == PUBLIC_DOOR] if found else []
    found, existing = store.read(path, look)
    if found is None:
        return Result.refusing(PHONE_LINK_GONE)
    challenge, options = passkeys.options_to_add(party, found["id"], found["login"], found["display_name"], existing,
                                                 _timeout_ms())
    return _begin(path, PASSKEY_PHONE, found["id"], token_hash, challenge, options)


def add_passkey_from_phone_link(path, token, ceremony, credential, name, party, door, public_name, user_agent=None,
                                address=None):
    """The passkey that answers the phone link's ceremony added to the admin's, for the public door for good, and the
    phone signed in there (capped, a contributor), in one write: the link spent while unused and unexpired at its own
    time, the admin read again (still an admin, not disabled). Nothing else of the admin's ends: their password, other
    passkeys and sessions stay. Refused as phone_link_options, nothing written; PASSKEY_NOT_ADDED for an answer that does
    not check out (the link not spent); PHONE_LINK_GONE when the link went first (another tab, a newer link, expired, or
    ended with the admin's ways in). Details: token (the session's, given once), person_id."""
    if not _at_the_public_name(party, door, public_name):
        return Result.refusing(PHONE_LINK_AT_THE_PUBLIC_ADDRESS)
    token_hash, now = _token_hash(token or ""), _now()
    used = _used(path, ceremony, PASSKEY_PHONE, now)
    made = passkeys.checked_new(party, used[2], credential) if used and used[1] == token_hash else None
    if made is None:
        return Result.refusing(PASSKEY_NOT_ADDED)
    name = _passkey_name(name)

    def add(conn):
        if store.passkey(conn, made.credential_id):
            return PASSKEY_NOT_ADDED
        person = _person(conn, store.person(conn, person_id=used[0]))
        if person is None or not person.is_admin or not store.use_invite(conn, token_hash, _text(now), store.PHONE_LINK):
            return PHONE_LINK_GONE
        _passkey_added(conn, now, person.id, made, name, address, "%s, from a phone link" % name, door=PUBLIC_DOOR)
        opened = _open_session(conn, now, person, False, PUBLIC_DOOR, user_agent, address, "passkey")
        return SAID[opened.code] if isinstance(opened, _Shut) else {"token": opened}   # added; closed meanwhile
    answer = store.write(path, add)
    if isinstance(answer, str):
        return Result.refusing(answer)
    result = Result(attempted=1, changed=1)
    result.details.update(token=answer["token"], person_id=used[0])
    return _passkey_announced(result)


# --- a provider's sign-in (OpenID Connect) ---

#: What an email the provider vouches for answers when no account has it; `{}` is the provider's name as shown.
NOT_INVITED = "That {} account is not invited here: ask the person who runs this site for an invite."
#: What a provider that did not answer answers.
PROVIDER_AWAY = "{} did not answer just now. Try again in a minute."
#: What any other failure of a provider's sign-in answers: no login or password was typed, so not FAILED.
PROVIDER_FAILED = "That {} sign-in did not go through. Try again, or use another way in."
#: The sentences the sign-in page is sent back with, by their code (`/signin?said=`): a code, never a sentence, in the
#: address, so a link cannot make the page say anything else.
#: What one who asked to join is told, again until the admin lets them in: no session (`_open_session`).
WAITING = "Thanks, you've asked to join. The admin will let you in."
#: What one the admin turned away (disabled) is told when they sign in with the provider again.
TURNED_AWAY = "The admin hasn't let this account in."
#: What a person who is not an admin and holds no library is told, by any way in: no session (`_open_session`).
NO_ACCESS = "Your account has no library to show yet. Ask the admin to give you one."
#: What a way in at the public address answers when the owner closed it while it was checked: no session.
ADDRESS_CLOSED = "This address was closed just now, so you were not signed in. Please try again later."
#: What a request to join answers while requests are held (_asks_held), whichever ceiling holds it: an invite is never
#: held by them.
NOT_TAKING_REQUESTS = ("The admin is not taking requests to join just now: ask the person who runs this site for an "
                       "invite.")
#: Why Let in was refused: it names the libraries and a role in each.
LET_IN_WHERE = "To let someone in, choose a library and viewer or contributor for it."
#: The most people waiting to join at once: past it a request is refused (NOT_TAKING_REQUESTS), so a stranger cannot
#: fill Admin, People.
ASKING_LIMIT = 20
#: How long a request to join is kept, from when it was asked, or turned away (owner, 2026-12-30, Q-H4 and Q-H6): then
#: it is deleted (_expire). Turning requests away frees their places among the ASKING_LIMIT waiting while they stay
#: listed under Turned away, so ASKS_AN_HOUR is then what bounds that list.
ASKING_KEPT = datetime.timedelta(days=7)
#: The event of the requests deleted past ASKING_KEPT: one a sweep, its detail how many.
REQUESTS_EXPIRED = "requests expired"
#: The event of a request to join made: what `_asks_held` counts.
ASKED_TO_JOIN = "asked to join"
#: The most requests to join taken from one address (address_key) a day, and from everyone an hour (owner, 2026-12-30,
#: Q-H4).
ASKS_OF_AN_ADDRESS = 2
ASKS_AN_HOUR = 10
SAID = {"not-invited": NOT_INVITED, "away": PROVIDER_AWAY, "failed": PROVIDER_FAILED, "waiting": WAITING,
        "turned-away": TURNED_AWAY, "no-access": NO_ACCESS, "full": NOT_TAKING_REQUESTS, "invite-gone": INVITE_GONE,
        "email-taken": EMAIL_TAKEN, "passkey-only": ADMIN_BY_PASSKEY, "address-closed": ADDRESS_CLOSED}


def _oidc(provider):
    return "oidc " + provider


def said(code, label):
    """The sentence of a `said` code (SAID), naming the provider as `label`; None for a code there is not."""
    sentence = SAID.get(code) if isinstance(code, str) else None
    return sentence.format(label) if sentence else None


def _oidc_refused(code, label, values=None):
    result = Result.refusing(said(code, label))
    result.details.update(said=code, next=(values or {}).get("next"))
    return result


def oidc_begin(path, provider, values, binding, address=None, invite=None, *, door):
    """A provider's sign-in begun: its ceremony written, carrying `values` (nonce, verifier, redirect_uri, next, keep)
    and the hash of `binding`, the cookie the browser is given with it; with `invite`, an invite's token, the invite's
    hash too, so the way back accepts that invite (sign_in_with_oidc). Refused FAILED while the address is locked out,
    has begun BEGUN_LIMIT ceremonies, `door` BEGUN_AT_A_DOOR, or PENDING_CEREMONIES are pending; INVITE_GONE (`said`
    invite-gone) for an invite that cannot be used. Details: ceremony, the state the provider hands back."""
    if _locked(_keys(path, None, address)) or not _may_begin(path, address):
        return Result.refusing(FAILED)
    invite_hash = None if invite is None else _token_hash(invite)
    if invite_hash is not None:
        found = store.read(path, lambda cur: _invited(cur, invite_hash, _now(), store.INVITE))
        if found is None or found["disabled_at"]:
            return _oidc_refused("invite-gone", "")
    return _door_has_room(path, door, FAILED, _oidc(provider), invite_hash,
                          json.dumps(dict(values, binding=_token_hash(binding))), None)


def sign_in_with_oidc(path, provider, label, state, binding, check, door, user_agent=None, address=None):
    """A session for the email the provider vouches for, matched case-folded to an account (as person_by_identity looks
    it up), under the sign-in limit of the address; an email no account has asks to join (`_add` with the provider
    account: no session, `waiting`, counted against the address as a failure is); a ceremony begun from an invite binds
    the provider account and its email to the invited person and spends the invite in one write (`email-taken` when
    another person has the email, `invite-gone` when the invite went first; the admin's at the public door binds
    nothing: `_accept_with_provider`), each refusal of it counted after the write (`_invite_with_provider`). An email
    the person set themselves (store.SET_BY_THEMSELVES) is refused `not-invited`. `state` names the ceremony oidc_begin
    wrote, used once, and `binding` must be the cookie it was begun with. The provider account
    (`sub`) that first signs in by an email is kept with the person, and another one holding the address later is
    refused `not-invited` until the admin sets the email again (set_email). Only a callback of a ceremony this browser
    began is counted against the address: one with no binding cookie, or naming no ceremony there is, is refused with
    nothing counted or written (another site's <img> to the callback carries no cookie of ours, and must not lock the
    address out of every way in), and another browser's ceremony is written as an event but not counted. `check(values)`, given the ceremony's values, is the provider's say: (email, sub, name, None) for a verified email (name: what it gives, or None)
    and the account's subject, else (None, None, None, why); it raises Unavailable when the provider does not answer. Details: token (given once), person_id, next,
    keep. Refused with a SAID sentence, its code in details["said"]: an email no account has `not-invited`, a provider
    that did not answer `away`, the disabled `turned-away`, one asking `waiting`, one with no library `no-access`,
    anything else `failed`. At the public door the admin is refused `passkey-only` (`_passkey_only`, in
    `_open_session`)."""
    now, found, asked, code = _now(), None, None, "failed"
    if not isinstance(binding, str) or not binding:
        return _oidc_refused("failed", label)   # no browser of ours began it: nothing counted, nothing written
    used = _used(path, state, _oidc(provider), now)
    values = json.loads(used[2]) if used else None
    if values is None:
        return _oidc_refused("failed", label)   # unknown, expired or used: nothing counted
    if not hmac.compare_digest(values.get("binding", ""), _token_hash(binding)):
        _record_failure(path, None, address, door, "%s: another browser's ceremony" % provider)
        return _oidc_refused("failed", label)
    invite_hash = used[1]
    keys = _keys(path, None, address)
    if not _admit(keys):
        return _oidc_refused("failed", label, values)   # the lock's own event was written when it locked
    try:
        try:
            email, sub, name, why = check(values)
            why = why or ("not vouched for" if email is None or not sub else None)
        except Unavailable as e:
            email, name, why, code = None, None, "the provider did not answer (%s)" % e, "away"
        if why is None:
            email, subject = _folded(email), "%s %s" % (provider, sub)

            def look(cur):
                row = store.person(cur, email=email)
                if row is not None and store.expired(cur, row["id"], _expired_before(now)):
                    row = None   # asks afresh: _add's write deletes it first
                return (row, store.subject_of(cur, row["id"]), store.asked_at(cur, row["id"])) if row else (None,) * 3
            found, bound, asked = (None, None, None) if invite_hash else store.read(path, look)
            other = bound not in (None, subject)
            why = ("disabled" if found and found["disabled_at"]
                   else "an email they set themselves, not yet the admin's" if bound == store.SET_BY_THEMSELVES
                   else "another %s account than the first that signed in" % provider if other else None)
            code = "turned-away" if found and found["disabled_at"] else "not-invited" if other else code
    except BaseException:
        _settle(keys, failed=True)
        raise
    asks = why is None and not invite_hash and found is None
    if why is None and invite_hash:
        return _invite_with_provider(path, keys, now, invite_hash, email, subject, door, user_agent, address,
                                     provider, label, values)
    # A request, and each try of one still asking, counts against the address as a failure does: a stranger tries
    # ADDRESS_LIMIT times, not without end.
    locked = _settle(keys, failed=why is not None or asks or bool(asked))
    if why is not None:
        _record_failure(path, found, address, door, "%s: %s" % (provider, why), locked)
        return _oidc_refused(code, label, values)
    if asks:
        return _ask_to_join(path, provider, label, values, email, name, subject, address, door, locked)
    keep = values.get("keep") is True

    def open_it(conn):
        row = store.person(conn, person_id=found["id"])
        person = _person(conn, row)
        if (person is None or row["email"] != email
                or store.subject_of(conn, person.id) not in (None, subject)):
            return None   # disabled, or their email set again, while the provider was asked
        opened = _open_session(conn, now, person, keep, door, user_agent, address, provider)
        if not isinstance(opened, _Shut):
            store.bind_subject(conn, person.id, subject)
        return opened, person.id
    return _opened(store.write(path, open_it), label, values, keep)


def _invite_with_provider(path, keys, now, invite_hash, email, subject, door, user_agent, address, provider, label,
                          values):
    """sign_in_with_oidc's invite, accepted (`_accept_with_provider`), and only then counted under `keys`: each
    refusal but the invited person's own wait for a library (`no-access`, `waiting`) is a failure against the
    address, as the sign-in page's are, so a link that is kept (the admin's at the public door) is tried
    ADDRESS_LIMIT times, not without end. A refusal that wrote no `failed` event of its own is written one."""
    try:
        answer = store.write(path, lambda conn: _accept_with_provider(
            conn, now, invite_hash, email, subject, door, user_agent, address, provider))
    except BaseException:
        _settle(keys, failed=True)
        raise
    shut = answer if isinstance(answer, _Shut) else answer[0] if isinstance(answer[0], _Shut) else None
    refused = shut is not None and shut.code not in ("no-access", "waiting")
    locked = _settle(keys, failed=refused)
    written = refused and shut.code == "passkey-only"   # _shut wrote its failed event
    if refused and (locked or not written):
        _record_failure(path, None, address, door, None if written else "%s: an invite, %s" % (provider, shut.code),
                        locked)
    return _opened(answer, label, values, False)


def _opened(answer, label, values, keep):
    """A provider's sign-in answered by its write: (token, person_id) signed in, else a `_Shut` or None (`failed`)."""
    if answer is None or isinstance(answer, _Shut):
        return _oidc_refused(answer.code if answer else "failed", label, values)
    if isinstance(answer[0], _Shut):
        return _oidc_refused(answer[0].code, label, values)
    result = Result(attempted=1, changed=1)
    result.details.update(token=answer[0], person_id=answer[1], next=values.get("next"), keep=keep)
    return result


#: The longest login made from an email's local part, leaving room for the digits that make it unique.
_ASKER_LOGIN = 56


def _ask_to_join(path, provider, label, values, email, name, subject, address, door, locked):
    """A request to join by the provider account `subject` whose verified `email` no account has: the person made
    (`_add`, no library), named `name` as the provider gives it (else the email's local part), their login the local
    part made unique; refused `waiting` either way, `turned-away` or `full` as `_add` says. A request made is told to
    the owner's phone once its write committed (alerts.REQUEST_TO_JOIN, with how many wait when more than one)."""
    local = email.partition("@")[0]
    login = re.sub(r"[^\w.-]", "", local)[:_ASKER_LOGIN] or "guest"
    shown = shown_only(name or "").strip()[:100].strip()
    made = _add(path, login, shown or local[:100], email, False, None, None, False, None, address, subject=subject)
    if made.changed:
        waiting = made.details["waiting"]
        alerts.tell(alerts.REQUEST_TO_JOIN, waiting if waiting > 1 else None)
    if locked:
        _record_failure(path, None, address, door, "%s: asked to join" % provider, locked)
    return _oidc_refused(made.details.get("said", "failed") if made.refused else "waiting", label, values)


def _accept_with_provider(conn, now, invite_hash, email, subject, door, user_agent, address, provider):
    """The invite of `invite_hash` accepted with the provider account `subject`, in the caller's write: its verified
    `email` and the account bound to the invited person, the invite spent, their other sessions ended, then a session
    (`_open_session`). `_Shut` `invite-gone` when the invite went first (a second browser), `email-taken` when another
    person has the email: nothing written. The `_shut` of who may not come in this way is asked first: the admin at
    the public door (`passkey-only`) binds nothing and the invite is kept, since whoever holds the link chose the
    account; one with no library yet (`no-access`, `waiting`) is bound and the invite spent all the same, its `_Shut`
    answered in place of a session, so Continue with Google on the sign-in page finds them once they are given one."""
    person = _person(conn, _invited(conn, invite_hash, now, store.INVITE))
    if person is None:
        return _Shut("invite-gone")
    _expire(conn, now)
    holder = store.person(conn, email=email)
    if holder is not None and holder["id"] != person.id:
        return _Shut("email-taken")
    shut = _shut(conn, now, person, door, address, provider)
    if shut is not None and shut.code == "passkey-only":
        return shut
    if not store.use_invite(conn, invite_hash, _text(now), store.INVITE):
        return _Shut("invite-gone")
    store.bind_account(conn, person.id, email, subject)
    store.end_sessions_of(conn, person.id)
    _event(conn, now, person.id, "%s account bound" % provider, address, "from an invite, at %s%s" % (
        email.rpartition("@")[2], "" if shut is None else ", no library yet"))
    return shut or _open_session(conn, now, person, False, door, user_agent, address, provider), person.id


def events(path, person_id=None, newest=None, kind=None, door=None, days=None, before=None):
    """The audit trail, oldest first: (at, person_id, kind, address, detail, door, id), as store.events narrows it, `days`
    the last so many (EVENTS_KEPT at most: no older one is held). With `newest`, that many, the newest first."""
    since = None if days is None else _text(_now() - datetime.timedelta(days=min(days, EVENTS_KEPT.days)))
    return store.read(path, lambda cur: store.events(cur, person_id, newest, kind, door, since, before))


def doors_since(path):
    """When the oldest event kept that holds its door was, or None: one from before doors were kept holds none, and no
    choice of a door finds it."""
    return store.read(path, store.first_door)


def event_kinds(path):
    """The kinds of the events kept, each once: what a list of them may be narrowed to."""
    return store.read(path, store.event_kinds)
