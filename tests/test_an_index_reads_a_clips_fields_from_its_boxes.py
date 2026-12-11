"""A clip's fields read for the index, a refresh and a save from its boxes, never by ExifTool (scenario C11; C1 cuts 1b
and 2b of docs/plans/own-metadata-library.md: field_values._own_row, over in_place.header_held and clip_fields).

What the owner lives through: a folder of clips indexed, refreshed, and a clip saved, its fields read before and after
the save. Each read is the clip reader's alone (XMP, the QuickTime dates, title, location, lens and camera, the Windows
Tags), asked none of the copies a clip does not hold (fields.asked_of_a_clip: IPTC's, EXIF's XPKeywords), and no
ExifTool is started:
* Each class of the libraries' clips (tests/fixtures/clip_layouts.json, 12, built back by tests/clip_layouts.py) indexed and read
  for a save: the index's record holds, key for key, what ExifTool's read held (the read before C1 cut 1b, asked of
  the real ExifTool here); a save's read the same values, its QuickTime header dates every box's, and the copies a
  clip does not hold none; neither starts ExifTool.
* An older format (.wmv, .mpg, .avi, .mod; 0 live) indexed beside a clip: it alone is a lasting failure saying TagPup
  reads no metadata from it (convert it first), no ExifTool started; the clip beside it is read.
* A share that stops answering mid-index: the clip it stopped at and every clip after it are left unread, unstamped,
  after one wait; the clip before it is read.
* Two clips, one holding what the reader does not read whole (two XMP boxes, 0 live): it alone is a lasting failure
  saying why, its row kept; the clip beside it is read. So too a clip whose XMP is in RDF's old form (`about=''`, no
  namespace; 0 live): its read refuses it with a sentence, never aborting the read of the clips beside it.
Elsewhere, through the same read: a clip torn mid-patch is settled by its bytes before it is read
(test_a_clip_patch_cut_short); a clip saved through the journal reads back what was written, sending ExifTool no
command (test_a_photos_fields_read_and_written, S2's clip items), and a save from the photo panel starts none
(test_a_clip_tagged_through_the_journal); a header whose time is past every date makes its clip unreadable, the clip
beside it read (test_a_clip_dated_through_the_journal); an older format converted starts none and carries nothing
(test_a_clip_converted).
Fictional throughout; the real ExifTool under the tests' replay.
"""
import os
import sys
import unittest
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import clip_layouts  # noqa: E402
import test_file_journal  # noqa: E402
from test_a_clips_fields_read_from_its_boxes import TITLE, clip, exiftool_read, packet, titled  # noqa: E402

from tagpup.core import fields, paths  # noqa: E402
from tagpup.files import clip_fields, containers, field_values, in_place, metadata, xmp_packet  # noqa: E402
from tests import oracle  # noqa: E402
from tagpup.services import tagging  # noqa: E402

EXIFTOOL = test_file_journal.EXIFTOOL
#: What a save of a clip reads before and after it: the fields of its every write (the copies a clip does not hold
#: among them, IPTC's and EXIF's XPKeywords), what a save reads besides, its header dates, its Windows Tags.
SAVED = list(dict.fromkeys(list(fields.CLIP_FIELDS) + list(tagging.SAVE_READ) + list(fields.CLIP_HEADER_DATES)
                           + [fields.CLIP_CATEGORY]))
#: Of SAVED, the copies a clip does not hold: answered [] by the clip reader, never asked of it or of ExifTool.
NOT_HELD = [field for field in SAVED if field not in fields.asked_of_a_clip(SAVED)]
SCANNED = {fields.read_key(field) for field in fields.METADATA_FIELDS}
#: The first bytes of each older format (0 live): an ASF header object's id (.wmv), an MPEG program stream's pack
#: header (.mpg, .mod), a RIFF AVI (.avi). None of them a MOV's, an MP4's or an M4V's.
OLD_FORMATS = {"quay.wmv": bytes.fromhex("3026B2758E66CF11A6D900AA0062CE6C"), "slipway.mpg": bytes.fromhex("000001BA44"),
               "breakwater.avi": b"RIFF\x00\x01\x00\x00AVI LIST", "camcorder.mod": bytes.fromhex("000001BA44")}


