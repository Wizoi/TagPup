"""The door on a sign-in's events (Data, D17; docs/plans/admin-redesign.md, decision 4).

What the admin asks: which door did that wrong password come by, the family's private one or the internet's? Every way
in to a sign-in, a failure and a lock -- password, passkey, Google, an invite by each, a confirm in place, a password
asked again -- at each door writes the door the server knows it is, in a column of its own, never in the sentence; no
header or body of the request chooses it, and no other kind of event has one. A phone's passkey used at the private door
came by the private door and opens a public session, and the event says both. An accounts file of version 6 is brought
up once as the server starts, everyone still signed in, its old events with no door.

Google and the phones are the fakes of the files that sign in with them. Each test in a home of its own, through Flask's
test client. Fictional names only.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_signing_in_with_a_passkey import Phone  # noqa: E402
from test_signing_in_with_google import CLIENT_ID, SECRET, AnOlderAccountsFile, FakeGoogle, GoogleDoor  # noqa: E402
from test_the_admin_adds_a_phone_for_the_public_address import (  # noqa: E402
    NAME, PASSWORD, POND, REMOTE, RP_ID, PhoneLink)

from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, https_json  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402
from tagpup.web.identity import oidc  # noqa: E402

WAYS_IN = ("signed in", "failed", "locked")
WRONG = "not the password at all"
#: What a stranger might send to pass for another door: every one is nothing to the server.
LIES = {"X-TagPup": "1", "X-TagPup-Door": "nowhere", "X-Forwarded-Host": "elsewhere.example.org",
        "Tailscale-Funnel-Request": "?1", "X-Forwarded-For": "203.0.113.9"}


class EachDoor(PhoneLink):
    """Family at both doors: the private address and the public one, Google set at both."""

    with_google = GoogleDoor.with_google
    start = GoogleDoor.start
    back = GoogleDoor.back
    from_the_welcome_page = GoogleDoor.from_the_welcome_page

    def setUp(self):
        super().setUp()
        oidc.forget()
        self.addCleanup(oidc.forget)
        self.google = FakeGoogle()
        self.enterContext(mock.patch.object(https_json, "ask", self.google.ask))
        pc = web.create_app(runtime=Runtime(), door=security.LOCAL_DOOR).test_client()
        reply = pc.post("/api/accounts/sign-in-providers", base_url="http://localhost", json={
            "provider": "google", "client_id": CLIENT_ID, "client_secret": SECRET})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.doors = {security.REMOTE_DOOR: (self.private, REMOTE), accounts.PUBLIC_DOOR: (self.public, POND)}
        self.made = 0

    def post(self, client, route, body=None, base=REMOTE):
        reply = client.post(route, base_url=base, headers=LIES, json={**(body or {}), "door": "nowhere"})
        return reply.status_code, reply.get_json()

    def invited(self, email=None):
        """Someone new, invited: (their login, the invite's token)."""
        self.made += 1
        login = "%s%d" % ("tamsin", self.made)
        made = accounts.add_person(self.accounts, login, "Tamsin Holloway", email=email,
                                   grants={"library.db": "viewer"}).details["person_id"]
        return login, accounts.invite(self.accounts, made).details["token"]

    def last(self, count):
        """The last `count` events that are a way in's: (kind, detail, door)."""
        return [(e[2], e[4], e[5]) for e in accounts.events(self.accounts) if e[2] in WAYS_IN][-count:]

    def began(self, client, route, base, body=None):
        status, said = self.post(client, route, body, base)
        self.assertEqual(200, status, said)
        return said


class EveryWayInSaysItsDoor(EachDoor):
    def test_every_sign_in_failure_and_lock_holds_the_door_it_came_by_and_nothing_else_has_one(self):
        for door, (app, base) in self.doors.items():
            with self.subTest(door=door):
                self.by_password(door, app, base)
                self.by_passkey(door, app, base)
                self.by_google(door, app, base)
                self.asked_again(door, app, base)
        events = accounts.events(self.accounts)
        self.assertEqual({False}, {e[5] is None for e in events if e[2] in WAYS_IN}, "no way in with no door")
        self.assertEqual({None}, {e[5] for e in events if e[2] not in WAYS_IN}, "and no other kind has one")
        self.assertFalse([e for e in events if e[2] in WAYS_IN and "door" in (e[4] or "")], "no door in a sentence")

    def by_password(self, door, app, base):
        login, token = self.invited()
        self.assertEqual(200, self.post(app.test_client(), "/api/welcome", {"token": token, "password": PASSWORD}, base)[0])
        self.assertEqual(200, self.post(app.test_client(), "/api/signin", {"login": login, "password": PASSWORD}, base)[0])
        self.assertEqual([("signed in", "by password", door)] * 2, self.last(2), "an invite's, and a sign-in's")
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            self.assertEqual(400, self.post(app.test_client(), "/api/signin", {"login": login, "password": WRONG}, base)[0])
        self.assertEqual([("failed", "wrong password", door),
                          ("locked", "the login, after repeated failures", door)], self.last(2))
        self.assertEqual(400, self.post(app.test_client(), "/api/signin", {"login": "nobody", "password": WRONG}, base)[0])
        self.assertEqual([("failed", "unknown login", door)], self.last(1))
        accounts.forget_limits()

    def by_passkey(self, door, app, base):
        _login, token = self.invited()
        phone, browser = Phone(origin=base), app.test_client()
        began = self.began(browser, "/api/welcome/passkey/options", base, {"token": token})
        self.assertEqual(200, self.post(browser, "/api/welcome/passkey", {
            "token": token, "ceremony": began["ceremony"], "credential": phone.create(began["options"])}, base)[0])
        self.passkey_sign_in(phone, app, base)
        self.assertEqual([("signed in", "by passkey", door)] * 2, self.last(2))
        began = self.began(browser, "/api/signin/passkey/options", base)
        self.assertEqual(400, self.post(browser, "/api/signin/passkey", {
            "ceremony": began["ceremony"], "credential": Phone(origin=base).get(began["options"])}, base)[0])
        self.assertEqual([("failed", "passkey: unknown passkey", door)], self.last(1))
        accounts.forget_limits()

    def by_google(self, door, app, base):
        email, sub = "tamsin.%s@example.org" % door, "sub-" + door
        _login, token = self.invited()
        self.assertEqual(302, self.with_google(app.test_client(), email, base, query={"invite": token}, sub=sub).status_code)
        self.assertEqual(302, self.with_google(app.test_client(), email, base, sub=sub).status_code)
        self.assertEqual([("signed in", "by google", door)] * 2, self.last(2))
        self.with_google(app.test_client(), email, base, sub=sub, email_verified=False)
        [(kind, _why, said)] = self.last(1)
        self.assertEqual(("failed", door), (kind, said))
        _target, asked = self.start(app.test_client(), base=base)
        thief = app.test_client()
        self.start(thief, base=base)
        self.back(thief, asked, "a-code", base=base)
        self.assertEqual([("failed", "google: another browser's ceremony", door)], self.last(1))
        accounts.forget_limits()
        stranger = app.test_client()   # an address of its own at each door: its lock is kept across forget_limits
        stranger.environ_base["HTTP_X_FORWARDED_FOR"] = "198.51.100.%d" % self.made
        with mock.patch.object(accounts, "ADDRESS_LIMIT", accounts.Limit(1, 900.0, 3600.0)):
            self.with_google(stranger, "rowan.%s@example.org" % door, base, sub="rowan-" + door)
        self.assertEqual([("failed", "google: asked to join", door),
                          ("locked", "the address, after repeated failures", door)], self.last(2))
        accounts.forget_limits()

    def asked_again(self, door, app, base):
        """Signed in, asked for the password or a passkey once more: wrong each time."""
        login, token = self.invited()
        browser = app.test_client()
        self.assertEqual(200, self.post(browser, "/api/welcome", {"token": token, "password": PASSWORD}, base)[0])
        wrong = "wrong password, asked again while signed in"
        for route, body, why in (
                ("/api/account/details", {"display_name": "Tamsin", "email": login + "@example.net", "password": WRONG}, wrong),
                ("/api/account/password", {"current": WRONG, "new": "another long walk"}, wrong),
                ("/api/account/confirm", {"password": WRONG}, "wrong password, confirming it's them"),
                ("/api/account/confirm/passkey", {"ceremony": "none", "credential": {}},
                 "passkey: ceremony unknown, expired or used")):
            self.assertEqual(400, self.post(browser, route, body, base)[0], route)
            self.assertEqual([("failed", why, door)], self.last(1), route)
        self.assertEqual(401, self.post(browser, "/api/account/confirm", {"password": WRONG}, base)[0])
        self.assertEqual([("locked", "the login while signed in, after repeated failures, and the session that asked "
                                     "ended", door)], self.last(1))
        accounts.forget_limits()

    def test_the_admin_refused_at_the_public_door_is_a_failure_of_that_door(self):
        self.assertEqual(400, self.post(self.public.test_client(), "/api/signin",
                                        {"login": "warden", "password": PASSWORD}, POND)[0])
        self.assertEqual([("failed", "the admin, by password", accounts.PUBLIC_DOOR)], self.last(1))
        accounts.set_email(self.accounts, self.admin, "ada.warden@example.org")
        self.with_google(self.public.test_client(), "ada.warden@example.org", POND)
        self.assertEqual([("failed", "the admin, by google", accounts.PUBLIC_DOOR)], self.last(1))

    def test_a_phones_passkey_at_the_private_door_came_by_that_door_and_opens_a_public_session(self):
        _link, token = self.link()
        phone = Phone(origin=POND)
        status, said, _browser = self.take(token, phone)
        self.assertEqual(200, status, said)
        self.assertEqual([("signed in", "by passkey", accounts.PUBLIC_DOOR)], self.last(1))
        self.capped(self.passkey_sign_in(phone, self.private, POND))
        self.assertEqual([("signed in", "by passkey, as a public session", security.REMOTE_DOOR)], self.last(1))


class AVersionSixAccountsFile(AnOlderAccountsFile):
    def test_the_remote_door_brings_it_to_version_seven_once_everyone_still_signed_in(self):
        home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        path = accounts.file_in(home.data)
        with self.of_version(6):   # the version-6 code's own making
            accounts.make_first_admin(path, "warden", "Ada Warden", PASSWORD)
            token = accounts.sign_in(path, "warden", PASSWORD, security.REMOTE_DOOR).details["token"]

        def held(cur):
            return cur.execute("SELECT at, person_id, kind, address, detail FROM events ORDER BY id").fetchall()
        with self.of_version(6):
            before = store.read(path, held)
        app = web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR)
        app.testing = True
        self.assertIsNone(accounts.upgrade(path), "a second start finds it done")
        self.assertEqual(before, store.read(path, held))
        self.assertEqual({None}, {event[5] for event in accounts.events(path)}, "an old event has no door, none guessed")
        browser = app.test_client()
        browser.set_cookie(auth.COOKIE, token, domain=RP_ID)
        self.assertEqual("warden", browser.get("/api/account", base_url=REMOTE).get_json()["login"])


if __name__ == "__main__":
    unittest.main()
