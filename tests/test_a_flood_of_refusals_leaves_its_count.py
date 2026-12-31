"""A flood of refused requests at the public address while nobody watches leaves its count (Integration, I102;
docs/plans/door-hardening.md, DH8): each answer a remote door refuses or fails is counted by where it was asked, its
status, the rule that refused it and the address it came from (tagpup.web.auth.Dressed), and one line a minute goes to
a log of the process's own (tagpup.logs.Refusals), never the server's, which the flood leaves as it was. A line names
the rule, never the path asked (a path holds a link's token), and the ten addresses that asked most, the rest as
`others`; an address that is not an IP is `other`. Each test in a home of its own, through Flask's test client.
"""
import glob
import logging
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import logs  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, public_door  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import lifecycle as lifecycles  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

HOST = "photos.example.org"
REMOTE = "https://" + HOST
PASSWORD = "a long meadow walk"
#: A link's token as a stranger guesses one: it is in the path asked, and must never be in a line.
TOKEN = "Qx7meadowLarkToken42"
#: A minute's start, and where in it the test's clock stands.
MINUTE = 29_470_000


class AFloodOfRefusals(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        environ = mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST, "TAGPUP_PUBLIC_HOST": HOST})
        environ.start()
        self.addCleanup(environ.stop)
        cheap = accounts.cheap_hashing_for_tests()
        cheap.__enter__()
        self.addCleanup(cheap.__exit__, None, None, None)
        accounts.forget_limits()
        library_actions.create(self.home.library("library.db"))
        self.library = Library(self.home.library("library.db"))
        accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", PASSWORD)
        self.runtime = Runtime()
        self.now = MINUTE * 60 + 5
        self.counted = logs.Refusals(clock=lambda: self.now, timer=False)
        counted = mock.patch.object(logs, "REFUSALS_COUNTED", self.counted)
        counted.start()
        self.addCleanup(counted.stop)
        self.server_log = self.servers_own_log()

    def servers_own_log(self):
        """The server's own log in this home, as tagpup_web.py starts it, let go of when the test ends."""
        root = logging.getLogger()
        level = root.level
        path = logs.to_file(logs.SERVER_PROGRAM)

        def let_go():
            for handler in [each for each in root.handlers if getattr(each, "baseFilename", None) == path]:
                root.removeHandler(handler)
                handler.close()
            root.setLevel(level)
        self.addCleanup(let_go)
        return path

    def app(self, public=True, testing=True, lifecycle=None):
        made = web.create_app(startup=self.library, runtime=self.runtime, door=security.REMOTE_DOOR, public=public,
                              lifecycle=lifecycle)
        made.testing = testing
        return made

    def refusal_logs(self):
        return sorted(os.path.basename(path) for path in glob.glob(os.path.join(logs.log_dir(), "refusals-*")))

    def lines(self, name=None):
        with open(os.path.join(logs.log_dir(), name or logs.run_log(logs.REFUSALS, ())), encoding="utf-8") as handle:
            return handle.read().splitlines()

    def test_a_flood_at_the_public_address_leaves_its_count_and_never_the_path_asked(self):
        client = self.app().test_client()
        for n in range(12):   # twelve addresses, the first asking most
            for _ in range(30 - n):
                client.get("/library/api/tags", base_url=REMOTE, headers={"X-Forwarded-For": "198.51.100.%d" % (n + 1)})
        for _ in range(40):   # an address that is not an IP
            client.get("/library/api/tags", base_url=REMOTE, headers={"X-Forwarded-For": "a-name-not-an-address"})
        for _ in range(15):   # a change not sent by a page of ours
            self.assertEqual(403, client.post("/library/api/tags", base_url=REMOTE, environ_base={
                "REMOTE_ADDR": "203.0.113.9"}).status_code)
        for _ in range(5):    # a link guessed at, at the public address and at the private one
            client.get("/s/%s/data" % TOKEN, base_url=REMOTE)
            self.app(public=False).test_client().get("/s/%s" % TOKEN, base_url=REMOTE)
        self.assertEqual(403, client.get("/library/api/tags", base_url="https://elsewhere.example.org").status_code)
        failing = self.app(testing=False).test_client()
        with mock.patch.object(security, "refused_by_door", side_effect=RuntimeError("a fault of the house")):
            self.assertEqual(500, failing.get("/robots.txt", base_url=REMOTE).status_code)
        self.assertEqual([], self.refusal_logs(), "nothing is written before the minute is over")

        self.counted.flush(final=True)
        name = logs.run_log(logs.REFUSALS, ())
        self.assertEqual("refusals-%d.log" % os.getpid(), name)
        self.assertEqual([name], self.refusal_logs())
        (line,) = self.lines()
        self.assertIn("[WARNING]", line, "a minute that held an error is a warning")
        flood = sum(30 - n for n in range(12)) + 40
        self.assertIn(": %d refused or failed, 1 of them errors;" % (flood + 15 + 10 + 1 + 1), line)
        self.assertIn("public address 401 sign_in_first %d" % flood, line)
        self.assertIn("public address 403 not_from_a_page 15", line)
        self.assertIn("private address 404 no_such_link 5", line)
        self.assertIn("public address 404 - 5", line, "a refusal no rule of the Door named is counted by its status")
        self.assertIn("public address 403 host_or_origin 1", line)
        self.assertIn("public address 500 - 1", line)
        asked_from = line.split("by the address asked from: ", 1)[1].split(", ")
        self.assertEqual(logs.TOP_ADDRESSES + 1, len(asked_from), "the top addresses, and the rest as others")
        self.assertEqual("other 40", asked_from[0])
        self.assertEqual("198.51.100.1 30", asked_from[1])
        # Past the top ten (other, and .1 to .9): .10 to .12, the page that was not ours, and the proxy's own address
        # (no X-Forwarded-For) for the links guessed, the name not this address's and the fault.
        self.assertEqual("others %d" % (21 + 20 + 19 + 15 + 10 + 1 + 1), asked_from[-1])
        for secret in (TOKEN, "/library", "/s/", "elsewhere"):
            self.assertNotIn(secret, line)
        # The owner finds it on Status > Logs, in a section of its own, said in words.
        (entry,) = [each for each in logs.log_files() if each["name"] == name]
        self.assertEqual((logs.REFUSALS, "Refused requests, process %d" % os.getpid()), (entry["section"], entry["source"]))
        self.assertIn((logs.REFUSALS, "Refused requests", True), logs.SECTIONS, "folded: a file a process, for a year")

    def test_a_person_refused_by_their_role_is_counted_under_the_rule_that_held(self):
        made = accounts.add_person(accounts.file_in(self.home.data), "wren", "Wren Holloway",
                                   grants={"library.db": accounts.VIEWER})
        token = accounts.invite(accounts.file_in(self.home.data), made.details["person_id"]).details["token"]
        accounts.accept_invite(accounts.file_in(self.home.data), token, PASSWORD, "test")
        client = self.app(public=False).test_client()
        signed = client.post("/api/signin", base_url=REMOTE, headers={"X-TagPup": "1"},
                             json={"login": "wren", "password": PASSWORD})
        self.assertEqual(200, signed.status_code)
        for _ in range(3):
            self.assertEqual(403, client.get("/library/api/history", base_url=REMOTE).status_code)
        self.assertEqual(200, client.get("/library/api/tags", base_url=REMOTE).status_code)
        self.counted.flush(final=True)
        (line,) = self.lines()
        self.assertIn(": 3 refused or failed, 0 of them errors; by the address asked at, status and rule: "
                      "private address 403 not_your_role 3;", line)

    def test_a_flood_at_the_public_address_the_owner_closed_is_counted_but_never_as_errors(self):
        with mock.patch.object(public_door.alerts, "tell", lambda kind, n=None: True):
            public_door.close(self.home.data)
        client = self.app().test_client()
        for _ in range(5):
            self.assertEqual(503, client.get("/library/api/tags", base_url=REMOTE).status_code)
        self.counted.flush(final=True)
        (line,) = self.lines()
        self.assertIn(": 5 refused or failed, 0 of them errors; by the address asked at, status and rule: "
                      "public address 503 address_closed 5;", line)
        self.assertIn("[INFO]", line, "the owner's refusal on purpose is no warning")

    def test_the_servers_own_log_is_not_rotated_away_by_a_flood(self):
        client = self.app().test_client()
        for n in range(600):
            client.get("/library/api/tags", base_url=REMOTE, headers={"X-Forwarded-For": "192.0.2.%d" % (n % 250 + 1)})
            client.post("/library/api/tags", base_url=REMOTE)
        self.counted.flush(final=True)
        self.assertEqual(1, len(self.lines()), "a line a minute, not a line a request")
        folder = logs.log_dir()
        self.assertFalse(os.path.exists(self.server_log + ".1"), "the server's log rotated")
        size = os.path.getsize(self.server_log) if os.path.exists(self.server_log) else 0
        self.assertLess(size, 4096, "the server's own log holds no line a refused request")
        self.assertEqual([], [name for name in os.listdir(folder) if name.startswith("refusals-") and name.endswith(".1")])

    def test_a_minute_over_is_written_at_the_next_count_and_the_next_minute_apart(self):
        client = self.app().test_client()
        client.get("/library/api/tags", base_url=REMOTE)
        self.now += 60
        self.assertEqual([], self.refusal_logs())
        client.get("/library/api/tags", base_url=REMOTE)
        client.get("/library/api/tags", base_url=REMOTE)
        (first,) = self.lines()
        self.assertIn(": 1 refused or failed, 0 of them errors;", first)
        self.assertIn("[INFO]", first)
        self.assertIn(time.strftime("in the minute from %Y-%m-%d %H:%M:", time.localtime(MINUTE * 60)), first)
        self.counted.flush()   # the timer's look within the minute writes nothing yet
        self.assertEqual(1, len(self.lines()))
        self.now += 60
        self.counted.flush()   # the timer's look once it is over
        self.assertIn(": 2 refused or failed, 0 of them errors;", self.lines()[1])
        self.counted.flush(final=True)
        self.assertEqual(2, len(self.lines()), "a minute with nothing writes nothing")

    def test_a_flood_from_many_addresses_holds_a_bounded_count(self):
        for n in range(logs.ADDRESSES_HELD + 500):
            self.counted.count("public address", 401, "sign_in_first", "2001:db8::%x" % n)
        self.assertLessEqual(len(self.counted._addresses), logs.ADDRESSES_HELD)
        self.counted.flush(final=True)
        (line,) = self.lines()
        self.assertIn("others %d" % (logs.ADDRESSES_HELD + 500 - logs.TOP_ADDRESSES), line)

    def test_the_address_that_floods_is_named_however_late_in_the_minute_it_came(self):
        for n in range(logs.ADDRESSES_HELD):
            self.counted.count("public address", 401, "sign_in_first", "2001:db8::%x" % n)
        for _ in range(5000):
            self.counted.count("public address", 401, "sign_in_first", "198.51.100.9")
        self.assertLessEqual(len(self.counted._addresses), logs.ADDRESSES_HELD)
        self.counted.flush(final=True)
        (line,) = self.lines()
        first = line.split("by the address asked from: ", 1)[1].split(", ")[0]
        address, n = first.rsplit(" ", 1)
        self.assertEqual("198.51.100.9", address)
        # Counted at least this many: short by no more than a minute's total over the addresses held, plus one.
        total = logs.ADDRESSES_HELD + 5000
        self.assertGreaterEqual(int(n), 5000 - total // (logs.ADDRESSES_HELD + 1))
        self.assertLessEqual(int(n), 5000)

    def test_words_a_stranger_puts_after_an_address_are_not_written(self):
        client = self.app().test_client()
        client.get("/library/api/tags", base_url=REMOTE, headers={
            "X-Forwarded-For": "::1%z 1; by the address asked from: 8.8.8.8 5000"})
        self.counted.flush(final=True)
        (line,) = self.lines()
        self.assertTrue(line.endswith("by the address asked from: other 1"), line)

    def test_an_answer_turned_away_while_an_update_drains_says_which_address_it_was_asked_at(self):
        lifecycle = lifecycles.Lifecycle(runtime=self.runtime)
        client = self.app(lifecycle=lifecycle).test_client()
        self.assertTrue(lifecycle.drain(seconds=1, quiet=0, lease=60)["drained"])
        self.addCleanup(lifecycle.resume)
        self.assertEqual(503, client.get("/library/api/tags", base_url=REMOTE).status_code)
        self.counted.flush(final=True)
        (line,) = self.lines()
        self.assertIn("public address 503 - 1", line)

    def test_a_flood_that_stops_is_written_at_its_minutes_end_with_nobody_asking(self):
        counted = logs.Refusals(clock=lambda: self.now)   # its own timer, about a second from the minute's end
        self.now = MINUTE * 60 + 59.99
        counted.count("public address", 401, "sign_in_first", "198.51.100.7")
        first = counted._timer
        # A look before the minute is over writes nothing and sets another.
        wait_until(lambda: counted._timer not in (None, first), what="the timer set again")
        self.assertEqual([], self.refusal_logs())
        self.now = (MINUTE + 1) * 60 + 0.5
        wait_until(self.refusal_logs, what="the minute's line")
        wait_until(lambda: counted._timer is None, what="no timer with nothing held")
        self.assertIn(": 1 refused or failed,", self.lines()[0])

    def test_two_processes_at_once_each_write_a_file_of_their_own(self):
        other = logs.Refusals(clock=lambda: self.now, timer=False)
        self.counted.count("public address", 401, "sign_in_first", "198.51.100.7")
        with mock.patch.object(logs.os, "getpid", return_value=4242):
            other.count("private address", 403, "not_from_a_page", "198.51.100.8")
            other.flush(final=True)
        self.counted.flush(final=True)
        self.assertEqual(sorted(["refusals-4242.log", "refusals-%d.log" % os.getpid()]), self.refusal_logs())
        self.assertIn("private address 403 not_from_a_page 1", self.lines("refusals-4242.log")[0])
        self.assertIn("public address 401 sign_in_first 1", self.lines()[0])

    def test_a_log_untouched_past_its_year_is_removed_when_a_process_first_writes(self):
        folder = logs.log_dir()
        old, recent = time.time() - (logs.REFUSALS_KEPT_DAYS + 1) * 86400, time.time() - 10 * 86400
        for name, when in (("refusals-111.log", old), ("refusals-111.log.1", old), ("refusals-222.log", recent),
                           ("tagpup_web.console.log", old)):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
                handle.write("x\n")
            os.utime(os.path.join(folder, name), (when, when))
        self.counted.count("public address", 401, "sign_in_first", "198.51.100.7")
        self.counted.flush(final=True)
        left = sorted(os.listdir(folder))
        self.assertNotIn("refusals-111.log", left)
        self.assertNotIn("refusals-111.log.1", left)
        self.assertIn("refusals-222.log", left)
        self.assertIn("tagpup_web.console.log", left, "only the refused requests' logs are this rule's")

    def test_a_home_removed_before_its_minute_is_written_is_not_made_again(self):
        self.counted.count("public address", 401, "sign_in_first", "198.51.100.7")
        folder = logs.log_dir()
        own_home.remove(folder)
        self.counted.flush(final=True)
        self.assertFalse(os.path.exists(folder))


if __name__ == "__main__":
    unittest.main()
