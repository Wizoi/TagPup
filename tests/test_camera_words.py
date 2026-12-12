"""A camera named, searched, tallied, shifted and undone follows the row (docs/plans/camera-column.md): a photo's camera and
lens are two columns of its row (`photos.camera`, `lens`, migration 40), written by store.photos.date_photos in the
transaction of every write of its metadata, and read by the search (tagpup.store.search_index.cameras_with: a substring of
the name photo_meta.gear gives), the selection's tally (`cameras_of`) and a Time shift's photos by camera (`taken_with`),
each by `idx_photos_camera` or the photos' keys, never a scan of the metadata.

Photos are rows as the indexer records them (tests/view_library.py: photo_rows.add_read, whose ExifTool answer holds each
field under its group's name), the shapes photo_index has for a camera (a model that says its make and one that does not;
a scan with none) and the lens fields ExifTool names. Expectations are written out by hand. Fictional makers and models.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_rows  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import fields as core_fields  # noqa: E402
from tagpup.services import library_view, selection  # noqa: E402
from tagpup.store import db, journal, search_index  # noqa: E402

TIDEWATER = {"EXIF:Make": "Tidewater", "EXIF:Model": "Tidewater TX R6m2"}
SKIFF = {"EXIF:Make": "Tidewater", "EXIF:Model": "Skiff 8"}
PIXEL = {"EXIF:Make": "Lanternfly", "EXIF:Model": "Pixel 8 Pro"}
LENS = {"EXIF:LensModel": "TX24-70mm f/2.8L II USM", "EXIF:LensMake": "Tidewater"}
OTHER_LENS = {"EXIF:LensModel": "Objectif Élan 35mm F1.4"}


def words(text, **parts):
    return json.dumps(dict(parts, words=text))


def look(path, sql, params=()):
    conn = db.connect(db.readonly_uri(path), uri=True)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


class Cameras(unittest.TestCase):
    def setUp(self):
        vl = self.vl = ViewLibrary(self)
        self.big = vl.photo("Trip", "a.jpg", taken="2024:06:01 10:00:00", fields=dict(TIDEWATER, **LENS))
        self.small = vl.photo("Trip", "b.jpg", taken="2024:06:02 10:00:00", fields=SKIFF)
        self.phone = vl.photo("Trip", "c.jpg", taken="2024:06:03 10:00:00", fields=dict(PIXEL, **OTHER_LENS))
        self.scan = vl.photo("Trip", "d.jpg")   # a scan, a screenshot: no camera at all
        self.xmp_only = vl.photo("Trip", "e.jpg", fields={"XMP:Make": "Lanternfly", "XMP:Model": "Kite 2"})

    def found(self, text, **parts):
        """The photos the words find, oldest first."""
        return library_view.ids(self.vl.library, "search", words(text, **parts), order="taken")["ids"]


class WhatTheWordsFind(Cameras):
    def test_the_make_the_model_and_a_partial_token_find_the_camera(self):
        cases = {"tidewater": [self.big, self.small], "tid": [self.big, self.small], "r6": [self.big], "r6m2": [self.big],
                 "skiff": [self.small], "pixel": [self.phone], "lanternfly": [self.phone, self.xmp_only],
                 "kite": [self.xmp_only]}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(expected, self.found(text))

    def test_a_model_that_lacks_its_make_is_found_by_the_make_and_a_model_that_has_it_is_named_once(self):
        self.assertEqual([self.phone], self.found("lanternfly pixel"))
        self.assertEqual([self.small], self.found("tidewater skiff"))
        # "Tidewater TX R6m2" is the model alone: the make is not put before a model that begins with it.
        self.assertEqual([self.big], self.found("tidewater r6m2"))
        self.assertEqual([], self.found("tidewater tidewater2"))

    def test_the_lens_is_found_by_its_name_its_range_and_its_aperture(self):
        cases = {"24-70": [self.big], "24-70mm": [self.big], "tx24": [self.big], "70mm": [self.big], "usm": [self.big],
                 "f/2.8": [self.big], "2.8l": [self.big], "elan": [self.phone], "35mm": [self.phone], "F1.4": [self.phone],
                 "Élan": [self.phone]}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(expected, self.found(text))

    def test_a_term_is_found_anywhere_in_the_name_and_every_term_must_be_found(self):
        self.assertEqual([self.big], self.found("ater r6m2"), "inside the make and the model, not only at their start")
        self.assertEqual([self.small], self.found("KIFF"), "without case")
        self.assertEqual([self.phone], self.found("elan"), "without accents")
        self.assertEqual([self.big], self.found("tidewater 24-70"))
        self.assertEqual([self.big], self.found("r6 usm"))
        self.assertEqual([], self.found("skiff 24-70"), "the camera of one photo and the lens of another")
        self.assertEqual([], self.found("kite usm"))

    def test_the_search_still_finds_a_photo_by_its_other_words(self):
        other = self.vl.photo("Tidewater cove", "f.jpg", fields=PIXEL)
        self.assertEqual({self.big, self.small, other}, set(self.found("tidewater")), "the camera and the folder's words")
        self.assertEqual([other], self.found("tidewater cove"))
        self.assertEqual({self.big, self.small, other},
                         set(self.found("tidewater", none_of=[{"kind": "year", "value": "1900"}])))

    def test_a_photo_with_no_camera_data_is_found_by_no_camera(self):
        for text in ("tidewater", "lanternfly", "usm", "pixel"):
            self.assertNotIn(self.scan, self.found(text))
        self.assertEqual([self.scan], self.found("d.jpg"), "by its name, as ever")

    def test_nothing_typed_is_fts_syntax(self):
        for text in ('"', "camera:tidewater", "camera : tidewater", "lens:usm", "NEAR(a b)", "tidewater OR lanternfly", "-tidewater",
                     "tid*", "(", chr(92), "24-", "-70", "f/", "2.8l*"):
            with self.subTest(text=text):
                self.assertIsInstance(self.found(text), list)
        self.assertEqual([], self.found("camera:tidewater"), "a column filter is text: no photo holds the word camera")
        self.assertEqual([], self.found("tidewater OR lanternfly"))

    def test_the_words_follow_the_photo_through_the_orders(self):
        for order in library_view.store.ORDERS:
            with self.subTest(order=order):
                self.assertEqual({self.big, self.small}, set(library_view.ids(
                    self.vl.library, "search", words("tidewater"), order=order)["ids"]))

    def test_a_short_term_without_a_digit_is_no_camera(self):
        for text in ("on", "a", "to", "ti"):
            with self.subTest(text=text):
                self.assertNotIn(self.big, self.found(text + " d.jpg"))
                self.assertIsNone(search_index.cameras_with(self.vl.conn, text))
        for text in ("r6", "tidewater"):
            with self.subTest(text=text):
                self.assertTrue(search_index.cameras_with(self.vl.conn, text))
        self.assertEqual([self.big], self.found("r6"))
        self.assertEqual([self.big, self.small], self.found("tidewater"))

    def test_a_term_is_text_not_a_pattern(self):
        for text in ("%%%", "___", "t_dewater", "tide%", "[a-z]", "tidewater*"):
            with self.subTest(text=text):
                self.assertEqual([], self.found(text))


class ACameraFollowsTheRow(Cameras):
    """The scenario: a camera named (read by the index), searched, tallied, shifted, changed by a journaled change and that
    change undone; at each step the row's columns, the search, the tally and a Time shift's photos say the same camera."""

    def held(self, photo_id):
        return look(self.vl.path, "SELECT camera, lens FROM photos WHERE id = ?", (photo_id,))[0]

    def tally(self, ids):
        found = selection.tally(self.vl.library, selection.read(self.vl.library, {"ids": ids}))
        return {each["name"]: each["count"] for each in found["cameras"]}

    def shifted(self, ids, camera):
        return selection.shifted(self.vl.library, ids, camera)

    def everyone(self):
        return [self.big, self.small, self.phone, self.scan, self.xmp_only]

    def test_a_camera_named_searched_tallied_shifted_and_undone_follows_the_row(self):
        self.assertEqual(("Tidewater TX R6m2", "Tidewater TX24-70mm f/2.8L II USM"), self.held(self.big))
        self.assertEqual(("Tidewater Skiff 8", None), self.held(self.small), "the make before a model that lacks it")
        self.assertEqual((None, None), self.held(self.scan), "NULL, never the empty text")
        self.assertEqual({"Tidewater TX R6m2": 1, "Tidewater Skiff 8": 1, "Lanternfly Pixel 8 Pro": 1, "Lanternfly Kite 2": 1,
                          core_fields.UNKNOWN_CAMERA: 1}, self.tally(self.everyone()))
        self.assertEqual([self.small], self.shifted(self.everyone(), "Tidewater Skiff 8"))
        self.assertEqual([self.scan], self.shifted(self.everyone(), core_fields.UNKNOWN_CAMERA))

        held = look(self.vl.path, "SELECT raw_metadata FROM photos WHERE id = ?", (self.small,))[0][0]
        changed = dict(json.loads(held), **{"EXIF:Model": "Skiff 9", "EXIF:LensModel": "Harbour 50mm"})
        applied = journal.apply(self.vl.path, "metadata", [journal.update(
            "photos", (self.small,), {"raw_metadata": held}, {"raw_metadata": json.dumps(changed)})])
        self.assertEqual(("Tidewater Skiff 9", "Harbour 50mm"), self.held(self.small), "in the change's transaction")
        self.assertEqual([self.small], self.found("skiff 9"))
        self.assertEqual([self.small], self.found("harbour 50mm"))
        self.assertEqual([], self.found("skiff 8"))
        self.assertEqual(1, self.tally(self.everyone())["Tidewater Skiff 9"])
        self.assertNotIn("Tidewater Skiff 8", self.tally(self.everyone()))
        self.assertEqual([self.small], self.shifted(self.everyone(), "Tidewater Skiff 9"))
        self.assertEqual([], self.shifted(self.everyone(), "Tidewater Skiff 8"))

        journal.undo(self.vl.path, applied.change_id)
        self.assertEqual(("Tidewater Skiff 8", None), self.held(self.small), "the undo derives it again")
        self.assertEqual([self.small], self.found("skiff 8"))
        self.assertEqual([], self.found("skiff 9"))
        self.assertEqual([], self.found("harbour 50mm"))
        self.assertEqual(1, self.tally(self.everyone())["Tidewater Skiff 8"])
        self.assertEqual([self.small], self.shifted(self.everyone(), "Tidewater Skiff 8"))

    def test_a_photo_read_again_with_another_camera_and_without_a_lens(self):
        photo_rows.add_read(self.vl.conn, self.vl.path_of(self.big), {"EXIF:Make": "Lanternfly", "EXIF:Model": "Kite 2"})
        self.vl.conn.commit()
        self.assertEqual(("Lanternfly Kite 2", None), self.held(self.big))
        self.assertEqual([self.small], self.found("tidewater"))
        self.assertEqual([], self.found("24-70"))
        self.assertEqual({self.big, self.phone, self.xmp_only}, set(self.found("lanternfly")))
        self.assertEqual(2, self.tally(self.everyone())["Lanternfly Kite 2"])

    def test_a_photo_read_again_with_a_lens_it_did_not_have_is_found_by_it(self):
        self.assertEqual([self.big], self.found("24-70"))
        photo_rows.add_read(self.vl.conn, self.vl.path_of(self.small), dict(SKIFF, **LENS))
        self.vl.conn.commit()
        self.assertEqual([self.big, self.small], self.found("24-70"))

    def test_a_photo_deleted_by_another_program_is_found_no_more(self):
        self.assertEqual([self.big, self.small], self.found("tidewater"))
        conn = db.connect(self.vl.path)
        try:
            conn.execute("DELETE FROM photos WHERE id = ?", (self.big,))
            conn.commit()
            self.assertEqual([], search_index.stale(conn, sample=None))
        finally:
            conn.close()
        self.assertEqual([self.small], self.found("tidewater"), "the row is gone, and its camera with it")
        self.assertEqual([], self.found("24-70"))

    def test_two_libraries_holding_one_folder_each_find_their_own_cameras(self):
        other = ViewLibrary(self, "lighthouse", home=self.vl.home)
        theirs = other.photo("Trip", "a.jpg", at=self.vl.path_of(self.big), fields=PIXEL)
        self.assertEqual([theirs], library_view.ids(other.library, "search", words("pixel"))["ids"])
        self.assertEqual([], library_view.ids(other.library, "search", words("tidewater"))["ids"])
        self.assertEqual([self.big, self.small], self.found("tidewater"))

    def test_the_three_reads_seek_the_index_or_the_keys_and_never_read_the_metadata(self):
        conn = self.vl.conn
        seen = []
        conn.set_trace_callback(seen.append)
        try:
            search_index.cameras_with(conn, "tidewater")
            search_index.cameras_of(conn, [self.big, self.small])
            search_index.taken_with(conn, [self.big, self.small], "Tidewater Skiff 8")
            search_index.taken_with(conn, [self.big, self.scan], core_fields.UNKNOWN_CAMERA)
        finally:
            conn.set_trace_callback(None)
        self.assertEqual(4, len(seen))
        distinct, counted, by_name, unknown = [
            "\n".join(row[-1] for row in conn.execute("EXPLAIN QUERY PLAN " + text, (json.dumps([1]), "x")[:text.count("?")]))
            for text in seen]
        self.assertIn("USING COVERING INDEX idx_photos_camera", distinct)
        for plan in (counted, by_name, unknown):
            self.assertIn("USING INTEGER PRIMARY KEY", plan)
            self.assertNotIn("SCAN photos", plan)
        self.assertFalse([text for text in seen if "raw_metadata" in text])


if __name__ == "__main__":
    unittest.main()
