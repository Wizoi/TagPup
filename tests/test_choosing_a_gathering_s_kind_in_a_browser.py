"""The owner chooses a new gathering's kind in a real browser (Views, V74; docs/plans/gather-redesign.md, Y11; DECISIONS
2026-12-19, "A NEW GATHERING'S KIND IS CHOSEN FROM THREE CARDS, EACH WITH ITS ICON"): what jsdom cannot see, because it
applies no stylesheet and draws no sprite. The Name step shows three kind cards, each with its icon drawn (its symbol in
the sprite, its pixels not one colour: a name missing from icons.svg is a blank square); side by side at 1440x900 and
stacked at 390x844, the phone's Desktop view, none wider than the screen and no card's words outside it. Taps between the
cards in quick succession leave one chosen, the last; Next goes on with that kind: a backfill made and opened, its head
marked a backfill. Chromium (Playwright) loads this PC's page, every request answered by the app through Flask's test
client: no port, no thread. Each in a home of its own; fictional names only. With TAGPUP_TEST_SCREENSHOTS naming a
folder, each width's Name step is saved there to be looked at.
"""
import io
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from PIL import Image  # noqa: E402

from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.web import app as web  # noqa: E402

LOCAL = "http://localhost:8090"
KINDS = ["new", "have", "backfill"]

#: The right edge of the Name step and of each field and button it shows, beyond the screen's: none, each 0.
BEYOND = """width => [document.getElementById('gather-name'), ...document.querySelectorAll('#gather-name input, #gather-name button')]
    .filter(each => each.getBoundingClientRect().width).map(each => Math.max(0, Math.round(each.getBoundingClientRect().right - width)))"""

#: Each card's icon: its symbol's name, whether the served sprite holds it, and how many colours its pixels hold.
ICONS = """cards => Promise.all(cards.map(async (card) => {
    const use = card.querySelector('svg use');
    const href = use.getAttribute('href');
    const sprite = await (await fetch(new URL(href, document.baseURI))).text();
    const name = href.split('#')[1];
    return { name, held: Boolean(new DOMParser().parseFromString(sprite, 'image/svg+xml').getElementById(name)) };
}))"""


