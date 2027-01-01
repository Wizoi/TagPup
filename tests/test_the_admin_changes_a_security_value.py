"""The admin changes a security value within its bounds (Integration, I134; docs/plans/security-page.md, SP4a).

At this PC its own browser changes a session's or an invite's length through POST /api/activity/security/set, and the
next request reads it: the reply, a new session's end and the cookie of one that stays signed in. At the private
address the admin is asked to confirm first, then the change is taken; the public address's capped admin, a proxy on
this PC and another address are refused, and every value's max + 1 and min - 1. A hand-edited file is ignored entry by
entry, a file turned unreadable keeps the values last read and tells the phone once, a lowered length ends an open
session at its next request and shortens an outstanding invite, one nobody uses again is no longer listed or counted
as signed in, what a lowered length ended stays ended when it is raised again, an invite a hand edit shortened is not
taken by a passkey ceremony begun before, a phone link keeps its end, a change while another request holds the file
open waits it out, a file held for long is waited on once, and a change after the alerts' budget is spent still tells the phone. Each test in a home of its
own, through Flask's test client. Fictional names only.
"""
import datetime
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tagpup import config as tagpup_config  # noqa: E402
from tagpup.core import durations  # noqa: E402
from tagpup.services import accounts, alerts, https_json, security_settings  # noqa: E402
from tagpup.store import accounts as accounts_store  # noqa: E402
from tagpup.web import auth  # noqa: E402
from test_signing_in_with_a_passkey import Phone, admin_by_passkey  # noqa: E402
from test_the_admin_reads_every_security_value import HOST, PASSWORD, REMOTE, SECURITY, SIGNED  # noqa: E402
from test_the_admin_reads_every_security_value import AHomeWithThreeDoors, values_of  # noqa: E402
from test_the_owners_phone_is_told_in_one_plain_sentence import SERVER, TOPIC, Clock, Ntfy  # noqa: E402

SET = "/api/activity/security/set"
START = datetime.datetime.now(datetime.timezone.utc)
HOUR, DAY = 3600, 86400


def at(seconds):
    """The accounts' clock `seconds` after the test began."""
    return mock.patch.object(accounts, "_now", lambda: START + datetime.timedelta(seconds=seconds))


class AHome(AHomeWithThreeDoors):
    def here(self, key, value, **headers):
        return self.local.test_client().post(SET, json={"key": key, "value": value}, headers=headers)

    def now(self):
        return values_of(self.local.test_client().get(SECURITY).get_json())

    def events(self):
        return [detail for _at, _who, kind, _address, detail, *_ in accounts.events(self.accounts)
                if kind == accounts.SECURITY_VALUE_CHANGED]

    def write_file(self, entries):
        with open(security_settings.beside(self.accounts), "w", encoding="utf-8") as handle:
            handle.write(entries if isinstance(entries, str) else json.dumps(entries))


class TheAdminChangesAValue(AHome):
    def test_at_this_pc_the_next_request_reads_it_a_new_session_and_the_cookie_of_one_kept(self):
        changed = self.here("short_session", 2 * HOUR)
        self.assertEqual(200, changed.status_code, changed.get_data(as_text=True))
        said = changed.get_json()
        self.assertEqual((1, False), (said["changed"], said["told"]), "phone alerts are not set: the phone was not told")
        values = values_of(said)
        self.assertEqual((2 * HOUR, "2 hours", "security file", security_settings.SHORT_SESSION.total_seconds()),
                         tuple(values["short_session"][key] for key in ("value", "said", "set_in", "default")))
        self.assertEqual(values, self.now(), "the next request reads what was written")
        self.assertEqual(["short_session, 43200 to 7200 seconds, by this PC"], self.events())
        self.assertEqual(0, self.here("short_session", 2 * HOUR).get_json()["changed"], "the same again changes nothing")
        self.assertEqual(1, len(self.events()), "and writes no event")

        with at(0):
            self.signed_in(self.private, "warden")
        opened = accounts.sessions_of(self.accounts, accounts.person_by_identity(self.accounts, None, "warden").id)
        self.assertEqual(accounts._text(START + datetime.timedelta(hours=2)), opened[0]["expires_at"],
                         "a session opened now ends by the new length")

        self.assertEqual(200, self.here("long_session", 10).status_code)
        kept = self.private.test_client()
        signed = kept.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                           json={"login": "tamsin", "password": PASSWORD, "keep": True})
        self.assertIn("Max-Age=%d" % (10 * DAY), signed.headers["Set-Cookie"], "the cookie reads the length now")

    def test_at_the_private_address_the_admin_confirms_first_then_it_is_taken(self):
        with at(0):
            admin = self.signed_in(self.private, "warden")
        with at(20 * 60):
            asked = admin.post(SET, base_url=REMOTE, headers=SIGNED, json={"key": "invite_lifetime", "value": 3})
            self.assertEqual((409, accounts.CONFIRM_TO_CHANGE, ["password"]),
                             (asked.status_code, asked.get_json()["error"], asked.get_json()["ways"]))
            self.assertEqual(7, self.now()["invite_lifetime"]["value"], "nothing changed before the confirm")
            self.assertEqual(200, admin.post("/api/account/confirm", base_url=REMOTE, headers=SIGNED,
                                             json={"password": PASSWORD}).status_code)
            taken = admin.post(SET, base_url=REMOTE, headers=SIGNED, json={"key": "invite_lifetime", "value": 3})
        self.assertEqual(200, taken.status_code, taken.get_data(as_text=True))
        said = taken.get_json()
        self.assertEqual((1, True, "security-settings.json"), (said["changed"], said["may_edit"], said["file"]),
                         "a remote admin is told the file's name, never its path")
        admin_id = accounts.person_by_identity(self.accounts, None, "warden").id
        self.assertEqual(["invite_lifetime, 604800 to 259200 seconds, by person %d" % admin_id], self.events())


