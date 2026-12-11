"""The cloud under Today (docs/plans/on-this-day.md, cut 3; tagpup.services.today.cloud, GET /api/today/cloud): the people
and keywords of the photos Today shows of a window, each counted as the grid of the window and the item -- a search of
both -- counts them, ranked by how much more often they are on these photos than on the library's, or by their count when
the owner asks for counts. A click on one narrows Today to its photos (`story`'s `among`, owner 2026-12-11): the same
window, the cards of the photos holding it alone, each card's photos what its year's grid of both opens.

Scenarios: every item's count is its grid's, with a photo and a person hidden from Today too (#3942: the window's grid
leaves out what Today hides, the month keeps it); what is particular to the day leads, what is everywhere follows, and the
counts toggle puts the most photos first; an item on one photo, and a window of one photo, show nothing; a group of
people and a tag hidden from autocomplete stay out; the desktop's 30 and the phone's 15; a tag renamed between two asks
is named anew (the library's baseline is read again); two libraries each their own; a window or a limit that is none is
400 with a sentence. Rows as the indexer stores them (tests/view_library.py, tests/photo_rows.py add_read), in a home of
their own. Fictional names only.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import view_library  # noqa: E402
import web_client  # noqa: E402

from tagpup.core.result import Refused  # noqa: E402
from tagpup.services import library_view, today  # noqa: E402
from tagpup.store import derived, taxonomy  # noqa: E402

WREN, ROWAN = "People/Wren Halloway", "People/Rowan Thackeray"
#: Jun 14 of every year to 2025: the window Today shows on Jun 14, 2026.
JUNE_14 = "06-14..06-14,1990..2025"


class TheCloud(unittest.TestCase):
    def setUp(self):
        self.vl = view_library.ViewLibrary(self)
        self.vl.tree("Trips/Coast", "Trips/Coast/Pier", "Places/Home", WREN, ROWAN, face_root="People")
        self.count = 0

    def photo(self, taken, *tags):
        self.count += 1
        return self.vl.photo(taken[:4], "IMG_%04d.jpg" % self.count, taken=taken, tags=tags)

    def cloud(self, window=JUNE_14, **asked):
        return today.cloud(self.vl.library, window, **asked)

    def grid(self, window, source):
        """How many photos the grid a click on the item opens holds: the window and the item, a search of both."""
        return library_view.ids(self.vl.library, "search", {"all_of": [{"kind": "day", "value": window}, source]})["total"]

    def test_every_item_counts_what_its_grid_opens(self):
        self.photo("2019:06:14 10:00:00", "Trips/Coast", "Trips/Coast/Pier", WREN)
        self.photo("2019:06:14 11:00:00", "Trips/Coast", WREN, ROWAN)
        self.photo("2021:06:14 09:00:00", "Trips/Coast/Pier", ROWAN, WREN)
        self.photo("2021:06:14 09:30:00", "Trips/Coast/Pier")
        self.photo("2021:01:02 09:00:00", "Trips/Coast", WREN)            # outside the window
        found = self.cloud()
        self.assertEqual((4, {"kind": "day", "value": JUNE_14, "recursive": False}), (found["total"], found["window"]))
        counted = {item.get("person") or item["tag"]: item["count"] for item in found["items"]}
        wren, rowan = (self.vl.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", tag)[0][0] for tag in (WREN, ROWAN))
        self.assertEqual({"Trips/Coast": 2, "Trips/Coast/Pier": 3, "id:%d" % wren: 3, "id:%d" % rowan: 2}, counted,
                         "a keyword its exact node (the Pier is not the Coast's), a person by id")
        for item in found["items"]:
            self.assertEqual(item["count"], self.grid(JUNE_14, item["source"]), item)
        person = next(item for item in found["items"] if item["kind"] == "person" and item["tag"] == WREN)
        self.assertEqual(("Wren Halloway", {"kind": "person", "value": WREN, "recursive": False}),
                         (person["name"], person["source"]))
        self.assertEqual(found, self.cloud(), "asked again, the same")

    def test_with_a_photo_and_a_person_hidden_each_item_still_opens_exactly_its_count(self):
        """#3942: the cloud counts the photos Today shows; the grid an item opens is of the same window, which leaves out
        what Today hides wherever it is read, so it holds exactly the count. The Library still holds the hidden photos: the
        month's grid has them."""
        first = self.photo("2019:06:14 10:00:00", "Trips/Coast", WREN)
        self.photo("2019:06:14 11:00:00", "Trips/Coast", WREN)
        self.photo("2020:06:14 11:00:00", "Trips/Coast", WREN)
        group = self.photo("2021:06:14 09:00:00", "Trips/Coast", WREN, ROWAN)
        self.photo("2021:06:14 09:30:00", "Trips/Coast")
        rowan = self.vl.rows("SELECT id FROM tag_taxonomy WHERE tag = ?", ROWAN)[0][0]
        self.assertEqual(1, today.hide(self.vl.library, today.PHOTO, first).changed)
        self.assertEqual(1, today.hide(self.vl.library, today.PERSON, rowan).changed)
        found = self.cloud()
        self.assertEqual(3, found["total"])
        self.assertEqual({"Trips/Coast": 3, WREN: 2}, {item["tag"]: item["count"] for item in found["items"]})
        for item in found["items"]:
            self.assertEqual(item["count"], self.grid(JUNE_14, item["source"]), item)
        month = library_view.ids(self.vl.library, "any_of", [{"kind": "month", "value": "2019-06"},
                                                             {"kind": "month", "value": "2021-06"}])
        self.assertTrue({first, group} <= set(month["ids"]), "the Library still holds them, in their months")

    def test_an_item_narrows_today_to_its_photos_in_the_same_window_each_card_its_grid(self):
        """The owner presses a person in the cloud: the stage and the wall keep the window they showed and hold only the
        photos with that person, each year's card as many as the grid of the year and the person opens; a year without
        them has no card. A tag alone is the exact node, as its cloud item counts it. A photo Today hides stays out."""
        first = self.photo("2019:06:14 10:00:00", "Trips/Coast", WREN)
        coast = self.photo("2019:06:14 10:30:00", "Trips/Coast")
        pier = self.photo("2021:06:14 09:00:00", "Trips/Coast/Pier", WREN)
        hidden = self.photo("2021:06:14 11:00:00", "Trips/Coast/Pier", WREN)
        self.photo("2023:06:14 09:00:00", "Places/Home")
        self.assertEqual(1, today.hide(self.vl.library, today.PHOTO, hidden).changed)
        whole = today.story(self.vl.library, "06-14", "2026")
        self.assertEqual([2023, 2021, 2019], [card["year"] for card in whole["years"]])
        items = {item.get("name") or item["tag"]: item for item in self.cloud(whole["window"]["value"])["items"]}
        wren = today.story(self.vl.library, "06-14", "2026", among=items["Wren Halloway"]["source"])
        self.assertEqual(whole["window"], wren["window"], "the window the cloud was asked of")
        self.assertEqual([2021, 2019], [card["year"] for card in wren["years"]], "2023 has no photo of Wren")
        for card in wren["years"]:
            shown = len(card["picks"]) + card["more"]
            self.assertEqual(shown, self.grid(card["window"]["value"], items["Wren Halloway"]["source"]), card["year"])
        self.assertEqual(first, whole["hero"])
        self.assertEqual({first, pier}, {pick["id"] for card in wren["years"] for pick in card["picks"]})
        self.assertEqual(first, wren["hero"], "the best photo holding Wren")
        self.assertEqual(items["Wren Halloway"]["count"], sum(len(c["picks"]) + c["more"] for c in wren["years"]))
        alone = today.story(self.vl.library, "06-14", "2026", among={"kind": "keyword_only", "value": "Trips/Coast"})
        self.assertEqual({first, coast}, {pick["id"] for card in alone["years"] for pick in card["picks"]},
                         "the Pier is not the Coast")
        nobody = today.story(self.vl.library, "06-14", "2026", among={"kind": "person", "value": "People/Nobody Here"})
        self.assertEqual(([], None), (nobody["years"], nobody["hero"]))
        for wrong in ({"kind": "folder", "value": "C:/x"}, "not json", {"kind": "person"}):
            with self.assertRaises(Refused, msg=wrong):
                today.story(self.vl.library, "06-14", "2026", among=wrong)

    def test_what_is_particular_to_the_day_leads_and_the_counts_toggle_puts_the_most_photos_first(self):
        self.photo("2019:06:14 10:00:00", "Places/Home", "Trips/Coast")
        self.photo("2020:06:14 10:00:00", "Places/Home", "Trips/Coast")
        self.photo("2020:06:14 12:00:00", "Places/Home")
        self.photo("2020:06:14 13:00:00")
        for day in range(1, 11):
            self.photo("2020:01:%02d 10:00:00" % day, "Places/Home")
        scored = self.cloud()["items"]
        self.assertEqual(["Trips/Coast", "Places/Home"], [item["tag"] for item in scored],
                         "the Coast is on half the day and one photo in seven of the library; Home is everywhere")
        self.assertGreater(scored[0]["score"], 0)
        self.assertLess(scored[1]["score"], 0, "on fewer of the day's photos than of the library's")
        counted = self.cloud(raw=True)
        self.assertEqual(([("Places/Home", 3), ("Trips/Coast", 2)], True),
                         ([(item["tag"], item["count"]) for item in counted["items"]], counted["raw"]))

    def test_an_item_on_one_photo_and_a_window_of_one_photo_show_nothing(self):
        self.photo("2019:06:14 10:00:00", "Trips/Coast", "Places/Home", WREN)
        self.assertEqual([], self.cloud()["items"], "a window of one photo")
        self.photo("2020:06:14 10:00:00", "Trips/Coast")
        self.assertEqual(["Trips/Coast"], [item["tag"] for item in self.cloud()["items"]], "the others are on one photo")
        self.assertEqual((0, []), (lambda found: (found["total"], found["items"]))(self.cloud("03-03..03-03,1990..2025")),
                         "a window of no photo")

    def test_a_group_of_people_and_a_hidden_tag_stay_out(self):
        self.vl.tree("Family/Marlowe/Tamsin Marlowe", face_root="Family")
        self.vl.tree("Old/Scans")
        for hour in (10, 11):
            self.photo("2019:06:14 %d:00:00" % hour, "Family/Marlowe", "Old/Scans", "Trips/Coast")
        self.assertEqual({"Old/Scans", "Trips/Coast"}, {item["tag"] for item in self.cloud()["items"]},
                         "a group of people (a node holding faces, people under it) is no keyword")
        taxonomy.set_branch_flags(self.vl.conn, "Old", hidden=1)
        self.vl.conn.commit()
        self.assertEqual(["Trips/Coast"], [item["tag"] for item in self.cloud()["items"]], "a tag under a hidden branch")

    def test_the_desktops_thirty_and_the_phones_fifteen(self):
        tags = ["Trips/Stop %02d" % each for each in range(31)]
        self.vl.tree(*tags)
        for hour in (10, 11):
            self.photo("2019:06:14 %d:00:00" % hour, *tags)
        self.assertEqual(30, len(self.cloud()["items"]))
        self.assertEqual(tags[:15], [item["tag"] for item in self.cloud(limit="15")["items"]], "ties by name")
        for limit in ("0", "31", "x", "-1"):
            with self.assertRaises(Refused, msg=limit):
                self.cloud(limit=limit)

    def test_a_tag_new_since_the_last_ask_is_weighed_against_the_library_as_it_is_now(self):
        self.vl.tree("Trips/Bay")   # in the tree before the first ask: only the photos move after it
        for hour in (10, 11):
            self.photo("2019:06:14 %d:00:00" % hour, "Trips/Coast", WREN)
        self.assertEqual([WREN, "Trips/Coast"], sorted(item["tag"] for item in self.cloud()["items"]))
        for hour in (12, 13):
            self.photo("2020:06:14 %d:00:00" % hour, "Trips/Bay")
        found = {item["tag"]: item for item in self.cloud()["items"]}
        self.assertEqual({"Trips/Bay": 2, "Trips/Coast": 2, WREN: 2}, {tag: item["count"] for tag, item in found.items()},
                         "the library's baseline read again: a tag it did not hold before is weighed, not a failure")
        for item in found.values():
            self.assertEqual(item["count"], self.grid(JUNE_14, item["source"]), item)

    def test_a_tag_renamed_between_two_asks_is_named_anew(self):
        """The taxonomy's generation moves on a rename (the trigger on UPDATE OF tag): the second ask names the node by its
        new place, with the same count, and the grid it opens is the same."""
        for hour in (10, 11):
            self.photo("2019:06:14 %d:00:00" % hour, "Trips/Coast")
        self.assertEqual(["Trips/Coast"], [item["tag"] for item in self.cloud()["items"]])
        before = derived.tree_before(self.vl.conn)
        # A rename moves the branch to a free place: no node joins another ({}, since #3937 made move_branch
        # answer which nodes joined which).
        self.assertEqual({}, taxonomy.move_branch(self.vl.conn, "Trips/Coast", "Trips/Shore"))
        # what the rename does to each photo it carries (tags.rename rewrites the file; the row follows)
        self.vl.conn.execute("UPDATE photos SET tags = ?", (json.dumps(["Trips/Shore"]),))
        derived.follow_tree(self.vl.conn, before)
        self.vl.conn.commit()
        found = self.cloud()["items"]
        self.assertEqual([("Trips/Shore", 2)], [(item["tag"], item["count"]) for item in found])
        self.assertEqual(2, self.grid(JUNE_14, found[0]["source"]))


