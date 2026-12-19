# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 gather V3d | low: closes #5168 at merge (a backfill's Save on the TagPup page: its suggested folders, Create folder, Choose the folder after folder_gone). user action: Save on a backfill gathering, or on an event whose folder was renamed outside TagPup. | fixed: 68a9861d9 gathering-save.js; scenario V63 (tests/frontend/scenario-naming-a-gathering-and-saving-a-backfill.test.mjs), which fails on the old code (a backfill's Save was disabled) |
| B-2 | 2026-12-19 gather V3d | low: closes #5193 at merge (OneDrive's Choose a folder... on the Select step's OneDrive card). user action: Choose a folder... on the OneDrive card. | fixed: 300e92a38 gathering-sources.js browseTo/useFolder; scenario V61's Choose a folder test, which fails on the old code (no such button) |
| B-3 | 2026-12-19 gather V3d | low: a backfill's Next on the Name step whose reply never came back (the network dropped mid-request) may have made the gathering, and a second press makes a second backfill: a backfill has no folder for the server's one-open-gathering rule to key on. user action: press Next on a backfill, lose the connection, press again. | decided: the step says the gathering may be made; a second backfill is visible and can be cancelled, nothing is copied by it; a folder's or a new folder's gathering is made once (409 gathering) |
