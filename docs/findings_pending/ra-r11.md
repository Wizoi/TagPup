# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-reviewer on R11 | low: `tools/retro_metrics.py` `agent_meta` takes a run's type only from its `.meta.json`, so a run with no meta file stays `other` although its own records name it in `attributionAgent` (equal to the meta `agentType` in 1,727 of 1,730 transcripts that have both; 28 of 35 no-meta transcripts carry it). The worker row, `work`, `worker_restarts` and the commit ties leave those worker runs out. live: 15 runs in 2026-12-20..12-30 (35 transcripts all time) | fixed: retro_metrics: a run with no meta file takes the type its records name, and the main session has a yield row |
| B-2 | 2026-12-30 tagpup-reviewer on R11 | low: `tools/retro_metrics.py` `review_yield` has no bucket for the main session, and its regex takes one word, so a `wrong`/`data` row whose Found column names `main session` lands in "(names no agent type)". live: 6 rows in 2026-12-20..12-30 | fixed: retro_metrics: a run with no meta file takes the type its records name, and the main session has a yield row |
