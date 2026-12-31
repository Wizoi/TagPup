"""A new invite starts a person's ways in afresh, their provider's too (Data, D27; docs/plans/door-hardening.md, DV1).

What the family lives through: a viewer signed in with their password changes their email on My account; Continue with
Google by that new email is no way in until the admin sets it on Admin, People, not after Sign out everywhere nor a
password change either, and Admin, People and My account say so. When the admin sends a new invite, the email the person set is removed with every Google
account bound to them, while an email the admin set is kept; the person's own invite then works with their Google
account. One with no password (Google alone, or a passkey alone) is told to ask the admin to change their email,
nothing checked or counted. An invite accepted with Google by one who may not come in yet (no library) binds them, so
Continue with Google on the sign-in page lets them in once they are given one, and asks no second person to join;
the admin's own invite at the public address binds nothing, is kept, and its tries are counted against the address
(owner, 2026-12-30, Q-H7 and Q-H8; DECISIONS 2026-12-30).

Each test in a home of its own, through Flask's test client, Google faked in-process (tests/test_signing_in_with_google.py).
Fictional names and example.org/example.net only.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_signing_in_with_google import NAME, PASSWORD, REMOTE, SIGNED, GoogleDoor  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402

NEW_PASSWORD = "a longer river path"
THEIR_OWN = "tamsin.elsewhere@example.net"


class AnInviteStartsWaysInAfresh(GoogleDoor):
    def setUp(self):
        super().setUp()
        token = accounts.invite(self.accounts, self.relative).details["token"]
        accounts.sign_out(self.accounts, accounts.accept_invite(self.accounts, token, PASSWORD, "remote").details["token"])

    def signed_in(self, password=PASSWORD):
        browser = self.app().test_client()
        reply = browser.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "tamsin", "password": password})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return browser

    def details(self, browser, email, password=PASSWORD, name="Tamsin Holloway"):
        return browser.post("/api/account/details", base_url=REMOTE, headers=SIGNED,
                            json={"display_name": name, "email": email, "password": password})

    def theirs(self):
        return store.read(self.accounts, lambda cur: (store.person(cur, person_id=self.relative)["email"],
                                                      store.subject_of(cur, self.relative)))

    def admin_does(self, route, **body):
        reply = self.this_pc().post(route, base_url="http://localhost", json=dict(body, person_id=self.relative))
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def invite(self):
        """The admin's Invite on this PC: the one-time link's token."""
        return self.admin_does("/api/accounts/invite")["link"].partition("#")[2]

    def told(self):
        """What Admin, People and My account are given: (people()'s email_theirs, /api/account's has_password)."""
        mine = self.signed_in().get("/api/account", base_url=REMOTE).get_json()
        return next(p["email_theirs"] for p in accounts.people(self.accounts) if p["id"] == self.relative), mine["has_password"]

    def failed(self):
        return [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts, self.relative) if kind == "failed"]

    def test_an_email_they_set_is_no_google_way_in_until_the_admin_sets_it_and_a_new_invite_removes_it(self):
        browser = self.signed_in()
        self.assertEqual(200, self.details(browser, THEIR_OWN).status_code)
        self.assertEqual((THEIR_OWN, store.SET_BY_THEMSELVES), self.theirs())
        self.assertEqual((True, True), self.told(), "the admin is told the email is their own")
        google = self.app().test_client()
        self.said(self.with_google(google, email=THEIR_OWN, sub="3000000003"), "not-invited")
        self.assertEqual(401, self.me(google).status_code)
        self.assertEqual(["google: an email they set themselves, not yet the admin's"], self.failed())

        changed = browser.post("/api/account/password", base_url=REMOTE, headers=SIGNED,
                               json={"current": PASSWORD, "new": NEW_PASSWORD})
        self.assertEqual(200, changed.status_code, changed.get_data(as_text=True))
        self.admin_does("/api/accounts/sign-out-everywhere")
        self.said(self.with_google(self.app().test_client(), email=THEIR_OWN, sub="3000000003"), "not-invited")
        self.assertEqual(store.SET_BY_THEMSELVES, self.theirs()[1], "neither a password change nor Sign out everywhere")

        token = self.invite()
        self.assertEqual((None, None), self.theirs(), "the email they set is removed with the invite")
        invited = [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts, self.relative) if kind == "invited"]
        self.assertTrue(invited[-1].endswith(", the email they set removed"), invited[-1])
        stranger = self.app().test_client()
        self.said(self.with_google(stranger, email=THEIR_OWN, sub="3000000003"), "waiting")
        self.assertEqual(401, self.me(stranger).status_code)
        self.assertNotIn(THEIR_OWN, [p["email"] for p in accounts.people(self.accounts) if p["id"] == self.relative])

        real = self.app().test_client()
        self.assertEqual(302, self.with_google(real, query={"invite": token}).status_code)
        self.assertEqual("tamsin", self.me(real).get_json()["login"])
        self.assertEqual(("tamsin.holloway@example.org", "google 1093847561"), self.theirs())

    def test_the_admin_setting_the_email_they_chose_makes_it_a_google_way_in(self):
        self.assertEqual(200, self.details(self.signed_in(), THEIR_OWN).status_code)
        self.said(self.with_google(self.app().test_client(), email=THEIR_OWN, sub="3000000003"), "not-invited")
        self.assertEqual(1, self.admin_does("/api/accounts/email", email=THEIR_OWN)["changed"])
        self.assertEqual((THEIR_OWN, None), self.theirs())
        self.assertEqual((False, True), self.told())
        google = self.app().test_client()
        self.assertEqual(302, self.with_google(google, email=THEIR_OWN, sub="3000000003").status_code)
        self.assertEqual("tamsin", self.me(google).get_json()["login"])

    def test_a_new_invite_keeps_an_email_the_admin_set_and_forgets_its_google_account(self):
        self.assertEqual(302, self.with_google(self.app().test_client()).status_code)
        self.assertEqual(("tamsin.holloway@example.org", "google 1093847561"), self.theirs())
        self.admin_does("/api/accounts/invite")
        self.assertEqual(("tamsin.holloway@example.org", None), self.theirs())
        invited = [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts, self.relative) if kind == "invited"]
        self.assertTrue(invited[-1].endswith(", the provider account forgotten"), invited[-1])
        self.assertFalse(invited[0].endswith("forgotten"), "nothing to forget: nothing said")
        other = self.app().test_client()
        self.assertEqual(302, self.with_google(other, sub="2000000001").status_code,
                         "the account the address now belongs to is the one that signs in")
        self.assertEqual("tamsin", self.me(other).get_json()["login"])

    def test_one_who_signs_in_by_google_alone_asks_the_admin_to_change_their_email(self):
        token = self.invite()
        google = self.app().test_client()
        self.assertEqual(302, self.with_google(google, query={"invite": token}).status_code)
        before = len(accounts.events(self.accounts, self.relative))
        refused = self.details(google, THEIR_OWN, password="anything at all")
        self.assertEqual((400, accounts.EMAIL_BY_THE_ADMIN), (refused.status_code, refused.get_json()["error"]))
        self.assertEqual(("tamsin.holloway@example.org", "google 1093847561"), self.theirs())
        self.assertEqual(before, len(accounts.events(self.accounts, self.relative)), "nothing checked, nothing counted")
        renamed = self.details(google, "tamsin.holloway@example.org", password=None, name="Tamsin H.")
        self.assertEqual((200, 1), (renamed.status_code, renamed.get_json()["changed"]), "a name alone is theirs")
        self.assertEqual(200, self.me(google).status_code)
        self.assertFalse(google.get("/api/account", base_url=REMOTE).get_json()["has_password"],
                         "My account is told, so it offers no email to change")

    def test_one_with_a_passkey_and_no_password_asks_the_admin_too_and_is_counted_no_failure(self):
        token = self.invite()
        google = self.app().test_client()
        self.assertEqual(302, self.with_google(google, query={"invite": token}).status_code)
        store.write(self.accounts, lambda conn: store.add_passkey(conn, self.relative, b"key-1", b"public", 0,
                                                                  "Laptop", accounts._text(accounts._now())))
        refused = self.details(google, THEIR_OWN, password="a password they never had")
        self.assertEqual((400, accounts.EMAIL_BY_THE_ADMIN), (refused.status_code, refused.get_json()["error"]))
        self.assertEqual([], self.failed(), "no failed sign-in written for a password they never had")

    def test_an_email_they_clear_leaves_no_mark_and_the_invite_says_nothing_removed(self):
        self.assertEqual(200, self.details(self.signed_in(), "").status_code)
        self.assertEqual((None, None), self.theirs(), "nothing for the admin to set")
        self.assertEqual(0, accounts.set_email(self.accounts, self.relative, "").changed, "nothing to remove")
        self.admin_does("/api/accounts/invite")
        invited = [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts, self.relative) if kind == "invited"]
        self.assertTrue(invited[-1].endswith("0 passkeys removed"), invited[-1])


class AnInviteAcceptedWithGoogleByOneWhoMayNotComeIn(GoogleDoor):
    POND = "https://pond.example.org"

    def test_they_are_bound_and_the_sign_in_page_lets_them_in_once_they_have_a_library(self):
        wren = accounts.add_person(self.accounts, "wren", "Wren Pellow").details["person_id"]
        token = accounts.invite(self.accounts, wren).details["token"]
        browser = self.app().test_client()
        self.said(self.with_google(browser, email="wren@example.org", sub="4000000004", query={"invite": token}),
                  "no-access")
        self.assertEqual(("wren@example.org", "google 4000000004"), store.read(self.accounts, lambda cur: (
            store.person(cur, person_id=wren)["email"], store.subject_of(cur, wren))), "bound, as the invite asked")
        self.assertEqual(401, self.me(browser).status_code)
        self.said(self.with_google(self.app().test_client(), email="wren@example.org", sub="4000000004"),
                  "no-access")
        self.assertEqual(3, len(accounts.people(self.accounts)), "no second person asking to join")
        accounts.set_grant(self.accounts, wren, "library.db", accounts.VIEWER)
        welcomed = self.app().test_client()
        self.assertEqual(302, self.with_google(welcomed, email="wren@example.org", sub="4000000004").status_code)
        self.assertEqual("wren", self.me(welcomed).get_json()["login"])
        self.said(self.from_the_welcome_page(self.app().test_client(), token), "invite-gone")

    def test_the_admins_invite_at_the_public_address_binds_nothing_and_its_tries_are_counted(self):
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME + ", pond.example.org"}))
        self.enterContext(mock.patch.object(accounts, "ADDRESS_LIMIT", accounts.Limit(2, 15 * 60.0, 60 * 60.0)))
        token = accounts.invite(self.accounts, self.admin).details["token"]

        def stranger():   # an address of its own: its lock is kept across forget_limits, the private client's is not it
            client = self.app(public=True).test_client()
            client.environ_base["HTTP_X_FORWARDED_FOR"] = "198.51.100.31"
            return client
        for _ in range(2):
            self.said(self.with_google(stranger(), email="someone@example.net",
                                       sub="5000000005", base=self.POND, query={"invite": token}), "passkey-only")
        self.assertEqual(("ada.warden@example.org", None), store.read(self.accounts, lambda cur: (
            store.person(cur, person_id=self.admin)["email"], store.subject_of(cur, self.admin))), "nothing bound")
        self.said(self.from_the_welcome_page(stranger(), token, self.POND), "failed")
        kinds = [kind for _at, _w, kind, *_ in accounts.events(self.accounts, self.admin)]
        self.assertEqual(["failed", "failed"], [k for k in kinds if k == "failed"])
        self.assertIn("locked", [kind for _at, _w, kind, *_ in accounts.events(self.accounts)], "the address locked")
        accounts.forget_limits()
        private = self.app().test_client()
        self.assertEqual(302, self.with_google(private, email="ada.warden@example.org", query={"invite": token}).status_code,
                         "the invite was kept for the private address")
        self.assertTrue(self.me(private).get_json()["admin"])


if __name__ == "__main__":
    unittest.main()
