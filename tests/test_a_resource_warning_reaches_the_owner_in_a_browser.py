"""A resource warning reaches the owner in a real browser (I55; docs/plans/resource-health.md, RH7): when a test run
leaks, Admin's overview shows each warning with Dismiss, laid out within the window at either width, and a dismissed one
is gone after a reload. The overview is the one place a warning shows (docs/plans/admin-redesign.md). What jsdom cannot
see: the stylesheets' layout (tests/frontend/resource-warnings.test.mjs holds the states between).

Chromium (Playwright) loads this PC's pages, every request answered by the app through Flask's test client: no port, no
thread. Records written as the writers write them (tagpup.resource_records.Writer), in a home of its own. With
TAGPUP_SCREENSHOTS naming a folder, each page at each width is saved there. Fictional names only.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
import web_client  # noqa: E402

from tagpup.core import resources  # noqa: E402
from tagpup.resource_records import KILL, LEAK, SAMPLE, Writer  # noqa: E402

LOCAL = "http://localhost:8090"
OVERVIEW = "/library/workbench/#admin"
WARNING = '.admin-item[data-key^="resource:"]'


class AResourceWarningInABrowser(unittest.TestCase):

    def setUp(self):
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        app, _home = web_client.app_for(self)
        self.client = app.test_client()
        self.errors = []
        server = Writer(resources.PROD, "8090")
        server.write(SAMPLE, tree={"pid": 4100, "what": "server"}, said=None)
        server.write(KILL, tree={"pid": 4242, "what": "python"}, limit="handles", value=24000, ceiling=20000,
                     ended=[4242], asked_to_stop_first=True, said="The index child held 24000 handles, past 20000: stopped.")
        Writer(resources.DEV, "sweep").write(  # as the session sweep ends an orphan shell (resource_watch.sweep)
            KILL, tree={"pid": 6100, "what": "sleep"}, limit="seconds", value=4000, ceiling=3600, ended=[6100],
            asked_to_stop_first=False, said="An orphan shell (sleep) under the checkout: ended with its tree.")
        Writer(resources.TEST, "run").write(  # a test file's leak (tools/run_tests.py): not told, owner 2026-12-25
            LEAK, tree={"pid": 5100, "what": "tests.test_ferry_pier", "started": 1200.0}, left=[5101], listening=[8123],
            said="tests.test_ferry_pier ended (code 1) leaving 1 process(es) of its own running: 5101, listening on 8123")

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        if route.request.method == "POST":
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, path, viewport):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.route("**/*", self.answer)
        page.goto(LOCAL + path)
        return page

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"))

    def within(self, page, selector, viewport, name):
        box = page.locator(selector).first.bounding_box()
        self.assertTrue(box and box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= viewport["width"]
                        and box["y"] + box["height"] <= viewport["height"], (name, box))

    def test_the_overview_shows_each_warning_and_dismisses_one_for_good(self):
        for name, viewport in (("desktop", DESKTOP), ("phone", PHONE)):
            page = self.opened(OVERVIEW, viewport)
            page.locator(WARNING).first.wait_for(timeout=SETTLED_MS)
            self.assertEqual(2 if name == "desktop" else 1, page.locator(WARNING).count(), name)
            page.locator(WARNING).first.scroll_into_view_if_needed()
            self.within(page, WARNING + " button", viewport, name)
            self.look(page, "resource-warnings-overview-" + name)
            if name == "desktop":
                page.locator(WARNING + " button").first.click()
                page.wait_for_function("() => document.querySelectorAll('%s').length === 1" % WARNING.replace("'", "\\'"),
                                       timeout=SETTLED_MS)
        page = self.opened(OVERVIEW, DESKTOP)
        page.locator(WARNING).first.wait_for(timeout=SETTLED_MS)
        self.assertEqual(1, page.locator(WARNING).count(), "the dismissed one stays gone after a reload")
        page.goto(LOCAL + "/activity/#resources")
        page.locator("#resources-layers button[data-layer=\"test\"]").click(timeout=SETTLED_MS)
        page.get_by_text("Marked on the time line").wait_for(timeout=SETTLED_MS)
        self.assertIn("tests.test_ferry_pier", page.locator(".rs-marks").inner_text(), "the leak is still marked there")
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
