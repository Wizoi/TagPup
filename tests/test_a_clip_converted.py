"""A clip of an old format converted to H.264 and AAC in an MP4 (C7; tagpup.services.convert, DECISIONS 2026-11-09, 'A
CLIP IS CONVERTED ONLY WHEN THE OWNER CLICKS CONVERT'): its row followed to the MP4, what it carried written into the
copy, the original deleted for good last (never to a Recycle Bin: owner 2026-11-12), one change of History that is
never undone.

What the owner lives through: the one-time convert of the old formats (.wmv, .mpg, .avi, whose metadata TagPup does not
read: their copies carry none but the name they had, no ExifTool started (owner, 2026-12-07); and an .mp4 whose
picture is MPEG-4 Part 2, converted under its own name), each clip one change; the run cut short at any step and settled at the next
start, or its share falling asleep as its copy is put in place; a clip open in a player before or after the plan, a full
disk, ffmpeg failing; two libraries holding the folder, the second asked to convert the clip meanwhile, or finding it at
its MP4 by the name it kept (TwoLibrariesHoldingTheFolder); a clip tagged long ago in Windows, its Windows Tags carried
into its copy's tags, one the tree lacks refused through the panel (AClipHoldingWindowsTags); a clip holding XMP
other programs wrote, its packet carried whole into its copy, or refused when no patch reads it (AClipHoldingXmpOfOtherPrograms);
a clip of a folder no library holds (a phone-sync folder organized before it is indexed) made smaller by its path, in
History with no photo, its folder indexed after it or while it converts, killed and settled by its path, its folder in
the index queue, one clip spelled two ways (AClipNoLibraryHolds);
a dated clip (a camera's .mov, an iPhone's dated with its zone, an .mp4 dated in its XMP) its Date Taken in its copy's
XMP and every QuickTime header, ffmpeg carrying none; one no header holds, in its XMP alone (assert_dated); an old
format never dated by its container's creation time.
The panel's
Convert and Make smaller (MP4) by id: answered at once with a ticket, a second click refused, Cancel on the ticket, a bulk
edit waiting behind, a shrink no smaller left as it is, a button that is not the clip's plan refused (ThePanelButtons).

Real one-second clips made by the machine's ffmpeg in each old format, recorded by the indexer's own read
(test_a_clip_tagged_through_the_journal.ALibraryHoldingAClip), in a home of its own; a conversion that reached for a Recycle Bin
fails the test (AnOldClipInTheLibrary). Skipped, saying so, without ffmpeg or
ExifTool. Fictional names only.
"""
import contextlib
import errno
import io
import json
import os
import re
import struct
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_layouts  # noqa: E402
import corpus  # noqa: E402
import page_fixtures  # noqa: E402
import photo_rows  # noqa: E402
import test_a_clip_patched_in_place as patched  # noqa: E402
import test_a_clips_fields_read_from_its_boxes as boxes  # noqa: E402
import test_xmp_packet_edits_what_it_owns as shapes  # noqa: E402
from test_a_clip_tagged_through_the_journal import TOOLS, ALibraryHoldingAClip  # noqa: E402
from test_a_clips_fields_read_from_its_boxes import exiftool_read  # noqa: E402
from test_file_journal import Crash, crash_at  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import fields, paths, processes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.files import (clip_carry, clip_convert, clip_fields, containers, field_values, in_place, names,  # noqa: E402
                          recycle_bin, shares, thumbs, video_frames)
from tests import oracle  # noqa: E402
from tagpup.services import batches, clip_makings, convert, file_changes, sync, tagging  # noqa: E402
from tagpup.services import photos as photo_actions  # noqa: E402
from tagpup.store import file_journal, photos  # noqa: E402

#: The old formats as the library holds them: (extension, ffmpeg's picture and sound encoders, its container).
FORMATS = {
    ".wmv": ("wmv2", "wmav2", "asf"),
    ".mpg": ("mpeg1video", "mp2", "mpeg"),
    ".avi": ("mpeg4", "pcm_s16le", "avi"),
    ".mp4": ("mpeg4", "aac", "mp4"),       # MPEG-4 Part 2 in an MP4: converted under its own name
}
TITLE = "Gulls over the slipway"
#: When a camera made a clip: its container's creation time (an MP4's or a .mov's mvhd, read as QuickTime:CreateDate, in
#: UTC), as every dated .mov of photo_index is dated (counted 2026-11-12).
CREATED = "2019-05-04T17:00:00Z"
#: A Date Taken in a clip's XMP, with its zone, as Adobe's tools wrote the 105 XMP-dated .mp4 of photo_index (counted
#: 2026-11-12): the date the library reads first (tagpup.core.dates.CLIP_XMP_DATE_FIELDS).
XMP_TAKEN = "2018:03:02 09:15:00-07:00"
#: What a QuickTime header holds when it holds no date.
ZERO = "0000:00:00 00:00:00"
#: The replies of the clip panel's Convert its page tests answer from (harness.mjs convertedAs): written by
#: ThePanelButtons.test_the_convert_replies_the_page_reads_are_written_for_its_test.
CONVERT_REPLIES = page_fixtures.path_of("convert_replies.json")


def make_clip(path, title=None, created=None):
    """A one-second clip at `path` in the old format its extension names (FORMATS), with sound, titled `title`; `created`,
    its container's creation time (a .wmv's ASF one is when its file was made, here when the corpus made it, perhaps
    days ago: never its Date Taken). Made once and kept (tests/corpus.py)."""
    video, audio, container = FORMATS[os.path.splitext(path)[1]]
    titled = ["-metadata", "title=" + title] if title else []
    titled += ["-metadata", "creation_time=" + created] if created else []
    corpus.clip(path, ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=25",
                       "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=22050", "-t", "1", "-c:v", video,
                       "-c:a", audio] + titled + ["-f", container], TOOLS.ffmpeg)
    return path


class AnOldClipInTheLibrary(ALibraryHoldingAClip):
    """The library of ALibraryHoldingAClip, where a conversion that reaches for a Recycle Bin fails the test: its original
    is deleted for good."""

    def setUp(self):
        super().setUp()
        for name in ("delete_file", "send_to_recycle_bin"):
            patcher = mock.patch.object(recycle_bin, name, side_effect=AssertionError("a conversion used the Recycle Bin"))
            patcher.start()
            self.addCleanup(patcher.stop)

    def clip(self, name, title=TITLE):
        """A clip `name` in the folder, made and recorded as the indexer reads it: (its path, its id)."""
        path = make_clip(os.path.join(self.folder, name), title)
        return path, self.index(path)[0]

    def dated_clip(self, name):
        """A camera-dated MPEG-4 Part 2 .mp4 `name` in the folder, its Date Taken (XMP_TAKEN) saved through the journal: (its
        path, its id). Converted under its own name, its carry writes its XMP date, as a save dates it (assert_dated)."""
        path = make_clip(os.path.join(self.folder, name), TITLE, created=CREATED)
        photo_id = self.index(path)[0]
        dated = file_changes.write_fields(self.vl.library, "save", field_values.opened(), [path],
                                          ["XMP:DateTimeOriginal"],
                                          lambda _path, _held: file_changes.Plan(after={"XMP:DateTimeOriginal": XMP_TAKEN}))
        self.assertEqual(1, dated.changed, dated.message())
        return path, photo_id

    def convert(self, path, **kwargs):
        with field_values.opened() as fields:
            return convert.convert_clip(self.vl.library, fields, TOOLS, path, **kwargs)

    def held(self, path, *wanted):
        with field_values.opened() as et:
            return et.read_one(path, list(wanted))

    def assert_dated(self, path, taken, headers):
        """The clip at `path` dated by the carry as a save dates it: `taken` in its XMP, `headers` in every QuickTime
        header box, read box by box (in_place.header_held)."""
        self.assertEqual([taken], fields.field_values(self.held(path, "XMP:DateTimeOriginal").get("XMP:DateTimeOriginal")))
        self.assertEqual({field: [headers] for field in fields.CLIP_HEADER_DATES}, in_place.header_held(path)[2].headers)

    def row_of(self, photo_id):
        (path, tags, raw), = self.vl.rows("SELECT path, tags, raw_metadata FROM photos WHERE id = ?", photo_id)
        return path, json.loads(tags or "[]"), json.loads(raw or "{}")

    def changes(self):
        return self.vl.rows("SELECT id, operation, status FROM changes ORDER BY id")

    def converted_states(self, photo_id):
        """The states of the photo's file in the conversions of the journal (not in their carries)."""
        return [state for state, in self.vl.rows(
            "SELECT state FROM change_files WHERE photo_id = ? AND change_id IN (SELECT id FROM changes WHERE operation = ?)",
            photo_id, file_journal.CONVERT)]

    def convert_notes(self, photo_id):
        """The notes of the photo's file in the conversions of the journal."""
        return [note for note, in self.vl.rows(
            "SELECT note FROM change_files WHERE photo_id = ? AND change_id IN (SELECT id FROM changes WHERE operation = ?)",
            photo_id, file_journal.CONVERT)]

    def ask(self, photo_id, mode, path, **changed):
        """The panel's button `mode` on the clip `photo_id` at `path` (POST /api/clip/convert), with its stamp as the
        page's record has it (`size`: that many bytes off)."""
        stamp = photo_actions.file_stamp(path)
        body = {"id": photo_id, "mode": mode, "stamp": {"mtime": stamp[0], "size": stamp[1] + changed.get("size", 0)}}
        return self.post("clip/convert", body)

    def ended(self, reply):
        """What the panel reads by the ticket of `reply` once the conversion ended (/api/clip/converted)."""
        self.assertEqual(200, reply.status_code, reply.get_json())
        ticket = reply.get_json()["ticket"]
        convert.outcome(self.vl.library, ticket, wait=120)
        said = self.client.get("/library/api/clip/converted?ticket=%d" % ticket).get_json()
        self.assertTrue(said["done"], said)
        return said

    def leftovers(self):
        return sorted(name for name in os.listdir(self.folder) if name.endswith(clip_convert.SUFFIX))

    def settled(self):
        """The settle of the next start, a while later: a temp the killed run left is older than the scratch rule's
        minutes by then (SCRATCH_STALE, 0 here: a temp's own modified time set back would make it older than its
        original, which the rule reads as the original changed since)."""
        with mock.patch.object(file_changes, "SCRATCH_STALE", 0):
            file_changes.settle(self.vl.library, field_values.opened())
        self.assertEqual([], [row for row in self.changes() if row[2] == "planned"], "every change finished: %s" % (
            self.vl.rows("SELECT change_id, state, note FROM change_files"),))

    def assert_converted(self, source, photo_id, title):
        target = clip_convert.target_of(source)
        made = video_frames.streams(TOOLS, target)
        self.assertEqual(("h264", "aac"), (made.video, made.audio), made.problem)
        path, _tags, raw = self.row_of(photo_id)
        self.assertEqual(paths.key(target), paths.key(path), "the row followed to the MP4")
        self.assertEqual(title, fields.own_title(raw), "the row says the title the copy holds")
        self.assertEqual(title, fields.own_title(self.held(target, *convert.READ)), "the copy holds the title")
        name = os.path.basename(source)
        self.assertEqual([name], fields.field_values(self.held(target, fields.PRESERVED_NAME).get(fields.PRESERVED_NAME)),
                         "the copy holds the name it had")
        self.assertEqual([], self.leftovers(), "no temp left")
        if not paths.same(source, target):
            self.assertFalse(os.path.exists(source), "the original deleted for good")
        return target


class TheConversion(AnOldClipInTheLibrary):

    def test_each_old_format_unread_is_converted_its_row_followed_its_name_carried_the_original_deleted(self):
        unstarted = oracle.no_exiftool()
        for name in ("quay.wmv", "slipway.mpg", "breakwater.avi"):
            with self.subTest(name):
                with unstarted:
                    source, photo_id = self.clip(name)
                    read = photo_rows.read_whole([source])[0]
                # TagPup reads no metadata of an old format (owner, 2026-12-07; 0 live rows): its read says so, and its
                # MP4 holds the title its container held, ffmpeg's, and the name it had, the carry's.
                self.assertEqual(field_values.NOT_READ_OLD_FORMAT, read.get("read_error"))
                with unstarted:
                    result = self.convert(source)
                self.assertEqual(1, result.changed, result.message())
                self.assertTrue(result.ok, result.message())
                self.assertFalse(os.path.exists(source), "the original is gone from its folder")
                self.assert_converted(source, photo_id, "" if name.endswith(".mpg") else TITLE)
        operations = [(operation, status) for _id, operation, status in self.changes()]
        self.assertEqual(3, operations.count((file_journal.CONVERT, "applied")), operations)

    def test_an_mp4_of_mpeg4_part_2_is_converted_under_its_own_name_its_tags_carried(self):
        source, photo_id = self.clip("dock.mp4")
        saved = file_changes.write_fields(self.vl.library, "save", field_values.opened(), [source], list(tagging.KEYWORD_READ),
                                          tagging.keywords_planner(self.vl.library, lambda _p, _h: (["Trips/Coast"], ())))
        self.assertEqual(1, saved.changed, saved.message())
        result = self.convert(source)
        self.assertEqual(1, result.changed, result.message())
        target = self.assert_converted(source, photo_id, TITLE)
        self.assertEqual(source, target)
        self.assertEqual(["Trips/Coast"], self.row_of(photo_id)[1], "the row holds its tag")
        self.assertIn("Trips/Coast", fields.field_values(self.held(target, "XMP:Subject").get("XMP:Subject")))

    def test_what_its_copy_carries_read_by_exiftool_is_what_converts_read_back_said_before_the_original_is_deleted(self):
        """Plan C1, conformance step 2: Convert checks its carry by its own read-back (_short_of, the clip reader), the
        original deleted only after it; the real ExifTool (C10's oracle) reads the copy at that moment and holds the same
        values, field for field (a QuickTime header date: ExifTool answers one box, the library every box, #3004)."""
        source, _photo_id = self.clip("dock.mp4")
        dated = file_changes.write_fields(self.vl.library, "save", field_values.opened(), [source],
                                          ["XMP:DateTimeOriginal"],
                                          lambda _path, _held: file_changes.Plan(after={"XMP:DateTimeOriginal": XMP_TAKEN}))
        self.assertEqual(1, dated.changed, dated.message())
        row = self.converted_read_by_exiftool(source)
        self.assertEqual([XMP_TAKEN], fields.field_values(row.get("XMP:DateTimeOriginal")), "and its Date Taken")

    def test_a_camera_dated_clip_holding_no_xmp_has_its_xmp_date_title_and_keywords_written_by_the_carry_and_read_by_exiftool(self):
        """The same check where the copy's XMP is the carry's own: a clip with no XMP (a camera's creation time alone),
        one tag saved through the journal; ffmpeg carries none, so the carry writes the date, the title and the keywords."""
        source = make_clip(os.path.join(self.folder, "dock.mp4"), TITLE, created=CREATED)
        photo_id = self.index(source)[0]
        saved = file_changes.write_fields(self.vl.library, "save", field_values.opened(), [source],
                                          list(tagging.KEYWORD_READ),
                                          tagging.keywords_planner(self.vl.library, lambda _p, _h: (["Trips/Coast"], ())))
        self.assertEqual(1, saved.changed, saved.message())
        self.assertIsNotNone(photo_id)
        row = self.converted_read_by_exiftool(source)
        self.assertIn("Trips/Coast", fields.field_values(row.get("XMP:Subject")), "and its keywords")
        self.assertTrue(fields.field_values(row.get("XMP:DateTimeOriginal")), "and the Date Taken the carry wrote")

    def converted_read_by_exiftool(self, source):
        """Convert's copy of `source`, read by the real ExifTool at the moment its carry is checked (the original still
        there), and equal field for field to Convert's own read-back of it; the real ExifTool's row of the copy."""
        target, wanted = clip_convert.target_of(source), list(convert.CARRY_READ) + [fields.CLIP_CATEGORY]
        said, theirs, real = [], [], field_values.Fields.read_back

        def read_back(reader, path, asked, **kwargs):
            held = real(reader, path, asked, **kwargs)
            if paths.same(path, target) and list(asked) == wanted:
                said.append(held)
            return held

        def reached(step):
            if step == "carried":
                theirs.append((os.path.exists(source), exiftool_read([target], wanted)[paths.key(target)]))
        with mock.patch.object(field_values.Fields, "read_back", read_back), \
                mock.patch.object(convert, "_reached", side_effect=reached):
            result = self.convert(source)
        self.assertEqual(1, result.changed, result.message())
        (held,), ((original_there, row),) = said, theirs
        self.assertTrue(original_there, "read before the original is deleted")
        self.assertEqual([TITLE], fields.field_values(row.get(fields.read_key(fields.CLIP_TITLE))), "it carries a title")
        for field in wanted:
            exiftools = fields.field_values(row.get(fields.read_key(field)))
            ours = fields.field_values(held.get(field))
            with self.subTest(field):
                if field in fields.CLIP_HEADER_DATES:
                    self.assertTrue(ours and set(exiftools) <= set(ours), (exiftools, ours))
                else:
                    self.assertEqual(exiftools, ours)
        return row

    def test_history_says_a_conversion_is_not_undone(self):
        source, _photo_id = self.clip("quay.wmv")
        result = self.convert(source)
        self.assertEqual(1, result.changed, result.message())
        reply = self.post("history/%d/undo" % result.details["change"], {})
        self.assertIn("not undone, the original is deleted", json.dumps(reply.get_json()))


