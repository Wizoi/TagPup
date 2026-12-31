"""A test run cannot exhaust the machine: it takes its turn, fits the commit free, and leaves nothing running (I24).

2026-12-09: Windows ran out of commit (111.7 GB of 126 GB) and took the editor, the browser and the agents' sessions with
it. 166 python.exe held 76 GB: eleven `tools/run_tests.py --fast` runs at once, from agents in worktrees of their own,
the oldest still alive five hours on, hung under memory pressure. Each test file's process held 2.4 GB before its first
test: OpenBLAS reserving a buffer for each of 16 threads, in numpy's copy and in faiss's. The scenarios here: a test
process loads the search code; somebody runs the documented discover command; two agents start the suite at once;
the run is killed from Task Manager mid-file, and the next run cleans up after it; a test hangs forever; a test
leaves a process holding its output; a machine with little commit free.
"""
import contextlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(WORKSPACE_DIR, "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import own_home  # noqa: E402
import run_tests  # noqa: E402
import waiting  # noqa: E402
from tagpup.core import byte_lock, processes  # noqa: E402

GB = 2**30

#: A fresh interpreter's commit (PrivateUsage) once it has imported the module named, as unittest imports a test file.
MEASURE = textwrap.dedent("""
    import ctypes, importlib, sys
    from ctypes import wintypes
    importlib.import_module(sys.argv[1])

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
            "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
            "PrivateUsage")]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD)
    psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    print(counters.PrivateUsage)
""")


class ATestProcessLoadsTheSearchCode(unittest.TestCase):
    def test_its_commit_stays_under_300_mb(self):
        """The search's test file imports numpy and faiss, each with its own OpenBLAS: 2.4 GB before its first test on a
        16-thread machine, 23 MB on one thread. Its process is given nothing: tests/__init__.py sets the threads."""
        env = {k: v for k, v in os.environ.items() if k not in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")}
        done = processes.run([sys.executable, "-c", MEASURE, "tests.test_a_search_keeps_no_thread_buffers"],
                             cwd=WORKSPACE_DIR, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stderr)
        held = int(done.stdout.split()[-1])
        self.assertLess(held, 300 * 2**20, "%d MB of commit after importing numpy and faiss" % (held // 2**20))


#: A test file that says whether its process does its BLAS on one thread as it is imported, before anything it imports
#: could load numpy: unittest imports a test file before running it.
ONE_THREAD_AS_IMPORTED = """
import os
import unittest

AS_IMPORTED = os.environ.get("OPENBLAS_NUM_THREADS"), os.environ.get("OMP_NUM_THREADS")


class OneThread(unittest.TestCase):
    def test_it(self):
        self.assertEqual(("1", "1"), AS_IMPORTED)
"""


class SomebodyRunsTheDocumentedDiscoverCommand(unittest.TestCase):
    def test_its_one_process_does_its_blas_on_one_thread_from_the_first_file(self):
        """CLAUDE.md and DEVELOPMENT.md list `python -m unittest discover` beside the runner: one process importing every
        file, numpy and faiss among them (#4250). Run as written, in a checkout holding the real tests/__init__.py and a
        file that looks as it is imported, by a process given no thread settings."""
        commands = set()
        for doc in ("CLAUDE.md", os.path.join("docs", "DEVELOPMENT.md")):
            with open(os.path.join(WORKSPACE_DIR, doc), encoding="utf-8") as handle:
                commands |= set(re.findall(r"python\.exe (-m unittest discover [^`\n]*?)\s*(?:`|\n)", handle.read()))
        self.assertEqual(1, len(commands), "the documents give one discover command: %s" % sorted(commands))
        root = tempfile.mkdtemp(prefix="tagpup_turns_discover_")
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "tests"))
        shutil.copyfile(os.path.join(WORKSPACE_DIR, "tests", "__init__.py"), os.path.join(root, "tests", "__init__.py"))
        with open(os.path.join(root, "tests", "test_fictional_one_thread.py"), "w", encoding="utf-8") as handle:
            handle.write(ONE_THREAD_AS_IMPORTED)
        env = {k: v for k, v in os.environ.items()
               if k not in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "TAGPUP_TEST_EXIFTOOL")}
        words = [word.strip('"') for word in commands.pop().split()]
        done = processes.run([sys.executable] + words, cwd=root, env=env, capture_output=True, text=True, timeout=120)
        self.assertIn("Ran 1 test", done.stderr)
        self.assertEqual(0, done.returncode, done.stderr)


#: A run of tools/run_tests.py, as the program runs it (main(exclusive=True)), on a checkout of the test's own: argv is
#: the real tools/, that checkout, and the runner's arguments. It says its process id first.
RUN = textwrap.dedent("""
    import os, sys
    sys.path.insert(0, sys.argv[1])
    import run_tests
    root = sys.argv[2]
    run_tests.ROOT = root
    run_tests.TESTS = os.path.join(root, "tests")
    run_tests.FRONTEND = os.path.join(root, "tests", "frontend")
    run_tests.DURATIONS = os.path.join(root, "durations.json")
    run_tests.TEST_DURATIONS = os.path.join(root, "test_durations.json")
    run_tests.FAILED_RUNS = os.path.join(root, "logs")
    print("run_tests %d" % os.getpid(), flush=True)
    sys.exit(run_tests.main(sys.argv[3:], exclusive=True))
""")

#: A test file that takes its time, saying in FICTIONAL_LOG when it starts and ends.
TAKES_ITS_TIME = """
import os
import time
import unittest


class TakesItsTime(unittest.TestCase):
    def test_it(self):
        with open(os.environ["FICTIONAL_LOG"], "a", encoding="utf-8") as handle:
            handle.write("start\\n")
        time.sleep(2)
        with open(os.environ["FICTIONAL_LOG"], "a", encoding="utf-8") as handle:
            handle.write("end\\n")
"""

#: A test file that hangs: it gives itself a home of its own (and so tests/own_home.py's reaper, waiting for it) and
#: starts a child that would sleep ten minutes; each writes "<file|child> <its id>" to FICTIONAL_PIDS.
HANGS = """
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.environ["TAGPUP_REAL_CHECKOUT"], "tests"))
sys.path.insert(0, os.environ["TAGPUP_REAL_CHECKOUT"])
import own_home
from tagpup.core import processes

SLEEPER = "import os, sys, time; open(sys.argv[1], 'a').write('child %d\\\\n' % os.getpid()); time.sleep(600)"


class Hangs(unittest.TestCase):
    def test_it(self):
        own_home.OwnHome()
        processes.start([sys.executable, "-c", SLEEPER, os.environ["FICTIONAL_PIDS"]])
        with open(os.environ["FICTIONAL_PIDS"], "a", encoding="utf-8") as handle:
            handle.write("file %d\\n" % os.getpid())
        time.sleep(600)
"""


#: A test file that passes, leaving a process that holds its output -- its stdin redirected, so its stdout and stderr
#: are this process's, inherited -- and sleeps ten minutes, writing "holder <its id>" to FICTIONAL_PIDS.
LEAVES_A_HOLDER = """
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.environ["TAGPUP_REAL_CHECKOUT"])
from tagpup.core import processes

SLEEPER = "import os, sys, time; open(sys.argv[1], 'a').write('holder %d\\\\n' % os.getpid()); time.sleep(600)"


class LeavesAHolder(unittest.TestCase):
    def test_it(self):
        processes.start([sys.executable, "-c", SLEEPER, os.environ["FICTIONAL_PIDS"]], own_group=True,
                        stdin=subprocess.DEVNULL)
        print("the file's own output")
"""

#: A test file in another lane at the same time: its child, its output elsewhere, must still be running 8 s on.
KEEPS_A_CHILD = """
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.environ["TAGPUP_REAL_CHECKOUT"])
from tagpup.core import processes


class KeepsAChild(unittest.TestCase):
    def test_it(self):
        child = processes.start([sys.executable, "-c", "import time; time.sleep(600)"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(8)
        try:
            self.assertIsNone(child.poll(), "another lane's file ended this file's child")
        finally:
            processes.kill_tree(child.pid)
            child.wait(timeout=30)
"""


class AFictionalCheckout:
    """A checkout of the test's own: tests/ holding `files`, the runner's tools/timed_unittest.py, and a temporary folder
    of its own (temp/) for a run started from it and every process it starts."""

    def __init__(self, case, files):
        self.root = tempfile.mkdtemp(prefix="tagpup_turns_root_")
        case.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "tests", "frontend"))
        os.makedirs(os.path.join(self.root, "tools"))
        shutil.copyfile(os.path.join(TOOLS, "timed_unittest.py"), os.path.join(self.root, "tools", "timed_unittest.py"))
        for name, text in dict(files, **{"__init__.py": ""}).items():
            with open(os.path.join(self.root, "tests", name), "w", encoding="utf-8") as handle:
                handle.write(text)
        self.log = os.path.join(self.root, "log.txt")
        self.pids = os.path.join(self.root, "pids.txt")
        self.lock = os.path.join(self.root, "run.lock")
        self.temp = os.path.join(self.root, "temp")
        os.makedirs(self.temp)
        self.resources = os.path.join(self.root, "resources")   # its runs' records, never the owner's
        self.env = dict(os.environ, TAGPUP_TEST_RUN_LOCK=self.lock, FICTIONAL_LOG=self.log, FICTIONAL_PIDS=self.pids,
                        TAGPUP_REAL_CHECKOUT=WORKSPACE_DIR, TEMP=self.temp, TMP=self.temp, TMPDIR=self.temp,
                        TAGPUP_RESOURCES=self.resources)

    def start_run(self, *argv):
        return processes.start([sys.executable, "-c", RUN, TOOLS, self.root, "--no-retry", *argv], env=self.env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                               errors="replace")

    def patch_runner(self, case):
        """The runner in this process, on this checkout."""
        tests = os.path.join(self.root, "tests")
        for name, value in (("ROOT", self.root), ("TESTS", tests), ("FRONTEND", os.path.join(tests, "frontend")),
                            ("DURATIONS", os.path.join(self.root, "durations.json")),
                            ("TEST_DURATIONS", os.path.join(self.root, "test_durations.json"))):
            patcher = mock.patch.object(run_tests, name, value)
            patcher.start()
            case.addCleanup(patcher.stop)
        patcher = mock.patch.dict(os.environ, {k: v for k, v in self.env.items() if k.startswith(("FICTIONAL",
                                                                                                   "TAGPUP_REAL",
                                                                                                   "TAGPUP_RESOURCES"))})
        patcher.start()
        case.addCleanup(patcher.stop)

    def ceilings(self, changed):
        """This checkout's PC's ceilings.json, in its records' folder: what the runner's ceilings are changed by."""
        os.makedirs(self.resources, exist_ok=True)
        with open(os.path.join(self.resources, "ceilings.json"), "w", encoding="utf-8") as handle:
            json.dump(changed, handle)

    def started(self):
        """{"file": its id, "child": its id}, as far as they have written them."""
        return {line.split()[0]: int(line.split()[1]) for line in self.lines(self.pids)}

    def lines(self, path):
        try:
            with open(path, encoding="utf-8") as handle:
                return [line.strip() for line in handle if line.strip()]
        except OSError:
            return []


