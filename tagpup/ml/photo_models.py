"""The photo models TagPup knows, by (open_clip model name, weights), and what each needs that the model does not say of
itself: the word cut Suggest's zero-shot words are held to, and whether it is shown a photo at a size of the library's
choosing (model.force_image_size) or only at its own. No torch: the settings' gate and Suggest read it without loading a
model (tagpup.ml.clip loads one).
Where each model's files are kept is here too (model_files): what TagPup put in the folders torch and Hugging Face share
with every program of this PC, named, so that a look at them (tagpup.services.storage) counts no other program's.

The numbers are the phase 5 spike's (docs/AI_PIPELINE.md, section 7, "Phase 5 model spike (2026-10-24)"): SigLIP's
cosines are lower than the first model's (OpenCLIP ViT-H-14, deleted 2026-10-28: no library holds its vectors), so the
word cut a word must reach is 0.11 under SO400M; the neighbour cut and the panel's floor are not here
(tagpup.core.suggesting: NEIGHBOUR_CUT, OFFER_A_TAG).
"""
import os

#: (model name, weights): {"word_cut": the least cosine a zero-shot word keeps, "sizes": whether the library may force
#: an image size, "repository": the Hugging Face repository open_clip downloads its weights and tokenizer from (its
#: `hf_hub` and `hf_tokenizer_name`)}. SigLIP 2 SO400M is measured at its native 224 only (the spike ran it so; open_clip
#: builds its position embedding for that size).
MODELS = {
    ("ViT-SO400M-14-SigLIP2", "webli"): {"word_cut": 0.11, "sizes": False, "repository": "timm/ViT-SO400M-14-SigLIP2"},
}

#: The squares, each side in pixels, the face detector looks at a photo in (tagpup.ml.scrfd_adaface): its weights are
#: traced once for each (detector_file).
DETECTOR_SQUARES = (640, 1280)
#: The face recogniser's weights, AdaFace IR-101's safetensors, by the name it is saved under.
RECOGNISER_FILE = "adaface_ir101_webface12m.safetensors"


def detector_file(side):
    """The name of the face detector's weights traced for the square of `side` pixels."""
    return "scrfd_10g_%d.pt" % side


def face_weights():
    """The names of the face models' weight files: the detector's for each of DETECTOR_SQUARES, then the recogniser's."""
    return [detector_file(side) for side in DETECTOR_SQUARES] + [RECOGNISER_FILE]


def face_weights_folder():
    """torch's checkpoints folder, where the face models' weights are kept: beside torch.hub.get_dir(), as torch finds
    it (TORCH_HOME, else XDG_CACHE_HOME/torch, else ~/.cache/torch), without importing torch."""
    home = os.path.expanduser(os.getenv("TORCH_HOME", os.path.join(os.getenv("XDG_CACHE_HOME", "~/.cache"), "torch")))
    return os.path.join(home, "checkpoints")


def hub_cache():
    """The Hugging Face hub cache, as huggingface_hub finds it (HF_HUB_CACHE, HUGGINGFACE_HUB_CACHE, HF_HOME/hub,
    XDG_CACHE_HOME/huggingface/hub, ~/.cache/huggingface/hub), without importing it."""
    def expanded(path):
        return os.path.expandvars(os.path.expanduser(path))
    hf_home = expanded(os.getenv("HF_HOME", os.path.join(os.getenv("XDG_CACHE_HOME", os.path.join(
        os.path.expanduser("~"), ".cache")), "huggingface")))
    return expanded(os.getenv("HF_HUB_CACHE", os.getenv("HUGGINGFACE_HUB_CACHE", os.path.join(hf_home, "hub"))))


def model_files():
    """The files TagPup's models are kept in: the face models' three weight files, then the hub repository folder of
    each photo model. Named, never the folders around them, which other programs share."""
    return ([os.path.join(face_weights_folder(), name) for name in face_weights()]
            + [os.path.join(hub_cache(), "models--" + model["repository"].replace("/", "--")) for model in MODELS.values()])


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
