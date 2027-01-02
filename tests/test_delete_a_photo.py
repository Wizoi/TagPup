"""Delete a photo (F8): into TagPup's bin, a file held open, a long name, Just look. Every delete of a photo or clip takes
one path, on Windows as on a Linux server (owner, Q5: "One path for all recycling"): renamed into the kept folder at the
top of its root (tagpup.files.recycle_bin.delete_file; the kept folder's own rules: test_a_deleted_photo_is_kept_for_its_days).
A photo under none of the library's roots -- a Just-look folder outside them -- is asked, and deleted for good only once
the owner confirmed it. Items an older TagPup sent to the Windows Recycle Bin stay there; nothing here reaches it.

Lifted: test_service_delete (the service: what leaves the library and in what order), the delete tests of
test_just_look_delete_and_rename_rules (#520-#525) and of test_just_look_bin_and_long_names (#528-#531), which keep the
rest (held-or-ignored, the file-only check, Smart Rename failing part-way). The Windows Recycle Bin's classes went with
it (unit B2): the copy through this PC of a file on a share (#694) and its checks (#703, #704, #706), which places have
a Bin (#529), and the membership's "permanent" answer. A delete of a file another program holds open (a viewer, a
scanner) fails, the file kept, and says who holds it when this PC can tell (lock_owners.explain, owner 2026-11-13). The
trailing-separator refusal of recycle_bin.problem is caught by the route first, as before.

The bin is the real one, in the test's home: nothing reaches, or reads, the owner's.
"""
import ctypes
import errno
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import library_dump  # noqa: E402
import page_fixtures  # noqa: E402
from service_fixture import TempLibrary  # noqa: E402

import test_just_look_edits as jl  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import field_values, names, recycle_bin  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.services import settings as library_settings  # noqa: E402

#: The replies of the photo panel's Delete (POST /api/photo/delete) its page tests answer from (harness.mjs deletedAs):
#: written by JustLookDelete.test_the_delete_replies_the_page_reads_are_written_for_its_test.
DELETE_REPLIES = page_fixtures.path_of("delete_replies.json")


def kept_names(root):
    """The files TagPup's bin keeps under `root`, by name."""
    return sorted(name for _folder, _dirs, files in os.walk(os.path.join(root, paths.DELETED_FOLDER)) for name in files)


def disk_of(total):
    """shutil.disk_usage stood in for: a disk of `total` bytes, its cap (deleted.cap_percent, 5%) a twentieth of it."""
    return mock.patch.object(recycle_bin.shutil, "disk_usage",
                             side_effect=lambda path: recycle_bin.shutil._ntuple_diskusage(total, 0, total))


