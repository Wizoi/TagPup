"""A fetch names who holds what it skipped (Integration, I49; plan gather-redesign, W3a; DECISIONS 2026-12-18, a fetch
skips what reached the library or an open gathering holds). Two open gatherings: a backfill that brought a Google
account's picks and a OneDrive Camera Roll's photos, and an event's gathering whose picks and dates overlap. The
event's Google source says who holds the picks it skipped (the open backfill, and how many), never a bare count; its
OneDrive count offers only the photos that would come in and says who holds the rest; a page listed again after a stop
counts its skipped items once. The backfill finished, the event's sources say the holder ended, and the owner's own
press (a new Picker session, Look again) brings in only what the backfill held, every earlier decision as it was. The
replies the page draws are held to its scenario's fixture (tests/frontend/fixtures/gather_held_replies.json).

Google and Microsoft faked at tagpup.services.https_json (tests/test_a_gathering_fetched_reviewed_and_imported, AOneDrive).
A library in a home of its own, Flask's test client. Fictional names; example.org only.
"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_fixtures  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import AOneDrive, jpeg  # noqa: E402

from tagpup.services import gather_fetch  # noqa: E402
from tagpup.store import gather  # noqa: E402

REPLIES = page_fixtures.path_of("gather_held_replies.json")
AT = "2026-12-19T09:30:00Z"


class TwoOpenGatheringsHoldingOneAccountsItems(AOneDrive):

    def setUp(self):
        super().setUp()
        self.google = self.connect("google", "g-1", "wren@example.org")
        self.backfill = self.post("create", folder=None, window_start="2026-11-20T00:00:00Z",
                                  window_end="2026-11-30T00:00:00Z", zone="Europe/London", sources=[])["gathering"]["id"]
        self.picks(4)
        for n in range(3):
            self.services.file_in(self.services.CAMERA, "ROLL_%d.jpg" % n,
                                  jpeg(self.sent, "r%d.jpg" % n, (40 + 60 * n, 160, 90)), "2026-11-22T0%d:00:00Z" % (n + 1))
        self.post("sources/add", id=self.backfill, source="google_picker", account=self.google, session="sess-1")
        self.fetch_source("google_picker", self.google, gathering=self.backfill)
        self.wait()
        self.add_onedrive(self.account, "", gathering=self.backfill)
        self.wait()
        self.services.add("picker", "pick-new", "IMG_0100.jpg", jpeg(self.sent, "pn.jpg", (220, 40, 200)),
                          "2026-11-22T15:00:00.000Z")
        self.services.file_in(self.services.CAMERA, "ROLL_NEW.jpg", jpeg(self.sent, "rn.jpg", (10, 90, 230)),
                              "2026-11-22T16:00:00Z")

    def source(self, kind):
        return next(s for s in self.added() if s["source"] == kind)

    def count(self):
        return self.get("sources/count", id=self.gathering, source="onedrive", account=self.account, folder="")

    def statuses(self, gathering):
        return gather.read(gather.file_in(self.home.data), lambda conn: conn.execute(
            "SELECT id, remote_id, status FROM candidates WHERE gathering_id = ? ORDER BY id", (gathering,)).fetchall())

    def held_by_backfill(self, count, still_open=True):
        return {"library": 0, "here": 0,
                "gatherings": [{"id": self.backfill, "folder_name": None, "open": still_open, "count": count}]}

    def test_the_event_names_the_backfill_offers_only_the_unheld_and_brings_them_once_it_ends(self):
        replies = {}
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-2")
        self.fetch_source("google_picker", self.google)
        self.wait()
        picked = self.source("google_picker")
        self.assertEqual(("done", 1, 4, self.held_by_backfill(4)),
                         (picked["state"], picked["fetched"], picked["seen"], picked["held"]),
                         "the four picks the backfill holds named with it, the new one brought in")
        replies["google_held_open"] = picked

        self.post("sources/add", id=self.gathering, source="onedrive", account=self.account, folder="", folder_name="")
        counted = self.count()
        self.assertEqual((1, self.held_by_backfill(3)), (counted["count"], counted["held"]),
                         "Bring in offers the one photo that would come in; the three the backfill holds said")
        replies["count_held_open"] = counted
        self.fetch_source("onedrive", self.account)
        self.wait()
        drive = self.source("onedrive")
        self.assertEqual((1, self.held_by_backfill(3)), (drive["fetched"], drive["held"]), "what the count said came")

        backfill = self.statuses(self.backfill)
        self.post("decide", id=self.backfill, candidates=[backfill[0][0]], status="rejected")
        backfill = self.statuses(self.backfill)
        before = self.statuses(self.gathering)
        self.post("finish", id=self.backfill)
        self.assertEqual(self.held_by_backfill(4, still_open=False), self.source("google_picker")["held"],
                         "the holder ended since: said, its items let go")
        replies["google_held_ended"] = self.source("google_picker")
        self.assertEqual((3, {"library": 0, "here": 1, "gatherings": []}),
                         (self.count()["count"], self.count()["held"]), "what the backfill held is offered now")

        # Pick more in Google Photos: a new session added (gatherings.picker_session's add), as its press makes one
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-3")
        self.fetch_source("google_picker", self.google)
        self.wait()
        self.post("fetch", id=self.gathering, source="onedrive", account=self.account, folder="", again=True)
        self.wait()
        self.assertEqual([(4, {"library": 0, "here": 1, "gatherings": []}), (3, {"library": 0, "here": 1, "gatherings": []})],
                         [(self.source(kind)["fetched"], self.source(kind)["held"]) for kind in ("google_picker", "onedrive")],
                         "only what the backfill held came in; what this gathering holds said as its own")
        after = self.statuses(self.gathering)
        self.assertEqual(before, after[:len(before)], "the event's earlier candidates as they were")
        self.assertEqual(sorted(["pick-0", "pick-1", "pick-2", "pick-3"] + [r for _i, r, _s in backfill if r.startswith("A")]),
                         sorted(r for _i, r, _s in after[len(before):]), "each item the backfill held, once")
        self.assertEqual(backfill, self.statuses(self.backfill), "the backfill's decisions kept: its turned-down one too")
        self.hold_replies(replies)

    def test_a_page_listed_again_after_a_stop_counts_what_it_skipped_once(self):
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.account, folder="", folder_name="")
        original, stopped = gather_fetch._Run._take, []

        def stopping_at_the_first(run, *args):
            if not stopped:
                stopped.append(1)
                raise gather_fetch._SourceStopped(gather_fetch.STOPPED_HERE)
            return original(run, *args)
        with mock.patch.object(gather_fetch._Run, "_take", stopping_at_the_first):
            self.fetch_source("onedrive", self.account)
            self.wait()
            self.assertEqual(("stopped", 3), (self.source("onedrive")["state"], self.source("onedrive")["seen"]))
            self.fetch_source("onedrive", self.account)   # Fetch again: the page listed from its start
            self.wait()
        drive = self.source("onedrive")
        self.assertEqual(("done", 1, 3, self.held_by_backfill(3)),
                         (drive["state"], drive["fetched"], drive["seen"], drive["held"]),
                         "the three the backfill holds counted once, not once a listing")

    def hold_replies(self, replies):
        steady = {name: dict(reply, updated_at=AT) if "updated_at" in reply else reply for name, reply in replies.items()}
        page_fixtures.hold_to(self, REPLIES, json.dumps(steady, indent=1, sort_keys=True) + "\n",
                              "tests.test_a_fetch_names_who_holds_what_it_skipped", "the Select step's cards")


if __name__ == "__main__":
    unittest.main()