class OutOfBoundsOrAtAnotherDoor(AHome):
    def test_each_values_max_plus_one_and_min_minus_one_and_what_is_no_number_are_refused(self):
        for key, editable in ((key, value["editable"]) for key, value in self.now().items() if value["editable"]):
            for wrong in (editable["max"] + 1, editable["min"] - 1):
                with self.subTest(key=key, value=wrong):
                    refused = self.here(key, wrong)
                    self.assertEqual(400, refused.status_code)
                    self.assertIn("in whole" if editable["among"] is None else " or ", refused.get_json()["error"])
        self.assertEqual(12, len([value for value in self.now().values() if value["editable"]]), "SP4a's four, SP4b's eight")
        for key, wrong in (("short_session", True), ("short_session", 7200.0), ("short_session", "7200"),
                           ("min_password", 20), ("short_session", 10 ** 30), ("short_session", None)):
            with self.subTest(key=key, value=wrong):
                self.assertEqual(400, self.here(key, wrong).status_code)
        refused = self.here("most_session", 7)
        self.assertEqual("That is shorter than a session that stays signed in, set to 30 days: change that first.",
                         refused.get_json()["error"], "a rule across values is asked in the write")
        self.assertEqual([], self.events())
        self.assertFalse(os.path.exists(security_settings.beside(self.accounts)), "nothing was written")

    def test_the_public_addresss_capped_admin_a_proxy_on_this_pc_and_another_address_change_nothing(self):
        capped = admin_by_passkey(self.signed_in(self.private, "warden"), self.public.test_client(), REMOTE)
        body = {"key": "short_session", "value": HOUR}
        self.assertEqual(404, capped.post(SET, base_url=REMOTE, headers=SIGNED, json=body).status_code,
                         "not served at the public address")
        carried = self.private.test_client()
        carried.set_cookie(auth.COOKIE, capped.get_cookie(auth.COOKIE, domain=HOST).value, domain=HOST)
        self.assertEqual(403, carried.post(SET, base_url=REMOTE, headers=SIGNED, json=body).status_code,
                         "the capped session carried to the private address is capped there too")
        viewer = self.signed_in(self.private, "tamsin")
        self.assertEqual(403, viewer.post(SET, base_url=REMOTE, headers=SIGNED, json=body).status_code)
        proxied = self.here("short_session", HOUR, **{"X-Forwarded-For": "203.0.113.9"})
        self.assertEqual(403, proxied.status_code, "a proxy on this PC reaches the local door from its address")
        elsewhere = self.local.test_client().post(SET, json=body, environ_base={"REMOTE_ADDR": "192.168.1.20"})
        self.assertEqual(403, elsewhere.status_code)
        self.assertFalse(self.local.test_client().get(SECURITY, headers={"X-Forwarded-For": "203.0.113.9"})
                         .get_json()["may_edit"], "a request that may not change one is told so")
        self.assertEqual([], self.events())
        self.assertEqual(security_settings.SHORT_SESSION.total_seconds(), self.now()["short_session"]["value"])


