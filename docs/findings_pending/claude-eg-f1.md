# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-15 event gathering F1 | wrong: the plan says a gathering follows its event folder through a rename "by the folder's id", but a library keeps no folder id that outlives a rename: `folders` rows are derived and renumbered by each rebuild, `added_folders` and a collection's folder item are keyed by the row form of the path. F1 keys a gathering by the library's file key and the folder's row form (`store_roots.to_row`), as a collection does; an import (F2) after the folder was renamed outside the app would make a folder of the old name again. user action: rename the event folder in Explorer while its gathering is open. A question for the plan before F2: follow the folder through the photos the gathering imported (their `photos.id` is kept across a move), or refuse the import with a sentence when the folder is gone. | open: question for the main session |
| B-2 | 2026-12-15 event gathering F1 | low: `tagpup.store.home_file.HomeFile.write` answers every sqlite3.DatabaseError, an IntegrityError too, as Unavailable "cannot be written"; the accounts file's write passes an IntegrityError through, and the gather file's write now does as well by catching it around the home file's (a second statement of one rule, which belongs in home_file). user action: wave 2 records a service's item the gathering already holds (the unique remote-id index). | open: move the pass-through into home_file in a Data cut; collections and usage name no IntegrityError today |
