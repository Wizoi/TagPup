# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-11, Faces page photos by id | wrong: tests/frontend/faces-undo-puts-faces-back.test.mjs line 40 fetches `${REAL.tuner}/...`, and REAL has no `tuner` since the Faces page became a page of TagPup, so test_pages_against_the_real_server.test_identify_faces_ignore_assign_and_undo fails on this branch (ERR_INVALID_URL, "undefined/unknown_faces1/api/unmatched-faces/person-matches"); a test break, not the product: REAL.tagpup is the one server now. Not this task's file; left for the Faces-as-a-page worker. | fixed: acddcc62 |
| B-2 | 2026-12-11, Faces page photos by id | low: /api/face-matches-unmatched (New Person's matches) was not given a photo_id: New Person shows only each face's crop (/api/face-crop?id=), never its photo, so no caller would read it (live: 0 callers). Added to the three lists whose faces Face Crop Details and its zoom open (person-faces, the Identify grid, the excluded list). | decided: no reader; a key with no caller is not added |
