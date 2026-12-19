"""A photo's or a clip's fields read and written as the oracle reads them (scenario F12; docs/plans/own-metadata-t1.md,
sections 2 and 3): the one suite every later stage of the own metadata library is judged by.

Every item of the conformance corpus (tests/corpus.py, ITEMS: a layout of the libraries a read or a write turns on, each
naming its live count) is read through field_values.Fields alone, and each operation of it is written on a fresh copy,
on both sides a write takes -- journaled (given a `saving`: the own patch where it fits) and outside (none: a
just-look photo's) -- read back, written again and undone; then a file cut short, not a photo, one bad file in a batch, a file
held open, one marked read-only and one on a share that does not answer. Every expectation is ExifTool's independent
read of the copy (oracle.Oracle, outside the counted window), a sentence or a path the item names, or TagPup's
own rule (fields.as_patched, the segments a write's fields are held in: fields.EDITED_AS); no answer of ExifTool's is
typed here.

Set aside, by design: what no write may change (oracle.SET_ASIDE, KNOWN), and a target the write leaves `stale`
(segment_edits.stale_of; fields.XMP_ONLY: a keyword or caption patched into the XMP alone), judged as fields.as_patched
says, as held. So the suite does not fail where an undo of a caption cleared leaves its copies outside XMP empty
(IPTC:Caption-Abstract, EXIF:ImageDescription and EXIF:XPComment: DECISIONS 2026-11-03 and 2026-11-05 (1)).

The backend is observed, never chosen: every call is the library's (OWN; a JPEG's every write since J3c, a PNG's
since P1 cut 2a, a TIFF's since P1 cut 2b, a refusal included: NOT_WRITTEN; a clip's every read since C1 cut 2b,
asked none of the copies a clip does not hold, fields.asked_of_a_clip) but those of EXIFTOOLS (none since C1 cut 2b),
and every call of Fields here counts the commands ExifTool is sent while it runs (oracle.ExifToolSession.execute, a replayed
one too; a start's own -ver is no command): OWN, none; EXIFTOOL, at least one. The suite fails where a caller was
forgotten (commands seen) or anything falls back to ExifTool (none may: Q1), and S4 takes the refusals as its cases.

Deterministic under the tests' replay (tests/exiftool_replay.py): each item's bytes are its recipe's, a copy's name is
its item's, the oracle's whole read names no folder and no file's dates (oracle.WHOLE_READ), and the mint's id is
seeded by the item (exiftool_replay.seeded_mint). A second replayed run misses only the commands never kept: one that
failed (a file not a photo, the file held open, S3.6's commands naming X, given no time) and the recipes that read a file by name (made once a generation).

How it fails: two runs at once each copy into a home of their own (FilesCase), sharing only the corpus and the kept
answers, whose makers take turns; a file held open is let go, and one made read-only made writable again, at the
test's end however it ends; the share-away stand-in is a patch of this test (setUp's), gone with it.

The own reader (S5; docs/plans/own-metadata-library.md, J1, J2 and P1; every JPEG read's since J2b, every PNG's and
TIFF's since P1 cut 1): every JPEG, PNG and TIFF item read by field_values._photo_row, in metadata.structured's shape, is
ExifTool's Fields.whole raw_metadata of it (the read before J2b and P1, field_values._own_row answering None), its bake's
fields that read's `baked` (read under -struct), and names the file
as the oracle does, or is refused with the sentence OWN_REFUSED names; it sends ExifTool nothing, a refusal included; a
share that does not answer is NotAnswered, a file held open or gone Unreadable with the OS's words (NOT_OPENED), the
index's whole read leaving it unread (held) or unstamped (gone), and the next read answers. Every item's format is told
by its first bytes (in_place.header_held), whatever its name, and its MIME type is the oracle's File:MIMEType (a clip's:
its brand's, the clip reader's). Under replay a new item's whole read is a miss once, recorded with the real
ExifTool.

Breaks that fail these, each tried on a copy of the code (2026-11-27): segment_edits.new_header writing one byte more
into a segment the write's fields are not held in fails S2.1 (the segments outside the write); in_place.patch_jpeg
answering () with no byte written fails S2.1 (the path, and the targets as the oracle reads them); bake._number_text
rounding a fraction to 3 places fails S2.1's regions as the oracle reads them, which TagPup's own read back agrees with.
(2026-11-29) exif_block's GPS rational at Perl's 15 digits, not ExifTool's 10, fails S5.1 for gps_south_west; its
sum of negative SRATIONAL parts kept negative, not its absolute value, fails S5.1 for gps_negative_parts;
segment_edits' XMP date wanting a T and no blank before the zone fails S5.1 for xmp_dates_spaced.
"""
import hashlib
import io
import os
import stat
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baked_files  # noqa: E402
import corpus  # noqa: E402
import fields_of_a_test  # noqa: E402
import exiftool_replay  # noqa: E402
import test_file_journal  # noqa: E402

from tagpup import config  # noqa: E402
from tagpup.core import fields, paths  # noqa: E402
from tagpup.files import bake, containers, field_values, images, in_place, lock_owners, metadata  # noqa: E402
from tests import oracle  # noqa: E402
from tagpup.files import exif_block, segment_edits, shares, xmp_packet  # noqa: E402

EXIFTOOL_PATH = test_file_journal.EXIFTOOL
real_header_held = in_place.header_held
FFMPEG = config.locate_ffmpeg()

#: Who answers a call today: TagPup's own code, or ExifTool. ExifTool answers the (format, call) of EXIFTOOLS alone.
OWN, EXIFTOOL = "own", "ExifTool"
EXIFTOOLS = frozenset()
FORMATS = {".jpg": "jpeg", ".png": "png", ".tif": "tiff"}
#: The (item, operation) writes whose photo's extended XMP holds a property written at another value: the library's
#: rewrite joins the extension into the packet, edits the whole and splits it anew (segment_edits._xmp_rewritten), so
#: its extension segments are the write's. A re-bake over a bake that spans one (extended_xmp holds a bake of 40).
EXTENSION_JOINED = {("extension_holds_subject", "keyword added"), ("extended_xmp", "a bake of 1"),
                    ("no_wrapper_extended", "a bake of 40"), ("end_without_begin", "a bake of 40")}

#: The suite's own operations beside oracle.OPERATIONS (decision 3 of the plan).
TITLE = "Gulls over the breakwater"
TAKEN = "2021-03-04T05:06:07"
BAKES = ("a bake of 0", "a bake of 1", "a bake of 40")
PHOTO = tuple(name for name, _planner in oracle.OPERATIONS) + ("title set", "Date Taken set", "a mint") + BAKES
CLIP = ("keyword added", "last keyword taken off", "person added", "title set", "Date Taken set", "preserved name set")
P, R = "patch", "rewrite"

