"""The owner's phone is told in one plain sentence (I98; docs/plans/door-hardening.md, DH4).

Thirty requests to join arrive in an hour, then a sign-in is locked: the phone hears of the requests a few times, the
last saying that kind is paused, and still hears of the lock, which has a budget of its own. The ntfy server stops
answering: nothing that tells waits for it, and a full queue drops and counts. The ntfy server and topic are set at
this PC only, by the CLI asking the running server, the one writer; they appear in no answer and no log line. A disk
running low on the server reaches the phone as 'A disk TagPup uses is running low.' with its free GB alone. A job
stopped at its ceiling, left on Needs attention over an install, and stopped again reaches the phone each time it
happens; a disk low for longer than the week read is told once.

ntfy is stood in for where TagPup asks it (tagpup.services.https_json.ask): no request leaves the test. The server and
topic are made up.
"""
import datetime
import io
import json
import logging
import os
import sys
import threading
import time
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from click.testing import CliRunner

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import own_home  # noqa: E402

import tagpup_cli  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup import resource_records  # noqa: E402
from tagpup.core import resources, serving  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.jobs import resource_watch  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, alerts, https_json, resource_health  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

SERVER, TOPIC = "https://alerts.example.net", "meadow-lark-0412"
SET, REMOVE, TEST = "/api/alerts/set", "/api/alerts/remove", "/api/alerts/test"
REMOTE_HOST = "photos.example.org"
PASSWORD = "a long meadow walk"
WAIT = 10   # seconds the sender's thread is given to send what the test is waiting for


