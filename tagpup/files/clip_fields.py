"""A clip's fields read from its boxes as ExifTool 13.59 reads them (docs/plans/own-metadata-library.md, C1): `read` is
what the metadata boxes of a MOV/MP4/M4V hold (`Held`), `row` the fields of `wanted` from it, by the key and in the
shape ExifTool's read answers each (fields.read_key; its JSON's numbers and lists).

`packet(handle, layout)` is the clip's XMP packet as every reader and patch of a clip reads it (in_place's too).
`read(handle, layout)` takes the clip open in `handle` and its layout (containers.Video, walked from the same handle):
it reads the XMP box, each meta box under moov (moov/meta, moov/trak/meta, moov/udta/meta), the udta items a
field is read from and the camera's EXIF (CNTH's first CNDA, MVTG), each whole, by seeking to it: never mdat, so a clip
of 4 GB or more costs what any clip does (the largest live box read: an XMP box of 206,986 bytes). No path, no look and nothing written here: the caller opens the file and bounds the read on a share
(shares.bounded, as in_place does). A read of `handle` that fails raises its OSError, so a share gone mid-read is the
caller's sentence and never a Held that holds less than the file. What its boxes hold that is not read is `unread`, a
sentence each.

Where each field of `row` is read (live counts: the C1 census, 2026-12-06):
  XMP:*                   the clip's one XMP packet (clip_patch.xmp_box, packet_of: a top-level uuid box in all 3,094
                          clips read; 53 of them hold no xpacket wrapper and are read as they are), read by
                          segment_edits.held_in as a PNG's or a TIFF's; two XMP boxes, or an item list's XMP item
                          that is no one data atom (0 live), are UNREAD
  QuickTime:CreateDate, TrackCreateDate, MediaCreateDate  the creation times of the movie's, each track's and each
                          media's header (clip_patch.header_dates): one text when every box of its kind holds the same,
                          else each box's in file order (a write sets, verifies and gives back every box: DECISIONS
                          2026-11-13, #3004; ExifTool answers one box of each); 0 is '0000:00:00 00:00:00'
  QuickTime:Title         an item list's (c)nam (2,687) or udta's (c)nam (as ffmpeg titles a .mov; 0 live)
  QuickTime:CreationDate  the keys' com.apple.quicktime.creationdate (13): its EXIF form, a colon in its zone
  QuickTime:LensModel     a track's keys' com.apple.quicktime.camera.lens_model (5)
  Composite:GPSLatitude, GPSLongitude  the GPSCoordinates of udta's (c)xyz (86), the keys' location.ISO6709 (7) or an
                          item list's (c)xyz (5), each in ISO 6709's decimal degrees (every live one); a location in
                          another of its forms gives none
  QuickTime:Category      the Xtra's WM/Category texts (clip_patch.windows_tags)
  QuickTime:Make, Model   the keys' com.apple.quicktime.make and .model (721 clips; 708 of them a CNTH clip's), udta's
                          (c)mak and (c)mod (3, each beside Apple's keys in eng-US: udta's answers) or Canon's manu and
                          modl (25, the clips holding CNTH in moov/uuid)
  QuickTime:AndroidMake, AndroidModel  an Android phone's camera ("Google", "Pixel 8 Pro"): the keys'
                          com.android.manufacturer and .model (527 clips, the C1 census), which ExifTool names so and
                          not QuickTime:Make; photo_meta reads them after Make and Model
  EXIF:Make, Model, LensMake, LensModel, DateTimeOriginal, CreateDate, Rating (CAMERA_EXIF)  the camera's EXIF, read as
                          a photo's is: the JPEG in CNTH's first CNDA as a JPEG photo's header (segment_edits.held;
                          udta's CNTH 920 clips, Canon's moov/uuid CNTH 25; the bytes after that CNDA, zeros or no
                          boxes, not read: #3847), MVTG's bare IFD as a PNG's eXIf (segment_edits.held_in; 42). Of the
                          987 clips holding one, 920 + 25 + 42, every one holds Make, Model and both dates, 647 a
                          LensModel (629 udta CNTH, 18 moov/uuid), 0 a LensMake or a Rating (photo_index's rows,
                          counted 2026-12-07); a CNTH holding no JPEG (NO_THUMBNAIL), 0 live, is refused; of two
                          camera boxes (0 live) the first answers, as ExifTool's does
Any other field raises ValueError: a read asks a clip nothing else (field_values._own_row, through
fields.asked_of_a_clip, which leaves out the copies a clip does not hold), and ExifTool is asked nothing of a clip.

Which copy of a tag answers, as ExifTool reads it: of the copies in the default language, the last in file order;
when no copy is in the default language, the first copy in another language, and a later copy, even one in the same
language, is not taken (live 0: the 7 live keys locations are eng-US beside a udta copy in the default language). The default language of
a keys or item list data atom is 'eng' or 'und' (or none: a code of 255 or less) with no country (a country of 'ZZ' is
none); Apple's eng-US (country 'US', 0x15C7) is not. A udta text item's is a Mac code of 0, or 'eng' or 'und'.
"""
import io
import re
from dataclasses import dataclass

