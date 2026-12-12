# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12, review of usage cut 1 (security) | wrong: a viewer can grow the usage file without bound by reporting made-up photo ids: `services/usage._shown` checks only the hidden tag, never that the library has the id, and the withheld read binds 3 params an id with no chunking (30,006 at 10,000 ids against SQLite's 32,766). user action: a signed-in viewer posting /api/usage with invented ids. | open |
| B-2 | 2026-12-12, review of usage cut 1 (security) | low: one person's flood of reports fills the shared queue (10,000 items) and drops everyone else's: `_Writer.put` has no per-person share. user action: one signed-in person posting /api/usage in a loop. | open |
| B-3 | 2026-12-12, review of usage cut 1 (security, review) | low: a report may name one photo many times in `opened`, and a day row's `ms` and `opened` have no ceiling, so one person can inflate a photo's counts at will. user action: a signed-in person posting repeated `opened` items. | open |
| B-4 | 2026-12-12, review of usage cut 1 | wrong: the sittings (`visits`) are built server and page side but no page calls `usage.visit`: a branch without an instance, and a second path a person could flood the file by. live: 0 callers. | open |
| B-5 | 2026-12-12, review of usage cut 1 | wrong: the desktop counts a photo opened only through `showLibraryRecord`, so a folder view's photo and a photo reopened after Back are never counted; `showPhoto(path)` is the one function every open passes. user action: open a photo from a folder view, or go Back to one. | open |
| B-6 | 2026-12-12, review of usage cut 1 | wrong: a tab hidden pauses the open view but sends nothing of it, so a phone that ends a hidden tab without pagehide loses the view and its time. user action: open a photo on the phone, switch app, the tab discarded. | open |
| B-7 | 2026-12-12, review of usage cut 1 | low: the view open when the person switches library or deletes the photo is not closed, so its time runs on until the next open or the page goes. user action: switch library with a photo open. | open |
| B-8 | 2026-12-12, review of usage cut 1 | low: the plan's hand-over scenario has no test, and the real writer thread started by the tests' reports may flush beside a test's own flush. user action: an update while family browse. | open |
| B-9 | 2026-12-12, review of usage cut 1 | low: a library restored from a backup could reuse photo ids the usage rows already name, crediting views to another photo. live: 0 (ids are AUTOINCREMENT and a restore puts back the counter with the rows). | decided: live 0; a restore puts back sqlite_sequence with the photos, so no id is given twice; nothing built |
| B-10 | 2026-12-12, review of usage cut 1 (security) | low: the remote door sets no `MAX_CONTENT_LENGTH`, so a signed-in person can send a body of any size to any POST route; pre-existing, not this branch's. user action: a signed-in person posting a huge body. | open |
