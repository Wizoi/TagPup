"""The library's folders: the one answer to "is this folder the library's".

A folder is the library's when it holds one of its photos directly, or when it was added
(tagpup.store.added_folders) -- it, or a folder above it added with its subfolders --
unless it is one of the library's ignored folders (`library.ignored`) or under one: an
ignored folder is never the library's, even under a folder added with its subfolders. Nor is
a folder in the TagPup bin (tagpup.core.paths.in_bin), whatever was added above it: what the
bin keeps is never a row, and ensure_row asks here, so no way in -- an index, Suggest, a
gathering's import -- makes one there (_never_held, the one rule of both).

There were two answers: the rows (store.photos, sync's walk and its sorting of new files,
the watcher, Remove Folder's list) and the rows or an add (Suggest, the writes). A folder
added whose index never ran was the library's to Suggest in and nobody's to sync, watch or
remove. Every consumer asks here: holds() for one folder (a point query, for ensure_row and
the services), of() for all of them at once (sync, the watcher, the lists).
"""

from tagpup.core import paths, validation
from tagpup.store import added_folders
from tagpup.store import roots as store_roots

#: The setting naming the library's ignored folders (tagpup.core.validation.SETTINGS),
#: read here as the store reads any setting: changed only through the journal.
IGNORED = "library.ignored"


def ignored(conn):
    """The library's ignored folders, as its settings hold them (the settings table is in every
    library's schema)."""
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (IGNORED,)).fetchone()
    return ignored_in(conn, row[0] if row else None)


def ignored_in(conn, text):
    """The folders a value of library.ignored names, as the table holds it (one a line, a root's folders by its name),
    each spelled on this machine: what the journal recorded of one, read as ignored reads the table's."""
    return validation.folder_list(store_roots.folders_to_native(text, store_roots.roots_for(conn))) if text else []


def is_ignored(folder, ignored_folders):
    """Is `folder` one of `ignored_folders`, or under one?"""
    return ignored_test(ignored_folders)(folder)


def ignored_test(ignored_folders):
    """is_ignored, for asking of many folders: `ignored_folders` keyed once, each folder asked keyed once."""
    keys = [paths.key(other) for other in ignored_folders if other]

    def test(folder):
        mine = paths.key(folder)
        return any(_keyed_at_or_under(mine, other) for other in keys)
    return test


def _keyed_at_or_under(mine, other):
    """Is the folder keyed `mine` the one keyed `other`, or under it? The rule of ignored_test, on keys."""
    return bool(mine) and (mine == other or paths.keyed_under(mine, other))


def _never_held(folder, ignored_folders):
    """Is `folder` one the library never holds, whatever was added above it: one in the TagPup bin (paths.in_bin, by
    its parts, no look) or one of `ignored_folders` or under one? The first question of holds and of Folders.holds."""
    return paths.in_bin(folder) or is_ignored(folder, ignored_folders)


def has_rows(conn, folder):
    """Does the library hold a photo directly in `folder`, whatever its settings ignore? Rows are the
    library's: a write to a photo with a row keeps the row true (#521). One point query."""
    where, params = store_roots.sql_in(conn, "path", folder)
    return conn.execute("SELECT 1 FROM photos WHERE " + where + " LIMIT 1", params).fetchone() is not None


def holds(conn, folder, ignored_folders=None):
    """Is `folder` the library's? `ignored_folders` are the library's ignored folders,
    read from its settings unless given. Two point queries and the added folders, a
    handful: what ensure_row asks for every row it would make."""
    if _never_held(folder, ignored(conn) if ignored_folders is None else ignored_folders):
        return False
    where, params = store_roots.sql_in(conn, "path", folder)
    if conn.execute("SELECT 1 FROM photos WHERE " + where + " LIMIT 1", params).fetchone() is not None:
        return True
    return added_folders.covers(conn, folder)


def holds_within(conn, folder):
    """Does the library hold `folder`, or anything under it: a photo's row, or a folder added? Where a folder may be made
    for the library (tagpup.services.photos.make_folder): beside the folders it holds, under the folder they share,
    which the library itself seldom holds (event folders are added one by one). One point query on the path index, then
    the added folders, a handful."""
    where, params = store_roots.sql_under(conn, "path", folder)
    if conn.execute("SELECT 1 FROM photos WHERE " + where + " LIMIT 1", params).fetchone() is not None:
        return True
    return any(paths.same(path, folder) or paths.is_under(path, folder) for path, _subfolders in added_folders.every(conn)) \
        or holds(conn, folder)


