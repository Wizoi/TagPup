# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-13 albums cut 4 phone | low: an album's photo on the phone opens the slideshow at it, not the Photo screen the brief named: the Photo screen walks a library view (library-source.js's ids and card windows, its place `{id, at}` in that view), and an album is no view kind; making it one is a view kind in every layer (store KINDS, `_source_of`, library-source.js, navigator-model.js, search-model.js) for one screen. The phone's Collections opens its photos the same way. user action: tap a photo of an album on the phone. | decided: slideshow, as the phone's Collections; a view kind `album` only if the owner wants the facts and Edit sheet from an album |
| B-2 | 2026-12-13 albums cut 4 phone | low: the phone's Albums leaves out a shelf with no album (the desktop shows it with "Nothing on this shelf yet: put an album on it in its editor"), since shelves are edited on the desktop alone. user action: the admin adds a shelf and puts no album on it. | decided: hidden on the phone, an instruction for the desktop's editor being no use there |
| B-3 | 2026-12-13 albums cut 4 phone | low: Albums is the phone's first tab but the page still opens on Today (DECISIONS 2026-12-07, THE PHONE OPENS ON TODAY); the owner's answer put Albums first on the bar and said nothing of the screen the page opens on. user action: open the phone page. | decided: kept on Today until the owner says otherwise; one line, `state.home` in mobile-screens.js startScreens |
