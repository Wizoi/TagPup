# Orchestration research, 2026-12-19

The owner asked how our main session + orchestrator + worker/reviewer pipeline compares with what practitioners who run
many Claude agents do, and what to borrow. Four research and analysis agents reported; a fifth combined them. The owner
approved every recommendation the same day ("Apply all of it"): they are in `.claude/agents/tagpup-orchestrator.md`,
`.claude/agents/tagpup-worker.md` and `.claude/workflows/tagpup-stage.js`. A probe the same day settled D3: a
background agent started by a subagent reports to the main session, not to the subagent, so the stage runs as a
workflow the main session launches (R1). D6 was not a defect: the quick reviewer runs on opus, cheaper than the full
reviewer's fable.

## Orchestrating Claude: experts vs us, what to borrow (2026-12-19)

Inputs: reports 0-3 here, the agent files, CLAUDE.md, OWNERS.md, plan-first.mjs. "Wait" = a unit idle between stages; "unit-minutes" = minutes summed over units.

## 1. Are we on the right track?

**Yes.** Our shape (a coordinator that never codes, one writer per unit in its own worktree, fresh reviewers, capped rounds, state in files, each mistake made a rule or guard) is where the experts converge; no source shows another shape landing more merged code per hour for one owner on one repo (report 2). We lose time to **waiting**: 40% of unit time (1,167 of 2,910 min) was idle, against 7% reviewing (report 3).

