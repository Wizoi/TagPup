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
| 5014 | 2026-12-18 event gathering R1 | wrong: a file a guest drops is taken in (tagpup/services/sources/drop.py, the upload's last chunk: gather_import.take_in) but never dated or checked for duplicates: only gather_fetch.arrive does that, and for a dropped file only settle_unsettled at the start of a fetch of its gathering (gather_fetch.py:159), which a drop-only gathering never runs. So its taken_at stays NULL (seen in tests/test_an_event_gathered_from_every_source.py: IMG_3101.jpg with EXIF 2026:11:22 12:30:00 dropped shows taken_at None in /api/gather/candidates), and it is never out of window, clustered, stacked with another guest's copy, or matched to a library photo: a guest's copy of a photo the library has is imported again as a second file. F19's guest cases pass because they call arrive directly. user action: a gathering with only the drop link on, a guest sending a photo. Fix (a question for the main session: where it is built): settle each dropped file after its take_in, or have the drop's finish ask the fetch job for the gathering. | fixed: cf90bfaf8 (the drop's chunk route asks the fetch job to settle the gathering, coalesced in its one queue; the server's start settles what a drain left; I42 failed first: IMG_3101.jpg taken_at None, no stack, no library match) |
| 5015 | 2026-12-18 event gathering R1 | wrong: the import's refusal FOLDER_GONE (tagpup/services/gather_import.py:87) tells the owner to "Point the gathering at the folder again, then import", and the plan says the owner does so (store/gather.py's note, the plan's "How it fails"), but nothing can: no route, service or store function changes a gathering's folder (no UPDATE of gatherings.folder in tagpup/). The owner's only way on is renaming the folder back in Explorer (I42 tests that). user action: rename an event folder in Explorer while its gathering is open, then Import. Fix: a re-point in tagpup/services/gatherings.py over a store write, a route and the Gather view's control, or a sentence that says what can be done today. | open |
| 5016 | 2026-12-18 event gathering R1 | wrong: the plan's suggested new folder ("Create folder?", gather_clusters.suggest with folder None) is created on approval (the plan, the owner's decisions), but nothing creates it: the Gather view offers Import into this folder only for an existing folder (web/workbench/gather-import.js:94), and import_approved refuses a folder that is not there or not held (FOLDER_GONE, NOT_HELD). A backfill's afternoon offered a new folder cannot be filed. user action: a Takeout backfill whose afternoon falls in no folder's days. Fix: a create-folder step in T2 or a Views unit (a question: whose). | open |
| 5018 | 2026-12-18 event gathering R1 | low: a PNG taken in by a fetch logs "Unreadable metadata, an existing row is kept as it was: ...holding/<sha256> (TagPup reads no metadata from this file; it is not a clip or a photo format it reads.)" though it is a PNG the library keeps and no row exists: arrive reads the held file, whose name has no extension. Seen in I42's Takeout run (pier.png); its date came from its JSON as it should. user action: a Takeout or Google pick holding a PNG. Fix: arrive reads the held file under the kind take_in found, or the log names it a held file. | fixed: e337560d9 (it was the held clip, not the PNG: Fields.whole(kinds=) reads a held file as its candidate's kind; I42 failed first with VID_3103.mp4 taken_at None) |
