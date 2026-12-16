# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-15 event gathering F8 | wrong: a gathered clip of an older format (.avi, .wmv, .mpg: images.VIDEO_TYPES lets take_in hold one) is copied into the event folder by import_approved, then its write of the name it was sent under is refused (field_values.NOT_READ_OLD_FORMAT: "TagPup reads no metadata from this format"), so the candidate stays approved with its file left in the folder, and every later import adopts it and fails again; the owner sees a video that never finishes importing. Seen on a one-second .avi through take_in, approve and import_approved (a probe on the F8 branch). user action: a guest drops a camera's .avi through the drop link (D1 types by content). Owner: Files (gather_import, F2): refuse an older format at take_in with a sentence, or import it without the field write. | fixed: dd1924ec7 take_in refuses a clip whose first bytes are no MP4 or MOV's (NOT_A_KEPT_CLIP), test failed on the old code first |
| B-2 | 2026-12-15 event gathering F8 | low: decided in F8: a held clip is made playable by the process that is asked (the server); holding.remove stops and waits for the reads of that process only, so a release from another process (the CLI) while the server converts the same held file fails on Windows' sharing violation and its gather transaction is not committed (said, nothing lost). live: 0 (no gather file in the data folder, counted read-only 2026-12-15) | decided: no live instance; nothing but the server asks for a held clip |
