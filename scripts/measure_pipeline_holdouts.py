"""The three gating checks of docs/AI_PIPELINE.md, phase 0. Numbers only: nothing it prints or writes names a photo
or a person.

    set TAGPUP_HOME=<the owner's home>      (the libraries are read through the home's machine map)
    .venv/Scripts/python.exe scripts/measure_pipeline_holdouts.py faces  --source data/photo_index.db --out <folder>
    .venv/Scripts/python.exe scripts/measure_pipeline_holdouts.py vectors --source data/photo_index.db --out <folder>
    .venv/Scripts/python.exe scripts/measure_pipeline_holdouts.py models --source data/photo_index.db --out <folder>
        --work <folder> [--candidates model:weights:size ...] [--packages <folder>] [--pool N]
    .venv/Scripts/python.exe scripts/measure_pipeline_holdouts.py table --source data/photo_index.db --out <folder>
    .venv/Scripts/python.exe scripts/measure_pipeline_holdouts.py clips --source data/photo_index.db --out <folder>
        --work <folder> [--sample N] [--keep-work]

* `faces` (c), read-only, no model: every named face of the library (services.identify.named_faces, the library's
  face model's vectors) is matched against the named faces of every OTHER photo -- held out by photo, never by face, so a face is
  never matched with its own photo's -- by the closest single face of each person (tagpup.core.holdout, which the
  gate of phase 3 reads too). The top person, its likeness and
  its margin over the second-best person give the precision of the top suggestion at each likeness cut and each
  margin cut, with the counts behind each point. A face whose person has no face in another photo cannot be matched
  by any recogniser and is counted apart.
* `vectors` (a): the stratified sample (sandbox.choose_sample), copied at the paths its rows have into
  a sandbox's copy of the library, embedded again by the runtime's CLIP model one photo at a time (the indexer's
  way, ClipModel.input_of and embed_input) and in batches of 8 and 16 (the picture the model saw, captured by a hook on its visual
  tower, stacked and run at fp16): the cosine of each against the vector the library holds. Expected 0.999 or more.
* `models` (b), phase 5: a copy of the library in `--work` (kept between runs, so a stopped run is taken up where it
  stopped) given every photo's vector under each candidate model (a model key of its own, in the copy only), and a
  held-out set of its photos with a tag that is not a person, weighted to many faces, scored by Suggest
  (services.suggester, a Just look run) under each model, left out by photo and by folder, at no neighbour cut:
  precision and recall of the tags offered (at Suggest's floor and others) and of its first 1 and 5 against the photo's
  own tags (people left out: they come from faces), the word path alone (with its precision at each cut), seconds a
  photo, the vector's dimension, the card's memory. Suggest's neighbour cut and the baseline's word cut are read on the
  baseline's likenesses: the table says the cut each model would need to keep what the baseline's keeps (cuts_needed).
  One file a candidate in `--out`, written as it is done. SigLIP 2's tokenizer needs `transformers`, which the venv
  does not hold: `--packages` names a folder holding it. `--pool N`, for a smoke run: each candidate embeds only N
  photos, the held-out ones and others drawn at random as their neighbours; the baseline's neighbours are still every
  photo's, so a pooled run checks the harness and compares nothing.

* `clips` (d), no model, on a copy of the library in `--work`: Suggest's neighbour cut (suggesting.NEIGHBOUR_CUT) read for clips
  (findings #2626): a clip is matched on the best of its five frames (PhotoIndex.search), so its likeness is the most of
  five draws, against its frame 0 alone. `--sample` photos with a tag that is not a person and every clip are searched
  under each, held out by photo and by folder: each neighbour's likeness by rank, clips and photos apart, and at each cut
  the share of the neighbour slots that clips take with the precision and recall of the tags Suggest offers from the
  neighbours alone (services.suggester.neighbours_model: the words, which the cut does not pass, would need CLIP). The
  owner sets the clips' cut from it (DECISIONS 2026-11-07); Suggest keeps 0.35 until then.

A candidate must be a pair the table of photo models holds (tagpup/ml/photo_models.py: its word cut is read from it, and
a pair it lacks would fail on the first photo with a zero-shot word), and a size only where the model takes one: `models`
refuses at the start otherwise. The DFN5B, SigLIP 2 B/16 and L/16 rows of docs/AI_PIPELINE.md, section 7, were measured
before the table refused unknown pairs. To measure a new model now, add its row to the table first, with a word cut (the
cut a first run says it would need, `table`'s Word cut column), then name it in --candidates.

Each check that loads a model takes the card in the owner's line (tagpup.runtime), in a sandbox deleted after.

Run ONE candidate a process for the card's figure: "Card MiB over" is the peak above what the card held 1.5 s before the
model loaded, and a model unloaded earlier in the same process leaves its allocator cache, which then counts as the other
programs' (#1829). The time and quality figures do not depend on it.
"""
import argparse
import collections
import json
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sandbox  # noqa: E402

import _root  # noqa: E402,F401
from tagpup.core import math_threads  # noqa: E402

math_threads.use(math_threads.WORKING)   # first: before anything loads numpy (tagpup.core.math_threads)

import numpy as np  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup.core import holdout, paths, processes, suggesting, vocabulary  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.services import identify  # noqa: E402
from tagpup.services import settings as settings_service  # noqa: E402

# ---- (c) the named faces ------------------------------------------------------------------------------------------

def faces_check(library, report):
    """(c), read-only: the precision of the top suggestion over the named faces, held out by photo and, stricter, by
    folder (an event's other photos: bursts and copies of one moment are in one folder); over every named face, and
    over the faces a person decided alone (services.identify.decided_faces: a name clustering gave at 0.80 or more
    would grade the curve by its own cut)."""
    started = time.time()
    _stamp, (ids, refs, matrix) = identify.named_faces(library)
    _stamp, (decided_ids, _refs, _matrix) = identify.decided_faces(library)
    people_ids = sorted({ref.id for ref in refs})
    report("  %d named faces (%d decided), %d people" % (len(ids), len(decided_ids), len(people_ids)))
    photo_of = {}
    for person in people_ids:
        for face in identify.person_faces(library, person, limit=-1)["faces"]:
            photo_of[face["id"]] = face["photo_path"]
    known = [i for i, face_id in enumerate(ids) if face_id in photo_of]
    decided = set(decided_ids)
    matrix = np.asarray(matrix, dtype=np.float32)
    answer = {"named_faces": len(ids), "decided_faces": len(decided_ids), "people": len(people_ids),
              "without_a_photo": len(ids) - len(known)}
    for label, rows in (("named", known), ("decided", [i for i in known if ids[i] in decided])):
        people = np.array([refs[i].id for i in rows])
        photos = [photo_of[ids[i]] for i in rows]
        answer[label] = {
            "by_photo": holdout.hold_out(matrix[rows], people, holdout.numbered(paths.key(p) for p in photos)),
            "by_folder": holdout.hold_out(matrix[rows], people,
                                          holdout.numbered(paths.key(os.path.dirname(p)) for p in photos))}
    answer["seconds"] = time.time() - started
    return answer


