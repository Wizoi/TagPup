# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 collections cut 1 | wrong: with this PC acting as the admin, a change made at this PC is the admin's own (changes.actor = their login), so the admin signed in at the public door, capped to a contributor, now lists and undoes it there: a probe undid a tag made at this PC through the public door, 200, changed 1; a root set at this PC (roots_convert.SET, undoable) would be the same. Before, this PC's changes were no one's and the cap refused them NOT_YOURS. Nothing tells a change made at this PC from one made by the admin's own session, so the cap cannot refuse it without a new mark on the change (a one-way choice). user action: the owner tags or sets a root at this PC, then signs in at the public door and opens History. Question for the security review: accept (it is the owner's own change), or keep this PC's changes from the public door's undo. | fixed: 480b9dfb decided: a change made at this PC is the owner's own, so the capped admin at the public door undoes an ordinary one there; a kind only the admin makes (journal.ADMIN_ONLY: a root, a setting, a migration) is undone only by one who sees all |
