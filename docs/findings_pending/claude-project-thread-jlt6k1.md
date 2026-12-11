# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-11 | wrong: tagpup/services/thumbnails.py url, tagpup/files/thumbs.py etag_of: a clip's new poster (five moments) is not seen in a browser that already showed the clip: a thumbnail is kept a year, immutable, by a URL and ETag made of the file's stamp alone, so remaking the kept entries changes nothing there (a revalidation is a 304). | open |
| B-2 | 2026-12-11 | low: tagpup/files/video_frames.py _looks: poster's Pillow decode of each candidate is unguarded, so bytes Pillow refuses would raise out of video_frames. live: 0 | decided: no live instance, not built |
| B-3 | 2026-12-11 | low: tagpup/files/video_frames.py poster repeats frames' look, deadline, span and loop; one of them should take the order and keep what was had. user action: any poster made. | open |
| B-4 | 2026-12-11 | low: tagpup/files/thumbs.py POSTER_RUNS: a poster holds its turn for six runs (measured 0.3-0.6 s to 0.8-1.6 s a clip on 12 real clips), a deadline after the middle frame keeps that frame for good, and the constant's comment still says ffmpeg runs. user action: scrolling a folder of clips not yet kept. | open |
| B-5 | 2026-12-11 | low: docs/domains/media.md still says a clip's poster is the middle frame. user action: reading it. | open |
