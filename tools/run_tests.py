"""Run the Python tests, a few files at once. The full check, or the files named.

    .venv/Scripts/python.exe tools/run_tests.py                 # every tests/test_*.py
    .venv/Scripts/python.exe tools/run_tests.py test_schema tests/test_doctor.py
    .venv/Scripts/python.exe tools/run_tests.py --jobs 2
    .venv/Scripts/python.exe tools/run_tests.py --fast          # the edit loop: tests/tiers.py's fast tier
    .venv/Scripts/python.exe tools/run_tests.py --no-slow       # fast and scenario; --all is every tier
    .venv/Scripts/python.exe tools/run_tests.py --owner people  # every Python file of a domain owner (tests/owners.py)
    .venv/Scripts/python.exe tools/run_tests.py --scenarios files   # only that owner's scenario files
    .venv/Scripts/python.exe tools/run_tests.py --owner people --size sqlite   # its files that start no process
    .venv/Scripts/python.exe tools/run_tests.py --slowest 20    # the 20 slowest files and tests recorded; runs nothing
    .venv/Scripts/python.exe tools/run_tests.py --with-guards tests/test_schema.py x.test.mjs   # a stage end's pick

The whole suite is the default and is what a commit and a merge run; --all says so. Each
file is in one of four tiers (tests/tiers.py): fast, scenario, slow and page, the last the page tests
(tests/frontend/*.test.mjs, each run as `node --test <file>`; harness.mjs and the other helpers are not tests).
--fast and --no-slow leave tiers out for the loop, never for the gate. Off Linux the Linux-only files
(tests/test_on_linux_*.py, LINUX_ONLY), each skipping there, are left out, counted in the report: GitHub's tier `linux`
runs them (.github/workflows/tests.yml). The report ends with each tier's files,
tests and seconds, and each owner's (tests/owners.py gives every test file one owner). --owner and --scenarios
run one owner's Python files, and print the `node --test` command for that owner's page tests, which they leave out.
--size runs the files of that size or smaller (tests/owners.py SIZES: pure, then sqlite, subprocess, browser; a
page test is browser): `--size sqlite` is the pure and sqlite files, a loop of seconds; it goes with --owner,
--scenarios, --fast and file names. --with-guards runs the files named and the guards that read the tree's text
(tools/affected_tests.py TEXT_GUARDS): a stage end that is not its feature's end runs its owners' pick so.

A file that fails is run once more, alone, after the others have ended: a file that passes
then is reported "flaky: passed alone" with the first run's output kept in the log, and does
not fail the run; a file that fails twice fails. --no-retry turns that off. The line is
never left out: a test that fails under load is told of each time it does, and the log of
the first failure is kept for finding its cause.

Each test file runs as its own process: `python -m unittest tools.timed_unittest tests.<file>`, as the suite
has always been run with the module that writes each test's time named first (a page test: `node --test
tests/frontend/<file>`), so a file sees nothing of another's state -- and with a TAGPUP_HOME
of its own, an empty temporary folder, so that anything a test does not give a home of
its own (tests/own_home.py) still lands there and not in the checkout's data/ folder or
config.ini. Each file's process is given ExifTool's answers kept on this machine, running and keeping only the commands
not kept before; --real-exiftool runs every command and keeps its answer, the run for an ExifTool version change or a change to code that shapes its commands, never every sweep
(tests/exiftool_replay.py; a file in its STAYS_REAL always runs ExifTool). The run ends with the counts of each, and the
kept answers trimmed to their cap.
Every file's process is also given the run's corpus folder (TAGPUP_TEST_CORPUS, tests/corpus.py):
each photo, clip and library a test asks of it is made there once and copied. The tests' libraries were in data/ under fixed names, so the files that used
it ran one after another in a lane of their own (docs/findings.md, #14). None does now,
and tests/test_tests_have_homes_of_their_own.py keeps it so; a file that named the
checkout's data/ or config.ini would still get the lane. Every run, green or not, keeps each
file's time in tests/.durations.json and each Python test's in tests/.test_durations.json (both
generated here, not in git, never edited by hand), and the longest start first next time. A
file run again alone keeps its second time; the key of a file that no longer exists goes. Each
save merges into the file as it is on disk under a lock, and replaces it whole, so a run stopped
part-way leaves the last whole file and two runs at once both land. The same file
keeps how many tests each file ran when it passed: a file that passes having run fewer than
that fails, naming both counts (a run that counted 1,427 where the last counted 1,469 was the
shape of the original flake, #101; #290). Tests removed on purpose: `--accept-fewer` records
the new count.

One run at a time on this machine, bounded, and nothing left behind (2026-12-09: eleven runs at once, from agents in
worktrees of their own, held 76 GB of commit, the oldest five hours on, and Windows ran out of it; DEVELOPMENT.md,
"Running things"). A run holds a lock (RUN_LOCK, in the system's temporary folder, the same for every worktree and the
main checkout) for the whole run; a run started meanwhile waits, saying who holds it, and starts when it is let go: by
the run ending, however it ends. It runs at most MAX_JOBS files at once, fewer when the machine's free commit above
FLOOR holds fewer files of PER_FILE (--jobs says otherwise); it refuses to start below FLOOR, saying the commit free and
the floor, and a lane waits before its next file while the machine is below it. Every process the run starts, and
theirs, is in the run's job (tagpup.core.processes.end_with_this_process): killing the run ends them all. Each file
runs in a job of its own inside it (processes.Job), so that what it started is told from another lane's. A file past a
ceiling of the test layer (tagpup.core.resources.CEILINGS, changed by this PC's ceilings.json, read at the file's start
and at each look) is ended with everything it started and fails, naming the limit, its value and its ceiling: its wall
time (600 s) judged here, its sockets, children, handles, threads and memory at each look of the run's records. A file
whose process has ended while something it started still holds its output, HELD_WITHIN seconds on, has what is left in
its job ended, keeps its output and its process's exit code, and says so. Each test process does
its BLAS on one thread (tests/__init__.py). A run killed, or a file ended, ends the tests/own_home.py reapers that
would have deleted their files' temporary homes; the next run deletes them at its start, and says how many
(own_home.left_by_ended_processes), with the homes of the files a killed run was running.

Every run holding the lock writes down what it used (docs/plans/resource-health.md, "The three layers": the test
layer), in the machine's resource records (tagpup.resource_records: layer test, source run, the file
test-run-<pid>-<day>.jsonl): a `start` naming the checkout, with the machine's totals; a `sample` each SAMPLE_EVERY
seconds of the run's job -- its sockets by state, UDP, the TIME_WAITs on its ports and how many a minute, its children,
the most handles and threads in one process, its private bytes, and the card (tagpup.ml.gpu.card_use) -- each lane's
file looked at against the same netstat; each file's `end`, with its peaks and the ports it listened on; a `leak` for a
file whose process ended while its job still held a process of its own (NO_LEAK: not its tests/own_home.py reaper,
meant to outlive it, nor a console host) -- the file, the pids and the ports they listen on -- and for what is still
running LEFT_WITHIN
seconds after the last file; and the run's `end`. A look that fails is written as a sample saying why, and the run
goes on; a run killed part-way leaves its records whole and no `end`, which a reader takes for "ended unrecorded". The
report ends with the run's resource lines: the peaks, the file with the most of each, and what was left -- the lines
GitHub's nightly log keeps. A file past a ceiling is a `kill` record, and fails; a file that left a process of its own
running (its `leak`) fails too, naming it.

Prints each file that failed, with its output, and one line of totals, and keeps the
same in data/logs/run_tests-<time>.log (not in git; the last ten failed runs), naming
the file: a failure that happens once in six runs is otherwise gone with the console
(docs/findings.md, #101). A file that exits 0 having run no tests -- it ended before
unittest's summary, or holds none -- fails. Exits 1 when any file failed.
"""
import argparse
import concurrent.futures
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tagpup.core import math_threads  # noqa: E402

