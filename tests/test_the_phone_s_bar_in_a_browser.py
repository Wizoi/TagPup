"""The phone's bar of tabs in a real browser (Views, V30; docs/plans/phone-account-tab.md, P1): the owner on the phone,
signed in at the private door, sees My account as the bar's last tab and no Review (a gathering is reviewed on the
desktop, owner 2026-12-20); two quick taps on it open /account once, and one Back returns to the screen it was tapped on,
lit as it was. A narrow phone keeps every tab's word whole with Albums turned on too, six tabs. At this PC's own door
there is no account and no tab. What jsdom cannot see: a link followed, the browser's own Back, a stylesheet applied.

And the theme this browser chose (#5596; DECISIONS 2026-12-07): the owner ticks Light in Settings' This browser row,
then opens the phone page on the same host; Today, Library, the grid, a photo and Today's menu sheet wear the light set
(web/common/theme-early.js, the phone's first script), a mark over a picture keeps its words on the scrim legible, and
a browser that chose nothing is dark.

Chromium (Playwright) loads the pages, every request answered by the app through Flask's test client (the admin's
session at the private door; this PC's own door for the theme): no port, no thread. Each in a home of its own;
fictional names. With TAGPUP_SCREENSHOTS naming a folder, each width's page is saved there to be looked at.
"""
import os
import re
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_remote_door import HOST, PASSWORD, REMOTE, SIGNED  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402
from view_library import ViewLibrary  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, security  # noqa: E402

#: A phone of the narrowest width the bar's rules are written for (mobile.css, 320-380 px).
NARROW = {"width": 320, "height": 640}


