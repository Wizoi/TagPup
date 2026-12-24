"""The layout of a video's boxes, a JPEG's metadata segments, a PNG's chunks and a TIFF's tags, read from a file already
open: where each piece sits and how long it is, so that an in-place write of the file's metadata knows where the XMP lives
and how much room is beside it, and a read of its fields finds them.

Reads only, and only headers: a MOV/MP4/M4V is walked by seeking from one box header to the next (a 10 GB clip costs a
few dozen small reads, never its media data); a JPEG is read up to its first scan, the picture itself never. It takes an
open binary file rather than a path, so it makes no look of its own: the caller opens the file and bounds the reading on a
share (`shares.bounded`). Whatever the bytes, `read` answers `Video`, `Jpeg`, `Png`, `TiffFile` or `Unreadable`, never an
exception: a file cut short, a box that claims more than the file holds, or bytes that are no box at all end the walk as the layout's
`tail`, and a read that fails part-way is `Unreadable` with its reason.

    Video   the top-level boxes in order (moov and udta with their children), the XMP box wherever it is (a `uuid` box
            BE7ACFCB-97A9-42E8-9C71-999491E3AFAC at the top level, as ExifTool writes into an MP4 and as an append at
            the end leaves it; or `XMP_` inside moov's udta, as ExifTool writes into a .mov), the free/skip/wide boxes
            beside a box (room a write may take), moov before or after mdat, moof (a fragmented file), the clip's
            QuickTime title item (moov/udta/meta/ilst/\xa9nam, `title_item`) and its Microsoft Xtra box
            (moov/udta/Xtra, `xtra`), where Windows keeps the clip's Tags; and the creation time each of its
            movie, track and media headers holds (mvhd, moov/trak/tkhd, moov/trak/mdia/mdhd: `headers`).
    Jpeg    the segments up to the first scan, each APP1 EXIF, APP1 XMP and APP13 Photoshop (IPTC) segment with its
            slack: the bytes a rewrite of the segment at its old length may use, as the in-place study defined them
            (DECISIONS 2026-11-02, "THE JPEG PATCH IS BUILT WITH THE VIDEOS"): XMP's whitespace between </x:xmpmeta>
            and the packet's end (one newline kept), EXIF's zero bytes after the last data its IFDs point at, IPTC's
            dummy 8BIM resource (PAD_RESOURCE) at the end; its resources, of another signature than 8BIM too, as
            ExifTool's read walks them (`Resource.foreign`, which an edit refuses); and bytes after the last resource
            that are no resource (`stray`), which break ExifTool's next write and Windows' reader.
    Png     its chunks to IEND, the bytes of those a read of its fields needs (its text chunks and eXIf, each checked by
            its CRC), every other chunk passed by its length: IDAT's picture is never read (docs/plans/own-metadata-
            library.md, P1).
    TiffFile its first page's IFDs (IFD0, its Exif, GPS and Interoperability IFDs), each read by seeking to where it
            lies, as a clip's boxes are, and the values of the tags a read of its fields takes: laid again as an EXIF
            block's TIFF (`exif_tiff`); its IPTC-NAA's datasets and its Photoshop resources as an APP13's. The picture
            is never read, wherever the IFDs lie beside it.

Each layout says where its picture lies (`picture`), the span a rewrite copies whole and the picture check and the daily
review compare: a JPEG's first scan to its end, a PNG's first IDAT to its end, a TIFF's strips or tiles; None for one of
them whose picture is not found, and for a layout whose picture the library does not locate (a clip, a BigTIFF, a file
of no format it reads), which no rewrite takes (a clip's patch checks the bytes it wrote). `picture_of` is the one read of it: which formats have a checked picture is said here alone.
"""
import struct
import zlib
from dataclasses import dataclass, field, replace

from tagpup.files import images

#: The usertype of the `uuid` box that holds a video's XMP.
XMP_UUID = bytes.fromhex("BE7ACFCB97A942E89C71999491E3AFAC")
#: Boxes that hold nothing and may be taken by a write beside them.
FREE_TYPES = frozenset({"free", "skip", "wide"})
#: Boxes whose children are walked, and which of those children are walked in turn: where ExifTool puts a .mov's XMP
#: (moov/udta/XMP_), and where a clip's QuickTime title is (moov/udta/meta/ilst/\xa9nam: every one of the 2,018
#: photo_index clips holding one, counted 2026-11-08), and where a clip's track and media headers are (moov/trak/tkhd,
#: moov/trak/mdia/mdhd), and the metadata boxes the clip reader reads (tagpup.files.clip_fields): moov/meta (Apple's
#: and Android's keys, 1,415 clips, the C1 census 2026-12-06) and moov/trak/meta (a lens's keys, 5). An ilst's children
#: are its items, whatever their four bytes (ITEM_LISTS: an 'mdta' meta numbers them); an item's own boxes are listed
#: from its bytes (`listed`). No deeper: a box of garbage nested in itself is not followed down.
CONTAINERS = {"moov": frozenset({"udta", "trak", "meta"}), "udta": frozenset({"meta"}), "meta": frozenset({"ilst"}),
              "ilst": frozenset(), "trak": frozenset({"mdia", "meta"}), "mdia": frozenset()}
#: The containers whose children are items: any four bytes are an item's type (a key's number, 1 and up).
ITEM_LISTS = frozenset({"ilst"})
#: The boxes holding a clip's creation time (the movie's header, each track's and each media's): a full box, its one
#: version byte and three flag bytes, then its creation time in seconds since 1904-01-01, 4 bytes in version 0 and 8 in
#: version 1 (ISO/IEC 14496-12).
HEADER_TYPES = ("mvhd", "tkhd", "mdhd")
#: The bytes of a header's creation time by its version byte: the one place the rule is spelled (Box.width).
HEADER_WIDTH = {0: 4, 1: 8}
#: The box of a clip's QuickTime title (ExifTool's QuickTime:Title), an item of an ilst; QuickTime's older user data
#: keeps one directly in udta.
TITLE_ITEM = "\xa9nam"
#: The box Windows keeps a clip's Tags in (its WM/Category entry) and the other properties it writes: every one of the
#: 2,103 photo_index clips holding one holds one, directly in moov/udta (counted 2026-11-09); none holds two, none one
#: elsewhere.
XTRA = "Xtra"
#: The handler (its hdlr's) of a meta box whose ilst holds items by their four-letter names, TITLE_ITEM among them; a
#: 'mdta' meta's ilst holds numbered items its keys box names.
ITEM_HANDLER = "mdir"
#: The boxes a meta box written without a full box's version and flags (QuickTime's form) starts with; an MP4's meta
#: has the 4 bytes first. ExifTool tells the two forms so.
_META_CHILDREN = frozenset({"hdlr", "keys", "ilst", "mhdr"})
#: What a MOV/MP4/M4V starts with: an ftyp box (every one of the live .mov/.mp4/.m4v files under the libraries' roots,
#: counted 2026-12-07; the skip box once counted before it, 0 now: one starting so is refused, as an older format, field_values.OldFormat).
FIRST_TYPES = frozenset({"ftyp"})
#: {format: the bytes a file of it starts with} of the formats told by a signature (format_of); a TIFF is told by its
#: header (tiff_head), a clip by its first box (FIRST_TYPES).
SIGNATURES = {"jpeg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n"}
#: {format: the MIME type ExifTool names a file of it by (File:MIMEType)}; a clip's is its ftyp brand's, which the clip
#: reader does not name (no field of the library's is a MIME type): None.
MIME_TYPES = {"jpeg": "image/jpeg", "png": "image/png", "tiff": "image/tiff", "clip": None}
#: The formats whose fields the library reads: `read` answers each one's layout with what a read of its fields needs
#: (in_place.header_held): a JPEG's, a PNG's and a TIFF's by segment_edits, a clip's (a MOV, an MP4, an M4V) by
#: clip_fields (C1).
FIELD_FORMATS = frozenset({"jpeg", "png", "tiff", "clip"})
#: How many of a file's first bytes format_of is given.
START = 16
#: The id of the 8BIM resource the in-place writer pads an IPTC segment with, and the only id read as that padding:
#: 0x0DAC (3500), in the gap Adobe's Photoshop File Formats Specification leaves undefined between Origin Path Info
#: (0x0BB8) and the Plug-In resources (0x0FA0), so no program writes it with a meaning. It was 0x2710 before it was
#: merged, which is Photoshop's Print Flags Information: 7 of 300 photo_index JPEGs hold a real one (a reviewer's count,
#: 2026-11-03), which the patch then took as its padding and wrote zeros over.
PAD_RESOURCE = 0x0DAC
#: The fewest bytes an 8BIM resource takes: its signature, id, an empty name and its length, no data.
LEAST_RESOURCE = 12
#: The 8BIM resource of a Photoshop segment that holds its IPTC-IIM records.
IPTC_RESOURCE = 0x0404
#: The longest body a JPEG segment holds: its length field, at most 65,535, counts its own two bytes.
MOST_BODY = 0xFFFF - 2
#: The fewest bytes of whitespace an XMP packet keeps between </x:xmpmeta> and <?xpacket end=: the one line break
#: ExifTool ends its padding with. The slack a packet gives, the padding an edit leaves and the patch's fit all count
#: from it (`xmp_packet.padding` lays the bytes).
XMP_PADDING_LEAST = 1

