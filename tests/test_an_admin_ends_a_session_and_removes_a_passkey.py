"""An admin looks at where a person is signed in, ends one of those sessions and removes a passkey (Data, D17;
docs/plans/admin-redesign.md, "An admin ends a session").

What the admin lives through: a tablet left at a friend's house is signed out from the desk, and its next request is
refused while the person's own phone stays signed in. Two admins look at the same list and both press Sign out on the
same row: one ends it, the other is told nothing changed. An admin signs out the very browser they ask from. A row
number used again by a later sign-in is not the session the list named. A lost phone's passkey is removed, nobody signed
out by it; the last way in is refused, another admin's too, and when two admins remove one each at the same moment.
The admin's own passkey, removed from their own page an hour after they confirmed, asks the confirm Your passkeys asks.

Whole flows through Flask's test client, on the two doors of tests/test_the_admin_adds_a_phone_for_the_public_address.py
and this PC's own. Fictional names only.
"""
import datetime
import io
import json
import logging
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_signing_in_with_a_passkey import Phone, confirmed_by_passkey  # noqa: E402
from test_the_admin_adds_a_phone_for_the_public_address import PASSWORD, POND, REMOTE, PhoneLink  # noqa: E402

from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import accounts_routes, auth, security  # noqa: E402

SESSIONS, END = "/library/api/accounts/sessions", "/library/api/accounts/sessions/end"
REMOVE = "/library/api/accounts/passkeys/remove"
#: All a page is told of a session.
KEYS = {"id", "created_at", "last_seen_at", "expires_at", "keep", "door", "user_agent", "address", "yours"}


class TheAdminsDesk(PhoneLink):
    def setUp(self):
        super().setUp()
        self.wren = accounts.add_person(self.accounts, "wren", "Wren Ashdown",
                                        grants={"library.db": "viewer"}).details["person_id"]
        token = accounts.invite(self.accounts, self.wren).details["token"]
        self.assertTrue(accounts.accept_invite(self.accounts, token, PASSWORD, security.REMOTE_DOOR).ok)
        accounts.sign_out_everywhere(self.accounts, self.wren)

    def get(self, client, route, base=REMOTE):
        reply = client.get(route, base_url=base)
        return reply.status_code, reply.get_json()

    def sessions(self, person_id, client=None):
        status, said = self.get(client or self.desk, "%s?person=%d" % (SESSIONS, person_id))
        self.assertEqual(200, status, said)
        return said["sessions"]

    def end(self, person_id, session, client=None):
        return self.post(client or self.desk, END,
                         {"person_id": person_id, "id": session["id"], "created_at": session["created_at"]})

    def is_in(self, client):
        return client.get("/api/me", base_url=REMOTE).status_code == 200

    def events_of(self, kind, person_id=None):
        return [e[4] for e in accounts.events(self.accounts, person_id) if e[2] == kind]

    def this_pc(self):
        return web.create_app(runtime=Runtime(), door=security.LOCAL_DOOR).test_client()


