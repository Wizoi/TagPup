"""Another of one's devices is signed out only by a session proven in the last 10 minutes (Integration, I106;
docs/plans/door-hardening.md, DV6).

What the owner lives through: a relative's phone, signed in at the public address an hour ago, is in someone else's
hands; from My account they press Sign out on the relative's laptop, then Sign out everywhere else. Each is answered
409 `confirm` with the ways the relative may confirm by, and the laptop stays signed in, however often it is pressed;
the relative's password, typed in the box, confirms the phone's session and the laptop is signed out once. The device
in use is signed out with nothing asked, and so is one gone already; in the 10 minutes after signing in nothing is
asked. The admin signed in at the public address, whose session confirms nothing there, is told to sign in again there
(ten minutes in which the press works) or to use the private address, where the same press asks the box; at the private address their own person page in
Admin, People asks it too (its Sign out and Sign out everywhere end the same sessions), and another person's sessions
end with nothing asked: that is the admin's power.

Each test in a home of its own, through Flask's test client, the devices as tests/test_managing_your_own_account makes
them. Fictional names only.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_managing_your_own_account as mine  # noqa: E402

from tagpup.services import accounts  # noqa: E402

START = datetime.datetime.now(datetime.timezone.utc)


def at(minutes):
    """The accounts' clock `minutes` after the test began."""
    return mock.patch.object(accounts, "_now", lambda: START + datetime.timedelta(minutes=minutes))


