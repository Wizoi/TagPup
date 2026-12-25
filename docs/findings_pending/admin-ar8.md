# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR8 | wrong: tests/test_the_admin_sees_everything_that_waits_once.py errors in 3 tests on the trunk: its `an_asker` calls `accounts._ask_to_join` without the `locked` argument the function requires, so the fast tier is red | open: the test's caller passes `False` for `locked`; the same 3 errors on AR8's base, f189467bf, and the call is unchanged on origin/main at 79f448728 |
| B-2 | 2026-12-24 admin-redesign AR8 | low: a person's page does not say the door of their last visit, when a waiting invite ends, or who invited them; the server's answer holds none of the three. live: 5 accounts (counted read-only 2026-12-24) | decided: the page says what the server answers; its events say the door of each sign-in and who invited them |
