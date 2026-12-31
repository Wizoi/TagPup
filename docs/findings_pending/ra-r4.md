# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-worker on R4 | wrong: the context hook never reached an agent a workflow launched. Claude Code keeps a workflow's agents' transcripts in `<session>/subagents/workflows/<run>/agent-<id>.jsonl`, and `subagentTranscript` looked only in `<session>/subagents/`: the file was not found and the hook said nothing. Of 597 workflow agent transcripts on this PC (counted 2026-12-30), none carries the hook's commit-point line; 38 of 129 workflow tagpup-worker runs went past 175k with nothing said, and plan-first's own-context check of a workflow agent read nothing either. live: 38 | fixed in "A worker's commit point is a stop: told at 175k to hand off, refused all but the handoff's calls past 190k; an orchestrator at 150k and 165k": `subagentTranscript` looks in each workflow run's folder too; the old hook says nothing for a workflow agent at 260k where the new tells it (scratch check against `git archive HEAD`), and `tests/frontend/context-budget.test.mjs` holds the workers in a workflow's folder |
| B-2 | 2026-12-30 tagpup-worker on R4 | low: the stop's line is 15k past the hand-off point (190k for a worker, 165k for an orchestrator), a decision not in the brief: near the commit point a tagpup-worker call adds 1.5k of context on average, 7.7k at the 99th percentile (13,615 calls between 150k and 250k, counted 2026-12-30), so 15k leaves about ten calls to finish the step it is in once told. live: 38 | decided: `STOP_MARGIN` in context-budget.mjs, with the count in its comment |
