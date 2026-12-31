# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (held row C-1, the alert half) | wrong: nothing tells the owner when one person's changes in a day touch far more photos than normal, so damage from a contributor's session is found only by looking. user action: a contributor edits more than 500 photos in a day. | fixed: the owner's phone is told once a day past 500 photos a person (tagpup.services.journal); tests/test_a_day_of_changes_far_above_normal_is_told.py, which fails on the old code (tell called 0 times) |
