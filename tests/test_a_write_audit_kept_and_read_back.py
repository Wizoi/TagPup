"""The write audit's files, kept and read back (tagpup.store.write_audit; docs/plans/write-audit-and-picture-scrub.md).

What the owner lives through: a record of every file a write changed, read back whole after the process that kept it
was killed part way through a record (a torn tail), after a byte of a record went bad on the disk (that record passed
over and said, the ones after it read), after a newer TagPup wrote a file of another format (refused by a sentence);
two processes (the server and a CLI run) keeping records of one library at once, none interleaved; the folder the audit
lives in that cannot be written (nothing raised: a photo's write is not stopped by its record); and the cap, the
library's setting audit.cap_gb, lowered by a journaled change that can be undone: the next new file removes the oldest
past it, never the one being written. The daily review's records (tagpup.services.picture_scrub) are kept in the same
files beside the writes': what is owed a review is each path's newest write newer than its last review that reached
the file, by time and path, never by change id (a restored snapshot winds the ids back); a record of a kind this TagPup
does not know, a newer one's, is read and left out, never raised.

Fictional paths only: a path names the people in a photo, many of them minors.
"""
import logging
import os
import random
import sys
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import own_home  # noqa: E402

from tagpup.core import processes  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.services import journal as journal_service, settings  # noqa: E402
from tagpup.store import write_audit  # noqa: E402

FOLDER = "D:/Photos/2024 Harbour Days"


def record(n, header=b"", picture_crc=None, change_id=7):
    """A record of photo `n` as a rewrite leaves it: its header before and after (`header`, the new one ending in n)."""
    return write_audit.Record(
        time=1_790_000_000.0 + n, change_id=change_id, op=write_audit.DONE, path="%s/IMG_%04d.jpg" % (FOLDER, n),
        before=(1_780_000_000.5, 2_400_000 + n), after=(1_790_000_000.25, 2_400_100 + n), method=write_audit.REWRITE,
        bytes=write_audit.SEEN if header else write_audit.NOT_A_JPEG,
        picture=write_audit.CHECKED if picture_crc is not None else write_audit.NO_PICTURE, picture_crc=picture_crc,
        spans=((0, header, header + b"%d" % n),) if header else ())


def review(n, at, result, crc=None):
    """The review of photo `n`'s file at time `at` as tagpup.services.picture_scrub keeps it."""
    return write_audit.Record(time=at, change_id=0, op=write_audit.REVIEW, path="%s/IMG_%04d.jpg" % (FOLDER, n),
                              after=None if result == write_audit.NOT_REACHED else (1_790_000_000.25, 2_400_100 + n),
                              bytes=write_audit.NOT_SEEN,
                              picture=write_audit.CHECKED if crc is not None else write_audit.NO_PICTURE,
                              picture_crc=crc, result=result)


class AuditCase(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="write_audit_")
        self.library = Library(corpus.library(self.home.library("harbour.db")))

    def cap(self):
        return settings.read(self.library).audit_cap_gb

    def keep(self, records):
        return write_audit.keep(self.library, records, self.cap)

    def files(self):
        return [os.path.basename(path) for _n, path in write_audit._files(self.library)]

    def last_file(self):
        return write_audit._files(self.library)[-1][1]


