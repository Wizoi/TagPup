"""The owner adds an iCloud shared album to a gathering on its Select step, in a real browser (Views, V79;
docs/plans/icloud-shared-album-link.md, SA2; #5383): what jsdom cannot see, because it lays nothing out.

A family member texts the album's link; the admin opens the gathering, on the desktop (1440 x 900) and on a phone that
chose the desktop page (390 x 844), and presses Add a shared album: the field's text is hidden as a password's, and the
dialog sits whole on screen. A word pasted by mistake is refused with the server's sentence in the dialog, the field kept
for a second try; the link pasted next names the album's card with the album's name as Apple gave it and Apple's reduced
copies. Fetch brings the album's photos in and the card says how many; Fetch again once its owner turned Public Website
off says so (never "Fetch again later"); Fetch again when the album answers empty says it listed 0 items. A candidate's
details then say who Apple names as its sender, the album, and the admin who added it. No request address, and nothing
left on the page, holds the link's token: it travelled once, in the paste's POST body.

The gathering as tests/test_a_gathering_fetches_a_shared_album_by_its_link (AnAlbumInAGathering) makes it, Apple faked at
https_json's opener (FakeApple), the fetch on the job's own thread, waited for. Chromium (Playwright) loads this PC's page,
every request answered by the app through Flask's test client: no port, no thread. A home of its own; fictional names. With
TAGPUP_SCREENSHOTS naming a folder, each width's card, its dialog and a candidate's details are saved there.
"""
import os
import sys
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_gathering_fetched_reviewed_and_imported import LOCAL  # noqa: E402
from test_a_gathering_fetches_a_shared_album_by_its_link import LINK, SECRET, AnAlbumInAGathering  # noqa: E402
from test_a_gathering_s_cards_in_a_browser import inside  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402

from tagpup.services.sources import icloud_link  # noqa: E402

#: The gathering is read again every 4 s while a source is fetched (gathering-select.js FETCHING_READ_MS).
FETCHED_MS = 15000


def tearDownModule():
    Browser.stop()


