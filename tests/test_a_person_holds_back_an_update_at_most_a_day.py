"""I97: an update nobody started waits only for a person, and for a person at most a day (Integration; docs/plans/
door-hardening.md, DH1). A security fix is staged by the real update check (the stand-ins of
tests/test_the_server_stages_a_newer_release.py) while the server answers at the public address through its real door
(tests/test_the_remote_door.py's accounts and libraries, each test in a home of its own): a visitor whose made-up session
cookie asks every ten seconds holds back no update; a guest's drop upload still arriving mid-chunk is not waited for,
the switch's end cuts it; a relative signed in and looking at photos holds it back, across a restart of the server and a newer release
published meanwhile, and a day after the switch was first held back it switches anyway: the request they have in flight
is waited for, and cut only if it does not end. A day in which the admin held updates is not a day a person held one
back, and a request the Door has not named yet is waited for too. Fictional names only.
"""
import datetime
import io
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_server_stages_a_newer_release as staging  # noqa: E402
from test_the_remote_door import HOST, REMOTE, SIGNED, RemoteDoor  # noqa: E402

from tagpup import launcher  # noqa: E402
from tagpup.core import serving  # noqa: E402
from tagpup.deploy import updater  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.store import gather  # noqa: E402
from tagpup.web import auth, security  # noqa: E402
from tagpup.web import lifecycle as lifecycles  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402

RUNNING, V2, V3 = staging.RUNNING, staging.V2, staging.V3
LOCAL = "http://localhost"
PHONE = {"X-Forwarded-For": "203.0.113.40", "X-TagPup": "1"}
#: When the switch was first held back, on the wall clock the switch keeps its record in.
DAY_ONE = time.mktime((2026, 12, 30, 9, 0, 0, 0, 0, -1))


class Arriving(io.BytesIO):
    """A request's body still arriving: each read waits until `go`."""

    def __init__(self, data):
        super().__init__(data)
        self.go, self.reading = threading.Event(), threading.Event()

    def _arrives(self):
        self.reading.set()
        self.go.wait(30)

    def read(self, *size):
        self._arrives()
        return super().read(*size)

    def readinto(self, buffer):
        self._arrives()
        return super().readinto(buffer)


