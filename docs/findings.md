# Findings

This file records every review finding, bug report and known problem: what was found, and where it stands. A finding that exists only in a conversation gets lost, and a decision that is not written down gets made again.

**This file holds the open findings.** A closed row (status starting `fixed`, `built`, `decided`, `closed`,
`accepted`, ...) is moved, byte for byte and with its number, to
`history/findings_closed_0001-0250.md` and so on ([index](history/README.md)) -- one file per 250 numbers.
A reference such as "#726" is found by its number there. The owner's decisions are collected in
[DECISIONS.md](DECISIONS.md); the rules that came out of findings are in [INVARIANTS.md](INVARIANTS.md).

- **Add a row when something is found**, before fixing it.
- **Severity** *(owner, 2026-10-09; CLAUDE.md, "Keeping the project small")*: start the Finding with `data:` (can lose or
  corrupt data), `wrong:` (a wrong result the owner sees) or `low:`. Only `data` and `wrong` block a merge; `low` rows are
  batched. Older rows carry none.
- **Status** is one of:
  - `open`
  - `fixed`: give the commit, by its hash or, for a row added in the same commit, its subject.
  - `not reproduced`: say what was tried.
  - `left as is`: say why.
  - `tabled`: say until when.
  - `planned`: give the phase in [ARCHITECTURE.md](ARCHITECTURE.md).
  - `watching`: nothing to do until it is reported again or reproduced *(owner, 2026-11-02)*. The row is moved by
    `tools/add_findings.py --watch N "why"` to [watching.md](watching.md): not counted open, not brought up in a report;
    **read watching.md when an issue is reported**, to see whether it is one of those. A reproduced one goes back here by hand.
- **Queued work** *(owner, 2026-11-24)*: a row whose Finding starts `work:` is work to do or in flight, kept here instead
  of a prose handoff. It never blocks a merge and `--open` does not list it; `tools/add_findings.py --work` does. Its status
  is `queued`, `claimed: <branch> <date>` (`--claim N`, refused when already claimed, closed or blocked; a claim over a day
  old whose branch has no commit in the last day is shown STALE and may be claimed again) or `blocked: #NNNN` /
  `blocked: owner decides <question>`; it closes (`fixed:`, `decided:` ...) and is archived like any row.
  `--note N "text"` appends a dated line to `work/N.md` (never rewritten); closing the row moves the notes to
  `history/work/N.md`. A branch's `B-n` row has no notes: `--take` it first.
  **Who does what**: the main session claims, on the trunk, before it launches a worker (`--claim N --branch <the
  worker's branch>`, committed); a claim made inside a worktree edits this table and conflicts on merge. A worker only
  notes (`--note N`), which writes a file of its own and merges cleanly, and records in a note what did not work and any
  follow-up. When it finishes, its last note is `metrics: agent=<type> model=<m> effort=<e> turns=<n> review-rounds=<n>`,
  so a phase end can tell whether a worker's size and effort paid off (a convention, not parsed). `--work` lists the rows
  that can be started first (`queued`, then `claimed`, then `blocked`; a row blocked on a closed `#NNNN` is shown
  UNBLOCKED and listed with the queued). A session starts with `--work`, not a handoff memory; a handoff is written only
  when a session must stop right now, and says so.
- **Decisions the owner makes** are marked *(owner, date)*. Don't reopen them without a new fact.
- **Never put real names here.** The library is photographs of real people.
- **Numbering is the main session's.** A worker does not number rows into this file (two branches that both do collide on
  merge). It writes `| ? |` rows with `tools/add_findings.py rows.md --branch-file docs/findings_pending/<branch>.md`
  (provisional `B-1`, `B-2`; never write a `B-n` into code or a commit message) and the main session, merging the branch,
  runs `tools/add_findings.py --take docs/findings_pending/<branch>.md`, which numbers the rows after the highest number
  in this file **and the archives**, and removes the file. `tools/add_findings.py --status N "fixed: abc"` sets a status
  (in the archive if the row is there); `--archive` moves the rows whose status closed.
