"""A clip is deleted as a photo is (C4; DECISIONS 2026-11-08, A5, cut B; 2026-12-30 "One path for all recycling"): it is
renamed into TagPup's bin, the .tagpup-deleted folder of its root, whole, and leaves the library with everything it had:
its row, its vector and frames, its poster. One larger than the bin keeps (deleted.cap_percent of its disk) is deleted for
good only once the owner confirmed a question naming it; a start that did not is refused, nothing touched, and the photos
beside it are kept as always. One held open, or that cannot be looked at, is left with its row and a sentence.

What the owner lives through: a day in the library view holds photos and clips together; a Delete of the day asks first
(the delete-check), then deletes them. Meanwhile the clip may be opened again, from this page or another, in any view: the
server, which alone knows which files a delete is working on, refuses a range of that clip (409, "This video is being
deleted.") and plays every other, until the delete has ended, done or failed.

A real one-second clip made by the machine's ffmpeg (as tests/test_a_clip_is_not_turned.py makes it); rows as the
indexer records a read (tests/view_library.py, which gives a .mov its kind 'video'). The library is rooted at its Pictures
folder, so the bin is the test's own; its disk is stood in for (shutil.disk_usage) where a test needs the cap between the
photo and the clip. Flask's test client in a home of its own. Skipped, saying so, without ffmpeg. Fictional names only.
"""
import hashlib
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import web_client  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import paths  # noqa: E402
from tagpup.files import names, recycle_bin  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.services import thumbnails  # noqa: E402
from tagpup.services import photos as photo_service  # noqa: E402
from tagpup.store import db, embeddings  # noqa: E402

TOOLS = config.locate_ffmpeg()
MODEL = embeddings.model_key("ViT-T", "tiny", True, 1.4, 512)
VECTOR = b"\x00\x00\x80\x3f" * 4
FRAMES = [bytes([n]) * 16 for n in range(1, 5)]
MOVE = names.move


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


@unittest.skipIf(TOOLS.problem, "ffmpeg is not installed on this machine (winget install Gyan.FFmpeg): %s" % TOOLS.problem)
class APhotoAndAClip(unittest.TestCase):
    """A photo and a clip in one folder of a library rooted at its Pictures folder: the setting of each scenario below."""

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        os.makedirs(self.vl.pictures, exist_ok=True)
        rooted = library_settings.change(self.vl.library, {library_settings.ROOTS: self.vl.pictures})
        self.assertTrue(rooted.ok, rooted.message())
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)
        self.kept_folder = os.path.join(self.vl.pictures, paths.DELETED_FOLDER)
        self.folder = os.path.join(self.vl.pictures, "Harbour")
        self.photo_path = os.path.join(self.folder, "pier.jpg")
        make_jpeg(self.photo_path, size=(32, 32))
        self.photo = self.vl.photo("Harbour", "pier.jpg", at=self.photo_path)
        self.clip_path = os.path.join(self.folder, "jetty.mov")
        corpus.clip(self.clip_path, ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                                     "-t", "1", "-pix_fmt", "yuv420p", "-metadata", "creation_time=2021-07-04T18:30:00Z"],
                    TOOLS.ffmpeg)
        self.clip = self.vl.photo("Harbour", "jetty.mov", at=self.clip_path)
        self.assertEqual([("video",)], self.vl.rows("SELECT kind FROM photos WHERE id = ?", self.clip),
                         "the clip's row is of kind video, as the indexer records it")
        self.clip_bytes = digest(self.clip_path)

    def kept(self):
        """{name: path} of what TagPup's bin keeps."""
        return {name: os.path.join(folder, name) for folder, _dirs, files in os.walk(self.kept_folder) for name in files}

    def post(self, route, body):
        return self.client.post("/library/api/" + route, json=body)

    def asked(self, *ids):
        reply = self.post("library/selection/delete-check", {"selection": {"ids": list(ids)}})
        self.assertEqual(200, reply.status_code, reply.data)
        return reply.get_json()

    def delete_all(self, *ids, **params):
        asked = self.asked(*ids)
        reply = self.post("library/bulk-edit", {"op": "delete", "selection": {"ids": list(ids)},
                                                "params": {"token": asked["token"], **params}})
        return asked, reply

    def between(self):
        """A disk whose cap (deleted.cap_percent, 5%) keeps the photo but not the clip."""
        photo, clip = os.path.getsize(self.photo_path), os.path.getsize(self.clip_path)
        cap = (photo + clip) // 2
        self.assertTrue(photo < cap < clip, (photo, cap, clip))
        total = cap * 20
        return mock.patch.object(recycle_bin.shutil, "disk_usage",
                                 side_effect=lambda path: shutil._ntuple_diskusage(total, 0, total))

    def assert_gone(self, path, photo_id):
        self.assertFalse(os.path.exists(path), "%s is deleted" % os.path.basename(path))
        self.assertEqual([], self.vl.rows("SELECT id FROM photos WHERE id = ?", photo_id), "and its row with it")

    def assert_kept_where_it_was(self, path, photo_id):
        self.assertTrue(os.path.exists(path), "%s is where it was" % os.path.basename(path))
        self.assertEqual([(photo_id,)], self.vl.rows("SELECT id FROM photos WHERE id = ?", photo_id), "its row stays")

    def assert_clip_untouched(self):
        self.assertTrue(os.path.exists(self.clip_path), "the clip is where it was")
        self.assertEqual(self.clip_bytes, digest(self.clip_path), "the clip's file is byte for byte as it was")
        self.assertEqual([("video",)], self.vl.rows("SELECT kind FROM photos WHERE id = ?", self.clip), "its row stays")
        self.assertNotIn("jetty.mov", self.kept(), "nothing of it is in TagPup's bin")

    def posters(self, photo_id):
        root = self.vl.library.thumbs
        return sum(1 for _folder, _dirs, names_ in os.walk(root) for name in names_ if name.startswith("%d_" % photo_id))