class OnTheGraphicsCard(AnOldClipInTheLibrary):
    """The card first (owner, 2026-12-23: "ffmpeg conversions should always use GPU"), the processor where it cannot."""

    def encoders(self, card, gpu_video=None):
        """Convert a clip with the card said to encode (`card`), its encoder's arguments `gpu_video` when given: the encoder
        of each ffmpeg the conversion started, in order, and the Result."""
        started, real = [], processes.start

        def recorded(args, *more, **kwargs):
            if "-progress" in args:
                started.append(args[args.index("-c:v") + 1])
            return real(args, *more, **kwargs)
        source, _photo_id = self.clip("pier-%s.avi" % ("card" if card else "processor"))
        with mock.patch.object(clip_convert, "gpu_encodes", return_value=card), \
                mock.patch.object(processes, "start", side_effect=recorded), \
                (mock.patch.object(clip_convert, "GPU_VIDEO", gpu_video) if gpu_video else contextlib.nullcontext()):
            result = self.convert(source)
        return started, result

    def test_a_clip_is_converted_on_the_card_and_on_the_processor_only_where_the_card_cannot(self):
        if clip_convert.gpu_encodes(TOOLS):
            started, result = self.encoders(True)
            self.assertEqual((1, ["h264_nvenc"]), (result.changed, started), result.message())
        started, result = self.encoders(False)
        self.assertEqual((1, ["libx264"]), (result.changed, started), result.message())

    def test_a_clip_the_card_fails_on_is_converted_again_on_the_processor(self):
        refused = ("-c:v", "no_such_encoder", "-pix_fmt", "yuv420p")   # as a card whose encoder refuses the picture
        started, result = self.encoders(True, gpu_video=refused)
        self.assertEqual((1, ["no_such_encoder", "libx264"]), (result.changed, started), result.message())


class CutShort(AnOldClipInTheLibrary):
    """The conversion killed at each of its steps (convert.STEPS), then settled as the next start settles it."""

    def setUp(self):
        super().setUp()
        self.source, self.photo_id = self.clip("quay.wmv")
        self.before = self.read_bytes(self.source)

    def killed_at(self, step, source=None):
        with mock.patch.object(convert, "_reached", side_effect=crash_at(step)):
            with self.assertRaises(Crash):
                self.convert(source or self.source)

    def assert_as_it_was(self):
        self.assertEqual(self.before, self.read_bytes(self.source), "the original as it was")
        self.assertFalse(os.path.exists(clip_convert.target_of(self.source)), "no MP4")
        self.assertEqual([], self.leftovers(), "no temp left")
        self.assertEqual(paths.key(self.source), paths.key(self.row_of(self.photo_id)[0]), "the row where it was")

    def test_killed_before_its_copy_was_recorded_the_temp_is_removed_and_the_original_kept(self):
        self.killed_at("temp verified")
        self.assertEqual(1, len(self.leftovers()), "the killed run's temp is there")
        self.settled()
        self.assert_as_it_was()

    def test_a_dated_clip_killed_at_each_step_after_its_copy_was_recorded_is_finished_by_the_settle_with_its_date(self):
        for n, step in enumerate(("renamed", "rows followed", "carried", "original deleted")):
            with self.subTest(step):
                source, photo_id = self.dated_clip("dock%d.mp4" % n)
                self.killed_at(step, source)
                self.settled()
                self.assertEqual(["done"], self.converted_states(photo_id), "the conversion done, never a conflict")
                self.assert_dated(self.assert_converted(source, photo_id, TITLE), XMP_TAKEN, "2018:03:02 09:15:00")

    def test_killed_at_each_step_after_its_copy_was_recorded_it_is_finished_by_the_settle(self):
        for n, step in enumerate(("renamed", "rows followed", "carried", "original deleted")):
            with self.subTest(step):
                source, photo_id = self.clip("slipway%d.wmv" % n)
                self.killed_at(step, source)
                self.settled()
                self.assertEqual(["done"], self.converted_states(photo_id), "the conversion done, never a conflict")
                self.assertFalse(os.path.exists(source), "the original deleted")
                self.assert_converted(source, photo_id, TITLE)

    def test_its_copy_is_on_its_disk_before_it_is_recorded_so_a_power_cut_after_the_record_finds_it_whole(self):
        # ffmpeg does not flush: cut after the record and before the disk's cache was written, the copy's name, file id
        # and length would be as recorded and its bytes not, and the next start's settle would put it in place and
        # delete the original. The copy is flushed to its disk first; the settle trusts what was recorded.
        real_fsync, real_set_after, flushed, recorded = os.fsync, file_journal.set_after, [], []

        def fsync(fd):
            real_fsync(fd)
            flushed.append(os.fstat(fd).st_ino)

        def set_after(conn, file_id, after):
            if "made" in after:
                recorded.append((after["made"]["ino"], list(flushed)))
            return real_set_after(conn, file_id, after)

        with mock.patch("os.fsync", side_effect=fsync), mock.patch.object(file_journal, "set_after", side_effect=set_after):
            result = self.convert(self.source)
        self.assertEqual(1, result.changed, result.message())
        ((made, before_it),) = recorded
        self.assertIn(made, before_it, "its copy flushed to its disk before it was recorded as made")

    def test_the_time_its_copy_is_given_to_reach_its_disk_grows_with_the_copy(self):
        # A large clip on a share takes longer to flush than 120 s would allow: refused, its ffmpeg minutes wasted.
        asked = []
        real_bounded = clip_convert.shares.bounded

        def bounded(folder, call, seconds, **how):
            asked.append(seconds)
            return real_bounded(folder, call, seconds, **how)

        with mock.patch.object(clip_convert.shares, "bounded", side_effect=bounded), \
                mock.patch.object(clip_convert.shares, "stamp_of", return_value=(1.0, 3 * 1024 ** 3)):
            temp = os.path.join(self.vl.pictures, "flush-probe.tmp")
            with open(temp, "wb") as handle:
                handle.write(b"x")
            self.assertIsNone(clip_convert._flushed(temp))
        self.assertEqual([clip_convert.VERIFY_SECONDS + 3 * 1024 ** 3 / clip_convert.READ_RATE], asked)

    def test_a_share_that_stops_answering_as_ffmpeg_ends_refuses_the_flush_without_waiting_on_it(self):
        temp = os.path.join(self.vl.pictures, "flush-probe-away.tmp")
        with open(temp, "wb") as handle:
            handle.write(b"x")
        with mock.patch.object(clip_convert.shares, "stamp_of", return_value=clip_convert.shares.UNANSWERED), \
                mock.patch("os.fsync") as flushed:
            said = clip_convert._flushed(temp)
        self.assertEqual(clip_convert.NOT_FLUSHED % "the share did not answer", said)
        flushed.assert_not_called()

    def test_a_copy_its_disk_will_not_take_is_removed_the_original_kept_and_nothing_recorded(self):
        with mock.patch("os.fsync", side_effect=OSError(5, "Access is denied")):
            result = self.convert(self.source)
        self.assertEqual((0, clip_convert.NOT_FLUSHED % "Access is denied"), (result.changed, result.message()))
        self.assert_as_it_was()
        self.assertEqual([], [after for (after,) in self.vl.rows("SELECT fields_after FROM change_files")
                              if "made" in json.loads(after or "{}")], "no copy recorded as made")

    def test_its_share_asleep_as_its_copy_is_put_in_place_keeps_the_original_and_the_next_click_converts_it(self):
        # The share stops answering once ffmpeg's copy is verified: every look at the folder hangs, then says "not found"
        # (a stand-in for the share, as test_a_share_asleep's), and a bounded look waits a moment, not Windows' minutes.
        asleep, awake, under = threading.Event(), threading.Event(), os.path.normcase(self.folder)
        self.addCleanup(awake.set)
        shares.forget()
        self.addCleanup(shares.forget)

        def hang(real):
            def look(path, *args, **kwargs):
                if asleep.is_set() and os.path.normcase(str(path)).startswith(under):
                    awake.wait(1)
                    raise FileNotFoundError(2, "The network path was not found")
                return real(path, *args, **kwargs)
            return look
        with mock.patch.object(os, "stat", hang(os.stat)), mock.patch.object(os, "remove", hang(os.remove)), \
                mock.patch.object(names, "move", hang(names.move)), mock.patch.object(shares, "LISTING_WAIT", 0.1), \
                mock.patch.object(convert, "_reached", side_effect=lambda step: step == "temp verified" and asleep.set()):
            result = self.convert(self.source)
            asleep.clear()
            awake.set()
        shares.forget()
        self.assertEqual(0, result.changed, result.message())
        self.assertNotIn("removed and", result.message(), "it says the copy could not be removed, and nothing else")
        self.assertIn("as it was. Its unfinished copy could not be removed just now (the share did not answer)",
                      result.message(), "two sentences")
        self.assertEqual(self.before, self.read_bytes(self.source), "the original as it was")
        self.assertEqual(paths.key(self.source), paths.key(self.row_of(self.photo_id)[0]), "the row where it was")
        self.assertEqual(["writing"], self.converted_states(self.photo_id), "left for the next settle")
        again = self.convert(self.source)
        self.assertEqual(1, again.changed, again.message())
        self.assert_converted(self.source, self.photo_id, TITLE)

    @contextlib.contextmanager
    def on_a_share_that_falls_asleep_at(self, step, dropped=False):
        """The clip's folder on a share (a stand-in, as test_a_share_asleep's) that falls asleep at the conversion's
        `step` (convert.STEPS): from then, a look in the folder says "not found" at once, the words Windows has for a file
        deleted (WinError 53, #1543), and the share's root is not there. `dropped`, a share whose connection drops
        instead: a look says "the specified network name is no longer available" (WinError 64, which Python raises as a
        plain OSError, errno 22). Awake again after the block, nothing remembered. Yields the Event that is set while
        it sleeps."""
        under, root = os.path.normcase(self.folder), os.path.normcase(os.path.splitdrive(self.folder)[0] + os.sep)
        asleep, real_stat, real_exists = threading.Event(), os.stat, os.path.exists
        shares.forget()
        self.addCleanup(shares.forget)

        def stat(path, *args, **kwargs):
            if asleep.is_set() and os.path.normcase(str(path)).startswith(under):
                if dropped:
                    raise OSError(22, "The specified network name is no longer available", str(path), 64)
                raise FileNotFoundError(2, "The network path was not found")
            return real_stat(path, *args, **kwargs)

        def exists(path):
            return not (asleep.is_set() and not dropped and os.path.normcase(str(path)) == root) and real_exists(path)
        with mock.patch.object(shares, "on_a_network_drive", lambda path: os.path.normcase(str(path)).startswith(under)), \
                mock.patch.object(os, "stat", stat), mock.patch.object(os.path, "exists", exists), \
                mock.patch.object(convert, "_reached", side_effect=lambda reached: reached == step and asleep.set()):
            try:
                yield asleep
            finally:
                asleep.clear()
        shares.forget()

    def test_its_share_asleep_once_its_original_is_deleted_says_it_converted_and_how_large_its_copy_is(self):
        # Was: the copy's size read by an unbounded look at the share asleep, None, and a TypeError raised out of a
        # conversion that was done: the panel said it could not be converted.
        with self.on_a_share_that_falls_asleep_at("original deleted"):
            result = self.convert(self.source)
        self.assertEqual((1, True), (result.changed, result.ok), result.message())
        target = clip_convert.target_of(self.source)
        self.assertEqual(os.path.getsize(target), result.details["size_after"], "the copy's size, as its row records it")
        self.assertEqual(["done"], self.converted_states(self.photo_id))
        self.assert_converted(self.source, self.photo_id, TITLE)

    def test_its_share_asleep_as_its_original_is_deleted_keeps_both_says_so_and_the_next_settle_deletes_it(self):
        # Asleep once the copy is carried: both files kept, the owner told so, the file left `writing`; awake, the next
        # settle deletes the original. Was: the original's unbounded look said None, taken as "changed", its delete
        # skipped and the conversion marked done in silence, the original left beside its copy for the next sync to find
        # as a new clip (#2890).
        with self.on_a_share_that_falls_asleep_at("carried"):
            result = self.convert(self.source)
        kept = convert.ORIGINAL_KEPT % "its share did not answer"
        self.assertEqual((1, kept, kept), (result.changed, result.details.get("original_kept"), result.message()))
        self.assertEqual(self.before, self.read_bytes(self.source), "the original kept")
        self.assertEqual(["writing"], self.converted_states(self.photo_id), "left for the next settle")
        self.assertEqual([kept], self.convert_notes(self.photo_id), "the original kept, noted")
        file_changes.settle(self.vl.library, field_values.opened())
        self.assertEqual(["done"], self.converted_states(self.photo_id))
        self.assert_converted(self.source, self.photo_id, TITLE)

    def test_its_share_dropping_as_its_original_is_deleted_keeps_both_says_so_and_a_settle_waits_for_it(self):
        # The share's connection drops once the copy is carried (WinError 64): the look at the original says neither
        # "there" nor "not found". Both files kept, said and noted, the file left `writing`; a settle while it is still
        # down leaves it so (never a conflict); back, the next settle deletes the original. Was: the drop read as an
        # original changed since, the conversion marked done in silence, the original beside its copy.
        with self.on_a_share_that_falls_asleep_at("carried", dropped=True) as down:
            result = self.convert(self.source)
            self.assertEqual(["writing"], self.converted_states(self.photo_id), "left for the next settle")
            kept = convert.ORIGINAL_KEPT % convert.NOT_LOOKED_AT
            self.assertEqual((1, kept, kept), (result.changed, result.details.get("original_kept"), result.message()))
            self.assertEqual([kept], self.convert_notes(self.photo_id), "the original kept, noted")
            down.set()
            file_changes.settle(self.vl.library, field_values.opened())
            self.assertEqual(["writing"], self.converted_states(self.photo_id), "a settle while it is down waits")
        self.assertEqual(self.before, self.read_bytes(self.source), "the original kept")
        file_changes.settle(self.vl.library, field_values.opened())
        self.assertEqual(["done"], self.converted_states(self.photo_id))
        self.assert_converted(self.source, self.photo_id, TITLE)

    def test_a_settle_while_only_the_files_of_the_clip_cannot_be_read_waits_and_never_calls_the_clip_changed(self):
        # The share's look at the original and its copy fails (WinError 64) once the copy is carried, while a look at the
        # temp, a name that is not there, still says "not found": a settle then must not conclude from the copy it
        # cannot find that the conversion was never made (a conflict, the original and its copy left beside each other
        # for the next sync). It waits for the look, `writing`; back, it deletes the original. Only the settle's own
        # look at the two files (convert.settle_change) tells this: nothing else of it fails.
        target = clip_convert.target_of(self.source)
        down, real_stat = threading.Event(), os.stat

        def stat(path, *args, **kwargs):
            if down.is_set() and paths.key(str(path)) in (paths.key(self.source), paths.key(target)):
                raise OSError(22, "The specified network name is no longer available", str(path), 64)
            return real_stat(path, *args, **kwargs)
        shares.forget()
        self.addCleanup(shares.forget)
        with mock.patch.object(shares, "on_a_network_drive", lambda path: os.path.normcase(str(path)).startswith(
                os.path.normcase(self.folder))), mock.patch.object(os, "stat", stat), \
                mock.patch.object(convert, "_reached", side_effect=lambda step: step == "carried" and down.set()):
            result = self.convert(self.source)
            self.assertEqual(1, result.changed, result.message())
            self.assertEqual(["writing"], self.converted_states(self.photo_id), "left for the next settle")
            file_changes.settle(self.vl.library, field_values.opened())
            self.assertEqual(["writing"], self.converted_states(self.photo_id), "a settle while it is down waits")
            down.clear()
        file_changes.settle(self.vl.library, field_values.opened())
        self.assertEqual(["done"], self.converted_states(self.photo_id))
        self.assert_converted(self.source, self.photo_id, TITLE)

    def test_its_original_changed_by_another_program_after_its_copy_is_carried_is_kept_said_and_the_conversion_done(self):
        # Another program writes the original between the carry and its delete: never deleted (it is not the file the
        # conversion found), the conversion done, and the owner told both are kept. Was: done in silence, the changed
        # original beside its copy for the next sync to find.
        def rewritten(step):
            if step == "carried":
                with open(self.source, "ab") as handle:
                    handle.write(b"another program's bytes")
        with mock.patch.object(convert, "_reached", side_effect=rewritten):
            result = self.convert(self.source)
        self.assertFalse(result.ok, "the original kept is said, never in silence")
        said = convert.ORIGINAL_CHANGED
        self.assertEqual((1, said, said), (result.changed, result.details.get("original_kept"), result.message()))
        self.assertEqual(["done"], self.converted_states(self.photo_id), "finished: no settle would ever delete it")
        self.assertEqual([said], self.convert_notes(self.photo_id), "noted in its change")
        self.assertTrue(self.read_bytes(self.source).endswith(b"another program's bytes"), "the changed original kept")
        target = clip_convert.target_of(self.source)
        self.assertEqual(paths.key(target), paths.key(self.row_of(self.photo_id)[0]), "the row at the copy")

    def test_its_original_deleted_by_another_program_while_its_share_answers_is_taken_as_gone(self):
        # The same "not found" of the original once the copy is carried, while the share answers: it is gone, the
        # conversion done, the share not taken as away.
        under = os.path.normcase(self.folder)
        shares.forget()
        self.addCleanup(shares.forget)
        with mock.patch.object(shares, "on_a_network_drive", lambda path: os.path.normcase(str(path)).startswith(under)), \
                mock.patch.object(convert, "_reached", side_effect=lambda step: step == "carried" and os.remove(self.source)):
            result = self.convert(self.source)
        self.assertEqual((1, True), (result.changed, result.ok), result.message())
        self.assertEqual(["done"], self.converted_states(self.photo_id))
        self.assertIsNone(shares.away_since(shares.share_of(self.folder)), "a file deleted took its share as away")
        self.assert_converted(self.source, self.photo_id, TITLE)

    def test_an_mp4_of_its_own_name_killed_between_its_delete_and_its_rename_is_put_in_place_by_the_settle(self):
        source, photo_id = self.clip("dock.mp4")
        self.killed_at("original deleted", source)
        self.assertEqual(["dock.mp4" + clip_convert.SUFFIX], self.leftovers(), "the copy in its temp, the original deleted")
        self.assertFalse(os.path.exists(source))
        self.settled()
        self.assert_converted(source, photo_id, TITLE)

    def killed_in_a_move(self, source, between=clip_convert.SUFFIX):
        """Killed off Windows between a link and its unlink (names.BY_LINK): the unlink of a name ending `between`, the
        temp's by default, as names.move puts the copy at its name."""
        real = os.unlink

        def unlink(path, *args, **kwargs):
            if str(path).endswith(between):
                raise Crash("killed between the link and the unlink")
            return real(path, *args, **kwargs)

        with mock.patch.object(names, "BY_LINK", True), mock.patch.object(os, "unlink", unlink):
            with self.assertRaises(Crash):
                self.convert(source)

    def test_killed_off_windows_between_putting_its_copy_at_its_name_and_taking_its_temp_away_it_is_finished_by_the_settle(self):
        for name in ("slipway.wmv", "dock.mp4"):
            with self.subTest(name):
                source, photo_id = self.clip(name)
                self.killed_in_a_move(source)
                temp = clip_convert.temp_of(clip_convert.target_of(source))
                self.assertEqual([os.path.basename(temp)], self.leftovers(), "the copy under its temp and its name")
                self.settled()
                self.assertEqual(["done"], self.converted_states(photo_id), "the conversion done, never let go")
                self.assert_converted(source, photo_id, TITLE)

    def test_an_mp4_of_its_own_name_killed_off_windows_as_it_asks_its_volume_to_link_is_kept_by_the_settle(self):
        source, photo_id = self.clip("dock.mp4")
        before = self.read_bytes(source)
        self.killed_in_a_move(source, between=names.LINK_ASKED)
        self.assertTrue(any(name.endswith(names.LINK_ASKED) for name in os.listdir(self.folder)), "the asked name left")
        self.settled()
        self.assertEqual(before, self.read_bytes(source), "the original as it was")
        self.assertEqual([], [name for name in os.listdir(self.folder) if name.endswith(names.LINK_ASKED)
                              or name.endswith(clip_convert.SUFFIX)], "neither the temp nor its second name left")
        self.assertEqual([], self.converted_states(photo_id), "taken out of the change")


