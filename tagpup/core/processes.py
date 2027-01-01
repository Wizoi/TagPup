"""Starting, running and stopping other processes: the one place that knows how.

Every spawn used to call subprocess itself, and each decided on its own whether the
child got a console window. Most did not decide at all, and on Windows a console
program started by a process without a console -- a test run, the runner, the
test-home reaper -- is given a new one: a terminal window on the desktop for every
server a test started, and one for every test process's reaper, 140 a run. It took
watching the desktop's process list to find which spawn it was (docs/findings.md,
#124). So the flag lives here, once, and tests/test_processes_single_owner.py fails
any other module that calls subprocess.Popen or run, or spells a creation flag or
taskkill.

    from tagpup.core import processes
    processes.run(["git", "status"], capture_output=True, text=True)
    server = processes.start([sys.executable, "tagpup_web.py"])
    processes.kill_tree(server.pid)

A child never gets a window of its own. A program that must show one -- Explorer, a
dialog -- is a GUI program, which makes its own window regardless.

A child outlives this process unless it is told not to: start(end_with_this=True) for one that serves only this process
(a conversion's ffmpeg), end_with_this_process(pid) on Windows for one another library started (ExifTool). A child
started with own_group leads a group of its own (a session off Windows), and kill_tree ends such a leader with its
group; any other with the processes under it, never its group, which is its parent's. tools/run_tests.py gives
end_with_this_process its own id, so that on Windows every process a test run starts, and theirs, ends with the run (job_members:
the ones still running); and starts each test file into a Job of its own, so that what that file started can be told
from another's and ended, its parent gone or not.

What a child said is logged with its paths taken out (unnamed): a file's name can hold a caption, and so a name.

started_here() lists the children start() made here that still run, by program name, and listen() is told of each;
output() runs a tool with a deadline; counts(pid) is a process's handles, threads and private bytes (resource-health).
"""
import logging
import os
import re
import subprocess
import threading

logger = logging.getLogger(__name__)

#: Windows: a hidden console for the child, which its own children inherit. Not
#: DETACHED_PROCESS, which gives none: the venv's python.exe is a launcher that starts
#: the real interpreter as a child, and a child with no console to inherit is given a
#: new, visible one.
_HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

#: Windows: the child answers to Ctrl+C on its own, not with this process's group.
_OWN_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def _flags(own_group):
    flags = _HIDDEN
    if own_group:
        flags |= _OWN_GROUP
    return flags


def start(args, own_group=False, job=None, what=None, end_with_this=False, **kwargs):
    """subprocess.Popen, without a console window. `own_group` puts the child in a process group of its own (off
    Windows a session of its own, start_new_session: neither a Ctrl+C of this process's terminal nor a kill_tree of
    this process's group reaches it), for one meant to outlive this process. `job`, a Job, holds the child from its
    first instruction, and so every process it starts: it is started suspended, put in the job, then let run (the
    venv's python.exe is a launcher that starts the interpreter at once). `end_with_this`: the child serves only this
    process and ends when it ends, however it ends (a conversion's ffmpeg: the server closed or killed mid-conversion).
    On Linux the kernel is asked at the child's start (PR_SET_PDEATHSIG, SIGKILL), which it sends when the thread that
    started the child ends: so it is started from a thread that waits for it. On Windows it is started suspended and
    put in this process's job (end_with_this_process's) before it runs, as `job` does: it cannot end before it joins
    (Windows puts no ended process in a job), and one Windows refuses is ended and OSError raised. Never with
    `own_group`, nor with `job`. `what` names the child in started_here() (its program's name when not given); never
    a path."""
    if end_with_this and job is not None:
        raise ValueError("a child is held by one job: this process's (end_with_this) or `job`")
    kwargs["creationflags"] = kwargs.get("creationflags", 0) | _flags(own_group)
    if os.name != "nt":
        if own_group:
            kwargs["start_new_session"] = True
        if end_with_this:
            kwargs["preexec_fn"] = _ended_with(os.getpid())
        child = subprocess.Popen(args, **kwargs)
    elif job is None and not end_with_this:
        child = subprocess.Popen(args, **kwargs)
    else:
        kwargs["creationflags"] |= _SUSPENDED
        child = subprocess.Popen(args, **kwargs)
        try:
            if job is not None:
                job._hold(child.pid)
            else:
                import ctypes
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                _assign(kernel32, _the_job(kernel32), child.pid)
            _resume(child.pid)
        except BaseException:
            child.kill()
            child.wait()
            raise
    _remember(child, what or program_name(args), own_group)
    return child


