"""The accounts file: who may sign in, to which libraries, and what happened when they did.

One SQLite file for the home, `data/accounts/accounts.db` (docs/plans/logins-roles-and-public-access.md, "Accounts and
sign-in"), never inside a library: a person spans libraries, and a library copied to another machine must not carry
its owner's password hashes. It sits in a folder of its own and not beside the libraries as `data/accounts.db`: every
.db file in the data folder is a library to the picker (tagpup.core.library.picker_names), and one named `accounts`
would be offered, and opened and migrated as a library.

Its schema has a version of its own (PRAGMA user_version), made whole by the first write that finds the file without
one (`write(..., make=True)`, which only the first admin's making asks). A read, and any other write, of a file that is
not there, cannot be read, or holds another version raises Unavailable: no caller can take a missing file for "no
accounts, nobody signs in, so let everyone in". An older version is brought up by `upgrade`, one write the remote door
makes as it starts (docs/plans/passkeys-and-google-sign-in.md): each step only adds tables or columns, so the people,
passwords and sessions of an older version stay as they were.

Written only by tagpup.services.accounts. Instants are UTC text, `2026-12-11T09:30:00Z`, fixed width, so they compare
as text in SQL and as datetimes in the service. Tokens are stored only as their SHA-256.
"""
import os
import sqlite3
import threading

from tagpup.core.result import Unavailable
from tagpup.store import db

#: The folder in the data folder that holds the accounts file, and the file.
FOLDER = "accounts"
FILE = "accounts.db"

#: The version the code below reads and writes.
SCHEMA_VERSION = 7

#: Version 1's tables; each later version's additions are in _UPGRADES.
_TABLES = (
    """CREATE TABLE people (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           login TEXT NOT NULL UNIQUE,
           email TEXT UNIQUE,
           display_name TEXT NOT NULL,
           password_hash TEXT,
           is_admin INTEGER NOT NULL DEFAULT 0,
           disabled_at TEXT,
           created_at TEXT NOT NULL,
           password_changed_at TEXT)""",
    """CREATE TABLE grants (
           person_id INTEGER NOT NULL REFERENCES people(id),
           library TEXT NOT NULL,
           role TEXT NOT NULL CHECK (role IN ('viewer', 'contributor')),
           PRIMARY KEY (person_id, library))""",
    """CREATE TABLE sessions (
           token_hash TEXT PRIMARY KEY,
           person_id INTEGER NOT NULL REFERENCES people(id),
           created_at TEXT NOT NULL,
           last_seen_at TEXT NOT NULL,
           expires_at TEXT NOT NULL,
           keep INTEGER NOT NULL DEFAULT 0,
           door TEXT NOT NULL,
           user_agent TEXT,
           address TEXT)""",
    "CREATE INDEX sessions_by_person ON sessions(person_id)",
    """CREATE TABLE invites (
           token_hash TEXT PRIMARY KEY,
           person_id INTEGER NOT NULL REFERENCES people(id),
           created_at TEXT NOT NULL,
           expires_at TEXT NOT NULL,
           used_at TEXT)""",
    "CREATE INDEX invites_by_person ON invites(person_id)",
    """CREATE TABLE events (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           at TEXT NOT NULL,
           person_id INTEGER,
           kind TEXT NOT NULL,
           address TEXT,
           detail TEXT)""",
    "CREATE INDEX events_by_time ON events(at)",
    "CREATE INDEX events_by_person ON events(person_id, at)",
)

