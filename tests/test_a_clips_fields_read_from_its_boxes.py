"""A clip's fields read by the library from its boxes (tagpup.files.clip_fields, C1 of docs/plans/own-metadata-library.md;
the index's and a save's read since cut 1b: each class of the libraries' clips read through it,
tests/test_an_index_reads_a_clips_fields_from_its_boxes.py), each answered as the real ExifTool's read answers it
(exiftool_read: every field of the reader's ExifTool answers, the same value, nothing ExifTool does not answer, nothing
unread; its Windows Tags too; the file not written):

* Shapes one live clip or more holds, each read as ExifTool reads it: a packet with no xpacket wrapper (53 live, #3843),
  a udta/meta holding two item lists (1 live, #3844: the later's title), headers of zeros (6 live), Apple's keys in
  eng-US beside a udta location in the default language (Apple's keys 13 live, a location 7); and a title in
  udta's (c)nam, as ffmpeg titles a .mov (0 live; a save of one was refused 409 'changed on disk' when the
  reader left it unread), alone and before an item list's.
* A clip cut short in a box, and a box that does not fit in its parent (an item list's item, a keys box's key, an
  item's data atom): what lies before is read, and a sentence says what was not.
* A share that stops answering mid-read: no Held, the bounded read away within its wait; a read that fails raises.
* A clip over 4 GB (3 live): read by its headers, its mdat never read.
* The camera's fields (C1 cut 2a): each of the 12 classes built back (tests/clip_layouts.py) read
  key for key as ExifTool reads its QuickTime Make and Model and its EXIF (CNTH in udta 920 live, in Canon's moov/uuid
  25, MVTG 42; Apple's keys 721, udta's (c)mak 3, Canon's manu 25; Android's keys 527, its AndroidMake and AndroidModel); and
  fictional clips holding what no class's capture does: a CNTH whose JPEG's EXIF holds a lens, a lens maker and a
  Rating, bytes after its CNDA that are no boxes (#3847), an MVTG's bare IFD pointing at an Exif IFD, a udta
  (c)mak in the default language beside Apple's eng-US make; two camera boxes, and a CNTH holding no JPEG (0 live
  each), refused, saying so.
Fictional throughout.
"""
import hashlib
import os
import struct
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import clip_layouts  # noqa: E402
import test_file_journal  # noqa: E402

from tagpup.core import fields, paths  # noqa: E402
from tagpup.files import clip_fields, containers, shares  # noqa: E402
from tests import oracle  # noqa: E402

EXIFTOOL = test_file_journal.EXIFTOOL
#: The fields of the reader's a scan records (fields.METADATA_FIELDS): XMP's and the QuickTime and Composite ones.
WANTED = [field for field in fields.METADATA_FIELDS if field.startswith("XMP")] + [
    "QuickTime:CreateDate", "QuickTime:Title", "QuickTime:CreationDate", "QuickTime:LensModel",
    "Composite:GPSLatitude", "Composite:GPSLongitude"]
KEYS = {fields.read_key(field) for field in WANTED + [fields.CLIP_CATEGORY]}
KEYWORD = "People/Rowan Thackeray"
TITLE = "Lakeside picnic"
#: A location in the default language (udta's), and Apple's eng-US copy of another (its keys').
HERE, THERE = "+47.6062-122.3321+056.000/", "+40.7128-074.0060+010.000/"
ENG, US = 0x15C7, b"US"


def box(kind, payload=b""):
    raw = kind.encode("latin-1") if isinstance(kind, str) else kind
    return struct.pack(">I", 8 + len(payload)) + raw + payload


def full(kind, payload):
    return box(kind, bytes(4) + payload)


def data(text, country=b"\0\0", language=0):
    return box("data", struct.pack(">I", 1) + country + struct.pack(">H", language) + text.encode("utf-8"))


def mvhd(seconds=3786000000):
    return full("mvhd", struct.pack(">II", seconds, seconds) + bytes(92))


def hdlr(handler):
    """A handler box: its version and flags, 4 bytes before its type, the type, 12 bytes after."""
    return full("hdlr", bytes(4) + handler + bytes(12))


def track(seconds=3786000000):
    return box("trak", full("tkhd", struct.pack(">II", seconds, seconds) + bytes(72))
               + box("mdia", full("mdhd", struct.pack(">II", seconds, seconds) + bytes(12))
                     + hdlr(b"vide")))