- **A merge carries its own rows** *(retro 2026-12-10, #4267)*: no findings-only commit after it. The main session runs
  `git merge --no-ff --no-commit <branch>`, then one `tools/add_findings.py --take docs/findings_pending/<branch>.md
  --status N "fixed: <the branch's commit>" ... --archive`, stages docs/findings.md, docs/history/ and the removed
  pending file, and commits the merge: its rows numbered, its rows closed and archived in the commit that brings the fix.
  A finding recorded before its fix (a review's, a bug the owner hit) is still a commit of its own.

Findings fixed before 2026-09-23 are in the git log (`git log --grep="^fix"`). This file starts with what was still open or decided on that day.

| # | Found | Finding | Status |
|---|---|---|---|
| 4969 | 2026-12-16 event gathering O1 | low: a folder shared with the account (Graph's remoteItem) is listed and fetched as `<drive id>:<item id>` at /drives/{drive}/items/{item}, and its parent is given only where Graph gives the parent's path; built from Graph's documented shape, never seen on a live personal account (no token in a worker). user action: choosing a folder another account shared. | open |
| 5251 | 2026-12-19 gather V4 fix round (claude/gr-v4) | work: cut the server arm no page reads after V4: tagpup/services/gather_clusters.py suggest's clusters for a gathering of a folder (out of its window; store gather.to_cluster's out-of-window clause, _parent's beside-the-event-folder branch), GET /api/gather/suggestions answering a backfill's alone; V52 (tests/test_out_of_window_shots_are_offered_a_folder.py: AWedding and AnExistingFolder recast as backfills so the cluster rules stay held) and the new-folder scenario's suggestions test (tests/test_a_gathering_named_with_a_new_folder.py) with it; ARCHITECTURE's line for gather_clusters and the spec's route row. Verified 2026-12-19: the only reader is web/tagpup/gathering-save.js, for a backfill alone; the phone reads none. Not done in the V4 fix round: a server cut of its own. | queued |
| 5252 | 2026-12-19 owner sweep 1 (installed 340af2f09) | wrong: the gathering view (`?view=gathering`, the Name step and an open gathering) shows the library navigator (search, Folders/Keywords/People/Dates); pressing in it only browses away from the gathering. Nothing hides `aside.sidebar` per view (web/tagpup/index.html:47-49); the one place is navigator.js navigatorFollows() with a body class the stylesheet hides the sidebar and its resizer under. Owner decision: the gathering view has no navigator (DECISIONS 2026-12-19). | open |
| 5253 | 2026-12-19 owner sweep 1 (installed 340af2f09) | wrong: the Name step's header says "New gathering" twice (the strip's heading, web/tagpup/library-source.js:371, and gathering-head.js:51's name) and shows the grid's select-all box (index.html:349), with nothing to select (no verbs.js row hides it there). | open |
| 5254 | 2026-12-19 owner sweep 1 (installed 340af2f09) | wrong: the Name step shows "Could not refresh the view: A gathering source needs a value.": refreshLibraryView (web/tagpup/library-view.js:432), reached by indexEnded from the status poll (suggestions.js:320), Refresh, Delete or Manage folders, asks GET /api/library/ids kind=gathering with no value, which the server rightly refuses; the opening read is guarded on lib.naming (:317), the refresh is not. | open |
| 5255 | 2026-12-19 owner sweep 1 (installed 340af2f09) | low: on the Name step (and Change dates) To is not anchored to From: no min, its picker opens at today; the From/To pair and its field builder are written twice (web/tagpup/gathering-name.js:170, gathering-head.js:148). user action: set From on the Name step, then open To. | open |
| 5256 | 2026-12-19 owner sweep 1 (installed 340af2f09) | low: the Name step's "Inside" list for a NEW folder (and the Save step's "Where the new folder is made") lists every folder of the library, galleries included (web/tagpup/gathering-folders.js:50 `place` ignores `own_photos`); the owner decided only folders holding no photos directly are offered, and the one gate every folder-make goes through (tagpup/services/photos.py folder_to_make) refuses a parent that is a gallery (DECISIONS 2026-12-19). live: 2,671 listed in photo_index, 92 containers after the rule (counted read-only 2026-12-19). | open |
| 5257 | 2026-12-19 owner sweep 1 (installed 340af2f09) | wrong: on gathering 4 (new, account 2) the owner picked 24 photos in Google Photos and pressed Done; the card said "Brought in 0, 24 sent before" and nothing showed. Both sides (read-only, 2026-12-19): gathering 3, OPEN, a backfill of no folder over a 32-day window, already holds all 36 Google remote ids of account 2 (34 pending, 1 approved, 1 rejected), and tagpup/store/gather_duplicates.py `seen` (_HOLDS_ITS_ITEM: an open gathering holds its items) skips them, as decided 2026-12-18. Nothing lost or misfiled (no remote id in two gatherings; one picker session). The defect is the seam: `seen` knows the holder but the fetch keeps only a count (gather_fetch.py:311, 399-404; gatherings.py:502 `_source_shown`), and the card's line, spelled twice (gathering-google.js:123, gathering-sources.js:161), says "sent before" naming no holder. Same cause on gathering 4's OneDrive by-date source (fetched 0, seen 64, all held by gathering 3) while its card still offers "Bring in 64" (`gather_fetch.count` counts held ones as new). Second fix of #5153: the single place is tagpup/store/gather_duplicates.py `seen` (what holds an item, and which gathering, is answered there alone; the fetch, the count and the card only carry its answer); guarded by tests/test_rules_have_one_owner.py (W3a adds the rule: nothing outside store/gather_duplicates spells the holds clause). | open |
| 5258 | 2026-12-19 owner sweep 1 (installed 340af2f09) | low: a gathering's Google Photos card does not name its account and offers no way to add a second Google account or to pick which one to load from (today `accountChoice` shows a select only when two are connected; a source is per account already: account_id is in source_cursors' key). Owner decision: Google sources are per account, each card names its account (DECISIONS 2026-12-19). user action: open the Select step with a Google account connected. | open |
| 5259 | 2026-12-19 owner sweep 1 (installed 340af2f09) | low: a gathering's OneDrive card asks for a folder each time and splits one job into Count again / Bring in N / Look again / Choose a folder..., with a folder browser over the whole account. Owner decision: a OneDrive source is an account and a folder, locked when it is added; its card has one action that scans and brings in the new photos (DECISIONS 2026-12-19). user action: open the Select step with a OneDrive account connected. | open |
| 5260 | 2026-12-19 owner sweep 1 (installed 340af2f09) | wrong: in every library view (folder, search, gathering) the size toggle L -> M -> S leaves the cards at the first size's height (S shows L-high cards with empty space): web/tagpup/grid.js:65 relayouts only when `state.shownPhotos.length`, which is [] in a library view (grid.js:347), so vgrid.js:380 keeps the first gridAutoRows; tests/frontend/grid-window.test.mjs passes only because it opens a disk folder. | open |
| 5261 | 2026-12-19 owner sweep 1 (installed 340af2f09) | low: the gathering's Show / Set aside pills sit inside the header box (index.html:456-469) and the fetch's status line ("Bringing in from OneDrive...") floats inside the Select step (index.html:453, hidden on Approve). Owner decision: one strip directly above the photos, below the gathering box, holding one titled dropdown for the single choice and the status line (DECISIONS 2026-12-19). user action: open a gathering while a source fetches. | open |
| 5262 | 2026-12-19 owner sweep 1 (installed 340af2f09) | wrong: on gathering 4 the strip says "16 photos" beside the head's "17 new" and "17 gathered": 16 is /api/library/ids' total (tagpup/services/library_view.py gathering_ids drops a candidate outside the dates while no Set aside is chosen; 1 live, taken before the window), 17 the status counts of /api/gather/one (gathering-view.js:27-30); the strip labels the shown count "photos" (library-source.js:623) and never says one is set aside outside the dates. | open |
