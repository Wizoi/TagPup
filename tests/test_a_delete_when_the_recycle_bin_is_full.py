"""A delete when TagPup's bin is full (owner, 2026-11-12; Q5, "including the fallback if out of space"): the kept folder
of the photo's root, with the photo, would pass deleted.cap_percent of its disk. The page asks "TagPup's bin is full:
delete permanently instead?" rather than refusing; OK deletes those files for good, Cancel (no resend) deletes nothing,
and the bin stays the default while it has room: a bulk Delete keeps what it still has room for and deletes only the
rest for good, the very split its question told. One confirm path for the panel and the bulk Delete (recycle_bin.NotKept,
`for_good`). A start weighs the bin as it is then, never as its question found it: the cap raised in the library's
settings since, the files it would delete for good are not the ones the owner was warned of, and it is refused.

The bin is the real one, in the test's home (the library rooted at its Pictures folder); only the disk's size is the
test's (shutil.disk_usage stood in for), so the cap is a few photos. Photos are real small files and rows as the indexer
records them. Fictional names only.

Lifted from the Windows Recycle Bin's version (this PC's Bin full for a share's copies, its size asked of Windows once):
the Windows Bin is gone (docs/plans/linux-install.md, unit B2), and its full case is the kept folder's cap.
"""
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import recycle_bin, shares  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402


