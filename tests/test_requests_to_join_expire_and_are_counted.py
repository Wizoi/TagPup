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
from test_signing_in_with_google import REMOTE, GoogleDoor  # noqa: E402

from tagpup.services import accounts  # noqa: E402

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
        self.assertEqual(["1 removed, 7 days after they asked or were turned away"], self.expired_events())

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

    def test_an_expired_request_holds_its_email_for_no_one(self):
        """The admin adds the relative by the email their old request held, and an invite accepted with that Google
        account binds it: neither is told the email is someone's."""
        self.said(self.asks(self.ROWAN, "41"), "waiting")
        self.at(days=8)
        added = accounts.add_person(self.accounts, "rowan", "Rowan Pike", email=self.ROWAN, grants={"library.db": "viewer"})
        self.assertTrue(added.ok, added.refused)
        self.assertEqual([("rowan", None)], [(p["login"], p["asked"]) for p in self.listed(self.ROWAN)])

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


if __name__ == "__main__":
    unittest.main()
