"""The fields TagPup owns in a JPEG's EXIF block and a PNG's eXIf, read and edited in place (docs/PLAN_OWN_METADATA.md,
M3; P1 cut 2a).

Pure: the EXIF segment's body (the bytes after its length field: "Exif\\0\\0" and the TIFF block) in, the same out; no
file. The layout of the TIFF block is `containers.exif_tiff`'s, its MakerNote's classes `containers.maker_note`'s.

`read(body)` is {name: value} of the owned fields the block holds (FIELDS: text, Orientation an int, the XMP packet
IFD0 holds its bytes), as the editor reads them; `held(body)` is what a read of the photo answers of FIELDS and of READ, as ExifTool reads each. `edit(body,
changes)` sets each named field (None or '' clears it) and answers `containers.Edited`; every other byte stays where it was, and
the values of the other tags, the other IFDs, the MakerNote, IFD1 and its thumbnail, GPS and Interoperability, the
byte order, all keep their bytes and offsets. A value of the same length or shorter is written where it was (the rest
zeroed); a longer one goes after the last byte any IFD points at, into the slack, and its old bytes are zeroed. A new
tag takes a new entry, 12 bytes, in tag order: where the 12 bytes after the IFD's table are bytes nothing points at and
that are zeros (or the slack). IFD0's table or the Exif IFD's followed by data moves whole to where a new value would
go, its old bytes zeroed and the one pointer at it changed (`_table`): the TIFF header's offset of IFD0, IFD0's ExifOffset
entry (EXIF_IFD_POINTER) of the Exif IFD. Nothing else points at a table; its entries point at their values, counted
from the TIFF header, from wherever it lies (an Interoperability IFD's, a MakerNote's among them: none of their bytes
moves), and its next-IFD offset (IFD1, the thumbnail) moves with it. A block
with no Exif IFD given a date is given one by `grow` alone (_made: the 24 live PNGs' eXIf hold none, 0 JPEGs, counted
2026-12-06, as ExifTool's write makes one), its table and values in the room (_Room) and IFD0's ExifOffset entry made;
without `grow` it answers DoesNotFit, so a JPEG's patch leaves it to the rewrite, which makes it as a PNG's does (P1
cut 2a; J3c refused it, NO_EXIF_IFD, gone). A photo with no
EXIF segment is given `blank(names)`, edited (segment_edits._edited), an Exif IFD of no entries in it when the write
holds a date; it adds none of the tags ExifTool adds to an IFD it makes (XResolution, ExifVersion, ...): the block holds
what the write wrote.
The block keeps its length; a change that needs more than its slack answers `DoesNotFit` with the bytes it needs, and
only `grow=True` lets the block grow, at its end alone, after everything (never before the MakerNote's data or the
thumbnail). Bytes no IFD points at (the slack, a gap) are taken only beside a MakerNote whose every pointer lands
inside it (or none): a note that may point outside itself might point there, so beside one a new value or a moved
table goes past the block's old end alone, which needs `grow` (_Room). The bytes past the block's end are no more the
note's to keep than any rewrite already leaves them: a pointer of a note past its block lands in the segments after
it, which a grown XMP or IPTC segment moves as much. Of photo_index's 1,788 notes this covers (1,601 "not an IFD",
119 "outside", 68 "moved, the Canon footer wrong"; 0 in the other three libraries; every JPEG read 2026-12-06), none of
the 187 "outside" and "Canon footer wrong" has a pointer target that is a real structure (no FFD8 at any): Sony's
PreviewImage (0x2001) lands on no JPEG in 60 of 60 (57 inside the main image's own DHT/DQT segments, 3 past the file's
end), Casio's and Canon's offsets are wrapped negatives (0xFFFFFxxx) past the file's end, JVC's land in scan data and
run past it. A write that grows the block shifts only dangling targets; the library keeps a broken note's pointers as
they were, where ExifTool's rewrite re-points them (the plan: it never repairs).

Either answers `containers.Refusal`, a sentence, for a block it does not wholly understand: it never repairs one and never answers
bytes on doubt (an edit is walked again and read back, and every byte it changed is checked to be an owned one, before
it is answered). The rules and the counts behind them: docs/domains/files.md, "The EXIF block editor".
"""
import re
import struct
from dataclasses import dataclass

from tagpup.files import containers

