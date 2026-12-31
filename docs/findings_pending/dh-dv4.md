# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 tagpup-security-reviewer (insider) | wrong: "Looked at" is filled only by what the page reports (`POST /api/usage`, `tagpup/web/usage_routes.py`): a script that lists `/api/library/ids` and fetches every original by `/api/photo-file?id=` leaves no trace. Fix: count file reads per person server-side in the one place that serves them (a single counter in services.usage), alert from it. user action: any scripted client | fixed: one table of the byte routes (`tagpup/web/bytes_served.py`), read by one after_request of the web app, counted in `services/usage.served` (alerts past 500 whole and 3,000 views a day, once, nothing refused; a person's photos folded into the usage file once a minute); tests/test_a_script_that_takes_every_original_is_told_once.py (I104), its flow failed on the old code first (told nothing, 0 rows) |
| B-2 | 2026-12-31 dh-dv4 worker | low: the routes that read a photo's bytes are listed twice: `security.FILE_READS` (refused when another site's page embeds them) and `bytes_served.SERVED` (counted); a byte route added to one is not added to the other but by a reviewer. One table, read by both, would be security.py's change, not this unit's. user action: adding a route that serves a photo's bytes | decided: the two lists say different things (refused to another site's page; counted), so neither is the other's; tests/test_every_route_that_serves_bytes_is_counted_or_says_why.py fails a person's route counted that FILE_READS does not hold, so they cannot drift apart |
