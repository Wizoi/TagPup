"""A PNG's or a TIFF's fields read by the library, never ExifTool (scenario F12; docs/plans/own-metadata-library.md, P1
cut 1): what the owner lives through when such a file is damaged, unusual, rewritten while it is read, or on a share that
stops answering. The files are the conformance corpus's real layouts (tests/corpus.py, PNG_AND_TIFF), changed here only
as the scenario changes them; S5 of tests/test_a_photos_fields_read_and_written.py reads each as ExifTool's whole read.

* A chunk whose CRC fails, and a PNG cut short: refused with the sentence, stamped, no ExifTool started, and the index
  keeps the row's tags (Fields.whole's lasting failure, metadata.empty; store.photos.record_indexed through
  search.PhotoIndex._record, the index's save).
* A compressed iTXt: read as ExifTool's real read of it (a miss once under replay).
* A TIFF whose IFD0 or values lie after its picture (libtiff's layout, GIMP's, ImageMagick's, a scanner's): read as
  ExifTool reads it; one whose IFD or value lies past its end or over containers.TIFF_HEAD_MOST, or an entry of no TIFF
  type: refused (TIFF_UNFOLLOWED), stamped, never read as empty. Its IPTC in Photoshop's resources (34377) alone: read
  as ExifTool reads it; in both those and its IPTC-NAA: refused.
* A share that stops answering mid-batch: the file it holds and every one after it NotAnswered, unopened, unstamped.
* Another program rewriting the file as it is read: the record keeps the stamp from before the read, so the next index
  reads it again, and that read answers the new file.
* No byte of the picture read: a PNG's IDAT data, a TIFF's strips, the IFDs before or after them, nor a next page.

A TIFF after ExifTool's save of a keyword (it lays IFD0's IPTC-NAA, tag 33723) is S2 of the conformance suite on the
`tiff` item: refusing that tag failed it 10 of 10 before 775584b9. Fictional names only.
"""
import os
import struct
import sys
import unittest
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import fields_of_a_test  # noqa: E402
import photo_rows  # noqa: E402
import test_file_journal  # noqa: E402
from face_rows import configured_model  # noqa: E402

from tagpup.core import fields, paths  # noqa: E402
from tagpup.files import containers, field_values, in_place, metadata, shares  # noqa: E402
from tests import oracle  # noqa: E402
from tagpup.services.search import PhotoIndex  # noqa: E402
from tagpup.store import db  # noqa: E402

EXIFTOOL = test_file_journal.EXIFTOOL
GROUPED = list(fields.METADATA_FIELDS)
PNG_HEAD = containers.SIGNATURES["png"]


def chunks_of(data):
    """[(type, offset, data)] of the PNG `data`, walked by their lengths: the test's own walk, not the reader's."""
    found, at = [], len(PNG_HEAD)
    while at + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        found.append((kind.decode("ascii"), at, data[at + 8:at + 8 + length]))
        at += 12 + length
    return found


def png_from(chunks):
    """The PNG of [(type, data)], each chunk given its CRC."""
    return PNG_HEAD + b"".join(len(body).to_bytes(4, "big") + kind.encode("ascii") + body
                               + zlib.crc32(kind.encode("ascii") + body).to_bytes(4, "big") for kind, body in chunks)


def strips(data, first=None):
    """[(start, end)] of each strip of the TIFF `data`'s IFD0 (or of the IFD at `first`), its LONG offsets and counts."""
    _first, entries = tiff_ifd0(data, first)
    arrays = []
    for tag in (0x0111, 0x0117):
        kind, count, at = struct.unpack("<HII", data[entries[tag] + 2:entries[tag] + 12])
        width = 2 if kind == 3 else 4
        raw = data[at:at + width * count] if width * count > 4 else data[entries[tag] + 8:entries[tag] + 8 + width * count]
        arrays.append(struct.unpack("<%d%s" % (count, "H" if kind == 3 else "I"), raw))
    return [(start, start + length) for start, length in zip(*arrays)]


