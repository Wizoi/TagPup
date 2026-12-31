# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-31 security review of rm-release-gate | wrong: release.yml, started by `gh workflow run release.yml --ref main` with no input, built whatever main's tip was when GitHub took the dispatch, so a merge pushed during the stage end's whole run (another stage beside it, which the stage end's prompt allows) or a fix left unpushed gave a prerelease of a commit the suite never ran on, described as a green stage's; the old trigger built the tested run's head_sha. user action: two stages at once, or a stage-end fix unpushed | fixed -- a required `commit` input, through env:, refused first unless it equals github.sha; the stage end passes `-f commit=<the sha its run was green on>`; test_only_a_run_of_main_started_by_hand_releases holds the input and the comparison; wrote 0 |
| B-2 | 2026-12-31 security review of rm-release-gate | low: two places still described the removed gate: docs/plans/server-install-and-updates.md's research item 1 (`on: workflow_run` of `tests`) and tagpup-owner-integration.md's guards line (a prerelease of each green run of every tier). user action: a reader or agent following them | fixed -- each now says a stage end starts the release once its whole run here is green; wrote 0 |
