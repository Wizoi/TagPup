# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-14 owner | wrong: a collection open lists every photo of its folders flat under the folder tiles (collections-page.js, mobile-collections.js page `reply.ids`); a folder is one live entry, only photos added on their own are listed (`held`, which the server gave in the order added, not the views' order) | fixed: a7423e41 |
| B-2 | 2026-12-14 owner | wrong: the slideshow shows each photo's thumbnail, then jumps to the 1,600 px copy once loaded (web/common/slideshow.js reads the large copy only when the photo is shown); the next ones are not read ahead, nor at the device's size | fixed: 2545323b, 99cee526 |
| B-3 | 2026-12-14 owner | wrong: the slideshow's Previous and Next are 44 px buttons and a click beside the photo closes it, so a click aimed at stepping leaves the show; it has no speed setting | fixed: 2545323b |
| B-4 | 2026-12-14 review of claude/project-thread-e5l9j3 | wrong: the phone's slideshow (mobile.css, which does not link today.css) keeps the old three-column frame, so the new order (prev, next, figure) puts the photo in the 3rem column, half off the screen; the halves and the speed slider are unstyled there | fixed: 99cee526 |
| B-5 | 2026-12-14 review of claude/project-thread-e5l9j3 | wrong: the slideshow's read-ahead chain checks its own set of photos near, always true, so a chain from a photo left behind keeps asking device-size copies and refills `large` (30 quick steps held about 34 decoded copies, not 5) | fixed: 99cee526 |
| B-6 | 2026-12-14 review of claude/project-thread-e5l9j3 | low: the slideshow's copy is sized for the screen's long side, not the box the photo is drawn in: a phone at 3x asks 2560 px for a box drawn about 1923 px at most; user action: any slideshow on a phone | fixed: 99cee526 |
| B-7 | 2026-12-14 review of claude/project-thread-e5l9j3 | low: docs/SPEC_TAGPUP_GUI.md still says a collection open pages `ids`, and does not give `held`'s order; user action: reading the spec | fixed: 99cee526 |
| B-8 | 2026-12-14 review of claude/project-thread-e5l9j3 | low: a speed change while the next card batch is still out loses the play timer's handle (the WAIT race reuses `show.timer`), so a second change that turn does not cancel it; user action: drag the slider at photo 200 while playing | fixed: 99cee526 |
