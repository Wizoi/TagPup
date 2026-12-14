# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-14 albums cut 4b | low: an album's live link has no expiry: it lasts until the album goes back to family or to a draft (the mockup's Unlisted line said "Expires like a share link"; the brief named no expiry). user action: the owner publishes an album unlisted or with a passcode. To decide: keep until-revoked, or offer the Share sheet's 1/7/30 days. | open |
| B-2 | 2026-12-14 albums cut 4b | low: the passcode door keeps its words ("This link has a passcode") and shows no title or count before the passcode, unlike the mockup's door (title, date, count): only the cover, made by the server at 16 px and blurred. user action: a stranger opens a passcode album's link. To decide: show the title before the passcode or not. | open |
| B-3 | 2026-12-14 albums cut 4b | low: a live link resolves its whole collection (collections.photo_ids, then photos.shared_photos) at every answer, each grid picture included; not timed on a live library (the worker may not open data/). live: 0 album links. Measure the per-picture cost on the largest folder before an album of thousands is shared. | decided: no live instance, not built |
| B-4 | 2026-12-14 albums cut 4b | low: the admin's Public links list (/api/shares) gives an album's live link with count 0 (it freezes no items) and a new `album: true` key the links page does not show yet. live: 0 album links. user action: publish an album unlisted, then open Public links. | decided: no live instance, not built |