class TheOwnerChoosesAGatheringsKindInABrowser(unittest.TestCase):
    def setUp(self):
        self.vl = ViewLibrary(self, "harbour")
        self.enterContext(accounts.cheap_hashing_for_tests())
        accounts.make_first_admin(accounts.file_in(self.vl.home.data), "warden", "Ada Warden", "a long meadow walk")
        made = web.create_app(startup=self.vl.library, runtime=Runtime())
        made.testing = True
        self.client = made.test_client()
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def answer(self, route):
        """This PC's page: every request answered by the app, as from this PC."""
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

    def name_step(self, viewport, phone=False):
        """The rail's Gather: a new gathering's Name step, on a phone by its Desktop view."""
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto(LOCAL + "/harbour/?view=gathering" + ("&desktop=1" if phone else ""))
        page.locator(".gather-kind-card").nth(2).wait_for(timeout=SETTLED_MS)
        page.wait_for_function("() => [...document.querySelectorAll('.gather-kind-card svg')]"
                               ".every(svg => svg.getBoundingClientRect().width)",
                               timeout=SETTLED_MS)
        page.wait_for_timeout(200)   # the sprite drawn into the icons
        return page

    def look(self, page, width):
        folder = os.environ.get("TAGPUP_TEST_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, "kind-cards-%s.png" % width))

    def cards_shown_whole(self, page, viewport):
        """The three cards' boxes, each holding its icon drawn and its words, none wider than the screen."""
        cards = page.locator(".gather-kind-card")
        self.assertEqual(KINDS, [cards.nth(at).get_attribute("data-kind") for at in range(cards.count())])
        self.assertEqual([{"name": "folder-new", "held": True}, {"name": "folder", "held": True},
                          {"name": "calendar-back", "held": True}], cards.evaluate_all(ICONS), "each icon's symbol in the sprite")
        boxes = []
        for at in range(3):
            card = cards.nth(at)
            box = card.bounding_box()
            self.assertTrue(box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"], (KINDS[at], box))
            glyph = card.locator("svg")
            drawn = glyph.bounding_box()
            self.assertTrue(drawn["width"] >= 16 and drawn["height"] >= 16, (KINDS[at], drawn))
            colours = Image.open(io.BytesIO(glyph.screenshot())).convert("RGB").getcolors(maxcolors=4096)
            self.assertTrue(colours is None or len(colours) > 1, "%s's icon is drawn, not a blank square" % KINDS[at])
            for words in (".gather-card-name", ".gather-card-text"):
                inner = card.locator(words).bounding_box()
                self.assertTrue(inner["x"] >= box["x"] and inner["x"] + inner["width"] <= box["x"] + box["width"] + 0.5
                                and inner["y"] + inner["height"] <= box["y"] + box["height"] + 0.5, (KINDS[at], words, inner, box))
            self.assertFalse(card.evaluate("c => c.scrollWidth > c.clientWidth"), "%s's words fit its card" % KINDS[at])
            boxes.append(box)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], "no sideways scroll")
        self.assertEqual(set(), set(page.evaluate(BEYOND, viewport["width"])) - {0}, "the step and its fields within the screen")
        return boxes

    def chosen(self, page):
        cards = page.locator(".gather-kind-card")
        return [cards.nth(at).get_attribute("data-kind") for at in range(3)
                if cards.nth(at).get_attribute("aria-checked") == "true"]

    def goes_on_as_a_backfill(self, page):
        """Next with the backfill chosen: one gathering made, a backfill, opened with its kind marked."""
        page.locator(".gather-name-input[aria-label='From']").fill("2026-11-22")
        page.locator(".gather-name-input[aria-label='To']").fill("2026-11-23")
        page.locator("button", has_text="Next: select photos").click()
        page.wait_for_function("() => new URLSearchParams(location.search).get('value')", timeout=SETTLED_MS)
        made = self.client.get("/harbour/api/gather", base_url=LOCAL).get_json()["gatherings"]
        self.assertEqual([(None, None)], [(g["folder_name"], g.get("planned")) for g in made], "one gathering, a backfill")
        self.assertEqual(str(made[0]["id"]), page.evaluate("new URLSearchParams(location.search).get('value')"))

    def test_on_the_desktop_the_cards_stand_side_by_side_and_the_last_pressed_goes_on(self):
        page = self.name_step(DESKTOP)
        self.assertEqual(["new"], self.chosen(page), "A new folder chosen first")
        self.look(page, "desktop")
        boxes = self.cards_shown_whole(page, DESKTOP)
        self.assertEqual(1, len({round(box["y"]) for box in boxes}), "in a row: %s" % boxes)
        for left, right in zip(boxes, boxes[1:]):
            self.assertLessEqual(left["x"] + left["width"], right["x"], "side by side, not overlapping")
        cards = page.locator(".gather-kind-card")
        for kind in ("have", "backfill", "new", "have", "backfill"):
            cards.nth(KINDS.index(kind)).click()
        self.assertEqual(["backfill"], self.chosen(page), "presses fast leave the last")
        self.look(page, "desktop-chosen")
        self.goes_on_as_a_backfill(page)

    def test_on_the_phone_the_cards_are_stacked_and_quick_taps_leave_the_last(self):
        page = self.name_step(PHONE, phone=True)
        self.assertEqual("/harbour/", urlsplit(page.url).path, "the desktop page, not the phone's")
        self.look(page, "phone")
        boxes = self.cards_shown_whole(page, PHONE)
        self.assertEqual(1, len({round(box["x"]) for box in boxes}), "one above another: %s" % boxes)
        for upper, lower in zip(boxes, boxes[1:]):
            self.assertLessEqual(upper["y"] + upper["height"], lower["y"], "stacked, not overlapping")
        cards = page.locator(".gather-kind-card")
        for kind in ("backfill", "have", "new", "backfill", "have", "backfill"):
            cards.nth(KINDS.index(kind)).tap()
        self.assertEqual(["backfill"], self.chosen(page), "taps fast leave the last")
        page.locator("button", has_text="Next: select photos").scroll_into_view_if_needed()
        page.wait_for_timeout(1000)   # the browser's own flash of a tap faded: the card as it stays chosen
        self.look(page, "phone-chosen")
        self.goes_on_as_a_backfill(page)


if __name__ == "__main__":
    unittest.main()
