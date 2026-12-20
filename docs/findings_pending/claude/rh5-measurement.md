# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 tagpup-reviewer on RH5 | low: this PC's ceilings.json is read by nothing that judges: `resources.over()`'s one production caller passes no `changed`, the watcher never calls `over()`; the plan describes a check that does not exist until RH6. `ceilings()` can raise OSError. user action: the owner writes `{"tcp_held": 3000}` today. | decided: RH6's plan unit now says it (66c321cac), nothing to build in RH5; live 0 |
| B-2 | 2026-12-20 tagpup-reviewer on RH5 | low: a `ceilings` record was written but not in `resource_health.WARNED`, so a mistyped entry in ceilings.json reached the owner nowhere. user action: a typo in ceilings.json (hand-edited by design). | fixed: 66c321cac (ceilings records in WARNED; test fails on the old code) |
| B-3 | 2026-12-20 tagpup-reviewer on RH5 | low: `private_mb` prod 24 GB, near 12 GB; the server's tree reached 14,338 MB twice at an index's start, the child alone never. live: 2 looks of the tree past 12 GB; 0 of the child alone. For RH6: decide the subject. | decided: RH6's plan unit now says it (66c321cac), nothing to build in RH5; live 0 |
| B-4 | 2026-12-20 tagpup-owner-integration on RH5 | low: hidden coupling by convention: `over(..., changed=None)` applies ceilings.json only when its caller hands it `Writer.ceilings()`; RH6's unit text did not say each check does. live: 0 checks today (RH6 not built). | decided: no live instance, not built |
| B-5 | 2026-12-20 tagpup-owner-integration on RH5 | low: the `ceilings` record is not in `WARNED`, so an owner who mistypes a name, a layer or saves half way sees nothing in Needs you. user action: `{"tcp-held": 3000}` into ceilings.json. | fixed: 66c321cac (ceilings records in WARNED; test fails on the old code) |
| B-6 | 2026-12-20 tagpup-owner-integration on RH5 | low: `system_tcp_ephemeral` 4,000 is warned, never acting; its near (2,000) is within three times the 680 the owner's other programs reached, so a `near` for every limit `over` returns would warn about sockets not TagPup's. user action: the owner's own programs holding 2,000 ephemeral TCP sockets. live: 0 (peak 680). | decided: RH6's plan unit now says it (66c321cac), nothing to build in RH5; live 0 |
