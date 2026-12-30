"""The admin still signs in while others start passkeys (Data, D28; docs/plans/door-hardening.md, DV2).

What the admin lives through: a viewer's session starts two hundred passkeys to add and two hundred confirms, and a
crowd of addresses at the public address starts passkey sign-ins and Google sign-ins past what that address is let
begin. Through it all the admin's passkey still begins at the private address and signs them in, a relative's welcome
link still begins, and the viewer's own newest passkey and confirm still go through: a person holds at most
accounts.PENDING_OF_ONE pending of each kind, each newer one replacing their oldest, and the public address at most its
share of the home's (accounts.BEGUN_AT_A_DOOR), counting only the ceremonies it begins, so neither fills what the
others sign in by (owner, 2026-12-30, Q-S1).

Each test in a home of its own, through Flask's test client: the crowd at the public address through the app the server
makes for it (`public=True`), the admin through the private address's. Fictional names, example.org and the
documentation addresses only.
"""
import os
import re
import sys
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_signing_in_with_a_passkey import NAME, PASSWORD, REMOTE, SIGNED, PasskeyDoor, Phone  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402
from tagpup.web.identity import oidc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAILNET = "100.64.0.2"   # the admin's laptop at the private address
POND = "https://pond.example.org"   # the public address's name
START = "/api/signin/oidc/google/start"


