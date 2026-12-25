"""The admin finds a setting in a real browser (Data, D21; docs/plans/admin-redesign.md, AR13): a value typed in This
library and not saved, "snapshot" searched and the change asked of on the way to the tab that holds it, whose row says it
is fixed in the code; recording searched, followed to Everyone and turned off, what was recorded cleared, and a second
time nothing; the look changed, held after a reload. At 1440x900 and at 390x844, nothing scrolling sideways. What jsdom
cannot see: the layout, the home's own answers (every value it says is fixed has its row, and no other).

Chromium (Playwright) loads the page, every request answered by the app through Flask's test client: no port, no thread,
in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each step at each width is saved there. Fictional names
only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup.services import libraries as library_actions  # noqa: E402

SETTINGS = LOCAL + "/orchard/workbench/#admin/settings"


class FindingASetting(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        library_actions.create(self.home.library("orchard.db"))
        return app

    def found(self, page, words, counts):
        page.get_by_label("Find a setting").fill(words)
        page.locator(".settings-found", has_text="This library %d, Everyone %d, This PC and this browser %d." % counts).wait_for(
            timeout=SETTLED_MS)

    def fits(self, page, viewport):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)

    def test_a_word_searched_leads_to_its_row_recording_goes_off_and_the_look_changes(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(SETTINGS + "/library", viewport)
                page.locator('[data-setting="audit.cap_gb"]').fill("75")
                self.found(page, "snapshot", (0, 0, 1))
                self.assertIn("1 change not saved", page.locator(".settings-unsaved").inner_text())
                self.fits(page, viewport)
                self.look(page, "finding-library-" + name)
                page.locator("#tab-pc").click()
                page.locator(".settings-leave-modal [data-choice=discard]").click()
                row = page.locator('.settings-row[data-key="snapshots_kept"]')
                row.get_by_text("Fixed in the code.").wait_for(timeout=SETTLED_MS)
                self.assertEqual(1, page.locator(".settings-row:visible").count())
                self.look(page, "finding-snapshot-" + name)

                page.get_by_label("Find a setting").fill("")
                fixed = page.evaluate("fetch('/api/activity/home').then(res => res.json()).then(home => Object.keys(home.fixed))")
                self.assertEqual(sorted(fixed), sorted(page.eval_on_selector_all(
                    '[data-group="pc"] .settings-row', "rows => rows.map(row => row.dataset.key)")))
                self.fits(page, viewport)
                self.look(page, "finding-pc-" + name)

                self.found(page, "recording", (0, 1, 0))
                page.locator("#tab-home").click()
                box = page.locator("#setting-recording")
                box.wait_for(timeout=SETTLED_MS)
                box.uncheck()
                status = page.locator(".usage-status")
                status.get_by_text("Recording is off").wait_for(timeout=SETTLED_MS)
                self.assertFalse(page.evaluate("fetch('/orchard/api/usage/recording').then(res => res.json())")["recording"])
                page.get_by_label("Find a setting").fill("")
                page.get_by_role("button", name="Clear recorded viewing").click()
                page.locator(".modal-footer").get_by_role("button", name="Clear", exact=True).click()
                status.get_by_text("Nothing was recorded of everyone: nothing cleared.").wait_for(timeout=SETTLED_MS)
                self.fits(page, viewport)
                self.look(page, "finding-everyone-" + name)
                box.check()
                status.get_by_text("Recording is on.").wait_for(timeout=SETTLED_MS)

                page.locator("#tab-pc").click()
                page.locator("#setting-theme-light").check()
                page.reload()
                page.locator("#setting-theme-light").wait_for(timeout=SETTLED_MS)
                self.assertTrue(page.locator("#setting-theme-light").is_checked(), "the look is kept")
                self.look(page, "finding-light-" + name)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