class Refused(AnOldClipInTheLibrary):

    def setUp(self):
        super().setUp()
        self.source, self.photo_id = self.clip("quay.wmv")
        self.before = self.read_bytes(self.source)

    def test_ffmpeg_failing_leaves_the_original_and_no_temp(self):
        refused = ("-c:v", "no_such_encoder")
        with mock.patch.object(clip_convert, "GPU_VIDEO", refused), mock.patch.object(clip_convert, "VIDEO", refused):
            result = self.convert(self.source)
        self.assertEqual(0, result.changed)
        self.assertIn("ffmpeg could not convert it", result.message())
        self.assertEqual(self.before, self.read_bytes(self.source))
        self.assertEqual([], self.leftovers())
        self.assertFalse(os.path.exists(clip_convert.target_of(self.source)))
        self.assertEqual([], [(op, status) for _id, op, status in self.changes() if op == file_journal.CONVERT],
                         "a conversion that wrote nothing leaves no change")

    def test_an_ffmpeg_that_ended_before_it_joined_this_process_is_said_failed_never_raised(self):
        # ffmpeg ends at once on a clip it refuses; on a busy PC it has ended before it is put in this process's job, and
        # Windows refuses an ended process ("Access is denied"). A fake ffmpeg: a child already ended, exit code 1.
        real = processes.start

        def ended_at_once(args, **kwargs):
            if "-progress" not in args:   # not the conversion's ffmpeg: ffprobe's
                return real(args, **kwargs)
            child = real([sys.executable, "-c", "import sys; sys.exit(1)"], **kwargs)
            child.wait()
            return child
        with mock.patch.object(processes, "start", side_effect=ended_at_once), \
                mock.patch.object(processes, "end_with_this_process", side_effect=PermissionError(13, "Access is denied")):
            result = self.convert(self.source)
        self.assertEqual(0, result.changed)
        self.assertIn(clip_convert.FAILED % "exit code 1", result.message())
        self.assertEqual(self.before, self.read_bytes(self.source))
        self.assertEqual([], self.leftovers())

    def test_a_clip_opened_in_a_player_after_it_was_planned_keeps_its_original_and_copy_and_the_next_settle_deletes_it(self):
        # Refused open before the plan (HELD_OPEN), it is opened as ffmpeg ends: a handle that does not share delete, as a
        # player's, so the delete of the original, last, fails.
        held = []
        self.addCleanup(lambda: [handle.close() for handle in held])
        with mock.patch.object(convert, "_reached", side_effect=lambda step: step == "temp verified" and held.append(
                open(self.source, "rb"))):
            result = self.convert(self.source)
        self.assertEqual(1, result.changed, "the copy is in place")
        self.assertFalse(result.ok)
        self.assertTrue(result.details["original_kept"].startswith(convert.ORIGINAL_KEPT.split("%s")[0]), result.details)
        self.assertEqual(self.before, self.read_bytes(self.source), "the original kept")
        target = clip_convert.target_of(self.source)
        self.assertEqual(paths.key(target), paths.key(self.row_of(self.photo_id)[0]), "the row at the MP4")
        self.assertEqual(("h264", "aac"), tuple(getattr(video_frames.streams(TOOLS, target), k) for k in ("video", "audio")),
                         "the verified copy kept")
        self.assertEqual(["writing"], self.converted_states(self.photo_id))
        held.pop().close()
        file_changes.settle(self.vl.library, field_values.opened())
        self.assertFalse(os.path.exists(self.source), "the next settle deleted it")
        self.assert_converted(self.source, self.photo_id, TITLE)

    def test_an_mp4_of_its_own_name_whose_original_cannot_be_deleted_is_not_converted(self):
        source, photo_id = self.clip("dock.mp4")
        before = self.read_bytes(source)
        with mock.patch.object(convert, "_removed_for_good", return_value="it is open in another program"):
            result = self.convert(source)
        self.assertEqual((0, convert.NOT_DELETED % "it is open in another program"), (result.changed, result.message()))
        self.assertEqual(before, self.read_bytes(source), "the original kept: its copy would take its name")
        self.assertEqual([], self.leftovers())

    def test_an_mp4_of_its_own_name_on_a_volume_that_will_not_link_keeps_its_original_and_says_why(self):
        source, photo_id = self.clip("dock.mp4")
        before = self.read_bytes(source)

        def refused(*args, **kwargs):
            raise OSError(errno.EPERM, "Operation not permitted")

        with mock.patch.object(names, "BY_LINK", True), mock.patch.object(os, "link", refused):
            result = self.convert(source)
        self.assertEqual(0, result.changed)
        self.assertIn(names.REFUSED[errno.EPERM], result.message())
        self.assertIn("the original is as it was", result.message())
        self.assertEqual(before, self.read_bytes(source), "the original kept: its copy could not take its name")
        self.assertEqual([], self.leftovers())
        self.assertEqual([], self.converted_states(photo_id), "taken out of the change, nothing left to settle")

    def test_a_clip_another_program_writes_while_it_is_read_is_refused_before_anything_is_planned(self):
        # A player's or an editor's save lands while the conversion reads the clip (ExifTool, its XMP, ffprobe: seconds),
        # before it plans: the clip is not the one it read, so nothing is planned, converted or deleted.
        streams, written = video_frames.streams, []

        def written_meanwhile(tools, path, *args, **kwargs):
            if not written:
                written.append(path)
                with open(self.source, "ab") as handle:
                    handle.write(b"another program's bytes")
            return streams(tools, path, *args, **kwargs)

        with mock.patch.object(video_frames, "streams", side_effect=written_meanwhile):
            result = self.convert(self.source)
        self.assertEqual((0, convert.CHANGED), (result.changed, result.message()))
        self.assertEqual(self.before + b"another program's bytes", self.read_bytes(self.source), "the clip as it is")
        self.assertEqual([], [op for _id, op, _status in self.changes() if op == file_journal.CONVERT], "nothing planned")
        self.assertEqual([], self.leftovers())
        self.assertEqual(paths.key(self.source), paths.key(self.row_of(self.photo_id)[0]), "the row where it was")

    def test_an_mp4_of_its_own_name_changed_while_it_was_converted_is_never_deleted(self):
        source, _photo_id = self.clip("dock.mp4")

        def changed(step):
            if step == "temp verified":
                with open(source, "ab") as handle:
                    handle.write(b"another program's bytes")
        with mock.patch.object(convert, "_reached", side_effect=changed):
            result = self.convert(source)
        self.assertEqual((0, convert.CHANGED), (result.changed, result.message()))
        self.assertTrue(self.read_bytes(source).endswith(b"another program's bytes"), "the changed original kept")
        self.assertEqual([], self.leftovers())

    def test_a_copy_that_could_not_be_removed_is_said_left_never_said_removed(self):
        # Something holds the copy open as the conversion is let go (a virus scanner, a preview), so its removal fails:
        # the refusal says the copy is left, after a sentence that claims no removal of it (#2884). Each way of being
        # let go with its copy in the temp: the original changed meanwhile, the copy not put in its place (the same
        # handle stops the rename), an .mp4 of its own name whose original a player holds.
        def held_at_verified(source, also_source=False, append=False):
            temp = clip_convert.temp_of(clip_convert.target_of(source))
            handles = []
            self.addCleanup(lambda: [handle.close() for handle in handles])

            def hold(step):
                if step != "temp verified":
                    return
                if append:
                    with open(source, "ab") as handle:
                        handle.write(b"another program's bytes")
                handles.append(open(temp, "rb"))
                if also_source:
                    handles.append(open(source, "rb"))
            return temp, hold

        cases = (("changed", "inlet.wmv", convert.CHANGED, {"append": True}),
                 ("not renamed", "estuary.wmv", convert.NOT_RENAMED, {}),
                 ("not deleted", "lagoon.mp4", convert.NOT_DELETED, {"also_source": True}))
        for label, name, sentence, how in cases:
            with self.subTest(label):
                source, _photo_id = self.clip(name)
                temp, hold = held_at_verified(source, **how)
                with mock.patch.object(convert, "_reached", side_effect=hold):
                    result = self.convert(source)
                said = result.message()
                first, _stop, rest = said.partition(". ")
                self.assertEqual(0, result.changed, said)
                self.assertTrue(first.startswith(sentence.split("%s")[0]), said)
                self.assertNotIn("removed", first, "a removal claimed, then denied")
                self.assertRegex(said, r"as it (is|was)\. Its unfinished copy could not be removed just now \(.+\); it is "
                                       r"removed when the change is settled\.$", "two whole sentences")
                self.assertTrue(os.path.exists(temp), "the copy is there, as said")

    def test_a_clip_whose_share_sleeps_through_its_read_is_said_away_and_nothing_is_converted(self):
        """Convert while the clip's share sleeps: its read (the clip reader's, in_place.header_held) does not answer, so it
        is said away, as its packet's read says it, never 'its metadata could not be read'; nothing planned or run."""
        source, _photo_id = self.clip("dock.mp4")
        before = self.read_bytes(source)
        asleep = mock.patch.object(in_place, "header_held", side_effect=in_place.Away("its folder did not answer in 30 s"))
        with asleep, mock.patch.object(clip_convert, "convert", side_effect=AssertionError("ffmpeg ran")):
            result = self.convert(source)
        self.assertEqual((0, convert.AWAY), (result.changed, result.message()))
        self.assertEqual(before, self.read_bytes(source))
        self.assertEqual([], [op for _id, op, _status in self.changes() if op == file_journal.CONVERT], "nothing planned")

    def test_a_share_that_does_not_answer_at_its_converted_name_is_said_away_not_taken(self):
        real, target = shares.stamp_of, clip_convert.target_of(self.source)

        def stamp_of(path, *args, **kwargs):
            return shares.UNANSWERED if paths.same(path, target) else real(path, *args, **kwargs)
        with mock.patch.object(shares, "stamp_of", side_effect=stamp_of), mock.patch.object(clip_convert, "convert") as ffmpeg:
            result = self.convert(self.source)
        self.assertEqual((0, convert.AWAY), (result.changed, result.message()))
        ffmpeg.assert_not_called()
        self.assertEqual(self.before, self.read_bytes(self.source))


