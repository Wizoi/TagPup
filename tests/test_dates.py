"""tagpup.core.dates: when a photo was taken, and the year of it -- read one way.

Seven places read it: three year parsers and four sort keys, with three lists of
fields between them, one of which counted ModifyDate -- the date the file was last
edited, not the date the photo was taken.
"""
import ast
import os
import re
import datetime
import sys
import unittest
import unittest.mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WORKSPACE_DIR, "scripts"))

import photo_rows  # noqa: E402
from service_fixture import TempLibrary  # noqa: E402
from tagpup.core import dates  # noqa: E402
from tagpup.store import db, photos as store_photos  # noqa: E402
from shipped_sources import ROOT, page_source, python_sources  # noqa: E402


class WhenItWasTaken(unittest.TestCase):
    def test_the_original_date_comes_first(self):
        raw = {"EXIF:CreateDate": "2019:01:01 00:00:00",
               "EXIF:DateTimeOriginal": "2018:07:04 09:30:00"}
        self.assertEqual(dates.date_taken(raw, None, "photo"), "2018:07:04 09:30:00")
        self.assertEqual(dates.year_taken(raw, None, "photo"), 2018)

    def test_the_xmp_creation_date_counts(self):
        self.assertEqual(dates.year_taken({"XMP:CreateDate": "2012:05:06"}, None, "photo"), 2012)

    def test_a_modification_date_is_not_when_it_was_taken(self):
        raw = {"EXIF:ModifyDate": "2021:03:03 10:00:00"}
        self.assertIsNone(dates.date_taken(raw, None, "photo"))
        self.assertIsNone(dates.year_taken(raw, None, "photo"))

    def test_a_list_value_is_its_first_entry(self):
        self.assertEqual(dates.year_taken({"EXIF:DateTimeOriginal": ["2009:01:01", "2010:01:01"]}, None, "photo"), 2009)

    def test_a_field_without_a_year_is_passed_over_for_the_next(self):
        raw = {"EXIF:DateTimeOriginal": "0000:00:00 00:00:00", "EXIF:CreateDate": "2016:02:02"}
        self.assertEqual(dates.year_taken(raw, None, "photo"), 2016)

    def test_nothing_is_none(self):
        self.assertIsNone(dates.date_taken(None, None, "photo"))
        self.assertIsNone(dates.year_taken({}, None, "photo"))


class TheYearFromItsName(unittest.TestCase):
    def test_the_file_name_first_then_the_nearest_folder(self):
        self.assertEqual(dates.year_in_name(r"D:\Pictures\2008\2004 Trip\beach_2003.jpg"), 2003)
        self.assertEqual(dates.year_in_name(r"D:\Pictures\2008\2004 Trip\beach.jpg"), 2004)
        self.assertEqual(dates.year_in_name("D:/Pictures/2008/Trip/beach.jpg"), 2008)

    def test_a_counter_is_not_a_year(self):
        self.assertIsNone(dates.year_in_name(r"D:\Pictures\Camera\IMG_0001.jpg"))
        self.assertIsNone(dates.year_in_name(None))

    def test_the_metadata_wins_over_the_name(self):
        self.assertEqual(dates.photo_year({"EXIF:DateTimeOriginal": "2011:01:01"}, r"D:\2008\a.jpg", "photo"), 2011)
        self.assertEqual(dates.photo_year({}, r"D:\2008\a.jpg", "photo"), 2008)


class TheDateInAClipsName(unittest.TestCase):
    """dates.name_date: what a clip whose file holds no date is dated by (the flow: test_a_clip_dated_by_its_name)."""

    def test_four_spellings_of_a_day_in_the_file_name_alone(self):
        for name in ("2019-07-04 Regatta.mp4", "VID_20190704_183000.mp4", "Regatta 2019_07_04.mp4", "2019.07.04.mp4"):
            self.assertEqual("2019:07:04 00:00:00", dates.name_date(os.path.join("D:" + os.sep, "Clips", name)), name)
        self.assertIsNone(dates.name_date(r"D:\Clips\2019-07-04 Regatta\jetty.mp4"), "never the folder's")

    def test_a_counter_a_day_that_is_none_and_mixed_separators_are_no_date(self):
        for name in ("IMG_0001.mp4", "MVI_12019070412.mp4", "2019-02-30.mp4", "2019-13-01.mp4", "1899-07-04.mp4",
                     "2100-07-04.mp4", "2019-07_04.mp4", "jetty.mp4"):
            self.assertIsNone(dates.name_date(os.path.join("D:" + os.sep, name)), name)
        self.assertEqual("2019:07:05 00:00:00", dates.name_date(r"D:\2019-02-30 then 2019-07-05.mp4"),
                         "the first that is a day")
        self.assertIsNone(dates.name_date(None))


