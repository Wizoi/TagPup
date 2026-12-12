# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 | low: an admin session at the public door can lock the admin out of the private door by wrong current passwords on My account (accounts._confirmed counts under the plain login key) (user action: the admin's phone signed in at the public address, lost or left unlocked). | decided: not built. Whoever holds that session can already change the admin's password and end every other session from My account, which locks the admin out harder; the lock adds nothing to what the session gives |
| B-2 | 2026-12-12 | low: the Users page shows the admin not locked while the public door's own login key is locked, and the lock's event names no door (user action: a scanner guessing the admin's login five times at the public address). | decided: by design. The lock is the public door's alone; at the private address and on this PC the admin is not locked, which is what the Users page there says |
| B-3 | 2026-12-12 | low: no test runs the journal's own-only History and Undo with the capped admin; the cap holds because capped_here sets is_admin False, which the actor reads (user action: the admin opening History at the public address). | decided: guarded at the source. test_the_admin_signs_in_as_a_contributor_in_every_library_and_is_told_so pins admin False on the capped person, the only value the actor reads; the reviewer ran History and Undo as the capped admin and both kept to their own changes |
