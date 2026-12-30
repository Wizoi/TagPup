"""A new invite starts a person's ways in afresh, their provider's too (Data, D27; docs/plans/door-hardening.md, DV1).

What the family lives through: a viewer signed in with their password changes their email on My account; Continue with
Google by that new email is no way in until the admin sets it on Admin, People, not after Sign out everywhere nor a
password change either. When the admin sends a new invite, the email the person set is removed with every Google
account bound to them, while an email the admin set is kept; the person's own invite then works with their Google
account. One who signs in by Google alone, with no password and no passkey of the private address, is told to ask the
admin to change their email, nothing checked or counted. An invite accepted with Google by one who may not come in yet
(no library) binds nothing and stays usable once they are given one (owner, 2026-12-30, Q-H7 and Q-H8).

Each test in a home of its own, through Flask's test client, Google faked in-process (tests/test_signing_in_with_google.py).
Fictional names and example.org/example.net only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_signing_in_with_google import PASSWORD, REMOTE, SIGNED, GoogleDoor  # noqa: E402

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

    def failed(self):
        return [d for _at, _w, kind, _a, d, *_ in accounts.events(self.accounts, self.relative) if kind == "failed"]

    def test_an_email_they_set_is_no_google_way_in_until_the_admin_sets_it_and_a_new_invite_removes_it(self):
        browser = self.signed_in()
        self.assertEqual(200, self.details(browser, THEIR_OWN).status_code)
        self.assertEqual((THEIR_OWN, store.SET_BY_THEMSELVES), self.theirs())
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


class AnInviteAcceptedWithGoogleByOneWhoMayNotComeIn(GoogleDoor):
    def test_it_binds_nothing_and_the_invite_works_once_they_have_a_library(self):
        wren = accounts.add_person(self.accounts, "wren", "Wren Pellow").details["person_id"]
        token = accounts.invite(self.accounts, wren).details["token"]
        browser = self.app().test_client()
        self.said(self.with_google(browser, email="wren@example.org", sub="4000000004", query={"invite": token}),
                  "no-access")
        self.assertEqual((None, None), store.read(self.accounts, lambda cur: (
            store.person(cur, person_id=wren)["email"], store.subject_of(cur, wren))), "nothing bound")
        self.assertEqual(401, self.me(browser).status_code)
        accounts.set_grant(self.accounts, wren, "library.db", accounts.VIEWER)
        welcomed = self.app().test_client()
        self.assertEqual(302, self.with_google(welcomed, email="wren@example.org", sub="4000000004",
                                               query={"invite": token}).status_code, "the invite was kept")
        self.assertEqual("wren", self.me(welcomed).get_json()["login"])


if __name__ == "__main__":
    unittest.main()
