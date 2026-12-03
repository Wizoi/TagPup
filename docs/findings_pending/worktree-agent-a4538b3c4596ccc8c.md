# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-03 | low: a save that moves a caption shown as the title into the Title (tagging._caption_moved, and the one-off scripts/promote_captions_to_titles.py, which writes the save's rule) patched in place sets XMP:Title alone (DECISIONS 2026-11-03, A KEYWORD OR CAPTION SAVE WRITES THE XMP COPY ONLY WHEN THE FILE IS PATCHED IN PLACE) yet clears IPTC:Caption-Abstract, EXIF:ImageDescription and XPComment in the same patch: a reader of IPTC or EXIF alone then shows neither title nor caption where it showed the caption before (seen on a test JPEG written as Lightroom writes one: after the promotion IPTC:ObjectName is empty and every caption field cleared). A reader of XMP (Lightroom, TagPup) shows the title. Whether the owner's gallery reads XMP decides whether it matters; asked before the script's --apply. live: 377 (the photos the promotion would write: 359 photo_index, 1 kr-track counted from the index 2026-12-03, 17 app_store from its dry run). | open |
| B-2 | 2026-12-03 | low: scripts/promote_captions_to_titles.py has no row in the scripts table of docs/DEVELOPMENT.md (the sibling one-off, scripts/clear_duplicate_captions.py, has one at "Deleted once it has run on the three libraries"): the one place that says a one-off exists, how it is run and when it is deleted does not name it (CLAUDE.md: a one-off is deleted only when its dry run says 0 left, the merge saying so). Reviewer of the branch, 2026-12-03; no guard. live: 1 (the script). | open |
