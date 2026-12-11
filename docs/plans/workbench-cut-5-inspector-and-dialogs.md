# Workbench cut 5: Date Taken is edited in the photo's details, and every question is TagPup's own dialog
Status: BUILT 2026-12-09: 5a (e706a06b), 5b-1 (26a5f74d), 5b-2a (7b9fa993), 5b-2b (6cad2256), 5b-2c (319cd2c8), 5b-2d (26ce9ffd), 5c (0a1b82f6), 5d-1 (7961c76d), 5d-2 (4337b6e3), 5d-3 (d64265e4), 5d-4..6 (c0d9d40b, 1b446f72, 35ed0db4), 5d-7 (d5c4db7e)

Live count (2026-12-08, read-only, Views owner's sweep): undated photos 74 of 60,390 (photo_index), 6 of 1,935 and 4 of
1,309 in two small libraries, 0 in the others (84). Native calls in web/*.js: 114 (84 `alert(`, 25 `confirm(`,
5 `prompt(`): tuner 57, tagpup 40 (the phone's one among them), common 16, workbench 1. The Date Taken dialog has one
entry point (`#btn-edit-date-taken`, the open photo's Image Details card).
Domains: Views (the card, the TagPup page's questions), Integration (`web/common/dialog.js`, the shared modules, the
tuner's questions); People reviews the tuner's naming questions. Outline: docs/plans/workbench-first-slice.md, item 5.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| A photo's Date Taken written | `edits.js writeDetailEdits` -> `postOrSendAgain` -> POST `/api/photos/write` op `set` | Views (page), Files (route) | existing: the Save's path takes `date_taken` beside title and caption |
| Whether a typed date is a change (typed against kept; empty = no change) | `web/common/photo-write.js` (e.g. `dateTakenChange(record, typed)`) | Views | new; the phone's copy (`mobile-edit.js:202-212`) and the desktop's (`format.js exifDateToIso` use in `date-taken.js:57`) deleted |
| An edit not yet saved (leave the photo, the folder, the library) | `edits.js hasUnsavedEdits` / `leavePhotoThen` | Views | existing: the date joins it |
| A question asked of the owner (choices, a primary, a cancel; a Promise) | `web/common/dialog.js askOwner({title, text, choices, primary, cancel})` | Integration | new there, lifted from `edits.js:834 askChoice`, with `person-choice.js`'s one-at-a-time rule; `askChoice` deleted |
| A sentence said (the alert) and a name typed (the prompt) | `dialog.js tellOwner(text)`, `askName(title, initial)` | Integration | new (the tuner's naming modal, assign.js ~600-634, is the model) |
| The bulk limit on the page | `selected.js overBulkLimit` | Views | existing; `rename.js:64`'s own copy deleted |
| A bulk question's sentence | `bulk-words.js` (describe* / confirmSentence) | Views | existing |
| No native question in web/ | `tests/frontend/no-native-dialogs.test.mjs`: a count per file that only goes down (the shape of `database-routing.test.mjs` and `test_no_colour_or_corner_outside_the_theme.py`) | Integration | new |

Steady-state writer: a photo's Date Taken changed afterwards is written by the one Save of its card (`writeDetailEdits`),
on the phone by its one Save; a folder's or a selection's by the bulk edit's op `shift`. No command, no one-off.

## Decided (main session, 2026-12-08; the owner asked for the work uninterrupted)

1. **An undated photo's Date Taken field starts empty** (the phone's rule), never "now" (`date-taken.js:26` today). In a
   card with one Save, a field filled with "now" is a change, and saving a title would write today's date into the file
   (84 undated photos). Empty is "no change"; a date typed is written.
2. **Nothing replaces the dialog for a selection**: a selection's or a folder's dates move by Time shift, the bulk edit's
   one question; the Date Taken range shown for a selection is the tally's (the server's), never computed from the cards
   the page holds (2b-3's `range` row: `selection.js:72-91` reads `state.folderPhotos`, a partial window in a view).
3. **The guard counts `confirm(`, `prompt(` and `alert(`**; cut 5 takes `confirm` and `prompt` to zero and the TagPup
   page's `alert`s with them; the tuner's and the shared modules' `alert`s go down cut by cut after, never up.
4. **Left native on purpose**: the five `beforeunload` handlers (`event.returnValue`, the browser's own prompt: it cannot
   be a page's dialog). `pagehide` asks nothing.
5. **A question that used to block now waits on a Promise**: each site that acted after `if (!confirm(..)) return` holds
   its control while the dialog is open and re-reads what it acts on after the answer: `photo.js deleteActivePhoto`
   (held through `dialog.js holdWhileAsked`, as the bulk edit is since 5b-2a replaced `state.bulk.asking`; `state.deleting`
   is set only once the answer is yes, so the bulk controls do not say "A photo is being deleted" while nothing is sent;
   the scrim, `navigation.js`'s `dialogOpen()` and `edits.js`'s Ctrl+S check keep a write from starting under the
   question), `clip-convert.js:144` (held by its own `state.clipConvert.live` entry from the click; after the yes it
   converts the clip asked about whatever is shown, its stamp sent with the write so a clip changed under the question is
   refused by the server; main session, 2026-12-09), `job-line.js:143` (cancel disabled before asking), `grid.js:323` (keeps its re-read).

## Cuts (in order; each one concern, one worker, under 1,200 lines)

- **5a, Date Taken in the Image Details card** (Views). The `#detail-date-taken` span and pencil become a
  `datetime-local` input (`data-writes="date"`, so `stale.js` still inerts it for a clip or a missing file), written by
  the one Save (`writeDetailEdits` gains `date_taken`, captured at the click as title is), joining `hasUnsavedEdits`, kept
  through `showPhoto` while typed as `state.titleShown` is. The shared rule in `photo-write.js`; the phone imports it.
  Deleted: `date-taken.js`, the modal (`index.html:609-628`), its seven `elements.js` exports, `main.js`'s wiring, the
  phone's copies. Files: `index.html`, `date-taken.js`, `elements.js`, `edits.js`, `photo.js`, `format.js`, `main.js`,
  `web/common/photo-write.js`, `mobile-edit.js`, `style.css`, the nine test files naming `btn-edit-date-taken`,
  `owners.py`. Fails: a second Enter or click; switching photo or library with a date typed; a share asleep (503, sent
  again); a bulk shift out while the save waits (refused 409, re-sent naming its base date, refused again: #3425, V33);
  an undated photo saved with only a title typed (no date written). Runs beside 2b-3 (no file in common but
  `index.html`/`main.js`/`elements.js`, merged by hand).
- **5b-1, the mechanism** (Integration; split from 5b 2026-12-08 so it runs beside cut 2b-3): `askOwner`, `tellOwner`, `askName` (named so, not `ask`/`say`, which seven page modules spell for their own),
  dialog.css, `askChoice` deleted from `edits.js` (its callers import `askOwner`), the harness's `answerDialogs(ctx, answer)`,
  the guard landing with today's counts (it only goes down). No call site converted but `askChoice`'s.
- **5b-2, the TagPup page's questions** (Views; after 2b-3 and 5b-1): the stubs of the test files reached replaced by
  `answerDialogs`; the TagPup page's 9 `confirm`s (`bulk-edit.js:70,267,271`, `clip-convert.js:149`, `folder.js:39` through `chrome.js`'s async leave,
  `photo.js:883,906`, `rename.js:69`, `suggestions.js:820`) and Decided 5's re-entrancy holds; `rename.js:64` ->
  `overBulkLimit`, its sentence from `bulk-words.js`. After 2b-3 (both touch `rename.js`). The stub count decides a split
  before briefing (count the test files first).
  Split (main session, 2026-12-09; 25 test files stub `confirm`): **5b-2a** `bulk-edit.js:71,273,277` and `rename.js:64,69`
  (+ #4166, the camera kept across a folder->view switch, same file), the holds through `holdWhileAsked` (cut 5c);
  **5b-2b** `clip-convert.js:149`, `folder.js:39` (chrome.js's async leave, #4139), `photo.js:886,909`, `suggestions.js:821`,
  after 2c (both touch `suggestions.js`).
  5b-2a reached 19 test files with the bulk edit alone, so Smart Rename's question is **5b-2c** (main session,
  2026-12-09): `rename.js:69` -> the yes/no question and the folder arm's limit -> `overBulkLimit` + `tellOwner`, its
  sentence `renameQuestion(said)` in `bulk-words.js`, Apply held through `holdWhileAsked`; and the yes/no form of
  `askOwner`, written twice by then (`tuner/shared.js askYes`, `bulk-edit.js askedYes`), moved once into `dialog.js`.
  After 5b-2a; beside 5b-2b if their test files do not meet.
  5b-2b reached about 22 test files, so Convert and Apply All are **5b-2d** (main session, 2026-12-09):
  `clip-convert.js:149` (Convert held by its `live` entry, the clip asked about converted, Decided 5) and `suggestions.js:880` (Apply
  All's scope), with #4179 (`startSuggestions`'s `leftBehind()` sets Ready over a newer status). `photo.js` is at 999
  of `page-shape`'s 1,000 lines after 5b-2b: the next change to it makes room first.
- **5d, the TagPup page's alerts** (main session, 2026-12-09; 26 left in 8 files, 57 test files stub `alert`, most of
  them dead): **5d-4** `bulk-edit.js` (6) and `bulk-run.js` (1); **5d-5** `edits.js` (4) and `photo.js` (3);
  **5d-6** `grid.js` (2), `membership.js` (1), `suggestions.js` (5), `tags.js` (4). Each converts its files' calls and
  moves only the test stubs whose assertions read the sentence; **5d-7** drops every dead `window.alert`/`confirm` stub
  left and the guard's count-down arm (its allowlist empty), a deletion. 5d-4, 5d-5 and 5d-6 run side by side (their
  files are apart; the guard's LEFT merges by line).
- **5c, the shared modules and the tuner's questions** (Integration; People reviews): `folder-manager.js:293`,
  `job-line.js:143`, `tag-editor.js:139-177,399` (`showDeleteConflictModal` becomes `askOwner` or stays the one list
  picker), the tuner's 11 `confirm`s and 2 `prompt`s (`askName`); `person-choice.js` on `askOwner`.
- **5d, the rest**: the phone's `mobile-edit.js:404` (the phone imports `dialog.js` and its css), `workbench/settings.js`,
  and the `alert` count-down by page, a cut each, until the guard's allowlist is empty and its count-down arm is removed.
