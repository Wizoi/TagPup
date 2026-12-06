"""A journaled write's field values made into new bytes for a JPEG header's three metadata segments (docs/PLAN_OWN_METADATA.md, M4),
or for a clip's XMP packet (M7); and a JPEG header's fields read as ExifTool reads them (`held`, docs/plans/own-metadata-library.md, J1).

Pure: a header's bytes and layout in, bytes out; no file, nothing written. The one caller of the three block editors
(xmp_packet, exif_block, iptc_block): each field goes where `fields.EDITED_AS` says, as the editor names it.

`new_packet(old, values)` is a clip's: the packet its XMP box holds (None, a clip with none: xmp_packet.blank()) made to
hold a save of its tags, title, name or Date Taken (fields.CLIP_FIELDS), grown when it must be (tagpup.files.clip_patch places it); every
copy outside XMP is left stale (`clip_stale_of`), also when the XMP value is cleared. A clip's QuickTime Title and its
Windows Tags (fields.CLIP_OUTSIDE_XMP) are no XMP: clip_patch frees them or gives them back, not the packet.

`new_header(layout, header, values)` is (the header with only its edited segments' bodies changed, the fields left
stale), or None when the write is not a patch -- a field the own writer does not write, a value it cannot spell, a
segment an editor refuses or that the change does not fit, a change for a segment the photo lacks -- and the caller
writes the file whole (new_file); nothing written here. Every marker and length byte is the header's; a segment never
grows (no `grow`).

An XMP packet in IFD0 (exif_block.PACKET, 0x02BC: Windows Live Photo Gallery writes one beside the APP1 packet, 39 / 0
/ 0 / 0 JPEGs, #3108) is given the APP1 packet's changes in the same write, patch or rewrite, in each EXIF segment
holding one (_ifd0_packet): ExifTool's read answers its copy of a property read at priority 0 (dates, orientation) over
APP1's, so the APP1 packet alone written would read back as not written. ExifTool's own write leaves it as it was
(probed 2026-11-30, 13.59); the library writes every copy (DECISIONS 2026-11-03, A REWRITE REFRESHES EVERY COPY). It is
checked as the APP1 packet is (xmp_packet.checked); an EXIF whose packet cannot be told is no write of the library's.

An extended XMP (2,583 of the libraries' JPEGs, the J3a census) is kept (J3b): its segments keep their bytes, so the
GUID and digest the main packet names still name them, and the main packet alone is edited -- unless the extension
holds a property the write changes (_extension_kept): ExifTool reads the extension after every segment, so its copy
would be answered over the main packet's. Such a write, and one that grows the main packet past its segment, is no
patch; the rewrite joins the extension into the main packet (xmp_packet.rejoined), edits the whole and splits it anew,
as ExifTool's write does (a bake rewritten over one of many faces, whose FaceVectors the extension holds: J3c). One it
holds at the value written is no change (a write repeated after the library's split moved it there).

A bake (tagpup.files.bake: TagPup's namespace and MWG's regions, fields.EDITED_AS) is the APP1 packet's alone: an IFD0
packet is never given it (_ifd0_packet), as ExifTool's write leaves that packet as it was.

Two EXIF segments (73 / 0 / 0 / 0, J3b): each is given the write, as ExifTool's write gives each EXIF it meets the new
values (and its read answers the later copy of a tag both hold): a patch where both fit, else the rewrite of both;
either refused by its editor is no write of the library's. Of two APP13 (0 / 2 / 0 / 3) the one holding the IPTC
block is edited and the other kept byte for byte (_segments).

Every XMP packet new_header or new_packet gives the patch is checked first (xmp_packet.checked, Q10 of
docs/plans/own-metadata-library.md): one that fails it raises tagpup.core.result.Refused with its sentence, no write
at all -- never a rewrite, which would only hide the fault -- so nothing is saved to the journal and no byte written.
So is an EXIF or IPTC block its editor built that does not read back as written (containers.Refusal's `fault`): this
module is the one place a fault of an editor is told from a layout it leaves to a rewrite (_edited).

`new_file(layout, header, values)` is the library's rewrite (docs/plans/own-metadata-library.md, J3a, J3c): (the header of a
whole new file holding `values`, the fields left stale), every copy `values` names written (DECISIONS 2026-11-03, A
REWRITE REFRESHES EVERY COPY), each edited segment grown as its editor grows it -- XMP's padding laid afresh as ExifTool
lays it (xmp_packet.RESERVE), a packet grown past its segment laid as ExifTool lays it (_xmp_segments: its padding
dropped, else split into extension segments after it), EXIF's new values appended at its end and an IFD0 entry the photo lacks made, IFD0's
table moved whole when data follows it (exif_block: the TIFF header's offset the one pointer moved), IPTC's 0x0404 laid
again by its charset rule --, an IPTC segment the photo lacks made before its first segment that is no APP0-APP12 (where ExifTool
puts one), an XMP segment the photo lacks made after it (a camera's photo before its first bake or save; xmp_packet.blank,
edited), an XMP segment of NUL bytes given a packet, an extended XMP joined and split anew (above), and an MPF's offsets
moved by the change in length of the segments after it; every other segment and every byte between them kept. A
containers.Refusal, its sentence, when the rewrite is not the library's: a field no editor writes, a block an editor
refuses (a new entry of the Exif IFD among them), an EXIF the photo lacks, an EXIF or IPTC segment grown past what one
holds, an MPF it does not read; ExifTool's then, but for a bake, which the caller refuses with it (field_values).
The caller (in_place.rewrite_jpeg) writes the new file beside the photo with every byte after the header copied.

`held(layout, header, wanted)` is the other way: the fields of `wanted` the header holds, by the key and in the shape
ExifTool's whole read answers each (fields.read_key; its JSON's numbers and lists), each read where fields.EDITED_AS
writes it (its first target) or, for a field no write names, where READ_AS says, by the three blocks' read arms
(`held` of exif_block and iptc_block, xmp_packet.read with its `also`); or a containers.Refusal, a sentence, for a header
it does not read. No caller in the product until J2 (the conformance suite's, F12).

What it writes (DECISIONS 2026-11-03, A KEYWORD OR CAPTION SAVE WRITES THE XMP COPY ONLY):
- the keyword group (fields.keyword_fields) is written to XMP alone while the value of XMP:Subject is not empty, the
  caption group (caption_fields) while XMP:Description is not; the group's other copies in `values`
  (fields.XMP_ONLY) are left as they were and answered as `stale`, for the caller to record as `fields.as_patched` says.
  When the XMP value is empty -- the last keyword taken off, the caption cleared -- the group is not XMP-only: XMP
  holding none, the reader would take IPTC's copy and the value removed would come back (#2433), so every copy of the
  group is written, a patch when they all fit, else None;
- dates and orientation in every copy named (they always fit); EXIF:Orientation also in an XMP tiff:Orientation the
  packet holds, as ExifTool's write of "Orientation" does.

`values` is the journal's: {field: [texts]}, each field's whole new value. A keyword write's is the planner's whole
set, read from the file's XMP and IPTC copies (tagging.keywords_planner), so XMP is given every keyword even of a photo
whose keywords were in IPTC alone; this module never infers a set or reads one copy into another.

How a value is spelled: a Bag the list; a text its one text (more than one is not a patch); Orientation a whole
number; an EXIF date as ExifTool reads it, `YYYY:MM:DD HH:MM:SS`, which the editor alone takes (a fraction or a zone
is not a patch); an XMP date in ISO 8601, `YYYY-MM-DDTHH:MM:SS`, the fraction and zone the value has kept and none
added. Each text as a write sends it (fields.as_written).
"""
import json
import logging
import re
import struct

