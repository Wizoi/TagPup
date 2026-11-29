# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-29 | wrong: Files: picture review (cut 2): a JPEG whose newest write was a patch in place (the own writer, most saves) has no picture CRC in its record, so its review only decodes it, and Pillow decodes a 640x480 noise JPEG with 1, 5 or 25 bytes flipped at a 64-byte stride without an error (only 70 flips failed; checked 2026-11-29 in a scratch script): the damage of 2026-11 would mostly pass as ok on a patched photo. Carrying the CRC of the last rewrite or of the last ok review through later patches (a patch leaves the picture untouched) would close it; a new meaning for what a review compares against, so asked, not built. user action: a tag saved to a JPEG | fixed: 31883810; wrote 0 (tests: the three scenarios of 25 flips after a patch failed on b9af2443 and pass) |
| B-2 | 2026-11-29 | low: Data: write_audit.owed, last_review and damaged read every record of the library's audit (headers decompressed too) on each run and each doctor check: at the 50 GB cap that is a 50 GB read a day. live: 0 (no audit file on any library; counted: data/audit does not exist) | decided: no live instance, not built |
| B-3 | 2026-11-29 | low: Files: the write audit's header span ends in two places: a rewrite's (field_values._same_picture) at the first scan's marker (containers.Jpeg.image_offset), a patch's (in_place._header_of) after the scan's header, 14 bytes on for a 3-component JPEG; write_audit's docstring says both are "a JPEG's start to its first scan". The picture review's `_picture_length` reads where the picture starts from the header itself to cover both, a rule that would be one if the patch recorded its span to the scan. user action: a tag saved to a JPEG by a patch, then one by a rewrite | ? |
