# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-13 Favorites review | wrong: a heart that changes nothing says the opposite of the heart drawn: unhearting a photo Favorites holds through a folder item says "Not in Favorites." beside a filled heart, and hearting a photo the library lacks says "Already in Favorites." beside an empty one (favoriteSaid reads `changed`, never the reply's `hearted`). user action: add a folder to Favorites, then press a heart under it. | open |
| B-2 | 2026-12-13 Favorites review | wrong: the desktop's hearts go stale when photos reach Favorites through Add to... or Add this folder (changeCollections skipped forgetHearts for add): the cards stay empty-hearted until a reload while the panel says "In Favorites." user action: select photos, Add to..., pick Favorites. | open |
| B-3 | 2026-12-13 Favorites review | low: a heart's read reply landing after a newer write overwrites the write's answer, and a write's reply is dropped after a forget (desktop learn, phone showHeart after a swipe back). user action: press a heart while its read is out on a busy server. | open |
| B-4 | 2026-12-13 Favorites review | low: favorite(on) made Favorites and added to it in two transactions: a rename or delete between them misfiles the photo or answers 404, and a heart adding nothing leaves an empty Favorites. user action: two tabs, a rename in one while hearting in the other. | open |
| B-5 | 2026-12-13 Favorites review | low: two rules decided which collection is Favorites (Python casefold for the mark, SQLite NOCASE for the lookup): a name like "Favorite" + long s is marked Favorites but is not the one the heart writes. user action: name a collection with a non-ASCII letter that folds to "favorites". | open |
| B-6 | 2026-12-13 Favorites review | low: cards past the 200th of one draw are not asked about until the next build, so a large window's last rows show empty hearts for hearted photos. user action: small thumbnails in a 2000 x 1300 window. | open |
| B-7 | 2026-12-13 Favorites review | low: favorite.js's per-library reset of its cache has no instance (switching library loads the page again) and would mix libraries' replies if it had one. user action: none possible; the branch is removed. | open |
| B-8 | 2026-12-13 Favorites review | low: the panel's Favorite or Unfavorite for a selection holding a photo whose heart's write is out does nothing and says nothing. user action: press a card's heart, then at once the panel's Favorite. | open |