XMP_HEAD = b"http://ns.adobe.com/xap/1.0/\0"
#: What an extended XMP segment's body starts with, before its GUID, lengths and part (xmp_packet.joined).
XMP_EXTENSION_HEAD = b"http://ns.adobe.com/xmp/extension/\0"
#: What an EXIF segment's body starts with, before its TIFF block.
EXIF_HEAD = b"Exif\0\0"
#: What a Photoshop (APP13) segment's body starts with, before its 8BIM resources.
IPTC_HEAD = b"Photoshop 3.0\0"
#: The signatures of the resources ExifTool's Photoshop read walks past beside 8BIM's, reading none of their ids as
#: Photoshop's (Photoshop.pm, ProcessPhotoshop: ImageReady's PHUT, PhotoDeluxe's MeSa).
_OTHER_SIGNATURES = (b"PHUT", b"DCSR", b"AgHg", b"MeSa")
_PACKET_END = b"<?xpacket end="
_XMPMETA_END = b"</x:xmpmeta>"
#: Bytes of each TIFF field type (EXIF): a type not here makes the EXIF slack unknown, taken as none.
TIFF_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
#: TIFF tags that point at another IFD, (the name of the IFD each points at, the name of the IFD holding it): Exif and
#: GPS from IFD0, Interoperability from Exif. The one statement of which IFD points at which: `walk` names each IFD by
#: it, and a TIFF's write repoints the tag where it lays a table anew (segment_edits._tiff_laid).
SUB_IFDS = {0x8769: ("exif", "ifd0"), 0x8825: ("gps", "ifd0"), 0xA005: ("interop", "exif")}
#: Tags that point at bytes the walk of an EXIF block does not follow: strips, tiles, SubIFDs.
_UNFOLLOWED = frozenset({0x0111, 0x0144, 0x014A})
#: Lengths of the vendor headers before a MakerNote's IFD (none: Canon; 6 "AOC"; 8 "OLYMP"; 12 "SONY DSC", "Panasonic",
#: "FUJIFILM", "OLYMPUS II"; 14 "Apple iOS"; 18 Nikon's type 3, whose TIFF header is found first).
NOTE_HEADERS = (0, 6, 8, 10, 12, 14, 18)


def picture_of(handle):
    """((start, end), ...) of the picture of the file open in `handle`, from its layout (read), in the order a reader
    decodes it: a JPEG's first scan to its end, a PNG's first IDAT to its end (one span each), a TIFF's strips or tiles
    (TiffFile.picture); None for a JPEG, PNG or TIFF whose picture is not found, a file whose picture the library does
    not locate (a clip, a WebP, a BigTIFF), or a read that failed (an Unreadable with its error). The one answer of which files' pictures
    are checked: the picture check's (field_values._same_picture) and the daily review's."""
    return read(handle).picture


def outside(picture, size):
    """[(start, end)] of the bytes of a file of `size` bytes that its `picture` (picture_of's spans) leaves, in file
    order, one before each run of touching spans and one after the last, each possibly empty: what a rewrite may edit
    and the picture check compares with what the rewrite read (field_values._same_picture). A JPEG's or a PNG's: its
    bytes before its picture, and an empty one at its end."""
    gaps, at = [], 0
    for start, end in sorted(picture):
        if start > at or not gaps:
            gaps.append((at, max(at, start)))
        at = max(at, end)
    gaps.append((at, max(at, size)))
    return gaps


@dataclass(frozen=True)
class Refusal:
    """What the three block editors (`xmp_packet`, `exif_block`, `iptc_block`) answer for input they do not wholly
    understand or a change they will not make: a sentence, nothing changed. `fault`: the block the editor built does not
    read back as written, a fault of the writer and not of the photo, which segment_edits refuses as no write at all
    (tagpup.core.result.Refused) rather than hand it to a rewrite that would only hide it (as xmp_packet.checked's)."""
    reason: str
    fault: bool = False


@dataclass(frozen=True)
class Edited:
    """What an editor answers for a change made: the new bytes of the packet, EXIF body or APP13 body, and whether the
    length is not what it was (the change did not fit, or `grow` was given): the segment must then be rewritten, not
    patched."""
    body: bytes
    length_changed: bool


@dataclass(frozen=True)
class Unreadable:
    """Not a layout this reads, or a read that failed: `reason` says which, in a sentence; `error`, the OSError of a read
    that failed (a share gone part-way), None for bytes that are no layout this reads."""
    reason: str
    error: object = field(default=None, compare=False)

    #: Its picture is not found: a read that failed (`error`), or bytes no layout here reads (picture_of).
    picture = None


@dataclass(frozen=True)
class Tail:
    """Where the walk stopped before the end of the file: `reason` "truncated" (a box or segment claims more bytes than
    the file holds; `claimed` is how many) or "garbage" (bytes that are no box or segment header). `blank`: a garbage
    tail of nothing but zero bytes, BLANK_MOST or fewer of them (the padding a Canon camera leaves after mdat; 9,556 in the
    owner's 2014 Leavenworth clip): no reader finds a box there, so a box written over it is found."""
    offset: int
    reason: str
    claimed: int = 0
    type: str = ""
    blank: bool = False

#: The most zero bytes after a clip's last box that are read to know they are all zero (a tail of more is garbage).
BLANK_MOST = 1 << 20


@dataclass(frozen=True)
class Box:
    """One ISO-BMFF box: `size` is the whole box, its header included; `header` is 8, 16 for a 64-bit size, and 16 more
    for a `uuid` box's usertype. `to_end` is a box stored with size 0 (it runs to the end of the file). `children` are
    walked only as CONTAINERS says; `broken` is a container whose children do not fit in it. `handler`, a meta box's
    handler type (ITEM_HANDLER), None for another box or a meta with no one hdlr. `version` and `created`, a header's
    (HEADER_TYPES) version byte and the creation time it stores, read under moov; None for another box, and `created`
    None for a header of another version or too short to hold one."""
    type: str
    offset: int
    size: int
    header: int
    uuid: bytes = None
    to_end: bool = False
    children: tuple = ()
    broken: bool = False
    handler: str = None
    version: int = None
    created: int = None

    @property
    def end(self):
        return self.offset + self.size

    @property
    def width(self):
        """The bytes of a header's creation time (HEADER_WIDTH); None for a box that is no header or of a version other
        than 0 and 1."""
        return HEADER_WIDTH.get(self.version)

    @property
    def payload(self):
        """Where the box's content starts (after the usertype of a `uuid` box)."""
        return self.offset + self.header

    @property
    def is_xmp(self):
        return (self.type == "uuid" and self.uuid == XMP_UUID) or self.type == "XMP_"


@dataclass(frozen=True)
class Video:
    """A MOV/MP4/M4V's top-level boxes, in file order, and where their walk stopped short (`tail`, None at the end)."""
    file_size: int
    boxes: tuple
    tail: Tail = None
    #: A clip's picture is not located: its write is a patch of its XMP's boxes alone (picture_of).
    picture = None

    def of_type(self, kind):
        return tuple(box for box in self.boxes if box.type == kind)

    @property
    def moov(self):
        """The first moov box, None for none."""
        found = self.of_type("moov")
        return found[0] if found else None

    @property
    def fragmented(self):
        return bool(self.of_type("moof"))

    @property
    def xmp(self):
        """((path of box types, box), ...): every XMP box, top-level `uuid` and moov/udta/XMP_ alike, in file order."""
        return tuple(_xmp_boxes(self.boxes, ()))

    def in_udta(self, kind):
        """Every box of type `kind` directly in the first moov's udta, in file order."""
        moov = self.moov
        return tuple(child for udta in (moov.children if moov else ()) if udta.type == "udta"
                     for child in udta.children if child.type == kind)

    @property
    def titles(self):
        """Every QuickTime title item (TITLE_ITEM) under the first moov's udta, in file order: directly in it, or in the
        ilst of a meta in it, whatever the meta's handler."""
        listed = tuple(item for meta in self.in_udta("meta") for ilst in meta.children if ilst.type == "ilst"
                       for item in ilst.children if item.type == TITLE_ITEM)
        return tuple(sorted(self.in_udta(TITLE_ITEM) + listed, key=lambda box: box.offset))

    @property
    def item_lists(self):
        """Every ilst of a moov/udta/meta whose handler is ITEM_HANDLER, in file order, as the clip reader reads each of
        a meta's (clip_fields._meta: one clip's meta holds two, the C1 census); () when one of them or its meta does not
        fit."""
        metas = [meta for meta in self.in_udta("meta") if meta.handler == ITEM_HANDLER]
        found = [ilst for meta in metas for ilst in meta.children if ilst.type == "ilst"]
        if any(each.broken for each in metas + found):
            return ()
        return tuple(found)

    @property
    def title_item(self):
        """The clip's one QuickTime title item, in an item list (item_lists); None for none, for two anywhere under
        moov/udta (one clip of photo_index holds two, 2026-11-08), or for one elsewhere (directly in udta)."""
        found = self.titles
        if len(found) != 1 or not any(found[0] in ilst.children for ilst in self.item_lists):
            return None
        return found[0]

    @property
    def xtra(self):
        """The clip's one Microsoft Xtra box (XTRA), directly in moov/udta; None for none, or for two."""
        found = self.in_udta(XTRA)
        return found[0] if len(found) == 1 else None

    @property
    def headers(self):
        """Every header box (HEADER_TYPES) under the first moov, its tracks' and their media's, in file order."""
        moov = self.moov
        return tuple(_headers_in(moov.children if moov else ()))

    @property
    def headers_whole(self):
        """False when a track or its media box holds children that do not fit (`broken`): a header in it is missing from
        `headers`, and a write of every header would leave that one as it was."""
        return not any(track.broken or any(media.broken for media in track.children if media.type == "mdia")
                       for track in (self.moov.children if self.moov else ()) if track.type == "trak")

    def slack_beside(self, box):
        """(free boxes just before `box`, free boxes just after it): the runs of free/skip/wide boxes that touch it among
        its siblings (the top level, or the container that holds it)."""
        siblings = _siblings_of(self.boxes, box)
        if siblings is None:
            return (), ()
        at = siblings.index(box)
        before, after = [], []
        for other in reversed(siblings[:at]):
            if other.type not in FREE_TYPES:
                break
            before.insert(0, other)
        for other in siblings[at + 1:]:
            if other.type not in FREE_TYPES:
                break
            after.append(other)
        return tuple(before), tuple(after)