math_threads.use(math_threads.LOOKING)   # first: before anything loads numpy (tagpup.core.math_threads)

from tagpup import resource_records  # noqa: E402
from tagpup.core import byte_lock, dates, processes, resources  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tests import corpus, exiftool_replay, own_home, owners, tiers  # noqa: E402
TESTS = os.path.join(ROOT, "tests")
FRONTEND = os.path.join(TESTS, "frontend")
DURATIONS = os.path.join(TESTS, ".durations.json")
#: Each Python test's seconds in its file's last run: {module: {test id: seconds}}.
TEST_DURATIONS = os.path.join(TESTS, ".test_durations.json")
#: The key both files say what they are under.
GENERATED = "_generated"
NOTE = "Written by tools/run_tests.py on every run (not in git); never edit it by hand."
#: Named first on each Python file's unittest command line: it writes each test's seconds to TIMES.
TIMED = "tools.timed_unittest"
TIMES = "TAGPUP_TEST_TIMES"
#: How long a save waits for another run's save (milliseconds, as a rule) before it gives up and says so.
SAVE_WAIT = 30.0
#: What each file's process does with ExifTool's answers (exiftool_replay.REPLAY or RECORD), and the file the processes
#: add their counts to: main's.
EXIFTOOL = {"mode": None, "counts": None}

#: A test file that names the checkout's data/ folder or config.ini: joined to the
#: checkout's own folder, relative to the working directory (the checkout, as files are
#: run here), or config.ini by name. A test home's old config.ini is written by
#: tests/own_home.OwnHome.write_old_config.
SHARED = re.compile(
    r"""\b(?:WORKSPACE_DIR|REPO_ROOT|ROOT|PROJECT_ROOT|project_root|CODE_ROOT)\s*,\s*["'](?:data|config\.ini)["']"""
    r"""|os\.path\.join\(\s*["']data["']|["']data(?:/|\\\\)"""
    r"""|["']config\.ini["']""")

#: Test files SHARED matches that read the code, not the checkout's data or settings:
#: their subject is the text "config.ini" in the sources.
READS_CODE_NOT_DATA = frozenset({"test_config_single_owner"})

#: The summary unittest ends with: "Ran 12 tests in 0.3s".
RAN = re.compile(r"^Ran (\d+) tests? in", re.M)
#: The count node's spec reporter ends with: "(i) tests 12".
NODE_RAN = re.compile(r"^\S+ tests (\d+)\s*$", re.M)
#: A page test that skips itself under a plain `node --test`, its tests run by a Python scenario against the real
#: apps (tests/test_pages_against_the_real_server.py): five files, each counting 0 tests.
NODE_SKIPPED = re.compile(r"# SKIP\s*$", re.M)

#: Where a failed run's output is kept, and how many failed runs are.
FAILED_RUNS = os.path.join(ROOT, "data", "logs")
KEEP_FAILED_RUNS = 10
FAILED_RUN = re.compile(r"^run_tests-\d{8}-\d{6}(?:-\d+)?\.log$")

#: One run at a time on this machine: a lock on a file of the system's temporary folder, the same for every worktree and
#: the main checkout, held for the whole run and let go by the system when the run ends however it ends. A test of the
#: runner, inside a run that holds it, names another (TAGPUP_TEST_RUN_LOCK).
RUN_LOCK = os.environ.get("TAGPUP_TEST_RUN_LOCK") or os.path.join(tempfile.gettempdir(), "tagpup-run-tests.lock")

#: The record a run's holder writes beside the lock, which tools/watch_resources.py reads rather than take the lock.
HOLDER = RUN_LOCK + ".holder.json"
#: How often a run that waits for the lock, or for commit, says so again (seconds).
SAY_AGAIN = 60
#: The commit a run leaves the rest of the machine (Windows' available commit, RAM and page file together, which ran out
#: at 111.7 GB of 126 GB): a run refuses to start below it, and a lane waits below it before its next file.
FLOOR = 8 * 2**30
#: What one test file's processes take, with room to spare: the largest fast-tier file's process tree peaked at 660 MB
#: and a whole --fast run's at 1.5 GB, four files at once (2026-12-10, sampled every 2 s, BLAS on one thread).
PER_FILE = 2**30
#: The most files at once, however much is free: a whole run at twelve took 716 s for 744 files and hit no ceiling
#: (2026-12-30; owner: "12"), four since the exhaustion of 2026-12-10. FLOOR and PER_FILE keep a machine short of memory to fewer;
#: nothing reads its cores, so GitHub's runner is told its own (--jobs, tests.yml).
MAX_JOBS = 12
#: How often a lane waiting for commit looks again (seconds).
COMMIT_POLL = 5.0
#: How long the output of a file is waited for once its processes are ended (seconds).
KILLED_WITHIN = 30
#: How long a file's output may stay open once its process has ended -- a process it started, its stdout inherited,
#: still holding it -- before what is left in the file's job is ended (seconds): a tests/own_home.py reaper ends the
#: servers its homes recorded within a few once the file's process has ended.
HELD_WITHIN = 30
#: How long a run that has finished waits for what its files left running -- each tests/own_home.py reaper deleting its
#: homes once its file's process has ended -- before the run's job ends them with it (seconds). A reaper's own worst
#: case is about 90 s (own_home.end_processes' rounds of a process listing, then _reap's 60 s of rmtree retries for a
#: folder a dying server still holds): a green run must not end one mid-delete and leave its homes in %TEMP%.
LEFT_WITHIN = 120
#: How often a run's records look at what its processes use (seconds): a look each tick, the next tick counted from the
#: last one, not from the look's end. A look costs 1-5 s in a --fast run (netstat, nvidia-smi twice, a snapshot a lane:
#: 50 samples in 369 s, gaps of 6-10 s when the wait followed the look, 2026-12-20).
SAMPLE_EVERY = 5.0
#: How long the run's end waits for a look under way (seconds); a look still going is written as not waited for: its
#: answer is thrown away, and netstat and nvidia-smi may each hold LOOK_DEADLINE.
STOP_WAITS = 5.0
#: What a file's job may hold once its process has ended that is no leak of it, by its command line: a tests/own_home.py
#: reaper (own_home._reap_after_exit: `<python> .../own_home.py --reap <pid> <list>`), meant to outlive it; and a console
#: host, the hidden console of a process of the job (tagpup.core.processes gives each child one), which lives while that
#: process does: the process is the leak, or the reaper, never its console.
NO_LEAK = re.compile(r"own_home\.py\S*\s+--reap\s|\\conhost\.exe\b", re.I)
#: How long what is left in a file's job once its process has ended is waited for before what still runs is a leak
#: (seconds). It bounds the wait and judges nothing sooner: what ends in that time is no leak. On a busy machine a
#: process still tearing down can take seconds to end (2027-01-01: 8 leak records of Chromium still ending, none left
#: at the run's end). Nothing is waited for when a file leaves nothing.
SETTLE = 5.0
#: The run under way's records (alone_on_this_machine's Recording), or None: a test calling run() records nothing.
RECORDING = {"run": None}


