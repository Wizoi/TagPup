# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-17 nightly runs 49889308152, 50099911659 (tests/test_a_clip_shows_its_poster.py) | wrong: the poster test's wrapper `watch()` took no `stop`, which held-clip drains (6d1cfdb21) pass to `video_frames.poster`; the call raised TypeError, the product counted it damaged / unreadable, so AClipPastTheCardsDeadline failed 2 tests here and on GitHub (not a runner's speed). user action: none, test only; the product's reading of a failed poster as damaged is its documented rule. | fixed: the wrapper forwards `**more`; both tests failed on the old test, pass now |
