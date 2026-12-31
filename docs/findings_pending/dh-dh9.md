# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (held H-8, door-hardening DH9) | low: a contributor could start Suggest on every held folder with no limit per person or on the process (`tagpup/web/tagpup_routes.py` `folder_suggest_start`, `tagpup/jobs/suggestions.py` `SuggestionRuns.start`). Fixed: a person who is not the admin runs one at a time and none while 3 are under way in the process (`suggestions._why_not`, under the registry's lock, asked by the route before the folder is walked); the admin and this PC are held to no count. user action: POST /api/folder/suggest-start in a loop from a contributor's session | fixed: test_a_contributor_runs_one_suggest_and_one_bulk_edit_at_a_time (its 2 Suggest tests fail on the old code), test_jobs_suggestions (its held-place test fails on the old code) |
| B-2 | 2026-12-30 plan review of door-hardening (held N-7, DH9) | low: a Suggest run's thread was started with no actor (`tagpup/jobs/suggestions.py` `SuggestionRuns.start`), so what it wrote was this PC's, not the person's who started it. Fixed: start keeps `actor.current()` and the thread runs under `actor.acting`. user action: a contributor's Suggest at the remote address | fixed: test_jobs_suggestions test_the_run_s_thread_acts_as_the_person_who_started_it (fails on the old code: None, not the login) |
