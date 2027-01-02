# The AI pipeline

How TagPup runs its models: which models, where each is set, what an index and Suggest do with them, the cuts a name is
given at, how a model is replaced, and the one graphics card they share. Owner: Views, search and AI (models, the card's
turn, Suggest, vectors), with People for who a face is and Data for the schema ([OWNERS.md](OWNERS.md)). The bake of the
vectors and faces into the photo files is [PHASE6_DESIGN.md](PHASE6_DESIGN.md) and
[PLAN_KEEP_IN_STEP.md](PLAN_KEEP_IN_STEP.md). The owner's choices behind it are in [DECISIONS.md](DECISIONS.md)
(2026-10-07, 2026-10-16 to 2026-10-28); the research report and the health review it started from are local archives,
not followed.

## 1. The models

| | Photo model | Face model |
|---|---|---|
| What | ViT-SO400M-14-SigLIP2, weights webli, through open_clip (`tagpup/ml/clip.py`), at its native 224; its tokenizer read with `tokenizers` alone | SCRFD 10g, looking at each photo in a square of 640 and of 1280 and merging the two, then AdaFace IR-101 (WebFace12M) on each face aligned by its five landmarks, in half precision, 32 faces at a time; all in torch (`tagpup/ml/scrfd_adaface.py`) |
| Vector | 1,152 floats a photo; a clip five, frame 0 in `embeddings`, frames 1 to 4 in `embedding_frames` | 512 floats a face, in `face_embeddings` under the model's key |
| Set by | the library's settings `model.name`, `model.pretrained` and the framing settings (`services.settings.PHOTO_MODEL`), which together are the key its vectors are kept under (`store.embeddings.model_key`) | the library's `faces.model`, `scrfd-adaface`, the one value the rule allows (`validation.FACE_MODELS`) |
| What the code knows of it | `tagpup/ml/photo_models.py`: the one pair TagPup holds, its zero-shot word cut (0.11) and that it is shown photos at its own size only | the smallest face kept, 15 px a side (`SMALLEST_FACE`); no new face under 40 px on its shorter side (`NEW_FACE_FLOOR`); the detector name its detections are recorded under (`detector()`, `{"model": "scrfd-adaface"}`) |
| Weights | the Hugging Face cache, read without asking the Hub when every file is there (`clip.cache_only`); three files of `timm/ViT-SO400M-14-SigLIP2` at one commit, each pinned by its SHA-256 and size (`photo_models.MODELS`) | three files in torch's checkpoints folder: the detector traced once for each square by `scripts/make_scrfd_torchscript.py`, and AdaFace's safetensors, pinned (`RECOGNISER_PIN`); a missing file is said in a sentence (`missing_weights`) |

