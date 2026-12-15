"""The gather file: the owner's event gatherings, what each source sent in, the accounts the sources read, and where each
imported file came from (docs/plans/event-gathering.md).

One SQLite file for the home, `data/gather/gather.db`, never inside a library: a gathering's senders and the family's
connected accounts are the home's, and a library copied to another machine must not carry another person's tokens. It
sits in a folder of its own, as the accounts, usage and collections files do: every .db file in the data folder is a
library to the picker (tagpup.core.library.picker_names), and one named `gather` would be offered, and opened and
migrated as a library.

Its schema has a version of its own, opened, versioned and made whole through the home file's one owner
(tagpup.store.home_file), in the first write's IMMEDIATE transaction: a crash before it commits leaves version 0 and
no table, and two processes making it at once make it once. Unlike the usage and collections files, a gathering is
never "nothing yet": only the write that makes a gathering asks `make=True`; a read, and any other write, of a file
that is not there (or has no schema yet) raises Unavailable, as one that cannot be read or holds a newer version does,
so no page takes a lost file for an empty queue. A file of an older version is brought up by its first read or write;
each step in `_UPGRADES` only adds.

What each table holds (wave 2 adds functions over them, never tables):
- `gatherings`: one event folder, named as the library holds the folder's row (`library` the library's file key,
  Library.file_key; `folder` its row form, tagpup.store.roots.to_row, compared as the library compares paths). The
  library keeps no folder id that outlives a rename (its `folders` rows are derived and renumbered), so a renamed folder
  is not followed by this row yet: a question the plan's "follows the folder's id" leaves open. The window is two UTC
  instants and the zone it was set in (an IANA name); the sources switched on are `gathering_sources`; the drop link's
  token is kept only as its SHA-256, its passcode only as a hash. `created_by` is the accounts file's people.id.
- `contributors`: who sent into a gathering: an account's person (`person_id`), or a name typed at the drop page, by
  the source they sent through, and the connected account it came through, if any.
- `candidates`: one file a source sent, in the holding area under `held_name`, by its content's SHA-256, until it is
  approved, rejected, imported or found a duplicate of another (`duplicate_of`). A remote id (the service's id of the
  item) is once per gathering, source and account (`account_id` 0: none); `taken_at` is a UTC instant and
  `taken_from` what it was read from. An imported one names the library and the photo row it became.
- `connected_accounts`: an admin's (`owner_person_id`) connection to a service, whose account it is (a person of the
  accounts file, or a typed name for a family member who has none), the name or address the service knows it by, its
  token (encrypted by tagpup.services.connected_accounts; never read but to use it: `ACCOUNT_COLUMNS` leaves it out).
- `provenance`: every sender of a file imported into a library, by the library and the photo's row id (`photos.id`,
  kept across a rename or move, as the photo's every other row is; never a path), with the DocumentID its row held at
  import; at most one of a photo's is its photographer, the kept file's sender.

Instants are UTC text, `2026-12-15T09:30:00Z`, fixed width, as the accounts file's, so they compare as text in SQL. A
person id is the accounts file's people.id, in another file: no foreign key reaches it.
"""
import os
import sqlite3

from tagpup.core import paths
from tagpup.core.result import Unavailable
from tagpup.store import home_file

#: The folder in the data folder that holds the gather file, and the file.
FOLDER = "gather"
FILE = "gather.db"

#: The version the code below reads and writes.
SCHEMA_VERSION = 1

#: The sources a gathering may switch on, and a candidate may come from. Not a CHECK in the schema: a CHECK cannot be
#: changed by a step that only adds, and a later source is one more name here.
SOURCES = ("drop", "google_picker", "onedrive", "takeout")
#: A candidate's states.
PENDING, APPROVED, REJECTED, IMPORTED, DUPLICATE = "pending", "approved", "rejected", "imported", "duplicate"
#: A connection's states.
CONNECTED, NEEDS_SIGN_IN, REMOVED = "connected", "needs_sign_in", "removed"

