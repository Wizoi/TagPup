"""A keyword save of a photo whose IFD0 has no place for XPKeywords (scenario F1; owner, 2026-12-07, #3782).

Another program left some photos' IFD0 entries out of tag order (13 live JPEGs of photo_index hold no XPKeywords in
one; the census in docs/domains/files.md, "The EXIF block editor"). The library's EXIF editor never reorders a table
another program wrote, so a new XPKeywords entry has no place in one. A save that the patch in place cannot take (its
keywords outgrow the XMP padding) goes to the rewrite, which used to write XPKeywords whatever the photo held and so
refused the save whole. Now the rewrite leaves XPKeywords unwritten in such a photo: the keywords reach its XMP and IPTC,
the save succeeds, the journal and the row record what the file holds (XPKeywords as it was: none), and undo puts back
what the save changed. A photo whose IFD0 is out of order and that holds XPKeywords has it written as before; so does a
photo whose IFD0 is in order. A save cut off after its file was written and before its row was recorded is settled by
the next start as done, not as a conflict; a save repeated writes nothing.

The photos are written by ExifTool as another program writes them, IFD0's first two entries then swapped (the live
shape: a tag pair out of order, every other entry and value where it was); their rows are the indexer's
(photo_rows.add_read). Fails on the old code: the selection's photo out of order is refused ("The IFD0 IFD's entries
are not in tag order"), and nothing of it written.
"""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import photo_rows  # noqa: E402
from test_a_crash_part_way_is_settled_at_the_next_start import GONE, start_again  # noqa: E402
from test_a_file_holds_what_exiftool_kept import ReadFilesCase  # noqa: E402
from test_file_journal import EXIFTOOL, Crash, crash_at, field_of, keywords_of  # noqa: E402

from tagpup.files import field_values  # noqa: E402
from tagpup.files import containers  # noqa: E402
from tagpup.services import file_changes, tagging  # noqa: E402
from tagpup.store import db  # noqa: E402

#: More keywords than ExifTool's 2 KB of XMP padding holds: the save is the rewrite's, not a patch in place.
MANY = ["Places/Harbour/Quay %02d on the long eastern breakwater" % number for number in range(48)]
XP = "EXIF:XPKeywords"
#: The fields of a row a keyword save makes follow its file (fields.keyword_fields; XPKeywords no read records).
KEYWORDS = ("XMP:Subject", "XMP:HierarchicalSubject", "IPTC:Keywords")


def ifd0_tags(path):
    """The tags of the photo's IFD0 entries, in the order its table holds them."""
    with open(path, "rb") as handle:
        data = handle.read()
    exif = containers.read(io.BytesIO(data)).of_kind("exif")[0]
    tiff = containers.exif_tiff(data[exif.offset + 4 + len(containers.EXIF_HEAD):exif.end])
    return [entry[0] for entry in tiff.named["ifd0"].entries]


def swap_first_two_ifd0_entries(path):
    """Another program's IFD0: its first two entries out of tag order, every value where it was."""
    with open(path, "rb") as handle:
        data = handle.read()
    exif = containers.read(io.BytesIO(data)).of_kind("exif")[0]
    tiff = exif.offset + 4 + len(containers.EXIF_HEAD)
    order = "big" if data[tiff:tiff + 2] == b"MM" else "little"
    first = tiff + int.from_bytes(data[tiff + 4:tiff + 8], order) + 2
    second = first + 12
    with open(path, "wb") as handle:
        handle.write(data[:first] + data[second:second + 12] + data[first:second] + data[second + 12:])


