"""A person's collections: photos and folders they keep together, by name, in one library (docs/plans/collections.md).

Every read and write of a collection is here; the file is tagpup.store.collections, the home's, never a library's. Each
call names its asker, a login (tagpup.core.actor.login, the routes'), and the library. **Who may do what** is asked in
ONE place, `_may` (docs/plans/shared-collections.md): the owner may do everything; a member the owner picked looks at it
('view') or adds to it too ('add'), and takes out only what they added; a collection of anyone else, of another library or
not there is NotFound alike, so an id in a URL tells nothing of someone else's. Renaming, deleting, picking members and
public links are the owner's alone. Beside it stands one read that names no asker, `shared_by_everyone`: the admin's list
of what people share, names and counts. Each member sees what their own role lets them see (`withheld`, the asker's), and a
folder item that holds nothing they may see is not shown to anyone but its owner.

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
import logging

from tagpup.core import library as core_library
from tagpup.core import paths, validation
from tagpup.core.result import NotFound, Refused
from tagpup.services import accounts, library_view, today
from tagpup.store import collections as store
from tagpup.store import db
from tagpup.store import library_view as view_store
from tagpup.store import roots as store_roots

logger = logging.getLogger(__name__)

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
ONLY_LOOK = "You may look at this collection; its owner may let you add to it"
OWNERS_ALONE = "Only the collection's owner may do that"
NOT_FAMILY = "Share with an account that has this library"
A_ROLE = "A member can view or can add"
FAVORITES_OWN = "Favorites is yours alone: make a collection to share with family"
#: What a person may do with a collection, each reaching the ones before it: look, add (and take out what they added),
#: and everything (rename, delete, members, public links): the owner's.
VIEW, ADD, OWN = store.VIEW, store.ADD, "owner"
_REACH = {VIEW: 1, ADD: 2, OWN: 3}
#: The name of a person's Favorites collection, the heart's (US spelling: owner, 2026-12-13).
FAVORITES = "Favorites"


def file_of(library):
    """The collections file of the home `library` is in: data/collections/collections.db beside the libraries."""
    return store.file_in(library.folder)


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def owner_of(owner):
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


def an_id(value):
    """Is `value` an id SQLite can hold: a whole number from 1 to 2**63 - 1 (a bool is not one)?"""
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value < 2 ** 63


def _ids(photo_ids):
    if not isinstance(photo_ids, list) or len(photo_ids) > MOST_AT_ONCE or not all(map(an_id, photo_ids)):
        raise Refused(ONE_THING)
    return list(dict.fromkeys(photo_ids))


def _may(cursor, asker, library, collection_id, need):
    """(name, owner, role) of the collection, when `asker` may do what `need` asks (VIEW, ADD or OWN): the ONE
    permission check (module doc). NotFound for anyone not its owner or a member (another library's and none alike);
    Refused, with a sentence, for a member asking more than their role."""
    found = store.access(cursor, asker, library, collection_id) if an_id(collection_id) else None
    if found is None or found[2] is None:
        raise NotFound(NO_SUCH)
    if _REACH[found[2]] < _REACH[need]:
        raise Refused(OWNERS_ALONE if need == OWN else ONLY_LOOK)
    return found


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
    """(ids in the views' order, {item: (native, photos seen under it)}, the photo items no folder item holds (in the views'
    order too: a collection open lists them, its folders as one live entry each), {id: photos.taken}) of a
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
    alone = {photo_id for kind, photo_id, _folder in items
             if kind == store.PHOTO and photo_id in photos and not within(photos[photo_id][0])}
    ordered = view_store.in_taken_order(taken)
    return ordered, folders, [photo_id for photo_id in ordered if photo_id in alone], taken


def resolved(library, items, withheld=None):
    """{collection id: (its photo ids in the views' order, {photo id: photos.taken})} of `items` ({collection id: its
    items, as tagpup.store.collections.items reads them}): the ONE resolution `photo_ids` makes, of several collections in
    one read of the library, less what `withheld` hides. It asks nobody's right to look: its caller asked first, in the
    read that gave it the items (services.albums._may: an album shows its collection to family who are not its members,
    docs/plans/albums.md, A-5)."""
    def read(conn):
        found = {}
        for collection_id, held in items.items():
            ids, _folders, _alone, taken = _resolved(conn, held)
            found[collection_id] = (ids, taken)
        return found
    return _reading(library, withheld, read) if items else {}


