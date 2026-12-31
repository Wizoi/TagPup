# The retro of 2026-12-30's queued actions: nine guards and cuts that make the work cheaper and stop two kinds of loss
Live count: the retro's metrics this window (docs/retros/2026-12-30-installer-admin-and-cost.md; DECISIONS 2026-12-30,
"THE RETRO OF 2026-12-30 TAKES THIRTEEN ACTIONS"). R2: 3,335 clips in the eight live libraries (photos.kind =
'video', counted read-only 2026-12-30; the largest holds 2,935, two hold none).
Domains: development tooling (hooks, the stage workflow, agent definitions, tools/) for seven units; Media and Files
(R2); Integration and apps (R5's charter, R8's release gate). The prose actions (R3, R6, R10, R12, R8's words in
CLAUDE.md) were done in d0a342b2a and are not units here.

Decision for R1, R2, R4, R5, R7, R8, R9, R11, R13: DECISIONS 2026-12-30 (owner, 2026-12-30: "sure, all 3 of those are good"; "lets add these as well. and do all of them.")
Decision for R2: owner, 2026-12-30, of the scopes after the Media owner's review: "Per-camera scenario test (Recommended)"
Decision for R8: owner, 2026-12-30: "Nightly or by-hand run (Recommended)" (the release gate) and "12 (Recommended)" (MAX_JOBS)
R8's release gate removed (owner, 2026-12-31, told how slow GitHub's whole run is: "Yes, remove that"): the stage end starts the release once its whole run here is green; DECISIONS 2026-12-31.
R8 narrowed (owner, 2026-12-31: "run the full tests at end of feature"): a stage end runs the tests its owners picked at planning; only a feature's last stage end runs the whole suite and starts the release; DECISIONS 2026-12-31.
Decision for NR: owner, 2026-12-30, asked whether the last three nightly runs' reds join this stage: "Add to this stage (Recommended)"

| Unit | Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|---|
| R1 (#6301) | a chain of second fixes is refused | `tools/add_findings.py`, the rule beside SINGLE_PLACE | tooling | existing: one more rule there |
| R2 (#6302) | Convert and Make smaller keep the original when a camera field read on it is missing from the copy, held to each camera's box layout | the check: `clip_convert.verified`'s camera record (CK1), called by `convert.convert_clip`; the scenario: `tests/test_a_clip_converted.py` over tests/fixtures/clip_layouts.json's 12 classes | Media, beside Files | existing check; the scenario lifts two tests |
| R4 (#6303) | a worker stops at its commit point and is relaunched fresh from its handoff; an orchestrator at 150k | `.claude/hooks/context-budget.mjs` (COMMIT_POINT, the stop), `.claude/workflows/tagpup-stage.js` (the relaunch), the worker's and orchestrator's definitions | tooling | existing: advice becomes a stop |
| R5 (#6304) | the integration owner's charter under 25,000 bytes | `.claude/agents/tagpup-owner-integration.md`; its contract table moved to a doc it opens when a review needs it (`docs/domains/integration.md` unless the worker finds a better single home) | Integration | existing: a move |
| R7 (#6305) | the main session's no-launch line 250k -> 200k | `plan-first.mjs` LAUNCH_LIMIT, `context-budget.mjs` LIMIT | tooling | existing: two constants |
| R8 (#6306) | the whole suite at each stage end here; MAX_JOBS raised; GitHub per-push run dropped, nightly kept; a release after a green whole-suite run of main's tip, the nightly or one started by hand (each stage end starts one and does not wait); MAX_JOBS 12 | `tagpup-stage.js` stage end, `tools/run_tests.py` MAX_JOBS, `.github/workflows/tests.yml` triggers, `.github/workflows/release.yml` gate | tooling + Integration (release) | existing |
| NR | the reds of the nightly runs of 2026-12-28, -29 and -30 fixed, so the release gate starts from green | each red's own test or code, found from its log | the red file's owner | existing |
| R9 (#6307) | a merge adding test files net carries `Tests added:` or `Lifted:` | `.claude/hooks/merge-budget.mjs` (run by `.githooks/commit-msg`) | tooling | existing: one more rule there |
| R11 (#6308) | every agent type named, with its wrong/data yield | `tools/retro_metrics.py` | tooling | existing |
| R13 (#6309) | the guards that scan the tree's text are always affected | `tools/affected_tests.py`, the guards named in one list | tooling | existing |

Steady state: every unit is a rule in the one place that already owns it, and nothing is run once. No one-offs.

Order (file overlap is a dependency): R4 after R7 (context-budget.mjs) and R8 (tagpup-stage.js,
tagpup-orchestrator.md, tagpup-worker.md). R7 changes only the two hooks and their tests; R4 writes the 200k and
150k lines in the orchestrator's definition. Every other unit runs at once. R2 is re-scoped by the owner's answer: a per-camera scenario test over
the camera check that CK1 (5010d4256) put in the one verify. Widening the verify to every field read would refuse every
clip, since ffmpeg rewrites the header dates on purpose.

Taking effect: a hook edited in place acts in the main checkout at its merge. A new hook entry in
`.claude/settings.json` acts only in a session started after it. R4's stop may reach a worker of this stage that the
old workflow launched: that worker reports, and the closing run relaunches it from its handoff.

## As built (2026-12-31; no closing run: the owner, 2026-12-31, "Skip")

All ten units merged: R7 63fd3fd18, R9 5f356a301, R5 25fd702f7, R13 a7f70be27, R11 77925a3ff, R1 b9cf50f9b,
R2 45ba039e9, R8 8e694fb3c, R4 c4bfcdea9, NR 424f766b3 (relaunched from its handoff, as R4 says). The whole suite here
on NR's merge was green (9,983 tests). Two follow-ups of R8, each the owner's word of 2026-12-31: the GitHub release gate
removed (a1e027b98, #6340-#6344), and a stage end runs the tests its owners picked, the whole suite and the release only
at a feature's end (fa80608a8, #6345-#6353). Installed 20261231-005402-fa80608a8. Open after it: 4 lows, none this
stage's (#6191 #6311 #6312 #6313).
