# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 usage cut 3 | low: History's folder filter and a photo's "Last changed by" scan change_files, which has no index of its photos (108,704 rows in photo_index, about 120 ms warm). live: 0 changes with an actor today, so the last change answers in 3 ms; the folder filter is one ask of the admin's. | decided: no index now; an index change_files(photo_id) is a migration on the live libraries, the owner's to choose when changes with an actor grow |
| B-2 | 2026-12-12 usage cut 3 | low: the folder filter does not find a change of face rows alone (a face pass) or an old change whose recorded path is absolute (before roots) of a photo now outside the folder. live: 1,417 absolute file rows of 108,704 in photo_index. | decided: by design; a change is found by its photo's id now or the path it recorded, which covers a folder renamed since |
| B-3 | 2026-12-12 usage cut 3 | low: "Show these photos in TagPup" for a filtered History is not built: no view of the library by a list of ids exists (store KINDS), and the slideshow is no view to browse in. user action: filter History. | decided: left out; a view kind of ids is a Views feature of its own, planned when asked |
| B-4 | 2026-12-12 usage cut 3 | low: a stage turning by itself (Today's, Recent's) counts each photo it shows as opened, so Popular's most opened leans to the heroes of each visit (up to 3 a visit). user action: open Home or Recent. | decided: as briefed (the stage shows a photo large); it counts only while the tab is shown and nothing is over it |
