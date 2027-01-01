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
| 6756 | 2027-01-01 linux-install M1 (worker) | wrong: on Linux a root on a network or FUSE filesystem is "refused" only at removal (`shares.not_confirmed` gives `REMOTE_SENTENCE`, `sync._removable` removes no row under it, the sync logs the sentence). It is still added as a root and walked, and off Windows every look is made at once (`shares._look` bounds only a Windows share or mapped drive), so an NFS or SMB root that stops answering hangs the sync's walk (`images.stamps_under`) with no deadline. user action: adding a folder on an NFS mount as a root on a Linux server. live: 0. Needs a refusal where a root is added (the roots service) and before the walk (`sync._scan`), outside M1's files; `shares` holds the one reading of a folder's filesystem kind (`_on`, `_remote`) for both, and for L7's refusal of a home on a network or FUSE filesystem. | open: M2's (the plan's unit for a root on a remote mount); M1 removed its REMOTE_SENTENCE arms, and `tagpup/core/mounts.py` `remote(kind)` is the one reading of a filesystem's kind for M2 and L7 |
| 6769 | 2027-01-01 tagpup-owner-files on M1 | data: the first whole sync on a Linux server is the one sync the remembered mounts cannot guard, and for a library moved from Windows it is the catch-up sync of the first start. `tagpup/services/sync.py` `_sync` records a mount only after an applied whole sync confirmed it (`mounts_seen.record`, after `result.ok`), and `_mounts_not_confirmed` holds back only a point the table names or the file remembers. Scenario: a library moved to the Linux server with its rows (the largest holds 60,390 photos and 176,087 faces, counted 2026-12-09), its root bound into the container as one volume or placed on a host; the year 2025 dataset is not mounted at the first start; the mounts file is not there, the table has no line under the root, the rows under the empty `2025` folder are missing, the root is confirmed by a file of another year, the second walk agrees, and they are removed with their named faces (one undoable change). No writer on Linux made those rows, so no earlier sync could have remembered the mount; the same holds for a dataset added and indexed (`jobs/indexing` records no mount) and not mounted at the next start before any applied whole sync. The branch says so itself in the invariant row it adds to `.claude/agents/tagpup-owner-files.md` ("Not held: a dataset never mounted at any sync's look (a first sync before it is mounted)") and F25's text is worded to it, but no findings row carries it and #6755 is closed fixed. Not mine to decide (anything automatic on the owner's rows): the owner's choice between accepting it with a line in docs/CONTAINER.md for the first start, or a whole sync on Linux that removes nothing while the home has never recorded its mounts (the first applied whole sync only records). Evidence: read of `_sync`, `_mounts_not_confirmed`, `_removable`, `_gone_again`; `tests/test_a_mount_under_a_root_not_confirmed.py` starts every held-back case from a first sync with the dataset mounted. live: 0 (no Linux library); user action: F25, the server's first start on Linux before a year's dataset is mounted. Confidence: possible (not run on Linux; the catch-up sync taken as whole and applied, as F25 states). Second fix of #6742: the single place is `services/sync.py`; guarded by tests/test_a_mount_under_a_root_not_confirmed.py. Plan: docs/plans/linux-install.md | open |