def let_go(path):
    """Did the runs let go of the lock at `path`? Taken and let go at once: held, it kept its folder in %TEMP% after the
    test, its file in use."""
    lock = byte_lock.Lock(path)
    if not lock.acquire():
        return False
    lock.release()
    return True


def records_of(pids):
    """Each process by its id and its start, so that an id Windows gave another meanwhile is not taken for it."""
    return [{"pid": pid, "started": processes.started(pid)} for pid in pids]


def still_running(records, reaped_for):
    """The processes of `records` still running, and any tests/own_home.py reaper waiting for `reaped_for`."""
    alive = [r["pid"] for r in records if processes.recorded_alive(r)]
    lines = processes.python_command_lines() or []
    return alive + [line for line in lines if "--reap %d " % reaped_for in line]


class TwoAgentsStartTheSuiteAtOnce(unittest.TestCase):
    def test_the_second_waits_for_the_first_and_says_who_holds_it(self):
        checkout = AFictionalCheckout(self, {"test_fictional_takes_its_time.py": TAKES_ITS_TIME})
        runs = [checkout.start_run("test_fictional_takes_its_time") for _ in range(2)]
        outputs = []
        for run in runs:
            outputs.append(run.communicate(timeout=180)[0])
            self.assertEqual(0, run.returncode, outputs[-1])
        self.assertEqual(["start", "end", "start", "end"], checkout.lines(checkout.log), "the two runs overlapped")
        waited = [text for text in outputs if "Waiting for the test run" in text]
        self.assertEqual(1, len(waited), outputs)
        first = outputs[1 - outputs.index(waited[0])].split()[1]
        self.assertIn("pid %s in %s" % (first, checkout.root), waited[0], "it names the run it waits for")
        self.assertTrue(let_go(checkout.lock), "both runs let go of the lock")


