# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-14 owner | wrong: a collection open lists every photo of its folders flat under the folder tiles (collections-page.js, mobile-collections.js page `reply.ids`); a folder is one live entry, only photos added on their own are listed (`held`, which the server gave in the order added, not the views' order) | open |
| B-2 | 2026-12-14 owner | wrong: the slideshow shows each photo's thumbnail, then jumps to the 1,600 px copy once loaded (web/common/slideshow.js reads the large copy only when the photo is shown); the next ones are not read ahead, nor at the device's size | open |
| B-3 | 2026-12-14 owner | wrong: the slideshow's Previous and Next are 44 px buttons and a click beside the photo closes it, so a click aimed at stepping leaves the show; it has no speed setting | open |
