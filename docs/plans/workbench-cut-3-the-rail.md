# Workbench cut 3, the rail: Settings, History and Tags are pages, an icon rail replaces the gear on every desktop page, the Light row is on the Settings page, and the gear is deleted
Status: BUILT 2026-12-08: 3a (e1eae362), 3b (22c44398), 3c (85aaa017), 3d (6b41718f), 3e (e9d2632a), 3f (1e919214)
Live count (2026-12-08, read-only, code on the trunk 60fed9a3): **6 libraries**, none named `settings`, `history`, `tags` or
`workbench` (the names the new address reserves); **2 gears** with **11** items (TagPup, `web/tagpup/index.html`) and **9**
(TagTuner, `web/faces/index.html`), which hold the same 3 dialogs written twice (`web/tagpup/gear.js`, `web/faces/gear.js`); **14
library settings** (`validation.SETTINGS`: 9 in the group the TagTuner gear shows, 2 in TagPup's, 3 of "Hidden from Today", which
the Hidden sheet owns); callers of `openSettings` / `openHistory` / `wireTagEditor`: the 2 gears only; callers of `appUrls`
(`gear.js`): the gears and `web/tagpup/suggestions.js`. Source: `workbench-first-slice.md` "After the slice", cut 3; the
mock-up's rail and Settings page (`workbench-mockups/option-1.html`, `.rail`, `.set`).
Domains: Integration and apps (the rail, the new page, its routes, the specs), Data and journal (what Settings and History
read and write, the settings declaration), People (the tag tree's page, Name faces from tags), Views (the TagPup page's
`beforeLeaving`, the Today entry); integration reviews the seams. A cut that touches a route or reads a settings reply
is reviewed by Integration and Data; the Tags cut also by People.

