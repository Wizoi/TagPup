"""New work first in a library's index queue (owner, 2026-12-05; docs/plans/new-work-first.md, cut 2):
IndexQueue.start's `new` -- the job holds files with no row -- puts the job ahead of every waiting job that does not.

What a person lives through:

* a big re-check waits, and the owner adds a folder: the added one runs next, after the run under way, which is never
  stopped; two new ones run in the order asked; Activity (`now`) and the Folders tab (`active`) list them in that order;
* a folder already waiting as a re-check, asked for again as new, moves ahead once -- out of a re-check batch alone,
  the rest of the batch keeping its place; one asked for while it is indexed runs once more as new when its run ends,
  ahead of the re-checks; a batch is one job, new when it was asked as new;
* a cancel of a waiting job leaves the rest in their order, and the CLI's `wait()` ends only once all have run;
* the callers: an Add in either app is new; a sync that found files with no row is new, one that only re-checks
  photos it owes work is not; a folder to review included is new (its photos have no row: sync.review).

The queue takes an opaque `index` callable: here a stand-in that notes the folders it is handed, in order. The worker
is held back and run on the test's own thread (IndexQueue.run_pending), except where `wait()` needs the real one. The
callers go through the app's routes and its Runtime (tagpup.runtime.index_folder stood in for), in a home of their own.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs.indexing import IndexQueue  # noqa: E402
from tagpup.store import db  # noqa: E402

HELD_BACK = "tagpup.jobs.indexing.IndexQueue._ensure_runner"


def names(folders):
    return [os.path.basename(each) for each in folders]


class _Queue(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="new_first_queue_")
        self.queue = IndexQueue()
        #: What the indexer was handed, run after run: a folder's name, or a batch's names.
        self.ran = []
        #: Folder name -> what happens while its run is under way (asked once).
        self.during = {}

    def folder(self, name):
        made = os.path.join(self.home.root, "Pictures", name)
        os.makedirs(made, exist_ok=True)
        return made

    def index(self, folders, report):
        handed = names(folders) if isinstance(folders, list) else os.path.basename(folders)
        self.ran.append(handed)
        hook = self.during.pop(handed if isinstance(handed, str) else handed[0], None)
        if hook is not None:
            hook()
        return Result(attempted=1, changed=1)

    def start(self, *folders, **how):
        with mock.patch(HELD_BACK):
            return self.queue.start([self.folder(each) for each in folders], self.index, **how)

    def waiting(self):
        """What Activity lists as waiting (now) and what the Folders tab does (active), by name."""
        return ([job["name"] for job in self.queue.now()["queued"]],
                [each["name"] for each in self.queue.active()["queued"]])


class ARecheckWaitsAndTheOwnerAddsAFolder(_Queue):
    def test_the_added_folder_runs_next_and_the_pages_list_it_first(self):
        self.start("Old Meet")
        self.start("Old Regatta")
        self.start("Harbour Day", new=True)
        order = ["Harbour Day", "Old Meet", "Old Regatta"]
        self.assertEqual((order, order), self.waiting())
        self.queue.run_pending()
        self.assertEqual(order, self.ran)

    def test_the_run_under_way_is_not_stopped_and_two_new_ones_run_in_the_order_asked(self):
        self.start("Old Meet")
        seen = {}

        def asked_while_it_runs():
            self.start("Old Regatta")
            self.start("Harbour Day", new=True)
            self.start("Quay Party", new=True)
            seen["running"] = self.queue.now()["running"]["name"]
            seen["waiting"] = self.waiting()
        self.during["Old Meet"] = asked_while_it_runs
        self.queue.run_pending()
        order = ["Harbour Day", "Quay Party", "Old Regatta"]
        self.assertEqual(("Old Meet", (order, order)), (seen["running"], seen["waiting"]))
        self.assertEqual(["Old Meet"] + order, self.ran, "the run under way ended as it began")

    def test_a_cancelled_new_one_leaves_the_rest_in_their_order(self):
        self.start("Old Meet")
        self.start("Harbour Day", new=True)
        self.start("Quay Party", new=True)
        self.assertEqual(["Harbour Day"], names(self.queue.cancel([self.folder("Harbour Day")]).details["cancelled"]))
        self.assertEqual(["Quay Party", "Old Meet"], self.waiting()[0])
        self.queue.run_pending()
        self.assertEqual(["Quay Party", "Old Meet"], self.ran)


class TheSameFolderAskedTwice(_Queue):
    def test_one_waiting_as_a_recheck_asked_for_as_new_moves_ahead_and_is_queued_once(self):
        self.start("Old Meet")
        self.start("Old Regatta")
        self.start("Harbour Day", new=True)
        again = self.start("Old Regatta", new=True)
        self.assertEqual((0, ["Old Regatta"]), (again.changed, names(again.details["already_queued"])))
        order = ["Harbour Day", "Old Regatta", "Old Meet"]
        self.assertEqual((order, order), self.waiting(), "behind the new one asked before it")
        self.start("Harbour Day")
        self.assertEqual(order, self.waiting()[0], "a new one asked again as a re-check keeps its place")
        self.queue.run_pending()
        self.assertEqual(order, self.ran)

    def test_one_asked_for_as_new_while_it_is_indexed_runs_again_ahead_of_the_rechecks(self):
        self.start("Harbour Day", new=True)
        self.start("Old Meet")
        listed = []

        def files_arrive():
            self.start("Harbour Day")             # the watcher's re-check first,
            self.start("Harbour Day", new=True)   # then its new files: the ask is new
            self.start("Harbour Day")             # and a re-check after does not undo that
            listed.append(self.waiting()[1])
        self.during["Harbour Day"] = files_arrive
        self.queue.run_pending()
        self.assertEqual(["Harbour Day", "Harbour Day", "Old Meet"], self.ran)
        self.assertEqual([["Harbour Day", "Old Meet"]], listed, "the Folders tab lists the run once more first")

    def test_a_batch_asked_as_new_is_one_job_ahead_and_a_folder_of_it_waiting_moves_with_it(self):
        self.start("Old Meet")
        self.start("Old Regatta")
        self.start("Old Regatta", "Harbour Day", "Quay Party", together=True, new=True)
        self.assertEqual(["Old Regatta", "Harbour Day", "Old Meet"], self.waiting()[0])
        self.assertEqual([1, 2, 1], [job["folders"] for job in self.queue.now()["queued"]])
        self.queue.run_pending()
        self.assertEqual(["Old Regatta", ["Harbour Day", "Quay Party"], "Old Meet"], self.ran)

    def test_a_folder_of_a_waiting_recheck_batch_asked_for_as_new_leaves_the_batch_alone(self):
        # A whole sync left work owed in three folders (one batch); the watcher's sync of one finds a new file in it;
        # then the owner adds a folder, and asks for the batch's first folder too.
        self.start("Old Meet", "Old Regatta", "Old Fair", together=True)
        self.start("Old Regatta", together=True, new=True)
        self.start("Harbour Day", new=True)
        self.assertEqual([("Old Regatta", 1), ("Harbour Day", 1), ("Old Meet", 2)],
                         [(job["name"], job["folders"]) for job in self.queue.now()["queued"]],
                         "the Add waits behind the one folder asked for, not behind the whole batch")
        self.start("Old Meet", new=True)
        self.assertEqual([("Old Regatta", 1), ("Harbour Day", 1), ("Old Meet", 1), ("Old Fair", 1)],
                         [(job["name"], job["folders"]) for job in self.queue.now()["queued"]])
        self.assertEqual(["Old Regatta", "Harbour Day", "Old Meet", "Old Fair"], self.waiting()[1])
        self.assertEqual(("queued", "Old Fair"), (self.queue.indexing(self.folder("Old Fair"))["status"],
                                                  os.path.basename(self.queue.indexing(self.folder("Old Fair"))["folder"])),
                         "what is left of the batch is named by a folder it still holds")
        self.queue.run_pending()
        self.assertEqual([["Old Regatta"], "Harbour Day", ["Old Meet"], ["Old Fair"]], self.ran,
                         "each folder indexed once, as the batch's index is handed folders")


class TheCLIsWait(_Queue):
    def test_wait_ends_once_everything_queued_has_run_new_work_first(self):
        gate = threading.Event()
        self.during["Old Meet"] = lambda: gate.wait(10)
        self.queue.start([self.folder("Old Meet")], self.index)
        self.queue.start([self.folder("Old Regatta")], self.index)
        self.queue.start([self.folder("Harbour Day")], self.index, new=True)
        gate.set()
        self.queue.wait()
        self.assertEqual(["Old Meet", "Harbour Day", "Old Regatta"], self.ran)
        self.assertFalse(self.queue.busy())


class TheCallersSayWhatIsNew(unittest.TestCase):
    """Through the app: its routes and its Runtime, the index stood in for, the worker held back."""

    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.runtime = self.app.config["RUNTIME"]
        self.library = Library(self.home.library("library.db"))
        self.pictures = os.path.join(self.home.root, "Pictures")
        self.ran = []
        for patcher in (mock.patch("tagpup.runtime.index_folder", side_effect=self.index_folder), mock.patch(HELD_BACK)):
            patcher.start()
            self.addCleanup(patcher.stop)
        # A folder indexed before: its photo's row was read, and the index owes it its vector (a re-check).
        self.owed = self.photos("Old Meet", "a.jpg")
        self.record(*self.owed)

    def photos(self, folder, *files):
        folder = os.path.join(self.pictures, folder)
        os.makedirs(folder, exist_ok=True)
        made = []
        for name in files:
            made.append(os.path.join(folder, name))
            with open(made[-1], "wb") as handle:
                handle.write(b"jpeg")
        return made

    def record(self, *photos):
        """The rows the indexer records as it reads each photo."""
        db.write_with_connection(self.library.path,
                                 lambda conn: [photo_rows.add_read(conn, photo, {}) for photo in photos])

    def index_folder(self, library, subfolders=True):
        def index(folders, report):
            self.ran.append(names(folders) if isinstance(folders, list) else os.path.basename(folders))
            return Result(attempted=1, changed=1)
        return index

    def queue(self):
        return self.runtime.index_queues.of(self.library)

    def sync(self, folder):
        result = self.runtime.sync(self.library, folder=os.path.join(self.pictures, folder), apply=True)
        self.assertTrue(result.ok, result.message())
        return result

    def waiting(self):
        listed = self.client.get("/library/api/folder/index-active")
        self.assertEqual(200, listed.status_code, listed.get_json())
        return [each["name"] for each in listed.get_json()["queued"]]

    def test_a_sync_that_only_rechecks_waits_behind_an_add_in_either_app(self):
        rechecked = self.sync("Old Meet")
        self.assertEqual((0, 1), (rechecked.details["counts"]["new"], rechecked.details["counts"]["to_check"]))
        self.photos("Harbour Day", "h1.jpg")
        self.photos("Quay Party", "q1.jpg")
        added = self.client.post("/library/api/folder/index-start",
                                 json={"folder_paths": [os.path.join(self.pictures, "Harbour Day")]})
        self.assertEqual(200, added.status_code, added.get_json())
        added = self.client.post("/library/api/folder/add", json={"folder_path": os.path.join(self.pictures, "Quay Party")})
        self.assertEqual(200, added.status_code, added.get_json())
        order = ["Harbour Day", "Quay Party", "Old Meet"]
        self.assertEqual(order, self.waiting(), "the Folders tab lists them in the order they run")
        self.queue().run_pending()
        self.assertEqual([["Old Meet"] if each == "Old Meet" else each for each in order], self.ran)

    def test_a_sync_that_found_files_with_no_row_waits_ahead_of_one_that_only_rechecks_and_so_does_an_include(self):
        self.sync("Old Meet")
        self.record(*self.photos("Regatta", "r1.jpg"))
        self.photos("Regatta", "r2.jpg")                   # arrived since its index: no row
        found = self.sync("Regatta")
        self.assertEqual(1, found.details["counts"]["new"])
        self.photos(os.path.join("Regatta", "Heats"), "heat1.jpg")   # a subfolder of a held folder: to review
        included = self.runtime.include(self.library, os.path.join(self.pictures, "Regatta", "Heats"))
        self.assertTrue(included.ok, included.message())
        self.assertEqual(["Regatta", "Heats", "Old Meet"], self.waiting())
        self.queue().run_pending()
        self.assertEqual([["Regatta"], "Heats", ["Old Meet"]], self.ran)


if __name__ == "__main__":
    unittest.main()