class ReadBack(AuditCase):
    def test_what_was_kept_reads_back_as_it_was_kept_its_header_compressed_when_that_is_smaller(self):
        jpeg_header = b"\xff\xd8\xff\xe1" + b"Exif\x00\x00" + bytes(4000)           # compresses well
        noise = random.Random(5).randbytes(3000)                                        # does not
        kept = [record(1, jpeg_header, picture_crc=0xDEADBEEF), record(2, noise, picture_crc=0), record(3)]
        undone = write_audit.Record(time=1_790_000_100.0, change_id=8, op=write_audit.UNDONE,
                                    path="%s/MOV_0001.mov" % FOLDER, before=None, after=(1.5, 10), method=write_audit.CLIP_PATCH,
                                    bytes=write_audit.SEEN, picture=write_audit.UNTOUCHED,
                                    spans=((40, b"free", b"udta"), (9_000_000, b"", b"<x:xmpmeta/>")))
        self.assertEqual(4, self.keep(kept + [undone]))
        self.assertEqual(kept + [undone], list(write_audit.read(self.library)))
        self.assertEqual(["harbour-1.audit"], self.files())
        # The first header is kept compressed, the noise as it is: the file is far smaller than the bytes recorded.
        self.assertLess(os.path.getsize(self.last_file()), 4000 * 2 + 3000 * 2 + 1000)

    def test_a_record_a_kill_cut_short_is_passed_over_and_the_next_append_reads_after_it(self):
        self.keep([record(1, b"head"), record(2, b"head")])
        path = self.last_file()
        with open(path, "rb+") as handle:
            handle.truncate(os.path.getsize(path) - 5)       # the kill, in the second record's write
        skipped = []
        with self.assertLogs(write_audit.logger, logging.INFO):
            self.assertEqual([record(1, b"head")], list(write_audit.read(self.library, skipped)))
        self.assertEqual([write_audit.CUT_SHORT], [each.why for each in skipped])
        # The next process appends after the torn record; it is read, the torn one passed over again.
        self.keep([record(3, b"head")])
        skipped = []
        self.assertEqual([record(1, b"head"), record(3, b"head")], list(write_audit.read(self.library, skipped)))
        self.assertEqual([write_audit.CUT_SHORT], [each.why for each in skipped])

    def test_a_byte_gone_bad_in_a_record_passes_over_that_record_said_and_reads_the_ones_after(self):
        kept = [record(n, b"header bytes %d" % n) for n in (1, 2, 3)]
        self.keep(kept)
        path = self.last_file()
        with open(path, "rb") as handle:
            data = bytearray(handle.read())
        second = data.index(write_audit.encode(kept[1]))
        data[second + 40] ^= 0x10
        with open(path, "wb") as handle:
            handle.write(bytes(data))
        skipped = []
        with self.assertLogs(write_audit.logger, logging.WARNING) as said:
            self.assertEqual([kept[0], kept[2]], list(write_audit.read(self.library, skipped)))
        self.assertEqual([("harbour-1.audit", second, write_audit.NOT_CHECKED)],
                         [(each.file, each.at, each.why) for each in skipped])
        self.assertIn("passed over", said.output[0])

    def test_a_file_a_newer_tagpup_wrote_is_refused_by_a_sentence(self):
        self.keep([record(1)])
        with open(self.last_file(), "rb+") as handle:
            handle.seek(len(write_audit.MAGIC))
            handle.write((write_audit.VERSION + 1).to_bytes(2, "little"))
        with self.assertRaisesRegex(write_audit.UnknownVersion, "format version 2; this TagPup reads version 1"):
            list(write_audit.read(self.library))


