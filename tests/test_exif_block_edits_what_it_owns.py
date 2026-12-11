"""A JPEG's EXIF block as cameras and ExifTool lay it out, edited in the nine fields TagPup owns and in nothing else (F1).

TagPup's own writer (docs/PLAN_OWN_METADATA.md, M3) changes a caption, a keyword, a date or the orientation by
rewriting those tags' entries and values inside the block: every other byte -- the other tags, the MakerNote, IFD1 and
its thumbnail, GPS -- stays where it was, a longer value is paid for out of the slack after the last byte any IFD points
at, and a block it does not wholly understand is refused, never repaired. The editor is given one segment's body; a
file with two EXIF segments (73 of the libraries' JPEGs) is given the editor once for each (segment_edits). The values here are
fictional; the layouts are the ones the census counted (docs/domains/files.md, "The EXIF block editor").

How a laid-out block reads in either byte order, and that a write changes its targets only, gives the bytes back when
undone and changes nothing the second time, is F12's (tests/test_a_photos_fields_read_and_written.py, on the corpus's
`tagged`, `tagged_ii`, `camera`, `maker_note`, `no_taken` and `no_orientation`); this file keeps the decisions inside a
block: the slack and growth, the type-2 XP tags, where a new tag is laid (IFD0's table, or the Exif IFD's, moved whole
when data follows it: a turn of a photo holding no Orientation, a date of one whose Exif IFD holds no CreateDate),
Orientation's range, the MakerNote (beside one that may point outside itself, new bytes past the block's old end
alone: two captured scans, tests/fixtures/exif_opaque_maker_note.json), the refusals and the damage loops.
"""
import os
import struct
import sys
import unittest

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)

sys.path.insert(0, os.path.join(WORKSPACE_DIR, "tests"))
from corpus import EXIF_OPAQUE_NOTE, THUMB, block, captured_exif, layout_tiff, note_ifd, text, ucs2  # noqa: E402
from tagpup.files import containers  # noqa: E402
from tagpup.files import exif_block as eb  # noqa: E402

OWNED_TAGS = {tag for _where, tag, _kind in eb.FIELDS.values()}


def entry_at(body, tag):
    """The offset in `body` of the IFD entry of `tag`."""
    layout = containers.exif_tiff(body[6:])
    return next(6 + ifd.offset + 2 + 12 * n for ifd in layout.ifds for n, e in enumerate(ifd.entries) if e[0] == tag)


def patched(body, tag, field, value):
    """`body` with the `field` (2 type, 4 count, 8 value: its offset in the entry) of `tag`'s entry set to `value`."""
    order = "<" if body[6:8] == b"II" else ">"
    at = entry_at(body, tag) + field
    data = struct.pack(order + ("H" if field == 2 else "I"), value)
    return body[:at] + data + body[at + len(data):]


LITTLE, BIG = block("<"), block(">")


def unowned(body):
    """What the editor must keep of `body`: each IFD's entries but the owned tags', and every byte range an IFD points
    at but the owned IFDs' tables and owned values. Walked here, so that a broken editor cannot agree with itself."""
    layout = containers.exif_tiff(body[6:])
    edited = {layout.named[where].offset for where in ("ifd0", "exif") if where in layout.named}
    kept = {"head": body[6:14]}
    for ifd in layout.ifds:
        kept[("entries", ifd.offset)] = ([e for e in ifd.entries if ifd.offset not in edited or e[0] not in OWNED_TAGS],
                                         ifd.next)
    for start, end, owner in layout.spans:
        mine = (owner[0] == "ifd" and owner[1] in edited) or (owner[0] in edited and owner[1] in OWNED_TAGS)
        if not mine:
            kept[owner] = (start, body[6 + start:6 + end])
    return kept


def changed_only_where_owned(test, before, after):
    """Every byte that differs is inside an owned IFD's table or an owned value of `after`, or zero there."""
    old, new = before[6:], after[6:]
    layout = containers.exif_tiff(new)
    edited = {layout.named[where].offset for where in ("ifd0", "exif") if where in layout.named}
    ours = [(s, e) for s, e, o in layout.spans if (o[0] == "ifd" and o[1] in edited) or (
        o[0] in edited and o[1] in OWNED_TAGS)]
    old = old + bytes(max(0, len(new) - len(old)))
    for at in range(len(new)):
        if old[at] != new[at] and new[at]:
            test.assertTrue(any(s <= at < e for s, e in ours), "byte %d changed outside what TagPup owns" % at)


