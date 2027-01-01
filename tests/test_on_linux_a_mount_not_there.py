"""A root across two filesystems on a Linux server (Files, F25; docs/plans/linux-install.md, M1): the mounts under a root
are read from this process's own mount table, and a mount is confirmed only by the devices as Linux gives them, its
own not its parent folder's, and a listing (tagpup.files.shares.not_confirmed). Linux only: on Windows no mount table is
read and this file skips; the rule a sync keeps with these facts is tests/test_sync.py's AMountUnderARoot.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tagpup.files import shares  # noqa: E402


@unittest.skipUnless(sys.platform.startswith("linux"), "the mount table and the devices of a Linux server")
class TheMountsUnderARootOnLinux(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="tagpup_mounts_")
        self.addCleanup(os.rmdir, self.root)
        self.year = os.path.join(self.root, "2025")
        os.mkdir(self.year)
        self.addCleanup(os.rmdir, self.year)

    def test_the_mount_table_is_this_processs_own(self):
        table = dict(shares._mount_table())
        self.assertIn("/", table)
        self.assertEqual("proc", table.get("/proc"), table)

    def test_a_mount_is_there_by_its_own_device_and_a_folder_nothing_is_mounted_on_is_not(self):
        self.assertEqual("there", shares.mount_state("/proc"))
        self.assertEqual("not there", shares.mount_state(self.year))

    def test_a_year_nothing_is_mounted_on_yet_is_named_and_the_root_itself_is_confirmed(self):
        self.assertEqual([], shares.not_confirmed(self.root))
        # The year's mount point is in the table (a child dataset, or a bind mount a container was started with) and
        # nothing is mounted on it yet: the folder seen is the one on the root's own disk.
        table = shares._mount_table() + [(self.year, "zfs")]
        with mock.patch.object(shares, "_mount_table", return_value=table):
            self.assertEqual([(self.year, shares.MOUNT_NOT_THERE_SENTENCE % self.year)], shares.not_confirmed(self.root))


if __name__ == "__main__":
    unittest.main()
