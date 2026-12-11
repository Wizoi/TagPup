# What is left of the old models

The old models are MTCNN + FaceNet (`mtcnn-facenet`) and OpenCLIP ViT-H-14 `laion2b_s32b_b79k`; the new ones are
`scrfd-adaface` and SigLIP 2 (`ViT-SO400M-14-SigLIP2`, `webli`). Owner, 2026-10-25: everything uses the new ones. A model
change means re-embedding everything and naming again, and that is taken as given: there is no mixed-model arm. What
stays of the old models, and why: DECISIONS 2026-10-28, THE OLD MODELS ARE DELETED.

**Live counts** (read-only through `db.readonly_uri`, 2026-12-09, each of the six libraries in `data/`): the settings hold
SigLIP 2 / webli and `scrfd-adaface`, and no MTCNN setting; `face_embeddings` holds `scrfd-adaface` vectors only (176,087 in
photo_index); `embeddings` holds one key, no ViT-H vector; `faces_detected` holds rows under `scrfd-adaface` alone. No data
of the old models is left in a library: what is left is the names below, kept for the journals and the old schemas.

## The table

| # | Where | What it does | Live instances | Action |
|---|---|---|---|---|
| 3 | `core/validation.py` `MTCNN_FACENET`; `services/settings.py` `NOT_FACENET`, `undo_check` | The old face model's name, for the values old journals hold and the refusal sentences: a switch to it, and the undo of each library's first switch (which inserted its `faces.model` row), are refused | 0 libraries on it, 0 FaceNet vectors | KEEP (DECISIONS 2026-10-28) |
| 11 | `services/journal.py` `RETIRED_FACES` and the other retired kinds (`journal.RETIRED`), `pass_check`; `services/retire_photo_vectors.py` `vectors_check` | The kinds the live journals hold from commands since deleted (`retire faces`, `retire vectors`, `delete old detector rows`): their undo is refused | One change of each in the live journals | KEEP until the baseline migration |
| 13 | `embed-photos`, `set-photo-model`, `retire-photo-vectors`, `services/photo_reembed.py`, `retire_photo_vectors.py`, `settings.photo_switch_on` / `covers` | Re-embed, declare, retire, for any photo key | Generic | KEEP as the photo half of the flow. The 5% gate (`covers`) is the check that the re-embed was done. Nothing in it is ViT-H's |
| 14 | `cluster-faces`, `tags-from-faces`, automatch | Naming again after a new model | Generic | KEEP: the flow's naming step |
| 16 | `store/schema.py` migration 33 (`FACENET_KEY`, `FACENET_BYTES`) | Frozen migration | Read by an older library or snapshot | KEEP (frozen) |
| 17 | `services/bake_reading.py` `OTHER_MODELS` | A bake under a key that is not the library's: that side is worked out | Generic (the next swap) | KEEP |
| 18 | `--skip-faces` | Index without faces | Generic | KEEP |
| 19 | Tests: `face_rows.FACENET`, `face_rows.py`'s face-pass seeding, `test_journal_undo_refusals.py`, `test_an_index_reads_a_bake.py` | Seed faces, settings and changes under FaceNet where a test is about the old model (its migration, its refusal) | Fixtures only | KEEP |
| 22 | `scripts/measure_pipeline_holdouts.py` | A measurement program on the models `photo_models.py` holds | 0 | KEEP |

The flow of a model change is: declare the new model (`set-photo-model`, the Settings page's switch), re-embed
(`embed-photos`; the index, after a face-model switch), name again (`cluster-faces`, `tags-from-faces`, automatch), retire
the old model's data (`retire-photo-vectors`).
