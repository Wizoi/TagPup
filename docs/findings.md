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
| 5307 | 2026-12-19 x1-cut-event-clusters review | low: .claude/agents/tagpup-owner-views-ai.md:23 still describes gather_clusters.py as "an event gathering's time clusters offered as folders"; should read "a backfill's time clusters offered as folders at Save". user action: an owner reading the charter plans against a service that no longer does it. Configuration: the main session edits it. | open |
| 5308 | 2026-12-19 owner sweep 2 | wrong: the gathering page's menus open off screen (owner: "Dropdowns are off the screen"): the strip's Showing dropdown opens leftward and is clipped by the page's left edge, the header's "..." menu (Keep all undecided / Change dates / Finish / Cancel) is clipped at the right under the Selection details panel. Every menu stays fully on screen, positioned in one place, not per menu (plan gather-redesign Y1). | open |
| 5309 | 2026-12-19 owner sweep 2 | wrong: opening a candidate large opens /api/gather/picture?candidate=N&view=full in a new tab (web/tagpup/gathering-view.js candidatePicture), so tabs pile up; the owner expects the library's in-page viewer, closed by Esc or Close, the arrows stepping through the photos (plan gather-redesign Y2; DECISIONS 2026-12-19, "A GATHERING'S CANDIDATE OPENS IN THE LIBRARY'S PHOTO VIEWER, NEVER A NEW TAB"). | open |
| 5310 | 2026-12-19 owner sweep 2 | wrong: "+ Add more" (btn-gather-add, gathering-select.js stepTo) only shows the Select step, so pressed on the Select step it does nothing visible (owner: "not sure what the Add More button does, seems to do nothing"); the step strip's "2 Select photos" does the same. Removed (plan gather-redesign Y3; DECISIONS 2026-12-19, "A GATHERING'S SELECT STEP HAS ONE WAY IN: THE STEP STRIP"). | open |
| 5311 | 2026-12-19 owner sweep 2 | wrong: in a gathering view the Selection details panel says only "Not counted: see the note above" for People jump, Keyword jump, Collections, People/Tags in selection and the suggestions, and offers a Bulk Editor that cannot act on candidates (owner: "is there a purpose to the right bar?"). The gathering view shows no panel (plan gather-redesign Y5; DECISIONS 2026-12-19, "THE GATHERING VIEW HAS NO SELECTION DETAILS PANEL"). | open |
| 5312 | 2026-12-19 owner sweep 2 | wrong: the library header's select-all checkbox stands alone and unlabeled when nothing is selected (owner: "That box by itself is confusing, what is it for?"). It always carries a visible label, "Select all" or "N selected", in every library view, from the header's one selection control (plan gather-redesign Y6). | open |
| 5313 | 2026-12-19 owner sweep 2 | wrong: a candidate's details (who sent it, its source, date, size, decision) are reachable only as a native title on the picture wrapper (web/tagpup/decision-mark.js:82, candidateSaid), covered by the decision mark's and the card buttons' own titles; the owner found no way to tell where a photo came from. Each card shows its source's logo and an info button opening the details in page (plan gather-redesign Y8; DECISIONS 2026-12-19, "A CANDIDATE'S CARD SHOWS ITS SOURCE AND AN INFO BUTTON"). | open |
| 5314 | 2026-12-19 main session Files investigation (gathering 4's Save) | wrong: tagpup/files/xmp_packet.py compares an extended-XMP part's GUID (:414) and its MD5 digest (:422, `hashlib.md5(data).hexdigest().upper() != named`) case-sensitively; Pixel Motion Photos that came through Google Photos name the GUID in lowercase hex (segment header and xmpNote:HasExtendedXMP), MD5 matching, parts contiguous, ExifTool reads them. The reader refuses them EXTENSION_NOT_WHOLE: rows get raw_metadata {} and taken NULL and every write of them is refused. live: 31 rows in photo_index (the trip folder of gathering 4, byte-identical to their held sources); server logs since 2026-11-12 name 97 distinct files across 3 folders. The owner saw gathering 4's Save write 34 of 65, 33 left approved (31 of these + 2 clips held open), shown twice in the grid (plan gather-redesign Y9). | open |
| 5315 | 2026-12-19 main session Files investigation (gathering 4's Save) | low: tagpup/jobs/watching.py:552: an import's fresh never-stamped copies are not recognised as TagPup's own writes, so one Save ran 3 syncs and 4 index runs on one folder. live: 1 folder. | open |
| 5316 | 2026-12-19 main session Files investigation (gathering 4's Save) | low: an approved candidate whose copy was placed but whose metadata write failed shows twice in the gathering grid (as the candidate and as the folder's photo). live: 33 (gathering 4); the symptom of the extended-XMP case defect, decide it or fold it into Y9. | open |
