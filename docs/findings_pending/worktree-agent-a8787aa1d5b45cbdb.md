# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-04 | data: the server takes a title cleared under a caption: save_photo refuses a caption with no title (#3732, its rule) but not a title-only save of "" on a photo holding its own title and a caption, which leaves the Description shown as the title (fields.title_of) and the record's caption ""; a page still holding title "" then saves anything (a tag) and _caption_moved clears that Description from every caption field, the caption lost with no word. The PC page refuses it from caption cut 3 (caption-box.js captionWithoutTitle, the panel's title and a card's), the phone page (mobile-edit.js, one Save of the title) and the server do not. user action: clear the title of a photo holding a caption on the phone page, then save it again (live: 8,393 photo_index photos show a caption, 51 kr-track, 585 mu_dance, 1 MVYSO, counted 2026-12-04) | open: tagging.save_photo refuses a save whose file would hold a caption and no title of its own (the CAPTION_NEEDS_TITLE rule, Files); the phone's box is cut 4 |
