"""A new passkey is confirmed and announced (Integration, I103; docs/plans/door-hardening.md, DV3).

Someone signed in as Wren a minute ago, by her password, presses Add a passkey at once: they are asked to confirm it's
her first, with her password, however fresh the sign-in (owner, 2026-12-30: "always confirm"). Whoever holds the
password passes, so the passkey, once added, is announced: the owner's phone is told (alerts' `new passkey`, after the
write committed), Admin's events list it, and My account shows it to Wren for 7 days, and names it again in what Sign
out everywhere else and a new password answer, since neither ends it. Removing one of her own passkeys confirms too.
The welcome's passkey and a phone link's are announced the same way, once each; an answer posted twice adds one passkey
and is announced once.

Whole flows through Flask's test client, on the home tests/test_managing_your_own_account.py makes. Fictional names.
"""
import datetime
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_managing_your_own_account as mine  # noqa: E402
from test_managing_your_own_account import PASSWORD, POND, REMOTE, SIGNED  # noqa: E402
from test_signing_in_with_a_passkey import Phone  # noqa: E402

from tagpup.services import accounts, alerts  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

LAPTOP = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TABLET = ("Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 "
          "Safari/537.36")


class ANewPasskey(unittest.TestCase):
    device = mine.ManagingYourOwnAccount.device

    def setUp(self):
        mine.ManagingYourOwnAccount.setUp(self)
        self.wren = accounts.person_by_identity(self.accounts, login="wren").id
        self.told = []
        self.enterContext(mock.patch.object(alerts, "tell", side_effect=self.phone_told))

    def phone_told(self, kind, n=None):
        """What the owner's phone is told, with how many passkeys another read sees then: told after the write."""
        self.told.append((kind, sum(person["passkeys"] for person in accounts.people(self.accounts))))
        return True

    def browser(self, public=False):
        """A browser signed in nowhere, at the private address or the public one: (its client, None, the address)."""
        made = web.create_app(startup=self.library, runtime=self.runtime, door=security.REMOTE_DOOR, public=public)
        made.testing = True
        return made.test_client(), None, POND if public else REMOTE

    def post(self, device, route, body=None):
        client, _token, base = device
        reply = client.post(route, base_url=base, headers=SIGNED, json=body or {})
        return reply.status_code, reply.get_json()

    def get(self, device, route):
        client, _token, base = device
        return client.get(route, base_url=base).get_json()

    def asked_to_confirm(self, answer, sentence, ways):
        status, said = answer
        self.assertEqual((409, sentence, True, ways), (status, said["error"], said.get("confirm"), said.get("ways")),
                         said)

    def add(self, device, phone, name="Laptop"):
        """A passkey added as the page adds one: its options, then the phone's answer. (status, answer)."""
        status, began = self.post(device, "/api/passkeys/options")
        if status != 200:
            return status, began
        return self.post(device, "/api/passkeys/add", {"ceremony": began["ceremony"],
                                                       "credential": phone.create(began["options"]), "name": name})

    def added_events(self, person_id):
        return [e[4] for e in accounts.events(self.accounts, person_id) if e[2] == "passkey added"]


