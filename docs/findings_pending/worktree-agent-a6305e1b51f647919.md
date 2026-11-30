# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-30 | wrong: a whole sync of photo_index reads every new file it found to pair one missing row no read can pair: `sync._pair_moves` reads all the new files stamps left (13,448, in 142 folders, all in folders to review; about 15 min at 0.068 s a file over the share, and again in `_gone_again`'s second walk before a removal) whenever any row is left, though a file pairs only by identity (any folder) or by its preserved name in the row's own folder (`relink_photos.pair`), and the one missing row holds no identity and its folder is gone, so no file can pair it; and it is not removable (`_removable` 0), so every whole sync reads them again. With no left row holding an identity, only the files in the left rows' folders need reading (here, none). Counted read-only 2026-11-30: 60,355 rows, 73,802 files on disk, 1 missing row (identity False, 0 new files in its folder), 13,448 new files read. Not fixed in this branch (one concern: its progress, #3628). | open |
| B-2 | 2026-11-30 | low: decided in the fix of #3628: the read after a sync's walk tells its run `done` of `of` (the counts the index already says), so the Activity page reads it with its existing arm, "reading what changed, 120 of 800 photos", not a new "files" wording; the files read are photos and clips, as the index's are. user action: a whole sync that finds a folder moved or renamed outside TagPup. | decided: the page's one "N of M" arm, no second wording |
