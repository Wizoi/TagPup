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

Version 4 (docs/plans/albums.md): an album, a published layer over one collection (`albums`, keyed by its collection's
id: one album a collection, so two publishes at once make one), a library's shelves (`shelves`, named once each without
case, in an order) and which shelves each album sits on (`album_shelves`). An album holds no photo: its collection does
(services.collections.resolved). Written only by tagpup.services.albums, but for an album's live link revoked from
Public links, which sets that album back to family in the revoke's own write (`link_revoked`, tagpup.services.share_links.revoke). Deleting a collection deletes its album and
its shelf rows in the same transaction (`delete`).

Version 5 (docs/plans/albums.md, cut 4): a link may be `live` (`shares.live`), an album's: it holds no items, and its
photos are its collection's as they are at each answer (tagpup.services.share_links). An album names its one live link
(`albums.link_share_id`), made when it is published unlisted or with a passcode, revoked when it goes back to family or
to a draft (tagpup.services.albums).
"""
import os

from tagpup.core import paths
from tagpup.store import home_file

#: The folder in the data folder that holds the collections file, and the file.
FOLDER = "collections"
FILE = "collections.db"

#: The version the code below reads and writes: 2 added the public links (docs/plans/public-share-links.md), 3 the
#: members and who added each item (docs/plans/shared-collections.md), 4 the albums and their shelves
#: (docs/plans/albums.md), 5 an album's live link (`shares.live`).
SCHEMA_VERSION = 5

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
#: An album of a collection (docs/plans/albums.md): how it is shown -- title, description, the cover and header photo
#: (NULL: its first photo), the header's vertical crop (0-100) and style, the page's switches -- who may see it
#: (`visibility`), when it was published (NULL: a draft, its owner's alone), when it last changed, and its live link
#: (`link_share_id`, a row of `shares`, live: made when it is published unlisted or with a passcode). A shelf is a library's, named once
#: without case, in `position` order; an album sits on any number of shelves, in `position` order on each.
_ALBUMS = (
    """CREATE TABLE albums (collection_id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
           cover_id INTEGER, header_id INTEGER, header_y INTEGER NOT NULL DEFAULT 50,
           header_style TEXT NOT NULL DEFAULT 'full' CHECK (header_style IN ('full', 'fade', 'color')),
           visibility TEXT NOT NULL DEFAULT 'family' CHECK (visibility IN ('family', 'unlisted', 'passcode')),
           slideshow INTEGER NOT NULL DEFAULT 1, people INTEGER NOT NULL DEFAULT 1, download INTEGER NOT NULL DEFAULT 1,
           published_at TEXT, changed TEXT NOT NULL, link_share_id INTEGER)""",
    """CREATE TABLE shelves (id INTEGER PRIMARY KEY AUTOINCREMENT, library TEXT NOT NULL, name TEXT NOT NULL,
           position INTEGER NOT NULL)""",
    "CREATE UNIQUE INDEX shelves_by_name ON shelves(library, name COLLATE NOCASE)",
    """CREATE TABLE album_shelves (collection_id INTEGER NOT NULL, shelf_id INTEGER NOT NULL, position INTEGER NOT NULL,
           PRIMARY KEY (collection_id, shelf_id)) WITHOUT ROWID""",
    "CREATE INDEX album_shelves_by_shelf ON album_shelves(shelf_id, position)",
)
_TABLES += _ALBUMS
#: A live link, an album's (version 5): no items, its photos its collection's at each answer.
_LIVE = ("ALTER TABLE shares ADD COLUMN live INTEGER NOT NULL DEFAULT 0",)
_TABLES += _LIVE
#: A file of version 1 brought up to 2: the links' tables added, nothing else touched. 2 to 3: the members' table, and
#: who added each item, its collection's owner for every item kept before. 3 to 4: the albums' tables, empty. 4 to 5:
#: every link kept is frozen (live 0).
_UPGRADES = {2: _SHARES, 3: _MEMBERS + (
    "ALTER TABLE items ADD COLUMN added_by TEXT NOT NULL DEFAULT ''",
    "UPDATE items SET added_by = (SELECT owner FROM collections WHERE collections.id = items.collection_id)",
), 4: _ALBUMS, 5: _LIVE}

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


def every_member(conn):
    """[(collection id, name, owner, library, login, role)] of every member of every collection of the home, a collection's
    together, by its name: what the admin's Sharing lists (services.collections.shared_by_everyone)."""
    return conn.execute("SELECT c.id, c.name, c.owner, c.library, m.login, m.role FROM collection_members m "
                        "JOIN collections c ON c.id = m.collection_id "
                        "ORDER BY c.name COLLATE NOCASE, c.id, m.login").fetchall()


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
    """The collection, its items, its members, its album and the album's shelf rows deleted, and its public links
    revoked at `now`; collections deleted."""
    conn.execute("UPDATE shares SET revoked_at = ? WHERE collection_id = ? AND revoked_at IS NULL", (now, collection_id))
    conn.execute("DELETE FROM items WHERE collection_id = ?", (collection_id,))
    conn.execute("DELETE FROM collection_members WHERE collection_id = ?", (collection_id,))
    conn.execute("DELETE FROM album_shelves WHERE collection_id = ?", (collection_id,))
    conn.execute("DELETE FROM albums WHERE collection_id = ?", (collection_id,))
    return conn.execute("DELETE FROM collections WHERE id = ?", (collection_id,)).rowcount


