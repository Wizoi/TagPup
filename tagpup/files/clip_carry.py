"""What a converted clip carries of its original's boxes: the camera, lens and location its camera wrote, which ffmpeg
does not keep (docs/plans/conversion-keeps-camera-metadata.md, CK1; finding #5708: a Pixel's Android keys and its udta
(c)xyz, an iPad's Apple keys and udta (c)mak/(c)mod, a Canon's CNTH were lost by every Convert and Make smaller).

    carried = clip_carry.carried(original, original_moov, copy, copy_moov)
    carried.moov       # the copy's new moov, written at carried.start
    carried.media      # (start, end): the copy's bytes after its ftyp, moved carried.shift bytes on

It opens no file. `original` and `copy` are the containers.Video of the original and of ffmpeg's copy as ffmpeg
left it (ftyp, its media, the moov last: tagpup.files.clip_convert writes no +faststart when it carries), each with the
bytes of its moov, each read by `held` from a handle its caller opened and bounds on a share (the original's in
tagpup.files.in_place.packet_held, the temp's in clip_convert). clip_convert writes the new moov at the front and moves
the media after it.

What is carried, no byte of it changed (the plan's table):
  moov/meta of an `mdta` handler (Apple's and Android's keys: 1,627 of the 3,334 live clips) and every moov `uuid` but
          the XMP's (Canon's CNTH: 40), among the copy's moov children in the original's order beside udta: before the
          copy's udta when the original had it before its udta, else after (clip_fields answers the last copy of a tag in
          file order: a clip holding its location in udta's (c)xyz and in its keys reads back as its original does);
  moov/udta's children but an item list's meta (of containers.ITEM_HANDLER, as Video.item_lists reads one: ffmpeg's
          holds the title; every one of the 3,024 live udta metas, counted 2026-12-23), a title item (containers.TITLE_ITEM:
          a second would make Video.title_item None), an XMP box, the Xtra (its Windows Tags are carried as tags by
          tagpup.services.convert) and free boxes: appended to the copy's udta, made when it has none;
  the meta of the original's first video track (its keys: 8 live), appended to the copy's first video track.
Not built, each counted read-only on the seven libraries 2026-12-23: a refusal of an original whose boxes do not walk
whole (clip_patch.understood false, or a carried meta whose children do not fit: 0 of 3,334), and a keys title
(com.apple.quicktime.title, which TagPup does not read: 0).

The chunk tables (stco, co64) of every track of the copy, found through containers.boxes_in (trak/mdia/minf/stbl), move
by the shift: the bytes the new moov takes before the media. An stco whose moved entry passes 4 GiB is made a co64 (3
live clips are over 4 GB), which grows the moov and so the shift: the shift is taken again until it holds. Only they
move: ffmpeg's plain MP4 writes no sidx, saio or trun, and no carried box holds a file offset (the plan).
"""
import io
import struct
from dataclasses import dataclass

from tagpup.files import containers

#: The containers walked to a track's chunk tables, in order, and the tables.
_TO_TABLES = ("mdia", "minf", "stbl")
_TABLES = frozenset({"stco", "co64"})
#: The largest offset an stco entry holds.
_STCO_MOST = 0xFFFFFFFF
#: The udta children left out but its item list's meta: the copy has its own title, its tags are carried as tags.
_UDTA_LEFT = containers.FREE_TYPES | {containers.TITLE_ITEM, containers.XTRA}


def held(handle):
    """(the layout of the clip open in `handle`, containers.Video, or None when it is no MOV/MP4/M4V the walk reads; its
    moov's bytes, None when it holds none), what `carried` takes of the original and of the copy: the boxes' headers and
    the moov read, no byte of its media. Raises the OSError of a read that failed on the way (a share gone part-way
    through the walk, #2540: "could not be read", never "no clip") or of a moov read short."""
    layout = containers.read(handle)
    if isinstance(layout, containers.Unreadable) and layout.error is not None:
        raise layout.error
    if not isinstance(layout, containers.Video):
        return None, None
    if layout.moov is None:
        return layout, None
    handle.seek(layout.moov.offset)
    moov = handle.read(layout.moov.size)
    if len(moov) != layout.moov.size:
        raise OSError("its moov could not be read whole")
    return layout, moov


