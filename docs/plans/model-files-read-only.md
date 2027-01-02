# The model files in a read-only mount, and the Linux lock past torch 2.5.1 (#6858)

Status: built 2027-01-02: MF 50b918476, ML 0e46c1203, MM 4f130fa47; #6858 fixed. Planned 2027-01-01, three units (MF, MM, ML), one stage, a feature end (the whole suite, the Linux run).

Finding #6858 (`wrong`, the security reviewer on linux-install L7b): in a container the model files sit in the app
volume (host.environment's HF_HOME and TORCH_HOME under `<installed>/cache/...`), written by the uid the server runs
as and checked by nothing at start. Code running as that uid can plant a TorchScript detector `.pt` or an open_clip
`.bin` that the server loads after a restart, past attestation's check of the version's files. The Linux lock pins
torch 2.5.1, the last release with CVE-2025-32434 (code run by a `weights_only=True` load).

## The decisions

- DECISIONS 2027-01-01, IN THE CONTAINER THE MODEL FILES LIVE IN A READ-ONLY MOUNT, AND THE LINUX LOCK LEAVES TORCH
  2.5.1: "Read-only mount (Recommended)"; "Yes, Linux lock too (Recommended)". The owner's go: "Yes, 6858" (2027-01-01).
- Decision for MF, MM, ML: DECISIONS 2027-01-01 (IN THE CONTAINER THE MODEL FILES LIVE IN A READ-ONLY MOUNT, AND THE
  LINUX LOCK LEAVES TORCH 2.5.1), the owner's go "Yes, 6858" of 2027-01-01.

Settled here by the project's rules (none is one-way; each is the main session's to overturn):
- **The detector's two `.pt` files are copied as the admin drops them, their SHA-256 said, not held to a pin.** No
  published hash exists (they are made by conversion, scripts/make_scrfd_torchscript.py, and a trace is not judged
  byte-reproducible across machines), and a pin of one owner's files cannot be in the public image. The adversary of
  #6858 is the server's uid. It cannot write the read-only mount, and the drop folder is kept out of its reach:
  `compose.py set-up` refuses a face-models folder equal to, under or holding the photos folder (which TagPup mounts
  read-write), and refuses its own folder under the photos folder (the `.env` and serve files there); the fill copies
  no detector from a drop folder or a file that is group- or other-writable, said. The mount plus the drop's own
  permissions are the stopping line. AdaFace's safetensors is a public file and is held to its published hash; so is
  every file of the photo model.
- **A file only missing does not stop TagPup.** No face files dropped, or no route to Hugging Face for a photo model
  not yet filled: the fill says which files are missing and ends 0, TagPup starts, and Suggest or an index says the
  model is missing when asked, as on Windows today. **A file that fails its pin stops the start**: present in the
  folder or the drop but not the pinned bytes, or a download that is not; the fill removes it, says so, and ends
  non-zero, so `up` fails and TagPup is not started (it occurs only when the volume was written outside the fill, a
  disk fault, or a bad download).
- **The fill reaches the network only for a pinned file missing from the folder**; every `up` re-hashes the folder
  offline (about 4.9 GB).
- The photo model's pins change only with a new image. A release whose pins differ from its image's is not refused
  (live: 0, no pin has changed): its server finds the image's files, or says a missing one. The first pin change is
  that case's instance.
- The old `<installed>/cache/` folders of an app volume are not removed by anything (live: 0 installs outside the test
  harness).

## What it leaves for later

