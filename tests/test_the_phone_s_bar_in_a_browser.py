"""The phone's bar of tabs in a real browser (Views, V30; docs/plans/phone-account-tab.md, P1): the owner on the phone,
signed in at the private door, sees My account as the bar's last tab and no Review (a gathering is reviewed on the
desktop, owner 2026-12-20); two quick taps on it open /account once, and one Back returns to the screen it was tapped on,
lit as it was. A narrow phone keeps every tab's word whole with Albums turned on too, six tabs. At this PC's own door
there is no account and no tab. What jsdom cannot see: a link followed, the browser's own Back, a stylesheet applied.
Chromium (Playwright) loads the pages, every request answered by the app through Flask's test client (the admin's
session at the private door): no port, no thread. Each in a home of its own; fictional names. With TAGPUP_SCREENSHOTS
naming a folder, each width's page is saved there to be looked at.
"""
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_remote_door import HOST, PASSWORD, REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402

#: A phone of the narrowest width the bar's rules are written for (mobile.css, 320-380 px).
NARROW = {"width": 320, "height": 640}


def tearDownModule():
    Browser.stop()


class ThePhonesBarInABrowser(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.enterContext(mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": HOST}))
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.forget_limits()
        library_actions.create(self.home.library("library.db"))
        accounts.make_first_admin(accounts.file_in(self.home.data), "warden", "Ada Warden", PASSWORD)
        startup = Library(self.home.library("library.db"))
        runtime = Runtime()
        private = web.create_app(startup=startup, runtime=runtime, door=security.REMOTE_DOOR)
        private.testing = True
        self.admin = private.test_client()
        reply = self.admin.post("/api/signin", base_url=REMOTE, headers=SIGNED,
                                json={"login": "warden", "password": PASSWORD})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        self.assertIsNotNone(self.admin.get_cookie(auth.COOKIE, domain=HOST), "signed in")
        own = web.create_app(startup=startup, runtime=runtime)
        own.testing = True
        self.this_pc = own.test_client()
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def answer(self, route):
        """The door the address names answers: the private door with the admin's session (the test client keeps its
        cookie, the only identity sent, as the browser would), this PC's own door at localhost."""
        where = urlsplit(route.request.url)
        door, base = {HOST: (self.admin, REMOTE), "localhost": (self.this_pc, LOCAL)}.get(where.hostname, (None, None))
        if door is None:
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        headers = {name: value for name, value in route.request.headers.items() if name.lower() != "cookie"}
        if route.request.method == "POST":
            reply = door.post(asked, base_url=base, headers=headers, data=route.request.post_data_buffer)
        else:
            reply = door.get(asked, base_url=base, headers=headers)
        kept = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=kept, body=reply.get_data())

    def phone(self, base, viewport=PHONE, albums=False):
        """The phone page of the library at `base`, its bar drawn."""
        context = self.browser.new_context(viewport=viewport, is_mobile=viewport["width"] < 800, has_touch=True)
        self.addCleanup(context.close)
        if albums:
            context.add_init_script("localStorage.setItem('tagpup.albums', 'shown')")
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto(base + "/library/mobile.html")
        page.locator("#tabs").wait_for(state="visible", timeout=SETTLED_MS)
        page.wait_for_function("document.documentElement.dataset.may !== undefined && "
                               "document.documentElement.dataset.may !== ''", timeout=SETTLED_MS)
        return page

    def saved(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name))

    def tabs(self, page):
        return page.locator("#tabs .tab:visible .tab-label").all_inner_texts()

    def test_signed_in_at_the_private_door_my_account_is_the_last_tab_and_back_returns_to_the_screen(self):
        page = self.phone(REMOTE)
        account = page.locator("#tab-account")
        account.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual(["Today", "Recent", "Library", "Collections", "Account"], self.tabs(page), "no Review")
        self.assertEqual(0, page.locator('[data-tab="review"], [data-screen="review"]').count())
        self.saved(page, "phone-bar-private-door-phone.png")
        page.locator('#tabs [data-tab="collections"]').click()
        page.wait_for_function("history.state && history.state.screen === 'collections'", timeout=SETTLED_MS)
        steps = page.evaluate("history.length")

        account.dblclick()   # the second tap cuts the first one's way short: wait for the page, not a navigation
        page.locator("#account-back").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual(REMOTE + "/account", page.url)
        self.assertEqual(steps + 1, page.evaluate("history.length"), "two quick taps, one step")

        page.go_back()
        page.wait_for_url(REMOTE + "/library/mobile.html", timeout=SETTLED_MS)
        page.locator('[data-screen="collections"]').wait_for(state="visible", timeout=SETTLED_MS)
        lit = page.locator('#tabs [aria-current="page"]')
        lit.wait_for(timeout=SETTLED_MS)
        self.assertEqual("collections", lit.get_attribute("data-tab"), "one Back: the screen it was tapped on, lit")
        self.assertTrue(account.is_visible(), "the tab again, the person still signed in")

    def test_the_account_tab_shows_the_persons_initial_in_a_circle(self):
        for scheme in ("dark", "light"):
            with self.subTest(scheme=scheme):
                context = self.browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True)
                self.addCleanup(context.close)
                page = context.new_page()
                page.route("**/*", self.answer)
                page.goto(REMOTE + "/library/mobile.html")
                # The phone page does not load theme-early.js and wears the dark set; the light set is put on <html> by
                # hand, to see the letter drawn in theme.css's light colours too.
                if scheme == "light":
                    page.evaluate("document.documentElement.setAttribute('data-theme', 'light')")
                page.locator("#tab-account").wait_for(state="visible", timeout=SETTLED_MS)
                initial = page.locator("#tab-account .tab-initial")
                self.assertEqual("A", initial.inner_text(), "Ada Warden: the first letter")
                circle = initial.evaluate("el => { const s = getComputedStyle(el); const r = el.getBoundingClientRect();"
                                          " return [r.width, r.height, s.borderTopLeftRadius, s.color]; }")
                other = page.locator('#tabs [data-tab="recent"] .tab-icon').evaluate(
                    "el => { const r = getComputedStyle(el, '::after'); return [r.width, r.height]; }")
                self.assertEqual(other, ["%spx" % circle[0], "%spx" % circle[1]], "the size of the other icons")
                self.assertNotEqual("0px", circle[2], "a circle")
                self.assertEqual("none", page.locator("#tab-account .tab-icon").evaluate(
                    "el => getComputedStyle(el, '::after').display"), "no mask icon behind the letter")
                cut = page.evaluate("[...document.querySelectorAll('#tabs .tab-label')]"
                                    ".filter(label => label.offsetParent && label.scrollWidth > label.clientWidth)"
                                    ".map(label => label.textContent)")
                self.assertEqual([], cut, "a tab's word cut off at 390 px")
                self.saved(page, "phone-bar-account-initial-%s.png" % scheme)

    def test_at_a_desktops_width_the_phone_page_has_the_tab_too(self):
        page = self.phone(REMOTE, DESKTOP)
        page.locator("#tab-account").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual("Account", self.tabs(page)[-1])
        self.saved(page, "phone-bar-private-door-desktop.png")

    def test_a_narrow_phone_with_albums_keeps_each_tabs_word_whole(self):
        page = self.phone(REMOTE, NARROW, albums=True)
        page.locator("#tab-account").wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual(["Albums", "Today", "Recent", "Library", "Collections", "Account"], self.tabs(page))
        cut = page.evaluate("[...document.querySelectorAll('#tabs .tab-label')]"
                            ".filter(label => label.offsetParent && label.scrollWidth > label.clientWidth)"
                            ".map(label => label.textContent)")
        self.assertEqual([], cut, "a tab's word cut off")
        self.saved(page, "phone-bar-narrow-albums.png")

    def test_at_this_pcs_own_door_there_is_no_account_tab(self):
        page = self.phone(LOCAL)
        self.assertEqual(["Today", "Recent", "Library", "Collections"], self.tabs(page))
        self.assertFalse(page.locator("#tab-account").is_visible(), "no account and no /account here")
        self.saved(page, "phone-bar-this-pc-phone.png")


if __name__ == "__main__":
    unittest.main()
