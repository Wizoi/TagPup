"""Delete of a library view's selection (#674): a bulk edit of op `delete` (POST /api/library/bulk-edit, tagpup.services.bulk_edit) that
deletes each photo as the folder view's Delete does (tagpup.services.photos.delete_in_chunks: the whole selection one change of the
journal; stopped part way: test_a_bulk_delete_stopped_part_way), and the question's answer before it -- how many,
and how many TagPup's bin would not keep (POST /api/library/selection/delete-check, tagpup.services.selection.where_deleted).

TagPup's bin is the real one, in the test's home: the library is rooted at its Pictures folder, so each photo is renamed into
<Pictures>/.tagpup-deleted; `sent` is each file handed to recycle_bin.delete_file, watched, never stood in for. Photos are real
small files and rows as the indexer records them. Fictional names only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
import files_table  # noqa: E402
from view_library import ViewLibrary  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import names, recycle_bin  # noqa: E402
from tagpup.services import batches  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402

#: The one delete of a file, watched by each test (Delete.recycle), before any test watches it.
DELETE_FILE = recycle_bin.delete_file

REMOTE = {"REMOTE_ADDR": "10.0.0.7"}
ALL = {"source": {"kind": "all"}}


class Delete(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.library = self.vl.library
        self.files = files_table.standing_in(self)
        self.sent = []
        self.gate = None
        self.root(self.vl.pictures)
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)
        watch = mock.patch.object(recycle_bin, "delete_file", side_effect=self.recycle)
        watch.start()
        self.addCleanup(watch.stop)
        self.vl.tree("Trips/Coast")
        self.coast = [self.vl.photo("2024 Coast", "c%02d.jpg" % n, taken="2024:06:%02d 10:00:00" % (n + 1), real=True, size=(16, 16))
                      for n in range(30)]
        self.lakes = [self.vl.photo("2023 Lakes", "l%02d.jpg" % n, taken="2023:01:%02d 10:00:00" % (n + 1), real=True, size=(16, 16))
                      for n in range(5)]

    def root(self, folder):
        """The library's one root folder, as the owner sets it (Admin > Library)."""
        os.makedirs(folder, exist_ok=True)
        rooted = library_settings.change(self.library, {library_settings.ROOTS: folder})
        self.assertTrue(rooted.ok, rooted.message())

    def recycle(self, path, for_good=False, keeping=None):
        if self.gate is not None:
            self.gate()
        self.sent.append(path)
        return DELETE_FILE(path, for_good=for_good, keeping=keeping)

    def kept(self):
        """The files TagPup's bin keeps, by name, in the kept folder of whichever root the test set."""
        return sorted(name for folder, _dirs, files in os.walk(self.vl.pictures) for name in files
                      if paths.DELETED_FOLDER in folder.split(os.sep))

    def folder(self, name):
        return paths.stored(os.path.join(self.vl.pictures, name))

    def start(self, selection_body, params=None, expect=200):
        """Delete as the page does: asked first (delete-check), then sent with the answer's token; the reply is the edit's, when it is
        done. `params`: sent as they are."""
        if params is None:
            params = {"token": self.check(selection_body)["token"]}
        reply = self.client.post("/library/api/library/bulk-edit", json={"op": "delete", "selection": selection_body,
                                                                        "params": params})
        self.assertEqual(expect, reply.status_code, reply.get_json())
        return reply.get_json()

    def check(self, selection_body, expect=200, **kwargs):
        reply = self.client.post("/library/api/library/selection/delete-check", json={"selection": selection_body}, **kwargs)
        self.assertEqual(expect, reply.status_code, reply.get_json())
        return reply.get_json()

    def held(self, ids):
        found = {row[0] for row in self.vl.rows("SELECT id FROM photos")}
        return [photo_id for photo_id in ids if photo_id in found]


