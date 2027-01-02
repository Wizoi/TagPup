"""The admin holds the server's updates, or asks it to check now (Integration, I79; docs/plans/server-install-and-updates.md,
U5c): Status reads what the update check last found (tagpup.deploy.updater.state), and its two buttons start the check
on the server's runner (updater.check_now) and hold or resume updates (updater.hold). Rapid clicks on Check now start one
check; Hold while a release waits for the switch keeps it staged and the check asks nothing; a state missing or half
written is no check yet; a server the host did not start says its updates are installed by hand and refuses both
writes; a viewer, a contributor, another address at this PC's door and the capped admin at the public door are refused
all three. Through Flask's test client, in a home of its own: the installed folder is the test's, the runner a real one
over a registry where the job `updates` is registered, its check a stand-in (GitHub is never asked).
"""
import json
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
import test_the_remote_door as doors  # noqa: E402

from tagpup import launcher  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.deploy import attestation, updater  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.web import activity_routes, auth, security  # noqa: E402

UPDATES, CHECK, HOLD = "/api/activity/updates", "/api/activity/updates/check", "/api/activity/updates/hold"
V1, V2, V3 = "20261220-120000-aaaaaaaa", "20261224-090000-bbbbbbbb", "20261228-090000-cccccccc"
LOCAL = "http://localhost:8090"
#: How long a test waits for the stand-in check's thread, at most (seconds): it ends as soon as it is let go.
ENDS_WITHIN = 10
#: The replies Status's Updates reads, as these routes make them: its page test answers from them.
REPLIES = page_fixtures.path_of("update_replies.json")


def write_state(installed, **state):
    """state.json as the check writes it, by its own writer (launcher.write_json, whole or not at all)."""
    launcher.write_json(os.path.join(installed, updater.UPDATES, updater.STATE), state)


