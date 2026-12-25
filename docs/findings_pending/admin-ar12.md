# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 admin-redesign AR12 | low: with the two text boxes gone from Settings, no page takes a folder off the ignored folders without adding it to the library, or a root's line off the root folders (the Roots dialog's Remove keeps it as a plain path); History's undo of the change that put it there does. live: 1 of 8 libraries ignores folders, 0 hold a root as a plain path (counted read-only 2026-12-24). A remove beside each folder in the dialogs would close it; asked of the owner, not built | open |