class Deleting(Delete):
    def test_a_selection_across_folders_goes_to_the_bin_and_its_rows_go_with_the_files(self):
        chosen = self.coast[:3] + self.lakes[:2]
        paths_of = [self.vl.path_of(photo_id) for photo_id in chosen]
        done = self.start({"ids": chosen})
        self.assertEqual((5, 5, 0, 0), (done["total"], done["changed"], done["skipped_missing"], done["error_count"]))
        self.assertEqual([], self.held(chosen), "the rows went with the files")
        self.assertFalse([path for path in paths_of if os.path.exists(path)])
        self.assertEqual(sorted(paths.key(path) for path in paths_of), sorted(paths.key(path) for path in self.sent))
        self.assertEqual(sorted(os.path.basename(path) for path in paths_of), self.kept(), "each kept in TagPup's bin")
        self.assertEqual(self.coast[3:], self.held(self.coast[3:]), "nothing else is touched")
        self.assertEqual([], self.vl.rows("SELECT id FROM changes WHERE operation LIKE 'bulk delete%'"),
                         "as the folder view's Delete: no journal change")

    def test_the_whole_library_less_the_excluded_leaves_exactly_the_excluded(self):
        kept = [self.coast[0], self.lakes[4]]
        done = self.start({"source": {"kind": "all"}, "excluded": kept})
        self.assertEqual(33, done["changed"])
        self.assertEqual(kept, self.held(self.coast + self.lakes))

    def test_a_file_gone_already_is_counted_missing_and_its_row_stays_for_sync_to_report(self):
        os.remove(self.vl.path_of(self.coast[1]))
        done = self.start({"ids": self.coast[:3]})
        self.assertEqual((2, 1, 0), (done["changed"], done["skipped_missing"], done["error_count"]))
        self.assertEqual([self.coast[1]], self.held(self.coast[:3]))

    def test_a_folder_under_no_root_is_asked_and_deleted_for_good_only_once_confirmed(self):
        self.root(self.folder("2024 Coast"))
        lakes = [self.vl.path_of(photo_id) for photo_id in self.lakes]
        asked = self.check({"ids": self.coast[:2] + self.lakes})
        self.assertEqual((7, 5, 0), (asked["total"], asked["for_good"]["count"], asked["bin_full"]))
        self.assertEqual(sorted(os.path.basename(path) for path in lakes), asked["for_good"]["names"])
        refused = self.start({"ids": self.coast[:2] + self.lakes}, {"token": asked["token"]}, expect=409)
        self.assertIn("error", refused)
        self.assertEqual(self.lakes, self.held(self.lakes), "a start that did not confirm deletes nothing")
        done = self.start({"ids": self.coast[:2] + self.lakes}, {"token": asked["token"], "for_good": True})
        self.assertEqual((7, 5, 0), (done["changed"], done["for_good"], done["error_count"]))
        self.assertEqual([], self.held(self.coast[:2] + self.lakes))
        self.assertFalse([path for path in lakes if os.path.exists(path)])
        self.assertEqual(["c00.jpg", "c01.jpg"], self.kept(), "only the rooted folder's photos are kept")

    def test_a_folder_put_under_no_root_after_the_question_is_never_deleted_for_good_unasked(self):
        asked = self.check({"ids": self.coast[:2] + self.lakes[:1]})
        self.assertEqual(0, asked["for_good"]["count"])
        self.root(self.folder("2024 Coast"))         # the owner narrows the roots while the question is open
        done = self.start({"ids": self.coast[:2] + self.lakes[:1]}, {"token": asked["token"]})
        self.assertEqual((2, 1, 0), (done["changed"], done["error_count"], done["for_good"]))
        self.assertIn("would be deleted for good, not kept in TagPup's bin", done["errors"][0]["why"])
        self.assertEqual(self.lakes[:1], self.held(self.lakes[:1]), "its row and file kept, untouched")
        self.assertTrue(os.path.exists(self.vl.path_of(self.lakes[0])))

    def test_a_move_the_share_refuses_keeps_the_photo_and_its_row_and_the_rest_go_on(self):
        refused = paths.key(self.vl.path_of(self.coast[1]))
        real_move = names.move

        def move(source, target):
            if paths.key(source) == refused:
                raise OSError(13, "the share refused it")
            return real_move(source, target)
        with mock.patch.object(names, "move", side_effect=move):
            done = self.start({"ids": self.coast[:3]})
        self.assertEqual((2, 1), (done["changed"], done["error_count"]))
        self.assertIn("still where it was", done["errors"][0]["why"])
        self.assertEqual([self.coast[1]], self.held(self.coast[:3]))
        self.assertTrue(os.path.exists(self.vl.path_of(self.coast[1])))
        self.assertEqual(["c00.jpg", "c02.jpg"], self.kept())

    def test_a_photo_that_joins_the_selection_after_the_question_refuses_the_delete_691(self):
        asked = self.check(ALL)
        self.assertEqual(35, asked["total"])
        fresh = self.vl.photo("2025 New", "fresh.jpg", taken="2025:01:01 10:00:00", real=True, size=(16, 16))
        refused = self.start(ALL, {"token": asked["token"]}, expect=409)
        self.assertIn("changed since you were asked", refused["error"])
        self.assertEqual([], self.sent, "nothing deleted")
        self.assertEqual(0, batches.running_here(), "nothing begun")
        self.assertTrue(os.path.exists(self.vl.path_of(fresh)))
        # Asked again, the question names 36 and the delete deletes exactly those.
        done = self.start(ALL)
        self.assertEqual((36, 36), (done["total"], done["changed"]))

    def test_a_photo_that_leaves_the_selection_refuses_too_and_one_outside_it_does_not(self):
        asked = self.check({"source": {"kind": "year", "value": "2024"}})
        self.vl.photo("2023 Lakes", "late.jpg", taken="2023:05:01 10:00:00", real=True, size=(16, 16))   # not in 2024
        done = self.start({"source": {"kind": "year", "value": "2024"}}, {"token": asked["token"]})
        self.assertEqual(30, done["changed"])
        asked = self.check({"ids": self.lakes})
        os.remove(self.vl.path_of(self.lakes[0]))
        self.vl.conn.execute("DELETE FROM photos WHERE id = ?", (self.lakes[0],))
        self.vl.conn.commit()
        self.start({"ids": self.lakes}, {"token": asked["token"]}, expect=409)

    def test_a_delete_with_no_token_is_refused_and_starts_nothing(self):
        for params in ({}, {"permanent": True}, {"token": 5}, {"token": ""}):
            with self.subTest(params=params):
                self.start({"ids": self.coast[:1]}, params, expect=400)
        self.assertEqual([], self.sent)

    def test_what_a_delete_asks_for_is_checked_up_front(self):
        token = self.check({"ids": self.coast[:1]})["token"]
        for params in ({"token": [token]}, {}, []):
            with self.subTest(params=params):
                self.assertIn("error", self.start({"ids": self.coast[:1]}, params, expect=400))
        self.assertEqual(self.coast[:1], self.held(self.coast[:1]))
        with mock.patch.object(batches, "MAX_BATCH", 10):
            refused = self.start(ALL, {"token": "0" * 64}, expect=400)
        self.assertIn("Select up to 10 photos at a time", refused["error"])
        self.assertEqual([], self.sent)

    def test_while_a_delete_is_written_another_edit_waits_its_turn_and_then_runs(self):
        reached, release = threading.Event(), threading.Event()

        def gate():
            reached.set()
            release.wait(30)
        self.gate = gate
        self.addCleanup(release.set)
        token = self.check({"ids": self.coast[:2]})["token"]
        first = []
        thread = threading.Thread(target=lambda: first.append(self.app.test_client().post("/library/api/library/bulk-edit", json={
            "op": "delete", "selection": {"ids": self.coast[:2]}, "params": {"token": token}}).status_code))
        thread.start()
        self.assertTrue(reached.wait(30))
        other, second = self.check({"ids": self.lakes})["token"], []
        waiting = threading.Thread(target=lambda: second.append(self.app.test_client().post("/library/api/library/bulk-edit", json={
            "op": "delete", "selection": {"ids": self.lakes}, "params": {"token": other}}).status_code))
        waiting.start()
        wait_until(lambda: batches.running_here() >= 2, 30, what="the second delete to queue behind the first")
        self.assertEqual(["running", "queued"], [each["state"] for each in batches.listing(self.library)])
        self.assertEqual(self.lakes, self.held(self.lakes), "the waiting delete has deleted nothing")
        release.set()
        thread.join(60)
        waiting.join(60)
        self.assertEqual(([200], [200]), (first, second))
        self.assertEqual([], self.held(self.coast[:2]))
        self.assertEqual(0, batches.running_here())

    def test_the_edit_is_one_request_with_no_run_to_poll(self):
        self.start({"ids": self.coast[:2]})
        self.assertEqual([], self.vl.rows("SELECT id FROM job_runs"))


