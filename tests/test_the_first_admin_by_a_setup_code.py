"""The owner starts TagPup in a container the first time, reads the setup code in its log and makes the first admin with
it at the private address (Integration, I91; docs/plans/linux-install.md, "The setup code", Q11).

The start prints one line holding the code, to stdout, and keeps only its digest in memory: no file under the home holds
the code or its hash, the log included. Why a start minted none, and the claim that made the admin, are said at stdout
too (`docker logs`, all a container's owner reads before an admin exists), and logged. The private address then answers the claim and the sign-in page alone while no
accounts file is there (auth.SETTING_UP); every other route is 503, and with that arm taken away the claim is too. The
public door and a server outside a container never take a claim; the local door makes the first admin as before. Two
claims at once make one admin, the loser told 404 as a route not there; a wrong code is counted before any password is
hashed, the tenth ends the code, and the right one after it is refused in the one sentence a wrong, an expired, a
replaced and a never printed code all get. A claim that fails in its write, after the file was made, leaves nobody
with an account, and the next start prints a new code that makes the admin. A home that holds a library or someone's
account prints no code, and says why.

Each test in a home of its own, through Flask's test client; fictional names and example.org only.
"""
import base64
import contextlib
import hashlib
import io
import logging
import os
import re
import sqlite3
import sys
import unittest
from unittest import mock

from flask.testing import FlaskClient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import own_home  # noqa: E402

import tagpup_web  # noqa: E402
from tagpup.core import durations, serving  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402

HOST, PUBLIC = "photos.example.org", "door.example.org"
PRIVATE_URL, PUBLIC_URL, LOCAL = "https://" + HOST, "https://" + PUBLIC, "http://localhost"
SIGNED = {"X-TagPup": "1"}
PASSWORD = "a long meadow walk"
CLAIM = "/api/accounts/first-admin"
ADDRESS = "100.64.0.7"
SAID = re.compile(r"setup code for the first admin is (\S+) \.")


def through(sidecar):
    """A test client whose requests come from `sidecar`, as a container's remote doors take them (security.own_proxy)."""
    class Through(FlaskClient):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.environ_base["REMOTE_ADDR"] = sidecar
    return Through


