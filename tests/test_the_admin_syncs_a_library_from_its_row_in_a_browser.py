"""The admin reads Now and works on the libraries in a real browser (V81; docs/plans/admin-redesign.md, AR3): Now says the
doors and the version; on Libraries a row opened is synced, asked first; while its sync walks another library's row is
opened and the first's Sync now pressed again, which sends nothing; the sync over, the row says what it found with no
reload. Then the folders to review, all in Admin (docs/plans/review-folders.md): Needs attention says two wait, its Review
folders leads to that library's row, open, both folders in view with no walk made; one is included (a double click, sent
once, the next folder untouched) and the other ignored, the count going with each; a reload opens nothing again; and a
folder made since is listed after a Sync now. A whole sync not in step says why on its row: the roots synced for the first
time (a new server's, #6835) apart from a folder not looked at (a mount not confirmed among the causes), and the names a
rename stopped part way holds.
At 1440x900 a table; at 390x844 a row is a block, each cell under its column's name; nothing scrolls sideways.

The recurring runner and the sync are the real ones, the walk held on an event while the admin presses; the index an
Include queues reads no photo; every request is answered as test_going_through_status_s_tabs_in_a_browser answers them.
Fictional names only.
"""
import os
import sys
import threading
import time
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import photo_rows  # noqa: E402
from test_a_folders_refresh_syncs_it import THEN, WAIT, HeldRuntime  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import LOCAL, SETTLED_MS, STATUS, WIDTHS, StatusInABrowser  # noqa: E402

from tagpup import launcher  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import settings  # noqa: E402
from tagpup.store import added_folders, db, job_runs  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402

VERSION = "20261220-120000-aaaaaaaa"
NAMES = ("harbour", "lighthouse")


