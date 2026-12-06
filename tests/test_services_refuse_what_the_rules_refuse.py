"""Every service that writes a value checks it against tagpup.core.validation first,
and refuses with the rule's message, writing nothing.

The pages ask the same rules before they send, but a page is not the only way in: the
CLI and the MCP tools call the services too, and a page can be bypassed. Before the one
validator, bulk tagging, Apply All, Smart Rename, Shift Date Taken, moving a deleted
tag's photos, the CLI's write, a new library and indexing a folder took what they were
given; the web routes checked some of them, and nothing else did. The rules themselves
are tested with the cases the pages share (test_validation.py).

A photo's writes are asked of a real JPEG holding the fields each test names (a corpus copy, tests/corpus.py): a
refusal leaves its bytes as they were, and what a write left is read back by ExifTool. A JPEG's write is the library's
own (docs/plans/own-metadata-library.md, J3c), so a stand-in ExifTool would see none of it. A title or caption holding
a control character is laid in IPTC or EXIF, where another program can write one: ExifTool writes none into XMP, whose
XML cannot hold it. The rule lets a held one by; the save then writes it into every title field, and the library's IPTC
writer holds no control character, so the save is refused with its sentence and nothing is written, where ExifTool's
rewrite wrote it. No photo of the libraries shows such a title (its captions; one holds a control character in
IPTC:ObjectName beside another title it shows, counted 2026-12-01).
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
import exiftool_fields  # noqa: E402
from service_fixture import TempLibrary  # noqa: E402
import own_home  # noqa: E402
import web_client  # noqa: E402
from test_file_journal import EXIFTOOL, keywords_of, requires_exiftool  # noqa: E402

from tagpup.core import fields, vocabulary  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.services import indexing, libraries, photos, tagging, tags  # noqa: E402

PIPE = 'A tag cannot contain "|": other programs read it as a break between levels. Use "/" instead.'
EMPTY_LEVEL = 'A tag cannot have an empty level, as in "A//B" or "A/".'
#: A save's title is held to the "title" kind: a caption's 2,000 bytes are not its rule (IPTC cuts a title at 64).
TITLE = "A title cannot contain a control character other than a tab or a line break."
#: A caption's own rule: ExifTool, which writes a photo the own writer does not patch, cannot be given both.
LINE_BREAK_AND_MARK = ("A caption with a line break cannot also contain $ or @: ExifTool, which writes some photos, "
                       "cannot be given it.")
BELL = chr(7)


def base_read(held):
    """The base a page read of a file holding `held`: its tags and its title as the page shows them."""
    return {"tags": vocabulary.extract_tags(held), "title": fields.title_of(held)}


def bytes_of(path):
    with open(path, "rb") as handle:
        return handle.read()


class PhotoCase(unittest.TestCase):
    def setUp(self):
        self.lib = TempLibrary(self)
        self.photo = self.lib.photo("IMG_0100.jpg")
        self.lib.add_row(self.photo, tags=["Places/Harbour"])


@requires_exiftool
class Tagging(unittest.TestCase):
    def setUp(self):
        self.lib = TempLibrary(self)
        self.photo = os.path.abspath(os.path.join(self.lib.photos, "IMG_0100.jpg"))

    def holding(self, held=None):
        """The photo, holding `held` (its keywords Places/Harbour by default) as another program wrote it, its row, and
        the base a page read of it; returns its bytes."""
        held = held or {"XMP:Subject": ["Places/Harbour"]}
        corpus.jpeg(self.photo, held, EXIFTOOL)
        self.lib.add_row(self.photo, tags=vocabulary.extract_tags(held))
        self.base = base_read(held)
        return bytes_of(self.photo)

    def test_tags_added_to_many_photos(self):
        before = self.holding()
        result = tagging.change_tags(self.lib.library, [self.photo], ["Places//Dunes"], [], exiftool_fields.opened(self, EXIFTOOL))
        self.assertEqual(result.refused, EMPTY_LEVEL)
        self.assertEqual((result.changed, result.details["written"]), (0, {}))
        self.assertEqual(before, bytes_of(self.photo))

    def test_tags_added_many_photos_are_spelled_once(self):
        # The route spelled them before; the service does now, for every caller.
        self.holding()
        result = tagging.change_tags(self.lib.library, [self.photo], [" Places / Dunes "], [], exiftool_fields.opened(self, EXIFTOOL))
        self.assertTrue(result.ok, result.message())
        self.assertIn("Places/Dunes", result.details["written"][self.photo][0])
        self.assertEqual(["Places/Dunes", "Places/Harbour"], keywords_of(self.photo))

    def test_taking_a_bad_tag_off_is_still_allowed(self):
        self.holding({"XMP:Subject": ["Legacy|Keyword"]})
        result = tagging.change_tags(self.lib.library, [self.photo], [], ["Legacy|Keyword"], exiftool_fields.opened(self, EXIFTOOL))
        self.assertIsNone(result.refused)
        self.assertEqual((True, []), (result.ok, keywords_of(self.photo)), result.message())

    def test_apply_all(self):
        before = self.holding()
        result = tagging.add_tags(self.lib.library, {self.photo: ["Places/Dunes", "Places|Harbour"]}, exiftool_fields.opened(self, EXIFTOOL))
        self.assertEqual(result.refused, PIPE)
        self.assertEqual(before, bytes_of(self.photo))

    def test_a_title_being_set(self):
        before = self.holding()
        result = tagging.save_photo(self.lib.library, self.photo, "Relays" + BELL, ["Places/Harbour"],
                                    None, exiftool_fields.opened(self, EXIFTOOL), "{grouping} - {index} - {caption}", base=self.base)
        self.assertEqual(result.refused, TITLE)
        self.assertEqual(before, bytes_of(self.photo))

    def save(self, caption):
        with mock.patch("tagpup.files.metadata.title_filename", side_effect=lambda p, *rest: p):
            return tagging.save_photo(self.lib.library, self.photo, caption, ["Places/Harbour"],
                                      None, exiftool_fields.opened(self, EXIFTOOL), "{grouping} - {index} - {caption}", base=self.base)

    def assertNotRefusedButNotWritten(self, result, before):
        """The rule let the held caption by (no refusal); the library's IPTC writer would not hold it, and said so, the
        photo's bytes as they were."""
        self.assertIsNone(result.refused)
        self.assertEqual((False, True, before), (result.ok, "IPTC:ObjectName holds a NUL or a control character"
                                                 in result.message(), bytes_of(self.photo)), result.message())

    def test_a_caption_the_file_holds_already_is_not_being_set(self):
        # Written by another program; the rule refusing it would leave the photo unsaveable.
        before = self.holding({"XMP:Subject": ["Places/Harbour"], "IPTC:ObjectName": "Relays" + BELL})
        self.assertNotRefusedButNotWritten(self.save("Relays" + BELL), before)

    def test_a_caption_held_only_in_exif_is_not_being_set(self):
        # Another program's caption, in EXIF ImageDescription alone: the save that keeps
        # it was refused as if setting it. Found in review of 3c04892.
        before = self.holding({"XMP:Subject": ["Places/Harbour"], "EXIF:ImageDescription": "Relays" + BELL})
        self.assertNotRefusedButNotWritten(self.save("Relays" + BELL), before)

    def test_a_held_caption_saved_again_with_blanks_around_it_is_not_being_set(self):
        # The file's captions were compared trimmed, the caller's as sent: a CLI or MCP
        # save with a space around the caption was refused. Found in review of 3c04892.
        before = self.holding({"XMP:Subject": ["Places/Harbour"], "IPTC:ObjectName": "Relays" + BELL})
        self.assertNotRefusedButNotWritten(self.save("  Relays" + BELL + " "), before)

    def test_a_new_caption_breaking_the_rule_is_still_refused(self):
        before = self.holding({"XMP:Subject": ["Places/Harbour"], "EXIF:ImageDescription": "Relays"})
        self.assertEqual(self.save("Relays" + BELL).refused, TITLE)
        self.assertEqual(before, bytes_of(self.photo))

    def test_a_title_longer_than_a_caption_may_be_is_saved(self):
        # A title was held to the caption's 2,000 bytes, IPTC Caption-Abstract's; its own IPTC copy is cut at 64 by the
        # write (fields.as_written) and XMP keeps it whole (89 photo_index titles are over 64 bytes, 2026-12-04).
        self.holding()
        result = self.save("Relay " * 400)
        self.assertIsNone(result.refused)
        self.assertTrue(result.ok, result.message())

    def test_a_caption_with_a_line_break_and_a_dollar_is_refused_before_anything_is_planned(self):
        # It failed at ExifTool's write (exiftool_session._argument), after the change was recorded (a TIFF, a PNG).
        before = self.holding()
        result = tagging.save_photo(self.lib.library, self.photo, "", ["Places/Harbour"], None,
                                    exiftool_fields.opened(self, EXIFTOOL), "", base={**self.base, "caption": ""},
                                    caption="Entry fee $5" + chr(10) + "Paid at the gate")
        self.assertEqual(result.refused, LINE_BREAK_AND_MARK)
        self.assertEqual(before, bytes_of(self.photo))

    def test_the_bulk_tags_write(self):
        before = self.holding()
        result = tagging.change_tags(self.lib.library, [self.photo], ["Places|Dunes"], [], exiftool_fields.opened(self, EXIFTOOL))
        self.assertEqual((result.refused, result.changed), (PIPE, 0))
        self.assertEqual(before, bytes_of(self.photo))


