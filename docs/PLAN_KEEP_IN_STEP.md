# Plan: the indexer keeps a photo file and the index in step
Status: BUILT 2026-10-28: cut 1 (bc629f2a, 1c 75388194), cut 2 (c4faf60b, c453adb3, b5c4c51e, 7d4cbfce), cut 3 (4ffd2e90, 12a43fc2, 9ee88d73, 289399e1)

Owner's rule (DECISIONS 2026-10-27): the vectors and faces baked into a photo file are the data; the index holds a copy;
the indexer and sync keep the two in step on their own. `bake-photos` and `face-pass` were a one-time backfill, and the
owner never runs a bake again. A GPU client only saves other machines the computing.

Reviewed 2026-10-27 by the Files, Data, Integration and Views/AI owners (read-only). Counts below were taken read-only
that day: photos 59,524 / 1,635 / 1,309 (photo_index / ridge-track / harbour_parkrun); photo fingerprints 48,799 / 1,634 /
1,309; vectors whose stamp differs from the file's 74 / 0 / 0; photos with a current vector and no fingerprint 10,724 / 0 / 0.
No migration is needed (all three at schema 34).

## What went wrong

PHASE6_DESIGN 3.3 made the write side "a CLI command like embed-photos" and cut 4 (the no-card queue) "only if wanted";
every scenario in section 5 was about the backfill. The owner's goal ("I add or edit a photo and run nothing; its file and
its row agree") was never written as a scenario. Today: the indexer only reads a bake; nothing writes one; a file changed
outside the app is stuck (sync re-reads its row and leaves the vector, so the indexer skips it and the bake plan says
"changed since its vector, index it again", which can never succeed: 74 photos in photo_index).

## The one rule

A vector is current for a picture when its fingerprint row (`photo_fingerprints`) equals the picture's fingerprint.
(mtime, size) only spares the decode. One function, `photo_fingerprints.same_picture`, answers it; the indexer, sync and
baking all call it. A file's bake is current when its keys equal the library's and its Fingerprint equals the row.
Sync decides and queues (it still writes no file); the index job acts (adopts, computes, writes).

Per photo: file bake current, row not -> the row adopts it, no GPU. Row current, file lacks a current bake -> the file is
written from the row (journaled, one change per folder). Both current -> nothing. Picture changed (different fingerprint)
-> computed again, written to both. A metadata-only write (XMP, IPTC, keywords) never makes a vector stale.

## Scenarios (what the owner does -> what they must see; test file; rule owner)

