# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 owner request (Integration) | low: the sign-in page's Continue with Google button carried no Google mark, which Google's sign-in branding wants (web/signin/signin.js showProviders). user action: open the sign-in page with Google set. Fixed: the four-colour "G" (web/common/icons/google-g.svg) on a white chip left of the label; tests/test_the_google_button_carries_its_mark_in_a_browser.py fails on the old code first. | fixed: this branch |
