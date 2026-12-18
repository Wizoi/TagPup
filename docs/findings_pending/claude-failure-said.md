# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 | Views | low: eight copies of `err.said ? err.message : fallback` remained beside api.js failureSaid (live: 8 counted by grep of web/); replaced, guard added in tests/frontend/database-routing.test.mjs | fixed |
