"""What waits for the admin, complete and counted once (Integration, I64; docs/plans/admin-redesign.md, AR5): a share asleep
overnight is one item in the morning, not one a library or a run; a failed run, a share gone, a person asking to join and
an installed version are four; and what could not be read is said beside the count, which is then never taken for the
whole. /api/activity/attention and /api/activity/overview through Flask's test client, in a home of its own.
"""
import json
import os
import shutil
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import test_the_admin_reads_what_the_home_is_now as status  # noqa: E402
import test_the_remote_door as doors  # noqa: E402

from tagpup import config, launcher, resource_records  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import resources  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import accounts, activity, job_runs, journal, sync  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db, file_journal  # noqa: E402
from tagpup.store import job_runs as stored_runs  # noqa: E402
from tagpup.web import activity_routes, auth, security  # noqa: E402

ATTENTION, OVERVIEW = "/api/activity/attention", "/api/activity/overview"
NIGHT = time.time() - 9 * 3600


class WhatWaits(status.AHomeBeingUpdated):
    def setUp(self):
        super().setUp()
        quick = mock.patch.object(activity, "LOOK_WAIT", 0.05)
        quick.start()
        self.addCleanup(quick.stop)
        for name in ("harbour.db", "tarn.db"):
            library_actions.create(self.home.library(name))
        runner = recurring.Runner(lambda: [])       # what Run now starts, as a server with its jobs has it; it runs none
        jobs = mock.patch.object(activity_routes, "recurring_runner", lambda: runner)
        jobs.start()
        self.addCleanup(jobs.stop)
        with open(os.path.join(self.installed, "current.txt"), "w", encoding="utf-8") as handle:
            handle.write(status.OLD)                # nothing newer, until a test installs it

    def install(self, version):
        with open(os.path.join(self.installed, "current.txt"), "w", encoding="utf-8") as handle:
            handle.write(version)

    def ran(self, name, job, kind=None, sentence=None, at=NIGHT):
        """A run of `job` in the library `name` as the recurring runner records it: failed as `kind`, or done."""
        path = self.home.library(name + ".db")
        claim = stored_runs.claim(path, job, name, at)
        self.assertTrue(stored_runs.finish(path, claim.run_id, stored_runs.FAILED if kind else stored_runs.DONE, at + 5,
                                           changed={job_runs.FAILURE: kind} if kind else {}, note=sentence))

    def a_warning(self):
        resource_records.Writer(resources.PROD, "8090").write(
            resource_records.KILL, tree={"pid": 4242, "what": "python"}, limit="handles", value=24000, ceiling=20000,
            said="The index child held 24000 handles, past 20000: stopped.")

    def an_asker(self):
        accounts._ask_to_join(self.accounts, "google", "Google", {}, "rowan.pike@example.org", "Rowan Pike",
                              "google 118", None, security.REMOTE_DOOR, ())
        (asker,) = [person for person in accounts.people(self.accounts) if person["asked"]]
        return asker["id"]

    def a_photo_in(self, name, folder):
        """The library `name` holding one photo of `folder`."""
        photo = os.path.join(folder, "IMG_0400.jpg")
        shutil.copyfile(self.photo, photo)
        conn = db.connect(self.home.library(name))
        try:
            photo_rows.add_read(conn, photo, {})
            conn.commit()
        finally:
            conn.close()

    def review(self, name, folders):
        stored_runs.record_sync(self.home.library(name + ".db"), stored_runs.stamp(NIGHT), True, True,
                                found={"review_folders": folders, "missing": 0}, changed={"rows": 0})

    def attention(self):
        said = self.asked(self.here(), ATTENTION)
        self.assertEqual({"items", "count", "stale"}, set(said))
        self.assertEqual(len(said["items"]), said["count"])
        keys = [item["key"] for item in said["items"]]
        self.assertEqual(len(set(keys)), len(keys), "a key names one item")
        for item in said["items"]:
            self.assertEqual({"key", "severity", "title", "why", "next", "actions"}, set(item))
            self.assertTrue(all(item[part] for part in item), item)
        return said


