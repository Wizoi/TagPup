# Workbench cut 1: Browse's Folders tree lists every folder under the roots with its mark, one head opens any folder, and the header wears the real dog tag
Status: BUILT 2026-12-08: 1-0 (5f3bb32c), 1-1 (b5b656a2), 1-2 (ce524fb1), 1-3 (ecbc0818), 1-4 (47bcaf13)
Live count (2026-12-08, read-only, through the tagpup MCP tools, nothing named): 6 libraries. Folders the library holds:
`photo_index` 2,579 folders / 60,390 photos; `ridge-track` 2,187 photos; `youth-orchestra` 1,935 photos (the other three not counted;
this cut touches every library with roots). Folders on disk under the roots, and so how many would be "on disk only":
**not counted this session** (a walk of the share, which a plan may not start): cut 1a's dry run prints it per library
and its brief carries the number. Page code: Organize's pane is `#sidebar-pane-folder` (about 120 lines of `index.html`),
`folder.js` (698), `membership.js` (241), `library-banner.js` (137) and the Organize branches in 20 of `web/tagpup/`'s modules (61
mentions). The header's mark is `chrome.js` `mark()` drawing the symbol `mark` of `icons.svg`, a 32-unit polygon.
Domains: Views (the navigator, the grid, the page's modules), Files (every look at a folder, the share that may not
answer); integration reviews the seams (a new route, the reply a page reads, the icon route, the specs).

Parent: [workbench-first-slice.md](workbench-first-slice.md), "After the slice", cut 1. The design is locked there; this
plan names the owners and the merges.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| A folder's children as found on disk (names, own photo count by the listing's entries, never a `stat`) | `tagpup/files/shares.py` `listing` (bounded on a share: `LISTING_WAIT`, UNANSWERED); the page and routes reach it only through `services.photos.subfolders` / the new service below | Files | existing: reuse |
| The mark of one folder (`held`, `disk_only`, `indexing`, `queued`, `new_files`, `ignored`) | new `tagpup/services/folder_marks.py` `children(library, folder)`: the listing joined to the library's rows (`photos.indexed_by_folder`), the index queue (`IndexQueue.active`, the words `library_view._folders` already uses) and `settings.ignored`; one function, one vocabulary, asks the disk once per folder | Views (it answers what the navigator lists); Files reviews the looks | new |
| Which roots a tree starts from | `services.roots.listing` / `placer` (as Manage Folders reads them); a root not answering is a row marked "not answering", never an empty one | Data (roots) | existing: reuse |
| The route that lists a row's children | `GET /api/library/folder-children?path=` in `tagpup/web/tagpup_routes.py` (no path: the roots); refused 503 for a share that does not answer (`responses.folder_refused`, `SHARE_AWAY_SENTENCE`), 403 for a folder Windows will not list; in the GUI spec | Integration | new |
| The Folders tab's rows, marks and the lazy open of a branch | `web/tagpup/navigator-model.js` (rows: a `marks` table by the server's words, one place) and `navigator.js` / `navigator-tree.js` (drawn); the indexed tree stays `/api/library/navigator?section=folders`; the disk's children are merged under their parent by `paths.key` (`pathKey`), never by spelling | Views | existing, extended |
| Opening a folder: one head for any folder | `library-view.js` `openLibraryView` and its head (`#library-strip`); a folder with no photo in the library is opened as a view of its scan (`GET /api/folder/scan`, the existing read, never adds); nothing is added by opening | Views | existing; Organize's own head (`#folder-view-header`, `showScannedFolder`) goes |
| A verb that needs the index on a folder not in the library | disabled with its reason and the one "Add to library" (`membership.js` `addOpenFolder`, POST `/api/folder/add`) | Views | existing, kept (cut 2 widens the verbs) |
| Choosing a folder by path or Browse | `web/common/folder-manager.js` (the Add dialog, `/api/browse-folder`); Organize's `#folder-path-input`, Browse, datalist go | Integration (the dialog) | existing: reuse; the pane's copy deleted |
| The header's mark | `web/common/icons/tagpup-mark.png` (and `.svg` is not made: one file) drawn by `tools/make_icons.py` from the one drawing its `.ico` and the phone's PNGs use (the orange dog tag with the paw); `chrome.js` `mark()` builds `<img class="chrome-mark" src="common/icons/tagpup-mark.png" alt="">`; served by `tagpup.web.libraries.COMMON_FILES` (`("icons", "png")`, `image/png`), by both servers | Integration | existing tool and table, extended; the `mark` symbol deleted from `icons.svg` |
| The Light `--ok` | `web/common/theme.css`, `:root[data-theme="light"]` `--ok: #2F6B2C` (owner, 2026-12-07); its note in `theme.css` and `tests/test_the_pages_wear_one_theme.py`'s contrast list updated; #3931 | Integration | existing, one line |

