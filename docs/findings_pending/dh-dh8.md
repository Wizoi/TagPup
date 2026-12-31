# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (a reported automated bot attack) | low: no access log, and server logs keep five size-rotated files (`tagpup/logs.py:38`, `:228`): a flood of refused requests leaves no record of its volume, addresses or paths, and a flood of errors rotates the evidence away in minutes (account events are kept 365 days). user action: a flood of refused requests at the public door | fixed: every answer a remote door refuses or fails (a rule's name, or 400 and up, 500 and up counted as errors) is counted by `auth.Dressed` into `logs.Refusals` and written one line a minute to `refusals-<pid>.log`, never the server's log: the address asked at, status and rule (never the path), the top 10 addresses and the rest as others; rotated as a program's own and kept 365 days from its last line; `tests/test_a_flood_of_refusals_leaves_its_count.py` (I102) fails on the old code (7 errors). The server's log still takes a traceback a 500 (`web/app.py` `_log_failure`, not this unit's) |
| B-2 | 2026-12-31 dh-dh8 worker | low: an answer turned away before the Door runs (the drain's gate's 503 at a remote door) is counted with `-` for the address asked at: `auth.Dressed` is made with no door (`web/app.py:205`, not this unit's file) and reads the one the Door names in the request (`auth.AT`). user action: a flood at the public address while an update drains the server | open: one line in `web/app.py` handing Dressed its door would name it (the main session's call at the merge) |