class TheMorningAfter(WhatWaits):
    def test_a_share_asleep_overnight_is_one_item_in_the_morning_until_each_run_that_met_it_is_made_good(self):
        """Three libraries on it, their syncs failing each hour and one's snapshots too."""
        share = self.a_share_asleep("library.db", "harbour.db", "tarn.db")
        for hour in range(3):
            for name in ("library", "harbour"):
                self.ran(name, "sync", job_runs.SHARE, "2 folders could not be looked at.", NIGHT + hour * 3600)
        self.ran("harbour", "snapshots", job_runs.SHARE, "The share did not answer.")
        said = self.attention()
        (item,) = said["items"]
        self.assertEqual(([], "urgent"), (said["stale"], item["severity"]))
        for name in ("library", "harbour", "tarn", os.path.splitdrive(share)[0]):
            self.assertIn(name, item["title"])
        self.assertEqual([{"label": "Open Libraries", "address": "/activity/#libraries"}], item["actions"],
                         "a sync asked of a share that is away only fails again")
        self.assertEqual(said, self.attention(), "the same item at each look")

        self.awake = True
        shares.forget()
        (back,) = self.attention()["items"]
        self.assertEqual(item["key"], back["key"], "one cause, one item, away or not made good yet")
        self.assertIn("Failed 7 times", back["why"])
        self.assertEqual([("sync", "library"), ("sync", "harbour"), ("snapshots", "harbour")][::-1],
                         sorted(((each["body"]["job"], each["body"]["library"]) for each in back["actions"] if "post" in each),
                                key=[("snapshots", "harbour"), ("sync", "harbour"), ("sync", "library")].index))
        self.assertTrue(all(each["confirm"] for each in back["actions"] if "post" in each))
        for name, job in (("library", "sync"), ("harbour", "sync"), ("harbour", "snapshots")):
            self.assertEqual(1, self.attention()["count"])
            self.ran(name, job, at=time.time() - 60)
        self.assertEqual(0, self.attention()["count"])

    def test_four_causes_are_four_items_and_each_settled_leaves_the_others(self):
        self.a_share_asleep("harbour.db")
        self.ran("harbour", "sync", job_runs.SHARE, "2 folders could not be looked at.")
        self.ran("meadow", "snapshots", job_runs.ERROR, "OSError: the disk is full")
        asker = self.an_asker()
        self.install(status.NEW)
        said = self.attention()
        self.assertEqual([("share", "urgent"), ("failed", "urgent"), ("asking", "warning"), ("version", "info")],
                         [(item["key"].split(":")[0], item["severity"]) for item in said["items"]], "the worst first")
        self.assertNotIn("Rowan", json.dumps(said), "how many ask, not who")
        four = {item["key"] for item in said["items"]}

        self.a_warning()
        (warning,) = [item for item in self.attention()["items"] if item["key"] not in four]
        (dismiss,) = [action for action in warning["actions"] if "post" in action]
        self.assertFalse(dismiss["confirm"])
        self.assertEqual(1, self.here().post(dismiss["post"], json=dismiss["body"]).get_json()["dismissed"])
        self.assertEqual(four, {item["key"] for item in self.attention()["items"]}, "dismissed, it stays gone; four are left")

        accounts.let_in(self.accounts, asker, {"library.db": accounts.VIEWER})
        self.assertEqual(four - {"asking"}, {item["key"] for item in self.attention()["items"]})
        self.install(status.OLD)
        self.ran("meadow", "snapshots", at=time.time() - 60)
        self.assertEqual(["share"], [item["key"].split(":")[0] for item in self.attention()["items"]])

    def test_a_library_another_program_held_is_one_item_and_two_jobs_that_broke_are_two(self):
        for job in ("snapshots", "sync"):
            self.ran("tarn", job, job_runs.LOCKED, "OperationalError: database is locked")
            self.ran("meadow", job, job_runs.ERROR, "ValueError: %s broke" % job)
        self.ran("harbour", "sync", job_runs.WAITED, "The roots were changing.")
        items = self.attention()["items"]
        self.assertEqual(["failed:error:meadow:snapshots", "failed:error:meadow:sync", "failed:locked:tarn"],
                         sorted(item["key"] for item in items), "what the next run settles is no item")
        self.assertEqual({"post": "/api/activity/jobs/run", "body": {"job": "sync", "library": "tarn"}, "confirm": True,
                          "label": "Run sync of tarn now"},
                         next(item for item in items if item["key"] == "failed:locked:tarn")["actions"][1])

    def test_every_action_is_a_page_or_a_route_there_is(self):
        self.a_share_asleep("harbour.db")
        self.ran("tarn", "sync", job_runs.LOCKED, "OperationalError: database is locked")
        self.review("meadow", 41)
        self.a_warning()
        self.an_asker()
        self.install(status.NEW)
        items = self.attention()["items"]
        self.assertEqual({"share", "failed", "resource", "review", "asking", "version"},
                         {item["key"].split(":")[0] for item in items})
        self.assertIn("meadow has 41 folders waiting for review", [item["title"] for item in items])
        client = self.here()
        routes = client.application.url_map.bind("")
        for item in items:
            for action in item["actions"]:
                with self.subTest(item=item["key"], action=action["label"]):
                    if "post" in action:
                        self.assertEqual({"label", "post", "body", "confirm"}, set(action))
                        rule, _args = routes.match(action["post"], method="POST", return_rule=True)
                        self.assertEqual(auth.ADMIN, auth.need_of(rule.rule, "POST"))
                    else:
                        self.assertRegex(action["address"], "^/[a-z]")
                        self.assertEqual(200, client.get(action["address"].partition("#")[0], follow_redirects=True).status_code)

    def test_what_could_not_be_read_is_said_beside_the_count(self):
        """The accounts file, a held library, the resource records and the installed version: each its own mark, and the
        failed run of a library that was read still counted."""
        self.ran("tarn", "snapshots", job_runs.ERROR, "OSError: the disk is full")
        self.held("meadow.db")
        with open(self.accounts, "wb") as handle:
            handle.write(b"no accounts here" * 512)
        os.remove(os.path.join(self.installed, "current.txt"))
        not_a_folder = os.path.join(self.home.root, "records")
        with open(not_a_folder, "w", encoding="utf-8") as handle:
            handle.write("a file")
        with mock.patch.dict(os.environ, {resource_records.ENV: not_a_folder}), \
                self.assertLogs("tagpup.services", "WARNING"):
            said = self.attention()
        self.assertEqual(["failed:error:tarn:snapshots"], [item["key"] for item in said["items"]])
        self.assertEqual({"meadow", "people asking to join", "resource warnings", "the version installed"},
                         {mark["source"] for mark in said["stale"]})
        self.assertTrue(all(mark["error"] for mark in said["stale"]))


