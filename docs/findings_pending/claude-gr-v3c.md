# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 worker gr-v3c | low: the compare overlay's K (gather-compare.js keep) keeps the frame chosen and rejects the pair's other pending, kept or duplicate frames, as the workbench's Keep this one does (gather-decide.js keepOne), rather than only keeping it: the canvas says "keep one, or both" and B keeps both, so K alone settles a pair. Decided by the worker, the canvas's wording; the owner may want K to keep only. user action: K on a frame of a near pair. | decided: K is Keep this one, B Keep both, X reject alone (the canvas's three choices) |
| B-2 | 2026-12-19 worker gr-v3c | low: the Near matches chip pressed on both narrows the grid to the near matches (as before) and opens the compare overlay over it (gathering-decide.js chipPressed); pressed off it goes back to the Show and opens nothing. A title and caption typed and not saved are let go when the owner leaves the gathering's view, said on the status line, not asked (gather-describe-row.js describeFollowsView). user action: the chip pressed; a navigator row clicked with the row typed in. | decided: the chip is the canvas's "near match to check" opener; leaving says what was not saved |
