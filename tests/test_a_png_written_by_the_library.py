"""A PNG's fields written by the library, never ExifTool (scenario F12; docs/plans/own-metadata-library.md, P1 cut 2a):
what the owner lives through saving one. The PNGs are the conformance corpus's captured live layout (tests/corpus.py,
PNG_AND_TIFF["png_exif_iptc"]: IHDR sBIT iCCP, its XMP in an iTXt closing end='r', ImageMagick's IPTC profile in a zTXt,
an eXIf holding no Exif IFD, then a run of IDATs), its picture a real one cut into 64-byte IDATs as the live ones are,
so the daily review can decode it. Each write goes through the journal (file_changes.write_fields) with
oracle.ExifToolSession patched to raise, so a start fails the test; the results are read back by real ExifTool, the oracle,
outside that window.

* Tagged, titled, captioned and dated in one save, then its Date Taken shifted: written, and its eXIf, which held no
  Exif IFD, given one (the Date Taken lies there); every other chunk and the IDAT run byte for byte as they were, the
  field chunks where they stood; the row follows the file. A caption cleared leaves no copy of it.
* Its XMP packet, closing end='r' as ExifTool laid it, edited keeping its letter.
* Two saves of one PNG at once (two tabs): one after the other under the file's lock, both done, the file whole.
* The process killed after the new file is moved over the photo, before its row: the next settle marks it done, the
  row follows the file, the file not written again.
* A chunk whose CRC fails: the save refused with the read's sentence (containers.PNG_CRC), the file and its row as
  they were.
* A turn of a PNG holding no eXIf (2 of the 26 live PNGs): refused with its sentence (field_values.WRITE_REFUSED of
  segment_edits.PNG_TURN_REFUSED), nothing written; one holding an eXIf is turned.
* A PNG whose XMP iTXt, or whose eXIf, lies after its IDAT run (libpng's png_write_end lays text there; 0 of the 26
  live PNGs): a keyword save, a Date Taken save refused with its sentence (segment_edits.PNG_AFTER_PICTURE), the file
  and its row as they were, no change kept, nothing beside it. Before, the rewrite's splice reached past the bytes it
  read and the save failed on an internal error.
* A write whose new file differs after its last IDAT (its IEND's CRC flipped before the move): the picture check, which
  reads a PNG's picture from its first IDAT to its end as a JPEG's from its first scan, discards it, the photo as it was.
* A photo whose read fails part-way in the picture check window (a share erring; a PNG, a JPEG, a TIFF): the save
  refused with field_values.UNREAD ("could not be read ... try again"), not NO_PICTURE ("holds no picture"), the file
  and its row as they were, nothing beside it. A TIFF the same; one read whole is written with its strips checked,
  each where it lay, and its row follows the file (the TIFF's own scenarios: tests/test_a_tiff_written_by_the_library.py).
* The daily picture review (picture_scrub) of written PNGs: each held to the CRC of the picture its write's check read,
  its first IDAT to its end, so a whole one is not reported damaged, and one whose IDAT, or whose IEND, changed since
  is. Before, a PNG's picture ended at its last IDAT, and a byte after it was copied by the rewrite and checked by
  neither.

Fails on the code before P1 cut 2a (4add2515): every PNG write was ExifTool's, so each started it (refused here as
one that cannot start), and the picture review read no PNG's picture CRC. Fictional names only.
"""
import io
import json
import os
import random
import struct
import sys
import threading
import unittest
import zlib
from unittest import mock

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import page_writes  # noqa: E402
import photo_rows  # noqa: E402
from test_a_jpeg_written_with_no_exiftool import no_exiftool  # noqa: E402
from test_file_journal import Crash, FilesCase, crash_at, keywords_of  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import containers, field_values, in_place, segment_edits  # noqa: E402
from tests import oracle  # noqa: E402
from tagpup.services import file_changes, photos as photo_actions, picture_scrub, tagging  # noqa: E402
from tagpup.store import db, write_audit  # noqa: E402

PNG_HEAD = containers.SIGNATURES["png"]
#: The chunks a write of fields may replace: the XMP's iTXt, the IPTC's zTXt, the eXIf.
FIELD_CHUNKS = ("iTXt", "zTXt", "eXIf")
#: The tag of IFD0's pointer to the Exif IFD.
EXIF_IFD = 0x8769
TITLE, CAPTION = "Dune at dusk", "Wind over the ridge"
CAPTION_FIELDS = ("XMP:Description", "IPTC:Caption-Abstract", "EXIF:ImageDescription", "EXIF:XPComment")


