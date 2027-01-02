# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install B3 | low: the bin's listing (`recycle_bin.deleted_files`) counts and sums every kept file and `/api/deleted` shows the first 1,000 of them, where the plan's "See and empty" said the list is cut and says "at least"; a whole Empty is held to a digest of every file (`seen`), so "nothing removed that was not listed" holds without the page sending thousands of items back, and a delete or another tab's Empty since the look refuses it, nothing removed (tests/test_the_owner_empties_the_bin.py). live: 0 (no kept folder holds a file in a live library until B1's bin is installed). | decided: counted in full, shown to 1,000, a whole Empty held to the digest |