class Renaming(PhotoCase):
    def test_smart_rename_refuses_a_grouping_that_breaks_its_names(self):
        with mock.patch("tagpup.files.names.read_for_renaming") as read, \
                mock.patch("tagpup.files.names.rename_all") as rename:
            result = photos.smart_rename(self.lib.library, [self.photo], "2019-06 - Summer Camp",
                                         "{grouping} - {index} - {caption}", exiftool_fields.opened(self, "exiftool"))
        self.assertIn('cannot contain " - "', result.refused or "")
        read.assert_not_called()
        rename.assert_not_called()
        self.assertTrue(os.path.exists(self.photo))

    def test_a_time_shift_is_whole_minutes(self):
        with mock.patch("tagpup.services.file_changes.write_fields") as shift:
            result = photos.shift_date_taken(self.lib.library, [self.photo], "ninety", exiftool_fields.opened(self, "exiftool"))
        self.assertEqual(result.refused, "A time shift is a whole number of minutes.")
        shift.assert_not_called()


class TheTree(unittest.TestCase):
    def setUp(self):
        self.lib = TempLibrary(self)
        self.rewrites = []
        patcher = mock.patch("tagpup.services.tagging.replace_tag",
                             side_effect=lambda library, paths, old, new, exe: self.rewrites.append(new)
                             or Result(attempted=len(paths), changed=len(paths)))
        patcher.start()
        self.addCleanup(patcher.stop)
        tags.create(self.lib.library, "Activity/Rowing")
        self.photo = self.lib.photo("a.jpg")
        self.lib.add_row(self.photo, tags=["Activity/Rowing"])
        (self.rowing,), = self.lib.rows("SELECT id FROM tag_taxonomy WHERE tag = 'Activity/Rowing'")

    def test_a_deleted_tags_photos_are_not_moved_to_one_that_may_not_be_set(self):
        # It was spelled once and written: "Places|Harbour" became Places/Harbour.
        result = tags.delete(self.lib.library, self.rowing, "move", "Places|Harbour", exiftool_fields.opened(self, "exiftool"))
        self.assertEqual(result.refused, PIPE)
        self.assertEqual(self.rewrites, [])
        self.assertIn(("Activity/Rowing",), self.lib.rows("SELECT tag FROM tag_taxonomy"))

    def test_an_empty_tag_is_refused_in_the_rules_words(self):
        self.assertEqual(tags.create(self.lib.library, "  ").refused, "A tag cannot be empty.")

    def test_a_person_renamed_to_one_of_tagtuners_lists(self):
        result = tags.rename_person(self.lib.library, "Rowan Thackeray", "Unmatched", exiftool_fields.opened(self, "exiftool"))
        self.assertEqual(result.refused, "'Unmatched' is the name of one of TagTuner's lists, not a person's.")