class AKeywordSaveBesideAnIfd0OutOfOrder(ReadFilesCase):
    def photo(self, name, out_of_order=True, xp=False):
        """A photo holding Beach, its camera in IFD0; out of order as another program left it; with XPKeywords or not."""
        values = {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"], "EXIF:Make": "TestCam", "EXIF:Model": "T 100",
                  "EXIF:Software": "Darkroom 2.1", "EXIF:ExifVersion": "0232"}
        if xp:
            values[XP] = "Beach"
        path = corpus.jpeg(os.path.join(self.folder, name), values, EXIFTOOL)
        if out_of_order:
            swap_first_two_ifd0_entries(path)
        read = {field: values[field] for field in ("XMP:Subject", "IPTC:Keywords")}
        db.write_with_connection(self.library.path, lambda conn: photo_rows.add_read(conn, path, read))
        return path

    def assert_row_follows(self, path):
        """The row's keyword fields are a fresh read's of the file (photo_rows.read_whole: the indexer's)."""
        row = json.loads(self.rows("SELECT raw_metadata FROM photos WHERE path = ?", (path,))[0][0])
        fresh = photo_rows.read_whole([path])[0]["raw_metadata"]
        self.assertEqual({field: fresh.get(field) for field in KEYWORDS}, {field: row.get(field) for field in KEYWORDS},
                         "the row does not say what the file holds")

    def after_of(self, change, path):
        return json.loads(self.rows("SELECT fields_after FROM change_files WHERE change_id = ? AND path = ?",
                                    (change, path))[0][0])

    def tag(self, photo_paths):
        return tagging.change_tags(self.library, photo_paths, MANY, [], field_values.opened())

    def test_a_selection_is_saved_the_photo_with_no_place_keeps_none_and_undo_puts_back_each(self):
        bare = self.photo("bare.jpg")                           # out of order, no XPKeywords: left without one
        held = self.photo("held.jpg", xp=True)                  # out of order, holding one: written
        plain = self.photo("plain.jpg", out_of_order=False)     # in order, no XPKeywords: one made
        order = ifd0_tags(bare)
        self.assertNotEqual(sorted(order), order, "the fixture's IFD0 is in tag order")

        result = self.tag([bare, held, plain])

        self.assertEqual((3, []), (result.changed, result.errors), result.message())
        written = sorted(["Beach"] + MANY)
        for path in (bare, held, plain):
            self.assertEqual(written, keywords_of(path), path)
            self.assertEqual(written, sorted(field_of(path, "IPTC:Keywords")), path)
            self.assert_row_follows(path)
            self.assertEqual(written, self.indexed(path))
        self.assertIsNone(field_of(bare, XP), "an XPKeywords was made in an IFD0 out of order")
        self.assertEqual(order, ifd0_tags(bare), "the IFD0 table another program wrote was changed")
        self.assertEqual(written, sorted(field_of(held, XP).split(";")), "a held XPKeywords was not written")
        self.assertEqual(field_of(held, XP), field_of(plain, XP))
        change = result.details["change"]
        self.assertFalse(self.after_of(change, bare).get(XP), "the journal says the save wrote an XPKeywords")
        self.assertEqual([field_of(held, XP)], self.after_of(change, held)[XP])

        # The same save again writes nothing: each file holds what it would leave.
        stamps = [os.stat(path).st_mtime_ns for path in (bare, held, plain)]
        again = self.tag([bare, held, plain])
        self.assertEqual((0, []), (again.changed, again.errors), again.message())
        self.assertEqual(stamps, [os.stat(path).st_mtime_ns for path in (bare, held, plain)])

        undone = self.undo(change)

        self.assertEqual((3, []), (undone.changed, undone.errors))
        for path in (bare, held, plain):
            self.assertEqual(["Beach"], keywords_of(path), path)
            self.assertEqual(["Beach"], self.indexed(path))
        # The undo's keywords fit the XMP: its patch, which leaves the copies outside XMP as they were (DECISIONS
        # 2026-11-03), so the photo with no place holds no XPKeywords still and its IFD0 is as another program left it.
        self.assertIsNone(field_of(bare, XP))
        self.assertEqual(order, ifd0_tags(bare))

    def test_a_save_cut_off_after_its_file_is_settled_done_at_the_next_start(self):
        bare = self.photo("bare.jpg")

        with mock.patch.object(file_changes, "_reached", side_effect=crash_at("file written")):
            with self.assertRaises(Crash):
                self.tag([bare])
        change = self.last_change()
        self.assertEqual(["writing"], self.states(change))
        self.execute("UPDATE changes SET owner = ? WHERE id = ?", (GONE, change))
        start_again(self.library)

        self.assertEqual(("applied", ["done"]), (self.status(change), self.states(change)))
        self.assertEqual(sorted(["Beach"] + MANY), self.indexed(bare))
        self.assert_row_follows(bare)
        self.assertIsNone(field_of(bare, XP))
        self.assertEqual((1, []), (lambda undone: (undone.changed, undone.errors))(self.undo(change)))
        self.assertEqual(["Beach"], keywords_of(bare))


if __name__ == "__main__":
    unittest.main()