class AnIndexReadsAClipsFieldsFromItsBoxes(test_file_journal.FilesCase):

    def laid(self, name, content):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as handle:
            handle.write(content)
        return path

    def commands_of(self, work):
        """(what `work()` answered, the commands ExifTool was sent while it ran; a start's own -ver is none)."""
        sent, real = [], oracle.ExifToolSession.execute

        def execute(session, *params, **kwargs):
            if not session._starting:
                sent.append(params)
            return real(session, *params, **kwargs)
        with mock.patch.object(oracle.ExifToolSession, "execute", execute):
            return work(), sent

    def unstarted(self, work):
        """What `work()` answered, every start of an ExifTool failing the test (oracle.no_exiftool)."""
        with oracle.no_exiftool():
            return work()

    def test_each_class_indexed_and_read_for_a_save_holds_what_exiftool_read(self):
        made = {self.laid(file, content): name for file, content, name in clip_layouts.clips()}
        clips = list(made)
        theirs = exiftool_read(clips, list(fields.METADATA_FIELDS) + SAVED)
        reader = field_values.opened()
        records = self.unstarted(lambda: reader.whole(clips, bakes=True))
        saved, sent = self.commands_of(lambda: self.unstarted(lambda: reader.read(clips, SAVED)))
        self.assertEqual([], sent, "a save's read of a clip is the library's alone")
        self.assertEqual({"IPTC:Keywords", "IPTC:ObjectName", "EXIF:XPKeywords"}, set(NOT_HELD))
        self.assertEqual(12, len(made))
        # What the classes hold, so every reader of the clip reader's is reached (the census's).
        answered = {made[path]: set(record["raw_metadata"]) for path, record in zip(clips, records)}
        for name, keys in answered.items():
            self.assertTrue({"QuickTime:CreateDate", "QuickTime:Title", "XMP:Subject"} <= keys, name)
        self.assertIn("QuickTime:CreationDate", answered["qt, Apple keys, moov last"])
        for name in ("mp4, Android keys, moov first", "mp4, Android keys, moov last"):
            self.assertIn("Composite:GPSLatitude", answered[name])
        self.assertEqual(3, sum(bool(held[fields.CLIP_CATEGORY]) for held in saved.values()), "Windows Tags")
        for path, record in zip(clips, records):
            row, held = theirs[paths.key(path)], saved[paths.key(path)]
            with self.subTest(made[path]):
                self.assertNotIn("read_error", record)
                self.assertEqual({key: value for key, value in row.items() if key in SCANNED},
                                 {key: value for key, value in record["raw_metadata"].items() if key in SCANNED},
                                 "the index records what ExifTool's read held")
                for field in SAVED:
                    said = fields.field_values(row.get(fields.read_key(field)))
                    if field in NOT_HELD:
                        self.assertEqual(([], []), (said, held[field]), field)
                    if field in fields.CLIP_HEADER_DATES:
                        # ExifTool answers one box of each kind; the library, every box (#3004).
                        self.assertTrue(held[field] and set(said) <= set(held[field]), (field, held[field]))
                    else:
                        self.assertEqual(said, held[field], field)

    def test_a_share_that_stops_answering_mid_index_leaves_that_clip_and_every_later_one_unread_after_one_wait(self):
        clips = [self.laid(name, clip(titled(TITLE))) for name in ("dock.mp4", "pier.mp4", "quay.mov")]
        real, calls = in_place.header_held, []

        def held(path):
            calls.append(path)
            if len(calls) > 1:
                raise in_place.Away("the photo's folder did not answer in 30 s")
            return real(path)
        with mock.patch.object(in_place, "header_held", held):
            records = self.unstarted(lambda: field_values.opened().whole(clips))
        self.assertEqual(2, len(calls), "one read waits one deadline: the clips after it are not opened")
        first, *rest = records
        self.assertEqual(TITLE, first["raw_metadata"]["QuickTime:Title"])
        self.assertEqual([(metadata.NOT_ANSWERED, None)] * 2, [(one.get("unread"), one["mtime"]) for one in rest])

    def test_two_clips_one_the_reader_cannot_read_whole_it_alone_fails_saying_why_and_the_other_is_read(self):
        xmp = containers.XMP_UUID + packet()
        two = self.laid("two xmp.mp4", clip(titled(TITLE)) + (8 + len(xmp)).to_bytes(4, "big") + b"uuid" + xmp)
        good = self.laid("jetty.mp4", clip(titled(TITLE)))
        bad, read = field_values.opened().whole([two, good])
        self.assertEqual(clip_fields.NO_PACKET, bad.get("read_error"))
        self.assertNotIn("unread", bad, "a lasting failure, stamped: not read again every run")
        self.assertEqual(TITLE, read["raw_metadata"]["QuickTime:Title"])

    def test_a_clip_whose_xmp_is_in_rdfs_old_form_alone_fails_saying_why_and_the_clips_beside_it_are_read(self):
        old = containers.XMP_UUID + packet().replace(b"rdf:about=", b"about=")
        before = self.laid("dock.mp4", clip(titled(TITLE)))
        aged = self.laid("old xmp.mp4", clip(titled(TITLE), xmp=False) + (8 + len(old)).to_bytes(4, "big") + b"uuid" + old)
        after = self.laid("quay.mov", clip(titled(TITLE)))
        first, bad, last = field_values.opened().whole([before, aged, after])
        self.assertIn(xmp_packet.NO_NAMESPACE % "about", bad.get("read_error"))
        self.assertNotIn("unread", bad, "a lasting failure, stamped: not read again every run")
        for record in (first, last):
            self.assertEqual(TITLE, record["raw_metadata"]["QuickTime:Title"])

    def test_a_heic_named_jpg_beside_a_clip_and_a_jpeg_alone_fails_saying_so_in_an_index_and_a_rotate_batch(self):
        # Its first bytes tell it a clip (an ftyp box first), its name tells it a photo: no clip's, no photo's to read.
        def box(kind, payload=b""):
            return (8 + len(payload)).to_bytes(4, "big") + kind + payload
        heic = (box(b"ftyp", b"heic" + bytes(4) + b"mif1heic")
                + box(b"meta", bytes(4) + box(b"hdlr", bytes(8) + b"pict" + bytes(13))) + box(b"mdat", bytes(64)))
        bad = self.laid("harbour.jpg", heic)
        good = self.laid("jetty.mp4", clip(titled(TITLE)))
        jpeg = os.path.join(self.folder, "quay.jpg")
        Image.new("RGB", (16, 16), (90, 110, 130)).save(jpeg, "JPEG")
        refused, read, plain = self.unstarted(lambda: field_values.opened().whole([bad, good, jpeg]))
        self.assertEqual(field_values.NOT_A_CLIP_NAMED, refused.get("read_error"))
        self.assertNotIn("unread", refused, "a lasting failure, stamped: not read again every run")
        self.assertEqual(TITLE, read["raw_metadata"]["QuickTime:Title"])
        self.assertNotIn("read_error", plain)
        found = self.unstarted(lambda: field_values.opened().read([bad, jpeg], [fields.ORIENTATION]))
        self.assertIsInstance(found[paths.key(bad)], field_values.Unreadable)
        self.assertEqual(field_values.NOT_A_CLIP_NAMED, str(found[paths.key(bad)]))
        self.assertEqual({fields.ORIENTATION: []}, {k: v for k, v in found[paths.key(jpeg)].items()})

    def test_an_older_format_alone_fails_saying_convert_it_no_exiftool_started_and_the_clip_beside_it_is_read(self):
        old = [self.laid(name, start + bytes(256)) for name, start in OLD_FORMATS.items()]
        good = self.laid("jetty.mp4", clip(titled(TITLE)))
        *refused, read = self.unstarted(lambda: field_values.opened().whole(old + [good]))
        for name, record in zip(OLD_FORMATS, refused):
            with self.subTest(name):
                self.assertEqual(field_values.NOT_READ_OLD_FORMAT, record.get("read_error"))
                self.assertNotIn("unread", record, "a lasting failure, stamped: not read again every run")
        self.assertEqual(TITLE, read["raw_metadata"]["QuickTime:Title"])


if __name__ == "__main__":
    unittest.main()