class ASignInAMinuteOldAddsAPasskey(ANewPasskey):
    def test_asked_to_confirm_at_once_then_added_announced_and_named_after_sign_out_everywhere_else(self):
        laptop = self.device("wren", "remote", LAPTOP)
        self.asked_to_confirm(self.post(laptop, "/api/passkeys/options"), accounts.CONFIRM_TO_ADD_A_PASSKEY,
                              ["password"])
        self.assertEqual(([], []), (accounts.passkeys_of(self.accounts, self.wren), self.told), "nothing added or told")
        self.assertEqual(200, self.post(laptop, "/api/account/confirm", {"password": PASSWORD})[0])
        status, said = self.add(laptop, Phone(origin=REMOTE))
        self.assertEqual((200, 1), (status, said["changed"]), said)
        self.assertEqual([(alerts.NEW_PASSKEY, 1)], self.told, "the phone told once, after the write")
        self.assertEqual(["Laptop"], self.added_events(self.wren), "Admin's events list it")
        [made] = self.get(laptop, "/api/account")["new_passkeys"]
        self.assertEqual(("Laptop", None), (made["name"], made["door"]))

        tablet = self.device("wren", "remote", TABLET)
        status, said = self.post(laptop, "/api/account/sign-out-elsewhere")
        self.assertEqual((200, 1, [made]), (status, said["changed"], said["new_passkeys"]),
                         "signing out ends no passkey, so the answer names it")
        client, _token, base = tablet
        self.assertEqual(401, client.get("/api/account", base_url=base).status_code, "the other device is signed out")
        status, said = self.post(laptop, "/api/account/password", {"current": PASSWORD, "new": mine.NEW_PASSWORD})
        self.assertEqual((200, [made]), (status, said["new_passkeys"]), "nor does a new password")

        later = accounts._now() + accounts.NEW_PASSKEY_SHOWN + datetime.timedelta(minutes=1)
        with mock.patch.object(accounts, "_now", lambda: later):
            self.assertEqual([], self.get(laptop, "/api/account")["new_passkeys"], "shown for NEW_PASSKEY_SHOWN")
        self.assertEqual(1, len(accounts.passkeys_of(self.accounts, self.wren)), "and kept")

    def test_removing_ones_own_passkey_confirms_first(self):
        laptop = self.device("wren", "remote", LAPTOP)
        self.assertEqual(200, self.post(laptop, "/api/account/confirm", {"password": PASSWORD})[0])
        self.assertEqual(200, self.add(laptop, Phone(origin=REMOTE))[0])
        [passkey] = accounts.passkeys_of(self.accounts, self.wren)
        later = accounts._now() + accounts.RECENT_SIGN_IN + datetime.timedelta(minutes=1)
        with mock.patch.object(accounts, "_now", lambda: later):
            self.asked_to_confirm(self.post(laptop, "/api/passkeys/remove", {"id": passkey["id"]}),
                                  accounts.CONFIRM_TO_REMOVE_A_PASSKEY, ["password", "passkey"])
            self.assertEqual([passkey], accounts.passkeys_of(self.accounts, self.wren), "nothing removed")
            self.assertEqual(200, self.post(laptop, "/api/account/confirm", {"password": PASSWORD})[0])
            status, said = self.post(laptop, "/api/passkeys/remove", {"id": passkey["id"]})
            self.assertEqual((200, 1), (status, said["changed"]), said)

    def test_one_answer_posted_twice_adds_one_passkey_announced_once(self):
        laptop = self.device("wren", "remote", LAPTOP)
        self.assertEqual(200, self.post(laptop, "/api/account/confirm", {"password": PASSWORD})[0])
        _status, began = self.post(laptop, "/api/passkeys/options")
        answer = {"ceremony": began["ceremony"], "credential": Phone(origin=REMOTE).create(began["options"]), "name": "Laptop"}
        first, second = self.post(laptop, "/api/passkeys/add", answer), self.post(laptop, "/api/passkeys/add", answer)
        self.assertEqual((200, 400, accounts.PASSKEY_NOT_ADDED), (first[0], second[0], second[1]["error"]))
        self.assertEqual([(alerts.NEW_PASSKEY, 1)], self.told)
        self.assertEqual(["Laptop"], self.added_events(self.wren))


class EveryWayAPasskeyIsMadeIsAnnounced(ANewPasskey):
    def test_the_welcomes_passkey_and_a_phone_links_each_tell_the_phone_once(self):
        odile = accounts.add_person(self.accounts, "odile", "Odile Marsh", grants={"library.db": "viewer"})
        invite = accounts.invite(self.accounts, odile.details["person_id"]).details["token"]
        welcome = self.browser()
        _s, began = self.post(welcome, "/api/welcome/passkey/options", {"token": invite})
        status, said = self.post(welcome, "/api/welcome/passkey", {
            "token": invite, "ceremony": began["ceremony"], "credential": Phone(origin=REMOTE).create(began["options"]),
            "name": "Kitchen tablet"})
        self.assertEqual(200, status, said)
        self.assertEqual([(alerts.NEW_PASSKEY, 1)], self.told)

        desk = self.device("warden", "remote", LAPTOP)
        self.assertEqual(200, self.post(desk, "/api/account/confirm", {"password": PASSWORD})[0])
        status, made = self.post(desk, "/api/account/phone-link")
        self.assertEqual(200, status, made)
        token, phone = urlsplit(made["link"]).fragment, Phone(origin=POND)
        public = self.browser(public=True)
        _s, began = self.post(public, "/api/add-phone/passkey/options", {"token": token})
        status, said = self.post(public, "/api/add-phone/passkey", {
            "token": token, "ceremony": began["ceremony"], "credential": phone.create(began["options"]),
            "name": "iPhone"})
        self.assertEqual(200, status, said)
        self.assertEqual([(alerts.NEW_PASSKEY, 1), (alerts.NEW_PASSKEY, 2)], self.told)
        warden = accounts.person_by_identity(self.accounts, login="warden").id
        self.assertEqual((["Kitchen tablet, from an invite"], ["iPhone, from a phone link"]),
                         (self.added_events(odile.details["person_id"]), self.added_events(warden)))
        [shown] = self.get(desk, "/api/account")["new_passkeys"]
        self.assertEqual(("iPhone", accounts.PUBLIC_DOOR), (shown["name"], shown["door"]))


if __name__ == "__main__":
    unittest.main()
