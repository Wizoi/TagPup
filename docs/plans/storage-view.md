# Storage view: what each library takes on disk, and every folder TagPup fills on its own, with a warning when a disk runs low
Status: built 2026-12-30: SV1 27467ef89, SV2 486d32588, SV3 cdb470b7c, SV4 1423ab9a7, stage-end fix c4592f6f7; findings
#6192-#6214, #6219-#6228, #6262-#6270 each closed. Planned 2026-12-30 (owner's decision); measured read-only by the stage's orchestrator 2026-12-30; the written plan
reviewed by the Integration, Data, Views/AI and Files owners 2026-12-30 (17 wrong, 1 data and 23 lows, every row folded
below; the rows are listed at the end).
Live count (2026-12-30, read-only): 8 libraries, files 1.2 MB to 4.16 GB; their photos' stored sizes sum to 3.3 GB ..
1.03 TB (photo_index: 60,432 rows, 1,033,308,427,669 bytes, of it 836 GB in 2,935 clips), no row with a NULL `size` in
any of the 8; no path shared between two libraries. The home's folders: gather holding 7 files 8.9 MB, oldest
2026-12-19; incoming 0; backups 2,828 files 23.5 GB (8 snapshot folders 23.4 GB, 5 folders of photo copies before a
repair 105 MB that nothing prunes); logs 84 files 16.5 MB; data/cache 64,667 files in 114 folders, 1.09 GB; the write
audit 16 files 424 MB; 3 face resolution traces beside the libraries, 98 MB; the recycle copies under Downloads 1 file
in 56 folders, 67.5 MB (Downloads not under OneDrive on this PC: `recycle_bin._cloud_synced` False); the face weights
`<torch home>/checkpoints` 4 files 388 MB, 3 of them TagPup's (295 MB), the 4th a removed model's; the Hugging Face hub
cache 17 repositories, 36 GB, TagPup's one `models--timm--ViT-SO400M-14-SigLIP2` 4.3 GB. Every folder on C:, 156 GB free
of 931 GB. A warm walk of all of them: 0.17 s (data/cache 0.11 s); `SELECT TOTAL(size) FROM photos` is SCAN photos,
0.05 s warm on the largest; cold times not measured.
Domains: Integration (the route, the reply shapes the two tabs read, the watcher's warning); Data (a library file's size,
the photos' size total, snapshots, backups, the audit); Views/AI (the models' files); Files (the holding area, the
recycle copies, the bounded listing).

Decision for SV1, SV2, SV3, SV4: owner, 2026-12-30: "Yeah, let's add that. It is independent of the Linux work and can start immediately" (accepting the main session's proposal: Libraries gains "Database" and "Photos" sizes beside the snapshots total; the Resources tab gains a "Storage" section, a row for every folder TagPup fills on its own with its size, file count, oldest item and its disk's free space, the holding row listing each held file's gathering with a link to open it; a warning when a disk runs low, through the existing resource warnings, the phone alert being the hardening stage's)

## The owner's words, and two departures

- Libraries already has a **Photos** column (the count). So SV1 adds one column, **Database** (the file and its
  `-wal`), and the Photos column gives the size after the count ("60,432 · 1.0 TB as indexed"): two columns of one
  name would read as a mistake.
- The main session asked for one or two units. The Storage section is cut into its server (SV2) and its page (SV4), and
  the warning is a unit of its own (SV3), because the section alone, with the owners' functions it needs, is near the
  1,200-line budget, and a fix round on a full branch has been refused at the merge before (2026-12-20). The four touch
  no file in common but the SPEC and `tests/owners.py`; SV1, SV2 and SV3 start at once.

