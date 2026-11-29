"""Every photo file a write changes leaves one record in the library's write audit (tagpup.store.write_audit), made
where its row is recorded and its file marked done (tagpup.services.file_changes._record; docs/plans/
write-audit-and-picture-scrub.md, cut 1). Real ExifTool, real JPEGs, the journal's own writes.

What the owner lives through: a tag saved, patched in place by the own writer: its record holds the header the patch
read and the one it wrote, its picture untouched and not read, its stamps the ones the save's reply carries (a share's
too: the write's own stat, never looked at again); a save ExifTool rewrites: its record holds the CRC32 of the picture
the picture check read; an undo is a record of its own; the server killed between a file and its row: no record, and
the next start's settle records it, its bytes not seen, its stamp before the journal's; a write that fails leaves none;
a full disk writes the photo all the same and says at WARNING that its record was not kept; a long save keeps its
records a chunk at a time, not one append a photo.

Fictional names only: the library is photographs of real people, many of them minors.
"""
import logging
import os
import stat
import sys
import unittest
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_file_journal import Crash, FilesCase, crash_at, keywords_of, requires_exiftool  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.files import field_values  # noqa: E402
from tagpup.services import file_changes  # noqa: E402
from tagpup.store import write_audit  # noqa: E402


def contents(path):
    with open(path, "rb") as handle:
        return handle.read()


def stamp(path):
    seen = os.stat(path)
    return seen.st_mtime, seen.st_size


@requires_exiftool
class EveryWriteLeavesARecord(FilesCase):
    def records(self):
        skipped = []
        found = list(write_audit.read(self.library, skipped))
        self.assertEqual([], skipped)
        return found

    def test_a_tag_patched_in_place_is_recorded_with_its_header_before_and_after_and_the_stamps_its_reply_carries(self):
        a = self.make("a.jpg")
        before, was = contents(a), stamp(a)
        result = self.add([a])
        self.assertEqual(["Beach", "Harbour"], keywords_of(a))
        (found,) = self.records()
        self.assertEqual((write_audit.DONE, write_audit.PATCH, write_audit.SEEN, write_audit.UNTOUCHED, None),
                         (found.op, found.method, found.bytes, found.picture, found.picture_crc))
        self.assertEqual((self.last_change(), paths.stored(a)), (found.change_id, found.path))
        (at, old, new), = found.spans
        after = contents(a)
        self.assertEqual((0, True, True, True), (at, before.startswith(old), after.startswith(new), old != new))
        self.assertEqual(len(old), len(new), "a patch writes a header of the same length")
        self.assertEqual(before[len(old):], after[len(new):], "the picture is the one it was")
        self.assertEqual(was, found.before)
        # The stamp after is the one the write reported (its reply's), the file's own: no second look at it.
        self.assertEqual(result.details["stamps"][paths.key(a)], found.after)
        self.assertEqual(stamp(a), found.after)

    def test_a_save_exiftool_rewrites_is_recorded_with_its_pictures_checksum_from_the_picture_check(self):
        a = self.make("a.jpg")
        before = contents(a)
        with mock.patch.object(field_values, "PATCH_IN_PLACE", False):
            self.add([a])
        (found,) = self.records()
        self.assertEqual((write_audit.REWRITE, write_audit.SEEN, write_audit.CHECKED),
                         (found.method, found.bytes, found.picture))
        (_at, old, new), = found.spans
        after = contents(a)
        self.assertTrue(before.startswith(old) and after.startswith(new))
        self.assertEqual(before[len(old):], after[len(new):])
        self.assertEqual(zlib.crc32(after[len(new):]), found.picture_crc)

    def test_an_undo_is_a_record_of_its_own(self):
        a = self.make("a.jpg")
        self.add([a])
        change = self.last_change()
        self.assertTrue(self.undo(change).ok)
        self.assertEqual(["Beach"], keywords_of(a))
        done, undone = self.records()
        self.assertEqual((write_audit.DONE, write_audit.UNDONE), (done.op, undone.op))
        self.assertEqual((change, change), (done.change_id, undone.change_id))
        self.assertEqual(done.after, undone.before)
        self.assertEqual(done.spans[0][1], undone.spans[0][2], "the undo writes back the header the save found")

    def test_a_kill_between_a_file_and_its_row_leaves_no_record_and_the_next_start_records_it_not_seen(self):
        a, b = self.make("a.jpg"), self.make("b.jpg")
        was = stamp(a)
        with mock.patch.object(file_changes, "_reached", side_effect=crash_at("file written")):
            with self.assertRaises(Crash):
                self.add([a, b])
        self.assertEqual([], self.records(), "a file not marked done has no record")
        self.settle()
        settled, written = self.records()
        # a: written before the kill, found holding what it was to hold; the stamp before is the one the journal kept.
        self.assertEqual((paths.stored(a), write_audit.NOT_SEEN, write_audit.UNKNOWN, (), was, stamp(a)),
                         (settled.path, settled.bytes, settled.method, settled.spans, settled.before, settled.after))
        # b: planned, written by the settle itself.
        self.assertEqual((paths.stored(b), write_audit.SEEN), (written.path, written.bytes))
        self.assertEqual(["Beach", "Harbour"], keywords_of(b))

    def test_a_write_that_fails_leaves_no_record(self):
        a = self.make("a.jpg")
        os.chmod(a, stat.S_IREAD)
        self.addCleanup(os.chmod, a, stat.S_IREAD | stat.S_IWRITE)
        result = self.add([a])
        self.assertTrue(result.errors, "a read-only photo was written")
        self.assertEqual([], self.records())

    def test_a_full_disk_writes_the_photo_and_says_its_record_was_not_kept(self):
        a = self.make("a.jpg")
        full = OSError(28, "There is not enough space on the disk")
        with mock.patch.object(write_audit, "_append_held", side_effect=full):
            with self.assertLogs(write_audit.logger, logging.WARNING) as said:
                result = self.add([a])
        self.assertEqual((True, 1), (result.ok, result.changed))
        self.assertEqual(["Beach", "Harbour"], keywords_of(a))
        self.assertIn("1 write audit record(s) could not be kept (the photos were written)", said.output[0])
        self.assertEqual([], self.records())

    def test_a_long_save_keeps_its_records_a_chunk_at_a_time(self):
        photos = [self.make("p%02d.jpg" % n) for n in range(30)]
        appended = []
        real = write_audit._append

        def counted(library, pending, cap):
            appended.append(len(pending))
            return real(library, pending, cap)
        with mock.patch.object(write_audit, "_append", counted):
            self.assertEqual(30, self.add(photos).changed)
        self.assertEqual([25, 5], appended)
        self.assertEqual(sorted(paths.stored(p) for p in photos), sorted(each.path for each in self.records()))


if __name__ == "__main__":
    unittest.main()
