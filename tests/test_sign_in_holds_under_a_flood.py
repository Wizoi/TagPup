"""Sign-in holds under a flood (D25; docs/plans/door-hardening.md, DH2; owner, 2026-12-30, Q-S1 "A", Q-H3 "A").

What a person lives through: a hundred addresses guess one person's password and the person still signs in from the
addresses they signed in from before, each guessing address locked out of that login alone and the login's guesses
from new addresses held to a budget an hour; a phone that moves inside its IPv6 /64 is one address; a lock is kept
across a restart, by a server started afresh too, and ends on time; a flood from many addresses holds its door's ceiling
for a minute, refusing new addresses before any password is checked while known addresses go on, and the owner's phone
is told; a link's passcodes and a signed-in confirm neither feed the ceiling nor are refused by it, and each door holds
its own. Every refusal says the one sentence, accounts.FAILED. A session held (left open, or its cookie taken) guesses
its person's password, asked again while signed in, five times a login whatever the address: the fifth ends the session
that guessed and holds every check of the login while signed in for the lock's length, across a restart too.

Each test runs in a home of its own, with scrypt made cheap by the service's test hook. Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_signing_in import PASSWORD, AccountsCase  # noqa: E402

from tagpup.core import paths, processes  # noqa: E402
from tagpup.services import accounts, alerts  # noqa: E402

WRONG = "a wrong guess, again"
HOME = "192.0.2.10"           # where the person signed in from before
PUBLIC = accounts.PUBLIC_DOOR


def stranger(n):
    """The n-th guessing address: IPv6, each in a /64 of its own, as phones on the internet are."""
    return "2001:db8:%x:%x::1" % (n // 256, n % 256)


class AFlood(AccountsCase):
    def setUp(self):
        super().setUp()
        self.told = []
        self.enterContext(mock.patch.object(alerts, "tell", lambda kind, n=None: self.told.append((kind, n)) or True))
        self.admin()
        self.wren = self.person_with_password("wren.ashby", {"harbour.db": "viewer"})
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok, "signed in from home before")

    def failed_rows(self):
        return [e for e in accounts.events(self.path) if e[2] == "failed"]


class AHundredAddressesGuessOneLogin(AFlood):
    def test_the_person_still_signs_in_from_home_and_guesses_from_new_addresses_are_held_to_a_budget(self):
        counted = self.hashes_counted()
        for n in range(100):
            for _ in range(2):
                self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", WRONG, address=stranger(n)).refused)
        self.assertEqual(accounts.NEW_ADDRESS_LIMIT.failures, len(counted), "past the budget, no password is checked")
        self.assertEqual(accounts.NEW_ADDRESS_LIMIT.failures, len(self.failed_rows()), "nor a row written")
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok, "home is an address they signed in from")
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="198.51.100.40").refused,
                         "a new address waits out the hour, the right password too")
        self.advance(hours=1, seconds=1)
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.40").ok)

    def test_five_guesses_from_one_address_lock_that_address_out_of_the_login_alone(self):
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            self.sign_in("wren.ashby", WRONG, address="198.51.100.7")
        counted = self.hashes_counted()
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="198.51.100.7").refused)
        self.assertEqual([], counted, "the pair is refused before its hash")
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok, "another address is not locked out")
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.8").ok, "a new one neither")
        self.assertEqual([(alerts.SIGN_IN_LOCKED, None)], self.told)
        self.advance(minutes=15, seconds=1)
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.7").ok)

    def shown_locked(self):
        [person] = [p for p in accounts.people(self.path) if p["id"] == self.wren]
        return person["locked"]

    def test_admin_people_says_locked_while_a_way_of_the_persons_own_is_held(self):
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            self.sign_in("wren.ashby", WRONG, address="198.51.100.7")
        self.assertFalse(self.shown_locked(), "a stranger's address held out keeps her out of nothing")
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            self.sign_in("wren.ashby", WRONG, address=HOME)
        self.assertTrue(self.shown_locked(), "her own home is held")
        self.advance(minutes=15, seconds=1)
        self.assertFalse(self.shown_locked())
        for n in range(accounts.NEW_ADDRESS_LIMIT.failures):
            self.sign_in("wren.ashby", WRONG, address=stranger(n))
        self.assertTrue(self.shown_locked(), "a new device of hers waits out the hour")
        self.advance(hours=1, seconds=1)
        self.assertFalse(self.shown_locked())

    def test_a_phone_moving_inside_its_64_is_one_address(self):
        for n in range(accounts.ACCOUNT_LIMIT.failures):
            self.sign_in("wren.ashby", WRONG, address="2001:db8:5:7::%x" % (n + 1))
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="2001:db8:5:7:abcd::9").refused)
        self.assertTrue(self.sign_in("wren.ashby", address="2001:db8:5:8::1").ok, "the next /64 is another")

    def test_values_that_are_no_address_are_one_address(self):
        for n in range(accounts.ADDRESS_LIMIT.failures):
            self.sign_in("guess.%d" % n, WRONG, address="unknown-%d" % n)
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="not-an-ip").refused)
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok)


class ALockAcrossARestart(AFlood):
    def locked(self, at="198.51.100.7"):
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            self.sign_in("wren.ashby", WRONG, address=at)

    def test_a_lock_is_read_back_after_a_restart_and_ends_on_time(self):
        self.locked()
        self.advance(minutes=10)
        accounts.forget_limits()   # as a restart is
        counted = self.hashes_counted()
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="198.51.100.7").refused, "still locked")
        self.assertEqual([1], counted, "checked against a decoy, as a login nobody has is after a restart")
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok)
        self.advance(minutes=5, seconds=1)
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.7").ok, "it ends when it would have")

    def test_retrying_the_right_password_after_a_restart_does_not_make_the_lock_longer(self):
        self.locked(at=HOME)
        self.advance(minutes=14)
        accounts.forget_limits()   # an install while the person's own address is locked
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address=HOME).refused)
        counted = self.hashes_counted()
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address=HOME).refused)
        self.assertEqual([], counted, "past the fifth, refused before the hash, as an unknown login is")
        self.advance(minutes=1, seconds=1)
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok, "it ends when it would have")
        self.assertEqual(1, len([e for e in accounts.events(self.path) if e[2] == accounts.LOCKED]))
        self.assertEqual([(alerts.SIGN_IN_LOCKED, None)], self.told, "one lock, told once")

    def test_a_clock_gone_back_holds_a_lock_no_longer_than_its_length(self):
        self.locked()
        self.now -= datetime.timedelta(hours=3)   # the wall clock goes back; the restart reads the lock as new
        accounts.forget_limits()
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="198.51.100.7").refused)
        self.tick += accounts.ACCOUNT_LIMIT.lock + 1
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.7").ok)

    def test_a_login_nobody_has_does_the_same_work_as_one_somebody_has_after_a_restart(self):
        for login in ("wren.ashby", "nobody.here"):
            for _ in range(accounts.ACCOUNT_LIMIT.failures):
                self.sign_in(login, WRONG, address="198.51.100.8")
        accounts.forget_limits()   # as a restart is
        counted = self.hashes_counted()

        def work(login):
            each = []
            for _ in range(accounts.ACCOUNT_LIMIT.failures + 1):
                before = len(counted)
                self.assertEqual(accounts.FAILED, self.sign_in(login, WRONG, address="198.51.100.8").refused)
                each.append(len(counted) - before)
            return each
        self.assertEqual(work("nobody.here"), work("wren.ashby"), "the same sentence after the same work")

    def test_an_address_locked_is_kept_too(self):
        for n in range(accounts.ADDRESS_LIMIT.failures):
            self.sign_in("guess.%d" % n, WRONG, address="198.51.100.9")
        accounts.forget_limits()
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="198.51.100.9").refused)
        self.advance(hours=1, seconds=1)
        accounts.forget_limits()
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.9").ok)


class ALockAcrossAServerStartedAfresh(unittest.TestCase):
    """A real restart: another process, on the real clocks, reads the lock this one wrote."""

    CHILD = ("import sys\n"
             "from tagpup.services import accounts\n"
             "with accounts.cheap_hashing_for_tests():\n"
             "    for address in sys.argv[2:]:\n"
             "        print(address, accounts.sign_in(sys.argv[1], 'wren.ashby', %r, 'remote', address=address).ok)\n"
             % PASSWORD)

    def test_a_server_started_afresh_keeps_the_lock_and_lets_home_in(self):
        home = own_home.for_test(self)
        path = accounts.file_in(home.data)
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        self.addCleanup(accounts.forget_limits)
        accounts.make_first_admin(path, "ines.calloway", "Ines Calloway", PASSWORD)
        added = accounts.add_person(path, "wren.ashby", "Wren Ashby", grants={"harbour.db": "viewer"})
        invited = accounts.invite(path, added.details["person_id"])
        self.assertTrue(accounts.accept_invite(path, invited.details["token"], PASSWORD, "remote", address=HOME).ok)
        for _ in range(accounts.ACCOUNT_LIMIT.failures):
            accounts.sign_in(path, "wren.ashby", WRONG, "remote", address="198.51.100.7")
        done = processes.run([sys.executable, "-c", self.CHILD, path, "198.51.100.7", HOME], cwd=WORKSPACE_DIR,
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual(["198.51.100.7 False", HOME + " True"], done.stdout.split("\n")[:2])


class AFloodFromManyAddresses(AFlood):
    def flood(self, door="remote", start=0):
        for n in range(start, start + accounts.CEILING.failures):
            self.sign_in("guess.%d" % n, WRONG, address=stranger(n), door=door)

    def test_the_ceiling_holds_new_addresses_for_a_minute_and_the_phone_is_told(self):
        self.flood()
        counted = self.hashes_counted()
        rows = len(accounts.events(self.path))
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="198.51.100.50").refused,
                         "a new address is refused, the right password too")
        self.assertEqual(accounts.FAILED, self.sign_in("guess.x", WRONG, address=stranger(999)).refused)
        self.assertEqual(([], rows), (counted, len(accounts.events(self.path))), "before the hash, and no row")
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok, "home goes on")
        self.assertEqual([(alerts.FAILED_SIGN_INS, accounts.CEILING.failures)], self.told)
        [lock] = [e for e in accounts.events(self.path) if e[2] == accounts.LOCKED]
        self.assertEqual((None, "sign-ins from new addresses, after repeated failures"), (lock[1], lock[4]),
                         "the ceiling's lock names no person")
        self.advance(seconds=61)
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.50").ok, "held a minute")

    def test_each_door_holds_its_own_ceiling(self):
        self.flood(door=PUBLIC)
        self.assertEqual(accounts.FAILED, self.sign_in("wren.ashby", address="198.51.100.50", door=PUBLIC).refused)
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.51").ok, "the private address goes on")

    def test_a_links_passcodes_and_a_signed_in_confirm_neither_feed_the_ceiling_nor_are_refused_by_it(self):
        stored = accounts.hash_password("a passcode for the album")
        for n in range(2 * accounts.CEILING.failures):
            keys = [(("share", paths.key(self.path), accounts.address_key(stranger(n))), accounts.ACCOUNT_LIMIT)]
            self.assertFalse(accounts.checked_under(keys, "not the passcode", stored))
        self.assertTrue(self.sign_in("wren.ashby", address="198.51.100.50").ok, "passcodes fed no ceiling")
        self.flood()
        keys = [(("share", paths.key(self.path), accounts.address_key(stranger(500))), accounts.ACCOUNT_LIMIT)]
        self.assertTrue(accounts.checked_under(keys, "a passcode for the album", stored), "nor is a passcode refused")
        token = self.sign_in("wren.ashby", address=HOME).details["token"]
        confirmed = accounts.confirm_by_password(self.path, accounts.session(self.path, token), token, PASSWORD,
                                                 "remote", address="198.51.100.60")
        self.assertTrue(confirmed.ok, "a signed-in confirm from a new address is not refused")


class AStolenSessionGuessesFromManyAddresses(AFlood):
    """One session of wren.ashby asks for her password again from a new /64 each time (D13: a session left open is no
    way to guess it): one count of the login, whatever the address."""

    def confirm(self, token, password, address):
        return accounts.confirm_by_password(self.path, accounts.session(self.path, token), token, password, "remote",
                                            address=address)

    def test_a_confirm_guessed_from_a_new_address_each_time_ends_the_session_at_the_fifth(self):
        taken = self.sign_in("wren.ashby", address=HOME).details["token"]
        theirs = self.sign_in("wren.ashby", address=HOME).details["token"]
        counted = self.hashes_counted()
        said = [self.confirm(taken, WRONG, stranger(n)).refused for n in range(accounts.ACCOUNT_LIMIT.failures)]
        self.assertEqual([accounts.NOT_YOUR_PASSWORD] * 4 + [accounts.SIGNED_OUT], said, "the fifth ends it")
        self.assertIsNone(accounts.session(self.path, taken))
        self.assertEqual((accounts.ACCOUNT_LIMIT.failures, [(alerts.SIGN_IN_LOCKED, None)]), (len(counted), self.told))
        self.assertEqual(["the login while signed in, after repeated failures, and the session that asked ended"],
                         [e[4] for e in accounts.events(self.path) if e[2] == accounts.LOCKED])
        self.assertEqual(accounts.NOT_YOUR_PASSWORD, self.confirm(theirs, PASSWORD, HOME).refused,
                         "every session of the login is held while signed in, the right password too")
        self.assertEqual(accounts.ACCOUNT_LIMIT.failures, len(counted), "before its hash")
        accounts.forget_limits()   # as a restart is
        self.assertEqual(accounts.NOT_YOUR_PASSWORD, self.confirm(theirs, PASSWORD, stranger(77)).refused,
                         "the lock is read back from its event")
        [person] = [p for p in accounts.people(self.path) if p["id"] == self.wren]
        self.assertTrue(person["locked"], "Admin, People says Locked for a while: her checks while signed in are held")
        self.assertTrue(self.sign_in("wren.ashby", address=HOME).ok, "a sign-in is counted by its own pair")
        self.advance(minutes=15, seconds=1)
        self.assertTrue(self.confirm(theirs, PASSWORD, HOME).ok, "it ends on time")

    def test_a_password_change_guessed_from_a_new_address_each_time_ends_the_session_at_the_fifth(self):
        taken = self.sign_in("wren.ashby", address=HOME).details["token"]
        said = [accounts.change_your_password(self.path, taken, WRONG, "a new password for wren", "remote",
                                              address=stranger(n)).refused
                for n in range(accounts.ACCOUNT_LIMIT.failures)]
        self.assertEqual([accounts.NOT_YOUR_PASSWORD] * 4 + [accounts.SIGNED_OUT], said,
                         "the fifth says the session is over, so the page goes to sign in")
        self.assertIsNone(accounts.session(self.path, taken), "the fifth ended the session that guessed")
        self.assertEqual(accounts.SIGNED_OUT, accounts.change_your_password(
            self.path, taken, PASSWORD, "a new password for wren", "remote", address=stranger(9)).refused)

    def test_an_email_change_guessed_says_signed_out_at_the_fifth(self):
        taken = self.sign_in("wren.ashby", address=HOME).details["token"]
        said = [accounts.change_your_details(self.path, taken, "Wren Ashby", "wren@example.com", "remote",
                                             password=WRONG, address=stranger(n)).refused
                for n in range(accounts.ACCOUNT_LIMIT.failures)]
        self.assertEqual([accounts.NOT_YOUR_PASSWORD] * 4 + [accounts.SIGNED_OUT], said)


if __name__ == "__main__":
    unittest.main()
