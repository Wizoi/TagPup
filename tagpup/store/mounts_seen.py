"""The mounts file: each mount a sync confirmed under a root, remembered (docs/plans/linux-install.md, M1).

One SQLite file for the home, `data/mounts/mounts.db`, never inside a library: a mount is the machine's, not a library's,
and two libraries holding one folder see the same mounts. It sits in a folder of its own, as the usage and collections
files do: every .db file in the data folder is a library to the picker.

Its schema has a version of its own, made whole by its first write (tagpup.store.home_file); a read of a file that is not
there answers as nothing seen. Written only by an applied sync of a whole library (tagpup.services.sync), which records
every mount tagpup.files.shares confirmed under its roots, once each (INSERT OR IGNORE: two syncs at once record one),
and read by the same sync, which hands the points to shares.mounts_under: a mount seen once and not mounted now is not
confirmed, so no row under it is removed. `point` is the mount point as paths.stored spells it; `seen` the UTC day a
sync first confirmed it (`2027-01-01`). Which root a point is under is asked at read (paths.is_under), never stored, so a
root moved or added needs nothing here. Nothing removes a row: a mount folded back into its parent as a plain folder has
no forget action (live: 0, 2027-01-01).
"""
import os

from tagpup.core import paths
from tagpup.store import home_file

#: The folder in the data folder that holds the mounts file, and the file.
FOLDER = "mounts"
FILE = "mounts.db"

#: The version the code below reads and writes.
SCHEMA_VERSION = 1

_TABLES = (
    "CREATE TABLE mounts_seen (point TEXT PRIMARY KEY COLLATE %s, seen TEXT NOT NULL) WITHOUT ROWID" % paths.COLLATE,
)


def file_in(data_folder):
    """Where the mounts file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


#: Read and written through the home file's one owner (tagpup.store.home_file).
_FILE = home_file.HomeFile("The mounts file", _TABLES, SCHEMA_VERSION)


def seen(path):
    """{point: the UTC day it was first confirmed} of every mount the file `path` remembers; {} when it is not there
    yet. Raises Unavailable (tagpup.core.result) when it cannot be read, or is of another version."""
    return _FILE.read(path, lambda cursor: dict(cursor.execute("SELECT point, seen FROM mounts_seen")), nothing={})


def record(path, points, day):
    """Each of `points` remembered as first confirmed on `day`, unless it is already (its first day kept). The points
    newly remembered, counted by the write. Raises Unavailable when the file cannot be written."""
    rows = [(paths.stored(point), day) for point in points]

    def work(conn):
        before = conn.total_changes
        conn.executemany("INSERT OR IGNORE INTO mounts_seen (point, seen) VALUES (?, ?)", rows)
        return conn.total_changes - before
    return _FILE.write(path, work)