@dataclass(frozen=True)
class Resource:
    """One resource of a Photoshop (APP13) segment: `size` is the whole resource, header and padding included; its data
    is `length` bytes at file offset `data`; `signature` 8BIM, or another ExifTool's read walks past (_OTHER_SIGNATURES:
    1 / 0 / 0 / 0 JPEGs hold PHUT resources before the IPTC block, counted 2026-11-30)."""
    id: int
    offset: int
    size: int
    data: int
    length: int
    signature: bytes = b"8BIM"

    @property
    def foreign(self):
        """Of another signature than 8BIM: none of its ids is Photoshop's; an edit keeps its bytes, as it keeps every
        resource but 0x0404 (iptc_block, J3b)."""
        return self.signature != b"8BIM"

    @property
    def iptc(self):
        """The IPTC block (0x0404) of Photoshop's."""
        return self.id == IPTC_RESOURCE and not self.foreign


@dataclass(frozen=True)
class Segment:
    """One JPEG marker segment: `offset` of its 0xFF, `size` from the marker to its end. `kind` is "exif", "xmp",
    "xmp-extension", "iptc", "sos" or "other". `slack` and `stray` as the module says; `resources` of an IPTC segment."""
    marker: int
    offset: int
    size: int
    kind: str
    slack: int = 0
    stray: int = 0
    resources: tuple = ()

    @property
    def end(self):
        return self.offset + self.size

    @property
    def holds_iptc(self):
        """An APP13 holding Photoshop's IPTC block (0x0404): of two APP13 (0 / 2 / 0 / 3), the one a write edits and a
        read reads (segment_edits), two holding it no write of the library's (in_place._header_of)."""
        return any(each.iptc for each in self.resources)


@dataclass(frozen=True)
class Jpeg:
    """A JPEG's segments from its start to its first scan (`image_offset`, None when the file stops before one)."""
    file_size: int
    segments: tuple
    image_offset: int = None
    tail: Tail = None

    def of_kind(self, kind):
        return tuple(segment for segment in self.segments if segment.kind == kind)

    @property
    def has_picture(self):
        """Whether its first scan was found: a JPEG with none (a copy cut short) is neither read nor written by the
        library, each refusal saying so in its caller's words."""
        return self.image_offset is not None

    @property
    def picture(self):
        """((its first picture byte, its end),) of the picture a rewrite copies and the picture check compares: its
        first scan to its end; None for a JPEG with none. A PNG's is its first IDAT to its end (Png.picture)."""
        return None if self.image_offset is None else ((self.image_offset, self.file_size),)

    def _only(self, kind):
        found = self.of_kind(kind)
        return found[0] if len(found) == 1 else None

    @property
    def exif(self):
        """The EXIF segment; None for none, or for more than one (which one a reader takes is not this module's to say)."""
        return self._only("exif")

    @property
    def xmp(self):
        """The XMP segment; None for none, or for more than one."""
        return self._only("xmp")

    @property
    def iptc(self):
        """The Photoshop (IPTC) segment; None for none, or for more than one."""
        return self._only("iptc")


def format_of(start):
    """The format of a file whose first bytes are `start` (START of them, fewer for a smaller file), whatever its name
    says: "jpeg" or "png" by SIGNATURES, "tiff" by its header, "clip" by its first box (FIRST_TYPES); None for any other.
    The one telling of a file's format by its bytes: `read`'s, the own reader's (field_values._format_of) and the picture
    check's."""
    found = next((kind for kind, signature in SIGNATURES.items() if start.startswith(signature)), None)
    if found is None and tiff_head(start) is not None:
        found = "tiff"
    if found is None and len(start) >= 8 and start[4:8].decode("latin-1") in FIRST_TYPES:
        found = "clip"
    return found


#: The brands of the HEIF family (HEIC and AVIF, still and sequence): a box file of one is no clip, whatever it holds.
HEIF_BRANDS = frozenset({b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"hevm", b"hevs", b"mif1", b"mif2",
                         b"msf1", b"miaf", b"avif", b"avis"})
#: How many first bytes head_kind needs: a phone's ftyp box (its brands) is some thirty.
HEAD = 64


#: What a file is named by, for each kind its bytes tell (head_kind): the endings of its kind, the first given to a name
#: that ends otherwise; the library's own (images.PHOTO_TYPES, VIDEO_TYPES), by the MIME type of each.
_MP4, _MOV = ([ending for ending, mime in images.VIDEO_TYPES.items() if mime == wanted]
              for wanted in ("video/mp4", "video/quicktime"))
ENDINGS = dict({kind: tuple(ending for ending, mime in images.PHOTO_TYPES.items() if mime == MIME_TYPES[kind])
                for kind in ("jpeg", "png", "tiff")}, mov=tuple(_MOV + _MP4), mp4=tuple(_MP4 + _MOV))
#: Whether each kind of ENDINGS is a "photo" or a "video".
MEDIA = dict.fromkeys(("jpeg", "png", "tiff"), "photo") | dict.fromkeys(("mov", "mp4"), "video")


def brands_of(ftyp):
    """The brands (the major, then the compatible ones) an ftyp box's payload `ftyp` names."""
    return {ftyp[:4]} | {ftyp[at:at + 4] for at in range(8, len(ftyp) - 3, 4)}


def head_kind(start):
    """What a file is by its first HEAD bytes `start` alone: "jpeg", "png", "tiff", "heif" (an ftyp naming a HEIF brand:
    no kind the library takes), "mov" (major brand `qt  `) or "mp4" (any other ftyp), None for any other. By format_of
    and brands_of: the one rule of what the bytes are; the file's end is not looked at. The kinds ENDINGS has."""
    found = format_of(start)
    if found != "clip":
        return found
    size = int.from_bytes(start[:4], "big")
    if brands_of(start[8:max(size, 8)]) & HEIF_BRANDS:
        return "heif"
    return "mov" if start[8:12] == b"qt  " else "mp4"


def read(handle, start=None, kept=frozenset()):
    """The layout of the file open in `handle` (binary, seekable): `Video`, `Jpeg`, `Png`, `TiffFile` or `Unreadable`.
    Never raises for what the bytes hold or for a read that fails. `start`: its first START bytes, read already by a
    caller that told its format by them (in_place.header_held), so that the format is told once, from one read of them.
    `kept`: the tags whose values a TIFF's read takes (segment_edits.TIFF_KEPT, TiffFile.exif); no other value is read."""
    try:
        file_size = handle.seek(0, 2)
        start = _read_at(handle, 0, START) if start is None else start
        kind = format_of(start)
        if kind == "jpeg":
            return _read_jpeg(handle, file_size)
        if kind == "clip":
            return _read_video(handle, file_size)
        if kind == "png":
            return _read_png(handle, file_size)
        if kind == "tiff":
            return _read_tiff(handle, file_size, start, kept)
        return Unreadable("neither a JPEG, a PNG, a TIFF nor a MOV/MP4/M4V: it starts with none of their marks")
    except OSError as problem:
        return Unreadable("the file could not be read: %s" % problem, problem)


def video_of(handle):
    """The layout of the clip open in `handle` (a Video), or None when it is no MOV/MP4/M4V the walk reads. Raises the
    OSError of a read that failed on the way (a share gone part-way through the walk), which is "could not be read",
    never "no clip" (#2540): the one telling of a walk's failure a patch's read (in_place) and a conversion's
    (clip_carry.held) of one clip share."""
    layout = read(handle)
    if isinstance(layout, Unreadable) and layout.error is not None:
        raise layout.error
    return layout if isinstance(layout, Video) else None


def _read_at(handle, offset, count):
    handle.seek(offset)
    return handle.read(count)


# --- video --------------------------------------------------------------------------------------------------------


