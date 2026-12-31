"""The admin goes through Status's tabs in a real browser (V80; docs/plans/admin-redesign.md, AR1): opened, it shows Now;
the tabs go by a click and by the arrow keys, each asking for what it shows and the ones left asking nothing; reloaded on
one, it is still there, and Back leaves the page; an old bookmark opens the tab that holds its section now, a hash it does
not know opens Now; flipped between Jobs and Resources while an update is installed, it says in the tab's own head that it
was not read, stays where it is, and reads again once the new version answers. At 1440x900 and at 390x844, within the
window. What jsdom cannot see: the layout, the keyboard's focus, a reload (tests/frontend/activity-page.test.mjs holds the
states between).

Chromium (Playwright) loads this PC's pages, every request answered by the app through Flask's test client: no port, no
thread, in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each tab at each width is saved there. Fictional
names only.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
import web_client  # noqa: E402

from tagpup import launcher  # noqa: E402

LOCAL = "http://localhost:8090"
STATUS = LOCAL + "/activity/"
TABS = ["now", "jobs", "libraries", "resources", "logs"]
WIDTHS = (("desktop", DESKTOP), ("phone", PHONE))


class StatusInABrowser(unittest.TestCase):
    """A page of Chromium on Status, every request of it answered by the app of `served()`; the installed app's folder is
    the test's too, never this PC's."""

    def served(self):
        app, _home = web_client.app_for(self)
        return app

    def setUp(self):
        self.installed = tempfile.mkdtemp(prefix="installed_")
        self.addCleanup(shutil.rmtree, self.installed, True)
        installed = mock.patch.object(launcher, "default_installed", lambda: self.installed)
        installed.start()
        self.addCleanup(installed.stop)
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.client = self.served().test_client()
        self.errors, self.asked, self.updating = [], [], False

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        if where.path.startswith("/api/activity/"):
            self.asked.append(where.path.split("/")[3])
            if self.updating:   # as a server handing over to the next version refuses
                route.fulfill(status=503, content_type="application/json",
                              body=json.dumps({"success": False, "error": "TagPup is updating"}))
                return
        reply = self.client.open(where.path + ("?" + where.query if where.query else ""), base_url=LOCAL,
                                 method=route.request.method, data=route.request.post_data,
                                 headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, address, viewport):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        context.on("page", lambda page: page.on("pageerror", lambda error: self.errors.append(str(error))))
        context.route("**/*", self.answer)   # a tab the page opens is answered too
        page = context.new_page()
        page.goto(address)
        return page

    def on(self, page, tab, viewport):
        """The page shows `tab` alone, drawn, its button marked and within the window, its name in the address."""
        page.locator("#tab-%s[aria-selected=true]" % tab).wait_for(timeout=SETTLED_MS)
        page.wait_for_function("id => !document.getElementById(id).innerText.includes('Asking...')", arg="pane-" + tab,
                               timeout=SETTLED_MS)
        self.assertEqual([tab], [each for each in TABS if page.locator("#pane-" + each).is_visible()])
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], "no sideways scroll")
        for each in TABS:
            box = page.locator("#tab-" + each).bounding_box()
            self.assertTrue(box and box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"], (each, box))

    def focused(self, page):
        return page.evaluate("document.activeElement.id")

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)


class GoingThroughStatussTabs(StatusInABrowser):

    def test_by_click_by_key_reloaded_and_left_by_back(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(LOCAL + "/account", viewport)
                page.goto(STATUS)
                self.on(page, "now", viewport)
                self.assertEqual("Admin/Status", "".join(page.locator(".page-trail").inner_text().split()))
                self.look(page, "status-now-" + name)
                for tab in TABS[1:]:
                    page.locator("#tab-" + tab).click()
                    self.on(page, tab, viewport)
                    self.assertEqual(STATUS + "#" + tab, page.url)
                    self.look(page, "status-%s-%s" % (tab, name))
                for key, tab in (("ArrowRight", "now"), ("ArrowRight", "jobs"), ("ArrowLeft", "now"), ("End", "logs"),
                                 ("Home", "now"), ("ArrowRight", "jobs"), ("ArrowRight", "libraries")):
                    page.keyboard.press(key)
                    self.on(page, tab, viewport)
                    self.assertEqual("tab-" + tab, self.focused(page), key)
                self.asked.clear()
                page.reload()
                self.on(page, "libraries", viewport)
                self.assertEqual({"now", "libraries", "sync", "snapshots", "jobs", "attention"}, set(self.asked),
                                 "asked for its own tab, and what the rail counts, alone")
                page.go_back()
                self.assertEqual(LOCAL + "/account", page.url, "Back leaves the page, not its last tab")
        self.assertEqual([], self.errors)

    def test_an_old_bookmark_opens_the_tab_that_holds_it_now(self):
        for name, viewport in WIDTHS:
            for old, tab in (("needs", "now"), ("server", "now"), ("sync", "libraries"), ("snapshots", "libraries"),
                             ("timeline", "jobs"), ("no-such-tab", "now")):
                with self.subTest(width=name, bookmark=old):
                    page = self.opened(STATUS + "#" + old, viewport)
                    self.on(page, tab, viewport)
                    self.assertEqual(STATUS + "#" + tab, page.url)
                    page.context.close()
        self.assertEqual([], self.errors)

    def test_flipped_while_an_update_is_installed_it_stays_on_its_tab_and_reads_again(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                self.updating = False
                page = self.opened(STATUS + "?every=200#sync", viewport)
                self.on(page, "libraries", viewport)
                page.locator("#tab-jobs").click()
                self.on(page, "jobs", viewport)
                before = page.locator("#jobs-body").inner_text()
                self.updating = True
                for tab in ("resources", "jobs", "resources", "jobs"):
                    page.locator("#tab-" + tab).click()
                head = page.locator("#jobs-status")
                head.get_by_text("Not read since").wait_for(timeout=SETTLED_MS)
                self.assertIn("TagPup is updating", head.inner_text())
                self.assertTrue(head.get_by_role("button", name="Try again").is_visible())
                self.assertEqual(before, page.locator("#jobs-body").inner_text(), "its last answer kept")
                self.on(page, "jobs", viewport)
                self.look(page, "status-updating-" + name)
                self.updating = False
                head.get_by_role("button", name="Try again").click()
                page.wait_for_function("() => !document.getElementById('jobs-status').innerText", timeout=SETTLED_MS)
                self.on(page, "jobs", viewport)
                self.assertTrue(page.url.endswith("#jobs"), page.url)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
