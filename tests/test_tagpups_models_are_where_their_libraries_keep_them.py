"""TagPup's model files are named where the libraries that load them keep them (Views/AI; docs/plans/storage-view.md,
SV2): photo_models.model_files(), read without torch, gives the face weights in the folder beside torch.hub.get_dir() and
each photo model's repository folder in huggingface_hub's cache, as open_clip names the repository, whichever of their
environment variables is set; the Storage row counts these and nothing else of the folders other programs share. The
pins (docs/plans/model-files-read-only.md, MF) name the files open_clip and the tokenizer read, and a container's models
folder (tagpup.ml.models_folder.HOMES) is where the hub and torch look when those variables name it.
"""
import re
import importlib
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import huggingface_hub.constants as hub_constants  # noqa: E402
import torch.hub  # noqa: E402
from open_clip import get_model_config, pretrained  # noqa: E402

from tagpup.ml import models_folder, photo_models  # noqa: E402

VARIABLES = ("TORCH_HOME", "XDG_CACHE_HOME", "HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE")
SETTINGS = (
    {},
    {"XDG_CACHE_HOME": "H:/caches"},
    {"TORCH_HOME": "~/models/torch", "XDG_CACHE_HOME": "H:/caches"},
    {"HF_HOME": "E:/hf"},
    {"HUGGINGFACE_HUB_CACHE": "F:/legacy-hub", "HF_HOME": "E:/hf"},
    {"HF_HUB_CACHE": "$TAGPUP_TEST_CACHE/hub", "TAGPUP_TEST_CACHE": "G:/cache", "HUGGINGFACE_HUB_CACHE": "F:/x"},
)


class TheModelsFilesAreTheirLibrariesOwn(unittest.TestCase):
    def tearDown(self):
        importlib.reload(hub_constants)   # back to the process's own environment

    def test_each_setting_of_the_variables_names_the_folders_torch_and_the_hub_use(self):
        for setting in SETTINGS:
            with self.subTest(setting=setting):
                kept = {name: value for name, value in os.environ.items() if name not in VARIABLES}
                with mock.patch.dict(os.environ, {**kept, **setting}, clear=True):
                    hub = importlib.reload(hub_constants).HF_HUB_CACHE
                    files = photo_models.model_files()
                    checkpoints = os.path.join(os.path.dirname(torch.hub.get_dir()), "checkpoints")
                self.assertEqual([os.path.join(checkpoints, name) for name in photo_models.face_weights()], files[:3])
                self.assertEqual([os.path.join(hub, "models--timm--ViT-SO400M-14-SigLIP2")], files[3:])

    def test_each_photo_models_repository_is_the_one_open_clip_downloads(self):
        for (name, weights), model in photo_models.MODELS.items():
            with self.subTest(model=name):
                self.assertEqual(model["repository"], pretrained.get_pretrained_cfg(name, weights)["hf_hub"].strip("/"))
                self.assertEqual(model["repository"], get_model_config(name)["text_cfg"]["hf_tokenizer_name"])
        self.assertEqual(len(photo_models.MODELS), len(photo_models.model_files()) - len(photo_models.face_weights()))

    def test_each_pin_names_the_files_a_load_reads(self):
        weights = next(iter(pretrained._get_safe_alternatives(pretrained.HF_WEIGHTS_NAME)))   # open_clip's first ask
        for model in photo_models.MODELS.values():
            self.assertRegex(model["revision"], r"^[0-9a-f]{40}$")
            self.assertEqual({weights, "tokenizer.json", "special_tokens_map.json"}, set(model["files"]))
            for sha256, size in list(model["files"].values()) + [photo_models.RECOGNISER_PIN]:
                self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", sha256) and size > 0, (sha256, size))

    def test_a_models_folder_is_where_the_hub_and_torch_look_when_its_homes_are_set(self):
        folder = os.path.abspath("models-folder")
        kept = {name: value for name, value in os.environ.items() if name not in VARIABLES}
        with mock.patch.dict(os.environ, {**kept, **models_folder.homes(folder)}, clear=True):
            self.assertEqual(importlib.reload(hub_constants).HF_HUB_CACHE,
                             photo_models.hub_cache(models_folder.homes(folder)))
            self.assertEqual(os.path.join(os.path.dirname(torch.hub.get_dir()), "checkpoints"),
                             photo_models.face_weights_folder(models_folder.homes(folder)))


if __name__ == "__main__":
    unittest.main()
