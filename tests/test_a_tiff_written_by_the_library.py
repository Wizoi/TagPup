"""A TIFF's fields written by the library, never ExifTool (scenario F12; docs/plans/own-metadata-library.md, P1 cut 2b):
what the owner lives through saving one. Each TIFF is made here as the live ones are laid (17 of 17 hold IFD0's XMP
packet, tag 700; uncompressed strips of a real picture of noise PIL decodes), in either byte order, its tables before its
strips or after them, of one page or two. Each write goes through the journal (file_changes.write_fields) with
oracle.ExifToolSession patched to raise, so a start fails the test; the results are read back by real ExifTool, the oracle,
outside that window.

* Tagged, titled, captioned and dated in one save, then its Date Taken shifted: written, an Exif IFD made where it held
  none (the Date Taken lies there); every strip where it lay, byte for byte, and every tag no write names as it was; the
  row follows the file. A caption cleared leaves no copy of its text in the file.
* Little-endian and big-endian, its tables before its strips and after them: each written in place, its strips unmoved.
* A TIFF of two pages: the later page's XMP packet given the same change (ExifTool's read answers a property from the
  last packet holding it), its strips unmoved.
* A TIFF of two pages whose page 2's Exif pointer is IFD0's Exif IFD (another program's layout), its Date Taken saved
  anew: IFD0 is given a new Exif table, page 2 keeps the old one byte for byte and its DateTimeOriginal as it was
  (a later page's walk is among the bytes IFD0's edit must not zero or write over). Before, both were zeroed.
* A TIFF of three pages whose later pages share one packet (page 2's, or IFD0's; or page 3 pointed at the packet page 2
  was given by a save), saved twice with a keyword: every page's packet holds it, written once and still shared, every
  strip where it lay, the file no longer than what its tables point at, ExifTool reading it with no warning but the one
  it gave before the write (a pointer at a packet another page points at). Before, each sharing page laid
  its packet over the shared one, two splices of one span: the second shifted every byte after it, IFD0's IPTC and XP
  Keywords pointed into shifted text (ExifTool: "Bad IPTC data tag"), and the write reported it done.
* Two saves of one TIFF at once (two tabs): one after the other under the file's lock, both done, the file whole.
* A rewrite whose splices overlap (a writer's fault: two splices of one span shift every byte after them): refused
  before a byte is written, the save's error for the file, the file as it was.
* The process killed after the new file is moved over the photo, before its row: the next settle marks it done, the row
  follows the file, the file not written again.
* An IFD chain that loops, and an IFD0 past the file's end: refused with containers.TIFF_UNFOLLOWED, the file and its
  row as they were, nothing beside it. Before, a loop was walked once and written, and the old IFD0 the loop still
  reached held a zeroed packet (ExifTool: "Invalid XMP").
* IPTC held in both IPTC-NAA (33723) and Photoshop's resources (34377), the same datasets: both written alike (#3807);
  differing: refused with containers.TIFF_IPTC_DIFFERING, the file as it was.
* Another program's save of the TIFF while its new file was made: the new file not moved over it
  (field_values.CHANGED_MEANWHILE), the photo as that program left it.
* A TIFF whose strips cannot be found: refused (in_place.NOT_REWRITTEN), the file as it was.
* A turn: IFD0 given its Orientation.
* A bake of 40 faces (about 80 KB of XMP): written, read back whole, its strips where they lay. Before, a TIFF's edit was
  bounded by a JPEG segment's 64 KB and the bake refused.
* A save does not grow the file: a second identical write changes no byte, and a caption no longer than the one it
  replaces is laid where that one lay.
* A caption of three letters, held in IFD0's table itself (an ImageDescription of four bytes or fewer) in a TIFF holding
  one another program wrote, cleared: no copy of it left in the file. Before, the old table, left where it was when
  IFD0 was laid anew, kept it.
* The daily picture review (picture_scrub): a written TIFF held to the CRC of the strips its write's check read, so a
  whole one is not reported damaged and one whose strip changed since is.

Fails on the code before P1 cut 2b (46c15d2a): every TIFF write was ExifTool's, so each started it (refused here as one
that cannot start), and the picture review read no TIFF's strips. Fictional names only.
"""
import hashlib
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
import baked_files  # noqa: E402
import corpus  # noqa: E402
import page_writes  # noqa: E402
import photo_rows  # noqa: E402
from test_a_jpeg_written_with_no_exiftool import no_exiftool  # noqa: E402
from test_file_journal import Crash, FilesCase, crash_at, keywords_of  # noqa: E402

