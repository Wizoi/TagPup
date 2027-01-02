"""A photo deleted is kept in TagPup's bin for its days, then removed for good, on a Linux server and on Windows alike
(scenario F22; docs/plans/linux-install.md, "The TagPup bin"; owner, Q5: "One path for all recycling").

The owner deletes photos in the grid, quickly. Each is renamed -- never copied -- into
the kept folder at the top of its root, <root>/.tagpup-deleted/<the UTC day>/<its path below the root>, and its rows go;
a second photo of one name deleted that day is kept beside the first as "name (2).jpg", and a name another delete took
between the look and the move is passed over. A photo larger than the library's share of its disk
(deleted.cap_percent), one that would take the kept folder past it, and one under none of the library's root folders
are not kept: the page asks its "delete for good?" question, nothing touched, and confirmed it is removed where it is.
The server killed after the rename and before the rows: the next settle forgets the photo by a look, and the kept
folder holds it once. What is kept past deleted.keep_days is removed at each delete and by the daily job: a day folder
whose name is a day that far past AND whose own modified time is as old; a young folder of an old name, a name that is
no day, a day folder that is a junction and a junction planted inside a day folder are never followed, the junction
removed and what it points at kept; a root that does not answer is skipped and counted, never taken as empty. A kept
folder that is not TagPup's own refuses the delete. On Windows the kept folder is hidden, as the Recycle Bin's own
folder is. The Linux parts (0700, another user's folder, a symlink) are tests/test_on_linux_the_kept_folder_is_ours.py;
this runs on any machine, a junction standing for a link, as a symlink needs a right this PC's user lacks.

Fails on the old code: recycle_bin had no kept arm. And on the kept arm's first cut: _free_name asked os.path.exists,
so a link planted at the kept name with nothing behind it was taken as free and the move refused it for ever
(test_a_planted_link_at_the_kept_name_is_passed_over hung); a name taken between the look and the move was numbered
from the taken name ("IMG_0001 (3) (2).jpg"); a link planted as a folder of the day was moved through
(test_a_link_planted_as_a_folder_of_the_day_...); and a listing's DirEntry gives st_dev 0 on Windows, so nothing was
summed or expired where the kept arm runs there; and a delete killed between the move's link and its unlink was kept
twice by the settle's send (test_killed_between_the_moves_link_and_its_unlink_...); and a delete found its top by
each folder's own filesystem walking up while the daily job and the storage view looked at the mount table's points,
so a photo on a bind mount under its root was kept where neither looked, and a root reached through a link matched
no point of the table (test_a_photo_on_a_mount_under_the_root_..., test_a_root_reached_through_a_link_...). And
before the Windows Recycle Bin was removed (unit B2), a delete on Windows went to it and kept nothing here.
"""
import ast
import datetime
import os
import shutil
import socket
import stat
import sys
import threading
import time
import types
import unittest
from unittest import mock

import _winapi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import roots_library  # noqa: E402
import web_client  # noqa: E402
from view_library import ViewLibrary, make_jpeg  # noqa: E402

from tagpup.core import mounts, paths  # noqa: E402
from tagpup.files import field_values, names, recycle_bin, shares  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import file_changes, job_runs  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402

DAY = 24 * 3600
#: A moment well inside a UTC day, so a test's deletes and its expiry agree on the day.
NOW = datetime.datetime(2027, 3, 10, 12, 0, tzinfo=datetime.timezone.utc).timestamp()


class Crash(BaseException):
    """The process stopping at a step: not an Exception, so nothing catches it."""


def crash_at(step):
    def reached(name):
        if name == step:
            raise Crash(step)
    return reached


def disk_of(total):
    """shutil.disk_usage's answer for a disk of `total` bytes."""
    return lambda path: shutil._ntuple_diskusage(total, 0, total)


def aged(path, days):
    """Set `path`'s modified time `days` days before NOW."""
    os.utime(path, (NOW - days * DAY, NOW - days * DAY))


