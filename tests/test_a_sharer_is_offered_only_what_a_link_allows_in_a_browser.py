"""A sharer's Share sheet in a real browser offers only what her link may be (Integration, I105;
docs/plans/door-hardening.md, DV5).

On a desktop (1440 x 900) and a phone (390 x 844), at the public address: Wren, a viewer the admin allows to share,
opens Share on her collection. How long offers no Never, and the passcode's label says past how many photos it is
needed and the most a link holds, and it says how many live links one person has at most; Make link then makes it. No page runs off the side of the screen.

PublicLinks' library; Flask's test client answers the page as Wren's session. Fictional names. With
TAGPUP_SCREENSHOTS naming a folder, each width's sheet is saved there.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_a_stranger_opens_a_public_link as links  # noqa: E402 -- its fixture, none of its tests run here
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_the_remote_door import REMOTE  # noqa: E402

HOST = urlsplit(REMOTE).hostname


class ASharerIsOfferedOnlyWhatALinkAllows(links.PublicLinks):
    def setUp(self):
        super().setUp()
        self.assertEqual(200, links.WhoMakesALink.allow(self, "wren", True)[0])
        kites = self.made(self.wren, "Kites")
        self.post(self.wren, "/add", {"id": kites, "photos": [self.ids["Garden/rose.jpg"]]})
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != HOST:
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        if route.request.method == "POST":
            reply = self.wren.post(asked, base_url=REMOTE, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = self.wren.get(asked, base_url=REMOTE, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def shares(self, viewport, phone, label):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)

        def press(where, **named):
            target = page.locator(where, **named).first
            (target.tap if phone else target.click)(timeout=SETTLED_MS)

        if phone:
            page.goto(REMOTE + "/library/mobile.html")
            press("button", has_text="Collections")
            press("button", has_text="Kites")
            press("#collections-share")
        else:
            page.goto(REMOTE + "/library/#collections")
            press("#collections-page .recent-card button", has_text="Share")
        sheet = page.locator(".share-sheet")
        public = page.locator(".members-sheet button", has_text="Public link...")
        public.or_(sheet).first.wait_for(timeout=SETTLED_MS)
        if public.count():
            press(".members-sheet button", has_text="Public link...")
        sheet.locator("select").wait_for(timeout=SETTLED_MS)
        self.assertEqual(["1 day", "7 days", "30 days"], sheet.locator("select option").all_text_contents())
        self.assertIn("Passcode (6 characters or more, optional up to 100 photos, needed past that, 500 at most)",
                      sheet.inner_text())
        self.assertIn("You can have 10 live links at once.", sheet.inner_text())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"])
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, label + "-sharer-sheet.png"))
        press(".share-sheet button", has_text="Make link")
        page.locator(".share-address").wait_for(timeout=SETTLED_MS)

    def test_on_the_desktop(self):
        self.shares(DESKTOP, False, "desktop")

    def test_on_a_phone(self):
        self.shares(PHONE, True, "phone")


if __name__ == "__main__":
    unittest.main()
