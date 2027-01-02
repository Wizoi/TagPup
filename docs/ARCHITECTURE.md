# TagPup architecture

---
[◀ Back to README](../README.md) | [📖 Tutorial](TUTORIAL.md) | [💡 CLI Examples](EXAMPLE.md) | [🖥️ TagPup GUI Spec](SPEC_TAGPUP_GUI.md) | [🎯 Faces page Spec](SPEC_FACES.md) | [🐶 CLI Engine Spec](SPEC_TAGPUP_CLI.md) | [🗄️ Database Spec](DATABASE.md)
---

This is a **map**: what each layer and package owns, the data model on one page, the processes and
apps, and where to look for each concern. It is short on purpose (a session can read all of it).
For new code, this document wins over [DEVELOPMENT.md](DEVELOPMENT.md) (how to work in the code).

| Read | For |
|---|---|
| [INVARIANTS.md](INVARIANTS.md) | The rules whose violation loses data or misleads, each with its owner and the test that enforces it. Review against this. |
| [DECISIONS.md](DECISIONS.md) | The owner's decisions, dated, one line each. Not reopened without a new fact. |
| [findings.md](findings.md) | Open findings. Closed ones are archived in [history/](history/README.md). |
| [DATABASE.md](DATABASE.md) | Every table and column. |
| [history/](history/README.md) | The design logs: each phase's design as built, measurements, review rounds. Read only when asked, or to learn why something is as it is. Every section that used to be here is there, verbatim. |

## Where to look

