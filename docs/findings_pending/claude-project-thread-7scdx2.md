# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-11 | wrong: Recent's card does nothing when its folder's grid is already open under Recent (open a card, press Recent, open the same card): `openLibraryView` returns on a view already open, so Recent stays open (web/tagpup/recent-page.js folderCard; Today's `leaveTodayFor` closes itself instead). | open |
| B-2 | 2026-12-11 | wrong: "Back to On This Day" shows on a grid opened from Recent and leads to Recent: Home, open a grid, Back, press Recent, open a card. `closeToday` drops `state.entries.today` only while the hash is still `#today`, and the rail's Recent has already replaced it (web/tagpup/today-page.js closeToday). | open |
| B-3 | 2026-12-11 | low: the rail scenario's Recent fixture spells folder paths with forward slashes, a shape the server never sends (live: 72 folders, every one native with backslashes, in three live libraries' replies). | open |
| B-4 | 2026-12-11 | low: Recent's `daySaid` reads a Date Taken written with dashes, which no library holds (live: 0 across the six libraries; the dashes are time-zone suffixes after a colon date). | decided: no live instance, not built |
| B-5 | 2026-12-11 | low: Recent's rule that only the last ask's reply, for the library still open, is drawn has no test (user action: press Recent twice while the first read is slow). | open |
