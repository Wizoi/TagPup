"""A photo's fields saved by TagPup's own writer (field_values.PATCH_IN_PLACE: tagpup.files.segment_edits.new_header into
in_place.patch_jpeg, the one patch writer since 4d), in the flows the owner lives in (scenarios F1 and D3; docs/PLAN_OWN_METADATA.md, M4 and its hazards
a, b and c).

Three keywords added one at a time are three patches of the XMP alone, IPTC and EXIF left as they were and recorded so
(fields.as_patched); a save killed once its record is saved, or after its last byte, is settled at the next start as done
against what the patch leaves, never a conflict (#2434); a photo another process is patching is not written by this
one, and one this process is patching is not opened by another; a share that stops answering at the write leaves the
photo as it was and its record, and the next start writes it; a packet the XMP editor refuses (dc:subject written as an
attribute) and a photo whose two APP13 segments are not Photoshop's split are ExifTool's rewrite; a person added to a photo whose keywords are in
IPTC alone gets every keyword in XMP; the last keyword taken off writes every copy (#2433); an undo puts back the bytes
the photo held; a save repeated, or a tag the photo holds added again, is holding it already as the patch leaves it
(fields.as_patched of field_values.left_as_they_were): nothing written, nothing journaled, `changed` 0, and the first
save's undo puts back the bytes; the writer itself, given it, writes no byte and answers the copies it left (hazard a).
A keyword holding `&` and one outside cp1252 are patched and read back by the library's own reader, no ExifTool started,
and ExifTool, the oracle, reads them as written; a packet that fails its check before a byte (xmp_packet.checked, Q10:
a fault of the writer, stood in by its edit's bytes damaged) is refused with its sentence: no byte written, no patch
saved to the journal, no change kept, and no ExifTool rewrite; so is an EXIF block that does not read back as written
(containers.Refusal's `fault`; on the code before, ExifTool's rewrite).
A turn of a photo whose packet holds tiff:Orientation and whose thumbnail an Orientation of its own (hazard c), and a
photo holding a second XMP packet inside its EXIF (IFD0 tag 0x02BC: given the APP1 packet's change in one patch or
rewrite, each packet read back by the oracle; the same entry under another tag patched in place), are F12's: tests/test_a_photos_fields_read_and_written.py on the corpus's
`thumb_turn` and `ifd0_xmp` (#3108 is cited by the item).

Real JPEGs written by the real ExifTool in a home of the test's own (test_file_journal.FilesCase); nothing of the
owner's. Breaks that fail these, each tried on a copy of the code: segment_edits.stale_of answering () fails
test_three_keywords_added_are_three_patches_of_the_xmp_alone; dropping `row.stale = in_place.left_stale(saved[0])` in
file_changes._by_bytes fails test_killed_after_the_last_byte_it_is_done_as_the_patch_left_it; in_place._alone opening
with sharing fails test_two_saves_at_once_never_write_one_photo_together; field_values.write taking in_place.Away for a
rewrite fails test_a_share_that_stops_answering_at_the_write_is_written_at_the_next_start; xmp_packet reading a property
written as an attribute fails test_a_packet_the_editor_refuses_is_rewritten; tagging._tags_held reading XMP alone fails
test_a_person_added_to_a_photo_whose_keywords_are_in_iptc_alone; segment_edits.stale_of leaving a group whose XMP value
is empty fails test_the_last_keyword_taken_off_is_taken_from_every_copy; file_changes._carry keeping the target as the
journal's after (the read back then corrects it, warning) fails test_an_undo_puts_back_the_bytes_the_photo_held; in_place._header_of letting two APP13 segments
through that are no whole split fails test_a_photo_with_two_app13_segments_is_patched_in_the_one_holding_iptc; file_changes._holds_already comparing against the plan's after
(the planner before the fix), or in_place.patch_jpeg answering () when no byte changes, fails
test_a_save_repeated_or_a_tag_held_added_again_writes_and_journals_nothing; segment_edits giving in_place a packet
without xmp_packet.checked (the code before stage J2b-2) fails test_a_packet_failing_its_check_writes_no_byte_and_journals_nothing.

A caption written into a just-look photo holding two pictures (MPF) and no IPTC is the library's rewrite
(segment_edits.new_file, J3a): its IPTC segment made after the MPF, whose offset of the second picture moves by it, so
ExifTool, the oracle, finds that picture where it was, ending where the file ends. On the code before J3a it is
ExifTool's rewrite, refused here; new_file not moving the MPF's offsets fails it.
"""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exiftool_fields  # noqa: E402
import photo_rows  # noqa: E402
from test_a_crash_part_way_is_settled_at_the_next_start import start_again  # noqa: E402
from test_a_photo_patched_in_place import away_at, open_elsewhere, read, saves_counted  # noqa: E402
from test_xmp_packet_edits_what_it_owns import FAR  # noqa: E402
import corpus  # noqa: E402
from test_file_journal import (EXIFTOOL, Crash, FilesCase, crash_at, cut_patch, field_of, keywords_of,  # noqa: E402
                               requires_exiftool, write_outside)

