"""The admin turns away every request to join waiting, in a real browser (Data, D26; docs/plans/door-hardening.md, DH3).

On a desktop (1440 x 900) and a phone (390 x 844), at the private door: three people wait to join, asked over the last
hours from addresses of their own; another asks once the page is read. Turn away all waiting, asked first, turns away
the three the page listed in one write and leaves the one that came after waiting; the list read again shows one
asking and three turned away. No page runs off the side of the screen, and nothing on it says "door".

Two admins as tests/test_a_connection_is_its_admins_own (TwoAdmins) makes them, the page's requests answered through
Flask's test client. Fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_admin_s_accounts_in_a_browser as doors  # noqa: E402
from test_a_connection_is_its_admins_own import REMOTE, TwoAdmins  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402

from tagpup.services import accounts  # noqa: E402
from tagpup.web import security  # noqa: E402

WAITING = ("rowan.pike@example.org", "juniper.oakes@example.org", "tobias.wren@example.org")
LATE = "marigold.fenn@example.org"


class TheAdminTurnsAwayEveryWaitingRequest(TwoAdmins):
    answer = doors.TheAdminsAccountsInABrowser.answer

    def setUp(self):
        super().setUp()
        now = accounts._now()
        for n, email in enumerate(WAITING):
            self.asks(email, n, now - datetime.timedelta(hours=3 - n))
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def asks(self, email, n, at=None):
        """`email`'s Continue with Google asks to join, as the provider's way back asks (accounts._ask_to_join), from an
        address of its own, at `at` (now when None)."""
        with mock.patch.object(accounts, "_now", (lambda: at) if at else accounts._now):
            accounts._ask_to_join(self.accounts, "google", "Google", {}, email, None, "google 50%d" % n,
                                  "203.0.113.%d" % (20 + n), security.REMOTE_DOOR, False)

    def states(self):
        return {person["email"]: bool(person["disabled"]) for person in accounts.people(self.accounts) if person["asked"]}

    def seen(self, page, name):
        # The viewport asked for, never window.innerWidth: a phone's grows with a page too wide for it.
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), page.viewport_size["width"],
                             "nothing off the side of the screen: %s" % name)
        self.assertNotIn("door", page.locator("body").inner_text().lower())
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)

    def turns_away(self, viewport, phone, label):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(REMOTE + "/harbour/workbench/#admin/people")

        def press(where, **named):
            target = page.locator(where, **named)
            (target.tap if phone else target.click)(timeout=SETTLED_MS)

        page.locator(".users-asking h3", has_text="Asking to join (3)").wait_for(timeout=SETTLED_MS)
        self.seen(page, label + "-waiting")
        self.asks(LATE, 9)   # after the page was read
        press(".users-asking button", has_text="Turn away all waiting")
        question = page.locator(".page-question", has_text="Turn away all 3 waiting?")
        question.wait_for(timeout=SETTLED_MS)
        self.seen(page, label + "-question")
        press(".page-question .btn-primary")
        page.locator(".users-status", has_text="3 turned away.").wait_for(timeout=SETTLED_MS)
        self.assertEqual(dict({email: True for email in WAITING}, **{LATE: False}), self.states(),
                         "the three listed turned away, the one that came after still waiting")
        page.locator(".users-asking h3", has_text="Turned away (3)").wait_for(timeout=SETTLED_MS)
        page.locator(".users-asking h3", has_text="Asking to join (1)").wait_for(timeout=SETTLED_MS)
        self.assertEqual(0, page.locator(".users-asking button", has_text="Turn away all waiting").count(),
                         "one waiting has its own Turn away")
        self.seen(page, label + "-turned-away")

    def test_on_the_desktop(self):
        self.turns_away(DESKTOP, False, "desktop")

    def test_on_a_phone(self):
        self.turns_away(PHONE, True, "phone")


if __name__ == "__main__":
    unittest.main()