class AnIcloudAlbumsCardInABrowser(AnAlbumInAGathering):
    def setUp(self):
        super().setUp()
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.photo(0)
        self.photo(1, sender="Noor Halvorsen")
        self.addresses, self.bodies = [], []

    def answer(self, route):
        """This PC's page: each request answered by its app; anything else refused."""
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        self.addresses.append(route.request.url)
        asked = where.path + ("?" + where.query if where.query else "")
        if route.request.method == "POST":
            self.bodies.append((where.path, route.request.post_data or ""))
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers,
                                     data=route.request.post_data_buffer)
        else:
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def page_at(self, viewport, phone):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual([], errors, "no error in the page"))
        page.route("**/*", self.answer)
        page.goto(LOCAL + "/harbour/?view=gathering&value=%d" % self.gathering + ("&desktop=1" if phone else ""))
        page.locator(".gather-card-icloud").first.wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(200)   # the frame the step is laid out in
        return page

    def shot(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"))

    def press(self, target, phone):
        (target.tap if phone else target.click)()

    def line_says(self, page, words):
        """Wait for the album's card to say `words` (the step read again while it fetches)."""
        page.wait_for_function("(words) => [...document.querySelectorAll('.gather-card-icloud .gather-card-text')]"
                               ".some(line => line.textContent.includes(words))", arg=words, timeout=FETCHED_MS)
        return page.locator(".gather-card-icloud .gather-card-text").first.inner_text()

    def fetch_on_the_card(self, page, phone):
        fetch = page.locator(".gather-card-icloud button", has_text="Fetch")
        with page.expect_response(lambda reply: urlsplit(reply.url).path.endswith("/api/gather/fetch")):
            self.press(fetch, phone)
        self.wait()

    def the_admin_adds_an_album_and_fetches_it(self, viewport, phone, label):
        page = self.page_at(viewport, phone)
        room = {"x": 0, "y": 0, "width": viewport["width"], "height": viewport["height"]}
        empty = page.locator(".gather-card-icloud")
        self.assertIn("No album added", empty.inner_text())
        for n in range(page.locator("#gather-select-cards > .gather-card").count()):   # one card a row at a phone's width
            box = page.locator("#gather-select-cards > .gather-card").nth(n).bounding_box()
            self.assertLessEqual(box["x"] + box["width"], viewport["width"] + 0.5, (viewport, n, box))

        self.press(page.locator(".gather-card-icloud button", has_text="Add a shared album"), phone)
        dialog = page.locator('.page-question[data-question="name"]')
        dialog.wait_for(timeout=SETTLED_MS)
        page.wait_for_timeout(250)   # the dialog's own scale-in
        field = dialog.locator(".page-question-field")
        self.assertEqual("password", field.get_attribute("type"), "the link's text hidden as a password's")
        self.assertIn("Paste the album's link (iCloud > the album > Share > Public Website)", dialog.inner_text())
        self.assertTrue(inside(dialog.locator(".modal-container").bounding_box(), room), ("the dialog whole on screen", viewport))
        field.fill("hello")
        self.press(dialog.locator(".btn-primary"), phone)
        said = dialog.locator(".page-question-said")
        page.wait_for_function("(said) => said.textContent.length > 0 && !said.textContent.startsWith('Reading')",
                               arg=said.element_handle(), timeout=SETTLED_MS)
        self.assertEqual(icloud_link.NOT_A_LINK, said.inner_text(), "the server's sentence, in the dialog")
        self.assertEqual("hello", field.input_value(), "the field kept for a second try")
        self.assertEqual([], self.sources(), "nothing kept")
        self.shot(page, label + "-refused")
        field.fill(LINK)
        self.assertEqual("", said.inner_text(), "the refusal gone once the field is typed in")
        self.shot(page, label + "-paste")
        self.press(dialog.locator(".btn-primary"), phone)
        page.locator(".gather-card-icloud[data-album]").wait_for(timeout=SETTLED_MS)
        self.assertEqual(0, page.locator(".page-question").count(), "the dialog closed once the album was read")
        card = page.locator(".gather-card-icloud[data-album]")
        self.assertEqual("Beach Week", card.locator(".gather-card-name").inner_text(), "the album's name as Apple gave it")
        self.assertEqual("Apple's reduced copies (photos about 2048 px, videos 720p)",
                         card.locator(".gather-card-line").inner_text())
        self.assertTrue(inside(card.bounding_box(), {"x": 0, "y": 0, "width": viewport["width"], "height": 10 ** 5}))

        self.fetch_on_the_card(page, phone)
        self.assertIn("Brought in 2", self.line_says(page, "Brought in 2"))
        self.shot(page, label + "-fetched")
        self.apple.script["webstream"] = [404]   # its owner turned Public Website off
        self.fetch_on_the_card(page, phone)
        stopped = self.line_says(page, "no longer opens it")
        self.assertEqual("Stopped: " + icloud_link.ALBUM_OFF, stopped)
        self.assertNotIn("later", stopped)
        self.apple.script["webstream"] = [{"streamName": "Beach Week", "streamCtag": "ctag-9", "itemsReturned": "0",
                                           "photos": []}]   # turned on again, and answering empty
        self.fetch_on_the_card(page, phone)
        emptied = self.line_says(page, "listed 0 items")
        self.assertTrue(emptied.startswith("Brought in 0") and emptied.endswith(icloud_link.EMPTIED), emptied)
        self.shot(page, label + "-select")

        self.press(page.locator("#btn-gather-step-approve"), phone)
        info = page.locator(".thumbnail-card .gather-info").first
        info.wait_for(timeout=SETTLED_MS)
        self.press(info, phone)
        details = page.locator("#candidate-info")
        details.wait_for(timeout=SETTLED_MS)
        self.assertRegex(details.inner_text(),
                         r"Sent by (Ava Lindqvist|Noor Halvorsen) to Beach Week, added by Ada Warden")
        self.shot(page, label + "-details")

        self.assertTrue(self.addresses, "the page's requests seen")
        self.assertEqual([], [address for address in self.addresses if SECRET in address], "the link in no address")
        self.assertEqual(["/harbour/api/gather/sources/add"], sorted({path for path, body in self.bodies if SECRET in body}),
                         "the link sent only in the paste's POST body")
        self.assertNotIn(SECRET, page.content(), "the link never shown again")

    def test_on_the_desktop_an_album_is_added_fetched_and_its_photo_names_who_sent_and_who_added_it(self):
        self.the_admin_adds_an_album_and_fetches_it(DESKTOP, False, "desktop")

    def test_on_a_phone_an_album_is_added_fetched_and_its_photo_names_who_sent_and_who_added_it(self):
        self.the_admin_adds_an_album_and_fetches_it(PHONE, True, "phone")