import page_writes  # noqa: E402
from tagpup.core import fields  # noqa: E402
from tagpup.files import containers, exif_block, exiftool_session, field_values, in_place, segment_edits, xmp_packet  # noqa: E402
from tagpup.files.exiftool_session import ExifToolSession  # noqa: E402
from tagpup.services import batches, bulk_edit, file_changes, photos as photo_actions, tagging  # noqa: E402
from tagpup.store import db  # noqa: E402

#: The copies a keyword save patching the XMP alone leaves as they were, in the order segment_edits answers them.
KEYWORD_COPIES_LEFT = ("IPTC:Keywords", "EXIF:XPKeywords")


#: The Date Taken a camera photo of the tests holds.
TAKEN = "2019:06:01 10:00:00"


def whole_read(path):
    """Every tag ExifTool reads of the photo by its group, but the file system's (its stamp)."""
    with ExifToolSession(executable=EXIFTOOL) as et:
        found = et.get_metadata([path])[0]
    return {tag: value for tag, value in found.items() if not tag.startswith(("File:", "SourceFile"))}


def kinds_written(before, after):
    """The kinds of the segments of `before` whose bytes `after` (the same length) changed."""
    layout = containers.read(io.BytesIO(before))
    differ = [at for at in range(len(before)) if before[at] != after[at]]
    return sorted({next((each.kind for each in layout.segments if each.offset <= at < each.end), "outside")
                   for at in differ})


