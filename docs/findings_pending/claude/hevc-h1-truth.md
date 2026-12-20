# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 tagpup-owner-media on H1 | low: tests/test_what_a_clip_needs_to_play.py:83 `test_an_hevc_clip_says_what_decides_its_picture` pins three substrings of the panel's sentence: a test of wording, not a scenario; the table test already holds the HEVC row. Fold the one assertion that matters (the sentence does not name the Windows extension) into the table test's HEVC subTest. live: 1 test. confidence: confirmed | fixed: 6302c2b67 |
| B-2 | 2026-12-20 tagpup-owner-media on H1 | low: web/tagpup/media.js:122 `FORMAT` ('an HEVC video needs the HEVC extension'), its comment at media.js:19 and tests/frontend/video-viewer.test.mjs:412 still state the cause H1's DECISIONS row says is not the cause; the page's fallback disagrees with the server's sentence until H3, which the plan assigns its removal with the browser test it needs; H3's review checks it is gone. user action: open an HEVC clip in the panel while the plan request returns no body. confidence: confirmed (read, not run) | decided: H3 removes FORMAT and the test line with its browser test; H3's review checks it |
| B-3 | 2026-12-20 tagpup-owner-media on H1 | low: tagpup/files/convertible.py:67 the HEVC sentence points to 'Settings, System, graphics acceleration', which the repro did not measure (it measured the flags --disable-accelerated-video-decode and --disable-gpu). Drop the Settings path and keep chrome://gpu. user action: the owner follows the sentence to the Settings switch and finds it already on. confidence: possible | fixed: 6302c2b67 |
