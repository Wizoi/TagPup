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
| 5838 | 2026-12-25 GitHub run 51755816234 | low: `tests/test_a_clip_renamed.py` line 114 (`test_a_clip_the_patch_cannot_place_keeps_its_name_and_the_photo_beside_it_is_renamed`) failed once: the listing held 'Harbour Day - 2.jpg' where 'Harbour Day - 1' was expected. It passed run again alone. The cause was not chased; #2684 and #4153 are other matters. user action: none, a test that failed once on GitHub. | open |
| 5840 | 2026-12-25 admin-redesign closing run | low: My account says "at the public door" under a card that says "Add a phone for the public address": two words for one thing on one page (`web/signin/account.html`; `web/workbench/person.js` 129 and `users.js` 468 say address beside `doorName`'s door). Not one helper's change: `web/common/doors.js` says door, and so do the events' texts the server writes (`tagpup/services/accounts.py`), which `users.js` matches, and Settings' and Sign-in's labels (`settings-here.js`, `signin.js`). user action: opening My account after signing in at a public door. | fixed: 8a048837f (address-wording): what a person reads says address (DECISIONS 2026-12-25), in web/common/doors.js and accounts.door_words; names in the code keep door |
| 5842 | 2026-12-25 main session, after installing the admin redesign | wrong: a test file run alone from the main checkout (`python -m unittest tests.test_roots_ingress_keys_cover_the_routes`) upgraded the owner's live accounts file from version 6 to 7 at 02:48, 55 minutes before the version that reads 7 was installed at 03:43. The running server refused the file for that time ("the accounts file is of version 7, not 6" in tagpup_web.log), so nobody could have signed in. The test builds the web app without a home of its own; `tools/run_tests.py` gives each file one, plain unittest does not, and building the app calls `auth.open_accounts` at every door, which upgrades the file in the default data folder (TAGPUP_REMOTE_HOSTS is not needed for it: corrected 2026-12-25). tests/test_tests_have_homes_of_their_own.py does not see it, since the file names no shared path. Not checked: which other test files build an app the same way. The one place to own it is what every test imports or starts through, not each file. user action: any test file run by `-m unittest` in the checkout while a trunk with an accounts migration is not installed | fixed: 9d6a9f460 (tests-own-home): a test run nobody gave a home is given one by tests/__init__.py or refused by tagpup.config.home; tests/test_tests_have_homes_of_their_own.py starts one in a copied checkout each way and its older accounts file is untouched |
| 5846 | 2026-12-25 owner, using the installed app | wrong: "Review folders" under Needs attention leaves Admin for the Faces page, on whatever person's question that page opens with, and lays the folders dialog over it (`tagpup/web/activity_routes.py` `_review_url`, `/faces/?review=1`; `web/faces/review.js`). The folders have nothing to do with faces, and Libraries' own row lists them but can neither include nor ignore one. user action: pressing Review folders in Needs attention. | open |
| 5847 | 2026-12-25 owner, using the installed app | wrong: the dialog of folders to review shows nothing until every folder of the library has been walked again (`/api/sync/review`, `tagpup.services.sync.review`): still walking after 2 minutes on the owner's largest library, whose whole walks take 35 to 60 s, for a list of 2 folders. The server keeps the newest walk's list already, for the count beside the button (`sync.remember_review`, `waiting_for_review`), and does not show it. second fix of #5773: the single place is the newest walk kept by `tagpup.services.sync`, which the count reads already and the list should read too; guarded by tests/test_the_folders_to_review_have_one_source.py (to be written with the fix): the list and the count come from one source, and opening it walks nothing first. user action: pressing Review folders. | open |
| 5848 | 2026-12-25 owner, using the installed app | wrong: the graphs of Admin's Resources tab cannot be read as high or normal (`web/activity/resources.js` `graph`): the vertical axis has no numbers, only "top 50" beside the title; nothing shows the ceiling or where it warns; and an event (a test that left a process, Windows out of ports) is drawn as a full-height bar in every graph, which reads as a reading at its peak. The week's most TCP held was 35 of a ceiling of 2,000, and the graph draws it near the top. user action: opening Resources. | open |
| 5849 | 2026-12-25 after-admin, address-wording | low: `tests/test_a_gathering_saved_and_finished_at_its_step_4.py` `test_one_write_refused_...` can fail under load: the first press starts the folder's index, and the second press is answered 409 "The folder is being indexed" when that index has not finished. Seen once in a `--fast` run (4 processes), passed on its re-run; the test does not wait for the index. user action: none, the refusal is the product's own answer | open |
| 5851 | 2026-12-25 tagpup-reviewer on address-wording | low: `web/common/doors.js` named two old shapes but the live file holds a third, `the admin, at door public` / `the admin, by password at door public` (8 of 80 events), which read "at public address" without "the". live: 8 | fixed: the arm names `at door (remote\|public)` -> `at the <words>`; fails on the old code (scenario in test_the_admin_manages_a_person_in_a_browser, and dom-output.test.mjs "an event kept as it was written") |
| 5855 | 2026-12-25 tests-own-home, build | low: a test file run directly (`python tests/<file>.py`), or by a discover without `-t .`, that makes no home still reads the user's own folders beside the home: `tagpup.resource_records.folder()` and `tagpup.launcher.folder()` fall back to %LOCALAPPDATA%\TagPup without asking `tagpup.config.home()`, so the refusal of #5842 does not reach them. user action: `python tests/test_run_tests_keeps_failures.py` in the checkout reads the owner's ceilings (the plan's audit names it and test_coverage_map; read only, nothing written was seen). A refusal there would be asked in those two functions | open |
| 5856 | 2026-12-25 tests-own-home, build | low: a test that runs the CLI through click's CliRunner, run directly with no home, fails with `1 != 0` and not with the refusal's sentence, which click keeps in `result.exception`: nothing of the owner's is opened, but the reader is not told the command to use. user action: `python tests/test_reindex_keeps_face_decisions.py` (2 of its 3 tests); by `-m unittest tests.<file>` or `tools/run_tests.py` it passes | decided: left as it is. Nothing of the owner's is opened, only the reason is hidden by click's runner, and only in a file run as a program: the documented ways (-m unittest tests.<file>, tools/run_tests.py) give it a home and it passes |