def theme_colours():
    """{set: {token: "rgb(r, g, b)"}} of web/common/theme.css's dark and light sets, as getComputedStyle says them."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "web", "common", "theme.css"), encoding="utf-8") as handle:
        css = re.sub(r"/\*.*?\*/", "", handle.read(), flags=re.S)

    def rgb(block):
        return {name: "rgb(%d, %d, %d)" % tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
                for name, value in re.findall(r"(--[\w-]+):\s*(#[0-9A-Fa-f]{6});", block)}
    dark = rgb(re.search(r"(?m)^:root\s*\{([^}]*)\}", css).group(1))
    light = dict(dark, **rgb(re.search(r':root\[data-theme="light"\]\s*\{([^}]*)\}', css).group(1)))
    return {"dark": dark, "light": light}


COLOURS = theme_colours()
#: --on-scrim, the words on a scrim in both sets.
WHITE = COLOURS["dark"]["--on-scrim"]
#: The ground and the words of an element, as the browser computed them.
PAIR = "el => { const s = getComputedStyle(el); return [s.backgroundColor, s.color]; }"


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
                # Light as Settings' This browser row chooses it (the cookie of this host), then the page loaded again.
                if scheme == "light":
                    page.evaluate("window.tagpupTheme.choose('light')")
                    page.reload()
                self.assertEqual(scheme, page.evaluate("window.tagpupTheme.current()"))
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


class ThePhoneWearsTheThemeThisBrowserChose(unittest.TestCase):
    """The owner ticks Light in Settings' This browser row, then opens the phone page on the same host (#5596)."""

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.ids = [self.vl.photo("Harbour Fair", "IMG_%04d.jpg" % n, taken="2019:%02d:14 10:00:00" % n, real=True,
                                  size=(320, 240), shade=(60 + n * 20, 110, 150), tags=("Places/Harbour",))
                    for n in range(1, 7)]
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        client = self.app.test_client()
        if route.request.method == "POST":
            reply = client.post(asked, base_url=LOCAL, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = client.get(asked, base_url=LOCAL, headers=route.request.headers)
        kept = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=kept, body=reply.get_data())

    def browser_of(self, viewport, light):
        """A browser of its own at this PC's host; `light`: Light ticked in Settings' This browser row first. Motion
        reduced, so a tab's light or a sheet is drawn where it rests, the same in every screenshot."""
        context = self.browser.new_context(viewport=viewport, is_mobile=viewport["width"] < 800, has_touch=True,
                                           reduced_motion="reduce")
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        if light:
            page.goto(LOCAL + "/library/workbench/#settings")
            box = page.locator("#setting-theme-light")
            box.wait_for(state="attached", timeout=SETTLED_MS)
            box.check()
            self.assertEqual("light", page.evaluate("window.tagpupTheme.current()"), "Settings turned light")
        page.goto(LOCAL + "/library/mobile.html")
        page.locator("#tabs").wait_for(state="visible", timeout=SETTLED_MS)
        return page

    def saved(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name))

    def wears(self, page, scheme, where):
        """<html> says the set, and the page's ground and words are that set's."""
        self.assertEqual("light" if scheme == "light" else None, page.evaluate(
            "document.documentElement.getAttribute('data-theme')"), where)
        tokens = COLOURS[scheme]
        self.assertEqual([tokens["--bg-primary"], tokens["--text-primary"]], page.locator("body").evaluate(PAIR), where)

    def walk(self, page, scheme, width):
        """Today and its menu sheet, Library, the grid, a photo: each in the set `scheme`."""
        tokens = COLOURS[scheme]
        page.locator('[data-screen="today"]').wait_for(state="visible", timeout=SETTLED_MS)
        page.locator("#today-years .today-tile").first.wait_for(state="visible", timeout=SETTLED_MS)
        self.wears(page, scheme, "Today")
        self.saved(page, "phone-theme-%s-today-%s.png" % (scheme, width))
        page.locator("#today-screen .today-top .today-menu-open").click()
        sheet = page.locator("#today-sheet")
        sheet.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual([tokens["--bg-secondary"], tokens["--text-primary"]], sheet.evaluate(PAIR), "Today's menu")
        self.saved(page, "phone-theme-%s-today-menu-%s.png" % (scheme, width))
        page.locator("#today-scrim").click(position={"x": 10, "y": 10})
        sheet.wait_for(state="hidden", timeout=SETTLED_MS)

        page.locator('#tabs [data-tab="browse"]').click()
        page.locator('[data-screen="browse"]').wait_for(state="visible", timeout=SETTLED_MS)
        self.wears(page, scheme, "Library")
        self.assertEqual(tokens["--text-primary"], page.locator('.browse-section[data-section="folders"]').evaluate(
            "el => getComputedStyle(el).color"), "a row's words")
        self.saved(page, "phone-theme-%s-library-%s.png" % (scheme, width))
        # Favorites' row has an icon of its own (#5673: its mask was empty and the square showed whole).
        self.assertNotEqual("none", page.locator("#browse-favorites").evaluate(
            "el => getComputedStyle(el, '::before').maskImage || getComputedStyle(el, '::before').webkitMaskImage"),
            "Favorites' icon")
        # The browser's own bar wears the set (#5671): the meta's colour is the bar's ground in this set.
        bar = page.locator('meta[name="theme-color"]').get_attribute("content")
        self.assertEqual(tokens["--bg-secondary"], "rgb(%d, %d, %d)" % tuple(int(bar[i:i + 2], 16) for i in (1, 3, 5)),
                         "the browser's bar")
        page.locator("#browse-all").click()
        card = page.locator("#grid-cards .phone-card[data-id]").first
        card.wait_for(state="visible", timeout=SETTLED_MS)
        page.wait_for_function("() => { const m = [...document.querySelectorAll('#grid-cards .phone-card img')];"
                               " return m.length === 6 && m.every(i => i.complete && i.naturalWidth > 0); }",
                               timeout=SETTLED_MS)
        self.wears(page, scheme, "the grid")
        self.saved(page, "phone-theme-%s-grid-%s.png" % (scheme, width))

        card.click()
        page.locator('[data-screen="photo"]').wait_for(state="visible", timeout=SETTLED_MS)
        page.wait_for_function("() => { const m = document.getElementById('photo-picture'); return m && m.complete "
                               "&& m.naturalWidth > 0 && document.getElementById('photo-place').textContent; }",
                               timeout=SETTLED_MS)
        self.assertEqual(tokens["--photo-canvas"], page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor"),
                         "the photo on the canvas, as the desktop's open photo is in this set")
        self.assertEqual([tokens["--bg-secondary"], tokens["--text-primary"]],
                         page.locator("#photo-facts").evaluate(PAIR), "the facts sheet")
        self.saved(page, "phone-theme-%s-photo-%s.png" % (scheme, width))
        # "1 of 6" lies over the picture on the scrim, the same in both sets: its words are the scrim's.
        self.assertEqual(WHITE, page.locator("#photo-place").evaluate("el => getComputedStyle(el).color"))

        # The slideshow (an album's or a collection's photo opens it): its words on the canvas are the set's, its
        # buttons the scrim's.
        page.evaluate("async () => (await import('./common/slideshow.js')).openSlideshow([%s], 0, {label: 'Harbour'})"
                      % ", ".join(str(n) for n in self.ids))
        show = page.locator("#slideshow")
        show.wait_for(state="visible", timeout=SETTLED_MS)
        self.assertEqual([tokens["--photo-canvas"], tokens["--text-primary"]], show.evaluate(PAIR), "the slideshow")
        self.assertEqual(WHITE, page.locator("#slideshow .slideshow-pause").evaluate("el => getComputedStyle(el).color"))
        page.wait_for_function("() => [...document.querySelectorAll('#slideshow img')].some(m => m.complete && m.naturalWidth)",
                               timeout=SETTLED_MS)
        self.saved(page, "phone-theme-%s-slideshow-%s.png" % (scheme, width))

    def test_light_chosen_in_settings_then_the_phone_page_wears_the_light_set(self):
        self.walk(self.browser_of(PHONE, light=True), "light", 390)

    def test_a_browser_that_chose_nothing_is_dark(self):
        self.walk(self.browser_of(PHONE, light=False), "dark", 390)

    def test_the_desktops_large_on_this_day_print_has_legible_words_in_light(self):
        """#5672: its caption and count are the page's words on the canvas, its buttons the scrim's."""
        for light in (True, False):
            with self.subTest(light=light):
                scheme = "light" if light else "dark"
                page = self.browser_of(DESKTOP, light=light)
                page.goto(LOCAL + "/library/?desktop=1&view=all")
                box = page.locator("#today-lightbox")
                box.wait_for(state="attached", timeout=SETTLED_MS)
                self.assertEqual(COLOURS[scheme]["--text-primary"], page.locator("#today-lightbox .today-lb-said").evaluate(
                    "el => getComputedStyle(el).color"), "the caption")
                self.assertEqual(WHITE, page.locator("#today-lightbox .today-lb-close").evaluate(
                    "el => getComputedStyle(el).color"), "a button keeps the scrim's words")

    def test_at_a_desktops_width_the_phone_page_wears_light_too(self):
        page = self.browser_of(DESKTOP, light=True)
        page.locator("#today-years .today-tile").first.wait_for(state="visible", timeout=SETTLED_MS)
        self.wears(page, "light", "Today at 1440")
        self.saved(page, "phone-theme-light-today-1440.png")


if __name__ == "__main__":
    unittest.main()
