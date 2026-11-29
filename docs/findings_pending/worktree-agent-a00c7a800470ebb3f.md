# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-11-29 | low: stage G's guard, no reader list names a field without its group and every name a reader reads is asked (`AReaderReadsAFieldByItsGroup`), is put in `tests/test_rules_have_one_owner.py` (an apps guard file, beside `TheOwnersValues.test_the_camera_of_a_photo`), not in a Files-owned file: the plan names no file for it, and the conformance suite (F12) is a scenario file of real ExifTool runs where a guard over constants does not belong. The lists are named by hand (19: fields, dates, photo_meta, search_index.GEAR_FIELDS), so a new reader list is held only once it is added there. live: 23 failures of the guard against the trunk before G (49ead61a), 0 after | decided: the rules file holds the one-owner value rules; a new reader list is added to its `reader_lists` |
| B-2 | 2026-11-29 | low: `tests/test_a_library_read_by_grouped_names.py` runs a new scenario, F15 (files), and the Files charter's `Scenario ids:` line gains F15 (`tests/test_the_test_map.py` requires each id in its owner's charter): no existing id names a library read under two row shapes, old and new. live: 10,423 rows hold bare keys beside grouped ones (2,169 / 1,284 / 5,665 / 1,305 in the four libraries, counted read-only 2026-11-29), 0 a bare key without its grouped name | decided: a scenario of its own until B2 strips the bare keys; B2's merge may fold it into F12 |
