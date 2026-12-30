"""A tree of TagPup's own past a ceiling is stopped, and says what tripped and why (I59; docs/plans/resource-health.md,
RH6, "What a ceiling stops, and only that" and "A write in flight").

The owner's scenario: a rogue test or job eats the machine's ports overnight while the phone loses its connection
over Tailscale. The owner, 2026-12-20: "When one of TagPup's own processes ... goes past an absolute limit, it is
stopped through tagpup.core.processes.kill_tree, with a record naming what tripped and why ... In production, it stops
the offending job or child, never the server itself or the owner's data mid-write ... only TagPup's own process trees
can be killed, never another program's. It still reports those."

Each layer calls resources.over() alone, with this PC's ceilings.json read at that check, and acts only on its own
trees. The ceilings here are lowered in that file, as the owner would tweak one, and the processes are real.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import types
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WORKSPACE_DIR, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import launcher, resource_records  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.jobs import indexing as indexing_jobs, resource_watch  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.services import indexing as indexing_service, resource_health  # noqa: E402
from tests.test_a_dead_sessions_orphans_are_swept import LAUNCHER, ROOT, SERVER  # noqa: E402
from tests.test_a_test_run_takes_its_turn_and_leaves_nothing import TOOLS, AFictionalCheckout  # noqa: E402
from tests.test_a_test_run_writes_down_what_it_used import RUN_QUICKLY, records_in  # noqa: E402

#: A process that holds ten listening sockets until it is ended, never reading a stop file: an indexer in its
#: embeddings phase, which reads its stop file only at its wait for the card and between its bake's chunks.
HOLDS_TEN = """
import socket, sys, time
held = []
for _ in range(10):
    one = socket.socket()
    one.bind(("127.0.0.1", 0))
    one.listen()
    held.append(one)
print("ready", flush=True)
time.sleep(120)
"""


#: The indexer in its embeddings phase, as the queue runs it (tagpup.services.indexing.index_folder starts
#: `tagpup_cli.py` in its code folder): ten sockets held, a line printed every tenth of a second, its stop file never
#: read.
INDEXER_HOLDING_TEN = """
import socket, time
held = []
for _ in range(10):
    one = socket.socket()
    one.bind(("127.0.0.1", 0))
    one.listen()
    held.append(one)
for n in range(1200):
    print("Reading photo %d of 1200" % n, flush=True)
    time.sleep(0.1)
"""


def holding_ten(**how):
    """A real child of this process (the server, in these tests) holding ten sockets, once it holds them."""
    child = processes.start([sys.executable, "-c", HOLDS_TEN], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, **how)
    assert child.stdout.readline().strip() == b"ready"
    return child


def owner_lowers(changed):
    """This PC's ceilings.json, in the test home's records' folder, as the owner would tweak a ceiling."""
    where = resource_records.folder()
    os.makedirs(where, exist_ok=True)
    with open(os.path.join(where, resources.CEILINGS_FILE), "w", encoding="utf-8") as handle:
        json.dump(changed, handle)


def written(kind):
    """The records of `kind` in the test home's records' folder, oldest first."""
    return [r for r in reversed(resource_records.read()["records"]) if r["kind"] == kind]

#: A test file that opens twenty listening sockets and holds them: a rogue eating the machine's ports.
EATS_PORTS = """
import socket
import time
import unittest


class EatsPorts(unittest.TestCase):
    def test_it(self):
        held = []
        for _ in range(20):
            one = socket.socket()
            one.bind(("127.0.0.1", 0))
            one.listen()
            held.append(one)
        time.sleep(60)
"""

#: A test file of a second's work: its lane goes on beside the rogue's.
QUIET = """
import time
import unittest


class Quiet(unittest.TestCase):
    def test_it(self):
        time.sleep(1)
"""


