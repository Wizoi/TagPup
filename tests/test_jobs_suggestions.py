"""tagpup.jobs.suggestions: starting a folder's run, and what a run leaves behind.

The model is stood in for. Failures and consensus are in test_suggestions_pipeline.py,
which runs TagPup's own work. The runs keep what they found in a real library.
"""
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from service_fixture import TempLibrary  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup.core import actor, paths  # noqa: E402
from tagpup.core.result import Conflict  # noqa: E402
from tagpup.jobs import suggestions as suggestion_jobs  # noqa: E402
from tagpup.jobs.suggestions import SuggestionRuns  # noqa: E402
import photo_rows  # noqa: E402


class Model:
    def suggest(self, photo, meta):
        return {"path": photo, "suggested_tags": [{"tag": "Activity/Rowing", "score": 0.8}]}

    def offered(self, suggestion):
        return [dict(t) for t in suggestion["suggested_tags"]], [], "Rowing"

    def consensus(self, suggestions):
        return suggestions


class Work:
    def __init__(self, photos, gate=None):
        self._photos, self.gate = photos, gate

    def photos(self):
        if self.gate:
            self.gate.wait(10)
        return self._photos

    def begin(self):
        return Model()


class RunsCase(unittest.TestCase):
    def setUp(self):
        self.lib = TempLibrary(self)
        self.runs = SuggestionRuns(self.lib.library.path)
        self.folder = os.path.join(self.lib.photos, "Regatta")
        self.photos = {paths.key(os.path.join(self.folder, n)): {"path": os.path.join(self.folder, n)}
                       for n in ("a.jpg", "b.jpg")}
        # A folder Suggest may work in: the library was asked to add it.
        self.lib.add_folder(*[meta["path"] for meta in self.photos.values()])

    def wait_for(self, status, timeout=10):
        wait_until(lambda: self.runs.status(self.folder).get("status") == status, timeout, what="the run " + status)


class StartingARun(RunsCase):
    def test_a_run_goes_to_completed_with_a_suggestion_per_photo(self):
        self.assertEqual(self.runs.start(self.folder, Work(self.photos)), "running")
        self.wait_for("completed")
        status = self.runs.status(self.folder)
        self.assertEqual((status["completed"], status["total"]), (2, 2))
        self.assertEqual(sorted(status["suggestions"]),
                         sorted(paths.stored(m["path"]) for m in self.photos.values()))

    def test_a_folder_already_under_way_is_left_alone(self):
        gate = threading.Event()
        self.runs.start(self.folder, Work(self.photos, gate))
        try:
            self.assertEqual(self.runs.start(self.folder, Work({})), "preparing")
        finally:
            gate.set()
        self.wait_for("completed")

    def test_a_folder_without_photos_says_so(self):
        self.runs.start(self.folder, Work({}))
        self.wait_for("error")
        self.assertEqual(self.runs.status(self.folder)["message"], "No images found in this folder.")

    def test_a_folder_nobody_asked_about_is_idle(self):
        self.assertEqual(self.runs.status(self.folder), {"status": "idle"})


class WhoStartedARun(RunsCase):
    TERN = actor.Actor("tern", False)

    def setUp(self):
        super().setUp()
        # The process's runs of the library, which the hold counts.
        self.runs = suggestion_jobs.runs_for(self.lib.library)
        self.addCleanup(suggestion_jobs.forget, self.lib.library)

    def test_the_run_s_thread_acts_as_the_person_who_started_it(self):
        seen = []
        work = Work(self.photos)
        work.begin = lambda: seen.append(actor.login()) or Model()
        with actor.acting(self.TERN):
            self.runs.start(self.folder, work)
        self.wait_for("completed")
        self.assertEqual(["tern"], seen, "what the run writes is theirs, not this PC's")

    def test_each_photo_is_suggested_for_as_the_person_who_started_the_run(self):
        # In the library, and of a folder only looked at: each suggests on threads of its own.
        for looking in (False, True):
            seen = []

            class Watched(Model):
                def suggest(self, photo, meta):
                    seen.append(actor.login())
                    return super().suggest(photo, meta)
            work = Work(self.photos)
            work.looking = looking
            work.begin = Watched
            with actor.acting(self.TERN):
                self.runs.start(self.folder, work)
            self.wait_for("completed")
            self.assertEqual(["tern", "tern"], seen, "looking=%s" % looking)

    def test_their_next_start_is_taken_as_soon_as_the_page_says_their_run_is_over(self):
        # The run has said how it ended and is still letting its models go.
        letting_go = threading.Event()
        self.addCleanup(letting_go.set)

        class SlowToEnd(Model):
            def end(self):
                letting_go.wait(10)
        work = Work(self.photos)
        work.begin = SlowToEnd
        other = os.path.join(self.lib.photos, "Lakes")
        with actor.acting(self.TERN):
            self.runs.start(self.folder, work)
            self.wait_for("completed")
            self.assertEqual("running", self.runs.start(other, Work({})))
        self.wait_for_folder(other, "error")

    def test_the_admin_s_run_at_this_pc_is_not_the_capped_admin_s_one(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        with actor.acting(actor.Actor("tern", True)):
            self.runs.start(self.folder, Work(self.photos, gate))
        other = os.path.join(self.lib.photos, "Lakes")
        with actor.acting(self.TERN):
            self.assertEqual("running", self.runs.start(other, Work({})))
        gate.set()
        self.wait_for("completed")
        self.wait_for_folder(other, "error")

    def test_their_place_is_let_go_when_the_run_ends_however_it_ends(self):
        work = Work(self.photos)

        def broken():
            raise OSError("the card went away")
        work.begin = broken
        gate = threading.Event()
        self.addCleanup(gate.set)
        other = os.path.join(self.lib.photos, "Lakes")
        with actor.acting(self.TERN):
            self.runs.start(self.folder, work)
            self.wait_for("error")
            self.runs.start(other, Work({}))
            self.wait_for_folder(other, "error")
            self.runs.start(self.folder, Work(self.photos, gate))
            with self.assertRaises(Conflict) as refused:
                self.runs.start(other, Work({}))
        self.assertEqual(suggestion_jobs.ONE_OF_YOURS, str(refused.exception))
        gate.set()
        self.wait_for("completed")

    def wait_for_folder(self, folder, status):
        wait_until(lambda: self.runs.status(folder).get("status") == status, 10, what="the run " + status)


class RenamedPhotos(RunsCase):
    def test_their_suggestions_follow_them_and_are_saved(self):
        self.runs.run(self.folder, Work(self.photos))
        old = paths.stored(os.path.join(self.folder, "a.jpg"))
        new = paths.stored(os.path.join(self.folder, "Regatta - 1.jpg"))
        self.assertEqual(photo_rows.move(self.lib.library.path, {old: new})[0], 1)
        # What a process started afresh finds: they are in the library.
        saved = SuggestionRuns(self.lib.library.path).suggestions(self.folder)
        self.assertIn(new, saved)
        self.assertNotIn(old, saved)
        self.assertEqual(saved[new]["raw_suggestions"]["path"], new)


if __name__ == "__main__":
    unittest.main()
