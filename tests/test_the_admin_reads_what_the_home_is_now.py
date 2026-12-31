"""The admin opens Status while an update is handing over, one library is held by another process and one library's share
is asleep (Integration, I63; docs/plans/admin-redesign.md, AR2): /api/activity/home and /api/activity/libraries answer
at once, say which version runs and which is installed, and name what did not answer; nothing is written by looking.
Through Flask's test client, in a home of its own; the installed app's folder is the test's too.
"""
import logging
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_remote_door as doors  # noqa: E402
from test_a_library_from_a_newer_tagpup import make_newer  # noqa: E402

from tagpup import launcher  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import shares  # noqa: E402
from tagpup.services import accounts, alerts, home_status, public_door  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402
from tagpup.store import db, schema, snapshots  # noqa: E402
from tagpup.web import auth, security  # noqa: E402
from tagpup.web import lifecycle as lifecycles  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402

OLD, NEW = "20261220-120000-aaaaaaaa", "20261224-090000-bbbbbbbb"
OPEN = "open.example.org"
HOME, LIBRARIES = "/api/activity/home", "/api/activity/libraries"
LAST = {"at": "2026-12-20 12:01:02", "seconds": 14.2, "old": "20261218-080000-cccccccc", "new": OLD}


class AHomeBeingUpdated(doors.RemoteDoor):
    """The home of a server at OLD beside an installed NEW, one of whose libraries can be held or its share put to sleep."""

    def setUp(self):
        super().setUp()
        named = mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": "%s,%s" % (doors.HOST, OPEN),
                                             "TAGPUP_PUBLIC_HOST": OPEN, "TAGPUP_ALLOWED_HOSTS": "den.example.org"})
        named.start()
        self.addCleanup(named.stop)
        self.installed = os.path.join(self.home.root, "installed")
        for version in (OLD, NEW):
            os.makedirs(os.path.join(self.installed, "versions", version))
        with open(os.path.join(self.installed, "current.txt"), "w", encoding="utf-8") as handle:
            handle.write(NEW)
        installed = mock.patch.object(launcher, "default_installed", lambda: self.installed)
        installed.start()
        self.addCleanup(installed.stop)
        quick = mock.patch.object(home_status, "LOOK_WAIT", 0.05)
        quick.start()
        self.addCleanup(quick.stop)
        self.work = []           # what the server has under way: an update waits for it
        self.lifecycle = Lifecycle(version=OLD, work=lambda: self.work, runtime=self.runtime)

    def here(self):
        """This PC's own door, no sign-in."""
        return self.app(door=security.LOCAL_DOOR, lifecycle=self.lifecycle).test_client()

    def asked(self, client, path):
        reply = client.get(path)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        return reply.get_json()

    def another_server(self, port, version, alive=True):
        """The record of a server beside this one: a living process's (this test's parent), or one whose process is gone."""
        pid = os.getppid()
        launcher.write_json(launcher.record_path(port), {
            "pid": pid, "started": processes.started(pid) if alive else 1, "ports": {"tagpup": port}, "version": version,
            "token": "never-said"})

    def held(self, name):
        """The library `name`, held whole by another connection until the test ends."""
        holder = db.connect(self.home.library(name))
        self.addCleanup(holder.close)
        holder.execute("PRAGMA locking_mode=EXCLUSIVE")
        holder.execute("BEGIN EXCLUSIVE")
        return holder

    def a_share_asleep(self, *names):
        """The root of each library of `names`, on one share that does not answer until the test ends or sets `awake`."""
        share = os.path.join(self.home.root, "NAS", "Pictures")
        os.makedirs(share)
        for name in names:
            library_settings.change(Library(self.home.library(name)), {"library.roots": share})
        self.awake = False
        shares.forget()
        self.addCleanup(shares.forget)

        drive = os.path.splitdrive(share)[0] + os.sep     # the share's own root, asked whether it answers

        def under(path):
            return str(path) == drive or os.path.normcase(str(path)).startswith(os.path.normcase(share))
        isdir, exists = os.path.isdir, os.path.exists
        for owner, asked, answer in ((os.path, "isdir", lambda path: (self.awake or not under(path)) and isdir(path)),
                                     (os.path, "exists", lambda path: (self.awake or not under(path)) and exists(path)),
                                     (shares, "on_a_network_drive", under)):
            patcher = mock.patch.object(owner, asked, answer)
            patcher.start()
            self.addCleanup(patcher.stop)
        return share

    @staticmethod
    def written(path):
        """What a look must leave as it was: the journal's length, the settings and the schema."""
        return db.read_with_connection(path, lambda cur: (
            cur.execute("SELECT COUNT(*) FROM changes").fetchone()[0],
            cur.execute("SELECT * FROM settings ORDER BY 1").fetchall(),
            cur.execute("SELECT version FROM schema_version ORDER BY 1").fetchall()))