# ---- (a) the vectors again ---------------------------------------------------------------------------------------

def cosines(a, b):
    """The cosine of each row of `a` with the same row of `b`."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    return (a * b).sum(axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))


def cosine_summary(values, floor=0.999):
    """sandbox.summary of the cosines, with the least and how many fall below `floor`."""
    values = [float(v) for v in values]
    found = sandbox.summary(values)
    found.update(min=min(values) if values else None, below=sum(1 for v in values if v < floor), floor=floor)
    return found


def turned_apart(values, kinds, floor=0.999):
    """The cosines of the photos turned by their Orientation and of the rest, apart, and what each photo below
    `floor` is (its stratum, turned, megapixels): a vector kept from before CLIP saw photos upright reads low."""
    turned = [float(v) for v, kind in zip(values, kinds) if kind["turned"]]
    upright = [float(v) for v, kind in zip(values, kinds) if not kind["turned"]]
    return {"turned": cosine_summary(turned, floor), "not_turned": cosine_summary(upright, floor),
            "below": [dict(kind, cosine=float(v)) for v, kind in zip(values, kinds) if v < floor]}


def _model_sandbox(source, report):
    """A sandbox with the library's copy, its roots placed in it: (folder, the copy, {root: place})."""
    folder = tempfile.mkdtemp(prefix="tagpup_holdout_")
    report("sandbox %s" % folder)
    os.makedirs(os.path.join(folder, "data"))
    target = os.path.join(folder, "data", "measured.db")
    sandbox.copy_library(source, target)
    return folder, target, sandbox.place_roots(target, folder)


def vectors_check(source, rows, size, seed, report):
    """(a): stored against one at a time against batched, on the stratified sample."""
    import torch
    from tagpup.runtime import Runtime
    from tagpup.services import search
    chosen = sandbox.choose_sample(rows, size, rng=random.Random(seed))
    folder, target, placed = _model_sandbox(source, report)
    try:
        copies = sandbox.copy_at_rows(chosen, placed, tagpup_config.machine_roots())
        sandbox.enter(folder)
        runtime, library = Runtime(), Library(target)
        clip = runtime.clip(library)
        index = search.PhotoIndex(target, runtime.model_key(library))
        index.open()
        embeddings = runtime.embeddings(library, index, clip, remember=False)
        stored, single, pictures, skipped, kinds = [], [], [], {}, []
        with runtime.gpu_turn("measuring the vectors again (AI pipeline phase 0)", (clip,)):
            clip.load()
            seen = []
            hook = clip.model.visual.register_forward_pre_hook(lambda _m, inputs: seen.append(inputs[0].detach().cpu()))
            for row in chosen:
                kept = embeddings.cached(copies[row["path"]])
                if kept is None:
                    skipped["no vector held"] = skipped.get("no vector held", 0) + 1
                    continue
                try:
                    vector = clip.embed_input(clip.input_of(copies[row["path"]]))
                except OSError as problem:   # images.Unreadable, or a read that failed
                    skipped[type(problem).__name__] = skipped.get(type(problem).__name__, 0) + 1
                    seen.clear()
                    continue
                stored.append(kept)
                single.append(vector)
                kinds.append({"stratum": row["stratum"], "turned": row["turned"], "megapixels": row["megapixels"]})
                pictures.append(seen.pop())
                seen.clear()
            hook.remove()
            batched = {}
            for batch in (8, 16):
                found = []
                try:
                    for start in range(0, len(pictures), batch):
                        stack = torch.cat(pictures[start:start + batch]).to(clip.device)
                        with torch.inference_mode():
                            features = clip.model.encode_image(stack)
                            features /= features.norm(dim=-1, keepdim=True)
                        found += features.float().cpu().numpy().tolist()
                    batched[batch] = found
                except torch.cuda.OutOfMemoryError:
                    batched[batch] = "out of memory on the card"
        index.close()
        again = cosines(stored, single)
        answer = {"photos": len(stored), "skipped": skipped, "stored_vs_one_at_a_time": cosine_summary(again),
                  "turned": turned_apart(again, kinds)}
        for batch, found in batched.items():
            answer["stored_vs_batch_%d" % batch] = (cosine_summary(cosines(stored, found)) if isinstance(found, list)
                                                    else found)
            if isinstance(found, list):
                answer["one_at_a_time_vs_batch_%d" % batch] = cosine_summary(cosines(single, found))
        return answer
    finally:
        answer_deleted = sandbox.remove_sandbox(folder)
        report("sandbox deleted: %s" % answer_deleted)


# ---- (b) Suggest under each candidate photo model (phase 5) -----------------------------------------------------

#: docs/AI_PIPELINE.md, phase 5: `model:weights:size`, an empty size the model's own. The first is the libraries'
#: model and size today, whose vectors the copy already holds: the baseline, embedded by nothing here. Only pairs the
#: table of photo models holds (models_main refuses any other); the phase's ViT-H-14 candidates left with its row
#: (2026-10-28), and a later model is added with its row, as `--candidates` names it.
CANDIDATES = (
    "ViT-SO400M-14-SigLIP2:webli:",
)

#: The baseline's (CANDIDATES[0], the libraries' model) zero-shot word cut as the table of
#: photo models holds it (tagpup.ml.photo_models, read through services.settings: a program may not import tagpup.ml,
#: tests/test_layers.py). A cut read on one model's likenesses is not another's, so every model is scored with no
#: neighbour cut, and the cut it would need to keep what the baseline's keep (at Suggest's, suggesting.NEIGHBOUR_CUT) is
#: read off the held-out set (cuts_needed).
WORD_CUT = settings_service.photo_word_cut(*CANDIDATES[0].split(":")[:2])

#: The floors the tags offered are scored at (Suggest's is suggesting.OFFER_A_TAG), and the word path's cuts.
FLOORS = tuple(round(0.30 + 0.05 * n, 2) for n in range(14))
WORD_CUTS = tuple(round(-0.20 + 0.01 * n, 2) for n in range(81))

#: The cut the table prints the word path's pairs at: Suggest offers a tag from 0.60 (OFFER_A_TAG), and no word reaches
#: this far under the baseline (docs/AI_PIPELINE.md, section 7, #1821).
WORD_FLOOR_SEEN = 0.40

#: The percentiles the neighbours' likenesses are kept at: tenths, since Suggest's cut leaves out under 2% of the
#: baseline's.
PERCENTILES = np.linspace(0, 100, 1001)

#: The neighbours Suggest reads (suggester.SuggestionModel.suggest).
NEIGHBOURS = 15


def candidate(text):
    """{"name", "pretrained", "size"} of `model:weights:size`, size None for the model's own."""
    parts = [part.strip() for part in text.split(":")]
    if len(parts) != 3 or not parts[0] or not parts[1] or not (parts[2] == "" or parts[2].isdigit()):
        raise ValueError("A candidate is model:weights:size, the size empty for the model's own: %r" % text)
    return {"name": parts[0], "pretrained": parts[1], "size": int(parts[2]) if parts[2] else None}


