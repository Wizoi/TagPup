# TagPup web UI: inventory for a design review

Read-only, from worktree `agent-aa969119c8f5e19d5` at 4e2b8407 (2026-12-06). Paths are relative to the repository root.
Line numbers are those of this commit. Nothing was run, no data read.

---

## 1. Pages

The library is the first part of every URL (`tagpup/web/libraries.py:1-15`): `/<library>/...`. A bare page request is
redirected to the startup library. One Waitress process serves two Flask apps: TagPup on port 8090, TagTuner on 8080
(`docs/ARCHITECTURE.md:229-238`). Page files are served by `tagpup/web/app.py:163-197` (`_page_routes`), never cached.

| Page | URL | File | What it is for |
|---|---|---|---|
| TagPup (desktop) | `http://localhost:8090/<library>/` | `web/tagpup/index.html` (673 lines) | Browse the library (navigator, search, library views) and Organize one folder on disk: tag, title/caption, date, rename, rotate, delete, Suggest |
| TagPup phone | `http://<host>:8090/<library>/mobile.html` (reached over Tailscale Serve, DECISIONS 2026-11-14) | `web/tagpup/mobile.html` (184 lines), files listed in `app.py:59-66` `PHONE_FILES` | Browse, filter, look at one photo large, edit tags / title / caption / Date Taken |
| TagTuner | `http://localhost:8080/<library>/` | `web/tuner/index.html` (432 lines) | Faces: Folder Matches, Identify Faces, Review People, Review Tags |
| Activity | `/activity/` on either port, loopback only | `web/activity/index.html` (112 lines), routes `tagpup/web/activity_routes.py:93-115` | Background work of every library: Now, Needs you, jobs, sync, snapshots, server, timeline, logs |

