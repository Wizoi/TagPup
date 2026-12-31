"""The admin, on one library, sees a wrong caption someone wrote in another, undoes it from its row, and chooses another
library in the header with the filter still on; then sees what people looked at over both, and one library's whole
(Integration, I67; docs/plans/admin-redesign.md, AR11). In a real browser at 1440x900 and at 390x844, nothing scrolling
sideways. What jsdom cannot see: the lists' layout, and the caption gone from the other library after a real undo while the
page's own library keeps its change, and the row saying who undid it (migration 43; docs/plans/door-hardening.md, DC2).

Chromium (Playwright) loads the page, every request answered by the app through Flask's test client: no port, no thread,
in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each step at each width is saved there. Fictional names
only.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_admin_sees_every_librarys_changes_and_looking as activity  # noqa: E402
import test_the_remote_door as doors  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup.store import db  # noqa: E402

WRONG = "The Marsh boat at the pier"
CHANGES, LOOKED = "#admin/activity/changes", "#admin/activity/looked"


class UndoingAChangeOfAnotherLibrary(activity.TwoLibraries, StatusInABrowser):

    def setUp(self):
        activity.TwoLibraries.setUp(self)
        StatusInABrowser.setUp(self)

    def served(self):
        return self.here().application

    def captioned(self, login, name, caption):
        """`login`, signed in, writes a title and `caption` on the photo of the library `name`."""
        path, photo_id = self.photos[name]
        reply = self.signed_in(login)[0].post(
            "/%s/api/photos/write" % name, base_url=doors.REMOTE, headers=doors.SIGNED,
            json={"op": "set", "changes": {path: {"id": photo_id, "title": "Pier", "tags": [], "caption": caption,
                                                  "base": {"tags": [], "title": "", "caption": ""}}}})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))

    def captions(self, name):
        conn = db.connect(db.readonly_uri(self.home.library(name + ".db")), uri=True)
        try:
            held, = conn.execute("SELECT captions FROM photos WHERE id = ?", (self.photos[name][1],)).fetchone()
        finally:
            conn.close()
        return json.loads(held or "[]")

    def fits(self, page, viewport):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)

    def rows(self, page, library):
        return page.locator('.history-change[data-library="%s"]' % library)

    def test_a_wrong_caption_is_undone_where_it_was_written_and_the_filter_stays(self):
        self.captioned("robin", "library", "Kites over the sands")
        self.looks(("library", self.photos["library"][1], "robin", "2026-03-30"),
                   ("meadow", self.photos["meadow"][1], "tern", "2026-03-30"),
                   ("meadow", self.photos["meadow"][1], "tern", "2026-03-28"))
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                self.captioned("tern", "meadow", WRONG)
                self.assertIn(WRONG, self.captions("meadow"))
                page = self.opened(LOCAL + "/library/workbench/" + CHANGES, viewport)
                self.rows(page, "library").first.wait_for(timeout=SETTLED_MS)
                page.locator(".activity-filter-by").select_option("tern")
                page.wait_for_function("() => !document.querySelector('.history-change[data-library=\"library\"]')", timeout=SETTLED_MS)
                row = self.rows(page, "meadow").first
                self.fits(page, viewport)
                self.look(page, "changes-" + name)

                undo = row.locator(".history-undo")
                undo.click()
                page.locator('.history-change[data-library="meadow"] .history-undo', has_text="Confirm undo").wait_for(timeout=SETTLED_MS)
                self.assertIn(WRONG, self.captions("meadow"), "a rehearsal wrote")
                self.look(page, "rehearsed-" + name)
                undo.click()
                row.locator(".history-status-undone").wait_for(timeout=SETTLED_MS)
                self.assertEqual("undone by Ada Warden", row.locator(".history-status-undone").inner_text(),
                                 "the row says who undid it: the admin signed in at this PC")
                self.look(page, "undone-" + name)
                self.assertEqual([], self.captions("meadow"))
                self.assertIn("Kites over the sands", self.captions("library"), "the page's own library was undone")
                self.fits(page, viewport)

                page.locator("#chrome .chrome-pill-button").click()
                page.locator("#chrome-libraries [role=option]", has_text="meadow").click()
                page.wait_for_url("**/meadow/workbench/**", timeout=SETTLED_MS)
                self.rows(page, "meadow").first.wait_for(timeout=SETTLED_MS)
                self.assertTrue(page.url.endswith(CHANGES + "?by=tern"), page.url)
                self.assertEqual("tern", page.locator(".activity-filter-by").input_value())

                page.goto(LOCAL + "/library/workbench/" + LOOKED)
                folders = page.locator(".usage-lists table").first.locator("tbody tr")
                folders.first.wait_for(timeout=SETTLED_MS)
                self.assertEqual([["Kite day", "meadow", "2"], ["Kite day", "library", "1"]],
                                 [folders.nth(at).locator("td").all_inner_texts() for at in range(folders.count())])
                self.fits(page, viewport)
                self.look(page, "looked-" + name)

                page.locator(".usage-lists a", has_text="tern").click()
                page.locator(".usage-lists a[aria-current=true]").wait_for(timeout=SETTLED_MS)
                page.locator(".activity-filter-library").select_option("meadow")
                page.locator(".usage-history").wait_for(timeout=SETTLED_MS)
                self.fits(page, viewport)
                self.look(page, "looked-person-" + name)
                page.locator(".usage-tab[data-tab=popular]").click()
                page.locator(".usage-totals").wait_for(timeout=SETTLED_MS)
                self.fits(page, viewport)
                self.look(page, "looked-popular-" + name)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
