"""A root across two filesystems on a Linux server (Files, F25; docs/plans/linux-install.md, M1): the mounts under a root
are read from this process's own mount table (tagpup.core.mounts), and a mount is confirmed only by its line there -- a
filesystem of its own, or a folder of its parent's disk other than the one it is mounted on -- and a listing
(tagpup.files.shares.mounts_under). Linux only: on Windows no mount table is read and this file skips; the rule a sync
keeps with these facts, by injected tables, is tests/test_a_mount_under_a_root_not_confirmed.py.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tagpup.core import mounts  # noqa: E402
from tagpup.files import shares  # noqa: E402


@unittest.skipUnless(sys.platform.startswith("linux"), "the mount table and the devices of a Linux server")
class TheMountsUnderARootOnLinux(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="tagpup_mounts_")
        self.addCleanup(os.rmdir, self.root)
        self.year = os.path.join(self.root, "2025")
        os.mkdir(self.year)
        self.addCleanup(os.rmdir, self.year)
        self.table = mounts.read()
        # The filesystem the root is on, as the table gives it: a bind of the year's folder shows that folder of it.
        self.on = mounts.on(self.root, self.table)

    def with_the_year(self, source, device=None):
        """The table with the year's folder a mount of `device` (the root's filesystem's) showing its folder `source`:
        a line a container started with the folder bound on its own has."""
        return self.table + [mounts.Mount(self.year, self.on.kind, device or self.on.device, source)]

    def test_the_mount_table_is_this_processs_own(self):
        kinds = {mount.point: mount.kind for mount in self.table}
        self.assertIn("/", kinds)
        self.assertEqual("proc", kinds.get("/proc"), kinds)
        self.assertTrue(shares._its_own(mounts.on("/proc", self.table), self.table))
        self.assertEqual("there", shares.mount_state("/proc"))

    def test_a_year_nothing_of_its_own_is_mounted_on_yet_is_named_and_the_root_itself_is_confirmed(self):
        self.assertEqual(shares.Mounts([], []), shares.mounts_under(self.root))
        # The year's folder bound on its own, its dataset not mounted: the mount shows the very folder of the root's
        # filesystem it is mounted on.
        shown = os.path.join(self.on.source, os.path.relpath(self.year, self.on.point))
        with mock.patch.object(mounts, "read", return_value=self.with_the_year(shown)):
            self.assertEqual(shares.Mounts([], [(self.year, shares.MOUNT_NOT_THERE_SENTENCE % self.year)]),
                             shares.mounts_under(self.root))

    def test_a_year_bound_from_another_folder_of_the_roots_disk_is_confirmed(self):
        with mock.patch.object(mounts, "read", return_value=self.with_the_year("/srv/archive/2025")):
            self.assertEqual(shares.Mounts([self.year], []), shares.mounts_under(self.root))

    def test_a_year_seen_before_and_in_no_line_now_is_not_confirmed(self):
        self.assertEqual(shares.Mounts([], [(self.year, shares.MOUNT_GONE_SENTENCE % (self.year, "2027-01-01"))]),
                         shares.mounts_under(self.root, {self.year: "2027-01-01"}))


if __name__ == "__main__":
    unittest.main()
