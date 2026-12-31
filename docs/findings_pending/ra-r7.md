# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-reviewer on R7 | low: R7 moved `LIMIT` in `.claude/hooks/context-budget.mjs` to 200000 but the two documents that quote that constant's value still say 250k: `docs/portable/INSTALL.md:53` ("The context budget's limit is `LIMIT` at the top of `context-budget.mjs` (250k tokens)") and `docs/portable/README.md:15` ("when the main session's last call carried more than 250k tokens of context", of "the project's own copy"). A person installing the portable kit from these pages reads a line 50k above the one the hook now says. live: 2 (both lines counted in 93f55eaed by `git grep 250k`). Fix: both lines say 200k, or name the constant without a number. Confidence: confirmed. | fixed: docs/portable/INSTALL.md and README.md name no number, so the hook's LIMIT is the one place it is written; docs only, no test |
| B-2 | 2026-12-30 fix round on R7 | low: `.claude/agents/tagpup-orchestrator.md:55` still says `plan-first.mjs` refuses a worker launch from the orchestrator's own context "past 250k tokens"; `LAUNCH_LIMIT` is 200000 since R7 and `plan-first.mjs` judges a subagent's launch by the same line. An orchestrator reading its definition expects 50k more room than it has. live: 1 (counted in 93f55eaed by `git grep 250k`). Fix: the line says 200k, or names `LAUNCH_LIMIT` without a number. Not edited here: an agent definition, outside this fix round's brief. Confidence: confirmed. | open |
