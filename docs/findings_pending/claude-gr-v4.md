# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 gather V4 (claude/gr-v4) | low: the workbench's Gather view (deleted in V4) let an event's gathering file one out-of-window cluster into a different folder (gather-import.js importInto: a suggested folder's Import into, Create folder); the TagPup page offers suggested folders to a backfill alone (web/tagpup/gathering-save.js), so an event's guests' shots from another day are saved into the event folder or rejected. user action: the owner gathers a wedding whose guests also sent an afternoon from the day before and wants it in its own folder. Not ported here (brief, V4). | open |
| B-2 | 2026-12-19 gather V4 (claude/gr-v4) | low: the TagPup page had no list of a library's gatherings; the rail's Gather now opens the Name step, which lists the gatherings not finished under its form (GET /api/gather), each a link to its view, since the one open gathering on the live library (gathering 3, counted 2026-12-19) is a backfill that no folder leads to; a finished gathering is listed nowhere on the desktop (the workbench listed them apart). live: 2 finished gatherings. | decided: the Name step lists only the gatherings not finished; a finished one's files are let go and nothing is left to review in it |
