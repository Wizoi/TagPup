# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 door-hardening H8 DH6c | low: a public link's pictures were made outside the decode turns, held only by one link's overall cap (user action: a public link posted and opened by many at once while a relative browses at the private address). Defence: they wait their turn (share_links._made, photos.decoding), the links together never an address's last one, and a ZIP asks again within ZIP_WAITS_SECONDS. Test, fails on the old code: tests/test_a_viewers_script_leaves_this_pc_its_photos.py, APublicLinksPicturesWaitTheirTurn | fixed |
