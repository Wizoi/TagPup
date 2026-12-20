"""The Status page's Resources section in a real browser (I55; docs/plans/resource-health.md, RH8): after the phone says
"no longer connected", the owner opens Status and sees the Tcpip mark beside TagPup's flat socket line, the graphs, the
marks and the limits in force laid out within the window at 1440x900 and at 390x844, in the dark set and the light one.
What jsdom cannot see: the stylesheets' layout and the SVG drawn (tests/frontend/resources-tab.test.mjs holds the
states between).

Chromium (Playwright) loads this PC's pages, every request answered by the app through Flask's test client: no port, no
thread. A week of records written as the writers write them (tagpup.resource_records.Writer), in a home of its own. With
TAGPUP_SCREENSHOTS naming a folder, each width and set is saved there. Fictional names only.
"""
import datetime
import json
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from test_a_week_of_resource_records_on_the_status_page import (INDEX, NEW_SERVER, RUN, SERVER, Clock,  # noqa: E402
                                                                exhaustion, sample)
import web_client  # noqa: E402

from tagpup import resource_records  # noqa: E402
from tagpup.core import resources  # noqa: E402
from tagpup.resource_records import KILL, SAMPLE, Writer  # noqa: E402

LOCAL = "http://localhost:8090"
TCP = '#resources-body .rs-graph[data-figure="tcp"]'


def tearDownModule():
    Browser.stop()


class TheResourcesTabInABrowser(unittest.TestCase):

    def setUp(self):
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        app, _home = web_client.app_for(self)
        self.client = app.test_client()
        self.errors = []
        clock = Clock(datetime.datetime.now().astimezone().replace(microsecond=0) - datetime.timedelta(days=6, hours=20),
                      step=30 * 60)
        with mock.patch.object(resource_records, "datetime", clock.module):
            server, run = Writer(resources.PROD, "8090"), Writer(resources.TEST, "run")
            for hour in range(6 * 48):
                sample(server, handles=814 + (hour % 7))
                if hour % 48 == 20:
                    sample(run, tree=dict(RUN, pid=5000 + hour), tcp={}, listening=[], children=11, handles=2985)
                if hour % 48 == 40:
                    Writer(resources.DEV, "sweep").write(SAMPLE, children=hour % 3, kept=1, said=None)
                if hour == 230:
                    server.write(KILL, tree=INDEX, limit="handles", value=41000, ceiling=40000, ended=[4242],
                                 asked_to_stop_first=True, said="The index child held 41000 handles, past 40000: stopped.")
            newer = Writer(resources.PROD, "8090")
            for _ in range(4):
                sample(newer, tree=NEW_SERVER)
                sample(server, tree=SERVER)
            exhaustion(server)
            sample(newer, tree=NEW_SERVER)
        with open(os.path.join(resource_records.folder(), resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
            json.dump({"tcp_held": 3000}, handle)

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, viewport, theme):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        if theme == "light":
            context.add_cookies([{"name": "tagpup-theme", "value": "light", "url": LOCAL}])
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.route("**/*", self.answer)
        page.goto(LOCAL + "/activity/")
        page.locator("#resources summary").click()   # folded until opened, as the owner finds it
        page.locator(TCP + " line.rs-mark-exhaustion").wait_for(state="attached", timeout=SETTLED_MS)
        return page

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:   # the section on the whole page, so the header kept at the top covers none of it
            box = page.evaluate("(() => { const r = document.getElementById('resources').getBoundingClientRect(); "
                                "return {x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height}; })()")
            page.screenshot(path=os.path.join(folder, name + ".png"), full_page=True, clip=box)

    def test_the_tcpip_mark_beside_a_flat_socket_line_at_either_width_in_either_set(self):
        for name, viewport in (("desktop", DESKTOP), ("phone", PHONE)):
            for theme in ("dark", "light"):
                with self.subTest(width=name, theme=theme):
                    page = self.opened(viewport, theme)
                    graph = page.locator(TCP + " svg")
                    graph.scroll_into_view_if_needed()
                    box = graph.bounding_box()
                    self.assertTrue(box and box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"]
                                    and box["height"] > 50, box)
                    mark = page.locator(TCP + " line.rs-mark-exhaustion").bounding_box()
                    self.assertTrue(mark and box["x"] <= mark["x"] <= box["x"] + box["width"], (mark, box))
                    self.assertGreater(page.locator(TCP + " path.rs-layer-prod").first.bounding_box()["width"], box["width"] / 2,
                                       "the server's line runs across the week")
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"],
                                         "no sideways scroll of the page")
                    self.assertEqual(7, page.locator("#resources-body .rs-graph").count())
                    stroke = page.evaluate("getComputedStyle(document.querySelector('%s path.rs-layer-prod')).stroke"
                                           % TCP)
                    self.assertNotIn(stroke, ("none", ""), "a line in the theme's colour")
                    cell = page.locator('#resources-body tr[data-limit="tcp_held"] td.rs-from-file').first
                    cell.scroll_into_view_if_needed()
                    self.assertIn("from the file", cell.inner_text())
                    self.look(page, "resources-%s-%s" % (name, theme))
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
