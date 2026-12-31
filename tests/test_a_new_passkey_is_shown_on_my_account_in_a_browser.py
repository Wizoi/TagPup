"""A new passkey is shown on My account in a real browser (Integration, I103; docs/plans/door-hardening.md, DV3).

A passkey was added to Wren's account a moment ago (confirmed by her password first): My account, at a desktop's width
(1440 x 900) and a phone's (390 x 844), says so in its Passkeys card, naming it and when it was added; she presses Sign
out everywhere else, and its answer, under the list, names the passkey again, since signing out does not end it. What
jsdom cannot see: the notice and the answer wrap inside the screen at both widths.

Chromium (Playwright) loads the page, its requests answered by the door's app through Flask's test client with that
browser's session: no port, no thread. The home and its devices as tests/test_managing_your_own_account makes them, the
passkey added through the routes the page uses. Fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's
page is saved there.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_managing_your_own_account as mine  # noqa: E402
import test_a_lost_device_is_signed_out_from_my_account_in_a_browser as lost  # noqa: E402 -- its class, not run here
from test_a_new_passkey_is_confirmed_and_announced import LAPTOP, TABLET  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_signing_in_with_a_passkey import Phone  # noqa: E402


class ANewPasskeyOnMyAccount(unittest.TestCase):
    device = mine.ManagingYourOwnAccount.device
    my_account = lost.ALostDeviceIsSignedOut.my_account
    seen = lost.ALostDeviceIsSignedOut.seen

    def setUp(self):
        mine.ManagingYourOwnAccount.setUp(self)
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def post(self, device, route, body=None):
        client, _token, base = device
        reply = client.post(route, base_url=base, headers=mine.SIGNED, json=body or {})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def added(self, device, name):
        """A passkey named `name` added by `device` as the passkeys page adds one: confirmed first, then the prompt."""
        self.post(device, "/api/account/confirm", {"password": mine.PASSWORD})
        began = self.post(device, "/api/passkeys/options")
        self.post(device, "/api/passkeys/add", {"ceremony": began["ceremony"], "name": name,
                                                "credential": Phone(origin=mine.REMOTE).create(began["options"])})

    def shown_and_named_after_signing_out_elsewhere(self, agent, viewport, label):
        here = self.device("wren", "remote", agent)
        self.added(here, "Work laptop")
        self.device("wren", "remote", TABLET)
        page = self.my_account(here, viewport)
        notice = page.locator("#account-new-passkeys")
        notice.wait_for(timeout=SETTLED_MS)
        self.assertEqual("A passkey was added to your account recently:",
                         page.locator("#account-new-passkeys-title").inner_text())
        [named] = page.locator("#account-new-passkeys-list li").all_inner_texts()
        self.assertTrue(named.startswith("Work laptop, added "), named)
        self.assertIn("Not you? Remove it under Your passkeys, change your password, then choose Sign out "
                      "everywhere else.", notice.inner_text(), "whoever added it knew the password")
        box = notice.bounding_box()
        self.assertLessEqual(box["x"] + box["width"], viewport["width"], "the notice inside the screen")
        self.seen(page, label + "-new-passkey")

        elsewhere = page.locator("#account-sign-out-elsewhere")
        (elsewhere.tap if viewport is PHONE else elsewhere.click)()
        said = page.locator("#account-devices-said")
        said.filter(has_text="Signed out everywhere else.").wait_for(timeout=SETTLED_MS)
        self.assertEqual("Signed out everywhere else. A passkey added recently still signs you in: %s." % named,
                         said.inner_text())
        page.locator(".account-device").nth(1).wait_for(state="detached", timeout=SETTLED_MS)
        self.assertTrue(notice.is_visible(), "the Passkeys card still says so")
        self.seen(page, label + "-signed-out-elsewhere")

    def test_at_a_desktops_width(self):
        self.shown_and_named_after_signing_out_elsewhere(LAPTOP, DESKTOP, "desktop")

    def test_at_a_phones_width(self):
        self.shown_and_named_after_signing_out_elsewhere(lost.IPHONE, PHONE, "phone")


if __name__ == "__main__":
    unittest.main()
