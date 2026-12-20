# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 admin users | wrong: there was no way to make another person an admin (owner: "I need a way to add admin users"): accounts.add_person took is_admin but POST /api/accounts/add never read it, no service changed people.is_admin, and Users offered no switch. user action: the owner wants a second admin. | fixed: cbfd7980e accounts.set_admin + POST /api/accounts/admin (one write: is_admin, sessions ended, event; LAST_ADMIN asked in the write through the one rule _last_admin, which disable now asks too) and "admin" on /api/accounts/add; 6b70ab2ad the Admin switch on Users and on Add someone; tests fail on the old code first |
| B-2 | 2026-12-19 admin users | low: an invite made while the person was not an admin links to the first remote name; raised to admin before opening it, the welcome at the public door sets their password and then answers "At this address an admin signs in with a passkey", signing them in nowhere there. user action: raise someone whose invite is still pending, then they open it at the public address. | decided: the passkey-only rule holds (DECISIONS 2026-12-18); the sentence says what to do, the password set works at the private address, and New invite gives the private address's link; no second rule written for it |
