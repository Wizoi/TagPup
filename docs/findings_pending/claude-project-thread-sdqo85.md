# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 security review, warm sign-in | low: Security: a password shown with Show stays `type="text"` through submit and after a refused sign-in (`web/signin/signin.js` `wireReveal`): readable on screen afterwards, and a password manager may not offer to save a new password from a text field on /welcome. user action: press Show, then Sign in or Set my password. | open |
