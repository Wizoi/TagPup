# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-20 hevc-playable-copy H2a | low: clip_makings' looks at its source are unbounded (`os.path.getsize` before a conversion, `_Making.kept`'s `holding.is_made` of a playable that is the source itself) and it keeps what it makes through holding's `keep_made`/`keep_made_file`: true of its one caller today, held_clips, whose source and made folder are the holding area on this PC. A caller whose source is a library clip on a share (H2b) would hold its thread on a share that stops answering. user action: H2b's copy asked of a clip on a share. | decided: lifted as it was (no behaviour change, H2a); H2b, which adds the caller on a share, bounds its source's looks (the plan's `shares.stamp_of` before and after) and says where its copy is kept, in its own cut |
| B-2 | 2026-12-20 hevc-playable-copy H2a | low: decision: lifecycle's work kind HELD is renamed MAKING and its sentence says "%d video(s) made ready to play", counting every caller's makings (clip_makings.running), library None; the log line of the drain says "the videos being made ready to play". Nothing outside lifecycle reads the kind (activity_routes reads SYNC only). user action: an update while a held clip converts. | decided: the kind names what is drained, whichever caller asked; the held review is the one caller until H2b |
