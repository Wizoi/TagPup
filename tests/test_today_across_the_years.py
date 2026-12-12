"""On This Day's window across the years (docs/plans/on-this-day.md, cut 1): the photos of a day, a week or a month of the
year in every year asked, as the grid reads them (tagpup.services.library_view.ids over the store's `day` source).

The owner opens Today on a date and sees that date's photos year by year; a click on a card or the cloud opens the same
window in the Library's grid. So the window is a view source like a month, and these scenarios ask what the grid answers:
Feb 28 of a year with no Feb 29 still shows a leap year's 29th, the week of Dec 30 runs into the next year's January, a
pile of scans dated to the 1st of a month leaves the day and the week but stays in the month (the owner, 2026-12-07), and
the count the page is told is the list it gets. Rows as the indexer stores them (tests/photo_rows.py, through
tests/view_library.py), in a home of their own. Fictional names only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import view_library  # noqa: E402

from tagpup.core.result import Refused  # noqa: E402
from tagpup.services import library_view, today  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import faces as face_store  # noqa: E402
from tagpup.store import library_view as store  # noqa: E402


class AWindowAcrossTheYears(unittest.TestCase):
    def setUp(self):
        self.vl = view_library.ViewLibrary(self)
        self.vl.tree("Trips/Coast")
        self.taken = {}

    def photo(self, taken, name=None, tags=()):
        name = name or "IMG_%04d.jpg" % (len(self.taken) + 1)
        photo_id = self.vl.photo(taken[:4] if taken else "undated", name, taken=taken, tags=tags)
        self.taken[photo_id] = taken
        return photo_id

    def grid(self, window, kind="day"):
        """The window's ids as the grid gets them, in its order, after checking the total it is told is the list and the
        store's count (what a count beside it says)."""
        found = library_view.ids(self.vl.library, kind, window, order="taken")
        self.assertEqual(found["total"], len(found["ids"]), "the total the page is told is the list it gets")
        conn = db.connect(db.readonly_uri(self.vl.path), uri=True)
        try:
            source = library_view.source_of(self.vl.library, kind, window)
            self.assertEqual(found["total"], store.count(conn, source), "the count is the grid")
        finally:
            conn.close()
        return [self.taken[photo_id] for photo_id in found["ids"]]

    def test_feb_28_of_a_year_with_no_29th_shows_a_leap_years_29th(self):
        for taken in ("2019:02:28 09:00:00", "2020:02:27 23:59:59", "2020:02:28 10:00:00", "2020:02:29 11:00:00",
                      "2020:03:01 00:00:00", "2021:02:28 12:00:00", "2021:03:01 08:00:00"):
            self.photo(taken)
        # Feb 28 of 2023 (no 29th): its window spans "02-29", as cut 2's window_of asks
        self.assertEqual(["2019:02:28 09:00:00", "2020:02:28 10:00:00", "2020:02:29 11:00:00", "2021:02:28 12:00:00"],
                         self.grid("02-28..02-29,2015..2022"))
        # Mar 1 of 2023: the 29th and the 1sts
        self.assertEqual(["2020:02:29 11:00:00", "2020:03:01 00:00:00", "2021:03:01 08:00:00"],
                         self.grid("02-29..03-01,2015..2022"))
        # Feb 29 itself is that day alone
        self.assertEqual(["2020:02:29 11:00:00"], self.grid("02-29..02-29,2015..2022"))

    def test_the_week_of_dec_30_runs_into_the_next_years_january(self):
        for taken in ("2018:12:30 10:00:00", "2019:01:02 10:00:00",   # 2018's week: before the first year asked
                      "2019:12:26 23:59:59", "2019:12:27 00:00:00", "2019:12:31 23:59:59", "2020:01:01 00:00:00",
                      "2020:01:02 23:30:00+02:00", "2020:01:03 00:00:00",
                      "2022:01:01 09:00:00",                          # 2021 holds no photo: its week's January does
                      "2024:12:28 10:00:00", "2025:01:02 10:00:00"):   # the last year's week ends in the next January
            self.photo(taken)
        self.assertEqual(["2019:12:27 00:00:00", "2019:12:31 23:59:59", "2020:01:01 00:00:00", "2020:01:02 23:30:00+02:00",
                          "2022:01:01 09:00:00", "2024:12:28 10:00:00", "2025:01:02 10:00:00"],
                         self.grid("12-27..01-02,2019..2024"), "midnight ends a day as the stored text reads; no zone is shifted")

    def test_a_pile_of_scans_dated_to_a_1st_leaves_the_day_and_the_week_and_stays_in_the_month(self):
        pile = [self.photo("1987:06:01 00:00:00") for _ in range(store.BATCH_DATED)]
        four = [self.photo("1988:06:01 00:00:00") for _ in range(store.BATCH_DATED - 1)]
        alone = self.photo("1989:06:01 12:00:00")
        not_a_first = [self.photo("1987:06:14 00:00:00") for _ in range(store.BATCH_DATED)]
        last_day = self.photo("1990:06:30 18:00:00")
        firsts = ["1988:06:01 00:00:00"] * len(four) + ["1989:06:01 12:00:00"]
        self.assertEqual(firsts, self.grid("06-01..06-01,1980..1990"), "the day leaves the pile out, keeps four alike and one")
        self.assertEqual(firsts, self.grid("05-29..06-04,1980..1990"), "and so does the week")
        self.assertEqual(sorted(pile + four + [alone] + not_a_first + [last_day]),
                         sorted(library_view.ids(self.vl.library, "day", "06-01..06-30,1980..1990")["ids"]),
                         "the month holds the pile: it is that month")
        self.assertEqual(["1987:06:14 00:00:00"] * len(not_a_first), self.grid("06-14..06-14,1980..1990"),
                         "a pile on another day is a day's photos")
        self.assertEqual(["1987:06:01 00:00:00"] * len(pile) + ["1987:06:14 00:00:00"] * len(not_a_first) + firsts,
                         self.grid('[{"kind": "day", "value": "06-01..06-01,1980..1990"}, {"kind": "month", "value": "1987-06"}]',
                                   kind="any_of"), "a union with the pile's month holds it through the month")

    def test_only_a_pile_dated_before_2003_is_batch_dated(self):
        old = [self.photo("2002:06:01 00:00:00") for _ in range(store.BATCH_DATED)]
        new = [self.photo("2010:06:01 00:00:00") for _ in range(store.BATCH_DATED)]
        self.assertEqual(["2010:06:01 00:00:00"] * len(new), self.grid("06-01..06-01,2000..2015"),
                         "a pile of 2002 leaves the day; one of 2010 is a day's photos")
        self.assertEqual(["2010:06:01 00:00:00"] * len(new), self.grid("05-29..06-04,2000..2015"), "and the week")
        self.assertEqual(len(old) + len(new), len(library_view.ids(self.vl.library, "day", "06-01..06-30,2000..2015")["ids"]),
                         "the month holds both")

    def test_a_search_and_a_union_holding_a_window(self):
        coast = self.photo("2016:07:04 10:00:00", tags=["Trips/Coast"])
        self.photo("2017:07:04 10:00:00")
        self.photo("2017:07:05 10:00:00", tags=["Trips/Coast"])
        undated = self.photo(None)
        window = {"kind": "day", "value": "07-04..07-04,2010..2020"}
        within = library_view.ids(self.vl.library, "search", {"all_of": [window, {"kind": "keyword", "value": "Trips/Coast"}]})
        self.assertEqual(([coast], 1), (within["ids"], within["total"]), "the window and a tag: the cloud's click")
        self.assertEqual(within["source"]["value"]["all_of"][0], dict(window, recursive=False), "the reply names the window")
        outside = library_view.ids(self.vl.library, "search", {"none_of": [window]})
        self.assertEqual(2, outside["total"])
        self.assertIn(undated, outside["ids"], "an undated photo is in no window, so outside every one")
        union = self.grid('[{"kind": "day", "value": "07-04..07-04,2010..2020"}, {"kind": "day", "value": "07-05..07-05,2017..2017"}]',
                          kind="any_of")
        self.assertEqual(["2016:07:04 10:00:00", "2017:07:04 10:00:00", "2017:07:05 10:00:00"], union)

    def test_a_window_with_nothing_in_it_is_empty_not_an_error(self):
        self.assertEqual([], self.grid("06-14..06-14,1900..2025"), "a library with no photo")
        self.photo(None)
        self.assertEqual([], self.grid("06-14..06-14,1900..2025"), "a library with no dated photo")
        self.photo("2020:06:14 10:00:00")
        self.assertEqual([], self.grid("06-14..06-14,1990..2010"), "years that hold no photo")
        self.assertEqual([], self.grid("12-27..01-02,1990..2010"), "a wrapping week over years that hold no photo")
        self.assertEqual([], self.grid('{"all_of": [{"kind": "day", "value": "06-14..06-14,1990..2010"}], "words": "harbour"}',
                                       kind="search"), "a search within an empty window")
        self.assertEqual(["2020:06:14 10:00:00"],
                         self.grid('[{"kind": "day", "value": "06-14..06-14,1990..2010"}, {"kind": "year", "value": 2020}]',
                                   kind="any_of"), "a union's empty window adds nothing")

    def test_a_window_spelt_wrong_is_refused_and_the_reply_spells_it_as_asked(self):
        for text in ("06-14", "6-14..6-14,2000..2020", "13-01..13-01,2000..2020", "02-30..02-30,2000..2020",
                     "06-31..06-31,2000..2020", "06-14..06-14,2020..2000", "06-14..06-14,2000..20200"):
            with self.subTest(text=text), self.assertRaises(Refused):
                library_view.ids(self.vl.library, "day", text)
        self.assertEqual({"kind": "day", "value": "12-27..01-02,1990..2025", "recursive": False},
                         library_view.ids(self.vl.library, "day", " 12-27..01-02,1990..2025 ")["source"])


