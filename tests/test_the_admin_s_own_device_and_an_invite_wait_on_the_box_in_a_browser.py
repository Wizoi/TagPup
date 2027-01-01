"""The admin's own other device, and a new invite, wait on "Confirm it's you" in Admin, People, in a real browser
(Integration, I106; docs/plans/door-hardening.md, DV6). The invite's link says when it ends, the `expires_at` of the
reply that made it, never a length typed in the page (I133; docs/plans/security-page.md, SP3b).

What the owner lives through: a second admin signed in at the private address on a desk and a tablet, an hour ago (a
session as a taken one would be). On Wren's page they press New invite link: "Confirm it's you" opens over the page,
Wren still signed in meanwhile; their password typed, the link is shown and Wren's sessions are ended. An hour on, on
their own page they press Sign out on the tablet: the box opens again, the tablet still signed in until the password is
typed, then it is signed out. An hour after that they press Remove on a passkey of their own there: the box opens as
Your passkeys would open it (I103), the passkey kept until the password is typed, then removed. At a desktop's width
(1440 x 900) and a phone's (390 x 844), nothing off the side.

Two admins as tests/test_a_connection_is_its_admins_own (TwoAdmins) makes them, the page's requests answered through
Flask's test client of each door: no port, no thread. A home of its own; fictional names. With TAGPUP_SCREENSHOTS naming
a folder, each width's box is saved there.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_admin_s_accounts_in_a_browser as doors  # noqa: E402
from test_a_connection_is_its_admins_own import PASSWORD, REMOTE, TwoAdmins  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_admin_manages_a_person_in_a_browser import PC, TABLET  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.store import accounts as store  # noqa: E402
from tagpup.web import security  # noqa: E402


class TheAdminsOwnDeviceAndAnInviteWaitOnTheBox(TwoAdmins):
    answer = doors.TheAdminsAccountsInABrowser.answer

    def setUp(self):
        super().setUp()   # the second admin signed in at the private address (self.remote)
        self.wren = accounts.add_person(self.accounts, "wren", "Wren Ashdown",
                                        grants={"harbour.db": "viewer"}).details["person_id"]
        token = accounts.invite(self.accounts, self.wren).details["token"]
        self.assertTrue(accounts.accept_invite(self.accounts, token, PASSWORD, security.REMOTE_DOOR, user_agent=PC).ok)
        self.assertTrue(accounts.sign_in(self.accounts, "tamsin", PASSWORD, security.REMOTE_DOOR,
                                         user_agent=TABLET).ok)
        store.write(self.accounts, lambda conn: store.add_passkey(conn, self.second, b"key-1", b"public", 0, "Old desk",
                                                                  accounts._text(accounts._now())))
        self.hours_on, real = 0, accounts._now
        self.enterContext(mock.patch.object(accounts, "_now",
                                            lambda: real() + datetime.timedelta(hours=self.hours_on)))
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def seen(self, page, name):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"],
                             "nothing off the side of the screen: %s" % name)
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)

    def confirmed_in_the_box(self, page, sentence, name):
        box = page.locator(".confirm-box")
        box.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual(1, box.count(), "one box")
        self.assertIn(sentence, box.inner_text(), "the server's sentence says why")
        page.wait_for_timeout(250)   # the dialog's own scale-in, for the screenshot
        self.seen(page, name)
        box.locator(".confirm-box-password").fill(PASSWORD)
        box.locator('[data-choice="password"]').click()
        box.wait_for(state="detached", timeout=SETTLED_MS)

    def waits_on_the_box(self, viewport, phone, label):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)

        def press(target):
            (target.tap if phone else target.click)(timeout=SETTLED_MS)

        self.hours_on = 1
        page.goto(REMOTE + "/harbour/workbench/#admin/people/person?id=%d" % self.wren)
        press(page.locator(".person-page button", has_text="New invite link"))
        page.locator(".confirm-box").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual([PC], [s["user_agent"] for s in accounts.sessions_of(self.accounts, self.wren)],
                         "Wren still signed in while the box is open")
        with page.expect_response(lambda reply: reply.url.endswith("/api/accounts/invite") and reply.ok) as made:
            self.confirmed_in_the_box(page, accounts.SIGN_IN_TO_INVITE, label + "-invite-confirm")
        self.assertIn("/welcome#", page.locator(".users-link-text").input_value(timeout=SETTLED_MS))
        ends = made.value.json()["expires_at"]   # the server's INVITE_LIFETIME on
        self.assertIn("It works once, until %s UTC, and is shown only now." % ends.replace("T", " ")[:16],
                      page.locator(".users-link").inner_text())
        self.seen(page, label + "-invite-link")
        self.assertEqual([], accounts.sessions_of(self.accounts, self.wren))

        self.hours_on = 2
        page.goto("about:blank")
        page.goto(REMOTE + "/harbour/workbench/#admin/people/person?id=%d" % self.second)
        tablet = page.locator(".person-sessions tbody tr", has_text="Chrome on Android")
        press(tablet.locator("button"))
        page.locator(".confirm-box").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertIn(TABLET, [s["user_agent"] for s in accounts.sessions_of(self.accounts, self.second)],
                      "the tablet still signed in while the box is open")
        self.confirmed_in_the_box(page, accounts.CONFIRM_TO_SIGN_OUT_ELSEWHERE, label + "-own-device-confirm")
        page.locator(".users-status", has_text="Chrome on Android is signed out.").wait_for(timeout=SETTLED_MS)
        self.assertNotIn(TABLET, [s["user_agent"] for s in accounts.sessions_of(self.accounts, self.second)])
        self.seen(page, label + "-own-device-signed-out")

        self.hours_on = 3
        press(page.locator(".person-passkeys button", has_text="Remove"))
        press(page.locator(".page-question .btn-primary"))
        page.locator(".confirm-box").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual(["Old desk"], [k["name"] for k in accounts.passkeys_of(self.accounts, self.second)],
                         "the passkey kept while the box is open")
        self.confirmed_in_the_box(page, accounts.CONFIRM_TO_REMOVE_A_PASSKEY, label + "-own-passkey-confirm")
        page.locator(".users-status", has_text='The passkey "Old desk" is removed.').wait_for(timeout=SETTLED_MS)
        self.assertEqual([], accounts.passkeys_of(self.accounts, self.second))
        self.seen(page, label + "-own-passkey-removed")

    def test_on_the_desktop(self):
        self.waits_on_the_box(DESKTOP, False, "desktop")

    def test_on_a_phone(self):
        self.waits_on_the_box(PHONE, True, "phone")


if __name__ == "__main__":
    unittest.main()
