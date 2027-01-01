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
| 6305 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R7, guard: the main session's no-launch line (`.claude/hooks/plan-first.mjs` LAUNCH_LIMIT, `.claude/hooks/context-budget.mjs` LIMIT) moves from 250k to 200k, so the handoff and `/clear` come sooner. Metric: main sessions peaking above 250k: 19 of 28 this window, 5 or fewer next. | queued |
| 6610 | 2026-12-31 worker (fix-6562) | low: two sentences still say a size in whole MB by their own copy, `megabytes` in web/tagpup/clip-convert.js (rounded) and in web/tagpup/bulk-words.js (rounded up, as the server's own sentence in tagpup/files/recycle_bin.py does), so a copy the Size line calls "18.0 MB" is "18 MB" as its conversion ends. Both count in 1,024, as web/common/sizes.js does. live: 2 copies; user action: Convert a clip, or delete photos from a share. Outside fix-6562's files. | fixed: clip-convert.js says a conversion's sizes by sizeSaid, as the Size line does; decided for bulk-words.js: its MB rounds up on purpose, as the server's own MB sentences in files/recycle_bin.py do, so the delete question and the server say one number (linux-install B2 rewrites both) |
| 6655 | 2026-12-31 | low: Integration: an absolute local path reaches a unit's history and the owner's pre-push check (`.githooks/pre-push`, a program outside the repository) refuses the merge's push, after the build, review and fix have been paid for. Three of seven security-page units were refused on 2027-01-01: two `Handoff:` commit messages named a scratch script by its full path under the user's profile (`.claude/agents/tagpup-worker.md` puts the handoff in the commit message, and a worker's scratch folder is under the profile), and a review's finding row in docs/findings_pending/ named a file by its full worktree path. The main session rewrote the three branches and merged them by hand. user action: any worker that hands off at the commit point, or any review row that quotes a file by the path its tool printed. Fixed: `.githooks/commit-msg` refuses such a message on every commit, `tools/add_findings.py` such a row, status or watch reason, and the worker's handoff paragraph says so; the tests failed on the old code first. | fixed: path-guard |
| 6656 | 2027-01-01 main (frontend run at the new year) | low: two page tests fail once the year turns. tests/frontend/view-page.mjs `syntheticDates` spans 1970 up to this year and pads to 61 with years that are not dates, so in 2027 the pad stops before 2099 and navigator.test.mjs "a keyword, a person, a month, and a year among the odd ones" finds no 2099 row; library-moves.test.mjs "the newest sync left it out of step" expects the label without a year, but in the first hour of a year an hour ago is last year and the label rightly says it ("Dec 31, 2026"). The page is right in both; the tests assumed the year they were written in. user action: run the frontend tests on or after 2027-01-01. | fixed: the fixture's years end at this year with the same four non-dates in any year; the label's expected date says the year when an hour ago is last year |
