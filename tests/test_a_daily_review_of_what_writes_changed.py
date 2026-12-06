"""The daily review of the files a write changed (tagpup.services.picture_scrub, the recurring job `picture review`;
docs/plans/write-audit-and-picture-scrub.md, cut 2). Real ExifTool, real JPEGs and a real ffmpeg clip, written through
the journal's own writes, whose records the write audit holds (tagpup.services.file_changes._audit).

What the owner lives through: a photo's picture damaged after its write, bytes flipped at a 64-byte stride as on this
PC in 2026-11 (its stamp the write's): found damaged on the next day's run, said at WARNING with its path, not found
again the day after, and counted by the doctor until a later write's review finds it whole; a photo reviewed whole
not read again until a newer write; the server stopped or killed in the middle of a run (what it reviewed kept, the
rest owed); the share asleep (nothing damaged, everything owed, counted not reached); two runs at once (the second does
nothing, refused by the job's claim); an update while it runs (it stops at its next file, and the drain is not
refused for it meanwhile); two
libraries in one data folder (each reviews its own); a share slow to wake (waited for once, every file
reviewed); a big first day (stopped at the hour's budget, resumed the next
day); a file renamed since its write (not reached, said once with its path); a file another program changed, its
picture as long or not (changed since its write, decoded, never damaged on the CRC alone); a clip read through and its boxes walked, one cut short found;
the owner opening Logs for a review (#3646: up to an hour, its log held its notable files and its end line alone):
under its run, a line as it begins with what is owed, how far it has got at most every runs.LOG_EVERY seconds (0 here),
and its end with its counts, its start said once. Failed on the old code: no first line and no progress line.
A photo tagged by a patch in place (most saves: its write reads no picture) is checked against the CRC the audit last
trusted for its path (a rewrite's, or a whole review's): 25 bytes flipped after the patch are found; damaged before
its first review, it is only decoded, and a decode does not see 25 flips.

Fictional names only: the library is photographs of real people, many of them minors.
"""
import contextlib
import io
import logging
import os
import shutil
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import exiftool_fields  # noqa: E402
import photo_rows  # noqa: E402
import test_a_clip_tagged_through_the_journal as clips  # noqa: E402
from test_file_journal import EXIFTOOL, Crash, FilesCase, requires_exiftool  # noqa: E402
from test_a_file_holds_what_exiftool_kept import rewritten  # noqa: E402

from tagpup import logs  # noqa: E402
from tagpup.core import runs  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import containers, shares  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import job_runs, picture_scrub, tagging  # noqa: E402
from tagpup.store import checks, db, write_audit  # noqa: E402