def pointer_at(layout, where):
    """The bytes (start, end) of the TIFF block that point at the `where` IFD: the TIFF header's offset of IFD0, IFD0's
    ExifOffset entry's value of the Exif IFD."""
    if where == "ifd0":
        return 4, 8
    ifd0 = layout.named["ifd0"]
    at = ifd0.offset + 2 + 12 * [entry[0] for entry in ifd0.entries].index(0x8769) + 8
    return at, at + 4


def moved_alone(test, before, after, where="ifd0"):
    """`after` holds the `where` IFD's table elsewhere than `before`, the one pointer at it changed (pointer_at): every
    other IFD, every value and the thumbnail byte-equal where they were, the IFD's entries but the owned ones and its
    next IFD as they were, its old table zeros, and every other byte changed the IFD's new table, an owned value of it,
    the pointer, or zero."""
    old, new = containers.exif_tiff(before[6:]), containers.exif_tiff(after[6:])
    was, now = old.named[where], new.named[where]
    test.assertNotEqual(was.offset, now.offset)
    test.assertEqual(before[6:10], after[6:10])
    start, end = pointer_at(new, where)
    test.assertEqual(now.offset, struct.unpack(new.order + "I", after[6 + start:6 + end])[0])
    test.assertEqual(([e for e in was.entries if e[0] not in OWNED_TAGS], was.next),
                     ([e for e in now.entries if e[0] not in OWNED_TAGS], now.next))
    test.assertEqual(bytes(was.end - was.offset), after[6 + was.offset:6 + was.end])
    masked = [bytearray(before[6:]), bytearray(after[6:])]
    for each in masked:
        each[start:end] = bytes(end - start)
    for first, last, owner in old.spans:
        if owner != ("ifd", was.offset) and not (owner[0] == was.offset and owner[1] in OWNED_TAGS):
            test.assertEqual(masked[0][first:last], masked[1][first:last], owner)

    def kept(spans, at):
        return sorted((s, e, (now.offset, o[1]) if o[0] == at else o) for s, e, o in spans
                      if o != ("ifd", at) and not (o[0] == at and o[1] in OWNED_TAGS))
    test.assertEqual(kept(old.spans, was.offset), kept(new.spans, now.offset))
    ours = [(start, end)] + [(s, e) for s, e, o in new.spans if o == ("ifd", now.offset) or (
        o[0] == now.offset and o[1] in OWNED_TAGS)]
    old_tiff = before[6:] + bytes(max(0, len(after) - len(before)))
    for at in range(len(after) - 6):
        if old_tiff[at] != after[6 + at] and after[6 + at]:
            test.assertTrue(any(s <= at < e for s, e in ours), "byte %d changed outside what TagPup owns" % at)


#: What a Date Taken saved writes into the Exif IFD (field_values: EXIF:DateTimeOriginal and EXIF:CreateDate).
DATE = {"DateTimeOriginal": "2021:05:02 08:15:00", "CreateDate": "2021:05:02 08:15:00"}


def exif_followed_by_data(order="<", slack=64, note=None):
    """A block whose Exif IFD holds DateTimeOriginal and no CreateDate, a value laid after its table, an Interoperability
    IFD and a MakerNote (`note`) beside: 2,904 JPEGs of the libraries hold that Exif IFD (2,903 / 0 / 1 / 0, 2026-12-06)."""
    u32 = (lambda v: struct.pack(order + "I", v))
    exif = [(0x829A, 5, u32(1) + u32(250)), (0x9000, 7, b"0232"), (0x9003, 2, text("2019:07:14 10:22:31")),
            (0xA005, 4, lambda p, _at: u32(p.get("interop", 0)))] + ([(0x927C, 7, note)] if note else [])
    return b"Exif\0\0" + layout_tiff(order, [
        ("ifd0", [(0x010F, 2, text("TestCam")), (0x8769, 4, lambda p, _at: u32(p.get("exif", 0))),
                  (0x9C9E, 1, ucs2("Beach;Kites"))], b""),
        ("exif", sorted(exif, key=lambda e: e[0]), b""),
        ("interop", [(0x0001, 2, b"R98\0"), (0x0002, 7, b"0100")], b""),
        ("ifd1", [(0x0103, 3, struct.pack(order + "H", 6)), (0x0201, 4, lambda p, _at: u32(p.get("ifd1+", 0))),
                  (0x0202, 4, u32(len(THUMB)))], THUMB)], slack, b"")


