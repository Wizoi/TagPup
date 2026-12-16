"""The tally's order and cap, and the plan it reads by (POST /api/library/selection/tally; tagpup.services.selection.tally;
docs/ARCHITECTURE.md, phase 9d-1). What the panel counts of a selection (the tags, people and folders, the caps) is
tests/test_selection_scenarios.py (V7).

Photos are rows as the indexer records them (tests/view_library.py). Fictional names only.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import vocabulary  # noqa: E402
from tagpup.services import library_view, photos as photo_actions, selection  # noqa: E402
from tagpup.store import db  # noqa: E402


class Tally(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.vl.tree("Trips/Coast", "Trips/Lakes", "Activity/Sailing", "People/Wren Halloway", "People/Rowan Thackeray",
                     face_root="People")
        wren, rowan = "People/Wren Halloway", "People/Rowan Thackeray"
        self.a = self.vl.photo("2024 Coast", "a.jpg", taken="2024:06:01 10:00:00", tags=["Trips/Coast", wren])
        self.b = self.vl.photo("2024 Coast", "b.jpg", taken="2024:06:02 10:00:00", tags=["Trips/Coast", "Activity/Sailing", wren, rowan])
        self.c = self.vl.photo("2023 Lakes", "c.jpg", taken="2023:01:02 10:00:00", tags=["Trips/Lakes"])
        self.d = self.vl.photo("Misc", "d.jpg", tags=[rowan])
        self.e = self.vl.photo("Misc", "e.jpg")

    def tally(self, selection_body):
        reply = self.client.post("/library/api/library/selection/tally", json={"selection": selection_body})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()


class OrderAndCap(Tally):
    def test_the_lists_are_in_the_shared_alphabetical_order(self):
        found = self.tally({"ids": [self.a, self.b, self.c, self.d, self.e]})
        for listing, name in ((found["tags"], "tag"), (found["people"], "name")):
            names = [each[name] for each in listing]
            self.assertEqual(sorted(names, key=vocabulary.tag_sort_key), names)

    def test_the_lists_are_cut_at_the_cap_keeping_the_most_used_and_counting_the_rest(self):
        with mock.patch.object(selection, "MAX_TALLIED", 2):
            found = self.tally({"ids": [self.a, self.b, self.c, self.d, self.e]})
        self.assertEqual(2, len(found["tags"]))
        self.assertEqual(1, found["more_tags"])
        self.assertEqual(0, found["more_people"])
        self.assertEqual("Trips/Coast", found["tags"][0]["tag"] if found["tags"][0]["count"] == 2 else found["tags"][1]["tag"])

    def test_people_tags_do_not_eat_the_slots_the_cut_keeps_for_keywords(self):
        # Two person tags as used as the keywords: the cut keeps the 2 most used, and it would have kept the people (#865).
        with mock.patch.object(selection, "MAX_TALLIED", 2):
            found = self.tally({"ids": [self.a, self.b, self.d]})
        self.assertEqual({"Trips/Coast", "Activity/Sailing"}, {each["tag"] for each in found["tags"]})
        self.assertEqual(0, found["more_tags"], "what the page really cuts")
        self.assertEqual({"Wren Halloway", "Rowan Thackeray"}, {each["name"] for each in found["people"]})


class TheSelectionsFacts(Tally):
    """What a view's Smart Rename and Time shift ask of a selection (docs/plans/workbench-cut-2-every-verb.md, cut 2a): its
    folders, its Date Taken range with the undated counted, and its photos' and clips' cameras (a time shift moves
    both, owner 2026-12-16)."""

    def setUp(self):
        super().setUp()
        canon = {"EXIF:Make": "Canon", "EXIF:Model": "Canon EOS R6m2"}
        self.f = self.vl.photo("2024 Coast", "f.jpg", taken="2024:06:03 09:00:00", fields=canon)
        self.g = self.vl.photo("2024 Coast", "g.jpg", fields=canon)
        self.clip = self.vl.photo("2023 Lakes", "h.mp4",
                                  fields={"QuickTime:Make": "Pixelcam", "QuickTime:Model": "Pixelcam 7"})

    def test_a_view_of_three_folders_with_undated_photos_and_a_clip(self):
        found = self.tally({"ids": [self.a, self.c, self.e, self.f, self.g, self.clip]})
        self.assertEqual(photo_actions.ONE_FOLDER % 3, found["one_folder"])
        # e, g and the clip have no Date Taken: counted, a clip with the photos (the range is of both, as a folder's).
        self.assertEqual({"min": "2023:01:02 10:00:00", "max": "2024:06:03 09:00:00", "undated": 3}, found["taken"])
        # The clip's camera is listed with the photos': a time shift moves a clip's date too.
        self.assertEqual([{"name": "Canon EOS R6m2", "count": 2}, {"name": "Pixelcam 7", "count": 1},
                          {"name": "Unknown Camera", "count": 3}], found["cameras"])

    def test_a_folders_view_by_its_source_is_one_folder(self):
        found = self.tally({"source": {"kind": "folder", "value": os.path.join(self.vl.pictures, "2024 Coast"),
                                       "recursive": False}, "excluded": [self.b]})
        self.assertIsNone(found["one_folder"])
        self.assertEqual({"min": "2024:06:01 10:00:00", "max": "2024:06:03 09:00:00", "undated": 1}, found["taken"])

    def test_a_folder_from_the_disk_counts_its_new_files_folders_too(self):
        # A paths selection: a file no row is at is in a folder all the same (Smart Rename's rule, photos.folders_of).
        coast = os.path.join(self.vl.pictures, "2024 Coast")
        found = self.tally({"paths": [os.path.join(coast, "a.jpg"), os.path.join(self.vl.pictures, "New", "n.jpg")]})
        self.assertEqual(photo_actions.ONE_FOLDER % 2, found["one_folder"])
        self.assertEqual(1, found["total"])


class Plans(Tally):
    def test_a_list_of_ids_seeks_each_photo_by_key_and_never_scans_the_library(self):
        seen = []
        real = library_view.opened

        def opened(library, withheld=None):
            conn = real(library, withheld)
            conn.set_trace_callback(seen.append)
            return conn
        with mock.patch.object(library_view, "opened", opened):
            self.tally({"ids": [self.a, self.b]})
        selects = [text for text in seen if text.lstrip().upper().startswith("SELECT") and "CROSS JOIN photos p" in text]
        self.assertTrue(selects)
        conn = db.connect(db.readonly_uri(self.vl.path), uri=True)
        try:
            conn.execute("CREATE TEMP TABLE sel (id INTEGER PRIMARY KEY)")
            for text in selects:
                plan = [row[-1] for row in conn.execute("EXPLAIN QUERY PLAN " + text)]
                with self.subTest(statement=text[:60]):
                    self.assertFalse([line for line in plan if line.startswith("SCAN p")], plan)
                    self.assertTrue([line for line in plan if line.startswith("SEARCH p USING INTEGER PRIMARY KEY")], plan)
        finally:
            conn.close()

if __name__ == "__main__":
    unittest.main()
