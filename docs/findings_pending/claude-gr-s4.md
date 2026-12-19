# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 worker gr-s4 | low: tests/test_an_event_gathered_from_every_source.py TheEventFolderRenamedOutsideTheApp fails about half its runs on the trunk (954893f60, 2 of 4 runs, counted in a git archive copy): the import after Choose the folder is answered 409 "The folder is being indexed" because the index-start just before it has not ended. user action: none (a test race), seen in this worker's runs. | open |
| B-2 | 2026-12-18 worker gr-s4 | low: Look in on a OneDrive source that is done fetches nothing (gather_fetch._Run._begin returns None for DONE, the trunk's rule, kept by S4), so a done by-date source does not list again after Change dates (S3: "a running fetch keeps its window until the next Look in"); whether a press on a done OneDrive source lists it again from its start is the owner's to decide for V3. live: 4 OneDrive sources done of 5 sources (gather file, counted read-only 2026-12-18). | open |