1. **I never run a bake command.** A photo copied in goes watcher -> sync -> index -> file baked; no prompt asks the owner to run anything. NEW `test_a_folder_keeps_its_bake_on_its_own.py` (Integration); cuts 2-3.
2. **A new photo or folder is added.** Indexed; its file holds a bake matching its row; a second run writes nothing; History shows one "bake photos" change per folder. `test_an_index_reads_a_bake.py` (F11) lifted; `baking.plan_photo`; cut 2. A photo whose vector Suggest or a re-embedding pass made (no fingerprint row: 9,882 in photo_index, 2026-10-28) is owed its bake too: sync queues its folder, the index bakes it with no model (`photo_fingerprints.NO_FINGERPRINT`, `adopt`); `test_the_index_writes_the_bake.py`.
3. **XMP or keywords written by another program** (the three photos whose corrupt XMP was cleared). Nothing is recomputed, no GPU; the stuck state is gone; the bake is written back from the row. `test_sync.py` (F4) + F11; `photo_fingerprints.same_picture`; cuts 1-2.
4. **A picture is cropped in an editor.** Fingerprint differs: vectors computed again, file re-baked; old boxes are never kept on a new picture (faces of a changed picture stay People's existing rule, #885 #336). F11; cuts 1-2.
5. **Keywords saved rapidly in the app.** Each save restamps the vector; nothing queued, no bake rewritten. `test_tag_writes_keep_the_index_true`; unchanged.
6. **A folder is copied to a client with no GPU.** A current bake is adopted with no card; a photo without one is worked out on the processor (today's behaviour). Never a stale bake taken as current. NEW `test_a_machine_without_a_card.py`; cut 2.
7. **Two libraries hold one folder.** Each adopts the other's bake; neither rewrites a bake that is current by keys + fingerprint because its face rows differ. `test_scenario_two_libraries_share_a_folder` (F5); cut 2.
8. **A keyword save and an index bake hit one file together.** One meets a conflict, the file is not overwritten, the keywords are kept, the next run settles it. `test_file_changes_one_at_a_time` (F1); no change to the owner.
9. **The file is edited in Explorer between plan and write.** A conflict, never overwritten. `test_bulk_writes_start_from_the_file` (F3).
10. **The share goes to sleep mid-folder.** Files already written stay done; the rest are untouched; nothing is called missing; the next index resumes. A share that is slow to wake (first answer after idle took 1.3 s, measured 2026-10-27, where the share's deadline is 1.0 s and it is then "away for 30 s") must not make the whole library unreadable: the 2026-10-27 ridge-track backfill run counted all 1,634 photos "could not be reached" in seconds, wrote nothing, and exited 1. The run waits out the away period and retries a folder before it counts a photo unreachable. `test_a_share_asleep` (F7); `shares.bounded`; cut 2.
11. **The app is killed between a file write and its row.** The next start settles it; the fingerprint row follows in the done transaction. `test_the_index_writes_the_bake.py`; cut 2.
12. **An update is installed mid-run.** The drain waits for the index's folder; nothing half-written. `test_server_drain`, `test_one_library_three_programs` (I2/I3); cut 2.
13. **A face is gone from the library's rows but its file's bake holds it.** The file keeps it: a bake current by keys + fingerprint is never rewritten (DECISIONS 2026-10-27), its mtime does not move; the face does not come back in the library while the photo keeps another face (the index takes faces from a bake only for a photo with no vector or never examined); a photo whose last face is deleted (dedupe, the undo of a face pass) is never examined again and takes the bake's faces back. The app's pages have no delete-a-face action ("not a face" is an exclusion, which the bake ignores). `test_the_index_writes_the_bake.py`, `test_a_bake_is_planned_from_the_library.py`; cut 2c.
14. **A bake is not an operation I undo.** A bake stamps the index's values on the file; if the picture later changes (a rotation, an edit), the next index bakes over it; a keyword changes no bake. History lists no bake and offers no undo of one. `test_undo_after_every_later_kind` (D2) loses its bake rows; cut 2.
15. **I install this version with the backlog still open** (59k / 1.6k / 1.3k unbaked, about 223 never-examined photos, the 74 stuck, the 30 Pixel JPEGs, the 3 cleared-XMP photos). Sync and the index bring every library in step on their own, paced, resumable, the card taken one turn at a time; I run no command and see progress in Activity. NEW, in the cut-1 scenario file; cut 2.
16. **The model changes.** Old-key bakes count as other models; vectors computed and files re-baked (decision below). `test_switching_a_librarys_photo_model.py` (V12); cut 2.

## Cuts (each <= 1,200 lines, one concern, trunk whole after each)

All DONE (2026-10-27): cuts 1 (1a, 1b, 1c), 2 and 3 are merged.

1. **The fingerprint is a vector's currency (~350).** `same_picture`; `search.current` also checks the vector; the indexer keeps and restamps on a matching fingerprint with no GPU; sync queues a changed file whose vector stamp no longer describes it (same path new files take); `plan_photo` compares keys + fingerprint. Deletes `CHANGED`, `size_changed`, sync's "left as they are / fix by hand" paragraph. Fixes the 74 and the three photos. Reviewers: Files, Data. Also (owner, 2026-10-27): a photo NEVER EXAMINED (no face row and no `faces_detected` record for the current face model; the same test `baking.plan_photo` calls NEVER_EXAMINED) is work for the indexer (faces detected on the picture as shown, vectors kept). NOT "no record": 49,335 photos of photo_index have no record, 49,112 of them hold faces from the old model, and would all become GPU work. Built in two pieces: 1a the store functions, `search.current`, sync and `plan_photo`; 1b the indexer loop; this finds the 223 turned photos of photo_index (counted 2026-10-27: Orientation 6 x216, 8 x6, 3 x1) and, later, every photo after a face-model switch.
2. **The indexer writes the bake (~600).** After each folder's batch is recorded and the card turn is released, every photo `plan_photo` marks ToBake is written through `file_changes.write_fields`, one "bake photos" change per folder; the indexer hands its decode fingerprint and vectors over with no second decode. Reviewers: Files, People, Integration (contract rows 15, 16, 19, 28, 66; drain). A bake current by keys + fingerprint is never rewritten (decision 3 as superseded): no signal of a bake owed for an index-side change is built (no instance: TagPup has no delete-a-face action). Also: the closing line says "on the processor" when the processor did the work (`tagpup_cli.py:512`), and a scenario test, `test_a_machine_without_a_card.py`, proves a machine with no GPU adopts and writes bakes (it computes on the processor, as today; nothing new to build).
3. **DONE (2026-10-27). Delete `bake-photos`, `face-pass`, `baking_report`'s CLI and the launcher clause (removal only; never over budget).** The one-time catch-up is gone: leftovers are marked by touching the file or setting the vector's stamp to 0, and the ordinary sync does the rest. All owners skim.

Until cut 2 is installed there is nothing for the owner to run. The bake already running may be left or stopped.

## Decisions that are the owner's (recommendation first)

1. **DECIDED (owner, 2026-10-27): compute on the processor, as today.** A client with no GPU adopts a current bake with no card and works a photo out on the processor otherwise; no queue.
2. **DECIDED (owner, 2026-10-27): a bake is never undone.** It is not an operation: it is the index's values stamped on the file, and a later change is baked over it. No History row, no undo; the crash-safety record a write needs (settling a half-written file at the next start) stays as an internal record, not a change the owner sees. Supersedes PHASE6_DESIGN 6.3 ("journaled and undoable") for bakes written from now on; the 2,908 bake changes already in the three journals stay as they are.
3. **DECIDED (owner, 2026-10-27): the most recent change wins, and the fingerprint is how a change is told.** A picture that differs is a change of the file. Superseded for the index side (owner, 2026-10-27, DECISIONS "A BAKE CURRENT BY KEYS + FINGERPRINT IS NEVER REWRITTEN"): a bake whose keys are the library's and whose Fingerprint is the picture's is current and never rewritten, whatever faces it holds; no index-side change is written over it, and no 'newer' is told. Two libraries over one folder adopt each other's bake.
4. **A model switch re-bakes nothing by itself** (corrected 2026-10-28, DECISIONS "EVERY PHOTO IS BAKED"): the pass keeps vectors by stamp, no GPU reindex follows, the library records no bake key; the old line here ("the bake follows automatically") was a false premise. #2132.
5. **DECIDED (owner, 2026-10-27): delete `bake-photos` and `face-pass` once cut 2 is installed (cut 3).**

Low: the indexer's closing line said "worked out on the graphics card" for a processor-made vector; fixed in cut 1b (`runtime.on_the_card`, `bake_reading.Tally(card=...)`: "worked out on the processor", "needed no model").

Counted read-only 2026-10-27: the three cleared-XMP photos of photo_index (ids 39695, 39863, 40018) have NO fingerprint row. So cut 1's rule for a vector is: stamp matches the file -> trusted; stamp differs and a fingerprint row exists -> compare, same hash keeps and restamps with no GPU; stamp differs and no row -> computed again. The GPU is used for at most the 74 photos whose vector stamp differs now (3 of them are these).

Nothing is touched for the 223 never-examined photos of photo_index: once cut 1 is installed the next sync finds them itself (`photo_fingerprints.owed`, the answer the index gives too), counts them as never examined for faces, and queues their folders for the index; the library is not in step until the index has looked at them. Measured read-only 2026-10-27 on photo_index: 59,524 photos asked, 298 owed in 55 folders (223 never examined, 74 with a stale stamp, 1 with no vector), in 1.92 s on a process's first ask and 0.53 s on its second (the walk's time not included; the plan: the photos scanned, each vector found by the embeddings key, the never-examined by idx_faces_photo_id and faces_detected's key).

## Decided 2026-10-27 after the cut-1 reviews (owner)

- **A changed picture's faces are detected again** (a crop or any change of the pixels, told by its fingerprint). The indexer today runs detection and then keeps the old face rows (`record_batch(overwrite=False)`), throwing the new detections away: old boxes stay on the new picture, and a bake would write them into the file. The fix, in cut 2 before any automatic bake: a picture whose fingerprint changed drops its faces, crops and detection record as a rotation does (services/rotation.py) and takes the new detections; a person's name returns through the photo's person tags (names from tags), which are in IPTC/XMP and are not changed by a crop. The People owner reviews it.
- **A covering index on `embeddings`** (photo_id, model, mtime, size) so the stamp join of every sync and index start reads no vector row (migration 35, its own cut 1c, installed and run on the three live libraries before any other schema change). The Files owner measured the join at 1.2 to 5.1 s cold on photo_index against 0.26 s without it; the Data owner 0.28 s warm.
- Order now: 1 (fixes in review) -> 1c (the index) -> 2 (faces of a changed picture, the indexer writes the bake) -> 3. All done 2026-10-27.

