# Workbench cut 2: every verb on every folder
Status: BUILT 2026-12-09: 2a (754ebd62), 2b-0 (26ce0429), 2b-1 (63e05084), 2b-1b (08649a84), 2b-2 (bae9f72c), 2b-3 (0e4973bf), 2b-4 (310c8ff8), 2c (821ad8b8)

Smart Rename, Time shift, the Date Taken range, Name faces and Suggest are offered in every folder view, a library view
included; a verb that needs the index is disabled with its reason and "Add to library"; opening never adds. Reverses
2026-10-04 #669/#675 (owner, 2026-12-06: SMART RENAME AND TIME SHIFT IN EVERY FOLDER VIEW, Smart Rename disabled with more
than one folder selected, Time shift across the selection). Outline: docs/plans/workbench-first-slice.md, "After the
slice", item 2. Follows cut 1-4 (one head, merged b85f6f92) and sits beside cut 4 (docs/plans/workbench-cut-4-one-bulk-edit-path.md).

Planned from two owner sweeps on trunk ebfa7f0c, 2026-12-08 (Views and Files, read-only).

## What the owner can do afterwards

- In a library view (a keyword, a person, a date, a held folder) select photos and Smart Rename them (one folder at a time:
  more than one folder selected disables it and says why) or Time shift them (across folders, held and loose photos
  together, one question, one change in History).
- See the selection's Date Taken range in a view, as in a folder from the disk.
- Start Suggest and Name faces from tags in a held folder opened as a view, not only from the disk.
- In a folder the library does not hold, Name faces is disabled with "Needs the folder in the library" and Add beside it;
  Smart Rename, Time shift and Suggest are on (they write to the files, or analyse without keeping). A folder the library
  holds most of is never said to be "Not in" (#4049).

## Live counts (read-only, 2026-12-08)

- Photos with no Date Taken (Time shift's and the range's odd case): photo_index 74 of 60,390; ridge-track 0 of 2,187;
  harbour_parkrun 4 of 1,309; youth-orchestra 6 of 1,935; dance_school 0; app_store 0.
- Journal: `smart rename` 33 changes across six libraries (photo_index 14), `rename after caption` 82, `time shift` 1
  (photo_index, 59 files): both verbs are used.
- Folders held by two libraries: 3 pairs of 3 (ridge-track, dance_school, app_store); photo_index none exactly.
- Folders under the roots fully / partly / not held: not counted (a walk of the shares). Cut 2a's worker prints
  `folder_marks.children` once per root, a bounded listing per folder, and puts the numbers in its report.

## Where each rule lives today (the sweeps)

- #669/#675 are enforced by the page only (`library-view.js showChrome`, `rename.js` early returns, `selection.js` range
  hidden); the server accepts paths from anywhere. Smart Rename and Time shift already handle loose photos (file-only)
  and new files in held folders (journaled, no row) through `libraries.split`, `file_changes.rename`/`write_fields` and
  `file_only`.
- "This verb in this view" is decided in 23 places in 11 page modules (`state.library`, `isJustLooking()`); which verbs a
  looked-at folder holds back is written three times (`looking.js lookingSaid`, `membership.js WRITE_CONTROLS`,
  `face-boxes.js:147`). Nothing answers it once.
