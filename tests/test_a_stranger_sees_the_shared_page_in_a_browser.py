"""A stranger sees a shared collection's page in a real browser (Integration, I35; docs/plans/public-share-links.md, "The
viewer"): what jsdom cannot see, because it applies no stylesheet. An open link shows its title and its grid and neither
the passcode card nor the ended card; a passcode link shows the passcode card alone; an ended link the ended card alone.
The owner saw both cards beside the grid of a one-photo link (2026-12-12): `.share-card { display: grid }` beat the
browser's own [hidden] rule. A link of one photo shows it large and centred; a photo opens fitted to the window, the
arrow keys step and Escape closes. Chromium (Playwright) loads the page as a stranger's browser would, every request answered by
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
    """One Chromium for the file's tests, or the reason there is none. It stops itself: start() registers its stop as a
    module cleanup, which unittest runs when the module whose test started it ends, so a test file never stops it (no
    tearDownModule) and the next module launches afresh."""
    playwright = browser = None

    @classmethod
    def start(cls):
        if cls.browser is None:
            from playwright.sync_api import sync_playwright
            cls.playwright = sync_playwright().start()
            cls.browser = cls.playwright.chromium.launch()
            unittest.addModuleCleanup(cls.stop)
        return cls.browser

    @classmethod
    def stop(cls):
        if cls.browser is not None:
            cls.browser.close()
            cls.playwright.stop()
            cls.browser = cls.playwright = None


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

    def test_one_photo_is_large_and_centred_and_opens_fitted_and_the_keys_step(self):
        _token, made = self.link(title="Pier at dusk", collection=self.one_photo())
        page = self.page(made["path"])
        page.locator(".share-cell img[src]").first.wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(100)   # the frame the grid is laid out again in, its shape known
        box = page.locator(".share-cell").bounding_box()
        self.assertGreater(box["height"], 400, "one photo is large, not a grid's cell")
        self.assertAlmostEqual(DESKTOP["width"] / 2, box["x"] + box["width"] / 2, delta=2, msg="and centred")
        _token, made = self.link(title="Beach days", collection=self.another_beach())
        page = self.page(made["path"])
        page.locator(".share-cell img[src]").first.wait_for(timeout=SETTLED_MS)
        page.locator(".share-cell").first.click()
        page.wait_for_function("() => document.getElementById('share-large').getAttribute('src')", timeout=SETTLED_MS)
        self.assertEqual("1 / 3", page.locator("#share-where").text_content())
        shown = page.locator("#share-large").bounding_box()
        self.assertTrue(shown["x"] >= 0 and shown["y"] >= 0 and shown["x"] + shown["width"] <= DESKTOP["width"]
                        and shown["y"] + shown["height"] <= DESKTOP["height"], shown)
        self.assertFalse(page.locator("#share-before").is_visible(), "no step back from the first")
        page.keyboard.press("ArrowRight")
        self.assertEqual("2 / 3", page.locator("#share-where").text_content())
        page.keyboard.press("Escape")
        self.assertFalse(page.locator("#share-viewer").is_visible())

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


class ABrowserFileNeverStopsItsBrowser(unittest.TestCase):
    """A file that starts the browser and says nothing about stopping it leaves no Chromium running when its module ends
    (2026-12-24: one file without a tearDownModule left six behind on every run)."""

    def test_the_browser_a_module_started_is_stopped_when_the_module_ends(self):
        import types
        from tagpup.core import processes, resources

        started = []

        class Probe(unittest.TestCase):
            def test_starts_the_browser(self):
                started.append(Browser.start())

        module = types.ModuleType("a_browser_file_with_no_tearDownModule")   # no tearDownModule, as a new file's
        Probe.__module__ = module.__name__
        sys.modules[module.__name__] = module
        self.addCleanup(sys.modules.pop, module.__name__, None)
        self.addCleanup(Browser.stop)
        Browser.stop()
        try:
            with open(os.devnull, "w") as quiet:
                result = unittest.TextTestRunner(stream=quiet, verbosity=0).run(
                    unittest.defaultTestLoader.loadTestsFromTestCase(Probe))
        except Exception as error:  # noqa: BLE001
            self.skipTest("no Chromium for Playwright here: %s" % error)
        if not started:
            self.skipTest("no Chromium for Playwright here: %s" % [text for _case, text in result.errors + result.failures])
        self.assertIsNone(Browser.browser, "the module ended and its browser still runs")
        table = processes.process_table()
        alive = [pid for pid in resources.tree_of(os.getpid(), table)[1:]
                 if any(word in table[pid][1].lower() for word in ("chrom", "headless", "node"))]
        self.assertEqual([], alive, "Chromium or its driver still runs under this process")


if __name__ == "__main__":
    unittest.main()