class DeletingAPhoto(unittest.TestCase):
    """The service (tagpup.services.photos.delete): what it removes from the library, in what order, what its Result says.
    Lifted from test_service_delete; the four tests are two, every assertion kept."""

    def setUp(self):
        self.lib = TempLibrary(self)
        self.photo, self.other = self.lib.photo("finish.jpg"), self.lib.photo("finish_2.jpg")
        library_settings.stamp(self.lib.library)
        rooted = library_settings.change(self.lib.library, {library_settings.ROOTS: self.lib.photos})
        self.assertTrue(rooted.ok, rooted.message())
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)
        for path in (self.photo, self.other):
            self.lib.add_row(path)
            self.lib.add_face(path, [0, 0, 10, 8], name="Rowan Thackeray")
            self.lib.execute("INSERT INTO embeddings (photo_id, model, mtime, size, vector)"
                             " SELECT id, 'm|p|cropped|1.0|1', 1.0, 1, x'00' FROM photos WHERE path = ?", (path,))

    def delete(self, refusal=None):
        """Delete the photo, the system's own call of the move into the bin (a rename on Windows, a link elsewhere: the
        call names.move makes) refused `refusal` when there is one, as the volume refuses it."""
        if refusal is None:
            return photo_actions.delete(self.lib.library, self.photo, field_values.opened())
        call = "rename" if os.name == "nt" else "link"
        real = getattr(os, call)

        def refused(source, target, **kwargs):
            if paths.in_bin(target):
                raise refusal
            return real(source, target, **kwargs)
        with mock.patch.object(names.os, call, refused):
            return photo_actions.delete(self.lib.library, self.photo, field_values.opened())

    def across_volumes(self):
        """The OSError the system raises for a move across volumes: Windows' ERROR_NOT_SAME_DEVICE (17), which Python
        gives errno EXDEV, and EXDEV itself elsewhere."""
        if os.name == "nt":
            return OSError(None, "The system cannot move the file to a different disk drive", self.photo, 17)
        return OSError(errno.EXDEV, "Invalid cross-device link", self.photo)

    def counts(self, path):
        # Faces by their photo's path, and the faces that point at no photo row at all: a face whose photo row went while
        # it stayed would otherwise count as gone.
        return tuple(self.lib.rows(sql, (path,))[0][0] for sql in (
            "SELECT COUNT(*) FROM photos WHERE path = ?",
            "SELECT COUNT(*) FROM faces f LEFT JOIN photos p ON p.id = f.photo_id WHERE p.path = ? OR p.id IS NULL",
            "SELECT COUNT(*) FROM embeddings e LEFT JOIN photos p ON p.id = e.photo_id WHERE p.path = ? OR p.id IS NULL"))

    def test_a_photo_the_bin_refused_or_could_not_move_stays_in_the_library_and_one_it_took_takes_its_index_rows_only(self):
        # A root whose top TagPup's account may not make a folder in (a share's rights): asked, never a raw error.
        # Fails on the old code: the mkdir's own error, naming the native path, and never asked.
        real_mkdir = os.mkdir

        def no_right_to_make(path, *args):
            if os.path.lexists(path):
                return real_mkdir(path, *args)
            raise PermissionError(13, "Access is denied", path)
        with mock.patch.object(recycle_bin.os, "mkdir", no_right_to_make):
            unmade = photo_actions.delete(self.lib.library, self.photo, field_values.opened())
        self.assertEqual((False, 0), (unmade.ok, unmade.changed))
        self.assertIn("TagPup could not make its bin's folder beside it (Access is denied)", unmade.message())
        self.assertNotIn(self.lib.photos, unmade.message(), "no native path said")
        self.assertEqual(["finish.jpg"], unmade.details["not_kept"], "asked, for the page to confirm")
        self.assertFalse(os.path.lexists(os.path.join(self.lib.photos, paths.DELETED_FOLDER)))
        # A folder under the root that is another volume (a junction to it, its mount): the system refuses the move,
        # and it is asked. Fails on the old code on Windows: names.move let Windows' refusal through as any failure,
        # "It could not be moved", never asked, so the photo could not be deleted through TagPup at all.
        refused = self.delete(self.across_volumes())
        self.assertEqual(errno.EXDEV, self.across_volumes().errno)
        self.assertEqual((False, 0), (refused.ok, refused.changed))
        self.assertIn("not kept in TagPup's bin: TagPup could not move it into its bin: TagPup moves a file by",
                      refused.message())
        self.assertIn("two filesystems; keep the folder on one filesystem. Nothing was deleted.", refused.message())
        self.assertEqual(["finish.jpg"], refused.details["not_kept"], "asked, for the page to confirm")

        failed = self.delete(OSError(13, "the file is open elsewhere"))
        self.assertEqual(0, failed.changed)
        self.assertIn("It could not be moved into TagPup's bin (the file is open elsewhere)", failed.message())
        self.assertEqual((1, 1, 1), self.counts(self.photo), "kept whole")
        self.assertTrue(os.path.exists(self.photo))
        result = self.delete()
        self.assertEqual((1, 1, []), (result.attempted, result.changed, result.errors))
        self.assertEqual({"faces": 1, "photos": 1}, result.details["removed"])
        self.assertEqual((False, 30), (result.details["for_good"], result.details["keep_days"]))
        self.assertEqual((0, 0, 0), self.counts(self.photo))
        self.assertFalse(os.path.exists(self.photo))
        self.assertEqual(["finish.jpg"], kept_names(self.lib.photos))
        self.assertEqual((1, 1, 1), self.counts(self.other), "nothing else goes")

    @unittest.skipUnless(os.name == "nt", "a file held open is refused by Windows' sharing")
    def test_a_delete_of_a_file_another_program_holds_keeps_it_and_says_who_holds_it(self):
        held_by_us = r"It is held open by python\w*\.exe \(this TagPup process, pid %d\)\." % os.getpid()
        with open(self.photo, "rb"):
            result = self.delete()
        self.assertEqual((False, 0), (result.ok, result.changed))
        self.assertRegex(result.message(), held_by_us)
        self.assertTrue(os.path.exists(self.photo), "the file stays")
        self.assertEqual((1, 1, 1), self.counts(self.photo), "and its rows")
        self.assertEqual([], kept_names(self.lib.photos))


