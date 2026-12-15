# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-15 event gathering F4 | wrong: the venv holds no time zone data (no `tzdata` package; zoneinfo finds no IANA zone on Windows, `zoneinfo.ZoneInfo('America/Chicago')` raises), so `gather_clusters.suggest` refuses every gathering on this PC with "The gathering's time zone, X, is not one this PC knows." The gathering's zone is an IANA name (F1). Fix: add `tzdata` to requirements.txt and install it (main session's call; a worker does not change the owner's venv); the scenario test writes its own zone file so it runs either way. | open |
| B-2 | 2026-12-15 event gathering F4 | low: the owner's rule "a cluster inside an existing folder's dates is offered to that folder", read literally, offers nearly every backfill day to a folder of years: in the largest library 3,867 of its 4,155 days with a photo lie inside a folder whose Date Taken spans over 31 days (157 such folders, counted read-only 2026-12-15). Built: only a folder of an event's shape, at most `EVENT_DAYS` 3 days (the plan's S3 count), the narrowest, is offered; "dates" read as calendar days, a cluster's first and last day inside the folder's. live: 3867 | decided: gather_clusters.EVENT_DAYS, an event's shape as S3 counted it; for the owner to confirm |
| B-3 | 2026-12-15 event gathering F4 | low: a cluster's gap (`GAP`, 2 hours with nothing taken) and which candidates are clustered (pending and approved: still to file, `gather.UNFILED`) are values the owner never chose. user action: any gathering with out-of-window shots. | decided: GAP 2 hours, pending and approved; constants in gather_clusters.py and store/gather.py, for the owner to confirm |