_TABLES = (
    """CREATE TABLE gatherings (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           library TEXT NOT NULL,
           folder TEXT NOT NULL COLLATE %s,
           window_start TEXT NOT NULL,
           window_end TEXT NOT NULL,
           zone TEXT NOT NULL,
           drop_token_hash TEXT UNIQUE,
           drop_passcode_hash TEXT,
           drop_closes_at TEXT,
           drop_opened_at TEXT,
           drop_closed_at TEXT,
           created_by INTEGER NOT NULL,
           created_at TEXT NOT NULL,
           updated_at TEXT NOT NULL,
           CHECK (window_start <= window_end))""" % paths.COLLATE,
    "CREATE INDEX gatherings_by_folder ON gatherings(library, folder)",
    """CREATE TABLE gathering_sources (
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           source TEXT NOT NULL,
           PRIMARY KEY (gathering_id, source)) WITHOUT ROWID""",
    """CREATE TABLE connected_accounts (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           owner_person_id INTEGER NOT NULL,
           for_person_id INTEGER,
           for_name TEXT,
           service TEXT NOT NULL,
           account_name TEXT NOT NULL,
           token BLOB,
           status TEXT NOT NULL DEFAULT 'connected' CHECK (status IN ('connected', 'needs_sign_in', 'removed')),
           last_used_at TEXT,
           created_at TEXT NOT NULL,
           CHECK ((for_person_id IS NULL) != (for_name IS NULL)))""",
    "CREATE INDEX connected_accounts_by_owner ON connected_accounts(owner_person_id, service)",
    """CREATE TABLE contributors (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           display_name TEXT NOT NULL,
           person_id INTEGER,
           source TEXT NOT NULL,
           account_id INTEGER REFERENCES connected_accounts(id),
           created_at TEXT NOT NULL)""",
    "CREATE INDEX contributors_by_gathering ON contributors(gathering_id)",
    """CREATE TABLE candidates (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           source TEXT NOT NULL,
           account_id INTEGER NOT NULL DEFAULT 0,
           remote_id TEXT,
           contributor_id INTEGER NOT NULL REFERENCES contributors(id),
           held_name TEXT NOT NULL,
           original_name TEXT,
           sha256 TEXT NOT NULL,
           size INTEGER NOT NULL,
           kind TEXT NOT NULL CHECK (kind IN ('photo', 'video')),
           taken_at TEXT,
           taken_from TEXT,
           width INTEGER,
           height INTEGER,
           status TEXT NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending', 'approved', 'rejected', 'imported', 'duplicate')),
           duplicate_of INTEGER REFERENCES candidates(id),
           out_of_window INTEGER NOT NULL DEFAULT 0,
           compressed INTEGER NOT NULL DEFAULT 0,
           imported_library TEXT,
           imported_photo_id INTEGER,
           created_at TEXT NOT NULL)""",
    "CREATE INDEX candidates_queue ON candidates(gathering_id, status, taken_at)",
    "CREATE INDEX candidates_by_hash ON candidates(sha256)",
    # The service's id once per gathering, source and account; led by the source and account so "seen before, in any
    # gathering" is read from it too.
    """CREATE UNIQUE INDEX candidates_by_remote_id ON candidates(source, account_id, remote_id, gathering_id)
           WHERE remote_id IS NOT NULL""",
    """CREATE TABLE provenance (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           library TEXT NOT NULL,
           photo_id INTEGER NOT NULL,
           document_id TEXT,
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           contributor_id INTEGER NOT NULL REFERENCES contributors(id),
           candidate_id INTEGER REFERENCES candidates(id),
           source TEXT NOT NULL,
           remote_id TEXT,
           original_name TEXT,
           received_at TEXT NOT NULL,
           photographer INTEGER NOT NULL DEFAULT 0)""",
    "CREATE INDEX provenance_by_photo ON provenance(library, photo_id)",
    "CREATE UNIQUE INDEX provenance_photographer ON provenance(library, photo_id) WHERE photographer = 1",
)

#: What each version adds to the one before it, by the version it makes: only additions (a table, a column, an index).
_UPGRADES = {}

