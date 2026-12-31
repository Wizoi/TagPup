"""Managing one's own account from My account (Integration, I28; tagpup/web/account_routes.py): a family member signed
in on a phone and a laptop changes their name, which asks nothing more, and their email, which asks their password and
is refused when it is someone else's; changes their password, which asks the current one, guessed only as often as a
sign-in, and signs out their other devices while this one stays; signs out everywhere else; and can touch nobody's
account but their own. A tablet left signed in on their account is found in the list of their own devices and signed out
alone, at either door, a capped admin's too (I69; docs/plans/admin-redesign.md, AR14). Each test in a home of its own, through Flask's test client. Fictional names.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402

HOST = "photos.example.org"
REMOTE = "https://" + HOST
POND_NAME = "pond.example.org"
POND = "https://" + POND_NAME
PASSWORD = "a long meadow walk"
NEW_PASSWORD = "a longer river path"
SIGNED = {"X-TagPup": "1", "X-Forwarded-For": "203.0.113.9"}


class ManagingYourOwnAccount(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        environ = mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST + ", " + POND_NAME,
                                                   "TAGPUP_PUBLIC_HOST": POND_NAME})
        environ.start()
        self.addCleanup(environ.stop)
        cheap = accounts.cheap_hashing_for_tests()
        cheap.__enter__()
        self.addCleanup(cheap.__exit__, None, None, None)
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        library_actions.create(self.home.library("library.db"))
        self.library = Library(self.home.library("library.db"))
        self.accounts = accounts.file_in(self.home.data)
        self.runtime = Runtime()
        accounts.make_first_admin(self.accounts, "warden", "Ada Warden", PASSWORD)
        for login, name, email in (("wren", "Wren Holloway", "wren@example.org"),
                                   ("tamsin", "Tamsin Reed", "tamsin@example.org")):
            added = accounts.add_person(self.accounts, login, name, email, {"library.db": "viewer"})
            invited = accounts.invite(self.accounts, added.details["person_id"])
            welcomed = accounts.accept_invite(self.accounts, invited.details["token"], PASSWORD, "remote")
            accounts.sign_out(self.accounts, welcomed.details["token"])   # each test signs in the devices it needs

    def client(self, door=security.REMOTE_DOOR):
        made = web.create_app(startup=self.library, runtime=self.runtime, door=door)
        made.testing = True
        return made.test_client()

    def signed_in(self, login="wren", password=PASSWORD):
        client = self.client()
        reply = client.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": login, "password": password})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return client

    def mine(self, client):
        reply = client.get("/api/account", base_url=REMOTE)
        return reply.status_code, reply.get_json()

    def post(self, client, route, body=None, headers=SIGNED):
        return client.post(route, base_url=REMOTE, headers=headers, json=body or {})

    def test_the_page_is_theirs_signed_in_and_sign_in_first_otherwise(self):
        phone, laptop = self.signed_in(), self.signed_in()
        self.assertEqual(200, phone.get("/account", base_url=REMOTE).status_code)
        stranger = self.client().get("/account", base_url=REMOTE)
        self.assertEqual((302, "/signin?next=%2Faccount"), (stranger.status_code, stranger.headers["Location"]))
        self.assertEqual(401, self.client().get("/api/account", base_url=REMOTE).status_code)
        status, me = self.mine(phone)
        self.assertEqual((200, "wren", "Wren Holloway", "wren@example.org", False),
                         (status, me["login"], me["display_name"], me["email"], me["admin"]))
        self.assertNotIn("password_hash", me)
        self.assertEqual(200, self.mine(laptop)[0])

    def test_a_name_alone_asks_nothing_more_and_a_new_email_asks_the_password(self):
        phone = self.signed_in()
        reply = self.post(phone, "/api/account/details", {"display_name": "  Wren H.  ", "email": "wren@example.org"})
        self.assertEqual((200, 1), (reply.status_code, reply.get_json()["changed"]))
        self.assertEqual("Wren H.", self.mine(phone)[1]["display_name"])
        self.assertEqual("Wren H.", self.signed_in().get("/api/me", base_url=REMOTE).get_json()["display_name"])
        for password in (None, "", "not my password"):
            reply = self.post(phone, "/api/account/details",
                              {"display_name": "Wren H.", "email": "wren.h@example.org", "password": password})
            self.assertEqual(400, reply.status_code, password)
            self.assertEqual(accounts.NOT_YOUR_PASSWORD, reply.get_json()["error"])
        self.assertEqual("wren@example.org", self.mine(phone)[1]["email"])
        reply = self.post(phone, "/api/account/details",
                          {"display_name": "Wren H.", "email": "Wren.H@Example.org", "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertEqual("wren.h@example.org", self.mine(phone)[1]["email"], "kept case-folded, as it is looked up")
        cleared = self.post(phone, "/api/account/details", {"display_name": "Wren H.", "email": "", "password": PASSWORD})
        self.assertEqual(200, cleared.status_code)
        self.assertIsNone(self.mine(phone)[1]["email"])
        kinds = [(kind, detail) for _at, _id, kind, _address, detail, *_ in accounts.events(self.accounts)
                 if kind in ("details changed", "email changed")]
        self.assertEqual([("details changed", "name by themselves"),
                          ("email changed", "by themselves, from wren@example.org to wren.h@example.org, 1 other "
                                            "sessions ended"),
                          ("email changed", "by themselves, from wren.h@example.org to none, 0 other sessions ended")],
                         kinds, "the admin can see which address it was, and was made")

    def test_a_new_email_signs_out_the_other_devices_a_name_does_not(self):
        phone, laptop = self.signed_in(), self.signed_in()
        self.post(phone, "/api/account/details", {"display_name": "Wren H.", "email": "wren@example.org"})
        self.assertEqual(200, self.mine(laptop)[0], "a name changed signs nobody out")
        reply = self.post(phone, "/api/account/details",
                          {"display_name": "Wren H.", "email": "wren.h@example.org", "password": PASSWORD})
        self.assertEqual((200, 1), (reply.status_code, reply.get_json()["elsewhere_ended"]))
        self.assertEqual((401, 200), (self.mine(laptop)[0], self.mine(phone)[0]),
                         "whoever set the email holds the session it was set from, and only that one")

    def test_an_email_changed_in_another_tab_is_not_written_back(self):
        first, second = self.signed_in(), self.signed_in()
        self.post(first, "/api/account/details", {"display_name": "Wren Holloway", "email": "wren.h@example.org",
                                                  "password": PASSWORD})
        # The second tab, open on the old email, saves only a new name: it sends the email it showed.
        reply = self.post(second, "/api/account/details", {"display_name": "Wren H.", "email": "wren@example.org"})
        self.assertIn(reply.status_code, (400, 401))
        self.assertEqual("wren.h@example.org", next(p for p in accounts.people(self.accounts)
                                                     if p["login"] == "wren")["email"])

    def test_a_reset_landing_while_the_password_is_checked_changes_nothing(self):
        phone = self.signed_in()
        wren = next(p for p in accounts.people(self.accounts) if p["login"] == "wren")
        checked = accounts._confirmed

        def reset_meanwhile(*args, **kwargs):
            answer = checked(*args, **kwargs)
            accounts.invite(self.accounts, wren["id"])   # the admin's reset lands between the check and the write
            return answer
        with mock.patch.object(accounts, "_confirmed", reset_meanwhile):
            details = self.post(phone, "/api/account/details", {"display_name": "Wren Holloway",
                                                                "email": "wren.h@example.org", "password": PASSWORD})
        self.assertEqual(401, details.status_code, details.get_data(as_text=True))
        self.assertEqual("wren@example.org", next(p for p in accounts.people(self.accounts)
                                                  if p["login"] == "wren")["email"])

    def test_a_password_change_racing_a_reset_is_refused(self):
        phone = self.signed_in()
        wren = next(p for p in accounts.people(self.accounts) if p["login"] == "wren")
        checked = accounts._confirmed

        def reset_meanwhile(*args, **kwargs):
            answer = checked(*args, **kwargs)
            accounts.invite(self.accounts, wren["id"])
            return answer
        with mock.patch.object(accounts, "_confirmed", reset_meanwhile):
            reply = self.post(phone, "/api/account/password", {"current": PASSWORD, "new": NEW_PASSWORD})
        self.assertEqual(401, reply.status_code)
        old = self.client().post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                 json={"login": "wren", "password": NEW_PASSWORD})
        self.assertEqual(400, old.status_code, "the reset holds: no password set behind it")

    def test_someone_elses_email_is_asked_only_as_often_as_a_password_is_guessed(self):
        phone = self.signed_in()
        for _probe in range(accounts.TAKEN_LIMIT.failures):
            reply = self.post(phone, "/api/account/details",
                              {"display_name": "Wren Holloway", "email": "tamsin@example.org", "password": PASSWORD})
            self.assertEqual(accounts.EMAIL_TAKEN, reply.get_json()["error"])
        locked = self.post(phone, "/api/account/details",
                           {"display_name": "Wren Holloway", "email": "nobody@example.org", "password": PASSWORD})
        self.assertEqual((400, accounts.NOT_YOUR_PASSWORD), (locked.status_code, locked.get_json()["error"]),
                         "no more answers about who has an email")

    def test_a_name_holds_no_control_characters(self):
        phone = self.signed_in()
        for name in ("Wren" + chr(0x202E) + "nerW", "Wren" + chr(10) + "Holloway", "Wren" + chr(0) + "H"):
            reply = self.post(phone, "/api/account/details", {"display_name": name, "email": "wren@example.org"})
            self.assertEqual(400, reply.status_code, repr(name))
        self.assertEqual(200, self.post(phone, "/api/account/details",
                                        {"display_name": "Wrén Hólloway-Ō'Brien", "email": "wren@example.org"}).status_code)

    def test_someone_elses_email_is_refused_and_their_account_is_untouched(self):
        phone = self.signed_in()
        for email in ("tamsin@example.org", "TAMSIN@example.org"):
            reply = self.post(phone, "/api/account/details",
                              {"display_name": "Wren Holloway", "email": email, "password": PASSWORD})
            self.assertEqual((400, accounts.EMAIL_TAKEN), (reply.status_code, reply.get_json()["error"]))
        tamsin = next(p for p in accounts.people(self.accounts) if p["login"] == "tamsin")
        self.assertEqual(("Tamsin Reed", "tamsin@example.org"), (tamsin["display_name"], tamsin["email"]))
        # A person the body names is not read: the session's own account is changed, never another's.
        reply = self.post(phone, "/api/account/details", {"person_id": tamsin["id"], "display_name": "Taken Over",
                                                          "email": "wren@example.org"})
        self.assertEqual(200, reply.status_code)
        names = {p["login"]: p["display_name"] for p in accounts.people(self.accounts)}
        self.assertEqual(("Taken Over", "Tamsin Reed"), (names["wren"], names["tamsin"]))
        self.assertEqual(400, self.post(phone, "/api/account/details", {"display_name": " ", "email": ""}).status_code)

    def test_a_new_password_asks_the_current_one_and_signs_out_the_other_devices(self):
        phone, laptop = self.signed_in(), self.signed_in()
        wrong = self.post(phone, "/api/account/password", {"current": "not my password", "new": NEW_PASSWORD})
        self.assertEqual((400, accounts.NOT_YOUR_PASSWORD), (wrong.status_code, wrong.get_json()["error"]))
        short = self.post(phone, "/api/account/password", {"current": PASSWORD, "new": "short"})
        self.assertEqual(400, short.status_code)
        self.assertEqual(200, self.mine(laptop)[0], "a refused change signs nobody out")
        reply = self.post(phone, "/api/account/password", {"current": PASSWORD, "new": NEW_PASSWORD})
        self.assertEqual((200, 1, 1), (reply.status_code, reply.get_json()["changed"], reply.get_json()["elsewhere_ended"]))
        self.assertEqual(401, self.mine(laptop)[0], "the laptop is signed out")
        [left] = phone.get("/api/account/sessions", base_url=REMOTE).get_json()["sessions"]
        self.assertTrue(left["yours"], "this phone stays")
        old = self.client().post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": "wren", "password": PASSWORD})
        self.assertEqual(400, old.status_code)
        self.signed_in(password=NEW_PASSWORD)

    def test_the_current_password_is_guessed_only_as_often_as_a_sign_in(self):
        phone, laptop = self.signed_in(), self.signed_in()
        for guess in range(accounts.ACCOUNT_LIMIT.failures):
            moved = {**SIGNED, "X-Forwarded-For": "203.0.113.%d" % (40 + guess)}   # a new address each guess
            self.post(phone, "/api/account/password", {"current": "a wrong guess here", "new": NEW_PASSWORD}, moved)
        self.assertEqual(401, self.mine(phone)[0], "the fifth ended the session that guessed")
        locked = self.post(laptop, "/api/account/password", {"current": PASSWORD, "new": NEW_PASSWORD})
        self.assertEqual(400, locked.status_code, "the right one is refused while the login is locked, in every session")
        self.assertEqual(400, self.post(laptop, "/api/account/details", {"display_name": "Wren", "email": "w@example.org",
                                                                         "password": PASSWORD}).status_code)
        failed = [detail for _at, _id, kind, _address, detail, *_ in accounts.events(self.accounts) if kind == "failed"]
        self.assertEqual(accounts.ACCOUNT_LIMIT.failures, len(failed))
        self.assertTrue(all("asked again while signed in" in detail for detail in failed))
        accounts.forget_limits()   # as a restart: the lock is read back from its event
        elsewhere = {**SIGNED, "X-Forwarded-For": "203.0.113.44"}
        self.assertEqual(400, self.post(laptop, "/api/account/password", {"current": PASSWORD, "new": NEW_PASSWORD},
                                        headers=elsewhere).status_code, "kept across a restart, at every address")

    def test_sign_out_everywhere_else_keeps_this_device(self):
        phone, laptop, tablet = self.signed_in(), self.signed_in(), self.signed_in()
        other = self.signed_in("tamsin")
        reply = self.post(phone, "/api/account/sign-out-elsewhere")
        self.assertEqual((200, 2), (reply.status_code, reply.get_json()["changed"]))
        self.assertEqual((401, 401, 200, 200), (self.mine(laptop)[0], self.mine(tablet)[0], self.mine(phone)[0],
                                                self.mine(other)[0]), "only Wren's other sessions end")
        again = self.post(phone, "/api/account/sign-out-elsewhere")
        self.assertEqual(0, again.get_json()["changed"])

    def device(self, login, door, agent, way="password"):
        """A browser signed in at `door`, as every way in ends: (its client, its token, the door's address)."""
        person = accounts.person_by_identity(self.accounts, login=login)
        token = store.write(self.accounts, lambda conn: accounts._open_session(
            conn, accounts._now(), person, True, door, agent, "203.0.113.77", way))
        public = door == accounts.PUBLIC_DOOR
        made = web.create_app(startup=self.library, runtime=self.runtime, door=security.REMOTE_DOOR, public=public)
        made.testing = True
        client, base = made.test_client(), POND if public else REMOTE
        client.set_cookie(auth.COOKIE, token, domain=POND_NAME if public else HOST)
        return client, token, base

    def listed(self, device, query=""):
        client, _token, base = device
        reply = client.get("/api/account/sessions" + query, base_url=base)
        return reply.status_code, reply.get_json().get("sessions")

    def ended(self, device, session, **more):
        client, _token, base = device
        reply = client.post("/api/account/sessions/end", base_url=base, headers=SIGNED,
                            json={"id": session["id"], "created_at": session["created_at"], **more})
        return reply.status_code, reply.get_json()

    def signed_out_events(self):
        return [(person, detail) for _at, person, kind, _address, detail, *_ in accounts.events(self.accounts)
                if kind == "signed out" and detail]

    def test_a_tablet_left_signed_in_is_found_in_their_list_and_signed_out_alone(self):
        for login, way in (("wren", "password"), ("warden", "passkey")):   # the admin at the public door is capped
            with self.subTest(login):
                before = len(self.signed_out_events())
                phone = self.device(login, "public", "a phone", way)
                tablet, laptop = self.device(login, "remote", "a tablet"), self.device(login, "remote", "a laptop")
                status, sessions = self.listed(phone)
                self.assertEqual((200, ["a phone", "a laptop", "a tablet"], [True, False, False], "public remote remote"),
                                 (status, [s["user_agent"] for s in sessions], [s["yours"] for s in sessions],
                                  " ".join(s["door"] for s in sessions)))
                self.assertEqual({"id", "created_at", "last_seen_at", "expires_at", "keep", "door", "user_agent", "yours"},
                                 set(sessions[0]))
                status, reply = self.ended(phone, sessions[2])
                self.assertEqual((200, 1, ["a phone", "a laptop"]),
                                 (status, reply["changed"], [s["user_agent"] for s in reply["sessions"]]))
                self.assertEqual((401, 200, 200), (self.listed(tablet)[0], self.listed(laptop)[0], self.listed(phone)[0]))
                status, again = self.ended(phone, sessions[2])
                self.assertEqual((200, 0, reply["sessions"]), (status, again["changed"], again["sessions"]))
                status, reply = self.ended(laptop, sessions[0])
                self.assertEqual((200, 1, 401), (status, reply["changed"], self.listed(phone)[0]), "from the other door too")
                self.assertEqual(["by themselves, another device, signed in at the private address",
                                  "by themselves, another device, signed in at the public address"],
                                 [detail for _person, detail in self.signed_out_events()[before:]], "each once")
                said = repr(self.listed(laptop)) + repr(reply)
                for secret in ("203.0.113", HOST, POND_NAME, laptop[1], accounts._token_hash(laptop[1])):
                    self.assertNotIn(secret, said)

    def test_only_their_own_devices_are_listed_or_ended_whoever_the_request_names(self):
        wren, tamsin = self.device("wren", "remote", "a tablet"), self.device("tamsin", "public", "a phone")
        [hers] = self.listed(tamsin)[1]
        [mine] = self.listed(wren)[1]
        other = accounts.person_by_identity(self.accounts, login="tamsin").id
        self.assertEqual((200, [mine]), self.listed(wren, "?person=%d&person_id=%d" % (other, other)))
        for named in ({}, {"person_id": other}, {"person": other}):
            self.assertEqual((200, {"success": True, "changed": 0, "sessions": [mine]}), self.ended(wren, hers, **named))
        self.assertEqual(0, self.ended(wren, dict(mine, created_at="2026-01-02T03:04:05Z"))[1]["changed"],
                         "a row's number alone names nothing")
        self.assertEqual((200, [hers]), self.listed(tamsin), "Tamsin's phone stays signed in")
        self.assertEqual([], self.signed_out_events())
        for body in ({}, {"id": "1", "created_at": mine["created_at"]}, {"id": mine["id"]}):
            self.assertEqual(400, self.post(wren[0], "/api/account/sessions/end", body).status_code, body)
        forged = self.post(wren[0], "/api/account/sessions/end", mine, headers={})
        self.assertEqual((403, 200), (forged.status_code, self.listed(wren)[0]), "another site's page sends no X-TagPup")
        before = len(self.signed_out_events())
        self.assertEqual(1, self.ended(wren, mine)[1]["changed"], "the device in use is ended as any other")
        self.assertEqual(["by themselves, this device, signed in at the private address"],
                         [detail for _person, detail in self.signed_out_events()[before:]], "and says it was the one asking")
        self.assertEqual((401, 401), (self.listed(wren)[0], self.ended(wren, mine)[0]), "and its next request signs in")

    def test_a_change_is_sent_by_tagpups_own_pages_only_and_never_at_this_pcs_door(self):
        phone = self.signed_in()
        forged = self.post(phone, "/api/account/details", {"display_name": "Forged", "email": ""},
                           headers={"X-Forwarded-For": "203.0.113.9"})
        self.assertEqual(403, forged.status_code, "a form of another site cannot send X-TagPup")
        self.assertEqual("Wren Holloway", self.mine(phone)[1]["display_name"])
        local = self.client(security.LOCAL_DOOR)
        self.assertEqual(404, local.get("/api/account", base_url="http://localhost:8090").status_code)
        self.assertEqual(404, local.get("/account", base_url="http://localhost:8090").status_code)

    def test_a_signed_out_session_changes_nothing(self):
        phone = self.signed_in()
        self.post(phone, "/api/signout")
        reply = self.post(phone, "/api/account/details", {"display_name": "Ghost", "email": ""})
        self.assertEqual(401, reply.status_code)
        self.assertEqual("Wren Holloway", {p["login"]: p["display_name"] for p in accounts.people(self.accounts)}["wren"])


if __name__ == "__main__":
    unittest.main()