#: Linux: prctl's option that has the kernel send a signal to a process when the thread that started it ends.
_PR_SET_PDEATHSIG = 1


def _ended_with(parent):
    """The preexec_fn of a child that ends with process `parent`, this one: prctl is found here, before the fork, so
    the child runs only the call. A parent that ended before the child asked (the child was given to another parent)
    ends the child at once."""
    import ctypes
    import signal

    prctl = ctypes.CDLL(None, use_errno=True).prctl
    kill = int(signal.SIGKILL)

    def ask():
        prctl(_PR_SET_PDEATHSIG, kill)
        if os.getppid() != parent:
            os._exit(1)
    return ask


#: The children start() made in this process, {pid: (Popen, entry)}, each dropped when it is seen to have ended (at the
#: next start() or started_here()): so the list holds no handle of an ended child for long. And who is told of each.
_started = {}
_listeners = []
_started_lock = threading.Lock()


def program_name(args):
    """The name of the program `args` starts -- "ffmpeg", "python", "explorer" -- without its folder or extension: a
    command's folder may name the owner, its other words a photo."""
    first = args.split(None, 1)[0].strip('"') if isinstance(args, str) else os.fsdecode(args[0])
    return os.path.splitext(os.path.basename(first))[0].lower()


def _forget_ended():
    for pid, (child, _entry) in list(_started.items()):
        if child.poll() is not None:
            del _started[pid]


def _remember(child, what, own_group):
    entry = {"pid": child.pid, "what": what, "started": started(child.pid), "outlives": bool(own_group)}
    with _started_lock:
        _forget_ended()
        _started[child.pid] = (child, entry)
        told = list(_listeners)
    for listener in told:
        try:
            listener(dict(entry))
        except Exception:
            logger.exception("A listener to started children failed on %s (process %d).", what, child.pid)


def started_here():
    """The children start() made in this process that still run, oldest first: [{"pid", "what", "started",
    "outlives"}], `started` as started() gives it (so recorded_alive() reads an entry), `outlives` for one started in
    a group of its own to outlive this process. Not their children: Job.members() / job_members() list a held tree."""
    with _started_lock:
        _forget_ended()
        return [dict(entry) for _child, entry in _started.values()]


def listen(listener):
    """Call `listener(entry)` -- an entry of started_here() -- for each child start() makes from now on, in the thread
    that started it; a listener that raises is logged and the start goes on. Returns the function that stops it."""
    with _started_lock:
        _listeners.append(listener)

    def stop():
        with _started_lock:
            if listener in _listeners:
                _listeners.remove(listener)
    return stop


class NoAnswer(Exception):
    """A tool that gave no answer: it could not be started, it failed, or it ran past its deadline and was ended. Its
    words are one sentence, what a record says in place of the figures -- never a zero."""


