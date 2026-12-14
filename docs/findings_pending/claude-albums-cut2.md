# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | wrong: the rail marks Browse current on an album's page and the editor (`#album=<id>`, `#album=<id>&edit`): rail.js matches a view by its hash alone, and only `#albums` is an entry; the Albums entry is not current there (seen in the sandbox's screenshot). Fix in rail.js viewShown (a hash's prefix), or make the album's address `#albums?album=<id>`; user action: open any album | open |
| B-2 | low: Publish as album makes the album the owner's draft before the editor opens (POST /api/albums/edit {id}): the editor reads GET /api/albums/one, which 404s for a collection with no album; a Publish as album left without Publish leaves a draft on the Albums page, which only deleting the collection takes away (no Delete album route). Decided by the worker as the cheapest whole path; user action: Publish as album, then leave | open |
| B-3 | low: the album page's Download button wears the `down` icon, a chevron, not a download arrow: the sprite has no download symbol; user action: open any album with Download on | open |
| B-4 | low: the Albums page's feature tile is the album whose photos were taken last (`last`), not the one published last: the list's cards carry no published date (albums.listed); user action: publish an older trip after a newer one | open |
