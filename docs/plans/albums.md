# Albums: the owner publishes a collection as an album, and family find it on an Albums page of shelves
Status: approved 2026-12-13 (owner: "Yeah go ahead" to the mockups in [albums-mockups/](albums-mockups/index.html), with
his answers below). Nothing built yet.
Hidden 2026-12-15 (owner): built (cuts 1-4) and kept, but no way in is shown until its uses are thought through; one
switch per browser, `web/common/features.js` (docs/DECISIONS.md, 2026-12-15).
Live count: 0 albums (a new kind of record); 2 collections by 2 people, 2 photo items, 0 folder items, 1 live public
link in the home (counted read-only, 2026-12-13). The user action that makes one: the owner presses Publish as album
on a collection, or on a folder's menu.
Domains: Data (the collections file, schema v4, who may see an album), Views (the Albums page, an album's page, the
editor, the phone), Integration (routes, the rail, the `/s/` link of an album). The security reviewer reviews cut 1 and
cut 4.

## What it is

An album is a published layer over one collection, never over a raw folder: the collection still decides which photos
(its photo items, and its folders live through `collections.photo_ids`), and the album adds how they are shown and who
may see them. Publishing does not copy or move a photo, and writes nothing to a photo file.

- **Title, description, cover, header.** The cover is a photo of the album shown on the Albums page; the header a photo
  shown wide on the album's page, cropped by a vertical position (0-100, dragged in the editor), in one of three styles:
  `full` (the default, owner 2026-12-13), `fade`, `color`.
- **Picked for you.** On publish, and on "Pick again", the cover and the header are suggested from the album's photos
  (below); Change picks any photo of the album, best first.
- **Features** shown on the page, each a switch: Slideshow, People, Download, all **on** by default (Download on:
  owner 2026-12-13). Stories joins them when voice stories are built (docs/plans queue: voice stories); until then the
  switch is not shown (live count 0: no story exists).
- **Shelves.** A library's named shelves (Trips, Holidays...), each in an order; an album sits on any number, and on
  none (then it shows under "More albums"). Shelves are not folders and not tags.
- **Visibility.** `family`: everyone with a role in this library, signed in (or this PC). `unlisted`: also anyone holding
  the album's link. `passcode`: the link asks a passcode first. Never public, never listed, never searchable.
- **Draft or published.** Save draft keeps it to the owner (a Drafts shelf only they see); Publish shows it to family.
  Unpublish takes it back to a draft and revokes its link.
