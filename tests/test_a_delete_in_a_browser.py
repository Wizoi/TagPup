"""The owner deletes photos from the open photo, one after the other, in a real browser (Files, F22): each Delete asks
TagPup's question once, OK renames the file into TagPup's bin at the top of its root (`.tagpup-deleted`), the status line
says "Kept in TagPup's bin for 30 days.", its card and row go and the next photo opens, ready for the next Delete; at the
owner's 1440 wide and on a 390 phone alike, on Windows as on a Linux server (no Windows Recycle Bin, no copy through
this PC). Cancel deletes nothing.

Chromium (Playwright), every request answered by the app through Flask's test client (no port, no thread), real JPEGs
recorded as the indexer records a read, in a home of the test's own, the library rooted at its Pictures as the owner
sets it (Admin > Library). With TAGPUP_SCREENSHOTS naming a folder, each width is saved there. Fictional names only.
"""
import os
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import DESKTOP, PHONE, SETTLED_MS, Browser  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import recycle_bin  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402

LOCAL = "http://localhost:8090"
KEPT = "Kept in TagPup's bin for 30 days."
QUESTION = ".page-question"


class ADeleteInABrowser(unittest.TestCase):

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        os.makedirs(self.vl.pictures, exist_ok=True)
        rooted = library_settings.change(self.vl.library, {library_settings.ROOTS: self.vl.pictures})
        self.assertTrue(rooted.ok, rooted.message())
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)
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
        reply = self.client.open(asked, method=route.request.method, base_url=LOCAL, headers=route.request.headers,
                                 data=route.request.post_data_buffer)
        headers = {name: value for name, value in reply.headers.items() if name.lower() != "content-length"}
        route.fulfill(status=reply.status_code, headers=headers, body=reply.get_data())

    def photos(self, folder, count):
        return [self.vl.photo(folder, "IMG_%04d.jpg" % (n + 1), taken="2024:06:%02d 10:00:00" % (n + 1), real=True,
                              size=(64, 48)) for n in range(count)]

    def kept(self):
        """The files TagPup's bin keeps under the root, by name."""
        bin_folder = os.path.join(self.vl.pictures, paths.DELETED_FOLDER)
        return sorted(name for _folder, _dirs, files in os.walk(bin_folder) for name in files)

    def held(self, ids):
        found = {row[0] for row in self.vl.rows("SELECT id FROM photos")}
        return [photo_id for photo_id in ids if photo_id in found]

    def opened(self, viewport, phone, photo):
        context = self.browser.new_context(viewport=viewport, is_mobile=phone, has_touch=phone)
        self.addCleanup(context.close)
        page = context.new_page()
        page.route("**/*", self.answer)
        page.goto("%s/library/?%sview=all" % (LOCAL, "desktop=1&" if phone else ""))
        card = page.locator('#thumbnails-grid [data-id="%d"]' % photo)
        card.wait_for(timeout=SETTLED_MS)
        card.locator(".btn-thumbnail-detail").dispatch_event("click")
        page.locator("#btn-delete-photo").wait_for(state="visible", timeout=SETTLED_MS)
        return page

    def delete_open_photo(self, page, choice):
        """Delete pressed on the open photo, TagPup's question answered `choice` (OK or Cancel); the status it ends on."""
        page.evaluate("() => { document.getElementById('status-text').textContent = ''; }")   # the last Delete's words
        page.locator("#btn-delete-photo").click()
        question = page.locator(QUESTION)
        question.wait_for(state="visible", timeout=SETTLED_MS)
        said = question.locator(".page-question-text").inner_text()
        self.assertIn("kept in TagPup's bin", said)
        self.assertNotIn("Recycle Bin", said)
        question.get_by_role("button", name=choice, exact=True).click()
        status = page.locator("#status-text")
        if choice == "Cancel":   # the question closes and nothing is sent
            question.wait_for(state="detached", timeout=SETTLED_MS)
            return status.inner_text()
        page.wait_for_function("() => ['Deleting...', 'Ready', ''].indexOf("
                               "document.getElementById('status-text').textContent) === -1", timeout=SETTLED_MS)
        return status.inner_text()

    def test_each_delete_is_kept_in_the_bin_and_the_next_photo_opens_at_both_widths(self):
        folder = os.environ.get("TAGPUP_SCREENSHOTS")
        for name, viewport, phone in (("desktop", DESKTOP, False), ("phone", PHONE, True)):
            with self.subTest(name):
                ids = self.photos("Regatta %s" % name, 3)
                page = self.opened(viewport, phone, ids[0])
                self.assertEqual("", self.delete_open_photo(page, "Cancel"), "%s: Cancel says nothing" % name)
                self.assertEqual(ids, self.held(ids), "%s: Cancel deletes nothing" % name)
                before = len(self.kept())
                for n in range(2):   # one Delete after the other, each on the photo that opened after the last
                    self.assertEqual(KEPT, self.delete_open_photo(page, "OK"), "%s: delete %d" % (name, n + 1))
                    page.locator("#btn-delete-photo").wait_for(state="visible", timeout=SETTLED_MS)
                self.assertEqual(ids[2:], self.held(ids), "%s: the two deleted rows go, the third stays" % name)
                self.assertEqual(before + 2, len(self.kept()), "%s: both kept in TagPup's bin of the root" % name)
                if folder:
                    page.screenshot(path=os.path.join(folder, "delete-%s.png" % name))
                page.locator("#btn-photo-back").click()   # back in the grid: the third's card stays, the deleted two's are gone
                page.locator('#thumbnails-grid [data-id="%d"]' % ids[2]).wait_for(timeout=SETTLED_MS)
                for photo in ids[:2]:
                    self.assertEqual(0, page.locator('#thumbnails-grid [data-id="%d"]' % photo).count(), name)
                if folder:
                    page.screenshot(path=os.path.join(folder, "delete-grid-%s.png" % name))


if __name__ == "__main__":
    unittest.main()