| Practice we have | Experts doing the same | Our evidence |
|---|---|---|
| Coordinator never codes | Yegge's Mayor, superpowers controller (Vincent) | 27 units in two days, each built by a worker |
| Fresh reviewer, not the author | Anthropic code review (https://claude.dev/blog/solving-code-review-at-anthropic/), Cognition, Kilo | Full reviewer: 5 wrongs alone, 2 more shared with owners |
| Round cap | Anthropic (3), superpowers | Second fix round on 3 of 27 units |
| Small units, one concern | Willison, Osmani | Conflicts plateau past ~25 lines (AgenticFlict): our cap costs little |
| State file, fresh runs | Huntley (https://ghuntley.com/ralph/), Anthropic harness | Hand-offs cost 3-8 min |
| Mistakes become guards | Hashimoto (https://mitchellh.com/writing/my-ai-adoption-journey), Boris Cherny, Every | commit-msg stopped the over-budget W4 merge |
| Batched tests, full suite nightly | Merge-queue practice | Merge agents spent 78% of their time testing before today's rule |
| Process kept small | Yegge's warning: Gas Town only built itself | Counted: 49 of 1,178 non-merge commits since 12-05 are process-only; 668 touch `tagpup/` or `web/` |

## 2. Recommended changes (ranked)

**R1. Each unit moves on its own, no stage barrier.** Foreground parallel Agent calls return only when the slowest does, so every unit waits for the slowest at each stage. First a 10-minute probe: does a *background* child notify the orchestrator when done (report 0 says the docs say yes; our file says no)? If yes, the orchestrator advances each unit on its own notification. If no, the main session runs one Workflow per stage with `pipeline()` (build; reviewer and owner in parallel; fix; quick review): only the main session can run a Workflow (https://code.claude.com/docs/en/sub-agents). *Touches:* orchestrator lines 87-90. *Evidence:* barrier wait ~600+ unit-min, half of all wait; Anthropic dynamic workflows (https://claude.dev/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code/). *Effect:* ~20 min less per unit at each stage boundary (sweep 1 measured 18-24). *Confidence:* strong on cost, moderate on mechanism. *One-way:* the Workflow route is the owner's (changes "main stays thin").

**R2. Launch on dependency, not on session.** A unit starts when its dependency merges; `/clear` is never on the critical path. *Evidence:* Batch A launched at 20:48 though unblocked at 18:24; ~142 min human idle on the critical path (report 3), partly forced by D1. *Effect:* up to ~2 h in that run (once measured). *Confidence:* moderate. *One-way:* no.

**R3. Merge as each quick review passes; bisect a red end-of-stage run.** The merge half is the owner's 2026-12-19 rule. Add: if the one `--fast` fails, `git bisect run` the failing file over the stage's merges and send it to that unit's worker. *Evidence:* three units waited 52-64 min for serial merges; Danjou's keep-main-gated rebuttal (https://julien.danjou.info/blog/steve-yegge-deleted-the-wrong-thing). *Effect:* ~50-60 min off the stage tail. *Confidence:* strong (merge), opinion (bisect). *One-way:* no.

**R4. Show it working before review.** A unit touching `web/` ends its build with the existing Playwright sandbox (`scripts/generate_screenshots.py`, `scripts/sandbox.py`) at desktop and phone width and reads the screenshots; every report carries executed output. *Touches:* tagpup-worker.md "Before you report". *Evidence:* the owner's walks found 12 wrongs no review did, all browser-visible (#5252-#5262, #5308-#5313); Anthropic: "show the output instead of saying it's done"; Boris Cherny: verification "probably the most important thing" (https://www.infoq.com/news/2026/01/claude-code-creator-workflow); Willison (https://simonwillison.net/2025/Oct/5/parallel-coding-agents/). *Effect:* estimate: about half of those 12 (on-screen error, 16 vs 17 count, off-screen menus, size toggle) caught before install, sparing units like Y1-Y6 (98-176 min each). *Confidence:* moderate. *One-way:* owner approves the step.

**R5. Fix rounds run affected tests only; fix the flaky file.** Fix and quick-review briefs: `tools/affected_tests.py` plus touched files, never `--fast` (the stage-end run covers it). Repair the file that fails in nearly every run and passes alone. *Touches:* worker.md (D4), orchestrator step 3. *Evidence:* fix agents spent 260 of 465 min testing; `--fast` ~400 s. *Effect:* estimate ~6 min per fix round, and a signal agents trust. *Confidence:* strong. *One-way:* no.

**R6. Record who found each finding; let yield shape the review chain.** 83 rows say only "review", the largest bucket, so whether the owner review pays cannot be settled yet. Resolution: **keep it** (it runs beside the reviewer, near-zero wall clock, and raised 2 wrongs nothing else did; mixed reviewers lifted critical-bug recall 61.3% to 66.2%, GitHub via report 2); drop any reviewer with no data/wrong after three stages; skip the quick review when the fix round fixed no data/wrong ("the change sets the tier", Anthropic). *Touches:* add_findings rows, orchestrator steps 2 and 4. *Effect:* estimate 5-15 min per low-risk unit. *Confidence:* moderate. *One-way:* skipping a review is the owner's.

**R7. Overlapping files are a true conflict.** Parallel stays default; two units on one file stack or wait. *Touches:* orchestrator lines 91-92. *Evidence:* 19.8% conflicts for concurrent agent PR pairs (arXiv 2607.04697); agent teams, "each teammate owns a different set of files" (https://code.claude.com/docs/en/agent-teams); Osmani (https://addyosmani.com/blog/code-agent-orchestra/). No count of ours. *Confidence:* moderate. *One-way:* no.

**R8. Restart beats a third repair.** A quick-review data/wrong gets a fresh worker briefed from plan and findings, stronger model. *Evidence:* Anthropic teams PDF ("starting over often has a higher success rate"); superpowers escalates; S4's rerun 60 min vs 136 (one case). *Confidence:* opinion. *One-way:* no.

**R9. Each run reconciles its state file with git first** (`origin/main`, worktrees, branch heads; git wins; nothing "in flight" at the final report). *Evidence:* Anthropic harness "get bearings"; superpowers ledger. *Confidence:* moderate. *One-way:* no.

## 3. What we do that the experts don't

- **Six domain owners**: keep, measured by R6; ours is two reviewers in parallel, not Anthropic's warned "panel of 5".
- **Process hooks**: keep; each came from an incident (#4200, #5059). Fix D1.
- **Every low closed with its work**: keep (owner); the reviewer's "by design" list keeps rows down.
- **CLAUDE.md**: counted 2,607 words, near Boris Cherny's ~2.5k tokens; keep guarded rules to one line.

## 4. Not recommended

- **Land Rush** (https://yegge.ai/essays/the-shape-of-things-to-come/): a red main reaches the owner's install.
- **Dropping the owner's review**: the owner's walks were our best wrong-finder.
- **Agent teams**: experimental, no worktree isolation, no nesting.
- **One implementer at a time** (superpowers): our cost is waiting, not conflicts; R7 covers the risk.
- **Voting review panels** (Every, Anthropic): diminishing returns after the third run (GitHub).
- **No worktrees** (Steinberger, Willison): the main checkout must stay clean for installs.
- **A hook refusing edits outside a worker's files**: no instance yet.

## 5. Defects found

- **D1, confirmed.** `plan-first.mjs` `main()` passes `payload.transcript_path` (the main session's `.jsonl`) to `sessionState`; `lastContext(file)` keeps only non-sidechain records (`context-budget.mjs` `contextOf`); `payload.agent_id` is ignored. An orchestrator's worker launch is judged on the **main session's** context and compaction, never its own, and told to `/clear`. `context-budget.mjs` `main()` already does it right (`subagentTranscript(..., agent_id)`, sidechain). Orchestrator line 47 ("refused an orchestrator at 260k") repeats the misreading.
- **D2.** Orchestrator lines 88-89 offer "one Workflow"; per the sub-agents docs, subagents never get it. Drop it.
- **D3.** Line 90, "a background child does not report back", is disputed (report 0) and is what forces the barrier: probe it (R1).
- **D4.** worker.md says both "`--fast` ONCE after your last code change" and "a change after a review runs only the files it touched"; fix agents' 56% test time says the first wins.
- **D5.** Orchestrator line 75 (a low "fixed at the merge") contradicts line 11 ("you do not edit product code"): name a small worker.
- **D6.** quick-reviewer.md says "cheaper model" but sets `opus` while the reviewer is `fable`: check intent.

---

## Appendix: Report 0: first research pass (2026-12-19), patterns vs tagpup-orchestrator.md

Evidence: hard numbers only for research-agent performance (Anthropic), merge-conflict rates of agent PRs, agent PR rejection reasons, one arXiv study on parallel subagents for one task (abstract only). No measured study of an orchestrator running parallel units in one session.

Patterns with strongest evidence (and whether ours has it):
1. Orchestrator + clean-context workers + full brief: Anthropic research system +90.2% over single agent; brief needs objective, output format, tools/sources, task boundaries; vague briefs -> duplicate work (https://www.anthropic.com/engineering/multi-agent-research-system). Duplicate PRs 23% of rejected agent PRs (arXiv 2601.15195). Ours: mostly; no output contract.
2. State outside context, checkpoint resume (Anthropic harness posts; obra/superpowers ledger "conversation memory does not survive compaction"). Ours: yes; no start-of-run check against git ("get bearings").
3. Writes single-threaded; parallel only on disjoint files (Cognition 2025/2026; Claude Code agent-teams docs "each teammate owns a different set of files"; spec-kit [P] = different files, no deps; superpowers never parallel implementers). Concurrent same-agent PR pairs conflict 19.8% (arXiv 2607.04697); conflicts rise with PR size (AgenticFlict). Ours: no file-overlap gate.
4. Independent skeptical reviewer (Anthropic harness-design: "Claude is a poor QA agent", talks itself out of issues; separate skeptical evaluator "far more tractable"). Cognition: coder and reviewer share no context; ~2 bugs/PR, 58% severe. Claude Code best practices: reviewer "will always find something", say skip style. Ours: partly; nothing on what reviewers are shown.
5. Fresh starts against drift (Cursor scaling-agents; arXiv 2611.33893). Ours: yes (175k checkpoint).
6. Tolerate small errors, one green pass (Cursor self-driving codebases: correctness before every commit made it "grind to a halt"; central integrator a bottleneck, removed). Ours: yes (merges back to back, tests once).
7. Stopping conditions, capped rounds (Building effective agents; superpowers "failure is structural"). Ours: yes.
8. Model per role, remove harness parts as models improve (Anthropic harness-design). Ours: yes (worker vs small, quick reviewer, Measure).

Failure modes + mitigations: telephone-game briefs (subagents write to files, pass references; superpowers generates briefs from the plan by script, "do not paste accumulated prior-task summaries"); merge conflicts (file ownership, serialized git; shared stash across worktrees); rubber-stamping (separate skeptical evaluator, "do not pre-judge findings for the reviewer"; self-preference bias arXiv 2606.20093 snippet only); premature victory (MAST "task verification"; agent-teams "the lead can stop early"; feature list checked start and end); orchestrator doing the work itself (agent-teams docs; superpowers "I'll fix it myself" skips review); runaway cost (Workflow caps 1,000 agent() calls, 16 concurrent, warn past 25; maxTurns); lost state (Workflow resumes same session only).

Proposed additions (ranked): 1 overlapping files = true conflict, serialize or stack (well evidenced). 2 reviewers get plan unit + BASE..HEAD diff, not the worker's report; no pre-judging; correctness not style (moderate). 3 start of run: reconcile state file with git log origin/main, worktree list, branch heads; git wins (well evidenced). 4 workers end with DONE / DONE_WITH_CONCERNS / NEEDS_CONTEXT / BLOCKED; findings by file path, never paraphrased (moderate). 5 no unit row "in flight" at final report (well evidenced). 6 bisect stage merges on end-of-stage failure (opinion). 7 no git stash (already a hook: no-git-stash.mjs). 8 split a stage into separate Workflows where an owner answer may be needed (vendor docs).

Where file is wrong: "parallel by default" true-conflict list omits overlapping files; "a background child of yours does not report back to you" contradicted by docs for interactive sessions (keep foreground, drop reason); "a low it finds is fixed at the merge" conflicts with "you do not edit product code yourself" -- name a small worker.

---

## Appendix: Report 1: expert practitioners vs our setup (research agent, 2026-12-19)

Sources mostly first-hand (Anthropic code-review post, dynamic-workflows post, "How Anthropic teams use Claude Code" PDF, Huntley, Willison, Hashimoto, Steinberger, Yegge, Ronacher, Vincent/superpowers skill file, Every, Osmani, Kilo). X would not load: Boris Cherny via InfoQ + howborisusesclaudecode.com aggregator (second-hand). Nothing substantive by Cat Wu. IndyDevDan, Thorsten Ball second-hand only. All numbers self-reported; only Anthropic's have before/after measurement.

Per expert:
- Boris Cherny (https://www.infoq.com/news/2026/01/claude-code-creator-workflow; https://howborisusesclaudecode.com/): ~5 local + 5-10 web sessions, each own checkout; by Mar 2026 "dozens of Claudes running at all times". /loop 5m /babysit shepherds PRs. Verification "probably the most important thing", quality "2-3x". CLAUDE.md ~2.5k tokens, every mistake a line. ~20 PRs/day (YC podcast summary https://engineeredintelligence.substack.com/p/how-the-claude-code-team-works); 10-20% sessions abandoned. Aug 2026 routine merged 180 of 388 autonomous PRs (46%, second-hand). Dropped plan mode on Opus 4.6+.
- Anthropic Claude Code team code review (https://claude.dev/blog/solving-code-review-at-anthropic/, Oct 2026): before PR Claude must "show the output instead of saying it's done", then fresh-context subagent reviews the diff; parallel bug-hunters + a voting group before a finding is posted; human approval by risk, "the change sets the tier, not the author": low none, medium one, high two; after 3 rounds reviewer asks author to "reconsider the approach". Measured Jun-Sep: merged PRs >2x, revert share -40%+, one-round pass 65% -> 78%, 5+ rounds 8.9% -> 1.5%.
- Anthropic dynamic workflows (https://claude.dev/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code/, Jun 2026): fan-out + synthesis barrier, adversarial verifiers in clean contexts, skeptic agent filters false positives; parallelism must "earn [its] coordination cost"; "most traditional coding tasks do not need a panel of 5 reviewers". Teams PDF: session as "slot machine": commit, run ~30 min, accept or start fresh; starting over "often has a higher success rate" than correcting.
- Steve Yegge (https://yegge.ai/essays/the-shape-of-things-to-come/, Aug 2026): 40+ agents, 175-250 commits/day, ~$87k/month API-equivalent. Bead designed by Fable, implemented by Opus, reviewed by Fable; state in Beads on Dolt. Batched merge queue with bisection stalled at 166; replaced by "Land Rush" landing 120-150 commits at once, red main fixed by swarm diagnosis. Gas Town "only ever" used "to build itself", "fell apart at the seams with Opus 4.7". Rebuttal (https://julien.danjou.info/blog/steve-yegge-deleted-the-wrong-thing): keep main gated, send each failure to the owning agent.
- Geoffrey Huntley (https://ghuntley.com/ralph/, https://ghuntley.com/loop/): one loop, "one task per loop", fresh context each pass; state in fix_plan.md, specs, git; many read-subagents, only one runs build/test. Fails: placeholder code, duplicate implementations; not for brownfield.
- Jesse Vincent / superpowers (skill file): controller dispatches one implementer at a time, "Never dispatch multiple implementation subagents in parallel"; one reviewer per task giving two verdicts (spec compliance, code quality); fix rounds 1-3 resume same implementer, 4-5 escalate to stronger model; findings ledger, "Silent discards are forbidden". Oct 2026 (https://blog.fsck.com/2026/10/05/today-at-work/): agents merged an unreviewed change; fix was branch protection, "the system fix, not a habit".
- Kieran Klaassen / Every (https://every.to/guides/compound-engineering): Plan -> Work -> Review -> Compound, ~80% time on planning and review; 14+ review agents, P1-P3, human triage; lessons in docs/solutions/, docs/plans/; "95 percent garbage rate" on first attempts.
- Simon Willison (https://simonwillison.net/2025/Oct/5/parallel-coding-agents/; anti-patterns guide): several terminals, fresh /tmp checkouts not worktrees; lands only one significant change at a time; "Several small PRs beats one big one"; attach proof, "Agents write convincing looking pull request descriptions".
- Mitchell Hashimoto (https://mitchellh.com/writing/my-ai-adoption-journey, Feb 2026): mostly one agent, running 10-20% of the day; "harness engineering": every mistake becomes an AGENTS.md line or script.
- Peter Steinberger (https://steipete.me/posts/just-talk-to-it): 3-8 Codex agents in one folder, each commits only its own files atomically; dropped worktrees and subagents; hooks bypassed by a "determined" model; ~$1k/month.
- Armin Ronacher (https://lucumr.pocoo.org/2026/7/13/the-tower-keeps-rising/): fewer parallel agents now, "only so much my mind can review"; agents remove friction that "synchronizes people", shared mental model erodes invisibly.
- Others: Kilo (https://blog.kilo.ai/p/how-7-kilo-code-engineers-run-up) 2-4 foreground agents, quality slips ~60% context fill, "the person who wrote the code is the worst person to review it". Osmani (https://addyosmani.com/blog/code-agent-orchestra/) 3-5 agents, "one file, one owner", one reviewer per 3-4 builders, reassign after 3+ stuck iterations, agent-written AGENTS.md measured worse than human-written (ETH study). Harper Reed 3-5 sessions.

Agree: agent verifies own work; fresh-context reviewer, not author; small units; one isolated workspace per agent; state in files; every mistake folded into rules/tools; parallelism bounded by human review capacity.
Disagree: parallel implementation (Yegge/Boris dozens vs Vincent/Huntley one); worktrees (Boris/Every/Osmani yes, Steinberger/Willison no); human review (Yegge gone in a year; Willison/Ronacher keep; Anthropic by risk); green main (Yegge gave up; Danjou keep); planning (Every heavy; Boris dropped plan mode).

Matches ours: orchestrator never writes code (Gas Town Mayor, superpowers, Steinberger); fresh reviewer per unit + round cap (Anthropic 3, ours 2; superpowers two verdicts); state file + findings ledger + fresh session per stage (Huntley, Beads, superpowers ledger, Every docs); mistakes become guards (Hashimoto, Boris, Every); single test runner (Huntley, superpowers); owner docs against model erosion (answers Ronacher).

Worth borrowing: 1 human/second review by risk (Anthropic, only measured gain): low-risk merges on green without second round. 2 proof in the report (Anthropic, Boris, Willison): executed output, repro, truth table. 3 escalate a stuck fix to a stronger model or re-brief after N rounds (superpowers, Osmani). 4 restart beats repair: discard and re-brief a failed unit (Anthropic PDF, Boris). 5 several bug hunters with voting or a skeptic to cut false positives (Anthropic).

Possibly off track (judgment, not findings): several domain-owner reviews on small changes = the "panel of 5 reviewers" Anthropic warns against; Gas Town built itself -- check how much recent process/orchestration work delivers product; long, partly agent-written CLAUDE.md vs evidence for short human-written ones (Boris ~2.5k tokens; ETH via Osmani).

Best throughput evidence: 1 layered AI review + human review by risk + round cap (Anthropic measured); 2 agent's own verification loop (Boris 2-3x self-estimate); 3 disposable sessions, state in files, restart over repair (anecdotal, broad agreement); 4 bounded agents 3-8 per human, isolated (anecdotal); 5 compounding rules/tools from each mistake (anecdotal, universal).

---

## Appendix: Report 2: orchestration architectures compared (research agent, 2026-12-19)

Verdict: keep the shape, add four. No source shows another architecture landing more merged code per hour for one owner on one repo.

KEY FINDING: current docs remove the Workflow tool from every subagent ("among the tools the first filter removes even when listed in the tools field", https://code.claude.com/docs/en/sub-agents). The orchestrator's "or one Workflow" line can never fire; only main can run a Workflow. Nesting allows 3 layers below main, so main -> orchestrator -> worker -> worker's subagent is legal.

Ratings: A measured, B vendor docs/claims w/o throughput numbers, C anecdote.

1. Ours (main -> LLM orchestrator -> workers/reviewers): writes single-threaded, one worker per worktree, matches Cognition "writes stay single-threaded" (https://cognition.com/blog/multi-agents-working, B); Anthropic context-centric splits "an agent handling a feature should also handle its tests" (https://claude.com/resources/articles/building-multi-agent-systems-when-and-how-to-use-them, B). No throughput data. Failure: relay hop, orchestrator context filling. Survives via state file + fresh runs = Anthropic progress-file harness (B).
2. Workflow script / claude -p: pipeline() has no barrier between stages, each unit moves on its own; shared prompt cache; saved results replay on resume; -p has --resume, --json-schema, total_cost_usd, --max-budget-usd (https://code.claude.com/docs/en/workflows, /headless, B). No input mid-run; 16 concurrent default; not available to subagents; resume same session only.
3. Agent teams: hooks as quality gates on task complete / teammate idle; explicit file ownership per teammate; owner can message a worker (https://code.claude.com/docs/en/agent-teams, B). "significantly more tokens", 3-5 teammates. Experimental, no worktree isolation, no nesting, teammates stay stopped after resume.
4. Loop/queue (Ralph, Beads/Gas Town, Codex/Copilot background): state in git; Gas Town "Refinery" serializes merges and tests each (Yegge, C); C-compiler build used lock files, no orchestrator, ~2,000 sessions/2 weeks/~$20k, merge conflicts "frequent" (https://www.anthropic.com/engineering/building-c-compiler, B). Agent PRs accepted 68-80% by agent (arXiv 2602.08915, A). 16 agents overwrote each other's fixes on one bug; Yegge threw away three orchestrators (C).
5. One strong agent serially: "start with the simplest approach"; multi-agent 3-10x tokens (B); subagent "can end up slower", a fresh reviewer helps where plain delegation does not (best-practices, B).

Efficiency questions:
- Review chain: one reviewer pays (Devin Review ~2 bugs/PR, 58% severe, best with no shared context, B). Diversity beats repeats: GitHub "diminishing returns after the third run"; mixing models 61.3% -> 66.2% critical-bug recall; tiers 57/61/67% recall at $0.19/$1.18/$7.90 (GitHub blog, A vendor). Our reviewer + domain owner = diversity. Two fix rounds capture 76-95% of achievable gain (arXiv 2604.10508, A, code-gen analogy). Reviewer "will always find something", "skip style" (B). Tests alone miss: "easy to see tests pass and assume the job is done" (Carlini, B).
- Tests: batching with auto-bisect is mainstream; serial queue with 30-min CI ~2 PRs/h, batch of 5 ~5x (tianpan blog, C); 94% of merges still one PR per CI cycle (Mergify report, A vendor). Tiers: scoped before queue, stable in queue, full after merge = ours. Missing: bisect rule on batch failure.
- Unit size: conflicts 9.9% at churn 2 -> ~30% at 25 lines, plateau 32-33% (AgenticFlict arXiv 2604.03551v2, A). Finer cuts past small buy nothing on conflicts but pay ~1h fixed review chain per unit. Review effectiveness falls above 200-400 lines (SmartBear/Cisco, A vendor): small review surfaces, not more merges. ~1,200-line cap reasonable; don't split below one concern.
- Relay cost: unmeasured. Handoff summaries keep facts, drop rules (arXiv 2608.29028, A preprint). Relay can't be removed: a background subagent cannot ask the user.

Recommendations (keep shape, add):
1. Main launches the unit path as a Workflow per stage: pipeline(units, build -> parallel(reviewer, owner) -> fix -> QR) with output schemas; orchestrator keeps judgment, merges, owner questions. Meanwhile fix the orchestrator file (it cannot run a Workflow). Needs owner agreement (changes "main stays thin").
2. Conditional, measured review: skip QR when the fix round closed only lows; domain owner only when the diff enters its domain; record which reviewer found each data/wrong row; drop a reviewer that never finds one after a few stages.
3. Batch test as merge queue: affected_tests.py a hard gate before a worker reports; bisect merge commits on end-of-stage failure; cap retries at two.
4. Relay verbatim (questions to owner word for word with recommendation; answers back word for word into Must hold); borrow agent teams' file ownership: brief lists the worker's files, a hook rejects edits outside them.
Already right: one writer per unit, fresh-context diverse reviewers, two-round cap, batched tests + nightly full, state in a file. No head-to-head throughput study exists; all comparative claims indirect.

---

## Appendix: Report 3: where our wall-clock went, gather redesign + sweeps 1-2 (Dec 18 17:37 -> Dec 19 13:42)

Method: agent start/end from subagent transcripts (~/.claude/projects/.../subagents/*.jsonl + .meta.json), cross-checked with git commit times and review-file mtimes; +-3 min. Merge = merge agent's time (pair split in half). Wait = total - stages.

Per unit minutes (build / review / fix / QR / merge / wait / total):
S1 22/5/13/0/7/0/47; V1 32/8/20/0/8/90*/150; S2 25/7/12/10/11/0/55; S2-lows 10/6/17/7/8/46/94; S3 8/5/17/5/7/59/101; S4 21/10/41/6/9/49/136; V2 19/12/27/6/8/57/129; S6 17/8/12/5/9/52/103; S5 23/11/24/5/12/58/133; V3a 18/7/21/6/4/19/75; S4-rerun 14/4/14/3/4/21/60; V3b 45/6/32/10/5/10/108; V3c 36/9/37/7/5/19/113; V3d 34/8/33/8/9/4/96; V4 23/15/24/5/8/1/76; W1a 22/10/2/4/1/59/98; W2 21/10/3/4/12/60/110; W1b 38/5/5/4/12/46/110; W3a 37/6/5/4/13/46/111; W3b 20/5/2/3/10/41/81; W4 73/9/19/4/18/22/145; X1 17/3/3/1/10/5/39; Y9 25/15/22/6/8/22/98; Y1 36/8/11/2/9/80/146; Y3/Y4 17/2/7/2/8/119/155; Y5/Y6 23/18/11/7/10/96/165; Y2 28/6/33/12/11/86/176.
SUM 704/218/467/136/236/1167/2910. (*V1 wait = main session idle 18:25-19:39 until owner /clear.)

Shares: build 24%, review 7%, fix 16%, QR 5%, merge 8%, WAIT 40%.
Critical path 1205 min; ~142 min human time (main idle 18:25-19:39; owner sweep 1 05:29-06:37). V3a -> V3b/V3c -> V3d -> V4 true dependency chain ~370 min. Batch A (S2-S6, V2) launched 20:48-21:05 though nothing stopped it after S1 merged 18:24.

Idle causes:
- BARRIER BATCHING: orchestrator's parallel foreground Agent calls return only when the slowest returns, so each stage waits for the slowest unit. Sweep 1: all reviews started 07:33 (slowest build), W1a/W2 sat 19-20 min; all fixes 08:02 (+18-24), all QRs 08:25 (+18-21). Sweep 2 same (reviews 11:24, fixes 11:50). ~600+ unit-minutes, about half of all wait.
- SERIAL MERGE QUEUE: Y1, Y3/Y4, Y5/Y6 passed QR 12:12-12:17, waited 52-64 min for one-at-a-time merges (12:54-13:42).
- Orchestrator hand-off at context limit: ~3-8 min.

Review yield (rows #5083-#5347, gather units) data/wrong/low:
worker's own 0/1/~65 (mostly decided); full reviewer only 0/5/16; domain owner only 0/2/30; both 0/2/17; "review" unattributed 1 (V3d #5225)/9/~73; quick reviewer 0/3 (S5 #5162, V3b #5208, V3d #5235)/18; OWNER WALKING THE INSTALLED APP 0/12 (#5252-#5262, #5308-#5313)/5. Owners mostly raise lows (charter/ownership); full reviewer more wrongs per row. Each QR wrong forced a second fix+QR round (V3d ~20 min). The owner's 12 wrongs were all UI/layout/flow visible only in a browser; #5314 (XMP case) surfaced in a main-session investigation of the owner's gathering.

Tests: fast tier 348-355 files, 4476-4551 tests, 329-602 s with 4 processes (typ ~400 s). >=27 full --fast runs by workers in two days (logs only kept on failure). Nearly every logged run had 1 failed file passing alone (stale coverage map, or a count file expecting 55 tests vs 52). Node 88-142 s, ~2,870 tests. Test share of agent time: merge agents 139/177 min (78%), fix agents 260/465 (56%), builds 296/771 (38%). 10 slowest fast files 184 s of 1221 s (15%); no single dominant file.

Bottlenecks: 1 barrier batching (~600+ unit-min): give each unit its own pipeline (Workflow pipeline() or background chain), merges queued as each finishes. 2 serial merges with per-merge tests (15 merge agents, 177 min, 78% tests): removed by owner's 13:40 rule; also start a merge the moment a QR passes. 3 fix rounds cost 2x reviews (467 vs 218), >half tests: affected_tests in fix rounds not full --fast; fix the persistently failing file; QR lows to the merge not a new round; consider a browser check before review (owner's walk caught 12 wrongs no review did).

Hooks: plan-first.mjs refused one Y9 launch measuring 260k from the SHARED SESSION'S transcript, not the orchestrator's own (likely a hook defect). commit-msg budget refused W4 merge (split took 16 min). read-budget / no-heredoc-escapes cost seconds. Latest retro (2026-12-18) records no stage times.
