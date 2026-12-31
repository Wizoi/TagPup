"""The owner goes through every page at this PC in a real browser with the browser's rules on (I114;
docs/plans/door-hardening.md, DH10): TagPup's page, the phone's, Faces, Status and each of its tabs, the workbench and the
help are each answered with auth.HARDENING (its own pages' code only, never in a frame, no address sent on, a file read
only as the type it was sent as), as at the remote doors, and the version answering, which this PC's door always tells;
and each opens, at 1440x900 and at 390x844, with nothing the policy refuses and no error of the page's own. What a
header test cannot see: whether a page still works under the policy it is sent.

Chromium (Playwright) loads this PC's pages, every request answered by the app through Flask's test client: no port, no
thread, in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each page at each width is saved there.
"""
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
from tagpup.web import auth  # noqa: E402

LOCAL = "http://localhost:8090"
#: Each page this PC's door serves, at the address its library's own redirect sends the owner to (the share's viewer is
#: answered by tests/test_a_stranger_sees_the_shared_page_in_a_browser.py).
PAGES = {"tagpup": "/library/", "phone": "/library/mobile.html", "faces": "/library/faces/", "status": "/activity/",
         "workbench": "/library/workbench/", "help": "/help"}
STATUS_TABS = ["jobs", "libraries", "resources", "logs", "now"]
WIDTHS = (("desktop", DESKTOP), ("phone", PHONE))
#: Gathers what the page's policy refused, before any of its own code runs.
REFUSALS = ("window.refused = []; document.addEventListener('securitypolicyviolation', "
            "(e) => window.refused.push(e.violatedDirective + ' ' + e.blockedURI));")


class EveryPageAtThisPC(unittest.TestCase):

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
        app, _home = web_client.app_for(self)
        self.client = app.test_client()
        self.errors = []

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        reply = self.client.open(where.path + ("?" + where.query if where.query else ""), base_url=LOCAL,
                                 method=route.request.method, data=route.request.post_data,
                                 headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, address, viewport):
        """(the page, its document's answer), once the page has loaded and stopped asking."""
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        context.add_init_script(REFUSALS)
        context.on("page", lambda page: page.on("pageerror", lambda error: self.errors.append(str(error))))
        context.on("console", lambda message: self.errors.append(message.text)
                   if message.type == "error" and "Content Security Policy" in message.text else None)
        context.route("**/*", self.answer)
        page = context.new_page()
        answer = page.goto(address, wait_until="networkidle", timeout=SETTLED_MS)
        return page, answer

    def refused(self, page):
        return page.evaluate("window.refused")

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True)

    def test_each_page_opens_under_the_browser_rules_and_is_refused_nothing(self):
        for width, viewport in WIDTHS:
            for name, path in PAGES.items():
                with self.subTest(page=name, width=width):
                    page, answer = self.opened(LOCAL + path, viewport)
                    self.assertEqual(200, answer.status)
                    told = answer.all_headers()
                    for header, value in auth.HARDENING:
                        self.assertEqual(value, told.get(header.lower()), header)
                    self.assertIn(launcher.VERSION_HEADER.lower(), told, "this PC's door tells its version")
                    self.assertEqual([], self.refused(page))
                    self.look(page, "%s-%s" % (name, width))
                    page.context.close()
        self.assertEqual([], self.errors)

    def test_status_s_tabs_each_drawn_and_refused_nothing(self):
        for width, viewport in WIDTHS:
            with self.subTest(width=width):
                page, _answer = self.opened(LOCAL + PAGES["status"], viewport)
                for tab in STATUS_TABS:
                    page.locator("#tab-" + tab).click()
                    page.locator("#tab-%s[aria-selected=true]" % tab).wait_for(timeout=SETTLED_MS)
                    page.wait_for_function("id => !document.getElementById(id).innerText.includes('Asking...')",
                                           arg="pane-" + tab, timeout=SETTLED_MS)
                    self.look(page, "status-%s-%s" % (tab, width))
                self.assertEqual([], self.refused(page))
                page.context.close()
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