class JustLookDelete(jl.Base):
    """Delete in a folder the library does not hold (Just look, #520-#525, #528-#531): only an existing regular photo FILE
    goes, the reply says where it went. The library is rooted at Pictures: Regatta (held) and its Scans (not held) are
    under the root, Share/Lighthouse under none."""

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.home.root, "Pictures")
        rooted = library_settings.change(self.library, {library_settings.ROOTS: self.root})
        self.assertTrue(rooted.ok, rooted.message())
        self.before = library_dump.dump(self.library.path)
        recycle_bin.forget_deleted()
        self.addCleanup(recycle_bin.forget_deleted)

    def short(self, path):
        buffer = ctypes.create_unicode_buffer(300)
        ctypes.windll.kernel32.GetShortPathNameW(path, buffer, 300)
        return buffer.value or path

    def test_only_an_existing_regular_photo_file_is_sent_to_the_bin_in_a_folder_held_or_not(self):
        texts = [os.path.join(folder, "notes.txt") for folder in (self.lighthouse, self.regatta)]
        for text in texts:
            with open(text, "w") as handle:
                handle.write("not a photo")
        for path in (self.lighthouse, texts[0], self.short(texts[0]), self.loose[0] + os.sep,
                     os.path.join(self.lighthouse, "gone.jpg"),
                     self.regatta, texts[1], self.short(texts[1]), self.held[0] + os.sep):
            with mock.patch.object(names, "move", side_effect=AssertionError("something was moved into the bin")):
                reply = self.post("/photo/delete", {"path": path})
            self.assertIn(reply.status_code, (400, 409), (path, reply.data))
            self.assertFalse(reply.get_json()["success"])
        self.assertTrue(all(os.path.exists(path) for path in (self.lighthouse, self.regatta, *texts)))
        self.assertEqual(3, len([n for n in os.listdir(self.lighthouse) if n.endswith(".jpg")]))
        self.assertEqual(2, self.rows("SELECT COUNT(*) FROM photos")[0][0])
        self.assert_library_unchanged()
        for path in (self.lighthouse, texts[0], os.path.join(self.lighthouse, "missing.jpg")):   # the function itself
            with self.assertRaises(ValueError, msg=path):
                recycle_bin.delete_file(path, keeping=photo_actions.keeping_of(self.library))
        self.assertTrue(os.path.exists(texts[0]))
        self.assertEqual([], kept_names(self.root))

    def test_a_photo_under_the_root_is_kept_and_one_under_none_is_asked_and_the_reply_says_so(self):
        body = self.post("/photo/delete", {"path": self.scan}).get_json()
        self.assertEqual((False, 30), (body["for_good"], body["keep_days"]))
        self.assertEqual("Kept in TagPup's bin for 30 days. Nothing in library changed: it does not hold this folder.",
                         body["message"])
        self.assertEqual(["scan_01.jpg"], kept_names(self.root))
        asked = self.post("/photo/delete", {"path": self.loose[0]})
        self.assertEqual(400, asked.status_code, asked.data)
        self.assertEqual((["IMG_0001.jpg"], 0), (asked.get_json()["not_kept"], asked.get_json()["bin_full"]))
        self.assertIn(recycle_bin.UNDER_NO_ROOT_WHY, asked.get_json()["error"])
        self.assertTrue(os.path.exists(self.loose[0]), "asked, nothing touched")
        confirmed = self.post("/photo/delete", {"path": self.loose[0], "for_good": True}).get_json()
        self.assertTrue(confirmed["for_good"])
        self.assertIn("Deleted for good, as you confirmed: " + recycle_bin.UNDER_NO_ROOT_WHY, confirmed["message"])
        self.assertFalse(os.path.exists(self.loose[0]))
        self.assertEqual(["scan_01.jpg"], kept_names(self.root), "never kept, nor kept elsewhere")
        self.assert_library_unchanged()

    def test_the_delete_replies_the_page_reads_are_written_for_its_test(self):
        # The photo panel's Delete as the page sends it (web/tagpup/photo.js): {"path"}, and `for_good` once the owner
        # confirmed. `binned`: a photo of a folder the library holds, kept in TagPup's bin; `binned_file_only`: one of a
        # folder under the root it does not hold (the file only, said in `message`); `not_kept`: one the bin, nearly full,
        # would not keep (400, named, `bin_full`); `for_good`: that one again, confirmed; `refused`: a file that is not a
        # photo (400). The test's home is HOME.
        found = {}
        for name, path in (("binned", self.held[0]), ("binned_file_only", self.scan)):
            reply = self.post("/photo/delete", {"path": path})
            found[name] = {"status": reply.status_code, "reply": reply.get_json()}
        # A cap that holds the next photo alone, not beside what is kept: the bin is full.
        cap = sum(os.path.getsize(os.path.join(folder, name)) for folder, _dirs, files in
                  os.walk(os.path.join(self.root, paths.DELETED_FOLDER)) for name in files) + os.path.getsize(self.held[1]) - 1
        with disk_of(cap * 20):
            for name, for_good in (("not_kept", False), ("for_good", True)):
                reply = self.post("/photo/delete", {"path": self.held[1], "for_good": for_good})
                found[name] = {"status": reply.status_code, "reply": reply.get_json()}
        text_file = os.path.join(self.lighthouse, "notes.txt")
        with open(text_file, "w") as handle:
            handle.write("not a photo")
        reply = self.post("/photo/delete", {"path": text_file})
        found["refused"] = {"status": reply.status_code, "reply": reply.get_json()}
        self.assertEqual({"binned": 200, "binned_file_only": 200, "not_kept": 400, "for_good": 200, "refused": 400},
                         {name: each["status"] for name, each in found.items()}, found)
        self.assertEqual(([os.path.basename(self.held[1])], 1), (found["not_kept"]["reply"]["not_kept"],
                                                                  found["not_kept"]["reply"]["bin_full"]))
        self.assertEqual((False, True), (found["binned"]["reply"]["for_good"], found["for_good"]["reply"]["for_good"]))
        text = json.dumps(found)
        text = text.replace(json.dumps(self.home.root)[1:-1], "HOME")
        self.assertNotIn(json.dumps(os.path.basename(self.home.root))[1:-1], text, "a path of the test's home left in")
        text = json.dumps(json.loads(text), sort_keys=True, indent=1) + "\n"
        page_fixtures.hold_to(self, DELETE_REPLIES, text, "tests.test_delete_a_photo", "the photo panel's Delete")

    def test_the_8_3_name_of_a_longer_extension_is_refused(self):
        real = os.path.join(self.regatta, "holiday.jpgold")
        with open(real, "wb") as handle:
            handle.write(b"x")
        short = self.short(real)
        if short.lower() == real.lower():
            self.skipTest("this volume makes no 8.3 names")
        self.assertTrue(short.lower().endswith(".jpg"), short)
        self.assertIsNotNone(recycle_bin.problem(short))
        with mock.patch.object(names, "move", side_effect=AssertionError("moved")):
            reply = self.post("/photo/delete", {"path": short})
        self.assertIn(reply.status_code, (400, 409), reply.data)
        self.assertTrue(os.path.exists(real))


if __name__ == "__main__":
    unittest.main()
