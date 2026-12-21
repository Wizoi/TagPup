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
| 5411 | 2026-12-20 RH2 build | low: tagpup.ml.gpu.card_use reads who holds the turn through read_holder() -> folder(), which under test (the runner imports the tests package, so TAGPUP_NO_MODEL_WEIGHTS is set) makes a temporary folder of the runner's own: a look made a folder. tools/run_tests.py lists it for the next run (own_home.delete_after_exit) and registers own_home.forget_own_list at exit before gpu's removal, so a killed run's folder is deleted and a whole run leaves no list; the simpler shape is card_use reading the holder without making a folder (gpu is Views and AI's, not this branch's file). user action: every run of tools/run_tests.py. | open: a question for the Views and AI owner |
| 5420 | 2026-12-20 resource health RH3 | low: Windows' process table (Toolhelp32: pid, parent, image) is now walked in two places: `tagpup/core/resources.py` `process_table` (the sweep needs parents) and `tagpup/files/lock_owners.py` `running` (names only). The plan gives listing processes to `tagpup/core/processes.py`; RH3's brief allowed `resources.py` alone, so the walk was written there. live: 2 walks. Fix: move `process_table` into `processes.py` beside `_threads_of`, and have `lock_owners.running` read it (files may import core). | open: needs processes.py and lock_owners.py, not RH3's files |
| 5421 | 2026-12-20 resource health RH3 | low: the test run's holder record is named in two places: `tools/run_tests.py` writes `RUN_LOCK + ".holder.json"` and `tools/watch_resources.py` `run_lock_held` reads the same name (read rather than taking the lock: taking it even for a moment would make a run starting then wait). live: 2 spellings. Fix: `run_tests.HOLDER`, read by both. | open: needs tools/run_tests.py, not RH3's file |
| 5571 | 2026-12-20 connections-per-admin C2 fix round | work: the browser tests' page helpers in one tests module beside `Browser` (tests/test_a_stranger_sees_the_shared_page_in_a_browser.py): `answer` (ten copies, each routing this PC's door alone or two doors through their own test clients, so one helper taking the doors), `shot` and `press` (two copies each, tests/test_a_gathering_s_cards_in_a_browser.py and tests/test_the_admin_s_accounts_in_a_browser.py), every browser test importing them. A branch of its own: it touches ten browser tests of several owners. | queued |
| 5576 | 2026-12-20 TA1 build | low: on a phone at the private door Status is reached only by its address or Desktop view: a phone opening TagPup's desktop page is sent to the phone's page (web/common/phone-early.js), which has no rail and no Status link, so "on the phone, opening Status from the rail" (the owner's scenario in docs/plans/tailnet-admin.md) has no rail to open it from; the Status page itself answers and fits at 390x844 (tests/test_the_admin_at_the_private_door_opens_status_in_a_browser.py). A Status link on the phone's page is Views', not in TA1. user action: the owner opens TagPup on the phone at the private address. | open |
| 5590 | 2026-12-20 photo header alignment | low: the desktop page narrower than about 1000 px (its Desktop view on a phone, desktop=1, or a narrow window) runs the photo panel past the window's right edge: at 390 px #panel-content is 48 px wide at x=390, at 700 px the header's menu button and the details' fields are cut off. Present before the header change (before/photo-page-phone.png). user action: open Desktop view on a phone, or narrow the window to half a laptop screen. | open |
| 5592 | 2026-12-20 the owner, signing in on the phone at the public door | wrong: the admin has no way to sign in at the public door. There a password or Google is refused (accounts.ADMIN_BY_PASSKEY, `_passkey_only`, DECISIONS 2026-12-18) and only a passkey for the public name signs in, but no such passkey can be made: a passkey's site is the Host it is made at (auth.relying_party, each name its own site, ts.net a public suffix), the public door refuses a capped session's add (accounts.ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS), and the private door (8091) is never reached by the public name in the installed set-up (the Funnel node forwards that name to 8092), so the way #5580 kept open is not one a phone can take. The phone's passkey prompt finds none and offers a security key, which the owner read as a token they had no way to make. user action: the admin opens the public address on a phone and signs in. | fixed: 7353207aa (PP1: My account at the private address makes a one-time link and QR for the public address; the phone makes a passkey there, capped; I60 + browser test; installed 20261220-192652-7353207aa, both doors answer 401 not 503 after the accounts v5 upgrade) |
| 5596 | 2026-12-20 the Account tab's initial (worktree-agent-a652e8dc299fb3ec6) | low: the phone page (web/tagpup/mobile.html) never loads web/common/theme-early.js, so it wears the dark set even in a browser that chose Light, against DECISIONS 2026-12-07 ("every page wears theme.css's dark set unless this browser chose Light"); a screenshot with data-theme=light set by hand still renders dark, so some phone rules are dark-only too. user action: choose Light in Settings' This browser row on the phone (Desktop view), then open the phone page. | open |
| 5597 | 2026-12-20 the owner: "Why do I keep getting this ... Can't this be automated or simplified in some way?" | low: every way in made from a session older than RECENT_SIGN_IN (a passkey added, an email set, the Google client set or removed; accounts.signed_in_lately, SIGN_IN_AGAIN) is refused with "sign out and sign in again first", so the owner signs out and back in, losing their place, each time. The owner chose (2026-12-20, asked with three options) "Confirm in place (Recommended)": a 'Confirm it's you' box on the same page, the password or a passkey already theirs, after which the action carries on; the same protection (B-6, 2026-12-12). After PP1 (add-a-phone link, the same rule) merges: plan, security review, one unit. user action: open My account more than 10 minutes after signing in and press Add a passkey. | open: queued after PP1 |