from tagpup.core import fields
from tagpup.files import clip_patch, containers, segment_edits

#: Where a meta box is, by its parent's type.
_WHERE = {"moov": "moov/meta", "trak": "moov/trak/meta", "udta": "moov/udta/meta"}
#: The handler of a meta whose items its keys box names.
_KEYS_HANDLER = "mdta"
#: {(where an item is: "keys", "ilst" or "udta"; its name): the tag ExifTool reads it as}: the items a field is read from.
_TAGS = {
    ("ilst", "\xa9nam"): "Title",
    ("udta", "\xa9nam"): "Title",
    ("ilst", "\xa9xyz"): "GPSCoordinates",
    ("udta", "\xa9xyz"): "GPSCoordinates",
    ("keys", "com.apple.quicktime.location.ISO6709"): "GPSCoordinates",
    ("keys", "com.apple.quicktime.creationdate"): "CreationDate",
    ("keys", "com.apple.quicktime.camera.lens_model"): "LensModel",
    ("keys", "com.apple.quicktime.make"): "Make",
    ("keys", "com.apple.quicktime.model"): "Model",
    ("keys", "com.android.manufacturer"): "AndroidMake",
    ("keys", "com.android.model"): "AndroidModel",
    ("udta", "\xa9mak"): "Make",
    ("udta", "\xa9mod"): "Model",
    ("udta", "manu"): "Make",
    ("udta", "modl"): "Model",
}
#: The udta items read (_TAGS'): (c)day and the rest no field reads are left.
_UDTA_READ = frozenset(name for where, name in _TAGS if where == "udta")
#: The udta items whose text follows four zero bytes and a 2-byte language, and ends at a NUL (Canon's manu and modl, 25
#: live): ExifTool's RawConv takes off those 6 bytes and what follows the NUL.
_ZEROS_FIRST = frozenset({"manu", "modl"})
#: The camera's EXIF fields, by the key ExifTool answers each under (_camera_exif).
CAMERA_EXIF = ("EXIF:Make", "EXIF:Model", "EXIF:LensMake", "EXIF:LensModel", "EXIF:DateTimeOriginal", "EXIF:CreateDate",
               "EXIF:Rating")
#: Where FujiFilm's MVTG box holds its IFD0, in bytes from its content's start, and its byte order (ExifTool's
#: QuickTime.pm, MVTG: Start 16, Base $start, LittleEndian): a bare IFD, no TIFF header, its offsets counted from there.
MVTG_IFD = 16
MVTG_ORDER = "<"
#: The usertype of Canon's uuid box in moov, which holds a CNTH as udta does (25 live clips, the C1 census).
CANON_UUID = bytes.fromhex("85C0B687820F11E08111F4CE462B6A48")
#: The boxes a camera's EXIF is in, in udta (Canon's CNTH, FujiFilm's MVTG) and in Canon's uuid (CNTH).
_CAMERA_BOXES = frozenset({"CNTH", "MVTG"})
_DEFAULT_LANGUAGES = (None, "eng", "und")
#: ISO 6709's decimal degrees, as ExifTool's ConvertISO6709 reads them: latitude, longitude, the rest after.
_ISO6709 = re.compile(r"([-+]\d{1,2}(?:\.\d*)?)([-+]\d{1,3}(?:\.\d*)?)", re.ASCII)
_ZONE = re.compile(r"([-+]\d\d)(\d\d)\Z", re.ASCII)

CUT = "Its boxes stop at byte %d, before its end (%s): what lies after was not read."
NOT_FIT = "Its %s holds boxes that do not fit in it: those were not read."
#: What `packet` answers for a clip holding XMP no patch reads, and its sentence in `unread`.
UNREAD = "unread"
NO_PACKET = "Its XMP is in two boxes, or in an item that is no one data atom: its XMP was not read."
NOT_XTRA = "Its Xtra is not one TagPup reads: its Windows Tags were not read."
NO_HEADER_TIME = "Its QuickTime header's creation time was not read: %s"
NO_THUMBNAIL = "Its CNTH holds no JPEG TagPup reads: its camera's fields were not read."