#: {item: (its operations, the path a journaled write of each takes today, {operation: the other path})}; an
#: outside write is a rewrite (the library's, of a JPEG, a PNG or a TIFF) or refused (a clip's, S2.1's one
#: case of it; a PNG's turn, PNG_TURN_REFUSED). A JPEG's rewrite makes the segment a write needs: an XMP one (camera), an EXIF one (no_exif's turn,
#: rdf_root's keyword: its EXIF:XPKeywords), an EXIF segment and its Exif IFD both (no_exif's Date Taken), each holding
#: the fields written alone (landed); no_taken's Date Taken moves its Exif IFD's table to where it can grow, and
#: exif_opaque_note's (a MakerNote that is no IFD beside) past the block's old end, no byte inside the block taken.
WRITES = {
    "camera": (PHOTO, R, dict.fromkeys(("Date Taken shifted", "turned right", "mirrored"), P)),
    "tagged": (PHOTO, P, dict.fromkeys(BAKES, R)),
    "tagged_ii": (("Date Taken shifted", "turned right", "keyword added"), P, {}),
    "iptc_alone": (("keyword added", "last keyword taken off", "preserved name set"), P, {}),
    "iptc_utf8": (("caption set", "caption cleared", "keyword added"), P, {}),
    "app13_without_iptc": (("caption set", "keyword added"), P, {}),
    "two_app13": (("last keyword taken off", "caption cleared"), P, {}),
    **{name: (("last keyword taken off", "caption cleared", "keyword added"), P, {})
       for name in ("iptc_tail", "iptc_hidden_datasets", "iptc_utf8_marked_twice", "app13_phut", "app13_stray")},
    "two_exif": (("Date Taken shifted", "turned right", "last keyword taken off", "caption cleared"), P, {}),
    "extended_xmp": (("keyword added", "last keyword taken off", "turned right", "a bake of 1"), P,
                     {"a bake of 1": R}),
    "extension_reordered": (("caption set",), P, {}),
    "extension_holds_subject": (("keyword added", "caption set"), R, {"caption set": P}),
    "big_xmp": (("keyword added",), P, {}),
    "xmp_at_its_limit": (("keyword added", "caption set", "last keyword taken off"), R, {"last keyword taken off": P}),
    "mpf": (("keyword added", "Date Taken shifted"), P, {}),
    "trailer": (("keyword added", "Date Taken shifted"), P, {}),
    "maker_note": (("Date Taken shifted", "turned right"), P, {}),
    "maker_note_no_orientation": (("turned right",), R, {}),
    "no_taken": (("Date Taken set",), R, {}),
    **{name: (("Date Taken shifted", "Date Taken set", "turned right", "keyword added"), R, {"Date Taken shifted": P})
       for name in ("exif_ifd_padded", "exif_ifd_date_after")},
    "exif_opaque_note": (("Date Taken set", "Date Taken shifted", "turned right", "keyword added"), R,
                         {"Date Taken shifted": P, "turned right": P}),
    "no_orientation": (("turned right", "mirrored", "caption set"), R, {"caption set": P}),
    "ifd0_xmp": (("keyword added", "Date Taken shifted", "turned right", "last keyword taken off"), P, {}),
    "ifd0_xmp_padded_after": (("keyword added", "Date Taken shifted", "turned right"), R,
                              {"Date Taken shifted": P, "turned right": P}),
    "nul_xmp": (("keyword added",), R, {}),
    "no_wrapper": (("keyword added",), R, {}),
    "rdf_root": (("keyword added", "a bake of 1", "a bake of 40"), P, dict.fromkeys(("a bake of 1", "a bake of 40"), R)),
    "no_exif": (("turned right", "Date Taken set", "keyword added"), R, {}),
    "no_wrapper_extended": (("keyword added", "a bake of 40"), R, {}),
    "end_without_begin": (("keyword added", "a bake of 1", "a bake of 40"), P, {"a bake of 40": R}),
    "google_photos_extended": (("keyword added", "caption set", "title set"), R, {}),
    "google_photos_reordered": (("keyword added",), R, {}),
    "other_appn": (("keyword added", "Date Taken shifted"), P, {}),
    "thumb_turn": (("turned right", "mirrored"), P, {}),
    "png": (PHOTO, R, {}),
    "png_xmp_only": (("keyword added", "turned right"), R, {}),
    "tiff": (PHOTO, R, {}),
    **{name: (PHOTO, R, {}) for name in ("png_exif_iptc", "png_c2pa", "tiff_thumbnail_icc", "tiff_subifds", "tiff_lzw",
                                         "tiff_deflate", "tiff_pages", "tiff_photoshop")},
    "mp4": (CLIP, P, {}),
    "mov": (CLIP, P, {}),
    "mp4_bare": (("keyword added", "person added"), P, {}),
    "premiere_mp4": (("keyword added", "Date Taken set"), P, {}),
    **{name: (("Date Taken set",), P, {}) for name in corpus.ITEMS if name.startswith("clip_headers_")},
}
#: {(item, operation): why its planner plans nothing}: the item holds what the operation would write. S2 writes every
#: other (item, operation) of WRITES, so a planner answering nothing for one more fails it.
HOLDS_IT = "the item keeps a name already (Smart Rename's planner: oracle._preserved)"
SKIPPED = {
    ("camera", "last keyword taken off"): "the item holds no keyword",
    ("camera", "caption cleared"): "the item holds no caption",
    ("png_exif_iptc", "caption cleared"): "the item holds no caption",
    ("png_exif_iptc", "Date Taken shifted"): "the item holds no Date Taken",
    ("png_c2pa", "caption cleared"): "the item holds no caption",
    **{(name, "preserved name set"): HOLDS_IT for name in ("tagged", "png", "tiff", "tiff_photoshop")},
    **{(name, "Date Taken shifted"): "the item holds no Date Taken" for name in ("tiff_lzw", "tiff_deflate", "tiff_pages")},
}
#: {(item, operation): (a field, why the oracle reads it otherwise than written)}: a multi-page TIFF's caption cleared
#: leaves the later page's ImageDescription (a page's own, which no write of a photo's fields names), and the oracle,
#: finding none in IFD0, answers that one -- as ExifTool's own write leaves it (S2.4 compares the two: alike). The
#: own read answers IFD0's, a TIFF's fields being its first page's (containers.walk), so its read back is empty.
LATER_PAGE = "the second page's ImageDescription, which ExifTool's write of the caption leaves as well"
READ_FROM_A_LATER_PAGE = {("tiff_pages", "caption cleared"): ("EXIF:ImageDescription", LATER_PAGE)}
#: The (item, operation) writes the library refuses on either side, the file as it was and no ExifTool started: a turn
#: of a PNG holding no eXIf (segment_edits.PNG_TURN_REFUSED).
PNG_TURN_REFUSED = {("png_c2pa", "turned right"), ("png_c2pa", "mirrored"), ("png_xmp_only", "turned right")}
#: Items read as the oracle reads them, written by no case of S2 (S3's). A JPEG the own reader refuses (OWN_REFUSED:
#: two_xmp, no_picture since J2b) is S5's.
READ_ONLY = ("cut_short", "xmp_lowercase_names")
#: {item: the sentence the own reader refuses it with}: what no read is given (two packets, an extension that is
#: not whole), a tag held in two IFDs it does not choose between, an EXIF block its walk cannot follow (no live file
#: holds one: DECISIONS 2026-11-29), a file with no picture or no JPEG. S5 reads every other JPEG item as ExifTool's whole
#: read (J2): a thumbnail outside its block (exif_thumbnail_outside), an extension joined (extended_xmp,
#: extended_xmp_parts, extension_reordered; google_photos_extended and google_photos_reordered, its GUID in lowercase,
#: #5314), the IFD0 packet beside APP1's (ifd0_xmp, ifd0_xmp_differing) among them.
OWN_REFUSED = {"two_xmp": segment_edits.TWO_XMP, "no_picture": segment_edits.NO_PICTURE,
               **dict.fromkeys(("extension_part_missing", "extension_part_twice", "extension_guid_unnamed",
                                "google_photos_digest_differs", "google_photos_guid_case_differs"),
                               xmp_packet.EXTENSION_NOT_WHOLE),
               **dict.fromkeys(("zeros", "text_named_jpg"), field_values.NOT_A_PHOTO_READ),
               **dict.fromkeys(("exif_value_outside", "exif_count_overflow", "exif_cut_mid_ifd", "exif_next_cut"),
                               exif_block.UNFOLLOWED + " Nothing was read from it."),
               "make_in_ifd0_and_exif": "Tag 0x010F is held in ifd0, exif: ExifTool's choice among its copies is no rule "
                                        "TagPup reads. Nothing was read from it."}
