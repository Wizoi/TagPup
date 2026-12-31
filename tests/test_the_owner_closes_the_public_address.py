"""The owner closes the public address in a flood (Integration, I99; docs/plans/door-hardening.md, DH5a): the CLI at
this PC asks the running server, the switch's one writer (owner, 2026-12-30, Q-H10); the next request at the public
address is answered one short sentence as plain text, before anything of the accounts is read; a relative signed in
through it is signed out, at the private address too (Q-H2); the private address and this PC keep working; it stays
closed across a restart; reopening, which asks first, brings back no session. A sign-in already past the Door when
it closes opens no session there; a close a crash cut after its switch file is finished by the next start; a switch file that cannot be looked at is closed; what a stranger is told is one
line of a bounded length. Each test in a home of its own, through Flask's test client. Fictional names only.
"""
import contextlib
import datetime
import io
import json
import os
import sys
import types
import unittest
import urllib.error
import urllib.parse
from unittest import mock

from click.testing import CliRunner

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import own_home  # noqa: E402

import tagpup_cli  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup import launcher  # noqa: E402
from tagpup.core import serving  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, alerts, public_door  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402

HOST = "photos.example.org"
REMOTE = "https://" + HOST
PASSWORD = "a long meadow walk"
SIGNED = {"X-TagPup": "1"}
CLOSE, OPEN, STATE = ("/api/activity/public-address/close", "/api/activity/public-address/open",
                      "/api/activity/public-address")
SENTENCE = "The family photos are resting for a while: back soon."
START = datetime.datetime.now(datetime.timezone.utc)
PORT = 8090


def at(minutes):
    """The accounts' clock `minutes` after the test began."""
    return mock.patch.object(accounts, "_now", lambda: START + datetime.timedelta(minutes=minutes))


class AHomeWithAPublicAddress(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST, "TAGPUP_PUBLIC_HOST": HOST}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        library_actions.create(self.home.library("library.db"))
        self.accounts = accounts.file_in(self.home.data)
        self.admin = accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD).details["person_id"]
        made = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway",
                                   grants={"library.db": accounts.CONTRIBUTOR})
        token = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        accounts.accept_invite(self.accounts, token, PASSWORD, "test")
        self.told = []
        self.enterContext(mock.patch.object(alerts, "tell", lambda kind, n=None: self.told.append(kind) or True))
        runtime = Runtime()
        self.public, self.private, self.local = (
            web.create_app(runtime=runtime, door=door, public=public)
            for door, public in ((security.REMOTE_DOOR, True), (security.REMOTE_DOOR, False), (security.LOCAL_DOOR, False)))
        self.public.testing = self.private.testing = self.local.testing = True

    def signed_in(self, app, login):
        client = app.test_client()
        reply = client.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": login, "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return client

    def at_the_private_address(self, public_client):
        """The relative's browser at the private address, sending the cookie the public address gave it."""
        private = self.private.test_client()
        private.set_cookie(auth.COOKIE, public_client.get_cookie(auth.COOKIE, domain=HOST).value, domain=HOST)
        return private

    def events(self, kind):
        return [detail for _at, _who, said, _address, detail, *_ in accounts.events(self.accounts) if said == kind]

    def assert_told_the_sentence(self, reply, sentence):
        self.assertEqual((503, sentence), (reply.status_code, reply.get_data(as_text=True)))
        self.assertTrue(reply.content_type.startswith("text/plain"), reply.content_type)
        for header in ("X-TagPup-Updating", "Retry-After", "Set-Cookie"):
            self.assertNotIn(header, reply.headers, "nothing a page would wait out and send again")


