"""The open photo's header is one aligned row, in a real browser (Views; the owner's screenshot, 2026-12-20).

What the owner lives through: a photo opened from a library view shows "Back to the view", the heart, Add to collections
and the round menu, then "Original Image 5 of 7", then Delete. They sat in evenly spread slots with wide gaps and the
round menu taller than the square buttons beside it. Now the four left controls are one tight group: one top, one
height, equal gaps, no label spilling out of its button; Delete is the rightmost control; at 1190 and at 700 wide alike. A
control hidden leaves no gap (a viewer who cannot contribute has no turn buttons; the menu slot is empty until drawn).

And the photo fits the window it is opened in (#5590): Desktop view on a 390 px phone, a window at half a laptop's screen,
the narrow rule's edge at 1,000 and a wide 1440: the photo's box, its menu and its first fields lie within the window and
nothing covers them. Under 1,100 px it lies over the sidebar, the window's width less the rail; it ran past the right edge
at 390 (0 px wide) and was cut at 700. Resized across 1,100 with the photo open, it moves beside the sidebar and back.
Selection Details opened and closed twice fast ends closed with the focus on Details (#720), and a photo opened and left
twice fast ends on the grid. Two photos selected in a wide window: Selection Details' Date Taken lines up with its other
groups, one left edge and one label style (#5707: it sat 20 px further in, in a font of its own).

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
#: The owner's window, and a narrow one.
DESKTOP = {"width": 1190, "height": 800}
NARROW = {"width": 700, "height": 800}
#: Where the photo must fit (#5590): Desktop view on a phone, half a laptop's screen, the narrow rule's edge, a wide window.
FITTING = (("phone", PHONE, True), ("half", NARROW, False), ("edge", {"width": 1000, "height": 800}, False),
           ("wide", {"width": 1440, "height": 900}, False))
#: The photo's box, its menu, and the first fields of its details and their buttons.
PARTS = ("#details-panel", "#photo-menu-slot .photo-menu-button", "#input-smart-rename-one", "#btn-smart-rename-one",
         "#input-date-taken", "#input-photo-title", "#btn-save-title")
#: Each part brought into view (down, never sideways: a sideways scroll would hide a cut): its box, the window's width,
#: whether a click at its middle reaches it, and whether a box around it that hides its overflow cuts it.
WITHIN = """(selectors) => selectors.map(s => { const e = document.querySelector(s);
    if (s !== '#details-panel') e.scrollIntoView({ block: 'center' });
    for (let a = e; a; a = a.parentElement) a.scrollLeft = 0;
    const r = e.getBoundingClientRect(); const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    let cut = null;
    for (let a = e.parentElement; a && !cut; a = a.parentElement) {
        if (getComputedStyle(a).overflowX === 'visible') continue;
        const b = a.getBoundingClientRect();
        if (r.left < b.left - 1 || r.right > b.right + 1) cut = a.className || a.tagName;
    }
    return { s, left: Math.round(r.left), right: Math.round(r.right), width: r.width, window: innerWidth, cut,
             reached: !!hit && (hit === e || e.contains(hit)) }; })"""
#: Selection Details opened and closed twice, each click at once after the last (#720).
TWICE_FAST = """() => { const toggle = document.getElementById('btn-details-toggle');
    const close = document.getElementById('btn-details-close');
    toggle.click(); const r = document.getElementById('folder-selection-sidebar').getBoundingClientRect();
    close.click(); toggle.click(); close.click();
    return { left: r.left, right: r.right, window: innerWidth, open: document.getElementById('folder-selection-sidebar')
             .classList.contains('details-open'), expanded: toggle.getAttribute('aria-expanded'),
             focus: document.activeElement && document.activeElement.id }; }"""
#: A file name with no space to break at, longer than a phone is wide: it must not widen the panel.
LONG_NAME = "Ferry_crossing_at_dawn_the_whole_family_on_the_upper_deck_IMG_0001_edited_final_version.jpg"
#: The four controls at the header's left, in their order.
LEFT = ("#btn-photo-back", "#btn-photo-heart", "#btn-photo-collect", "#photo-menu-slot .photo-menu-button")
BOXES = """(selectors) => selectors.map(s => { const r = document.querySelector(s).getBoundingClientRect();
    const e = document.querySelector(s);
    return { left: r.left, right: r.right, top: r.top, height: r.height, spills: e.scrollHeight > e.clientHeight + 1 }; })"""
#: Each shown group of Selection Details: its box's edges, its label's left and font.
GROUPS = """() => [...document.querySelectorAll('#folder-selection-sidebar .detail-label')].filter(e => e.offsetParent)
    .map(e => { const g = e.parentElement.getBoundingClientRect(), r = e.getBoundingClientRect(), s = getComputedStyle(e);
        return { id: e.id || e.textContent.trim(), group: [Math.round(g.left), Math.round(g.right)], left: Math.round(r.left),
                 font: [s.fontSize, s.fontWeight] }; })"""
RIGHTMOST = """() => {
    const header = document.querySelector('.image-section > .card-header');
    const right = Math.max(...[...header.querySelectorAll('button, h3')].filter(e => e.offsetParent)
        .map(e => e.getBoundingClientRect().right));
    return { delete: document.getElementById('btn-delete-photo').getBoundingClientRect().right, right };
}"""


def tearDownModule():
    Browser.stop()


class ThePhotoHeaderIsOneAlignedRowInABrowser(unittest.TestCase):

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.photo = self.vl.photo("Ferry", LONG_NAME, real=True)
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

    def assert_within(self, page, name):
        for part in page.evaluate(WITHIN, list(PARTS)):
            self.assertGreater(part["width"], 0, "%s: %r" % (name, part))
            self.assertGreaterEqual(part["left"], 0, "%s: %r" % (name, part))
            self.assertLessEqual(part["right"], part["window"], "%s: past the window's edge, %r" % (name, part))
            self.assertIsNone(part["cut"], "%s: cut by a box around it, %r" % (name, part))
            self.assertTrue(part["reached"], "%s: covered, %r" % (name, part))

    def test_the_photo_fits_the_window_and_the_panels_keep_their_turns(self):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        for name, viewport, phone in FITTING:
            page = self.opened(viewport, phone, "light")
            if folder:
                page.screenshot(path=os.path.join(folder, "photo-page-%s.png" % name))
            self.assert_within(page, name)
            if name == "edge":   # resized across the rule's 1,100 px with the photo open: beside the sidebar, then over it
                for width, beside in ((1100, True), (1099, False), (1000, False)):
                    page.set_viewport_size({"width": width, "height": 800})
                    self.assert_within(page, "%s at %d" % (name, width))
                    left = page.evaluate("() => [document.getElementById('details-panel').getBoundingClientRect().left,"
                                         " document.querySelector('.sidebar').getBoundingClientRect().right]")
                    self.assertEqual(beside, left[0] >= left[1], "%s at %d: beside the sidebar %s, %r" % (name, width, beside, left))
                    # what the photo lies over is out of the Tab order: focus finds nothing there (user action: Tab past the last field)
                    reached = page.evaluate("() => { const box = document.getElementById('library-search-words'); box.focus();"
                                            " return document.activeElement === box; }")
                    self.assertEqual(beside, reached, "%s at %d: the covered search box takes focus %s" % (name, width, reached))
            if name == "wide":
                continue   # no Details button and no panel to open: Selection Details sits beside the grid
            page.locator("#btn-photo-back").click()
            page.locator("#btn-details-toggle").wait_for(state="visible", timeout=SETTLED_MS)
            said = page.evaluate(TWICE_FAST)
            self.assertGreaterEqual(said["left"], 0, "%s: Selection Details opened within the window, %r" % (name, said))
            self.assertLessEqual(said["right"], said["window"], "%s: %r" % (name, said))
            self.assertEqual((False, "false", "btn-details-toggle"), (said["open"], said["expanded"], said["focus"]),
                             "%s: closed, with the focus on Details, %r" % (name, said))
            self.assertTrue(page.evaluate("() => { const box = document.getElementById('library-search-words'); box.focus();"
                                          " return document.activeElement === box; }"),
                            "%s: Back to the view gives the sidebar its Tab stops again" % name)
            if folder:
                page.screenshot(path=os.path.join(folder, "grid-page-%s.png" % name))
            card = page.locator('#thumbnails-grid [data-id="%d"] .btn-thumbnail-detail' % self.photo)
            for _ in range(2):   # a photo opened and left twice fast
                card.dispatch_event("click")
                page.locator("#btn-photo-back").click()
            page.locator("#thumbnails-grid").wait_for(state="visible", timeout=SETTLED_MS)
            self.assertTrue(page.locator("#panel-content").is_hidden(), "%s: left on the grid" % name)

    def test_selection_details_date_taken_lines_up_with_its_other_groups(self):
        second = self.vl.photo("Ferry", "IMG_0002.jpg", real=True)
        context = self.browser.new_context(viewport={"width": 1440, "height": 900})
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto("%s/library/?view=all" % LOCAL)
        for photo, keys in ((self.photo, []), (second, ["Shift"])):
            card = page.locator('#thumbnails-grid [data-id="%d"]' % photo)
            card.wait_for(timeout=SETTLED_MS)
            card.click(modifiers=keys)
        page.locator("#selection-date-group").wait_for(state="visible", timeout=SETTLED_MS)
        groups = page.evaluate(GROUPS)
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.locator("#folder-selection-sidebar").screenshot(path=os.path.join(folder, "selection-details.png"))
        self.assertIn("selection-date-label", [g["id"] for g in groups], groups)
        self.assertGreater(len(groups), 1, "another group to line up with, %r" % groups)
        self.assertEqual(1, len({tuple(g["group"]) for g in groups}), "one box edge for every group, %r" % groups)
        self.assertEqual(1, len({g["left"] for g in groups}), "one left edge for every label, %r" % groups)
        self.assertEqual(1, len({tuple(g["font"]) for g in groups}), "one label style, %r" % groups)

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
