# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 worker (sp-sp4a) | low: a session a lowered length ended but nobody used again stayed listed by accounts.sessions_of (Admin's and the person's own list of where they are signed in) and counted by signed_in_by_door (the home status) until its stored end, though session() refused it at its next request; user action: lower short_session, long_session or most_session while a session is open. Both now ask the one rule of a session's end (accounts._ends) of today's lengths; store.sessions_by_door became store.open_sessions (rows, counted in the service). The test failed on the old code first (the list still held the session). | fixed: sp-sp4a, tests/test_the_admin_changes_a_security_value.py |