class ANewLibrary(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)

    def test_a_name_the_urls_route_is_not_made(self):
        path = self.home.library("api.db")
        result = libraries.create(path)
        self.assertEqual(result.refused, "'api' is the name of one of the app's own pages; choose another")
        self.assertFalse(os.path.exists(path))

    def test_a_plain_name_is_made_and_says_so(self):
        path = self.home.library("harbour_2026.db")
        self.assertEqual((libraries.create(path).changed, libraries.create(path).changed), (1, 0))
        self.assertTrue(os.path.exists(path))

    def test_the_picker_answers_with_the_rules_words(self):
        app, _home = web_client.app_for(self, "tuner")
        client = app.test_client()
        for typed, said in (("API", "'API' is the name of one of the app's own pages; choose another"),
                            ("kr track", "A library's name can hold only letters, numbers, underscores and hyphens."),
                            ("", "A library needs a name.")):
            with self.subTest(name=typed):
                reply = client.post("/api/databases/create", json={"db_name": typed})
                self.assertEqual((reply.status_code, reply.get_json()["error"]), (400, said))
        reply = client.post("/api/databases/create", json={"db_name": "harbour_2026"})
        self.assertEqual(reply.get_json(), {"success": True, "db_name": "harbour_2026"})


class IndexingAFolder(unittest.TestCase):
    def test_a_folder_not_named_by_its_full_path_runs_nothing(self):
        with mock.patch("tagpup.core.processes.start") as start:
            result = indexing.index_folder(TempLibrary(self).library, "Photos/2020", os.getcwd())
        self.assertEqual(result.refused, "A folder is named by its full path, as in D:/Photos.")
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
