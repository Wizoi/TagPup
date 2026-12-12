# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 | low: Recent's cloud counts photos, not folders (the plan said folders); it reuses Today's cloud scoring, one rule for both pages. user action: open Recent and read a cloud item's number | decided: one cloud rule for Today and Recent; the number is photos, as on Home |
| B-2 | 2026-12-12 | low: Recent narrowed to a cloud item reads the item's photos by its tag index and sorts them (temp B-tree) instead of walking idx_photos_taken; bounded by the item's photos. user action: press a cloud item on Recent | decided: the cheaper plan for a narrowing; the unnarrowed walk stays a SEARCH that stops (tests/test_library_view_plans.py) |