#: What each version adds to the one before it, by the version it makes.
_UPGRADES = {
    # A person's passkeys (WebAuthn credentials: the id and the COSE public key, base64url, as the browser gave them),
    # and the pending ceremonies: a passkey challenge (later an OpenID Connect state's values), one use, short-lived,
    # kept in the file so a restart between the options and the answer loses nothing.
    2: ("""CREATE TABLE passkeys (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               person_id INTEGER NOT NULL REFERENCES people(id),
               credential_id TEXT NOT NULL UNIQUE,
               public_key TEXT NOT NULL,
               sign_count INTEGER NOT NULL DEFAULT 0,
               name TEXT NOT NULL,
               created_at TEXT NOT NULL,
               last_used_at TEXT)""",
        "CREATE INDEX passkeys_by_person ON passkeys(person_id)",
        """CREATE TABLE ceremonies (
               id_hash TEXT PRIMARY KEY,
               purpose TEXT NOT NULL,
               person_id INTEGER REFERENCES people(id),
               invite_hash TEXT,
               secret TEXT NOT NULL,
               created_at TEXT NOT NULL,
               expires_at TEXT NOT NULL,
               used_at TEXT)""",
        "CREATE INDEX ceremonies_by_expiry ON ceremonies(expires_at)"),
    # The provider account that first signed in by the person's email (`<provider> <sub>`): another account that comes
    # to hold the address later is refused until the admin sets the email again, which forgets it. Or, since
    # 2026-12-30 (DECISIONS), SET_BY_THEMSELVES: an email the person set on My account, no provider's way in until
    # the admin sets it; an older app reads it as another account and refuses it too. NULL: none bound yet.
    3: ("ALTER TABLE people ADD COLUMN provider_subject TEXT",),
    # When a person made by their own Google sign-in asked to join (docs/plans/ask-to-join-with-google.md); cleared by
    # the admin's Let in, never by the person. A person the admin made never has one.
    # And whether the admin lets the person make public share links (0: not; the checks and the switch are another
    # cut's: docs/plans/public-share-links.md).
    4: ("ALTER TABLE people ADD COLUMN asked_at TEXT",
        "ALTER TABLE people ADD COLUMN may_share INTEGER NOT NULL DEFAULT 0"),
    # What a one-time link is for (docs/plans/add-a-phone-passkey.md): an invite (every row before), or a phone link,
    # the admin's own, that makes a passkey at the public door; and which door a passkey is for: NULL the private
    # address's (every passkey before), `public` one made by a phone link, whose every session is the public door's.
    5: ("ALTER TABLE invites ADD COLUMN purpose TEXT NOT NULL DEFAULT 'invite'",
        "ALTER TABLE passkeys ADD COLUMN door TEXT"),
    # When a session was last proven by its person in it (docs/plans/confirm-in-place.md): NULL, never since it was
    # opened (every session before). A confirm marks it; it never moves created_at, which the 90 days count from.
    6: ("ALTER TABLE sessions ADD COLUMN confirmed_at TEXT",),
    # The door a sign-in, a failed one or a lock came by, as the server says it (docs/plans/admin-redesign.md, decision
    # 4): NULL for every other kind, and for every event before.
    7: ("ALTER TABLE events ADD COLUMN door TEXT",),
}

#: What a one-time link (an invites row) is for: an invite of a person, or the admin's link adding a phone's passkey at
#: the public door. One never answers for the other.
INVITE, PHONE_LINK = "invite", "phone"

UNAVAILABLE = "Sign-in is unavailable: the accounts file %s"

_PERSON = "id, login, email, display_name, password_hash, is_admin, disabled_at, may_share"


