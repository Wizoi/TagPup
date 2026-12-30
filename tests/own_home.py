"""A TagPup home of a test's own: its libraries and everything beside them.

Tests made their libraries in the checkout's data/ folder and read and wrote its
settings: the folder and the settings of the app somebody is using (docs/findings.md,
#14). Their files turned up in the library picker, a run stopped half-way left them
behind, and a library left by a run on a later schema broke a run on an earlier one.
Because the names were fixed, two files could not run at once, and tools/run_tests.py
ran them one after another.

tagpup.config takes the home from TAGPUP_HOME. A home here is a temporary folder with a
data/ folder of its own, and TAGPUP_HOME points at it until the test, or the class, is
done. Then it is deleted. It has no config.ini: a library made in it is stamped with the
default settings (tagpup.services.settings), unless a test writes one to see a library
stamped from it.

A server a test starts runs until the process ends: it can hold its library open until
then, and a thread it started late can make the library again after the home has gone.
So every home is also handed to a process of its own that waits for this one to end
and deletes whatever is left (_reap).

A test that starts servers ends them with `end_processes(home.root)`,
registered before it starts any: each it started, and each they started, ending those
too. A test that failed part-way left four running for hours (docs/findings.md, #727):
its cleanup ended only the processes the records named at that moment, and a supervisor
waiting to take over started a server once the one before it was gone. The reaper does
the same after the test's process has ended, however it ended.

A reaper ended with its test process -- a test run killed mid-file, or a file ended at its timeout: the run's job
ends both -- deletes nothing, and a reaper that outlived the run would be a survivor the owner wants gone. So each
process's list of its homes is named by its id and start, and the next test run, at its start, deletes each list
whose process has ended and no reaper is at work on, with every home in it that no running process holds
(left_by_ended_processes, #4251).
"""
import contextlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_DIR not in sys.path:
    sys.path.insert(0, WORKSPACE_DIR)

from tagpup import config as tagpup_config  # noqa: E402
from tagpup.core import processes  # noqa: E402


def environment(root):
    """The environment that makes `root` a test's home: a home of its own (tagpup.config.own_home_environment, which the
    measurements' sandboxes use as well), and the mark that says it is a test's, without which tagpup.config.home
    refuses a test run (#5842). What each maker of a test's home sets: OwnHome, for_this_process, and
    tools/run_tests.py's file_env."""
    return {**tagpup_config.own_home_environment(root), tagpup_config.TEST_HOME: "1"}


def _make(prefix):
    """A new folder for a test's home, with its data/, listed for the reaper."""
    root = tempfile.mkdtemp(prefix=prefix)
    _reap_after_exit(root)
    os.makedirs(os.path.join(root, "data"))
    return root


def for_this_process():
    """A home for this whole process, whatever TAGPUP_HOME it inherited, deleted once it has ended: a test run started
    by plain unittest (tests/__init__.py). Set for good, not patched: no test's stopall takes it away."""
    os.environ.update(environment(_make("tagpup_home_")))


class OwnHome:
    """A temporary TagPup home, TAGPUP_HOME while it is open."""

    def __init__(self, prefix="tagpup_home_"):
        self.root = _make(prefix)
        self.data = os.path.join(self.root, "data")
        # The folders of the user's own beside the home are the home's too (environment): the Downloads folder a delete
        # from a share is copied through (#694), the Recycle Bin's size and settings, a large empty Bin's (#703: asking
        # Windows took 11.8 s here), the records a server writes of where it answers (tagpup.launcher), and the turns on
        # the graphics card (tagpup.ml.gpu).
        self._environ = mock.patch.dict(os.environ, environment(self.root))
        self._environ.start()
        self._open = True

    def write_old_config(self, sections):
        """Put a config.ini in this home, as a home had before a library held its settings:
        {section: {key: value}}. A library in it holding no settings is stamped from it.
        Here, so that a test file stamping from one does not name the file and share a
        lane with the files that use the checkout's (tools/run_tests.py)."""
        lines = []
        for section, keys in sections.items():
            lines.append("[%s]" % section)
            lines += ["%s = %s" % (key, value) for key, value in keys.items()]
            lines.append("")
        with open(os.path.join(self.root, "config" + ".ini"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines))

    def library(self, file_name):
        """Where the library with this file name lives in this home: data/<file_name>."""
        return os.path.join(self.data, file_name)

    def close(self):
        """Stop being TAGPUP_HOME, and delete the folder, or leave it to the reaper."""
        if self._open:
            self._environ.stop()
            self._open = False
        remove(self.root)


def for_test(testcase, prefix="tagpup_home_"):
    """A home for one test, closed when it ends."""
    home = OwnHome(prefix)
    testcase.addCleanup(home.close)
    return home


