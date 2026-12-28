# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-27 server-prep U2 | low: release.yml deletes prereleases older than 30 days but keeps their tags, so the public repository gathers one tag a passing push to main. user action: every passing push to main. Kept on purpose: a tag name is never reused (immutable releases forbid it anyway), and the publish step's "a tag already there is a no-op" stays right for a re-run of a pruned commit | decided: tags kept; deleting them buys nothing a server reads |
| B-2 | 2026-12-27 server-prep U2 | low: `code_snapshot.FOLDERS` now holds `locks/`, so every installed version (the checkout install too, and the measurement sandboxes) carries the three locks, 312 KB. user action: any install. One list of what the code is (the brief); U3 builds a version's environment from the lock in its own folder | decided: one list, the locks are code |
| B-3 | 2026-12-27 server-prep U2 | low: two pushes to main whose tests finish while a release runs: the `release` group holds one pending run, and GitHub cancels a pending run when a newer one queues, so the replaced run's commit gets no prerelease. user action: two merges pushed minutes apart. The newer commit holds the older one's changes, and a server takes only what the owner promotes | decided: the newer release covers it |
| B-4 | 2026-12-27 server-prep U2 | low: the release test's small tree has `docs/`, not `data/`, as its tracked folder that is not code: tests/test_tests_have_homes_of_their_own refuses any test file spelling a `data/` path, whatever repository it names. live: 0 (`data/` is in .gitignore, so `git archive` of a TagPup commit never holds it; the build's top-level allow-list refuses any folder not in code_snapshot's list) | decided: docs/ stands in; the allow-list covers every other folder |
