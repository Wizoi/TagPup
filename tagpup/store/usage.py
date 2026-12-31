"""The usage file: which photos each person signed in away from this PC was shown
(docs/plans/usage-statistics-and-edit-audit.md, "The data model").

One SQLite file for the home, `data/usage/usage.db`, never inside a library: browsing must never take a library's write
lock, a library copied to another machine must not carry who looked at what, and its retention is its own. It sits in a
folder of its own, as the accounts file does (tagpup.store.accounts): every .db file in the data folder is a library to
the picker.

Its schema has a version of its own, made whole by its first write (tagpup.store.home_file); a read of a file that is not
there answers as nothing recorded (it is made at the first report, and nothing else depends on it).

Written only by tagpup.services.usage. `who` is a login (this PC is never recorded); `day` is the UTC day `2026-12-11`,
`month` `2026-12`, fixed width so they compare as text. `sent_days` (version 2, docs/plans/door-hardening.md, DV8) is
the home's one total a UTC day of what the remote doors sent, people and links together: the photos sent whole, the
views and the bytes; no library, no login, kept with recording off and left by a clear. There are no sittings (the plan's `visits`, dropped for good
in cut 2): a person's day in a folder is read from seen_days.

The admin's reads (tagpup.services.usage) are below each a GROUP BY of one library's rows in a period, days from
`since` on and the months from its month on (a period reaching past the detail kept); the library's own side (its
photos' folders and names) is read from the library at read time, so a moved photo counts in its folder now.
"""
import os

from tagpup.store import home_file
from tagpup.store import roots as store_roots

#: The folder in the data folder that holds the usage file, and the file.
FOLDER = "usage"
FILE = "usage.db"

#: The version the code below reads and writes: 2 added sent_days (DECISIONS 2026-12-31, "USAGE SAYS WHAT THE SERVER
#: SENT EACH DAY"), the older tables untouched.
SCHEMA_VERSION = 2

_COUNTS = "seen INTEGER NOT NULL DEFAULT 0, opened INTEGER NOT NULL DEFAULT 0, ms INTEGER NOT NULL DEFAULT 0"

#: Version 2's table, declared once: made by a new file's schema and by the upgrade of a version 1 file.
_SENT_DAYS = ("CREATE TABLE sent_days (day TEXT PRIMARY KEY, full INTEGER NOT NULL DEFAULT 0, "
              "views INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID")

_TABLES = (
    """CREATE TABLE seen_days (library TEXT NOT NULL, photo_id INTEGER NOT NULL, who TEXT NOT NULL, day TEXT NOT NULL,
           %s, PRIMARY KEY (library, photo_id, who, day)) WITHOUT ROWID""" % _COUNTS,
    "CREATE INDEX seen_days_by_day ON seen_days(library, day)",
    """CREATE TABLE seen_months (library TEXT NOT NULL, photo_id INTEGER NOT NULL, who TEXT NOT NULL, month TEXT NOT NULL,
           %s, PRIMARY KEY (library, photo_id, who, month)) WITHOUT ROWID""" % _COUNTS,
    "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    _SENT_DAYS,
)
#: What brings a file of the version before each up to it: additive, the rows a version 1 file holds kept as they are.
_UPGRADES = {2: (_SENT_DAYS,)}

#: How many ids one statement names: well under SQLite's limit of bound values.
CHUNK = 500
#: A day row's ceilings: its ms at most a day, its seen and opened at most MOST_A_DAY each, however many reports a
#: person sends (the page sends a photo's seen once a page load; counts are what each browser says, so they are held).
DAY_MS = 24 * 60 * 60 * 1000
MOST_A_DAY = 1000


def file_in(data_folder):
    """Where the usage file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


#: Read and written through the home file's one owner (tagpup.store.home_file): `read(path, work, nothing)`, `write(path,
#: work)`.
_FILE = home_file.HomeFile("The usage file", _TABLES, SCHEMA_VERSION, upgrades=_UPGRADES)
read, write = _FILE.read, _FILE.write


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


# --- what the server sent, a day ---

def add_sent(conn, days):
    """Each (day, full, views, bytes) added to its day's row, made when it has none. Days written."""
    conn.executemany("INSERT INTO sent_days (day, full, views, bytes) VALUES (?, ?, ?, ?) ON CONFLICT (day) DO UPDATE "
                     "SET full = full + excluded.full, views = views + excluded.views, bytes = bytes + excluded.bytes",
                     days)
    return len(days)


def forget_sent(conn, before_day):
    """The days of what was sent before `before_day` deleted. Days deleted."""
    return conn.execute("DELETE FROM sent_days WHERE day < ?", (before_day,)).rowcount


def sent_since(conn, since):
    """(day, full, views, bytes) of each day from `since` on that something was sent, oldest first."""
    return conn.execute("SELECT day, full, views, bytes FROM sent_days WHERE day >= ? ORDER BY day", (since,)).fetchall()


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

