# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 browser-stops-itself | low: every browser test file carried its own `def tearDownModule(): Browser.stop()` (18 files); one forgot it and left 6 Chromium processes behind on every run. user action: a new browser test file written without tearDownModule leaks its Chromium. | fixed: 4765aa250 |
| B-2 | 2026-12-24 browser-stops-itself, main session | low: a test file's leak record names only pids: one pooled run of the 18 browser files (resources test-run-37784-20261224.jsonl) had tests.test_an_hevc_clip_plays_from_its_copy_in_a_browser leave 4 processes, gone before anyone looked, and nothing said which program they were (not reproduced in 5 runs since). Fix: the leak names each pid's program from the command lines run_tests already reads. live: 1 | fixed: 20448ea38 |
