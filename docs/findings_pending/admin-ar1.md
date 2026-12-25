# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR1 | low: on a phone, Status's Resources without records scrolled sideways: the sentence naming the records' folder is one unbreakable word (510 px in a 390 px window, web/activity/style.css `.none`). user action: opening Resources on a phone before any record is written | fixed: the sentence wraps (tests/test_going_through_status_s_tabs_in_a_browser.py, failed before the rule) |
| B-2 | 2026-12-24 admin-redesign AR1 | low: Recent runs' More asks 50 further back each time, but the server answers at most 500 things done (activity_routes.MOST_TIMELINE), so past the tenth press nothing is added while More stays offered; as Recent activity did before. user action: pressing More more than nine times | decided: left as it was; a run further back than 500 things done is read in its log or in History |
| B-3 | 2026-12-24 admin-redesign AR1 | low: Running now is asked every three seconds on every tab of Status, not on Now alone: the header's job line takes its answer from that one poll, and a log's head says from it how its run stands. user action: looking at any tab but Now | decided: one poll for the three, not a second one for the header |
| B-4 | 2026-12-24 admin-redesign AR1 | low: the head comment of web/common/job-line.js sends the reader to "Status's What happened", which is Recent runs, on the Jobs tab, now. live: 1 | open |
