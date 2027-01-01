"""The admin adds a phone for the public address (Integration, I60; docs/plans/add-a-phone-passkey.md, PP1).

What the owner lives through: at the desk, signed in at the private address, My account's "Add a phone for the public
address" makes a link good for 10 minutes and once; the phone opens it at the public address, makes a passkey there and
lands on the photos a contributor; days later the phone signs in there with it, capped as before. Nothing else of the
admin's changes: their password, other passkeys and session at the desk stay. What must not work: the link taken at the
private address (either name), a second link's first, a second tab's answer, an expired link (also mid-ceremony), a
link whose admin was lowered, disabled, invited again or signed out everywhere, a link made by a capped admin or by a
contributor or with no public name, the link's token as an invite; a public door's passkey is no way in: not for an
admin who can sign in (LAST_ADMIN), not for the admin's last passkey of the private address (LAST_WAY_IN), and
presented where the private door would take its name it still opens a capped session; the phone, capped, removes no
passkey of the private address. An accounts file of version 4 is brought to version 5 as the remote door starts, its
invites still invites.

The phone is tests/test_signing_in_with_a_passkey.py's software authenticator; the private door (8091) and the public
door (8092) are two apps of one home, as the server runs them, through Flask's test client. Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_signing_in_with_a_passkey import Phone, confirmed_by_passkey  # noqa: E402
from test_signing_in_with_google import AnOlderAccountsFile  # noqa: E402

from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import account_routes, auth, security  # noqa: E402
from tagpup.web import app as web  # noqa: E402

NAME = "photos.example.org:8443"
REMOTE = "https://" + NAME
RP_ID = "photos.example.org"
POND_NAME = "pond.example.org"
POND = "https://" + POND_NAME
SIGNED = {"X-TagPup": "1"}
PASSWORD = "a long meadow walk"
TABLES = ("people", "invites", "passkeys", "sessions", "ceremonies", "events")


class PhoneLink(unittest.TestCase):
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
        self.desk = self.signed_in("warden")

    def post(self, client, route, body=None, base=REMOTE):
        reply = client.post(route, base_url=base, headers=SIGNED, json=body or {})
        return reply.status_code, reply.get_json()

    def signed_in(self, login):
        """A browser at the private address signed in by password just now, and confirmed it's them since, as one
        making a phone link has (accounts._passkeys_proven)."""
        client = self.private.test_client()
        status, said = self.post(client, "/api/signin", {"login": login, "password": PASSWORD})
        self.assertEqual(200, status, said)
        status, said = self.post(client, "/api/account/confirm", {"password": PASSWORD})
        self.assertEqual(200, status, said)
        return client

    def link(self, client=None):
        """The link My account makes at the private address, and its token."""
        status, made = self.post(client or self.desk, "/api/account/phone-link")
        self.assertEqual(200, status, made)
        return made["link"], urlsplit(made["link"]).fragment

    def options(self, token, client=None, base=POND):
        return self.post(client or self.public.test_client(), "/api/add-phone/passkey/options", {"token": token}, base)

    def answer(self, token, began, phone, client, base=POND):
        return self.post(client, "/api/add-phone/passkey", {"token": token, "ceremony": began["ceremony"],
                                                             "credential": phone.create(began["options"]),
                                                             "name": "iPhone"}, base)

    def take(self, token, phone=None, client=None):
        """The phone opens the link at the public address and adds a passkey: (status, said, its browser)."""
        client = client or self.public.test_client()
        status, began = self.options(token, client)
        if status != 200:
            return status, began, client
        status, said = self.answer(token, began, phone or Phone(origin=POND), client)
        return status, said, client

    def refused(self, sentence, answer):
        self.assertEqual((400, sentence), (answer[0], answer[1]["error"]), answer)

    def capped(self, client, base=POND):
        """A session capped at the public door's rule: a contributor, told so, no admin route answered."""
        me = client.get("/api/me", base_url=base).get_json()
        self.assertEqual((False, True), (me["admin"], me["capped"]), me)
        self.assertEqual(403, client.get("/library/api/accounts", base_url=base).status_code)

    def rows(self):
        """What the accounts file holds: every table's rows that a refusal must leave as they were."""
        return store.read(self.accounts, lambda cur: [cur.execute("SELECT * FROM %s ORDER BY 1" % table).fetchall()
                                                      for table in TABLES])

    def passkey_sign_in(self, phone, app, base):
        client = app.test_client()
        _s, asked = self.post(client, "/api/signin/passkey/options", base=base)
        status, said = self.post(client, "/api/signin/passkey", {"ceremony": asked["ceremony"],
                                                                 "credential": phone.get(asked["options"])}, base)
        self.assertEqual(200, status, said)
        return client

    def second_admin(self, login):
        """Another admin with a password, signed in at the private address: (their id, their browser)."""
        made = accounts.add_person(self.accounts, login, login.title() + " Fenwick", is_admin=True).details["person_id"]
        token = accounts.invite(self.accounts, made).details["token"]
        self.assertTrue(accounts.accept_invite(self.accounts, token, PASSWORD, security.REMOTE_DOOR).ok)
        return made, self.signed_in(login)


