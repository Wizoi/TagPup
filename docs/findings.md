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
| 5058 | 2026-12-18 retro | work: the retro's action 1 (DECISIONS 2026-12-18): .claude/hooks/plan-first.mjs refuses a tagpup-worker or tagpup-worker-small launch when the main session's last call carried more than 250k tokens of context (read the transcript tail as context-budget.mjs does: usage only), with a sentence: write the handoff, the owner clears. A test in the hook's test file; a broken read allows. user action: a main session past 250k launches a worker (17 compactions this window). | queued |
| 5059 | 2026-12-18 retro | work: the retro's action 2 (DECISIONS 2026-12-18): plan-first.mjs refuses a worker launch citing `Plan: docs/plans/<name>.md` unless the plan cites the owner's decision for the unit the brief names (a DECISIONS date or the owner's quoted words); decide with the plan template (docs/plans/README.md) how a unit names its decision; CLAUDE.md's live-count lines become one line naming the guard. user action: a plan unit built with no owner decision (the Takeout reader, 2026-12-15). | queued |
| 5060 | 2026-12-18 retro | work: the retro's action 3 (DECISIONS 2026-12-18): .claude/hooks/merge-budget.mjs accepts `Over budget:` on a merge adding over 1,200 lines only when the branch removes at least as many as it adds, or the cited plan marks the unit uncuttable with a reason; its test file covers both and the refusal. user action: a feature cut merged over budget with a reason line (20 of 98 merges this window). | queued |
| 5061 | 2026-12-18 owner (gather backfill) | wrong: a fetch skips every remote id sent before in ANY gathering of the library, finished ones and rejected or never-decided candidates included (gather_duplicates.seen, tagpup/store/gather_duplicates.py:32; gather_fetch._seen), so a fresh gathering of the same OneDrive/Google items comes back "sent before" and brings nothing. live: 635 candidates of finished gatherings with a remote id that never reached the library (615 rejected + 20 pending, OneDrive), counted read-only 2026-12-18; gathering 2's retry would be blocked. The gather redesign decides the rule (plan docs/plans/gather-redesign.md). | open |
| 5062 | 2026-12-18 owner (gather backfill) | wrong: the Google source says "In Google's picker, search for: Nov 19 2026 to Dec 21 2026" (web/workbench/gather-add.js:226), and Google's picker search does not take that range: the owner typed it and found nothing; picking by date in Google worked. user action: a Google source on any gathering with dates. | open |
| 5063 | 2026-12-18 owner (gather backfill) | wrong: the Google source's status mixed and went stale: "Waiting to be fetched ... Google has not finished the picks yet: Fetch again in a moment" (gather_fetch NOT_READY) shown beside "Fetching now", and after "Done. 36 taken in." the panel still said "This source is being fetched now: remove it or wait for it to finish first." (gatherings.FETCHING_NOW, a refused second press whose message nothing clears). Two Google picker tabs were open, one without the session (likely a second Pick press: picker_session starts the source over with a new session, leaving the first tab on an ended one; not reproduced). user action: press Pick in Google Photos again while the first picks are coming in. | open |
| 5064 | 2026-12-18 owner (gather backfill) | wrong: a gathering cannot be cancelled: the only way out is "Finish this gathering", a button at the foot of the sources part the owner did not find, and gatherings.finish refuses while any candidate is approved and not imported (STILL_APPROVED), so a gathering with one approval can only end by importing it or moving each approval back first. live: gathering 3 open with 1 approved (google_picker), 113 pending, 8 rejected, 1 duplicate, counted read-only 2026-12-18; the owner is stuck in it. The gather redesign decides Cancel (plan docs/plans/gather-redesign.md). | open |
| 5065 | 2026-12-18 owner (gather backfill) | wrong: a gathering's dates cannot be changed after it is made: window_start, window_end and zone are written only by create (no route or service changes them), so dates typed wrong leave the gathering fetching and windowing by the wrong range. live: gathering 3 made with the wrong dates (owner, 2026-12-18). The gather redesign decides Change dates and what happens to candidates outside the new range. | open |
| 5066 | 2026-12-18 owner | work: add to collections is one icon and one checklist everywhere (DECISIONS 2026-12-18, "saved places in Google Maps"): an icon (the rail's Collections icon, `photo`, with a + over it) replaces the open photo's "+ Add to collection" text button (web/tagpup/index.html btn-photo-collect, open-photo-menu.js) and the folder view selection panel's Add to..., New collection, Favorite and Unfavorite buttons (#selection-collections, collections-add.js); both open collections-calls.js collectionsAsked, grown from one photo to a selection: a collection holding some of the selection shows part-ticked and is left alone unless changed, untick takes them all out, New collection inside. Views domain; one worker; scenario: a selection of 30 where 12 are in Favorites, untick Favorites, all 12 out. | queued |
