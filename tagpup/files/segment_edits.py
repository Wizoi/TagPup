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
again by its charset rule --, an IPTC segment and an XMP segment the photo lacks made where ExifTool's write lays each
(_LAID_AFTER: after the photo's EXIF and APP13 segments and an APP0 that follows them, IPTC then XMP; an XMP one is a
camera's photo before its first bake or save, xmp_packet.blank edited), an XMP segment of NUL bytes given a packet, an extended XMP joined and split anew (above), and an MPF's offsets
moved by the change in length of the segments after it; every other segment and every byte between them kept. A
containers.Refusal, its sentence, when the rewrite is not the library's: a field no editor writes, a block an editor
refuses (a new entry of the Exif IFD among them), an EXIF or IPTC segment grown past what one
holds, an MPF it does not read; the caller refuses the write with it, nothing written (field_values,
WRITE_REFUSED).
The caller (in_place.rewrite) writes the new file beside the photo with every byte after the header copied.

`new_png(layout, values)` is a PNG's rewrite (P1 cut 2): ([(start, end, the new chunk's bytes)], the fields left as
they were: none), or a containers.Refusal, its sentence. Each block is edited as a JPEG's rewrite edits it, grown where
it must be, every copy `values` names written (DECISIONS 2026-11-03, A REWRITE REFRESHES EVERY COPY: a PNG's rewrite
leaves no record of a stale copy, so one left stale would read as another program's change after a crash): its XMP
packet in its iTXt, grown by what the change needs and no reserve (the 26 live packets hold one line break of padding,
ExifTool's way in a PNG); its IPTC in its zTXt profile (_png_profile); its eXIf, an Exif IFD made for a date where it
holds none (exif_block._made). Each chunk is replaced where it stands, its CRC laid; one it lacks is laid before the
first IDAT, XMP then IPTC then eXIf, where ExifTool's write lays them. A turn of a PNG with no eXIf is refused
(png_turn_refused), where ExifTool's write would make one; so is a write of a field chunk lying after its first IDAT
(PNG_AFTER_PICTURE): the rewrite reads and edits the bytes before its picture alone, and copies the rest whole. Every
other chunk, the IDAT run among them, keeps its bytes.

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
import collections
import json
import logging
import re
import struct
import zlib

from tagpup.core import fields
from tagpup.core.result import Refused
from tagpup.files import bake, containers, exif_block, iptc_block, xmp_packet

log = logging.getLogger(__name__)

#: kind: its editor.
_EDITORS = {"exif": exif_block, "iptc": iptc_block, "xmp": xmp_packet}
#: kind: the bytes of a segment's body before what its editor is given (_body_of, _segment_of): an XMP extension's head
#: is its signature alone, its GUID, length and offset part of what xmp_packet.parts answers.
_HEADS = {"exif": b"", "iptc": b"", "xmp": containers.XMP_HEAD, "xmp-extension": containers.XMP_EXTENSION_HEAD}
#: kind: the marker of its segment.
_MARKERS = {"exif": 0xE1, "xmp": 0xE1, "xmp-extension": 0xE1, "iptc": 0xED}
#: kind: the kinds of segment one the rewrite makes is laid after, every one the photo holds, as ExifTool's write makes
#: EXIF, then APP13, then XMP (Writer.pl, WriteJPEG, 13.59): each before the first segment that is no APP0 (_APP0) and
#: has none of these kinds at or after it (_place_of). So a made IPTC goes before an XMP segment that leads the header,
#: and a made XMP before an APP2 (an ICC profile, an MPF index) after the EXIF.
_LAID_AFTER = {"exif": ("exif",), "iptc": ("exif", "iptc"), "xmp": ("exif", "iptc", "xmp", "xmp-extension")}
#: APP0's marker (JFIF, JFXX): ExifTool makes no segment before one.
_APP0 = 0xE0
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
#: The fields an index's read answers as ExifTool's `-struct` does (the bake's: field_values.BAKE_FIELDS), whose lists
#: and structures are answered whole: a list of one is a list.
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
#: The one copy a rewrite leaves unwritten rather than refuse the write (owner, 2026-12-07, #3782): EXIF's XPKeywords
#: of a JPEG whose EXIF holds none and whose IFD0 has no place for a new entry, its entries out of tag order
#: (exif_block.no_place: the editor never reorders a table another program wrote). The keywords are in the XMP and
#: IPTC copies the same write gives them, and nothing reads an XPKeywords a photo does not hold; one it holds is
#: written as every copy is. new_file answers it among the fields left as they were, which the journal records as the
#: file holding (fields.as_patched), and file_changes reads a file a crash left unrecorded by it too (_leaves).
LEFT_WITHOUT_PLACE = "EXIF:XPKeywords"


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
    return tuple(field for field in values if fields.read_key(field) in fields.OUTSIDE_XMP)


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


def _body_of(kind, segment, header):
    """The body of the JPEG `segment` of `kind` after its head (_HEADS), None for no segment."""
    return None if segment is None else header[segment.offset + 4 + len(_HEADS[kind]):segment.end]


def _edited(kind, body, wanted, grow=False, also=None, reserve=xmp_packet.RESERVE, limit=None):
    """`body`, a block of `kind` (a JPEG segment's after its head, _body_of; a PNG chunk's, new_png; None for none), with
    `wanted` made, and `also` ({name: value} the editor is given as it is: an EXIF's IFD0 packet, _ifd0_packet) (None:
    nothing to change), or raises _NotAPatch. `grow`, a rewrite's (new_file, new_png): the body may grow, an XMP packet
    by `reserve` bytes of padding; a block the photo lacks is made (an XMP one holding xmp_packet.blank, edited: a
    camera's photo given its first bake; an EXIF one holding exif_block.blank: a turn or a date of a photo saved with
    no EXIF); an XMP segment of NUL bytes (3 / 0 / 0 / 0, #2349) is given a blank packet. `limit`, the most bytes an
    EXIF block may hold, given for a TIFF's (_tiff_exif); a JPEG's or a PNG's is its segment's (exif_block.LIMIT)."""
    if body is None:
        if not any(fields.field_values(texts) for _field, texts, followed in wanted.values() if not followed):
            return None
        if not grow:
            raise _NotAPatch("The photo has no %s segment for the change: making one is a rewrite." % kind)
        blank = {"iptc": containers.IPTC_HEAD, "exif": exif_block.blank(wanted)}.get(kind) or xmp_packet.blank()
        return _body_edited(kind, blank, wanted, grow, made=True, limit=limit)
    if grow and kind == "xmp" and not body.strip(b"\0"):
        body = xmp_packet.blank()
    return _body_edited(kind, body, wanted, grow, also, reserve=reserve, limit=limit)


def _body_edited(kind, body, wanted, grow=False, also=None, made=False, reserve=xmp_packet.RESERVE, limit=None):
    """`body`, given to the `kind` editor, with `wanted` ({name: change}, a followed one where `body` holds it) and
    `also` made; None when nothing changes, but a `made` segment's; raises _NotAPatch or, for a block the editor built
    that is at fault (an XMP packet failing its check), Refused. An APP1 packet and an IFD0 one are edited alike.
    `reserve`, the padding a grown XMP packet is given (the XMP editor's alone)."""
    editor = _EDITORS[kind]
    if any(followed for _field, _texts, followed in wanted.values()):
        held = editor.read(body)
        if isinstance(held, containers.Refusal):
            raise _NotAPatch(held.reason)
        wanted = {name: change for name, change in wanted.items() if not change[2] or name in held}
    changes = {name: _value(field, name, texts) for name, (field, texts, _followed) in wanted.items()}
    changes.update(also or {})
    if not changes:
        return None
    if grow and editor is xmp_packet:
        result = editor.edit(body, changes, grow=True, reserve=reserve)
    elif limit is not None:
        result = editor.edit(body, changes, grow=True, limit=limit)
    else:
        result = editor.edit(body, changes, grow=True) if grow and editor is not iptc_block else editor.edit(body, changes)
    if not isinstance(result, containers.Edited):
        _refused(kind, result)
    if result.length_changed and not grow:
        raise _NotAPatch("The change does not fit the %s segment." % kind)
    if result.body == body and not made:
        return None
    if editor is xmp_packet:
        _checked(result.body, body, changes)
    return result.body


def _refused(kind, result):
    """Raise for `result`, an editor's answer for a `kind` block that is no edit (a containers.Refusal or another answer
    holding its `reason`: an edit's, xmp_packet.split's), the one place an editor's refusal is told: one with `fault` (a
    block it built that does not read back as written, as a packet failing its check, _checked) Refused, no write and
    never a rewrite; any other _NotAPatch, its sentence."""
    if getattr(result, "fault", False):
        log.error("A block the %s editor built does not read back as written: %s", kind, result.reason)
        raise Refused(result.reason)
    raise _NotAPatch(result.reason)


def exif_date(text):
    """An XMP date as ExifTool's read gives it back in EXIF's form (_XMP_DATE); a clip's QuickTime date too
    (clip_fields)."""
    found = _XMP_DATE.match(text)
    if found:
        year, month, day, hour, minute, seconds, rest = found.groups()
        return "%s:%s:%s %s:%s%s%s" % (year, month, day, hour, minute, seconds or "", rest)
    return text.replace("-", ":") if _XMP_YEAR.match(text) else text


def answered(value, structured=False):
    """`value` as ExifTool's JSON answers it: a text that reads as a number a number, "true" and "false" booleans, a
    list of one its one value; but `structured` (a field read with -struct), and in a structure, a list kept whole. The
    one shaping of a read's value, a photo's and a clip's (clip_fields)."""
    if isinstance(value, dict):
        return {field: answered(item, True) for field, item in value.items()}
    if isinstance(value, list):
        items = [answered(item, structured) for item in value]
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
#: The tags whose values a TIFF's read takes (containers.read's `kept`, given by in_place.header_held): those
#: exif_block.held reads, in whichever IFD (its FIELDS, READ and GPS).
TIFF_KEPT = frozenset([tag for _where, tag, _kind in exif_block.FIELDS.values()]
                      + [tag for tag, _kind in exif_block.READ.values()]
                      + [tag for pair in exif_block.GPS.values() for tag in pair[:2]])
#: The order `held` reads the blocks in: the EXIF first, read for the XMP too, which joins the packet it holds.
_READ_ORDER = ("exif", "iptc", "xmp")


def _jpeg_xmp_held(layout, header, exif):
    """_xmp_held's answer of a JPEG: the packet its EXIF holds (`exif`, exif_block.held's PACKET: 39 / 0 / 0 / 0) and its
    APP1 packet, the main one, in file order, then its extension segments."""
    main = layout.of_kind("xmp")
    packets = [(segment.offset, header[segment.offset + 4 + len(containers.XMP_HEAD):segment.end], True)
               for segment in main]
    if exif.get(exif_block.PACKET) is not None:
        packets.append((layout.of_kind("exif")[0].offset, exif[exif_block.PACKET], False))
    parts = [header[segment.offset + 4 + len(containers.XMP_EXTENSION_HEAD):segment.end]
             for segment in layout.of_kind("xmp-extension")]
    return _xmp_held([(packet, is_main) for _at, packet, is_main in sorted(packets)], parts)


def _xmp_held(packets, parts=()):
    """{name: value} of a photo's XMP as ExifTool reads it, or a Refusal: its `packets` ([(packet, whether it is the
    main one, which names the extension)] in file order: a JPEG's EXIF and APP1 packets, a PNG's eXIf and iTXt ones),
    then the extension `parts` the main packet names, joined by its GUID (xmp_packet.joined: 2,489 / 85 / 5 / 7), which
    ExifTool reads after every segment; a property two of them hold answered by the later, or by the earlier where
    ExifTool reads it at priority 0 (_FIRST_COPY_KEPT: the photo_index JPEGs whose two packets differ in
    DateTimeOriginal). The one joining of a photo's packets."""
    values, named = {}, None

    def take(found):
        values.update({name: value for name, value in found.items()
                       if name not in values or not name.startswith(_FIRST_COPY_KEPT)})
    for packet, is_main in packets:
        found = _packet_held(packet)
        if isinstance(found, containers.Refusal):
            return found
        take(found)
        if is_main:
            named = found.get(xmp_packet.EXTENDED)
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
    places = _places(wanted)
    if not layout.has_picture:
        return containers.Refusal(NO_PICTURE)
    if len(layout.of_kind("xmp")) > 1:
        return containers.Refusal(TWO_XMP)
    blocks = {}
    for kind in _kinds(places):
        blocks[kind] = (_jpeg_xmp_held(layout, header, blocks["exif"]) if kind == "xmp"
                        else _block_held(kind, layout, header))
        if isinstance(blocks[kind], containers.Refusal):
            return blocks[kind]
    return _row(places, blocks)


def held_in(blocks, wanted, bare=None):
    """`held`'s answer of a PNG or a TIFF, whose `blocks` are its layout's (containers.Png.blocks, TiffFile.blocks: an
    EXIF segment's body, an APP13 body, an XMP packet, each found where the format keeps it, in file order), read by
    the same three read arms as a JPEG's, two packets (a PNG's own and one in its eXIf's IFD0: 0 of the 26 PNGs; a
    TIFF's XMP is IFD0's, 17 of 17) joined as a JPEG's are (_xmp_held); or a Refusal: its layout's or a block's read
    arm's. `bare`: the EXIF is a bare IFD's bytes, (the offset of IFD0, its byte order) (exif_block.held's; a clip's
    MVTG, clip_fields)."""
    places = _places(wanted)
    if isinstance(blocks, containers.Refusal):
        return blocks
    read = {}
    for kind in _kinds(places):
        body = blocks.get(kind)
        if kind == "xmp":
            packets = {"xmp": body, "exif": read["exif"].get(exif_block.PACKET)}
            read[kind] = _xmp_held([(packets[each], False) for each in blocks if packets.get(each) is not None])
        else:
            read[kind] = ({} if body is None else exif_block.held(body, bare) if kind == "exif"
                          else iptc_block.held(body))
        if isinstance(read[kind], containers.Refusal):
            return read[kind]
    return _row(places, read)


def reads(field):
    """Does the photo reader read `field` (placed by READ_AS or _PLACED)? Of a field it does not, `held_in` raises."""
    return (fields.read_key(field) in READ_AS) or (fields.read_key(field) in _PLACED)


def _places(wanted):
    """{field: (its block's kind, the name its read arm answers it by), None for a clip's} of each field of `wanted`;
    raises ValueError for a field neither fields.EDITED_AS nor READ_AS places."""
    places = {}
    for field in wanted:
        place = READ_AS.get(fields.read_key(field)) or _PLACED.get(fields.read_key(field))
        if place is None and field.split(":")[0] != _CLIP_GROUP:
            raise ValueError("%s is not a field the photo reader reads" % field)
        places[field] = place
    return places


def _kinds(places):
    """The kinds of block `places` are read from, in _READ_ORDER: the EXIF too for the XMP, which joins its packet."""
    kinds = {place[0] for place in places.values() if place}
    kinds |= {"exif"} if "xmp" in kinds else set()
    return [kind for kind in _READ_ORDER if kind in kinds]


def _row(places, blocks):
    """{fields.read_key(field): its value as ExifTool's JSON answers it} of each field of `places` its block holds."""
    row = {}
    for field, place in places.items():
        value = blocks[place[0]].get(place[1]) if place else None
        if value is not None:
            key = fields.read_key(field)
            row[key] = answered(exif_date(value) if place[1] in _XMP_DATES else value, key in _STRUCTURED)
    return row


def _extended(layout, header):
    """(the main packet, the extended packet its extension segments join into) of a photo holding an extension; None
    for one holding none. Raises _NotAPatch for one that cannot be joined (xmp_packet.joined's sentence)."""
    parts = [_body_of("xmp-extension", segment, header) for segment in layout.of_kind("xmp-extension")]
    if not parts:
        return None
    main = layout.of_kind("xmp")
    packet = _body_of("xmp", main[0], header) if main else b""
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
        body = _edited("xmp", _body_of("xmp", segment, header), kept, grow=True)
        if body is None or len(body) <= xmp_packet.MAIN_MOST or not layout.of_kind("xmp-extension"):
            return body, False
    main, extended = _extended(layout, header)
    whole = xmp_packet.rejoined(main, extended)
    if isinstance(whole, containers.Refusal):
        raise _NotAPatch("Its extended XMP cannot be joined into its packet: %s" % whole.reason)
    return _body_edited("xmp", whole, wanted, grow=True, made=True), True


def _ifd0_packet(body, xmp, grow):
    """{exif_block.PACKET: the XMP packet the EXIF `body`'s IFD0 holds, edited with `xmp` (the write's XMP changes,
    {name: change}), as the APP1 packet is (_body_edited: a followed property where this packet holds it, its padding
    paying for a patch, grown by the rewrite, checked)}; {} for no EXIF, no packet or no change. A bake's properties are
    the APP1 packet's alone (xmp_packet.BAKE): none of the 39 / 0 / 0 / 0 IFD0 packets holds one (counted 2026-11-30),
    and ExifTool's write never gives it one. Raises _NotAPatch where whether it holds one cannot be told
    (exif_block.packet refuses the block), as for a change that does not fit."""
    xmp = {name: change for name, change in (xmp or {}).items() if name not in xmp_packet.BAKE}
    if body is None or not xmp:
        return {}
    found = exif_block.packet(body)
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
                old = _body_of(kind, segment, header)
                body = _edited(kind, old, wanted, also=_ifd0_packet(old, xmp, False) if kind == "exif" else None)
                if body is not None:
                    written[segment.offset + 4 + len(_HEADS[kind]):segment.end] = body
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


def _without_place(layout, header, by_kind):
    """(LEFT_WITHOUT_PLACE,), its change taken out of `by_kind` (_changes), when the rewrite gives it a value and the
    photo's EXIF segments hold none of it and one has no place for it (exif_block.no_place); () else: written as every
    copy is, or refused by the editor in its words."""
    name = fields.EDITED_AS[LEFT_WITHOUT_PLACE][0][1]
    change = by_kind.get("exif", {}).get(name)
    if change is None or not fields.field_values(change[1]):
        return ()
    blocks = [_body_of("exif", segment, header) for segment in layout.of_kind("exif")]
    if not any(exif_block.no_place(body, name) for body in blocks):
        return ()
    if any(name in held for held in map(exif_block.read, blocks) if not isinstance(held, containers.Refusal)):
        return ()
    del by_kind["exif"][name]
    return (LEFT_WITHOUT_PLACE,)


def refusal_of(values):
    """A containers.Refusal, its sentence, of a write of `values` the converter does not take whatever the photo's
    layout -- a field no editor writes, more than one text in a field holding one, a value its editor cannot spell
    (_changes, then _value of every name each field is written as) --; None for one it takes. new_file asks it first;
    a stand-in for the rewrite (tests/files_table.py) refuses as the library does by it."""
    try:
        for names in _changes(values).values():
            for name, (field, texts, _only_where_held) in names.items():
                _value(field, name, texts)
    except _NotAPatch as why:
        return containers.Refusal(str(why))
    return None


def new_file(layout, header, values):
    """(the header of a new file holding `values`, the fields of `values` it leaves as they were: none but an
    XPKeywords it has no place for, LEFT_WITHOUT_PLACE), or a
    containers.Refusal, its sentence, when the rewrite is not the library's (the module). `layout` and `header` as
    new_header's (in_place._header_of answers no header holding two segments of an edited kind, or bytes an IPTC edit
    does not lay again). Raises Refused for an XMP packet the editor built that fails its check (_checked)."""
    refused = refusal_of(values)
    if refused is not None:
        log.info("Not the library's rewrite: %s", refused.reason)
        return refused
    try:
        bodies, by_kind = [], _changes(values)
        stale = _without_place(layout, header, by_kind)
        xmp = _with_exif(by_kind)
        # The kinds in ExifTool's order, so the segments made at one place lie as its write lays them: IPTC, then XMP.
        for kind in sorted(by_kind, key=_READ_ORDER.index):
            for segment in _segments(layout, kind):
                if kind == "xmp":
                    body, joined = _xmp_rewritten(layout, header, segment, by_kind[kind])
                    bodies += [("xmp-extension", each, b"") for each in layout.of_kind("xmp-extension") if joined]
                else:
                    old = _body_of(kind, segment, header)
                    body = _edited(kind, old, by_kind[kind], grow=True,
                                   also=_ifd0_packet(old, xmp, True) if kind == "exif" else None)
                if body is not None:
                    bodies.append((kind, segment, _xmp_segments(body) if kind == "xmp" else _segment_of(kind, body)))
        return _laid_out(layout, header, bodies), stale
    except _NotAPatch as why:
        log.info("Not the library's rewrite: %s", why)
        return containers.Refusal(str(why))


#: The kinds of a PNG's field chunks, in the order a write lays the ones it makes before the first IDAT (ExifTool's), and
#: each one's chunk: its type and the head before its body (PNG text chunks: the keyword, a NUL; an iTXt's compression
#: flag and method, then its language and translated keyword, both empty, as the 26 live ones are).
_PNG_ORDER = ("xmp", "iptc", "exif")
_PNG_CHUNKS = {"xmp": (b"iTXt", containers.PNG_XMP.encode("latin-1") + b"\0\0\0\0\0"),
               "iptc": (b"zTXt", containers.PNG_IPTC.encode("latin-1") + b"\0\0"), "exif": (b"eXIf", b"")}
#: Why a turn of a PNG holding no eXIf is refused (2 of the 26 live PNGs): ExifTool's write makes one; the library's
#: makes no chunk for a turn (the plan's P1).
PNG_TURN_REFUSED = "It is a PNG holding no EXIF (eXIf chunk) for its orientation, and TagPup makes none for a turn."
#: Why a write of a field chunk lying after a PNG's first IDAT is refused (0 of the 26 live PNGs hold one there; libpng's
#: png_write_end lays text after the picture): the rewrite edits the bytes before the picture alone, and the picture --
#: its first IDAT to the file's end (containers.Png.picture) -- is copied whole and checked unchanged.
PNG_AFTER_PICTURE = "Its PNG %s chunk lies after its picture data (its IDAT chunks), where TagPup does not write."


def png_turn_refused(blocks, values):
    """PNG_TURN_REFUSED for a write of an orientation (fields.ORIENTATION) into a PNG whose `blocks` (containers.Png's)
    hold no EXIF; None for any other."""
    return PNG_TURN_REFUSED if fields.ORIENTATION in values and "exif" not in blocks else None


def new_png(layout, values):
    """([(start, end, new bytes)] in file order, ()) of the PNG `layout`'s rewrite holding `values` (the module: each
    edited chunk replaced where it stands, each made one laid before the first IDAT), [] for no change; or a
    containers.Refusal, its sentence: the layout's (Png.held), a turn with no eXIf (png_turn_refused), a field chunk to
    write lying after the first IDAT (PNG_AFTER_PICTURE), a field no editor writes, a block an editor refuses. Raises
    Refused for an XMP packet the editor built that fails its check."""
    found = layout.held()
    if isinstance(found, containers.Refusal):
        return found
    blocks = {kind: body for kind, (body, _chunk) in found.items()}
    refused = png_turn_refused(blocks, values)
    if refused:
        return containers.Refusal(refused)
    try:
        by_kind = _changes(values)
        xmp = _with_exif(by_kind)
        splices, made = [], b""
        for kind in _PNG_ORDER:
            if kind not in by_kind:
                continue
            old = blocks.get(kind)
            body = _edited(kind, old, by_kind[kind], grow=True, reserve=containers.XMP_PADDING_LEAST,
                           also=_ifd0_packet(old, xmp, True) if kind == "exif" else None)
            if body is None:
                continue
            chunk = _png_chunk(kind, body)
            if old is None:
                made += chunk
            else:
                held = found[kind][1]
                if held.offset >= layout.picture[0][0]:
                    return containers.Refusal(PNG_AFTER_PICTURE % held.kind)
                splices.append((held.offset, held.offset + 12 + held.length, chunk))
        if made:
            splices.append((layout.picture[0][0], layout.picture[0][0], made))
        return sorted(splices), ()
    except _NotAPatch as why:
        log.info("Not the library's rewrite of a PNG: %s", why)
        return containers.Refusal(str(why))


# --- a TIFF's write (P1 cut 2b) ----------------------------------------------------------------------------------

#: The IFDs a TIFF's write may edit, in the order their tables are laid: each before its parent (containers.SUB_IFDS),
#: so a table laid anew is repointed in its parent's. The most bytes their tags may hold once edited, its XMP packet
#: among them (a bake of 40 faces is 80 KB), is what a read of a TIFF follows (containers.TIFF_HEAD_MOST), no 64 KB
#: segment's, as a JPEG's EXIF is bounded (exif_block.LIMIT).
_TIFF_IFDS = ("interop", "gps", "exif", "ifd0")


def new_tiff(layout, values):
    """([(start, end, new bytes)] in file order, ()) of the TIFF `layout`'s rewrite holding `values`, [] for no change; or
    a containers.Refusal, its sentence: the layout's (TiffFile.blocks), a field no editor writes, a block an editor
    refuses. Raises Refused for an XMP packet the editor built that fails its check.

    Its tags are edited as an EXIF block's are (exif_block, on TiffFile.exif: IFD0 and the Exif, GPS and Interoperability
    IFDs holding the tags a read takes), its XMP as IFD0's packet (tag 700, 17 of the 17 TIFFs: the one XMP a TIFF holds,
    so it takes every property, a bake's too, and is made where it holds none), its IPTC by the IPTC editor, laid where
    the file holds it (_tiff_iptc); each later page's packet (TiffFile.pages) is given the same XMP changes, as ExifTool's
    write gave them until 13.67 (since, only when told: StrictXMP=0), its read answering a property from the last
    packet holding it; pages sharing one packet are given it once. What changed is laid in the file by _tiff_laid: a
    new value where the old lay when it fits, else appended at its end, its entry repointed; each table where it lies
    unless it gains or loses an entry. Every strip or tile, SubIFD and value of a tag no write names stays where it lies,
    byte for byte. It writes every copy of a field (no stale: a
    rewrite, as a PNG's)."""
    blocks = layout.blocks()
    if isinstance(blocks, containers.Refusal):
        return blocks
    try:
        by_kind = _changes(values)
        exif = _tiff_exif(blocks["exif"], by_kind.get("exif", {}), by_kind.get("xmp"))
        changes = {} if exif == blocks["exif"] else _tiff_changes(blocks["exif"], exif)
        iptc = _edited("iptc", blocks.get("iptc"), by_kind["iptc"], grow=True) if "iptc" in by_kind else None
        if iptc is not None:
            changes.setdefault("ifd0", {}).update(_tiff_iptc(layout, iptc))
        pages = [(page, edited) for page, packet in layout.pages if packet is not None and by_kind.get("xmp")
                 for edited in [_edited("xmp", packet, by_kind["xmp"], grow=True)] if edited is not None]
        return _tiff_laid(layout, changes, pages), ()
    except _NotAPatch as why:
        log.info("Not the library's rewrite of a TIFF: %s", why)
        return containers.Refusal(str(why))


def _tiff_exif(body, wanted, xmp):
    """The EXIF `body` of a TIFF (TiffFile.blocks) with `wanted` ({name: change}) made and its IFD0 packet given `xmp`
    (the write's XMP changes, every one: a TIFF has no other packet): the packet edited as an APP1 one is (_edited), or
    made when IFD0 holds none (a TIFF another program saved with no XMP: 0 of the 17; exif_block.edit's
    `packet_made`). Raises _NotAPatch as _edited does."""
    also = {}
    if xmp:
        found = exif_block.packet(body)
        if isinstance(found, containers.Refusal):
            raise _NotAPatch("Whether its TIFF holds an XMP packet cannot be told: %s" % found.reason)
        packet = _edited("xmp", found, xmp, grow=True)
        if packet is not None and found is None:
            made = exif_block.edit(body, {exif_block.PACKET: packet}, grow=True, limit=containers.TIFF_HEAD_MOST, packet_made=True)
            if not isinstance(made, containers.Edited):
                raise _NotAPatch(made.reason)
            body = made.body
        elif packet is not None:
            also = {exif_block.PACKET: packet}
    edited = _edited("exif", body, wanted, grow=True, also=also, limit=containers.TIFF_HEAD_MOST) if wanted or also else None
    return body if edited is None else edited


def _tiff_tables(body):
    """{IFD name: {tag: (type, count, value bytes)}} of the EXIF `body`'s IFDs a TIFF's write edits (_TIFF_IFDS), but
    the pointers between them (containers.SUB_IFDS), which _tiff_laid lays."""
    tiff = body[len(containers.EXIF_HEAD):]
    walked = containers.exif_tiff(tiff)
    if walked is None:
        raise _NotAPatch(exif_block.UNFOLLOWED)
    return {name: {entry[0]: (entry[1], entry[2], containers.value_bytes(tiff, entry)) for entry in ifd.entries
                   if entry[0] not in containers.SUB_IFDS}
            for name, ifd in walked.named.items() if name in _TIFF_IFDS}


def _tiff_changes(old, new):
    """{IFD name: {tag: (type, count, value bytes), None for an entry removed}} of what differs between the EXIF bodies
    `old` and `new`; an IFD `new` holds and `old` does not (an Exif IFD made for a date) with every entry."""
    before, after = _tiff_tables(old), _tiff_tables(new)
    changes = {}
    for name, entries in after.items():
        held = before.get(name, {})
        differ = {tag: entries.get(tag) for tag in set(held) | set(entries) if held.get(tag) != entries.get(tag)}
        if differ or name not in before:
            changes[name] = differ
    return changes


def _tiff_iptc(layout, body):
    """{tag: (type, count, value bytes), None to remove it} of the IFD0 entries holding the IPTC `body` (an APP13 body,
    the IPTC editor's) laid where the TIFF `layout` holds its IPTC: IPTC-NAA (containers.TIFF_IPTC) its datasets alone,
    to a whole word of its type with NULs, as ExifTool lays it; Photoshop's resources (TIFF_PHOTOSHOP) when they hold
    an IPTC resource, whole. A TIFF holding both holds the same datasets (TiffFile.blocks), so both are written alike;
    one holding neither is given an IPTC-NAA of type LONG, as ExifTool's write of a keyword gives one (#3807's rule)."""
    resources = containers.photoshop_resources(body)[0]
    data = next((body[each.data:each.data + each.length] for each in resources if each.iptc), b"")
    ifd0 = {entry[0]: entry for entry in layout.walked.named["ifd0"].entries}
    found = {}
    holders = ([containers.TIFF_IPTC] if layout.iptc is not None or layout.photoshop_iptc is None else []) + (
        [containers.TIFF_PHOTOSHOP] if layout.photoshop_iptc is not None else [])
    for tag in holders:
        kind = ifd0[tag][1] if tag in ifd0 else 4
        value = data if tag == containers.TIFF_IPTC else body[len(containers.IPTC_HEAD):]
        size = containers.TIFF_TYPE_SIZES[kind]
        value += bytes(-len(value) % size)
        found[tag] = (kind, len(value) // size, value) if value else None
    return found


def _tiff_laid(layout, changes, pages=()):
    """[(start, end, new bytes)] in file order, none overlapping, that lay `changes` (_tiff_changes', {IFD name: {tag:
    (type, count, value bytes) or None}}) in the TIFF `layout`: each new value longer than four bytes written where the
    value it replaces lay when it fits there and no entry, table or strip but those given that value shares those bytes
    (the rest of them zeroed), else appended at the file's end (from an even offset, as a TIFF's offsets are), its entry
    repointed; each table holding as many entries as before laid where it lies, its entries in tag order; one that gains
    or loses an entry, or is made, appended, the pointer at it (the TIFF header's at IFD0, or its parent's entry,
    containers.SUB_IFDS) repointed, and the old one zeroed where nothing else shares it, so no value held in an entry of
    it (an ImageDescription of three letters) is left in the file. A replaced value's old bytes are zeroed where no other
    entry, table, strip or SubIFD shares them, so a caption cleared leaves no copy of its text. `pages`, [(a later
    page's Ifd, its new packet)]: each page's entry 700 repointed where it lies at its new packet, laid as IFD0's
    values are; entries pointing at one old value (pages sharing a packet, or sharing IFD0's) and given one new value
    are given it once, laid once. No byte of the picture (layout.picture), nor any other a TIFF's IFDs point at
    (layout.walked's spans, layout.others) but what this write replaces, is written."""
    if not changes and not pages:
        return []
    walked, start = layout.walked, layout.size + (layout.size & 1)
    order, tail, splices, laid = walked.order, bytearray(bytes(start - layout.size)), [], {}
    kept = [(at, end, "picture") for at, end in layout.picture or ()] + list(walked.spans) + list(layout.others)
    pages = [(page, packet + bytes(-len(packet) % _tiff_size(page, 700))) for page, packet in pages]
    given, at_of = collections.defaultdict(set), {}
    for name, differ in changes.items():
        ifd = walked.named.get(name)
        for entry in ifd.entries if ifd else ():
            new = differ.get(entry[0])
            if new is not None and _tiff_span(entry):
                given[_tiff_span(entry), new[2]].add((ifd.offset, entry[0]))
    for page, packet in pages:
        entry = next(entry for entry in page.entries if entry[0] == 700)
        if _tiff_span(entry):
            given[_tiff_span(entry), packet].add((page.offset, (page.offset, 700)))

    def appended(data):
        at = layout.size + len(tail)
        tail.extend(data + bytes(len(data) & 1))
        return at

    def placed(old, owner, data):
        # Where the new value `data` of the entry `owner` lies: where it was laid already for the same old value (`old`,
        # its span, None for one held in the entry or none: never shared, as ExifTool warns of two entries overlapping);
        # else where the old value lay, when it fits there and nothing but the entries given it share it; else
        # appended, the old one zeroed when nothing else shares it.
        if old is None:
            return appended(data)
        if (old, data) not in at_of:
            freed = _zeroed(old, given[old, data] | {owner}, kept)
            if freed and len(data) <= old[1] - old[0]:
                splices.append((old[0], old[1], data + bytes(old[1] - old[0] - len(data))))
                at_of[old, data] = old[0]
            else:
                splices.extend(freed)
                at_of[old, data] = appended(data)
        return at_of[old, data]
    for name in _TIFF_IFDS:
        differ = dict(changes.get(name, {}))
        differ.update({tag: ("pointer", laid[child]) for tag, (child, parent) in containers.SUB_IFDS.items()
                       if parent == name and child in laid})
        if not differ:
            continue
        ifd = walked.named.get(name)
        held = {entry[0]: entry for entry in (ifd.entries if ifd else ())}
        entries = {tag: struct.pack(order + "HHI", tag, kind, count) + raw for tag, kind, count, raw, _at in held.values()}
        for tag, new in differ.items():
            old, owner = _tiff_span(held[tag]) if tag in held else None, (ifd.offset if ifd else None, tag)
            if new is not None and new[0] == "pointer":
                kind, count, raw = held[tag][1] if tag in held else 4, 1, struct.pack(order + "I", new[1])
            elif new is None or len(new[2]) <= 4:
                splices.extend(_zeroed(old, {owner}, kept) if old else [])
                if new is None:
                    entries.pop(tag, None)
                    continue
                kind, count, raw = new[0], new[1], new[2] + bytes(4 - len(new[2]))
            else:
                kind, count, raw = new[0], new[1], struct.pack(order + "I", placed(old, owner, new[2]))
            entries[tag] = struct.pack(order + "HHI", tag, kind, count) + raw
        table = struct.pack(order + "H", len(entries)) + b"".join(entries[tag] for tag in sorted(entries))
        if ifd is not None and len(entries) == len(ifd.entries):
            splices.append((ifd.offset, ifd.offset + len(table), table))
            continue
        laid[name] = appended(table + struct.pack(order + "I", ifd.next if ifd else 0))
        splices.extend(_zeroed((ifd.offset, ifd.end), {("ifd", ifd.offset)}, kept) if ifd else [])
        if name == "ifd0":
            splices.append((4, 8, struct.pack(order + "I", laid[name])))
    for page, packet in pages:
        index, old = next((n, entry) for n, entry in enumerate(page.entries) if entry[0] == 700)
        at = page.offset + 2 + 12 * index
        new_at = placed(_tiff_span(old), (page.offset, (page.offset, 700)), packet)
        splices.append((at, at + 12, struct.pack(order + "HHII", 700, old[1], len(packet) // _tiff_size(page, 700), new_at)))
    if len(tail) > start - layout.size:
        splices.append((layout.size, layout.size, bytes(tail)))
    return sorted(splices)


def _tiff_size(ifd, tag):
    """The bytes of one value of the type of `ifd`'s entry of `tag`."""
    return containers.TIFF_TYPE_SIZES[next(entry for entry in ifd.entries if entry[0] == tag)[1]]


def _tiff_span(entry):
    """(start, end) of the bytes an IFD `entry` (containers.ifd's) points at, None for a value of four bytes or fewer,
    held in the entry itself."""
    length = containers.TIFF_TYPE_SIZES[entry[1]] * entry[2]
    return (entry[4], entry[4] + length) if length > 4 else None


def _zeroed(span, owners, kept):
    """[(span's start, its end, zeros)], or [] where it lies in the TIFF's header or a span of `kept` ((start, end,
    owner): a strip, an IFD's table, a value) owned by none of `owners` shares a byte of it."""
    start, end = span
    if start < 8 or any(at < end and start < stop for at, stop, owner in kept if owner not in owners):
        return []
    return [(start, end, bytes(end - start))]


def _png_chunk(kind, body):
    """The bytes of the PNG chunk of `kind` holding `body`, as an editor answers it: its length, type, data and CRC. An
    eXIf holds the TIFF bytes alone (no EXIF_HEAD); a zTXt its text deflated (method 0)."""
    kind_bytes, head = _PNG_CHUNKS[kind]
    if kind == "iptc":
        data = head + zlib.compress(_png_profile(body))
    else:
        data = head + (body[len(containers.EXIF_HEAD):] if kind == "exif" else body)
    return len(data).to_bytes(4, "big") + kind_bytes + data + zlib.crc32(kind_bytes + data).to_bytes(4, "big")


#: The hex digits a line of a PNG's IPTC profile holds (ImageMagick's, as the 24 live ones are laid).
_PROFILE_LINE = 72


def _png_profile(body):
    """ImageMagick's text of a PNG's IPTC profile holding the APP13 `body`'s resources (after IPTC_HEAD), as the 24 live
    ones are laid and containers._photoshop_profile reads them: a line break, its type, its length in eight places,
    then its bytes in lowercase hex, lines of _PROFILE_LINE digits, each ended by a line break."""
    data = body[len(containers.IPTC_HEAD):].hex().encode("ascii")
    lines = b"".join(data[at:at + _PROFILE_LINE] + b"\n" for at in range(0, len(data), _PROFILE_LINE))
    return b"\nIPTC profile\n%8d\n" % (len(data) // 2) + lines


def _segment_of(kind, body):
    """The bytes of a `kind` segment holding `body` (after its head, _HEADS): marker, length, head, body."""
    whole = _HEADS[kind] + body
    if len(whole) > containers.MOST_BODY:
        raise _NotAPatch("The %s segment would hold %d bytes, over the %d one holds." % (kind, len(whole),
                                                                                       containers.MOST_BODY))
    return bytes((0xFF, _MARKERS[kind])) + (len(whole) + 2).to_bytes(2, "big") + whole


def _xmp_segments(packet):
    """The bytes of the XMP segment holding `packet`, an edit grown, and of the extension segments after it where it
    is over one (xmp_packet.split, ExifTool's rule: of the J3a census, 69 / 37 / 61 operations, a keyword added, the last
    keyword taken off, a caption set, counted 2026-11-30). _NotAPatch where split refuses it (a packet naming an extension
    already, which a second would leave named by no GUID: _xmp_rewritten joins the photo's extension into the packet
    before one outgrows its segment); Refused for a split that does not read back, a fault of the writer's (_refused)."""
    found = xmp_packet.split(packet)
    if isinstance(found, containers.Refusal):
        _refused("xmp", found)
    main, extended = found
    return _segment_of("xmp", main) + b"".join(_segment_of("xmp-extension", part)
                                               for part in xmp_packet.parts(extended or b""))


def _laid_out(layout, header, bodies):
    """`header` laid again: each segment of `layout` as it is, or as `bodies` ([(its kind, its segment, None for one
    made; its new bytes)]) makes it, the bytes before and between them kept (the SOI first), each segment made laid
    where ExifTool's write lays it (_place_of), those made at one place in the order of `bodies`; the MPF's offsets
    moved by the change in length after it (_mpf_moved)."""
    made = {segment.offset: whole for _kind, segment, whole in bodies if segment is not None}
    new = collections.defaultdict(bytes)
    for kind, segment, whole in bodies:
        if segment is None:
            new[_place_of(layout, kind)] += whole
    pieces, at = [], 0      # (its segment, None for one made; its bytes now; their length before)
    for index, segment in enumerate(layout.segments):
        kept = header[at:segment.offset]
        if index in new:
            pieces.append((None, kept + new[index], len(kept)))      # what was kept first (the SOI), then those made
            kept, at = b"", segment.offset
        pieces.append((segment, kept + made.get(segment.offset, header[segment.offset:segment.end]), segment.end - at))
        at = segment.end
    for index, (segment, whole, length) in enumerate(pieces):
        if segment is not None and segment.marker == _MPF_MARKER and header[segment.offset + 4:].startswith(_MPF_HEAD):
            moved = sum(len(later) - before for _each, later, before in pieces[index + 1:])
            if moved:
                pieces[index] = (segment, _mpf_moved(whole, len(whole) - segment.size, moved), length)
            break
    return b"".join(whole for _segment, whole, _length in pieces)


def _place_of(layout, kind):
    """The index in `layout.segments` of the segment a `kind` segment the rewrite makes is laid before (_LAID_AFTER):
    the first that is no APP0 after the last segment of the kinds it follows; the scan's SOS, which ends every header a
    rewrite is given (in_place._header_of), at the latest."""
    after = _LAID_AFTER[kind]
    last = max((at for at, segment in enumerate(layout.segments) if segment.kind in after), default=-1)
    return next(at for at, segment in enumerate(layout.segments) if at > last and segment.marker != _APP0)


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
