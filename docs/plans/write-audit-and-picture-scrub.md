# Write audit and picture scrub: damage a write leaves is found by the next index, and the writes are kept to look back at
Live count: 8 photos of photo_index whose picture does not decode, all 8 with an intact original under
D:\Training\Pictures, picture data the same length with 25-70 bytes changed at a 64-byte stride (counted read-only
2026-11-29 after B1's dry run decoded ~56,000 photos: "8 unreadable"). Written 2026-10-26 to 2026-11-11; nothing noticed
them for 3 weeks because the size and mtime a write leaves are what the index compares, and the doctor reads only the
end of each file (tools/doctor.py). kr-track and mu_dance not counted. Memory: 2026-11-02 hardware note (WHEA events).
Domains: Data (the audit store), Files (what a write records, the scrub's read); integration reviews the seams

| Mechanism | The ONE place it lives | Its owner | New or existing |
| What each file write records: path, change id, time, size/mtime before and after, the header region (up to the first scan) before and after, a CRC of the picture region after | `file_changes.write_fields` / `file_journal` (the record is made where `set_state` erases the patch record today) | Files | new record at an existing point |
| Where it is kept: rolling files `data/audit/<library>-<n>.jsonl`, each 50 MB, oldest removed past a total cap (owner sets it; 2 GB proposed), copied by `snapshots` with the library backups | `tagpup/store/write_audit.py` | Data | new |
| A scrub: the index reads each photo's picture region, checks it against the CRC the audit holds (or decodes it when the audit has none), oldest-checked first, N photos per index run | `tagpup/services/picture_scrub.py`, called by the index like the bake | Files | new |
| Where a damaged photo is shown: Activity and `tools/doctor.py` count, `mcp checks` | `tagpup/store/checks.py` | Data | existing, one new check |
| Repairing one from its original | one-off script, below | Files | one-off |

What it does not do: a metadata audit cannot restore picture bytes; the 8 are recovered from the D: originals, the audit
only says when a file last changed and whether its picture was whole then. Picture bytes are not kept (a 2 GB cap holds
about 400 photos' worth).

Steady-state writer: a photo written afterwards has its record made by `write_fields`; a photo whose picture later
changes is found by the scrub within (photos / N) index runs, with no command run.
One-offs: `scripts/repair_pictures.py`, the 8 above: dry run lists each with its original; `--apply` backs up the share
file, then writes the original's picture data into it and keeps the share file's metadata; deleted when its dry run
says 0 left.
Cuts: (1) the audit store and record, tests for a kill part way and the size cap; (2) the scrub and the check; (3) the
one-off. Each under the branch budget; one migration at most (a `verified_at` column) and only after the owner's answer below.

Open for the owner: the cap (2 GB?); where the scrub's last-checked time lives (a column on photos: a migration; or in
the audit files: none); how many photos a run checks (each costs a read of the whole file over the share: ~0.16 s decoded).