class TheRunIsKilledMidFile(unittest.TestCase):
    def test_every_process_it_started_ends_with_it_and_the_next_run_deletes_what_it_left(self):
        """Killed from Task Manager: the run's own interpreter, ended at once with nothing of it running to clean up, the
        file's tests/own_home.py reaper among what it ends. The next run, at its start, deletes the homes the reaper would
        have, and the run's own folders, and says so (#4251). That run, ending as it should, leaves no list of its own
        for the run after it."""
        checkout = AFictionalCheckout(self, {"test_fictional_hangs.py": HANGS,
                                             "test_fictional_takes_its_time.py": TAKES_ITS_TIME})
        run = checkout.start_run("test_fictional_hangs")
        self.addCleanup(processes.kill_tree, run.pid)
        runner = int(run.stdout.readline().split()[1])
        waiting.wait_until(lambda: len(checkout.started()) == 2, timeout=60, what="the file and its child")
        test_process = checkout.started()["file"]
        records = records_of(checkout.started().values())
        self.assertEqual([], [r for r in records if r["started"] is None], "both running before the kill")
        waiting.wait_until(lambda: any("--reap %d " % test_process in line
                                       for line in processes.python_command_lines() or []),
                           timeout=30, what="the file's reaper")
        os.kill(runner, signal.SIGTERM)   # TerminateProcess, as Task Manager's End task
        run.communicate(timeout=60)
        waiting.wait_until(lambda: not still_running(records, test_process), timeout=10,
                           what="the file, its child and its reaper ended with the run")
        left = sorted(os.listdir(checkout.temp))
        for prefix in ("tagpup_run_tests_", "tagpup_corpus_", "tagpup_exiftool_counts_",
                       "tagpup_homes_%d-" % runner):
            self.assertEqual(1, len([name for name in left if name.startswith(prefix)]), (prefix, left))
        # The file's own home and its reaper's list are inside the file's run home, in its temp folder (file_env, #5649):
        # the next run deletes them with it, through the runner's list.
        run_home = os.path.join(checkout.temp, next(name for name in left if name.startswith("tagpup_run_tests_")))
        inside = sorted(os.listdir(os.path.join(run_home, run_tests.FILE_TEMP)))
        for prefix in ("tagpup_home_", "tagpup_homes_%d-" % test_process):
            self.assertEqual(1, len([name for name in inside if name.startswith(prefix)]), (prefix, inside))

        following = checkout.start_run("test_fictional_takes_its_time")
        output = following.communicate(timeout=180)[0]
        self.assertEqual(0, following.returncode, output)
        # Three, the runner's list: the run home (with the file's home and list inside it), the corpus and the
        # ExifTool counts; the card-look folder is no longer made (#5411), nor the file's own list beside them.
        self.assertIn("Deleted 3 temporary home(s) and file(s) left by test processes ended before their reaper", output)
        self.assertEqual([], [name for name in left if os.path.exists(os.path.join(checkout.temp, name))],
                         "what the killed run left is gone")
        own = "tagpup_homes_%d-" % int(output.split()[1])
        self.assertEqual([], [name for name in os.listdir(checkout.temp) if name.startswith(own)],
                         "the run that ended left its list of what to delete")