def label_of(model):
    """The candidate as the output names it: "ViT-SO400M-14-SigLIP2 webli native"."""
    return "%s %s %s" % (model["name"], model["pretrained"], model["size"] or "native")


def candidate_settings(own, model):
    """The library's settings `own` with the candidate's model in them: a LibrarySettings for this run, the copy's own
    settings unchanged."""
    from tagpup.services.settings import LibrarySettings
    return LibrarySettings(dict(own.values, **{"model.name": model["name"], "model.pretrained": model["pretrained"],
                                               "model.force_image_size": str(model["size"] or "")}))


class LeavingOut:
    """A photo index whose search leaves out `left_out` (a set of ids): the photo being scored, whose own vector would
    be its nearest neighbour and hand it its own tags, or its whole folder (an event's photos, tagged together: a
    folder that has just arrived is untagged). The likenesses of each search's answer are kept in `seen`."""

    def __init__(self, index):
        self.index, self.left_out, self.seen = index, frozenset(), []

    def __getattr__(self, name):
        return getattr(self.index, name)

    def search(self, query_vector, k=15):
        found = [(sim, record) for sim, record in self.index.search(query_vector, k=k + len(self.left_out))
                 if record.get("id") not in self.left_out][:k]
        self.seen.append([sim for sim, _record in found])
        return found


class NoFaceLooks:
    """The run's face model, never run: the scores are of tags, not people, and a photo with no face on file would be
    sent through detection, the face model on the card beside CLIP."""

    def __init__(self, faces):
        self.faces = faces

    def __getattr__(self, name):
        return getattr(self.faces, name)

    def ready(self):
        pass

    def detect_and_embed_faces(self, *_args, **_kwargs):
        return []


def tag_scores(offered, truths):
    """{"photos", "offered", "right", "truth", "precision", "recall", "photos_with_a_right_tag"} of the tags `offered`
    for each photo against its own `truths` (two lists of sets, photo by photo)."""
    offered_count = sum(len(o) for o in offered)
    right = sum(len(o & t) for o, t in zip(offered, truths))
    truth = sum(len(t) for t in truths)
    return {"photos": len(offered), "offered": offered_count, "right": right, "truth": truth,
            "precision": right / offered_count if offered_count else None,
            "recall": right / truth if truth else None,
            "photos_with_a_right_tag": sum(1 for o, t in zip(offered, truths) if o & t)}


def _a_person(tag, face_roots):
    """Is `tag` under a branch that holds people (the tree's face roots, as Suggest leaves them out)? No owner function
    answers this for a tag: suggester.py tests the root inline."""
    parts = vocabulary.segments(tag)
    return bool(parts) and vocabulary.key(parts[0]) in face_roots


def own_tags(record, taxonomy, face_roots):
    """The photo's own tags that are not people, each with the branches above it (taxonomy.expand_tag): what a
    suggestion is scored against."""
    return {part for tag in record.get("tags", []) if not _a_person(tag, face_roots)
            for part in taxonomy.expand_tag(tag)}


def neighbour_likeness(seen):
    """The likeness of the nearest neighbour of each search `seen` ([[likeness]]), the share of every neighbour read
    below Suggest's neighbour cut, and every neighbour's likeness at each of PERCENTILES."""
    every = [sim for sims in seen for sim in sims]
    return {"nearest": sandbox.summary([sims[0] for sims in seen if sims]),
            "share_below_cut": sum(1 for sim in every if sim < suggesting.NEIGHBOUR_CUT) / len(every) if every else None,
            "percentiles": [float(v) for v in np.percentile(every, PERCENTILES)] if every else []}


def suggest_scores(model, held, folders, truths):
    """Suggest's tags for each held-out photo of `held` [(record, vector)], left out by photo and by folder
    (`folders`: {id: the ids of its folder}), with no neighbour cut: the tags offered (SuggestionModel.offered: what
    the panel shows and Apply All writes), and at each of FLOORS; its first and its first 5 by score, against
    `truths`; how many tags offered were words CLIP was asked about (zero-shot) rather than neighbours'; and the
    neighbours' likenesses."""
    leaving = LeavingOut(model.suggester.index)
    model.suggester.index = leaving
    model.suggester.faces = NoFaceLooks(model.suggester.faces)
    answer = {}
    for held_out in ("by_photo", "by_folder"):
        offered, scored, from_words = [], [], 0
        leaving.seen = []
        for record, vector in held:
            leaving.left_out = frozenset([record["id"]]) if held_out == "by_photo" else folders[record["id"]]
            found = model.suggester.suggest_for_photo(record["path"], vector, k=NEIGHBOURS, min_sim=0.0,
                                                      target_metadata=record)
            tags, _people, _caption = model.offered(found)
            offered.append({tag["tag"] for tag in tags})
            words = {item["tag"] for item in found.get("suggested_tags", []) if item.get("is_new_recommendation")}
            from_words += len(offered[-1] & words)
            scored.append([(item["tag"], item["score"]) for item in found.get("suggested_tags", [])
                           if not item.get("has_face_match")])
        answer[held_out] = {
            "offered": tag_scores(offered, truths),
            "floors": {"%.2f" % floor: tag_scores([{tag for tag, score in items if score >= floor}
                                                   for items in scored], truths) for floor in FLOORS},
            "top_1": tag_scores([{tag for tag, _s in items[:1]} for items in scored], truths),
            "top_5": tag_scores([{tag for tag, _s in items[:5]} for items in scored], truths),
            "offered_from_words": from_words, "neighbours": neighbour_likeness(leaving.seen)}
    return answer


def word_scores(model, clip, held, truths):
    """The word path alone: each of the library's tags that are not people, as CLIP's sentence for its last part
    (suggesting.clip_prompt), ranked by likeness to each held-out photo; its first and first 5 against `truths`, and
    at each of WORD_CUTS every (photo, tag) at the cut or above: how many, and how many right."""
    tags = sorted(tag for tag in model.suggester.taxonomy.paths
                  if vocabulary.segments(tag) and not _a_person(tag, model.face_roots))
    words = np.array([clip.embed_text(suggesting.clip_prompt(vocabulary.segments(tag)[-1])) for tag in tags],
                     dtype=np.float32)
    words /= np.linalg.norm(words, axis=1, keepdims=True)
    photos = np.array([vector for _record, vector in held], dtype=np.float32)
    photos /= np.linalg.norm(photos, axis=1, keepdims=True)
    likeness = photos @ words.T
    right = np.array([[tag in truth for tag in tags] for truth in truths], dtype=bool)
    order = np.argsort(-likeness, axis=1)[:, :5]
    first = [{tags[row[0]]} for row in order]
    top5 = [{tags[i] for i in row} for row in order]
    return {"tags": len(tags), "top_1": tag_scores(first, truths), "top_5": tag_scores(top5, truths),
            "truth": sum(len(t) for t in truths),
            "cuts": {"%.2f" % cut: {"pairs": int((likeness >= cut).sum()), "right": int((right & (likeness >= cut)).sum())}
                     for cut in WORD_CUTS}}


