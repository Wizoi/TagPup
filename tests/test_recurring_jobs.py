"""Recurring jobs (docs/ARCHITECTURE.md, phase 8): what is due, from the runs recorded in
the library; a missed period run once; one run of a job for a library at a time, across
threads and processes, and a run a dead process left taken over; the web server's
thread stopped cleanly; and what the apps are told, counts only.

Only the web server runs them (owner, 2026-09-26): the CLI ran what was due before every
command, so the first `stats` of a day waited 20 s for a snapshot and a look wrote to the library, and the MCP server
ran them on a thread as it started. A server a test starts is told TAGPUP_NO_JOBS, whatever else it inherits (review
of phase 8a, 7).

Lifted: test_only_the_server_runs_jobs and test_test_servers_run_no_jobs (WhetherAProcessRunsThem). Mutation:
tagpup/runtime.py runs_recurring_jobs returning True instead of `not under_test()` fails
test_not_in_a_test_run_unless_asked_and_never_when_told_not_to.
"""
import os
import queue
import re
import socket
import sys
import threading
import time
import unittest
from unittest import mock

from click.testing import CliRunner

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402

import tagpup_cli  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.mcp import server  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db, file_journal, job_runs  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Noon on a day without a change of clocks near it.
NOON = time.mktime((2026, 9, 1, 12, 0, 0, 0, 0, -1))
HOUR, DAY = recurring.HOUR, recurring.DAY


class Clock:
    def __init__(self, now=NOON):
        self.now = now

    def __call__(self):
        return self.now


def made(home, name):
    path = home.library(name + ".db")
    library_actions.create(path)
    return Library(path)


class Counting:
    """A job's service that counts its calls, and fails when told to."""

    def __init__(self):
        self.calls = []
        self.fail = False

    def __call__(self, library, run):
        self.calls.append((getattr(library, "name", None), run.now, run.forced))
        if self.fail:
            raise RuntimeError("the disk under D:/Photos/Imogen is full")
        return Result(attempted=2, changed=1, details={"bytes": 1024, "taken": ["daily"]})


class Base(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="jobs_")
        self.harbour = made(self.home, "harbour")
        self.clock = Clock()
        self.service = Counting()
        self.registry = recurring.Registry()
        self.registry.job("tidy", recurring.DAILY, reason=recurring.SAFETY)(self.service)
        self.runner = recurring.Runner(lambda: [self.harbour], self.registry, clock=self.clock)

    def ran(self):
        return [o for o in self.runner.run_due() if o.ran]


