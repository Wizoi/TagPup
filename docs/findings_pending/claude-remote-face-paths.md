# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 People remote door | low: the Faces page's lists (person-faces, person-matches, excluded, photo-details, suggestions) carry each photo's full share path to a signed-in contributor at the remote doors (8091, 8092). The page is a contributor's (auth.NEEDS), not admin-only, and uses the path as a request key (photo-details?path=, photo_path in unname/automatch bodies), a group key, a selection key, a tooltip and the detail text (web/faces/grid.js, decide.js, faces-strip.js, selection.js). Stripping it means id-keying the page and four write/read routes, which is more than a small cut; the family already see paths elsewhere (folders tab, photo panel), and tests/test_the_remote_door.py pins `photo_path` in these lists. live: 0 reports of harm; user action: a contributor opens the Faces page remotely and reads a tooltip. Not built; owner/main session decides whether a path to family is wanted at all. | decided: contributors already see folder paths across the app (folder tree, photo panel), so the Faces page carrying them adds nothing they lack; hiding paths from family would be a new privacy rule for the owner to ask for, then planned as one remote-door reply shaper with the page keyed by id (main session 2026-12-18) |