class TheDayRead(unittest.TestCase):
    """Today on a device's date (cut 2, tagpup.services.today.story): the window the date asks for, one card a past year
    with its bursts folded and its best photos first, the hero, and the fallback a sparse library reaches, with why."""

    def setUp(self):
        self.vl = view_library.ViewLibrary(self)
        self.count = 0

    def photo(self, taken, faces=(), rating=None, title=None, name=None):
        self.count += 1
        name = name or "IMG_%04d.jpg" % self.count
        fields = {} if rating is None else {"XMP:Rating": rating}
        photo_id = self.vl.photo(taken[:4], name, taken=taken, real=bool(faces), size=(800, 600), caption=title,
                                 fields=fields)
        for box in faces:
            face_store.insert(self.vl.conn, self.vl.path_of(photo_id), list(box), b"\x00" * 8, model="adaface")
        self.vl.conn.commit()
        return photo_id

    def story(self, md, year=2026, scope="day"):
        return today.story(self.vl.library, md, str(year), scope)

    def test_the_window_a_date_asks_for(self):
        self.assertEqual(("02-28", "02-29", 1900, 2022), today.window_of("02-28", 2023, "day"))
        self.assertEqual(("02-29", "03-01", 1900, 2022), today.window_of("03-01", 2023, "day"))
        self.assertEqual(("02-29", "02-29", 1900, 2023), today.window_of("02-29", 2024, "day"))
        self.assertEqual(("12-27", "01-02", 1900, 2025), today.window_of("12-30", 2026, "week"))
        # the week of Jan 1 began the December before: its last past year is the one before that
        self.assertEqual(("12-29", "01-04", 1900, 2025), today.window_of("01-01", 2027, "week"))
        self.assertEqual(("02-01", "02-29", 1900, 2025), today.window_of("02-10", 2026, "month"))
        for md, year, scope in (("02-29", 2026, "day"), ("13-01", 2026, "day"), ("06-14", "26", "day"),
                                ("06-14", 2026, "year")):
            with self.assertRaises(Refused):
                today.window_of(md, year, scope)

    def test_a_burst_folds_to_one_and_the_most_faces_lead_the_card_and_the_stage(self):
        burst = [self.photo("2019:06:14 10:00:0%d" % second, faces=faces)
                 for second, faces in ((1, ()), (2, ((10, 10, 60, 60), (100, 100, 140, 140))), (3, ((0, 0, 30, 30),)))]
        rated = self.photo("2019:06:14 11:00:00", rating=5)
        plain = self.photo("2019:06:14 12:00:00")
        older = self.photo("2015:06:14 09:00:00", faces=((200, 100, 600, 500),))
        reply = self.story("06-14")
        self.assertIsNone(reply["fallback"])
        self.assertEqual([(2019, 7), (2015, 11)], [(card["year"], card["ago"]) for card in reply["years"]])
        newest = reply["years"][0]
        self.assertEqual([burst[1], rated, plain], [pick["id"] for pick in newest["picks"]])
        self.assertEqual(2, newest["more"], "the burst's other two are in the grid, not on the card")
        self.assertEqual({"kind": "day", "value": "06-14..06-14,2019..2019", "recursive": False}, newest["window"])
        self.assertEqual([0.5, 0.5], reply["years"][1]["picks"][0]["focus"], "the middle of the largest face")
        self.assertEqual(burst[1], reply["hero"], "most faces first, whatever the largest face")
        self.assertEqual(reply, self.story("06-14"), "the same date gives the same cards and hero")

    def test_a_clip_is_on_the_wall_and_never_the_hero(self):
        clip = self.vl.photo("2020", "swim.mp4", fields={"QuickTime:CreateDate": "2020:07:04 15:00:00"})
        self.assertIsNone(self.story("07-04")["hero"], "clips alone: no hero")
        photo = self.photo("2020:07:04 16:00:00")
        reply = self.story("07-04")
        self.assertEqual(photo, reply["hero"])
        self.assertEqual([(photo, "photo"), (clip, "video")],
                         [(pick["id"], pick["kind"]) for pick in reply["years"][0]["picks"]])

    def test_five_picks_a_card_its_most_common_title_and_the_week_of_dec_30(self):
        for minute, title in enumerate(("Pier", "Dunes", "Dunes", "Pier", "Pier", None, "Dunes")):
            self.photo("2018:12:30 10:%02d:00" % minute, title=title)
        self.photo("2019:01:02 09:00:00")
        reply = self.story("12-30", 2026, "week")
        card = reply["years"][0]
        self.assertEqual((2018, 5, 3, "Pier"), (card["year"], len(card["picks"]), card["more"], card["title"]),
                         "Jan 2 is the 2018 card's; Pier and Dunes are as common, Pier was taken first")
        self.assertEqual(8, len(card["picks"]) + card["more"])
        self.assertEqual("12-27..01-02,2018..2025", reply["window"]["value"])

    def test_a_sparse_library_falls_back_with_its_reason(self):
        self.assertEqual("none", self.story("06-14")["fallback"]["shown"], "no dated photo")
        self.photo("2019:06:16 10:00:00")
        self.photo("2019:08:20 10:00:00")
        reply = self.story("06-14")
        self.assertEqual(("week", "No photos from past years on June 14: showing the week of June 14."),
                         (reply["fallback"]["shown"], reply["fallback"]["reason"]))
        self.assertEqual("06-11..06-17,2019..2025", reply["window"]["value"])
        self.assertEqual("month", self.story("06-02")["fallback"]["shown"])
        self.assertIsNone(self.story("06-02", scope="month")["fallback"])
        nearest = self.story("10-01")
        self.assertEqual(("nearest", "08-20..08-20,2019..2025"), (nearest["fallback"]["shown"], nearest["window"]["value"]))
        self.assertEqual("No photos from past years on October 1: showing August 20, the nearest day that has some.",
                         nearest["fallback"]["reason"])

    def test_a_library_of_this_year_alone_shows_its_busiest_days_in_turn(self):
        for second in range(3):
            self.photo("2026:03:03 10:00:0%d" % second)
        self.photo("2026:04:04 10:00:00")
        shown = {self.story("06-%02d" % day)["window"]["value"] for day in (14, 15)}
        self.assertEqual({"03-03..03-03,2026..2026", "04-04..04-04,2026..2026"}, shown, "one a day, in turn")
        reply = self.story("06-14")
        self.assertEqual("busiest", reply["fallback"]["shown"])
        self.assertEqual(0, reply["years"][0]["ago"])

    def clip(self, taken, name):
        return self.vl.photo(taken[:4], name, fields={"QuickTime:CreateDate": taken})

    def test_a_widened_window_holding_a_clip_alone_widens_on_to_a_photo(self):
        # #3920: youth-orchestra's Jan 1 stopped on Dec 15's one clip, no hero, where Dec 14 held 84 photos
        self.clip("2019:03:25 15:00:00", "swim.mp4")
        photo = self.photo("2019:03:24 10:00:00")
        reply = self.story("05-01")
        self.assertEqual(("nearest", "03-24..03-24,2019..2025", photo),
                         (reply["fallback"]["shown"], reply["window"]["value"], reply["hero"]))
        self.assertEqual("No photos from past years on May 1: showing March 24, the nearest day that has some.",
                         reply["fallback"]["reason"])
        clip_alone = self.story("03-25")
        self.assertEqual((None, None), (clip_alone["fallback"], clip_alone["hero"]),
                         "the day asked, holding a clip alone, is shown as it is")

    def test_the_busiest_days_are_counted_in_photos(self):
        for second in range(3):
            self.clip("2026:03:03 15:00:0%d" % second, "swim%d.mp4" % second)
        photo = self.photo("2026:04:04 10:00:00")
        for day in (14, 15):
            reply = self.story("06-%02d" % day)
            self.assertEqual(("busiest", photo), (reply["fallback"]["shown"], reply["hero"]))

    def test_a_pile_of_scans_on_a_1st_leaves_the_day_and_stays_in_the_month(self):
        pile = [self.photo("2001:05:01 00:00:00") for _ in range(store.BATCH_DATED)]
        walk = self.photo("2001:05:20 10:00:00")
        self.assertEqual("month", self.story("05-01")["fallback"]["shown"])
        held = self.story("05-01", scope="month")["years"][0]
        self.assertEqual(len(pile) + 1, len(held["picks"]) + held["more"])
        self.assertIn(walk, [pick["id"] for pick in held["picks"]])


if __name__ == "__main__":
    unittest.main()
