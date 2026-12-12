# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 public links cut 2b | low: a live link's address cannot be shown again in its sheet: the token is kept only as its SHA-256 (the plan's threat model), so the sheet says so and offers Revoke and a new link; showing it again would need the token stored reversibly, a change to the threat model the owner decides. user action: the admin closes the sheet before copying the address. | decided: by design, the address shown once with Copy; question to the owner in the cut 2b report |
| B-2 | 2026-12-12 public links cut 2b | low: one collection may hold two live links (cut 1: two makes at once are two links; two tabs each pressing Make link), and its sheet shows the newest alone; the other is listed and revoked from the Public links list. user action: Make link pressed in two tabs on one collection. | decided: the sheet sends one make however fast it is pressed; two tabs make two links, both in the list; question to the owner whether the server should refuse a second live link |
