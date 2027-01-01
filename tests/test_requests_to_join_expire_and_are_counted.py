"""Requests to join expire and are counted (Data, D26; docs/plans/door-hardening.md, DH3; owner, 2026-12-30, Q-H4,
Q-H6): twenty throwaway Google accounts ask to join; a relative's invite still works; a week later the relative can ask;
a turned-away account cannot ask again within the week.

A request is kept seven days from when it was asked, or from when it was turned away, then deleted by the next write
that asks who holds an email; Admin, People and Needs attention pass over it meanwhile. At most two requests an address
a day and ten an hour from everyone are taken, counted from the accounts file's own events, so two servers count alike;
past them, and while twenty wait, a request is told one sentence that asks for an invite. The server's requests through
Flask's test client, the clock moved by the service's own `_now`; fictional names.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_signing_in_with_google import PASSWORD, GoogleDoor  # noqa: E402

from tagpup.core import durations  # noqa: E402
from tagpup.services import accounts, alerts  # noqa: E402
from tagpup.web import security  # noqa: E402

#: What the expired requests' event says, in the words of how long a request is kept (ASKING_KEPT).
EXPIRED = "%%d removed, %s after they asked or were turned away" % durations.said(accounts.ASKING_KEPT)

HERE = "http://localhost"


class RequestsToJoin(GoogleDoor):
    ROWAN = "rowan.pike@example.org"

    def setUp(self):
        super().setUp()
        self.start_at = accounts._now()
        self.clock = [self.start_at]
        self.enterContext(mock.patch.object(accounts, "_now", lambda: self.clock[0]))

    def at(self, **later):
        """The clock moved to the test's start plus `later` (days, hours, minutes)."""
        self.clock[0] = self.start_at + datetime.timedelta(**later)

    def asks(self, email, sub, address="198.51.100.7"):
        """Continue with Google by the account `email` (Google's `sub`) from `address`, as the proxy reports it: the
        callback's reply."""
        browser = self.app().test_client()
        browser.environ_base["HTTP_X_FORWARDED_FOR"] = address
        return self.with_google(browser, email=email, sub=sub)

    def listed(self, email):
        return [person for person in accounts.people(self.accounts) if person["email"] == email]

    def expired_events(self):
        return [detail for _at, _who, kind, _a, detail, *_ in accounts.events(self.accounts)
                if kind == accounts.REQUESTS_EXPIRED]