#: name: (IFD, tag, kind). "text": TIFF ASCII (type 2), NUL-ended, written as UTF-8 as ExifTool writes it; "date" and
#: "digits" text of that shape; "ucs2": an XP tag, UCS-2 little-endian whatever the block's byte order, NUL-ended,
#: written as BYTE (type 1) as ExifTool writes it; "short": Orientation, SHORT (type 3); "packet": the XMP packet IFD0
#: holds (PACKET), its bytes as they are, BYTE (type 1) as every live one is, edited only where IFD0 holds one: the
#: library's write gives it the APP1 packet's changes (segment_edits._ifd0_packet), never clears one, and makes one only
#: in a TIFF's IFD0, whose one XMP it is (edit's `packet_made`, segment_edits._tiff_exif).
#: The name of the XMP packet the EXIF holds (tag 0x02BC, ApplicationNotes: Windows Live Photo Gallery writes one in
#: IFD0 beside the APP1 packet, 39 / 0 / 0 / 0 JPEGs, #3108), which `held` answers its bytes by (`packet`).
PACKET = "ApplicationNotes"
FIELDS = {
    "ImageDescription": ("ifd0", 0x010E, "text"),
    "Orientation": ("ifd0", 0x0112, "short"),
    "XPComment": ("ifd0", 0x9C9C, "ucs2"),
    "XPKeywords": ("ifd0", 0x9C9E, "ucs2"),
    "DateTimeOriginal": ("exif", 0x9003, "date"),
    "CreateDate": ("exif", 0x9004, "date"),
    "SubSecTime": ("exif", 0x9290, "digits"),
    "SubSecTimeOriginal": ("exif", 0x9291, "digits"),
    "SubSecTimeDigitized": ("exif", 0x9292, "digits"),
    PACKET: ("ifd0", 0x02BC, "packet"),
}
#: name: (tag, kind) of what `held` reads beside FIELDS, never edited: the camera and the lens (photo_meta's), and the
#: Rating. "camera": text whose trailing blanks ExifTool's read takes off (its Make and Model); the Rating a "short" as
#: Orientation is, one SHORT or LONG (every Rating of the libraries' JPEGs is one SHORT, counted 2026-11-29).
READ = {"Make": (0x010F, "camera"), "Model": (0x0110, "camera"), "LensMake": (0xA433, "text"),
        "LensModel": (0xA434, "text"), "Rating": (0x4746, "short")}
#: name: (the GPS IFD's tag of its reference, of its degrees, the reference's first letter that makes it negative): the
#: position `held` answers as ExifTool's Composite:GPSLatitude and GPSLongitude are made, signed decimal degrees.
GPS = {"GPSLatitude": (0x0001, 0x0002, "S"), "GPSLongitude": (0x0003, 0x0004, "W")}
#: The IFDs `held` reads a tag of FIELDS or READ from, wherever it lies in them (an IFD1 thumbnail's Make answers for a
#: photo whose IFD0 holds none, as ExifTool answers). The GPS IFD's tags are read from it alone (_gps).
_WALKED = ("ifd0", "exif", "interop", "ifd1")
#: {the IFDs, in _WALKED's order, a tag is held in: the one whose copy `held` answers}: the two pairs the libraries'
#: JPEGs hold (census of every header, 2026-11-29), each answered as ExifTool 13.59 answers it. IFD0's over a
#: thumbnail's in IFD1 (ExifTool's lowest priority): Orientation 3,351 / 13 / 0 / 0 JPEGs, Make and Model 119 / 0 / 0 /
#: 0. The Interoperability IFD's over the Exif IFD's (its walk reads it later, at equal priority): the dates, 1 / 0 /
#: 0 / 0.
_TWO_PLACES = {("ifd0", "ifd1"): "ifd0", ("exif", "interop"): "interop"}
#: Why `held` reads no block holding a tag in places _TWO_PLACES does not name.
HELD_TWICE = "Tag 0x%04X is held in %s: ExifTool's choice among its copies is no rule TagPup reads."
#: Perl's whitespace, which ExifTool takes off the end of a Make or a Model.
_BLANKS = " \t\n\r\f\v"
#: Why a block is neither edited nor read: its IFDs cannot be followed (_layout, containers.walk).
UNFOLLOWED = "Its EXIF block cannot be followed: an IFD or a value lies outside it, or an entry is of no TIFF type."
#: The types an owned tag is read in (each seen in the libraries' files), and the type it is written in.
_READ_TYPES = {"text": (2,), "date": (2,), "digits": (2,), "ucs2": (1, 2), "short": (3, 4), "packet": (1,)}
_WRITE_TYPE = {"text": 2, "date": 2, "digits": 2, "ucs2": 1, "short": 3, "packet": 1}
_IFD_NAMES = {"ifd0": "IFD0", "exif": "Exif"}
LIMIT = containers.MOST_BODY
#: The IFD0 entry that points at the Exif IFD (ExifOffset, LONG): the one entry an edit changes that is no field of
#: FIELDS, when the Exif IFD's table moves (_table), by the name _POINTER; `blank` lays one.
EXIF_IFD_POINTER = 0x8769
#: Where each name an edit places lies: FIELDS', and IFD0's pointer at the Exif IFD.
_POINTER = "ExifOffset"
_PLACED = {**{name: (where, tag) for name, (where, tag, _kind) in FIELDS.items()}, _POINTER: ("ifd0", EXIF_IFD_POINTER)}
#: The MakerNote classes (containers.maker_note) whose every pointer lands inside the note, as written or shifted:
#: beside such a note, a byte no IFD points at is free.
_CONTAINED = frozenset({"tiff-relative", "note-relative", "either", "own header", "no pointers",
                        "moved, the Canon footer says by how much", "moved, shift unknown"})
