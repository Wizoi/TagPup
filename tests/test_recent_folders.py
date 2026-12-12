"""Recent (docs/plans/recent-folders.md; designed, docs/plans/recent-redesign.md, cut A): GET /api/library/recent-folders
answers the folders holding the photos taken last, newest first, by Date Taken, each with Today's picks of its photos, its
name without the date in front, how many photos it holds directly and its newest and oldest Date Taken
(tagpup.services.recent.folders), and the cloud of the people and tags on the first page's photos.

The owner opens Recent after a day out: the folder of that day is first, though an older folder was indexed after it; a
folder of undated photos alone is no folder of the photos taken last; a folder whose newest photo is older than the
others' is listed after them. They ask for the last 2, then Show more for the next; 100 is refused with a sentence. Each
folder's cover is the photo Today would pick (the most stars here), a clip only for a folder of clips alone. Pressing a
cloud item narrows the list to the folders holding a photo with it. A photo added afterwards is the next ask's, nothing
stored.

Photos are rows as the indexer records them (tests/view_library.py, tests/photo_rows.py add_read); fictional names only.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.services import library_view  # noqa: E402
from tagpup.store import library_view as store  # noqa: E402

WREN = "People/Wren Halloway"


class RecentFolders(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.vl.tree("Trips/Coast", WREN, face_root="People")
        photo = self.vl.photo
        # The day out, indexed first; an old trip's folder indexed after it, so the newest ids are not the newest photos.
        self.lantern = [photo("2026-12-09 Lantern walk", "walk%d.jpg" % n, "2026:12:09 %02d:00:00" % (18 + n),
                              tags=("Trips/Coast",)) for n in range(3)]
        self.starred = photo("2026-12-09 Lantern walk", "best.jpg", "2026:12:09 17:00:00", fields={"XMP:Rating": 5})
        self.regatta_old = photo("Autumn regatta", "start.jpg", "2026:09:12 09:00:00", tags=(WREN,))
        self.regatta_new = photo("Autumn regatta", "finish.jpg", "2026:12:02 11:00:00", tags=(WREN,))
        self.regatta_undated = photo("Autumn regatta", "scan.jpg")
        self.hike = photo("2019 Ridge hike", "summit.jpg", "2019:07:04 12:00:00")
        photo("Scans", "box1.jpg")
        photo("Scans", "box2.jpg")

    def ask(self, status=200, **asked):
        reply = self.client.get("/library/api/library/recent-folders", query_string=asked)
        self.assertEqual(status, reply.status_code, reply.data)
        return reply.get_json()

    def test_the_folders_of_the_photos_taken_last_come_first_each_with_todays_picks_its_title_count_and_dates(self):
        reply = self.ask()
        folders = reply["folders"]
        self.assertEqual(["2026-12-09 Lantern walk", "Autumn regatta", "2019 Ridge hike"], [f["name"] for f in folders],
                         "a folder of undated photos alone is listed, or the order is not by the newest Date Taken")
        self.assertEqual(["Lantern walk", "Autumn regatta", "Ridge hike"], [f["title"] for f in folders],
                         "the date in front of a name is not left out of its title (Today's rule)")
        lantern, regatta, hike = folders
        self.assertEqual(paths.key(os.path.join(self.vl.pictures, "2026-12-09 Lantern walk")), paths.key(lantern["path"]))
        self.assertEqual((4, "2026:12:09 20:00:00", "2026:12:09 17:00:00"),
                         (lantern["count"], lantern["newest"], lantern["oldest"]))
        self.assertEqual([self.starred] + self.lantern, [p["id"] for p in lantern["picks"]],
                         "the cover is not the photo Today would pick (the most stars, then the lowest id)")
        # The undated photo is counted with its folder, and picked of none: the picks are dated ones.
        self.assertEqual((3, "2026:12:02 11:00:00", "2026:09:12 09:00:00", 1),
                         (regatta["count"], regatta["newest"], regatta["oldest"], regatta["more"]))
        self.assertEqual([self.regatta_old, self.regatta_new], [p["id"] for p in regatta["picks"]])
        self.assertTrue(all(p["thumb"].startswith("/api/photo-thumb?id=%d" % p["id"]) for f in folders for p in f["picks"]))
        self.assertEqual(1, hike["count"])
        self.assertEqual((False, 0, 24), (reply["more"], reply["offset"], reply["limit"]))
        wren = next(person for person in reply["people"] if person["tag"] == WREN)
        self.assertEqual([wren["id"]], regatta["picks"][0]["people"], "a pick's people, for the export's names")

    def test_last_two_then_show_more_and_a_limit_above_the_last_is_refused(self):
        first = self.ask(limit=2)
        self.assertEqual((["2026-12-09 Lantern walk", "Autumn regatta"], True), ([f["name"] for f in first["folders"]], first["more"]))
        after = self.ask(limit=2, offset=2)
        self.assertEqual((["2019 Ridge hike"], False), ([f["name"] for f in after["folders"]], after["more"]))
        self.assertIsNone(after["cloud"], "a page after the first carries a cloud of its own")
        for limit in ("97", "0", "many", "-1"):
            refused = self.ask(400, limit=limit)
            self.assertIn("1 to 96", refused["error"])
        self.assertIn("whole number", self.ask(400, offset="x")["error"])

    def test_the_cloud_names_what_is_on_the_folders_and_an_item_narrows_them(self):
        cloud = self.ask()["cloud"]
        named = {item.get("tag"): item["count"] for item in cloud["items"]}
        self.assertEqual({"Trips/Coast": 3, WREN: 2}, named)
        person = next(item for item in cloud["items"] if item["kind"] == "person")
        narrowed = self.ask(among=json.dumps(person["source"]))
        self.assertEqual(["Autumn regatta"], [f["name"] for f in narrowed["folders"]])
        self.assertIsNone(narrowed["cloud"], "a narrowed list asked a cloud of its own: the page keeps the one it narrowed")
        coast = self.ask(among=json.dumps({"kind": "keyword_only", "value": "Trips/Coast"}))["folders"]
        self.assertEqual(([self.lantern[0], self.lantern[1], self.lantern[2]], 4),
                         ([p["id"] for p in coast[0]["picks"]], coast[0]["count"]),
                         "a narrowed folder's picks are not of the photos holding the item, or its count is not the folder's")
        self.assertEqual([], self.ask(among=json.dumps({"kind": "keyword_only", "value": "Trips/Nowhere"}))["folders"])
        self.assertIn("keyword_only", self.ask(400, among='{"kind": "folder", "value": "x"}')["error"])

    def test_a_folder_of_clips_alone_is_its_clips_poster_and_one_photo_is_its_own_cover(self):
        clip = self.vl.photo("2026-12-10 Puddles", "splash.mp4", fields={"QuickTime:CreateDate": "2026:12:10 23:00:00"})  # UTC: 15:00 here
        lone = self.vl.photo("2026-12-10 Kite", "kite.jpg", "2026:12:10 08:00:00")
        puddles, kite = self.ask()["folders"][:2]
        self.assertEqual(([clip], "video"), ([p["id"] for p in puddles["picks"]], puddles["picks"][0]["kind"]))
        self.assertTrue(puddles["picks"][0]["thumb"].startswith("/api/photo-thumb?id=%d" % clip), "a clip's thumb is its poster")
        self.assertEqual(([lone], 0), ([p["id"] for p in kite["picks"]], kite["more"]))

    def test_a_photo_added_afterwards_is_the_next_asks(self):
        self.ask()
        newer = self.vl.photo("2019 Ridge hike", "reunion.jpg", "2026:12:10 15:00:00")
        folders = self.ask()["folders"]
        self.assertEqual("2019 Ridge hike", folders[0]["name"])
        self.assertEqual(([self.hike, newer], "2019:07:04 12:00:00"), ([p["id"] for p in folders[0]["picks"]], folders[0]["oldest"]))

    def test_the_walk_stops_one_folder_past_its_page(self):
        conn = library_view.opened(self.vl.library)
        try:
            found, more = store.recent_folders(conn, 1, 1)
        finally:
            conn.close()
        self.assertEqual((["Autumn regatta"], True), ([f.name for f in found], more))


if __name__ == "__main__":
    unittest.main()