class ARequestIsKeptAWeek(RequestsToJoin):
    def test_a_request_unanswered_for_a_week_is_gone_and_the_same_account_asks_afresh(self):
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        [first] = self.listed(self.ROWAN)
        self.at(days=6, hours=23)
        self.assertEqual(1, len(self.listed(self.ROWAN)))
        self.at(days=7, minutes=1)
        self.assertEqual(([], 0), (self.listed(self.ROWAN), accounts.asking(self.accounts)),
                         "Admin, People and Needs attention pass over it before anything is written")
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        [again] = self.listed(self.ROWAN)
        self.assertNotEqual(first["id"], again["id"], "a fresh request")
        self.assertEqual([EXPIRED % 1], self.expired_events())

    def test_a_turned_away_request_is_kept_a_week_from_its_turning_away(self):
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        [person] = self.listed(self.ROWAN)
        self.at(days=5)
        self.assertEqual(200, self.this_pc().post("/api/accounts/disable", base_url=HERE,
                                                  json={"person_id": person["id"]}).status_code)
        self.at(days=11)
        self.said(self.asks(self.ROWAN, "41"), "turned-away")
        self.assertEqual(1, len(self.listed(self.ROWAN)), "still listed, turned away")
        self.at(days=12, minutes=1)
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        [again] = self.listed(self.ROWAN)
        self.assertEqual((None, True), (again["disabled"], again["id"] != person["id"]))

    def test_let_in_from_a_page_read_before_the_request_expired_lets_no_one_in(self):
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        [person] = self.listed(self.ROWAN)
        self.at(days=8)
        let = self.this_pc().post("/api/accounts/let-in", base_url=HERE,
                                  json={"person_id": person["id"], "grants": {"library.db": "viewer"}})
        self.assertEqual((200, 0), (let.status_code, let.get_json()["changed"]))
        self.assertEqual([], self.listed(self.ROWAN))
        self.assertEqual(1, len(self.expired_events()), "deleted in Let in's own write")

    def test_no_other_press_from_that_page_lets_in_or_brings_back_an_expired_request(self):
        presses = [("grant", {"library": "library.db", "role": "viewer"}), ("disable", {}),
                   ("may-share", {"may_share": True}), ("admin", {"admin": True}), ("enable", {}), ("invite", {}),
                   ("sign-out-everywhere", {}), ("email", {"email": "someone@example.org"})]
        here = self.this_pc()
        for n, (route, body) in enumerate(presses):
            with self.subTest(route=route):
                email, address = "caller%d@example.net" % n, "203.0.113.%d" % n
                self.at(days=9 * n)
                self.said(self.asks(email, str(n), address=address), "waiting")
                [person] = self.listed(email)
                self.at(days=9 * n + 8)
                pressed = here.post("/api/accounts/" + route, base_url=HERE, json=dict(body, person_id=person["id"]))
                self.assertEqual((400, "There is no such person."),
                                 (pressed.status_code, pressed.get_json().get("error")))
                self.assertEqual([], self.listed(email))
                self.said(self.asks(email, str(n), address=address), "waiting")

    def test_an_expired_request_holds_its_email_for_no_one(self):
        """The admin adds the relative by the email their old request held, and an invite accepted with that Google
        account binds it: neither is told the email is someone's."""
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        self.at(days=8)
        added = accounts.add_person(self.accounts, "rowan", "Rowan Pike", email=self.ROWAN, grants={"library.db": "viewer"})
        self.assertTrue(added.ok, added.refused)
        self.assertEqual([("rowan", None)], [(p["login"], p["asked"]) for p in self.listed(self.ROWAN)])

    def test_the_admin_and_a_person_themselves_set_an_email_an_expired_request_held(self):
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        self.said(self.asks("juniper.oakes@example.org", "42"), "waiting")
        self.at(days=8)
        self.assertEqual(1, accounts.set_email(self.accounts, self.relative, self.ROWAN).changed, "the admin's")
        token = accounts.sign_in(self.accounts, "warden", PASSWORD, security.LOCAL_DOOR).details["token"]
        changed = accounts.change_your_details(self.accounts, token, "Ada Warden", "juniper.oakes@example.org",
                                               security.LOCAL_DOOR, password=PASSWORD)
        self.assertEqual(1, changed.changed, changed.refused)

    def test_an_invite_accepted_with_google_by_an_email_an_expired_request_held(self):
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        self.at(days=8)
        made = accounts.add_person(self.accounts, "rpike", "Rowan Pike", grants={"library.db": "viewer"}).details["person_id"]
        token = accounts.invite(self.accounts, made).details["token"]
        browser = self.app().test_client()
        _target, asked = self.start(browser, invite=token)
        reply = self.back(browser, asked, self.google.grant(asked, self.ROWAN, sub="41"))
        self.assertEqual(302, reply.status_code)
        self.assertEqual("rpike", self.me(browser).get_json()["login"])


class TheAdminTurnsAwayEveryoneWaiting(RequestsToJoin):
    def test_those_listed_are_turned_away_and_a_second_press_changes_nothing(self):
        for n in range(3):
            self.at(hours=n)
            self.said(self.asks("caller%d@example.net" % n, str(n), address="203.0.113.%d" % n), "waiting")
        listed = [person["asked"] for person in accounts.people(self.accounts) if person["asked"]]
        self.at(hours=3)
        self.said(self.asks(self.ROWAN, "41"), "waiting")   # after the page was read
        here = self.this_pc()
        for through in (None, "yesterday", 7):
            with self.subTest(through=through):
                refused = here.post("/api/accounts/turn-away-waiting", base_url=HERE, json={"through": through})
                self.assertEqual((400, accounts.TURN_AWAY_WHICH), (refused.status_code, refused.get_json()["error"]))
        body = {"through": max(listed)}
        turned = here.post("/api/accounts/turn-away-waiting", base_url=HERE, json=body)
        self.assertEqual((200, 3), (turned.status_code, turned.get_json()["changed"]))
        self.assertEqual(0, here.post("/api/accounts/turn-away-waiting", base_url=HERE, json=body).get_json()["changed"])
        self.assertEqual([self.ROWAN], [p["email"] for p in accounts.people(self.accounts) if p["asked"] and not p["disabled"]])
        self.said(self.asks("caller1@example.net", "1", address="203.0.113.1"), "turned-away")
        self.assertEqual(3, len([1 for _at, _who, kind, _a, detail, *_ in accounts.events(self.accounts)
                                 if kind == "disabled" and detail.endswith("with every request waiting")]))