class TwoLibrariesHoldingTheFolder(AnOldClipInTheLibrary):
    """A second library holding the folder, its rows recorded as its indexer reads the clips. The two share the files
    alone: the second's journal knows nothing of a conversion the first has under way, nor of one it finished."""

    def setUp(self):
        super().setUp()
        self.other = ViewLibrary(self, "other", home=self.home)

    def held_there(self, path):
        """The id of the second library's row of `path`, recorded as its indexer reads it."""
        (record,) = photo_rows.read_whole([path])
        photo_rows.added(self.other.conn, record["path"])   # the index adds the folder it is given first
        photos.record_indexed(self.other.conn, record["path"], record)
        photo_id = photos.ensure_row(self.other.conn, record["path"])
        self.other.conn.commit()
        return photo_id

    def asked_there_meanwhile(self, source, moment):
        """The first library's conversion of `source`, the second asked to convert it as the first reaches clip_convert's
        `moment` ("convert": its temp claimed and empty; "verified": its copy made, nothing holding the clip open): (the
        first's Result, the second's)."""
        temp, real, seconds = clip_convert.temp_of(clip_convert.target_of(source)), getattr(clip_convert, moment), []

        def meanwhile(*args, **kwargs):
            size = os.path.getsize(temp)
            seconds.append(convert.convert_clip(self.other.library, field_values.opened(), TOOLS, source))
            self.assertEqual(size, os.path.getsize(temp), "the first's temp as it was")
            return real(*args, **kwargs)
        with mock.patch.object(clip_convert, moment, side_effect=meanwhile):
            first = self.convert(source)
        (second,) = seconds
        return first, second

    def test_the_second_asked_to_convert_the_clip_meanwhile_is_refused_and_leaves_the_firsts_copy(self):
        # The second's ffmpeg, refused by the first's temp there, removed it (#2858): the claim refuses it first.
        for n, moment in enumerate(("convert", "verified")):
            with self.subTest(moment):
                source, photo_id = self.clip("quay%d.wmv" % n)
                self.held_there(source)
                first, second = self.asked_there_meanwhile(source, moment)
                self.assertEqual((0, convert.TEMP_TAKEN), (second.changed, second.message()))
                self.assertIsNone(second.details["change"], "its change wrote nothing and is erased (#2974): none to name")
                self.assertEqual(1, first.changed, first.message())
                self.assert_converted(source, photo_id, TITLE)

    def test_the_second_asked_to_convert_a_dated_clip_meanwhile_leaves_the_firsts_copy_holding_its_date(self):
        source, photo_id = self.dated_clip("dock.mp4")
        self.held_there(source)
        first, second = self.asked_there_meanwhile(source, "verified")
        self.assertEqual((0, convert.TEMP_TAKEN), (second.changed, second.message()))
        self.assertEqual(1, first.changed, first.message())
        self.assert_dated(self.assert_converted(source, photo_id, TITLE), XMP_TAKEN, "2018:03:02 09:15:00")

    def test_the_second_finds_the_clip_at_its_mp4_by_the_name_it_kept(self):
        source, photo_id = self.clip("quay.wmv")
        there = self.held_there(source)
        result = self.convert(source)
        self.assertEqual(1, result.changed, result.message())
        target = self.assert_converted(source, photo_id, TITLE)
        with field_values.opened() as fields:
            synced = sync.sync(self.other.library, apply=True, fields=fields, roots=[self.vl.pictures])
        self.assertTrue(synced.ok, synced.message())
        self.assertEqual([(there, paths.key(target))],
                         [(i, paths.key(path)) for i, path in self.other.rows("SELECT id, path FROM photos")],
                         "its one row, with its faces and names, at the MP4")


class AClipHoldingWindowsTags(AnOldClipInTheLibrary):
    """A clip tagged long ago in Windows Photo Gallery: its Tags in the WM/Category of its Xtra (fields.CLIP_CATEGORY),
    which the library never reads as tags (DECISIONS 2026-11-07). Convert and Make smaller carry each into the copy's
    tags, beside the tags it holds, when the tag tree holds it (under a people root, as a person): the rule of the one-time
    move of 2026-11-12; the copy holds no Xtra, and is read back holding what it carries before a renamed original is
    deleted for good. A Windows tag it cannot carry refuses the clip, naming the tag, before anything is planned.

    The live shapes (photo_index, read-only, 2026-11-12): twelve clips still hold Windows Tags, nine of them XMP tags too;
    one an .mp4 of MPEG-4 Part 2 (Convert, under its own name), eleven an H.264 .mov (Make smaller, an .mp4 of another
    name); two all carryable, ten holding a tag the tree does not hold, none a non-person under People."""

    #: The live shapes: (name, the clip's button, its title as made).
    SHAPES = (("dock.mp4", convert.OLD_FORMAT, TITLE), ("harbour.mov", convert.SMALLER, ""))

    def setUp(self):
        super().setUp()
        self.vl.tree(patched.WINDOWS_TAGS[0], face_root="People")   # the base's tree holds Trips/Coast, Harbour, Pier

    def windows_clip(self, name, texts=patched.WINDOWS_TAGS):
        """A clip `name` (an .mp4 of MPEG-4 Part 2, or a large H.264 .mov) given an Xtra holding `texts` as Windows writes
        one, recorded as the indexer reads it, then tagged Trips/Harbour in its XMP through the journal: (its path, its
        id)."""
        path = os.path.join(self.folder, name)
        path = make_mov(path, 0) if name.endswith(".mov") else make_clip(path, TITLE)
        patched.with_windows_tags(path, texts)
        photo_id = self.index(path)[0]
        saved = file_changes.write_fields(self.vl.library, "save", field_values.opened(), [path], list(tagging.KEYWORD_READ),
                                          tagging.keywords_planner(self.vl.library, lambda _p, _h: (["Trips/Harbour"], ())))
        self.assertEqual(1, saved.changed, saved.message())
        self.assertEqual((["Trips/Harbour"], list(texts) or None), patched.windows_tags_read(path))
        return path, photo_id

    def assert_carried(self, source, photo_id, title):
        """The clip converted (a renamed original deleted for good), its Windows Tags in its copy's tags after the one it
        held, and no Windows Tags left."""
        target = self.assert_converted(source, photo_id, title)
        carried = ["Trips/Harbour"] + list(patched.WINDOWS_TAGS)
        self.assertEqual((carried, None), patched.windows_tags_read(target), "its tags in its XMP, no Windows Tags")
        with open(target, "rb") as handle:
            self.assertIsNone(containers.read(handle).xtra, "the copy holds no Xtra")
        self.assertEqual(sorted(carried), sorted(self.row_of(photo_id)[1]), "the row reads them")

    def test_its_windows_tags_the_tree_holds_are_carried_into_its_copys_tags_and_the_copy_holds_no_xtra(self):
        for name, reason, title in self.SHAPES:
            with self.subTest(name):
                source, photo_id = self.windows_clip(name)
                result = self.convert(source, reason=reason)
                self.assertEqual((1, True), (result.changed, result.ok), result.message())
                self.assert_carried(source, photo_id, title)

    def test_a_windows_tag_naming_a_level_of_a_tag_it_holds_is_carried_as_a_read_gives_it_back_and_finishes(self):
        # "Trips" beside its "Trips/Harbour": a read of the copy leaves the level out (vocabulary.extract_tags), so a carry
        # planned to hold it would never read back as carried, and the conversion would never finish.
        source, photo_id = self.windows_clip("harbour.mov", ("Trips", "Trips/Coast"))
        result = self.convert(source, reason=convert.SMALLER)
        self.assertEqual((1, True), (result.changed, result.ok), result.message())
        target = self.assert_converted(source, photo_id, "")
        self.assertEqual(["Trips/Harbour", "Trips/Coast"], self.row_of(photo_id)[1], "the row reads its tags")
        self.assertIsNone(patched.windows_tags_read(target)[1], "no Windows Tags")
        self.assertEqual(["done"], self.converted_states(photo_id))

    def test_convert_of_a_clip_holding_a_windows_tag_it_cannot_carry_is_refused_naming_it_before_anything_is_planned(self):
        self.vl.forget("Trips/Pier")
        self.vl.tree("People/Cousins/Ash Pell", face_root="People")
        for name, texts, cannot in (
                ("pier.mp4", patched.WINDOWS_TAGS, "Trips/Pier"),                      # the ten live: not in the tree
                ("cousins.mp4", ("Trips/Coast", "People/Cousins"), "People/Cousins")):  # under People, no person
            with self.subTest(cannot):
                source, photo_id = self.windows_clip(name, texts)
                before = self.read_bytes(source)
                with mock.patch.object(clip_convert, "convert") as ffmpeg:
                    said = self.ended(self.ask(photo_id, "convert", source))
                ffmpeg.assert_not_called()
                self.assertEqual((False, convert.CANNOT_CARRY % cannot), (said["success"], said["error"]))
                self.assertEqual(before, self.read_bytes(source), "the clip as it was")
                self.assertEqual([], self.vl.rows("SELECT id FROM changes WHERE operation = ?", file_journal.CONVERT))

    def test_killed_before_its_carry_the_settle_carries_its_windows_tags_from_the_journal(self):
        for name, reason, title in self.SHAPES:
            with self.subTest(name):
                source, photo_id = self.windows_clip(name)
                with mock.patch.object(convert, "_reached", side_effect=crash_at("rows followed")):
                    with self.assertRaises(Crash):
                        self.convert(source, reason=reason)
                with mock.patch.object(file_changes, "SCRATCH_STALE", 0):
                    file_changes.settle(self.vl.library, field_values.opened())
                self.assert_carried(source, photo_id, title)

    def test_a_renamed_copy_that_does_not_read_back_holding_its_carry_keeps_the_original_for_the_next_settle(self):
        # A carry that answers ok while the copy holds none of it: the original, the one other holder of its tags, is
        # kept. (An .mp4 converted under its own name has its original deleted before its copy takes the name: what it
        # carries is in the journal's plan until the settle writes it, test_killed_before_its_carry_...)
        source, photo_id = self.windows_clip("harbour.mov")
        before = self.read_bytes(source)
        with mock.patch.object(file_changes, "write_fields", return_value=Result()):
            result = self.convert(source, reason=convert.SMALLER)
        self.assertEqual(0, result.changed, result.message())
        self.assertIn("its tags, title or kept name could not be written into its converted copy", result.message())
        self.assertEqual(before, self.read_bytes(source), "the original kept")
        self.assertEqual(["writing"], self.converted_states(photo_id))
        file_changes.settle(self.vl.library, field_values.opened())
        self.assert_carried(source, photo_id, "")