class TheCloudsRoute(unittest.TestCase):
    def setUp(self):
        self.app, self.home = web_client.app_for(self, "tagpup")
        self.client = self.app.test_client()
        self.harbour = view_library.ViewLibrary(self, "library", home=self.home)
        self.meadow = view_library.ViewLibrary(self, "meadow", home=self.home)
        for vl, tag in ((self.harbour, "Trips/Coast"), (self.meadow, "Places/Home")):
            vl.tree(tag)
            for hour in (10, 11):
                vl.photo("2019", "IMG_%d.jpg" % hour, "2019:06:14 %d:00:00" % hour, tags=[tag])

    def ask(self, library, **query):
        reply = self.client.get("/%s/api/today/cloud" % library, query_string=query)
        return reply.status_code, reply.get_json()

    def test_each_library_answers_its_own_cloud(self):
        for library, tag in (("library", "Trips/Coast"), ("meadow", "Places/Home")):
            status, reply = self.ask(library, window=JUNE_14, raw="1", limit="15")
            self.assertEqual(200, status, reply)
            self.assertEqual(([tag], 2, True), ([item["tag"] for item in reply["items"]], reply["total"], reply["raw"]))

    def test_today_narrowed_by_the_route_to_an_item_of_its_own_library(self):
        among = '{"kind": "keyword_only", "value": "Trips/Coast"}'
        reply = self.client.get("/library/api/today", query_string={"md": "06-14", "year": "2026", "among": among})
        self.assertEqual((200, [2019]), (reply.status_code, [card["year"] for card in reply.get_json()["years"]]))
        reply = self.client.get("/meadow/api/today", query_string={"md": "06-14", "year": "2026", "among": among})
        self.assertEqual((200, []), (reply.status_code, reply.get_json()["years"]), "the meadow has no Coast")
        reply = self.client.get("/library/api/today", query_string={"md": "06-14", "year": "2026", "among": "{}"})
        self.assertEqual(400, reply.status_code)
        self.assertTrue(reply.get_json()["error"], "a sentence says why")

    def test_a_window_or_a_limit_that_is_none_is_refused_with_a_sentence(self):
        for query in ({}, {"window": "06-14"}, {"window": "13-01..13-01,1990..2025"}, {"window": JUNE_14, "limit": "40"}):
            status, reply = self.ask("library", **query)
            self.assertEqual(400, status, query)
            self.assertTrue(reply["error"], "a sentence says why")


if __name__ == "__main__":
    unittest.main()
