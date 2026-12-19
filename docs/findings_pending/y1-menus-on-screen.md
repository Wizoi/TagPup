# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 gather Y1 | low: one placing rule (web/common/popup-place.js placeBeside) changes three popups near the window's right edge: a person's faces popup, a face's panel and the grid's right-click menu now line up with their opener's right edge (the right-click menu opens left of the pointer) instead of being pushed against the window's edge, and the faces popup keeps 8 px from the edge, not 4. user action: hover a suggested person, or right-click a card, by the window's right edge. | decided: one rule for every popup (start or end edge of the opener, the other where it does not fit, else clamped); tests/frontend/person-faces.test.mjs expects the button's right edge |
