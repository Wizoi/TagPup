"""V86 (Views/AI; docs/plans/model-files-read-only.md, MF): a container's models folder, filled at each `docker compose up`
by tagpup.ml.models_folder from the admin's drop folder and the Hub, holds the pinned files alone, where Hugging Face and
torch read them offline.

The admin's first `up` on a NAS with no face files starts TagPup with the faces said missing; the three files dropped
and `up` run again copies them; every `up` after re-hashes the folder offline and asks the Hub nothing; a fill cut
part-way, a planted file, a download that never ends or is not its pin, a busy Hub or an answer cut part-way, a drop
its group could write, two fills at once and a folder no fill has held each end as the plan's "How it fails" says.

The pins are a fictional model's (the real files are gigabytes), set in photo_models as the fill reads them; the Hub is
a fake answering by URL (no test reaches the network), and nothing is loaded (tests/test_no_test_loads_a_model.py).
Windows keeps no group or other permission bits, so the drop's are the test's own (`mode_of`).
"""
import contextlib
import errno
import hashlib
import http.client
import io
import os
import stat
import sys
import tempfile
import threading
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from waiting import wait_until  # noqa: E402

from tagpup.core import byte_lock  # noqa: E402
from tagpup.ml import models_folder, photo_models  # noqa: E402

REPOSITORY = "example-org/Fictional-ViT"
REVISION = "0c1d2e3f405162738495a6b7c8d9e0f1a2b3c4d5"
HUB_FILES = {"open_clip_model.safetensors": b"the weights of a fictional photo model " * 300,
             "tokenizer.json": b'{"model": {"vocab": {"<pad>": 0, "heron": 1}}}',
             "special_tokens_map.json": b'{"pad_token": "<pad>"}'}
DETECTORS = {photo_models.detector_file(side): b"a fictional detector traced at %d " % side * 40
             for side in photo_models.DETECTOR_SQUARES}
RECOGNISER = b"a fictional recogniser " * 200


def pin(data):
    return hashlib.sha256(data).hexdigest(), len(data)


MODELS = {("Fictional-ViT", "fictional"): {"word_cut": 0.1, "sizes": False, "repository": REPOSITORY,
                                           "revision": REVISION, "files": {n: pin(b) for n, b in HUB_FILES.items()}}}


class Endless(io.RawIOBase):
    """An answer that never ends."""

    def readable(self):
        return True

    def read(self, size=-1):
        return b"x" * (size if size and size > 0 else 1024)


class Cut(io.BytesIO):
    """An answer cut part-way, after its first 8 bytes, by `error`."""

    def __init__(self, data, error=None):
        super().__init__(data)
        self.error = error or ConnectionResetError("the connection was reset")

    def read(self, size=-1):
        if self.tell():
            raise self.error
        return super().read(8)


class Hub:
    """The Hub, faked: each URL asked, answered with its file's bytes; `offline`: no route; `answers`: a name's own."""

    def __init__(self):
        self.asked, self.offline, self.answers = [], False, {}

    def __call__(self, url):
        self.asked.append(url)
        if self.offline:
            raise urllib.error.URLError("no route to host")
        name = url.rsplit("/", 1)[1]
        answer = self.answers.get(name)
        if isinstance(answer, Exception):
            raise answer
        if answer is not None:
            return answer()
        if url != "%s/%s/resolve/%s/%s" % (models_folder.HUB, REPOSITORY, REVISION, name):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return io.BytesIO(HUB_FILES[name])


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.chmod(path, 0o600)
    with open(path, "wb") as handle:
        handle.write(data)


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


