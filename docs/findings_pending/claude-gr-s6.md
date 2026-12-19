# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 gather redesign S6 | low: drop's old `_ended` took a link with no closing instant (drop_closes_at NULL) as ended; S6's `_late` has no such arm, since make and reopen always write one. live: 0 (of the 3 drop links in the live gather file, counted read-only 2026-12-18) | decided: no live instance, the arm not written |
| B-2 | 2026-12-18 gather redesign S6 | low: reopen still refuses a link whose date has passed unless it is given a new date (CLOSED_ALREADY, its sentence reworded), though a live link past its date now takes files: kept as it was, the owner chose no default for it. user action: Close a link, then Reopen it after its date without a date | decided: kept as built; whether a reopen past the date should open it as late is the owner's question |
| B-3 | 2026-12-18 gather redesign S6 | low: a chunk under way while the owner makes the link again (make) is still taken in: `_open_until` asks whether the gathering's link is open, not whether it is still the link the request came by, and make's remove_unfinished leaves the upload a request is writing. user action: Make a new link while a guest's last chunk is being sent | open: older than S6 (the old _still_open asked the same) |