- "One sequence is one folder's" (Smart Rename's numbering and ordering) is enforced by nothing: a request with two
  folders' paths is numbered as one run.
- `justLooking` is set whenever `photos_not_held > 0` (#4049), not from the Folders tab's mark (`folder_marks.children`:
  held, new_files, disk_only, ...), the vocabulary the tree already reads.

## The single owner of each rule after cut 2

| Rule | Owner |
|---|---|
| Where a write goes (journaled, file-only) | `libraries.split` (Files), unchanged |
| One Smart Rename sequence is one folder's | `photos.smart_rename` refuses a selection of more than one folder with one sentence (Files); the page disables with the same sentence, the tally's `one_folder` (photos.one_folder) |
| A view's rename order | `photos.smart_rename`: the index's `taken` then id for photos with rows, never the kept scan or mtime (#3769 stays closed); a folder from the disk keeps its scan order |
| A selection's facts (folders count, Date Taken range, cameras) | `services/selection.tally` (Views; `selection_folders.counts`' source arm gets its caller, #4046) |
| Time shift of a selection | `bulk_edit` op `shift` (Files): `selection.resolve`, the 5,000 cap, `batches.claim`, the strip, History's undo, `name_faces_routes.GUARDED` |
| Is the open folder held | the membership reply's `mark` from `folder_marks` (Views); `justLooking = mark === 'disk_only'` |
| This verb in this view: on, off with why, or Add | `web/tagpup/verbs.js` `offered(verb)` (Views), reading server words only; one `paintVerbs()` |

## How it fails (each a scenario test of the cut that owns it)

- **Interrupted part-way**: a rename stopped at the 30th of 60 (`test_a_rename_stopped_part_way`, F1; the loose part
  `test_just_look_delete_and_rename_rules`); a time shift cut off (`test_a_long_change_cut_off_is_settled_in_chunks`,
  `test_a_folders_selection_in_the_bulk_edit:138`). 2a adds the view's shift (by ids) to the chunked case.
- **Two at once**: two renames (`exclusively`, `test_service_smart_rename:81`); a shift beside a Name faces run refused
  (DECISIONS 2026-11-20, #3286: `bulk-edit` op `shift` must be GUARDED); rapid clicks on Apply (`rename.js` disables
  itself; `bulkBusy`).
- **A share that does not answer**: rename refused before anything (`folder_refused`); shift part-way, the strip's
  `stopped` sentence (`test_a_share_asleep`, `test_a_write_through_the_one_entry_point:284`).
- **Update mid-change**: a shift over 25 photos is a batch, stopped between chunks (`test_install_hands_over`); a rename is
  one request, all or none.
- **Two libraries holding one folder**: a rename in one, the other brought right by its watcher's sync and the
  PreservedFileName relink. No test today: 2a adds it to `tests/test_scenario_two_libraries_share_a_folder.py`.
- **Switching library mid-folder**: I1 `scenario-switching-library-mid-folder`; the verbs' state follows
  `state.scannedFolder` / `state.library`, never the head's text (#4051).
- **The real data's shape**: a view's selection by `{source, excluded}` of up to 5,000 (the view holds only the cards near
  the window); 74 undated photos (the range says how many are undated; a shift leaves them as they are); clips left out of
  a shift (A5) and renamed with photos.

## Cuts (each at most about 1,200 added lines, one concern; `Plan: docs/plans/workbench-cut-2-every-verb.md`)

| Cut | Domain | What | Files | Added / deleted | Order |
|---|---|---|---|---|---|
| **2a Server: the selection's facts, the rename by selection, the shift as a bulk edit** | Files with Views (tally) | `selection.tally` gains `folders` (count), `taken {min, max, undated}`, `cameras [{name, count}]` (photos only); the membership reply gains `mark` from `folder_marks`; `/api/folder/rename-photos` takes a `{selection}` as `bulk-edit` does (`selection.resolve`), `photos.smart_rename` refuses more than one folder and orders a view's photos by the index; `bulk_edit` op `shift` (`prepare`: whole non-zero minutes; GUARDED); the two-libraries rename scenario. EXPLAIN QUERY PLAN of each new read on photo_index. | `tagpup/services/selection.py`, `store/selection_folders.py`, `store/library_view.py` (the tally's statement), `services/libraries.py` (membership's mark), `services/photos.py` (`smart_rename`), `services/bulk_edit.py`, `web/tagpup_routes.py`, `web/name_faces_routes.py` (GUARDED), the GUI spec, Python scenario tests, `tests/owners.py` | ~500 / ~80 | now (server only; 4b/4c are page-side) |
| **2b Page: one table of verbs in the one head** | Views | `web/tagpup/verbs.js` (`offered`, `paintVerbs`); Smart Rename and Time shift in every view (the selection, the tally's folders and cameras; the camera list from the tally in a view); the page's time shift goes through `bulk-edit` op `shift` (the strip, History) and `/api/photos/write` op `shift` is deleted with `_shift_change`, the `_told`/`_envelope` SHIFT arms and `rename.js`'s `queuePhotoWrite` special case; the Date Taken range in a view from the tally; one state line, one Add (`#moves-banner`'s Add folded in); Suggest's button and progress move from `#folder-strip` into the head's row; `lookingSaid`, `WRITE_CONTROLS` and the 23 sites collapse into the table. | `verbs.js` (new), `library-view.js`, `folder.js`, `rename.js`, `tally.js`, `membership.js`, `looking.js`, `name-faces.js`, `suggestions.js` (the button's state only), `library-banner.js`, `index.html` (the row), `style.css`, `elements.js`, `bulk-edit.js`/`bulk-words.js` (op shift's question), `tagpup/web/tagpup_routes.py` (op shift deleted), frontend tests lifted | ~700 / ~600 | after 2a and 4c (shares `bulk-edit.js`, `selection.js`'s range with 4c) |
| **2b-4 A view's Time shift and Date Taken range** (cut from 2b-3, 2026-12-08: 2b-3 built Smart Rename in every view) | Files (server), Views (page) | Server: `bulk_edit` op `shift` takes an optional `camera`; the route narrows the resolved ids to that camera's photos, never a clip, before the batch (`tagpup.core.fields.camera_of`'s rule, one read over the index's gear; EXPLAIN QUERY PLAN), so `total` is what the question named and a clip is never counted "had no Date Taken to move" (Decided 8). Page: Time shift's row on in a view, the camera list from the tally's `cameras`, sent as `{source, excluded}` (or `{ids}`) with `camera`; the range shown in a view is the tally's `taken {min, max, undated}` (Decided 2 of cut 5's plan), `selection.js:72-91`'s own computation deleted. | `tagpup/services/bulk_edit.py`, `tagpup/web/tagpup_routes.py` (op shift's params), a store read, `web/tagpup/rename.js`, `verbs.js`, `selection.js`, `tally.js`, `bulk-edit.js`/`bulk-words.js`, the spec, their tests | ~500 / ~150 | after 2b-3 |
| **2c Suggest and Name faces in a held folder's view** | Views (People reviews Name faces) | A held folder opened as a view (kind `folder`) starts Suggest on its folder path (`/api/folder/suggest-start` unchanged) and Name faces on its folder (`folder_scope` unchanged); progress and the open photo's suggestions follow `state.library.source` as well as `state.scannedFolder`. Keyword, person and date views offer neither (Decided 1). #4053 fixed in the lift of `suggest-cancel`. Suggest's button and progress move from `#folder-strip` into the head's row (moved here from 2b, 2026-12-08: both are `suggestions.js`'s). | `suggestions.js`, `name-faces.js`, `verbs.js` (two rows), `index.html` (the row), `style.css`, their tests | ~450 / ~180 | after 2b |

Each cut removes at least what it adds: 2a the paths-only rename arm and `folder_path` in its body, #4046's dead arm gets
its caller; 2b 23 rule sites, `lookingSaid`, `WRITE_CONTROLS`, one of two Adds, `/api/photos/write` op `shift` and its page
special case, `shifting-a-folders-date-taken.test.mjs` lifted into a scenario; 2c the "a view's photo never shows its
suggestions" branch.

Findings each closes: 2a #4046, #4049 (at the source, the page's half in 2b), the Files sweep's "two meanings of loose"
(the reply names `no_row`, or one docstring owns both); 2b the Views sweep's two lows (verbs written three times; a
view's cards carry no camera); 2c #4053. Must not break: #4050, #4051, #4008/#4009/#4011, #3997/#4000, #4029, #3769.

DECISIONS rows, in the commit of their cut: 2a, SMART RENAME IS ONE FOLDER'S, REFUSED BY THE SERVER (the 2026-12-06 owner
decision made a server rule) and a one-line amendment of 2026-11-20 (the shift's refusal while naming is now
`bulk-edit` op `shift`'s); 2b, #669/#675 REVERSED (cite the owner's 2026-12-06 line).