#: What separates the logins of a photo's rows in one text (group_concat): a login never holds a control character
#: (tagpup.services.accounts refuses one).
_APART = chr(31)


def _period(since):
    """(table, column, first) of the rows from the day `since` on ('' for everything kept): the days, and the months
    from its month on. Each table is grouped in its primary key's order (library, photo_id, who), the period a filter
    (`+day`: by the day index a GROUP BY sorted the 38,156 photos of 30 days of 180,000 rows in 222 ms, against 64 by the
    key; timed 2026-12-12)."""
    return (("seen_days", "day", since), ("seen_months", "month", since[:7]))


def by_photo(conn, library, since):
    """(photo_id, seen, opened, ms, {who}) of each photo of `library` with a row from the day `since` on ('' for
    everything kept): one row a photo from each table, its logins in one text (a year of 180,000 rows in 154 ms, against
    230 a row a person; timed 2026-12-12)."""
    found = {}
    for table, column, start in _period(since):
        query = ("SELECT photo_id, SUM(seen), SUM(opened), SUM(ms), group_concat(who, char(31)) FROM %s "
                 "WHERE library = ? AND +%s >= ? GROUP BY photo_id" % (table, column))
        for photo_id, seen, opened, ms, people in conn.execute(query, (library, start)):
            counts = found.get(photo_id)
            if counts is None:
                found[photo_id] = [seen, opened, ms, set(people.split(_APART))]
            else:
                counts[0], counts[1], counts[2] = counts[0] + seen, counts[1] + opened, counts[2] + ms
                counts[3].update(people.split(_APART))
    return [(photo_id, *counts) for photo_id, counts in found.items()]


def by_person_photo(conn, library, since, who=None):
    """(who, photo_id, seen, opened, ms) of each person (or `who` alone) and photo of `library` from `since` on."""
    found = {}
    for table, column, start in _period(since):
        query = ("SELECT photo_id, who, SUM(seen), SUM(opened), SUM(ms) FROM %s WHERE library = ? AND +%s >= ?%s "
                 "GROUP BY photo_id, who" % (table, column, "" if who is None else " AND who = ?"))
        for photo_id, person, seen, opened, ms in conn.execute(query, (library, start) + (() if who is None else (who,))):
            counts = found.setdefault((person, photo_id), [0, 0, 0])
            counts[0], counts[1], counts[2] = counts[0] + seen, counts[1] + opened, counts[2] + ms
    return [(person, photo_id, *counts) for (person, photo_id), counts in found.items()]


def by_person_day(conn, library, held):
    """(who, day, seen, opened) of each person and day of `library` kept in detail: the photos seen and the photos
    opened that day, of the photos in `held` (a container of the photo ids the library still has) alone. The few ids
    the usage file names that `held` lacks are left out in SQL (written as integers, so no bound values to run out
    of): one row a person and day comes back, not one a photo."""
    gone = sorted(photo_id for (photo_id,) in conn.execute(
        "SELECT DISTINCT photo_id FROM seen_days WHERE library = ?", (library,)) if photo_id not in held)
    apart = " AND photo_id NOT IN (%s)" % ",".join(str(int(photo_id)) for photo_id in gone) if gone else ""
    return conn.execute("SELECT who, day, SUM(seen > 0), SUM(opened > 0) FROM seen_days WHERE library = ?%s "
                        "GROUP BY who, day" % apart, (library,)).fetchall()


def logins(conn):
    """The logins any row names, in any library: whose viewing there is to clear. A scan of both tables (no index
    leads with `who`), asked by the admin's Recording tab alone."""
    return [who for (who,) in conn.execute("SELECT who FROM seen_days UNION SELECT who FROM seen_months")]


def months_of(conn, library):
    """{who: their last month} of `library`'s monthly totals: when a person not seen in the detail kept was last."""
    return dict(conn.execute("SELECT who, MAX(month) FROM seen_months WHERE library = ? GROUP BY who", (library,)))


def anything(conn, library):
    """Has anything of `library` been recorded, in any period kept?"""
    return conn.execute("SELECT EXISTS (SELECT 1 FROM seen_days WHERE library = ?) "
                        "OR EXISTS (SELECT 1 FROM seen_months WHERE library = ?)", (library, library)).fetchone()[0]


def opened_days(conn, library, who, since):
    """(day, photo_id, seen, opened, ms) of each photo `who` opened in `library` from the day `since` on."""
    return conn.execute("SELECT day, photo_id, seen, opened, ms FROM seen_days WHERE library = ? AND day >= ? "
                        "AND who = ? AND opened > 0", (library, since, who)).fetchall()


def days_looked(conn, library, since):
    """(photo_id, who, day) of each photo of `library` someone was shown on a day from `since` on, of the detail kept: by
    the day index, which holds all three."""
    return conn.execute("SELECT photo_id, who, day FROM seen_days WHERE library = ? AND day >= ?",
                        (library, since)).fetchall()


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
