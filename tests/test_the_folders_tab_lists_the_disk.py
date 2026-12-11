"""Somebody opens a branch of the Folders tab and sees each folder on disk under it with its mark (V40; plan
docs/plans/workbench-cut-1-tree-lists-the-disk.md, cut 1-2).

The branch is GET /api/library/folder-children?path= (tagpup.services.folder_marks.children); no path, the library's
roots. Each folder the disk holds is listed once, marked by this library alone: `held` (its photos are the library's),
`new_files` (more on disk than the library holds), `disk_only` (not the library's; one holding no photo of its own is
listed with own 0), `ignored`, `queued` / `indexing` (this library's index queue), `unanswered` (its share stopped
answering: never an empty folder), `gone` (a root whose first place is not there: renamed on the share; not a share
that does not answer). A branch on a share that does not answer is refused 503 with the share's sentence,
one Windows will not list 403, one gone 400. The rows are made as the indexer records a read (photo_rows.add_read), the
folders added and queued through the app's own route, the index run on the test's own thread: no sleep, no port.
Fictional names only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402
import web_client  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import settings as settings_service  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import folders as store_folders  # noqa: E402

HELD_BACK = "tagpup.jobs.indexing.IndexQueue._ensure_runner"


def make_photos(folder, *names):
    os.makedirs(folder, exist_ok=True)
    made = []
    for name in names:
        made.append(os.path.join(folder, name))
        with open(made[-1], "wb") as handle:
            handle.write(b"jpeg")
    return made


def record(db_path, *photos):
    """The rows the indexer records as it reads each photo."""
    db.write_with_connection(db_path, lambda conn: [photo_rows.add_read(conn, photo, {}) for photo in photos])


class _Branch(unittest.TestCase):
    """Pictures\\Season holds Meet 1 (indexed), Meet 2 (one of three indexed), Relay Day (not the library's), Scans
    (ignored), Heats (to be added) and Archive (folders only); a note that is no photo beside them."""

    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.library = Library(self.home.library("library.db"))
        self.pictures = os.path.join(self.home.root, "Pictures")
        self.season = os.path.join(self.pictures, "Season")
        self.folder = {name: os.path.join(self.season, name)
                       for name in ("Meet 1", "Meet 2", "Relay Day", "Scans", "Heats", "Archive")}
        record(self.library.path, *make_photos(self.folder["Meet 1"], "a.jpg", "b.jpg"))
        record(self.library.path, make_photos(self.folder["Meet 2"], "c.jpg", "d.mp4", "e.jpg")[0])
        make_photos(self.folder["Relay Day"], "r1.jpg", "r2.jpg")
        make_photos(self.folder["Scans"], "s1.jpg")
        make_photos(self.folder["Heats"], "h1.jpg")
        make_photos(os.path.join(self.folder["Archive"], "Old"), "o1.jpg")
        make_photos(self.season, "notes.txt")
        self.assertTrue(settings_service.change(self.library, {settings_service.IGNORED: self.folder["Scans"]}).ok)

    def branch(self, folder=None, prefix="/library", status=200):
        reply = self.client.get(prefix + "/api/library/folder-children",
                                query_string={"path": folder} if folder else {})
        self.assertEqual(status, reply.status_code, reply.get_json())
        return reply.get_json()

    def rows(self, folder=None, prefix="/library"):
        return {row["name"]: (row["mark"], row["own"], row["held"], row["folders"])
                for row in self.branch(folder, prefix)["folders"]}

    def add(self, *folders, prefix="/library"):
        """The owner's Add, the worker held back: the folders wait."""
        with mock.patch(HELD_BACK):
            reply = self.client.post(prefix + "/api/folder/index-start", json={"folder_paths": list(folders)})
        self.assertEqual(200, reply.status_code, reply.get_json())


class OpeningABranch(_Branch):
    def test_each_folder_on_disk_is_listed_once_with_its_mark_and_counts(self):
        self.assertEqual({"Archive": ("disk_only", 0, 0, True),
                          "Heats": ("disk_only", 1, 0, False),
                          "Meet 1": ("held", 2, 2, False),
                          "Meet 2": ("new_files", 3, 1, False),
                          "Relay Day": ("disk_only", 2, 0, False),
                          "Scans": ("ignored", 1, 0, False)}, self.rows(self.season))
        reply = self.branch(self.season)
        self.assertEqual((0, ["Archive", "Heats", "Meet 1", "Meet 2", "Relay Day", "Scans"]),
                         (reply["own"], [row["name"] for row in reply["folders"]]), "the note is no photo; in name order")
        self.assertTrue(all(paths.same(row["path"], self.folder[row["name"]]) for row in reply["folders"]))

    def test_a_folder_added_is_the_librarys_at_once_and_queued_then_indexing_then_held(self):
        asked = []

        def index_folder(library, subfolders=True):
            def index(folder, report):
                report("Indexing", 50)
                asked.append(self.rows(self.season)["Heats"])
                record(library.path, *[os.path.join(folder, "h1.jpg")])
                return Result(attempted=1, changed=1)
            return index
        with mock.patch("tagpup.runtime.index_folder", side_effect=index_folder):
            self.add(self.folder["Heats"])
            self.assertEqual("queued", self.rows(self.season)["Heats"][0])
            self.app.config["RUNTIME"].index_queues.of(self.library).run_pending()
        self.assertEqual([("indexing", 1, 0, False)], asked, "marked while its index runs")
        self.assertEqual(("held", 1, 1, False), self.rows(self.season)["Heats"])

    def test_a_folder_under_one_added_with_its_subfolders_is_the_librarys_with_new_files(self):
        self.add(self.folder["Archive"])
        self.app.config["RUNTIME"].index_queues.of(self.library).cancel([], everything=True)
        self.assertEqual({"Old": ("new_files", 1, 0, False)}, self.rows(self.folder["Archive"]))

    def test_a_folder_whose_rows_are_spelled_in_another_case_is_held(self):
        finals = os.path.join(self.season, "Finals")
        make_photos(finals, "f1.jpg", "f2.jpg")
        record(self.library.path, *[os.path.join(self.season, "FINALS", name) for name in ("f1.jpg", "f2.jpg")])
        self.assertEqual(("held", 2, 2, False), self.rows(self.season)["Finals"])

    def test_nothing_is_added_or_written_by_looking(self):
        before = library_actions.membership(self.library, self.folder["Relay Day"])
        self.rows(self.season)
        self.assertEqual(before, library_actions.membership(self.library, self.folder["Relay Day"]))
        self.assertEqual({"active": [], "queued": []},
                         {key: value for key, value in self.app.config["RUNTIME"].index_queues.of(self.library).active().items()
                          if key in ("active", "queued")})


class TheRoots(_Branch):
    def test_no_path_lists_the_librarys_roots_at_their_place_by_their_names(self):
        self.assertIsNone(rl.convert_to_root(self.library.path, self.pictures, "pictures").refused)
        reply = self.branch()
        self.assertEqual((None, None), (reply["parent"], reply["own"]))
        self.assertEqual([("pictures", "disk_only", 0, True)],
                         [(row["name"], row["mark"], row["own"], row["folders"]) for row in reply["folders"]])
        self.assertTrue(paths.same(self.pictures, reply["folders"][0]["path"]))

    def test_a_root_renamed_on_the_share_is_listed_gone_and_one_not_answering_unanswered(self):
        self.assertIsNone(rl.convert_to_root(self.library.path, self.pictures, "pictures").refused)
        with mock.patch.object(shares, "listing", return_value=shares.UNANSWERED):
            self.assertEqual([("pictures", "unanswered", None, None)],
                             [(row["name"], row["mark"], row["own"], row["folders"]) for row in self.branch()["folders"]],
                             "a share that does not answer is not gone")
        os.rename(self.pictures, self.pictures + " 2019")
        self.assertEqual([("pictures", "gone", None, 0, False)],
                         [(row["name"], row["mark"], row["own"], row["held"], row["folders"])
                          for row in self.branch()["folders"]], "the root went from the list without a word")

    def test_a_library_with_no_roots_lists_none(self):
        self.assertEqual({"parent": None, "own": None, "folders": []}, self.branch())


class AShareThatDoesNotAnswer(_Branch):
    def test_a_branch_on_it_is_refused_with_the_shares_sentence_never_empty(self):
        with mock.patch.object(shares, "listing", return_value=shares.UNANSWERED):
            reply = self.branch(self.season, status=503)
        self.assertIn("not answering", reply["error"])
        self.assertNotIn("Season", reply["error"], "the share is named, never the folder")

    def test_a_folder_that_stopped_answering_is_marked_so_its_counts_unknown(self):
        listing = shares.listing

        def stops(folder):
            return shares.UNANSWERED if paths.same(folder, self.folder["Relay Day"]) else listing(folder)
        with mock.patch.object(shares, "listing", side_effect=stops):
            self.assertEqual(("unanswered", None, 0, None), self.rows(self.season)["Relay Day"])

    def test_a_branch_of_many_folders_waits_on_the_share_once(self):
        """The first folder's listing hangs: the share is taken as away and every folder after it is answered at once,
        marked unanswered, never listed (shares.bounded's window); the share is asked once."""
        shares.forget()
        self.addCleanup(shares.forget)
        release, listed, real = threading.Event(), [], shares._list
        self.addCleanup(release.set)

        def hangs(folder):
            listed.append(folder)
            if not paths.same(folder, self.season):
                release.wait(5)
            return real(folder)
        with mock.patch.object(shares, "on_a_network_drive", return_value=True), \
                mock.patch.object(shares, "_list", side_effect=hangs), mock.patch.object(shares, "LISTING_WAIT", 0.2):
            marks = self.rows(self.season)
        self.assertEqual({"unanswered"} | {"ignored"}, {mark for mark, _own, _held, _folders in marks.values()})
        self.assertEqual(2, len(listed), "the branch, then one folder; the rest answered at once")


class WindowsRefusesOrItIsGone(_Branch):
    def test_a_folder_windows_will_not_list_is_403(self):
        with mock.patch.object(shares, "_list", side_effect=PermissionError(13, "Access is denied")):
            self.assertIn("could not list", self.branch(self.season, status=403)["error"])

    def test_a_folder_not_there_is_400(self):
        self.assertIn("not a valid directory", self.branch(os.path.join(self.season, "Gone"), status=400)["error"])


    def test_a_listing_that_failed_as_the_folder_went_is_400_and_as_its_share_went_is_503_not_403(self):
        failed = OSError(22, "The network name is no longer available")
        with mock.patch.object(shares, "_list", side_effect=failed):
            self.assertIn("not a valid directory", self.branch(os.path.join(self.season, "Gone"), status=400)["error"])
            with mock.patch.object(shares, "folder_state", return_value="unanswered"):
                self.assertIn("not answering", self.branch(self.season, status=503)["error"])


class TwoLibraries(_Branch):
    def test_another_librarys_rows_and_queue_are_not_this_librarys_marks(self):
        other = Library(self.home.library("other.db"))
        library_actions.create(other.path)
        record(other.path, *[os.path.join(self.folder["Relay Day"], name) for name in ("r1.jpg", "r2.jpg")])
        self.add(self.folder["Heats"], prefix="/other")
        mine = self.rows(self.season)
        self.assertEqual((("disk_only", 2, 0, False), ("disk_only", 1, 0, False)), (mine["Relay Day"], mine["Heats"]))
        theirs = self.rows(self.season, prefix="/other")
        self.assertEqual(("held", "queued", "disk_only"),
                         (theirs["Relay Day"][0], theirs["Heats"][0], theirs["Meet 1"][0]))


class AVeryLargeFolder(_Branch):
    def test_thousands_of_folders_are_one_listing_each_and_one_read_of_the_library(self):
        crowd = os.path.join(self.pictures, "Crowd")
        for number in range(1200):
            os.makedirs(os.path.join(crowd, "Lane %04d" % number))
        with mock.patch.object(store_folders, "of", wraps=store_folders.of) as read, \
                mock.patch.object(shares, "listing", wraps=shares.listing) as listing:
            reply = self.branch(crowd)
        self.assertEqual(1200, len(reply["folders"]))
        self.assertEqual({"disk_only"}, {row["mark"] for row in reply["folders"]})
        self.assertEqual(1201, listing.call_count, "the branch and each folder once")
        self.assertEqual(1, read.call_count, "one read of the library's folders for the whole list")


if __name__ == "__main__":
    unittest.main()