Steady-state writer: none. Listing a folder and marking it writes no photo, row or setting. "Add to library" is the
existing `/api/folder/add` and the existing index queue; nothing here adds a folder by being looked at (the owner's rule:
opening never adds). A folder added or changed afterwards is marked by the next read of its parent.
One-offs: none. Cut 1a's dry run only counts (folders on disk, disk-only, per library) for the report; it is a read-only
`tools/` count that calls `folder_marks.children`, never its own walk, and is deleted at the merge (`folder_marks: dry run 0
left` has no meaning here: it writes nothing).

## How it fails (each is a test of a cut)
- **A share that does not answer**: a root or a child list on it comes back refused (503), the row says "The network
  share is not answering. Try again." and keeps what was drawn; it is never an empty folder and never "gone"; no more than
  one listing waits on a share at a time (`shares._look`'s window), so a tree of many rows asks it once.
- **Interrupted**: the read is a GET; a branch opened and the page left draws nothing (the reply is dropped when the row is
  no longer the one asked for, as the section's newest-answer rule is). Add to library interrupted is the existing queue's.
- **Rapid clicks**: opening, closing and opening a branch is one read in flight; a second click on a row whose children are
  being read does nothing more; a click on a row while its mark is "indexing" opens its view as it does now.
- **Two libraries holding one folder**: marks are the open library's alone (rows, queue, ignored all read from it); the
  other library is not opened. A switch with a folder open is the pill's existing question (`leaveForLibrary`).
- **A folder that disappears or appears between listing and click**: opening re-asks the scan, which refuses with the
  sentence (`folder_refused`), shown in the head's strip; the row is marked again on the next listing of its parent.
- **A very large folder (thousands of children, a root of hundreds of thousands of photos)**: children are listed from
  one `scandir`, counted from the entries alone, and drawn through the tree's existing 1,500-row cap with its "narrow it"
  sentence; no photo is stat'd and no row is read per child (one `indexed_by_folder` for the whole list, outside any loop).
- **An update while working**: the old page talks to the new server (no existing route changes); the new route is
  additive. A page loaded across a hand-over waits through `api.js`.
- **The queue moves**: `suggestions.js`'s one follower already marks the tab out of date; the disk marks come with the same
  reread of the visible branches (no clock of their own).

## Cuts (each at most ~1,200 added lines, one concern, the trunk whole; each worker briefed ONE concern, `Plan: docs/plans/workbench-cut-1-tree-lists-the-disk.md`)

| Cut | What the owner sees afterwards | Added / deleted (estimate) | Worker |
|---|---|---|---|
| **1-0 Light `--ok`** | Light green `#2F6B2C` (#3931), the contrast note and test updated. A direct edit by the main session, its own commit; no worker | ~5 / ~5 | none |
| **1-1 The dog tag in the header** | The header's mark is the picture of the orange dog tag with the paw. `make_icons.py` writes `tagpup-mark.png` (64 px, shown at 28), `COMMON_FILES` gains png, `mark()` an `<img>`, the `mark` symbol goes; Status and TagTuner keep their page's icon (one TagPup mark on every page: Decided 1) | ~220 / ~30 | worker-small, Integration |
| **1-2 The marks, server side** | Nothing visible. `folder_marks.children`, `GET /api/library/folder-children`, the specs (route in the GUI spec), the reply a page reads; scenario tests: a share that does not answer, a folder queued and one indexing, an ignored one, new files in a held one, a name differing only by case (`paths.key`), a very large listing. Dry-run count printed for the report | ~850 / 0 | worker, Views then Files review |
| **1-3 The Folders tab lists the disk** | The Folders tab starts from the roots, branches open from the disk with each row's mark and count; clicking a held folder opens its view as now, a disk-only or new-files folder opens as a view of its scan with "Add to library" in the head; the indexed tree is merged under the same rows. Frontend scenario: rapid opening, a share that does not answer, switching library with a branch open, the queue moving | ~1,000 / ~150 | worker, Views |
| **1-4 One head, the switch and Organize's pane deleted** | Any folder opens in the library view's head; the Library / Organize switch (`#sidebar-switch`, `choosePane`, `showPane`), the path pane (path input, Browse, datalist, just-looking note, `folder.js`'s second head, `showScannedFolder`'s own header) and "Folders to Organize" (`openInOrganize`, `tally.js` folders) are gone; Browse is the Add dialog's. Suggest's start and the file list in the pane are cut 2's (every verb in every folder): until it merges, they sit in the head's strip, not lost. Scenarios lifted, not restated: `scenario-switching-library-mid-folder`, `scenario-refreshing-a-folder`, `scenario-queued-folders-in-the-folders-tab`, `library-sort-and-organize-header`, `organize-*` | ~600 / ~1,500 (a deletion is never over budget) | worker, Views then integration |

Order: 1-0 and 1-1 any time (independent); 1-2, then 1-3, then 1-4. 1-3 and 1-4 are installed together (after 1-3 alone
the switch still shows an Organize that has lost its entry). After 1-4 the cut-2 plan (every verb) is written.

## Each cut removes at least what it adds
1-1 adds an image route entry and removes a placeholder symbol; 1-2 adds one service, one route, one vocabulary (the
queue words move out of `library_view._folders` into the one source, no second spelling); 1-3 replaces the tab's
queue-only disk knowledge with the listing; 1-4 removes the switch, the pane, the second head, `openInOrganize`, the
pane's path box and about 60 Organize branches in 20 modules.

## Worker brief for 1-2 (the others follow its shape)
```
Task: cut 1-2 of docs/plans/workbench-cut-1-tree-lists-the-disk.md, the marks of a folder's children, server side. Plan: docs/plans/workbench-cut-1-tree-lists-the-disk.md
Domain: Views (load .claude/agents/tagpup-owner-views-ai.md); Files reviews the looks.
Yours: tagpup/services/folder_marks.py (new), tagpup/web/tagpup_routes.py (the route), the GUI spec, tests/ for them, tests/owners.py rows.
Do: children(library, folder=None): None is the library's roots (services.roots.listing); a folder is shares.listing through
  services.photos.subfolders' door (add a counting variant there: own photos by the entries' names, never a stat, never a read of a row per child);
  join indexed_by_folder once, IndexQueue.active once (move library_view._folders' QUEUED/INDEXING words into the one source),
  settings.ignored once; marks held | disk_only | indexing | queued | new_files (own photos on disk > held directly) | ignored.
Fails: a share not answering (503, never empty, one wait), a folder Windows refuses (403), case-only names, thousands of children,
  two libraries holding one folder (only the open library's rows), the queue moving between the listing and the reply.
Sweep first: library_view._folders, folder_routes.folder_subfolders (its count_photos is recursive: do not copy it), membership.
Tests: scenarios by domain; an EXPLAIN QUERY PLAN of indexed_by_folder against the real index (read-only).
Report: the dry-run count of folders on disk, disk-only, per library; wrote N is not applicable (writes nothing).
Not yours: the page (1-3), the switch (1-4).
```

## Decided (main session, 2026-12-08; the owner asked for the work uninterrupted)
1. The mark: one TagPup dog tag on every page's header (the owner asked for "the logo like we had before"; the tab icons
   still tell the pages apart). No per-page drawing.
2. A folder holding no photo of its own: listed, dimmed, no count. Knowing whether a subtree holds a photo is a walk of
   it, which the listing never does (one `scandir` a folder).
3. Pasting a path to open a folder (cut 1-4 took Organize's path box): the Add dialog (`web/common/folder-manager.js`) has a
   path box beside Browse and an **Open** that opens the folder typed or browsed to in the head to look at it, without adding
   it -- the page's `open` (TagPup gives `folder.js` `openFolder`, the door the `?path=` address opens by; TagTuner gives none,
   so no Open). A folder that does not exist is said in the head, never an empty grid. Enter in the box lists it to add.
