"""The clip layouts captured from the live libraries (tests/fixtures/clip_layouts.json, built back by
tests/clip_layouts.py: one real clip of each class of the libraries' clips, the corpus the library's own clip reader
is held to against ExifTool, C1 of docs/plans/own-metadata-library.md) hold no value of a clip: every word left is a
box, a brand, a handler's or a key's name, every text value is masked (x for a letter), no position, no address, no
path, and the file stays small; and every date they hold is one a reader can parse (#3848). Fictional throughout:
the masks are the capture's, never a person's.
"""
import datetime
import os
import re
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import clip_layouts  # noqa: E402

from tagpup.files import containers  # noqa: E402

#: The file stays small: a class is its layout and its metadata boxes, never a picture.
MOST_BYTES = 100 * 1024
XMP = containers.XMP_UUID.hex()
#: A QuickTime header's times count seconds from here.
QUICKTIME_EPOCH = datetime.datetime(1904, 1, 1)
#: The words a box may hold as they are: box types, brands, handler names, the camera makers' class-level strings, the
#: names of Windows' Xtra properties and of Apple's and Android's keys.
WORDS = (
    "CNCV CNDM CNTH CNDA FFMV MVTG Xtra ftyp hdlr iods manu modl mdhd mvhd tapt tkhd udta urat uuid meta ilst keys "
    "data free mdir mdta name isom iso avc mp qt CAEP mhlr soun vide appl Core Media Audio Video Metadata Mainconcept "
    "Handler Handle Sound Meta Canon AVC MP FUJIFILM STREAM Exif Category EncodingTime MediaClassPrimaryID "
    "MediaClassSecondaryID com apple android quicktime make model manufacturer software version creationdate camera "
    "capture identifier framereadouttimeinmicroseconds rating user artwork montage clef prof enof").split()
#: A run of letters left: those words (after a size byte that reads as a letter), or a mask.
WORD_OK = re.compile(r"[A-Za-z]?(?:%s|[xX]+)+" % "|".join(sorted(WORDS, key=len, reverse=True)))
NAMESPACES = ("http://ns.adobe.com/", "http://purl.org/dc/elements/1.1/", "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
              "adobe:ns:meta/")
#: The XMP attributes kept as written: the packet's wrapper, the toolkit and a language, never a value of the clip.
KEPT = {"begin": re.compile("﻿|\xef\xbb\xbf|"), "end": re.compile("[rw]"), "id": re.compile("W5M0MpCehiHzreSzNTczkc9d"),
        "rdf:parseType": re.compile("Resource"), "xml:lang": re.compile("x-default"),
        "x:xmptk": re.compile(r"Adobe XMP Core [0-9.]+-c[0-9]+ [0-9.]+, [0-9/:-]+ *|XMP Core [0-9.]+")}
ATTRIBUTE = re.compile(r"\s([\w:.-]+)\s*=\s*(['\"])(.*?)\2", re.S)
#: A position (ISO 6709, or a decimal of four places or more) with a digit not 0: the capture zeroes every one.
POSITION = re.compile(r"[+-]\d{1,3}\.\d+[+-]\d{1,3}\.\d+|\d{1,3}\.\d{4,}")
ADDRESS = re.compile(r"[\w.%+-]+@[\w-]+\.[\w.-]+|://|www\.")
#: A drive, a share, or a backslash that is not a size of 92 bytes read as a letter before a box's type.
PATH = re.compile(r"[A-Za-z]:[\\/]|\\(?!(?:%s))" % "|".join(word for word in WORDS if len(word) == 4))


