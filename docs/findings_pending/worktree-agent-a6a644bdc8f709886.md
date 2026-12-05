# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-04 | low: until cut 2 of docs/plans/clip-by-path.md, a clip of a folder no library holds that the browser cannot play says the server's plan sentence ("... Convert to play") with no Convert button beside it: Convert and Make smaller work by id (web/tagpup/clip-convert.js offerConvert, offerShrink refuse a clip with no id, as cut 1 asked). user action: Organize a phone-sync folder in no library holding an old-format clip (.wmv, .avi), select it | open |
| B-2 | 2026-12-04 | low: decided in cut 1, not copied from the brief: `/api/video-file` and `/api/clip/convert-plan` answer a `path` that names no clip by its name (images.is_clip) 400 (Refused, photos.NOT_A_CLIP), not 404, and its file is not looked at; a clip with no row whose file is gone is 404 "This video's file is not there."; neither or both of id and path is one 400 sentence (tagpup_routes.ONE_OF_ID_OR_PATH). user action: a page asking a non-clip path | decided: a request for a file that is not a clip is a request not made, as photo-file refuses a video (400) |
| B-3 | 2026-12-04 | low: `recycle_bin.being_deleted` compares by paths.key, so a clip of a folder no library holds deleted under one spelling (`\\server\share\...`) and played under another (a mapped drive) is not seen as under delete, and its stream is not refused 409 for the delete's length; roots_ingress makes one spelling only for a library's roots. Not built in cut 1. user action: open one folder no library holds by its UNC path in one tab and by its mapped drive in another, play a clip in one and Delete it in the other | open |