def titled(*titles):
    """A udta/meta (mdir) holding an item list with a (c)nam of each of `titles`, or (a list) an item list each."""
    lists = [box("ilst", box("\xa9nam", data(text))) for text in titles]
    return box("meta", bytes(4) + hdlr(b"mdir") + b"".join(lists))


def keys_meta(*pairs):
    """moov/meta in QuickTime's form: an mdta handler, its keys and their numbered items, each Apple's eng-US."""
    keys = full("keys", struct.pack(">I", len(pairs)) + b"".join(box("mdta", name.encode("ascii")) for name, _ in pairs))
    items = b"".join(box(struct.pack(">I", at + 1), data(value, US, ENG)) for at, (_, value) in enumerate(pairs))
    return box("meta", hdlr(b"mdta") + keys + box("ilst", items))


def packet(wrapped=True):
    body = ("<x:xmpmeta xmlns:x='adobe:ns:meta/'><rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>"
            "<rdf:Description rdf:about='' xmlns:dc='http://purl.org/dc/elements/1.1/'><dc:subject><rdf:Bag><rdf:li>"
            + KEYWORD + "</rdf:li></rdf:Bag></dc:subject></rdf:Description></rdf:RDF></x:xmpmeta>")
    if wrapped:
        body = ("<?xpacket begin='" + chr(0xFEFF) + "' id='W5M0MpCehiHzreSzNTczkc9d'?>\n" + body + "\n" + " " * 64
                + "<?xpacket end='w'?>")
    return body.encode("utf-8")


def clip(udta=b"", moov_meta=b"", seconds=3786000000, xmp=True, wrapped=True):
    """An .mp4 as a camera writes one: moov first, then mdat, then the XMP box."""
    return (box("ftyp", b"mp42\0\0\0\0isommp42")
            + box("moov", mvhd(seconds) + track(seconds) + (box("udta", udta) if udta else b"") + moov_meta)
            + box("mdat", bytes(64)) + (box("uuid", containers.XMP_UUID + packet(wrapped)) if xmp else b""))


#: The camera's fields a scan records (fields.METADATA_FIELDS): QuickTime's make and model and the EXIF.
CAMERA = list(clip_fields.CAMERA_EXIF) + ["QuickTime:Make", "QuickTime:Model", "QuickTime:AndroidMake",
                                          "QuickTime:AndroidModel"]


def ifd(entries, start, order="<"):
    """An IFD at `start` of its block, its values after its table: [(tag, type, value bytes)] in tag order, a value
    of four bytes or fewer in its entry. Answers (its bytes, the end of its values)."""
    table_end = start + 2 + 12 * len(entries) + 4
    table, values = struct.pack(order + "H", len(entries)), b""
    for tag, kind, value in entries:
        count = len(value) // {2: 1, 3: 2, 4: 4}[kind]
        if len(value) <= 4:
            table += struct.pack(order + "HHI", tag, kind, count) + value.ljust(4, b"\0")
        else:
            table += struct.pack(order + "HHII", tag, kind, count, table_end + len(values))
            values += value + b"\0" * (len(value) % 2)
    return table + bytes(4) + values, table_end + len(values)


def camera_ifds(start, order="<"):
    """IFD0 (Make, Model, a Rating, its pointer at the Exif IFD) and the Exif IFD (both dates, a lens and its maker)
    from `start`: a fictional camera's."""
    text = lambda value: value.encode("ascii") + b"\0"  # noqa: E731
    exif_at = start + 2 + 12 * 4 + 4 + len(text("Kestrel Optics")) + 1 + len(text("Kestrel K-20 Mark II")) + 1
    first, end = ifd([(0x010F, 2, text("Kestrel Optics")), (0x0110, 2, text("Kestrel K-20 Mark II")),
                      (0x4746, 3, struct.pack(order + "H", 4)), (0x8769, 4, struct.pack(order + "I", exif_at))],
                     start, order)
    assert end + (end % 2) - start == len(first) and start + len(first) == exif_at, (end, exif_at)
    second, _ = ifd([(0x9003, 2, text("2019:06:01 12:00:00")), (0x9004, 2, text("2019:06:01 12:00:05")),
                     (0xA433, 2, text("Kestrel Optics")), (0xA434, 2, text("KO 18-55mm f/3.5"))], exif_at, order)
    return first + second