@dataclass(frozen=True)
class Atom:
    """A copy of an item's value: whether it is in the default language (the module) and its value as text (None for
    a data type that is not text)."""
    default: bool
    text: str


@dataclass(frozen=True)
class Item:
    """An item: where it is ("keys": a keys meta's numbered item; "ilst": another meta's; "udta": directly in udta), its
    name (its key's, its four bytes' for an ilst or udta item, '#n' for a number no key names or bytes not printable),
    where it starts in the file, and its copies (Atom)."""
    where: str
    name: str
    offset: int
    atoms: tuple


@dataclass(frozen=True)
class Held:
    """What a clip's metadata boxes hold (read): its XMP packet (None for none), its headers' creation times as text
    (clip_patch.header_dates; {} for none read), the items read of the meta boxes under moov and of udta, in file
    order, its Windows Tags (None for no Xtra), what was not read, a sentence each, and the camera's EXIF fields
    ({key of CAMERA_EXIF: value}, {} for none) or the containers.Refusal of its block, which `row` answers when one
    is wanted."""
    packet: bytes
    headers: dict
    items: tuple
    category: list
    unread: tuple
    exif: dict


def read(handle, layout):
    """The `Held` of the clip open in `handle`, laid out as `layout` (containers.Video). Raises the OSError of a read."""
    unread = []
    if layout.tail is not None and not layout.tail.blank:
        unread.append(CUT % (layout.tail.offset, layout.tail.reason))
    moov, items, category, headers, exif = layout.moov, [], None, {}, {}
    if moov is not None:
        if moov.broken:
            unread.append(NOT_FIT % "moov")
        try:
            headers = clip_patch.header_dates(layout)
        except ValueError as error:
            unread.append(NO_HEADER_TIME % error)
        for parent, box in _metas(moov):
            items += _meta(handle, parent, box, unread)
        if layout.xtra is not None:
            raw = _whole(handle, layout.xtra, whole=True)
            category = clip_patch.windows_tags(raw, containers.XTRA.encode("latin-1"), layout.xtra.header)
            if category is None:
                unread.append(NOT_XTRA)
        for box in (child for child in _udta_children(moov) if child.type in _UDTA_READ):
            read_as = _zeros_first if box.type in _ZEROS_FIRST else _text_items
            items.append(Item("udta", box.type, box.offset, read_as(_whole(handle, box))))
        exif = _camera_exif(handle, moov)
    xmp = packet(handle, layout)
    if xmp is UNREAD:
        unread.append(NO_PACKET)
    return Held(None if xmp is UNREAD else xmp, headers, tuple(sorted(items, key=lambda item: item.offset)), category,
                tuple(unread), exif)


def row(held, wanted):
    """{fields.read_key(field): its value as ExifTool's JSON answers it} of each field of `wanted` the clip `held` holds,
    or the containers.Refusal of an XMP packet the XMP read refuses (segment_edits.NOT_READ_XMP). Raises ValueError for
    a field the module does not read."""
    if isinstance(held.exif, containers.Refusal) and any(fields.read_key(field) in CAMERA_EXIF for field in wanted):
        return held.exif
    found, xmp = {}, [field for field in wanted if fields.read_key(field).startswith("XMP:")]
    if xmp:
        answer = segment_edits.held_in({} if held.packet is None else {"xmp": held.packet}, xmp)
        if isinstance(answer, containers.Refusal):
            return answer
        found.update(answer)
    for field in wanted:
        key = fields.read_key(field)
        if key.startswith("XMP:"):
            continue
        if key not in _READERS:
            raise ValueError("%s is not a field the clip reader reads" % field)
        value = _READERS[key](held)
        if value not in (None, []):
            found[key] = segment_edits.answered(value)
    return found


def _creation_date(held):
    text = _tag(held, "CreationDate")
    return None if text is None else _ZONE.sub(r"\1:\2", segment_edits.exif_date(text))


def _position(held, at):
    """The latitude (`at` 0) or longitude (1) of the clip's GPSCoordinates, as ExifTool's Composite gives it: Perl's
    number of the text ('%.15g', -0 as 0)."""
    found = _ISO6709.match(_tag(held, "GPSCoordinates") or "")
    return None if found is None else "%.15g" % (float(found.group(at + 1)) + 0.0)


