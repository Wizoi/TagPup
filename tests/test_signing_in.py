"""Signing in (tagpup.services.accounts; docs/plans/logins-roles-and-public-access.md, "Accounts and sign-in").

What a person lives through: they sign in with their login in any case and are known by their session until they sign
out; a wrong password and a login nobody has answer the same sentence after the same work; five wrong guesses lock the
login for fifteen minutes and twenty from one address refuse it for an hour, two guesses at once on a login one short
of its lock being one guess; a viewer stays signed in thirty days, a contributor twelve hours unless they ask to stay
signed in, the session sliding on, its last sight written at most once a minute, and a clock that went back never
stretching it; a grant taken away is gone at the next look; a password hashed at older parameters still signs in and
is hashed again; an accounts file that is not there or cannot be read is never taken for "no accounts".

Each test runs in a home of its own, on a clock of its own, with scrypt made cheap by the service's test hook but
one, which hashes once at the real cost. Fictional names only.
"""
import datetime
import os
import sys
import threading
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402

PASSWORD = "harbour lights at dusk"
START = datetime.datetime(2026, 12, 11, 9, 0, tzinfo=datetime.timezone.utc)


class AccountsCase(unittest.TestCase):
    """A home of its own, its accounts file's path, a clock the test moves, cheap hashing and fresh limits."""

    def setUp(self):
        self.home = own_home.for_test(self)
        self.path = accounts.file_in(self.home.data)
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        self.now, self.tick = START, 1000.0
        self.enterContext(mock.patch.object(accounts, "_now", lambda: self.now))
        self.enterContext(mock.patch.object(accounts, "_tick", lambda: self.tick))

    def advance(self, **delta):
        step = datetime.timedelta(**delta)
        self.now += step
        self.tick += step.total_seconds()

    def admin(self):
        made = accounts.make_first_admin(self.path, "Ines.Calloway", "Ines Calloway", PASSWORD)
        self.assertTrue(made.ok, made.message())
        return made.details["person_id"]

    def person_with_password(self, login, grants, password=PASSWORD):
        added = accounts.add_person(self.path, login, login.replace(".", " "), grants=grants)
        self.assertTrue(added.ok, added.message())
        invited = accounts.invite(self.path, added.details["person_id"])
        accepted = accounts.accept_invite(self.path, invited.details["token"], password, "remote")
        self.assertTrue(accepted.ok, accepted.message())
        return added.details["person_id"]

    def sign_in(self, login, password=PASSWORD, **kw):
        return accounts.sign_in(self.path, login, password, kw.pop("door", "remote"), **kw)

    def kinds(self, person_id=None):
        return [kind for _at, _who, kind, _address, _detail, *_ in accounts.events(self.path, person_id)]

    def row(self, token):
        return store.read(self.path, lambda cur: store.session(cur, accounts._token_hash(token)))

    def hashes_counted(self):
        counted, real = [], accounts._scrypt

        def counting(*args):
            counted.append(1)
            return real(*args)
        self.enterContext(mock.patch.object(accounts, "_scrypt", counting))
        return counted


