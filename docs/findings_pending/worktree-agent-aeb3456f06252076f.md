# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-22 worker, closing #5649 | low: user action: running a test file that leaves a temporary folder (or a SQLite file open at its end). Fixed in the one place: `file_env` (tools/run_tests.py) points TEMP, TMP and TMPDIR at `<home>/temp`, so what a file makes through `tempfile` is removed with its home by `run_one`'s `remove(home)`. Scenario: tests/test_a_test_leaves_nothing_in_the_users_temp_folder.py, failed on the old runner (the file's gettempdir() was the user's %TEMP%), passes now. The 22 non-browser gather test files, run through the runner, deleted every home with no `could not delete` note: no current test leaves an open gather.db (the 4 `tmp*/gather` leftovers are of 2026-12-18 and no gather test makes a default-prefix `tmp*` folder on the trunk), so item 2 built nothing (live: 0). One test relied on the file's temp being outside the home (test_pipeline_measurements: a work folder inside TAGPUP_HOME is refused): it now names its own home. The 11 leftovers already in %TEMP% stay for the owner's cleanup task; wrote 0. | fixed: 42b124ead (wrote 0) |
