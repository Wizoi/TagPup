"""The folder watcher on a Linux server (Files, F26; docs/plans/linux-install.md, L10): real watchdog on inotify, over
temporary folders, while an index reads a large folder.

An index reading a folder's photos notifies nothing: a watch asks inotify for no open, access or close without a write
(watching._Handler.EVENTS). A folder past one of Linux's inotify limits (max_user_watches, one watch a folder;
max_user_instances, one a watched folder) is not watched, said once in a sentence the status carries, and not asked
again: the watches it took are let go of. A folder made under a watched one past the limit lets go of the watch and syncs
its library whole once. The kernel's queue overflowing syncs the library whole. A photo the bin lets go of, and its day
folder, are no sync. Linux only: on Windows inotify is not there and this file skips; the watcher's rules on Windows
are tests/test_folder_watcher.py. The limits are reached by the kernel's own answer (errno) given to watchdog's call,
not by lowering the machine's limits, which a test may not change.
"""
import ctypes
import errno
import os
import struct
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import images  # noqa: E402
from tagpup.jobs import watching  # noqa: E402

ON_LINUX = sys.platform.startswith("linux")
if ON_LINUX:
    from watchdog.observers import inotify_c


class Stand:
    """A library as the watcher sees one: a key and a name."""

    def __init__(self, name):
        self.name = name
        self.key = name


def a_photo(path):
    with open(path, "wb") as handle:
        handle.write(b"\xff\xd8\xff\xe0" + bytes(64))
    return path


def an_inotify_instance(fd):
    """Is `fd` an inotify instance this process holds open? Its watches count toward the user's limit."""
    try:
        return os.readlink("/proc/self/fd/%d" % fd) == "anon_inode:inotify"
    except FileNotFoundError:
        return False


def refused(code):
    """A stand-in for one of inotify's calls that the kernel refuses with `code`, as it does at a limit."""
    def call(*_args):
        ctypes.set_errno(code)
        return -1
    return call


