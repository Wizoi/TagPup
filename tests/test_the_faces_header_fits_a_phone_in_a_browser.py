"""The admin opens the Faces page on a phone and its header is whole (V83; finding 5780): at 390x844 the library picker,
each task tab with its count, the Show Matched switch (when shown) and the review button overlap none another, each lies
inside the window's width, the document does not scroll sideways and the panes under the header still reach the bottom
of the window; at 1440x900 the header stays one row. What jsdom cannot see: the layout.

Chromium (Playwright) loads the page, every request answered by the app through Flask's test client: no port, no
thread, in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each width is saved there. Fictional names only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_going_through_status_s_tabs_in_a_browser import LOCAL, WIDTHS, StatusInABrowser  # noqa: E402

from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402

FACES = LOCAL + "/library/faces/"

#: What the header holds that can be seen: the picker, each task tab, the switch and the review button and its notice.
PARTS = "#chrome .chrome-pill-button, #task-tabs .task-tab, #show-matched-container, #btn-review, #review-notice"


class TheFacesHeaderFitsAPhone(StatusInABrowser):

    def parts(self, page):
        return page.eval_on_selector_all(
            PARTS, "all => all.filter(e => e.getClientRects().length).map(e => {"
                   " const b = e.getBoundingClientRect();"
                   " return {name: e.id || e.className, x: b.x, y: b.y, w: b.width, h: b.height}; })")

    def test_nothing_in_the_header_overlaps_another_or_leaves_the_window(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(FACES, viewport)
                page.locator("#task-tabs .task-tab").first.wait_for(timeout=SETTLED_MS)
                page.wait_for_load_state("networkidle")
                parts = self.parts(page)
                self.assertGreaterEqual(len(parts), 4, parts)
                for one in parts:
                    self.assertGreaterEqual(one["x"], 0, one)
                    self.assertLessEqual(one["x"] + one["w"], viewport["width"], one)
                for at, one in enumerate(parts):
                    for other in parts[at + 1:]:
                        across = min(one["x"] + one["w"], other["x"] + other["w"]) - max(one["x"], other["x"])
                        down = min(one["y"] + one["h"], other["y"] + other["h"]) - max(one["y"], other["y"])
                        self.assertFalse(across > 1 and down > 1, "%s overlaps %s" % (one, other))
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"])
                header = page.locator("#chrome").bounding_box()
                content = page.locator(".app-content").bounding_box()
                self.assertAlmostEqual(header["y"] + header["height"], content["y"], delta=1)
                self.assertAlmostEqual(content["y"] + content["height"], viewport["height"], delta=1,
                                       msg="the panes fill the rest of the window")
                if name == "desktop":
                    self.assertLess(header["height"], 60, "one row")
                folder = os.environ.get("TAGPUP_SCREENSHOTS")
                if folder:
                    page.screenshot(path=os.path.join(folder, "faces-header-%s.png" % name))
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
