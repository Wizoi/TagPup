# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12, usage cut 2 (timing) | low: Popular for a year or everything kept takes 337-366 ms (summary 289-298 ms) against the 300 ms budget, in a sandbox usage file of 5 people x 90 days x 2,000 rows a day (180,000 rows, 57,341 photos) against the largest library's folders; 7 and 30 days take 84 and 170 ms. Summary and popular each read the period's rows: one read for both would halve it. user action: the admin choosing Last year or Everything kept on Popular. | open |
