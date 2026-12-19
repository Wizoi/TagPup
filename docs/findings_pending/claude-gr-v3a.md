# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 worker gr-v3a | low: Change dates on the TagPup page (gathering-head.js changeDates) cannot say before the change how many photos fall outside the new dates, as the Cancel.dc.html board draws it ("7 photos you gathered are outside the new dates"): POST /api/gather/dates counts inside/outside only in the write that changes them (gatherings.redate), so the page says the count after, on the status line, with "Nothing is deleted". A count before would be a dry-run arm of redate (Integration), not a page copy of gather._OUT_OF_WINDOW. user action: Change dates narrowing an open gathering. | open |
| B-2 | 2026-12-18 worker gr-v3a | low: decided in V3a, Finish's "let them go" (409 still_approved) moves the kept ones to rejected (POST /api/gather/decide) and asks Finish again, rather than Cancel: the gathering ends finished, not cancelled, as the owner pressed Finish. user action: Finish with kept photos unsaved, Let them go. | open |
| B-3 | 2026-12-18 worker gr-v3a | low: Save on the TagPup page is held for a backfill (no folder_name): picking its folder from the suggested folders, Create folder and Choose the folder after folder_gone are not ported from web/workbench/gather-import.js, so the page says the server's sentence and the workbench's Gather view (serving until V4) saves a backfill. Port or decide before V4 deletes the workbench. user action: Save on a backfill's head, or on a gathering whose folder was moved outside TagPup. | open |
| B-4 | 2026-12-18 worker gr-v3a | low: the Change dates dialog leaves out the board's "press Look in on a source to fetch the new days": while owner question #5138 is open a done OneDrive source fetches nothing on Look in, so the sentence would be false for it; it says only "Making the dates wider brings in nothing by itself." user action: Change dates widening a gathering whose OneDrive source is done. | open |
