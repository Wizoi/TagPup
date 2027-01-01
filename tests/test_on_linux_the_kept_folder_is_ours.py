"""On a Linux server TagPup's bin is TagPup's own (scenario F22; run on GitHub's Linux job, skipped elsewhere).

A photo deleted is renamed into <root>/.tagpup-deleted/<the UTC day>/..., and the kept folder and its day folder are
made 0700, owned by TagPup's user, so a file-share user cannot read what was deleted or plant in it. A kept folder that
is a symlink, or open to its group or others, refuses the delete with a sentence, nothing moved. A share user who
could still plant a symlink in the bin (root, or TagPup's own user) plants one in an old day folder: expiry removes the
link and never what it points at, and a day folder that is itself a symlink is never followed. A root that is a
symlink onto another filesystem keeps its deletes at its one kept folder (the first cut took the link's disk for the
photos': refused directly in it, a kept folder per first-level folder below it, never expired). The rest of the bin, on
any machine: tests/test_a_deleted_photo_is_kept_for_its_days.py. Files made here, in a folder of the test's own.
"""
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tagpup.core import paths  # noqa: E402
from tagpup.files import recycle_bin  # noqa: E402

DAY = 24 * 3600


@unittest.skipUnless(sys.platform.startswith("linux"), "a Linux server's bin; run on GitHub's Linux job")
class TheBinOnLinux(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="tagpup_bin_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.root = os.path.join(self.folder, "Pictures")
        self.kept = os.path.join(self.root, paths.DELETED_FOLDER)
        self.keeping = recycle_bin.Keeping((self.root,), 30, 5)
        self.outside = os.path.join(self.folder, "outside")
        os.makedirs(self.outside)
        self.target = self.file(os.path.join(self.outside, "IMG_0100.jpg"))
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)

    def file(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as out:
            out.write(b"\xff\xd8photo\xff\xd9")
        return path

    def photo(self, name="IMG_0001.jpg"):
        return self.file(os.path.join(self.root, "2026 Harbour", name))

    def test_a_delete_makes_the_kept_and_day_folders_0700_and_its_users(self):
        photo = self.photo()
        inode = os.stat(photo).st_ino
        went = recycle_bin.delete_file(photo, keeping=self.keeping)
        self.assertFalse(went["for_good"])
        day = os.path.join(self.kept, time.strftime(recycle_bin.DAY_FORMAT, time.gmtime()))
        for folder in (self.kept, day):
            st = os.lstat(folder)
            self.assertEqual((0o700, os.geteuid()), (stat.S_IMODE(st.st_mode), st.st_uid), folder)
        self.assertEqual(inode, os.stat(os.path.join(day, "2026 Harbour", "IMG_0001.jpg")).st_ino)

    def refused(self, why):
        photo = self.photo()
        with self.assertRaises(OSError) as refused:
            recycle_bin.delete_file(photo, keeping=self.keeping)
        self.assertIn("is not TagPup's own folder", str(refused.exception), why)
        self.assertTrue(os.path.isfile(photo), "nothing moved")

    def test_a_kept_folder_that_is_a_symlink_refuses_the_delete(self):
        os.makedirs(self.root)
        os.symlink(self.outside, self.kept)
        self.refused("a symlink")
        self.assertEqual(["IMG_0100.jpg"], os.listdir(self.outside))

    def test_a_kept_folder_open_to_others_refuses_the_delete(self):
        os.makedirs(self.kept)
        os.chmod(self.kept, 0o755)
        self.refused("open to others")

    def test_a_planted_symlink_in_an_old_day_is_unlinked_and_its_target_kept(self):
        old = os.path.join(self.kept, time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(time.time() - 40 * DAY)))
        os.makedirs(old, 0o700)
        os.chmod(self.kept, 0o700)
        self.file(os.path.join(old, "2026 Harbour", "IMG_0001.jpg"))
        os.symlink(self.target, os.path.join(old, "2026 Harbour", "planted.jpg"))
        os.symlink(self.outside, os.path.join(old, "planted folder"))
        linked_day = os.path.join(self.kept, time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(time.time() - 50 * DAY)))
        os.symlink(self.outside, linked_day)
        then = time.time() - 40 * DAY
        os.utime(old, (then, then))
        expired = recycle_bin.expire(self.keeping)
        self.assertEqual((1, 3, 0, 0), (expired.days, expired.files, expired.left, expired.away))
        self.assertFalse(os.path.lexists(old))
        self.assertTrue(os.path.islink(linked_day), "a day folder that is a link is never followed")
        self.assertEqual(["IMG_0100.jpg"], os.listdir(self.outside))
        self.assertTrue(os.path.isfile(self.target))

    def test_an_old_day_folder_open_to_others_is_left(self):
        old = os.path.join(self.kept, time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(time.time() - 40 * DAY)))
        os.makedirs(old)
        os.chmod(self.kept, 0o700)
        os.chmod(old, 0o777)
        self.file(os.path.join(old, "IMG_0001.jpg"))
        then = time.time() - 40 * DAY
        os.utime(old, (then, then))
        self.assertEqual(0, recycle_bin.expire(self.keeping).files)
        self.assertTrue(os.path.isdir(old))

    def test_a_root_that_is_a_symlink_onto_another_filesystem_keeps_its_deletes_where_the_daily_job_finds_them(self):
        # /srv/photos -> /mnt/tank/photos: the link is on one disk, its photos on another, and a rename into the bin
        # follows the link. Kept at the root's one kept folder, directly in it and a folder down alike, and expired.
        elsewhere = "/dev/shm"
        if not os.path.isdir(elsewhere) or os.stat(elsewhere).st_dev == os.stat(self.folder).st_dev:
            self.skipTest("no second filesystem to link a root onto")
        target = tempfile.mkdtemp(prefix="tagpup_tank_", dir=elsewhere)
        self.addCleanup(shutil.rmtree, target, True)
        os.symlink(target, self.root)
        flat = self.file(os.path.join(self.root, "IMG_0001.jpg"))
        down = self.photo("IMG_0002.jpg")
        for photo in (flat, down):
            self.assertFalse(recycle_bin.delete_file(photo, keeping=self.keeping)["for_good"])
        day = os.path.join(self.kept, time.strftime(recycle_bin.DAY_FORMAT, time.gmtime()))
        self.assertTrue(os.path.isfile(os.path.join(day, "IMG_0001.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(day, "2026 Harbour", "IMG_0002.jpg")))
        found, _away = recycle_bin.deleted_folders([self.root])
        self.assertEqual([self.kept], [kept.folder for kept in found])
        self.assertEqual(2, recycle_bin.expire(self.keeping, now=time.time() + 31 * DAY).files)


if __name__ == "__main__":
    unittest.main()
