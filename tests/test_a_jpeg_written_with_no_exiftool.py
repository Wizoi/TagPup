"""A JPEG's write is the library's alone (docs/plans/own-metadata-library.md, J3c cut 2a): the owner saves a photo's
keywords, caption and Date Taken, turns it, and the index bakes its folder, and no ExifTool is started for any of it --
not before the change is recorded (Fields.ready_to_write starts none for JPEGs alone), not at the write, not at the
read back, not at the undo. A write the library refuses (segment_edits.new_file's sentence) is refused with it
(field_values.JPEG_NOT_WRITTEN), the photo's bytes and its row as they were, no file left beside it, the change that
wrote nothing not kept: never handed to ExifTool's write.

The index's bake of a folder of JPEGs starts none either (the run no longer starts one before its first folder); a
folder holding a PNG, whose read and write are ExifTool's until P1, is refused once before it is planned
(Fields.ready_to_write, NOT_STARTED_TO_WRITE: no ExifTool starts), the run ended, never an unreadable line a photo.

ExifToolSession is patched to raise while each scenario runs, so any start fails the test; the photos are made, and read
back, by real ExifTool outside that window (tests/corpus.py, the oracle). Fails on the code before cut 2a (b30e76e8):
the save's Date Taken and the refused write fell to ExifTool's rewrite, and the bake started ExifTool before its first
folder.
"""
import os
import sys
import unittest
from contextlib import contextmanager
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exiftool_fields  # noqa: E402
import page_writes  # noqa: E402
import test_a_file_holds_what_exiftool_kept as kept  # noqa: E402
import test_the_index_writes_the_bake as index_bake  # noqa: E402
from test_file_journal import EXIFTOOL, field_of, keywords_of  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import containers, exiftool_session, field_values, segment_edits  # noqa: E402
from tagpup.services import bake_after_index, photos as photo_actions, tagging  # noqa: E402

#: What an ExifTool that cannot be started raises: its program missing, or refused by the machine.
NOT_STARTED = "[WinError 2] The system cannot find the file specified"


@contextmanager
def no_exiftool(starts=None):
    """ExifToolSession raising as one that cannot start does; each start attempt appended to `starts`."""
    def will_not_start(*args, **kwargs):
        if starts is not None:
            starts.append(args)
        raise FileNotFoundError(NOT_STARTED)
    with mock.patch.object(exiftool_session, "ExifToolSession", side_effect=will_not_start):
        yield


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