from tagpup.core import fields
from tagpup.core.result import Refused
from tagpup.files import bake, containers, exif_block, iptc_block, xmp_packet

log = logging.getLogger(__name__)

#: kind: (its editor, the bytes of a segment's body before what the editor is given).
_EDITORS = {"exif": (exif_block, b""), "iptc": (iptc_block, b""), "xmp": (xmp_packet, containers.XMP_HEAD)}
#: kind: the marker of its segment.
_MARKERS = {"exif": 0xE1, "xmp": 0xE1, "iptc": 0xED}
#: The markers a new segment goes after (APP0-APP12): a new IPTC segment is laid before the first segment of another.
_BEFORE_NEW = range(0xE0, 0xED)
#: The markers a new EXIF segment goes after (APP0: JFIF, JFXX), as ExifTool lays one: before every other segment.
_BEFORE_NEW_EXIF = range(0xE0, 0xE1)
#: An MPF segment (APP2, CIPA DC-007): its signature, then a TIFF header its offsets count from, and the tag of its MP
#: Entry list: 16 bytes an image, the third four its offset (0 for the first image, the file's own).
_MPF_MARKER, _MPF_HEAD, _MP_ENTRY = 0xE2, b"MPF\0", 0xB002
#: The names a write gives a list (a Bag, a Seq: a bake's FaceVectors), and the one it gives a structure (the regions).
_LISTS = frozenset(name for name, (_uri, _local, form) in xmp_packet.PROPERTIES.items()
                   if form in ("Bag", "Seq")) | {"IPTC:Keywords"}
_STRUCTURES = frozenset(name for name, (_uri, _local, form) in xmp_packet.PROPERTIES.items() if form == "Structured")
_ORIENTATIONS = frozenset({"Orientation", "tiff:Orientation"})
_XMP_DATES = frozenset({"exif:DateTimeOriginal", "xmp:CreateDate"})
#: A date as ExifTool reads one, XMP's included: its fraction and zone, when it has them, kept.
_READ_DATE = re.compile(r"(\d{4}):(\d\d):(\d\d) (\d\d:\d\d:\d\d)(\.\d+)?([+-]\d\d:\d\d|Z)?\Z", re.ASCII)

