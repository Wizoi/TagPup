"""A root across two filesystems (Files, F25; docs/plans/linux-install.md, M1), by injected facts: the mount table a Linux
server gives, written as Linux writes it and read through tagpup.core.mounts, on any machine.

The owner's scenario: a NAS dataset a year under the root, the server started before one is mounted, and the watcher's
catch-up sync runs. A mount a sync confirmed is remembered in the home's mounts file (tagpup.store.mounts_seen); a later
whole sync that finds it named by no line of the table, showing nothing of its own, or not answering, removes no row,
says which mount in the log, is not in step and is tried again in an hour, as a share that did not answer is. A mounted
dataset, and a bind of another folder of the root's own disk, are synced as ever. A root added through a link is held
as one added by where it leads.

And a root's very first whole sync (#6769, M3): a Linux server's first sync with a year's dataset not mounted sees its
mount point as a folder emptied, and nothing seen before says otherwise. It removes no row, records the mounts it sees
under each root (none, for a root with no mount: it never holds back for ever), says so, and is tried again in an hour
as TagPup's own work the next run settles (WAITED, never one of Needs you, #6835), or as a share is when a folder was
not looked at besides; the next removes what is really gone, one undoable change. A library or a root added later is first in its turn, and so
is a second library at a root another library recorded, or at a folder under it: the record is the library's. A first
sync told of a mount under a root it could not confirm records no root, so a later sync that no longer sees the mount
is first again. On Windows no root waits, and the mounts file is never written.
"""
import contextlib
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


class _ARootOnADisk(unittest.TestCase):
    """A home, a library whose root is the Pictures folder, and the mount table a Linux server gives, injected."""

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
        self.roots = [self.pictures]
        self.table = os.path.join(self.home.root, "mountinfo")
        # The Linux server the injected table stands for: a root no sync has recorded waits for its first record.
        for patcher in (mock.patch.object(mounts, "MOUNT_TABLE", self.table),
                        mock.patch.object(sync, "A_ROOT_NOT_RECORDED_WAITS", True)):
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

    def photos(self, *paths, db_path=None, root=None, name=rl.NAME, address=rl.ADDRESS):
        """The files on disk and their rows as a whole index leaves them, the library (this test's, or the one at
        `db_path`) held under its root (`root`, named `name` at the share `address`; the Pictures folder)."""
        for path in paths:
            with open(path, "wb") as handle:
                handle.write(b"jpeg " + os.path.basename(path).encode())
            os.utime(path, (THEN, THEN))
        conn = db.connect(db_path or self.db_path)
        try:
            for path in paths:
                photo_rows.add_indexed(conn, path, {})
            conn.commit()
        finally:
            conn.close()
        rl.convert_to_root(db_path or self.db_path, root or self.pictures, name=name, address=address)

    def run_sync(self, apply=True, library=None, roots=None):
        with mock.patch("tagpup.files.field_values.Fields.whole", side_effect=_whole):
            return sync.sync(library or self.library, apply=apply, roots=roots or self.roots)

    def recorded(self):
        """A whole sync with nothing gone yet: the root's very first, which records its mounts (M3)."""
        result = self.synced_logging()
        self.assertTrue(result.ok, result.message())
        self.assertEqual(1, result.details["counts"]["roots_not_recorded"], result.details["counts"])
        self.assertIn(paths.key(self.pictures), {paths.key(root) for root in mounts_seen.recorded(self.mounts_file, self.library.file_key)})

    def held(self, db_path=None):
        conn = db.connect(db.readonly_uri(db_path or self.db_path), uri=True)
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


