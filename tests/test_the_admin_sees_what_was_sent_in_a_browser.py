"""The admin opens Looked at over every library and reads, at its top, what the server sent today and in the last 30
days: the photos sent whole, the smaller views and the bytes, people of two libraries together, the admin's own looking at
this PC not among them (Integration, I104; docs/plans/door-hardening.md, DV8). In a real browser at 1440x900 and at
390x844, nothing scrolling sideways: what jsdom cannot see is the table's layout above the lists.

Chromium (Playwright) loads the page, every request answered by the app through Flask's test client: no port, no thread,
in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each width is saved there. Fictional names only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_the_admin_sees_every_librarys_changes_and_looking as activity  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup.services import usage  # noqa: E402

LOOKED = "#admin/activity/looked"


class TheAdminSeesWhatWasSent(activity.TwoLibraries, StatusInABrowser):

    def setUp(self):
        activity.TwoLibraries.setUp(self)
        StatusInABrowser.setUp(self)

    def served(self):
        return self.here().application

    def sent(self, client, path, **kwargs):
        reply = self.get(client, path, **kwargs)
        self.assertEqual(200, reply.status_code, reply.data[:300])
        return len(reply.get_data())

    def test_today_and_the_last_30_days_sit_above_the_lists(self):
        robin, _ = self.signed_in("robin")
        tern, _ = self.signed_in("tern")
        library, meadow = self.photos["library"][1], self.photos["meadow"][1]
        # Larger than a page's 300, so its copy and its thumbnail at 300 are views, not the photo whole.
        lake = self.photo_in("meadow", file="lake.jpg", size=(600, 300))[1]
        shore = self.photo_in("library", file="shore.jpg", size=(600, 300))[1]
        sent = (self.sent(robin, "/library/api/photo-file", query_string={"id": library})
                + self.sent(robin, "/library/api/photo-thumb", query_string={"id": shore})
                + self.sent(tern, "/meadow/api/photo-file", query_string={"id": meadow})
                + self.sent(tern, "/meadow/api/photo-file", query_string={"id": lake, "size": 300}))
        self.assertEqual(200, self.client.get("/library/api/photo-file", base_url=LOCAL,
                                              query_string={"id": library}).status_code, "this PC: never counted")
        usage.flush(usage.file_of(self.library))
        self.assertGreater(sent, 0)
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(LOCAL + "/library/workbench/" + LOOKED, viewport)
                rows = page.locator(".usage-sent tbody tr")
                rows.first.wait_for(timeout=SETTLED_MS)
                said = [rows.nth(at).locator("td").all_inner_texts() for at in range(rows.count())]
                self.assertEqual([["Today (UTC)", "2", "2"], ["Last 30 days", "2", "2"]], [each[:3] for each in said])
                self.assertEqual(said[0][3], said[1][3])
                self.assertRegex(said[0][3], r"^\d+(\.\d)? (bytes|KB)$")
                self.assertTrue(page.locator(".usage-sent").evaluate(
                    "sent => sent.compareDocumentPosition(document.querySelector('.usage-lists')) & Node.DOCUMENT_POSITION_FOLLOWING"),
                    "above the lists")
                self.assertNotIn("door", page.locator(".usage-sent").inner_text().lower())
                self.assertIn("midnight to midnight UTC", page.locator(".usage-sent").inner_text(), "the day said")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)
                self.look(page, "sent-" + name)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
