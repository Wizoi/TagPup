# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 | low: docs/SPEC_TAGPUP_GUI.md still said the phone page has five tabs (Today, Library, Photos, Filter, Collections) after 32d6ec91 folded Photos and Filter into Library's All photos and the grid's Filter chip; the spec and the page disagreed. user action: reading the spec for the phone's bar. Fixed in this branch: the line now names the four tabs, Today, Recent, Library, Collections. | fixed |