class TheAdminSyncsALibraryFromItsRow(StatusInABrowser):

    def library(self, name):
        """A library of one indexed folder under its root, and two folders put beside it since the root was set
        (a folder there before is ignored as the root is set)."""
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
        self.photos(root, "Slides and negatives", 3)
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
        self.libraries = {name: self.library(name) for name in NAMES}
        index = mock.patch.object(runtimes, "index_folder", lambda *_, **__: lambda folder, report: Result())
        index.start()
        self.addCleanup(index.stop)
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

    def test_now_read_a_row_synced_another_opened_and_its_folders_reviewed(self):
        for (width, viewport), name, other in zip(WIDTHS, NAMES, NAMES[::-1]):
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
                row = page.locator('tr.library-row[data-library="%s"]' % name)
                self.assertEqual("block" if width == "phone" else "table-row", row.evaluate("e => getComputedStyle(e).display"))
                self.look(page, "ar3-rows-" + width)
                row.get_by_role("button", name=name).click()
                detail = page.locator('tr.library-detail[data-library="%s"]' % name)
                sync_now = detail.locator("button.run-now")
                sync_now.click()
                self.assertEqual(0, self.syncs(name), "synced before it was confirmed")
                detail.get_by_role("button", name="Run", exact=True).click()
                detail.get_by_text("Started (run").wait_for(timeout=SETTLED_MS)
                self.assertTrue(self.held.entered.wait(WAIT), "the sync never began")
                page.get_by_role("button", name=other).click()
                row.get_by_text("sync", exact=False).first.wait_for(timeout=SETTLED_MS)
                page.wait_for_function("name => document.querySelector(`tr.library-detail[data-library='${name}'] button.run-now`)"
                                       ".disabled", arg=name, timeout=SETTLED_MS)
                sync_now.dispatch_event("click")
                self.assertEqual(0, detail.locator(".confirm").count(), "asked again while it runs")
                self.assertTrue(page.locator('tr.library-detail[data-library="%s"]' % other).is_visible())
                self.assertEqual(1, self.syncs(name))
                self.on(page, "libraries", viewport)
                self.look(page, "ar3-syncing-" + width)

                self.held.release.set()
                row.get_by_text("2 folders to review").wait_for(timeout=SETTLED_MS)
                self.assertTrue(detail.is_visible(), "the row opened was closed as the sync ended")
                self.reviewed_from_needs_attention(page, name, width, viewport)
                page.context.close()
        self.assertEqual([], self.errors)

    def test_a_whole_sync_not_in_step_says_why_on_its_row(self):
        # A new server's first whole sync of two roots (M3), started before a year's dataset was mounted (F25), and a
        # Smart Rename stopped part way (#6707).
        name = NAMES[0]
        job_runs.record_sync(self.libraries[name].path, job_runs.stamp(time.time()), whole=True, in_step=False,
                             found={"not_looked_at": 4, "folders_not_looked_at": 3, "roots_not_recorded": 2, "renaming": 3},
                             changed={"rows": 0})
        for width, viewport in WIDTHS:
            with self.subTest(width=width):
                page = self.opened(STATUS + "#libraries", viewport)
                self.on(page, "libraries", viewport)
                page.locator('tr.library-row[data-library="%s"]' % name).get_by_role("button", name=name).click()
                line = page.locator('tr.library-detail[data-library="%s"] .fact' % name, has_text="Last whole sync")
                line.get_by_text("3 names held by a rename not finished").wait_for(timeout=SETTLED_MS)
                said = " ".join(line.inner_text().split())
                self.assertIn("not in step", said)
                self.assertIn("2 roots with no mounts recorded by an earlier sync: nothing removed under them. A sync "
                              "that confirms every mount under a root records it, and the one after removes what is gone",
                              said)
                self.assertIn("1 folder not looked at (a share not answering, a folder not listable, or a mount not "
                              "confirmed)", said)
                self.assertIn("(until it ends, or TagPup's next start settles it)", said)
                box = line.bounding_box()
                self.assertLessEqual(box["x"] + box["width"], viewport["width"], "the line runs off the window")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), viewport["width"])
                self.look(page, "why-not-in-step-" + width)
                page.context.close()
        self.assertEqual([], self.errors)

    def reviewed_from_needs_attention(self, page, name, width, viewport):
        sent = []
        page.on("request", lambda request: sent.append((request.method, urlsplit(request.url).path)))
        page.goto(LOCAL + "/%s/workbench/#admin" % name)
        item = page.locator('.admin-item[data-key="review:%s"]' % name)
        item.get_by_text("%s has 2 folders waiting for review" % name).wait_for(timeout=SETTLED_MS)
        item.get_by_role("link", name="Review folders").click()

        self.on(page, "libraries", viewport)
        review = page.locator('tr.library-detail[data-library="%s"] [data-part="review"]' % name)
        review.get_by_text("Slides and negatives").wait_for(timeout=SETTLED_MS)
        lines = review.locator("li")
        self.assertEqual(2, lines.count())
        self.assertIn("2 photos", lines.nth(0).inner_text())
        self.assertIn("3 photos", lines.nth(1).inner_text())
        self.assertIn("Sync now looks again", review.inner_text())
        self.assertEqual("/activity/#libraries", page.evaluate("location.pathname + location.search + location.hash"))
        self.assertEqual(1, len(page.context.pages), "Review folders left Admin's tab")
        self.assertEqual("review", page.evaluate("document.activeElement.dataset.part"))
        for line in lines.all():
            box = line.bounding_box()
            self.assertTrue(0 <= box["y"] and box["y"] + box["height"] <= viewport["height"], ("out of view", box))
            self.assertLessEqual(box["x"] + box["width"], viewport["width"])
        self.looked_at_in_both_themes(page, "review-" + width)

        row = page.locator('tr.library-row[data-library="%s"]' % name)
        lines.nth(0).get_by_role("button", name="Include").dblclick()
        row.get_by_text("1 folder to review").wait_for(timeout=SETTLED_MS)
        self.assertEqual(1, lines.count())
        self.assertIn("Slides and negatives", lines.inner_text())
        lines.get_by_role("button", name="Ignore").click()
        review.get_by_text("None: every folder found").wait_for(timeout=SETTLED_MS)
        self.assertNotIn("to review", row.inner_text())
        at = "/%s/api/sync/review" % name
        self.assertEqual([("POST", at + "/include"), ("POST", at + "/ignore")], [each for each in sent if "/sync/review" in each[1]])
        self.assertEqual((1, 1), self.settled(name))
        self.look(page, "review-none-" + width)

        page.reload()
        row.wait_for(timeout=SETTLED_MS)
        page.wait_for_load_state("networkidle")
        self.assertEqual((0, "BODY"), (review.count(), page.evaluate("document.activeElement.tagName")), "asked for once")

        self.photos(os.path.join(self.home.root, "Pictures", name), "Box from the attic", 1)
        row.get_by_role("button", name=name).click()
        detail = page.locator('tr.library-detail[data-library="%s"]' % name)
        detail.locator("button.run-now").click()
        detail.get_by_role("button", name="Run", exact=True).click()
        review.get_by_text("Box from the attic").wait_for(timeout=SETTLED_MS)
        self.assertEqual(1, lines.count())

    def looked_at_in_both_themes(self, page, name):
        for theme in ("light", "dark"):
            page.evaluate("theme => window.tagpupTheme.choose(theme)", theme)
            self.look(page, "%s-%s" % (name, theme))

    def settled(self, name):
        """How many folders the library `name` was given beside the first, and how many it ignores."""
        library = self.libraries[name]
        conn = db.connect(library.path)
        try:
            added = [each for each, _under in added_folders.every(conn) if "Scans of the pier" in each]
        finally:
            conn.close()
        return len(added), len(settings.read(library).ignored)


if __name__ == "__main__":
    unittest.main()
