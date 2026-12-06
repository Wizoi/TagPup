# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-05 | low: a set or a removal of a root records its JSON columns (photos.raw_metadata, suggestions.raw) by name with NULL old and new since the fix of #3681 (roots_convert._as_recorded), so `_recorded_of`'s JSON test no longer finds, in such a change's own rows, a value of another root carried only in a JSON column (a suggestion's nearest neighbour under a second root): the undo of an earlier set of root Y, which a later removal of root X refused for such a value, now goes through. That undo is right (its way back recomputes the rows from the library as it is and puts back only the settings it recorded, whose lines are still tested); a change recorded before keeps its text and its refusal. live: 0 (no library holds two roots: 1, 0, 1, 0, 1, 1 roots in the six libraries, counted read-only 2026-12-05) | decided: no live instance, and the refusal guarded nothing for a change whose way back is its own |
