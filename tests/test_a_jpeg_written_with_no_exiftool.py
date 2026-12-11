"""A JPEG's write is the library's alone (docs/plans/own-metadata-library.md, J3c cut 2a): the owner saves a photo's
keywords, caption and Date Taken, turns it, and the index bakes its folder, and no ExifTool is started for any of it --
not before the change is recorded, not at the write, not at the
read back, not at the undo. A write the library refuses (segment_edits.new_file's sentence) is refused with it
(field_values.WRITE_REFUSED), the photo's bytes and its row as they were, no file left beside it, the change that
wrote nothing not kept: never handed to ExifTool's write.

The index's bake of a folder of JPEGs starts none either (the run no longer starts one before its first folder), nor
of a folder holding TIFFs, whose write is the library's since P1 cut 2b.

oracle.ExifToolSession is patched to raise while each scenario runs, so any start fails the test; the photos are made, and read
back, by real ExifTool outside that window (tests/corpus.py, the oracle). Fails on the code before cut 2a (b30e76e8):
the save's Date Taken and the refused write fell to ExifTool's rewrite, and the bake started ExifTool before its first
folder.
"""
import os
import re
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_writes  # noqa: E402
import test_a_file_holds_what_exiftool_kept as kept  # noqa: E402
import test_the_index_writes_the_bake as index_bake  # noqa: E402
from test_file_journal import field_of, keywords_of  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import containers, field_values, in_place, segment_edits  # noqa: E402
from tests import oracle  # noqa: E402
from tagpup.services import bake_after_index, photos as photo_actions, tagging  # noqa: E402

#: Every start of an ExifTool raising as one that cannot start does (the png and tiff tests import it here).
no_exiftool = oracle.no_exiftool


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


class AJpegWrittenWithNoExifTool(kept.BakeCase):

    def fields(self):
        return field_values.opened()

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
        self.assertFalse(os.path.exists(in_place.scratch_of(a)))

    def test_a_bigtiff_and_a_webp_are_refused_with_the_librarys_sentence_and_no_exiftool_asked(self):
        # Neither is a layout the library rewrites (in_place.NOT_REWRITTEN; 0 of each live, 2026-12-06; a WebP is a type
        # the indexer takes): refused before a byte, nothing left beside it, no ExifTool started. Fails on the code before
        # P1 cut 2b, where a WebP's write was ExifTool's (the start raised, never Refused).
        from PIL import Image

        webp, big = os.path.join(self.folder, "a.webp"), os.path.join(self.folder, "a.tif")
        Image.new("RGB", (16, 12), (90, 110, 130)).save(webp, "WEBP")
        with open(big, "wb") as handle:
            handle.write(b"II+\x00\x08\x00\x00\x00" + bytes(80))
        for path in (big, webp):
            with self.subTest(path=os.path.basename(path)):
                before, starts = bytes_of(path), []
                with no_exiftool(starts), self.assertRaisesRegex(
                        field_values.Refused, re.escape(field_values.WRITE_REFUSED % in_place.NOT_REWRITTEN)):
                    self.fields().write(path, {"XMP:Subject": ["Quay"]})
                self.assertEqual(([], before), (starts, bytes_of(path)))
                self.assertFalse(os.path.exists(in_place.scratch_of(path)), "a file was left beside it")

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
                self.assertEqual((True, True), (field_values.WRITE_REFUSED.split(":")[0] in said,
                                                refused.reason in said), said)
                self.assertEqual([], starts, "ExifTool was started for a JPEG's write")
                self.assertEqual((before, row), (bytes_of(a), self.row_of(a)), "the photo or its row changed")
                self.assertFalse(os.path.exists(in_place.scratch_of(a)), "a file was left beside the photo")
                self.assertEqual([], self.rows("SELECT id FROM change_files WHERE path = ?", (a,)),
                                 "a change that wrote nothing was kept")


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
            return bake_after_index.bake_folders(self.library, field_values.opened(),
                                                 index_bake.DETECTOR, folders, {})

    def test_a_folder_of_jpegs_and_one_holding_tiffs_are_baked_with_none_started(self):
        a, b = self.picture("a.jpg", (200, 40, 40)), self.picture("b.jpg", (40, 200, 40))
        self.indexed_not_baked()
        starts = []
        done = self.baked([self.folder], starts)
        self.assertEqual((2, [], False), (done.written, starts, done.stalled))
        self.assertBaked(a, 1)
        self.assertBaked(b, 0)

        quay = paths.stored(os.path.join(self.home.root, "Quay"))
        os.makedirs(quay)
        for name in ("quay.tif", "slipway.tif"):
            Image.new("RGB", index_bake.SIZE, (40, 120, 200)).save(os.path.join(quay, name), "TIFF")
        self.picture("c.jpg", (40, 40, 200))
        self.indexed_not_baked(quay, self.folder)
        done = self.baked([self.folder, quay], starts)
        self.assertEqual((3, [], False), (done.written, starts, done.stalled))
        for path in (os.path.join(self.folder, "c.jpg"), os.path.join(quay, "quay.tif"), os.path.join(quay, "slipway.tif")):
            self.assertBaked(path, 0)


if __name__ == "__main__":
    unittest.main()
