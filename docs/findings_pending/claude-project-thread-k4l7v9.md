# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 My account security review | wrong: a self-set email (tagpup/services/accounts.py change_your_details) is a second way in that a password change does not close: someone who learns the password once sets the email to their own Google address, and once Google sign-in matches by verified email they sign in whatever the password becomes; the email change ended no session and the event did not say which address. Fix: an email change ends the person's other sessions and its event records the old and new address; the Google plan's row names this writer and holds that Google matches only once the admin's Users view shows each email. | open |
| B-2 | 2026-12-12 My account security review | low: EMAIL_TAKEN answers, without limit, whether another account has an email: a signed-in person with their own password can probe addresses. user action: any signed-in person posts /api/account/details with candidate emails. Fix: a taken email counts as a failure under the person's sign-in limits. | open |
| B-3 | 2026-12-12 My account security review | low: a person can claim an address that belongs to someone whose account has no email yet, so the admin's later add is refused EMAIL_TAKEN. user action: a family member types another's address as their own. | open |
| B-4 | 2026-12-12 My account security review | low: the "email unchanged, no password needed" decision uses the row read before the write, so a name-only save can write back an email that changed meanwhile; and no test holds the re-checks that refuse a change after a reset invite lands mid-check. user action: two tabs, one saving the name, one the email. Fix: ask whether the email changed inside the write; a test with an invite between the check and the write. | open |
| B-5 | 2026-12-12 My account security review | low: a display name may hold control and bidi-override characters, now self-chosen, shown in the admin's Users view and its questions. user action: a family member pastes a name with a right-to-left override. Fix: refuse control and format characters in a display name. | open |
