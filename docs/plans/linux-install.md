# Linux install: the same releases install, update and run on a Linux server; the Windows service install supports Windows Server 2016 and later, a domain controller included; one TagPup bin for every delete

Status: planned 2026-12-30 (two planning runs, with the Integration, Files, Media and Data owners and the security
reviewer; the written plan reviewed by Integration, Files and the security reviewer, its rows folded below). Every
owner question is answered (below). Go given 2027-01-01 (owner: "start the Linux/windows install work next"), which
lifts the hold of 2026-12-30 ("Ok, don't start implementing the Linux support until I ok"). Re-checked 2027-01-01 by
the Integration, Files and Data owners and the security reviewer against the trunk the door hardening, the security
page and the storage view had moved; the cites below are of that trunk. Re-planned 2027-01-01 after the first build run merged W1, J1, L1, L2, L4, L5, L6, L8 and S1: the owner's answers on L6, B1 and M1 are folded below and a unit M2 added; the cites of the units not yet built were re-checked by the Integration, Files and Data owners against a817ea119.

On Linux TagPup runs as a container (owner, 2026-12-30, asked "plain Linux with a system service, or an app/container"
on a NAS appliance: "Id want an appcontainer"): an OCI image, which a NAS appliance's app runs, not a system service.

Live count (2026-12-30, read-only, this PC):
- The 8 library files hold 72,651 photo rows; 9 roots at 12 placed locations on 2 volumes. No location is held by two
  libraries (0); 9 location pairs nest one library's root inside another's. 0 rows lie in a `.tagpup-deleted` folder.
- 0 rows differ in case from their folder's listing; 0 groups of rows differ only in case.
- 301 rows are under no root (a native Windows path; they name nothing on Linux), after three roots were set
  2026-12-30 (owner: "Set the roots for all but photo_index to just leave the one folder for now").
- 3 sealed connected-account tokens in the home's gather file (DPAPI, the Windows user's key); 0 sealed album links.
- The product does not import on Linux: `tagpup/files/recycle_bin.py` imports `winreg` at its top and
  `tagpup/files/shares.py` imports it; essentially every `tests/test_*.py` fails at import there.

Domains: Integration (install, host, entry points, the release, GitHub's runs) owns most of it; Files (paths, shares,
renames, delete and the TagPup bin, the watcher, mounts); Media (ffmpeg's one pin, clips deleted); Data (the bin's
settings, the doctor's check, the accounts file's setup-code row); the security reviewer on every unit that touches a
door, an account, a key or the bin (red team, then blue team). Integration reviews the seams.

## The decisions

- DECISIONS 2026-12-30: TagPup gains a Linux install of the same releases, proven on WSL2 outside a session; the Windows
  service install stays, and supports Windows Server 2016 and later, a domain controller included.