class AClipInTagPupsBin(APhotoAndAClip):
    def test_a_day_of_a_photo_and_a_clip_is_kept_in_tagpups_bin_the_clip_whole(self):
        asked, reply = self.delete_all(self.photo, self.clip)
        self.assertEqual(({"count": 0, "names": []}, 30), (asked["for_good"], asked["keep_days"]))
        done = reply.get_json()
        self.assertEqual((2, 0, 0), (done["changed"], done["error_count"], done["for_good"]), done["errors"])
        self.assert_gone(self.photo_path, self.photo)
        self.assert_gone(self.clip_path, self.clip)
        self.assertEqual({"pier.jpg", "jetty.mov"}, set(self.kept()))
        self.assertEqual(self.clip_bytes, digest(self.kept()["jetty.mov"]), "the clip is in the bin, whole")

    def test_a_clip_deleted_from_its_panel_takes_its_vector_frames_and_poster_with_it(self):
        db.write_with_connection(self.vl.path, lambda conn: embeddings.put_by_id(
            conn, self.clip, MODEL, 1.0, 1, VECTOR, None, frames=FRAMES))
        thumbnails.serve(self.vl.library, self.clip, config.locate_ffmpeg)
        self.assertEqual([(1,)], self.vl.rows("SELECT COUNT(*) FROM embeddings WHERE photo_id = ?", self.clip))
        self.assertEqual([(4,)], self.vl.rows("SELECT COUNT(*) FROM embedding_frames WHERE photo_id = ?", self.clip))
        self.assertGreater(self.posters(self.clip), 0, "its poster is in the cache")
        reply = self.post("photo/delete", {"path": self.clip_path})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertEqual("Kept in TagPup's bin for 30 days.", reply.get_json()["message"])
        self.assert_gone(self.clip_path, self.clip)
        self.assertEqual([(0,)], self.vl.rows("SELECT COUNT(*) FROM embeddings WHERE photo_id = ?", self.clip))
        self.assertEqual([(0,)], self.vl.rows("SELECT COUNT(*) FROM embedding_frames WHERE photo_id = ?", self.clip),
                         "no frame outlives the clip")
        self.assertEqual(0, self.posters(self.clip), "its poster went with it")
        self.assertTrue(os.path.exists(self.photo_path), "the photo beside it is left")

    def test_a_delete_that_says_for_good_of_a_clip_the_bin_keeps_keeps_it(self):
        # A page cannot make a delete permanent by saying so: only a file the bin would not keep is deleted for good.
        reply = self.post("photo/delete", {"path": self.clip_path, "for_good": True})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertFalse(reply.get_json()["for_good"])
        self.assertEqual(["jetty.mov"], list(self.kept()), "the clip itself is in TagPup's bin")

    def test_a_clip_that_cannot_be_looked_at_is_left_with_its_row_and_a_plain_sentence(self):
        real = os.lstat

        def lstat(path, *args, **kwargs):
            if paths.key(path) == paths.key(self.clip_path):
                raise OSError(53, "The network path was not found")
            return real(path, *args, **kwargs)

        with mock.patch.object(recycle_bin.os, "lstat", side_effect=lstat):
            reply = self.post("photo/delete", {"path": self.clip_path, "for_good": True})
        self.assertNotEqual(200, reply.status_code)
        error = reply.get_json()["error"]
        self.assertIn("Nothing was deleted", error)
        self.assertNotIn("Errno", error, "a sentence, not the raw error")
        self.assert_clip_untouched()
        self.assertFalse(recycle_bin.being_deleted(self.clip_path), "failed: released")