VALUES = {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"], "EXIF:XPKeywords": "Beach"}


def flipped_at_a_stride(path, count=None):
    """Flip a byte every 64 in the JPEG's picture (its first scan to its end; the first `count` of them, or all), its
    modified time put back: the damage of 2026-11 (25 to 70 bytes), which left the size and time a write leaves."""
    seen = os.stat(path)
    with open(path, "rb") as handle:
        data = bytearray(handle.read())
    start = containers.read(io.BytesIO(bytes(data))).image_offset
    for at in list(range(start + 64, len(data) - 2, 64))[:count]:
        data[at] ^= 0x5A
    with open(path, "wb") as handle:
        handle.write(data)
    os.utime(path, ns=(seen.st_atime_ns, seen.st_mtime_ns))


def counts(result, *names):
    return tuple(result.details[name] for name in names)


@requires_exiftool
class AReviewOfWhatAWriteChanged(FilesCase):
    def make(self, name, seed=3, grey=None):
        """A JPEG of noise (or of one `grey`) holding a keyword, and its row as the indexer leaves it."""
        path = os.path.join(self.folder, name)
        if grey is None:
            corpus.noise_jpeg(path, seed, (320, 240), VALUES, EXIFTOOL)
        else:
            corpus.jpeg(path, VALUES, EXIFTOOL, size=(320, 240), colour=(grey, grey, grey))
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, path, VALUES)
            conn.commit()
        finally:
            conn.close()
        return path

    def rewrite(self, photo_paths, tags=("Harbour",)):
        """A save the library rewrites (its patch declined): its record holds the picture's CRC32."""
        with rewritten():
            self.assertTrue(self.add(photo_paths, tags).ok)

    def review(self, **kwargs):
        return picture_scrub.review(self.library, **kwargs)

    def damaged_counted(self):
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            return checks.photos_reviewed_damaged(conn).count
        finally:
            conn.close()

    def reviews(self):
        return [record for record in write_audit.read(self.library) if record.op == write_audit.REVIEW]

    def test_a_picture_damaged_after_its_write_is_found_once_and_counted_until_a_later_write_is_reviewed_whole(self):
        a, b = self.make("a.jpg"), self.make("b.jpg", seed=4)
        self.rewrite([a, b])
        flipped_at_a_stride(a)
        with self.assertLogs(picture_scrub.logger, logging.WARNING) as said:
            found = self.review()
        self.assertEqual((2, 2, 1, 1), counts(found, "owed", "reviewed", "ok", "damaged"))
        self.assertIn(a, "\n".join(said.output), "the run's log names the damaged file")
        self.assertEqual(write_audit.DAMAGED, write_audit.last_review(self.library, a).result)
        self.assertEqual(1, self.damaged_counted())
        # The next day: nothing owed, nothing found again as new; the doctor still counts it.
        self.assertEqual((0, 0, 0), counts(self.review(), "owed", "reviewed", "damaged"))
        self.assertEqual(1, self.damaged_counted())
        # A later write (its picture check reads the picture as it is now) and its review: whole, off the count.
        self.rewrite([a], tags=("Pier",))
        self.assertEqual((1, 1, 0), counts(self.review(), "owed", "ok", "damaged"))
        self.assertEqual((write_audit.OK, 0), (write_audit.last_review(self.library, a).result, self.damaged_counted()))

    def patched(self, photo_paths, tags):
        """A save the own writer patches in place (most saves): its record holds no picture CRC."""
        self.assertTrue(self.add(photo_paths, tags).ok)
        self.assertEqual({write_audit.PATCH}, {each.write.method for each in write_audit.owed(self.library)
                                               if each.write.path in photo_paths})

    def test_a_photo_rewritten_then_tagged_by_a_patch_and_damaged_after_is_found_damaged(self):
        a = self.make("a.jpg")
        self.rewrite([a])
        self.patched([a], ("Pier",))
        flipped_at_a_stride(a, count=25)               # its size and time the patch's: as its write left it
        with self.assertLogs(picture_scrub.logger, logging.WARNING) as said:
            found = self.review()
        self.assertEqual((1, 1, 0), counts(found, "reviewed", "damaged", "ok"))
        self.assertIn(a, "\n".join(said.output))
        self.assertEqual(1, self.damaged_counted())

    def test_a_photo_reviewed_whole_once_then_tagged_by_a_patch_and_damaged_after_is_found_damaged(self):
        a = self.make("a.jpg")
        self.patched([a], ("Harbour",))
        self.assertEqual((1, 0), counts(self.review(), "ok", "damaged"))    # decoded: its CRC kept with its review
        self.patched([a], ("Pier",))
        flipped_at_a_stride(a, count=25)
        with self.assertLogs(picture_scrub.logger, logging.WARNING):
            found = self.review()
        self.assertEqual((1, 0), counts(found, "damaged", "ok"))
        self.assertEqual(write_audit.DAMAGED, write_audit.last_review(self.library, a).result)
        # Tagged again by a patch: still held to the picture its whole review read, never to the damaged one's CRC.
        self.patched([a], ("Lighthouse",))
        with self.assertLogs(picture_scrub.logger, logging.WARNING):
            self.assertEqual((1, 0), counts(self.review(), "damaged", "ok"))
        self.assertEqual(1, self.damaged_counted())

    def test_a_photo_damaged_with_a_new_modified_time_after_its_write_is_only_decoded_and_a_decode_cannot_see_it(self):
        """What a review cannot know: a file whose stamp is no longer its write's was changed since, by another program
        or a write not recorded, its picture perhaps another, so no CRC from before holds it; it is decoded, and a
        decode does not see 25 bytes flipped. Its review is changed since its write, never damaged."""
        a, b = self.make("a.jpg"), self.make("b.jpg", seed=4)
        self.rewrite([a, b])
        self.patched([a], ("Pier",))                   # a's newest write a patch, b's a rewrite
        for each in (a, b):
            flipped_at_a_stride(each, count=25)
            os.utime(each, (1_700_000_000, 1_700_000_000))   # another stamp: changed since its write, its picture as long
        self.assertEqual((0, 2, 0), counts(self.review(), "damaged", "changed_since", "ok"), "a decode cannot see 25 flips")
        self.assertEqual(0, self.damaged_counted())

    def test_a_patched_photo_damaged_before_its_first_review_is_only_decoded_and_passes(self):
        """What a review cannot know: a photo no rewrite and no review has read before has no CRC to be checked
        against, so its first review decodes it, and a decode does not see 25 bytes flipped. Its review keeps the CRC
        of the picture as it is now, which later reviews hold it to."""
        a = self.make("a.jpg")
        self.patched([a], ("Harbour",))
        flipped_at_a_stride(a, count=25)
        found = self.review()
        self.assertEqual((1, 1, 0), counts(found, "reviewed", "ok", "damaged"), "a decode cannot see 25 flips")
        self.assertIsNotNone(write_audit.last_review(self.library, a).picture_crc)
        self.patched([a], ("Pier",))
        self.assertEqual((1, 0), counts(self.review(), "ok", "damaged"), "held to the picture its review read")

    def test_a_photo_reviewed_whole_is_not_read_again_until_a_newer_write(self):
        a, b = self.make("a.jpg"), self.make("b.jpg", seed=4)
        self.assertTrue(self.add([a, b]).ok)          # patched in place: no CRC, so decoded in full
        first = self.review()
        self.assertEqual((2, 2, 0), counts(first, "reviewed", "ok", "damaged"))
        self.assertEqual(2, first.changed, "two reviews kept")
        with mock.patch.object(shares, "read_span", side_effect=AssertionError("read again")):
            self.assertEqual((0, 0), counts(self.review(), "owed", "reviewed"))
        self.assertTrue(self.add([a], tags=("Pier",)).ok)
        again = self.review()
        self.assertEqual((1, 1), counts(again, "owed", "ok"))
        self.assertEqual([a, b, a], [record.path for record in self.reviews()])

    def test_a_run_stopped_or_killed_part_way_keeps_what_it_reviewed_and_leaves_the_rest_owed(self):
        made = [self.make("%s.jpg" % name, seed=n) for n, name in enumerate(("a", "b", "c", "d"))]
        self.assertTrue(self.add(made).ok)
        # Stopped (the server's end) after one file: that one kept, three left.
        stopped = self.review(stopping=lambda: len(self.reviews()) >= 1)
        self.assertEqual((1, 3), counts(stopped, "reviewed", "left"))
        # Killed between a file's read and its review's append: that path's review lost, the one before kept.
        real_keep, kept = write_audit.keep, []

        def keep(library, records, cap):
            if kept:
                raise Crash("killed before the review was kept")
            kept.append(records)
            return real_keep(library, records, cap)
        with mock.patch.object(write_audit, "keep", keep), self.assertRaises(Crash):
            self.review()
        self.assertEqual(2, len(self.reviews()))
        # The next run: the two left reviewed.
        self.assertEqual((2, 2, 0), counts(self.review(), "owed", "ok", "left"))
        self.assertEqual(0, len(write_audit.owed(self.library)))

    def on_a_share_asleep(self, asleep_for, slow_looks):
        """The photos' folder stood in for at its seam as a network share, as test_a_share_asleep does: its first
        `slow_looks` looks (os.stat) take `asleep_for` seconds, past the 0.05 s a look is waited for. The event it
        returns, set, wakes it."""
        awake, looks, under, real_stat = threading.Event(), [], os.path.normcase(self.folder), os.stat
        shares.forget()
        self.addCleanup(shares.forget)
        self.addCleanup(awake.set)

        def stat(path, *args, **kwargs):
            if os.path.normcase(str(path)).startswith(under):
                looks.append(path)
                if len(looks) <= slow_looks and not awake.is_set():
                    awake.wait(asleep_for)
            return real_stat(path, *args, **kwargs)
        for patcher in (mock.patch.object(os, "stat", stat),
                        mock.patch.object(shares, "on_a_network_drive",
                                          lambda path: os.path.normcase(str(path)).startswith(under)),
                        mock.patch.object(shares, "SHARE_WAIT", 0.05), mock.patch.object(shares, "AWAY_SECONDS", 1.0)):
            patcher.start()
            self.addCleanup(patcher.stop)
        return awake

    def test_a_share_slow_to_wake_is_waited_for_and_every_owed_file_is_reviewed(self):
        """A NAS asleep at the daily hour answers its first look in 1.3 s (#1543): the review waits for it once (a
        patient shares.Walk, as a sync and a bake do) and reviews every owed file, the damaged one found. Fails on the
        code before: both not reached in a second, the oldest first again the next day."""
        a, b = self.make("a.jpg"), self.make("b.jpg", seed=4)
        self.rewrite([a, b])
        flipped_at_a_stride(a)
        self.on_a_share_asleep(asleep_for=0.3, slow_looks=1)
        with self.assertLogs(picture_scrub.logger, logging.WARNING):
            found = self.review()
        self.assertEqual((2, 2, 1, 1, 0), counts(found, "owed", "reviewed", "ok", "damaged", "not_reached"))

    def test_a_share_asleep_marks_nothing_damaged_and_leaves_everything_owed(self):
        a, b = self.make("a.jpg"), self.make("b.jpg", seed=4)
        self.rewrite([a, b])
        flipped_at_a_stride(a)
        awake = self.on_a_share_asleep(asleep_for=30, slow_looks=10 ** 6)
        asleep = self.review()
        self.assertEqual((2, 2, 0, 0), counts(asleep, "owed", "not_reached", "damaged", "reviewed"))
        self.assertEqual(2, len(self.reviews()), "a not reached recorded for each write")
        self.assertEqual((2, 0), counts(self.review(), "not_reached", "reviewed"))
        self.assertEqual(2, len(self.reviews()), "and recorded once: the next day's adds none")
        self.assertEqual((0, 2), (self.damaged_counted(), len(write_audit.owed(self.library))))
        awake.set()
        shares.forget()
        # A file busy (another program holds it) is not reached either.
        with mock.patch.object(shares, "read_span", side_effect=PermissionError(13, "in use")):
            self.assertEqual((2, 0), counts(self.review(), "not_reached", "damaged"))
        # The share back: both reviewed, the damaged one found.
        with self.assertLogs(picture_scrub.logger, logging.WARNING):
            self.assertEqual((2, 1, 1), counts(self.review(), "reviewed", "ok", "damaged"))

    def test_an_update_while_it_runs_stops_it_at_its_next_file_and_is_not_refused_meanwhile(self):
        """And a second run of it meanwhile (Run now pressed again, or another process's runner) is refused by the
        job's claim: two reviews of a library never run at once."""
        made = [self.make("%s.jpg" % name, seed=n) for n, name in enumerate(("a", "b", "c"))]
        self.assertTrue(self.add(made).ok)
        runner = recurring.Runner(lambda: [self.library])
        reading, go_on, real_read = threading.Event(), threading.Event(), shares.read_whole

        def read_whole(path, stamp=None):
            if not reading.is_set():
                reading.set()
                go_on.wait(10)
            return real_read(path, stamp)
        with mock.patch.object(shares, "read_whole", read_whole):
            outcome = runner.start_job(recurring.PICTURE_REVIEW, self.library)
            self.assertTrue(outcome.ran)
            self.assertTrue(reading.wait(10))
            self.assertEqual("running", runner.start_job(recurring.PICTURE_REVIEW, self.library).why)
            self.assertFalse(runner.busy(), "a drain is not refused while it reviews")
            self.assertTrue(runner.stop(timeout=5))
            self.assertTrue(runner.busy(), "asked to stop, the drain waits for it")
            go_on.set()
            for thread in [each for each in threading.enumerate() if each.name == "RunNowThread"]:
                thread.join(10)
        self.assertFalse(runner.busy())
        (run,) = job_runs.runs_of(self.library, recurring.PICTURE_REVIEW, self.library.name)
        self.assertEqual((job_runs.DONE, 1, 2), (run.outcome, run.changed["reviewed"], run.changed["left"]))
        self.assertEqual(2, len(write_audit.owed(self.library)))
    def test_a_save_while_it_runs_never_waits_on_an_append_made_in_background_mode(self):
        """The review reads in Windows' background mode, and appends each review to the audit outside it: the append
        takes the audit's lock, which a save's records wait for at most write_audit.LOCK_SECONDS before they are
        dropped, so a starved background append would lose them. Fails when write_audit.keep is moved back inside
        picture_scrub._low_priority."""
        a, b = self.make("a.jpg"), self.make("b.jpg", seed=4)
        self.assertTrue(self.add([a, b]).ok)
        background, seen = [], []
        real_keep, real_read = write_audit.keep, shares.read_whole

        @contextlib.contextmanager
        def low_priority():
            background.append(True)
            try:
                yield
            finally:
                background.pop()

        def keep(library, records, cap):
            seen.append(("keep", bool(background)))
            return real_keep(library, records, cap)

        def read_whole(path, stamp=None):
            seen.append(("read", bool(background)))
            return real_read(path, stamp)
        with mock.patch.object(picture_scrub, "_low_priority", low_priority), \
                mock.patch.object(write_audit, "keep", keep), mock.patch.object(shares, "read_whole", read_whole):
            self.assertEqual(2, self.review().details["ok"])
        self.assertEqual([("read", True), ("keep", False)] * 2, seen)

    def test_two_libraries_in_one_data_folder_each_review_their_own(self):
        a = self.make("a.jpg")
        self.assertTrue(self.add([a]).ok)
        pier = Library(corpus.library(self.home.library("pier.db")))
        b = corpus.noise_jpeg(os.path.join(self.folder, "b.jpg"), 5, (320, 240), VALUES, EXIFTOOL)
        conn = db.connect(pier.path)
        try:
            photo_rows.add_read(conn, b, VALUES)
            conn.commit()
        finally:
            conn.close()
        self.assertTrue(tagging.change_tags(pier, [b], ["Pier"], [], exiftool_fields.opened(self, EXIFTOOL)).ok)
        self.assertEqual(pier.audit, self.library.audit)
        self.assertEqual((1, 1), counts(self.review(), "owed", "ok"))
        self.assertEqual([b], [each.write.path for each in write_audit.owed(pier)])
        self.assertEqual((1, 1), counts(picture_scrub.review(pier), "owed", "ok"))

    def test_a_big_first_day_stops_at_its_budget_and_the_next_day_resumes(self):
        made = [self.make("%s.jpg" % name, seed=n) for n, name in enumerate(("a", "b", "c", "d"))]
        self.assertTrue(self.add(made).ok)
        self.assertEqual(60 * 60, picture_scrub.BUDGET_SECONDS)
        ticks = iter(range(1000))
        first = self.review(budget=3, clock=lambda: next(ticks))
        self.assertEqual((4, 2, 2), counts(first, "owed", "reviewed", "left"))
        self.assertEqual((2, 2, 0), counts(self.review(), "owed", "reviewed", "left"))

    def test_the_owner_opens_the_log_of_a_review_and_reads_its_start_how_far_it_got_and_its_end(self):
        made = [self.make("%s.jpg" % name, seed=n) for n, name in enumerate(("a", "b", "c"))]
        self.assertTrue(self.add(made).ok)
        root = logging.getLogger()
        level = root.level
        path = logs.to_file(logs.SERVER_PROGRAM)
        [handler] = [each for each in root.handlers if getattr(each, "baseFilename", None) == path]
        self.addCleanup(lambda: (root.removeHandler(handler), handler.close(), root.setLevel(level)))
        with mock.patch.object(runs, "LOG_EVERY", 0):
            ran = recurring.run_claimed(recurring.JOBS.get(recurring.PICTURE_REVIEW), self.library, self.library.name,
                                        lambda now: picture_scrub.review(self.library))
        self.assertTrue(ran.result.ok, ran.result.message())
        handler.flush()
        tag = runs.job_tag(self.library.name, ran.run_id)
        said = [record["message"] for record in reversed(logs.read(logs.SERVER_LOG, limit=1000, run=tag)["records"])]
        name = self.library.name
        self.assertEqual(["The picture review of %s began: 3 file(s) owed a review." % name,
                          "The picture review of %s: 1 of 3 looked at so far (1 whole, 0 damaged, 0 changed since their "
                          "write, 0 not reached)." % name,
                          "The picture review of %s: 2 of 3 looked at so far (2 whole, 0 damaged, 0 changed since their "
                          "write, 0 not reached)." % name,
                          "The picture review of %s: 3 owed; 3 reviewed (3 whole, 0 damaged, 0 changed since their write); "
                          "0 not reached, left owed; 0 left for the next run." % name],
                         [line for line in said if line.startswith("The picture review of")], said)
        self.assertFalse([line for line in said if line.startswith("Running the job")], "its start is said once")

    def test_a_file_renamed_since_its_write_is_not_reached_and_said_once_with_its_path(self):
        a = self.make("a.jpg")
        self.assertTrue(self.add([a]).ok)
        os.rename(a, os.path.join(self.folder, "a renamed.jpg"))
        with self.assertLogs(picture_scrub.logger, logging.INFO) as said:
            self.assertEqual((1, 0, 0), counts(self.review(), "not_reached", "reviewed", "damaged"))
        self.assertIn("gone", "\n".join(said.output))
        self.assertIn(a, "\n".join(said.output))
        with self.assertLogs(picture_scrub.logger, logging.INFO) as said:
            self.review()
        self.assertNotIn(a, "\n".join(said.output), "said once: the run's summary counts it after")
        self.assertEqual(([a], 0), ([each.write.path for each in write_audit.owed(self.library)], self.damaged_counted()))

    def test_a_file_another_program_changed_since_its_write_is_changed_never_damaged_on_its_crc(self):
        a = self.make("a.jpg")
        self.rewrite([a])
        corpus.noise_jpeg(os.path.join(self.home.root, "other.jpg"), 9, (320, 240), {}, EXIFTOOL)
        shutil.copyfile(os.path.join(self.home.root, "other.jpg"), a)     # another picture, another stamp
        found = self.review()
        self.assertEqual((1, 0, 0), counts(found, "changed_since", "damaged", "ok"))
        self.assertEqual((write_audit.CHANGED, 0), (write_audit.last_review(self.library, a).result,
                                                    self.damaged_counted()))

    def another_program_puts_another_picture(self, path, seed=9):
        """Another program puts another picture in the file's place: another stamp, its keyword kept."""
        other = corpus.noise_jpeg(os.path.join(self.home.root, "other %d.jpg" % seed), seed, (320, 240), VALUES, EXIFTOOL)
        shutil.copyfile(other, path)
        os.utime(path, (1_700_000_000, 1_700_000_000))

    def test_a_photo_another_program_put_a_picture_as_long_in_is_changed_never_damaged_on_its_crc(self):
        """A lossless rotation or mirror by another program keeps the picture's length, its bytes another: changed since
        its write, decoded, never held to its rewrite's CRC; the review of TagPup's next write is the baseline of the
        one after. Fails on the code before: damaged, "its picture is not the one its rewrite read"."""
        def picture_length(path):
            with open(path, "rb") as handle:
                data = handle.read()
            return len(data) - containers.read(io.BytesIO(data)).image_offset
        a = self.make("a.jpg", grey=136)
        self.rewrite([a])
        other = corpus.jpeg(os.path.join(self.home.root, "other.jpg"), VALUES, EXIFTOOL, size=(320, 240),
                            colour=(140, 140, 140))
        self.assertEqual(picture_length(a), picture_length(other), "a picture as long")
        shutil.copyfile(other, a)
        os.utime(a, (1_700_000_000, 1_700_000_000))
        self.assertEqual((1, 0, 0), counts(self.review(), "changed_since", "damaged", "ok"))
        self.patched([a], ("Pier",))
        self.assertEqual((1, 0), counts(self.review(), "ok", "damaged"))
        self.patched([a], ("Lighthouse",))
        flipped_at_a_stride(a, count=25)
        with self.assertLogs(picture_scrub.logger, logging.WARNING):
            self.assertEqual((1, 0), counts(self.review(), "damaged", "ok"), "held to the picture its review read")
        self.assertEqual(0, len(write_audit.owed(self.library)))

    def test_a_photo_another_program_changed_then_tagged_by_a_patch_is_decoded_never_damaged_on_the_old_crc(self):
        """A rewrite's CRC (picture A); another program puts picture B in its place; TagPup tags it by a patch in place
        (most saves: its picture untouched, its before-stamp the other program's). The chain of stamps from the
        rewrite to the patch is broken, so the rewrite's CRC no longer holds: the review decodes it, and its whole
        review is the baseline of the next, which finds 25 bytes flipped after a later patch. Fails on the code
        before: damaged, "its picture is not the one its rewrite read"."""
        a = self.make("a.jpg")
        self.rewrite([a])
        self.another_program_puts_another_picture(a)
        self.patched([a], ("Pier",))
        self.assertEqual((1, 1, 0), counts(self.review(), "reviewed", "ok", "damaged"))
        self.assertEqual(0, self.damaged_counted())
        self.patched([a], ("Lighthouse",))
        flipped_at_a_stride(a, count=25)
        with self.assertLogs(picture_scrub.logger, logging.WARNING):
            self.assertEqual((1, 0), counts(self.review(), "damaged", "ok"), "held to the picture its review read")

    def test_a_photo_reviewed_as_changed_by_another_program_then_tagged_by_a_patch_is_not_damaged(self):
        """The review saw the other program's change (changed since its write) before TagPup's patch: still broken, the
        rewrite's CRC not the picture's. Fails on the code before: damaged."""
        a = self.make("a.jpg")
        self.rewrite([a])
        self.another_program_puts_another_picture(a)
        self.assertEqual((1, 0), counts(self.review(), "changed_since", "damaged"))
        self.patched([a], ("Pier",))
        self.assertEqual((1, 0), counts(self.review(), "ok", "damaged"))
        self.assertEqual(0, self.damaged_counted())