#: {field: (segment kind, the name its block's read arm answers it by)} of the fields `held` reads that no write names;
#: a field fields.EDITED_AS names is read where its first target writes it (_PLACED, by the key a read answers it by).
#: Composite's GPS is EXIF's GPS IFD, as ExifTool makes it (no composite of XMP's position).
READ_AS = {
    "EXIF:Make": ("exif", "Make"), "EXIF:Model": ("exif", "Model"), "EXIF:LensMake": ("exif", "LensMake"),
    "EXIF:LensModel": ("exif", "LensModel"), "EXIF:Rating": ("exif", "Rating"),
    "Composite:GPSLatitude": ("exif", "GPSLatitude"), "Composite:GPSLongitude": ("exif", "GPSLongitude"),
    "XMP:Make": ("xmp", "tiff:Make"), "XMP:Model": ("xmp", "tiff:Model"), "XMP:LensMake": ("xmp", "exifEX:LensMake"),
    "XMP:LensModel": ("xmp", "exifEX:LensModel"), "XMP:Rating": ("xmp", "xmp:Rating"),
}
_PLACED = {fields.read_key(field): targets[0] for field, targets in fields.EDITED_AS.items()}
#: The fields an index's read asks under `-struct` (the bake's: field_values.BAKE_PARAMS), whose lists and structures
#: ExifTool answers whole: a list of one is a list.
_STRUCTURED = frozenset(bake.FIELDS)
#: The group of the fields no JPEG holds: asked of one, answered as not held.
_CLIP_GROUP = "QuickTime"
#: What `held` refuses a header with, beside its blocks' own sentences.
NO_PICTURE = "It starts as a JPEG but holds no picture data that could be found; nothing was read from it."
TWO_XMP = "It holds two XMP segments; nothing was read from it."
#: What a packet the XMP read refuses is refused with: its reason inside.
NOT_READ_XMP = "Its XMP is not one TagPup reads: %s Nothing was read from it."
#: A text ExifTool's JSON answers as a number (its EscapeJSON), and its booleans.
_JSON_NUMBER = re.compile(r"-?(\d|[1-9]\d{1,14})(\.\d{1,16})?([eE][-+]?\d{1,3})?\Z", re.ASCII)
_JSON_TRUTH = ("true", "false")
#: An XMP date as ExifTool's read gives it back in EXIF's form (its ConvertXMPDate, 13.59): the whole text a date, a
#: T or a blank, the time, its seconds if any, blanks, then a zone or a fraction with none in it, a line break after it
#: allowed (Perl's `$`); any other text starting with a year has its dashes made colons, the rest kept as it is.
_XMP_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(:\d{2})?\s*(\S*)\n?\Z", re.ASCII)
_XMP_YEAR = re.compile(r"\d{4}(-\d{2}){0,2}", re.ASCII)


class _NotAPatch(Exception):
    pass


def stale_of(values):
    """The fields of `values` a patch leaves as they were: each XMP-only group's other copies, while its XMP value is
    not empty (fields.XMP_ONLY)."""
    return tuple(field for xmp_field, leaves in fields.XMP_ONLY.items() if fields.field_values(values.get(xmp_field))
                 for field in leaves if field in values)


def clip_stale_of(values):
    """The fields of `values` a clip's patch leaves as they were: each group's copies outside XMP (fields.XMP_ONLY),
    whatever its XMP value. A clip's write is its XMP alone; unlike a JPEG's (stale_of, #2433), a cleared value does not
    send the write to every copy: a clip has none TagPup writes."""
    return tuple(field for leaves in fields.XMP_ONLY.values() for field in leaves if field in values)


def new_packet(old, values):
    """(the clip's new XMP packet, the fields of `values` left stale) of a clip's save, `values` naming only
    fields.CLIP_FIELDS and fields.CLIP_IDENTITY (another raises ValueError: the caller refuses it before planning; the
    identity only the index's bake writes, field_values.clip_refused). `old` is the packet the clip's
    one XMP box holds (bytes, of any size: the journal's cap bounds a clip's patch, file_journal.PATCH_CAP), None for a
    clip with none, which is given xmp_packet.blank().
    The packet is `old` itself when it already holds the values (None, a clip with none and nothing to write). None when
    it is not a patch: a value it cannot spell, a packet the editor refuses (the clip waits for the whole-file rewrite).
    Raises Refused for a packet the editor built that fails its check (_checked)."""
    unknown = sorted(set(values) - fields.CLIP_FIELDS - set(fields.CLIP_IDENTITY))
    if unknown:
        raise ValueError("%s is not a field a clip's write names (fields.CLIP_FIELDS)" % unknown[0])
    stale = clip_stale_of(values)
    wanted = {field: texts for field, texts in values.items()
              if field not in stale and field not in fields.CLIP_OUTSIDE_XMP}
    base = xmp_packet.blank() if old is None else old
    try:
        changes = {name: _value(field, name, texts) for field, texts in wanted.items()
                   for _kind, name in fields.EDITED_AS[field]}
    except _NotAPatch as why:
        log.info("Not a clip's patch: %s", why)
        return None
    result = xmp_packet.edit(base, changes, grow=True)
    if not isinstance(result, containers.Edited):
        log.info("Not a clip's patch: %s", result.reason)
        return None
    if result.body == base:
        return old, stale
    return _checked(result.body, base, changes), stale


