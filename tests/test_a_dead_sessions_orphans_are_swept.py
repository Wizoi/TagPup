"""A development session's orphans swept and classed, and the watcher that leaves nothing running (I53).

docs/plans/resource-health.md, RH3. A Claude session that died left four `until ...; do sleep N; done` loops polling
for two days (2026-12-20); a repo-run server, which the launcher starts and leaves, lives for days with no parent too.
The sweep names both, from Windows' process table: the loop a shell (what RH6's ceiling may end), the server other and
kept (the servers registry names it; the venv's python.exe is a launcher, so the registry may name the child of the
orphan). A parent id since reused by a later process is not a parent; a worktree list that fails says so and looks
under the checkout alone; a process table that cannot be read is said, never an empty list.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import watch_resources  # noqa: E402

from tagpup import launcher, resource_records  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402

#: The fake checkout's server, serve.py: it says where it answers, as the real one does once bound, then waits to be
#: ended. It starts no jobs, so it is not named as the real one is (tests/test_recurring_jobs.py reads that name).
SERVER = """import sys, time
sys.path.insert(0, %r)
from tagpup import launcher
launcher.say_where({"tagpup": 1}, "test", "token")
time.sleep(120)
"""

#: The launcher: starts the server and a shell loop polling under the checkout, each to outlive it, and exits.
LAUNCHER = """import json, sys
sys.path.insert(0, %r)
from tagpup.core import processes
checkout, ready = sys.argv[1], sys.argv[2]
server = processes.start([sys.executable, checkout + "\\\\serve.py"], own_group=True)
shell = processes.start(["cmd.exe", "/d", "/c", "cd /d " + checkout + " && for /l %%i in (0,0,1) do ping -n 2 127.0.0.1 >nul"],
                        own_group=True)
with open(ready, "w") as handle:
    json.dump({"server": server.pid, "shell": shell.pid}, handle)
"""


def filetime(seconds_ago):
    """processes.started()'s answer for a process started `seconds_ago`."""
    return int((time.time() - seconds_ago) * 1e7) + 116444736000000000


@unittest.skipUnless(os.name == "nt", "the sweep reads Windows' process table")
class ASessionDiesLeavingALoopAndTheLauncherLeavesAServer(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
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
        wait_until(lambda: launcher.running(), what="the fake server's record in the registry")

    def test_the_loop_is_a_shell_and_the_server_is_other_and_kept(self):
        said = []
        self.assertEqual(0, watch_resources.sweep(self.checkout, say=said.append))
        records = resource_records.read()["records"]
        children = {record["tree"]["pid"]: record for record in records if record["kind"] == resource_records.CHILD}
        self.assertEqual({self.started["shell"]}, set(children), "the live server is counted, not written: " + str(said))
        shell = children[self.started["shell"]]
        self.assertEqual((resources.SHELL, "cmd", None, resources.CHECKOUT),
                         (shell["class"], shell["tree"]["what"], shell["kept"], shell["under"]))
        swept = [record for record in records if record["kind"] == resource_records.SAMPLE]
        self.assertEqual((1, 1), (swept[0]["children"], swept[0]["kept"]), "the server kept, said in the printed lines")
        self.assertTrue(any("a server of the registry" in line for line in said), said)
        self.assertIn("The worktrees could not be listed", swept[0]["said"], "not a git checkout: said, and looked under")
        self.assertNotIn(self.checkout.lower().replace("\\", "/"), json.dumps(records).lower().replace("\\\\", "/"),
                         "no folder in a record")

    def test_the_watcher_samples_the_server_and_leaves_nothing_running(self):
        out = os.path.join(self.home.root, "watch.jsonl")
        taken = watch_resources.watch(1, server=True, out=out, say=lambda line: None)
        self.assertEqual([], processes.started_here(), "every look it started has ended")
        with open(out, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle]
        self.assertEqual(taken, lines)
        self.assertEqual([1], [server["ports"] for server in lines[0]["servers"]][0])
        self.assertIn(lines[0]["run_lock_held"], (True, False, None))
        self.assertIsNotNone(lines[0]["system"], lines[0]["tagpup"]["said"])
        self.assertTrue(any(line.startswith("Card") for line in watch_resources.summary(taken)))


class TheWatcherReadsTheRunsRecord(unittest.TestCase):
    """tools/watch_resources.py asks run_tests.HOLDER, the record a run writes beside its lock, never the lock."""

    def test_a_record_of_a_running_process_is_a_held_lock_and_none_is_not(self):
        folder = tempfile.mkdtemp(prefix="tagpup_holder_")
        self.addCleanup(shutil.rmtree, folder, True)
        record = os.path.join(folder, "run.holder.json")
        with mock.patch.object(watch_resources.run_tests, "HOLDER", record):
            self.assertIs(False, watch_resources.run_lock_held(), "no run yet: no record")
            with open(record, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "started": processes.started(os.getpid())}, handle)
            self.assertIs(True, watch_resources.run_lock_held())
            with open(record, "w", encoding="utf-8") as handle:
                handle.write('{"pid": ')
            self.assertIsNone(watch_resources.run_lock_held(), "a record mid-write is not read")