def with_rows(conn):
    """[(folder, photos the library holds directly in it)], the folder spelled as the
    library stores it, so it can be sent back to name the folder. Spellings differing only
    in case are one folder (the folders table's collation). Read from the derived folders, one
    statement: it read every row's path, 0.6 s on the 59,519-photo library against 0.01 s, the
    same answer in the three libraries (counted 2026-10-15, docs/findings.md #501)."""
    roots = store_roots.roots_for(conn)
    return [(paths.from_row(folder, roots), count) for folder, count in conn.execute(
        "SELECT f.path, COUNT(*) FROM photo_folder pf JOIN folders f ON f.id = pf.folder_id GROUP BY pf.folder_id")]


def of_one(conn, folder):
    """Folders (of's) holding what `folder`'s mark needs: its own row alone, never every folder of the library -- the
    photos the library holds directly in it, the added folders and the ignored ones. holds(folder) and rows.get(key) answer
    as of(conn)'s do; two seeks (its folders row, the photo_folder rows of its id) beside the added folders."""
    where, params = store_roots.sql_equals(conn, "path", folder)
    row = conn.execute("SELECT id, path FROM folders WHERE " + where, params).fetchone()
    count = 0 if row is None else conn.execute("SELECT COUNT(*) FROM photo_folder WHERE folder_id = ?",
                                               (row[0],)).fetchone()[0]
    rows = [(store_roots.from_row(conn, row[1]), count)] if count else []
    return Folders(rows, added_folders.every(conn), ignored(conn))


class Folders:
    """Every folder of a library at once (of): `rows` [(folder, photos directly in it)],
    `added` [(folder, with its subfolders)], `ignored` [folder]."""

    def __init__(self, rows, added, ignored_folders):
        self.rows = {paths.key(folder): (folder, count) for folder, count in rows}
        self.added = [(paths.stored(folder), bool(subfolders)) for folder, subfolders in added]
        self.ignored = [paths.stored(folder) for folder in ignored_folders]
        self._keyed = None
        self._added_keyed = None

    def holds(self, folder):
        """Is `folder` the library's (the module's holds, from what was read)? The added folders keyed once, for asking
        of many: keyed at each ask, photo_index's 1,097 took 8 ms a folder the rows do not hold (2026-12-08)."""
        if _never_held(folder, self.ignored):
            return False
        mine = paths.key(folder)
        if mine in self.rows:
            return True
        if self._added_keyed is None:
            self._added_keyed = [(paths.key(path), subfolders) for path, subfolders in self.added]
        return bool(mine) and any(mine == other or (subfolders and paths.keyed_under(mine, other))
                                  for other, subfolders in self._added_keyed)

    def _added_kept(self):
        return [path for path, _subfolders in self.added if not is_ignored(path, self.ignored)]

    def walked(self):
        """The folders sync walks and the watcher watches, besides the roots: each holding
        rows -- an ignored one too, so its rows are kept in step and a missing file told --
        and each added, but an ignored one. Not reduced to the topmost: the caller does."""
        return [folder for folder, _count in self.rows.values()] + self._added_kept()

    def hidden_by(self, folder):
        """The folders the library holds (walked, and holds) that are `folder` or under it, sorted: what an Ignore of
        `folder` would hide (is_ignored's rule). The folders keyed once, for asking of many."""
        if self._keyed is None:
            self._keyed = [(paths.key(kept), kept) for kept in self.walked()]
        mine = paths.key(folder)
        return sorted((kept for key, kept in self._keyed if _keyed_at_or_under(key, mine) and self.holds(kept)),
                      key=paths.key)

    def listed(self):
        """[(folder, photos directly in it)] of the folders Remove Folder offers and the
        picker counts: those holding rows and those added (0 when nothing is read yet),
        but an ignored one added."""
        found = dict(self.rows)
        for path in self._added_kept():
            found.setdefault(paths.key(path), (path, 0))
        return list(found.values())


def of(conn, ignored_folders=None, rows=None, adding=()):
    """Every folder of the library (Folders). `ignored_folders` are read from its settings
    unless given; `rows`, with_rows(conn), unless given (the watcher keeps them between
    changes of the photos); `adding`, folders an Add is about to record, taken as added with their subfolders
    (tagpup.services.settings.Unignoring)."""
    return Folders(with_rows(conn) if rows is None else rows,
                   added_folders.every(conn) + [(folder, True) for folder in adding],
                   ignored(conn) if ignored_folders is None else ignored_folders)