class AClipHoldingXmpOfOtherPrograms(AnOldClipInTheLibrary):
    """A clip whose XMP other programs wrote (#2938; owner 2026-11-13: every XMP property is kept, those TagPup does not
    use too): its packet carried whole into its converted copy, what the conversion carries written over it. The live
    shapes (test_xmp_packet_edits_what_it_owns: Premiere's packet, 40 live; one grown by many saves, as the 1 over 64 KB
    is; Adobe XMP Core's unwrapped one, 39 live), in a top-level uuid box after moov, appended to an ffmpeg-made clip
    as a save in place appends one. An MPEG-4 Part 2 .mp4, converted under its own name: the conversion that deletes its
    original before its copy is in place. A clip holding none, and an old format (which the box walk does not read, so
    holds none to carry), convert as before: TheConversion."""

    def xmp_clip(self, name, *packets):
        """A clip `name` in the folder with an XMP box after its moov for each of `packets`, recorded as the indexer reads
        it: (its path, its id)."""
        path = make_clip(os.path.join(self.folder, name), TITLE)
        with open(path, "ab") as handle:
            for packet in packets:
                handle.write(patched.xmp_box(packet))
        return path, self.index(path)[0]

    def packet_of(self, path):
        """The packet of the one XMP box of the clip at `path`, read by the box walk alone."""
        with open(path, "rb") as handle:
            (_, box), = containers.read(handle).xmp
            handle.seek(box.payload)
            return handle.read(box.end - box.payload)

    def assert_as_it_was(self, source, photo_id, before):
        self.assertEqual(before, self.read_bytes(source), "the original as it was")
        self.assertEqual([], self.leftovers(), "no temp left")
        self.assertEqual(paths.key(source), paths.key(self.row_of(photo_id)[0]), "the row where it was")

    def test_every_property_its_packet_held_is_in_its_copy_with_what_it_carries_written_over_it(self):
        attribute = re.compile(rb'([\w]+:[\w]+)="([^"]*)"')
        for n, packet in enumerate((corpus.PREMIERE, corpus.premiere(), shapes.BARE)):
            with self.subTest(len(packet)):
                source, photo_id = self.xmp_clip("dock%d.mp4" % n, packet)
                result = self.convert(source)
                self.assertEqual(1, result.changed, result.message())
                target = self.assert_converted(source, photo_id, TITLE)
                copied = self.packet_of(target)
                self.assertEqual([], [pair for pair in dict.fromkeys(attribute.findall(packet))
                                      if b'%s="%s"' % pair not in copied], "every property it held is kept")
                for element in (b"<xmpMM:History>", b"<xmpMM:Pantry>"):
                    self.assertEqual(packet.count(element), copied.count(element))
                self.assertEqual(packet.count(b"stEvt:action="), copied.count(b"stEvt:action="))

    def test_a_clip_whose_xmp_no_patch_reads_is_refused_before_ffmpeg_and_left_as_it_was(self):
        source, photo_id = self.xmp_clip("dock.mp4", corpus.PREMIERE, shapes.BARE)
        before = self.read_bytes(source)
        with mock.patch.object(clip_convert, "convert", side_effect=AssertionError("ffmpeg ran")):
            result = self.convert(source)
        self.assertEqual(0, result.changed)
        # Its read refuses it first (field_values._own_row, clip_fields.row: XMP no patch reads is a box the reader did not read).
        self.assertEqual(convert.UNREADABLE % clip_fields.NO_PACKET, result.message())
        self.assert_as_it_was(source, photo_id, before)
        self.assertEqual([], [op for _id, op, _status in self.changes() if op == file_journal.CONVERT], "nothing planned")

    def test_killed_once_its_copy_holds_the_packet_the_settle_removes_the_copy_and_keeps_the_original(self):
        source, photo_id = self.xmp_clip("dock.mp4", corpus.PREMIERE)
        before = self.read_bytes(source)
        temp, held = clip_convert.temp_of(clip_convert.target_of(source)), []

        def reached(step):
            if step == "temp verified":
                held.append(self.packet_of(temp))
                raise Crash(step)

        with mock.patch.object(convert, "_reached", side_effect=reached):
            with self.assertRaises(Crash):
                self.convert(source)
        self.assertEqual([corpus.PREMIERE], held, "its copy held the original's packet when it was verified")
        self.settled()
        self.assert_as_it_was(source, photo_id, before)
        self.assertEqual([], self.converted_states(photo_id), "taken out of the change")


def make_mov(path, crf, created=CREATED, apple=None):
    """A one-second H.264 and AAC clip that plays at `path`, a .mov (or an .mp4, by its extension), at x264's quality
    `crf`: 0 (lossless, far larger than the conversion's MP4) or 51 (smaller than it); dated as a camera dates it, by its
    container's creation time `created` (CREATED), and `apple` an iPhone's local time with its zone
    ("2018-03-02T09:15:00-0700", its Apple CreationDate, read before the creation time)."""
    container = "mp4" if path.endswith(".mp4") else "mov"
    phone = ["-metadata", "com.apple.quicktime.creationdate=" + apple, "-movflags", "use_metadata_tags"] if apple else []
    return corpus.clip(path, ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25",
                              "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=22050", "-t", "1", "-c:v", "libx264",
                              "-preset", "ultrafast", "-crf", str(crf), "-pix_fmt", "yuv420p", "-c:a", "aac",
                              "-metadata", "creation_time=" + created] + phone + ["-f", container], TOOLS.ffmpeg)


class ThePanelButtons(AnOldClipInTheLibrary):
    """The clip panel's Convert and Make smaller (MP4), by id (POST /api/clip/convert): a batch of one on a thread of the
    server, the request answered at once with its ticket, how it ended read by the ticket (/api/clip/converted)."""

    def mov(self, name, crf, apple=None):
        path = make_mov(os.path.join(self.folder, name), crf, apple=apple)
        return path, self.index(path)[0]

    def held_up(self):
        """clip_convert.convert held until `go` is set (or the conversion is asked to stop), then run: (the patch, go,
        entered)."""
        real, go, entered = clip_convert.convert, threading.Event(), threading.Event()

        def converting(tools, source, temp, *args, **kwargs):
            entered.set()
            while not go.is_set() and not kwargs["stop"].is_set():
                go.wait(0.05)
            return real(tools, source, temp, *args, **kwargs)
        return mock.patch.object(clip_convert, "convert", side_effect=converting), go, entered

    def test_convert_by_id_answers_at_once_and_its_ticket_says_where_the_clip_went(self):
        source, photo_id = self.clip("quay.wmv")
        size = os.path.getsize(source)
        said = self.ended(self.ask(photo_id, "convert", source))
        target = clip_convert.target_of(source)
        self.assertEqual((True, True, paths.key(target)), (said["success"], said["renamed"], paths.key(said["new_path"])))
        self.assertEqual((size, os.path.getsize(target), os.path.getsize(target)),
                         (said["size_before"], said["size_after"], said["size"]), "the sizes and the MP4's stamp")
        self.assert_converted(source, photo_id, TITLE)

    def test_a_large_mov_made_smaller_is_an_mp4_and_the_mov_is_gone_for_good(self):
        source, photo_id = self.mov("harbour.mov", 0)
        said = self.ended(self.ask(photo_id, "shrink", source))
        self.assertTrue(said["success"], said)
        self.assertLess(said["size_after"], said["size_before"])
        target = clip_convert.target_of(source)
        self.assertEqual(("h264", "aac"), tuple(getattr(video_frames.streams(TOOLS, target), k) for k in ("video", "audio")))
        self.assertEqual(paths.key(target), paths.key(self.row_of(photo_id)[0]), "the row followed to the MP4")
        self.assertFalse(os.path.exists(source), "the .mov deleted for good")
        self.assertEqual([], self.leftovers())

    def taken(self, photo_id):
        (taken,), = self.vl.rows("SELECT taken FROM photos WHERE id = ?", photo_id)
        return taken

    def test_a_dated_mov_made_smaller_keeps_its_date_taken_in_the_row_its_xmp_and_every_header(self):
        source, photo_id = self.mov("harbour.mov", 0)
        taken = self.taken(photo_id)
        self.assertTrue(taken, "the .mov is dated by its QuickTime:CreateDate")
        said = self.ended(self.ask(photo_id, "shrink", source))
        self.assertTrue(said["success"], said)
        self.assertFalse(os.path.exists(source), "the .mov deleted for good")
        self.assertEqual(taken, self.taken(photo_id), "the row's Date Taken is the .mov's")
        # Its UTC creation time read as local, written as if UTC (DECISIONS 2026-11-13): ffmpeg's copy of it is cleared.
        self.assert_dated(clip_convert.target_of(source), taken, taken)

    def test_a_converted_clip_takes_its_playable_copy_and_asks_its_makings_to_let_go_again_before_the_delete(self):
        source, photo_id = self.mov("harbour.mov", 0)
        copy = thumbs.copy_path(self.vl.library.playable, photo_id, "xmp.did:5d1f0c3a-7e2b-4c11-9a6e-2f0d8b4c7a91")
        os.makedirs(os.path.dirname(copy))
        with open(copy, "wb") as handle:
            handle.write(b"a copy")
        with mock.patch.object(clip_makings, "stop", wraps=clip_makings.stop) as stopped:
            said = self.ended(self.ask(photo_id, "shrink", source))
        self.assertTrue(said["success"], said)
        self.assertFalse(os.path.exists(copy), "its playable copy went with the clip it was made of")
        self.assertGreaterEqual(stopped.call_count, 2, "asked again before the original is deleted")

    def test_an_iphone_mov_dated_with_its_zone_keeps_the_zone_in_its_xmp_and_its_digits_in_every_header(self):
        source, photo_id = self.mov("harbour.mov", 0, apple="2018-03-02T09:15:00-0700")
        self.assertEqual(XMP_TAKEN, self.taken(photo_id), "dated by its Apple CreationDate")
        said = self.ended(self.ask(photo_id, "shrink", source))
        self.assertTrue(said["success"], said)
        self.assertEqual(XMP_TAKEN, self.taken(photo_id), "the row's Date Taken is the .mov's")
        self.assert_dated(clip_convert.target_of(source), XMP_TAKEN, "2018:03:02 09:15:00")

    def test_an_mp4_dated_in_its_xmp_made_smaller_keeps_that_date_and_its_headers_take_it(self):
        # Its packet, carried whole, holds the date while ffmpeg left every header zero: the carry writes them.
        source, photo_id = self.mov("dock.mp4", 0)
        dated = file_changes.write_fields(self.vl.library, "save", field_values.opened(), [source], ["XMP:DateTimeOriginal"],
                                          lambda _path, _held: file_changes.Plan(after={"XMP:DateTimeOriginal": XMP_TAKEN}))
        self.assertEqual(1, dated.changed, dated.message())
        self.assertEqual(XMP_TAKEN, self.taken(photo_id), "dated by its XMP, read before its QuickTime date")
        said = self.ended(self.ask(photo_id, "shrink", source))
        self.assertTrue(said["success"], said)
        self.assertEqual(XMP_TAKEN, self.taken(photo_id), "the row's Date Taken is the one its XMP held")
        self.assert_dated(source, XMP_TAKEN, "2018:03:02 09:15:00")

    def test_an_old_wmv_is_never_dated_by_its_creation_time(self):
        # A .wmv's ASF creation time is when its file was made, not its Date Taken (DECISIONS 2026-11-09, item 6); TagPup
        # reads nothing else of it (owner, 2026-12-07).
        source = make_clip(os.path.join(self.folder, "quay.wmv"), TITLE, created=CREATED)
        photo_id = self.index(source)[0]
        self.assertIsNone(self.taken(photo_id))
        said = self.ended(self.ask(photo_id, "convert", source))
        self.assertTrue(said["success"], said)
        self.assertIsNone(self.taken(photo_id), "an undated old clip stays undated")
        self.assertEqual({field: [ZERO] for field in fields.CLIP_HEADER_DATES},
                         in_place.header_held(clip_convert.target_of(source))[2].headers, "its headers")

    def test_the_convert_replies_the_page_reads_are_written_for_its_test(self):
        # The panel's button as the page sends it (web/tagpup/media.js): {"id", "mode", "stamp"} (POST /api/clip/convert),
        # then the ticket asked until it ended (GET /api/clip/converted?ticket=). `start`: `started` (its ticket),
        # `stale` (a stamp the clip no longer has: 409, `changed_on_disk`). `end`: `under_way`, `converted` (a .wmv to its
        # MP4, renamed), `not_smaller` (a .mov whose MP4 is no smaller, left as it is), `not_its_plan` (Make smaller asked
        # of a clip that does not play), `original_kept` (converted, its original written by another program after its
        # copy was carried: both kept, the sentence in `original_kept`). The test's home is HOME; each stamp 1 and 1, the
        # ticket 1, each size before 2 and after 1 (after 2 when it was no smaller).
        found = {"start": {}, "end": {}}
        both = lambda reply: {"status": reply.status_code, "reply": reply.get_json()}  # noqa: E731
        source, photo_id = self.clip("quay.wmv")
        found["start"]["stale"] = both(self.ask(photo_id, "convert", source, size=1))
        held, go, entered = self.held_up()
        with held:
            started = self.ask(photo_id, "convert", source)
            self.assertTrue(entered.wait(60), "ffmpeg reached")
            asked = self.client.get("/library/api/clip/converted?ticket=%d" % started.get_json()["ticket"])
            go.set()
            found["end"]["converted"] = {"status": 200, "reply": self.ended(started)}
        found["start"]["started"], found["end"]["under_way"] = both(started), both(asked)
        mov, mov_id = self.mov("harbour.mov", 51)
        found["end"]["not_smaller"] = {"status": 200, "reply": self.ended(self.ask(mov_id, "shrink", mov))}
        old, old_id = self.clip("slipway.wmv")
        found["end"]["not_its_plan"] = {"status": 200, "reply": self.ended(self.ask(old_id, "shrink", old))}
        kept, kept_id = self.clip("breakwater.wmv")

        def rewritten(step):
            if step == "carried":
                with open(kept, "ab") as handle:
                    handle.write(b"another program's bytes")
        with mock.patch.object(convert, "_reached", side_effect=rewritten):
            found["end"]["original_kept"] = {"status": 200, "reply": self.ended(self.ask(kept_id, "convert", kept))}
        self.assertEqual(convert.ORIGINAL_CHANGED, found["end"]["original_kept"]["reply"].get("original_kept"))
        self.assertEqual(({"stale": 409, "started": 200}, [True, False, False], {"done": False}),
                         ({name: each["status"] for name, each in found["start"].items()},
                          [found["end"][name]["reply"]["success"] for name in ("converted", "not_smaller", "not_its_plan")],
                          found["end"]["under_way"]["reply"]))
        for name, each in found["end"].items():
            reply = each["reply"]
            reply.update({key: 1 for key in ("mtime", "size") if key in reply})
            if "size_before" in reply:
                reply.update(size_before=2, size_after=2 if name == "not_smaller" else 1)
        found["start"]["started"]["reply"]["ticket"] = 1
        text = json.dumps(found).replace(json.dumps(self.home.root)[1:-1], "HOME")
        self.assertNotIn(json.dumps(os.path.basename(self.home.root))[1:-1], text, "a path of the test's home left in")
        text = json.dumps(json.loads(text), sort_keys=True, indent=1) + "\n"
        page_fixtures.hold_to(self, CONVERT_REPLIES, text, "tests.test_a_clip_converted", "the clip panel's Convert")

    def test_a_mov_whose_mp4_is_no_smaller_is_left_as_it_is(self):
        source, photo_id = self.mov("harbour.mov", 51)
        before = self.read_bytes(source)
        said = self.ended(self.ask(photo_id, "shrink", source))
        self.assertEqual((False, convert.NOT_SMALLER), (said["success"], said["error"]))
        self.assertGreaterEqual(said["size_after"], said["size_before"])
        self.assertEqual(before, self.read_bytes(source), "the original as it was")
        self.assertFalse(os.path.exists(clip_convert.target_of(source)), "no MP4")
        self.assertEqual([], self.leftovers())
        self.assertEqual(paths.key(source), paths.key(self.row_of(photo_id)[0]))

    def test_a_mode_that_is_not_the_clips_plan_is_refused_before_ffmpeg(self):
        old, old_id = self.clip("quay.wmv")
        mov, mov_id = self.mov("harbour.mov", 0)
        with mock.patch.object(clip_convert, "convert") as ffmpeg:
            for path, photo_id, mode, why in ((old, old_id, "shrink", convert.DOES_NOT_PLAY),
                                              (mov, mov_id, "convert", convert.PLAYS_ALREADY)):
                with self.subTest(mode):
                    before = self.read_bytes(path)
                    said = self.ended(self.ask(photo_id, mode, path))
                    self.assertEqual((False, why), (said["success"], said["error"]))
                    self.assertEqual(before, self.read_bytes(path))
        ffmpeg.assert_not_called()

    def test_a_clip_changed_by_another_program_while_it_converts_is_left_as_that_program_left_it(self):
        source, photo_id = self.clip("quay.wmv")

        def changed(step):
            if step == "temp verified":
                with open(source, "ab") as handle:
                    handle.write(b"another program's bytes")
        with mock.patch.object(convert, "_reached", side_effect=changed):
            said = self.ended(self.ask(photo_id, "convert", source))
        self.assertEqual((False, convert.CHANGED), (said["success"], said["error"]))
        self.assertTrue(self.read_bytes(source).endswith(b"another program's bytes"), "the changed original kept")
        self.assertFalse(os.path.exists(clip_convert.target_of(source)), "no MP4")
        self.assertEqual([], self.leftovers(), "no temp left")
        self.assertEqual(paths.key(source), paths.key(self.row_of(photo_id)[0]), "the row where it was")
        self.assertEqual(["conflict"], self.converted_states(photo_id), "History says it changed")

    def test_a_stale_stamp_is_refused_at_once(self):
        source, photo_id = self.clip("quay.wmv")
        reply = self.ask(photo_id, "convert", source, size=1)
        self.assertEqual(409, reply.status_code)
        self.assertTrue(reply.get_json()["changed_on_disk"])
        self.assertEqual([], [row for row in self.changes() if row[1] == file_journal.CONVERT], "nothing planned")

    def test_a_second_click_is_refused_while_the_first_converts_and_the_strip_lists_it(self):
        source, photo_id = self.clip("quay.wmv")
        held, go, entered = self.held_up()
        with held:
            first = self.ask(photo_id, "convert", source)
            self.assertTrue(entered.wait(60))
            second = self.ask(photo_id, "convert", source)
            strip = self.client.get("/api/activity/batches").get_json()["batches"]
            go.set()
            said = self.ended(first)
        self.assertEqual(409, second.status_code)
        self.assertIn(convert.ASKED_ALREADY, second.get_json()["error"])
        self.assertEqual([(first.get_json()["ticket"], file_journal.CONVERT, "running")],
                         [(row["ticket"], row["operation"], row["state"]) for row in strip])
        self.assertTrue(said["success"], said)
        self.assert_converted(source, photo_id, TITLE)

    def test_cancel_on_its_ticket_stops_ffmpeg_and_leaves_the_original(self):
        source, photo_id = self.clip("quay.wmv")
        before = self.read_bytes(source)
        held, _go, entered = self.held_up()
        with held:
            first = self.ask(photo_id, "convert", source)
            self.assertTrue(entered.wait(60))
            cancel = self.client.post("/api/activity/batches/cancel", json={
                "library": first.get_json()["library"], "ticket": first.get_json()["ticket"]})
            self.assertEqual(200, cancel.status_code, cancel.get_json())
            said = self.ended(first)
        self.assertEqual((False, clip_convert.STOPPED), (said["success"], said["error"]))
        self.assertEqual(before, self.read_bytes(source))
        self.assertEqual([], self.leftovers())
        self.assertFalse(os.path.exists(clip_convert.target_of(source)))

    def test_a_conversion_under_way_keeps_its_ticket_however_many_are_asked_after_it(self):
        # The server keeps the last MOST_KEPT conversions that ended; one still converting is never dropped for them.
        first, first_id = self.clip("quay.wmv")
        second, second_id = self.clip("slipway.wmv")
        go, entered = threading.Event(), threading.Event()

        def converting(library, fields, tools, source, **kwargs):
            if paths.same(source, first) and not go.is_set():
                entered.set()
                go.wait(60)
            result = Result(attempted=1)
            result.refuse("stood in for")
            return result
        with mock.patch.object(convert, "MOST_KEPT", 1), mock.patch.object(convert, "convert_clip", side_effect=converting):
            under_way = self.ask(first_id, "convert", first)
            self.assertTrue(entered.wait(60))
            after_it = self.ask(second_id, "convert", second)
            go.set()
            said = [self.ended(under_way), self.ended(after_it)]
            later = self.ended(self.ask(first_id, "convert", first))
        self.assertEqual([(False, "stood in for")] * 3, [(s["success"], s["error"]) for s in said + [later]])
        asked = [reply.get_json()["ticket"] for reply in (under_way, after_it)]
        self.assertEqual([404, 200], [self.client.get("/library/api/clip/converted?ticket=%d" % ticket).status_code
                                      for ticket in asked], "the oldest that ended dropped once a later one is asked")

    def test_a_bulk_edit_asked_meanwhile_waits_behind_it(self):
        # One batch at a time in a process (batches._line): decided, the strip shows its place.
        source, photo_id = self.clip("quay.wmv")
        held, go, entered = self.held_up()
        bulk_began = threading.Event()

        def bulk():
            with batches.claim(self.vl.library, "bulk tags", 30):
                bulk_began.set()
        with held:
            first = self.ask(photo_id, "convert", source)
            self.assertTrue(entered.wait(60))
            waiter = threading.Thread(target=bulk)
            waiter.start()
            while len(batches.listing(self.vl.library)) < 2:
                waiter.join(0.05)
            line = [(row["operation"], row["state"], row["position"]) for row in batches.listing(self.vl.library)]
            self.assertFalse(bulk_began.is_set(), "the bulk edit began while the conversion ran")
            go.set()
            self.ended(first)
            waiter.join(60)
        self.assertEqual([(file_journal.CONVERT, "running", 0), ("bulk tags", "queued", 1)], line)
        self.assertTrue(bulk_began.is_set())


