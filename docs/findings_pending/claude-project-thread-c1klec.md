# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 collections cut 3 | low: on the phone, the slideshow opened from a collection is not a step of history: Back with it open goes up a screen (from a collection to the list) and puts the show away, rather than closing the show alone. user action: tap a photo of a collection, then the phone's Back. | decided: leaving the place closes the show with it (mobile-collections.js showCollections and leaveCollections); a history step for the show would make a second kind of sheet on the screens' one `sheet` flag (mobile-screens.js), for one Back |
| B-2 | 2026-12-12 collections cut 3 | low: the phone's add sheet is the pages' own question (web/common/dialog.js askOwner, as the Edit sheet's "Close without saving?" is), not a sheet step of history: the phone's Back does not close it. user action: tap Add to... on a photo, then the phone's Back. | decided: the same question the desktop asks, shared through collections-calls.js; the Photo screen's one sheet step is the Edit sheet's (mobile-edit.js sheetStep answers every sheet step on that screen), and a second would need it to tell them apart |
