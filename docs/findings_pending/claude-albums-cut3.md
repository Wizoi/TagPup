# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-13 albums cut 3 | low: docs/plans/albums.md says a cover or header no longer in the album falls back to the first suggested photo at read time; cut 3 keeps cut 2's fallback to the album's first photo, since a suggestion at every read of /api/albums and /api/albums/one would decode up to 200 thumbnails per album per page load. user action: delete or hide an album's chosen cover. | decided: the read stays the first photo; the editor fills a moved cover or header with the top suggestion (fillPicks on `*_moved`), and Publish or Save writes it |
| B-2 | 2026-12-13 albums cut 3 | low: the plan names `tagpup.runtime.begin` for the prompt's vector; begin loads the library's photo index and builds a whole suggester for one text embedding. user action: Pick again in the editor. | decided: Runtime.text_vector, beside begin, takes the same lease, the same refusal of another model set and the same _RunTurn on the card for one embed_text, then gives the turn up |
| B-3 | 2026-12-13 albums cut 3 | low: a face with no recorded detector certainty (prob NULL) counts as one the detector is sure of. live: 80,056 of photo_index's 176,119 faces (counted read-only 2026-12-13) | decided: every stored face passed the detector's own cut when it was made; a NULL prob is an older row, not an unsure face |
| B-4 | 2026-12-13 albums cut 3 | low: the sharpness and light cuts were set on synthetic pictures, not on the live thumbnail cache, which a worker may not open. user action: the owner opens Change on a real album. | decided: they drive only the reason's words and a share of the score; the owner looks at one real album's Change, and the cuts are constants in albums._score |
