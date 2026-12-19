# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 x1-cut-event-clusters review | low: gather_clusters `_parent`'s kept arm (a backfill's new folder offered in the library's first root) had no test; only the no-root arm was asserted. user action: a backfill's Save in a library with a root whose cluster matches no folder. | fixed: d3469dc0b; wrote 0 (a test only): test_a_new_folder_is_offered_in_the_librarys_first_root fails with _parent returning None |
| B-2 | 2026-12-19 x1-cut-event-clusters review | low: tests/test_a_gathering_named_with_a_new_folder.py hard-coded 8 instead of gather_clusters.FEWEST_ITEMS. live: 0 | fixed: d3469dc0b imports FEWEST_ITEMS |
| B-3 | 2026-12-19 x1-cut-event-clusters review | low: docs/domains/views.md still listed GET /api/gather/sources/count (the route is gone). user action: an owner reading the Views map. | fixed: d3469dc0b route removed from the line |
| B-4 | 2026-12-19 x1-cut-event-clusters review | low: docs/plans/event-gathering.md said an event's out-of-window items are clustered into suggested new folders, superseded by X1. user action: reading the plan. | fixed: d3469dc0b a clause notes X1 superseded it |
| B-5 | 2026-12-19 x1-cut-event-clusters review | low: .claude/agents/tagpup-owner-views-ai.md:23 still describes gather_clusters.py as "an event gathering's time clusters offered as folders"; should read "a backfill's time clusters offered as folders at Save". user action: an owner reading the charter plans against a service that no longer does it. Configuration: the main session edits it. | open |