- **Live.** An album whose collection holds a folder shows what the folder holds now, to family and to a link alike
  (owner 2026-12-13: albums stay live, unlike a collection's frozen public link). A photo newly carrying the hidden tag
  drops at once, for everyone.

## Owner's answers (2026-12-13)

- Albums are a layer over collections, never raw folders; Publish as album from a collection or a folder's menu (the
  folder's makes a collection of that one folder, named after it).
- Rail: an Albums entry. Phone: Albums is the first tab (Albums, Today, Recent, Library, Collections); Account leaves the
  bar for the person's picture at the top of the Albums page (he accepted undoing the bottom Account tab).
- A link viewer sees only that album.
- Full header by default; Download on by default.

### Decided by the main session (each can be flipped)

- **A-1, who publishes.** The collection's owner, when they are the library's admin. A contributor or viewer sees
  "Ask the admin to publish this" (as public links, decision 1 of public-share-links.md). *To flip:* one check in
  `albums._may_publish`.
- **A-2, people's names stay in the family.** The People strip and any person's name are shown to signed-in family
  only; a link visitor (unlisted or passcode) sees no People strip and no names, whatever the switch says. This library
  is photographs of real people, many of them minors. *To flip:* the one place the link's reply is built.
- **A-3, Download.** Family get the original files, as their role already lets them open them; a link visitor gets the
  stripped picture (2048 px, no metadata: share_links' `public_copy`), never an original, as every public link.
  "Download all" is a ZIP made as it is sent, one at a time per person.
- **A-4, one album a collection.** An album is keyed by its collection's id; a second Publish edits the first.
- **A-5, family visibility does not open the collection.** A family member sees the album's page, not the collection
  (which stays private or shared as it is); "Open collection" is the owner's.

## Where each piece lives

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| Which photos an album holds | `collections.photo_ids` (the album asks it with the asker's role) | Views | existing, reused |
| An album's settings, shelves, drafts | `store.collections` schema v4: `albums (collection_id PK, title, description, cover_id, header_id, header_y, header_style, visibility, slideshow, people, download, published_at, changed, link_share_id)`, `shelves (id, library, name, position)`, `album_shelves (collection_id, shelf_id, position)` | Data | new tables, one upgrade |
| Who may see or change an album | `services.albums._may(asker, library, collection_id, need)`: the owner for every change, when the session may act as the admin (handed in by the route, the door's one source); to unpublish, any admin; for VIEW, published (whatever its visibility: unlisted and passcode only add a link) and the asker holds a role in the library; NotFound otherwise (another's draft tells nothing) | Data | new, beside `collections._may` |
| Publish, edit, unpublish, shelves | `tagpup/services/albums.py` (calls `collections` for the collection, `share_links` for the link) | Data | new service |
| The Albums page's list | `albums.listed(asker, library)`: shelves in order, each album's title, dates, count, cover, visibility (owner only), live mark; the owner's drafts | Views | new |
| One album's page | `albums.opened(asker, library, id)`: settings, photo ids by Date Taken day (newest day last, as an event reads), people (family only), counts | Views | new |
| Picked for you | `albums.suggest(library, photo_ids)`: a score per photo from faces (count and size of faces the detector is sure of, not excluded), sharpness and light (read from the photo's grid thumbnail, the thumbnail cache's), and how near its photo vector is to a fixed "smiling people" prompt through the Suggest model's turn (`tagpup.runtime.begin`; the prompt's vector made once per model and kept beside the collections file); the header adds "wide" (width / height ≥ 1.4). Best first, at most 200 photos scored (a sample spread over the days) | Views | new; uses existing thumbnails, faces, vectors |
| The album's link | `share_links` gains a `live` link: `shares.live = 1` resolves items through `collections.photo_ids` at each answer instead of `share_items`; one live link an album, made at publish when visibility is not `family`, revoked at unpublish or when visibility goes back to `family`; passcode as today | Data, Integration | existing, one column and one branch |
| Routes | `tagpup/web/album_routes.py`: `GET /api/albums`, `GET /api/albums/one?id=`, `POST /api/albums/publish`, `/edit`, `/unpublish`, `/shelves`, `GET /api/albums/suggest?id=&for=cover|header`, `GET /api/albums/download?id=` (family); classified in `auth.NEEDS` | Integration | new |
| The link's page | `web/share/` (the existing viewer) gains the album's header, description and feature buttons when the link is an album's | Integration | existing |
| The pages | `web/tagpup/albums-page.js` (Albums), `web/tagpup/album-page.js` (an album), `web/tagpup/album-editor.js` (editor, crop, Change dialog), the rail's `albums` entry (`web/common/rail.js`), the phone's `web/tagpup/mobile-albums.js` and tab | Views | new modules |

Steady-state writer: an album holds no photo list, so a photo added to a folder of its collection, deleted, or hidden
is right at the next read with no command run; the cover or header photo deleted or hidden falls back to the first
suggested photo at read time (never written). One-offs: none.

## How it fails (for each brief)

- Two tabs publish one collection at once: one album (the primary key), the second an edit.
- The cover or header photo leaves the album (removed, deleted, hidden): the page shows the top suggestion; the editor
  says "Picked again: the cover you chose is no longer in the album".
- The collection is deleted: its album, shelves rows and link go in the same write (`store.delete`).
- A family member whose role is taken away while the page is open: 403 (the door's) or 404 at the next request, the body
  of an album not there; neither tells anything.
- Switching library on the Albums page: the page shows the library now chosen's albums.
- A link visitor asks for a photo not in the album, another album's, or by id: 404 (the `/s/` rules hold).
- An album of thousands of photos: the page loads days in pages as the grid does; Suggest scores at most 200.
- The Suggest model busy or absent (no GPU, Suggest running): the pick goes without the smile score and says nothing.

## Cuts

1. **Data and routes** (Data, Integration): schema v4, `services/albums.py` (publish, edit, unpublish, shelves,
   listed, opened, `_may`), the routes, scenario tests (owner publishes, family sees, a viewer sees the hidden tag
   withheld, a draft is the owner's alone, deleting the collection takes the album). Security review. Suggest is cut 3.
2. **Desktop pages** (Views): the rail entry, the Albums page, an album's page in three header styles with slideshow,
   people and Download, Publish as album on a collection's menu and a folder's menu, the editor without the auto-pick
   (cover and header chosen by Change from the album's photos, crop by drag, live preview).
3. **Picked for you** (Views): `albums.suggest`, its prompt vector, Change ordered best first with Suggested marks,
   Pick again.
4. **Phone and links** (Views, Integration): Albums first on the phone's bar, Account to the picture at the top, the
   album page and the editor sheet; the live link of an unlisted or passcode album through `/s/`, with the album's
   header, and Download all of stripped pictures. Security review.