class ASessionIsEnded(TheAdminsDesk):
    def test_the_one_left_elsewhere_is_refused_at_its_next_request_and_the_others_stay(self):
        tablet, phone = self.signed_in("wren"), self.signed_in("wren")
        listed = self.sessions(self.wren)
        self.assertEqual([KEYS, KEYS], [set(session) for session in listed])
        self.assertEqual([("remote", False)] * 2, [(s["door"], s["yours"]) for s in listed])
        tablets = min(listed, key=lambda session: session["id"])
        status, said = self.end(self.wren, tablets)
        self.assertEqual((200, True, 1), (status, said["success"], said["changed"]))
        self.assertEqual((False, True), (self.is_in(tablet), self.is_in(phone)))
        self.assertEqual([s["id"] for s in listed if s != tablets], [s["id"] for s in said["sessions"]])
        [as_listed] = [p for p in self.get(self.desk, "/library/api/accounts")[1]["people"] if p["id"] == self.wren]
        self.assertEqual(as_listed, said["person"], "the person as the list gives them")
        self.assertEqual(["the session opened %s, by person %d" % (tablets["created_at"], self.admin)],
                         self.events_of("signed out", self.wren))

    def test_two_admins_press_the_same_row_and_only_one_ends_it(self):
        _bram, other_desk = self.second_admin("bram")
        self.signed_in("wren")
        [seen_by_ada], [seen_by_bram] = self.sessions(self.wren), self.sessions(self.wren, other_desk)
        self.assertEqual(seen_by_ada, seen_by_bram)
        first, second = self.end(self.wren, seen_by_ada), self.end(self.wren, seen_by_bram, other_desk)
        self.assertEqual([(200, 1, []), (200, 0, [])],
                         [(status, said["changed"], said["sessions"]) for status, said in (first, second)])
        self.assertEqual(1, len(self.events_of("signed out", self.wren)), "the second press writes no event")

    def test_the_asker_ends_the_browser_they_ask_from(self):
        other = self.signed_in("warden")
        [mine] = [session for session in self.sessions(self.admin) if session["yours"]]
        status, said = self.end(self.admin, mine)
        self.assertEqual((200, 1), (status, said["changed"]))
        self.assertEqual((False, True), (self.is_in(self.desk), self.is_in(other)))
        self.assertEqual(401, self.end(self.admin, mine)[0], "signed out: asked to sign in")

    def test_a_row_number_used_again_and_another_persons_row_match_nothing(self):
        self.signed_in("wren")
        [gone] = self.sessions(self.wren)
        self.assertEqual(1, self.end(self.wren, gone)[1]["changed"])
        later = accounts._now() + datetime.timedelta(seconds=5)
        with mock.patch.object(accounts, "_now", lambda: later):
            again = self.signed_in("wren")
            [new] = self.sessions(self.wren)
            self.assertEqual(gone["id"], new["id"], "SQLite gave the number again")
            self.assertEqual(0, self.end(self.wren, gone)[1]["changed"])
            self.assertEqual(0, self.end(self.admin, new)[1]["changed"], "the row is not this person's")
            self.assertTrue(self.is_in(again))

    def test_an_expired_session_is_not_listed_and_a_phones_is_the_public_doors(self):
        _link, token = self.link()
        self.assertEqual(200, self.take(token)[0])
        self.assertEqual({"remote", "public"}, {session["door"] for session in self.sessions(self.admin)})
        long_after = accounts._now() + datetime.timedelta(days=400)
        with mock.patch.object(accounts, "_now", lambda: long_after):
            self.assertEqual([], accounts.sessions_of(self.accounts, self.admin))

    def test_no_token_nor_hash_of_one_is_in_a_reply_an_event_or_a_log(self):
        log = io.StringIO()
        handler, root = logging.StreamHandler(log), logging.getLogger()
        was = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        self.addCleanup(lambda: (root.removeHandler(handler), root.setLevel(was)))
        browser = self.signed_in("wren")
        secrets = [row[0] for row in store.read(self.accounts, lambda cur: cur.execute(
            "SELECT token_hash FROM sessions").fetchall())]
        secrets += [client.get_cookie(auth.COOKIE, domain="photos.example.org").value for client in (self.desk, browser)]
        self.assertEqual(4, len(secrets))
        [session] = self.sessions(self.wren)
        said = [self.desk.get("%s?person=%d" % (SESSIONS, person), base_url=REMOTE).get_data(as_text=True)
                for person in (self.wren, self.admin)]
        said.append(json.dumps(self.end(self.wren, session)))
        said.append(self.desk.get("/library/api/accounts/events", base_url=REMOTE).get_data(as_text=True))
        said += [repr(accounts.events(self.accounts)), log.getvalue()]
        for secret in secrets:
            self.assertFalse([text for text in said if secret in text], "a token, or its hash, was told")


