# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 security review, public links cut 1 | wrong: a live link's token is written to the server log when a picture request fails with a 500: Flask's own log_exception writes request.path; only the requests line is hidden. tagpup/web/app.py | open |
| B-2 | 2026-12-12 security review, public links cut 1 | wrong: the unknown-token limiter keeps about 1.1 KB per address forever (accounts._pruned drops a key only when it is asked again), so many source addresses grow the shared process's memory without bound. tagpup/services/accounts.py | open |
| B-3 | 2026-12-12 security review, public links cut 1 | low: 30 unknown tokens from an address viewers share (no X-Forwarded-For, carrier NAT) lock a valid link out with 429 for 15 minutes; the lock is asked before the token. user action: two viewers behind one NAT, or a stranger on it. tagpup/services/share_links.py lookup | open |
| B-4 | 2026-12-12 security review, public links cut 1 | low: a clip in a shared collection is frozen and counted, and its item's 404 passes on the service sentence naming the library's internal photo id; other /s/ answers pass on str(why). user action: share a collection holding a clip. tagpup/services/share_links.py make, tagpup/web/share_routes.py | open |
| B-5 | 2026-12-12 security review, public links cut 1 | low: the plan's at most 30 pictures a second to one address is not built; a forwarded link hammered costs SQLite opens per picture on the doors' 16 threads. user action: a crowd or a script opens a forwarded link. tagpup/services/share_links.py picture | open |
| B-6 | 2026-12-12 security review, public links cut 1 | low: a link's kept picture is keyed by link and item with no stamp, so a photo cropped, rotated or replaced after sharing is served as it was until the link ends. user action: edit a shared photo. tagpup/services/share_links.py picture | open |
| B-7 | 2026-12-12 security review, public links cut 1 | low: kept pictures outlive their link at rest: an expired link's folder stays until the admin lists or makes a link, and a photo hidden or removed after sharing keeps its copy on disk. user action: a link expires and the list is never opened. tagpup/services/share_links.py | open |
| B-8 | 2026-12-12 security review, public links cut 1 | low: a library restored from a backup reuses photo ids a frozen link names, so a different photo can stand behind an item. user action: restore a library backup taken before a link was made, then index new photos. tagpup/services/share_links.py picture | open |
| B-9 | 2026-12-12 security review, public links cut 1 | low: no test holds /api/shares/revoke at ADMIN nor the revoke-while-serving line; text/plain 404/410/429 under /s/ carry no Cache-Control. user action: a viewer posts revoke. tagpup/web/share_routes.py, tests/test_a_stranger_opens_a_public_link.py | open |
