# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 door-hardening DN3 (N-5) | low: files/video_frames.py:203-205, :239-241, :271: ffprobe/ffmpeg with no -f and no -protocol_whitelist. user action: a clip sent to a gathering is read by both. | fixed: 47509626e; tests/test_frames_of_a_video.py test_every_run_reads_only_files_and_pipes and test_a_held_clip_is_read_as_a_movie_only, both failing on the old code |
