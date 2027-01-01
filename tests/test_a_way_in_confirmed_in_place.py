"""A way in asked more than 10 minutes after signing in is confirmed in place, not by signing out (Integration, I61;
docs/plans/confirm-in-place.md, CIP1: the server).

What the owner lives through: My account opened an hour after signing in at the private address, Add a passkey; the
server answers 409 `confirm` with the ways they may confirm by, the password confirms this session, and the passkey's
options follow; ten minutes later it asks again. The same confirm opens a phone link, an email set on the Users page and
the Google client, and a new invite made on a person's page in Admin, People (a reset hands over a way in: an hour-old
session taken at the desk makes none, of the admin's own account or anyone's). A passkey of the private address confirms
too, once; a sign-in's ceremony never confirms and a
confirm's never signs in. Five wrong passwords end the session that guessed and hold the login's confirms from every
session and address for the lock's length, while a sign-in is counted by its own address (DH2); a
session capped at the public door is never offered the box; a confirm moves no session's 90-day end and counts for no
other session of the person; the person who signs in by Google alone is offered no way. An accounts file of version 5
is brought to 6 as the remote door starts, its sessions still signed in; an older door meeting version 6 says so.

Each test in a home of its own, through Flask's test client; the phone a software authenticator
(test_signing_in_with_a_passkey.Phone). Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts, oauth_clients, security_settings  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import auth, security  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from test_signing_in_with_a_passkey import Phone, _unb64  # noqa: E402
from test_signing_in_with_google import AnOlderAccountsFile  # noqa: E402

NAME = "photos.example.org:8443"
REMOTE = "https://" + NAME
RP_ID = "photos.example.org"
POND_NAME = "pond.example.org"
POND = "https://" + POND_NAME
SIGNED = {"X-TagPup": "1"}
PASSWORD = "a long meadow walk"
START = datetime.datetime.now(datetime.timezone.utc)


def at(minutes):
    """The accounts' clock `minutes` after the test began."""
    return mock.patch.object(accounts, "_now", lambda: START + datetime.timedelta(minutes=minutes))


class ConfirmInPlace(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME + ", " + POND_NAME,
                                                       "TAGPUP_PUBLIC_HOST": POND_NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        library_actions.create(self.home.library("library.db"))   # an admin's route names a library
        self.accounts = accounts.file_in(self.home.data)
        self.admin = accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD).details["person_id"]
        runtime = Runtime()
        self.private = web.create_app(runtime=runtime, door=security.REMOTE_DOOR)
        self.public = web.create_app(runtime=runtime, door=security.REMOTE_DOOR, public=True)
        self.private.testing = self.public.testing = True

    def post(self, client, route, body=None, base=REMOTE):
        reply = client.post(route, base_url=base, headers=SIGNED, json=body or {})
        return reply.status_code, reply.get_json()

    def signed_in(self, login="warden", keep=False):
        """A browser at the private address signed in by password, at the accounts' clock."""
        client = self.private.test_client()
        status, said = self.post(client, "/api/signin", {"login": login, "password": PASSWORD, "keep": keep})
        self.assertEqual(200, status, said)
        return client

    def token(self, client):
        return client.get_cookie(auth.COOKIE, domain=RP_ID).value

    def asked_to_confirm(self, answer, sentence, ways):
        status, said = answer
        self.assertEqual((409, sentence, True, ways), (status, said["error"], said.get("confirm"), said.get("ways")),
                         said)

    def add_passkey(self, client, phone):
        status, began = self.post(client, "/api/passkeys/options")
        self.assertEqual(200, status, began)
        return self.post(client, "/api/passkeys/add", {"ceremony": began["ceremony"],
                                                       "credential": phone.create(began["options"]), "name": "Laptop"})

    def confirmed(self, client, password=PASSWORD):
        return self.post(client, "/api/account/confirm", {"password": password})

    def events(self, kind, person=None, after=0):
        """The details of `person`'s events of `kind` (the admin's), oldest first, those after event id `after`."""
        return [detail for _at, _who, said, _address, detail, _door, at_id
                in accounts.events(self.accounts, person or self.admin) if said == kind and at_id > after]

    def last_event(self):
        return accounts.events(self.accounts)[-1][-1]