def files_of(library, items, withheld=None):
    """[(photo id, native path)] of one collection's photos and clips in the views' order (`items`, as
    tagpup.store.collections.items reads them), less what `withheld` hides: `resolved`'s read, with each photo's file (an
    album's Download). It asks nobody's right to look, as `resolved` does not."""
    def read(conn):
        ids = _resolved(conn, items)[0]
        held = view_store.held_rows(conn, ids)
        return [(photo_id, held[photo_id][0]) for photo_id in ids if photo_id in held]
    return _reading(library, withheld, read) if items else []


def _within(folders):
    """Is a path under any of `folders` (natives)? Their keys made once here, a path's once a question: never a key for
    each pair (a collection of 20,000 photo items and 50 folders)."""
    keys = [paths.key(folder) for folder in folders]

    def within(path):
        path_key = paths.key(path)
        return any(paths.keyed_under(path_key, folder_key) for folder_key in keys)
    return within


def _summary(conn, items, span=False):
    """(count, its first photo's id or None) of a collection, without reading its folders' photos: each folder counted
    (one under another folder item is in it already) and its first photo read alone; a photo item counted apart only when
    no folder item holds it. With `span`, also its earliest and latest photos.taken (None for none): each folder's last
    dated photo read alone too."""
    photos, folders = _photo_items(conn, items), [native for _item, native in _folder_items(conn, items) if native]
    in_folder = _within(folders)
    count, ends = 0, []
    for folder in folders:
        if not in_folder(folder):
            count += view_store.count(conn, _under(folder))
            ends += view_store.all_ids(conn, _under(folder), 1)[0]
            if span:
                ends += view_store.all_ids(conn, _under(folder), 1, view_store.TAKEN_DESC)[0]
    count += sum(1 for path, _taken in photos.values() if not in_folder(path))
    taken = {photo_id: row[1] for photo_id, row in photos.items()}
    taken.update((photo_id, row[1]) for photo_id, row in view_store.held_rows(conn, ends).items())
    first = view_store.in_taken_order(taken)[:1]
    if not span:
        return count, first[0] if first else None
    dated = [when for when in taken.values() if when]
    return count, first[0] if first else None, min(dated, default=None), max(dated, default=None)


def summaries(library, items, chosen=None, withheld=None):
    """{collection id: (count, its first photo id, its earliest photos.taken, its latest, cover)} of `items`
    ({collection id: its items, as tagpup.store.collections.items reads them}) in one read of the library, less what
    `withheld` hides, never reading every photo of a folder (_summary): `cover` is `chosen[collection id]` when the
    collection holds it for this asker, else its first photo (None for none). It asks nobody's right to look, as
    `resolved` does not (services.albums.listed asked first)."""
    chosen = chosen or {}

    def read(conn):
        found = {}
        for collection_id, held in items.items():
            count, first, low, high = _summary(conn, held, span=True)
            pick = chosen.get(collection_id)
            kept = pick is not None and _kept(conn, held, _selected(conn, [pick]))
            found[collection_id] = (count, first, low, high, pick if kept else first)
        return found
    return _reading(library, withheld, read) if items else {}


def _kept(conn, items, selected):
    """The ids of `selected` -- {photo id: (path, taken)} -- a collection holds: as a photo item, or under a folder
    item's path. Nothing counted, no cover read."""
    kept = {photo_id for kind, photo_id, _folder in items if kind == store.PHOTO}
    return {photo_id for photo_id in selected if photo_id in kept} | _in_folders(conn, items, selected)


