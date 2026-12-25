# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR10 | wrong: the overview's Changes card (`tagpup/services/home_status.py`, `_changes_card`) merges the libraries' History itself and places a write in chunks by `created`, its first chunk, so one still being written falls below changes made after it began. The merge behind `GET /api/activity/changes` (AR10) now owns that and places it by `latest`; the card should read its lines from there. live: 22 of 23 writes in more than one chunk have first and last chunk at different times (counted read-only 2026-12-24). Not the unit's file | open: the file is another unit's; the card asks the merge that route answers with |
| B-2 | 2026-12-24 admin-redesign AR10 | wrong: `tests/test_the_admin_sees_everything_that_waits_once.py` calls `accounts._ask_to_join` one argument short (`door` came in before `locked`): three of its tests error on the trunk at f189467bf, before this branch. live: 3 tests, the same on an untouched export of that commit. Not the unit's file | open: the fixture passes a door, by the unit that added the argument |