class ReviewsBesideWrites(AuditCase):
    def test_a_review_reads_back_and_settles_what_its_path_owes_by_time_and_path_never_by_change_id(self):
        first, second = record(1, b"head", picture_crc=0xFEEDF00D), record(2, b"head")
        whole = review(1, first.time + 10, write_audit.OK, crc=0xFEEDF00D)
        self.assertEqual(3, self.keep([first, second, whole]))
        self.assertEqual([first, second, whole], list(write_audit.read(self.library)))
        self.assertEqual([second.path], [each.write.path for each in write_audit.owed(self.library)])
        self.assertEqual(whole, write_audit.last_review(self.library, first.path.replace("/", "\\").upper()))
        # A snapshot restored: the journal's ids wound back, the next write of photo 1 takes change 3, below 7. Owed by
        # its time all the same.
        again = write_audit.Record(**dict(vars(record(1, b"head")), time=whole.time + 5, change_id=3))
        self.keep([again])
        self.assertEqual([second.path, again.path], [each.write.path for each in write_audit.owed(self.library)])
        # Not reached does not settle it; damaged does, and is what the doctor counts.
        self.keep([review(1, again.time + 1, write_audit.NOT_REACHED), review(2, again.time + 1, write_audit.DAMAGED)])
        self.assertEqual([(again.path, True)], [(each.write.path, each.unreached) for each in write_audit.owed(self.library)])
        self.assertEqual([second.path], write_audit.damaged(self.library))
        self.assertEqual(whole, write_audit.last_review(self.library, first.path))

    def test_a_record_of_a_kind_this_tagpup_does_not_know_is_read_and_left_out_never_raised(self):
        newer = write_audit.Record(time=1_790_000_500.0, change_id=0, op=99, path=record(1).path, method=42)
        self.keep([record(1), newer, record(2)])
        skipped = []
        self.assertEqual([1, 99, 1], [each.op for each in write_audit.read(self.library, skipped)])
        self.assertEqual([], skipped)
        self.assertEqual([record(1).path, record(2).path], [each.write.path for each in write_audit.owed(self.library)])
        self.assertEqual((None, []), (write_audit.last_review(self.library, record(1).path), write_audit.damaged(self.library)))

    def test_years_of_saves_hold_only_the_stamps_since_each_paths_newest_trusted_record(self):
        """Each review reads the whole audit, up to the 50 GB default cap: what it holds of a path's writes for the
        chain of stamps (Owed.baseline) is only those since its newest trusted record, not every write the audit
        holds. A rewrite, a thousand patches, a review found whole, one patch: the review is the baseline, and of the
        stamps read only the last patch's are held at the end of the read. Fails on the code before: every write's."""
        live = [0]

        class Stamp(tuple):
            """A stamp read, counted while anything holds it."""
            def __new__(cls, mtime, size):
                live[0] += 1
                return super().__new__(cls, (mtime, size))

            def __del__(self):
                live[0] -= 1
        path, held_at_the_end = record(1).path, []

        def read(library, skipped=None):
            left = Stamp(1_790_000_000.0, 2_400_000)
            yield write_audit.Record(time=1_790_000_000.0, change_id=1, op=write_audit.DONE, path=path, before=None,
                                     after=left, method=write_audit.REWRITE, picture=write_audit.CHECKED,
                                     picture_crc=0xFEEDF00D)
            for n in range(1, 1002):
                if n == 1001:        # the file found as the thousandth patch left it, its picture whole
                    yield write_audit.Record(time=1_790_000_000.0 + n - 0.5, change_id=0, op=write_audit.REVIEW,
                                             path=path, after=Stamp(*left), bytes=write_audit.NOT_SEEN,
                                             picture=write_audit.CHECKED, picture_crc=0xFEEDF00D, result=write_audit.OK)
                after = Stamp(1_790_000_000.0 + n, 2_400_000)
                yield write_audit.Record(time=1_790_000_000.0 + n, change_id=1 + n, op=write_audit.DONE, path=path,
                                         before=Stamp(*left), after=after, method=write_audit.PATCH,
                                         picture=write_audit.UNTOUCHED)
                left = after
            del left, after
            held_at_the_end.append(live[0])
        with mock.patch.object(write_audit, "read", read):
            (owed,) = write_audit.owed(self.library)
        self.assertEqual((write_audit.REVIEW, write_audit.OK), (owed.baseline.op, owed.baseline.result))
        self.assertLess(held_at_the_end[0], 10, "the stamps of every write held")

class TwoProcessesAtOnce(AuditCase):
    CHILD = (
        "import sys; sys.path.insert(0, sys.argv[1])\n"
        "from tagpup.core.library import Library\n"
        "from tagpup.store import write_audit\n"
        "library, who = Library(sys.argv[2]), int(sys.argv[3])\n"
        "for n in range(60):\n"
        "    batch = [write_audit.Record(time=float(n), change_id=who, op=write_audit.DONE, path='D:/Photos/%d-%d.jpg' % (who, n),\n"
        "             bytes=write_audit.SEEN, method=write_audit.REWRITE, spans=((0, bytes(500), bytes([who]) * 700),))] * 3\n"
        "    assert write_audit.keep(library, batch, lambda: 50) == 3\n")

    def test_the_server_and_a_cli_run_keep_records_of_one_library_at_once_none_interleaved(self):
        children = [processes.start([sys.executable, "-c", self.CHILD, WORKSPACE_DIR, self.library.path, str(who)])
                    for who in (1, 2)]
        for child in children:
            self.assertEqual(0, child.wait(timeout=120))
        skipped = []
        read = list(write_audit.read(self.library, skipped))
        self.assertEqual([], skipped)
        for who in (1, 2):
            mine = [each for each in read if each.change_id == who]
            self.assertEqual(180, len(mine))
            self.assertEqual(sorted(mine, key=lambda each: each.time), mine, "a process's records out of order")
            self.assertTrue(all(each.spans[0][2] == bytes([who]) * 700 for each in mine))


