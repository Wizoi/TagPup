"""A root across two filesystems (Files, F25; docs/plans/linux-install.md, M1), by injected facts: the mount table a Linux
server gives, written as Linux writes it and read through tagpup.core.mounts, on any machine.

The owner's scenario: a NAS dataset a year under the root, the server started before one is mounted, and the watcher's
catch-up sync runs. A mount a sync confirmed is remembered in the home's mounts file (tagpup.store.mounts_seen); a later
whole sync that finds it named by no line of the table, showing nothing of its own, or not answering, removes no row,
says which mount in the log, is not in step and is tried again in an hour, as a share that did not answer is. A mounted
dataset, and a bind of another folder of the root's own disk, are synced as ever. A root added through a link is held
as one added by where it leads.
"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import files_table  # noqa: E402
import own_home  # noqa: E402
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402

from tagpup.core import mounts, paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import metadata, shares  # noqa: E402
from tagpup.services import job_runs as recorded_runs  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import sync  # noqa: E402
from tagpup.store import db, mounts_seen  # noqa: E402

THEN = 1_700_000_000


def _whole(_reader, file_paths, people=None, bakes=False):
    """Fields.whole, stood in for: every file read as holding nothing."""
    return [metadata.structure(path, {}, people, metadata.stamp_before_read(path)) for path in file_paths]


class AMountUnderARoot(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="mounts_")
        self.pictures = os.path.join(self.home.root, "Pictures")
        self.meet = os.path.join(self.pictures, "2024")
        self.year = os.path.join(self.pictures, "2025")
        for folder in (self.meet, self.year):
            os.makedirs(folder)
        self.db_path = self.home.library("library.db")
        library_actions.create(self.db_path)
        self.library = Library(self.db_path)
        files_table.standing_in(self)
        self.mounts_file = mounts_seen.file_in(self.library.folder)
        self.table = os.path.join(self.home.root, "mountinfo")
        patcher = mock.patch.object(mounts, "MOUNT_TABLE", self.table)
        patcher.start()
        self.addCleanup(patcher.stop)

    def mounted(self, *lines):
        """The mount table: the root's disk (device 8:1, shown whole at the root), then each (point, device, the folder
        of that device it shows) of `lines`, as /proc/self/mountinfo spells them: each point where it really is."""
        def spelled(folder):
            return os.path.realpath(folder).replace(os.sep, "/").replace(" ", chr(92) + "040")
        with open(self.table, "w", encoding="utf-8") as out:
            for n, (point, device, source) in enumerate([(self.pictures, "8:1", "/")] + list(lines)):
                out.write("%d 1 %s %s %s rw,relatime shared:%d - zfs tank/%d rw\n"
                          % (30 + n, device, spelled(source), spelled(point), n + 1, n))

    def photos(self, *paths):
        """The files on disk and their rows as a whole index leaves them, the library held under its root."""
        for path in paths:
            with open(path, "wb") as handle:
                handle.write(b"jpeg " + os.path.basename(path).encode())
            os.utime(path, (THEN, THEN))
        conn = db.connect(self.db_path)
        try:
            for path in paths:
                photo_rows.add_indexed(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        rl.convert_to_root(self.db_path, self.pictures)

    def run_sync(self, apply=True):
        with mock.patch("tagpup.files.field_values.Fields.whole", side_effect=_whole):
            return sync.sync(self.library, apply=apply, roots=[self.pictures])

    def held(self):
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            return conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
        finally:
            conn.close()

    def assert_held_back(self, result, rows, sentence_begins):
        self.assertTrue(result.ok, result.message())
        self.assertEqual(0, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(rows, self.held(), "a row under a mount not confirmed was removed")
        self.assertFalse(result.details["in_step"])
        failed = sync.could_not_look(result)
        self.assertEqual(recorded_runs.SHARE, failed.kind, "it is tried again in an hour, as a share is")
        self.assertIn("mount under a root not confirmed", failed.sentence)
        self.assertTrue(any(sentence_begins in line for line in self.logged), self.logged)

    def synced_logging(self, apply=True):
        with self.assertLogs("tagpup.services.sync", "INFO") as logs:
            result = self.run_sync(apply)
        self.logged = logs.output
        return result

    def test_a_dataset_seen_once_and_not_mounted_at_the_next_sync_keeps_its_rows(self):
        kept, year_photo = os.path.join(self.meet, "IMG_0001.jpg"), os.path.join(self.year, "IMG_0002.jpg")
        self.photos(kept, year_photo)
        self.mounted((self.year, "0:50", "/"))
        first = self.run_sync()
        self.assertTrue(first.ok and first.details["in_step"], first.details["counts"])
        day = time.strftime("%Y-%m-%d", time.gmtime())
        self.assertEqual({paths.stored(self.year): day}, mounts_seen.seen(self.mounts_file))

        # The server restarts before the year's dataset is mounted: its mount point is an empty folder, in no line.
        os.remove(year_photo)
        self.mounted()
        result = self.synced_logging()
        self.assert_held_back(result, 2, "was a mount under a root when a sync saw it on %s" % day)
        self.assertEqual(1, result.details["counts"]["not_looked_at"])

        # Mounted again, with a photo deleted meanwhile: that one row goes, as ever.
        os.remove(kept)
        with open(year_photo, "wb") as handle:
            handle.write(b"jpeg " + os.path.basename(year_photo).encode())
        os.utime(year_photo, (THEN, THEN))
        self.mounted((self.year, "0:50", "/"))
        again = self.run_sync()
        self.assertEqual(1, again.details["changed"]["removed"], again.details["counts"])
        self.assertEqual(1, self.held())

    def test_a_root_added_through_a_link_remembers_its_mount_and_keeps_its_rows(self):
        # The root added by a link to where the photos are (a home's Pictures to the pool's dataset, #6727): the table
        # names each mount where it really is, the rows and the remembered mount are spelled under the link.
        real = os.path.join(self.home.root, "tank")
        os.rename(self.pictures, real)
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(real, self.pictures)    # a junction: a link made with no right asked
        else:
            os.symlink(real, self.pictures, target_is_directory=True)
        self.assertNotEqual(paths.key(os.path.realpath(self.year)), paths.key(self.year))
        kept, year_photo = os.path.join(self.meet, "IMG_0001.jpg"), os.path.join(self.year, "IMG_0002.jpg")
        self.photos(kept, year_photo)
        self.mounted((self.year, "0:50", "/"))
        first = self.run_sync()
        self.assertTrue(first.ok and first.details["in_step"], first.details["counts"])
        day = time.strftime("%Y-%m-%d", time.gmtime())
        self.assertEqual({paths.stored(self.year): day}, mounts_seen.seen(self.mounts_file),
                         "the mount under a linked root was not remembered under the root's spelling")

        os.remove(year_photo)
        self.mounted()
        result = self.synced_logging()
        self.assert_held_back(result, 2, "was a mount under a root when a sync saw it on %s" % day)

    def test_a_dry_run_remembers_no_mount(self):
        self.photos(os.path.join(self.year, "IMG_0002.jpg"))
        self.mounted((self.year, "0:50", "/"))
        self.assertTrue(self.run_sync(apply=False).ok)
        self.assertEqual({}, mounts_seen.seen(self.mounts_file))
        self.assertFalse(os.path.exists(self.mounts_file), "a dry run made the mounts file")

    def test_a_mounts_file_that_cannot_be_read_removes_nothing_and_says_so(self):
        gone = os.path.join(self.meet, "IMG_0001.jpg")
        self.photos(gone, os.path.join(self.meet, "IMG_0002.jpg"))
        os.makedirs(os.path.dirname(self.mounts_file))
        conn = db.connect(self.mounts_file)      # a newer app's mounts file: of a version this one does not read
        try:
            conn.execute("PRAGMA user_version = 2")
            conn.execute("CREATE TABLE mounts_seen (point TEXT PRIMARY KEY, seen TEXT NOT NULL)")
            conn.commit()
        finally:
            conn.close()
        self.mounted()
        os.remove(gone)
        result = self.synced_logging()
        self.assert_held_back(result, 2, "The mounts file is of version 2, not 1")
        self.assertEqual(1, result.details["counts"]["missing"], "the row is reported missing, not removed")

    def test_a_mount_showing_only_the_folder_it_is_mounted_on_keeps_its_rows(self):
        year_photo = os.path.join(self.year, "IMG_0002.jpg")
        self.photos(os.path.join(self.meet, "IMG_0001.jpg"), year_photo)
        os.remove(year_photo)
        # The year's folder bound into the container on its own, its dataset not mounted: the root's disk, its folder.
        self.mounted((self.year, "8:1", "/2025"))
        result = self.synced_logging()
        self.assert_held_back(result, 2, "nothing of its own is mounted on it")
        self.assertEqual({}, mounts_seen.seen(self.mounts_file), "a mount not confirmed was remembered")

    def test_a_mount_that_does_not_answer_keeps_its_rows(self):
        year_photo = os.path.join(self.year, "IMG_0002.jpg")
        self.photos(os.path.join(self.meet, "IMG_0001.jpg"), year_photo)
        os.remove(year_photo)
        self.mounted((self.year, "0:50", "/"))
        with mock.patch.object(shares, "_mounted", side_effect=OSError(5, "Input/output error")):
            result = self.synced_logging()
        self.assert_held_back(result, 2, "did not answer, or could not be read")

    def test_a_mounted_dataset_and_a_bind_of_another_folder_of_the_disk_are_synced_as_ever(self):
        gone_here, gone_there = os.path.join(self.meet, "IMG_0001.jpg"), os.path.join(self.year, "IMG_0003.jpg")
        self.photos(gone_here, os.path.join(self.meet, "IMG_0002.jpg"), gone_there,
                    os.path.join(self.year, "IMG_0004.jpg"))
        self.mounted((self.meet, "8:1", "/archive/2024"), (self.year, "0:50", "/"))
        os.remove(gone_here)
        os.remove(gone_there)
        result = self.run_sync()
        self.assertTrue(result.ok, result.message())
        self.assertEqual(2, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(2, self.held())
        self.assertIsNone(sync.could_not_look(result))
        self.assertEqual({paths.stored(self.meet), paths.stored(self.year)},
                         set(mounts_seen.seen(self.mounts_file)))


if __name__ == "__main__":
    unittest.main()
