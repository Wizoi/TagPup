# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 work #5066 | low: favorite.js keeps what only the panel's Favorite and Unfavorite used, gone with #5066: heart()'s `quiet` option, the BUSY answer no caller reads now, collections-calls.js favoriteSaid's many-photo words (heart is called with one id alone), and favorite.js's header naming the panel's buttons. user action: none reaches them (grep of web/: heart() is called by cardHeart and heartByKey only, one id, never quiet). favorite.js is not this branch's file. | open |
| B-2 | 2026-12-18 work #5066 | low: decided in building #5066, not copied: (1) Favorites is a row of the one checklist even before the first heart made it (an `id: null` row first; its tick sends /api/collections/favorite, which makes it), on the phone's add sheet too, since the phone already shares collectionsAsked: without it a selection could not be hearted at all once the panel's Favorite went (live: 2 of 2 owner/library pairs in the home's collections file hold no Favorites, counted 2026-12-18); (2) the Favorites row always writes through its heart's verb (/api/collections/favorite), never add/remove by id, so a Favorites row has one write; (3) a part-ticked box cycles ticked, unticked, part-ticked (left alone), as Gmail's labels do, so unticking a part-ticked row is two clicks; (4) over 200 photos (the light read's cap) every row starts part-ticked, as not known. | decided: built on claude/collect-icon; the owner may refuse (1) on the phone or (3)'s order |
