"""The collections file: each person's collections of photos and folders, one library's each (docs/plans/collections.md,
"Model").

One SQLite file for the home, `data/collections/collections.db`, never inside a library: a collection is a person's and
a library is shared, and a library copied to another machine must not carry who kept what. It sits in a folder of its
own, as the usage and accounts files do: every .db file in the data folder is a library to the picker.

Its schema has a version of its own (PRAGMA user_version), made whole by the first write that finds the file without
one, in that write's transaction; the folder is made then too. A read of a file that is not there answers as nothing
kept; a file of another version raises Unavailable. Written only by tagpup.services.collections.

`owner` is a login; `library` the library's file name as the usage file keys it (services.usage.library_key). An id is
AUTOINCREMENT, never reused, so a later share link names one collection for good; a rename keeps it. An item is a photo
by its library id or a folder by its stored path (paths.stored, compared as the library compares paths), once each in a
collection (the primary key): two tabs adding the same photo make one item. A photo item whose photo the library no
longer has is left (its id is never another photo's) and resolves to nothing (services.collections.photo_ids).
"""
import os
import sqlite3

from tagpup.core import paths
from tagpup.core.result import Unavailable
from tagpup.store import db

#: The folder in the data folder that holds the collections file, and the file.
FOLDER = "collections"
FILE = "collections.db"

#: The version the code below reads and writes.
SCHEMA_VERSION = 1

PHOTO, FOLDER_ITEM = "photo", "folder"

_TABLES = (
    """CREATE TABLE collections (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, library TEXT NOT NULL,
           name TEXT NOT NULL, created TEXT NOT NULL, changed TEXT NOT NULL)""",
    "CREATE UNIQUE INDEX collections_by_owner ON collections(owner, library, name COLLATE NOCASE)",
    """CREATE TABLE items (collection_id INTEGER NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('photo', 'folder')),
           photo_id INTEGER NOT NULL DEFAULT 0, folder TEXT NOT NULL DEFAULT '' COLLATE %s, added TEXT NOT NULL,
           position INTEGER NOT NULL, PRIMARY KEY (collection_id, kind, photo_id, folder)) WITHOUT ROWID""" % paths.COLLATE,
)

UNAVAILABLE = "The collections file %s"

#: How many ids one statement names: well under SQLite's limit of bound values.
CHUNK = 500


def file_in(data_folder):
    """Where the collections file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


def _check_version(conn):
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version != SCHEMA_VERSION:
        raise Unavailable(UNAVAILABLE % ("is of version %d, not %d" % (version, SCHEMA_VERSION)))


def read(path, work, nothing=None):
    """`work(cursor)` on the collections file, read-only; `nothing` when the file is not there yet. Unavailable for a
    file of another version or one that cannot be read."""
    if not os.path.isfile(path):   # unbounded: the home's collections file, not a photo
        return nothing

    def checked(cursor):
        _check_version(cursor)
        return work(cursor)
    try:
        return db.read_with_connection(path, checked)
    except sqlite3.DatabaseError as error:
        raise Unavailable(UNAVAILABLE % ("cannot be read (%s)" % type(error).__name__)) from error


def write(path, work):
    """`work(conn)` in one IMMEDIATE transaction on the collections file, under its write lock, committed after. A file
    or folder that is not there is made whole first, in the same transaction: two processes making it make it once."""
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def run(conn):
        db.begin(conn, immediate=True)
        if (conn.execute("PRAGMA user_version").fetchone()[0] == 0
                and not conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()):
            for statement in _TABLES:
                conn.execute(statement)
            conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
        _check_version(conn)
        return work(conn)
    try:
        return db.write_with_connection(path, run, label="collections write")
    except sqlite3.DatabaseError as error:
        if isinstance(error, sqlite3.IntegrityError):
            raise
        raise Unavailable(UNAVAILABLE % ("cannot be written (%s)" % type(error).__name__)) from error


# --- the collections ---

def owned(conn, owner, library):
    """[(id, name)] of `owner`'s collections in `library`, by name without case, then id."""
    return conn.execute("SELECT id, name FROM collections WHERE owner = ? AND library = ? ORDER BY name COLLATE NOCASE, id",
                        (owner, library)).fetchall()


