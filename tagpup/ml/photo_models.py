"""The photo models TagPup knows, by (open_clip model name, weights), and what each needs that the model does not say of
itself: the word cut Suggest's zero-shot words are held to, and whether it is shown a photo at a size of the library's
choosing (model.force_image_size) or only at its own. No torch: the settings' gate and Suggest read it without loading a
model (tagpup.ml.clip loads one).
Where each model's files are kept is here too (model_files): what TagPup put in the folders torch and Hugging Face share
with every program of this PC, named, so that a look at them (tagpup.services.storage) counts no other program's.
And what each file must be (the pins): the photo model's files at one commit of its Hugging Face repository, each by
its SHA-256 and size, and AdaFace's the same (RECOGNISER_PIN). A container's models folder is filled and held to them
(tagpup.ml.models_folder, docs/plans/model-files-read-only.md); the detector's two files are made by conversion, no
hash is published for them, and they are not pinned.

The numbers are the phase 5 spike's (docs/AI_PIPELINE.md, section 7, "Phase 5 model spike (2026-10-24)"): SigLIP's
cosines are lower than the first model's (OpenCLIP ViT-H-14, deleted 2026-10-28: no library holds its vectors), so the
word cut a word must reach is 0.11 under SO400M; the neighbour cut and the panel's floor are not here
(tagpup.core.suggesting: NEIGHBOUR_CUT, OFFER_A_TAG).
"""
import os

#: (model name, weights): {"word_cut": the least cosine a zero-shot word keeps, "sizes": whether the library may force
#: an image size, "repository": the Hugging Face repository open_clip downloads its weights and tokenizer from (its
#: `hf_hub` and `hf_tokenizer_name`), "revision": the commit of it whose files are the model's (the 40 characters
#: `refs/main` names), "files": {each file a load reads (open_clip's weights, HubTokenizer's two): (its SHA-256, its
#: size in bytes)}}. SigLIP 2 SO400M is measured at its native 224 only (the spike ran it so; open_clip builds its
#: position embedding for that size). Its weights' hash is the Hub's LFS sha256; the tokenizer's two files, which are
#: not LFS files, were hashed from the snapshot of that commit (2027-01-01).
MODELS = {
    ("ViT-SO400M-14-SigLIP2", "webli"): {
        "word_cut": 0.11, "sizes": False, "repository": "timm/ViT-SO400M-14-SigLIP2",
        "revision": "f9e2bfdc4807cd0fbadf67301e45193d6f330c20",
        "files": {
            "open_clip_model.safetensors": ("bd5884118e72b5cc24c37cff23b8d202e2c3dac723b8a150901b022785235626",
                                            4541931176),
            "tokenizer.json": ("220c63d496e0c14e63eb656c91e0215e926202e4c74b1f089e09f1920d779b04", 34362885),
            "special_tokens_map.json": ("d4671afd8f9b1ccd170443bd5478c0cc40fdbddc9343034caf6984ffd388b2c4", 327),
        },
    },
}

#: The squares, each side in pixels, the face detector looks at a photo in (tagpup.ml.scrfd_adaface): its weights are
#: traced once for each (detector_file).
DETECTOR_SQUARES = (640, 1280)
#: The face recogniser's weights, AdaFace IR-101's safetensors, by the name it is saved under.
RECOGNISER_FILE = "adaface_ir101_webface12m.safetensors"
#: Its pin: (SHA-256, size in bytes), the Hub's LFS sha256 of the file it is downloaded as (RECOGNISER_SOURCE).
RECOGNISER_PIN = ("2ea535a43877bd3de8091903935c783ce335be66a9f8917fae9a7a18ae4bbf56", 260980552)
#: Where the recogniser's weights are downloaded from, and the program the detector's are made by.
RECOGNISER_SOURCE = "https://huggingface.co/minchul/cvlface_adaface_ir101_webface12m (model.safetensors)"
CONVERTER = "scripts/make_scrfd_torchscript.py"