#: The oracle's name of a file's MIME type, in its whole read.
MIME_TYPE = "File:MIMEType"
#: The fields S1 and S3 read: every field the index reads, each by its group.
GROUPED = list(fields.METADATA_FIELDS)
#: What a file that is not a photo is refused with by name (#46), and the clip patch's open that failed.
NOT_OPENED = "it could not be read or opened for its write"
#: What the library refuses a write of a file named .jpg with that has no picture or is no JPEG (no_picture, zeros,
#: text_named_jpg): the sentence the owner reads, no ExifTool started (J3c).
NOT_WRITTEN = field_values.WRITE_REFUSED % in_place.NOT_REWRITTEN
#: The items whose EXIF's IFD0 holds an XMP packet (ApplicationNotes, exif_block.PACKET) that S2 writes: the library's
#: write gives it the APP1 packet's changes (segment_edits._ifd0_packet), which ExifTool's own write does not (it leaves
#: that packet as it was: its read then answers the dates and orientation written as not written). The oracle's whole
#: read names no ApplicationNotes tag, only the properties of both packets under one name (an earlier copy kept for a
#: property read at priority 0, a later one for the rest), so "a tag outside it" cannot see a change of that packet's
#: bytes and nothing is set aside for it; `landed` reads the packet alone through the oracle ("the IFD0 packet's copy").
IFD0_PACKET, IFD0_PACKET_ITEMS = "ApplicationNotes", ("ifd0_xmp", "ifd0_xmp_padded_after")
#: {item: tags (by name) a rewrite lays out again, by its own rule}: where the picture lies (an MPO's second frame:
#: as KNOWN's ThumbnailOffset). An EXIF IFD a rewrite makes is its own too (landed).
ALSO = {"mpf": ("MPImageStart",), "extension_holds_subject": ("XMP-xmpNote",), "xmp_at_its_limit": ("XMP-xmpNote",)}
#: What a bake's write makes beside its fields, set aside from "a tag outside it": past 64 KB, the extended packet's GUID
#: (ExifTool's digest of the part it split off).
BAKE_ALSO = ("XMP-xmpNote",)
#: What ExifTool's validation says of an IFD the library's rewrite made (exif_block: an EXIF segment the photo lacked,
#: an Exif IFD its EXIF lacked), by the IFD's family 1 group: that it lacks a tag the EXIF standard requires of it
#: (IFD0's YCbCrPositioning; the Exif IFD's ExifVersion, ComponentsConfiguration, ColorSpace, ExifImageWidth and
#: ExifImageHeight, as ExifTool 13 names them), which ExifTool's own rewrite gives an IFD it makes and the library's
#: does not: the IFD holds the fields written alone. Spelled by the file's kind ("JPEG", "TIFF": a PNG's eXIf is read
#: as a JPEG's EXIF is), then the IFD's group.
MADE_SAYS = "Missing required %s %s tag "
#: What ExifTool's validation says of a copy whose IPTC a write changed while its Photoshop IPTCDigest was current (a
#: Photoshop or Lightroom TIFF saved again by ExifTool: tiff_photoshop): neither writer updates the digest (DECISIONS
#: 2026-11-03), so ExifTool says it of its own write too (S2.4 compares the two). The original no longer says it since
#: ExifTool 13.64, whose -IPTCDigest=new gives a TIFF the digest of its IPTC (before, of another: the corpus's item held
#: a stale one).
DIGEST_LEFT = "IPTCDigest is not current. XMP may be out of sync"
#: The tags ExifTool's rewrite of a TIFF lays out again and the library's leaves where they were (S2.4): where each
#: page's strips lie. The strips' bytes are the original's in both copies (as_exiftool_writes_it checks them), so only
#: their offsets differ.
RELAID_BY_EXIFTOOL = ("StripOffsets",)
#: The group of MWG's regions flattened (the oracle reads no structure): of a write naming them, landed compares them
#: with the structure written, flattened, and of its undo with the original's; set aside from "a tag outside it".
REGIONS_GROUP = "XMP-mwg-rs"


def format_of(path):
    return "clip" if images.is_clip(path) else FORMATS[os.path.splitext(path)[1].lower()]


def oracle_value(row, field):
    """The values the oracle's read `row` holds of `field`, as the journal keeps a value (fields.field_values): its first
    key whose family 0 group and name are the field's (fields.read_key); a clip's header date, every box's text, each
    once, in file order (the own walk's: in_place.header_held, clip_fields)."""
    wanted = fields.read_key(field)
    found = [fields.field_values(value) for key, value in row.items()
             if "%s:%s" % (key.split(":")[0], key.split(":")[-1]) == wanted]
    if field in fields.CLIP_HEADER_DATES:
        return [text for each in found for text in each]
    return found[0] if found else []


def other_tags(row, written, also=()):
    """{tag: its values} of the oracle's read `row` but the tags of the `written` fields (by family 0 group and name),
    what no write may change by design (oracle.SET_ASIDE, KNOWN), what ExifTool says of the file, and `also`
    (family 1 groups or tags a write of these fields makes by TagPup's own rule)."""
    named = {fields.read_key(field) for field in written} | {
        "XMP:" + name.split(":")[-1] for field in written for kind, name in fields.EDITED_AS.get(field, ()) if kind == "xmp"}
    kept = {}
    for tag, value in row.items():
        parts = tag.split(":")
        if (parts[0] in oracle.SET_ASIDE or tag in oracle.SET_ASIDE or tag in oracle.KNOWN
                or parts[0] == oracle.READER_SAYS or "%s:%s" % (parts[0], parts[-1]) in named
                or (len(parts) > 2 and parts[1] in also) or parts[-1] in also):
            continue
        kept[tag] = sorted(fields.field_values(value))
    return kept


def lands(field, read, wanted):
    """Does the oracle's `read` of `field` hold `wanted`? A clip's header date, in every box the oracle reads (a write
    sets every box, the oracle reads one of each kind a track); any other field as a read gives it (fields.same_read)."""
    if field in fields.CLIP_HEADER_DATES:
        return set(read) == set(fields.field_values(wanted))
    return fields.same_read(field, read, wanted)


def plain(value):
    """A value of the oracle's read or of a structure, as the two are compared: a number by its float, else its text."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return str(value)


def flattened(regions):
    """{tag: [values]} of the MWG RegionInfo structure `regions` (as baked_files.record holds it, bake.region_text's
    parts) as ExifTool reads it with no -struct: RegionAppliedToDimensions<key>, and of each region in list order
    Region<key>, its Area's RegionArea<key>."""
    found = {"RegionAppliedToDimensions" + key: [plain(value)]
             for key, value in regions.get("AppliedToDimensions", {}).items()}
    for region in regions.get("RegionList", []):
        for key, value in region.items():
            for name, one in value.items() if isinstance(value, dict) else (("", value),):
                found.setdefault("Region" + key + name, []).append(plain(one))
    return found


def regions_of(row):
    """{tag: [values]} of the MWG regions the oracle's read `row` holds, flattened (REGIONS_GROUP)."""
    return {tag.split(":")[-1]: [plain(each) for each in (value if isinstance(value, list) else [value])]
            for tag, value in row.items() if tag.split(":")[1:2] == [REGIONS_GROUP]}


def changed(was, now):
    """{tag: (its values in `was`, in `now`)} of every tag the two hold otherwise."""
    return {tag: (was.get(tag), now.get(tag)) for tag in sorted(set(was) | set(now)) if was.get(tag) != now.get(tag)}


