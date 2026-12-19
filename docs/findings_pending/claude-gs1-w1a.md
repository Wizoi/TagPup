# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 reviewer gs1-w1a | wrong: the branch breaks the trunk's guard tests/test_the_test_map.py (test_a_charter_lists_the_scenarios_the_map_gives_its_owner, owner views-ai: "Items in the first set but not the second: V66"). tests/owners.py adds scenario V66 (views) but .claude/agents/tagpup-owner-views-ai.md:87 "Scenario ids: ... V64" does not list it. Passes on main 9d3bfc4e3 and on gs1-w2; fails in the gs1-w1a worktree. Fix: add V66 to that line (one word). | fixed: 61a60e28a |
| B-2 | 2026-12-19 views owner gs1-w1a | wrong: the branch's fast tier is red: tests/test_the_test_map.py test_a_charter_lists_the_scenarios_the_map_gives_its_owner(owner='views-ai') fails with 'V66' (run on the worktree): tests/owners.py:386 adds V66 to the views owner, but .claude/agents/tagpup-owner-views-ai.md "Scenario ids" line was not given V66 (W1b gives it V65 in the same line, so the merged trunk needs both: "... V64 V65 V66"). One line; confirmed. | fixed: 61a60e28a |
| B-3 | 2026-12-19 views owner gs1-w1a | low: tests/owners.py:793 puts V66 between V59 and V60 in _SCENARIO_FILES (order only); and both W1a and W1b add adjacent rows to SCENARIOS and _SCENARIO_FILES, so the second merge conflicts there: merge serially and resolve by keeping both rows. user action: merging the two branches. confirmed | decided: resolved at merge (the merger keeps both rows of W1a and W1b; V66 order only) |
