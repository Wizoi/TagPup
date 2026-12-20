# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 HEVC playable copy H3 (Media) | low: the panel learns that a playable copy is made by asking one byte of `/api/video-file?id=&copy=playable` (Range 0-0, no-store; its `v` from Last-Modified, whole seconds), since `/api/clip/convert-plan`'s `copy` says only that a copy plays the clip, not whether one is made (web/tagpup/clip-convert.js offerCopy): one more bounded GET of the library's cache for each undecoded HEVC clip shown. user action: open an HEVC clip in a Chrome that has no hardware HEVC decode. | decided: a GET of the cache the route already serves, no server change in a page cut; a `made` field with the copy's `v` in convert-plan's reply would save it (Integration's to decide, not needed) |
| B-2 | 2026-12-20 HEVC playable copy H3 (Media) | low: a copy that is on disk but whose picture the browser fails to decode would be pointed at again each time the original shows no picture (the page has no guard against it). live: 0 | decided: no live instance, not built (clip_makings keeps a copy only once it is verified as H.264, which Chrome decodes in software) |