def output(args, deadline=20, what=None):
    """What the tool `args` printed, as text, through start() (among started_here() while it runs); past `deadline`
    seconds ended with its tree (kill_tree). Raises NoAnswer when it could not start, ran past it or exited non-zero."""
    name = what or program_name(args)
    try:
        child = start(args, what=name, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        raise NoAnswer("%s could not be started (%s)." % (name, e.strerror or e)) from None
    try:
        out, err = child.communicate(timeout=deadline)
    except subprocess.TimeoutExpired:
        kill_tree(child.pid)
        try:
            child.communicate(timeout=deadline)
        except subprocess.TimeoutExpired:
            child.kill()
        raise NoAnswer("%s did not answer in %s s and was ended." % (name, deadline)) from None
    if child.returncode != 0:
        said = err.decode("utf-8", "replace").strip().splitlines()
        raise NoAnswer("%s failed (exit %d)%s" % (name, child.returncode,
                                                  ": %s" % unnamed(said[0], args) if said else "."))
    return out.decode("utf-8", "replace")


def run(args, **kwargs):
    """subprocess.run, without a console window."""
    kwargs["creationflags"] = kwargs.get("creationflags", 0) | _flags(False)
    return subprocess.run(args, **kwargs)


def unnamed(text, params=()):
    """`text`, what a child said, with each file of its command, `params` (the arguments not starting with "-", bytes
    or text), named "<file>": as given or with forward slashes, as a program may spell a path whichever it was given,
    and then by its name alone (ffmpeg's words of a clip it could not read or convert, ExifTool's of a command it
    failed)."""
    for param in params:
        name = param.decode("utf-8", "replace") if isinstance(param, bytes) else str(param or "")
        if len(name) < 3 or name.startswith("-"):
            continue
        pattern = "".join("[\\\\/]" if c in "\\/" else re.escape(c) for c in name)
        text = re.sub(pattern, "<file>", text, flags=re.IGNORECASE)
        leaf = re.split(r"[\\/]", name)[-1]
        if len(leaf) >= 3:
            text = re.sub(re.escape(leaf), "<file>", text, flags=re.IGNORECASE)
    return text


#: Off Windows: how long kill_tree gives a group (a server's, an install's) to end on SIGTERM before it sends SIGKILL.
#: Python ends on it at once and an ffmpeg in the group finishes its output first, so one still there after it is stuck
#: -- in a read of a share that stopped answering -- or ignores it. A process that leads no group is sent SIGKILL at
#: once, as taskkill /F ends it on Windows: an ffmpeg stopped (Cancel, a stall, a deadline) would finish its output on
#: SIGTERM, a whole second pass with +faststart, into a temp nothing keeps.
TERM_WAIT = 5


def kill_tree(pid, timeout=30, tree=None):
    """End process `pid` and everything it started. On Windows through taskkill /T,
    the one thing that reaches a server's indexer. Elsewhere a process that leads its group (started with own_group: a
    server, an install) is ended with its group (killpg: the indexer and the ffmpeg it started are in it; a child it
    started to outlive it, own_group, leads another); any other (an ffmpeg, a tool) with the processes under it, read
    from /proc, and never its group, which is its parent's: the server's. A group is sent SIGTERM, then SIGKILL if it
    has not ended in TERM_WAIT seconds (`timeout` when shorter); any other SIGKILL at once, and is waited for as long. A
    /proc that cannot be read is never "nothing runs": the group is waited for the whole TERM_WAIT, and a process that
    leads none is ended alone and OSError raised, its children unknown.
    `tree`: the ids of its tree as the caller read them (tagpup.core.resources.tree_of), each
    started after its parent: exactly those are ended. taskkill /T walks the parents' ids, and
    a process whose parent ended keeps that id, which Windows soon gives to another process."""
    if os.name != "nt":
        _end_on_posix(int(pid), min(timeout, TERM_WAIT), tree)
        return
    ids = [int(one) for one in tree] if tree is not None else [pid]
    walk = ["/T"] if tree is None else []
    run(["taskkill", "/F"] + walk + [arg for one in ids for arg in ("/PID", str(one))],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)


def _end_on_posix(pid, wait, tree):
    """kill_tree off Windows: SIGTERM to the group `pid` leads, and SIGKILL to what is left of it after `wait` seconds;
    or SIGKILL to `pid` and the processes under it (exactly `tree` when given), each waited for `wait` seconds. Each
    process is signalled only while it is the one that was read (its start unchanged): an ended process's id may be
    another's by then."""
    import signal
    import time

    table = _proc_table()
    group, under = None, []
    if tree is not None:
        ids = [int(one) for one in tree]
    else:
        try:
            group = pid if os.getpgid(pid) == pid else None
        except ProcessLookupError:
            return
        under = [] if group else _under(pid, table)
        ids = [pid] + (under or [])
    aimed = {one: (table[one][3] if one in table else None) if table is not None else started(one) for one in ids}
    aimed = {one: at for one, at in aimed.items() if at is not None}
    _signal(group, aimed, signal.SIGTERM if group is not None else signal.SIGKILL)
    deadline = time.monotonic() + wait
    while under is not None and _left(group, aimed) and time.monotonic() < deadline:
        time.sleep(0.05)
    if group is not None and _left(group, aimed):
        _signal(group, aimed, signal.SIGKILL)
    if under is None:
        raise OSError("the processes under process %d could not be read from /proc: it alone was ended" % pid)


def _signal(group, aimed, kind):
    """Send `kind` to the group `group`, or else to each of `aimed` ({pid: its start}) that is still that process."""
    try:
        if group is not None:
            os.killpg(group, kind)
            return
    except ProcessLookupError:
        return
    for one, at in aimed.items():
        try:
            if started(one) == at:
                os.kill(one, kind)
        except ProcessLookupError:
            pass


def _left(group, aimed):
    """Is anything of the group `group`, or of `aimed`, still running (a zombie has ended)? True when /proc cannot be
    read: not knowing is never "nothing runs"."""
    table = _proc_table()
    if table is None:
        return True
    if group is not None:
        return any(in_group == group and state != "Z" for _parent, in_group, state, _at in table.values())
    return any(one in table and table[one][2] != "Z" and table[one][3] == at for one, at in aimed.items())


def _under(pid, table):
    """The ids of the processes under process `pid` in `table` (_proc_table), its children's children too; None when
    the table could not be read."""
    if table is None:
        return None
    children = {}
    for one, (parent, _group, _state, _at) in table.items():
        children.setdefault(parent, []).append(one)
    found, todo = [], list(children.get(pid, ()))
    while todo:
        one = todo.pop()
        found.append(one)
        todo.extend(children.get(one, ()))
    return found


def _stat(pid):
    """Process `pid`'s (parent, group, state, start) from /proc/<pid>/stat: its 4th, 5th, 3rd and 22nd fields, after
    the name in parentheses (which may hold spaces). Raises OSError when it cannot be read."""
    with open("/proc/%d/stat" % pid, encoding="ascii", errors="replace") as handle:
        fields = handle.read().rpartition(")")[2].split()
    return int(fields[1]), int(fields[2]), fields[0], int(fields[19])


def _proc_table():
    """{pid: (parent, group, state, start)} of every process now, from /proc; None when it cannot be read, never an
    empty table in its place. A process that ended while the table was read is left out."""
    try:
        ids = [int(entry) for entry in os.listdir("/proc") if entry.isdigit()]
    except OSError:
        return None
    found = {}
    for one in ids:
        try:
            found[one] = _stat(one)
        except (FileNotFoundError, ProcessLookupError):
            continue
        except (OSError, ValueError, IndexError):
            return None
    return found


#: Windows: this process's job object that ends its members when it closes (end_with_this_process), made at first use.
_job = None
_job_lock = threading.Lock()

#: Windows: SetInformationJobObject's class of extended limits, its limit that ends every member when the job's last
#: handle closes, OpenProcess's rights that AssignProcessToJobObject needs, and QueryInformationJobObject's class of
#: its members' ids.
_EXTENDED_LIMIT_INFORMATION = 9
_PROCESS_ID_LIST = 3
_KILL_ON_JOB_CLOSE = 0x2000
_SET_QUOTA_AND_TERMINATE = 0x0100 | 0x0001

#: Windows: CreateProcess's flag that starts a child's first thread suspended (start's `job`), the thread snapshot
#: of CreateToolhelp32Snapshot, and OpenThread's right to resume one.
_SUSPENDED = 0x00000004
_SNAP_THREADS = 0x00000004
_SUSPEND_RESUME = 0x0002


def end_with_this_process(pid):
    """Have process `pid`, a child that serves only this process, end when this process ends, however it ends: killed
    from Task Manager or by os._exit too, when nothing of this process runs to end it (#2660: an ExifTool left running
    for two weeks by a writer killed hard). On Windows the child joins a job object of this process that ends its
    members when the job's handle closes, which Windows does when this process ends; the child's own children join it
    too; this process's own id puts this process in it, and with it every child it starts from then on, from its
first instruction (a child joined after it started may have started its own already: the venv's python.exe is a
    launcher that starts the interpreter). Raises OSError when Windows refuses. Elsewhere nothing: a child can be
    asked this only at its own start (PR_SET_PDEATHSIG), so the product asks it there (start's end_with_this), the tests'
    oracle has pyexiftool ask it of its ExifTool, and this process's own id (tools/run_tests.py's hold on its run) has
    no counterpart: a run killed there leaves what it started to end on its own. Never for a child meant to outlive
    this process: the server's indexer, the launcher's hand-over."""
    if os.name != "nt":
        return
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _assign(kernel32, _the_job(kernel32), pid)


def _assign(kernel32, job, pid):
    """Put process `pid` in the job `job` (a handle); raises OSError when Windows refuses."""
    import ctypes
    from ctypes import wintypes

    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(_SET_QUOTA_AND_TERMINATE, False, int(pid))
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not kernel32.AssignProcessToJobObject(job, handle):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel32.CloseHandle(handle)


def job_members():
    """The ids of the processes in this process's job (end_with_this_process) still running, this one among them once
    it joined: [int]. [] when it has made none, or elsewhere than Windows."""
    if os.name != "nt" or _job is None:
        return []
    return _members(_job)


def _members(job):
    """The ids of the processes in the job `job` (a handle) and the jobs nested in it, still running: [int]."""
    import ctypes
    from ctypes import wintypes

    class Listed(ctypes.Structure):
        _fields_ = [("NumberOfAssignedProcesses", wintypes.DWORD), ("NumberOfProcessIdsInList", wintypes.DWORD),
                    ("ProcessIdList", ctypes.c_size_t * 4096)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.QueryInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
                                                   ctypes.POINTER(wintypes.DWORD))
    listed = Listed()
    if not kernel32.QueryInformationJobObject(job, _PROCESS_ID_LIST, ctypes.byref(listed), ctypes.sizeof(listed),
                                              None):
        raise ctypes.WinError(ctypes.get_last_error())
    return [int(pid) for pid in listed.ProcessIdList[:listed.NumberOfProcessIdsInList]]


def _the_job(kernel32):
    """This process's job that ends its members when it closes; its handle is never closed (nor inherited): Windows
    closes it when this process ends."""
    global _job

    with _job_lock:
        if _job is not None:
            return _job
        _job = _new_job(kernel32, _KILL_ON_JOB_CLOSE)
        return _job


def _new_job(kernel32, limit_flags):
    """A new job object, its handle, with the limits `limit_flags` (0: none)."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    if limit_flags:
        limits = Extended()
        limits.BasicLimitInformation.LimitFlags = limit_flags
        if not kernel32.SetInformationJobObject(job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits),
                                                ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            kernel32.CloseHandle(job)
            raise error
    return job


class Job:
    """A job of processes (Windows; elsewhere it holds none): a child started into it (start's `job`), and every
    process that child starts, wherever it is in the tree -- its parent ended or not -- listed (members) and ended (end)
    apart from any other's. tools/run_tests.py starts each test file into one: a process a file left running is that
    file's, never another lane's. Nested in this process's job when it has one (end_with_this_process), which still
    ends them with this process; closing it (close) ends nothing."""

    def __init__(self):
        self._handle = None
        if os.name == "nt":
            import ctypes
            self._handle = _new_job(ctypes.WinDLL("kernel32", use_last_error=True), 0)

    def _hold(self, pid):
        import ctypes
        _assign(ctypes.WinDLL("kernel32", use_last_error=True), self._handle, pid)

    def members(self):
        """The ids of the processes in it still running: [int]."""
        return _members(self._handle) if self._handle else []

    def end(self):
        """End every process in it; returns their ids, as listed just before."""
        ended = self.members()
        if ended:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
            if not kernel32.TerminateJobObject(self._handle, 1):
                raise ctypes.WinError(ctypes.get_last_error())
        return ended

    def close(self):
        """Let go of it: what is left in it runs on."""
        if self._handle:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            kernel32.CloseHandle(self._handle)
            self._handle = None


def process_table():
    """{pid: (parent pid, image)} of every process now, from one snapshot of Windows' process table (Toolhelp32: a few
    milliseconds for the whole machine), or None when it cannot be read. A parent pid is what the process was given at
    its start: that parent may have ended since, and its id gone to another process (orphans() asks their starts)."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):   # PROCESSENTRY32W
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(Entry))
    kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(Entry))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    snapshot = kernel32.CreateToolhelp32Snapshot(_SNAP_PROCESSES, 0)
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return None
    found = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return found or None