_SHAPES = {"date": re.compile(r"\d{4}:\d\d:\d\d \d\d:\d\d:\d\d\Z", re.ASCII),
           "digits": re.compile(r"\d+\Z", re.ASCII)}


@dataclass(frozen=True)
class DoesNotFit:
    """The change is understood but needs `needed` bytes more than the block's slack: `edit(..., grow=True)` makes it."""
    needed: int

    @property
    def reason(self):
        return "The change needs %d bytes more than the EXIF block's slack holds." % self.needed


class _Refused(Exception):
    pass


class _Fault(_Refused):
    """The block edit built does not read back as written: answered Refusal(fault=True)."""


def _overlaps(a, b, spans):
    return any(start < b and a < end for start, end, _owner in spans)


def _decoded(name, kind, entry, raw, order):
    if entry[1] not in _READ_TYPES[kind] or (kind == "short" and entry[2] != 1):
        raise _Refused("%s is stored as TIFF type %d, count %d: not a form TagPup reads." % (name, entry[1], entry[2]))
    if kind == "short":
        return struct.unpack(order + ("H" if entry[1] == 3 else "I"), raw[:2 if entry[1] == 3 else 4])[0]
    if kind == "packet":
        return raw
    if kind == "ucs2":
        # ExifTool's reading: UCS-2 little-endian, an odd last byte dropped, up to the first NUL character.
        return raw[:len(raw) // 2 * 2].decode("utf-16-le", "surrogatepass").split("\0")[0]
    return _text_read(raw)[0]


def _text_read(raw):
    """(a TIFF text as ExifTool reads one: up to its first NUL, UTF-8, a byte that is not UTF-8 read as "?"; whether a
    byte was so read). The one decoder of a TIFF text: an edit refuses a text read with a byte replaced (_Block)."""
    head = raw.split(b"\0")[0]
    text = head.decode("utf-8", "replace")
    return (text, False) if text.encode("utf-8") == head else (text.replace(chr(0xFFFD), "?"), True)


def _layout(body, reading=False, bare=None):
    """(the TIFF bytes of the EXIF segment's `body`, their containers.Tiff), for an edit and a read alike; raises
    _Refused for a body that is no EXIF segment's, or whose IFDs the walk cannot follow (UNFOLLOWED). `reading` (held)
    takes a block whose walk marked a thumbnail outside it (containers.Tiff.marks), as ExifTool reads one: the 7 / 0 / 0
    / 0 JPEGs holding one. `bare`: (the offset of IFD0, struct's byte order) of a `body` that is a bare IFD's bytes, no
    EXIF head and no TIFF header, its offsets counted from its start (held's)."""
    if bare is not None:
        tiff, layout = body, containers.walk(body, *bare)
    elif not body.startswith(containers.EXIF_HEAD):
        raise _Refused("The segment is not an EXIF segment.")
    else:
        tiff = body[len(containers.EXIF_HEAD):]
        layout = containers.exif_tiff(tiff)
    if layout is None or (not reading and (layout.marks or "ifd0" not in layout.named)):
        raise _Refused(UNFOLLOWED)
    return tiff, layout


class _Block:
    """An EXIF body read: its TIFF bytes and layout, the owned fields' entries and values, and whether bytes no IFD
    points at inside the block are free (`free`: False beside a MakerNote that may point outside itself, a class
    outside _CONTAINED: 1,788 of photo_index's JPEGs, counted 2026-12-06)."""

    def __init__(self, body, limit):
        if len(body) > limit:
            raise _Refused("The EXIF segment is %d bytes, over the %d a segment holds." % (len(body), limit))
        self.tiff, self.layout = tiff, layout = _layout(body)
        if layout.unfollowed:
            raise _Refused("The EXIF block points at strips, tiles or SubIFDs, which its walk does not follow.")
        order = layout.order
        self.entries, self.values = {}, {}
        for name, (where, tag, kind) in FIELDS.items():
            ifd = layout.named.get(where)
            found = [entry for entry in ifd.entries if entry[0] == tag] if ifd else []
            if len(found) > 1:
                raise _Refused("%s is written twice." % name)
            if found:
                raw = containers.value_bytes(tiff, found[0])
                self.entries[name] = found[0]
                self.values[name] = _decoded(name, kind, found[0], raw, order)
                if kind not in ("short", "ucs2", "packet") and _text_read(raw)[1]:
                    raise _Refused("%s holds bytes that are not UTF-8." % name)
        owned = {("ifd", layout.named[where].offset) for where in _IFD_NAMES if where in layout.named}
        owned |= {(layout.named[FIELDS[name][0]].offset, FIELDS[name][1]) for name in self.entries}
        for start, end, owner in layout.spans:
            if owner in owned and (start < 8 or _overlaps(start, end, [s for s in layout.spans if s[2] != owner])):
                raise _Refused("An IFD TagPup edits, or an owned value, shares its bytes with another.")
        self.free = True
        exif = layout.named.get("exif")
        note = next((entry for entry in exif.entries if entry[0] == 0x927C), None) if exif else None
        if note is not None and containers.TIFF_TYPE_SIZES[note[1]] * note[2] > 4:
            canon = containers.make_word(tiff, next((e for e in layout.named["ifd0"].entries if e[0] == 0x010F), None))
            kind = containers.maker_note(tiff, note[4], containers.TIFF_TYPE_SIZES[note[1]] * note[2], order,
                                         canon=canon == "CANON")[0]
            self.free = kind in _CONTAINED

    def held(self, name):
        value = self.values.get(name)
        return None if value == "" else value


def read(body, limit=LIMIT):
    """{name: value} of the owned fields the EXIF segment's `body` holds, or a Refusal."""
    try:
        return dict(_Block(body, limit).values)
    except _Refused as why:
        return containers.Refusal(str(why))


def _perl_number(value):
    """A number as Perl prints one (ExifTool's text of a value): 15 significant digits."""
    return "%.15g" % value


def _rational(numerator, denominator):
    """A rational's value as ExifTool reads one (its GetRational64u and 64s): the quotient rounded to 10 significant
    digits (RoundFloat), "inf" or "undef" for a zero denominator. A third is 0.3333333333, so a position of thirds
    differs from Perl's 15 digits past the tenth (checked against ExifTool 13.59, 2026-11-29)."""
    if not denominator:
        return "inf" if numerator else "undef"
    return "%.10g" % (numerator / denominator)


def _degrees(entry, raw, order):
    """The degrees ExifTool's read makes of a GPS IFD's position `entry`, three RATIONALs or SRATIONALs (ToDegrees: each
    as text, _rational; degrees, minutes and seconds summed, the sum's absolute value, as Perl prints a number: the
    reference alone signs a position, _gps), as text; "" when a part has a zero denominator ("inf", "undef"). Every
    position of the libraries' JPEGs is three of one or the other (3,146 and 2, counted 2026-11-29); one held otherwise
    is refused."""
    if entry[1] not in (5, 10) or entry[2] != 3:
        raise _Refused("GPS tag 0x%04X is stored as TIFF type %d, count %d: not the three rationals TagPup reads."
                       % (entry[0], entry[1], entry[2]))
    pairs = struct.unpack(order + ("II" if entry[1] == 5 else "ii") * 3, raw)
    parts = [_rational(n, d) for n, d in zip(pairs[::2], pairs[1::2])]
    if "inf" in parts or "undef" in parts:
        return ""
    d, m, s = (float(part) for part in parts)
    return _perl_number(abs(d + (m + s / 60) / 60))


def _found(layout, tag, where=None):
    """The entry of `tag` a read answers: its one entry in the IFD `where`, else in the IFDs of _WALKED, else the copy
    _TWO_PLACES names. Held in any other two places, or twice in one IFD, it is refused (HELD_TWICE): ExifTool answers
    the copy its walk reads last (a sub-IFD walked where IFD0 points at it, in tag order), but the first of an
    Orientation or a Rating, and no JPEG of the libraries holds a tag so."""
    found = [(name, entry) for name in ((where,) if where else _WALKED) if name in layout.named
             for entry in layout.named[name].entries if entry[0] == tag]
    places = tuple(name for name, _entry in found)
    if len(found) > 1 and places not in _TWO_PLACES:
        raise _Refused(HELD_TWICE % (tag, ", ".join(places)))
    return dict(found)[_TWO_PLACES[places]] if len(found) > 1 else found[0][1] if found else None


def _gps(tiff, layout):
    """{name of GPS: its signed degrees as text} of the GPS IFD's positions held with their reference (ExifTool makes
    neither composite without both); one whose degrees are "" is "" north or east, and 0 south or west, as Perl's
    negation of no number is."""
    found = {}
    for name, (ref_tag, tag, negative) in GPS.items():
        ref, entry = _found(layout, ref_tag, "gps"), _found(layout, tag, "gps")
        if ref is None or entry is None:
            continue
        degrees = _degrees(entry, containers.value_bytes(tiff, entry), layout.order)
        if _text_read(containers.value_bytes(tiff, ref))[0][:1].upper() == negative:
            degrees = _perl_number(-float(degrees or 0))
        found[name] = degrees
    return found


def held(body, bare=None):
    """{name: value} of FIELDS and READ the EXIF segment's `body` (`bare`: a bare IFD's bytes, _layout) holds as ExifTool
    reads each -- a text up to its first
    NUL (a Make's or Model's trailing blanks off), an XP tag as UCS-2, a number one SHORT or LONG -- found where
    _found says (a thumbnail outside the block passed by), and GPS's positions; or a Refusal for a block its walk
    cannot follow (UNFOLLOWED), a tag
    held in two places it does not choose between (HELD_TWICE), or a value in a form it does not read. Unlike `read`, a block an edit would refuse (strips, a
    value two IFDs share, a tag twice) is read: nothing is written from what `held` answers."""
    values = {}
    try:
        tiff, layout = _layout(body, reading=True, bare=bare)
        for name, (tag, kind) in {**{name: (tag, kind) for name, (_where, tag, kind) in FIELDS.items()}, **READ}.items():
            entry = _found(layout, tag)
            if entry is None:
                continue
            raw = containers.value_bytes(tiff, entry)
            if kind == "packet":
                values[name] = raw
            elif kind in ("short", "ucs2"):
                values[name] = _decoded(name, kind, entry, raw, layout.order)
            else:
                text = _text_read(raw)[0]
                values[name] = text.rstrip(_BLANKS) if kind == "camera" else text
        values.update(_gps(tiff, layout))
    except _Refused as why:
        return containers.Refusal("%s Nothing was read from it." % why)
    return values


def packet(body):
    """The XMP packet the EXIF segment's `body` holds (PACKET), its bytes as they are, found where `held` finds a tag;
    None for none; a Refusal for a block `held` refuses. The one finder of it: a photo's read joins it with the APP1
    packet (segment_edits._xmp_held, from `held`), and a write gives it the APP1 packet's changes, or is no write of the
    library's where none can be told (segment_edits._ifd0_packet): the APP1 packet alone written would leave it stale."""
    found = held(body)
    return found if isinstance(found, containers.Refusal) else found.get(PACKET)


def blank(names=()):
    """The body of an EXIF segment holding nothing (its head, a TIFF header in Motorola order, as ExifTool's new block is,
    and an IFD0 of no entries), which `edit(..., grow=True)` gives the fields of a write to a photo with no EXIF segment
    (segment_edits._edited): a turn or a date of a photo another program saved with no EXIF (3 / 0 / 0 / 0 JPEGs, counted
    2026-12-06). When the write's `names` hold a field of the Exif IFD (a date), IFD0 holds an ExifOffset at an Exif IFD
    of no entries after it, which the edit fills as it fills any table that ends the block: the one IFD the library makes."""
    if not any(FIELDS[name][0] == "exif" for name in names if name in FIELDS):
        return containers.EXIF_HEAD + b"MM\0*" + struct.pack(">IHI", 8, 0, 0)
    return containers.EXIF_HEAD + b"MM\0*" + struct.pack(">IHHHIIIHI", 8, 1, EXIF_IFD_POINTER, 4, 1, 26, 0, 0, 0)


def _wanted(name, value, order):
    """(the value `name` is to hold, normalised, None for cleared; its (type, count, bytes), None for cleared)."""
    kind = FIELDS[name][2]
    if kind == "packet":
        if not isinstance(value, bytes) or not value:
            raise _Refused("%s takes a packet's bytes: TagPup edits the one IFD0 holds, never clears it." % name)
        return value, (_WRITE_TYPE[kind], len(value), value)
    if kind == "short":
        if value is None:
            return None, None
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 8:
            raise _Refused("Orientation takes a whole number from 1 to 8.")
        return value, (3, 1, struct.pack(order + "H", value))
    if value is not None and not isinstance(value, str):
        raise _Refused("%s takes text." % name)
    if not value:
        return None, None
    if "\0" in value:
        raise _Refused("A value of %s holds a NUL, which ends a value in EXIF." % name)
    if kind in _SHAPES and not _SHAPES[kind].match(value):
        raise _Refused("%s takes %s." % (name, "YYYY:MM:DD HH:MM:SS" if kind == "date" else "digits"))
    try:
        data = value.encode("utf-16-le") + b"\0\0" if kind == "ucs2" else value.encode("utf-8") + b"\0"
    except UnicodeEncodeError:
        raise _Refused("A value of %s holds a lone surrogate, which no encoding carries." % name) from None
    return value, (_WRITE_TYPE[kind], len(data), data)


class _Room:
    """Where new bytes go: after the last byte any IFD points at, from an even offset, when the slack is zeros to the
    block's end; at the block's end when other bytes lie after it, or when the block is not `free` (a MakerNote that
    may point outside itself: none of the block's bytes is taken, slack or not; 1,788 photo_index JPEGs hold one, 25 of
    them scans whose note is no IFD and whose Date Taken needs an entry, counted 2026-12-06). `end` is how far the block must reach; `given` the
    spans this edit has taken, which a table growing in place may not cover (_table)."""

    def __init__(self, block):
        self.block = block
        self.given = []
        layout = block.layout
        free = block.free and (layout.slack or layout.used == layout.size)
        self.next = layout.used if free else layout.size
        self.next += self.next & 1
        self.end = layout.size

    def inside(self, start):
        """Whether bytes from `start` are the block's own that its MakerNote may point at: not past its old end."""
        return not self.block.free and start < self.block.layout.size

    def taken(self, start, end):
        self.next = max(self.next, end + (end & 1))
        self.end = max(self.end, end)
        self.given.append((start, end, None))

    def take(self, size):
        at = self.next
        self.taken(at, at + size)
        return at


def _table(block, room, ifd, names, changes, writes, zeroed):
    """(the entries of the IFD `ifd` holding `changes` ({name: (type, count, bytes) or None}), the offset its table is
    laid at): the old bytes it no longer uses go into `zeroed`. Values and the table's bytes come second (`_values`). A
    table that a new entry outgrows and data follows moves to the room (the module), the one pointer at it changed: the
    TIFF header's offset of IFD0 into `writes`; IFD0's ExifOffset of the Exif IFD into `changes` (_POINTER), an entry
    of IFD0's table, which edit() lays after the Exif IFD's. IFD0's: a turn of a photo whose IFD0 holds no Orientation,
    21,605 of the libraries' JPEGs, every one of them its IFD0's values laid after its table (counted 2026-11-30). The
    Exif IFD's: a date saved on a photo whose Exif IFD holds DateTimeOriginal and no CreateDate, 2,904 (2,903 / 0 / 1 /
    0), every one of them a value after its table, the Padding (0xEA1C) Windows writes or DateTimeOriginal's own
    (counted 2026-12-06). The Padding is a value of a tag TagPup does not own: it stays, as every such value does."""
    order, layout = block.layout.order, block.layout
    where = _PLACED[names[0]][0]
    entries = list(ifd.entries)
    for name in names:
        tag = _PLACED[name][1]
        at = next((index for index, entry in enumerate(entries) if entry[0] == tag), None)
        if changes[name] is None:
            entries.pop(at)
        elif at is None:
            if not _in_tag_order(ifd):
                raise _Refused("The %s IFD's entries are not in tag order: a new one has no place." % _IFD_NAMES[where])
            entries.insert(sum(1 for entry in entries if entry[0] < tag), (tag, None, None, None, None))
    end = ifd.offset + 2 + 12 * len(entries) + 4
    if end > ifd.end:
        # The 12 bytes must be bytes nothing points at and that hold zeros (the slack, or a cleared entry's room).
        others = [span for span in layout.spans if span[2] != ("ifd", ifd.offset)] + room.given
        if _overlaps(ifd.end, end, others) or any(block.tiff[ifd.end:end]) or room.inside(ifd.end):
            at = room.take(end - ifd.offset)
            zeroed.append((ifd.offset, ifd.end))
            if where == "ifd0":
                writes.append((4, struct.pack(order + "I", at)))
            else:
                changes[_POINTER] = (4, 1, struct.pack(order + "I", at))
            return entries, at
        room.taken(ifd.end, end)
    elif end < ifd.end:
        zeroed.append((end, ifd.end))
    return entries, ifd.offset


def _in_tag_order(ifd):
    """Are the entries of `ifd` in tag order: has a new entry a place among them (_table)? The editor never reorders a
    table another program wrote."""
    tags = [entry[0] for entry in ifd.entries]
    return tags == sorted(tags)


def no_place(body, name, limit=LIMIT):
    """Does the EXIF `body` hold no entry of `name` (of FIELDS) and have no place for a new one: its IFD's entries out of
    tag order (_in_tag_order), which an edit making it refuses? False for a block the editor does not read (its edit
    refuses it in its own words) and for one whose IFD is not there (a `grow` makes it). The rewrite's question of
    XPKeywords (segment_edits.LEFT_WITHOUT_PLACE)."""
    try:
        block = _Block(body, limit)
    except _Refused:
        return False
    ifd = block.layout.named.get(FIELDS[name][0])
    return ifd is not None and name not in block.entries and not _in_tag_order(ifd)


def _values(block, room, ifd, laid_at, entries, names, changes, writes, zeroed):
    order, tiff = block.layout.order, block.tiff
    spans = {owner: (start, stop) for start, stop, owner in block.layout.spans}
    placed = {}
    for name in names:
        tag = _PLACED[name][1]
        old = block.entries.get(name)
        span = spans.get((ifd.offset, tag)) if old else None
        new = changes[name]
        if new is None:
            if span:
                zeroed.append(span)
            continue
        kind, count, data = new
        if len(data) <= 4:
            raw = data + bytes(4 - len(data))
            if span:
                zeroed.append(span)
        elif span and span[1] - span[0] >= len(data):
            raw = struct.pack(order + "I", span[0])
            writes.append((span[0], data + bytes(span[1] - span[0] - len(data))))
        else:
            if span:
                zeroed.append(span)
            at = room.take(len(data))
            writes.append((at, data))
            raw = struct.pack(order + "I", at)
        placed[tag] = struct.pack(order + "HHI", tag, kind, count) + raw
    table = struct.pack(order + "H", len(entries))
    for entry in entries:
        table += placed.get(entry[0]) or tiff[_entry_at(ifd, entry):_entry_at(ifd, entry) + 12]
    writes.append((laid_at, table + struct.pack(order + "I", ifd.next)))


def _made(room, names, changes, order):
    """(the Exif IFD made for `names` (a date's) in a block that holds none, its names, its entries, where it is laid):
    its table taken from the room (the block grown), an entry a name in tag order, its values laid by _values; IFD0's
    ExifOffset at it is one more change of IFD0's (_POINTER, in `changes`), which _table inserts in IFD0's table. The
    24 live PNGs' eXIf hold an IFD0 alone; ExifTool's write of a date makes the Exif IFD as this does (184 to 302 bytes,
    measured 2026-12-06)."""
    at = room.take(2 + 12 * len(names) + 4)
    changes[_POINTER] = (4, 1, struct.pack(order + "I", at))
    entries = sorted((_PLACED[name][1], None, None, None, None) for name in names)
    return containers.Ifd(at, (), 0), names, entries, at


def _entry_at(ifd, entry):
    return ifd.offset + 2 + 12 * ifd.entries.index(entry)


def _changed_at(old, new):
    """The offsets at which `new` differs from `old` (zero bytes past its end)."""
    old = old + bytes(max(0, len(new) - len(old)))
    out, step = [], 256
    for start in range(0, len(new), step):
        if old[start:start + step] != new[start:start + step]:
            out += [at for at in range(start, min(start + step, len(new))) if old[at] != new[at]]
    return out


def _kept(before, after, names, moved, made=None):
    """Raise unless `after` (a _Block) keeps every IFD, every entry and every value of `before` but the owned ones
    `names` (FIELDS', and IFD0's pointer at the Exif IFD, _POINTER, where that table moved or was made), at their
    offsets -- a table `moved` ({its old offset: its new}) where it was laid, each IFD named as it was, and the TIFF
    header's offset of IFD0 --, and every byte it changed is an edited table's, an owned value's, that offset, or zero.
    `made`: the offset of the Exif IFD the edit made (_made), which is the one IFD `after` holds beside `before`'s."""
    old, new = before.layout, after.layout
    ifds = [ifd for ifd in new.ifds if ifd.offset != made]
    named = {name: ifd.offset for name, ifd in new.named.items() if ifd.offset != made}
    if [moved.get(ifd.offset, ifd.offset) for ifd in old.ifds] != [ifd.offset for ifd in ifds] or {
            name: moved.get(ifd.offset, ifd.offset) for name, ifd in old.named.items()} != named or (
            made is not None and new.named.get("exif") is None):
        raise _Refused("The edited block's IFDs are not where they were.")
    edited = {old.named[_PLACED[name][0]].offset for name in names if _PLACED[name][0] in old.named}
    tags = {FIELDS[name][1] for name in FIELDS} | ({EXIF_IFD_POINTER} if _POINTER in names else set())
    for was, now in zip(old.ifds, ifds):
        keep = (lambda entries: [e for e in entries if e[0] not in tags]) if was.offset in edited else list
        if keep(was.entries) != keep(now.entries) or was.next != now.next:
            raise _Refused("The edited block's entries are not the block's.")
    mine = {("ifd", at) for at in edited} | {(at, tag) for at in edited for tag in tags}
    for start, end, owner in old.spans:
        if owner not in mine and before.tiff[start:end] != after.tiff[start:end]:
            raise _Refused("The edited block changed bytes it does not own.")
    laid = {moved.get(at, at) for at in edited} | ({made} if made is not None else set())
    ours = [(start, end) for start, end, owner in new.spans
            if owner in {("ifd", at) for at in laid} | {(at, tag) for at in laid for tag in tags}]
    ours += [(4, 8)] if old.named["ifd0"].offset in moved else []
    for at in _changed_at(before.tiff, after.tiff):
        if after.tiff[at] and not any(start <= at < end for start, end in ours):
            raise _Refused("The edited block changed bytes it does not own.")


def edit(body, changes, grow=False, limit=LIMIT, packet_made=False):
    """`body` (an EXIF segment's, bytes) with `changes` ({name: value}) made: Edited, DoesNotFit or a Refusal.
    `packet_made`: IFD0 may be given a packet it holds none of (a TIFF's, whose XMP it is: segment_edits._tiff_exif);
    a JPEG's or a PNG's EXIF never is, its XMP lying in its own segment or chunk."""
    try:
        unknown = sorted(set(changes) - set(FIELDS))
        if unknown:
            raise _Refused("%s is not an EXIF field TagPup owns." % unknown[0])
        before = _Block(body, limit)
        order = before.layout.order
        if PACKET in changes and PACKET not in before.entries and not packet_made:
            raise _Refused("IFD0 holds no XMP packet to edit: TagPup makes none.")
        # A value the block holds already is not looked at: an Orientation of 0 (1 of 3,000 photo_index files),
        # given back as it was read, changes no byte.
        wanted = {name: _wanted(name, changes[name], order) for name in FIELDS
                  if name in changes and before.held(name) != (None if changes[name] == "" else changes[name])}
        moved = {name: new for name, (value, new) in wanted.items() if before.held(name) != value}
        if not moved:
            return containers.Edited(body, False)
        room, writes, zeroed, tables, made = _Room(before), [], [], [], None
        # The Exif IFD's table first: where it moves or is made, IFD0's pointer at it is one more change of IFD0's.
        for where in ("exif", "ifd0"):
            names = [name for name in moved if _PLACED[name][0] == where]
            if names:
                ifd = before.layout.named.get(where)
                if ifd is None:
                    if not grow:
                        return DoesNotFit(2 + 12 * len(names) + 4)
                    tables.append(_made(room, names, moved, order))
                    made = tables[-1][0].offset
                else:
                    tables.append((ifd, names) + _table(before, room, ifd, names, moved, writes, zeroed))
        for ifd, names, entries, at in tables:
            _values(before, room, ifd, at, entries, names, moved, writes, zeroed)
        if room.end > before.layout.size and not grow:
            return DoesNotFit(room.end - before.layout.size)
        tiff = bytearray(before.tiff + bytes(max(0, room.end - before.layout.size)))
        for start, end in zeroed:
            tiff[start:end] = bytes(end - start)
        for at, data in writes:
            tiff[at:at + len(data)] = data
        result = containers.EXIF_HEAD + bytes(tiff)
        if len(result) > limit:
            raise _Refused("The edited EXIF segment would be %d bytes, over %d." % (len(result), limit))
        after = _Block(result, limit)
        expected = {name: before.held(name) for name in FIELDS}
        expected.update({name: value for name, (value, _new) in wanted.items()})
        if {name: after.held(name) for name in FIELDS} != expected:
            raise _Fault("The edited EXIF block does not read back as written.")
        _kept(before, after, list(moved), {ifd.offset: at for ifd, _names, _entries, at in tables if at != ifd.offset},
              made)
        return containers.Edited(result, len(result) != len(body))
    except _Refused as why:
        return containers.Refusal(str(why), fault=isinstance(why, _Fault))