def said(row):
    """What ExifTool says of a file as it reads it: its warnings and errors (oracle.READER_SAYS), by their text."""
    return {(tag.rsplit(":", 1)[-1], str(value)) for tag, value in row.items()
            if tag.split(":")[0] == oracle.READER_SAYS and tag.rsplit(":", 1)[-1] in oracle.SAID}


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


def segments_outside(data, kinds):
    """The bytes of each metadata segment of the JPEG `data` whose kind is not in `kinds`, in order."""
    layout = containers.read(io.BytesIO(data))
    return [data[each.offset:each.end] for each in layout.segments
            if each.kind in oracle.METADATA and each.kind not in kinds]


def picture_of(data):
    """(the spans of the TIFF `data`'s picture, the sha-256 of their bytes in order): containers.TiffFile.picture."""
    spans = containers.picture_of(io.BytesIO(data))
    return spans, hashlib.sha256(b"".join(data[start:end] for start, end in spans or ())).hexdigest()


def packet_entry(data):
    """(its type, count, offset) of the entry of the TIFF `data`'s IFD0 holding its XMP packet (tag 700), None for none."""
    entries = containers.read(io.BytesIO(data)).walked.named["ifd0"].entries
    return next((entry[1:3] + entry[4:] for entry in entries if entry[0] == 700), None)


def chunks_outside(data):
    """The bytes of each chunk of the PNG `data` holding none of its fields (containers.Png.held's), its IDAT run among
    them, in order."""
    layout = containers.read(io.BytesIO(data))
    held = {chunk.offset for _body, chunk in layout.held().values()}
    return [data[chunk.offset:chunk.offset + 12 + chunk.length] for chunk in layout.chunks if chunk.offset not in held]


@unittest.skipIf(FFMPEG.problem, "ffmpeg is not installed on this machine")
class TheBakesFieldsAreNamedOnce(unittest.TestCase):
    def test_the_fields_a_bake_writes_are_the_fields_the_editor_places(self):
        self.assertEqual(set(fields.BAKE_FIELDS), set(bake.WRITTEN.values()))
        self.assertTrue(set(fields.BAKE_FIELDS) <= set(fields.EDITED_AS))
        self.assertEqual(["XMP:" + name for name in fields.BAKE_NAMES], list(bake.OWN))