class WhatIsDue(Base):
    def test_a_job_never_run_is_due_and_then_not_until_its_period_is_up(self):
        self.assertEqual(1, len(self.ran()))
        self.clock.now += 22 * HOUR
        self.assertEqual([], self.ran())
        self.clock.now += HOUR
        self.assertEqual(1, len(self.ran()))
        self.assertEqual(2, len(self.service.calls))

    def test_a_daily_run_at_nine_is_due_at_five_to_nine_the_next_day(self):
        # The server looks every ten minutes: a daily that started at 09:00 was not due
        # at 08:55 the next day, nor again until 09:05, and slipped later each day
        # (review of phase 8a, 5). A job of a day or more is due an hour early.
        self.clock.now = time.mktime((2026, 9, 1, 9, 0, 0, 0, 0, -1))
        self.assertEqual(1, len(self.ran()))
        self.clock.now = time.mktime((2026, 9, 2, 7, 55, 0, 0, 0, -1))
        self.assertEqual([], self.ran())
        self.clock.now = time.mktime((2026, 9, 2, 8, 55, 0, 0, 0, -1))
        self.assertEqual(1, len(self.ran()))

    def test_a_job_of_a_few_hours_is_due_on_its_period(self):
        job = recurring.Job("often", recurring.every_hours(2), recurring.CATCH_UP, True, None)
        last = job_runs.Run(1, "often", "harbour", job_runs.stamp(NOON), None, "done")
        self.assertFalse(recurring.is_due(job, last, NOON + 2 * HOUR - 60))
        self.assertTrue(recurring.is_due(job, last, NOON + 2 * HOUR))

    def test_a_missed_period_runs_once_not_once_for_each_missed(self):
        self.ran()
        self.clock.now += 5 * DAY + 3 * HOUR
        self.assertEqual(1, len(self.ran()))
        self.assertEqual([], self.ran())
        self.clock.now += 10 * 60
        self.assertEqual([], self.ran())
        self.assertEqual(2, len(self.service.calls))
        # And it is due a period after that run (an hour early), not on the old schedule.
        self.clock.now += DAY - HOUR - 10 * 60
        self.assertEqual(1, len(self.ran()))

    def test_asked_for_now_it_runs_whether_or_not_it_is_due(self):
        self.ran()
        self.clock.now += 60
        outcomes = self.runner.run("tidy", self.harbour)
        self.assertTrue(outcomes[0].ran)
        self.assertEqual([True], [forced for _, _, forced in self.service.calls[1:]])

    def test_a_run_is_recorded_in_the_library_with_what_it_changed_as_counts(self):
        self.ran()
        run = job_runs.runs(self.harbour.path)[0]
        self.assertEqual(("tidy", "harbour", "done", None), (run.job, run.library, run.outcome, run.owner))
        self.assertEqual({"attempted": 2, "changed": 1, "skipped": 0, "errors": 0, "bytes": 1024}, run.changed)
        self.assertEqual(job_runs.stamp(NOON), run.started)

    def test_each_library_has_its_own_runs(self):
        cove = made(self.home, "cove")
        runner = recurring.Runner(lambda: [self.harbour, cove], self.registry, clock=self.clock)
        self.assertEqual(["harbour", "cove"], [o.library for o in runner.run_due() if o.ran])
        self.assertEqual(["cove"], [run.library for run in job_runs.runs(cove.path)])

    def test_a_sync_the_runtime_refuses_says_why_in_the_log_of_its_run(self):
        """Names being given from tags refuse the daily sync: its run's logs held no line, so Logs for this run was empty."""
        from types import SimpleNamespace
        from tagpup.services import sync as sync_service
        runtime = SimpleNamespace(sync=lambda library, apply: sync_service.not_run("Names are being given from tags.", apply))
        with self.assertLogs("tagpup.jobs.recurring", "INFO") as logged:
            recurring._sync(self.harbour, SimpleNamespace(given={"runtime": runtime}))
        self.assertIn("Names are being given from tags.", logged.output[0])

    def test_a_job_not_run_per_library_is_called_with_them_all_and_recorded_in_none(self):
        """The home's job (the update check) leaves no row in any library and is listed in no library's Jobs: a row every
        ten minutes in one library pushed every other job out of its Activity timeline."""
        cove = made(self.home, "cove")
        seen = []
        registry = recurring.Registry()
        registry.job("everywhere", recurring.WEEKLY, reason=recurring.SAFETY, per_library=False)(
            lambda libraries, run: seen.append([lib.name for lib in libraries]) or Result())
        runner = recurring.Runner(lambda: [self.harbour, cove], registry, clock=self.clock)
        self.assertEqual(1, len([o for o in runner.run_due() if o.ran]))
        self.assertEqual([["harbour", "cove"]], seen)
        self.assertEqual(([], []), (job_runs.runs(cove.path), job_runs.runs(self.harbour.path)))
        self.assertEqual([], [o for o in runner.run_due() if o.ran], "not due again until a period after it started")
        self.clock.now += recurring.WEEKLY.seconds
        self.assertEqual(1, len([o for o in runner.run_due() if o.ran]))
        self.assertEqual([], [entry["name"] for entry in recurring.status(cove, registry)])
        self.assertEqual(1, len([o for o in recurring.Runner(lambda: [], registry, clock=self.clock).run_due() if o.ran]),
                         "a home with no library yet runs it too")

    def test_registering_a_job_is_one_line_and_a_name_is_registered_once(self):
        registry = recurring.Registry()
        registry.job("sync", recurring.every_hours(6), reason=recurring.CATCH_UP)(lambda library, run: Result())
        self.assertEqual((["sync"], 6 * HOUR), (registry.names(), registry.get("sync").period.seconds))
        with self.assertRaises(ValueError):
            registry.job("sync", recurring.DAILY, reason=recurring.CATCH_UP)(lambda library, run: Result())

    def test_the_registry_holds_the_snapshots_the_sync_the_picture_review_and_the_deleted_photos(self):
        self.assertEqual({"snapshots": "daily", "sync": "daily", "picture review": "daily", "deleted photos": "daily"},
                         {job.name: job.period.name for job in recurring.JOBS})
        self.assertTrue(all(job.per_library for job in recurring.JOBS))


