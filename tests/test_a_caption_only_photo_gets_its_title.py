"""The one-off promotion of a caption shown as the title (scripts/promote_captions_to_titles.py, #3671), as the owner runs
it on a library: a dry run, then --apply, run again, undone from History, killed part-way, another program writing a file
meanwhile.

Lightroom writes a photo's caption into XMP:Description, IPTC:Caption-Abstract, EXIF:ImageDescription and XPComment and
no title; TagPup shows that caption as the title, a gallery reading the file shows none. Each such photo gets what a save
of the title it shows writes (DECISIONS 2026-11-06): the text in XMP:Title, every caption field holding it cleared, its
keywords as they were. A write patched in place sets the XMP copy of the title only (DECISIONS 2026-11-03); a rewrite
sets IPTC:ObjectName too, its first 64 characters. Real JPEGs, written by the real ExifTool; rows as the indexer records a read of them
(photo_rows.add_read). The script did not exist before this file: each test fails on the trunk before it for want of it.
"""
import contextlib
import hashlib
import io
import json
import os
import sys
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WORKSPACE_DIR, "scripts"))

import corpus  # noqa: E402
import exiftool_fields  # noqa: E402
import photo_rows  # noqa: E402
import promote_captions_to_titles  # noqa: E402
from test_file_journal import EXIFTOOL, Crash, FilesCase, crash_at, field_of, keywords_of, write_outside  # noqa: E402

from tagpup.core.fields import scan_reads  # noqa: E402
from tagpup.services import file_changes, journal as journal_service  # noqa: E402
from tagpup.store import db  # noqa: E402

CAPTION = "Relay at the lake"
#: 80 characters: IPTC:ObjectName would keep 64 of them (fields.IPTC_LIMITS); 5 such photos in photo_index (2026-12-03).
LONG = "The second leg of the relay at the lake, handed over at the jetty, in the evening"
CAPTION_FIELDS = ("XMP:Description", "IPTC:Caption-Abstract", "EXIF:ImageDescription", "EXIF:XPComment")


