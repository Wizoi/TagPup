# Closed findings 4751-5000

Rows moved byte for byte from [findings.md](../findings.md) when their status closed (fixed, built, decided, accepted, ...); their numbers never change. Open rows are in findings.md.

| # | Found | Finding | Status |
|---|---|---|---|
| 4751 | 2026-12-15 follow-up review of event gathering F1 | wrong: `share_links.of_collection` counted a photo of no document id among those Update link would add, while `_frozen` leaves it out: the share sheet said "1 new photos" for good and Update link added 0. live: 1. Second fix of #4748: the single place is share_links._held, which _frozen and of_collection both ask; guarded by tests/test_the_admin_shares_a_collection.py (test_a_photo_of_no_document_id_dropped_into_a_shared_folder_is_never_told_new) | fixed: 66bc1325 (share_links._held, asked by _frozen and of_collection; the test failed before) |
| 4752 | 2026-12-15 follow-up review of event gathering F1 | low: docs/SPEC_TAGPUP_GUI.md's `/api/shares/make` and `/update` did not say that a photo of no document id is left out of a link (`count` smaller than the collection) nor the NO_IDENTITY 400, and `update`'s docstring did not name it. user action: share a collection holding a photo the index gave no document id. | fixed: 8dcd0144 (the spec's make and update; update's docstring in 66bc1325) |