#: A connected account's columns but its token: a list reads these, never the BLOB it does not use.
ACCOUNT_COLUMNS = ("id, owner_person_id, for_person_id, for_name, service, account_name, status, last_used_at, "
                   "created_at")

_WHAT = "The gather file"
_FILE = home_file.HomeFile(_WHAT, _TABLES, SCHEMA_VERSION, _UPGRADES)
#: What the home file's read answers for a file not there or not made yet, which this file's read refuses.
_NOT_MADE = object()


def file_in(data_folder):
    """Where the gather file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


def _not_there():
    return Unavailable("%s is not there" % _WHAT)


def read(path, work):
    """`work(cursor)` on the gather file, read-only. Unavailable when it is not there or not made yet, cannot be read, or
    holds a newer version: never an empty answer for a file that is gone."""
    found = _FILE.read(path, work, nothing=_NOT_MADE)
    if found is _NOT_MADE:
        raise _not_there()
    return found


def write(path, work, make=False):
    """`work(conn)` in one IMMEDIATE transaction on the gather file, under its write lock, committed after. With `make`
    (the write that makes a gathering), a file not there, or with no schema yet, is made whole first, in the same
    transaction; without, a file not there raises Unavailable, as one that cannot be written does. A rule of the schema
    that `work` broke (a remote id the gathering has, a second photographer) raises sqlite3.IntegrityError, as the
    accounts file's write does, never Unavailable: the home file's write takes every database error for a file it
    cannot write."""
    if not make and not os.path.isfile(path):   # unbounded: a home file, not a photo
        raise _not_there()
    broke = []

    def run(conn):
        try:
            return work(conn)
        except sqlite3.IntegrityError as error:
            broke.append(error)
            raise
    try:
        return _FILE.write(path, run)
    except Unavailable:
        if broke:
            raise broke[0] from None
        raise


# --- what the scenario tests prove the schema with; wave 2's services add the rest ---

def add_gathering(conn, library, folder, window_start, window_end, zone, sources, created_by, at):
    """A gathering of the folder `folder` (its row form) of `library` (its file key), with `sources` switched on. Its id."""
    gathering_id = conn.execute(
        "INSERT INTO gatherings (library, folder, window_start, window_end, zone, created_by, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (library, folder, window_start, window_end, zone, created_by, at, at)).lastrowid
    conn.executemany("INSERT INTO gathering_sources (gathering_id, source) VALUES (?, ?)",
                     [(gathering_id, source) for source in sources])
    return gathering_id


def gatherings_of(conn, library, folder):
    """[(id, window_start, window_end, zone)] of the gatherings of `folder` in `library`, oldest first."""
    return conn.execute("SELECT id, window_start, window_end, zone FROM gatherings WHERE library = ? AND folder = ?"
                        " ORDER BY id", (library, folder)).fetchall()


def add_contributor(conn, gathering_id, display_name, source, at, person_id=None, account_id=None):
    """Somebody who sends into `gathering_id`. Their id."""
    return conn.execute(
        "INSERT INTO contributors (gathering_id, display_name, person_id, source, account_id, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)", (gathering_id, display_name, person_id, source, account_id, at)).lastrowid


def add_candidate(conn, gathering_id, contributor_id, source, held_name, sha256, size, kind, at, remote_id=None,
                  account_id=0):
    """A file a source sent into `gathering_id`, pending. Its id; sqlite3.IntegrityError for a remote id the gathering
    has from that source and account already."""
    return conn.execute(
        "INSERT INTO candidates (gathering_id, source, account_id, remote_id, contributor_id, held_name, sha256, size,"
        " kind, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (gathering_id, source, account_id, remote_id, contributor_id, held_name, sha256, size, kind, at)).lastrowid


def queue(conn, gathering_id, status=PENDING):
    """[(id, contributor_id, sha256, taken_at)] of the gathering's candidates in `status`, by time taken (none last)."""
    return conn.execute("SELECT id, contributor_id, sha256, taken_at FROM candidates WHERE gathering_id = ? AND status = ?"
                        " ORDER BY taken_at IS NULL, taken_at, id", (gathering_id, status)).fetchall()
