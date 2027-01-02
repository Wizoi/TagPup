"""The owner empties TagPup's bin from the Settings page in a real browser (Files, F28; docs/plans/linux-install.md,
"See and empty"): the Deleted photos group lists what the bin keeps; Remove for good on one file asks, naming its size,
and removes it alone; Empty the bin asks, naming the count and the size, and removes the rest; each says what it
removed, the list drawn again. A delete in another tab between the look and the confirm refuses the Empty, nothing
removed that was not shown, the list shown as it is now. The owner changes the days a deleted photo is kept and saves:
each file's day it goes is the new one, as the daily job now asks it. At 1440x900 and at 390x844, nothing scrolling
sideways. What jsdom cannot see: the layout,
the confirm over the page, the files gone from the disk.

Chromium (Playwright) loads the page, every request answered by the app through Flask's test client: no port, no thread,
in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, each step at each width is saved there. Fictional names
only.
"""
import datetime
import os
import sys
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, WIDTHS, StatusInABrowser  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import field_values, recycle_bin  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import job_runs  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402

NOW = datetime.datetime(2027, 3, 10, 12, 0, tzinfo=datetime.timezone.utc).timestamp()
DAY = 24 * 3600


class TheOwnerEmptiesTheBin(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.library = self.vl.library
        self.root = self.vl.pictures
        os.makedirs(self.root)
        self.assertTrue(library_settings.change(self.library, {library_settings.ROOTS: self.root}).ok)
        self.kept = os.path.join(self.root, paths.DELETED_FOLDER)
        clock = types.SimpleNamespace(time=lambda: NOW, gmtime=time.gmtime, strftime=time.strftime,
                                      monotonic=time.monotonic)
        patcher = mock.patch.object(recycle_bin, "time", clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)
        return app

    def deleted(self, folder, *names):
        for name in names:
            photo_id = self.vl.photo(folder, name, taken="2024:02:01 10:00:00", real=True, size=(16, 16))
            result = photo_actions.delete(self.library, self.vl.path_of(photo_id), field_values.opened())
            self.assertTrue(result.ok and not result.details["for_good"], result.message())

    def kept_names(self):
        return sorted(name for _folder, _dirs, files in os.walk(self.kept) for name in files)

    def fits(self, page, viewport):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"], page.url)

    def test_remove_one_then_empty_the_bin_each_after_its_confirm(self):
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                folder = "2026 Harbour " + name
                self.deleted(folder, "IMG_0001.jpg", "IMG_0002.jpg", "IMG_0003.jpg")
                page = self.opened(LOCAL + "/library/workbench/#admin/settings/library", viewport)
                bin_ = page.locator(".settings-group[data-group=deleted] .settings-bin")
                bin_.locator(".settings-bin-summary", has_text="3 files").wait_for(timeout=SETTLED_MS)
                bin_.locator(".settings-bin-details summary").click()
                rows = bin_.locator(".settings-bin-file")
                self.assertEqual(3, rows.count())
                bin_.scroll_into_view_if_needed()
                self.fits(page, viewport)
                self.look(page, "bin-listed-" + name)

                rows.filter(has_text="IMG_0001.jpg").get_by_role("button", name="Remove for good").click()
                question = page.locator(".modal-overlay.active")
                question.get_by_text("IMG_0001.jpg", exact=False).wait_for(timeout=SETTLED_MS)
                self.assertIn("for good", question.inner_text())
                self.look(page, "bin-remove-one-asked-" + name)
                question.locator("[data-choice=ok]").click()
                bin_.locator(".settings-bin-status", has_text="Removed 1 file").wait_for(timeout=SETTLED_MS)
                bin_.locator(".settings-bin-summary", has_text="2 files").wait_for(timeout=SETTLED_MS)
                self.assertEqual(["IMG_0002.jpg", "IMG_0003.jpg"], self.kept_names())

                # Another tab deletes a photo meanwhile: this tab's Empty, of what it was shown, removes nothing.
                self.deleted(folder, "IMG_0004.jpg")
                bin_.get_by_role("button", name="Empty the bin...").click()
                question.get_by_text("Remove all 2 files", exact=False).wait_for(timeout=SETTLED_MS)
                self.look(page, "bin-empty-all-asked-" + name)
                question.locator("[data-choice=ok]").click()
                bin_.locator(".settings-bin-status", has_text="changed since it was listed").wait_for(timeout=SETTLED_MS)
                bin_.locator(".settings-bin-summary", has_text="3 files").wait_for(timeout=SETTLED_MS)
                self.assertEqual(["IMG_0002.jpg", "IMG_0003.jpg", "IMG_0004.jpg"], self.kept_names(), "nothing removed")

                bin_.get_by_role("button", name="Empty the bin...").click()
                question.get_by_text("Remove all 3 files", exact=False).wait_for(timeout=SETTLED_MS)
                question.locator("[data-choice=ok]").click()
                bin_.locator(".settings-bin-status", has_text="Removed 3 files").wait_for(timeout=SETTLED_MS)
                bin_.locator(".settings-bin-summary", has_text="Nothing is kept.").wait_for(timeout=SETTLED_MS)
                self.assertTrue(bin_.get_by_role("button", name="Empty the bin...").is_disabled())
                self.assertEqual([], self.kept_names())
                self.fits(page, viewport)
                self.look(page, "bin-emptied-" + name)
        runs = [run.changed["changed"] for run in job_runs.runs(self.library, job=recurring.EMPTIED)]
        self.assertEqual([3, 1, 3, 1], runs, "each Empty that removed is one run, counting what went")
        self.assertEqual([], self.errors)

    def test_saving_the_days_a_photo_is_kept_shows_the_new_day_each_file_goes(self):
        for (name, viewport), days in zip(WIDTHS, (14, 21)):
            with self.subTest(width=name):
                self.deleted("2026 Harbour " + name, "IMG_0001.jpg")
                page = self.opened(LOCAL + "/library/workbench/#admin/settings/library", viewport)
                bin_ = page.locator(".settings-group[data-group=deleted] .settings-bin")
                goes = lambda kept: time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(NOW + (kept + 1) * DAY))  # noqa: E731
                held = library_settings.of(self.library).values["deleted.keep_days"]
                bin_.locator(".settings-bin-days", has_text="goes " + goes(int(held))).first.wait_for(
                    state="attached", timeout=SETTLED_MS)
                page.locator('[data-setting="deleted.keep_days"]').fill(str(days))
                page.locator("#btn-settings-save").click()
                page.locator(".settings-status", has_text="Saved 1 setting(s).").wait_for(timeout=SETTLED_MS)
                shown = bin_.locator(".settings-bin-days", has_text="goes " + goes(days))
                shown.first.wait_for(state="attached", timeout=SETTLED_MS)
                self.assertEqual(shown.count(), bin_.locator(".settings-bin-days").count(), "every file: the new day")
                bin_.locator(".settings-bin-details summary").click()
                bin_.scroll_into_view_if_needed()
                self.fits(page, viewport)
                self.look(page, "bin-days-saved-" + name)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
