# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 worker ra-r8 | low: tests/test_a_test_run_takes_its_turn_and_leaves_nothing.py asserted the ended holder gone at once after the run ended its job: ending a job's processes returns before Windows has torn them down, so at twelve files at once it failed in the pool and passed alone (seen on the old test in this branch's affected run). It now waits for the holder to be gone (tests/waiting.py). user action: a test run at MAX_JOBS 12. | fixed: 0d2c08050 |
| B-2 | 2026-12-30 worker ra-r8 | low: once the nightly and a run by hand release (this unit), their checkout of `main` by name would test the branch's tip when the checkout ran while release.yml builds the workflow_run's head_sha (main's tip when the run was created): a push between the two would release a commit other than the one tested. On the old code those runs released nothing, so no release was wrong. The checkout now names no ref (the run's own github.sha); test_it_tests_its_own_commit_the_one_a_release_builds fails on the old tests.yml. user action: a push to main while a nightly or by-hand run sets up. | fixed: 3cff1f62b |
| B-3 | 2026-12-30 worker ra-r8 | low: three lines outside this unit's files still say GitHub runs on every push or that the whole suite runs only on GitHub: .claude/agents/tagpup-worker.md ("GitHub runs it on every push (#5350"), docs/DEVELOPMENT.md's Tests section ("The full suite still runs each night on GitHub (never on this PC"), and the stage-end wording R4 owns. user action: a worker reading them after the merge. | open |