def chunks_of(data):
    """[(type, data, whether its CRC holds)] of the PNG `data`, walked by their lengths: the test's own walk."""
    found, at = [], len(PNG_HEAD)
    while at + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        crc = data[at + 8 + length:at + 12 + length]
        found.append((kind.decode("ascii"), body, zlib.crc32(kind + body).to_bytes(4, "big") == crc))
        at += 12 + length
    return found


def png_from(chunks):
    """The PNG of [(type, data)], each chunk given its CRC."""
    return PNG_HEAD + b"".join(len(body).to_bytes(4, "big") + kind.encode("ascii") + body
                               + zlib.crc32(kind.encode("ascii") + body).to_bytes(4, "big") for kind, body in chunks)


def a_png(seed=1, exif=True):
    """The captured live layout (png_exif_iptc) holding a real picture of noise (`seed`): its IHDR and its IDAT data
    a PIL PNG's, the data cut into 64-byte IDATs as the live file's are; without its eXIf when `exif` is False."""
    made = io.BytesIO()
    size = (48, 32)
    Image.frombytes("RGBA", size, random.Random(seed).randbytes(size[0] * size[1] * 4)).save(made, "PNG")
    real = chunks_of(made.getvalue())
    picture = b"".join(body for kind, body, _whole in real if kind == "IDAT")
    laid = []
    for kind, body, _whole in chunks_of(corpus.png_of(corpus.PNG_AND_TIFF["png_exif_iptc"])):
        if kind == "IHDR":
            laid.append(("IHDR", real[0][1]))
        elif kind == "IDAT":
            if picture:
                laid += [("IDAT", picture[at:at + 64]) for at in range(0, len(picture), 64)]
                picture = b""
        elif kind != "eXIf" or exif:
            laid.append((kind, body))
    return png_from(laid)


def after_the_picture(kind):
    """a_png with its `kind` chunk moved after its IDAT run, before IEND, where libpng's png_write_end lays text."""
    laid = [(each, body) for each, body, _whole in chunks_of(a_png())]
    moved, kept = [c for c in laid if c[0] == kind], [c for c in laid if c[0] != kind]
    return png_from(kept[:-1] + moved + kept[-1:])


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


def unchanged_chunks(data):
    """[(type, data)] of every chunk but the field chunks a write may replace: the picture and the rest."""
    return [(kind, body) for kind, body, _whole in chunks_of(data) if kind not in FIELD_CHUNKS]


def ifd0_tags(data):
    """The tags of IFD0 of the eXIf of the PNG `data`."""
    (body,) = [body for kind, body, _whole in chunks_of(data) if kind == "eXIf"]
    order = "<" if body[:2] == b"II" else ">"
    first = struct.unpack(order + "I", body[4:8])[0]
    count = struct.unpack(order + "H", body[first:first + 2])[0]
    return {struct.unpack(order + "H", body[at:at + 2])[0] for at in range(first + 2, first + 2 + 12 * count, 12)}


def picture_span(data):
    """(the offset of the first IDAT chunk, the end of the file) of the PNG `data`, by the test's own walk."""
    at = len(PNG_HEAD)
    while struct.unpack(">I4s", data[at:at + 8])[1] != b"IDAT":
        at += 12 + struct.unpack(">I", data[at:at + 4])[0]
    return at, len(data)


def flipped(path, at):
    """Flip a bit of the byte at `at` (negative: from the end) of the file at `path`, its time put back."""
    seen = os.stat(path)
    data = bytearray(bytes_of(path))
    data[at] ^= 0x01
    with open(path, "wb") as handle:
        handle.write(data)
    os.utime(path, ns=(seen.st_atime_ns, seen.st_mtime_ns))


def read_by_exiftool(path, names):
    """ExifTool's read of `names` of `path`: the oracle, outside the window where no ExifTool may start."""
    with oracle.session() as et:
        found = et.get_tags([path], tags=list(names))[0]
    return {name: found.get(name) for name in names}


