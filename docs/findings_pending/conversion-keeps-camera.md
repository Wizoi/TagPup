# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-23 CK1 review, Media owner and tagpup-reviewer | wrong: `tagpup/files/clip_carry.py` is in no charter's Scope, so `tests/test_the_test_map.py` fails on the branch; nor is it in docs/ARCHITECTURE.md's clip modules (line 215), docs/domains/media.md, or the `field_values` row's camera record. | open |
| B-2 | 2026-12-23 CK1 review, Media and Files owners | low: the original's box layout is walked twice before the lock (`in_place.packet_held` and `field_values.moov_held`, services/convert.py:388-389), and "layout from a handle, refuse an Unreadable, read the moov whole" is written twice (`field_values.moov_held`, `clip_convert._laid`). One read of the original answers both; one helper over a handle serves original and temp. user action: Convert or Make smaller of a MOV or MP4 | open |
| B-3 | 2026-12-23 CK1 review, Files owner | low: `field_values.camera_given` opens a second `Fields` while `convert_clip` holds one (one Fields an operation). Fix: the caller's `fields` passed through `clip_convert.verified(camera=...)`. user action: Convert or Make smaller | open |
| B-4 | 2026-12-23 CK1 review, Files owner | low: `field_values.CAMERA_READ` re-lists the camera fields `clip_fields` answers; a camera field added to clip_fields later goes unchecked by `verified`. Fix: clip_fields exports the one tuple. user action: a later clip_fields field added | open |
| B-5 | 2026-12-23 CK1 review, tagpup-reviewer | low: the Pixel, iPad and Canon scenarios never failed on the old code as a camera loss (they error on missing names first). Fix: each shape converted with the carry off (old behaviour) is refused NOT_ITS_CAMERA, proving the check sees the loss. user action: Make smaller of each shape | open |
| B-6 | 2026-12-23 CK1 review, tagpup-reviewer | low: `clip_convert.verified` catches `field_values.Unreadable` around `camera_given`, which takes `NotAnswered` too: a share that stops answering during the read-back is said as unreadable camera details, not AWAY as every other away in convert_clip. user action: Convert on a share that sleeps mid-check | open |
| B-7 | 2026-12-23 CK1 review, Media owner | low: a converted copy holds its date in the carried `com.apple.quicktime.creationdate` key and in the headers; `dates.CLIP_DATE_FIELDS` reads CreationDate first and a Date Taken save writes the headers, so a later date save reads back the key's old date. The original behaves so today (13 live hold CreationDate): the copy behaves as its original. live: 13 | open |