#: The camera's fields of a clip, each by the key ExifTool answers it under and its reader: its camera, lens, location
#: and Apple date, which Convert and Make smaller carry in their boxes (tagpup.files.clip_carry) and check its copy holds
#: (field_values.camera_held, camera_given; clip_convert.verified). CAMERA_READ is them: a camera field read here is
#: one the copy is checked to hold.
_CAMERA_READERS = {
    "QuickTime:Make": lambda held: _tag(held, "Make"),
    "QuickTime:Model": lambda held: _tag(held, "Model"),
    "QuickTime:AndroidMake": lambda held: _tag(held, "AndroidMake"),
    "QuickTime:AndroidModel": lambda held: _tag(held, "AndroidModel"),
    "QuickTime:LensModel": lambda held: _tag(held, "LensModel"),
    "QuickTime:CreationDate": _creation_date,
    "Composite:GPSLatitude": lambda held: _position(held, 0),
    "Composite:GPSLongitude": lambda held: _position(held, 1),
    **{key: (lambda held, key=key: held.exif.get(key)) for key in CAMERA_EXIF},
}
CAMERA_READ = tuple(_CAMERA_READERS)
_READERS = {
    **{field: (lambda held, field=field: held.headers.get(field)) for field in fields.CLIP_HEADER_DATES},
    "QuickTime:Title": lambda held: _tag(held, "Title"),
    **_CAMERA_READERS,
    fields.read_key(fields.CLIP_CATEGORY): lambda held: held.category,
}


def _tag(held, tag):
    """The text of the copy of `tag` ExifTool answers (the module): every item of the clip in file order -- of two item
    lists in one udta/meta (1 live, #3844) the later's (c)nam answers, as ExifTool's does --, the last copy in
    the default language, else the first copy in any other, a later one in its language never replacing it."""
    copies = [atom for item in held.items if _TAGS.get((item.where, item.name)) == tag
              for atom in item.atoms if atom.text is not None]
    plain = [atom for atom in copies if atom.default]
    return plain[-1].text if plain else copies[0].text if copies else None


def _whole(handle, box, whole=False):
    """The bytes of `box` after its header (`whole`: with it)."""
    start = box.offset if whole else box.payload
    handle.seek(start)
    return handle.read(box.end - start)


def packet(handle, layout):
    """The XMP packet the one XMP box of the clip open in `handle`, laid out as `layout` (containers.Video), holds: its
    bytes, None for no XMP box, UNREAD for XMP no patch reads (clip_patch.xmp_box, clip_patch.packet_of). Reads that box
    only; raises the OSError of the read."""
    if not layout.xmp:
        return None
    box = clip_patch.xmp_box(layout)
    if box is None:
        return UNREAD
    found = clip_patch.packet_of(layout, _whole(handle, box))
    return UNREAD if found is None else found


def _metas(moov):
    """(parent type, meta box) of every meta box under moov, in file order: moov's, each track's, udta's."""
    found = [("moov", child) for child in moov.children if child.type == "meta"]
    found += [("trak", meta) for track in moov.children if track.type == "trak"
              for meta in track.children if meta.type == "meta"]
    found += [("udta", meta) for meta in _udta_children(moov) if meta.type == "meta"]
    return sorted(found, key=lambda pair: pair[1].offset)


def _udta_children(moov):
    return [child for udta in moov.children if udta.type == "udta" for child in udta.children]


def _meta(handle, parent, box, unread):
    """The items of meta `box` (Item), read whole: its item lists' items, named by its keys, sliced from its bytes as
    the walk laid them; a box in it that does not fit (a child, an item list's item, a keys box's key or an item's
    data atom) a sentence in `unread`. A free box in an item list (containers.FREE_TYPES: 9 live, of spaces; a clear
    leaves one) is no item."""
    where = _WHERE[parent]
    content = _whole(handle, box)
    lists = [child for child in box.children if child.type == "ilst"]
    broken = box.broken or any(ilst.broken for ilst in lists)
    keys, items = None, []
    for child in box.children:
        if child.type == "keys":
            part = content[child.payload - box.payload:child.end - box.payload]
            entries, cut = containers.listed(part, 8)
            keys, broken = tuple(part[start:end].decode("latin-1") for _, start, end in entries), broken or cut
    for item in (item for ilst in lists for item in ilst.children if item.type not in containers.FREE_TYPES):
        atoms, cut = _data_atoms(content[item.payload - box.payload:item.end - box.payload])
        keyed, broken = box.handler == _KEYS_HANDLER, broken or cut
        items.append(Item("keys" if keyed else "ilst", _item_name(item.type, keys if keyed else None), item.offset,
                          atoms))
    if broken:
        unread.append(NOT_FIT % where)
    return items


