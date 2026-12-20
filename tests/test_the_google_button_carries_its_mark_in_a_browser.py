"""The sign-in page's Continue with Google button carries Google's "G" in a real browser (Integration; owner, 2026-12-19).

What jsdom cannot see: the mark is an image the signed-out stranger's browser must load from the public door, left of the
label, on a white chip. With Google set the button shows the loaded "G" and its label unchanged; with Google not set
there is no button and no mark. Chromium (Playwright) loads the page, every request answered by the remote door through
Flask's test client: no port, no thread. Each in a home of its own; fictional names and example.org only.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_signing_in_with_google import HOST, NAME, REMOTE, GoogleDoor  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402


def tearDownModule():
    Browser.stop()


class TheGoogleButtonInABrowser(GoogleDoor):
    def setUp(self):
        super().setUp()
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.client = self.app().test_client()

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != HOST:
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        reply = self.client.get(asked, base_url=REMOTE, headers={"Cookie": route.request.headers.get("cookie", "")})
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def page(self, viewport):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto(REMOTE + "/signin")
        return page

    def test_with_google_set_the_button_shows_the_g_and_its_label(self):
        for viewport in (DESKTOP, PHONE):
            page = self.page(viewport)
            page.locator(".signin-provider").wait_for(timeout=SETTLED_MS)
            mark = page.locator(".signin-provider img")
            page.wait_for_function("document.querySelector('.signin-provider img').complete", timeout=SETTLED_MS)
            self.assertGreater(mark.evaluate("image => image.naturalWidth"), 0, "the G loaded for a signed-out browser")
            self.assertEqual("", mark.get_attribute("alt"))
            self.assertEqual("Continue with Google", page.locator(".signin-provider").text_content())
            button, image = page.locator(".signin-provider").bounding_box(), mark.bounding_box()
            self.assertLess(image["x"], button["x"] + button["width"] / 2, "the mark is left of the label")
            self.assertGreaterEqual(image["width"], 18)
            scratch = os.environ.get("TAGPUP_SHOTS")
            if scratch:
                page.screenshot(path=os.path.join(scratch, "google-%d.png" % viewport["width"]))

    def test_with_google_not_set_there_is_no_button_and_no_mark(self):
        removed = self.this_pc().post("/api/accounts/sign-in-providers/remove", base_url="http://localhost",
                                      json={"provider": "google"})
        self.assertEqual(1, removed.get_json()["changed"])
        self.assertEqual([], self.client.get("/api/signin/providers", base_url=REMOTE).get_json()["providers"])
        page = self.page(DESKTOP)
        page.locator("#signin-form, form").first.wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(300)
        self.assertEqual(0, page.locator(".signin-provider").count())
        self.assertEqual(0, page.locator(".signin-provider-mark").count())


del GoogleDoor, NAME  # the imports are the harness, not tests of this file

if __name__ == "__main__":
    unittest.main()
