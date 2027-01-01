"""The admin opens Status > Libraries in a real browser, in a home of two libraries while an index writes one of them
(I107; docs/plans/storage-view.md, SV1): each row's Database says what its file takes with its `-wal`, its Photos the
count and their size as indexed (in units of 1,024, as every page says a size: #6562), and below the rows what the libraries, their photos and the snapshots take together;
the row written, opened, says how much of it is its write-ahead log, every page of which a checkpoint has
written into the file without shrinking it. At 1440x900 and at 390x844, within the
window, with no error on the page. What jsdom cannot see: the column's width beside the others, the phone's blocks.

Chromium (Playwright) loads this PC's pages, every request answered by the app through Flask's test client (no port, no
thread), in a home of its own. With TAGPUP_SCREENSHOTS naming a folder, the tab at each width is saved there. Fictional
names only.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_a_stranger_sees_the_shared_page_in_a_browser import SETTLED_MS  # noqa: E402
from test_going_through_status_s_tabs_in_a_browser import STATUS, WIDTHS, StatusInABrowser  # noqa: E402
import photo_rows  # noqa: E402
import web_client  # noqa: E402

from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db  # noqa: E402

#: The photos of each library, by their sizes in bytes.
PHOTOS = {"library": (1_500_000, 2_500_000), "meadow": (7_000_000,)}


class TheLibrariesSizes(StatusInABrowser):

    def served(self):
        app, self.home = web_client.app_for(self)
        library_actions.create(self.home.library("meadow.db"))
        self.writing = db.connect(self.home.library("meadow.db"))   # the server, holding the library open as it does
        self.addCleanup(self.writing.close)
        for library, sizes in PHOTOS.items():
            folder = os.path.join(self.home.root, "Pictures", library)
            os.makedirs(folder)
            conn = db.connect(self.home.library(library + ".db"))
            try:
                for at, size in enumerate(sizes):
                    path = os.path.join(folder, "IMG_%04d.jpg" % at)
                    with open(path, "wb") as handle:
                        handle.write(b"\0" * size)
                    photo_rows.add_read(conn, path, {"EXIF:DateTimeOriginal": "2024:07:04 10:00:00"})
                conn.commit()
            finally:
                conn.close()
        busy, log, written = self.writing.execute("PRAGMA wal_checkpoint(FULL)").fetchone()
        self.assertEqual((0, log), (busy, written), "every page of meadow's log written into its file")
        return app

    def cells(self, page, library):
        return page.locator('tr.library-row[data-library="%s"] td' % library).all_inner_texts()

    def assertBytes(self, said, count):
        """`said` ("1.2 MB", "350 KB") is `count` bytes, as near as its digits go."""
        value, unit = said.split()
        self.assertAlmostEqual(float(value), count / {"KB": 1024, "MB": 1024 ** 2}[unit], delta=0.051 if "." in value else 0.51)

    def test_each_row_says_its_file_and_its_photos_and_the_line_below_the_rows_all_of_them(self):
        database = {name: db.on_disk(self.home.library(name + ".db")) for name in PHOTOS}
        self.assertGreater(database["meadow"][1], 0, "meadow's -wal keeps its size, written into the file")
        for name, viewport in WIDTHS:
            with self.subTest(width=name):
                page = self.opened(STATUS + "#libraries", viewport)
                self.on(page, "libraries", viewport)
                # The snapshots are asked beside the libraries: the line settled once they have answered.
                page.locator("#libraries-body p.total").get_by_text(re.compile(r"snapshots \d")).wait_for(timeout=SETTLED_MS)
                library, meadow = self.cells(page, "library"), self.cells(page, "meadow")
                self.assertIn("2 \u00b7 3.8 MB as indexed", library[1])
                self.assertIn("1 \u00b7 6.7 MB as indexed", meadow[1])
                for cells, (size, wal) in ((library, database["library"]), (meadow, database["meadow"])):
                    self.assertBytes(cells[2], size + wal)
                total = page.locator("#libraries-body p.total").inner_text()
                self.assertRegex(total, r"^Libraries \d+(\.\d)? [KM]B, their photos 10\.5 MB as indexed, snapshots 0 bytes$")
                self.assertBytes(total.split(",")[0][len("Libraries "):], sum(map(sum, database.values())))
                for each in PHOTOS:
                    page.locator('tr.library-row[data-library="%s"] button.open-library' % each).click()
                said = page.locator('tr.library-detail[data-library="meadow"] [data-part="database"]')
                said.wait_for(timeout=SETTLED_MS)
                whole, wal = said.inner_text().split("\n")[-1].split(" in its write-ahead log")[0].split(", of it ")
                self.assertBytes(whole, sum(database["meadow"]))
                self.assertBytes(wal, database["meadow"][1])
                page.locator('tr.library-detail[data-library="library"]').wait_for(timeout=SETTLED_MS)
                self.assertEqual(0, page.locator('tr.library-detail[data-library="library"] [data-part="database"]').count(),
                                 "the row whose -wal is empty says nothing of it")
                self.on(page, "libraries", viewport)
                self.look(page, "libraries-sizes-" + name)
        self.assertEqual([], self.errors)


if __name__ == "__main__":
    unittest.main()