class APasskeyIsRemoved(TheAdminsDesk):
    def with_passkeys(self, *names):
        """Someone with no password, a passkey of each name and a browser signed in: (their id, the browser). Each
        passkey after the first is added as the page adds one, after confirming it's them with the first."""
        made = accounts.add_person(self.accounts, "tamsin", "Tamsin Holloway", grants={"library.db": "viewer"})
        person_id = made.details["person_id"]
        token, phone, browser = accounts.invite(self.accounts, person_id).details["token"], Phone(), self.private.test_client()
        _s, began = self.post(browser, "/api/welcome/passkey/options", {"token": token})
        status, said = self.post(browser, "/api/welcome/passkey", {
            "token": token, "ceremony": began["ceremony"], "credential": phone.create(began["options"]), "name": names[0]})
        self.assertEqual(200, status, said)
        if names[1:]:
            confirmed_by_passkey(browser, phone)
        for name in names[1:]:
            _s, began = self.post(browser, "/api/passkeys/options")
            status, said = self.post(browser, "/api/passkeys/add", {
                "ceremony": began["ceremony"], "credential": Phone().create(began["options"]), "name": name})
            self.assertEqual(200, status, said)
        return person_id, browser

    def passkeys(self, person_id):
        return self.get(self.desk, "%s?person=%d" % (SESSIONS, person_id))[1]["passkeys"]

    def remove(self, person_id, passkey, client=None):
        return self.post(client or self.desk, REMOVE, {"person_id": person_id, "id": passkey["id"]})

    def test_a_lost_phones_goes_nobody_signed_out_and_the_last_one_stays(self):
        tamsin, browser = self.with_passkeys("Old phone", "Laptop")
        old, laptop = self.passkeys(tamsin)
        self.assertEqual([("Old phone", "remote"), ("Laptop", "remote")], [(k["name"], k["door"]) for k in (old, laptop)],
                         "the door by its word, as a session's")
        self.assertEqual(0, self.remove(self.wren, old)[1]["changed"], "not this person's")
        status, said = self.remove(tamsin, old)
        self.assertEqual((200, 1, [laptop], 1), (status, said["changed"], said["passkeys"], said["person"]["passkeys"]))
        self.assertTrue(self.is_in(browser), "removing a passkey ends no session")
        self.assertEqual(0, self.remove(tamsin, old)[1]["changed"], "a second press")
        self.assertEqual(["Old phone, by person %d" % self.admin], self.events_of("passkey removed"))
        self.refused(accounts.THEIR_LAST_WAY_IN, self.remove(tamsin, laptop))
        self.assertEqual([laptop], self.passkeys(tamsin))
        own = self.post(browser, "/api/passkeys/remove", {"id": laptop["id"]})
        self.refused(accounts.LAST_WAY_IN, own)

    def test_a_bad_passkey_id_is_refused_in_one_sentence_by_both_routes(self):
        tamsin, browser = self.with_passkeys("Laptop")
        for bad in (True, "1", -1, 2 ** 63):
            own = self.post(browser, "/api/passkeys/remove", {"id": bad})
            admins = self.post(self.desk, REMOVE, {"person_id": tamsin, "id": bad})
            self.assertEqual((400, 400), (own[0], admins[0]), bad)
            self.assertEqual(own[1]["error"], admins[1]["error"], bad)

    def test_the_admins_own_passkey_asks_the_confirm_your_passkeys_asks_and_anothers_asks_none(self):
        tamsin, _browser = self.with_passkeys("Old phone", "Laptop")
        _s, began = self.post(self.desk, "/api/passkeys/options")
        status, said = self.post(self.desk, "/api/passkeys/add", {
            "ceremony": began["ceremony"], "credential": Phone().create(began["options"]), "name": "Desk"})
        self.assertEqual(200, status, said)
        [desk] = self.passkeys(self.admin)
        old = self.passkeys(tamsin)[0]
        later = accounts._now() + accounts.RECENT_SIGN_IN + datetime.timedelta(hours=1)
        with mock.patch.object(accounts, "_now", lambda: later):
            status, said = self.remove(self.admin, desk)
            self.assertEqual((409, accounts.CONFIRM_TO_REMOVE_A_PASSKEY, True, ["password", "passkey"]),
                             (status, said["error"], said.get("confirm"), said.get("ways")), said)
            self.assertEqual([desk], self.passkeys(self.admin), "nothing removed")
            self.assertEqual(1, self.remove(tamsin, old)[1]["changed"], "another person's asks nothing")
            self.assertEqual(200, self.post(self.desk, "/api/account/confirm", {"password": PASSWORD})[0])
            status, said = self.remove(self.admin, desk)
            self.assertEqual((200, 1), (status, said["changed"]), said)
        self.assertEqual([], self.passkeys(self.admin))

    def test_another_admins_last_way_in_is_refused_too(self):
        tamsin, _browser = self.with_passkeys("Laptop")
        self.assertEqual(1, accounts.set_admin(self.accounts, tamsin, True).changed)
        self.refused(accounts.THEIR_LAST_WAY_IN, self.remove(tamsin, self.passkeys(tamsin)[0]))

    def test_two_admins_removing_one_each_at_once_leave_one(self):
        """Asked inside the write's transaction, the second asks once the first has written; asked before it, both would
        pass and she would have none."""
        tamsin, _browser = self.with_passkeys("Old phone", "Laptop")
        old, laptop = self.passkeys(tamsin)
        bram, _desk = self.second_admin("bram")
        real, main = store.signs_in_without, threading.current_thread()
        second_asked, overlapped, answers = threading.Event(), [], {}
        other = threading.Thread(target=lambda: answers.setdefault(
            "second", accounts.remove_passkey(self.accounts, tamsin, laptop["id"], by=bram, asker=None)))

        def asked(conn, person_id, passkey_id):
            if threading.current_thread() is not main:
                second_asked.set()
            elif not overlapped:
                other.start()
                overlapped.append(second_asked.wait(0.5))
            return real(conn, person_id, passkey_id)
        with mock.patch.object(store, "signs_in_without", asked):
            first = accounts.remove_passkey(self.accounts, tamsin, old["id"], by=self.admin, asker=None)
            other.join(10)
        self.assertEqual([False], overlapped, "the second did not ask while the first's write was open")
        self.assertEqual((1, accounts.THEIR_LAST_WAY_IN), (first.changed, answers["second"].refused))
        self.assertEqual([laptop], self.passkeys(tamsin))