class TheAdminOpensStatus(AHomeBeingUpdated):
    def test_while_an_update_hands_over_one_library_is_held_and_ones_share_is_asleep(self):
        for name in ("harbour.db", "tarn.db"):
            library_actions.create(self.home.library(name))
        conn = db.connect(self.home.library("tarn.db"))       # one step behind, as a library not opened since an update
        conn.execute("DELETE FROM schema_version WHERE version = ?", (schema.LATEST,))
        conn.commit()
        conn.close()
        snapshots.take(self.library.path)
        share = self.a_share_asleep("harbour.db")
        looked_at = [self.home.library(name) for name in ("library.db", "harbour.db", "tarn.db")]
        before = [self.written(path) for path in looked_at]
        launcher.write_json(os.path.join(self.installed, launcher.LAST_HAND_OVER), LAST)
        launcher.say_where({"tagpup": 8090}, OLD, "never-said")
        self.another_server(8190, NEW)
        app = self.app(lifecycle=self.lifecycle)
        client, _ = self.signed_in("warden", app=app)
        self.signed_in("wren", app=app)
        self.held("meadow.db")
        self.work.append(lifecycles.Work(lifecycles.INDEX, None, "an index of 3 photos"))

        said = self.get(client, HOME)
        self.assertEqual(200, said.status_code, said.get_data(as_text=True)[:300])
        self.assertNotIn("never-said", said.get_data(as_text=True), "a launcher's token")
        said = said.get_json()
        version = said["version"]
        self.assertEqual((OLD, NEW, os.getpid(), LAST),
                         tuple(version[key] for key in ("running", "installed", "pid", "last_hand_over")))
        self.assertEqual({"to": NEW, "busy": ["an index of 3 photos"],
                          "others": [{"version": NEW, "pid": os.getppid(), "port": 8190}]}, version["hand_over"])
        self.assertEqual((schema.LATEST, ["tarn"], ["meadow"]),
                         (version["migrations"]["latest"], [each["name"] for each in version["migrations"]["waiting"]],
                          [each["name"] for each in version["migrations"]["unread"]]))
        self.assertEqual([("this-pc", "127.0.0.1:8090", ["den.example.org"], True, None),
                          ("private", doors.HOST, [], True, 2), ("public", OPEN, [], True, 0)],
                         [tuple(door[key] for key in ("door", "address", "names", "listening", "sessions"))
                          for door in said["doors"]])

        reply = self.get(client, LIBRARIES)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        rows = {row["name"]: row for row in reply.get_json()["libraries"]}
        self.assertEqual({"harbour", "library", "meadow", "tarn"}, set(rows))
        self.assertEqual({"name", "error", "database"}, set(rows["meadow"]), "held: said, with no count made up")
        self.assertIn("locked", rows["meadow"]["error"])
        (root,) = rows["harbour"]["roots"]
        self.assertEqual((share, False, False), (root["path"], root["there"], root["answering"]))
        self.assertTrue(root["away_since"])
        mine = rows["library"]
        self.assertEqual((None, 1, {"version": schema.LATEST, "pending": 0}, []),
                         tuple(mine[key] for key in ("error", "photos", "schema", "needs")))
        self.assertNotIn("running", mine, "what runs is Now's, one read model: no second copy per library")
        self.assertEqual(1, rows["tarn"]["schema"]["pending"])
        self.assertGreater(mine["snapshots"]["kept"], 0)
        self.assertTrue(mine["snapshots"]["last"])
        self.assertEqual(before, [self.written(path) for path in looked_at], "looking wrote something")

    def test_after_going_back_to_an_older_version_a_library_the_newer_one_migrated_is_said_to_be_refused(self):
        """And one from below the baseline: never "nothing waiting", as if it were current."""
        for name in ("harbour.db", "tarn.db"):
            library_actions.create(self.home.library(name))
        make_newer(self.home.library("harbour.db"))
        conn = db.connect(self.home.library("tarn.db"))
        conn.execute("DELETE FROM schema_version")
        conn.execute("INSERT INTO schema_version (version, name, applied_at) VALUES (?, 'an old step', '2026-01-01')",
                     (schema.BASELINE - 1,))
        conn.commit()
        conn.close()
        said = {name: schema.newer_problem(self.home.library(name + ".db")) for name in ("harbour", "tarn")}
        client = self.here()
        migrations = self.asked(client, HOME)["version"]["migrations"]
        self.assertEqual([{"name": "harbour", "version": schema.LATEST + 1, "error": said["harbour"]},
                          {"name": "tarn", "version": schema.BASELINE - 1, "error": said["tarn"]}], migrations["refused"])
        self.assertEqual(([], []), (migrations["waiting"], migrations["unread"]))
        rows = {row["name"]: row for row in self.asked(client, LIBRARIES)["libraries"]}
        for name, sentence in said.items():
            self.assertEqual(({"name", "error", "schema", "database"}, sentence), (set(rows[name]), rows[name]["error"]))
        self.assertIsNone(rows["library"]["error"])

    def test_the_admin_who_set_phone_alerts_is_told_set_and_never_where_they_go(self):
        server, topic = "https://alerts.example.net", "meadow-lark-0412"
        data = self.home.data
        self.assertEqual(1, alerts.save(data, server, topic).changed)
        client = self.signed_in("warden", app=self.app(lifecycle=self.lifecycle))[0]
        with self.assertLogs(level="DEBUG") as log:
            logging.getLogger("tagpup").debug("read")
            reply = self.get(client, HOME)
        self.assertEqual(200, reply.status_code)
        self.assertEqual("set", reply.get_json()["phone_alerts"])
        said = reply.get_data(as_text=True) + " ".join(log.output)
        for secret in ("alerts.example.net", topic):
            self.assertNotIn(secret, said)

    def test_the_public_address_is_said_with_whether_this_request_may_switch_it(self):
        client = self.here()
        self.assertEqual({"closed": False, "may_switch": True}, self.asked(client, HOME)["public_address"])
        for how in ({"headers": {"X-Forwarded-For": "203.0.113.7"}}, {"base_url": "http://den.example.org"}):
            with self.subTest(**how):
                said = client.get(HOME, **how).get_json()["public_address"]
                self.assertEqual({"closed": False, "may_switch": False}, said)
        admin = self.signed_in("warden", app=self.app(lifecycle=self.lifecycle))[0]
        self.assertTrue(self.get(admin, HOME).get_json()["public_address"]["may_switch"])

        with mock.patch.dict(os.environ, {"TAGPUP_PUBLIC_HOST": ""}):
            self.assertIsNone(self.asked(client, HOME)["public_address"], "no public address, no line")
        switch, stat = public_door.file_in(self.home.data), os.stat

        def denied(path, *args, **kwargs):
            if os.fspath(path) == switch:
                raise PermissionError("denied")
            return stat(path, *args, **kwargs)
        with mock.patch.object(os, "stat", denied):
            self.assertTrue(self.asked(client, HOME)["public_address"]["closed"], "unread is closed")

    def test_only_the_admin_at_this_pc_or_the_private_door(self):
        self.person("robin", {"library.db": accounts.CONTRIBUTOR})
        app = self.app()
        for login in ("wren", "robin"):
            client = self.signed_in(login, app=app)[0]
            for path in (HOME, LIBRARIES):
                with self.subTest(login=login, path=path):
                    reply = self.get(client, path)
                    self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]))
        public = self.capped_admin()
        for path in (HOME, LIBRARIES):
            self.assertEqual(404, self.get(public, path).status_code, path)

    def test_with_nothing_under_way_and_a_record_left_by_a_server_that_is_gone(self):
        """No record of this server's, one of a process gone, and a checkout's living one: no door listens on their word,
        and no hand-over is made of them."""
        self.another_server(8090, OLD, alive=False)
        self.another_server(8190, None)
        with open(os.path.join(self.installed, "current.txt"), "w", encoding="utf-8") as handle:
            handle.write(OLD)
        said = self.asked(self.here(), HOME)
        self.assertEqual({False}, {door["listening"] for door in said["doors"]})
        self.assertIsNone(said["doors"][0]["address"])
        self.assertEqual((None, None), (said["version"]["hand_over"], said["version"]["last_hand_over"]))

    def test_a_server_run_from_a_checkout_beside_the_installed_one_hands_nothing_over(self):
        self.another_server(8190, NEW)
        self.lifecycle = Lifecycle(version=None, work=lambda: self.work, runtime=self.runtime)
        version = self.asked(self.here(), HOME)["version"]
        self.assertEqual((None, NEW, None), (version["running"], version["installed"], version["hand_over"]))

    def test_the_accounts_file_unread_is_said_beside_its_doors_and_the_rest_is_answered(self):
        with open(self.accounts, "wb") as handle:
            handle.write(b"no accounts here" * 512)
        with self.assertLogs("tagpup.services.home_status", "WARNING"):
            said = self.asked(self.here(), HOME)
        self.assertEqual([None, {"error"}, {"error"}],
                         [door["sessions"] and set(door["sessions"]) for door in said["doors"]])
        self.assertEqual(NEW, said["version"]["installed"])
        self.assertEqual((snapshots.KEEP, "code"),
                         tuple(said["fixed"]["snapshots_kept"][key] for key in ("value", "set_in")))

    def test_one_part_whose_source_fails_leaves_the_others(self):
        with mock.patch.object(launcher, "last_hand_over", side_effect=OSError("held")), \
                self.assertLogs("tagpup.services.home_status", "WARNING"):
            said = self.asked(self.here(), HOME)
        self.assertEqual({"error": "held"}, said["version"])
        self.assertEqual(3, len(said["doors"]))
        self.assertEqual("installer", said["fixed"]["libraries_folder"]["set_in"])


if __name__ == "__main__":
    unittest.main()
