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
| 6191 | 2026-12-30 main session (the public address found dark) | low: on this install the two Tailscale nodes that serve the public and private addresses stop at any Windows session change or sign-out and start again only at the next logon, and nothing tells anyone: the public address was dark for about 31 hours (2026-12-29..30) before a person noticed. The cause (start the nodes at boot, restart them on failure) is the deployment's, outside this repository, scheduled by the owner; detection is docs/plans/door-hardening.md unit DH11 (an alert when the public address stops answering), which closes this row. live: 1 (31 hours dark, 2026-12-29..30) | open |
| 6301 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R1, guard: `tools/add_findings.py` refuses a `data`/`wrong` row saying "second fix of #N" when #N is itself a second fix, or when another row already cites "second fix of #N": the chain stops until the plan names one owner of the rule (this window 8 rows said "second fix of #6047"). Metric: rows citing an already-cited "second fix of #N": 7 this window, 0 next. Test against the ledger's real #6047 chain shape. | queued |
| 6302 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R2, guard: Convert and Make smaller keep the original when a field the clip reader read on the original is missing from ffmpeg's copy (#5708: two clips lost their camera, lens and location boxes for good), compared in the one replace step every clip writer goes through (Media's). A scenario test over the box layouts of the owner's cameras, each captured as a fixture first. Metric: `data` rows the owner finds: 1 this window, 0 next. | queued |
| 6303 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R4, guard: at the commit point (175k of context) a worker's hook stops the run: it commits, writes a handoff note on its branch and reports, and the tagpup-stage workflow relaunches the unit fresh from the note; the same for a tagpup-orchestrator run at 150k (27 of 39 runs passed 150k). Metric: tokens in worker runs past the commit point: 970M this window (67 of 395 runs; 792..2,376 USD), under 400M next; orchestrator runs past 150k: 27 of 39, 5 or fewer. | queued |
| 6304 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R5, delete: `.claude/agents/tagpup-owner-integration.md` is 108,072 bytes (the other agent definitions 856-24,548); cut it under 25,000, its contract table moved to a doc it opens when a review needs it. Read by 112 runs, 1,623 calls this window (147.6M tokens; estimate about 44M of them the charter re-read). Metric: the charter's bytes, under 25,000; integration tokens a run 1.32M, under 0.8M. | queued |
| 6305 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R7, guard: the main session's no-launch line (`.claude/hooks/plan-first.mjs` LAUNCH_LIMIT, `.claude/hooks/context-budget.mjs` LIMIT) moves from 250k to 200k, so the handoff and `/clear` come sooner. Metric: main sessions peaking above 250k: 19 of 28 this window, 5 or fewer next. | queued |
| 6306 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R8: the whole suite runs on this PC once at each stage end, on the merged trunk (the tagpup-stage workflow's end check, which today runs `--fast` + node); `tools/run_tests.py` MAX_JOBS (4, from the 2026-12-10 exhaustion) raised to what the 12-job run measured safe (744 files, 716 s, no ceiling hit, 2026-12-30); GitHub's per-push run dropped, its nightly run of the trunk kept as the safety net, and a release built after a green nightly (`.github/workflows/release.yml`, which today waits for a per-push `tests` run). Metric: a stage's end check, 65-85 min on GitHub this window, 15 min or less next. | queued |
| 6308 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R11: `tools/retro_metrics.py` names every agent type in TOKENS BY AGENT TYPE (the security reviewer, 74 runs, and the orchestrator, 39 runs, 173.9M tokens, are lumped in "other", 11.0% of all tokens) and counts, per agent type, the `wrong`/`data` rows whose Found names it (the yield of a review). Metric: "other" share 11.0% this window, 0 next. | queued |
| 6309 | 2026-12-30 retro 2026-12-30 (owner) | work: retro action R13, guard: `tools/affected_tests.py` always names the guards that scan the tree's text (machine names, fixed waits, the test map, lint), which no import reaches, so a build and its reviewers run them. Five trunk commits this window fixed such a guard's failure after the merge (4597836c8 a wait loop; c4592f6f7, f40e3847a, 2fe9c6025, b6949731f the machine-name guard). Metric: trunk commits fixing a text-scanning guard after a merge: 5 this window, 0 next. | queued |
| 6311 | 2026-12-30 fix round on R7 | low: `.claude/agents/tagpup-orchestrator.md:55` still says `plan-first.mjs` refuses a worker launch from the orchestrator's own context "past 250k tokens"; `LAUNCH_LIMIT` is 200000 since R7 and `plan-first.mjs` judges a subagent's launch by the same line. An orchestrator reading its definition expects 50k more room than it has. live: 1 (counted in 93f55eaed by `git grep 250k`). Fix: the line says 200k, or names `LAUNCH_LIMIT` without a number. Not edited here: an agent definition, outside this fix round's brief. Confidence: confirmed. | open |
| 6312 | 2026-12-30 tagpup-reviewer on R9 | low: the rule's instruction line did not land with the unit. The diff 83dd5bc59..52e466b7b touches only `.claude/hooks/merge-budget.mjs` and `tests/frontend/merge-budget.test.mjs`; docs/retros/2026-12-30-installer-admin-and-cost.md section 7 says "The guards' own lines (R1, R4, R7, R9, R13) ... land with their units". CLAUDE.md:176 still reads "Each branch removes at least as many concepts, shims or tests as it adds, or says why" with no owner and no guard named, against its own header ("a rule a guard enforces is one line naming its owner and its guard"); a grep for `Tests added` finds no instruction file, only the hook, its test, DECISIONS, findings and the plan. user action: any merge of a branch that adds a test file; the author first learns the line exists from the refusal. Confidence: confirmed (grep, diff stat). | open |
| 6313 | 2026-12-30 tagpup-reviewer on R9 | low: the stage's merge step is not told about the line, so the reason is written by an agent that did not write the tests. `.claude/workflows/tagpup-stage.js:103-106` (mergePrompt) lists what the merge message carries ("the plan, `Unit: <id>` and the findings closed") and nothing about `Tests added:` / `Lifted:`; `.claude/agents/tagpup-worker.md` (line 117 names the hook only for #5383) does not ask the worker to report which test file it lifted or why it added one. user action: a stage unit whose branch adds a test file net: `git merge --no-ff <unit>` in the merge worktree is refused by `reasonToBlock` (merge-budget.mjs:120-127), and the merge agent, reading only the refusal, types a `Tests added: <reason>` of its own to get through, the routine-line pattern #5060 recorded for `Over budget:` (20 of 98 merges). The metric (+93 -> +20 or fewer) is then not held by the guard. Fix belongs in the worker's report (it names the line) and mergePrompt (it copies it). Confidence: likely (read from the prompt text; no stage run observed). | open |
