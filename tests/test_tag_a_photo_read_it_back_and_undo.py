"""Tag a photo, read it back from the file and the row, and undo it (scenario F1).

A person tags photos three ways -- Save on one photo, Smart Rename, and a tag added to a selection (what Apply All
Suggestions asks of change_tags) -- and expects the same of each: the file holds the keywords the app writes (whole
paths, a person filed under People, no loose parts), the row says what the file says in the shape the indexer records,
the write is one change in History, and undo puts back the file and the row. Real ExifTool on JPEGs made here; the
rows are the indexer's (photo_rows.add_read), never the helper under test.

A JPEG whose file stops short takes a tag as any photo does, its picture data untouched (DECISIONS 2026-10-15: the
whole-file scan that refused it is gone, and the tests of that refusal with it -- test_writes_refuse_cut_short_photos,
and the cut-short arms of test_bulk_edits, test_rotate_is_journaled and this file); a photo ExifTool cannot write is
an error of its own in a selection, and the rest are written, journaled and undone.

Lifted: test_tag_write_is_journaled (#266), test_tag_write_follows_the_keyword_rules (#249; its mtime == compare is
store.photos.describes now), test_single_save_and_smart_rename_are_journaled (#266), test_save_photo_rename_is_journaled
(#298; its failing rename is ASaveFromThePage's), test_a_save_is_one_session, test_a_saved_row_is_the_
indexers_shape (#251) and test_a_file_undo_waits_for_newer_changes. Each was broken in a scratch copy and this file
fails: change_tags writing the loose parts of a path (tag write), save_photo opening a second session (one session),
metadata.structure dropping the bare names (the indexer's shape), file_changes._undoable skipping the
newer-change check (undo order), save_photo's rename done outside the journal (rename after a caption).

Lifted: tests/test_tagpup_server_api.py's TestSaveMetadata and TestBulkTags (what a save and a tag write left on the
disk: a title, a tag whole and not in pieces, a deep tag, a clear, Date Taken, an add that keeps the keywords the photo
carries, a remove) -- the entry point calls these services and the pages' flow against the real routes is
test_pages_against_the_real_server's. Broken in a scratch copy and this file fails: change_tags dropping the keywords a
photo carries before it adds (an add keeps them), save_photo writing no Date Taken (one save), a remove that takes nothing off.

Lifted (#1475): test_service_save_photo (a save's Date Taken in the one write, the named face kept among the
photo's people, a new tag that may not be set refusing the save, the faces following a rename after a caption, a write
that fails answered in the Result and not raised, #299; its ExifTool was a stand-in, here it is real; #266, #276) and
test_save_reply_says_rename_failed (#884: a caption saved whose rename then fails says so in the reply, and the page's
fixture of those replies, tests/frontend/fixtures/save_replies.json, is written here: ASaveFromThePage). Broken in a scratch
copy and this file fails (2026-10-15): date_taken_fields writing no EXIF:DateTimeOriginal, save_photo setting a tag without its
check, the save route dropping `rename_failed`.

A folder's Smart Rename whose names renumber (a photo taken first, the two Smart-Renamed before it moved up one) answers a
chain, 17 -> 18 and 18 -> 19; the page's fixture of that reply, tests/frontend/fixtures/rename_replies.json, is written
here (AFolderSmartRenameFromThePage; #3330), with a swap and a rename stopped part-way (a held photo renamed, the other
part not: 500 with the names that did change; #3342).
"""
import json
import os
import stat
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exiftool_fields  # noqa: E402
import corpus  # noqa: E402
import damaged_photos  # noqa: E402
import face_rows  # noqa: E402
import page_fixtures  # noqa: E402
import page_writes  # noqa: E402
import photo_rows  # noqa: E402
import test_stale_record_precondition as S  # noqa: E402
from test_a_file_holds_what_exiftool_kept import ReadFilesCase, flip_a_picture_byte, rewritten  # noqa: E402
from test_file_journal import EXIFTOOL, ExifToolSession, field_of, keywords_of, write_outside  # noqa: E402

from tagpup.files import exiftool_session, field_values, in_place, names  # noqa: E402
from tagpup.services import file_changes, photos as photo_actions, sync, tagging  # noqa: E402
from tagpup.store import db, photos as store_photos  # noqa: E402

PRESERVED = "XMP-xmpMM:PreservedFileName"

#: The JPEG marker the compressed picture data starts after (start of scan).
START_OF_SCAN = bytes([0xFF, 0xDA])


def picture_of(path):
    """The bytes of a JPEG from its start-of-scan marker to its end: the picture, which a write of tags never touches."""
    with open(path, "rb") as handle:
        data = handle.read()
    return data[data.index(START_OF_SCAN):]


def as_list(value):
    return value if isinstance(value, list) else ([value] if value else [])