class AProcessEndedBeforeItsReaperLeftAHomeAServerStillHolds(unittest.TestCase):
    def test_the_next_run_leaves_that_home_and_its_list_and_deletes_the_rest(self):
        """A test process ended with its reaper, a server it started still running in one of its homes: that home is
        the server's until it ends. A list of a process still running -- a test run by hand beside the run -- is not
        touched."""
        temp = tempfile.mkdtemp(prefix="tagpup_turns_temp_")
        self.addCleanup(shutil.rmtree, temp, True)
        patcher = mock.patch.object(tempfile, "tempdir", temp)
        patcher.start()
        self.addCleanup(patcher.stop)
        server = processes.start([sys.executable, "-c", "import time; time.sleep(600)"])
        self.addCleanup(processes.kill_tree, server.pid)
        ended = processes.start([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
        name = "tagpup_homes_%d-%d_" % (ended.pid, processes.started(ended.pid))
        ended.communicate(b"", timeout=30)

        def home(held):
            root = tempfile.mkdtemp(prefix="tagpup_home_")
            os.makedirs(os.path.join(root, "data"))
            if held:
                os.makedirs(os.path.join(root, "servers"))
                with open(os.path.join(root, "servers", "server.json"), "w", encoding="utf-8") as handle:
                    json.dump({"pid": server.pid, "started": processes.started(server.pid)}, handle)
            return root

        held, free, running = home(True), home(False), home(False)
        lists = []
        for prefix, homes in ((name, (held, free)), (
                "tagpup_homes_%d-%d_" % (os.getpid(), processes.started(os.getpid())), (running,))):
            handle, listed = tempfile.mkstemp(prefix=prefix, suffix=".txt")
            with os.fdopen(handle, "w", encoding="utf-8") as listing:
                listing.write("".join(path + os.linesep for path in homes))
            lists.append(listed)
        self.assertEqual((1, 1), own_home.left_by_ended_processes())
        self.assertEqual([True, False, True], [os.path.isdir(path) for path in (held, free, running)])
        self.assertEqual([True, True], [os.path.exists(path) for path in lists], "each list kept for a later run")
        processes.kill_tree(server.pid)
        server.wait(timeout=30)
        self.assertEqual((1, 0), own_home.left_by_ended_processes())
        self.assertEqual([False, True], [os.path.exists(path) for path in (held, running)])
        self.assertEqual([False, True], [os.path.exists(path) for path in lists])


class ATestHangsForever(unittest.TestCase):
    def test_it_is_ended_at_its_timeout_with_everything_it_started_and_fails_saying_so(self):
        checkout = AFictionalCheckout(self, {"test_fictional_hangs.py": HANGS})
        checkout.patch_runner(self)
        checkout.ceilings({"seconds": {"test": 8}})   # the owner's 600 s, lowered in this PC's file
        with contextlib.redirect_stdout(io.StringIO()):
            (module, passed, _ran, seconds, output), = run_tests.run(["test_fictional_hangs"], 1)
        self.assertFalse(passed)
        self.assertIn("past a ceiling of the test layer: seconds ", output)
        self.assertIn(", past its ceiling of 8 (this PC's ceilings.json): ended it and every process it started", output)
        self.assertLess(seconds, 60)
        pids = checkout.started()
        self.assertEqual({"file", "child"}, set(pids), "the file and its child had started")
        self.assertEqual([], [p for p in pids.values() if processes.started(p) is not None], "ended with the file")
        waiting.wait_until(lambda: not still_running([], pids["file"]), timeout=10,
                           what="the file's reaper ended with it")


class ATestLeavesAProcessHoldingItsOutput(unittest.TestCase):
    def test_it_keeps_its_pass_and_output_says_what_happened_and_ends_only_what_it_left(self):
        """Its process passed and ended; a process it started still holds its output. It was taken for a timeout after
        600 s, its pass dropped, "it and every process it started were ended" said of nothing ended, and run again for
        another 630 s (#4253). Another lane's file, running meanwhile, keeps its own child."""
        checkout = AFictionalCheckout(self, {"test_fictional_leaves_a_holder.py": LEAVES_A_HOLDER,
                                             "test_fictional_keeps_a_child.py": KEEPS_A_CHILD})
        checkout.patch_runner(self)
        printed = io.StringIO()
        checkout.ceilings({"seconds": {"test": 20}})
        with mock.patch.object(run_tests, "HELD_WITHIN", 2, create=True), contextlib.redirect_stdout(printed):
            results = {r[0]: r for r in run_tests.run(["test_fictional_leaves_a_holder", "test_fictional_keeps_a_child"], 2)}
        _module, passed, ran, seconds, output = results["test_fictional_leaves_a_holder"]
        self.assertEqual((True, 1), (passed, ran), output)
        self.assertIn("the file's own output", output)
        self.assertIn("its process ended with code 0, but what it started still held its output 2 s later", output)
        holder = checkout.started()["holder"]
        self.assertIn("pid %d" % holder, output, "it names what it ended")
        # Ending a job's processes returns before Windows has torn them down: on a busy machine (twelve files at once)
        # the holder was still there a moment after the run said it ended it.
        waiting.wait_until(lambda: processes.started(holder) is None, timeout=10, what="the holder ended")
        self.assertLess(seconds, 15)
        self.assertIn("note: tests.test_fictional_leaves_a_holder: its process ended with code 0", printed.getvalue())
        self.assertTrue(results["test_fictional_keeps_a_child"][1], results["test_fictional_keeps_a_child"][4])


class AMachineShortOfCommit(unittest.TestCase):
    def test_twelve_files_at_most_and_fewer_as_the_commit_free_above_the_floor_shrinks(self):
        self.assertEqual(12, run_tests.MAX_JOBS)
        self.assertEqual(12, run_tests.jobs_for(60 * GB))
        self.assertEqual(9, run_tests.jobs_for(run_tests.FLOOR + 9 * run_tests.PER_FILE))
        self.assertEqual(2, run_tests.jobs_for(run_tests.FLOOR + 2.5 * run_tests.PER_FILE))
        self.assertEqual(1, run_tests.jobs_for(run_tests.FLOOR + 0.2 * run_tests.PER_FILE))

    def test_the_run_takes_the_jobs_the_machine_allows_unless_told(self):
        for argv, free, expected in (([], 60 * GB, 12), ([], run_tests.FLOOR + 2.5 * run_tests.PER_FILE, 2),
                                     (["--jobs", "3"], 60 * GB, 3)):
            printed = io.StringIO()
            with mock.patch.object(run_tests, "available_commit", return_value=free), \
                    mock.patch.object(run_tests, "run", side_effect=lambda modules, jobs, accept_fewer=False: (
                        [(m, True, 1, 0.1, "") for m in modules])) as ran, contextlib.redirect_stdout(printed):
                run_tests.main(["test_vocabulary"] + argv)
            self.assertEqual(expected, ran.call_args.args[1], argv)
            self.assertIn("with %d processes" % expected, printed.getvalue())

    def test_a_machine_with_6_gb_free_refuses_at_once_saying_the_free_commit_and_the_floor(self):
        lock = os.path.join(tempfile.mkdtemp(prefix="tagpup_turns_lock_"), "run.lock")
        self.addCleanup(shutil.rmtree, os.path.dirname(lock), True)
        with mock.patch.object(run_tests, "RUN_LOCK", lock), \
                mock.patch.object(run_tests, "available_commit", return_value=6 * GB), \
                mock.patch.object(run_tests, "run", side_effect=AssertionError("a file ran")), \
                self.assertRaises(SystemExit) as refused:
            run_tests.main(["test_vocabulary"], exclusive=True)
        self.assertIn("6.0 GB of commit free, below the floor of 8.0 GB", str(refused.exception.code))
        self.assertTrue(let_go(lock), "the refusal let go of the lock")

    def test_a_lane_waits_before_its_next_file_while_the_machine_is_below_the_floor(self):
        readings = iter([6 * GB, 7 * GB, 9 * GB])
        printed = io.StringIO()
        with mock.patch.object(run_tests, "available_commit", side_effect=lambda: next(readings)), \
                mock.patch.object(run_tests, "COMMIT_POLL", 0.01), contextlib.redirect_stdout(printed):
            run_tests.wait_for_commit()
        self.assertEqual([], list(readings), "it looked until the machine was above the floor")
        self.assertEqual(1, printed.getvalue().count("waiting: the machine has 6.0 GB of commit free"))


if __name__ == "__main__":
    unittest.main()