class TheOwnersPath(PhoneLink):
    def test_made_at_the_desk_taken_on_the_phone_capped_and_signed_in_there_days_later(self):
        account = self.desk.get("/api/account", base_url=REMOTE).get_json()
        self.assertEqual((POND, False), (account["public_address"], account["capped"]))
        link, token = self.link()
        phone = Phone(origin=POND)
        status, said, browser = self.take(token, phone)
        self.assertEqual(200, status, said)
        self.assertIsNotNone(browser.get_cookie(auth.COOKIE, domain=POND_NAME), "the phone is signed in")
        self.capped(browser)
        # Nothing else of the admin's changed: the desk's session, the password, one passkey added, for the public door.
        me = self.desk.get("/api/me", base_url=REMOTE).get_json()
        self.assertEqual((True, False), (me["admin"], me["capped"]))
        self.assertEqual([("iPhone", accounts.PUBLIC_DOOR)],
                         [(key["name"], key["door"]) for key in accounts.passkeys_of(self.accounts, self.admin)])
        self.assertEqual(["public"], [key["door"] for key in
                                      self.desk.get("/api/passkeys", base_url=REMOTE).get_json()["passkeys"]])
        self.signed_in("warden")
        said = [(kind, detail) for _at, _who, kind, _where, detail, *_ in accounts.events(self.accounts, self.admin)]
        self.assertIn(("passkey added", "iPhone, from a phone link"), said)
        self.assertIn(("signed in", "by passkey"), said)
        self.assertEqual(["phone link made"], [kind for kind, _d in said if kind.startswith("phone link")])
        self.assertFalse([detail for _k, detail in said if detail and token in detail], "no event holds the token")
        # Days later, a fresh browser on the phone: in with the passkey, capped as before.
        later = accounts._now() + datetime.timedelta(days=3)
        with mock.patch.object(accounts, "_now", lambda: later):
            self.capped(self.passkey_sign_in(phone, self.public, POND))
        self.refused(accounts.PHONE_LINK_GONE, self.take(token))   # used once

    def test_the_link_is_the_public_address_its_token_after_the_hash(self):
        link, token = self.link()
        parts = urlsplit(link)
        self.assertEqual(("https", POND_NAME, "/add-phone", "", 43), (parts.scheme, parts.netloc, parts.path,
                                                                      parts.query, len(token)))
        self.assertEqual(link, POND + "/add-phone#" + token)

    def test_a_phone_with_no_passkey_is_told_so_and_the_link_works_still(self):
        page = self.public.test_client().get("/add-phone", base_url=POND)
        self.assertEqual(200, page.status_code)
        self.assertIn(accounts.PASSKEY_NOT_ADDED, page.get_data(as_text=True), "the page's words are the server's")
        _link, token = self.link()
        client = self.public.test_client()
        _s, began = self.options(token, client)
        wrong = Phone(origin="https://elsewhere.example.org")   # an answer that does not check out
        self.refused(accounts.PASSKEY_NOT_ADDED, self.answer(token, began, wrong, client))
        self.assertEqual([], accounts.passkeys_of(self.accounts, self.admin))
        self.assertEqual(200, self.take(token)[0], "within its minutes, on a phone that offers one")


class WhereTheLinkIsTaken(PhoneLink):
    def test_opened_at_the_private_address_by_either_name_it_makes_nothing(self):
        _link, token = self.link()
        before = self.rows()
        for base in (REMOTE, POND):
            with self.subTest(base=base):
                self.refused(accounts.PHONE_LINK_AT_THE_PUBLIC_ADDRESS,
                             self.options(token, self.private.test_client(), base))
                self.refused(accounts.PHONE_LINK_AT_THE_PUBLIC_ADDRESS, self.post(
                    self.private.test_client(), "/api/add-phone/passkey", {"token": token, "ceremony": "x"}, base))
        self.assertEqual(before, self.rows(), "nothing written")
        local = web.create_app(runtime=Runtime(), door=security.LOCAL_DOOR).test_client()
        self.assertEqual(404, local.post("/api/add-phone/passkey/options", json={"token": token}).status_code)
        self.assertEqual(200, self.take(token)[0], "the link works still at the public address")

    def test_its_passkey_presented_where_the_private_door_takes_its_name_signs_in_capped(self):
        _link, token = self.link()
        phone = Phone(origin=POND)
        self.assertEqual(200, self.take(token, phone)[0])
        self.capped(self.passkey_sign_in(phone, self.private, POND))   # the private app, the public name (#5580's path)


