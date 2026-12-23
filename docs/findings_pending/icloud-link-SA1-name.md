# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-23 reviews of icloud-link-SA1-name | low: the kinds an album item may be held as were written twice (icloud_link's `_HELD_AS` beside drop's `ENDINGS`), drop's mov-versus-mp4 test was a second copy of `containers.head_kind`'s, an album item's kind came from Apple's mediaAssetType not its bytes, `named` applied `safe_file_name` that `take_in` applies, and a PNG (15 of the owner's library's 25 assets) was refused. user action: an album holding a screenshot | fixed: 05c5afc34 |
| B-2 | 2026-12-23 reviews of icloud-link-SA1-name | low: bytes of a kind the library does not take (a HEIC, HTML) counted the item missed, so `_album` kept no ctag and the card said "Fetch again tries them again" for ever: every Fetch listed the album and downloaded the item again. user action: an album holding one HEIC derivative | fixed: c6e9ab6c7 |
| B-3 | 2026-12-23 reviews of icloud-link-SA1-name | low: #5677 and #5691 were both closed `fixed`, but only the name half is fixed; `_address` still refuses a `url_path` failing `_FILE_PATH`, whose shape is still unmeasured. user action: the first real paste that lists items | fixed: ba5a64bc6 |