def for_class(cls, prefix="tagpup_home_"):
    """A home for a test class, from setUpClass; closed after tearDownClass."""
    home = OwnHome(prefix)
    cls.addClassCleanup(home.close)
    return home


def remove(folder):
    """Delete `folder` now if it can be. Whatever is still held is the reaper's once
    this process has ended: waiting here for a server that never lets go only made
    each class slower (0.4 seconds apiece, twelve classes in one file)."""
    _rmtree(folder)
    return not os.path.exists(folder)


def _rmtree(folder):
    """Delete `folder` as far as it goes, read-only files too: git writes its objects read-only, and on Windows
    a removal that only ignored errors left each home holding a repository behind (#6095). What is held stays."""
    def writable_and_again(function, path, _error):
        with contextlib.suppress(OSError):
            os.chmod(path, stat.S_IWRITE)
            function(path)
    shutil.rmtree(folder, onerror=writable_and_again)


#: The spawn as it was when this was imported: a test that mocks it must not get the reaper.
_START = None

#: The file this process lists its homes in, once it has listed one, and whether it has started their reaper.
_reap_list = None
_reaper_started = False

#: A list's name: tagpup_homes_<id>-<start>_<mkstemp's letters>.txt, the id and start (processes.started) of the process
#: whose homes it lists, so that a run can tell the list of a process that has ended from one still in use.
_LIST_NAME = re.compile(r"^tagpup_homes_(\d+)-(\d+)_\w*\.txt$")


def delete_after_exit(path):
    """List `path`, a folder or a file, for deletion once this process has ended: by its reaper (_reap_after_exit),
    or, if it has none or the reaper was ended with it, by the next test run (left_by_ended_processes)."""
    global _reap_list
    if _reap_list is None:
        prefix = "tagpup_homes_%s-%s_" % (os.getpid(), processes.started(os.getpid()))
        handle, _reap_list = tempfile.mkstemp(prefix=prefix, suffix=".txt")
        os.close(handle)
    with open(_reap_list, "a", encoding="utf-8") as handle:
        handle.write(path + os.linesep)


def forget_own_list():
    """At the end of a process that has no reaper (tools/run_tests.py): delete its list (delete_after_exit) once
    nothing on it is left. With something left, the list stays for the next run (left_by_ended_processes)."""
    global _reap_list
    if _reap_list is None or _reaper_started:
        return
    with open(_reap_list, encoding="utf-8") as handle:
        if any(line.strip() and os.path.exists(line.strip()) for line in handle):
            return
    os.remove(_reap_list)
    _reap_list = None


def _reap_after_exit(folder):
    """List `folder` for deletion after this process ends, starting the reaper with
    the first. Its output goes nowhere: a child holding this process's stdout would
    keep tools/run_tests.py waiting for it."""
    global _reaper_started
    delete_after_exit(folder)
    if not _reaper_started:
        _reaper_started = True
        # In a group of its own, so it outlives this process; with a hidden console,
        # not none, or the venv launcher's child gets a visible one (tagpup.core.processes).
        reaper = (_START or processes.start)([sys.executable, os.path.abspath(__file__), "--reap", str(os.getpid()), _reap_list],
                                    own_group=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, close_fds=True)
        # Never waited for: it is meant to outlive this process. Left as running, Python warned "subprocess ... is
        # still running" when the handle was collected -- in whichever test was running then, and again at exit (#743).
        if hasattr(reaper, "returncode"):
            reaper.returncode = 0


def left_by_ended_processes():
    """Delete what test processes that have ended left in the temporary folder: each list (delete_after_exit) whose
    process has ended and whose reaper is not running -- it was ended with that process, or it never had one -- and
    each folder or file in it that no running process holds: none its records name (_recorded), no python process
    whose command line names it. Returns (deleted, left): what was deleted, and what is left with its list for a later
    run -- held, or not to be deleted; every list when the processes running could not be listed. tools/run_tests.py runs it at its start, holding the machine-wide lock,
    so no other run's files are running; a test process started outside a run is still running, and its list is not
    touched, until it ends."""
    folder = tempfile.gettempdir()
    ended = []
    for name in sorted(os.listdir(folder)):
        named = _LIST_NAME.match(name)
        if named and not processes.recorded_alive({"pid": int(named[1]), "started": int(named[2])}):
            ended.append(os.path.join(folder, name))
    deleted = left = 0
    lines = None   # the python processes' command lines: listed (a second) only once a list names what is still there
    for listed in ended:
        try:
            with open(listed, encoding="utf-8") as handle:
                there = [line.strip() for line in handle if line.strip() and os.path.exists(line.strip())]
        except FileNotFoundError:   # its reaper finished meanwhile: a test process run by hand had just ended
            continue
        if there and lines is None:
            found = processes.python_command_lines()
            # False: what runs could not be listed, so act as though something held every one.
            lines = False if found is None else [os.path.normcase(line) for line in found]
        if there and (lines is False or any(os.path.normcase(listed) in line for line in lines)):
            left += len(there)   # held, or its reaper is at work on it
            continue
        kept = []
        for path in there:
            if _recorded(path) or any(os.path.normcase(path) in line for line in lines):
                kept.append(path)
                continue
            if os.path.isdir(path):
                _rmtree(path)
            else:
                with contextlib.suppress(OSError):
                    os.remove(path)
            if os.path.exists(path):
                kept.append(path)
            else:
                deleted += 1
        left += len(kept)
        if not kept:
            os.remove(listed)
    return deleted, left


