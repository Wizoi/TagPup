"""Scenario P15: the owner opens Unknown Faces and the grid is there, because the server built it before the click.

On photo_index the bucket holds 69,563 faces in 14,005 photos (2026-12-12) and its build took past 180 s with the
server busy, 92 s alone. The server's idle work (tagpup.jobs.identify.BuildAhead, the background task of tagpup.runtime)
builds it after a start and after each index run, through the route's own call (tagpup.jobs.identify.grid), one build
of a grid at a time: a click while it runs waits for it and is answered with it, never a second build; a click after it
is answered from the cache at once; a face named while it runs is not on the grid it caches; the server ending part-way
caches nothing and the click builds; another grid is not held by it; a library with no unknown faces caches an empty
grid; the idle release keeps it.

When it is asked (review of cut 2): once when a library's index queue has nothing left waiting, never once a folder --
twenty folders added are one build, never begun while the queue is busy; a face stored while it builds costs the click
exactly one more build; a library migrated at start is passed over and built when its migration ends; a Restore from
Excluded (a write that puts faces back) asks again; a root this machine does not place is one line in the log.

Real writers: the bulk route (tagpup.services.face_assignment), the grid cache of tagpup.web.faces_page_routes, the
runtime's index queue (tagpup.jobs.indexing.IndexQueue); faces are rows with a vector, as the indexer stores them.
"""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_faces_and_tags_in_step import InStep  # noqa: E402
from test_identify_ignore_assign_restore_undo import GRID, KEY, vector  # noqa: E402
from test_organize_faces import ODA, WREN  # noqa: E402
import faces_client as grids  # noqa: E402

from tagpup import runtime as runtimes  # noqa: E402
from tagpup.core import paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import identify as identify_jobs  # noqa: E402
from tagpup.services import identify as identify_service  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db  # noqa: E402
from tagpup.store import faces as store_faces  # noqa: E402
from tagpup.web import app as web  # noqa: E402

#: How long a test waits for the build's own thread to reach a point: a deadline, never a sleep.
WAIT = 20


def server(*libraries):
    """A runtime as the web server makes it, its home holding `libraries`: its build ahead (Runtime.grids_ahead) asks
    them as it starts, and hears its own index queues."""
    with mock.patch.object(runtimes, "home_libraries", return_value=list(libraries)):
        return runtimes.Runtime()


