"""A root on a network filesystem (Files, F29; docs/plans/linux-install.md, M2), by injected facts: the mount table a
Linux server gives, written as Linux writes it and read through tagpup.core.mounts, on any machine.

The owner's scenario: on a Linux server the owner adds a folder on an NFS or SMB mount as a root, and a root placed
while its folder was on this machine's disk is later an NFS mount. A look at a network filesystem is not bounded on
Linux (nothing there is a share), so a folder on one is refused where a root is added, in a sentence naming its kind,
and a placed one is not walked: said, not looked at, its rows kept. On Windows there is no table and nothing changes.
"Not looked at" is watched at every look that could reach the network filesystem (watching_looks): the stat, lstat,
readlink and listing of a folder, and a resolve of where a link leads, which looks at every name of a path.
"""
import contextlib
import os
import shutil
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
from tagpup.files import images, metadata, shares  # noqa: E402
from tagpup.services import job_runs as recorded_runs  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import roots as roots_service  # noqa: E402
from tagpup.services import roots_location  # noqa: E402
from tagpup.services import sync  # noqa: E402
from tagpup.store import db  # noqa: E402

THEN = 1_700_000_000


def _whole(_reader, file_paths, people=None, bakes=False):
    """Fields.whole, stood in for: every file read as holding nothing."""
    return [metadata.structure(path, {}, people, metadata.stamp_before_read(path)) for path in file_paths]