class TwoAtOnce(PhoneLink):
    def test_a_second_link_ends_the_first(self):
        _first, old = self.link()
        _second, new = self.link()
        self.refused(accounts.PHONE_LINK_GONE, self.options(old))
        self.assertEqual(200, self.take(new)[0])

    def test_two_tabs_one_wins(self):
        _link, token = self.link()
        tabs = [self.public.test_client(), self.public.test_client()]
        began = [self.options(token, tab)[1] for tab in tabs]
        self.assertEqual(200, self.answer(token, began[0], Phone(origin=POND), tabs[0])[0])
        self.refused(accounts.PHONE_LINK_GONE, self.answer(token, began[1], Phone(origin=POND), tabs[1]))
        self.assertIsNone(tabs[1].get_cookie(auth.COOKIE, domain=POND_NAME), "no session for the second")
        self.assertEqual(1, len(accounts.passkeys_of(self.accounts, self.admin)))


class TheLinkEnds(PhoneLink):
    def at(self, minutes):
        later = accounts._now() + datetime.timedelta(minutes=minutes)
        return mock.patch.object(accounts, "_now", lambda: later)

    def test_at_ten_minutes_and_mid_ceremony(self):
        _link, token = self.link()
        with self.at(11):
            self.refused(accounts.PHONE_LINK_GONE, self.options(token))
        _link, token = self.link()
        client = self.public.test_client()
        with self.at(9):
            _s, began = self.options(token, client)
        with self.at(11):
            self.refused(accounts.PHONE_LINK_GONE, self.answer(token, began, Phone(origin=POND), client))
        self.assertEqual([], accounts.passkeys_of(self.accounts, self.admin))

    def test_with_the_admins_ways_in_lowered_disabled_invited_again_or_signed_out_everywhere(self):
        ends = {"lowered": lambda who: accounts.set_admin(self.accounts, who, False),
                "disabled": lambda who: accounts.disable(self.accounts, who),
                "invited again": lambda who: accounts.invite(self.accounts, who),
                "signed out everywhere": lambda who: accounts.sign_out_everywhere(self.accounts, who)}
        for n, (what, end) in enumerate(ends.items()):
            with self.subTest(what):
                who, desk = self.second_admin("bram%d" % n)
                _link, token = self.link(desk)
                self.assertTrue(end(who).ok)
                self.refused(accounts.PHONE_LINK_GONE, self.options(token))

    def test_disabling_ends_an_admins_link_and_anyones_invite_not_used_yet(self):
        bram, desk = self.second_admin("bram")
        _link, token = self.link(desk)
        tamsin = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway",
                                     grants={"library.db": "viewer"}).details["person_id"]
        invite = accounts.invite(self.accounts, tamsin).details["token"]
        self.assertTrue(accounts.disable(self.accounts, bram).ok and accounts.disable(self.accounts, tamsin).ok)
        self.refused(accounts.PHONE_LINK_GONE, self.options(token))
        self.assertEqual(accounts.INVITE_GONE, accounts.accept_invite(self.accounts, invite, PASSWORD,
                                                                      security.REMOTE_DOOR).refused)
        self.assertEqual([], store.read(self.accounts, lambda cur: cur.execute(
            "SELECT purpose FROM invites WHERE used_at IS NULL").fetchall()))

    def test_taken_by_an_admin_lowered_meanwhile(self):
        who, desk = self.second_admin("bram")
        _link, token = self.link(desk)
        client = self.public.test_client()
        _s, began = self.options(token, client)
        store.write(self.accounts, lambda conn: store.set_admin(conn, who, False))   # lowered by a write of its own
        self.refused(accounts.PHONE_LINK_GONE, self.answer(token, began, Phone(origin=POND), client))
        self.assertEqual([], accounts.passkeys_of(self.accounts, who))


