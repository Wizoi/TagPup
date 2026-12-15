# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-15 event gathering G1 | low: two HTTPS JSON helpers ask a provider: `tagpup.web.identity.oidc._fetch` (web, drops a 4xx body) and `tagpup.services.connected_accounts._ask` (services, keeps it, for `invalid_grant`): the https-only rule, the timeout and the size bound are written twice. oidc could ask through the service's (web may import services), its tests faking it there. user action: any sign-in with Google or connection. | open |
| B-2 | 2026-12-15 event gathering G1 | low: Microsoft is asked at the `common` tenant; an Azure app registered for personal Microsoft accounts only needs `consumers`, and its connection would end "could not be connected" with nothing kept. The owner's registration type is not known here (the S2 spike sees it). user action: connecting OneDrive with that registration. | open |
| B-3 | 2026-12-15 event gathering G1 | low: a connection begun is kept in the server's memory for 10 minutes; a restart or an install between the service's page and the callback ends it "took too long, or the server restarted: add the account again", nothing kept. user action: install while the owner is on Google's consent page. | decided: said in a sentence; the sign-in's ceremony needs the accounts file because a stranger begins it, this one is the admin's and costs one more tap |
| B-4 | 2026-12-15 event gathering G1 | low: signing in again as a different account is refused and stores nothing, but that other account's fresh grant to TagPup stays at the service (not revoked). user action: picking the wrong account at Google's chooser. | decided: nothing else is ever changed at a service (the plan); the grant reaches nothing here, and the person may remove it at the service |
