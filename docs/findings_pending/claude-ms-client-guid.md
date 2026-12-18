# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 ms-client-guid | low: a Microsoft client saved with the secret's Value (40 chars) as the client ID passed `oauth_clients.save`; sign-in then failed with Microsoft's opaque "unauthorized_client ... not enabled for consumers". user action: pasting the secret's value in the client id field (owner, 2026-12-16). Fix: `save` refuses a Microsoft id that is not a GUID, saying which value goes where; the page shows the server's sentence (failureSaid). Scenario test `test_a_wrong_microsoft_client_id_is_refused_then_the_right_one_saves` fails on the old code. Google's id is not checked (no user action has put a wrong one). | open |