def one(conn, owner, library, collection_id):
    """The name of `owner`'s collection `collection_id` in `library`, or None: another person's, another library's and
    one that is not there are alike."""
    row = conn.execute("SELECT name FROM collections WHERE id = ? AND owner = ? AND library = ?",
                       (collection_id, owner, library)).fetchone()
    return row[0] if row else None


def named(conn, owner, library, name):
    """The id of `owner`'s collection in `library` called `name` (without case), or None."""
    row = conn.execute("SELECT id FROM collections WHERE owner = ? AND library = ? AND name = ? COLLATE NOCASE",
                       (owner, library, name)).fetchone()
    return row[0] if row else None


def create(conn, owner, library, name, now):
    """A new collection; its id."""
    return conn.execute("INSERT INTO collections (owner, library, name, created, changed) VALUES (?, ?, ?, ?, ?)",
                        (owner, library, name, now, now)).lastrowid


def rename(conn, collection_id, name, now):
    """Rows changed."""
    return conn.execute("UPDATE collections SET name = ?, changed = ? WHERE id = ? AND name IS NOT ?",
                        (name, now, collection_id, name)).rowcount


def delete(conn, collection_id):
    """The collection and its items deleted; collections deleted."""
    conn.execute("DELETE FROM items WHERE collection_id = ?", (collection_id,))
    return conn.execute("DELETE FROM collections WHERE id = ?", (collection_id,)).rowcount


def touch(conn, collection_id, now):
    conn.execute("UPDATE collections SET changed = ? WHERE id = ?", (now, collection_id))


# --- its items ---

def items(conn, collection_ids):
    """{collection id: [(kind, photo_id, folder)] in the order added} of `collection_ids`."""
    found = {collection_id: [] for collection_id in collection_ids}
    ids = list(found)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        for collection_id, kind, photo_id, folder in conn.execute(
                "SELECT collection_id, kind, photo_id, folder FROM items WHERE collection_id IN (%s) "
                "ORDER BY collection_id, position" % ",".join("?" * len(chunk)), chunk):
            found[collection_id].append((kind, photo_id, folder))
    return found


def _next_position(conn, collection_id):
    return conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM items WHERE collection_id = ?",
                        (collection_id,)).fetchone()[0]


def add_photos(conn, collection_id, photo_ids, now):
    """Each of `photo_ids` an item of the collection, unless it is one already. Items added."""
    position, added = _next_position(conn, collection_id), 0
    for photo_id in photo_ids:
        made = conn.execute("INSERT OR IGNORE INTO items (collection_id, kind, photo_id, added, position) "
                            "VALUES (?, 'photo', ?, ?, ?)", (collection_id, photo_id, now, position)).rowcount
        added += made
        position += made
    return added


def add_folder(conn, collection_id, folder, now):
    """The folder (paths.stored) an item of the collection, unless it is one already. Items added."""
    return conn.execute("INSERT OR IGNORE INTO items (collection_id, kind, folder, added, position) VALUES (?, 'folder', ?, ?, ?)",
                        (collection_id, folder, now, _next_position(conn, collection_id))).rowcount


def remove_photos(conn, collection_id, photo_ids):
    """Items removed."""
    removed, ids = 0, list(photo_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        removed += conn.execute("DELETE FROM items WHERE collection_id = ? AND kind = 'photo' AND photo_id IN (%s)"
                                % ",".join("?" * len(chunk)), [collection_id] + chunk).rowcount
    return removed


def remove_folder(conn, collection_id, folder):
    """Items removed."""
    return conn.execute("DELETE FROM items WHERE collection_id = ? AND kind = 'folder' AND photo_id = 0 AND folder = ?",
                        (collection_id, folder)).rowcount