class AHandEditedFile(AHome):
    def test_each_entry_out_of_bounds_of_the_wrong_type_or_unknown_is_ignored_and_a_broken_order_resets_both(self):
        self.write_file({"version": 1, "short_session": True, "long_session": 3600.5, "most_session": "x",
                         "invite_lifetime": 99 * DAY, "the_moon": 5, "link_default_days": 10 ** 15})
        said = self.local.test_client().get(SECURITY).get_json()
        self.assertEqual({"short_session": security_settings.NOT_WHOLE, "long_session": security_settings.NOT_WHOLE,
                          "most_session": security_settings.NOT_WHOLE, "the_moon": security_settings.UNKNOWN,
                          "link_default_days": "A public link's lifetime unless another is chosen is 1 day, 7 days or "
                                               "30 days"},
                         {entry["key"]: entry["why"] for entry in said["ignored"] if entry["key"] != "invite_lifetime"},
                         "a number too large for a length, among a few, is ignored too, never an error of every read")
        self.assertIn("in whole days", {entry["key"]: entry["why"] for entry in said["ignored"]}["invite_lifetime"])
        for value in values_of(said).values():
            self.assertEqual((value["default"], "code"), (value["value"], value["set_in"]), "every default holds")

        self.write_file({"version": 1, "short_session": 3 * HOUR, "long_session": 20 * DAY, "most_session": 10 * DAY,
                         "invite_lifetime": 3 * DAY})
        said = self.local.test_client().get(SECURITY).get_json()
        values = values_of(said)
        self.assertEqual((3, "security file"), (values["invite_lifetime"]["value"], values["invite_lifetime"]["set_in"]))
        self.assertEqual((12 * HOUR, 30, 90, "code"), (values["short_session"]["value"], values["long_session"]["value"],
                                                        values["most_session"]["value"], values["most_session"]["set_in"]),
                         "a long session past the most: every value of that rule back to its default")
        self.assertEqual({"short_session", "long_session", "most_session"},
                         {entry["key"] for entry in said["ignored"] if entry["why"].startswith("back to its default")})
        self.assertEqual(200, self.here("long_session", 20).status_code)
        with open(security_settings.beside(self.accounts), encoding="utf-8") as handle:
            self.assertEqual({"version": 1, "long_session": 20 * DAY, "invite_lifetime": 3 * DAY}, json.load(handle),
                             "the write keeps what the file set well and drops what it ignored")

    def test_a_file_turned_unreadable_keeps_the_values_last_read_and_tells_the_phone_once(self):
        self.write_file({"version": 1, "short_session": 2 * HOUR})
        self.assertEqual(2 * HOUR, self.now()["short_session"]["value"])
        told = []
        with mock.patch.object(alerts, "tell", lambda kind, n=None: told.append(kind)):
            self.write_file("{ half a file")
            first = self.local.test_client().get(SECURITY).get_json()
            again = self.local.test_client().get(SECURITY).get_json()
            with at(0):
                self.signed_in(self.private, "warden")
        self.assertEqual([alerts.SECURITY_FILE_UNREADABLE], told, "told once as it turned so")
        self.assertEqual((2 * HOUR, 2 * HOUR), (values_of(first)["short_session"]["value"],
                                                values_of(again)["short_session"]["value"]))
        self.assertIn("is not one", first["unreadable"], "the page is told why")
        warden = accounts.person_by_identity(self.accounts, None, "warden").id
        self.assertEqual(accounts._text(START + datetime.timedelta(hours=2)),
                         accounts.sessions_of(self.accounts, warden)[0]["expires_at"], "a sign-in is never refused")
        self.assertEqual(503, self.here("short_session", HOUR).status_code, "a hand edit is never written over")
        self.write_file({"version": 1})
        self.assertIsNone(self.local.test_client().get(SECURITY).get_json()["unreadable"])