class TheCLIClosesItAtThisPC(AHomeWithAPublicAddress):
    """The owner runs `TagPup CLI.cmd public-address close` while a flood comes in at the public address."""

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, {"LOCALAPPDATA": os.path.join(tagpup_config.home(), "user")}))
        del os.environ[launcher.ENV]   # put back by the patch above
        launcher.say_where({"tagpup": PORT}, "20261231-000000-0a1b2c3d4e5f", "a-token")
        self.this_pc = self.local.test_client()

    def answered(self, request, timeout=None):
        """The CLI's request to the server, answered by the local door's app: its transport alone stood in for."""
        address = urllib.parse.urlsplit(request.full_url)
        reply = self.this_pc.open(address.path, method=request.get_method(), data=request.data,
                                  content_type=request.get_header("Content-type"))
        body = reply.get_data()
        if reply.status_code != 200:
            raise urllib.error.HTTPError(request.full_url, reply.status_code, "", {}, io.BytesIO(body))
        return contextlib.nullcontext(types.SimpleNamespace(status=200, read=lambda: body))

    def run_cli(self, *args, typed=None):
        with mock.patch.object(serving.LOCAL, "open", self.answered):
            return CliRunner().invoke(tagpup_cli.cli, list(args), input=typed)

    def test_a_flood_then_the_cli_closes_it_the_relative_is_signed_out_and_reopening_brings_back_no_session(self):
        relative = self.signed_in(self.public, "tamsin")
        relative_privately = self.at_the_private_address(relative)
        self.assertEqual(200, relative_privately.get("/api/me", base_url=REMOTE).status_code, "a public session works "
                         "at the private address too")
        owner = self.signed_in(self.private, "warden")
        stranger = self.public.test_client()
        flood = [stranger.get("/library/api/tags", base_url=REMOTE).status_code for _ in range(20)]
        self.assertEqual([401] * 20, flood)

        closed = self.run_cli("public-address", "close", "--sentence", SENTENCE)
        self.assertEqual(0, closed.exit_code, closed.output)
        self.assertIn("The public address is closed.", closed.output)
        self.assertIn("Sessions opened there signed out: 1.", closed.output)

        with mock.patch.object(auth.accounts, "session", side_effect=AssertionError("the accounts were read")), \
                mock.patch.object(auth.accounts, "is_there", side_effect=AssertionError("the accounts were read")):
            for path in ("/library/api/tags", "/signin", "/api/signin", "/s/a-link-token", "/"):
                self.assert_told_the_sentence(stranger.get(path, base_url=REMOTE), SENTENCE)
            self.assert_told_the_sentence(relative.get("/api/me", base_url=REMOTE), SENTENCE)
            self.assert_told_the_sentence(relative.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={
                "login": "tamsin", "password": PASSWORD}), SENTENCE)
        self.assertEqual(401, relative_privately.get("/api/me", base_url=REMOTE).status_code, "signed out everywhere")
        self.assertEqual(200, owner.get("/api/me", base_url=REMOTE).status_code, "the private address keeps working")
        self.assertEqual(200, self.this_pc.get("/library/api/tags").status_code, "this PC keeps working")
        self.assertEqual(["by this PC, 1 sessions ended"], self.events(accounts.PUBLIC_ADDRESS_CLOSED))
        self.assertEqual([alerts.ADDRESS_CLOSED], self.told)

        # A second server of the home (a hand-over) and a restart: closed still, nothing ended or told again.
        again = web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR, public=True)
        self.assert_told_the_sentence(again.test_client().get("/", base_url=REMOTE), SENTENCE)
        self.assertEqual(0, public_door.settle(tagpup_config.data_dir()).changed)
        twice = self.run_cli("public-address", "close", "--sentence", SENTENCE)
        self.assertIn("The public address was closed already.", twice.output)
        self.assertEqual((1, [alerts.ADDRESS_CLOSED]), (len(self.events(accounts.PUBLIC_ADDRESS_CLOSED)), self.told))

        declined = self.run_cli("public-address", "open", typed="n\n")
        self.assertEqual(1, declined.exit_code, declined.output)
        self.assertTrue(public_door.closed(tagpup_config.data_dir()), "asked first, and declined: still closed")
        opened = self.run_cli("public-address", "open", typed="y\n")
        self.assertEqual(0, opened.exit_code, opened.output)
        self.assertIn("The public address is open again.", opened.output)
        self.assertEqual(["by this PC"], self.events(accounts.PUBLIC_ADDRESS_OPENED))
        self.assertEqual([alerts.ADDRESS_CLOSED, alerts.ADDRESS_OPENED], self.told)
        self.assertEqual(401, relative.get("/api/me", base_url=REMOTE).status_code, "no session comes back")
        self.assertEqual(401, stranger.get("/library/api/tags", base_url=REMOTE).status_code, "the address answers")
        self.assertIn("was open already", self.run_cli("public-address", "open", "--yes").output)

    def test_a_close_whose_accounts_write_fails_says_it_is_closed_and_to_run_it_again(self):
        self.signed_in(self.public, "tamsin")
        with mock.patch.object(accounts, "public_address_switched", side_effect=Unavailable("The accounts are busy.")):
            cut = self.run_cli("public-address", "close", "--sentence", SENTENCE)
        self.assertEqual(1, cut.exit_code, cut.output)
        self.assertIn("The public address is closed", cut.output)
        self.assertIn("The accounts are busy.", cut.output)
        self.assertIn("Run close again.", cut.output)
        again = self.run_cli("public-address", "close", "--sentence", SENTENCE)
        self.assertIn("Sessions opened there signed out: 1.", again.output)

    def test_a_proxy_on_this_pc_and_another_address_change_nothing(self):
        sentence = security.this_pc_only(CLOSE)
        elsewhere = self.this_pc.post(CLOSE, json={}, environ_base={"REMOTE_ADDR": "192.168.1.20"})
        proxied = self.this_pc.post(CLOSE, json={}, headers={"X-Forwarded-For": "203.0.113.7"})
        for reply in (elsewhere, proxied):
            self.assertEqual((403, sentence), (reply.status_code, reply.get_json()["error"]))
        self.assertFalse(public_door.closed(tagpup_config.data_dir()), "nothing written")

    def test_a_sentence_that_is_not_one_short_line_is_refused_and_none_given_is_the_plain_one(self):
        for typed in ("x" * (public_door.MOST + 1), "two\nlines"):
            refused = self.run_cli("public-address", "close", "--sentence", typed)
            self.assertEqual((1, True), (refused.exit_code, public_door.NOT_A_SENTENCE in refused.output))
        self.assertFalse(public_door.closed(tagpup_config.data_dir()))
        self.assertEqual(0, self.run_cli("public-address", "close").exit_code)
        self.assert_told_the_sentence(self.public.test_client().get("/", base_url=REMOTE), public_door.CLOSED_SENTENCE)


