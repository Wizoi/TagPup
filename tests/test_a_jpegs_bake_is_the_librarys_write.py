"""A JPEG's bake is written by the library alone (docs/plans/own-metadata-library.md, J3c): TagPup's namespace and
MWG's regions laid into the photo's XMP by segment_edits, patched in place where it fits, else the library's rewrite
beside the photo, checked and moved (in_place.rewrite_jpeg); ExifTool's write is never asked (field_values._write
decides the writer before a byte is written).

The scenarios a bake meets on a photo, each through the index's own writer (file_changes.write_fields, the bake's kind,
a plan of bake.values: BakeCase), each read back as the index reads a bake (J2's reader: baked_files.held, Fields.read_one
of the bake's fields) and through ExifTool, the oracle (regions_of):
- a bake of 0, 1 and 40 faces, the last past the XMP segment's 64 KB, split into an extended XMP;
- a re-bake over a bake that spans an extension (the extension holds the face vectors at other values: joined into the
  packet, edited whole and split anew), and the undo of each, which gives the photo its old bake back;
- a rewrite stopped part way through the new file beside the photo (its share gone; a process killed leaves the same),
  or a crash once it is whole there: the photo holds its old bytes, and a settle, once the scratch file is old, writes
  the bake;
- the two live layouts ExifTool's write kept as it found them, each laid from a live photo's headers (tests/corpus.py):
  a packet whose root is rdf:RDF with no x:xmpmeta (rdf_root, 225 / 0 / 0 / 0) given a bake of 1 and then of 40 faces,
  its root kept, split into an extension in x:xmpmeta; a phone's motion photo whose main packet has no wrapper beside an
  extension holding its maker note (no_wrapper_extended, 7 / 0 / 0 / 0) given a bake of 40, the extension joined in and
  split anew with no wrapper; each undone to the bake it held, the root or the missing wrapper as found;
- a bake the library's rewrite refuses (segment_edits.new_file's sentence, whatever the layout) is refused with it
  (field_values.BAKE_NOT_WRITTEN), the photo and its row as they were, no file left beside it, and no ExifTool
  started: a JPEG's bake is never handed to ExifTool's write.
Real ExifTool makes the photos (tests/corpus.py) and reads them as the oracle; a home of the test's own (FilesCase).
"""
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import exiftool_fields  # noqa: E402
import photo_rows  # noqa: E402
import test_a_file_holds_what_exiftool_kept as kept  # noqa: E402
from test_file_journal import EXIFTOOL, Crash, crash_at  # noqa: E402

from tagpup.core import fields  # noqa: E402
from tagpup.files import bake, containers, exiftool_session, field_values, in_place, segment_edits  # noqa: E402
from tagpup.services import file_changes  # noqa: E402
from tagpup.store import db  # noqa: E402

#: ExifTool's write arm, which a JPEG's bake never reaches.
NOT_EXIFTOOLS = AssertionError("ExifTool's write was asked for a JPEG's bake")


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


def main_packet_of(data):
    """The packet of the JPEG `data`'s XMP segment, after its head."""
    held = containers.read(io.BytesIO(data)).of_kind("xmp")[0]
    return data[held.offset + 4 + len(containers.XMP_HEAD):held.end]


def tag_of(found, name):
    """The value of the tag `name` in the oracle's read `found`, whatever group names it."""
    return next(value for key, value in found.items() if key.split(":")[-1] == name)


def extension_of(data):
    """The bytes of the extended XMP segments of the JPEG `data`, in order."""
    return [data[each.offset:each.end] for each in containers.read(io.BytesIO(data)).of_kind("xmp-extension")]


