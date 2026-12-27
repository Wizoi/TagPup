# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-27 D1 worker | low: `tools/doctor.py` `report` still judges "too old" by hand after `schema.newer_note` (`schema.version_of(db_path) < schema.BASELINE`), a second statement of `schema.opens`' TOO_OLD; its answer is right today (the note already said too old), and the file was not D1's to edit. One line: ask `schema.judged(db_path)[0] == schema.TOO_OLD`. user action: the doctor's report on a library below the baseline. | open |
| B-2 | 2026-12-27 D1 worker | low: docs/INVARIANTS.md's launcher row ("the new version may have migrated the library, and only a snapshot rolls that back", #1042) is true after D1 only for a step that raises the oldest reader: after a step that only added, the version before still opens the library (`schema.opens`). The row is `tagpup/launcher.py`'s, which U4's rollback rewrites with the judge; left to U4. user action: an install whose new version migrates an additive step, then the launcher starts the old version. | open |
| B-3 | 2026-12-27 D1 worker | low: decided: each step's `shipped` is the date its paragraph in docs/DATABASE.md section 10 gives (the owner's decision date; for 33 the last of 2026-10-15/16/18), not an install date, which neither DATABASE.md nor DECISIONS.md records for 33-39; 40's matches its install (2026-12-09); 42's is its build day, 2026-12-27. An earlier date only shortens the window by the days between decision and install. live: 11 (steps 32-42). | decided: the DATABASE.md date (D1 worker, 2026-12-27) |
