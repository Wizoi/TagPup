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

A person's **Favorites** (docs/plans/favorites.md) is their collection named FAVORITES, matched as every name is (without
case), made the first time they heart a photo (`favorite`), a collection like any other in every other way: listed
first, opened, shown, shared. Renamed, it is a plain collection by its new name and the next heart makes a new Favorites;
deleted, everything is un-hearted. Which photos are hearted is `holding` on it, so a photo there through a folder item is
hearted too.
"""
import datetime

from tagpup.core import paths, validation
from tagpup.core.result import NotFound, Refused
from tagpup.services import library_view
from tagpup.store import collections as store
from tagpup.store import db
from tagpup.store import library_view as view_store
from tagpup.store import roots as store_roots

#: The most photos one add or remove may name (as a bulk edit: tagpup.services.batches.MAX_BATCH).
MOST_AT_ONCE = 5000
#: The most collections a person keeps in one library, and the most items one collection holds: each asked inside the
#: write that would pass it, refused with a sentence and nothing written.
MOST_COLLECTIONS = 200
MOST_ITEMS = 20_000

NO_ONE = "Collections are kept for a person: make the admin account (Users) and this PC keeps them as the admin's"
NO_SUCH = "There is no such collection"
TAKEN = "You have a collection named %s already"
ONE_THING = "Add photos by id or one folder; remove photos by id or one folder item"
NOTHING_THERE = "This library holds no photo in that folder"
TOO_MANY = "You keep %d collections in this library, the most there may be: delete one first"
FULL = "A collection holds at most %d photos and folders: this would make it more"
#: The name of a person's Favorites collection, the heart's (US spelling: owner, 2026-12-13).
FAVORITES = "Favorites"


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
    """The name trimmed, or Refused with the rule it breaks (tagpup.core.validation's "collection name")."""
    name = validation.trim(name) if isinstance(name, str) else ""
    problem = validation.problem("collection name", name)
    if problem:
        raise Refused(problem)
    return name


def _an_id(value):
    """Is `value` an id SQLite can hold: a whole number from 1 to 2**63 - 1 (a bool is not one)?"""
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value < 2 ** 63


def _ids(photo_ids):
    if not isinstance(photo_ids, list) or len(photo_ids) > MOST_AT_ONCE or not all(map(_an_id, photo_ids)):
        raise Refused(ONE_THING)
    return list(dict.fromkeys(photo_ids))


def _held(cursor, owner, library, collection_id):
    """The collection's name, or NotFound: another person's, another library's and none are alike."""
    name = store.one(cursor, owner, library, collection_id) if _an_id(collection_id) else None
    if name is None:
        raise NotFound(NO_SUCH)
    return name


def _photo_items(conn, items):
    """{photo id: (path, taken)} of a collection's photo items the library has and the asker may see."""
    ids = [photo_id for kind, photo_id, _folder in items if kind == store.PHOTO]
    withheld = view_store.withheld_among(conn, ids)
    return {photo_id: row for photo_id, row in view_store.held_rows(conn, ids).items() if photo_id not in withheld}


def _folder_items(conn, items):
    """[(item, native or None)] of a collection's folder items in the order added: None for one whose root is one the
    library no longer has or this machine does not place (user action: the owner removes a root), shown missing."""
    found = []
    for kind, _photo_id, folder in items:
        if kind == store.FOLDER_ITEM:
            try:
                found.append((folder, store_roots.from_row(conn, folder)))
            except paths.RootsError:
                found.append((folder, None))
    return found


def _under(native):
    """The views' folder source of a folder item, with its subfolders (spelled as the library's first place already)."""
    return view_store.Source(view_store.FOLDER, native, True)


def _resolved(conn, items):
    """(ids in the views' order, {item: (native, photos seen under it)}, the photo items no folder item holds) of a
    collection's items, on the library's connection `conn` (a viewer's withholds): the photo items the library has, and
    each folder's photos with its subfolders, each read once, of ids and dates alone, and put in order once."""
    photos = _photo_items(conn, items)
    taken = {photo_id: row[1] for photo_id, row in photos.items()}
    folders = {}
    for item, native in _folder_items(conn, items):
        found = view_store.source_taken(conn, _under(native)) if native else {}
        folders[item] = (native, len(found))
        taken.update(found)
    within = _within([native for native, _count in folders.values() if native])
    alone = [photo_id for kind, photo_id, _folder in items
             if kind == store.PHOTO and photo_id in photos and not within(photos[photo_id][0])]
    return view_store.in_taken_order(taken), folders, alone


def _within(folders):
    """Is a path under any of `folders` (natives)? Their keys made once here, a path's once a question: never a key for
    each pair (a collection of 20,000 photo items and 50 folders)."""
    keys = [paths.key(folder) for folder in folders]

    def within(path):
        path_key = paths.key(path)
        return any(paths.keyed_under(path_key, folder_key) for folder_key in keys)
    return within


def _summary(conn, items):
    """(count, its first photo's id or None) of a collection, without reading its folders' photos: each folder counted
    (one under another folder item is in it already) and its first photo read alone; a photo item counted apart only when
    no folder item holds it."""
    photos, folders = _photo_items(conn, items), [native for _item, native in _folder_items(conn, items) if native]
    in_folder = _within(folders)
    count, firsts = 0, []
    for folder in folders:
        if not in_folder(folder):
            count += view_store.count(conn, _under(folder))
            firsts += view_store.all_ids(conn, _under(folder), 1)[0]
    count += sum(1 for path, _taken in photos.values() if not in_folder(path))
    taken = {photo_id: row[1] for photo_id, row in photos.items()}
    taken.update((photo_id, row[1]) for photo_id, row in view_store.held_rows(conn, firsts).items())
    first = view_store.in_taken_order(taken)[:1]
    return count, first[0] if first else None


def _kept(conn, items, selected):
    """The ids of `selected` -- {photo id: (path, taken)} -- a collection holds: as a photo item, or under a folder
    item's path. Nothing counted, no cover read."""
    kept = {photo_id for kind, photo_id, _folder in items if kind == store.PHOTO}
    within = _within([native for _item, native in _folder_items(conn, items) if native])
    return {photo_id for photo_id, (path, _taken) in selected.items() if photo_id in kept or within(path)}


def _selected(conn, photo_ids):
    """{photo id: (path, taken)} of `photo_ids` the library has, less what the connection withholds."""
    selected = view_store.held_rows(conn, photo_ids)
    for photo_id in view_store.withheld_among(conn, selected):
        del selected[photo_id]
    return selected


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


def holding(library, owner, collection_id, photo_ids, withheld=None):
    """The ids of `photo_ids` the owner's collection holds now -- photos the library still has and the asker may see, as
    photo items or under a folder item -- as the panel's light read asks it (_kept), without resolving the collection:
    what a public link asks of each picture it answers (tagpup.services.share_links). None of them for a collection
    that is not the owner's in this library, or not there."""
    owner, key = _owner(owner), library.file_key
    items = store.read(file_of(library), lambda cursor: (
        store.items(cursor, [collection_id])[collection_id]
        if _an_id(collection_id) and store.one(cursor, owner, key, collection_id) is not None else None), nothing=None)
    if not items:
        return set()
    return _reading(library, withheld, lambda conn: _kept(conn, items, _selected(conn, photo_ids)))


def opened(library, owner, collection_id, withheld=None):
    """{id, name, ids, total, held: the photo items among `ids` that no folder item holds (Remove is theirs; one a folder
    item holds too is there through the folder), folders: [{item: as held, what remove names, folder:
    native (as held when its root is gone), name, count, missing}] in the order added}: a collection open. NotFound for one
    that is not the owner's in this library."""
    owner, key = _owner(owner), library.file_key
    name, items = store.read(file_of(library), lambda cursor: (
        _held(cursor, owner, key, collection_id), store.items(cursor, [collection_id])[collection_id]),
        nothing=(None, None))
    if name is None:
        raise NotFound(NO_SUCH)
    ids, folders, held = _reading(library, withheld, lambda conn: _resolved(conn, items))
    return {"id": collection_id, "name": name, "ids": ids, "total": len(ids), "held": held,
            "folders": [{"item": item, "folder": native or item, "name": paths.row_name(item), "count": count,
                         "missing": not count} for item, (native, count) in folders.items()]}


def listed(library, owner, holding=None, withheld=None):
    """{collections: [{id, name, count, cover: card of its first photo or null}]}: the owner's collections in this
    library, by name, each counted without reading every photo of its folders (_summary). Given `holding`, photo ids (the
    panel's selection, none for none), the light read instead: [{id, name, holding: how many of them it keeps, as photo
    items or under a folder item, favorites}], nothing counted and no cover read. Nothing kept is none. Each says whether
    it is the owner's Favorites (`favorites`), listed first."""
    owner, key = _owner(owner), library.file_key

    def read(cursor):
        rows = store.owned(cursor, owner, key)
        return rows, store.items(cursor, [collection_id for collection_id, _name in rows]), store.named(cursor, owner, key, FAVORITES)
    rows, items, favorites = store.read(file_of(library), read, nothing=([], {}, None))
    if not rows:
        return {"collections": []}
    rows.sort(key=lambda row: row[0] != favorites)   # Favorites first, the rest by name as read

    if holding is not None:
        def held(conn):
            selected = _selected(conn, holding)
            return {collection_id: len(_kept(conn, items[collection_id], selected)) for collection_id, _name in rows}
        each = _reading(library, withheld, held) if holding else {}
        return {"collections": [{"id": collection_id, "name": name, "holding": each.get(collection_id, 0),
                                 "favorites": collection_id == favorites} for collection_id, name in rows]}
    each = _reading(library, withheld, lambda conn: {
        collection_id: _summary(conn, items[collection_id]) for collection_id, _name in rows})
    covers = {card["id"]: card for card in library_view.cards(
        library, [first for _count, first in each.values() if first is not None], withheld=withheld)}
    return {"collections": [{"id": collection_id, "name": name, "count": each[collection_id][0],
                             "cover": covers.get(each[collection_id][1]), "favorites": collection_id == favorites}
                            for collection_id, name in rows]}


def favorites_id(library, owner):
    """The id of the owner's Favorites in this library, or None for none: the one rule of which collection it is (the
    store's lookup by name, as the unique index compares names)."""
    owner, key = _owner(owner), library.file_key
    return store.read(file_of(library), lambda cursor: store.named(cursor, owner, key, FAVORITES), nothing=None)


def hearted(library, owner, photo_ids, withheld=None):
    """The ids of `photo_ids` the owner's Favorites holds (`holding`): none when they have no Favorites here."""
    return holding(library, owner, favorites_id(library, owner), photo_ids, withheld)


def favorite(library, owner, photo_ids, on, withheld=None):
    """{changed, hearted}: `photo_ids` put in the owner's Favorites (`on`: those the library has and the asker may see;
    Favorites made when there is none and one is added) or taken out, in ONE write that finds Favorites and changes it,
    so a rename or a delete in another tab is never written into, and two hearts at once make one Favorites. `changed` is
    the server's count, `hearted` which of them it holds after the write (a photo there through a folder item stays
    hearted when taken out as a photo)."""
    if not isinstance(on, bool):
        raise Refused(ONE_THING)
    owner, key, wanted = _owner(owner), library.file_key, _ids(photo_ids)
    seen = _seen(library, wanted, withheld) if on else wanted

    def changed(conn):
        kept = store.named(conn, owner, key, FAVORITES)
        if not seen:
            return kept, 0
        now = _now()
        if not on:
            count = store.remove_photos(conn, kept, seen) if kept is not None else 0
        else:
            if kept is None:
                if store.how_many(conn, owner, key) >= MOST_COLLECTIONS:
                    raise Refused(TOO_MANY % MOST_COLLECTIONS)
                kept = store.create(conn, owner, key, FAVORITES, now)
            count = store.add_photos(conn, kept, seen, now)
            if count and store.item_count(conn, kept) > MOST_ITEMS:
                raise Refused(FULL % MOST_ITEMS)   # the transaction rolled back: nothing added, nothing made
        if count:
            store.touch(conn, kept, now)
        return kept, count
    kept, count = store.write(file_of(library), changed)
    now = holding(library, owner, kept, wanted, withheld) if kept is not None else set()
    return {"changed": count, "hearted": [photo_id for photo_id in wanted if photo_id in now]}


def create(library, owner, name):
    """{id, name, changed: 1}: a new collection, empty. Refused for a name the owner has in this library already."""
    owner, name, key = _owner(owner), _name(name), library.file_key

    def made(conn):
        if store.named(conn, owner, key, name) is not None:
            raise Refused(TAKEN % name)
        if store.how_many(conn, owner, key) >= MOST_COLLECTIONS:
            raise Refused(TOO_MANY % MOST_COLLECTIONS)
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
        return store.delete(conn, collection_id, _now())
    return {"changed": store.write(file_of(library), deleted)}


def _seen(library, wanted, withheld):
    """The ids of `wanted` the library has and the asker may see, in the order asked."""
    def seen(conn):
        there = view_store.existing_ids(conn, wanted) - view_store.withheld_among(conn, wanted)
        return [photo_id for photo_id in wanted if photo_id in there]
    return _reading(library, withheld, seen)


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
            held = view_store.count(conn, library_view.source_of(library, "folder", folder, recursive=True))
            return store_roots.to_row(conn, folder) if held else None
        folder = _reading(library, withheld, holds)
        if folder is None:
            raise Refused(NOTHING_THERE)
    else:
        wanted = _seen(library, _ids(photo_ids), withheld)

    def added(conn):
        _held(conn, owner, key, collection_id)
        now = _now()
        count = store.add_folder(conn, collection_id, folder, now) if folder is not None else \
            store.add_photos(conn, collection_id, wanted, now)
        if count:
            if store.item_count(conn, collection_id) > MOST_ITEMS:
                raise Refused(FULL % MOST_ITEMS)   # the transaction rolled back: nothing added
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