class SyncIsTheCatchUp(unittest.TestCase):
    """Sync is registered as the daily catch-up (phase 8c): the runner hands it the
    process's Runtime, and it syncs the library, applied; given none, it fails, saying so."""

    def test_it_syncs_through_the_runtime_it_is_given(self):
        home = own_home.for_test(self, prefix="jobs_")
        library = Library(home.library("harbour.db"))
        library_actions.create(library.path)
        calls = []

        class FakeRuntime:
            def sync(self, found, folder=None, apply=False):
                calls.append((found.path, folder, apply))
                return Result(attempted=0)

        runner = recurring.Runner(lambda: [library], clock=Clock(), given={"runtime": FakeRuntime()})
        outcome = runner.run("sync", library)[0]
        self.assertEqual((True, None), (outcome.ran, outcome.error))
        self.assertEqual([(library.path, None, True)], calls)
        without = recurring.Runner(lambda: [library], clock=Clock()).run("sync", library)[0]
        self.assertIsInstance(without.error, RuntimeError)


class EachJobSaysWhyItIsScheduled(unittest.TestCase):
    """Event-driven first (owner, 2026-09-26): a schedule is only for what no event
    announces -- safety, retention, a catch-up -- and a job says which."""

    def test_a_job_without_a_reason_is_refused(self):
        registry = recurring.Registry()
        with self.assertRaises(ValueError):
            registry.job("tidy", recurring.DAILY)(lambda library, run: Result())
        with self.assertRaises(ValueError):
            registry.job("tidy", recurring.DAILY, reason="because")(lambda library, run: Result())
        self.assertEqual([], registry.names())

    def test_each_registered_job_has_one_and_the_apps_are_told_it(self):
        self.assertEqual({"snapshots": "safety", "sync": "catch-up", "picture review": "safety",
                          "deleted photos": "safety"},
                         {job.name: job.reason for job in recurring.JOBS})
        self.assertEqual(("safety", "catch-up"), recurring.REASONS)
        registry = recurring.Registry()
        registry.job("sync", recurring.DAILY, reason=recurring.CATCH_UP)(lambda library, run: Result())
        home = own_home.for_test(self, prefix="jobs_")
        self.assertEqual(["catch-up"], [job["reason"] for job in recurring.status(made(home, "harbour"), registry)])


class ALibraryByAnySpelling(unittest.TestCase):
    def test_is_one_library(self):
        # `--db harbour` names Harbour.db on Windows: its runs were another library's
        # (review of phase 8a, 6).
        home = own_home.for_test(self, prefix="jobs_")
        made(home, "Harbour")
        lower, upper = Library(home.library("harbour.db")), Library(home.library("Harbour.db"))
        registry = recurring.Registry()
        registry.job("tidy", recurring.DAILY, reason=recurring.SAFETY)(Counting())
        clock = Clock()
        self.assertTrue(recurring.Runner(lambda: [lower], registry, clock=clock).run_due()[0].ran)
        again = recurring.Runner(lambda: [upper], registry, clock=clock).run_due()[0]
        self.assertEqual((False, "not due"), (again.ran, again.why))
        self.assertEqual("done", recurring.status(upper, registry)[0]["last"]["outcome"])


