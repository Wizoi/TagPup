"""A photo opens while its folder's thumbnails still load, in a real browser (Views; #5637, the owner, 2026-12-20).

What the owner lives through: a large folder of the share opened, its thumbnails made from the share's photos the first
time, seconds each; a tile's zoom pressed before they are drawn. The browser has six connections to the server (HTTP/1.1,
Chromium's limit for a host), a picture fetched holds one until it comes, and the page's own requests wait for a free
one. Six slow thumbnails held all six: the photo opened only once a good number had drawn (26 s, measured in a sandbox
of the owner's folder). Now the grid fetches four at a time and lets them go under the open photo, so the photo opens at
once even from a share that answers no thumbnail at all; Back to the view and another tile opens as fast; the phone's
grid keeps to four as well.

Chromium (Playwright), every request answered by the app through Flask's test client (no port, no thread). Requests
handed to a route take no connection, so the six are the test's (`SixConnections`): a request finds one free or waits,
the page's own going ahead of the pictures waiting, as Chromium's priorities put them; a thumbnail holds its connection
until the share answers (`answer_held`) or the page lets it go. With TAGPUP_SCREENSHOTS naming a folder, each width is
saved there. Fictional names only.
"""
import os
import sys
import unittest
from urllib.parse import quote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, Browser  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

LOCAL = "http://localhost:8090"
#: Chromium's connections to one host over HTTP/1.1.
CONNECTIONS = 6
#: The press to the photo shown, with every thumbnail of the view held by the share.
OPENS_WITHIN_MS = 4000
SHOWN = """() => { const m = document.getElementById('main-image');
    return !document.getElementById('panel-content').classList.contains('hidden') && !!m.getAttribute('src')
        && m.src.includes('photo-file') && m.complete && m.naturalWidth > 0; }"""
PHONE_SHOWN = """() => { const m = document.getElementById('photo-picture');
    return !!m && !m.classList.contains('hidden') && !!m.getAttribute('src') && m.complete && m.naturalWidth > 0; }"""


def tearDownModule():
    Browser.stop()


class SixConnections:
    """The browser's six connections to the server, the share behind it answering no thumbnail until told."""

    def __init__(self, client):
        self.client = client
        self.held = []        # thumbnails on a connection, the share not answering
        self.waiting = []     # requests with no connection free
        self.most = 0         # the most thumbnails ever held at once

    def route(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        if len(self.held) < CONNECTIONS:
            self.start(route)
        elif "photo-thumb" in where.path:
            self.waiting.append(route)
        else:   # the page's own request goes ahead of the pictures waiting (Chromium: High before Low)
            at = next((i for i, r in enumerate(self.waiting) if "photo-thumb" in r.request.url), len(self.waiting))
            self.waiting.insert(at, route)

    def start(self, route):
        if "photo-thumb" in route.request.url:
            self.held.append(route)
            self.most = max(self.most, len(self.held))
        else:
            self.fulfil(route)

    def fulfil(self, route):
        where = urlsplit(route.request.url)
        asked = where.path + ("?" + where.query if where.query else "")
        if route.request.method == "POST":
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers,
                                     data=route.request.post_data_buffer)
        else:
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def let_go(self, request):
        """The page let a request go (an <img> given no src): its connection is free."""
        for queue in (self.held, self.waiting):
            for route in list(queue):
                if route.request is request:
                    queue.remove(route)
                    try:
                        route.abort()
                    except Exception:  # noqa: BLE001 -- already let go by the page
                        pass
        self.next()

    def next(self):
        while len(self.held) < CONNECTIONS and self.waiting:
            self.start(self.waiting.pop(0))

    def close(self):
        """The test is over: what is still held or waiting is refused, so no route is left open."""
        for route in self.held + self.waiting:
            try:
                route.abort()
            except Exception:  # noqa: BLE001 -- already let go by the page
                pass
        self.held, self.waiting = [], []

    def answer_held(self):
        """The share answers what it held."""
        while self.held:
            self.fulfil(self.held.pop(0))
            self.next()


