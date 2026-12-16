# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-16 event gathering N1 | low: two tabs pressing Create for one folder within one request's time can still make two gatherings of it: POST /api/gather/create does not refuse a second gathering not finished of a folder, and the page only asks /api/gather?folder= before it creates (gather-new.js), which narrows the race but cannot close it. user action: Gather photos for this folder in two tabs, Create pressed in both at once. Fix at the one writer: gatherings.create refuses (or answers the existing one) inside its write transaction. Owner: Integration/Data. | open |
| B-2 | 2026-12-16 event gathering N1 | low: the V55 scenario's fake answers POST /api/gather/create, /api/gather/sources/add, /api/gather/google/session and /api/drop/make with replies spelled from the spec, not from a fixture the real route wrote: none of the four is in write-replies.mjs WRITE_ROUTES (the #3342 rule), so a route that changes its reply's fields is not caught by the page test. user action: any gathering made or source added. Fix: the real routes' replies held in gather_replies.json by the Python test that writes it, and the four routes added to WRITE_ROUTES (G2 and O1 add theirs when they land). | open |
