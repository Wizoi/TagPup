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

Beside the mounts, each root an applied whole sync looked at the mounts under (`roots_recorded`: a top the sync walked,
there, as paths.stored spells it; `seen` the UTC day it was first recorded), written in the same transaction as the
mounts it saw there, a root with no mount under it too (docs/plans/linux-install.md, M3, #6769). Off Windows a root no
sync has recorded removes nothing: a year's dataset not mounted at the very first sync is a folder emptied to it, and
nothing seen before says otherwise. A root under a recorded one is recorded by it (its mounts were seen with its
parent's); which is asked at read, as for the mounts. Made with the mounts file's first schema: no file of it was ever
written before it (a mount is recorded only where a mount table is read, on no library yet, 2027-01-01).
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
    "CREATE TABLE roots_recorded (root TEXT PRIMARY KEY COLLATE %s, seen TEXT NOT NULL) WITHOUT ROWID" % paths.COLLATE,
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


def recorded(path):
    """{root: the UTC day an applied whole sync first recorded the mounts under it} of the file `path`; {} when it is not
    there yet. Raises Unavailable when it cannot be read, or is of another version."""
    return _FILE.read(path, lambda cursor: dict(cursor.execute("SELECT root, seen FROM roots_recorded")), nothing={})


def is_recorded(root, roots):
    """Were the mounts under `root` recorded: is it, or a folder above it, one of `roots` (recorded's keys)?"""
    key = paths.key(root)
    return any(key == paths.key(found) or paths.keyed_under(key, paths.key(found)) for found in roots)


def record(path, points, day, roots=()):
    """Each of `points` remembered as first confirmed on `day`, and each of `roots` as looked at for its mounts, unless
    it is already (its first day kept), in one transaction: a root is never recorded without the mounts seen under it.
    Returns (the points, the roots) newly remembered, counted by the write. Raises Unavailable when the file cannot be
    written."""
    points = [(paths.stored(point), day) for point in points]
    roots = [(paths.stored(root), day) for root in roots]

    def work(conn):
        before = conn.total_changes
        conn.executemany("INSERT OR IGNORE INTO mounts_seen (point, seen) VALUES (?, ?)", points)
        mounts = conn.total_changes - before
        conn.executemany("INSERT OR IGNORE INTO roots_recorded (root, seen) VALUES (?, ?)", roots)
        return mounts, conn.total_changes - before - mounts
    return _FILE.write(path, work)
