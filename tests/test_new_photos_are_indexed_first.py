"""New work first inside one index run (owner, 2026-12-05; docs/plans/new-work-first.md, cut 1): tagpup_cli.py's index
sorts the photos it works by photo_fingerprints.work_tier, stably.

A share arrives with new photos beside a changed one in an old folder, whose other photos are owed only the background's
catch-up (indexed with --skip-faces, never examined for faces). What a person lives through:

* the run works the new photos first, then the changed one, then the catch-up, each tier in the walk's order; a clip
  among them is worked after every photo, as before; the photos worked are those the walk found new or owed, and none is
  owed after;
* a run stopped before it kept anything leaves every photo owed as it was and the new ones with no row, and the next run
  works them in tier order;
* with --skip-faces the new photos still come first; with --force-reembed every photo is worked again, in the walk's
  order.

CLIP and the face models are the stand-ins of tests/test_an_index_reads_the_next_photos_ahead.py, which note each picture
they are handed, in order: the order the card worked the photos. ExifTool and ffmpeg are real (ffmpeg is the index's
prerequisite); the library is made by the picker's Create in a home of its own.
"""
import os
import sys
import unittest
from unittest import mock

from click.testing import CliRunner

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import own_home  # noqa: E402
from test_a_clip_is_indexed_as_a_video import TOOLS, clip  # noqa: E402
from test_an_index_reads_the_next_photos_ahead import COLOURS, StandIns, photo  # noqa: E402

import tagpup_cli  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import images  # noqa: E402
from tagpup.ml import clip as clip_model  # noqa: E402
from tagpup.services import faces as face_records  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import search  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db, embeddings, photo_fingerprints  # noqa: E402

#: The folder's photos as its listing gives them; the last two arrive new, after the first index.
OLD, NEW = ("a1.jpg", "a2.jpg", "a3.jpg", "a4.jpg"), ("z1.jpg", "z2.jpg")
NAMES = OLD + NEW
#: The photo another program changes (its picture, then its modified time).
CHANGED = "a2.jpg"
#: Each photo's own size: what tells the pictures CLIP was shown apart.
SIZE = {name: (40 + 4 * number, 48) for number, name in enumerate(NAMES)}
#: The order the run works them: the new, then the changed, then the catch-up, each in the walk's order.
IN_TIERS = ["z1.jpg", "z2.jpg", "a2.jpg", "a1.jpg", "a3.jpg", "a4.jpg"]
UNEXAMINED, STALE = (photo_fingerprints.UNEXAMINED,), (photo_fingerprints.STALE, photo_fingerprints.UNEXAMINED)