class ALoweredLengthReachesWhatIsOpen(AHome):
    def test_an_open_session_ends_at_its_next_request_an_invite_is_shortened_and_a_phone_link_keeps_its_end(self):
        with at(0):
            admin = self.signed_in(self.private, "warden")
            self.assertEqual(200, admin.post("/api/account/confirm", base_url=REMOTE, headers=SIGNED,
                                             json={"password": PASSWORD}).status_code)
            made = [accounts.add_person(self.accounts, login, name, grants={"library.db": accounts.VIEWER})
                    .details["person_id"] for login, name in (("corin", "Corin Ashby"), ("maren", "Maren Tull"))]
            invites = [accounts.invite(self.accounts, person).details["token"] for person in made]
            phone = accounts.make_phone_link(self.accounts, accounts.session(self.accounts, admin.get_cookie(
                auth.COOKIE, domain=HOST).value))
            self.assertTrue(phone.ok, phone.message())
        link_end = self.phone_link_end()
        with at(2 * HOUR):
            self.assertEqual(200, admin.get(SECURITY, base_url=REMOTE, headers=SIGNED).status_code)
            self.assertEqual(200, self.here("short_session", HOUR).status_code)
            self.assertEqual(200, self.here("invite_lifetime", 2).status_code)
            self.assertEqual(200, admin.get(SECURITY, base_url=REMOTE, headers=SIGNED).status_code,
                             "seen a minute ago, inside the new hour")
        with at(2 * HOUR + 2 * 60 + HOUR):
            self.assertEqual(401, admin.get(SECURITY, base_url=REMOTE, headers=SIGNED).status_code,
                             "its last sight + the new hour is past: ended at this request")
        with at(DAY):
            self.assertTrue(accounts.accept_invite(self.accounts, invites[0], PASSWORD, "test").ok, "inside two days")
        with at(3 * DAY):
            late = accounts.accept_invite(self.accounts, invites[1], PASSWORD, "test")
            self.assertFalse(late.ok, "made three days ago: past today's two days, though its stored end is seven")
        self.assertEqual(link_end, self.phone_link_end(), "a phone link keeps the end it was made with")

    def test_a_session_a_lowered_length_ended_is_no_longer_listed_nor_counted_though_nobody_used_it_again(self):
        with at(0):
            admin = self.signed_in(self.private, "warden")
            person_id = accounts.session(self.accounts, admin.get_cookie(auth.COOKIE, domain=HOST).value).id
        with at(HOUR + 60):
            self.assertEqual(1, len(accounts.sessions_of(self.accounts, person_id)), "inside the twelve hours")
            counted = sum(accounts.signed_in_by_door(self.accounts).values())
            self.assertEqual(200, self.here("short_session", HOUR).status_code)
            self.assertEqual([], accounts.sessions_of(self.accounts, person_id),
                             "its last sight + the new hour is past, though its stored end is hours away")
            self.assertEqual(counted - 1, sum(accounts.signed_in_by_door(self.accounts).values()))

    def test_what_a_lowered_length_ended_stays_ended_when_the_value_is_raised_again(self):
        with at(0):
            admin = self.signed_in(self.private, "warden")
            person_id = accounts.session(self.accounts, admin.get_cookie(auth.COOKIE, domain=HOST).value).id
            made = accounts.add_person(self.accounts, "corin", "Corin Ashby", grants={"library.db": accounts.VIEWER})
            invite = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        with at(2 * HOUR):
            self.assertEqual(200, self.here("short_session", HOUR).status_code)
            self.assertEqual(200, self.here("short_session", 12 * HOUR).status_code, "Back to default")
            self.assertEqual([], accounts.sessions_of(self.accounts, person_id), "ended by the hour, not brought back")
            self.assertEqual(401, admin.get(SECURITY, base_url=REMOTE, headers=SIGNED).status_code)
        with at(2 * DAY):
            self.assertEqual(200, self.here("invite_lifetime", 1).status_code)
            self.assertEqual(200, self.here("invite_lifetime", 7).status_code, "Back to default")
            self.assertFalse(accounts.accept_invite(self.accounts, invite, PASSWORD, "test").ok,
                             "made two days ago, ended by the one day, not brought back by the seven")

    def test_an_invite_a_hand_edit_shortened_is_not_taken_by_a_passkey_ceremony_begun_before(self):
        with at(0):
            made = accounts.add_person(self.accounts, "corin", "Corin Ashby", grants={"library.db": accounts.VIEWER})
            invite = accounts.invite(self.accounts, made.details["person_id"]).details["token"]
        welcome = self.private.test_client()
        with at(3 * DAY - 60):
            began = welcome.post("/api/welcome/passkey/options", base_url=REMOTE, headers=SIGNED,
                                 json={"token": invite}).get_json()
        self.write_file({"invite_lifetime": 3 * DAY, "version": security_settings.VERSION})
        with at(3 * DAY + 60):
            said = welcome.post("/api/welcome/passkey", base_url=REMOTE, headers=SIGNED, json={
                "token": invite, "ceremony": began["ceremony"], "credential": Phone(REMOTE).create(began["options"]),
                "name": "iPhone"})
        self.assertEqual(accounts.INVITE_GONE, said.get_json().get("error"),
                         "past today's three days at the write that spends it, though its ceremony began inside them")

    def phone_link_end(self):
        return accounts_store.read(self.accounts, lambda cur: cur.execute(
            "SELECT expires_at FROM invites WHERE purpose = ?", (accounts_store.PHONE_LINK,)).fetchone()[0])


