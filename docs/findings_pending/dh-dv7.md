# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (insider) | low: a viewer's photo panel reads the file when it differs from its row, so a hidden tag written to the file but not yet indexed is not withheld (`tagpup/services/library_view.py`, `photo`). user action: a photo tagged hidden in another program before a sync | fixed: a viewer's panel answers from the row, never reading the file; test_a_file_tagged_elsewhere_is_shown_to_a_viewer_as_its_row_says_until_the_sync (tests/test_a_viewer_is_not_shown_the_hidden_tag.py) failed on the old code |