def cuts_needed(found, baseline):
    """The cuts the candidate `found` would need to keep what the baseline's keep, read off the held-out set (by
    folder): the neighbour cut keeping the share of neighbours the baseline's suggesting.NEIGHBOUR_CUT keeps; the offered floor
    giving the precision the baseline's has at Suggest's floor; the word cut giving the precision the baseline's word
    path has at WORD_CUT. None where no cut reaches it. Where the baseline's own cut drops nothing (a share of 0 below it, as on the
    libraries' run) the neighbour cut is only the least likeness this model gave a neighbour, which drops nothing
    either: `neighbour_drops_nothing` says so."""
    mine, theirs = found["suggest"]["by_folder"], baseline["suggest"]["by_folder"]
    share = theirs["neighbours"]["share_below_cut"]
    percentiles = mine["neighbours"]["percentiles"]
    neighbour = (float(np.interp(100 * share, PERCENTILES, percentiles)) if percentiles and share is not None
                 else None)
    wanted = theirs["offered"]["precision"]
    floor = next((float(cut) for cut, got in sorted(mine["floors"].items(), key=lambda kv: float(kv[0]))
                  if wanted is not None and got["precision"] is not None and got["precision"] >= wanted), None)

    def precision(point):
        return point["right"] / point["pairs"] if point["pairs"] else None
    at = baseline["words"]["cuts"]["%.2f" % WORD_CUT]
    word_wanted = precision(at)
    word = next((float(cut) for cut, got in sorted(found["words"]["cuts"].items(), key=lambda kv: float(kv[0]))
                 if word_wanted is not None and precision(got) is not None and precision(got) >= word_wanted), None)
    return {"neighbour_cut": neighbour, "neighbour_drops_nothing": share == 0, "offered_floor": floor, "offered_precision_wanted": wanted,
            "word_cut": word, "word_precision_wanted": word_wanted}


def time_photos(clip, rows):
    """Decode, pad and resize (ClipModel.input_of) and the forward (embed_input) of each of `rows`, one at a time as
    the indexer runs a photo, the first untimed: seconds a photo."""
    reads, forwards, unread = [], [], 0
    for number, row in enumerate(rows):
        started = time.perf_counter()
        try:
            picture = clip.input_of(row["path"])
        except OSError:   # images.Unreadable, or a read that failed
            unread += 1
            continue
        read = time.perf_counter()
        clip.embed_input(picture)
        if number:
            reads.append(read - started)
            forwards.append(time.perf_counter() - read)
    return {"photos": len(reads), "unread": unread, "decode_pad_resize": sandbox.summary(reads),
            "forward": sandbox.summary(forwards), "a_photo": sandbox.summary([a + b for a, b in zip(reads, forwards)])}


class CopyChanged(RuntimeError):
    """A pass changed the sandbox's copy of the library (a vector made a row, or was not kept): the copy is no longer the
    library's, and the next candidate must not be scored against it."""


def say_every(report, todo, every=20):
    """A pass's progress (photo_reembed.embed_pass's counts) said every `every` batches."""
    count = [0]

    def said(counts):
        count[0] += 1
        if count[0] % every == 0:
            report("  %d of %d embedded, %.0f s" % (counts["embedded"], len(todo), counts["seconds"]))
    return said


def card_use(samples, start):
    """{"before", "peak", "peak_over_before"} MiB of the card's memory (Sampler.gpu's samples) before `start` and
    from it: memory held before is the other programs'."""
    before = [mib for at, _use, mib in samples if at < start]
    during = [mib for at, _use, mib in samples if at >= start]
    if not before or not during:
        return {"samples": len(samples)}
    return {"before": max(before), "peak": max(during), "peak_over_before": max(during) - max(before)}


def slug(model):
    """The file name of a candidate's results."""
    return "model-" + "".join(c if c.isalnum() or c in ".-" else "_" for c in label_of(model)) + ".json"


