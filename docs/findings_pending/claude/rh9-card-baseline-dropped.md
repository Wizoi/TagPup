# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 tagpup-reviewer on RH9 | low: live: 0 (documentation only). resource_watch.py docstring said three states, now two | decided: docstring fixed in this branch |
| B-2 | 2026-12-20 tagpup-owner-views-ai on RH9 | low: live: 0 (documentation only). `_card_judged` docstring listed `used_mb` None among what a look cannot judge. fixed: the word removed; #5486 is closed by the merge commit, not the branch | decided: docstring fixed in this branch |
| B-3 | 2026-12-20 tagpup-owner-integration on RH9 | wrong: the reader KeyErrors on a `why` it no longer knows (a pre-RH9 `over baseline` record with no later look). fixed second fix of #5473: the single place is resource_health._warning, the one reader of a record's why; guarded by test_a_card_state_an_older_server_wrote_is_a_warning_with_a_general_step_not_a_failed_page; `_warning` answers `resource_health.UNKNOWN_STEP`; test fails on the old code (KeyError 'over baseline') | fixed: wrote 0 |
