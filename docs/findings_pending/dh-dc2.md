# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (insider: a contributor's session handed to a scripted attacker) | wrong: a contributor can strip every person and tag from a library's photo files and unname its faces in about 13 requests (`/api/library/bulk-edit` op people/tags `remove`, up to 5,000 photos a request, `batches.py:38`; `/api/faces/unmatch-bulk`, `face_assignment.py:209`), with no cap across requests and no alert; recovery is one journaled change at a time, newer before older, History shows 100 lines (`history_routes.py` MOST), no "undo this person's changes since T" (`tagpup/services/journal.py`). Fix: an admin-only undo-by-person-since-time through the existing per-change undo; guard: a two-actor scenario, N changes undone in one call, files read back as before. user action: a scripted bulk edit from a contributor's session | fixed: `undo --by LOGIN --since TIME [--apply]` (tagpup.services.journal.undo_by, a run of the job `undo by person`, admin and this PC only); tests/test_undoing_one_persons_changes_since_a_time.py (D30) fails on the old code (no `--by` option: 3 failures, 3 errors); wrote 0 on the live libraries (the owner decides any --apply) |