@unittest.skipIf(clips.EXIFTOOL is None or clips.TOOLS.problem, "ExifTool or ffmpeg is not installed on this machine")
class AClipWrittenAndReviewed(clips.ALibraryHoldingAClip):
    def tag(self, *tags):
        return tagging.change_tags(self.vl.library, [self.clip_path], list(tags), [],
                                   exiftool_fields.opened(self, clips.EXIFTOOL))

    def test_a_clip_is_read_through_and_its_boxes_walked_one_cut_short_found_damaged(self):
        self.index(self.clip_path)
        self.assertTrue(self.tag("Trips/Coast").ok)
        (owed,) = write_audit.owed(self.vl.library)
        self.assertEqual(write_audit.CLIP_PATCH, owed.write.method)
        found = picture_scrub.review(self.vl.library)
        self.assertEqual((1, 1, 0), counts(found, "reviewed", "ok", "damaged"))
        self.assertTrue(self.tag("Trips/Pier").ok)
        size = os.path.getsize(self.clip_path)
        with open(self.clip_path, "r+b") as handle:
            handle.truncate(size - 200)                 # its last box cut short
        with self.assertLogs(picture_scrub.logger, logging.WARNING):
            found = picture_scrub.review(self.vl.library)
        self.assertEqual((1, 0), counts(found, "damaged", "ok"))


if __name__ == "__main__":
    unittest.main()
