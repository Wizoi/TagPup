"""On a Linux server a photo rewritten by a save keeps its group and its mode (docs/plans/linux-install.md, L1; F27).

The owner's photos live on a group-writable folder of a Linux server, TagPup's user and the owner's file-share user both
in its photos group (owner, Q13: "A"). The library's rewrite writes the new file beside the photo and moves it over it
(tagpup.files.field_values._landed): a new file made as any file is would take TagPup's own group and the umask's mode,
and the owner's file-share user could no longer write, or even read, the photo it had. Here the new file takes the
photo's group and mode first, its setuid and setgid left out, its owner TagPup's user; a look at the photo that fails
before the move refuses the write, the photo as it was, and so does a photo of a group TagPup's user is not in, the
sentence saying which. Until then the new file, a whole copy of the photo, is TagPup's user's alone to read. Runs on
GitHub's Linux job only; on Windows it skips.
"""
import errno
import os
import stat
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from tagpup.files import field_values, in_place  # noqa: E402

KEYWORDS = {"XMP:Subject": ["Places/Harbour"], "IPTC:Keywords": ["Places/Harbour"]}


@unittest.skipUnless(sys.platform.startswith("linux"), "a Linux server's groups and modes")
class APhotoRewrittenOnLinuxKeepsItsMode(unittest.TestCase):
    def setUp(self):
        home = own_home.for_test(self, prefix="kept_mode_")
        folder = os.path.join(home.root, "Pictures")
        os.makedirs(folder)
        self.photo = os.path.join(folder, "harbour.jpg")
        Image.new("RGB", (48, 32), (90, 120, 150)).save(self.photo, "JPEG")
        # The photos group: one TagPup's user is in beside its own, as the owner's file-share user is.
        others = [group for group in os.getgroups() if group != os.getegid()]
        self.group = others[0] if others else os.getegid()
        os.chown(self.photo, -1, self.group)
        os.chmod(self.photo, 0o6664)      # its group writes it, others read it; setuid and setgid set
        self.was = os.stat(self.photo)

    def test_a_save_keeps_the_photos_group_and_mode_and_tagpup_owns_it(self):
        field_values.opened().write(self.photo, KEYWORDS)
        now = os.stat(self.photo)
        self.assertNotEqual(self.was.st_ino, now.st_ino, "the save was not the library's rewrite")
        self.assertEqual(0o664, stat.S_IMODE(now.st_mode), "its mode, setuid and setgid left out")
        self.assertEqual(self.group, now.st_gid)
        self.assertEqual(os.geteuid(), now.st_uid)
        self.assertFalse(os.path.exists(in_place.scratch_of(self.photo)))
        self.assertEqual(["Places/Harbour"], field_values.opened().read_one(self.photo, ["XMP:Subject"], whole=False)
                         .get("XMP:Subject"))

    def test_the_new_file_is_tagpups_alone_until_it_takes_the_photos_mode(self):
        real_check, modes = field_values._same_picture, []

        def check(photo, scratch, *args, **options):
            modes.append(stat.S_IMODE(os.stat(scratch).st_mode))
            return real_check(photo, scratch, *args, **options)
        umask = os.umask(0o022)
        self.addCleanup(os.umask, umask)
        with mock.patch.object(field_values, "_same_picture", check):
            field_values.opened().write(self.photo, KEYWORDS)
        self.assertEqual([0o600], modes, "a copy of the photo others could read while it was written and checked")
        self.assertEqual(0o664, stat.S_IMODE(os.stat(self.photo).st_mode))

    def test_a_photo_of_a_group_tagpup_is_not_in_is_refused_and_says_so(self):
        with open(self.photo, "rb") as handle:
            before = handle.read()
        # Only root can give a photo a group its user is not in: the refusal is the one Linux answers.
        refusal = PermissionError(errno.EPERM, os.strerror(errno.EPERM))
        with mock.patch("os.fchown", side_effect=refusal), self.assertRaises(OSError) as refused:
            field_values.opened().write(self.photo, KEYWORDS)
        self.assertEqual(errno.EPERM, refused.exception.errno)
        said = str(refused.exception)
        self.assertIn("TagPup's user is not in that group", said)
        self.assertIn("the photo is as it was", said)
        self.assertNotIn("read-only", said)
        self.assertNotIn(self.photo, said)
        with open(self.photo, "rb") as handle:
            self.assertEqual(before, handle.read())
        self.assertFalse(os.path.exists(in_place.scratch_of(self.photo)), "the write's own new file is removed")

    def test_a_look_at_the_photo_that_fails_before_the_move_refuses_the_write(self):
        with open(self.photo, "rb") as handle:
            before = handle.read()
        real_stat, real_check, checked = os.stat, field_values._same_picture, []

        def check(*args, **options):
            answer = real_check(*args, **options)
            checked.append(answer)
            return answer

        def look(path, *args, **options):
            if checked and os.fspath(path) == self.photo:
                raise PermissionError(errno.EACCES, "Permission denied")
            return real_stat(path, *args, **options)
        with mock.patch.object(field_values, "_same_picture", check), mock.patch("os.stat", look), \
                self.assertRaises(OSError) as refused:
            field_values.opened().write(self.photo, KEYWORDS)
        self.assertEqual([True], checked, "the picture check passed: the look after it failed")
        self.assertEqual(errno.EACCES, refused.exception.errno)
        self.assertIn("could not be given the photo's group and mode", str(refused.exception))
        self.assertIn("the photo is as it was", str(refused.exception))
        self.assertNotIn("read-only", str(refused.exception))
        with open(self.photo, "rb") as handle:
            self.assertEqual(before, handle.read())
        now = os.stat(self.photo)
        self.assertEqual((self.was.st_ino, self.was.st_mode, self.was.st_gid), (now.st_ino, now.st_mode, now.st_gid))
        self.assertFalse(os.path.exists(in_place.scratch_of(self.photo)), "the write's own new file is removed")


if __name__ == "__main__":
    unittest.main()
