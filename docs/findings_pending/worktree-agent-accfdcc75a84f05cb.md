# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 worker on #5637, its sandbox baseline (kr_band copied, photos read from the share) | low: the first screen of kr_band's event folder (115 photos: 96 photos of median 8.2 MB, 19 clips up to 1.6 GB) draws its 12 thumbnails only after 15-18 s cold (17.5, 17.7 s on the old grid; 16.3, 15.4 s with the grid's four at a time), single thumbnails taking up to 25 s: each is made from the whole file over the share (a clip's from its poster). Since the grid's fix (four at a time, let go under an open photo) it no longer holds the photo opened, but the owner still waits that long for the grid itself in a folder seen for the first time. live: 115 in the folder measured; the CLI's `thumbs warm` (tagpup.services.thumbnails.warm) already makes them ahead of time, run by nothing automatic. Which clips and photos are slow was not split out. | open |
