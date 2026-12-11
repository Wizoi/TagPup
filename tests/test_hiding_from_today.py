"""The owner hides from Today (docs/plans/on-this-day.md, cut 4): a photo, a person or a month-day of every year, through
POST /api/today/hide and /api/today/unhide, listed by GET /api/today/hidden (tagpup.services.today).

A hidden person takes every photo tagged with them out of Today, group photos too, and the Library still holds them all;
the hide is in the library (a setting), so a new app on the same library hides it still; each hide is a History line
that undoes, and Today's own Undo is an unhide. Hiding twice, or unhiding what is not hidden, changes nothing; a person
merged or deleted since is listed to be unhidden, a photo deleted since is not listed; each library hides its own; a
window whose every photo is hidden falls back as an empty one does, its hero never hidden; two hides at once never lose
one. New with the routes: on the code before them every request here was a 404.

Photos are rows as the indexer records them (tests/view_library.py, tests/photo_rows.py add_read); fictional names only.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_client  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.services import settings as settings_service  # noqa: E402
from tagpup.services import today  # noqa: E402
from tagpup.store import photos as store_photos  # noqa: E402
from tagpup.web import app as web  # noqa: E402

ROWAN, IVY = "People/Rowan Thackeray", "People/Ivy Brennock"


class HidingFromToday(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.vl.tree(ROWAN, IVY, face_root="People")
        (self.rowan,), (self.ivy,), (self.people,) = (
            self.vl.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", tag)[0] for tag in (ROWAN, IVY, "People"))
        self.alone = self.vl.photo("2019", "rowan.jpg", "2019:06:14 09:00:00", tags=[ROWAN])
        self.group = self.vl.photo("2019", "both.jpg", "2019:06:14 11:00:00", tags=[ROWAN, IVY])
        self.ivy_alone = self.vl.photo("2018", "ivy.jpg", "2018:06:14 10:00:00", tags=[IVY])
        self.beach = self.vl.photo("2017", "beach.jpg", "2017:06:14 10:00:00")
        self.kite = self.vl.photo("2016", "kite.jpg", "2016:06:16 10:00:00")       # the week of Jun 14, not the day
        self.parade = self.vl.photo("2015", "parade.jpg", "2015:07:04 10:00:00")   # another month

    def today(self, library="library", client=None, scope="day"):
        reply = (client or self.client).get("/%s/api/today" % library, query_string={"md": "06-14", "year": "2026",
                                                                                     "scope": scope})
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def shown(self, reply):
        return {pick["id"] for card in reply["years"] for pick in card["picks"]}

    def post(self, what, body, library="library"):
        reply = self.client.post("/%s/api/today/%s" % (library, what), json=body)
        return reply.status_code, reply.get_json()

    def hidden(self, library="library"):
        reply = self.client.get("/%s/api/today/hidden" % library)
        self.assertEqual(200, reply.status_code, reply.get_json())
        return reply.get_json()

    def changes(self):
        return [entry for entry in journal_service.history(self.vl.library, limit=100)["changes"]
                if entry["operation"] == settings_service.CHANGE]

    def test_a_hidden_person_leaves_the_cloud_with_the_photos(self):
        window = self.today()["window"]["value"] if "value" in self.today()["window"] else None
        names = lambda: {item.get("name") for item in self.client.get(  # noqa: E731
            "/library/api/today/cloud", query_string={"window": window}).get_json()["items"]}
        self.assertTrue(window)
        self.assertIn("Rowan Thackeray", names())
        self.post("hide", {"person": self.rowan})
        self.assertNotIn("Rowan Thackeray", names(), "the cloud counts the photos Today shows, a hidden person's are not")

    def test_a_hidden_person_leaves_today_group_photos_too_and_stays_hidden_in_a_new_app(self):
        before = self.today()
        self.assertEqual({self.alone, self.group, self.ivy_alone, self.beach}, self.shown(before))

        status, hid = self.post("hide", {"person": self.rowan})
        self.assertEqual((200, 1), (status, hid["changed"]), hid)
        reply = self.today()
        self.assertEqual({self.ivy_alone, self.beach}, self.shown(reply), "their photo and their group photo leave")
        self.assertEqual([2018, 2017], [card["year"] for card in reply["years"]], "2019 held only their photos: no card")
        self.assertNotIn(reply["hero"], (self.alone, self.group))
        self.assertIsNone(reply["fallback"])

        # The window's grid (a card's "See all", a cloud item's) holds what Today shows (#3942); the Library still holds
        # their photos everywhere else: the month's grid has them.
        grid = self.client.post("/library/api/library/ids", json=dict(reply["window"])).get_json()
        self.assertEqual({self.ivy_alone, self.beach}, set(grid["ids"]))
        card = next(card for card in reply["years"] if card["year"] == 2018)
        seen = self.client.post("/library/api/library/ids", json=dict(card["window"])).get_json()
        self.assertEqual(len(card["picks"]) + card["more"], seen["total"], "See all N opens N")
        month = self.client.post("/library/api/library/ids", json={"kind": "month", "value": "2019-06"}).get_json()
        self.assertEqual({self.alone, self.group}, set(month["ids"]))

        # The hide is the library's: another app on it (a restart, the installed copy) hides the person still.
        again = web.create_app("tagpup", startup=Library(self.vl.path), runtime=Runtime())
        again.testing = True
        self.assertEqual(self.shown(reply), self.shown(self.today(client=again.test_client())))
        self.assertEqual([{"id": self.rowan, "name": "Rowan Thackeray", "tag": ROWAN}], self.hidden()["people"])

    def test_each_hide_is_a_history_line_that_undoes_and_todays_undo_is_an_unhide(self):
        status, hid = self.post("hide", {"photo": self.beach})
        self.assertEqual((200, 1), (status, hid["changed"]), hid)
        self.assertNotIn(self.beach, self.shown(self.today()))
        [line] = self.changes()
        self.assertEqual((hid["change"], {"settings": ["today.hidden_photos"]}), (line["id"], line["summary"]))

        undone = self.client.post("/library/api/history/%d/undo" % hid["change"], json={"apply": True})
        self.assertEqual(200, undone.status_code, undone.get_json())
        self.assertIn(self.beach, self.shown(self.today()), "undone from History, the photo is back")

        self.assertEqual(1, self.post("hide", {"day": "06-14"})[1]["changed"])
        self.assertEqual("week", self.today()["fallback"]["shown"])
        status, shown = self.post("unhide", {"day": "06-14"})
        self.assertEqual((200, 1), (status, shown["changed"]), shown)
        self.assertIsNone(self.today()["fallback"], "Today's Undo, an unhide: the day is back")
        self.assertEqual(3, len(self.changes()), "the hide, the second hide and the unhide; History's undo is its own line")

    def test_hiding_twice_or_unhiding_what_is_not_hidden_changes_nothing(self):
        self.assertEqual([1, 0], [self.post("hide", {"photo": self.beach})[1]["changed"] for _ in range(2)])
        self.assertEqual(0, self.post("unhide", {"photo": self.kite})[1]["changed"])
        self.assertEqual(0, self.post("unhide", {"person": self.ivy})[1]["changed"])
        self.assertEqual([1, 0], [self.post("unhide", {"photo": self.beach})[1]["changed"] for _ in range(2)])
        self.assertEqual(2, len(self.changes()), "a change that changes nothing writes no History line")
        self.assertEqual({"photos": [], "people": [], "days": []}, self.hidden())

    def test_a_person_gone_since_is_listed_to_unhide_and_a_photo_deleted_since_is_not(self):
        for body in ({"person": self.rowan}, {"photo": self.beach}, {"day": "12-25"}, {"photo": self.kite}):
            self.assertEqual(200, self.post("hide", body)[0], body)
        self.assertEqual([self.kite, self.beach], [photo["id"] for photo in self.hidden()["photos"]], "the last hidden first")

        # Deleted from the tree: a delete leaves the id naming no node (a merge hands it to the person kept:
        # tests/test_a_merge_keeps_who_today_hides.py).
        self.vl.forget(ROWAN)
        store_photos.forget_photo(self.vl.path, self.vl.path_of(self.beach))
        listed = self.hidden()
        self.assertEqual(([{"id": self.rowan, "name": None, "tag": None}], [self.kite], ["12-25"]),
                         (listed["people"], [photo["id"] for photo in listed["photos"]], listed["days"]))
        self.assertEqual(404, self.post("hide", {"person": self.rowan})[0], "no person to hide now")
        self.assertEqual(1, self.post("unhide", {"person": self.rowan})[1]["changed"], "but one to unhide")
        self.assertEqual([], self.hidden()["people"])

    def test_each_library_hides_its_own(self):
        meadow = ViewLibrary(self, "meadow", home=self.home)
        kite = meadow.photo("2021", "kite.jpg", "2021:06:14 10:00:00")
        self.assertEqual(1, self.post("hide", {"day": "06-14"})[1]["changed"])
        self.assertEqual({kite}, self.shown(self.today("meadow")))
        self.assertEqual({"photos": [], "people": [], "days": []}, self.hidden("meadow"))
        self.assertEqual(["06-14"], self.hidden()["days"])

    def test_a_window_whose_every_photo_is_hidden_falls_back_and_its_hero_is_never_hidden(self):
        for body in ({"person": self.rowan}, {"person": self.ivy}, {"photo": self.beach}):
            self.assertEqual(1, self.post("hide", body)[1]["changed"], body)
        reply = self.today()
        self.assertEqual(("week", [2016], self.kite), (reply["fallback"]["shown"], [c["year"] for c in reply["years"]],
                                                       reply["hero"]))
        self.assertEqual(1, self.post("hide", {"photo": self.kite})[1]["changed"])
        reply = self.today()
        self.assertEqual(("nearest", {self.parade}, self.parade),
                         (reply["fallback"]["shown"], self.shown(reply), reply["hero"]), "the month empty, the nearest day")
        self.assertEqual(1, self.post("hide", {"day": "07-04"})[1]["changed"])
        reply = self.today()
        self.assertEqual(("none", [], None), (reply["fallback"]["shown"], reply["years"], reply["hero"]))

    def test_two_hides_at_once_never_lose_one(self):
        # Another tab hides a photo between this hide's read of the list and its write: this one reads the list again
        # and lands beside the other, each hide its own History line (#3935).
        real_read, raced = settings_service.store_settings.read, []

        def read_then_another_hides(path):
            held = real_read(path)
            if not raced:
                raced.append(None)
                raced[0] = today.hide(self.vl.library, today.PHOTO, self.kite)
            return held

        with mock.patch.object(settings_service.store_settings, "read", side_effect=read_then_another_hides):
            first = today.hide(self.vl.library, today.PHOTO, self.beach)
        self.assertEqual(1, raced[0].changed)
        self.assertEqual((1, None), (first.changed, first.refused))
        self.assertNotEqual(raced[0].details["change"], first.details["change"])
        self.assertEqual({self.beach, self.kite}, {photo["id"] for photo in self.hidden()["photos"]})

    def test_what_is_none_is_refused_with_a_sentence(self):
        for body, status in (({}, 400), ({"photo": self.beach, "day": "06-14"}, 400), ({"photo": str(self.beach)}, 400),
                             ({"photo": True}, 400), ({"day": "02-30"}, 400), ({"album": 3}, 400),
                             ({"person": self.people}, 400), ({"photo": 999999}, 404), ({"person": 999999}, 404)):
            code, reply = self.post("hide", body)
            self.assertEqual(status, code, (body, reply))
            self.assertTrue(reply["error"], "a sentence says why")
        self.assertEqual([], self.changes(), "nothing written")


if __name__ == "__main__":
    unittest.main()