def thumbnail(exif=True):
    """A camera's thumbnail JPEG as a CNDA holds one: its EXIF segment, then its segments' markers and lengths (zero
    bodies) and its end, as the classes' captures are (tests/clip_layouts.py)."""
    block = b"Exif\0\0II*\0" + struct.pack("<I", 8) + camera_ifds(8)
    segments = (struct.pack(">BBH", 0xFF, 0xE1, 2 + len(block)) + block if exif else b"")
    for marker, length in ((0xDB, 67), (0xC0, 17), (0xC4, 31), (0xDA, 12)):
        segments += struct.pack(">BBH", 0xFF, marker, length) + bytes(length - 2)
    return b"\xff\xd8" + segments + bytes(64) + b"\xff\xd9"


def exiftool_read(clips, wanted):
    """{paths.key(path): ExifTool's row} of each of `clips`, asked `wanted` as the index asked ExifTool before C1 cut 1b
    (with the file's type, as ExifTool's read arm asked it): the oracle the library's read is held to."""
    with oracle.session(config_file=oracle.config_path()) as et:
        rows = et.get_tags(clips, tags=list(wanted) + ["File:MIMEType"])
    return {paths.key(row["SourceFile"]): row for row in rows}


def camera_row(path):
    return clip_fields.row(held_of(path), CAMERA)


def held_of(path):
    with open(path, "rb") as handle:
        return clip_fields.read(handle, containers.read(handle))