def _box_type(raw):
    """The four characters of a box type, None when they are not printable (garbage, not a box). QuickTime's own types
    start with the copyright sign (0xA9)."""
    if len(raw) != 4 or not all(32 <= b < 127 or b == 0xA9 for b in raw):
        return None
    return raw.decode("latin-1")


def _header(handle, offset, end, item=False):
    """(type, size, header length, uuid, to_end) of the box at `offset`, `end` being where its parent ends; a str reason
    ("garbage" or "truncated") when there is no whole box header there, or (type, size...) with a size past `end` for
    the caller to call truncated. `item`: a box of an item list (ITEM_LISTS), whose type is any four bytes."""
    want = min(32, end - offset)
    head = _read_at(handle, offset, want)
    if len(head) < want:
        return "truncated"      # the file holds fewer bytes than its size said: it is being cut or written
    if want < 8:
        return "garbage"
    size = int.from_bytes(head[:4], "big")
    kind = head[4:8].decode("latin-1") if item else _box_type(head[4:8])
    if kind is None:
        return "garbage"
    header, to_end = 8, False
    if size == 1:
        if len(head) < 16:
            return "truncated"
        size, header = int.from_bytes(head[8:16], "big"), 16
    elif size == 0:
        size, to_end = end - offset, True
    uuid = None
    if kind == "uuid":
        if len(head) < header + 16:
            return "truncated"
        uuid = bytes(head[header:header + 16])
        header += 16
    if size < header:
        return "garbage"
    return kind, size, header, uuid, to_end


def _blank(handle, offset, file_size):
    """Is everything from `offset` to the end of the file zero bytes, a box header's worth (8: fewer is a file cut in a
    header) to BLANK_MOST of them?"""
    return 8 <= file_size - offset <= BLANK_MOST and not _read_at(handle, offset, file_size - offset).strip(b"\0")


def _read_video(handle, file_size):
    boxes, tail, offset = [], None, 0
    while offset < file_size:
        found = _header(handle, offset, file_size)
        if isinstance(found, str):
            tail = Tail(offset, found, blank=found == "garbage" and _blank(handle, offset, file_size))
            break
        kind, size, header, uuid, to_end = found
        if offset + size > file_size:
            tail = Tail(offset, "truncated", claimed=size, type=kind)
            break
        children, broken, handler = (), False, None
        if kind in CONTAINERS:
            children, broken, handler = _walked(handle, kind, offset + header, offset + size)
        boxes.append(Box(kind, offset, size, header, uuid, to_end, children, broken, handler))
        offset += size
    if not boxes:
        return Unreadable("a MOV/MP4/M4V whose first box is not whole")
    return Video(file_size, tuple(boxes), tail)


def _children(handle, start, end, walked, items=False):
    """(the boxes from `start` to `end`, the children of those of `walked` among them; True when one does not fit). Fewer than 8 bytes left, or a size of 0, is the end
    of the list (QuickTime ends a udta with four zero bytes). `items`: the boxes are an item list's (_header's `item`)."""
    found, offset = [], start
    while end - offset >= 8:
        head = _read_at(handle, offset, 4)
        if head == b"\0\0\0\0":
            break
        header = _header(handle, offset, end, items)
        if isinstance(header, str):
            return tuple(found), True
        kind, size, length, uuid, to_end = header
        if offset + size > end:
            return tuple(found), True
        children, broken, handler = (), False, None
        if kind in walked:
            children, broken, handler = _walked(handle, kind, offset + length, offset + size)
        version, created = _created(handle, kind, offset + length, offset + size)
        found.append(Box(kind, offset, size, length, uuid, to_end, children, broken, handler, version, created))
        offset += size
    return tuple(found), False


def boxes_in(handle, start, end):
    """(the boxes from `start` to `end` of the file open in `handle`, each read by its header alone, none of their
    children walked; True when one does not fit or is no box): the boxes of a box the walk does not follow, read where
    they lie as a walk reads them (_children), never wholly: a camera's CNTH in a clip (tagpup.files.clip_fields)."""
    return _children(handle, start, end, frozenset())


def _created(handle, kind, start, end):
    """(the version byte, the creation time) of a header box (HEADER_TYPES) whose content runs from `start` to `end`;
    (None, None) for another box, the time None for a version other than 0 or 1 or a box too short to hold it."""
    if kind not in HEADER_TYPES:
        return None, None
    raw = _read_at(handle, start, min(12, end - start))
    if not raw:
        return None, None
    width = HEADER_WIDTH.get(raw[0])
    if width is None or len(raw) < 4 + width:
        return raw[0], None
    return raw[0], int.from_bytes(raw[4:4 + width], "big")


def _walked(handle, kind, start, end):
    """(the children of the container `kind` whose content runs from `start` to `end`, True when one does not fit, a
    meta's handler or None). A meta's children follow the 4 bytes of a full box's version and flags in an MP4, and its
    header at once in QuickTime's form: told by whether the bytes there begin a box a meta holds (_META_CHILDREN)."""
    if kind == "meta" and end - start >= 8 and _read_at(handle, start + 4, 4).decode("latin-1") not in _META_CHILDREN:
        start += 4
    children, broken = _children(handle, start, end, CONTAINERS[kind], kind in ITEM_LISTS)
    handler = None
    hdlr = [child for child in children if child.type == "hdlr"] if kind == "meta" else []
    if len(hdlr) == 1 and hdlr[0].end - hdlr[0].payload >= 12:
        handler = _box_type(_read_at(handle, hdlr[0].payload + 8, 4))
    return children, broken, handler


def listed(data, start=0):
    """(((type, content start, end), ...) of the boxes in `data` from `start`, True when one runs past the end): the
    boxes of bytes already read, as an ilst item's data boxes or a keys box's entries are (tagpup.files.clip_fields).
    Fewer than 8 bytes left, or a size of 0, ends the list, as in a walk (_children)."""
    found, at = [], start
    while len(data) - at >= 8:
        size, header = int.from_bytes(data[at:at + 4], "big"), 8
        if size == 0:
            break
        if size == 1 and len(data) - at >= 16:
            size, header = int.from_bytes(data[at + 8:at + 16], "big"), 16
        if size < header or at + size > len(data):
            return tuple(found), True
        found.append((data[at + 4:at + 8].decode("latin-1"), at + header, at + size))
        at += size
    return tuple(found), False


def _headers_in(boxes):
    for box in boxes:
        if box.type in HEADER_TYPES:
            yield box
        yield from _headers_in(box.children)


def _xmp_boxes(boxes, path):
    for box in boxes:
        here = path + (box.type,)
        if box.is_xmp:
            yield here, box
        yield from _xmp_boxes(box.children, here)


def _siblings_of(boxes, wanted):
    if wanted in boxes:
        return list(boxes)
    for box in boxes:
        found = _siblings_of(box.children, wanted)
        if found is not None:
            return found
    return None


# --- JPEG ---------------------------------------------------------------------------------------------------------


def _read_jpeg(handle, file_size):
    segments, offset = [], 2
    while offset < file_size:
        head = _read_at(handle, offset, 4)
        if len(head) < 2 or head[0] != 0xFF:
            return Jpeg(file_size, tuple(segments), None, Tail(offset, "garbage"))
        marker = head[1]
        if marker == 0xFF:          # fill byte before a marker
            offset += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:      # a marker with no length
            offset += 2
            continue
        if marker == 0xD9:          # the end of the image before any scan
            return Jpeg(file_size, tuple(segments), None, None)
        if len(head) < 4:
            return Jpeg(file_size, tuple(segments), None, Tail(offset, "truncated"))
        length = int.from_bytes(head[2:4], "big")
        if length < 2:
            return Jpeg(file_size, tuple(segments), None, Tail(offset, "garbage"))
        if offset + 2 + length > file_size:
            return Jpeg(file_size, tuple(segments), None, Tail(offset, "truncated", claimed=2 + length))
        if marker == 0xDA:
            segments.append(Segment(marker, offset, 2 + length, "sos"))
            return Jpeg(file_size, tuple(segments), offset, None)
        body = _read_at(handle, offset + 4, length - 2) if marker in (0xE1, 0xED) else b""
        if len(body) != (length - 2 if marker in (0xE1, 0xED) else 0):
            return Jpeg(file_size, tuple(segments), None, Tail(offset, "truncated", claimed=2 + length))
        segments.append(_segment(marker, offset, 2 + length, body))
        offset += 2 + length
    return Jpeg(file_size, tuple(segments), None, None)


def _segment(marker, offset, size, body):
    if marker == 0xE1 and body.startswith(XMP_HEAD):
        return Segment(marker, offset, size, "xmp", slack=_xmp_slack(body[len(XMP_HEAD):]))
    if marker == 0xE1 and body.startswith(XMP_EXTENSION_HEAD):
        return Segment(marker, offset, size, "xmp-extension")
    if marker == 0xE1 and body.startswith(EXIF_HEAD):
        return Segment(marker, offset, size, "exif", slack=_exif_slack(body[len(EXIF_HEAD):]))
    if marker == 0xED and body.startswith(IPTC_HEAD):
        start = offset + 4 + len(IPTC_HEAD)
        resources, stray = _resources(body[len(IPTC_HEAD):], start)
        slack = resources[-1].size if resources and resources[-1].id == PAD_RESOURCE else 0
        return Segment(marker, offset, size, "iptc", slack=slack, stray=stray, resources=resources)
    return Segment(marker, offset, size, "other")