def test_files(names=None):
    """Module names (test_x) and page test names (x.test.mjs) of the files asked for, or of every tests/test_*.py and
    tests/frontend/*.test.mjs."""
    if not names:
        return sorted(name[:-3] for name in os.listdir(TESTS)
                      if name.startswith("test_") and name.endswith(".py")) + page_files()
    found = []
    for name in names:
        if name.endswith(".test.mjs"):
            if not os.path.exists(os.path.join(FRONTEND, os.path.basename(name))):
                raise SystemExit("There is no page test %s." % name)
            found.append(os.path.basename(name))
            continue
        module = os.path.splitext(os.path.basename(name))[0]
        if module.startswith("tests."):
            module = module[len("tests."):]
        if not os.path.exists(os.path.join(TESTS, module + ".py")):
            raise SystemExit("There is no test file %s." % module)
        found.append(module)
    return list(dict.fromkeys(found))


def page_files():
    """tests/frontend/*.test.mjs by name: the glob, never the folder, which holds harness.mjs and the other helpers."""
    return sorted(name for name in os.listdir(FRONTEND) if name.endswith(".test.mjs"))


#: The name of a test file run only on Linux: GitHub's tier `linux` runs every file so named (tests.yml), and a run off
#: Linux leaves them out (linux_only), each skipping there (its skipUnless).
LINUX_ONLY = "test_on_linux_"


def linux_only(modules, platform=sys.platform):
    """(the modules of `modules` to run on `platform`, the Linux-only ones left out there): off Linux every LINUX_ONLY
    file is left out, in order; on Linux none."""
    if platform.startswith("linux"):
        return list(modules), []
    return ([m for m in modules if not m.startswith(LINUX_ONLY)], [m for m in modules if m.startswith(LINUX_ONLY)])


def is_test_file(name):
    """Is there still a test file of this name (test_x, or x.test.mjs)?"""
    if name.endswith(".test.mjs"):
        return os.path.exists(os.path.join(FRONTEND, name))
    return os.path.exists(os.path.join(TESTS, name + ".py"))


#: `from test_x import` or `import test_x`: a test file built on another's classes, and
#: on its library with them.
IMPORTS_A_TEST = re.compile(r"^\s*(?:from|import)\s+(test_\w+)", re.M)


def uses_the_checkout(module, seen=None):
    """Does this test file use the checkout's data/ or config.ini -- itself, or through a
    test file it imports? test_a_tag_merged_through_its_route takes its library from test_faces_page_server_api's
    base class, and the two ran at once on one file."""
    seen = set() if seen is None else seen
    if module in seen or module in READS_CODE_NOT_DATA:
        return False
    seen.add(module)
    path = os.path.join(TESTS, module + ".py")
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    if SHARED.search(source):
        return True
    return any(uses_the_checkout(imported, seen) for imported in IMPORTS_A_TEST.findall(source))


def load_durations(path=None):
    """tests/.durations.json (or `path`) as a dict, {} when there is none yet."""
    try:
        with open(path or DURATIONS, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


#: The key of tests/.durations.json that holds how many tests each file ran: {module: count}.
COUNTS = "_tests"


def check_counts(results, counts, accept_fewer=False):
    """(results, counts): a passing file that ran fewer tests than `counts` says it did last time becomes a
    failure, and keeps the count it fell from; every other passing file's count is recorded."""
    counts = dict(counts)
    checked = []
    for result in results:
        module, passed, ran, seconds, output = result
        before = counts.get(module, 0)
        if passed and ran < before and not accept_fewer:
            result = (module, False, ran, seconds, output + (
                "\n[run_tests] ran %d tests where the last passing run ran %d: a file that stopped early, or tests "
                "removed (--accept-fewer records the new count) (#290)" % (ran, before)))
        elif passed:
            counts[module] = ran
        checked.append(result)
    return checked, counts


def save_durations(durations, tests=None, prune=False):
    """Merge `durations` ({file: seconds}, and COUNTS: {file: count} for the counts that changed) into
    tests/.durations.json, and `tests` ({module: {test id: seconds}}, each module's whole) into
    tests/.test_durations.json, as each is on disk now; `prune` drops the keys of files that no longer exist."""
    # One save at a time between reading the times and replacing them: a second run's save waits its turn, so neither
    # drops the other's. The system lets go of the lock when a run ends however it ends: a run killed leaves none.
    held = byte_lock.Lock(DURATIONS + ".lock")
    if not held.acquire(wait=SAVE_WAIT):
        print("note: this run's times are not kept: another run held %s.lock for %ds" % (DURATIONS, SAVE_WAIT),
              flush=True)
        return
    try:
        _merge(DURATIONS, durations, prune)
        if tests or prune:
            _merge(TEST_DURATIONS, tests or {}, prune)
    except OSError as error:
        print("note: could not keep this run's times in %s: %s" % (DURATIONS, error), flush=True)
    finally:
        held.release()


def _merge(path, updates, prune):
    data = load_durations(path)
    for key, value in updates.items():
        data[key] = dict(data.get(COUNTS, {}), **value) if key == COUNTS else value
    if prune:
        data = {key: value for key, value in data.items() if key.startswith("_") or is_test_file(key)}
        if COUNTS in data:
            data[COUNTS] = {key: value for key, value in data[COUNTS].items() if is_test_file(key)}
    data[GENERATED] = NOTE
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1, sort_keys=True)
    for attempt in range(50):
        try:
            os.replace(temp, path)   # whole, or not at all: a run stopped here leaves the last whole file
            return
        except PermissionError:   # Windows: a run starting this moment has it open to read its order
            if attempt == 49:
                raise
            time.sleep(0.02)


#: Each Python test's seconds from its file's latest process, {module: {test id: seconds}}, until the run saves them.
_test_times = {}
_test_times_lock = threading.Lock()


def _keep_test_times(module, path):
    try:
        with open(path, encoding="utf-8") as handle:
            seconds = json.load(handle)
    except (OSError, ValueError):   # the process was killed before unittest ended: the file's own time still counts
        return
    finally:
        with contextlib.suppress(OSError):
            os.remove(path)
    prefix = "tests.%s." % module
    with _test_times_lock:
        _test_times[module] = {name[len(prefix):] if name.startswith(prefix) else name: s
                               for name, s in seconds.items()}


def _take_test_times(modules):
    with _test_times_lock:
        return {m: _test_times.pop(m) for m in modules if m in _test_times}


def kept_answers():
    """ExifTool's kept answers for every file run from here on, as a run without --real-exiftool has them: for a tool
    that runs the test files as this one does (tools/test_map.py)."""
    EXIFTOOL["mode"] = exiftool_replay.REPLAY


#: The test file's temporary folder inside its run home. One letter: a test home inside it is named twice in the deepest
#: path a test makes (a share in the home, mirrored under the home's Downloads), and GitHub's temp folder is longer than
#: this PC's, so each letter here is two less under MAX_PATH (the delete tests, 2026-12-23).
FILE_TEMP = "t"


def file_env(module, home, more):
    """The environment a test file's process runs in: its own `home` with everything that makes it a test's
    (own_home.environment: none of the shell's doors, server records or resource records), `more`, and ExifTool as
    EXIFTOOL says (none of the caller's own), unless the file is one that always runs it (tests/exiftool_replay.py's
    STAYS_REAL). Its temporary folder (TEMP, TMP, TMPDIR) is a folder inside `home`, so what a test makes there and
    leaves, or cannot delete while a file in it is open, goes with the home (#5649), not into the user's %TEMP%."""
    temp = os.path.join(home, FILE_TEMP)
    os.makedirs(temp, exist_ok=True)
    env = {**os.environ, **own_home.environment(home), "TEMP": temp, "TMP": temp, "TMPDIR": temp, **more}
    env.pop(exiftool_replay.ENV, None)
    env.pop(exiftool_replay.COUNTS_ENV, None)
    if EXIFTOOL["mode"] and module not in exiftool_replay.STAYS_REAL:
        env[exiftool_replay.ENV] = EXIFTOOL["mode"]
        if EXIFTOOL["counts"]:
            env[exiftool_replay.COUNTS_ENV] = EXIFTOOL["counts"]
    return env


