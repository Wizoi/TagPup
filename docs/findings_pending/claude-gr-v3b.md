# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-19 worker gr-v3b | low: OneDrive's Choose a folder... (browse a level at a time through /api/gather/onedrive/folders, Use this folder) is not ported to the Select step (web/tagpup/gathering-sources.js): a folder source added from the workbench shows on the OneDrive card with its count and Bring in, but a new one is added only from the workbench's Gather view, which serves until V4. Port before V4 deletes web/workbench/gather-add.js. user action: the owner gathers from a OneDrive folder shared with them. | open |
| B-2 | 2026-12-19 worker gr-v3b | low: the guest drop link card shows a link's address and passcode only from POST /api/drop/make's answer while the page stays on the gathering (web/tagpup/gathering-drop.js), not always as the canvas draws it: drop.make gives the token and passcode once and keeps only their hashes, by design. A link made earlier says so and offers Make a new link. live: 3 drop sources in the gather file (counted 2026-12-19). | decided: by design, the server keeps no address to show |
| B-3 | 2026-12-19 worker gr-v3b | low: the Google Photos and OneDrive logos (web/common/icons/google-photos.svg, onedrive.svg) are drawn here in the services' colours and shapes, not their published asset files (none could be fetched); the owner may drop the official files in at the same paths. user action: the owner opens a gathering's Select step. | open |