class TheOwnersScenario(ConfirmInPlace):
    def test_an_hour_after_signing_in_the_owner_confirms_by_password_and_adds_a_passkey(self):
        with at(0):
            desk = self.signed_in()
        with at(60):
            self.asked_to_confirm(self.post(desk, "/api/passkeys/options"), accounts.CONFIRM_TO_ADD_A_PASSKEY, ["password"])
            self.assertEqual((200, 1), (lambda s, r: (s, r["changed"]))(*self.confirmed(desk)))
            self.assertEqual(200, self.add_passkey(desk, Phone())[0], "the passkey prompt follows with no other step")
        self.assertEqual(["by password"], self.events("confirmed"))
        self.assertEqual(1, len(accounts.passkeys_of(self.accounts, self.admin)))
        with at(69):
            self.assertEqual(200, self.post(desk, "/api/passkeys/options")[0], "nine minutes after the confirm")
        with at(71):
            self.asked_to_confirm(self.post(desk, "/api/passkeys/options"), accounts.CONFIRM_TO_ADD_A_PASSKEY,
                                  ["password", "passkey"])

    def test_a_confirm_opens_the_phone_link_an_email_and_the_google_client_and_their_own_refusals_still_answer(self):
        relative = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway",
                                       grants={"library.db": "viewer"}).details["person_id"]
        accounts.add_person(self.accounts, "odile", "Odile Marsh", email="odile@example.net",
                            grants={"library.db": "viewer"})
        google = {"provider": "google", "client_id": "family.apps.example", "client_secret": "a-pasted-secret"}
        email = {"person_id": relative, "email": "tamsin@example.net"}
        with at(0):
            desk = self.signed_in()
        with at(30):
            self.asked_to_confirm(self.post(desk, "/api/account/phone-link"), accounts.CONFIRM_TO_ADD_A_PASSKEY, ["password"])
            self.asked_to_confirm(self.post(desk, "/library/api/accounts/email", email),
                                  accounts.SIGN_IN_TO_SET_AN_EMAIL, ["password"])
            self.asked_to_confirm(self.post(desk, "/api/accounts/sign-in-providers", google),
                                  oauth_clients.SIGN_IN_TO_SET_GOOGLE, ["password"])
            self.assertEqual(200, self.confirmed(desk)[0])
            status, made = self.post(desk, "/api/account/phone-link")
            self.assertEqual(200, status, made)
            self.assertTrue(made["link"].startswith(POND + "/add-phone#"))
            taken = {"person_id": relative, "email": "odile@example.net"}
            self.assertEqual((400, accounts.EMAIL_TAKEN, None),
                             (lambda s, r: (s, r["error"], r.get("confirm")))(
                                 *self.post(desk, "/library/api/accounts/email", taken)),
                             "confirmed, the action's own refusal is its own sentence, never the box again")
            self.assertEqual((200, 1), (lambda s, r: (s, r["changed"]))(
                *self.post(desk, "/library/api/accounts/email", email)))
            self.assertEqual((200, 1), (lambda s, r: (s, r["changed"]))(
                *self.post(desk, "/api/accounts/sign-in-providers", google)))

    def test_a_new_invite_waits_on_the_confirm_and_the_person_keeps_their_ways_in_meanwhile(self):
        relative = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway",
                                       grants={"library.db": "viewer"}).details["person_id"]
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, relative).details["token"], PASSWORD,
                               "remote")
        with at(0):
            desk, laptop = self.signed_in(), self.signed_in()
        with at(30):
            for _press in range(2):
                for whose in (relative, self.admin):
                    self.asked_to_confirm(self.post(desk, "/library/api/accounts/invite", {"person_id": whose}),
                                          accounts.SIGN_IN_TO_INVITE, ["password"])
            self.assertEqual((1, 0), (len(self.events("invited", relative)), len(self.events("invited"))),
                             "no invite made: only the one that first let them in")
            self.assertEqual(200, self.post(self.private.test_client(), "/api/signin",
                                            {"login": "tamsin", "password": PASSWORD})[0], "their password still works")
            self.assertEqual(200, laptop.get("/api/account/sessions", base_url=REMOTE).status_code,
                             "the admin's other device still signed in")
            self.assertEqual(200, self.confirmed(desk)[0])
            status, made = self.post(desk, "/library/api/accounts/invite", {"person_id": relative})
            self.assertEqual((200, 1, 2), (status, made["changed"], len(self.events("invited", relative))))
            self.assertIn("/welcome#", made["link"])

    def test_two_tabs_of_one_session_share_the_confirm_and_a_second_confirm_is_harmless(self):
        with at(0):
            desk = self.signed_in()
        other_tab = self.private.test_client()
        other_tab.set_cookie(auth.COOKIE, self.token(desk), domain=RP_ID)
        with at(30):
            self.assertEqual(200, self.confirmed(desk)[0])
            self.assertEqual(200, self.confirmed(other_tab)[0], "the second tab's box, still open, confirms again")
            self.assertEqual(200, self.post(other_tab, "/api/passkeys/options")[0])


