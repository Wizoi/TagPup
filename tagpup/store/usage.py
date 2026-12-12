"""The usage file: which photos each person signed in away from this PC was shown
(docs/plans/usage-statistics-and-edit-audit.md, "The data model").

One SQLite file for the home, `data/usage/usage.db`, never inside a library: browsing must never take a library's write
lock, a library copied to another machine must not carry who looked at what, and its retention is its own. It sits in a
folder of its own, as the accounts file does (tagpup.store.accounts): every .db file in the data folder is a library to
the picker.

Its schema has a version of its own (PRAGMA user_version), made whole by the first write that finds the file without
one; the folder is made then too. A read of a file that is not there answers as nothing recorded (it is made at the
first report, and nothing else depends on it); a file of another version raises Unavailable.

Written only by tagpup.services.usage. `who` is a login (this PC is never recorded); `day` is the UTC day `2026-12-11`,
`month` `2026-12`, fixed width so they compare as text. There are no sittings (the plan's `visits`, dropped for good
in cut 2): a person's day in a folder is read from seen_days.

The admin's reads (tagpup.services.usage) are below each a GROUP BY of one library's rows in a period, days from
`since` on and the months from its month on (a period reaching past the detail kept); the library's own side (its
photos' folders and names) is read from the library at read time, so a moved photo counts in its folder now.
"""
import os
import sqlite3

from tagpup.core.result import Unavailable
from tagpup.store import db
from tagpup.store import roots as store_roots

#: The folder in the data folder that holds the usage file, and the file.
FOLDER = "usage"
FILE = "usage.db"

#: The version the code below reads and writes.
SCHEMA_VERSION = 1

_COUNTS = "seen INTEGER NOT NULL DEFAULT 0, opened INTEGER NOT NULL DEFAULT 0, ms INTEGER NOT NULL DEFAULT 0"

_TABLES = (
    """CREATE TABLE seen_days (library TEXT NOT NULL, photo_id INTEGER NOT NULL, who TEXT NOT NULL, day TEXT NOT NULL,
           %s, PRIMARY KEY (library, photo_id, who, day)) WITHOUT ROWID""" % _COUNTS,
    "CREATE INDEX seen_days_by_day ON seen_days(library, day)",
    """CREATE TABLE seen_months (library TEXT NOT NULL, photo_id INTEGER NOT NULL, who TEXT NOT NULL, month TEXT NOT NULL,
           %s, PRIMARY KEY (library, photo_id, who, month)) WITHOUT ROWID""" % _COUNTS,
    "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
)

UNAVAILABLE = "The usage file %s"

#: How many ids one statement names: well under SQLite's limit of bound values.
CHUNK = 500
#: A day row's ceilings: its ms at most a day, its seen and opened at most MOST_A_DAY each, however many reports a
#: person sends (the page sends a photo's seen once a page load; counts are what each browser says, so they are held).
DAY_MS = 24 * 60 * 60 * 1000
MOST_A_DAY = 1000


def file_in(data_folder):
    """Where the usage file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


def _version(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _check_version(version):
    if version != SCHEMA_VERSION:
        raise Unavailable(UNAVAILABLE % ("is of version %d, not %d" % (version, SCHEMA_VERSION)))


def read(path, work, nothing=None):
    """`work(cursor)` on the usage file, read-only; `nothing` when the file is not there yet (nothing was recorded).
    Unavailable for a file of another version or one that cannot be read."""
    if not os.path.isfile(path):   # unbounded: the home's usage file, not a photo
        return nothing

    def checked(cursor):
        _check_version(_version(cursor))
        return work(cursor)
    try:
        return db.read_with_connection(path, checked)
    except sqlite3.DatabaseError as error:
        raise Unavailable(UNAVAILABLE % ("cannot be read (%s)" % type(error).__name__)) from error


def write(path, work):
    """`work(conn)` in one IMMEDIATE transaction on the usage file, under its write lock, committed after. A file or
    folder that is not there is made whole first, in the same transaction: two processes making it make it once."""
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def run(conn):
        db.begin(conn, immediate=True)
        version = _version(conn)
        if version == 0 and not conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            for statement in _TABLES:
                conn.execute(statement)
            conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
            version = SCHEMA_VERSION
        _check_version(version)
        return work(conn)
    return db.write_with_connection(path, run, label="usage write")


# --- what was seen and opened ---

def add_seen(conn, rows):
    """Each (library, photo_id, who, day, seen, opened, ms) added to its day's row, made when it has none, held under
    the row's ceilings (DAY_MS, MOST_A_DAY). Rows given."""
    most = MOST_A_DAY
    conn.executemany(
        "INSERT INTO seen_days (library, photo_id, who, day, seen, opened, ms) "
        "VALUES (?, ?, ?, ?, MIN(?, %d), MIN(?, %d), MIN(?, %d)) "
        "ON CONFLICT (library, photo_id, who, day) DO UPDATE SET seen = MIN(seen + excluded.seen, %d), "
        "opened = MIN(opened + excluded.opened, %d), ms = MIN(ms + excluded.ms, %d)"
        % (most, most, DAY_MS, most, most, DAY_MS), rows)
    return len(rows)


