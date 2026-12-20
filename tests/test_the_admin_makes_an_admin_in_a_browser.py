"""The Admin switch on the Users view in a real browser (Integration, I26; DECISIONS 2026-12-19): what jsdom cannot see,
because it applies no stylesheet. On this PC's workbench, at a desktop's width and a phone's, the last admin's switch
is on and disabled with why; Wren, a contributor, is raised to admin after the question, the line then says "Admin,
every library", and the first admin's switch is no longer disabled; the switch and its words stay within the screen.
Chromium (Playwright) loads this PC's page, every request answered by the app through Flask's test client: no port, no
thread. Each in a home of its own; fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's page is
saved there to be looked at.
"""
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import security  # noqa: E402

PASSWORD = "a long meadow walk"


def tearDownModule():
    Browser.stop()


class TheAdminMakesAnAdminInABrowser(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": "photos.example.org"}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        for name in ("library.db", "meadow.db"):
            library_actions.create(self.home.library(name))
        path = accounts.file_in(self.home.data)
        self.ada = accounts.make_first_admin(path, "warden", "Ada Warden", PASSWORD).details["person_id"]
        self.wren = accounts.add_person(path, "wren", "Wren Holloway", grants={"library.db": "contributor"}).details["person_id"]
        accounts.accept_invite(path, accounts.invite(path, self.wren).details["token"], PASSWORD, "test")
        made = web.create_app(startup=Library(self.home.library("library.db")), runtime=Runtime(), door=security.LOCAL_DOOR)
        made.testing = True
        self.local = made.test_client()
        self.accounts = path
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def answer_here(self, route):
        """This PC's page: every request answered by the app, as from this PC."""
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        if route.request.method == "POST":
            reply = self.local.post(asked, base_url=LOCAL, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = self.local.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def users(self, viewport, phone=False):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer_here)
        page.goto(LOCAL + "/library/workbench/#users")
        page.locator(".users-person").first.wait_for(timeout=SETTLED_MS)
        return page

    def opened(self, page, person_id):
        page.locator('li[data-person="%d"] .users-person-head' % person_id).click()
        switch = page.locator('li[data-person="%d"] .person-admin-slot input[name="admin"]' % person_id)
        switch.wait_for(timeout=SETTLED_MS)
        return switch

    def within(self, page, locator, width):
        box = locator.bounding_box()
        self.assertTrue(box and box["x"] >= 0 and box["x"] + box["width"] <= width, box)

    def saved(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name), full_page=True)

    def raise_wren(self, viewport, phone, name):
        page = self.users(viewport, phone)
        ada = self.opened(page, self.ada)
        self.assertEqual((True, True), (ada.is_checked(), ada.is_disabled()), "the last admin who can sign in")
        slot = page.locator('li[data-person="%d"] .person-admin-slot' % self.ada)
        self.assertIn("The last admin who can sign in stays one", slot.text_content())
        self.within(page, slot, viewport["width"])
        self.saved(page, "last-" + name)
        wren = self.opened(page, self.wren)
        self.assertFalse(wren.is_checked())
        wren.check()
        question = page.locator(".page-question")
        question.wait_for(timeout=SETTLED_MS)
        self.assertIn("Make Wren Holloway an admin?", question.text_content())
        self.within(page, question.locator(".btn-primary"), viewport["width"])
        question.locator(".btn-primary").click()
        page.locator(".users-status", has_text="Wren Holloway is an admin").wait_for(timeout=SETTLED_MS)
        line = page.locator('li[data-person="%d"] .users-person-head' % self.wren)
        line.locator("text=Admin, every library").wait_for(timeout=SETTLED_MS)
        ada = page.locator('li[data-person="%d"] .person-admin-slot input[name="admin"]' % self.ada)
        if not ada.count():
            ada = self.opened(page, self.ada)
        self.assertFalse(ada.is_disabled(), "two admins who can sign in: either may be lowered")
        self.within(page, page.locator('li[data-person="%d"]' % self.wren), viewport["width"])
        self.saved(page, name)
        self.assertEqual(["warden", "wren"], sorted(p["login"] for p in accounts.people(self.accounts) if p["admin"]))

    def test_at_a_desktops_width(self):
        self.raise_wren(DESKTOP, False, "users-admin-desktop.png")

    def test_at_a_phones_width(self):
        self.raise_wren(PHONE, True, "users-admin-phone.png")


if __name__ == "__main__":
    unittest.main()
