# Write audit and picture scrub: damage a write leaves is found by the next index, and the writes are kept to look back at
Status: partly built: cut 1 merged 2026-11-29 (a179dda4) and cut 2 merged (ab595c64); cut 3 (the one-off) has no script on the trunk and no merge found: not verified
Live count: 8 photos of photo_index whose picture does not decode, all 8 with an intact original under
D:\Photos, picture data the same length with 25-70 bytes changed at a 64-byte stride (counted read-only
2026-11-29 after B1's dry run decoded ~56,000 photos: "8 unreadable"). Written 2026-10-26 to 2026-11-11; nothing noticed
them for 3 weeks because the size and mtime a write leaves are what the index compares, and the doctor reads only the
end of each file (tools/doctor.py). ridge-track and dance_school not counted. Memory: 2026-11-02 hardware note (WHEA events).
Domains: Data (the audit store), Files (what a write records, the scrub's read); integration reviews the seams

| Mechanism | The ONE place it lives | Its owner | New or existing |
| What each file write records: path, change id, time, size/mtime before and after, the header region (up to the first scan) before and after, a CRC of the picture region after | `file_changes.write_fields` / `file_journal` (made in `file_changes._record` just after the row's commit; shipped in cut 1, 2026-11-29, #3527-#3535) | Files | new record at an existing point |
| Where it is kept: rolling binary files `data/audit/<library>-<n>.audit` (length and CRC per record, header bytes raw, zlib when smaller), each 1 GB, oldest removed past a total cap of 50 GB (owner, 2026-11-29), NOT yet copied by `snapshots` (a restore leaves the audit as it was; cut 3 or later) | `tagpup/store/write_audit.py` | Data | new |
| An integrity job, separate from the index (the index is not touched, owner 2026-11-29): once a day it reviews each file the audit says was written since its last review, reads it through, checks its picture against the CRC the audit holds (a decode when there is none) and that the file still holds what the write left (a conflict); its review is appended to the audit | `tagpup/services/picture_scrub.py`, one recurring job beside the snapshots (a safety schedule, DECISIONS: event-driven first) | Files | new |
| Where a damaged photo is shown: Activity and `tools/doctor.py` count, `mcp checks` | `tagpup/store/checks.py` | Data | existing, one new check |
| Repairing one from its original | one-off script, below | Files | one-off |

What it does not do: a metadata audit cannot restore picture bytes; the 8 are recovered from the D: originals, the audit
only says when a file last changed and whether its picture was whole then. Picture bytes are not kept (a 50 GB cap holds about 20,000 photos' worth at ~2.5 MB a photo; metadata and checksums are kept for far more)

Steady-state writer: a photo written afterwards has its record made by `write_fields`; the daily job reviews it the next day, with no command run.
One-offs: `scripts/repair_pictures.py`, the 8 above: dry run lists each with its original; `--apply` backs up the share
file, then writes the original's picture data into it and keeps the share file's metadata; deleted when its dry run
says 0 left.
Cuts: (1) the audit store and record, tests for a kill part way and the size cap; (2) the scrub and the check; (3) the
one-off. Each under the branch budget; no migration: the daily job's last review is a record in the audit files.


Cut 2 keys what it reviews by time and path, never by change id: a restored snapshot winds the journal's ids back and a later change takes an id a record already carries (#3529).