@dataclass(frozen=True)
class Carried:
    """The copy's new moov (`moov`, written at `start`, the end of its ftyp), and `media`, (start, end) of the bytes of
    the copy between its ftyp and its old moov, moved `shift` bytes on: shift is len(moov)."""
    moov: bytes
    start: int
    media: tuple
    shift: int


def carried(original, original_moov, copy, copy_moov):
    """The Carried of the copy (containers.Video `copy`, its moov's bytes `copy_moov`) of the clip `original` (its moov's
    bytes `original_moov`): the module. Raises ValueError for a copy not laid out as ffmpeg lays one (ftyp first, one
    moov last) or whose tables do not walk."""
    if (not copy.boxes or copy.boxes[0].type != "ftyp" or copy.boxes[-1] is not copy.moov or copy.tail is not None
            or len(copy.of_type("moov")) != 1):
        raise ValueError("its copy is not laid out as ffmpeg lays one: an ftyp first and its moov last")
    source = _Moov(original.moov, original_moov)
    made = _Moov(copy.moov, copy_moov)
    moov_level = [box for box in original.moov.children
                  if (box.type == "meta" and box.handler == "mdta") or (box.type == "uuid" and box.uuid != containers.XMP_UUID)]
    udta_items = [child for udta in original.moov.children if udta.type == "udta" for child in udta.children
                  if not (child.is_xmp or child.type in _UDTA_LEFT
                          or (child.type == "meta" and child.handler == containers.ITEM_HANDLER))]
    video = source.video_track()
    track_metas = [box for box in video.children if box.type == "meta"] if video is not None else []
    udtas = [box.offset for box in original.moov.children if box.type == "udta"]
    before = [source.bytes_of(box) for box in moov_level if udtas and box.offset < udtas[0]]
    after = [source.bytes_of(box) for box in moov_level if not (udtas and box.offset < udtas[0])]
    plan = _Plan(made, b"".join(source.bytes_of(box) for box in udta_items), b"".join(before), b"".join(after),
                 b"".join(source.bytes_of(box) for box in track_metas))
    start, end = copy.boxes[0].end, copy.moov.offset
    shift = len(plan.moov(0))
    while True:
        moov = plan.moov(shift)
        if len(moov) == shift:
            return Carried(moov, start, (start, end), shift)
        shift = len(moov)


class _Moov:
    """A moov's bytes and its box's walk, the offsets of its boxes (the file's) read into its bytes."""

    def __init__(self, box, data):
        if len(data) != box.size:
            raise ValueError("its moov's bytes are not the moov its layout says")
        self.box, self.data, self.handle = box, data, io.BytesIO(data)

    def at(self, offset):
        return offset - self.box.offset

    def bytes_of(self, box):
        return self.data[self.at(box.offset):self.at(box.end)]

    def inside(self, box):
        """The boxes in `box` (containers.boxes_in, its offsets the file's); ValueError when one does not fit."""
        found, broken = containers.boxes_in(self.handle, self.at(box.payload), self.at(box.end))
        if broken:
            raise ValueError("its %s holds boxes that do not fit in it" % box.type)
        return [containers.Box(child.type, child.offset + self.box.offset, child.size, child.header, child.uuid)
                for child in found]

    def handler(self, track):
        """The handler type of `track`'s media ('vide', 'soun'), None for none read."""
        for media in (child for child in track.children if child.type == "mdia"):
            for hdlr in (child for child in self.inside(media) if child.type == "hdlr"):
                at = self.at(hdlr.payload) + 8
                return self.data[at:at + 4].decode("latin-1")
        return None

    def video_track(self):
        """The moov's first video track, None for none."""
        return next((box for box in self.box.children if box.type == "trak" and self.handler(box) == "vide"), None)