#: CreateToolhelp32Snapshot's flag for the processes.
_SNAP_PROCESSES = 0x2


def _threads_of(pid):
    """The ids of process `pid`'s threads now, from one snapshot of the machine's threads. Raises OSError when no
    snapshot can be taken."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ThreadID", wintypes.DWORD),
                    ("th32OwnerProcessID", wintypes.DWORD), ("tpBasePri", wintypes.LONG),
                    ("tpDeltaPri", wintypes.LONG), ("dwFlags", wintypes.DWORD)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel32.Thread32First.argtypes = (wintypes.HANDLE, ctypes.POINTER(Entry))
    kernel32.Thread32Next.argtypes = (wintypes.HANDLE, ctypes.POINTER(Entry))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    snapshot = kernel32.CreateToolhelp32Snapshot(_SNAP_THREADS, 0)
    if snapshot in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    found = []
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(entry)
        more = kernel32.Thread32First(snapshot, ctypes.byref(entry))
        while more:
            if entry.th32OwnerProcessID == pid:
                found.append(entry.th32ThreadID)
            more = kernel32.Thread32Next(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return found


def _resume(pid):
    """Let the threads of process `pid` run: the first, of one started suspended. Raises OSError when there is none."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenThread.restype = wintypes.HANDLE
    kernel32.OpenThread.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.ResumeThread.restype = wintypes.DWORD
    kernel32.ResumeThread.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    threads = _threads_of(pid)
    for thread_id in threads:
        thread = kernel32.OpenThread(_SUSPEND_RESUME, False, thread_id)
        if not thread:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if kernel32.ResumeThread(thread) == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            kernel32.CloseHandle(thread)
    if not threads:
        raise OSError("process %d has no thread to resume" % pid)


