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
| 6040 | 2026-12-28 tagpup-security-reviewer on env-build | wrong: the elevated environment build still runs code the service's account chooses. `uv pip sync` (tagpup/deploy/environments.py:163) has no `--no-build` and reads its lock from `<app>\envs\<digest>\lock.txt` (written at :161, re-read by uv at :164), itself read from `<app>\versions\<name>\locks\<variant>.txt` (scripts/install_app.py:585) after `release.take` checked the zip: both folders that account writes. A lock rewritten in either window to `--no-index`, `--find-links file:///...`, `evil==1.0 --hash=sha256:<its own>` naming an sdist makes uv run the sdist's build backend as Administrator (run in a scratch home with uv 0.11.24: the backend's marker was written). The module's claim "a lock changed while it is read cannot be installed under another's name" does not hold against that account. Fix: `--no-build`, and uv handed the lock bytes the installer checked (read from the checked zip, written where only administrators write). live: 0 (no service installed anywhere) | open |
| 6041 | 2026-12-28 tagpup-security-reviewer on env-build | wrong: the elevated build writes wherever `<app>\envs\<digest>` points when uv gets there: the service's account can replace the folder with a junction after `shutil.rmtree` (environments.py:155) or between the uv steps; `uv venv`, `open(lock.txt)`, `pip sync --prefix` and the ready mark follow it (verified: `uv venv` creates a venv through a junction to an empty folder; `shutil.rmtree` raises a bare OSError, not EnvironmentRefused, on a junction left before the build). A swap to `<Tools>\python\cpython-3.11.9-...` would put the lock's packages into the base interpreter every later elevated run uses. Fix: the installer builds a new lock's environment in a folder only administrators write and moves it into `envs` when ready, one place: `environments.environment`'s build folder. live: 0 (no service installed anywhere) | open |
| 6095 | 2026-12-29 tagpup-security-reviewer (verifying host-tools-set) | low: tests/test_the_server_installer_runs_once_and_repairs.py (the release it builds, about :359) leaves its `installer_release_*` folder in %TEMP% after every run, about 2.4 MB each. live: 65 (counted 2026-12-29 in this PC's %TEMP%, dated since 2026-12-27) | open |
| 6097 | 2026-12-30 tagpup-security-reviewer (sweep of the service-installs-itself plan) | wrong: the host's LocalSystem refusal (tagpup/deploy/host.py:470) runs only after START_PY has imported the code that `code.txt` names under `<app>`, a folder the service's account writes, so a service registered as LocalSystem runs that account's code as SYSTEM before it refuses. Unit SI3 (docs/plans/server-install-and-updates.md, "The service installs itself"): the bootstrap `start.py` in `<Tools>\host` refuses on an allow-list, asked in-process, before it opens anything under `<app>` (second fix of #6047: the single place is the one refusal function in tagpup/deploy/host.py that start.py calls; guarded by tests/test_the_host_keeps_the_server_running.py, SI3's allow-list table) | open |
| 6098 | 2026-12-30 tagpup-security-reviewer (sweep of the service-installs-itself plan) | wrong: the elevated installer opens files under `<home>` and `<app>`, which the service's account may write, and such an open can be redirected (a junction to `\RPC Control` and an object link to a pipe the account serves hands it the administrator's token; a junction to a share hands out NTLM): scripts/Install-TagPup.ps1:472-480 (machine.json), :121-122 via :621 and :646 (the servers' record), :625 (the room ask), :645 (current.txt); scripts/install_app.py:543, :741, :751. Unit SI5: the elevated run opens nothing under `<home>` or `<app>` (second fix of #6047: the single place is tagpup/deploy/install.py, run only by the service's account; guarded by tests/test_the_server_installer_runs_once_and_repairs.py, SI5's junction-canary case) | open |
| 6099 | 2026-12-30 tagpup-security-reviewer (sweep of the service-installs-itself plan) | wrong: WinSW run elevated (install, stop, status) appends its log under its `logpath`, `<app>\service` (scripts/install_app.py:701), a folder the service's account writes, and install_app.py:783-790 tells the administrator to run `TagPup.exe install`, which registers the service as LocalSystem. Units SI3 (the sentence and HOST_BY_HAND under `<app>` go) and SI6 (the service registered, stopped and removed through the service manager, never WinSW elevated) (second fix of #6047: the single place is tagpup/deploy/install.py, run only by the service's account; guarded by tests/test_the_server_installer_runs_once_and_repairs.py, SI5's junction-canary case) | open |
| 6100 | 2026-12-30 tagpup-security-reviewer (sweep of the service-installs-itself plan) | wrong: `tools.json` (tagpup/deploy/host.py:164 `put_tools`, :169 `read_tools`) is written elevated under `<app>`, and a file the service's account can rewrite names the PATH the server's programs are found on. Unit SI3: `--tools` is passed in the XML in `<Tools>\service`; TOOLS, `put_tools` and `read_tools` go (second fix of #6044: the single place is the XML in <Tools>\service that install_app.py --service writes; guarded by tests/test_the_service_is_set_up_for_winsw.py) | open |
| 6101 | 2026-12-30 tagpup-security-reviewer (sweep of the service-installs-itself plan) | wrong: a release install writes `TagPup CLI.cmd` (scripts/install_app.py:138, :493) and `Start TagPup host.cmd` (:785) into `<app>`, files the service's account can rewrite and an administrator double-clicks; and the release's CLI launcher names the install's environment, not the version current.txt names (:127), so an update with a new lock leaves it on the old one. Unit SI1: a release install writes no launcher (second fix of #6047: the single place is tagpup/deploy/install.py, run only by the service's account; guarded by tests/test_the_server_installer_runs_once_and_repairs.py, SI5's junction-canary case) | open |
| 6102 | 2026-12-30 tagpup-security-reviewer (sweep of the service-installs-itself plan) | wrong: the elevated `install_app.py --release` run by scripts/Install-TagPup.ps1 writes and removes by path under `<app>`, which the service's account may modify, so a junction it swaps in steers an administrator's write or delete (observed on prep-host-tools-envs): scripts/install_app.py:493-509, :669; tagpup/deploy/release.py:376, :429; tagpup/deploy/environments.py:149. Unit SI5: the installer stops running an install; the environment, the versions and their removals are the service's account's alone (SI1's one install path) (second fix of #6047: the single place is tagpup/deploy/install.py, run only by the service's account; guarded by tests/test_the_server_installer_runs_once_and_repairs.py, SI5's junction-canary case) | open |
| 6103 | 2026-12-30 tagpup-owner-integration (sweep of the service-installs-itself plan) | low: an update never prunes nor asks room: `to_remove` is asked only at scripts/install_app.py:572 and `remove_unused` only at :597, and `updater._stage` asks no `environments.room`. user action: each update with a new lock keeps about 5 GB more on the server. Unit SI1: an update prunes and asks room through `tagpup/deploy/install.py` | open |
