"""A lost device signed out from My account in a real browser (Integration, I69; docs/plans/admin-redesign.md, AR14).

Wren left their account open on a borrowed tablet: on their phone (390 x 844), at the public address, My account lists
their devices, the phone first; one tap signs the tablet out, and the tablet, its page still open, is at sign-in at its
next press. A device ended from elsewhere meanwhile is said to be so. The admin does the same at a desktop's width
(1440 x 900) at the private address. What jsdom cannot see: at the phone's width a row is a block, its button as wide as
the row, and at neither width does the page run off the side.

A session an hour old, as a phone taken from its person would be, signs out no other device until "Confirm it's you"
is answered over the page, at each width (I106; docs/plans/door-hardening.md, DV6): the box opens once, the buttons
held while it is open, the other device still signed in; the password typed, it is signed out. The admin at the public
address, whose session confirms nothing there, is told under the list to sign in again there or use the private
address, and no box opens.

Chromium (Playwright) loads the pages, each browser's requests answered by its door's app through Flask's test client
with that browser's session: no port, no thread. The home and its devices as tests/test_managing_your_own_account makes
them. Fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_managing_your_own_account as mine  # noqa: E402
import test_the_admin_adds_a_phone_for_the_public_address_in_a_browser as doors  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_admin_manages_a_person_in_a_browser import PC, TABLET  # noqa: E402

from tagpup.services import accounts  # noqa: E402

IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "Version/18.5 Mobile/15E148 Safari/604.1")


class ALostDeviceIsSignedOut(unittest.TestCase):
    device = mine.ManagingYourOwnAccount.device

    def setUp(self):
        mine.ManagingYourOwnAccount.setUp(self)
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def my_account(self, device, viewport):
        """My account open on `device`, its list drawn."""
        client, _token, base = device
        phone = viewport is PHONE
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", doors.TheAdminAddsAPhoneInABrowser.forwarded(client, base))
        page.goto(base + "/account")
        page.locator(".account-device").first.wait_for(timeout=SETTLED_MS)
        return page

    def seen(self, page, name):
        wide = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        self.assertLessEqual(wide[0], wide[1], "nothing off the side of the screen: %s" % name)
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)

    def signs_the_tablet_out(self, login, here, viewport, label):
        tablet, laptop = self.device(login, "remote", TABLET), self.device(login, "remote", PC)
        left_open = self.my_account(tablet, DESKTOP)
        page = self.my_account(here, viewport)
        names = page.locator(".account-device strong")
        first = names.first.inner_text()
        self.assertEqual([first, "Chrome on Windows", "Chrome on Android"], names.all_inner_texts())
        self.assertIn("This device", page.locator(".account-device").first.inner_text())
        self.assertEqual(0, page.locator(".account-device").first.locator("button").count())
        row = page.locator(".account-device", has_text="Chrome on Android")
        button = row.locator("button")
        words, pressed, whole = row.locator("div").bounding_box(), button.bounding_box(), row.bounding_box()
        if viewport is PHONE:
            self.assertGreaterEqual(pressed["y"], words["y"] + words["height"], "a block: the button under its words")
            self.assertAlmostEqual(whole["width"], pressed["width"], delta=1)
        else:
            self.assertGreaterEqual(pressed["x"], words["x"] + words["width"], "the button beside its words")
        self.seen(page, label + "-listed")
        (button.tap if viewport is PHONE else button.click)()
        said = page.locator("#account-devices-said")
        said.filter(has_text="Chrome on Android is signed out.").wait_for(timeout=SETTLED_MS)
        self.assertEqual([first, "Chrome on Windows"], names.all_inner_texts())
        self.seen(page, label + "-signed-out")
        left_open.locator("#account-sign-out-elsewhere").click()
        left_open.wait_for_url("**/signin?next=**", timeout=SETTLED_MS)

        self.assertEqual(1, accounts.sign_out(self.accounts, laptop[1]).changed)
        page.locator(".account-device button").click()
        said.filter(has_text="Already signed out.").wait_for(timeout=SETTLED_MS)
        self.assertEqual([first], names.all_inner_texts())
        self.assertFalse(page.locator("#account-sign-out-elsewhere").is_visible(), "nowhere else to sign out")

    def test_a_viewer_on_their_phone_at_the_public_address(self):
        self.signs_the_tablet_out("wren", self.device("wren", "public", IPHONE), PHONE, "phone")

    def test_the_admin_at_their_desk_at_the_private_address(self):
        self.signs_the_tablet_out("warden", self.device("warden", "remote", PC), DESKTOP, "desktop")

    def an_hour_later(self):
        """The accounts' clock an hour on from where it was: every session opened before is older than 10 minutes."""
        if not hasattr(self, "hours_on"):
            self.hours_on, real = 0, accounts._now
            self.enterContext(mock.patch.object(
                accounts, "_now", lambda: real() + datetime.timedelta(hours=self.hours_on)))
        self.hours_on += 1

    def pressed(self, page, viewport):
        button = page.locator(".account-device", has_text="Chrome on Android").locator("button")
        (button.tap if viewport is PHONE else button.click)()

    def test_an_hour_on_another_device_is_signed_out_only_once_the_box_confirms_it_is_them(self):
        for login, door, agent, viewport, label in (("wren", "public", IPHONE, PHONE, "phone"),
                                                    ("warden", "remote", PC, DESKTOP, "desktop")):
            with self.subTest(label):
                tablet, here = self.device(login, "remote", TABLET), self.device(login, door, agent)
                self.an_hour_later()
                page = self.my_account(here, viewport)
                self.pressed(page, viewport)
                box = page.locator(".confirm-box")
                box.wait_for(state="visible", timeout=SETTLED_MS)
                self.assertIn("Confirm it's you", box.inner_text())
                self.assertEqual(1, box.count(), "one box")
                self.assertTrue(all(page.locator(".account-device button").nth(n).is_disabled()
                                    for n in range(page.locator(".account-device button").count())),
                                "every Sign out held while the box is open")
                self.assertIsNotNone(accounts.session(self.accounts, tablet[1]), "nothing signed out yet")
                self.seen(page, label + "-confirm")
                box.locator(".confirm-box-password").fill(mine.PASSWORD)
                box.locator('[data-choice="password"]').click()
                box.wait_for(state="detached", timeout=SETTLED_MS)
                page.locator("#account-devices-said").filter(
                    has_text="Chrome on Android is signed out.").wait_for(timeout=SETTLED_MS)
                self.assertIsNone(accounts.session(self.accounts, tablet[1]))
                self.assertEqual(0, page.locator(".confirm-box").count())

    def test_the_admin_at_the_public_address_is_told_to_sign_in_again_there_or_use_the_private_one(self):
        tablet, phone = self.device("warden", "remote", TABLET), self.device("warden", "public", IPHONE, "passkey")
        self.an_hour_later()
        page = self.my_account(phone, PHONE)
        self.pressed(page, PHONE)
        page.locator("#account-devices-said").filter(
            has_text=accounts.SIGN_IN_AGAIN_TO_SIGN_OUT_ELSEWHERE).wait_for(timeout=SETTLED_MS)
        self.assertEqual(0, page.locator(".confirm-box").count(), "no box: nothing confirms there")
        self.assertIsNotNone(accounts.session(self.accounts, tablet[1]))
        self.seen(page, "phone-capped")


if __name__ == "__main__":
    unittest.main()