class SigningIn(AccountsCase):

    def test_a_person_signs_in_in_any_case_and_is_known_by_their_session_until_they_sign_out(self):
        admin = self.admin()
        signed = self.sign_in("INES.calloway", user_agent="a phone", address="192.0.2.10")
        self.assertTrue(signed.ok, signed.message())
        token = signed.details["token"]
        who = accounts.session(self.path, token)
        self.assertEqual((admin, "ines.calloway", "Ines Calloway", True), (who.id, who.login, who.display_name,
                                                                          who.is_admin))
        self.assertEqual(accounts.ADMIN, who.role_in("Harbour.db"))
        with open(self.path, "rb") as handle:
            self.assertNotIn(token.encode(), handle.read(), "only the token's SHA-256 is kept")
        self.assertEqual(1, accounts.sign_out(self.path, token).changed)
        self.assertIsNone(accounts.session(self.path, token))
        self.assertIsNone(accounts.session(self.path, "a token nobody was given"))
        self.assertEqual(["added", "signed in", "signed out"], self.kinds(admin))
        added = accounts.add_person(self.path, "ines.CALLOWAY", "Another Ines")
        self.assertEqual("That login or email is someone's already.", added.refused)

    def test_a_wrong_password_and_an_unknown_login_say_the_same_after_one_hash_each(self):
        self.admin()
        accounts._decoy()
        counted = self.hashes_counted()
        wrong = self.sign_in("ines.calloway", "not the password at all")
        nobody = self.sign_in("tobias.wren", "not the password at all")
        self.assertEqual((accounts.FAILED, accounts.FAILED), (wrong.refused, nobody.refused))
        self.assertEqual(2, len(counted))
        self.assertEqual(["wrong password", "unknown login"],
                         [detail for _at, _who, kind, _a, detail, *_ in accounts.events(self.path) if kind == "failed"])

    def test_five_failures_lock_the_login_for_fifteen_minutes_an_unknown_one_too(self):
        admin = self.admin()
        for _ in range(5):
            self.sign_in("ines.calloway", "a wrong guess, again")
        counted = self.hashes_counted()
        self.assertEqual(accounts.FAILED, self.sign_in("ines.calloway").refused, "locked: the right one too")
        self.assertEqual([], counted, "a locked login is refused before hashing")
        self.assertIn("locked", self.kinds(admin))
        self.advance(minutes=15, seconds=1)
        self.assertTrue(self.sign_in("ines.calloway").ok)
        for _ in range(5):
            self.sign_in("tobias.wren", "a wrong guess, again")
        before = len(counted)
        self.sign_in("tobias.wren", "a sixth guess")
        self.assertEqual(before, len(counted), "a login nobody has locks the same way")

    def test_twenty_failures_from_one_address_refuse_it_for_an_hour(self):
        self.admin()
        for n in range(20):
            self.sign_in("guess.%d" % n, "a wrong guess, again", address="198.51.100.7")
        self.assertEqual(accounts.FAILED, self.sign_in("ines.calloway", address="198.51.100.7").refused)
        self.assertTrue(self.sign_in("ines.calloway", address="198.51.100.8").ok, "another address is not refused")
        self.advance(minutes=59)
        self.assertFalse(self.sign_in("ines.calloway", address="198.51.100.7").ok)
        self.advance(minutes=2)
        self.assertTrue(self.sign_in("ines.calloway", address="198.51.100.7").ok)

    def test_a_locked_address_keeps_no_counter_and_writes_no_row_for_what_it_tries_next(self):
        self.admin()
        for n in range(20):
            self.sign_in("guess.%d" % n, "a wrong guess, again", address="198.51.100.7")
        counters = (len(accounts._failures), len(accounts._locked_until), len(accounts._in_flight))
        rows = len(accounts.events(self.path))
        for n in range(150):
            self.assertEqual(accounts.FAILED, self.sign_in("x" * 100000 + str(n), address="198.51.100.7").refused)
            self.assertEqual(accounts.FAILED, self.sign_in("other.%d" % n, address="198.51.100.7").refused)
        self.assertEqual(counters, (len(accounts._failures), len(accounts._locked_until), len(accounts._in_flight)))
        self.assertEqual(rows, len(accounts.events(self.path)), "the lock wrote its row once")
        self.assertEqual(1, self.kinds().count("locked"))

    def test_sign_ins_with_no_address_are_limited_as_one_address(self):
        self.admin()
        for n in range(20):
            self.sign_in("guess.%d" % n, "a wrong guess, again")
        self.assertEqual(accounts.FAILED, self.sign_in("ines.calloway").refused)
        self.advance(hours=1, seconds=1)
        self.assertTrue(self.sign_in("ines.calloway").ok)

    def test_a_password_holding_a_lone_surrogate_is_a_wrong_password_not_an_error(self):
        self.admin()
        self.assertEqual(accounts.FAILED, self.sign_in("ines.calloway", chr(0xD800) * 12).refused)

    def test_two_sign_ins_at_once_on_a_login_one_failure_short_of_its_lock_are_one_guess(self):
        self.admin()
        for _ in range(4):
            self.sign_in("ines.calloway", "a wrong guess, again")
        inside, release, real = threading.Event(), threading.Event(), accounts._scrypt
        counted = []

        def slow(*args):
            counted.append(1)
            inside.set()
            release.wait(10)
            return real(*args)
        answers = []
        with mock.patch.object(accounts, "_scrypt", slow):
            first = threading.Thread(target=lambda: answers.append(self.sign_in("ines.calloway", "a fifth guess")))
            first.start()
            self.assertTrue(inside.wait(10))
            second = self.sign_in("ines.calloway", "a sixth guess")
            release.set()
            first.join(10)
        self.assertEqual((accounts.FAILED, accounts.FAILED), (answers[0].refused, second.refused))
        self.assertEqual(1, len(counted), "the second was refused while the first was being checked")
        self.assertEqual(accounts.FAILED, self.sign_in("ines.calloway").refused, "the fifth failure locked it")

    def test_a_session_not_kept_ends_twelve_hours_unseen_a_viewer_s_too_and_one_kept_thirty_days(self):
        self.admin()
        self.person_with_password("maren.holt", {"Harbour.db": accounts.VIEWER})
        self.person_with_password("tobias.wren", {"Harbour.db": accounts.CONTRIBUTOR})
        viewer = self.sign_in("maren.holt").details["token"]
        contributor = self.sign_in("tobias.wren").details["token"]
        kept_viewer = self.sign_in("maren.holt", keep=True).details["token"]
        kept = self.sign_in("tobias.wren", keep=True).details["token"]
        self.advance(hours=11)
        self.assertIsNotNone(accounts.session(self.path, contributor), "sliding: seen at 11 hours")
        self.assertIsNotNone(accounts.session(self.path, viewer), "a viewer's slides as a contributor's")
        self.advance(hours=11)
        self.assertIsNotNone(accounts.session(self.path, contributor))
        self.assertIsNotNone(accounts.session(self.path, viewer))
        self.advance(hours=12, seconds=1)
        self.assertIsNone(accounts.session(self.path, contributor), "twelve hours unseen")
        self.assertIsNone(accounts.session(self.path, viewer), "a viewer's not kept too: no thirty days for it")
        self.assertIsNotNone(accounts.session(self.path, kept), "kept signed in")
        self.assertIsNotNone(accounts.session(self.path, kept_viewer))
        self.advance(days=30, seconds=1)
        self.assertIsNone(accounts.session(self.path, kept_viewer), "thirty days unseen, kept")

    def test_a_session_used_every_day_still_ends_ninety_days_after_its_sign_in(self):
        self.admin()
        self.person_with_password("maren.holt", {"Harbour.db": accounts.VIEWER})
        token = self.sign_in("maren.holt", keep=True).details["token"]
        for _ in range(89):
            self.advance(days=1)
            self.assertIsNotNone(accounts.session(self.path, token))
        self.advance(days=1)
        self.assertIsNone(accounts.session(self.path, token), "ninety days from its sign-in")

    def test_a_sessions_last_sight_is_written_at_most_once_a_minute(self):
        self.admin()
        token = self.sign_in("ines.calloway").details["token"]
        first = self.row(token)
        self.advance(seconds=30)
        accounts.session(self.path, token)
        self.assertEqual(first, self.row(token))
        self.advance(seconds=31)
        accounts.session(self.path, token)
        self.assertEqual("2026-12-11T09:01:01Z", self.row(token)[1])

    def test_a_clock_that_went_back_never_stretches_a_session_past_its_expiry(self):
        self.admin()
        token = self.sign_in("ines.calloway").details["token"]
        self.advance(hours=11)
        accounts.session(self.path, token)
        expires = self.row(token)[2]
        self.assertEqual("2026-12-12T08:00:00Z", expires, "seen at 20:00, twelve hours on")
        self.now -= datetime.timedelta(hours=5)
        self.assertIsNotNone(accounts.session(self.path, token))
        self.assertEqual(expires, self.row(token)[2], "a clock gone back writes no new expiry")
        self.now = datetime.datetime.strptime(expires, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        self.assertIsNone(accounts.session(self.path, token))

    def test_a_grant_taken_away_is_gone_at_the_next_look(self):
        self.admin()
        maren = self.person_with_password("maren.holt", {"Harbour.db": accounts.CONTRIBUTOR,
                                                         "Orchard.db": accounts.VIEWER})
        token = self.sign_in("maren.holt").details["token"]
        self.assertEqual(accounts.CONTRIBUTOR, accounts.session(self.path, token).role_in("HARBOUR.db"))
        self.assertEqual(1, accounts.set_grant(self.path, maren, "Harbour.db", None).changed)
        who = accounts.session(self.path, token)
        self.assertIsNone(who.role_in("Harbour.db"))
        self.assertEqual(accounts.VIEWER, who.role_in("orchard.db"))
        self.assertEqual(1, accounts.set_grant(self.path, maren, "Orchard.db", accounts.CONTRIBUTOR).changed)
        self.assertEqual(0, accounts.set_grant(self.path, maren, "Orchard.db", accounts.CONTRIBUTOR).changed)
        self.assertEqual(accounts.CONTRIBUTOR, accounts.session(self.path, token).role_in("Orchard.db"))
        self.assertTrue(accounts.set_grant(self.path, maren, "..\\Orchard.db", accounts.VIEWER).refused)
        self.assertEqual(2, self.kinds(maren).count("role changed"))

    def test_a_password_hashed_at_older_parameters_still_signs_in_and_is_hashed_again(self):
        admin = self.admin()
        stored = lambda: store.read(self.path, lambda cur: store.person(cur, person_id=admin))["password_hash"]  # noqa: E731
        self.assertTrue(stored().startswith("scrypt$16$1$1$"))
        with mock.patch.object(accounts, "COST", accounts.Cost(2 ** 5, 1, 1)):
            self.assertTrue(self.sign_in("ines.calloway").ok)
            self.assertTrue(stored().startswith("scrypt$32$1$1$"))
            self.assertTrue(self.sign_in("ines.calloway").ok)

    def test_an_accounts_file_not_there_or_unreadable_is_unavailable_never_open(self):
        for _ in range(2):
            self.assertFalse(accounts.has_people(self.path))
            for call in (lambda: accounts.session(self.path, "a token"), lambda: self.sign_in("ines.calloway"),
                         lambda: accounts.person_by_identity(self.path, email="ines@example.org"),
                         lambda: accounts.add_person(self.path, "maren.holt", "Maren Holt")):
                with self.assertRaises(Unavailable):
                    call()
            self.assertFalse(os.path.exists(self.path), "a look or a sign-in makes no file")
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "wb") as handle:
            handle.write(b"not a database at all" * 100)
        for call in (lambda: accounts.has_people(self.path), lambda: accounts.session(self.path, "a token"),
                     lambda: self.sign_in("ines.calloway"),
                     lambda: accounts.make_first_admin(self.path, "ines.calloway", "Ines Calloway", PASSWORD)):
            with self.assertRaises(Unavailable):
                call()

    def test_the_hashing_cost_is_owasps_and_cheap_only_inside_the_test_hook(self):
        self.assertEqual(accounts.Cost(16, 1, 1), accounts.COST, "inside the hook")
        with mock.patch.object(accounts, "COST", accounts.Cost(2 ** 17, 8, 1)):
            stored = accounts.hash_password(PASSWORD)   # once at the real cost: maxmem is raised enough
            self.assertTrue(stored.startswith("scrypt$131072$8$1$"))
            self.assertTrue(accounts._verifies(PASSWORD, stored))
            self.assertFalse(accounts._verifies(PASSWORD + "!", stored))
        users = []
        package = os.path.join(WORKSPACE_DIR, "tagpup")
        for folder, _dirs, files in os.walk(package):
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as handle:
                        if "cheap_hashing_for_tests" in handle.read():
                            users.append(os.path.relpath(os.path.join(folder, name), package))
        self.assertEqual([os.path.join("services", "accounts.py")], users)


class OutsideTheHook(unittest.TestCase):

    def test_the_cost_is_owasps_minimum(self):
        self.assertEqual(accounts.Cost(2 ** 17, 8, 1), accounts.COST)


if __name__ == "__main__":
    unittest.main()
