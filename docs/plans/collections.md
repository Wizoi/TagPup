# Collections

Status: done (2026-12-12). Cut 1 and cut 2 merged; cut 3 (the phone's tab and add sheet, a folder's Actions menu) built.

Owner's request (2026-12-12): each person keeps collections of photos, folders and videos they mark, names them, and
reaches them from a Collections button on the left rail, viewing the items together, also as a slideshow. Later
actions (sharing first: docs/plans/public-share-links.md) hang off a collection.

Mockups: the "Collections" canvas (desktop list and one collection opened; the inspector's Collections section in
Browse; the phone's Collections tab and add sheet).

Live count: 0 (a new kind of record). The user action that makes one: a signed-in person marks a photo and names a
collection. Every person with a login has a use for it (the accounts file names them).

## Owner's answers (2026-12-12)

- A collection holds items from one library only.
- On this PC the owner is signed in: "it makes things easier". At the local door the request acts as the home's admin
  account.
- Collections are personal and private, even from the admin. A viewer may make them.
- A folder in a collection is live: it shows what the folder holds now.

## Model

Home-level file `data/collections/collections.db`, opened through `tagpup.store.db`, never inside a library (a
collection belongs to a person, and a library is shared).

- `collections (id INTEGER PRIMARY KEY, owner TEXT, library TEXT, name TEXT, created, changed)`. `id` is stable: a
  rename keeps it. A later share link names a collection by a random token of its own, never the id (ids count up
  across the home). `library` is the library's file name, keyed as the usage file
  keys it. `owner` is the login.
- `items (collection_id, kind TEXT CHECK (kind IN ('photo','folder')), photo_id INTEGER, folder TEXT, added,
  position)`. Photos are held by id; folders as the library holds a row (`store_roots.to_row`: `@root/rel`, the native
  path only outside every root), so a root's new first place keeps them, and removed by that form (`item`), never a
  path the door vets. A video is a photo row of the library, so it is a photo item.
- One service, `tagpup.services.collections`, owns every read and write. `photo_ids(collection)` is the ONE place that
  resolves a collection to photos. It keeps photo items the library still has, expands folders live through the
  library's own folder query, and withholds what the asker may not see (the Private tag rule the views already use).
  Every page, the slideshow and a later share go through it.
- Room for a later `shares` table keyed by `collection_id` (deleting a collection revokes its shares). Do not create
  it now. Keep a disabled "Share" slot in the collection's menu.

## This PC signed in as the owner

At the local loopback door only, `tagpup.core.actor` acts as the home's admin account (the one admin in
`data/accounts/accounts.db`; with none, it stays as today). This is one rule in `tagpup/web/app.py`, where the actor
is set per request. `/api/me` keeps `this_pc: true`, so Account and Sign out do not show and do not 404. The rule
never applies at the remote or public doors. It gets a security review.

What it changes:
- History, usage events and "last changed by" name the owner instead of no one.
- This PC's collections are the owner's.
- Usage still never counts this PC (the usage recorder keeps refusing the local door, not "no actor").

## Pages

- The rail: Collections, under Browse, for anyone signed in (and this PC).
- `#collections`: the person's collections in the current library, each with a cover, a count and a menu (Rename,
  Delete, Share disabled). Opening one shows its photos in the grid, with Slideshow (`web/common/slideshow.js`,
  `open(ids, startAt)`), Remove from collection, and folders shown as folder tiles that open the live folder.
- Adding: the inspector in Browse gets a Collections section (the collections holding this photo, and "Add to..." with
  "New collection"). A selection adds all at once. A folder's menu gets "Add this folder to a collection".
- Phone: a Collections tab (the phone has Today, Library, Photos, Filter) and an add sheet from a photo.

## Cuts

1. **This PC as the owner**: the actor rule, its tests at all three doors, the security review. (~200 lines)
2. **Collections, see and keep**: the store, the service with `photo_ids`, the routes (each a person's own, by
   `owner = actor.login()`, 404 for another person's id), the rail entry and the `#collections` page with the
   slideshow, and adding a selection from the inspector and a folder from its menu. (~1,000 lines)
3. **Phone**: the Collections tab, the add sheet, and counting through `web/common/usage.js`; and "Add this folder to a
   collection" in a folder's Actions menu (desktop), which `/api/collections/add` `{id, folder}` takes already.

How it fails, for each cut's brief:
- Two tabs add the same photo at once: one item (a unique key).
- A photo deleted or moved out of the library: it drops out of `photo_ids`, and its item is not shown.
- A folder renamed: the item follows through the rename the way the library's other folder references do, or shows
  as missing with Remove. Find which before building.
- Switching library mid-collection: the page shows the collections of the library you are now in.
- Another person's collection id in a URL: 404, the same as one that does not exist.
