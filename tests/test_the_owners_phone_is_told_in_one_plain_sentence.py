"""The owner's phone is told in one plain sentence (I98; docs/plans/door-hardening.md, DH4).

Thirty requests to join arrive in an hour, then a sign-in is locked: the phone hears of the requests a few times, the
last saying that kind is paused, and still hears of the lock, which has a budget of its own; a day of one kind is
paused at its day's budget. A day's second mark of many downloads or views is sent louder (ntfy's "high"), the first
at ntfy's default. The ntfy server stops answering: nothing that tells waits for it, a full queue drops and
counts, and a send that raises ends no alert after it. The ntfy server and topic are set at this PC only, by the CLI
asking the running server of its home, the one writer -- from a checkout install, with nothing set but the home --
and appear in no answer and no log line. A job stopped at its ceiling,
left on Needs attention over an install, and stopped again reaches the phone each time it happens; a disk low reaches
it once a spell, with its free GB alone.

ntfy is stood in for where TagPup asks it (tagpup.services.https_json.ask), and the server the CLI asks by its app: no
request leaves the test. The server and topic are made up.
"""
import contextlib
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
from tagpup import launcher, resource_records  # noqa: E402
from tagpup.core import processes, resources, serving  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.jobs import resource_watch  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.runtime import PHONE_ALERTS, Background, Runtime  # noqa: E402
from tagpup.services import accounts, alerts, https_json, resource_health, security_settings  # noqa: E402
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
        background = Background([(PHONE_ALERTS, self.sender(clock))])
        queued = [alerts.tell(alerts.REQUEST_TO_JOIN) for _ in range(30)]
        self.ntfy.messages(security_settings.PER_HOUR)
        self.assertEqual([], background.stop(), "an update's drain stops the sender at once")
        self.assertFalse(alerts.tell(alerts.SIGN_IN_LOCKED), "stopped, it queues nothing")
        background.start()   # the drain taken back (Lifecycle.resume)
        clock.now += 50 * 60
        self.assertTrue(alerts.tell(alerts.SIGN_IN_LOCKED), "the lock has a budget of its own")
        self.assertEqual([True] * security_settings.PER_HOUR + [False] * (30 - security_settings.PER_HOUR), queued)
        said = self.ntfy.messages(security_settings.PER_HOUR + 1)
        joined = alerts.sentence(alerts.REQUEST_TO_JOIN)
        self.assertEqual([joined] * (security_settings.PER_HOUR - 1) + [joined + alerts.PAUSED_HOUR,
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
        for _hour in range(security_settings.PER_DAY // security_settings.PER_HOUR + 1):
            told.extend(alerts.tell(alerts.MANY_VIEWS, 900) for _ in range(security_settings.PER_HOUR))
            clock.now += alerts.HOUR
        self.assertEqual(security_settings.PER_DAY, told.count(True))
        said = self.ntfy.messages(security_settings.PER_DAY)
        self.assertTrue(said[-1].endswith(alerts.PAUSED_DAY), said[-1])
        for kind, n in ((alerts.MANY_VIEWS, "900"), (alerts.MANY_VIEWS, 9.5), (alerts.MANY_VIEWS, "Wren Ashdown"),
                        (alerts.NEW_PASSKEY, 1), ("Wren Ashdown", None)):
            self.assertRaises(ValueError, alerts.tell, kind, n)   # at most one integer, and never a name
        # A face's crop is a view as a photo's smaller copy is (tagpup.web.bytes_served): the sentence says both.
        self.assertEqual("Somebody looked at 900 photos and faces today, far more than they normally do. Admin, "
                         "Sign-in and addresses says who.", said[0])


class ADaysSecondMarkIsLouder(Home):
    def test_the_second_mark_is_sent_high_and_the_first_at_the_default_each_with_a_budget_of_its_own(self):
        self.set_here()
        clock = Clock()
        self.sender(clock)
        self.assertTrue(alerts.tell(alerts.MANY_DOWNLOADS, 501))
        self.assertTrue(alerts.tell(alerts.MANY_DOWNLOADS_AGAIN, 5001))
        said = self.ntfy.messages(2)
        self.assertEqual([None, 4], [body.get("priority") for _url, body in self.ntfy.posted],
                         "ntfy's high (4); its max (5) breaks through do-not-disturb")
        self.assertEqual(["Somebody downloaded 501 full-size photos today, far more than they normally do. Admin, "
                          "Sign-in and addresses says who.",
                          "Somebody downloaded 5001 full-size photos today, many times more than they normally do. "
                          "Admin, Sign-in and addresses says who."], said)
        for kind in (alerts.MANY_VIEWS_AGAIN, alerts.MANY_DOWNLOADS_AGAIN):   # a first alert may never have come
            self.assertNotIn("first", " ".join(alerts.KINDS[kind]), kind)
        for _ in range(security_settings.PER_HOUR):
            alerts.tell(alerts.MANY_DOWNLOADS, 501)
        self.assertTrue(alerts.tell(alerts.MANY_DOWNLOADS_AGAIN, 5001), "the louder kind's budget is its own")
        sent = security_settings.PER_HOUR + 2   # the hour's downloads, and the louder kind's two
        said = self.ntfy.messages(sent)   # every one sent before the test ends: none reaches the next test's ntfy
        self.assertEqual(sent, len(said), said)
        self.assertTrue(said[-2].endswith(alerts.PAUSED_HOUR), said[-2])


class AnNtfyServerThatDoesNotAnswerDelaysNothing(Home):
    def test_a_sign_in_that_tells_while_ntfy_hangs_is_answered_at_once_and_a_full_queue_drops_and_counts(self):
        self.set_here()
        sender = self.sender()
        self.ntfy.held.clear()   # ntfy stops answering
        self.assertTrue(alerts.tell(alerts.SIGN_IN_LOCKED))
        self.assertEqual(1, self.ntfy.until_tries(1), "being sent, and held there")
        begun = time.monotonic()
        told = [alerts.tell(kind) for kind in alerts.KINDS if kind != alerts.SIGN_IN_LOCKED for _ in range(security_settings.PER_HOUR)]
        self.assertLess(time.monotonic() - begun, 1.0, "nothing that tells waits for ntfy")
        self.assertEqual(alerts.MOST_QUEUED, told.count(True), "a queue's worth")
        self.assertEqual(len(told) - alerts.MOST_QUEUED, sender.dropped, "the rest dropped and counted")
        self.assertEqual(True, sender.stop(), "an update's drain waits for no alert")

    def test_a_send_that_raises_is_tried_twice_logged_by_its_class_alone_and_ends_no_alert_after_it(self):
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
        self.assertEqual(alerts.TRIES, self.ntfy.tries)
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
            mistyped = [client.post(SET, json={"server": typed, "topic": TOPIC}) for typed in (
                "http://ntfy.example.org", "https://ntfy..example.org", "https://%s.example.org" % ("a" * 64),
                "https://127.0.0.1:9/caf\u00e9", "https://[::1", "https://ntfy.example.org:port")]
            first = client.post(SET, json={"server": SERVER + "/", "topic": TOPIC})
            again = client.post(SET, json={"server": SERVER, "topic": TOPIC})
            tested = client.post(TEST)
            self.ntfy.fails = Unavailable("alerts.example.net did not answer (URLError)")
            unanswered = client.post(TEST)
            self.ntfy.fails, self.ntfy.status = None, 403
            refused = client.post(TEST)
            removed = client.post(REMOVE)
            removed_again = client.post(REMOVE)
        self.assertEqual([(400, alerts.NOT_A_SERVER)] * 6, [(r.status_code, r.get_json()["error"]) for r in mistyped])
        self.assertEqual((200, "set", 1), (first.status_code, first.get_json()["alerts"], first.get_json()["changed"]))
        self.assertEqual(0, again.get_json()["changed"], "set so already")
        self.assertEqual((200, 1), (tested.status_code, tested.get_json()["changed"]))
        self.assertEqual([alerts.TEST_SENTENCE], [body["message"] for _url, body in self.ntfy.posted[:1]])
        self.assertEqual((503, alerts.NOT_ANSWERED), (unanswered.status_code, unanswered.get_json()["error"]))
        self.assertEqual((503, alerts.NOT_TAKEN % 403), (refused.status_code, refused.get_json()["error"]))
        self.assertEqual(("not set", 1, 0), (removed.get_json()["alerts"], removed.get_json()["changed"],
                                             removed_again.get_json()["changed"]))
        replies = mistyped + [first, again, tested, unanswered, refused, removed]
        said = " ".join(reply.get_data(as_text=True) for reply in replies) + " ".join(logged.output)
        for value in (TOPIC, "alerts.example.net"):
            self.assertNotIn(value, said, "an owner's value in an answer or a log line")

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


class TheCLIAsksTheRunningServerOfItsHome(Home):
    """The owner runs `TagPup CLI.cmd alerts set` from the installed copy of a checkout install: the .cmd sets
    TAGPUP_HOME and nothing else, so the server and the CLI keep and read the records in the user's own folder."""
    PORT = 8090

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, {"LOCALAPPDATA": os.path.join(tagpup_config.home(), "user")}))
        del os.environ[launcher.ENV]   # put back by the patch above
        made = web.create_app(startup=None, runtime=Runtime())
        made.testing = True
        self.client, self.asked = made.test_client(), []

    def recorded(self, port, pid=None, **changes):
        """This home's server on `port` as it records itself (launcher.say_where), then made another's: of the process
        `pid`, and each change put in its record, one of None taking that key out."""
        launcher.say_where({"tagpup": port}, "20261231-000000-0a1b2c3d4e5f", "a-token")
        path = launcher.record_path(port)
        with open(path, encoding="utf-8") as handle:
            found = json.load(handle)
        if pid:
            found.update(pid=pid, started=processes.started(pid))
        found.update(changes)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({key: value for key, value in found.items() if value is not None}, handle)
        return path

    def answered(self, request, timeout=None):
        """The CLI's request to the server, answered by the server's app: its transport alone stood in for."""
        address = urllib.parse.urlsplit(request.full_url)
        self.asked.append(address.port)
        reply = self.client.open(address.path, method=request.get_method(), data=request.data,
                                 content_type=request.get_header("Content-type"))
        body = reply.get_data()
        if reply.status_code != 200:
            raise urllib.error.HTTPError(request.full_url, reply.status_code, "", {}, io.BytesIO(body))
        return contextlib.nullcontext(types.SimpleNamespace(status=200, read=lambda: body))

    def run_cli(self, *args, typed=None):
        with mock.patch.object(serving.LOCAL, "open", self.answered), \
                mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:9"}):
            return CliRunner().invoke(tagpup_cli.cli, list(args), input=typed)

    def test_a_checkout_installs_cli_finds_its_homes_server_with_nothing_set_but_the_home(self):
        self.recorded(self.PORT)
        result = self.run_cli("alerts", "set", "--server", SERVER, typed=TOPIC + "\n")
        self.assertEqual(0, result.exit_code, result.output)
        self.assertIn("Phone alerts are set.", result.output)
        self.assertNotIn(TOPIC, result.output, "the topic is not shown as it is typed")
        self.assertEqual(("set", [self.PORT]), (alerts.shown(tagpup_config.data_dir()), self.asked))
        self.assertIn("A test alert was sent", self.run_cli("alerts", "test").output)
        refused = self.run_cli("alerts", "set", "--server", "alerts.example.net", typed=TOPIC + "\n")
        self.assertEqual((1, True), (refused.exit_code, alerts.NOT_A_SERVER in refused.output))
        self.assertIn("Phone alerts are removed.", self.run_cli("alerts", "remove").output)
        self.assertEqual([], [handler.proxies for handler in serving.LOCAL.handlers
                              if isinstance(handler, urllib.request.ProxyHandler) and handler.proxies],
                         "this PC's server is asked through no proxy HTTP_PROXY names: the topic went over plain http")

    def test_a_server_that_died_and_one_of_another_home_are_never_asked(self):
        """A record left by a server that died, one of a version from before records named their home, one of another
        home: none is asked, and with another home's listed first this home's own still is."""
        elsewhere = os.path.join(os.path.dirname(tagpup_config.home()), "another-home")
        for left in ({"started": 1.0}, {"home": None}, {"home": elsewhere}):
            with self.subTest(left=left):
                path = self.recorded(self.PORT, **left)
                result = self.run_cli("alerts", "set", "--server", SERVER, typed=TOPIC + "\n")
                self.assertEqual((1, tagpup_cli.NO_SERVER),
                                 (result.exit_code, result.output.strip().split("Error: ")[-1]))
                self.assertEqual(([], "not set"), (self.asked, alerts.shown(tagpup_config.data_dir())), "nothing asked")
                os.remove(path)
        self.recorded(8080, home=elsewhere, pid=os.getppid())   # first by its file's name, and another process
        self.recorded(self.PORT)
        self.assertEqual(0, self.run_cli("alerts", "remove").exit_code)
        self.assertEqual([self.PORT], self.asked, "its own home's alone")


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
        """Three looks of the server's watch, and of a test run's, at a home disk with 15.4 GB free of 999."""
        usage = types.SimpleNamespace(disk_usage=lambda folder: types.SimpleNamespace(total=999 * self.GB,
                                                                                       free=15.4 * self.GB))
        with self.written_at(hours_ago), mock.patch.object(resource_watch, "shutil", usage):
            for layer in (resources.PROD, resources.TEST):
                watch = resource_watch.Watch(resource_records.Writer(layer, "8090"), ports=[], work=list,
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
        self.assertEqual([True] * security_settings.PER_HOUR, [alerts.tell(alerts.STRUGGLING) for _ in range(security_settings.PER_HOUR)])
        self.stopped(hours_ago=1)
        self.assertEqual(0, resource_health.tell_new(), "the hour's budget spent: nothing queued, none said told")
        self.clock.now += alerts.HOUR
        self.assertEqual(1, resource_health.tell_new(), "asked again once the hour went by")
        self.assertEqual(security_settings.PER_HOUR + 1, len(self.ntfy.messages(security_settings.PER_HOUR + 1)))

    def test_a_disk_low_is_told_once_with_its_free_gb_for_longer_than_the_records_kept_and_a_test_runs_never(self):
        self.began(days_ago=3)
        self.disk_looked(hours_ago=30)
        self.disk_looked(hours_ago=0)
        self.assertEqual(1, resource_health.tell_new(), "the server's, and not the test run's")
        self.assertEqual(0, resource_health.tell_new(), "told once, however many looks show it")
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
