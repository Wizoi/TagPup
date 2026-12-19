"""The owner runs a done source again (Integration, I48; plan gather-redesign, S4; DECISIONS 2026-12-18, "GATHER: A DONE
SOURCE RUNS AGAIN ON THE OWNER'S PRESS"): after deciding some candidates (kept, turned down, one saved, a duplicate, one
undecided) and widening the dates, the owner's own press on the done OneDrive source (`again`) lists it again over the
new dates and brings only the photos that are not candidates already, every earlier row, decision, date and status as
it was; a press that is not the owner's (the page's asking, a shown-state read) never runs a done source again;
narrowed and run again nothing is deleted; two presses while the run goes are one run; a run cut off part way goes on at
the next plain press; an ended gathering pressed again is refused; Google's again is Pick in Google Photos, a new
session that brings only the new picks.

Google and Microsoft are faked at tagpup.services.https_json as in tests/test_a_gathering_fetched_reviewed_and_imported
(AGathering); a run held part way by its _take on the job's own thread (AHeldRun). A library in a home of its own,
Flask's test client. Fictional names; example.org only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import waiting  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import jpeg  # noqa: E402
from test_each_gathering_source_fetched_on_its_own_press import AHeldRun  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_fetch, gatherings, job_runs  # noqa: E402
from tagpup.store import gather  # noqa: E402


class ADoneSource(AHeldRun):
    """A OneDrive folder fetched to its end on the 22nd of November, in London."""

    def setUp(self):
        super().setUp()
        self.shade = 0

    def file(self, remote_id, taken, data=None):
        self.shade += 1
        self.services.add("folder", remote_id, "IMG_%s.jpg" % remote_id,
                          data or jpeg(self.sent, remote_id + ".jpg", (30 * self.shade % 250, 200 - 20 * self.shade, 90)),
                          taken)

    def rows(self):
        """Every candidate's row as stored, by id."""
        return gather.read(gather.file_in(self.home.data), lambda conn: conn.execute(
            "SELECT * FROM candidates ORDER BY id").fetchall())

    def ids(self):
        return dict(gather.read(gather.file_in(self.home.data), lambda conn: conn.execute(
            "SELECT remote_id || '/' || source, id FROM candidates").fetchall()))

    def again(self, expect=200):
        return self.post("fetch", expect, id=self.gathering, source="onedrive", account=self.onedrive,
                         folder="folder-1", again=True)

    def onedrive_shown(self):
        return next(s for s in self.added() if s["source"] == "onedrive")

    def runs(self):
        return len(job_runs.runs_of(self.vl.library, fetch_job.JOB, self.vl.library.name))

    def redate(self, start, end):
        self.post("dates", id=self.gathering, window_start=start, window_end=end, zone="Europe/London")

    def downloaded(self, remote_id):
        return self.services.downloads.count("https://files.example.org/folder/" + remote_id)


def statuses_now(case):
    return {c["id"]: c["status"] for c in case.queue()}


class WidenedThenRunAgain(ADoneSource):

    def test_only_the_new_photos_come_in_and_every_decision_date_and_status_stays(self):
        same = jpeg(self.sent, "same.jpg", (120, 60, 30))
        self.services.add("picker", "pick-a", "IMG_0001.jpg", same, "2026-11-22T10:00:00.000Z")
        self.file("od-a", "2026-11-22T10:00:00Z", same)
        for n in (1, 2, 3):
            self.file("od-%d" % n, "2026-11-22T1%d:00:00Z" % n)
        self.file("od-late", "2026-11-25T12:00:00Z")   # beyond the dates and their margin: not listed yet
        self.add_picker(self.google)
        self.wait()
        self.add_onedrive(self.onedrive, "folder-1")
        self.wait()
        ids = self.ids()
        self.post("decide", id=self.gathering, candidates=[ids["od-1/onedrive"]], status="approved")
        with mock.patch.object(runtimes, "index_folder", return_value=lambda folder, report: Result()):
            self.assertEqual(1, self.post("import", id=self.gathering)["changed"])
        self.post("decide", id=self.gathering, candidates=[ids["od-2/onedrive"]], status="rejected")
        self.post("decide", id=self.gathering, candidates=[ids["od-3/onedrive"]], status="approved")
        statuses = statuses_now(self)
        self.assertEqual(["approved", "duplicate", "imported", "pending", "rejected"], sorted(statuses.values()))
        before, recorded = self.rows(), self.runs()
        self.assertEqual(0, self.downloaded("od-late"))

        self.redate("2026-11-22T00:00:00Z", "2026-11-26T00:00:00Z")
        for _ in range(2):   # the page's asking and a read of the gathering: never the owner's press
            self.assertEqual({"success": True, "fetching": False}, self.fetch_source("onedrive", self.onedrive,
                                                                                     "folder-1"))
            self.assertEqual("done", self.onedrive_shown()["state"])
        self.wait()
        self.assertEqual((before, recorded, 0), (self.rows(), self.runs(), self.downloaded("od-late")),
                         "a done source is run again only by the owner's own press")

        self.assertEqual({"success": True, "fetching": True}, self.again())
        self.wait()
        after = self.rows()
        self.assertEqual(before, after[:len(before)], "every earlier candidate's row as it was: none re-dated, reset")
        new = [row[0] for row in after[len(before):]]
        self.assertEqual(["od-late/onedrive"], [key for key, at in self.ids().items() if at in new],
                         "only the new photo taken in")
        self.assertEqual("pending", statuses_now(self)[new[0]])
        self.assertEqual(1, self.downloaded("od-late"))
        self.assertEqual([1, 1, 1, 1], [self.downloaded(r) for r in ("od-a", "od-1", "od-2", "od-3")],
                         "the ones brought before skipped unread, by their remote id")
        shown = self.onedrive_shown()
        self.assertEqual(("done", None, 1, 4), (shown["state"], shown["said"], shown["fetched"], shown["seen"]))
        self.assertEqual(recorded + 1, self.runs())

        self.redate("2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z")   # narrowed, then run again
        self.assertEqual({"success": True, "fetching": True}, self.again())
        self.wait()
        self.assertEqual(after, self.rows(), "nothing deleted, those outside the dates untouched")
        self.assertEqual(5, len(self.queue(out_of_window=1)))


