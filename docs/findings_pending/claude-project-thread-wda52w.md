# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 per-user sharing security review | data: a public link made by a person the admin allowed kept answering strangers after the person was disabled, lost their grant to the library, or had the switch turned off; nothing ended it (accounts.disable, set_grant, set_may_share never touched links), and /api/shares/address still told a person with no grant their token | fixed: share_links._maker_away asked on every request through share_links.lookup and address (accounts.still_shares); tests/test_a_stranger_opens_a_public_link.py WhoMakesALink |
| B-2 | 2026-12-12 per-user sharing security review | low: no test for a sharer disabled or with no grant. user action: the admin removes a grant from a person who made a link | fixed: test_a_sharer_disabled_or_losing_the_library_stops_their_links |
| B-3 | 2026-12-12 per-user sharing security review | low: no cross-library case for a sharer naming library A's collection or link through library B's URL. user action: a person granted two libraries | decided: the check is not by role (share_links.make's collections_store.one by library.file_key, update's row[6]); the admin's test tests/test_the_admin_shares_a_collection.py update(library="meadow") guards the same line |
| B-4 | 2026-12-12 per-user sharing security review | low: two redundant terms, capped_here clearing may_share and shares_publicly's not capped; live: 0 (an admin's may_share is always 0) | fixed: capped_here no longer clears may_share; shares_publicly's not capped is the one term |
| B-5 | 2026-12-12 per-user sharing security review | low: no DECISIONS row for letting a non-admin make public links. user action: the admin turns on the switch | fixed: DECISIONS 2026-12-12 row PUBLIC LINKS PER PERSON |
