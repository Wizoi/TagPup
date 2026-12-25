"""The admin reads Now and works on the libraries in a real browser (V81; docs/plans/admin-redesign.md, AR3): Now says the
doors and the version; on Libraries a row opened is synced, asked first; while its sync walks another library's row is
opened and the first's Sync now pressed again, which sends nothing; the sync over, the row says what it found with no
reload, lists the folder to review, and the Faces page opens on it in a tab of its own, its notice saying the one folder;
the folder ignored there and the page opened again, the notice is gone (the count is of what waits now, not the sync's
record).
At 1440x900 a table; at 390x844 a row is a block, each cell under its column's name; nothing scrolls sideways.

The recurring runner and the sync are the real ones, the walk held on an event while the admin presses; every request is
answered as test_going_through_status_s_tabs_in_a_browser answers them. Fictional names only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
from test_a_folders_refresh_syncs_it import THEN, WAIT, HeldRuntime  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import SETTLED_MS, STATUS, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup import launcher  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import settings  # noqa: E402
from tagpup.store import db, job_runs  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402

VERSION = "20261220-120000-aaaaaaaa"


class TheAdminSyncsALibraryFromItsRow(StatusInABrowser):

    def library(self, name):
        """A library of one indexed folder under its root, and a folder of two photos put beside it since the root was
        set (a folder there before is ignored as the root is set)."""
        root = os.path.join(self.home.root, "Pictures", name)
        db_path = self.home.library(name + ".db")
        library_actions.create(db_path)
        library = Library(db_path)
        (held,) = self.photos(root, "2019 Regatta", 1)
        conn = db.connect(db_path)
        try:
            photo_rows.add_indexed(conn, held, {})
            conn.commit()
        finally:
            conn.close()
        settings.change(library, {settings.ROOTS: root})
        self.photos(root, "Scans of the pier", 2)
        return library

    def photos(self, root, folder, count):
        os.makedirs(os.path.join(root, folder))
        made = [os.path.join(root, folder, "IMG_%04d.jpg" % n) for n in range(count)]
        for path in made:
            with open(path, "wb") as handle:
                handle.write(b"jpeg " + path.encode())
            os.utime(path, (THEN, THEN))
        return made

    def served(self):
        self.home = own_home.for_test(self, prefix="sync_a_row_")
        doors = mock.patch.dict(os.environ, {"TAGPUP_REMOTE_HOSTS": "photos.example.org,open.example.org",
                                             "TAGPUP_PUBLIC_HOST": "open.example.org"})
        doors.start()
        self.addCleanup(doors.stop)
        with open(os.path.join(self.installed, "current.txt"), "w", encoding="utf-8") as handle:
            handle.write(VERSION)
        launcher.write_json(os.path.join(self.installed, launcher.LAST_HAND_OVER), {
            "at": "2026-12-20 12:01:02", "seconds": 14.2, "old": "20261218-080000-cccccccc", "new": VERSION})
        self.libraries = {name: self.library(name) for name in ("harbour", "lighthouse")}
        runtime = runtimes.Runtime()
        self.held = HeldRuntime(runtime, hold=True)
        self.addCleanup(self.ended)
        runner = recurring.Runner(lambda: list(self.libraries.values()), given={"runtime": self.held})
        app = web.create_app(runtime=runtime, lifecycle=Lifecycle(
            version=VERSION, runtime=runtime, background=runtimes.Background([(runtimes.RECURRING_JOBS, runner)])))
        app.testing = True
        return app

    def ended(self):
        """The sync let go, and its thread (Runner.start_job's) joined before the home goes."""
        self.held.release.set()
        for thread in threading.enumerate():
            if thread.name == "RunNowThread":
                thread.join(WAIT)

    def syncs(self, name):
        return len(job_runs.runs(self.libraries[name].path, recurring.SYNC))

    def test_now_read_a_row_synced_another_opened_and_its_folder_opened_to_review(self):
        for (width, viewport), name, other in zip(WIDTHS, ("harbour", "lighthouse"), ("lighthouse", "harbour")):
            with self.subTest(width=width):
                self.held.entered.clear()
                self.held.release.clear()
                page = self.opened(STATUS + "?every=200", viewport)
                self.on(page, "now", viewport)
                doors = page.locator("#doors-body")
                for said in ("This PC", "photos.example.org", "open.example.org"):
                    self.assertIn(said, doors.inner_text())
                self.assertIn("The last install's, 2026-12-20 12:01:02, took 14 s", page.locator("#version-body").inner_text())
                self.look(page, "ar3-now-" + width)

                page.locator("#tab-libraries").click()
                self.on(page, "libraries", viewport)
                row = page.locator("tr.library-row[data-library=%s]" % name)
                self.assertEqual("block" if width == "phone" else "table-row", row.evaluate("e => getComputedStyle(e).display"))
                self.look(page, "ar3-rows-" + width)
                row.get_by_role("button", name=name).click()
                detail = page.locator("tr.library-detail[data-library=%s]" % name)
                sync_now = detail.locator("button.run-now")
                sync_now.click()
                self.assertEqual(0, self.syncs(name), "synced before it was confirmed")
                detail.get_by_role("button", name="Run", exact=True).click()
                detail.get_by_text("Started (run").wait_for(timeout=SETTLED_MS)
                self.assertTrue(self.held.entered.wait(WAIT), "the sync never began")
                page.get_by_role("button", name=other).click()
                row.get_by_text("sync", exact=False).first.wait_for(timeout=SETTLED_MS)
                page.wait_for_function("name => document.querySelector(`tr.library-detail[data-library=${name}] button.run-now`)"
                                       ".disabled", arg=name, timeout=SETTLED_MS)
                sync_now.dispatch_event("click")
                self.assertEqual(0, detail.locator(".confirm").count(), "asked again while it runs")
                self.assertTrue(page.locator("tr.library-detail[data-library=%s]" % other).is_visible())
                self.assertEqual(1, self.syncs(name))
                self.on(page, "libraries", viewport)
                self.look(page, "ar3-syncing-" + width)

                self.held.release.set()
                row.get_by_text("1 folder to review").wait_for(timeout=SETTLED_MS)
                self.assertTrue(detail.is_visible(), "the row opened was closed as the sync ended")
                detail.get_by_role("button", name="List them").click()
                detail.locator(".review-list").get_by_text("Scans of the pier").wait_for(timeout=SETTLED_MS)
                self.assertIn("2 photos", detail.locator(".review-list").inner_text())
                self.on(page, "libraries", viewport)
                self.look(page, "ar3-reviewed-" + width)
                with page.context.expect_page() as opening:
                    detail.get_by_role("link", name="Review on the Faces page").click()
                faces = opening.value
                faces.locator("#review-modal").get_by_text("Scans of the pier").wait_for(timeout=SETTLED_MS)
                self.assertIn("/%s/faces/?review=1" % name, faces.url)
                faces.wait_for_load_state("networkidle")
                self.assertEqual("1 folder to review", faces.locator("#review-notice").inner_text())
                faces.locator("#review-modal .review-folder").get_by_role("button", name="Ignore").click()
                faces.locator("#review-modal").get_by_text("No folders to review").wait_for(timeout=SETTLED_MS)
                faces.goto(faces.url.split("?")[0])      # plain: ?review=1 would open the dialog, whose walk sets the notice
                faces.wait_for_load_state("networkidle")
                self.assertTrue(faces.locator("#review-notice").evaluate("e => e.classList.contains('hidden')"),
                                "the notice says the sync's count after the folder was ignored")
                self.look(faces, "ar5-faces-notice-gone-" + width)
                page.context.close()
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
