# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 event gathering, owner | wrong: a OneDrive folder chosen as a source of an EVENT's gathering brings every photo and video in it, whatever its date (tagpup/services/gather_fetch.py, _Run._pages: only the by-date walk passes its page through onedrive.dated's window; a chosen folder's page goes through onedrive.items whole), so a family's shared folder of years floods an event's queue. The owner decided (2026-12-18, "Only near the dates") that a folder on an event's gathering brings only the items near its dates, the by-date walk's window and its 14 h margin; a backfill's (no event folder) keeps taking the whole folder. live: gathering 2 of the gather file (a one-day window) holds 550 candidates from OneDrive, 487 pending and 39 found duplicates dated past the window and its margin, its chosen folder still fetching (counted read-only 2026-12-18). | open |