@unittest.skipIf(EXIFTOOL is None, "ExifTool not installed")
class AJpegsBakeIsTheLibrarysWrite(kept.BakeCase):

    def library_alone(self):
        return mock.patch.object(field_values, "_exiftool_written", side_effect=NOT_EXIFTOOLS)

    def baked(self, path, values):
        """The bake of `values` through the index's writer, ExifTool's write never asked: its result."""
        with self.library_alone():
            return self.bake([path], values)

    def assert_reads_back(self, path, values, faces):
        """The photo holds the bake of `values` (`faces` faces), as the index reads it and as the oracle does."""
        self.assert_baked(path, values, faces)
        held = exiftool_fields.opened(self, EXIFTOOL).read_one(path, list(values))
        self.assertTrue(fields.reads_same(held, values), "the bake read back other than written")
        if not faces:
            self.assertNotIn("XMP:RegionInfo", self.regions_of(path))

    def test_a_bake_of_none_one_and_forty_faces_reads_back_as_written_the_last_split_into_an_extension(self):
        for faces in (0, 1, 40):
            with self.subTest(faces=faces):
                a = self.make_read("faces_%d.jpg" % faces)
                before = bytes_of(a)
                values = self.values(faces)
                result = self.baked(a, values)
                self.assertEqual((1, [], ["done"]), (result.changed, result.errors, self.states(result.details["change"])))
                self.assert_reads_back(a, values, faces)
                self.assertEqual(faces == 40, bool(extension_of(bytes_of(a))), "an extension only past 64 KB")
                self.assertEqual(kept.picture_of(before), kept.picture_of(bytes_of(a)))
                self.assertFalse(os.path.exists(exiftool_session.scratch_of(a)))
                again = self.baked(a, values)
                self.assertEqual(0, again.changed, "the same bake written again changed the file")

    def test_a_rebake_over_an_extension_joins_it_and_each_undo_gives_the_old_bake_back(self):
        a = self.make_read("a.jpg")
        many, one = self.values(40), self.values(1, seed=2)
        first = self.baked(a, many).details["change"]
        spanning = bytes_of(a)
        self.assertTrue(extension_of(spanning))
        second = self.baked(a, one)
        self.assertEqual((1, []), (second.changed, second.errors))
        self.assert_reads_back(a, one, 1)
        self.assertEqual([], extension_of(bytes_of(a)), "the extension joined into the packet is left behind")
        with self.library_alone():
            undone = self.undo(second.details["change"])
        self.assertEqual((1, []), (undone.changed, undone.errors))
        self.assert_reads_back(a, many, 40)
        self.assertTrue(extension_of(bytes_of(a)), "the forty faces' bake fits no one segment")
        with self.library_alone():
            undone = self.undo(first)
        self.assertEqual((1, []), (undone.changed, undone.errors))
        self.assertEqual(bake.NOT_BAKED, self.bake_of(a).reason)
        self.assertEqual(({}, []), (self.regions_of(a), extension_of(bytes_of(a))))
        self.assertEqual((["Beach"], ["Beach"]), (kept.keywords_of(a), self.indexed(a)))

    def stopped(self, stop, raises):
        """A bake of 40 faces into a photo older than the write (as on a share) stopped by `stop` (a patch), raising
        Crash when `raises`; (the change's id, when the photo was last written), once the photo is found holding its
        old bytes and its row in the change `writing`."""
        a = self.a = self.make_read("a.jpg")
        long_ago = os.stat(a).st_mtime - 3 * 86400
        os.utime(a, (long_ago, long_ago))
        before = bytes_of(a)
        with stop, self.library_alone():
            if raises:
                with self.assertRaises(Crash):
                    self.bake([a], self.values(40))
            else:
                self.assertEqual(0, self.bake([a], self.values(40)).changed)
        change = self.last_change()
        self.assertEqual((before, ["writing"]), (bytes_of(a), self.states(change)),
                         "a write stopped before its move left the photo other than it was")
        return change, long_ago

    def settled(self, change, long_ago):
        """Settle once the scratch file is old: the bake written whole."""
        scratch = exiftool_session.scratch_of(self.a)
        self.assertTrue(os.path.exists(scratch), "the new file was not left beside the photo")
        os.utime(scratch, (long_ago + 60, long_ago + 60))
        with self.library_alone():
            self.assertEqual(1, self.settle())
        self.assertEqual(("applied", ["done"]), (self.status(change), self.states(change)))
        self.assert_reads_back(self.a, self.values(40), 40)
        self.assertFalse(os.path.exists(scratch))

    def test_a_rewrite_stopped_part_way_through_the_new_file_leaves_the_old_photo_and_a_settle_writes_the_bake(self):
        def half(source, out, _size):
            out.write(source.read(10))      # of the picture's few hundred bytes
            raise in_place.Away("the photo's folder did not answer in 30 s")
        change, long_ago = self.stopped(mock.patch.object(in_place.shutil, "copyfileobj", half), raises=False)
        self.settled(change, long_ago)

    def test_a_crash_once_the_new_file_is_whole_beside_the_photo_leaves_the_old_photo_and_a_settle_writes_it(self):
        change, long_ago = self.stopped(mock.patch.object(file_changes, "_reached",
                                                          side_effect=crash_at(file_changes.SCRATCH_WRITTEN)), raises=True)
        self.settled(change, long_ago)

    def laid(self, name, subject):
        """The corpus item `name`, in a folder of its own, its row as the indexer leaves it after reading `subject`."""
        folder = os.path.join(self.folder, name)
        a = corpus.of(name, folder, EXIFTOOL)
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, a, {"XMP:Subject": subject})
            conn.commit()
        finally:
            conn.close()
        return a

    def oracle_of(self, path, *tags):
        """ExifTool's read of `tags` of `path`, the oracle's, a binary value's bytes given (-b)."""
        with exiftool_session.ExifToolSession(executable=EXIFTOOL) as et:
            found = et.get_tags([path], tags=list(tags), params=["-struct", "-b"])[0]
        return {key: value for key, value in found.items() if key != "SourceFile"}

    def test_a_packet_whose_root_is_rdf_alone_is_baked_split_and_undone_its_root_kept(self):
        a = self.laid("rdf_root", ["Dune Départ", "Ellis Marlowe"])
        held = self.oracle_of(a, "XMP-tagpup:all", "XMP-dc:Subject", "XMP-GContainer:all")
        changes = []
        for faces in (1, 40):
            with self.subTest(faces=faces):
                values = self.values(faces, seed=faces)
                result = self.baked(a, values)
                self.assertEqual((1, []), (result.changed, result.errors))
                changes.append(result.details["change"])
                self.assert_reads_back(a, values, faces)
                packet = main_packet_of(bytes_of(a))
                self.assertEqual((True, False), (packet.startswith(b"<?xpacket"), b"xmpmeta" in packet),
                                 "the root was not kept as found")
                self.assertEqual(faces == 40, bool(extension_of(bytes_of(a))), "an extension only past 64 KB")
        self.assertEqual(tag_of(held, "Subject"), tag_of(self.oracle_of(a, "XMP-dc:Subject"), "Subject"))
        for change in reversed(changes):
            with self.library_alone():
                undone = self.undo(change)
            self.assertEqual((1, []), (undone.changed, undone.errors))
        self.assertEqual((held, {}, []), (self.oracle_of(a, "XMP-tagpup:all", "XMP-dc:Subject", "XMP-GContainer:all"),
                                          self.regions_of(a), extension_of(bytes_of(a))))
        self.assertNotIn(b"xmpmeta", main_packet_of(bytes_of(a)))

    def test_a_motion_photo_whose_main_packet_has_no_wrapper_beside_an_extension_is_rebaked_and_undone(self):
        a = self.laid("no_wrapper_extended", [])
        before = bytes_of(a)
        held = self.oracle_of(a, "XMP-tagpup:all", "XMP-GCamera:all", "XMP-GContainer:all")
        values = self.values(40)
        result = self.baked(a, values)
        self.assertEqual((1, []), (result.changed, result.errors))
        self.assert_reads_back(a, values, 40)
        packet = main_packet_of(bytes_of(a))
        self.assertEqual((False, True), (packet.startswith(b"<?xpacket"), packet.endswith(b"</x:xmpmeta>\n")),
                         "the main packet was given a wrapper or padding")
        self.assertTrue(extension_of(bytes_of(a)))
        self.assertEqual(tag_of(held, "HDRPlusMakerNote"),
                         tag_of(self.oracle_of(a, "XMP-GCamera:all"), "HDRPlusMakerNote"), "the maker note")
        self.assertEqual(kept.picture_of(before), kept.picture_of(bytes_of(a)))
        with self.library_alone():
            undone = self.undo(result.details["change"])
        self.assertEqual((1, []), (undone.changed, undone.errors))
        self.assertEqual((held, {}), (self.oracle_of(a, "XMP-tagpup:all", "XMP-GCamera:all", "XMP-GContainer:all"),
                                      self.regions_of(a)))
        self.assertFalse(main_packet_of(bytes_of(a)).startswith(b"<?xpacket"))

    def test_a_bake_the_librarys_rewrite_refuses_is_refused_with_its_sentence_and_exiftool_never_started(self):
        a = self.make_read("a.jpg")
        before, row = bytes_of(a), self.rows("SELECT * FROM photos WHERE path = ?", (a,))
        written = exiftool_fields.opened(self, EXIFTOOL)
        values = self.values(40)        # past the XMP segment: the rewrite's
        refused = containers.Refusal("Its layout is one TagPup does not rewrite.")
        with mock.patch.object(exiftool_session, "ExifToolSession", side_effect=AssertionError("ExifTool started")), \
                mock.patch.object(segment_edits, "new_file", return_value=refused):
            result = file_changes.write_fields(self.library, "bake", written, [a], list(values),
                                               lambda path, held: file_changes.Plan(after=values))
        self.assertEqual((0, [a]), (result.changed, [what for what, _why in result.errors]))
        said = str(result.errors[0][1])
        self.assertIn(field_values.BAKE_NOT_WRITTEN.split(":")[0], said)
        self.assertIn(refused.reason, said)
        self.assertEqual((before, row), (bytes_of(a), self.rows("SELECT * FROM photos WHERE path = ?", (a,))))
        self.assertFalse(os.path.exists(exiftool_session.scratch_of(a)), "a file was left beside the photo")


if __name__ == "__main__":
    unittest.main()
