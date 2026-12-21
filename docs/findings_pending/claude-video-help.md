# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 tagpup-owner-integration on VH1 plan | wrong: docs/plans/video-help.md / web/tagpup/mobile-photo.js:141: the phone would show the copy fallback but never plays a playable copy (it asks the original), so a help that promised the copy plays everywhere would send a phone user to a fix that does not reach their page. | fixed: 1d9a28c04 (the help says the copy plays on the PC's page, the phone plays the original) and d509ff27a (scenario-looking-at-a-photo-on-the-phone: the phone links the Help for an HEVC clip whose copy was made, asking for no copy; new test, the link absent on the old code) |
| B-2 | 2026-12-20 tagpup-security-reviewer on VH1 plan | low: tagpup/files/video_frames.py:297: an OSError fallback could put ffprobe's path in a 503 body to a viewer of GET /api/clip/convert-plan. live: 0 (locate_ffmpeg checks both files exist before a run). | decided: no live instance, not built |
| B-3 | 2026-12-20 tagpup-security-reviewer on VH1 plan | low: GET /api/clip/convert-plan holds a request thread up to 20 s (one ffprobe) with no per-person limit; existing and VIEW-gated, and the phone page asks it once per failing clip shown (keyed by the clip's route), which the phone scenario test counts. user action: a viewer swiping through clips that will not play. | decided: existing VIEW-gated route, one ask per failing clip shown; a per-person limit is not built |
