"""A test run writes down what it used, and what a file left running (I24; docs/plans/resource-health.md, RH2).

The owner, 2026-12-20: every layer writes down what it used -- sockets by state, UDP and TIME_WAIT, child processes,
handles, the card, the ports it listened on -- so that a leak can be found and fixed afterwards. Tcpip port exhaustion
was in the System log a dozen times in twelve days, once three seconds before a test run's log was made, and nothing
said whose sockets they were. The scenarios: two lanes at once, one file starting a server and leaving it listening,
the other clean (its tests/own_home.py reaper, meant to outlive it, left as always); and a run on a box where netstat
fails and the card cannot be asked, as GitHub's runner has no nvidia-smi: the files run on, each look says why.
"""
import contextlib
import datetime
import io
import os
import subprocess
import sys
import tempfile
import shutil
import threading
import types
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WORKSPACE_DIR, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import run_tests  # noqa: E402
import waiting  # noqa: E402
from tagpup import resource_records  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tests.test_a_test_run_takes_its_turn_and_leaves_nothing import RUN, TOOLS, AFictionalCheckout  # noqa: E402

#: The runner as the program runs it, looking each half second and waiting 3 s for what the files left.
RUN_QUICKLY = RUN.replace('print("run_tests %d"', 'run_tests.SAMPLE_EVERY, run_tests.LEFT_WITHIN = 0.5, 3\n'
                                                  'print("run_tests %d"')

#: A test file that starts a server -- a child listening on a port of the machine's choosing, its output elsewhere --
#: and passes, leaving it running: "server <its id> <its port>" in FICTIONAL_PIDS.
LEAVES_A_SERVER = """
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.environ["TAGPUP_REAL_CHECKOUT"])
from tagpup.core import processes

SERVER = (
    "import os, socket, sys, time\\n"
    "s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen()\\n"
    "open(sys.argv[1], 'a').write('server %d %d\\\\n' % (os.getpid(), s.getsockname()[1]))\\n"
    "time.sleep(600)\\n")


class LeavesAServer(unittest.TestCase):
    def test_it(self):
        processes.start([sys.executable, "-c", SERVER, os.environ["FICTIONAL_PIDS"]], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pids, deadline = os.environ["FICTIONAL_PIDS"], time.monotonic() + 30
        while not (os.path.exists(pids) and "server" in open(pids).read()):
            self.assertLess(time.monotonic(), deadline, "the server never listened")
            time.sleep(0.05)
        time.sleep(2)   # a sample or more sees it listening
"""

#: A test file that leaves nothing of its own: a home of its own (its reaper outlives it, as it is meant to) and a
#: second or two of work.
CLEAN = """
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.environ["TAGPUP_REAL_CHECKOUT"], "tests"))
sys.path.insert(0, os.environ["TAGPUP_REAL_CHECKOUT"])
import own_home


class Clean(unittest.TestCase):
    def test_it(self):
        own_home.for_test(self)
        time.sleep(1.5)
"""


def records_in(folder):
    """Every record of the folder, oldest first."""
    return list(reversed(resource_records.read(folder)["records"]))