class AnotherRequestHoldsTheFileOpen(AHome):
    def test_a_change_waits_out_a_reader_and_a_reader_the_rename_and_neither_is_trouble(self):
        replace, tries = os.replace, []

        def held_twice(source, target):   # Windows refuses the rename while a reader has the file open
            tries.append(target)
            if len(tries) <= 2:
                raise PermissionError(13, "The process cannot access the file")
            return replace(source, target)
        with mock.patch.object(security_settings.os, "replace", held_twice):
            changed = self.here("short_session", 2 * HOUR)
        self.assertEqual(200, changed.status_code, changed.get_data(as_text=True))
        self.assertEqual((3, 2 * HOUR), (len(tries), self.now()["short_session"]["value"]))
        self.write_file({"short_session": HOUR, "version": security_settings.VERSION})   # not read since
        told, entries = [], security_settings._entries
        opened = []

        def refused_once(file):   # and a reader's open while the rename is under way
            opened.append(file)
            if len(opened) == 1:
                raise PermissionError(13, "The process cannot access the file")
            return entries(file)
        self.addCleanup(security_settings.when_unreadable, security_settings._tell[0])
        security_settings.when_unreadable(lambda: told.append(1))
        with mock.patch.object(security_settings, "_entries", refused_once):
            held = security_settings.read(self.accounts)
        self.assertEqual((HOUR, None, []), (held.values["short_session"].total_seconds(), held.trouble, told),
                         "read again, the value written, no trouble told")


    def test_a_file_held_for_long_is_waited_on_once_then_looked_at_without_waiting_until_it_is_let_go(self):
        self.write_file({"short_session": 2 * HOUR, "version": security_settings.VERSION})
        entries, opened = security_settings._entries, []

        def held(file):   # another program holds it without read sharing, or its permissions deny a read
            opened.append(file)
            raise PermissionError(13, "The process cannot access the file")
        with mock.patch.object(security_settings, "HELD_WAIT", 0.05), \
                mock.patch.object(security_settings, "_entries", held):
            security_settings.read(self.accounts)
            waited = len(opened)
            again = security_settings.read(self.accounts)
        self.assertGreater(waited, 1, "a reader waits the first time")
        self.assertEqual(waited + 1, len(opened), "then each read looks once and does not wait")
        self.assertIn("cannot be read", again.trouble)
        self.assertIs(entries, security_settings._entries)
        let_go = security_settings.read(self.accounts)   # the same stamp: read now that it is let go
        self.assertEqual((2 * HOUR, None), (let_go.values["short_session"].total_seconds(), let_go.trouble))


class AChangeIsToldWhateverWasSentBefore(AHome):
    def test_changes_past_the_hours_budget_each_tell_the_phone_in_a_sentence_naming_no_value(self):
        ntfy = Ntfy()
        self.enterContext(mock.patch.object(https_json, "ask", ntfy.ask))
        self.addCleanup(ntfy.held.set)
        self.assertEqual(1, alerts.save(tagpup_config.data_dir(), SERVER, TOPIC).changed)
        sender = alerts.Sender(tagpup_config.data_dir, clock=Clock())
        sender.start()
        self.addCleanup(sender.stop)
        times = security_settings.PER_HOUR + 2
        told = [self.here("short_session", (2 + turn % 2) * HOUR).get_json()["told"] for turn in range(times)]
        self.assertEqual([True] * times, told)
        said = ntfy.messages(times)
        self.assertEqual([alerts.sentence(alerts.SECURITY_CHANGED)] * times, said)
        for sentence in said:
            self.assertNotIn(durations.said(datetime.timedelta(hours=2)), sentence)
            self.assertNotIn("session", sentence)


if __name__ == "__main__":
    unittest.main()