class TaggingAPhoto(ReadFilesCase):
    def row_stamp(self, path):
        return self.rows("SELECT mtime, size FROM photos WHERE path = ?", (path,))[0]

    def assert_row_describes_file(self, path):
        stat = os.stat(path)
        self.assertTrue(store_photos.describes(*self.row_stamp(path), (stat.st_mtime, stat.st_size)),
                        "the row does not describe the file it was saved from")

    def test_a_tag_added_to_a_selection_is_written_by_the_rules_and_undone(self):
        for row in [(1, "People", "People", None, 1), (2, "People/Rowan Thackeray", "Rowan Thackeray", 1, 1)]:
            self.execute("INSERT INTO tag_taxonomy (id, tag, name, parent_id, has_face) VALUES (?, ?, ?, ?, ?)", row)
        a, b = self.make_read("a.jpg", ("Places/Harbour",)), self.make_read("b.jpg", ("Beach", "Relay"))
        captions = {path: field_of(path, "XMP:Description") for path in (a, b)}

        result = tagging.change_tags(self.library, [a, b], ["Activity/Rowing", "People/Rowan Thackeray"], [], exiftool_fields.opened(self, EXIFTOOL))

        self.assertEqual([], result.errors)
        with ExifToolSession(executable=EXIFTOOL) as et:
            found = et.get_tags([a], tags=["XMP:Subject", "XMP:HierarchicalSubject"])[0]
        self.assertEqual({"Places/Harbour", "Activity/Rowing", "People/Rowan Thackeray"},
                         set(as_list(found.get("XMP:HierarchicalSubject"))))
        for loose in ("Activity", "Rowing", "People", "Rowan Thackeray"):
            self.assertNotIn(loose, as_list(found.get("XMP:Subject")), "a path was also written in parts")
        self.assertEqual(sorted(keywords_of(a)), self.indexed(a), "the row says what the file says")
        self.assertIn("People/Rowan Thackeray", self.indexed(a))
        self.assertEqual(["Activity/Rowing", "Beach", "People/Rowan Thackeray", "Relay"], keywords_of(b))
        self.assert_row_describes_file(a)
        change = self.last_change()
        self.assertEqual([(tagging.ADD_TO_ALL, "applied")],
                         self.rows("SELECT operation, status FROM changes WHERE id = ?", (change,)))
        self.assertEqual(["done", "done"], self.states(change))
        self.assertEqual([], [name for name in os.listdir(self.folder) if name.endswith("_original")],
                         "ExifTool kept a copy beside a file: the journal is the way back")

        undone = self.undo(change)

        self.assertEqual((2, []), (undone.changed, undone.errors))
        self.assertEqual(["Places/Harbour"], keywords_of(a))
        self.assertEqual(["Beach", "Relay"], keywords_of(b))
        self.assertEqual(["Beach", "Relay"], self.indexed(b))
        self.assertEqual(captions, {path: field_of(path, "XMP:Description") for path in (a, b)})
        self.assert_row_describes_file(b)

    def test_a_remove_takes_off_only_what_it_names_and_a_save_with_no_tags_clears_the_photo(self):
        a, b = self.make_read("a.jpg", ("Beach", "Relay")), self.make_read("b.jpg", ("Beach",))

        result = tagging.change_tags(self.library, [a, b], [], ["Beach"], exiftool_fields.opened(self, EXIFTOOL))

        self.assertEqual([], result.errors)
        self.assertEqual((["Relay"], []), (keywords_of(a), keywords_of(b)))
        self.assertEqual(["Relay"], self.indexed(a))
        self.assertTrue(tagging.save_photo(self.library, a, "", [], None, exiftool_fields.opened(self, EXIFTOOL), "",
                                           base=page_writes.base(self.library, a)).ok)
        self.assertEqual([], keywords_of(a))

    def damaged(self, name, shape):
        """A photo of noise holding Beach, then damaged as a copy that stopped leaves it -- `cut` short, or with its
        second half `zeros` in a file of its full size -- and its row as the indexer leaves it after reading it. The photo
        before its damage is made once and kept (tests/corpus.py)."""
        path = corpus.noise_jpeg(os.path.join(self.folder, name), 7, (480, 360),
                                 {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"]}, EXIFTOOL)
        with open(path, "rb") as handle:
            whole = handle.read()
        half = len(whole) // 2
        with open(path, "wb") as handle:
            handle.write(whole[:-damaged_photos.CUT] if shape == "cut" else whole[:half] + bytes(len(whole) - half))
        conn = db.connect(self.library.path)
        try:
            photo_rows.add_read(conn, path, {"XMP:Subject": ["Beach"], "IPTC:Keywords": ["Beach"]})
            conn.commit()
        finally:
            conn.close()
        return path

    def test_a_photo_cut_short_takes_a_tag_and_keeps_its_picture_and_undo_takes_it_off(self):
        for shape in ("cut", "zeros"):
            with self.subTest(shape):
                self.takes_a_tag(self.damaged("%s.jpg" % shape, shape), self.make_read("whole %s.jpg" % shape))

    def takes_a_tag(self, cut, whole):
        picture = picture_of(cut)

        result = tagging.change_tags(self.library, [cut, whole], ["Activity/Rowing"], [], exiftool_fields.opened(self, EXIFTOOL))

        self.assertEqual((2, [], []), (result.changed, result.errors, result.skipped), result.message())
        self.assertEqual(["Activity/Rowing", "Beach"], keywords_of(cut), "read back from the file")
        self.assertEqual(["Activity/Rowing", "Beach"], self.indexed(cut), "the row says what the file says")
        self.assertEqual(picture, picture_of(cut), "the picture data after the start of scan changed")
        self.assert_row_describes_file(cut)
        saved = tagging.save_photo(self.library, cut, "", ["Activity/Rowing", "Beach", "Places/Quay"], None, exiftool_fields.opened(self, EXIFTOOL), "",
                                   base=page_writes.base(self.library, cut))
        self.assertEqual((True, 1), (saved.ok, saved.changed), saved.message())
        self.assertEqual(["Activity/Rowing", "Beach", "Places/Quay"], keywords_of(cut))
        self.assertEqual(picture, picture_of(cut))

        self.assertEqual(1, self.undo(self.last_change()).changed)
        undone = self.undo(result.details["change"])

        self.assertEqual((2, []), (undone.changed, undone.errors))
        self.assertEqual((["Beach"], ["Beach"]), (keywords_of(cut), self.indexed(cut)))
        self.assertEqual(picture, picture_of(cut))

    def test_a_photo_exiftool_cannot_write_is_its_own_error_and_the_rest_are_written_and_undone(self):
        """A read-only file (copied off a disc, say) in a writable folder: ExifTool writes its new file beside it, and
        the move over it fails (field_values.NOT_MOVED). A bulk edit goes on past it."""
        a, b, c = self.make_read("a.jpg"), self.make_read("b.jpg"), self.make_read("c.jpg")
        os.chmod(b, stat.S_IREAD)
        self.addCleanup(self.writable_again)
        with open(b, "rb") as handle:
            held = handle.read()
        row = self.rows("SELECT tags, mtime, size FROM photos WHERE path = ?", (b,))

        result = tagging.change_tags(self.library, [a, b, c], ["Activity/Rowing"], [], exiftool_fields.opened(self, EXIFTOOL), stop_at_first_error=False)

        self.assertEqual(2, result.changed, result.message())
        self.assertEqual([b], [path for path, _why in result.errors], "the photo it failed, by itself")
        self.assertIn("the new file was removed and the photo is as it was", str(result.errors[0][1]))
        self.assertNotIn(self.folder, str(result.errors[0][1]), "a photo is named by its id, never by its path")
        for path in (a, c):
            self.assertEqual(["Activity/Rowing", "Beach"], keywords_of(path))
            self.assertEqual(["Activity/Rowing", "Beach"], self.indexed(path))
        with open(b, "rb") as handle:
            self.assertEqual(held, handle.read(), "the file it could not write changed")
        self.assertEqual(row, self.rows("SELECT tags, mtime, size FROM photos WHERE path = ?", (b,)), "its row changed")
        change = result.details["change"]
        self.assertEqual(["done", "done"], self.states(change), "the failed file is not left in the change")
        self.assertEqual("applied", self.status(change))

        undone = self.undo(change)

        self.assertEqual((2, []), (undone.changed, undone.errors))
        for path in (a, b, c):
            self.assertEqual(["Beach"], keywords_of(path))
            self.assertEqual(["Beach"], self.indexed(path))

    def test_a_selection_that_stops_at_its_first_error_stops_at_a_read_only_file(self):
        """change_tags' default (Apply All, a tag added to a selection): a read-only file is a write error, and the run
        stops there, the photos after it not written."""
        a, b, c = self.make_read("a.jpg"), self.make_read("b.jpg"), self.make_read("c.jpg")
        os.chmod(b, stat.S_IREAD)
        self.addCleanup(self.writable_again)

        result = tagging.change_tags(self.library, [a, b, c], ["Activity/Rowing"], [], exiftool_fields.opened(self, EXIFTOOL))

        self.assertEqual((1, [b]), (result.changed, [path for path, _why in result.errors]), result.message())
        self.assertEqual(["Activity/Rowing", "Beach"], keywords_of(a))
        self.assertEqual(["Beach"], keywords_of(c), "a photo after the read-only file was written")
        self.assertEqual(["Beach"], self.indexed(c))

    def writable_again(self):
        """The photo marked read-only is made writable again, so the home goes after."""
        for name in os.listdir(self.folder):
            os.chmod(os.path.join(self.folder, name), stat.S_IREAD | stat.S_IWRITE)

    def test_a_write_exiftool_fails_after_deleting_the_original_leaves_its_temporary_file_alone(self):
        """#1410: ExifTool can fail after deleting the original ("Error renaming temporary file after deleting
        original"), and then its temporary file is the photo's only copy: nothing here deletes it. file_changes'
        removed_scratch is asked only when ExifTool refuses for a scratch file already there, and leaves one whose photo
        is gone (rule 2, DECISIONS 2026-10-29). Stood in for: the one command of b's write does what that failure does.
        ExifTool's rewrite (`rewritten`), as a save is that the own writer refuses or whose change does not fit: its
        patch runs no ExifTool command."""
        a, b = self.make_read("a.jpg"), self.make_read("b.jpg")
        with open(b, "rb") as handle:
            held = handle.read()
        temporary = b + "_exiftool_tmp"
        real = ExifToolSession.set_tags

        def failing_after_deleting(session, files, *args, **kwargs):
            if files == [b]:
                with open(temporary, "wb") as handle:
                    handle.write(held)
                os.remove(b)
                raise exiftool_session.ExifToolFailed(
                    1, b"", b"Error: Error renaming temporary file after deleting original - " + b.encode(), files)
            return real(session, files, *args, **kwargs)

        with rewritten(), mock.patch.object(ExifToolSession, "set_tags", failing_after_deleting):
            result = tagging.change_tags(self.library, [a, b], ["Activity/Rowing"], [], exiftool_fields.opened(self, EXIFTOOL),
                                         stop_at_first_error=False)

        self.assertEqual(([b], 1), ([path for path, _why in result.errors], result.changed), result.message())
        self.assertIn("after deleting original", str(result.errors[0][1]))
        with open(temporary, "rb") as handle:
            self.assertEqual(held, handle.read(), "the only copy of the photo was deleted")
        self.assertEqual(["Activity/Rowing", "Beach"], keywords_of(a))
        # b's file is not what the plan read now (it is gone): a conflict, which nothing settles by writing it.
        self.assertEqual(["done", "conflict"], self.states(result.details["change"]))

    def test_a_save_the_own_writer_refuses_with_no_exiftool_to_start_fails_its_photo_and_leaves_its_file(self):
        # A change of a JPEG in fields the own writer writes starts no ExifTool before its record (Fields.ready_to_write,
        # J2); this one's patch is refused (no Exif IFD to hold DateTimeOriginal), and the rewrite's ExifTool will not
        # start (its program gone, refused by the machine): the photo's failure after the change's record, its file
        # settled by its bytes, untouched, and the change, which wrote nothing, not kept.
        a = self.make_read("a.jpg")
        with open(a, "rb") as handle:
            before = handle.read()
        starts = []

        def will_not_start(*args, **kwargs):
            starts.append(args)
            raise FileNotFoundError("[WinError 2] The system cannot find the file specified")
        base = page_writes.base(self.library, a)
        with mock.patch.object(exiftool_session, "ExifToolSession", side_effect=will_not_start):
            result = tagging.save_photo(self.library, a, "Quay at dusk", ["Beach"], "2019-06-15T10:30:00",
                                        exiftool_fields.opened(self, EXIFTOOL), "", base=base)
        self.assertEqual((False, 0, 1), (result.ok, result.changed, len(starts)), result.message())
        self.assertIn("cannot find the file", str(result.errors))
        with open(a, "rb") as handle:
            self.assertEqual(before, handle.read(), "the photo was written")
        self.assertEqual(([], []), (self.rows("SELECT id FROM changes WHERE operation = 'save photo'"),
                                    self.rows("SELECT id FROM change_files")), "a change that wrote nothing was kept")

    def test_an_undo_with_no_exiftool_to_start_is_refused_whole_and_undone_once_it_starts(self):
        # A file whose patch is refused (stood in here) is rewritten through ExifTool (until J3a), and its ExifTool will
        # not start: the undo is refused in words before anything is marked, the file and the change as they were, and
        # undone once ExifTool starts. Fails on the code before, where the undo read the JPEG with no ExifTool and the
        # rewrite's failed start marked the file a conflict and the change undone, holding what the change left.
        a = self.make_read("a.jpg")
        base = page_writes.base(self.library, a)
        saved = tagging.save_photo(self.library, a, "Quay at dusk", ["Beach"], "2019-06-15T10:30:00",
                                   exiftool_fields.opened(self, EXIFTOOL), "", base=base)
        self.assertTrue(saved.ok, saved.message())
        change = saved.details["change"]
        with open(a, "rb") as handle:
            before = handle.read()

        def will_not_start(*args, **kwargs):
            raise FileNotFoundError("[WinError 2] The system cannot find the file specified")
        with mock.patch.object(exiftool_session, "ExifToolSession", side_effect=will_not_start), \
                mock.patch.object(in_place, "patch_jpeg", return_value=None):
            refused = self.undo(change)
        self.assertEqual((False, 0), (refused.ok, refused.changed))
        self.assertIn(field_values.NOT_STARTED_TO_WRITE, refused.message())
        with open(a, "rb") as handle:
            self.assertEqual(before, handle.read(), "the photo was written")
        self.assertEqual((["done"], [("applied",)]), (self.states(change), self.rows(
            "SELECT status FROM changes WHERE id = ?", (change,))))

        undone = self.undo(change)
        self.assertEqual((True, 1), (undone.ok, undone.changed), undone.message())
        self.assertEqual(["undone"], self.states(change))

    def test_one_save_is_one_change_one_session_a_row_as_the_indexer_makes_it_and_undone(self):
        a = self.make_read("a.jpg")
        db.write_with_connection(self.library.path, lambda conn: face_rows.add_face(conn, a, name="Rowan Thackeray",
                                                                                 name_source="manual"))
        real = exiftool_session.ExifToolSession
        sessions, reads, writes = [], [], []

        def counted(*args, **kwargs):
            session = real(*args, **kwargs)
            sessions.append(session)
            get, put = real.get_tags, real.set_tags
            session.get_tags = lambda *a, **k: reads.append(a) or get(session, *a, **k)
            session.set_tags = lambda *a, **k: writes.append(a) or put(session, *a, **k)
            return session

        base = page_writes.base(self.library, a)
        with mock.patch.object(exiftool_session, "ExifToolSession", side_effect=counted):
            result = tagging.save_photo(self.library, a, "Quay at dusk", ["Beach", "Places/Quay/Pier"],
                                        "2019-06-15T10:30:00", exiftool_fields.opened(self, EXIFTOOL), "", base=base)

        self.assertEqual((True, 1), (result.ok, result.changed), result.message())
        self.assertEqual("2019:06:15 10:30:00", str(field_of(a, "EXIF:DateTimeOriginal")))
        # One write, ExifTool's rewrite of the photo: the own writer, which runs no ExifTool command, refuses this save
        # (the photo's EXIF block has no Exif IFD to hold DateTimeOriginal: tagpup.files.segment_edits). Still one
        # session and one change; no ExifTool read: the read before and the read back are the own reader's (J2).
        self.assertEqual((1, 0, 1), (len(sessions), len(reads), len(writes)), "sessions, reads, writes of one save")
        self.assertEqual([True], [files == [a] for files, *_rest in writes], "the photo")
        conn = db.connect(db.readonly_uri(self.library.path), uri=True)
        try:
            self.assertEqual(["Rowan Thackeray"], face_rows.people_of(conn, a), "the named face was dropped from the people")
        finally:
            conn.close()
        change = self.last_change()
        self.assertEqual(change, result.details["change"])
        self.assertEqual(("save photo", "applied", ["done"]),
                         (self.rows("SELECT operation FROM changes WHERE id = ?", (change,))[0][0],
                          self.status(change), self.states(change)))
        self.assertEqual(["Beach", "Places/Quay/Pier"], keywords_of(a), "a deep tag whole, no level of it alone")
        raw = json.loads(self.rows("SELECT raw_metadata FROM photos WHERE path = ?", (a,))[0][0])
        self.assertEqual(photo_rows.read_whole(EXIFTOOL, [a])[0]["raw_metadata"], raw)
        self.assertEqual("Quay at dusk", raw["XMP:Title"])
        self.assertEqual([], [key for key in raw if ":" not in key and key != "SourceFile"],
                         "a read records grouped names only")
        written = os.stat(a).st_mtime_ns
        # The row of a file that holds the save already is made to say what the file holds: a row left saying another
        # title is put right by the save that writes nothing (the read of the caption fields under bare names broke
        # it: "Could not record what 1 file(s) hold", and the row stayed).
        db.write_with_connection(self.library.path, lambda conn: conn.execute(
            "UPDATE photos SET raw_metadata = ? WHERE path = ?",
            (json.dumps(dict(raw, **{"XMP:Title": "Quay at noon"})), a)))
        with self.assertNoLogs(file_changes.logger.name, level="WARNING"):
            again = tagging.save_photo(self.library, a, "Quay at dusk", ["Beach", "Places/Quay/Pier"],
                                       "2019-06-15T10:30:00", exiftool_fields.opened(self, EXIFTOOL), "", base=result.details["base"])
        self.assertEqual((True, 0, None, written), (again.ok, again.changed, again.details["change"],
                                                    os.stat(a).st_mtime_ns), "a file holding it all was written")
        followed = json.loads(self.rows("SELECT raw_metadata FROM photos WHERE path = ?", (a,))[0][0])
        self.assertEqual("Quay at dusk", followed["XMP:Title"],
                         "the row of a file holding the save already was not made to say what it holds")
        # The whole row as a fresh scan stores it: a keyword field holding one keyword a text, as the scan cleans it,
        # not a list of one.
        self.assertEqual(photo_rows.read_whole(EXIFTOOL, [a])[0]["raw_metadata"], followed,
                         "the row a save that wrote nothing followed is not the row a scan makes of the file")

        undone = self.undo(change)

        self.assertEqual((1, []), (undone.changed, undone.errors))
        self.assertEqual(["Beach"], keywords_of(a))
        self.assertEqual((None, None), (field_of(a, "XMP:Title"), field_of(a, "IPTC:ObjectName")))
        self.assertEqual(["Beach"], self.indexed(a))

    def test_a_save_takes_a_date_refuses_a_tag_it_may_not_set_and_answers_a_write_that_fails(self):
        a = self.make_read("a.jpg")
        base = page_writes.base(self.library, a)
        refused = tagging.save_photo(self.library, a, "Start", ["Beach", "Places|Harbour"], None, exiftool_fields.opened(self, EXIFTOOL), "", base=base)
        self.assertIn('"|"', refused.refused)
        self.assertEqual((["Beach"], None), (keywords_of(a), field_of(a, "XMP:Title")), "a refused save wrote")
        timed = tagging.save_photo(self.library, a, "Start", ["Beach"], "2019-06-15T10:30:07", exiftool_fields.opened(self, EXIFTOOL), "", base=base)
        self.assertTrue(timed.ok, timed.message())
        self.assertEqual("2019:06:15 10:30:07", str(field_of(a, "EXIF:DateTimeOriginal")), "the date in the same write")
        os.chmod(a, stat.S_IREAD)
        self.addCleanup(self.writable_again)
        failed = tagging.save_photo(self.library, a, "Finish", ["Beach"], None, exiftool_fields.opened(self, EXIFTOOL), "", base=timed.details["base"])
        # #299: the route answers from the Result: a write that fails is in it, not raised.
        self.assertEqual((False, 0, None), (failed.ok, failed.changed, failed.refused))
        self.assertIn("the new file was removed and the photo is as it was", failed.message())

    def test_a_save_stopped_once_its_file_is_done_leaves_the_row_whole_as_the_indexer_makes_it(self):
        """#1368: a save's row is recorded once, whole and stamped, in the transaction that marks its file done. It was
        recorded a second time after the write, so a save stopped in between left a row of the fields written alone."""
        a = self.make_read("a.jpg")

        def stopped(step):
            if step == "file recorded":
                raise KeyboardInterrupt("the server was closed")

        with mock.patch.object(file_changes, "_reached", side_effect=stopped), self.assertRaises(KeyboardInterrupt):
            tagging.save_photo(self.library, a, "Quay at dusk", ["Beach", "Places/Quay"], "2019-06-15T10:30:00", exiftool_fields.opened(self, EXIFTOOL), "",
                               base=page_writes.base(self.library, a))

        raw = json.loads(self.rows("SELECT raw_metadata FROM photos WHERE path = ?", (a,))[0][0])
        self.assertEqual(photo_rows.read_whole(EXIFTOOL, [a])[0]["raw_metadata"], raw)
        self.assertEqual(["Beach", "Places/Quay"], self.indexed(a))
        self.assert_row_describes_file(a)

    def test_a_photo_given_an_identity_elsewhere_is_saved_then_renamed_elsewhere_and_sync_follows_it(self):
        """#1469: a save records its row from the file read back whole, its DocumentID column too. The column was set
        only when a DocumentID was written, so a photo another program gave one after it was indexed kept a NULL
        column; renamed by another program, sync found no row to follow it by and its row was left missing."""
        a = self.make_read("IMG_0001.jpg")
        write_outside(a, {"XMP-xmpMM:DocumentID": "xmp.did:5b2c-quay"})
        photo_id = self.rows("SELECT id FROM photos WHERE path = ?", (a,))[0][0]

        self.assertTrue(tagging.save_photo(self.library, a, "Quay at dusk", ["Beach"], None, exiftool_fields.opened(self, EXIFTOOL), "",
                                           base=page_writes.base(self.library, a)).ok)

        self.assertEqual([("xmp.did:5b2c-quay",)], self.rows("SELECT document_id FROM photos WHERE path = ?", (a,)),
                         "the row took the file whole but not its identity")
        renamed = os.path.join(self.folder, "Quay.jpg")
        os.rename(a, renamed)   # another program renames it

        with field_values.opened(EXIFTOOL) as fields:
            result = sync.sync(self.library, folder=self.folder, apply=True, fields=fields)

        self.assertEqual([(photo_id, renamed)], self.rows("SELECT id, path FROM photos"), result.message())

    def test_a_caption_that_renames_the_photo_is_a_change_that_undo_reverses_with_the_row(self):
        a = self.make_read("IMG_0001.jpg")
        renamed = photo_actions.smart_rename(self.library, [a], "Regatta", "{grouping} - {index}",
                                             exiftool_fields.opened(self, EXIFTOOL)).details["updated_paths"][a]
        db.write_with_connection(self.library.path, lambda conn: face_rows.add_face(conn, renamed, name="Rowan Thackeray",
                                                                                 name_source="manual"))
        result = tagging.save_photo(self.library, renamed, "Start", ["Beach"], None, exiftool_fields.opened(self, EXIFTOOL),
                                    "{grouping} - {index} - {caption}", base=page_writes.base(self.library, renamed))
        new = os.path.join(self.folder, "Regatta - 1 - Start.jpg")
        self.assertEqual((new, True), (result.details["new_path"], result.details["renamed"]))
        self.assertEqual([(new,)], self.rows("SELECT p.path FROM faces f JOIN photos p ON p.id = f.photo_id"),
                         "the face stayed at the old name")
        change = self.rows("SELECT change_id FROM change_files WHERE new_path = ?", (new,))[0][0]
        self.assertEqual(("done", [new]), (self.rows("SELECT state FROM change_files WHERE new_path = ?", (new,))[0][0],
                                           [r[0] for r in self.rows("SELECT path FROM photos")]))
        self.assertEqual(1, self.undo(change).changed)
        self.assertEqual([renamed], [r[0] for r in self.rows("SELECT path FROM photos")])
        self.assertEqual(["Regatta - 1.jpg"], os.listdir(self.folder))


#: The replies of a save the page test reads (tests/frontend/rename-failed.test.mjs).
SAVE_REPLIES = page_fixtures.path_of("save_replies.json")


@unittest.skipIf(S.EXIFTOOL is None, "ExifTool not installed")
class ASaveFromThePage(S.Fresh):
    """A caption saved on a Smart-Renamed photo whose rename then fails says so (#884): the save wrote the caption, the
    follow-up rename failed (a locked file, a held share), and the reply said only `success`. The reply carries
    `rename_failed`, and the page's test answers from the replies written here."""

    def smart_renamed(self, seed=1):
        path, photo_id = self.make("Regatta - 1.jpg", seed, ["Trips/Coast"])
        S.write_into(path, **{PRESERVED: "IMG_0001.jpg"})
        return path, self.record(photo_id)

    def test_a_locked_file_keeps_its_name_and_the_reply_says_why(self):
        path, record = self.smart_renamed()
        refused = names.RenameFailed("The file is open in another program (held by Viewer)", [])
        with mock.patch("tagpup.files.names.rename_all", side_effect=refused):
            reply = self.save(record, title="Start line")
        body = page_writes.saved(reply.get_json())
        self.assertEqual((200, True, path), (reply.status_code, body["success"], body["new_path"]), reply.data)
        self.assertIn("held by Viewer", body["rename_failed"])
        self.assertEqual("Start line", S.title_in(path))

    def test_a_save_that_renames_or_attempts_no_rename_has_no_warning(self):
        path, record = self.smart_renamed()
        taken = os.path.join(self.folder, "Regatta - 1 - Start line.jpg")
        S.damaged_photos.whole_jpeg(taken, seed=77)       # the name the caption wants is taken: a free one is chosen
        renamed = page_writes.saved(self.save(record, title="Start line").get_json())
        self.assertIsNone(renamed["rename_failed"])
        self.assertTrue(renamed["new_path"].endswith("Regatta - 1 - Start line_1.jpg"), renamed["new_path"])
        plain, plain_id = self.make("IMG_0002.jpg", 3, ["Trips/Coast"])
        reply = page_writes.saved(self.save(self.record(plain_id), title="A caption").get_json())
        self.assertIsNone(reply["rename_failed"])
        self.assertEqual(plain, reply["new_path"])

    def test_a_rename_onto_a_name_the_index_already_holds_is_said_in_the_log(self):
        # #3310: the file is renamed, but the index already had rows at that name (its file gone), so no row moves; nothing said so.
        path, record = self.smart_renamed()
        other, _other_id = self.make("Regatta - 1 - Start line.jpg", 5, ["Trips/Coast"])
        os.remove(other)
        with self.assertLogs("tagpup.services.tagging", "WARNING") as logged:
            body = page_writes.saved(self.save(record, title="Start line").get_json())
        self.assertTrue(body["success"], body)
        self.assertIn("already had rows at the new name", "\n".join(logged.output))

    def flipping_once(self, path):
        """A stand-in for file_changes._reached that changes a picture byte of the photo's new file the first time it is
        written (what the owner's PC did, #2377): the write is discarded and made again. The new file is ExifTool's
        rewrite's: a write that is to make one is `rewritten` (the own writer's patch makes none)."""
        scratch, flipped = exiftool_session.scratch_of(path), []

        def reached(step):
            if step == file_changes.SCRATCH_WRITTEN and not flipped:
                flipped.append(step)
                flip_a_picture_byte(scratch)
        return mock.patch.object(file_changes, "_reached", side_effect=reached)

    def test_a_save_and_a_turn_made_again_say_how_many_writes_were(self):
        path, photo_id = self.make("IMG_0003.jpg", 5, ["Trips/Coast"])
        forced = rewritten()
        forced.start()
        self.addCleanup(forced.stop)
        with self.flipping_once(path), self.assertLogs(file_changes.logger, "WARNING"):
            saved = self.save(self.record(photo_id), title="A caption")
        self.assertEqual((200, 1), (saved.status_code, saved.get_json()["pictures_refused"]), saved.data)
        self.assertEqual("A caption", S.title_in(path))
        with self.flipping_once(path), self.assertLogs(file_changes.logger, "WARNING"):
            turned = self.post("/photo/rotate", {"path": path, "direction": "right"})
        self.assertEqual((200, 1), (turned.status_code, turned.get_json()["pictures_refused"]), turned.data)
        quiet = self.save(self.record(photo_id), title="Another caption").get_json()
        self.assertNotIn("pictures_refused", quiet)

    def sent(self, record, **changes):
        """The reply of the page's save of `record` as the page sends it (web/common/photo-write.js postPhotoMetadata):
        op `set` on the one entry point, the photo named by its path and id."""
        own = {"id": record["id"], "title": record.get("title", ""), "tags": record["tags"],
               "stamp": {"mtime": record["mtime"], "size": record["size"]},
               "base": {"tags": record["tags"], "title": record.get("title", "")}, **changes}
        return self.post("/photos/write", {"op": "set", "changes": {record["path"]: own}})

    def test_the_replies_the_page_reads_are_written_for_its_test(self):
        # Each reply as the route made it, and its status (`status`, by name): a save that wrote (`no_rename`), whose
        # rename failed, whose picture changed and was written again; one that saved a Date Taken (`dated`: its `taken`
        # and its `order`, the place the page moves it to); one that saved a caption (`captioned`: its base's caption); a turn; a save from a base the file no longer holds
        # (`changed_on_disk`, refused 409); a save of a read-only file ExifTool could not write (`not_written`); a save
        # that puts a person on a photo whose one face is unnamed, which names it (`named_a_face`: its `named_faces`); a
        # caption on a photo left with no title (`caption_needs_title`) and a title cleared under a caption
        # (`title_under_caption`), each refused 400 with the sentence the page says before it sends one.
        path, record = self.smart_renamed()
        refused = names.RenameFailed("The file is open in another program (held by Viewer)", [])
        replies = {}
        with mock.patch("tagpup.files.names.rename_all", side_effect=refused):
            replies["rename_failed"] = self.sent(record, title="Start line")
        plain, plain_id = self.make("IMG_0002.jpg", 3, ["Trips/Coast"])
        replies["no_rename"] = self.sent(self.record(plain_id), title="A caption")
        again, again_id = self.make("IMG_0003.jpg", 5, ["Trips/Coast"])
        with rewritten(), self.flipping_once(again), self.assertLogs(file_changes.logger, "WARNING"):
            replies["picture_changed"] = self.sent(self.record(again_id), title="A caption")
        with rewritten(), self.flipping_once(again), self.assertLogs(file_changes.logger, "WARNING"):
            replies["rotated_picture_changed"] = self.post("/photo/rotate", {"path": again, "direction": "left"})
        _stale, stale_id = self.make("IMG_0004.jpg", 7, ["Trips/Coast"])
        replies["changed_on_disk"] = self.sent(self.record(stale_id), title="A caption",
                                               base={"tags": ["Trips/Lakes"], "title": ""})
        locked, locked_id = self.make("IMG_0005.jpg", 9, ["Trips/Coast"])
        held = self.record(locked_id)
        os.chmod(locked, stat.S_IREAD)
        self.addCleanup(os.chmod, locked, stat.S_IREAD | stat.S_IWRITE)
        replies["not_written"] = self.sent(held, title="A caption")
        replies["dated"] = self.sent(self.record(plain_id), date_taken="2019-03-02T09:15")
        captioned = self.record(plain_id)
        replies["captioned"] = self.sent(captioned, caption="Gulls over the slipway",
                                         base={"tags": captioned["tags"], "title": captioned["title"],
                                               "caption": captioned["caption"]})
        faced, faced_id = self.make("IMG_0006.jpg", 11, ["Trips/Coast"])
        conn = db.connect(self.library.path)
        try:
            face_rows.person_of(conn, "Marlo Pennick")      # a person at the top of the tree: their tag is the name
            face_id = face_rows.add_face(conn, faced)
            conn.commit()
        finally:
            conn.close()
        replies["named_a_face"] = self.sent(self.record(faced_id), tags=["Trips/Coast", "Marlo Pennick"])
        self.assertEqual([{"id": face_id, "name": "Marlo Pennick"}], replies["named_a_face"].get_json().get("named_faces"),
                         replies["named_a_face"].data)
        _untitled, untitled_id = self.make("IMG_0007.jpg", 13, ["Trips/Coast"])
        untitled = self.record(untitled_id)
        replies["caption_needs_title"] = self.sent(untitled, caption="Gulls over the slipway",
                                                   base={"tags": untitled["tags"], "title": "", "caption": ""})
        captioned_path, captioned_id = self.make("IMG_0008.jpg", 15, ["Trips/Coast"])
        S.write_into(captioned_path, **{"XMP:Title": "Pier at noon", "XMP:Description": "The whole crew rowing out"})
        replies["title_under_caption"] = self.sent(self.record(captioned_id), title="")
        found = {name: reply.get_json() for name, reply in replies.items()}
        for each in found.values():
            # The photo a save wrote is named in the page's test by the path it sends (harness.mjs savedAs).
            owns = list(each["written"].values()) if "written" in each else [each]
            for own in owns:
                own.update(mtime=1, size=1)
                if "new_path" in own:
                    own["new_path"] = os.path.basename(own["new_path"])
            if each.get("written"):
                each["written"] = {"PHOTO": owns[0]}
            for error in each.get("errors", []):
                error["path"] = "PHOTO"
        found["status"] = {name: reply.status_code for name, reply in replies.items()}
        text = json.dumps(found, sort_keys=True, indent=1) + "\n"
        self.assertNotIn(json.dumps(self.home.root)[1:-1], text, "a path of the test's home left in")
        page_fixtures.hold_to(self, SAVE_REPLIES, text, "tests.test_tag_a_photo_read_it_back_and_undo", "the photo panel's save")


#: The replies of a folder's Smart Rename the page test reads (tests/frontend/scenario-a-write-reaches-every-scan-kept.test.mjs).
RENAME_REPLIES = page_fixtures.path_of("rename_replies.json")


@unittest.skipIf(S.EXIFTOOL is None, "ExifTool not installed")
class AFolderSmartRenameFromThePage(S.Fresh):
    """A folder's Smart Rename as the page sends it (web/tagpup/rename.js: the folder, the photos selected, a grouping),
    through the real route, its reply written for the page's test."""

    def test_the_chained_swapped_and_part_way_rename_replies_the_page_reads_are_written_for_its_test(self):
        # `chained`: a photo taken before two already Smart-Renamed takes the first number, and each of the two moves up
        # one, so an old name of one is the new name of another (live: 1 of 11 folder Smart Renames in photo_index). The
        # folder scanned first, as the page opened it (the route orders the photos by the Date Taken of that scan).
        sent = []
        for name, seed, taken in (("IMG_0001.jpg", 1, "2020:06:01 10:00:00"), ("Regatta - 1.jpg", 2, "2020:06:01 10:10:00"),
                                  ("Regatta - 2.jpg", 3, "2020:06:01 10:20:00")):
            path, _photo_id = self.make(name, seed, ["Trips/Coast"])
            S.write_into(path, DateTimeOriginal=taken)
            sent.append(path)
        self.assertEqual(200, self.api("/folder/scan", query_string={"path": self.folder}).status_code)
        reply = self.post("/folder/rename-photos", {"folder_path": self.folder, "photo_paths": sent, "grouping": "Regatta"})
        body = reply.get_json()
        self.assertEqual((200, True), (reply.status_code, body["success"]), body)
        moved = {os.path.basename(old): os.path.basename(new) for old, new in body["updated_paths"].items()}
        self.assertEqual({"IMG_0001.jpg": "Regatta - 1.jpg", "Regatta - 1.jpg": "Regatta - 2.jpg",
                          "Regatta - 2.jpg": "Regatta - 3.jpg"}, moved, "not a chain")
        for record in body["updated_photos"]:
            record.update(mtime=1, size=1)
        replies = {"chained": {"status": reply.status_code, "reply": body}}
        # `swapped`: the first two dated again in the other order, each takes the other's name.
        named = {os.path.basename(new): new for new in body["updated_paths"].values()}
        S.write_into(named["Regatta - 1.jpg"], DateTimeOriginal="2020:06:01 10:15:00")
        S.write_into(named["Regatta - 2.jpg"], DateTimeOriginal="2020:06:01 10:05:00")
        # Scanned again as the page's Refresh does (force), so the route orders them by the dates written.
        self.assertEqual(200, self.api("/folder/scan", query_string={"path": self.folder, "force": "true"}).status_code)
        reply = self.post("/folder/rename-photos", {"folder_path": self.folder, "grouping": "Regatta",
                                                    "photo_paths": [named["Regatta - 1.jpg"], named["Regatta - 2.jpg"]]})
        body = reply.get_json()
        self.assertEqual((200, True), (reply.status_code, body["success"]), body)
        moved = {os.path.basename(old): os.path.basename(new) for old, new in body["updated_paths"].items()}
        self.assertEqual({"Regatta - 1.jpg": "Regatta - 2.jpg", "Regatta - 2.jpg": "Regatta - 1.jpg"}, moved, "not a swap")
        for record in body["updated_photos"]:
            record.update(mtime=2, size=2)
        replies["swapped"] = {"status": reply.status_code, "reply": body}
        # `part_way`: a held photo and one of Scans, a subfolder the library does not hold (no row), renamed as
        # "Harbour"; the held part is renamed, the other part stops (names.rename_all's second call raises), and the
        # route answers 500 with the names that did change (a share that stops answering after the held part).
        scan, _none = self.make("scan_01.jpg", 4, row=None, folder=os.path.join(self.folder, "Scans"))
        S.write_into(scan, DateTimeOriginal="2020:06:01 10:30:00")    # its order the date's, not its file's stamp
        real, calls = names.rename_all, []

        def second_part_fails(renames, aside=None):
            calls.append(renames)
            if len(calls) == 2:
                raise names.RenameFailed(OSError("the share went away"), [])
            return real(renames, aside=aside)

        with mock.patch.object(names, "rename_all", second_part_fails):
            reply = self.post("/folder/rename-photos", {"folder_path": self.folder, "grouping": "Harbour",
                                                        "photo_paths": [named["Regatta - 3.jpg"], scan]})
        body = reply.get_json()
        self.assertEqual((500, False), (reply.status_code, body["success"]), body)
        self.assertEqual(1, len(body["updated_paths"]), "not the held part alone")
        self.assertIn("were renamed, and stay so", body["error"])
        for record in body["updated_photos"]:
            record.update(mtime=3, size=3)
        replies["part_way"] = {"status": reply.status_code, "reply": body}
        # The folder named FOLDER, in both of its spellings (the reply's paths, ExifTool's SourceFile).
        text = json.dumps(replies, sort_keys=True, indent=1) + "\n"
        for spelled in (self.folder, self.folder.replace(os.sep, "/")):
            text = text.replace(json.dumps(spelled)[1:-1], "FOLDER")
        self.assertNotIn(json.dumps(self.home.root)[1:-1], text, "a path of the test's home left in")
        page_fixtures.hold_to(self, RENAME_REPLIES, text, "tests.test_tag_a_photo_read_it_back_and_undo",
                              "a folder's Smart Rename")


class TheUndoOrder(ReadFilesCase):
    """A file undo waits for a newer change of the same photo, naming it, and then goes through in turn."""

    def change_named(self, operation):
        return self.rows("SELECT MAX(id) FROM changes WHERE operation = ?", (operation,))[0][0]

    def test_a_tag_change_after_the_kept_name_refuses_the_undo_until_it_is_undone(self):
        a = self.make_read("a.jpg")
        kept = photo_actions.preserve_names(self.library, [a], exiftool_fields.opened(self, EXIFTOOL)).details["change"]
        tagged = self.add([a]).details["change"]
        refused = self.undo(kept)
        self.assertEqual(0, refused.changed)
        self.assertIn("change %d (add to all selected)" % tagged, refused.message())
        self.assertEqual("a.jpg", field_of(a, PRESERVED))
        self.assertEqual((1, 1), (self.undo(tagged).changed, self.undo(kept).changed))
        self.assertIsNone(field_of(a, PRESERVED))

    def test_smart_rename_keeps_each_original_name_as_its_own_change_that_waits_for_the_rename(self):
        a, b = self.make_read("IMG_0001.jpg"), self.make_read("IMG_0002.jpg")
        write_outside(b, {PRESERVED: "DSC_0100.JPG"})
        result = photo_actions.smart_rename(self.library, [a, b], "Regatta", "{grouping} - {index}", exiftool_fields.opened(self, EXIFTOOL))
        self.assertEqual((True, 2), (result.ok, result.changed))
        kept, renamed = self.change_named("smart rename: original names"), self.change_named("smart rename")
        files = self.rows("SELECT path, fields_before, fields_after, state FROM change_files WHERE change_id = ?",
                          (kept,))
        self.assertEqual([(a, {PRESERVED: []}, {PRESERVED: ["IMG_0001.jpg"]}, "done")],
                         [(p, json.loads(x), json.loads(y), s) for p, x, y, s in files])
        moved = result.details["updated_paths"]
        self.assertEqual("DSC_0100.JPG", field_of(moved[b], PRESERVED), "a name kept already was written over")
        refused = self.undo(kept)
        self.assertEqual(0, refused.changed)
        self.assertIn("change %d (smart rename)" % renamed, refused.message())
        self.assertEqual((2, 1), (self.undo(renamed).changed, self.undo(kept).changed))
        self.assertIsNone(field_of(a, PRESERVED))


if __name__ == "__main__":
    unittest.main()