def file_in(data_folder):
    """Where the accounts file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


def home_of(path):
    """The data folder of the home whose accounts file is `path` (file_in's inverse)."""
    return os.path.dirname(os.path.dirname(path))


def _version(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _unavailable(error):
    return Unavailable(UNAVAILABLE % ("cannot be read (%s)" % type(error).__name__))


def _check_version(version):
    if version != SCHEMA_VERSION:
        raise Unavailable(UNAVAILABLE % ("is of version %d, not %d" % (version, SCHEMA_VERSION)))


#: How many writes of an accounts file this process has committed (writes()), and its guard.
_written = [0]
_written_guard = threading.Lock()


def writes():
    """How many writes of an accounts file this process has committed: what a reader that keeps an answer lets it go
    by, so this process's own write is seen at once."""
    return _written[0]


def _wrote():
    with _written_guard:
        _written[0] += 1


def is_there(path):
    """Is there an accounts file at `path`? The one place it is asked: read and write refuse one that is not (Unavailable),
    and a caller to whom that means nobody has an account yet asks first."""
    return os.path.isfile(path)   # unbounded: the home's accounts file, not a photo


def read(path, work, timeout=None):
    """`work(cursor)` on the accounts file, read-only, waiting `timeout` seconds for a lock (None: the busy timeout).
    Unavailable when it is not there or cannot be read."""
    if not is_there(path):
        raise Unavailable(UNAVAILABLE % "is not there")

    def checked(cursor):
        _check_version(_version(cursor))
        return work(cursor)
    return _reading(path, checked, timeout)


def _reading(path, work, timeout=None):
    try:
        return db.read_with_connection(path, work, timeout=timeout)
    except Unavailable:
        raise
    except sqlite3.DatabaseError as error:
        raise _unavailable(error) from error


def _not_made(conn, version):
    """Is the file not made yet: of version 0 with no tables, as SQLite leaves a file whose first write failed? What
    write(make=True) makes whole, and to anyone() a file nobody has an account in."""
    return version == 0 and not conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()


def anyone(path):
    """Has anyone an account at `path`? False when the file is not there, not made yet (_not_made) or holds nobody:
    all a claim that failed in its write can leave. Unavailable when it cannot be read, or is of another version."""
    if not is_there(path):
        return False

    def asked(cursor):
        version = _version(cursor)
        if _not_made(cursor, version):
            return False
        _check_version(version)
        return count_people(cursor) > 0
    return _reading(path, asked)


def write(path, work, make=False):
    """`work(conn)` in one IMMEDIATE transaction on the accounts file, under its write lock, committed after.
    With `make`, a file that is not there, or holds no tables yet, is made whole first, in the same transaction: two
    processes making it at once make it once. Unavailable otherwise, as read."""
    if not make and not is_there(path):
        raise Unavailable(UNAVAILABLE % "is not there")
    if make:
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def run(conn):
        db.begin(conn, immediate=True)
        version = _version(conn)
        if make and _not_made(conn, version):
            for statement in _TABLES:
                conn.execute(statement)
            version = _upgraded(conn, 1)
        _check_version(version)
        return work(conn)
    try:
        done = db.write_with_connection(path, run, label="accounts write")
    except (Unavailable, sqlite3.IntegrityError):
        raise
    except sqlite3.DatabaseError as error:
        raise _unavailable(error) from error
    _wrote()
    return done


def _upgraded(conn, version):
    """The file of `version` brought up to SCHEMA_VERSION in the caller's transaction, by each step's additions."""
    for step in range(version + 1, SCHEMA_VERSION + 1):
        for statement in _UPGRADES[step]:
            conn.execute(statement)
    conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
    return SCHEMA_VERSION


def upgrade(path):
    """A file of an older version brought up to SCHEMA_VERSION, in one IMMEDIATE transaction under its write lock: a
    crash part-way leaves it as it was, and of two processes at once one upgrades and the other finds it done. The
    version it was, or None when there was nothing to do (no file, or of this version). A file of a newer version is
    left alone, which read and write then refuse; Unavailable when it cannot be read."""
    if not is_there(path):
        return None

    def run(conn):
        db.begin(conn, immediate=True)
        version = _version(conn)
        if not 1 <= version < SCHEMA_VERSION:
            return None
        _upgraded(conn, version)
        return version
    try:
        was = db.write_with_connection(path, run, label="accounts upgrade")
    except sqlite3.DatabaseError as error:
        raise _unavailable(error) from error
    _wrote()
    return was


# --- people and grants ---

def count_people(conn):
    return conn.execute("SELECT COUNT(*) FROM people").fetchone()[0]


def person(conn, person_id=None, login=None, email=None):
    """The person row (a dict) by id, case-folded login or case-folded email; None when there is none."""
    column, value = next((c, v) for c, v in (("id", person_id), ("login", login), ("email", email)) if v is not None)
    found = conn.execute("SELECT %s FROM people WHERE %s = ?" % (_PERSON, column), (value,))
    return _as_dict(found)


def _as_dict(found):
    """The one row a cursor found, as a dict by its columns' names; None when it found none."""
    row = found.fetchone()
    return dict(zip([column[0] for column in found.description], row)) if row else None


def first_admin(conn):
    """The person row (a dict) of the first admin made who is not disabled, the lowest id; None when there is none."""
    return _as_dict(conn.execute("SELECT %s FROM people WHERE is_admin = 1 AND disabled_at IS NULL ORDER BY id LIMIT 1"
                                 % _PERSON))


def add_person(conn, login, email, display_name, is_admin, at, password_hash=None, subject=None):
    """A person; with `subject` (`<provider> <sub>`), one who asked to join by that provider account, `asked_at` set to
    `at`. Their id. A person the admin makes names neither column."""
    if subject is None:
        return conn.execute(
            "INSERT INTO people (login, email, display_name, password_hash, is_admin, created_at, password_changed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (login, email, display_name, password_hash, 1 if is_admin else 0, at, at if password_hash else None)).lastrowid
    cursor = conn.execute(
        "INSERT INTO people (login, email, display_name, password_hash, is_admin, created_at, password_changed_at, "
        "provider_subject, asked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (login, email, display_name, password_hash, 1 if is_admin else 0, at, at if password_hash else None, subject,
         at if subject else None))
    return cursor.lastrowid


def free_login(conn, stem):
    """`stem`, or `stem2`, `stem3` ... the first no person has."""
    login, n = stem, 1
    while conn.execute("SELECT 1 FROM people WHERE login = ?", (login,)).fetchone():
        n += 1
        login = "%s%d" % (stem, n)
    return login


#: Asked: one who asked to join and is not let in, waiting or turned away (who they are; asked_at, let_in and
#: remove_asker ask it).
_ASKED = "asked_at IS NOT NULL"
#: Waiting: asked, not turned away, and asked after `?` (the service's now less how long a request is kept).
_WAITING = _ASKED + " AND disabled_at IS NULL AND asked_at > ?"
#: Expired: asked, and asked (waiting) or turned away at `?` or before: the rows expire_askers deletes, and the ones
#: everyone() and expired() pass over until it has. Never true of one let in (asked_at cleared).
_EXPIRED = _ASKED + " AND COALESCE(disabled_at, asked_at) <= ?"
#: The rows of a person that go with them.
_THEIRS = ("sessions", "invites", "ceremonies", "passkeys", "grants")


def asked_at(conn, person_id):
    """When the person asked to join, or None: not asking (or made by the admin)."""
    row = conn.execute("SELECT asked_at FROM people WHERE id = ?", (person_id,)).fetchone()
    return row[0] if row else None


def waiting(conn, since):
    """How many wait to be let in (_WAITING): asked after `since`, not let in, not turned away."""
    return conn.execute("SELECT COUNT(*) FROM people WHERE " + _WAITING, (since,)).fetchone()[0]


def waiting_through(conn, since, through):
    """The ids of those waiting (_WAITING, asked after `since`) who asked at `through` or before, oldest first."""
    return [person_id for person_id, in conn.execute(
        "SELECT id FROM people WHERE " + _WAITING + " AND asked_at <= ? ORDER BY asked_at, id", (since, through))]


def expired(conn, person_id, before):
    """Is the person one whose request expired (_EXPIRED at `before`), not yet deleted?"""
    return conn.execute("SELECT 1 FROM people WHERE id = ? AND " + _EXPIRED, (person_id, before)).fetchone() is not None


def expire_askers(conn, before):
    """Every request expired at `before` (_EXPIRED), waiting or turned away, deleted with every row of theirs, as
    remove_asker deletes one. Their events stay. How many people were deleted."""
    for table in _THEIRS:
        conn.execute("DELETE FROM %s WHERE person_id IN (SELECT id FROM people WHERE %s)" % (table, _EXPIRED), (before,))
    return conn.execute("DELETE FROM people WHERE " + _EXPIRED, (before,)).rowcount


def let_in(conn, person_id, enable=True):
    """The person no longer asking: the admin let them in, and with `enable` a turn away undone (disabled_at cleared
    too); without, only their asking ended (a library granted them by set_grant). Rows changed: 0 when they were not
    asking."""
    return conn.execute("UPDATE people SET asked_at = NULL%s WHERE id = ? AND %s"
                        % (", disabled_at = NULL" if enable else "", _ASKED), (person_id,)).rowcount


def remove_asker(conn, person_id):
    """One who asked to join, asking or turned away (asked_at set; never an admin), removed with every row of theirs:
    sessions, invites, ceremonies, passkeys and grants. Their events stay, naming an id no one has again (people's ids
    are AUTOINCREMENT). Rows changed of people: 0 when they are not one who asks."""
    if not conn.execute("SELECT 1 FROM people WHERE id = ? AND %s AND is_admin = 0" % _ASKED, (person_id,)).fetchone():
        return 0
    for table in _THEIRS:
        conn.execute("DELETE FROM %s WHERE person_id = ?" % table, (person_id,))
    return conn.execute("DELETE FROM people WHERE id = ?", (person_id,)).rowcount


def set_password(conn, person_id, password_hash, at, was=None):
    """The person's password hash set, and when (`at`; None keeps the last); with `was`, only while it still is `was`.
    Rows changed."""
    if was is None:
        return conn.execute("UPDATE people SET password_hash = ?, password_changed_at = ? WHERE id = ?",
                            (password_hash, at, person_id)).rowcount
    return conn.execute("UPDATE people SET password_hash = ?, password_changed_at = COALESCE(?, password_changed_at) "
                        "WHERE id = ? AND password_hash = ?", (password_hash, at, person_id, was)).rowcount


def set_email(conn, person_id, email):
    """The person's email set (stored case-folded by the service), or None for none, and the provider account that
    signed in by the one before forgotten. Rows changed."""
    return conn.execute("UPDATE people SET email = ?, provider_subject = NULL WHERE id = ?", (email, person_id)).rowcount


#: What `provider_subject` holds once the person set their email themselves (set_details): no space, so never a
#: provider account's `<provider> <sub>`. A provider's sign-in by that email is refused until the admin sets it
#: (set_email) or a new invite starts the person's ways in afresh (forget_provider).
SET_BY_THEMSELVES = "set-by-themselves"


def subject_of(conn, person_id):
    """The provider account (`<provider> <sub>`) that first signed in by the person's email, SET_BY_THEMSELVES when they
    set the email themselves, or None."""
    row = conn.execute("SELECT provider_subject FROM people WHERE id = ?", (person_id,)).fetchone()
    return row[0] if row else None


def bind_account(conn, person_id, email, subject):
    """The person's email (case-folded) and the provider account (`<provider> <sub>`) that vouches for it set together:
    an invite accepted with that account. Rows changed."""
    return conn.execute("UPDATE people SET email = ?, provider_subject = ? WHERE id = ?",
                        (email, subject, person_id)).rowcount


def bind_subject(conn, person_id, subject):
    """The provider account (`<provider> <sub>`) that signed in by the person's email kept, when none is yet. Rows
    changed."""
    return conn.execute("UPDATE people SET provider_subject = ? WHERE id = ? AND provider_subject IS NULL",
                        (subject, person_id)).rowcount


def disable(conn, person_id, at):
    return conn.execute("UPDATE people SET disabled_at = ? WHERE id = ? AND disabled_at IS NULL",
                        (at, person_id)).rowcount


def enable(conn, person_id):
    """A person turned off turned on again."""
    return conn.execute("UPDATE people SET disabled_at = NULL WHERE id = ? AND disabled_at IS NOT NULL",
                        (person_id,)).rowcount


def set_details(conn, person_id, display_name, email):
    """The person's display name and email (case-folded, or None) set by themselves; a new email forgets the provider
    account that signed in by the old and is marked SET_BY_THEMSELVES, no provider's way in until the admin sets it
    (an email cleared is no mark: there is nothing for the admin to set). Rows changed: 0 when both were so already."""
    return conn.execute(
        "UPDATE people SET display_name = ?, email = ?, "
        "provider_subject = CASE WHEN email IS ? THEN provider_subject ELSE ? END "
        "WHERE id = ? AND (display_name != ? OR email IS NOT ?)",
        (display_name, email, email, None if email is None else SET_BY_THEMSELVES, person_id, display_name,
         email)).rowcount


def forget_provider(conn, person_id):
    """The person's provider account forgotten, and their email with it when they set it themselves
    (SET_BY_THEMSELVES, never on an empty email: set_details); an email the admin set is kept: what a new invite
    does. Rows changed: 0 when there was nothing to forget."""
    return conn.execute(
        "UPDATE people SET email = CASE WHEN provider_subject IS ? THEN NULL ELSE email END, provider_subject = NULL "
        "WHERE id = ? AND provider_subject IS NOT NULL", (SET_BY_THEMSELVES, person_id)).rowcount


def everyone(conn, expired_before):
    """Every person, by login, but one whose request expired at `expired_before` (_EXPIRED): (id, login, email,
    display_name, is_admin, disabled_at, has_password, last_seen_at, passkeys, asked_at, may_share, email_theirs),
    email_theirs whether they set the email themselves (SET_BY_THEMSELVES), last_seen_at the latest of their sessions'
    last sights and their sign-ins (a session signed out is gone; its sign-in is not), passkeys how many they have,
    asked_at when they asked to join (None: not asking)."""
    return conn.execute(
        "SELECT p.id, p.login, p.email, p.display_name, p.is_admin, p.disabled_at, p.password_hash IS NOT NULL, "
        "(SELECT MAX(seen) FROM (SELECT s.last_seen_at AS seen FROM sessions s WHERE s.person_id = p.id "
        "UNION ALL SELECT e.at FROM events e WHERE e.person_id = p.id AND e.kind = 'signed in')), "
        "(SELECT COUNT(*) FROM passkeys k WHERE k.person_id = p.id), p.asked_at, p.may_share, "
        "p.provider_subject IS ? FROM people p WHERE NOT (%s) ORDER BY p.login" % _EXPIRED,
        (SET_BY_THEMSELVES, expired_before)).fetchall()


def set_may_share(conn, person_id, may):
    """Whether the person may make public links set (1 or 0). Rows changed: 0 when it already was so."""
    return conn.execute("UPDATE people SET may_share = ? WHERE id = ? AND may_share != ?",
                        (int(may), person_id, int(may))).rowcount


def set_admin(conn, person_id, is_admin):
    """Whether the person is an admin set (1 or 0). Rows changed: 0 when it already was so."""
    return conn.execute("UPDATE people SET is_admin = ? WHERE id = ? AND is_admin != ?",
                        (int(is_admin), person_id, int(is_admin))).rowcount


def every_grant(conn):
    """(person_id, library, role) of every grant."""
    return conn.execute("SELECT person_id, library, role FROM grants").fetchall()


#: A way in, of the row of `people`: a password, or a passkey of the private address (door NULL) but the one passkey id
#: bound to its `?` (None: none left out). A public door's passkey signs in capped, a contributor, so it is no way in
#: (owner, 2026-12-20, add-a-phone-passkey.md). The one rule admins_who_sign_in and signs_in_without ask.
_A_WAY_IN = ("(password_hash IS NOT NULL OR EXISTS (SELECT 1 FROM passkeys k WHERE k.person_id = people.id "
             "AND k.door IS NULL AND k.id IS NOT ?))")


def admins_who_sign_in(conn, but):
    """How many admins but person `but` are not disabled and have a way in (_A_WAY_IN): who could sign in as admin."""
    return conn.execute("SELECT COUNT(*) FROM people WHERE is_admin = 1 AND disabled_at IS NULL AND " + _A_WAY_IN +
                        " AND id != ?", (None, but)).fetchone()[0]


def signs_in_without(conn, person_id, passkey_id):
    """Whether the person keeps a way in (_A_WAY_IN) once their passkey `passkey_id` is gone."""
    return bool(conn.execute("SELECT EXISTS (SELECT 1 FROM people WHERE id = ? AND " + _A_WAY_IN + ")",
                             (person_id, passkey_id)).fetchone()[0])


def grants_of(conn, person_id):
    """{library file name, case-folded: role}."""
    return dict(conn.execute("SELECT library, role FROM grants WHERE person_id = ?", (person_id,)))


def set_grant(conn, person_id, library, role):
    """The person's role in `library` set, or taken away when `role` is None. Rows changed."""
    if role is None:
        return conn.execute("DELETE FROM grants WHERE person_id = ? AND library = ?", (person_id, library)).rowcount
    return conn.execute(
        "INSERT INTO grants (person_id, library, role) VALUES (?, ?, ?) "
        "ON CONFLICT (person_id, library) DO UPDATE SET role = excluded.role WHERE role != excluded.role",
        (person_id, library, role)).rowcount


# --- sessions ---

def add_session(conn, token_hash, person_id, at, expires_at, keep, door, user_agent, address):
    conn.execute(
        "INSERT INTO sessions (token_hash, person_id, created_at, last_seen_at, expires_at, keep, door, user_agent, "
        "address) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (token_hash, person_id, at, at, expires_at, 1 if keep else 0, door, user_agent, address))


def session(conn, token_hash):
    """(person_id, last_seen_at, expires_at, keep, created_at, door, confirmed_at) of a session, or None."""
    return conn.execute("SELECT person_id, last_seen_at, expires_at, keep, created_at, door, confirmed_at FROM sessions "
                        "WHERE token_hash = ?", (token_hash,)).fetchone()


def confirm_session(conn, token_hash, at):
    """The session proven by its person at `at` (a password or a passkey asked again in it): the one writer of
    confirmed_at. Rows changed."""
    return conn.execute("UPDATE sessions SET confirmed_at = ? WHERE token_hash = ?", (at, token_hash)).rowcount


def touch_session(conn, token_hash, was_seen_at, seen_at, expires_at):
    """A session's last sight and expiry moved, only while its last sight is still `was_seen_at`: of two lookups in
    the same minute one writes. Rows changed."""
    return conn.execute(
        "UPDATE sessions SET last_seen_at = ?, expires_at = ? WHERE token_hash = ? AND last_seen_at = ?",
        (seen_at, expires_at, token_hash, was_seen_at)).rowcount


def end_session(conn, token_hash):
    return conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,)).rowcount


def sessions_of(conn, person_id, token_hash, now):
    """(rowid, created_at, last_seen_at, expires_at, keep, door, user_agent, address, whether it is the session
    `token_hash`) of each of the person's sessions not expired at `now`, the last seen first. A session is named by its
    rowid, its moment and its person: its key is its token's hash, which no caller is given."""
    return conn.execute("SELECT rowid, created_at, last_seen_at, expires_at, keep, door, user_agent, address, "
                        "token_hash = ? FROM sessions WHERE person_id = ? AND expires_at > ? "
                        "ORDER BY last_seen_at DESC, rowid DESC", (token_hash, person_id, now)).fetchall()


def end_session_named(conn, person_id, rowid, created_at):
    """The person's session of that row, made at that moment, ended; a row number used again since matches nothing.
    Rows changed."""
    return conn.execute("DELETE FROM sessions WHERE rowid = ? AND person_id = ? AND created_at = ?",
                        (rowid, person_id, created_at)).rowcount


def open_sessions(conn, now):
    """(door, person_id, last_seen_at, created_at, keep, token_hash, expires_at) of every session whose stored end is
    after `now`."""
    return conn.execute("SELECT door, person_id, last_seen_at, created_at, keep, token_hash, expires_at FROM sessions "
                        "WHERE expires_at > ?", (now,)).fetchall()


def end_session_at(conn, token_hash, expires_at):
    """A session's stored end brought down to `expires_at`, never moved later. Rows changed."""
    return conn.execute("UPDATE sessions SET expires_at = ? WHERE token_hash = ? AND expires_at > ?",
                        (expires_at, token_hash, expires_at)).rowcount


def end_sessions_at(conn, door):
    """Every session opened at `door` ended, expired or not. Rows changed."""
    return conn.execute("DELETE FROM sessions WHERE door = ?", (door,)).rowcount


def end_sessions_of(conn, person_id, expired_before=None, but=None):
    """The person's sessions ended: every one, every one but the session `but` (a token hash), or with `expired_before`
    only those expired by then. Rows changed."""
    if but is not None:
        return conn.execute("DELETE FROM sessions WHERE person_id = ? AND token_hash != ?", (person_id, but)).rowcount
    if expired_before is None:
        return conn.execute("DELETE FROM sessions WHERE person_id = ?", (person_id,)).rowcount
    return conn.execute("DELETE FROM sessions WHERE person_id = ? AND expires_at <= ?",
                        (person_id, expired_before)).rowcount


# --- invites ---

def replace_invites(conn, person_id, token_hash, at, expires_at, purpose):
    """The person's one link of `purpose` (INVITE or PHONE_LINK): every earlier one of theirs of that purpose not used
    yet is gone, so it no longer works, and `token_hash`'s written unless it is None."""
    conn.execute("DELETE FROM invites WHERE person_id = ? AND used_at IS NULL AND purpose = ?", (person_id, purpose))
    if token_hash is not None:
        conn.execute("INSERT INTO invites (token_hash, person_id, created_at, expires_at, purpose) VALUES (?, ?, ?, ?, ?)",
                     (token_hash, person_id, at, expires_at, purpose))


def invite(conn, token_hash, purpose):
    """(person_id, expires_at, used_at, created_at) of a link of `purpose`, or None."""
    return conn.execute("SELECT person_id, expires_at, used_at, created_at FROM invites WHERE token_hash = ? AND "
                        "purpose = ?", (token_hash, purpose)).fetchone()


def open_invites(conn, now, purpose):
    """(token_hash, created_at, expires_at) of every link of `purpose` unused and unexpired at `now`."""
    return conn.execute("SELECT token_hash, created_at, expires_at FROM invites WHERE purpose = ? AND used_at IS NULL "
                        "AND expires_at > ?", (purpose, now)).fetchall()


def end_invite_at(conn, token_hash, expires_at):
    """A link's stored end brought down to `expires_at`, never moved later. Rows changed."""
    return conn.execute("UPDATE invites SET expires_at = ? WHERE token_hash = ? AND expires_at > ?",
                        (expires_at, token_hash, expires_at)).rowcount


def use_invite(conn, token_hash, at, purpose):
    """The link of `purpose` marked used, only while it is unused and unexpired at `at`. Rows changed: 0 when another
    use won."""
    return conn.execute("UPDATE invites SET used_at = ? WHERE token_hash = ? AND purpose = ? AND used_at IS NULL "
                        "AND expires_at > ?", (at, token_hash, purpose, at)).rowcount


# --- passkeys ---

def add_passkey(conn, person_id, credential_id, public_key, sign_count, name, at, door=None):
    """A passkey of the person's, for `door` (None: the private address; `public`: made by a phone link);
    IntegrityError when its credential is someone's already. Its id."""
    return conn.execute(
        "INSERT INTO passkeys (person_id, credential_id, public_key, sign_count, name, created_at, door) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)", (person_id, credential_id, public_key, sign_count, name, at, door)).lastrowid


def passkey(conn, credential_id):
    """(id, person_id, public_key, sign_count, door, name) of the passkey with that credential id, or None."""
    return conn.execute("SELECT id, person_id, public_key, sign_count, door, name FROM passkeys WHERE credential_id = ?",
                        (credential_id,)).fetchone()


def passkeys_of(conn, person_id):
    """(id, name, created_at, last_used_at, credential_id, door) of each of the person's passkeys, oldest first."""
    return conn.execute("SELECT id, name, created_at, last_used_at, credential_id, door FROM passkeys "
                        "WHERE person_id = ? ORDER BY id", (person_id,)).fetchall()


def used_passkey(conn, passkey_id, sign_count, at):
    """A passkey's sign count and last use set, only while it is there and its count is below `sign_count`, or both are
    0 (a synced passkey keeps none): of two sign-ins checked against one count, the later count wins. Rows changed."""
    return conn.execute("UPDATE passkeys SET sign_count = ?, last_used_at = ? WHERE id = ? "
                        "AND (sign_count < ? OR (sign_count = 0 AND ? = 0))",
                        (sign_count, at, passkey_id, sign_count, sign_count)).rowcount


def remove_passkeys(conn, person_id, passkey_id=None):
    """The person's passkey of that id, or every one of theirs, removed. Rows changed."""
    if passkey_id is None:
        return conn.execute("DELETE FROM passkeys WHERE person_id = ?", (person_id,)).rowcount
    return conn.execute("DELETE FROM passkeys WHERE id = ? AND person_id = ?", (passkey_id, person_id)).rowcount


# --- ceremonies ---

def add_ceremony(conn, id_hash, purpose, person_id, invite_hash, secret, at, expires_at, most, of_one):
    """A pending ceremony, those expired by `at` removed first, so the table holds only the last few minutes'. Its pool
    is read from the stored columns: one bound to a person (person_id) is never refused, and replaces, in this write,
    the person's oldest pending of that purpose past `of_one`, so one person holds at most `of_one` of each purpose and
    never fills the home's pool; one of no person (a sign-in's, a provider's) is refused while `most` of no person are
    pending (unused). Whether it was written."""
    conn.execute("DELETE FROM ceremonies WHERE expires_at <= ?", (at,))
    if person_id is not None:
        conn.execute("DELETE FROM ceremonies WHERE id_hash IN (SELECT id_hash FROM ceremonies WHERE person_id = ? "
                     "AND purpose = ? AND used_at IS NULL ORDER BY created_at DESC, rowid DESC LIMIT -1 OFFSET ?)",
                     (person_id, purpose, of_one - 1))
    elif conn.execute("SELECT COUNT(*) FROM ceremonies WHERE person_id IS NULL "
                      "AND used_at IS NULL").fetchone()[0] >= most:
        return False
    conn.execute("INSERT INTO ceremonies (id_hash, purpose, person_id, invite_hash, secret, created_at, expires_at) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)", (id_hash, purpose, person_id, invite_hash, secret, at, expires_at))
    return True


def use_ceremony(conn, id_hash, purpose, at):
    """A ceremony of `purpose`, unused and unexpired at `at`, marked used: (person_id, invite_hash, secret), or None
    when there is no such one or another use won."""
    if not conn.execute("UPDATE ceremonies SET used_at = ? WHERE id_hash = ? AND purpose = ? AND used_at IS NULL "
                        "AND expires_at > ?", (at, id_hash, purpose, at)).rowcount:
        return None
    return conn.execute("SELECT person_id, invite_hash, secret FROM ceremonies WHERE id_hash = ?", (id_hash,)).fetchone()


# --- events ---

def add_event(conn, at, person_id, kind, address=None, detail=None, keep_after=None, door=None):
    """An event recorded, with the `door` it came by when it is a way in's; with `keep_after`, those before it removed
    (the audit trail is kept a year)."""
    if keep_after is not None:
        conn.execute("DELETE FROM events WHERE at < ?", (keep_after,))
    conn.execute("INSERT INTO events (at, person_id, kind, address, detail, door) VALUES (?, ?, ?, ?, ?, ?)",
                 (at, person_id, kind, address, detail, door))


def events(conn, person_id=None, newest=None, kind=None, door=None, since=None, before=None):
    """(at, person_id, kind, address, detail, door, id), oldest first: everyone's, or those of that person, that kind and
    that door, exactly, at `since` or later, and older than the event of id `before`. With `newest`, only that many, the
    newest first."""
    asked = [(term, value) for term, value in (
        ("person_id = ?", person_id), ("kind = ?", kind), ("door = ?", door), ("at >= ?", since), ("id < ?", before))
        if value is not None]
    where = " WHERE " + " AND ".join(term for term, _ in asked) if asked else ""
    order, most = (" ORDER BY id", []) if newest is None else (" ORDER BY id DESC LIMIT ?", [newest])
    return conn.execute("SELECT at, person_id, kind, address, detail, door, id FROM events" + where + order,
                        [value for _, value in asked] + most).fetchall()


def signed_in_from(conn, person_id):
    """The addresses the person signed in from, each once, by their "signed in" events (a way in's, kept a year). By
    the events' person index; a file of every version reads it."""
    return [address for address, in conn.execute(
        "SELECT DISTINCT address FROM events WHERE person_id = ? AND kind = 'signed in'", (person_id,))]


def locks_since(conn, kind, since):
    """The events of `kind` (a lock's, tagpup.services.accounts.LOCKED) at `since` or later, oldest first: (at, the
    login of its person or None, address, detail). By the events' time index; a file of every version reads it."""
    return conn.execute("SELECT e.at, p.login, e.address, e.detail FROM events e LEFT JOIN people p "
                        "ON p.id = e.person_id WHERE e.kind = ? AND e.at >= ? ORDER BY e.at", (kind, since)).fetchall()


def first_door(conn):
    """When the oldest event that holds a door was, or None."""
    return conn.execute("SELECT MIN(at) FROM events WHERE door IS NOT NULL").fetchone()[0]


def event_kinds(conn):
    """The kinds of the events kept, each once, by name."""
    return [kind for kind, in conn.execute("SELECT DISTINCT kind FROM events ORDER BY kind")]


def newest_of_kinds(conn, kinds):
    """The kind of the newest event kept of one of `kinds`, or None when none is kept."""
    found = conn.execute("SELECT kind FROM events WHERE kind IN (%s) ORDER BY id DESC LIMIT 1"
                         % ", ".join("?" * len(kinds)), tuple(kinds)).fetchone()
    return found[0] if found else None