In TagPup's container the weights are in a models folder the server cannot write, filled at each `docker compose up` by
`python -m tagpup.ml.models_folder <folder> <drop>` (docs/plans/model-files-read-only.md): the photo model's files
downloaded at the pinned commit only when missing, the face models' copied from the admin's drop folder (AdaFace held to
its pin, the detectors as dropped, each detector's SHA-256 said), what no pin names removed, and a file that is not its
pin removed with the fill ending 1, so TagPup is not started. A file only missing (no route, an HTTP error such as a
busy Hub's 503, an answer cut part-way, no face files dropped) ends it 0: Suggest and an index then
say the missing model with the drop folder, `docker compose up -d` and `docker compose logs models`, and the server,
told HF_HUB_OFFLINE, never asks the Hub. No load in `tagpup/` runs what a file holds but the detector's
`torch.jit.load` (`tests/test_rules_have_one_owner.py`, #6858). A folder that holds entries and no fill's `.fill.lock`
is refused untouched (the fill ends 1), and the lock file is the fill's uid's alone (0600).

All six libraries are on these two models (counted 2026-12-09). The weights of SCRFD and AdaFace are for non-commercial
research, accepted by the owner for this personal library (section 7, "Licences").

## 2. Principles

- **A model change is a library setting**, read through `tagpup.services.settings`, changed by a journaled change, never
  read from `config.ini`.
- **A model change adds and never replaces.** A new photo model's vectors are made beside the old under their own key;
  the library reads only its own key; the old vectors are retired only on the owner's word.
- **Never two re-embeds.** The key of a photo vector holds the model, the weights, the framing and the image size, so a
  change of any of them re-embeds every photo: decide them together.
- **Thresholds belong to a model.** Two models' cosines are not on one scale: every cut is read off a hold-out curve of
  that model, on unnamed faces too, never carried over.
- **The card takes turns** (section 3.5). Plan for 10 GB of card with the owner's desktop programs holding up to 6 GB.
- **Every bulk write is a dry run first**, `--apply` to write, a backup before, reporting what changed and not what was
  attempted.

## 3. The pipeline today

### 3.1 An index

The CLI's `index` (`tagpup_cli.py`) works a photo in two halves. The processor's half -- the decode, the picture CLIP is
shown, the face model's two squares (`PhotoEmbeddings.prepared`, the face model's `picture`) -- runs on 2 threads, 3
photos ahead (`tagpup.core.read_ahead`; `READ_THREADS`, `READ_AHEAD`), the pictures held within an estimate of 1 GiB
(`READ_AHEAD_BYTES`; each half says what it holds: `ClipModel.input_bytes`, `picture_bytes`; a larger photo is read
alone; process memory is not capped). The card's half (`PhotoEmbeddings.made`, `detect_and_embed`), the identity write
and every library write stay on the CLI's thread in order, 100 photos a transaction (`PHOTO_CHUNK`), their faces in the
next.

- A file that holds a bake under the library's keys whose fingerprint is the picture's gives its vector and faces
  without the card (`tagpup.services.bake_reading`); a bake that is stale, not whole or of another model is worked out
  as if the file held none.
- The photo is shown to CLIP upright; the face detector looks at it upright too, and each box is kept in the pixels as
  stored (DECISIONS 2026-10-27).
- A detection that no old face takes is made a new face only from 40 px on its shorter side (the model's `new_faces`),
  with its crop cut upright. A photo is recorded detected (`faces_detected`, under the model's detector name, with its
  count) whether or not it found a face.
- After its batches the index lets the card go, matches the faces it made against the decided faces read-only
  (`_match_new_faces`, `services.faces.automatch_new`: it says what Re-examine would name, and writes nothing;
  DECISIONS 2026-10-23), and writes the bake of each folder it recorded (`tagpup.services.bake_after_index`).

### 3.2 Suggest

A Suggest run takes its models through `Runtime.begin` (`tagpup.jobs.suggestions`, `tagpup.services.suggester`).
For each photo of the folder:
- its vector's 15 nearest photos in the library (`PhotoIndex.search`, a flat FAISS search on the processor, one thread:
  `tagpup/ml/vector_index.py`), each counted from a likeness of `NEIGHBOUR_CUT` (0.35), vote their tags, weighted by
  likeness and the folder's consensus; a clip is queried by its frame 0 and matched on its best frame
  (`suggesting.best_frame`);
- the zero-shot words (the library's candidate words and its tags' leaves, no person) are scored by CLIP's text tower,
  each kept from the model's word cut (0.11); each word's vector is kept in `tag_embeddings` under the model's key after
  its first use;
- a tag is offered, and written by Apply All, from a score of `OFFER_A_TAG` (0.60);
- its faces are read, or detected when the photo has no `faces_detected` row under the model's detector name, and a
  person is offered by the face model's cuts (section 3.3). A clip is offered tags only.
A Just look run (`remember=False`) keeps no vector and writes nothing.

### 3.3 Who a face looks like

One gallery, `clustering.FaceRows` (the named or decided faces, each with its photo's id and year), answers for every
matcher: the strip, Identify, Re-examine, Name faces from tags, Suggest and `cluster-faces`. A face is compared with each
person's closest face of the years around its own (`in_era`: one to five years by the person's age then, widened to five
faces; the year is the photo's Date Taken, `dates.era_year`), never with itself nor a face of its own photo. The margin
is how much more like the face its best person is than the next (`clustering.margins`).

The cuts are the face model's (`clustering.Cuts`, `cuts_of(model)`, asked by the key the vectors were read under):

| Face model | Name unasked: likeness / margin | Offer: likeness / margin | Group at | From |
|---|---|---|---|---|
| `scrfd-adaface` | 0.520 / 0.205 | 0.310 / 0.090 | 0.80 | the gate's open-set reading, pooled, at precision 0.99 (name) and 0.98 (offer); the grouping at FaceNet's impurity (section 5, phase 3) |

A name a face carries, or one given by hand, is never taken away by a cut. `cluster-faces` groups by DBSCAN at the
grouping cut with `min_samples` 1 (`services.identities`: a face like no other is a cluster of one, and the vote of a
cluster of one in a photo of two or more faces is its photo's keywords alone); Identify's grid groups with
`min_samples` 2 (`tagpup/ml/grouping.py`).

### 3.4 Changing a model

- **The photo model** (V12 to V14): `embed-photos --model NAME:WEIGHTS` makes the new model's vectors beside the
  library's own (`tagpup/services/photo_reembed.py`: a dry run first, resumable by what the new key holds, on a turn of
  the card, every vector made from the upright photo). `set-photo-model` (or the Settings page) switches, one journaled
  change refused while more than `UNPASSED_SHARE_ALLOWED` (5%) of the photos hold no vector under the new key
  (`settings.photo_switch_on`, its undo held to the same gate), and refused for a pair `photo_models.py` does not hold.
  `retire-photo-vectors` then deletes the vectors under every other key and Suggest's words under those models, one
  rowless change a key whose undo is refused (`retire_photo_vectors.vectors_check`); the snapshot before it is its way
  back. The recipe: [DEVELOPMENT.md](DEVELOPMENT.md), "Switching a library's photo model".
- **The face model**: there is one. A change of `faces.model` to anything else is refused by the rule, and an undo that
  would take a library off it is refused (`settings.NOT_FACENET`, `settings.undo_check`). A new face model would be a
  pass of its own, planned first.

### 3.5 The graphics card

One process on the machine has a model on the card at a time (`tagpup/ml/gpu.py`): a byte lock in the user's folder,
waiters in order by ticket, the holder saying what it does and since when (`card.json`), a waiter shown
`gpu_turns.waiting_line` and able to cancel. The CLI's index takes its turn by `Runtime.gpu_turn` before its first photo;
a Suggest run by `Runtime.begin`, at the first use of a model, until the run ends. A process holds one set of models at
a time: a run whose models differ from a run under way is refused (`gpu_turns.OtherModelsInUse`, #761). The server
keeps its models between runs and gives the card up as soon as another process waits; it lets them go after
`RELEASE_MODELS_AFTER_MINUTES` (5) unused (`Runtime.release_idle`). A model on the processor takes no turn. Nothing
outside `tagpup/ml/` loads a model or touches `torch.cuda` (`tests/test_gpu_single_owner.py`).

## 4. Who decides

| Decision | Who |
|---|---|
| Which photo or face model, its input size, the face-box coordinates | The owner (the person), on the owners' evidence |
| The precision a face is named and offered at, and so the cuts | The owner (the person) |
| Suggest's neighbour cut for clips (they keep 0.35 until then; V17 measures it) | The owner (the person) |
| When old vectors are retired | The owner (the person) |
| What is baked into a file | The owner (the person); Files and People owners design it (PHASE6_DESIGN.md) |
| How long the card is kept, idle release, the turn's mechanics | Views-AI owner; the owner for the card's sharing with other programs |

## 5. Where each choice comes from

Each phase below is the evidence for a value or a rule in force; the numbers are in section 7.

### Phase 0: Baseline (2026-10-16)

Measured in sandboxes on the old models (MTCNN and FaceNet, OpenCLIP ViT-H-14): the face detector was 69% of a photo's
index, the card was 20 to 31% busy and near full on large photos, batching photo vectors is safe (cosine 0.999998), and
on named faces held out by folder the margin over the second-best person tells right from wrong far better than
likeness. The hold-out is `tagpup/core/holdout.py`; the programs are `scripts/measure_pipeline_holdouts.py` and
`scripts/sandbox.py`.

### Phase 1: Plumbing

- **1b The read-ahead** (2026-10-17): the split of each photo's work into a processor half and a card half, and the
  read-ahead of section 3.1. On the same samples, before to after: an event folder 1.94 to 1.68 s a photo, the many-face
  sample 1.22 to 1.05; the rows identical (every box the same, vectors at cosine 1.000000).
- Not built, because they cannot pay: decoding once (after 1b the card waits for its next photo 1.6% of the run on the
  many-face sample, 0.2% on the event folder), batching CLIP's images, `cudnn.benchmark`, a warm indexer (owner,
  2026-10-17). A file that does not decode is skipped, logged and tried again next run; there is no skip-list (DECISIONS
  2026-10-17).

### Phase 2: Clustering and the margin rule

- **2a**: `cluster-faces`' last pass asked a likeness a face and a person at a time; asked once a run, 2,113 s to 202 s
  on a copy of photo_index, the names unchanged.
- **2b The margin rule** (owner, 2026-10-17): a name resting on likeness alone needs a margin over the next person, to
  name and to offer, worked out once over everyone named (`clustering.margins`). It gates names given from then on, never
  a name a face carries.
- **2c Density** (owner, 2026-10-17): `min_samples` stays 1. On a copy of photo_index every value from 2 takes 4,644 to
  6,457 names away, and precision on the faces named by hand, held out, is no better. Built from it: the vote of a
  cluster of one in a photo of two or more faces is its photo's keywords alone, asking the tag's gate.

### Phase 3: The face model

- **The choice** (owner, DECISIONS 2026-10-18): SCRFD 10g in torch at 1280 and 640, AdaFace IR-101, no second runtime;
  about 1.8 hours for photo_index against 9.3 for MTCNN and FaceNet (section 7, "The phase 3 spike"). Detector and
  recogniser were replaced together because the new recogniser's alignment needs landmarks the old boxes did not keep.
- **The carrying rule**: two boxes are one face at an overlap of 0.5 or more (`clustering.SAME_FACE`, `pairs`), named
  faces paired first.
- **The floor**: no new face under 40 px on its shorter side (owner, 2026-10-18): in one real folder 31 of 40 new faces
  were under it, smudges no one can recognise. An old face a detection of any size takes keeps it.
- **Merge 3 slice C, the gate's reading** (2026-10-20): the named faces of ridge-track and harbour_parkrun holding both
  models' vectors (2,849), held out by folder. The closed set counts the faces whose person has a face in another folder;
  the open set counts every named face, so a face alone in its folder is wrong whatever it is named. Read by margin:

| Pooled precision | Closed set, by margin: cut FaceNet / AdaFace | Recall FaceNet / AdaFace | Open set, by margin: cut FaceNet / AdaFace | Recall FaceNet / AdaFace |
|---|---|---|---|---|
| 0.95 | 0 / 0 (no cut: names every face) | 0.9616 / 0.9740 | 0.060 / 0.040 | 0.9195 / 0.9684 |
| 0.98 | 0.030 / 0.015 | 0.9452 / 0.9732 | 0.100 / 0.090 | 0.8683 / 0.9568 |
| 0.99 | 0.060 / 0.060 | 0.9195 / 0.9628 | 0.140 / 0.205 | 0.7874 / 0.9171 |

  By likeness at 0.99 on the open set the cut is 0.795 for FaceNet and 0.520 for AdaFace. The cuts of section 3.3 are
  AdaFace's open-set readings at 0.99 (name) and 0.98 (offer). The grouping cut 0.80 groups as impurely as FaceNet's
  0.885 on the same faces (33 wrong pairs; pair precision 99.68% against 99.48%), and AdaFace's curve is flat from 0.65 to
  0.82.

### Phase 4: Matching

- **4a Time-nearest matching** (2026-10-22, #1737): the one gallery and the era window of section 3.3. The owner kept the
  age-based window: on photo_index the era helps from about three years out. On a copy of photo_index the gate named
  9,614 faces at the cuts against 8,604, precision 0.9903 against 0.9909.
- **4b**: an index ends with a read-only matching of the faces it added (DECISIONS 2026-10-23). The precision of its
  decided faces, held out by folder on photo_index: 27,120 decided, 47 wrong, 0.9983.

### Phase 5: The photo model

The candidates were measured on 1,001 photos of photo_index held out by folder (section 7, "Phase 5 model spike"):
ViT-SO400M-14-SigLIP2 matches the old ViT-H-14's offered precision and beats its top-5 precision in about half the card
memory, at 224 (main session, 2026-10-24). SigLIP's cosines are lower, so its word cut is 0.11 (`photo_models.py`); the
offer floor 0.60 and the neighbour cut 0.35 are kept (DECISIONS 2026-10-24). photo_index's pass took 34 minutes.

### Phase 6: Bake into the photo files

Built: the index writes each photo's vector and faces into its file and reads them back (section 3.1). The design and
its rules (the key, the fingerprint, names never carried by the bake) are [PHASE6_DESIGN.md](PHASE6_DESIGN.md); the
index keeping the files and the library in step is [PLAN_KEEP_IN_STEP.md](PLAN_KEEP_IN_STEP.md).

## 6. Risks

| Risk | Handled by |
|---|---|
| A threshold carried to a model it does not fit | Each cut read off a hold-out curve of its model, on unnamed faces too (section 2) |
| A stale vector kept past a change in how a photo is read | The vector made from the upright photo; a rotation deletes it; a bake is read only at its picture's fingerprint |
| Two heavy jobs on one card | The turn (section 3.5); no two test runs at once |
| The card runs out of memory beside the desktop programs | SCRFD at 0.6 GB and AdaFace's fixed chunks against MTCNN's 8.6 GB; the read-ahead's reserve |
| A name lost in a model swap | Old vectors kept until retired; boxes carried by overlap; a backup and a copy first |

## 7. Measured numbers

Measured in sandboxes on copies of the libraries, on the owner's RTX 3080 (10 GB) with other programs holding about 1 GB
of it. Raw results (counts and numbers only) are kept outside the repository by the worker that ran them.

### Phase 0 (2026-10-16), the old models

| Measure | Value | Notes |
|---|---|---|
| Index, an event folder / the many-face sample, s a photo | 1.87 / 1.24; after 1b 1.68 / 1.05 | MTCNN 0.784 s of a photo, CLIP's forward pass 0.058 |
| `cluster-faces`, photo_index | 2,060 s; 202 s after 2a; 171 s after 2b | |
| Photo vector, batched against one at a time | cosine 0.999998 or more at batches 8 and 16 | 201 photos |
| Suggest, 224 against 512 (ridge-track, 117 tagged photos) | 224: precision 0.911 on 224 offered; 512: 0.895 on 228; recall 0.50 both | One library, coarse tags |
| Named-face precision, FaceNet vectors, photo_index (35,425 named, 281 people), held out by folder | By likeness: 0.9837 at 0.70, 0.9846 at 0.80, 0.9909 at 0.90. By margin: 0.9954 at 0.02, 0.9983 at 0.04, 0.9992 at 0.10 | Read on faces already matched; the hard faces are among the unnamed (#1532) |
| photo_index | 59,519 photos, 187,784 faces, 223 turned photos | Megapixels: median 10.0, p10 3.1, p90 20.0, max 192.9; 418 photos at 30 MP or more |

### The phase 3 spike: face detectors and recognisers (2026-10-18)

Phase 0's sample drawn again from photo_index (299 photos, the 10 with the most faces as "worst"), each candidate in a
process of its own, holding the card's turn. Seconds are means a photo after a warm-up photo; "card" is the run's peak
over what the card held before. The pass is photo_index's mix: its 59,518 readable photos by stratum times each
stratum's decode and detection seconds.

| Detector (long side) | Runtime | Detect s | Card MiB | Faces found: none / 1-3 / 4-9 / 10+ / worst | Named found, of 339 | Pass, decode + detect |
|---|---|---|---|---|---|---|
| MTCNN (full size) | torch | 0.679 | 8,580 | 0 / 117 / 401 / 1,969 / 3,180 | 339 | 8.81 h |
| SCRFD 10g, 640 | onnxruntime | 0.039 | 339 | 11 / 101 / 342 / 1,471 / 369 | 317 | 1.67 h |
| SCRFD 10g, 1280 | onnxruntime | 0.065 | 868 | 16 / 107 / 426 / 1,955 / 2,134 | 323 | 2.02 h |
| **SCRFD 10g, 1280** | **torch (onnx2torch)** | **0.036** | **567** | 16 / 107 / 426 / 1,955 / 2,135 | **323** | **1.53 h** |
| SCRFD 10g, 1920 | onnxruntime | 0.092 | 1,369 | 16 / 93 / 424 / 2,084 / 3,817 | 313 | 2.43 h |
| SCRFD 2.5g, 1280 | onnxruntime | 0.054 | 487 | 11 / 104 / 408 / 1,793 / 1,741 | 321 | 1.85 h |
| YuNet, 1280 | OpenCV, processor | 0.032 | 0 | 2 / 67 / 188 / 682 / 24 | 269 | 1.43 h |
| YOLOv8n-face, 640 | onnxruntime | 0.027 | 275 | 13 / 102 / 326 / 1,379 / 375 | 315 | 1.39 h |

SCRFD misses small faces at 640 and frame-filling ones at 1280; the two scales together find 326 of the 339 named, the
13 missed all small. Every miss of a named face is a face not found, not a box drawn to other edges.

| Recogniser | Faces from | Recognise s | Card MiB (torch's own peak) | Mirror cosine | Two photos' cosine | Pass with its detector |
|---|---|---|---|---|---|---|
| FaceNet | MTCNN | 0.025 | 4,439 (1,767) | 0.945 | 0.123 | 9.27 h |
| ArcFace R50 (w600k_r50), onnxruntime | SCRFD 10g 1280 | 0.045 | 9,009 | 0.924 | 0.041 | 2.07 h with the torch detector |
| **AdaFace IR-101 (WebFace12M), torch, half precision** | SCRFD 10g 1280 | **0.025** | 6,648 (2,268) | 0.930 | 0.040 | **1.81 h with the torch detector** |

As built (`tagpup/ml/scrfd_adaface.py`), timed on the sample's 10 worst photos with the turn held: detection 0.0064 s at
640 and 0.0148 s at 1280 on the card, torch's own peak 388 MiB; decoding 0.074 s and fitting both squares 0.053 s on the
processor; a whole worst photo (both squares, the merge, the alignment and AdaFace for about 210 faces) 0.25 s.

**Licences.** insightface's SCRFD weights and AdaFace's IR-101 weights (trained on WebFace12M) are for non-commercial
research; their code is MIT. Accepted by the owner for this personal library. YOLOv8n-face is AGPL-3.0; YuNet MIT.

### Phase 5 model spike (2026-10-24)

`scripts/measure_pipeline_holdouts.py models` and `table`. **Sample:** 1,001 photos held out by folder from photo_index,
each with a non-people tag, weighted to photos with many faces. The whole library (59,518 readable photos, the Pool
column) was embedded under each candidate in a sandbox copy, so the neighbours are the library's. The sample line that
`table` prints first: 46,063 photos with a tag that is not a person, in 2,289 folders; 1,001 held out, in 656 folders
(read from models-sample.json). HF cache sizes: ViT-H-14 laion2b 3.7 GB, DFN5B 3.7 GB, SigLIP 2 B/16 1.5 GB, L/16-256
3.4 GB, SO400M 4.3 GB: counted by hand 2026-10-24, not by the script. The card column is MiB over what other programs
held, reliable only with one candidate in a process (#1829). The DFN5B, SigLIP 2 B/16 and L/16 rows were measured before
`models` refused a candidate the table of photo models does not hold (#1837); a new model's row goes into the table first.

Speed and card (`table`):

| Candidate | Dim | s a photo, one at a time (read / forward) | s a photo, the pass | Card MiB over | Pool | Held out |
|---|---|---|---|---|---|---|
| ViT-H-14 laion2b_s32b_b79k 512 | 1024 | 0.221 (0.159 / 0.061) | - | 4182 | 59518 | 1001 |
| ViT-B-16-SigLIP2 webli native | 768 | 0.171 (0.148 / 0.023) | 0.034 | 790 | 59518 | 1001 |
| ViT-H-14-quickgelu dfn5b native | 1024 | 0.182 (0.148 / 0.034) | 0.040 | 4131 | 59518 | 1001 |
| ViT-H-14 laion2b_s32b_b79k 224 | 1024 | 0.179 (0.148 / 0.031) | 0.039 | 3985 | 59518 | 1001 |
| ViT-L-16-SigLIP2-256 webli native | 1024 | 0.190 (0.147 / 0.044) | 0.041 | 1813 | 59518 | 1001 |
| ViT-SO400M-14-SigLIP2 webli native | 1152 | 0.182 (0.145 / 0.037) | 0.039 | 2250 | 59518 | 1001 |

Suggest on the held-out photos (`table`):

| Candidate | Held out by | Top 1 P | Top 5 P / R | Offered P / R (n) | Words top 1 P | Words top 5 R | Neighbour cut | Floor | Word cut | Word pairs at 0.40 or more (right) |
|---|---|---|---|---|---|---|---|---|---|---|
| ViT-H-14 laion2b_s32b_b79k 512 | photo | 0.835 | 0.320 / 0.452 | 0.946 / 0.316 (1084) | 0.415 | 0.313 |  |  |  | 0 (0) |
| ViT-H-14 laion2b_s32b_b79k 512 | folder | 0.616 | 0.236 / 0.342 | 0.775 / 0.203 (849) | 0.415 | 0.313 | 0.396 (least; drops nothing) | 0.60 | 0.23 | 0 (0) |
| ViT-B-16-SigLIP2 webli native | photo | 0.779 | 0.356 / 0.459 | 0.932 / 0.267 (930) | 0.338 | 0.271 |  |  |  | 0 (0) |
| ViT-B-16-SigLIP2 webli native | folder | 0.568 | 0.245 / 0.335 | 0.764 / 0.172 (729) | 0.338 | 0.271 | 0.569 (least; drops nothing) | 0.65 | 0.11 | 0 (0) |
| ViT-H-14-quickgelu dfn5b native | photo | 0.804 | 0.273 / 0.419 | 0.940 / 0.299 (1033) | 0.358 | 0.277 |  |  |  | 2 (2) |
| ViT-H-14-quickgelu dfn5b native | folder | 0.587 | 0.201 / 0.310 | 0.749 / 0.195 (844) | 0.358 | 0.277 | 0.395 (least; drops nothing) | 0.65 | 0.27 | 2 (2) |
| ViT-H-14 laion2b_s32b_b79k 224 | photo | 0.824 | 0.315 / 0.449 | 0.931 / 0.316 (1102) | 0.407 | 0.316 |  |  |  | 0 (0) |
| ViT-H-14 laion2b_s32b_b79k 224 | folder | 0.625 | 0.235 / 0.341 | 0.760 / 0.204 (872) | 0.407 | 0.316 | 0.380 (least; drops nothing) | 0.65 | 0.24 | 0 (0) |
| ViT-L-16-SigLIP2-256 webli native | photo | 0.832 | 0.386 / 0.473 | 0.937 / 0.299 (1036) | 0.322 | 0.239 |  |  |  | 0 (0) |
| ViT-L-16-SigLIP2-256 webli native | folder | 0.616 | 0.271 / 0.356 | 0.777 / 0.195 (813) | 0.322 | 0.239 | 0.576 (least; drops nothing) | 0.60 | 0.12 | 0 (0) |
| ViT-SO400M-14-SigLIP2 webli native | photo | 0.837 | 0.397 / 0.479 | 0.933 / 0.307 (1068) | 0.355 | 0.243 |  |  |  | 0 (0) |
| ViT-SO400M-14-SigLIP2 webli native | folder | 0.626 | 0.274 / 0.354 | 0.778 / 0.207 (863) | 0.355 | 0.243 | 0.598 (least; drops nothing) | 0.60 | 0.11 | 0 (0) |

**What it shows.**
- (a) Suggest's neighbour cut, 0.35, never applies: no folder-held neighbour likeness is below 0.396 under the old model
  (the Neighbour cut column of every model is the least likeness it gave a neighbour, "drops nothing", not a cut it
  needs). Under the old model no word pair reaches 0.40 (the last column), so no zero-shot word was offered (#1821).
- (b) 224 equals 512 on recall and top 5; offered precision is 0.760 against 0.775 by folder.
- (c) DFN5B is worse than the old model; SigLIP 2 B/16 is not better. L/16 and SO400M match its offered precision (0.777
  and 0.778 against 0.775 by folder) and beat it on top-5 precision (0.271 and 0.274 against 0.236), at 1,813 and 2,250
  MiB against 4,182.
- (d) The pass is limited by decoding: about 33 to 40 minutes for the whole library under any model.
- (e) Caveat: tags Suggest wrote before the journal (it starts 2026-09-25) cannot be told from hand tags (`photo_tags` has
  no source column), which favours the old model.
- (f) SigLIP's cosines are lower than ViT-H's: for SO400M the least neighbour likeness is 0.598 (drops nothing) and the
  word cut 0.11, against 0.396 and 0.23 for the old model.

## 8. Keeping this current

A change of a model, a cut or a step of the pipeline changes sections 1 and 3 in the same commit; its measurement goes
in section 7 and the domain page ([domains/views.md](domains/views.md), and [domains/people.md](domains/people.md) for
faces). A decision goes into [DECISIONS.md](DECISIONS.md) as a dated row, linked from here, not repeated.