class HowTheSweepFails(unittest.TestCase):
    """The process table and the command lines as Windows gives them, stood in for."""

    CHECKOUT = "C:\\work\\Harbour"

    def sweep(self, table, lines, started):
        with mock.patch.object(processes, "process_table", return_value=table), \
                mock.patch.object(processes, "command_lines", return_value=lines), \
                mock.patch.object(processes, "started", side_effect=lambda pid: started.get(pid)), \
                mock.patch.object(processes, "output", side_effect=processes.NoAnswer("git failed (exit 128).")):
            return resources.orphans(self.CHECKOUT)

    def test_a_parent_id_another_process_took_since_is_not_its_parent(self):
        table = {10: (20, "bash.exe"), 20: (1, "explorer.exe"), 30: (40, "bash.exe"), 40: (1, "node.exe"),
                 50: (99, "python.exe")}
        lines = {10: "bash -c 'cd C:/work/Harbour && until [ -f done ]; do sleep 5; done'",
                 30: "bash -c 'cd /c/work/Harbour && sleep 5'", 20: "explorer.exe", 40: "node.exe",
                 50: "python C:\\work\\Harbour-public\\serve.py"}
        started = {10: filetime(7200), 20: filetime(60), 30: filetime(7200), 40: filetime(9000), 50: filetime(10)}
        found = self.sweep(table, lines, started)
        self.assertEqual([10], [orphan["tree"]["pid"] for orphan in found["orphans"]],
                         "20 started after 10: not its parent; 40 before 30: its parent; Harbour-public is not Harbour")
        self.assertEqual((resources.SHELL, "bash", resources.CHECKOUT), (
            found["orphans"][0]["class"], found["orphans"][0]["tree"]["what"], found["orphans"][0]["under"]))
        self.assertGreaterEqual(found["orphans"][0]["seconds"], 7200)
        self.assertIn("only the checkout was looked for", found["said"])

    def test_a_background_index_under_a_dead_shell_is_not_a_shell_to_end(self):
        table = {10: (99, "cmd.exe"), 11: (10, "python.exe"), 12: (11, "python.exe"), 20: (99, "bash.exe"),
                 21: (20, "sleep.exe")}
        lines = {10: "cmd /c cd C:/work/Harbour && python tagpup_cli.py index", 20: "bash -c 'cd C:/work/Harbour; sleep 9'"}
        started = {10: filetime(7200), 11: filetime(7200), 12: filetime(7200), 20: filetime(60), 21: filetime(60)}
        found = self.sweep(table, lines, started)
        self.assertEqual({10: resources.OTHER, 20: resources.SHELL},
                         {orphan["tree"]["pid"]: orphan["class"] for orphan in found["orphans"]})
        self.assertIn("a program other than a shell", found["orphans"][0]["said"])

    def test_a_loop_bounded_by_timeout_is_bounded_never_a_shell_to_end(self):
        table = {10: (99, "timeout.exe"), 20: (98, "bash.exe"), 30: (98, "timeout.exe"), 40: (97, "bash.exe")}
        lines = {10: "timeout 590 bash -c 'cd C:/work/Harbour; sleep 9'", 20: "bash -c 'cd C:/work/Harbour; sleep 9'",
                 40: "bash -c 'cd C:/work/Harbour; sleep 9'"}
        started = {10: filetime(300), 20: filetime(300), 30: filetime(300), 40: filetime(300)}
        found = self.sweep(table, lines, started)
        self.assertEqual({10: resources.BOUNDED, 20: resources.BOUNDED, 40: resources.SHELL},
                         {orphan["tree"]["pid"]: orphan["class"] for orphan in found["orphans"]},
                         "20 shares its gone parent with a live timeout (the stub's fork); 40 has none")

    def test_the_watcher_is_not_among_the_processes_it_measures(self):
        me = os.getpid()
        table = {5: (1, "python.exe"), me: (5, "python.exe"), me + 1: (me, "netstat.exe"), 7: (1, "python.exe")}
        started = {5: filetime(60), me: filetime(50), me + 1: filetime(40), 7: filetime(60)}   # each after its parent
        with mock.patch.object(processes, "started", side_effect=started.get):
            self.assertEqual({5, me, me + 1}, watch_resources._measurer(table))

    def test_a_loop_polling_the_projects_scratch_folder_is_found(self):
        scratch = os.path.join(tempfile.gettempdir(), "claude", "C--work-Harbour", "session", "scratchpad")
        found = self.sweep({10: (20, "sleep.exe")}, {10: "sleep 30 # " + scratch.replace("\\", "/")},
                           {10: filetime(60)})
        self.assertEqual([(resources.SHELL, resources.SCRATCH)],
                         [(orphan["class"], orphan["under"]) for orphan in found["orphans"]])

    def test_a_process_table_that_cannot_be_read_is_said_never_an_empty_list(self):
        home = own_home.for_test(self)
        with mock.patch.object(processes, "process_table", return_value=None):
            self.assertEqual(1, watch_resources.sweep(self.CHECKOUT, say=lambda line: None))
        records = resource_records.read(os.path.join(home.root, "resources"))["records"]
        self.assertEqual([(resource_records.SAMPLE, None)], [(record["kind"], record["children"]) for record in records])
        self.assertIn("could not be read", records[0]["said"])

    def test_a_sample_that_runs_past_the_next_ones_time_skips_it_and_says_so(self):
        def slow(looked_for, server, late=0):
            time.sleep(0.12)
            return {"late": late}
        with mock.patch.object(watch_resources, "INTERVAL", 0.05), mock.patch.object(watch_resources, "sample", slow):
            taken = watch_resources.watch(0.3, say=lambda line: None)
        self.assertEqual(0, taken[0]["late"])
        self.assertLessEqual(len(taken), 3, "not six samples: the late ones are skipped")
        self.assertTrue(all(found["late"] >= 1 for found in taken[1:]), taken)


if __name__ == "__main__":
    unittest.main()
