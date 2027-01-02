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
| 6670 | 2027-01-01 linux-install L8 | low: the brief's "a key that lies on a volume's device" is read by `tagpup/core/sealing.py` as: the key file's st_dev equals its folder's, so a key kept as a file of a volume or of the image is refused and only a key mounted on its own (a compose secret at /run/secrets/tagpup-key) is taken. A decision of this unit, not copied from the plan: the main session or owner confirms the reading. user action: the owner puts the key file on the server as the install says. | open |
| 6828 | 2027-01-01 linux-install P1 | low: `.claude/hooks/merge-budget.mjs` counts a trunk merged into a working branch against the line budget (the page and test-file rules already skip such a merge, the line count does not), so a branch more than 1,200 trunk lines behind cannot merge origin/main; `Over budget:` does not pass it when the trunk adds more than it removes. P1 was rebased instead. user action: `git merge origin/main` in a branch that far behind. | open |
| 6835 | 2027-01-01 linux-install M3 | low: what the owner reads of a root's first sync on Linux names a share: the daily sync's run fails with `services/job_runs.py` FAILURES' words for SHARE ("A network share did not answer, so not every folder was looked at") before M3's sentence ("No sync had recorded the mounts under 1 root yet, so no row was removed; ..."), and the Activity page's `web/activity/sync.js` `notLookedAt` says "1 folder not looked at (a share not answering, a folder not listable, or a mount not confirmed)" from `folders_not_looked_at`, with the new count `roots_not_recorded` beside it unread. Neither file is M3's. user action: the first whole sync of a root on a Linux server | open |
| 6845 | 2027-01-01 worker on BT1 (linux-install) | low: the rule "wait for the thing itself, never for a time" was broken twice in the browser files (a loop of `page.wait_for_timeout` looks, tests/test_a_photo_opens_while_its_folder_s_thumbnails_load_in_a_browser.py; `networkidle` then a fixed wait, tests/test_finishing_a_gathering_in_a_browser.py), but tests/test_no_test_waits_a_fixed_time.py reads only `time.sleep`, a bare `sleep` and `Event().wait` as a loop's sleep, not `page.wait_for_timeout`, and nothing about `networkidle`. Reading `wait_for_timeout` in a loop as a sleep would fail 4 loops in 2 browser files no BT1 file (tests/test_a_gathering_s_cards_in_a_browser.py, tests/test_a_photo_never_analysed_says_where_to_start_in_a_browser.py); 29 `wait_for_timeout`/`networkidle` calls stand in 15 browser files, most a screenshot's frame. The guard waits for a unit that owns those files. live: 4 | open |
| 6846 | 2027-01-01 worker on BT1 (linux-install) | low: tools/run_tests.py records a process a file leaves as a leak after a settle of 1 s, so a Chromium process still ending on a busy machine is counted a leak of its file with every test passing (the stage end's run of 2027-01-01: 8 leak records naming no program, their command lines unreadable, none left at the run's end). BT1's Browser.stop now returns only once the driver and every Chromium process under it have ended, which takes the harness's side away; the runner's judgement by a time is outside BT1's files. user action: a stage end's run on a busy machine | open |
| 6848 | 2027-01-01 linux-install L7b | low: on Windows the service account has Modify on the installed folder's `versions\` (scripts/Install-TagPup.ps1:24, :525), the same exposure the container's app volume has, which L7b checks at every start in a container only: the owner decided "Container now, Windows later (Recommended)" (2027-01-01), so the host on Windows starts a version's files as they are, with no check of them against the release they came from. user action: code written under `versions\<version>\` by a process running as the service account (a defect in a served route that writes a file) persists across a restart, and the next start runs it. Each installed version now keeps its release zip and attestation bundle beside it on Windows too (`install.install`), so the Windows unit can ask the same check (tagpup/deploy/attestation.py `refusal`) with a trust root an administrator writes. Open for a Windows unit of its own. | open |
| 6850 | 2027-01-01 linux-install L7b | low: in a container the updater downloads a release whose lock is not the image's before the install refuses it, "needs a newer image" (`tagpup/deploy/updater.py` `_first_that_opens`, not this unit's to change): the zip is fetched, then refused before anything is checked or written. The lock's hash is in the release's release.json beside the zip, so the updater could ask before it downloads the zip. user action: an update to a release whose lock changed, in a container (the locks changed in 3 commits since 2026-10-01, `git log --since=2026-10-01 -- locks/`). | open |
| 6851 | 2027-01-01 linux-install L7b | low: a container whose version is refused at its start with no version before it kept stops idle, said (`TagPup <v> is refused at its start: <why>. No version before it is kept to start in its place, so nothing was started`, then "stays stopped until its container is stopped or restarted, once what stopped it is put right"), and names no way to put it right: no server runs, so there is no Update page. user action: a restart after a file in the app volume changed, the last update having run steady (its `previous` cleared). The remedy (pull the image again, or remove the app volume so the image's drop is installed) belongs in L9's docs/CONTAINER.md. | open |
| 6858 | 2027-01-01 tagpup-security-reviewer on L7b | wrong: the start's check does not stop persistence across a restart through the model files, which stay in the app volume unchecked. `host.environment` (tagpup/deploy/host.py:244-245) sets `HF_HOME` and `TORCH_HOME` to `<installed>/cache/...`, written by the uid the server runs as, and `attestation.refusal` holds only `versions/<name>` to its zip. The checked server then loads them: `torch.jit.load` of `TORCH_HOME/checkpoints/scrfd_10g_*.pt` (tagpup/ml/scrfd_adaface.py:260; PyTorch's security policy says never to load untrusted TorchScript), and open_clip 3.3.0's `torch.load(..., weights_only=True)` of a `.bin` when the cache holds no `.safetensors` (open_clip/factory.py:164), on torch 2.5.1 (locks/linux-cpu.txt:1332), the last release with CVE-2025-32434 (code run by a `weights_only=True` load; fixed in 2.6.0). Adversary: the process L7b names (code running as the uid through a defect in a served route); scenario 5 of the assets (the PC) and the unit's own. Attack: it replaces the hub snapshot's weights with a crafted `open_clip_pytorch_model.bin` (the safetensors file removed) or a detector `.pt`; after a restart every file of the version equals its zip, the start passes, and the first Suggest or index loads the file. I read this from the code and ran no exploit. Stopping line: none. Guard: none. The module's sentence "It stops persistence across a restart only" (attestation.py:26, host.py's doc) is not true while this holds. Fix: the one place is `host.environment`'s container arm with `attestation.Image`: the model files come from the image, read-only (or `refusal` holds each to a hash the image names), with a test that a weight file changed in the volume is refused or never read. | open |
| 6862 | 2027-01-01 linux-install W2 | low: `account.WindowsFacts` defaults groups, privileges and the domain role to none and False only so that a caller naming two facts keeps working: `tests/test_a_release_is_installed_whole.py` passes `facts=(VIRTUAL_ACCOUNT + "1-2-3", False)` to `install.install`, a file not W2's. Passing a `WindowsFacts` there would let the defaults go and every caller name the domain role. user action: none, a test's stand-in only (live: 1 caller). | open |
