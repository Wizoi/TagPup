"""On a Linux server a move never lands on a file (scenario F24; run on GitHub's Linux job, skipped elsewhere).

POSIX's rename puts a file over one already at the new name, where Windows' refuses, and every move of TagPup's is to a
name no file may hold: a Smart Rename, a move aside, a part claimed, a clip's copy put in place. names.move links the new
name and then unlinks the old. The owner renames a folder's photos in quick succession: of two moves to one name the
first wins and the second is refused, both files kept; a volume that will not link (EPERM: FAT, SMB, FUSE, the kernel's
protected_hardlinks; EXDEV: two filesystems) is refused in a sentence naming the fix, the file where it was and no copy
made; an unlink that fails takes the new name away again. A kill between the link and the unlink is the settle's
(tests/test_a_rename_stopped_part_way.py, which runs on Windows too). Files made here, in a folder of the test's own.
"""
import errno
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tagpup.files import names  # noqa: E402


@unittest.skipUnless(sys.platform.startswith("linux"), "a Linux server's move; run on GitHub's Linux job")
class AMoveOnLinux(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="tagpup_move_")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.a, self.b = (self.file(name, name.encode()) for name in ("IMG_0001.jpg", "IMG_0002.jpg"))

    def file(self, name, data):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as out:
            out.write(data)
        return path

    def held(self, path):
        with open(path, "rb") as handle:
            return handle.read()

    def test_moves_by_link_and_unlink_here(self):
        self.assertTrue(names.BY_LINK)

    def test_a_move_keeps_the_file_under_its_new_name_alone(self):
        ino, target = os.stat(self.a).st_ino, os.path.join(self.folder, "Regatta - 1.jpg")
        names.move(self.a, target)
        self.assertFalse(os.path.lexists(self.a))
        self.assertEqual((ino, 1), (os.stat(target).st_ino, os.stat(target).st_nlink), "copied, or left under two names")

    def test_a_link_is_moved_as_itself(self):
        link, target = os.path.join(self.folder, "latest.jpg"), os.path.join(self.folder, "newest.jpg")
        os.symlink(self.a, link)
        names.move(link, target)
        self.assertTrue(os.path.islink(target))
        self.assertEqual(1, os.stat(self.a).st_nlink, "the file it points to was given a second name")

    def test_of_two_moves_to_one_name_the_first_wins_and_the_second_is_refused(self):
        target = os.path.join(self.folder, "Regatta - 1.jpg")
        names.move(self.a, target)
        with self.assertRaises(FileExistsError):
            names.move(self.b, target)
        self.assertEqual((b"IMG_0001.jpg", b"IMG_0002.jpg"), (self.held(target), self.held(self.b)),
                         "the second move landed on the first")

    def test_a_smart_rename_onto_a_name_taken_puts_every_photo_back(self):
        # Two runs planned at once: neither saw the other's photo in its way.
        with self.assertRaises(names.RenameFailed) as refused:
            names.rename_all({self.a: self.b}, aside={})
        self.assertIn("Every photo was put back", refused.exception.message())
        self.assertEqual(["IMG_0001.jpg", "IMG_0002.jpg"], sorted(os.listdir(self.folder)))
        self.assertEqual(b"IMG_0002.jpg", self.held(self.b))

    def test_a_swap_of_two_names_lands_on_neither(self):
        names.rename_all({self.a: self.b, self.b: self.a}, aside={})
        self.assertEqual((b"IMG_0002.jpg", b"IMG_0001.jpg"), (self.held(self.a), self.held(self.b)))
        self.assertEqual(["IMG_0001.jpg", "IMG_0002.jpg"], sorted(os.listdir(self.folder)))

    def test_a_volume_that_will_not_link_is_refused_in_a_sentence_and_nothing_is_copied(self):
        target = os.path.join(self.folder, "Regatta - 1.jpg")
        for number, fix in ((errno.EPERM, "protected_hardlinks"), (errno.EXDEV, "one filesystem")):
            with self.subTest(errno.errorcode[number]):
                refusal = OSError(number, os.strerror(number), self.a, None, target)
                with mock.patch.object(names.os, "link", side_effect=refusal), \
                        mock.patch.object(names.os, "rename") as rename:
                    with self.assertRaises(names.MoveRefused) as refused:
                        names.move(self.a, target)
                self.assertIn(fix, str(refused.exception))
                self.assertNotIn("[Errno", str(refused.exception))
                self.assertFalse(rename.called, "a rename could land on a file")
                self.assertEqual(["IMG_0001.jpg", "IMG_0002.jpg"], sorted(os.listdir(self.folder)))

    def test_an_unlink_that_fails_takes_the_new_name_away_again(self):
        target, real = os.path.join(self.folder, "Regatta - 1.jpg"), os.unlink

        def unlink(path, *args, **kwargs):
            if path == self.a:
                raise PermissionError(errno.EACCES, "Permission denied", path)
            return real(path, *args, **kwargs)

        with mock.patch.object(names.os, "unlink", side_effect=unlink):
            with self.assertRaises(PermissionError):
                names.move(self.a, target)
        self.assertFalse(os.path.lexists(target))
        self.assertEqual(1, os.stat(self.a).st_nlink)


if __name__ == "__main__":
    unittest.main()