def run_one(module):
    """(module, passed, tests run, seconds, output). A Python file's tests' times wait in _test_times for the save."""
    home = tempfile.mkdtemp(prefix="tagpup_run_tests_")
    times = home + ".times.json"
    for path in (home, times):   # a run killed before its `finally` leaves them to the next run
        own_home.delete_after_exit(path)
    page = module.endswith(".test.mjs")
    command = (["node", "--test", "--test-reporter=spec", os.path.join("tests", "frontend", module)] if page
               else [sys.executable, "-m", "unittest", TIMED, "tests." + module])
    env = file_env(module, home, {TIMES: times})
    try:
        code, output, seconds = run_file(command, env)
    finally:
        wait_for_reapers_in(home)
        remove(home)
        if not page:
            _keep_test_times(module, times)
    ran = NODE_RAN.findall(output)[-1:] if page else RAN.search(output)
    count = int(ran[0] if page else ran.group(1)) if ran else 0
    passed = code == 0 and (count > 0 or bool(page and ran and NODE_SKIPPED.search(output)))
    if code == 0 and not passed:
        output += ("\n[run_tests] exited 0 having run no tests: it %s (#101)"
                   % ("holds none" if ran else "ended before unittest's summary"))
    return module, passed, count, seconds, output


def ceilings():
    """This PC's changes to the ceilings, read now: through the run's records (Recording.ceilings), or for a run that
    records nothing (a test calling run()) from the records' folder; {} when they cannot be read, the defaults holding."""
    if RECORDING["run"]:
        return RECORDING["run"].ceilings()
    try:
        return resource_records.Writer(resources.TEST, "run").ceilings()
    except OSError:
        return {}


def wall_time(changed):
    """The test layer's `seconds` ceiling, `changed` as ceilings() read it, as in_force gives it: the seconds a test file
    may run, about ten times the slowest file (58 s, 2026-12-09); one that hung under memory pressure ran five hours."""
    return next(one for one in resources.in_force(resources.TEST, changed) if one["limit"] == "seconds")


def stopped_said(past, ended):
    """What a file ended past a ceiling says: the limits, values and ceilings, and what was ended."""
    return "past a ceiling of the test layer: %s: ended it and every process it started (%d process(es): %s)" % (
        resources.past_said(past), len(ended), _ids(ended))