class _Plan:
    """The copy's moov laid again for a shift: its children in order, the carried boxes put in."""

    def __init__(self, made, udta_items, before, after, track_metas):
        self.made, self.udta_items, self.before, self.after, self.track_metas = made, udta_items, before, after, track_metas
        self.video = made.video_track()

    def moov(self, shift):
        children = list(self.made.box.children)
        out, udta_seen = [], False
        for child in children:
            if child.type == "trak":
                out.append(self._track(child, shift))
            elif child.type == "udta" and not udta_seen:
                udta_seen = True
                content = self.made.data[self.made.at(child.payload):self.made.at(child.end)]
                out.append(self.before + _box("udta", content + self.udta_items) + self.after)
            else:
                out.append(self.made.bytes_of(child))
        if not udta_seen:
            out.append(self.before + (_box("udta", self.udta_items) if self.udta_items else b"") + self.after)
        first = self.made.at(children[0].offset) if children else self.made.box.header
        last = self.made.at(children[-1].end) if children else self.made.box.header
        return _box("moov", self.made.data[self.made.box.header:first] + b"".join(out) + self.made.data[last:])

    def _track(self, track, shift):
        """`track`'s bytes, its chunk tables moved by `shift` and, for the video track, the carried meta put at its end."""
        extra = self.track_metas if self.video is not None and track.offset == self.video.offset else b""
        return self._laid(track, shift, 0, extra)

    def _laid(self, box, shift, depth, extra=b""):
        """`box` (a track at `depth` 0, then its mdia, minf, stbl) laid again, the chunk tables in it moved by `shift`,
        `extra` put after its last child."""
        made = self.made
        if box.type in _TABLES:
            return _moved(made.bytes_of(box), box, shift)
        inner = made.inside(box)
        wanted = _TABLES if depth == len(_TO_TABLES) else {_TO_TABLES[depth]}
        first = made.at(inner[0].offset) if inner else made.at(box.end)
        last = made.at(inner[-1].end) if inner else made.at(box.end)
        parts = [self._laid(child, shift, depth + 1) if child.type in wanted else made.bytes_of(child) for child in inner]
        content = made.data[made.at(box.payload):first] + b"".join(parts) + extra + made.data[last:made.at(box.end)]
        return _box(box.type, content, made.data[made.at(box.offset):made.at(box.payload)])


def _moved(raw, box, shift):
    """An stco's or co64's bytes `raw` (box `box`), each chunk's offset moved by `shift`: a co64 when an stco's would pass
    4 GiB."""
    at = box.header
    flags, count = raw[at:at + 4], struct.unpack(">I", raw[at + 4:at + 8])[0]
    width = 8 if box.type == "co64" else 4
    entries = struct.unpack(">%d%s" % (count, "Q" if width == 8 else "I"), raw[at + 8:at + 8 + width * count])
    moved = [entry + shift for entry in entries]
    if width == 4 and (not moved or max(moved) <= _STCO_MOST):
        return _box("stco", flags + struct.pack(">I%dI" % count, count, *moved))
    return _box("co64", flags + struct.pack(">I%dQ" % count, count, *moved))


def _box(kind, content, head=None):
    """A box of `kind` holding `content`, its size its own: a 64-bit size only past 4 GiB. `head`: the box's old header,
    whose form (a 64-bit size) is kept when it can hold the new size."""
    if head is not None and len(head) == 16 and head[:4] == b"\0\0\0\x01":
        return struct.pack(">I4sQ", 1, kind.encode("latin-1"), 16 + len(content)) + content
    if 8 + len(content) > _STCO_MOST:
        return struct.pack(">I4sQ", 1, kind.encode("latin-1"), 16 + len(content)) + content
    return struct.pack(">I4s", 8 + len(content), kind.encode("latin-1")) + content
