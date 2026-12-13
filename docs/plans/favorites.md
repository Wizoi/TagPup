# Favorites: a person hearts a photo with one tap, and finds their favorites as a collection of their own

Status: cuts 1-3 built 2026-12-13 (owner: "Sounds good, use US language for favorites"; from the UX review, #4626-#4636's report).
Cut 4 waits to be asked.
Live count: 1 collection in the home's collections file, none named Favorites (2026-12-13). A new feature over
existing data: nothing to backfill.
Domains: Views (the pages' heart, the Collections page), Data (the collections file, as stored); integration reviews
the routes.

**What it is.** A heart on a photo puts it in the person's own collection called **Favorites**, made the first time they
heart one, and takes it out again. Favorites is a collection like any other in every other way: it lists first on
Collections, opens, plays as a slideshow, and can be shared by the admin's public link. Each person's favorites are their
own (a collection's owner is a login), as Google's and Apple's are; nothing is written into a photo file (a star rating
in the file is a separate, later choice: one rating shared by the whole family).

**Words.** US spelling everywhere a person reads it: Favorites, Favorite, Unfavorite, "Added to Favorites", "Removed
from Favorites" (owner, 2026-12-13).

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Which collection is a person's Favorites in a library | `services.collections.favorites_id(library, owner, make=False)`: the owner's collection named `FAVORITES = "Favorites"` (the unique index is by name, NOCASE), made when `make` | Data | new, over the existing table: no schema change |
| Heart / unheart photos | `services.collections.favorite(library, owner, photo_ids, on)`: `add` or `remove` on that collection (existing writes) | Data | new wrapper of existing |
| Which of these photos are hearted | `services.collections.holding` (existing) on `favorites_id` | Data | existing |
| Routes | `collections_routes.py`: `GET /api/collections/favorites?ids=` (the hearted ones of `ids`), `POST /api/collections/favorite` `{ids, on}`; same `NEEDS` as add/remove | integration | new routes |
| The heart on the desktop | `web/tagpup/favorite.js`: the viewer's and the details panel's heart, a tile's heart on hover, the key F, the selection bar's Favorite; one request each, its reply drawn | Views | new module |
| The heart on the phone | `web/tagpup/mobile-photo.js` heart button, through the same `web/common/collections-calls.js` calls | Views | existing module, new button |
| Favorites first on Collections (both pages) | `services.collections.listed` sorts the Favorites collection first; the pages draw the order they are given | Data | existing, one sort key |

**Renamed or deleted.** A person who renames their Favorites collection has a plain collection by that name; the next
heart makes a new Favorites. Deleting it un-hearts everything (it says so in the delete question). No special lock.

Steady-state writer: a heart is the one writer; a photo removed from the library leaves its item as any collection's does.
One-offs: none.

Cuts:
1. Data + routes (one worker, Data domain): `favorites_id`, `favorite`, the two routes, Favorites listed first; scenario
   test: two people heart the same photo, each sees only their own; heart, unheart, heart again; rename then heart.
2. Desktop heart (Views): viewer, details panel, tile on hover, F, selection bar; Undo offered in the strip's sentence.
3. Phone heart (Views): the photo screen's heart and Library's Favorites tile opening the collection.
4. Later, asked separately: "Favorites only" on Home, slideshows and search.

**As built (2026-12-13).** As planned, with these differences. A heart finds Favorites and changes it in one write (made only when a photo is added), and the list's mark is the store's lookup by name, never a second comparison. The heart's write replies `{changed, hearted}`, `hearted`
read after the write, so a page draws the server's state, never the click's guess (a photo there through a folder item
stays hearted when taken out as a photo). Both list replies, the light read too, mark the Favorites collection
(`favorites`), so the phone's Library tile finds it by the server's rule, not by its name. The desktop's Undo is the
heart pressed again, or the panel's Unfavorite: a heart is not a journaled change, so Ctrl+Z (the journal's undo) does
not take it; the phone's toast has Undo. The zoom moved out of photo.js (photo-zoom.js) to keep it under the page
modules' thousand lines.
