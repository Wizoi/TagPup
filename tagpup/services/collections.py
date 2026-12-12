"""A person's collections: photos and folders they keep together, by name, in one library (docs/plans/collections.md).

Every read and write of a collection is here; the file is tagpup.store.collections, the home's, never a library's. Each
call names its owner, a login (tagpup.core.actor.login, the routes'), and the library: a collection of another person,
of another library or not there is NotFound alike, so an id in a URL tells nothing of someone else's.

`photo_ids` is the ONE place a collection becomes photos: the photo items the library still has, and each folder item's
photos now with its subfolders (the views' folder source, tagpup.services.library_view.source_of), each once, in the views'
order by Date Taken; less what the asker may not see, by the views' own rule (`withheld`, tagpup.web.state.withheld,
read through store.library_view on a viewer's connection). The page, the slideshow and a later share all ask it.

A folder is held as the library holds a row (store_roots.to_row: `@root/rel` under a root, the native path outside every
root), so a root that gains a new first place keeps its items, and the same folder added in another spelling is one
item. Removed by that held form, `item`, never a path: taking an item out of one's own collection looks at no disk, and
the door does not vet it as a folder the library offers. A folder renamed or moved outside the app is not followed:
nothing else that names a folder of the library by its path follows one either (its folders are derived from its photos'
paths; added_folders keeps its path), so an item whose folder holds no photo the asker can see -- or whose root the
library no longer has -- is shown missing, with Remove (`opened`'s `missing`).
"""
import datetime
import os

from tagpup.core import paths
from tagpup.core.result import NotFound, Refused
from tagpup.services import library_view
from tagpup.store import collections as store
from tagpup.store import db
from tagpup.store import library_view as view_store
from tagpup.store import roots as store_roots

#: The longest name a collection may have.
LONGEST_NAME = 80
#: The most photos one add or remove may name (as a bulk edit: tagpup.services.batches.MAX_BATCH).
MOST_AT_ONCE = 5000

NO_ONE = "Collections are kept for a person: make the admin account (Users) and this PC keeps them as the admin's"
NO_SUCH = "There is no such collection"
NAME_IT = "Name the collection: up to %d characters" % LONGEST_NAME
TAKEN = "You have a collection named %s already"
ONE_THING = "Add photos by id or one folder; remove photos by id or one folder item"
NOTHING_THERE = "This library holds no photo in that folder"


def file_of(library):
    """The collections file of the home `library` is in: data/collections/collections.db beside the libraries."""
    return store.file_in(library.folder)


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _owner(owner):
    if not owner:
        raise Refused(NO_ONE)
    return owner


def _name(name):
    name = name.strip() if isinstance(name, str) else ""
    if not name or len(name) > LONGEST_NAME or any(ord(ch) < 32 for ch in name):
        raise Refused(NAME_IT)
    return name


def _ids(photo_ids):
    if (not isinstance(photo_ids, list) or len(photo_ids) > MOST_AT_ONCE
            or not all(isinstance(each, int) and not isinstance(each, bool) and each > 0 for each in photo_ids)):
        raise Refused(ONE_THING)
    return list(dict.fromkeys(photo_ids))


def _held(cursor, owner, library, collection_id):
    """The collection's name, or NotFound: another person's, another library's and none are alike."""
    name = store.one(cursor, owner, library, collection_id) if isinstance(collection_id, int) else None
    if name is None:
        raise NotFound(NO_SUCH)
    return name


def _resolved(conn, library, items):
    """(ids in the views' order, {folder: photos seen in it}) of a collection's items, on the library's connection
    `conn` (a viewer's withholds): the photo items the library has, and each folder's photos with its subfolders."""
    photo_items = [photo_id for kind, photo_id, _folder in items if kind == store.PHOTO]
    found = view_store.existing_ids(conn, photo_items) - view_store.withheld_among(conn, photo_items)
    folders = {}
    for kind, _photo_id, folder in items:
        if kind == store.FOLDER_ITEM:
            native = _native(conn, folder)
            if native is None:
                folders[folder] = (None, 0)
                continue
            source = library_view.source_of(library, "folder", native, recursive=True)
            ids, total = view_store.all_ids(conn, source, library_view.MAX_IDS)
            folders[folder] = (native, total)
            found.update(ids)
    return view_store.taken_order(conn, found), folders


def _native(conn, folder):
    """A folder item, held as the library holds a row, as this machine spells it; None when its root is one the library
    no longer has or this machine does not place (user action: the owner removes a root): shown missing."""
    try:
        return store_roots.from_row(conn, folder)
    except paths.RootsError:
        return None


def _reading(library, withheld, work):
    """`work(conn)` on the library, read-only, one transaction (a viewer's connection when `withheld`)."""
    conn = library_view.opened(library, withheld)
    try:
        db.begin(conn)
        return work(conn)
    finally:
        conn.close()


def photo_ids(library, owner, collection_id, withheld=None):
    """The photos of the collection, in the views' order by Date Taken, each once: the ONE resolver (module doc)."""
    return opened(library, owner, collection_id, withheld)["ids"]