class AModelsFolderIsFilledToItsPins(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(scratch.cleanup)
        self.folder = os.path.join(scratch.name, "models")
        self.drop = os.path.join(scratch.name, "face-models")
        for name, data in {**DETECTORS, photo_models.RECOGNISER_FILE: RECOGNISER}.items():
            put(os.path.join(self.drop, name), data)
        for patched in (mock.patch.object(photo_models, "MODELS", MODELS),
                        mock.patch.object(photo_models, "RECOGNISER_PIN", pin(RECOGNISER))):
            patched.start()
            self.addCleanup(patched.stop)
        self.hub = Hub()
        #: The paths the admin left writable by their group (Windows keeps no such bit: the test's own).
        self.shared = set()
        environ = models_folder.homes(self.folder)
        self.hub_cache = photo_models.hub_cache(environ)
        self.repository = photo_models.repository_folder(MODELS[("Fictional-ViT", "fictional")], environ)
        self.snapshot = photo_models.snapshot_folder(MODELS[("Fictional-ViT", "fictional")], environ)
        self.checkpoints = photo_models.face_weights_folder(environ)

    def mode_of(self, path):
        writable = 0o020 if path in self.shared else 0
        return (0o40755 if os.path.isdir(path) else 0o100644) | writable

    def fill(self, **kwargs):
        said = []
        code = models_folder.fill(self.folder, self.drop, fetch=self.hub, say=said.append, mode_of=self.mode_of,
                                  **kwargs)
        return code, "\n".join(said)

    def files(self):
        """{a file under the folder, by its path: its mtime in ns}: what a fill left."""
        return {os.path.join(where, name): os.stat(os.path.join(where, name)).st_mtime_ns
                for where, _dirs, names in os.walk(self.folder) for name in names}

    def assertFilled(self):
        for name, data in HUB_FILES.items():
            self.assertEqual(data, read(os.path.join(self.snapshot, name)), name)
        for name, data in {**DETECTORS, photo_models.RECOGNISER_FILE: RECOGNISER}.items():
            self.assertEqual(data, read(os.path.join(self.checkpoints, name)), name)
        self.assertEqual(REVISION.encode("ascii"), read(os.path.join(self.repository, "refs", "main")))
        self.assertEqual([], [path for path in self.files() if path.endswith(models_folder.PART)])

    def test_an_empty_folder_filled_is_read_offline_as_the_hub_reads_it_and_held_at_every_up_after(self):
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertFilled()
        self.assertEqual(sorted("%s/%s/resolve/%s/%s" % (models_folder.HUB, REPOSITORY, REVISION, name)
                                for name in HUB_FILES), sorted(self.hub.asked), "each at the pinned commit, never main")
        self.assertIn("filled, downloaded", said)
        for name, data in DETECTORS.items():
            self.assertIn("%s: copied from the drop folder, SHA-256 %s." % (name, pin(data)[0]), said)
        for path in self.files():
            if not path.endswith(models_folder.LOCK):
                self.assertFalse(os.access(path, os.W_OK), path)

        from huggingface_hub import constants, hf_hub_download
        before = self.files()
        with mock.patch.object(constants, "HF_HUB_OFFLINE", True):
            for name, data in HUB_FILES.items():
                found = hf_hub_download(REPOSITORY, name, cache_dir=self.hub_cache)
                self.assertEqual(os.path.normcase(os.path.join(self.snapshot, name)),
                                 os.path.normcase(os.path.normpath(found)))
                self.assertEqual(data, read(found))
        self.assertEqual(before, self.files(), "offline, the Hub's library writes nothing into the folder")
        self.assertEqual(40, len(read(os.path.join(self.repository, "refs", "main"))))

        self.hub.asked.clear()
        code, said = self.fill()   # the next `up`, and a restart's
        self.assertEqual(0, code, said)
        self.assertEqual([], self.hub.asked, "the Hub is asked only for a pinned file missing")
        self.assertEqual(before, self.files(), "refs/main and every file kept as they were")
        self.assertIn("The photo model Fictional-ViT (fictional): held", said)
        for name, data in DETECTORS.items():
            self.assertIn("%s: held, SHA-256 %s." % (name, pin(data)[0]), said)

    def test_a_pinned_file_changed_in_the_folder_stops_the_start_and_is_fetched_again_at_the_next_up(self):
        self.assertEqual(0, self.fill()[0])
        put(os.path.join(self.snapshot, "tokenizer.json"), b'{"model": "planted"}')
        put(os.path.join(self.checkpoints, photo_models.RECOGNISER_FILE), b"planted")
        self.hub.asked.clear()
        code, said = self.fill()
        self.assertEqual(1, code, said)
        self.assertIn("tokenizer.json is not its pinned file", said)
        self.assertIn("%s is not its pinned file" % photo_models.RECOGNISER_FILE, said)
        self.assertFalse(os.path.exists(os.path.join(self.snapshot, "tokenizer.json")))
        self.assertFalse(os.path.exists(os.path.join(self.checkpoints, photo_models.RECOGNISER_FILE)))
        self.assertEqual([], self.hub.asked, "what failed its pin is not fetched again by the fill that removed it")
        self.assertIn("TagPup is not started", said)

        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertFilled()

    def test_a_download_that_is_not_its_pin_is_removed_and_stops_the_start(self):
        for answer in (Endless, lambda: io.BytesIO(b"y" * len(HUB_FILES["tokenizer.json"]))):
            with self.subTest(answer=answer):
                self.hub.answers = {"tokenizer.json": answer}
                code, said = self.fill()
                self.assertEqual(1, code, said)
                self.assertIn("tokenizer.json was downloaded but is not its pinned file", said)
                self.assertFalse(os.path.exists(os.path.join(self.snapshot, "tokenizer.json")))
                self.assertEqual([], [path for path in self.files() if path.endswith(models_folder.PART)])
                if answer is Endless:
                    self.assertIn("more than its %d bytes" % len(HUB_FILES["tokenizer.json"]), said)

    def test_a_busy_hub_or_an_answer_cut_part_way_starts_tagpup_with_the_file_said_missing(self):
        data = HUB_FILES["tokenizer.json"]
        for answer, words in ((urllib.error.HTTPError("u", 503, "Service Unavailable", {}, None), "the Hub answered 503"),
                              (urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None), "the Hub answered 429"),
                              (urllib.error.HTTPError("u", 404, "Not Found", {}, None), "the Hub answered 404"),
                              (lambda: Cut(data), "cut part-way (the connection was reset)"),
                              (lambda: Cut(data, TimeoutError("The read operation timed out")), "cut part-way (The read"),
                              (lambda: Cut(data, http.client.IncompleteRead(data[:8], len(data) - 8)), "cut part-way"),
                              (http.client.RemoteDisconnected("Remote end closed connection"), "could not be reached")):
            with self.subTest(words=words):
                self.hub.answers = {"tokenizer.json": answer}
                self.hub.asked.clear()
                code, said = self.fill()
                self.assertEqual(0, code, said)
                self.assertIn("missing tokenizer.json, special_tokens_map.json; ", said)
                self.assertIn(words, said)
                self.assertNotIn("not its pinned file", said)
                self.assertNotIn("TagPup is not started", said)
                self.assertEqual(1, len([url for url in self.hub.asked if "special_tokens_map" in url or
                                         "tokenizer" in url]), "the rest of the model is not asked after it")
                self.assertFalse(os.path.exists(os.path.join(self.snapshot, "tokenizer.json")))
                self.assertEqual([], [path for path in self.files() if path.endswith(models_folder.PART)])
        self.hub.answers = {}
        code, said = self.fill()   # the next `up`, the Hub answering
        self.assertEqual(0, code, said)
        self.assertFilled()

    def test_a_volume_that_fills_up_part_way_is_said_as_the_folders_fault_not_the_hubs(self):
        def full(path, mode="r", *rest):
            handle = open(path, mode, *rest)
            if path.endswith("tokenizer.json" + models_folder.PART):
                handle.write = mock.Mock(side_effect=OSError(errno.ENOSPC, "No space left on device"))
            return handle

        with mock.patch.object(models_folder, "open", full, create=True):
            code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertIn("missing tokenizer.json, special_tokens_map.json; it could not be written to the models folder "
                      "([Errno %d] No space left on device)" % errno.ENOSPC, said)
        self.assertNotIn("the Hub", said)
        self.assertEqual([], [path for path in self.files() if path.endswith(models_folder.PART)])
        code, said = self.fill()   # the next `up`, with room
        self.assertEqual(0, code, said)
        self.assertFilled()

    def test_a_folder_no_fill_has_held_is_refused_and_left_as_it_was(self):
        kept = [os.path.join(self.folder, "Pictures", "a.jpg"), os.path.join(self.folder, "notes.txt")]
        for path in kept:
            put(path, b"the owner's")
        code, said = self.fill()
        self.assertEqual(1, code, said)
        self.assertIn("holds 2 entries and no fill has held it", said)
        self.assertEqual([], self.hub.asked)
        self.assertEqual(sorted(kept), sorted(self.files()), "nothing removed, no lock left")
        for path in kept:
            os.remove(path)
        os.rmdir(os.path.join(self.folder, "Pictures"))
        code, said = self.fill()   # an empty folder, a new volume's
        self.assertEqual(0, code, said)
        self.assertFilled()

    def test_the_lock_is_the_fills_uid_alone_so_no_other_can_hold_it(self):
        set_modes = []
        chmod = os.chmod
        with mock.patch.object(models_folder.os, "chmod",
                               side_effect=lambda path, mode: (set_modes.append((path, mode)), chmod(path, mode))):
            self.assertEqual(0, self.fill()[0])
        lock = os.path.join(self.folder, models_folder.LOCK)
        self.assertEqual([0o600], [mode for path, mode in set_modes if path == lock])
        if os.name == "posix":   # Windows keeps no group or other bits to read
            self.assertEqual(0o600, stat.S_IMODE(os.stat(lock).st_mode))

    def test_offline_a_filled_folder_is_held_and_an_empty_one_starts_with_its_files_said_missing(self):
        self.hub.offline = True
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertIn("missing %s; the Hub could not be reached" % ", ".join(HUB_FILES), said)
        self.assertIn(models_folder.how_to_fill(), said)
        self.assertEqual(1, len(self.hub.asked), "no route: the Hub is not asked for the rest")

        self.hub.offline = False
        self.assertEqual(0, self.fill()[0])
        self.hub.offline = True
        self.hub.asked.clear()
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertEqual([], self.hub.asked)
        self.assertFilled()

    def test_what_no_pin_names_is_removed_and_a_cut_fill_is_downloaded_again(self):
        self.assertEqual(0, self.fill()[0])
        os.chmod(os.path.join(self.snapshot, "open_clip_model.safetensors"), 0o600)
        os.remove(os.path.join(self.snapshot, "open_clip_model.safetensors"))   # the PC off mid-download
        planted = [os.path.join(self.snapshot, "open_clip_model.safetensors" + models_folder.PART),
                   os.path.join(self.snapshot, "open_clip_pytorch_model.bin"),
                   os.path.join(self.snapshot, "open_clip_config.json"),
                   os.path.join(self.repository, "blobs", "bd58"),
                   os.path.join(self.hub_cache, ".locks", REPOSITORY.replace("/", "--"), "a.lock"),
                   os.path.join(self.hub_cache, "CACHEDIR.TAG"),
                   os.path.join(self.checkpoints, "another_programs_model.pth"),
                   os.path.join(self.folder, "extra", "inside", "file.bin"),
                   os.path.join(self.folder, "scrfd_10g_640.pt")]
        for path in planted:
            put(path, b"planted")
        link = os.path.join(self.checkpoints, "linked.pt")
        with contextlib.suppress(OSError):   # a link needs a privilege on Windows that this PC's account may not hold
            os.symlink(os.path.join(self.drop, photo_models.detector_file(640)), link)
        code, said = self.fill()
        self.assertEqual(0, code, said)
        for path in planted + [link, os.path.join(self.folder, "extra")]:
            self.assertFalse(os.path.lexists(path), path)
        self.assertIn("Removed huggingface/hub/models--example-org--Fictional-ViT/snapshots/%s/"
                      "open_clip_pytorch_model.bin: no pin names it." % REVISION, said)
        self.assertIn("Removed extra: no pin names it.", said)
        self.assertFilled()

    def test_a_detector_is_copied_as_dropped_and_adaface_only_as_its_pin(self):
        put(os.path.join(self.drop, photo_models.RECOGNISER_FILE), b"not adaface")
        code, said = self.fill()
        self.assertEqual(1, code, said)
        self.assertIn("one in the drop folder is left there: replace or remove it first", said,
                      "another `up` alone never gets past a wrong file in the drop")
        self.assertIn("The face recogniser %s in the drop folder is not its pinned file" % photo_models.RECOGNISER_FILE,
                      said)
        self.assertFalse(os.path.exists(os.path.join(self.checkpoints, photo_models.RECOGNISER_FILE)))
        for name in DETECTORS:
            self.assertTrue(os.path.isfile(os.path.join(self.checkpoints, name)), name)

        put(os.path.join(self.drop, photo_models.RECOGNISER_FILE), RECOGNISER)
        remade = b"the detector traced again"
        put(os.path.join(self.drop, photo_models.detector_file(640)), remade)
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertIn("%s: copied from the drop folder, SHA-256 %s." % (photo_models.detector_file(640), pin(remade)[0]),
                      said)
        self.assertEqual(remade, read(os.path.join(self.checkpoints, photo_models.detector_file(640))))

        os.remove(os.path.join(self.drop, photo_models.detector_file(1280)))
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertIn("%s: held, SHA-256 %s." % (photo_models.detector_file(1280),
                                                 pin(DETECTORS[photo_models.detector_file(1280)])[0]), said)

    def test_a_drop_its_group_could_write_or_not_listed_gives_no_face_model(self):
        self.shared = {self.drop}
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertIn("is writable by its group or others: refused", said)
        self.assertEqual([], os.listdir(self.checkpoints))
        self.assertIn("The face models: Missing %s" % ", ".join(photo_models.face_weights()), said)
        self.assertIn(models_folder.DROP, said)

        self.shared = {os.path.join(self.drop, photo_models.detector_file(640))}
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertIn("The face detector %s in the drop folder is a link, or writable by its group or others: refused"
                      % photo_models.detector_file(640), said)
        self.assertEqual(sorted([photo_models.detector_file(1280), photo_models.RECOGNISER_FILE]),
                         sorted(os.listdir(self.checkpoints)))

        self.drop = os.path.join(self.drop, "not there")
        code, said = self.fill()
        self.assertEqual(0, code, said)
        self.assertIn("could not be listed", said)
        self.assertIn("Missing %s:" % photo_models.detector_file(640), said)

    def test_a_second_fill_waits_for_the_first(self):
        planted = os.path.join(self.folder, "open_clip_pytorch_model.bin")
        put(planted, b"planted")
        held = byte_lock.Lock(os.path.join(self.folder, models_folder.LOCK))
        self.assertTrue(held.acquire())
        try:
            code, said = self.fill(wait=0)
            self.assertEqual(1, code, said)
            self.assertIn("Another fill of the models folder is under way: waiting for it.", said)
            self.assertTrue(os.path.exists(planted), "the folder is not touched while another fill holds it")

            said, done = [], []
            second = threading.Thread(target=lambda: done.append(models_folder.fill(
                self.folder, self.drop, fetch=self.hub, say=said.append, mode_of=self.mode_of, wait=60)))
            second.start()
            wait_until(lambda: said, what="the second fill saying it waits")
            self.assertTrue(os.path.exists(planted))
        finally:
            held.release()
        second.join(60)
        self.assertEqual([0], done, said)
        self.assertFalse(os.path.exists(planted))
        self.assertFilled()

    def test_the_step_runs_it_on_its_two_folders(self):
        self.hub.offline = True
        out = io.StringIO()
        with mock.patch.object(models_folder, "_fetch", self.hub), \
                mock.patch.object(models_folder, "_mode_of", self.mode_of), contextlib.redirect_stdout(out):
            self.assertEqual(0, models_folder.main([self.folder, self.drop]))
        self.assertIn("The photo model Fictional-ViT (fictional): missing", out.getvalue())
        self.assertIn("`docker compose logs models`", out.getvalue())
        self.assertIn("The face detector %s: copied from the drop folder" % photo_models.detector_file(640),
                      out.getvalue())


if __name__ == "__main__":
    unittest.main()