def lightroom(caption):
    """What Lightroom writes of a photo given a caption and a keyword, and no title."""
    return {**{field: caption for field in CAPTION_FIELDS}, "XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"]}


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class AShelfOfPhotos(FilesCase):
    def setUp(self):
        super().setUp()
        self.captioned = self.made("captioned.jpg", lightroom(CAPTION))
        self.long = self.made("long.jpg", lightroom(LONG))
        # A title of its own beside a caption of other words: the two values, kept.
        self.titled = self.made("titled.jpg", {"XMP:Title": "Relay", "IPTC:ObjectName": "Relay",
                                               "XMP:Description": CAPTION, "IPTC:Caption-Abstract": CAPTION})
        # A row whose file is gone (1 in app_store, 2026-12-03), and a clip's row (0 live): never written.
        self.gone = os.path.join(self.folder, "gone.jpg")
        self.indexed_as(self.gone, lightroom(CAPTION))
        self.indexed_as(os.path.join(self.folder, "clip.mp4"), {"XMP:Description": CAPTION})

    def made(self, name, written):
        path = corpus.jpeg(os.path.join(self.folder, name), written, EXIFTOOL)
        self.indexed_as(path, written)
        return path

    def indexed_as(self, path, written):
        conn = db.connect(self.library.path)
        try:
            # The fields the folder scan asks for: not EXIF's ImageDescription nor XPComment (fields.scan_reads).
            photo_rows.add_read(conn, path, {field: value for field, value in written.items() if scan_reads(field)})
            conn.commit()
        finally:
            conn.close()

    def promote(self, *apply):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = promote_captions_to_titles.main(["--library", self.library.path, *apply])
        return code, said.getvalue()

    def changes(self):
        return self.rows("SELECT id, status FROM changes WHERE operation = ? ORDER BY id", ("promote captions to titles",))

    def assert_promoted(self, path, title=CAPTION):
        self.assertEqual(title, field_of(path, "XMP:Title"))
        self.assertEqual((None,) * 4, tuple(field_of(path, field) for field in CAPTION_FIELDS), path)
        self.assertEqual(["Beach"], keywords_of(path))
        # The row follows its file, in the transaction that marked it done.
        raw, captions = self.rows("SELECT raw_metadata, captions FROM photos WHERE path = ?", (path,))[0]
        self.assertNotIn("XMP:Description", json.loads(raw))
        self.assertEqual([title], json.loads(captions))

    def test_a_dry_run_reads_the_files_counts_by_why_and_writes_nothing(self):
        before = {path: digest(path) for path in (self.captioned, self.long, self.titled)}
        code, said = self.promote()
        self.assertEqual(0, code, said)
        for counted in ("3 photo(s) the index shows a caption of", "1 clip(s) left alone", "1 unreadable or gone",
                        "1 of them have a caption over 64 characters", "--apply writes 2 photo file(s)",
                        "the write sets XMP:Title, IPTC:ObjectName and clears XMP:Description, IPTC:Caption-Abstract, "
                        "EXIF:ImageDescription, EXIF:XPComment"):
            self.assertIn(counted, said)
        self.assertEqual(before, {path: digest(path) for path in before})
        self.assertEqual([], self.changes())
        self.assertNotIn(self.folder, said, "a path was printed")
        self.assertNotIn(CAPTION, said, "a caption was printed")

    def test_apply_gives_each_its_title_once_and_one_undo_takes_it_back(self):
        titled = digest(self.titled)
        code, said = self.promote("--apply")
        self.assertEqual(0, code, said)
        self.assertIn("Promoted: 2 photo file(s) written. Conflicts: 0", said)
        self.assert_promoted(self.captioned)
        # The whole caption is the title in XMP.
        self.assert_promoted(self.long, LONG)
        self.assertEqual(titled, digest(self.titled), "a photo with a title of its own was written")
        [(change, status)] = self.changes()
        self.assertEqual("applied", status)
        self.assertIn("Recorded as change %d" % change, said)

        # Run again: nothing left but the row whose file is gone, nothing written.
        code, said = self.promote("--apply")
        self.assertIn("1 photo(s) the index shows a caption of", said)
        self.assertIn("1 unreadable or gone", said)
        self.assertIn("Promoted: 0 photo file(s) written", said)
        self.assertIn("Nothing was recorded", said)
        self.assertEqual(1, len(self.changes()))

        # Undone from History: the photo shows its caption again, and holds no title.
        undone = journal_service.undo(self.library, change, apply=True, fields=exiftool_fields.opened(self, EXIFTOOL))
        self.assertTrue(undone.ok, undone.errors)
        self.assertEqual(CAPTION, field_of(self.captioned, "XMP:Description"))
        self.assertIsNone(field_of(self.captioned, "XMP:Title"))
        self.assertIn("3 photo(s) the index shows a caption of", self.promote()[1])

    def test_a_file_another_program_changed_after_the_plan_is_a_conflict_left_as_it_is(self):
        def meanwhile(step):
            if step == "plan committed":
                write_outside(self.long, {"XMP:Description": "Rewritten in another program"})

        with mock.patch.object(file_changes, "_reached", side_effect=meanwhile):
            code, said = self.promote("--apply")
        self.assertEqual(1, code, said)
        self.assertIn("Promoted: 1 photo file(s) written. Conflicts: 1", said)
        self.assertEqual("Rewritten in another program", field_of(self.long, "XMP:Description"))
        self.assertIsNone(field_of(self.long, "XMP:Title"))
        self.assert_promoted(self.captioned)

    def test_a_process_killed_part_way_is_finished_by_the_next_run(self):
        with mock.patch.object(file_changes, "_reached", side_effect=crash_at("file writing", 2)):
            with self.assertRaises(Crash):
                self.promote("--apply")
        code, said = self.promote("--apply")
        self.assertEqual(0, code, said)
        self.assert_promoted(self.captioned)
        self.assert_promoted(self.long, LONG)
        self.assertEqual(["applied"], [status for _id, status in self.changes()])


if __name__ == "__main__":
    unittest.main()