def fold(conn, before_day):
    """The detail of the days before `before_day` folded into their months: each day's counts added to its month's row,
    the days deleted. Day rows folded."""
    conn.execute(
        "INSERT INTO seen_months (library, photo_id, who, month, seen, opened, ms) "
        "SELECT library, photo_id, who, substr(day, 1, 7), SUM(seen), SUM(opened), SUM(ms) FROM seen_days "
        "WHERE day < ? GROUP BY library, photo_id, who, substr(day, 1, 7) "
        "ON CONFLICT (library, photo_id, who, month) DO UPDATE SET seen = seen + excluded.seen, "
        "opened = opened + excluded.opened, ms = ms + excluded.ms", (before_day,))
    return conn.execute("DELETE FROM seen_days WHERE day < ?", (before_day,)).rowcount


def libraries(conn):
    """The libraries any row names, by file name."""
    return [name for (name,) in conn.execute(
        "SELECT library FROM seen_days UNION SELECT library FROM seen_months")]


def photo_ids(conn, library):
    """The photo ids of `library` any row names, as a set."""
    return {photo_id for (photo_id,) in conn.execute(
        "SELECT photo_id FROM seen_days WHERE library = ? UNION SELECT photo_id FROM seen_months WHERE library = ?",
        (library, library))}


def forget(conn, library, photo_ids):
    """The rows of `library` naming any of `photo_ids` deleted, days and months. Rows deleted."""
    ids, gone = sorted(photo_ids), 0
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        marks = ",".join("?" * len(chunk))
        for table in ("seen_days", "seen_months"):
            gone += conn.execute("DELETE FROM %s WHERE library = ? AND photo_id IN (%s)" % (table, marks),
                                 [library] + chunk).rowcount
    return gone


# --- what the admin reads ---

#: One library's rows in a period: the days from a day on, and the months from that day's month on.
_PERIOD = ("SELECT photo_id, who, seen, opened, ms FROM seen_days WHERE library = ? AND day >= ? "
           "UNION ALL SELECT photo_id, who, seen, opened, ms FROM seen_months WHERE library = ? AND month >= ?")


def _period(library, since):
    return (library, since, library, since[:7])


def by_photo(conn, library, since):
    """(photo_id, seen, opened, ms, people) of each photo of `library` with a row from the day `since` on ('' for
    everything kept), people how many logins."""
    return conn.execute("SELECT photo_id, SUM(seen), SUM(opened), SUM(ms), COUNT(DISTINCT who) FROM (%s) "
                        "GROUP BY photo_id" % _PERIOD, _period(library, since)).fetchall()


def by_person_photo(conn, library, since, who=None):
    """(who, photo_id, seen, opened, ms) of each person (or `who` alone) and photo of `library` from `since` on."""
    query, params = "SELECT who, photo_id, SUM(seen), SUM(opened), SUM(ms) FROM (%s)" % _PERIOD, _period(library, since)
    if who is not None:
        query, params = query + " WHERE who = ?", params + (who,)
    return conn.execute(query + " GROUP BY who, photo_id", params).fetchall()


def by_person_day(conn, library):
    """(who, day, seen, opened, ms) of each person and day of `library` kept in detail."""
    return conn.execute("SELECT who, day, SUM(seen), SUM(opened), SUM(ms) FROM seen_days WHERE library = ? "
                        "GROUP BY who, day", (library,)).fetchall()


def months_of(conn, library):
    """{who: their last month} of `library`'s monthly totals: when a person not seen in the detail kept was last."""
    return dict(conn.execute("SELECT who, MAX(month) FROM seen_months WHERE library = ? GROUP BY who", (library,)))


def people_in(conn, library, since):
    """The logins with a row of `library` from the day `since` on, as a set."""
    return {who for (who,) in conn.execute("SELECT DISTINCT who FROM (%s)" % _PERIOD, _period(library, since))}


def anything(conn, library):
    """Has anything of `library` been recorded, in any period kept?"""
    return conn.execute("SELECT EXISTS (SELECT 1 FROM seen_days WHERE library = ?) "
                        "OR EXISTS (SELECT 1 FROM seen_months WHERE library = ?)", (library, library)).fetchone()[0]


def opened_days(conn, library, who, since):
    """(day, photo_id, seen, opened, ms) of each photo `who` opened in `library` from the day `since` on."""
    return conn.execute("SELECT day, photo_id, seen, opened, ms FROM seen_days WHERE library = ? AND day >= ? "
                        "AND who = ? AND opened > 0", (library, since, who)).fetchall()


def clear(conn, who=None):
    """Every row of `who` deleted, in every library, days and months; every row when `who` is None. Rows deleted."""
    where, params = ("", ()) if who is None else (" WHERE who = ?", (who,))
    return sum(conn.execute("DELETE FROM %s%s" % (table, where), params).rowcount
               for table in ("seen_days", "seen_months"))


# --- the library's side, read from the library at read time ---

def photo_folders(conn):
    """{photo id: folder id} of every photo of the library (photo_folder: 60,403 small rows in the largest library)."""
    return dict(conn.execute("SELECT photo_id, folder_id FROM photo_folder"))


def photos_shown(conn, photo_ids):
    """{photo id: (path -- native --, mtime)} of the photos `photo_ids` the library has: what a list draws them by."""
    found, ids = {}, list(photo_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        rows = conn.execute("SELECT id, path, mtime FROM photos WHERE id IN (%s)" % ",".join("?" * len(chunk)),
                            chunk).fetchall()
        for photo_id, path, mtime in store_roots.natives(conn, rows, 1):
            found[photo_id] = (path, mtime)
    return found


# --- settings ---

def setting(conn, key):
    """The setting's value, or None when it was never set."""
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_setting(conn, key, value):
    """The setting set. Rows changed: 0 when it held `value` already."""
    return conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT (key) DO UPDATE SET value = excluded.value WHERE value != excluded.value",
                        (key, value)).rowcount
