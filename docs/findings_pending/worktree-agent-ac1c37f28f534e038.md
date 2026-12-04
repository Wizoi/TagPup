# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-04 | low: `fields.caption_of` takes a Description equal to the photo's own title as its caption, as the plan words the rule ("the first of DESCRIPTION_COPIES when the photo holds an own title"), not as "none": the title and the caption are two values, and a save of the title alone then never changes the caption (`tagging._caption_moved` clears a Description only on a photo holding no title of its own), so the record a title save leaves in the page needs no caption of its own until cut 2 writes one. Its cost: the caption box of cut 3, which opens itself on a photo holding a caption, shows the title's text a second time on these photos until the duplicate sweep of DECISIONS 2026-11-06 clears them. live: 662 (26 photo_index, 51 kr-track, 585 mu_dance, 0 renton_parkrun, counted 2026-12-04 from the rows' raw_metadata) | decided: the plan's rule as written, tested in test_a_photos_title_and_caption; the sweep, not the reader, is what clears a duplicate |
| B-2 | 2026-12-04 | low: from cut 1 of the caption field every clip's panel says "Not edited here: caption." (a clip's `writes` leave the caption out, and the page now has a `data-writes="caption"` control), while the page shows no caption of any photo until cut 3 builds its box. user action: open any clip in the panel (2,927 photo_index, 5 kr-track, 4 mu_dance, 56 MVYSO clip rows, counted 2026-12-04) | decided: the plan puts the writes name in cut 1 and the box in cut 3; install cuts 1 to 3 together |