class APhotoDeleted(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.library = self.vl.library
        self.root = self.vl.pictures
        os.makedirs(self.root)
        result = library_settings.change(self.library, {library_settings.ROOTS: self.root})
        self.assertTrue(result.ok, result.message())
        self.kept = os.path.join(self.root, paths.DELETED_FOLDER)
        self.today = os.path.join(self.kept, time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(NOW)))
        # The bin's clock only: NOW, well inside a UTC day.
        clock = types.SimpleNamespace(time=lambda: NOW, gmtime=time.gmtime, strftime=time.strftime,
                                      monotonic=time.monotonic)
        patcher = mock.patch.object(recycle_bin, "time", clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)

    def photo(self, folder, name, at=None):
        photo_id = self.vl.photo(folder, name, taken="2024:02:01 10:00:00", real=True, size=(16, 16), at=at)
        return photo_id, self.vl.path_of(photo_id)

    def held(self, photo_id):
        return bool(self.vl.rows("SELECT 1 FROM photos WHERE id = ?", photo_id))

    def delete(self, path, for_good=False):
        return photo_actions.delete(self.library, path, field_values.opened(), for_good=for_good)

    def kept_files(self):
        found = []
        for folder, _dirs, files in os.walk(self.kept):
            found += [os.path.relpath(os.path.join(folder, name), self.kept) for name in files]
        return sorted(found)

    # ---- kept ------------------------------------------------------------------------------

    def test_a_delete_is_renamed_into_its_days_folder_and_its_rows_go(self):
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        inode = os.stat(path).st_ino
        result = self.delete(path)
        self.assertTrue(result.ok, result.message())
        self.assertEqual((1, False), (result.changed, result.details["for_good"]))
        self.assertFalse(os.path.exists(path))
        self.assertFalse(self.held(photo_id))
        kept = os.path.join(self.today, "2026 Harbour", "IMG_0001.jpg")
        self.assertEqual(inode, os.stat(kept).st_ino, "renamed, never copied")
        self.assertEqual([os.path.relpath(kept, self.kept)], self.kept_files())
        if os.name == "nt":
            self.assertTrue(os.stat(self.kept).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN, "hidden on Windows")

    def test_rapid_deletes_of_one_name_on_one_day_are_each_kept(self):
        first_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        self.assertTrue(self.delete(path).ok)
        second_id, again = self.photo("2026 Harbour", "IMG_0001.jpg")
        self.assertEqual(path, again)
        self.assertTrue(self.delete(again).ok)
        third_id, third = self.photo("2026 Harbour", "IMG_0001.jpg")
        # Another delete takes "(3)" between this one's look and its move: this one is kept as "(4)".
        move = names.move

        def taken_meanwhile(source, target):
            if target.endswith("(3).jpg"):
                make_jpeg(target, size=(8, 8))
            return move(source, target)
        with mock.patch.object(names, "move", side_effect=taken_meanwhile):
            self.assertTrue(self.delete(third).ok)
        folder = os.path.join(os.path.basename(self.today), "2026 Harbour")
        self.assertEqual([os.path.join(folder, name) for name in
                          ("IMG_0001 (2).jpg", "IMG_0001 (3).jpg", "IMG_0001 (4).jpg", "IMG_0001.jpg")],
                         self.kept_files())
        self.assertFalse(any(self.held(i) for i in (first_id, second_id, third_id)))

    def test_two_deletes_at_once_of_two_photos_of_one_name_keep_both(self):
        paths_ = [self.photo(folder, "IMG_0001.jpg")[1] for folder in ("A", "B")]
        keeping = photo_actions.keeping_of(self.library)
        got, go = [], threading.Barrier(2)

        def one(path):
            go.wait(10)
            got.append(recycle_bin.delete_file(path, keeping=keeping))
        threads = [threading.Thread(target=one, args=(path,)) for path in paths_]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual([False, False], [went["for_good"] for went in got])
        self.assertEqual(sorted(os.path.join(os.path.basename(self.today), folder, "IMG_0001.jpg")
                                for folder in ("A", "B")), self.kept_files())

    def test_a_planted_link_at_the_kept_name_is_passed_over(self):
        _photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        folder = os.path.join(self.today, "2026 Harbour")
        os.makedirs(os.path.dirname(folder))
        os.mkdir(folder)
        outside = os.path.join(self.home.root, "outside")
        os.makedirs(os.path.join(outside, "gone"))
        # A link at the very name the delete would take, pointing at nothing there: not a free name.
        _winapi.CreateJunction(os.path.join(outside, "gone"), os.path.join(folder, "IMG_0001.jpg"))
        os.rmdir(os.path.join(outside, "gone"))
        result = self.delete(path)
        self.assertTrue(result.ok, result.message())
        self.assertTrue(os.path.isfile(os.path.join(folder, "IMG_0001 (2).jpg")))
        self.assertEqual([], os.listdir(outside), "nothing was written through the link")

    def test_a_link_planted_as_a_folder_of_the_day_refuses_the_delete_and_nothing_moves_through_it(self):
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        os.makedirs(self.today)
        outside = os.path.join(self.home.root, "outside")
        os.makedirs(outside)
        _winapi.CreateJunction(outside, os.path.join(self.today, "2026 Harbour"))
        result = self.delete(path)
        self.assertFalse(result.ok)
        self.assertIn("is not TagPup's own folder", result.message())
        self.assertTrue(os.path.isfile(path))
        self.assertTrue(self.held(photo_id))
        self.assertEqual([], os.listdir(outside))

    def test_killed_after_the_rename_the_next_settle_forgets_the_photo_and_keeps_it_once(self):
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        with mock.patch.object(photo_actions, "_reached", side_effect=crash_at("delete sent")):
            with self.assertRaises(Crash):
                self.delete(path)
        self.assertFalse(os.path.exists(path))
        self.assertTrue(self.held(photo_id), "the rows are still there")
        self.vl.conn.execute("UPDATE changes SET owner = ?", ("%s:%d:1" % (socket.gethostname(), 0x7FFFFFF0),))
        self.vl.conn.commit()
        self.assertEqual(1, file_changes.settle(self.library, field_values.opened()))
        self.assertFalse(self.held(photo_id))
        self.assertEqual([os.path.join(os.path.basename(self.today), "2026 Harbour", "IMG_0001.jpg")],
                         self.kept_files())

    def test_killed_between_the_moves_link_and_its_unlink_the_settles_send_keeps_it_once(self):
        # On Linux names.move links the kept name and then unlinks the photo's: killed between the two, the photo is at
        # its path and in the bin, one file under two names. The settle finds it there and sends it again.
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        self.assertTrue(self.delete(path).ok)          # a first of its name that day, kept
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        second = os.path.join(self.today, "2026 Harbour", "IMG_0001 (2).jpg")
        os.link(path, second)                          # the kill: linked, not yet unlinked
        result = self.delete(path)
        self.assertTrue(result.ok, result.message())
        self.assertFalse(os.path.exists(path))
        self.assertFalse(self.held(photo_id))
        self.assertEqual(1, os.stat(second).st_nlink)
        folder = os.path.join(os.path.basename(self.today), "2026 Harbour")
        self.assertEqual([os.path.join(folder, "IMG_0001 (2).jpg"), os.path.join(folder, "IMG_0001.jpg")],
                         self.kept_files(), "kept once, never under a third name")

    # ---- asked -----------------------------------------------------------------------------

    def asked(self, path, photo_id, why):
        result = self.delete(path)
        self.assertFalse(result.ok)
        self.assertIn(why, result.message())
        self.assertEqual([os.path.basename(path)], result.details["not_kept"])
        self.assertTrue(os.path.isfile(path), "nothing touched")
        self.assertTrue(self.held(photo_id))
        return result

    def test_a_photo_larger_than_the_cap_is_asked_and_confirmed_removed_where_it_is(self):
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        with mock.patch.object(recycle_bin.shutil, "disk_usage", side_effect=disk_of(1000)):
            result = self.asked(path, photo_id, "larger than the 5% of its disk")
            self.assertEqual(0, result.details["bin_full"])
            confirmed = self.delete(path, for_good=True)
        self.assertTrue(confirmed.ok, confirmed.message())
        self.assertTrue(confirmed.details["for_good"])
        self.assertFalse(os.path.exists(path))
        self.assertFalse(self.held(photo_id))
        self.assertEqual([], self.kept_files(), "removed where it was, never kept")

    def test_a_delete_that_would_pass_the_cap_is_asked_in_the_full_words_and_nothing_kept_is_removed(self):
        first_id, first = self.photo("2026 Harbour", "IMG_0001.jpg")
        self.assertTrue(self.delete(first).ok)
        photo_id, path = self.photo("2026 Harbour", "IMG_0002.jpg")
        size = os.path.getsize(path)
        recycle_bin.forget_deleted()      # summed again, by its listing
        with mock.patch.object(recycle_bin.shutil, "disk_usage", side_effect=disk_of(size * 20 + 100)):
            result = self.asked(path, photo_id, "would pass 5% of the disk")
        self.assertEqual(1, result.details["bin_full"])
        self.assertEqual(1, len(self.kept_files()), "what was kept stays")

    def test_a_photo_under_no_root_is_asked_and_confirmed_removed(self):
        elsewhere = os.path.join(self.home.root, "Elsewhere", "IMG_0009.jpg")
        photo_id, path = self.photo(None, None, at=elsewhere)
        self.asked(path, photo_id, recycle_bin.UNDER_NO_ROOT_WHY)
        self.assertTrue(self.delete(path, for_good=True).ok)
        self.assertFalse(os.path.exists(elsewhere))
        self.assertFalse(os.path.exists(self.kept))

    def test_a_photo_of_a_root_the_roots_setting_does_not_list_is_kept_by_the_roots_row_its_path_is_stored_by(self):
        # One live library holds a root row and 1,309 photos in its row form, and no library.roots line: the Settings
        # page's Root folders box cleared after the root was set. Its deletes were all asked "for good" (B2's review).
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        self.assertTrue(library_settings.change(self.library, {library_settings.ROOTS: ""}).ok)
        converted = roots_library.convert_to_root(self.library.path, self.root, "harbour")
        self.assertIsNone(converted.refused)
        self.assertEqual(1, converted.changed)
        self.assertTrue(library_settings.change(self.library, {library_settings.ROOTS: ""}).ok)
        self.assertEqual([], library_settings.read(self.library).roots, "the live library's shape")
        self.assertEqual("@harbour/2026 Harbour/IMG_0001.jpg", self.vl.rows("SELECT path FROM photos")[0][0])
        result = self.delete(path)
        self.assertTrue(result.ok, result.message())
        self.assertEqual((False, 30), (result.details["for_good"], result.details["keep_days"]))
        self.assertFalse(self.held(photo_id))
        self.assertEqual([os.path.join(os.path.basename(self.today), "2026 Harbour", "IMG_0001.jpg")],
                         self.kept_files(), "kept at the top of its root, as any delete")

    def test_a_librarys_roots_for_the_bin_are_read_in_one_place(self):
        # Two readers of a library's roots for the bin answered two ways: keeping_of asked the setting alone. Every
        # Keeping is made by keeping_of, and photos reads a roots attribute in _roots_of alone.
        made = []
        for folder, _dirs, files in os.walk(os.path.dirname(os.path.dirname(recycle_bin.__file__))):
            for name in files:
                if name.endswith(".py") and name != "recycle_bin.py":
                    with open(os.path.join(folder, name), encoding="utf-8") as handle:
                        made += [name] * handle.read().count("recycle_bin.Keeping(")
        self.assertEqual(["photos.py"], made)
        with open(photo_actions.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        readers = set()
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                if any(isinstance(node, ast.Attribute) and node.attr == "roots" for node in ast.walk(function)):
                    readers.add(function.name)
        self.assertEqual({"_roots_of"}, readers)

    def test_a_kept_folder_that_is_a_link_refuses_the_delete_and_nothing_moves(self):
        photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        elsewhere = os.path.join(self.home.root, "planted")
        os.makedirs(elsewhere)
        _winapi.CreateJunction(elsewhere, self.kept)
        result = self.delete(path)
        self.assertFalse(result.ok)
        self.assertIn("is not TagPup's own folder", result.message())
        self.assertTrue(os.path.isfile(path))
        self.assertTrue(self.held(photo_id))
        self.assertEqual([], os.listdir(elsewhere))

    # ---- expired ---------------------------------------------------------------------------

    def day_folder(self, name, days_old, files=("IMG_0001.jpg",)):
        folder = os.path.join(self.kept, name, "2026 Harbour")
        os.makedirs(folder, exist_ok=True)
        for file in files:
            make_jpeg(os.path.join(folder, file), size=(8, 8))
        aged(os.path.join(self.kept, name), days_old)
        return os.path.join(self.kept, name)

    def day(self, days_ago):
        return time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(NOW - days_ago * DAY))

    def test_the_daily_job_removes_only_a_day_past_its_days_by_name_and_time_and_follows_no_link(self):
        os.makedirs(self.kept)
        old = self.day_folder(self.day(40), 40, ("IMG_0001.jpg", "IMG_0002.jpg"))
        young_time = self.day_folder(self.day(41), 2)            # an old name, but touched since: kept
        young_name = self.day_folder(self.day(3), 40)            # a young name: kept
        not_a_day = self.day_folder("2026-02-30", 400)           # no such day: kept
        outside = os.path.join(self.home.root, "outside")
        make_jpeg(os.path.join(outside, "IMG_0100.jpg"), size=(8, 8))
        planted = os.path.join(old, "planted")
        _winapi.CreateJunction(outside, planted)                 # inside an old day: the link goes, never its target
        linked_day = os.path.join(self.kept, self.day(50))
        _winapi.CreateJunction(outside, linked_day)              # a day folder that is a link: never ours, kept
        aged(old, 40)
        runner = recurring.Runner(lambda: [self.library], clock=lambda: NOW)
        outcome = runner.run_job(recurring.JOBS.get(recurring.DELETED), self.library, force=True)
        self.assertTrue(outcome.ran)
        self.assertEqual((2, 1, 0, 0), (outcome.result.changed, outcome.result.details["days"],
                                        outcome.result.details["left"], outcome.result.details["away"]))
        self.assertFalse(os.path.lexists(old))
        for folder in (young_time, young_name, not_a_day, linked_day):
            self.assertTrue(os.path.lexists(folder), folder)
        self.assertTrue(os.path.isfile(os.path.join(outside, "IMG_0100.jpg")), "a link's target is never removed")
        run = [r for r in job_runs.runs(self.library, job=recurring.DELETED)][0]
        self.assertEqual(("done", 2), (run.outcome, run.changed["changed"]))

    def test_a_delete_first_removes_what_is_past_its_days(self):
        os.makedirs(self.kept)
        old = self.day_folder(self.day(31), 31)
        _photo_id, path = self.photo("2026 Harbour", "IMG_0005.jpg")
        self.assertTrue(self.delete(path).ok)
        self.assertFalse(os.path.exists(old))
        self.assertEqual([os.path.join(os.path.basename(self.today), "2026 Harbour", "IMG_0005.jpg")],
                         self.kept_files())

    def test_a_read_only_photo_kept_is_removed_past_its_days_and_the_next_delete_is_kept(self):
        # A photo copied from a CD or a camera card is read-only; the rename into the bin takes it, and Windows refuses
        # its unlink (WinError 5). Fails on the old code: the Delete 40 days on raised PermissionError, nothing moved,
        # and the daily job counted the kept folder away for ever.
        _first, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        os.chmod(path, stat.S_IREAD)
        self.assertTrue(self.delete(path).ok)
        kept = os.path.join(self.today, "2026 Harbour", "IMG_0001.jpg")
        self.addCleanup(lambda: os.path.exists(kept) and os.chmod(kept, stat.S_IWRITE))
        self.assertTrue(os.path.isfile(kept))
        aged(self.today, 0)
        later = NOW + 40 * DAY
        recycle_bin.time.time = lambda: later
        second_id, again = self.photo("2026 Harbour", "IMG_0002.jpg")
        result = self.delete(again)
        self.assertTrue(result.ok, result.message())
        self.assertFalse(result.details["for_good"])
        self.assertFalse(self.held(second_id))
        self.assertFalse(os.path.lexists(self.today), "the read-only kept photo's day went past its days")
        later_day = time.strftime(recycle_bin.DAY_FORMAT, time.gmtime(later))
        self.assertEqual([os.path.join(later_day, "2026 Harbour", "IMG_0002.jpg")], self.kept_files())

    def test_a_kept_photo_held_open_past_its_days_is_left_and_counted_and_the_delete_still_kept(self):
        # Another program holding a kept file open (WinError 32) leaves that file, never fails the Delete that expires
        # first. Fails on the old code: the Delete raised the PermissionError, nothing moved.
        os.makedirs(self.kept)
        old = self.day_folder(self.day(40), 40, ("IMG_0001.jpg", "IMG_0002.jpg"))
        held_open = os.path.join(old, "2026 Harbour", "IMG_0001.jpg")
        handle = open(held_open, "rb")
        self.addCleanup(handle.close)
        photo_id, path = self.photo("2026 Harbour", "IMG_0005.jpg")
        result = self.delete(path)
        self.assertTrue(result.ok, result.message())
        self.assertFalse(self.held(photo_id))
        self.assertEqual([os.path.join(self.day(40), "2026 Harbour", "IMG_0001.jpg"),
                          os.path.join(os.path.basename(self.today), "2026 Harbour", "IMG_0005.jpg")],
                         self.kept_files(), "the file held open is left, the other of its day removed")
        expired = photo_actions.expire_deleted(self.library)
        self.assertEqual((0, 0), (expired.changed, expired.details["away"]))
        self.assertLess(0, expired.details["left"], "left and counted, the next expiry tries it again")
        handle.close()
        expired = photo_actions.expire_deleted(self.library)
        self.assertEqual((1, 0), (expired.changed, expired.details["left"]))
        self.assertFalse(os.path.lexists(old))

    def test_the_bin_removes_a_file_in_one_place(self):
        # The remover that clears a read-only file's attribute is the one every removal of the bin goes through.
        with open(recycle_bin.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        callers = set()
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                for node in ast.walk(function):
                    if (isinstance(node, ast.Attribute) and node.attr in ("unlink", "remove")
                            and isinstance(node.value, ast.Name) and node.value.id == "os"):
                        callers.add(function.name)
        self.assertEqual({"_unlink"}, callers)

    def test_the_bins_sum_taken_while_a_day_is_expired_counts_what_is_left(self):
        # The bulk Delete's question sums a kept folder outside the lock of changes, so the daily job, or a Delete in
        # another tab, may remove a day mid-walk. Fails on the old code: the day gone was taken for the kept folder
        # gone, and 0 bytes remembered for the life of the process, the cap never asked at.
        os.makedirs(self.kept)
        gone = self.day_folder(self.day(40), 40)
        left = self.day_folder(self.day(2), 2, ("IMG_0002.jpg", "IMG_0003.jpg"))
        sizes = sum(os.path.getsize(os.path.join(left, "2026 Harbour", name)) for name in ("IMG_0002.jpg", "IMG_0003.jpg"))
        real = shares.listing

        def expired_meanwhile(folder):
            listed = real(folder)
            if paths.key(folder) == paths.key(self.kept) and os.path.isdir(gone):
                shutil.rmtree(gone)
            return listed
        with mock.patch.object(shares, "listing", expired_meanwhile):
            self.assertEqual(sizes, recycle_bin.deleted_bytes(self.kept, os.stat(self.root).st_dev))
        self.assertEqual(sizes, recycle_bin.deleted_bytes(self.kept, os.stat(self.root).st_dev), "remembered so")

    def test_a_photo_kept_while_the_bin_is_summed_is_counted_after_the_sum(self):
        # A Delete in another tab keeps a photo while the question's sum walks: the sum may have passed its folder.
        # Fails on the old code: the Delete's count found nothing summed yet, and the sum stored was the one before it.
        os.makedirs(self.kept)
        self.day_folder(self.day(2), 2)
        real = recycle_bin._summed

        def kept_meanwhile(folder, device):
            total = real(folder, device)
            recycle_bin._counted(folder, 1000)
            return total
        device = os.stat(self.root).st_dev
        with mock.patch.object(recycle_bin, "_summed", kept_meanwhile):
            summed = recycle_bin.deleted_bytes(self.kept, device)
        self.assertEqual(real(self.kept, device) + 1000, summed)

    def test_two_sums_of_the_bin_at_once_with_a_photo_kept_between_their_ends_both_answer(self):
        # The bulk Delete's question in one tab and a Delete in another are both the process's first sum of the kept
        # folder; the second ends first, then a photo is kept, then the first ends. Fails on the old code: the second
        # took the first's count out of the sums under way (two equal lists, list.remove), so the first raised
        # ValueError at its end -- the Delete failed with that text, the question answered 500 -- and a count stayed.
        os.makedirs(self.kept)
        self.day_folder(self.day(2), 2)
        device = os.stat(self.root).st_dev
        real = recycle_bin._summed
        walking, walk_on, answers = threading.Event(), threading.Event(), {}

        def the_first_held(folder, device):
            total = real(folder, device)
            if threading.current_thread() is first:
                walking.set()
                self.assertTrue(walk_on.wait(30))
            return total

        def ask():
            try:
                answers["first"] = recycle_bin.deleted_bytes(self.kept, device)
            except Exception as error:   # noqa: BLE001 -- the test's own thread: what it raised is the answer asserted
                answers["first"] = error
        first = threading.Thread(target=ask)
        with mock.patch.object(recycle_bin, "_summed", the_first_held):
            first.start()
            self.addCleanup(first.join, 30)
            self.addCleanup(walk_on.set)
            self.assertTrue(walking.wait(30))
            second = recycle_bin.deleted_bytes(self.kept, device)
            recycle_bin._counted(self.kept, 1000)
            walk_on.set()
            first.join(30)
        self.assertFalse(first.is_alive())
        held = real(self.kept, device)
        self.assertEqual(held, second)
        self.assertEqual(held + 1000, answers["first"])
        self.assertEqual(held + 1000, recycle_bin.deleted_bytes(self.kept, device), "remembered so")
        self.assertEqual({}, recycle_bin._arriving, "no sum is left under way")

    def test_a_sum_under_way_is_registered_in_one_place(self):
        # deleted_bytes alone puts a sum among those under way and takes it out; a delete's count only adds to them.
        with open(recycle_bin.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        readers = {function.name for function in ast.walk(tree) if isinstance(function, ast.FunctionDef)
                   for node in ast.walk(function) if isinstance(node, ast.Name) and node.id == "_arriving"}
        self.assertEqual({"deleted_bytes", "_counted"}, readers)
        writers = {function.name for function in ast.walk(tree) if isinstance(function, ast.FunctionDef)
                   for node in ast.walk(function)
                   if isinstance(node, ast.Attribute) and node.attr in ("append", "remove", "pop", "setdefault", "clear")
                   and "_arriving" in ast.dump(node.value)}
        self.assertEqual({"deleted_bytes"}, writers)

    def test_a_root_that_does_not_answer_is_skipped_and_counted_never_emptied(self):
        os.makedirs(self.kept)
        old = self.day_folder(self.day(40), 40)
        with mock.patch.object(shares, "bounded", return_value=("away", None)):
            result = photo_actions.expire_deleted(self.library)
        self.assertEqual((0, 1), (result.changed, result.details["away"]))
        self.assertTrue(os.path.isdir(old))

    def test_a_kept_folder_whose_listing_fails_is_counted_away(self):
        os.makedirs(self.kept)
        old = self.day_folder(self.day(40), 40)
        with mock.patch.object(shares, "listing", return_value=shares.UNANSWERED):
            result = photo_actions.expire_deleted(self.library)
        self.assertEqual((0, 1), (result.changed, result.details["away"]))
        self.assertTrue(os.path.isdir(old))

    def test_the_daily_job_of_a_library_whose_roots_are_not_placed_here_does_nothing_and_says_so(self):
        with mock.patch.object(library_settings, "read", side_effect=paths.UnmappedRoot("not placed")):
            result = photo_actions.expire_deleted(self.library)
        self.assertEqual((True, 0, True), (result.ok, result.changed, result.details["unplaced"]))

    # ---- tops: one kept folder per filesystem a root spans -----------------------------------------------------------

    def mounted(self, *points):
        """This process's mount table naming `points` (real paths), a space in one escaped as the table writes it."""
        table = os.path.join(self.home.root, "mountinfo")
        with open(table, "w", encoding="utf-8") as out:
            out.write("22 1 8:1 / / rw,relatime shared:1 - ext4 /dev/sda1 rw\n")
            for n, point in enumerate(points):
                spelled = os.path.realpath(point).replace(os.sep, "/").replace(" ", chr(92) + "040")
                out.write("%d 22 0:%d / %s rw,relatime shared:%d - zfs tank/photos%d rw\n" % (40 + n, 40 + n, spelled,
                                                                                           2 + n, n))
        patcher = mock.patch.object(mounts, "MOUNT_TABLE", table)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_photo_on_a_mount_under_the_root_is_kept_at_the_mount_where_the_daily_job_finds_and_expires_it(self):
        # A child dataset (or a bind mount) at "2026 Harbour": a rename from it to the root's kept folder would cross
        # it, so it is kept at the mount's own, and the daily job and the storage view look there by the same table.
        mount = os.path.join(self.root, "2026 Harbour")
        self.mounted(mount)
        _photo_id, path = self.photo("2026 Harbour", "IMG_0001.jpg")
        self.assertTrue(self.delete(path).ok)
        at_mount = os.path.join(mount, paths.DELETED_FOLDER)
        self.assertTrue(os.path.isfile(os.path.join(at_mount, os.path.basename(self.today), "IMG_0001.jpg")))
        self.assertFalse(os.path.lexists(self.kept), "never the root's, across the mount")
        found, away = recycle_bin.deleted_folders([self.root, mount])
        self.assertEqual(([paths.key(at_mount)], []), ([paths.key(kept.folder) for kept in found], away),
                         "found where it was written, once though two roots reach it")
        keeping = photo_actions.keeping_of(self.library)
        self.assertEqual(1, recycle_bin.expire(keeping, now=NOW + 31 * DAY).files)
        self.assertFalse(os.path.exists(os.path.join(at_mount, os.path.basename(self.today))))

    def test_a_root_reached_through_a_link_keeps_at_its_mounts_as_the_table_names_them(self):
        # The table names where a folder really is; a root that is a link to it is spelled as the library gives it.
        mount = os.path.join(self.root, "2026 Harbour")
        self.mounted(mount)
        linked = os.path.join(self.home.root, "Linked Pictures")
        _winapi.CreateJunction(self.root, linked)
        path = os.path.join(linked, "2026 Harbour", "IMG_0002.jpg")
        make_jpeg(path, size=(16, 16))
        went = recycle_bin.delete_file(path, keeping=recycle_bin.Keeping((linked,), 30, 5))
        self.assertFalse(went["for_good"])
        at_mount = os.path.join(linked, "2026 Harbour", paths.DELETED_FOLDER)
        self.assertTrue(os.path.isfile(os.path.join(at_mount, os.path.basename(self.today), "IMG_0002.jpg")))
        found, _away = recycle_bin.deleted_folders([linked])
        self.assertEqual([paths.key(at_mount)], [paths.key(kept.folder) for kept in found])


if __name__ == "__main__":
    unittest.main()