class TheFoldersToReview(WhatWaits):
    """The item's count is what the page its action opens lists, not what the last daily sync counted."""

    def setUp(self):
        super().setUp()
        self.meadow = Library(self.home.library("meadow.db"))
        self.root = os.path.join(self.home.root, "Regattas")
        os.makedirs(self.root)
        self.a_photo_in("meadow.db", self.root)
        self.assertTrue(library_settings.change(self.meadow, {library_settings.ROOTS: self.root}).ok)

        def index_folder(library, subfolders=True):
            """The indexer's first act: the folder recorded as added."""
            def index(folders, report):
                library_actions.record_added(library, [folders] if isinstance(folders, str) else folders, subfolders)
                return Result()
            return index
        indexer = mock.patch("tagpup.runtime.index_folder", side_effect=index_folder)
        indexer.start()
        self.addCleanup(indexer.stop)

    def appears(self, *names):
        for name in names:
            os.makedirs(os.path.join(self.root, name))
            with open(os.path.join(self.root, name, "IMG_0500.jpg"), "wb") as handle:
                handle.write(b"jpeg")

    def titles(self):
        """The folders waiting as the badge says them, the libraries' row, Status's sync and the Faces page's notice
        (/api/sync) saying the same number."""
        titles = [item["title"] for item in self.attention()["items"] if item["key"] == "review:meadow"]
        counts = {"/meadow/api/sync": self.asked(self.here(), "/meadow/api/sync")["review_folders"]}
        for path in ("/api/activity/libraries", "/api/activity/sync"):
            (row,) = [row for row in self.asked(self.here(), path)["libraries"] if row["name"] == "meadow"]
            counts[path] = row["review_folders"]
        for path, count in counts.items():
            self.assertEqual(titles, ["meadow has %d folder%s waiting for review" % (count, "" if count == 1 else "s")]
                             if count else [], path)
        return titles

    def share_asleep(self):
        self.a_share_asleep("meadow.db")
        self.review("meadow", 2)
        quick = mock.patch.object(sync, "FOLDER_WAIT", 0.05)
        quick.start()
        self.addCleanup(quick.stop)

    def settle(self, what, name):
        reply = self.here().post("/meadow/api/sync/review/" + what, json={"folder": os.path.join(self.root, name)})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        return reply.get_json()

    def test_each_folder_included_or_ignored_leaves_the_count_at_once_and_an_undo_brings_it_back(self):
        self.appears("Quayside", "Scans")
        self.assertTrue(self.runtime.sync(self.meadow, apply=True).ok)
        self.assertEqual(["meadow has 2 folders waiting for review"], self.titles())
        self.settle("ignore", "Scans")                            # as the Settings do: no walk since the sync
        self.assertEqual(["meadow has 1 folder waiting for review"], self.titles())
        self.appears("Heats")                                     # since the sync: the page's own walk finds it
        self.assertEqual(2, self.asked(self.here(), "/meadow/api/sync/review")["count"])
        self.assertEqual(["meadow has 2 folders waiting for review"], self.titles())
        for name in ("Quayside", "Heats"):
            self.settle("include", name)
        self.runtime.index_queues.of(self.meadow).wait()
        self.assertEqual([], self.titles())
        self.assertEqual(0, self.asked(self.here(), "/meadow/api/sync/review")["count"], "the page agrees")
        self.appears("Regatta Day")
        self.assertEqual(1, self.asked(self.here(), "/meadow/api/sync/review")["count"])
        ignoring = self.settle("ignore", "Regatta Day")["change"]
        self.assertEqual([], self.titles())
        self.assertTrue(journal.undo(self.meadow, ignoring, apply=True).ok)
        self.assertEqual(["meadow has 1 folder waiting for review"], self.titles())

    def test_a_newer_sync_of_another_process_is_believed_over_this_servers_last_walk(self):
        self.appears("Quayside")
        self.assertEqual(1, self.asked(self.here(), "/meadow/api/sync/review")["count"])
        stored_runs.record_sync(self.meadow.path, stored_runs.stamp(time.time() + 60), True, True,
                                found={"review_folders": 3}, changed={"rows": 0})
        self.assertEqual(["meadow has 3 folders waiting for review"], self.titles())

    def test_opening_the_list_while_its_share_is_away_does_not_say_nothing_waits(self):
        self.share_asleep()
        self.assertEqual(0, self.asked(self.here(), "/meadow/api/sync/review")["count"], "nothing could be looked at")
        self.assertEqual(["meadow has 2 folders waiting for review"], self.titles())

    def test_the_nightly_sync_running_while_its_share_is_asleep_does_not_say_nothing_waits(self):
        self.share_asleep()
        found = self.runtime.sync(self.meadow, apply=True).details["counts"]
        self.assertEqual((1, 0), (found["folders_not_looked_at"], found["review_folders"]), "the sync saw nothing")
        self.assertIsNotNone(stored_runs.newest_sync(db.connect(db.readonly_uri(self.meadow.path), uri=True), whole=True))
        self.assertEqual(["meadow has 2 folders waiting for review"], self.titles())