def detector_file(side):
    """The name of the face detector's weights traced for the square of `side` pixels."""
    return "scrfd_10g_%d.pt" % side


def face_weights():
    """The names of the face models' weight files: the detector's for each of DETECTOR_SQUARES, then the recogniser's."""
    return [detector_file(side) for side in DETECTOR_SQUARES] + [RECOGNISER_FILE]


def face_weights_folder(environ=None):
    """torch's checkpoints folder, where the face models' weights are kept: beside torch.hub.get_dir(), as torch finds
    it (TORCH_HOME, else XDG_CACHE_HOME/torch, else ~/.cache/torch), without importing torch. `environ`: the variables
    read, the process's when not given (a models folder's own: tagpup.ml.models_folder.HOMES)."""
    environ = os.environ if environ is None else environ
    home = os.path.expanduser(environ.get("TORCH_HOME", os.path.join(environ.get("XDG_CACHE_HOME", "~/.cache"), "torch")))
    return os.path.join(home, "checkpoints")


def hub_cache(environ=None):
    """The Hugging Face hub cache, as huggingface_hub finds it (HF_HUB_CACHE, HUGGINGFACE_HUB_CACHE, HF_HOME/hub,
    XDG_CACHE_HOME/huggingface/hub, ~/.cache/huggingface/hub), without importing it. `environ` as face_weights_folder's."""
    environ = os.environ if environ is None else environ

    def expanded(path):
        return os.path.expandvars(os.path.expanduser(path))
    hf_home = expanded(environ.get("HF_HOME", os.path.join(environ.get("XDG_CACHE_HOME", os.path.join(
        os.path.expanduser("~"), ".cache")), "huggingface")))
    return expanded(environ.get("HF_HUB_CACHE", environ.get("HUGGINGFACE_HUB_CACHE", os.path.join(hf_home, "hub"))))


def repository_folder(model, environ=None):
    """The hub cache's folder of a MODELS row's repository: `models--<org>--<name>`."""
    return os.path.join(hub_cache(environ), "models--" + model["repository"].replace("/", "--"))


def snapshot_folder(model, environ=None):
    """The folder a MODELS row's pinned files are read from: its repository folder's snapshot of the pinned commit."""
    return os.path.join(repository_folder(model, environ), "snapshots", model["revision"])


def missing_files(name, pretrained):
    """The pinned files of the photo model `name` with weights `pretrained` (a pair the table holds) that are not in
    the snapshot of its pinned commit, by name: what a load could not read offline. Their bytes are not hashed here
    (the fill holds them to their pins: tagpup.ml.models_folder)."""
    model = MODELS[(name, pretrained)]
    folder = snapshot_folder(model)
    return [file for file in model["files"] if not os.path.isfile(os.path.join(folder, file))]


def model_files():
    """The files TagPup's models are kept in: the face models' three weight files, then the hub repository folder of
    each photo model. Named, never the folders around them, which other programs share."""
    return ([os.path.join(face_weights_folder(), name) for name in face_weights()]
            + [repository_folder(model) for model in MODELS.values()])


def holds(name, pretrained):
    """Does the table hold the pair? The settings' gate refuses a photo model it does not (a pair typed on the Settings page that
    is no model TagPup measured has no word cut to hold its words to)."""
    return (name, pretrained) in MODELS


def listing():
    """The pairs the table holds, spelled for a sentence: "ViT-SO400M-14-SigLIP2 (webli), ..."."""
    return ", ".join("%s (%s)" % pair for pair in MODELS)


def word_cut(name, pretrained):
    """The least cosine a zero-shot word must reach under the model `name` with weights `pretrained`, a pair the table
    holds (the settings refuse any other)."""
    return MODELS[(name, pretrained)]["word_cut"]


def takes_a_size(name, pretrained):
    """May a library show the model photos at a size of its own (model.force_image_size)? False for a model measured at
    its native size only."""
    return MODELS[(name, pretrained)]["sizes"]
