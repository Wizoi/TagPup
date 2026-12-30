# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 door-hardening review | low: the `title` and `tag` kinds of `validation.KINDS` had no at-most size, so one contributor's write could put a title of about 2 MB into a photo's XMP and its row, which every card then carries. user action: a contributor posts /api/photos/write with a 2 MB title. | fixed: a title is at most 2,000 bytes and a tag 500 (the longest live: 135 and 42 bytes, counted read-only 2026-12-30), refused at the write; `test_tag_a_photo_read_it_back_and_undo`, `test_a_title_or_tag_past_its_size_is_refused_and_a_long_real_one_is_saved`, fails on the old code |