## What the owner can do afterwards
A column of icons at the left of TagPup, TagTuner and Status: **Browse**, **People** (TagTuner's page, in the same tab),
**Tags**, **On This Day** (until Home replaces it at On This Day's cut 8), and at its foot **Status** and **Settings**. The
gear is gone from both pages. **Settings** is a page of the library (every group of its settings, the Light row "This
browser" at its top, Roots, Manage folders, the version line); **History** and **Tags** are pages beside it. Each is an
address (`/<library>/workbench/#settings`, `#history`, `#tags`), so Back, reload and a bookmark work, and choosing
another library in the pill goes to the same page of that library. No unsaved dialog: a page with edits not saved asks
before it is left.

## Decisions this plan takes (the owner may reverse any; each is one line to change)
Accepted as written by the main session, 2026-12-08 (the owner asked for the work uninterrupted): 1-4 below, On This Day's
rail entry until cut 8's Home replaces it, Folders to review a TagTuner button. Order with Lane A: 3a after cut 1-1
(both touch `chrome.js` and `icons.svg`), 3f after 1-4.
1. **One new page serves the three**, `web/workbench/`, served by both apps alike under the library's address as Activity is
   served at `/activity/` (`activity_routes.py` is the pattern), reserved name `workbench` in `core.library.ROUTES`. Not three
   pages and not a view inside each of the two apps: the dialogs were written twice because they lived in two apps, and a
   page of TagPup's cannot be lent to TagTuner's port.
2. **Where each gear item goes** (no item is lost, none duplicated):
   Tag editor -> Tags. Settings -> Settings. History -> History (a row of the Settings page's "Elsewhere" list, and a
   link from the page). Roots and Manage folders -> buttons in Settings' Folders section, opening the dialogs as they are.
   Version line -> Settings' About. Status -> the rail's foot. Open in TagTuner / TagPup -> the rail's People / Browse.
   Today -> the rail's On This Day. Name faces from tags (whole library) -> a button in the Tags page's header (it names
   person tags). Browse the whole library and Library view of this folder -> **deleted**: the header's "Show in library"
   and the navigator's Library tab are the same two moves (inventory item 8, two controls with two labels); the worker
   of cut 3a/3f counts what each reaches before deleting and, if the navigator cannot open the whole library, says so
   instead of deleting. TagTuner's Folders to review -> a button in its own `.chrome-page` slot beside the notice it
   already has (people's work, in TagTuner).
3. **The rail is `chrome.js`'s**, built by the `wireChrome` call each `main.js` already makes: no page's `index.html` or
   `main.js` changes for it (the rail is `position: fixed`, the body takes a left margin from one token). So Lane A (Browse's
   Folders tree, which owns `web/tagpup/main.js` and `web/tagpup/index.html` this round) and cuts 3a-3e never edit the same file.
4. **Settings shows every group of the library**, not the asking app's: TagPup's gear showed 2 settings and TagTuner's 9 of
   the same library (inventory item 13). The Hidden-from-Today group stays on the Hidden sheet.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| The rail: its entries, which is current, the click that leaves | `web/common/rail.js` + `rail.css`, built inside `wireChrome`; a click goes through the page's `beforeLeaving(go, stay)` exactly as the pill's choice does (a second click while asked replaces the first; the page going ends it) | Integration | new; `chrome.js` calls it |
| Where the other app and each destination is | `rail.js` (`appUrls()` moves in from `gear.js`; `/api/apps` unchanged) | Integration | existing, moved |
| The page of Settings, History and Tags | `web/workbench/`: `index.html`, `style.css`, `main.js` (wires, starts last), `state.js`, `hooks.js`, one module a view (`settings.js`, `history.js`, `tags.js`), the view chosen by `location.hash` in `views.js` | Integration | new |
| Serving it | `tagpup/web/workbench_routes.py` (blueprint, both apps), the name in `core.library.ROUTES`, `libraries.PAGE_FILES`; its routes in both specs | Integration | new, modelled on `activity_routes.py` |
| Which settings the page shows, and the write | `services.settings.described(settings)` (the `app=` filter deleted; groups of the Today kind left out by the one rule there), `GET/POST /api/settings` unchanged but for the filter; the page checks by `web/common/validate.js` and the server's rules as the dialog does | Data | existing, one parameter removed |
| The Light row | `settings.js` calls `window.tagpupTheme.choose` (the cookie stays `theme-early.js`'s alone) | Integration | moved from `settings-dialog.js` |
| History, the rehearsal, the undo | `tagpup/services/journal.py` (`why_not`, the undo) and its routes, unchanged; the page's `history.js` is `history-dialog.js` made a view | Data | existing |
| The tag tree, its edits, its queue | `web/common/tag-editor.js` (the tree, the one-at-a-time queue, its `beforeunload`) made a view of the page; the tree is read by it, never lent by a page (`nodes` hook deleted) | People | existing, loses the overlay and two hooks |
| What leaving asks | the page's `beforeLeaving`: Browse's (`leaveForLibrary`, unchanged), the workbench's own (unsaved settings: one question with Save / Discard / Stay; tag changes still being sent and an undo under way: the browser's `beforeunload`, as today) | Views / Integration | existing + one new |
| A library just made | `library.js` (`newLibrary`) goes to `/<made>/workbench/#settings` with the welcome, and Settings' Folders section opens Manage folders at the root once (`takeNewLibraryWelcome`), as each gear did | Integration | moved |

## How it fails (the scenarios each cut lifts or adds)
- **Rapid clicks on the rail**: two clicks make one navigation (the last wins while a question is open); a click on the
  current entry does nothing; a click while a question from the pill is open replaces it.
- **Switching library mid-page**: on Settings with an edit, the pill's choice asks once (Save / Discard / Stay) and, if
  chosen, lands on that library's `#settings` with nothing of the old library's values shown; a reply to the old library's
  settings read that arrives late is dropped (the page keeps the library its address names, one read at a time); after a
  Save that is still in flight the page does not offer another.
- **The dialogs held unsaved state** (`changedValues`, locked groups opened with their consent boxes ticked, a Save in
  flight, a History undo rehearsed and awaiting "Confirm undo", tag changes queued in memory): a locked group saved still
  reloads the page (the models are rebuilt from it); the consent ticks are dropped by a reload as they were by closing the
  dialog; the rehearsal is dropped by leaving, and no undo ran; the tag queue keeps `beforeunload`, which also covers a
  rail click because it is a navigation.
- **A read that fails**: each view says what could not be read with Try again, and the rail still works; the settings
  Save stays disabled until the rules loaded.
- **An update while the page is open** (the installed copy hands over): `api.js` waits out 503; a page open across an
  install keeps its modules until reloaded; no route, reply shape or address a page reads is renamed except
  `/api/settings`' filter (an old page asking it gets the page's groups, and shows them: harmless).
- **Two tabs, two ports, two libraries**: the rail asks `/api/apps` for the other app's address of this library; a port
  the process was not told is a disabled entry with its reason; two tabs save settings one after the other: the second
  shows what the first saved on its next read, as the dialog did (the server's `stamped` rule, unchanged).
- **The phone** has no gear, no rail: untouched.
- **The Today entry** links to the TagPup page with `#today`, read by `wireToday` in `today-page.js` (not `main.js`); on
  TagTuner and Status it is that link, so a Today opened from another page works the same.

Steady-state writer: none new. Settings change through the existing journaled change; tags through the existing tag-tree routes; the theme is the
cookie. Nothing reads a photo or a folder. A photo or setting changed afterwards is kept right by the writers that exist.
One-offs: none.

## Cuts
Each at most about 1,200 added lines, one concern, the trunk whole after each, merged in this order. Every worker brief names the plan
(`Plan: docs/plans/workbench-cut-3-the-rail.md`), the live counts above, how it fails (the list above), and what is not its own. Per
the owner's faster-cut process: one reviewer per cut, lows recorded, `--fast` plus its own and affected tests, the
full suite after 3c and again at the end.

**Lane A, Browse's Folders tree, owns `web/tagpup/main.js`, `web/tagpup/index.html`, `web/tagpup/navigator*.js` and
`web/tagpup/style.css` this round. Cuts 3a-3e touch none of them. 3f touches `main.js` and `index.html` of both pages and merges
only after Lane A has merged (never in the same round).**

| Cut | Domain of the worker | What the owner sees afterwards | Files it owns | Added / deleted |
|---|---|---|---|---|
| **3a The rail** | Integration | The rail on TagPup, TagTuner and Status with the entries whose pages exist: Browse, People, On This Day, Status. The gear still there. | `web/common/rail.js`, `rail.css`, `chrome.js`, `chrome.css`, `icons.js` and the sprite `web/common/icons/icons.svg` (the symbols the rail needs), `web/common/gear.js` (`appUrls` moves out), `web/tagpup/suggestions.js` (its one import), `web/tagpup/today-page.js` (reads `#today`), `tests/frontend/scenario-using-the-rail.test.mjs`, `gear.test.mjs` (lifted), `page-shape`, `dom-contract`, `tests/owners.py` | ~550 / ~60 |
| **3b The workbench page** | Integration | `/<library>/workbench/` opens an empty page with the header, the rail and a view chosen by the hash; both servers serve it; "workbench" cannot be a library's name. | `web/workbench/` (shell, `main.js`, `state.js`, `hooks.js`, `views.js`, `style.css`), `tagpup/web/workbench_routes.py`, `tagpup/web/app.py` (the one registration), `tagpup/core/library.py` (`ROUTES`), `tagpup/web/libraries.py`, the two specs (`docs/` spec files and `tests/test_spec_accuracy.py`'s inputs), `chrome.js` (`PAGE_NAMES`), `tests/test_workbench_routes.py`, the page guards (`page-modules`, `page-state`, the starts-last guard) | ~500 / ~0 |
| **3c Settings** | Data (settings) with Integration | Settings is a page: every group, the Light row, Roots and Manage folders, About; a new library opens on it; the rail's Settings entry; the gear's Settings item goes to it. | `web/workbench/settings.js`, `settings.css`, `web/common/settings-dialog.js`/`.css` (deleted into it), `rail.js` (the Settings entry), `library.js` (`newLibrary`'s destination, the welcome), `web/tagpup/gear.js` and `web/faces/gear.js` (one line each: the item navigates), `tagpup/services/settings.py` (`described`), `tagpup/web/settings_routes.py`, `tests/test_a_librarys_settings_are_its_own.py`, `settings-dialog.test.mjs` (lifted to a scenario), `a-new-library-opens-manage-folders.test.mjs` (lifted) | ~900 / ~700 |
| **3d History** | Data | History is a page; a row in Settings' "Elsewhere" and the gear's item go to it; an undo in a folder the page left is read fresh on return. | `web/workbench/history.js`, `history.css`, `web/common/history-dialog.js`/`.css` (deleted into it), `web/tagpup/gear.js`, `web/faces/gear.js` (the `undone` hooks go), `history-dialog.test.mjs` (lifted), `web/tagpup/history-entries.js` only if it reads the dialog | ~450 / ~430 |
| **3e Tags** | People | Tags is a page, with Name faces from tags (whole library) in its header; the rail's Tags entry; the tag editor's overlay, its `nodes`/`edited` hooks and both `wireTagEditor` calls' hooks go. | `web/workbench/tags.js`, `tags.css`, `web/common/tag-editor.js`/`.css` (the overlay becomes a mount), `rail.js` (the Tags entry), `web/tagpup/name-faces.js` (`startNamingFacesInLibrary` made callable from the page, or its common part), `web/tagpup/gear.js`, `web/faces/gear.js` (the item navigates), `tag-editor-in-place.test.mjs` (lifted), `dialogs-keep-the-keys.test.mjs` | ~800 / ~350 |
| **3f The gear goes** | Integration, after Lane A has merged | No gear on either page; the rail is the one way to everything; TagTuner's Folders to review has its button. | `web/common/gear.js`, `gear.css` (deleted), `web/tagpup/gear.js` and `web/faces/gear.js` (deleted), both `index.html` (gear markup, inline `style=`s of it), both `main.js` (the import and the call, one line each), `web/faces/review.js` (the button), `tests/frontend/gear.test.mjs` (deleted), the guards that name the gear | ~100 / ~700 |

**3f, Browse the whole library: Decided (main session, 2026-12-08).** The navigator could not open the whole library (no row
or tab names it: photo_index has 2 top folders, of 60,086 and 304 photos; no library of the five holds a photo outside a
folder; the Dates tab has no row for undated photos), so the gear's Browse the whole library keeps a control: an "All
photos" row at the top of Browse's Folders tab, above the tree (not one of its rows: the filter and the cap pass it by),
wired to `library-view.js browseWholeLibrary`, highlighted while that view is shown (`navigator.js navigatorFollows`). It
shows no count: the navigator reads none of the whole library, and a sum of the tops' would be a second count of it. The
gear's Library view of this folder is deleted as planned: the folder's row in the tab is the same move.

**Each cut removes at least as many concepts as it adds**: 3a adds a rail, moves `appUrls`; 3b adds a page and a reserved name;
3c deletes a dialog, the per-app settings filter, the settings dialog's second home and the welcome's two wirings; 3d a
dialog and two `undone` hooks; 3e a dialog overlay and two hooks; 3f the gear (two markups, one module, one stylesheet, two
page files, an eleven-item and a nine-item menu).

**The guards each cut adds or lifts**: 3a, "every destination the rail names is an address that is served" (it fails on a
rail entry whose page does not exist: the owner's no-entry-before-its-page rule), and the rail scenario above. 3b, the
page's routes answer and refuse a bad name; the page is held by `page-modules`, `page-state`, `database-routing` and
`tuner-starts-last`'s rule for starts-last. 3c, a scenario "Changing a setting, switching library mid-edit"; the settings
reply is the same for either port. 3f, "no `gear` in `web/`" (a count to 0).

**DECISIONS rows**, each in the commit of its cut: 3a, THE RAIL OF DESTINATIONS, no entry before its page exists; 3c, SETTINGS
ARE ONE PAGE OF THE LIBRARY, not two views by app (reverses the 2026-09-25 gear-by-app split in part: lock and consent stay);
3f, THE GEAR IS DELETED. ARCHITECTURE.md ("Frontend") gains `rail.js` and the page in 3a-3b, and loses the gear paragraph in 3f.