@unittest.skipIf(EXIFTOOL is None, "ExifTool not installed")
class AJpegWrittenWithNoExifTool(kept.BakeCase):

    def fields(self):
        return exiftool_fields.opened(self, EXIFTOOL)

    def row_of(self, path):
        return self.rows("SELECT * FROM photos WHERE path = ?", (path,))

    def test_a_save_a_turn_and_a_bake_are_written_and_undone_with_no_exiftool_started(self):
        a = self.undated("a.jpg")
        base, starts = page_writes.base(self.library, a), []
        with no_exiftool(starts):
            saved = tagging.save_photo(self.library, a, "Quay at dusk", ["Beach", "Places/Quay"], "2019-06-15T10:30:00",
                                       self.fields(), "", base=base)
            turned = photo_actions.rotate(self.library, a, "right", self.fields())
            baked = self.bake([a], self.values(1))
        self.assertEqual([(True, 1)] * 3, [(each.ok, each.changed) for each in (saved, turned, baked)],
                         [each.message() for each in (saved, turned, baked)])
        self.assertEqual([], starts, "ExifTool was started for a JPEG's write")
        self.assertEqual((["Beach", "Places/Quay"], "Quay at dusk", "2019:06:15 10:30:00", 6),
                         (keywords_of(a), field_of(a, "XMP:Title"), str(field_of(a, "EXIF:DateTimeOriginal")),
                          field_of(a, "EXIF:Orientation")))
        self.assert_baked(a, self.values(1), 1)
        with no_exiftool(starts):
            undone = [self.undo(each.details["change"]) for each in (baked, turned, saved)]
        self.assertEqual([(1, [])] * 3, [(each.changed, each.errors) for each in undone])
        self.assertEqual([], starts, "ExifTool was started for a JPEG's undo")
        self.assertEqual((["Beach"], None, None), (keywords_of(a), field_of(a, "XMP:Title"),
                                                   field_of(a, "EXIF:DateTimeOriginal")))
        self.assertFalse(os.path.exists(exiftool_session.scratch_of(a)))

    def test_a_write_the_library_refuses_keeps_the_photo_and_its_row_and_starts_no_exiftool(self):
        refused = containers.Refusal("Its layout is one TagPup does not rewrite.")
        writes = {
            "save": lambda a, base: tagging.save_photo(self.library, a, "Quay at dusk", ["Beach"], None, self.fields(), "",
                                                       base=base),
            "turn": lambda a, base: photo_actions.rotate(self.library, a, "right", self.fields()),
            "bake": lambda a, base: self.bake([a], self.values(40)),
        }
        for name, write in writes.items():
            with self.subTest(write=name):
                a = self.make_read("%s.jpg" % name)
                before, row, base, starts = bytes_of(a), self.row_of(a), page_writes.base(self.library, a), []
                with no_exiftool(starts), mock.patch.object(segment_edits, "new_header", return_value=None), \
                        mock.patch.object(segment_edits, "new_file", return_value=refused):
                    result = write(a, base)
                self.assertEqual((0, [a]), (result.changed, [what for what, _why in result.errors]), result.message())
                said = str(result.errors[0][1])
                self.assertEqual((True, True), (field_values.JPEG_NOT_WRITTEN.split(":")[0] in said,
                                                refused.reason in said), said)
                self.assertEqual([], starts, "ExifTool was started for a JPEG's write")
                self.assertEqual((before, row), (bytes_of(a), self.row_of(a)), "the photo or its row changed")
                self.assertFalse(os.path.exists(exiftool_session.scratch_of(a)), "a file was left beside the photo")
                self.assertEqual([], self.rows("SELECT id FROM change_files WHERE path = ?", (a,)),
                                 "a change that wrote nothing was kept")


@unittest.skipIf(EXIFTOOL is None, "ExifTool not installed")
class TheIndexsBakeWithNoExifTool(unittest.TestCase):
    """The index's bake (bake_after_index.bake_folders) of folders the index read, run with no ExifTool to start."""
    setUp = index_bake.TheIndexWritesTheBake.setUp
    picture = index_bake.TheIndexWritesTheBake.picture
    index = index_bake.TheIndexWritesTheBake.index
    query = index_bake.TheIndexWritesTheBake.query
    fingerprint_row = index_bake.TheIndexWritesTheBake.fingerprint_row
    assertBaked = index_bake.TheIndexWritesTheBake.assertBaked

    def indexed_not_baked(self, *folders):
        with mock.patch.object(bake_after_index, "bake_folders"):
            self.index(*folders)

    def baked(self, folders, starts):
        with no_exiftool(starts):
            return bake_after_index.bake_folders(self.library, exiftool_fields.opened(self, EXIFTOOL),
                                                 index_bake.DETECTOR, folders, {})

    def test_a_folder_of_jpegs_is_baked_with_none_and_one_holding_a_png_is_refused_before_it_is_planned(self):
        a, b = self.picture("a.jpg", (200, 40, 40)), self.picture("b.jpg", (40, 200, 40))
        self.indexed_not_baked()
        starts = []
        done = self.baked([self.folder], starts)
        self.assertEqual((2, [], False), (done.written, starts, done.stalled))
        self.assertBaked(a, 1)
        self.assertBaked(b, 0)

        quay = paths.stored(os.path.join(self.home.root, "Quay"))
        os.makedirs(quay)
        for name in ("quay.png", "slipway.png"):
            Image.new("RGB", index_bake.SIZE, (40, 120, 200)).save(os.path.join(quay, name), "PNG")
        self.picture("c.jpg", (40, 40, 200))
        self.indexed_not_baked(quay, self.folder)
        with self.assertRaisesRegex(field_values.Refused, field_values.NOT_STARTED_TO_WRITE):
            self.baked([self.folder, quay], starts)
        self.assertEqual(1, len(starts), "one start attempt, not one a photo")
        self.assertBaked(os.path.join(self.folder, "c.jpg"), 0)


if __name__ == "__main__":
    unittest.main()
