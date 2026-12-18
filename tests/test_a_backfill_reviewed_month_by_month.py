"""A Takeout backfill reviewed month by month (Views, V57; docs/plans/event-gathering.md, T2), through the real routes.

The owner adds a Takeout of years as a backfill (a gathering of no folder): thousands of candidates. The review asks
how many each month holds (GET /api/gather/months: one read, the months alone, never the candidates), each month as the
gathering's zone reads it, with its bounds as UTC instants, the undated apart; then a month's candidates a page at a
time (/api/gather/candidates' `taken_from` and `taken_before`), a shot late on the last evening of a month in the zone
counted and read in that month though its UTC instant is the next month's. A month approved on the desktop while the
phone turns one of them down ends as the last decision said, and the months say so; a gathering finished while its
months are open keeps them to read, its decisions refused. The months reply the page answers from is held to its
fixture (tests/frontend/fixtures/gather_month_replies.json).

Candidates are seeded through the gather file's own writers (tagpup.store.gather), as F4's scenario does: the months
and the queue read only the rows. A library in a home of its own, Flask's test client. Fictional names only.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import LOCAL, SIGNED, AGathering  # noqa: E402

from tagpup.store import gather  # noqa: E402

REPLIES = page_fixtures.path_of("gather_month_replies.json")
ZONE = "America/Chicago"
AT = "2026-12-18T09:30:00Z"


class ABackfill(AGathering):
    def setUp(self):
        super().setUp()
        self.gather_path = gather.file_in(self.home.data)
        self.seeded = 0

    def backfill(self):
        """A backfill of a Takeout's years, in Chicago: its id and its sender's."""
        made = self.post("create", folder=None, window_start="2017-01-01T06:00:00Z", window_end="2020-01-01T06:00:00Z",
                         zone=ZONE, sources=["takeout"])["gathering"]
        self.assertIsNone(made["folder"])
        sender = gather.write(self.gather_path, lambda conn: gather.add_contributor(conn, made["id"], "Wren Ashby",
                                                                                     "takeout", AT))
        return made["id"], sender

    def taken_in(self, gathering_id, sender, taken):
        """A candidate taken at each of `taken` (UTC instants; None undated), in one write: their ids."""
        def add(conn):
            ids = []
            for at in taken:
                self.seeded += 1
                ids.append(gather.add_candidate(conn, gathering_id, sender, "takeout", "%064x" % self.seeded,
                                                "%064x" % self.seeded, 1000, "photo", AT, taken_at=at))
            return ids
        return gather.write(self.gather_path, add)

    def months(self, gathering_id):
        reply = self.client.get("/harbour/api/gather/months", base_url=LOCAL, query_string={"id": gathering_id})
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply

    def month_of(self, reply, month):
        return next(each for each in reply.get_json()["months"] if each["month"] == month)

    def page(self, gathering_id, shown, **query):
        return self.get("candidates", id=gathering_id, taken_from=shown["from"], taken_before=shown["before"], **query)


class AYearsLongTakeout(ABackfill):
    def test_thousands_are_counted_by_month_and_read_a_month_a_page_at_a_time(self):
        gathering, sender = self.backfill()
        taken = ["%04d-%02d-%02dT18:%02d:00Z" % (2017 + (n // 200) // 12, (n // 200) % 12 + 1, 1 + n % 28, n % 60)
                 for n in range(26 * 200)]   # 200 a month, January 2017 to February 2019, mid-day in Chicago
        self.taken_in(gathering, sender, taken)
        late, = self.taken_in(gathering, sender, ["2018-08-01T03:00:00Z"])   # 10 PM on July 31 in Chicago
        undated = self.taken_in(gathering, sender, [None, None, None])

        reply = self.months(gathering)
        months = reply.get_json()["months"]
        self.assertEqual(26, len(months), "one entry a month that holds a candidate")
        self.assertEqual("2017-01", months[0]["month"], "oldest first")
        self.assertLess(len(reply.get_data()), 12000, "the months alone, never the candidates")
        self.assertNotIn("candidates", reply.get_json())
        july = self.month_of(reply, "2018-07")
        self.assertEqual(("2018-07-01T05:00:00Z", "2018-08-01T05:00:00Z"), (july["from"], july["before"]),
                         "a month's bounds as Chicago reads them, in UTC")
        self.assertEqual(201, july["total"], "the late shot is July's in the gathering's zone")
        self.assertEqual(200, self.month_of(reply, "2018-08")["total"])
        self.assertEqual({"total": 3, "counts": {"pending": 3, "approved": 0, "rejected": 0, "imported": 0,
                                                 "duplicate": 0}}, reply.get_json()["undated"])
        january = self.month_of(reply, "2017-01")
        self.assertEqual(("2017-01-01T06:00:00Z", "2017-02-01T06:00:00Z"), (january["from"], january["before"]),
                         "standard time in winter")

        first = self.page(gathering, july, limit=200)
        self.assertEqual((201, 200), (first["total"], len(first["candidates"])), "a page, not the month whole")
        rest = self.page(gathering, july, limit=200, offset=200)
        ids = [each["id"] for each in first["candidates"] + rest["candidates"]]
        self.assertEqual(201, len(set(ids)))
        self.assertIn(late, ids)
        self.assertTrue(all("2018-07-01T05:00:00Z" <= each["taken_at"] < "2018-08-01T05:00:00Z"
                            for each in first["candidates"] + rest["candidates"]))
        self.assertNotIn(late, [each["id"] for each in self.page(gathering, self.month_of(reply, "2018-08"),
                                                                 limit=1000)["candidates"]])
        alone = self.get("candidates", id=gathering, undated=1)
        self.assertEqual(sorted(undated), sorted(each["id"] for each in alone["candidates"]))
        refused = self.client.get("/harbour/api/gather/candidates", base_url=LOCAL,
                                  query_string={"id": gathering, "taken_from": "July 2018"})
        self.assertEqual(400, refused.status_code)

    def test_a_month_approved_on_the_desktop_and_one_turned_down_on_the_phone_at_once(self):
        gathering, sender = self.backfill()
        march = self.taken_in(gathering, sender, ["2018-03-%02dT18:00:00Z" % day for day in range(1, 11)])
        self.taken_in(gathering, sender, ["2018-04-02T18:00:00Z"])
        shown = self.month_of(self.months(gathering), "2018-03")
        pending = [each["id"] for each in self.page(gathering, shown, status="pending", limit=1000)["candidates"]]
        self.assertEqual(sorted(march), sorted(pending))
        self.post("decide", id=gathering, candidates=[march[0]], status="rejected")   # the phone, first
        moved = self.post("decide", id=gathering, candidates=pending, status="approved")   # the desktop's month
        self.assertEqual(10, moved["changed"], "the desktop's later decision is the last said")
        self.post("decide", id=gathering, candidates=[march[1]], status="rejected")   # the phone again, after
        counts = self.month_of(self.months(gathering), "2018-03")["counts"]
        self.assertEqual((9, 1, 0), (counts["approved"], counts["rejected"], counts["pending"]))
        self.assertEqual(1, self.month_of(self.months(gathering), "2018-04")["counts"]["pending"],
                         "the next month untouched")

    def test_a_gathering_finished_while_its_months_are_open(self):
        gathering, sender = self.backfill()
        ids = self.taken_in(gathering, sender, ["2019-05-04T18:00:00Z", "2019-05-05T18:00:00Z", "2019-06-01T18:00:00Z"])
        self.post("decide", id=gathering, candidates=ids[:1], status="rejected")
        self.post("finish", id=gathering)
        may = self.month_of(self.months(gathering), "2019-05")
        self.assertEqual({"pending": 1, "rejected": 1}, {k: v for k, v in may["counts"].items() if v})
        self.assertEqual(2, self.page(gathering, may)["total"], "its month still read")
        refused = self.client.post("/harbour/api/gather/decide", base_url=LOCAL, headers=SIGNED,
                                   json={"id": gathering, "candidates": ids, "status": "approved"})
        self.assertEqual(400, refused.status_code, "nothing decided in a finished gathering")

    def test_a_gathering_not_there(self):
        reply = self.client.get("/harbour/api/gather/months", base_url=LOCAL, query_string={"id": 999})
        self.assertEqual(404, reply.status_code)

    def test_the_months_reply_the_page_answers_from(self):
        gathering, sender = self.backfill()
        self.taken_in(gathering, sender, ["2018-12-24T18:00:00Z", "2019-01-01T05:30:00Z", "2019-01-02T18:00:00Z",
                                      "2019-03-09T18:00:00Z", None])
        reply = self.months(gathering).get_json()
        reply["gathering"] = 1
        text = json.dumps({"months": reply}, indent=1, sort_keys=True) + "\n"
        page_fixtures.hold_to(self, REPLIES, text, "tests.test_a_backfill_reviewed_month_by_month",
                              "the Gather view's months")


if __name__ == "__main__":
    unittest.main()