class TwoPressesWhileTheRunGoes(ADoneSource):

    def test_they_are_one_run_and_an_ended_gathering_pressed_again_is_refused(self):
        self.file("od-1", "2026-11-22T11:00:00Z")
        self.add_onedrive(self.onedrive, "folder-1")
        self.wait()
        self.file("od-2", "2026-11-22T12:00:00Z")   # put in the folder since
        recorded = self.runs()
        self.hold("onedrive")
        self.assertTrue(self.again()["fetching"])
        self.assertTrue(self.inside.wait(30))
        self.assertTrue(self.again()["fetching"], "running: queued behind it, not started over")
        self.assertEqual("fetching", self.onedrive_shown()["state"])
        self.go_on.set()
        self.wait()
        self.assertEqual((recorded + 1, 1, 2), (self.runs(), self.downloaded("od-2"), len(self.queue())),
                         "one run: the second press found the source done when its turn came")
        self.assertEqual("done", self.onedrive_shown()["state"])

        self.post("finish", id=self.gathering)
        self.assertEqual(gatherings.FINISHED, self.again(400)["error"])


class ARunAgainCutOffPartWay(ADoneSource):

    def test_the_item_under_way_is_kept_and_the_next_plain_press_goes_on(self):
        self.file("od-1", "2026-11-22T11:00:00Z")
        self.add_onedrive(self.onedrive, "folder-1")
        self.wait()
        before = self.rows()
        self.file("od-2", "2026-11-22T12:00:00Z")
        self.file("od-3", "2026-11-22T13:00:00Z")
        self.addCleanup(fetch_job.FETCHER.start)
        self.hold("onedrive")
        self.again()
        self.assertTrue(self.inside.wait(30))
        drain = threading.Thread(target=fetch_job.FETCHER.stop, args=(30,))   # an update's drain
        drain.start()
        waiting.wait_until(fetch_job.FETCHER.busy, what="the drain under way")
        self.go_on.set()
        drain.join(30)
        self.assertEqual(("stopped", gather_fetch.STOPPED_HERE), (self.onedrive_shown()["state"],
                                                                 self.onedrive_shown()["said"]))
        self.assertEqual(2, len(self.rows()), "the item under way taken in whole; the next not begun")

        fetch_job.FETCHER.start()   # the new version's server
        self.assertTrue(self.fetch_source("onedrive", self.onedrive, "folder-1")["fetching"])
        self.wait()
        self.assertEqual(before, self.rows()[:1])
        self.assertEqual((3, [1, 1, 1]), (len(self.rows()), [self.downloaded(r) for r in ("od-1", "od-2", "od-3")]))
        self.assertEqual("done", self.onedrive_shown()["state"])


class GoogleAgainIsANewSession(ADoneSource):

    def test_pick_again_brings_only_the_new_picks_and_a_fetch_pressed_again_starts_nothing(self):
        self.picks(1)
        self.add_picker(self.google)
        self.wait()
        first = self.queue()[0]["id"]
        self.post("decide", id=self.gathering, candidates=[first], status="rejected")
        before, listed = self.rows(), list(self.services.sessions)
        self.assertEqual({"success": True, "fetching": False}, self.post(
            "fetch", id=self.gathering, source="google_picker", account=self.google, folder="", again=True))
        self.wait()
        self.assertEqual((before, listed), (self.rows(), self.services.sessions),
                         "its session was deleted at Google once done: never listed again")

        made = self.post("google/session", gathering=self.gathering, account=self.google)   # Pick in Google Photos
        self.assertEqual(("waiting", 0), (made["source"]["state"], made["source"]["fetched"]))
        self.services.add("picker", "pick-9", "IMG_0009.jpg", jpeg(self.sent, "p9.jpg", (10, 220, 140)),
                          "2026-11-22T15:00:00.000Z")
        self.services.unpicked.clear()
        self.fetch_source("google_picker", self.google)   # the page's asking for the new picks
        self.wait()
        self.assertEqual(before, self.rows()[:1], "the one turned down before is as it was")
        self.assertEqual(["pending", "rejected"], sorted(c["status"] for c in self.queue()))
        self.assertEqual("done", self.added()[0]["state"])


if __name__ == "__main__":
    unittest.main()
