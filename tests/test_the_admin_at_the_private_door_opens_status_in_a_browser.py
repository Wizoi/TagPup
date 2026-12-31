"""The admin signed in at the private door opens Status in a real browser (Integration, I25; DECISIONS 2026-12-20): the
owner on the laptop on the tailnet, signed in as the admin at the private address, presses Admin in TagPup's rail, then
Status there, and sees the Status page this PC's own door shows, its sections drawn from the server's answers; on the phone the same page
fits the screen. New library... is offered there, its folder typed: no Browse..., a folder dialog on this PC's screen
(what jsdom cannot see, because it applies no stylesheet). Chromium (Playwright) loads the private door's pages, every
request answered by the app through Flask's test client with the admin's session: no port, no thread. Each in a home of
its own; fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there to be looked at.
"""
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_signing_in_with_a_passkey import admin_by_passkey  # noqa: E402
from test_the_remote_door import HOST, PASSWORD, REMOTE, SIGNED  # noqa: E402

from tagpup import launcher  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402


class ThePrivateDoorInABrowser(unittest.TestCase):
    """A page of Chromium at the private door, signed in as its admin, or as someone made since (`signed_in`)."""

    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        # Status's version and install read the installed folder, which a home of its own does not move: never the owner's.
        installed = os.path.join(self.home.root, "installed")
        self.enterContext(mock.patch.object(launcher, "default_installed", lambda: installed))
        accounts.forget_limits()
        for name in ("library.db", "meadow.db"):
            library_actions.create(self.home.library(name))
        accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", PASSWORD)
        made = web.create_app(startup=Library(self.home.library("library.db")), runtime=Runtime(),
                              door=security.REMOTE_DOOR)
        made.testing = True
        self.admin = self.who = made.test_client()
        reply = self.admin.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                json={"login": "warden", "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertIsNotNone(self.admin.get_cookie(auth.COOKIE, domain=HOST), "signed in")
        self.made = made
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def signed_in(self, login, role):
        """A person made with `role` in the library, their invitation accepted and signed in: who asks from now on."""
        found = accounts.file_in(self.home.data)
        made = accounts.add_person(found, login, login.title() + " Holloway", grants={"library.db": role})
        token = accounts.invite(found, made.details["person_id"]).details["token"]
        accounts.accept_invite(found, token, PASSWORD, "test")
        self.who = self.made.test_client()
        reply = self.who.post("/api/signin", base_url=REMOTE, headers=SIGNED, json={"login": login, "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))

    def answer(self, route):
        """The private door's answer, as to the admin's browser: the session cookie its sign-in was given, the only
        identity sent (the test client keeps it, as the browser would)."""
        where = urlsplit(route.request.url)
        if where.hostname != HOST:
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        headers = {name: value for name, value in route.request.headers.items() if name.lower() != "cookie"}
        if route.request.method == "POST":
            reply = self.who.post(asked, base_url=REMOTE, headers=headers, data=route.request.post_data_buffer)
        else:
            reply = self.who.get(asked, base_url=REMOTE, headers=headers)
        kept = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=kept, body=reply.get_data())

    def page(self, viewport, phone=False):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        return page

    def saved(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name), full_page=True)


class TheAdminAtThePrivateDoorOpensStatusInABrowser(ThePrivateDoorInABrowser):
    def drawn(self, page, width):
        """The Status page as the admin sees it: what runs now and the server's section drawn, within the screen."""
        page.wait_for_url(REMOTE + "/activity/**", timeout=SETTLED_MS)
        self.assertEqual("TagPup - Status", page.title())
        page.locator("#now-body").wait_for(timeout=SETTLED_MS)
        page.locator("#server-body").wait_for(state="attached", timeout=SETTLED_MS)
        page.wait_for_function("() => document.querySelector('#now-summary') && "
                               "document.querySelector('#now-summary').textContent.trim() !== ''", timeout=SETTLED_MS)
        refused = page.locator("text=answers this PC only")
        self.assertEqual(0, refused.count(), "a section told the admin it is this PC's only")
        scroll = page.evaluate("document.documentElement.scrollWidth")
        self.assertLessEqual(scroll, width, "the page is wider than the screen")

    def test_at_a_desktops_width_status_is_in_admin_and_opens(self):
        page = self.page(DESKTOP)
        page.goto(REMOTE + "/library/")
        page.locator('.rail [data-rail="admin"]').click()
        status = page.locator(".admin-card[data-page=status] h3 a")
        status.wait_for(state="visible", timeout=SETTLED_MS)
        status.click()
        self.drawn(page, DESKTOP["width"])
        self.saved(page, "private-door-status-desktop.png")

    def test_at_a_desktops_width_new_library_asks_its_folder_typed_with_no_browse(self):
        page = self.page(DESKTOP)
        page.goto(REMOTE + "/library/")
        page.locator("#chrome .chrome-pill-button").click()
        page.locator("#chrome-libraries [role=option]", has_text="New library...").click()
        modal = page.locator("#new-library-modal")
        modal.locator(".new-library-folder input").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertFalse(modal.locator("button", has_text="Browse...").is_visible(),
                         "a folder dialog would open on this PC's screen")
        self.saved(page, "private-door-new-library-desktop.png")

    def on_my_account(self, viewport, phone):
        """The page of My account, reached as a person reaches it: from the phone's bottom bar, from the rail at a desk."""
        page = self.page(viewport, phone=phone)
        page.goto(REMOTE + "/library/")
        page.locator("#tab-account" if phone else '.rail [data-rail="account"]').click()
        page.wait_for_url(REMOTE + "/account**", timeout=SETTLED_MS)
        page.locator("#account-who").wait_for(timeout=SETTLED_MS)
        page.wait_for_function("() => document.querySelector('#account-who').textContent.trim() !== ''", timeout=SETTLED_MS)
        return page

    def test_at_a_phones_width_the_admin_opens_admin_from_my_account(self):
        page = self.on_my_account(PHONE, True)
        row = page.locator("#account-admin")
        row.wait_for(state="visible", timeout=SETTLED_MS)
        box = row.locator("a").bounding_box()
        self.assertLessEqual(box["x"] + box["width"], PHONE["width"], "the row is wider than the screen")
        self.saved(page, "private-door-account-admin-phone.png")
        row.locator("a").click()
        page.wait_for_url(REMOTE + "/library/workbench/#admin", timeout=SETTLED_MS)
        self.assertEqual("TagPup - Admin", page.title())
        page.locator(".admin-card[data-page=status]").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), PHONE["width"], "wider than the screen")
        self.saved(page, "private-door-admin-overview-phone.png")
        page.go_back()
        page.wait_for_url(REMOTE + "/account**", timeout=SETTLED_MS)

    def test_at_a_desktops_width_my_account_offers_admin(self):
        page = self.on_my_account(DESKTOP, False)
        page.locator("#account-admin a").wait_for(state="visible", timeout=SETTLED_MS)
        self.saved(page, "private-door-account-admin-desktop.png")

    def test_a_contributor_sees_no_admin_card(self):
        self.signed_in("tern", accounts.VIEWER)
        page = self.on_my_account(PHONE, True)
        self.assertTrue(page.locator("#account-admin").is_hidden())

    def test_the_admin_capped_at_the_public_door_sees_no_admin_card(self):
        public = web.create_app(startup=Library(self.home.library("library.db")), runtime=Runtime(),
                                door=security.REMOTE_DOOR, public=True)
        public.testing = True
        self.who = admin_by_passkey(self.admin, public.test_client(), REMOTE)
        page = self.on_my_account(PHONE, True)
        page.locator("#account-capped").wait_for(state="visible", timeout=SETTLED_MS)
        shown = page.locator("#account-capped").inner_text()
        self.assertIn("public address", shown)
        self.assertNotIn("family address", shown)
        self.assertTrue(page.locator("#account-admin").is_hidden())

    def test_at_a_phones_width_the_status_page_fits(self):
        page = self.page(PHONE, phone=True)
        page.goto(REMOTE + "/activity/")
        self.drawn(page, PHONE["width"])
        self.saved(page, "private-door-status-phone.png")


if __name__ == "__main__":
    unittest.main()