class TheAdminSignsInWhileOthersStartPasskeys(PasskeyDoor):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME + ", pond.example.org"}))
        oidc.forget()
        self.addCleanup(oidc.forget)
        self.viewer, token = self.invited("tamsin")
        accounts.sign_out(self.accounts, accounts.accept_invite(self.accounts, token, PASSWORD, "remote").details["token"])
        self.admins_phone = Phone()
        desk = self.signed_in_with_password("warden")
        self.assertEqual(200, self.add_passkey(desk, self.admins_phone)[0])

    def from_(self, client, route, address, body=None, base=REMOTE):
        reply = client.post(route, base_url=base, headers={**SIGNED, "X-Forwarded-For": address}, json=body or {})
        return reply.status_code, reply.get_json()

    def public(self):
        """The server's app for the public address, as it starts."""
        made = web.create_app(runtime=self.runtime, door=security.REMOTE_DOOR, public=True)
        made.testing = True
        return made.test_client()

    def set_google(self):
        """The owner sets Google up in the Users view on this PC."""
        made = web.create_app(runtime=self.runtime, door=security.LOCAL_DOOR)
        made.testing = True
        reply = made.test_client().post("/api/accounts/sign-in-providers", base_url="http://localhost", json={
            "provider": "google", "client_id": "1234-example.apps.example.org", "client_secret": "not-a-real-secret"})
        self.assertEqual(200, reply.status_code, reply.get_json())

    def continue_with_google(self, client, address, base=REMOTE, invite=None):
        """Continue with Google tapped (with `invite`, the welcome page's form): True when it went to Google, else the
        sign-in page's `said`."""
        if invite is None:
            reply = client.get(START, base_url=base, headers={"X-Forwarded-For": address})
        else:
            reply = client.post(START, base_url=base, data={"invite": invite}, headers={
                "Origin": base, "Sec-Fetch-Dest": "document", "X-Forwarded-For": address})
        self.assertEqual(302, reply.status_code)
        target = urllib.parse.urlsplit(reply.headers["Location"])
        return True if target.path != "/signin" else urllib.parse.parse_qs(target.query)["said"][0]

    def add_passkey(self, client, phone, began=None):
        if began is None:
            status, began = self.post(client, "/api/passkeys/options")
            self.assertEqual(200, status, began)
        return self.post(client, "/api/passkeys/add", {"ceremony": began["ceremony"], "name": "Phone",
                                                       "credential": phone.create(began["options"])})

    def pending(self):
        """The pending ceremonies by (purpose, person_id): their count."""
        return dict(store.read(self.accounts, lambda cur: [((purpose, person), count) for purpose, person, count in cur.execute(
            "SELECT purpose, person_id, COUNT(*) FROM ceremonies WHERE used_at IS NULL GROUP BY purpose, person_id")]))

    def admin_signs_in_at_the_private_address(self):
        browser = self.browser()
        status, began = self.from_(browser, "/api/signin/passkey/options", TAILNET)
        self.assertEqual(200, status, began)
        status, said = self.from_(browser, "/api/signin/passkey", TAILNET, {
            "ceremony": began["ceremony"], "credential": self.admins_phone.get(began["options"])})
        self.assertEqual(200, status, said)
        self.assertEqual("warden", self.me(browser).get_json()["login"])

    def test_a_viewers_session_starting_hundreds_holds_a_few_and_the_admin_still_signs_in(self):
        viewer, phone = self.signed_in_with_password("tamsin"), Phone()
        self.assertEqual(200, self.add_passkey(viewer, phone)[0], "the viewer's own passkey of the private address")
        adds = [self.post(viewer, "/api/passkeys/options") for _ in range(200)]
        confirms = [self.post(viewer, "/api/account/confirm/passkey/options") for _ in range(200)]
        self.assertEqual({200}, {status for status, _ in adds + confirms}, "a person's own are never refused")
        self.assertEqual(accounts.PENDING_OF_ONE, self.pending()[(accounts.ADD_PASSKEY, self.viewer)])
        self.assertEqual(accounts.PENDING_OF_ONE, self.pending()[(accounts.PASSKEY_CONFIRM, self.viewer)])

        self.admin_signs_in_at_the_private_address()
        _person, token = self.invited("orla")
        self.assertEqual(200, self.from_(self.browser(), "/api/welcome/passkey/options", "198.51.100.4",
                                         {"token": token})[0], "a relative's welcome link still begins")

        added = self.add_passkey(viewer, Phone(), began=adds[-1][1])
        self.assertEqual(200, added[0], "the viewer's newest passkey goes through")
        confirmed = self.post(viewer, "/api/account/confirm/passkey", {
            "ceremony": confirms[-1][1]["ceremony"], "credential": phone.get(confirms[-1][1]["options"])})
        self.assertEqual(200, confirmed[0], confirmed[1])
        oldest = self.add_passkey(viewer, Phone(), began=adds[0][1])
        self.assertEqual((400, accounts.PASSKEY_NOT_ADDED), (oldest[0], oldest[1]["error"]), "its oldest was replaced")

    def test_a_crowd_at_the_public_address_leaves_the_private_address_room(self):
        self.set_google()
        crowd = self.public()
        began = [self.from_(crowd, "/api/signin/passkey/options", "203.0.113.%d" % n, base=POND)[0]
                 for n in range(10) for _ in range(accounts.BEGUN_LIMIT.failures)]
        self.assertEqual(accounts.BEGUN_AT_A_DOOR.failures, began.count(200), "the public address begins its share")
        self.assertTrue(accounts.BEGUN_AT_A_DOOR.failures < accounts.PENDING_CEREMONIES)
        self.assertEqual("failed", self.continue_with_google(crowd, "203.0.113.99", POND),
                         "a Google start there too, past its share")
        self.assertEqual(accounts.BEGUN_AT_A_DOOR.failures, sum(self.pending().values()))

        self.admin_signs_in_at_the_private_address()
        self.assertTrue(self.continue_with_google(self.browser(), "198.51.100.4"),
                        "a Google start at the private address still begins")
        _person, token = self.invited("orla")
        self.assertEqual(200, self.from_(self.browser(), "/api/welcome/passkey/options", "198.51.100.5",
                                         {"token": token})[0], "a relative's welcome link still begins")

    def test_a_start_that_begins_nothing_takes_no_place_at_the_door(self):
        """A welcome page's Continue with Google posted again and again with an invite already used begins no ceremony,
        so it leaves the public address's share whole for the passkeys of those it lets in."""
        self.set_google()
        _person, token = self.invited("orla")
        accounts.sign_out(self.accounts, accounts.accept_invite(self.accounts, token, PASSWORD, "remote").details["token"])
        crowd = self.public()
        said = {self.continue_with_google(crowd, "203.0.113.%d" % n, POND, invite=token)
                for n in range(4) for _ in range(accounts.BEGUN_AT_A_DOOR.failures // 4)}
        self.assertEqual({"invite-gone"}, said)
        self.assertEqual(0, sum(self.pending().values()), "nothing begun")
        began = [self.from_(crowd, "/api/signin/passkey/options", "198.51.100.%d" % n, base=POND)[0]
                 for n in range(10) for _ in range(accounts.BEGUN_LIMIT.failures)]
        self.assertEqual(accounts.BEGUN_AT_A_DOOR.failures, began.count(200), "the public address's whole share")

    def starts(self, client, net, base):
        """A crowd's passkey starts at `base`, ten addresses of `net` each to its own limit: the statuses."""
        return [self.from_(client, "/api/signin/passkey/options", net % n, base=base)[0]
                for n in range(10) for _ in range(accounts.BEGUN_LIMIT.failures)]

    def test_a_start_the_accounts_file_refuses_gives_its_place_at_the_door_back(self):
        """The accounts file stays busy while a crowd taps, then holds all it may of another server process's
        ceremonies (an install's hand-over): the starts it refused count for nothing, so once it takes ceremonies
        again the public address has its whole share."""
        crowd, share = self.public(), accounts.BEGUN_AT_A_DOOR.failures
        with mock.patch.object(store, "add_ceremony", side_effect=store.Unavailable("busy")):
            self.assertNotIn(200, self.starts(crowd, "203.0.113.%d", POND))

        self.assertEqual(share, self.starts(crowd, "198.51.100.%d", POND).count(200))
        self.assertEqual(share, self.starts(self.browser(), "100.64.1.%d", REMOTE).count(200))
        self.assertEqual(accounts.PENDING_CEREMONIES, sum(self.pending().values()), "the file holds all it may")
        accounts.forget_limits()   # the other process's counters are its own

        self.assertEqual({400}, set(self.starts(crowd, "192.0.2.%d", POND)), "the file refuses")
        later = accounts._now() + accounts.CEREMONY_LIFETIME
        with mock.patch.object(accounts, "_now", return_value=later):   # the other's expire, this one's counts stand
            began = self.starts(crowd, "203.0.113.%d", POND)
        self.assertEqual(share, began.count(200), "the public address's whole share")

    def test_a_ceremony_is_written_by_add_ceremony_alone(self):
        """The pools hold only while every ceremony row comes through store.accounts.add_ceremony, which reads them."""
        writers = []
        for folder, _dirs, names in os.walk(os.path.join(ROOT, "tagpup")):
            for name in (name for name in names if name.endswith(".py")):
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    found = len(re.findall(r"\b(?:INSERT|REPLACE)\b[^\"]*\bINTO\s+ceremonies\b", handle.read(), re.I))
                writers += [os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/")] * found
        self.assertEqual(["tagpup/store/accounts.py"], writers)


if __name__ == "__main__":
    unittest.main()