def _xmp_slack(packet):
    """The whitespace between </x:xmpmeta> and <?xpacket end=, less XMP_PADDING_LEAST; 0 when the packet
    has no such ending or something other than whitespace sits there."""
    end = packet.rfind(_PACKET_END)
    meta = packet.rfind(_XMPMETA_END, 0, end) if end >= 0 else -1
    if meta < 0:
        return 0
    between = packet[meta + len(_XMPMETA_END):end]
    if between.strip(b" \t\r\n"):
        return 0
    return max(len(between) - XMP_PADDING_LEAST, 0)


def _exif_slack(tiff):
    """The zero bytes after the last byte EXIF's IFDs point at (`exif_tiff`); 0 when the structure cannot be followed."""
    found = exif_tiff(tiff)
    return found.slack if found else 0


# --- PNG and TIFF -------------------------------------------------------------------------------------------------

#: The chunks of a PNG whose bytes are read, each checked by its CRC: its text chunks (XMP's and IPTC's among them) and
#: its eXIf (its EXIF). Every other chunk is passed by its length, unread: IDAT's picture, an ICC profile, a C2PA box.
PNG_READ = frozenset({"tEXt", "zTXt", "iTXt", "eXIf"})
#: The keywords of the PNG text chunks a field is read from: an XMP packet (26 of the 26 PNGs hold one, in an iTXt), and
#: IPTC as ImageMagick's profile (24: Photoshop's resources in hex, in a zTXt). Another profile (EXIF, XMP or Photoshop's
#: as one: 0 of the 26) is refused, never read as holding nothing (Png.blocks).
PNG_XMP, PNG_IPTC, PNG_PROFILE = "XML:com.adobe.xmp", "Raw profile type iptc", "Raw profile type "
#: The IFD0 tags ExifTool reads a TIFF's IPTC from: IPTC-NAA, its datasets alone (0 of the 17 TIFFs hold one; ExifTool's
#: write of a keyword, a caption or a title lays one, type LONG, NULs to a whole word), and Photoshop's resources (0 of
#: the 17; Photoshop's and Lightroom's TIFFs hold them, and ExifTool's write of IPTCDigest lays them): TiffFile.blocks.
TIFF_IPTC, TIFF_PHOTOSHOP = 0x83BB, 0x8649
#: The most bytes of a TIFF any one read takes (an IFD's table, a value): a value longer is not followed (the read
#: refused, TIFF_UNFOLLOWED).
TIFF_HEAD_MOST = 1 << 24
#: What a PNG's or a TIFF's read is refused with (Png.blocks, TiffFile.blocks): 0 of the 43 files is any of them.
PNG_CUT = "It is a PNG whose chunks stop before their end (IEND), a copy cut short; nothing was read from it."
PNG_CRC = "Its PNG %s chunk does not match its CRC, so its bytes are not those written; nothing was read from it."
PNG_NOT_INFLATED = "Its PNG %s chunk %r cannot be decompressed; nothing was read from it."
PNG_PROFILE_UNREAD = "It holds a PNG %r chunk of a form TagPup does not read; nothing was read from it."
TWO_OF = "It holds its %s twice; nothing was read from it."
#: What a TIFF holding IPTC in both IPTC-NAA (TIFF_IPTC) and Photoshop's resources (TIFF_PHOTOSHOP) is refused with when
#: the two hold other datasets: ExifTool's write keeps them alike, so two that differ were written by another program,
#: and which one is the photo's is no rule TagPup reads (0 of the 17 TIFFs holds IPTC, counted 2026-12-06).
TIFF_IPTC_DIFFERING = ("Its TIFF holds IPTC twice, in IPTC-NAA and in Photoshop's resources, and the two differ; "
                       "nothing was read from it.")
TIFF_UNFOLLOWED = ("Its TIFF's tags cannot be followed: an IFD or a value lies past its end or is over %d MB, its "
                   "pages loop, or an entry is of no TIFF type; nothing was read from it." % (TIFF_HEAD_MOST >> 20))


@dataclass(frozen=True)
class Chunk:
    """One PNG chunk: its type, the offset of its length field, its data's length; for a chunk of PNG_READ its `data`
    and whether its CRC is that of its type and data (`whole`)."""
    kind: str
    offset: int
    length: int
    data: bytes = None
    whole: bool = True


@dataclass(frozen=True)
class Png:
    """A PNG's chunks to IEND, in order; `tail` where the walk stopped short of it (a chunk claiming more bytes than the
    file holds). Bytes after IEND are not read: no reader reads a field there (0 of the 26 PNGs hold any)."""
    size: int
    chunks: tuple
    tail: object = None

    @property
    def picture(self):
        """((the offset of its first IDAT chunk, the file's end),) of the picture a rewrite copies and the picture check
        compares, as a JPEG's runs from its first scan to its end (Jpeg.picture): every byte the rewrite copies whole --
        the IDAT run, the chunks after it, IEND, any byte after IEND -- is in it, so the check and the daily review see
        any of them changed (26 of the 26 live PNGs hold one IDAT run and IEND after it, nothing else); None for a PNG
        holding no IDAT. The bytes before it are the ones a write edits (segment_edits.new_png)."""
        first = next((chunk for chunk in self.chunks if chunk.kind == "IDAT"), None)
        return None if first is None else ((first.offset, self.size),)

    def blocks(self):
        """{"exif": its EXIF as an EXIF segment's body, "iptc": its IPTC as an APP13 body, "xmp": its packet} of what
        it holds, or a Refusal: a PNG cut short, a chunk read whose CRC fails or that cannot be decompressed, a block
        held twice, a profile other than IPTC's or not of Photoshop's resources."""
        found = self.held()
        return found if isinstance(found, Refusal) else {kind: body for kind, (body, _chunk) in found.items()}

    def held(self):
        """{kind: (its body, as `blocks` answers it; the Chunk holding it)}, or `blocks`' Refusal: the one walk of a
        PNG's field chunks, a read's (blocks) and a write's (segment_edits.new_png, which replaces each chunk where it
        stands)."""
        if self.tail is not None:
            return Refusal(PNG_CUT)
        found = {}
        for chunk in self.chunks:
            if chunk.data is None:
                continue
            if not chunk.whole:
                return Refusal(PNG_CRC % chunk.kind)
            if chunk.kind == "eXIf":
                kind, body = "exif", EXIF_HEAD + chunk.data
            else:
                text = _png_text(chunk)
                if isinstance(text, Refusal):
                    return text
                keyword, body = text
                kind = "xmp" if keyword == PNG_XMP else "iptc" if keyword == PNG_IPTC else None
                if kind == "iptc":
                    body = _photoshop_profile(body)
                if (kind == "iptc" and body is None) or (kind is None and keyword.startswith(PNG_PROFILE)):
                    return Refusal(PNG_PROFILE_UNREAD % keyword)
                if kind is None:
                    continue
            if kind in found:
                return Refusal(TWO_OF % kind.upper())
            found[kind] = (body, chunk)
        return found


@dataclass(frozen=True)
class TiffFile:
    """A TIFF's first page, read by `_read_tiff`: `exif`, the TIFF bytes of its IFD0 and its Exif, GPS and
    Interoperability IFDs holding the entries of the tags a read takes (read's `kept`) and the pointers between them,
    each value read where it lies and laid again after the IFDs (no other byte of the file read); `iptc`, the datasets of
    its IPTC-NAA (TIFF_IPTC), `photoshop`, its Photoshop resources (TIFF_PHOTOSHOP), None for none; `size`, the file's;
    `refused`, the sentence of one whose read is refused (TIFF_UNFOLLOWED). `walked`, the Tiff of those IFDs where they
    lie in the file, every entry kept, which a write repoints (segment_edits.new_tiff); `picture`, the spans of its
    strips or tiles, page by page, each page's in their order then each of its SubIFDs' (_tiff_picture: 4 of the 17
    TIFFs hold SubIFDs, each with strips of its own), None for one whose picture is not found; `others`, ((start, end,
    owner), ...) of every other byte its IFDs point at beside `walked`'s own spans: each later page's table and values
    and its Exif, GPS and Interoperability IFDs', each SubIFD's, the owner (the offset of the IFD walked from, walk's
    owner): the one list of what a write of IFD0's fields must not zero nor write over, but a later page's own packet,
    which it gives the write's XMP changes (segment_edits._tiff_laid, by its owner). `pages`, ((the Ifd, its XMP
    packet's bytes or None), ...) of each page after the first, in
    their order (0 of the 17 TIFFs holds one; user action: a multi-page scan added): ExifTool's read answers an XMP
    property from the last packet holding it and its write edits every page's packet, so a write gives each the
    write's XMP changes (segment_edits.new_tiff); a page that cannot be followed refuses the file (TIFF_UNFOLLOWED)."""
    size: int
    exif: bytes = b""
    iptc: bytes = None
    photoshop: bytes = None
    refused: str = None
    walked: object = field(default=None, compare=False)
    picture: tuple = None
    others: tuple = ()
    pages: tuple = field(default=(), compare=False)

    def blocks(self):
        """{"exif": its tags as an EXIF segment's body, whose IFD0's packet (tag 700, exif_block.PACKET) is its XMP;
        "iptc": an APP13 body, its IPTC-NAA's datasets in one 0x0404 resource or its Photoshop resources}, or a Refusal:
        its own, or IPTC held in both that differ (TIFF_IPTC_DIFFERING). ExifTool keeps the two copies in step and
        answers one IPTC:Keywords: two holding the same datasets are read as Photoshop's resources, and a write edits
        both alike (segment_edits.new_tiff; #3807's rule, P1 cut 2b). Photoshop's resources holding no IPTC (ExifTool's
        write of IPTCDigest beside an IPTC-NAA) are no second copy."""
        if self.refused:
            return Refusal(self.refused)
        found = {"exif": EXIF_HEAD + self.exif}
        body = None if self.iptc is None else IPTC_HEAD + resource(IPTC_RESOURCE, self.iptc)
        if self.photoshop is not None:
            held = self.photoshop_iptc
            if body is not None and held is not None and _datasets(held) != _datasets(self.iptc):
                return Refusal(TIFF_IPTC_DIFFERING)
            if body is None or held is not None:
                body = IPTC_HEAD + self.photoshop
        found.update({"iptc": body} if body is not None else {})
        return found

    @property
    def photoshop_iptc(self):
        """The data of the IPTC resource (0x0404) its Photoshop resources hold, None for none."""
        if self.photoshop is None:
            return None
        body = IPTC_HEAD + self.photoshop
        held = next((each for each in photoshop_resources(body)[0] if each.iptc), None)
        return None if held is None else body[held.data:held.data + held.length]