class AContainersFirstStart(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST + "," + PUBLIC,
                                                       "TAGPUP_PUBLIC_HOST": PUBLIC, serving.CONTAINER: "1"}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_setup_code()
        self.addCleanup(accounts.forget_setup_code)
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        self.accounts = accounts.file_in(self.home.data)
        runtime = Runtime()
        self.private, self.public, self.local = (
            web.create_app(runtime=runtime, door=door, public=public)
            for door, public in ((security.REMOTE_DOOR, False), (security.REMOTE_DOOR, True), (security.LOCAL_DOOR, False)))
        self.private.testing = self.public.testing = self.local.testing = True
        self.private.test_client_class = through(serving.TAILNET_SIDECAR)
        self.public.test_client_class = through(serving.FUNNEL_SIDECAR)
        self.printed = []

    def start(self):
        """The server's start as tagpup_web.main makes it: the code minted and its one line printed, or why not said;
        the code, or None. What it wrote to stdout is kept in self.printed."""
        lines = self.stdout_of(lambda: tagpup_web.say_setup_code(self.home.data, auth.private_address()))
        self.assertLessEqual(len(lines), 1, "one line a start")
        codes = [found.group(1) for found in map(SAID.search, lines) if found]
        return codes[0] if codes else None

    def stdout_of(self, work):
        """The lines `work()` writes to stdout, kept in self.printed too."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            work()
        lines = out.getvalue().splitlines()
        self.printed.extend(lines)
        return lines

    def claim(self, code, app=None, base=PRIVATE_URL, login="warden", headers=None):
        return (app or self.private).test_client().post(
            CLAIM, base_url=base, headers={**SIGNED, "X-Forwarded-For": ADDRESS, **(headers or {})},
            json={"code": code, "login": login, "display_name": "Ada Warden", "password": PASSWORD})

    def assert_refused(self, reply):
        self.assertEqual((400, accounts.SETUP_CODE_REFUSED), (reply.status_code, reply.get_json()["error"]))


class TheOwnerClaimsTheFirstAdmin(AContainersFirstStart):
    def test_the_printed_code_makes_the_admin_at_the_private_address_who_then_signs_in(self):
        code = self.start()
        self.assertGreaterEqual(len(base64.urlsafe_b64decode(code + "==")) * 8, accounts.SETUP_CODE_BITS)
        line = self.printed[0]
        self.assertIn(PRIVATE_URL + "/signin#setup", line, "where to paste it: the private address, never the public")
        self.assertIn(durations.said(accounts.SETUP_CODE_LIFETIME), line)
        client = self.private.test_client()
        for page in ("/signin", "/signin/signin.js", "/signin/signin.css", "/common/api.js", "/common/door.css",
                     "/help", "/about", "/privacy", "/terms"):   # the pages the sign-in page's footer links
            with self.subTest(page=page):
                self.assertEqual(200, client.get(page, base_url=PRIVATE_URL).status_code)
        replies = []
        with self.assertLogs("tagpup.web.accounts_routes", "INFO") as logged:
            # A cookie of a home before reaches the page still: nobody is signed in while nobody has an account.
            said = self.stdout_of(lambda: replies.append(
                self.claim(code, headers={"Cookie": "%s=a-session-of-another-home" % auth.COOKIE})))
        reply = replies[0]
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual(1, reply.get_json()["changed"])
        self.assertIn("the admin was made at", logged.output[-1])
        self.assertIn("from %s." % ADDRESS, logged.output[-1])
        self.assertEqual(1, len(said), "the claim said where the code was printed, as a claim by someone else would be")
        self.assertTrue(said[0].startswith("TagPup: the admin was made at "), said)
        self.assertIn("from %s." % ADDRESS, said[0])
        self.assertNotIn(code, said[0] + logged.output[-1])
        added = accounts.events(self.accounts, kind="added")
        self.assertEqual([(reply.get_json()["person_id"], ADDRESS)], [(event[1], event[3]) for event in added])
        signed = client.post("/api/signin", base_url=PRIVATE_URL, headers=SIGNED,
                             json={"login": "warden", "password": PASSWORD})
        self.assertEqual(200, signed.status_code, signed.get_data(as_text=True))
        self.assertEqual(404, self.claim(code, login="rook").status_code, "made once: the claim is a route not there")
        self.assertEqual(["warden"], [person["login"] for person in accounts.people(self.accounts)])

    def test_a_claim_the_sidecar_forwards_with_no_address_is_not_said_to_be_from_the_sidecar(self):
        code = self.start()
        replies = []
        said = self.stdout_of(lambda: replies.append(self.claim(code, headers={"X-Forwarded-For": ""})))
        self.assertEqual(200, replies[0].status_code, replies[0].get_data(as_text=True))
        self.assertIn("from an address the proxy did not give.", said[0])
        self.assertNotIn(serving.TAILNET_SIDECAR, said[0])

    def test_the_public_door_and_a_server_outside_a_container_take_no_claim_and_this_pc_makes_it_as_before(self):
        code = self.start()
        self.assertEqual(503, self.claim(code, app=self.public, base=PUBLIC_URL).status_code, "the public door never")
        with mock.patch.dict(os.environ):
            del os.environ[serving.CONTAINER]
            self.assertEqual(503, self.claim(code).status_code, "outside a container the door is shut as before")
        self.assertFalse(accounts.is_there(self.accounts))
        made = self.local.test_client().post(CLAIM, base_url=LOCAL, json={"login": "warden", "display_name": "Ada Warden",
                                                                          "password": PASSWORD})
        self.assertEqual(200, made.status_code, made.get_data(as_text=True))
        self.assertEqual(404, self.claim(code, login="rook").status_code)
        self.assertEqual(403, self.claim(code, app=self.public, base=PUBLIC_URL, login="rook").status_code,
                         "the public door refuses the first admin's route whoever asks")
        self.assertEqual(["warden"], [person["login"] for person in accounts.people(self.accounts)])

    def test_with_the_arm_taken_away_the_claim_is_503_and_every_other_route_is_503_until_the_admin_is_made(self):
        code = self.start()
        with mock.patch.object(auth, "SETTING_UP", frozenset()):
            self.assertEqual(503, self.claim(code).status_code)
            self.assertEqual(503, self.private.test_client().get("/signin", base_url=PRIVATE_URL).status_code)
        client = self.private.test_client()
        for method, route in (("GET", "/"), ("GET", "/api/me"), ("GET", "/welcome"), ("GET", "/api/signin/providers"),
                              ("POST", "/api/signin"), ("POST", "/api/signin/passkey/options"), ("GET", "/api/databases"),
                              ("POST", "/api/accounts/add"), ("HEAD", "/signin")):
            with self.subTest(route=route, method=method):
                reply = client.open(route, method=method, base_url=PRIVATE_URL, headers=SIGNED, json={})
                self.assertEqual(503, reply.status_code)
        self.assertFalse(accounts.is_there(self.accounts))

    def test_two_claims_at_once_make_one_admin_and_the_other_is_told_404(self):
        code = self.start()
        real, other = accounts.hash_password, []

        def hashing(password, cost=None):
            # The second claim comes in while the first hashes its password, between its check and its write.
            if not other:
                other.append(None)
                other[0] = accounts.make_first_admin(self.accounts, "rook", "Rook Ashby", PASSWORD, code=code,
                                                     address="100.64.0.8")
            return real(password, cost)
        with mock.patch.object(accounts, "hash_password", side_effect=hashing):
            reply = self.claim(code)
        self.assertEqual(1, other[0].changed, other[0].refused)
        self.assertEqual(404, reply.status_code)
        self.assertEqual(["rook"], [person["login"] for person in accounts.people(self.accounts)])

    def test_a_wrong_code_hashes_nothing_the_tenth_ends_it_and_the_right_one_after_is_refused_alike(self):
        code = self.start()
        with mock.patch.object(accounts, "hash_password", wraps=accounts.hash_password) as hashed:
            for attempt in range(accounts.SETUP_CODE_ATTEMPTS - 2):
                self.assert_refused(self.claim("not-the-code-%d" % attempt))
            self.assert_refused(self.claim(""))
            self.assert_refused(self.private.test_client().post(
                CLAIM, base_url=PRIVATE_URL, headers=SIGNED,
                json={"code": 7, "login": "warden", "display_name": "Ada Warden", "password": PASSWORD}))
            self.assertEqual(0, hashed.call_count, "a wrong code takes no hashing turn")
            self.assert_refused(self.claim(code))
        self.assertFalse(accounts.is_there(self.accounts))
        fresh = self.start()
        self.assertNotEqual(code, fresh, "a restart is the way on")
        self.assertEqual(200, self.claim(fresh).status_code)

    def test_a_code_that_ends_while_its_claim_hashes_leaves_nobody_and_the_next_start_prints_one_that_works(self):
        code = self.start()
        real, clock, ended = accounts.hash_password, accounts._tick, []
        later = clock() + accounts.SETUP_CODE_LIFETIME.total_seconds() + 1

        def hashing(password, cost=None):
            ended.append(True)   # the code's hour ends between the claim's check and its write, which makes the tables
            return real(password, cost)
        with mock.patch.object(accounts, "hash_password", side_effect=hashing),                 mock.patch.object(accounts, "_tick", side_effect=lambda: later if ended else clock()):
            self.assert_refused(self.claim(code))
        self.assertTrue(accounts.is_there(self.accounts), "the write made the file before it refused")
        self.assertFalse(accounts.has_people(self.accounts))
        fresh = self.start()
        self.assertIsNotNone(fresh, "nobody has an account: the restart the refusal names prints a new code")
        self.assertEqual(200, self.claim(fresh).status_code)
        self.assertEqual(["warden"], [person["login"] for person in accounts.people(self.accounts)])

    def test_a_claim_whose_write_fails_leaves_a_file_not_made_and_the_next_start_prints_one_that_works(self):
        code = self.start()
        with mock.patch.object(accounts.store, "add_person", side_effect=sqlite3.OperationalError("disk I/O error")):
            self.assertEqual(503, self.claim(code).status_code)
        self.assertTrue(accounts.is_there(self.accounts), "SQLite made the file; its tables went with the write")
        self.assertFalse(accounts.has_people(self.accounts))
        fresh = self.start()
        self.assertIsNotNone(fresh, "a commit that fails leaves no admin: the next start mints another")
        self.assertEqual(200, self.private.test_client().get("/signin", base_url=PRIVATE_URL).status_code)
        self.assertEqual(200, self.claim(fresh).status_code)
        self.assertEqual(["warden"], [person["login"] for person in accounts.people(self.accounts)])

    def test_a_code_past_its_time_replaced_by_a_restart_or_never_printed_is_refused_in_one_sentence(self):
        first = self.start()
        second = self.start()
        self.assertNotEqual(first, second)
        self.assert_refused(self.claim(first))
        later = accounts._tick() + accounts.SETUP_CODE_LIFETIME.total_seconds() + 1
        with mock.patch.object(accounts, "_tick", return_value=later):
            self.assert_refused(self.claim(second))
        accounts.forget_setup_code()
        self.assert_refused(self.claim(second))
        self.assertFalse(accounts.is_there(self.accounts))


class WhatTheStartPrints(AContainersFirstStart):
    def test_after_start_no_file_under_the_home_holds_the_code_or_its_hash(self):
        os.makedirs(os.path.join(self.home.data, "logs"), exist_ok=True)
        handler = logging.FileHandler(os.path.join(self.home.data, "logs", "server.log"), encoding="utf-8")
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        level = root.level
        root.setLevel(logging.DEBUG)
        self.addCleanup(root.setLevel, level)
        code = self.start()
        self.assert_refused(self.claim("not-the-code"))
        self.assertEqual(200, self.claim(code).status_code)
        handler.close()
        digest = hashlib.sha256(code.encode("utf-8")).digest()
        secrets = [code.encode("utf-8"), digest, digest.hex().encode("ascii"), base64.b64encode(digest),
                   base64.urlsafe_b64encode(digest).rstrip(b"=")]
        looked = 0
        for folder, _dirs, files in os.walk(self.home.root):
            for name in files:
                with open(os.path.join(folder, name), "rb") as held:
                    data = held.read()
                looked += 1
                for secret in secrets:
                    self.assertNotIn(secret, data, name)
        self.assertGreaterEqual(looked, 2, "the log and the accounts file were looked in")

    def test_a_home_with_a_library_or_no_private_address_says_why_at_stdout_and_one_out_of_a_container_nothing(self):
        with mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": PUBLIC}), self.assertLogs("tagpup_web", "INFO") as logged:
            self.assertIsNone(self.start())
        self.assertEqual([accounts.NO_CODE_DOOR], [record.getMessage() for record in logged.records])
        with mock.patch.dict(os.environ):
            del os.environ[serving.CONTAINER]
            self.assertIsNone(self.start())
        library_actions.create(self.home.library("library.db"))
        with self.assertLogs("tagpup_web", "INFO") as logged:
            self.assertIsNone(self.start())
        self.assertEqual([accounts.NO_CODE_LIBRARY], [record.getMessage() for record in logged.records])
        # `docker logs` is all the owner reads before an admin exists: each sentence there too, and no code.
        self.assertEqual(["TagPup: " + accounts.NO_CODE_DOOR, "TagPup: " + accounts.NO_CODE_LIBRARY], self.printed)
        self.assert_refused(self.claim("anything"))
        self.assertFalse(accounts.is_there(self.accounts))

    def test_a_home_whose_admin_was_made_at_this_pc_prints_no_code_and_says_why(self):
        self.assertEqual(200, self.local.test_client().post(
            CLAIM, base_url=LOCAL, json={"login": "warden", "display_name": "Ada Warden", "password": PASSWORD}
        ).status_code)
        with self.assertLogs("tagpup_web", "INFO") as logged:
            self.assertIsNone(self.start())
        self.assertEqual([accounts.NO_CODE_ACCOUNTS], [record.getMessage() for record in logged.records])
        self.assertEqual(["TagPup: " + accounts.NO_CODE_ACCOUNTS], self.printed)
        self.assertEqual(404, self.claim("anything", login="rook").status_code)

if __name__ == "__main__":
    unittest.main()
