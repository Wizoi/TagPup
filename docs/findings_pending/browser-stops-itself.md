# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-24 browser-stops-itself | low: every browser test file carried its own `def tearDownModule(): Browser.stop()` (18 files); one forgot it and left 6 Chromium processes behind on every run. user action: a new browser test file written without tearDownModule leaks its Chromium. | open |
