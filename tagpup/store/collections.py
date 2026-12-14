"""The collections file: each person's collections of photos and folders, one library's each (docs/plans/collections.md,
"Model").

One SQLite file for the home, `data/collections/collections.db`, never inside a library: a collection is a person's and
a library is shared, and a library copied to another machine must not carry who kept what. It sits in a folder of its
own, as the usage and accounts files do: every .db file in the data folder is a library to the picker.

Its schema has a version of its own, made whole by its first write (tagpup.store.home_file); a read of a file that is not
there answers as nothing kept. Written only by tagpup.services.collections, and its public links (`shares`,
`share_items`: version 2) by tagpup.services.share_links through tagpup.store.share_links. Deleting a collection revokes
its links in the same transaction (`delete`).

`owner` is a login; `library` the library's file name as the usage file keys it (Library.file_key). An id is
AUTOINCREMENT, never reused; a rename keeps it. A later share link names a collection by a random token of its own,
never the id (ids count up across the home). An item is a photo by its library id or a folder as the library holds a
row (store_roots.to_row: `@root/rel`, the native path outside every root; compared as the library compares paths), once
each in a collection (the primary key): two tabs adding the same photo make one item. A photo item whose photo the library no
longer has is left (its id is never another photo's) and resolves to nothing (services.collections.photo_ids).

Version 3 (docs/plans/shared-collections.md): a collection's members (`collection_members`: a login, 'view' or 'add',
once each), and who added each item (`items.added_by`, a login; an item kept before version 3 is its collection's
owner's). Who may do what is asked in one place, services.collections._may, from `access`.
"""
import os

from tagpup.core import paths
from tagpup.store import home_file

#: The folder in the data folder that holds the collections file, and the file.
FOLDER = "collections"
FILE = "collections.db"

#: The version the code below reads and writes: 2 added the public links (docs/plans/public-share-links.md), 3 the
#: members and who added each item (docs/plans/shared-collections.md).
SCHEMA_VERSION = 3

PHOTO, FOLDER_ITEM = "photo", "folder"
#: A member's roles: looks at the collection, or adds to it too.
VIEW, ADD = "view", "add"

_TABLES = (
    """CREATE TABLE collections (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, library TEXT NOT NULL,
           name TEXT NOT NULL, created TEXT NOT NULL, changed TEXT NOT NULL)""",
    "CREATE UNIQUE INDEX collections_by_owner ON collections(owner, library, name COLLATE NOCASE)",
    """CREATE TABLE items (collection_id INTEGER NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('photo', 'folder')),
           photo_id INTEGER NOT NULL DEFAULT 0, folder TEXT NOT NULL DEFAULT '' COLLATE %s, added TEXT NOT NULL,
           position INTEGER NOT NULL, added_by TEXT NOT NULL DEFAULT '',
           PRIMARY KEY (collection_id, kind, photo_id, folder)) WITHOUT ROWID""" % paths.COLLATE,
)

