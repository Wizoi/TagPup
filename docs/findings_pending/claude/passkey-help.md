# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-22 tagpup-owner-integration on PH1 | low: `web/signin/help.html:81-82`, the last paragraph names Add a phone (the admin's way only, `accounts.PHONE_LINK_ADMINS_ONLY`) to every viewer and contributor at the public door. user action: a viewer at the public door whose passkey will not save reads the entry. Fixed: one clause, "(the admin's; anyone else adds a passkey on Your passkeys at the address they use)"; `test_the_help_does_not_send_a_viewer_to_a_phone_link_only_the_admin_has` failed on the old page first. | fixed |