## Decided (main session, 2026-12-08; the owner asked for the work uninterrupted)

1. **Name faces and Suggest in a keyword, person or date view: not offered.** The owner's words are "every folder view";
   Name faces' job has two scopes (a folder, the library) and a scope by ids is People's to design with no instance asking
   for it; the whole library's Name faces is on the Tags page (#4029). Conservative: nothing new in the job.
2. **The folder's file list (`#folder-files`) stays** in the strip in every folder view. The mockup has none, but no
   control the owner uses disappears without them asking.
3. **Time shift's question across folders** names the folders' count and how many photos are written to their files only,
   as the bulk edit's question does (it is the bulk edit's question).
4. **"Disabled with more than one folder"** is by the selection's folders (the tally's server count), not by the kind of
   view: a person view whose selection is all in one folder can be renamed.
5. **Time shift of a selection is a bulk edit** (Files sweep), not `/api/photos/write` by ids (Views sweep): one selection
   write path (cut 4's aim), History's undo, the lock let go between chunks. In a view the camera filter lists the
   tally's cameras.
6. **Smart Rename stays its own route** (one atomic `rename_all`, not chunked); its own `confirm()` and `BULK_LIMIT` are
   cut 5's (native confirm gives way to `dialog.js`).
7. **A folder is only looked at when its membership reply says `disk_only` and holds none of the library's photos
   under it** (`photos_held` 0; cut 2b-2, `membership.js`). The mark alone is the Folders tab's word for the folder's
   own row, which never walks it (cut 1's Decided 2): a year folder holding no photo itself above held ones is
   `disk_only` there (live 59 across the three libraries, photo_index 50). The membership reply is the one answer
   that walked it, so the page reads both fields of that one reply (Suggest's own answer is the server's `suggest_looks` in it, `libraries.suggest_how`'s rule: a held folder with a new subfolder is the library's for every other verb and Suggest still only looks there, and the head says so); `folder_marks.mark_of` keeps answering what the
   tree row says, so the two never disagree about a row.
8. **A view's Time shift by camera is narrowed by the server** (2b-4): the page of a view holds only the cards near the
   window, so it cannot filter the selection by camera itself; `bulk_edit` op `shift` takes `camera` and the route
   narrows the ids before the batch. A folder's shift keeps sending its paths filtered by its full scan.
