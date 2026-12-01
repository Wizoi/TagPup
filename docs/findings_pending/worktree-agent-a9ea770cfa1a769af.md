# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-30 | low: a row under none of a library's roots, in a library that has roots, can never be removed by sync, so its file gone leaves it missing for good: `sync._removable` confirms a row's root before removing it and such a row has none (`roots.locate` is None). live: 304 rows of photo_index (all on the C drive, in 2 folders; 303 found on disk by a whole sync's walk, 1 not: the .mp4 of #3630) and 387 of kr-track (on the share, in 7 folders, all on disk), counted read-only 2026-11-30; mu_dance and renton_parkrun hold no roots in their settings and are not concerned. Since #3630's fix the gone row costs no read, but it is reported missing by every whole sync. For the owner to decide, nothing built: (a) leave it, the row a reminder (by design: sync removes only what it can confirm); (b) let a whole sync remove a row under no root whose own folder is confirmed there and listed (the folder, not a root, as the confirmation: a change to DECISIONS 2026-10-28's rule, one-way for the rows it removes); (c) the owner removes the one gone row's folder from the library (`services.faces.remove_folder`, journaled; its folder is gone, so only that row goes); (d) add the C drive folders as a root of photo_index (a new root: the rows root-marked by its owner's path). | open |