def note_pointing_at(order, target):
    """A MakerNote IFD of two values, one inside it and one at `target` of the block (the TIFF header's offset), so far
    from it that no one shift lands both inside: containers.maker_note's "outside", a note that may point outside itself
    (photo_index: 103, counted 2026-12-06)."""
    def made(_pos, at):
        return (struct.pack(order + "H", 2) + struct.pack(order + "HHII", 0x0007, 2, 8, at + 30)
                + struct.pack(order + "HHII", 0x0008, 2, 8, target) + bytes(4) + b"FW 1.0.0")
    return made


def into_the_slack(order):
    """`block` whose MakerNote ("outside") points 16 bytes before the block's end, into its slack."""
    probe = block(order, note=note_pointing_at(order, 0))
    return block(order, note=note_pointing_at(order, len(probe) - 6 - 16))


def past_the_old_end(test, before, after):
    """`after` keeps every byte of `before` from the last byte an IFD points at to the block's old end (the slack, which
    a MakerNote that may point outside itself might point at), and the bytes it added lie past that end."""
    old = containers.exif_tiff(before[6:])
    test.assertEqual(before[6 + old.used:], after[6 + old.used:len(before)], "a byte of the slack was taken")
    test.assertGreater(len(after), len(before))


def exif_out_of_order():
    """exif_followed_by_data with its Exif IFD's first two entries swapped."""
    body = exif_followed_by_data()
    exif = containers.exif_tiff(body[6:]).named["exif"]
    at = 6 + exif.offset + 2
    return body[:at] + body[at + 12:at + 24] + body[at:at + 12] + body[at + 24:]