class APersonHoldsBackAnUpdateAtMostADay(RemoteDoor):
    def setUp(self):
        self.github = staging.TheServerStagesANewerRelease()   # its GitHub, gh, uv and --check, in a home of its own
        self.github.setUp()
        self.addCleanup(self.github.doCleanups)
        super().setUp()   # the server's own home: its libraries and accounts
        self.installed = self.github.installed
        os.makedirs(self.installed)
        serving.write_current(self.installed, RUNNING)   # as the host started it
        updater.STAGED.clear()
        self.addCleanup(updater.STAGED.clear)
        self.github.publish(V2)
        self.assertEqual(1, self.github.check().changed, "the security fix is staged")
        self.since_start, self.wall, self.ended = 0.0, DAY_ONE, []
        self.started()

    def started(self):
        """The server, as the host starts it: one lifecycle, its public address and this PC's door, and its switch."""
        self.lifecycle = Lifecycle(version=RUNNING, runtime=self.runtime,
                                   clock=lambda: time.monotonic() + self.since_start)
        self.public = self.app(public=True, lifecycle=self.lifecycle)
        self.local = self.app(door=security.LOCAL_DOOR, lifecycle=self.lifecycle)
        self.switch = updater.Switch(self.installed, self.home.root, RUNNING, self.lifecycle.drain_unattended,
                                     self.lifecycle.resume, self.lifecycle.end_drained,
                                     lambda: self.ended.append(RUNNING), threading.Event(), clock=lambda: self.wall)

    def later(self, seconds):
        self.since_start += seconds
        self.wall += seconds

    def current(self):
        return serving.read_current(self.installed)

    def in_flight(self, call, body):
        """`call()` on a thread of its own, its body arriving: once the server reads it, the request is in flight past
        the door, its person named."""
        thread = threading.Thread(target=call, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 30)
        self.addCleanup(body.go.set)
        self.assertTrue(body.reading.wait(30), "the request reached its route")
        return thread

    def test_a_visitor_with_a_made_up_cookie_every_ten_seconds_holds_back_no_update(self):
        visitor = self.public.test_client()
        visitor.set_cookie(auth.COOKIE, "a-cookie-of-its-own-making", domain=HOST, secure=True)
        for _ in range(6):
            self.later(10)
            self.assertEqual(401, self.get(visitor, "/library/api/tags").status_code)
        self.assertFalse(self.switch.once(), "switched: a request no person made is nobody using the app")
        self.assertEqual((V2, [RUNNING]), (self.current(), self.ended))

    def test_a_guest_s_drop_upload_arriving_mid_chunk_is_not_waited_for_and_is_cut_by_the_end(self):
        gathering = gather.write(gather.file_in(self.home.data), lambda conn: gather.add_gathering(
            conn, "library.db", "Events/Harbour regatta", "2026-07-04T15:00:00Z", "2026-07-04T23:00:00Z",
            "America/Chicago", ("drop",), self.admin, "2026-07-01T09:00:00Z"))
        closes = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        made = self.local.test_client().post("/api/drop/make", base_url=LOCAL, headers=SIGNED,
                                             json={"gathering": gathering, "closes_at": closes}).get_json()
        guest_phone = self.public.test_client()

        def ask(rest, **kwargs):
            reply = guest_phone.post("/s/%s/drop/%s" % (made["token"], rest), base_url=REMOTE, headers=PHONE, **kwargs)
            self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
            return reply.get_json()
        ask("passcode", json={"passcode": made["passcode"]})
        guest = ask("guest", json={"name": "Marisol Penhallow"})["guest"]
        upload = ask("upload", json={"guest": guest, "name": "regatta.jpg", "size": 4096})["upload"]
        self.later(launcher.QUIET + 1)   # the owner made the link at this PC a while ago: a quiet moment since
        body = Arriving(b"\xff" * 1024)
        self.in_flight(lambda: guest_phone.post(
            "/s/%s/drop/chunk?upload=%s&offset=0" % (made["token"], upload), base_url=REMOTE, headers=PHONE,
            input_stream=body, content_type="text/plain"), body)
        self.assertFalse(self.switch.once(), "switched beside the guest's chunk: nobody signed in waits for it")
        self.assertEqual((V2, [RUNNING], 1), (self.current(), self.ended, self.lifecycle.status()["requests"]),
                         "the chunk still in flight as the server ends: its end cuts it, and the guest sends it again")

    def relative_using_the_app(self):
        relative, _ = self.signed_in("wren", app=self.public)
        self.assertEqual(200, self.get(relative, "/library/api/tags").status_code)
        return relative

    def held_back(self, relative, seconds):
        """The relative goes on looking at photos for `seconds`, the switch refused every half hour of it."""
        for _ in range(int(seconds // 1800)):
            self.later(1800)
            self.assertEqual(200, self.get(relative, "/library/api/tags").status_code)
            self.assertTrue(self.switch.once(), "still held back")

    def saving(self, relative):
        """The relative's save, its body still arriving: (its body, its thread, the replies it got)."""
        body, replies = Arriving(b'{"name": "Harbour days"}'), []
        thread = self.in_flight(lambda: replies.append(relative.post(
            "/library/api/collections/create", base_url=REMOTE, headers=SIGNED, input_stream=body,
            content_type="application/json", buffered=True)), body)
        return body, thread, replies

    def record(self):
        return updater.state(self.installed)["switch"]

    def test_a_relative_looking_at_photos_holds_it_back_across_a_restart_and_a_day_later_it_switches_anyway(self):
        relative = self.relative_using_the_app()
        token = relative.get_cookie(auth.COOKIE, domain=HOST).value
        self.assertTrue(self.switch.once(), "held back: somebody is using the app")
        self.assertEqual((RUNNING, True), (self.current(), self.lifecycle.status()["taking_work"]))
        self.assertEqual(DAY_ONE, self.record()[updater.DEFERRED])

        self.held_back(relative, 12 * 3600)
        self.github.publish(V3)
        self.assertEqual(1, self.github.check().changed, "a newer release is staged half way through the day")
        self.assertEqual(DAY_ONE, self.record()[updater.DEFERRED], "a newer release does not start the day again")

        self.started()   # the server restarted: the switch's record is the state's file
        relative = self.public.test_client()
        relative.set_cookie(auth.COOKIE, token, domain=HOST, secure=True)
        self.held_back(relative, 12 * 3600 - 1800)
        self.assertEqual(DAY_ONE, self.record()[updater.DEFERRED], "the restart kept when it was first held back")

        self.later(1800)
        self.assertEqual(200, self.get(relative, "/library/api/tags").status_code)
        self.saving(relative)
        with mock.patch.object(lifecycles, "DRAIN_SECONDS", 1):   # the drain's wait for what is in flight, kept short
            self.assertFalse(self.switch.once(), "a day after it was first held back it switches anyway")
        self.assertEqual((V3, [RUNNING], 1), (self.current(), self.ended, self.lifecycle.status()["requests"]),
                         "a request that does not end is cut by the end")
        found = updater.state(self.installed)
        self.assertEqual((None, None), (found.get("staged"), found.get("switch")), "the switch cleared its record")

    def test_past_the_day_a_save_in_flight_is_waited_for_before_the_server_ends(self):
        relative = self.relative_using_the_app()
        self.assertTrue(self.switch.once())
        self.held_back(relative, 24 * 3600 - 1800)
        self.later(1800)
        body, thread, replies = self.saving(relative)
        arrives = threading.Timer(0.5, body.go.set)
        arrives.start()
        self.addCleanup(arrives.cancel)
        self.assertFalse(self.switch.once())
        self.assertEqual((V2, [RUNNING], 0), (self.current(), self.ended, self.lifecycle.status()["requests"]),
                         "the save ended before the server did")
        thread.join(30)
        self.assertEqual([200], [reply.status_code for reply in replies])

    def test_a_day_in_which_the_admin_held_updates_is_not_a_day_a_person_held_one_back(self):
        relative = self.relative_using_the_app()
        self.assertTrue(self.switch.once(), "refused once: somebody is using the app")
        updater.hold(self.installed, True)
        self.later(26 * 3600)
        self.assertFalse(self.switch.once(), "held: nothing asked")
        updater.hold(self.installed, False)
        self.assertEqual(200, self.get(relative, "/library/api/tags").status_code)
        self.saving(relative)
        with mock.patch.object(lifecycles, "DRAIN_SECONDS", 1):
            self.assertTrue(self.switch.once(), "nothing is cut: the person held it back seconds, not a day")
        self.assertEqual((RUNNING, [], 1), (self.current(), self.ended, self.lifecycle.status()["requests"]))
        self.assertEqual(DAY_ONE + 26 * 3600, self.record()[updater.DEFERRED], "the day starts again")

    def test_a_person_s_request_the_door_has_not_named_yet_is_waited_for(self):
        relative = self.relative_using_the_app()
        self.later(launcher.QUIET + 1)
        reading, go, session = threading.Event(), threading.Event(), accounts.session

        def slow_session(*args, **kwargs):
            reading.set()
            go.wait(30)
            return session(*args, **kwargs)
        replies = []
        with mock.patch.object(accounts, "session", slow_session):
            thread = threading.Thread(target=lambda: replies.append(self.get(relative, "/library/api/tags", buffered=True)),
                                      daemon=True)
            thread.start()
            self.addCleanup(thread.join, 30)
            self.addCleanup(go.set)
            self.assertTrue(reading.wait(30), "the request is counted in, its person not yet named")
            named = threading.Timer(0.5, go.set)
            named.start()
            self.addCleanup(named.cancel)
            self.assertFalse(self.switch.once())
            self.assertEqual(0, self.lifecycle.status()["requests"], "it ended before the server did")
            thread.join(30)
        self.assertEqual([200], [reply.status_code for reply in replies])


if __name__ == "__main__":
    unittest.main()
