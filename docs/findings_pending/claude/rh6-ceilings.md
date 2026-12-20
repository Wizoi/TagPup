# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 tagpup-quick-reviewer on RH6 | low: 5ffe39492 (B-4) chooses a near's next step by its `past`, but whether TagPup stops a tree depends on its role: the server's own process and a TagPup process it did not start write a half-way near (past False) that got "at its ceiling TagPup stops it", a false promise. live: 0 production near records. user action: the server's own process, or a CLI index run by hand, reaching half a ceiling. Confirmed. | fixed: the near record carries `stops` (role == CHILD); the step is chosen by past, then stops; test_a_near_promises_a_stop_only_for_a_tree_that_is_stopped fails on the old code; wrote 0 (display only) |