#: A public link of a collection (tagpup.services.share_links): its token stored as its SHA-256 (made again from the
#: home's link secret, tagpup.store.share_links.secret_in), who made it and
#: when, when it ends (NULL: never) or was revoked, the options a later cut's Share sheet sets, and the photos it holds,
#: frozen when it was made (`share_items`: item `n`, from 1, is a photo id and its document id as its row held it then).
_SHARES = (
    """CREATE TABLE shares (id INTEGER PRIMARY KEY AUTOINCREMENT, token_hash TEXT NOT NULL UNIQUE,
           collection_id INTEGER NOT NULL, made_by TEXT NOT NULL, made_at TEXT NOT NULL, expires_at TEXT,
           revoked_at TEXT, passcode_hash TEXT, download INTEGER NOT NULL DEFAULT 0,
           captions INTEGER NOT NULL DEFAULT 0, dates INTEGER NOT NULL DEFAULT 0, show_name INTEGER NOT NULL DEFAULT 1,
           clips INTEGER NOT NULL DEFAULT 0, title TEXT NOT NULL DEFAULT '', updated_at TEXT)""",
    "CREATE INDEX shares_by_collection ON shares(collection_id)",
    """CREATE TABLE share_items (share_id INTEGER NOT NULL, n INTEGER NOT NULL, photo_id INTEGER NOT NULL,
           document_id TEXT NOT NULL, PRIMARY KEY (share_id, n)) WITHOUT ROWID""",
)
_TABLES += _SHARES
_MEMBERS = (
    """CREATE TABLE collection_members (collection_id INTEGER NOT NULL, login TEXT NOT NULL,
           role TEXT NOT NULL CHECK (role IN ('view', 'add')), added TEXT NOT NULL,
           PRIMARY KEY (collection_id, login)) WITHOUT ROWID""",
    "CREATE INDEX members_by_login ON collection_members(login, collection_id)",
)
_TABLES += _MEMBERS
#: A file of version 1 brought up to 2: the links' tables added, nothing else touched. 2 to 3: the members' table, and
#: who added each item, its collection's owner for every item kept before.
_UPGRADES = {2: _SHARES, 3: _MEMBERS + (
    "ALTER TABLE items ADD COLUMN added_by TEXT NOT NULL DEFAULT ''",
    "UPDATE items SET added_by = (SELECT owner FROM collections WHERE collections.id = items.collection_id)",
)}

#: How many ids one statement names: well under SQLite's limit of bound values.
CHUNK = 500


def file_in(data_folder):
    """Where the collections file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


#: Read and written through the home file's one owner (tagpup.store.home_file): `read(path, work, nothing)`, `write(path,
#: work)`.
_FILE = home_file.HomeFile("The collections file", _TABLES, SCHEMA_VERSION, _UPGRADES)
read, write = _FILE.read, _FILE.write


# --- the collections ---

def owned(conn, owner, library):
    """[(id, name)] of `owner`'s collections in `library`, by name without case, then id."""
    return conn.execute("SELECT id, name FROM collections WHERE owner = ? AND library = ? ORDER BY name COLLATE NOCASE, id",
                        (owner, library)).fetchall()


def how_many(conn, owner, library):
    """How many collections `owner` keeps in `library`."""
    return conn.execute("SELECT COUNT(*) FROM collections WHERE owner = ? AND library = ?", (owner, library)).fetchone()[0]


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


def access(conn, asker, library, collection_id):
    """(name, owner, role) of collection `collection_id` in `library` as `asker` holds it: role 'owner' for its owner,
    'view' or 'add' for a member, None for anyone else; None for a collection not in `library` or not there."""
    row = conn.execute("SELECT c.name, c.owner, m.role FROM collections c LEFT JOIN collection_members m "
                       "ON m.collection_id = c.id AND m.login = ? WHERE c.id = ? AND c.library = ?",
                       (asker, collection_id, library)).fetchone()
    if row is None:
        return None
    return row[0], row[1], "owner" if row[1] == asker else row[2]


def same_name(conn, name, other):
    """Are two names one, as the collections' unique index compares them (NOCASE)?"""
    return bool(conn.execute("SELECT ? = ? COLLATE NOCASE", (name, other)).fetchone()[0])


def shared_with(conn, login, library):
    """[(id, name, owner, role)] of the collections in `library` that `login` is a member of, by name without case."""
    return conn.execute("SELECT c.id, c.name, c.owner, m.role FROM collection_members m JOIN collections c "
                        "ON c.id = m.collection_id WHERE m.login = ? AND c.library = ? ORDER BY c.name COLLATE NOCASE, c.id",
                        (login, library)).fetchall()


def members(conn, collection_id):
    """[(login, role)] of the collection's members, by login."""
    return conn.execute("SELECT login, role FROM collection_members WHERE collection_id = ? ORDER BY login",
                        (collection_id,)).fetchall()


