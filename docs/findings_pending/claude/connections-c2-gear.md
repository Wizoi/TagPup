# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 tagpup-quick-reviewer on C2 | low: 06c36a6f7 deleted whoseOf's family arm (B-6) but left open the write that makes its case. tagpup/web/connected_routes.py start() took `for_person_id` from POST /api/connected/start's body and handed it to the service, so a connection made for a person by id with no `for_name` showed in Your accounts as 'Your own'. live: 0 (B-6's count, data/gather/gather.db: 4 connections, for_person_id = owner_person_id in all, for_name NULL); user action: none, no page sends for_person_id. Fix: the service's begin drops the parameter (and NO_PERSON, ONE_WHOSE), the route no longer reads it. | fixed: 40d99c227 |
| B-2 | 2026-12-20 tagpup-quick-reviewer on C2 | low: tagpup/services/connected_accounts.py refused_by_service's docstring still said 'Connected accounts then offers Sign in again'. user action: none (a comment). Fix: names Your accounts and the OneDrive card. | fixed: 40d99c227 |