class APngWrittenByTheLibrary(FilesCase):
    def setUp(self):
        super().setUp()
        self.warned = {}

    def fields(self):
        return field_values.opened()

    def laid(self, name, data=None):
        """A PNG (a_png, or `data`) in the folder, and its row as the indexer leaves it after reading its keywords
        (ExifTool's read of them, the oracle's)."""
        path = os.path.join(self.folder, name)
        with open(path, "wb") as handle:
            handle.write(a_png() if data is None else data)
        tags = keywords_of(path)
        db.write_with_connection(self.library.path, lambda conn: photo_rows.add_read(
            conn, path, {"XMP:Subject": tags, "IPTC:Keywords": tags}))
        # The captured iCCP's profile is zeros (its bytes not kept): ExifTool's one warning of the file before any write.
        self.warned[path] = read_by_exiftool(path, ["ExifTool:Warning"])["ExifTool:Warning"]
        return path

    def base(self, path):
        """The base the page reads of the photo on opening its folder, with the caption it read (a caption's save)."""
        found = page_writes.record(self.library, path)
        return {**page_writes.base_of(found), "caption": found.get("caption") or ""}

    def row_of(self, path):
        return self.rows("SELECT mtime, size, tags, taken FROM photos WHERE path = ?", (paths.stored(path),))

    def assert_row_follows_the_file(self, path):
        stat = os.stat(path)
        ((mtime, size, tags, _taken),) = self.row_of(path)
        self.assertEqual((stat.st_mtime, stat.st_size, sorted(keywords_of(path))),
                         (mtime, size, sorted(json.loads(tags))), "the row does not follow the file")

    def assert_whole(self, path):
        """Every chunk's CRC holding, one of each field chunk, IEND last, and ExifTool reading it with no warning but
        the one it gave before the write."""
        found = chunks_of(bytes_of(path))
        self.assertEqual([], [kind for kind, _body, whole in found if not whole], "a chunk whose CRC fails")
        self.assertEqual(([1, 1, 1], "IEND"), ([[kind for kind, _b, _w in found].count(each) for each in FIELD_CHUNKS],
                                               found[-1][0]))
        self.assertEqual(self.warned[path], read_by_exiftool(path, ["ExifTool:Warning"])["ExifTool:Warning"])

    def save(self, path, tags, date=None, caption=None, title=TITLE):
        return tagging.save_photo(self.library, path, title, tags, date, self.fields(), "",
                                  base=self.base(path), caption=caption)

    def test_a_png_tagged_titled_captioned_and_dated_then_shifted_is_written_by_the_library(self):
        a = self.laid("Dune.png")
        before, held = bytes_of(a), keywords_of(a)
        self.assertNotIn(EXIF_IFD, ifd0_tags(before), "the live layout's eXIf holds no Exif IFD")
        base, starts = self.base(a), []
        with no_exiftool(starts):
            saved = tagging.save_photo(self.library, a, TITLE, held + ["Places/Dune"], "2019-06-15T10:30:00",
                                       self.fields(), "", base=base, caption=CAPTION)
            shifted = photo_actions.shift_date_taken(self.library, [a], 30, self.fields())
        self.assertEqual([(True, 1)] * 2, [(each.ok, each.changed) for each in (saved, shifted)],
                         [each.message() for each in (saved, shifted)])
        self.assertEqual([], starts, "ExifTool was started for a PNG's write")
        after = bytes_of(a)
        read = read_by_exiftool(a, ["XMP:Title", "XMP:Description", "IPTC:Caption-Abstract", "EXIF:DateTimeOriginal"])
        self.assertEqual((sorted(held + ["Places/Dune"]), TITLE, CAPTION, CAPTION, "2019:06:15 11:00:00"),
                         (keywords_of(a), read["XMP:Title"], read["XMP:Description"], read["IPTC:Caption-Abstract"],
                          str(read["EXIF:DateTimeOriginal"])))
        self.assertIn(EXIF_IFD, ifd0_tags(after), "the Date Taken's Exif IFD was not made in the eXIf")
        self.assertEqual(unchanged_chunks(before), unchanged_chunks(after),
                         "a chunk not holding fields, or the picture, changed")
        self.assertEqual([kind for kind, _b, _w in chunks_of(before)], [kind for kind, _b, _w in chunks_of(after)],
                         "a field chunk moved")
        self.assert_whole(a)
        self.assert_row_follows_the_file(a)
        self.assertEqual("2019:06:15 11:00:00", self.row_of(a)[0][3][:19].replace("-", ":").replace("T", " "))

        held = keywords_of(a)
        with no_exiftool(starts):
            cleared = self.save(a, held, caption="")
        self.assertEqual((True, 1, []), (cleared.ok, cleared.changed, starts), cleared.message())
        self.assertEqual({name: None for name in CAPTION_FIELDS}, read_by_exiftool(a, CAPTION_FIELDS), "a copy of the caption left")
        self.assertEqual(TITLE, read_by_exiftool(a, ["XMP:Title"])["XMP:Title"])
        self.assert_whole(a)
        self.assert_row_follows_the_file(a)

    def test_its_xmp_packet_closing_end_r_is_edited_keeping_its_letter(self):
        a = self.laid("Ridge.png")
        packet = [body for kind, body, _whole in chunks_of(bytes_of(a)) if kind == "iTXt"][0]
        self.assertTrue(packet.endswith(b"<?xpacket end='r'?>"), "the live layout's packet closes end='r'")
        with no_exiftool():
            added = tagging.change_tags(self.library, [a], ["Places/Ridge"], [], self.fields())
        self.assertEqual((1, []), (added.changed, added.errors), added.message())
        packet = [body for kind, body, _whole in chunks_of(bytes_of(a)) if kind == "iTXt"][0]
        self.assertTrue(packet.endswith(b"<?xpacket end='r'?>"), packet[-40:])
        self.assertIn("Places/Ridge", keywords_of(a))
        self.assert_whole(a)

    def test_two_saves_of_one_png_at_once_are_one_after_the_other_and_leave_it_whole(self):
        a = self.laid("Cove.png")
        held, base = keywords_of(a), page_writes.base(self.library, a)   # both tabs opened the folder before either saved
        # Each tab changes the date alone: a title one saved is a change the other's base did not read (refused as stale).
        dates = ("2019-06-15T10:30:00", "2021-02-03T04:05:06")
        results, start = {}, threading.Barrier(2)

        def save(date):
            start.wait(10)
            results[date] = tagging.save_photo(self.library, a, "", held, date, self.fields(), "", base=base)
        with no_exiftool():
            saves = [threading.Thread(target=save, args=(date,)) for date in dates]
            for one in saves:
                one.start()
            for one in saves:
                one.join(120)
        self.assertEqual([(True, 1)] * 2, [(results[date].ok, results[date].changed) for date in dates],
                         [results[date].message() for date in results])
        states = self.rows("SELECT state FROM change_files ORDER BY id")
        self.assertEqual([("done",), ("done",)], states)
        taken = str(read_by_exiftool(a, ["EXIF:DateTimeOriginal"])["EXIF:DateTimeOriginal"])
        self.assertIn(taken, [date.replace("-", ":").replace("T", " ") for date in dates])
        self.assert_whole(a)
        self.assert_row_follows_the_file(a)

    def test_a_save_killed_after_its_file_is_moved_is_settled_done_and_the_row_follows_the_file(self):
        a = self.laid("Spit.png")
        held = keywords_of(a)
        with no_exiftool(), mock.patch.object(file_changes, "_reached", side_effect=crash_at("file written")):
            with self.assertRaises(Crash):
                tagging.change_tags(self.library, [a], ["Places/Spit"], [], self.fields())
        change = self.last_change()
        self.assertEqual(["writing"], self.states(change))
        self.assertIn("Places/Spit", keywords_of(a), "the new file was not moved over the photo")
        self.assertNotIn("Places/Spit", self.indexed(a), "the row was recorded before the kill")
        written = os.stat(a).st_mtime_ns
        with no_exiftool():
            self.assertEqual(1, file_changes.settle(self.library, self.fields()))
        self.assertEqual(["done"], self.states(change))
        self.assertEqual(sorted(held + ["Places/Spit"]), self.indexed(a))
        self.assertEqual(written, os.stat(a).st_mtime_ns, "a file holding what it was to hold was written again")
        self.assert_row_follows_the_file(a)

    def test_a_chunk_whose_crc_fails_is_refused_with_its_sentence_and_the_file_and_row_kept(self):
        data = bytearray(a_png())
        at = data.index(b"iTXt") + 60          # inside the packet's id: still XML, but not the bytes its CRC was made of
        data[at] ^= 0x01
        a = self.laid("Shoal.png", bytes(data))
        before, row, starts = bytes_of(a), self.row_of(a), []
        with no_exiftool(starts):
            added = tagging.change_tags(self.library, [a], ["Places/Shoal"], [], self.fields(),
                                        stop_at_first_error=False)
        self.assertEqual((0, 1), (added.changed, len(added.errors)), added.message())
        self.assertIn(containers.PNG_CRC % "iTXt", added.message())
        self.assertEqual(([], before, row), (starts, bytes_of(a), self.row_of(a)), "the file or its row changed")
        self.assertFalse(os.path.exists(in_place.scratch_of(a)), "a file was left beside the photo")

    def test_a_turn_of_a_png_holding_no_exif_is_refused_and_one_holding_it_is_turned(self):
        bare, held = self.laid("Reef.png", a_png(exif=False)), self.laid("Bar.png")
        before, row, starts = bytes_of(bare), self.row_of(bare), []
        with no_exiftool(starts):
            refused = photo_actions.rotate(self.library, bare, "right", self.fields())
            turned = photo_actions.rotate(self.library, held, "right", self.fields())
        self.assertEqual(0, refused.changed, refused.message())
        self.assertIn(field_values.WRITE_REFUSED % segment_edits.PNG_TURN_REFUSED, refused.message())
        self.assertEqual((before, row), (bytes_of(bare), self.row_of(bare)), "the PNG or its row changed")
        self.assertEqual([], self.rows("SELECT id FROM change_files WHERE path = ?", (paths.stored(bare),)),
                         "a change that wrote nothing was kept")
        self.assertEqual((True, 1, []), (turned.ok, turned.changed, starts), turned.message())
        self.assertEqual(6, read_by_exiftool(held, ["EXIF:Orientation"])["EXIF:Orientation"])
        self.assert_whole(held)

    def test_a_field_chunk_after_its_picture_is_refused_with_its_sentence_and_the_file_and_row_kept(self):
        xmp_after = self.laid("Lagoon.png", after_the_picture("iTXt"))
        exif_after = self.laid("Tombolo.png", after_the_picture("eXIf"))
        held = keywords_of(exif_after)
        before = {path: (bytes_of(path), self.row_of(path)) for path in (xmp_after, exif_after)}
        base, starts = self.base(exif_after), []
        with no_exiftool(starts):
            tagged = tagging.change_tags(self.library, [xmp_after], ["Places/Lagoon"], [], self.fields(),
                                         stop_at_first_error=False)
            dated = tagging.save_photo(self.library, exif_after, "", held, "2019-06-15T10:30:00", self.fields(), "",
                                       base=base)
        for result, kind in ((tagged, "iTXt"), (dated, "eXIf")):
            self.assertEqual(0, result.changed, result.message())
            self.assertIn(field_values.WRITE_REFUSED % (segment_edits.PNG_AFTER_PICTURE % kind), result.message())
        self.assertEqual([], starts, "ExifTool was started for a PNG's write")
        for path in (xmp_after, exif_after):
            self.assertEqual(before[path], (bytes_of(path), self.row_of(path)), "the PNG or its row changed")
            self.assertFalse(os.path.exists(in_place.scratch_of(path)), "a file was left beside the photo")
        self.assertEqual([], self.rows("SELECT id FROM change_files"), "a change that wrote nothing was kept")

    def test_a_write_whose_new_file_differs_after_its_last_idat_is_not_moved_over_the_png(self):
        a = self.laid("Skerry.png")
        before, row = bytes_of(a), self.row_of(a)
        landed = field_values._landed

        def iend_flipped(photo_path, scratch, *rest):
            flipped(scratch, -1)                # the last byte of IEND's CRC, in the new file before its check
            return landed(photo_path, scratch, *rest)
        with no_exiftool(), mock.patch.object(field_values, "_landed", iend_flipped):
            added = tagging.change_tags(self.library, [a], ["Places/Skerry"], [], self.fields(),
                                        stop_at_first_error=False)
        self.assertEqual((0, 1), (added.changed, len(added.errors)), added.message())
        self.assertEqual((before, row), (bytes_of(a), self.row_of(a)), "the PNG or its row changed")
        self.assertFalse(os.path.exists(in_place.scratch_of(a)), "a file was left beside the photo")

    def test_the_daily_review_holds_a_written_png_to_its_pictures_crc_to_its_end(self):
        a, b, c = self.laid("Inlet.png"), self.laid("Strand.png"), self.laid("Machair.png")
        with no_exiftool():
            added = tagging.change_tags(self.library, [a, b, c], ["Places/Inlet"], [], self.fields())
        self.assertEqual((3, []), (added.changed, added.errors), added.message())
        owed = {each.write.path: each.write for each in write_audit.owed(self.library)}
        for path in (a, b, c):
            data = bytes_of(path)
            start, end = picture_span(data)
            self.assertEqual(zlib.crc32(data[start:end]), owed[paths.stored(path)].picture_crc,
                             "the write's picture check did not read its first IDAT to its end")
        start, end = picture_span(bytes_of(b))
        flipped(b, (start + end) // 2)          # a byte of the IDAT run flipped after the write
        flipped(c, -1)                          # the last byte of IEND's CRC
        found = picture_scrub.review(self.library)
        self.assertEqual((3, 3, 1, 2), tuple(found.details[name] for name in ("owed", "reviewed", "ok", "damaged")))
        self.assertEqual([write_audit.OK, write_audit.DAMAGED, write_audit.DAMAGED],
                         [write_audit.last_review(self.library, path).result for path in (a, b, c)])

    def plain(self, name, kind):
        """A PIL JPEG or TIFF in the folder, with its row as the indexer leaves it."""
        path = os.path.join(self.folder, name)
        Image.frombytes("RGB", (48, 32), random.Random(3).randbytes(48 * 32 * 3)).save(path, kind)
        tags = keywords_of(path)
        db.write_with_connection(self.library.path, lambda conn: photo_rows.add_read(
            conn, path, {"XMP:Subject": tags, "IPTC:Keywords": tags}))
        return path

    def saved_while_a_read_of_the_photo_fails(self, path, tag):
        """change_tags of `path` while the picture check's read of the photo (not of its new file) fails after its first
        read, as a share erring part-way does."""
        checked, read = field_values._same_picture, containers.read

        class Erring:
            def __init__(self, handle):
                self.handle, self.reads = handle, 0

            def seek(self, *where):
                return self.handle.seek(*where)

            def read(self, *count):
                self.reads += 1
                if self.reads > 1:
                    raise OSError(59, "The specified network name is no longer available")
                return self.handle.read(*count)

        def failing(photo_path, scratch, *rest):
            def reading(handle, *more, **kept):
                return read(Erring(handle) if handle.name == photo_path else handle, *more, **kept)
            with mock.patch.object(containers, "read", reading):
                return checked(photo_path, scratch, *rest)
        with mock.patch.object(field_values, "_same_picture", failing):
            return tagging.change_tags(self.library, [path], [tag], [], self.fields(), stop_at_first_error=False)

    def test_a_read_that_fails_in_the_picture_check_is_refused_as_unread_not_as_holding_no_picture(self):
        for path in (self.laid("Cairn.png"), self.plain("Cairn.jpg", "JPEG")):
            before, row = bytes_of(path), self.row_of(path)
            with self.subTest(path=os.path.basename(path)), no_exiftool():
                added = self.saved_while_a_read_of_the_photo_fails(path, "Places/Cairn")
                self.assertEqual((0, 1), (added.changed, len(added.errors)), added.message())
                self.assertIn(field_values.UNREAD, added.message())
                self.assertNotIn(field_values.NO_PICTURE, added.message())
                self.assertEqual((before, row), (bytes_of(path), self.row_of(path)), "the photo or its row changed")
                self.assertFalse(os.path.exists(in_place.scratch_of(path)), "a file was left beside the photo")

    def test_a_tiff_whose_read_fails_in_the_check_is_refused_as_unread_one_read_whole_is_written_checked(self):
        failed, whole = self.plain("Skerry.tif", "TIFF"), self.plain("Holm.tif", "TIFF")
        strips = containers.picture_of(io.BytesIO(bytes_of(whole)))
        self.assertTrue(strips, "a PIL TIFF's strips are found")
        before, row = bytes_of(failed), self.row_of(failed)
        added = self.saved_while_a_read_of_the_photo_fails(failed, "Places/Skerry")
        self.assertEqual((0, 1), (added.changed, len(added.errors)), added.message())
        self.assertIn(field_values.UNREAD, added.message())
        self.assertNotIn(field_values.NO_PICTURE, added.message())
        self.assertEqual((before, row), (bytes_of(failed), self.row_of(failed)), "the TIFF or its row changed")
        self.assertFalse(os.path.exists(in_place.scratch_of(failed)), "a file was left beside the photo")
        data = bytes_of(whole)
        with no_exiftool():
            written = tagging.change_tags(self.library, [whole], ["Places/Holm"], [], self.fields())
        self.assertEqual((1, []), (written.changed, written.errors), written.message())
        now = bytes_of(whole)
        self.assertEqual((strips, [data[start:end] for start, end in strips]),
                         (containers.picture_of(io.BytesIO(now)), [now[start:end] for start, end in strips]),
                         "the library's write of a TIFF moved or changed a strip")
        self.assertIn("Places/Holm", keywords_of(whole))
        self.assert_row_follows_the_file(whole)


if __name__ == "__main__":
    unittest.main()