class Ntfy:
    """ntfy as https_json.ask reaches it: each message posted, a status to answer, an exception to raise, or held until
    released (a server that does not answer)."""

    def __init__(self):
        self.posted, self.status, self.fails, self.tries = [], 200, None, 0
        self.held = threading.Event()
        self.held.set()
        self.changed = threading.Condition()

    def ask(self, url, body=None, timeout=None, **_rest):
        with self.changed:
            self.tries += 1
            self.changed.notify_all()
        self.held.wait(WAIT)
        if self.fails is not None:
            raise self.fails
        with self.changed:
            self.posted.append((url, body))
            self.changed.notify_all()
        return self.status, {"id": "x"}

    def messages(self, count):
        """The messages once `count` were posted (or WAIT went by)."""
        with self.changed:
            self.changed.wait_for(lambda: len(self.posted) >= count, WAIT)
            return [body["message"] for _url, body in self.posted]

    def until_tries(self, count):
        with self.changed:
            self.changed.wait_for(lambda: self.tries >= count, WAIT)
            return self.tries


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Home(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.ntfy = Ntfy()
        self.enterContext(mock.patch.object(https_json, "ask", self.ntfy.ask))
        self.addCleanup(self.ntfy.held.set)

    def sender(self, clock=None):
        sender = alerts.Sender(tagpup_config.data_dir, clock=clock or Clock())
        sender.start()
        self.addCleanup(sender.stop)
        return sender

    def set_here(self):
        self.assertEqual(1, alerts.save(tagpup_config.data_dir(), SERVER, TOPIC).changed)


class AFloodOfOneKindLeavesEveryOtherKindItsOwn(Home):
    def test_thirty_requests_to_join_in_an_hour_then_a_lock_the_lock_still_reaches_the_phone(self):
        self.set_here()
        clock = Clock()
        self.sender(clock)
        queued = [alerts.tell(alerts.REQUEST_TO_JOIN) for _ in range(30)]
        clock.now += 50 * 60
        self.assertTrue(alerts.tell(alerts.SIGN_IN_LOCKED), "the lock has a budget of its own")
        self.assertEqual([True] * alerts.PER_HOUR + [False] * (30 - alerts.PER_HOUR), queued)
        said = self.ntfy.messages(alerts.PER_HOUR + 1)
        joined = alerts.sentence(alerts.REQUEST_TO_JOIN)
        self.assertEqual([joined] * (alerts.PER_HOUR - 1) + [joined + alerts.PAUSED_HOUR,
                                                             alerts.sentence(alerts.SIGN_IN_LOCKED)], said)
        self.assertEqual({(SERVER + "/", TOPIC, alerts.TITLE)},
                         {(url, body["topic"], body["title"]) for url, body in self.ntfy.posted},
                         "ntfy's JSON, posted to the server's root: the topic is in no address")
        clock.now += 11 * 60   # the first of them an hour old
        self.assertTrue(alerts.tell(alerts.REQUEST_TO_JOIN), "the hour's budget comes back as it goes by")

    def test_a_day_of_one_kind_is_paused_after_its_day_budget(self):
        self.set_here()
        clock = Clock()
        self.sender(clock)
        told = []
        for _hour in range(alerts.PER_DAY // alerts.PER_HOUR + 1):
            told.extend(alerts.tell(alerts.MANY_VIEWS, 900) for _ in range(alerts.PER_HOUR))
            clock.now += alerts.HOUR
        self.assertEqual(alerts.PER_DAY, told.count(True))
        said = self.ntfy.messages(alerts.PER_DAY)
        self.assertTrue(said[-1].endswith(alerts.PAUSED_DAY), said[-1])
        self.assertEqual("Somebody looked at 900 photos today, far more than they normally do.", said[0])

    def test_every_kind_says_one_fixed_sentence_with_at_most_one_number(self):
        for kind, (plain, counted) in alerts.KINDS.items():
            with self.subTest(kind=kind):
                self.assertEqual(plain, alerts.sentence(kind))
                self.assertNotIn("door", plain.lower() + (counted or "").lower())
                if counted is None:
                    self.assertRaises(ValueError, alerts.sentence, kind, 3)
                else:
                    self.assertEqual(1, counted.count("%"), counted)
                    self.assertRaises(ValueError, alerts.sentence, kind, "3")
        self.assertIn("Close the public address", alerts.sentence(alerts.FAILED_SIGN_INS))
        self.assertIn("private address", alerts.sentence(alerts.FAILED_SIGN_INS))
        self.assertEqual("The public address is not answering.", alerts.sentence(alerts.ADDRESS_SILENT))
        self.assertEqual("A disk TagPup uses is running low.", alerts.sentence(alerts.DISK_LOW))
        self.assertRaises(ValueError, alerts.tell, "a name")

    def test_a_process_with_no_sender_queues_nothing_and_a_stopped_sender_starts_again(self):
        self.set_here()
        self.assertFalse(alerts.tell(alerts.NEW_PASSKEY), "no sender runs in this process (a CLI run)")
        sender = self.sender()
        sender.stop()
        self.assertFalse(alerts.tell(alerts.NEW_PASSKEY), "stopped by an update's drain")
        sender.start()   # the drain taken back
        self.assertTrue(alerts.tell(alerts.LINK_MADE_PUBLIC, 12))
        self.assertEqual(["A link to 12 photos was made public."], self.ntfy.messages(1))


class AnNtfyServerThatDoesNotAnswerDelaysNothing(Home):
    def test_a_sign_in_that_tells_while_ntfy_hangs_is_answered_at_once_and_a_full_queue_drops_and_counts(self):
        self.set_here()
        sender = self.sender()
        self.ntfy.held.clear()   # ntfy stops answering
        self.assertTrue(alerts.tell(alerts.SIGN_IN_LOCKED))
        self.assertEqual(1, self.ntfy.until_tries(1), "being sent, and held there")
        begun = time.monotonic()
        told = [alerts.tell(kind) for kind in alerts.KINDS if kind != alerts.SIGN_IN_LOCKED for _ in range(alerts.PER_HOUR)]
        self.assertLess(time.monotonic() - begun, 1.0, "nothing that tells waits for ntfy")
        self.assertEqual(alerts.MOST_QUEUED, told.count(True), "a queue's worth")
        self.assertEqual(len(told) - alerts.MOST_QUEUED, sender.dropped, "the rest dropped and counted")
        self.assertEqual(True, sender.stop(), "an update's drain waits for no alert")

    def test_a_send_that_fails_is_tried_twice_and_logged_by_its_kind_alone(self):
        self.set_here()
        self.ntfy.fails = Unavailable("alerts.example.net did not answer (URLError)")
        heard = Heard()
        logging.getLogger("tagpup.services.alerts").addHandler(heard)
        self.addCleanup(logging.getLogger("tagpup.services.alerts").removeHandler, heard)
        self.sender()
        alerts.tell(alerts.ADDRESS_SILENT)
        line = heard.line(WAIT)
        self.assertEqual(alerts.TRIES, self.ntfy.tries)
        self.assertEqual("A phone alert was not sent: the ntfy server did not take it (Unavailable).", line)

    def test_a_send_that_raises_what_https_json_does_not_turn_away_ends_no_alert_after_it(self):
        """An address http.client cannot spell raised UnicodeError past Unavailable and ended the sender's thread: every
        later alert was queued for nobody until the server restarted."""
        self.set_here()
        self.ntfy.fails = UnicodeError("encoding with 'idna' codec failed (label empty or too long)")
        heard = Heard()
        logging.getLogger("tagpup.services.alerts").addHandler(heard)
        self.addCleanup(logging.getLogger("tagpup.services.alerts").removeHandler, heard)
        self.sender()
        self.assertTrue(alerts.tell(alerts.ADDRESS_SILENT))
        self.assertEqual("A phone alert was not sent: the ntfy server did not take it (UnicodeError).", heard.line(WAIT))
        self.ntfy.fails = None   # the address corrected
        self.assertTrue(alerts.tell(alerts.SIGN_IN_LOCKED))
        self.assertEqual([alerts.sentence(alerts.SIGN_IN_LOCKED)], self.ntfy.messages(1), "the sender went on")


class Heard(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines, self.changed = [], threading.Condition()

    def emit(self, record):
        with self.changed:
            self.lines.append(record.getMessage())
            self.changed.notify_all()

    def line(self, wait):
        with self.changed:
            self.changed.wait_for(lambda: self.lines, wait)
            return self.lines[0] if self.lines else None


class TheSettingsAreSetAtThisPCAlone(Home):
    def app(self, door=security.LOCAL_DOOR):
        made = web.create_app(startup=None, runtime=Runtime(), door=door)
        made.testing = True
        return made.test_client()

    def test_this_pc_sets_tests_and_removes_them_and_no_answer_or_log_line_holds_the_server_or_topic(self):
        client = self.app()
        with self.assertLogs(level=logging.DEBUG) as logged:
            first = client.post(SET, json={"server": SERVER + "/", "topic": TOPIC})
            again = client.post(SET, json={"server": SERVER, "topic": TOPIC})
            tested = client.post(TEST)
            self.ntfy.fails = Unavailable("alerts.example.net did not answer (URLError)")
            failed = client.post(TEST)
            removed = client.post(REMOVE)
            removed_again = client.post(REMOVE)
            refused = client.post(SET, json={"server": "http://ntfy.example.org", "topic": TOPIC})
        self.assertEqual((200, "set", 1), (first.status_code, first.get_json()["alerts"], first.get_json()["changed"]))
        self.assertEqual(0, again.get_json()["changed"], "set so already")
        self.assertEqual((200, 1), (tested.status_code, tested.get_json()["changed"]))
        self.assertEqual([alerts.TEST_SENTENCE], [body["message"] for _url, body in self.ntfy.posted])
        self.assertEqual(503, failed.status_code)
        self.assertEqual(alerts.NOT_TAKEN % "Unavailable", failed.get_json()["error"])
        self.assertEqual(("not set", 1, 0), (removed.get_json()["alerts"], removed.get_json()["changed"],
                                             removed_again.get_json()["changed"]))
        self.assertEqual((400, alerts.NOT_A_SERVER), (refused.status_code, refused.get_json()["error"]))
        said = " ".join(reply.get_data(as_text=True) for reply in (first, again, tested, failed, removed, refused))
        said += " ".join(logged.output)
        for value in (TOPIC, "alerts.example.net"):
            self.assertNotIn(value, said, "an owner's value in an answer or a log line")

    def test_an_address_a_send_could_not_spell_is_refused_when_set_and_a_test_that_raises_is_not_taken(self):
        client = self.app()
        for typed in ("https://ntfy..example.org", "https://%s.example.org" % ("a" * 64), "https://127.0.0.1:9/caf\u00e9",
                      "https://[::1", "https://ntfy.example.org:port"):
            with self.subTest(server=typed):
                refused = client.post(SET, json={"server": typed, "topic": TOPIC})
                self.assertEqual((400, alerts.NOT_A_SERVER), (refused.status_code, refused.get_json()["error"]))
        self.assertFalse(os.path.exists(alerts.file_in(tagpup_config.data_dir())), "nothing written")
        self.assertEqual(200, client.post(SET, json={"server": "https://[::1]:8443", "topic": TOPIC}).status_code)
        self.ntfy.fails = UnicodeError("label empty or too long")
        tested = client.post(TEST)
        self.assertEqual((503, alerts.NOT_TAKEN % "UnicodeError"), (tested.status_code, tested.get_json()["error"]))

    def test_the_file_is_written_whole_beside_the_accounts_file(self):
        self.app().post(SET, json={"server": SERVER, "topic": TOPIC})
        path = alerts.file_in(tagpup_config.data_dir())
        self.assertEqual(os.path.dirname(accounts.file_in(tagpup_config.data_dir())), os.path.dirname(path))
        with open(path, encoding="utf-8") as handle:
            self.assertEqual({"server": SERVER, "topic": TOPIC, "version": 1}, json.load(handle))
        self.assertEqual([alerts.ALERTS_FILE], [name for name in os.listdir(os.path.dirname(path))
                                                if name.startswith(alerts.ALERTS_FILE)], "no temporary left")

    def test_another_address_a_proxy_on_this_pc_and_the_admin_at_the_private_address_are_refused(self):
        sentence = security.this_pc_only(SET)
        elsewhere = self.app().post(SET, json={"server": SERVER, "topic": TOPIC},
                                    environ_base={"REMOTE_ADDR": "192.168.1.20"})
        with mock.patch.dict(os.environ, {"TAGPUP_ALLOWED_HOSTS": "pc.example-tailnet.ts.net"}):
            proxied = self.app().post(SET, json={"server": SERVER, "topic": TOPIC},
                                      base_url="https://pc.example-tailnet.ts.net")
        with mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": REMOTE_HOST}), accounts.cheap_hashing_for_tests():
            accounts.forget_limits()
            accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", PASSWORD)
            remote = self.app(security.REMOTE_DOOR)
            signed = remote.post("/api/signin", base_url="https://" + REMOTE_HOST, headers={"X-TagPup": "1"},
                                 json={"login": "warden", "password": PASSWORD})
            self.assertEqual(200, signed.status_code, signed.get_data(as_text=True))
            admin = remote.post(SET, base_url="https://" + REMOTE_HOST, headers={"X-TagPup": "1"},
                                json={"server": SERVER, "topic": TOPIC})
        for reply in (elsewhere, proxied, admin):
            self.assertEqual((403, sentence), (reply.status_code, reply.get_json()["error"]))
        self.assertFalse(os.path.exists(alerts.file_in(tagpup_config.data_dir())), "nothing written")


class TheCLIAsksTheRunningServer(Home):
    def setUp(self):
        super().setUp()
        made = web.create_app(startup=None, runtime=Runtime())
        made.testing = True
        self.client = made.test_client()
        self.asked = []

    def urlopen(self, request, timeout=None):
        """The CLI's request to the server, answered by the server's app: its transport alone stood in for."""
        address = urllib.parse.urlsplit(request.full_url)
        self.asked.append(address.port)
        reply = self.client.open(address.path, method=request.get_method(), data=request.data,
                                 content_type=request.get_header("Content-type"))
        body = reply.get_data()
        if reply.status_code != 200:
            raise urllib.error.HTTPError(request.full_url, reply.status_code, "", {}, io.BytesIO(body))
        return types.SimpleNamespace(status=200, read=lambda: body)

    def run_cli(self, *args, typed=None, records=None):
        """The CLI run with `records` the live servers' (one of this home on 8090 when not given)."""
        records = [{"pid": 1, "ports": {"tagpup": 8090}, "home": tagpup_config.home()}] if records is None else records

        class Reply:
            def __init__(reply, made):
                reply.made = made

            def __enter__(reply):
                return reply.made

            def __exit__(reply, *_exc):
                return False

        with mock.patch.object(tagpup_cli.launcher, "running", lambda: records), \
                mock.patch.object(serving.LOCAL, "open", lambda request, timeout=None: Reply(self.urlopen(request, timeout))):
            return CliRunner().invoke(tagpup_cli.cli, list(args), input=typed)

    def test_set_reads_the_topic_from_a_prompt_and_the_server_writes_it(self):
        result = self.run_cli("alerts", "set", "--server", SERVER, typed=TOPIC + "\n")
        self.assertEqual(0, result.exit_code, result.output)
        self.assertIn("Phone alerts are set.", result.output)
        self.assertNotIn(TOPIC, result.output, "the topic is not shown as it is typed")
        self.assertEqual("set", alerts.shown(tagpup_config.data_dir()))
        tested = self.run_cli("alerts", "test")
        self.assertIn("A test alert was sent", tested.output)
        refused = self.run_cli("alerts", "set", "--server", "alerts.example.net", typed=TOPIC + "\n")
        self.assertEqual((1, True), (refused.exit_code, alerts.NOT_A_SERVER in refused.output))
        removed = self.run_cli("alerts", "remove")
        self.assertIn("Phone alerts are removed.", removed.output)

    def test_with_no_server_running_it_says_so_and_writes_nothing(self):
        result = self.run_cli("alerts", "set", "--server", SERVER, typed=TOPIC + "\n", records=[])
        self.assertEqual(1, result.exit_code)
        self.assertIn("No TagPup server of this home is running on this PC", result.output)
        self.assertIn("TAGPUP_SERVERS", result.output, "where a service's server is recorded")
        self.assertEqual("not set", alerts.shown(tagpup_config.data_dir()))

    def test_with_servers_of_two_homes_recorded_it_asks_its_own_and_never_another_homes(self):
        """A server run from the repository under another home, and one of a version from before records named their
        home, recorded in the same folder: the first record was asked, and wrote another home's settings."""
        another = {"pid": 2, "ports": {"tagpup": 8190},
                   "home": os.path.join(os.path.dirname(tagpup_config.home()), "another-home")}
        older = {"pid": 3, "ports": {"tagpup": 8290}}
        mine = {"pid": 1, "ports": {"tagpup": 8090}, "home": tagpup_config.home().upper()}   # one folder, its case aside
        result = self.run_cli("alerts", "set", "--server", SERVER, typed=TOPIC + "\n", records=[another, older, mine])
        self.assertEqual(0, result.exit_code, result.output)
        self.assertEqual([8090], self.asked)
        refused = self.run_cli("alerts", "remove", records=[another, older])
        self.assertEqual(1, refused.exit_code)
        self.assertIn("No TagPup server of this home is running on this PC", refused.output)
        self.assertEqual(([8090], "set"), (self.asked, alerts.shown(tagpup_config.data_dir())), "nothing asked")

    def test_this_pcs_server_is_asked_through_no_proxy_whatever_this_pc_sets(self):
        """urllib passes no loopback address by a proxy HTTP_PROXY or Windows names: the topic, or the launcher's
        drain token, would go to it over plain http."""
        def proxies(opener):
            return [handler.proxies for handler in opener.handlers if isinstance(handler, urllib.request.ProxyHandler)]
        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:9"}):
            self.assertEqual([{"http": "http://127.0.0.1:9"}],
                             [{"http": each["http"]} for each in proxies(urllib.request.build_opener())],
                             "what urlopen would have used")
            self.assertEqual([], proxies(serving.LOCAL), "this PC's server is asked through none")


class ADiskRunningLowReachesThePhone(Home):
    GB = 10 ** 9

    def test_a_disk_filled_on_the_server_is_told_once_with_its_free_gb_and_a_test_runs_warning_never(self):
        self.set_here()
        self.sender()
        self.enterContext(mock.patch.object(resource_health, "_seen", {}))
        self.enterContext(mock.patch.object(resource_health, "_telling_since",
                                            datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=5)))
        free = {"free": 15.4 * self.GB}
        usage = types.SimpleNamespace(disk_usage=lambda folder: types.SimpleNamespace(total=999 * self.GB,
                                                                                       free=free["free"]))
        self.enterContext(mock.patch.object(resource_watch, "shutil", usage))
        for layer in (resources.PROD, resources.TEST):
            watch = resource_watch.Watch(resource_records.Writer(layer, "8090"), ports=[], work=list, card_use=dict,
                                         card_holder=lambda: None, card_turns=gpu.listen,
                                         disks=lambda: [(resource_watch.HOME, self.home.data)])
            watch._state = resource_watch._State(0)
            for _look in range(3):
                looked, said = watch._disks_looked()
                watch._write(resource_records.SAMPLE, said=said)
                watch._disks_judged(looked)
        self.assertEqual(1, resource_health.tell_new())
        self.assertEqual(0, resource_health.tell_new(), "told once, however many looks show it")
        self.assertEqual(["A disk TagPup uses is running low: 15 GB free."], self.ntfy.messages(1))


class AResourceWarningThatHappensAgainReachesThePhoneAgain(Home):
    """Told by what began it: a kill at each new one, however many undismissed before it; a disk low once a spell."""
    GB = 10 ** 9

    def setUp(self):
        super().setUp()
        self.set_here()
        self.clock = Clock()
        self.sender(self.clock)
        self.now = datetime.datetime.now().replace(microsecond=0)
        self.enterContext(mock.patch.object(resource_health, "_seen", {}))
        self.began(days_ago=1)

    def began(self, days_ago):
        """This server began to tell `days_ago` (the install that restarted it)."""
        self.enterContext(mock.patch.object(resource_health, "_telling_since",
                                            (self.now - datetime.timedelta(days=days_ago)).astimezone()))

    def written_at(self, hours_ago):
        """resource_records' clock `hours_ago` back: its records written then, into that day's file, as its Writer
        writes them."""
        at = self.now - datetime.timedelta(hours=hours_ago)

        class Then(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return at

        class ThatDay(datetime.date):
            @classmethod
            def today(cls):
                return at.date()
        return mock.patch.object(resource_records, "datetime", types.SimpleNamespace(datetime=Then, date=ThatDay))

    def stopped(self, hours_ago):
        """The index child stopped past its handles' ceiling, as the watch writes it."""
        with self.written_at(hours_ago):
            resource_records.Writer(resources.PROD, "8090").write(
                resource_records.KILL, tree={"pid": 4242, "what": "python"}, limit="handles", value=24000,
                ceiling=20000, said="The index child held 24000 handles, past 20000: stopped.")

    def disk_looked(self, hours_ago):
        """Three looks of the server's watch at a home disk with 15.4 GB free of 999."""
        usage = types.SimpleNamespace(disk_usage=lambda folder: types.SimpleNamespace(total=999 * self.GB,
                                                                                       free=15.4 * self.GB))
        with self.written_at(hours_ago), mock.patch.object(resource_watch, "shutil", usage):
            watch = resource_watch.Watch(resource_records.Writer(resources.PROD, "8090"), ports=[], work=list,
                                         card_use=dict, card_holder=lambda: None, card_turns=gpu.listen,
                                         disks=lambda: [(resource_watch.HOME, self.home.data)])
            watch._state = resource_watch._State(0)
            for _look in range(3):
                looked, said = watch._disks_looked()
                watch._write(resource_records.SAMPLE, said=said)
                watch._disks_judged(looked)

    def test_a_job_stopped_before_an_install_and_again_after_it_reaches_the_phone_each_time_it_is_stopped(self):
        self.stopped(hours_ago=48)   # Monday, left on Needs attention; the server restarted since
        self.assertEqual(0, resource_health.tell_new(), "the server before this one's to have told")
        self.stopped(hours_ago=2)
        self.assertEqual(1, resource_health.tell_new(), "stopped again: the phone told")
        self.assertEqual(0, resource_health.tell_new(), "once, however many looks show it")
        self.stopped(hours_ago=1)
        self.assertEqual(1, resource_health.tell_new(), "and again")
        self.assertEqual([alerts.sentence(alerts.STRUGGLING)] * 2, self.ntfy.messages(2))
        self.assertEqual([3], [each["count"] for each in resource_health.warnings()["warnings"]],
                         "Needs attention shows the three, undismissed")

    def test_a_warning_tell_could_not_queue_is_told_at_a_later_look(self):
        self.assertEqual([True] * alerts.PER_HOUR, [alerts.tell(alerts.STRUGGLING) for _ in range(alerts.PER_HOUR)])
        self.stopped(hours_ago=1)
        self.assertEqual(0, resource_health.tell_new(), "the hour's budget spent: nothing queued, none said told")
        self.clock.now += alerts.HOUR
        self.assertEqual(1, resource_health.tell_new(), "asked again once the hour went by")
        self.assertEqual(alerts.PER_HOUR + 1, len(self.ntfy.messages(alerts.PER_HOUR + 1)))

    def test_a_disk_low_for_longer_than_the_records_kept_is_told_once(self):
        self.began(days_ago=3)
        self.disk_looked(hours_ago=30)
        self.disk_looked(hours_ago=0)
        self.assertEqual(1, resource_health.tell_new())
        day = (self.now - datetime.timedelta(hours=30)).strftime("%Y%m%d")
        folder = resource_records.folder()
        aged = [name for name in os.listdir(folder) if day in name]
        self.assertTrue(aged)
        for name in aged:   # the spell's first day past the week read
            os.remove(os.path.join(folder, name))
        self.assertEqual(0, resource_health.tell_new(), "the same spell, its first record now a later one")
        self.assertEqual(["A disk TagPup uses is running low: 15 GB free."], self.ntfy.messages(1))


if __name__ == "__main__":
    unittest.main()
