# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 sv-3 (storage-view SV3) | low: `Watch._write` adds "This look could not read the card" to every record written `kept` true, and `_growth_judged` writes growth `kept` when the process table was not read, not the card; the new `disk` state, kept through a look whose `disk_usage` failed, so writes its own sentence ("This look could not read the disk") without `kept` rather than take the card's. live: 0 (growth records written kept in this PC's 329 resource record files, counted 2026-12-30). | decided: no live instance, not built |