class Asking(Delete):
    def test_how_many_and_how_many_for_good_by_folder(self):
        found = self.check({"ids": self.coast[:3] + self.lakes})
        token = found.pop("token")
        self.assertEqual(64, len(token))
        self.assertEqual({"total": 8, "folders": 2, "bin_full": 0, "for_good": {"count": 0, "names": []}, "keep_days": 30,
                          "missing": 0}, found)
        self.assertEqual(token, self.check({"ids": list(reversed(self.coast[:3] + self.lakes))})["token"],
                         "the token is of the photos, not of the order they were named in")
        found = self.check({"source": {"kind": "all"}, "excluded": self.lakes})
        self.assertEqual((30, 1, 0), (found["total"], found["folders"], found["for_good"]["count"]))
        self.assertEqual([], self.sent, "asking deletes nothing")

    def test_the_bin_is_asked_once_a_folder_and_its_disk_once_never_once_a_photo(self):
        # A Select all of the largest library is about 2,600 folders: each is placed once, and the one disk they share is
        # asked its size once.
        with mock.patch.object(recycle_bin, "deleted_places", wraps=recycle_bin.deleted_places) as placed, \
                mock.patch.object(recycle_bin.shutil, "disk_usage", wraps=recycle_bin.shutil.disk_usage) as disk:
            self.assertEqual(35, self.check(ALL)["total"])
        (_keeping, folders), _kw = placed.call_args
        self.assertEqual(sorted([paths.key(self.folder("2023 Lakes")), paths.key(self.folder("2024 Coast"))]),
                         sorted(paths.key(path) for path in folders))
        self.assertEqual(1, disk.call_count, "once for the one top both folders are kept at")

    def test_over_the_bulk_cap_this_pc_only_and_nonsense(self):
        with mock.patch.object(batches, "MAX_BATCH", 10):
            self.assertIn("Select up to 10 photos at a time", self.check(ALL, expect=400)["error"])
        self.check({"ids": self.coast[:1]}, expect=403, environ_overrides=REMOTE)
        for body in (None, {"ids": "x"}, {"source": {"kind": "nope"}}):
            with self.subTest(body=body):
                self.check(body, expect=400)


if __name__ == "__main__":
    unittest.main()
