"""The admin changes a library's settings in a real browser (Data, D20; docs/plans/admin-redesign.md, AR12): two values
typed and one put Back to default, each named in the save bar; the folders changed by Change folders..., what is typed
still there after; a tab of another page asked of, and Stay; Save, which sends those three and never the folders; then a
change not saved and another library chosen, whose settings stay its own. At 1440x900 and at 390x844, nothing scrolling
sideways. What jsdom cannot see: the layout, the dialog over the page, the library's own rows after a real save.

Chromium (Playwright) loads the page, every request answered by the app through Flask's test client: no port, no thread,
in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each step at each width is saved there. Fictional names
only.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import settings  # noqa: E402

FORMAT = "renaming.format"


class ChangingALibrarysSettings(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        self.library = Library(self.home.library("orchard.db"))
        self.other = Library(self.home.library("meadow.db"))
        for library in (self.library, self.other):
            library_actions.create(library.path)
        return app

    def row(self, page, key):
        return page.locator('.settings-row[data-key="%s"]' % key)

    def fits(self, page, viewport):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)

    def set_a_root(self, page, root, folder):
        page.get_by_role("button", name="Change folders...").click()
        dialog = page.locator("#roots-modal")
        dialog.locator(".roots-add").wait_for(state="attached", timeout=SETTLED_MS)
        another = dialog.locator(".roots-another summary")   # the library holds a root already
        if another.count():
            another.click()
        dialog.locator(".roots-add-name").fill(root)
        dialog.locator(".roots-add-folder").fill(folder)
        dialog.locator(".roots-add-check").click()
        confirm = dialog.locator(".roots-add-confirm:enabled")
        confirm.wait_for(timeout=SETTLED_MS)
        confirm.click()
        dialog.locator('.roots-root[data-root="%s"]' % root).wait_for(timeout=SETTLED_MS)
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden", timeout=SETTLED_MS)

    def test_two_changed_one_put_back_the_folders_by_their_dialog_then_another_library(self):
        others = settings.of(self.other).values
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                settings.change(self.library, {FORMAT: "{index} - {caption}", "candidates.tags": "Barn", "audit.cap_gb": "40"})
                photos = tempfile.mkdtemp(prefix="orchard_")
                self.addCleanup(shutil.rmtree, photos, True)
                page = self.opened(LOCAL + "/orchard/workbench/#admin/settings/library", viewport)
                sent = []
                page.on("request", lambda request, into=sent: into.append(json.loads(request.post_data))
                        if request.method == "POST" and request.url.endswith("/api/settings") else None)
                standing = self.row(page, FORMAT).locator(".settings-standing")
                standing.get_by_text("set; default {grouping} - {index} - {caption}").wait_for(timeout=SETTLED_MS)
                self.fits(page, viewport)
                self.look(page, "settings-library-" + name)

                page.locator('[data-setting="candidates.tags"]').fill("Kayak, Lighthouse")
                page.locator('[data-setting="audit.cap_gb"]').fill("75")
                self.row(page, FORMAT).get_by_role("button", name="Back to default").click()
                self.assertEqual("not saved", standing.inner_text())
                bar = page.locator(".settings-unsaved")
                self.assertTrue(bar.inner_text().startswith("3 changes not saved: "), bar.inner_text())

                self.set_a_root(page, "scans-" + name, photos)
                page.locator('.settings-row[data-folders="library.roots"] li', has_text=os.path.basename(photos)).wait_for(timeout=SETTLED_MS)
                self.assertTrue(bar.inner_text().startswith("3 changes not saved: "), "the dialog lost what was typed")
                self.assertEqual("75", page.locator('[data-setting="audit.cap_gb"]').input_value())

                page.evaluate("window.location.hash = '#admin/activity/looked'")   # a tab of another page
                question = page.locator(".settings-leave-modal")
                question.get_by_text("Rename format").wait_for(timeout=SETTLED_MS)
                self.look(page, "settings-asked-" + name)
                question.locator("[data-choice=stay]").click()
                self.assertTrue(page.url.endswith("#admin/settings/library"), page.url)
                self.fits(page, viewport)
                page.locator("#btn-settings-save").scroll_into_view_if_needed()
                self.look(page, "settings-unsaved-" + name)

                folders = settings.of(self.library).values["library.roots"]
                self.assertIn(os.path.basename(photos), folders)
                page.locator("#btn-settings-save").click()
                page.locator(".settings-status", has_text="Saved 3 setting(s).").wait_for(timeout=SETTLED_MS)
                self.assertEqual([{"values": {"candidates.tags": "Kayak, Lighthouse", "audit.cap_gb": "75",
                                              FORMAT: "{grouping} - {index} - {caption}"}, "acknowledged": []}], sent)
                self.assertEqual("default", standing.inner_text())
                held = settings.of(self.library).values
                self.assertEqual(("75", "{grouping} - {index} - {caption}", folders),
                                 (held["audit.cap_gb"], held[FORMAT], held["library.roots"]))
                self.look(page, "settings-saved-" + name)

                page.locator('[data-setting="audit.cap_gb"]').fill("90")
                page.locator("#chrome .chrome-pill-button").click()
                page.locator("#chrome-libraries [role=option]", has_text="meadow").click()
                question.locator("[data-choice=discard]").click()
                page.wait_for_url(LOCAL + "/meadow/**", timeout=SETTLED_MS)
                page.locator("h2", has_text="This library: meadow").wait_for(timeout=SETTLED_MS)
                self.assertEqual("50", page.locator('[data-setting="audit.cap_gb"]').input_value())
                self.assertEqual(1, len(sent), "a change let go was saved, or saved into the other library")
                self.assertEqual("75", settings.of(self.library).values["audit.cap_gb"])
                self.assertEqual(others, settings.of(self.other).values)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
