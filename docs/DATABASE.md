# TagPup Database Specification

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 Faces page Spec](SPEC_FACES.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
---

TagPup uses an SQLite database (by default stored at `data/photo_index.db`) to manage photo metadata, each photo's CLIP vectors, detected face crops and identity assignments.

---

## Concurrency

This program is a reader and a writer at the same time, constantly: the server answers
the page while a background thread indexes a folder or runs tag suggestions, and the
suggester records the faces it detects through a connection of its own.

**Every connection comes from `tagpup/store/db.py`.** It opens in **WAL** mode with an
explicit **`busy_timeout`** (30s) and `synchronous=NORMAL`, and it owns a **write lock
keyed by database file** so that this process writes to one database one thread at a
time.
`tests/test_db_access.py` fails if any module calls `sqlite3.connect` directly. In SQLite's default rollback-journal mode a writer needs an
exclusive lock on the whole file and any open reader denies it -- which is how clicking
**Suggest Tags** came to produce a wall of `database is locked` against its own server,
losing the detected faces for those photos. `journal_mode` is a property of the database
file, so it carries to every connection once set; `busy_timeout` is per-connection and
must be set on each.

WAL alone is not enough, which is why the lock exists. WAL permits many readers beside
**one** writer; it says nothing about two writers, and nearly every writer here is
another thread of this same program -- the server handles each request on its own
thread, and the suggester runs a thread pool. The busy timeout does not cover that case
either: a connection holding an open read transaction that then tries to write must
upgrade its lock, and SQLite refuses that immediately **without calling the busy
handler**, so a 30-second timeout expires instantly.

**A writer gets a connection to itself.** A connection has one transaction state, and
the index's main connection is opened `check_same_thread=False` and handed to a thread
pool. Two threads writing through it interleave into each other's implicit transaction,
and the loser is told the database is locked -- immediately, with the busy timeout never
applying, because there is nothing to wait for. Concurrent writers use
`db.write_with_connection()`, which takes the lock, opens a connection, commits and closes it.

The lock cannot see another process or a checkpoint, so writes also retry with a short
backoff. Recording faces reports an **error** when it finally gives up: those faces are lost until the photo is
indexed again, which is not a warning-shaped event.

Every connection is made by `db.connect()`, which configures it (`db.configure`).

## Database Schema

The sections below describe every table of a library at the latest schema, 42 (`schema.LATEST`).

### 1. `photos` Table
Stores high-level image metadata, tags (keywords) and captions. Its people are in `photo_people`, its CLIP vectors in `embeddings`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | The photo's row, and what its faces point at: never handed out again. Kept when the photo is renamed or moved: only `path` changes, and its faces go with it. |
| `path` | TEXT | NOT NULL UNIQUE | The image file. In a library with no roots (the table `roots` is empty), an absolute path in stored form -- `paths.stored()`: native separators, as the indexer writes it. In a library that holds a root (`roots`), a file under it is held as `@<root name>/<path under it>`, always with `/` (`paths.to_row()`), and a file under none keeps its native path: no native absolute path starts with `@`. Every read of the column goes through `paths.from_row()` and every write through `paths.to_row()` (`tagpup.store.roots`). Compared case-insensitively on Windows through `paths.sql_equals()`, which the `*_path_nocase` indexes answer; never by `LOWER()` or `LIKE`. `idx_photos_name` is on the FILE NAME of the path -- what follows its last `/` or `\`, an expression of built-in functions (`tagpup.store.library_view.name_sql`) -- `COLLATE NOCASE`, then `id`: what a library view ordered by name walks (`order=name`); a query names the file name with the same expression for SQLite to use it. |
| `mtime` | REAL | | Last modification time (epoch timestamp) of the image file. |
| `size` | INTEGER | | File size in bytes. |
| `tags` | TEXT | | JSON-serialized array of metadata keyword strings (e.g., `["nature", "sunset"]`). |
| `captions` | TEXT | | JSON-serialized array of the photo's title and caption strings, the title first (`fields.extract_captions`). The first is the photo's title, the one the page shows: its Title, else its Description (`fields.title_of`; DECISIONS 2026-11-06). `idx_photos_caption` is on that first caption -- its first 200 characters, NULL for none, and NULL for text that is not JSON rather than an error, an expression of built-in functions (`tagpup.store.library_view.caption_sql`) -- `COLLATE NOCASE`, then `id`: what a library view ordered by caption walks (`order=caption`); a query names the caption with the same expression for SQLite to use it. |
| `raw_metadata` | TEXT | | JSON-serialized key-value dictionary of raw EXIF/IPTC properties, in ExifTool's keys, for `fields.METADATA_FIELDS`, each under its group's name alone (`fields.read_key`). A row read before 2026-11-29 holds each again bare, and the keys asked then (`Composite:LensID`, the location), which no reader reads. Rows read by an earlier version may hold a `TagPup:ReadGeneration` key; nothing reads it now. |
| `document_id` | TEXT | INDEXED | The photo's identity, independent of its path: `XMP-xmpMM:DocumentID`. Read from the file where present — most photos already carry one, written by Lightroom or Camera Raw — and minted as `xmp.did:<uuid>` where absent. A path is a bad name for a photo: rename it and the row describes something that no longer exists, while the photo looks unindexed. Sync's pairing of a missing row with a new file (`tagpup/services/relink_photos.py`) matches on this first. NULL on rows indexed before this column existed; they fill in as those photos are re-indexed. |
| `taken` | TEXT | | When the photo was taken: its first Date Taken field, as ExifTool gives it (`2026:06:27 12:00:00`), or NULL (`tagpup.core.dates.date_taken`). Derived from `raw_metadata` by `tagpup.store.photos.date_photos` at every write of the photo's metadata or path. `idx_photos_taken` (`taken`, `id`) and `idx_photos_year` (`year`, `taken`, `id`) are what the library views page by (`tagpup.store.library_view`): the whole library ordered by Date Taken then id, a month as a range of `taken` (`YYYY:MM` up to `YYYY:MM;`), a year as `year = ?` already in order; a keyset page -- the photos after one (`taken`, `id`) -- is a seek of either, photos with no `taken` being the entries before every date. |
| `year` | INTEGER | | The year it was taken: of `taken`, else, for a photo (never a clip), a year in its file or folder names, or NULL (`tagpup.core.dates.photo_year`). Kept with `taken`; what the Identify views file faces under. The face matchers do not read it: a face's year is its photo's Date Taken alone (`tagpup.core.dates.era_year`, 1950 to the current year, read by `tagpup.store.faces.eras_of`), so a photo dated only by a name is compared across every year (`tagpup.core.clustering.FaceRows.likeness`). |
| `kind` | TEXT | NOT NULL DEFAULT 'photo', CHECK `photo` or `video` | What the file is: decided once from its extension by Files when the row is made, and read from here by every reader, never worked out again from the path. Migration 37. `idx_photos_clips` (`id`, `WHERE kind = 'video'`; migration 39) holds the clips' ids alone: what a library view's clip statement (`library_view.view_ids`, `p.kind = ?`) reads instead of every photo. |
| `width` | INTEGER | | The picture's width in its stored pixels, from the header (`images.picture_size`, nothing decoded), the frame the face boxes are in; recorded by the index of the photo (`store.photos.record_indexed`), left by a sync. NULL: not read (a row put back by the undo of a change made at 38, a header that gave none) and every clip. Migration 39. |
| `height` | INTEGER | | The picture's height, as `width`. A rule on the picture's shorter side reads `min(width, height)`, the same in the stored and the turned frame (DECISIONS 2026-11-09, "MIGRATION 39"). Migration 39. |
| `camera` | TEXT | | The camera the photo was taken with, as `photo_meta.gear` names it (the model alone when it says its make, else the make and the model), NULL for none (never the empty text). Derived from `raw_metadata` by `tagpup.store.photos.date_photos`, with `taken` and `year`, at every write of the photo's metadata or path. `idx_photos_camera` (`camera`, `lens`) is what a camera search reads its distinct names from (`search_index.cameras_with`); a selection's tally (`cameras_of`, NULL as Unknown Camera) and a Time shift's photos by camera (`taken_with`) seek each photo by its key. A clip's row is filled too. Migration 40 (DECISIONS 2026-12-09). |
| `lens` | TEXT | | The lens, as `photo_meta.gear` names it (the lens maker before a name that lacks it), NULL for none. As `camera`. Migration 40. |

### 2. `faces` Table
Stores details of faces detected within photos, including face crop coordinates, resolved name identities and confidence scores. Their crops are in `face_crops`, their vectors in `face_embeddings` (since migration 33).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Unique face crop identifier. |
| `photo_id` | INTEGER | NOT NULL, FOREIGN KEY, INDEXED | The photo the face is in. References `photos(id)` with `ON DELETE CASCADE`; the store deletes faces explicitly too, since most connections leave foreign keys off. A face found in a photo never indexed -- the suggester records the faces it detects -- first gets its photo a row holding only the path (`photos.ensure_row`), its `mtime` and `size` empty so the scan reads the file: only in a folder the library holds a photo directly in, or one it was asked to add (`added_folders`, through `tagpup.services.libraries.add` and the indexer); in any other folder `ensure_row` raises `NotHeld` and makes nothing. |
| `box` | TEXT | | JSON-serialized bounding box coordinates `[x1, y1, x2, y2]`. |
| `name` | TEXT | INDEXED (first of `idx_faces_person`, with `tag_id`) | The person's name, a CACHE of their node's leaf (`tag_taxonomy.name`), kept in step with `tag_id` by every writer and by a rename in the tree (stage 2, part B); `NULL` if unmatched. A face with a `name` and no `tag_id` is a row from before names had ids: no writer makes one now (DECISIONS 2026-10-11, identity is the id only), it is not counted as a person, and the doctor lists it. |
| `prob` | REAL | | The detector's confidence score (SCRFD's). |
| `name_source` | TEXT | | Who decided `name`. `'manual'` marks a decision made by a person on the Faces page — including a deliberate unmatch, which is stored as `name = NULL` with this column set. `cluster-faces` re-derives every other name from scratch but preserves manual rows and uses them as anchors. `NULL` means the name was assigned automatically and may be revised. |
| `excluded` | INTEGER | DEFAULT 0 | `1` marks a face as not-a-person: a passer-by in a crowd shot, or a detection that is not a face at all. Excluded faces are dropped before identity resolution runs, and are hidden from match suggestions and the Identify Faces queue, so they cannot cluster, vote, or pull a person's centroid around. Reversible. |
| `excluded_reason` | TEXT | | Free text recorded alongside `excluded`, e.g. `stranger`, `bad crop`. |
| `tag_id` | INTEGER | INDEXED (with `name`) | The person: the id of the `tag_taxonomy` node with `has_face` set, not a root and with no node under it (a branch tag is not a person, *owner, 2026-10-04*) that this face is (ARCHITECTURE.md, "Identity by id" and "People by id, stage 2"). **Since part B it is the key** and `name` its cache: two people called alike are two ids; NULL for no name, or a name no such node is called (or two are, with no id chosen). Written by every writer of a face's person (`tagpup/store/faces.py`, always through `tagpup/store/person_ids.py`), by `person_ids.follow_*` when the tree renames or moves a person, and by the journal (recorded and undone as a column of its own, `name` beside it its cache: `journal.cache_columns`; a row recorded with a name and no `tag_id` is given the id its name is by the settle that follows the write, `person_ids`). A node a face names cannot be deleted, on any connection: the trigger `person_tag_not_deleted_while_named`; the tree operations unname or repoint first (`delete` with `force` unnames; a merge repoints). `idx_faces_person` is on (`name`, `tag_id`): the pairs come out of the index alone, and it serves every lookup by `name`. `idx_faces_tag` on (`tag_id`) serves a lookup by id (`WHERE tag_id = ?` scanned `idx_faces_person` whole before it, findings #1013; on a copy of photo_index it is `SEARCH faces USING COVERING INDEX idx_faces_tag`). The doctor's `face_person_ids_out_of_step` ("faces whose name is not their person's") finds a face whose name is not its node's leaf, an id of a node that is gone, or a name that is one person's and holds no id; `tools/doctor.py --rebuild-derived --apply` puts it right. |

### 3. `embeddings` Table
Each photo's CLIP vector, one per set of model settings, with the stamp of the file it was computed from (`tagpup/store/embeddings.py`). Search reads the vectors of the model the library's settings name (`model.*`); Suggest reads one when the file still matches its stamp, and computes it again when not.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY (with `model`), FOREIGN KEY | The photo, `photos(id)`. A trigger, `embeddings_go_with_their_photo`, deletes a photo's vectors with its row on any connection; a rename moves nothing. |
| `model` | TEXT | PRIMARY KEY (with `photo_id`) | `embeddings.model_key` of the five settings that change what a photo embeds to: model, weights, full frame or cropped, maximum aspect ratio, image size. Vectors compare only under one key. |
| `mtime` | REAL | | The file's mtime when the vector was computed. A metadata write of the app's own carries it forward (`restamp`); a rotation deletes the vector, since the embedder applies the Orientation. The row holds no age: a vector made before CLIP was shown photos upright (#1529, repaired 2026-10-16) could not be told by the row; phase 5's re-embed (`embed-photos`) makes every vector of the new model from the upright photo. |
| `size` | INTEGER | | The file's size then, likewise. `idx_embeddings_stamp` is on (`photo_id`, `model`, `mtime`, `size`) (migration 35): a vector's stamp comes out of the index alone, without reading the row and its vector. |
| `vector` | BLOB | NOT NULL | float32 bytes. A clip's row is its frame 0; its frames 1 to 4 are in `embedding_frames` (migration 38). |

### 4. `tag_taxonomy` Table
Stores the hierarchical tag relationships, autocomplete status, and person designations.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Unique taxonomy node ID. |
| `tag` | TEXT | UNIQUE | Full hierarchical path representing the tag (e.g., `Family/John Doe`). |
| `parent_id` | INTEGER | FOREIGN KEY | References parent tag node. References `tag_taxonomy(id)` with `ON DELETE CASCADE`. |
| `name` | TEXT | | Leaf name of the tag (e.g., `John Doe`). |
| `has_face` | INTEGER | DEFAULT 0 | Flag (0 or 1) indicating if the branch represents a person/pet with a face. |
| `hidden_from_autocomplete` | INTEGER | DEFAULT 0 | Flag (0 or 1) to hide the tag from autocomplete prompts. |

### 5. `tag_embeddings` Table
Stores cached visual embeddings of tag prompts to accelerate zero-shot tag consensus calculations.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `tag` | TEXT | PRIMARY KEY | Leaf tag name or path. |
| `prompt` | TEXT | PRIMARY KEY | The prompt string run through CLIP (e.g. `a photo of John Doe in 2026`). |
| `model_name` | TEXT | PRIMARY KEY | Name of the CLIP model used. |
| `pretrained` | TEXT | PRIMARY KEY | Pretrained weights identifier of the model. |
| `embedding` | BLOB | | Binary representation of float array for the prompt embedding. |

### 6. `face_crops` Table
Each face's crop, a JPEG no larger than 256 px on a side, cut when the face is detected or the first time it is shown (`tagpup.store.faces.cache_crop`). Out of `faces`: 6 KB a face, carried by every read of `faces` that forgot to leave it out. The trigger `face_crops_go_with_their_face` deletes a face's crop with the face, whichever connection deletes it; rotating a photo whose boxes turn drops its faces' crops, to be cut again.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `face_id` | INTEGER | PRIMARY KEY, → `faces.id` ON DELETE CASCADE | The face. |
| `jpeg` | BLOB | NOT NULL | The crop. |

### 7. `generations` Table
Counters that move whenever a table changes, whoever changes it: TagPup, the Faces page, the CLI or a script. A cache stores the generations it was built at and is current while they have not moved (`tagpup.store.generations`). Triggers made by `tagpup.store.schema` bump them:

- `photos`: every insert, delete and update of a photo row (`generation_photos_insert`, `_delete`, `_update`). The Suggest index reloads when it moves.
- `faces`: every insert and delete, and every update of `name`, `tag_id`, `name_source`, `excluded` or `photo_id` (`tag_id` too: a face given to another person called alike changes no name), and every insert, update and delete of a face's vector in `face_embeddings` (`generation_face_embeddings_insert`, `_update`, `_delete`). Caching a crop does not move it. Identify Faces keys its queue and match lists on it.
- `taxonomy`: every insert and delete in `tag_taxonomy`, and every update of `tag`, `name`, `parent_id` or `has_face`. TagPup keys who the tree says each person is on it, and so sees the Faces page's edits.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `name` | TEXT | PRIMARY KEY | `photos`, `faces` or `taxonomy`. |
| `value` | INTEGER | NOT NULL | Bumped by the triggers; only ever compared for change. |

### 8. `photo_people` Table
Each photo's people, in order (`tagpup/store/people.py`). Written only by `people.rebuild`, from the photo's keywords, the names on its faces that are not excluded, and the tag tree, by the one rule (`vocabulary.people_in_photo`); read as the JSON list `photos.people` held (`people.PEOPLE_JSON`). Whatever changes one of the three rebuilds the photos it touched: a keyword write, every write of the faces store, and a tree edit that changes who is a person (`people.tree_edit`). The doctor's `people_out_of_date` finds a photo whose rows are not what the rule makes them, and `tools/doctor.py --rebuild-derived --apply` rebuilds them (a dry run says how many photos). A group tag -- a face node with tags under it, such as `Family/Marlowe` beside `Family/Marlowe/Tamsin Marlowe` -- on a photo is ordinary tagging and names nobody (*owner, 2026-10-09*, findings #986): it makes no row, whether its keyword is spelled as a path or as a bare leaf. A file's person fields (XMP PersonInImage, RegionName) are not read (*owner, 2026-10-15*: a bare name is never linked to a person by its leaf; 0 photos held one). On photo_index 65 photos carried a group tag (counted 2026-10-09).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY (with `position`), FOREIGN KEY | The photo, `photos(id)`. A trigger, `photo_people_go_with_their_photo`, deletes its rows with it on any connection. |
| `position` | INTEGER | PRIMARY KEY (with `photo_id`) | Order in the photo's list: keyword people first, then the names on its faces, each name once whatever its case. |
| `name` | TEXT | NOT NULL | The person's name (not indexed since migration 39: a person is looked up by `tag_id`): the cache of their node's leaf when `tag_id` is set (so a row of a renamed person is renamed with the tree), else as spelled where they were first found. |
| `source` | TEXT | NOT NULL | `keyword` when the photo's metadata names them, else `face`. |
| `tag_id` | INTEGER | | The person, by the same rule as `faces.tag_id` and, since part B, the key of the row: `people.rebuild` writes the id of the node a keyword's path is, or of the person a face names; a bare keyword of a leaf two people have names nobody (no id) beside a face that says which. A photo lists two people called alike as two rows, a person once. Written by `tagpup/store/person_ids.py` for every row `people.rebuild` writes or looks at, and when the tree renames, moves or merges its people. The doctor's `listed_person_ids_out_of_step` ("people listed whose name is not their person's") finds a row whose name is not its person's, as it says of faces. `idx_photo_people_tag` on (`tag_id`, `photo_id`) serves a lookup by id (the table had none). |

A row's insert or delete moves the `photos` generation, as a change to the old list did.

### 9. `suggestions` Table
What Suggest offered each photo (`tagpup/store/suggestions.py`), read by TagPup's Suggest panel and Apply All through `tagpup.jobs.suggestions`. Kept by the photo's id: a trigger, `suggestions_go_with_their_photo`, deletes a photo's row with it, and a rename moves nothing. A run's own progress stays in the server's memory.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY, FOREIGN KEY | The photo, `photos(id)`. A photo Suggest saw that was never indexed gets a row holding only its path (`photos.ensure_row`), in a folder the library holds or was asked to add. |
| `tags` | TEXT | | JSON list of `{tag, score}` offered, after the folder's consensus. |
| `people` | TEXT | | JSON list of `{name, score}` offered. |
| `title` | TEXT | | The caption offered. |
| `raw` | TEXT | | JSON of the suggester's own output, from which consensus is taken again as a folder grows. |
| `before_consensus` | INTEGER | NOT NULL DEFAULT 0 | `1` while `raw` is as the suggester made it; entries saved before that was recorded are left out of consensus. |
| `error` | TEXT | | Why suggesting failed; the next run tries the photo again. |
| `model` | TEXT | | `embeddings.model_key` of the model the suggestion came from. |
| `created` | TEXT | | Local time it was made, `YYYY-MM-DD HH:MM:SS`. |

### 10. `schema_version` Table
The migrations applied to this library, one row each, in order (`tagpup.store.schema`). `schema.ensure()` applies the ones missing wherever a library is opened to be written: each request that names a library and the CLI (`services.libraries.bring_up_to_date`), the index (PhotoIndex), the tag tree, the journal, the settings, the syncs' records and snapshots.

**The baseline is the schema at 32** (owner, 2026-10-15: no plan to bring up older versions; the cost was counted and accepted). The first migration the code has, 32, makes a NEW library directly in the schema as it stood at 32, in one transaction; the next, 33 to 42, follow it on a new library as on a kept one, from the same runner, so the sections of this file describe a library at 42. A library whose highest migration is below 32 is REFUSED (`schema.TooOld`, a `NewerLibrary`, so every place that answers a newer library answers it): nothing is written to it, not even the record of migrations, and no backup is taken; the sentence says it is older than TagPup can bring forward and a newer snapshot is to be restored. A library at the latest schema is opened untouched (no migration, no write, no backup). The recovery tools still read a library below 32 as it is (`schema.reading_newer()`, with a note); a snapshot below 32 is listed as too old, and its restore is refused before anything is copied over the library. The doctor says a library below 32 is too old, not that it is to be migrated. The changes of the journal made before schema 32 cannot be undone (`journal.schema_gap_blocker`: made before the baseline; they stay applied): counted 2026-10-15 in `photo_index`, `ridge-track` and `harbour_parkrun`, 712, 316 and 1,210 applied changes were made before 32 (of them 22, 22 and 12 are a migration's own record, refused already), and 27, 2 and 0 at 32. A change made at a schema stays undoable across an additive migration that touches no table the journal keys, and not across a destructive one.

**Migration 33 moves each face's vector to `face_embeddings`, and drops `faces_pending` and `idx_faces_name`** (owner, 2026-10-15, 2026-10-16 and 2026-10-18; DECISIONS, "MIGRATION 33 IS PULLED FORWARD", and #1472). It copies every `faces.embedding` into `face_embeddings` under `mtcnn-facenet` (187,784 vectors in photo_index, 9,850 in ridge-track, 3,328 in harbour_parkrun: every face, counted 2026-10-18 at 32), refusing a face without one, drops the column, and makes the delete trigger and the generation triggers (section 27). `DROP COLUMN` rewrites `faces` in place: no AUTOINCREMENT table is rebuilt, so the counters stand (`sqlite_sequence.faces` equals `MAX(faces.id)` in the three libraries (302,954, 10,241 and 3,329, counted 2026-10-18, read-only, at 32)). DESTRUCTIVE (a column and a table dropped): one full backup first, under the write lock (`<library>.before-migration-33-<time>.db`), no undo; a new library takes no backup and no record. Its cost on a copy of photo_index (2.6 GB): 30.6 s under the write lock with its backup, warm; cold was not timed. The file grows 12% (2.62 to 2.94 GB) and keeps no free page; the face readers are 0.3 to 0.8 s slower than at 32 until one VACUUM, which makes them faster than at 32: offered to the owner once a library after the install, never run automatically (DECISIONS 2026-10-18, "AFTER MIGRATION 33"). Nothing in `tagpup/` read or wrote `faces_pending`, and it held no row in any of the three libraries (counted 2026-10-15, read-only). `idx_faces_name` is the first column of `idx_faces_person (name, tag_id)`, which every lookup by name used already (EXPLAIN QUERY PLAN on photo_index: `name = ?`, `name IN (...)`, `name IS NOT NULL`, with or without `tag_id`; one, `name IS NULL AND tag_id IS NOT NULL`, moves to it from the dropped index, with a tighter range). The drops alone cost 5.7 s of it. Since it destroys, a change of ROWS made at 32 is refused for undo after it: 0 such applied changes in the three libraries (counted 2026-10-15); their changes of photo files at 32 (27, 2 and 0) stay undoable. Killed after the backup and before its commit, a library is still at 32 and migrates at the next open (`tests/test_migrations.py`, D8). `changes.status` keeps `pruned` in its CHECK: dropping it would rebuild the journal's table for nothing (DECISIONS 2026-10-18, "AFTER MIGRATION 33").

**Migration 34 adds the empty table `photo_fingerprints`** (owner, 2026-10-24; DECISIONS, "PHASE 6 OPENS"; docs/PHASE6_DESIGN.md, section 7; section 28). One `CREATE TABLE`, no foreign key, no trigger, no index but its primary key; nothing that was there changes, which the runner watches. ADDITIVE: no backup, a change made at 33 stays undoable across it, and its own record is a `changes` row as every migration's. Killed part way it is still at 33 and migrates at the next open; the app before 34 refuses a library at 34 (`schema.NewerLibrary`) with nothing written (`tests/test_migrations.py`, D8). Its cost on a copy of photo_index (3.8 GB, 59,519 photos at 33, copied read-only by `db.copy_database` into a home of its own, 2026-10-24): 0.10 s, the first open by a fresh process right after the copy; the copy had just been written, so Windows' file cache was not emptied and a truly cold start was not timed; the migration reads the schema and writes one table and one record, so a cold read adds the schema's pages. Lookups by photo and the rotation's `forget` by path use the primary key and `idx_photos_path_nocase` (EXPLAIN QUERY PLAN on the copy). Installing it needs no free space beyond the file's and no order of starting the apps.

**Migration 35 adds `idx_embeddings_stamp` on `embeddings` (`photo_id`, `model`, `mtime`, `size`)** (owner, 2026-10-27; DECISIONS, "A CHANGED PICTURE'S FACES ARE DETECTED AGAIN, AND EMBEDDINGS GET A COVERING INDEX"; docs/PLAN_KEEP_IN_STEP.md, cut 1c), so the stamps of the vectors, which every sync and index start reads (`store.photos.stamps` with `vector_stamps`, `photo_fingerprints.owed`), can be read without each row's 4,608-byte vector: the Files owner measured that join at 1.2 to 5.1 s cold on photo_index with the vectors read, 0.26 s without. One `CREATE INDEX`; not in the baseline: a new library takes it from migration 35, from the same runner. ADDITIVE, and it names no table it touches: an index writes no row, and naming `embeddings`, a table the journal keys, would refuse the undo of every change of rows made at 34 (`journal.schema_gap_blocker`); the runner's watch holds every row as it was and `embeddings` is counted. No backup; killed part way it is still at 34 and migrates at the next open; the app before 35 refuses a library at 35 (`tests/test_migrations.py`, D8). At 34 the three libraries hold 59,523, 1,634 and 1,309 vectors and no ANALYZE statistics (counted read-only 2026-10-27); on a sandbox library of photo_index's shape (59,523 vectors of 4,608 bytes, warm) it takes 0.11 s. SQLite's planner prefers the primary key's unique index for `photo_id = ? AND model = ?`, so a query reads the stamp from the new index only when it names it (`INDEXED BY idx_embeddings_stamp`) or asks by `photo_id` alone.

**Migration 36 adds `job_runs.parent`, `heartbeat` and `progress`, and `idx_job_runs_parent`** (owner, 2026-10-28; DECISIONS, "ACTIVITY REWORK"; docs/PLAN_ACTIVITY.md, B2; section 15): every background run is to be one row of `job_runs`, an index under the sync that queued it, saying how far it got while it runs. Three `ALTER TABLE ... ADD COLUMN`, NULL in every row there was (no parent, no progress), and one `CREATE INDEX`. ADDITIVE, `touches` naming `job_runs`, which the journal does not key, so a change made at 35 stays undoable (`journal.schema_gap_blocker`); the runner's watch holds every row of every table as it was, and `job_runs` is counted. No backup; killed part way it is still at 35 and migrates at the next open; two processes opening it at once apply it once; the app before 36 refuses a library at 36 (`tests/test_migrations.py`, D8). The readers of the runs (`job_runs.latest / runs / get` and the syncs' readers) select only the columns there were at 35: the MCP server and the Activity page's look read a library without migrating it, which is at 35 until the owner's server opens it. The one reader of the three is `job_runs.tree` (the newest top runs and every run under them, one recursive query by `idx_job_runs_parent`; a parent pruned or gone with a restore leaves its child a top run); at 35 it reads the newest runs, each a top run. At 35 the three libraries hold 323, 112 and 96 runs (counted read-only 2026-10-29); on a copy of photo_index (made by `db.copy_database`, 4.0 GB) it took 0.15 s, warm, in a fresh process.

**Migration 37 adds `photos.kind`, and `change_files.patch` and `patch_before`** (owner, 2026-11-02; DECISIONS, "VIDEO IS MEDIA TAGPUP MANAGES" and "VIDEO: THE OWNERS' PLANS AND THE OWNER'S ANSWERS", 4; sections 1 and 14): a row of `photos` says whether it is a photo or a video, and the journal of photo files gains the write-ahead record of an in-place patch. Three `ALTER TABLE ... ADD COLUMN`: `kind` TEXT NOT NULL DEFAULT 'photo', CHECK `photo` or `video`, so every row there was and every row a writer inserts without naming it is a photo (SQLite answers a constant default from the schema and rewrites no row; the CHECK reads each photo once); `patch` TEXT and `patch_before` BLOB, NULL in every file there was. Files decides the kind once from the extension as it makes the row, and the in-place writer (`tagpup.files.in_place`) records its patch. ADDITIVE, `touches` naming `change_files`, which the journal does not key, and not `photos`, which it does: naming it would refuse the undo of every change of rows made at 36 (`journal.schema_gap_blocker`; 20 such changes stood in the three libraries, counted read-only 2026-11-02), and the column changes nothing such a change means, since every photo row there was is a photo (none of the 59,523, 2,065 and 1,309 photos at 36 has a video's extension, counted read-only 2026-11-02): a row an undo puts back without the column is a photo, as the default says. The runner's watch holds every row of every table as it was, and `photos` and `change_files` are counted. No backup; killed part way it is still at 36 and migrates at the next open; two processes opening it at once apply it once; the app before 37 refuses a library at 37 (`tests/test_migrations.py`, D8). An app at 36 still running when a newer one migrates (a CLI index) inserts photos without the column, which are photos, until its next open is refused (`schema.NewerLibrary`, within `RECHECK_SECONDS`). The readers of `change_files` select their columns by name (`file_journal._FILE_COLUMNS`), so none reads the saved bytes it does not use. On a copy of photo_index (made by `db.copy_database`, 3.8 GB, 59,523 photos) it took 1.83 s, warm, in a fresh process.

**Migration 38 adds the empty table `embedding_frames`** (owner, 2026-11-06; DECISIONS, "MIGRATION 38: A CLIP'S FRAMES BESIDE ITS VECTOR"; section 29): a clip's frames 1 to 4 under a photo model, beside its frame 0, its row in `embeddings`, which keeps the stamp. Widening the key of `embeddings` was not done: SQLite cannot alter a primary key, and the rebuild would rewrite every photo's vector. One `CREATE TABLE` and two triggers, `embedding_frames_go_with_their_photo` (AFTER DELETE ON `photos`) and `embedding_frames_go_with_their_vector` (AFTER DELETE ON `embeddings`: a vector forgotten or retired takes its frames); no row is written; a clip's frames are written by its indexing, beside its vector (`store.embeddings.put`). ADDITIVE, `touches` naming no table: `embedding_frames` is new and empty, and naming it, a table the journal keys, would refuse the undo of every change of rows made at 37 (`journal.schema_gap_blocker`), though none can hold a frame. The runner's watch holds every row of every table as it was, and `embeddings` is counted (59,618 rows before and after on a copy of photo_index, counted 2026-11-06). No backup; killed part way it is still at 37 and migrates at the next open; two processes opening it at once apply it once; the app before 38 refuses a library at 38 (`schema.NewerLibrary`, within `RECHECK_SECONDS` for one already running: until then it reads and writes photos and vectors as before, and a vector it replaces or deletes takes the frames by the trigger, or leaves them for its INSERT OR REPLACE, which only today's `put` clears; a clip's indexing of the newer app writes them). On a copy of photo_index (made by `db.copy_database`, 4.03 GB, 59,618 vectors) it took 0.19 s, warm, in a fresh process.

**Migration 39 adds `photos.width` and `height`, drops `idx_photo_people_name` and makes `idx_photos_clips`** (owner, 2026-11-09; DECISIONS, "MIGRATION 39: A PHOTO'S PICTURE SIZE"; sections 1 and 8): a photo's picture size in its stored pixels, the frame of its face boxes, for the rules on the share of the picture's shorter side a face takes. Two `ALTER TABLE ... ADD COLUMN`, NULL in every row there was, one `DROP INDEX`, and one `CREATE INDEX idx_photos_clips ON photos(id) WHERE kind = 'video'`, the partial index on clips that rides with this migration (#2644; DECISIONS 2026-11-08; owner 2026-11-09): a library view's clip statement reads the clips' ids from it, bound `p.kind = ?` included, instead of scanning photos. On a copy of photo_index (61,797 photos, 2,179 clips, warm, median of 7, in-process) the whole library's clip statement went from 47 ms to 1 ms and its `view_ids` from 67 to 21 ms; under the Videos filter by Date Taken 98 to 51 ms, by name 96 to 53, by caption 237 to 188 (the rest is the walk of `idx_photos_caption` past every photo, #2775). The index of a photo records the size from the header the read-ahead already reads; a sync leaves it; a clip keeps NULL. The rows there were were filled by a one-off script, never by the migration (0 photos without a size in the six library files, counted read-only 2026-12-09). `idx_photo_people_name` was the first column of no lookup a statement needs: `person_ids._pairs` read photo_people in 26 ms without it against 38 ms with it (copy of photo_index, 79,482 rows, warm, median of 7), and `_sync_table`'s DELETE plans `idx_photo_people_tag` either way. ADDITIVE, `touches` naming no table: two NULL columns are what a row put back by the undo of a change made at 38 means (a size not read: 18,697, 1,349 and 1,446 `change_rows` of `photos` stand in applied changes, counted read-only 2026-11-09), and naming `photos`, a table the journal keys, would refuse the undo of every change of rows made at 38. The runner's watch holds every row as it was; `photos` and `photo_people` are counted. No backup; killed part way it is still at 38 and migrates at the next open; two processes opening it at once apply it once; the app before 39 refuses a library at 39 (`tests/test_migrations.py`, D8). An app at 38 still running when a newer one migrates (a CLI index) inserts photos without a size, which read as not read, until its next open is refused (`schema.NewerLibrary`, within `RECHECK_SECONDS`). On a copy of photo_index it took 0.25 s with the index made, warm. Installing it needs no free space beyond the file's and no order of starting the apps; no CLI index of the old version should run across the install. At 38 the three libraries hold 61,797, 2,070 and 1,309 photos (2,179, 5 and 0 clips), none with a size (counted read-only 2026-11-09).

**Migration 40 adds `photos.camera` and `lens`, filled, and `idx_photos_camera`** (owner, 2026-12-09; DECISIONS, "A DERIVED COLUMN'S MIGRATION FILLS IT BY TODAY'S RULE"; docs/plans/camera-column.md; section 1; #4078): a selection's tally, a camera search and a Time shift's photos by camera read the column instead of a scan of every photo's `raw_metadata`, which was kept in a cache rebuilt after any write and took 10.3 s cold, 0.56 s warm, on photo_index's first tally of a fresh process. Two `ALTER TABLE ... ADD COLUMN`, one `CREATE INDEX idx_photos_camera ON photos(camera, lens)`, then the fill: each row's stored `raw_metadata` read from the database (no file opened), 2,000 rows at a time, and `camera` and `lens` written as today's `photo_meta.gear` names them (`store.photos.gear_of`), NULL for none -- the recorded exception to "a migration is frozen": a derived column's right value is today's rule's at any later date, and every later write re-derives it (`date_photos`). The change's summary says how many rows it filled. ADDITIVE, `touches` naming no table: the two columns are derived (`journal.DERIVED_COLUMNS`), and a row put back by the undo of a change made at 39 is filled again in that undo's transaction (`journal._derive`), so a change made at 39 stays undoable; the runner's watch holds every row as it was in the columns there were, and `photos` is counted. No backup; killed part way it is still at 39 and migrates at the next open; two processes opening it at once apply it once; the app before 40 refuses a library at 40 (`tests/test_migrations.py`, D8). An app at 39 still running when a newer one migrates (a CLI index) writes a photo's metadata without its camera until its next open is refused (`schema.NewerLibrary`, within `RECHECK_SECONDS`); the doctor counts such a row (`derived.problems`: a date, camera or lens that is not what the row gives, `store.photos.stale_columns`) and `--rebuild-derived --apply` dates it again. On a copy of photo_index (made by `db.copy_database`, 4.16 GB, 60,390 photos, in a home of its own, 2026-12-09) the first open took 10.9 s, warm, in a fresh process, under the write lock: 55,064 photos named a camera or a lens, 137 distinct cameras and 33 lenses, none empty, none a lens without a camera, and `stale_columns` found 0 rows after it (1.8 s). A selection of 5,000 photos' first tally in a fresh process went from 4.80 s (0.88 s in a second fresh process) to 0.05 s (0.11 s). At 39 the six library files hold 60,390, 2,187, 1,309, 1,935, 1,284 and 19 photos; none is at 40 yet (counted read-only 2026-12-09). Installing it needs no free space beyond the file's; start ONE app first and let it open photo_index (about 11 s) before the others; no CLI index of the old version across the install.

**Installing the version with migration 33.** Free space on the data drive: about twice the library file (its `before-migration-33` copy, 2.6 GB for photo_index; the transaction's WAL, about 380 MB of copied vectors and the rewrite of `faces`; and the file's 12% growth). Start ONE app after the install and wait for it to open the library before starting the others: the first start of a library at 32 takes about 30 s (24 to 36 s on a copy of photo_index, the backup 6 to 12 of them), one `BEGIN IMMEDIATE` at the edge of the 30 s busy timeout, and another process that opens the library meanwhile can fail once with "database is locked", having written nothing (the 503 while a library migrates is the migrating process's own). No CLI index may run during an install: an index of the old version fails on its next insert with "no such column".

**What the baseline does to undo.** A change of ROWS made before schema 32 is refused for undo (the code no longer knows whether the migrations since touched its tables). A change of PHOTO FILES made before 32 is still undoable: the journal checks the files' own states, not the schema (`tagpup.store.journal.refusal`, files branch). Counted read-only: 272 of ridge-track's 294 changes below 32 write files, 1,185 of harbour_parkrun's 1,198 and 13 of photo_index's 690.

**A library a newer app migrated with a step the app cannot read is not opened.** Each library carries the oldest code that may open it (`schema_version.oldest_reader`, from migration 42; owner, 2026-12-26, Q11; docs/plans/server-install-and-updates.md, D1), and `schema.opens(found, reader, baseline, latest)` is the one judge of whether a version opens a library: `ensure`, `problem_on` / `newer_problem`, the long-lived recheck and a snapshot's restore ask it, and the updater asks it with a release's numbers. A step that only adds and names the writer that fills what it adds when older code wrote the row (`Migration.older_writes`) leaves the number where it was, so the version before it opens the library as it is (an update rolled back, an old server draining in a hand-over): what the step added is NULL in the rows that version writes, and the named writer fills them once the newer version is back. It does not qualify for a trigger, a NOT NULL column on a table there was, a new table the journal keys or cascades to, a new table with a foreign key to one there was (38's shape), a UNIQUE index on a table there was (`tests/test_migrations.py` refuses these for a step declared with a writer), a new meaning in a table there was (37's shape) or a derived value an older write leaves stale rather than NULL (40's shape). Every other step, and every destructive one, raises the number to itself: 32 to 42 all do, so every library reads 42, and code from before 42 (which never reads the number) refuses a library at 42 by its version. `schema.ensure` refuses a library whose oldest reader is above the app's `LATEST` (`schema.NewerLibrary`, whose text says which app to start): an older app that wrote it would write rows without the columns a newer one reads. A library newer by steps that only added is opened before the runner's lock is taken: nothing migrated, no 503. An undo across a step the app does not know is refused (`journal.schema_gap_blocker`: "not known"). The baseline is raised only over steps shipped at least `schema.SUPPORT_DAYS` (183) before `schema.BASELINE_RAISED` (Q12); 32, raised on 2026-10-15 before the window, is the one dated exception (owner, 2026-12-27). Each step's `shipped` is the date its paragraph here gives it. Every entry point that writes answers with the sentence and writes nothing -- the server (409 under the library's address, the picker's Create 400), the CLI (`--db` commands but `history` and `snapshots`, exit 1), `tools/doctor.py --rebuild-derived`. The sentence names where the backups are. **Recovery still works** (`schema.reading_newer()`, the one owner): the CLI's `history` and `snapshots list/restore`, the doctor's report, the MCP's read tools and `/api/server` open it as it is, with a note. **A process that already found the library current is refused too:** `ensure` remembers "current" by the main file's stat, which in WAL mode does not change when a newer app commits (the commit is in the -wal file while any connection holds a read mark), so it also reads the version again, read only, once `schema.RECHECK_SECONDS` (2 s) have passed. A long-lived server, MCP or watcher is refused (`NewerLibrary`, the 409) within that bound; inside it a hit is a stat. An app updated by the launchers or `install_app.py` never meets it, since the new version replaces the old before it opens the library; an old version that has the guard, started against a migrated library, is refused until the new one is started.

From 33 on, each migration declares its kind (ARCHITECTURE.md, phase 7.5) and runs in one transaction with the checks it names, rolled back when one fails (`schema.CheckFailed`). An additive one takes no backup and may change no row that was there -- but a derived column it adds, which it fills by today's rule (migration 40; DECISIONS 2026-12-09); a destructive one -- dropping a column or a table, rewriting values that were there, losing information -- takes one full backup first. Every run is a row of `changes` named `migration N: name`, whatever its kind, and is not undone.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `version` | INTEGER | PRIMARY KEY | The migration's number. |
| `name` | TEXT | NOT NULL | What it did. |
| `applied_at` | TEXT | NOT NULL | Local time it was applied, `YYYY-MM-DD HH:MM:SS`. |
| `oldest_reader` | INTEGER | | The oldest code (by its `schema.LATEST`) that may open the library, written by the runner in the record of a step that raises it, from 42 on; NULL in a step that only added, and in every record before 42. The library's is the largest (`schema.oldest_reader`). |

**Migration 41 adds `changes.actor` and `job_runs.actor`** (owner, 2026-12-11; docs/plans/logins-roles-and-public-access.md, "Who made a change", "Steady state, migration, one-offs"; sections 11 and 15): who made a change or started a run, the login of the person signed in at the remote door, so History names them and a contributor lists and undoes only their own (`tagpup.services.journal.why_not`). Two `ALTER TABLE ... ADD COLUMN`, NULL in every row there was, which reads "this PC, or before accounts"; no backfill. ADDITIVE, `touches` naming no table: neither table is keyed by the journal, so a change made at 40 stays undoable; the runner's watch holds every row as it was, and both are counted. No backup; the app before 41 refuses a library at 41 (`schema.NewerLibrary`; `tests/test_migrations.py`, D8). Only History's page reads `changes.actor` (`journal.history(actors=True)`), on a library its request has opened and so migrated; the MCP server's `history`, which reads a library without migrating it, does not. At 40 the six library files hold 9, 32, 1,953, 84, 11,771 and 1,395 changes and 144, 90, 389, 154, 564 and 333 runs (counted read-only 2026-12-11).

**Migration 42 adds `schema_version.oldest_reader`** (owner, 2026-12-27: "Yes, migration 42 (Recommended)"; docs/plans/server-install-and-updates.md, D1): the oldest code that may open the library (above). One `ALTER TABLE ... ADD COLUMN`, NULL in every record there was; its own record writes 42, so every library reads 42. ADDITIVE, `touches` naming no table: the runner's own table, which the journal does not key, so a change made at 41 stays undoable; `schema_version` is counted. No backup; a second open applies nothing; the app before 42 refuses a library at 42 (`schema.NewerLibrary`, the one-way step the owner chose; `tests/test_migrations.py`). At 41 the eight library files each hold a `schema_version` of three columns (counted read-only 2026-12-27). Installing it needs no free space beyond the file's and no order of starting the apps; an old app still running is refused within `RECHECK_SECONDS`, as by every step before it.

**Migration 43 adds `changes.undone_by`** (owner, 2026-12-31: "Record + redo (Recommended)"; docs/plans/door-hardening.md, DC2): who undid a change, so that `undo --by LOGIN` lists the changes a person's session undid and puts them back. One `ALTER TABLE ... ADD COLUMN`, NULL in every row there was, which reads "not recorded"; no backfill. ADDITIVE, `touches` naming no table, and the first step declared with an older writer (`older_writes`): the code before it may go on opening the library, and an undo it makes leaves the column NULL, read the same way. On the live libraries at 42, 1 change of 13,425 in photo_index and the second library together is undone (the second library's; 0 in photo_index), counted read-only 2026-12-31: it reads "not recorded".

### 11. `changes` Table
The journal: one row for each bulk edit applied to the library (`tagpup.store.journal`, in the baseline; ARCHITECTURE.md, phase 7.5). When an undo is refused, and the exception for the rows a change itself inserted, is said once, in that module's docstring ("undo"). A maintenance operation (`tagpup.services.maintenance`) records what it changed here instead of copying the whole library first. A change is applied under the write lock in one transaction, only where every row is still what its plan read, and marked `derived_pending`; a change whose writer writes its own rows is recorded applied in the writer's transaction instead (`journal.record`), and the deleted face pass's was added to in one transaction a photo (its changes stay in the journals), so a folder stopped part-way holds what was committed; the derived data it touched (each photo's people and dates) is then rebuilt and it is marked `applied`. A change a crash left `derived_pending` is finished the first time a process opens the library (`journal.settle_once`, from `schema.ensure`). An undo is the same with old and new swapped, refused when a row is not what the change left, when a newer change touched the same rows, or when `schema_version` has moved on; and (`tagpup.services.journal.why_not`, over `UNDO_CHECKS` and `RETIRED`) a retiring of a model's vectors and the retiring of the old detector's faces the live journals hold are refused, naming the snapshot. The journal is never pruned (it was, after 90 days, until 2026-10-10: no change had ever been; the `pruned` status stays in the table's CHECK and is held by no row).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | The change; `tagpup_cli.py undo <id>` and the pages' History name it. |
| `operation` | TEXT | NOT NULL | What made it: each kind the code makes is a key of `tagpup.services.journal.UNDO_CHECKS` (`sync`, `change settings`, `save photo`, `time shift`, `smart rename`, `rename tag`, `bulk tags`, `set root: <name>`, `migration 40: <its name>` ...), and each kind no code makes any more that a live journal holds is a key of `RETIRED` there (`refresh_rows`, `roots adopt: <name>`, `bulk tags (job 12)` ...); History lists both. |
| `status` | TEXT | NOT NULL, one of `planned`, `applied`, `derived_pending`, `undone`, `failed` (`pruned`, unused; kept in the CHECK, since dropping it would rebuild the table) | Where it stands. `planned`: a change of photo files whose files are not all written yet -- or, with `undone` set, not all put back. `failed`: a change of photo files every file was taken out of again, so nothing was written. |
| `schema_version` | INTEGER | NOT NULL | The migration the library was at when it was made; an undo at another is refused. A migration's change is at the version it made when it recorded rows, and at the one before when it did not, so that it is never undone. |
| `created` | TEXT | NOT NULL | Local time it was made, `YYYY-MM-DD HH:MM:SS`. |
| `applied` | TEXT | | When it was applied. |
| `undone` | TEXT | | When it was undone; NULL while it stands. |
| `undone_by` | TEXT | | Who undid it, written with `undone` in the transaction that sets it (`file_journal.undone_by`, its one writer, called by an undo of rows and the start of an undo of photo files): the login the undo was made as (`tagpup.core.actor.login`: the person signed in at the remote door, or at this PC's local door the home's admin, this PC acting as its owner, as `actor` records since migration 41), or `(this PC)` (`file_journal.UNDONE_HERE`, never a login) for one made as no one (the CLI, a job, a home with no admin). NULL while it stands, and for a change undone before migration 43 or by the code before it: "not recorded". |
| `summary` | TEXT | | JSON: the operation's counts (how many rows of each table it wrote is History's, counted from `change_rows`) -- or, for a change of photo files, how many files ended in each state, and `"faces_follow": true` when the write asked that its photos' faces follow it (`file_changes.FACES_FOLLOW`: a save, a page's or a bulk edit's tags or people), read back by the finish of a settle. Never names. |
| `owner` | TEXT | | The process carrying a change of photo files out, `<host>:<pid>`, while it does; NULL once it is finished, or when an error stopped it. A change owned by a process still running is not settled by another. |
| `actor` | TEXT | | Who made it: the login (case-folded, never the display name) of the person signed in at the remote door (`tagpup.core.actor`), stamped in the transaction that records it (`file_journal.made_by`, its one writer); NULL for this PC -- the local door, the CLI, a job's own thread -- and in every row made before migration 41. History shows the display name the accounts file holds when it is read. |

### 12. `change_rows` Table
What each change found and left, one row per changed column (`tagpup.store.journal`). An update records the columns it changed; an inserted or deleted row records every column. A delete records what it takes with it as deletes of their own: a face's vectors, a photo's faces, vectors, clip frames and suggestions (`journal.CASCADES`); a face's crop is a cache, which no change records (`journal.CACHES`); a photo's people are derived and rebuilt instead, and a tag node with nodes under it is refused. Rows are keyed only by ids SQLite never hands out again (AUTOINCREMENT), so putting a deleted row back cannot meet a newer one.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY | The order the rows were written in; an undo reverses it. |
| `change_id` | INTEGER | NOT NULL, → `changes.id`, INDEXED | The change. |
| `action` | TEXT | NOT NULL, `insert`, `update` or `delete` | What was done to the row: tells an insert from an update whose old values were NULL. |
| `table_name` | TEXT | NOT NULL, INDEXED (with `row_key`) | The table: `photos`, `faces`, `tag_taxonomy`, `face_embeddings`, `embeddings`, `embedding_frames`, `suggestions`, `settings` or `faces_detected` (`journal.KEYS`); `face_crops` in a change made before 2026-10-27, a cache since and not read, by an undo or by History (`journal.CACHES`, `journal.NOT_CACHED`). |
| `row_key` | TEXT | NOT NULL | The row's key as a JSON list, `[123]` or `[123, "<model>"]`. |
| `column_name` | TEXT | NOT NULL | The column. |
| `old` | (none) | | The value before, as SQLite stored it: an integer, a real, text or a BLOB. No declared type, so nothing is converted. NULL for an insert. |
| `new` | (none) | | The value after; NULL for a delete. |

### 13. `settings` Table
The library's settings (`tagpup.store.settings`, `tagpup.services.settings`, in the baseline; ARCHITECTURE.md, phase 7.6): the CLIP model its vectors are made with, the face-detection thresholds, Suggest's candidate words and the rename format. Each is declared once, in `tagpup.core.validation.SETTINGS`: its type, range, default, whether it is locked and what changing it does, and its info text, which the settings dialog is made from. Written only through the journal, so each change is a row of `changes` and can be undone. A new library is stamped with the defaults (`stamp settings with the defaults`), or with the settings of the library it replaces (`stamp settings from the library it replaced`); a library with no settings stamped yet is stamped once, the first time its settings are read (`tagpup.runtime.library_settings`), with the defaults. A `config.ini` is not read (a journal may still hold a `stamp settings from config.ini`, made before that stopped; it is still not undone). A setting a library does not hold reads as its default. Where the libraries are is not a setting: `data/` in `TAGPUP_HOME`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `key` | TEXT | PRIMARY KEY, NOT NULL | The setting, `<section>.<key>` as config.ini named it: `model.name`, `faces.model`, `candidates.tags`, `renaming.format`, `library.roots`, `library.ignored` ... A name, not an id: a row put back under it is that setting again (`journal.NAMED`). |
| `value` | TEXT | NOT NULL | Its value as text, as the validator reads it (`true`/`false`, `0.85`, `0.6, 0.7, 0.7`). A `paths.exiftool` row an older version stamped is left in place, neither read nor written (DECISIONS 2026-12-07, THE EXIFTOOL SETTING IS GONE); an empty `model.force_image_size` the model's own size. `library.roots` and `library.ignored` are folders, one a line; in a library that holds a root (`roots`) a folder under it is held as its row, `@pictures/2024` (and so are the old and new values of the journaled change), and read and shown as this machine's path. A stamp writes every setting but `library.roots`: a library has no roots until the owner sets them. Setting the roots adds the folders under a new root holding photos and no indexed photo to `library.ignored` in the same change. A row whose key is no longer declared (`library.reread_resized_pictures`, until 2026-10-10) is kept and ignored. |

### 14. `change_files` Table
The photo files a change writes, one row each (`tagpup.store.file_journal`, `tagpup.services.file_changes`, in the baseline; ARCHITECTURE.md, phase 7.5). A batch of file writes cannot be one transaction, so each file carries its own state, as dpkg's packages do: the plan -- every file's fields before and after -- is committed first, `planned`; a file is marked `writing` before it is written and `done` in the transaction that records its row (`photos.follow_fields`, or `photos.move_rows_in` for a rename), and the change is `applied` once every file is done or a conflict. A file found holding neither what the plan read nor what it was to hold is a `conflict`: reported, never overwritten. The first time an entry point opens a library, before its first write (`tagpup.runtime.settle_before_writes`; the web server on a thread of its own), and before each change of photo files, a file a crash left `writing` or `planned` is settled by what it holds: the before, written again; the after, marked done and its row recorded; neither, a conflict. An undo writes each file still holding its after back to its before through the same states, `undone`, and refuses, by photo id, a file that does not.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | The file of the change, in the order planned. |
| `change_id` | INTEGER | NOT NULL, → `changes.id`, INDEXED | The change. |
| `photo_id` | INTEGER | | The photo's row when the plan was made, which reports name the file by; NULL for a file without one (one moved aside by Smart Rename). |
| `path` | TEXT | NOT NULL | The file, as `photos.path` holds a path (native, or `@<root>/...` in a library with a root); for a rename, its name before. A change recorded before the library was adopted by a root holds native paths, and the journal converts them as it reads them. |
| `new_path` | TEXT | | A rename's name after, held as `path` is; NULL for a change of fields. |
| `fields_before` | TEXT | NOT NULL | JSON: what the file held of each field the change writes, `{"XMP:Subject": ["Beach"], ...}`, a field it did not hold `[]`. For a rename, the file's `size` and `mtime_ns`, which renaming does not change and which find it under either name. Can name people. |
| `fields_after` | TEXT | NOT NULL | JSON: what it is to hold, in the same form. |
| `state` | TEXT | NOT NULL, one of `planned`, `writing`, `done`, `conflict`, `undone` | Where the write of this file stands. |
| `note` | TEXT | | On an `undone` file, `file_journal.HELD_AGAIN`: a put back (`undo --by --apply`) found it holding what the change gave it already, so it is put back and never read for it again. Else why a file is a conflict: changed outside since it was read, could not be read or written (the writer's error), not undone; `file_journal.PICTURE_CHANGED`, a settle, an undo or the index's bake whose two writes of the file each changed its picture's bytes (each new file discarded, the file as it was; the doctor counts them, `checks.files_whose_picture_changed`). The notes the doctor counts are `file_journal.NOTES`, read with the patch records kept outside `writing` in one scan of `change_files` (`file_journal.noted`: one SCAN of `change_files`). A file of the index's bake that ends a conflict noted one of `NOTES` keeps its change, `applied` and listed by no history, while its other files -- done, or a conflict of another note -- are erased (`file_journal.finish`; owner, 2026-11-03). |
| `stamp` | TEXT | | JSON `[mtime, size]` of the file just before its write, recorded as it is marked `writing`: settling a write a crash stopped carries the photo's vectors over it. NULL for a rename, and for a file not written yet. |
| `patch` | TEXT | | JSON: the byte ranges an in-place patch of the file writes, recorded with `patch_before` before the patch writes a byte (migration 37; `file_journal.save_patch`, from the in-place writer, `tagpup.files.in_place`): `{"v": 2, "size": the size before, "size_after", "ranges": [{"at", "len", "after": the new bytes, base64}], "stale"}` (only the last range may run past the old size: a clip's XMP box appended or grown at the end, DECISIONS 2026-11-05; a v1 record, which an earlier TagPup saved, is settled as a conflict): the bytes the patch changes and no hash of the others (`tagpup.files.in_place`; DECISIONS 2026-11-03, AN IN-PLACE PATCH CHECKS ONLY THE BYTES IT CHANGED). Only while the row is `writing`; NULL for a write that is not a patch (a rewrite of the whole file). |
| `patch_before` | BLOB | | The bytes those ranges held inside the old size, saved before the patch: what settling a patch a crash stopped puts back. Erased when the row leaves `writing`: a crash record, not a second undo (the undo writes `fields_before` back). Selected only by `file_journal.patch_of` (settling a patch, and verifying one before `done`), never by a listing (`_FILE_COLUMNS` leaves both out). With the record (`patch`), at most `file_journal.PATCH_CAP`, 1 MiB. The doctor counts a row holding a record though not `writing` (`checks.patch_records_outside_writing`, none by every mark; one scan of `change_files`). |

### 15. `job_runs` Table
The runs of each recurring job (`tagpup.store.job_runs`, `tagpup.jobs.recurring`, in the baseline; ARCHITECTURE.md, phase 8): the snapshots, the daily sync, the picture review and the deleted photos (TagPup's bin emptied of what it kept past its days); and the runs of other work recorded the same way: an index, Name faces, a change of a root's location, the syncs, the owner's Empty of TagPup's bin. Any TagPup process that runs the recurring jobs -- the web server, and the CLI when it runs one; the MCP server runs none -- runs what is due, so what is due and who is running it are read from here: a job is due when its last run that ended started a period ago or more (a missed period runs once, not once for each missed), and a run is claimed by inserting its row `running` in one IMMEDIATE transaction, so two processes never run one job for one library at once. A `running` row whose owner has ended is marked `abandoned`, and the job claimed over it. The last 50 runs of each job are kept. Written outside the journal: a run is a record of work, not an edit to undo. A bulk edit by photo id was a job until 2026-10-11 and recorded its run here as `bulk edit` (`what`, `state`, `job`, `total`, `done`, `changed`, `unchanged`, `skipped_missing`, `skipped_damaged`, `errors`; no tag or person is named); it is a request now and records no run, and the rows an older version wrote stay (the Activity page lists them as it lists any run). A change of a root's location records its work here too, as `change location of root <name>` (`tagpup.services.roots_location`): the run's counts are numbers, and its `changed.what` -- a sentence, "moved root pictures to <place> (was <place>)" -- is what the Activity page's timeline shows for it; it is refused while any run of the library is `running`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | The run. |
| `job` | TEXT | NOT NULL, INDEXED with `library` | The job's name: the recurring jobs `snapshots`, `sync`, `picture review` and `deleted photos`; `index` (`job_runs.INDEX`), `name faces`, `change location of root <name>`, `bin emptied` (`job_runs.EMPTIED`, the owner's Empty of TagPup's bin: who in `actor`, its counts in `changed` and `note`); `sync-whole` and `sync-folder`, the syncs (section 16); and `prune-journal`, `bulk edit` and `assign faces` in rows an earlier version wrote. |
| `library` | TEXT | COLLATE NOCASE | The library's name the run was for, compared without case as its file is found (`--db harbour` is `Harbour.db`); NULL for a job not run per library. |
| `started` | TEXT | NOT NULL | When it began, local time `YYYY-MM-DD HH:MM:SS`, as the journal's times. |
| `finished` | TEXT | | When it ended; NULL while running. |
| `outcome` | TEXT | NOT NULL, one of `running`, `done`, `failed`, `abandoned` | `failed`: the service raised, refused or reported an error; `abandoned`: its process ended before it finished. |
| `changed` | TEXT | | JSON counts of what it changed, from the service's Result: `{"attempted", "changed", "skipped", "errors"}` and the numbers among its details (a snapshot's `bytes`). No names or paths, but for the folders to review a `sync-whole` keeps (`review`, section 16). |
| `owner` | TEXT | | While `running`, the process running it, `host:pid:start` as `changes.owner` names one; NULL once it ended. |
| `note` | TEXT | | Why it failed or was abandoned, for the Activity page's own use; can name a path, so never sent to a page. |
| `parent` | INTEGER | INDEXED (`idx_job_runs_parent`) | The run of the same library that queued this one, its `id`, from the innermost run tag the claiming thread holds (`tagpup.core.runs.parent_run`); NULL for a run nothing queued, and in every row written before migration 36. |
| `heartbeat` | TEXT | | When it last said how far it got (`tagpup.services.job_runs.progress`), local time `YYYY-MM-DD HH:MM:SS`; NULL until it first did. |
| `actor` | TEXT | | Who started it, as `changes.actor`: the login of the person signed in at the remote door when it was claimed or recorded in their request's thread (`job_runs.claim`, `record_sync`, through `file_journal.made_by`); NULL for this PC, a scheduled run, a run claimed on a queue's own thread (an index), and every row made before migration 41. |
| `progress` | TEXT | | While it runs, JSON `{"phase": <one of services.job_runs.PHASES>, "counts": {<name>: <number>}}`: names of lower-case letters, digits and `_`, numbers only (anything else in a run's counts is dropped); never a path or a name. Written by `tagpup.services.job_runs.progress(library, run_id, counts, phase)` only, over `tagpup.store.job_runs.progress`, under the guard `finish` uses (the run is this process's and `running`): at most once every 10 s a run unless its phase changes, and skipped, not waited for, while the library is being written by this process or another (`db.write_if_free`). A run gone (ended, discarded, lost to a restore) is not written, nor is a snapshot at 35 that `snapshots.restore` has put back and not yet migrated (the gap between its write lock and its `schema.ensure`); neither raises. What a job writes into `changed` before its end, waited for and kept if the run is abandoned, is `job_runs.changed_so_far` (naming faces: the job it is, its plan, the change it wrote): its record, not how far it has got. |

### 16. The syncs, as runs of `job_runs`
Each sync that was applied is a finished row of `job_runs` (`tagpup.store.job_runs.record_sync`, `tagpup.services.sync`; ARCHITECTURE.md, phase 8): the job `sync-whole` when it looked at the whole library, `sync-folder` for one folder. They were the table `sync_runs` (until 2026-10-15 a table of its own) until it was folded in. They are not the recurring job `sync`, the daily catch-up, which is claimed and ended as any job: a sync a person or the watcher ran is not one of its runs, so it never makes the catch-up not due. The pages' "last in step" is when the newest `sync-whole` that left the library in step finished (`GET /api/sync`, the MCP tool `sync_state`, the Activity page's Sync card and its timeline's `sync` entries; `tagpup.store.job_runs.last_sync / newest_sync / recent_syncs`). A record of runs, not a change of the library: not journaled, and undoing a sync's change leaves its record. A dry run records nothing, nor does an apply that was refused or whose write failed. A sync of the whole library is always recorded; one of a folder when it found (`new`, `missing`, `moved` or `changed`), changed or queued something, or left the library not in step, or when the newest record says it was not in step (`sync.worth_recording`): the folder watcher syncs a folder each time one settles, and a record of each pushed the daily whole sync out of the old table (500 kept, two of them whole in photo_index). The newest `SYNC_KEEP` (200) of each job are kept, so the folders' never push out the whole library's, and no sync pushes out another job's runs (the last `KEEP_RUNS` of each job are kept) or is pushed out by them.

The columns are `job_runs`'; the run's `changed` is JSON counts and ids, and in a `sync-whole` the folders to review it listed (`review`), the one key that holds paths:

| Key | Description |
| :--- | :--- |
| `in_step` | 1 when it left the library in step with its folders -- nothing new, changed, moved or to remove left over, and no folder it could not look at (a mount under a root not confirmed among them: one not mounted, not answering, or remembered in the mounts file and named by no line of the mount table; the daily `sync` is tried again in an hour, as for a share); a missing file it could not confirm gone (its root not confirmed there, a sync of one folder) does not count -- else 0. Only a `sync-whole` can say the library is in step. |
| `change` | The change of `changes` its rows were written as; absent when it wrote none. |
| `found_<what>` | What it found, as counts: `rows`, `files`, `folders_walked`, `new`, `new_folders`, `review_folders`, `review_photos`, `ignored_files`, `outside_roots_files`, `changed`, `never_stamped`, `read_empty` (rows the index recorded read empty, its reader refusing their file, read again), `to_write`, `unreadable`, `moved`, `moved_faces`, `moved_named`, `moved_changed`, `occupied`, `ambiguous_rows`, `ambiguous_files`, `held_back_folders`, `to_check`, `missing`, `missing_folders`, `to_remove`, `to_remove_faces`, `to_remove_named`, `folders_gone`, `roots_gone`, `not_looked_at` (rows under a folder it could not look at: a share not answering, a listing that failed), `folders_not_looked_at`, `roots_not_recorded` (off Windows, the roots whose mounts no applied whole sync of the library had recorded in the mounts file: held whole, none of their rows removed, counted among `folders_not_looked_at`; not in step; 0 on Windows), `renaming` (rows and files at a name a rename not finished holds, its old, new or temporary name: neither missing nor new until the next start settles it; not in step). |
| `review` | A `sync-whole` that looked at every folder: the folders to review it listed, `[{"path", "photos"}]`, each path as `photos.path` holds one (`@<root>/...` under a root). Absent from a `sync-folder`, from one that found a folder it could not look at, and from the runs before 2026-12-25. Read by `tagpup.store.job_runs.kept_review` alone, which takes it from the sync begun last of those holding one; every other reader of a sync's record is given it without this key. |
| `rows`, `from_files`, `relinked`, `removed`, `removed_faces`, `removed_named`, `queued_folders` | What it changed: the rows the change wrote, `from_files`, `relinked` and `removed` (the rows of files confirmed gone) among them, the faces and named faces the removed rows took with them, and the folders of new files put on the index queue. |

**The mounts file** (`data/mounts/mounts.db`, `tagpup.store.mounts_seen`, made whole and versioned by `store/home_file.py`, version 1; docs/plans/linux-install.md, M1): the home's, never a library's, two tables. `mounts_seen (point TEXT PRIMARY KEY, seen TEXT NOT NULL)`: each mount under a root that an applied whole sync confirmed (Linux; tagpup.files.shares.mounts_under), `point` as `paths.stored` spells it, `seen` the UTC day it was first confirmed (`INSERT OR IGNORE`: two syncs record it once). `roots_recorded (library TEXT NOT NULL, root TEXT NOT NULL, seen TEXT NOT NULL, PRIMARY KEY (library, root))` (M3, #6769): each root of a library (`library` its `Library.file_key`, `root` as `paths.stored` spells it) that an applied whole sync of that library walked and confirmed every mount the table names under it, a root with no mount too, written after its change in the one transaction that records the mounts seen there; a root counts as recorded by its own spelling and its own library alone, never by a folder above it or another library's record. Written by that sync alone, a dry run writing nothing; read by every whole sync, which holds back every row under a remembered point no line of the mount table names now, and, off Windows, every row under a root with no record of its library (the root's very first sync: its rows are sorted and paired, none removed; `found_roots_not_recorded` counts them). On Windows no mount table is read and the file is never written. Which root a point is under is asked at read (`paths.is_under`). A file that cannot be read, or is of another version, removes no row, said in the log. Nothing forgets a point (live: 0).

### 17. `added_folders` Table
The folders the library was asked to add (`tagpup.store.added_folders`): TagPup's Add to <library>, the Faces page's Add Folder, the CLI's `index`. A folder is the library's when it holds a photo directly in it, or when it -- or a folder above it added with its subfolders -- is here: Suggest may start in it before the index has read a photo, and a row is made for a photo as it is used (`photos.ensure_row`). Adding made a row for every photo under the folder instead, tens of thousands for a large tree, which sync then read again. A record of what was asked, not journaled, as indexing is not; removing a folder from the library forgets what was added at or under it.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `path` | TEXT | PRIMARY KEY, compared as paths are (`NOCASE` on Windows) | The folder, as `photos.path` holds a path: native (`paths.stored`), or `@<root>/...` in a library with a root. |
| `subfolders` | INTEGER | NOT NULL | 1 when the folders under it were added with it, which covers every folder below; 0 when the folder alone was, which covers none of them: `index --no-subfolders`, which sync runs for the new files of a folder the library holds. A later add with its subfolders sets it to 1; one without never sets it back. |
| `added` | TEXT | NOT NULL | Local time it was added, `YYYY-MM-DD HH:MM:SS`. |

### 20. `roots` Table
The library's roots (`tagpup.store.roots`; ARCHITECTURE.md, "Roots and machines"): the places the library's photos are held relative to, so that the library does not say where a machine keeps them. A library with no roots holds every path native. A root is set or removed from the pages (`tagpup.services.roots.set_root`, `remove_root`; DECISIONS 2026-12-03): one journaled change, `set root: <name>` or `remove root: <name>`, which inserts or deletes the root's row and converts every path under its place in one transaction (`tagpup.store.roots_convert`), with an undo of its own (`journal.OWN_UNDO`). History still lists the four older changes `roots adopt` and `roots repair-address`, whose undo is refused because they were made below the baseline (schema 32). Each machine says where it keeps each root in `TAGPUP_HOME/machine_roots.json`, which `tagpup.config` reads; a root the machine does not place is refused, with a message naming the file and the line to add, and never read as an empty library. A change made at an older schema is refused only when a migration since could have changed what its rows mean -- one that is not additive, or that touches a table a change can name (`journal.KEYS`); `roots` is not one of them. Not a table the journal keys. One root holds each folder: roots nested with each other (a place under, over or the same as another's) are resolved by the model, the deeper winning, and `roots check` reports a row held under the wrong one.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `name` | TEXT | PRIMARY KEY, NOT NULL | The root's name, 1 to 32 characters of `a-z`, `0-9`, `_`, `-`, lower case: what a path under it begins with, `@pictures/2024/a.jpg`. |
| `address` | TEXT | NOT NULL | The share's own address, `\\photoserver\Pictures\Pictures`: a spelling that names the root, so a path typed as the share's address is under it. May be empty. |
| `added` | TEXT | NOT NULL | Local time it was added, `YYYY-MM-DD HH:MM:SS`. |

### 21. `photo_tags` Table
Each photo's keywords as tag-tree node ids (`tagpup/store/derived.py`; ARCHITECTURE.md, "Phase 9" and "Identity by id"), derived from `photos.tags` and the tree as `photo_people` is, and never written by anything else: `derived.rebuild_all` (the doctor's repair) and `derived.refresh_photos` / `derived.record`, called in the same transaction by every writer of a photo's keywords, path or metadata (`store.photos`: `record_indexed`, `follow_fields`, `move_rows_in`, `ensure_row`; the journal's `_derive`), and by the tree's edits for the photos whose keywords a changed node names (`people.tree_edit`, `journal._derive`: `derived.follow_tree`, `derived.follow_nodes`). Not journaled (`journal.DERIVED`): an undo rebuilds it from the rows it wrote. A keyword is matched to the node whose tag it is, else the node it is without case, with its segments trimmed and `|` and `\` read as `/` (`vocabulary.normalize`), the lowest id when two nodes differ only in case. A keyword that names no node gets no row and **no node is made for it**: the owner's tree does not change by indexing a photo, and `derived.tags_without_a_node` (the doctor's "photo tags with no tree node") says which and how many photos. A bare leaf (`Cora Ingersoll` for `People/Cora Ingersoll`) is such a keyword: it is the people rule's to resolve (`store.people`), not the tree's. "A keyword and everything under it" is the node's id and the ids of the nodes under it, a range on `tag_taxonomy.tag` (`derived.under`: `tag = ?` and `tag >= 'tag/' AND tag < 'tag0'`, two seeks of its unique index, never LIKE), joined to this table by `tag_id` (the library views' keyword source, `store.library_view`). A node renamed or moved keeps its id, so its rows are unchanged and its range follows its new path; a node deleted takes its rows (a trigger, `photo_tags_go_with_their_node`, on any connection) and the keyword is reported, not made again. A photo deleted takes its rows (`derived_go_with_their_photo`). The doctor's `photo_tags_out_of_date` finds a photo whose rows are not what its keywords and the tree give; `tools/doctor.py --rebuild-derived --apply` makes them so.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY (with `tag_id`), FOREIGN KEY | The photo, `photos(id)`, ON DELETE CASCADE. |
| `tag_id` | INTEGER | PRIMARY KEY (with `photo_id`), FOREIGN KEY, INDEXED | The node of the tag tree, `tag_taxonomy(id)`, ON DELETE CASCADE. `idx_photo_tags_tag` is on (`tag_id`, `photo_id`): a tag's photos come out of the index alone. The table is WITHOUT ROWID. |

### 22. `folders` Table
The folder tree of the library's photos (`tagpup/store/derived.py`): a row for every folder a photo is directly in and for every ancestor of one, up to the top of its spelling -- the root (`@pictures`) of a rooted path, the drive or the share of a native one -- so the navigator can draw the tree. A folder with no photo at or below it has no row: it goes with its last photo (`derived.prune`). Derived from `photos.path` and never written by anything else, as `photo_tags`. **`path` is a path column**: the folder in ROW form, as `photos.path` is -- `@pictures/2024/Coast` in a library that holds a root, the machine's native path in one that holds none -- unique and compared without case where the filesystem is, and converted to a native path on the way out (`derived.folder_tree`). A folder's id is kept while the folder is (`AUTOINCREMENT`: never handed out again): a page names a folder by its path. Per-folder counts: the photos directly in a folder are one GROUP BY of `photo_folder`, those in it and below are that rolled up the tree (`derived.folder_tree`), or one range of `photos.path`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | The folder. |
| `parent_id` | INTEGER | FOREIGN KEY, INDEXED | The folder above it, `folders(id)`; NULL for a top. |
| `path` | TEXT | NOT NULL, UNIQUE, COLLATE NOCASE | The folder, in row form (see above). |
| `name` | TEXT | NOT NULL | The folder's own name, to show: its last segment; the root's name for `@pictures`; the drive or share for a native top. |

### 23. `photo_folder` Table
Which folder each photo is directly in (`tagpup/store/derived.py`), derived from `photos.path` and kept with `folders`. There is no `folder_id` on `photos`, which would have been a second migration of every photo row beside the roots one. A photo whose path names no folder has no row. A trigger (`derived_go_with_their_photo`) takes a photo's row with it on any connection; the folders its delete emptied are taken by `derived.prune`, which the deletes call. The doctor's `photo_folders_out_of_date` finds a photo not in the folder its path names, and a folder that holds nothing, whose parent is not the one above it, or that a photo needs and does not have.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY, FOREIGN KEY | The photo, `photos(id)`, ON DELETE CASCADE. |
| `folder_id` | INTEGER | NOT NULL, FOREIGN KEY, INDEXED | The folder it is directly in, `folders(id)`. |

### 24. `search_words` Table
The words a search's words are matched in (`tagpup/store/search_index.py`; docs/ARCHITECTURE.md, phase 9e-1): an FTS5 virtual table, `tokenize = 'unicode61 remove_diacritics 2'`, prefixes of 2 and 3 characters indexed, CONTENTLESS (`content = ''`, `contentless_delete = 1`: the text is not stored, a row is replaced by INSERT OR REPLACE and taken by its rowid). One row for every photo, its **rowid the photo's id**. Derived, never journaled, kept by the store's writes in their transactions (tagpup.store.derived for the photo's keywords, path, metadata and captions; people.rebuild for its people) and taken with its photo by the trigger `search_goes_with_its_photo`. FTS5 keeps it in four shadow tables, `search_words_data`, `search_words_idx`, `search_words_docsize` and `search_words_config`, which nothing but SQLite reads or writes. Read only through `MATCH`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `tags` | TEXT | FTS5 | Each keyword of `photos.tags` as the row holds it, one a line: its path's words and its leaf's. |
| `captions` | TEXT | FTS5 | Each caption and title of `photos.captions`, one a line. |
| `people` | TEXT | FTS5 | The names `photo_people` lists for the photo (keywords and faces, by the leaf rule), one a line. |

### 25. `search_names` Table
The file name and the folders of each photo, for a search's words found inside a name (`tagpup/store/search_index.py`): an FTS5 virtual table, `tokenize = 'trigram remove_diacritics 1'` (any three characters: "0412" in "20190412_1430.jpg"), CONTENTLESS as `search_words` is, its rowid the photo's id, kept and taken with it. Shadow tables `search_names_data`, `search_names_idx`, `search_names_docsize`, `search_names_config`.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `name` | TEXT | FTS5 | The file name (`IMG_0412.jpg`). |
| `folders` | TEXT | FTS5 | Of a root-relative row every folder below the root (`@pictures/2024/Coast` holds `2024/Coast`: the root's name is never a word); of a native row the one folder it is directly in. |

### 26. `faces_detected` Table
The photos whose faces were detected (`tagpup.store.faces_detected`; findings #773): one row for each photo a face detector ran on, faces found or not. A photo in which the index found no face had nothing in the library, so Suggest could not tell it from one never looked at, and detected it again on the graphics card each time (10,732 of photo_index's 68,324 photos have no face row, counted 2026-10-04). Written by the indexer (`faces.record_batch`) and by Suggest (`faces.record_detected`) for every photo they detect -- not for a detection that failed (`tagpup.ml.scrfd_adaface.NotDetected`); read by Suggest before it detects, under the detector it would run (other face settings detect again). A photo indexed before the table existed has no row and is detected once more, by the next Suggest that looks at it: nothing in the library proves the index detected a photo's faces (`index --skip-faces` makes vectors without, and Suggest makes vectors too). No foreign key and no trigger: a row whose photo is gone is read as none, so deleting a photo takes nothing the journal must account for. Not journaled, as indexing is not.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY | The photo (`photos.id`). No foreign key: a row whose photo is gone is read as none. |
| `detector` | TEXT | NOT NULL | The detector that ran: its settings as JSON with sorted keys, the face model's key alone (`{"model": "scrfd-adaface"}`, `tagpup.core.validation.face_detector`). The rows under MTCNN's settings were deleted 2026-10-28 (`delete-old-detector-rows`, changes 4871 / 371 / 1235). |
| `mtime` | REAL | | The file's modified time when it was recorded. Kept, not compared: a metadata write changes it and not the picture. |
| `size` | INTEGER | | The file's size then, in bytes. |
| `found` | INTEGER | NOT NULL | How many faces it found. |
| `at` | TEXT | NOT NULL | Local time it was recorded, `YYYY-MM-DD HH:MM:SS`. |

### 27. `face_embeddings` Table
Each face's vector, one per face model (migration 33, DECISIONS 2026-10-16 and 2026-10-18): `faces` keeps a face's identity, and another model's vector sits beside FaceNet's until FaceNet's were retired (`retire-vectors`, applied once in each library and deleted 2026-10-25; DECISIONS 2026-10-23: one change holding no rows, its undo refused; the snapshot taken first is the way back). Migration 33 copied every `faces.embedding` here under `mtcnn-facenet` and dropped the column. A reader reads under the library's face model (the `faces.model` setting, `tagpup.store.settings.face_model`, on its own connection); a writer files a vector under the key of the model that made it (`tagpup.store.faces.insert`). The trigger `face_embeddings_go_with_their_face` deletes a face's vectors with the face, whichever connection deletes it; the journal records them with a deleted face (`journal.CASCADES`), so an undo puts them back.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `face_id` | INTEGER | PRIMARY KEY (with `model`), → `faces.id` ON DELETE CASCADE | The face. |
| `model` | TEXT | PRIMARY KEY (with `face_id`) | The face model's key: `scrfd-adaface` (`tagpup.core.validation`; `mtcnn-facenet`'s vectors were retired 2026-10-25). Vectors compare only under one key. |
| `vector` | BLOB | NOT NULL | float32 bytes (AdaFace's: 512, 2,048 bytes). |

### 28. `photo_fingerprints` Table
The fingerprint of each photo's picture (migration 34; `tagpup.store.photo_fingerprints`; docs/PHASE6_DESIGN.md, section 7): one row for each photo, the key of the way it was taken and the hash, which a bake writes into the file and the read side compares (phase 6). A fact about the picture, not a decision and not a copy of the file's fields: not journaled, not a derived table, and nothing an undo of a file change restores. A rotation takes the row away beside the photo's vectors (`tagpup.services.rotation`), in the transaction that marks the file done: the upright decode it hashed has turned. No foreign key and no trigger, as `faces_detected`: a row whose photo is gone is read as none, a photo's id never being handed out again. No doctor check, as `faces_detected`. Written with every write of a photo's vector, in its transaction (`store.embeddings.put`, `put_by_id`, through `photo_fingerprints.follows`: the fingerprint of the decode the vector was made of, or no row), by the index's bake (`tagpup.services.bake_after_index`: `adopt`, and `forget_photos` of the photos it is to write) and by a bake (`tagpup.services.baking`); taken away by the rotation's `forget`. Read by the one rule of whether a photo's vector is still its picture's (`photo_fingerprints.same_picture`): a vector whose stamp no longer describes its file is kept, and stamped again, when the file's decode hashes to this row; with no row it is worked out again.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY | The photo (`photos.id`). No foreign key: a row whose photo is gone is read as none. |
| `key` | TEXT | NOT NULL | The way the fingerprint was taken: `upright-sha256-1`, the sha256 of the upright RGB decode (`tagpup.files.images`). |
| `hash` | BLOB | NOT NULL | The hash's bytes (32 for `upright-sha256-1`). |

### 29. `embedding_frames` Table
A clip's frames 1 to 4 under one photo model (migration 38; `tagpup.store.embeddings`; DECISIONS 2026-11-06): frame 0 is the clip's row in `embeddings`, which carries the stamp, and a clip is matched on its best frame. A frame is valid only beside that row: written with it, in its transaction, by its one writer (`embeddings.put`, `put_by_id`, which delete a vector's frames before writing it again, since INSERT OR REPLACE fires no delete trigger), and taken with it by `embedding_frames_go_with_their_vector`, and with the photo by `embedding_frames_go_with_their_photo`. A clip cut short has fewer than four. A photo has none. Journaled with its photo (`journal.KEYS`, `CASCADES`): a deleted photo's frames are put back by its undo. The doctor counts a frame with no vector under its photo and model (`checks.frames_without_their_vector`).

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `photo_id` | INTEGER | PRIMARY KEY (with `model`, `frame`), → `photos.id` ON DELETE CASCADE | The clip. |
| `model` | TEXT | PRIMARY KEY (with `photo_id`, `frame`) | `embeddings.model_key`, the key of the clip's row in `embeddings` the frame is beside. |
| `frame` | INTEGER | PRIMARY KEY (with `photo_id`, `model`) | 1 to 4, in the clip's order (`embeddings.FRAMES`). |
| `vector` | BLOB | NOT NULL | float32 bytes, as the clip's frame 0. |

---

## Entity-Relationship (ER) Diagram

The relationships between the tables are structured as follows:

```mermaid
erDiagram
    photos {
        INTEGER id PK
        TEXT path UK
        REAL mtime
        INTEGER size
        TEXT tags
        TEXT captions
        TEXT raw_metadata
        TEXT document_id
        TEXT taken
        INTEGER year
        TEXT kind
        INTEGER width
        INTEGER height
        TEXT camera
        TEXT lens
    }
    
    faces {
        INTEGER id PK
        INTEGER photo_id FK
        TEXT box
        TEXT name
        REAL prob
        TEXT name_source
        INTEGER excluded
        TEXT excluded_reason
        INTEGER tag_id
    }
    
    embeddings {
        INTEGER photo_id PK
        TEXT model PK
        REAL mtime
        INTEGER size
        BLOB vector
    }

    embedding_frames {
        INTEGER photo_id PK
        TEXT model PK
        INTEGER frame PK
        BLOB vector
    }

    tag_taxonomy {
        INTEGER id PK
        TEXT tag UK
        INTEGER parent_id FK
        TEXT name
        INTEGER has_face
        INTEGER hidden_from_autocomplete
    }

    photo_people {
        INTEGER photo_id PK
        INTEGER position PK
        TEXT name
        TEXT source
        INTEGER tag_id
    }

    photo_tags {
        INTEGER photo_id PK
        INTEGER tag_id PK
    }

    folders {
        INTEGER id PK
        INTEGER parent_id FK
        TEXT path UK
        TEXT name
    }

    photo_folder {
        INTEGER photo_id PK
        INTEGER folder_id FK
    }

    suggestions {
        INTEGER photo_id PK
        TEXT tags
        TEXT people
        TEXT title
        TEXT raw
        INTEGER before_consensus
        TEXT error
        TEXT model
        TEXT created
    }

    tag_embeddings {
        TEXT tag PK
        TEXT prompt PK
        TEXT model_name PK
        TEXT pretrained PK
        BLOB embedding
    }

    face_crops {
        INTEGER face_id PK
        BLOB jpeg
    }

    face_embeddings {
        INTEGER face_id PK
        TEXT model PK
        BLOB vector
    }

    generations {
        TEXT name PK
        INTEGER value
    }

    schema_version {
        INTEGER version PK
        TEXT name
        TEXT applied_at
    }

    photos ||--o{ faces : "contains"
    photos ||--o{ embeddings : "embedded as"
    photos ||--o{ embedding_frames : "a clip's frames 1 to 4"
    photos ||--o{ photo_people : "shows"
    photos ||--o{ photo_tags : "carries"
    tag_taxonomy ||--o{ photo_tags : "named by"
    photos ||--o| photo_folder : "is in"
    folders ||--o{ photo_folder : "holds"
    folders ||--o{ folders : "parent of"
    photos ||--o| suggestions : "offered"
    faces ||--o| face_crops : "cropped as"
    faces ||--o{ face_embeddings : "embedded as"
    tag_taxonomy ||--o{ tag_taxonomy : "parent of"
```

---

## Use Case & Data Flow Diagram

The following diagram illustrates how different application workflows (CLI commands, Web Server, and Web UI) interact with the database tables.

```mermaid
flowchart TD
    subgraph CLI Commands [TagpupCLI Tool]
        A["python tagpup_cli.py index"]
        C["python tagpup_cli.py cluster-faces"]
    end

    subgraph Web App [Faces Page]
        D["tagpup_web.py (the one server)"]
        E["web/faces/main.js (Web UI)"]
    end

    subgraph DB [SQLite Database: photo_index.db]
        T1[(photos)]
        T2[(faces)]
        T3[(embeddings)]
    end

    %% CLI Indexing Interactions
    A -->|1. Scan filesystem & compute visual embeddings| T3
    A -->|2. Save primary metadata| T1
    
    %% CLI Identity Clustering Interactions
    C -->|3. Read face embeddings & compute DBSCAN clusters| T2
    C -->|4. Resolve identities & write name assignments| T2
    C -->|5. Rebuild the people of the photos whose faces were named| T1

    %% Server & Web UI Interactions
    D <-->|6. Read metadata, images, and diagnostics| T1 & T2
    E <-->|7. Fetch details & post match/unmatch updates| D
```

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 Faces page Spec](SPEC_FACES.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
