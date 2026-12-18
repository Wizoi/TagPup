# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 event gathering settle | low: a gathering's settle (a guest's drop) runs in the fetch job's queue but is not recorded as a run (job_runs): a drop is many small settles, each one a run row in the owner's library and a line on the Activity page; a settle that fails (the library cannot be read) is logged and its candidates wait for the next settle (the next drop, fetch or server start). It also counts as the gathering's fetching, so Finish is refused (STILL_FETCHING) for the moment it runs and the review re-reads until it ends. user action: a guest dropping photos into a gathering. | decided: not recorded; the main session may ask the owner whether the Activity page should list settles |