class ARootOnANetworkMount(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="network_")
        # Where the home really is: a mount table names folders so, and a Windows temporary folder may be spelled short.
        self.base = os.path.realpath(self.home.root)
        self.pictures = os.path.join(self.base, "Pictures")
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
            for n, (point, kind) in enumerate([(self.base, "ext4")] + list(lines)):
                out.write("%d 1 0:%d / %s rw,relatime shared:%d - %s server:/export/%d rw\n"
                          % (30 + n, 60 + n, spelled(point), n + 1, kind, n))

    def photos(self, *names, on_this_disk=()):
        """The files in the harbour folder, then each of `on_this_disk` (spelled under Pictures), and their rows as a
        whole index leaves them, the library's root Pictures."""
        made = [os.path.join(self.harbour, name) for name in names]
        made += [os.path.join(self.pictures, name) for name in on_this_disk]
        for path in made:
            os.makedirs(os.path.dirname(path), exist_ok=True)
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

    @contextlib.contextmanager
    def watching_looks(self, point):
        """[(the look, the path)] of each look at `point` or under it, while the block runs: os.stat, os.lstat,
        os.readlink and os.scandir of it, os.path.realpath of it (which looks at each name of the path), a listing
        (shares.listing) and the walk's look at a folder's entry (images.walks_into, which stats it)."""
        looked = []

        def note(name, path):
            try:
                spelled = os.fsdecode(path)
            except TypeError:
                return
            if paths.same(spelled, point) or paths.is_under(spelled, point):
                looked.append((name, spelled))

        def watched(owner, name):
            look = getattr(owner, name)

            def watching(path, *args, **kwargs):
                note(name, path)
                return look(path, *args, **kwargs)
            return mock.patch.object(owner, name, watching)

        walks_into = images.walks_into

        def walks(entry):
            note("walks_into", entry.path)
            return walks_into(entry)

        with contextlib.ExitStack() as stack:
            for owner, name in ((os, "stat"), (os, "lstat"), (os, "readlink"), (os, "scandir"), (os.path, "realpath"),
                                (shares, "listing")):
                stack.enter_context(watched(owner, name))
            stack.enter_context(mock.patch.object(images, "walks_into", walks))
            yield looked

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
        nas = os.path.join(self.base, "nas")
        os.rename(self.pictures, nas)
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(nas, self.pictures)    # a junction: a link made with no right asked
        else:
            os.symlink(nas, self.pictures, target_is_directory=True)
        self.mounted((nas, "nfs4"))
        with self.watching_looks(nas) as looked:
            self.assert_refused_as_a_root(self.pictures, "nfs4")
        self.assertEqual([], looked, "the check looked at the network filesystem the link leads to")

    def test_a_placed_root_now_on_an_nfs_mount_is_not_walked_and_keeps_its_rows(self):
        gone, _kept = self.photos("IMG_0001.jpg", "IMG_0002.jpg")
        os.remove(gone)
        with open(os.path.join(self.harbour, "IMG_0003.jpg"), "wb") as handle:
            handle.write(b"jpeg new")
        self.mounted((self.pictures, "nfs4"))
        with self.assertLogs("tagpup.services.sync", "INFO") as logs, self.watching_looks(self.pictures) as looked:
            result = self.run_sync()
            # A route that asks of a folder under it, as the pages do, and one that knows the folder did not answer.
            for state in (None, "unanswered"):
                refused = photo_actions.folder_refusal(self.harbour, state)
                self.assertIn("is on a network filesystem (nfs4)", refused.refused)
        self.assertTrue(result.ok, result.message())
        self.assertEqual([], looked, "the network filesystem was looked at")
        counts = result.details["counts"]
        self.assertEqual((0, 0, 1), (result.details["changed"]["removed"], counts["new"], counts["folders_not_looked_at"]),
                         counts)
        self.assertEqual(2, self.rows(), "a row under a root not walked was removed")
        self.assertFalse(result.details["in_step"])
        failed = sync.could_not_look(result)
        self.assertEqual(recorded_runs.SHARE, failed.kind)
        self.assertIn("a folder on a network filesystem, never walked", failed.sentence)
        self.assertTrue(any("is on a network filesystem (nfs4)" in line and "It is not walked" in line
                            for line in logs.output), logs.output)

    def test_a_roots_change_location_onto_an_nfs_mount_is_refused_and_the_map_kept(self):
        self.photos("IMG_0001.jpg", "IMG_0002.jpg")
        nas = os.path.join(self.base, "nas")
        moved = os.path.join(nas, "Pictures")
        shutil.copytree(self.pictures, moved)       # the same photos, as the sample would find them there
        self.mounted((nas, "nfs4"))
        before = config.machine_roots()
        said = "Not changed. " + shares.ON_A_NETWORK_FILESYSTEM_SENTENCE % (paths.stored(moved), "nfs4")
        # This machine's map as the Roots dialog hands it over, one that moves a root.
        machine = roots_service.Machine(config.machine_roots, config.add_machine_root, config.machine_roots_path,
                                        config.set_location)
        with self.watching_looks(nas) as looked:
            for apply in (False, True):
                changed = roots_location.change_location(self.library, "pictures", moved, machine, apply=apply)
                self.assertEqual(said, changed.refused, apply)
        self.assertEqual(0, changed.changed)
        self.assertEqual([], looked, "the place on the network filesystem was looked at")
        self.assertEqual(before, config.machine_roots(), "the machine's map was written for a refused place")

    def test_a_network_mount_under_a_root_on_this_disk_is_passed_over_and_the_rest_walked(self):
        gone, _kept = self.photos("IMG_0001.jpg", "IMG_0002.jpg")
        os.remove(gone)
        with open(os.path.join(self.harbour, "IMG_0003.jpg"), "wb") as handle:
            handle.write(b"jpeg new")
        dunes = os.path.join(self.pictures, "2024 Dunes")
        os.makedirs(dunes)
        with open(os.path.join(dunes, "IMG_0100.jpg"), "wb") as handle:
            handle.write(b"jpeg on this disk")
        self.mounted((self.harbour, "nfs4"))
        self.assertIsNone(photo_actions.folder_refusal(self.pictures), "the root on this machine's disk was refused")
        with self.assertLogs("tagpup.services.sync", "INFO") as logs, self.watching_looks(self.harbour) as looked:
            result = self.run_sync()
            # The same folder, asked of the one check of the folder routes: refused, as the sync passed it over.
            self.assertIn("is on a network filesystem (nfs4)", photo_actions.folder_refusal(self.harbour).refused)
        self.assertTrue(result.ok, result.message())
        self.assertEqual([], looked, "the network mount under the root was looked at")
        counts = result.details["counts"]
        # The photo on this disk is found (a folder to review: it holds no indexed photo); none under the mount.
        self.assertEqual((0, 1, 1, 0), (result.details["changed"]["removed"], counts["files"],
                                        counts["folders_not_looked_at"], counts["new"]), counts)
        self.assertEqual(2, self.rows(), "a row under the network mount was removed")
        self.assertFalse(result.details["in_step"])
        said = shares.ON_A_NETWORK_FILESYSTEM_SENTENCE % (paths.stored(self.harbour), "nfs4")
        self.assertTrue(any(said in line and "It is not walked" in line for line in logs.output), logs.output)

    def test_a_network_mount_under_a_root_not_mounted_at_a_later_sync_keeps_its_rows(self):
        first, second, _dune = self.photos("IMG_0001.jpg", "IMG_0002.jpg",
                                           on_this_disk=[os.path.join("2024 Dunes", "IMG_0100.jpg")])
        self.mounted((self.harbour, "nfs4"))
        passed = self.run_sync()
        self.assertEqual((0, 1), (passed.details["changed"]["removed"], passed.details["counts"]["folders_not_looked_at"]),
                         passed.details["counts"])
        # A boot before the network: the export is not mounted, its mount point an empty folder of this disk, and the
        # table names it no more. The root is there, its other photo found.
        os.remove(first)
        os.remove(second)
        self.mounted()
        with self.assertLogs("tagpup.services.sync", "INFO") as logs:
            result = self.run_sync()
        self.assertTrue(result.ok, result.message())
        self.assertEqual(0, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(3, self.rows(), "the rows under a network mount not mounted were removed")
        self.assertFalse(result.details["in_step"])
        self.assertTrue(any(paths.stored(self.harbour) in line and "it is not mounted now" in line
                            for line in logs.output), logs.output)
        # Mounted again, the export is passed over as before: still nothing removed.
        self.mounted((self.harbour, "nfs4"))
        again = self.run_sync()
        self.assertEqual((0, 3), (again.details["changed"]["removed"], self.rows()), again.details["counts"])

    def test_every_walk_and_listing_of_a_root_on_this_disk_passes_over_a_network_mount_under_it(self):
        _first, _second, dune = self.photos("IMG_0001.jpg", "IMG_0002.jpg",
                                            on_this_disk=[os.path.join("2024 Dunes", "IMG_0100.jpg")])
        dune, harbour = paths.stored(dune), paths.stored(self.harbour)
        self.mounted((self.harbour, "nfs4"))
        with self.watching_looks(self.harbour) as looked:
            # What the folder picker counts, the Folders tab marks and lists, a folder's scan and Suggest walk.
            self.assertEqual((1, True), photo_actions.count_photos(self.pictures))
            self.assertEqual((0, True), photo_actions.count_photos(self.pictures, recursive=False))
            self.assertEqual((["2024 Dunes"], 0), photo_actions.folder_contents(self.pictures))
            self.assertEqual(["2024 Dunes"], photo_actions.subfolders(self.pictures))
            self.assertEqual([dune], images.photos_under(self.pictures))
            self.assertEqual([paths.key(dune)], list(images.stamps_under(self.pictures)))
            held = library_actions.membership(self.library, self.pictures)
            self.assertEqual((1, 3), (held["photos"], held["photos_held"]), held)
            # The walk says what it passed over: a folder not looked at, never one that holds nothing.
            unlisted = []
            self.assertEqual([dune], [entry.path for entry in images.photo_entries(self.pictures, unlisted)])
            self.assertEqual([harbour], unlisted)
            # The mount itself, asked for by a caller that did not ask folder_refusal first: not listed, not empty.
            self.assertIs(shares.UNANSWERED, shares.listing(self.harbour))
            unlisted = []
            self.assertEqual([], list(images.photo_entries(self.harbour, unlisted)))
            self.assertEqual([harbour], unlisted)
        # A listing asked for is watched too; what reaches the network filesystem is the look it would make.
        self.assertEqual([], [look for look in looked if look[0] != "listing"],
                         "the network mount under the root was looked at")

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