class AClipLargerThanTheBinKeeps(APhotoAndAClip):
    """The cap is between the photo and the clip: the photo is kept, the clip deleted for good only once confirmed."""

    def test_from_its_panel_it_is_deleted_only_once_confirmed_and_said_to_be_for_good(self):
        with self.between():
            reply = self.post("photo/delete", {"path": self.clip_path})
            self.assertEqual(400, reply.status_code, reply.get_json())
            self.assertEqual(["jetty.mov"], reply.get_json()["not_kept"], "the reply names it, for the page to ask")
            self.assertNotIn("for_good", reply.get_json(), "for_good is the success's flag alone: one key, one shape")
            self.assertIn("would be deleted for good", reply.get_json()["error"])
            self.assert_clip_untouched()
            reply = self.post("photo/delete", {"path": self.clip_path, "for_good": True})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertTrue(reply.get_json()["for_good"])
        self.assertIn("Deleted for good, as you confirmed", reply.get_json()["message"])
        self.assert_gone(self.clip_path, self.clip)
        self.assertEqual({}, self.kept(), "nothing of it is in the bin")

    def test_a_bulk_delete_names_it_and_deletes_it_for_good_only_when_confirmed_the_photo_kept(self):
        with self.between():
            asked, unconfirmed = self.delete_all(self.photo, self.clip)
            self.assertEqual({"count": 1, "names": ["jetty.mov"]}, asked["for_good"])
            self.assertEqual(409, unconfirmed.status_code, "a start that did not confirm is not what was asked")
            self.assert_kept_where_it_was(self.photo_path, self.photo)
            self.assert_clip_untouched()
            _asked, reply = self.delete_all(self.photo, self.clip, for_good=True)
        done = reply.get_json()
        self.assertEqual((2, 0, 1), (done["changed"], done["error_count"], done["for_good"]), done["errors"])
        self.assert_gone(self.clip_path, self.clip)
        self.assert_gone(self.photo_path, self.photo)
        self.assertEqual(["pier.jpg"], list(self.kept()), "the photo beside it is kept as always")

    def test_a_photo_grown_past_the_cap_since_the_question_is_not_deleted_for_good(self):
        # The index still has the photo's old size, so the start's question agrees with the first; the photo itself grew
        # past the cap. Only the clip was named and confirmed: the photo is refused, untouched.
        ids = [self.photo, self.clip]
        with self.between():
            asked = self.asked(*ids)
            self.assertEqual({"count": 1, "names": ["jetty.mov"]}, asked["for_good"])
            with open(self.photo_path, "ab") as grown:
                grown.write(b"\0" * os.path.getsize(self.clip_path))
            reply = self.post("library/bulk-edit", {"op": "delete", "selection": {"ids": ids},
                                                    "params": {"token": asked["token"], "for_good": True}})
        done = reply.get_json()
        self.assertEqual(200, reply.status_code, done)
        self.assertEqual((1, 1, 1), (done["changed"], done["error_count"], done["for_good"]), done["errors"])
        self.assertEqual(self.photo, done["errors"][0]["id"])
        self.assertIn("would be deleted for good", done["errors"][0]["why"])
        self.assert_gone(self.clip_path, self.clip)
        self.assert_kept_where_it_was(self.photo_path, self.photo)
        self.assertEqual({}, self.kept())


