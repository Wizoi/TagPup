# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 reviewer gs1-w1b | low: library_view.gathering_ids counted one candidate in both `set_aside` buckets (library copy taken outside the dates), so the strip's sentence summed past the gathering. live: 40 (finished gathering 2). | fixed: 55c826027 |
| B-2 | 2026-12-19 reviewer+integration gs1-w1b | low: docs/SPEC_TAGPUP_GUI.md /api/library/ids reply shape did not name `set_aside`. user action: open a gathering. | fixed: 6b6c08b94 |
| B-3 | 2026-12-19 views owner gs1-w1b | low: library_view.py "a candidate is listable" written twice (set_aside count vs the drop). user action: open any gathering. | fixed: 55c826027 |
| B-4 | 2026-12-19 views owner gs1-w1b | low: set_aside {library, dates} named by convention only; a candidate in both was counted in both. user action: open a gathering whose copy of a library photo was taken outside its dates. | fixed: 55c826027 |
| B-5 | 2026-12-19 views owner gs1-w1b | low: gathering-decide.js, verbs.js and navigator.js each spelled "a gathering open/made". user action: open a gathering. | fixed: 6b6c08b94 |