class AMountUnderARoot(_ARootOnADisk):
    def test_a_dataset_seen_once_and_not_mounted_at_the_next_sync_keeps_its_rows(self):
        kept, year_photo = os.path.join(self.meet, "IMG_0001.jpg"), os.path.join(self.year, "IMG_0002.jpg")
        self.photos(kept, year_photo)
        self.mounted((self.year, "0:50", "/"))
        self.recorded()
        day = time.strftime("%Y-%m-%d", time.gmtime())
        self.assertEqual({paths.stored(self.year): day}, mounts_seen.seen(self.mounts_file))
        self.assertTrue(self.run_sync().details["in_step"], "a root recorded is in step at its next sync")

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
        self.recorded()
        day = time.strftime("%Y-%m-%d", time.gmtime())
        self.assertEqual({paths.stored(self.year): day}, mounts_seen.seen(self.mounts_file),
                         "the mount under a linked root was not remembered under the root's spelling")
        self.assertEqual({paths.stored(self.pictures): day}, mounts_seen.recorded(self.mounts_file, self.library.file_key),
                         "the linked root was not recorded under its own spelling")

        os.remove(year_photo)
        self.mounted()
        result = self.synced_logging()
        self.assert_held_back(result, 2, "was a mount under a root when a sync saw it on %s" % day)

    def test_a_dry_run_remembers_no_mount(self):
        self.photos(os.path.join(self.year, "IMG_0002.jpg"))
        self.mounted((self.year, "0:50", "/"))
        self.assertTrue(self.run_sync(apply=False).ok)
        self.assertEqual({}, mounts_seen.seen(self.mounts_file))
        self.assertEqual({}, mounts_seen.recorded(self.mounts_file, self.library.file_key))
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
        self.mounted()
        self.recorded()
        os.remove(year_photo)
        # The year's folder bound into the container on its own, its dataset not mounted: the root's disk, its folder.
        self.mounted((self.year, "8:1", "/2025"))
        result = self.synced_logging()
        self.assert_held_back(result, 2, "nothing of its own is mounted on it")
        self.assertEqual(0, result.details["counts"]["roots_not_recorded"])
        self.assertEqual({}, mounts_seen.seen(self.mounts_file), "a mount not confirmed was remembered")

    def test_a_mount_that_does_not_answer_keeps_its_rows(self):
        year_photo = os.path.join(self.year, "IMG_0002.jpg")
        self.photos(os.path.join(self.meet, "IMG_0001.jpg"), year_photo)
        self.mounted((self.year, "0:50", "/"))
        self.recorded()
        os.remove(year_photo)
        with mock.patch.object(shares, "_mounted", side_effect=OSError(5, "Input/output error")):
            result = self.synced_logging()
        self.assert_held_back(result, 2, "did not answer, or could not be read")

    def test_a_mounted_dataset_and_a_bind_of_another_folder_of_the_disk_are_synced_as_ever(self):
        gone_here, gone_there = os.path.join(self.meet, "IMG_0001.jpg"), os.path.join(self.year, "IMG_0003.jpg")
        self.photos(gone_here, os.path.join(self.meet, "IMG_0002.jpg"), gone_there,
                    os.path.join(self.year, "IMG_0004.jpg"))
        self.mounted((self.meet, "8:1", "/archive/2024"), (self.year, "0:50", "/"))
        self.recorded()
        os.remove(gone_here)
        os.remove(gone_there)
        result = self.run_sync()
        self.assertTrue(result.ok, result.message())
        self.assertEqual(2, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(2, self.held())
        self.assertIsNone(sync.could_not_look(result))
        self.assertEqual({paths.stored(self.meet), paths.stored(self.year)},
                         set(mounts_seen.seen(self.mounts_file)))


class ARootsFirstSync(_ARootOnADisk):
    """A root's very first whole sync only records its mounts (#6769, M3; the owner: "First sync only records")."""

    def assert_first(self, result, rows, db_path=None, kind=recorded_runs.WAITED):
        """`result` the root's first whole sync: no row removed, said in the log and in the run's sentence, the library
        not in step and tried again in an hour: TagPup's own work the next run settles, or, a folder not looked at
        besides (`kind` SHARE), as a share is."""
        self.assertTrue(result.ok, result.message())
        self.assertEqual(0, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(rows, self.held(db_path), "a root's first sync removed a row")
        self.assertEqual(1, result.details["counts"]["roots_not_recorded"], result.details["counts"])
        self.assertFalse(result.details["in_step"])
        failed = sync.could_not_look(result)
        self.assertEqual(kind, failed.kind, "a root's first sync alone was said as a share asleep" if kind ==
                         recorded_runs.WAITED else "a folder not looked at besides was said as TagPup's own work")
        self.assertEqual(kind == recorded_runs.SHARE, "could not be looked at" in failed.sentence, failed.sentence)
        self.assertTrue(failed.sentence.startswith("No sync had recorded the mounts under 1 root yet, so no row was "
                                                   "removed"), failed.sentence)
        self.assertTrue(any("no sync has recorded the mounts under this root yet" in line for line in self.logged),
                        self.logged)

    def test_the_first_sync_with_a_years_dataset_not_mounted_removes_nothing_and_the_next_removes_them(self):
        kept = os.path.join(self.meet, "IMG_0001.jpg")
        year_photos = [os.path.join(self.year, name) for name in ("IMG_0002.jpg", "IMG_0003.jpg")]
        self.photos(kept, *year_photos)
        # The server's very first sync: the 2025 dataset is not mounted, its mount point an empty folder, in no line.
        for path in year_photos:
            os.remove(path)
        self.mounted()
        first = self.synced_logging()
        self.assert_first(first, 3)
        self.assertEqual(2, first.details["counts"]["missing"], "the rows are reported missing, not removed")
        self.assertTrue(any("were recorded for the first time (0 mount(s) newly remembered), and no row was removed"
                            in line for line in self.logged), self.logged)
        self.assertEqual([paths.key(self.pictures)],
                         [paths.key(root) for root in mounts_seen.recorded(self.mounts_file, self.library.file_key)])

        # The next sync removes what is really gone (the dataset still unmounted: what the owner chose), as one change.
        second = self.run_sync()
        self.assertTrue(second.ok, second.message())
        self.assertEqual(2, second.details["changed"]["removed"], second.details["counts"])
        self.assertEqual(1, self.held())
        self.assertIsNone(sync.could_not_look(second))
        from tagpup.services import journal as library_journal
        undone = library_journal.undo(self.library, second.details["change"], apply=True)
        self.assertTrue(undone.ok, undone.message())
        self.assertEqual(3, self.held(), "the removal was not one undoable change")

    def test_a_root_with_no_mount_is_recorded_and_the_next_sync_removes_a_file_really_gone(self):
        gone = os.path.join(self.meet, "IMG_0001.jpg")
        self.photos(gone, os.path.join(self.meet, "IMG_0002.jpg"))
        self.mounted()
        self.assert_first(self.synced_logging(), 2)
        self.assertEqual({}, mounts_seen.seen(self.mounts_file), "no mount is under the root")
        self.assertTrue(self.run_sync().details["in_step"], "a root with no mount held back again")
        os.remove(gone)
        result = self.run_sync()
        self.assertEqual(1, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(1, self.held())

    def test_a_sync_whose_record_is_not_written_removes_nothing_the_next_time_either(self):
        # Stopped after its change and before its record, or its record refused: the root is as never recorded.
        gone = os.path.join(self.meet, "IMG_0001.jpg")
        self.photos(gone, os.path.join(self.meet, "IMG_0002.jpg"))
        os.remove(gone)
        self.mounted()
        with mock.patch.object(mounts_seen, "record", side_effect=sync.Unavailable("The mounts file cannot be written")):
            first = self.synced_logging()
        self.assert_first(first, 2)
        self.assertIn("The mounts under the roots were not remembered (The mounts file cannot be written); the next "
                      "sync remembers them.", first.details["warnings"])
        self.assertEqual({}, mounts_seen.recorded(self.mounts_file, self.library.file_key))
        self.assert_first(self.synced_logging(), 2)
        self.assertEqual(1, self.run_sync().details["changed"]["removed"])

    def test_a_library_at_or_under_a_root_another_library_recorded_is_first_at_its_own_first_sync(self):
        self.photos(os.path.join(self.meet, "IMG_0001.jpg"))
        self.mounted()
        self.recorded()
        # A second library moved here later at the recorded root, and a third at a folder under it, the 2025 dataset
        # not mounted: each holds rows the first library's record never looked at, and its own first sync only records.
        for n, (file_name, root, name) in enumerate((("kept.db", self.pictures, rl.NAME), ("under.db", self.year, "year"))):
            db_path = self.home.library(file_name)
            library_actions.create(db_path)
            # A file of the root found, so that the root is confirmed there: an emptied root removes nothing anyway.
            year_photos = [os.path.join(self.year, "IMG_%d%03d.jpg" % (n + 1, k)) for k in (1, 2, 3)]
            self.photos(*year_photos, db_path=db_path, root=root, name=name)
            for path in year_photos[1:]:
                os.remove(path)
            other = Library(db_path)
            with self.assertLogs("tagpup.services.sync", "INFO") as logs:
                first = self.run_sync(library=other, roots=[root])
            self.logged = logs.output
            self.assert_first(first, 3, db_path=db_path)
            # Its next sync removes what is really gone (the dataset still unmounted: what the owner chose).
            second = self.run_sync(library=other, roots=[root])
            self.assertEqual(2, second.details["changed"]["removed"], (file_name, second.details["counts"]))
            os.remove(year_photos[0])     # not a file the next library's rows could be taken to have moved to
        self.assertEqual({paths.stored(self.pictures)}, set(mounts_seen.recorded(self.mounts_file, self.library.file_key)),
                         "a library's record was written under another's")

    def test_a_first_sync_of_two_roots_and_a_share_asleep_says_both(self):
        """A new server's first daily sync of two roots, and a folder of the library on a share that did not answer: a
        share's failure (Needs you), its sentence both the roots' first record and the folder; then the share back, the
        next sync is that folder's first record alone, TagPup's own work, and the one after it in step. Break: could_not_look saying the mix as WAITED (the share asleep
        never reached Needs you), or a first sync alone as SHARE (#6835)."""
        harbour = os.path.join(self.home.root, "Harbour")
        os.makedirs(harbour)
        asleep = os.path.join(self.home.root, "Share", "Quay")
        os.makedirs(asleep)
        self.roots = [self.pictures, harbour]
        self.photos(os.path.join(self.meet, "IMG_0001.jpg"))
        self.photos(os.path.join(harbour, "IMG_0002.jpg"), root=harbour, name="harbour",
                    address=rl.ADDRESS.replace("Pictures", "Harbour"))
        self.photos(os.path.join(asleep, "IMG_0003.jpg"))
        self.mounted((harbour, "8:2", "/"))
        real, asleep_key = shares.Walk.folder_state, paths.key(asleep)

        def walked(walk, folder, *args, **kwargs):
            return "unanswered" if paths.key(folder) == asleep_key else real(walk, folder, *args, **kwargs)
        with mock.patch.object(shares.Walk, "folder_state", walked):
            first = self.synced_logging()
        self.assertTrue(first.ok, first.message())
        counts = first.details["counts"]
        self.assertEqual((2, 3), (counts["roots_not_recorded"], counts["folders_not_looked_at"]), counts)
        failed = sync.could_not_look(first)
        self.assertEqual(recorded_runs.SHARE, failed.kind, "a share asleep at a root's first sync never asked the owner")
        self.assertTrue(failed.sentence.startswith("No sync had recorded the mounts under 2 roots yet"), failed.sentence)
        self.assertIn("1 folder could not be looked at", failed.sentence)
        self.assertEqual(3, self.held())

        # The share awake again: its folder, walked for the first time, is recorded now, and removes nothing until next.
        again = self.synced_logging()
        self.assertEqual((1, 1), (again.details["counts"]["roots_not_recorded"],
                                  again.details["counts"]["folders_not_looked_at"]), again.details["counts"])
        self.assertEqual(recorded_runs.WAITED, sync.could_not_look(again).kind)
        self.assertIsNone(sync.could_not_look(self.run_sync()), "every folder recorded, the library was not in step")

    def first_told_of_a_mount_not_confirmed(self, line, answering=True):
        """The server's very first sync with the 2025 folder named by the line `line` of the table, and that mount not
        confirmed (or, not `answering`, reading it failing with EIO); then the container started without that line."""
        kept = os.path.join(self.meet, "IMG_0001.jpg")
        year_photos = [os.path.join(self.year, name) for name in ("IMG_0002.jpg", "IMG_0003.jpg")]
        self.photos(kept, *year_photos)
        for path in year_photos:
            os.remove(path)
        self.mounted(line)
        failing = mock.patch.object(shares, "_mounted", side_effect=OSError(5, "Input/output error"))
        with failing if not answering else contextlib.nullcontext():
            first = self.synced_logging()
        self.assert_first(first, 3, kind=recorded_runs.SHARE)
        self.assertEqual(2, first.details["counts"]["folders_not_looked_at"], first.details["counts"])
        self.assertEqual({}, mounts_seen.recorded(self.mounts_file, self.library.file_key),
                         "a root was recorded with a mount the table names under it not confirmed")
        self.assertEqual({}, mounts_seen.seen(self.mounts_file))

        # Left that way, every sync holds the root again: what the owner reads names the mount as what keeps it first.
        with failing if not answering else contextlib.nullcontext():
            again = self.synced_logging()
        self.assert_first(again, 3, kind=recorded_runs.SHARE)
        told = [line for line in self.logged if "no sync has recorded the mounts under this root" in line]
        self.assertEqual(1, len(told), self.logged)
        self.assertIn("a mount under it is not confirmed, which keeps it from being recorded", told[0])
        self.assertNotIn("an applied sync records them", told[0])
        self.assertIn("a mount not confirmed keeps a root from being recorded", sync.could_not_look(again).sentence)

        # The line gone (the container started without it, the dataset still not mounted): the root is first again.
        self.mounted()
        self.assert_first(self.synced_logging(), 3)
        # Recorded now, no mount named and none not confirmed: the next removes what is gone, as the owner chose.
        self.assertEqual(2, self.run_sync().details["changed"]["removed"])
        self.assertEqual(1, self.held())

    def test_a_first_sync_shown_the_years_folder_of_the_roots_own_disk_records_no_root(self):
        # The 2025 folder bound into the container on its own, its dataset not mounted: the root's disk, its folder.
        self.first_told_of_a_mount_not_confirmed((self.year, "8:1", "/2025"))

    def test_a_first_sync_whose_years_mount_does_not_answer_records_no_root(self):
        self.first_told_of_a_mount_not_confirmed((self.year, "0:50", "/"), answering=False)


class OnWindows(_ARootOnADisk):
    """On Windows no mount table is read and no root waits: a whole sync removes what is gone at once, and the mounts
    file is never written."""

    def setUp(self):
        super().setUp()
        for patcher in (mock.patch.object(mounts, "MOUNT_TABLE", os.path.join(self.home.root, "no such table")),
                        mock.patch.object(sync, "A_ROOT_NOT_RECORDED_WAITS", False)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_whole_sync_removes_a_file_gone_and_writes_no_mounts_file(self):
        gone = os.path.join(self.meet, "IMG_0001.jpg")
        self.photos(gone, os.path.join(self.year, "IMG_0002.jpg"))
        os.remove(gone)
        result = self.run_sync()
        self.assertEqual(1, result.details["changed"]["removed"], result.details["counts"])
        self.assertEqual(0, result.details["counts"]["roots_not_recorded"])
        self.assertTrue(result.details["in_step"])
        self.assertFalse(os.path.exists(self.mounts_file), "a sync on Windows wrote the mounts file")


if __name__ == "__main__":
    unittest.main()
