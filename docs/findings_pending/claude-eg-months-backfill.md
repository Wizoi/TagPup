# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 event gathering T2, owner | wrong: By month (gather-months.js) is drawn for an event gathering whose candidates span two or more months, so a gathering pulled around one date shows a month lookup and a month Import note that make no sense there; the owner reverses #5006's decision (drawn for two months or more). Fix: show it only for a backfill (folder NULL), or remove it with Takeout (the owner is reconsidering both). live: the one event gathering holds 371 candidates over 49 months (UTC), counted read-only 2026-12-18. | fixed: 22c2ca8f0 (removed); wrote 0 (By month's code removed, no row written) |