class ByPasskey(ConfirmInPlace):
    def setUp(self):
        super().setUp()
        self.phone = Phone()
        with at(0):
            self.desk = self.signed_in()
            self.assertEqual(200, self.confirmed(self.desk)[0], "a passkey is added once they confirm it's them")
            self.assertEqual(200, self.add_passkey(self.desk, self.phone)[0])
        self.set_up = self.last_event()

    def events(self, kind, person=None, after=None):
        """As ConfirmInPlace's, after setUp's own (its confirm, which let it add the passkey)."""
        return super().events(kind, person, self.set_up if after is None else after)

    def test_the_owner_confirms_with_a_passkey_they_have_once(self):
        with at(60):
            self.asked_to_confirm(self.post(self.desk, "/api/account/phone-link"),
                                  accounts.CONFIRM_TO_ADD_A_PASSKEY, ["password", "passkey"])
            status, began = self.post(self.desk, "/api/account/confirm/passkey/options")
            self.assertEqual(200, status, began)
            self.assertEqual([self.phone.credential_id],
                             [_unb64(row["id"]) for row in began["options"]["allowCredentials"]],
                             "only their own passkeys of the private address are offered")
            answer = {"ceremony": began["ceremony"], "credential": self.phone.get(began["options"])}
            self.assertEqual((200, 1), (lambda s, r: (s, r["changed"]))(
                *self.post(self.desk, "/api/account/confirm/passkey", answer)))
            self.assertEqual((400, accounts.PASSKEY_NOT_CONFIRMED),
                             (lambda s, r: (s, r["error"]))(*self.post(self.desk, "/api/account/confirm/passkey",
                                                                       answer)),
                             "a double-posted answer is used once")
            self.assertEqual(200, self.post(self.desk, "/api/account/phone-link")[0])
        self.assertEqual(["by passkey Laptop"], self.events("confirmed"))

    def test_a_sign_in_ceremony_never_confirms_and_a_confirm_ceremony_never_signs_in(self):
        with at(60):
            stranger = self.private.test_client()
            _status, sign_in = self.post(stranger, "/api/signin/passkey/options")
            said = self.post(self.desk, "/api/account/confirm/passkey",
                             {"ceremony": sign_in["ceremony"], "credential": self.phone.get(sign_in["options"])})
            self.assertEqual((400, accounts.PASSKEY_NOT_CONFIRMED), (said[0], said[1]["error"]))
            _status, confirm = self.post(self.desk, "/api/account/confirm/passkey/options")
            said = self.post(stranger, "/api/signin/passkey",
                             {"ceremony": confirm["ceremony"], "credential": self.phone.get(confirm["options"])})
            self.assertEqual((400, accounts.FAILED), (said[0], said[1]["error"]))
            self.assertIsNone(stranger.get_cookie(auth.COOKIE, domain=RP_ID), "nobody signed in by it")
            self.asked_to_confirm(self.post(self.desk, "/api/passkeys/options"),
                                  accounts.CONFIRM_TO_ADD_A_PASSKEY, ["password", "passkey"])
        self.assertEqual([], self.events("confirmed"))


    def confirm_ceremony(self):
        status, began = self.post(self.desk, "/api/account/confirm/passkey/options")
        self.assertEqual(200, status, began)
        return began

    def test_a_passkey_made_for_the_public_address_confirms_nothing_though_its_signature_is_good(self):
        other = Phone()
        with at(0):
            self.assertEqual(200, self.add_passkey(self.desk, other)[0])
        store.write(self.accounts, lambda conn: conn.execute(
            "UPDATE passkeys SET door = ? WHERE id = (SELECT MAX(id) FROM passkeys)", (accounts.PUBLIC_DOOR,)))
        with at(60):
            began = self.confirm_ceremony()
            said = self.post(self.desk, "/api/account/confirm/passkey",
                             {"ceremony": began["ceremony"], "credential": other.get(began["options"])})
            self.assertEqual((400, accounts.PASSKEY_NOT_CONFIRMED), (said[0], said[1]["error"]))
        self.assertEqual([], self.events("confirmed"))

    def test_another_persons_confirm_ceremony_is_not_one_the_owner_confirms_by(self):
        relative = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway",
                                       grants={"library.db": "viewer"}).details["person_id"]
        with at(60):
            began = self.confirm_ceremony()
            store.write(self.accounts, lambda conn: conn.execute("UPDATE ceremonies SET person_id = ?", (relative,)))
            said = self.post(self.desk, "/api/account/confirm/passkey",
                             {"ceremony": began["ceremony"], "credential": self.phone.get(began["options"])})
            self.assertEqual((400, accounts.PASSKEY_NOT_CONFIRMED), (said[0], said[1]["error"]))
        self.assertEqual([], self.events("confirmed"))

    def test_five_answers_that_do_not_check_out_end_the_session_that_posted_them(self):
        with at(30):
            for _try in range(4):
                began = self.confirm_ceremony()
                said = self.post(self.desk, "/api/account/confirm/passkey",
                                 {"ceremony": began["ceremony"], "credential": {}})
                self.assertEqual((400, accounts.PASSKEY_NOT_CONFIRMED), (said[0], said[1]["error"]))
            began = self.confirm_ceremony()
            self.assertEqual(401, self.post(self.desk, "/api/account/confirm/passkey",
                                            {"ceremony": began["ceremony"], "credential": {}})[0])
            self.assertEqual(401, self.post(self.desk, "/api/passkeys/options")[0], "signed out")
        self.assertEqual(["the login while signed in, after repeated failures, and the session that asked ended"],
                         self.events("locked"))


