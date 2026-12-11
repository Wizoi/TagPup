# Camera column: a photo's camera and lens are two columns of its row, so a tally, a camera search and a Time shift's list answer by an index instead of a scan of every photo's metadata
Status: BUILT 2026-12-09: the one cut merged (62a98096: migration 40, 661e05d7, b950a900; #4078)

Live count: 67,105 photo rows in the five library files (photo_index 60,390, ridge-track 2,187, harbour_parkrun 1,309, youth-orchestra 1,935,
dance_school 1,284; counted read-only 2026-12-09); 61,600 name a camera by `photo_meta.gear` (55,064 / 2,180 / 1,304 / 1,772 / 1,280),
5,877 a lens (1,411 / 1,412 / 2 / 1,772 / 1,280), none a lens without a camera; 145 distinct cameras, 51 distinct lenses.
Finding #4078. Gate: the code's latest migration, 39, has run on all five (each at 39, counted 2026-12-09); 40 is the one in
flight from this plan's merge. Today `_read_cameras` is 0.79 s warm on photo_index (a `SCAN photos` of every row's raw_metadata).

Domains: Data (the column, the migration, the one writer of a derived column, the camera reads, the doctor); Views and Files
review the seams (the tally's and the panel's shapes do not change); integration reviews the contract-table diff.

| Mechanism | The ONE place it lives (module, function) | Its owner | New or existing |
|---|---|---|---|
| What a photo's camera and lens are called | `tagpup/core/photo_meta.py` `gear` | Files | existing: reuse, unchanged; nothing copies it |
| The columns | `photos.camera TEXT`, `photos.lens TEXT`, NULL for none; index `idx_photos_camera ON photos(camera, lens)` | Data | new: migration 40 |
| Migration 40 | `tagpup/store/schema.py`: two ADD COLUMN, one CREATE INDEX, then the fill (below) | Data | new |
| The ONE writer of the row's derived columns (`taken`, `year`; now `camera`, `lens`) | `tagpup/store/photos.py` `date_photos` (one SELECT of id, path, raw_metadata, kind; one UPDATE) | Data | existing: widened |
| Its call sites (every write of raw_metadata or path) | `record_indexed`, `follow_fields` (every `file_changes.write_fields`), `move_rows_in`, `ensure_row`, `journal._derive` | Data | existing: no new call |
| The camera search (`"r6"`, `"24-70"`) | `search_index.cameras_with`: the distinct (camera, lens) pairs by the covering index, folded in Python (`_fold`), then `p.camera IN (...) OR p.lens IN (...)` | Data | existing: rewritten |
| The tally's `cameras` | `search_index.cameras_of`: `SELECT camera, count(*) ... WHERE id IN (json_each(?)) GROUP BY camera`; NULL is `fields.UNKNOWN_CAMERA` | Data | existing: rewritten |
| A Time shift's photos by camera | `search_index.taken_with`: `camera = ?`, or `camera IS NULL` for UNKNOWN_CAMERA | Data | existing: rewritten |
| The details panel's camera and lens | `services/photos.py` `page_record` keeps `photo_meta.gear(raw_meta)` (a record from a file read has no row) | Files/Views | unchanged |
| The doctor's check and repair | `store/derived.py` `problems` counts rows whose taken, year, camera, lens differ from `date_photos`; `repair`/`rebuild_all` call it | Data | existing: widened |
| Deleted | `search_index._GEAR_SQL`, `GEAR_FIELDS`, `_read_cameras`, the `_cameras` cache, `core.fields.camera_of` (0 product callers; its guard assertions move to `photo_meta.gear`) | Data | removed |

Decided (owner, 2026-12-09):
- **Camera and lens**, two columns, as `gear` names them (display form; the fold is per search over the distinct pairs, never
  stored). NULL means "names none"; "" is never stored. A clip's row is filled too; the tally keeps leaving clips out by kind.
- **The fill is in migration 40, from the metadata the library already holds** (owner: "You should already have the camera and
  the metadata that's saved on the data. Why don't you just pull that out and leave it a field?"): the migration reads each
  row's `raw_metadata` from the database (no file is opened) and writes camera and lens through today's `photo_meta.gear`, in
  its own transaction (about 2-3 s on photo_index under the write lock). This is a recorded exception to "a migration is frozen"
  (DECISIONS 2026-12-09): a derived column's right value is today's rule's at any later date, and every later write re-derives
  it through `date_photos`. No Unknown-camera window, no doctor step at install. Kind: as the runner requires for a migration
  that writes rows (the worker reads schema.py's Migration kinds and `touches`; a backup if the kind requires one).
- The five library files are all migrated at open (youth-orchestra and dance_school beside the three).

Steady-state writer: a photo added or changed afterwards is written by `record_indexed`, `follow_fields` or the journal's
`_derive`, each already calling `date_photos`, which now sets camera and lens in the same UPDATE and transaction. No command,
no cache. Guard: `tests/test_derived_writers.py`; the scenario test writes Make/Model through the app's save and undo and reads
the column, the tally and the search.
One-offs: none.

Cut (one merge, Data, `tagpup-worker`): migration 40 and its D8 class in `tests/test_migrations.py` (a library at 39 meets 40:
every row as it was plus its camera, the index there, killed part-way still at 39, two openers once, the app before 40 refuses
it) and the name lists (`migration_names`, `tests/owners.py` D8); `date_photos` widened; the three search_index reads rewritten
and the scan, the cache and `camera_of` deleted; `derived.problems`/`repair` widened; `tests/test_camera_words.py` lifted to the
scenario "a camera named, searched, tallied, shifted and undone follows the row" (drop the test of the deleted cache);
DATABASE.md; the contract table (contract 5: `date_photos` writes camera and lens); finding #4078 closed with the first tally's
time in a fresh process before and after.

How it fails: a save that changes Make/Model (the column follows in the transaction that marks the file done; undo re-derives);
an older installed copy (39) opening a migrated library (refused, `schema.NewerLibrary`); a photo with no gear (NULL, Unknown
Camera); two processes (each `date_photos` inside its writer's transaction); a read that fails (the row keeps its raw_metadata
and its camera); a snapshot from 39 restored (migrated, and filled, at open).
