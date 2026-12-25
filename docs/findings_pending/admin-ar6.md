# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR6 | low: at 390x844 the Settings page's Connected accounts draws its Microsoft return address past the card's right edge (`web/workbench/connected.js`, the "Register these return addresses" line: one unbroken word; the window itself does not scroll sideways). Seen in the AR6 browser test's screenshot; the line is older than the branch. user action: an admin opens Settings on a phone with the client form open. | open |
| B-2 | 2026-12-24 admin-redesign AR6 | low: `tagpup/services/resource_health.py`'s docstring still says a warning is told on the Status page alone, in its Needs you; it is told on Admin's overview now, and counted on the rail. The file was not the unit's. live: 1 docstring. | open |