| A concern | Its owner | Guard |
|---|---|---|
| Opening the database, journal mode, the per-file write lock | `tagpup/store/db.py` | `tests/test_db_access.py` |
| The folders TagPup fills on its own, their sizes, files, oldest item and disk (the Resources tab's Storage): `FOLDERS`, each folder asked of its owner (the holding area `gather_import.holding_folder`, its held files' gatherings `gather_imports.wanted_by` and sizes `holding.room_taken`, uploads `drop.incoming_folder`, backups, cache and audit `core.library.*_folder`, links' pictures `link_tokens.pictures_folder`, the models `photo_models.model_files`, TagPup's bin's kept folders `recycle_bin.deleted_folders` of `photos.kept_roots`), every listing `shares.listing`, kept 5 minutes, one walk at a time | `tagpup/services/storage.py` | `tests/test_the_admin_sees_what_tagpup_keeps_on_disk.py` (I108), `tests/test_tagpups_models_are_where_their_libraries_keep_them.py` |
| Every SQL statement | `tagpup/store/` | `tests/test_layers.py` |
| Schema and migrations (each declares additive or destructive) | `tagpup/store/schema.py` | `tests/test_migrations.py`, `tests/test_schema.py` |
| Bulk edits and migrations recorded, rehearsed, undoable | `tagpup/store/journal.py`, `tagpup/store/file_journal.py`, `tagpup/services/journal.py`, `tagpup/services/file_changes.py` | `tests/test_journal*.py`, `tests/test_file_journal.py` |
| Whether a change may be undone now (the History list, the rehearsal, the undo) | `tagpup/services/journal.py` (`why_not` over `UNDO_CHECKS`, every kind of change by its operation's name) | `tests/test_every_change_kind_has_an_undo_check.py`, `tests/test_journal_undo_refusals.py` |
| A photo path's spelling, comparison and SQL form; the root-relative form; a photo's row id by its path (`store.roots.photo_ids_at`) | `tagpup/core/paths.py`, `tagpup/store/roots.py` | `tests/test_rules_have_one_owner.py` |
| Tags and people taken apart; which of a photo's keywords are tags (`extract_tags`); the person tag | `tagpup/core/vocabulary.py`, `tagpup/store/taxonomy.py` | `tests/test_vocabulary.py` |
| Which copy a keyword, title or caption is read from (XMP's when it holds one, else a clip's QuickTime Title, else IPTC's: `KEYWORD_COPIES`, `TITLE_COPIES`, `DESCRIPTION_COPIES`, `keywords_held`); which text is a photo's title (`title_of`: the Title, else the Description), beside the fields a write sets; grouped names only: what a read asks and records (`METADATA_FIELDS`, `scan_reads`) and every reader's list (and `core/dates.py`'s, `core/photo_meta.py`'s), a bare key an old row holds read by none | `tagpup/core/fields.py` | `tests/test_keyword_fields.py`, `tests/test_metadata_extraction.py`; the guard `tests/test_rules_have_one_owner.py` (`AReaderReadsAFieldByItsGroup`); `tests/test_a_library_read_by_grouped_names.py` |
| A person by the id of their tag-tree node | `tagpup/store/person_ids.py` | `tests/test_person_ids.py` |
| ExifTool: the tests' oracle alone, its process (`ExifToolSession`: a deadline a command, both pipes drained) and the oracle (`Oracle.whole`, the rewrite asked by name) in `tests/oracle.py`, the machine's found by `oracle.installed()` (where its Windows installer puts it, else on PATH; no library names one, DECISIONS 2026-12-07), run by `tools/metadata_check.py` and the tests; nothing under `tagpup/` imports it (docs/plans/metadata-step-x.md, X5). An operation's reads and writes through `opened` -> `Fields` (`read`, `read_one`, `whole`, `write`, `read_back`, `left_as_they_were`; `runtime.fields` for an entry point; `together()` one deadline for a journaled write, a settle or a bake run when a share stops answering, never across ffmpeg): a JPEG's, a PNG's and a TIFF's fields read by the own reader (`in_place.header_held`, `segment_edits.held` / `held_in`), a MOV's, an MP4's and an M4V's by the clip reader in the same open (`clip_fields`; C1 cut 2b; an older clip format refused, `OldFormat`), a file of none of these by its first bytes (a WebP, a BigTIFF, a file of no format) refused, `Unreadable(NOT_A_PHOTO_READ)`, its row stamped when its picture decodes (DECISIONS 2026-12-07); a conversion's reads of a clip: its XMP packet and its moov in one walk (`packet_held`, its pair `packet_given`), and the camera record (`camera_held` of the original's read, `camera_given` of the copy's by the conversion's own Fields, the fields `clip_fields.CAMERA_READ`) `clip_convert.verified` compares; every photo's write the library's, a refusal `Refused(WRITE_REFUSED)` (J3c, P1 cut 2a and 2b) | `tests/oracle.py`, `tagpup/files/field_values.py` | `tests/test_rules_have_one_owner.py`, `tests/test_a_file_of_no_format_the_library_reads_is_listed_and_refused.py` |
| Writing a photo file's fields | `tagpup/files/field_values.py`, `tagpup/services/file_changes.py` | `tests/test_file_journal.py` |
| A patch in place: a JPEG's EXIF, IPTC and XMP segments rewritten at their old lengths when a journaled write's fields fit, the segments made by the own writer (`in_place.patch_jpeg`, from `field_values.write` only), its record saved before its first byte (`file_journal.save_patch`), a file it was writing settled by its bytes (`in_place.held`, `put_back`; `file_changes._by_bytes`) and verified before done by the bytes it changed alone (`_verified`); where the change does not fit, the library's rewrite: the header laid again (`segment_edits.new_file`), the new file written beside the photo at the scratch name (`in_place.scratch_of`, `<photo>_exiftool_tmp`, the name kept so a scratch an older version left is still settled by `file_changes.removed_scratch`; one in the way `in_place.ScratchInTheWay`, one written in the last minutes `written_lately`) (`in_place.rewrite`, bounded, one rewrite of a JPEG, a PNG and a TIFF given splices, refused when they overlap), then checked and moved (`field_values._rewritten`, `_landed`; a photo whose bytes outside its picture changed meanwhile is not written over); a PNG's and a TIFF's write is that rewrite alone, never a patch (`segment_edits.new_png`: each field chunk replaced where it stands, one it lacks laid before the first IDAT, P1 cut 2a; `segment_edits.new_tiff`: each value laid where the old lay when it fits, else appended, every strip and every value no write names where it lies, P1 cut 2b); what it refuses is `Refused(WRITE_REFUSED)` with its sentence, nothing written and its write starting no ExifTool (J3c), ExifTool writing a photo only as the oracle's write (`tests/oracle.py` `Oracle.rewrite`, metadata_check's other side and the tests'; it reads nothing of the product's); an extended XMP is kept byte for byte, two EXIF segments each written, of two APP13 the one holding the IPTC block (J3b); an XMP packet grown past its 64 KB segment split as ExifTool lays one (`xmp_packet.split`), and the XMP packet an EXIF's IFD0 holds given the APP1 packet's changes in the same patch or rewrite, which ExifTool's own write leaves stale (`segment_edits._ifd0_packet`; J3b-2) | `tagpup/files/in_place.py`, `tagpup/store/file_journal.py`, `tagpup/services/file_changes.py` | `tests/test_a_crash_part_way_is_settled_at_the_next_start.py`, `tests/test_a_photo_patched_in_place.py`, `tests/test_a_file_holds_what_exiftool_kept.py` (`APhotoIsRewrittenByTheLibraryBesideItself`) |
| The bake the index writes after it records a folder (each photo `baking.plan_photo` marks ToBake, the folder one internal change of `write_fields`, listed in no History and erased once finished, but for a file that ended a conflict the doctor counts (`file_journal.NOTES`), kept for it; the index's rows win), and a photo's identity: its XMP DocumentID minted once into a photo that decoded in full and holds none: beside its bake whether or not the index recorded it this run, alone (its bake current) only into one the index did (`_minted`, DECISIONS 2026-11-27); nothing written into a photo that may be an incomplete copy (`_incomplete`, #407) | `tagpup/services/bake_after_index.py` | `tests/test_the_index_writes_the_bake.py`, `tests/test_no_writes_to_damaged_photos.py`, `tests/test_photo_identity.py` |
| An XMP packet's owned properties read and edited as text, every other byte kept, paid for out of its padding; what it does not wholly understand refused (`xmp_packet.read`, `edit`); what an edit built checked, strict, before a byte of it is written, a packet that fails it no write (`xmp_packet.checked`, Q10; its one caller `segment_edits`) | `tagpup/files/xmp_packet.py` | `tests/test_xmp_packet_edits_what_it_owns.py` |
| An EXIF block's nine owned fields read and edited in place, every other byte and offset kept, a longer value paid for out of the slack after the last byte an IFD points at, grown only at its end when asked; IFD0's table, outgrown by a new entry where data follows it, moved whole (the TIFF header's offset the one pointer changed); what it does not wholly understand refused (`exif_block.read`, `edit`; its layout `containers.exif_tiff`, `maker_note`; its one caller `segment_edits`) | `tagpup/files/exif_block.py` | `tests/test_exif_block_edits_what_it_owns.py` |
| An APP13 body's owned IPTC datasets (title, keywords, caption) read and edited, every other dataset and resource kept (the IPTCDigest left stale), the dummy resource keeping the length when the change fits; bytes it does not lay (a resource not 8BIM, bytes after the last resource or the last whole dataset) kept byte for byte, what it does not wholly understand refused (`iptc_block.read`, `edit`; its layout `containers.photoshop_resources`, `iptc_records`, `pad_resource`; its one caller `segment_edits`) | `tagpup/files/iptc_block.py` | `tests/test_iptc_block_edits_what_it_owns.py` |
| A journaled write's values made into a JPEG header's new EXIF, XMP and IPTC bodies, each field where `fields.EDITED_AS` puts it, a keyword, title or caption save in XMP alone while XMP keeps a value (the other copies answered stale, `fields.XMP_ONLY`); else None, the write a rewrite: `segment_edits.new_file` lays the header again, a segment grown or an IPTC block made, an IFD0 entry made (IFD0's table moved), a NUL XMP segment given a blank packet, the MPF's offsets moved by what grew before them; a `containers.Refusal` when the write is none of the library's, refused with its sentence (`segment_edits.new_header`, `new_file`; the one caller of the three editors) | `tagpup/files/segment_edits.py` | `tests/test_segment_edits_choose_what_to_write.py`, `tests/test_the_block_editors_have_one_caller.py` |
| A disk running low: the floor and its one judgment (`resources.DISK_FLOOR`, `disk_low`), the disks the server's watch looks at handed in by its start (`runtime.watched_disks`: the home's alone; TagPup's bin asks at a delete when its cap would be passed), the `disk` state it writes after each look's sample (`jobs/resource_watch`), told by `services/resource_health` (`WARNED[records.DISK]`) in Needs attention | `tagpup/core/resources.py`, `tagpup/jobs/resource_watch.py`, `tagpup/services/resource_health.py` | `tests/test_a_disk_running_low_warns_the_admin.py` |
| The public address watched: where the install has one and it is not closed, the server's watch asks it every few minutes (`https_json`), and three looks unanswered in a row tell the phone once (`resource_health.PublicAddress`; wired by `tagpup_web.public_address_looks`) | `tagpup/jobs/resource_watch.py`, `tagpup/services/resource_health.py` | `tests/test_the_owner_hears_the_public_address_went_dark.py` |
| A phone alert: every kind and its one sentence, at most one integer (`alerts.KINDS`, `tell`), each kind's budget an hour and a day, the server's one sender (`alerts.Sender`, `runtime`'s `PHONE_ALERTS`) through `https_json`; the ntfy settings beside the accounts file, written only by the server through `/api/alerts/*` (this PC's own browser) that the CLI's `alerts` asks; resource warnings told once each (`resource_health.tell_new`, `runtime`'s `RESOURCE_WARNINGS_TOLD`) | `tagpup/services/alerts.py`, `tagpup/services/resource_health.py` | `tests/test_the_owners_phone_is_told_in_one_plain_sentence.py` |
| The public address's switch: closed, its one sentence (text/plain, at most 200 printable characters) to every request there before any accounts read (`auth.Door._remote`), one stat a request (`accounts.public_address_closed`, asked again inside the write of every new session, so one already past the door opens none), a file that cannot be stat'ed closed; the file beside the accounts file written first, then the one accounts write ending every session opened there and recording the event (`accounts.public_address_switched`), run again at a start (`settle`); opened by the event recorded, then the file removed, the admin at the private address confirming first; written only by the server through `/api/activity/public-address/*` (Admin; the CLI's `public-address`) | `tagpup/services/public_door.py` | `tests/test_the_owner_closes_the_public_address.py` |
| Child processes (`start`, `run`, `kill_tree`, `is_alive`; a child's words with its command's files named "<file>", `unnamed`: ffmpeg's, the oracle's ExifTool's) | `tagpup/core/processes.py` | `tests/test_processes_single_owner.py` |
| A process's math threads: OpenBLAS's (numpy's, faiss's, scipy's), which reserve a buffer a thread as they load, set in the environment before numpy loads, first in each entry point (`math_threads.use`: the MCP `LOOKING`, one; the server and the CLI `WORKING`, four), a number the owner set kept, a child started through `processes` given its parent's; torch's threads and FAISS's OpenMP left as they are | `tagpup/core/math_threads.py` (called by `tagpup_web.py`, `tagpup_cli.py`, `tagpup/mcp/__main__.py`) | `tests/test_each_program_commits_only_the_math_threads_it_uses.py` (I57) |
| The indexer's progress on its pipe: typed facts (`kind`, a sentence, whole-number counts), one `@tagpup ` JSON line each in ASCII, said only when the server asks (`TAGPUP_PROGRESS_LINES`; by hand the CLI prints a person's words), read as values, never scraped from text | `tagpup/core/progress_line.py` (said by `tagpup_cli.py`, heard by `tagpup/services/indexing.py`) | `tests/test_index_progress_end_to_end.py`, `tests/test_an_index_reads_a_bake.py` |
| ffmpeg: where it is (`config.locate_ffmpeg`), the prerequisite check (`config.ffmpeg_problem`: the server, `tagpup_web.py --check`, the launcher's `starts`, the CLI's `index`, `thumbs warm` and `sync --apply` refuse to start without it; an install says so), a video's frames and poster, and its streams' codecs; what a clip needs before a browser plays it (`convertible.plan_for`: NOTHING or REENCODE, `/api/clip/convert-plan`) | `tagpup/config.py`, `tagpup/files/video_frames.py`, `tagpup/files/convertible.py` | `tests/test_frames_of_a_video.py`, `tests/test_ffmpeg_is_a_prerequisite.py` (I11), `tests/test_what_a_clip_needs_to_play.py` (C8) |
| A clip's thumbnail: its poster frame (the middle frame) through ffmpeg, kept in the thumbnail cache as a photo's is, by id through `/api/photo-thumb` and ahead by `thumbs warm`; ffmpeg found by the entry point and passed down (`find_ffmpeg`; a prerequisite, so missing only when uninstalled while the server runs: a placeholder), at most `thumbs.POSTER_RUNS` runs at once in a process, each within `thumbs.POSTER_SECONDS` (`thumbs.WARM_POSTER_SECONDS` in `thumbs warm`) | `tagpup/services/thumbnails.py`, `tagpup/files/thumbs.py` (`poster`) | `tests/test_a_clip_shows_its_poster.py` (C9) |
| A clip matched on its best frame by a search and Suggest's neighbours: its frames 1 to 4 (`embedding_frames`, read by `store.photos.frame_vectors`) are vectors of the index under the clip's id, FAISS is asked for k x `search.CLIP_PICTURES`, and each photo is answered once at its nearest vector, ties by id; `indexed` counts photos, `index.ntotal` vectors | `tagpup/core/suggesting.py` (`best_frame`), `tagpup/services/search.py` (`PhotoIndex.search`) | `tests/test_a_clip_is_matched_on_its_best_frame.py` (V3) |
| The graphics card, one process at a time | `tagpup/ml/gpu.py` (turns through `tagpup/runtime.py`) | `tests/test_gpu_single_owner.py` |
| Models built once, from a library's settings | `tagpup/runtime.py` | `tests/test_gpu_single_owner.py` |
| The photo models TagPup knows: each one's zero-shot word cut and whether a library may force an image size (`tagpup/ml/photo_models.py`, no torch); SigLIP 2's tokenizer (`tagpup.ml.clip.HubTokenizer`, `tokenizers` alone from the model's `tokenizer.json`, the same ids as open_clip's on 5,086 prompts); the readiness gate on a photo-model switch (`settings.photo_switch_on`, also asked of an undo: refused while more than `UNPASSED_SHARE_ALLOWED`, 5%, of the photos hold no vector under the new key; the faces switch's rule until 2026-10-28, when a face-model switch stopped counting: FaceNet is refused, `settings.NOT_FACENET`) | `tagpup/ml/photo_models.py`, `tagpup/ml/clip.py`, `tagpup/services/settings.py` | `tests/test_switching_a_librarys_photo_model.py` (V12) |
| Another photo model's vectors made beside the library's (`embed-photos`: resumable by what `embeddings` holds under the new key, never read until the switch, a photo removed meanwhile given no row back) and the switch itself (`set-photo-model`: the settings' one journaled change, through the gate above) | `tagpup/services/photo_reembed.py` | `tests/test_making_a_new_photo_models_vectors.py` (V13) |
| The vectors and Suggest's words of the photo models a library is no longer on, retired after the switch (`retire-photo-vectors`: refused while the own key does not cover the photos, one rowless change a key whose undo is refused, the walk by rowid `walk_vectors`) | `tagpup/services/retire_photo_vectors.py` | `tests/test_retiring_the_old_photo_models_vectors.py` (V14) |
| A library's settings; where the libraries are | `tagpup/services/settings.py`; `tagpup/config.py` | `tests/test_config_single_owner.py` |
| What may be set (one rule per kind of input) | `tagpup/core/validation.py`, `web/common/validate.js` | `tests/test_validation.py` |
| A face detection's name (the settings it is told apart by: `validation.face_detector`; `services.faces.detector_of` for a model made, `detector_named` from the settings with no model made) | `tagpup/core/validation.py`, `tagpup/services/faces.py` | `tests/test_service_faces.py` |
| Whether a photo's vector is still its picture's (the stamp trusted; else the decode's fingerprint against its row: the same picture keeps and restamps, no model; else worked out again), asked by sync's pictures to check, the index and a bake's plan; the row goes with every vector written (`store.embeddings.put`/`put_by_id` record the fingerprint they are given, or forget the row) | `tagpup/store/photo_fingerprints.py` (`same_picture`, `follows`) | `tests/test_sync.py`, `tests/test_a_bake_is_planned_from_the_library.py`, `tests/test_an_index_reads_a_bake.py` |
| Which photos the index owes work, and why (no vector under the library's photo key, a vector whose stamp does not describe its file, a current vector with no fingerprint row (its file the bake's to write), never examined for faces by the library's detector, named with no model made by `services.faces.detector_named`): one answer, asked by sync's look (what it queues and counts, `to_check` and `owed_*`; while any is owed the library is not in step) and by the index's start (`search.PhotoIndex.owed`, then `current`); the library's settings on the caller's connection are `services.settings.on` | `tagpup/store/photo_fingerprints.py` (`owed`) | `tests/test_sync.py` (APictureToCheck), `tests/test_index_startup_reads.py` (TheWorkTheIndexOwes) |
| Derived tables (`photo_tags`, `folders`, `photo_folder`, the search words) | `tagpup/store/derived.py`, `tagpup/store/search_index.py` | `tests/test_derived_writers.py` |
| Who is who (clustering, a face's name looking wrong; the one gallery of who a face looks like, `clustering.FaceRows.likeness` / `likeness_of`, each face's photo and year from `store.faces.eras_of`) | `tagpup/core/clustering.py`, `tagpup/services/identities.py` | `tests/test_rules_have_one_owner.py`, `tests/test_face_values_have_one_owner.py` |
| Keeping a library in step with its folders | `tagpup/services/sync.py`, `tagpup/jobs/watching.py` | `tests/test_sync.py` |
| A folder renamed outside the apps | `tagpup/services/sync.py` (pairs the files by name, size and modified time, a file renamed in its folder by folder, size and modified time, then DocumentID or the preserved name, read only from the new files that could pair a row left, `relink_photos.could_pair`; what is left unpaired is removed by a whole sync whose root is confirmed there and whose second walk finds it gone too, undoably: DECISIONS 2026-10-28) | `tests/test_sync.py` |
| Roots (where a library's folders are, per machine) | `tagpup/services/roots*.py`, `tagpup/store/roots_check.py`, `tagpup/config.py` | `tests/test_roots*.py` |
| Setting a root on a library, removing one (the one change that converts a library's paths, journaled, undone as one): `services/roots.set_root`, `remove_root`; whether a root may be kept at a folder: `roots.placeable` (also asked by `libraries.create(db_path, root=(name, folder))` before it writes anything); which root holds a folder, for the pages: `roots.placer` | `tagpup/services/roots.py`, `tagpup/store/roots_convert.py` (the conversion, its dry run `preview`, and its own undo `journal.OWN_UNDO` / `LATER_OWN`) | `tests/test_setting_a_root.py`, `tests/test_making_a_library_with_a_root.py`, `tests/test_adding_a_folder_says_its_root.py` |
| The Roots dialog (list, add, remove, Change location) and its routes, on both pages; New library's root field | `tagpup/web/roots_routes.py`, `web/common/roots-dialog.js`, `web/common/new-library.js` | `tests/test_setting_a_root_from_either_page.py`, `tests/frontend/roots-dialog.test.mjs` |
| The library views (grid, navigator, search) | `tagpup/services/library_view.py`, `tagpup/store/library_view.py`, `web/tagpup/` | `tests/test_library_view.py`, `tests/frontend/` |
| A backfill's time clusters offered as folders at its Save (`gather_clusters.suggest`: every dated candidate of a backfill's, none of a gathering of a folder (the owner, 2026-12-19), cut where more than `GAP` passes with nothing taken; offered with at least `FEWEST_ITEMS` or from `FEWEST_PEOPLE` people, a person once however many ways they sent in; to the folder of an event's shape, at most `EVENT_DAYS` days, whose days hold the cluster's, of two the one taken nearest its times, then the narrowest, read for every cluster at once by `store.library_view.folders_taken_within`, the one reading of a folder's dates Recent shares; the sentence in the gathering's zone) | `tagpup/services/gather_clusters.py` | `tests/test_a_backfills_events_are_offered_folders.py` (V52) |
| The Folders tab's disk: a library with roots starts from them, a branch opened is read from the disk with each folder's mark (`/api/library/folder-children`, `tagpup/services/folder_marks.py`) and merged with the library's tree by `pathKey` (`web/tagpup/navigator-model.js` `mergeDisk`, `FOLDER_SAID`; `navigator.js` `readListing`); a library with no roots keeps the library's tree | `tagpup/services/folder_marks.py`, `web/tagpup/navigator-model.js`, `web/tagpup/navigator.js` | `tests/test_the_folders_tab_lists_the_disk.py` (V40), `tests/frontend/scenario-opening-folders-on-disk-in-the-folders-tab.test.mjs` (V41) |
| A page's request, its DOM output | `web/common/api.js`, `web/common/dom.js` | `tests/frontend/` |
| Updating a running server | `tagpup/launcher.py`, `tagpup/web/lifecycle.py` | `tests/test_launcher_hands_over.py`, `tests/test_install_hands_over.py` |
| A release's checks and unpacking, an environment per lock, the one install of a release (`deploy/install.py`: the update's and `install_app.py --release`'s), machine.json; the host under the service (`deploy/host.py`, `scripts/install_app.py --service`), which installs the release `scripts/Install-TagPup.ps1` dropped in the tools folder | `tagpup/deploy/` | `tests/test_a_release_is_installed_whole.py` |
| Which files are checked by every guard | `tests/shipped_sources.py` | |

## Why change

On 2026-09-23 TagPup was organized by program: a TagPup server (`scripts/tagpup_server.py`, 4,088 lines), a TagTuner server (`scripts/tuner_server.py`, 5,326 lines), a CLI, a desktop runner, and 28 more modules in `scripts/`. Each carries its own copy of what a photo library is and does. On 2026-09-23:

- The two servers held 215 SQL calls and 74 routes, and 51 function names were defined in both. Eight TagTuner routes were never called by its own page; only tests reached them.
- ExifTool was opened from 22 places, images from 10 (with different orientation handling), and `config.ini` was read in 26.
- The database mixed copies of file metadata, decisions that exist nowhere else, and derived data, without saying which is which. `photos.people` was missing 1,626 names across the two libraries.
- A photo's identity was its path, so every rename had to re-point faces, embeddings and suggestions by hand.

Nearly every bug fixed that day had one of four shapes:

1. Many writers, no owner.
2. One fact stored in several places.
3. State cached in one process while three processes write the same database.
4. "Success" meaning "I tried".

Each time the codebase gained a single owner with a guard test (`db.py`, `paths.py`, `tests/oracle.py`, the tag vocabulary), a class of bug ended. This design does that for everything, on purpose, instead of after the fourth bug.

## Principles

1. **One owner per concern.** Every concern (a table, a file format, a rule) has exactly one module that implements it, and everything else calls that module. A guard test enforces each owner.
2. **Three kinds of data, one writer each.**
   - *File copies:* keywords, captions, dates, orientation, raw metadata, DocumentID. The photo file is the truth and the row is a cache of it. Only a read of the file (the indexer, sync) and a journaled write (`store.photos.follow_fields`, in the transaction that marks the file done) write these.
   - *Decisions:* faces, the names people give them, exclusions, the tag tree. They exist only in the database and change only through services.
   - *Derived data:* people lists, embeddings, face crops, the vector index, Identify grids, suggestions, thumbnails. Feature code never writes them. One function rebuilds each, or it is computed on read, and caches are keyed by generation.
3. **A photo has an id.** Rows refer to photos by integer id, and the path is an attribute. A rename is one update.
4. **Every write reports what it changed.** Service functions return a `Result`: changed, attempted, skipped, errors.
5. **Context is explicit.** A `Library` object is passed to whatever needs it. There are no thread-locals and no class-level registries keyed by an implicit current library.
6. **Caches are keyed by library and generation.** Database triggers bump a generation when the data a cache depends on changes, whichever process changes it.
7. **The app you use runs from an installed copy, not the working tree.** Editing code never restarts it.

## Layers

```
   TagPup pages   Faces page               web/: ES modules sharing web/common/
         \            /
   one web server (tagpup.web)     CLI (tagpup_cli.py)  scripts/, tools/
                \                        |                  /
                 +-----------------------+-----------------+
                 |                                         |
                 |                     jobs (tagpup.jobs): queue, status,
                 |                     cancel, worker processes for GPU work
                 v                                         v
        services (tagpup.services): one function per user action; the only writers
                 |
     +-----------+-----------+-------------+
     v           v           v             v
   core        store       files           ml
   rules       SQL         photo files     models
```

Imports only go down:

| Layer | Package | Owns | May import |
|---|---|---|---|
| core | `tagpup.core` | Pure rules: path identity (and a root's row form, `paths.to_row` / `from_row`), a library's name and the files that belong to it (`Library`), the tag vocabulary (leaf, root, person), people derivation, suggestion scoring, clustering decisions; and `core.machine`, the one place the store asks for the machine's map of the roots; and `core.serving`, what a server and the program that started it say to each other, the standard library alone (its exits, `current.txt`, `/api/server` and the wait for it to answer), which the launcher and the host (`tagpup.deploy.host`, which loads no layer) both read | nothing but `core` |
| config | `tagpup.config` | `TAGPUP_HOME` and where the libraries are (its `data/`; a test run nobody gave a home is refused, #5842), which ffmpeg the machine has (and whether it runs: `ffmpeg_problem`, the prerequisite the server and the CLI's index runs check), where this machine keeps each root (`machine_roots.json`, read, and written only by Change location, by setting a root (`roots.set_root`, `libraries.create(root=)`: the map first, `Machine.add`) and by the sandbox; it registers its reader with `tagpup.core.machine` when imported, and `core.machine` imports it itself when asked with none registered, so no entry point has to remember to), and nothing of an old `config.ini`, which no code reads (phase 7.6). A library's settings are its own (`tagpup.services.settings`). Never written by the app (#100) | `core` (to spell and check a root's locations) |
| logs | `tagpup.logs` | Each program's log file in `data/logs/`, each line carrying the runs under way (`tagpup.core.runs`, whose `Paced` says when a long step's next progress line is due: a sync's walk and read, an index's phases, the picture review), and reading them back, bounded, for the Activity page. Set up by entry points | `core`, `config` |
| launcher | `tagpup.launcher` | Replacing a running server with the version being launched (#726): each server's record of where it answers -- its ports, version, and a token, the launcher's authority to drain it -- in the user's own folder (`%LOCALAPPDATA%\TagPup\servers`); and `make_way`, a launcher's: ask the version, drain another, end it once drained or hung -- or idle but not letting go: drains not ended for `IDLE_PATIENCE` while `/api/server` says requests 0 and busy [], never while work runs (DECISIONS 2026-11-19) -- serve; and `hand_over`, an install's: the same `make_way`, opening no page, then the installed version started on the old one's ports (#795); and the few small helpers they share with the installer and the server (json records written whole, `console_python`; `current.txt`, `/api/server` and the server's exits are `core.serving`'s) | `core`, `config`, `logs` |
| resource_records | `tagpup.resource_records` | The machine's resource records (docs/plans/resource-health.md): what each layer's tree used -- sockets, children, handles, the card -- one JSON line a record, one writer a file (`<layer>-<source>-<pid>-<yyyymmdd>.jsonl`), in the user's own folder beside the server registry (`%LOCALAPPDATA%\TagPup\resources`, `TAGPUP_RESOURCES`, moved by a home of its own), kept seven days, bounded; the record kinds | `core`, `config`, `logs`, `launcher` |
| store | `tagpup.store` | The library database: connections and locks, schema and migrations, generations, one repository per table, caches keyed by generation, backups | `core` |
| files | `tagpup.files` | The photo files: reading metadata (the library's own readers), writing keyword, caption and orientation fields (the library's own writer; ExifTool is the tests' oracle alone, `tests/oracle.py`), identities, opening images (upright or as stored), crops and thumbnails; a video's frames, through ffmpeg (`video_frames`) | `core` |
| ml | `tagpup.ml` | Models: CLIP embeddings, face detection and embeddings, the vector index; and the graphics card, one process at a time (`tagpup.ml.gpu`) | `core`, `files` |
| services | `tagpup.services` | One function per user action. The only code that writes. Returns a `Result` | all of the above |
| jobs | `tagpup.jobs` | Background work: queue, status, cancel, persistence, worker processes for GPU work | `core`, `services` |
| deploy | `tagpup.deploy` | Installing a version from a release and keeping it up to date (docs/plans/server-install-and-updates.md): a release found, fetched, checked (its SHA-256, its attestation through `gh`, its members, the manifest inside the zip, each library's schema by `schema.opens`) and unpacked whole (`release`); one Python environment per lock, `envs/<sha256 of the lock>/`, built by uv from wheels alone and only from the lock bytes the checked release.json names, marked ready last (`environments`); the one install of a release, which the update and `install_app.py --release` call, run as the service's account or from a window not elevated (`install.refusal`, the host's judge) (`install`: room, `take` under the install lock, the environment outside it, the version's --check, then the versions and environments no kept version uses removed, never the version current.txt names nor the host's rollback's; it writes neither current.txt nor a launcher); gh and uv run by their full path from PATH's folders, never the working folder (`__init__.program`); this machine's deployment values, `machine.json` in the home, read once and written by nothing, and the variable that says a process runs under the host (its `__init__`, the standard library alone, which the host imports); the host (`host`), which the service runs: it starts the version current.txt names through that version's --check, with an allow-list of variables, starts it again after a crash, rolls an update that does not come up back when the version before opens every library, at a start with nothing running installs the release the installer dropped in the tools folder's `drop\<tag>` (`DROP`) when it is newer than current.txt's, or a repair of it, by that release's own `install_app.py --release --tag` (`host.install_command`), and loads no layer (its files, `host.HOST_FILES`, in a folder of the tools folder's `host\` that the installer alone writes, beside the `start.py` the service runs, which refuses every account but the service's own (`tagpup.deploy.account.refusal`; off Windows its `posix_refusal`) and then runs the newer of that host and the one a version brought, taken whole into a folder of the installed folder's `host\` once that version answers, `host\code.txt` naming it; the server it starts finds uv, gh and ffmpeg by a PATH of the folders of the tools folder the service's XML names, and System32, alone: `host.PROGRAMS`) | `core`, `config`, `logs`, `launcher`, `store`, `services` |
| runtime | `tagpup.runtime` | The composition root: turns the settings an entry point read into the process's long-lived objects -- CLIP and the face models, the per-library job runners -- builds each once, warms the models on a thread, and hands them down as arguments | every layer above but the entry points (`deploy` too: the server's update job is handed to the jobs from here) |
| entry points | `tagpup.web` (`tagpup_web.py` its launcher), `tagpup_cli.py`, `tagpup.mcp`, `scripts/`, `tools/` | HTTP, the command line, the MCP server Claude works through, maintenance and development tools. Each reads the settings, builds one `Runtime`, and passes it on | `config`, `logs`, `runtime`, `services`, `jobs` (and `core` for formatting); `tagpup.web` also `launcher`, for the names it shares |

Guard tests, each of which fails the build. The ones marked *exists* are in place; the rest arrive with their phase.

- Imports inside `tagpup/` go down the layers, and package code never imports an old module from `scripts/` by name. *Exists:* `tests/test_layers.py`.
- `sqlite3.connect` only in `tagpup.store.db`. *Exists:* `tests/test_db_access.py`.
- pyexiftool's classes constructed only in `tests/oracle.py`, and imported by nothing under `tagpup/`. *Exists:* `tests/test_rules_have_one_owner.py`.
- Photo paths spelled and compared only by `tagpup.core.paths`. *Exists:* `tests/test_rules_have_one_owner.py`.
- Tags taken apart only by `tagpup.core.vocabulary`. *Exists:* `tests/test_vocabulary.py`.
- SQL only inside `tagpup.store`. *Exists:* `tests/test_layers.py`.
- `config.ini` read by nothing (an old file in a home is ignored, never written or deleted); inside `tagpup/`, only `tagpup.config` finds folders from `__file__`. *Exists:* `tests/test_config_single_owner.py`.
- A model (CLIP, the face models) built only by `tagpup.runtime`, and what it is made of only in its own `tagpup.ml` module. *Exists:* `tests/test_gpu_single_owner.py`.
- The graphics card's turns taken only through `tagpup.runtime` (and each model's own check before it loads), its lock made only by `tagpup.ml.gpu`, and every module that loads weights checks for a turn first. *Exists:* `tests/test_gpu_single_owner.py`.
- `Image.open` only inside `tagpup.files`; ExifTool nowhere in the product (the tests' oracle, `tests/oracle.py`).
- Entry points import services and jobs, never store, files or ml directly.
- Every POST route returns a `Result`.
- Derived tables written only by their rebuild functions. *Exists:* `tests/test_derived_writers.py`, for `photo_tags`, `folders` and `photo_folder`: a function that writes a photo's tags, path or metadata, or the tag tree, goes through `tagpup.store.derived`.
- Pages: `/api/` URLs built only by `web/common/api.js`. Tags split only by the vocabulary helpers (*exists:* `tests/frontend/tag-vocabulary.test.mjs`).
- What may be set: one rule for each kind of input, `tagpup.core.validation`, which the pages apply from `/api/rules` and keep no copy of. *Exists:* `tests/test_validation.py`, `tests/frontend/validation.test.mjs`.
- Pages: nothing but a fixed string written into `innerHTML`, `outerHTML` or `insertAdjacentHTML`; elements are built from text by `web/common/dom.js`. *Exists:* `tests/frontend/dom-output.test.mjs`.

Every guard checks the same list of files, `tests/shipped_sources.py`: the launchers, `scripts/`, and `tagpup/`.

### The layers, revisited (2026-09-24)

Phase 5 found three things with nowhere legal to live, and four modules that stayed in
`scripts/` because each spans layers:

- **A model that needs its settings.** The embedder and the face models read
  `config.ini` themselves, and `ml` may not import `config`.
- **Wiring.** Something has to build the models once and hand them to the suggestion
  runs. On 2026-09-24 that was `scripts/suggest_models.py`, a script that imported
  `tagpup.web.state` and filled a module-level slot in `tagpup.jobs.suggestions`
  (findings #112): a registry by another name, the thing principle 5 forbids.
- **A generic helper several layers need.** `PerLibrary` lives in `tagpup.web`, and a
  script needs it.
- **The mixed modules.** `ClipEmbedder` is a model plus a store cache. `FaceProcessor`
  is a model plus library-wide identity resolution, which is a service. `PhotoIndex` is
  store wrappers plus a vector index. `TagSuggester` is service logic.

What was weighed:

| | Alternative | Verdict |
|---|---|---|
| A | Let `ml` import `config`. | Rejected. A model reading global settings is how 26 readers of `config.ini` came to disagree; a model's test would need a home of its own; two settings in one process (a sandbox beside the app) would be impossible. |
| B | Merge `store`, `files` and `ml` into one infrastructure layer. | Rejected. The single-owner guards hang on those boundaries: SQL outside `store` is caught because `store` is a layer. Fewer rules, less caught. |
| C | Ports and adapters throughout: every service takes Protocol-typed dependencies, adapters wired at the edge. | Rejected as a rule: forty services, nearly all with one implementation, would gain ceremony and no second adapter. Taken where it pays: a service that uses a model takes the model as an argument, and its test passes a fake. |
| D | **Keep the layers; add one composition root, `tagpup.runtime`.** | **Chosen.** It is the only place that turns settings into objects. Entry points read `config`, build a `Runtime`, and hand it to the web factory or the CLI command. Services and jobs never reach for a model or a setting; they are given them. It replaces the slot and `scripts/suggest_models.py`. |

With it, `PerLibrary` moves to `tagpup.core.per_library` (a locked map keyed by library;
nothing of Flask's), and each mixed module splits along the layers (phase 5.5).

## Package layout

```
tagpup/                config (where the libraries are), logs, runtime (composition root), launcher,
                       resource_records (the machine's records of what each tree used)
  deploy/              a release found, checked and unpacked (release), an environment per lock (environments),
                       the one install of a release (install), machine.json's reader and the host's variable (__init__)
  core/                pure rules: paths, vocabulary, validation, clustering, dates, fields, renaming, library,
                       machine, result, per_library, processes, resources (a tree's sockets, the Tcpip events,
                       the ceilings, through netstat and wevtutil), byte_lock, idle, runs, gpu_turns, photo_meta, read_ahead,
                       progress_line (the indexer's facts on its pipe), orientation, suggesting, holdout,
                       main_program (is this process a test run)
  store/               the only SQL. db (connections, locks), schema (migrations), one module per table or
                       family: photos, faces, people, person_ids, taxonomy, embeddings, suggestions, journal,
                       file_journal, face_batches, settings, roots + roots_check + root_rows, derived, search_index, folders,
                       library_view, today, snapshots, generations, locks, job_runs,
                       added_folders, faces_detected, photo_fingerprints, checks, roots_convert, face_tags,
                       removals, selection_folders, inspection, write_audit (not SQL: the
                       write audit's files in data/audit, one record a file written), accounts (the
                       home's accounts file, not a library's), gather (the home's gather file), gather_imports (what the
                       holding area and an import ask of it), gather_review (a library's gatherings, their review queue and each
                       source's cursor, for the gathering routes and the fetch job), gather_duplicates (a candidate's
                       picture, stack and duplicate, for the duplicate check)
  files/               the photo files: metadata, field_values, identity, images,
                       thumbs, names, shares, lock_owners, recycle_bin, containers (a clip's boxes and a
                       JPEG's segments: where the XMP sits and the room beside it, read from an open file), video_frames,
                       in_place (a JPEG's patch of its metadata segments, the patch's record and what a file
                       holds against it; the rewrite's scratch file and its rules), xmp_packet (an XMP packet's owned properties edited as text),
                       segment_edits (a write's values made into a header's three segments), exif_block and
                       iptc_block (its editors), convertible (what a clip needs before a browser plays it, from its
                       codecs; pure), clip_fields, clip_patch, clip_convert, clip_carry (a clip's read, patch and conversion, and the
                       camera, lens and location boxes its converted copy carries), bake, holding (an event
                       gathering's held files, by their hash, and their copy into a folder)
  ml/                  models: clip, scrfd_adaface (the face model: SCRFD and AdaFace; MTCNN and FaceNet deleted 2026-10-28), vector_index, grouping, photo_models, and gpu (the card's turn)
  services/            one function per user action; the only code that writes: tagging, tags, people, faces,
                       identities, identify, indexing, sync, refresh_rows, relink_photos,
                       roots*, settings, journal, file_changes, batches, bulk_edit, selection,
                       library_view, today, search, suggester, snapshots, thumbnails,
                       faces_from_tags, tags_from_faces, face_people, face_assignment + face_batch, inspect, activity,
                       home_status (what the home is now, for the admin's Status: doors, versions, a row a library; and
                       the Admin overview's cards; what waits for the admin, counted once a cause, is activity.attention),
                       maintenance, libraries, photos, photo_writes, file_only, folder_marks, folder_scope, job_runs,
                       rotation, convert, baking + bake_after_index + bake_reading, photo_reembed,
                       retire_photo_vectors, picture_scrub, accounts (sign-in: people, grants, sessions,
                       invites, passkeys, ceremonies, events, the sign-in limits), passkeys (WebAuthn's options
                       and checks over py_webauthn, for accounts), gather_import (a gathering's files taken
                       in, and its approved ones imported into the event folder with their provenance), gatherings (a
                       library's gatherings as the routes ask: made, read, reviewed, their sources, ended by Finish or Cancel), held_clips
                       (a held clip's poster and what a browser plays of it, for the review, made by
                       clip_makings: a clip made ready to play into a folder, one making a destination), gather_fetch
                       (a gathering's sources fetched into the holding area, each stopped alone with a sentence),
                       gather_duplicates, gather_clusters, connected_accounts, https_json (the one way a service is
                       asked over HTTPS: its own hosts only, given by the source), alerts (a phone alert's
                       kinds, sentences, budgets and sender, through ntfy), public_door (the public
                       address's switch: closed or open, its sentence, the sessions it signs out)
    sources/           an event gathering's sources, one module each: google_picker (a Picker session's items)
                       and onedrive (a folder's children), each its listing's
                       pages, its sentences' name, and the hosts its token and files may go to
  jobs/                background work: indexing queue, suggestions,
                       naming_faces, identify, watching, recurring, gather_fetch (the gatherings' fetch, one thread)
  web/                 one Flask app per page from one factory (app.py), *_routes.py by concern, security,
                       lifecycle, libraries, state, responses, desktop, roots_gate, roots_ingress
  mcp/                 the MCP server, one tool per read; it writes nothing
tagpup_cli.py          the CLI (the whole of it; no module under tagpup/)
tagpup_web.py          the one server's launcher
web/                   the pages (ES modules, no build step): common/ (api, paths, vocabulary, validate, dom,
                       dialog, press, tag-editor, changed-elsewhere, undo-answer, rail), tagpup/, faces/, activity/,
                       workbench/
scripts/               programs to run (install_app, sandbox, measure_*, maintenance scripts); nothing imports from it
tools/                 development tools: run_tests, affected_tests, test_map, covered_unittest, timed_unittest, doctor,
                       add_findings, stale_findings, retro_metrics, read_code, patch, watch_processes, make_icons,
                       audit_dump, mcp_launcher.cjs,
                       metadata_check (the own JPEG writer against ExifTool's on sandbox copies; writes nothing of a library)
tests/                 Python (unittest) and tests/frontend (node --test)
```

`tests/test_layers.py` says what may import what, where SQL may sit, and that `scripts/` holds
programs only. A moved module takes every importer with it and leaves nothing at its old name.

## Processes, servers and apps

- **One server, one app.** One Flask app per door from one factory (`tagpup.web.app.create_app`), served by
  one Waitress process on port 8090: TagPup's pages (Home, which is On This Day; browse, tag, the library views, search) and
  the Faces page (`/<library>/faces/`, `web/faces/`, `tagpup/web/faces_page_routes.py`: Identify Faces, Review People), which was
  an app of its own, TagTuner, on 8080 until 2026-12-11 (DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP). It is a page of
  TagPup's on both doors, not a door of its own. The app serves the Roots dialog (`tagpup/web/roots_routes.py`) and
  a library's workbench page (its Settings, History and Tags, `tagpup/web/workbench_routes.py`). The library comes from the URL. It listens on this
  PC only (127.0.0.1 and ::1). **Two doors** (docs/plans/logins-roles-and-public-access.md): one app per door,
  `by_port` picking by the port. The local door (8090) trusts this PC as before; the remote door (8091,
  `tagpup_web.REMOTE_PORT`, bound on loopback for a proxy on this PC (in a container,
  not loopback: the exception in docs/INVARIANTS.md), only when `TAGPUP_REMOTE_HOSTS` names its hosts)
  answers a signed-in person, and the public door beside it (8092, `tagpup_web.PUBLIC_PORT`, `create_app(public=True)`,
  `accounts.PUBLIC_DOOR`; its name, what a public link's address is made of, declared in `TAGPUP_PUBLIC_HOST`,
  `security.public_host`), for a proxy open to the internet, is the remote door with the admin a contributor, signed in there by a passkey alone: `tagpup/web/auth.py` (`Door`, the WSGI step outside the library's, reading the session
  cookie through `services/accounts.py`; `NEEDS`, the one table of what each route needs; `require`, the hook after
  `security.guard`), its sign-in pages `web/signin/` (and the person's own account, `/account`,
  `tagpup/web/account_routes.py`); identity add-ons `tagpup/web/identity/` (no header add-on yet; `oidc.py`, "Continue with Google": OpenID Connect run by TagPup itself, its client the one `services/oauth_clients.py` keeps in `data/accounts/sign-in-providers.json`, set on this PC in Admin, Sign-in and doors). Connected accounts (`services/connected_accounts.py`, its SQL `store/connected_accounts.py` over the gather file, routes `web/connected_routes.py`; docs/plans/event-gathering.md, G1): an admin's OAuth connections to Google Photos (the Picker) and OneDrive, several a person, at this PC and the private door only, never the public door; tokens sealed (`core/sealing.py`: by a key file on both, on Windows the one TAGPUP_KEY names, a server's the installer's, else the desktop's under %LOCALAPPDATA%; the sign-in providers' secrets too); remove revokes at Google. Also served: the Activity page (`/activity/`, the
  background work of every library, loopback only; every run's lifecycle -- its claim, progress, failure and end -- is
  `services/job_runs.run`; why a run failed is one Failure, a kind and its sentence, of
  `services/job_runs.failure`, written in its row, and Needs you, `services/activity.needs_you`, reads the rows). The **CLI**
  (`tagpup_cli.py`: index, sync, history, undo, jobs, roots, embed-photos, ...) and the **MCP
  server** (`python -m tagpup.mcp`, for Claude: reads only, counts and ids, names and paths only with
  `reveal=true`) are the other entry points. All build one `Runtime` and call services.
- **One composition root** (`tagpup.runtime.Runtime`): models built once from the library's own settings (the
  one other: `embed-photos`'s new photo model, `photo_reembed.run`, writing under a key the library does not read
  until its switch),
  warmed on a thread, released after an idle period; each library's job runners, its index queue among them
  (`Runtime.index_queues`, one per library file, two runtimes sharing none; `Runtime.sync` and `include` queue on
  it); `begin`/`gpu_turn` take the
  card's turn. Services and jobs are given models; they never build one.
- **Background jobs** run through one runner per library (`tagpup.jobs`): the index queue (an indexing child
  process, via the CLI's `index`, asked for its progress as typed facts on its stdout, `tagpup.core.progress_line`, and
  its log to its run's own file; each run its `index` row of `job_runs`, which the Activity page reads -- the queue
  keeps no history), Suggest runs, Name faces from tags, Identify caches. **Recurring jobs**
  (`tagpup.jobs.recurring`: snapshots, sync; picture review: daily, stops at a hand-over (Job.stops); deleted photos:
  daily, off Windows, removes what TagPup's bin kept past `deleted.keep_days` (`services.photos.expire_deleted`,
  `files.recycle_bin.expire`; docs/plans/linux-install.md, "The TagPup bin"); `updates`, every
  ten minutes, registered only in a server the host started (`runtime.host_jobs`, `deploy.UNDER_HOST`): a newer release
  found, verified and staged by `tagpup.deploy.updater`, its state in the installed folder's `updates\state.json`, a job
  not run per library and so recorded in none) are
  run by the web server only; the
  folder **watcher** syncs a folder when it changes -- not when its notifications named only photos the library's rows
  already describe, TagPup's own writes from any process (`sync.followed`) -- and its whole sync is a run of the `sync` job
  (`recurring.run_claimed`, through `job_runs.run`), so one walker per library; how far its walk got is that run's row (`job_runs.tell`, counts
  only), the folder it is at alone kept in the walking process's memory (`sync.walking_at_into`, Now's live line).
  Event-driven first: a schedule is only for safety.
- **The graphics card**: one process at a time on the machine has a model on it (`tagpup.ml.gpu.Card`, a byte
  lock in the user's own folder, waiters queued and named on the Activity page).
- **What the server used of the machine** (docs/plans/resource-health.md, RH4): the server watches its own tree --
  itself, its children and theirs -- as a background task (`tagpup/jobs/resource_watch.py`, `runtime.RESOURCE_WATCH`,
  never busy, one `end` record within a drain), writing the machine's resource records (`tagpup.resource_records`,
  `prod-<port>-<pid>` installed, `dev-` from a checkout): at its start, each child started (`processes.listen`) or
  ended, each turn on the card (`gpu.listen`, a child's by the holder record), after a run of work ended, and every
  60 s; a port its tree listens on that `app.bind` did not open, a child started around `processes`, a TagPup python
  it did not start, the card's unexpected states (judged by the work under way, a CLI's by its running job run,
  `services/job_runs.owners_running`), growth over 6 h of no work -- each state written at every look that shows it,
  as `services/resource_health` resolves one -- and each Tcpip port event with TagPup's share of the system's
  sockets. The test layer's warnings (a test run that left a process) are left out of Needs attention and its
  count by `resource_health._shown`, one rule (owner, 2026-12-25); the Resources tab's graphs hold them.
  Records only (a ceiling acts in RH6). The page the server opens is handed to the shell (`explorer.exe`), so
  the browser is no child of its tree. Where the home is a checkout it runs the
  development layer's sweep every 15 min (`resource_watch.sweep`, `tools/watch_resources.py --sweep`'s too). The
  server's start hands it the records and the registry, which `jobs` does not reach; the runtime hands it the card.
- **The installed copy.** The owner runs `%LOCALAPPDATA%\TagPup\*.cmd`, made by `scripts/install_app.py`, with
  `TAGPUP_HOME` naming the folder that holds `data/` (the libraries, with their backups and locks). Editing
  the working tree changes nothing they run. Each launcher installs a newer clean commit, then replaces a
  server of another version (`tagpup.launcher.hand_over`: drain, wait for work in progress, end, serve);
  `install_app.py --apply` does the same with no window. (An always-on supervisor process ran
  once, 2026-09-26 to 10-02, and was deleted 2026-10-11.)
- **Logs** go to `data/logs/`, one rotating file per program, each line carrying the runs under way.
- The full text of the old Runtime section (the card's rules, the hand-over, the supervisor) is in
  [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md), "Runtime".

## Data model on one page

One SQLite file per library (`data/<name>.db`, WAL, the baseline (schema 32: a new library is made whole; one below it is refused, DATABASE.md, section 10) and the
steps after it, from 33 (each face's vector moved to `face_embeddings`, keyed by the face model, and the empty `faces_pending` and `idx_faces_name` dropped), in `tagpup.store.schema`; each runs in one transaction with its checks, and only a destructive one takes a backup). Columns are in
[DATABASE.md](DATABASE.md). Every table has one kind and one writer.

**Ids.** A photo is `photos.id` (an integer kept across renames and moves; `path` is an attribute, and
`document_id` is the XMP identity the file may carry). A face is `faces.id`, pointing at `photos.id`. **A
person is the id of a node in the tag tree** (`tag_taxonomy.id`): `faces.tag_id` and `photo_people.tag_id`
are the key and `name` a cache of the node's leaf. **Every tag has an id** (owner, 2026-10-10): a keyword first seen with no
node is given one by `taxonomy.ensure_node`, its own path; a new person typed to name a face is made by
`face_people.made` (the tag first, at the filer's path), the one maker of a person, and the store's face writers refuse a name no
node has; a name two people have, a group's and a new library's empty People are refused -- so no row holds a name and no id: a name alone is nobody (owner, 2026-10-15), and `person_ids.People.settle` makes one it meets nobody (the
doctor counts it among the rows whose name is not their person's). A person is a face node with no node under it, wherever it sits (a top-level one is filed by its own tag until
the owner merges it into a branch); a branch is a group, never a person. A batch of reads makes its nodes in one tree edit
and none when it would make more than 500 (`derived.MAX_NEW_NODES_PER_BATCH`): a folder from another program with thousands
of keywords would make thousands of tags to merge or delete by hand, each embedded by Suggest; the doctor counts them. The navigator files a top-level person under "Top level".
A folder is the derived `folders` row (rebuilt, its integer ids change). A `.tagpup` folder marker left on disk is
read by nothing (owner, 2026-10-10).

**Roots.** `roots` (name, the share's address) holds the library's roots; a library holds several. A library with roots
holds a path under one as `@<root>/<relative>` (`paths.to_row`/`from_row`, converted at the database
boundary by `store/roots.py`), so a library follows a share that is mapped differently on each machine
(`machine_roots.json`, read by `tagpup.config`); a library with none holds native absolute paths. A root is added
when a library is made (`libraries.create(root=)`, no rows to convert) or later from the Roots dialog
(`services/roots.set_root`, `remove_root`: one journaled change that converts every row under the root's place,
`store/roots_convert.py`; DECISIONS 2026-12-03); roots may nest, the deeper one wins (`paths.Roots.locate`). The setting
`library.roots` ("Root folders") is the folders sync walks, a separate list that stays: `set_root` adds the root's place
to it in the same change and `remove_root` keeps it. The dialog's routes (`tagpup/web/roots_routes.py`) are the one app's.

| Kind | Tables | Written by |
|---|---|---|
| File copy (the file is the truth) | `photos` (`tags`, `captions`, `raw_metadata`, `taken`, `year`, `document_id`, `mtime`, `size`, `width` and `height`: the picture's size in its stored pixels, the frame of its face boxes, read from the header by the index (`images.picture_size`), NULL until read and on a clip (migration 39), `kind`: `photo` or `video`, from the extension, `images.kind_of`: .mp4, .m4v and .mov are indexed as a `video` row whose vector is made from its frames (`search.PhotoIndex`, C1), dated by its XMP dates first (`dates.CLIP_XMP_DATE_FIELDS`), then `dates.CLIP_DATE_FIELDS`; .wmv, .mpg, .mpeg, .avi and .mod are kept as a `video` row too, nothing of them read (`field_values.OldFormat`) and never written, converted to an MP4 only when the owner clicks Convert: DECISIONS 2026-11-09) | only after a file is read or written: indexer, sync (`refresh_rows.reread`, `edits_for`), a journaled write (`store/photos.py` `follow_fields`) |
| Decision (exists only here) | `faces` (`name`, `name_source`, `excluded`, `tag_id`), `tag_taxonomy` (the tree), `roots`, `settings`, `added_folders` | services, through a journaled change where bulk; the tree through `people.tree_edit` |
| Derived (rebuilt or computed; feature code never writes) | `photo_people`, `photo_tags`, `folders`, `photo_folder`, `search_words`/`search_names` (FTS5), `embeddings`, `embedding_frames`, `tag_embeddings`, `face_crops`, `face_embeddings` (a face's vector under the model that made it, read under the library's `faces.model`: `store.faces.model_key`), `suggestions`, `faces_detected`, `photo_fingerprints` (the hash of a photo's upright decode; not journaled, a rotation forgets it) | `store/derived.py` (the four view tables), `store/search_index.py`, `store/people.py`, `store/embeddings.py`, `store/faces.py`, `store/suggestions.py`, `store/photo_fingerprints.py` |
| Infrastructure | `schema_version`, `generations` (triggers bump a counter when a cache's data changes, from any process), `job_runs` (the recurring jobs' runs, the syncs: `sync-whole`, `sync-folder`, and each index the queue makes: `index`, a record that gates nothing, one row per process indexing, holding its tag, its folders' count and the syncs it is part of) | `store/schema.py`, `store/generations.py`, `store/job_runs.py` |
| The journal | `changes`, `change_rows` (one row per changed column), `change_files` (each photo file a bulk edit writes, with its state; an in-place patch's byte ranges and the bytes they held, kept only while it is `writing`) | `store/journal.py`, `store/file_journal.py` |

**The journal** (7.5). Every bulk edit and maintenance operation is one `changes`
row: what it found and what it left, applied only where the rows are still what the plan read, rehearsed by
a dry run that applies and undoes inside a rolled-back transaction, undoable on the same terms. A bulk edit that writes photo files marks each file `writing`, then `done` in the same transaction
that records its row; a crash is settled at the next start by what the file holds (`file_changes.settle_once`, from
`runtime.settle_before_writes`, the step an entry point takes as it opens a library: the web server's for each request's
library before the route runs (`web.libraries.attach_library`) and the runtime's applied sync, on a thread of its own, its
photos refused to a save until it reaches them, each change a batch, listed on Activity and stopped by a hand-over, one it
cannot finish put off for the next start; elsewhere each write settles first, inline; reading the settings settles nothing;
DECISIONS 2026-11-07). Keys the journal can
restore are AUTOINCREMENT (never reused). `journal.apply_on` is `apply` inside a caller's transaction, for a change that stands
or falls with another write of it (a merge's carry of Today's hidden people, `settings.change_on`). `History`/`undo` are in the CLI and the library's History page (`web/workbench/history.js`); the MCP server has `history`.

**Accounts** (`store/accounts.py`, `services/accounts.py`; docs/plans/logins-roles-and-public-access.md). The
home's one accounts file, `data/accounts/accounts.db` (a folder of its own: every .db file in data/ is a
library to the picker), never inside a library: `people` (login and email case-folded, a scrypt hash with its
parameters), `grants` (a role per library, keyed by the library's file name case-folded; an admin needs none),
`sessions` and `invites` (only each token's SHA-256), `events` (the audit trail, a year; a sign-in, a failure
and a lock with the `door` it came by, `web/auth.py` `door_here`). Its own schema version
(PRAGMA user_version), made by the first admin's making; any other read or write of a file not there or not
readable raises `Unavailable`, never "no accounts". `services/accounts.py` is its only writer; the sign-in
limits are that process's memory. Whose a request's changes are is `web/auth.py` `acting()`, the one rule: the
person signed in at the remote door; at the local door, from this PC's own address, the home's first admin who is not
disabled (this PC acts as its owner; none, or the file missing or unreadable: unnamed, as before), never by a header
or a Host. `web/app.py` sets `tagpup.core.actor` from it, and the accounts and usage routes name it in their events;
what a request may see and do is still `auth.person()`, and this PC is never recorded in usage, by its door.

**Usage** (`store/usage.py`, `services/usage.py`, `web/usage_routes.py`, `web/common/usage.js`; docs/plans/usage-statistics-and-edit-audit.md). The home's usage file, `data/usage/usage.db` (a folder of its own, as accounts; opened, versioned and made whole by `store/home_file.py`, as the collections file is), never inside a library: `seen_days` and `seen_months` (a photo's seen, opened and ms by library, login and day or month), `settings` (recording on or off, the day of the last fold), and `sent_days` (version 2: the home's one total a UTC day of what the remote doors sent, photos sent whole, smaller views and bytes, people and links together; added with recording off, left by a clear, read by Looked at over every library). The page counts and reports in batches to `POST /api/usage`, which answers 204 at once; `services/usage.py` queues and one daemon writer thread a file writes it every 5 s in one transaction, best effort (a stopped process loses at most that); its first write of a UTC day folds detail older than 90 days into months, deletes `sent_days` older than 90 days (not folded) and forgets photos the library no longer has. What the server sends at a remote door (`web/bytes_served.py`, app.py's after_request) reaches `usage.served`: every answer adds to the day's total (a photo or view counted once, from a range's first byte; a clip's later parts and a ZIP their bytes alone), and every part of a photo or view, from whichever byte, and each photo a ZIP holds, taken whole as it begins, to the phone's alert; seen and opened stay the page's alone. This PC is never recorded. Admin's Looked at (`web/workbench/looked.js`), one library chosen, and Settings' Everyone (`web/workbench/recording.js`) read `GET /api/usage/summary` (its first photos too), `/popular` (Show more), `/people`, `/person` and `/recording` (ADMIN), each one read of the usage file grouped in its key order and one of the library's folders at read time, and write `POST /api/usage/recording` and `/api/usage/clear` (a clear waits for the writer's flush under way and lets go what is queued for that person). Over every library at once, by days, as Looked at opens: `usage.looked`, `GET /api/activity/looked`. The pages count through `usage.js` alone: the library grid, the viewer, the phone's grid and photo, Recent's wall and stage, On This Day's wall, stage and lightbox, the phone's Today tiles and story, and the slideshow (`web/common/slideshow.js`); a photo shown while the tab is hidden is opened only when it is shown. **The edit audit** is History's (cut 3): `/api/history`'s filters (kind, days or dates, folder) in `services/journal.lines` over `store/journal.history` (a folder by the photo's id now or the path the change recorded, `_under_folder`), and a photo's last change with an actor, `/api/history/last-change` (`journal.last_change`; `web/tagpup/last-change.js`), the admin's or the person's who made it. Every library's lines as one list: `services/activity.changes`, `GET /api/activity/changes`; Admin's Changes undoes each in its own library (`api.inLibrary`). What the two lists share (filters in the address, the Library filter, a library not read): `web/workbench/activity-parts.js`.

**Collections** (`store/collections.py`, `services/collections.py`, `web/collections_routes.py`; docs/plans/collections.md). The home's collections file, `data/collections/collections.db` (a folder of its own, as usage), never inside a library: `collections` (id AUTOINCREMENT, never reused; owner a login; library the file name as `Library.file_key` keys it, as usage and a grant do) and `items` (a photo by id or a folder as the library holds a row, `store_roots.to_row`, once each a collection; a folder item is removed by that form, never a path). `services.collections` owns every read and write, each scoped to `owner = actor.login()` (another person's id is NotFound as none); `photo_ids` is the one resolver: the photo items the library still has and each folder's photos now (the views' folder source, with subfolders), in the views' order by Date Taken (`store.library_view.in_taken_order`, of ids and dates read once); the list counts each without reading its folders' photos, less what `state.withheld` withholds. A folder renamed outside the app is not followed (no folder reference of the library follows one): its item shows missing. The routes are VIEW at the remote door and SIGNED_IN_MAY at the door; this PC keeps them as the admin's, and refuses with a sentence when there is no admin.

**Albums** (`services/albums.py`, `web/album_routes.py`; docs/plans/albums.md). A published layer over one collection, in the collections file (version 5): `albums` (keyed by the collection's id: one album a collection), `shelves` (a library's, named once, in order) and `album_shelves`. The album holds no photo: `collections.resolved` is the one resolver, as `photo_ids` is, asked after `albums._may`, the one check (the owner, when admin, changes; family holding a role in the library see a published `family` album; anyone else 404 as none). Deleting the collection deletes its album and shelf rows in the same write. An unlisted or passcode album has one live link (`shares.live`, version 5): `albums.linked` is the one place its album and photos are read for it (the owner's additions alone, as family see them); revoked from Public links, the album is family's again in that write. A link's token, address, passcode rule and an album's link kept inside the album's write are `services/link_tokens.py`'s, below both `share_links` and `albums` (routes -> share_links -> albums.linked; albums -> link_tokens), so neither imports the other. Hidden in the pages (owner, 2026-12-15): `web/common/features.js` `albumsShown()` is the one switch every way in asks.

**Event gatherings** (`store/gather.py`; docs/plans/event-gathering.md). The home's gather file, `data/gather/gather.db` (a folder of its own, as accounts; opened, versioned and made whole through `store/home_file.py`), never inside a library: `gatherings` (one event folder: the library's file key and the folder's row form, `store_roots.to_row`, compared as the library compares paths, none for a backfill, whose keepers go to the suggested folders of the time clusters; the window as two UTC instants and its zone; the drop link's token and passcode only as hashes; who made it, an accounts people id), `gathering_sources` (the sources switched on), `contributors` (a person or a typed name, by source and the connection it came through), `candidates` (a file a source sent, in the holding area, by its SHA-256: pending, approved, rejected, imported or a duplicate of another; a service's item once per gathering, source and account; an iCloud album's item also the admin who added it, `added_by`; indexed for the queue, by hash and by remote id), `connected_accounts` (an admin's connection, whose account it is, its stable id at the service, connected once while not removed, its encrypted token read only to use it), `source_cursors` (a Picker session or a delta link, by source and gathering or account) and `provenance` (every sender of an imported file, by the library and `photos.id`, never a path; at most one photographer a photo). Made whole by its first write, as the other home files; a read before then answers nothing gathered yet, one of a file unreadable or newer raises `Unavailable`. Out of the window is read against the window in the queue's read and its counts, never stored. The library keeps no folder id that outlives a rename, so a gathering names its folder as a collection's folder item does and is not followed through a rename made outside the app: an import finding the folder gone refuses with a sentence, and the owner points the gathering at it again. What a candidate duplicates is `services/gather_duplicates.py`'s (Files; its SQL `store/gather_duplicates.py`): a service's item that reached the library or an open gathering holds is not fetched (a finished gathering's rejected one is fetched again); the library's photo by its fingerprint taken within 5 s, or the same bytes as an earlier candidate of the library's gatherings, is marked a duplicate, in one transaction of the gather file, its sender added once a person to the photo's provenance; a near match (a photo taken within 5 s, a similar picture by a 64-bit difference hash and its shape: a compressed copy or a burst's next frame) is only stacked (`candidates.stack`, the larger original first), each member left for the owner to keep.

**The write audit** (`store/write_audit.py`; docs/plans/write-audit-and-picture-scrub.md). Each file a write marks done or undone
(`file_changes._record`, just after the transaction) leaves one record in `data/audit/<library>-<n>.audit`: its change, path,
stamps before and after, its header's bytes before and after (a clip's patched ranges) and its picture's CRC32 from the picture
check (a patch's picture is untouched and not read). Binary, framed and checksummed, appended a chunk at a time under the
library's audit lock; 1 GB a file, the oldest removed past the library's `audit.cap_gb` (50). A file found holding what it
was to hold (a write a kill cut off, settled at the next start) is recorded with its bytes not seen. Not in the library file,
not undone, not in a snapshot yet; an audit that cannot be kept is a WARNING, never a failed write. `tools/audit_dump.py` reads it.
The daily **picture review** (`services/picture_scrub.py`, the recurring job) appends a REVIEW record beside the writes' for
each file it reads through (ok, damaged, changed since its write, not reached). What is owed a review (`write_audit.owed`)
is each path whose newest write is newer than its last review that reached the file, by time and path, never by change id
(a restored snapshot winds the ids back). A JPEG is held to its baseline (`Owed.baseline`): the newest record of its path
holding a picture CRC it can trust, a rewrite's picture check or a review that found it whole (never a damaged or changed
one), which a patch, leaving the picture untouched, does not change, held only while each write since began on the stamp
the record before it left (`write_audit._holds`: another program's write between leaves none); with none it is decoded,
and its review's CRC is the next baseline. The doctor's `photos_reviewed_damaged` (`store/checks.py`, `write_audit.damaged`) counts the paths whose
last review found them damaged.

**One batch model** (`tagpup/services/batches.py`, `file_changes.write_fields`; owner, 2026-10-11). A batch of photo files -- more
than 25 -- is the journaled change `write_fields` plans: its files' states in `change_files` are its progress, there is no table and
no thread, and the request stays synchronous -- but for two the server carries out on a thread it owns, the request
returning at once: a settle at a library's first open, and a clip's conversion (the panel's Convert and Make smaller (MP4),
`convert.start`: a batch of one, minutes of ffmpeg that a closed tab must not lose; its ticket on the Activity strip, its end
read at `/api/clip/converted`; a bulk edit asked meanwhile waits behind it, the strip showing its place). It takes a claim (one batch at a time in a process, whichever library; eight may wait,
the next is refused saying how many are ahead; a waiting batch is lost by a restart, having written nothing), is refused above 5,000
photos (`batches.MAX_BATCH`) unless it is the tag tree's rewrite (rename, delete, merge, a person's rename: no cap), and is written 25
files a chunk: between chunks a writer that waits for the lock of changes of photo files is let in, and a batch asked to stop (Cancel
on the Activity page, or an update's hand-over) withdraws the files it did not reach and applies what it wrote, undoable. A caller that
already holds the lock (Smart Rename, a page's write of more than a chunk through `/api/photos/write`) takes its claim before the lock and does not yield it.
A tag or person rename (no cap) rewrites every photo first and moves the tree after (`tags._retag`, the one place that orders them): a batch stopped half way leaves the tree as it was, says so with its change, and making the same edit again finishes the rest.
`batches.listing` and `/api/activity/now` / `/api/activity/batches` show the batches running (read from the journal, so another
process's too) and waiting. `tests/test_batches_go_through_the_model.py` names every route that reaches `write_fields`.
A rotation is one of these changes too (`photos.rotate_photos`, field `EXIF:Orientation`): the face boxes a TIFF turns, and the vectors, fingerprint, face crops and `faces_detected` record it makes stale, are written by `services/rotation.py` in the transaction that marks the file `done`, whether forward, settled after a crash, or in an undo, so file and boxes cannot disagree.
A bulk assignment of faces is one of these changes too (owner, 2026-10-11): Assign, Unmatch, Exclude selected, Ignore cluster and Re-examine
(`services/face_assignment.py`) are decided and refused as a whole, then written as ONE change whose file step is the person's tag written
or taken off, and whose photos' faces follow it. Each face is recorded in the plan's own transaction as a row of the journal's `change_rows`
(its decision columns as the plan read them and as they are to be: `store/face_batches.py`), and `services/face_batch.py` writes them in
the transaction that marks the photo's file `done` (or `undone`, from History): forward, settled after a crash, or undone, so a photo and its
faces never disagree. A face is written only where it is still what the plan read (a face somebody named or ruled out since is left and
said) and is put back only where it is still what the change left. A photo that holds the person already is in the change all the same (only
its faces are written). What follows a file is done by one list of followers (`file_changes._followers`, a rotation's boxes and the faces), when the
file is marked done, when it is undone, and when it is taken out of its change after it was done (a write the file did not keep). The people are
checked again under the lock before a file is read: one merged away refuses the whole. Faces that carry no name write no photo, are written by the faces' own write after the batch, and are not in the
change. No job of its own: no plan file, no resume, no Undo of the whole job; the claim, queue, cap (5,000 photos that need their files looked
at, whatever the faces), Cancel, the strip, the hand-over and History's undo are the batch's.
**One strip shows them on both pages** (`web/common/batch-strip.js`; `api.js` announces a page's write requests as `tagpup:writes`): it asks
`/api/activity/batches` once when a page opens (so a reload shows a batch still going) and every 1.5 s while the page has a write out or a
batch is listed, and draws this page's library's rows: the operation, the files handled of the total from the journal's counts, the time left
from when it started, Cancel for a batch of this server, a waiting one with how many are ahead. The page's own request still awaits its reply
and hands the strip its result sentence (`showEnded`: counts, the first 50 errors, History, Dismiss; a stopped batch is the server's "Stopped as
asked after N of M ... change K in History"); a batch that leaves the list with no such sentence ends in one made from its last row. A list
that cannot be read is said ("cannot tell how far the write has got"), never taken for a finished write. The Activity page keeps its own rows.
The photo write queue (`web/tagpup/write-queue.js`: a single save's Retry and Dismiss) is not a batch and stays.
**A selection's edit is one path in every view** (cut 4c, docs/plans/workbench-cut-4-one-bulk-edit-path.md): Add tag, Add person, a
selection pill's Remove and Apply and a suggestion chip, in a library view or a folder, are asked every time (`web/tagpup/bulk-edit.js`:
the edit, the count, the time; in a folder the library does not hold all of, that those go to their files only, which History cannot
undo) and sent by `bulk-run.js` as `POST /api/library/bulk-edit` (a folder's selection as `{paths}`), one at a time (`bulkBusy`), shown
in the strip, undone from History. The page keeps no map of tag changes per file; the open photo's own pill and a face's person taken
off are single writes of the queue (`edits.js removePhotoTags`, `/api/photos/write` op `tags`), asked nothing. The 5,000 cap is the one cap.
Leaving a photo waits for its own writes (`edits.js` `leavePhotoThen`): one move waits at a time, the last asked (`state.heldMove`), so presses made meanwhile move once; a wait past 300 ms says so over the photo (`web/tagpup/move-waits.js`), and Escape or its Stay here lets the move go.

**A photo's tags and people** flow one way: the file's keywords are read into `photos.keywords`; `photo_tags`
and `photo_people` are derived from them, the faces and the tree whenever any of the three changes, in the
same transaction (`store/derived.py`, `people.tree_edit`).

## Frontend

- `web/workbench/` is the library's own pages beside TagPup's and the Faces page (Settings, History, Tags; docs/plans/workbench-cut-3-the-rail.md),
  one page whose view is chosen by the hash (`views.js`'s `VIEWS`), served at `/<library>/workbench/` through
  `tagpup/web/workbench_routes.py`, which is `libraries.page_blueprint` (a page served under a name of its own: its
  modules, its style and `common/`, never cached); `workbench` is a reserved name (`core.library.ROUTES`).
- `web/common/` holds ES modules shared by the pages: `api.js` (library-aware URLs and JSON, with a read
  retried across a server update), `batch-strip.js` (the strip of the batches of photo files), `paths.js`, `vocabulary.js`, `chrome.js` (the header every desktop page wears and its library pill), `rail.js` (the rail beside it: the pages there are, `RAIL_ENTRIES`: Home (On This Day, TagPup's page as `#today`, `showHash`), Browse, Faces (the Faces page) and Tags, and at its foot Admin (an admin's: the overview, Status a card on it; its address `adminAddress`) and History (a contributor's), the workbench page's; each address the same server's, built from the page's own origin by `pageAddress(page, hash)`, a move to another page through the page's `beforeLeaving` as the pill's; built by `wireChrome`, its rules at the end of `chrome.css`; no entry before its page exists, `tests/test_every_rail_destination_is_served.py`), `job-line.js` (the running job at the header's right end, read from `/api/activity/now`; Status feeds it from its own Now poll) and `poll.js` (the one poller, with its back-off and its `said(nextAt)` callback, shared with Status), `page-tabs.js` (an admin page's trail and its row of tabs, kept in the hash where the page says so: Status), `library.js`, `validate.js` (the rules
  `/api/rules` publishes), `dom.js` (elements built from text), `dialog.js` (whether a dialog is open and how every one keeps the keys; the
  page's own questions, `askOwner` (its one yes/no form, `askYes`), `tellOwner` and `askName`, a Promise each, one at a time, where the browser's confirm, alert and
  prompt were: their count in web/ only goes down, `tests/frontend/no-native-dialogs.test.mjs`), `press.js` (a pill, chip, card or row the keyboard presses
  as a click: Tab reaches it, Enter or Space clicks it), `file-addresses.js` (the one spelling of a photo's file and a
  clip's address, `/api/photo-file` and `/api/video-file`, versioned by the record's or card's `mtime`; a clip named by
  its id, or by its path when no library holds it, as `/api/clip/convert-plan` names it too), `photo-write.js`
  (both pages' write of one photo's title, tags and Date Taken through `/api/photos/write`, op `set`, named by its id,
  and the stamp and base of the file as read; and its one rule for a save refused as changed on disk, read again by id
  and sent once more with the page's base for the server to compare, `postOrSendAgain`), the tag editor (the
  workbench page's Tags view mounts it), and `changed-elsewhere.js` (the one stamp of a change made on another page
  of this browser, a cookie per host: a tag edit sent from the Tags page, every library's, and an undo that changed
  something on the History page, the library's it was made in; TagPup and the Faces page follow both, reading again when looked at again
  after one: a tab shown, Back from the browser's cache, a window given the focus).
- `web/activity/` is the Activity page; `web/tagpup/` and `web/faces/` have a `main.js` that only wires the
  page, plus one module per feature, and their mutable state in one `state` object.
- TagPup's page writes a photo two ways and no third: a selection's edit, a folder's or a library view's, is one request of
  the library's bulk edit (`bulk-edit.js` asks, `bulk-run.js` sends); a single photo's write goes through the write queue
  (`edits.js` `queueWriteOf`, shown by `write-queue.js`), a pill's x among them (`removePhotoTags`). The page keeps no
  per-file map of tag changes; `edits.js` owns `deleteWaits` (a Delete waits for a photo's single writes) and `leaveThen`
  (another page asks only while a bulk edit is out).
- Recent (docs/plans/recent-folders.md, docs/plans/recent-redesign.md) is TagPup's page at `#recent`, the rail's entry under
  Home: `web/tagpup/recent-page.js` (the request, the controls, the cloud) draws the folders of the photos taken last,
  newest first, as Home's look (`today.css`, `today-treatment.js`): `recent-stage.js` the newest folders full bleed,
  `recent-wall.js` a card each with Slideshow (`web/common/slideshow.js`, any page's: `openSlideshow(ids, startAt)`, `closeSlideshow()`), Share (`today-export.js`) and Open in Browse; from
  `GET /api/library/recent-folders` (`tagpup.services.recent`: `tagpup.store.library_view.recent_folders`, a walk down
  `idx_photos_taken` that stops one folder past the page, `limit` after `offset`, narrowed by `among`; each folder's picks
  by Today's rule, `services.today.best` over `store.today.in_folders`; the cloud by `services.today.cloud_of`).
- On This Day (docs/plans/on-this-day.md) is Home, TagPup's page at `#today`: `web/tagpup/today-*.js` are the
  desktop's (`today-page.js` the view, with its stage, wall, cloud, lightbox and hidden people);
  `web/common/today-*.js` and `today.css` are what the desktop, the phone's screen (`mobile-today.js`) and the image
  export share (the treatment, the hero's colours, the export). They read `GET /api/today` and the people it hides
  (`/api/today/hidden`, `hide`, `unhide`), answered by `tagpup.services.today` from `tagpup.store.today`.
- `web/common/theme.css` is the one place the look's tokens live (docs/plans/workbench-first-slice.md): graphite with one
  amber accent, IBM Plex, 2 px corners. `:root` is the dark set and `:root[data-theme="light"]` the light one, each with its
  `color-scheme`, which every select and its list inherit (`dark-select.css` keeps an option the select's colour, #782):
  the surfaces by height (`--bg-primary`, `--bg-secondary`, `--bg-tertiary`, `--surface-3`), the lines, the text
  (`--text-primary`, `-secondary`, `-muted`), the accent (`--accent` its fill, `--on-accent` on it, `--accent-text` as text),
  the states (`--ok`, `--warn`, `--danger`), `--scrim` (under a mark over a photo and behind a desktop dialog, the
  same in both sets) with `--on-scrim` its words, `--photo-canvas`, the type (`--font-sans`, `--font-mono`, the
  `--text-*` steps in rem, `--weight-regular`/`--weight-strong`), the corner (`--radius`, `--radius-pill`), the tap target
  and the motion. TagPup's, the Faces page's and the Activity page's `style.css` and the phone's `mobile.css` each import it; no
  page holds a colour set of its own, and no stylesheet or page spells a colour, a corner or an effect but a token (words
  over a scrim are `--on-scrim`, on the amber fill `--on-accent`; a shadow is a focus ring; the phone's few left are
  counted, a count that only goes down: `tests/test_no_colour_or_corner_outside_the_theme.py`). Words in both sets read
  4.5:1 on every ground (`tests/test_the_pages_wear_one_theme.py`), but `--text-muted`, a hint, and the light `--ok`
  (4.1 on the page's ground). Which set a page wears is this browser's, not the library's: `web/common/theme-early.js`, a
  classic script first in each desktop page's `<head>`, reads the cookie `tagpup-theme` (the one place its name is spelled) and
  sets `data-theme` before the first paint; Settings' "This browser" row writes it (`window.tagpupTheme.choose`). A
  cookie is per host and ignores the port, so TagPup, the Faces page and Activity on `localhost` share one choice, on either door's port; the
  phone's page runs it first (`mobile.html`) and wears this host's choice, with no switch of its own (owner, 2026-12-22, #5596); no cookie is dark, and the system's preference is not followed. The desktop pages link
  `web/common/fonts.css`: IBM Plex Sans 400 and 600 and Plex Mono 400 in `web/common/fonts/` with their licence
  (`OFL.txt`), served never cached at `/common/fonts/<name>.woff2` (`tagpup/web/app.py`; `/activity/common/fonts/` by
  `activity_routes.py`), nothing from a CDN; the phone keeps the system font. `tests/test_the_pages_wear_one_theme.py`
  holds every page to it: every token a page uses defined by what it loads, no resource from another host.
- Icons: one mechanism. Each desktop page links its own tab icon, `web/common/icons/tagpup.ico` or
  `status.ico` (drawn by `tools/make_icons.py`, as the shortcuts' and the phone's PNGs are); every icon in a page is a
  `<symbol>` of the sprite `web/common/icons/icons.svg`, drawn in the words' colour by `web/common/icons.css`, named by
  `<svg class="icon"><use href="common/icons/icons.svg#name"/></svg>` in markup and `icon(name)` / `withIcon` of
  `web/common/icons.js` in a module; no emoji is an icon (`tests/frontend/icons.test.mjs`, which also holds every name
  used to a symbol). A shared file in a folder of `web/common/` (the fonts, the icons) is served by the one table
  `tagpup.web.libraries.COMMON_FILES` (folder, suffix, type), never cached, by each page's server.
- The phone's page is `web/tagpup/mobile.html` beside TagPup's `index.html`, at `/<library>/mobile.html`
  (docs/plans/phone-viewer.md); a phone opening the desktop page is sent there by `web/common/phone-early.js`,
  a classic script after the theme's in `index.html`'s head, unless this browser chose Desktop view (its cookie): `mobile.js` only wires it, `mobile-state.js` holds its state, `mobile-screens.js` makes
  each screen a history step (Back goes up a screen), `mobile-library.js` is its library pill (the top bar's title, naming the library; a tap opens the list as a screen)
  and its list of libraries (`listLibraries` of `library.js`, as the desktop's pill; no New library on the phone); it imports
  `api.js`, `library.js` and `roots-banner.js` as they are, so another library is another page and an update shows
  the same banner. `tagpup/web/app.py` `PHONE_FILES` serves its html, css, manifest and icons (TagPup's alone);
  its modules are served as every page module is. It has no rail and no link to the Faces page. `mobile-browse.js` walks a section a level
  at a time, `mobile-grid.js` shows a view through library-source.js's card windows and `vgrid.js`, `mobile-photo.js`
  shows one photo large, swiped through with `web/common/swipe.js`, the swipe the desktop page uses too, and zoomed with
  `web/common/image-zoom.js`. `mobile-tabs.js` is its bar of tabs at the foot of the screen (Albums, Today, Recent, Library,
  Collections): a tab is a screen of `mobile-screens.js` and a press is `openScreen`, so Back goes to the screen it was
  pressed on; a gathering is reviewed on the desktop (owner, 2026-12-20). `mobile-albums.js` is Albums, read and worded by the desktop's `album-page.js`; its tab and screen are
  taken out while Albums are hidden (`web/common/features.js`). The person's account is Account, the bar's last tab, a
  link to My account while someone is signed in (`mobile-account.js`), never a screen. Browse rows and the People strip at its top show covers from `GET /api/library/covers`
  (`tagpup.services.library_view.covers`: each row's first photo by the views' order and its thumbnail's URL, read from the
  index alone, nothing stored), asked by `mobile-browse.js` for the rows near the screen, at most 24 at a time.
  `mobile-edit.js` is its Edit sheet, a history step of its own over the photo: a tag added
  or taken off (behind an Undo) through `/api/photos/write` (op `tags`, by id), the title and Date Taken through `photo-write.js`, each
  write of the page in turn after the one before it.
- No build step. Tests import the modules (`node --test tests/frontend/*.test.mjs`), jsdom loads a page's
  modules in import order for whole flows (`tests/frontend/harness.mjs`).

## Testing

| What | How |
|---|---|
| core | Plain unit tests. |
| store, services | A temporary library in a home of its own (`tests/own_home.py`, `tests/service_fixture.py`); rows seeded as the indexer stores them (`tests/photo_rows.py`). |
| files, ml | Temporary files; real ExifTool where a file is written; no test loads a model. |
| web | Flask's test client: no sockets, no ports, no sleeps (`tests/web_client.py`). |
| pages | Modules directly; a few flows in jsdom. |
| performance | A sandbox run in a real browser (`scripts/measure_*.py`); a claim is about a user action. |

The whole Python suite is `tools/run_tests.py`. The linter runs inside it (`tests/test_lint.py`).

## Where the old sections went

Every section of the former `ARCHITECTURE.md` is in `docs/history/`, unedited. Code comments and tests that say
"docs/ARCHITECTURE.md, phase 9d-1" or "...'Roots and machines'" mean the section of this table.

| Former section | Now in |
|---|---|
| Runtime | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Data model | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Frontend | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Testing | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Where everything goes | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phases | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 1: Foundations | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 2: Services | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 3: Store | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 4: Data model | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 4.5: One owner for each rule | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 5: One server | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 5.5: Models in the package, one composition root | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 6: Pages | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 6.5: No shims | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 7: MCP | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 7.5: A journal for every bulk edit and migration | [history/ARCHITECTURE_jobs_sync_journal.md](history/ARCHITECTURE_jobs_sync_journal.md) |
| Phase 7.6: Settings in the library, and a gear on each page | [history/ARCHITECTURE_jobs_sync_journal.md](history/ARCHITECTURE_jobs_sync_journal.md) |
| Phase 8: Sync | [history/ARCHITECTURE_jobs_sync_journal.md](history/ARCHITECTURE_jobs_sync_journal.md) |
| Phase 8.5: Activity | [history/ARCHITECTURE_jobs_sync_journal.md](history/ARCHITECTURE_jobs_sync_journal.md) |
| Which program holds a file (lock owners; the Activity File access probes were deleted 2026-10-11) | [history/ARCHITECTURE_jobs_sync_journal.md](history/ARCHITECTURE_jobs_sync_journal.md) |
| Roots and machines | [history/ARCHITECTURE_roots_and_markers.md](history/ARCHITECTURE_roots_and_markers.md) |
| Phase 9: Library views | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9a-1: the derived tables the views stand on | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9a-2: the thumbnail cache, the library views' query service and their routes | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9b-1: the windowed grid, and the folder view on it | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9b-2: a library source for the grid | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9c: the navigator, the move between a folder and its view, stale marks, the grid's keys | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9d-1: bulk edits by photo id, as a job; a selection's tally | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9d-2: editing across folders -- the selection by id, bulk edits through the job, the strip, the tally | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9, the owner's review: several rows at once, People by branch, one sort | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| The owner's first review of the library views | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| The owner's second review of the library views | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9e-1: search on the server | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Phase 9e-2: the search page | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Identity by id | [history/ARCHITECTURE_identity.md](history/ARCHITECTURE_identity.md) |
| People by id, stage 2 | [history/ARCHITECTURE_identity.md](history/ARCHITECTURE_identity.md) |
| Ideas taken from Windows Live Photo Gallery's database | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Faces on the photo | [history/ARCHITECTURE_faces_and_naming.md](history/ARCHITECTURE_faces_and_naming.md) |
| Name faces from tags | [history/ARCHITECTURE_faces_and_naming.md](history/ARCHITECTURE_faces_and_naming.md) |
| Backlog: face regions and the expensive results in the photo file | [history/ARCHITECTURE_faces_and_naming.md](history/ARCHITECTURE_faces_and_naming.md) |
| The library view's selection details navigate, and a photo has a way back | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Camera and lens words (the FTS5 table of them was dropped; a camera is now found in the photos' metadata, `search_index.cameras_with`) | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| Backlog: which photo fields are searchable | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| The owner's decisions for the three big projects | [history/ARCHITECTURE_faces_and_naming.md](history/ARCHITECTURE_faces_and_naming.md) |
| Phase 10: Family albums from many sources | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| After the re-architecture | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Decisions | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Progress | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |

Named things inside those sections that code and tests refer to by name:

| Name | Now in |
|---|---|
| Analyse-only Suggest | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Changing where a root lives | [history/ARCHITECTURE_roots_and_markers.md](history/ARCHITECTURE_roots_and_markers.md) |
| Faces and the photo's person tag | [history/ARCHITECTURE_faces_and_naming.md](history/ARCHITECTURE_faces_and_naming.md) |
| One owner of the graphics card | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Phase 9: the owner's review (written as "Phase 9, the owner's review") | [history/ARCHITECTURE_library_views_and_search.md](history/ARCHITECTURE_library_views_and_search.md) |
| The `jobs` table (planned in the first Data model; never built, jobs live in memory) | [history/ARCHITECTURE_phases.md](history/ARCHITECTURE_phases.md) |
| Tree operations, by id | [history/ARCHITECTURE_identity.md](history/ARCHITECTURE_identity.md) |