def _datasets(block):
    """The bytes of the IPTC datasets of `block` (an IPTC-NAA's, or an 0x0404 resource's data), the NULs a TIFF's LONG
    type pads it with not counted."""
    return block[:iptc_records(block)[1]]


def _read_png(handle, file_size):
    chunks, at = [], len(SIGNATURES["png"])
    while True:
        head = _read_at(handle, at, 8)
        length = int.from_bytes(head[:4], "big")
        if len(head) < 8 or at + 12 + length > file_size:
            return Png(file_size, tuple(chunks), Tail(at, "truncated", claimed=12 + length))
        kind, data, whole = head[4:].decode("latin-1"), None, True
        if kind in PNG_READ:
            body = _read_at(handle, at + 8, length + 4)
            data, whole = body[:length], zlib.crc32(head[4:] + body[:length]) == int.from_bytes(body[length:], "big")
        chunks.append(Chunk(kind, at, length, data, whole))
        if kind == "IEND":
            return Png(file_size, tuple(chunks))
        at += 12 + length


def _png_text(chunk):
    """(the keyword, the text) of a PNG text chunk (tEXt, zTXt, or iTXt compressed or not), or a Refusal for one that
    cannot be decompressed."""
    keyword, _nul, rest = chunk.data.partition(b"\0")
    keyword = keyword.decode("latin-1")
    try:
        if chunk.kind == "tEXt":
            return keyword, rest
        if chunk.kind == "zTXt":
            return keyword, _inflated(rest[0], rest[1:])
        compressed, method = rest[0], rest[1]
        _language, _nul, rest = rest[2:].partition(b"\0")
        _translated, _nul, text = rest.partition(b"\0")
        return keyword, _inflated(method, text) if compressed else text
    except (IndexError, zlib.error):
        return Refusal(PNG_NOT_INFLATED % (chunk.kind, keyword))


def _inflated(method, data):
    if method != 0:
        raise zlib.error("compression method %d" % method)
    return zlib.decompress(data)


def _photoshop_profile(text):
    """The APP13 body (IPTC_HEAD and its resources) of ImageMagick's profile `text` ("", its type, its length, then
    its bytes in hex, a line at a time, as ExifTool's read takes one: its length not checked), or None for one whose bytes are no hex or
    are not Photoshop's resources (all 24 of the live ones are)."""
    lines = text.splitlines()
    try:
        data = bytes.fromhex(b"".join(lines[3:]).decode("ascii"))
    except ValueError:
        return None
    return IPTC_HEAD + data if len(lines) > 3 and not lines[0] and data.startswith(b"8BIM") else None


class _Unfollowed(Exception):
    """A read of a TIFF's bytes that is over TIFF_HEAD_MOST, or that the file no longer holds (another program's save
    cut it since its size was taken): _read_tiff refuses the file (TIFF_UNFOLLOWED)."""


class _Seeked:
    """The TIFF open in `handle`, `size` bytes, as `walk` and `value_bytes` read one: each slice read where it lies, so a
    walk reads its IFDs' tables and nothing else; a slice over TIFF_HEAD_MOST, or that the file holds no longer, raises
    _Unfollowed."""

    def __init__(self, handle, size):
        self.handle, self.size = handle, size

    def __len__(self):
        return self.size

    def __getitem__(self, span):
        count = span.stop - span.start
        got = _read_at(self.handle, span.start, count) if count <= TIFF_HEAD_MOST else b""
        if len(got) != count:
            raise _Unfollowed()
        return got


def _read_tiff(handle, file_size, start, kept):
    """The TiffFile of the TIFF open in `handle`: its first page's IFDs walked where they lie (walk's `pages`), then the
    values of the tags of `kept` and of TIFF_IPTC and TIFF_PHOTOSHOP read where they lie, each a read of its own."""
    order, first = tiff_head(start)
    view = _Seeked(handle, file_size)
    try:
        tiff = walk(view, first, order, pages=True)
        if tiff is None or "ifd0" not in tiff.named:
            return TiffFile(file_size, refused=TIFF_UNFOLLOWED)
        ifd0 = {entry[0]: entry for entry in reversed(tiff.named["ifd0"].entries)}
        held = [value_bytes(view, ifd0[tag]) if tag in ifd0 else None for tag in (TIFF_IPTC, TIFF_PHOTOSHOP)]
        later = _later_pages(view, tiff)
        return TiffFile(file_size, _relaid(view, tiff, kept), *held, walked=tiff,
                        pages=tuple((page.named["ifd0"], packet) for page, packet in later),
                        **_tiff_picture(view, tiff, [page for page, _packet in later]))
    except _Unfollowed:
        return TiffFile(file_size, refused=TIFF_UNFOLLOWED)


def _later_pages(view, tiff):
    """[(its walk, a Tiff: its table as "ifd0", its Exif, GPS and Interoperability IFDs; its XMP packet's bytes or None),
    ...] of each page after the TIFF's first (TiffFile.pages), from IFD0's next IFD on, each walked once (walk's
    `pages`: its tables alone) and its packet read, no other value or strip read; raises _Unfollowed for one walk cannot
    follow (an IFD or a value past the file's end, an entry of no TIFF type), and for a chain of pages that reaches a
    page twice (a loop: 0 of the 17): a write would repoint IFD0 and leave the loop reaching its old table, whose packet
    it zeroed, which ExifTool then reads as "Invalid XMP"."""
    pages, seen, at = [], {tiff.named["ifd0"].offset}, tiff.named["ifd0"].next
    while at:
        if at in seen:
            raise _Unfollowed()
        seen.add(at)
        page = walk(view, at, tiff.order, pages=True)
        if page is None:
            raise _Unfollowed()
        table = page.named["ifd0"]
        pages.append((page, next((value_bytes(view, entry) for entry in table.entries if entry[0] == 700), None)))
        at = table.next
    return pages


#: The tags of an IFD's picture, (its offsets, their byte counts): strips', then tiles'.
_PICTURE_TAGS = ((0x0111, 0x0117), (0x0144, 0x0145))
#: The IFD0 tag pointing at a TIFF's SubIFDs (each a picture of its own: 4 of the 17 TIFFs, a 256-pixel one).
_SUBIFDS = 0x014A


def _tiff_picture(view, tiff, later):
    """{"picture": the spans of the TIFF's picture, page by page (IFD0's walk `tiff`, then each of `later`, the later
    pages' walks): a page's strips or tiles in their order, then each of its SubIFDs'; "others" (TiffFile.others): each
    later page's spans and each SubIFD's (its walk's: its tables and values), the owner (the offset of the IFD walked
    from, walk's owner)}, the picture None for one not found -- a page with no strip or tile offsets, their counts not as
    many, a strip past the file's end, a SubIFD walk cannot follow -- which a write refuses (in_place.NOT_REWRITTEN),
    its fields still read. Reads the offsets and counts where they lie, never a strip."""
    spans, others = [], []
    try:
        for page in [tiff] + list(later):
            table = page.named["ifd0"]
            found = _strips(view, table.entries, tiff.order)
            if found is None:
                return {"picture": None}
            spans += found
            others += [(start, end, (table.offset, owner)) for start, end, owner in page.spans] if page is not tiff else []
            sub = next((entry for entry in table.entries if entry[0] == _SUBIFDS), None)
            for at in (_numbers(view, sub, tiff.order) or ()) if sub else ():
                walked = walk(view, at, tiff.order, pages=True)
                more = None if walked is None else _strips(view, walked.named["ifd0"].entries, tiff.order)
                if more is None:
                    return {"picture": None}
                spans += more
                others += [(start, end, (at, owner)) for start, end, owner in walked.spans]
        return {"picture": tuple(spans), "others": tuple(others)}
    except _Unfollowed:
        return {"picture": None}


