# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 review of claude/gr-s1 | wrong: after seen() let a finished gathering's item through, its arrival was marked DUPLICATE of the finished gathering's rejected or pending row (check asked first_of_same_bytes, any gathering, any status), so #5061's symptom stood. Fixed: one predicate, store `_HOLDS_ITS_ITEM` (imported, a duplicate of a library photo, or held by an open gathering), used by seen and first_of_same_bytes; the same bytes fetched again arrive pending (test fails on the seen-only fix: 'pending' != 'duplicate'). _root left as it was: it reads a row first_of_same_bytes already chose. | fixed: 5ea2d3be0 + the follow-up commit |
| B-2 | 2026-12-18 review of claude/gr-s1 | low: live: 40 (reviewer count): a finished gathering's duplicate-of-a-library-photo candidate would be re-downloaded by a fetch. Fixed by the same predicate (duplicate_of_photo_id set counts as reached the library); test line added. | fixed: the follow-up commit |
| B-3 | 2026-12-18 review of claude/gr-s1 | low: user action: reading the fetch docs; tagpup/services/gather_fetch.py docstring said a near copy is stacked within 2 s. Now 5 s. | fixed: the follow-up commit |