@requires_exiftool
class APhotoWrittenByItsOwnEditors(FilesCase):
    def seed(self, path, values):
        """The row of a photo the test made by hand, as the indexer leaves it."""
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, path, values)
            conn.commit()
        finally:
            conn.close()

    def raw(self, path, field):
        """The row's raw_metadata value of `field`, as the journal keeps a value (a list of texts; [] when none)."""
        raw = json.loads(self.rows("SELECT raw_metadata FROM photos WHERE path = ?", (path,))[0][0])
        return fields.field_values(raw.get(field))

    def after(self, change, field):
        return json.loads(self.rows("SELECT fields_after FROM change_files WHERE change_id = ?", (change,))[0][0])[field]

    def assert_patched_xmp_alone(self, path, keywords, change):
        """`path` holds `keywords` in XMP and in its row, its IPTC and EXIF copies 'Beach' as before, recorded so."""
        self.assertEqual((sorted(keywords), sorted(keywords)), (keywords_of(path), self.indexed(path)))
        self.assertEqual(("Beach", "Beach"), (field_of(path, "IPTC:Keywords"), field_of(path, "EXIF:XPKeywords")))
        self.assertEqual((["Beach"], ["Beach"]), (self.after(change, "IPTC:Keywords"), self.raw(path, "IPTC:Keywords")),
                         "the row or the journal says IPTC holds what the patch did not write")
        self.assertEqual(sorted(keywords), sorted(self.after(change, "XMP:Subject")), "the journal lacks what XMP holds")

    def test_three_keywords_added_are_three_patches_of_the_xmp_alone(self):
        a = self.make("a.jpg")
        original = read(a)
        with saves_counted() as saved:
            for tag in ("Harbour", "Regatta", "Pier"):
                result = self.add([a], (tag,))
                self.assertEqual((1, []), (result.changed, result.errors), result.message())
        self.assertEqual(3, saved.call_count, "a save was not a patch")
        self.assertEqual(["xmp"], kinds_written(original, read(a)), "a segment other than the XMP was written")
        self.assertEqual(["done"], self.states(result.details["change"]))
        self.assert_patched_xmp_alone(a, ["Beach", "Harbour", "Regatta", "Pier"], result.details["change"])

    def test_killed_once_its_record_is_saved_it_is_written_at_the_next_start(self):
        a = self.make("a.jpg")
        original = read(a)
        with mock.patch.object(file_changes, "_reached", side_effect=crash_at(file_changes.PATCH_SAVED)):
            with self.assertRaises(Crash):
                self.add([a])
        change = self.last_change()
        self.assertEqual((["writing"], original), (self.states(change), read(a)))
        start_again(self.library)
        self.assertEqual(("applied", ["done"]), (self.status(change), self.states(change)))
        self.assert_patched_xmp_alone(a, ["Beach", "Harbour"], change)
        self.assertEqual([], self.rows("SELECT id FROM change_files WHERE patch IS NOT NULL"))

    def test_killed_after_the_last_byte_it_is_done_as_the_patch_left_it(self):
        # #2434: the file holds every range as written, so XMP holds the new keywords and IPTC the old: neither the
        # plan's before nor its after. The record's `stale` says which copies the patch left; read against
        # fields.as_patched the file is done, not a conflict, and is not written again.
        a = self.make("a.jpg")
        with cut_patch(), self.assertRaises(Crash):
            self.add([a])
        change = self.last_change()
        patched = read(a)
        self.assertEqual(["writing"], self.states(change))
        start_again(self.library)
        self.assertEqual(("applied", ["done"]), (self.status(change), self.states(change)))
        self.assertEqual(patched, read(a), "a file holding what the patch was to leave was written again")
        self.assert_patched_xmp_alone(a, ["Beach", "Harbour"], change)

    def test_two_saves_at_once_never_write_one_photo_together(self):
        # Two processes on one folder (the server and a CLI run, two libraries holding it): another's patch holds the
        # photo with no sharing, so this one writes nothing; and while this one patches, another cannot open it.
        a = self.make("a.jpg")
        original = read(a)
        with open_elsewhere(a, 0), saves_counted() as saved:
            result = self.add([a])
        self.assertEqual((0, 0, original), (result.changed, saved.call_count, read(a)))
        self.assertEqual(1, len(result.errors), result.message())
        opened = []

        def elsewhere(step):
            if step == file_changes.PATCH_SAVED:
                try:
                    with open_elsewhere(a, 0x7):
                        opened.append(True)
                except OSError:
                    opened.append(False)
        with mock.patch.object(file_changes, "_reached", side_effect=elsewhere):
            result = self.add([a])
        self.assertEqual(([False], 1), (opened, result.changed), "another program opened the photo mid-patch")
        self.assert_patched_xmp_alone(a, ["Beach", "Harbour"], result.details["change"])

    def test_a_share_that_stops_answering_at_the_write_is_written_at_the_next_start(self):
        a = self.make("a.jpg")
        original = read(a)
        with away_at(4), saves_counted() as saved:
            result = self.add([a])
        change = result.details["change"]
        self.assertEqual((0, 1, original), (result.changed, saved.call_count, read(a)))
        self.assertEqual(["writing"], self.states(change), "the record, the only way back, was let go")
        start_again(self.library)
        self.assertEqual(["done"], self.states(change))
        self.assert_patched_xmp_alone(a, ["Beach", "Harbour"], change)

    def test_a_packet_the_editor_refuses_is_rewritten(self):
        # A packet the XMP editor refuses (docs/PLAN_OWN_METADATA.md, "XMP") and the own reader reads: the save is
        # ExifTool's rewrite, every copy written.
        a = self.make("a.jpg", row=False)
        held = read(a)
        xmp = containers.read(io.BytesIO(held)).of_kind("xmp")[0]
        segment = held[xmp.offset:xmp.end]
        # Its packet's root made rdf:RDF, no x:xmpmeta round it, as 225 live photo_index packets are (counted 2026-11-29):
        # the own reader reads it (J2), the editor refuses it (J3a's to lay). A dc:subject written as an attribute, the
        # case before, the reader refuses whole (no live file holds one: docs/domains/files.md, the J2 census).
        start = segment.index(b"<x:xmpmeta")
        opening = segment[start:segment.index(b">", start) + 1]
        segment = segment.replace(opening, b" " * len(opening)).replace(b"</x:xmpmeta>", b" " * len(b"</x:xmpmeta>"))
        with open(a, "wb") as handle:
            handle.write(held[:xmp.offset] + segment + held[xmp.end:])
        self.assertIsInstance(xmp_packet.read(segment[4 + len(containers.XMP_HEAD):]), containers.Refusal)
        self.assertEqual("Beach", field_of(a, "XMP:Subject"))
        self.seed(a, {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"], "EXIF:XPKeywords": "Beach"})
        answers = []
        real = segment_edits.new_header

        def new_header(*args):
            answers.append(real(*args))
            return answers[-1]
        with mock.patch.object(segment_edits, "new_header", new_header), saves_counted() as saved:
            result = self.add([a])
        self.assertEqual((1, [], 0, [None]), (result.changed, result.errors, saved.call_count, answers), result.message())
        self.assertEqual((["Beach", "Harbour"], ["Beach", "Harbour"], ["Beach", "Harbour"]),
                         (keywords_of(a), field_of(a, "IPTC:Keywords"), self.indexed(a)))

    def test_a_keyword_with_an_ampersand_and_one_outside_cp1252_are_patched_and_read_back_by_the_own_reader(self):
        a = self.make("a.jpg")
        original = read(a)
        no_exiftool = mock.patch.object(exiftool_session, "ExifToolSession",
                                        side_effect=AssertionError("ExifTool started for a patch"))
        with no_exiftool, saves_counted() as saved:
            result = self.add([a], ("Fish & Chips", FAR))
        self.assertEqual((1, [], 1), (result.changed, result.errors, saved.call_count), result.message())
        self.assertEqual(["xmp"], kinds_written(original, read(a)), "a segment other than the XMP was written")
        self.assertIn(b"<rdf:li>Fish &amp; Chips</rdf:li>", read(a))
        # The row is what the own reader read back; ExifTool, the oracle, reads the file the same.
        self.assert_patched_xmp_alone(a, ["Beach", "Fish & Chips", FAR], result.details["change"])

    def test_a_packet_failing_its_check_writes_no_byte_and_journals_nothing(self):
        a = self.make("a.jpg")
        original = read(a)
        real = xmp_packet.edit

        def bare_ampersand(packet, changes, **kw):
            # A writer that forgot to escape `&`: the same length, no longer XML.
            made = real(packet, changes, **kw)
            return containers.Edited(made.body.replace(b"&amp;", b"&    "), made.length_changed)
        no_exiftool = mock.patch.object(exiftool_session, "ExifToolSession",
                                        side_effect=AssertionError("ExifTool started: a rewrite"))
        with mock.patch.object(xmp_packet, "edit", bare_ampersand), no_exiftool, saves_counted() as saved, \
                self.assertLogs(segment_edits.log, "ERROR"):
            result = self.add([a], ("Fish & Chips",))
        self.assertEqual((0, 0, original), (result.changed, saved.call_count, read(a)), result.message())
        self.assertEqual(1, len(result.errors), result.message())
        self.assertIn("failed TagPup's check before a byte was written (The packet is not well-formed XML",
                      result.message())
        self.assertEqual(([], []), (self.rows("SELECT id FROM changes WHERE operation != 'index'"),
                                    self.rows("SELECT id FROM change_files")), "a change that wrote nothing was kept")
        self.assertEqual((["Beach"], ["Beach"]), (keywords_of(a), self.indexed(a)))

    def test_an_exif_block_that_does_not_read_back_as_written_is_refused_never_rewritten(self):
        """The same fault in the EXIF editor (#3611): a Date Taken shift whose EXIF block, as the editor built it, does
        not read back as written is refused with the editor's sentence, segment_edits the one place deciding: no byte
        written, no patch saved, no ExifTool. Before, it was "not a patch" and ExifTool's rewrite hid it."""
        (a,) = self.upright(["a.jpg"])
        original = read(a)
        real = exif_block._wanted

        def misspelt(name, value, order):
            # A writer that lays a date's bytes wrong: the same length, another date.
            held, laid = real(name, value, order)
            return held, laid if laid is None or name != "DateTimeOriginal" else laid[:2] + (laid[2].replace(b":", b";", 1),)
        no_exiftool = mock.patch.object(exiftool_session, "ExifToolSession",
                                        side_effect=AssertionError("ExifTool started: a rewrite"))
        with mock.patch.object(exif_block, "_wanted", misspelt), no_exiftool, saves_counted() as saved, \
                self.assertLogs(segment_edits.log, "ERROR"):
            result = photo_actions.shift_date_taken(self.library, [a], 90, exiftool_fields.opened(self, EXIFTOOL))
        self.assertEqual((0, 0, original), (result.changed, saved.call_count, read(a)), result.message())
        self.assertIn("The edited EXIF block does not read back as written.", result.message())

    def test_a_person_added_to_a_photo_whose_keywords_are_in_iptc_alone(self):
        # 151 photo_index rows hold IPTC keywords and no XMP:Subject (counted read-only, 2026-11-05). The planner
        # reads both copies, so XMP is given every keyword, not the person alone; IPTC keeps what it held.
        from PIL import Image

        a = os.path.join(self.folder, "a.jpg")
        Image.new("RGB", (16, 12), (90, 110, 130)).save(a, "JPEG")
        values = {"IPTC:Keywords": ["Beach"], "EXIF:XPKeywords": "Beach", "XMP-xmpMM:PreservedFileName": "a.jpg"}
        write_outside(a, values)
        self.seed(a, values)
        with saves_counted() as saved:
            result = tagging.change_tags(self.library, [a], ["People/Wren Calloway"], [], exiftool_fields.opened(self, EXIFTOOL))
        self.assertEqual((1, [], 1), (result.changed, result.errors, saved.call_count), result.message())
        self.assert_patched_xmp_alone(a, ["Beach", "People/Wren Calloway"], result.details["change"])

    def test_the_last_keyword_taken_off_is_taken_from_every_copy(self):
        # #2433: XMP holding none, the reader would take IPTC's copy and the keyword would come back.
        for tag in ("Beach", "Harbour"):     # IPTC shrinks by 10 bytes (no pad fits: a rewrite), by 12 (a patch)
            with self.subTest(tag=tag):
                a = self.make("%s.jpg" % tag, tags=(tag,))
                with saves_counted() as saved:
                    result = tagging.change_tags(self.library, [a], [], [tag], exiftool_fields.opened(self, EXIFTOOL))
                self.assertEqual((1, []), (result.changed, result.errors), result.message())
                self.assertEqual(([], None, None, []), (keywords_of(a), field_of(a, "IPTC:Keywords"),
                                                        field_of(a, "EXIF:XPKeywords"), self.indexed(a)))
                self.assertEqual(([], []), (self.raw(a, "IPTC:Keywords"),
                                              self.after(result.details["change"], "IPTC:Keywords")))
                self.assertEqual(tag == "Harbour", saved.call_count == 1, "patched or not, not as the fit says")

    def test_an_undo_puts_back_the_bytes_the_photo_held(self):
        # The write records the journal's after as the patch left the file (IPTC as it was) when it marks it done; the
        # read back finds nothing to correct (it warns when it does), and the undo starts from what the file holds.
        a = self.make("a.jpg")
        original = read(a)
        with self.assertNoLogs(file_changes.logger, "WARNING"):
            change = self.add([a]).details["change"]
        with saves_counted() as saved:
            undone = self.undo(change)
        self.assertEqual((1, [], 1), (undone.changed, undone.errors, saved.call_count), "the undo was not a patch")
        self.assertEqual((["undone"], ["Beach"]), (self.states(change), self.indexed(a)))
        self.assertEqual(original, read(a), "the undo did not put back the bytes the photo held")

    def upright(self, names, caption=None):
        """Photos as a camera leaves them, holding Beach, a Date Taken and an Orientation (1) (with `caption`, a
        caption), each row as the indexer leaves it: ExifTool's one command gives every one its Orientation."""
        made = [self.make(name, taken=TAKEN, caption=caption, row=False) for name in names]
        with ExifToolSession(executable=EXIFTOOL) as et:
            et.execute("-IFD0:Orientation#=1", "-overwrite_original", *made)
        values = {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"], "EXIF:XPKeywords": "Beach",
                  "EXIF:DateTimeOriginal": TAKEN}
        if caption:
            values["XMP:Description"] = caption
        for path in made:
            self.seed(path, values)
        return made

    def test_an_undo_of_a_caption_a_date_taken_shift_and_a_turn_puts_back_what_the_photo_held(self):
        # Undo writes the journal's before values through the same writer: a patch of each, every tag ExifTool reads
        # as it was and every byte outside the EXIF, IPTC and XMP segments the photo's own (the XMP editor may lay a
        # property it put back elsewhere in the packet).
        saves = {
            "caption": lambda a: tagging.save_photo(self.library, a, "Harbour at dusk", ["Beach"], None, exiftool_fields.opened(self, EXIFTOOL), "",
                                                    base=page_writes.base(self.library, a)),
            "date taken": lambda a: photo_actions.shift_date_taken(self.library, [a], 90, exiftool_fields.opened(self, EXIFTOOL)),
            "turn": lambda a: photo_actions.rotate_photos(self.library, [a], "right", exiftool_fields.opened(self, EXIFTOOL)),
        }
        for label, save in saves.items():
            with self.subTest(label):
                a = self.upright([label.replace(" ", "_") + ".jpg"], caption="Harbour")[0]
                original, tags = read(a), whole_read(a)
                with saves_counted() as saved:
                    result = save(a)
                self.assertEqual((1, [], 1), (result.changed, result.errors, saved.call_count), result.message())
                self.assertNotEqual(tags, whole_read(a))
                change = self.last_change()
                with saves_counted() as saved:
                    undone = self.undo(change)
                self.assertEqual((1, [], 1), (undone.changed, undone.errors, saved.call_count), "the undo was not a patch")
                self.assertEqual(["undone"], self.states(change))
                self.assertEqual(tags, whole_read(a), "the undo did not put back what the photo held")
                self.assertEqual([], [kind for kind in kinds_written(original, read(a))
                                      if kind not in in_place.PATCHED_KINDS], "a byte outside them was written")

    def test_a_bulk_tag_add_a_time_shift_and_a_turn_over_more_than_a_chunk_are_patches_its_rows_record(self):
        # The selection's bulk edit (bulk_edit: one change, written a chunk of batches.CHUNK at a time), Time Shift and a
        # turn, each over more photos than a chunk: every photo the own writer's patch, given the journal's `saving`,
        # and its row recording what the file holds (photos.follow_fields, in the transaction that marks it done).
        made = self.upright(["p%02d.jpg" % n for n in range(batches.CHUNK + 1)])
        ids = [self.photo_id(path) for path in made]
        operations = (
            ("bulk tags", lambda: bulk_edit.run(self.library, bulk_edit.prepare(self.library, "tags",
                                                                                {"add": ["Trips/Coast"]}), ids, exiftool_fields.opened(self, EXIFTOOL))),
            ("time shift", lambda: photo_actions.shift_date_taken(self.library, made, 90, exiftool_fields.opened(self, EXIFTOOL))),
            ("rotate", lambda: photo_actions.rotate_photos(self.library, made, "right", exiftool_fields.opened(self, EXIFTOOL))),
        )
        for label, operation in operations:
            with self.subTest(label), saves_counted() as saved, \
                    mock.patch.object(field_values, "_write", wraps=field_values._write) as wrote:
                operation()
                change = self.last_change()
                self.assertEqual((len(made), len(made)), (saved.call_count, wrote.call_count), "not every photo a patch")
                self.assertTrue(all(call.kwargs.get("saving") for call in wrote.call_args_list))
                self.assertEqual(["done"] * len(made), self.states(change))
                recorded = self.rows("SELECT path, fields_after FROM change_files WHERE change_id = ?", (change,))
                with ExifToolSession(executable=EXIFTOOL) as et:
                    for path, after in recorded:
                        after = json.loads(after)
                        held = field_values._read_one(et, path, list(after))
                        raw, mtime, size = self.rows("SELECT raw_metadata, mtime, size FROM photos WHERE path = ?",
                                                     (path,))[0]
                        # The row keeps the fields the scan reads (fields.scan_reads), and the file's stamp.
                        scanned = {field: value for field, value in after.items()
                                   if fields.scan_reads(fields.read_key(field))}
                        stat = os.stat(path)
                        self.assertTrue(fields.reads_same(held, after), "the journal's after is not what the file holds")
                        self.assertTrue(fields.reads_same(json.loads(raw), scanned), "the row is not what the file holds")
                        self.assertEqual((stat.st_size, True), (size, abs(stat.st_mtime - mtime) < 0.001),
                                         "the row is not stamped from the file written")
        self.assertEqual(["Beach", "Trips/Coast"], keywords_of(made[-1]))
        self.assertEqual("Beach", field_of(made[-1], "IPTC:Keywords"), "a tag added patches the XMP alone")

    def test_a_photo_with_two_app13_segments_is_patched_in_the_one_holding_iptc(self):
        # Photoshop splits its resources over two APP13 segments, a thumbnail cut where the first ends (every live one,
        # 0 / 2 / 0 / 3): the one holding the IPTC block is the writer's, the other kept byte for byte (J3b); a tag
        # added patches the XMP alone, IPTC left as it was (fields.XMP_ONLY).
        a = self.make("a.jpg", row=False)
        original = read(a)
        laid = corpus.second_app13(original)
        with open(a, "wb") as handle:
            handle.write(laid)
        app13 = containers.read(io.BytesIO(laid)).of_kind("iptc")
        self.assertEqual((2, (), True), (len(app13), app13[1].resources, app13[0].stray > 0))
        self.assertIsNotNone(in_place._header_of(io.BytesIO(laid)))
        # what the gate leaves to ExifTool: bytes the join leaves over; an IPTC block no segment's own walk holds whole
        first = containers.read(io.BytesIO(original)).of_kind("iptc")[0]
        head, thumbnail, at = b"Photoshop 3.0\0", corpus.SPLIT_THUMBNAIL, corpus.SPLIT_AT
        block = original[first.offset + 4 + len(head):first.end]
        for name, bodies in (
                ("bytes over", (head + block + thumbnail[:at], head + thumbnail[at:] + corpus.DIGEST + b"\1\2")),
                ("the block after the split", (head + thumbnail[:at], head + thumbnail[at:] + block))):
            variant = (original[:first.offset] + b"".join(corpus.segment(0xED, body) for body in bodies)
                       + original[first.end:])
            self.assertEqual(2, len(containers.read(io.BytesIO(variant)).of_kind("iptc")), name)
            self.assertIsNone(in_place._header_of(io.BytesIO(variant)), name)
        # a split holding no IPTC block (0 live): the gate lets it through, and a write naming an IPTC field is no write of
        # the library's (refused with its sentence), never a block made in a segment chosen by default
        bare = (original[:first.offset] + corpus.segment(0xED, head + thumbnail[:at])
                + corpus.segment(0xED, head + thumbnail[at:] + corpus.DIGEST) + original[first.end:])
        found = in_place._header_of(io.BytesIO(bare))
        self.assertIsNotNone(found)
        self.assertIsNone(segment_edits.new_header(found[0], found[1], {"IPTC:Keywords": ["Beach"]}))
        self.assertEqual(containers.Refusal("Its APP13 segments hold no IPTC block to edit or to make."),
                         segment_edits.new_file(found[0], found[1], {"IPTC:Keywords": ["Beach"]}))
        second = containers.read(io.BytesIO(read(a))).of_kind("iptc")[1]
        kept = read(a)[second.offset:second.end]
        self.seed(a, {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"], "EXIF:XPKeywords": "Beach"})
        with mock.patch.object(segment_edits, "new_header", wraps=segment_edits.new_header) as asked, \
                saves_counted() as saved:
            result = self.add([a])
        self.assertEqual((1, [], 1, 1), (result.changed, result.errors, saved.call_count, asked.call_count),
                         result.message())
        self.assertEqual((["Beach", "Harbour"], "Beach", ["Beach", "Harbour"], kept),
                         (keywords_of(a), field_of(a, "IPTC:Keywords"), self.indexed(a),
                          read(a)[second.offset:second.end]))

    def test_a_caption_into_a_photo_of_two_pictures_with_no_iptc_makes_its_iptc_and_moves_the_second(self):
        self.caption_into_two_pictures_with_no_iptc(comment_first=False)

    def test_a_caption_into_a_photo_whose_first_segment_is_a_comment_keeps_the_start_of_file_first(self):
        # A COM before the APP1: the made IPTC was laid before the SOI, no JPEG, the picture check refused it twice.
        self.caption_into_two_pictures_with_no_iptc(comment_first=True)

    def caption_into_two_pictures_with_no_iptc(self, comment_first):
        photo = corpus.of("mpf", self.folder, EXIFTOOL, None)
        data = read(photo)
        app13 = containers.read(io.BytesIO(data)).of_kind("iptc")[0]
        data = data[:app13.offset] + data[app13.end:]       # before the MPF: its offsets as they were
        if comment_first:
            data = data[:2] + b"\xff\xfe\x00\x08made\x00\x00" + data[2:]
        with open(photo, "wb") as handle:
            handle.write(data)
        second = data[-3359:]
        values = {"XMP:Description": "Boats at dusk", "IPTC:Caption-Abstract": "Boats at dusk",
                  "EXIF:ImageDescription": "Boats at dusk"}
        with mock.patch.object(field_values, "_command", side_effect=AssertionError("ExifTool's rewrite was run")):
            self.assertEqual((), tuple(exiftool_fields.opened(self, EXIFTOOL).write(photo, values)))
        now = read(photo)
        markers = [each.marker for each in containers.read(io.BytesIO(now)).segments]
        self.assertEqual(b"\xff\xd8", now[:2], "the start of file is first")
        if comment_first:
            self.assertEqual([0xED, 0xFE], markers[:2], "the IPTC made before the first segment that is no APP")
        else:
            self.assertEqual([0xE0, 0xE1, 0xE1, 0xE2, 0xED, 0xDB], markers[:6], "the IPTC made after the MPF")
        with ExifToolSession(executable=EXIFTOOL) as et:
            (found,) = et.get_tags([photo], ["MPImageStart", "MPImageLength", "IPTC:Caption-Abstract"])
        self.assertEqual("Boats at dusk", found["IPTC:Caption-Abstract"])
        self.assertEqual((len(now), second), (found["MPF:MPImageStart"] + found["MPF:MPImageLength"],
                                              now[found["MPF:MPImageStart"]:]))

    def test_a_photo_holding_a_resource_of_another_signature_is_patched_and_keeps_it(self):
        # ImageReady's PHUT resource in the APP13, before the IPTC block (1 / 0 / 0 / 0 photos): the read walks past it
        # as ExifTool's does, and an edit keeps its bytes (J3b); a tag added patches the XMP alone.
        a = self.make("a.jpg", row=False)
        data = read(a)
        app13 = containers.read(io.BytesIO(data)).of_kind("iptc")[0]
        head = app13.offset + 4 + len(b"Photoshop 3.0\0")
        body = data[head:app13.end] + b"PHUT" + containers.resource(0x0835, bytes(68))[4:]
        laid = data[:app13.offset] + corpus.iptc_segment(body) + data[app13.end:]
        with open(a, "wb") as handle:
            handle.write(laid)
        self.assertEqual(1, read(a).count(b"PHUT"))
        app13 = containers.read(io.BytesIO(read(a))).of_kind("iptc")[0]
        kept = read(a)[app13.offset:app13.end]
        self.seed(a, {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"], "EXIF:XPKeywords": "Beach"})
        with mock.patch.object(segment_edits, "new_header", wraps=segment_edits.new_header) as asked, \
                saves_counted() as saved:
            result = self.add([a])
        self.assertEqual((1, [], 1, 1), (result.changed, result.errors, saved.call_count, asked.call_count),
                         result.message())
        self.assertEqual((["Beach", "Harbour"], "Beach", ["Beach", "Harbour"], kept),
                         (keywords_of(a), field_of(a, "IPTC:Keywords"), self.indexed(a),
                          read(a)[app13.offset:app13.end]))

    def test_a_save_repeated_or_a_tag_held_added_again_writes_and_journals_nothing(self):
        # The photo panel's Save of the same keywords again, and Add to all selected of a tag the photo has. The file
        # holds them in XMP, IPTC the old set, as the first save's patch left it: holding it already, as a write would
        # leave it. It was planned, journaled and reported as 1 changed with no byte written, a History entry that
        # changed nothing.
        a = self.make("a.jpg")
        original = read(a)
        first = tagging.save_photo(self.library, a, "", ["Beach", "Harbour"], None, exiftool_fields.opened(self, EXIFTOOL), "",
                                   base=page_writes.base(self.library, a))
        self.assertEqual((1, []), (first.changed, first.errors), first.message())
        change, held = first.details["change"], read(a)
        with mock.patch.object(field_values, "_write", wraps=field_values._write) as wrote, saves_counted() as saved:
            again = tagging.save_photo(self.library, a, "", ["Beach", "Harbour"], None, exiftool_fields.opened(self, EXIFTOOL), "",
                                       base=first.details["base"])   # the page's next base: the first save's reply
            tagged = self.add([a])
        self.assertEqual(((0, [], None), (0, [], None)),
                         ((again.changed, again.errors, again.details["change"]),
                          (tagged.changed, tagged.errors, tagged.details["change"])), again.message())
        self.assertEqual((0, 0, held), (wrote.call_count, saved.call_count, read(a)), "a photo holding it was written")
        self.assertEqual(change, self.last_change(), "a save that changed nothing is in History")
        self.assert_patched_xmp_alone(a, ["Beach", "Harbour"], change)
        # Hazard a, at the writer: given the same values, it has no byte to write and answers the copies it left.
        flat, hierarchical = fields.expand_tag_fields(["Beach", "Harbour"])
        with field_values.opened(EXIFTOOL) as et:
            left = et.write(a, fields.keyword_fields(flat, hierarchical),
                            saving=lambda *_: self.fail("a patch with no byte to write saved a record"))
        self.assertEqual((KEYWORD_COPIES_LEFT, held), (tuple(left), read(a)))
        # Undo after the saves that did nothing: the first save's, the bytes the photo held.
        undone = self.undo(change)
        self.assertEqual((1, []), (undone.changed, undone.errors))
        self.assertEqual((original, ["Beach"]), (read(a), self.indexed(a)))


if __name__ == "__main__":
    unittest.main()