class WhatIsRefused(ConfirmInPlace):
    def test_a_person_with_no_passkey_of_the_private_address_is_begun_no_confirm_ceremony(self):
        with at(0):
            desk = self.signed_in()
        was = store.read(self.accounts, lambda cur: cur.execute("SELECT COUNT(*) FROM ceremonies").fetchone())
        with at(60):
            status, said = self.post(desk, "/api/account/confirm/passkey/options")
        self.assertEqual((400, accounts.PASSKEY_NOT_CONFIRMED), (status, said["error"]))
        self.assertEqual(was, store.read(self.accounts, lambda cur: cur.execute(
            "SELECT COUNT(*) FROM ceremonies").fetchone()), "nothing begun")

    def test_five_wrong_passwords_end_the_session_that_guessed_and_hold_the_logins_confirms(self):
        with at(0):
            desk = self.signed_in()
            laptop = self.signed_in()
        with at(30):
            for _try in range(4):
                self.assertEqual((400, accounts.NOT_YOUR_PASSWORD),
                                 (lambda s, r: (s, r["error"]))(*self.confirmed(desk, "a wrong guess")))
            self.assertEqual(401, self.confirmed(desk, "a fifth guess")[0], "the fifth ends this session")
            self.assertEqual(401, self.post(desk, "/api/passkeys/options")[0], "signed out, as any ended session")
            self.assertEqual(200, laptop.get("/api/account", base_url=REMOTE).status_code,
                             "the person's other session is not the one that guessed")
            self.assertEqual((400, accounts.NOT_YOUR_PASSWORD),
                             (lambda s, r: (s, r["error"]))(*self.confirmed(laptop, PASSWORD)),
                             "the login's confirms are held, the right password too")
            signed = self.post(self.private.test_client(), "/api/signin", {"login": "warden", "password": PASSWORD})
            self.assertEqual(200, signed[0], "a sign-in is counted by its own address")
        self.assertEqual(["the login while signed in, after repeated failures, and the session that asked ended"],
                         self.events("locked"))

    def test_a_session_capped_at_the_public_door_is_never_offered_the_box(self):
        with at(0):
            desk = self.signed_in()
            self.assertEqual(200, self.confirmed(desk)[0], "a phone link is made once they confirm it's them")
            _status, made = self.post(desk, "/api/account/phone-link")
            phone, client = Phone(origin=POND), self.public.test_client()
            token = urlsplit(made["link"]).fragment
            _status, began = self.post(client, "/api/add-phone/passkey/options", {"token": token}, POND)
            status, said = self.post(client, "/api/add-phone/passkey", {
                "token": token, "ceremony": began["ceremony"], "credential": phone.create(began["options"]),
                "name": "iPhone"}, POND)
            self.assertEqual(200, status, said)
        made_it = self.last_event()
        ceremonies = store.read(self.accounts, lambda cur: cur.execute("SELECT COUNT(*) FROM ceremonies").fetchone())
        with at(60):
            for route, body, sentence in (
                    ("/api/passkeys/options", {}, accounts.ADD_PASSKEY_AT_THE_PRIVATE_ADDRESS),
                    ("/api/account/confirm", {"password": PASSWORD}, accounts.CONFIRM_AT_THE_PRIVATE_ADDRESS),
                    ("/api/account/confirm/passkey/options", {}, accounts.CONFIRM_AT_THE_PRIVATE_ADDRESS)):
                with self.subTest(route=route):
                    status, said = self.post(client, route, body, POND)
                    self.assertEqual((400, sentence, None), (status, said["error"], said.get("confirm")))
        self.assertEqual(ceremonies, store.read(self.accounts, lambda cur: cur.execute(
            "SELECT COUNT(*) FROM ceremonies").fetchone()), "nothing begun")
        self.assertEqual([], self.events("confirmed", after=made_it) + self.events("failed", after=made_it),
                         "nothing asked, nothing written")

    def test_a_confirm_at_day_89_leaves_the_session_s_end_where_it_was(self):
        with at(0):
            desk = self.signed_in(keep=True)
        token = self.token(desk)
        token_hash = accounts._token_hash(token)
        for day in (25, 50, 75, 89):
            with at(day * 24 * 60):
                self.assertEqual(200, desk.get("/api/account", base_url=REMOTE).status_code)
        ends = lambda: store.read(self.accounts, lambda cur: store.session(cur, token_hash)[2])   # noqa: E731
        before = ends()
        self.assertEqual(accounts._text(START + security_settings.MOST_SESSION), before, "capped at 90 days from the sign-in")
        with at(89 * 24 * 60 + 1):
            self.assertEqual(200, self.confirmed(desk)[0])
        self.assertEqual(before, ends(), "a confirm marks the session; it does not renew it")
        self.assertEqual(token, self.token(desk), "nor its token")
        with at(90 * 24 * 60 + 1):
            self.assertEqual(401, desk.get("/api/account", base_url=REMOTE).status_code, "it ends at 90 days")

    def test_a_confirm_in_one_session_counts_for_no_other_session_of_the_person(self):
        with at(0):
            desk, laptop = self.signed_in(), self.signed_in()
        with at(30):
            self.assertEqual(200, self.confirmed(desk)[0])
            self.assertEqual(200, self.post(desk, "/api/passkeys/options")[0])
            self.asked_to_confirm(self.post(laptop, "/api/passkeys/options"), accounts.CONFIRM_TO_ADD_A_PASSKEY, ["password"])

    def test_a_session_ended_while_its_confirm_is_in_flight_confirms_nothing(self):
        with at(0):
            desk = self.signed_in()
        token = self.token(desk)
        person = accounts.session(self.accounts, token)
        accounts.sign_out(self.accounts, token)   # Sign out everywhere from another tab, between the check and the write
        with at(30):
            said = accounts.confirm_by_password(self.accounts, person, token, PASSWORD, security.REMOTE_DOOR)
        self.assertEqual(accounts.SIGNED_OUT, said.refused)
        self.assertEqual(401, self.confirmed(desk)[0], "the page goes to Sign in")
        self.assertEqual([], self.events("confirmed"))

    def test_the_person_who_signs_in_by_google_alone_is_offered_no_way(self):
        made = accounts.add_person(self.accounts, "linnea", "Linnea Brook", email="linnea@example.org",
                                   grants={}, is_admin=True).details["person_id"]
        person = accounts.Person(made, "linnea", "Linnea Brook", True)
        with at(0):
            token = store.write(self.accounts, lambda conn: accounts._open_session(   # as a Google sign-in opens one
                conn, accounts._now(), person, False, security.REMOTE_DOOR, None, None, "google"))
        browser = self.private.test_client()
        browser.set_cookie(auth.COOKIE, token, domain=RP_ID)
        with at(30):
            self.asked_to_confirm(self.post(browser, "/api/passkeys/options"), accounts.SIGN_IN_AGAIN, [])
            status, said = self.confirmed(browser)
            self.assertEqual((400, accounts.NOT_YOUR_PASSWORD), (status, said["error"]), "no password to type")

    def test_one_with_no_password_whose_passkey_is_on_another_device_signs_in_again_by_google(self):
        made = accounts.add_person(self.accounts, "linnea", "Linnea Brook", email="linnea@example.org",
                                   grants={"library.db": "viewer"}).details["person_id"]
        person = accounts.person_by_identity(self.accounts, login="linnea")

        def by_google():
            token = store.write(self.accounts, lambda conn: accounts._open_session(   # as a Google sign-in opens one
                conn, accounts._now(), person, False, security.REMOTE_DOOR, None, None, "google"))
            browser = self.private.test_client()
            browser.set_cookie(auth.COOKIE, token, domain=RP_ID)
            return browser
        with at(0):
            self.assertEqual(200, self.add_passkey(by_google(), Phone())[0], "the laptop's, her first")
        with at(60):
            phone = by_google()   # the phone holds no passkey of the laptop's
            status, said = self.add_passkey(phone, Phone())
            self.assertEqual(200, status, "her sign-in by Google just now is her confirm: %s" % said)
        with at(60 + 30):
            # the box shows this sentence with Use a passkey and Cancel only: it names her other way, the one that
            # worked at 60
            said = accounts.CONFIRM_TO_ADD_A_PASSKEY + accounts.OR_SIGN_IN_AGAIN
            self.assertIn("Sign out and sign in again", said)
            self.asked_to_confirm(self.post(phone, "/api/passkeys/options"), said, ["passkey"])
            mine = accounts.passkeys_of(self.accounts, made)[0]["id"]
            self.asked_to_confirm(self.post(phone, "/api/passkeys/remove", {"id": mine}),
                                  accounts.CONFIRM_TO_REMOVE_A_PASSKEY + accounts.OR_SIGN_IN_AGAIN, ["passkey"])
        self.assertEqual(2, len(accounts.passkeys_of(self.accounts, made)))


class AVersionFiveAccountsFile(AnOlderAccountsFile):
    def test_the_remote_door_brings_it_to_version_six_its_sessions_still_signed_in(self):
        home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        path = accounts.file_in(home.data)
        with self.of_version(5):   # the version-5 code's own making
            accounts.make_first_admin(path, "warden", "Ada Warden", PASSWORD)
            token = accounts.sign_in(path, "warden", PASSWORD, security.REMOTE_DOOR).details["token"]
        app = web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR)
        app.testing = True
        self.assertEqual([None], store.read(path, lambda cur: [row[0] for row in cur.execute(
            "SELECT confirmed_at FROM sessions")]), "a session of version 5 was never confirmed")
        browser = app.test_client()
        browser.set_cookie(auth.COOKIE, token, domain=RP_ID)
        self.assertEqual("warden", browser.get("/api/account", base_url=REMOTE).get_json()["login"])
        self.assertIsNone(accounts.upgrade(path), "a second start finds it done")
        with self.of_version(5), self.assertRaises(Unavailable) as older:
            accounts.session(path, token)   # an older installed door, until the hand-over installs it
        self.assertIn("is of version %d, not 5" % store.SCHEMA_VERSION, str(older.exception))


if __name__ == "__main__":
    unittest.main()
