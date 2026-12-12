"""A stranger sees a shared collection's page in a real browser (Integration, I35; docs/plans/public-share-links.md, "The
viewer"): what jsdom cannot see, because it applies no stylesheet. An open link shows its title and its grid and neither
the passcode card nor the ended card; a passcode link shows the passcode card alone; an ended link the ended card alone.
The owner saw both cards beside the grid of a one-photo link (2026-12-12): `.share-card { display: grid }` beat the
browser's own [hidden] rule. Chromium (Playwright) loads the page as a stranger's browser would, every request answered by
the public door through Flask's test client: no port, no thread. Each in a home of its own; fictional names only.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_opens_a_public_link import STRANGER, PublicLinks  # noqa: E402
from test_the_remote_door import HOST, REMOTE  # noqa: E402
from test_this_pc_acts_as_its_owner import LOCAL  # noqa: E402

DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
#: How long the page may take to settle, in ms: it asks only the test client.
SETTLED_MS = 10000


class Browser:
    """One Chromium for the file's tests, or the reason there is none."""
    playwright = browser = None

    @classmethod
    def start(cls):
        if cls.browser is None:
            from playwright.sync_api import sync_playwright
            cls.playwright = sync_playwright().start()
            cls.browser = cls.playwright.chromium.launch()
        return cls.browser

    @classmethod
    def stop(cls):
        if cls.browser is not None:
            cls.browser.close()
            cls.playwright.stop()
            cls.browser = cls.playwright = None


def tearDownModule():
    Browser.stop()


class InABrowser(PublicLinks):
    """PublicLinks with a page of Chromium whose every request the public door answers."""

    def setUp(self):
        super().setUp()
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
            reply = self.public.post(asked, base_url=REMOTE, headers=dict(STRANGER, **route.request.headers),
                                     data=route.request.post_data_buffer)
        else:
            reply = self.public.get(asked, base_url=REMOTE, headers=dict(STRANGER, Cookie=route.request.headers.get("cookie", "")))
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def page(self, path, viewport=DESKTOP):
        context = self.browser.new_context(viewport=viewport)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto(REMOTE + path)
        return page

    def one_photo(self):
        """A collection holding one photo, and its link's path."""
        one = self.made(self.local, "Pier", base_url=LOCAL)
        status, body = self.post(self.local, "/add", {"id": one, "photos": self.kept[:1]}, base_url=LOCAL)
        self.assertEqual(200, status, body)
        return one

    def visible(self, page, *ids):
        return {name: page.locator("#" + name).is_visible() for name in ids}


CARDS = ("share-album", "share-grid", "share-passcode", "share-ended")


class AStrangerSeesTheSharedPageInABrowser(InABrowser):
    def test_an_open_link_of_one_photo_shows_its_grid_and_neither_card(self):
        _token, made = self.link(title="Pier at dusk", collection=self.one_photo())
        for viewport in (DESKTOP, PHONE):
            page = self.page(made["path"], viewport)
            page.locator(".share-cell img[src]").first.wait_for(timeout=SETTLED_MS)
            self.assertEqual({"share-album": True, "share-grid": True, "share-passcode": False, "share-ended": False},
                             self.visible(page, *CARDS), viewport)

    def test_a_passcode_link_shows_the_passcode_card_alone(self):
        _token, made = self.link(passcode="gull point")
        page = self.page(made["path"], PHONE)
        page.locator("#share-passcode-input").wait_for(timeout=SETTLED_MS)
        self.assertEqual({"share-album": False, "share-grid": False, "share-passcode": True, "share-ended": False},
                         self.visible(page, *CARDS))
        page.fill("#share-passcode-input", "gull point")
        page.click("#share-passcode-form button")
        page.locator(".share-cell img[src]").first.wait_for(timeout=SETTLED_MS)
        self.assertEqual({"share-album": True, "share-grid": True, "share-passcode": False, "share-ended": False},
                         self.visible(page, *CARDS), "the right passcode opens the album, the card goes")

    def test_an_ended_link_shows_the_ended_card_alone(self):
        _token, made = self.link()
        self.assertEqual(1, self.local.post("/api/shares/revoke", base_url=LOCAL, headers={"X-TagPup": "1"},
                                            json={"id": made["id"]}).get_json()["changed"])
        page = self.page(made["path"])
        page.locator("#share-ended").wait_for(timeout=SETTLED_MS)
        self.assertEqual({"share-album": False, "share-grid": False, "share-passcode": False, "share-ended": True},
                         self.visible(page, *CARDS))


if __name__ == "__main__":
    unittest.main()