class TheAdminAtThePrivateAddress(AHomeWithAPublicAddress):
    def test_the_admin_closes_it_and_confirms_before_opening_it_and_the_public_address_reaches_neither(self):
        with at(0):
            admin = self.signed_in(self.private, "warden")
        with at(60):
            closed = admin.post(CLOSE, base_url=REMOTE, headers=SIGNED, json={"sentence": SENTENCE})
            self.assertEqual((200, True, 1, SENTENCE), (closed.status_code, closed.get_json()["closed"],
                                                       closed.get_json()["changed"], closed.get_json()["sentence"]))
            asked = admin.post(OPEN, base_url=REMOTE, headers=SIGNED, json={})
            self.assertEqual((409, public_door.CONFIRM_TO_OPEN, ["password"], True),
                             (asked.status_code, asked.get_json()["error"], asked.get_json()["ways"],
                              asked.get_json()["closed"]))
            self.assertEqual(200, admin.post("/api/account/confirm", base_url=REMOTE, headers=SIGNED,
                                             json={"password": PASSWORD}).status_code)
            opened = admin.post(OPEN, base_url=REMOTE, headers=SIGNED, json={})
        self.assertEqual((200, False, 1), (opened.status_code, opened.get_json()["closed"], opened.get_json()["changed"]))
        self.assertEqual(["by person %d, 0 sessions ended" % self.admin],
                         self.events(accounts.PUBLIC_ADDRESS_CLOSED))
        self.assertEqual(["by person %d" % self.admin], self.events(accounts.PUBLIC_ADDRESS_OPENED))
        relative = self.signed_in(self.public, "tamsin")
        for route in (STATE, CLOSE):
            self.assertEqual(404, relative.open(route, method="GET" if route == STATE else "POST", base_url=REMOTE,
                                                headers=SIGNED, json=None if route == STATE else {}).status_code,
                             "not served at the public address")
        refused = self.at_the_private_address(relative).post(CLOSE, base_url=REMOTE, headers=SIGNED, json={})
        self.assertEqual(403, refused.status_code, "a contributor is no admin")
        self.assertFalse(public_door.closed(tagpup_config.data_dir()))