class AFilesFieldsReadAndWritten(test_file_journal.FilesCase):
    def setUp(self):
        super().setUp()
        self.fields = field_values.opened()
        self.oracle = oracle.Oracle()
        self.oracle.__enter__()
        self.addCleanup(self.oracle.__exit__, None, None, None)
        self.seen, self.away, self.made, self.extractor = None, set(), 0, None
        real_execute, real_bounded = oracle.ExifToolSession.execute, shares.bounded

        def execute(session, *params, **kwargs):
            if self.away and any(paths.key(str(each)) in self.away for each in params):
                # The share away: the command sent with no time to answer, so the session's own deadline passes (its
                # process killed, the next command starting another), saying what it says (NOT_ANSWERED).
                with mock.patch.object(session, "timeout", 0):
                    return real_execute(session, *params, **kwargs)
            if self.seen is not None and not session._starting:
                self.seen.append(params)
            return real_execute(session, *params, **kwargs)

        def bounded(location, call, seconds, *args, **kwargs):
            if self.away and paths.key(location) in self.away:
                return "away", None
            return real_bounded(location, call, seconds, *args, **kwargs)
        for patched in (mock.patch.object(oracle.ExifToolSession, "execute", execute),
                        mock.patch.object(shares, "bounded", bounded)):
            patched.start()
            self.addCleanup(patched.stop)

    # ---- the tools of every case ----

    def copy(self, name):
        """A fresh copy of the item `name`, in a folder of its own."""
        self.made += 1
        return corpus.of(name, os.path.join(self.folder, "%d" % self.made), EXIFTOOL_PATH, FFMPEG.ffmpeg)

    def counted(self, work):
        """(what `work()` answered, the commands ExifTool was sent while it ran)."""
        self.seen = []
        try:
            return work(), len(self.seen)
        finally:
            self.seen = None

    def assert_answered(self, path, call, commands, who=None):
        who = who or (EXIFTOOL if (format_of(path), call) in EXIFTOOLS else OWN)
        self.assertEqual(who == OWN, commands == 0, "%s %s is %s's today, and was sent %d ExifTool commands"
                         % (format_of(path), call, who, commands))

    def read(self, copies, wanted):
        found, commands = self.counted(lambda: self.fields.read(copies, wanted))
        self.assert_answered(copies[0], "read", commands)
        return found

    def whole(self, copies):
        return self.oracle.whole(copies)

    def own_read(self, path):
        """The own reader's row of `path` as the index keeps one (metadata.structured), or the Unreadable it raised."""
        return self.own_whole(path)[0]

    def own_whole(self, path):
        """(the own reader's row of `path` as the index keeps one, metadata.structured; the bake's fields it holds,
        as Fields.whole's `baked`), or (the Unreadable it raised, None)."""
        try:
            row = field_values._own_row(path, GROUPED + list(field_values.BAKE_FIELDS))
        except field_values.Unreadable as why:
            return why, None
        baked = {key: row.pop(key) for key in field_values.BAKE_FIELDS if key in row}
        return metadata.structured(row), baked

    def planned(self, name, op, path, held):
        """The values `op` writes into the item `name` at `path`, holding `held`; None when it holds them already."""
        for each, planner in oracle.OPERATIONS:
            if each == op:
                plan = planner(self.library)(path, held)
                after = plan if isinstance(plan, dict) else plan.after
                break
        else:
            after = {"title set": lambda: fields.title_fields(TITLE),
                     "Date Taken set": lambda: fields.held_dates(
                         fields.date_taken_fields(TAKEN, clip=images.is_clip(path)), held),
                     "a mint": lambda: {"XMP-xmpMM:DocumentID": exiftool_replay.seeded_mint("conformance:" + name)()},
                     }.get(op, lambda: baked_files.values_of(baked_files.record(faces=int(op.rsplit(" ", 1)[1]))))()
        return None if not after or fields.reads_same(held, after) else after

    # ---- S1: every item read ----

    def test_every_item_reads_as_the_oracle_reads_it_alone_and_in_a_batch(self):
        names = [name for name in corpus.ITEMS if name in WRITES or name in READ_ONLY]
        copies = [self.copy(name) for name in names]
        rows = self.whole(copies)
        alone = {}
        for name, path in zip(names, copies):
            wanted = list(GROUPED)
            if images.is_clip(path):
                wanted += fields.CLIP_HEADER_DATES
            held = self.read([path], wanted)[paths.key(path)]
            alone[path] = held
            row = rows[paths.key(path)]
            with self.subTest("S1.1", item=name):
                self.assertIsInstance(held, dict)
                headers = [field for field in wanted if field in fields.CLIP_HEADER_DATES and images.is_clip(path)]
                self.assertEqual({field: oracle_value(row, field) for field in wanted if field not in headers},
                                 {field: held[field] for field in wanted if field not in headers})
                # ExifTool answers one box of each kind; the own walk, every box (clip_fields).
                self.assertEqual({field: True for field in headers},
                                 {field: bool(held[field]) and set(oracle_value(row, field)) <= set(held[field])
                                  for field in headers}, {field: held[field] for field in headers})
            with self.subTest("S1.2", item=name):
                (record,), commands = self.counted(lambda: self.fields.whole([path], bakes=True))
                self.assert_answered(path, "read", commands)
                self.assertEqual((os.stat(path).st_mtime, os.stat(path).st_size, None),
                                 (record["mtime"], record["size"], record.get("read_error")))
                self.assertEqual(paths.key(row["SourceFile"]), paths.key(record["raw_metadata"]["SourceFile"]))
                self.assertEqual(set(), set(record["raw_metadata"]) - {"SourceFile"}
                                 - {fields.read_key(field) for field in fields.METADATA_FIELDS},
                                 "a whole read records the grouped names asked, and no other key")
                self.assertEqual({field: held[field] for field in wanted if field in fields.METADATA_FIELDS},
                                 {field: fields.field_values(record["raw_metadata"].get(fields.read_key(field)))
                                  for field in wanted if field in fields.METADATA_FIELDS})
                if name == "extended_xmp":
                    # The bake read is the bake written (its values as a write of it sets them), one an index takes.
                    self.assertEqual(baked_files.values_of(baked_files.record(faces=40)),
                                     baked_files.values_of(record["baked"]))
                    self.assertEqual(40, len(bake.parse(record["baked"]).faces))
        for kind in sorted({format_of(path) for path in copies}):
            batch = [path for path in copies if format_of(path) == kind]
            with self.subTest("S1.3", format=kind):
                wanted = sorted({field for path in batch for field in alone[path]})
                found = self.read(batch, wanted)
                self.assertEqual([paths.key(path) for path in batch], list(found))
                self.assertEqual([{field: alone[path].get(field, found[paths.key(path)][field]) for field in wanted}
                                  for path in batch], [found[paths.key(path)] for path in batch])

    # ---- S2: each operation written, read back, written again and undone ----

    def test_each_operation_lands_as_the_oracle_reads_it_twice_alike_and_undone(self):
        skipped = set()
        for name, (ops, path_today, other) in WRITES.items():
            original = self.copy(name)
            # A clip is never turned (refused before it is read: file_changes.leave_out_clips), so its planners read no
            # turn of it: the clip reader reads none (clip_fields.row raises for a field it does not read).
            read = [field for field in oracle.READ
                    if format_of(original) != "clip" or field != fields.ORIENTATION]
            held = self.fields.read([original], read)[paths.key(original)]
            planned = {op: self.planned(name, op, original, held) for op in ops}
            skipped.update((name, op) for op, after in planned.items() if after is None)
            targets = list(dict.fromkeys(field for after in planned.values() if after for field in after))
            before = self.fields.read([original], [field for field in targets if not fields.is_struct(field)])
            before = dict(before[paths.key(original)])
            if any(fields.is_struct(field) for field in targets):
                before.update(self.fields.read([original], [fields.REGION_INFO])[paths.key(original)])
            was = self.whole([original])[paths.key(original)]
            sides = (("journaled", True),) if images.is_clip(original) else (("outside", False), ("journaled", True))
            for op, after in planned.items():
                if after is None:
                    continue
                regions = None
                if fields.REGION_INFO in after:
                    regions = baked_files.record(faces=int(op.rsplit(" ", 1)[1]))[bake.REGIONS]
                    self.assertEqual([bake.region_text(regions)], after[fields.REGION_INFO])
                rows = {}
                for side, own in sides:
                    with self.subTest("S2", item=name, op=op, side=side):
                        if (name, op) in PNG_TURN_REFUSED:
                            self.turn_refused(name, after, own)
                            continue
                        also = ALSO.get(name, ()) + (BAKE_ALSO if op in BAKES else ()) + (
                            (REGIONS_GROUP,) if regions is not None else ())
                        rows[side] = self.written(original, was, before, after, other.get(op, path_today) if own else R,
                                                  own, also, regions, op)
                if format_of(original) in ("png", "tiff") and rows:
                    with self.subTest("S2.4", item=name, op=op):
                        self.as_exiftool_writes_it(name, was, after, rows)
        self.assertEqual(sorted(SKIPPED), sorted(skipped), "the (item, operation) pairs planned to write nothing")
        clip = self.copy("mp4")
        with self.subTest("S2.1", item="mp4", side="outside"):
            data = bytes_of(clip)
            self.assertEqual(("failed", images.CLIP_NOT_EDITED), oracle.written(
                self.fields, clip, fields.title_fields(TITLE), False)[::2])
            self.assertEqual(data, bytes_of(clip))

    def turn_refused(self, name, after, own):
        """A turn of the PNG item `name` holding no eXIf, on the side `own` says, is refused by the library with
        PNG_TURN_REFUSED's sentence: no ExifTool command, the copy's bytes as they were and nothing beside it."""
        copy = self.copy(name)
        data = bytes_of(copy)
        (how, _stale, error), commands = self.counted(lambda: oracle.written(self.fields, copy, after, own))
        self.assertEqual(("failed", field_values.WRITE_REFUSED % segment_edits.PNG_TURN_REFUSED, 0),
                         (how, error, commands))
        self.assertEqual((data, [os.path.basename(copy)]), (bytes_of(copy), os.listdir(os.path.dirname(copy))))

    def as_exiftool_writes_it(self, name, was, after, rows):
        """S2.4: ExifTool's write of `after` into a second copy of the PNG or TIFF item `name` (Oracle.rewrite: the
        oracle as a writer), read by the oracle, against each side's read of the library's write (`rows`, {side: row}): no tag
        on which they differ (oracle.tags_differing, what it sets aside by its reasons). Of a TIFF, two more
        are named: where its strips lie (RELAID_BY_EXIFTOOL), ExifTool's copy's strips the original's bytes; and what
        the validation says of an Exif IFD the library made that ExifTool's own holds the required tags of (MADE_SAYS:
        ExifTool's copy says FlashpixVersion is missing too, as "[minor]")."""
        theirs = self.copy(name)
        tiff = format_of(theirs) == "tiff"
        original = bytes_of(self.copy(name)) if tiff else None
        self.oracle.rewrite(theirs, after)
        row = self.whole([theirs])[paths.key(theirs)]
        if tiff:
            self.assertEqual(picture_of(original)[1], picture_of(bytes_of(theirs))[1],
                             "ExifTool's rewrite of a TIFF moved its strips' bytes, not only where they lie")
        for side, own in rows.items():
            differ = oracle.tags_differing(was, row, own, set())
            if tiff:
                made = {tag.split(":")[1] for tag in own if tag.startswith("EXIF:")} - {
                    tag.split(":")[1] for tag in was if tag.startswith("EXIF:")}
                lacks = {text for _kind, text in said(own) - said(row) - said(was)
                         if not any(text.startswith(MADE_SAYS % ("TIFF", ifd)) for ifd in made)}
                differ = [tag for tag in differ if tag.split(":")[-1] not in RELAID_BY_EXIFTOOL
                          and (tag.split(":")[0] != oracle.READER_SAYS or lacks)]
            self.assertEqual({}, {tag: (own.get(tag), row.get(tag)) for tag in differ},
                             "the library's write (%s) and ExifTool's read otherwise" % side)

    def landed(self, copy, was, before, after, stale, also, how, start=None, rewritten=False, regions=None, own=False,
               later=None):
        """The oracle's read of `copy` once a write of `after` left `stale` as `before` held them: each target as
        fields.as_patched says (a bake's regions, given: `regions`, flattened as the oracle reads them), every other tag
        as `was` (the original's), and, written by the own patch (`how`) or the library's rewrite (`own`),
        nothing said of it that was not said of the file it patched (`start`, the oracle's read of it: `was` when
        None): its -validate's warnings among them. ExifTool's rewrite, where one is made, is the oracle's own writer:
        what its validation says of an IFD it made is its own, and so are the tags it gives an IFD it made, in this
        write or the one before (`rewritten`). The library's rewrite of a JPEG, a PNG or a TIFF gives an EXIF segment (an eXIf chunk) or an
        Exif IFD it makes the fields written alone: no tag of it is set aside, and of what the validation says of it
        only that the IFD lacks the tags the EXIF standard requires of it (MADE_SAYS). `later`, (a field, why): a
        field cleared that the oracle answers from a later page of a TIFF (READ_FROM_A_LATER_PAGE)."""
        row = self.whole([copy])[paths.key(copy)]
        wanted = fields.as_patched(before, after, stale)
        plain = [field for field in after if not fields.is_struct(field)]
        held = {tag.split(":")[1] for tag in was if tag.startswith("EXIF:")}
        made = {tag.split(":")[1] for tag in row if tag.startswith("EXIF:")} - held
        if made and not held:
            made.add("IFD0")        # an EXIF segment made: its IFD0, holding no more than the Exif IFD's pointer
        if (how == R or rewritten) and not own:
            # An IFD the file held none of, made by ExifTool's rewrite, holds the tags ExifTool requires of it.
            also = tuple(also) + tuple(made)
        self.assertEqual({}, {field: (oracle_value(row, field), wanted[field]) for field in plain
                              if not lands(field, oracle_value(row, field), wanted[field])
                              and not (later and field == later[0] and not wanted[field])}, "the targets")
        if regions is not None:
            self.assertEqual(regions, regions_of(row), "the regions as the oracle reads them")
        self.assertEqual({}, changed(other_tags(was, after, also), other_tags(row, after, also)), "a tag outside it")
        if how == P or own:
            spelled = "TIFF" if format_of(copy) == "tiff" else "JPEG"
            iptc = any(kind == "iptc" for field in plain if field not in stale  # a bake's fields: XMP's, none here
                       for kind, _name in fields.EDITED_AS.get(field, ()))
            self.assertEqual(set(), {(kind, text) for kind, text in said(row) - said(start or was)
                                     if not any(text.startswith(MADE_SAYS % (spelled, ifd)) for ifd in made)
                                     and not (iptc and text == DIGEST_LEFT)},
                             "ExifTool says of the written copy what it did not say of the file it wrote")
            inner = self.ifd0_packet_read(copy)
            if inner is not None:
                # Both packets hold what was written: the APP1 one as `row` answers it, the IFD0 one read alone.
                xmp = [field for field in plain if field not in stale and fields.EDITED_AS[field][0][0] == "xmp"]
                self.assertEqual({}, {field: (oracle_value(inner, field), wanted[field]) for field in xmp
                                      if not lands(field, oracle_value(inner, field), wanted[field])},
                                 "the IFD0 packet's copy of the targets")
        return row, wanted

    def ifd0_packet_read(self, copy):
        """The oracle's whole read of the XMP packet the EXIF of `copy` holds (an item of IFD0_PACKET_ITEMS), as
        ExifTool gives its bytes (-b) and reads them as an XMP file of their own; None for another item."""
        if os.path.splitext(os.path.basename(copy))[0] not in IFD0_PACKET_ITEMS:
            return None
        if self.extractor is None:
            self.extractor = oracle.session()
            self.extractor.__enter__()
            self.addCleanup(self.extractor.__exit__, None, None, None)
        inner = self.extractor.execute("-b", "-IFD0:" + IFD0_PACKET, copy)
        folder = os.path.dirname(copy) + "-ifd0"
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "packet.xmp")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(inner)
        return self.whole([path])[paths.key(path)]

    def written(self, original, was, before, after, path_today, own, also, regions=None, op=None):
        """S2.1-S2.3 of the write of `after` into a fresh copy of `original` (`regions`: the structure a bake writes).
        Answers the oracle's read of the copy once written (before its second write and its undo)."""
        name = os.path.splitext(os.path.basename(original))[0]
        copy = self.copy(name)
        data = bytes_of(copy)
        (how, stale, error), commands = self.counted(lambda: oracle.written(self.fields, copy, after, own))
        self.assertEqual((path_today, None), (how, error), "the path the write took")
        jpeg = format_of(copy) == "jpeg"      # the library's own write, a patch or its rewrite (J3c)
        library = format_of(copy) in ("jpeg", "png", "tiff")      # a PNG's rewrite (P1 cut 2a), a TIFF's (2b)
        call = how if jpeg else "write"
        self.assert_answered(copy, call, commands)
        # S2.1: the targets as the oracle reads them, every other tag as before, and nothing else of the file changed.
        later = READ_FROM_A_LATER_PAGE.get((name, op))
        row, wanted = self.landed(copy, was, before, after, stale, also, how,
                                  regions=None if regions is None else flattened(regions), own=library, later=later)
        plain = [field for field in after if not fields.is_struct(field)]
        now = bytes_of(copy)
        if jpeg:
            self.assertEqual(oracle.outside(data), oracle.outside(now), "the picture or a segment "
                             "outside EXIF, XMP and IPTC changed")
            laid = containers.read(io.BytesIO(now)).segments
            if not containers.read(io.BytesIO(data)).of_kind("exif") and any(each.kind == "exif" for each in laid):
                self.assertEqual("exif", next(each.kind for each in laid if each.marker != 0xE0),
                                 "the EXIF segment made is not laid where ExifTool lays one: after the APP0, first")
            kinds = {kind for field in after if field not in stale for kind, _name in fields.EDITED_AS[field]}
            if "xmp" in kinds and (not segments_outside(data, {"exif", "xmp", "iptc"})
                                   or (name, op) in EXTENSION_JOINED):
                # The extension segments a packet split into are its own, and one joined into it (EXTENSION_JOINED);
                # an extension the photo held is kept.
                kinds.add("xmp-extension")
            if "xmp" in kinds and name in IFD0_PACKET_ITEMS:
                # The XMP packet an EXIF holds is given the write's XMP changes (segment_edits._ifd0_packet).
                kinds.add("exif")
            self.assertEqual(segments_outside(data, kinds), segments_outside(now, kinds),
                             "the own %s changed a segment none of its fields is held in" % how)
        elif format_of(copy) == "png":
            self.assertEqual(chunks_outside(data), chunks_outside(now),
                             "the library's rewrite changed a PNG chunk none of its fields is held in, or its IDAT run")
        elif format_of(copy) == "tiff":
            # The library's rewrite of a TIFF moves no strip and changes no byte of one (containers.TiffFile.picture).
            self.assertEqual(picture_of(data), picture_of(now), "the library's rewrite moved or changed a TIFF's strips")
        back, commands = self.counted(lambda: self.fields.read_back(copy, list(after)))
        self.assert_answered(copy, "read", commands)
        self.assertEqual({}, {field: (back.get(field), oracle_value(row, field)) for field in plain
                              if not lands(field, oracle_value(row, field), back.get(field))
                              and not (later and field == later[0] and not back.get(field))}, "read back")
        if fields.REGION_INFO in after:
            self.assertTrue(fields.reads_same(back, after), "a bake's regions read back as written")
        # S2.2: the same write again changes no byte, and a patch with nothing to write saves no record.
        again, _stale, error = oracle.written(self.fields, copy, after, own)
        self.assertEqual((now, None), (bytes_of(copy), error), "a second write of the same values")
        if how == P:
            self.assertEqual("unchanged", again)
        # S2.3: its undo, a write of what the file held: its targets as fields.as_patched says (a copy an XMP-only patch
        # of it leaves holds what the first write left), every other tag as the original's; an XMP-only patch of
        # properties the packet held, undone, gives the original bytes back.
        undo = {field: before.get(field, []) for field in after}
        how_back, stale_back, error = oracle.written(self.fields, copy, undo, own)
        self.assertIsNone(error)
        self.landed(copy, was, wanted, undo, stale_back, also, how_back, row, rewritten=how == R,
                    regions=None if regions is None else regions_of(was), own=library)
        xmp = [field for field in after if str(field).startswith("XMP")]
        if how == P == how_back and set(after) - set(stale) <= set(xmp) and all(before.get(field) for field in xmp):
            self.assertEqual(data, bytes_of(copy), "an XMP-only patch undone gives the original bytes back")
        if format_of(copy) == "tiff":
            # Tagged, untagged and tagged again, a TIFF's packet stays where the first write laid it: a value no longer
            # than the slot it replaces is written there (segment_edits._tiff_laid), the packet's padding keeping its
            # length, so the file does not grow by a packet a write.
            self.assertIsNone(oracle.written(self.fields, copy, after, own)[2])
            self.assertEqual(packet_entry(now), packet_entry(bytes_of(copy)),
                             "a TIFF written, undone and written again laid its XMP packet somewhere new")
        return row

    # ---- S3: a file cut short, not a photo, in a batch with one, held open, read-only, or on a share away ----

    def refused(self, path, words, sides=(False, True)):
        """A write of a keyword into `path` on each side fails saying `words`, the file as it was and nothing beside it."""
        data, folder = bytes_of(path), os.path.dirname(path)
        for own in sides:
            how, _stale, error = oracle.written(self.fields, path, {"XMP:Subject": ["Trips/Dune"]}, own)
            self.assertEqual(("failed", True), (how, words in (error or "")), error)
            self.assertEqual((data, [os.path.basename(path)]), (bytes_of(path), os.listdir(folder)))

    def test_a_file_cut_short_not_a_photo_or_one_bad_in_a_batch(self):
        cut, none, zeros, text = (self.copy(name) for name in ("cut_short", "no_picture", "zeros", "text_named_jpg"))
        with self.subTest("S3.1 cut short"):
            row = self.whole([cut])[paths.key(cut)]
            held = self.read([cut], oracle.READ)[paths.key(cut)]
            after = self.planned("cut_short", "keyword added", cut, held)
            before = self.read([cut], list(after))[paths.key(cut)]
            for own in (False, True):
                copy = self.copy("cut_short")
                self.assertEqual((R, None), oracle.written(self.fields, copy, after, own)[::2])
                # The library's rewrite, which gives the photo the EXIF segment it lacks for EXIF:XPKeywords.
                self.landed(copy, row, before, after, (), (), R, own=True)
                # DECISIONS 2026-10-15: a picture that stops short takes a write of its fields, its bytes as they were.
                self.assertEqual(oracle.outside(bytes_of(cut)), oracle.outside(bytes_of(copy)))
            self.refused(none, NOT_WRITTEN)
        with self.subTest("S3.2 not a photo"):
            for path in (zeros, text):
                found = self.fields.read([path], GROUPED)[paths.key(path)]
                self.assertIsInstance(found, field_values.Unreadable)
                (record,) = self.fields.whole([path])
                self.assertEqual((os.stat(path).st_mtime, os.stat(path).st_size, True, None),
                                 (record["mtime"], record["size"], bool(record.get("read_error")), record.get("unread")))
                self.refused(path, NOT_WRITTEN)
            self.assertEqual(field_values.NOT_A_PHOTO_READ, str(self.fields.read([text], GROUPED)[paths.key(text)]))
        with self.subTest("S3.3 one bad file in a batch"):
            tagged, camera = self.copy("tagged"), self.copy("camera")
            alone = {path: self.read([path], GROUPED)[paths.key(path)] for path in (tagged, camera)}
            found = self.fields.read([tagged, zeros, camera], GROUPED)
            self.assertEqual([alone[tagged], True, alone[camera]],
                             [found[paths.key(tagged)], isinstance(found[paths.key(zeros)], field_values.Unreadable),
                              found[paths.key(camera)]])
            records = self.fields.whole([tagged, zeros, camera])
            self.assertEqual([(os.stat(path).st_mtime, os.stat(path).st_size, bad) for path, bad in
                              ((tagged, False), (zeros, True), (camera, False))],
                             [(each["mtime"], each["size"], "read_error" in each) for each in records])
            _found, commands = self.counted(lambda: self.fields.read([tagged, camera], GROUPED))
            self.assertEqual(0, commands, "a batch of good files")

    def test_a_file_held_open_or_read_only_is_refused_as_it_was(self):
        tagged, clip = self.copy("tagged"), self.copy("mp4")
        with self.subTest("S3.4 held open"):
            for path in (tagged, clip):
                data, sides = bytes_of(path), (True,) if images.is_clip(path) else (False, True)
                with lock_owners.opened(path, lock_owners.NO_SHARING):
                    (record,) = self.fields.whole([path])
                    found = self.fields.read([path], GROUPED)[paths.key(path)]
                    written = [oracle.written(self.fields, path, {"XMP:Subject": ["Trips/Dune"]}, own)
                               for own in sides]
                self.assertEqual((metadata.HELD, None, True), (record.get("unread"), record["mtime"],
                                                                isinstance(found, field_values.Unreadable)))
                self.assertEqual([("failed", True)] * len(sides),
                                 [(how, in_place.OPEN_ELSEWHERE in (error or "")) for how, _stale, error in written],
                                 written)
                self.assertEqual((data, [os.path.basename(path)]), (bytes_of(path), os.listdir(os.path.dirname(path))))
        with self.subTest("S3.5 read-only"):
            for path in (tagged, clip):
                os.chmod(path, stat.S_IREAD)
                self.addCleanup(os.chmod, path, stat.S_IREAD | stat.S_IWRITE)
                wanted = GROUPED + (list(fields.CLIP_HEADER_DATES) if images.is_clip(path) else [])
                row = self.whole([path])[paths.key(path)]
                held = self.read([path], wanted)[paths.key(path)]
                self.assertEqual({}, {field: held[field] for field in wanted
                                      if not lands(field, oracle_value(row, field), held[field])})
            self.refused(tagged, field_values.NOT_MOVED.split(" (")[0])
            self.refused(clip, NOT_OPENED, sides=(True,))

    def test_a_share_that_does_not_answer_leaves_that_call_unread_and_the_next_answers(self):
        """S3.6: the stand-in's share does not answer for X, ExifTool's command naming it nor a look at it."""
        tagged, x, camera, clip = (self.copy(name) for name in ("tagged", "trailer", "camera", "mp4"))
        alone = {path: self.read([path], GROUPED)[paths.key(path)] for path in (tagged, camera)}
        data = {path: bytes_of(path) for path in (x, clip)}
        self.away = {paths.key(x), paths.key(clip)}
        found = self.fields.read([tagged, x, camera], GROUPED)
        self.assertEqual([True, True], [isinstance(found[paths.key(path)], field_values.NotAnswered) for path in (x, camera)])
        # The file before X answers as alone, or is of X's command (ExifTool reads a batch in one).
        self.assertTrue(isinstance(found[paths.key(tagged)], field_values.NotAnswered)
                        or found[paths.key(tagged)] == alone[tagged], found[paths.key(tagged)])
        self.assertEqual(alone[camera], self.fields.read([camera], GROUPED)[paths.key(camera)], "the next call answers")
        with self.fields.together():
            self.fields.read([tagged, x, camera], GROUPED)
            self.assertIsInstance(self.fields.read([camera], GROUPED)[paths.key(camera)], field_values.NotAnswered)
        self.assertEqual(alone[camera], self.fields.read([camera], GROUPED)[paths.key(camera)], "after the block")
        self.assertEqual(alone[tagged], self.fields.read([tagged], GROUPED)[paths.key(tagged)], "the file before X")
        # A write of X on each side a write takes (a clip's is journaled alone: S2.1's outside case is Refused):
        # the library's rewrite and the own patch, each its folder not answering.
        rewrite = field_values.REWRITE_NOT_ANSWERED % in_place.SECONDS
        patch = field_values.PATCH_NOT_ANSWERED % in_place.SECONDS
        for path, own, words in ((x, False, rewrite), (x, True, patch), (clip, True, patch)):
            how, _stale, error = oracle.written(self.fields, path, {"XMP:Subject": ["Trips/Dune"]}, own)
            self.assertEqual(("failed", True), (how, words in (error or "")), (own, error))
            self.assertEqual((data[path], [os.path.basename(path)]), (bytes_of(path), os.listdir(os.path.dirname(path))),
                             "a write of X leaves it as it was, nothing beside it")

    # ---- S4: a format moved to TagPup's own writer starts no ExifTool for a write it refuses ----

    def test_a_refused_clip_write_starts_no_exiftool(self):
        """S4: a Fields that has started no ExifTool yet (none read with it) is given a clip's write: nothing starts one."""
        clip = self.copy("mov")
        with oracle.no_exiftool():
            for values, own in ((fields.title_fields(TITLE), False), ({fields.ORIENTATION: ["6"]}, True)):
                with self.subTest("S4", own=own):
                    (how, _stale, error), commands = self.counted(
                        lambda: oracle.written(self.fields, clip, values, own))
                    self.assertEqual(("failed", images.CLIP_NOT_EDITED, 0), (how, error, commands))

    # ---- S5: the own reader (J1; a PNG's and a TIFF's, P1) ----

    def test_every_photo_item_read_by_the_own_reader_is_exiftools_whole_read_or_its_refusal(self):
        names = [name for name, (ext, _maker) in corpus.ITEMS.items() if ext in FORMATS]
        copies = [self.copy(name) for name in names]
        # The oracle's batch fails whole on a file that is no photo; the refused are not compared with it.
        rows = self.whole([path for name, path in zip(names, copies) if name not in OWN_REFUSED])
        # ExifTool's, as every photo's was read before J2b and P1.
        theirs = fields_of_a_test.index_shaped(EXIFTOOL_PATH, [path for name, path in zip(names, copies)
                                                              if name not in OWN_REFUSED])
        for name, path in zip(names, copies):
            with self.subTest("S5.1", item=name):
                (own, baked), commands = self.counted(lambda: self.own_whole(path))
                self.assertEqual(0, commands, "the own reader sends ExifTool nothing, a refusal included")
                if name in OWN_REFUSED:
                    self.assertEqual((field_values.Unreadable, OWN_REFUSED[name]), (type(own), str(own)))
                else:
                    self.assertEqual(theirs[paths.key(path)]["raw_metadata"], own)
                    self.assertEqual(theirs[paths.key(path)]["baked"], baked)
                    self.assertEqual(rows[paths.key(path)]["SourceFile"], own["SourceFile"])
            if OWN_REFUSED.get(name, field_values.NOT_A_PHOTO_READ) != field_values.NOT_A_PHOTO_READ:
                with self.subTest("S5.1 a photo it refuses, read by every caller", item=name):
                    # Refused with the sentence, never ExifTool's: the index's read stamped with it. A file that is no
                    # JPEG, PNG, TIFF or clip by its first bytes is refused alike, with NOT_A_PHOTO_READ (S3.2).
                    (product,), commands = self.counted(lambda: self.fields.whole([path], bakes=True))
                    found, more = self.counted(lambda: self.fields.read([path], GROUPED)[paths.key(path)])
                    self.assertEqual((os.stat(path).st_mtime, OWN_REFUSED[name], None, OWN_REFUSED[name], 0),
                                     (product["mtime"], product.get("read_error"), product.get("unread"), str(found),
                                      commands + more))
            with self.subTest("S5.3 its format by its first bytes", item=name):
                kind = in_place.header_held(path)[0]
                if OWN_REFUSED.get(name) == field_values.NOT_A_PHOTO_READ:
                    self.assertIsNone(kind)
                else:
                    self.assertEqual((format_of(path), rows[paths.key(path)][MIME_TYPE] if paths.key(path) in rows
                                      else containers.MIME_TYPES[format_of(path)]), (kind, containers.MIME_TYPES[kind]))

    def test_every_other_items_format_is_told_by_its_first_bytes_as_the_oracle_names_it(self):
        names = [name for name, (ext, _maker) in corpus.ITEMS.items() if ext not in FORMATS]
        copies = [self.copy(name) for name in names]
        rows = self.whole(copies)
        for name, path in zip(names, copies):
            with self.subTest("S5.3 its format by its first bytes", item=name):
                kind = in_place.header_held(path)[0]
                mime = containers.MIME_TYPES[kind]
                self.assertEqual(format_of(path), kind)
                oracle = rows[paths.key(path)][MIME_TYPE]
                self.assertEqual(oracle if kind != "clip" else None, mime, oracle)
                self.assertTrue(oracle.startswith("video/") if kind == "clip" else oracle.startswith("image/"), oracle)

    def test_the_own_reader_of_a_share_not_answering_a_file_held_open_or_gone_reads_nothing(self):
        tagged, camera = self.copy("tagged"), self.copy("camera")
        self.away = {paths.key(tagged)}
        with self.subTest("S5.2 its share does not answer"):
            self.assertIsInstance(self.own_read(tagged), field_values.NotAnswered)
            looked = []
            with mock.patch.object(in_place, "header_held", side_effect=lambda path: looked.append(path)
                                   or real_header_held(path)):
                found = self.fields.read([tagged, camera], GROUPED)
            self.assertEqual(([tagged], [True, True]), (looked, [isinstance(found[paths.key(path)], field_values.NotAnswered)
                                                                 for path in (tagged, camera)]),
                             "one read waits one deadline: the file after it is not opened")
        self.away = set()
        with self.subTest("S5.2 the next read answers"):
            self.assertEqual(self.fields.whole([tagged])[0]["raw_metadata"], self.own_read(tagged))
        with self.subTest("S5.2 held open"), lock_owners.opened(tagged, lock_owners.NO_SHARING):
            self.assertTrue(str(self.own_read(tagged)).startswith(field_values.NOT_OPENED.split("%")[0]))
            self.assertRaises(field_values.Unreadable, self.fields.read_one, tagged, GROUPED)
            (record,) = self.fields.whole([tagged])
            self.assertEqual((metadata.HELD, None), (record.get("unread"), record["mtime"]), "held: unread, no stamp")
        with self.subTest("S5.2 another program rewrites its first bytes as it is read"):
            # Its format is told once, by one read of its first bytes. Was: read twice, a JPEG by the first and no JPEG by
            # the second, the layout's Unreadable raised with no error (None).
            real_read = containers.read

            def rewritten(handle, *args):
                with open(camera, "r+b") as other:
                    other.write(bytes([0x89]) + b"PNG")
                return real_read(handle, *args)
            with mock.patch.object(containers, "read", rewritten):
                kind, layout, _header = in_place.header_held(camera)
            self.assertEqual(("jpeg", True), (kind, isinstance(layout, containers.Jpeg)))
        os.remove(tagged)
        with self.subTest("S5.2 gone"):
            self.assertTrue(str(self.own_read(tagged)).startswith(field_values.NOT_OPENED.split("%")[0]))
            self.assertRaises(field_values.Unreadable, self.fields.read_one, tagged, GROUPED)
            (record,) = self.fields.whole([tagged])
            self.assertEqual((metadata.NO_STAT, None), (record.get("unread"), record["mtime"]), "gone: unread, no stamp")


if __name__ == "__main__":
    unittest.main()