def _strips(view, entries, order):
    """[(start, end)] of the strips or tiles the IFD `entries` point at, in their order; None for none found."""
    found = {entry[0]: entry for entry in entries}
    for offsets, counts in _PICTURE_TAGS:
        if offsets in found:
            starts, lengths = _numbers(view, found[offsets], order), _numbers(view, found.get(counts), order)
            if not starts or lengths is None or len(starts) != len(lengths):
                return None
            spans = [(start, start + length) for start, length in zip(starts, lengths)]
            return None if any(end > len(view) for _start, end in spans) else spans
    return None


def _numbers(view, entry, order):
    """The SHORT or LONG (or IFD) numbers of `entry`'s value, None for an entry of another type or none."""
    if entry is None or entry[1] not in (3, 4, 13):
        return None
    return struct.unpack(order + ("H" if entry[1] == 3 else "I") * entry[2], value_bytes(view, entry))


def _relaid(view, tiff, kept):
    """The TIFF bytes of `tiff`'s IFD0, Exif, GPS and Interoperability IFDs, each holding its entries of the tags of
    `kept` and its pointers at the others (SUB_IFDS), laid one after another from offset 8, then the value of each entry
    of more than four bytes read from `view` where it lies: every offset is one in these bytes, the next IFD of each 0."""
    order, places, at = tiff.order, {}, 8
    laid = [name for name in ("ifd0", "exif", "gps", "interop") if name in tiff.named]

    def pointer(entry):
        target = SUB_IFDS.get(entry[0], (None, None))[0]
        return target if target in laid and tiff.named[target].offset == entry[4] else None
    tables = {name: [entry for entry in tiff.named[name].entries if entry[0] in kept or pointer(entry)]
              for name in laid}
    for name in laid:
        places[name], at = at, at + 2 + 12 * len(tables[name]) + 4
    out, values = bytearray((b"II*\0" if order == "<" else b"MM\0*") + struct.pack(order + "I", 8)), bytearray()
    for name in laid:
        out += struct.pack(order + "H", len(tables[name]))
        for entry in tables[name]:
            tag, kind, count, raw, _offset = entry
            if pointer(entry):
                raw = struct.pack(order + "I", places[pointer(entry)])
            elif TIFF_TYPE_SIZES[kind] * count > 4:
                raw = struct.pack(order + "I", at + len(values))
                values += value_bytes(view, entry)
            out += struct.pack(order + "HHI", tag, kind, count) + raw
        out += bytes(4)
    return bytes(out + values)


@dataclass(frozen=True)
class Ifd:
    """One IFD of an EXIF block: its offset in the TIFF block, its entries as `ifd` gives them, the next IFD's offset."""
    offset: int
    entries: tuple
    next: int

    @property
    def end(self):
        return self.offset + 2 + 12 * len(self.entries) + 4


@dataclass(frozen=True)
class Tiff:
    """An EXIF block's TIFF structure (the bytes after "Exif\\0\\0"), walked. `order` is struct's "<" or ">"; `ifds` every
    IFD reached (IFD0, IFD1 and its thumbnail, Exif, GPS, Interoperability, and any next IFD of theirs); `named` those
    reached by their usual pointer, by "ifd0", "ifd1", "exif", "gps", "interop"; `spans` ((start, end, owner), ...) every
    byte range an IFD points at, its owner ("ifd", offset) for an IFD's own table, (IFD offset, tag) for a value of more
    than four bytes, ("thumbnail", IFD offset) for IFD1's JPEG; `used` the end of the last. `slack` the zero bytes after
    it (0 when anything else lies there, or the walk marked an entry). `unfollowed`: an entry points at bytes the walk
    does not follow (strips, tiles, SubIFDs, an entry of type IFD). `marks`: ((IFD offset, 0x0201), ...) of each IFD whose
    thumbnail lies outside the block: the walk went on past it, as ExifTool's read does, so only a read takes a marked
    block (exif_block.held); an edit refuses it, and its slack is 0."""
    order: str
    size: int
    ifds: tuple
    named: dict
    spans: tuple
    used: int
    slack: int
    unfollowed: bool
    marks: tuple = ()


def tiff_head(tiff):
    """(struct's byte order, "<" or ">"; the offset of IFD0) of an EXIF block's TIFF bytes, or None when they start with
    no TIFF header. The one reading of that header."""
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return None
    order = "<" if tiff[:2] == b"II" else ">"
    if struct.unpack(order + "H", tiff[2:4])[0] != 42:
        return None
    return order, struct.unpack(order + "I", tiff[4:8])[0]


def exif_tiff(tiff):
    """The `Tiff` of an EXIF block's TIFF bytes, or None when it has no TIFF header or walk cannot follow it. A thumbnail
    that does not fit in the block is marked in it (`Tiff.marks`)."""
    head = tiff_head(tiff)
    return None if head is None else walk(tiff, head[1], head[0])


def walk(tiff, first, order, pages=False):
    """The `Tiff` of the IFDs of `tiff` from the IFD at offset `first`, in struct's byte `order` ("<" or ">"), every
    offset counted from the start of `tiff`; None for a block it cannot follow, which a read refuses whole (DECISIONS
    2026-11-29): an entry of no TIFF type, an IFD whose table or next-IFD offset, or a value that, does not fit in
    `tiff` (0 of the libraries' JPEGs, the J2 census, 2026-11-30). A thumbnail that does not fit is marked
    (`Tiff.marks`) and the walk goes on past it, as ExifTool's read does: 7 / 0 / 0 / 0 JPEGs hold one. An IFD reached
    twice (a loop) is walked once. The one walk of IFDs: an EXIF block's from its TIFF header (exif_tiff), a bare
    IFD's, which has none, from where its container says, and a TIFF file's (`pages`, _read_tiff). A TIFF's IFD after
    IFD0 is its next page, not a thumbnail as an EXIF block's IFD1 is: its fields are its first page's, so with `pages`
    IFD0's next is not followed, and no byte after the last IFD is read for the slack (0). An offset of 0 is no IFD: a
    pointer's, and a TIFF header's; a bare IFD, which has no header, may start at 0 (a clip's MVTG, whose offsets count
    from its IFD's start: tagpup.files.clip_fields)."""
    ifds, named, spans, unfollowed, marks = [], {}, [], False, []
    queue, seen = [(first, "ifd0")], set()
    while queue:
        at, name = queue.pop()
        if at in seen or (at == 0 and (seen or tiff_head(tiff[0:8]) is not None)):
            continue
        seen.add(at)
        found = ifd(tiff, at, order)
        if found is None or found[1] is None:
            return None
        here = Ifd(at, tuple(found[0]), found[1])
        ifds.append(here)
        if name:
            named.setdefault(name, here)
        spans.append((at, here.end, ("ifd", at)))
        thumbnail = {}
        for tag, kind, n, _raw, value in here.entries:
            if kind not in TIFF_TYPE_SIZES:
                return None
            unfollowed = unfollowed or kind == 13 or tag in _UNFOLLOWED
            length = TIFF_TYPE_SIZES[kind] * n
            if length > 4:
                if value + length > len(tiff):
                    return None
                spans.append((value, value + length, (at, tag)))
            if tag in SUB_IFDS:
                child, parent = SUB_IFDS[tag]
                queue.append((value, child if name == parent else None))
            elif tag in (0x0201, 0x0202):
                thumbnail[tag] = value
        if len(thumbnail) == 2:
            end = thumbnail[0x0201] + thumbnail[0x0202]
            if end > len(tiff):
                marks.append((at, 0x0201))
            else:
                spans.append((thumbnail[0x0201], end, ("thumbnail", at)))
        if not (pages and name == "ifd0"):
            queue.append((here.next, "ifd1" if name == "ifd0" else None))
    used = max([8] + [end for _start, end, _owner in spans])
    rest = b"" if pages else tiff[used:]
    return Tiff(order, len(tiff), tuple(ifds), named, tuple(spans), used,
                0 if marks or rest.strip(b"\0") else len(rest), unfollowed, tuple(marks))


def value_bytes(tiff, entry):
    """The bytes of the value of an IFD `entry` (as `ifd` gives it) of `tiff`: in the entry, or where it points."""
    _tag, kind, n, raw, at = entry
    length = TIFF_TYPE_SIZES[kind] * n
    return raw[:length] if length <= 4 else tiff[at:at + length]


def make_word(tiff, entry):
    """The first word of EXIF Make, upper case, of its IFD0 `entry` (None for none): "" when it is no text."""
    if entry is None or entry[1] != 2:
        return ""
    words = value_bytes(tiff, entry).split(b"\0")[0].decode("latin-1").strip().upper().split()
    return words[0] if words else ""