class TheEraOfAFace(unittest.TestCase):
    """The year a face is matched by: its photo's Date Taken, from 1950 to the year it is now (owner, 2026-10-22)."""

    def test_the_last_year_is_the_current_one(self):
        with unittest.mock.patch.object(dates, "datetime", wraps=datetime) as clock:
            clock.date.today.return_value = datetime.date(2026, 12, 31)
            self.assertEqual(2026, dates.era_year("2026:12:31 23:59:00"))
            self.assertIsNone(dates.era_year("2027:01:01 00:00:00"))
            clock.date.today.return_value = datetime.date(2027, 1, 1)
            self.assertEqual(2027, dates.era_year("2027:01:01 00:00:00"))
            self.assertIsNone(dates.era_year("2079:06:01 12:00:00"))

    def test_a_wrong_clock_and_no_date_are_undated(self):
        self.assertEqual(1950, dates.era_year("1950:01:01 00:00:00"))
        self.assertEqual(1985, dates.era_year("1985:06:15 12:00:00"))
        self.assertIsNone(dates.era_year("1949:12:31 23:59:59"))
        self.assertEqual(2018, dates.era_year("2018:07:04 09:30:00+02:00"))
        self.assertIsNone(dates.era_year(None))


class TheSortKey(unittest.TestCase):
    def test_it_is_the_string_the_folder_view_always_sorted_by(self):
        # Kept exactly, so nothing moves: the date as ExifTool gives it, or the file
        # time behind "mtime_", which sorts after every date.
        self.assertEqual(dates.date_taken_sort_key({"EXIF:DateTimeOriginal": "2026:06:27 12:00:00"}, None, "photo", 5.0),
                         "2026:06:27 12:00:00")
        self.assertEqual(dates.date_taken_sort_key({}, None, "photo", 1234.5), "mtime_1234.5")
        self.assertLess(dates.date_taken_sort_key({"CreateDate": "2099:12:31"}, None, "photo"),
                        dates.date_taken_sort_key({}, None, "photo", 1.0))