class AClipsFieldsReadFromItsBoxes(test_file_journal.FilesCase):

    def laid(self, name, content):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as handle:
            handle.write(content)
        return path

    def assert_read_as_exiftool_reads(self, clips):
        """Each of `clips` read by the library as ExifTool reads it; {path: the library's row} answered."""
        theirs = exiftool_read(clips, WANTED + [fields.CLIP_CATEGORY])
        rows = {}
        for path in clips:
            before = _digest(path)
            held = held_of(path)
            row = clip_fields.row(held, WANTED + [fields.CLIP_CATEGORY])
            name = os.path.basename(path)
            self.assertEqual({key: value for key, value in theirs[paths.key(path)].items() if key in KEYS}, row, name)
            self.assertEqual((), held.unread, name)
            self.assertEqual(before, _digest(path), "nothing written: " + name)
            rows[path] = row
        return rows

    def test_the_shapes_live_clips_hold_read_as_exiftool_reads_them(self):
        udta_here = box("\xa9xyz", struct.pack(">HH", len(HERE), ENG) + HERE.encode("ascii"))
        udta_title = box("\xa9nam", struct.pack(">HH", len("Slipway at dusk"), 0) + b"Slipway at dusk")
        made = {
            "unwrapped.mp4": clip(titled(TITLE), wrapped=False),
            "two item lists.mp4": clip(titled("Harbour walk", TITLE)),
            "zero headers.mp4": clip(titled(TITLE), seconds=0),
            "apple keys.mov": clip(udta_here + titled(TITLE), keys_meta(
                ("com.apple.quicktime.location.ISO6709", THERE),
                ("com.apple.quicktime.creationdate", "2019-06-01T12:00:00-0500"))),
            "udta title.mov": clip(udta_title),
            "udta title and an item list.mov": clip(udta_title + titled(TITLE)),
        }
        rows = self.assert_read_as_exiftool_reads([self.laid(name, content) for name, content in made.items()])
        by_name = {os.path.basename(path): row for path, row in rows.items()}
        self.assertEqual(KEYWORD, by_name["unwrapped.mp4"]["XMP:Subject"])
        self.assertEqual(TITLE, by_name["two item lists.mp4"]["QuickTime:Title"], "the later item list's title")
        self.assertEqual("0000:00:00 00:00:00", by_name["zero headers.mp4"]["QuickTime:CreateDate"])
        self.assertEqual("Slipway at dusk", by_name["udta title.mov"]["QuickTime:Title"], "udta's own (c)nam")
        apple = by_name["apple keys.mov"]
        self.assertEqual((47.6062, -122.3321), (apple["Composite:GPSLatitude"], apple["Composite:GPSLongitude"]),
                         "udta's location, in the default language, over the keys' eng-US one")
        self.assertEqual("2019:06:01 12:00:00-05:00", apple["QuickTime:CreationDate"],
                         "an eng-US copy alone makes the plain tag")

    def test_each_class_and_each_camera_box_reads_the_cameras_fields_as_exiftool_reads_them(self):
        made = {self.laid(file, content): name for file, content, name in clip_layouts.clips()}
        mvtg = box("MVTG", bytes(clip_fields.MVTG_IFD) + camera_ifds(0))
        eng_us = keys_meta(("com.apple.quicktime.make", "Kestrel Optics"), ("com.apple.quicktime.model", "K-20"))
        mak = box("\xa9mak", struct.pack(">HH", len("Heron"), ENG) + b"Heron")
        made.update({self.laid(name, content): name for name, content in {
            "cnth.mov": clip(box("CNTH", box("CNDA", thumbnail()) + b"\x01not a box at all")),
            "canon uuid.mp4": clip(box("manu", bytes(4) + struct.pack(">H", ENG) + b"Kestrel\0"), box("uuid", (
                clip_fields.CANON_UUID + box("CNTH", box("CNDA", thumbnail()))))),
            "mvtg.mov": clip(mvtg),
            "apple keys and udta make.mov": clip(mak + titled(TITLE), eng_us),
        }.items()})
        theirs = exiftool_read(list(made), CAMERA)
        mine = {}
        for path, name in made.items():
            mine[name] = camera_row(path)
            self.assertEqual({key: value for key, value in theirs[paths.key(path)].items() if key in CAMERA},
                             mine[name], name)
        for name in ("qt, CNTH, moov first", "mp4, CNTH in moov/uuid, moov first", "qt, MVTG, moov first"):
            self.assertTrue({"EXIF:Make", "EXIF:Model", "EXIF:DateTimeOriginal", "EXIF:CreateDate"} <= set(mine[name]),
                            name)
        self.assertIn("QuickTime:Make", mine["qt, Apple keys, moov last"])
        self.assertIn("QuickTime:Make", mine["mp4, CNTH in moov/uuid, moov first"], "Canon's manu")
        self.assertEqual({"QuickTime:AndroidMake", "QuickTime:AndroidModel"}, set(mine["mp4, Android keys, moov last"]),
                         "an Android phone's keys are ExifTool's AndroidMake and AndroidModel, no QuickTime:Make")
        self.assertEqual({}, mine["mp4, Android keys, moov first"], "its capture's keys name no camera")
        camera = {"EXIF:Make": "Kestrel Optics", "EXIF:Model": "Kestrel K-20 Mark II", "EXIF:Rating": 4,
                  "EXIF:DateTimeOriginal": "2019:06:01 12:00:00", "EXIF:CreateDate": "2019:06:01 12:00:05",
                  "EXIF:LensMake": "Kestrel Optics", "EXIF:LensModel": "KO 18-55mm f/3.5"}
        self.assertEqual(camera, mine["cnth.mov"], "the first CNDA, the bytes after it not read (#3847)")
        self.assertEqual(dict(camera, **{"QuickTime:Make": "Kestrel"}), mine["canon uuid.mp4"])
        self.assertEqual(camera, mine["mvtg.mov"], "a bare IFD, its offsets from its start")
        self.assertEqual({"QuickTime:Make": "Heron", "QuickTime:Model": "K-20"}, mine["apple keys and udta make.mov"],
                         "udta's make in the default language over the keys' eng-US one; the model the keys' alone")
        # A CNTH holding no JPEG (0 live): refused, saying so.
        empty = held_of(self.laid("no thumbnail.mov", clip(box("CNTH", box("CNDA", b"not a picture")))))
        self.assertEqual(clip_fields.NO_THUMBNAIL, clip_fields.row(empty, ["EXIF:Make"]).reason)

    def test_a_clip_cut_short_or_holding_a_box_that_does_not_fit_reads_what_lies_before_and_says_the_rest(self):
        whole = clip(titled(TITLE))
        cut = held_of(self.laid("cut.mp4", whole[:-40]))
        self.assertEqual({"QuickTime:Title": TITLE}, clip_fields.row(cut, ["QuickTime:Title", "XMP:Subject"]))
        self.assertEqual([clip_fields.CUT % (whole.rindex(b"uuid") - 4, "truncated")], list(cut.unread))
        # An item list whose second item claims more bytes than the list holds.
        broken = box("meta", bytes(4) + hdlr(b"mdir") + box("ilst", box("\xa9nam", data(TITLE))
                                                             + struct.pack(">I", 64) + b"\xa9day"))
        held = held_of(self.laid("broken.mp4", clip(broken)))
        self.assertEqual({"QuickTime:Title": TITLE, "XMP:Subject": KEYWORD},
                         clip_fields.row(held, ["QuickTime:Title", "XMP:Subject"]))
        self.assertEqual([clip_fields.NOT_FIT % "moov/udta/meta"], list(held.unread))
        with self.assertRaises(ValueError):
            clip_fields.row(held, ["IPTC:ObjectName"])
        # A title item whose second data atom claims more bytes than the item holds, and a keys box whose second key
        # does: the first of each read, and each meta said.
        torn_item = box("meta", bytes(4) + hdlr(b"mdir") + box("ilst", box("\xa9nam", data(TITLE)
                                                                          + struct.pack(">I", 64) + b"data")))
        name = b"com.apple.quicktime.camera.lens_model"
        torn_keys = box("meta", hdlr(b"mdta") + full("keys", struct.pack(">I", 2) + box("mdta", name)
                                                     + struct.pack(">I", 64) + b"mdta")
                        + box("ilst", box(struct.pack(">I", 1), data("Back camera"))))
        held = held_of(self.laid("torn.mp4", clip(torn_item, moov_meta=torn_keys)))
        self.assertEqual({"QuickTime:Title": TITLE, "QuickTime:LensModel": "Back camera"},
                         clip_fields.row(held, ["QuickTime:Title", "QuickTime:LensModel"]))
        self.assertEqual(sorted([clip_fields.NOT_FIT % "moov/udta/meta", clip_fields.NOT_FIT % "moov/meta"]),
                         sorted(held.unread))
        # A free box of spaces in the item list (9 live), as a clear leaves one too: no item, nothing unread.
        padded = box("meta", bytes(4) + hdlr(b"mdir") + box("ilst", box("\xa9nam", data(TITLE))
                                                             + box("free", b" " * 333)))
        held = held_of(self.laid("padded.mp4", clip(padded)))
        self.assertEqual({"QuickTime:Title": TITLE}, clip_fields.row(held, ["QuickTime:Title"]))
        self.assertEqual(((), ["\xa9nam"]), (held.unread, [item.name for item in held.items]))

    def test_a_share_that_stops_answering_mid_read_decides_nothing(self):
        path = self.laid("on a share.mp4", clip(titled(TITLE)))
        with open(path, "rb") as handle:
            layout = containers.read(handle)
            release = threading.Event()
            self.addCleanup(release.set)
            shares.forget()
            self.addCleanup(shares.forget)
            real = handle.read

            def hung(count=-1):
                release.wait(5)
                raise OSError("the specified network name is no longer available")
            with mock.patch.object(handle, "read", hung):
                state, found = shares.bounded(path, lambda: clip_fields.read(handle, layout), 0.3,
                                              waited_behind=False)
            self.assertEqual(("away", None), (state, found))
            release.set()

            def dropped(count=-1):
                raise OSError("the specified network name is no longer available")
            handle.read = dropped
            with self.assertRaises(OSError):
                clip_fields.read(handle, layout)
            handle.read = real

    def test_a_clip_over_4_gb_is_read_by_its_headers_and_never_its_mdat(self):
        head = box("ftyp", b"mp42\0\0\0\0isommp42")
        body = 5 << 30
        mdat = struct.pack(">I", 1) + b"mdat" + struct.pack(">Q", 16 + body)
        tail = box("moov", mvhd() + track() + box("udta", titled(TITLE))) + box("uuid", containers.XMP_UUID + packet())
        sparse = _Sparse(head + mdat, body, tail)
        held = clip_fields.read(sparse, containers.read(sparse))
        self.assertEqual({"QuickTime:Title": TITLE, "XMP:Subject": KEYWORD},
                         clip_fields.row(held, ["QuickTime:Title", "XMP:Subject"]))
        self.assertLessEqual(sparse.in_mdat, 16, "a box header's peek, never mdat's bytes")


def _digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class _Sparse:
    """A file of `head`, then `body` bytes of mdat no read may take, then `tail`: the bytes read inside mdat counted."""

    def __init__(self, head, body, tail):
        self.head, self.body, self.tail, self.at, self.in_mdat = head, body, tail, 0, 0

    def seek(self, offset, whence=0):
        self.at = offset if whence == 0 else len(self.head) + self.body + len(self.tail) + offset
        return self.at

    def read(self, count):
        out = b""
        while count > 0:
            if self.at < len(self.head):
                part = self.head[self.at:self.at + count]
            elif self.at < len(self.head) + self.body:
                part = bytes(min(count, len(self.head) + self.body - self.at))
                self.in_mdat += len(part)
            else:
                part = self.tail[self.at - len(self.head) - self.body:][:count]
                if not part:
                    break
            out, self.at, count = out + part, self.at + len(part), count - len(part)
        return out


if __name__ == "__main__":
    unittest.main()
