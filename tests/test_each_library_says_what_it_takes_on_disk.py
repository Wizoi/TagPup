"""The admin opens Status > Libraries in a home of two libraries, while another program holds one of them whole and an
index adds a photo to the other (Integration, I107; docs/plans/storage-view.md, SV1): each row says what its file takes
on disk, with its `-wal`, and what its photos take as indexed; the library held says it cannot be read just now ("database
is locked") and still gives its file's size (two stats, which no lock stops), its photos' size not read and never 0; a
photo added and the row asked again gives the new total, the total read once a change of the photos
(tagpup.store.generations), not once a look; a library no process has open has no `-wal`, which is 0; one written while
the server holds it open keeps its `-wal`'s size once every page of it is written into the file (a checkpoint never
shrinks it); an empty library's photos take 0 bytes; a library whose file is gone by the time it is looked at says so,
never 0.

Every request through Flask's test client at this PC's door, in a home of its own. Fictional names only.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.services import home_status  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db  # noqa: E402

LOCAL = "http://localhost:8090"
LIBRARIES = "/api/activity/libraries"


class TwoLibrariesInOneHome(unittest.TestCase):

    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        library_actions.create(self.home.library("meadow.db"))
        self.pictures = os.path.join(self.home.root, "Pictures")
        quick = mock.patch.object(home_status, "LOOK_WAIT", 0.05)
        quick.start()
        self.addCleanup(quick.stop)
        built = home_status._PHOTOS_BYTES.build
        self.scans = []

        def counted(conn):
            self.scans.append(db.file_of(conn))
            return built(conn)
        scanned = mock.patch.object(home_status._PHOTOS_BYTES, "build", counted)
        scanned.start()
        self.addCleanup(scanned.stop)

    def photo(self, library, name, size):
        """A photo file of `size` bytes, read into `library` as the indexer records it."""
        folder = os.path.join(self.pictures, library)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "wb") as handle:
            handle.write(b"\0" * size)
        conn = db.connect(self.home.library(library + ".db"))
        try:
            photo_rows.add_read(conn, path, {"EXIF:DateTimeOriginal": "2024:07:04 10:00:00"})
            conn.commit()
        finally:
            conn.close()

    def rows(self):
        reply = self.client.get(LIBRARIES, base_url=LOCAL)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True)[:300])
        return {row["name"]: row for row in reply.get_json()["libraries"]}

    def on_disk(self, name):
        path = self.home.library(name + ".db")
        wal = path + "-wal"
        return {"bytes": os.stat(path).st_size, "wal_bytes": os.stat(wal).st_size if os.path.exists(wal) else 0}

    def held(self, name):
        """The library `name`, held whole by another connection until the test ends: the one hold a reader waits on in WAL
        (no index or backup of TagPup's takes it; the row says it cannot be read, the open's own sentence)."""
        holder = db.connect(self.home.library(name + ".db"))
        self.addCleanup(holder.close)
        holder.execute("PRAGMA locking_mode=EXCLUSIVE")
        holder.execute("BEGIN EXCLUSIVE")
        return holder

    def test_each_row_its_own_sizes_and_a_photo_added_read_again_once(self):
        self.photo("library", "IMG_0001.jpg", 1500)
        self.photo("library", "IMG_0002.jpg", 2500)
        rows = self.rows()
        self.assertEqual({"library", "meadow"}, set(rows))
        self.assertEqual((2, 4000), (rows["library"]["photos"], rows["library"]["photos_bytes"]))
        self.assertEqual((0, 0), (rows["meadow"]["photos"], rows["meadow"]["photos_bytes"]), "empty: 0, a number")
        for name in ("library", "meadow"):
            self.assertEqual(self.on_disk(name), rows[name]["database"], name)
            self.assertIsNone(rows[name]["error"])

        self.scans.clear()
        self.assertEqual(4000, self.rows()["library"]["photos_bytes"])
        self.assertEqual([], self.scans, "nothing changed: the total kept, no scan")

        self.photo("meadow", "IMG_0500.jpg", 7000)
        rows = self.rows()
        self.assertEqual((4000, 7000), (rows["library"]["photos_bytes"], rows["meadow"]["photos_bytes"]))
        self.assertEqual([os.path.normcase(self.home.library("meadow.db"))], [os.path.normcase(f) for f in self.scans],
                         "the library a photo was added to is scanned again, the other one kept")

    def test_a_library_held_mid_request_cannot_be_read_and_still_gives_its_files_size(self):
        self.photo("meadow", "IMG_0500.jpg", 7000)
        self.photo("library", "IMG_0001.jpg", 1500)
        self.held("meadow")
        rows = self.rows()
        meadow = rows["meadow"]
        self.assertIn("locked", meadow["error"])
        self.assertNotIn("photos_bytes", meadow, "not read: never 0, never made up")
        self.assertNotIn("photos", meadow)
        self.assertEqual(self.on_disk("meadow"), meadow["database"], "two stats, which no lock stops")
        self.assertGreater(meadow["database"]["bytes"], 0)
        self.assertEqual((None, 1500), (rows["library"]["error"], rows["library"]["photos_bytes"]), "the other row whole")

    def test_the_write_ahead_log_keeps_its_size_once_written_into_the_file(self):
        holder = db.connect(self.home.library("meadow.db"))     # the server, holding the library open as it does
        self.addCleanup(holder.close)
        self.photo("meadow", "IMG_0500.jpg", 7000)
        busy, log, written = holder.execute("PRAGMA wal_checkpoint(FULL)").fetchone()
        self.assertEqual((0, log), (busy, written), "every page of the log written into the file")
        database = self.rows()["meadow"]["database"]
        self.assertGreater(database["wal_bytes"], 0, "the log's size, which the checkpoint did not shrink")
        self.assertEqual(self.on_disk("meadow"), database)

    def test_a_library_no_process_has_open_has_no_wal_which_is_0(self):
        wal = self.home.library("meadow.db") + "-wal"
        self.assertFalse(os.path.exists(wal), "the library closed by every program: SQLite took its -wal away")
        self.assertEqual(0, self.rows()["meadow"]["database"]["wal_bytes"])
        self.assertEqual((os.stat(self.home.library("meadow.db")).st_size, 0), db.on_disk(self.home.library("meadow.db")))

    def test_a_library_whose_file_is_gone_by_the_look_says_so_never_0(self):
        gone = Library(self.home.library("tarn.db"))
        (row,) = home_status.libraries([gone])
        self.assertEqual({"error"}, set(row["database"]))
        self.assertTrue(row["error"])
        self.assertNotIn("photos_bytes", row)


if __name__ == "__main__":
    unittest.main()
