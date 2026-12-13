# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-13 UX review | wrong: Help, Privacy and Terms at the remote door render in the browser's default serif font with no brand line and no way back to sign in (they load neither common/fonts.css nor the door's body style). user action: open /help from the sign-in page's footer. | fixed: 733a201a |
| B-2 | 2026-12-13 UX review | wrong: the phone's Today heading names the window the server searched ("December 13, 1970 to 2025", from the library's first year) rather than the years of the photos shown (2003 to 2025). user action: open the phone's Today on photo_index. | fixed: a586898e |
| B-3 | 2026-12-13 UX review | low: the rail's Browse from Home shows "No Folder Open" when nothing was open under Home; a person must find All photos in the Folders tree. user action: open TagPup, click Browse. | fixed: d07ae6e4 |
| B-4 | 2026-12-13 UX review | low: Faces opens on its fourth tab, Folders ("No Photo Selected"), and Suggestions opens with nobody chosen ("No Person Selected"); the empty-state copy says "tuning face tags". user action: click Faces in the rail. | fixed: 9aae68c1 |
| B-5 | 2026-12-13 UX review | low: Tags shows a Face Matching switch, Hide, Add, Rename and Delete on every row at once, and says "Search taxonomy tags", "Add Root Category" and "imgs". user action: open Tags. | fixed: 00b2c8e8 |
| B-6 | 2026-12-13 UX review | low: Status's Now draws one card per library each saying "Nothing is running" (six when idle), pushing Needs you off the first screen. user action: open Status while nothing runs. | fixed: 57fc0bfa |
| B-7 | 2026-12-13 UX review | low: History's and Usage's filters are the browser's unstyled white selects and field in the dark page. user action: open History. | fixed: 5a799fac |
| B-8 | 2026-12-13 UX review | low: Usage shows the heading Popular photos with nothing under it when nothing was opened in the period. user action: open Usage with no opens in the last 30 days. | fixed: 5a799fac |
| B-9 | 2026-12-13 UX review | low: every tab of TagPup's main page is titled "TagPup GUI - Folder Tagging & Metadata Editor", whatever view it shows; the other pages say "TagPup - <view>". user action: open Home and Browse in two tabs. | fixed: 6fe57de1 |
| B-10 | 2026-12-13 UX review | low: Settings' "Keep the full frame" checkbox sits centred in the card, far from its label. user action: open Settings. | fixed: 5a799fac |
| B-11 | 2026-12-13 UX review | low: once a collection exists, the Collections page says nothing of how to add another or more photos (that is Browse's selection panel). user action: open Collections with one collection. | fixed: 6fe57de1 |