def _checked(packet, old, changes):
    """`packet`, what xmp_packet.edit(old, changes) built, once it passes xmp_packet.checked; raises Refused with the
    check's sentence for one that fails it: no write."""
    failed = xmp_packet.checked(packet, old, changes)
    if failed is not None:
        log.error("A packet the XMP editor built failed its check: %s", failed.reason)
        raise Refused(failed.reason)
    return packet


def _iso(text):
    found = _READ_DATE.match(text)
    if not found:
        raise _NotAPatch("The date %r is not one the own writer spells in XMP." % text)
    year, month, day, clock, fraction, zone = found.groups()
    return "%s-%s-%sT%s%s%s" % (year, month, day, clock, fraction or "", zone or "")


def _value(field, name, texts):
    """The value the editor is given for `name` from the journal's `texts` of `field`."""
    texts = fields.as_written(field, texts)
    if name in _LISTS:
        return texts
    if len(texts) > 1:
        raise _NotAPatch("%s is given %d values; it holds one." % (field, len(texts)))
    if not texts:
        return None
    if name in _STRUCTURES:
        try:
            return bake.structure(texts[0])
        except ValueError as why:
            raise _NotAPatch("The regions given are not a structure TagPup lays: %s." % why) from None
    if name in _ORIENTATIONS:
        try:
            return int(texts[0])
        except ValueError:
            raise _NotAPatch("The orientation %r is not a number." % texts[0]) from None
    return _iso(texts[0]) if name in _XMP_DATES else texts[0]


def _changes(values):
    """{kind: {name: (field, texts, only where held)}} of `values`."""
    unknown = sorted(set(values) - set(fields.EDITED_AS))
    if unknown:
        raise _NotAPatch("%s is not a field the own writer writes." % unknown[0])
    by_kind = {}
    for field, texts in values.items():
        for at, (kind, name) in enumerate(fields.EDITED_AS[field]):
            by_kind.setdefault(kind, {})[name] = (field, texts, at > 0)
    return by_kind


def _edited(kind, segment, header, wanted, grow=False, also=None):
    """The new body of `segment` (after its head, _EDITORS) with `wanted` made, and `also` ({name: value} the editor is
    given as it is: an EXIF's IFD0 packet, _ifd0_packet) (None: nothing to change), or raises _NotAPatch. `grow`, the
    rewrite's (new_file): the body may grow, a segment the photo lacks is made (an XMP one holding xmp_packet.blank,
    edited: a camera's photo given its first bake; an EXIF one holding exif_block.blank: a turn or a date of a photo
    saved with no EXIF), an XMP segment of NUL bytes (3 / 0 / 0 / 0, #2349) is given a blank packet."""
    if segment is None:
        if not any(fields.field_values(texts) for _field, texts, followed in wanted.values() if not followed):
            return None
        if not grow:
            raise _NotAPatch("The photo has no %s segment for the change: making one is a rewrite." % kind)
        blank = {"iptc": containers.IPTC_HEAD, "exif": exif_block.blank(wanted)}.get(kind) or xmp_packet.blank()
        return _body_edited(kind, blank, wanted, grow, made=True)
    body = header[segment.offset + 4 + len(_EDITORS[kind][1]):segment.end]
    if grow and kind == "xmp" and not body.strip(b"\0"):
        body = xmp_packet.blank()
    return _body_edited(kind, body, wanted, grow, also)


def _body_edited(kind, body, wanted, grow=False, also=None, made=False):
    """`body`, given to the `kind` editor, with `wanted` ({name: change}, a followed one where `body` holds it) and
    `also` made; None when nothing changes, but a `made` segment's; raises _NotAPatch or, for a block the editor built
    that is at fault (an XMP packet failing its check), Refused. An APP1 packet and an IFD0 one are edited alike."""
    editor = _EDITORS[kind][0]
    if any(followed for _field, _texts, followed in wanted.values()):
        held = editor.read(body)
        if isinstance(held, containers.Refusal):
            raise _NotAPatch(held.reason)
        wanted = {name: change for name, change in wanted.items() if not change[2] or name in held}
    changes = {name: _value(field, name, texts) for name, (field, texts, _followed) in wanted.items()}
    changes.update(also or {})
    if not changes:
        return None
    result = editor.edit(body, changes, grow=True) if grow and editor is not iptc_block else editor.edit(body, changes)
    if not isinstance(result, containers.Edited):
        if isinstance(result, containers.Refusal) and result.fault:
            # A fault of the writer, as a packet failing its check is (_checked): no write, never a rewrite.
            log.error("A block the %s editor built does not read back as written: %s", kind, result.reason)
            raise Refused(result.reason)
        raise _NotAPatch(result.reason)
    if result.length_changed and not grow:
        raise _NotAPatch("The change does not fit the %s segment." % kind)
    if result.body == body and not made:
        return None
    if editor is xmp_packet:
        _checked(result.body, body, changes)
    return result.body


