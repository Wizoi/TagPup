"""Inviting a person (tagpup.services.accounts; docs/plans/logins-roles-and-public-access.md, "Accounts and sign-in").

What the owner lives through: they make the first admin account once; they add a family member with a role in one
library, text them the invite link, the person chooses a password on their phone and is signed in, sees that library
and no other, and later the owner disables them, which ends their session at the next look and refuses their
password. An invite works once, for seven days, and only the newest one; a new invite ends the person's sessions; two
presses of the link's button at once set one password; a password too short or too common is refused and the invite
still works. An identity add-on finds only an account the admin made, never makes one.

Each test runs in a home of its own on a clock of its own (tests/test_signing_in.py's AccountsCase). Fictional names
only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_signing_in import PASSWORD, AccountsCase  # noqa: E402

from tagpup.services import accounts  # noqa: E402


class InvitingAPerson(AccountsCase):

    def add(self, login="maren.holt", grants=None, email=None):
        added = accounts.add_person(self.path, login, "Maren Holt", email=email,
                                    grants=grants or {"Harbour.db": accounts.VIEWER}, by=1)
        self.assertTrue(added.ok, added.message())
        return added.details["person_id"]

    def test_the_owner_invites_a_family_member_who_signs_in_on_their_phone_until_disabled(self):
        admin = self.admin()
        maren = self.add()
        invited = accounts.invite(self.path, maren, by=admin)
        self.assertEqual("2026-12-18T09:00:00Z", invited.details["expires_at"])
        self.advance(hours=3)
        phone = accounts.accept_invite(self.path, invited.details["token"], PASSWORD, "remote",
                                       user_agent="a phone", address="203.0.113.5")
        self.assertTrue(phone.ok, phone.message())
        who = accounts.session(self.path, phone.details["token"])
        self.assertEqual((maren, False), (who.id, who.is_admin))
        self.assertEqual(accounts.VIEWER, who.role_in("harbour.DB"))
        self.assertIsNone(who.role_in("Orchard.db"), "a library not granted is not there")
        later = self.sign_in("Maren.Holt")
        self.assertTrue(later.ok)
        self.assertEqual(1, accounts.disable(self.path, maren, by=admin).changed)
        self.assertIsNone(accounts.session(self.path, phone.details["token"]), "gone at the next look")
        self.assertIsNone(accounts.session(self.path, later.details["token"]))
        self.assertEqual(accounts.FAILED, self.sign_in("maren.holt").refused)
        self.assertEqual(0, accounts.disable(self.path, maren).changed)
        self.assertTrue(accounts.invite(self.path, maren).refused)
        self.assertEqual(["added", "invited", "password set", "signed in", "signed in", "disabled", "failed"],
                         self.kinds(maren))

    def test_the_first_admin_is_made_once_even_by_two_at_once(self):
        answers, start = [], threading.Barrier(2)

        def make(login):
            start.wait(10)
            answers.append(accounts.make_first_admin(self.path, login, "Ines Calloway", PASSWORD))
        threads = [threading.Thread(target=make, args=(login,)) for login in ("ines.calloway", "tobias.wren")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual([True, False], sorted((a.ok for a in answers), reverse=True))
        self.assertTrue(accounts.has_people(self.path))

    def test_an_invite_works_once(self):
        self.admin()
        token = accounts.invite(self.path, self.add()).details["token"]
        self.assertTrue(accounts.accept_invite(self.path, token, PASSWORD, "remote").ok)
        again = accounts.accept_invite(self.path, token, "another long password", "remote")
        self.assertEqual(accounts.INVITE_GONE, again.refused)
        self.assertTrue(self.sign_in("maren.holt").ok, "the first password stands")

    def test_an_expired_invite_or_one_a_newer_replaced_does_not_work(self):
        self.admin()
        maren = self.add()
        first = accounts.invite(self.path, maren).details["token"]
        self.advance(days=7)
        self.assertEqual(accounts.INVITE_GONE, accounts.accept_invite(self.path, first, PASSWORD, "remote").refused)
        second = accounts.invite(self.path, maren).details["token"]
        third = accounts.invite(self.path, maren).details["token"]
        self.assertEqual(accounts.INVITE_GONE, accounts.accept_invite(self.path, second, PASSWORD, "remote").refused)
        self.assertTrue(accounts.accept_invite(self.path, third, PASSWORD, "remote").ok)

    def test_a_new_invite_ends_the_persons_sessions(self):
        self.admin()
        maren = self.add()
        token = accounts.accept_invite(self.path, accounts.invite(self.path, maren).details["token"], PASSWORD,
                                       "remote").details["token"]
        self.assertIsNotNone(accounts.session(self.path, token))
        accounts.invite(self.path, maren)
        self.assertIsNone(accounts.session(self.path, token))

    def test_a_reset_ends_the_old_password_and_every_session_even_one_signing_in_meanwhile(self):
        self.admin()
        maren = self.person_with_password("maren.holt", {"Harbour.db": accounts.VIEWER})
        before = self.sign_in("maren.holt").details["token"]
        real, reset = accounts._verifies, {}

        def reset_meanwhile(password, stored):
            right = real(password, stored)
            if not reset:
                reset["token"] = accounts.invite(self.path, maren).details["token"]
            return right
        with mock.patch.object(accounts, "_verifies", reset_meanwhile):
            meanwhile = self.sign_in("maren.holt")
        self.assertEqual(accounts.FAILED, self.sign_in("maren.holt").refused, "the old password is gone")
        self.assertTrue(accounts.accept_invite(self.path, reset["token"], "a brand new long password", "remote").ok)
        self.assertIsNone(accounts.session(self.path, before))
        self.assertIsNone(accounts.session(self.path, meanwhile.details.get("token")),
                          "a sign-in checked against the old password opens nothing after the reset")
        self.assertTrue(self.sign_in("maren.holt", "a brand new long password").ok)

    def test_two_presses_of_one_invite_at_once_set_one_password(self):
        self.admin()
        token = accounts.invite(self.path, self.add()).details["token"]
        both, real = threading.Barrier(2), accounts.hash_password
        answers = []

        def hashed_together(password, cost=None):
            both.wait(10)
            return real(password, cost)

        def accept(password):
            answers.append((password, accounts.accept_invite(self.path, token, password, "remote")))
        with mock.patch.object(accounts, "hash_password", hashed_together):
            threads = [threading.Thread(target=accept, args=(p,)) for p in (PASSWORD, "another long password")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
        won = [password for password, answer in answers if answer.ok]
        self.assertEqual(1, len(won))
        self.assertEqual([accounts.INVITE_GONE], [a.refused for _p, a in answers if not a.ok])
        self.assertTrue(self.sign_in("maren.holt", won[0]).ok)

    def test_a_password_too_short_or_too_common_is_refused_and_the_invite_still_works(self):
        self.admin()
        token = accounts.invite(self.path, self.add()).details["token"]
        for weak in ("short one", "Password123", "MAREN.HOLT"):
            refused = accounts.accept_invite(self.path, token, weak, "remote")
            self.assertTrue(refused.refused, weak)
            self.assertNotEqual(accounts.INVITE_GONE, refused.refused)
        self.assertTrue(accounts.accept_invite(self.path, token, PASSWORD, "remote").ok)

    def test_an_identity_add_on_finds_only_an_account_the_admin_made(self):
        self.admin()
        maren = self.add(email="Maren.Holt@Example.org")
        found = accounts.person_by_identity(self.path, email="maren.holt@example.ORG")
        self.assertEqual((maren, accounts.VIEWER), (found.id, found.role_in("Harbour.db")))
        self.assertEqual(maren, accounts.person_by_identity(self.path, login="MAREN.holt").id)
        self.assertIsNone(accounts.person_by_identity(self.path, email="tobias.wren@example.org"))
        self.assertEqual(2, len({e[1] for e in accounts.events(self.path)}), "nobody was made")
        accounts.disable(self.path, maren)
        self.assertIsNone(accounts.person_by_identity(self.path, email="maren.holt@example.org"))


if __name__ == "__main__":
    unittest.main()
