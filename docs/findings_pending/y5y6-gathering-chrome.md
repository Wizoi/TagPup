# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 Y5 build (y5y6-gathering-chrome) | low: the brief named the tally's "Not counted: see the note above." (web/tagpup/tally.js selectionTallied) a gathering-only arm; it is not: a selection too scattered for a request in any library view reads it (user action: Select all in a view of more than 5,000 photos, then deselect beyond what a request can list; tests/frontend/library-tally.test.mjs). Kept; only the gathering's path to it is gone (a gathering paints no panel). | decided: kept, another view reads it (Y5, 7f3775b58) |
| B-2 | 2026-12-19 Y5 build (y5y6-gathering-chrome) | low: selected.js planRequest refused a gathering's selection with GATHERING_SELECTED; with the panel not painted in a gathering its readers were the panel's tally, note, collections line and bulk editor (not painted), Delete and Smart Rename (verbs.js offers neither in a gathering, checked before the selection is read), and the server already refuses a gathering as a selection's source (services/library_view.py SHOWN_ALONE) and finds no photo for a negative id (services/selection.py resolve). user action: none reaches it after Y5. Removed with its sentence. | decided: removed, no reader left (Y5, 7f3775b58) |
| B-3 | 2026-12-19 Y6 build (y5y6-gathering-chrome) | low: the head's select-all box carried an aria-label ("Select all", or "Select none" when all were selected) over no visible text; with its visible label ("Select all" / "N selected") the aria-label is gone, so the name heard is the one shown and "Select none" is no longer announced (the label's title still says "Select all, or none when all are selected"). user action: a screen reader on the head's box. | decided: the visible label is the name (Y6, 022478761) |