from tagpup.core import fields as field_names, paths  # noqa: E402
from tagpup.files import bake, containers, field_values, in_place, segment_edits  # noqa: E402
from tests import oracle  # noqa: E402
from tagpup.services import file_changes, photos as photo_actions, picture_scrub, tagging  # noqa: E402
from tagpup.store import db, write_audit  # noqa: E402

TITLE, CAPTION = "Dune at dusk", "Wind over the ridge"
CAPTION_FIELDS = ("XMP:Description", "IPTC:Caption-Abstract", "EXIF:ImageDescription", "EXIF:XPComment")
#: The tags a write of fields names in IFD0: ImageDescription, Orientation, the XMP packet, IPTC-NAA, Photoshop's
#: resources, the Exif IFD's pointer, XPTitle, XPComment, XPKeywords and XPSubject.
WRITTEN = {0x010E, 0x0112, 700, 0x83BB, 0x8649, 0x8769, 0x9C9B, 0x9C9C, 0x9C9E, 0x9C9F}
#: ExifTool's read of a TIFF two of whose pages point at one XMP packet ("[x2]" after it for three), before any write and
#: after the library's, which keeps the file's pages sharing it (ExifTool's own write drops the later page's pointer).
SHARED = "XMP pointer references previous XMP directory"
#: The size of a value of each TIFF type.
SIZES = containers.TIFF_TYPE_SIZES
W, H, ROWS = 24, 16, 6
PACKET = ('<?xpacket begin="' + chr(0xFEFF) + '" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
          '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
          '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
          '<dc:subject><rdf:Bag><rdf:li>Places/Holm</rdf:li></rdf:Bag></dc:subject>'
          '</rdf:Description></rdf:RDF></x:xmpmeta>\n' + ' ' * 200 + '\n<?xpacket end="w"?>')