#: The records the processes of a home keep of themselves (tagpup.launcher keeps them in servers/, below).
_RECORDS = ()

def _recorded(root):
    """The live processes the home's records name: [pid]."""
    paths = [os.path.join(root, *parts) for parts in _RECORDS]
    servers = os.path.join(root, "servers")
    if os.path.isdir(servers):
        paths += [os.path.join(servers, name) for name in os.listdir(servers) if name.endswith(".json")]
    found = []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as handle:
                record = json.load(handle)
        except (OSError, ValueError):
            continue
        # By its start too: an id is soon another process's once its own has ended.
        if processes.recorded_alive(record) and record["pid"] != os.getpid():
            found.append(record["pid"])
    return found


def _named_under(root):
    """The processes whose command line names `root` (Windows; elsewhere none)."""
    if os.name != "nt":
        return []
    under = os.path.normpath(root)
    return [pid for pid, line in (processes.command_lines() or {}).items() if under in line and pid != os.getpid()]


def ran_processes(root):
    """Did processes keep records in the home `root`: is there anything to end?"""
    return os.path.isdir(os.path.join(root, "servers")) or any(
        os.path.exists(os.path.join(root, *parts)) for parts in _RECORDS)


def end_processes(root, rounds=10):
    """End every process started from the home `root` -- each its records name, and each
    whose command line names it -- and ask again until none is left, for at most `rounds`.
    Returns the ids ended."""
    ended = []
    for _round in range(rounds):
        found = sorted(set(_recorded(root)) | set(_named_under(root)))
        if not found:
            break
        for pid in found:
            processes.kill_tree(pid)
            ended.append(pid)
        # Each gone before the next round looks, so none is listed again for having just ended; one still there after
        # its timeout is ended again by the next round.
        for pid in found:
            _wait_for_exit(pid, ENDED_WITHIN)
    return ended


#: Seconds end_processes waits for a process it ended to be gone (taskkill /F ends one in milliseconds).
ENDED_WITHIN = 2.0


def _wait_for_exit(pid, timeout=None):
    """Return once process `pid` has ended, or after `timeout` seconds (None: however long it takes)."""
    if os.name == "nt":
        import ctypes
        synchronize, infinite = 0x00100000, 0xFFFFFFFF
        kernel = ctypes.windll.kernel32
        process = kernel.OpenProcess(synchronize, False, pid)
        if process:
            kernel.WaitForSingleObject(process, infinite if timeout is None else int(timeout * 1000))
            kernel.CloseHandle(process)
        return

    import waiting   # only here: tools/run_tests.py imports this module without tests/ on its path

    def gone():
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        return False
    waiting.comes_true(gone, float("inf") if timeout is None else timeout, interval=0.05)


def _reap(pid, listed):
    """After process `pid` has ended, delete every home it listed, and the list."""
    _wait_for_exit(pid)
    with open(listed, encoding="utf-8") as handle:
        folders = [line.strip() for line in handle if line.strip()]
    for folder in folders:
        if ran_processes(folder):
            end_processes(folder)
    for _attempt in range(120):
        for folder in folders:
            _rmtree(folder)
        folders = [folder for folder in folders if os.path.exists(folder)]
        if not folders:
            break
        time.sleep(0.5)   # wait: the reaper, off every test's time, tries again a folder a process still holds
    with contextlib.suppress(FileNotFoundError):   # a run starting meanwhile deletes a list with nothing left
        os.remove(listed)


def installed_exiftool():
    """The oracle's ExifTool, the machine's (oracle.installed): never None, so that a test asking the oracle on
    a machine without one fails, naming where it looked, and never skips (owner, 2026-12-07)."""
    from tests import oracle   # its ExifTool and the library's services, imported only when asked
    return oracle.installed()


if __name__ == "__main__" and sys.argv[1:2] == ["--reap"]:
    _reap(int(sys.argv[2]), sys.argv[3])