class ATestFileEatsTheMachinesPorts(unittest.TestCase):
    def test_it_is_ended_past_the_lowered_ceiling_and_fails_naming_the_limit_its_value_and_its_ceiling(self):
        """The owner lowered tcp_held to 5 for the test layer in this PC's ceilings.json. A file opening twenty sockets
        is ended at the next look with everything it started, long before its 60 s; it fails naming tcp_held, the
        value and the ceiling from the file; a `kill` record says the same; the quiet file in the other lane passes."""
        checkout = AFictionalCheckout(self, {"test_fictional_eats_ports.py": EATS_PORTS,
                                             "test_fictional_quiet.py": QUIET})
        checkout.ceilings({"tcp_held": {"test": 5}})
        began = time.monotonic()
        run = processes.start([sys.executable, "-c", RUN_QUICKLY, TOOLS, checkout.root, "--no-retry", "--jobs", "2",
                               "test_fictional_eats_ports", "test_fictional_quiet"], env=checkout.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace")
        self.addCleanup(processes.kill_tree, run.pid)
        output = run.communicate(timeout=180)[0]
        self.assertEqual(1, run.returncode, output)
        self.assertLess(time.monotonic() - began, 50, "ended at a look, not at its own end: " + output)
        self.assertIn("FAILED  test_fictional_eats_ports", output)
        self.assertNotIn("FAILED  test_fictional_quiet", output)
        said = re.search(r"\[run_tests\] past a ceiling of the test layer: tcp_held (\d+), past its ceiling of 5 "
                         r"\(this PC's ceilings.json\): ended it and every process it started", output)
        self.assertIsNotNone(said, output)
        self.assertGreaterEqual(int(said.group(1)), 5)

        kills = [r for r in records_in(checkout.resources) if r["kind"] == "kill"]
        self.assertEqual(1, len(kills), kills)
        kill = kills[0]
        self.assertEqual(("tests.test_fictional_eats_ports", "tcp_held", 5, "file", False),
                         (kill["tree"]["what"], kill["limit"], kill["ceiling"], kill["from"],
                          kill["asked_to_stop_first"]))
        self.assertGreaterEqual(kill["value"], 5)
        self.assertIn(kill["tree"]["pid"], kill["ended"])
        self.assertTrue(any(line.startswith("  stopped: tests.test_fictional_eats_ports: past a ceiling")
                            for line in output.splitlines()), output)


class AFileRunsPastItsWallTime(unittest.TestCase):
    def test_it_is_ended_and_fails_naming_its_seconds_whatever_the_clock_read(self):
        """GitHub's full run of 2026-12-30: the installer test's wait ended at its 600 s, the clock read 597-599 (a
        wait on Windows can return before the time it was given), so nothing was past: the stop said "past a ceiling
        of the test layer: : ended it", and its record took the first of an empty list and ended the whole run, with
        no log written (#6184). The clock here reads no time at all."""
        import run_tests
        clock = types.SimpleNamespace(time=lambda: 1000.0, monotonic=time.monotonic, sleep=time.sleep)
        with mock.patch.object(run_tests, "ceilings", return_value={("seconds", resources.TEST): 1}), \
                mock.patch.object(run_tests, "time", clock):
            code, output, _seconds = run_tests.run_file([sys.executable, "-c", "import time; time.sleep(60)"],
                                                        dict(os.environ))
        self.assertEqual(1, code, output)
        self.assertIn("[run_tests] past a ceiling of the test layer: seconds 1, past its ceiling of 1", output)


@unittest.skipUnless(os.name == "nt", "the server's tree is read from Windows' process table")
class AServersChildGoesPastACeiling(unittest.TestCase):
    """This test process is the server: its watch (tagpup.jobs.resource_watch) over its own real children, with the
    owner's tcp_held lowered to 5 for the production layer. The card is stood in for (no TagPup work on it)."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="ceilings_")
        self.addCleanup(own_home.end_processes, self.home.root)
        owner_lowers({"tcp_held": {"prod": 5}})

    def watch(self, ask_to_stop):
        watch = resource_watch.Watch(
            resource_records.Writer(resources.PROD, "8090"), ports=[], work=list, ask_to_stop=ask_to_stop,
            card_use=lambda: {"used_mb": None, "total_mb": None, "on_card": None, "reserved_mb": None,
                              "holds_turn": False, "holder": None, "said": "No card in this test."},
            card_holder=lambda: None, card_turns=gpu.listen, tick_seconds=0.05, sample_seconds=0.3, ask_seconds=1.5)
        self.addCleanup(watch.stop, 5)
        return watch

    def ended(self, child):
        self.addCleanup(lambda: child.poll() is None and processes.kill_tree(child.pid))
        return child

    def test_an_index_child_is_asked_to_stop_as_cancel_asks_and_ended_when_it_runs_on(self):
        """The index queue's run starts its indexer as the server does (tagpup.services.indexing.index_folder), one that
        holds ten sockets, prints its progress and never reads its stop file. The watch asks its queue
        (IndexQueue.ask_to_stop: the stop file Cancel writes), gives it its time, then ends it with its tree; the `kill`
        says it was asked first. Through that time its status says it is stopping, whatever the indexer prints; the
        run ends failed, saying a ceiling stopped it, not an exit code. The queue takes work again."""
        queue = indexing_jobs.IndexQueue()
        folder = os.path.join(self.home.root, "shoot")
        os.makedirs(folder)
        code = os.path.join(self.home.root, "code")
        os.makedirs(code)
        with open(os.path.join(code, "tagpup_cli.py"), "w", encoding="utf-8") as handle:
            handle.write(INDEXER_HOLDING_TEN)
        library = types.SimpleNamespace(path=os.path.join(self.home.root, "fictional.db"), name="fictional")
        reports = []

        def index(folders, report):
            reports.append(report)
            return indexing_service.index_folder(library, folders, code, report)

        queue.start([folder], index)
        report = wait_until(lambda: reports and reports[0].child and reports[0], what="the indexer's start")
        child = report.child
        self.addCleanup(lambda: processes.started(child) is not None and processes.kill_tree(child))
        wait_until(lambda: "Reading photo" in report.status["message"], what="the indexer's progress")
        asked, told = [], []

        def ask_to_stop(pid):
            asked.append((pid, time.monotonic()))
            answer = queue.ask_to_stop(pid)
            told.append(report.stop_file is not None and os.path.exists(report.stop_file))
            return answer

        began = time.monotonic()
        self.watch(ask_to_stop).start()
        wait_until(lambda: asked, timeout=30, what="the ask")
        time.sleep(0.5)   # wait: five of the indexer's lines go by inside its 1.5 s; none is a state to wait for
        self.assertEqual("Stopping: the indexer went past a resource ceiling...", report.status["message"])
        kill = wait_until(lambda: written(resource_records.KILL), timeout=30, what="the index child's kill")[0]
        self.assertEqual([child], [pid for pid, _at in asked], "asked once, by its own pid")
        self.assertEqual([True], told, "told the way Cancel tells: its stop file")
        self.assertEqual((child, "python", "tcp_held", 5, "file", True),
                         (kill["tree"]["pid"], kill["tree"]["what"], kill["limit"], kill["ceiling"], kill["from"],
                          kill["asked_to_stop_first"]))
        self.assertGreaterEqual(kill["value"], 10)
        self.assertIn(child, kill["ended"])
        self.assertIn("a child of the server, went past a ceiling: tcp_held %d, past its ceiling of 5 (this PC's "
                      "ceilings.json). Asked to stop the way its own Cancel asks, it still ran 1 s on" % kill["value"],
                      kill["said"])
        self.assertGreaterEqual(time.monotonic() - asked[0][1], 1.4, "given its time before it was ended")
        self.assertLess(time.monotonic() - began, 30)
        wait_until(lambda: report.status["status"] != "running", what="the queue's run to end")
        self.assertEqual(("failed", indexing_service.STOPPED_PAST_A_CEILING),
                         (report.status["status"], report.status["message"]), "its row's note is this sentence")
        self.assertIsNone(processes.started(child))

    def test_an_ffmpeg_is_ended_at_once_and_the_server_itself_is_only_recorded(self):
        """A child no queue knows (an ffmpeg has no Cancel) is ended at once. The server itself past the same ceiling
        is a `near` record saying it is past it, never ended; its warning in Needs you never says TagPup stops it."""
        ffmpeg = self.ended(holding_ten(what="ffmpeg"))
        own = [socket.socket() for _ in range(10)]   # the server's own sockets, past the same ceiling
        for one in own:
            one.bind(("127.0.0.1", 0))
            one.listen()
            self.addCleanup(one.close)
        self.watch(lambda pid: False).start()
        kill = wait_until(lambda: written(resource_records.KILL), timeout=30, what="the ffmpeg's kill")[0]
        self.assertEqual((ffmpeg.pid, "ffmpeg", False), (kill["tree"]["pid"], kill["tree"]["what"],
                                                         kill["asked_to_stop_first"]))
        self.assertIn(". It has no Cancel: ended at once with its tree", kill["said"])
        ffmpeg.wait(timeout=30)
        near = wait_until(lambda: {r["tree"]["pid"]: r for r in written(resource_records.NEAR) if r["past"]},
                          what="the server's own near")
        self.assertIn("The server's own process: tcp_held ", near[os.getpid()]["said"])
        self.assertIn("TagPup never stops the server itself", near[os.getpid()]["said"])
        shown, = [each for each in resource_health.warnings()["warnings"]
                  if each["kind"] == resource_records.NEAR and "server" in each["subject"]
                  and each["sentence"].startswith("The server's own process: tcp_held")]
        self.assertNotIn("TagPup stops it", shown["next_step"], "the sentence says it is never stopped")
        self.assertIn("TagPup does not stop", shown["next_step"])
        time.sleep(1)   # wait: three more looks, for a second kill that must not come: an absence has no event
        self.assertEqual([ffmpeg.pid], [r["tree"]["pid"] for r in written(resource_records.KILL)], "one kill only")

    def test_a_pid_given_to_another_process_since_the_judgment_is_never_ended(self):
        """Windows reuses an id soon: the child judged has ended, and its id is now a process of someone else's."""
        with mock.patch.object(processes, "kill_tree") as kill_tree:
            self.assertIsNone(resource_watch.end_tree({"pid": os.getpid(), "started": 1}))
        kill_tree.assert_not_called()


class AnIdWindowsReusedLeadsToNoStranger(unittest.TestCase):
    """The process table as Windows gives it, stood in for. A process whose parent ended keeps that parent's id (26 on
    the owner's PC carried one, 2026-12-20), and Windows gives the id to a new process soon: here the server's index
    child. The child's tree is what it started, judged and ended; the owner's program under the old id is neither."""

    #: The index child 500 and its interpreter 501, started after it (the venv's python.exe is a launcher); 600, the
    #: owner's program, started long before, its parent an earlier holder of the id 500, and 601 under it.
    TABLE = {100: (4, "python.exe"), 500: (100, "python.exe"), 501: (500, "python.exe"), 600: (500, "photoshop.exe"),
             601: (600, "photoshop.exe")}
    STARTED = {100: 4000, 500: 5000, 501: 5001, 600: 10, 601: 20}

    def test_the_childs_tree_holds_only_what_it_started(self):
        with mock.patch.object(processes, "started", side_effect=self.STARTED.get):
            self.assertEqual([500, 501], resources.tree_of(500, self.TABLE), "600 started before 500: not its child")
            self.assertEqual([100, 500, 501], resources.tree_of(100, self.TABLE), "the server's tree, the same rule")

    def test_ending_the_child_ends_what_it_started_and_never_the_owners_program(self):
        """Windows' own tree kill walks the parents' ids, which would lead from 500 into 600: the ids ended are the tree's."""
        with mock.patch.object(processes, "process_table", return_value=self.TABLE), \
                mock.patch.object(processes, "started", side_effect=self.STARTED.get), \
                mock.patch.object(processes, "kill_tree") as kill_tree:
            resource_watch.end_tree({"pid": 500, "started": 5000})
        kill_tree.assert_called_once_with(500, tree=[500, 501])


@unittest.skipUnless(os.name == "nt", "the sweep reads Windows' process table")
class ADeadSessionsLoopAndALaunchedServerAreSwept(unittest.TestCase):
    """A launcher starts a repo-run server and a shell loop under the checkout, each to outlive it, and exits: both are
    orphans. The owner lowered the development layer's hour to a second."""

    def setUp(self):
        self.home = own_home.for_test(self, prefix="ceilings_sweep_")
        self.addCleanup(own_home.end_processes, self.home.root)
        self.checkout = os.path.join(self.home.root, "checkout")
        os.makedirs(self.checkout)
        with open(os.path.join(self.checkout, "serve.py"), "w", encoding="utf-8") as handle:
            handle.write(SERVER % ROOT)
        launch = os.path.join(self.home.root, "launch.py")
        with open(launch, "w", encoding="utf-8") as handle:
            handle.write(LAUNCHER % ROOT)
        ready = os.path.join(self.home.root, "ready.json")
        processes.start([sys.executable, launch, self.checkout, ready]).wait(timeout=60)
        with open(ready, encoding="utf-8") as handle:
            self.started = json.load(handle)
        self.addCleanup(lambda: [processes.kill_tree(pid) for pid in self.started.values()
                                 if processes.started(pid) is not None])
        wait_until(lambda: launcher.running(), what="the fake server's record in the registry")

    def test_the_shell_past_its_hour_is_ended_and_the_server_whose_launcher_is_gone_survives(self):
        """Kept by nothing -- not even the registry -- the server, a python, is recorded and left running; the shell
        loop past its lowered hour is ended with its tree and a `kill` naming the limit."""
        owner_lowers({"seconds": {"dev": 1}})
        time.sleep(1.5)   # wait: the loop ages past the lowered one-second hour; its age is the clock's
        found = resource_watch.sweep(self.checkout, {}, resource_records.Writer(resources.DEV, "sweep"))
        self.assertIn(self.started["shell"], found["ended"], found)
        self.assertNotIn(self.started["server"], found["ended"])
        wait_until(lambda: processes.started(self.started["shell"]) is None, what="the shell ended")
        self.assertIsNotNone(processes.started(self.started["server"]), "the repo-run server survives the sweep")
        records = list(reversed(resource_records.read()["records"]))
        kill, = [r for r in records if r["kind"] == resource_records.KILL]
        self.assertEqual((self.started["shell"], "seconds", 1, "file", False),
                         (kill["tree"]["pid"], kill["limit"], kill["ceiling"], kill["from"], kill["asked_to_stop_first"]))
        self.assertIn("An orphan shell (cmd) under the checkout", kill["said"])
        server, = [r for r in records if r["kind"] == resource_records.CHILD and r["tree"]["pid"] == self.started["server"]]
        self.assertEqual(resources.OTHER, server["class"])

    def test_at_the_default_hour_a_new_loop_is_recorded_and_left(self):
        found = resource_watch.sweep(self.checkout, {}, resource_records.Writer(resources.DEV, "sweep"))
        self.assertEqual([], found["ended"])
        self.assertIsNotNone(processes.started(self.started["shell"]))


class EveryCheckReadsThisPCsCeilings(unittest.TestCase):
    def test_every_call_of_over_in_the_product_and_the_tools_passes_this_pcs_ceilings(self):
        """A check that read only the defaults would ignore the owner's ceilings.json (the plan's RH6 guard)."""
        found = []
        for top in ("tagpup", "tools"):
            for folder, _dirs, names in os.walk(os.path.join(WORKSPACE_DIR, top)):
                for name in names:
                    if name.endswith(".py"):
                        with open(os.path.join(folder, name), encoding="utf-8") as handle:
                            text = handle.read()
                        for match in re.finditer(r"resources\.over\((?!\))", text):   # not "over()" in prose
                            depth, end = 1, match.end()
                            while depth:
                                depth += {"(": 1, ")": -1}.get(text[end], 0)
                                end += 1
                            found.append((name, "changed=" in text[match.end():end]))
        # Four: a file past its wall time is told the ceiling its wait used, read by wall_time from in_force with this
        # PC's ceilings, not asked of over() again (#6184).
        self.assertGreaterEqual(len(found), 4, found)
        self.assertEqual([], [name for name, passes in found if not passes])


if __name__ == "__main__":
    unittest.main()