class AnExifBlockReadAndWritten(unittest.TestCase):
    def edited(self, body, changes, **kw):
        result = eb.edit(body, changes, **kw)
        self.assertIsInstance(result, containers.Edited, result)
        self.assertEqual(unowned(body), unowned(result.body))
        changed_only_where_owned(self, body, result.body)
        return result

    def test_a_longer_value_goes_into_the_slack_and_a_shorter_one_stays(self):
        layout = containers.exif_tiff(LITTLE[6:])
        tiff = self.edited(LITTLE, {"ImageDescription": "A day at the lake, then rain"}).body[6:]
        self.assertEqual(len(LITTLE) - 6, len(tiff))
        self.assertEqual(layout.used + (layout.used & 1), tiff.index(b"A day at the lake, then rain\0"))
        self.assertNotIn(b"A day at the lake\0", tiff)
        shorter = self.edited(LITTLE, {"ImageDescription": "Lake"}).body
        self.assertEqual(LITTLE.index(b"A day"), shorter.index(b"Lake\0" + bytes(13)))

    def test_too_little_slack_does_not_fit_and_grow_adds_bytes_at_the_end_alone(self):
        body = block(">", slack=8)
        change = {"XPComment": "Kites over the dunes in the wind"}
        found = eb.edit(body, change)
        self.assertIsInstance(found, eb.DoesNotFit)
        grown = self.edited(body, change, grow=True)
        self.assertTrue(grown.length_changed)
        self.assertEqual(len(body) + found.needed, len(grown.body))
        self.assertEqual(change["XPComment"], eb.read(grown.body)["XPComment"])
        # bytes after the last pointed-at byte that are not zero are no slack: a value goes after them, grown
        tail = block("<", slack=0, tail=b"\x01junk")
        self.assertIsInstance(eb.edit(tail, change), eb.DoesNotFit)
        self.assertEqual(tail.index(b"\x01junk"), self.edited(tail, change, grow=True).body.index(b"\x01junk"))
        many = {"XPKeywords": "k" * 40000}
        self.assertIsInstance(eb.edit(body, many, grow=True), containers.Refusal)
        self.assertIsInstance(eb.edit(body, many, grow=True, limit=99999), containers.Edited)

    def test_an_xp_tag_of_type_2_reads_as_ucs2_and_is_written_as_type_1(self):
        # 1,392 of 1,500 photo_index XPComments sampled are type 2; 337 of them hold ASCII bytes, which are read
        # as ExifTool reads them, two bytes a UCS-2 character
        body = block(ifd0={0x9C9C: (2, ucs2("Pier")), 0x9C9E: (2, b"Pier;Gulls\0")})
        held = eb.read(body)
        self.assertEqual("Pier", held["XPComment"])
        self.assertEqual(b"Pier;Gulls".decode("utf-16-le"), held["XPKeywords"])
        self.assertEqual(body, self.edited(body, held).body)
        result = self.edited(body, {"XPComment": "Pier at dusk"}).body
        self.assertEqual(struct.pack("<HHI", 0x9C9C, 1, len(ucs2("Pier at dusk"))),
                         result[entry_at(result, 0x9C9C):entry_at(result, 0x9C9C) + 8])

    def test_a_new_tag_is_laid_over_zero_bytes_nothing_points_at_and_never_over_others(self):
        def with_gap(gap):
            return b"Exif\0\0" + layout_tiff("<", [
                ("ifd0", [(0x0112, 3, struct.pack("<H", 1)), (0x8769, 4, lambda p, _at: struct.pack("<I", p.get("exif", 0)))],
                 gap),
                ("exif", [(0x9000, 7, b"0232")], b"")], 0, b"")

        result = self.edited(with_gap(bytes(16)), {"ImageDescription": "Oak"})
        self.assertEqual("Oak", eb.read(result.body)["ImageDescription"])
        # 0xAB bytes lie between IFD0's table and the Exif IFD, named by nothing: a new entry is not laid over them,
        # IFD0's table moves (a growth: the block has no slack), the 0xAB bytes kept where they are
        marked = with_gap(b"\xab" * 16)
        self.assertIsInstance(eb.edit(marked, {"ImageDescription": "Oak"}), eb.DoesNotFit)
        moved = eb.edit(marked, {"ImageDescription": "Oak"}, grow=True).body
        moved_alone(self, marked, moved)
        self.assertEqual(marked.index(b"\xab" * 16), moved.index(b"\xab" * 16))
        # the same when the table is the last thing any IFD points at (the bytes lie at or past `used`)
        last = b"Exif\0\0" + layout_tiff("<", [("ifd0", [(0x0112, 3, struct.pack("<H", 1))], b"\xab" * 16)], 0, b"")
        self.assertIsInstance(eb.edit(last, {"ImageDescription": "Oak"}), eb.DoesNotFit)
        moved_alone(self, last, eb.edit(last, {"ImageDescription": "Oak"}, grow=True).body)

    def test_a_turn_of_a_photo_whose_ifd0_holds_no_orientation_moves_ifd0s_table_alone(self):
        # 21,605 of the libraries' JPEGs hold no Orientation, their IFD0's values laid after its table (2026-11-30)
        for order in "<>":
            with self.subTest(order=order):
                body = block(order, ifd0={})
                found = eb.edit(body, {"Orientation": 6})
                self.assertIsInstance(found, eb.DoesNotFit)
                turned = eb.edit(body, {"Orientation": 6}, grow=True)
                self.assertTrue(turned.length_changed)
                self.assertEqual(len(body) + found.needed, len(turned.body))
                moved_alone(self, body, turned.body)
                self.assertEqual({**eb.read(body), "Orientation": 6}, eb.read(turned.body))
                # a caption's two IFD0 entries made too, their values after the table; written again, nothing changes
                both = {"Orientation": 6, "ImageDescription": "Kites at the pier", "XPComment": "Kites at the pier"}
                captioned = eb.edit(body, both, grow=True).body
                moved_alone(self, body, captioned)
                self.assertEqual({**eb.read(body), **both}, eb.read(captioned))
                self.assertEqual(captioned, eb.edit(captioned, both, grow=True).body)
                # with the slack to hold the table, it moves inside the block, its length kept: a patch
                roomy = block(order, ifd0={}, slack=256)
                inside = eb.edit(roomy, {"Orientation": 6})
                self.assertFalse(inside.length_changed)
                moved_alone(self, roomy, inside.body)

    def test_a_date_of_a_photo_whose_exif_ifd_is_followed_by_data_moves_its_table_alone(self):
        # A date saved where the Exif IFD holds DateTimeOriginal and no CreateDate, data after its table (2,904 JPEGs,
        # 2026-12-06): the table moves whole, IFD0's ExifOffset the one pointer changed; the Interoperability IFD it
        # points at, the MakerNote's bytes and every value stay where they were.
        for order in "<>":
            with self.subTest(order=order):
                body = exif_followed_by_data(order, note=note_ifd(order))
                found = eb.edit(body, DATE)
                self.assertIsInstance(found, eb.DoesNotFit)
                dated = eb.edit(body, DATE, grow=True)
                self.assertIsInstance(dated, containers.Edited, dated)
                self.assertEqual(len(body) + found.needed, len(dated.body))
                moved_alone(self, body, dated.body, "exif")
                self.assertEqual({**eb.read(body), **DATE}, eb.read(dated.body))
                old, new = containers.exif_tiff(body[6:]), containers.exif_tiff(dated.body[6:])
                self.assertEqual({name: ifd.offset for name, ifd in old.named.items() if name != "exif"},
                                 {name: ifd.offset for name, ifd in new.named.items() if name != "exif"})
                self.assertEqual(dated.body, eb.edit(dated.body, DATE, grow=True).body, "written again, it changed")
                # undone (CreateDate cleared, the old date back), the table stays where it moved, holding what it held
                undone = eb.edit(dated.body, {"DateTimeOriginal": "2019:07:14 10:22:31", "CreateDate": None})
                self.assertEqual(eb.read(body), eb.read(undone.body))
                # the slack holds the table and the new value: a patch, its length kept
                roomy = exif_followed_by_data(order, slack=256)
                inside = eb.edit(roomy, DATE)
                self.assertFalse(inside.length_changed)
                moved_alone(self, roomy, inside.body, "exif")
                # beside a MakerNote that may point outside itself, the slack is not taken: the table moves past the
                # block's old end, which only `grow` makes
                opaque = exif_followed_by_data(order, slack=256, note=b"Nokia\0" + b"\xff" * 40)
                self.assertIsInstance(eb.edit(opaque, DATE), eb.DoesNotFit)
                past = eb.edit(opaque, DATE, grow=True)
                moved_alone(self, opaque, past.body, "exif")
                past_the_old_end(self, opaque, past.body)

    def test_a_turn_and_a_date_together_move_both_tables(self):
        # IFD0 holding no Orientation and the Exif IFD no CreateDate, data after each table: both move in one edit,
        # each pointer at one changed; and a blank segment (a photo with no EXIF) takes a turn, a keyword and a date.
        given = {"Orientation": 6, **DATE}
        for order in "<>":
            with self.subTest(order=order):
                body = exif_followed_by_data(order)
                both = eb.edit(body, given, grow=True)
                self.assertIsInstance(both, containers.Edited, both)
                self.assertEqual({**eb.read(body), **given}, eb.read(both.body))
                old, new = containers.exif_tiff(body[6:]), containers.exif_tiff(both.body[6:])
                self.assertEqual({"ifd0", "exif"}, {name for name in old.named
                                                    if old.named[name].offset != new.named[name].offset})
                self.assertEqual(unowned(body)[("entries", old.named["interop"].offset)],
                                 unowned(both.body)[("entries", new.named["interop"].offset)])
                self.assertEqual(both.body, eb.edit(both.body, given, grow=True).body)
        given = {"Orientation": 6, "XPKeywords": "Beach;Kites", **DATE}
        blank = eb.blank(given)
        self.assertEqual(given, eb.read(eb.edit(blank, given, grow=True).body))

    def test_a_date_of_a_block_with_no_exif_ifd_makes_one_when_grown_and_a_blank_block_takes_any_field(self):
        # An EXIF block holding no Exif IFD (the 24 live PNGs' eXIf; 0 JPEGs, 2026-12-06): a date is given one by a
        # rewrite (`grow`), its table and values in the room after everything, IFD0's ExifOffset made, the rest kept;
        # a patch (no `grow`) answers DoesNotFit, so the rewrite makes it. A photo with no EXIF segment (3 / 0 / 0 / 0)
        # is given exif_block.blank (segment_edits._edited), holding an empty Exif IFD when the write holds a date.
        date = {"DateTimeOriginal": "2019:07:14 10:22:31", "CreateDate": "2019:07:14 10:22:31"}
        for order in "<>":
            with self.subTest(order=order):
                body = block(order, exif=False, slack=256)
                self.assertIsInstance(eb.edit(body, date), eb.DoesNotFit)
                made = eb.edit(body, date, grow=True)
                self.assertIsInstance(made, containers.Edited, made)
                self.assertEqual({**eb.read(body), **date}, eb.read(made.body))
                old, new = containers.exif_tiff(body[6:]), containers.exif_tiff(made.body[6:])
                self.assertNotIn("exif", old.named)
                self.assertGreaterEqual(new.named["exif"].offset, old.used)
                self.assertEqual([0x9003, 0x9004], [entry[0] for entry in new.named["exif"].entries])
                self.assertEqual(made.body, eb.edit(made.body, date, grow=True).body, "written again, it changed")
        self.assertEqual({}, eb.read(eb.blank()))
        self.assertNotIn("exif", containers.exif_tiff(eb.blank(["Orientation", "XPKeywords"])[6:]).named)
        for given in ({"Orientation": 6, "XPKeywords": "Beach;Kites"}, date):
            with self.subTest(given=sorted(given)):
                blank = eb.blank(given)
                self.assertEqual({}, eb.read(blank))
                self.assertIsInstance(eb.edit(blank, given), eb.DoesNotFit)
                made = eb.edit(blank, given, grow=True).body
                self.assertEqual(given, eb.read(made))
                self.assertEqual(made, eb.edit(made, given, grow=True).body, "written again, it changed")
                exif = containers.exif_tiff(made[6:]).named.get("exif")
                self.assertEqual([0x9003, 0x9004] if "CreateDate" in given else None,
                                 exif and [entry[0] for entry in exif.entries])

    def test_orientation_takes_one_to_eight_and_an_odd_one_held_is_left_alone(self):
        self.assertEqual(8, eb.read(self.edited(BIG, {"Orientation": 8}).body)["Orientation"])
        # (a value equal to the one held is not looked at: True, given for a held 1, changes no byte)
        for bad in (0, 9, "6", 6.0):
            self.assertIsInstance(eb.edit(BIG, {"Orientation": bad}), containers.Refusal)
        zero = block(">", ifd0={0x0112: (3, b"\0\0")})  # 1 of 3,000 photo_index files in the census
        self.assertEqual(zero, self.edited(zero, {"Orientation": 0}).body)
        # stored as a LONG (2 of photo_index's 1,064 sampled Orientations): read, and written back as a SHORT
        long = block(">", ifd0={0x0112: (4, struct.pack(">I", 6))})
        self.assertEqual(6, eb.read(long)["Orientation"])
        turned = self.edited(long, {"Orientation": 8}).body
        self.assertEqual(struct.pack(">HHIH", 0x0112, 3, 1, 8), turned[entry_at(turned, 0x0112):][:10])

    def test_a_value_exif_cannot_carry_is_refused(self):
        for change in ({"ImageDescription": "a\0b"}, {"ImageDescription": 3}, {"DateTimeOriginal": "2019-07-14"},
                       {"SubSecTime": "4a"}, {"XPComment": "a" + chr(0xD800)}, {"Rating": "3"}):
            with self.subTest(change):
                self.assertIsInstance(eb.edit(LITTLE, change), containers.Refusal)
        utf8 = self.edited(LITTLE, {"ImageDescription": "Caf" + chr(0xE9) + " at the lake"}).body
        self.assertIn(b"Caf\xc3\xa9 at the lake\0", utf8)

    def test_a_maker_note_that_keeps_its_pointers_inside_it_leaves_the_slack_free(self):
        notes = {"no note": LITTLE, "tiff-relative": block("<", note=note_ifd("<")),
                 "moved, with Canon's footer": block(">", make=b"Canon", note=note_ifd(">", 64, footer=True))}
        for why, body in notes.items():
            with self.subTest(why):
                self.assertFalse(self.edited(body, {"XPComment": "Kites over the dunes"}).length_changed)

    def test_beside_a_maker_note_that_may_point_outside_itself_new_bytes_go_past_the_blocks_old_end(self):
        # A note that is no IFD (photo_index: 1,253, a scanner's), one pointing outside itself (103) or one its Canon
        # footer does not account for may point at any byte of the block, the slack among them: a value is written in
        # its place, and one that needs room, a new entry or a moved table goes past the block's old end, which only
        # `grow` makes (a rewrite, never a patch); the 25 scans whose date needs an entry were refused before.
        notes = {"no IFD": block("<", note=b"Nokia\0" + b"\xff" * 40), "into the slack": into_the_slack(">"),
                 "a Canon footer that does not account for it": block(">", make=b"Canon", note=note_ifd(
                     ">", 64, footer=True, told=32))}
        for why, body in notes.items():
            with self.subTest(why):
                self.assertEqual("Kelp", eb.read(self.edited(body, {"XPComment": "Kelp"}).body)["XPComment"])
                longer = {"XPComment": "Kites over the dunes"}
                self.assertIsInstance(eb.edit(body, longer), eb.DoesNotFit)
                grown = eb.edit(body, longer, grow=True)
                self.assertEqual("Kites over the dunes", eb.read(grown.body)["XPComment"])
                past_the_old_end(self, body, grown.body)
                self.assertEqual(unowned(body), unowned(grown.body))
                changed_only_where_owned(self, body, grown.body)
                self.assertEqual(grown.body, eb.edit(grown.body, longer, grow=True).body, "written again, it changed")

    def test_a_date_of_a_captured_scan_whose_maker_note_is_no_ifd_moves_its_table_past_the_blocks_end(self):
        # Two captured photo_index scans (texts and the note's body fictional): a Date Taken saved (CreateDate a new
        # entry) moves the Exif IFD's table past the block's old end, the slack and the note untouched; undone, the
        # dates read as they were; a turn (Orientation held) is written in place; past a segment's 64 KB, refused.
        for name, held in EXIF_OPAQUE_NOTE.items():
            with self.subTest(name):
                body = captured_exif(held)
                self.assertEqual("not an IFD", containers.maker_note(
                    body[6:], *self.note_of(body), containers.exif_tiff(body[6:]).order)[0])
                self.assertIsInstance(eb.edit(body, DATE), eb.DoesNotFit)
                dated = eb.edit(body, DATE, grow=True)
                self.assertIsInstance(dated, containers.Edited, dated)
                moved_alone(self, body, dated.body, "exif")
                past_the_old_end(self, body, dated.body)
                self.assertGreaterEqual(containers.exif_tiff(dated.body[6:]).named["exif"].offset, len(body) - 6)
                self.assertEqual({**eb.read(body), **DATE}, eb.read(dated.body))
                self.assertEqual(dated.body, eb.edit(dated.body, DATE, grow=True).body, "written again, it changed")
                undone = eb.edit(dated.body, {"DateTimeOriginal": eb.read(body)["DateTimeOriginal"], "CreateDate": None})
                self.assertEqual(eb.read(body), eb.read(undone.body))
                turned = eb.edit(body, {"Orientation": 6})
                self.assertFalse(turned.length_changed)
                changed_only_where_owned(self, body, turned.body)
                over = eb.edit(body, DATE, grow=True, limit=len(body) + 64)
                self.assertIsInstance(over, containers.Refusal)
                self.assertIn("over", over.reason)

    @staticmethod
    def note_of(body):
        exif = containers.exif_tiff(body[6:]).named["exif"]
        note = next(entry for entry in exif.entries if entry[0] == 0x927C)
        return note[4], containers.TIFF_TYPE_SIZES[note[1]] * note[2]

    def test_what_it_does_not_wholly_understand_is_refused(self):
        lake = block("<", ifd0={0x010E: (2, text("A day at the lake"))})
        twice_at = entry_at(LITTLE, 0x010E)
        shared = patched(patched(LITTLE, 0x0131, 4, 18), 0x0131, 8, struct.unpack("<I", LITTLE[
            twice_at + 8:twice_at + 12])[0])
        refused = {  # why: (body, change, words of the refusal); counts are of the sample, read and edited
            "a new tag in an Exif IFD out of tag order (1 / 0 / 0 / 0, 2026-12-06)": (
                exif_out_of_order(), DATE, "The Exif IFD's entries are not in tag order"),
            "a new tag in an IFD out of tag order (8 / 0 / 0)": (
                block(ifd0={0x0112: (3, b"\1\0")}, sort=False), {"Orientation": None, "ImageDescription": "Lake"},
                "not in tag order"),
            # each of the rest: no instance in the sample (read: 0 of 2,297 blocks refused), refused
            "not an EXIF segment": (b"Exif\1\0" + LITTLE[6:], {"XPComment": "Kelp"}, "not an EXIF segment"),
            "over a segment's limit": (LITTLE, {"XPComment": "Kelp"}, "over the", {"limit": len(LITTLE) - 1}),
            "a pointer out of the block": (patched(lake, 0x010E, 8, 9999), {"XPComment": "Kelp"}, "cannot be"),
            "an entry of no TIFF type": (patched(lake, 0x0131, 2, 99), {"XPComment": "Kelp"}, "cannot be"),
            "strips": (block(ifd0={0x0111: (4, struct.pack("<I", 8))}), {"XPComment": "Kelp"}, "strips"),
            "an owned tag twice": (LITTLE[:twice_at + 12] + LITTLE[twice_at:twice_at + 12] + LITTLE[twice_at + 24:],
                                   {"XPComment": "Kelp"}, "twice"),
            "an owned tag of another type": (patched(lake, 0x010E, 2, 7), {"XPComment": "Kelp"}, "TIFF type"),
            "a caption not UTF-8": (block(ifd0={0x010E: (2, b"Caf\xe9 by the lake\0")}), {"XPComment": "Kelp"},
                                    "not UTF-8"),
            "two tags, one value": (shared, {"ImageDescription": "Kelp"}, "shares its bytes"),
        }
        for why, (body, change, words, *kw) in refused.items():
            with self.subTest(why):
                for grow in (False, True):
                    found = eb.edit(body, change, grow=grow, **(kw[0] if kw else {}))
                    self.assertIsInstance(found, containers.Refusal)
                    self.assertIn(words, found.reason)

    def test_an_ifd_loop_and_a_note_pointing_past_the_block_end_well(self):
        loop = bytearray(block("<", thumb=False))
        gps = containers.exif_tiff(bytes(loop[6:])).named["gps"]
        loop[6 + gps.end - 4:6 + gps.end] = struct.pack("<I", 8)  # GPS's next IFD is IFD0 again
        far = b"\0\1" + struct.pack("<HHII", 7, 2, 8, 40000) + bytes(30)
        for body in (bytes(loop), block("<", note=far)):
            found = eb.edit(body, {"XPComment": "Kites over the dunes"}, grow=True)
            self.assertIsInstance(found, (containers.Edited, containers.Refusal))
            if isinstance(found, containers.Edited):
                self.assertEqual(unowned(body), unowned(found.body))