def _exif_date(text):
    found = _XMP_DATE.match(text)
    if found:
        year, month, day, hour, minute, seconds, rest = found.groups()
        return "%s:%s:%s %s:%s%s%s" % (year, month, day, hour, minute, seconds or "", rest)
    return text.replace("-", ":") if _XMP_YEAR.match(text) else text


def _answered(value, structured=False):
    """`value` as ExifTool's JSON answers it: a text that reads as a number a number, "true" and "false" booleans, a
    list of one its one value; but `structured` (a field read with -struct), and in a structure, a list kept whole."""
    if isinstance(value, dict):
        return {field: _answered(item, True) for field, item in value.items()}
    if isinstance(value, list):
        items = [_answered(item, structured) for item in value]
        return items if structured or len(items) != 1 else items[0]
    if not isinstance(value, str):
        return value
    if value.lower() in _JSON_TRUTH:
        return value.lower() == _JSON_TRUTH[0]
    return json.loads(value) if _JSON_NUMBER.match(value) else value


def _packet_held(packet):
    """{name: value} xmp_packet.read answers of `packet` with its `also` ({} for one of NUL bytes, 3 / 0 / 0 / 0, which
    holds none, as ExifTool reads it), or a Refusal (NOT_READ_XMP)."""
    found = {} if not packet.strip(b"\0") else xmp_packet.read(packet, also=True)
    return containers.Refusal(NOT_READ_XMP % found.reason) if isinstance(found, containers.Refusal) else found


#: The XMP properties ExifTool reads at priority 0 (XMP.pm: the exif, tiff and exifEX tables' PRIORITY, xmp:CreateDate's
#: and xmp:ModifyDate's Priority). ExifTool keeps one tag of a name and numbers the others as copies, a tag found later
#: taking the name only at a priority no lower than its holder's; so of two packets' copies of one of these the first is
#: answered, of any other (dc's, xmp:Rating) the later.
_FIRST_COPY_KEPT = ("exif:", "tiff:", "exifEX:", "xmp:CreateDate", "xmp:ModifyDate")
#: The order `held` reads the blocks in: the EXIF first, read for the XMP too, which joins the packet it holds.
_READ_ORDER = ("exif", "iptc", "xmp")


def _xmp_held(layout, header, exif):
    """{name: value} of the photo's XMP as ExifTool reads it, or a Refusal: the packet the EXIF holds (`exif`,
    exif_block.held's PACKET: 39 / 0 / 0 / 0) and the APP1 packet, in file order, then the extension the APP1 packet
    names, joined by its GUID (xmp_packet.joined: 2,489 / 85 / 5 / 7), which ExifTool reads after every segment; a
    property two of them hold answered by the later, or by the earlier where ExifTool reads it at priority 0
    (_FIRST_COPY_KEPT: the photo_index JPEGs whose two packets differ in DateTimeOriginal)."""
    main = layout.of_kind("xmp")
    packets = [(segment.offset, header[segment.offset + 4 + len(containers.XMP_HEAD):segment.end]) for segment in main]
    if exif.get(exif_block.PACKET) is not None:
        packets.append((layout.of_kind("exif")[0].offset, exif[exif_block.PACKET]))
    values, named = {}, None

    def take(found):
        values.update({name: value for name, value in found.items()
                       if name not in values or not name.startswith(_FIRST_COPY_KEPT)})
    for at, packet in sorted(packets):
        found = _packet_held(packet)
        if isinstance(found, containers.Refusal):
            return found
        take(found)
        if main and at == main[0].offset:
            named = found.get(xmp_packet.EXTENDED)
    parts = [header[segment.offset + 4 + len(containers.XMP_EXTENSION_HEAD):segment.end]
             for segment in layout.of_kind("xmp-extension")]
    if parts or named is not None:
        extended = xmp_packet.joined(named, parts)
        found = extended if isinstance(extended, containers.Refusal) else _packet_held(extended)
        if isinstance(found, containers.Refusal):
            return found
        take(found)
    return values


def _block_held(kind, layout, header):
    """{name: value} its block's read arm answers of the header's segment of `kind` ({} for none), or a Refusal: the
    first of two EXIF segments (ExifTool's read answers the later copy of a tag both hold, but no live photo's later
    copy differs in a name read here: 0 of 73, 52 byte for byte the first, counted 2026-11-30; a write gives both the
    same values, _segments); the APP13 holding the IPTC block, by the layout's walk of its resources
    (containers.Segment.resources). XMP is _xmp_held's."""
    found = layout.of_kind(kind)
    if kind == "iptc":
        found = [each for each in found if each.holds_iptc]
        if len(found) > 1:
            return containers.Refusal("It holds two IPTC blocks, in two APP13 segments; nothing was read from it.")
    if not found:
        return {}
    body = header[found[0].offset + 4:found[0].end]
    return exif_block.held(body) if kind == "exif" else iptc_block.held(body, containers.walked_resources(found[0]))


