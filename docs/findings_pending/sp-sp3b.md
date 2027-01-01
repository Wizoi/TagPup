# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2027-01-01 worker (sp-sp3b) | low: the Share sheet still types a link passcode's shortest length, `SHORTEST_PASSCODE = 6` in web/common/share-sheet.js ("Passcode (6 characters or more, optional)" and its check before Make link), beside the server's `link_tokens.PASSCODE_LENGTH[0]` that refuses a shorter one; no reply carries it, so a changed value makes the page say and check one the server no longer keeps (the rule of contract row 113). The collection's reply (tagpup/web/collections_routes.py, beside `link_limits` and `link_lifetimes`) is not SP3b's file: give it the shortest and longest there and the sheet reads them. live: 1 (the sheet, at both widths: screenshots of SP3b's browser test) | open |
