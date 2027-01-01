# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 linux-install L1 build | low: the daily review of written files reads at Windows' background priority (`services/picture_scrub.py` `_low_priority`, SetThreadPriority begin and end); off Windows it now reads at its own priority, since a thread's priority lowered there (setpriority of its thread id) is raised again only by a process holding CAP_SYS_NICE, which TagPup's user is not, and the scrub's thread also appends to the audit, whose lock a save waits on. user action: the daily review run on a Linux install. | decided: off Windows no priority change; Windows unchanged (li-l1) |
