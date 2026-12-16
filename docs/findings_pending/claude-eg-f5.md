# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-15 event gathering F5 | low: POST /api/gather/sources/add and /sources/takeout answer 409 while ANY source of the gathering is being fetched (the route asks FETCHER.fetching by gathering), where the contract says "while that source's fetch runs". user action: add a OneDrive folder while a Picker session of the same gathering is still fetching. | open |
| B-2 | 2026-12-15 event gathering F5 | low: a fetch stopped by an update's drain is not resumed by the new server: each source shows "stopped" with "Fetch again goes on from here" and waits for the owner's Fetch again (resuming on its own at start would be automatic work on the owner's accounts: asked, not built). user action: install while a Picker session is fetching. | open |
| B-3 | 2026-12-15 event gathering F5 | low: decision: a fetched item's taken_at is the held file's own Date Taken read in the gathering's zone, and the service's date (Picker createTime, OneDrive photo.takenDateTime) only where the file holds none, so one photo from two sources dates alike (Google's createTime of an Exif date with no zone is Google's guess of the zone, hours from the zone-read date, and F3 stacks only within 2 s). user action: the same photo picked from Google and dropped by its photographer. | open |