def held(layout, header, wanted):
    """{fields.read_key(field): its value as ExifTool's JSON answers it} of each field of `wanted` the JPEG `header` holds
    (`layout`, its containers.Jpeg; `header`, its bytes up to its first scan's header's end, or to its last segment's
    for a file cut short), or a containers.Refusal: a file with no scan (NO_PICTURE), two XMP segments (TWO_XMP), or a
    block its read arm refuses (an XMP packet: NOT_READ_XMP; an extension: xmp_packet.joined's). A field read where neither fields.EDITED_AS nor READ_AS places it raises ValueError."""
    places = {}
    for field in wanted:
        place = READ_AS.get(fields.read_key(field)) or _PLACED.get(fields.read_key(field))
        if place is None and field.split(":")[0] != _CLIP_GROUP:
            raise ValueError("%s is not a field the JPEG reader reads" % field)
        places[field] = place
    if not layout.has_picture:
        return containers.Refusal(NO_PICTURE)
    if len(layout.of_kind("xmp")) > 1:
        return containers.Refusal(TWO_XMP)
    kinds = {place[0] for place in places.values() if place}
    kinds |= {"exif"} if "xmp" in kinds else set()
    blocks = {}
    for kind in (each for each in _READ_ORDER if each in kinds):
        blocks[kind] = (_xmp_held(layout, header, blocks["exif"]) if kind == "xmp"
                        else _block_held(kind, layout, header))
        if isinstance(blocks[kind], containers.Refusal):
            return blocks[kind]
    row = {}
    for field, place in places.items():
        value = blocks[place[0]].get(place[1]) if place else None
        if value is not None:
            key = fields.read_key(field)
            row[key] = _answered(_exif_date(value) if place[1] in _XMP_DATES else value, key in _STRUCTURED)
    return row


def _extended(layout, header):
    """(the main packet, the extended packet its extension segments join into) of a photo holding an extension; None
    for one holding none. Raises _NotAPatch for one that cannot be joined (xmp_packet.joined's sentence)."""
    parts = [header[segment.offset + 4 + len(containers.XMP_EXTENSION_HEAD):segment.end]
             for segment in layout.of_kind("xmp-extension")]
    if not parts:
        return None
    main = layout.of_kind("xmp")
    packet = header[main[0].offset + 4 + len(containers.XMP_HEAD):main[0].end] if main else b""
    found = _packet_held(packet) if main else {}
    extended = xmp_packet.joined(found.get(xmp_packet.EXTENDED) if isinstance(found, dict) else None, parts)
    if isinstance(extended, containers.Refusal):
        raise _NotAPatch("Its extended XMP cannot be read: %s" % extended.reason)
    return packet, extended


def _extension_kept(layout, header, wanted):
    """`wanted` ({name: change} of the XMP a write changes, or changes where held; None for none) less the names the
    photo's extended XMP holds at the value written: nothing to write, and the main packet is given no second copy (a
    write repeated after the library's split moved a property there). None when it holds one at another value: an edit
    of the main packet alone would leave that copy, which ExifTool's read answers after the main packet's (_xmp_held),
    so the extension is joined into the packet (_xmp_rewritten), never by a patch. Raises _NotAPatch when it cannot be
    joined to be told. The extension itself is never edited here: kept byte for byte, its GUID and digest still those
    the main packet names."""
    found = _extended(layout, header) if wanted else None
    if found is None:
        return wanted
    extended = found[1]
    held = xmp_packet.read(extended)
    if isinstance(held, containers.Refusal):
        raise _NotAPatch("Its extended XMP cannot be read: %s" % held.reason)
    both = sorted(set(wanted) & set(held))
    for name in both:
        field, texts, _followed = wanted[name]
        same = xmp_packet.edit(extended, {name: _value(field, name, texts)})
        if not isinstance(same, containers.Edited) or same.body != extended:
            return None
    return {name: change for name, change in wanted.items() if name not in both}


def _xmp_rewritten(layout, header, segment, wanted):
    """(the new body of the XMP `segment` a rewrite lays, None for no change; whether the photo's extension is joined
    into it, its segments then dropped) of a write of `wanted` ({name: change}): the main packet edited and the
    extension kept (_extension_kept), unless the extension holds a property written at another value or the main packet
    grows past its segment beside it: then the extension joined into it (xmp_packet.rejoined), the whole edited and
    split anew by _xmp_segments, as ExifTool's write lays it. Raises _NotAPatch, or Refused for a packet that fails its
    check."""
    kept = _extension_kept(layout, header, wanted)
    if kept is not None:
        body = _edited("xmp", segment, header, kept, grow=True)
        if body is None or len(body) <= xmp_packet.MAIN_MOST or not layout.of_kind("xmp-extension"):
            return body, False
    main, extended = _extended(layout, header)
    whole = xmp_packet.rejoined(main, extended)
    if isinstance(whole, containers.Refusal):
        raise _NotAPatch("Its extended XMP cannot be joined into its packet: %s" % whole.reason)
    return _body_edited("xmp", whole, wanted, grow=True, made=True), True


