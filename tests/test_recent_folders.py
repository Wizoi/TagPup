"""Recent (docs/plans/recent-folders.md; owner 2026-12-11, "seeing recent folders"): GET /api/library/recent-folders
answers the folders holding the photos taken last, newest first, by Date Taken, each with how many photos it holds
directly, its newest and oldest Date Taken and its newest photos' thumbnails (tagpup.services.library_view.recent_folders).

The owner opens Recent after a day out: the folder of that day is first, though an older folder was indexed after it; a
folder of undated photos alone is no folder of the photos taken last; a folder whose newest photo is older than the
others' is listed after them; the list stops at the limit, read by a walk that stops. A photo added afterwards is the next
ask's, nothing stored.

New with the route: on the code before it every request here was a 404.

Photos are rows as the indexer records them (tests/view_library.py, tests/photo_rows.py add_read); fictional names only.
"""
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


class RecentFolders(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self)
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        photo = self.vl.photo
        # The day out, indexed first; an old trip's folder indexed after it, so the newest ids are not the newest photos.
        self.lantern = [photo("2026-12-09 Lantern walk", "walk%d.jpg" % n, "2026:12:09 %02d:00:00" % (18 + n))
                        for n in range(3)]
        self.regatta_old = photo("Autumn regatta", "start.jpg", "2026:09:12 09:00:00")
        self.regatta_new = photo("Autumn regatta", "finish.jpg", "2026:12:02 11:00:00")
        self.regatta_undated = photo("Autumn regatta", "scan.jpg")
        self.hike = photo("2019 Ridge hike", "summit.jpg", "2019:07:04 12:00:00")
        photo("Scans", "box1.jpg")
        photo("Scans", "box2.jpg")

    def ask(self):
        reply = self.client.get("/library/api/library/recent-folders")
        self.assertEqual(200, reply.status_code, reply.data)
        return reply.get_json()["folders"]

    def test_the_folders_of_the_photos_taken_last_come_first_each_with_its_count_dates_and_newest_photos(self):
        folders = self.ask()
        self.assertEqual(["2026-12-09 Lantern walk", "Autumn regatta", "2019 Ridge hike"], [f["name"] for f in folders],
                         "a folder of undated photos alone is listed, or the order is not by the newest Date Taken")
        lantern, regatta, hike = folders
        self.assertEqual(paths.key(os.path.join(self.vl.pictures, "2026-12-09 Lantern walk")), paths.key(lantern["path"]))
        self.assertEqual((3, "2026:12:09 20:00:00", "2026:12:09 18:00:00"),
                         (lantern["count"], lantern["newest"], lantern["oldest"]))
        self.assertEqual([self.lantern[2], self.lantern[1], self.lantern[0]], [p["id"] for p in lantern["photos"]])
        # The undated photo is counted with its folder, and shown of none: the newest photos are dated ones.
        self.assertEqual((3, "2026:12:02 11:00:00", "2026:09:12 09:00:00"), (regatta["count"], regatta["newest"], regatta["oldest"]))
        self.assertEqual([self.regatta_new, self.regatta_old], [p["id"] for p in regatta["photos"]])
        self.assertTrue(all(p["thumb"].startswith("/api/photo-thumb?id=%d" % p["id"]) for f in folders for p in f["photos"]))
        self.assertEqual(1, hike["count"])

    def test_a_photo_added_afterwards_is_the_next_asks(self):
        self.ask()
        newer = self.vl.photo("2019 Ridge hike", "reunion.jpg", "2026:12:10 15:00:00")
        folders = self.ask()
        self.assertEqual("2019 Ridge hike", folders[0]["name"])
        self.assertEqual(([newer, self.hike], "2019:07:04 12:00:00"), ([p["id"] for p in folders[0]["photos"]], folders[0]["oldest"]))

    def test_the_list_stops_at_its_limit_and_shows_at_most_its_picks_of_a_folder(self):
        conn = library_view.opened(self.vl.library)
        try:
            found = store.recent_folders(conn, 2, 2)
        finally:
            conn.close()
        self.assertEqual(["2026-12-09 Lantern walk", "Autumn regatta"], [f.name for f in found])
        self.assertEqual((self.lantern[2], self.lantern[1]), found[0].picks)


if __name__ == "__main__":
    unittest.main()