def counts(pid):
    """What Windows counts of process `pid` now: {"handles", "threads", "private_mb"} -- its open handles
    (GetProcessHandleCount), its threads (the thread snapshot), its private bytes in MiB (GetProcessMemoryInfo's
    PrivateUsage) -- or None when it cannot be asked: it has ended, it is another user's, or this is not Windows.
    A figure that cannot be read is None, never a zero."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Memory(ctypes.Structure):   # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                "PrivateUsage")]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetProcessHandleCount.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.K32GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return None
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != _STILL_ACTIVE:
            return None
        handles, memory = wintypes.DWORD(), Memory()
        memory.cb = ctypes.sizeof(memory)
        found = {
            "handles": handles.value if kernel32.GetProcessHandleCount(handle, ctypes.byref(handles)) else None,
            "private_mb": (round(memory.PrivateUsage / 2 ** 20)
                           if kernel32.K32GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.cb) else None)}
    finally:
        kernel32.CloseHandle(handle)
    try:
        found["threads"] = len(_threads_of(int(pid))) or None
    except OSError:
        found["threads"] = None
    return found


def is_alive(pid):
    """Is there a process `pid`? Best effort; when in doubt, alive."""
    try:
        if os.name == "nt":
            out = run(["tasklist", "/FI", "PID eq %d" % int(pid), "/NH"],
                      capture_output=True, text=True, timeout=10).stdout
            return str(int(pid)) in out
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except Exception:
        return True


#: OpenProcess's right that names a process's image and reads its command line; NtQueryInformationProcess's class of
#: the command line (Windows 8.1 on), and the status it answers a buffer too small with.
_QUERY_LIMITED = 0x1000
_COMMAND_LINE_INFORMATION = 60
_INFO_LENGTH_MISMATCH = 0xC0000004


def command_lines(python_only=False):
    """{pid: command line} of every process running now that this user may ask about -- the python ones alone (an image
    named python*) when `python_only` -- or None when they cannot be listed. A caller that gets None does not know that
    nothing runs, and must act as though something did.

    On Windows each is read from the process itself (NtQueryInformationProcess): a few milliseconds for the machine.
    PowerShell's Win32_Process took a second or two at rest and, on a loaded machine (GitHub's runner, four test files
    at once, 2026-12-13), longer than the 30 s a look was given: a home a server still held was deleted, and a process
    waited for was never seen."""
    try:
        if os.name == "nt":
            return _windows_command_lines(python_only)
        lines = {}
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open("/proc/%s/cmdline" % entry, "rb") as handle:
                    words = handle.read().decode("utf-8", "replace").split("\0")
            except OSError:
                continue
            if words and words[0] and (not python_only or "python" in os.path.basename(words[0]).lower()):
                lines[int(entry)] = " ".join(word for word in words if word)
        return lines
    except Exception:
        return None


def python_command_lines():
    """The command line of every python process running now, [str] (a program's own folder is in its
    command line, wherever it was started from); None when they cannot be listed. What an install
    checks before it removes a version's folder: a server or a console program started before the
    records existed, or by hand, has no record to find it by (docs/findings.md, #756). A caller that
    gets None does not know that nothing runs, and must act as though something did."""
    found = command_lines(python_only=True)
    return None if found is None else [line.strip() for line in found.values() if line.strip()]


def _windows_command_lines(python_only):
    """command_lines on Windows: every process id (K32EnumProcesses), each opened for limited information -- one this
    user may not open (the system's, another user's) is not listed -- its image named and its command line read."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")
    kernel32.K32EnumProcesses.argtypes = (ctypes.POINTER(wintypes.DWORD), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD))
    ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    ntdll.NtQueryInformationProcess.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.ULONG,
                                                ctypes.POINTER(wintypes.ULONG))

    class Text(ctypes.Structure):   # UNICODE_STRING, at the head of what the command line's class answers
        _fields_ = [("Length", wintypes.USHORT), ("MaximumLength", wintypes.USHORT), ("Buffer", wintypes.LPVOID)]

    size = 4096
    while True:   # a list as long as the buffer may have been cut short: ask again with room to spare
        ids, needed = (wintypes.DWORD * size)(), wintypes.DWORD()
        if not kernel32.K32EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(needed)):
            raise ctypes.WinError(ctypes.get_last_error())
        if needed.value < ctypes.sizeof(ids):
            break
        size *= 2

    def line_of(handle):
        room = 2048
        for _ask in range(4):
            buffer, answered = ctypes.create_string_buffer(room), wintypes.ULONG()
            status = ntdll.NtQueryInformationProcess(handle, _COMMAND_LINE_INFORMATION, buffer, room,
                                                     ctypes.byref(answered)) & 0xFFFFFFFF
            if status == 0:
                text = Text.from_buffer(buffer)
                return ctypes.wstring_at(text.Buffer, text.Length // 2) if text.Buffer else ""
            if status != _INFO_LENGTH_MISMATCH:
                return None
            room = max(answered.value, room * 2)
        return None

    found, image = {}, ctypes.create_unicode_buffer(32768)
    for pid in ids[:needed.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = kernel32.OpenProcess(_QUERY_LIMITED, False, pid) if pid else None
        if not handle:
            continue
        try:
            if python_only:
                length = wintypes.DWORD(len(image))
                if not (kernel32.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(length))
                        and os.path.basename(image.value).lower().startswith("python")):
                    continue
            line = line_of(handle)
            if line is not None:
                found[pid] = line
        finally:
            kernel32.CloseHandle(handle)
    return found


def recorded_alive(record):
    """Is the process a record names -- {"pid", "started"}: its id and when it started
    (started()) -- still running? A record of an ended process whose id another now has is
    not: Windows reuses an id soon. The one test of the launcher's and the
    tests' records."""
    if not isinstance(record, dict) or not record.get("pid"):
        return False
    now = started(record["pid"])
    return now is not None and now == record.get("started")


#: 1970-01-01 as a Windows FILETIME (100 ns since 1601).
_EPOCH_AS_FILETIME = 116444736000000000


def began(started_at):
    """A started() of Windows as seconds since the epoch, as time.time() counts."""
    return (started_at - _EPOCH_AS_FILETIME) / 1e7


#: Windows: OpenProcess's right to read a process's times, and the exit code of one
#: still running.
_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259


def started(pid):
    """When process `pid` started, as a whole number that two processes given the same id
    one after the other do not share: Windows reuses an id soon after its process ends.
    None when there is no such process running, or its start cannot be read."""
    try:
        if os.name == "nt":
            return _started_on_windows(int(pid))
        return _stat(int(pid))[3]
    except Exception:
        return None


def _started_on_windows(pid):
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        code = wintypes.DWORD()
        # A process that has ended but whose handle another still holds is not running.
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != _STILL_ACTIVE:
            return None
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel32.CloseHandle(handle)