def _in_folders(conn, items, selected):
    """The ids of `selected` a collection holds under a folder item's path: taking them out as photos leaves them in."""
    within = _within([native for _item, native in _folder_items(conn, items) if native])
    return {photo_id for photo_id, (path, _taken) in selected.items() if within(path)}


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
    the asker may not look at in this library, or not there."""
    owner, key = owner_of(owner), library.file_key

    def read(cursor):
        try:
            _may(cursor, owner, key, collection_id, VIEW)
        except NotFound:
            return None
        return store.items(cursor, [collection_id])[collection_id]
    return kept(library, store.read(file_of(library), read, nothing=None), photo_ids, withheld)


def kept(library, items, photo_ids, withheld=None):
    """The ids of `photo_ids` that `items` (one collection's, as tagpup.store.collections.items reads them) hold now, as
    `holding` asks it (_kept): one read of the library, less what `withheld` hides. It asks nobody's right to look, as
    `resolved` does not (services.albums.still_linked asked first)."""
    if not items:
        return set()
    return _reading(library, withheld, lambda conn: _kept(conn, items, _selected(conn, photo_ids)))


#: The orders a collection open is shown in: by Date Taken, oldest or newest first (the views' spellings).
ORDERS = (view_store.TAKEN, view_store.TAKEN_DESC)


def newest_of(order):
    """Whether a request's `order` asks newest first: none is oldest first (the views' TAKEN); Refused for another."""
    if order in (None, ""):
        return False
    if order not in ORDERS:
        raise Refused("order is taken (oldest first) or taken-desc (newest first).")
    return order == view_store.TAKEN_DESC


def _shown(conn, items, newest, among, cloud, withheld):
    """(ids, folders, held, the ids of `among`'s or None, the cloud or None) of a collection open, in one read: its
    photos in the order asked, those holding `among` (a cloud item's source) when given, and, `cloud` asked, the people
    and tags on its photos (services.today.cloud_of, by how many photos: {"total", "items"})."""
    ids, folders, held, taken = _resolved(conn, items)
    if newest:
        alone = set(held)
        ids = view_store.in_taken_order(taken, newest=True)
        held = [photo_id for photo_id in ids if photo_id in alone]
    matching = None
    if among is not None:
        holding = view_store.holding_member(conn, ids, among)
        matching = [photo_id for photo_id in ids if photo_id in holding]
    counted = None
    if cloud and ids:
        found, total = today.cloud_of(conn, ids, raw=True, withheld=withheld)
        counted = {"total": total, "items": found}
    return ids, folders, held, matching, counted


def opened(library, owner, collection_id, withheld=None, order=None, among=None, cloud=False):
    """{id, name, ids, total, held: the photo items among `ids` that no folder item holds, in the order of `ids` (the
    photos a collection open lists; Remove is theirs; one a folder item holds too is there through the folder), folders: [{item: as held, what remove names, folder:
    native (as held when its root is gone), name, count, missing, added_by, removable}] in the order added, role: the
    asker's ('owner', 'add' or 'view'), owner: the owner's name, removable: the ids of `held` the asker may take out,
    added_by: {photo id of `held`: the name of who added it} for those someone other than the owner added, members: how
    many (the owner's alone; 0 for a member), favorites: is it its owner's Favorites, order: as asked (`order`, ORDERS: oldest first unless taken-desc), among: the ids of `ids` holding
    `among` (a cloud item's source, as Today's narrowing names one: today.among_of) or None when none was asked, cloud:
    `cloud` asked, the people and tags on its photos ({"total", "items"}, each as Today's cloud lists them, by how many
    photos) or None}: a collection open. NotFound for one
    the asker may not look at. A folder item holding nothing the asker may see (renamed, or all withheld) is shown only
    to who added it, the owner included, but one whose root the library no longer has is shown to all, missing, so the
    owner can take it out (its path names no photo): a contributor's folder of hidden photos is not named to a viewer who owns the
    collection."""
    owner, key = owner_of(owner), library.file_key
    newest, among = newest_of(order), today.among_of(library, among)

    def read(cursor):
        name, keeper, role = _may(cursor, owner, key, collection_id, VIEW)
        return (name, keeper, role, store.items(cursor, [collection_id])[collection_id], store.adders(cursor, collection_id),
                len(store.members(cursor, collection_id)) if role == OWN else 0,
                store.named(cursor, keeper, key, FAVORITES) == collection_id)
    found = store.read(file_of(library), read, nothing=None)
    if found is None:
        raise NotFound(NO_SUCH)
    name, keeper, role, items, adders, members, favorites = found
    ids, folders, held, matching, counted = _reading(
        library, withheld, lambda conn: _shown(conn, items, newest, among, cloud, withheld))
    # The accounts are read only when a name is shown: whose it is, to a member, or an item someone else added.
    names = _names(_people(library)) if role != OWN or any(login != keeper for login in adders.values()) else {}

    def by(kind, photo_id, folder):
        """The name of who added the item, or None when its owner did."""
        login = adders.get((kind, photo_id, folder)) or keeper
        return _name_of(names, login) if login != keeper else None

    def may_remove(kind, photo_id, folder):
        return role == OWN or (role == ADD and adders.get((kind, photo_id, folder)) == owner)
    added_by = {photo_id: by(store.PHOTO, photo_id, "") for photo_id in held}
    return {"id": collection_id, "name": name, "ids": ids, "total": len(ids), "held": held, "role": role,
            "order": view_store.TAKEN_DESC if newest else view_store.TAKEN, "among": matching, "cloud": counted,
            "owner": _name_of(names, keeper) if role != OWN else None, "members": members, "favorites": favorites,
            "removable": [photo_id for photo_id in held if may_remove(store.PHOTO, photo_id, "")],
            "added_by": {photo_id: name for photo_id, name in added_by.items() if name},
            "folders": [{"item": item, "folder": native or item, "name": paths.row_name(item), "count": count,
                         "missing": not count, "added_by": by(store.FOLDER_ITEM, 0, item),
                         "removable": may_remove(store.FOLDER_ITEM, 0, item)}
                        for item, (native, count) in folders.items()
                        if count or native is None or (adders.get((store.FOLDER_ITEM, 0, item)) or keeper) == owner]}


def _people(library):
    """The home's accounts (accounts.people): none when there is no accounts file yet."""
    return accounts.people(accounts.file_in(library.folder))


#: What a person is called whose account has no name or is gone: never their login, the sign-in's identifier.
NAMELESS = "A former member"


def _names(people):
    """{login: display name} of the home's accounts, `people`."""
    return {person["login"]: person["display_name"] for person in people if person["display_name"]}


def _name_of(names, login):
    return names.get(login) or NAMELESS


def in_library(person, key):
    """Does the account (a dict of accounts.people) hold a role in the library keyed `key` (Library.file_key): not
    disabled, and the admin, who holds every one, or granted it. The one rule of who is family in a library: who a
    collection may be shared with, and who sees a published album (services.albums)."""
    return not person["disabled"] and (person["admin"] or key in person["grants"])


def _family(library, owner, people=None):
    """{login: (account id, display name)} of the accounts a collection of `owner`'s in `library` may be shared with:
    holding a role in the library (in_library), not the owner."""
    key = library.file_key
    return {person["login"]: (person["id"], person["display_name"] or NAMELESS)
            for person in (people if people is not None else _people(library))
            if person["login"] != owner and in_library(person, key)}


def listed(library, owner, holding=None, withheld=None):
    """{collections: [{id, name, count, cover: card of its first photo or null, favorites, members: how many}], shared:
    [{id, name, count, cover, owner: its owner's name, role: 'view' or 'add'}]}: the asker's own collections in this
    library, by name, and those others share with them ("Shared with me"), by name, each counted without reading every
    photo of its folders (_summary). Given `holding`, photo ids (the panel's selection, none for none), the light read
    instead: [{id, name, holding: how many of them it keeps, as photo items or under a folder item, in_folders: how many
    of those under a folder item (a photo's Remove leaves them in), favorites}], nothing counted and no cover read, and
    `shared` only those they may add to, each with `owner`, `holding` and `in_folders`. Nothing kept is none. Each own one says whether it is the asker's Favorites (`favorites`), listed first."""
    owner, key = owner_of(owner), library.file_key

    def read(cursor):
        rows = store.owned(cursor, owner, key)
        shared = store.shared_with(cursor, owner, key)
        if holding is not None:
            shared = [row for row in shared if row[3] == ADD]
        every = [row[0] for row in rows] + [row[0] for row in shared]
        return (rows, shared, store.items(cursor, every), store.named(cursor, owner, key, FAVORITES),
                store.member_counts(cursor, [row[0] for row in rows]))
    rows, shared, items, favorites, members = store.read(file_of(library), read, nothing=([], [], {}, None, {}))
    if not rows and not shared:
        return {"collections": [], "shared": []}
    rows.sort(key=lambda row: row[0] != favorites)   # Favorites first, the rest by name as read
    names = _names(_people(library)) if shared else {}
    every = [row[0] for row in rows] + [row[0] for row in shared]

    if holding is not None:
        def held(conn):
            selected = _selected(conn, holding)
            return {collection_id: {"holding": len(_kept(conn, items[collection_id], selected)),
                                    "in_folders": len(_in_folders(conn, items[collection_id], selected))}
                    for collection_id in every}
        each = _reading(library, withheld, held) if holding else {}
        none = {"holding": 0, "in_folders": 0}
        return {"collections": [{"id": collection_id, "name": name, **each.get(collection_id, none),
                                 "favorites": collection_id == favorites} for collection_id, name in rows],
                "shared": [{"id": collection_id, "name": name, **each.get(collection_id, none),
                            "owner": _name_of(names, keeper)} for collection_id, name, keeper, _role in shared]}
    each = _reading(library, withheld, lambda conn: {
        collection_id: _summary(conn, items[collection_id]) for collection_id in every})
    covers = {card["id"]: card for card in library_view.cards(
        library, [first for _count, first in each.values() if first is not None], withheld=withheld)}
    return {"collections": [{"id": collection_id, "name": name, "count": each[collection_id][0],
                             "cover": covers.get(each[collection_id][1]), "favorites": collection_id == favorites,
                             "members": members.get(collection_id, 0)}
                            for collection_id, name in rows],
            "shared": [{"id": collection_id, "name": name, "count": each[collection_id][0],
                        "cover": covers.get(each[collection_id][1]), "owner": _name_of(names, keeper), "role": role}
                       for collection_id, name, keeper, role in shared]}


def shared_by_everyone(data_folder):
    """{collections: [{id, name, library: its file key, made_by: a login, members: [{name, role}], count}], people:
    [{id, login, name}], the home's accounts}: every collection of the home, any library's, that someone other than its owner can open now: a member
    whose account holds the library (`in_library`). The admin's read (Admin, Sharing), beside `_may` and not through it: it
    names no asker, so its route is the admin's alone, and it opens nothing: names and how many photos (None: the library
    cannot be read now), never a photo, an id of one or a cover. One nobody else can open is not in it."""
    people = accounts.people(accounts.file_in(data_folder))
    account, names = {person["login"]: person for person in people}, _names(people)

    def read(cursor):
        shared = {}
        for collection_id, name, owner, key, login, role in store.every_member(cursor):
            if login in account and in_library(account[login], key):
                each = shared.setdefault(collection_id, {"id": collection_id, "name": name, "library": key,
                                                         "made_by": owner, "members": []})
                each["members"].append({"name": _name_of(names, login), "role": role})
        return list(shared.values()), store.items(cursor, list(shared))
    found, items = store.read(store.file_in(data_folder), read, nothing=([], {}))
    counts = counted(data_folder, {each["id"]: each["library"] for each in found}, items)
    return {"collections": [dict(each, count=counts[each["id"]]) for each in found],
            "people": [{"id": person["id"], "login": person["login"], "name": person["display_name"]} for person in people]}


def counted(data_folder, keys, items):
    """{collection id: how many photos it holds} of the collections `keys` ({id: its library's file key}), each library
    read once (`summaries` of `items`), nothing withheld: the admin's. None for each of a library that is gone or cannot be
    read, which costs the others nothing."""
    counts = dict.fromkeys(keys)
    for key in sorted(set(keys.values())):
        library = core_library.in_home(data_folder, key)
        if library is None:
            continue
        try:
            held = summaries(library, {each: items[each] for each in keys if keys[each] == key})
        except Exception as e:
            logger.warning("Could not count what is shared of %s: %s", key, e)
            continue
        counts.update((each, summary[0]) for each, summary in held.items())
    return counts


def members(library, owner, collection_id):
    """{members: [{person: account id or null (gone), name, role}], family: [{person, name}] the accounts it may be
    shared with, by name}: who the owner's collection is shared with, for its Share list, each named by account id and
    display name, never a login. The owner's alone (`_may` OWN)."""
    owner, key = owner_of(owner), library.file_key

    def read(cursor):
        _may(cursor, owner, key, collection_id, OWN)
        return store.members(cursor, collection_id)
    rows = store.read(file_of(library), read, nothing=None)
    if rows is None:
        raise NotFound(NO_SUCH)
    people = _people(library)
    family, names, ids = _family(library, owner, people), _names(people), {p["login"]: p["id"] for p in people}
    return {"members": [{"person": ids.get(login), "name": _name_of(names, login), "role": role} for login, role in rows],
            "family": sorted(({"person": person, "name": name} for person, name in family.values()),
                             key=lambda person: (person["name"].casefold(), person["person"]))}


def set_member(library, owner, collection_id, person, role):
    """{changed}: the account `person` (its id) made a member of the owner's collection with `role` ('view' or 'add'),
    or no longer one (None). The owner's alone; refused for an account that does not have this library (or is disabled,
    or the owner) unless it is taken off, and for the owner's Favorites, each person's own (a public link of it is still
    theirs: `favorites_alone`)."""
    owner, key = owner_of(owner), library.file_key
    if role not in (VIEW, ADD, None) or not an_id(person):
        raise Refused(A_ROLE)
    people = _people(library)
    login = next((each["login"] for each in people if each["id"] == person), None)
    family = _family(library, owner, people)

    def changed(conn):
        _may(conn, owner, key, collection_id, OWN)   # first: anyone else's id is NotFound, whoever they name
        if login is None or (role is not None and login not in family):
            raise Refused(NOT_FAMILY)
        if role is not None:
            favorites_alone(conn, owner, key, collection_id)
        now = _now()
        count = store.set_member(conn, collection_id, login, role, now)
        if count:
            store.touch(conn, collection_id, now)
        return count
    return {"changed": store.write(file_of(library), changed)}


def must_own(library, owner, collection_id):
    """The collection's name, when `owner` owns it in this library; NotFound otherwise, a member's alike: what a public
    link of it asks first (tagpup.services.share_links), before anything of it is read."""
    owner, key = owner_of(owner), library.file_key

    def read(cursor):
        found = store.access(cursor, owner, key, collection_id) if an_id(collection_id) else None
        return found[0] if found and found[2] == OWN else None
    name = store.read(file_of(library), read, nothing=None)
    if name is None:
        raise NotFound(NO_SUCH)
    return name


def favorites_id(library, owner):
    """The id of the owner's Favorites in this library, or None for none: the one rule of which collection it is (the
    store's lookup by name, as the unique index compares names)."""
    owner, key = owner_of(owner), library.file_key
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
    owner, key, wanted = owner_of(owner), library.file_key, _ids(photo_ids)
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
            count = store.add_photos(conn, kept, seen, now, owner)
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
    owner, name, key = owner_of(owner), _name(name), library.file_key

    def made(conn):
        if store.named(conn, owner, key, name) is not None:
            raise Refused(TAKEN % name)
        if store.how_many(conn, owner, key) >= MOST_COLLECTIONS:
            raise Refused(TOO_MANY % MOST_COLLECTIONS)
        return store.create(conn, owner, key, name, _now())
    return {"id": store.write(file_of(library), made), "name": name, "changed": 1}


def favorites_alone(conn, owner, key, collection_id, name=None):
    """Refused when the collection would be the owner's Favorites shown to others, with members or as an album:
    Favorites is each person's own. Asked by the writes that could make it so: a member added and every album write
    (services.albums._owned) (`name` None: is it Favorites now?), and a rename (`name`: would it be Favorites, while it
    has members or an album?). Which name is Favorites is the store's lookup, as the unique index compares names
    (NOCASE)."""
    if name is None:
        if store.named(conn, owner, key, FAVORITES) == collection_id:
            raise Refused(FAVORITES_OWN)
    elif store.same_name(conn, name, FAVORITES) and (store.members(conn, collection_id)
                                                      or store.album(conn, key, collection_id) is not None):
        raise Refused(FAVORITES_OWN)


def rename(library, owner, collection_id, name):
    """{changed}: the collection renamed, its id kept. A collection with members or an album is not renamed
    Favorites."""
    owner, name, key = owner_of(owner), _name(name), library.file_key

    def renamed(conn):
        _may(conn, owner, key, collection_id, OWN)
        other = store.named(conn, owner, key, name)
        if other is not None and other != collection_id:
            raise Refused(TAKEN % name)
        favorites_alone(conn, owner, key, collection_id, name)
        return store.rename(conn, collection_id, name, _now())
    return {"changed": store.write(file_of(library), renamed)}


def delete(library, owner, collection_id):
    """{changed}: the collection and its items deleted."""
    owner, key = owner_of(owner), library.file_key

    def deleted(conn):
        _may(conn, owner, key, collection_id, OWN)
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
    """{added, taken}: photos by id (those the library has and the asker may see; another is as one the library lacks),
    or one folder the library holds a photo the asker may see in, kept as the library holds a row; an item already kept
    is not added again. Each item records who added it; the collection's owner adding an item a member added makes it
    theirs (`taken`: an album's link shows its owner's items alone, albums.linked). The owner's, or a member's who may
    add."""
    owner, key = owner_of(owner), library.file_key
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
        theirs = _may(conn, owner, key, collection_id, ADD)[1] == owner
        now = _now()
        taken = (store.take_over(conn, collection_id, owner, folder=folder) if folder is not None else
                 store.take_over(conn, collection_id, owner, wanted)) if theirs else 0
        count = store.add_folder(conn, collection_id, folder, now, owner) if folder is not None else \
            store.add_photos(conn, collection_id, wanted, now, owner)
        if count and store.item_count(conn, collection_id) > MOST_ITEMS:
            raise Refused(FULL % MOST_ITEMS)   # the transaction rolled back: nothing added
        if count or taken:
            store.touch(conn, collection_id, now)
        return count, taken
    count, taken = store.write(file_of(library), added)
    return {"added": count, "taken": taken}


def remove(library, owner, collection_id, photo_ids=None, item=None, withheld=None):
    """{removed, stay}: photo items by id, or one folder item by its `item` (as `opened` says it), out of the collection;
    the photos themselves are not touched, and no disk is read. The owner takes out any item; a member who may add, only
    those they added (another is left, and not counted). A photo the asker may not see is left too (`withheld`, read from
    the library only then), so a count tells nothing of a hidden photo another person put there. `stay` is how many of
    the photos sent the collection holds after the write under a folder item (the checklist's untick says so), read from
    the library only when it has one; 0 for a folder item taken out."""
    owner, key = owner_of(owner), library.file_key
    if (photo_ids is None) == (item is None) or (item is not None and not isinstance(item, str)):
        raise Refused(ONE_THING)
    wanted = _ids(photo_ids) if item is None else None
    if wanted and withheld is not None:
        hidden = _reading(library, withheld, lambda conn: view_store.withheld_among(conn, wanted))
        wanted = [photo_id for photo_id in wanted if photo_id not in hidden]

    def removed(conn):
        role = _may(conn, owner, key, collection_id, ADD)[2]
        by = None if role == OWN else owner
        count = store.remove_folder(conn, collection_id, item, by) if item is not None else \
            store.remove_photos(conn, collection_id, wanted, by)
        if count:
            store.touch(conn, collection_id, _now())
        return count, store.items(conn, [collection_id])[collection_id]
    count, after = store.write(file_of(library), removed)
    folders = item is None and wanted and any(kind == store.FOLDER_ITEM for kind, _photo_id, _folder in after)
    stay = _reading(library, withheld, lambda conn: len(_in_folders(conn, after, _selected(conn, wanted)))) if folders else 0
    return {"removed": count, "stay": stay}