class APhotoOpensWhileItsFoldersThumbnailsLoadInABrowser(unittest.TestCase):

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.ids = [self.vl.photo("Harbour Fair", "IMG_%04d.jpg" % n, taken="2026:12:12 18:%02d:00" % (n % 60),
                                  real=True, size=(320, 240), shade=(40 + n * 3, 90, 140)) for n in range(1, 61)]
        self.folder = os.path.join(self.vl.pictures, "Harbour Fair")
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)

    def opened(self, viewport, page_path="/library/", phone=False):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        wire = SixConnections(self.app.test_client())
        self.addCleanup(wire.close)
        page.route("**/*", wire.route)
        page.on("requestfailed", wire.let_go)
        page.goto("%s%s?view=folder&value=%s&recursive=1" % (LOCAL, page_path, quote(self.folder, safe="")))
        return page, wire

    def thumbnails_held(self, page, wire, at_least=4):
        """Wait (5 s at most) until the grid has as many thumbnails on the wire as it will put there."""
        for _ in range(200):
            if len(wire.held) >= at_least:
                return
            page.wait_for_timeout(25)
        self.fail("the grid never asked for %d thumbnails (held %d)" % (at_least, len(wire.held)))

    def saved(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name))

    def test_a_tile_pressed_while_the_share_holds_every_thumbnail_opens_its_photo_at_once(self):
        page, wire = self.opened(DESKTOP)
        self.thumbnails_held(page, wire)
        self.saved(page, "loading-folder-1440.png")
        card = page.locator("#thumbnails-grid .thumbnail-card[data-id]").nth(2)
        card.locator(".btn-thumbnail-detail").dispatch_event("click")
        page.wait_for_function(SHOWN, timeout=OPENS_WITHIN_MS, polling=20)
        self.saved(page, "photo-open-while-loading-1440.png")
        self.assertLessEqual(wire.most, 4, "the grid kept two connections for the page's own requests")
        self.assertEqual([], wire.held, "under the open photo the grid let its pictures go")

    def test_back_to_the_view_and_another_tile_while_the_share_is_still_slow(self):
        page, wire = self.opened(DESKTOP)
        self.thumbnails_held(page, wire)
        page.locator("#thumbnails-grid .thumbnail-card[data-id]").nth(1).locator(".btn-thumbnail-detail").dispatch_event("click")
        page.wait_for_function(SHOWN, timeout=OPENS_WITHIN_MS, polling=20)
        page.locator("#btn-photo-back").click()
        page.locator("#thumbnails-grid .thumbnail-card[data-id]").first.wait_for(state="visible", timeout=OPENS_WITHIN_MS)
        self.thumbnails_held(page, wire)                     # shown again, the grid asks again, four at a time
        self.assertLessEqual(len(wire.held), 4)
        page.locator("#thumbnails-grid .thumbnail-card[data-id]").nth(5).locator(".btn-thumbnail-detail").dispatch_event("click")
        page.wait_for_function(SHOWN, timeout=OPENS_WITHIN_MS, polling=20)
        self.assertLessEqual(wire.most, 4)

    def test_rapid_presses_on_three_tiles_open_the_last(self):
        page, wire = self.opened(DESKTOP)
        self.thumbnails_held(page, wire)
        cards = page.locator("#thumbnails-grid .thumbnail-card[data-id]")
        last = cards.nth(3).get_attribute("data-id")
        for n in (1, 2, 3):
            cards.nth(n).locator(".btn-thumbnail-detail").dispatch_event("click")
        page.wait_for_function(SHOWN, timeout=OPENS_WITHIN_MS, polling=20)
        page.wait_for_function("(id) => document.getElementById('main-image').src.includes('id=' + id + '&')",
                               arg=last, timeout=OPENS_WITHIN_MS)

    def test_the_phone_s_grid_keeps_to_four_and_opens_a_photo_while_they_load(self):
        page, wire = self.opened(PHONE, page_path="/library/mobile.html", phone=True)
        self.thumbnails_held(page, wire)
        self.saved(page, "loading-folder-390.png")
        page.locator("#grid-cards .phone-card[data-id]").nth(2).click()
        page.wait_for_function(PHONE_SHOWN, timeout=OPENS_WITHIN_MS, polling=20)
        self.saved(page, "photo-open-while-loading-390.png")
        self.assertLessEqual(wire.most, 4)


if __name__ == "__main__":
    unittest.main()
