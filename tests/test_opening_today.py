"""The owner opens Today (docs/plans/on-this-day.md, cut 2): GET /api/today?md=MM-DD&year=YYYY&scope=day|week|month answers
the cards of the device's date in every past year of the library the address names (tagpup.services.today.story).

Two libraries of one home each answer their own photos; the same date asked twice answers the same; a clip is on the wall,
never the hero; a date or a scope that is none is 400 with a sentence, before any library is read. New with the route: on
the code before it every request here was a 404. Each pick carries the ids of the people on it and the reply their names
once, read in one statement for every pick (#3977): what the export's Names say, with nothing asked a photo at a time.

Its replies are the page's fixture (tests/frontend/fixtures/today_replies.json, the Today page's and the phone's
Today's tests answer from them): a day with a photo and a clip, another library's week, a month of four years of five
picks with two people on them, a date refused, a library with no photo (what every TagPup page test is answered as it opens on Home, tests/frontend/harness.mjs); then, two photos
of the day tagged with a person and a keyword, the day's cloud, a hide of a photo and of the person, the Hidden list and
the photo's Undo (an unhide). The desktop's cloud, Hidden sheet and hides answer from another
(today_hiding_replies.json, HidingFromTodaysPage; tests/frontend/scenario-hiding-from-today.test.mjs and the write
routes' replies, write-replies.mjs): a photo hidden takes its card's place and its count out of the cloud, and a person
on one photo left leaves it.

Photos are rows as the indexer records them (tests/view_library.py, tests/photo_rows.py add_read); fictional names only.
"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
import web_client  # noqa: E402
from view_library import ViewLibrary  # noqa: E402

from tagpup.core import paths  # noqa: E402
from tagpup.store import today as store_today  # noqa: E402

TODAY_REPLIES = page_fixtures.path_of("today_replies.json")
HIDING_REPLIES = page_fixtures.path_of("today_hiding_replies.json")
WREN = "People/Wren Halloway"
OSSIAN = "People/Ossian Brightwater"


def respelled(reply):
    """`reply` with each pick's path in a folder the page knows: the test's home is no path the page knows."""
    for card in (reply.get("years") or []):
        for pick in card["picks"]:
            pick["path"] = "D:/Photos/%s/%s" % (card["year"], os.path.basename(pick["path"]))
    return reply


class OpeningToday(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.harbour = ViewLibrary(self, "library", home=self.home)
        self.meadow = ViewLibrary(self, "meadow", home=self.home)
        self.pier = self.harbour.photo("2019", "pier.jpg", "2019:06:14 10:00:00", caption="Pier")
        self.swim = self.harbour.photo("2019", "swim.mp4", fields={"QuickTime:CreateDate": "2019:06:14 18:00:00"})
        self.kite = self.meadow.photo("2021", "kite.jpg", "2021:06:16 10:00:00")

    def ask(self, library, **query):
        reply = self.client.get("/%s/api/today" % library, query_string=query)
        return reply.status_code, reply.get_json()

    def test_a_cards_title_is_its_main_photos_or_its_folders(self):
        """The words under a year are the photo shown (the card's first pick, the stage's slide), never another photo's
        caption (#4087, the owner's screenshot): its own caption, else its folder's name without the date in front."""
        main = self.harbour.photo("2018-06-14 - Harbour picnic", "a.jpg", "2018:06:14 10:00:00")
        for name, hour in (("b.jpg", 11), ("c.jpg", 12)):   # the year's most common caption, not on its first photo
            self.harbour.photo("2018-06-14 - Harbour picnic", name, "2018:06:14 %d:00:00" % hour, caption="Practice run")
        captioned = self.harbour.photo("2017-06 Boat week", "d.jpg", "2017:06:14 10:00:00", caption="Wren at the helm")
        self.harbour.photo("2017-06 Boat week", "e.jpg", "2017:06:14 11:00:00", caption="Practice run")
        self.harbour.photo("2017-06 Boat week", "f.jpg", "2017:06:14 12:00:00", caption="Practice run")
        self.harbour.photo("2016-06-14", "g.jpg", "2016:06:14 10:00:00")

        status, reply = self.ask("library", md="06-14", year="2026")
        self.assertEqual(200, status, reply)
        cards = {card["year"]: card for card in reply["years"]}
        self.assertEqual(main, cards[2018]["picks"][0]["id"], "the photo the card and the stage show first")
        self.assertEqual("Harbour picnic", cards[2018]["title"], "no caption of its own: its folder, the date taken off")
        self.assertEqual(captioned, cards[2017]["picks"][0]["id"])
        self.assertEqual("Wren at the helm", cards[2017]["title"], "its own caption, not the year's most common")
        self.assertIsNone(cards[2016]["title"], "a folder named by its date alone says nothing more")

    def test_each_library_answers_its_own_day(self):
        status, reply = self.ask("library", md="06-14", year="2026")
        self.assertEqual(200, status, reply)
        card = reply["years"][0]
        self.assertEqual((2019, 7, "Pier", 0), (card["year"], card["ago"], card["title"], card["more"]))
        self.assertEqual([(self.pier, "photo"), (self.swim, "video")], [(pick["id"], pick["kind"]) for pick in card["picks"]])
        self.assertEqual({"id", "path", "taken", "kind", "thumb", "width", "height", "mtime", "faces", "focus", "people"},
                         set(card["picks"][0]))
        self.assertEqual(([], [], []), (card["picks"][0]["people"], card["picks"][1]["people"], reply["people"]),
                         "a pick with nobody on it, and nobody to name")
        self.assertEqual(paths.key(self.harbour.path_of(self.pier)), paths.key(card["picks"][0]["path"]),
                         "the file the stage asks /api/photo-file for")
        self.assertEqual((self.pier, None), (reply["hero"], reply["fallback"]))
        self.assertEqual(reply, self.ask("library", md="06-14", year="2026")[1], "asked again, the same")

        status, reply = self.ask("meadow", md="06-14", year="2026", scope="day")
        self.assertEqual(200, status, reply)
        self.assertEqual(("week", 2021, self.kite), (reply["fallback"]["shown"], reply["years"][0]["year"], reply["hero"]),
                         "the other library's own photo, its week, never the first library's")

    def four_years(self):
        """A library of four Junes of six photos each, on six days: the first of each June Wren, the second Ossian and
        Wren, the third nobody, and so on; the sixth is the year's `more`. {year: [photo id]}."""
        family = ViewLibrary(self, "family", home=self.home)
        family.tree(WREN, OSSIAN, face_root="People")
        people = ((WREN,), (OSSIAN, WREN), ())
        years = {year: [family.photo(str(year), "june_%02d.jpg" % day, "%d:06:%02d 10:00:00" % (year, day),
                                     tags=people[i % 3])
                        for i, day in enumerate((3, 8, 13, 18, 23, 28))]
                 for year in (2019, 2020, 2021, 2022)}
        return family, years

    def test_a_month_of_four_years_carries_its_peoples_names_once(self):
        """Ticking Names on a month of four years of five picks (#3977): each pick carries its people's ids as photo_people
        lists them, and the reply each person once, as person_ids.Directory names them -- read in one statement for all
        twenty picks, not one a photo."""
        family, years = self.four_years()
        wren, ossian = (family.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", tag)[0][0] for tag in (WREN, OSSIAN))
        asked = mock.patch.object(store_today, "people", wraps=store_today.people)
        with asked as people:
            status, reply = self.ask("family", md="06-14", year="2026", scope="month")
        self.assertEqual(200, status, reply)
        self.assertEqual(1, people.call_count, "one read of the people for every pick")
        self.assertEqual(20, len(set(people.call_args.args[1])))
        self.assertEqual([2022, 2021, 2020, 2019], [card["year"] for card in reply["years"]])
        for card in reply["years"]:
            self.assertEqual(years[card["year"]][:5], [pick["id"] for pick in card["picks"]])
            self.assertEqual(1, card["more"])
            for pick in card["picks"]:
                listed = [tag_id for (tag_id,) in family.rows(
                    "SELECT tag_id FROM photo_people WHERE photo_id = ? ORDER BY position", pick["id"])]
                self.assertEqual(listed, pick["people"], "as the photo's people list them")
            self.assertEqual([[wren], sorted([wren, ossian]), [], [wren], sorted([wren, ossian])],
                             [sorted(pick["people"]) for pick in card["picks"]])
        self.assertEqual([{"id": ossian, "name": "Ossian Brightwater", "tag": OSSIAN},
                          {"id": wren, "name": "Wren Halloway", "tag": WREN}], reply["people"], "each once, by name")

    def test_a_date_or_scope_that_is_none_is_refused_with_a_sentence(self):
        for query in ({"md": "02-29", "year": "2026"}, {"md": "6-14", "year": "2026"}, {"year": "2026"},
                      {"md": "06-14"}, {"md": "06-14", "year": "2026", "scope": "year"}):
            status, reply = self.ask("library", **query)
            self.assertEqual(400, status, query)
            self.assertTrue(reply["error"], "a sentence says why")

    def test_the_replies_the_today_page_answers_from(self):
        ViewLibrary(self, "bare", home=self.home)
        replies = {"day": self.ask("library", md="06-14", year="2026"),
                   "fallback": self.ask("meadow", md="06-14", year="2026", scope="day"),
                   "month": (self.four_years(), self.ask("family", md="06-14", year="2026", scope="month"))[1],
                   "refused": self.ask("library", md="02-29", year="2026"),
                   "nothing": self.ask("bare", md="06-14", year="2026")}
        self.assertEqual([200, 200, 200, 400, 200], [status for status, _reply in replies.values()])
        self.assertEqual("none", replies["nothing"][1]["fallback"]["shown"])
        replies.update(self.cloud_and_hiding())
        self.assertEqual({"cloud": 200, "hide": 200, "hide_person": 200, "hidden": 200, "unhide": 200},
                         {name: replies[name][0] for name in ("cloud", "hide", "hide_person", "hidden", "unhide")})
        for _status, reply in replies.values():
            respelled(reply)
        text = json.dumps({name: {"status": status, "reply": reply} for name, (status, reply) in replies.items()},
                          sort_keys=True, indent=1) + "\n"
        self.assertNotIn(json.dumps(self.home.root)[1:-1], text, "a path of the test's home left in")
        page_fixtures.hold_to(self, TODAY_REPLIES, text, "tests.test_opening_today", "the Today page")

    def cloud_and_hiding(self):
        """The day's cloud once two more photos of it carry a person and a keyword (15, the phone's), a hide of the pier
        and of the person, the Hidden list then, and the pier's Undo: {name: (status, reply)}."""
        self.harbour.tree(WREN, "Trips/Coast", face_root="People")
        for hour in (12, 13):
            self.harbour.photo("2019", "coast_%d.jpg" % hour, "2019:06:14 %d:00:00" % hour, tags=(WREN, "Trips/Coast"))
        node = self.harbour.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", WREN)[0][0]
        window = self.ask("library", md="06-14", year="2026")[1]["window"]["value"]
        asked = (("cloud", self.client.get("/library/api/today/cloud", query_string={"window": window, "limit": 15})),
                 ("hide", self.client.post("/library/api/today/hide", json={"photo": self.pier})),
                 ("hide_person", self.client.post("/library/api/today/hide", json={"person": node})),
                 ("hidden", self.client.get("/library/api/today/hidden")),
                 ("unhide", self.client.post("/library/api/today/unhide", json={"photo": self.pier})))
        return {name: (reply.status_code, reply.get_json()) for name, reply in asked}


class HidingFromTodaysPage(unittest.TestCase):
    """What the Today page's cloud, hides and Hidden sheet answer from, each the real route's reply in order: the day,
    its cloud, the day narrowed to Wren (the cloud's item, owner 2026-12-11), a photo hidden, the day and the cloud after it, the same photo hidden again, a person and the day hidden,
    the Hidden sheet, an unhide, and a hide of a photo the library does not hold."""

    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.vl = ViewLibrary(self, "library", home=self.home)
        self.vl.tree("Trips/Coast", WREN, face_root="People")
        self.pier = self.vl.photo("2019", "pier.jpg", "2019:06:14 10:00:00", tags=["Trips/Coast", WREN])
        self.dunes = self.vl.photo("2019", "dunes.jpg", "2019:06:14 12:00:00", tags=["Trips/Coast", WREN])
        self.kite = self.vl.photo("2020", "kite.jpg", "2020:06:14 10:00:00", tags=["Trips/Coast"])
        self.vl.photo("2021", "lane.jpg", "2021:01:02 10:00:00")   # another day: each item scores above 0, not alike
        (self.wren,), = self.vl.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", WREN)

    def get(self, route, **query):
        reply = self.client.get("/library/api/today%s" % route, query_string=query)
        return reply.status_code, respelled(reply.get_json())

    def post(self, route, body):
        reply = self.client.post("/library/api/today/%s" % route, json=body)
        return reply.status_code, reply.get_json()

    def test_the_replies_the_today_page_hides_from(self):
        replies = {"today": self.get("", md="06-14", year="2026")}
        window = replies["today"][1]["window"]["value"]
        replies["cloud"] = self.get("/cloud", window=window)
        wren = next(item for item in replies["cloud"][1]["items"] if item["kind"] == "person")
        replies["today_wren"] = self.get("", md="06-14", year="2026", among=json.dumps(wren["source"]))
        replies["hide"] = self.post("hide", {"photo": self.pier})
        replies["today_after"] = self.get("", md="06-14", year="2026")
        replies["cloud_after"] = self.get("/cloud", window=window)
        replies["hide_again"] = self.post("hide", {"photo": self.pier})
        replies["hide_person"] = self.post("hide", {"person": self.wren})
        replies["hide_day"] = self.post("hide", {"day": "06-14"})
        replies["hidden"] = self.get("/hidden")
        replies["unhide"] = self.post("unhide", {"photo": self.pier})
        replies["refused"] = self.post("hide", {"photo": self.kite + 100})
        self.assertEqual([200] * 11 + [404], [status for status, _reply in replies.values()])

        counted = lambda name: {item["tag"]: item["count"] for item in replies[name][1]["items"]}  # noqa: E731
        self.assertEqual(({"Trips/Coast": 3, WREN: 2}, {"Trips/Coast": 2}), (counted("cloud"), counted("cloud_after")),
                         "the photo hidden is out of the cloud's counts; Wren, on one photo left, leaves it")
        shown = lambda name: {pick["id"] for card in replies[name][1]["years"] for pick in card["picks"]}  # noqa: E731
        self.assertEqual(({self.pier, self.dunes, self.kite}, {self.dunes, self.kite}), (shown("today"), shown("today_after")))
        self.assertEqual(({self.pier, self.dunes}, replies["today"][1]["window"]), (shown("today_wren"), replies["today_wren"][1]["window"]),
                         "narrowed to Wren: her photos alone, of the same window")
        self.assertEqual([1, 0, 1, 1, 1], [replies[name][1]["changed"]
                                           for name in ("hide", "hide_again", "hide_person", "hide_day", "unhide")])
        hidden = replies["hidden"][1]
        self.assertEqual(([self.pier], [self.wren], ["06-14"]),
                         ([photo["id"] for photo in hidden["photos"]], [person["id"] for person in hidden["people"]],
                          hidden["days"]))
        self.assertTrue(hidden["photos"][0]["thumb"].startswith("/api/photo-thumb?id=%d&" % self.pier),
                        "the sheet shows a photo by its thumbnail")

        text = json.dumps({name: {"status": status, "reply": reply} for name, (status, reply) in replies.items()},
                          sort_keys=True, indent=1) + "\n"
        self.assertNotIn(json.dumps(self.home.root)[1:-1], text, "a path of the test's home left in")
        page_fixtures.hold_to(self, HIDING_REPLIES, text, "tests.test_opening_today", "the Today page's cloud and hides")


if __name__ == "__main__":
    unittest.main()