### TagPup desktop header (`web/tagpup/index.html:35-71`)
- Logo: emoji `🐶` + h1 "TagPup GUI" (gradient text, `style.css:59-67`). Window title "TagPup GUI - Folder Tagging & Metadata Editor" (`:6`); a library view retitles it "`<view>` — TagPup" (`library-view.js:168`).
- **Library pill** `#library-name` (`:40`): the open library's name on an accent-filled pill (`style.css:70-91`, radius 999px); dashed and muted when none (`.library-name-none`). Set by `membership.js:51-53`.
- **"Dog Park:"** label + library picker (`:43-48`): a hidden native `<select id="db-select">` wrapped by a custom listbox (`web/common/library-picker.js`, #909), a hidden "Change" button, and `➕` (New library dialog). The UI word is "dog park" here, "library" everywhere else.
- **Gear** `⚙️` (`:50-64`, `web/common/gear.js`, page side `web/tagpup/gear.js`): Tag editor; Settings; History...; Name faces from tags (whole library)...; Browse the whole library; Library view of this folder (disabled until a folder is open); Manage folders...; Roots...; Activity... (new tab, `/activity/`); Open in TagTuner (new tab, URL from `/api/apps`). A version line is appended under the items (`gear.js:84-100`).
- **Status** (`:66-70`): a dot + "Ready" text (`web/tagpup/status.js`) and `↶ Undo` (last bulk tag write only, `undo.js`).
- Below the header: sidebar with a two-tab switch **Library | Organize** (`:80-83`; Organize is `active` on load). The switch shows a sidebar pane only (`navigator.js:280-301`): it does not by itself close a library view.
- Favicon: none (no `<link rel=icon>`; `favicon.ico` is a recognised page path in `libraries.py:35` but no file is shipped). `web/common/icons/tagpup.ico`, `tagtuner.ico` are Windows shortcut icons for the installed `.lnk` only (`scripts/install_app.py:108-109`).

### TagPup phone (`web/tagpup/mobile.html`)
- `<meta theme-color #0f172a>`, manifest `manifest.webmanifest` (standalone, start `mobile.html`, bg `#090d16`), icon PNGs 192/512/maskable 512 (`:6-9`). Title "TagPup".
- Top bar: Back arrow (hidden at top level) + title (`:21-24`). No gear, no link to TagTuner, no `/api/apps` (`ARCHITECTURE.md:399-401`).
- Bottom tab bar (`:174-179`, `mobile-tabs.js`): **Library** (browse sections), **Photos** (grid), **Filter** (sheet over the grid), **Libraries** (list of libraries). Each tab is a history step (`mobile-screens.js`).
- Screens: browse (search box + Folders/Keywords/People/Dates sections, rows with cover thumbnails from `GET /api/library/covers`), grid (heading, count, sticky filter chips, zero-result actions), photo (stage + pull-up facts sheet with Edit), libraries.

### TagTuner (`web/tuner/index.html:35-96`)
- Logo `🎯` + "TagTuner"; title "TagTuner - Photo Metadata and Face Tuning". No library pill.
- **"DB:"** label + library select (same picker) + `➕`.
- **"Tune target:"** select: Folder Matches / Identify Faces / Review People / Review Tags (`:47-54`).
- "Show Matched Photos" switch; "Name faces from tags" button (Folder Matches only); a "N folders to review" notice button (`review.js`); gear `⚙️` (Tag editor; **Library settings**; History...; Name faces from tags...; Folders to review...; Roots...; Manage folders...; Activity...; separator; Open in TagPup).
- Index progress bar with queue summary and "Cancel queue" sits in the header (`:87-95`).
- Favicon: none.

### Activity (`web/activity/index.html`)
- Header "Activity" + in-page anchor nav: Now, Needs you, Scheduled jobs, Sync & watcher, Snapshots, Server, Recent activity, Logs; "updated" stamp (`:16-29`). Jobs, Snapshots, Server, Logs are `<details>` folds remembered in localStorage (`activity/fold.js:13`).
- No link back to TagPup or TagTuner; does not import `theme.css` (own palette, section 8). Favicon: none.

### Links between apps
TagPup gear -> TagTuner (new tab) and Activity; TagTuner gear -> TagPup and Activity; Activity -> nothing; phone -> nothing
(another library is another page: `web/common/library.js:64`). Suggest's closing line can link to TagTuner's Re-examine of a
folder (`suggestions.js:369`).

---

## 2. Modals, dialogs, popovers, sheets

All dialogs share the keyboard rule of `web/common/dialog.js` (owner 2026-11-15: Escape cancels, Tab cycles, focus returns;
`docs/plans/dialogs-keyboard.md`). A dialog is "open" when it is a `.modal-overlay.active`, a `.tag-editor`, or a TagTuner
`.modal` without `hidden` (`dialog.js:10-13`).

### Shared (web/common), opened from both desktop gears unless noted
| Dialog | Opened by | Holds | File |
|---|---|---|---|
| Tag editor | Gear > Tag editor | Tag tree, search, add root/child, rename, flag face-matching, delete, merge. Uses native `prompt()`/`confirm()`/`alert()` for add/rename/delete (`tag-editor.js:141-176, 436, 315-544`) | `web/common/tag-editor.js`, `.css` |
| Settings / Library settings | Gear > Settings (TagPup) / Library settings (TagTuner) | Groups built from `/api/settings` for that app; locked groups behind "Change..." with consequence checkboxes; a locked save reloads the page; one result via `window.alert` (`settings-dialog.js:313`) | `web/common/settings-dialog.js` |
| History | Gear > History... | The library's journal newest first; Undo rehearsed, then "Confirm undo" | `web/common/history-dialog.js` |
| Roots | Gear > Roots... | Each root, where this PC keeps it, Change location, Set root, Remove (check first, confirm once) | `web/common/roots-dialog.js` |
| Manage folders | Gear > Manage folders... | Browse to a parent, tick subfolders, queue them to index; Remove a held folder (native `window.confirm`, `folder-manager.js:280`) | `web/common/folder-manager.js` |
| New library | `➕` beside the picker | Name, optional root folder (Browse...) | `web/common/new-library.js` |
| Name faces from tags | Gear item (whole library), TagPup Organize header button (folder or whole library), TagTuner Folder Matches button | Scope step, plan with progress + Cancel, question with counts, result | `web/common/name-faces.js`; page sides `web/tagpup/name-faces.js`, `web/tuner/name-faces.js` |
| Which one? (person choice) | Typing a name that is two people's | People by name with full tag path | `web/common/person-choice.js` |
| Image zoom overlay | Click on the open photo (TagPup), on a face's photo (TagTuner), the phone's tap | The original large, preview behind, optional face box | `web/common/image-zoom.js` |
| Person faces popover | Hover/focus on a suggested person chip | Up to four face crops; not interactive | `web/common/person-faces.js` |
| Library picker listbox | Click the library button | Libraries, typeahead | `web/common/library-picker.js` |
| Gear menu | `⚙️` | See section 1 | `web/common/gear.js` |
| Batch strip | A write of >25 photos running (any process) | Operation, done/total, time left, Cancel | `web/common/batch-strip.js` |

### TagPup desktop only
| Dialog | Opened by | Holds | File |
|---|---|---|---|
| Edit Date Taken (in HTML) | `✏️` beside Date taken in Image Details | File name, `datetime-local`, Save/Cancel | `index.html:628-647`, `date-taken.js` |
| Add this folder to `<library>`? (in HTML) | Opening a folder the library does not hold; library banner's "Add them" | Path, facts, **Just look** / **Add** | `index.html:652-666`, `membership.js` |
| Where to file a new tag (placement) | Typing a tag/person the tree does not hold | Built `.modal-overlay` | `web/tagpup/tags.js:194-266` |
| Save changes? (leave prompt) | Moving off a photo / switching library with unsaved edits or waiting tag changes | Built `.unsaved-edits-modal` | `web/tagpup/edits.js:640-690` |
| Grid right-click menu | Right-click on the grid | Select all/none, Invert, Extend to here, Open in details panel, Show in File Explorer | `index.html:611-621`, `grid.js:69-195` |
| Sort by menu | "Sort by:" in the library strip | Date Taken / Title / File name / File size; Ascending / Descending | `index.html:388-405`, `sort-menu.js`, `radio-menu.js` |
| Show menu | "Show:" in the library strip | Both / Photos / Videos | `index.html:376-386`, `filter-menu.js` |
| Search filters panel | "Filters" under the search box | Tree filter chips (All of / Any of / None of pickers are built by `search.js`) | `index.html:102-111`, `search.js`, `filter-bar.js` |
| Face panel | Click a face box on the open photo | Name the face (tag first, then face) | `web/tagpup/face-boxes.js` |
| Write queue popover | Hover/click the corner status | Entries, Retry, Dismiss, "what leaving now does" | `index.html:669`, `write-queue.js` |
| Move-waits note | A move off a photo waiting for its save | "Stay here" over the photo | `move-waits.js` |
| Native confirms/alerts | Bulk delete (`bulk-edit.js:229,233`), single delete (`photo.js:878,901`), Smart Rename (`rename.js:70`), time shift (`rename.js:228`), Convert (`clip-convert.js:149`), Organize bulk tag over 200 photos (`selection.js:392`), library bulk edit always (`bulk-edit.js:66`), auto-apply (`suggestions.js:839`), many error `alert()`s | Browser `confirm()`/`alert()` | as cited |

### TagTuner only
Exclude reason picker (`tuner/index.html:345-362`), Ignore this cluster? with "Don't ask again" (`:364-386`, remembered
`tagtuner.confirmIgnoreCluster`), Create New Person Profile with similar unmatched faces (`:388-427`, `new-person.js`),
Folders to review (built, `review.js:152-181`), Re-examine (native `confirm`, `reexamine.js:150`), Review Tags rename/merge
(native `prompt`/`confirm`, `tuner/tags.js:230,264`), assign undo bar (`:243-247`).

### Phone only
Filter sheet (`mobile.html:76-96`, scrim, Order/Show selects, People/Keywords/Folders/Dates tabs, three-state rows,
"Show photos"), Edit sheet (`:135-160`, no scrim, tags, title, caption toggle, date + time, Close/Save), photo facts pull-up
(`:107-134`), edit toasts with Undo for 5 s (`:180`, `mobile-edit.js:48,68-75`).

---

## 3. Settings

### Library settings (stored in the library, journaled, undoable)
Declared once in `tagpup/core/validation.py:268-403` (`SETTING_GROUPS`, `SETTINGS`); read/written through
`tagpup.services.settings` (`described(settings, app)` filters by the app's gear, `tagpup/services/settings.py:691-713`);
served by `tagpup/web/settings_routes.py`. Nothing reads `config.ini` (DECISIONS 2026-09-25, INVARIANTS:26).

| Group (app's gear) | Setting key | Label | Locked? |
|---|---|---|---|
| The photo model (TagTuner) | `model.name`, `model.pretrained`, `model.preserve_full_frame`, `model.max_aspect_ratio`, `model.force_image_size` | Model, Weights, Keep the full frame, Widest aspect ratio, Image size | yes (consequences listed) |
| The face model (TagTuner) | `faces.model` | Face model | yes |
| ExifTool (TagTuner) | `paths.exiftool` | ExifTool program | yes |
| Library folders (TagTuner) | `library.roots`, `library.ignored` | Root folders, Ignored folders | no |
| Write audit (TagTuner) | `audit.cap_gb` | Write audit's size | no |
| Suggest (TagPup) | `candidates.tags` | Candidate words | no |
| Smart Rename (TagPup) | `renaming.format` | Rename format (`{grouping} - {index} - {caption}`) | no |

So TagPup's gear "Settings" shows only Suggest + Smart Rename; TagTuner's "Library settings" shows the rest.

### Roots (per library + per machine)
Roots dialog (both gears): the library's named roots (rows stored as `@root/...`) and this PC's map of where each is
(`machine_roots.json`); set/remove root is one journaled change (`roots-dialog.js:1-11`, DECISIONS 2026-12-03/12-04,
INVARIANTS:77). Separate from the setting `library.roots` "Root folders" (the folders sync walks), which the owner kept as a
second list (`docs/ARCHITECTURE.md:297`, `docs/plans/set-roots-for-a-library.md:3-10`). Two things called "root" in two dialogs.

### Folders the library holds
Manage folders (both gears), the Add-folder question (Organize), Folders to review (TagTuner: Include / Ignore, Ignore is a
journaled settings change).

### Per-browser preferences (localStorage, not the library)
| Key | What | File |
|---|---|---|
| `tagpup_thumbnail_size` | Small/Medium/Large thumbnails | `grid.js:54,65` |
| `tagpup.detailsPanel` | Selection Details open in a narrow window | `details-panel.js:14` |
| `tagpup.selectionTagging` | Library view's Tagging section open | `selection-panel.js:26` |
| `tagpup.filterMode` | Navigator "Tree filter" mode on | `filter-bar.js:22` |
| `tagpup.library` | Last library chosen | `common/library.js:17` |
| folder scan cache (30 min) | Organize's scan of a folder | `cache.js` |
| `tagtuner.peopleSort`, `tagtuner.peopleView`, `tagtuner.confirmIgnoreCluster` | TagTuner list order, by name/face, ignore question | `tuner/people.js:89-90`, `tuner/assign.js:307` |
| `tagpup_activity_open` | Activity folds open | `activity/fold.js:13` |
Sidebar width (resizer) and the sidebar pane choice per kind of view (`navigator.js:298-300`, in memory) are page-only.

---

## 4. Status surfaces

| Surface | Where | What it says | File |
|---|---|---|---|
| Roots banner | Top of all four pages, identical markup | "This computer does not know where this library keeps its photos." + server sentence; raised from api.js's `X-TagPup-Roots-Problem` | `web/common/roots-banner.js`; e.g. `tagpup/index.html:29-32` |
| Header status line + dot | TagPup header | ready / busy / error, transient "ready" falls back | `web/tagpup/status.js` |
| Undo button | TagPup header | Last bulk tag write of this page (carry-forward, auto-apply, Organize bulk tags); Ctrl+Z | `undo.js`, `navigation.js:135-139` |
| Write queue | Bottom-right corner, TagPup | "Saving 2 of 5...", "All changes saved", "1 failed", popover list | `write-queue.js` |
| Batch strip | TagPup and TagTuner | A batch >25 photos, any process: progress, time left, Cancel | `web/common/batch-strip.js` |
| Suggest progress + Cancel | Organize pane | "Processing: n / m" | `index.html:137-144`, `suggestions.js` |
| Index progress | Organize pane (TagPup) / header (TagTuner) | "Indexing N of M folders (name): message" | `index.html:146-151`, `suggestions.js:293-313`; `tuner/index.html:87-95`, `tuner/indexing.js` |
| Library strip | Floating header of a library view | View name, total, status/notice, sync line, Refresh view, Show, Sort by | `index.html:364-407`, `library-view.js:136-169` |
| Sync state | Library strip only | Said only when something is wrong (#670): read failed, sync running, never in step, out of step, quiet > N hours | `sync-state.js` |
| Library banner ("moves banner") | Above a library view of a folder | "N photos in this folder are not in `<library>`" + Add them / Dismiss | `index.html:442-446`, `library-banner.js` |
| Just-looking note | Organize pane | A folder the library does not hold, looked at; Add | `index.html:129-132`, `membership.js` |
| Stale badges | Library view cards | "changed on disk" / "missing"; missing photo's controls inert, `#photo-missing-note` | `stale.js`, `index.html:210` |
| Selection note | Selection Details | Why the selection cannot be edited | `index.html:512`, `selection.js:34-39` |
| Navigator queued/indexing marks | Library > Folders tab | Folders on the index queue, count filling | `navigator.js:9-15` (DECISIONS 2026-11-26) |
| Folders-to-review notice | TagTuner header | Count of folders under roots not in the library | `tuner/index.html:68`, `review.js` |
| Assign undo bar | TagTuner Identify banner | Undo of the last removal | `tuner/index.html:243-247` |
| Phone toasts | Phone, bottom | Tag added/removed with Undo (5 s) | `mobile-edit.js:48-75` |
| Phone problem lines | Every phone screen | Sentence + Try again | `mobile.html:34,46-49,60-63` |
| Activity page | `/activity/` | Now (live runs, batches with Cancel), Needs you, Scheduled jobs, Sync & watcher ("Last in step"), Snapshots, Server, Recent activity, Logs | `web/activity/*.js` |
| Version line | Bottom of both gear menus | "TagPup <version>" | `common/gear.js:84-100` |

No desktop toast component exists: the status line, the write-queue corner and native `alert()` play that role.

---

## 5. Organize vs library Folder view, feature by feature

"Organize" = the sidebar's Organize pane and a folder **scanned from disk** (`state.scannedFolder`, records keyed by path,
`folder.js`, `GET /api/folder/scan`, any depth: `tagpup/services/photos.py:170-184`). "Library Folder view" = a **library
view** of kind `folder` (`state.library`, ids from `GET /api/library/ids` + cards, `library-source.js:1-17`), opened from the
navigator's Folders tab, "Show in library", the gear, or a folder link. Both share one grid (`grid.js`, `vgrid.js`), one
photo panel (`photo.js`) and one Selection Details panel; `library-view.js:89-127` (`showChrome`/`hideChrome`) and
`quietTheFolder` (`:68-87`) switch between them.

| Feature | Organize | Library Folder view | Files |
|---|---|---|---|
| How you get there | Organize tab + folder path box / Browse... / datalist; Enter opens; "Folders to Organize" link from a library selection (#675); a queued folder with no indexed photo clicked in the navigator (DECISIONS 2026-11-26); photo path's folder link while in Organize | Library tab > Folders row; "Show in library" button in Organize's header; gear "Library view of this folder" / "Browse the whole library"; the open photo's folder link; address `?view=folder&value=..&recursive=1` | `index.html:118-127,419,57-58`; `library-moves.js:1-38`; `navigator.js:447-454`; `photo-path.js` |
| Folder tree / navigator | None: a path box and the folder's flat file list (dot = tagged, title in italic) | Navigator: Folders / Keywords / People / Dates tabs, counts, filter box, multi-select (click, Ctrl, Shift, Ctrl+A; #672), "Tree filter" mode (+ / & / -) | `folder.js:551-600`; `navigator.js`, `navigator-model.js`, `navigator-tree.js`, `filter-bar.js` |
| Sidebar file list | Yes (`#photo-list`, "N of M tagged, K to go") | Removed: "A library view has no list" (`folder.js:555`) | `folder.js:535-560` |
| Grid | Same windowed grid; header card "Folder View" + count + subtitle | Same grid; one floating header (#713): strip + header card actions, card title hidden (`.in-library-view`) | `grid.js`, `library-view.js:95-106` |
| Sort | Fixed: the server's `order` (Date Taken key, `cache.js:122-130`); no control | "Sort by": Date Taken / Title / File name / File size, Asc/Desc (#714, #3750 renamed Caption->Title) | `sort-menu.js`, `library-source.js` |
| Filter by kind | None | "Show: Both / Photos / Videos" (owner 2026-11-08) | `filter-menu.js` |
| Filter / search | "Filter files..." box: filters the file list by name (disabled in a library view, `library-view.js:97`) | Library search box (FTS words, Enter), Filters (All of / Any of / None of), "Within the sidebar's selection" | `index.html:155-158`; `search.js`, `search-model.js` |
| Selection model | Paths (`state.selectedThumbnails`, `selectedKeys`) | Photo ids or "whole source less exclusions" (`state.library.sel`) | `selected.js:1-20` |
| Selection gestures | Click, Shift-click, Ctrl-click, right-click menu, keys | Same | `grid.js`, `grid-keys.js` |
| Selection Details: navigation half | Hidden (no Folders to Organize, no jumps) | Folders to Organize (<=10 listed), People jump, Keyword jump (#781) | `index.html:516-531`, `selection-panel.js`, `tally.js` |
| Selection Details: Date Taken / range | Shown | Hidden (#675) | `index.html:533-537`, `selection.js:66-96,293-296` |
| Selection Details: people/tags in selection | Counted in the page from records; chips' x removes | Counted by the server (`POST /api/library/selection/tally`, 250 ms debounce) | `selection.js:98+`, `tally.js` |
| Selection Details: Tagging section | Always open, no toggle | Collapsible "Tagging", starts closed, remembered | `index.html:541-544`, `selection-panel.js:8-10` |
| Suggested people/tags for the selection | Shown (Suggest run + `selection-faces.js`) | Emptied (`selection.js:297-298`) | `selection-faces.js:1-5` |
| Bulk add/remove tags & people | Page-side tag-change queue: per file, chunked through `POST /api/photos/write` op `tags`; asks only over 200 photos; Ctrl+Z undoable | One synchronous `POST /api/library/bulk-edit` (<=5,000), always asks with count and time, batch strip + Cancel; not on the header Undo (History only) | `selection.js:378-470`, `pending.js`, `undo.js`; `bulk-edit.js`, `bulk-run.js`, `bulk-words.js` (DECISIONS 2026-10-11) |
| Auto-Apply AI Suggestions | Yes (Organize only) | No (`selection-panel.js:9-10`) | `index.html:595-598`, `suggestions.js:839-926` |
| Image Details: title/caption | Same panel: title + Save + wand; caption under pencil | Same | `index.html:261-280`, `caption-box.js`, `edits.js` |
| People / Keywords pills, add, carry forward (Ctrl+D) | Yes; previous = previous file in the list | Yes; previous = previous in view order, read when shown | `photo.js:477-501` |
| Date Taken (one photo) | Edit Date Taken dialog | Same | `date-taken.js` |
| Camera Time Shift (bulk date) | Yes (`⏰` panel, by camera model, minutes) | Hidden (#669) | `index.html:435,467-488`, `rename.js` |
| Smart Rename (bulk) | Yes (`🏷️ Smart Rename` panel, grouping name) | Hidden (#669); `btnApplyRename` disabled (`selection.js:308`) | `index.html:436,449-464`, `rename.js:1` |
| Smart Rename (one photo) | Box + button beside File Path | Same (refetches the card) | `index.html:238-241`, `rename-one.js` |
| Rotate / Mirror | Yes (photo; hidden for clips) | Yes | `index.html:196-200`, `photo.js:796-835` |
| Delete one photo | `🗑️ Delete` in the photo panel; Delete key | Same | `photo.js:840-983` |
| Delete selection | `🗑️` shown while something is selected; same job as a view's, by path (plan organize-deletes-the-selected-photos.md) | Always shown; by id | `index.html:425-426`, `bulk-run.js:69-76`, `bulk-edit.js:194-233` |
| Move photos to another folder | Not offered (no move UI in either) | Not offered | -- |
| Faces on the open photo | Face icon, boxes, name panel; "Detected Faces" strip + Add all; held back in Just look | Same | `face-boxes.js:146`, `photo.js:56-292` |
| Name faces from tags | Header button (this folder or whole library) + gear | Gear only (whole library); button hidden (`folder.js:201-205`, `web/tagpup/name-faces.js:3-6`) | |
| Suggest ("Start Photo Analysis") | Button in the pane, progress, Cancel; per-photo "AI Suggestions" box, Apply All, title wand | Not offered; the AI Suggestions box never shows (it reads `state.folderSuggestions`, emptied by `quietTheFolder`) | `index.html:134-144,323-342`, `suggestions.js:586-596` |
| History / undo | Header Undo + Ctrl+Z (last page bulk write); gear History | Gear History only for bulk edits; #3748 fixed the panel after a History undo in a view | `undo.js`, `history-dialog.js` |
| Clips: play, Convert, Make smaller | Yes; a clip the library has not recorded is played/converted by path (DECISIONS 2026-12-04) | Yes, by id | `media.js:1-20`, `clip-convert.js:1-20` |
| Open in the other view | "Show in library" (header) and gear "Library view of this folder" | "Folders to Organize" (selection panel) | `library-moves.js` |
| Back from a photo to the grid | "Folder View (Thumbnails)" row at the top of the file list; arrows step | "← Back to the view" button, Escape, browser Back restore scroll, selection, order (#780) | `index.html:167-169,191`; `view-left.js` |
| Works on an unindexed folder? | Yes: Add / **Just look** (edits write files only, Suggest kept in memory, face naming off; DECISIONS 2026-10-02/03 in `membership.js:12-22`) | No rows, no view; a queued folder with none opens in Organize instead | `membership.js`, `navigator.js:447-454` |
| Indexing a folder from it | Add (folder question) queues it; index progress bar in the pane; Suggest waits for it | "Add them" in the library banner opens the same question; navigator marks queued/indexing | `membership.js`, `library-banner.js`, `suggestions.js:117-313` |
| Refresh | "🔄 Refresh" (sidebar): rescans and syncs the folder (plan folder-refresh-syncs-the-folder.md) | "↻ Refresh view" in the strip; for a folder view also checks disk for new photos | `index.html:162,374`, `library-view.js:102,118` |
| Sync state | Not shown | Strip line when something is wrong (#670) | `sync-state.js` |
| Stale/missing files | Records read from the files; n/a | Cards badged, missing = read-only | `stale.js` |
| Thumbnail size | Small/Medium/Large | Same | `index.html:429-433` |
| Narrow window Details toggle | Yes (<1,100 px, #720) | Yes | `details-panel.js` |
| Keyboard | Grid keys (arrows, Home/End, PageUp/Down, Enter, Space, Shift+Space/arrows); arrows step photos; Ctrl+S save; Ctrl+D carry; Ctrl+Z undo; Delete | Same, plus Escape back to the view; Shift+arrow backward takes away in a view | `grid-keys.js:1-14`, `navigation.js:114-178`, `edits.js:103-112` |

---

## 6. Gaps and inconsistencies

**Things in one and not the other**
1. Sort, Show (photos/videos), search, and multi-row navigator exist only in a library view; Organize has a fixed Date Taken order and a filename filter (`library-view.js:89-106`, `cache.js:122-130`).
2. Smart Rename (bulk), Camera Time Shift, Suggest, Auto-Apply, the per-photo AI Suggestions box and the Organize "Name faces from tags" button are Organize-only by the owner's decision (#668, #669, 2026-10-04). Consequence: open a photo from a library view and its suggestions never show, even when a Suggest run stored some (`suggestions.js:586-596`).
3. Date Taken range in Selection Details is Organize-only (#675); navigation links (Folders to Organize, People/Keyword jump) are library-only (#781).
4. Sync state, stale badges and the "not in library" banner are library-view-only; Organize has the just-looking note and the Add question.
5. The index progress bar lives inside Organize's sidebar pane (`index.html:146-151`): with the Library pane showing, indexing is seen only as navigator marks. TagTuner puts it in the header.

**Two code paths for one action**
6. Bulk tag/people edit: Organize goes through the page's per-file tag queue (`pending.js` -> `POST /api/photos/write` op `tags`, chunked, confirm only above 200, header Undo / Ctrl+Z); a library view sends one `POST /api/library/bulk-edit` (confirm always, batch strip, Cancel, undo from History only). The server side converges (`docs/plans/one-write-path.md:17,118`; DECISIONS 2026-11-23 no durable queue), the page clients and the confirmation rules do not.
7. Back from a photo: Organize's "Folder View (Thumbnails)" list row vs a library view's "← Back to the view" + Escape (#780).
8. The move Organize -> library has two controls with two labels: header "Show in library" and gear "Library view of this folder" (`index.html:419,58`).
9. Refresh: "🔄 Refresh" (sidebar, Organize; retitled "Ask the library for this view again" in a view, `library-view.js:102`) vs "↻ Refresh view" (strip); TagTuner "🔄 Refresh List".
10. The Library | Organize switch changes the sidebar pane only (`navigator.js:280-301`): choosing Organize while a library view is open shows Organize's folder box beside a library grid; the view closes only when a folder is opened. The remembered choice is per kind of view (`choosePane`).

**Different labels for one thing**
11. The library is "Dog Park" (TagPup header, tooltips, `folder.js:31-34`), "DB:" (TagTuner), "library" (gear items, dialogs, phone "Libraries").
12. Suggest is "Start Photo Analysis" (button), "Suggest" (settings group, Cancel tooltip, status lines), "AI Suggestions" (panel), "Auto-Apply AI Suggestions".
13. Settings is "Settings" in TagPup's gear and "Library settings" in TagTuner's, each showing different groups of the same library's settings.
14. Name faces: "Name faces from tags (whole library)..." (TagPup gear) vs "Name faces from tags..." (TagTuner gear) vs "Name faces from tags" (buttons).
15. Keywords: "Keywords / Tags" (Image Details, TagTuner), "Keywords" (navigator, phone), "Tags in Selection", "Add Tags to Selection"; people: "People Tags", "People in Selection", "Suggested People".
16. Filtering: "Filters" (search panel), "Tree filter" (navigator toggle and chip strip), "Show:" (media), phone "Filter" tab; Organize's "Filter files...".
17. Grid header title "Folder View" in Organize vs the owner's "Folder view" meaning a library view by folder; the file-list row "Folder View (Thumbnails)" becomes "📂 Library view — X" (`library-view.js:166-167`).
18. Two "roots": the Roots dialog (named roots, per-machine places) and the setting "Root folders" (`library.roots`, what sync walks), kept separate by the owner (`ARCHITECTURE.md:297`).

**Other inconsistencies seen in the markup**
19. Inline styles in `index.html` and `tuner/index.html` (and `style.css:1944-2318`, `tuner/style.css:1505,2065`) use `var(--bg-card)` and `var(--text-color)`, which `theme.css` does not define (only `activity/style.css:6` defines its own `--bg-card`): those declarations fall back to inherited/initial values.
20. Confirmations mix the shared modal classes (Add folder, Date Taken, placement, leave prompt, person choice) with native `confirm()`/`alert()`/`prompt()` (deletes, Smart Rename, time shift, Convert, tag editor, Review Tags, Remove folder).
21. The phone page uses the token set (radius, type steps, `--tap`, motion: 70 uses in `mobile.css`); the desktop pages use none of the newer tokens and hard-code radii (section 8).

**Findings on record**
- Owner reviews of the library views: #668 (rename "Folder" to "Organize"), #669 (Smart Rename and time shift Organize-only), #670 (sync said only when wrong; no "Back to folder view"; Folders tab keeps only Refresh view), #671/#714 (one Sort by in the floating header), #672 (multi-select), #673 (People grouped by branch), #674 (Delete on the selection), #675 (Folders to Organize; no Date Taken in a view), #712 (switch follows "Folders to Organize"), #713 (one floating header), #720 (narrow window), #780 (Back to the view), #781 (navigation/tagging halves) -- all fixed, `docs/history/findings_closed_0501-0750.md:174-226`, `findings_closed_0751-1000.md:36-37`.
- #782/#909: library picker white block, replaced by a custom listbox (fixed).
- #3408 (fixed): back in Organize after a library view the folder's index was no longer followed (`findings_closed_3251-3500.md:162`).
- #3698/#3716/#3721 (2026-12-04): Organize showed a clip no library holds with no player / no Convert; addressed by the clip-by-path plan; #3740 (low): Convert by path allowed when the open library has no row even if another does.
- #3748 (fixed): an undo from History in a library view left the open photo's panel stale.
- #3750 (fixed): Sort by said "Caption" for the title order.
- Open findings today are all metadata/clip internals (`docs/findings.md`, rows 54-248): none is about the two views.

---

## 7. Decisions and invariants a redesign must keep

### DECISIONS.md (date | decision | why it matters for a redesign)
Line numbers are `docs/DECISIONS.md`'s. Rows citing a module or a plan instead are owner decisions recorded there (in a code
comment or `docs/plans/`), not a DECISIONS row. DECISIONS itself holds few UI rows; most UI choices are in the closed findings
(#668-#781) and the plans.
| Date | Decision | Why it matters |
|---|---|---|
| 2026-09-25 | Pages are ES modules with no build step; page tests load modules into jsdom (`:20`) | No bundler, no framework build; CSS/JS served as files |
| 2026-09-25 | A library's settings live in the library, edited from the gear; consequence groups locked behind Change... (`:23`) | Settings UI is generated from the server's declarations; keep the lock/consent flow |
| 2026-09-25 | Input rules have one owner (`validation`); output escaped by building elements from text (`:24`) | No `innerHTML` of values (INVARIANTS:34) |
| 2026-09-26 | The server answers this PC only (`:29`); 2026-11-14 the phone reaches it through Tailscale Serve (`:55`) | Phone page has no gear and no cross-app links |
| 2026-10-04 | Search on SQLite FTS5, WLPG model (`:94`) | Words on Enter, not as typed (`search.js:49-51`) |
| 2026-10-04 | Library views: several rows at once, People by branch, one sort (#668-#675, #712-#714) (`:95`) | Organize vs library split is the owner's: Organize = one folder's work (rename, time shift), library = seeing the library |
| 2026-10-11 | A library view's bulk edit is one synchronous request, cap 5,000 (`:116`) | The bulk UI waits with the batch strip; no job UI |
| 2026-10-11 | CLI forms of Name faces, settings and jobs deleted; their page forms stay (`:72`) | Gear dialogs and the Activity page are the only way to these |
| 2026-10-11 | Damaged-photo UI deleted (`:114`) | Do not reintroduce those badges |
| 2026-11-02 | Add boxes for people/keywords hidden behind a pencil (owner; `edit-toggles.js:1-8`) | Pills show; adding is the less common act |
| 2026-11-05 | One-photo Smart Rename keeps the photo's number (`rename-one.js:1-3`) | |
| 2026-11-06 / 2026-12-04 | Title and caption are two values; caption box under a pencil, opens itself when a caption exists (`:42`, `:269`; `caption-box.js:1-9`) | Keep both fields |
| 2026-11-08 | A file the Recycle Bin would not keep is deleted for good only after a warning naming it (`:49`) | Delete questions must name files |
| 2026-11-08 | Show = filter by kind (photos/videos), not size (`filter-menu.js:1-2`) | |
| 2026-11-13 | People on clips are transient; a clip is a Suggest subject, tags only (`:229-230`) | No face boxes on clips |
| 2026-11-15 | Every dialog keeps the keyboard: Escape, Tab cycle, focus back (`dialog.js:15-17`, plan dialogs-keyboard.md) | Any new dialog must register through `dialog.js` |
| 2026-11-16 | Organize's Delete is the same job as a view's, on the selected photos only (plan organize-deletes-the-selected-photos.md) | |
| 2026-11-16 | Refresh on a folder syncs it; a file found gone queues the whole sync (plan folder-refresh-syncs-the-folder.md) | |
| 2026-11-19 | Advanced filtering (+ / & / -) decided (plan advanced-filtering.md) | Tree filter semantics |
| 2026-11-23 | No durable queue of accepted writes (`:242`) | Page-side pending tag changes stay in page memory; Leave prompt guards them |
| 2026-11-23 | The phone keeps the system font; desktop keeps Outfit + Plus Jakarta Sans (`:241`) | Fonts are fixed per surface |
| 2026-11-23 | Light theme: "Stays out: dark only" (phone-redesign.md Q5, `:254`; `theme.css:3`) | A light theme is a reversal needing a new fact |
| 2026-11-26 | Queued folders show in the Folders tab; a click on one with no indexed photo opens it in Organize; Smart Rename does not wait for the index (`:250-251`) | |
| 2026-12-03 / 12-04 | Set roots of a library; a folder is told its root, not refused (`:266-270`) | Roots dialog flows |
| 2026-12-04 | A clip no library holds is played and converted by path in Organize (`:271`) | |

### Invariants (docs/INVARIANTS.md) a UI redesign touches
- A page's request goes through `web/common/api.js`; elements built from text by `dom.js`, never a value into `innerHTML` (INVARIANTS:34; `tests/frontend/database-routing.test.mjs`, `dom-output.test.mjs`).
- Never spell or compare a photo path by hand: `pathKey`/`samePath` (`web/common/paths.js`; INVARIANTS:23).
- Never convert a person's name and tag by hand: `leafOf`, `rootOf`, `samePerson`, `photoAlreadyHas` (`web/common/vocabulary.js`; INVARIANTS:24). A person goes over the wire as a node id (INVARIANTS:25).
- What may be set is checked from the rules the server publishes (`web/common/validate.js`, INVARIANTS:28).
- From CLAUDE.md: a page's `main.js` only wires and starts last; mutable state in `state.js`; calls up through `hooks.js` (`page-state.test.mjs`, `tuner-starts-last.test.mjs`).
- No real name in any tracked file (INVARIANTS:9-11): mock-ups and fixtures use fictional names.
- A missing file's controls are inert (`data-writes`/`data-deletes`, `stale.js`); a photo with tag changes waiting is read-only until written.
- A delete or bulk write asks with what will be sent (count read before the question; `bulk-edit.js:5-8`).

---

## 8. Visual language

### Tokens (`web/common/theme.css`, imported first by `tagpup/style.css:4`, `tuner/style.css:4`, `mobile.css`)
| Token | Value | Note |
|---|---|---|
| `--bg-primary` | `#090d16` | page background, manifest background |
| `--bg-secondary` | `#0f172a` | slate-900; bars, manifest theme colour |
| `--bg-tertiary` | `#1e293b` | slate-800; buttons, pills |
| `--surface-3` | `#334155` | slate-700 (phone) |
| `--border-color` | `rgba(255,255,255,0.08)` | |
| `--text-primary` / `--text-secondary` / `--text-muted` | `#f8fafc` / `#94a3b8` / `#64748b` | slate-50/400/500 |
| `--accent` / `--accent-hover` / `--accent-glow` | `#6366f1` / `#4f46e5` / `rgba(99,102,241,0.15)` | indigo-500/600: the purple |
| `--badge-unmatched` (+bg) | `#f59e0b` (amber) | |
| `--badge-matched` (+bg) | `#10b981` (emerald) | also the index progress bar |
| `--danger` | `#f87171` | |
| `--scrim` / `--on-accent` / `--photo-canvas` | `rgba(0,0,0,0.6)` / `#ffffff` / `#000000` | phone |
| `--card-shadow` | `0 4px 20px -2px rgba(0,0,0,0.4)` | |
| `--font-heading` / `--font-body` | `'Outfit'` / `'Plus Jakarta Sans'` (Google Fonts, weights 300-700, `index.html:24-26`) | phone uses system-ui (`mobile.css:31`) |
| `--radius-small` / `-card` / `-sheet` / `-pill` | 8 / 16 / 28 / 999px | used by the phone only |
| `--text-caption..display` | 0.75 / 0.875 / 1 / 1.25 / 1.75 rem; weights 400, 600 | phone only |
| `--tap`, `--tab-bar-height` | `max(44px, 2.75rem)`, 3.5rem | phone |
| `--motion-quick/standard/sheet`, `--ease-out` | 150 / 200 / 250 ms, `cubic-bezier(0.2,0,0,1)` | phone |

### Where purple / rounded / soft comes from (desktop)
- Purple: `--accent` indigo fills the library pill (`style.css:70-84`), the active Library/Organize tab (`:2501-2505`), `.btn-primary` with an indigo glow on hover (`:330-338`), focus outlines; the logo text is a white -> `#a5b4fc` (indigo-300) gradient (`:59-67`); progress bars run accent -> `#a5b4fc` (`:248`); titles in the file list are italic `#a5b4fc` (`folder.js`). `#a5b4fc` appears 12 times in desktop CSS.
- Rounded: hard-coded radii, not the tokens: 6px (43 uses), 8px (31; `.btn` `:314-324`), 4px (29), 12px (20; image/details/suggestions sections `:499`, header card `:1166`, modals `:2033`), 10px, 20px, 999px for the pill. Tag pills 6px (`:760-772`).
- Soft: translucent header `rgba(15,23,42,0.6)` with `backdrop-filter: blur(12px)` (`:30-34`), hairline white borders at 8%, glows (`box-shadow 0 0 12px rgba(99,102,241,0.4)`), `.btn:active { transform: scale(0.98) }`, a card shadow. `.btn-accent` is an amber gradient `#f59e0b -> #d97706` (`:360-367`): Start Photo Analysis, Add, Auto-Apply. Danger red `#ef4444` / `#dc2626` gradients; tag pill hover turns red with a strike-through (remove affordance, `:774-779`).
- Emoji as icons throughout (🐶 🎯 ⚙️ 🔄 🔍 🗑️ ⏰ 🏷️ 🤖 🪄 ✏️ 📂 👤+ 🚫); a few inline SVGs only for rotate/mirror (`index.html:197-199`).

### Activity page
Its own palette, not `theme.css` (`activity/style.css:1-14`): `--bg #0f1115`, `--bg-card #171a21`, `--border #2a2f3a`, `--text #e6e8ee`, `--muted #8b93a7`, `--accent #6ea8fe` (blue, not indigo), `--ok #3fb950`, `--bad #f85149`, `--busy #d29922`; font Plus Jakarta Sans falling back to Segoe UI (not loaded from Google there), 14px.

### Light theme
None. `theme.css:3`: "Dark only: there is no light theme." Owner 2026-11-23 (phone-redesign Q5): "Stays out: dark only." No `prefers-color-scheme` handling in the pages.

### Sizes
`tagpup/style.css` 3,305 lines, `tuner/style.css` 2,098, `mobile.css` 1,411, `activity/style.css` 204, plus 16 shared `web/common/*.css`.