@unittest.skipUnless(ON_LINUX, "inotify, on a Linux server")
class TheWatcherOnInotify(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="watcher_linux_")
        self.root = os.path.join(self.home.root, "Photos")
        os.makedirs(os.path.join(self.root, "Regatta"))
        self.library = Stand("harbour")
        self.synced, self.told, self.looks = [], [], 0

    def sync(self, library, folder):
        self.synced.append(folder)

    def followed(self, library, photos):
        """The photos a folder's notifications named, asked whether they were TagPup's own writes: yes, so no sync."""
        self.told.append(sorted(paths.key(photo) for photo in photos))
        return True

    def folders(self, library):
        self.looks += 1
        return [self.root]

    def make(self, **options):
        # No catch-up: the library was synced whole lately. A look at its folders every RECHECK of `recheck`.
        options = dict(dict(debounce=0.05, recheck=30.0, tick=0.01), **options)
        watcher = watching.Watcher(lambda: [self.library], self.folders, self.sync, images.is_found,
                                   recent=lambda library: True, followed=self.followed, **options)
        self.addCleanup(watcher.stop, 10)
        watcher.start()
        return watcher

    def watching(self, watcher):
        wait_until(lambda: watcher.watched() == [paths.stored(self.root)], what="the watch on the root")

    def root_of(self, watcher):
        return watcher.status()["roots"][0]

    @staticmethod
    def idle(watcher):
        told = watcher.status()["libraries"].values()
        return not watcher.busy() and not any(each["pending_folders"] or each["whole_pending"] for each in told)

    def written_after(self, watcher):
        """A photo written now, heard and asked of (followed): a watch's notifications come in order on one queue, so
        whatever the test did before it has been noted, and once the watcher is idle, synced or not."""
        photo = a_photo(os.path.join(self.root, "Regatta", "heat %d.jpg" % (len(self.told) + 100)))
        wait_until(lambda: [paths.key(photo)] in self.told, what="the notifications of the photo written")
        wait_until(lambda: self.idle(watcher), what="the watcher to have nothing waiting and nothing syncing")
        return paths.key(photo)

    def test_an_index_reads_a_folder_and_no_sync_follows(self):
        photos = [a_photo(os.path.join(self.root, "Regatta", "heat %d.jpg" % n)) for n in range(1, 41)]
        watcher = self.make()
        self.watching(watcher)
        for photo in photos:           # the index reads each, and its bake opens it again
            for _ in range(2):
                os.stat(photo)
                with open(photo, "rb") as handle:
                    handle.read()
        written = self.written_after(watcher)
        self.assertEqual([[written]] * len(self.told), self.told, "a photo only read was noted")
        self.assertEqual([], self.synced)

    def refused_as_it_starts(self, call, code):
        """The root's watch refused by the kernel's `code` at `call`: not watched, said once, not asked again over the
        looks after, and nothing of the refused watch left open."""
        os.makedirs(os.path.join(self.root, "Heats"))
        os.makedirs(os.path.join(self.root, "Quayside"))
        real, asked = getattr(inotify_c, call), []

        def ask(*args):
            asked.append(args)
            # The root's own watch and one folder's are given (max_user_watches reached part way), then none.
            if call == "inotify_add_watch" and len(asked) <= 2:
                return real(*args)
            return refused(code)()
        with mock.patch.object(inotify_c, call, side_effect=ask), \
                self.assertLogs("tagpup.jobs.watching", "WARNING") as logs:
            watcher = self.make(recheck=0.02)
            wait_until(lambda: self.root_of(watcher).get("not_watched"), what="the root said not watched")
            times = len(asked)
            looked = self.looks
            wait_until(lambda: self.looks >= looked + 3, what="three more looks at the roots")
        self.assertEqual(watching.LIMITS[code], self.root_of(watcher)["not_watched"])
        self.assertFalse(self.root_of(watcher)["watched"])
        self.assertEqual([], watcher.watched())
        self.assertEqual(times, len(asked), "asked again")
        said = [line for line in logs.output if "is not watched" in line]
        self.assertEqual(1, len(said), logs.output)
        self.assertIn(paths.stored(self.root), said[0])
        self.assertIn(watching.LIMITS[code], said[0])
        if call == "inotify_add_watch":
            # The instance the refused watch was made in, its first call's fd, is closed with the watches it took.
            self.assertFalse(an_inotify_instance(asked[0][0]), "the refused watch's instance is still open")

    def test_a_folder_past_max_user_watches_is_not_watched_said_once_and_not_asked_again(self):
        self.refused_as_it_starts("inotify_add_watch", errno.ENOSPC)

    def test_a_folder_past_max_user_instances_is_not_watched_said_once_and_not_asked_again(self):
        self.refused_as_it_starts("inotify_init", errno.EMFILE)

    def test_a_folder_made_past_max_user_watches_lets_go_of_the_watch_and_syncs_whole_once(self):
        watcher = self.make()
        self.watching(watcher)
        with mock.patch.object(inotify_c, "inotify_add_watch", side_effect=refused(errno.ENOSPC)), \
                self.assertLogs("tagpup.jobs.watching", "WARNING") as logs:
            os.makedirs(os.path.join(self.root, "Quayside", "Heats"))
            wait_until(lambda: self.root_of(watcher).get("not_watched"), what="the root said not watched")
            wait_until(lambda: watcher.watched() == [], what="its watch let go of")
            wait_until(lambda: self.synced == [None] and self.idle(watcher), what="its library synced whole")
        self.assertEqual(watching.LIMITS[errno.ENOSPC], self.root_of(watcher)["not_watched"])
        self.assertEqual(1, len([line for line in logs.output if "is not watched" in line]), logs.output)

    def test_the_kernels_queue_overflowing_syncs_the_library_whole(self):
        # No watch on the root's parent (max_watches 1), so the one inotify read after the patch is the root's.
        watcher = self.make(max_watches=1)
        self.watching(watcher)
        overflowed = struct.pack("iIII", -1, inotify_c.InotifyConstants.IN_Q_OVERFLOW, 0, 0)
        real, given = os.read, []

        def read(fd, size):
            found = real(fd, size)
            if size == inotify_c.DEFAULT_EVENT_BUFFER_SIZE and not given:
                given.append(fd)
                return overflowed   # what the kernel reads once its queue (max_queued_events) was full
            return found
        with mock.patch.object(inotify_c.os, "read", side_effect=read), \
                self.assertLogs("tagpup.jobs.watching", "WARNING") as logs:
            a_photo(os.path.join(self.root, "Regatta", "heat 1.jpg"))
            wait_until(lambda: None in self.synced, what="the library synced whole")
        self.assertEqual([None], self.synced)
        self.assertTrue(any("were lost" in line and paths.stored(self.root) in line for line in logs.output),
                        logs.output)

    def test_a_photo_the_bin_lets_go_of_and_its_day_folder_are_no_sync(self):
        kept = os.path.join(self.root, paths.DELETED_FOLDER, "2026-12-01")
        os.makedirs(kept)
        photo = a_photo(os.path.join(kept, "heat 3.jpg"))
        watcher = self.make()
        self.watching(watcher)
        os.remove(photo)
        os.rmdir(kept)
        self.written_after(watcher)
        self.assertEqual([], self.synced)


if __name__ == "__main__":
    unittest.main()