def entry_set(data, at, kind=None, value=None):
    """`data` with the TIFF entry at `at` given the type `kind` or the value or offset `value`."""
    out = bytearray(data)
    if kind is not None:
        out[at + 2:at + 4] = struct.pack("<H", kind)
    if value is not None:
        out[at + 8:at + 12] = struct.pack("<I", value)
    return bytes(out)


def tiff_ifd0(data, first=None):
    """(the offset of the TIFF `data`'s IFD0, or of the IFD at `first`; {tag: the offset of its entry})."""
    first = struct.unpack("<I", data[4:8])[0] if first is None else first
    count = struct.unpack("<H", data[first:first + 2])[0]
    return first, {struct.unpack("<H", data[at:at + 2])[0]: at for at in range(first + 2, first + 2 + 12 * count, 12)}


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


class APngOrTiffReadByTheLibrary(test_file_journal.FilesCase):
    def setUp(self):
        super().setUp()
        self.fields = field_values.opened()

    def laid(self, name, data):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def whole_alone(self, path):
        """The index's record of `path`, no ExifTool started: (the record, the starts tried)."""
        with oracle.no_exiftool() as start:
            (record,) = self.fields.whole([path], bakes=True)
        return record, start.call_count

    def own_whole(self, path):
        """The own reader's row of `path` as the index keeps one, and the bake's fields (S5's)."""
        row = field_values._own_row(path, GROUPED + list(field_values.BAKE_FIELDS))
        baked = {key: row.pop(key) for key in field_values.BAKE_FIELDS if key in row}
        return metadata.structured(row), baked

    def test_a_damaged_png_is_refused_with_its_sentence_and_the_index_keeps_its_row(self):
        data = corpus.png_of(corpus.PNG_AND_TIFF["png_exif_iptc"])
        (_kind, at, _body), = [chunk for chunk in chunks_of(data) if chunk[0] == "iTXt"]
        flipped = bytearray(data)
        flipped[at + 60] ^= 0x01            # inside the packet's id: still XML, but not the bytes its CRC was made of
        for name, damaged, words in (("Dune.png", bytes(flipped), containers.PNG_CRC % "iTXt"),
                                     ("Dune cut.png", data[:len(data) // 2], containers.PNG_CUT)):
            with self.subTest(name):
                path = self.laid(name, damaged)
                conn = db.connect(self.library.path)
                try:
                    photo_rows.add_read(conn, path, {"XMP:Subject": ["Trips/Dune"]})
                    conn.commit()
                finally:
                    conn.close()
                record, starts = self.whole_alone(path)
                self.assertEqual((metadata.empty(path, words, metadata.stamp_before_read(path)), 0), (record, starts))
                self.assertEqual(words, str(self.fields.read([path], GROUPED)[paths.key(path)]))
                index = PhotoIndex(self.library.path, configured_model())
                index.load()
                try:
                    index.build_or_update([None], [record])
                finally:
                    index.close()
                self.assertEqual([(record["mtime"], '["Trips/Dune"]')],
                                 self.rows("SELECT mtime, tags FROM photos WHERE path = ?", (paths.stored(path),)),
                                 "stamped, so not read again each run, and its tags kept")

    def test_a_compressed_itxt_reads_as_exiftool_reads_it(self):
        data = corpus.png_of(corpus.PNG_AND_TIFF["png_exif_iptc"])
        relaid = []
        for kind, _at, body in chunks_of(data):
            if kind == "iTXt":
                keyword, _nul, rest = body.partition(b"\0")
                self.assertEqual(b"\0\0\0\0", rest[:4], "the live chunk: not compressed, no language, no translation")
                body = keyword + b"\0\x01\x00\0\0" + zlib.compress(rest[4:])
            relaid.append((kind, body))
        plain, compressed = self.laid("Lake.png", data), self.laid("Lake compressed.png", png_from(relaid))
        theirs = self.exiftools(compressed)
        own, baked = self.own_whole(compressed)
        self.assertEqual((theirs["raw_metadata"], theirs["baked"]), (own, baked))
        drop = lambda row: {key: value for key, value in row.items() if key != "SourceFile"}  # noqa: E731
        self.assertEqual(drop(self.own_whole(plain)[0]), drop(own), "the same fields as the packet uncompressed")
        self.assertIn("XMP:Subject", own)

    def exiftools(self, path):
        """ExifTool's whole read of `path` in the index's shape (a miss once under replay, kept with its real read)."""
        return fields_of_a_test.index_shaped(EXIFTOOL, [path])[paths.key(path)]

    def assert_read_as_exiftool_reads_it(self, path):
        record, starts = self.whole_alone(path)
        theirs = self.exiftools(path)
        self.assertEqual((None, theirs["raw_metadata"], theirs["baked"], 0),
                         (record.get("read_error"), record["raw_metadata"], record["baked"], starts))
        return record

    def assert_refused(self, path, words):
        record, starts = self.whole_alone(path)
        self.assertEqual((words, os.stat(path).st_mtime, None, 0),
                         (record.get("read_error"), record["mtime"], record.get("unread"), starts))

    def test_a_png_holding_two_xmp_packets_reads_them_joined_as_exiftool_does(self):
        # Its iTXt packet, then one in its eXIf's IFD0 (tag 700): joined as a JPEG's two are (0 of the 26 PNGs).
        packet = (corpus.ADOBE_BEGIN + b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/'
                  b'02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                  b'<dc:subject><rdf:Bag><rdf:li>Trips/Cove</rdf:li></rdf:Bag></dc:subject></rdf:Description>'
                  b'</rdf:RDF></x:xmpmeta>\n<?xpacket end="w"?>')
        exif = corpus.block(ifd0={0x02BC: (1, packet)}, thumb=False)[len(containers.EXIF_HEAD):]
        data = corpus.png_of(corpus.PNG_AND_TIFF["png_exif_iptc"])
        relaid = [(kind, exif if kind == "eXIf" else body) for kind, _at, body in chunks_of(data)]
        own = self.assert_read_as_exiftool_reads_it(self.laid("Cove.png", png_from(relaid)))["raw_metadata"]
        alone = self.own_whole(self.laid("Cove alone.png", data))[0]
        self.assertEqual(("Trips/Cove", alone["XMP:DocumentID"]), (own["XMP:Subject"], own["XMP:DocumentID"]), "both")

    def test_a_tiff_whose_tags_lie_after_its_picture_reads_as_exiftool_reads_it(self):
        data = corpus.tiff_of(corpus.PNG_AND_TIFF["tiff_thumbnail_icc"])
        first, entries = tiff_ifd0(data)
        ifd0 = data[first:entries[max(entries)] + 12 + 4]
        moved = bytearray(data) + ifd0                                     # IFD0 laid after the strips
        moved[4:8] = struct.pack("<I", len(data))
        _kind, count, value_at = struct.unpack("<HII", data[entries[700] + 2:entries[700] + 12])
        packet = entry_set(data, entries[700], value=len(data)) + data[value_at:value_at + count]
        for case, name, laid in (("IFD0 after the picture", "Pier.tif", bytes(moved)),
                                 ("its packet after the picture", "Pier packet.tif", packet)):
            with self.subTest(case):
                self.assert_read_as_exiftool_reads_it(self.laid(name, laid))
        cut = data[:first + 2 + 12 * (len(entries) - 1)]
        cases = [("its packet over the most one read takes", "Pier most.tif", data, count - 1),
                 ("IFD0 past its end", "Pier far.tif", data[:4] + struct.pack("<I", 1 << 31) + data[8:], None),
                 ("IFD0 whose entries run past its end", "Pier cut.tif", cut, None),
                 ("a value past its end", "Pier value.tif", entry_set(data, entries[700], value=len(data)), None),
                 ("an entry of no TIFF type", "Pier type.tif", entry_set(data, entries[700], kind=99), None)]
        for case, name, laid, most in cases:
            with self.subTest(case), mock.patch.object(containers, "TIFF_HEAD_MOST", most or containers.TIFF_HEAD_MOST):
                self.assert_refused(self.laid(name, laid), containers.TIFF_UNFOLLOWED)

    def test_a_tiffs_iptc_in_photoshops_resources_reads_as_exiftool_reads_it_alike_in_both_and_differing_refused(self):
        data = bytes_of(corpus.of("tiff_photoshop", os.path.join(self.folder, "made"), EXIFTOOL))
        _first, entries = tiff_ifd0(data)
        held = {}
        for tag in (0x83BB, 0x8649):
            kind, count, at = struct.unpack("<HII", data[entries[tag] + 2:entries[tag] + 12])
            held[tag] = data[at:at + count * containers.TIFF_TYPE_SIZES[kind]]
        self.assertEqual([0x0425], [each.id for each in containers.photoshop_resources(
            containers.IPTC_HEAD + held[0x8649])[0]], "ExifTool's digest alone, beside its IPTC-NAA")
        resources = held[0x8649] + corpus.resource(containers.IPTC_RESOURCE, held[0x83BB].rstrip(b"\0"))
        both = bytearray(data + resources)                                  # 34377 laid again, holding the datasets too
        both[entries[0x8649] + 4:entries[0x8649] + 12] = struct.pack("<II", len(resources), len(data))
        alone = bytearray(both)
        alone[entries[0x83BB]:entries[0x83BB] + 2] = struct.pack("<H", 0x83BA)   # IPTC-NAA renamed to a tag none reads
        self.assertIn("IPTC:Keywords", self.assert_read_as_exiftool_reads_it(self.laid("Cove.tif", bytes(alone)))
                      ["raw_metadata"], "read from Photoshop's resources")
        # The same datasets in both (ExifTool's write keeps them alike): read as one, as ExifTool reads them; two that
        # differ, of another program's writing, are refused (#3807's rule).
        self.assert_read_as_exiftool_reads_it(self.laid("Cove both.tif", bytes(both)))
        datasets = held[0x83BB].rstrip(b"\0")
        self.assertIn(b"Dune", datasets)
        resources = held[0x8649] + corpus.resource(containers.IPTC_RESOURCE, datasets.replace(b"Dune", b"Dusk", 1))
        differing = bytearray(data + resources)
        differing[entries[0x8649] + 4:entries[0x8649] + 12] = struct.pack("<II", len(resources), len(data))
        self.assert_refused(self.laid("Cove differing.tif", bytes(differing)), containers.TIFF_IPTC_DIFFERING)

    def test_a_tiffs_iptc_naa_of_no_tiff_type_is_refused_by_name(self):
        data = bytes_of(corpus.of("tiff_photoshop", os.path.join(self.folder, "made"), EXIFTOOL))
        _first, entries = tiff_ifd0(data)
        self.assert_refused(self.laid("Cove type.tif", entry_set(data, entries[0x83BB], kind=99)),
                            containers.TIFF_UNFOLLOWED)

    def test_a_share_that_stops_answering_mid_batch_leaves_that_file_and_the_rest_unread_and_unopened(self):
        png = corpus.of("png_exif_iptc", os.path.join(self.folder, "1"), EXIFTOOL)
        tiff = corpus.of("tiff_thumbnail_icc", os.path.join(self.folder, "2"), EXIFTOOL)
        jpeg = corpus.of("tagged", os.path.join(self.folder, "3"), EXIFTOOL)
        batch = [png, tiff, jpeg]
        alone = {path: self.fields.read([path], GROUPED)[paths.key(path)] for path in batch}
        real_bounded, real_header_held, looked = shares.bounded, in_place.header_held, []

        def bounded(location, call, seconds, *args, **kwargs):
            if paths.key(location) == paths.key(tiff):
                return "away", None
            return real_bounded(location, call, seconds, *args, **kwargs)
        with mock.patch.object(shares, "bounded", bounded), \
                mock.patch.object(in_place, "header_held", side_effect=lambda path: looked.append(path)
                                  or real_header_held(path)):
            found = self.fields.read(batch, GROUPED)
            records = self.fields.whole(batch, bakes=True)
        self.assertEqual([png, tiff, png, tiff], looked, "the JPEG after the TIFF is never opened")
        self.assertEqual([alone[png], field_values.NotAnswered, field_values.NotAnswered],
                         [found[paths.key(png)], type(found[paths.key(tiff)]), type(found[paths.key(jpeg)])])
        self.assertEqual([(os.stat(png).st_mtime, None), (None, metadata.NOT_ANSWERED), (None, metadata.NOT_ANSWERED)],
                         [(record["mtime"], record.get("unread")) for record in records], "unstamped: read again next")
        found = self.fields.read(batch, GROUPED)
        self.assertEqual([alone[path] for path in batch], [found[paths.key(path)] for path in batch], "the next read")

    def test_a_png_rewritten_while_it_is_read_keeps_the_stamp_from_before_and_is_read_again(self):
        path = self.laid("Harbour.png", corpus.png_of(corpus.PNG_AND_TIFF["png_exif_iptc"]))
        other = corpus.png_of(corpus.PNG_AND_TIFF["png_c2pa"])
        before, real_read = metadata.stamp_before_read(path), containers.read

        def rewritten(handle, *args):
            with open(path, "r+b") as program:        # another program's save, in place, as this read runs
                program.write(other)
            return real_read(handle, *args)
        with mock.patch.object(containers, "read", rewritten):
            (record,) = self.fields.whole([path], bakes=True)
        self.assertEqual(before, (record["mtime"], record["size"]))
        self.assertNotEqual(before, metadata.stamp_before_read(path), "the index sees the file changed since")
        (again,) = self.fields.whole([path], bakes=True)
        fresh = self.own_whole(self.laid("Harbour other.png", other))[0]
        self.assertEqual((metadata.stamp_before_read(path), {**fresh, "SourceFile": paths.exiftool_spelling(path)}),
                         ((again["mtime"], again["size"]), again["raw_metadata"]))

    def test_no_byte_of_the_picture_is_read(self):
        png = corpus.png_of(corpus.PNG_AND_TIFF["png_exif_iptc"])
        tiff = corpus.tiff_of(corpus.PNG_AND_TIFF["tiff_subifds"])
        lzw, pages = (bytes_of(corpus.of(name, os.path.join(self.folder, name), EXIFTOOL))
                      for name in ("tiff_lzw", "tiff_pages"))
        first, entries = tiff_ifd0(pages)
        page_two = struct.unpack("<I", pages[first + 2 + 12 * len(entries):][:4])[0]
        pictures = {"Reef.png": [(at + 8, at + 8 + len(body)) for kind, at, body in chunks_of(png) if kind == "IDAT"],
                    "Reef.tif": [(min(strips(tiff))[0], len(tiff))],     # every strip, the SubIFDs' too, lies after
                    # A later page's table and its XMP packet are read (a write gives the packet its changes,
                    # containers.TiffFile.pages), never its strips.
                    "Reef lzw.tif": strips(lzw), "Reef pages.tif": strips(pages) + strips(pages, page_two)}
        self.assertLess(max(strips(lzw))[1], tiff_ifd0(lzw)[0], "libtiff's layout: IFD0 after the picture")
        real_read_at = containers._read_at
        for name, data in (("Reef.png", png), ("Reef.tif", tiff), ("Reef lzw.tif", lzw), ("Reef pages.tif", pages)):
            with self.subTest(name):
                path, spans = self.laid(name, data), []

                def read_at(handle, offset, count):
                    got = real_read_at(handle, offset, count)
                    spans.append((offset, offset + len(got)))
                    return got
                with mock.patch.object(containers, "_read_at", read_at):
                    found = self.fields.read([path], GROUPED)[paths.key(path)]
                self.assertIsInstance(found, dict)
                self.assertEqual([], [span for span in spans for start, end in pictures[name]
                                      if span[0] < end and start < span[1]], "a read of the picture's bytes")


if __name__ == "__main__":
    unittest.main()
