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
| 6672 | 2027-01-01 linux-install L8 | low: docs/SERVER_SECURITY.md still says a connected account's tokens are sealed with Windows DPAPI in `tagpup/core/dpapi.py`; the module is now `tagpup/core/sealing.py` and seals by a key file off Windows. Not this unit's file (the security page's). live: 1 line. | open |
| 6797 | 2027-01-01 linux-install L7 | low: `tagpup/config.py:167` still spells a program's file itself (`name + (".exe" if os.name == "nt" else "")`), the one spelling of it outside `deploy.program_file` in the product; L7's files are only deploy's, and config may not import deploy (tests/test_layers.py), so the rule has two writers until its owner says which. live: 1 spelling (grep of tagpup/ 2027-01-01). | open |
| 6799 | 2027-01-01 tagpup-reviewer on L7 | wrong: the plan gives L7 a refusal that is not built and not recorded. docs/plans/linux-install.md:226-230: "The app volume is writable by the running uid (the updater installs there), so code in it persists: at every start the host re-checks the installed release's files against its `release.json` hashes and refuses one that differs, in a sentence, falling back to the previous release as a failed start does (L7)". `tagpup/deploy/host.py` at a06746505 holds no such check (`grep -n "release.json\|manifest\|hashes" tagpup/deploy/host.py` -> nothing; `Host._start` runs only `--check` then the server), the unit's I90 text in tests/owners.py does not list it, and docs/findings_pending/li-l7.md (#6796, #6797) does not mention it. It also cannot be built as written: the release.json a version folder holds carries only the locks' hashes (`scripts/build_release.py:162-169`: format, version, commit, schema, locks, min_host), no hash of a code file. Scenario: a file under `<app volume>/versions/<name>/tagpup/` is changed after install (the volume is writable by TagPup's uid by design); the container restarts; the host starts that code with no sentence, where L9's docs/CONTAINER.md is planned to say it is refused. Either the check is built (and the manifest gains the files' hashes, a release-format change that is the owner's) or the plan line is struck by a decision before L9 cites it. Confidence: confirmed that it is absent; the severity is the plan's own security claim. | open |
| 6801 | 2027-01-01 tagpup-owner-integration on L7 | wrong: a rule the plan gives to L7 is not built and no row says so. docs/plans/linux-install.md:228-230 ("The container"): "at every start the host re-checks the installed release's files against its `release.json` hashes and refuses one that differs, in a sentence, falling back to the previous release as a failed start does (L7)", the plan's answer to the app volume being writable by the running uid (code in it persists). In the diff `tagpup/deploy/host.py` gains no such check: `Host.run` -> `_start` runs the version's own `--check` and starts it; the module's doc still says "A version with a file changed is no install's to mend ... it is started" (host.py:32-34); host.py uses hashlib only for the service SID (:276); `release.json` holds hashes of `locks/` alone (`scripts/build_release.py:167`), so there is nothing to compare a code file with. Scenario: in the container a file under `/app/versions/<tag>/tagpup/` is replaced (a program that reached the volume, or a bad disk block); at the next start the host starts that version with no sentence and no rollback, while L9's docs/CONTAINER.md is planned to say it is refused. `docs/findings_pending/li-l7.md` records two lows and not this. Either it is built here with its scenario (a changed file: refused, said, the previous release started), or the owner decides its unit (it needs per-file hashes in release.json, a release-shape change: a one-way question for the human owner) and the plan's line is changed in the same merge. Confidence: confirmed (absence read in the diff and in host.py at a06746505). | open |
| 6808 | 2027-01-01 tagpup-security-reviewer on L7 | wrong (R4/R5 persistence, asset 5): the plan gives L7 a control that is not built and has no findings row: "at every start the host re-checks the installed release's files against its `release.json` hashes and refuses one that differs, in a sentence, falling back to the previous release as a failed start does (L7)" (docs/plans/linux-install.md, "The container"). `tagpup/deploy/host.py` holds no such check (`host_differs` compares only the host's own files), and `bootstrap` still imports the host found in the app volume in place of the image's when its CODE names a newer version, a volume the running uid writes. Attack: anything that once writes as TagPup's uid (a defect in a served route, another container given the volume) rewrites `versions/<v>/tagpup/...` or `host/`, and the next start runs it, at the local door's trust, for good. Stopping line: none; guard: none. The only record is a handoff commit message (ab3326476), which says why: release.json hashes `locks/` alone, and a manifest in the same writable volume proves nothing against that uid. That reason is sound, so the plan's sentence cannot be met as written. Fix: the owner's question below is answered first; then one place, `deploy/host.py`'s start, checks each version's files against per-file hashes `scripts/build_release.py` writes, anchored on a value the uid cannot write (the image, or the attested zip's hash kept outside the app volume), and the plan's line is corrected to what is built. Question for the owner: is an app volume whose code the server's own uid can replace accepted until that anchor exists (recommendation: no release of the container before it, since L9's docs/CONTAINER.md would otherwise promise a check that is not there). | open |
| 6828 | 2027-01-01 linux-install P1 | low: `.claude/hooks/merge-budget.mjs` counts a trunk merged into a working branch against the line budget (the page and test-file rules already skip such a merge, the line count does not), so a branch more than 1,200 trunk lines behind cannot merge origin/main; `Over budget:` does not pass it when the trunk adds more than it removes. P1 was rebased instead. user action: `git merge origin/main` in a branch that far behind. | open |
| 6835 | 2027-01-01 linux-install M3 | low: what the owner reads of a root's first sync on Linux names a share: the daily sync's run fails with `services/job_runs.py` FAILURES' words for SHARE ("A network share did not answer, so not every folder was looked at") before M3's sentence ("No sync had recorded the mounts under 1 root yet, so no row was removed; ..."), and the Activity page's `web/activity/sync.js` `notLookedAt` says "1 folder not looked at (a share not answering, a folder not listable, or a mount not confirmed)" from `folders_not_looked_at`, with the new count `roots_not_recorded` beside it unread. Neither file is M3's. user action: the first whole sync of a root on a Linux server | open |