def write_json(path, value):
    """`value` written whole or not at all: a run stopped while it writes leaves the file before it."""
    with open(path + ".part", "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=1)
    os.replace(path + ".part", path)


def run_candidate(runtime, library, target, model, sample, report):
    """One candidate, in the card's turn: every photo of the copy that holds no vector under its model embedded and
    kept in the copy (resumable: a stopped pass is taken up where it stopped), the timing photos timed one at a time,
    and the held-out photos scored by Suggest and by the word path. The result, or Unreachable; a model that does not
    load, or runs out of memory on the card, raises what it raised."""
    from tagpup.services import photo_reembed, search, suggester
    settings = candidate_settings(runtime.settings(library), model)
    key = runtime.model_key(library, settings)
    clip = runtime.clip(library, settings)
    result = {"candidate": label_of(model), "model_key": key, "pool": len(sample["rows"])}
    index = search.PhotoIndex(target, key)
    index.open()
    embeddings = runtime.embeddings(library, index, clip)
    if embeddings.model_key != key:
        raise RuntimeError("the model's vectors would be kept under %s, not %s" % (embeddings.model_key, key))

    def keep(found):
        return sum(embeddings.keep(path, vector, stamp, frames=frames) for path, stamp, vector, frames in found)

    sampler = sandbox.Sampler(interval=250).start()
    try:
        time.sleep(1.5)   # what the card holds before: the other programs'
        start = time.time()
        with runtime.gpu_turn("measuring a photo model (AI pipeline phase 5)", (clip,)):
            loading = time.perf_counter()
            clip.load()
            result["load_seconds"] = time.perf_counter() - loading
            result["timing"] = time_photos(clip, sample["timing"])
            copy_rows = {photo_id: (path, vectored) for photo_id, path, _mtime, _size, vectored in index.stamps()}
            todo = [(row["path"], copy_rows[row["id"]][0]) for row in sample["rows"]
                    if row["id"] in copy_rows and not copy_rows[row["id"]][1]]
            report("  %s: %d photos to embed of %d" % (label_of(model), len(todo), len(sample["rows"])))
            vectored = sum(1 for _path, held in copy_rows.values() if held)
            # The pass embed-photos makes a library's vectors with (photo_reembed.embed_pass); more of the copy's
            # photos than its UNREAD_LIMIT not read stops the candidate (Unreachable): a share gone is not a library
            # of fewer photos.
            result["pass"] = photo_reembed.embed_pass(embeddings, todo, keep, progress=say_every(report, todo))
            index.close()
            index.load()
            result.update(vectors=index.indexed, dimension=index.dim, rows_in_the_copy=index.count,
                          rows_in_the_copy_before=len(copy_rows))
            # A vector is kept at its row by path (PhotoEmbeddings.keep): a path that matched no row would have made
            # one, and a write that failed is only logged. Either is a pass that did not do what it says.
            if index.count != len(copy_rows):
                raise CopyChanged("the copy held %d photos and holds %d after the pass: a vector made a row"
                                  % (len(copy_rows), index.count))
            if index.indexed != vectored + result["pass"]["embedded"]:
                raise CopyChanged("%d vectors before, %d embedded, %d held after: a vector was not kept"
                                  % (vectored, result["pass"]["embedded"], index.indexed))
            held, unvectored = [], 0
            for record in index.records(sample["held"]):
                kept = embeddings.cached(sample["copies"][record["id"]])
                if kept is None:   # the file changed since its vector was made (the baseline's, the library's)
                    unvectored += 1
                else:
                    held.append((record, kept))
            result["held_out_without_a_current_vector"] = unvectored
            model_run = suggester.model_for_run(index, clip, runtime.faces(library, settings),
                                                runtime.candidate_words(library), remember=False,
                                                embeddings=runtime.embeddings(library, index, clip, remember=False))
            truths = [own_tags(record, model_run.suggester.taxonomy, model_run.face_roots) for record, _v in held]
            scoring = time.perf_counter()
            result["held_out"] = len(held)
            result["suggest"] = suggest_scores(model_run, held, sample["folders"], truths)
            result["words"] = word_scores(model_run, clip, held, truths)
            result["scoring_seconds"] = time.perf_counter() - scoring
    finally:
        sampler.stop()
        index.close()
    result["card_mib"] = card_use(sampler.gpu, start)
    return result


def pooled(rows, held, pool, seed):
    """The photos a candidate embeds: every one of `rows`, or with `pool` that many, the `held` ones first and the
    rest drawn at random from the others (their neighbours in Suggest)."""
    if not pool:
        return rows
    taken = {row["id"] for row in held}
    others = [row for row in rows if row["id"] not in taken]
    return list(held) + random.Random(seed).sample(others, max(0, min(len(others), pool - len(held))))


#: Written in the work folder once its copy of the library is whole: a copy stopped part-way is made again.
READY = "copy-is-ready"


def work_copy(source, work):
    """The copy of the library `source` in `work` ((its path, {root: place})): made once, its roots placed in the work
    folder (sandbox.place_roots), and kept between runs; a copy stopped part-way (no READY) is made again. The source is
    only read (sandbox.copy_library). READY names the library the copy was made of: a copy of another (or of one it
    does not name) is refused, never measured as `source` (#2642)."""
    target = os.path.join(work, "data", "measured.db")
    ready = os.path.join(work, READY)
    if os.path.exists(ready):
        with open(ready, encoding="utf-8") as handle:
            made_of = handle.read().strip()
        if not made_of or not paths.same(made_of, source):
            raise SystemExit("--work %s holds a copy of another library (%s), not of %s: give a new or empty folder."
                             % (work, made_of or "one it does not name", source))
    else:
        if os.path.exists(target):
            os.remove(target)   # a copy stopped part-way
        os.makedirs(os.path.dirname(target), exist_ok=True)
        sandbox.copy_library(source, target)
        write_json(os.path.join(work, "placed.json"), sandbox.place_roots(target, work))
        with open(ready, "w", encoding="utf-8") as handle:
            handle.write(source)
    with open(os.path.join(work, "placed.json"), encoding="utf-8") as handle:
        return target, json.load(handle)


def models_check(source, work, out, candidates, census, size, timing, seed, report, pool=None):
    """(b), phase 5: the copy of the library in `work` (made once, kept between runs), and each of `candidates`
    measured by run_candidate into `out`, one file each, written as it is done: a candidate whose file is there is
    not run again, and one that fails is reported and the next one run. `census` (rows, counts) is the source's;
    `pool`, the photos each candidate embeds (pooled)."""
    from tagpup.runtime import Runtime
    from tagpup.services import search
    from tagpup.services import tags as tags_service
    rows, counts = census
    target, placed = work_copy(source, work)
    ready = os.path.join(work, READY)
    owner_places = tagpup_config.machine_roots()   # the owner's map, read before the sandbox's home is entered
    sandbox.enter(work)
    library = Library(target)
    runtime = Runtime()

    # The held-out photos: of the photos with a tag that is not a person, many-face weighted (sandbox.choose_sample).
    index = search.PhotoIndex(target)
    index.open()
    roots = tags_service.people_roots(library)
    tagged = {}
    for record in index.records():
        tags = {tag for tag in record["tags"] if not _a_person(tag, roots)}
        if tags:
            tagged[record["id"]] = tags
    index.close()
    eligible = [row for row in rows if row["id"] in tagged]
    held = sandbox.choose_sample(eligible, size, rng=random.Random(seed))
    by_folder = collections.defaultdict(set)
    for row in rows:
        by_folder[row["folder"]].add(row["id"])
    # Each held-out photo copied where the copy's row puts it, its stamp kept: its vector is read as Suggest reads
    # one (PhotoEmbeddings.cached), the file as it was when the vector was made.
    copies = sandbox.copy_at_rows(held, placed, owner_places)
    sample = {"rows": pooled(rows, held, pool, seed), "held": [row["id"] for row in held],
              "copies": {row["id"]: copies[row["path"]] for row in held},
              "folders": {row["id"]: frozenset(by_folder[row["folder"]]) for row in held},
              "timing": sandbox.choose_sample(rows, timing, rng=random.Random(seed))}
    write_json(os.path.join(out, "models-sample.json"), {
        "census": sandbox.census_counts(rows, counts), "versions": sandbox.versions(),
        "photos_with_a_tag_not_a_person": len(eligible),
        "tags_not_people": len({tag for tags in tagged.values() for tag in tags}),
        "their_folders": len({row["folder"] for row in eligible}),
        "held_out": len(held), "held_out_by_stratum": collections.Counter(row["stratum"] for row in held),
        "held_out_folders": len({row["folder"] for row in held}),
        "held_out_folder_photos": sandbox.summary([len(by_folder[row["folder"]]) for row in held]),
        "timing_photos": len(sample["timing"]), "pool": len(sample["rows"])})
    report("  %d photos, %d with a tag not a person, %d held out" % (len(rows), len(eligible), len(held)))

    return run_each(candidates, out, ready, lambda model: run_candidate(runtime, library, target, model, sample, report),
                    report)


def run_each(candidates, out, ready, run, report):
    """`run(model)` for each of `candidates` that has no file in `out`, its result written as it is done: {label:
    "written" or why not}. A model that fails to load or run is skipped and the next one run; a pass that
    changed the copy (CopyChanged) takes `ready` away, so the next run makes the copy again instead of trusting a copy
    with a row the library never had, and stops: the candidates after it would be scored against it."""
    done = {}
    for model in candidates:
        path = os.path.join(out, slug(model))
        if os.path.exists(path):
            report("%s: done before, kept" % label_of(model))
            continue
        report("%s" % label_of(model))
        try:
            result = run(model)
        except Exception as problem:   # a model that does not load, the card out of memory, a share gone
            done[label_of(model)] = "%s: %s" % (type(problem).__name__, str(problem)[:300])
            report("  skipped: %s" % done[label_of(model)])
            if isinstance(problem, CopyChanged):
                if os.path.exists(ready):
                    os.remove(ready)
                report("  the copy is not trusted: the next run makes it again; the candidates after this one wait")
                break
            continue
        write_json(path, result)
        done[label_of(model)] = "written"
    return done


def table(out, report):
    """Each candidate's results in `out` as two Markdown tables, cost and quality, the baseline (CANDIDATES[0])
    first: what docs/AI_PIPELINE.md, section 7, holds."""
    found = []
    for name in sorted(os.listdir(out)):
        if name.startswith("model-") and name.endswith(".json"):
            with open(os.path.join(out, name), encoding="utf-8") as handle:
                found.append(json.load(handle))
    first = label_of(candidate(CANDIDATES[0]))
    found.sort(key=lambda each: each["candidate"] != first)
    baseline = found[0] if found and found[0]["candidate"] == first else None

    def number(value, form="%.3f"):
        return "-" if value is None else form % value
    sample = os.path.join(out, "models-sample.json")
    if os.path.exists(sample):
        with open(sample, encoding="utf-8") as handle:
            kept = json.load(handle)
        report("Sample (models-sample.json): %d photos with a tag that is not a person, in %d folders; %d held out, in %d "
               "folders." % (kept["photos_with_a_tag_not_a_person"], kept["their_folders"], kept["held_out"],
                             kept["held_out_folders"]))
        report("")
    report("| Candidate | Dim | s a photo, one at a time (read / forward) | s a photo, the pass | Card MiB over | "
           "Pool | Held out |")
    report("|---|---|---|---|---|---|---|")
    for each in found:
        timing, run = each["timing"], each["pass"]
        report("| %s | %d | %s (%s / %s) | %s | %s | %d | %d |" % (
            each["candidate"], each["dimension"], number(timing["a_photo"]["mean"]),
            number(timing["decode_pad_resize"]["mean"]), number(timing["forward"]["mean"]),
            number(run["seconds"] / run["embedded"] if run["embedded"] else None),
            number(each["card_mib"].get("peak_over_before"), "%d"), each["pool"], each["held_out"]))
    report("")
    report("| Candidate | Held out by | Top 1 P | Top 5 P / R | Offered P / R (n) | Words top 1 P | Words top 5 R | "
           "Neighbour cut | Floor | Word cut | Word pairs at 0.40 or more (right) |")
    report("|---|---|---|---|---|---|---|---|---|---|---|")
    for each in found:
        needed = cuts_needed(each, baseline) if baseline else {}
        for held in ("by_photo", "by_folder"):
            got = each["suggest"][held]
            pairs = each["words"]["cuts"].get("%.2f" % WORD_FLOOR_SEEN)
            report("| %s | %s | %s | %s / %s | %s / %s (%d) | %s | %s | %s | %s | %s | %s |" % (
                each["candidate"], held.replace("by_", ""), number(got["top_1"]["precision"]),
                number(got["top_5"]["precision"]), number(got["top_5"]["recall"]),
                number(got["offered"]["precision"]), number(got["offered"]["recall"]), got["offered"]["offered"],
                number(each["words"]["top_1"]["precision"]), number(each["words"]["top_5"]["recall"]),
                (number(needed.get("neighbour_cut")) + (" (least; drops nothing)" if needed.get("neighbour_drops_nothing")
                                                                       else "")) if held == "by_folder" else "",
                number(needed.get("offered_floor"), "%.2f") if held == "by_folder" else "",
                number(needed.get("word_cut"), "%.2f") if held == "by_folder" else "",
                "-" if pairs is None else "%d (%d)" % (pairs["pairs"], pairs["right"])))


# ---- (d) Suggest's neighbour cut for clips (findings #2626, #2628) ------------------------------------------------

#: The cuts the clips check reads Suggest's neighbours at, suggesting.NEIGHBOUR_CUT (Suggest's, unchanged) among them.
CLIP_CUTS = tuple(round(0.20 + 0.05 * n, 2) for n in range(15))

#: The ranks the clips check's table of likeness prints, of the NEIGHBOURS.
RANKS = (1, 2, 3, 5, 10, 15)

#: The two ways a clip is matched: on its best frame (Suggest's since migration 38, PhotoIndex.search) and on its
#: frame 0 alone (Suggest's before: FrameZero).
MATCHES = ("best_of_five", "frame_0")


class FrameZero:
    """The photo index searched on each photo's one vector, a clip's frame 0 alone (PhotoIndex.vectors_by_photo):
    Suggest's neighbours before a clip was matched on its best frame. Each photo once, in suggesting.best_frame's order,
    its record read from the library (PhotoIndex.records)."""

    def __init__(self, index, vectors):
        self.index, self.ids = index, list(vectors)
        matrix = np.array([held[0] for held in vectors.values()], dtype=np.float32)
        self.matrix = matrix / np.linalg.norm(matrix, axis=1, keepdims=True)

    def __getattr__(self, name):
        return getattr(self.index, name)

    def search(self, query_vector, k=15):
        query = np.asarray(query_vector, dtype=np.float32)
        likeness = self.matrix @ (query / np.linalg.norm(query))
        k = min(k, len(self.ids))
        top = np.argpartition(-likeness, k - 1)[:k]
        nearest = suggesting.best_frame([(float(likeness[i]), self.ids[i]) for i in top], k)
        found = {record["id"]: record for record in self.index.records([photo_id for _sim, photo_id in nearest])}
        return [(sim, found[photo_id]) for sim, photo_id in nearest if photo_id in found]


class Answered:
    """The index Suggest is handed for one photo: its search answers `found`, the photo's neighbours searched once and
    read at every cut of CLIP_CUTS."""

    def __init__(self, index):
        self.index, self.found = index, []

    def __getattr__(self, name):
        return getattr(self.index, name)

    def search(self, _query_vector, k=15):
        return self.found[:k]


def clip_neighbours(index, model, size, seed, report):
    """(d), read-only, no model: Suggest's neighbours of the photos of `index` (a PhotoIndex, loaded) as a clip is
    matched on its best of five frames and on its frame 0 alone (MATCHES), held out by photo and by folder. The
    queries: `size` photos with a tag that is not a person, drawn with `seed`, and every clip (a photo holding frames);
    each searched by its own vector (a clip's frame 0, as Suggest embeds one). Kept: the likeness of each neighbour at
    each rank, apart for clips and photos, and a clip's frame-0 likeness beside its best; at each of CLIP_CUTS the
    neighbour slots kept and how many are clips, and the precision and recall of the tags Suggest offers from the
    neighbours (`model`, suggester.neighbours_model: no word, no face looked for) against the query's own tags. Ids and
    counts only."""
    started = time.time()
    vectors = index.vectors_by_photo()
    clips = {photo_id for photo_id, held in vectors.items() if len(held) > 1}
    records = {record["id"]: record for record in index.records() if record["id"] in vectors}
    by_folder = collections.defaultdict(set)
    for record in records.values():
        by_folder[paths.key(os.path.dirname(record["path"]))].add(record["id"])
    truths = {photo_id: own_tags(record, model.suggester.taxonomy, model.face_roots)
              for photo_id, record in records.items()}
    eligible = sorted(photo_id for photo_id in records if truths[photo_id] and photo_id not in clips)
    queries = sorted(random.Random(seed).sample(eligible, min(size, len(eligible)))) + sorted(clips)
    report("  %d photos with a vector, %d of them clips; %d photos with a tag not a person, %d drawn; %d clips with one"
           % (len(records), len(clips), len(eligible), len(queries) - len(clips),
              sum(1 for photo_id in clips if truths[photo_id])))
    searches = {"best_of_five": LeavingOut(index), "frame_0": LeavingOut(FrameZero(index, vectors))}
    answered = model.suggester.index = Answered(index)
    model.suggester.faces = NoFaceLooks(model.suggester.faces)
    unit = {photo_id: vectors[photo_id][0] / np.linalg.norm(vectors[photo_id][0]) for photo_id in clips}

    def kinds():
        return {"photo": collections.defaultdict(list), "clip": collections.defaultdict(list),
                "clip_frame_0": collections.defaultdict(list)}
    answer = {"photos": len(records), "clips": len(clips), "eligible": len(eligible), "queries": len(queries)}
    for held_out in ("by_photo", "by_folder"):
        found_here = answer[held_out] = {}
        for match, leaving in searches.items():
            ranks = {"photo": kinds(), "clip": kinds()}
            slots = {cut: {"photo": [0, 0], "clip": [0, 0]} for cut in CLIP_CUTS}
            offered = {cut: {"photo": ([], []), "clip": ([], [])} for cut in CLIP_CUTS}
            for photo_id in queries:
                record, asked = records[photo_id], "clip" if photo_id in clips else "photo"
                leaving.left_out = (frozenset([photo_id]) if held_out == "by_photo"
                                    else frozenset(by_folder[paths.key(os.path.dirname(record["path"]))]))
                vector = vectors[photo_id][0]
                query = vector / np.linalg.norm(vector)
                found = leaving.search(vector, k=NEIGHBOURS)
                for rank, (sim, neighbour) in enumerate(found, 1):
                    kind = "clip" if neighbour["id"] in clips else "photo"
                    ranks[asked][kind][rank].append(sim)
                    if kind == "clip":
                        ranks[asked]["clip_frame_0"][rank].append(float(query @ unit[neighbour["id"]]))
                for cut in CLIP_CUTS:
                    kept = [neighbour["id"] in clips for sim, neighbour in found if sim >= cut]
                    slots[cut][asked][0] += len(kept)
                    slots[cut][asked][1] += sum(kept)
                if not truths[photo_id]:
                    continue
                answered.found = found
                for cut in CLIP_CUTS:
                    tags, _people, _caption = model.offered(model.suggester.suggest_for_photo(
                        record["path"], vector, k=NEIGHBOURS, min_sim=cut, target_metadata=record))
                    offered[cut][asked][0].append({tag["tag"] for tag in tags})
                    offered[cut][asked][1].append(truths[photo_id])
            found_here[match] = {
                "likeness": {asked: {kind: {str(rank): sandbox.summary(values) for rank, values in sorted(by_rank.items())}
                                     for kind, by_rank in by_kind.items()} for asked, by_kind in ranks.items()},
                "cuts": {"%.2f" % cut: {asked: {"slots": slots[cut][asked][0], "clip_slots": slots[cut][asked][1],
                                                "offered": tag_scores(*offered[cut][asked])}
                                        for asked in ("photo", "clip")} for cut in CLIP_CUTS}}
            report("  %s, %s: done, %.0f s" % (held_out, match, time.time() - started))
    answer["seconds"] = time.time() - started
    return answer


def clips_table(found, report):
    """The clips check's result `found` as Markdown: the likeness of the neighbours at each of RANKS (photos asked;
    clips asked), and at each cut the share of the neighbour slots kept that are clips and the precision and recall of
    the tags offered, under each of MATCHES, held out by folder and by photo."""
    def number(value, form="%.3f"):
        return "-" if value is None else form % value

    def at(summary):
        return "-" if not summary or not summary.get("n") else "%.3f (%.3f-%.3f, %d)" % (
            summary["median"], summary["p10"], summary["p90"], summary["n"])
    report("%d photos with a vector, %d of them clips; queries: %d (%d photos with a tag not a person drawn, every clip)."
           % (found["photos"], found["clips"], found["queries"], found["queries"] - found["clips"]))
    for held_out in ("by_folder", "by_photo"):
        best, first = found[held_out]["best_of_five"], found[held_out]["frame_0"]
        for asked in ("photo", "clip"):
            report("")
            report("Likeness of the neighbours, %s asked, held out %s: median (p10-p90, n)." % (
                asked + "s", held_out.replace("by_", "by ")))
            report("")
            report("| Rank | Photos, best of five | Clips, best of five | The same clips, frame 0 | Clips, frame 0 search |")
            report("|---|---|---|---|---|")
            for rank in RANKS:
                def of(result, kind):
                    return result["likeness"][asked][kind].get(str(rank))
                report("| %d | %s | %s | %s | %s |" % (rank, at(of(best, "photo")), at(of(best, "clip")),
                                                       at(of(best, "clip_frame_0")), at(of(first, "clip"))))
        for asked in ("photo", "clip"):
            report("")
            report("At each cut, %s asked, held out %s: the neighbour slots kept, the share that are clips, and the tags "
                   "offered from the neighbours, precision / recall (offered)." % (asked + "s", held_out.replace("by_", "by ")))
            report("")
            report("| Cut | Slots, best of five | Clip share | P / R (tags offered) | Slots, frame 0 | Clip share "
                   "| P / R (tags offered) |")
            report("|---|---|---|---|---|---|---|")
            for cut in CLIP_CUTS:
                cells = []
                for result in (best, first):
                    point = result["cuts"]["%.2f" % cut][asked]
                    tags = point["offered"]
                    cells.append("%d | %s | %s / %s (%d)" % (
                        point["slots"], number(point["clip_slots"] / point["slots"] if point["slots"] else None),
                        number(tags["precision"]), number(tags["recall"]), tags["offered"]))
                report("| %.2f%s | %s |" % (cut, " (Suggest's)" if cut == suggesting.NEIGHBOUR_CUT else "", " | ".join(cells)))


def clips_main(args, source, out):
    """The `clips` check: on the copy of the library in --work (made once, work_copy), the library's own model's
    vectors loaded, the neighbours measured (clip_neighbours) and written to --out, the tables printed. The copy is
    removed at the end unless --keep-work."""
    from tagpup.runtime import Runtime
    from tagpup.services import search, suggester
    if not args.work:
        raise SystemExit("clips needs --work: a folder outside the repository for the copy of the library.")
    work = claim_work_folder(os.path.abspath(args.work), source, os.path.abspath(out))
    target, _placed = work_copy(source, work)
    sandbox.enter(work)
    library, runtime = Library(target), Runtime()
    index = search.PhotoIndex(target, runtime.model_key(library))
    try:
        if not index.load():
            raise SystemExit("The copy of the library did not load: nothing was measured.")
        model = suggester.neighbours_model(index, runtime.faces(library))
        found = clip_neighbours(index, model, args.sample, args.seed, print)
    finally:
        index.close()
    found["model_key"] = index.model
    found["library"] = os.path.splitext(os.path.basename(source))[0]
    at = time.strftime("%Y%m%dT%H%M%S")
    path = os.path.join(out, "holdout-clips-%s-%s.json" % (found["library"], at))
    write_json(path, found)
    print("written %s" % path)
    clips_table(found, print)
    if not args.keep_work:
        print("work folder %s" % remove_work(work))


#: Written in the work folder when this program makes it: the folder is deleted at the end only if it holds this.
WORK_MARKER = "made-by-measure_pipeline_holdouts"


def claim_work_folder(work, source, out):
    """The work folder `work` (the copy of the library, deleted when the run is done) made ready, or SystemExit with a
    plain sentence: it is refused when it is, contains or lies inside the output folder `out`, the source library's
    folder, the TagPup home or the repository (a run would delete the results, the library or the home), and when it
    already holds files that this program did not put there (no WORK_MARKER). A folder that is missing or empty is
    taken and marked."""
    for what, place in (("the output folder", out), ("the source library's folder", os.path.dirname(source)),
                        ("the TagPup home", tagpup_config.home()), ("the repository", sandbox.REPO)):
        if paths.same(work, place) or paths.is_under(work, place) or paths.is_under(place, work):
            raise SystemExit("--work %s is, contains or lies inside %s (%s): give a folder of its own, outside all four."
                             % (work, what, place))
    marker = os.path.join(work, WORK_MARKER)
    if os.path.exists(marker):
        return work
    if os.path.isdir(work) and os.listdir(work):
        raise SystemExit("--work %s already holds files and this program did not make it: it is deleted when the run is "
                         "done. Give a new or empty folder." % work)
    os.makedirs(work, exist_ok=True)
    with open(marker, "w", encoding="utf-8") as handle:
        handle.write("This folder was made by scripts/measure_pipeline_holdouts.py and is deleted by it.")
    return work


def remove_work(work):
    """Delete the work folder if this program made it (WORK_MARKER there), and say what happened."""
    if not os.path.exists(os.path.join(work, WORK_MARKER)):
        return "kept (this program did not make it): %s" % work
    return "deleted: %s" % sandbox.remove_sandbox(work)


def models_main(args, source, library, name, out):
    """The `models` check: one run at a time on a work folder (its lock names the process), the census read once and
    kept in it, every candidate measured, and the copy removed once each is done."""
    if not args.work:
        raise SystemExit("models needs --work: a folder outside the repository for the copy, kept between runs.")
    candidates = [candidate(text) for text in args.candidates]
    refused = [(label_of(model), why) for model in candidates
               for why in [settings_service.photo_model_refusal(model["name"], model["pretrained"], model["size"])] if why]
    if refused:
        raise SystemExit("Nothing was copied and the card was not used. %s" % " ".join(why for _label, why in refused))
    if args.packages:
        sys.path.append(os.path.abspath(args.packages))
    work = claim_work_folder(os.path.abspath(args.work), os.path.abspath(source), os.path.abspath(out))
    lock = os.path.join(work, "run.lock")
    if os.path.exists(lock):
        with open(lock, encoding="utf-8") as handle:
            holder = handle.read().strip()
        if holder.isdigit() and processes.is_alive(int(holder)):
            raise SystemExit("Process %s is measuring in %s: one run at a time." % (holder, work))
    with open(lock, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        kept = os.path.join(work, "census.json")
        if os.path.exists(kept):
            with open(kept, encoding="utf-8") as handle:
                census = json.load(handle)
        else:
            print("census of %s (read-only)" % name)
            census = sandbox.census(library)
            write_json(kept, census)
        done = models_check(source, work, out, candidates, census, args.sample, args.timing, args.seed, print,
                            pool=args.pool)
        print(json.dumps(done, indent=1))
        table(out, print)
    finally:
        os.remove(lock)
    if all(os.path.exists(os.path.join(out, slug(model))) for model in candidates) and not args.keep_work:
        print("work folder %s" % remove_work(work))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("check", choices=("faces", "vectors", "models", "table", "clips"))
    parser.add_argument("--source", required=True, help="the library, opened read-only and never written")
    parser.add_argument("--out", required=True, help="the folder for the JSON, outside the repository")
    parser.add_argument("--sample", type=int, default=200, help="vectors: photos; models: held-out photos; clips: photos asked")
    parser.add_argument("--work", help="models, clips: the folder of the copy, kept between runs, outside the repository")
    parser.add_argument("--candidates", nargs="+", default=list(CANDIDATES), help="models: model:weights:size")
    parser.add_argument("--timing", type=int, default=100, help="models: photos timed one at a time")
    parser.add_argument("--packages", help="models: a folder of packages the venv lacks (transformers)")
    parser.add_argument("--pool", type=int, help="models: photos each candidate embeds (a smoke run), not all")
    parser.add_argument("--keep-work", action="store_true", help="models, clips: keep the copy when the run is done")
    parser.add_argument("--seed", type=int, default=20261016)
    args = parser.parse_args()
    out = sandbox.outside_the_repository(args.out)
    if args.check == "table":   # the models check's results in --out, as tables, again
        table(out, print)
        return
    source = os.path.abspath(args.source)
    library = Library(source)
    name = os.path.splitext(os.path.basename(source))[0]
    output = {"check": args.check, "library": name, "at": time.strftime("%Y%m%dT%H%M%S")}
    if args.check == "faces":
        output["faces"] = faces_check(library, print)
        for label in ("named", "decided"):
            for held in ("by_photo", "by_folder"):
                found = output["faces"][label][held]
                print("  %s, held out %s: %d evaluated, %d with no face elsewhere" % (
                    label, held, found["evaluated"], found["own_person_only_in_this_group"]))
                for point in found["curve"]["likeness"]:
                    print("    likeness >= %.2f: %6d suggested, precision %s" % (
                        point["cut"], point["suggested"], "%.4f" % point["precision"] if point["precision"] else "-"))
    elif args.check == "models":
        models_main(args, source, library, name, out)
        return
    elif args.check == "clips":
        clips_main(args, source, out)
        return
    else:
        print("census of %s (read-only)" % name)
        rows, counts = sandbox.census(library)
        output["census"] = sandbox.census_counts(rows, counts)
        output["versions"] = sandbox.versions()
        output["vectors"] = vectors_check(source, rows, args.sample, args.seed, print)
        print(json.dumps(output["vectors"], indent=1)[:4000])
    path = os.path.join(out, "holdout-%s-%s-%s.json" % (args.check, name, output["at"]))
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(output, handle, indent=1)
    print("written %s" % path)


if __name__ == "__main__":
    main()