- DECISIONS 2026-12-30 (this plan's merge): ONE TAGPUP BIN FOR EVERY DELETE, Windows and Linux; the Windows Recycle Bin
  is no longer used (owner: "We should do a but set a max size limit and date expirstion, so sort of act like the
  windows recycle bin for just tagpup. You should be able to reuse all existing mechanics into recycle bin today,
  including the fallback if out of space"; "Yes" to "5% of the disk and 30 days, both changeable in settings?"; "And
  note, that includes removing the windows recycle bin. One path for all recycling").

Decision for W1, P1, W2, L8w, J1, L1, L2, L4, L5, L6, L7, L8, L9, L10, L11, M1, M2, S1, B1, B2, B3: build, owner, 2026-12-30 (Q10 "A": build all as one stage; Windows units first, the Linux units with no dependency start at once, the Linux chain does not wait on W2; go 2027-01-01; M2 cut from M1 by the main session 2027-01-01, on the owner's answer to M1's B-2)

Decision for L7b, M3: main session 2027-01-01 on review findings #6799 #6801 #6808 (L7b; the owner's "The image owns them (Recommended)" and "Container now, Windows later (Recommended)") and the owner's answer to #6769 "First sync only records (Recommended)" (M3)

Decision for L9d: main session 2027-01-01, cut from L9 on the owner's answer "a" to L9's B-7/B-11 (DECISIONS 2027-01-01, TagPup a network of its own in the container): the doors' part, product code at every door, merged before the container's files

Uncuttable for L9: owner, 2027-01-01, "mark it uncuttable": the compose test reads the Dockerfile, the bake, the compose file and the image's workflow together; a half leaves a test of a definition that is not there (about 1,300 added with the fix for the owner's "a")

## What holds already (read from the code, 2026-12-30)

- The release is platform-neutral: one zip, release.json listing every file in `locks/`, SHA256SUMS and the
  attestation bundle (`scripts/build_release.py`); `gh attestation verify --bundle` already runs on ubuntu
  (`release.yml`). `release.take` (hash, attestation, members: no links, no `..`, no drive names) runs unchanged.
- `updater.py` is portable; `current.txt`, `START_NEW`, rollback and the drop are plain files and exit codes. The
  service account writes `current.txt` itself (`serving.write_current`, `os.replace` in `<app>`).
- Models: device is `cuda` only when torch sees one; `locks/cpu.txt`'s torch 2.5.1+cpu has Linux cp311 wheels.
- ffmpeg: found on PATH (`config.locate_ffmpeg`); NVENC is probed once (`clip_convert.gpu_encodes`) and libx264 is the
  fallback, so a server with no card takes it with no new branch. TagPup never encodes HEVC. What TagPup asks of
  ffmpeg (`-hwaccel cuda`, `h264_nvenc`, `libx264`, native `aac`, mp4 `+faststart`, `-progress`, lavfi `color`,
  `scale`, `setsar`, `mjpeg`, `image2pipe`, ffprobe's stream, format and packet entries, and the door hardening's
  `-protocol_whitelist file` and `-format_whitelist mov,asf,avi,mpeg,mpegts,mpegvideo` in `files/video_frames.py`) is
  all in a gpl build with the NVIDIA headers; nothing is particular to the build the Windows installer takes today.
- `core/byte_lock.py` has an `fcntl.flock` arm; `db.lock_for` is in-process; `paths.CASE_INSENSITIVE` / `COLLATE`
  already branch by platform; `watching.make_observer` falls to watchdog's inotify observer; `processes.is_alive`,
  `command_lines` (`/proc`) and `started` have POSIX arms.
- A library setting with a default needs no stamping: `settings._filled` gives the default of any key a library does
  not hold (`services/settings.py:459`), and an older app ignores a key it does not know (no `oldest_reader` move).
- A delete is never an operation History lists or undoes (`store/file_journal.py:65-71`); a delete killed part-way is
  settled by a look at the file (`services/photos.py` `settle_delete`; `store/file_journal.py:65-72`). Convert's and Make smaller's original is
  removed for good, not binned (`services/convert.py`, owner 2026-11-12): unchanged by this plan.
- Every door binds loopback only, 127.0.0.1 and ::1 (`web/app.py` `bind`, `bind_all`; DECISIONS 2026-12-30, the door
  hardening), with one exception (owner, 2027-01-01, L9's B-7/B-11: "a"; DECISIONS 2027-01-01): in a container TagPup
  has a network namespace of its own, and there the remote and public doors each bind one fixed address on the compose
  network, named once in `core/serving.py` beside `in_a_container()` and read by the compose generator (never an
  argument, an option or an environment value; outside a container the arm is never taken) (L9d). The local door stays
  on loopback, which in its own namespace is TagPup's alone. Only a door's own proxy is trusted for the client's
  address: one predicate in `web/security.py` (loopback; in a container the tailnet sidecar's fixed address at the
  remote door, the Funnel sidecar's at the public door); `auth.client_address` reads X-Forwarded-For from that peer
  alone, every by-hand fallback to the socket address goes through it, and in a container a remote or public door
  refuses any other peer before it counts a sign-in (L9d). The host asks only the local door (`serving.ask`, through
  `serving.LOCAL`, no proxy), and the remote doors' own server ends with it.
- Until a home's accounts file exists, the remote doors answer every request 503 "Sign-in is unavailable"
  (`auth.Door._remote`, before any route's need is read), and the first-admin route is this PC's only
  (`security.THIS_PC_ONLY`). An address-keyed limit already counts an IPv6 client by its /64 (`accounts.address_key`).

## The seams, each with its one owner

| Seam | Count (grep, 2026-12-30) | The ONE place | Owner | Answer | Unit |
|---|---|---|---|---|---|
| Windows imports at module top | `winreg` 3 lines in 1 file; `windll`/`WinDLL`/`wintypes` 31 lines in 8 files; `e.winerror` on a POSIX OSError (`field_values.py:870`) | each module, behind its call | Files | imported where called; the import graph loads off Windows | L1 |
| A rename over an existing name | 9 `os.rename` sites relying on Windows' `FileExistsError` (`files/names.py` 6, `files/holding.py` 2, `services/convert.py` 1) | one function in `files/names.py` | Files | `os.link` then `os.unlink`; `link` refused (EPERM, EXDEV) is a sentence, never `os.rename`, never a copy | L2 |
| A photo rewritten in place | `os.replace(scratch, photo)` (`field_values.py:862`) | `files/field_values.py` | Files | the new file takes the photo's group and mode (setuid/setgid stripped; scratch made 0600, then fchmod); its owner becomes TagPup's uid (no CAP_CHOWN) | L1 |
| Delete | `recycle_bin.py` 898 lines, ~640 of them the Windows Bin, the Downloads mirror and the 2 GB copy rule; read since by the storage view (`services/storage.py:82,137,171`: the `recycle` row, `cloud_synced`, `nearest_existing`), `runtime.watched_disks` (`:419-430`) and `jobs/resource_watch.py:92-96` (the `DOWNLOADS` words) | `files/recycle_bin.py` (the kept arm) | Files (Media, Data review) | the TagPup bin, below | B1, B2 |
| Process trees | `processes.py` 95 platform lines; `kill_tree` signals one pid; `start(own_group)` and `end_with_this_process` are no-ops off Windows; `kill_tree` of a pid that leads no group (`clip_convert.py:487`, `video_frames.py:350` `_end`) | `tagpup/core/processes.py` | Integration (Files, Media review) | `start_new_session`; `killpg` only for a group leader, else `/proc` descendants; SIGTERM then SIGKILL after a deadline; `PR_SET_PDEATHSIG` a `start()` argument | L4 |
| A program's file, a lock's name | 3 spellings of `.exe`; `variant + ".txt"` 4 times | `tagpup/deploy/__init__.py` (`program_file`, `lock_name`) | Integration | no suffix; `linux-<variant>.txt`; Windows' names never change; L5 adds the two, L7 moves host.py's and install.py's uses | L5, L7 |
| ffmpeg's missing/broken sentences | 2, naming winget (`config.py`) | `tagpup/config.py` | Media | a sentence for each platform; the desktop install keeps finding ffmpeg on PATH or winget (unchanged) | L5 |
| ffmpeg's version | three today: the installer's 9.0.2 full build, `release.yml`'s 9.1 essentials, `tests.yml:125`'s unpinned choco | `locks/ffmpeg.json` | Media + Integration | one BtbN month-end autobuild: the tag, the win64-gpl and linux64-gpl assets, each SHA-256, the ffmpeg/ffprobe entries, a renew-by date; read by the image's build, both workflows; the ps1 keeps literals (it runs before any release is unpacked) and a test holds all four equal | P1 |
| Locks | `tools/lock_packages.py` locks only `x86_64-pc-windows-msvc`; `pywin32` pinned with no marker | `tools/lock_packages.py` | Integration | `locks/linux-cpu.txt`, `locks/linux-test.txt` (`x86_64-unknown-linux-gnu`, Python 3.11.9); no `linux-cu121` (no instance) | L6 |
| The account judge | `host.token_facts` (WinDLL) and `host.refusal` (accepts `S-1-5-80-` only), callers `host.py:297`, `install.py:213`, `install_app.py:574` | `tagpup/deploy/account.py` (new; in `HOST_FILES`) | Integration + security | one judge with a Windows arm and a POSIX arm; W2 changes only the Windows arm, J1 writes the POSIX arm | J1, W2 |
| The server's environment | `host.FROM_WINDOWS`, `environ["SYSTEMROOT"]` (a KeyError off Windows); HOME unowned on a read-only root (`gpu.py:83`, `clip.py:63`) | `host.environment` | Integration | an allow-list: PATH the tools folders + `/usr/bin:/bin`, `HOME` and the caches in the installed volume, `LANG`, `TZ`; no `LD_*`, no `PYTHON*` | L7 |
| The host's stop and restart | it hears only `KeyboardInterrupt`; exit 0 means "do not restart"; `HOST_CHANGED` exits leaving the server running (`host.py:744`) | `deploy/host.py` + the compose file | Integration | `STOPSIGNAL SIGINT`; in a container a host stopped for the owner stays up idle with its reason said (`restart: unless-stopped`); on `HOST_CHANGED` the server is drained and stopped first; the init in the image's ENTRYPOINT | L7, L9 |
| The doors in a container | the local door trusts loopback with no sign-in; the host waits on and stops through it (`serving.ask` through `serving.LOCAL`, `host.py:512,791`) | the host's doors | Integration + security | TagPup in a network namespace of its own (no `network_mode` on it); the local door stays, on its loopback only, never a serve or Funnel target; the remote and public doors on their fixed addresses, each trusting only its own sidecar; `network_mode: host` refused; a request with the tailnet name as Host is refused at the local door | L7, L9d, L9 |
| A home or app on the wrong filesystem | WAL is unsafe on CIFS and on WSL2's `/mnt/c`; a share or FUSE volume at 0777 lets any NAS user replace code | the host's start | Data + security | the host refuses an app or home not owned by its euid, with group or other write bits, or on a network or FUSE filesystem, in a sentence; L9 uses named volumes | L7 |
| A root across two mounts | `services/sync.py:385` `_removable` confirms a root by one file anywhere; an unmounted child dataset reads empty and its rows are removed | `services/sync.py` `_removable` (the one function both removals pass), the fact from `files/shares.py` | Files | each mount under a root confirmed (its mount table line, and it lists) before rows under it are removable; the mounts seen under a root are remembered (the home's `data/mounts/mounts.db`, Data's `store/mounts_seen.py`) and a remembered mount a later sync cannot confirm holds the whole sync not in step, said, retried in an hour, as a share that does not answer; the mount table has one reader, `core/mounts.py` (M1); a root on a network filesystem is refused where a root is added and before the walk, with a sentence (on Linux nothing is a share) (M2) | M1, M2 |
| Sealed values | `core/dpapi.py`, 2 users (`connected_accounts.py`, `sources/icloud_link.py`); the sign-in providers file | `tagpup/core/sealing.py` (renamed from dpapi) | Integration (Data reviews the stored form) | AES-256-GCM with a key file on both platforms (Q4); L8 adds it and the POSIX arm, L8w switches Windows and deletes DPAPI; sealing also covers the providers file | L8, L8w |
| The first admin in a container | the first admin is made only at the local door (`accounts_routes.py:146`, `security.THIS_PC_ONLY`); the remote doors answer 503 while no accounts file exists (`auth.Door._remote`) | `services/accounts.make_first_admin` (the one maker) | Integration + security | a one-time setup code (Q11), below | S1 |
| The image and its compose file | `Install-TagPup.ps1` + WinSW on Windows; no image | `deploy/container/` | Integration + security | below | L9 |
| The folder watcher | the overflow report is a Windows emitter's; inotify takes a watch per directory and `max_user_instances` 128; the mask includes open/close-nowrite (`watching.py:429`); a refused schedule retried every 30 s with a full walk (`watching.py:714`) | `jobs/watching.py` | Files | event filter created/deleted/moved/modified/closed; both limits said in a sentence, the folder `not_watched`, no retry; overflow by an emitter subclass | L10 |
| GitHub's runs | `tests.yml` runs `windows-latest` only, nightly and by hand (`tier` all/fast/map; no push starts a run); `release.yml` is started by hand for a commit of main (build on windows, publish on ubuntu) | `.github/workflows/tests.yml`, `release.yml` | Integration | an ubuntu job running only `tests/test_on_linux_*.py`; a container smoke in `release.yml` | L11 |
| Server 2016's PowerShell | `Invoke-WebRequest` with no TLS 1.2 set; the drop unpacked by `Expand-Archive` | `scripts/Install-TagPup.ps1` | Integration + security | `SecurityProtocol` set to exactly Tls12 at the top, no validation callback; the drop by the .NET reader with the name check pinned zips use (resolved full path under the target, `:` refused); the service started and its state read | W1 |
| A domain controller | `S-1-5-32-544` is the domain's Administrators there; a virtual account reaches the network as the DC's computer account | `Install-TagPup.ps1`, `deploy/account.py`'s Windows arm, `docs/SERVER_SECURITY.md` | Integration + security | a gMSA (Q2), only the tailnet door (Q14) | W2 |
| Desktop routes on a headless server | `web/desktop.py` `os.startfile` | server-install-and-updates Q7 (accepted 2026-12-26) | Views/Integration | that plan's unit, not this one | (there) |

## The TagPup bin (B1, B2, B3)

- **Where.** `<top>/.tagpup-deleted/<YYYY-MM-DD>/<the photo's path relative to the top>`, the day in UTC, where
  `<top>` is the highest folder inside the photo's root on the photo's own filesystem: the root itself, or the mount
  point under the root of a child dataset or a separate bind mount (a rename across them fails EXDEV). One kept
  folder per filesystem a root spans, never a folder per library (comparison with open-source photo apps,
  2026-12-30). A rename that would still cross a filesystem is refused with a sentence (below). A delete is a rename into it (no copy, so the 2 GB clip rule of DECISIONS
  2026-11-08 goes with its six copies: `bulk_edit.py:331`, `selection.py:302,326,349,353`, `selection_folders.py:44,62,99`,
  `bulk-words.js:89-97`, `photo.js:888-891`, `stale.js:19`). A second delete of one name on one day takes `_free_name`.
  The folder's name is one constant, read by the walk's skip, the doctor's check and the routes. The bin's code is
  named `deleted_*`, never `kept_*` (`images.kept_copy` and the storage view's "kept" already mean other things).
- **It is ours.** On Linux the kept folder and each day folder are made 0700 and owned by TagPup's uid; one that is
  not, or is a link, refuses the delete with a sentence. On Windows it gets the hidden attribute (one Windows call
  kept) and inherits the root's rights: on a share, people who can read the share can read what is kept there, as
  they could before it was deleted (said in docs/SERVER_SECURITY.md).
- **Kept, or asked.** Reuses `NotKept`, `for_good` and the page's "delete for good?" question: asked when the kept
  folder's total plus this delete would pass the cap, when the file is larger than the cap, when the rename would cross
  a filesystem (EXDEV) or is refused, and when the file is under no root (a Just-look file, the 301 unrooted rows).
  Never a quiet purge of other kept files, never a copy. A library's roots for the bin are read in one place,
  `photos._roots_of`: each line of its `library.roots` setting and the place on this machine of each root of its
  `roots` table, since one live library holds a root row and 1,309 photos in its row form and no `library.roots` line
  (B2's review, 2027-01-01).
- **The cap and the age** are two library settings, beside `audit.cap_gb` (`core/validation.py:424`, a `deleted` row in
  `validation.SETTING_GROUPS`, a `LibrarySettings` property beside `audit_cap_gb` in `services/settings.py`; journaled
  by `settings.change`): `deleted.keep_days` 30 and `deleted.cap_percent` 5, the cap judged per kept folder against its
  root's disk (the setting's help says so). The usage is summed from listings once a process (one function of
  `recycle_bin`, through `shares.listing` under `shares.bounded`, never under `db.lock_for`) and counted on; it can only
  overshoot, which only asks. The storage view's walk stays its own: neither reads the other's sum. A sum under way is
  registered and taken out in that one function, `recycle_bin.deleted_bytes`, each sum its own by identity, so two
  first sums of one kept folder at once (the bulk Delete's question beside a Delete in another tab) both answer, and a
  file kept meanwhile is added to each (B2's review, 2027-01-01).
- **Past the age, removed for good**: at each delete (under `file_changes.exclusively`, before the cap is judged) and
  daily as a `SAFETY` job beside snapshots (`jobs/recurring.py`), per library over its own roots. It removes only a
  day folder directly under a kept folder at a `<top>` inside one of the library's own roots, whose name parses, is in
  the past by `keep_days`, and whose own modified time is older than `keep_days`, both asked in one place,
  `recycle_bin._goes`, which the listing's "goes" asks too (an Empty of one file, or a file put back by hand, moves the
  day folder's time, and the day it goes with it; B3's review, 2027-01-01); `lstat` on each part, following no
  link or junction, the same `st_dev` as the root; a root that does not answer is skipped, never "empty". Counts go
  to `job_runs`. A server clock set far ahead still expires early: said, not defended. Two libraries on one root
  location: no live instance (0), no rule written for it. A nested root's kept folder is never counted or expired by
  the outer library. A kept file is removed in one place, `recycle_bin._unlink` (a file confirmed for good too), which
  on Windows takes a read-only file's attribute off first; one it cannot remove (held open) is left and counted, and an
  expiry that fails never fails the Delete that asked it (B2's review, 2027-01-01).
- **Never a row, never served.** The walk's one skip (`images.py`, `split_listing`) leaves out the kept folder at any
  depth, and appliance folders (`@eaDir`, `#recycle`, `.zfs`); the watcher and the Folders tab ask the same rule; a
  root at or under a kept folder is refused; a path in a kept folder is refused wherever a photo's bytes are served,
  asked in one place: `core/paths.py` `in_bin` beside each `recycle_bin.being_deleted` in `services/photos.py`
  (`page_copy`, `video`, `video_at`, `video_bytes`) and `tagpup_routes.py:1103`, which every route in
  `tests/test_every_route_that_serves_bytes_is_counted_or_says_why.py`'s list reaches (a copy, a clip, a face crop, an
  album's download, a shared link's bytes). The doctor gains "rows in a kept folder" (an older TagPup after a rollback
  walks it): a Check in `checks.RULES` (broken, not reported), judged by segment on the row form (`in_bin` answers the
  row and the native form), fed by the one pass of `SELECT path FROM photos` that `checks.unrooted_by_folder`
  (`store/checks.py:346`) already makes, no second scan, no `LIKE` (that scan's own answer keeps only unrooted rows,
  so the new check is not folded into its answer). `tests/test_doctor.py`'s lists change with it.
- **The storage view** (`services/storage.py:69-70` already says the kept folders join as one row, its `where` asked of
  the bin's owner): B1 adds the `deleted` row, one per disk a kept folder lies on (never the first root's disk for
  all), from the same `recycle_bin` function over the home's libraries' roots; the note "B1, on hold" there is
  rewritten. Off Windows `runtime.watched_disks` hands no `DOWNLOADS` disk (today `bin_volume` raises there and
  `~/Downloads` would be watched as copies waiting to be recycled). The photo roots' disks do not join the disk-low
  watch: the cap already asks at the delete.
- **See and empty** (B3; the owner approved the bin told "You see what's in it and empty it from TagPup"): the
  library's Settings page, in the `deleted` group beside the two settings, lists what the library's kept folders hold
  (each file's root, day deleted, relative path, size, and the day it goes; names only, never a picture, since a kept
  file is never served) and empties one item or all, each with its confirm, each for good. One function, "this
  library's kept folders" (the outer library of a nested pair never lists or empties the inner's: 7 nested
  root-location pairs across two libraries, 0 locations held by two, counted 2027-01-01). The listing is
  `recycle_bin`'s one function above, cut and said "at least" when its bound is reached, `lstat`, no link followed; the
  remover is B1's expiry remover with a selector (past the age, one item, all), no second deleter, under
  `file_changes.exclusively`, never `db.lock_for`; a thin service beside the delete's in `services/photos.py`. The
  remover, `recycle_bin._remove_tree`, hands back what it removed when it stops part-way (a share that stops
  answering), so the run, the reply and the kept folder's sum say what went; a Remove of one file lists only its own
  day folder under the lock. The page reads the bin again with each read of its settings (`settings.js`
  `readSettings`), so a save of the days shows the new "goes" (B3's review, 2027-01-01).
  `GET /api/deleted` and `POST /api/deleted/empty`, both ADMIN as `/api/photo/delete` and `/api/settings` are
  (`web/auth.py`); an item is named by its root folder as the library's settings give it (the `library.roots` line the
  admin already reads at `/api/settings`: a line has no name), its top, day and relative path, matched by equality
  against the server's own listing and never joined into a path, so `..`, a link or a path outside a kept folder is
  refused (B3's review, 2027-01-01). Not journaled and no INTERNAL change: no row of the library changes, and a
  crash part-way leaves fewer files, which the next listing shows; who emptied and how many go to one `job_runs` row
  (`services/job_runs.EMPTIED`), who in its `actor` alone and how many in its counts and note, as the expiry's counts do. The reply lists again and says "removed N". Restore stays by hand.
- **Restore** is by hand (the relative path is kept); the next sync indexes the file as new. Items already in the
  Windows Recycle Bin stay there (no migration).
- **Clips**: no copy, so a clip is an ordinary file against the cap; the poster and playable copy are the library's
  cache, removed with the row as today; `being_deleted` still refuses the stream and `clip_makings.stop` runs before
  the delete; a rename refused by an open handle says who holds it, as today.

The cut: **B1** adds the kept arm, used off Windows only, the two settings, the daily job, the skip, the doctor's
check and `in_bin` (additive, about 600 lines); **B2** makes it the one path on Windows too and removes the Windows
Bin (~640 lines of `recycle_bin.py`: `no_bin_reason`, the Downloads mirror, `room_for`, the BitBucket registry and
size queries, the copy rules, `recycle_through_this_pc`, `send_to_recycle_bin`, `config.py`'s `TAGPUP_RECYCLE_BIN`);
the drive-kind code `shares.py` uses moves into `shares.py`; the reply keys `through_this_pc`, `no_bin_reason` and
`copy` change, so the pages' wording rides here ("Recycle Bin" in `bulk-words.js` ~40 lines, `photo.js`, `bulk-edit.js`,
`index.html:151,361`, `web/common/paths.js:48`; the Python sentences in `recycle_bin.py`, `selection.py`,
`tagpup_routes.py`, `photos.py`, `bulk_edit.py`, `journal.py:153`), with a browser test (net deletion);
**B3** is the bin on the Settings page: its two settings (`settings.js` builds the groups from `/api/settings`, so they
may show with B1 alone), what it holds, and emptying it, with a Files scenario (empty one, empty all, killed part-way,
two at once, a root away) and its browser test with both confirms (about 900 lines). B1 also rewrites `storage.py`'s
note, and B2 removes the storage view's `recycle` row, `UNDER_ONEDRIVE`, the `DOWNLOADS` disk and its words in
`runtime.py` and `jobs/resource_watch.py`; `nearest_existing` moves to `shares.py` with the drive kind (the storage
view's `_disk` keeps it) and `cloud_synced` goes or moves with its one reader.

## The setup code (S1, Q11)

No new route and no second maker: `POST /api/accounts/first-admin` gains the code arm and `make_first_admin` stays
the one maker.
- Minted only in a container (a variable named in `core/serving.py`, set by L7's host for the container alone; WinSW's
  stdout is a log file, so Windows and a domain controller mint none: there the local door makes the first admin),
  only in a home where nobody has an account (`has_people`: no accounts file, or one a claim that failed in its
  write left with nobody, so the next start mints another) and no library; otherwise a sentence, and the first
  admin only at the local door (`docker exec`).
- The remote doors answer 503 while no accounts file exists (`auth.Door._remote`, before any route's need). S1 adds
  one arm there, before the `is_there` raise: only `POST /api/accounts/first-admin` exactly, the sign-in page and its
  assets, at a door that is not capped, with the container's variable set; everything else stays 503. Tests: with the
  arm deleted the claim is 503; any other route with no accounts file is 503. The route leaves `security.THIS_PC_ONLY`
  only for that arm.
- At least 128 bits, pasted; printed by one `print` in one function of `tagpup_web.main` to stdout only, never through
  `logging` (the root logger writes `data/logs`, which the Activity page serves and backups hold); its hash held in the
  server's memory only, never in the home. A restart replaces it; it expires in an hour; it is single use.
- Attempts limited globally, not per address (behind the sidecar the address may be missing or shared): 10 failures
  kill the code until the next start; compared in constant time. The counter is a count of its own (not in
  `_failures`, feeding neither `CEILING` nor `ADDRESS_LIMIT`, at most 10 events written), and the code is compared and
  the counter moved before the password is hashed or judged (`_HASHING` admits 2 at `COST` 2^17): a test proves a
  wrong code takes no hashing turn. Through the remote door one sentence answers wrong, expired, killed and never
  minted alike (the door hardening's rule: a failure tells a remote person nothing of the house).
- The code's lifetime, its attempt count and its bit length are named constants in `services/accounts.py`, each a
  `Value` in `security_values.GROUPS` ("sign_in"), shown on Admin > Security and not editable (the attempt count a
  count, not a `Limit`); every sentence stating one (the printed line, the refusal) says it from its constant
  (`durations.said`; `tests/test_a_security_sentence_says_the_value_it_states.py`).
- Redeeming the code and making the first admin are one transaction: the code is burned as the last statement of the
  write that checks the accounts file has no people (`services/accounts.py:728`, `_add`, run by `store.write` at
  `:751`), and only on success; two claims racing make one admin. A commit that then fails leaves the code burned and
  no admin: the next start mints another (said, not defended).
- The route has its `auth.NEEDS` row (open without a session while 0 accounts) and is refused by door at the public
  door (`security.is_public()`, never by Host); 404 once anyone exists. On a claim the server prints "admin made at
  <time> from <address>", and `make_first_admin` (`:763`, the one maker) passes the request's address to `_add`'s
  "added" event, which records it: no second record.

## The container (L9, Q1, Q12, Q13)

- The image is the tools folder: a base pinned by digest; Python 3.11.9, uv, gh, ffmpeg (P1's pin) by SHA-256 in a
  root-owned, read-only tools folder; the init in ENTRYPOINT; the host the entrypoint, as a non-root uid
  (below; never from argv). The repository and signer workflow come from a
  root-owned file in the image, never from the compose file, the home or an environment value. The image build takes
  one release tag, verifies it with `release.take`'s checks and bakes it into `<Tools>/drop/<tag>`; the first start of
  an empty app volume installs it through `_take_drop`, unchanged. Every update, rollback and hand-over after that is
  the in-app updater's (Q1). A new image is needed only for a tools pin, a host change, a lock change or a trust-root rotation. The app volume is writable
  by the running uid (the updater installs there), so code in it could persist across a restart. In a container
  the host checks the release at every start (L7b): each installed version keeps its release zip and attestation
  bundle beside it, pruned with it; the first thing a start and a rollback do is re-verify the kept zip with gh
  offline against a trust root baked read-only in the image, the repository and signer from the image's root-owned
  file (the baked drop against the root-owned `<Tools>/drop/<tag>` zip, no gh), then hold every file under the
  version equal to its zip member, with no extra file (a `__pycache__` .pyc) and no link; the image's baked tag is
  the floor (no downgrade through `current.txt`). A refusal is said in a sentence and the previous release starts,
  itself checked; with none, the host stops and says why, never retrying forever. In a container the host never
  takes the volume's host. The Python environment is the image's (owner, 2027-01-01: "The image owns them
  (Recommended)"): the image holds the environment for its lock, read-only, the server runs on it, and a release
  whose lock differs is refused with "needs a newer image", which the Update page says as "pull the new image".
  The check stops persistence across a restart only. Windows has the same exposure (the service account can
  modify its installed versions): "Container now, Windows later (Recommended)"; a findings row holds it for a
  unit of its own. docs/CONTAINER.md says what the NAS catalog's own Update
  button does: it changes the tools image only; releases arrive through TagPup's Update page (comparison with
  open-source photo apps, 2026-12-30). The image's ENV sets PYTHONDONTWRITEBYTECODE, spelled as host.environment
  spells it, so a CLI run by `docker exec` writes no bytecode beside a version's files, and docs/CONTAINER.md says to
  run it as the image's user: bytecode root wrote cannot be removed by the host, which stops naming the command.
- The compose file, generated by the image's workflow with the digest and attested as a release asset: named volumes
  for the app and the home; photo roots mounted at fixed paths that a sample `machine_roots.json` names, beside a
  sample `machine.json` with `variant: cpu`; `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges`, a tmpfs `/tmp`;
  `group_add` the photos group the owner makes once (Q13); no Docker socket, never privileged, no `ports:`. The uid
  and gid are the compose file's `user:`, configurable, the NAS apps' convention 568:568 the documented default; the
  judge refuses uid or gid 0, any group 0, and a uid that does not own the app and home volumes.
- A Tailscale sidecar (Q12), TagPup in a network namespace of its own (owner, 2027-01-01, L9's B-7/B-11: "a"; a
  userspace sidecar forwards a tailnet connection on any port to its own 127.0.0.1, so TagPup never shares its
  namespace): one ordinary bridge network of the compose project, not `internal` (the updater, phone alerts and the
  sidecars need egress), a fixed subnet and a fixed address for TagPup and for each sidecar, the constants
  `core/serving.py`'s (L9d), which the generator reads; no service has a `network_mode`. The sidecar by digest,
  userspace mode (no NET_ADMIN), no `--ssh`, no routes, no `TS_LOCAL_ADDR_PORT`, `TS_SOCKS5_SERVER` or
  `TS_OUTBOUND_HTTP_PROXY_LISTEN`, its auth key from a secret file (one-off, tagged), never an environment value or a
  login URL in the log; its serve config a root-owned read-only file sending 443 to the remote door only. Neither
  serve nor Funnel can target the local door's port (a test parses the compose file and the serve files). Funnel is a
  second sidecar under an opt-in profile, to the public door only, on the network with a fixed address of its own (not
  `network_mode: service:`), so the public door tells it from the first, with its own state and socket;
  docs/CONTAINER.md says a Funnel name appears in the public certificate logs at once, so scanners find the door at
  once. `tailscale serve` is the TLS proxy TagPup trusts (its cookies are `__Host-` and Secure); only a door's own
  sidecar is trusted for the client's address, and in a container any other peer at a remote or public door is refused
  (L9d). The serve files target the doors by service name (`http://tagpup:<port>`), never 127.0.0.1 or the local
  door's port. That this digest's serve takes a named, non-loopback backend, that the client's address reaches TagPup
  through serve and through Funnel, and that B-7's request from a second tailnet device to the local door's port is
  refused, are steps of the owner's harness before the image is published, not assumed (the fallback inside the
  decision: TagPup's fixed address). The compose test asserts the three addresses on one non-internal network, no
  `network_mode`, no `ports:`, and that the Funnel's only target is the public port. The Funnel profile and
  `TAGPUP_PUBLIC_HOST` are one switch in the generator (the profile without the name has no listener; the name without
  the profile makes the resource watch alert the phone for good). docs/CONTAINER.md says the fast close is Admin >
  Status or the CLI by `docker exec -it` (the switch file is in the home volume and survives a recreate), and that
  closing stops neither the sidecar nor its name, while `--profile` down does. The local door is out of the sidecars'
  reach because it listens on TagPup's own loopback; it still refuses every proxy header and a remote name as Host
  (`security.refusal`, `own_browser`). A fixed subnet that collides with one of the NAS's own networks fails `docker
  compose up` with Docker's own error; docs/CONTAINER.md names it (live 0: no set-up value).
- The key file (Q4) a compose secret: `sealing` refuses a key that is not a regular 32-byte file, has group or other
  bits, is writable by TagPup, or lies on a volume's device; set-up says `chown <uid>`, `chmod 0400`, and that the key
  needs a backup of its own, outside the home's (lose it and every connected account reconnects). L8 states whether
  `phone-alerts.json` (its topic is a capability) is sealed, or not and why; `security-settings.json` and the public
  address's switch file hold no secret.
- The image is built, pushed to the repository's container registry and attested on GitHub, `packages: write` only in
  that job on `main`; set-up verifies the image and the compose file with `release.py`'s flags (`--signer-workflow`,
  `--source-ref`, `--deny-self-hosted-runners`). The runbook lives in `docs/CONTAINER.md` (L9's own file);
  `docs/SERVER_SECURITY.md` links to it (W2).

## The units

Each one concern, about 2,000 added lines or fewer (1,200 until 2027-01-01); `dependsOn` names the units whose code it builds on and every
unit whose files overlap its own. `tests/owners.py`, `tests/shipped_sources.py` and the charter Scope are appended by
many: the ids are pre-assigned here, and the merge keeps both sides.

Uncuttable for B1: owner, 2027-01-01, "Merge whole": the kept arm, the walk's skip, in_bin at every served-bytes site, the doctor's check and the storage row are one rule of what the bin is; a half merged alone would serve or index what the other half keeps (its first build was 1,598 lines, most of them its scenario tests).

| Unit | What | Files (its own) | Depends on | Reviewers | Scenario |
|---|---|---|---|---|---|
| W1 | Server 2016 | `scripts/Install-TagPup.ps1`, `tests/server_installer.py` (the harness) and the three `tests/test_the_server_installer_*` files | - (#6187/#6188 are on the trunk) | Integration, security | I88 lifted |
| P1 | One ffmpeg pin | `locks/ffmpeg.json` (new), the ps1's `$Ffmpeg*`, the installer test's entries (`tests/server_installer.py:65-72`: `FFMPEG_VERSION`, `FFMPEG_ENTRIES`), `tests.yml`'s and `release.yml`'s ffmpeg steps, the equality test in `tests/test_github_tests_what_a_server_installs.py`, and a test that the BtbN build takes `-format_whitelist` and lists the six demuxers and the `file` protocol the product whitelists | W1, L6 | Integration, Media | I95 |
| J1 | One account judge | `tagpup/deploy/account.py` (new), `deploy/host.py` (its uses), `deploy/install.py:213`, `scripts/install_app.py:574`, `tests/not_elevated.py`, the tests importing the judge, `tests/test_on_linux_the_service_account.py` | W1 | Integration, security | I89 |
| W2 | A domain controller | the ps1 (gMSA, the domain role, the log-on-as-a-service right), `scripts/install_app.py` (service account), `deploy/account.py`'s Windows arm, `deploy/__init__.py` `machine` (public door refused on a DC), `docs/SERVER_SECURITY.md` ("On a domain controller", "In a container" linking docs/CONTAINER.md, the bin's share note), its tests | P1, J1, L5, L7, L7b (`deploy/host.py`, `deploy/install.py`, `deploy/account.py`) | Integration, security | I84, I86 lifted |
| L8w | The key file on Windows | `core/sealing.py` (DPAPI arm deleted), the ps1 (the key's folder and ACL), `scripts/install_app.py` (makes the key) | W2, L8 | Integration, Data, security | I96 |
| L1 | The product imports off Windows | `files/recycle_bin.py`, `files/lock_owners.py`, `services/picture_scrub.py`, `files/field_values.py`, `tests/test_on_linux_every_module_imports.py`, `tests/test_on_linux_a_photo_rewritten_keeps_its_mode.py` | - | Files | F27 |
| L2 | A move never lands on a file | `files/names.py`, `files/holding.py`, `services/convert.py`, `services/file_changes.py` (one inode, two names: finish the unlink), `tests/test_a_rename_stopped_part_way.py`, `tests/test_on_linux_a_move_never_lands_on_a_file.py`, the guard line in `tests/test_rules_have_one_owner.py`, the 4 tests that stub `os.rename` | L1 | Files, Media | F24 |
| L4 | Processes on POSIX | `core/processes.py`, `files/clip_convert.py` (its kill, :487), `files/video_frames.py` (its kill, :350), `tests/test_processes_single_owner.py`, `tests/test_on_linux_a_process_tree_ends.py` | - | Integration, Files, Media | I94 |
| L5 | The platform's one spelling | `deploy/__init__.py`, `deploy/environments.py`, `config.py`, `tests/test_ffmpeg_is_a_prerequisite.py` | - | Integration, Media | - |
| L6 | Linux locks | `tools/lock_packages.py`, `locks/linux-*.txt`, `tests/test_github_tests_what_a_server_installs.py` | - | Integration | - |
| M1 | Every mount under a root confirmed and remembered; a sync never indexes a rename stopped part way (#6707) | `core/mounts.py` (new: the mount table's one reader, moved out of `files/shares.py`; `recycle_bin._mounts_under` reads it), `files/shares.py`, `services/sync.py` (`look`, `_removable`), `store/mounts_seen.py` (new, on `store/home_file.py`), `tests/test_on_linux_a_mount_not_there.py`, `tests/test_a_rename_stopped_part_way.py` | B1 | Files, Data | F25 |
| M2 | A root on a network filesystem refused | `files/shares.folder_refusal` (the network refusal beside `bin_refusal`, asked through `roots.placeable`, `libraries.create` and `roots_location.change_location`), `services/sync.py` (`_scan`: a root or a mount under it on a network filesystem is not walked, said, not looked at), its scenario test | M1, B1 | Files, Data | F29 |
| M3 | A root's first whole sync only records its mounts | `services/sync.py`, `store/mounts_seen.py`, `tests/test_a_mount_under_a_root_not_confirmed.py` | M1 | Files, Data | F25 widened |
| S1 | The setup code | `services/accounts.py`, `store/accounts.py`, `web/accounts_routes.py`, `web/security.py`, `web/auth.py` (`Door._remote`'s one arm), `tagpup_web.py`, `core/serving.py`, `services/security_values.py` (the code's values as rows, shown not editable), the `web/signin/` page, the SPEC, contract row 118, `tests/test_the_first_admin_by_a_setup_code.py`, `tests/test_the_admin_reads_every_security_value.py`, its `_in_a_browser` test | - | Integration, Data, security | I91 |
| L7 | The host in a container | `deploy/host.py`, `deploy/install.py` (lock names), `tests/test_on_linux_the_host_in_a_container.py` | J1, L4, L5, L6, S1, M1 (`core/mounts.py`) | Integration, Data, security | I90 |
| L7b | The release checked at every start, in a container | `deploy/host.py`, `deploy/install.py` (the zip and bundle kept, pruned), `deploy/release.py` (the gh flags moved to a host file), `deploy/updater.py` (:318 keeps the download), a new host file for the verify, the image's environment for its lock, their tests | L7 | Integration, Data, security | I90 (extended) |
| L8 | Sealing by a key file | `core/dpapi.py` -> `core/sealing.py` (the key-file arm; Windows stays DPAPI until L8w), `connected_accounts.py`, `sources/icloud_link.py`, the providers file's reader and writer, `tests/test_a_gathering_fetches_a_shared_album_by_its_link.py`, `tests/test_on_linux_a_sealed_value.py` | - | Integration, Data, security | I92 |
| B1 | The TagPup bin, off Windows | `files/recycle_bin.py` (the kept arm), `files/images.py` (the skip), `core/paths.py` (`in_bin`), `services/photos.py` (`in_bin` at every `being_deleted` site), `services/storage.py` (the kept row, one per disk; its note), `jobs/recurring.py`, `runtime.py` (`watched_disks`; the `SETTING_GROUPS` row), `core/validation.py` (two settings), `store/checks.py` (a Check in `RULES`), the Folders tab's lister, `tests/test_a_deleted_photo_is_kept_for_its_days.py`, `tests/test_a_kept_folder_is_never_a_row.py`, `tests/test_the_admin_sees_what_tagpup_keeps_on_disk.py`, `tests/test_doctor.py` | L1, L2 | Files, Data, Media, Integration, security | F22, F23, D32 |
| L10 | The watcher on inotify | `jobs/watching.py`, `tests/test_on_linux_the_watcher.py` | B1, M1 | Files | F26 |
| B2 | One path for every delete | `files/recycle_bin.py` (the Windows Bin removed), `files/shares.py` (drive kind and `nearest_existing` moved in), `services/selection.py`, `store/selection_folders.py`, `services/bulk_edit.py`, `services/file_only.py`, `services/photos.py`, `services/libraries.py`, `services/storage.py` (the `recycle` row, `UNDER_ONEDRIVE`), `runtime.py` and `jobs/resource_watch.py` (the `DOWNLOADS` disk and its warning), `web/tagpup_routes.py`, `config.py`, `store/journal.py`, the pages' words, `web/activity/storage.js`, the SPEC's storage answer, the delete tests, `tests/test_a_disk_running_low_warns_the_admin.py`, `tests/test_the_admin_sees_what_tagpup_keeps_on_disk.py`, `tests/test_the_admin_sees_the_storage_section_in_a_browser.py`, `tests/test_a_delete_in_a_browser.py` | B1, L5, M1, M2 | Files, Data, Media, Integration, security | F22 lifted |
| B3 | The bin on the Settings page: its settings, what it holds, emptying it | the Settings page's module (`web/workbench/settings.js` and a module of its own beside it), the service beside the delete in `services/photos.py` ("this library's kept folders", list and empty), the two routes (`GET /api/deleted`, `POST /api/deleted/empty`, ADMIN; the SPEC), its scenario test, its `_in_a_browser` test | B2 | Files, Data, Integration, security | F28 |
| L9d | The doors in a container's own network | `core/serving.py` (the fixed addresses beside `in_a_container()`), `web/app.py` (`bind_all`: in a container the remote and public doors on their addresses, the local door on loopback), `web/security.py` (one predicate: a door's own proxy), `web/auth.py` (`client_address`, `Door`, `_count`), `web/share_routes.py` (its socket-address fallback through the one rule), `tests/test_local_server_socket.py`, `tests/test_the_remote_door.py` | L7 | Integration, security | I137 |
| L9 | The image and its compose file | `deploy/container/` (the image's definition, the compose file and its generator, the sidecar's serve files, sample `machine.json` and `machine_roots.json`), the image's workflow, `docs/CONTAINER.md`, `tests/test_the_container_is_defined_safely.py` | L7, L7b, L8, P1, M1, L9d | Integration, Media, security | I93 |
| L11 | GitHub's proof | `.github/workflows/tests.yml`, `release.yml`, `tools/run_tests.py`, `tests/test_a_release_is_built_from_a_commit.py` (its tier tests and the smoke's place), `deploy/container/Dockerfile` (the fetch stage's named context `release`), `tests/test_the_test_map.py` (the Linux skip held to the file name) | L9, P1 | Integration | - |

The chains: Windows W1 -> P1 -> W2 (after L7 and L7b, whose host files it shares) -> L8w; Linux {J1 after W1, L4, L5, L6, S1, M1} -> L7 -> L7b -> L9d -> L9 -> L11; the bin
L1 -> L2 -> B1 -> M1 -> M2 -> B2 -> B3, L10 and M3 after M1. L1, L4, L5, L6, L8, M1 and S1 start at once; the Linux chain waits on
W1 (J1, P1) but never on W2. Contract rows (`docs/domains/integration-contracts.md`): 75 and 105 (the image as a drop writer, the judge's new name), 15, 19,
98; new rows 118 for S1 (Integration -> Data: the accounts file), 119 and 120 for B1, 121 for M1 (Files sync -> Files shares and Data's mounts file), and contract 3
gains its one named exception (the bin's expiry removes files beside photos).

Later, not in this stage: under the Windows server install no door answers without a session (Q3, the next stage's
first unit; until then docs/SERVER_SECURITY.md says the local door trusts loopback); a plain systemd service (no
instance); a pre-move check (a one-off: rows under no root, modified times kept by the copy) at a Linux cut-over.

## How it fails, across the units

- Interrupted part-way: an installer re-run makes nothing twice and refuses a changed home (as `Read-Home` does); a
  conversion killed with the server leaves no ffmpeg running (L4) and its temp is settled at the next start; a kill
  between L2's link and unlink leaves two names of one inode, settled by `_settle_renames` as one file, the unlink
  finished (L2); a delete killed after its rename is settled by a look, "gone, its rows go" (B1).
- Two at once: two renames to one name, one wins and the other is refused (L2); two deletes of one name on one day
  take `_free_name` under `exclusively` (B1); two claims of one setup code make one admin (S1).
- A read that fails: a `/proc` read that fails returns None, never "nothing runs" (L4); a mount under a root that is
  not there, or remembered and missing from the mount table, is "not confirmed" and the sync removes nothing (M1); a root whose mounts the home has never recorded: its
  first applied whole sync removes nothing, records and says so; the next sync removes what is gone (M3); a root that does not answer is skipped by the
  bin's expiry (B1).
- The real data's shape: Windows-made libraries carry NOCASE indexes; on Linux the comparison is BINARY and the NOCASE
  index goes unused (Q6); 301 rows under no root name nothing on Linux and their deletes ask "delete for good?";
  9 nested root pairs hold kept folders inside another library's root.
- An update while working: a hand-over on Linux ends the old server's process group, indexer included, within the
  deadline (L4, L7); an older TagPup after a rollback walking a kept folder is caught by the doctor (B1).
- What the owner sees: every refusal is a sentence naming the fix (started as root, a home on a network filesystem,
  ffmpeg missing, a lock missing for the platform, a mount not there, a delete the bin will not keep).
- Two at once, in the container: a tailnet device's connection to any port of a sidecar's tailnet address reaches no
  TagPup door but the one serve names; a peer on the compose network or the Docker host that is not a door's own
  sidecar is refused at the remote and public doors, and its X-Forwarded-For is never read (L9d, L9).

## How it is proven

Sessions never run on the server and cannot run WSL2.

**GitHub** (free on the public repository; owner, Q8: "The Linux test job should only be for specic Linux only things,
not common code."): L11 adds `linux` to `tests.yml`'s tiers (owner, 2027-01-01, Q-A: "Accept both recommendations"): an `ubuntu-latest`
job, run each night and started by hand, never on a push (tests.yml has no push trigger), that runs only
`tests/test_on_linux_*.py` (`unittest discover -p "test_on_linux_*.py"`), each `skipUnless` Linux; `test_the_test_map`
holds the name to the skip. The stage end starts it by hand on the merged trunk (`gh workflow run tests.yml --ref main
-f tier=linux`) and waits on that one short run; a feature's release starts only once the whole local suite and that
Linux run are green on the same sha (DECISIONS 2027-01-01, a Linux-only exception to 2026-12-31's "no GitHub run of the
suite gates a release"). A `test_on_linux_*` file is never in a stage end's local pick: on Windows it skips. No list to keep and no common test: the release, install, host and processes tests stay on
`windows-latest`. The Linux files: every module imports (L1), a rewritten photo keeps its mode (L1), link and unlink,
EPERM and EXDEV (L2), process groups (L4), the POSIX judge (J1), the host's environment and volume refusals (L7), the
key file's refusals (L8), mounts (M1), inotify (L10), the kept folder's mode (B1). A test proving `ffmpeg -encoders`
lists `h264_nvenc` and `libx264`, `-hwaccels` lists `cuda`, and ffprobe is in the archive runs on both platforms (P1).

A container smoke in `release.yml` (L11), in a read-only job of its own between the attest step and the release's
creation, so a failed smoke publishes nothing (owner, 2027-01-01, Q-B: "Accept both recommendations") and the rule
that the one job that may write runs no code of the commit still holds: release.yml's publish job is split into attest,
then `smoke` (no write permission, no token passed into docker), then the release, which `needs: smoke` (owner,
2027-01-01, L11's Q3: "Split: own read-only job"). The image is built on the runner from the run's own zip by a named
build context (`docker build --build-context release=dist`), which the Dockerfile's fetch stage takes in place of its
download; with no such context the published image still downloads by tag and checksum (owner, 2027-01-01, L11's Q1:
"Named build context"). It runs in a network of its own shaped as compose's (`docker network create` with serving's
subnet; TagPup at `serving.CONTAINER_ADDRESS`, compose's locked flags, user 568:568, empty named volumes, no `-p`, the
key file bind-mounted from `/dev/shm`) with a probe container at `serving.TAILNET_SIDECAR` running the image's own
Python, no Tailscale (owner, 2027-01-01, L11's Q2: "Own network + probe", replacing Q-B's "default bridge, no
sidecar", which L9d's doors make unreachable: the remote door binds only TagPup's fixed address and answers only the
sidecar's). In order: by `docker exec` in TagPup, the local door's `/api/server` on its loopback gives the version and a
request with the tailnet name as Host is refused there; from the probe, before the first admin the remote door answers
503; the log holds one setup-code line and `first-admin` with it succeeds once; then the remote door with a remote Host
gives 401 without a session, and `first-admin` again gives 404; from the runner, the remote door answers 403 and the
local door's port is closed; the pid in `host/server.json` is killed and the host restarts it; one installed file
changed is refused (L7b).

**The owner's harness, in WSL2** (Ubuntu 24.04, `[boot] systemd=true` in `/etc/wsl.conf`; a home on ext4, never
`/mnt/c`; never a live library): after L1, L6 and each Linux unit, at the stage's trunk sha:

```
git clone https://github.com/<repo> tagpup && cd tagpup && git checkout <sha>
uv python install 3.11.9 && uv venv --python 3.11.9 .venv
uv pip sync --python .venv/bin/python --require-hashes --index-strategy unsafe-best-match locks/linux-cpu.txt locks/linux-test.txt
.venv/bin/python -m unittest discover -s tests -t . -p "test_on_linux_*.py"
```

and after L9, the image run as a server with its sidecar, with Docker Engine in WSL2 (the runtime a NAS appliance's
apps use; volumes under `~/tagpup-proof`, photo roots a copied folder of a few photos and one clip, a tailnet auth key
of their own):

```
docker compose -f deploy/container/compose.yaml up -d          # pulls by digest; first start installs the baked release
docker compose -f deploy/container/compose.yaml ps; docker inspect --format '{{.Config.User}} {{.HostConfig.ReadonlyRootfs}}' tagpup
docker compose -f deploy/container/compose.yaml logs tagpup | grep -c 'setup code'   # 1
docker exec tagpup /opt/tagpup/tools/python/bin/python -c "import urllib.request,json;print(json.load(urllib.request.urlopen('http://127.0.0.1:<local door>/api/server'))['version'])"
curl -s -o /dev/null -w '%{http_code}\n' https://<the sidecar's tailnet name>/api/server   # 503 before the first admin; 401 (no session) after the claim
docker exec tagpup sh -c 'kill -9 $(cat <home>/host/server.json | python3 -c "import json,sys;print(json.load(sys.stdin)[\"pid\"])")'; sleep 20; docker compose -f deploy/container/compose.yaml ps
gh attestation verify oci://<the image>@<digest> --repo <repo>
```

L9's docs/CONTAINER.md carries the exact lines. They report back each command's last lines (the unittest summary, the
container's state, its user and read-only flag, the setup-code count, the version, the 401, the restart, the
attestation's verdict). WSL2 proves the steps, not the boundary: any Windows user is root there.

**Only the server can show** (the runbook's step 6, for the owner): on Windows Server 2016, which TLS the inbox
PowerShell offers, that uv, gh, Python 3.11.9, ffmpeg and WinSW run on that build, that `gh attestation verify`
reaches its trust root; on a domain controller, that the service starts (the right to log on as a service) and the
computer's domain role; on the Linux server, that its app runtime honours the compose file's user, read-only root,
dropped capabilities, init and stop grace period, that the sidecar's tailnet HTTPS certificate is issued, that the
photo roots' mounts keep their modified times, and that a photo rewritten on a dataset with NFSv4 ACLs (ACL mode
Passthrough, as Immich's NAS guide sets) keeps its group and mode. The harness adds one step: a request through serve
(and through Funnel, if turned on) is recorded with the client's real address.

## Owner's answers (2026-12-30 and 2027-01-01, verbatim)

- Container: "Id want an appcontainer".
- Q1 (the image is the tools folder and the in-app updater takes each release, or a new image per release): "Yes"
  (the tools image).
- Q2 (a domain controller's service account: a gMSA the owner makes once, the installer reads the domain role, refuses
  the virtual account on a DC and a gMSA with admin groups or extra rights): "A". W2: exact SID equality with the
  service XML's SID; `-NoService` refused on a DC; `token_facts` returns groups and privileges; the judge refuses
  Domain/Enterprise/Schema Admins, Account/Server/Print/Backup Operators, Domain Controllers, DnsAdmins and any
  privilege but SeChangeNotifyPrivilege; the installer refuses a gMSA with an SPN, delegation or extra groups, says
  the policy step for the log-on right, and the set-up guide gives the two commands (the KDS root key included). The
  domain role is injected as facts in tests (GitHub has no domain).
- Q3 (no door answers without a session under the Windows host): "A" (the next stage).
- Q4 (sealed tokens): "Agree with key file on both". The key outside the home and its backups, made by the installer
  on a server (`install_app.py`; the ps1 sets its folder's ACL under `<Tools>`: Administrators and SYSTEM full, the
  service read, no Users) and by TagPup only on the desktop; `sealing` refuses a key that is a reparse point, not
  32 bytes, has an entry for any other account, or is writable by the service; values tagged by version, a random
  96-bit nonce, the purpose and the row's identity as associated data, so a sealed value copied to another row does
  not open; a DPAPI blob is never fed to AES. The 3 live connected accounts reconnect once (no conversion); with no key,
  connecting refuses and says why. The key lands in whole-machine backups beside the home's: accepted, said in
  docs/SERVER_SECURITY.md.
- Q5 (delete): "We should do a but set a max size limit and date expirstion, so sort of act like the windows recycle
  bin for just tagpup. You should be able to reuse all existing mechanics into recycle bin today, including the
  fallback if out of space"; defaults: "Yes"; "And note, that includes removing the windows recycle bin. One path for
  all recycling".
- Q6 (case), revised: "Ok, we can leave the case sensitive part in there, seems like that is just not worth the custom
  work." No case work: roots may be case-sensitive, Linux compares BINARY, no migration. A library that gains two rows
  differing only in case on Linux cannot go back to Windows (0 such rows of 72,651 today).
- Q7 (ffmpeg): "A" (one pinned SHA-256-checked BtbN build everywhere: the image, the Windows installer, release.yml,
  tests.yml). The desktop install still finds ffmpeg on PATH or winget. BtbN keeps month-end autobuilds about two
  years and daily ones about 14 days: P1 pins a month-end build and mirrors the two pinned archives as assets of a
  TagPup release, the readers fetching the mirror and still checking each SHA-256; `locks/ffmpeg.json` carries a
  renew-by date that a test holds. jellyfin-ffmpeg (Immich's choice) is the alternative, not adopted (comparison with
  open-source photo apps, 2026-12-30).
- Q8 (GitHub's Linux job): "The Linux test job should only be for specic Linux only things, not common code."
- Q9 (rows under no root): "Set the roots for all but photo_index to just leave the one folder for now" (set 2026-12-30).
- Q10 (the stage): "A".
- Q11 (the first admin in a container): "B" (a one-time setup code in the container's log; the owner was told that for
  that hour anyone who can reach the door and read the log could claim it).
- Q12 (TLS in front): "A" (a Tailscale sidecar, nothing published on the LAN).
- Q13 (the container's account): "A" (TagPup's own user in a photos group the owner makes once; root never). A
  rewritten photo keeps its group and mode; its owner becomes TagPup's uid (keeping another owner needs a capability
  the container drops).
- Q14 (the public door on a domain controller): "A" (only the tailnet door; `TAGPUP_PUBLIC_HOST` refused by the domain
  role).
- Hold: "Ok, don't start implementing the Linux support until I ok".
- Go (2027-01-01, relayed by the main session): "start the Linux/windows install work next"; "If there is any further
  planning or questions, we can get them out now but then start".
- Q5, as approved (told "You see what's in it and empty it from TagPup"): B3 lists what the bin holds and empties it,
  each file for good, with its confirm.
- Q-A (2027-01-01; the Linux job: `tier: linux` in tests.yml, nightly and started by hand at the stage end, which waits
  on that one run; a feature's release also waits on it) and Q-B (a failed container smoke in release.yml publishes
  nothing): "Accept both recommendations, then start the build".
- L6 (2027-01-01, its merge refused for 3,161 lines of generated locks): tool-generated files are not counted (c354e6318).
- B1 (2027-01-01, 1,598 lines): "Merge whole (Recommended)". No release between B1 and B2 is fine (a release waits on L11).
- M1's B-1 (2027-01-01, a dataset in no mount table reads as emptied): "Remember the mounts". M1's B-11 (an unconfirmed mount makes the sync not in step, retried in an hour): "Yes, like a share".
- #6769 (2027-01-01, the first whole sync on Linux): "First sync only records (Recommended)". The container's
  Python packages (2027-01-01, L7b): "The image owns them (Recommended)"; the same exposure on Windows: "Container
  now, Windows later (Recommended)".
- L9's B-7/B-11 (2027-01-01, how a tailnet device is kept off the container's local door; (a) its own network, (b) a
  secret on the local door, (c) kernel tun with NET_ADMIN, (d) the doors on 127.0.0.2): "a".
- L9's size (2027-01-01, about 1,300 lines with the fix; Uncuttable or the test file cut): "mark it uncuttable".

Taken by the rules in the planning run, for the owner to see before go: the cap is judged per kept folder (a library
setting; no library reads another's roots); a delete of a file under no root asks "delete for good?"; the 2 GB clip
rule goes (it existed only because of the copy); Convert's original stays removed for good; on Windows the kept folder
is hidden; Funnel is a second, opt-in sidecar.

Taken by the rules 2027-01-01, told to the owner with Q-A and Q-B and not objected to: the bin's list shows each file's
name, size, the day it was deleted and the day it goes, no pictures; the list and Empty are on the library's Settings
page, admin only, and emptying is not in History; the storage view has one read-only row for the bin; "Copies waiting
to be recycled" and the Downloads disk-low warning go with B2.

Taken by the rules in the re-plan, 2027-01-01: a nested root's kept folder is neither counted nor expired by the outer library (the rule above; B1's B-9 fixed to it: a mount point at or under another library's root is not this library's top). The remembered mounts live in the home, not the library (a mount is the machine's; `machine_roots.json` refuses a key it does not know); only an applied sync writes them; none is forgotten automatically (an unmounted mount point with a stray file looks like a plain folder), and a dataset folded back into its parent as a plain folder has no forget action (live: 0). A root on a network filesystem is refused where a root is added and not walked by the sync, on Linux only (M2, the main session's cut of M1's B-2). #6707 (a sync between a Linux kill mid-rename and the settle) is M1's: `sync.look` holds back every name of an unfinished rename, old, new and temporary. B-28 (a root placed at a mount that already holds another library's kept folder): the Roots dialog says nothing of it now (live: 0, no Linux library); B3's list shows each library's kept files; raised again once a Linux library has two libraries at one mount. #6670 (the key on a mount of its own) is read as the plan's "the key file a compose secret" (L8w). A browser test that times out under load is fixed outside this plan (BT1).

## References

- uv's platforms (Windows 10 / Server 2016 minimum; Linux binaries manylinux 2.17): https://docs.astral.sh/uv/reference/policies/platforms/
- .NET Framework 4.6.2 in-box on Server 2016: https://learn.microsoft.com/en-us/dotnet/framework/migration-guide/versions-and-dependencies
- Service accounts (a virtual account reaches the network as the computer account): https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/understand-service-accounts
- WSL2 systemd (0.67.6 or newer; `[boot] systemd=true`): https://learn.microsoft.com/en-us/windows/wsl/systemd
- BtbN FFmpeg builds (`checksums.sha256` per release; month-end autobuilds kept): https://github.com/BtbN/FFmpeg-Builds/releases