@unittest.skipIf(TOOLS.problem, "ffmpeg is not installed on this machine (winget install Gyan.FFmpeg): %s" % TOOLS.problem)
@unittest.skipIf(own_home.installed_exiftool() is None, "ExifTool not installed")
class NewPhotosAreIndexedFirst(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="new_first_")
        self.models = StandIns(self)
        self.library = self.home.library("harbour.db")
        self.assertEqual(1, library_actions.create(self.library).changed)
        self.folder = os.path.join(self.home.root, "Harbour")

    def index(self, *options, code=0):
        result = CliRunner().invoke(tagpup_cli.cli, ["--db", self.library, "index", *options, self.folder])
        self.assertEqual(code, result.exit_code, result.output)
        return result.output

    def path(self, name):
        return os.path.join(self.folder, name)

    def owed(self):
        """{file name: reasons} the owed scan (sync's and the index's answer) gives the folder's files, faces asked by
        the library's detector."""
        settings = library_settings.of(Library(self.library))
        conn = db.connect(db.readonly_uri(self.library), uri=True)
        try:
            found = photo_fingerprints.owed(conn, embeddings.model_key(**settings.embedder),
                                            face_records.detector_named(settings.faces),
                                            images.stamps_under(self.folder))
        finally:
            conn.close()
        return {os.path.basename(owed.path): owed.reasons for owed in found.values()}

    def rows(self):
        conn = db.connect(db.readonly_uri(self.library), uri=True)
        try:
            return {os.path.basename(path) for (path,) in conn.execute("SELECT path FROM photos")}
        finally:
            conn.close()

    def looked_at(self):
        """The photos the card looked at for faces, in the order it did."""
        return [os.path.basename(path) for path, _size in self.models.detected]

    def shown(self):
        """The photos CLIP was shown, in the order it was, by their sizes."""
        named = {size: name for name, size in SIZE.items()}
        return [named[size] for size, _colour in self.models.shown]

    def arrive(self):
        """The old folder indexed with no look for faces; then another program changes one photo's picture and the new
        photos arrive beside it."""
        for number, name in enumerate(OLD):
            photo(self.path(name), COLOURS[number], SIZE[name])
        self.index("--skip-faces")
        self.assertEqual({name: UNEXAMINED for name in OLD}, self.owed())
        photo(self.path(CHANGED), COLOURS[6], SIZE[CHANGED])
        modified = os.stat(self.path(CHANGED)).st_mtime + 10
        os.utime(self.path(CHANGED), (modified, modified))
        for number, name in enumerate(NEW):
            photo(self.path(name), COLOURS[len(OLD) + number], SIZE[name])
        self.assertEqual([name for name in NAMES], [os.path.basename(stamp[0]) for stamp in
                                                    images.stamps_under(self.folder).values()
                                                    if images.kind_of(stamp[0]) == "photo"], "the walk's order")
        self.assertEqual(dict({name: UNEXAMINED for name in OLD}, **{CHANGED: STALE}), self.owed())
        self.models.shown.clear()
        self.models.detected.clear()

    def test_new_photos_first_then_the_changed_then_the_catch_up_and_a_clip_after_every_photo(self):
        self.arrive()
        clip(self.folder, "harbour.mp4")
        clips_after, shown_clip = [], clip_model.ClipModel.embed_inputs

        def noted(model, image_inputs):
            clips_after.append(len(self.models.detected))
            return shown_clip(model, image_inputs)
        with mock.patch.object(clip_model.ClipModel, "embed_inputs", noted):
            self.index()

        self.assertEqual(IN_TIERS, self.looked_at())
        self.assertEqual([len(NAMES)], clips_after, "the clip was not worked after every photo")
        # The photos worked are the walk's new and owed ones, each once, and nothing is owed after.
        self.assertEqual(set(NAMES) | {"harbour.mp4"}, self.rows())
        self.assertEqual({}, self.owed())

    def test_a_run_stopped_before_it_kept_anything_leaves_the_same_photos_owed_and_the_next_works_them_in_tiers(self):
        self.arrive()
        before = self.owed()

        def stopped(embeddings, file_path, prepared):
            raise KeyboardInterrupt()
        with mock.patch.object(search.PhotoEmbeddings, "made", stopped):
            self.index(code=1)
        self.assertEqual(before, self.owed())
        self.assertEqual(set(OLD), self.rows(), "a new photo was given a row by a run that kept nothing")

        self.models.detected.clear()
        self.index()
        self.assertEqual(IN_TIERS, self.looked_at())
        self.assertEqual({}, self.owed())

    def test_with_skip_faces_the_new_photos_still_come_first(self):
        self.arrive()
        self.index("--skip-faces")
        # Faces not asked, the catch-up is owed nothing: the new photos, then the changed one.
        self.assertEqual(["z1.jpg", "z2.jpg", "a2.jpg"], self.shown())
        self.assertEqual([], self.looked_at())

    def test_force_reembed_works_every_photo_again_in_the_walks_order(self):
        self.arrive()
        self.index("--force-reembed")
        self.assertEqual(list(NAMES), self.looked_at())


if __name__ == "__main__":
    unittest.main()
