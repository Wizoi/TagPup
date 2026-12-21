"""The open photo's header is one aligned row, in a real browser (Views; the owner's screenshot, 2026-12-20).

What the owner lives through: a photo opened from a library view shows "Back to the view", the heart, Add to collections
and the round menu, then "Original Image 5 of 7", then Delete. They sat in evenly spread slots with wide gaps and the
round menu taller than the square buttons beside it. Now the four left controls are one tight group: one top, one
height, equal gaps, no label spilling out of its button; Delete is the rightmost control; at 1190 and at 700 wide alike. A
control hidden leaves no gap (a viewer who cannot contribute has no turn buttons; the menu slot is empty until drawn).

Chromium (Playwright), every request answered by the app through Flask's test client (no port, no thread), a real JPEG
recorded as the indexer records a read, in a home of the test's own. With TAGPUP_SCREENSHOTS naming a folder, each width
is saved there. Fictional names only.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import PHONE, SETTLED_MS, Browser  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

LOCAL = "http://localhost:8090"
#: The owner's window, and a narrow one: the Desktop view at 390 leaves its photo panel 48 px (B-1), so the phone is a screenshot only.
DESKTOP = {"width": 1190, "height": 800}
NARROW = {"width": 700, "height": 800}
#: The four controls at the header's left, in their order.
LEFT = ("#btn-photo-back", "#btn-photo-heart", "#btn-photo-collect", "#photo-menu-slot .photo-menu-button")
BOXES = """(selectors) => selectors.map(s => { const r = document.querySelector(s).getBoundingClientRect();
    const e = document.querySelector(s);
    return { left: r.left, right: r.right, top: r.top, height: r.height, spills: e.scrollHeight > e.clientHeight + 1 }; })"""
RIGHTMOST = """() => {
    const header = document.querySelector('.image-section > .card-header');
    const right = Math.max(...[...header.querySelectorAll('button, h3')].filter(e => e.offsetParent)
        .map(e => e.getBoundingClientRect().right));
    return { delete: document.getElementById('btn-delete-photo').getBoundingClientRect().right, right };
}"""


class ThePhotoHeaderIsOneAlignedRowInABrowser(unittest.TestCase):

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.photo = self.vl.photo("Ferry", "IMG_0001.jpg", real=True)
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
        if route.request.method == "POST":
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, viewport, phone, theme):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone,
                                           color_scheme=theme)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto("%s/library/?%sview=all" % (LOCAL, "desktop=1&" if phone else ""))
        card = page.locator('#thumbnails-grid [data-id="%d"]' % self.photo)
        card.wait_for(timeout=SETTLED_MS)
        card.locator(".btn-thumbnail-detail").dispatch_event("click")
        page.locator("#photo-menu-slot .photo-menu-button").wait_for(state="visible", timeout=SETTLED_MS)
        page.locator("#btn-photo-heart").wait_for(state="visible", timeout=SETTLED_MS)
        return page

    def test_back_heart_collections_and_menu_are_one_tight_group_and_delete_is_rightmost(self):
        for width, viewport, phone in (("desktop", DESKTOP, False), ("narrow", NARROW, False)):
            for theme in ("light", "dark"):
                page = self.opened(viewport, phone, theme)
                name = "%s %s" % (width, theme)
                boxes = page.evaluate(BOXES, list(LEFT))
                folder = os.environ.get("TAGPUP_SCREENSHOTS")
                if folder and theme == "light":
                    page.screenshot(path=os.path.join(folder, "photo-page-%s.png" % width))
                self.assertEqual(1, len({round(b["top"]) for b in boxes}), "%s: one top, %r" % (name, boxes))
                self.assertEqual(1, len({round(b["height"]) for b in boxes}), "%s: one height, %r" % (name, boxes))
                self.assertFalse(any(b["spills"] for b in boxes), "%s: a label spills out of its button, %r" % (name, boxes))
                gaps = [boxes[i + 1]["left"] - boxes[i]["right"] for i in range(3)]
                self.assertLessEqual(max(gaps) - min(gaps), 2, "%s: equal gaps, %r" % (name, gaps))
                self.assertLess(max(gaps), 16, "%s: a tight group, %r" % (name, gaps))
                edge = page.evaluate(RIGHTMOST) if width == "desktop" else {"delete": 0, "right": 0}   # a narrow row wraps
                self.assertGreaterEqual(edge["delete"], edge["right"] - 1, "%s: Delete is the rightmost, %r" % (name, edge))
                if theme == "light":
                    folder = os.environ.get("TAGPUP_SCREENSHOTS")
                    if folder:
                        page.locator(".image-section > .card-header").screenshot(
                            path=os.path.join(folder, "photo-header-%s.png" % width))

    def test_the_phone_width_is_saved_for_the_owner_to_look_at(self):
        page = self.opened(PHONE, True, "light")
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, "photo-page-phone.png"), full_page=True)

    def test_a_viewer_without_contribute_loses_the_turn_buttons_and_the_group_stays_tight(self):
        page = self.opened(DESKTOP, False, "light")
        page.evaluate("() => document.querySelector('.rotation-buttons').hidden = true")
        page.add_style_tag(content=".rotation-buttons { display: none !important; }")
        boxes = page.evaluate(BOXES, list(LEFT))
        gaps = [boxes[i + 1]["left"] - boxes[i]["right"] for i in range(3)]
        self.assertEqual(1, len({round(b["height"]) for b in boxes}), boxes)
        self.assertLessEqual(max(gaps) - min(gaps), 2, gaps)
        edge = page.evaluate(RIGHTMOST)
        self.assertGreaterEqual(edge["delete"], edge["right"] - 1, edge)


if __name__ == "__main__":
    unittest.main()