class TheEventsSayWhatWasDone(TheAdminsDesk):
    def asked(self, query=""):
        status, said = self.get(self.desk, "/library/api/accounts/events" + query)
        self.assertEqual(200, status, said)
        return said["events"]

    def test_narrowed_to_a_person_a_kind_a_door_some_days_and_the_older_ones(self):
        self.signed_in("wren")
        self.end(self.wren, self.sessions(self.wren)[0])
        wrong = {"login": "wren", "password": "not the password at all"}
        self.assertEqual(400, self.post(self.public.test_client(), "/api/signin", wrong, POND)[0])
        everything = self.asked()
        self.assertEqual({"id", "at", "person_id", "kind", "address", "detail", "door"}, set(everything[0]))
        self.assertEqual(sorted((e["id"] for e in everything), reverse=True), [e["id"] for e in everything])
        for query, holds in (("?person=%d" % self.wren, lambda e: e["person_id"] == self.wren),
                             ("?kind=signed%20in", lambda e: e["kind"] == "signed in"),
                             ("?door=public", lambda e: e["door"] == "public"),
                             ("?before=%d" % everything[2]["id"], lambda e: e["id"] < everything[2]["id"]),
                             ("?person=%d&kind=failed&door=public&days=7" % self.wren, lambda e: e == everything[0])):
            narrowed = [event for event in everything if holds(event)]
            self.assertTrue(0 < len(narrowed) < len(everything), query)
            self.assertEqual(narrowed, self.asked(query), query)
        said = self.get(self.desk, "/library/api/accounts/events?door=public")[1]
        self.assertEqual((min(e["at"] for e in everything if e["door"]), sorted({e["kind"] for e in everything}), False),
                         (said["doors_since"], said["kinds"], said["more"]), "of every event kept, whatever is asked")
        with mock.patch.object(accounts_routes, "EVENTS_SHOWN", 2):
            newest = self.get(self.desk, "/library/api/accounts/events")[1]
            older = self.get(self.desk, "/library/api/accounts/events?before=%d" % everything[-3]["id"])[1]
        self.assertEqual((everything[:2], True), (newest["events"], newest["more"]))
        self.assertEqual((everything[-2:], False), (older["events"], older["more"]), "the oldest two: none is left")
        self.assertEqual(everything, self.asked("?person=&kind=&door=&days=&before="), "nothing chosen is everything")
        for query in ("?door=PUBLIC", "?door=publi_", "?door=%25", "?kind=signed", "?door=public'%20OR%20'1'='1"):
            self.assertEqual([], self.asked(query), "matched exactly: " + query)
        [ended] = [e for e in everything if e["kind"] == "signed out"]
        self.assertTrue(ended["detail"].endswith(", by person %d" % self.admin), ended)
        later = accounts._now() + datetime.timedelta(days=8)
        with mock.patch.object(accounts, "_now", lambda: later):
            self.desk = self.signed_in("warden")
            self.assertEqual(["confirmed", "signed in"], [e["kind"] for e in self.asked("?days=7")],
                             "the warden's sign-in and confirm alone")
            self.assertEqual(len(everything) + 2, len(self.asked("?days=" + "9" * 18)), "a year at most is held")
        for query in ("?person=wren", "?days=-1", "?before=1.5", "?before=%d" % 2 ** 63):
            self.assertEqual(400, self.get(self.desk, "/library/api/accounts/events" + query)[0], query)


