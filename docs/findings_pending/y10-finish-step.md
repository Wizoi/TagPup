# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 gather Y10 | low: the decision says step 3 shows done "when no kept candidate waits to be saved"; read alone that ticks Approve on a gathering that has brought nothing or decided nothing, so gathering-select.js ticks it only once at least one was saved and none kept waits. live: 1 (gathering 4: 71 saved, 0 kept waiting, so ticked). | decided: done needs a Save to have happened and none kept waiting; a gathering with nothing saved shows step 3 open, which matches the owner still having work to do there |
| B-2 | 2026-12-19 gather Y10 | low: a backfill's kept ones have no folder of their own, so step 4's Save N and finish could only be refused by the Save (NAME_A_FOLDER); step 4 instead turns the button off and says they are saved into folders from Save above first. live: 0 open backfills (4 gatherings counted read-only, 1 open, an event's); user action: a backfill made on the Name step with photos kept. | decided: the button is off with its sentence, no second Save path; the server refuses it the same way if asked |
| B-3 | 2026-12-19 gather Y10 | low: step 4 shows its grid as the gathering's Saved (show=saved in the address); a reload there opens on Approve with the Saved grid and the Showing menu saying Saved, because the first draw never picks step 4 (the decision: never jumped to). user action: reload while on step 4. | decided: the step changes only at the owner's press (DECISIONS 2026-12-19); the grid and its Showing still say what is shown, and Finish in the strip is one press away |
