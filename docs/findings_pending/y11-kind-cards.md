# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 gather Y11 | low: the open gatherings' list could hold a gathering of a kind the three cards do not name. live: 0 (gather.db read-only: 4 gatherings, 2 with neither folder nor planned, 2 with a folder, 0 planned; every reply of gatherings._shown is one of the three shapes, `folder` null while `planned` is set) | decided: no live instance, not built |
| B-2 | 2026-12-19 gather Y11 | low: the arrow keys on the Name step's kind cards move the focus and choose the card (the radio group pattern), and Space or Enter choose the card focused, where the brief said only that the arrows move. user action: arrow through the cards on the Name step. | decided: a radio group's arrows choose as they move, as a browser's own radio buttons do; the fields under the cards follow |
| B-3 | 2026-12-19 gather Y11 | low: the Name step's note line under the fields (one sentence a kind) is removed: each card now says its kind in the owner's words. user action: open the Name step. | decided: the card's words replace the note; one sentence a kind, not two |
| B-4 | 2026-12-19 gather Y11 | low: the page harness's reader of a module's own names (tests/frontend/harness.mjs boundIn) does not take a renamed destructured parameter (`([kind, { icon: drawn }]) =>`), and fails the page with "uses drawn from gathering-decide.js without importing it". user action: a page module destructures a parameter with a rename to a name another page module declares at its top (renames are in 10 modules today, none such). | decided: the reader errs toward refusing: a false alarm said at once on a test run, never a page broken in a browser; such a module reads the property instead (`said.glyph()`) |