def _ifd0_packet(segment, header, xmp, grow):
    """{exif_block.PACKET: the XMP packet the EXIF `segment`'s IFD0 holds, edited with `xmp` (the write's XMP changes,
    {name: change}), as the APP1 packet is (_body_edited: a followed property where this packet holds it, its padding
    paying for a patch, grown by the rewrite, checked)}; {} for no EXIF, no packet or no change. A bake's properties are
    the APP1 packet's alone (xmp_packet.BAKE): none of the 39 / 0 / 0 / 0 IFD0 packets holds one (counted 2026-11-30),
    and ExifTool's write never gives it one. Raises _NotAPatch where whether it holds one cannot be told
    (exif_block.packet refuses the block), as for a change that does not fit."""
    xmp = {name: change for name, change in (xmp or {}).items() if name not in xmp_packet.BAKE}
    if segment is None or not xmp:
        return {}
    found = exif_block.packet(header[segment.offset + 4:segment.end])
    if isinstance(found, containers.Refusal):
        raise _NotAPatch("Whether its EXIF holds an XMP packet cannot be told: %s" % found.reason)
    edited = None if found is None else _body_edited("xmp", found, xmp, grow)
    return {} if edited is None else {exif_block.PACKET: edited}


def _segments(layout, kind):
    """The segments of `kind` a write edits: every EXIF segment (_EDITORS' one per kind but EXIF, which a photo may hold
    twice: the module); of two APP13 (0 / 2 / 0 / 3) the one holding the IPTC block, the other kept byte for byte (two
    APP13 with no IPTC block, 0 live, are no write of the library's: _NotAPatch, ExifTool's until J3c); the one XMP
    segment; (None,) for none."""
    found = layout.of_kind(kind)
    if kind == "iptc" and len(found) > 1:
        holder = [each for each in found if each.holds_iptc]
        if not holder:
            raise _NotAPatch("Its APP13 segments hold no IPTC block to edit or to make.")
        return holder[:1]
    if len(found) > 1 and kind != "exif":
        raise ValueError("a header holding two %s segments is not a write's (in_place._header_of)" % kind)
    return found or (None,)


def new_header(layout, header, values):
    """(`header` with `values` written into its segments, the fields of `values` left stale), or None for a write that
    is not a patch. `layout` is the containers.Jpeg of `header`, the bytes up to its first scan's header's end, as
    `in_place._header_of` answers them: it refuses a header holding two segments of a patched kind but two EXIF and two APP13 as Photoshop splits one (_segments).
    Raises Refused for an XMP packet the editor built that fails its check (_checked): no write, not even a rewrite."""
    try:
        stale = stale_of(values)
        by_kind = _changes({field: texts for field, texts in values.items() if field not in stale})
        xmp = _with_exif(by_kind)
        if "xmp" in by_kind:
            by_kind["xmp"] = _extension_kept(layout, header, by_kind["xmp"])
            if by_kind["xmp"] is None:
                raise _NotAPatch("Its extended XMP holds a property written at another value: the rewrite joins it.")
        written = bytearray(header)
        for kind, wanted in by_kind.items():
            for segment in _segments(layout, kind):
                body = _edited(kind, segment, header, wanted,
                               also=_ifd0_packet(segment, header, xmp, False) if kind == "exif" else None)
                if body is not None:
                    written[segment.offset + 4 + len(_EDITORS[kind][1]):segment.end] = body
        assert len(written) == len(header), "a patch changed the header's length"
        return bytes(written), stale
    except _NotAPatch as why:
        log.info("Not a patch in place: %s", why)
        return None


def _with_exif(by_kind):
    """The XMP changes of `by_kind` (_changes), None for none; where there are some, `by_kind` is given an EXIF entry
    (no change of its own) so that each EXIF segment is visited for the IFD0 packet it may hold (_ifd0_packet)."""
    xmp = by_kind.get("xmp")
    if xmp:
        by_kind.setdefault("exif", {})
    return xmp


def new_file(layout, header, values):
    """(the header of a new file holding `values`, the fields of `values` it leaves as they were: none), or a
    containers.Refusal, its sentence, when the rewrite is not the library's (the module). `layout` and `header` as
    new_header's (in_place._header_of answers no header holding two segments of an edited kind, or bytes an IPTC edit
    does not lay again). Raises Refused for an XMP packet the editor built that fails its check (_checked)."""
    try:
        bodies, by_kind = [], _changes(values)
        xmp = _with_exif(by_kind)
        # The kinds in ExifTool's order, so a segment made for each lies where its write lays it: IPTC, then XMP.
        for kind in sorted(by_kind, key=_READ_ORDER.index):
            for segment in _segments(layout, kind):
                if kind == "xmp":
                    body, joined = _xmp_rewritten(layout, header, segment, by_kind[kind])
                    bodies += [(each, b"") for each in layout.of_kind("xmp-extension") if joined]
                else:
                    body = _edited(kind, segment, header, by_kind[kind], grow=True,
                                   also=_ifd0_packet(segment, header, xmp, True) if kind == "exif" else None)
                if body is not None:
                    bodies.append((segment, _xmp_segments(body) if kind == "xmp" else _segment_of(kind, body)))
        return _laid_out(layout, header, bodies), ()
    except _NotAPatch as why:
        log.info("Not the library's rewrite: %s", why)
        return containers.Refusal(str(why))


