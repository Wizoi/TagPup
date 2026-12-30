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
| 5979 | 2026-12-27 server-prep U4 | low: the host gives its server no PATH (the brief's allow-list: never PATH or PYTHON*), so a hosted server finds ffmpeg only in winget's folders under the service account's LOCALAPPDATA (config._winget_folders) and `gh` not at all: the update check (U5a, `release.attested_by`) then refuses every release with "gh is not installed", said on Admin. Needs a decision before U6: give the server the machine's PATH, or name gh's and ffmpeg's paths in machine.json. user action: the service runs the update check on the server (U5a under the host) | fixed: 8097c881d, 87bb191f2 (the host's server finds uv, gh and ffmpeg by a PATH of the tools folder's folders host\tools.json records, and System32; the installer puts each there from its pinned zip) |
| 5986 | 2026-12-27 tagpup-reviewer on U4 | low: adds to the builder's #5979 (no PATH for the hosted server): `uv` is missed too, and #5979 is larger than a low once U5b runs. With only host.FROM_WINDOWS set (run here read-only), `shutil.which` gives None for ffmpeg, uv, gh, nvidia-smi and taskkill. ffmpeg is still found on this PC through winget's folder under LOCALAPPDATA, so --check passes on the desktop rehearsal. tagpup/deploy/environments.py:124 runs `["uv", ...]` and release.py:261 runs `["gh", ...]` by bare name, so under the host every update check that reaches verify (gh) or a new lock (uv) fails. On this PC uv is in ~/.local/bin and gh in Program Files\GitHub CLI; neither is in a folder CreateProcess searches without PATH. On the server, ffmpeg installed anywhere but winget's per-user folder of the service account makes --check exit 4 and the host retry for good without starting anything. user action: the host runs the update check (U5a under U4), or the server's ffmpeg is installed machine-wide | fixed: 8097c881d, 87bb191f2 (the host's server finds uv, gh and ffmpeg by a PATH of the tools folder's folders host\tools.json records, and System32; the installer puts each there from its pinned zip) |
| 6014 | 2026-12-27 server-prep U6 | low: #5979 holds for uv too: `environments._uv` runs `uv` by name, and the installer keeps uv in `<tools>` (default Program Files\TagPup, since the review of U6), on PATH for its own run alone; and `uv venv --python 3.11.9` under the service finds the Python the installer put in `<tools>\python` only with `UV_PYTHON_INSTALL_DIR` (and `UV_PYTHON_PREFERENCE=only-managed`) set, as the installer sets them for its run, else uv downloads another into the service account's profile. The host's allow-list (`host.environment`) decides these with #5979's gh and ffmpeg. user action: the update check builds a new lock's environment under the service | fixed: 8097c881d, 87bb191f2 (the host's server finds uv, gh and ffmpeg by a PATH of the tools folder's folders host\tools.json records, and System32; the installer puts each there from its pinned zip) |
| 6040 | 2026-12-28 tagpup-security-reviewer on env-build | wrong: the elevated environment build still runs code the service's account chooses. `uv pip sync` (tagpup/deploy/environments.py:163) has no `--no-build` and reads its lock from `<app>\envs\<digest>\lock.txt` (written at :161, re-read by uv at :164), itself read from `<app>\versions\<name>\locks\<variant>.txt` (scripts/install_app.py:585) after `release.take` checked the zip: both folders that account writes. A lock rewritten in either window to `--no-index`, `--find-links file:///...`, `evil==1.0 --hash=sha256:<its own>` naming an sdist makes uv run the sdist's build backend as Administrator (run in a scratch home with uv 0.11.24: the backend's marker was written). The module's claim "a lock changed while it is read cannot be installed under another's name" does not hold against that account. Fix: `--no-build`, and uv handed the lock bytes the installer checked (read from the checked zip, written where only administrators write). live: 0 (no service installed anywhere) | open |
| 6041 | 2026-12-28 tagpup-security-reviewer on env-build | wrong: the elevated build writes wherever `<app>\envs\<digest>` points when uv gets there: the service's account can replace the folder with a junction after `shutil.rmtree` (environments.py:155) or between the uv steps; `uv venv`, `open(lock.txt)`, `pip sync --prefix` and the ready mark follow it (verified: `uv venv` creates a venv through a junction to an empty folder; `shutil.rmtree` raises a bare OSError, not EnvironmentRefused, on a junction left before the build). A swap to `<Tools>\python\cpython-3.11.9-...` would put the lock's packages into the base interpreter every later elevated run uses. Fix: the installer builds a new lock's environment in a folder only administrators write and moves it into `envs` when ready, one place: `environments.environment`'s build folder. live: 0 (no service installed anywhere) | open |
