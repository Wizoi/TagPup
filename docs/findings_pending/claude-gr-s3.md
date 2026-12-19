# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 gather S3 | low: Change dates with another zone (`services/gatherings.redate`, POST /api/gather/dates) moves only the window: a candidate already dated from its own file whose Date Taken holds no zone was read in the old zone at arrival (`gather_fetch.arrive`, `dates.instant_taken(raw, kind, zone)`) and keeps that instant, so after a zone change it is off by the two zones' difference and can be shown inside or outside the dates wrongly; a candidate dated by the service or from an offset is right. Re-reading them would need each held file read again (not one write), so this cut does not; the main session decides: refuse a zone change on a gathering holding file-dated candidates, re-date them in a job, or accept as by design. user action: Change dates with another zone on a gathering holding candidates dated from the file (live: 0 zone changes so far, the three gatherings all in one zone; gathering 3 holds 88 candidates dated from the file, how many of them hold no offset unknown without reading the files). | open |
