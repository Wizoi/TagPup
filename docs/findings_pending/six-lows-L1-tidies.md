# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-22 tagpup-reviewer on L1 | wrong: the killed-run scenario test still counts one gpu-test folder in the run's temp, and the run no longer makes one (#5411), so the nightly goes red. tests/test_a_test_run_takes_its_turn_and_leaves_nothing.py:338-340. Fix: drop the prefix from the count. | fixed: c75e09bce wrote 2 lines in the killed-run test; it passes |
| B-2 | 2026-12-22 tagpup-owner-integration on L1 | low: test_a_look_at_the_card_makes_no_folder_and_still_reads_a_holder_where_one_is globs the temp folder for gpu-test folders before and after, and another test process's folder appearing between the two fails it in the pool. user action: tools/run_tests.py --fast with several jobs. Fix: drop the glob; gpu._test_folder is None proves the point. | fixed: c75e09bce wrote the glob out of the test |
