"""The owner's phone hears that the public address went dark (I115; docs/plans/door-hardening.md, DH11).

The PC changes Windows sessions and the node that serves the public address stops: the phone hears of it once, after the
third look, and again only after the address has answered. An address that answers, one the owner closed and an install
with no public address are never told.

The public address and ntfy are stood in for where TagPup asks them (tagpup.services.https_json.ask); the watch is wired
as the server's start wires it (tagpup_web.public_address_looks). The names are made up; no request leaves the test.
"""
import logging
import os
import sys
import threading
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import own_home  # noqa: E402

import tagpup_web  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup import logs, resource_records  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.jobs import resource_watch  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, alerts, https_json, public_door, resource_health  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

PUBLIC = "photos.example.org"
NTFY, TOPIC = "https://alerts.example.net", "meadow-lark-0412"
WAIT = 30   # seconds the watch's thread is given to reach the alert, its first whole look among them


class Internet:
    """What https_json.ask reaches: the public address (answering, or not) and ntfy, each message kept."""

    def __init__(self):
        self.up, self.asked, self.told = True, [], []
        self.changed = threading.Condition()

    def ask(self, url, body=None, timeout=None, **_rest):
        with self.changed:
            if url.startswith(NTFY):
                self.told.append(body["message"])
            else:
                self.asked.append(url)
            self.changed.notify_all()
        if url.startswith(NTFY) or self.up:
            return 200, None
        raise Unavailable("%s did not answer (URLError)" % PUBLIC)


class ThePublicAddressGoesDark(unittest.TestCase):
    def setUp(self):
        own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": PUBLIC, "TAGPUP_PUBLIC_HOST": PUBLIC}))
        self.net = Internet()
        self.enterContext(mock.patch.object(https_json, "ask", self.net.ask))
        self.queued = []   # what was told, at once: the sender's own thread is DH4's scenario
        self.enterContext(mock.patch.object(alerts, "tell", lambda kind, n=None: self.queued.append(kind) or True))

    def watch(self, **timings):
        return resource_watch.Watch(resource_records.Writer("prod", "8090"), ports=[], work=list,
                                    card_use=lambda: {"said": None}, card_holder=lambda: None,
                                    card_turns=lambda listener: lambda: None,
                                    **tagpup_web.public_address_looks(), **timings)

    def look(self, watch, up, times=1):
        self.net.up = up
        for _ in range(times):
            watch._public_looked()

    def test_one_alert_after_the_third_look_and_another_only_after_it_has_answered(self):
        watch = self.watch()
        self.look(watch, up=True, times=5)
        self.assertEqual([], self.queued, "an address that answers is never told")
        self.look(watch, up=False, times=2)
        self.assertEqual([], self.queued, "two looks unanswered are not yet told")
        self.look(watch, up=True)
        self.look(watch, up=False, times=2)
        self.assertEqual([], self.queued, "three in a row, not three in all")
        with self.assertLogs(resource_health.logger, logging.WARNING) as said:
            self.look(watch, up=False)
        self.assertEqual([alerts.ADDRESS_SILENT], self.queued)
        self.assertNotIn(PUBLIC, " ".join(said.output), "no name of the address in a log line")
        self.look(watch, up=False, times=40)
        self.assertEqual(1, len(self.queued), "a night dark is one alert")
        self.look(watch, up=True)
        self.look(watch, up=False, times=3)
        self.assertEqual([alerts.ADDRESS_SILENT] * 2, self.queued)
        self.assertEqual({"https://%s/signin" % PUBLIC}, set(self.net.asked))

    def test_the_watchs_own_look_is_not_counted_among_the_refused_requests(self):
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.make_first_admin(accounts.file_in(tagpup_config.data_dir()), "warden", "Ada Warden",
                                  "a long meadow walk")
        door = web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR, public=True)
        door.testing = True
        answered = []

        def through_the_door(url, **_rest):
            reply = door.test_client().get(urllib.parse.urlsplit(url).path, base_url="https://" + PUBLIC)
            answered.append(reply.status_code)
            return reply.status_code, None
        counted = mock.Mock()
        with mock.patch.object(https_json, "ask", through_the_door), \
                mock.patch.object(logs, "REFUSALS_COUNTED", counted):
            self.watch()._public_looked()
        self.assertEqual([200], answered)
        self.assertEqual([], counted.count.call_args_list, "the server's own look is no stranger's knock")

    def test_an_alert_the_phone_did_not_take_is_asked_again_at_the_next_look(self):
        watch = self.watch()
        with mock.patch.object(alerts, "tell", return_value=False):
            self.look(watch, up=False, times=3)
        self.look(watch, up=False)
        self.assertEqual([alerts.ADDRESS_SILENT], self.queued)

    def test_an_address_the_owner_closed_is_neither_asked_nor_told_until_it_is_opened(self):
        watch = self.watch()
        self.look(watch, up=False, times=2)
        public_door.close(tagpup_config.data_dir())
        self.queued.clear()   # the close's own alert
        self.look(watch, up=False, times=10)
        self.assertEqual(([], 2), (self.queued, len(self.net.asked)))
        public_door.reopen(tagpup_config.data_dir())
        self.queued.clear()
        self.look(watch, up=False, times=2)
        self.assertEqual([], self.queued, "the count begins again")
        self.look(watch, up=False)
        self.assertEqual([alerts.ADDRESS_SILENT], self.queued)

    def test_an_address_closed_after_it_was_told_dark_is_told_again_if_still_dark_when_opened(self):
        watch = self.watch()
        self.look(watch, up=False, times=3)
        public_door.close(tagpup_config.data_dir())
        self.look(watch, up=False)
        public_door.reopen(tagpup_config.data_dir())
        self.queued.clear()
        self.look(watch, up=False, times=2)
        self.assertEqual([], self.queued, "the count begins again")
        self.look(watch, up=False)
        self.assertEqual([alerts.ADDRESS_SILENT], self.queued)

    def test_an_install_with_no_public_address_asks_nothing(self):
        for names in ({"TAGPUP_PUBLIC_HOST": "", "TAGPUP_REMOTE_HOSTS": ""},
                      {"TAGPUP_PUBLIC_HOST": PUBLIC, "TAGPUP_REMOTE_HOSTS": ""}):   # no remote door answers it
            with mock.patch.dict(os.environ, names):
                self.look(self.watch(), up=False, times=5)
        self.assertEqual(([], []), (self.queued, self.net.asked))

    def test_the_running_watch_looks_on_its_own_and_tells_once(self):
        told = threading.Event()
        self.net.up = False
        with mock.patch.object(alerts, "tell", lambda kind, n=None: self.queued.append(kind) or told.set() or True):
            watch = self.watch(public_seconds=0.01)
            watch.start()
            self.addCleanup(watch.stop, WAIT)
            self.assertTrue(told.wait(WAIT))
            with self.net.changed:
                self.assertTrue(self.net.changed.wait_for(lambda: len(self.net.asked) >= 8, WAIT), "it keeps looking")
            watch.stop(WAIT)
        self.assertEqual([alerts.ADDRESS_SILENT], self.queued)


if __name__ == "__main__":
    unittest.main()
