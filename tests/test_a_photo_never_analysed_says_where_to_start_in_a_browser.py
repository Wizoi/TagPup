"""The owner opens a held folder's photo before any Photo Analysis in a real browser (#5388, Views): the AI Suggestions box
shows one line, "No suggestions yet. Start them from Actions > Start Photo Analysis:", and a button of that name. Pressed,
it sends the same start the Actions menu item sends (POST /api/folder/suggest-start, for the open folder). A photo that
has suggestions shows no such line (tests/frontend/photo-suggestions-panel.test.mjs holds the states between). A folder
the library does not hold whose every photo was analysed keeps Start Photo Analysis on: which photos a run analyses
again -- those analysed before a face was named -- is the server's to say as it begins (#5386).

Chromium (Playwright) loads this PC's TagPup page, every request answered by the app through Flask's test client: no port,
no thread. A library in a home of its own; the run itself (it needs the models) is not started. Fictional names only. With
TAGPUP_SCREENSHOTS naming a folder, each width is saved there. At phone width the page is the Desktop view (the phone's own
page has no photo panel), whose panes are squeezed to a sliver: the button is pressed there without a pointer's reach.
"""
import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
import view_library  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.jobs import suggestions as suggestion_jobs  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.web import app as web  # noqa: E402

LOCAL = "http://localhost:8090"
HINT = "No suggestions yet. Start them from Actions > Start Photo Analysis:"
CARD = "#thumbnails-grid [data-path]"
#: The page has taken in the analysis's answer: only that answer's suggestions, kept for the folder, say this.
STATUS_TAKEN_IN = """() => Object.keys(localStorage).some(
    (key) => localStorage.getItem(key).includes('raw_before_consensus'))"""


class APhotoNeverAnalysedInABrowser(unittest.TestCase):

    def setUp(self):
        try:
            self.browser = Browser.start()
        except Exception as error:  # noqa: BLE001 -- no Chromium installed: say so, never a pass
            self.skipTest("no Chromium for Playwright here (python -m playwright install chromium): %s" % error)
        self.vl = ViewLibrary(self, "harbour")
        self.folder = os.path.join(self.vl.pictures, "Harbour Day")
        self.vl.photo("Harbour Day", "IMG_0001.jpg", real=True)
        made = web.create_app(startup=self.vl.library, runtime=Runtime())
        made.testing = True
        self.client = made.test_client()
        self.asked = []
        self.errors = []
        self.started = []

        def start(runs, folder, work):
            self.started.append(folder)
            return "running"
        self.enterContext(mock.patch.object(suggestion_jobs.SuggestionRuns, "start", start))

    def answer(self, route):
        where = urlsplit(route.request.url)
        if where.hostname != "localhost":
            route.abort()
            return
        asked = where.path + ("?" + where.query if where.query else "")
        self.asked.append((route.request.method, where.path))
        if route.request.method == "POST":
            reply = self.client.post(asked, base_url=LOCAL, headers=route.request.headers, data=route.request.post_data_buffer)
        else:
            reply = self.client.get(asked, base_url=LOCAL, headers=route.request.headers)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def opened(self, viewport, phone):
        """The held folder opened by its path, its one photo opened (the card's details button)."""
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.route("**/*", self.answer)
        page.goto("%s/harbour/?%spath=%s" % (LOCAL, "desktop=1&" if phone else "", self.folder.replace("\\", "/")))
        page.locator(CARD).first.wait_for(timeout=SETTLED_MS)
        page.locator(CARD).first.locator(".btn-thumbnail-detail").dispatch_event("click")
        return page

    def look(self, page, name):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        if folder:
            page.screenshot(path=os.path.join(folder, name + ".png"))

    def test_the_box_says_where_to_start_and_its_button_sends_the_start(self):
        for name, viewport, phone in (("desktop", DESKTOP, False), ("phone", PHONE, True)):
            del self.started[:], self.asked[:]
            page = self.opened(viewport, phone)
            note = page.locator("#suggestions-section .suggestions-note")
            note.wait_for(state="attached", timeout=SETTLED_MS)
            self.assertIn(HINT, note.inner_text(), name)
            note.scroll_into_view_if_needed()
            self.look(page, "never-analysed-" + name)
            button = note.locator("button.suggestions-start")
            self.assertEqual("Start Photo Analysis", button.inner_text())
            with page.expect_response(lambda reply: reply.url.endswith("/api/folder/suggest-start"), timeout=SETTLED_MS):
                button.dispatch_event("click")   # answered: the app has started what it was asked to
            self.assertEqual([self.folder.replace("\\", "/")], [f.replace("\\", "/") for f in self.started], name)
            self.assertIn(("POST", "/harbour/api/folder/suggest-start"), self.asked)
        self.assertEqual([], self.errors)

    def test_a_folder_looked_at_whose_photos_are_all_analysed_can_be_analysed_again(self):
        look = os.path.join(self.vl.pictures, "Ferry Trip")
        photo = paths.stored(os.path.join(look, "IMG_0002.jpg"))
        view_library.make_jpeg(photo, (90, 110, 130), (800, 600))

        def status(runs, folder, photos=None):
            spelled = [meta["path"] for meta in (photos or {}).values()] or [photo]
            return {"status": "completed", "completed": len(spelled), "total": len(spelled), "suggestions": {
                path: {"tags": [], "people": [], "title": None, "raw_suggestions": {"suggested_tags": []},
                       "raw_before_consensus": True} for path in spelled}}
        self.enterContext(mock.patch.object(suggestion_jobs.SuggestionRuns, "status", status))
        for name, viewport, phone in (("desktop", DESKTOP, False), ("phone", PHONE, True)):
            del self.asked[:]
            context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
            self.addCleanup(context.close)
            page = context.new_page()
            page.on("pageerror", lambda error: self.errors.append(str(error)))
            page.route("**/*", self.answer)
            page.goto("%s/harbour/?%spath=%s" % (LOCAL, "desktop=1&" if phone else "", look.replace("\\", "/")))
            page.locator(CARD).first.wait_for(timeout=SETTLED_MS)
            page.wait_for_function(STATUS_TAKEN_IN, timeout=SETTLED_MS)
            self.look(page, "looked-at-all-analysed-" + name)
            self.assertIn(("GET", "/harbour/api/folder/suggest-status"), self.asked, name)
            self.assertFalse(page.locator("#btn-suggest-tags").is_disabled(),
                             "%s: the server decides at start what is left to analyse" % name)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