class TwentyThrowawayAccountsAsk(RequestsToJoin):
    """The scenario: a flood of requests is held by the counts, an invite is not, and the week's expiry lets the next
    relative ask."""
    JUNIPER = "juniper.oakes@example.org"

    def setUp(self):
        super().setUp()
        self.told = []
        self.enterContext(mock.patch.object(alerts, "tell", lambda kind, n=None: self.told.append((kind, n)) or True))

    def throwaway(self, n):
        return self.asks("caller%d@example.net" % n, "7%d" % n, address="203.0.113.%d" % n)

    def test_twenty_ask_a_relatives_invite_still_works_and_a_week_later_the_relative_asks(self):
        for n in range(10):
            self.said(self.throwaway(n), "waiting")
        self.said(self.throwaway(10), "full")   # ten an hour from everyone
        accounts.forget_limits()   # a restart: the counts are the file's, not the process's
        self.at(hours=1, minutes=1)
        for n in range(10, 20):
            self.said(self.throwaway(n), "waiting")
        self.at(hours=3)
        self.said(self.throwaway(20), "full")   # twenty wait
        self.assertEqual(accounts.NOT_TAKING_REQUESTS, self.sentence("full"))
        self.assertIn("ask the person who runs this site for an invite", self.sentence("full"))
        self.assertEqual(20, accounts.asking(self.accounts))
        self.assertEqual([(alerts.REQUEST_TO_JOIN, None)] + [(alerts.REQUEST_TO_JOIN, n) for n in range(2, 21)],
                         self.told, "each new request told, with how many wait")

        made = accounts.add_person(self.accounts, "rpike", "Rowan Pike", grants={"library.db": "viewer"}).details["person_id"]
        token = accounts.invite(self.accounts, made).details["token"]
        browser = self.app().test_client()
        browser.environ_base["HTTP_X_FORWARDED_FOR"] = "198.51.100.40"
        _target, asked = self.start(browser, invite=token)
        self.assertEqual(302, self.back(browser, asked, self.google.grant(asked, self.ROWAN, sub="40")).status_code)
        self.assertEqual("rpike", self.me(browser).get_json()["login"], "a full list never holds an invite")

        self.at(days=1)
        self.said(self.asks(self.JUNIPER, "50"), "full")
        [turned] = self.listed("caller3@example.net")
        self.assertEqual(200, self.this_pc().post("/api/accounts/disable", base_url=HERE,
                                                  json={"person_id": turned["id"]}).status_code)
        self.at(days=7, hours=2)
        self.said(self.throwaway(3), "turned-away")   # kept a week from its turning away
        self.said(self.asks(self.JUNIPER, "50"), "waiting")
        self.assertEqual([("caller3@example.net", True), (self.JUNIPER, False)],
                         [(p["email"], bool(p["disabled"])) for p in accounts.people(self.accounts) if p["asked"]])
        self.assertEqual([EXPIRED % 19], self.expired_events())

    def test_an_address_is_taken_twice_a_day(self):
        for n in range(2):
            self.said(self.asks("caller%d@example.net" % n, str(n)), "waiting")
        self.said(self.asks("caller2@example.net", "2"), "full")
        self.said(self.asks("caller2@example.net", "2", address="2001:db8:4:7::1"), "waiting")
        self.said(self.asks("caller3@example.net", "3", address="2001:db8:4:7::2"), "waiting")
        self.said(self.asks("caller4@example.net", "4", address="2001:db8:4:7:a::9"), "full")   # one /64
        self.at(days=1, minutes=1)
        self.said(self.asks("caller4@example.net", "4"), "waiting")


if __name__ == "__main__":
    unittest.main()
