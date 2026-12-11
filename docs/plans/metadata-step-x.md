# Metadata step X: ExifTool leaves the product; it is the tests' oracle alone, and no setting asks for it
Status: BUILT 2026-12-07: X1 (3f3bdb48), X2 (1b8f6ec4), X3 (89f5e78d), X4 (1d79b079), X5 (cac143ea, 0b80d79d, 313ac1b9), and the fixes after it (33c1c117)
Live count (2026-12-07, read-only through `db.readonly_uri`, the first bytes of every row's file read once, counts only):
five libraries, 67,105 rows (photo_index 60,390, youth-orchestra 1,935, ridge-track 2,187, harbour_parkrun 1,309, dance_school 1,284).
By their first bytes: JPEG 63,943, clip (MOV/MP4/M4V) 3,094, PNG 26, TIFF 17 (BigTIFF 0), WebP 0, empty, zero-filled or
of no format 0, file gone 25 (photo_index 1 clip, dance_school 24 JPEGs). By extension: .jpg 63,948, .jpeg 19, .mp4 1,919,
.mov 1,173, .m4v 3, .png 26, .tif 17, .webp 0. **Rows whose read reaches an ExifTool arm today: 0.** Stored setting
`paths.exiftool`: empty in 5 of 5. Captions holding a line break: 5 (photo_index), with a `$` or `@` beside it: 0.
Domains: Files (the library's read and write, the oracle, the tests' stand-in), integration (the settings, the CLI, the
entry points, the test runner's replay); Media, Data and People review only where a cut's test list touches theirs.
Integration reviews the seams. Parent: docs/plans/own-metadata-library.md, stage X and decision D5 (section 7).

## 0. The sweep (trunk 40567d66, 2026-12-07)

**What still runs ExifTool in the product.** `ExifToolSession` is constructed at two places, both in
`tagpup/files/field_values.py`: `_new_session` (:205-209), started by `Fields._session` for (a) `_exiftool_read`
(:285-357), the read of a file whose first bytes are none of JPEG, PNG, TIFF or clip (`_own_row` answering None: a WebP,
a BigTIFF, an empty, zero-filled or mis-named file; live 0), reached by an index, a refresh, a page's look or a write's
read-back of such a file; (b) `Fields.ready_to_write` (:439-452), a change holding a file of no format the library
tells (by name: a WebP; live 0), reached by any journaled write, settle or undo of one; (c) `Fields.write(by_exiftool=True)`
-> `_oracle_written` (:664-690), reached only by `metadata_check` (the CLI's `metadata-check`) and the tests. And
`Oracle.__enter__` (:637-640), reached only by `metadata_check` and the tests. No user action of the apps starts
ExifTool on the live libraries today; the owner reaches it only through `TagPup CLI.cmd metadata-check` or by adding a
WebP or a BigTIFF to a folder.

**Imports of ExifTool's modules, by file** (`exiftool_session` or `pyexiftool`): `tagpup/files/field_values.py` (the
session, `ExifToolNotRunning`, `StaysDead`, `scratch_of`, `ScratchInTheWay`), `tagpup/services/file_changes.py`
(`scratch_of`, `scratch_in_the_way`, `written_lately`: the scratch rules, no process), `tagpup/files/bake.py`
(`DEFAULT_COMMON_ARGS` for `READ_ARGS`, which only `tests/baked_files.py` reads; `NAMESPACE_CONFIG`/`config_path`, the
ExifTool config of TagPup's namespace, read only by the session's starts), `tagpup/files/clip_convert.py` and
`tagpup/files/video_frames.py` (`unnamed`, which takes paths out of ffmpeg's words), `tagpup_cli.py` (`metadata_check`,
`segment_census`), `scripts/census_segments.py` (`segment_census`). Mentions of the word across `tagpup/`: 689 in 59
files, most of them comments naming a field as ExifTool answers it (kept: the oracle's names are the rows' names).

**The `exiftool_path` thread** (49 uses in 15 product files): `config.exiftool_path` / `default_exiftool` (config.py
:95-113), `runtime.exiftool` (:358-361) and `runtime.fields` (:364-367), `services/settings.Settings.exiftool` (:278-281),
`web/state.exiftool` (:38-42), `settings_routes` `exiftool_found` (:36), `face_people.Writer(exiftool_path)` (:141),
`tags_from_faces.apply(.., exiftool_path)` (:81), `convert.start(library, exiftool_path, ..)` (:263),
`file_changes.settle_once` / `_settle_on_a_thread` / `_settle_in_turn` (:1834-1908) and :1613, `tagpup_cli.get_exiftool_path`
(:184) and its two callers (:1356, :1580), `metadata_check.check(library, exiftool_path)`. In tests: `field_values.opened(`,
`exiftool_fields.opened(` or `runtime.fields(` at about 400 sites in 92 files; an `EXIFTOOL` constant or skip guard in
52 files (many of them need no ExifTool at all: they hand `opened` a path).

**Settings, routes, pages, docs.** The setting `paths.exiftool` and the group `exiftool` (core/validation.py :292-300,
:362-366), the caption rule `LINE_BREAK_AND_MARK` (:113-117, :196-198; its reason is ExifTool's C string, and ExifTool
writes nothing of the app's since P1 cut 2b), `web/common/settings-dialog.js` :5, :158-159, the Tuner menu's title
(web/faces/index.html :75), the MCP tool's words (mcp/server.py :155). Docs naming it: SPEC_TAGPUP_CLI (9), SPEC_TAGTUNER
(5), SPEC_TAGPUP_GUI (8), INVARIANTS (:20, :44, :52), ARCHITECTURE (12), README (6), DEVELOPMENT (15), the Files (10),
Media (5), integration (2) and worker (1) charters, CLAUDE.md (3). The installer, the launcher and the doctor: 0.

**The tests' ExifTool.** (1) **The oracle**: `ExifToolSession(` at 132 matches in 59 test files (constructed directly, to
read back what a write left (an independent read) or to write a file as another program would (a fixture), or named
in a guard); `Oracle.whole`
and `by_exiftool` in the conformance suite (`test_a_photos_fields_read_and_written.py`, scenario F12), which also reads
`metadata_check`'s comparison (`SET_ASIDE`, `KNOWN`, `OPERATIONS`, `written`, `outside`, `_tags_differing`, `READ`,
`SAID`, `METADATA`, `_preserved`: 29 uses). Answered by the replay (`tests/exiftool_replay.py`, hooked at
`exiftool_session.REPLAY`), real under `--real-exiftool`. (2) **The stand-in** `tests/fake_exiftool.py` (211 lines,
25 users): a table of fields patched in at `exiftool_session.ExifToolSession`, with `field_values._own_row` patched to
answer None so that EVERY file, a JPEG too, falls to `_exiftool_read`, and every write is turned into the oracle's
(`Fields.write` -> `by_exiftool=True`, `_patched` off). It works only because the product still has ExifTool's arms.
Beside it, ad-hoc session stand-ins in test_sync (5 sites), test_scenario_two_libraries_share_a_folder,
test_one_photo_whatever_its_spelling (2), test_metadata_extraction (3), test_a_share_asleep (3),
test_partial_writes_leave_rows_unread (4), test_no_writes_to_damaged_photos, and test_bulk_edits_stalled_exiftool
(the F3 file, 631 lines: a stalled or unstartable ExifTool). (3) **Tests that force ExifTool's read** (`_own_row`
patched to None): test_an_index_reads_a_bake :976, test_a_library_read_by_grouped_names :107, the conformance suite
:834, test_a_png_or_tiff_read_by_the_library :157, :167. (4) **Tests patching the start to raise** (`_new_session` or
`ExifToolSession`): 17 sites in 11 files, either asserting none starts or that a change is refused when none can
(test_a_long_change_cut_off_is_settled_in_chunks :515, :664, test_tag_a_photo_read_it_back_and_undo :250, :272, the F3
file's four). (5) **Tests of ExifTool's own behaviour**, in
`exiftool_replay.STAYS_REAL`: test_exiftool_session (208), test_exiftool_encoding (187), test_exiftool_says_why (147),
test_minor_errors_in_a_journaled_write (230), test_bulk_edits_stalled_exiftool, test_the_two_writers_compared_on_copies
(519), test_a_tag_added_touches_its_file_no_more_than_it_must, test_exiftool_answers_kept_for_tests, test_photo_identity.

Open lows this plan touches: #3654 (`metadata_check`'s KNOWN list; moves with it at X3: decide or fix there), #3637
(`_extension_kept` "leaves to ExifTool": the code joins the extension itself now; verify stale at X2's brief).

## 1. Mechanisms: the ONE place each lives

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
|---|---|---|---|
| Read a file's fields | `field_values.Fields` (`read`, `read_one`, `whole`, `read_back`) over `_own_row`; a file of no format the library reads is `Unreadable(NOT_A_PHOTO_READ)`, a lasting failure (stamped; its row keeps its fields: stage R) | Files | existing; ExifTool's arm deleted (X2) |
| Refuse a change before its record | `file_changes.write_fields`' own refusals; `ready_to_write` deleted, nothing to start | Files | deletion (X2) |
| A share that stops answering | the library's bound (`in_place._read_bounded` -> `Away` -> `NotAnswered`; `shares.bounded`); `Fields.together()` keeps `_away` alone | Files | existing; `StaysDead` and ExifTool's deadline leave the product (X2) |
| The scratch file of a rewrite (`<photo>_exiftool_tmp`, kept so an older version's is recognised) | `in_place` (`SCRATCH_SUFFIX`, `scratch_of`, `ScratchInTheWay`, `scratch_in_the_way`, `written_lately`, the two sentences), read by `file_changes.removed_scratch` and the watcher | Files | moved from `exiftool_session` (X2) |
| A child's words with its paths taken out | `tagpup.core.processes.unnamed` (ffmpeg's, for `clip_convert` and `video_frames`) | integration (processes) | moved from `exiftool_session` (X2) |
| A child ends with this process | `tagpup.core.processes.end_with_this_process`, its one caller the oracle's session | integration | existing, unchanged |
| A library's settings | `services/settings` / `core/validation`: no `exiftool` group, no `paths.exiftool`; a stored row of it left unread (no migration) | Data (settings as stored), integration (dialog) | deletion (X4) |
| Open the library for an operation | `field_values.opened()` and `runtime.fields(library)`, no argument | Files | changed (X4) |
| The tests' stand-in for a file's fields | `tests/files_table.py` `Files`, patched in at the library's own seams (`field_values._own_row` for reads, `field_values._rewritten` for writes, `_patched` off): no ExifTool name | Files | replaces `tests/fake_exiftool.py` (X1) |
| ExifTool's process (drain, deadline, kill, the file-name charset) | `tests/oracle.py` (the session, moved whole from `tagpup/files/exiftool_session.py` but for the scratch rules and `unnamed`) | Files | moved (X5) |
| The oracle's whole read; its write | `tests/oracle.py` `whole(paths)` (`WHOLE_READ`, `READER_READ`; a row without `ExifTool:Validate` raises) and `written(path, values, new_path)` (ExifTool `-o` into a new file, nothing moved, no picture check: its caller compares) | Files | moved from `field_values` (`Oracle`, `_oracle_written`) (X5) |
| The oracle's comparison of two files' tags | `tests/oracle.py` (`SET_ASIDE`, `KNOWN`, `MADE`, `outside`, `tags_differing`, `OPERATIONS`) | Files | moved from `metadata_check` (X5; X3 leaves them where the suite reads them) |
| ExifTool's config of TagPup's namespace | `tests/oracle.py` (`NAMESPACE_CONFIG`, `config_path`) | Files | moved from `bake.py` (X5); the bake's read arguments (`READ_ARGS`) deleted at X2 |
| Finding the machine's ExifTool | `tests/oracle.py` `installed()` (from X4 until X5 `exiftool_session.installed()`; `tests/own_home.installed_exiftool` reads it) | Files | moved from `config.py` (X4 to `exiftool_session`, X5 with it) |
| Record and replay of ExifTool's answers | `tests/exiftool_replay.py`, hooked at `tests/oracle.REPLAY` | integration (apps) | existing, re-pointed (X5) |
| The check of the library's write against ExifTool's on sandbox copies | `tools/metadata_check.py`, a program (`__main__`), reading a library read-only, writing only its sandbox; the CLI's `metadata-check` dropped | integration, Files for its comparison | moved from `tagpup/services/metadata_check.py` (X3) |
| Nothing in the product reaches ExifTool | guard in `tests/test_rules_have_one_owner.py`: nothing under `tagpup/`, `tagpup_cli.py`, `tagpup_web.py`, `scripts/` imports `exiftool` or `tests.oracle`; only `tests/oracle.py` constructs an `ExifToolSession` | integration | new (X5), replacing the "constructed outside field_values" rule |

**Where each moved thing lives, and why.** The session, the oracle's read and write, and the comparison go to
**`tests/`, not `tools/`** (amending D5's "to `tools/`"): their callers are 59 test files, the conformance suite and the
replay (already in `tests/`), against one program; `tools/` holds programs, and a library module there would need
`sys.path` inserted in each of 60 test files. **`metadata_check` goes to `tools/`**: it is a program the owner or a
developer runs by hand, never a merge gate (DECISIONS 2026-11-26, A GATE IS A TEST CORPUS), and `tools/run_tests.py`
already imports from `tests/`. **The scratch rules stay in the product**, in `in_place` (the rewrite's owner), because
the library's own rewrite still makes `<photo>_exiftool_tmp` and the rules settle one an older version left.
**pyexiftool stays in `requirements.txt`** with a comment "the tests' oracle only (tests/oracle.py); nothing under
tagpup/ imports it", as playwright and py-spy are marked: one requirements file, the guard is the import rule (amends
D5's "a development requirements file": a second file would be a concept for one line). `paths.exiftool_spelling`
stays: it is the SourceFile spelling every stored `raw_metadata` holds, not a use of ExifTool.

## 2. Steady state and one-offs

Steady-state writer: none new. A photo or clip added or changed afterwards is read by `Fields` through the library's
own reader in the one open of its read, or refused with one sentence (`NOT_A_PHOTO_READ`, `NOT_A_CLIP_NAMED`,
`OldFormat`), and written by `file_changes.write_fields` through the library's patch or rewrite, or refused before a
byte. No command is run.

One-offs: **none**. The stored `paths.exiftool` row (5 of 5, all empty) is left in each library, unread, so an older
installed copy still opens it; the next migration that rebuilds `settings` for its own reason drops it. No migration,
no stamp, no backfill.

## 3. Cuts (each one merge, one concern, within about 1,200 added lines, the trunk whole after each)

Order: **X1 and X3 in parallel**; X2 after X1; X4 after X2 and X3; X5 last. X1 and X2 touch `test_bulk_edits*`,
X4 and X5 touch most test files: they are never run beside each other.

**X1. The tests' stand-in reads and writes at the library's seams** (Files; tests only; about 650 added).
`tests/fake_exiftool.py` becomes `tests/files_table.py` (`git mv`, then edited): `standing_in(testcase)` patches
`field_values._own_row` (a held path answers the table's row, `{"SourceFile": paths.exiftool_spelling(path), grouped
key: value}`, as `_own_row` answers; an `unreadable` key raises `Unreadable(NOT_A_PHOTO_READ)`), `field_values._rewritten`
(the table's write: `ScratchInTheWay` when the scratch is there, `on_write`, `fails`, the table updated, the real photo
copied to its scratch, `scratch_written()`, the real `_landed`), and `field_values._patched` (False). Hooks kept (`on_read`,
`on_write`, `unreadable`, `fails`, `reads`, `writes_of`); new `stalls_from(n)`: the n-th read or write and every later
one of the call raise `NotAnswered`, as the library's bound does. Gone: the ExifToolSession patch, `_the_oracles_write`,
`_check_passes_by`'s session counting, `starts`, `sessions`, `read_calls` (each assert of them rewritten or deleted, by
line in the brief). Its 25 users re-pointed; the ad-hoc session stand-ins of test_sync, test_scenario_two_libraries,
test_one_photo_whatever_its_spelling, test_partial_writes_leave_rows_unread and test_no_writes_to_damaged_photos
re-expressed on the table (test_sync's session patch is dead since stage M: dropped). test_bulk_edits_stalled_exiftool
becomes `test_a_bulk_edit_whose_share_stops_answering.py` (F3 kept: a stall is the share's, through `stalls_from`; its
scratch scenarios kept as they are); its four "ExifTool will not start" tests patch `field_values._new_session` directly
and stay until X2 deletes the arm with them. `tests/owners.py` (F3's words: "a share that stops answering part-way"),
`tests/tiers.py`, `exiftool_replay.STAYS_REAL` in the same commit. Product: unchanged.
Removes: 1 module's ExifTool patching, 6 ad-hoc stand-ins, the coupling of every write test to ExifTool's arms.
**As built (X1, 2026-12-07).** As planned, with four differences. (a) test_sync's session patch was not dead:
its files are bytes of no format, so relink's read by field reached ExifTool's arm; it is re-expressed on the table
(`Reads.field_read` answers from the test's truth; "no session" became "no file read by field"). The session stand-ins
of test_scenario_two_libraries_share_a_folder (real JPEGs) and test_no_writes_to_damaged_photos (a missing path, refused
by the own reader first) were never reached: dropped, the latter's claim now read through the table. (b)
test_partial_writes_leave_rows_unread's four sites are the oracle seeding real files, not a stand-in: left for X5. (c) The
F3 file keeps, beside the four start tests, three tests of ExifTool's arm itself (`_exiftool_read`'s batch refused then
read singly, #1490, and its two direct tests): X2 deletes them with the arm. (d) `stalls_from(n, writing=False)` counts
reads or writes; a hook raises `files_table.away()` for one file. Deleted asserts: test_bulk_edits' ADeadExifTool (one
session), test_a_librarys_settings_are_its_own's TheLibrarysExifTool (the session's executable; a JPEG's write starts
none). tagpup/services/file_changes.py's two comments naming the old F3 file are X2's (a finding).
Fails how: a test that passed because the table answered for a clip or a PNG that the real reader would refuse
(the table answers any path, as the stand-in did: no change of meaning); an assert of `files.starts` silently true
after the rewrite (each listed and deleted, not loosened); the F3 file losing a scenario in the rename (the brief lists
its 28 tests by name, each kept, re-expressed or deleted with its reason).

**X2. ExifTool leaves the product's reads and writes** (Files; mostly deletion; about 250 added, about 600 removed).
`field_values`: `_exiftool_read`, `_read`'s session argument, `Fields._session` for reads, `ready_to_write` and its
callers in `file_changes`, `NOT_STARTED_TO_WRITE`, `Fields.read`'s raised start, `whole`'s `NOT_STARTED`
(`metadata.NOT_STARTED`), `MIME_TYPE`, `_held`'s MIME check, `READ_BATCH`, `BAKE_PARAMS`, `READ_ERROR_KEYS` and the
"ExifTool answered nothing / reported an error" sentences, `StaysDead` in `together()`; `_new_session` kept for the
oracle alone (`by_exiftool`, `Oracle`) until X5. A file `_own_row` answers None for is `Unreadable(NOT_A_PHOTO_READ)`
(no new sentence, no WebP branch: Q1). The scratch rules move to `in_place`, `unnamed` to `processes`; `exiftool_session`
keeps only the process. Tests: the tests of a change refused when ExifTool will not start (the F3 file's four,
test_a_long_change_cut_off_is_settled_in_chunks :515, :664, test_tag_a_photo_read_it_back_and_undo :250) and
test_metadata_extraction's three session stand-ins of the batch read (:465, :476, :510) go with the arm; the five `_own_row`-to-None reads become a refusal each (the item's sentence, its row's fields kept: R) or are
deleted where the claim was ExifTool's read; the scratch tests read `in_place`'s names; the test of "no writer of a
scratch writes it longer than the age one is left for" reads `in_place.SECONDS`, not `exiftool_session.DEFAULT_TIMEOUT`.
INVARIANTS :52 ("ExifTool for any other" -> "refused with its sentence"). Removes: 1 read arm, 1 refusal before record,
1 start rule, 4 constants, about 10 tests. Fails how: **a library holding a photo of a format only ExifTool read** (0 live): its
next read is a lasting refusal, stamped, its row keeping the tags, captions and raw_metadata ExifTool gave it (stage R),
its sentence in the log; its write was already refused; the conformance suite's step 4 item (a WebP) asserts exactly
this. **A read that fails**: a share away is the library's bound, as for every JPEG today. **What the owner sees**:
nothing for any live row.
**As built (X2, 2026-12-07; three pieces).** As planned, with these differences. (1) The scratch rules moved to
`in_place` (`SCRATCH_SUFFIX`, kept `_exiftool_tmp` so a scratch an older version left is recognised and settled by
`file_changes.removed_scratch`; `scratch_of`, `ScratchInTheWay`, `scratch_in_the_way`, `written_lately` and their two
sentences), `unnamed` to `core.processes`; `exiftool_session` keeps the process alone. `ExifToolFailed` no longer adds
the library's scratch sentence: `exiftool_session` cannot import `in_place` (an import cycle), and only the oracle's
commands fail so; `scratch_in_the_way`'s ExifTool arm (an `ExifToolFailed` naming the scratch) is deleted, no caller
reaching it. (2) ExifTool's read arm left: `_exiftool_read`, `MIME_TYPE`, `READ_BATCH`, `BAKE_PARAMS`,
`NOT_STARTED_TO_WRITE`, `Fields.ready_to_write` and its three callers, `StaysDead`, `metadata.NOT_STARTED`,
`READ_ERROR_KEYS`; `_own_row` raises `Unreadable(NOT_A_PHOTO_READ)` where it answered None. `bake.READ_ARGS` was
deleted here, not moved at X5 (its one reader, `tests/baked_files.py`, spells `-G -struct` itself): X5's row and
section 1's no longer name it. A new F11 scenario
(`tests/test_a_file_of_no_format_the_library_reads_is_listed_and_refused.py`, failing on the base: the WebP had no
row) indexes a WebP, a BigTIFF and zeros named .jpg beside two JPEGs. Owner answer 1 holds for a file that decodes:
a WebP gets a stamped row with empty `raw_metadata`, read once; a file that does not decode (a BigTIFF, the zeros)
gets no row, as any photo that does not decode (#407), and is tried at each index (X2's findings; live: 0 of 67,105
rows; DECISIONS 2026-12-07). The page's recorded replies and the just-look test name the zeros a file of no format;
the batch-read retry's finding went to `owners.RETIRED` with its test. (3) Docs: the DECISIONS row (section 5,
item 1), INVARIANTS (the ExifTool row and :52), the Files charter (contract 3 and 6, its ExifTool invariant row
deleted, checklist 9), docs/domains/files.md, ARCHITECTURE (the ExifTool, in_place, segment_edits and processes rows,
the files layer), a `segment_edits` and a `field_values` docstring line; #3637 closed (the library's rewrite joins
the extension: J3c cut 1).

**X3. metadata-check is a tool, not a CLI command** (integration, with Files for the comparison; about 550 added,
about 700 removed with Q4's retirement). `tagpup/services/metadata_check.py` -> `tools/metadata_check.py` (`git mv`, a
`__main__` with `--library`, `--sample`, `--seed`, `--reveal`; the library opened read-only as today); the CLI command
(tagpup_cli.py :1340-1367) and its import (:96) dropped; SPEC_TAGPUP_CLI's lines; ARCHITECTURE's services and tools
lists; `tests/test_the_block_editors_have_one_caller.py`'s OUTSIDE entries; `tests/test_layers.py` if it counts the CLI's
imports. The census per Q4 (recommended: `segment_census`, `scripts/census_segments.py` and
`tests/test_census_of_jpeg_segments.py` retired, as C1 retired the clip census; the seeded draw `drawn`, `is_jpeg` and
`SEED` move into the tool). `test_the_two_writers_compared_on_copies.py` is renamed for what it tests
(`test_a_library_checked_on_copies_against_exiftool.py`) and imports the tool; the conformance suite keeps reading the
comparison from the tool's module until X5 moves it to `tests/oracle.py`. #3654 decided or fixed here.
Removes: 1 CLI command, 1 service, and with Q4 a service, a script and a test file. Fails how: **the installed copy**:
`TagPup CLI.cmd metadata-check` answers "No such command" after the install (the merge note says where it went); **two
at once**: the tool keeps `byte_lock` (one run a PC); **a read that fails**: `shares.why_not_read` as today; it writes
only its sandbox in the temporary folder, never a library or a photo.
As built (2026-12-07, branch of X3): `tools/metadata_check.py` (`git mv`) with `main(argv, out)`; the library file is
named by `--library` and its ExifTool read as the CLI read it (`runtime.exiftool` of `peek_settings`, until X4); a
library file that is not there is said, exit 1. The CLI's command, its import, `Refused`'s import and
`get_exiftool_path`'s `read_only` (its one caller gone) dropped; the CLI spec's section. Q4: `segment_census`,
`scripts/census_segments.py` and their test deleted, with what only the census read (`inspection.kinds`,
`inspection.file_states`, `file_journal.states_with_patches`); the tool keeps `drawn` and `SEED`, and tells a JPEG by
`images.content_type` (no extension list of its own); #2427, cited only by the census's test, in `owners.RETIRED`. The
test is `test_a_library_checked_on_copies_against_exiftool.py`, running the program (`main`) where it ran the CLI, plus
a library that is not there. The conformance suite imports the program's module from `tools/` (sys.path, as
test_doctor). #3654 decided: the IFD0 packet's difference is DECISIONS 2026-11-30's, named in the program's docstring,
not set aside (a tag set aside for those photos would hide a fault of the own writer's there).

**X4. No ExifTool setting; `opened()` takes nothing** (integration, with Data for settings as stored; about 650 added,
mostly one-line). Gone: `paths.exiftool`, the `exiftool` group, `Settings.exiftool`, `config.exiftool_path` and
`default_exiftool` (the finder moves into `exiftool_session.installed()`, read by `_new_session`, `Oracle` and
`tests/own_home.installed_exiftool`), `runtime.exiftool`, `web/state.exiftool`, `exiftool_found` and the dialog's two
lines, the Tuner menu title's word, `tagpup_cli.get_exiftool_path`; `exiftool_path` leaves `opened`, `runtime.fields`,
`face_people.Writer`, `tags_from_faces.apply`, `convert.start`, `settle_once` and its two helpers, and
`scripts/clear_duplicate_captions.py`, `scripts/mint_identities.py`; `tests/exiftool_fields.opened(testcase)` (renamed
`tests/fields_of_a_test.py`) and the about 400 test call sites; the EXIFTOOL skip leaves each of the 52 files that
asks no oracle. The caption rule per Q2. Docs: SPEC_TAGTUNER, SPEC_TAGPUP_GUI :227, the MCP tool's words, integration charter
rows 18 and 24, ARCHITECTURE. Removes: 1 setting, 1 group, 1 rule (Q2), 4 functions, about 15 parameters, about 45 skip
guards. Fails how: **the installed copy and an update while working**: the stored row is left, so an older copy still
reads it and the new one ignores it (a test: a library holding the row opens, its settings save, the dialog shows no
ExifTool group); a page loaded before the install that acknowledges the `exiftool` group is refused with "There is no
group of settings called exiftool to acknowledge", and a reload clears it (named in the merge note, no compatibility
arm: no live page ever sends it unless the owner changed the ExifTool path in that page). **Tests that silently stop**:
a skip guard removed from a test that does ask the oracle would make it fail loudly, never skip: the brief lists the 52
files and which ask the oracle.

**As built (X4, 2026-12-07).** As planned, with these decisions. The setting is gone: `paths.exiftool` and its
group left the declarations and the dialog; a stored row is left unread, no migration, so an older installed copy
still works (6 library files hold it, empty, counted 2026-12-07: youth-orchestra, app_store, ridge-track, dance_school,
photo_index, harbour_parkrun). ExifTool is found by `exiftool_session.installed()` (the Windows installer's
location, then PATH, never None), for the oracle alone; it lives in `exiftool_session` until X5 moves it with the
session (section 1's row). `runtime.fields(library, settings=None)` keeps its settings argument: a caller that has
not read the settings has them read first, which settles a change a kill left half done before the first write
(a low finding of X4 names the coupling). The caption rule "a line break cannot go with $ or @" is dropped per
answer 2 (5 captions hold a line break, 0 hold $ or @). The oracle tests fail rather than skip per answer 3: the
skip decorators and `requires_exiftool` are deleted, `tests/own_home.installed_exiftool` never None;
`tests/exiftool_fields.py` is `tests/fields_of_a_test.py`. DECISIONS 2026-12-07, THE EXIFTOOL SETTING IS GONE.

**X5. The oracle leaves `tagpup/`** (Files, integration reviewing the replay; about 750 added, about 900 removed).
`tagpup/files/exiftool_session.py` -> `tests/oracle.py` (`git mv`, then edited), with `Oracle.whole`, the oracle's write
as `written(path, values, new_path)` (no `by_exiftool`, no `_landed`: the caller compares), `WHOLE_READ`, `READER_READ`,
`READER_SAYS`, the comparison from `tools/metadata_check`, and `bake.NAMESPACE_CONFIG` / `config_path`;
`oracle.session()` finds the ExifTool and the namespace config itself, so the 132 sites read `with oracle.session() as
et:`. Gone from the product: `_new_session`, `Fields._session`, `oracle()`, `Oracle`, `_oracle_written`, `by_exiftool`
and the `et` parameter of `_write` and `_written_once_more`, `field_values`' import of pyexiftool, `bake`'s ExifTool
config. `tools/metadata_check.py` and `exiftool_replay` import `tests.oracle`. Tests: the remaining "no ExifTool starts"
asserts (about 10 of section 0's 17 sites) deleted (the guard holds it for every file at once); test_exiftool_session kept as the oracle's own (its drain and
deadline keep a hung ExifTool from hanging the run; renamed `test_the_oracles_exiftool_answers_or_is_ended.py`, owner
files); test_exiftool_encoding kept for the file-name charset only, its CSTR half deleted with the caption rule's
reason; test_exiftool_says_why, test_minor_errors_in_a_journaled_write and test_a_jpeg_written_with_no_exiftool deleted
(their claims were ExifTool's write of the app's, gone at P1 cut 2b, or a start the guard now forbids), each finding they
cite moved to the scenario test that covers it or to `owners.RETIRED`; test_bulk_edits_real_exiftool renamed
`test_a_bulk_edit_of_real_files.py`; `STAYS_REAL`, `tests/owners.py`, `tests/tiers.py`, `tools/run_tests.py`'s help
("with the product's own ... ExifTool start" goes). The guard (section 1). INVARIANTS :20 and :44, the Files and worker
charters, README, DEVELOPMENT, ARCHITECTURE; CLAUDE.md's rule says "ExifTool is the tests' oracle, `tests/oracle.py`". Removes: ExifTool from the product (2 constructions, 1 module, 1 class, 1 write mode, 1 import of
pyexiftool), 3 test files, about 10 asserts. Fails how: **tests that silently stop checking against the oracle**: (a) a
skipped oracle test (ExifTool not found after the finder moved) — Q3; the merge quotes the runner's skip count and its
ExifTool line before and after, commands equal or each difference named; (b) the oracle pointed at the library by a
later refactor — `whole` raises on a row without `ExifTool:Validate`, which only ExifTool writes; (c) a replay hooked at
the old name — `exiftool_replay.install()` patches `tests.oracle.REPLAY` and its own test fails on a miss of the hook.
**--real-exiftool coverage**: the oracle files (the conformance suite, test_a_file_holds_what_exiftool_kept, the
corpus's maker, the 59 reading or seeding files, the tool's test) run real; every other file starts no ExifTool in any
mode, which the guard and a runner count (a test process outside the oracle files that sends a command fails the run)
make visible. **The installed copy**: pyexiftool is still installed with the venv; nothing imports it; the app starts
no ExifTool, so a hand-over has no ExifTool process to end.

**As built (X5, 2026-12-07).** Piece 1: `tagpup/files/exiftool_session.py` moved to `tests/oracle.py` and
`metadata_check` to `tools/metadata_check.py`, as planned. The one real bug found in the move was a `_said` shadowing
(a name the move put over another in the oracle), never on the trunk. A `no_exiftool` helper makes a test's "no
ExifTool starts" scenario one line. `test_a_jpeg_written_with_no_exiftool` is kept against the plan's deletion: its
scenarios are the library's own write, settle and undo, which the guard does not cover. Pieces 2-5: see the code
worker's commit messages. The docs of the step (README, the spec, INVARIANTS, ARCHITECTURE, the charters, CLAUDE.md's
rule, requirements.txt) say "the tests' oracle" (#3905 fixed); DECISIONS 2026-12-07, THE ORACLE AND ITS EXIFTOOL
SESSION LIVE IN `tests/`.

## 4. Failure modes across the step

- **A library with a photo of a format only ExifTool read**: 0 of 67,105 today; from X2 such a file (a WebP added later,
  a BigTIFF, a file of no format) is indexed and shown, its fields refused with `NOT_A_PHOTO_READ`, stamped once (no
  read each run), its row keeping what an earlier read gave it; its write refused before a byte as since P1.
- **The installed copy**: no cut changes a stored row; an older copy and the new one share a library (the settings row
  stays); the install is the main session's after each merge (the metadata work installs without asking).
- **Interrupted part way**: code only; no write of the owner's data. A scratch `<photo>_exiftool_tmp` an older version
  left is still settled by `file_changes.removed_scratch` (`in_place`'s suffix; a test plants one).
- **Two at once**: the server and a CLI run start no ExifTool; the tool's sandbox keeps its PC lock.
- **Tests that silently stop checking**: X1 (a stand-in assert left true), X4 (a skip guard), X5 (skips, the replay hook,
  the oracle re-pointed): each named above with what makes it loud.
- **--real-exiftool**: from X5 it exercises the oracle files alone; CLAUDE.md's rule (after an ExifTool version change
  or a change to code that shapes its commands) then means the oracle's commands, `tests/oracle.py`.

## 5. DECISIONS rows owed (the main session's, at each merge)

1. X2: a file whose first bytes are none of JPEG, PNG, TIFF or clip is refused with one sentence, never read by
   ExifTool; refines 2026-12-06 (A TIFF'S WRITE IS THE LIBRARY'S ALONE: "a change holding a WebP starts one in
   `Fields.ready_to_write`") and records Q1's answer.
2. X3: metadata-check is `tools/metadata_check.py`, the CLI command dropped (D5, built); the JPEG segment census
   retired or moved (Q4).
3. X4: the ExifTool setting is gone, its stored row left unread, no migration; the caption rule per Q2.
4. X5: the oracle and ExifTool's session live in `tests/oracle.py`, not `tools/`; pyexiftool stays in `requirements.txt`
   marked as the tests'; amends D5 (2026-11-26, OWNER DECISIONS FROM THE FOUR OWNER REVIEWS, item 5) with the reason of
   section 1; the oracle missing on a machine per Q3.

## 6. For the owner (batched; each has a recommendation)

1. **A WebP (or a BigTIFF, or a file of no format) added to a folder** (0 rows today; .webp is still listed as a photo):
   after X2 it is indexed and shown, its fields refused with "It is no JPEG, PNG, TIFF or clip ... nothing was read
   from it", its tags never written; or .webp stops being listed as a photo at all. **Recommended: listed, fields
   refused**: the picture and its faces still work, and no reader is written for a format with no live file.
2. **The caption rule "a caption with a line break cannot also contain $ or @"** exists because ExifTool's command line
   could not carry both; ExifTool writes nothing of the app's since 2026-12-06 (0 captions hold both; 5 hold a line
   break). **Recommended: drop it at X4**, so such a caption saves like any other.
3. **A machine with no ExifTool**: today each of 52 test files skips itself. After X the tests that ask the oracle are
   about 60 files. **Recommended: an oracle test fails, never skips, when ExifTool is not installed** (it is a
   development requirement like node), so a run can never pass having checked nothing against the oracle; the others
   need no ExifTool at all.
4. **The JPEG segment census** (`segment_census`, `scripts/census_segments.py`, 654 lines with its test): D5 moves it to
   `tools/`. Its work (deciding J1-J3's shapes) is done, and C1 retired the clip census for the same reason.
   **Recommended: retire it**; metadata-check keeps its own seeded draw (a few lines).

## 7. The first cut's brief (X1; X3 may start beside it)

```
Plan: docs/plans/metadata-step-x.md (cut X1). Domain: Files and sync (.claude/agents/tagpup-owner-files.md).
Worktree: its own; the branch is X1's. Files: tests/fake_exiftool.py -> tests/files_table.py and its 25 users,
tests/test_bulk_edits_stalled_exiftool.py -> tests/test_a_bulk_edit_whose_share_stops_answering.py, the session
stand-ins in test_sync, test_scenario_two_libraries_share_a_folder, test_one_photo_whatever_its_spelling,
test_partial_writes_leave_rows_unread, test_no_writes_to_damaged_photos; tests/owners.py, tiers.py, exiftool_replay.py.
No product file. The table patches field_values._own_row, _rewritten and _patched (section 3, X1), never ExifToolSession.
List each of the F3 file's 28 tests as kept, re-expressed or deleted (with why); delete, never loosen, an assert of
starts/sessions/read_calls. The four ExifTool-start tests patch field_values._new_session directly until X2.
Live: 0 rows reach an ExifTool arm (2026-12-07). Report: each users' file's run, --fast, ruff, the lines added.
```

## Owner answers (2026-12-07)
1. A WebP, BigTIFF or unknown-format file stays listed with its fields refused (the existing `NOT_A_PHOTO_READ` sentence) at X2.
2. The caption rule "a line break cannot go with `$` or `@`" is dropped at X4.
3. On a machine without ExifTool an oracle test fails, it does not skip.
4. The JPEG segment census is retired (as the clip census was), not moved to `tools/`; D5 is amended by a DECISIONS row at X5.