class AClipBeingDeleted(APhotoAndAClip):
    """A delete of the clip is under way -- its move into the bin is held -- and the player asks for a range of it, and of
    another clip, as a page does when either is opened (the asks are made from inside the held move: no thread)."""

    def setUp(self):
        super().setUp()
        self.other_path = os.path.join(self.folder, "slipway.mov")
        shutil.copyfile(self.clip_path, self.other_path)
        self.other = self.vl.photo("Harbour", "slipway.mov", at=self.other_path)
        self.during = {}

    def ranges(self):
        return {name: self.client.get("/library/api/video-file", query_string={"id": photo_id}, headers={"Range": "bytes=0-99"})
                for name, photo_id in (("clip", self.clip), ("other", self.other))}

    def moving(self, during, fail=None):
        """names.move, with `during()` called as the clip's move begins, and `fail` raised instead of the move."""
        def move(source, target):
            if paths.key(source) == paths.key(self.clip_path):
                during()
                if fail:
                    raise fail
            return MOVE(source, target)
        return mock.patch.object(recycle_bin.names, "move", side_effect=move)

    def assert_refused_alone(self):
        self.assertEqual({"clip", "other"}, set(self.during), "the player asked while the move was held")
        refused = self.during["clip"]
        self.assertEqual(409, refused.status_code, refused.data[:300])
        self.assertEqual("This video is being deleted.", refused.get_json()["error"])
        self.assertEqual(206, self.during["other"].status_code, "another clip plays as always")

    def asking(self):
        self.during = self.ranges()

    def test_a_clip_under_its_panel_delete_is_refused_alone_and_released_once_deleted(self):
        with self.moving(self.asking):
            reply = self.post("photo/delete", {"path": self.clip_path})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assert_refused_alone()
        self.assert_gone(self.clip_path, self.clip)
        self.assertFalse(recycle_bin.being_deleted(self.clip_path), "deleted: no longer under delete")
        self.assertEqual(404, self.ranges()["clip"].status_code, "asked again: its file is not there, not 'being deleted'")

    def test_a_clip_under_a_bulk_delete_is_refused_alone_and_plays_again_when_its_delete_fails(self):
        with self.moving(self.asking, fail=OSError(28, "There is not enough space on the disk")):
            _asked, reply = self.delete_all(self.photo, self.clip)
        done = reply.get_json()
        self.assert_refused_alone()
        self.assertEqual((1, 1), (done["changed"], done["error_count"]), done["errors"])
        self.assert_clip_untouched()
        self.assertFalse(recycle_bin.being_deleted(self.clip_path), "failed: released as well")
        after = self.ranges()
        self.assertEqual((206, 206), (after["clip"].status_code, after["other"].status_code), "the clip plays again")

    def test_a_clip_held_open_elsewhere_is_left_with_its_row_and_a_plain_sentence(self):
        held = PermissionError(32, "The process cannot access the file because it is being used by another process")
        with self.moving(self.asking, fail=held):
            reply = self.post("photo/delete", {"path": self.clip_path, "for_good": True})
        self.assertEqual(409, self.during["clip"].status_code, "the server's player refused it while its delete was under way")
        self.assertNotEqual(200, reply.status_code)
        self.assertIn("it is still where it was", reply.get_json()["error"])
        self.assert_clip_untouched()
        self.assertFalse(recycle_bin.being_deleted(self.clip_path), "failed: released")

    def test_a_range_already_streaming_when_the_delete_begins_sends_no_more_of_it(self):
        # Another page was playing the clip: its answer is under way when the delete begins, and reads no piece after.
        piece = 1024
        patcher = mock.patch.object(photo_service, "VIDEO_READ", piece)
        patcher.start()
        self.addCleanup(patcher.stop)
        streaming = self.client.get("/library/api/video-file", query_string={"id": self.clip}, headers={"Range": "bytes=0-"},
                                    buffered=False)
        self.assertEqual(206, streaming.status_code)
        self.assertGreater(os.path.getsize(self.clip_path), 4 * piece, "the clip is several pieces long")
        streamed = []
        with self.moving(lambda: streamed.append(b"".join(streaming.response))):
            reply = self.post("photo/delete", {"path": self.clip_path})
        streaming.close()
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertEqual(1, len(streamed))
        self.assertLessEqual(len(streamed[0]), piece, "at most the piece read before the delete began: none after it")
        self.assert_gone(self.clip_path, self.clip)


if __name__ == "__main__":
    unittest.main()