class WhenItCannotBeKept(AuditCase):
    def test_an_audit_folder_that_cannot_be_written_keeps_nothing_says_so_and_raises_nothing(self):
        with open(self.library.audit, "w") as handle:     # a file where the folder would be
            handle.write("not a folder")
        with self.assertLogs(write_audit.logger, logging.WARNING) as said:
            self.assertEqual(0, self.keep([record(1), record(2)]))
        self.assertIn("2 write audit record(s) could not be kept (the photos were written)", said.output[0])

    def test_a_full_disk_keeps_nothing_says_so_and_raises_nothing(self):
        self.keep([record(1)])
        full = OSError(28, "There is not enough space on the disk")
        with mock.patch.object(write_audit, "_append_held", side_effect=full):
            with self.assertLogs(write_audit.logger, logging.WARNING):
                self.assertEqual(0, self.keep([record(2)]))
        self.assertEqual([record(1)], list(write_audit.read(self.library)))


class TheCap(AuditCase):
    def setUp(self):
        super().setUp()
        settings.of(self.library)       # stamped with the defaults, as a new library is
        # A file of about four records, and a "GB" of the cap about ten: the cap's arithmetic on bytes a test can write.
        for name, value in (("FILE_BYTES", 4500), ("GB", 10_000)):
            patcher = mock.patch.object(write_audit, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.n = 0

    def write(self, count):
        for _ in range(count):
            self.n += 1
            self.keep([record(self.n, random.Random(self.n).randbytes(500))])

    def test_a_lowered_cap_removes_the_oldest_files_at_the_next_new_file_never_the_one_written_and_is_undone(self):
        self.write(40)
        kept = self.files()
        self.assertGreater(len(kept), 5)
        self.assertEqual(["harbour-%d.audit" % n for n in range(1, len(kept) + 1)], kept, "none removed under 50")
        changed = settings.change(self.library, {"audit.cap_gb": "1"})
        self.assertEqual(1, changed.changed, changed.message())
        self.assertEqual(1, self.cap())
        with self.assertLogs(write_audit.logger, logging.INFO) as said:
            while self.files()[-1] == kept[-1]:
                self.write(1)                                # until the next new file
        now = self.files()
        newest = int(now[-1].split("-")[1].split(".")[0])
        self.assertEqual(len(kept) + 1, newest)
        self.assertEqual(["harbour-%d.audit" % n for n in range(newest - len(now) + 1, newest + 1)], now, "not the oldest")
        self.assertEqual(len(kept) + 1 - len(now), sum("removed" in line for line in said.output))
        total = sum(os.path.getsize(path) for _n, path in write_audit._files(self.library))
        self.assertLessEqual(total, 10_000)
        self.assertEqual(self.n, list(write_audit.read(self.library))[-1].time - 1_790_000_000.0)
        # A cap below one file's size keeps the file being written alone.
        with mock.patch.object(write_audit, "GB", 100):
            while self.files()[-1] == now[-1]:
                self.write(1)
        self.assertEqual(1, len(self.files()))
        # The change is the library's, journaled: undone, the cap is what it was.
        undone = journal_service.undo(self.library, changed.details["change"], apply=True)
        self.assertTrue(undone.ok, undone.message())
        self.assertEqual(50, self.cap())

    def test_a_cap_that_is_no_whole_number_of_gb_is_refused_by_its_sentence_and_nothing_changes(self):
        for value, said in (("0", "must be between 1 and 10000"), ("2.5", "a whole number of GB")):
            with self.subTest(value=value):
                refused = settings.change(self.library, {"audit.cap_gb": value})
                self.assertFalse(refused.ok)
                self.assertIn(said, refused.message())
        self.assertEqual(50, self.cap())


if __name__ == "__main__":
    unittest.main()