class AClipNoLibraryHolds(AnOldClipInTheLibrary):
    """Organize of a phone-sync folder before it is indexed (DECISIONS 2026-12-04, A CLIP IS PLAYED AND CONVERTED BY
    PATH): its clip has no row, and is converted by its path (POST /api/clip/convert {"path"}), the change the open
    library's, its file recorded with no photo and settled by its path."""

    held_up = ThePanelButtons.held_up

    def setUp(self):
        super().setUp()
        self.phone = os.path.join(self.home.root, "Phone sync", "Camera")
        os.makedirs(self.phone)

    def phone_mov(self, name="PXL_20261204_101500000.mov", crf=0):
        return make_mov(os.path.join(self.phone, name), crf)

    def ask_by_path(self, path, mode="shrink", spelled=None):
        stamp = photo_actions.file_stamp(path)
        return self.post("clip/convert", {"path": spelled or path, "mode": mode,
                                          "stamp": {"mtime": stamp[0], "size": stamp[1]}})

    def rows_at(self, *wanted):
        return {paths.key(path): photo_id for photo_id, path in self.vl.rows("SELECT id, path FROM photos")
                if paths.key(path) in {paths.key(each) for each in wanted}}

    def converted_files(self):
        """(photo_id, state) of each file of the journal's conversions."""
        return self.vl.rows("SELECT f.photo_id, f.state FROM change_files f JOIN changes c ON c.id = f.change_id"
                            " WHERE c.operation = ?", file_journal.CONVERT)

    def test_made_smaller_by_its_path_it_is_in_history_with_no_photo_and_the_index_finds_it_at_its_mp4(self):
        source = self.phone_mov()
        said = self.ended(self.ask_by_path(source))
        target = clip_convert.target_of(source)
        self.assertEqual((True, True, paths.key(target)), (said["success"], said["renamed"], paths.key(said["new_path"])))
        self.assertLess(said["size_after"], said["size_before"])
        self.assertEqual(said["size_after"], os.path.getsize(target), "the size of its copy, which has no row")
        self.assertFalse(os.path.exists(source), "the .mov deleted for good")
        self.assertEqual([], self.leftovers())
        self.assertEqual({}, self.rows_at(source, target), "no row written of a folder the library does not hold")
        self.assertEqual([(None, "done")], self.converted_files(), "the journal's file, with no photo")
        listed = [entry for entry in self.client.get("/library/api/history").get_json()["changes"]
                  if entry["operation"] == file_journal.CONVERT]
        self.assertEqual([{"done": 1}], [entry["files"] for entry in listed], "History lists it")
        self.assertIn("not undone", listed[0]["why_not"], "never undone: the original is deleted")
        # Added and indexed afterwards: the index finds the MP4, holding the name the clip had.
        (photo_id,) = self.index(target)
        self.assertEqual({paths.key(target): photo_id}, self.rows_at(source, target))
        self.assertEqual([os.path.basename(source)], fields.field_values(
            self.held(target, fields.PRESERVED_NAME).get(fields.PRESERVED_NAME)))

    def test_one_clip_spelled_two_ways_is_converted_once(self):
        source = self.phone_mov()
        held, go, entered = self.held_up()
        with held:
            first = self.ask_by_path(source)
            self.assertTrue(entered.wait(60))
            second = self.ask_by_path(source, spelled=source.replace(os.sep, "/").upper())
            go.set()
            said = self.ended(first)
        self.assertEqual((409, True), (second.status_code, convert.ASKED_ALREADY in second.get_json()["error"]))
        self.assertTrue(said["success"], said)

    def queued(self, *folders):
        """A real job of the library's index queue for `folders`, running and held so until the test lets it go: (the queue,
        the Event that lets it go)."""
        queue = self.client.application.config["RUNTIME"].index_queues.of(self.vl.library)
        go, running = threading.Event(), threading.Event()
        self.addCleanup(queue.wait)
        self.addCleanup(go.set)

        def index(folder, report):
            running.set()
            return go.wait(60) and Result(changed=0)
        queue.start(list(folders), index)
        self.assertTrue(running.wait(60), "the queue's thread took the job")   # until then the folder only waits
        return queue, go

    def asked(self, how, source, photo_id):
        return self.ask_by_path(source, mode="convert") if how == "path" else self.ask(photo_id, "convert", source)

    def test_while_its_folder_is_indexed_it_is_refused_and_nothing_is_planned(self):
        # By its path (a folder the library does not hold) and by its id, each as the queue holds the folder: the job of
        # the folder, or of the folder above it, running; or of the folder, waiting behind another.
        elsewhere = os.path.join(self.home.root, "Elsewhere")
        os.makedirs(elsewhere)
        by_id, photo_id = self.clip("quay.wmv")
        for how, source, folder in (("path", self.phone_mov(), self.phone), ("id", by_id, self.folder)):
            for what, folders in (("the folder", [folder]), ("the folder above it", [os.path.dirname(folder)]),
                                  ("the folder, waiting", [elsewhere, folder])):
                with self.subTest("%s, %s" % (how, what)):
                    queue, go = self.queued(*folders)
                    reply = self.asked(how, source, photo_id)
                    went = "queued" if "waiting" in what else "running"
                    self.assertEqual((409, "The video was not converted: %s." % convert.INDEXED_NOW[went]),
                                     (reply.status_code, reply.get_json()["error"]))
                    go.set()
                    queue.wait()
        self.assertEqual([], self.converted_files(), "nothing planned")
        self.assertTrue(os.path.exists(by_id))

    def test_a_copy_whose_share_does_not_answer_is_reported_with_no_size_not_a_made_up_one(self):
        # What the page leaves the size out for (clip-convert.js): a write reports what it knows.
        target = clip_convert.target_of(self.phone_mov())
        with mock.patch.object(convert.shares, "stamp_of", return_value=convert.shares.UNANSWERED):
            self.assertIsNone(convert._size_recorded(self.vl.library, target))

    def test_a_job_of_a_folder_below_the_clips_does_not_refuse_it(self):
        below = os.path.join(self.phone, "Trip")
        os.makedirs(below)
        source = self.phone_mov()
        queue, go = self.queued(below)
        self.assertIsNone(queue.covering(self.phone))
        reply = self.ask_by_path(source)
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertTrue(self.ended(reply)["success"])
        go.set()

    def test_killed_at_each_step_it_is_finished_by_the_settle_by_its_path(self):
        for n, step in enumerate(("renamed", "rows followed", "carried", "original deleted")):
            with self.subTest(step):
                source = self.phone_mov("PXL_2026120%d_101500000.mov" % n)
                with mock.patch.object(convert, "_reached", side_effect=crash_at(step)):
                    with self.assertRaises(Crash):
                        self.convert(source, reason=convert.SMALLER)
                self.settled()
                self.assertFalse(os.path.exists(source), "the original deleted")
                self.assertEqual(("h264", "aac"), tuple(getattr(video_frames.streams(TOOLS, clip_convert.target_of(source)), k)
                                                        for k in ("video", "audio")))
                self.assertEqual([], self.leftovers())
        self.assertEqual([(None, "done")] * 4, self.converted_files())
        self.assertEqual([(0,)], self.vl.rows("SELECT COUNT(*) FROM photos"), "no row written")

    def indexed_at(self, moment, path_of):
        """The clip converted by its path, its folder added and indexed as the conversion reaches `moment` (a step of
        convert.STEPS): the index reads the file `path_of(source)` then. (the Result, the clip's path)."""
        source = self.phone_mov()

        def indexed(step):
            if step == moment:
                self.index(path_of(source))
        with mock.patch.object(convert, "_reached", side_effect=indexed):
            return self.convert(source, reason=convert.SMALLER), source

    def test_its_folder_indexed_while_it_converts_its_new_row_follows_it_to_its_mp4(self):
        # The original indexed as its copy is made: that row is moved to the MP4, as a held clip's is.
        result, source = self.indexed_at("temp verified", lambda source: source)
        self.assertEqual(1, result.changed, result.message())
        target = clip_convert.target_of(source)
        self.assertEqual([paths.key(target)], list(self.rows_at(source, target)), "the row at the MP4")
        self.assertEqual([(None, "done")], self.converted_files(), "planned with no photo, finished")

    def test_its_copy_indexed_once_in_place_is_followed_not_a_row_there(self):
        result, source = self.indexed_at("renamed", clip_convert.target_of)
        self.assertEqual(1, result.changed, result.message())
        self.assertEqual([paths.key(clip_convert.target_of(source))], list(self.rows_at(source, clip_convert.target_of(source))))
        self.assertFalse(os.path.exists(source), "the original deleted")

    def test_a_clip_being_deleted_or_gone_is_refused_before_anything_is_planned(self):
        source = self.phone_mov()
        with recycle_bin._deleting(paths.key(source)):
            deleting = self.ask_by_path(source)
        stamp = photo_actions.file_stamp(source)
        os.remove(source)
        gone = self.post("clip/convert", {"path": source, "mode": "shrink", "stamp": {"mtime": stamp[0], "size": stamp[1]}})
        self.assertEqual([409, 404], [deleting.status_code, gone.status_code])
        self.assertEqual([], self.converted_files())


