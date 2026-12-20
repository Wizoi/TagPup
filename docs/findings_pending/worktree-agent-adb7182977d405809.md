# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 connections-per-admin C1 | low: a lowering or a turning off whose gather file cannot be read or written (locked past its retries, or newer) stands, but leaves that person's connections; the event says "not removed" and the log warns, and nothing retries. They are usable by no one meanwhile: every route reads only the asking admin's, and the person is no longer an admin who can ask. live: 0 (no admin was ever lowered or turned off; 1 admin, 4 connections, all theirs, counted 2026-12-20). | decided: the lowering is the accounts file's and is not undone for the gather file; the leftover rows are unreadable by anyone, and the next C2 gear or a raise shows them to their admin again |
| B-2 | 2026-12-20 connections-per-admin C1 | low: the plan wrote that connection() with no asker answers NotFound; it answers Refused NOT_CONNECTED (400), the answer of a connection not there, so "no asker", "another admin's" and "not there" are one answer. user action: none reaches it at a route (the routes are the admin's; auth.acting is None only before the admin account is made, when there are no connections). | decided: one not-there answer, as the plan's "answers exactly as one not there" asks |
