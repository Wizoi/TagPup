# Workbench cut 4, one bulk-edit path: a selection's tags, people and Delete are written by the library bulk edit in every view, folder or library (always asked, shown in the batch strip, undone from History), and the page's per-file tag-change queue is deleted
Status: BUILT 2026-12-08: 4a (38c5c490), 4b (c50604dc), 4c (30afd119)
Live count (2026-12-08, read-only, each library's `changes` and `change_files` through `db.readonly_uri`, nothing named):
- **The page's per-file queue** (`web/tagpup/pending.js`, journaled as `add to all selected`, one change a chunk of 25, one
  `group` token an owner action): photo_index 161 changes in 78 actions (150 of more than one file; 155 since 2026-11-01,
  last 2026-12-03); ridge-track 54 (2026-09-27..10-08, before group tokens); harbour_parkrun 12 (11 of one file: the open
  photo's own pill removals); app_store 14; youth-orchestra and dance_school 0.
- **The library bulk edit** (`POST /api/library/bulk-edit`): photo_index `bulk tags` 28 changes (most 1,638 files),
  `bulk people` 22, `time shift` 1 (59 files); no other library has one. No change of either kind is undone.
- `change_files` not `done`: photo_index 140 `conflict`, harbour_parkrun 5 `conflict`; 0 `planned` or `writing` anywhere, so
  nothing half-written waits on this cut.
- Code (trunk 39c03302): `pendTags`/`pendChanges` called from `selection.js` (6 sites: the pills' Remove and Apply, the
  suggestion chip, Add tag, Add person) and `undo.js`; `removePhotoTags` from `photo.js` and `face-boxes.js` (through
  `upper`); `pendingOf`/`shownTags`/`readHeld`/`deleteWaits` from `photo.js`, `selection.js`, `bulk-edit.js`; `recordUndo`
  from `photo.js` (Ctrl+D) and `suggestions.js` (Apply All). `queuePhotoWrite`/`queueWriteOf` (the single saves' queue) has
  11 callers in 9 modules.
Domains: Files (the write path: `bulk_edit`, `selection.resolve`, `photo_writes`, `file_changes`); Views (the TagPup page's
client: `bulk-edit.js`, `bulk-run.js`, `selection.js`, `pending.js`, `undo.js`); Data reviews the undo through the journal;
integration reviews the seams (the route's reply, the spec).

Parent: [workbench-first-slice.md](workbench-first-slice.md), "After the slice", cut 4; the owner's answer 6 (2026-12-06):
"One bulk-edit path: the library bulk-edit (always asks, batch strip, undone from History); the per-file queue goes". The
server side already converged ([one-write-path.md](one-write-path.md), revision 2026-11-21: `bulk_edit._write` writes
through `photo_writes.write`); this cut converges the page's two clients and their two rules of asking and undoing
(inventory item 6, `workbench-mockups/inventory.md`).

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Writing a selection's tags or people, any view | `POST /api/library/bulk-edit` -> `tagpup/services/bulk_edit.run` -> `photo_writes.write` (op `tags`) -> `file_changes.write_fields` | Files | existing; the folder's `{paths}` selection, today Delete's only, taken for `tags` and `people` too |
| Which photos a `{paths}` selection is | `tagpup/services/selection.resolve`: rows by `store.roots.photo_ids_at` (journaled change), and the paths no row of this library has returned as `loose`, written to their files only through the same `photo_writes.write` (`file_only`, as it does today for a folder the library does not hold) | Files | existing, one field added |
| Asking before a bulk edit | `web/tagpup/bulk-edit.js` (`readSelection`, `confirmed`, `confirmSentence` of `bulk-words.js`): always, naming the edit, the count and the time; in a folder also how many are written to their files only | Views | existing; `selection.js confirmBulkWrite` and `BULK_CONFIRM_ABOVE` deleted |
| Sending it, one at a time, and what the page shows | `web/tagpup/bulk-run.js runBulk` (`bulkBusy`, `lockBulkControls`, `refreshAfterWrites`) and the strip `web/common/batch-strip.js` | Views / Integration (the strip) | existing |
| Undoing a bulk edit | History (`tagpup/services/journal.py` undo, `POST /api/history/<id>/undo`, the workbench's `#history`) | Data | existing |
| The header Undo / Ctrl+Z (Ctrl+D's copy, Apply All) | `web/tagpup/undo.js` asks the journal's undo of the change the write's reply named (`POST /api/history/<id>/undo`, rehearsed then applied), never a diff of its own | Data (the undo) / Views (the button) | existing button, its mechanism replaced |
| A single photo's write (Save, a pill's x, a face's person taken off, title, Date Taken, rotate, rename, convert) | `web/tagpup/edits.js queueWriteOf` / `queuePhotoWrite` and its box `write-queue.js` (Retry, Dismiss), through `POST /api/photos/write` (`photo-write.js`) | Views | existing, kept (DECISIONS 2026-10-11); the pill's removal moves onto it from `pending.js` |
| What a photo shows while its write is out | the record, re-read by the reply (`cache.js photosWritten`), the panel read-only while `queueWriteOf` holds a write of it | Views | existing; `shownTags`, `pendingOf`, `readHeld` and the map deleted |

Steady-state writer: a photo's tags or people changed by a selection afterwards, in any view, are written by `bulk_edit.run`
-> `file_changes.write_fields` (each file's row told in the transaction that marks it done, `photos.follow_fields`); a photo
of a folder this library holds no row of is written to its file by `photo_writes.write`'s file-only arm, and is read when
the folder is added (the index). No command is run.
One-offs: none. Nothing is migrated: the `add to all selected` changes already in the journal stay listed and undoable from
History as they are (their group lines unchanged); no `change_files` row changes meaning.

## How it fails (each a scenario test of the cut that owns it)
- **Interrupted part-way** (killed, the tab closed, the connection dropped): the held photos are one journaled change, planned
  before the first file; files done stay done, the rest is settled by the next change (`file_changes.settle`), History lists
  what was written. A loose (file-only) photo has no record: a crash part-way leaves the files written so far, which the
  reply could not count; the page's sentence for an answer that did not come already says "may be written already: look
  at the photos before making it again". Nothing is resumed or retried by the page.
- **Two at once**: one bulk edit at a time in the process, whichever library (`batches.claim`; eight wait, the strip shows the
  place; a ninth is a Conflict sentence). A second click on this page while one is out is refused with the busy sentence
  (`bulkBusy`, the controls disabled). A single save of a photo of the selection waits behind it or is let in between
  chunks and written first; the bulk edit then reports that photo as a conflict (DECISIONS 2026-11-08). Two tabs: each its
  own request in the same line of batches. A Delete waits for nothing of a map any more: it is refused only while a bulk
  edit or a single save of its photos is out (`bulkBusy`, `state.photoWrites`).
- **A share that does not answer**: `write_fields` stops the change as a share stop; the reply's `stopped` sentence (N of M,
  the change in History) is the strip's, not an error a photo; the photos not reached are not written.
- **An update while a batch runs**: the hand-over's `stop_all` stops it between files; the written ones are in History, the
  rest planned and settled at start, not resumed (an edit made again changes nothing a photo holds); the page's request
  ends unanswered and says so (`runBulk`'s sentence). A page open across an install keeps its modules: the old page's
  `pending.js` still talks to `/api/photos/write` op `tags`, which stays (the phone and the single pill removal use it).
- **Rapid clicks**: a click while the question is open asks nothing more (`state.bulk.asking`); two Apply clicks on one pill
  make one request. What the map used to do (a removal then an add on the same tag netting to the add before sending)
  no longer exists: each is its own asked edit, the second waits until the first ends.
- **Two libraries holding one folder**: the paths are resolved against the open library's rows only; a photo this library
  holds no row of but another does is written file-only for this one, and the other library reads the changed file at
  its next sync or index (its steady-state writer). The question counts it among "written to their files only".
- **Switching library or folder mid-edit**: the pill's and the rail's `beforeLeaving` already ask while a write is out
  (`pending.leaveThen` today, `bulk-run`'s request after 4c); the edit goes on to its end on the server whatever the page does.
- **The real data's shape**: a folder's scan records carry no id for still photos (named by path, as Delete's `{paths}`);
  a selection of up to 5,000 paths (`overBulkLimit`, `file_changes.too_many`, one cap); a path spelled differently from its
  row is found by `photo_ids_at` (any spelling), never by a string compare.

## Cuts (each at most about 1,200 added lines, one concern, one domain, the trunk whole after each; `Plan: docs/plans/workbench-cut-4-one-bulk-edit-path.md`; agent `tagpup-worker`)

| Cut | Domain | What the owner sees afterwards | Files it owns | Added / deleted |
|---|---|---|---|---|
| **4a A folder's selection in the bulk edit, server** | Files | Nothing yet. `bulk-edit` takes `{paths}` for `tags` and `people`: rows by `photo_ids_at`, the rest `loose`, written file-only in the same request; the reply adds `file_only` and `with_rows` (`_where`'s words); `/api/folder/auto-apply`'s reply names its `change` (for 4b's Undo). Scenarios: a folder half held (new files), a Just-look folder, a share asleep mid-selection, a crash at the 30th of 60, two libraries holding the folder, a save let in between chunks | `tagpup/services/bulk_edit.py`, `tagpup/services/selection.py` (`resolve`, `Resolved.loose`), `tagpup/web/tagpup_routes.py` (`library_bulk_edit`, `folder_auto_apply`'s reply only), the GUI spec entries, `tests/` scenario files of Files, `tests/owners.py` | ~450 / ~40 |
| **4b The header Undo through the journal** | Views (Data reviews) | Ctrl+Z and Undo take back the last Ctrl+D copy or Apply All by History's undo of its change (rehearsed, then applied; a refusal says the journal's `why_not`); a write to files only offers no Undo and says why | `web/tagpup/undo.js`, `web/tagpup/suggestions.js` (Apply All's record and its question's "this session only" line), `web/tagpup/photo.js` (Ctrl+D's `recordUndo` only), their frontend tests | ~250 / ~150 |
| **4c Every selection through the bulk edit; the per-file queue deleted** | Views (Integration reviews the strip, Files the requests) | In a folder, Add tag, Add person, a pill's Remove and Apply and a suggestion chip ask every time, run in the strip and are undone from History, as a library view's; `pending.js` gone (the map, the drain, `shownTags`, `pendingOf`, `readHeld`, `deleteWaits`' map half, its Leave question); the open photo's pill x and a face's person removal go through `queueWriteOf` (`/api/photos/write` op `tags`, by id or path). DECISIONS row and ARCHITECTURE ("The batches", "Frontend") in its commit | `web/tagpup/selection.js`, `bulk-edit.js`, `bulk-run.js`, `bulk-words.js`, `pending.js` (deleted), `photo.js`, `face-boxes.js` (one call), `stale.js`, `write-queue.js` (the map's part), `edits.js` (the removal's write), `state.js`, `hooks.js`, `web/tagpup/main.js` (the import and hook, one line each), `tests/frontend/` (the pending, undo and selection scenarios lifted; `one-queue-for-tag-changes` tests deleted into a scenario "editing a folder's selection"), `tests/owners.py`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` | ~600 / ~1,300 |

**Order and the other lanes.** 4a any time (server only; Lane A and 3c-3f touch none of its files). 4b after 4a, and not in
the same round as merge cut 2 (Suggest in every folder rewrites `suggestions.js`). **4c only after cut 1-4 has merged**:
1-4 deletes Organize's pane and branches in `folder.js`, `selection.js`, `bulk-run.js` and `main.js`/`index.html` (Lane A's
this round); 4c touches `main.js` by one import line and no `index.html`, `folder.js`, `navigator*`, `web/workbench/`,
`settings`/`history`/`tag` dialog file, so it never meets 3c-3f. 4b goes before 4c: `undo.js` is `pendChanges`' other
caller, so 4c cannot delete `pending.js` while it holds it. Each leaves the trunk whole and may be installed alone.

**Each cut removes at least what it adds**: 4a adds one field (`loose`) and removes the `{paths}`-is-Delete-only rule; 4b
removes the page's own undo (snapshots, diffs, `undoSoFar`) for the journal's; 4c removes the per-file map and drain,
`confirmBulkWrite`/`BULK_CONFIRM_ABOVE`, the second asking rule, the folder's second bulk client, `shownTags`/`pendingOf`/
`readHeld` and the Leave question about tag changes waiting.

## Worker brief for 4a (4b and 4c follow its shape)
```
Task: cut 4a of docs/plans/workbench-cut-4-one-bulk-edit-path.md, a folder's selection in the bulk edit, server side.
Plan: docs/plans/workbench-cut-4-one-bulk-edit-path.md
Domain: Files (load .claude/agents/tagpup-owner-files.md); integration reviews the reply and the spec.
Yours: tagpup/services/bulk_edit.py, tagpup/services/selection.py (resolve), tagpup/web/tagpup_routes.py (library_bulk_edit
  and folder_auto_apply's reply only), the GUI spec, tests/ for them, tests/owners.py rows.
Do: resolve's {paths} arm returns the paths no row has as `loose` (refused for Delete as today: a Delete needs a row);
  bulk_edit.run writes rows' paths and loose paths in ONE photo_writes.write call (the held ones journaled, the loose ones
  file_only, as photo_writes already splits them); Outcome counts file_only/with_rows from the Result, what was written.
Fails: the scenarios of the plan's "How it fails" for the server (a half-held folder, Just look, a share asleep, killed at
  the 30th of 60 and settled, two libraries holding the folder, a save between chunks, an update's stop_all).
Live count: the plan's (78 page actions on photo_index, 50 bulk edits). Report `wrote N` from a sandbox run.
Not yours: the page (4b, 4c), web/tagpup/main.js, folder.js, web/workbench/.
```

## Decided (main session, 2026-12-08; the owner asked for the work uninterrupted)
1. **"The per-file queue" is `pending.js`'s map of tag changes per file** (the inventory's "page-side tag-change queue"),
   not the single saves' write queue: `queuePhotoWrite`/`write-queue.js` (a save's Retry and Dismiss) stays, as DECISIONS
   2026-10-11 kept it and answer 9's "no status pop-over" names the Status pop-over, not this box. Conservative: no
   one-photo write loses its Retry.
2. **Photos of a folder the library holds no row of are written to their files only**, as today's folder edit does (owner
   answer 4: edits write to the files), not refused and not given a new journal kind; the question and the end sentence
   say how many, and that History cannot undo them. Conservative: no new meaning for the journal or for "held".
3. **The header Undo and Ctrl+Z stay, for what they cover today minus the bulk edit** (Ctrl+D's copy, Apply All), and undo
   through the journal (one undo mechanism, `journal.why_not`'s refusals) rather than being deleted. A bulk edit is undone
   from History only (owner answer 6). Conservative: no control the owner uses disappears.
4. **Always asks means every selection edit**, the selection pills' Remove/Apply and a suggestion chip's apply too; the open
   photo's own pills and a face's person (one photo) do not ask, as today. The 5,000 cap is the one cap for both views.
5. **No migration, no backfill**: the journal's `add to all selected` changes keep their name and their History lines.
6. **The open photo's pill removal waits for nothing on moving on** (owner's V20, 2026-11-15); a Delete waits for it.
