# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-17 nightly 50099911659 | low: tests/frontend/merge-budget.test.mjs failed every night on GitHub: the runner's checkout had no core.hooksPath, and the three replayed merges (3ac69df1, f0db9da0, 5b083c2b) are the private repository's, in no branch of the public one (fetch-depth is already 0). The workflow now sets core.hooksPath .githooks; the replays skip on GitHub (GITHUB_ACTIONS) when their commit is absent, and still fail anywhere else. user action: the nightly run. | fixed: this branch |
| B-2 | 2026-12-17 nightly 50099911659 | low: looking-suggestions.test.mjs "a folder added while its Suggest is going" failed under load ("Lighthouse Trip: Folder indexed." instead of the folder-was-added line; passed alone on the re-run, failed 49889308152 too): the index's closing sentence (header poll, 3 s) and Suggest's let-go line (1 s poll) race for the one status line, by design of the page (suggestions.js, indexesHeard). The wording did not change. The test now holds the fake index run until it has read the line. user action: the nightly run. | fixed: this branch |
| B-3 | 2026-12-17 nightly 50099911659 | low: test_install_app Shortcuts.test_each_app_gets_a_shortcut_with_its_icon found no TagPup.lnk once on the runner (test_install_app took 200 s there against 52 s here; it passed alone on the re-run and passed in the 3 other nightlies). make_shortcut swallows a 60 s powershell timeout, so a loaded runner leaves no link and says nothing but "could not make". Not reproduced; no change. live: 0 | decided: no live instance, not built (a load flake, passed alone) |