class TwoLanesOneLeavesAServer(unittest.TestCase):
    def test_the_file_and_its_port_are_recorded_as_a_leak_and_the_clean_file_records_none(self):
        """Two lanes at once, each file's record its own. The file that left a server listening is a `leak` naming it,
        the server's process and its port, at its end, and fails saying so (RH6); what is still running 3 s after the
        last file is the run's `leak`; the clean file's reaper is no leak, and it passes. Its report ends with the
        resource lines, which is what GitHub's log keeps; the run's job ends the server with it."""
        checkout = AFictionalCheckout(self, {"test_fictional_leaves_a_server.py": LEAVES_A_SERVER,
                                             "test_fictional_clean.py": CLEAN})
        run = processes.start([sys.executable, "-c", RUN_QUICKLY, TOOLS, checkout.root, "--no-retry", "--jobs", "2",
                               "test_fictional_leaves_a_server", "test_fictional_clean"], env=checkout.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace")
        self.addCleanup(processes.kill_tree, run.pid)
        output = run.communicate(timeout=180)[0]
        self.assertEqual(1, run.returncode, output)
        self.assertIn("FAILED  test_fictional_leaves_a_server", output)
        self.assertNotIn("FAILED  test_fictional_clean", output)
        self.assertIn("[run_tests] failed: tests.test_fictional_leaves_a_server ended (code 0) leaving", output)
        (_word, server, port), = [line.split() for line in checkout.lines(checkout.pids)]
        server, port = int(server), int(port)
        waiting.wait_until(lambda: processes.started(server) is None, timeout=30, what="the server ended with the run")

        records = records_in(checkout.resources)
        self.assertEqual(["start"], [r["kind"] for r in records[:1]], records[:1])
        self.assertEqual(checkout.root, records[0]["checkout"])
        self.assertIsNotNone(records[0]["system"], "the machine's totals at the start")
        self.assertEqual("end", records[-1]["kind"], "the run's end, last")
        self.assertEqual(2, records[-1]["leaks"], [r for r in records if r["kind"] == "leak"])
        samples = [r for r in records if r["kind"] == "sample"]
        self.assertTrue(samples, "a look each half second")
        for name in ("tcp", "time_wait", "udp", "listening", "children", "handles", "private_mb", "system", "gpu"):
            self.assertIn(name, samples[0])

        leaks = [r for r in records if r["kind"] == "leak"]
        mine = [r for r in leaks if r["tree"]["what"] == "tests.test_fictional_leaves_a_server"]
        self.assertEqual(1, len(mine), leaks)
        self.assertIn(server, mine[0]["left"])
        self.assertEqual([port], mine[0]["listening"])
        self.assertIn("tests.test_fictional_leaves_a_server ended (code 0) leaving", mine[0]["said"])
        self.assertEqual([], [r for r in leaks if r["tree"]["what"] == "tests.test_fictional_clean"],
                         "its reaper, meant to outlive it, is no leak")
        at_the_end = [r for r in leaks if r["tree"]["what"] == "run"]
        self.assertEqual(1, len(at_the_end), leaks)
        self.assertIn(server, at_the_end[0]["left"])
        self.assertIn(port, at_the_end[0]["listening"])

        ends = {r["tree"]["what"]: r for r in records if r["kind"] == "end" and r["tree"]["what"] != "run"}
        self.assertEqual({"tests.test_fictional_leaves_a_server", "tests.test_fictional_clean"}, set(ends))
        self.assertEqual(0, ends["tests.test_fictional_clean"]["left"])
        self.assertIn(port, ends["tests.test_fictional_leaves_a_server"]["listening"])
        self.assertEqual(0, ends["tests.test_fictional_clean"]["code"])

        lines = output.rstrip().splitlines()
        resource_lines = lines[[i for i, line in enumerate(lines) if line.startswith("Resources (")][-1]:]
        self.assertIn("  left behind: 2 leak(s)", resource_lines)
        self.assertTrue(any("tests.test_fictional_leaves_a_server" in line and str(port) in line
                            for line in resource_lines if line.startswith("  leak: ")), resource_lines)
        self.assertTrue(any(line.startswith("  the run's processes at most: tcp_held") for line in resource_lines),
                        resource_lines)


class LooksFailOnABusyBox(unittest.TestCase):
    def test_the_file_runs_on_and_each_look_says_why(self):
        """netstat raising once, then failing, and no nvidia-smi (GitHub's runner): every look is a sample saying what
        it could not see, the card's figures None -- never a zero -- and the file passes as it would."""
        checkout = AFictionalCheckout(self, {"test_fictional_clean.py": CLEAN})
        checkout.patch_runner(self)
        folder = tempfile.mkdtemp(prefix="tagpup_records_")
        self.addCleanup(shutil.rmtree, folder, True)
        answers = iter([RuntimeError("netstat's pipe broke")] * 2)   # the run's start, then its first look

        def sockets():
            for answer in answers:
                raise answer
            return {"failed": "netstat did not answer in 20 s and was ended."}

        recording = run_tests.Recording(resource_records.Writer(resources.TEST, "run", where=folder))
        with mock.patch.object(run_tests, "SAMPLE_EVERY", 0.2), mock.patch.object(resources, "sockets", sockets), \
                mock.patch.object(gpu, "CARD_MEMORY", ["tagpup-no-such-tool"]), \
                mock.patch.dict(run_tests.RECORDING, {"run": recording}), contextlib.redirect_stdout(io.StringIO()):
            recording.begin()
            (_module, passed, ran, _seconds, output), = run_tests.run(["test_fictional_clean"], 1)
            recording.stop()
            lines = recording.finish()
        self.assertEqual((True, 1), (passed, ran), output)
        records = records_in(folder)
        self.assertEqual("start", records[0]["kind"])
        self.assertIn("The look failed: RuntimeError: netstat's pipe broke", records[0]["said"])
        samples = [r for r in records if r["kind"] == "sample"]
        self.assertIn("The look failed: RuntimeError: netstat's pipe broke", samples[0]["said"])
        later = samples[1]
        self.assertIn("netstat did not answer", later["said"])
        self.assertEqual((None, None), (later["tcp"], later["listening"]), "not looked at, never a zero")
        self.assertEqual((None, None), (later["gpu"]["used_mb"], later["gpu"]["total_mb"]))
        self.assertIn("tagpup-no-such-tool", later["gpu"]["said"])
        self.assertTrue(any(line.startswith("  the card: not looked at (tagpup-no-such-tool") for line in lines), lines)
        self.assertIn("  left behind: none", lines)


class ARecordKeepsItsPlaceInTime(unittest.TestCase):
    """The sampler's period, a run's one file, what the run's end waits for, and what is no leak or no folder to delete."""

    def recording(self):
        folder = tempfile.mkdtemp(prefix="tagpup_records_")
        self.addCleanup(shutil.rmtree, folder, True)
        return run_tests.Recording(resource_records.Writer(resources.TEST, "run", where=folder, one_file=True)), folder

    def test_a_slow_look_does_not_stretch_the_period(self):
        recording, _folder = self.recording()
        now, waits = [100.0], []

        class Stopping:
            def is_set(self):
                return len(waits) >= 3

            def wait(self, seconds):
                waits.append(seconds)
                now[0] += seconds

        recording.clock = lambda: now[0]
        recording.stopping = Stopping()
        recording.look = lambda: now.__setitem__(0, now[0] + 1.5)   # a look costing 1.5 s
        with mock.patch.object(run_tests, "SAMPLE_EVERY", 5.0):
            recording._sample()
        self.assertEqual([3.5, 3.5, 3.5], waits)

    def test_a_run_over_midnight_keeps_its_start_and_its_end_in_one_file(self):
        recording, folder = self.recording()
        day = [datetime.date(2026, 12, 20)]
        fake = types.SimpleNamespace(date=types.SimpleNamespace(today=lambda: day[0]), datetime=datetime.datetime)
        with mock.patch.object(resource_records, "datetime", fake):
            recording.write("start", tree=recording.tree())
            day[0] = datetime.date(2026, 12, 21)
            recording.write("end", tree=recording.tree())
        self.assertEqual(1, len(os.listdir(folder)), os.listdir(folder))
        self.assertEqual(["start", "end"], [r["kind"] for r in records_in(folder)])

    def test_a_listing_that_fails_claims_no_leak(self):
        recording, folder = self.recording()
        use = run_tests.FileUse("tests.test_fictional", types.SimpleNamespace(members=lambda: [111, 222]), 111)
        recording.files.append(use)
        with mock.patch.object(processes, "command_lines", return_value=None):
            recording.file_ended(use, 0)
        records = records_in(folder)
        self.assertEqual(["end"], [r["kind"] for r in records])
        self.assertIn("could not be", records[0]["said"])
        self.assertEqual([], recording.leaks)

    def test_a_look_that_will_not_answer_is_not_waited_for(self):
        recording, folder = self.recording()
        release = threading.Event()
        self.addCleanup(release.set)
        recording.look = lambda: release.wait(30)
        with mock.patch.object(run_tests, "STOP_WAITS", 0.2):
            recording.thread = threading.Thread(target=recording._sample, daemon=True)
            recording.thread.start()
            began = run_tests.time.monotonic()
            recording.stop()
        self.assertLess(run_tests.time.monotonic() - began, 5)
        self.assertIn("not waited for", records_in(folder)[0]["said"])

    def test_the_owners_gpu_folder_is_never_listed_for_deletion(self):
        """The flag present but empty: gpu.folder() is then the owner's own, and no run lists it for deletion."""
        recording, _folder = self.recording()
        elsewhere = tempfile.mkdtemp(prefix="tagpup_local_")
        self.addCleanup(shutil.rmtree, elsewhere, True)
        listed = []
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": elsewhere}), \
                mock.patch.object(run_tests.own_home, "delete_after_exit", listed.append), \
                mock.patch.object(run_tests.atexit, "register"), \
                mock.patch.object(run_tests.threading, "Thread"), \
                mock.patch("tagpup.ml.under_test", return_value=False):
            os.environ.pop(gpu.ENV, None)
            recording.begin()
        self.assertEqual([], listed)


if __name__ == "__main__":
    unittest.main()
