# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-25 admin-redesign AR9 | low: `seen` in tests/test_the_admin_manages_a_person_in_a_browser.py cannot see a page too wide for a phone: it compares `scrollWidth` with `window.innerWidth`, which grows with the page under `is_mobile` (AR9's phone page was 474 px wide at 390 and passed that check). Compare with `page.viewport_size["width"]`, as tests/test_the_admin_sees_who_shares_what_in_a_browser.py does. The page itself is right today: run with `screen.width` in its place, both its tests pass. live: 1 test file | open |