def _segment_of(kind, body):
    """The bytes of a `kind` segment holding `body` (after its head): marker, length, head, body."""
    whole = _EDITORS[kind][1] + body
    if len(whole) > containers.MOST_BODY:
        raise _NotAPatch("The %s segment would hold %d bytes, over the %d one holds." % (kind, len(whole),
                                                                                       containers.MOST_BODY))
    return bytes((0xFF, _MARKERS[kind])) + (len(whole) + 2).to_bytes(2, "big") + whole


def _xmp_segments(packet):
    """The bytes of the XMP segment holding `packet`, an edit grown, and of the extension segments after it where it
    is over one (xmp_packet.split, ExifTool's rule: of the J3a census, 69 / 37 / 61 operations, a keyword added, the last
    keyword taken off, a caption set, counted 2026-11-30). _NotAPatch where split refuses it (a packet naming an extension
    already, which a second would leave named by no GUID: _xmp_rewritten joins the photo's extension into the packet
    before one outgrows its segment); Refused for a split that does not read back, a fault of the writer's (_checked)."""
    found = xmp_packet.split(packet)
    if isinstance(found, containers.Refusal):
        if found.fault:
            log.error("An XMP packet the writer split does not read back: %s", found.reason)
            raise Refused(found.reason)
        raise _NotAPatch(found.reason)
    main, extended = found
    head = containers.XMP_EXTENSION_HEAD
    return _segment_of("xmp", main) + b"".join(bytes((0xFF, _MARKERS["xmp"])) + (len(head + part) + 2).to_bytes(2, "big")
                                               + head + part for part in xmp_packet.parts(extended or b""))


def _laid_out(layout, header, bodies):
    """`header` laid again: each segment of `layout` as it is, or as `bodies` ([(its segment, None for one made; its
    new bytes)]) makes it, the bytes before and between them kept (the SOI first), an EXIF segment made laid before the
    first that is no APP0, another made before the first that is no APP0-APP12; the MPF's offsets moved by the change
    in length after it (_mpf_moved)."""
    made = {segment.offset: whole for segment, whole in bodies if segment is not None}
    new = [(_BEFORE_NEW_EXIF if whole[4:4 + len(containers.EXIF_HEAD)] == containers.EXIF_HEAD else _BEFORE_NEW, whole)
           for segment, whole in bodies if segment is None]
    pieces, at = [], 0      # (its segment, None for one made; its bytes now; their length before)
    for segment in layout.segments:
        kept = header[at:segment.offset]
        here = b"".join(whole for after, whole in new if segment.marker not in after)
        if here:
            pieces.append((None, kept + here, len(kept)))      # what was kept first (the SOI), then the segments made
            new, kept, at = [(after, whole) for after, whole in new if segment.marker in after], b"", segment.offset
        pieces.append((segment, kept + made.get(segment.offset, header[segment.offset:segment.end]), segment.end - at))
        at = segment.end
    for index, (segment, whole, length) in enumerate(pieces):
        if segment is not None and segment.marker == _MPF_MARKER and header[segment.offset + 4:].startswith(_MPF_HEAD):
            moved = sum(len(later) - before for _each, later, before in pieces[index + 1:])
            if moved:
                pieces[index] = (segment, _mpf_moved(whole, len(whole) - segment.size, moved), length)
            break
    return b"".join(whole for _segment, whole, _length in pieces)


def _mpf_moved(whole, start, moved):
    """`whole` with the MPF segment in it from `start` holding each image's offset but the first's (0: the file's own
    picture) moved by `moved` bytes: the offsets count from the MPF's TIFF header to the bytes after the first EOI,
    which a segment grown, shrunk or made after it moves. Raises _NotAPatch for an MPF index it does not read."""
    tiff = bytearray(whole[start + 4 + len(_MPF_HEAD):])
    head = containers.tiff_head(bytes(tiff))
    found = containers.ifd(bytes(tiff), head[1], head[0]) if head else None
    entries = [entry for entry in (found[0] if found else ()) if entry[0] == _MP_ENTRY]
    if len(entries) != 1 or entries[0][2] % 16 or entries[0][4] + entries[0][2] > len(tiff):
        raise _NotAPatch("Its MPF index cannot be read to move its offsets.")
    order, (_tag, _type, count, _raw, at) = head[0], entries[0]
    for each in range(at + 8, at + count, 16):
        offset = struct.unpack(order + "I", tiff[each:each + 4])[0]
        if offset:
            tiff[each:each + 4] = struct.pack(order + "I", offset + moved)
    return whole[:start + 4 + len(_MPF_HEAD)] + bytes(tiff)
