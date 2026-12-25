# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR3 | low: the fast tier fails on the trunk since AR1: `/api/activity/timeline` reads `kinds`, which holds no path and is not in NOT_A_PATH of `tests/test_roots_ingress_keys_cover_the_routes.py`; it fails the same on the commit AR3 branched from. user action: none, a test's list. | open: the file is not AR3's; add `kinds` to NOT_A_PATH at the merge |