class UnknownFacesBuiltAhead(InStep):

    def setUp(self):
        super().setUp()
        grids.forget(self.path)
        self.addCleanup(grids.forget, self.path)
        self.library = Library(self.path)
        # The page's requests and the build ahead on one runtime, as the web server has them (Runtime.grids_ahead).
        self.runtime = server(self.library)
        app = web.create_app(startup=self.library, runtime=self.runtime)
        app.testing = True
        self.faces_client = app.test_client()
        self.seeds = iter(range(1000, 9000))
        self.builds = []           # each build of the grid, by the thread that made it
        self.busy_at_build = []    # whether the library's index queue was busy as each build began
        self.real_grid = identify_service.grid
        self.read = threading.Event()        # the build has read the table
        self.go_on = threading.Event()       # the build may cache what it read
        self.go_on.set()
        patch = mock.patch.object(identify_service, "grid", side_effect=self.counted_grid)
        patch.start()
        self.addCleanup(patch.stop)

    def counted_grid(self, library, name, named, on_progress=None):
        self.builds.append(threading.current_thread().name)
        self.busy_at_build.append(self.runtime.index_queues.of(self.library).busy())
        answer = self.real_grid(library, name, named, on_progress=on_progress)
        if threading.current_thread().name == "BuildAheadThread":
            self.read.set()
            assert self.go_on.wait(WAIT), "the test never let the build go on"
        return answer

    def faces_of(self, prefix, count, group=None):
        return [self.face(self.held("%s_%d.jpg" % (prefix, n)), embedding=vector(next(self.seeds), group), prob=0.99)
                for n in range(count)]

    def ahead(self):
        """The server's build ahead over this library, started; stopped when the test ends. `self.done` is set as
        each of its builds ends, and `self.ends` released."""
        self.done = threading.Event()
        self.ends = threading.Semaphore(0)
        real = identify_jobs.build_ahead

        def build(*args, **kwargs):
            try:
                return real(*args, **kwargs)
            finally:
                self.done.set()
                self.ends.release()
        patch = mock.patch.object(identify_jobs, "build_ahead", side_effect=build)
        patch.start()
        self.addCleanup(patch.stop)
        ahead = self.runtime.grids_ahead
        thread = ahead.start()
        self.addCleanup(thread.join, WAIT)
        self.addCleanup(self.go_on.set)
        self.addCleanup(ahead.stop, 0)
        return ahead, thread

    def click(self, name="Unknown%20Faces"):
        reply = self.faces_client.get(GRID + name)
        self.assertEqual(200, reply.status_code, reply.get_data(as_text=True))
        return reply.get_json()

    def cards(self, grid):
        return sorted(card["id"] for card in grid["faces"])

    def fingerprint(self):
        conn = db.connect(db.readonly_uri(self.path), uri=True)
        try:
            return store_faces.fingerprint(conn)
        finally:
            conn.close()

    def test_a_click_while_the_build_ahead_runs_gets_that_build_not_a_second(self):
        faces = self.faces_of("a", 5, group=100) + self.faces_of("loose", 4)
        self.go_on.clear()
        self.ahead()
        self.assertTrue(self.read.wait(WAIT), "the build ahead never started")
        cache = grids.grid_cache(self.path)
        real_one_build = cache.one_build

        def one_build(key):
            # The click is about to wait for the build under way: let that build finish.
            self.go_on.set()
            return real_one_build(key)
        with mock.patch.object(cache, "one_build", side_effect=one_build):
            grid = self.click()
        self.assertEqual(sorted(faces), self.cards(grid))
        self.assertEqual(["BuildAheadThread"], self.builds, "the click built the grid a second time")

    def test_a_face_stored_while_the_build_runs_then_a_click_builds_exactly_once_more(self):
        faces = self.faces_of("a", 5, group=100)
        self.go_on.clear()
        ahead, _thread = self.ahead()
        self.assertTrue(self.read.wait(WAIT), "the build ahead never started")
        # The indexer stores a face after the build read the table, and its queue's end asks for the grid again.
        late = self.faces_of("late", 1)
        ahead.ask(self.library)
        cache = grids.grid_cache(self.path)
        real_one_build = cache.one_build

        def one_build(key):
            self.go_on.set()        # the click waits for the build under way: let it cache what it read, stale
            return real_one_build(key)
        with mock.patch.object(cache, "one_build", side_effect=one_build):
            grid = self.click()
            self.assertEqual(sorted(faces + late), self.cards(grid), "the click was answered with the stale build")
            self.assertTrue(self.ends.acquire(timeout=WAIT), "the build ahead never ended")
            self.assertTrue(self.ends.acquire(timeout=WAIT), "the second ask was never taken")
        self.assertEqual(["BuildAheadThread", "MainThread"], self.builds,
                         "a face stored while the grid was built cost more than one more build")
        self.assertEqual(sorted(faces + late), self.cards(self.click()))
        self.assertEqual(2, len(self.builds), "the click after was not answered from the cache")

    def test_twenty_folders_indexed_build_the_grid_once_when_nothing_is_left_waiting(self):
        faces = self.faces_of("a", 5, group=100)
        folders = []
        for n in range(20):
            folders.append(tempfile.mkdtemp(prefix="meet_%02d_" % n))
            self.addCleanup(shutil.rmtree, folders[-1], True)
        gate = threading.Event()
        stored = []

        def index(folder, report):
            assert gate.wait(WAIT), "the test never let the index go on"
            stored.extend(self.faces_of(os.path.basename(folder), 1))    # each folder's run stores a face
            return Result(changed=1)
        queue = self.runtime.index_queues.of(self.library)
        reply = queue.start(folders, index, new=True)
        self.assertEqual(20, len(reply.details["queued"]), reply.details)
        asks = mock.patch.object(self.runtime.grids_ahead, "ask", wraps=self.runtime.grids_ahead.ask)
        ahead, _thread = self.ahead()       # the server starts while the folders wait: never built while they do
        with asks as asked:
            gate.set()
            queue.wait()
            self.assertTrue(self.done.wait(WAIT), "the queue's end never had the grid built")
        self.assertEqual(1, asked.call_count, "the queue asked for the grid once a folder, not once at its end")
        self.assertEqual([False], self.busy_at_build, "the grid was built while the library's queue was busy")
        self.assertEqual(sorted(faces + stored), self.cards(self.click()))
        self.assertEqual(["BuildAheadThread"], self.builds, "the click built the grid again")

    def test_a_restore_from_excluded_has_the_grid_built_again_before_the_click(self):
        faces = self.faces_of("a", 5, group=100)
        ahead, _thread = self.ahead()
        self.assertTrue(self.ends.acquire(timeout=WAIT), "the build ahead never ended")
        reply = self.faces_post("faces/exclude", {"face_ids": faces[:2], "reason": "not a person", "bulk": True})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertTrue(self.ends.acquire(timeout=WAIT), "an exclusion did not ask")    # in step: nothing built
        self.assertEqual(1, len(self.builds), "an exclusion, which the grid follows, built it again")
        reply = self.faces_post("faces/restore", {"face_ids": faces[:2]})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.assertTrue(self.ends.acquire(timeout=WAIT), "a restore did not ask for the grid")
        self.assertEqual(["BuildAheadThread", "BuildAheadThread"], self.builds, "the restore was not built ahead")
        self.assertEqual(sorted(faces), self.cards(self.click()))
        self.assertEqual(2, len(self.builds), "the click after a restore built the grid itself")

    def test_a_click_after_the_build_ahead_is_answered_from_the_cache_at_once(self):
        faces = self.faces_of("a", 5, group=100) + self.faces_of("loose", 4)
        self.ahead()
        self.assertTrue(self.done.wait(WAIT), "the build ahead never ended")
        self.assertEqual(sorted(faces), self.cards(self.click()))
        self.assertEqual(["BuildAheadThread"], self.builds, "the click built the grid again")
        progress = self.faces_client.get("/library/api/unmatched-faces/build-status?name=Unknown%20Faces").get_json()
        self.assertFalse(progress["active"], "a build is still said to run")

    def test_a_face_named_while_the_build_runs_is_not_on_the_grid_it_caches(self):
        cluster = self.faces_of("a", 5, group=100)
        loose = self.faces_of("loose", 4)
        self.go_on.clear()
        self.ahead()
        self.assertTrue(self.read.wait(WAIT), "the build ahead never started")
        # The build has read the table; the owner names two faces before it caches what it read.
        reply = self.faces_post("faces/match-bulk", {"face_ids": cluster[:2], "person_name": WREN})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.go_on.set()
        self.assertTrue(self.done.wait(WAIT), "the build ahead never ended")
        entry = grids.grid_cache(self.path).entry(KEY)
        self.assertIsNotNone(entry, "the grid built ahead was not cached")
        self.assertEqual(self.fingerprint(), entry["fingerprint"], "the grid is stamped with the table before the naming")
        self.assertEqual(sorted(cluster[2:] + loose), self.cards(self.click()), "a named face is still on the grid")
        self.assertEqual(["BuildAheadThread"], self.builds, "the naming cost the click a build")

    def test_the_server_ending_part_way_caches_nothing_and_the_click_builds(self):
        faces = self.faces_of("a", 5, group=100)
        stopping = threading.Event()
        started = threading.Event()

        real = identify_jobs.build_ahead

        def build(*args, **kwargs):
            started.set()
            assert stopping.wait(WAIT)
            return real(*args, **kwargs)
        patch = mock.patch.object(identify_jobs, "build_ahead", side_effect=build)
        patch.start()
        self.addCleanup(patch.stop)
        ahead = server(self.library).grids_ahead
        thread = ahead.start()
        self.assertTrue(started.wait(WAIT))
        ahead.stop(0)               # the drain of an install's hand-over, or the server ending
        stopping.set()
        thread.join(WAIT)
        self.assertFalse(thread.is_alive(), "the build ahead held the server's end")
        self.assertIsNone(grids.grid_cache(self.path).entry(KEY), "a build given up was cached")
        self.assertFalse(identify_jobs.build_progress.of(self.library).building(), "its progress was left on screen")
        self.assertEqual(sorted(faces), self.cards(self.click()))
        self.assertEqual(["BuildAheadThread", "MainThread"], self.builds, "the click did not build the grid itself")

    def test_the_drains_stop_does_not_wait_for_the_build(self):
        self.faces_of("a", 5, group=100)
        self.go_on.clear()
        ahead, thread = self.ahead()
        self.assertTrue(self.read.wait(WAIT), "the build ahead never started")
        # The build is in a step that reports nothing yet (ranking, 44 s on photo_index): the drain's stop returns at once.
        self.assertTrue(ahead.stop(), "the stop waited for the build, or said it still runs")
        self.assertTrue(thread.is_alive(), "the build ended before the test let it")
        self.go_on.set()
        thread.join(WAIT)
        self.assertIsNone(grids.grid_cache(self.path).entry(KEY), "a build stopped cached its grid")

    def test_ranking_reports_as_it_goes_so_a_stop_is_heard_in_it(self):
        named = self.faces_of("named", 1, group=300)
        reply = self.faces_post("faces/match-bulk", {"face_ids": named, "person_name": WREN})
        self.assertEqual(200, reply.status_code, reply.get_json())
        self.faces_of("loose", 600)        # more than one block of 512 to rank, none of them a group
        said = []

        def report(stage, fraction, message):
            said.append((stage, fraction))
            if len([each for each in said if each[0] == "ranking"]) == 3:
                raise identify_jobs.BuildStopped()
        with self.assertRaises(identify_jobs.BuildStopped):
            self.real_grid(self.library, identify_jobs.AHEAD, lambda: identify_jobs.named_faces(
                self.library, grids.grid_cache(self.path)), on_progress=report)
        ranked = [fraction for stage, fraction in said if stage == "ranking"]
        self.assertEqual(3, len(ranked), "ranking said nothing between its start and its end: %r" % said)
        self.assertGreater(ranked[-1], ranked[0], "the building card stood still through ranking")

    def test_another_grid_is_not_held_by_the_build_ahead(self):
        self.faces_of("a", 5, group=100)
        self.go_on.clear()
        self.ahead()
        self.assertTrue(self.read.wait(WAIT), "the build ahead never started")
        # The build ahead holds Unknown Faces' build; a person's grid is built beside it, not after it.
        self.click(ODA.replace(" ", "%20"))
        self.assertEqual(["BuildAheadThread", "MainThread"], self.builds)
        self.assertIsNone(grids.grid_cache(self.path).entry(KEY), "the build ahead did not wait")

    def test_a_library_with_no_unknown_faces_caches_an_empty_grid(self):
        self.ahead()
        self.assertTrue(self.done.wait(WAIT), "the build ahead never ended")
        self.assertEqual([], self.click()["faces"])
        self.assertEqual(1, len(self.builds), "the empty grid was built again")

    def test_the_idle_release_keeps_the_grid_built_ahead(self):
        self.faces_of("a", 5, group=100)
        self.ahead()
        self.assertTrue(self.done.wait(WAIT), "the build ahead never ended")
        self.faces_client.get("/library/api/unmatched-faces/people")
        cache = grids.grid_cache(self.path)
        self.assertIn("queue", cache.keys())
        self.assertGreater(identify_jobs.release_caches(), 0)
        self.assertEqual([KEY], cache.keys(), "the release let go of the grid built ahead, or kept the rest")