def _item_name(kind, keys):
    """An item's name: its key's (`keys` given: its four bytes a number, 1 the first key), else its four bytes."""
    number = int.from_bytes(kind.encode("latin-1"), "big")
    if keys is not None:
        return keys[number - 1] if 1 <= number <= len(keys) else "#%d" % number
    return kind if all(32 <= ord(c) < 127 or c == "\xa9" for c in kind) else "#%d" % number


def _data_atoms(raw):
    """(the Atoms of an item's data atoms (`raw`, its bytes after its header; clip_patch.data_atoms), True when one
    runs past its end): a UTF-8 text loses one trailing NUL."""
    atoms, listed = [], clip_patch.data_atoms(raw)
    for atom in listed[0]:
        language = _iso639(atom.language) if atom.language > 255 else None
        text = atom.value.decode("utf-8", "replace") if atom.type == clip_patch.UTF8 else None
        if text is not None and text.endswith("\0"):
            text = text[:-1]
        atoms.append(Atom(language in _DEFAULT_LANGUAGES and atom.country in (b"\0\0", b"ZZ"), text))
    return tuple(atoms), listed[1]


def _text_items(content):
    """The Atom of a udta text item (`content`, its bytes after its header): a 2-byte length, a 2-byte language (a
    Mac code below 0x400, its text Mac Roman; else ISO 639-2, its text UTF-8), the text, its trailing NULs left
    out."""
    if len(content) < 4:
        return ()
    length, code = int.from_bytes(content[:2], "big"), int.from_bytes(content[2:4], "big")
    mac = code < 0x400
    text = content[4:4 + length].decode("mac_roman" if mac else "utf-8", "replace").rstrip("\0")
    return (Atom(code == 0 if mac else _iso639(code) in _DEFAULT_LANGUAGES, text),)


def _zeros_first(content):
    """The Atom of a udta item of _ZEROS_FIRST (`content`, its bytes after its header): its text after 6 bytes, up
    to its first NUL, UTF-8, as ExifTool's RawConv reads it; a copy in no language (the default)."""
    text = content[6:].split(b"\0")[0]
    return (Atom(True, text.decode("utf-8", "replace")),)


def _camera_exif(handle, moov):
    """The camera's EXIF fields ({key of CAMERA_EXIF: its value}) the boxes under `moov` hold, read as a photo's EXIF
    is, or a Refusal: {} for no camera box, the first of two (0 live). A CNTH is udta's or in Canon's uuid, whose boxes are read by their headers
    alone (containers.boxes_in: its CNTH holds a thumbnail of 64 KB or more in 976 live clips); MVTG is udta's."""
    boxes = []
    for child in moov.children:
        if child.type == "uuid" and child.uuid == CANON_UUID:
            boxes += [box for box in containers.boxes_in(handle, child.payload, child.end)[0] if box.type == "CNTH"]
        elif child.type == "udta":
            boxes += [box for box in child.children if box.type in _CAMERA_BOXES]
    return _exif_of(handle, boxes[0]) if boxes else {}


def _exif_of(handle, box):
    """The camera's EXIF fields of one camera `box`, or a Refusal: MVTG's bytes from MVTG_IFD on, a bare IFD, read as an
    EXIF block (segment_edits.held_in); the JPEG of CNTH's first CNDA, read whole and alone (the bytes after it in CNTH
    are not read, #3847), as a JPEG photo's header (segment_edits.held), or NO_THUMBNAIL for none."""
    if box.type == "MVTG":
        return segment_edits.held_in({"exif": _whole(handle, box)[MVTG_IFD:]}, CAMERA_EXIF, (0, MVTG_ORDER))
    cnda = next((child for child in containers.boxes_in(handle, box.payload, box.end)[0] if child.type == "CNDA"), None)
    jpeg = b"" if cnda is None else _whole(handle, cnda)
    layout = containers.read(io.BytesIO(jpeg))
    if not isinstance(layout, containers.Jpeg):
        return containers.Refusal(NO_THUMBNAIL)
    return segment_edits.held(layout, jpeg, CAMERA_EXIF)


def _iso639(code):
    """The three letters of an ISO 639-2 code packed in 15 bits, as QuickTime keeps a language."""
    return "".join(chr(((code >> shift) & 0x1F) + 0x60) for shift in (10, 5, 0))