class WhoMakesOne(PhoneLink):
    def test_a_capped_admin_a_contributor_and_an_old_sign_in_are_refused(self):
        _link, token = self.link()
        _s, _said, capped = self.take(token)
        self.assertEqual(403, self.post(capped, "/api/account/phone-link", base=POND)[0], "capped: a contributor")
        made = accounts.add_person(self.accounts, "wren", "Wren Holloway",
                                   grants={"library.db": "contributor"}).details["person_id"]
        accounts.accept_invite(self.accounts, accounts.invite(self.accounts, made).details["token"], PASSWORD, "remote")
        self.assertEqual(403, self.post(self.signed_in("wren"), "/api/account/phone-link")[0])
        wren = accounts.session(self.accounts, self.signed_in("wren").get_cookie(auth.COOKIE, domain=RP_ID).value)
        self.assertEqual(accounts.PHONE_LINK_ADMINS_ONLY, accounts.make_phone_link(self.accounts, wren).refused)
        account = self.signed_in("wren").get("/api/account", base_url=REMOTE).get_json()
        self.assertFalse(account["admin"], "the page offers the button to an admin alone")
        later = accounts._now() + datetime.timedelta(minutes=20)
        with mock.patch.object(accounts, "_now", lambda: later):
            status, said = self.post(self.desk, "/api/account/phone-link")
        self.assertEqual((409, accounts.CONFIRM_TO_ADD_A_PASSKEY, True), (status, said["error"], said["confirm"]))

    def test_no_public_name_no_link(self):
        for named in ({}, {"TAGPUP_PUBLIC_HOST": "elsewhere.example.org"}):
            with self.subTest(named=named), mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}):
                os.environ.pop("TAGPUP_PUBLIC_HOST", None)
                os.environ.update(named)
                self.assertIsNone(self.desk.get("/api/account", base_url=REMOTE).get_json()["public_address"])
                before = self.rows()
                self.refused(account_routes.NO_PUBLIC_ADDRESS, self.post(self.desk, "/api/account/phone-link"))
                self.assertEqual(before, self.rows())


class NoInvite(PhoneLink):
    def test_the_links_token_is_no_invite_and_an_invites_no_link(self):
        _link, token = self.link()
        before = self.rows()
        client = self.public.test_client()
        self.refused(accounts.INVITE_GONE, self.post(client, "/api/welcome", {"token": token, "password": PASSWORD},
                                                     POND))
        self.refused(accounts.INVITE_GONE, self.post(client, "/api/welcome/passkey/options", {"token": token}, POND))
        google = accounts.oidc_begin(self.accounts, "google", {}, "b" * 43, invite=token, door=accounts.PUBLIC_DOOR)
        self.assertEqual("invite-gone", google.details["said"])
        self.assertEqual(before, self.rows(), "nothing written")
        made = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway", grants={"library.db": "viewer"})
        invite = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        self.refused(accounts.PHONE_LINK_GONE, self.options(invite))
        self.assertEqual(200, self.take(token)[0], "the link works still")


