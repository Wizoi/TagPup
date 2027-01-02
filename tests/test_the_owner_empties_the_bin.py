"""The owner sees what TagPup's bin keeps and empties it from the Settings page, one file or all, each for good
(scenario F28; docs/plans/linux-install.md, "See and empty"; owner, Q5see: "You see what's in it and empty it from
TagPup").

After a large cleanup the owner opens the Settings page of a library on a Linux server: the bin lists each file it
keeps by its root, its day, its path below the day and its size, with the day the daily job removes it, never a
picture. They empty one file, then all, each after its confirm; a second admin tab empties it at the same time. What
an Empty removed is a run of its own in the library's job runs (`bin emptied`), counting what went, never what was
tried. An Empty killed part-way leaves each file kept or gone, and the next listing says which. Two Empties at once are
one after the other: nothing removed twice, and the second, held to the listing its tab was shown, removes nothing. A
delete kept since the listing is never removed by an Empty of that listing. A root that does not answer is said, its
files neither listed nor taken as gone. Nothing a page spells is a path: a `..` or a link in the bin is never removed
through. This runs on any machine, a junction standing for a link, as a symlink needs a right this PC's user lacks.

Fails on the old code: there was no listing of the bin (recycle_bin.deleted_files), no Empty
(photos.empty_deleted), and no route for either.
"""
import datetime
import os
import sys
import threading
import time
import types
import unittest
from unittest import mock

import _winapi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import field_values, recycle_bin, shares  # noqa: E402
from tagpup.services import file_changes, job_runs  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db  # noqa: E402

DAY = 24 * 3600
#: A moment well inside a UTC day, so the deletes and the listing agree on the day.
NOW = datetime.datetime(2027, 3, 10, 12, 0, tzinfo=datetime.timezone.utc).timestamp()


class Crash(BaseException):
    """The process stopping part-way: not an Exception, so nothing catches it."""


