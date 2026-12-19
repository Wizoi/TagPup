"""Each source of a gathering is fetched only when its own Fetch is pressed (Integration, I44; plan gather-redesign, S4):
Look in on one source while another runs begins no other and restarts none, and two presses while it waits are one
run; Pick from Google pressed again while the first picks arrive starts the source over with the new session, never
refused, the first run stopping at its next item and writing nothing over it (#5063), and the source says one state at
a time: fetching with nothing else said while the job holds it, Google's "not finished" only once no run does; a press
while an update drains the job is refused in a sentence, and after the update the source pressed and forgotten shows
its own state until it is pressed again; a source TagPup closed under says it stopped; the page's asking for Google's
picks pressing a source that is done queues nothing, records no run and reads it done at once, so the asking stops.

Google and Microsoft are faked at tagpup.services.https_json as in tests/test_a_gathering_fetched_reviewed_and_imported
(AGathering); a run is held part way by its _take, on the job's own thread. A library in a home of its own, Flask's test
client. Fictional names; example.org only.
"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import waiting  # noqa: E402
from test_a_gathering_fetched_reviewed_and_imported import AGathering, jpeg  # noqa: E402

from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.services import gather_fetch, gatherings, job_runs  # noqa: E402
from tagpup.store import gather, gather_review  # noqa: E402


class AHeldRun(AGathering):
    """A source's run held at its first item of `source` until `go_on` is set."""

    def setUp(self):
        super().setUp()
        self.google = self.connect("google", "g-1", "wren@example.org")
        self.onedrive = self.connect("microsoft", "m-1", "wren@example.org")
        self.inside, self.go_on = threading.Event(), threading.Event()
        self.addCleanup(self.go_on.set)

    def hold(self, source):
        original, held = gather_fetch._Run._take, []

        def take(run, *args):
            if run.source == source and not held:
                held.append(1)
                self.inside.set()
                self.go_on.wait(30)
            original(run, *args)
        self.enterContext(mock.patch.object(gather_fetch._Run, "_take", take))

    def shown(self):
        """{source: (state, said)} and whether the gathering is fetching, as the page reads them."""
        one = self.get("one", id=self.gathering)
        return {s["source"]: (s["state"], s["said"]) for s in one["gathering"]["added"]}, one["fetching"]

    def folder_files(self, count):
        for n in range(count):
            self.services.add("folder", "od-%d" % n, "IMG_01%02d.jpg" % n,
                              jpeg(self.sent, "o%d.jpg" % n, (200 - 40 * n, 30, 60 + 40 * n)), "2026-11-22T12:%02d:00Z" % n)


class LookingInOnOneSourceWhileAnotherRuns(AHeldRun):

    def test_no_other_source_is_begun_or_restarted_and_two_presses_while_it_waits_are_one_run(self):
        self.picks(2)
        self.folder_files(2)
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-1")
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        self.hold("onedrive")
        self.fetch_source("onedrive", self.onedrive, "folder-1")
        self.assertTrue(self.inside.wait(30))
        self.assertEqual(({"google_picker": ("waiting", None), "onedrive": ("fetching", None)}, True), self.shown())
        self.assertEqual([], self.services.sessions, "Google was not asked: its source was not pressed")
        with self.assertRaises(TypeError, msg="a reader that names no runs would say OneDrive stopped part way"):
            gatherings.one(self.vl.library, self.home.data, self.gathering)

        self.fetch_source("google_picker", self.google)   # Look in on Google, twice, while OneDrive runs
        self.fetch_source("google_picker", self.google)
        self.assertEqual("fetching", self.shown()[0]["google_picker"][0], "waiting its turn behind OneDrive's run")
        self.go_on.set()
        self.wait()
        self.assertEqual(({"google_picker": ("done", None), "onedrive": ("done", None)}, False), self.shown())
        self.assertEqual(["sess-1"], self.services.sessions, "Google listed once: two presses while it waited, one run")
        self.assertEqual(4, len(self.services.downloads))
        self.assertEqual(4, len(set(self.services.downloads)), "OneDrive not fetched again by Google's press")


class PickingAgainWhileThePicksArrive(AHeldRun):

    def test_the_source_starts_over_with_the_new_session_and_says_one_state_at_a_time(self):
        self.picks(3)
        self.post("google/session", gathering=self.gathering, account=self.google)   # picker-1
        self.services.unpicked.clear()   # picked in Google's tab: the picks arrive
        self.hold("google_picker")
        self.fetch_source("google_picker", self.google)
        self.assertTrue(self.inside.wait(30))
        self.assertEqual(({"google_picker": ("fetching", None)}, True), self.shown())

        again = self.post("google/session", gathering=self.gathering, account=self.google)   # Pick again: never 409
        self.assertEqual("picker-2", again["session"])
        self.assertEqual(["picker-1"], self.services.ended, "the first session ended at Google: its tab says so")
        self.fetch_source("google_picker", self.google)   # the page's asking for the new picks
        self.assertEqual(({"google_picker": ("fetching", None)}, True), self.shown(),
                         "nothing of a run said beside Fetching while the job holds the source")
        self.go_on.set()
        self.wait()
        self.assertEqual(({"google_picker": ("waiting", gather_fetch.NOT_READY)}, False), self.shown(),
                         "the new session asked, not picked yet: said once no run holds it")
        self.assertEqual(1, len(self.queue()), "the item under way kept; the first run stopped at its next")
        self.assertEqual("picker-2", gather.read(gather.file_in(self.home.data), lambda conn: gather_review.source(
            conn, self.gathering, "google_picker", self.google))["session"], "the first run wrote nothing over it")

        self.services.unpicked.clear()   # picked in the new tab
        self.fetch_source("google_picker", self.google)
        self.wait()
        self.assertEqual(({"google_picker": ("done", None)}, False), self.shown())
        self.assertEqual(3, len(self.queue()), "the one taken in before not taken in twice")
        self.assertEqual(["picker-1", "picker-2"], self.services.ended)