def a_tiff(order="<", at_end=False, pages=1, extra=()):
    """The bytes of a TIFF of `pages` pages, each W x H RGB noise in uncompressed strips of ROWS rows, in struct's byte
    `order`; every page holding a Software and an XMP packet (tag 700) as the live ones do, IFD0 also `extra` entries
    (tag, type, data). Its tables lie before their strips, or after every strip when `at_end`."""
    def pack(fmt, *values):
        return struct.pack(order + fmt, *values)
    rng = random.Random(7)
    strips = []
    for _page in range(pages):
        data = rng.randbytes(W * H * 3)
        strips.append([data[row * W * 3:min(row + ROWS, H) * W * 3] for row in range(0, H, ROWS)])

    def entries(page, strip_at):
        listed = [(256, 3, pack("H", W)), (257, 3, pack("H", H)), (258, 3, pack("3H", 8, 8, 8)), (259, 3, pack("H", 1)),
                  (262, 3, pack("H", 2)), (273, 4, pack("%dI" % len(strip_at), *strip_at)), (277, 3, pack("H", 3)),
                  (278, 3, pack("H", ROWS)), (279, 4, pack("%dI" % len(strip_at), *[len(s) for s in strips[page]])),
                  (282, 5, pack("2I", 72, 1)), (283, 5, pack("2I", 72, 1)), (284, 3, pack("H", 1)),
                  (296, 3, pack("H", 2)), (305, 2, b"Darkroom 2.1\0"), (700, 1, PACKET.encode("utf-8"))]
        return sorted(listed + (list(extra) if page == 0 else []), key=lambda entry: entry[0])

    def table_size(page):
        listed = entries(page, [0] * len(strips[page]))
        return 2 + 12 * len(listed) + 4 + sum(len(data) + (len(data) & 1) for _t, _k, data in listed if len(data) > 4)
    blocks = [block for page in range(pages) for block in ([("strips", page)] if at_end else
                                                           [("table", page), ("strips", page)])]
    blocks += [("table", page) for page in range(pages)] if at_end else []
    at, where = 8, {}
    for kind, page in blocks:
        where[kind, page] = at
        at += sum(len(strip) for strip in strips[page]) if kind == "strips" else table_size(page)
        at += at & 1
    out = bytearray((b"II*\0" if order == "<" else b"MM\0*") + pack("I", where["table", 0]))
    for kind, page in blocks:
        out += bytes(where[kind, page] - len(out))
        if kind == "strips":
            out += b"".join(strips[page])
            continue
        strip_at = [where["strips", page] + sum(len(s) for s in strips[page][:n]) for n in range(len(strips[page]))]
        listed = entries(page, strip_at)
        values_at = len(out) + 2 + 12 * len(listed) + 4
        table, values = pack("H", len(listed)), b""
        for tag, kind_of, data in listed:
            head = pack("HHI", tag, kind_of, len(data) // SIZES[kind_of])
            if len(data) <= 4:
                table += head + data.ljust(4, b"\0")
            else:
                table += head + pack("I", values_at + len(values))
                values += data + bytes(len(data) & 1)
        out += table + pack("I", where["table", page + 1] if page + 1 < pages else 0) + values
    return bytes(out)


def pages_of(data):
    """[(the offset of its table, {tag: (type, count, value bytes)}, the offset of the next)] of each page of the TIFF
    `data` and of IFD0's Exif IFD, by the test's own walk; stops at a page reached twice."""
    order = "<" if data[:2] == b"II" else ">"
    found, at, seen = [], struct.unpack(order + "I", data[4:8])[0], set()
    while at and at not in seen:
        seen.add(at)
        count = struct.unpack(order + "H", data[at:at + 2])[0]
        table = {}
        for entry in range(at + 2, at + 2 + 12 * count, 12):
            tag, kind, n = struct.unpack(order + "HHI", data[entry:entry + 8])
            where = entry + 8 if SIZES[kind] * n <= 4 else struct.unpack(order + "I", data[entry + 8:entry + 12])[0]
            table[tag] = (kind, n, data[where:where + SIZES[kind] * n])
        following = struct.unpack(order + "I", data[at + 2 + 12 * count:at + 6 + 12 * count])[0]
        found.append((at, table, following))
        at = following
    return found


def exif_ifd_of(data):
    """{tag: (type, count, value bytes)} of IFD0's Exif IFD, None for none."""
    ifd0 = pages_of(data)[0][1]
    if 0x8769 not in ifd0:
        return None
    order = "<" if data[:2] == b"II" else ">"
    at = struct.unpack(order + "I", ifd0[0x8769][2])[0]
    return pages_of(data[:4] + struct.pack(order + "I", at) + data[8:])[0][1]


def strips_of(data):
    """[(start, end)] of each strip of every page of the TIFF `data`, by the test's own walk."""
    order = "<" if data[:2] == b"II" else ">"
    found = []
    for _at, table, _next in pages_of(data):
        offsets, counts = (struct.unpack(order + "%dI" % table[tag][1], table[tag][2]) for tag in (273, 279))
        found += [(start, start + length) for start, length in zip(offsets, counts)]
    return found


def entry_of(data, table_at, tag):
    """The offset of the entry of `tag` in the IFD table at `table_at` of the TIFF `data`, by the test's own walk."""
    order = "<" if data[:2] == b"II" else ">"
    count = struct.unpack(order + "H", data[table_at:table_at + 2])[0]
    return next(at for at in range(table_at + 2, table_at + 2 + 12 * count, 12)
                if struct.unpack(order + "H", data[at:at + 2])[0] == tag)


def shared(data, source, pages):
    """The TIFF `data` with the XMP packet's entry (700) of each page of `pages` (indexes, 0 for IFD0) pointing at page
    `source`'s packet, as another program might lay one."""
    out, tables = bytearray(data), [at for at, _table, _next in pages_of(data)]
    held = entry_of(data, tables[source], 700)
    for page in pages:
        at = entry_of(data, tables[page], 700)
        out[at + 4:at + 12] = data[held + 4:held + 12]
    return bytes(out)


def reach(data):
    """The end of the furthest byte a page's table, a value of more than four bytes, or a strip of the TIFF `data` lies
    at, by the test's own walk, to an even offset: the size of a file holding nothing its tables do not point at."""
    order, ends = "<" if data[:2] == b"II" else ">", [end for _start, end in strips_of(data)]
    for at, _table, _next in pages_of(data):
        count = struct.unpack(order + "H", data[at:at + 2])[0]
        ends.append(at + 2 + 12 * count + 4)
        for entry in range(at + 2, at + 2 + 12 * count, 12):
            _tag, kind, n, where = struct.unpack(order + "HHII", data[entry:entry + 12])
            ends += [where + SIZES[kind] * n] if SIZES[kind] * n > 4 else []
    return max(ends) + (max(ends) & 1)


def picture_hash(data):
    """The sha256 of the strips of the TIFF `data`, in their order."""
    return hashlib.sha256(b"".join(data[start:end] for start, end in strips_of(data))).hexdigest()


def untouched(data):
    """[(page, tag, its value)] of every entry of every page no write names (WRITTEN): the picture's and the rest."""
    return [(n, tag, value) for n, (_at, table, _next) in enumerate(pages_of(data)) for tag, value in sorted(table.items())
            if tag not in WRITTEN]


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


def flipped(path, at):
    """Flip a bit of the byte at `at` of the file at `path`, its time put back."""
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


class ATiffWrittenByTheLibrary(FilesCase):
    def fields(self):
        return field_values.opened()

    def laid(self, name, data=None):
        """A TIFF (a_tiff, or `data`) in the folder, and its row as the indexer leaves it after reading its keywords
        (ExifTool's read of them, the oracle's)."""
        path = os.path.join(self.folder, name)
        with open(path, "wb") as handle:
            handle.write(a_tiff() if data is None else data)
        tags = keywords_of(path)
        db.write_with_connection(self.library.path, lambda conn: photo_rows.add_read(
            conn, path, {"XMP:Subject": tags, "IPTC:Keywords": tags}))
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

    def assert_written_in_place(self, before, path, warning=None):
        """Every strip where it lay, byte for byte, every tag no write names as it was, PIL decoding the picture and
        ExifTool reading the file with no warning but `warning`, one the file held before any write."""
        after = bytes_of(path)
        self.assertEqual((strips_of(before), picture_hash(before)), (strips_of(after), picture_hash(after)),
                         "a strip moved or changed")
        self.assertEqual(untouched(before), untouched(after), "a tag no write names changed")
        with Image.open(io.BytesIO(after)) as picture:
            picture.load()
        self.assertEqual({"ExifTool:Warning": warning, "ExifTool:Error": None},
                         read_by_exiftool(path, ["ExifTool:Warning", "ExifTool:Error"]))

    def assert_refused(self, result, sentence, path, before, row):
        self.assertEqual((0, 1), (result.changed, len(result.errors)), result.message())
        self.assertIn(sentence, result.message())
        self.assertEqual((before, row), (bytes_of(path), self.row_of(path)), "the TIFF or its row changed")
        self.assertFalse(os.path.exists(in_place.scratch_of(path)), "a file was left beside the photo")

    def tagged(self, path, tag):
        """change_tags of `path` adding `tag`, no ExifTool started; the result."""
        starts = []
        with no_exiftool(starts):
            added = tagging.change_tags(self.library, [path], [tag], [], self.fields(), stop_at_first_error=False)
        self.assertEqual([], starts, "ExifTool was started for a TIFF's write")
        return added

    def test_a_tiff_tagged_titled_captioned_and_dated_then_shifted_is_written_by_the_library(self):
        a = self.laid("Dune.tif")
        before, held = bytes_of(a), keywords_of(a)
        self.assertIsNone(exif_ifd_of(before), "it holds no Exif IFD")
        base, starts = self.base(a), []
        with no_exiftool(starts):
            saved = tagging.save_photo(self.library, a, TITLE, held + ["Places/Dune"], "2019-06-15T10:30:00",
                                       self.fields(), "", base=base, caption=CAPTION)
            shifted = photo_actions.shift_date_taken(self.library, [a], 30, self.fields())
        self.assertEqual([(True, 1)] * 2, [(each.ok, each.changed) for each in (saved, shifted)],
                         [each.message() for each in (saved, shifted)])
        self.assertEqual([], starts, "ExifTool was started for a TIFF's write")
        read = read_by_exiftool(a, ["XMP:Title", "XMP:Description", "IPTC:Caption-Abstract", "EXIF:DateTimeOriginal"])
        self.assertEqual((sorted(held + ["Places/Dune"]), TITLE, CAPTION, CAPTION, "2019:06:15 11:00:00"),
                         (keywords_of(a), read["XMP:Title"], read["XMP:Description"], read["IPTC:Caption-Abstract"],
                          str(read["EXIF:DateTimeOriginal"])))
        self.assertIn(0x9003, exif_ifd_of(bytes_of(a)), "the Date Taken's Exif IFD was not made")
        self.assert_written_in_place(before, a)
        self.assert_row_follows_the_file(a)
        self.assertEqual("2019:06:15 11:00:00", self.row_of(a)[0][3][:19].replace("-", ":").replace("T", " "))

        held = keywords_of(a)
        with no_exiftool(starts):
            cleared = tagging.save_photo(self.library, a, TITLE, held, None, self.fields(), "",
                                         base=self.base(a), caption="")
        self.assertEqual((True, 1, []), (cleared.ok, cleared.changed, starts), cleared.message())
        self.assertEqual({name: None for name in CAPTION_FIELDS}, read_by_exiftool(a, CAPTION_FIELDS), "a copy of the caption left")
        self.assertNotIn(CAPTION.encode("ascii"), bytes_of(a), "the cleared caption's text is left in the file")
        self.assertNotIn(CAPTION.encode("utf-16-le"), bytes_of(a), "the cleared caption's text is left in the file")
        self.assertEqual(TITLE, read_by_exiftool(a, ["XMP:Title"])["XMP:Title"])
        self.assert_written_in_place(before, a)
        self.assert_row_follows_the_file(a)

    def test_either_byte_order_and_its_tables_before_or_after_its_strips_are_written_in_place(self):
        for order, at_end in ((">", False), (">", True), ("<", True)):
            name = "Holm %s %s.tif" % ("big" if order == ">" else "little", "end" if at_end else "start")
            with self.subTest(name):
                a = self.laid(name, a_tiff(order, at_end))
                before = bytes_of(a)
                added = self.tagged(a, "Places/Holm Sound")
                self.assertEqual((1, []), (added.changed, added.errors), added.message())
                self.assertEqual(["Places/Holm", "Places/Holm Sound"], keywords_of(a))
                self.assertEqual(before[:4], bytes_of(a)[:4], "its byte order changed")
                self.assert_written_in_place(before, a)
                self.assert_row_follows_the_file(a)

    def test_a_later_pages_xmp_packet_is_given_the_same_change(self):
        a = self.laid("Stack.tif", a_tiff(pages=2))
        before = bytes_of(a)
        added = self.tagged(a, "Places/Stack")
        self.assertEqual((1, []), (added.changed, added.errors), added.message())
        packets = [table[700][2] for _at, table, _next in pages_of(bytes_of(a))]
        self.assertEqual([True, True], [b"Places/Stack" in packet for packet in packets], "a page's packet not edited")
        self.assertEqual(["Places/Holm", "Places/Stack"], keywords_of(a))
        self.assert_written_in_place(before, a)
        self.assert_row_follows_the_file(a)

    def test_later_pages_sharing_one_packet_are_given_it_once_and_every_page_reads_it(self):
        once = self.laid("Ridge once.tif", a_tiff(pages=3))
        self.assertEqual(1, self.tagged(once, "Places/Stack").changed)
        shapes = {"pages 2 and 3 share page 2's packet": shared(a_tiff(pages=3), 1, [2]),
                  "pages 2 and 3 share IFD0's packet": shared(a_tiff(pages=3), 0, [1, 2]),
                  "page 3 pointed at the packet a save gave page 2": shared(bytes_of(once), 1, [2])}
        for n, (shape, data) in enumerate(shapes.items()):
            with self.subTest(shape):
                a = self.laid("Ridge %d.tif" % n, data)
                before, held, warned = bytes_of(a), keywords_of(a), read_by_exiftool(a, ["ExifTool:Warning"])["ExifTool:Warning"]
                self.assertTrue(warned.startswith(SHARED), warned)
                for tag in ("Places/Bay", "Places/Quay"):
                    added = self.tagged(a, tag)
                    self.assertEqual((1, []), (added.changed, added.errors), added.message())
                    held = sorted(set(held + [tag]))
                    after = bytes_of(a)
                    packets = [table[700][2] for _at, table, _next in pages_of(after)]
                    self.assertEqual([True] * 3, [all(each.encode("utf-8") in packet for each in held)
                                                  for packet in packets], "a page's packet does not hold the keywords")
                    self.assertEqual(held, keywords_of(a))
                    self.assertEqual(reach(after), len(after), "the file holds bytes its tables do not point at")
                    self.assert_written_in_place(before, a, warning=warned)
                    self.assert_row_follows_the_file(a)
                sharing = [at for at, _table, _next in pages_of(after)][0 if "IFD0" in shape else 1:]
                self.assertEqual(1, len({after[entry_of(after, at, 700) + 8:entry_of(after, at, 700) + 12]
                                         for at in sharing}), "the shared packet was not written once")

    def test_a_later_page_pointing_at_ifd0s_exif_ifd_keeps_it_when_the_date_is_saved(self):
        a = self.laid("Stack dated.tif", a_tiff(pages=2))
        starts = []
        held = keywords_of(a)
        with no_exiftool(starts):
            first = tagging.save_photo(self.library, a, TITLE, held, "2019-06-15T10:30:00", self.fields(), "",
                                       base=self.base(a))
        self.assertEqual((True, 1, []), (first.ok, first.changed, starts), first.message())
        data = bytearray(bytes_of(a))
        exif_at = struct.unpack("<I", pages_of(bytes(data))[0][1][0x8769][2])[0]
        self.assertEqual(0x9003, struct.unpack("<H", data[exif_at + 2:exif_at + 4])[0])
        data[exif_at:exif_at + 2] = struct.pack("<H", 1)                    # the Exif IFD holds the Date Taken alone
        data[exif_at + 14:exif_at + 18] = bytes(4)
        later = entry_of(bytes(data), pages_of(bytes(data))[1][0], 305)
        data[later:later + 12] = struct.pack("<HHII", 0x8769, 4, 1, exif_at)       # page 2's Software becomes the pointer
        b = os.path.join(self.folder, "Stack exif.tif")
        with open(b, "wb") as handle:
            handle.write(data)
        tags = keywords_of(b)
        db.write_with_connection(self.library.path, lambda conn: photo_rows.add_read(
            conn, b, {"XMP:Subject": tags, "IPTC:Keywords": tags, "EXIF:DateTimeOriginal": "2019:06:15 10:30:00", "XMP:Title": TITLE}))
        before = bytes_of(b)
        table = before[exif_at:exif_at + 2 + 12 * struct.unpack("<H", before[exif_at:exif_at + 2])[0] + 4]
        held = exif_ifd_of(before)[0x9003][2]
        self.assertEqual(b"2019:06:15 10:30:00", held[:19])
        value_at = struct.unpack("<I", before[entry_of(before, exif_at, 0x9003) + 8:][:4])[0]
        tags = keywords_of(b)
        with no_exiftool(starts):
            second = tagging.save_photo(self.library, b, TITLE, tags, "2020-01-02T03:04:05", self.fields(), "",
                                        base=self.base(b))
        self.assertEqual((True, 1, []), (second.ok, second.changed, starts), second.message())
        after = bytes_of(b)
        self.assertEqual(table, after[exif_at:exif_at + len(table)], "page 2's Exif table was written over")
        self.assertEqual(held, after[value_at:value_at + len(held)], "page 2's DateTimeOriginal was written over")
        self.assertEqual(b"2020:01:02 03:04:05", exif_ifd_of(after)[0x9003][2][:19], "IFD0's Date Taken is not the new one")
        self.assertEqual((strips_of(before), picture_hash(before)), (strips_of(after), picture_hash(after)))
        with Image.open(io.BytesIO(after)) as picture:
            picture.load()
        self.assertIsNone(read_by_exiftool(b, ["ExifTool:Error"])["ExifTool:Error"])
        self.assert_row_follows_the_file(b)

    def test_two_saves_of_one_tiff_at_once_are_one_after_the_other_and_leave_it_whole(self):
        a = self.laid("Cove.tif")
        before = bytes_of(a)
        held, base = keywords_of(a), page_writes.base(self.library, a)   # both tabs opened the folder before either saved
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
        self.assertEqual([("done",), ("done",)], self.rows("SELECT state FROM change_files ORDER BY id"))
        taken = str(read_by_exiftool(a, ["EXIF:DateTimeOriginal"])["EXIF:DateTimeOriginal"])
        self.assertIn(taken, [date.replace("-", ":").replace("T", " ") for date in dates])
        self.assert_written_in_place(before, a)
        self.assert_row_follows_the_file(a)

    def test_a_rewrite_whose_splices_overlap_is_refused_before_a_byte_is_written(self):
        a = self.laid("Holm overlap.tif", a_tiff(at_end=True))
        before = bytes_of(a)
        new_tiff = segment_edits.new_tiff

        def overlapping(layout, values):
            splices, stale = new_tiff(layout, values)
            first = next(each for each in splices if each[1] > each[0])
            return sorted(splices + [first]), stale
        with mock.patch.object(segment_edits, "new_tiff", overlapping):
            added = self.tagged(a, "Places/Holm Sound")
        self.assertEqual((0, 1), (added.changed, len(added.errors)), added.message())
        self.assertIn("splices overlap", added.message())
        self.assertEqual(before, bytes_of(a), "the TIFF changed")
        self.assertFalse(os.path.exists(in_place.scratch_of(a)), "a file was left beside the photo")

    def test_a_save_killed_after_its_file_is_moved_is_settled_done_and_the_row_follows_the_file(self):
        a = self.laid("Spit.tif")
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

    def test_a_tiff_whose_ifd_chain_loops_or_lies_past_its_end_is_refused_and_kept_as_it_was(self):
        whole = a_tiff(pages=2)
        (_first, _table, second), (at, table, _next) = pages_of(whole)
        looped = bytearray(whole)
        end = at + 2 + 12 * len(table)
        looped[end:end + 4] = struct.pack("<I", struct.unpack("<I", whole[4:8])[0])     # page 2's next: IFD0 again
        for name, data in (("Loop.tif", bytes(looped)),
                           ("Far.tif", whole[:4] + struct.pack("<I", len(whole) + 4096) + whole[8:])):
            with self.subTest(name):
                a = self.laid(name, data)
                before, row = bytes_of(a), self.row_of(a)
                self.assert_refused(self.tagged(a, "Places/Loop"), containers.TIFF_UNFOLLOWED, a, before, row)
        self.assertEqual([], self.rows("SELECT id FROM change_files"), "a change that wrote nothing was kept")

    def iptc_in_both(self, name, differing=False):
        """A TIFF holding IPTC in IPTC-NAA (33723, LONG) and in Photoshop's resources (34377, an IPTC resource), the
        same datasets in both, or differing."""
        datasets = corpus._dataset(2, 0, b"\0\4") + corpus._dataset(2, 25, b"Places/Holm")
        other = datasets.replace(b"Holm", b"Hope") if differing else datasets
        naa = datasets + bytes(-len(datasets) % 4)
        resources = corpus.resource(containers.IPTC_RESOURCE, other)
        return self.laid(name, a_tiff(extra=[(0x83BB, 4, naa), (0x8649, 1, resources)]))

    def iptc_held(self, data):
        """(the datasets of its IPTC-NAA, those of its Photoshop resources' IPTC resource)."""
        ifd0 = pages_of(data)[0][1]
        body = containers.IPTC_HEAD + ifd0[0x8649][2]
        (found,) = [each for each in containers.photoshop_resources(body)[0] if each.iptc]
        return ifd0[0x83BB][2].rstrip(b"\0"), body[found.data:found.data + found.length].rstrip(b"\0")

    def test_iptc_held_in_both_its_tags_is_written_to_both_alike_and_two_that_differ_are_refused(self):
        alike = self.iptc_in_both("Bar.tif")
        before = bytes_of(alike)
        added = self.tagged(alike, "Places/Bar")
        self.assertEqual((1, []), (added.changed, added.errors), added.message())
        naa, resource = self.iptc_held(bytes_of(alike))
        self.assertEqual(naa, resource, "the two copies of its IPTC differ")
        self.assertIn(b"Places/Bar", naa)
        self.assertEqual(["Places/Bar", "Places/Holm"], sorted(read_by_exiftool(alike, ["IPTC:Keywords"])["IPTC:Keywords"]))
        self.assert_written_in_place(before, alike)

        differing = self.iptc_in_both("Bar differing.tif", differing=True)
        before, row = bytes_of(differing), self.row_of(differing)
        self.assert_refused(self.tagged(differing, "Places/Bar"), containers.TIFF_IPTC_DIFFERING, differing, before, row)

    def test_a_tiff_another_program_saved_while_its_new_file_was_made_is_not_written_over(self):
        a = self.laid("Skerry.tif")
        landed = field_values._landed
        software = bytes_of(a).index(b"Darkroom 2.1") + 11

        def saved_meanwhile(photo_path, scratch, *rest, **kept):
            flipped(photo_path, software)           # another program's save of its Software, outside the picture
            return landed(photo_path, scratch, *rest, **kept)
        with mock.patch.object(field_values, "_landed", saved_meanwhile):
            added = self.tagged(a, "Places/Skerry")
        self.assertEqual((0, 1), (added.changed, len(added.errors)), added.message())
        self.assertIn(field_values.CHANGED_MEANWHILE, added.message())
        self.assertEqual(b"Darkroom 2.0", bytes_of(a)[software - 11:software + 1], "the other program's save was lost")
        self.assertNotIn("Places/Skerry", keywords_of(a))
        self.assertFalse(os.path.exists(in_place.scratch_of(a)), "a file was left beside the photo")

    def test_a_tiff_whose_strips_cannot_be_found_is_refused_and_kept_as_it_was(self):
        data = bytearray(a_tiff())
        first = struct.unpack("<I", data[4:8])[0]
        offsets = next(at for at in range(first + 2, first + 2 + 12 * struct.unpack("<H", data[first:first + 2])[0], 12)
                       if struct.unpack("<H", data[at:at + 2])[0] == 0x0111)
        data[offsets:offsets + 2] = struct.pack("<H", 0x0118)      # StripOffsets renamed: no strip is found
        a = self.laid("Stack.tif", bytes(data))
        self.assertIsNone(containers.picture_of(io.BytesIO(bytes(data))))
        before, row = bytes_of(a), self.row_of(a)
        self.assert_refused(self.tagged(a, "Places/Stack"), in_place.NOT_REWRITTEN, a, before, row)

    def test_a_turn_gives_ifd0_its_orientation(self):
        a = self.laid("Reef.tif")
        before = bytes_of(a)
        self.assertNotIn(0x0112, pages_of(before)[0][1])
        with no_exiftool():
            turned = photo_actions.rotate(self.library, a, "right", self.fields())
        self.assertEqual((True, 1), (turned.ok, turned.changed), turned.message())
        self.assertEqual(6, read_by_exiftool(a, ["EXIF:Orientation"])["EXIF:Orientation"])
        self.assert_written_in_place(before, a)

    def test_a_bake_of_forty_faces_is_written_whole(self):
        a = self.laid("Quay.tif")
        before, held = bytes_of(a), baked_files.record(faces=40)
        with no_exiftool():
            self.fields().write(a, baked_files.values_of(held))
        self.assertGreater(len(pages_of(bytes_of(a))[0][1][700][2]), 1 << 16, "the packet is not over a segment's 64 KB")
        found = baked_files.held(a)
        self.assertIsInstance(found, bake.Bake, found)
        self.assertEqual(40, len(found.faces))
        self.assert_written_in_place(before, a)

    def test_a_save_does_not_grow_the_file(self):
        a = self.laid("Inlet.tif")
        captioned = field_names.caption_fields(CAPTION)
        with no_exiftool():
            self.fields().write(a, captioned)
            first = bytes_of(a)
            self.fields().write(a, captioned)
            self.assertEqual(first, bytes_of(a), "a second identical write changed a byte")
            self.fields().write(a, field_names.caption_fields("Wind over the bay"))
        shorter = bytes_of(a)
        self.assertEqual("Wind over the bay", read_by_exiftool(a, ["EXIF:ImageDescription"])["EXIF:ImageDescription"])
        self.assertEqual(len(first), len(shorter), "a shorter caption grew the file")
        self.assertEqual(pages_of(first)[0][0], pages_of(shorter)[0][0], "IFD0 was laid anew")
        order_at = pages_of(first)[0][0] + 2
        entries = {struct.unpack("<H", data[at:at + 2])[0]: data[at + 8:at + 12] for data in (first,)
                   for at in range(order_at, order_at + 12 * len(pages_of(first)[0][1]), 12)}
        now = {struct.unpack("<H", shorter[at:at + 2])[0]: shorter[at + 8:at + 12]
               for at in range(order_at, order_at + 12 * len(pages_of(shorter)[0][1]), 12)}
        self.assertEqual(entries[0x010E], now[0x010E], "the shorter caption was not laid where the old one lay")

    def test_a_caption_of_three_letters_cleared_leaves_no_copy_in_the_file(self):
        a = self.laid("Elm.tif", a_tiff(extra=[(0x010E, 2, b"Ash" + bytes(1))]))     # as another program wrote it
        for caption in ("Elm", ""):
            starts = []
            held = keywords_of(a)
            with no_exiftool(starts):
                saved = tagging.save_photo(self.library, a, TITLE, held, None, self.fields(), "",
                                           base=self.base(a), caption=caption)
            self.assertEqual((True, 1, []), (saved.ok, saved.changed, starts), saved.message())
        self.assertEqual({name: None for name in CAPTION_FIELDS}, read_by_exiftool(a, CAPTION_FIELDS), "a copy of the caption left")
        self.assertEqual([0, 0], [bytes_of(a).count(text) for text in (b"Elm", "Elm".encode("utf-16-le"))],
                         "the cleared caption's text is left in the file")
        self.assert_row_follows_the_file(a)

    def test_the_daily_review_holds_a_written_tiff_to_its_strips_crc(self):
        a, b = self.laid("Strand.tif"), self.laid("Machair.tif")
        added = self.tagged(a, "Places/Strand")
        more = self.tagged(b, "Places/Strand")
        self.assertEqual((1, 1, [], []), (added.changed, more.changed, added.errors, more.errors))
        owed = {each.write.path: each.write for each in write_audit.owed(self.library)}
        for path in (a, b):
            data = bytes_of(path)
            self.assertEqual(zlib_of(data), owed[paths.stored(path)].picture_crc,
                             "the write's picture check did not read the TIFF's strips")
        start, end = strips_of(bytes_of(b))[1]
        flipped(b, (start + end) // 2)          # a byte of its second strip flipped after the write
        found = picture_scrub.review(self.library)
        self.assertEqual((2, 2, 1, 1), tuple(found.details[name] for name in ("owed", "reviewed", "ok", "damaged")))
        self.assertEqual([write_audit.OK, write_audit.DAMAGED],
                         [write_audit.last_review(self.library, path).result for path in (a, b)])


def zlib_of(data):
    """The CRC32 of the strips of the TIFF `data`, in their order, as the picture check makes it."""
    crc = 0
    for start, end in strips_of(data):
        crc = zlib.crc32(data[start:end], crc)
    return crc


if __name__ == "__main__":
    unittest.main()
