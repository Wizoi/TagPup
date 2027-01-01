"""A root on a network filesystem (Files, F29; docs/plans/linux-install.md, M2), by injected facts: the mount table a
Linux server gives, written as Linux writes it and read through tagpup.core.mounts, on any machine.

The owner's scenario: on a Linux server the owner adds a folder on an NFS or SMB mount as a root, and a root placed
while its folder was on this machine's disk is later an NFS mount. A look at a network filesystem is not bounded on
Linux (nothing there is a share), so a folder on one is refused where a root is added, in a sentence naming its kind,
and a placed one is not walked: said, not looked at, its rows kept. On Windows there is no table and nothing changes.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import files_table  # noqa: E402
import own_home  # noqa: E402
import photo_rows  # noqa: E402
import roots_library as rl  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import mounts, paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import metadata, shares  # noqa: E402
from tagpup.services import job_runs as recorded_runs  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import sync  # noqa: E402
from tagpup.store import db  # noqa: E402

THEN = 1_700_000_000


def _whole(_reader, file_paths, people=None, bakes=False):
    """Fields.whole, stood in for: every file read as holding nothing."""
    return [metadata.structure(path, {}, people, metadata.stamp_before_read(path)) for path in file_paths]


class ARootOnANetworkMount(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="network_")
        self.pictures = os.path.join(self.home.root, "Pictures")
        self.harbour = os.path.join(self.pictures, "2025 Harbour")
        os.makedirs(self.harbour)
        self.db_path = self.home.library("library.db")
        library_actions.create(self.db_path)
        self.library = Library(self.db_path)
        files_table.standing_in(self)
        self.table = os.path.join(self.home.root, "mountinfo")
        patcher = mock.patch.object(mounts, "MOUNT_TABLE", self.table)
        patcher.start()
        self.addCleanup(patcher.stop)

    def mounted(self, *lines):
        """The mount table: this machine's disk (ext4, device 8:1) at the home, then each (point, kind) of `lines`, a
        filesystem of its own, as /proc/self/mountinfo spells them: each point where it really is."""
        def spelled(folder):
            return os.path.realpath(folder).replace(os.sep, "/").replace(" ", chr(92) + "040")
        with open(self.table, "w", encoding="utf-8") as out:
            for n, (point, kind) in enumerate([(self.home.root, "ext4")] + list(lines)):
                out.write("%d 1 0:%d / %s rw,relatime shared:%d - %s server:/export/%d rw\n"
                          % (30 + n, 60 + n, spelled(point), n + 1, kind, n))

    def photos(self, *names):
        """The files in the harbour folder and their rows as a whole index leaves them, the library's root Pictures."""
        made = [os.path.join(self.harbour, name) for name in names]
        for path in made:
            with open(path, "wb") as handle:
                handle.write(b"jpeg " + os.path.basename(path).encode())
            os.utime(path, (THEN, THEN))
        conn = db.connect(self.db_path)
        try:
            for path in made:
                photo_rows.add_indexed(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        rl.convert_to_root(self.db_path, self.pictures)
        return made

    def rows(self):
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            return conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
        finally:
            conn.close()

    def run_sync(self):
        with mock.patch("tagpup.files.field_values.Fields.whole", side_effect=_whole):
            return sync.sync(self.library, apply=True, roots=[self.pictures])

    def assert_refused_as_a_root(self, folder, kind):
        said = shares.ON_A_NETWORK_FILESYSTEM_SENTENCE % (paths.stored(folder), kind)
        # The Roots dialog's set, a new library made with its root, and the one check of the folder routes.
        placed = roots_service.set_root(self.library, "pictures", folder, rl.machine(), apply=True)
        self.assertEqual(said, placed.refused)
        self.assertIn("is on a network filesystem (%s)" % kind, placed.message())
        made = library_actions.create(self.home.library("club.db"), root=("club", folder), machine=rl.machine())
        self.assertEqual(said, made.refused)
        self.assertFalse(os.path.exists(self.home.library("club.db")), "a library was made with the refused root")
        self.assertEqual(said, photo_actions.folder_refusal(folder).refused)
        self.assertEqual({}, config.machine_roots(), "the machine's map was written for a refused root")

    def test_adding_a_folder_on_an_nfs_or_smb_mount_as_a_root_is_refused_in_a_sentence_naming_its_kind(self):
        for kind in ("nfs4", "cifs", "fuse.sshfs"):
            with self.subTest(kind=kind):
                self.mounted((self.pictures, kind))
                self.assert_refused_as_a_root(self.pictures, kind)
                self.assert_refused_as_a_root(self.harbour, kind)

    def test_a_folder_reached_through_a_link_onto_an_nfs_mount_is_refused_by_where_it_leads(self):
        nas = os.path.join(self.home.root, "nas")
        os.rename(self.pictures, nas)
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(nas, self.pictures)    # a junction: a link made with no right asked
        else:
            os.symlink(nas, self.pictures, target_is_directory=True)
        self.mounted((nas, "nfs4"))
        self.assert_refused_as_a_root(self.pictures, "nfs4")

    def test_a_placed_root_now_on_an_nfs_mount_is_not_walked_and_keeps_its_rows(self):
        gone, _kept = self.photos("IMG_0001.jpg", "IMG_0002.jpg")
        os.remove(gone)
        with open(os.path.join(self.harbour, "IMG_0003.jpg"), "wb") as handle:
            handle.write(b"jpeg new")
        self.mounted((self.pictures, "nfs4"))
        listed = mock.patch.object(shares, "listing", wraps=shares.listing)
        with self.assertLogs("tagpup.services.sync", "INFO") as logs, listed as listing:
            result = self.run_sync()
        self.assertTrue(result.ok, result.message())
        self.assertEqual([], [call for call in listing.call_args_list
                              if paths.is_under(call.args[0], self.pictures) or paths.same(call.args[0], self.pictures)],
                         "a folder on the network filesystem was listed")
        counts = result.details["counts"]
        self.assertEqual((0, 0, 1), (result.details["changed"]["removed"], counts["new"], counts["folders_not_looked_at"]),
                         counts)
        self.assertEqual(2, self.rows(), "a row under a root not walked was removed")
        self.assertFalse(result.details["in_step"])
        self.assertEqual(recorded_runs.SHARE, sync.could_not_look(result).kind)
        self.assertTrue(any("is on a network filesystem (nfs4)" in line and "It is not walked" in line
                            for line in logs.output), logs.output)

    def test_on_windows_with_no_mount_table_and_on_a_local_disk_nothing_changes(self):
        for table in ("none", "local"):
            with self.subTest(table=table):
                if table == "local":
                    self.mounted((self.pictures, "zfs"))
                self.assertIsNone(photo_actions.folder_refusal(self.pictures))
                placed, _map = roots_service.placeable("pictures", self.pictures, rl.machine())
                self.assertIsNone(placed.refused, placed.refused)
        gone, _kept = self.photos("IMG_0001.jpg", "IMG_0002.jpg")
        os.remove(gone)
        result = self.run_sync()
        self.assertEqual(1, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(1, self.rows())


if __name__ == "__main__":
    unittest.main()
