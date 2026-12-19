# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 gs1-w3a (W3a) | low: a source fetched before holders were kept has a cursor with `seen` and no `held` (live: 4 source rows with seen above 0, read-only 2026-12-19: Google 24, OneDrive 35, 64, 47); its card cannot name who holds those, and a take-in refusal (a name or a kind the take-in does not take) skips an item no holder holds either. | decided: what no holder names is said as "N skipped" (heldSaid's remainder of `seen`), never "sent before"; the source's next press (a new Picker session, Look again) counts them by holder; no backfill of old cursors (it would need the listing again) |
| B-2 | 2026-12-19 gs1-w3a (W3a) | low: an item this gathering holds already (another source of it, the same account's picks again, or one brought earlier in a page listed again after a stop or after items missed) is counted as "N already in this gathering" beside "Brought in N", so after a stop part way the two can add up to more than the listing. user action: Fetch again after an update's drain stops a fetch part way. | decided: both are true of the photos (brought in by this run, and found held here when the page was listed again); the counts of the other holders and the library are exact across a stop (gather_fetch.COUNTED, scenario I49) |
| B-3 | 2026-12-19 gs1-w3a (W3a) | low: a holder is said by its event folder's name or as "an open backfill", with no link to its view; two open backfills would read alike. live: 1 open backfill (gatherings 3 open backfill, 4 open event; read-only 2026-12-19). | decided: live has one open backfill; a link to the holder (gathering-name.js's gatheringLink) is the page's to add if the owner asks, through W3b's card work |