## Where each rule lives

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| a library file's size on disk | `tagpup/store/db.py` `on_disk(path)`: `(db bytes, wal bytes)`, two `os.stat` (the `-shm` left out); a `.db` not there raises; a `-wal` not there is 0 (a library no process has open has none), never an open | Data | new, in store (the looks guard's DATABASE pattern holds there) |
| the photos' size total | `tagpup/store/photos.py` `total_size(conn)`: `SELECT TOTAL(size) FROM photos` (0.0 for an empty library); a table scan, no index added (an index would be a migration) | Data | new reader beside `count_all` |
| when the total is read again | `tagpup.store.generations.Cache(("photos",), photos.total_size)` in `home_status`, `get(conn, library.path)` inside `_held`'s look, in its not-refused arm only (a library `schema.problem_on` refuses is read no further) | Data | existing owner |
| the folders TagPup fills on its own | `tagpup/services/storage.py` `FOLDERS`: (key, words, where), each `where` asked of its owner, never spelled here | Integration | new module |
| each folder's owner | holding: `gather_import.holding_folder(gather.file_in(data))`; incoming: `sources.drop.incoming_folder(data)` (today's `_folder(data)` made public, read only: never `sweep` or `listed`, which remove unfinished uploads); backups and data/cache: `core.library.backups_folder(data)` and `cache_folder(data)` (new functions of the data folder that `Library.backups` and `.thumbs`/`.playable` then call); the write audit: `core.library.audit_folder(data)` (likewise, for `Library.audit`); a public link's frozen pictures: `link_tokens` (`collections/shared`, a function there); logs: `logs.log_dir()`; the resource records: `resource_records.folder()`; the face traces: `Library.face_trace_file` of each library of the home (files, not a folder); the models: `tagpup.ml.photo_models.model_files()`; the recycle copies: `recycle_bin.mirror_root()` | each folder's owner | existing, with the new functions named |
| the models' files | `tagpup/ml/photo_models.py` (torch-free, holds `MODELS`): each MODELS entry gains its Hugging Face repository; the face weights' file names and folder rule move here from `scrfd_adaface.py` (`weights_folder`, `missing_weights` then read them). `model_files()`: the three weight files in `dirname(torch.hub.get_dir())/checkpoints` (`TORCH_HOME`, else `XDG_CACHE_HOME/torch`, else `~/.cache/torch`) and the hub repository folder `models--<org>--<name>` under the hub cache (`HF_HUB_CACHE`, `HUGGINGFACE_HUB_CACHE`, `HF_HOME/hub`, `XDG_CACHE_HOME/huggingface/hub`, `~/.cache/huggingface/hub`, each with expandvars and expanduser). Never the whole checkpoints folder or hub cache: other programs share them | Views/AI | existing module, one rule moved |
| a bounded listing | `tagpup.files.shares.listing(folder)` for every folder walked (its DirEntries; `UNANSWERED` is "cut"): no `os.scandir` and no `# unbounded:` marker in storage.py, and storage.py is not added to the looks guard's OWNERS. Sizes and times from `entry.stat(follow_symlinks=False)` only, never `os.stat`, `getsize` or an open; an entry with FILE_ATTRIBUTE_REPARSE_POINT is not descended; a file with OFFLINE or RECALL_ON_DATA_ACCESS (0x1000, 0x400000) is counted "not on this disk", its bytes not added. At most WALK_ENTRIES (200,000) entries and WALK_SECONDS (5 s) a folder: cut short says `"cut": true`, "at least" | Files | existing owner |
| a folder under OneDrive | `recycle_bin.cloud_synced(folder)` (today's `_cloud_synced`, made public): the recycle copies' row is "under OneDrive, not looked at", never walked | Files | existing |
| a folder or file that cannot be read | only the top folder's error is its row's (`{"error": sentence}`, never 0); a subfolder or file gone mid-walk (`incoming/<id>` on Close, `made/`, a pruned backup) is passed over; one refused is counted and the row says "at least" | Integration | new |
| the oldest item | one function in storage.py: `st_birthtime` where the OS gives it, else `st_ctime` (Windows' creation time on 3.11; the Linux stage decides there, where `st_ctime` is the last inode change); a `*.partial` left out. A backup copy keeps the photo's mtime (2015 in backups), so mtime would mislead. A log recreated under its old name keeps its old creation time (Windows tunnelling): accepted | Integration | new |
| a folder's disk | `shutil.disk_usage` of the nearest folder that exists (`recycle_bin._existing`'s rule, made public or asked), one look per volume | Integration | new |
| when the storage answer is read again | `storage.look()`: kept KEEP_SECONDS (300 s), with "as of"; `?again=1` (Look again) reads now unless read under 5 s ago (AGAIN_SECONDS); one walk at a time behind a lock, a second request waiting at most WAIT_SECONDS (10 s) for the first one's answer, else the last answer with "a look is under way". No folder stamp: a nested write moves no top-level mtime | Integration | new |
| the holding area's files | `tagpup/files/holding.py` one new function answering held, `parts/` and `made/` sizes, a made file counted with its held name; storage.py never spells `PARTS` or `MADE`; the held names are `held_names(folder)` | Files | existing owner |
| which gathering a held file is | `tagpup/store/gather_imports.py`, beside `unwanted` (its `_WANTING`, `gather.OPEN`, `_KEEPER_IMPORTED`): for the held names, each wanting gathering by `sha256` (`candidates_by_hash`), DISTINCT files per gathering; a file shared by two senders or two gatherings is under each, said "also in another gathering"; a held name `unwanted()` gives is "no gathering: removed at the next release or start". The row's total is the walk's, never the sum of its lines | Files | existing module, new reader |
| a gathering's library and address | the reply gives the library's name (`gatherings.library` is a file key: `core.library.in_home(data, key)`; a library gone says so, no link) and the gathering's id; the page builds the address through `web/common/rail.js` `pageAddress` (`/<library>/?view=gathering&value=<id>`), never spelled in storage.js | Integration | existing |
| a disk running low | `tagpup/core/resources.py` `DISK_FLOOR`, a constant: free below 10% of the disk or 20 GB, whichever is more. Not a ceiling: not in `CEILINGS`, `over()`, `LIMITS` or ceilings.json (no PC needs another, live: 0) | Integration | new constant |
| which disks the watcher looks at | handed in as `disks()` by `tagpup.runtime.resource_watch` from `tagpup_web.py`, as `ports`, `work` and `card_use` are: the home's data folder's volume and, where different, the recycle copies' (each a word: "home", "downloads"; no path in a record). `jobs/` imports no `files/` | Integration | existing hand-in |
| the warning | `jobs/resource_watch.Watch`, at each whole look after that look's `sample` record (as `_ceilings_judged`), writes a `disk` state record through `Watch._write` (the one write: where the hardening stage's DH4 puts `alerts.tell`) with a `disk` field (its word), `free_gb`, `total_gb` and `said`; `resource_health.WARNED[records.DISK]` = (STATE, "disk", its step), so two disks are two warnings, each resolved by the first look without it. Told in Needs attention and counted on the rail, as every state is; a state is not a mark on the graphs (only events are) | Integration | new kind in existing owners |
| the TagPup bin's kept folders (linux-install B1, on hold) | a seam: one more `FOLDERS` entry, its `where` asked of the bin's owner when B1 builds it. Nothing is built for it now | - | seam only |

