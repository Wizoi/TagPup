# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 worker (DH5a) | low: tests/frontend/fixtures/activity.json lacks the log section `refusals` ("Refused requests") that tagpup/logs.py gives since 659a99806, so tests.test_activity_page_replies fails on the trunk (run on a copy of b79da9d41: "The replies the Activity page reads differ from tests/frontend/fixtures/activity.json"). user action: any run of the guard. Fixed by writing the fixture again (TAGPUP_WRITE_FIXTURE=1): four `sections` lists gain the one entry; the three page tests reading it pass (node: 102 pass). | fixed: the fixture written again on dh-dh5a |
| B-2 | 2026-12-31 worker (DH5a) | low: a home with no accounts file yet (nobody has signed in anywhere) closes or opens the public address with no accounts write (public_door._switched): writing one would make an accounts file for a home that has none. user action: a home whose public host is set closes its public address before its first admin is made (`tagpup_cli.py public-address close`). Decided so: nothing is signed in, so nothing is signed out, and the switch file alone closes it. | decided: no accounts file is made by the switch |
| B-3 | 2026-12-31 worker (DH5a) | low: the brief's `open()` is `public_door.reopen()`: `open` is the module's own builtin for its file reads and writes, so the name would shadow it. user action: none; a name. | decided: reopen, the routes and CLI say open |