def opened(library, owner, collection_id, withheld=None):
    """{id, name, ids, total, held: the photo items among `ids`, folders: [{item: as held, what remove names, folder:
    native (as held when its root is gone), name, count, missing}] in the order added}: a collection open. NotFound for one
    that is not the owner's in this library."""
    owner, key = _owner(owner), library.file_key
    name, items = store.read(file_of(library), lambda cursor: (
        _held(cursor, owner, key, collection_id), store.items(cursor, [collection_id])[collection_id]),
        nothing=(None, None))
    if name is None:
        raise NotFound(NO_SUCH)
    ids, folders = _reading(library, withheld, lambda conn: _resolved(conn, library, items))
    shown = set(ids)
    held = [photo_id for kind, photo_id, _folder in items if kind == store.PHOTO and photo_id in shown]
    return {"id": collection_id, "name": name, "ids": ids, "total": len(ids), "held": held,
            "folders": [_folder_said(folder, *folders[folder]) for kind, _photo_id, folder in items if kind == store.FOLDER_ITEM]}


def _folder_said(item, native, count):
    return {"item": item, "folder": native or item, "name": os.path.basename(native) if native else item.rsplit("/", 1)[-1],
            "count": count, "missing": not count}


def listed(library, owner, holding=(), withheld=None):
    """{collections: [{id, name, count, cover: card of its first photo or null, holding: how many of the photo ids
    `holding` it keeps as photo items}]}: the owner's collections in this library, by name. Nothing kept is none."""
    owner, key, want = _owner(owner), library.file_key, set(holding)

    def read(cursor):
        rows = store.owned(cursor, owner, key)
        return rows, store.items(cursor, [collection_id for collection_id, _name in rows])
    rows, items = store.read(file_of(library), read, nothing=([], {}))
    if not rows:
        return {"collections": []}
    each = _reading(library, withheld, lambda conn: {
        collection_id: _resolved(conn, library, items[collection_id])[0] for collection_id, _name in rows})
    covers = {card["id"]: card for card in library_view.cards(
        library, [ids[0] for ids in each.values() if ids], withheld=withheld)}
    return {"collections": [{
        "id": collection_id, "name": name, "count": len(each[collection_id]),
        "cover": covers.get(each[collection_id][0]) if each[collection_id] else None,
        "holding": sum(1 for kind, photo_id, _folder in items[collection_id]
                       if kind == store.PHOTO and photo_id in want and photo_id in each[collection_id])}
        for collection_id, name in rows]}


def create(library, owner, name):
    """{id, name, changed: 1}: a new collection, empty. Refused for a name the owner has in this library already."""
    owner, name, key = _owner(owner), _name(name), library.file_key

    def made(conn):
        if store.named(conn, owner, key, name) is not None:
            raise Refused(TAKEN % name)
        return store.create(conn, owner, key, name, _now())
    return {"id": store.write(file_of(library), made), "name": name, "changed": 1}


def rename(library, owner, collection_id, name):
    """{changed}: the collection renamed, its id kept."""
    owner, name, key = _owner(owner), _name(name), library.file_key

    def renamed(conn):
        _held(conn, owner, key, collection_id)
        other = store.named(conn, owner, key, name)
        if other is not None and other != collection_id:
            raise Refused(TAKEN % name)
        return store.rename(conn, collection_id, name, _now())
    return {"changed": store.write(file_of(library), renamed)}


def delete(library, owner, collection_id):
    """{changed}: the collection and its items deleted."""
    owner, key = _owner(owner), library.file_key

    def deleted(conn):
        _held(conn, owner, key, collection_id)
        return store.delete(conn, collection_id)
    return {"changed": store.write(file_of(library), deleted)}


def _folder(folder):
    if not isinstance(folder, str) or not folder.strip():
        raise Refused(ONE_THING)
    return paths.stored(folder)


def add(library, owner, collection_id, photo_ids=None, folder=None, withheld=None):
    """{added}: photos by id (those the library has and the asker may see; another is as one the library lacks), or
    one folder the library holds a photo the asker may see in, kept as the library holds a row; an item already kept is not
    added again."""
    owner, key = _owner(owner), library.file_key
    if (photo_ids is None) == (folder is None):
        raise Refused(ONE_THING)
    if folder is not None:
        folder = _folder(folder)

        def holds(conn):
            held = view_store.all_ids(conn, library_view.source_of(library, "folder", folder, recursive=True), 1)[1]
            return store_roots.to_row(conn, folder) if held else None
        folder = _reading(library, withheld, holds)
        if folder is None:
            raise Refused(NOTHING_THERE)
    else:
        wanted = _ids(photo_ids)

        def seen(conn):
            there = view_store.existing_ids(conn, wanted) - view_store.withheld_among(conn, wanted)
            return [photo_id for photo_id in wanted if photo_id in there]
        wanted = _reading(library, withheld, seen)

    def added(conn):
        _held(conn, owner, key, collection_id)
        now = _now()
        count = store.add_folder(conn, collection_id, folder, now) if folder is not None else \
            store.add_photos(conn, collection_id, wanted, now)
        if count:
            store.touch(conn, collection_id, now)
        return count
    return {"added": store.write(file_of(library), added)}


def remove(library, owner, collection_id, photo_ids=None, item=None):
    """{removed}: photo items by id, or one folder item by its `item` (as `opened` says it), out of the collection; the
    photos themselves are not touched, and no disk or library is read."""
    owner, key = _owner(owner), library.file_key
    if (photo_ids is None) == (item is None) or (item is not None and not isinstance(item, str)):
        raise Refused(ONE_THING)
    wanted = _ids(photo_ids) if item is None else None

    def removed(conn):
        _held(conn, owner, key, collection_id)
        count = store.remove_folder(conn, collection_id, item) if item is not None else \
            store.remove_photos(conn, collection_id, wanted)
        if count:
            store.touch(conn, collection_id, _now())
        return count
    return {"removed": store.write(file_of(library), removed)}