def touch(conn, collection_id, now):
    conn.execute("UPDATE collections SET changed = ? WHERE id = ?", (now, collection_id))


# --- its items ---

def items(conn, collection_ids, by=None):
    """{collection id: [(kind, photo_id, folder)] in the order added} of `collection_ids`; with `by`, only the items
    that login added (an album's link: its owner's alone)."""
    found = {collection_id: [] for collection_id in collection_ids}
    ids = list(found)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        for collection_id, kind, photo_id, folder in conn.execute(
                "SELECT collection_id, kind, photo_id, folder FROM items WHERE collection_id IN (%s)%s "
                "ORDER BY collection_id, position" % (",".join("?" * len(chunk)), "" if by is None else " AND added_by = ?"),
                chunk + ([] if by is None else [by])):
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


def take_over(conn, collection_id, by, photo_ids=(), folder=None):
    """The items among `photo_ids` (or the folder item `folder`) of the collection that someone other than `by` added,
    made `by`'s: its owner adding an item a member added (an album's link shows its owner's items alone). Items
    changed."""
    if folder is not None:
        return conn.execute("UPDATE items SET added_by = ? WHERE collection_id = ? AND kind = 'folder' AND photo_id = 0 "
                            "AND folder = ? AND added_by != ?", (by, collection_id, folder, by)).rowcount
    taken, ids = 0, list(photo_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        taken += conn.execute("UPDATE items SET added_by = ? WHERE collection_id = ? AND kind = 'photo' AND photo_id IN (%s) "
                              "AND added_by != ?" % ",".join("?" * len(chunk)), [by, collection_id] + chunk + [by]).rowcount
    return taken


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


# --- albums (docs/plans/albums.md) ---

#: An album's columns as `album` and `albums_of` read them, in this order.
ALBUM_COLUMNS = ("collection_id", "owner", "name", "title", "description", "cover_id", "header_id", "header_y",
                 "header_style", "visibility", "slideshow", "people", "download", "published_at", "changed")
#: The ones a change of the album sets (`save_album`).
SETTINGS = ALBUM_COLUMNS[3:13]
_ALBUM_SELECT = ("SELECT c.id, c.owner, c.name, a.title, a.description, a.cover_id, a.header_id, a.header_y, "
                 "a.header_style, a.visibility, a.slideshow, a.people, a.download, a.published_at, a.changed "
                 "FROM albums a JOIN collections c ON c.id = a.collection_id")


def album(conn, library, collection_id):
    """{column: value} (ALBUM_COLUMNS) of the album of collection `collection_id` in `library`, or None: another
    library's and none alike."""
    row = conn.execute(_ALBUM_SELECT + " WHERE a.collection_id = ? AND c.library = ?", (collection_id, library)).fetchone()
    return dict(zip(ALBUM_COLUMNS, row)) if row else None


def album_defaults(conn):
    """{column: value} of what an album is made with, the albums table's own defaults (its schema, the one place they
    are written): what the editor shows of a collection not yet saved as an album."""
    found = {}
    for _cid, name, _kind, _notnull, default, _pk in conn.execute("PRAGMA table_info(albums)"):
        if default is not None:
            found[name] = int(default) if default.isdigit() else default.strip("'")
    return found


def albums_of(conn, library):
    """[{column: value}] of every album in `library`, drafts too, by collection id."""
    return [dict(zip(ALBUM_COLUMNS, row)) for row in conn.execute(
        _ALBUM_SELECT + " WHERE c.library = ? ORDER BY a.collection_id", (library,))]


def every_album(conn):
    """[{collection_id, owner, library, title, visibility, published_at}] of every library's albums, by title."""
    columns = ("collection_id", "owner", "library", "title", "visibility", "published_at")
    return [dict(zip(columns, row)) for row in conn.execute(
        "SELECT c.id, c.owner, c.library, a.title, a.visibility, a.published_at FROM albums a "
        "JOIN collections c ON c.id = a.collection_id ORDER BY a.title COLLATE NOCASE, c.id")]


def save_album(conn, collection_id, settings, now):
    """The album of the collection made with `settings` ({column of SETTINGS: value}), or those of an album it has
    changed to them; rows changed (0: it held them already)."""
    names = [name for name in SETTINGS if name in settings]
    values = [settings[name] for name in names]
    if conn.execute("SELECT 1 FROM albums WHERE collection_id = ?", (collection_id,)).fetchone() is None:
        return conn.execute("INSERT INTO albums (collection_id, changed, %s) VALUES (?, ?, %s)"
                            % (", ".join(names), ", ".join("?" * len(names))), [collection_id, now] + values).rowcount
    if not names:
        return 0
    return conn.execute("UPDATE albums SET changed = ?, %s WHERE collection_id = ? AND NOT (%s)"
                        % (", ".join("%s = ?" % name for name in names), " AND ".join("%s IS ?" % name for name in names)),
                        [now] + values + [collection_id] + values).rowcount


def set_published(conn, collection_id, published_at, now):
    """The album published at `published_at` (kept when it is published already), or back to a draft (None); rows
    changed."""
    if published_at is None:
        return conn.execute("UPDATE albums SET published_at = NULL, changed = ? WHERE collection_id = ? "
                            "AND published_at IS NOT NULL", (now, collection_id)).rowcount
    return conn.execute("UPDATE albums SET published_at = ?, changed = ? WHERE collection_id = ? AND published_at IS NULL",
                        (published_at, now, collection_id)).rowcount


def album_link(conn, collection_id):
    """The id of the album's live link as last made (it may have ended since), or None."""
    row = conn.execute("SELECT link_share_id FROM albums WHERE collection_id = ?", (collection_id,)).fetchone()
    return row[0] if row else None


def set_album_link(conn, collection_id, share_id):
    conn.execute("UPDATE albums SET link_share_id = ? WHERE collection_id = ?", (share_id, collection_id))


def link_revoked(conn, share_id, now):
    """The album whose live link is `share_id` back to family, the link forgotten: that link revoked from Public links,
    in the revoke's write (main session, 2026-12-14), so the album never makes a new link its owner did not ask for."""
    conn.execute("UPDATE albums SET visibility = 'family', link_share_id = NULL, changed = ? WHERE link_share_id = ?",
                 (now, share_id))


def shelves(conn, library):
    """[(id, name)] of the library's shelves, in their order."""
    return conn.execute("SELECT id, name FROM shelves WHERE library = ? ORDER BY position, id", (library,)).fetchall()


def placed(conn, library):
    """[(shelf id, collection id)] of the albums on the library's shelves, each shelf's in its order."""
    return conn.execute("SELECT s.shelf_id, s.collection_id FROM album_shelves s JOIN shelves h ON h.id = s.shelf_id "
                        "WHERE h.library = ? ORDER BY s.shelf_id, s.position, s.collection_id", (library,)).fetchall()


def shelf_named(conn, library, name):
    """The id of the library's shelf called `name` (without case), or None."""
    row = conn.execute("SELECT id FROM shelves WHERE library = ? AND name = ? COLLATE NOCASE", (library, name)).fetchone()
    return row[0] if row else None


def add_shelf(conn, library, name):
    """A new shelf, last of the library's; its id."""
    return conn.execute("INSERT INTO shelves (library, name, position) VALUES (?, ?, "
                        "(SELECT COALESCE(MAX(position), 0) + 1 FROM shelves WHERE library = ?))",
                        (library, name, library)).lastrowid


def rename_shelf(conn, library, shelf_id, name):
    """Rows changed."""
    return conn.execute("UPDATE shelves SET name = ? WHERE id = ? AND library = ? AND name IS NOT ?",
                        (name, shelf_id, library, name)).rowcount


def order_shelves(conn, library, shelf_ids):
    """The library's shelves put in the order of `shelf_ids`; rows changed."""
    return sum(conn.execute("UPDATE shelves SET position = ? WHERE id = ? AND library = ? AND position IS NOT ?",
                            (position, shelf_id, library, position)).rowcount
               for position, shelf_id in enumerate(shelf_ids, 1))


def delete_shelf(conn, library, shelf_id):
    """The shelf and its albums' places on it deleted (the albums stay); shelves deleted."""
    if conn.execute("SELECT 1 FROM shelves WHERE id = ? AND library = ?", (shelf_id, library)).fetchone() is None:
        return 0
    conn.execute("DELETE FROM album_shelves WHERE shelf_id = ?", (shelf_id,))
    return conn.execute("DELETE FROM shelves WHERE id = ?", (shelf_id,)).rowcount


def shelve(conn, collection_id, shelf_ids):
    """The album on exactly the shelves `shelf_ids` (the caller checked they are its library's): a shelf it was on
    keeps its place, a new one has it last; rows changed."""
    held = {shelf for (shelf,) in conn.execute("SELECT shelf_id FROM album_shelves WHERE collection_id = ?",
                                               (collection_id,))}
    wanted = set(shelf_ids)
    changed = 0
    for shelf_id in held - wanted:
        changed += conn.execute("DELETE FROM album_shelves WHERE collection_id = ? AND shelf_id = ?",
                                (collection_id, shelf_id)).rowcount
    for shelf_id in [shelf for shelf in shelf_ids if shelf not in held]:
        changed += conn.execute("INSERT INTO album_shelves (collection_id, shelf_id, position) VALUES (?, ?, "
                                "(SELECT COALESCE(MAX(position), 0) + 1 FROM album_shelves WHERE shelf_id = ?))",
                                (collection_id, shelf_id, shelf_id)).rowcount
    return changed
