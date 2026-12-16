# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-16 event gathering D2 | low: a guest opening a drop link the owner closed gets the same plain 404 as an unknown token ("no such link"), not a page saying the link closed and to ask for a new one, as a public link's ended page says (410). Built as the brief asked; the page itself says "This link has closed" when it is open as the link closes, or when its data answers 410. user action: the owner closes a drop link (or its date passes) and a late guest opens the address from their messages. Fix, if wanted: serve the page 410 for an ended link, as share_routes.shared does. | open |
| B-2 | 2026-12-16 event gathering D2 | low: the file picker's accept list names JPEG, PNG, TIFF, MP4 and MOV only, so an iPhone is expected to hand over its HEIC photos converted to JPEG (the server refuses HEIC); not checked on a device here. user action: a guest on an iPhone picks photos from their library. Check on a real iPhone before the first gathering; if HEIC still arrives, every such photo is said not sent with the server's sentence. | open |