class AnExifBlockDamagedAnywhere(unittest.TestCase):
    """A block cut short or with one byte changed is refused, does not fit, or is edited whole; nothing else."""

    CHANGES = {"ImageDescription": "Lake", "XPComment": "Kites over the dunes", "Orientation": 6, "CreateDate": None}
    BODY = block(">", note=note_ifd(">"))

    def check(self, body, changes=None):
        changes = changes or self.CHANGES
        self.assertIsInstance(eb.read(body), (dict, containers.Refusal))
        result = eb.edit(body, changes)
        if not isinstance(result, containers.Edited):
            self.assertIsInstance(result, (containers.Refusal, eb.DoesNotFit))
            return 0
        self.assertEqual(len(body), len(result.body))
        held = eb.read(result.body)
        self.assertEqual({name: value for name, value in changes.items() if value is not None},
                         {name: held.get(name) for name, value in changes.items() if value is not None})
        self.assertEqual(set(), {name for name, value in changes.items() if value is None} & set(held))
        was, now = (containers.exif_tiff(each[6:]).named.get("exif") for each in (body, result.body))
        if was and now and was.offset != now.offset:
            moved_alone(self, body, result.body, "exif")
        else:
            self.assertEqual(unowned(body), unowned(result.body))
            changed_only_where_owned(self, body, result.body)
        return 1

    def test_cut_short_at_every_seventh_byte(self):
        self.assertEqual(1, self.check(self.BODY))
        # cut anywhere before the slack, the thumbnail or an IFD is cut: refused
        self.assertEqual(0, sum(self.check(self.BODY[:end]) for end in range(0, len(self.BODY) - 64, 7)))

    def test_one_byte_changed_anywhere(self):
        edited = 0
        for at in range(len(self.BODY)):
            flip = (0x01, 0x20, 0x80)[at % 3]
            with self.subTest(at=at, flip=flip):
                edited += self.check(self.BODY[:at] + bytes([self.BODY[at] ^ flip]) + self.BODY[at + 1:])
        self.assertGreater(edited, len(self.BODY) // 4)

    def test_one_byte_changed_anywhere_in_a_block_whose_exif_ifd_a_date_moves(self):
        body = exif_followed_by_data(">", slack=256, note=note_ifd(">"))
        self.assertEqual(1, self.check(body, DATE))
        edited = 0
        for at in range(len(body) - 200):
            flip = (0x01, 0x20, 0x80)[at % 3]
            with self.subTest(at=at, flip=flip):
                edited += self.check(body[:at] + bytes([body[at] ^ flip]) + body[at + 1:], DATE)
        self.assertGreater(edited, (len(body) - 200) // 4)


if __name__ == "__main__":
    unittest.main()