#: The camera boxes of the owner's clips, captured read-only 2026-12-23 from copies of four photo_index clips (each
#: moov's children and udta's in order, with sizes; the keys' names; no value, no picture): a Pixel 8a's .mp4 (moov
#: last: mvhd, udta[(c)xyz 29, meta mdir 109, free 257], meta mdta[hdlr, keys capture.fps/model/manufacturer, ilst], a
#: video, a sound and a metadata track), an iPad's .mov (moov last: mvhd, its sound track, its video track holding a meta
#: of Apple keys, udta[(c)mak, (c)swr, (c)day, (c)mod, meta mdir, free 133], meta mdta[make, creationdate, software,
#: model]) and a Canon EOS's .mov (moov FIRST: udta[CNCV 38, CNDM 12, CNTH 65,552, meta mdir, free 193], meta mdta[make,
#: model, rating.user, free 1,784 inside it], mvhd, three tracks, free 28,254). The values are fictional; a metadata or
#: timecode track ffmpeg does not convert is left out.
HERE, THERE = boxes.HERE, boxes.THERE
FICTIONAL_LENS = "Wrenfield back camera 4.2mm f/1.8"


def _udta_text(kind, text):
    """A udta text item ((c)mak, (c)xyz): its length, a language of 0 (the default), the text."""
    raw = text.encode("utf-8")
    return boxes.box(kind, struct.pack(">HH", len(raw), 0) + raw)


def _keys(*pairs, plain=False, room=0):
    """moov/meta of an mdta handler: `pairs` its keys and values, each in Apple's eng-US, or the default language when
    `plain`; `room`, a free box of that size inside it, as Canon's holds."""
    keys = boxes.full("keys", struct.pack(">I", len(pairs)) + b"".join(boxes.box("mdta", name.encode("ascii"))
                                                                     for name, _ in pairs))
    items = b"".join(boxes.box(struct.pack(">I", at + 1), boxes.data(value) if plain else
                               boxes.data(value, boxes.US, boxes.ENG)) for at, (_, value) in enumerate(pairs))
    return boxes.box("meta", boxes.hdlr(b"mdta") + keys + boxes.box("ilst", items)
                     + (boxes.box("free", bytes(room - 8)) if room else b""))


def _cnth(size):
    """Canon's CNTH of `size` bytes: its CNDA's thumbnail JPEG (its EXIF the fictional camera's), zeros after it."""
    cnda = boxes.box("CNDA", boxes.thumbnail())
    return boxes.box("CNTH", cnda + bytes(size - 8 - len(cnda)))


def _chunks_moved(track, by):
    """A track of ffmpeg's (bytes) whose one stco's chunk offsets are moved `by` bytes: its media moved after a moov
    grown in front of it."""
    at = track.index(b"stco") + 8
    count = struct.unpack(">I", track[at:at + 4])[0]
    entries = struct.unpack(">%dI" % count, track[at + 4:at + 4 + 4 * count])
    return track[:at + 4] + struct.pack(">%dI" % count, *(entry + by for entry in entries)) + track[at + 4 + 4 * count:]


def reshaped(path, order, udta, video_meta=b""):
    """The clip at `path` (ffmpeg's: its moov last, or first) with its moov's children laid in `order` -- "vide" and
    "soun" its tracks, another type ffmpeg's child of it, bytes put in -- and its udta holding ffmpeg's children then
    `udta` (bytes); its video track ends with `video_meta` (bytes: a track's meta, as an iPad's holds its lens). A moov
    first ends with a free box, as a Canon's does, and its tracks' chunk offsets move by what it grew."""
    with open(path, "rb") as handle:
        whole = handle.read()
        layout = containers.read(handle)
    moov = layout.moov
    kids = {}
    for child in moov.children:
        kids.setdefault(child.type, []).append(whole[child.offset:child.end])
    tracks = {b"soun" in raw[:400] and "soun" or "vide": raw for raw in kids["trak"]}
    tracks["vide"] = boxes.box("trak", tracks["vide"][8:] + video_meta)
    first = moov.offset < layout.of_type("mdat")[0].offset

    def laid(by):
        content = b""
        for part in order:
            if part in ("vide", "soun"):
                content += _chunks_moved(tracks[part], by)
            elif part == "udta":
                content += boxes.box("udta", kids["udta"][0][8:] + udta)
            elif isinstance(part, str):
                content += kids[part][0]
            else:
                content += part
        return boxes.box("moov", content + (boxes.box("free", bytes(28246)) if first else b""))
    new = laid(0)
    if first:
        new = laid(len(new) - moov.size)
    whole = whole[:moov.offset] + new + whole[moov.end:]
    with open(path, "wb") as handle:
        handle.write(whole)
    return path


def captured_moov(capture):
    """What `reshaped` lays of a class's capture (tests/clip_layouts.py): (its moov's children in its order -- "mvhd",
    "vide" and "soun" for its picture's and its sound's tracks, "udta", each other captured box's bytes --, its udta's
    captured children, the captured meta of its video track). Not laid, as clip_carry carries none of them: an item list's
    meta (the corpus clip's own holds its title), an Xtra (its Windows Tags are carried as tags: AClipHoldingWindowsTags),
    free space, a track's boxes but its meta, a track of neither picture nor sound (frame data), and the boxes outside
    its moov (its XMP is carried as a packet: AClipHoldingXmpOfOtherPrograms)."""
    order, udta, video_meta, where, handler = [], b"", b"", [], None
    for box in capture["boxes"]:
        where[box["depth"]:] = [box["type"]]
        raw = None if box["spans"] is None else clip_layouts.captured(box)
        if where[0] != "moov" or len(where) == 1:
            continue
        if where[1] == "trak":
            if where[2:] == ["mdia", "hdlr"]:
                handler = raw[16:20]   # an MP4 hdlr and a QuickTime one (after its "mhlr") alike
                if handler in (b"vide", b"soun"):
                    order.append(handler.decode("ascii"))
            elif where[2:] == ["meta"] and handler == b"vide":
                video_meta += raw
        elif len(where) == 2 and box["type"] != "udta":
            if box["type"] == "mvhd":
                order.append("mvhd")
            elif raw is not None:
                order.append(raw)
        elif len(where) == 2:
            order.append("udta")
        elif len(where) == 3 and raw is not None and box["type"] not in ("meta", containers.XTRA):
            udta += raw
    return order, udta, video_meta