def run_file(command, env):
    """(exit code, output, seconds) of one test file's process: started once the machine's commit allows
    (wait_for_commit), in a job of its own (processes.Job). Past a ceiling of the test layer it is ended with everything
    it started and fails, naming the limit, its value and its ceiling (resources.over): its wall time here, the rest at
    each look of the run's records (Recording.look). A file that left a process of its own running (Recording's `leak`)
    fails, naming it. When its process has ended but its output is still held HELD_WITHIN seconds on -- a process it
    started holds it -- what is left in its job is ended, and the file keeps its process's exit code and its output,
    with a line naming what was ended (#4253: it was taken for a timeout, its pass dropped)."""
    wait_for_commit()
    started = time.time()
    job = processes.Job()
    recording, use = RECORDING["run"], None
    changed = ceilings()
    try:
        child = processes.start(command, job=job, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        use = recording.file_began(command[-1], job, child.pid) if recording else None
        read = []
        reader = threading.Thread(target=_read_into, args=(child.stdout, read), daemon=True)
        reader.start()
        said = ""
        wall = wall_time(changed)
        try:
            code = child.wait(timeout=wall["ceiling"])
        except subprocess.TimeoutExpired:
            # The wait ran its time, whatever the clock reads: a wait on Windows can return before it, and nothing past
            # ended the whole run (#6184).
            past = [dict(wall, value=max(round(time.time() - started), wall["ceiling"]))]
            if use:
                recording.file_ended(use, None)
            ended = job.end()
            child.wait(timeout=KILLED_WITHIN)
            code = 1
            said = "\n[run_tests] " + stopped_said(past, ended)
            if use:
                recording.killed(use, past, ended)
        else:
            if use:
                recording.file_ended(use, code)
            reader.join(HELD_WITHIN)
            if reader.is_alive():
                ended = job.end()
                said = ("\n[run_tests] its process ended with code %d, but what it started still held its output %d s "
                        "later: ended the %d process(es) left in its job: %s" % (code, HELD_WITHIN, len(ended),
                                                                                 _ids(ended)))
                print("note: %s:%s" % (command[-1], said.replace("\n[run_tests]", "")), flush=True)
            if use and use.stopped:   # a look of the run's records ended it past a ceiling
                code, said = 1, said + "\n[run_tests] " + use.stopped
            elif use and use.leak:
                code, said = code or 1, said + "\n[run_tests] failed: " + use.leak
        reader.join(KILLED_WITHIN)
    finally:
        if use:
            recording.file_ended(use, None)   # a file that raised on its way: closed before its job is let go
        job.close()
    output = b"".join(read).decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    return code, output + said, time.time() - started


def _read_into(stream, chunks):
    """Read `stream` into `chunks` until its end: what is there as it comes, so that what was read is kept however the
    reading ends."""
    for chunk in iter(lambda: stream.read1(65536), b""):
        chunks.append(chunk)
    stream.close()


def _ids(pids, lines=None):
    """The pids as a record says them; with `lines` ({pid: command line}, processes.command_lines), each with the program
    it runs, so a leak says what was left (2026-12-24: four left once, and nothing said which program they were)."""
    return ", ".join("pid %d" % pid + (" (%s)" % _program(lines.get(pid)) if lines and lines.get(pid) else "")
                     for pid in pids) or "none"


def _program(line):
    """The program's file name of a command line: its first word, quoted or not, without its folder."""
    line = line.strip()
    first = line[1:].split('"', 1)[0] if line.startswith('"') else line.split(" ", 1)[0]
    return os.path.basename(first)


def available_commit():
    """The commit the machine can still give, in bytes: GlobalMemoryStatusEx's ullAvailPageFile, RAM and page file
    together, what Windows ran out of. None elsewhere than Windows."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Status(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [
            (name, ctypes.c_uint64) for name in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                                  "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]

    status = Status()
    status.dwLength = ctypes.sizeof(status)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError(ctypes.get_last_error())
    return status.ullAvailPageFile


def gigabytes(size):
    return "%.1f GB" % (size / 2**30)


def jobs_for(available):
    """How many files at once with `available` bytes of commit free: MAX_JOBS, fewer when what is free above FLOOR holds
    fewer files of PER_FILE; at least one."""
    if available is None:
        return MAX_JOBS
    return max(1, min(MAX_JOBS, int((available - FLOOR) // PER_FILE)))


def wait_for_commit():
    """Return once the machine's free commit is at FLOOR or above: a lane's wait before its next file, said when it
    starts and again each SAY_AGAIN seconds."""
    said = None
    while True:
        available = available_commit()
        if available is None or available >= FLOOR:
            return
        if said is None or time.monotonic() - said >= SAY_AGAIN:
            print("waiting: the machine has %s of commit free, below the floor of %s a test run leaves the rest of it"
                  % (gigabytes(available), gigabytes(FLOOR)), flush=True)
            said = time.monotonic()
        time.sleep(COMMIT_POLL)


#: How long a run that waits looks for the holder's record of itself: a run writes it just after it takes the lock.
HOLDER_WITHIN = 5.0


def holder():
    """Who holds RUN_LOCK, as that run wrote it beside the lock (the lock's own byte cannot be read while it is held):
    a record naming a process still running, looked for up to HOLDER_WITHIN seconds (a run killed leaves its record)."""
    deadline = time.monotonic() + HOLDER_WITHIN
    while True:
        try:
            with open(HOLDER, encoding="utf-8") as handle:
                who = json.load(handle)
            if processes.recorded_alive(who):
                return "pid %s in %s, started %s" % (who["pid"], who["checkout"], who["since"])
        except (OSError, ValueError, KeyError, TypeError):   # not written yet, or being written
            pass
        if time.monotonic() >= deadline:
            return "a run that has not said who it is"
        time.sleep(0.1)


@contextlib.contextmanager
def alone_on_this_machine():
    """A run's hold on the machine: RUN_LOCK, waited for while another run holds it; a refusal below FLOOR; and this
    process's job, so that every process the run starts, and theirs, ends when it ends, however it ends. When the run is
    done, what its files left running is given LEFT_WITHIN seconds to end."""
    held = byte_lock.Lock(RUN_LOCK)
    if not held.acquire():
        print("Waiting for the test run that holds %s to end: %s. One test run at a time on this machine."
              % (RUN_LOCK, holder()), flush=True)
        waited = time.monotonic()
        while not held.acquire(wait=SAY_AGAIN):
            print("Still waiting (%d min) for the test run: %s" % ((time.monotonic() - waited) // 60, holder()),
                  flush=True)
    try:
        available = available_commit()
        if available is not None and available < FLOOR:
            raise SystemExit("Not starting: the machine has %s of commit free, below the floor of %s a test run leaves "
                             "the rest of it. Close something, or wait for what is using it, and run it again."
                             % (gigabytes(available), gigabytes(FLOOR)))
        with open(HOLDER, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "started": processes.started(os.getpid()), "checkout": ROOT,
                       "since": dates.recorded()}, handle)
        processes.end_with_this_process(os.getpid())
        deleted, left = own_home.left_by_ended_processes()
        if deleted or left:
            print("Deleted %d temporary home(s) and file(s) left by test processes ended before their reaper (a run "
                  "killed, or a file at its timeout)%s." % (deleted, "; %d left for a later run: a running process may hold them" % left
                                                            if left else ""), flush=True)
        recording = RECORDING["run"] = Recording()
        recording.begin()
        try:
            yield
            recording.stop()   # first: the sampler's own tools are not what the files left
            wait_for_what_the_files_left()
        finally:
            recording.stop()
            print("\n".join(recording.finish()), flush=True)
            RECORDING["run"] = None
    finally:
        held.release()


def wait_for_what_the_files_left():
    """Return once nothing but this process is left in its job, or after LEFT_WITHIN seconds, saying so."""
    deadline = time.monotonic() + LEFT_WITHIN
    while True:
        left = [pid for pid in processes.job_members() if pid != os.getpid()]
        if not left:
            return
        if time.monotonic() >= deadline:
            print("note: %d process(es) the files started still ran %d s after the last file ended; they end with the "
                  "run" % (len(left), LEFT_WITHIN), flush=True)
            if RECORDING["run"]:
                RECORDING["run"].left_at_the_end(left)
            return
        time.sleep(0.25)


class Recording:
    """What a run used, written down as it runs (the module's account; docs/plans/resource-health.md): begin(), then
    file_began / file_ended around each file, left_at_the_end, stop() and finish(). Its sampler is one thread, one look
    at a time; nothing it does raises into a file or the run -- a look that fails is a sample saying why, a record that
    cannot be written is counted and said in the report."""

    def __init__(self, writer=None):
        self.writer = writer or resource_records.Writer(resources.TEST, "run", one_file=True)
        self.began = time.time()
        self.lock = threading.Lock()
        self.files = []          # the FileUse of each file running
        self.peaks = {}          # {limit: the run's most}
        self.most = {}           # {limit: (the most of one file, that file)}
        self.card = {"used_mb": None, "total_mb": None, "ours": set(), "said": None}
        self.leaks = []          # a sentence each
        self.kills = []          # a sentence each: a file ended past a ceiling
        self.changed = {}        # this PC's ceilings.json as last read (ceilings)
        self.samples = self.failed = self.unwritten = 0
        self.first_unwritten = None
        self.stopping = threading.Event()
        self.thread = self.previous = None
        self.abandoned = False   # a look the run's end did not wait for: it writes nothing
        self.clock = time.monotonic

    def tree(self):
        return {"pid": os.getpid(), "what": "run", "started": processes.started(os.getpid())}

    def write(self, kind, **fields):
        try:
            self.writer.write(kind, **fields)
        except OSError as e:
            with self.lock:
                self.unwritten += 1
                self.first_unwritten = self.first_unwritten or str(e)

    def ceilings(self):
        """This PC's changes to the ceilings, read now (resource_records.Writer.ceilings: a change holds from the next
        look), or as last read when its `ceilings` record cannot be written: never a file's failure."""
        try:
            self.changed = self.writer.ceilings()
        except OSError as e:
            with self.lock:
                self.unwritten += 1
                self.first_unwritten = self.first_unwritten or str(e)
        return self.changed

    def snapshot(self, pids):
        """resources.snapshot of `pids` now, or one saying why it could not be looked at: never the run's failure."""
        try:
            return resources.snapshot(pids, self.began)
        except Exception as e:
            return {"said": "The look failed: %s: %s" % (type(e).__name__, e)}

    def begin(self):
        """The run's `start` -- the checkout, the machine's totals -- and its sampler, looking at once. The card's look
        reads who holds the turn and makes no folder of its own."""
        self.write(resource_records.START, tree=self.tree(), checkout=ROOT, **self.snapshot([os.getpid()]))
        self.thread = threading.Thread(target=self._sample, name="resource records", daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(STOP_WAITS)
            if self.thread.is_alive():
                self.abandoned = True
                with self.lock:
                    self.samples += 1
                    self.failed += 1
                self.write(resource_records.SAMPLE, tree=self.tree(),
                           said="The look under way was not waited for (%g s after the last file): the run ended."
                           % STOP_WAITS)

    def _sample(self):
        tick = self.clock()
        while not self.stopping.is_set():
            try:
                self.look()
            except Exception as e:   # never a file's failure, nor the run's: written, and the next look goes on
                with self.lock:
                    self.samples += 1
                    self.failed += 1
                self.write(resource_records.SAMPLE, tree=self.tree(), said="The look failed: %s: %s"
                           % (type(e).__name__, e))
            tick = max(tick + SAMPLE_EVERY, self.clock())   # the next tick; a look longer than one looks again at once
            self.stopping.wait(max(0.0, tick - self.clock()))

    def look(self):
        """One sample: the run's job against one netstat, the card, and each running file's job against that netstat,
        judged by the test layer's ceilings: a file past one is ended (end_file)."""
        changed = self.ceilings()
        looked = resources.sockets()   # before the listing: netstat is no member of the job by then
        members = processes.job_members() or [os.getpid()]
        found = resources.snapshot(members, self.began, looked)
        figures = self._figures(found, self.previous, changed)
        self.previous = found
        card = gpu.card_use()
        ours = sorted(set(card["on_card"] or ()) & set(members)) if card["on_card"] is not None else None
        with self.lock:
            files = list(self.files)
            self.samples += 1
            self.failed += bool(found["said"])
            self._most(self.peaks, figures)
            for name in ("used_mb", "total_mb"):
                if card[name] is not None:
                    self.card[name] = max(self.card[name] or 0, card[name])
            self.card["ours"].update(ours or ())
            self.card["said"] = card["said"] or self.card["said"]
        for use in files:
            with use.lock:
                if not use.open:
                    continue
                pids = use.job.members()
            if pids:
                one = resources.snapshot(pids, use.began, looked)
                past = [each for each in resources.over(one, resources.TEST, use.previous, changed=changed)
                        if each["acts"]]
                with use.lock:
                    if use.open:
                        self._most(use.peaks, self._figures(one, use.previous, changed, tree_only=True))
                        use.listening.update(one["listening"] or ())
                        use.previous = one
                if past:
                    self.end_file(use, past)
        if self.abandoned:
            return
        self.write(resource_records.SAMPLE, tree=self.tree(), files=len(files),
                   time_wait_a_minute=figures.get("time_wait_churn"),
                   gpu={"used_mb": card["used_mb"], "total_mb": card["total_mb"], "ours_on_card": ours,
                        "said": card["said"]},
                   **found)

    @staticmethod
    def _figures(snapshot, earlier, changed, tree_only=False):
        """{limit: value} of each ceiling of the test layer a snapshot has a figure for (resources.over at 0: every one,
        so the figures recorded are the ones the ceilings judge); `tree_only`, the tree's alone, not the machine's
        totals (a ceiling that never acts), which are no file's."""
        return {past["limit"]: past["value"]
                for past in resources.over(snapshot, resources.TEST, earlier, at=0, changed=changed)
                if past["acts"] or not tree_only}

    def end_file(self, use, past):
        """End a file past ceilings (`past`, over()'s answer) with everything it started, once: its job ended while it
        is still open (run_file lets it go only after file_ended), its `kill` written, the sentence its failure says
        kept for run_file."""
        with use.lock:
            if not use.open or use.stopped:
                return
            ended = use.job.end()
            use.stopped = stopped_said(past, ended)
        self.killed(use, past, ended)

    def killed(self, use, past, ended):
        """A file's `kill` record -- the first limit past, its value and ceiling, every one in `said` -- and the
        report's line."""
        said = "%s: %s" % (use.what, stopped_said(past, ended))
        with self.lock:
            self.kills.append(said)
        first = past[0]
        self.write(resource_records.KILL, tree=use.tree(), limit=first["limit"], value=round(first["value"]),
                   ceiling=first["ceiling"], ended=ended, asked_to_stop_first=False, said=said,
                   **{"from": first["from"]})

    @staticmethod
    def _most(peaks, figures):
        for limit, value in figures.items():
            peaks[limit] = max(peaks.get(limit, value), value)

    def file_began(self, what, job, pid):
        use = FileUse(what, job, pid)
        with self.lock:
            self.files.append(use)
        return use

    def file_ended(self, use, code):
        """A file's `end` -- its peaks, the ports it listened on -- and, when its process ended by itself (`code` not
        None) with a process of its own still in its job, a `leak`. Taken before its job is ended or let go; once."""
        with use.lock:
            if not use.open:
                return
            use.open = False
            try:
                left = [pid for pid in use.job.members() if pid != use.pid]
            except OSError as e:
                left, use.said = [], "Its job could not be listed: %s." % e
        with self.lock:
            self.files.remove(use)
            for limit, value in use.peaks.items():
                if value > self.most.get(limit, (-1, None))[0]:
                    self.most[limit] = (value, use.what)
        try:
            self._file_record(use, code, left)
        except Exception as e:   # never the file's failure
            self.write(resource_records.END, tree=use.tree(), said="Its record failed: %s: %s" % (type(e).__name__, e))

    def _file_record(self, use, code, left):
        if left and code is not None:
            lines = processes.command_lines()
            if lines is None:   # the listing failed: not known that nothing runs, nor what; no leak is claimed
                use.said = "Its job could not be classified: the machine's processes could not be listed."
                left = []
            left = [pid for pid in left if not NO_LEAK.search(lines.get(pid) or "")]
            deadline = time.monotonic() + SETTLE
            while left and time.monotonic() < deadline:
                time.sleep(0.05)
                alive = set(use.job.members())
                left = [pid for pid in left if pid in alive]
        listening = []
        if left and code is not None:
            listening = self.snapshot(left).get("listening") or []
            said = "%s ended (code %d) leaving %d process(es) of its own running: %s%s" % (
                use.what, code, len(left), _ids(left, lines),
                ", listening on %s" % ", ".join(map(str, listening)) if listening else "")
            with self.lock:
                self.leaks.append(said)
            use.leak = said
            self.write(resource_records.LEAK, tree=use.tree(), left=left, listening=listening, said=said)
        self.write(resource_records.END, tree=use.tree(), code=code, seconds=round(time.time() - use.began),
                   peak=use.peaks, listening=sorted(use.listening | set(listening)), left=len(left),
                   said=use.said or (None if code is not None else "Ended by the run (its timeout, or the run's end)."))

    def left_at_the_end(self, left):
        """What the files left still running LEFT_WITHIN seconds after the last ended: a `leak` of the run."""
        listening = self.snapshot(left).get("listening") or []
        said = "%d process(es) the files started still ran %d s after the last file ended: %s%s" % (
            len(left), LEFT_WITHIN, _ids(left), ", listening on %s" % ", ".join(map(str, listening)) if listening else "")
        with self.lock:
            self.leaks.append(said)
        self.write(resource_records.LEAK, tree=self.tree(), left=left, listening=listening, said=said)

    def finish(self):
        """The run's `end`, and the report's resource lines."""
        with self.lock:
            peaks, most, card, leaks = dict(self.peaks), dict(self.most), dict(self.card), list(self.leaks)
            kills = list(self.kills)
        self.write(resource_records.END, tree=self.tree(), peak=peaks, leaks=len(leaks), samples=self.samples,
                   failed_looks=self.failed, gpu={"used_mb": card["used_mb"], "total_mb": card["total_mb"],
                                                  "ours_on_card": sorted(card["ours"])},
                   **self.snapshot([os.getpid()]))
        names = list(dict.fromkeys(c.limit for c in resources.CEILINGS if resources.TEST in c.layers))
        lines = ["Resources (%s; a look about each %g s: %d sample(s), %d said what they could not see):"
                 % (self.writer.path(), SAMPLE_EVERY, self.samples, self.failed),
                 "  the run's processes at most: " + (", ".join("%s %s" % (n, peaks[n]) for n in names if n in peaks)
                                                       or "nothing looked at"),
                 "  the file with the most: " + (", ".join("%s %s (%s)" % (n, most[n][0], most[n][1])
                                                           for n in names if n in most) or "none looked at"),
                 "  the card: " + ("%s of %s MiB at most, %s" % (card["used_mb"], card["total_mb"], (
                     "the run's processes on it: %s" % _ids(sorted(card["ours"])) if card["ours"]
                     else "none of the run's processes on it")) if card["total_mb"] is not None
                     else "not looked at (%s)" % (card["said"] or "no sample")),
                 "  left behind: %s" % ("none" if not leaks else "%d leak(s)" % len(leaks))]
        lines += ["  leak: %s" % said for said in leaks]
        lines.append("  stopped past a ceiling: %s" % ("none" if not kills else "%d file(s)" % len(kills)))
        lines += ["  stopped: %s" % said for said in kills]
        if self.unwritten:
            lines.append("  %d record(s) could not be written: %s" % (self.unwritten, self.first_unwritten))
        return lines


class FileUse:
    """One test file's use while it runs: its job, its peaks over the samples, the ports it listened on."""

    def __init__(self, what, job, pid):
        self.what, self.job, self.pid = what, job, pid
        self.began = time.time()
        self.started = processes.started(pid)
        self.lock = threading.Lock()
        self.open = True
        self.peaks, self.listening, self.previous, self.said = {}, set(), None, None
        self.stopped = self.leak = None   # what its failure says: ended past a ceiling, or the process it left running

    def tree(self):
        return {"pid": self.pid, "what": self.what, "started": self.started}


def wait_for_reapers_in(home):
    """Return once no tests/own_home.py reaper whose list is inside `home` still runs, or after LEFT_WITHIN seconds. A
    file's reapers delete its homes, which are inside its own (file_env's temp folder): the file's home is deleted by
    one deleter, after them, never beside them (#5649)."""
    marker = home.lower() + os.sep
    deadline = time.monotonic() + LEFT_WITHIN
    while time.monotonic() < deadline:
        lines = processes.python_command_lines()
        if lines is None or not any("--reap" in line and marker in line.lower() for line in lines):
            return
        time.sleep(0.25)


def remove(folder):
    """Delete a file's home once its process has ended, retrying while Windows lets go
    of what it held; say so if it cannot be."""
    for _attempt in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.exists(folder):
            return
        time.sleep(0.25)
    print("note: could not delete %s" % folder, flush=True)


def keep_failed_run(text):
    """Write a failed run's report to FAILED_RUNS and drop all but the latest
    KEEP_FAILED_RUNS; returns the file's path, or None if it could not be written."""
    try:
        os.makedirs(FAILED_RUNS, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(FAILED_RUNS, "run_tests-%s.log" % stamp)
        suffix = 1
        while os.path.exists(path):
            suffix += 1
            path = os.path.join(FAILED_RUNS, "run_tests-%s-%d.log" % (stamp, suffix))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        runs = sorted(n for n in os.listdir(FAILED_RUNS) if FAILED_RUN.match(n))   # by their time
        for old in runs[:-KEEP_FAILED_RUNS]:
            if os.path.join(FAILED_RUNS, old) != path:
                os.remove(os.path.join(FAILED_RUNS, old))
        return path
    except OSError as error:
        print("note: could not keep this run's output in %s: %s" % (FAILED_RUNS, error), flush=True)
        return None


#: Files that run in a lane of their own, one at a time, beside the pool and not in it: their deadlines are real
#: time -- they start server processes and wait for them -- and a pool slot's share of a loaded machine made two
#: of them fail that wait (docs/findings.md, #476). Beside the pool, the suite takes no longer than it did.
ALONE = ()   # none now; the supervisor's tests were the two that needed it


def run(modules, jobs, accept_fewer=False):
    """Run `modules`; returns [(module, passed, tests run, seconds, output)]."""
    durations = load_durations()
    measured = {}
    order = sorted(modules, key=lambda m: -durations.get(m, 1.0))
    alone = [m for m in order if m in ALONE]
    order = [m for m in order if m not in ALONE]
    shared = [m for m in order if uses_the_checkout(m)]
    spread = [m for m in order if m not in shared]
    results = []
    lock = threading.Lock()

    def record(result):
        with lock:
            results.append(result)
            module, passed, _ran, seconds, _output = result
            measured[module] = round(seconds, 2)
            if not passed:
                print("FAILED  %s (%.1fs)" % (module, seconds), flush=True)

    def lane():
        for module in shared:
            record(run_one(module))

    def solo():
        for module in alone:
            record(run_one(module))

    # Each lane has a process of its own while it has anything to run.
    spread_jobs = max(1, jobs - (1 if shared else 0) - (1 if alone else 0))
    with concurrent.futures.ThreadPoolExecutor(max_workers=spread_jobs) as pool:
        lane_thread = threading.Thread(target=lane)
        lane_thread.start()
        solo_thread = threading.Thread(target=solo)
        solo_thread.start()
        for future in concurrent.futures.as_completed([pool.submit(run_one, m) for m in spread]):
            record(future.result())
        lane_thread.join()
        solo_thread.join()
    failed_already = {r[0] for r in results if not r[1]}
    before = durations.get(COUNTS, {})
    results, counts = check_counts(results, before, accept_fewer)
    measured[COUNTS] = {m: n for m, n in counts.items() if before.get(m) != n}
    for module, passed, _ran, _seconds, _output in results:
        if not passed and module not in failed_already:
            print("FAILED  %s (fewer tests than last time)" % module, flush=True)
    save_durations(measured, _take_test_times(modules), prune=True)
    return results


def rerun_alone(results, accept_fewer=False):
    """Run each failed file once more, one at a time, now that the pool has ended.
    Returns (results with a pass in place of the failure, [(module, first output)]).
    A rerun that passes having run fewer tests than the last passing run did is still
    a failure (#290): a file that stops early is the flake this must not hide."""
    counts = load_durations().get(COUNTS, {})
    flaky = []
    again = []
    for result in results:
        module, passed, _ran, seconds, first = result
        if passed:
            again.append(result)
            continue
        print("RERUN   %s alone" % module, flush=True)
        second = check_counts([run_one(module)], counts, accept_fewer)[0][0]
        save_durations({module: round(second[3], 2)}, _take_test_times([module]))   # the time it took alone
        if second[1]:
            flaky.append((module, first))
            again.append((module, True, second[2], seconds + second[3], second[4]))
        else:
            again.append((module, False, second[2], seconds + second[3],
                          first.rstrip() + "\n\n[run_tests] failed again, alone:\n" + second[4]))
    return again, flaky


def tier_lines(results, jobs):
    """One line per tier that ran: files, tests, summed seconds and that over the processes."""
    lines = []
    for tier in tiers.TIERS:
        mine = [r for r in results if tiers.tier_of(r[0]) == tier]
        if mine:
            total = sum(r[3] for r in mine)
            lines.append("  %-8s %3d file(s) %5d test(s) %6.0fs of file time (about %.0fs across %d processes)" % (
                tier, len(mine), sum(r[2] for r in mine), total, total / jobs, jobs))
    return lines


def owner_lines(results):
    """One line per owner that ran: files, tests and summed seconds (tests/owners.py)."""
    lines = []
    for owner in owners.OWNERS:
        mine = [r for r in results if owners.FILES.get(r[0], ("",))[0] == owner]
        if mine:
            lines.append("  %-8s %3d file(s) %5d test(s) %6.0fs of file time" % (
                owner, len(mine), sum(r[2] for r in mine), sum(r[3] for r in mine)))
    return lines


def slowest(count):
    """The `count` slowest files and Python tests the runs have recorded; runs nothing."""
    files = sorted(((s, n) for n, s in load_durations().items() if not n.startswith("_")), reverse=True)
    lines = ["The %d slowest test files (tests/.durations.json, each one's last run):" % min(count, len(files))]
    lines += ["  %7.1fs  %-8s %s" % (s, tiers.tier_of(n), n) for s, n in files[:count]]
    tests = sorted(((s, m, t) for m, each in load_durations(TEST_DURATIONS).items() if not m.startswith("_")
                    for t, s in each.items()), reverse=True)
    lines.append("The %d slowest tests (tests/.test_durations.json):" % min(count, len(tests)))
    lines += ["  %7.2fs  %s  %s" % (s, m, t) for s, m, t in tests[:count]]
    return lines


def exiftool_lines(path):
    """The run's ExifTool counts, summed over the lines its processes added to `path` (tests/exiftool_replay.py)."""
    total, why = {}, {}
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                each = json.loads(line)
                for name, n in each["counts"].items():
                    total[name] = total.get(name, 0) + n
                for name, n in each["why"].items():
                    why[name] = why.get(name, 0) + n
    except (OSError, ValueError):
        return ["ExifTool: no counts were kept"]
    lines = ["ExifTool, %s, %s: %d command(s), %d answered from kept answers, %d run, %d process start(s), %d kept" % (
        EXIFTOOL["mode"], exiftool_replay.cache_root(), total.get("commands", 0), total.get("hits", 0),
        total.get("misses", 0), total.get("starts", 0), total.get("kept", 0))]
    lines += ["  %6d  %s" % (n, name) for name, n in sorted(why.items(), key=lambda item: -item[1])]
    (left, size), (gone, freed) = exiftool_replay.trim()
    lines.append("  kept answers: %d entries, %.0f MB%s" % (left, size / 1e6, (
        "; %d used longest ago removed (%.0f MB, the cap %.0f MB)" % (gone, freed / 1e6, exiftool_replay.CAP / 1e6)
        if gone else "")))
    return lines


def node_command(owner, scenarios_only=False):
    """The command for an owner's page tests (tests/frontend/*.test.mjs): they run under node, not here."""
    names = [n for n in owners.page_files_of(owner) if not scenarios_only or owners.FILES[n][1] == "scenario"]
    return "node --test " + " ".join("tests/frontend/" + n for n in names) if names else None


def main(argv=None, exclusive=False):
    """The command line's run. `exclusive`, as the program and every tool that runs the suite call it: the run holds
    the machine (alone_on_this_machine); a test calls it without."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="test files to run (default: all)")
    parser.add_argument("--jobs", type=int,
                        help="files at once (default: %d, fewer when the machine's free commit above %s holds fewer "
                             "files of %s)" % (MAX_JOBS, gigabytes(FLOOR), gigabytes(PER_FILE)))
    parser.add_argument("--all", action="store_true",
                        help="every tier (the default: the whole suite is what a commit runs)")
    parser.add_argument("--fast", action="store_true", help="the fast tier only, for the edit loop")
    parser.add_argument("--no-slow", action="store_true", help="the fast and scenario tiers (no slow, no page)")
    parser.add_argument("--owner", choices=owners.OWNERS, help="every Python test file of this domain owner")
    parser.add_argument("--scenarios", choices=owners.OWNERS, help="only this owner's scenario files")
    parser.add_argument("--size", choices=owners.SIZE_ORDER,
                        help="only the files of this size or smaller (tests/owners.py SIZES): sqlite is pure and sqlite")
    parser.add_argument("--no-retry", action="store_true",
                        help="do not run a failed file again alone")
    parser.add_argument("--accept-fewer", action="store_true",
                        help="record the count of a file that ran fewer tests than last time (tests removed on purpose)")
    parser.add_argument("--real-exiftool", action="store_true",
                        help="run the real ExifTool for every command and keep each answer "
                             "(the gate before a release); "
                             "without it, a command kept before is answered from this machine's kept answers")
    parser.add_argument("--with-guards", action="store_true",
                        help="add the guards that read the tree's text (affected_tests.TEXT_GUARDS) to the files named")
    parser.add_argument("--slowest", type=int, metavar="N",
                        help="print the N slowest files and tests of the recorded runs, and run nothing")
    args = parser.parse_args(argv)
    if args.slowest is not None:
        print("\n".join(slowest(args.slowest)))
        return 0
    if sum([args.all, args.fast, args.no_slow]) > 1:
        parser.error("--all, --fast and --no-slow are one choice")
    if args.owner and args.scenarios and args.owner != args.scenarios:
        parser.error("--owner and --scenarios name one owner")
    chosen = args.owner or args.scenarios
    if args.with_guards and not args.files:
        parser.error("--with-guards adds the guards to the files named, and names none")
    if args.with_guards:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import affected_tests
        args.files = list(args.files) + ["tests/%s.py" % m for m in affected_tests.TEXT_GUARDS]
    if chosen and args.files:
        parser.error("--owner and --scenarios take the place of file names")
    modules = owners.files_of(chosen, "scenario" if args.scenarios else None) if chosen else test_files(args.files)
    node = node_command(chosen, bool(args.scenarios)) if chosen and args.size in (None, "browser") else None
    left_out = ()
    if not args.files and (args.fast or args.no_slow):
        # The page tier is about 2,550 file-seconds (about 320 s across 8 processes, 2026-11-24): twice the fast
        # tier's wall, so the loop leaves it out, and the gate runs it.
        left_out = ("scenario", "slow", "page") if args.fast else ("slow", "page")
        modules = [m for m in modules if tiers.tier_of(m) not in left_out]
    if args.size:
        modules = [m for m in modules if owners.within(m, args.size)]
    modules, linux = linux_only(modules)
    if not exclusive:
        return run_chosen(args, modules, chosen, node, left_out, linux)
    with alone_on_this_machine():
        return run_chosen(args, modules, chosen, node, left_out, linux)


def run_chosen(args, modules, chosen, node, left_out, linux=()):
    """Run the files main chose, and report: the exit code. `linux`: the Linux-only files left out here (linux_only)."""
    jobs = args.jobs or jobs_for(available_commit())
    started = time.time()
    EXIFTOOL["mode"] = exiftool_replay.RECORD if args.real_exiftool else exiftool_replay.REPLAY
    counted = tempfile.mkdtemp(prefix="tagpup_exiftool_counts_")
    EXIFTOOL["counts"] = os.path.join(counted, "counts.jsonl")
    own_home.delete_after_exit(counted)   # by the next run, if this one is killed
    with corpus.for_run() as made:   # each photo, clip and library made once for the run's files (tests/corpus.py)
        own_home.delete_after_exit(made)
        results = run(modules, jobs, args.accept_fewer)
        flaky = []
        if not args.no_retry and any(not r[1] for r in results):
            results, flaky = rerun_alone(results, args.accept_fewer)
    failed = [r for r in results if not r[1]]
    report = []
    for module, first in flaky:
        report.append("\n" + "=" * 70 + "\nflaky: passed alone: " + module + "\n" + "=" * 70)
        report.append(first.rstrip())
    for module, _passed, _ran, _seconds, output in sorted(failed):
        report.append("\n" + "=" * 70 + "\n" + module + "\n" + "=" * 70)
        report.append(output.rstrip())
    report.append("\n%d file(s), %d test(s), %d file(s) failed, in %.0fs with %d processes" % (
        len(results), sum(r[2] for r in results), len(failed), time.time() - started, jobs))
    if linux:
        report.append("%d Linux-only file(s) skipped here (tests/%s*.py): GitHub's tier linux runs them" % (
            len(linux), LINUX_ONLY))
    if args.size:
        report.append("Sizes run (tests/owners.py SIZES): %s" % ", ".join(
            owners.SIZE_ORDER[: owners.SIZE_ORDER.index(args.size) + 1]))
    report.append("Tiers run (tests/tiers.py)%s:" % (", without " + " and ".join(left_out) if left_out else ""))
    report.extend(tier_lines(results, jobs))
    report.append("Owners run (tests/owners.py):")
    report.extend(owner_lines(results))
    report.extend(exiftool_lines(EXIFTOOL["counts"]))
    remove(counted)
    own_home.forget_own_list()   # what it listed is gone; a run killed before here leaves it to the next
    if node:
        report.append("Page tests of %s (run beside this): %s" % (chosen, node))
    for module, _first in flaky:
        report.append("flaky: passed alone: %s (failed in the pool; its first output is above and in the log)" % module)
    print("\n".join(report))
    if failed or flaky:
        kept = keep_failed_run("\n".join(report) + "\n")
        if kept:
            print("This run's failures are kept in %s" % kept)
    return 1 if failed else 0


if __name__ == "__main__":
    # node's reporter writes marks (and a page test's text) a Windows console's code page has no letter for.
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main(exclusive=True))
