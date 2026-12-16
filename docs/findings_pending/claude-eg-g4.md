# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-15 event gathering G4 | low: the Google client is now set from two forms: Users' Sign-in settings (POST /api/accounts/sign-in-providers) and Settings' Connected accounts (POST /api/connected/clients, G1's). Both write the one clients file (services/oauth_clients), so they cannot disagree, but one value has two forms. user action: the owner sets or changes the Google client in either. Proposal: Users' Google sign-in form says "set in Settings, Connected accounts" and keeps only its on/off, or Connected accounts' Google box points to Users. | open: question for the main session |
| B-2 | 2026-12-15 event gathering G4 | low: a door no service can send the browser back to (this PC's door reached by its tailnet name) is said only when Add account or Sign in again is pressed: NO_ADDRESS is in the start's reply alone, so the page offers the buttons first. user action: the admin opens Settings at http://desktop-pc.example-tailnet.ts.net:8090. Fix in G1's file: GET /api/connected answers whether this door can begin one, and the page says NO_ADDRESS up front. | open |
| B-3 | 2026-12-15 event gathering G4 | low: tests/test_the_test_map OwnerCharters fails on the trunk at 57939cde: web/common/photo-menu.js and web/tagpup/open-photo-menu.js (the photo menu commits) are in no owner charter's Scope. live: 2 modules. Fix: add them to the Views charter's Scope. | open |