class BinFull(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.library = self.vl.library
        os.makedirs(self.vl.pictures, exist_ok=True)
        rooted = library_settings.change(self.library, {library_settings.ROOTS: self.vl.pictures})
        self.assertTrue(rooted.ok, rooted.message())
        self.kept = os.path.join(self.vl.pictures, paths.DELETED_FOLDER)
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)
        self.harbour = [self.vl.photo("2024 Harbour", "pier%d.jpg" % n, taken="2024:03:0%d 10:00:00" % (n + 1), real=True,
                                      size=(16, 16)) for n in range(2)]
        self.size = max(os.path.getsize(self.vl.path_of(each)) for each in self.harbour)

    def disk(self, photos):
        """The disk stood in for: one whose cap (deleted.cap_percent, 5%) holds `photos` of the largest photo's size."""
        total = int(photos * self.size) * 20
        return mock.patch.object(recycle_bin.shutil, "disk_usage",
                                 side_effect=lambda path: shutil._ntuple_diskusage(total, 0, total))

    def kept_names(self):
        return sorted(name for _folder, _dirs, files in os.walk(self.kept) for name in files)

    def held(self, ids):
        found = {row[0] for row in self.vl.rows("SELECT id FROM photos")}
        return [photo_id for photo_id in ids if photo_id in found]

    def delete_one(self, path, for_good=False):
        body = {"path": path, "for_good": True} if for_good else {"path": path}
        return self.client.post("/library/api/photo/delete", json=body)

    def check(self, ids):
        reply = self.client.post("/library/api/library/selection/delete-check", json={"selection": {"ids": ids}})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def start(self, params, ids):
        return self.client.post("/library/api/library/bulk-edit", json={"op": "delete", "selection": {"ids": ids},
                                                                         "params": params})

    def test_the_panels_delete_asks_and_only_ok_deletes_it_for_good(self):
        first, path = (self.vl.path_of(each) for each in self.harbour)
        with self.disk(1.5):
            kept = self.delete_one(first)
            self.assertEqual(200, kept.status_code, kept.get_json())
            self.assertEqual("Kept in TagPup's bin for 30 days.", kept.get_json()["message"])
            reply = self.delete_one(path)
            self.assertEqual(400, reply.status_code, reply.get_json())
            body = reply.get_json()
            self.assertEqual(([os.path.basename(path)], 1), (body.get("not_kept"), body.get("bin_full")))
            self.assertIn("would pass 5% of the disk", body["error"])
            self.assertTrue(os.path.exists(path), "asked, not deleted: Cancel (no resend) leaves it")
            self.assertEqual(self.harbour[1:], self.held(self.harbour))
            done = self.delete_one(path, for_good=True)
        self.assertEqual(200, done.status_code, done.get_json())
        said = done.get_json()
        self.assertTrue(said["for_good"])
        self.assertIn("Deleted for good, as you confirmed", said["message"])
        self.assertIn("would pass 5% of the disk", said["message"])
        self.assertFalse(os.path.exists(path))
        self.assertEqual([os.path.basename(first)], self.kept_names(), "what was kept stays; nothing else kept")
        self.assertEqual([], self.held(self.harbour))

    def test_a_bulk_delete_keeps_what_the_bin_still_keeps_and_deletes_the_rest_for_good_once_confirmed(self):
        files = [self.vl.path_of(each) for each in self.harbour]
        with self.disk(1.5):
            asked = self.check(self.harbour)
            # What the start will do, told before it: the first is kept, the second deleted for good.
            self.assertEqual((1, 1, 30), (asked["for_good"]["count"], asked["bin_full"], asked["keep_days"]))
            self.assertEqual([os.path.basename(files[1])], asked["for_good"]["names"])
            refused = self.start({"token": asked["token"]}, self.harbour)
            self.assertEqual(409, refused.status_code, "a start that did not confirm is refused, nothing begun")
            self.assertEqual(self.harbour, self.held(self.harbour))
            done = self.start({"token": asked["token"], "for_good": True}, self.harbour).get_json()
        self.assertEqual((2, 1, 0), (done["changed"], done["for_good"], done["error_count"]), done)
        self.assertEqual([os.path.basename(files[0])], self.kept_names(),
                         "the bin keeps what it has room for: for_good is leave, never force")
        self.assertEqual([], self.held(self.harbour))
        self.assertFalse([each for each in files if os.path.exists(each)])

    def test_the_bulk_question_tells_the_split_its_start_makes_when_the_bin_has_room_for_some(self):
        # The reviewer's case scaled down: a bin with room for about 2,800 of 3,000 photos. Here five, the bin with room for
        # three and a half: the question says three are kept and two deleted for good, and the start does exactly that.
        ids = [self.vl.photo("2024 Lake", "shore%d.jpg" % n, taken="2024:05:0%d 10:00:00" % (n + 1), real=True, size=(16, 16))
               for n in range(5)]
        files = [self.vl.path_of(each) for each in ids]
        self.size = max(os.path.getsize(each) for each in files)
        with self.disk(3.5):
            asked = self.check(ids)
            self.assertEqual((5, 2, 2), (asked["total"], asked["for_good"]["count"], asked["bin_full"]), asked)
            self.assertEqual(sorted(os.path.basename(each) for each in files[3:]), asked["for_good"]["names"],
                             "the last two, in the order the start deletes them")
            done = self.start({"token": asked["token"], "for_good": True}, ids).get_json()
        self.assertEqual((5, 2, 0), (done["changed"], done["for_good"], done["error_count"]), done)
        self.assertEqual(sorted(os.path.basename(each) for each in files[:3]), self.kept_names())
        self.assertEqual([], self.held(ids))

    def test_a_cap_raised_in_settings_after_the_panel_said_full_takes_the_next_delete(self):
        # Delete -> "TagPup's bin is full" -> Cancel -> the owner raises deleted.cap_percent -> Delete again: the cap is
        # asked again, and the photo is kept.
        first, path = (self.vl.path_of(each) for each in self.harbour)
        with self.disk(1.5):
            self.assertEqual(200, self.delete_one(first).status_code)
            self.assertEqual(1, self.delete_one(path).get_json().get("bin_full"))
            raised = library_settings.change(self.library, {"deleted.cap_percent": "10"})
            self.assertTrue(raised.ok, raised.message())
            reply = self.delete_one(path)
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertFalse(reply.get_json()["for_good"], "kept: not 'full' under the raised cap")
        self.assertEqual(sorted(os.path.basename(each) for each in (first, path)), self.kept_names())

    def test_a_bulk_start_weighs_the_bin_as_it_is_now_not_as_its_question_found_it(self):
        files = [self.vl.path_of(each) for each in self.harbour]
        with self.disk(0.5):
            asked = self.check(self.harbour)
            self.assertEqual((2, 0), (asked["for_good"]["count"], asked["bin_full"]), "larger than the cap, each")
            # The owner raises the cap and only then presses OK: the start sees the bin as it is now, and deletes nothing
            # for good it was not told of.
            raised = library_settings.change(self.library, {"deleted.cap_percent": "20"})
            self.assertTrue(raised.ok, raised.message())
            refused = self.start({"token": asked["token"], "for_good": True}, self.harbour)
            self.assertEqual(409, refused.status_code, refused.get_json())
            self.assertIn("TagPup's bin", refused.get_json()["error"])
            self.assertTrue(all(os.path.exists(each) for each in files), "nothing deleted for good under a raised cap")
            again = self.check(self.harbour)
            self.assertEqual((0, 0), (again["for_good"]["count"], again["bin_full"]))
            done = self.start({"token": again["token"]}, self.harbour).get_json()
        self.assertEqual((2, 0, 0), (done["changed"], done["for_good"], done["error_count"]), done)
        self.assertEqual(sorted(os.path.basename(each) for each in files), self.kept_names())

    def test_the_bulk_question_of_a_root_whose_disk_does_not_answer_leaves_it_out_in_its_time(self):
        # A library rooted on a share that stopped answering: the question asks the root's disk bounded (shares.bounded,
        # the listing's wait), never for the system's own timeout, and leaves out a folder whose disk did not answer: it
        # tells of no file deleted for good it cannot weigh (the delete of each asks again).
        real, looked = shares.bounded, []

        def away_at_the_root(location, call, seconds, *args, **kwargs):
            if paths.key(location) == paths.key(self.vl.pictures):
                looked.append(seconds)
                return "away", None
            return real(location, call, seconds, *args, **kwargs)

        with self.disk(0.5), mock.patch.object(shares, "bounded", side_effect=away_at_the_root):
            asked = self.check(self.harbour)
        self.assertEqual([shares.LISTING_WAIT], looked, "the root's disk asked once, bounded")
        self.assertEqual((0, 0), (asked["for_good"]["count"], asked["bin_full"]))


if __name__ == "__main__":
    unittest.main()