def date_rule_lists(source):
    """List and tuple literals that are a list of when-was-it-taken fields."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
            names = [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if (len(names) == len(node.elts)
                    and all(n.endswith(("DateTimeOriginal", "CreateDate", "ModifyDate", "CreationDate")) for n in names)
                    and any(n.endswith(("DateTimeOriginal", "CreationDate")) for n in names)):
                yield node.lineno


class OneReadingOfTheDate(unittest.TestCase):
    OWNER = os.path.join("tagpup", "core", "dates.py")

    def test_no_other_module_lists_the_date_fields(self):
        problems = []
        for relative in python_sources():
            if relative == self.OWNER:
                continue
            with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
                problems += ["%s:%d" % (relative, line) for line in date_rule_lists(handle.read())]
        self.assertEqual(problems, [], "read the date through tagpup.core.dates: " + ", ".join(problems))

    def test_the_pages_read_no_date_field_of_their_own(self):
        # The TagPup page kept a list that took the date a file was modified for the
        # date it was taken (#67); the pages read `taken` as the server gives it.
        found = []
        for page in ("tagpup", "faces"):
            found += ["web/%s: %s" % (page, name) for name in
                      sorted(set(re.findall(r"\b\w*(?:DateTimeOriginal|CreateDate|ModifyDate)\b", page_source(page))))]
        self.assertEqual([], found)

    def test_the_page_is_given_when_each_photo_was_taken(self):
        from tagpup.services.photos import page_record
        record = page_record("D:/2019/a.jpg", {"raw_metadata": {
            "EXIF:ModifyDate": "2024:01:01 00:00:00", "XMP:CreateDate": "2019:05:04 10:00:00"}})
        self.assertEqual("2019:05:04 10:00:00", record["taken"])
        self.assertIsNone(page_record("D:/a.jpg", {"raw_metadata": {
            "EXIF:ModifyDate": "2024:01:01 00:00:00"}})["taken"])

    def test_the_guard_recognises_what_it_forbids(self):
        self.assertTrue(list(date_rule_lists(
            'for k in ["EXIF:DateTimeOriginal", "DateTimeOriginal", "EXIF:CreateDate"]: pass')))
        self.assertFalse(list(date_rule_lists(
            'FIELDS = ["XMP:Subject", "EXIF:DateTimeOriginal", "EXIF:Model"]')))
        self.assertTrue(list(date_rule_lists('CLIP = ("QuickTime:CreationDate", "QuickTime:CreateDate")')))
        with open(os.path.join(ROOT, self.OWNER), encoding="utf-8") as handle:
            self.assertTrue(list(date_rule_lists(handle.read())), "the owner stopped matching")


class TheLibraryKeepsIt(unittest.TestCase):
    """When a photo was taken is kept in the library, in photos.taken and photos.year, by store.photos.date_photos at
    every write of the photo's metadata or path; readers read the columns rather than parse the metadata each for
    themselves (#67). Lifted: test_when_a_photo_was_taken_is_kept, its three tests."""

    def test_an_index_records_it_none_is_none_and_a_rename_to_a_dated_name_gives_a_year(self):
        lib = TempLibrary(self)
        dated, undated = lib.photo("a.jpg"), lib.photo("b.jpg")
        for path in (dated, undated):
            lib.add_row(path)
        conn = db.connect(lib.library.path)
        try:
            store_photos.record_indexed(conn, dated, {"mtime": 1.0, "size": 1, "tags": [], "captions": [],
                                                      "raw_metadata": {"XMP:CreateDate": "2015:01:02 03:04:05"}})
            conn.commit()
        finally:
            conn.close()

        def kept(path):
            return lib.rows("SELECT taken, year FROM photos WHERE path = ?", (path,))[0]

        self.assertEqual([("2015:01:02 03:04:05", 2015), (None, None)], [kept(dated), kept(undated)])
        renamed = os.path.join(lib.photos, "2018 Heats.jpg")
        photo_rows.move(lib.library.path, {undated: renamed})
        self.assertEqual((None, 2018), kept(renamed))


class TheInstantAFileWasTaken(unittest.TestCase):
    """dates.instant_of and instant_taken: what a gathering's file records as when an item was taken, a UTC instant,
    from a file's date with its own zone, a fraction, a Z, or none and the gathering's zone (a Takeout read in Tokyo's
    zone on a PC set to Chicago's)."""

    def test_an_offset_a_fraction_a_z_and_a_zone(self):
        from tagpup.core import dates
        tokyo = datetime.timezone(datetime.timedelta(hours=9))
        self.assertEqual("2019-07-14T01:22:31Z", dates.instant_of("2019:07:14 10:22:31+09:00"))
        self.assertEqual("2019-07-14T15:22:31Z", dates.instant_of("2019:07:14 10:22:31.50-05:00", tokyo))
        self.assertEqual("2019-07-14T10:22:31Z", dates.instant_of("2019:07:14 10:22:31Z", tokyo))
        self.assertEqual("2019-07-14T01:22:31Z", dates.instant_of("2019:07:14 10:22:31.123", tokyo))
        local = datetime.datetime(2019, 7, 14, 10, 22, 31).astimezone(datetime.timezone.utc)
        self.assertEqual(dates.instant(local), dates.instant_of("2019:07:14 10:22:31"))
        for nothing in (None, "", "2019:07:14", "2019:07:14 24:00:00", "2019:07:14 10:22:31 next Tuesday"):
            self.assertIsNone(dates.instant_of(nothing, tokyo), nothing)

    def test_a_clips_utc_header_is_utc_whatever_the_zone(self):
        from tagpup.core import dates
        tokyo = datetime.timezone(datetime.timedelta(hours=9))
        clip = {"QuickTime:CreateDate": "2019:07:14 18:30:00"}
        self.assertEqual("2019-07-14T18:30:00Z", dates.instant_taken(clip, dates.VIDEO, tokyo))
        self.assertEqual("2019-07-14T18:30:00Z", dates.instant_taken(clip, dates.VIDEO))
        written = dict(clip, **{"XMP:DateTimeOriginal": "2019:07:14 10:00:00"})
        self.assertEqual("2019-07-14T01:00:00Z", dates.instant_taken(written, dates.VIDEO, tokyo))
        photo = {"EXIF:DateTimeOriginal": "2019:07:14 10:22:31", "EXIF:CreateDate": "2001:01:01 00:00:00"}
        self.assertEqual("2019-07-14T01:22:31Z", dates.instant_taken(photo, "photo", tokyo))
        self.assertIsNone(dates.instant_taken({}, "photo", tokyo))

    def test_a_zone_this_pc_does_not_know_is_refused_by_name(self):
        from tagpup.core import dates
        for name in ("Nowhere/Zone", "", " ", "../x", None):
            with self.assertRaises(ValueError) as refused:
                dates.zone_named(name)
            self.assertIn("is not one this PC knows", str(refused.exception))


class TheYearOfARecord(unittest.TestCase):
    """dates.record_year: a year is a number or nothing, whatever shape the record is."""

    def test_a_number_a_numeral_and_nothing(self):
        from tagpup.core import dates
        self.assertEqual(2020, dates.record_year({"year": 2020}))
        self.assertEqual(2020, dates.record_year({"year": "2020"}))
        self.assertEqual(2020, dates.record_year({"year": " 2020 "}))
        for missing in ("Unknown", "", None, "20x0"):
            self.assertIsNone(dates.record_year({"year": missing}), missing)


if __name__ == "__main__":
    unittest.main()
