# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (insider) | wrong: History merged changes by group token alone, across people (`tagpup/services/journal.py` `_by_line`, `_group_line` showed the newest member's actor); the token is whatever the request sends (`store/journal.py` `group_problem`, `tagpup_routes.py` POST /api/photos/write `group`): one person's writes under another's token were folded into one line, under one maker's name (each member still undoable). Fixed: a line is keyed by (token, actor), None included, in `_by_line` and the group refill alike (`_line_key`); `tests/test_history_keeps_each_makers_changes_apart.py` (D29) fails on the old code (one line of five writes under one name). user action: `group` chosen by the sender; live: 0 tokens held by more than one maker in 8 libraries (106 tokens, counted 2026-12-30) | fixed: db2c36af1 |