class ACameraClipConvertedKeepsItsCamera(AnOldClipInTheLibrary):
    """Convert and Make smaller carry the original's camera, lens and location boxes into the copy that replaces it
    (docs/plans/conversion-keeps-camera-metadata.md, CK1; #5708): every camera field read back from the copy by TagPup
    and by ExifTool, the row's camera kept; its moov first, it plays; its tags and title still carried."""

    def made(self, name, video, crf, first=False):
        """A clip `name` that plays, of picture `video` (libx264 or libx265, `crf` 0: lossless, larger than its MP4), its
        moov last, or `first`."""
        path = os.path.join(self.folder, name)
        codec = ["-c:v", video] + (["-x265-params", "log-level=error:lossless=1", "-tag:v", "hvc1"] if video == "libx265"
                                   else ["-preset", "ultrafast", "-crf", str(crf)])
        corpus.clip(path, ["-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-f", "lavfi",
                           "-i", "sine=frequency=440:sample_rate=22050", "-t", "1"] + codec
                    + ["-pix_fmt", "yuv420p", "-c:a", "aac", "-metadata", "title=" + TITLE]
                    + (["-movflags", "+faststart"] if first else []) + ["-f", "mov" if name.endswith(".mov") else "mp4"], TOOLS.ffmpeg)
        return path

    def pixel(self, name, keys_location=None):
        """The Pixel's shape: (c)xyz HERE in udta, its Android keys after udta; `keys_location`, a location in its keys
        too, in the default language (the last copy answers, clip_fields)."""
        pairs = [("com.android.capture.fps", "30.0"), ("com.android.model", "Wrenfield W8"),
                 ("com.android.manufacturer", "Wrenfield")]
        pairs += [("com.apple.quicktime.location.ISO6709", keys_location)] if keys_location else []
        return reshaped(self.made(name, "libx265", 0), ["mvhd", "udta", _keys(*pairs, plain=True), "vide", "soun"],
                        _udta_text("\xa9xyz", HERE) + boxes.box("free", bytes(249)))

    def ipad(self, name, location=None):
        """The iPad's shape: its sound track first, the video track's meta (a lens), udta's (c)mak/(c)swr/(c)day/(c)mod
        then its Apple keys after udta; `location`, a location in those keys, as a phone's clip holds."""
        lens = _keys(("com.apple.quicktime.camera.identifier", "Back"),
                     ("com.apple.quicktime.camera.lens_model", FICTIONAL_LENS))
        udta = b"".join(_udta_text(kind, text) for kind, text in (("\xa9mak", "Wrenfield"), ("\xa9swr", "17.2"),
                        ("\xa9day", "2019-05-04T10:00:00-0700"), ("\xa9mod", "Wrenfield Tab 9")))
        keys = _keys(("com.apple.quicktime.make", "Wrenfield"), ("com.apple.quicktime.creationdate", "2019-05-04T10:00:00-0700"),
                     ("com.apple.quicktime.software", "17.2"), ("com.apple.quicktime.model", "Wrenfield Tab 9"),
                     *([("com.apple.quicktime.location.ISO6709", location)] if location else []))
        return reshaped(self.made(name, "libx264", 0), ["mvhd", "soun", "vide", "udta", keys],
                        udta + boxes.box("free", bytes(125)), video_meta=lens)

    def canon(self, name, cnth=65552):
        """The Canon's shape: moov first, udta[CNCV, CNDM, CNTH of `cnth` bytes] first in moov, its keys holding a free
        box, then mvhd and the tracks, a free box at its end."""
        keys = _keys(("com.apple.quicktime.make", "Kestrel Optics"), ("com.apple.quicktime.model", "Kestrel K-20 Mark II"),
                     ("com.apple.quicktime.rating.user", "0"), room=1784)
        udta = boxes.box("CNCV", b"KestrelMovie0001".ljust(30, b"\0")) + boxes.box("CNDM", bytes(4)) + _cnth(cnth)
        path = self.made(name, "libx264", 0, first=True)
        return reshaped(path, ["udta", keys, "mvhd", "vide", "soun"], udta + boxes.box("free", bytes(185)))

    def camera_of(self, path):
        return field_values.camera_held(self.held(path, *clip_fields.CAMERA_READ))

    def made_smaller(self, source, expected):
        """`source` tagged and made smaller: its copy holds the camera fields `expected` (and every other the original
        held) as TagPup and ExifTool read them, its moov first, its tag and title; its row keeps its camera. The copy."""
        photo_id = self.index(source)[0]
        saved = file_changes.write_fields(self.vl.library, "save", field_values.opened(), [source], list(tagging.KEYWORD_READ),
                                          tagging.keywords_planner(self.vl.library, lambda _p, _h: (["Trips/Coast"], ())))
        self.assertEqual(1, saved.changed, saved.message())
        before = self.camera_of(source)
        self.assertEqual(expected, {field: values for field, values in before.items() if values}, "the fixture's camera")
        (camera,), = self.vl.rows("SELECT camera FROM photos WHERE id = ?", photo_id)
        self.assertTrue(camera, "the row names its camera")
        result = self.convert(source, reason=convert.SMALLER)
        self.assertEqual(1, result.changed, result.message())
        target = self.assert_converted(source, photo_id, TITLE)
        self.assertEqual(before, self.camera_of(target), "TagPup reads the original's camera from its copy")
        theirs = exiftool_read([target], list(expected))[paths.key(target)]
        self.assertEqual({field: values for field, values in expected.items()},
                         {field: fields.field_values(theirs.get(fields.read_key(field))) for field in expected},
                         "ExifTool reads it too")
        with open(target, "rb") as handle:
            kinds = [box.type for box in containers.read(handle).boxes]
        self.assertLess(kinds.index("moov"), kinds.index("mdat"), "its moov first: it plays over a share at once")
        self.assertEqual([(camera,)], self.vl.rows("SELECT camera FROM photos WHERE id = ?", photo_id), "the row's camera")
        self.assertIn("Trips/Coast", self.row_of(photo_id)[1], "its tag carried")
        return target

    def test_a_pixel_hevc_clip_made_smaller_keeps_its_android_keys_and_its_location(self):
        lat, lon = "47.6062", "-122.3321"
        self.made_smaller(self.pixel("trail.mp4"), {"QuickTime:AndroidMake": ["Wrenfield"],
                                                    "QuickTime:AndroidModel": ["Wrenfield W8"],
                                                    "Composite:GPSLatitude": [lat], "Composite:GPSLongitude": [lon]})

    def test_a_phone_clip_holding_its_location_in_udta_and_in_keys_reads_back_the_one_its_original_answers(self):
        target = self.made_smaller(self.pixel("ridge.mp4", keys_location=THERE), {
            "QuickTime:AndroidMake": ["Wrenfield"], "QuickTime:AndroidModel": ["Wrenfield W8"],
            "Composite:GPSLatitude": ["40.7128"], "Composite:GPSLongitude": ["-74.006"]})
        self.assertTrue(target.endswith(".mp4"))

    def test_an_ipad_mov_made_smaller_keeps_its_apple_keys_its_udta_camera_and_its_lens(self):
        self.made_smaller(self.ipad("lagoon.mov"), {"QuickTime:Make": ["Wrenfield"], "QuickTime:Model": ["Wrenfield Tab 9"],
                                                     "QuickTime:LensModel": [FICTIONAL_LENS],
                                                     "QuickTime:CreationDate": ["2019:05:04 10:00:00-07:00"]})

    def test_a_canon_mov_made_smaller_keeps_its_cnth_exif_even_one_of_a_megabyte(self):
        expected = {"QuickTime:Make": ["Kestrel Optics"], "QuickTime:Model": ["Kestrel K-20 Mark II"],
                    "EXIF:Make": ["Kestrel Optics"], "EXIF:Model": ["Kestrel K-20 Mark II"],
                    "EXIF:LensMake": ["Kestrel Optics"], "EXIF:LensModel": ["KO 18-55mm f/3.5"], "EXIF:Rating": ["4"],
                    "EXIF:DateTimeOriginal": ["2019:06:01 12:00:00"], "EXIF:CreateDate": ["2019:06:01 12:00:05"]}
        for name, size in (("eos-quay.mov", 65552), ("eos-quay-large.mov", 1048531)):
            with self.subTest(name):
                self.made_smaller(self.canon(name, size), expected)

    def test_stopped_mid_shift_leaves_no_temp_and_the_original_as_it_was(self):
        source = self.ipad("cove.mov")
        photo_id = self.index(source)[0]
        before = self.read_bytes(source)
        stop, real = threading.Event(), clip_convert._moved_on

        def moving(handle, at, count, shift):
            real(handle, at, count, shift)
            stop.set()   # Cancel, or an update's drain, while the media moves
        with mock.patch.object(clip_convert, "CHUNK", 4096), mock.patch.object(clip_convert, "_moved_on", moving):
            result = self.convert(source, reason=convert.SMALLER, stop=stop)
        self.assertEqual(0, result.changed)
        self.assertIn(clip_convert.STOPPED, result.message())
        self.assertEqual([], self.leftovers(), "no temp left")
        self.assertEqual(before, self.read_bytes(source), "the original as it was")
        self.assertEqual(paths.key(source), paths.key(self.row_of(photo_id)[0]))

    def test_a_share_that_stops_answering_mid_shift_is_said_and_leaves_the_original(self):
        source = self.ipad("cove.mov")
        before, real, calls = self.read_bytes(source), shares.bounded, []

        def bounded(location, call, seconds, *args, **kwargs):
            if seconds == clip_convert.CHUNK_SECONDS:
                calls.append(1)
                if len(calls) == 4:
                    return "away", None
            return real(location, call, seconds, *args, **kwargs)
        with mock.patch.object(clip_convert, "CHUNK", 4096), mock.patch.object(shares, "bounded", bounded):
            result = self.convert(source, reason=convert.SMALLER)
        self.assertEqual(0, result.changed)
        self.assertIn(clip_convert.NOT_CARRIED % "the share did not answer", result.message())
        self.assertEqual(before, self.read_bytes(source), "the original as it was")

    #: The camera fields of each clip of the scenario as TagPup reads them (clip_fields.CAMERA_READ) -- a class of
    #: tests/fixtures/clip_layouts.json by its name, or a shape the census's captures lack: the iPad's (a lens in its video
    #: track's meta), that with a location in its keys, and the Canon's with its lens in CNTH --, and those its udta's items
    #: answer: what its copy loses when it carries none of its boxes, or none of its udta's.
    #: A class holding no camera field loses none.
    GPS = ("Composite:GPSLatitude", "Composite:GPSLongitude")
    EXIF = ("EXIF:Make", "EXIF:Model", "EXIF:DateTimeOriginal", "EXIF:CreateDate")
    CAMERAS = {
        "mp4, Adobe (c)TIM, moov first": ((), ()),
        "mp4, Android keys, moov first": (GPS, GPS),
        "mp4, Android keys, moov last": (("QuickTime:AndroidMake", "QuickTime:AndroidModel") + GPS, GPS),
        "mp4, CNTH in moov/uuid, moov first": (("QuickTime:Make", "QuickTime:Model") + EXIF,
                                               ("QuickTime:Make", "QuickTime:Model")),
        "mp4, no camera box, moov first": ((), ()),
        "mp4, no camera box, moov last": ((), ()),
        "qt, Apple keys, moov last": (("QuickTime:Make", "QuickTime:Model", "QuickTime:CreationDate"), ("QuickTime:Model",)),
        "qt, CNTH, moov first": (("QuickTime:Make", "QuickTime:Model") + EXIF, EXIF),
        "qt, MVTG, moov first": (EXIF, EXIF),
        "qt, no camera box, moov first": ((), ()),
        "qt, no camera box, moov last": ((), ()),
        "qt, other keys, moov last": ((), ()),
        "an iPad's lens": (("QuickTime:Make", "QuickTime:Model", "QuickTime:LensModel", "QuickTime:CreationDate"), ()),
        "Apple keys, a lens and a location": (("QuickTime:Make", "QuickTime:Model", "QuickTime:LensModel",
                                               "QuickTime:CreationDate") + GPS, ()),
        "a Canon's lens": (("QuickTime:Make", "QuickTime:Model") + clip_fields.CAMERA_EXIF, clip_fields.CAMERA_EXIF),
    }

    def of_class(self, number, name, capture):
        """The clip of the class `name` of the libraries' clips, the `number`th: the corpus's, a .mov of a QuickTime
        class and an .mp4 of the others, its moov first or last as the class's is, its captured boxes laid in its moov
        (captured_moov)."""
        clip = self.made("class %02d%s" % (number, ".mov" if name.startswith("qt") else ".mp4"), "libx264", 0,
                         first=name.endswith("moov first"))
        order, udta, video_meta = captured_moov(capture)
        return reshaped(clip, order, udta, video_meta=video_meta)

    def test_a_clip_of_each_camera_made_smaller_is_kept_while_its_copy_lacks_a_camera_field_and_replaced_once_it_holds_each(self):
        """The owner makes clips smaller, one of each of the 12 classes of the 2026-12-06 census (tests/clip_layouts.py),
        and of the lens and location records its captures lack (an iPad's, a phone's, a Canon's): a copy that lost what a
        box of its original held -- ffmpeg's copy alone, the carry off (#5708), or the carry leaving its udta's items out -- keeps its original as it was, said with the fields it
        lost (clip_convert.verified), no temp left; the same clip, nothing lost, is replaced, and TagPup and ExifTool
        read its copy's camera as its original's. A class holding no camera field has nothing to lose: replaced."""
        real = clip_convert.convert

        def uncarried(*args, carry=None, **kwargs):
            return real(*args, **kwargs)
        made = [(name, lambda number=number, name=name, capture=capture: self.of_class(number, name, capture))
                for number, (name, capture) in enumerate(sorted(clip_layouts.classes().items()))]
        made.append(("an iPad's lens", lambda: self.ipad("lens.mov")))
        made.append(("Apple keys, a lens and a location", lambda: self.ipad("phone.mov", location=HERE)))
        made.append(("a Canon's lens", lambda: self.canon("eos-quay.mov")))
        self.assertEqual(sorted(self.CAMERAS), sorted(name for name, _ in made), "every class of the census, and the lenses")
        for name, make in made:
            held, in_udta = self.CAMERAS[name]
            with self.subTest(name):
                source = make()
                photo_id = self.index(source)[0]
                record, before = self.camera_of(source), self.read_bytes(source)
                self.assertEqual(sorted(held), sorted(field for field, values in record.items() if values), "its camera")
                with open(source, "rb") as handle:
                    udta = {child.type for box in containers.read(handle).moov.children if box.type == "udta"
                            for child in box.children}
                theirs = exiftool_read([source], clip_fields.CAMERA_READ)[paths.key(source)]
                for lost, losing in ((held, mock.patch.object(clip_convert, "convert", uncarried)),
                                     (in_udta, mock.patch.object(clip_carry, "_UDTA_LEFT", clip_carry._UDTA_LEFT | udta))):
                    if not lost:
                        continue
                    with losing:
                        result = self.convert(source, reason=convert.SMALLER)
                    self.assertEqual(0, result.changed, result.message())
                    self.assertIn(clip_convert.NOT_ITS_CAMERA % ", ".join(field for field in clip_fields.CAMERA_READ
                                                                          if field in lost), result.message())
                    self.assertEqual(before, self.read_bytes(source), "the original as it was")
                    self.assertEqual([], self.leftovers())
                result = self.convert(source, reason=convert.SMALLER)
                self.assertEqual(1, result.changed, result.message())
                target = self.assert_converted(source, photo_id, TITLE)
                self.assertEqual(record, self.camera_of(target), "TagPup reads its original's camera from its copy")
                copied = exiftool_read([target], clip_fields.CAMERA_READ)[paths.key(target)]
                self.assertEqual({field: fields.field_values(theirs.get(fields.read_key(field)))
                                  for field in clip_fields.CAMERA_READ},
                                 {field: fields.field_values(copied.get(fields.read_key(field)))
                                  for field in clip_fields.CAMERA_READ}, "ExifTool reads its original's camera from it too")

    def test_a_conversion_reads_its_copys_camera_with_its_own_fields(self):
        """One Fields an operation: the copy's camera is read back, in its check, by the Fields the conversion was given."""
        source, real = self.ipad("cove.mov"), clip_convert.verified

        def checked(*args, **kwargs):
            with mock.patch.object(field_values, "opened", side_effect=AssertionError("a second Fields opened")):
                return real(*args, **kwargs)
        with mock.patch.object(clip_convert, "verified", checked):
            result = self.convert(source, reason=convert.SMALLER)
        self.assertEqual(1, result.changed, result.message())

    def test_a_share_that_stops_answering_while_the_copys_camera_is_read_back_is_away(self):
        """A share asleep during the check is AWAY, as every other away of a conversion, not "unreadable camera
        details"; the original as it was, no temp left."""
        source = self.ipad("cove.mov")
        before = self.read_bytes(source)
        with mock.patch.object(field_values, "camera_given",
                               side_effect=field_values.NotAnswered("its folder did not answer the read in 5 s")):
            result = self.convert(source, reason=convert.SMALLER)
        self.assertEqual(0, result.changed)
        self.assertIn(convert.AWAY, result.message())
        self.assertEqual(before, self.read_bytes(source), "the original as it was")
        self.assertEqual([], self.leftovers())

    def test_a_playable_copy_carries_nothing_and_is_made_as_before(self):
        args = clip_convert.arguments(TOOLS, [], "a.mov", "a.mp4.tagpup-convert", "aac")
        self.assertIn("+faststart", args)
        self.assertNotIn("-map_chapters", args)
        carrying = clip_convert.arguments(TOOLS, [], "a.mov", "a.mp4.tagpup-convert", "aac", carry=True)
        self.assertNotIn("+faststart", carrying)
        self.assertEqual(["location=", "-1"], [carrying[carrying.index("-metadata", carrying.index("creation_time=")) + 1],
                                               carrying[carrying.index("-map_chapters") + 1]])


def _table_track(handler, kind, entries):
    """A track whose media's handler is `handler` and whose chunk table `kind` (stco, co64) holds `entries`."""
    width = "Q" if kind == "co64" else "I"
    table = boxes.full(kind, struct.pack(">I%d%s" % (len(entries), width), len(entries), *entries))
    stbl = boxes.box("stbl", boxes.full("stsd", bytes(4)) + table)
    return boxes.box("trak", boxes.full("tkhd", bytes(80)) + boxes.box("mdia", boxes.full("mdhd", bytes(20))
                     + boxes.hdlr(handler) + boxes.box("minf", boxes.box("dinf", b"") + stbl)))


class TheCarriedMoov(unittest.TestCase):
    """clip_carry's moov on synthetic copies: a copy just under 4 GiB whose shifted chunk offsets pass it (never a 4 GB
    file: its mdat a sparse read)."""

    def layout(self, head, body, moov):
        sparse = boxes._Sparse(head, body, moov)
        return containers.read(sparse)

    def test_an_stco_shifted_past_4_gib_becomes_a_co64_and_the_shift_holds(self):
        head = boxes.box("ftyp", b"isom\0\0\x02\0isomiso2avc1mp41") + boxes.box("free")
        body = (4 << 30) - 4096
        mdat = struct.pack(">I", 1) + b"mdat" + struct.pack(">Q", 16 + body)
        near = 0xFFFFFFFF - 100          # a chunk 100 bytes short of 4 GiB: past it once moved
        moov = boxes.box("moov", boxes.mvhd() + _table_track(b"vide", "stco", [len(head) + 16, near])
                         + _table_track(b"soun", "stco", [len(head) + 32]) + boxes.box("udta", boxes.titled(TITLE)))
        copy = self.layout(head + mdat, body, moov)
        original_moov = boxes.box("moov", boxes.mvhd() + _table_track(b"vide", "stco", [40])
                                  + boxes.box("udta", _udta_text("\xa9xyz", HERE)) + _keys(("com.android.model", "W8")))
        original = self.layout(boxes.box("ftyp", b"isom\0\0\x02\0isom"), 0, original_moov)
        laid = clip_carry.carried(original, original_moov, copy, moov)
        self.assertEqual(len(laid.moov), laid.shift, "the shift is the new moov's size, taken again until it holds")
        self.assertEqual((copy.boxes[0].end, copy.moov.offset), laid.media, "the free box and mdat after the ftyp move")
        blob = head[:copy.boxes[0].end] + laid.moov
        new = containers.read(io.BytesIO(blob))
        tables = {}
        for track in (child for child in new.moov.children if child.type == "trak"):
            handle = io.BytesIO(blob)
            (mdia,) = [c for c in track.children if c.type == "mdia"]
            minf = next(c for c in containers.boxes_in(handle, mdia.payload, mdia.end)[0] if c.type == "minf")
            stbl = next(c for c in containers.boxes_in(handle, minf.payload, minf.end)[0] if c.type == "stbl")
            table = next(c for c in containers.boxes_in(handle, stbl.payload, stbl.end)[0] if c.type in ("stco", "co64"))
            raw = blob[table.payload + 4:table.end]
            count, width = struct.unpack(">I", raw[:4])[0], 8 if table.type == "co64" else 4
            tables[table.type] = list(struct.unpack(">%d%s" % (count, "Q" if width == 8 else "I"), raw[4:]))
        self.assertEqual({"co64": [len(head) + 16 + laid.shift, near + laid.shift], "stco": [len(head) + 32 + laid.shift]},
                         tables, "the video track's table made co64; the sound's, still under 4 GiB, an stco")
        udta = [c for c in new.moov.children if c.type == "udta"]
        self.assertEqual(["meta", "\xa9xyz"], [c.type for c in udta[0].children], "ffmpeg's title meta, then the carried")
        self.assertEqual(["mvhd", "trak", "trak", "udta", "meta"], [c.type for c in new.moov.children],
                         "the keys after udta, as the original had them")


if __name__ == "__main__":
    unittest.main()
