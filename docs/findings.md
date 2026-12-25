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
| 5571 | 2026-12-20 connections-per-admin C2 fix round | work: the browser tests' page helpers in one tests module beside `Browser` (tests/test_a_stranger_sees_the_shared_page_in_a_browser.py): `answer` (ten copies, each routing this PC's door alone or two doors through their own test clients, so one helper taking the doors), `shot` and `press` (two copies each, tests/test_a_gathering_s_cards_in_a_browser.py and tests/test_the_admin_s_accounts_in_a_browser.py), every browser test importing them. A branch of its own: it touches ten browser tests of several owners. | queued |
| 5731 | 2026-12-24 admin-redesign AR2 | low: the plan's `hand_over` ("the other server's record", and a server that takes no work) is hardly ever seen: a server refuses every request once its drain begins (`tagpup/web/lifecycle.py`, 503 UPDATING_MESSAGE, `/api/activity/` too), and the new one binds the old one's port after it ended, so two records of one port never live together. `home()` therefore says a hand-over from the version installed and not running here, with what this server is busy with, and lists other living servers of the installed app. user action: an install while an index runs. | open: built so in `tagpup/services/home_status.py`; the changed meaning waits for the main session's or the owner's yes (#5733) |
| 5752 | 2026-12-24 admin-redesign AR3 | low: the fast tier fails on the trunk since AR1: `/api/activity/timeline` reads `kinds`, which holds no path and is not in NOT_A_PATH of `tests/test_roots_ingress_keys_cover_the_routes.py`; it fails the same on the commit AR3 branched from. user action: none, a test's list. | open: the file is not AR3's; add `kinds` to NOT_A_PATH at the merge |
| 5765 | 2026-12-24 admin-redesign AR5 | low: the first `/api/activity/attention` after the server's once-a-minute look is over the plan's 100 ms: `resource_health.warnings` reads all seven days of records again when one is added (91 ms of 4.7 MB), `graphs(1)` too for the overview (76 ms). Timed in a sandbox of the live sizes through the test client: attention 38 ms median, 119 ms just after a record; overview 100 and 261. user action: the Admin page asking the count once a minute. | open: the file is not AR5's; `resource_records.read` reading only what was added since would settle both |
| 5780 | 2026-12-24 AR5 fix round | low: the Faces page's header at 390x844 draws its parts over one another: the page title, the People tab's count and the "Folders to review..." button overlap the library picker (seen in the AR5 browser test's phone screenshot of the plain Faces page; the desktop header is whole). Not AR5's: the page's header is Views' (`web/faces/index.html`, its header style). user action: opening the Faces page on a phone. | open: not AR5's file; a Views unit lays the phone header out |
| 5781 | 2026-12-24 admin-redesign AR6 | low: at 390x844 the Settings page's Connected accounts draws its Microsoft return address past the card's right edge (`web/workbench/connected.js`, the "Register these return addresses" line: one unbroken word; the window itself does not scroll sideways). Seen in the AR6 browser test's screenshot; the line is older than the branch. user action: an admin opens Settings on a phone with the client form open. | open |
| 5782 | 2026-12-24 admin-redesign AR6 | low: `tagpup/services/resource_health.py`'s docstring still says a warning is told on the Status page alone, in its Needs you; it is told on Admin's overview now, and counted on the rail. The file was not the unit's. live: 1 docstring. | open |
| 5796 | 2026-12-24 admin-redesign AR12 | low: with the two text boxes gone from Settings, no page takes a folder off the ignored folders without adding it to the library, or a root's line off the root folders (the Roots dialog's Remove keeps it as a plain path); History's undo of the change that put it there does. live: 1 of 8 libraries ignores folders, 0 hold a root as a plain path (counted read-only 2026-12-24). A remove beside each folder in the dialogs would close it; asked of the owner, not built | open |
| 5801 | 2026-12-24 admin-redesign AR10 | wrong: the overview's Changes card (`tagpup/services/home_status.py`, `_changes_card`) merges the libraries' History itself and places a write in chunks by `created`, its first chunk, so one still being written falls below changes made after it began. The merge behind `GET /api/activity/changes` (AR10) now owns that and places it by `latest`; the card should read its lines from there. live: 22 of 23 writes in more than one chunk have first and last chunk at different times (counted read-only 2026-12-24). Not the unit's file | open: the file is another unit's; the card asks the merge that route answers with |
| 5802 | 2026-12-24 admin-redesign AR10 | wrong: `tests/test_the_admin_sees_everything_that_waits_once.py` calls `accounts._ask_to_join` one argument short (`door` came in before `locked`): three of its tests error on the trunk at f189467bf, before this branch. live: 3 tests, the same on an untouched export of that commit. Not the unit's file | fixed: 901cc004a, the fixture passes a door; behind it the overview's People card unpacked five of an event's seven values and answered an error, fixed in the same commit (the test failed on the old card) |