def _note_ifd(note, at, order):
    """(the (size, offset) of each entry of the IFD at `at` of a MakerNote whose value is outside its entry, how many
    entries were skipped as of no TIFF type or a count no note holds), or None when the bytes there are no plausible IFD."""
    found = ifd(note, at, order)
    if found is None or not 1 <= len(found[0]) <= 512:
        return None
    pointers, bad = [], 0
    for _tag, kind, n, _raw, value in found[0]:
        if kind not in TIFF_TYPE_SIZES or n > 1 << 24:
            bad += 1
        elif TIFF_TYPE_SIZES[kind] * n > 4:
            pointers.append((TIFF_TYPE_SIZES[kind] * n, value))
    return None if 2 * bad >= len(found[0]) else (pointers, bad)


def canon_footer(note, start, order):
    """How far a Canon MakerNote at `start` was moved from where its footer says it was written, or None when its last
    8 bytes are no footer in the note's byte `order`."""
    if note[-8:-4] != (b"II*\0" if order == "<" else b"MM\0*"):
        return None
    return start - struct.unpack(order + "I", note[-4:])[0]


def maker_note(tiff, start, length, order, canon=False):
    """(how a MakerNote at `start` of `tiff`, `length` bytes, points at its values; how many of its entries were skipped;
    the shift its Canon footer records, None without one). `canon`: the EXIF's Make is Canon's.

    Told by its bytes, not its maker. Its first IFD is found after a vendor header of a length in NOTE_HEADERS, and each
    entry whose value is larger than four bytes points somewhere: "tiff-relative" when every pointer lands inside the
    note counted from the TIFF header (the note breaks if it is moved; Canon, Sony, Panasonic), "note-relative" when
    every pointer lands inside it counted from its own start (Apple, Fujifilm, Olympus' newer form), "own header" for a
    note carrying a TIFF header of its own (Nikon's type 3), "either" when both fit, "no pointers" when every value fits
    in its entry. An entry of no TIFF type, or of a count no note holds, is skipped and counted (Sony notes rewritten in
    the other byte order carry four; ExifTool reads past them too), and the note is told by its good entries; a note
    with no more good entries than bad is no IFD. A note moved by a program that did not fix its pointers is told only by
    what records its old place, a Canon note's footer (its byte order and its old offset from the TIFF header, the last
    8 bytes, as Canon cameras write it and ExifTool reads it): "moved, the Canon footer says by how much" (or "... wrong"
    when that shift does not land every pointer inside it). A note with no footer whose pointers fit inside it only once
    shifted by one amount is "moved, shift unknown". The Exif IFD's OffsetSchema (0xEA1D) is not trusted for the shift
    (it differed from the footer's in 1,224 of 1,239 photo_index notes). "outside" when no shift fits, "not an IFD" when
    no header length gives one, "cut short" when the note does not fit in the block."""
    note = tiff[start:start + length]
    if len(note) < length or length < 8:
        return "cut short", 0, None
    if note[10:12] in (b"II", b"MM") and note[12:14] in (b"*\0", b"\0*"):
        return "own header", 0, None
    for skip in NOTE_HEADERS:
        for each in (order, "<" if order == ">" else ">"):
            found = _note_ifd(note, skip, each)
            if found is None:
                continue
            pointers, bad = found
            footer = canon_footer(note, start, each) if canon else None
            if not pointers:
                return "no pointers", bad, footer
            if footer:
                return ("moved, the Canon footer says by how much" if all(
                    start <= at + footer and at + footer + size <= start + length for size, at in pointers)
                    else "moved, the Canon footer wrong"), bad, footer
            tiff_relative = all(start <= at and at + size <= start + length for size, at in pointers)
            note_relative = all(at + size <= length for size, at in pointers)
            if tiff_relative or note_relative:
                return ("either" if tiff_relative and note_relative else "tiff-relative" if tiff_relative
                        else "note-relative"), bad, footer
            if max(at + size for size, at in pointers) - min(at for _size, at in pointers) > length:
                return "outside", bad, footer
            return "moved, shift unknown", bad, footer
    return "not an IFD", 0, None


def ifd(tiff, at, order):
    """(the entries of the TIFF IFD at offset `at` of `tiff`, each (tag, type, count, its four value bytes, those read as
    an offset); the offset of the next IFD, None when the bytes stop before it), or None when its entries do not fit in
    `tiff`. `order` is struct's "<" or ">". The one reading of an IFD's layout; what a type means is the caller's."""
    if at + 2 > len(tiff):
        return None
    count = struct.unpack(order + "H", tiff[at:at + 2])[0]
    end = at + 2 + 12 * count
    if end > len(tiff):
        return None
    entries = []
    for entry in range(at + 2, end, 12):
        tag, kind, n = struct.unpack(order + "HHI", tiff[entry:entry + 8])
        raw = tiff[entry + 8:entry + 12]
        entries.append((tag, kind, n, raw, struct.unpack(order + "I", raw)[0]))
    next_ifd = struct.unpack(order + "I", tiff[end:end + 4])[0] if end + 4 <= len(tiff) else None
    return entries, next_ifd


def photoshop_resources(body):
    """(the resources of an APP13 segment's `body` -- what follows its marker and length -- each at its offset in
    `body`; how many bytes after the last whole one are no resource), or None for a body that is not Photoshop 3.0's:
    the layout's walk (_resources), of a body alone (an edit's, before and after)."""
    if not body.startswith(IPTC_HEAD):
        return None
    return _resources(body[len(IPTC_HEAD):], len(IPTC_HEAD))


def walked_resources(segment):
    """photoshop_resources' answer of the APP13 `segment` of a layout (kind "iptc"), from the layout's walk of it, not
    walked again: its resources at their offsets in its body."""
    base = segment.offset + 4
    resources = tuple(replace(each, offset=each.offset - base, data=each.data - base) for each in segment.resources)
    return resources, segment.stray


def joined_resources(layout, data):
    """photoshop_resources of the APP13 segments of the JPEG `layout` (`data` its bytes, to its last segment's end at
    least), their bodies joined after each one's head, as ExifTool's read joins them: Photoshop splits its resources
    over segments, a resource cut where a segment ends (0 / 2 / 0 / 3 JPEGs hold two APP13, each a thumbnail split
    across them, counted 2026-11-30). Offsets are in the joined body; None when a segment is not Photoshop 3.0's."""
    parts = []
    for segment in layout.of_kind("iptc"):
        body = data[segment.offset + 4:segment.end]
        if not body.startswith(IPTC_HEAD):
            return None
        parts.append(body[len(IPTC_HEAD):])
    return photoshop_resources(IPTC_HEAD + b"".join(parts))


def resource(resource_id, data, name=b"\0\0"):
    """The bytes of an 8BIM resource: `name` its Pascal string as held (even in length; empty by default), `data` padded
    to an even length."""
    return (b"8BIM" + resource_id.to_bytes(2, "big") + name + len(data).to_bytes(4, "big") + data
            + bytes(len(data) & 1))


def pad_resource(size):
    """The dummy resource (PAD_RESOURCE) of `size` bytes, its data zeros: `size` is even and LEAST_RESOURCE or more."""
    return resource(PAD_RESOURCE, bytes(size - LEAST_RESOURCE))


@dataclass(frozen=True)
class IptcRecord:
    """One IPTC-IIM dataset of an 0x0404 resource's data: its record and dataset numbers, where its tag starts and where
    its value starts and ends. `extended` is a value whose length is held in an extended (long) length field."""
    record: int
    dataset: int
    offset: int
    start: int
    end: int
    extended: bool = False


def iptc_records(block):
    """(the IPTC-IIM datasets of `block`, an 0x0404 resource's data, in order; the offset where their walk stopped: the
    block's length, or the first byte that does not begin a whole dataset)."""
    found, at = [], 0
    while at + 5 <= len(block) and block[at] == 0x1C:
        start, length = at + 5, int.from_bytes(block[at + 3:at + 5], "big")
        extended = bool(length & 0x8000)
        if extended:
            width = length & 0x7FFF
            start, length = start + width, int.from_bytes(block[at + 5:at + 5 + width], "big")
        if start + length > len(block):
            break
        found.append(IptcRecord(block[at + 1], block[at + 2], at, start, start + length, extended))
        at = start + length
    return found, at


def _resources(data, start):
    """(the resources of a Photoshop segment's `data`, which starts at file offset `start`, 8BIM's and those of the other
    signatures ExifTool's read walks past (_OTHER_SIGNATURES); how many bytes after the last whole one are not a
    resource). The one walk of an APP13 segment."""
    found, at = [], 0
    while len(data) - at >= 12 and (data[at:at + 4] == b"8BIM" or data[at:at + 4] in _OTHER_SIGNATURES):
        resource_id = int.from_bytes(data[at + 4:at + 6], "big")
        name = 1 + data[at + 6]
        name += name & 1
        size_at = at + 6 + name
        if size_at + 4 > len(data):
            break
        length = int.from_bytes(data[size_at:size_at + 4], "big")
        whole = 6 + name + 4 + length + (length & 1)
        if at + whole > len(data):
            break
        found.append(Resource(resource_id, start + at, whole, start + size_at + 4, length, data[at:at + 4]))
        at += whole
    return tuple(found), len(data) - at
