"""The folders to review of a library are the ones its newest whole sync listed, kept in that sync's record (Files, F21;
docs/plans/review-folders.md): the count every page shows and the list behind it are one answer, whatever has been
restarted, whichever process synced, and asking walks nothing. An Include, an Ignore, its undo and a change of the roots
each count at the next ask; a sync that could not look at every folder leaves the list as it was. No other reader of a
sync's record says a path of it.
"""
import asyncio
import contextlib
import json
import os
import sys
import threading
import unittest
from unittest import mock

from click.testing import CliRunner
from mcp.shared.memory import create_connected_server_and_client_session

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.mcp import server  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import journal, settings, sync  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.store import added_folders, db, job_runs  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup_cli import cli  # noqa: E402


class TheFoldersToReview(unittest.TestCase):
    def setUp(self):
        self.runtime = Runtime()
        app, self.home = web_client.app_for(self, runtime=self.runtime)
        self.client = app.test_client()
        self.library = Library(self.home.library("library.db"))
        self.photos = os.path.join(self.home.root, "Harbour Photos")
        self.regatta = os.path.join(self.photos, "2025 Regatta")
        known = os.path.join(self.regatta, "IMG_0001.jpg")
        rl.make_jpeg(known)
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, known, {})
            conn.commit()
        finally:
            conn.close()
        self.may_index = threading.Event()
        self.may_index.set()

        def index_folder(library, subfolders=True):
            def index(folders, report):
                self.may_index.wait(30)
                return Result()
            return index
        indexer = mock.patch("tagpup.runtime.index_folder", side_effect=index_folder)
        indexer.start()
        self.addCleanup(indexer.stop)
        self.addCleanup(lambda: self.runtime.index_queues.of(self.library).wait())
        self.addCleanup(self.may_index.set)

    def rooted(self):
        self.assertTrue(settings.change(self.library, {settings.ROOTS: self.photos}).ok)

    def appears(self, *names, beside=None):
        """Folders of one photo each, made since the library was."""
        made = [os.path.join(beside or self.photos, name) for name in names]
        for folder in made:
            rl.make_jpeg(os.path.join(folder, "IMG_0500.jpg"))
        return made

    def synced(self):
        result = self.runtime.sync(self.library, apply=True)
        self.assertTrue(result.ok, result.message())
        self.assertEqual([], result.details["warnings"])
        self.runtime.index_queues.of(self.library).wait()
        return result

    def row(self):
        """/api/activity/sync's entry of the library."""
        reply = self.client.get("/api/activity/sync")
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        (row,) = [row for row in reply.get_json()["libraries"] if row["name"] == "library"]
        return row

    def waiting(self):
        """The paths every page is told wait, nothing walked for the asking: the Faces page's dialog, the Activity page's
        list and each count saying the same."""
        with mock.patch.object(sync, "review", side_effect=AssertionError("walked")), \
                mock.patch.object(sync, "look", side_effect=AssertionError("walked")):
            reply = self.client.get("/library/api/sync/review")
            self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
            dialog, row = reply.get_json(), self.row()
            count = self.client.get("/library/api/sync").get_json()["review_folders"]
        self.assertEqual({"library", "count", "photos", "folders"}, set(dialog))
        listed = row["review"]["folders"] if row["review"] else None
        self.assertEqual(dialog["folders"], listed or [])
        self.assertEqual((len(listed) if listed is not None else None,) * 2, (count, row["review_folders"]))
        self.assertEqual((dialog["count"], dialog["photos"]),
                         (len(dialog["folders"]), sum(each["photos"] for each in dialog["folders"])))
        return [each["path"] for each in listed] if listed is not None else None

    def settle(self, what, folder):
        reply = self.client.post("/library/api/sync/review/" + what, json={"folder": folder})
        return reply.status_code, reply.get_json()

    def added(self):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return [folder for folder, _subfolders in added_folders.every(conn)]
        finally:
            conn.close()

    def kept(self):
        """The text of each record of a whole sync, oldest first."""
        return db.read_with_connection(self.library.path, lambda cur: [text for (text,) in cur.execute(
            "SELECT changed FROM job_runs WHERE job = 'sync-whole' ORDER BY id")])

    @contextlib.contextmanager
    def asleep(self):
        """The photos' folder on a network share that does not answer."""
        under = os.path.normcase(self.photos)
        drive = os.path.splitdrive(self.photos)[0] + os.sep

        def there(asked):
            return lambda path: False if os.path.normcase(str(path)).startswith(under) or str(path) == drive else asked(path)
        shares.forget()
        self.addCleanup(shares.forget)
        with mock.patch.object(shares, "on_a_network_drive",
                               lambda path: str(path) == drive or os.path.normcase(str(path)).startswith(under)), \
                mock.patch.object(os.path, "isdir", there(os.path.isdir)), \
                mock.patch.object(os.path, "exists", there(os.path.exists)), \
                mock.patch.object(sync, "FOLDER_WAIT", 0.05):
            yield
        shares.forget()

    # ---- one source, whoever synced and whatever restarted -------------------------------------------------------

    def test_the_server_restarts_or_the_cli_synced_and_the_list_is_there(self):
        self.rooted()
        quayside, scans = self.appears("Quayside", "Scans")
        applied = CliRunner().invoke(cli, ["--db", self.library.path, "sync", "--apply"])
        self.assertEqual(0, applied.exit_code, applied.output + repr(applied.exception))
        self.assertEqual([quayside, scans], self.waiting())
        self.assertEqual({"path": quayside, "photos": 1, "ignore_refused": None}, self.row()["review"]["folders"][0])
        self.assertEqual(self.row()["last_whole"]["started"], self.row()["review"]["looked_for"])
        restarted = web.create_app(startup=self.library, runtime=Runtime())
        restarted.testing = True
        self.client = restarted.test_client()
        self.assertEqual([quayside, scans], self.waiting())

    def test_a_sync_with_the_share_away_leaves_the_list_and_its_time(self):
        self.rooted()
        folders = self.appears("Quayside", "Scans")
        self.synced()
        before = self.row()["review"]
        with self.asleep():
            found = self.runtime.sync(self.library, apply=True).details["counts"]
            self.assertEqual((1, 0), (found["folders_not_looked_at"], found["review_folders"]), "it saw nothing")
            self.assertEqual(folders, self.waiting(), "opened while the share is away")
        self.assertEqual([True, False], ["review" in json.loads(text) for text in self.kept()])
        self.assertEqual(before, self.row()["review"])

    def test_of_two_syncs_that_overlap_the_one_begun_last_is_the_list(self):
        self.rooted()
        early, late, tied = self.appears("Quayside", "Scans", "Heats")
        for started, folder in (("2026-12-20 03:05:00", late), ("2026-12-20 03:00:00", early)):   # the first ends last
            job_runs.record_sync(self.library.path, started, True, True, {}, {}, review=[{"path": folder, "photos": 1}])
        self.assertEqual([late], self.waiting())
        self.assertEqual("2026-12-20 03:05:00", self.row()["review"]["looked_for"])
        job_runs.record_sync(self.library.path, "2026-12-20 03:05:00", True, True, {}, {}, review=[{"path": tied, "photos": 1}])
        self.assertEqual([tied], self.waiting(), "begun in one second: the later record")

    def test_records_from_before_the_list_was_kept_are_not_counted_and_read_as_they_did(self):
        self.assertIsNone(self.waiting(), "never synced")
        job_runs.record_sync(self.library.path, "2026-12-01 03:00:00", True, True, {"review_folders": 5, "missing": 0}, {"rows": 2})
        self.assertIsNone(self.waiting(), "not counted yet, which is not 0")
        last = self.client.get("/library/api/sync").get_json()["last_run"]
        self.assertEqual(({"review_folders": 5, "missing": 0}, {"rows": 2}, True),
                         (last["found"], last["changed"], last["in_step"]))
        self.rooted()
        self.synced()
        self.assertEqual([], self.waiting(), "counted, and none")

    # ---- each settling counts at once ----------------------------------------------------------------------------

    def test_an_ignore_its_undo_an_include_and_a_root_taken_off_count_at_each_ask(self):
        self.rooted()
        quayside, scans = self.appears("Quayside", "Scans")
        rl.make_jpeg(os.path.join(self.photos, "IMG_0009.jpg"))
        self.synced()
        self.assertEqual([self.photos, quayside, scans], self.waiting())
        refused = {each["path"]: each["ignore_refused"] for each in self.row()["review"]["folders"]}
        self.assertIn(self.regatta, refused[self.photos] or "", "its Ignore would hide a folder the library holds")
        self.assertEqual([None, None], [refused[quayside], refused[scans]])

        status, ignored = self.settle("ignore", scans)
        self.assertEqual((200, [self.photos, quayside]), (status, self.waiting()))
        self.assertTrue(journal.undo(self.library, ignored["change"], apply=True).ok)
        self.assertEqual([self.photos, quayside, scans], self.waiting())

        self.assertEqual((200, {"success": True, "queued": 1}), self.settle("include", quayside))
        self.assertEqual([self.photos, scans], self.waiting())

        other = os.path.join(self.home.root, "Other Photos")
        os.makedirs(other)
        self.assertTrue(settings.change(self.library, {settings.ROOTS: other}).ok)
        self.assertEqual([], self.waiting(), "under none of the roots")

    def test_a_library_with_no_roots_lists_the_new_folders_beside_its_own(self):
        (day_two,) = self.appears("Day 2", beside=self.regatta)
        self.synced()
        self.assertEqual([day_two], self.waiting())
        self.assertEqual((200, {"success": True, "queued": 1}), self.settle("include", day_two))
        self.assertEqual([], self.waiting())

    def test_an_include_pressed_twice_is_held_before_its_index_starts_and_queued_once(self):
        self.rooted()
        quayside, scans = self.appears("Quayside", "Scans")
        self.synced()
        self.may_index.clear()
        self.assertEqual((200, {"success": True, "queued": 1}), self.settle("include", quayside))
        self.assertEqual([scans], self.waiting(), "no photo of it is indexed yet")
        self.assertEqual((200, {"success": True, "queued": 0}), self.settle("include", quayside))
        self.assertEqual(1, self.added().count(quayside))
        self.may_index.set()

    def test_an_include_whose_share_does_not_answer_records_nothing(self):
        self.rooted()
        (quayside,) = self.appears("Quayside")
        self.synced()
        with self.asleep():
            status, reply = self.settle("include", quayside)
            self.assertEqual(503, status, reply)
        self.assertNotIn(quayside, self.added())
        self.assertEqual([quayside], self.waiting())

    # ---- how the record holds it, and who is told ----------------------------------------------------------------

    def test_a_library_with_a_root_keeps_its_rows_spelling_and_answers_with_this_machines(self):
        self.rooted()
        self.assertIsNone(rl.convert_to_root(self.library.path, self.photos).refused)
        (quayside,) = self.appears("Quayside")
        self.synced()
        (text,) = self.kept()
        self.assertEqual([{"path": "@%s/Quayside" % rl.NAME, "photos": 1}], json.loads(text)["review"])
        self.assertNotIn(os.path.basename(self.photos), text, "this machine's place")
        self.assertEqual([quayside], self.waiting())
        removed = roots_service.remove_root(self.library, rl.NAME, apply=True)
        self.assertIsNone(removed.refused, removed.refused)
        self.assertIsNone(self.waiting(), "the list names a root there is not any more: not counted until the next sync")
        self.synced()
        self.assertEqual([quayside], self.waiting())

    def test_no_other_reader_of_the_record_says_a_path_of_it(self):
        self.rooted()
        self.appears("Quayside")
        self.synced()

        async def sync_state():
            async with create_connected_server_and_client_session(server.build()) as client:
                return await client.call_tool("sync_state", {"library": "library"})
        told = {url: self.client.get(url).get_data(as_text=True) for url in (
            "/library/api/sync", "/api/activity/timeline", "/api/activity/libraries", "/api/activity/jobs",
            "/api/activity/attention")}
        told["sync_state"] = asyncio.run(sync_state()).content[0].text
        row = self.row()
        told["the entries"] = json.dumps([row["last_whole"], row["last_folder"]])
        for where, text in told.items():
            self.assertNotIn("Quayside", text, where)
        self.assertEqual(1, json.loads(told["sync_state"])["review_folders"])
        self.assertIn('"sync"', told["/api/activity/timeline"], "the sync is on the timeline")


if __name__ == "__main__":
    unittest.main()
