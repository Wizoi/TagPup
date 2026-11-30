"""What the review of phase 7 found in the MCP server and the maintenance scaffold.

- `photo_against_file` called nearly every real row stale: a read kept each field twice, prefixed and bare
  (`XMP:Subject`, `Subject`), and most stored rows held the prefixed spelling only -- two spellings of one value
  (findings, phase 7 review). Since stage G a read keeps grouped names alone, and a row read before holds the bare
  spelling beside each until B2 strips it: both are compared by their grouped names, a bare key the row's alone.
- It called a photo moved since its read stale, its only difference the stored SourceFile: the path the indexer read
  it at, a copy of photos.path inside raw_metadata that a move leaves as it was (2,265 rows of the four libraries,
  2026-11-30; DECISIONS 2026-11-29 keeps storing it). The compare leaves it out.
- It answered "KeyError" for a file ExifTool could not read.
- An apply whose write failed answered with the error's kind alone, not the backup it
  had already taken. Since phase 7.5 an apply takes no backup: it is one transaction,
  so a failed write leaves nothing written and no change recorded.
"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.files import field_values  # noqa: E402
import photo_rows  # noqa: E402
from tagpup.services import inspect, maintenance  # noqa: E402
from tagpup.store import db, journal, schema, taxonomy  # noqa: E402


class ALibrary(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.db_path = self.home.library("library.db")
        schema.ensure(self.db_path)
        self.library = Library(self.db_path)

    def execute(self, sql, params=()):
        conn = db.connect(self.db_path)
        try:
            cursor = conn.execute(sql, params)
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def rows(self, sql, params=()):
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()


class APhotoAgainstItsFile(ALibrary):
    def photo(self, name="a.jpg", kind="JPEG"):
        from PIL import Image
        path = os.path.join(self.home.root, "Photos", name)
        os.makedirs(os.path.dirname(path))
        Image.new("RGB", (8, 8)).save(path, kind)
        return path

    def test_a_row_that_matches_its_file_is_not_stale(self):
        exiftool = own_home.installed_exiftool()
        if not exiftool:
            self.skipTest("ExifTool is not installed")
        path = self.photo()
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            known = taxonomy.read_people_vocabulary(conn)
        finally:
            conn.close()
        record = photo_rows.read_whole(exiftool, [path], people=known)[0]
        # As a read since stage G records it: the prefixed spelling of each field only.
        prefixed = {k: v for k, v in record["raw_metadata"].items() if ":" in k}
        # As a row read before holds it, until B2 strips it: each again under its bare name.
        older = dict(prefixed, **{k.split(":")[-1]: v for k, v in prefixed.items()})
        for shape, raw in (("read since", prefixed), ("read before", older)):
            photo_id = self.execute(
                "INSERT OR REPLACE INTO photos (path, mtime, size, tags, captions, raw_metadata, document_id)"
                " VALUES (?,?,?,?,?,?,?)",
                (path, record["mtime"], record["size"], json.dumps(record["tags"]), json.dumps(record["captions"]),
                 json.dumps(raw, default=str), record.get("document_id")))
            with self.subTest(shape), field_values.opened(exiftool) as fields:
                answer = inspect.photo_against_file(self.library, photo_id, fields)
                self.assertFalse(answer["stale"], answer)
                self.assertEqual(([], len(older) - len(prefixed) if shape == "read before" else 0),
                                 (answer["raw_metadata"]["fields_differing"], answer["raw_metadata"]["only_in_row"]))

    def test_a_photo_moved_since_its_read_is_not_stale_for_the_path_its_row_kept(self):
        exiftool = own_home.installed_exiftool()
        if not exiftool:
            self.skipTest("ExifTool is not installed")
        path = self.photo()
        (record,) = photo_rows.read_whole(exiftool, [path])
        conn = db.connect(self.db_path)
        try:
            # As the indexer records the read: raw_metadata with the SourceFile it was read at.
            photo_id = photo_rows.add_read(conn, path, {k: v for k, v in record["raw_metadata"].items()
                                                        if k != "SourceFile"})
            conn.commit()
        finally:
            conn.close()
        moved = os.path.join(os.path.dirname(path), "Harbour 2019", "b.jpg")
        os.makedirs(os.path.dirname(moved))
        os.rename(path, moved)
        self.assertEqual(1, photo_rows.move(self.db_path, {path: moved})[0])
        with field_values.opened(exiftool) as fields:
            answer = inspect.photo_against_file(self.library, photo_id, fields)
        self.assertEqual((False, []), (answer["stale"], answer["raw_metadata"]["fields_differing"]), answer)

    def test_a_keyword_field_held_as_a_one_item_list_equals_the_files_text(self):
        # A bulk tag records a keyword field as a list; a fresh read of the same file records its text.
        path = self.photo()
        conn = db.connect(self.db_path)
        try:
            photo_id = photo_rows.add_read(conn, path, {"EXIF:Make": "Acme"})
            conn.commit()
        finally:
            conn.close()
        # What a bulk tag records (fields.record_keyword_fields): the keyword field as a list.
        self.execute("UPDATE photos SET raw_metadata=? WHERE id=?",
                     (json.dumps({"XMP:Subject": ["Hikes/Lakeside"], "EXIF:Make": "Acme"}), photo_id))

        class FileRead:
            def whole(self, paths, people=None):
                return [{"document_id": "", "mtime": 1.0, "size": 1, "tags": [], "captions": [], "people": [],
                         "raw_metadata": {"XMP:Subject": "Hikes/Lakeside", "EXIF:Make": "Acme"}}]

        answer = inspect.photo_against_file(self.library, photo_id, FileRead())
        self.assertEqual([], answer["raw_metadata"]["fields_differing"])

    def test_a_file_no_reader_could_be_started_for_is_said_so(self):
        # A PNG is ExifTool's to read (a JPEG is the own reader's: docs/plans/own-metadata-library.md, J2), and no
        # ExifTool can be started.
        path = self.photo("a.png", "PNG")
        photo_id = self.execute("INSERT INTO photos (path, mtime, size, tags, raw_metadata) VALUES (?,?,?,?,?)",
                                (path, 1.0, 1, "[]", "{}"))
        with field_values.opened(os.path.join(self.home.root, "no-exiftool.exe")) as fields:
            answer = inspect.photo_against_file(self.library, photo_id, fields)
        self.assertTrue(answer["file_exists"])
        self.assertFalse(answer["file_read"])
        self.assertIsNone(answer["stale"])


class AnApplyWhoseWriteFails(ALibrary):
    def test_says_so_and_leaves_nothing_written(self):
        photo = self.execute("INSERT INTO photos (path, captions) VALUES (?, '[]')",
                             (os.path.abspath("D:/Pictures/a.jpg"),))

        def plan(library):
            return maintenance.Plan(size=1, counts={"n": 1})

        def edits(planned):
            return [journal.update("photos", (photo,), {"captions": "[]"}, {"captions": '["Quay"]'})]

        with mock.patch.object(journal, "_record", side_effect=RuntimeError("database is locked")):
            result = maintenance.run(self.library, "trial", plan, edits, apply=True)
        self.assertFalse(result.ok)
        self.assertEqual(0, result.changed)
        self.assertIn("database is locked", result.errors[0][1])
        self.assertEqual([("[]",)], self.rows("SELECT captions FROM photos"))
        self.assertEqual([], self.rows("SELECT id FROM changes"))


if __name__ == "__main__":
    unittest.main()