class NoWayIn(PhoneLink):
    def bram_with_a_phone(self):
        """An admin with no password, a passkey of the private address and the phone's: (id, desk, phone's browser,
        private passkey id, phone's passkey id)."""
        bram = accounts.add_person(self.accounts, "bram", "Bram Fenwick", is_admin=True).details["person_id"]
        invite = accounts.invite(self.accounts, bram).details["token"]
        desk, laptop = self.private.test_client(), Phone()
        _s, began = self.post(desk, "/api/welcome/passkey/options", {"token": invite})
        self.assertEqual(200, self.post(desk, "/api/welcome/passkey", {
            "token": invite, "ceremony": began["ceremony"], "credential": laptop.create(began["options"])})[0])
        _link, token = self.link(confirmed_by_passkey(desk, laptop))
        status, _said, phone = self.take(token)
        self.assertEqual(200, status)
        keys = {key["door"]: key["id"] for key in accounts.passkeys_of(self.accounts, bram)}
        return bram, desk, phone, keys[None], keys[accounts.PUBLIC_DOOR]

    def test_an_admin_with_no_password_keeps_their_last_private_passkey_and_may_drop_the_phones(self):
        bram, desk, _phone, private, public = self.bram_with_a_phone()
        before = self.rows()
        self.refused(accounts.LAST_WAY_IN, self.post(desk, "/api/passkeys/remove", {"id": private}))
        self.assertEqual(before, self.rows(), "the passkey at the desk stays")
        self.assertEqual((200, 1), (lambda s, r: (s, r["changed"]))(*self.post(desk, "/api/passkeys/remove",
                                                                                 {"id": public})))
        self.assertEqual([private], [key["id"] for key in accounts.passkeys_of(self.accounts, bram)])

    def test_the_phone_removes_no_passkey_of_the_private_address(self):
        bram, _desk, phone, private, public = self.bram_with_a_phone()
        before = self.rows()
        self.refused(accounts.REMOVE_PASSKEY_AT_THE_PRIVATE_ADDRESS,
                     self.post(phone, "/api/passkeys/remove", {"id": private}, POND))
        self.assertEqual(before, self.rows())
        self.assertEqual(1, self.post(phone, "/api/passkeys/remove", {"id": public}, POND)[1]["changed"],
                         "its own passkey, the phone may drop")
        self.assertEqual([private], [key["id"] for key in accounts.passkeys_of(self.accounts, bram)])
        # The owner's case: a password too, and still the phone takes no passkey of the desk's away.
        desk = self.desk
        _s, began = self.post(desk, "/api/passkeys/options")
        self.assertEqual(200, self.post(desk, "/api/passkeys/add", {"ceremony": began["ceremony"],
                                                                    "credential": Phone().create(began["options"])})[0])
        _link, token = self.link()
        _s, _said, warden_phone = self.take(token)
        mine = [key["id"] for key in accounts.passkeys_of(self.accounts, self.admin) if key["door"] is None]
        self.refused(accounts.REMOVE_PASSKEY_AT_THE_PRIVATE_ADDRESS,
                     self.post(warden_phone, "/api/passkeys/remove", {"id": mine[0]}, POND))
        self.assertEqual(2, len(accounts.passkeys_of(self.accounts, self.admin)))

    def test_the_phone_ten_minutes_on_is_told_first_what_no_sign_in_changes_then_to_sign_in_again(self):
        bram, _desk, phone, private, public = self.bram_with_a_phone()
        before = accounts.passkeys_of(self.accounts, bram)
        later = accounts._now() + accounts.RECENT_SIGN_IN + datetime.timedelta(minutes=1)
        with mock.patch.object(accounts, "_now", lambda: later):
            self.refused(accounts.REMOVE_PASSKEY_AT_THE_PRIVATE_ADDRESS,
                         self.post(phone, "/api/passkeys/remove", {"id": private}, POND))
            self.refused(accounts.SIGN_IN_AGAIN, self.post(phone, "/api/passkeys/remove", {"id": public}, POND))
        self.assertEqual(before, accounts.passkeys_of(self.accounts, bram), "nothing removed")
        self.assertEqual(1, self.post(phone, "/api/passkeys/remove", {"id": public}, POND)[1]["changed"],
                         "in the 10 minutes after its sign-in, the phone drops its own")

    def test_an_admin_with_only_a_public_door_passkey_is_no_admin_who_signs_in(self):
        bram, _desk, _phone, private, _public = self.bram_with_a_phone()
        self.assertEqual(1, store.read(self.accounts, lambda cur: store.admins_who_sign_in(cur, self.admin)), "bram")
        store.write(self.accounts, lambda conn: store.remove_passkeys(conn, bram, private))   # as an older build left it
        self.assertEqual(accounts.LAST_ADMIN, accounts.set_admin(self.accounts, self.admin, False).refused)


class AVersionFourAccountsFile(AnOlderAccountsFile):
    def test_the_remote_door_brings_it_to_version_five_its_invites_still_invites(self):
        home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": NAME}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        path = accounts.file_in(home.data)
        with self.of_version(4):   # the version-4 code's own making
            accounts.make_first_admin(path, "warden", "Ada Warden", PASSWORD)
            made = accounts.add_person(path, "tamsin", "Tamsin Holloway",
                                       grants={"library.db": "viewer"}).details["person_id"]
            token = "a-version-four-invite-token-of-forty-three-c"
            made_at = accounts._now()   # made today: an invite works for today's lifetime from its making
            store.write(path, lambda conn: conn.execute(   # as version 4's replace_invites wrote an invite
                "INSERT INTO invites (token_hash, person_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (accounts._token_hash(token), made, accounts._text(made_at),
                 accounts._text(made_at + datetime.timedelta(days=7)))))
        web.create_app(runtime=Runtime(), door=security.REMOTE_DOOR)
        self.assertEqual([("invite", None)], store.read(path, lambda cur: cur.execute(
            "SELECT purpose, used_at FROM invites").fetchall()))
        self.assertTrue(accounts.accept_invite(path, token, PASSWORD, security.REMOTE_DOOR).ok, "still an invite")
        self.assertIsNone(accounts.upgrade(path), "a second start finds it done")


if __name__ == "__main__":
    unittest.main()