class AnotherDeviceIsSignedOutOnceConfirmed(unittest.TestCase):
    setUp = mine.ManagingYourOwnAccount.setUp
    device = mine.ManagingYourOwnAccount.device
    listed = mine.ManagingYourOwnAccount.listed
    ended = mine.ManagingYourOwnAccount.ended

    def opened(self, login, door, agent, way="password"):
        with at(0):
            return self.device(login, door, agent, way)

    def post(self, device, route, body=None):
        client, _token, base = device
        reply = client.post(route, base_url=base, headers=mine.SIGNED, json=body or {})
        return reply.status_code, reply.get_json()

    def ended_events(self):
        """The person's own sign-outs of a device (setUp's sign-outs say no one)."""
        return [kind for _at, _person, kind, _address, detail, *_ in accounts.events(self.accounts)
                if kind in ("signed out", "signed out everywhere") and detail]

    def test_a_phone_taken_an_hour_after_signing_in_signs_out_no_other_device_until_the_password_confirms(self):
        phone, laptop = self.opened("wren", "public", "a phone"), self.opened("wren", "remote", "a laptop")
        with at(60):
            _status, sessions = self.listed(phone)
            for _press in range(3):
                self.assertEqual((409, {"success": False, "error": accounts.CONFIRM_TO_SIGN_OUT_ELSEWHERE,
                                        "confirm": True, "ways": ["password"]}),
                                 self.ended(phone, sessions[1]), "the laptop, pressed again and again")
                status, said = self.post(phone, "/api/account/sign-out-elsewhere")
                self.assertEqual((409, accounts.CONFIRM_TO_SIGN_OUT_ELSEWHERE, True), (status, said["error"], said["confirm"]))
            self.assertEqual((200, 200), (self.listed(laptop)[0], self.listed(phone)[0]), "nothing ended")
            self.assertEqual([], self.ended_events())
            self.assertEqual(400, self.post(phone, "/api/account/confirm", {"password": "a guess"})[0])
            self.assertEqual(200, self.listed(laptop)[0], "a wrong password confirms nothing")
            self.assertEqual(200, self.post(phone, "/api/account/confirm", {"password": mine.PASSWORD})[0])
        with at(61):
            status, reply = self.ended(phone, sessions[1])
            self.assertEqual((200, 1, ["a phone"]), (status, reply["changed"], [s["user_agent"] for s in reply["sessions"]]))
            self.assertEqual(401, self.listed(laptop)[0])
            self.assertEqual(["signed out"], self.ended_events(), "signed out once")

    def test_sign_out_everywhere_else_waits_on_the_confirm_too(self):
        phone = self.opened("wren", "public", "a phone")
        laptop, tablet = self.opened("wren", "remote", "a laptop"), self.opened("wren", "remote", "a tablet")
        with at(60):
            self.assertEqual(409, self.post(phone, "/api/account/sign-out-elsewhere")[0])
            self.assertEqual(200, self.post(phone, "/api/account/confirm", {"password": mine.PASSWORD})[0])
            status, said = self.post(phone, "/api/account/sign-out-elsewhere")
            self.assertEqual((200, 2), (status, said["changed"]))
            self.assertEqual((401, 401, 200), (self.listed(laptop)[0], self.listed(tablet)[0], self.listed(phone)[0]))
        with at(71):
            self.assertEqual(409, self.post(phone, "/api/account/sign-out-elsewhere")[0], "ten minutes on, asked again")

    def test_the_device_in_use_and_one_gone_already_are_signed_out_with_nothing_asked(self):
        phone, laptop = self.opened("wren", "public", "a phone"), self.opened("wren", "remote", "a laptop")
        with at(60):
            sessions = self.listed(phone)[1]
            accounts.sign_out(self.accounts, laptop[1])
            self.assertEqual((200, 0), (lambda answer: (answer[0], answer[1]["changed"]))(self.ended(phone, sessions[1])),
                             "a device gone already asks nothing: it ends nothing")
            status, reply = self.ended(phone, sessions[0])
            self.assertEqual((200, 1, 401), (status, reply["changed"], self.listed(phone)[0]), "this device, freely")

    def test_in_the_ten_minutes_after_signing_in_another_device_is_signed_out_with_nothing_asked(self):
        phone, laptop = self.opened("wren", "public", "a phone"), self.opened("wren", "remote", "a laptop")
        with at(9):
            status, reply = self.ended(phone, self.listed(phone)[1][1])
            self.assertEqual((200, 1, 401), (status, reply["changed"], self.listed(laptop)[0]))

    def test_the_admin_at_the_public_address_is_told_to_sign_in_again_there_or_use_the_private_one(self):
        phone = self.opened("warden", "public", "a phone", "passkey")
        desk, laptop = self.opened("warden", "remote", "a desk"), self.opened("warden", "remote", "a laptop")
        with at(60):
            sessions = self.listed(phone)[1]
            self.assertEqual((400, {"success": False, "error": accounts.SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE}),
                             self.ended(phone, sessions[1]), "never the box: a capped session confirms nothing")
            self.assertEqual((400, {"success": False, "error": accounts.SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE}),
                             self.post(phone, "/api/account/sign-out-elsewhere"))
            self.assertEqual(200, self.listed(laptop)[0])
            status, said = self.ended(desk, [s for s in self.listed(desk)[1] if s["user_agent"] == "a laptop"][0])
            self.assertEqual((409, True, ["password"]), (status, said["confirm"], said["ways"]), "the private address asks")
            self.assertEqual([], self.ended_events())
        with at(65):
            fresh = self.device("warden", "public", "a phone", "passkey")
            status, reply = self.ended(fresh, [s for s in self.listed(fresh)[1] if s["user_agent"] == "a laptop"][0])
            self.assertEqual((200, 1), (status, reply["changed"]), "signed in again at the public address: 10 minutes")

    def test_the_admin_s_own_person_page_asks_the_box_before_their_other_devices_are_signed_out(self):
        warden = accounts.person_by_identity(self.accounts, login="warden").id
        wren = accounts.person_by_identity(self.accounts, login="wren").id
        desk, laptop = self.opened("warden", "remote", "a desk"), self.opened("warden", "remote", "a laptop")
        tablet, relative = self.opened("warden", "remote", "a tablet"), self.opened("wren", "remote", "a relative's laptop")

        def named(device, agent):
            found = [s for s in self.listed(device)[1] if s["user_agent"] == agent][0]
            return {"person_id": warden, "id": found["id"], "created_at": found["created_at"]}
        with at(60):
            the_laptop = named(desk, "a laptop")
            for _press in range(2):
                for route, body in (("/library/api/accounts/sessions/end", the_laptop),
                                    ("/library/api/accounts/sign-out-everywhere", {"person_id": warden})):
                    status, said = self.post(desk, route, body)
                    self.assertEqual((409, accounts.CONFIRM_TO_SIGN_OUT_ELSEWHERE, True, ["password"]),
                                     (status, said["error"], said.get("confirm"), said.get("ways")), route)
            self.assertEqual((200, 200, 200), (self.listed(laptop)[0], self.listed(desk)[0], self.listed(tablet)[0]),
                             "nothing of the admin's ended")
            self.assertEqual([], self.ended_events())
            status, said = self.post(tablet, "/library/api/accounts/sessions/end", named(tablet, "a tablet"))
            self.assertEqual((200, 1, 401), (status, said["changed"], self.listed(tablet)[0]), "the device in use, freely")
            status, said = self.post(desk, "/library/api/accounts/sign-out-everywhere", {"person_id": wren})
            self.assertEqual((200, 1, 401), (status, said["changed"], self.listed(relative)[0]),
                             "another person's sessions: the admin's power, nothing asked")
            self.assertEqual(200, self.post(desk, "/api/account/confirm", {"password": mine.PASSWORD})[0])
            status, said = self.post(desk, "/library/api/accounts/sessions/end", the_laptop)
            self.assertEqual((200, 1, 401, 200), (status, said["changed"], self.listed(laptop)[0], self.listed(desk)[0]))


if __name__ == "__main__":
    unittest.main()