class TheOverview(WhatWaits):
    def test_the_four_cards_and_what_waits_in_one_reply_that_writes_nothing(self):
        self.a_share_asleep("harbour.db")
        self.person("robin", {"library.db": accounts.VIEWER})
        asker = self.an_asker()
        resource_records.Writer(resources.PROD, "8090").write(
            resource_records.SAMPLE, tree={"pid": 4100, "what": "server"}, tcp={"LISTENING": 6},
            gpu={"used_mb": 3100, "total_mb": 8192}, said=None)
        launcher.say_where({"tagpup": 8090}, status.OLD, "never-said")
        app = self.app(lifecycle=self.lifecycle)
        client, _ = self.signed_in("warden", app=app)
        app.test_client().post("/api/signin", base_url=doors.REMOTE, headers=doors.SIGNED,
                               json={"login": "wren", "password": "not this one", "keep": False})
        before = [self.written(self.home.library(name)) for name in ("library.db", "harbour.db")]

        reply = self.get(client, OVERVIEW)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        self.assertNotIn("never-said", reply.get_data(as_text=True))
        said = reply.get_json()
        self.assertEqual({"attention", "status", "people", "changes", "settings", "unread"}, set(said))
        self.assertEqual(self.get(client, ATTENTION).get_json(), said["attention"], "one count, wherever it is asked")
        card = said["status"]
        self.assertEqual(({"listening": 3, "set": 3}, [], status.OLD, {"used_mb": 3100, "total_mb": 8192}),
                         (card["doors"], card["running"], card["version"]["running"], card["resources"]["card"]))
        self.assertTrue(card["resources"]["limits"])
        self.assertTrue(card["next_sync"])
        people = said["people"]
        self.assertEqual({"Ada Warden", "Wren Holloway", "Robin Holloway"}, {each["name"] for each in people["people"]})
        self.assertNotIn(asker, [each["id"] for each in people["people"]])
        self.assertEqual((1, 1), (people["asking"], people["signed_in"][security.REMOTE_DOOR]))
        self.assertTrue(people["last_failed"]["at"])
        newest = said["changes"]["newest"]
        self.assertEqual(4, len(newest), "a library has more")
        self.assertEqual(sorted((change["latest"] for change in newest), reverse=True), [change["latest"] for change in newest])
        self.assertIn(("harbour", 2, "applied", None),
                      [(change["library"], change["id"], change["status"], change["actor"]) for change in newest])
        self.assertEqual((4, True), (said["settings"]["libraries"], said["settings"]["recording"]))
        self.assertEqual(before, [self.written(self.home.library(name)) for name in ("library.db", "harbour.db")])

    def test_a_write_still_being_made_in_chunks_is_placed_by_its_newest_chunk_as_the_activity_list_has_it(self):
        """Its first chunk is older than another library's change, its latest newer: the card and
        /api/activity/changes put it first (it was under that change, placed by its first)."""
        clock = {"now": "2099-01-01 00:00:01"}
        paths = {}
        for name in ("harbour", "tarn"):
            folder = os.path.join(self.home.root, name + " pictures")
            os.makedirs(folder)
            self.a_photo_in(name + ".db", folder)
            paths[name] = os.path.join(folder, "IMG_0400.jpg")
        with mock.patch.object(file_journal, "_now", lambda: clock["now"]):
            for name, at, group in (("harbour", "2099-01-01 00:00:01", "drain-1"), ("tarn", "2099-01-01 00:00:02", None),
                                    ("harbour", "2099-01-01 00:00:03", "drain-1")):
                clock["now"] = at
                photo_id = db.read_with_connection(self.home.library(name + ".db"), lambda cur: cur.execute(
                    "SELECT id FROM photos ORDER BY id DESC LIMIT 1").fetchone()[0])
                reply = self.here().post("/%s/api/photos/write" % name, json={
                    "op": "tags", "changes": {paths[name]: {"id": photo_id, "add": ["Kites/" + at[-2:]]}},
                    **({"group": group} if group else {})})
                self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        newest = self.asked(self.here(), OVERVIEW)["changes"]["newest"]
        listed = self.asked(self.here(), "/api/activity/changes?what=add to all selected")["changes"]
        self.assertEqual(["harbour", "tarn"], [change["library"] for change in newest[:2]])
        self.assertEqual("2099-01-01 00:00:03", newest[0]["latest"])
        self.assertEqual([(each["library"], each["id"]) for each in listed[:2]],
                         [(each["library"], each["id"]) for each in newest[:2]])

    def test_neither_is_anyone_elses_nor_at_the_public_door(self):
        contributor, _ = self.signed_in("wren")
        phone = self.capped_admin()
        for path in (ATTENTION, OVERVIEW):
            self.assertEqual((403, 404), (self.get(contributor, path).status_code, self.get(phone, path).status_code), path)

    def test_a_card_whose_source_fails_leaves_the_others_and_a_held_library_is_named(self):
        self.held("meadow.db")
        with open(self.accounts, "wb") as handle:
            handle.write(b"no accounts here" * 512)
        with self.assertLogs("tagpup.services", "WARNING"), \
                mock.patch.object(activity, "answering", wraps=activity.answering) as waits:
            said = self.asked(self.here(), OVERVIEW)
        self.assertEqual(1, waits.call_count, "a held library is waited for once a reply")
        self.assertEqual({"error"}, set(said["people"]))
        self.assertEqual(["meadow", "people asking to join"], [mark["source"] for mark in said["attention"]["stale"]])
        self.assertEqual(["meadow"], [each["name"] for each in said["unread"]])
        self.assertEqual({"library", "harbour", "tarn"}, {change["library"] for change in said["changes"]["newest"]})
        self.assertEqual(status.OLD, said["status"]["version"]["installed"])
        self.assertIn("limits", said["status"]["resources"])
        self.assertEqual(4, said["settings"]["libraries"])

    def test_a_library_moved_here_with_its_root_not_placed_leaves_the_others_changes(self):
        """Its History cannot be read until machine_roots.json says where the root is (a home moved to another PC)."""
        folder = os.path.join(self.home.root, "Tarn Pictures")
        os.makedirs(folder)
        self.a_photo_in("tarn.db", folder)
        tarn = Library(self.home.library("tarn.db"))
        placed = roots_service.set_root(tarn, "tarnside", folder, runtimes.machine(), apply=True)
        self.assertTrue(placed.ok, placed.message())
        for ignored in (os.path.join(folder, "Scans"), ""):
            self.assertTrue(library_settings.change(tarn, {library_settings.IGNORED: ignored}).ok)
        os.remove(config.machine_roots_path())
        with self.assertLogs("tagpup.services", "WARNING"):
            changes = self.asked(self.here(), OVERVIEW)["changes"]
        self.assertEqual({"library", "harbour", "meadow"}, {change["library"] for change in changes["newest"]})
        (left_out,) = changes["unread"]
        self.assertEqual("tarn", left_out["name"])
        self.assertIn("tarnside", left_out["error"])


if __name__ == "__main__":
    unittest.main()
