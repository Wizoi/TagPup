# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 worker gr-s4-rerun | low: closes #5138: the owner answered it (DECISIONS 2026-12-18, "GATHER: A DONE SOURCE RUNS AGAIN ON THE OWNER'S PRESS"): a press on a done source runs it again, only the owner's, only the photos not candidates already. user action: Change dates, then Look in on a done OneDrive source. | fixed: cfc62309d (POST /api/gather/fetch `again`: gather_review.runs_again starts a done OneDrive source over in the press's write, over the window as it is; to_fetch stays the job's, the shown state's and the poller's rule; I48 WidenedThenRunAgain, TwoPressesWhileTheRunGoes and ARunAgainCutOffPartWay fail on the old code; #5138 closes fixed with it) |
| B-2 | 2026-12-18 worker gr-s4-rerun | low: a done OneDrive source run again counts this run alone (fetched, seen, failed start at 0, gather_review.from_start, as a source started over by sources/add does), so its line says "1 taken in, 4 sent before" where the 4 are this gathering's own earlier photos from it. user action: Look in again on a done OneDrive source. | decided: the line tells what the last run did, the gathering's counts tell the whole; one rule for every start-over (from_start), not a second count |
| B-3 | 2026-12-18 worker gr-s4-rerun | low: no page sends `again` yet: the workbench's source line hides its Fetch again for a done source (web/workbench/gather-sources.js), so the owner cannot run a done OneDrive source again from a page until V3. user action: look for a way to run a done OneDrive source again on the workbench's Gather view. | decided: the button is V3's (the step strip's source cards send `"again": true` on Look in); the workbench's gather page is deleted in V4, so nothing is added to it |
