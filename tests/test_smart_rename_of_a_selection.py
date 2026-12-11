"""Smart Rename of a selection, in a library view and in a folder from the disk (docs/plans/workbench-cut-2-every-verb.md,
cut 2a; POST /api/folder/rename-photos with a `selection`, tagpup.services.photos.smart_rename).

The owner selects photos in a view -- a keyword, a person, a date, a held folder -- and Smart Renames them: one folder's
photos at a time (a selection across two folders is refused with one sentence and nothing is written), numbered in the
order they were taken by the index's Date Taken, never by their file times (#3769). Real JPEGs, rows as the indexer records
its reads (tests/photo_rows.py). Fictional names only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
import web_client  # noqa: E402
from PIL import Image  # noqa: E402

from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.store import db  # noqa: E402

RENAME = "/library/api/folder/rename-photos"


class ASelectionRenamed(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.db_path = self.home.library("library.db")
        self.regatta = os.path.join(self.home.root, "Photos", "Regatta")
        self.harbour = os.path.join(self.home.root, "Photos", "Harbour")
        # Named and stamped against the order they were taken: the earliest has the last name and the newest file time.
        self.early = self.jpeg(self.regatta, "z_early.jpg", mtime=2_000_000_000)
        self.late = self.jpeg(self.regatta, "a_late.jpg", mtime=1_000_000_000)
        self.quay = self.jpeg(self.harbour, "quay.jpg", mtime=1_500_000_000)
        taken = {self.early: "2024:06:01 09:00:00", self.late: "2024:06:02 09:00:00", self.quay: "2024:06:03 09:00:00"}
        self.ids = {}

        def index(conn):
            for folder in (self.regatta, self.harbour):
                photo_rows.hold(conn, folder)
            for path, when in taken.items():
                self.ids[path] = photo_rows.add_read(conn, path, {"EXIF:DateTimeOriginal": when})
        db.write_with_connection(self.db_path, index)

    def jpeg(self, folder, name, mtime):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        Image.new("RGB", (8, 8), (30 * len(name), 90, 120)).save(path, "JPEG")
        os.utime(path, (mtime, mtime))
        return path

    def rename(self, selection, grouping="Regatta"):
        return self.client.post(RENAME, json={"selection": selection, "grouping": grouping})

    def test_a_view_selection_across_two_folders_is_refused_and_nothing_is_written(self):
        before = {folder: sorted(os.listdir(folder)) for folder in (self.regatta, self.harbour)}
        reply = self.rename({"ids": [self.ids[self.early], self.ids[self.quay]]})
        self.assertEqual(400, reply.status_code, reply.get_json())
        self.assertEqual(photo_actions.ONE_FOLDER % 2, reply.get_json()["error"])
        self.assertEqual(before, {folder: sorted(os.listdir(folder)) for folder in (self.regatta, self.harbour)})

    def test_a_views_photos_are_numbered_by_the_index_date_taken_not_by_file_time_or_name(self):
        reply = self.rename({"ids": [self.ids[self.late], self.ids[self.early]]})
        self.assertEqual(200, reply.status_code, reply.get_json())
        found = reply.get_json()
        self.assertNotIn("updated_photos", found, "a view reads its own photos again; no folder is scanned for it")
        renamed = {os.path.normcase(old): os.path.basename(new) for old, new in found["updated_paths"].items()}
        first, second = renamed[os.path.normcase(self.early)], renamed[os.path.normcase(self.late)]
        self.assertLess(first, second, "the earliest taken is numbered first")
        self.assertTrue(first.startswith("Regatta - 1"), first)

    def test_a_held_folders_view_by_its_source_is_one_folder(self):
        reply = self.rename({"source": {"kind": "folder", "value": self.regatta, "recursive": False}})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertEqual(2, len(reply.get_json()["updated_paths"]))

    def test_a_same_second_burst_is_numbered_the_same_from_a_view_and_from_the_disk(self):
        """#4081: two folders holding the same burst (one second, ids in the reverse of the names): the one renamed
        from a view's ids and the one renamed from the disk's scan (the page's body) number it in one order."""
        burst = {}
        for label in ("ViewSide", "DiskSide"):
            folder = os.path.join(self.home.root, "Photos", label)
            burst[label] = [self.jpeg(folder, name, mtime=1_600_000_000) for name in ("IMG_0003.jpg", "IMG_0001.jpg",
                                                                                      "IMG_0002.jpg")]
        ids = {}

        def index(conn):
            for label, made in burst.items():
                photo_rows.hold(conn, os.path.dirname(made[0]))
                for path in made:
                    ids[path] = photo_rows.add_read(conn, path, {"EXIF:DateTimeOriginal": "2024:07:01 10:00:00"})
        db.write_with_connection(self.db_path, index)

        from_view = self.rename({"ids": [ids[path] for path in burst["ViewSide"]]}, "Burst")
        from_disk = self.client.post(RENAME, json={"selection": {"paths": burst["DiskSide"]}, "grouping": "Burst"})
        self.assertEqual((200, 200), (from_view.status_code, from_disk.status_code), (from_view.get_json(),
                                                                                       from_disk.get_json()))

        def numbering(reply, made):
            renamed = {os.path.normcase(old): os.path.basename(new) for old, new in reply.get_json()["updated_paths"].items()}
            return [renamed[os.path.normcase(path)].split(" - ")[1][:1] for path in sorted(made, key=os.path.basename)]
        self.assertEqual(["1", "2", "3"], numbering(from_disk, burst["DiskSide"]), "the disk numbers by name")
        self.assertEqual(numbering(from_disk, burst["DiskSide"]), numbering(from_view, burst["ViewSide"]))

    def test_the_old_body_of_paths_alone_is_refused_and_nothing_is_renamed(self):
        before = sorted(os.listdir(self.regatta))
        old = self.client.post(RENAME, json={"folder_path": self.regatta, "photo_paths": [self.late, self.early],
                                             "grouping": "Regatta"})
        self.assertEqual(400, old.status_code, old.get_json())
        self.assertEqual(before, sorted(os.listdir(self.regatta)))

    def test_a_folders_selection_by_paths_is_numbered_in_its_scans_order(self):
        reply = self.client.post(RENAME, json={"selection": {"paths": [self.late, self.early]}, "grouping": "Regatta"})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertEqual(2, len(reply.get_json()["updated_photos"]))
        names = sorted(os.listdir(self.regatta))
        self.assertTrue(names[0].startswith("Regatta - 1"), names)


if __name__ == "__main__":
    unittest.main()
