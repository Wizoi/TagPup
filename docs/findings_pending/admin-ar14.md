# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 tagpup-reviewer on AR14 | low: a session's time is said two ways: Admin's person page (web/workbench/person.js:181 `utc(seen)`, users.js:48) shows `2026-12-21 07:14 UTC`, while My account (web/signin/account.js `when`) shows the same row as local `Dec 20, 2026, 11:14 PM`; one helper in web/common for both. live: 5 sessions in data/accounts/accounts.db (read-only, 2026-12-25) | fixed: wrote 1 helper utc in web/common/devices.js, a test fails on the old code |
| B-2 | 2026-12-25 tagpup-owner-integration on AR14 | low: a session's time is said by two rules: My account `when` (local) and Admin's `utc`; which single place should own it: one helper in web/common. live: 5 session rows | fixed: wrote 1 helper utc in web/common/devices.js, a test fails on the old code |
| B-3 | 2026-12-25 tagpup-owner-integration on AR14 | low: `accounts.end_your_session` writes "another device" also when the session ended is the device in use; the admin's end_session words the same kind differently. user action: two tabs, sign the device out in one, press Sign out on the stale row in the other. | fixed: wrote 1 event wording, 'this device' when the session ended is the one asking; test fails on the old code |
