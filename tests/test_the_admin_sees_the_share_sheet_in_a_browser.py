"""The admin's Share sheet in a real browser (Integration, I36; docs/plans/public-share-links.md): what jsdom cannot see,
because it applies no stylesheet. A live link's sheet shows the public door's address with its QR code and "Scan to
open": 200 px square on a desktop; on the phone's page the sheet is framed over the page within the screen (it lay
unframed under the tabs: the phone's page does not load the desktop's .modal-overlay), its QR code as wide as the sheet
and 240 px at the least, so one phone held up is scanned by another. Chromium (Playwright) loads this PC's pages, every
request answered by the app through Flask's test client: no port, no thread. Each in a home of its own; fictional names.
"""
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser, InABrowser  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

#: The public door's name the sheet's address is made of.
PUBLIC_NAME = "tagpup.harbour-lane.example.org"


def tearDownModule():
    Browser.stop()


class TheAdminSeesTheShareSheetInABrowser(InABrowser):
    def setUp(self):
        super().setUp()
        # After the home: a home of its own names no door (tagpup.config.own_home_environment).
        patched = mock.patch.dict(os.environ, {"TAGPUP_PUBLIC_HOST": PUBLIC_NAME})
        patched.start()
        self.addCleanup(patched.stop)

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

    def here(self, path, viewport, phone=False):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer_here)
        page.goto(LOCAL + path)
        return page

    def sheet_shown(self, page):
        page.locator(".share-qr svg").wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(300)   # the overlay's fade
        self.assertEqual("Scan to open", page.locator(".share-qr figcaption").text_content())
        self.assertEqual(self.address, page.locator(".share-address").input_value())
        return page.locator(".share-qr svg").bounding_box(), page.locator(".share-sheet .modal-container").bounding_box()

    def test_the_desktop_sheet_shows_the_address_with_a_200_px_qr_code(self):
        _token, made = self.link(title="Beach days")
        self.address = made["address"]
        self.assertEqual("https://%s/s/" % PUBLIC_NAME, self.address[:-43])
        page = self.here("/library/#collections", DESKTOP)
        page.locator("#collections-page .recent-card button", has_text="Share").first.click()
        page.locator(".members-sheet button", has_text="Public link...").click()   # Share with family first
        code, _sheet = self.sheet_shown(page)
        self.assertEqual((200, 200), (round(code["width"]), round(code["height"])))

    def test_the_phone_sheet_is_framed_within_the_screen_its_qr_code_as_wide_as_it_allows(self):
        _token, made = self.link(title="Beach days")
        self.address = made["address"]
        page = self.here("/library/mobile.html", PHONE, phone=True)
        page.locator("button", has_text="Collections").first.click()
        page.locator("button", has_text="Beach").first.click()
        page.locator("#collections-share").click()
        page.locator(".members-sheet button", has_text="Public link...").click()
        code, sheet = self.sheet_shown(page)
        self.assertEqual("fixed", page.locator(".share-sheet").evaluate("e => getComputedStyle(e).position"),
                         "the sheet framed over the page, not laid under the tabs")
        self.assertTrue(sheet["x"] >= 0 and sheet["y"] >= 0 and sheet["x"] + sheet["width"] <= PHONE["width"]
                        and sheet["y"] + sheet["height"] <= PHONE["height"], sheet)
        self.assertGreaterEqual(code["width"], 240)
        self.assertGreater(code["width"], sheet["width"] - 60, "as wide as the sheet allows")
        self.assertAlmostEqual(code["width"], code["height"], delta=1)


if __name__ == "__main__":
    unittest.main()