class ASignInInFlightAsItCloses(AHomeWithAPublicAddress):
    """A relative's password sign-in passed the Door while the address was open; the owner closes it while their
    password is checked, and the close's one accounts write ends nothing yet: the sign-in's own write comes after it."""

    def test_the_sign_in_that_passed_the_door_before_the_close_opens_no_session_and_reopening_brings_none(self):
        checked, closes = accounts._confirmed, []

        def checked_then_closed(*args, **kwargs):
            answer = checked(*args, **kwargs)
            closes.append(public_door.close(tagpup_config.data_dir(), SENTENCE))   # the owner, in the check's window
            return answer
        relative = self.public.test_client()
        with mock.patch.object(accounts, "_confirmed", checked_then_closed):
            reply = relative.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                  json={"login": "tamsin", "password": PASSWORD})
        self.assertEqual(0, closes[0].details["ended"], "nothing was signed in there when the close wrote")
        self.assertNotEqual(200, reply.status_code, "no session opened after the close")
        self.assertEqual(accounts.ADDRESS_CLOSED, reply.get_json()["error"])
        self.assertIsNone(relative.get_cookie(auth.COOKIE, domain=HOST))
        self.assertEqual(0, accounts.signed_in_by_door(self.accounts).get(accounts.PUBLIC_DOOR, 0))
        self.assertEqual([], self.events("signed in")[1:], "only the invite's own sign-in, at another door")

        public_door.reopen(tagpup_config.data_dir())
        self.assertEqual(0, accounts.signed_in_by_door(self.accounts).get(accounts.PUBLIC_DOOR, 0), "none comes back")
        self.signed_in(self.public, "tamsin")   # open again: the next sign-in there is let in


class ACloseCutHalfWay(AHomeWithAPublicAddress):
    def test_a_close_killed_after_its_switch_file_is_closed_and_the_next_start_signs_out_once(self):
        relative = self.signed_in(self.public, "tamsin")
        with mock.patch.object(accounts, "public_address_switched", side_effect=Unavailable("the accounts file is busy")):
            failed = self.local.test_client().post(CLOSE, json={"sentence": SENTENCE})
        self.assertEqual((503, True), (failed.status_code, failed.get_json()["closed"]), "told it is closed all the same")
        self.assert_told_the_sentence(relative.get("/api/me", base_url=REMOTE), SENTENCE)
        self.assertEqual(200, self.at_the_private_address(relative).get("/api/me", base_url=REMOTE).status_code,
                         "left signed in by the cut")
        self.assertEqual([], self.events(accounts.PUBLIC_ADDRESS_CLOSED))

        settled = public_door.settle(tagpup_config.data_dir())   # the next start
        self.assertEqual((0, 1, True), (settled.changed, settled.details["ended"], settled.details["recorded"]))
        self.assertEqual(401, self.at_the_private_address(relative).get("/api/me", base_url=REMOTE).status_code)
        self.assertEqual(["by this PC, 1 sessions ended"], self.events(accounts.PUBLIC_ADDRESS_CLOSED))
        self.assertFalse(public_door.settle(tagpup_config.data_dir()).details["recorded"], "recorded once")
        self.assert_told_the_sentence(relative.get("/", base_url=REMOTE), SENTENCE)

    def test_a_switch_file_that_cannot_be_looked_at_is_closed_and_what_it_holds_is_told_one_short_line(self):
        data = tagpup_config.data_dir()
        with mock.patch.object(public_door.os, "stat", side_effect=PermissionError("denied")):
            self.assertTrue(public_door.closed(data))
            self.assertEqual(public_door.CLOSED_SENTENCE, public_door.sentence(data))
        os.makedirs(os.path.dirname(public_door.file_in(data)), exist_ok=True)
        with open(public_door.file_in(data), "w", encoding="utf-8") as handle:
            handle.write("<b>Closed</b>\r\n" + "z" * 5000)
        reply = self.public.test_client().get("/", base_url=REMOTE)
        self.assertEqual(503, reply.status_code)
        said = reply.get_data(as_text=True)
        self.assertEqual(("<b>Closed</b>" + "z" * (public_door.MOST - 13))[:public_door.MOST], said)
        self.assertTrue(reply.content_type.startswith("text/plain"), "never read as a page")
        self.assertEqual(json.dumps(said), json.dumps(said.strip()))


if __name__ == "__main__":
    unittest.main()