def found_in(name, box):
    """What of the scan's patterns `box`'s bytes hold: [(the class, the box, what), ...], no value said."""
    data = clip_layouts.captured(box)
    text = data.decode("latin-1")
    found = []
    if box.get("uuid") == XMP:
        for match in ATTRIBUTE.finditer(text):
            key, value = match.group(1), match.group(3)
            if key.startswith("xmlns"):
                if not value.startswith(NAMESPACES):
                    found.append((name, "XMP", "a namespace no standard one"))
            elif key in KEPT:
                if not KEPT[key].fullmatch(value):
                    found.append((name, "XMP", "a kept attribute's value " + key))
            else:
                found.extend((name, "XMP", what) for what in _value(value))
        for match in re.finditer(r">([^<]+)<", text):
            found.extend((name, "XMP", what) for what in _value(match.group(1)))
        # The namespaces and the kept attributes are checked above; every value stays for the patterns below.
        text = ATTRIBUTE.sub(lambda match: " " if match.group(1).startswith("xmlns") or match.group(1) in KEPT
                             else match.group(0), text)
    else:
        utf16 = re.findall(rb"(?:[\x20-\x7e]\x00){4,}", data)
        for run in re.findall(r"[A-Za-z]{4,}", text + " " + " ".join(run[::2].decode("latin-1") for run in utf16)):
            if not WORD_OK.fullmatch(run):
                found.append((name, box["type"], "a word"))
    for pattern, what in ((POSITION, "a position"), (ADDRESS, "an address"), (PATH, "a path")):
        for run in re.findall(r"[\x20-\x7e]{4,}", text):
            if any(pattern is not POSITION or set(match.group(0)) - set("+-./0") for match in pattern.finditer(run)):
                found.append((name, box["type"], what))
    return found


def _value(value):
    said = []
    if any(not set(run) <= set("xX") for run in re.findall(r"[A-Za-z]{4,}", value)):
        said.append("a word in a value")
    if "/" in value or "\\" in value:
        said.append("a slash in a value")
    return said


class TheClipLayoutsHoldNoValueOfAClip(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.classes = clip_layouts.classes()

    def test_every_date_a_class_holds_is_the_one_a_reader_can_parse(self):
        """#3848: a masked date is a valid one (2019-06-01 12:00:00, a zone a person could be in), so the clip reader
        built against the corpus reads the dates it will meet: text dates, EXIF dates, the QuickTime header times
        (seconds since 1904), an XMP language, and a tapt's child boxes."""
        seen = {"text": 0, "exif": 0, "header": 0, "lang": 0, "tapt": 0}
        for name, held in self.classes.items():
            for box in held["boxes"]:
                if box["spans"] is None:
                    continue
                data = clip_layouts.captured(box)
                for match in re.finditer(rb"\d{4}-\d\d-\d\d(?:T\d\d:\d\d:\d\d(Z|[-+]\d\d:?\d\d)?)?", data):
                    when = datetime.datetime.fromisoformat(match.group(0).decode().replace("Z", "+00:00"))
                    self.assertEqual((2019, 6, 1), (when.year, when.month, when.day), name)
                    self.assertEqual((12, 0, 0) if len(match.group(0)) > 10 else (0, 0, 0),
                                     (when.hour, when.minute, when.second), name)
                    if when.utcoffset() is not None:
                        self.assertLess(abs(when.utcoffset()), datetime.timedelta(hours=15), name)
                    seen["text"] += 1
                for match in re.finditer(rb"\d{4}:\d\d:\d\d \d\d:\d\d:\d\d", data):
                    when = datetime.datetime.strptime(match.group(0).decode(), "%Y:%m:%d %H:%M:%S")
                    self.assertEqual(datetime.datetime(2019, 6, 1, 12), when, name)
                    seen["exif"] += 1
                if box["type"] in ("mvhd", "tkhd", "mdhd"):
                    self.assertEqual(0, data[8], name)
                    for at in (12, 16):
                        taken = QUICKTIME_EPOCH + datetime.timedelta(seconds=struct.unpack(">I", data[at:at + 4])[0])
                        self.assertEqual(datetime.datetime(2019, 6, 1, 12), taken, name)
                        seen["header"] += 1
                for match in re.finditer(rb'xml:lang="([^"]*)"', data):
                    self.assertEqual(b"x-default", match.group(1), name)
                    seen["lang"] += 1
                if box["type"] == "tapt":
                    self.assertEqual([b"clef", b"prof", b"enof"], [data[at + 4:at + 8] for at in (8, 28, 48)], name)
                    seen["tapt"] += 1
        self.assertTrue(all(seen.values()), seen)

    def test_the_layouts_hold_no_value_of_a_clip_and_stay_small(self):
        self.assertLess(os.path.getsize(clip_layouts.FIXTURE), MOST_BYTES)
        found, scanned = [], 0
        for name, held in self.classes.items():
            for box in held["boxes"]:
                if box["spans"] is not None:
                    scanned += 1
                    found.extend(found_in(name, box))
        self.assertGreater(scanned, 100)
        self.assertEqual([], found)


if __name__ == "__main__":
    unittest.main()
