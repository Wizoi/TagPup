# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 public share links design | low: a photo's JPEG comment (its COM segment) is carried into every JPEG TagPup makes from it: the smaller copy (`files/images.smaller_copy`, so thumbnails and the large view's copy) and a face's crop (`crop_jpeg`), since Pillow saves `im.info["comment"]` unless told otherwise; EXIF and XMP are already dropped. A comment can hold a name; it matters for public links, which promise a picture with no metadata. Checked 2026-12-12 with a made-up JPEG, Pillow 12.2.0. user action: a camera or app that writes a JPEG comment, then any thumbnail, large view or face crop of that photo. | open |
