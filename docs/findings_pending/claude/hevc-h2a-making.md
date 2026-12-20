# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 tagpup-owner-media on H2a | low: `tagpup/web/lifecycle.py:48,134,311,369` (Integration) calls `clip_makings.running`, `stop_all` and `reopen` with no contract-table row (the table is in `.claude/agents/tagpup-owner-integration.md`). user action: an update while a held clip converts. confirmed | fixed: contract row 97 added to the integration charter's table |
| B-2 | 2026-12-20 tagpup-owner-media on H2a | low: `tests/test_a_gathering_fetched_reviewed_and_imported.py:777` and `tests/test_a_gathering_s_cards_in_a_browser.py:45` copy `clip_makings.Made`'s shape by hand. user action: a field added to Made in H2b. confirmed | fixed: both tests import Made itself |
| B-3 | 2026-12-20 tagpup-owner-integration on H2a | low: `tagpup/services/clip_makings.py` is keyed by any destination but every look at and write of what it makes goes through `files/holding.py`; H2b's brief should name the single owner of where a made file is kept. live: 0 (no caller outside held_clips; counted in the worktree 2026-12-20) | decided: no live instance, not built |
