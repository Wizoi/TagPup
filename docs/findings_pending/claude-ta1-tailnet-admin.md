# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 TA1 build | low: on a phone at the private door Status is reached only by its address or Desktop view: a phone opening TagPup's desktop page is sent to the phone's page (web/common/phone-early.js), which has no rail and no Status link, so "on the phone, opening Status from the rail" (the owner's scenario in docs/plans/tailnet-admin.md) has no rail to open it from; the Status page itself answers and fits at 390x844 (tests/test_the_admin_at_the_private_door_opens_status_in_a_browser.py). A Status link on the phone's page is Views', not in TA1. user action: the owner opens TagPup on the phone at the private address. | open |
| B-2 | 2026-12-20 TA1 build | low: decision: the Google client's write refused to a session older than accounts.RECENT_SIGN_IN at the remote door answers its own sentence (accounts_routes.SIGN_IN_TO_SET_GOOGLE, "To set sign-in with Google, sign out and sign in again first..."), not accounts.SIGN_IN_AGAIN as the plan words it: SIGN_IN_AGAIN's words name adding a passkey, which the owner would read as wrong on the Users view. The rule is one helper (accounts.signed_in_lately); only the sentence is the route's. user action: the admin at the private door saves or removes the Google client more than 10 minutes after signing in. | decided: a sentence naming what was asked; the helper stays single (tests/test_the_remote_door.py) |