class AskingForPicksAfterTheyAllCameIn(AHeldRun):

    def runs(self):
        return len(job_runs.runs_of(self.vl.library, fetch_job.JOB, self.vl.library.name))

    def test_a_press_on_a_done_source_queues_nothing_records_no_run_and_reads_done_at_once(self):
        self.picks(2)
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-1")
        self.fetch_source("google_picker", self.google)
        self.wait()
        self.assertEqual(({"google_picker": ("done", None)}, False), self.shown())
        recorded = self.runs()
        for _ in range(3):   # the page's asking, every 5 s, pressing each account it asked for and reading at once
            self.assertEqual({"success": True, "fetching": False}, self.fetch_source("google_picker", self.google))
            self.assertEqual(({"google_picker": ("done", None)}, False), self.shown(), "read done: the asking stops")
        self.wait()
        self.assertEqual(recorded, self.runs(), "no run recorded for a press that had nothing to fetch")
        self.assertEqual(["sess-1"], self.services.sessions, "Google not asked again")

        keyed = self.sources()[0]
        for _ in range(2):   # a press queued while the source still ran, its turn come when it is done
            fetch_job.FETCHER.ask(self.vl.library, self.home.data, self.gathering, keyed)
        self.wait()
        self.assertEqual(recorded, self.runs(), "a run that finds its source done is not recorded")
        self.assertEqual(["sess-1"], self.services.sessions, "Google not asked again")
        # a press taken while the source still ran, waiting once it is done
        with mock.patch.object(fetch_job.FETCHER, "held", return_value=frozenset({keyed})):
            self.assertEqual("done", self.shown()[0]["google_picker"][0], "a done source is never shown fetching")


class APressWhileAnUpdateDrainsTheJob(AHeldRun):

    def test_it_is_refused_and_after_the_update_the_source_shows_its_own_state_until_pressed_again(self):
        self.picks(2)
        self.folder_files(1)
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-1")
        self.post("sources/add", id=self.gathering, source="onedrive", account=self.onedrive, folder="folder-1")
        self.addCleanup(fetch_job.FETCHER.start)
        self.hold("google_picker")
        self.fetch_source("google_picker", self.google)
        self.assertTrue(self.inside.wait(30))
        self.fetch_source("onedrive", self.onedrive, "folder-1")   # waits behind Google's run
        drain = threading.Thread(target=fetch_job.FETCHER.stop, args=(30,))
        drain.start()
        waiting.wait_until(fetch_job.FETCHER.busy, what="the drain under way")
        refused = self.fetch_source("onedrive", self.onedrive, "folder-1", expect=409)
        self.assertEqual(fetch_job.UPDATING, refused["error"])
        self.go_on.set()
        drain.join(30)
        self.assertEqual(({"google_picker": ("stopped", gather_fetch.STOPPED_HERE), "onedrive": ("waiting", None)},
                          False), self.shown(), "the press the drain forgot is not shown fetching")

        fetch_job.FETCHER.start()   # the new version's server
        self.fetch_source("onedrive", self.onedrive, "folder-1")
        self.wait()
        self.assertEqual(({"google_picker": ("stopped", gather_fetch.STOPPED_HERE), "onedrive": ("done", None)},
                          False), self.shown(), "pressed again it runs; Google, not pressed, is not begun")

    def test_a_source_tagpup_closed_under_says_it_stopped_and_its_fetch_goes_on(self):
        self.picks(1)
        self.post("sources/add", id=self.gathering, source="google_picker", account=self.google, session="sess-1")
        gather.write(gather.file_in(self.home.data), lambda conn: gather_review.move_source(
            conn, self.gathering, "google_picker", self.google,
            dict(gather_review.source(conn, self.gathering, "google_picker", self.google), state=gather_review.FETCHING),
            "2026-11-22T10:00:00Z"))   # the row a run marked fetching when the server's window was closed under it
        self.assertEqual(({"google_picker": ("stopped", gatherings.CUT_OFF)}, False), self.shown())
        self.fetch_source("google_picker", self.google)
        self.wait()
        self.assertEqual(({"google_picker": ("done", None)}, False), self.shown())


if __name__ == "__main__":
    unittest.main()