def taken_first(home):
    """The state of a check in a container that took V2 first because V3 needs a newer image, its `passed_over` in the
    words of the check's own judge (attestation.needs_a_newer_image, of an image whose lock the release names not)."""
    lock = os.path.join(home, "image-lock.txt")
    with open(lock, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("flask==3.0.0\n")
    why = attestation.needs_a_newer_image(None, attestation.Image(None, None, None, lock), hashed=True)
    return dict(checked="2026-12-27T10:00:00", running=V1, found=V3, taking=V2, passed_over=why, staged=V2,
                waits_for=updater.WAITS_FOR_SWITCH, failure=None, failures=0)


class AServerThatUpdatesItself(doors.RemoteDoor):
    """A server the host started: its recurring jobs check for updates (the job `updates` registered), in an installed
    folder of the test's; the check a stand-in that waits, while `gate` is clear, until it is let go."""

    def setUp(self):
        super().setUp()
        self.installed = os.path.join(self.home.root, "installed")
        os.makedirs(os.path.join(self.installed, updater.VERSIONS, V2))
        self.enterContext(mock.patch.object(updater, "installed_of", lambda code_root=None: self.installed))
        self.checks = []
        self.gate = threading.Event()
        self.gate.set()
        registry = recurring.Registry()
        recurring.register_updates(registry)
        self.runner = recurring.Runner(lambda: [], registry=registry, given={recurring.UPDATES: self.check})
        self.enterContext(mock.patch.object(activity_routes, "recurring_runner", lambda: self.runner))
        self.admin_client = self.signed_in("warden")[0]

    def check(self, stopping):
        self.checks.append(stopping)
        self.assertTrue(self.gate.wait(ENDS_WITHIN), "the test never let the check go")
        return Result(attempted=1)

    def ended(self):
        """Wait for every check started now to end (Runner.start_job's thread)."""
        for thread in [each for each in threading.enumerate() if each.name == "RunNowThread"]:
            thread.join(ENDS_WITHIN)
            self.assertFalse(thread.is_alive(), "a check never ended")

    def asked(self, path=UPDATES, client=None):
        reply = self.get(client or self.admin_client, path)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        return reply.get_json()

    def post(self, path, body=None, client=None):
        return (client or self.admin_client).post(path, base_url=doors.REMOTE, headers=doors.SIGNED, json=body)

    def held(self):
        return os.path.exists(os.path.join(self.installed, updater.UPDATES, updater.HOLD))


class TheAdminReadsTheUpdateState(AServerThatUpdatesItself):
    def test_the_state_the_last_check_left_and_no_check_yet_when_it_is_missing_or_half_written(self):
        facts = set(activity_routes.UPDATE_FACTS) | {"success", "updates"}
        said = self.asked()
        self.assertEqual(facts, set(said))
        self.assertEqual((True, None, False, False), (said["updates"], said["checked"], said["held"], said["said"]),
                         "no state yet is no check yet")
        os.makedirs(os.path.join(self.installed, updater.UPDATES))
        with open(os.path.join(self.installed, updater.UPDATES, updater.STATE), "w", encoding="utf-8") as handle:
            handle.write('{"checked": "2026-12-27T10:')   # a state cut off as it was written, by a copy or a crash
        self.assertIsNone(self.asked()["checked"], "a half-written state is no check yet")

        failure = "release 20261224-090000-bbbbbbbb: its zip's hash is not the one SHA256SUMS names"
        write_state(self.installed, checked="2026-12-27T10:00:00", running=V1, found=V2, taking=V2, staged=None,
                    waits_for=None, failure=failure, failures=updater.SAY_AFTER, kept_aside="not for the page")
        said = self.asked()
        self.assertEqual(facts, set(said), "only the facts named reach the page")
        self.assertEqual(("2026-12-27T10:00:00", V1, V2, failure, updater.SAY_AFTER, True),
                         (said["checked"], said["running"], said["found"], said["failure"], said["failures"], said["said"]))
        self.assertNotIn(self.home.root, json.dumps(said), "a reply names no folder")

    def test_a_server_the_host_did_not_start_installs_its_updates_by_hand_and_refuses_both_writes(self):
        others = recurring.Registry()   # the owner's installed copy and a checkout: their runner has no job `updates`
        for runner in (None, recurring.Runner(lambda: [], registry=others)):
            with self.subTest(runner=runner), mock.patch.object(activity_routes, "recurring_runner", lambda: runner):
                self.assertEqual({"success": True, "updates": False, "message": activity_routes.BY_HAND}, self.asked())
                for path, body in ((CHECK, None), (HOLD, {"held": True})):
                    reply = self.post(path, body)
                    self.assertEqual((409, activity_routes.BY_HAND), (reply.status_code, reply.get_json()["error"]), path)
        self.assertEqual(([], False), (self.checks, self.held()), "a refused write wrote nothing")


class TheAdminChecksNow(AServerThatUpdatesItself):
    def test_rapid_clicks_on_check_now_start_one_check(self):
        self.gate.clear()
        first = self.post(CHECK)
        self.assertEqual((200, True), (first.status_code, first.get_json()["started"]))
        for _ in range(3):   # the clicks of an impatient admin, or a second tab, while the check runs
            again = self.post(CHECK).get_json()
            self.assertEqual((False, False, recurring.said("running")), (again["success"], again["started"], again["why"]))
        self.gate.set()
        self.ended()
        self.assertEqual(1, len(self.checks), "one check for four clicks")
        self.assertTrue(self.post(CHECK).get_json()["started"], "once it has ended, Check now starts another")
        self.ended()
        self.assertEqual(2, len(self.checks))


class TheAdminHoldsUpdates(AServerThatUpdatesItself):
    def test_held_while_a_release_waits_for_the_switch_it_stays_staged_and_the_check_asks_nothing(self):
        write_state(self.installed, checked="2026-12-27T10:00:00", running=V1, found=V2, taking=V2, staged=V2,
                    waits_for=updater.WAITS_FOR_SWITCH, failure=None, failures=0)
        reply = self.post(HOLD, {"held": True})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        said = reply.get_json()
        self.assertEqual((True, 1, V2), (said["held"], said["changed"], said["staged"]))
        self.assertEqual((True, 0), (self.post(HOLD, {"held": True}).get_json()["held"],
                                     self.post(HOLD, {"held": True}).get_json()["changed"]), "held already: nothing changed")

        asked = []
        result = updater.check(self.installed, self.home.root, V1, get=lambda *a, **k: asked.append(a),
                               run=lambda *a, **k: asked.append(a), starts=lambda *a: asked.append(a))
        self.assertEqual(([], 0), (asked, result.changed), "a held check asks GitHub nothing and stages nothing")
        said = self.asked()
        self.assertEqual((V2, updater.WAITS_FOR_HOLD, True), (said["staged"], said["waits_for"], said["held"]))

        said = self.post(HOLD, {"held": False}).get_json()
        self.assertEqual((False, 1, V2), (said["held"], said["changed"], said["staged"]))
        self.assertEqual(updater.WAITS_FOR_SWITCH, said["waits_for"],
                         "after Resume, before any check, the card does not go on saying the hold it lifted")
        self.assertEqual("2026-12-27T10:00:00", said["checked"], "a held check looked for nothing: not a last check")
        self.assertFalse(self.held())

    def test_hold_pressed_while_a_release_is_staged_says_at_once_what_it_waits_for(self):
        write_state(self.installed, checked="2026-12-27T10:00:00", running=V1, found=V2, taking=V2, staged=V2,
                    waits_for=updater.WAITS_FOR_SWITCH, failure=None, failures=0)
        said = self.post(HOLD, {"held": True}).get_json()
        self.assertEqual(updater.WAITS_FOR_HOLD, said["waits_for"], "no check has run since the press")

    def test_who_held_or_resumed_and_at_which_door_is_logged_once_for_each_change(self):
        with self.assertLogs("tagpup.web.activity_routes", "INFO") as logged:
            self.post(HOLD, {"held": True})
            self.post(HOLD, {"held": True})   # held already: nobody changed anything
            self.post(HOLD, {"held": False})
        self.assertEqual(["Updates held by warden at the %s door." % security.REMOTE_DOOR,
                          "Updates resumed by warden at the %s door." % security.REMOTE_DOOR],
                         [record.getMessage() for record in logged.records])

    def test_hold_takes_true_or_false_only(self):
        for body in ({"held": "yes"}, {"held": 1}, {"held": None}, {}, [True], None):
            with self.subTest(body=body):
                reply = self.post(HOLD, body)
                self.assertEqual(400, reply.status_code)
        self.assertFalse(self.held(), "a refused hold wrote nothing")

    def test_a_hold_that_cannot_be_written_says_so_naming_no_folder(self):
        with open(os.path.join(self.installed, updater.UPDATES), "w", encoding="utf-8") as handle:
            handle.write("a file where the updates folder goes")
        with self.assertLogs("tagpup.web.activity_routes", "WARNING"):
            reply = self.post(HOLD, {"held": True})
        self.assertEqual(503, reply.status_code)
        self.assertNotIn(self.home.root, reply.get_data(as_text=True))
        self.assertNotIn("installed", reply.get_data(as_text=True))


class RepliesForThePage(AServerThatUpdatesItself):
    def test_the_replies_status_reads_as_the_routes_make_them(self):
        """tests/frontend/status-updates.test.mjs answers from these: no field of a reply is spelt by hand there."""
        replies = {}
        with mock.patch.object(activity_routes, "recurring_runner", lambda: None):
            replies["by_hand"] = self.asked()
        replies["no_check_yet"] = self.asked()
        staged = dict(checked="2026-12-27T10:00:00", running=V1, found=V2, taking=V2, staged=V2,
                      waits_for=updater.WAITS_FOR_SWITCH, failure=None, failures=0)
        write_state(self.installed, **staged)
        replies["staged"] = self.asked()
        write_state(self.installed, **dict(staged, staged=None, waits_for=None, failures=updater.SAY_AFTER,
                                           failure="the release source did not answer: timed out"))
        replies["failing"] = self.asked()
        write_state(self.installed, **taken_first(self.home.root))
        replies["taken_first"] = self.asked()
        write_state(self.installed, **staged)
        self.gate.clear()
        replies["check_started"] = self.post(CHECK).get_json()
        replies["check_running"] = self.post(CHECK).get_json()
        self.gate.set()
        self.ended()
        replies["held"] = self.post(HOLD, {"held": True}).get_json()
        updater.check(self.installed, self.home.root, V1)   # the ten-minute check, held
        replies["resumed"] = self.post(HOLD, {"held": False}).get_json()
        page_fixtures.hold_to(self, REPLIES, json.dumps(replies, indent=1, sort_keys=True) + "\n",
                              "tests.test_the_admin_holds_or_checks_for_updates", "Status's Updates")


class OnlyTheAdminAtThisPCOrThePrivateDoor(AServerThatUpdatesItself):
    def test_a_viewer_a_contributor_another_address_and_the_public_door_are_refused_all_three(self):
        self.person("robin", {"library.db": accounts.CONTRIBUTOR})
        app = self.app()
        for login in ("wren", "robin"):
            client = self.signed_in(login, app=app)[0]
            for path, method in ((UPDATES, "GET"), (CHECK, "POST"), (HOLD, "POST")):
                with self.subTest(login=login, path=path):
                    reply = self.get(client, path) if method == "GET" else self.post(path, {"held": True}, client=client)
                    self.assertEqual((403, auth.NOT_YOUR_ROLE), (reply.status_code, reply.get_json()["error"]))
        public = self.capped_admin()
        for path, method in ((UPDATES, "GET"), (CHECK, "POST"), (HOLD, "POST")):
            reply = self.get(public, path) if method == "GET" else self.post(path, {"held": True}, client=public)
            self.assertEqual(404, reply.status_code, path)
        here = self.app(door=security.LOCAL_DOOR).test_client()
        elsewhere = {"REMOTE_ADDR": "192.168.1.20"}
        self.assertEqual(403, here.get(UPDATES, base_url=LOCAL, environ_base=elsewhere).status_code)
        for path in (CHECK, HOLD):
            reply = here.post(path, base_url=LOCAL, environ_base=elsewhere, headers=doors.SIGNED, json={"held": True})
            self.assertEqual(403, reply.status_code, path)
        self.assertEqual(([], False), (self.checks, self.held()), "a refused write wrote nothing")
        self.assertTrue(self.asked(client=self.signed_in("warden", app=app)[0])["updates"], "the admin is answered")
        self.assertTrue(here.get(UPDATES, base_url=LOCAL).get_json()["updates"], "and this PC")


if __name__ == "__main__":
    unittest.main()