- **Windows.** Windows keeps torch 2.5.1 (PyTorch's cu121 index ends there) with a model cache the service's account
  writes: the same exposure as #6858's, outside a container. The owner decided it for Windows's same exposure on
  2027-01-01: "Container now, Windows later (Recommended)" (linux-install L7b, #6848). It goes with the Windows unit
  that answer leaves; this plan records no row of its own for it.
- **A torch past 2.15 on Linux.** ML held the Linux locks at torch 2.15.0+cpu (torchvision 0.29.2+cpu): 2.16.0, the
  newest uv resolves, has no `torch.jit.load`, which `tagpup/ml/scrfd_adaface.py` loads the face detector's two
  TorchScript files with (#6946, decided). Moving past 2.15 needs the detector made by `torch.export` instead: the
  owner's call, with its own plan.

## What holds already (the sweeps and reviews, 2027-01-01)

- `tagpup/ml/photo_models.py` names every model file (`model_files`, `hub_cache`, `face_weights_folder`) from HF_HOME
  and TORCH_HOME; the storage view (`tagpup/services/storage.py:95`, counts only, offers no removal) and the loaders
  follow it. `ScrfdAdaFace()` gets no folder from a caller (`tagpup/runtime.py:550`).
- A SigLIP load reads three files of the hub snapshot `timm/ViT-SO400M-14-SigLIP2` at commit
  `f9e2bfdc4807cd0fbadf67301e45193d6f330c20` (`refs/main` names it, read raw by huggingface_hub):
  `open_clip_model.safetensors` (4,541,931,176 bytes, LFS sha256
  `bd5884118e72b5cc24c37cff23b8d202e2c3dac723b8a150901b022785235626`), `tokenizer.json` and `special_tokens_map.json`
  (no LFS hash: their SHA-256 and size are computed from the Hub's bytes at that commit). It reads no
  `open_clip_config.json` (open_clip's own config; `timm_model_pretrained` is false) and must never find
  `open_clip_pytorch_model.bin`. The layout works with real files in `snapshots/` and no `blobs/` or links.
- `pretrained=<a file path>` is not an option: open_clip then skips the pretrained tag's preprocessing (SigLIP's mean,
  std, bicubic, squash), and every new vector would differ from the library's.
- huggingface_hub 1.20.1 offline (`HF_HUB_OFFLINE=1`) reads `refs/main` and the snapshot's file and writes nothing;
  online it writes `.locks/`, refs and `CACHEDIR.TAG` even for a cached file, which fails on a read-only mount.
  `clip.py`'s cache-only try retries online when it raises (`clip.py:163-180`).
- AdaFace's `model.safetensors` (260,980,552 bytes) has the published LFS sha256
  `2ea535a43877bd3de8091903935c783ce335be66a9f8917fae9a7a18ae4bbf56`, equal to this PC's copy.
- No `torch.load`, torch.hub, torch.compile, numba or pickle load in `tagpup/`; the one code-running load is
  `torch.jit.load` in `scrfd_adaface.py:260`. HOME, TEMP and the uv cache stay in the app volume and nothing loads code
  or a pickle from them (PYTHONNOUSERSITE is set).
- `tools/lock_packages.py:50-51` makes the Linux locks keep `locks/cpu.txt`'s pins (torch 2.5.1+cpu, sympy 1.13.1),
  and `tests/test_github_tests_what_a_server_installs.py:221-226` holds the Linux locks at the Windows locks'
  versions. PyTorch's cu121 index ends at 2.5.1, so Windows's GPU lock cannot move.
- `tests/test_layers.py`: `deploy` may not import `ml`. The fill is the models' (tagpup/ml); deploy names only the
  mount point and the entry.
- `tests/test_the_container_is_defined_safely.py` holds today: every service `restart == "unless-stopped"` (88-89),
  exactly one network (97), `placed` equal to three services (101-104), TagPup's `volumes[2:]` one bind (132-134),
  named volumes never a host folder (135), the image's uid in three spellings (390-391). The contract table is
  `docs/domains/integration-contracts.md` (row 123 the image's files).

## The design

**The pins and the fill (MF).** The pins are a field of each MODELS row of `tagpup/ml/photo_models.py` (revision, and
each file's name, SHA-256 and size) and one beside RECOGNISER_FILE (AdaFace's SHA-256 and size): the one owner of the
model files' names. `tagpup/ml/models_folder.py` (stdlib and photo_models alone, no torch) fills a folder, given the
folder and a drop folder:
1. it holds an exclusive lock on a file of the folder for its whole run (a second fill waits);
2. every entry that is not a pinned file, not `refs/main`, not the lock file and not one of
   `photo_models.face_weights()`' names (a `.part` of an interrupted fill, a `.bin`, a link, an extra folder) is
   removed, said; only `face_weights()`' names are ever copied from the drop;
3. each pinned file present is hashed; one that fails its pin is removed, said, and the fill ends non-zero;
4. each pinned photo-model file missing is downloaded at the pinned commit (never `main`) to one temporary name in the
   folder, stopped past its pinned size, hashed, then renamed into
   `huggingface/hub/models--<org>--<name>/snapshots/<commit>/`; a download that fails its pin is removed and ends the
   fill non-zero; no route ends it 0, said;
5. `refs/main` is a kept entry: written, through a temporary name, whenever its bytes are not the pinned commit's 40
   characters exactly (no newline);
6. the drop: AdaFace's file held to its pin (not copied, and non-zero, when it fails); each detector `.pt` copied,
   through a temporary name, when it differs from the folder's copy and neither it nor the drop folder is group- or
   other-writable, its SHA-256 said; a detector the drop no longer holds is kept (see "How it fails");
7. files 0444, folders 0755; a sentence per model: filled, held, missing (which files, and how to put them).

**The sentences (MF).** In a container (serving.CONTAINER set by the host), `scrfd_adaface.missing_weights` names the
`face-models` folder beside the compose file (or the one `TAGPUP_FACE_MODELS` names), `docker compose up -d` to run the
models step and `docker compose logs models` to read what it said, the face model reading the flag itself through
`serving.in_a_container()` when it says it, as `clip.py` does (MF, as built: a flag passed through
`tagpup.runtime._build_faces` changed a call three tests of the runtime hold); never a
folder the server cannot write. Before a load, `clip.py` asks `photo_models` which pinned files of the model are not in
the folder and says them with the models step, as `missing_weights` does, and makes no second try when HF_HUB_OFFLINE is
set by the environment (a half-filled model never reads "Failed to download file (open_clip_pytorch_model.bin)").
Windows's sentences are unchanged.

**The mount (MM).** A named volume `models`, mounted read-only in TagPup's service at one path (`host.MODELS`, spelled
equal in `deploy/container/compose.py` and the Dockerfile, held so by a test, as KEY_FILE is). The container arm of
`host.environment` gives the server `HF_HOME=<MODELS>/huggingface`, `TORCH_HOME=<MODELS>/torch` and
`HF_HUB_OFFLINE=1` (HF_CACHE and TORCH_CACHE removed); the image's ENV gives a CLI run by `docker exec` the same three,
held equal to the host's. The Dockerfile makes the mount point, owned by the fill's uid, with nothing below
it: Docker fills a new volume with what the image holds there, and the fill refuses a folder that holds entries and no
`.fill.lock`, so TagPup would never start. A test holds it (`tests/test_the_container_is_defined_safely.py`).

A one-shot service `models` of the compose file:
- `entrypoint:` overridden to `/opt/tagpup/fill-models`, a second entry bake.py writes: the image's Python
  (`attestation.IMAGE.python`) with `-I -c`, putting the baked release's code (`<Tools>/drop/<tag>/code`, root-owned)
  first on sys.path as `host.FILES_ASK` does (host.py:198), then running `tagpup.ml.models_folder` on the mount and the
  drop; never a version of the app volume (`compose.APP` is in no part of it);
- mounts the `models` volume read-write and the drop folder read-only (a host bind,
  `${TAGPUP_FACE_MODELS:-./face-models}`, `create_host_path: False`; `compose.py set-up` makes the empty `face-models/`
  folder beside the compose file, `--face-models <folder>` names another, refused under/holding/equal to `--photos`,
  and set-up refuses its own folder under `--photos`), and nothing else: no app, no home, no photos, no secret;
- runs as a uid of its own (one constant, `compose.FILL_UID`, equal to the Dockerfile's chown, held by a test), neither
  0 nor TagPup's; `set-up --uid` equal to it is refused;
- has compose.LOCKED's flags but `restart: "no"`, and a network of its own (outbound only, no fixed address, holding
  no address of `serving.CONTAINER_NETWORK` and no other service);
- TagPup's service `depends_on` it with `condition: service_completed_successfully`. A Docker restart of TagPup alone
  does not run it, safe because the mount is read-only. (That compose runs an exited one-shot again at every `up` is
  read from compose's documentation: no session runs Docker, so the owner's harness confirms it; see "The owner's
  harness checks".)

The docs (MM): attestation.py's and host.py's docs (attestation.py:28-31, host.py:67, :85-87, :181-183) and
docs/CONTAINER.md (line 22-24, the drop folder and its permissions, the first `up` waiting on 4.6 GB, each `up`
re-hashing, `docker compose logs models`, `docker volume rm tagpup_models` to forget a detector) say the models are
held at each `up` and read-only between, the detectors as dropped, and keep the two caveats that stand (a process
running now; a file changed between the check and the read).

**The lock (ML).** The Linux locks take `locks/cpu.txt` and `locks/test.txt` as constraints less a named set (torch,
torchvision, and what uv reports they drag: sympy), from one place in `tools/lock_packages.py`; the test that holds the
Linux locks at the Windows locks' versions exempts exactly that set, holds torch at 2.6 or later and torch and
torchvision at the `+cpu` build. The version: the newest torch and torchvision pair uv resolves with the other pins
whose proof passes; failing that, 2.6.0 and 0.21.0, said why. Windows's locks (cpu.txt, cu121.txt, test.txt) do not
change. A release built after ML carries a new lock, so its image is a new image (attestation's check 4).

## The units

| unit | what | domain | files | depends on |
|------|------|--------|-------|------------|
| MF | The model files' pins, and the fill that holds a folder to them; the sentences of a missing model in a container | Views-AI | tagpup/ml/photo_models.py, tagpup/ml/models_folder.py (new), tagpup/ml/clip.py, tagpup/ml/scrfd_adaface.py, tests/test_the_models_folder_is_filled_to_its_pins.py (new, V86), tests/test_tagpups_models_are_where_their_libraries_keep_them.py, tests/test_scrfd_adaface_faces.py, tests/test_switching_a_librarys_photo_model.py, tests/test_rules_have_one_owner.py (the loads' guard), tests/owners.py (V86), .claude/agents/tagpup-owner-views-ai.md (Scope, V86), docs/domains/views.md, docs/AI_PIPELINE.md | none |
| MM | The model files in a read-only mount, filled by a one-shot step at `up` | Integration | tagpup/deploy/host.py, tagpup/deploy/attestation.py (doc), deploy/container/compose.py, deploy/container/bake.py, deploy/container/Dockerfile, .github/workflows/release.yml (the smoke), docs/CONTAINER.md, docs/domains/integration-contracts.md (row 123, new row 125), .claude/agents/tagpup-owner-integration.md (I138), tests/owners.py (I138), tests/test_the_container_is_defined_safely.py, tests/test_a_release_is_built_from_a_commit.py, tests/test_the_host_keeps_the_server_running.py | MF |
| ML | The Linux locks leave torch 2.5.1 | Integration and Views-AI | tools/lock_packages.py, locks/linux-cpu.txt, locks/linux-test.txt, tests/test_github_tests_what_a_server_installs.py, docs/DEVELOPMENT.md (the locks' lines) | none |

MF and ML share no file and run side by side; MM stacks on MF (the entry runs MF's module; both add to
tests/owners.py). Scenario ids: MF takes V86 (the models folder filled to its pins), MM I138 (the container's models
mount), the next free on 2027-01-01. #6858 is closed by the closing run once MM and ML have merged (fixed: MM the
mount, ML the lock).

## How it fails

- **Interrupted part-way** (a download cut, the PC off mid-fill): a temporary file is left, never a pinned name; the
  next fill removes it and downloads again. A rename is the only step that gives a file its pinned name.
- **A planted file**: the server cannot write the mount; a file there no pin names is removed at the next `up`; a
  pinned name with other bytes stops the start, said. A `.bin` beside the safetensors never survives a fill. A drop
  the server's uid could write (under the photos folder, or group- or other-writable) is refused, said.
- **Two at once**: a second fill (two `up`, or `docker compose run models`) waits on the first's lock.
- **A read that fails** (the drop not readable by the fill's uid, a file vanishing mid-hash): said; the fill ends
  non-zero for a pinned file it could not read, 0 for a drop it cannot list (the faces said missing).
- **An endless or wrong download**: stopped past the pinned size, removed, non-zero.
- **Offline**: a folder already filled is held offline and TagPup starts; an empty one starts TagPup with the models
  said missing.
- **What the owner sees**: `docker compose up -d` says only that the models step failed, when it fails;
  `docker compose logs models` gives the fill's sentences (filled / held / missing, each detector's SHA-256); Suggest
  and the index say a missing model with the drop folder and those two commands; the storage view counts the mount.
- The owner's scenario: the first `up` on a NAS with no face files (TagPup starts, tags work, faces say what to drop),
  the admin drops the three files and runs `up` again; an update of TagPup from its Update page while working (the new
  version's server reads the same mount, offline); the NAS restarting the container after a reboot (no fill, the mount
  unchanged).
- A detector the admin removed from the drop stays in the folder until the volume is removed
  (`docker volume rm tagpup_models`, in CONTAINER.md); the mount is still read-only to the server.

## How it is proven

- MF: V86, `tests/test_the_models_folder_is_filled_to_its_pins.py`, in a temporary folder with a fake fetch: an empty
  folder filled, then `huggingface_hub.hf_hub_download(repository, name)` under HF_HUB_OFFLINE (no torch, no model
  load) asked for each of the three pinned names gives the pinned file, and `refs/main` is the 40 characters exactly;
  a second fill keeps `refs/main` and the files; a changed pinned file, a download past its size, a failed download
  and a failed AdaFace drop each end non-zero and leave no file under a pinned name; a `.bin`, a temporary file, a
  link and an extra folder removed; a detector copied and its SHA-256 said; a group-writable drop refused; a second
  fill waiting on the first's lock; offline with a filled folder ends 0, with an empty one 0 and the files said.
  `tests/test_rules_have_one_owner.py`: no `torch.load`, `torch.hub`, `pickle` or `np.load` in tagpup/, and
  `torch.jit.load` only in scrfd_adaface.py. The sentences' tests in test_scrfd_adaface_faces.py (139-157) and
  test_switching_a_librarys_photo_model.py (391-393, 417) follow the new words.
- MM: `tests/test_the_container_is_defined_safely.py` (I93, I138): TagPup mounts `models` read-only (its volumes
  app, home, models read-only, then the photos bind); the fill mounts it read-write and neither app, home, photos nor a
  secret; no service mounts app beside models read-write; TagPup depends on the fill's success; `restart: "no"` for
  the fill alone; two networks, the fill's holding no address of serving's; the fill's uid neither 0 nor TagPup's and
  equal in its spellings; set-up refusing a face-models folder by the photos and `--uid` equal to the fill's; the
  mount point's spellings equal; the Dockerfile creating nothing below the mount point; the image ENV's three variables equal to the host's; the `fill-models` entry's text
  (`IMAGE.python -I`, the drop's code, never `compose.APP`). `tests/test_the_host_keeps_the_server_running.py:888`:
  the container arm's exact variable set gains HF_HUB_OFFLINE, HF_HOME and TORCH_HOME outside the installed folder.
  `tests/test_a_release_is_built_from_a_commit.py`: the smoke's `.args` gain a fourth, the fill's, `--network none`,
  and the models volume. The smoke mounts an empty models volume read-only into TagPup and runs the fill with an empty
  drop: it ends 0 and names the missing files (no download in CI). No session runs Docker: the smoke first runs at the
  next release.
- ML: the test above; the Ubuntu `linux` job runs the Linux tests on the new lock. A one-off proof on this PC, CPU, in
  scratch venvs (the new torch's Windows CPU wheels against 2.5.1+cpu; no test loads a model,
  tests/test_no_test_loads_a_model.py), through `ClipModel` and `ScrfdAdaFace.detect_and_embed` on one fixed picture:
  boxes and landmarks within 1e-4, face and photo vectors and a text vector at cosine 0.9999 or more, the token ids
  equal. The numbers go in the merge message, with the sentence that the Linux `+cpu` wheel itself first runs with
  weights on the owner's container.

## The owner's harness checks (WSL2, after MM merges)

No unit proves these: no session runs Docker. They are steps of the owner's harness (docs/CONTAINER.md, "Proof"),
which MM's docs add to its list, each reported by its last lines:
- `docker compose up -d`, then `docker compose logs models`: the fill ran and ended 0 (an empty `face-models/` says the
  three face files missing; the photo model filled, or said missing with no route).
- `docker compose up -d` again, with TagPup already running: `docker compose logs models` shows a second fill that
  held the folder offline. This is the unverified part: that compose runs an exited one-shot service again at every
  `up`. If it does not, the plan's "every `up` re-hashes the folder" is false, and MM's docs and the plan are changed
  before the image is published.
- `docker compose restart tagpup`: no new fill in `docker compose logs models`; TagPup running.
- `docker exec tagpup sh -c 'touch <host.MODELS>/x'`: refused (a read-only file system).
- The three face files dropped in `face-models/`, then `docker compose up -d`: the fill says each detector's SHA-256
  and AdaFace held; Suggest and an index of a folder find the faces models.

## References

docs/findings.md #6858; docs/plans/linux-install.md, "The container"; tagpup/deploy/attestation.py's doc;
docs/CONTAINER.md; docs/domains/integration-contracts.md.