class TheServerAsksForIt(unittest.TestCase):
    """After a start every library of the home, one at a time; a library migrated at start once its migration ends."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.everyone = []
        for name in ("regatta", "harbour"):
            path = os.path.join(folder, name + ".db")
            open(path, "wb").close()
            self.everyone.append(Library(path))
        self.built = []
        self.each = threading.Semaphore(0)

        def build(library, cache, progress, stop):
            self.built.append(library.name)
            self.each.release()
        patch = mock.patch.object(identify_jobs, "build_ahead", side_effect=build)
        patch.start()
        self.addCleanup(patch.stop)

    def started(self, runtime):
        thread = runtime.grids_ahead.start()
        self.addCleanup(thread.join, WAIT)
        self.addCleanup(runtime.grids_ahead.stop, 0)
        return thread

    def test_a_start_asks_for_every_library_one_at_a_time(self):
        runtime = server(*self.everyone)
        self.assertEqual([], runtime.grids_ahead.waiting(), "asked before it started")
        self.started(runtime)
        for _ in self.everyone:
            self.assertTrue(self.each.acquire(timeout=WAIT), "built: %r" % self.built)
        self.assertEqual(["regatta", "harbour"], self.built, "a start did not build every library, one at a time")

    def test_a_library_migrated_at_start_is_built_when_its_migration_ends(self):
        regatta = self.everyone[0]
        runtime = server(regatta)
        migrated, looked = threading.Event(), threading.Event()
        real_updating = library_actions.updating

        def updating(path):
            try:
                return real_updating(path)
            finally:
                looked.set()
        with mock.patch.object(library_actions, "bring_up_to_date", side_effect=lambda path: migrated.wait(WAIT) and []), \
                mock.patch.object(library_actions.job_runs, "sweep_abandoned", return_value=0), \
                mock.patch.object(library_actions, "updating", side_effect=updating):
            # As the server starts: the migrations' thread first, then the background tasks (tagpup_web.main).
            migration = library_actions.bring_up_to_date_in_background([regatta], then=runtime.grids_ahead.ask)
            self.started(runtime)
            self.assertTrue(looked.wait(WAIT), "the build ahead never looked at the library")
            self.assertEqual([], self.built, "the grid was built while its library was migrated")
            migrated.set()
            migration.join(WAIT)
            self.assertTrue(self.each.acquire(timeout=WAIT), "the migration's end did not ask for the grid")
        self.assertEqual(["regatta"], self.built)

    def test_a_library_whose_root_is_not_placed_is_one_line_in_the_log(self):
        runtime = server(self.everyone[0])
        tried = threading.Event()

        def unplaced(library, cache, progress, stop):
            tried.set()
            raise paths.UnmappedRoot("'@regatta' is under no root this machine knows")
        with mock.patch.object(identify_jobs, "build_ahead", side_effect=unplaced), \
                self.assertLogs(identify_jobs.logger, "INFO") as said:
            thread = self.started(runtime)
            self.assertTrue(tried.wait(WAIT))
            runtime.grids_ahead.stop(0)
            thread.join(WAIT)
        warned = [record for record in said.records if record.levelname != "INFO"]
        self.assertEqual(1, len(warned), [record.getMessage() for record in said.records])
        self.assertIsNone(warned[0].exc_info, "a root not placed was logged with a traceback")
        self.assertIn("no root this machine knows", warned[0].getMessage())

    def test_the_web_server_runs_it_where_the_recurring_jobs_run(self):
        runtime = runtimes.Runtime()
        with mock.patch.dict(os.environ, {runtimes.RUN_JOBS: "1", runtimes.NO_JOBS: ""}):
            self.assertIs(runtime.grids_ahead, runtimes.background(runtime).task(runtimes.GRIDS_AHEAD))
        with mock.patch.dict(os.environ, {runtimes.NO_JOBS: "1"}):
            self.assertIsNone(runtimes.background(runtime).task(runtimes.GRIDS_AHEAD))


if __name__ == "__main__":
    unittest.main()
