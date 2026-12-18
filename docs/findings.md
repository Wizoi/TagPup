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
| 5015 | 2026-12-18 event gathering R1 | wrong: the import's refusal FOLDER_GONE (tagpup/services/gather_import.py:87) tells the owner to "Point the gathering at the folder again, then import", and the plan says the owner does so (store/gather.py's note, the plan's "How it fails"), but nothing can: no route, service or store function changes a gathering's folder (no UPDATE of gatherings.folder in tagpup/). The owner's only way on is renaming the folder back in Explorer (I42 tests that). user action: rename an event folder in Explorer while its gathering is open, then Import. Fix: a re-point in tagpup/services/gatherings.py over a store write, a route and the Gather view's control, or a sentence that says what can be done today. | open |
| 5016 | 2026-12-18 event gathering R1 | wrong: the plan's suggested new folder ("Create folder?", gather_clusters.suggest with folder None) is created on approval (the plan, the owner's decisions), but nothing creates it: the Gather view offers Import into this folder only for an existing folder (web/workbench/gather-import.js:94), and import_approved refuses a folder that is not there or not held (FOLDER_GONE, NOT_HELD). A backfill's afternoon offered a new folder cannot be filed. user action: a Takeout backfill whose afternoon falls in no folder's days. Fix: a create-folder step in T2 or a Views unit (a question: whose). | open |
| 5034 | 2026-12-18 event gathering settle | low: the pages spell "a gathering is finished" themselves, `gathering.finished_at` read as true, in 10 places: web/tagpup/mobile-review.js:66, :141, :221; web/workbench/gather-add.js:211, :361; gather-card.js:75; gather-details.js:97; gather-import.js:113; gather-months.js:123; gather-new.js:71. The store's rule is now one fragment (gather.OPEN, asked of a row by gather.is_open); the pages' copies are its siblings, found by the same sweep. Fix: the reply of a gathering says `finished` (gatherings' row through gather.is_open), or one helper in web/workbench/ that every page module asks. live: 10 (the spellings in web/, counted by grep). | open |
| 5038 | 2026-12-18 event gathering, owner | wrong: a OneDrive folder chosen as a source of an EVENT's gathering brings every photo and video in it, whatever its date (tagpup/services/gather_fetch.py, _Run._pages: only the by-date walk passes its page through onedrive.dated's window; a chosen folder's page goes through onedrive.items whole), so a family's shared folder of years floods an event's queue. The owner decided (2026-12-18, "Only near the dates") that a folder on an event's gathering brings only the items near its dates, the by-date walk's window and its 14 h margin; a backfill's (no event folder) keeps taking the whole folder. live: gathering 2 of the gather file (a one-day window) holds 550 candidates from OneDrive, 487 pending and 39 found duplicates dated past the window and its margin, its chosen folder still fetching (counted read-only 2026-12-18). | open |
| 5039 | 2026-12-18 review of the folder window | low: the gather-add folder chooser (web/workbench/gather-add.js, browsePart) says "<path> holds N photos and videos." and the Use button's line "Fetching the photos of <name> from OneDrive", but on an event's gathering (folder set) only the items within its dates and 14 h margin come. live: 1 chooser, gathering 2's folder listed 655, 12 inside the window (counted read-only 2026-12-18). Fixed by the chooser saying only the photos near the event's dates will come, and the Fetching line saying "near <days>"; a backfill keeps its words; tests/frontend/scenario-starting-a-gathering.test.mjs asserts both, failing on the old text. | fixed: 7d034ba9d; wrote 0 (words only) |
| 5040 | 2026-12-18 review of the folder window | low: onedrive._when judges an item with no Exif date by fileSystemInfo.createdDateTime, which in a web-uploaded folder may be the upload time, so a scanned or Exif-stripped event photo uploaded a week later is left out of an event's folder. live: 15, of gathering 2's 655 OneDrive candidates had no date, all rejected by the owner (counted read-only 2026-12-18). | decided: the owner's 2026-12-18 decision is the same window and margin as the by-date walk, which already judges an undated item by createdDateTime; such a photo still comes in by the drop link or a Picker, which are not narrowed |