class ALibraryBehind(unittest.TestCase):
    def test_is_left_alone_not_migrated(self):
        import migration_names
        from tagpup.store import schema
        home = own_home.for_test(self, prefix="jobs_")
        library = Library(home.library("harbour.db"))
        schema.ensure(library.path)
        self.enterContext(migration_names.ahead())   # the code knows a step the library has not had
        registry = recurring.Registry()
        service = Counting()
        registry.job("tidy", recurring.DAILY, reason=recurring.SAFETY)(service)
        outcomes = recurring.Runner(lambda: [library], registry, clock=Clock()).run_due()
        self.assertEqual([(False, "behind")], [(o.ran, o.why) for o in outcomes])
        self.assertEqual([], service.calls)
        self.assertEqual(1, len(schema.pending(library.path)), "running what is due migrated it")


class OneRunAtATime(Base):
    def test_two_runners_racing_for_one_job_run_it_once(self):
        release, started = threading.Event(), threading.Event()
        calls = []

        def slow(library, run):
            calls.append(library.name)
            started.set()
            release.wait(30)
            return Result(changed=1)

        registry = recurring.Registry()
        registry.job("slow", recurring.DAILY, reason=recurring.SAFETY)(slow)
        barrier = threading.Barrier(2)
        answers = queue.Queue()

        def race():
            runner = recurring.Runner(lambda: [self.harbour], registry, clock=self.clock)
            barrier.wait(10)
            answers.put(runner.run_due())

        threads = [threading.Thread(target=race) for _ in range(2)]
        for thread in threads:
            thread.start()
        try:
            loser = answers.get(timeout=30)
            self.assertEqual([(False, "running")], [(o.ran, o.why) for o in loser])
            self.assertTrue(started.wait(30))
        finally:
            release.set()
            for thread in threads:
                thread.join(30)
        winner = answers.get(timeout=5)
        self.assertEqual([True], [o.ran for o in winner])
        self.assertEqual(["harbour"], calls)
        self.assertEqual(["done"], [run.outcome for run in job_runs.runs(self.harbour.path)])

    def _left_by(self, owner):
        conn = db.connect(self.harbour.path)
        try:
            conn.execute("INSERT INTO job_runs (job, library, started, outcome, owner) VALUES"
                         " ('tidy', 'harbour', ?, 'running', ?)", (job_runs.stamp(NOON - HOUR), owner))
            conn.commit()
        finally:
            conn.close()

    def test_a_run_a_process_that_has_ended_left_is_taken_over(self):
        host = socket.gethostname()
        self._left_by("%s:%d:%d" % (host, os.getpid(), processes.started(os.getpid()) - 1))
        self.assertEqual(1, len(self.ran()))
        self.assertEqual(["done", "abandoned"], [run.outcome for run in job_runs.runs(self.harbour.path)])

    def test_whether_an_owner_lives_is_asked_outside_the_write_lock(self):
        # Asking may start tasklist, seconds on a busy machine; the library's writers
        # waited for it (review of phase 8a, 9).
        self._left_by("%s:%d:%d" % (socket.gethostname(), os.getpid(), processes.started(os.getpid()) - 1))
        free = []

        def alive(owner):
            probe = db.connect(self.harbour.path, timeout=0)
            try:
                probe.execute("BEGIN IMMEDIATE")
                probe.rollback()
                free.append(True)
            except Exception:
                free.append(False)
            finally:
                probe.close()
            return False

        with mock.patch.object(job_runs.file_journal, "owner_alive", side_effect=alive):
            self.assertEqual(1, len(self.ran()))
        self.assertEqual([True], free)

    def test_a_run_claimed_between_the_look_and_the_claim_is_left_to_its_owner(self):
        # Liveness is read first; a run that appears after is someone's now.
        real = job_runs.file_journal.owner_alive

        def alive(owner):
            self._left_by("%s:%d:%d" % (socket.gethostname(), os.getppid(), processes.started(os.getppid())))
            return real(owner)

        with mock.patch.object(job_runs.file_journal, "owner_alive", side_effect=alive):
            self._left_by("another-machine:4242:1234567")
            self.assertEqual([(False, "running")], [(o.ran, o.why) for o in self.runner.run_due()])

    def test_a_run_another_machine_holds_is_left_to_it(self):
        self._left_by("another-machine:4242:1234567")
        self.assertEqual([(False, "running")], [(o.ran, o.why) for o in self.runner.run_due()])
        self.assertEqual([], self.service.calls)

    def test_a_run_another_process_holds_is_left_to_it_until_it_ends(self):
        # A real second process claims the job and holds it; killed, its run is taken over.
        code = ("import sys, time; sys.path.insert(0, %r)\n"
                "from tagpup.store import job_runs\n"
                "claim = job_runs.claim(%r, 'tidy', 'harbour', time.time())\n"
                "print(claim.run_id, flush=True)\n"
                "sys.stdin.readline()\n") % (ROOT, self.harbour.path)
        import subprocess
        child = processes.start([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                text=True)
        try:
            self.assertTrue(child.stdout.readline().strip().isdigit(), "the other process claimed nothing")
            self.assertEqual([(False, "running")], [(o.ran, o.why) for o in self.runner.run_due()])
            holder = job_runs.runs(self.harbour.path)[0].owner
            self.assertNotEqual(file_journal.owner(), holder)
        finally:
            processes.kill_tree(child.pid)
            child.wait(30)
            child.stdin.close()
            child.stdout.close()
        self.assertEqual(1, len(self.ran()))
        self.assertEqual(["done", "abandoned"], [run.outcome for run in job_runs.runs(self.harbour.path)])

    def test_a_run_ended_by_another_is_not_ended_again(self):
        claim = job_runs.claim(self.harbour.path, "tidy", "harbour", NOON)
        conn = db.connect(self.harbour.path)
        try:
            conn.execute("UPDATE job_runs SET outcome = 'abandoned' WHERE id = ?", (claim.run_id,))
            conn.commit()
        finally:
            conn.close()
        self.assertFalse(job_runs.finish(self.harbour.path, claim.run_id, job_runs.DONE, NOON + 60))

    def test_only_the_last_runs_are_kept(self):
        with mock.patch.object(job_runs, "KEEP_RUNS", 3):
            for _ in range(5):
                self.ran()
                self.clock.now += DAY
        self.assertEqual(3, len(job_runs.runs(self.harbour.path)))


class TheWebServersThread(Base):
    def test_looks_for_what_is_due_and_stops_cleanly(self):
        thread = self.runner.start(every=0.05, first_after=0)
        wait_until(lambda: self.service.calls, timeout=30, what="a look at what is due")
        self.assertTrue(self.runner.stop(timeout=30))
        self.assertFalse(thread.is_alive())
        self.assertEqual(1, len(self.service.calls), "the fake clock never moved, so it was due once")

    def test_the_launcher_starts_none_under_test_and_stops_it_after_serving(self):
        import tagpup_web
        order = []
        # Not bound: ports bound for real are every process's, and one running this beside it finds them held (#2217).
        with mock.patch.dict(os.environ, {"TAGPUP_WEB_NO_WARMUP": "1"}), \
                mock.patch.object(tagpup_web.web, "bind_all", side_effect=lambda ports, remote=(): []), \
                mock.patch.object(tagpup_web.web, "serve", side_effect=lambda *a, **k: order.append("serve")), \
                mock.patch.object(tagpup_web.logs, "to_file", return_value="(no log file)"), \
                mock.patch.object(recurring.Runner, "start", side_effect=lambda *a, **k: order.append("start")), \
                mock.patch.object(recurring.Runner, "stop", side_effect=lambda *a, **k: order.append("stop")):
            tagpup_web.main(["--tagpup-port", "1"])
            self.assertEqual(["serve"], order, "a runner is made only in a process that runs the jobs")
            del order[:]
            with mock.patch.dict(os.environ, {runtimes.RUN_JOBS: "1"}):
                tagpup_web.main(["--tagpup-port", "1"])
            self.assertEqual(["start", "serve", "stop"], order)


#: A test starting one of the programs that may run the recurring jobs.
STARTS_A_SERVER = re.compile(r"""tagpup_web\.py|The Faces page\.cmd|TagPup\.cmd|["']tagpup\.mcp["']""")
SPAWNS = re.compile(r"processes\.start\(|subprocess\.Popen\(")


class WhetherAProcessRunsThem(unittest.TestCase):
    def test_the_cli_runs_none_before_a_command_and_the_mcp_server_starts_none(self):
        home = own_home.for_test(self, prefix="jobs_")
        path = home.library("harbour.db")
        library_actions.create(path)
        with mock.patch.dict(os.environ, {runtimes.RUN_JOBS: "1"}), \
                mock.patch.object(tagpup_cli.runtimes, "recurring_jobs") as cli_runner:
            answer = CliRunner().invoke(tagpup_cli.cli, ["--db", path, "history"])
        self.assertEqual(0, answer.exit_code, answer.output)
        cli_runner.assert_not_called()
        with mock.patch.dict(os.environ, {runtimes.RUN_JOBS: "1"}), \
                mock.patch.object(server.runtimes, "recurring_jobs") as mcp_runner, \
                mock.patch.object(server.logs, "to_file", return_value="(no log file)"), \
                mock.patch.object(server, "build") as build:
            server.main()
        build.return_value.run.assert_called_once_with("stdio")
        mcp_runner.assert_not_called()

    def test_every_test_that_starts_a_server_tells_it_to_run_no_jobs(self):
        missing = []
        tests = os.path.dirname(os.path.abspath(__file__))
        for name in sorted(os.listdir(tests)):
            if not (name.startswith("test_") and name.endswith(".py")) or name == os.path.basename(__file__):
                continue
            with open(os.path.join(tests, name), encoding="utf-8") as handle:
                source = handle.read()
            if SPAWNS.search(source) and STARTS_A_SERVER.search(source) and "TAGPUP_NO_JOBS" not in source:
                missing.append(name)
        self.assertEqual([], missing, "these start a server without TAGPUP_NO_JOBS=1")

    def test_not_in_a_test_run_unless_asked_and_never_when_told_not_to(self):
        with mock.patch.dict(os.environ):
            os.environ.pop(runtimes.RUN_JOBS, None)
            os.environ.pop(runtimes.NO_JOBS, None)
            self.assertFalse(runtimes.runs_recurring_jobs())
            os.environ[runtimes.RUN_JOBS] = "1"
            self.assertTrue(runtimes.runs_recurring_jobs())
            os.environ[runtimes.NO_JOBS] = "1"
            self.assertFalse(runtimes.runs_recurring_jobs())

    def test_the_home_libraries_are_those_in_the_data_folder(self):
        home = own_home.for_test(self, prefix="jobs_")
        self.assertEqual([], runtimes.home_libraries(), "none is made for a picker's first name")
        made(home, "harbour")
        made(home, "test_cove")
        self.assertEqual(["harbour"], [lib.name for lib in runtimes.home_libraries()])
        self.assertEqual(["test_cove"], [lib.name for lib in runtimes.home_libraries(test_mode=True)])


if __name__ == "__main__":
    unittest.main()