class WhoMayAsk(TheAdminsDesk):
    #: The writes this file is about: each refused, whoever asks but an admin, with nothing written.
    WRITES = {END: {"id": 1, "created_at": "2026-01-01T00:00:00Z"}, REMOVE: {"id": 1}}
    READS = (SESSIONS + "?person=1",)

    def test_the_admin_and_this_pc_alone_and_no_other_sites_page(self):
        phone = Phone(origin=POND)
        self.assertEqual(200, self.take(self.link()[1], phone)[0])
        capped = self.passkey_sign_in(phone, self.public, POND)
        wren = self.signed_in("wren")
        before = self.rows()
        for who, client, base, code in (("a viewer", wren, REMOTE, 403), ("the public door's admin", capped, POND, 403),
                                        ("a stranger", self.private.test_client(), REMOTE, 401)):
            for route in self.READS:
                self.assertEqual(code, self.get(client, route, base)[0], (who, route))
            for route, body in self.WRITES.items():
                self.assertEqual(code, self.post(client, route, dict(body, person_id=self.wren), base)[0], (who, route))
        for route, body in self.WRITES.items():
            reply = self.desk.post(route, base_url=REMOTE, json=dict(body, person_id=self.wren))
            self.assertEqual(403, reply.status_code, "another site's page cannot send X-TagPup: " + route)
        self.assertEqual(before[0], self.rows()[0])
        self.assertEqual(before[2], self.rows()[2])
        self.assertEqual(before[5], self.rows()[5], "no event")
        [session] = self.sessions(self.wren)
        pc = self.this_pc()
        listed = pc.get(SESSIONS.replace("/library", "") + "?person=%d" % self.wren, base_url="http://localhost")
        self.assertEqual([session], listed.get_json()["sessions"])
        ended = pc.post(END.replace("/library", ""), base_url="http://localhost", json={
            "person_id": self.wren, "id": session["id"], "created_at": session["created_at"]})
        self.assertEqual((200, 1), (ended.status_code, ended.get_json()["changed"]), ended.get_json())

    def test_what_names_nothing_is_refused_with_a_sentence(self):
        for query in ("", "?person=", "?person=wren", "?person=-1", "?person=%d" % 2 ** 63, "?person=" + "9" * 5000):
            status, said = self.get(self.desk, SESSIONS + query)
            self.assertEqual((400, False), (status, said["success"]), query[:40])
        good = {"person_id": self.wren, "id": 1, "created_at": "2026-01-01T00:00:00Z"}
        for wrong in ({"person_id": None}, {"id": True}, {"id": "1"}, {"id": 2 ** 63}, {"created_at": None},
                      {"person_id": 999}):
            status, said = self.post(self.desk, END, {**good, **wrong})
            self.assertEqual((400, False), (status, said["success"]), wrong)
        for wrong in ({}, {"id": None}, {"id": True}, {"id": 2 ** 63}, {"id": 1, "person_id": 999}):
            status, said = self.post(self.desk, REMOVE, {"person_id": self.wren, **wrong})
            self.assertEqual((400, False), (status, said["success"]), wrong)

    def test_an_accounts_file_that_cannot_be_read_is_503_never_no_sessions(self):
        pc = self.this_pc()
        with open(self.accounts, "wb") as handle:
            handle.write(b"this is not a database, only words" * 100)
        for route in self.READS:
            reply = pc.get(route.replace("/library", ""), base_url="http://localhost")
            self.assertEqual((503, False), (reply.status_code, reply.get_json()["success"]), route)


if __name__ == "__main__":
    unittest.main()