class TheOwnerEmptiesTheBin(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.library = self.vl.library
        self.root = self.vl.pictures
        os.makedirs(self.root)
        result = library_settings.change(self.library, {library_settings.ROOTS: self.root})
        self.assertTrue(result.ok, result.message())
        self.kept = os.path.join(self.root, paths.DELETED_FOLDER)
        self.day = time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(NOW))
        clock = types.SimpleNamespace(time=lambda: NOW, gmtime=time.gmtime, strftime=time.strftime,
                                      monotonic=time.monotonic)
        patcher = mock.patch.object(recycle_bin, "time", clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)

    def deleted(self, *names, folder="2026 Harbour"):
        """Delete each photo of `names` in `folder` as the grid does: kept in the bin by the one writer of it."""
        for name in names:
            photo_id = self.vl.photo(folder, name, taken="2024:02:01 10:00:00", real=True, size=(16, 16))
            result = photo_actions.delete(self.library, self.vl.path_of(photo_id), field_values.opened())
            self.assertTrue(result.ok and not result.details["for_good"], result.message())

    def listed(self):
        reply = self.client.get("/library/api/deleted")
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def empty(self, **body):
        return self.client.post("/library/api/deleted/empty", json=body)

    def kept_files(self):
        found = []
        for folder, _dirs, files in os.walk(self.kept):
            found += [os.path.relpath(os.path.join(folder, name), self.kept).replace(os.sep, "/") for name in files]
        return sorted(found)

    def emptied_runs(self):
        return [(run.outcome, run.changed["changed"]) for run in job_runs.runs(self.library, job=job_runs.EMPTIED)]

    # ---- what it holds ------------------------------------------------------------------------------------------------

    def test_the_bin_lists_each_file_by_its_root_folder_day_path_size_and_the_day_it_goes(self):
        self.deleted("IMG_0001.jpg", "IMG_0002.jpg")
        listing = self.listed()
        self.assertEqual((2, [], False), (listing["count"], listing["away"], listing["cut"]))
        goes = time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(NOW + 31 * DAY))
        self.assertEqual([("", self.day, "2026 Harbour/IMG_0001.jpg", goes), ("", self.day, "2026 Harbour/IMG_0002.jpg", goes)],
                         [(f["top"], f["day"], f["path"], f["goes"]) for f in listing["files"]])
        self.assertEqual(sum(f["size"] for f in listing["files"]), listing["bytes"])
        self.assertEqual({"root", "top", "day", "path", "size", "goes"}, set(listing["files"][0]),
                         "never the file's own place on the server, never a picture")
        self.assertEqual({self.root}, {f["root"] for f in listing["files"]},
                         "the root folder as the library's settings give it, which the admin reads there too")

    # ---- empty one, empty all ---------------------------------------------------------------------------------------

    def test_empty_one_removes_that_file_alone_and_its_run_counts_it(self):
        self.deleted("IMG_0001.jpg", "IMG_0002.jpg")
        first = self.listed()["files"][0]
        reply = self.empty(item={key: first[key] for key in ("root", "top", "day", "path", "size")})
        body = reply.get_json()
        self.assertEqual(200, reply.status_code, body)
        self.assertEqual((1, first["size"], 0), (body["removed"], body["removed_bytes"], body["left"]))
        self.assertEqual("Removed 1 file for good.", body["message"])
        self.assertEqual(["%s/2026 Harbour/IMG_0002.jpg" % self.day], self.kept_files())
        self.assertEqual(["2026 Harbour/IMG_0002.jpg"], [f["path"] for f in body["files"]], "listed again")
        self.assertEqual([("done", 1)], self.emptied_runs())
        [run] = job_runs.runs(self.library, job=job_runs.EMPTIED)
        self.assertEqual("emptied 1 of 1 file(s) of TagPup's bin, for good", run.note, "its counts, never who")
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            who = conn.execute("SELECT actor FROM job_runs WHERE id = ?", (run.id,)).fetchone()[0]
        finally:
            conn.close()
        self.assertIsNone(who, "who emptied it is the run's actor alone: this PC's door is none")

    def test_a_remove_of_one_file_walks_only_its_own_day_while_every_file_change_waits(self):
        # A bin of many days on a share: removing one file holds the lock of photo file changes for its day alone.
        with mock.patch.object(recycle_bin.time, "time", lambda: NOW - 2 * DAY):
            self.deleted("IMG_0001.jpg")
        self.deleted("IMG_0002.jpg")
        older = next(f for f in self.listed()["files"] if f["day"] != self.day)
        listed, looked = shares.listing, []

        def looking(folder):
            looked.append(os.path.relpath(folder, self.kept))
            return listed(folder)

        with mock.patch.object(shares, "listing", looking):
            result = photo_actions.empty_deleted(self.library, tuple(older[key] for key in ("root", "top", "day", "path",
                                                                                           "size")))
        self.assertEqual((1, 1), (result.attempted, result.changed), result.message())
        self.assertEqual([], [folder for folder in looked if folder.startswith(self.day)], "the other day never walked")
        self.assertEqual(["%s/2026 Harbour/IMG_0002.jpg" % self.day], self.kept_files())

    def test_empty_all_removes_every_file_and_the_folders_they_leave(self):
        self.deleted("IMG_0001.jpg", "IMG_0002.jpg")
        self.deleted("IMG_0003.jpg", folder="2026 Harbour/Boats")
        listing = self.listed()
        reply = self.empty(all=True, seen=listing["seen"])
        body = reply.get_json()
        self.assertEqual(200, reply.status_code, body)
        self.assertEqual((3, listing["bytes"], 0, 0), (body["removed"], body["removed_bytes"], body["left"], body["count"]))
        self.assertEqual([], self.kept_files())
        self.assertFalse(os.path.lexists(os.path.join(self.kept, self.day)), "the day's folder goes with its files")
        self.assertEqual([("done", 3)], self.emptied_runs())
        # Then the owner changes the days to 14: the bin is still there to keep the next delete.
        self.assertTrue(library_settings.change(self.library, {"deleted.keep_days": 14}).ok)
        self.deleted("IMG_0004.jpg")
        goes = time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(NOW + 15 * DAY))
        self.assertEqual([goes], [f["goes"] for f in self.listed()["files"]])

    def test_the_day_a_file_goes_is_the_day_the_expiry_removes_it_after_an_empty_of_one(self):
        # Two photos deleted 40 days ago from two folders; the owner removes one for good, which takes its emptied
        # folder out of the day's folder and so moves that folder's own time on. The other file's "goes" is then the
        # day the daily job removes it: not before that day, and by its end.
        then = time.time() - 40 * DAY                          # the real clock: an Empty's removal is stamped by it
        with mock.patch.object(recycle_bin.time, "time", lambda: then):
            self.deleted("IMG_0001.jpg", folder="2026 Harbour/Alpha")
            self.deleted("IMG_0002.jpg", folder="2026 Harbour/Beta")
        first = next(f for f in self.listed()["files"] if f["path"].endswith("IMG_0001.jpg"))
        reply = self.empty(item={key: first[key] for key in ("root", "top", "day", "path", "size")})
        self.assertEqual((200, 1), (reply.status_code, reply.get_json()["removed"]), reply.get_json())
        [left] = reply.get_json()["files"]
        goes = datetime.datetime.strptime(left["goes"], recycle_bin.DAY_FORMAT).replace(
            tzinfo=datetime.timezone.utc).timestamp()
        keeping = photo_actions.keeping_of(self.library)
        with file_changes.exclusively():
            self.assertEqual(0, recycle_bin.expire(keeping, goes - 1).files, "kept until the day it goes")
            self.assertEqual(1, recycle_bin.expire(keeping, goes + DAY - 1).files, "removed by that day's end")
        self.assertEqual([], self.kept_files())

    # ---- killed part-way -------------------------------------------------------------------------------------------

    def test_an_empty_killed_part_way_leaves_each_file_kept_or_gone_and_the_next_listing_says_which(self):
        self.deleted("IMG_0001.jpg", "IMG_0002.jpg", "IMG_0003.jpg")
        listing = self.listed()
        unlink, done = recycle_bin._unlink, []

        def stops_after_one(path):
            if done:
                raise Crash(path)
            unlink(path)
            done.append(path)

        with mock.patch.object(recycle_bin, "_unlink", stops_after_one), self.assertRaises(Crash):
            photo_actions.empty_deleted(self.library, seen=listing["seen"])
        after = self.listed()
        self.assertEqual(2, after["count"], "one gone, two kept")
        self.assertEqual(sorted(self.kept_files()), sorted("%s/%s" % (f["day"], f["path"]) for f in after["files"]))
        reply = self.empty(all=True, seen=after["seen"])
        self.assertEqual((200, 2), (reply.status_code, reply.get_json()["removed"]))
        self.assertEqual([], self.kept_files())

    def test_an_empty_whose_disk_stops_answering_part_way_says_what_it_removed(self):
        # The share drops during an Empty of a day holding two folders: the one folder emptied before it stopped is
        # said, counted in its run and taken off the kept folder's sum; the other is still kept. So is an expiry's.
        self.deleted("IMG_0001.jpg", folder="2026 Harbour/A")
        self.deleted("IMG_0001.jpg", folder="2026 Harbour/B")
        listing, listed, remove, looked = self.listed(), shares.listing, recycle_bin.remove_deleted, []

        def stops_at_the_second(folder):
            if looked and os.path.basename(folder) in ("A", "B"):     # removing: the second folder does not answer
                looked.append(folder)
                if len(looked) == 3:
                    return shares.UNANSWERED
            return listed(folder)

        def removing(files):
            looked.append("removing")
            return remove(files)

        with mock.patch.object(shares, "listing", stops_at_the_second), \
                mock.patch.object(recycle_bin, "remove_deleted", removing):
            result = photo_actions.empty_deleted(self.library, seen=listing["seen"])
        self.assertEqual((2, 1, 1), (result.attempted, result.changed, result.details["left"]), result.message())
        self.assertEqual(listing["files"][0]["size"], result.details["bytes"])
        self.assertEqual(1, len(self.kept_files()), "one gone, one kept")
        self.assertEqual([("done", 1)], self.emptied_runs(), "the run counts what went, never what was tried")
        device = os.stat(self.kept).st_dev
        self.assertEqual(sum(f["size"] for f in self.listed()["files"]), recycle_bin.deleted_bytes(self.kept, device),
                         "the kept folder's sum is taken down by what went")

        self.deleted("IMG_0002.jpg", folder="2026 Harbour/A")      # the expiry, stopped the same way, says so too
        looked[:] = ["removing"]
        keeping = photo_actions.keeping_of(self.library)
        later = NOW + 40 * DAY
        os.utime(os.path.join(self.kept, self.day), (NOW, NOW))
        with mock.patch.object(shares, "listing", stops_at_the_second), file_changes.exclusively():
            expired = recycle_bin.expire(keeping, later)
        self.assertEqual((0, 1, 0, 1), (expired.days, expired.files, expired.left, expired.away), expired)
        self.assertEqual(1, len(self.kept_files()))

    # ---- two at once -----------------------------------------------------------------------------------------------

    def test_two_empty_alls_at_once_remove_each_file_once_and_the_second_removes_nothing(self):
        self.deleted("IMG_0001.jpg", "IMG_0002.jpg")
        seen = self.listed()["seen"]
        remove, inside, go = recycle_bin.remove_deleted, threading.Event(), threading.Event()

        def held(files):
            inside.set()
            self.assertTrue(go.wait(20), "the second tab's Empty never waited")
            return remove(files)

        results = {}

        def tab(name):
            results[name] = photo_actions.empty_deleted(self.library, seen=seen)

        with mock.patch.object(recycle_bin, "remove_deleted", side_effect=held):
            first = threading.Thread(target=tab, args=("first",))
            first.start()
            self.assertTrue(inside.wait(20))
            second = threading.Thread(target=tab, args=("second",))
            second.start()
            wait_until(lambda: file_changes._waiting == 1, what="the second Empty waiting for the first")
            go.set()
            first.join(20)
            second.join(20)
        self.assertEqual((2, None), (results["first"].changed, results["first"].refused))
        self.assertEqual((0, photo_actions.DELETED_CHANGED), (results["second"].changed, results["second"].refused))
        self.assertEqual([], self.kept_files())
        self.assertEqual([("done", 2)], self.emptied_runs(), "a refused Empty records no run")

    def test_a_delete_kept_after_the_listing_is_never_emptied_by_it(self):
        self.deleted("IMG_0001.jpg")
        listing = self.listed()
        self.deleted("IMG_0002.jpg")                             # another tab deletes into the same day's folder
        reply = self.empty(all=True, seen=listing["seen"])
        body = reply.get_json()
        self.assertEqual(409, reply.status_code, body)
        self.assertIn("changed since it was listed", body["error"])
        self.assertEqual(2, body["count"], "listed again, as it is now")
        self.assertEqual(2, len(self.kept_files()), "nothing removed")
        first = listing["files"][0]
        reply = self.empty(item={key: first[key] for key in ("root", "top", "day", "path", "size")})
        self.assertEqual((200, 1), (reply.status_code, reply.get_json()["removed"]))
        self.assertEqual(["%s/2026 Harbour/IMG_0002.jpg" % self.day], self.kept_files(), "the new delete is left")
        reply = self.empty(item={key: first[key] for key in ("root", "top", "day", "path", "size")})
        self.assertEqual(409, reply.status_code, "removed once: a second click finds it gone")
        self.assertEqual([("done", 1)], self.emptied_runs())

    # ---- a root away, and nothing a page spells --------------------------------------------------------------------

    def test_a_root_that_does_not_answer_is_said_and_its_files_never_taken_as_gone(self):
        self.deleted("IMG_0001.jpg")
        with mock.patch.object(shares, "bounded", return_value=("away", None)):
            listing = self.listed()
            self.assertEqual(([self.root], 0), (listing["away"], listing["count"]))
            reply = self.empty(all=True, seen=listing["seen"])
        body = reply.get_json()
        self.assertEqual((200, 0), (reply.status_code, body["removed"]), body)
        self.assertIn("did not answer", body["message"])
        self.assertEqual(1, len(self.kept_files()), "kept, as its disk was never looked at")

    def test_a_dotdot_path_or_a_link_in_the_bin_is_never_removed_through(self):
        self.deleted("IMG_0001.jpg")
        outside = os.path.join(self.home.root, "outside")
        make_jpeg(os.path.join(outside, "IMG_0100.jpg"), size=(8, 8))
        _winapi.CreateJunction(outside, os.path.join(self.kept, self.day, "planted"))
        listing = self.listed()
        self.assertEqual(["2026 Harbour/IMG_0001.jpg"], [f["path"] for f in listing["files"]], "a link is never listed")
        first = listing["files"][0]
        reply = self.empty(item=dict(first, path="../../../outside/IMG_0100.jpg", size=os.path.getsize(
            os.path.join(outside, "IMG_0100.jpg"))))
        self.assertEqual(409, reply.status_code, reply.get_json())
        reply = self.empty(all=True, seen=listing["seen"])
        self.assertEqual((200, 1), (reply.status_code, reply.get_json()["removed"]))
        self.assertTrue(os.path.isfile(os.path.join(outside, "IMG_0100.jpg")), "never through a link")
        self.assertTrue(os.path.lexists(os.path.join(self.kept, self.day, "planted")), "what no listing gave is left")

    def test_empty_says_what_to_empty_or_is_refused(self):
        for body in ({}, {"all": True}, {"item": {"path": "IMG_0001.jpg"}}, {"item": dict(root="", top="", day="",
                                                                                          path="", size=True)}):
            self.assertEqual(400, self.empty(**body).status_code, body)


if __name__ == "__main__":
    unittest.main()