def member_counts(conn, collection_ids):
    """{collection id: how many members} of those of `collection_ids` that have any."""
    found, ids = {}, list(collection_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        found.update(conn.execute("SELECT collection_id, COUNT(*) FROM collection_members WHERE collection_id IN (%s) "
                                  "GROUP BY collection_id" % ",".join("?" * len(chunk)), chunk).fetchall())
    return found


def set_member(conn, collection_id, login, role, now):
    """`login` a member of the collection with `role` ('view' or 'add'), or no longer one (None). Rows changed."""
    if role is None:
        return conn.execute("DELETE FROM collection_members WHERE collection_id = ? AND login = ?",
                            (collection_id, login)).rowcount
    return conn.execute("INSERT INTO collection_members (collection_id, login, role, added) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT (collection_id, login) DO UPDATE SET role = excluded.role WHERE role IS NOT excluded.role",
                        (collection_id, login, role, now)).rowcount


def create(conn, owner, library, name, now):
    """A new collection; its id."""
    return conn.execute("INSERT INTO collections (owner, library, name, created, changed) VALUES (?, ?, ?, ?, ?)",
                        (owner, library, name, now, now)).lastrowid


def rename(conn, collection_id, name, now):
    """Rows changed."""
    return conn.execute("UPDATE collections SET name = ?, changed = ? WHERE id = ? AND name IS NOT ?",
                        (name, now, collection_id, name)).rowcount


def delete(conn, collection_id, now):
    """The collection, its items and its members deleted, and its public links revoked at `now`; collections deleted."""
    conn.execute("UPDATE shares SET revoked_at = ? WHERE collection_id = ? AND revoked_at IS NULL", (now, collection_id))
    conn.execute("DELETE FROM items WHERE collection_id = ?", (collection_id,))
    conn.execute("DELETE FROM collection_members WHERE collection_id = ?", (collection_id,))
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


def adders(conn, collection_id):
    """{(kind, photo_id, folder): the login that added it} of the collection's items."""
    return {(kind, photo_id, folder): by for kind, photo_id, folder, by in conn.execute(
        "SELECT kind, photo_id, folder, added_by FROM items WHERE collection_id = ?", (collection_id,))}


def item_count(conn, collection_id):
    """How many items the collection holds."""
    return conn.execute("SELECT COUNT(*) FROM items WHERE collection_id = ?", (collection_id,)).fetchone()[0]


def _next_position(conn, collection_id):
    return conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM items WHERE collection_id = ?",
                        (collection_id,)).fetchone()[0]


def add_photos(conn, collection_id, photo_ids, now, by):
    """Each of `photo_ids` an item of the collection added by `by` (a login), unless it is one already. Items added."""
    position, added = _next_position(conn, collection_id), 0
    for photo_id in photo_ids:
        made = conn.execute("INSERT OR IGNORE INTO items (collection_id, kind, photo_id, added, position, added_by) "
                            "VALUES (?, 'photo', ?, ?, ?, ?)", (collection_id, photo_id, now, position, by)).rowcount
        added += made
        position += made
    return added


def add_folder(conn, collection_id, folder, now, by):
    """The folder (as the library holds a row) an item of the collection added by `by`, unless it is one already. Items
    added."""
    return conn.execute("INSERT OR IGNORE INTO items (collection_id, kind, folder, added, position, added_by) "
                        "VALUES (?, 'folder', ?, ?, ?, ?)",
                        (collection_id, folder, now, _next_position(conn, collection_id), by)).rowcount


def _by(by):
    """The clause and value that keep a remove to the items `by` added; none for None (the owner's: any item)."""
    return ("", []) if by is None else (" AND added_by = ?", [by])


def remove_photos(conn, collection_id, photo_ids, by=None):
    """Items removed: of those `by` added alone, when given."""
    removed, ids, (clause, value) = 0, list(photo_ids), _by(by)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        removed += conn.execute("DELETE FROM items WHERE collection_id = ? AND kind = 'photo' AND photo_id IN (%s)%s"
                                % (",".join("?" * len(chunk)), clause), [collection_id] + chunk + value).rowcount
    return removed


def remove_folder(conn, collection_id, folder, by=None):
    """Items removed: none unless `by` added it, when given."""
    clause, value = _by(by)
    return conn.execute("DELETE FROM items WHERE collection_id = ? AND kind = 'folder' AND photo_id = 0 AND folder = ?"
                        + clause, [collection_id, folder] + value).rowcount