Contract rows to add (docs/ARCHITECTURE.md's cross-domain table, by the unit that adds the seam): `storage` -> each
folder's owner (SV2); `resource_watch` disk -> `resource_health` (SV3); `home_status` -> `generations.Cache` and
`db.on_disk` (SV1).

Steady-state writer: nothing here writes a photo, a library or the gather file. The one write is the watcher's `disk`
record in this PC's resource records (tagpup.resource_records), its own folder. No one-off, no migration.

## The units

| Unit | What | Files (its own) | Depends on | Reviewers | Scenario |
|---|---|---|---|---|---|
| SV1 | Libraries: the Database column, the photos' size | `store/db.py` (`on_disk`), `store/photos.py` (`total_size`), `services/home_status.py` (`_held`, `_row`, `libraries`, the Cache), `web/activity/libraries.js`, the SPEC's `/api/activity/libraries` line and Libraries paragraph, `tests/owners.py`, a scenario file and an `_in_a_browser` test (no `style.css`, `state.js` or `index.html`: they are SV4's) | - | Integration, Data | I107 |
| SV2 | The storage answer: GET /api/activity/storage | `services/storage.py` (new), `web/activity_routes.py` (the route), `web/auth.py` (one ADMIN line), `core/library.py` (the three folder functions), `ml/photo_models.py` and `ml/scrfd_adaface.py` (the models' files), `files/holding.py`, `files/recycle_bin.py` (`cloud_synced`, the nearest existing folder), `services/sources/drop.py` (`incoming_folder`), `services/link_tokens.py` (its folder), `store/gather_imports.py` (the held files' gatherings), `tests/test_roots_ingress_keys_cover_the_routes.py` (`again` in `NOT_A_PATH`), the SPEC's route line, docs/ARCHITECTURE.md's contract row, `tests/owners.py`, a scenario file | - | Integration, Data, Files, Views/AI, security | I108 |
| SV3 | A disk running low warns | `core/resources.py` (`DISK_FLOOR`), `resource_records.py` (`DISK` in KINDS), `jobs/resource_watch.py` (the look, the `disk` state), `runtime.py` and `tagpup_web.py` (`disks` handed in), `services/resource_health.py` (`WARNED`, its words and step), the SPEC's warning lines, docs/ARCHITECTURE.md's contract row, `tests/owners.py`, a scenario file | - | Integration | I109 |
| SV4 | The Storage section on the Resources tab | `web/activity/storage.js` (new), `web/activity/resources.js` (`loadResources` asks storage when `state.storage` is unset, and at Look again; never on the 30 s poll), `web/activity/index.html`, `web/activity/style.css`, `web/activity/state.js`, the SPEC's Resources paragraph, an `_in_a_browser` test | SV2 | Integration | I110 |

Each well under 1,200 added lines (SV2, the largest, about 700). A conflict in the SPEC or `tests/owners.py` is
resolved by keeping both.

**Across stages.** The hardening stage (docs/plans/door-hardening.md) also changes `web/activity_routes.py`,
`services/home_status.py` (DH5), `web/auth.py` (DH1, DH5, DH8) and `jobs/resource_watch.py` (DH4). Each of ours is a
hunk of its own (a new route and one ADMIN line; the library rows, not the home's doors; a new look in the watcher);
whichever merges second resolves keeping both. DH4's `alerts.tell` at `Watch._write` must list `records.DISK` among the
kinds it tells, with one sentence ("A disk TagPup uses is running low.") and no number but the free GB. Scenario ids
I107..I110 are past the linux-install plan's (to I96) and the hardening plan's (to I106). The storage reply carries this
PC's absolute paths, as the resources reply's `folder` and `ceilings.file` already do, to an admin at this PC or the
private door (`/api/activity` is not served at the public door): SV2's security review decides it beside DH7.

## How it fails

- **A folder of thousands read at every load** (data/cache: 64,667 files). The listing is bounded (entries, seconds),
  the answer kept 5 minutes, one walk at a time; the tab asks once when first shown and at Look again, never on the
  Resources tab's 30-second poll. A walk cut short says "at least" and why.
- **A folder that cannot be read**: its row says so, with the error, never 0 files. A file or subfolder gone mid-walk
  is passed over. A folder not there yet (incoming before the first drop; the recycle copies before any delete) says
  "not made yet"; the recycle row is shown only while the folder exists (the owner's words).
- **A share that does not answer**: no folder here is on a share today, and the photos' size is the index's `size`
  column, never a walk of the share. A home moved to a share later is listed through `shares.listing`, which answers
  `UNANSWERED` rather than block: the row says "cut", and the lock is never held past the listing's bound.
- **Downloads under OneDrive** (a user action: moving Downloads into OneDrive after copies exist): never walked, said.
- **A library file locked** (an index writing, a backup copying it): its size is two `os.stat` calls, which no lock
  stops; the total is read inside the one look `_held` already makes, waiting LOOK_WAIT for whoever holds it (a busy
  timeout, not a query deadline: the scan is 0.05 s warm on the largest library, and the Cache runs it once per change).
  A held library's row says it cannot be read just now ("database is locked", the open's sentence), its Database
  size still shown; in WAL no index or backup of TagPup's holds a library so, only another program's exclusive hold.
- **Polled while a backup writes**: a file growing is read at its size of that moment; a `.partial` snapshot is counted
  in the size (as `snapshots.total` counts it) and left out of "oldest"; the answer says when it was looked at.
- **Two tabs, rapid clicks on Look again**: one walk at a time; the second waits at most 10 s for the first's answer.
- **Two libraries in one home**: each shows its own Database and Photos sizes; the cache, audit and backups rows are
  the home's; under the cache and backups rows each library's part is a line (the first path part). The audit row is one
  total: its folder is flat, its files named for their library. The summed "their photos" line is honest while no path is in two libraries (live: 0 shared).
- **An update while the page is open**: an old page never asks the new route; a new page on an old server gets a 404
  and says "This server is older than the page: reload after the update".
- **A disk low**: written at every whole look while below the floor, resolved at the first look above it, told once
  until dismissed, never per minute; two disks, two warnings.

## What each tab shows

- **Libraries**: Database "4.2 GB" (in the open row: "4.2 GB, of it 12 MB in its write-ahead log" only when the
  `-wal` is above 0); Photos "60,432 · 1.0 TB as indexed" (a clip's size included; a row whose file is gone still
  counted); the total line below the rows becomes "Libraries 4.8 GB, their photos 1.3 TB as indexed, snapshots 23 GB".
- **Resources, Storage** (below the limits, above the graphs): a row a folder -- "Gathered photos waiting", "Uploads
  under way", "Snapshots and backups" (a line per top-level entry: each library's snapshots, each folder of photo copies
  before a repair, which nothing prunes), "Write audit", "Logs", "Resource records", "Thumbnails and playable copies",
  "Pictures of public links", "Face resolution traces", "Models" (TagPup's own files only), "Copies waiting to be
  recycled" -- its path, size, files, oldest item, its disk's free space ("156 GB free of 931 GB"); the holding row
  opens to each held file's gathering, linked, with how many of its files and their size; **Look again**, and "as of".
  A disk below the floor is told in Needs attention (SV3); the row gives its free space and marks nothing of its own.

## The review rows (2026-12-30), and where each is folded

Integration: P-I1 wrong (the gathering's address: rail.js `pageAddress`, `in_home`), P-I2 wrong (a floor is not a
ceiling: `DISK_FLOOR` a constant), P-I3 wrong (`disks()` handed in; after the `sample`), P-I4 wrong (a `disk` field as
the subject; a state is not a mark), P-I5 wrong (SV2 marks nothing; the page's files are SV4's; the ingress-keys test),
P-I6 wrong (ids past I106), P-I7 wrong (audit and resource records rows), P-I8 low (no folder stamp), P-I9 low (the
generations Cache), P-I10 low (folder functions in core/library.py), P-I11 low (where the tab asks), P-I12 low (DH4,
contract rows, paths at the private door). Data: P-D1 wrong (`-wal` absent is 0), P-D2 wrong (the generations Cache),
P-D3 wrong (the refused arm; LOOK_WAIT is no deadline), P-D4..P-D9 low (the backups and audit owners, the audit,
link pictures and face traces rows, lines under backups, no stamp, `.partial` and `st_birthtime`). Views/AI: P-V1
wrong (TagPup's weights folder), P-V2 wrong (the repository in MODELS), P-V3..P-V9 low (the hub cache order,
photo_models owns the rule, named files only, no symlink followed, Data owns photos.py, the Cache's stamp first, "as
indexed"). Files: P-F1 wrong (the wanting rule beside `unwanted`), P-F2 wrong (DISTINCT, a shared file under each),
P-F3 wrong (held, parts and made from holding.py), P-F4 wrong (`shares.listing`, a deadline on the wait), P-F5 wrong (a
subfolder gone is passed over), P-F6 data (OneDrive, entry.stat only, reparse points, offline files), P-F7..P-F11 low
(the nearest existing folder, the oldest item, no stamp, the stats in store, drop read only).
