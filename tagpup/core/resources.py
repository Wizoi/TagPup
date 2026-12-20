"""What the machine gives a tree of processes: its sockets, the Tcpip port events, a tree's snapshot, and the ceilings.

The System log held a dozen Tcpip port-exhaustion events in twelve days and nothing said whose sockets they were
(docs/plans/resource-health.md). Every layer now writes down what its tree used (tagpup.resource_records); this is how
it looks, through the tools Windows has, each run through tagpup.core.processes with a deadline -- no psutil:

- sockets(): one `netstat -anoq`, every TCP socket in every state (BOUND too, the `q`) and every UDP endpoint. A
  TIME_WAIT has no process (pid 0); it is a tree's when its local port is one the tree holds or listens on.
- tcpip_events(after): the System log's Tcpip events 4227 (a connection refused for a port in TIME_WAIT), 4231 (TCP's
  ephemeral ports ran out) and 4266 (UDP's), newer than a bookmark: the newest record id a caller has seen.
- snapshot(pids): a tree's sockets, children, handles, threads and private bytes, beside the system's totals, as a
  record holds them.
- CEILINGS and over(): every limit, its starting value and its layer, and which a snapshot is past; this PC's
  ceilings.json (CEILINGS_FILE, beside the records) changes any of them by its name, read at each check (overrides).
- orphans(checkout, kept): the development layer's sweep -- each process whose parent ended and whose command line
  names the checkout, a worktree of it or the project's Claude scratch folder, classed a shell or other, from one
  snapshot of Windows' process table (process_table) and one read of the command lines.

A look that fails says so -- `failed`, or `said` in a snapshot, with the figures None -- and is never read as zero.
The card is the models' owner's: tagpup.ml.gpu.card_use.
"""
import collections
import datetime
import math
import os
import re
import tempfile
import time
import xml.etree.ElementTree as ElementTree

from tagpup.core import processes

#: How long a tool is given (seconds): netstat answers in about 45 ms, wevtutil in about 40 (2026-12-20); one that
#: hangs on a busy machine is ended with its tree, and the look says so.
LOOK_DEADLINE = 20

#: Windows' ephemeral ports on the owner's PC, TCP and UDP alike (`netsh int ipv4 show dynamicport`, 2026-12-20):
#: 49152 and the 16,384 above it, the range a port-exhaustion event is about.
EPHEMERAL_FIRST = 49152

#: How long a closed connection stays in TIME_WAIT (TcpTimedWaitDelay, unset on the owner's PC: the default, 120 s):
#: the TIME_WAITs seen at one moment are the connections closed in the last two minutes.
TIME_WAIT_SECONDS = 120

TIME_WAIT, LISTENING = "TIME_WAIT", "LISTENING"

#: The Tcpip events of the System log that are about ports, and what each says.
TCPIP_EVENTS = {
    4227: "TCP could not open a connection: its port was still in TIME_WAIT.",
    4231: "TCP ran out of ephemeral ports.",
    4266: "UDP ran out of ephemeral ports.",
}

#: The System log's events at most one look returns, newest first.
EVENTS_AT_MOST = 100

#: One socket netstat listed: its protocol, its state (None for UDP), its local port, and its process (0 for a
#: TIME_WAIT, which no process holds).
Socket = collections.namedtuple("Socket", "proto state port pid")


def sockets():
    """Every socket on the machine now, from one `netstat -anoq`: {"sockets": [Socket]}, or {"failed": sentence}."""
    try:
        text = processes.output(["netstat", "-anoq"], deadline=LOOK_DEADLINE)
    except processes.NoAnswer as e:
        return {"failed": str(e)}
    return read_netstat(text)


def read_netstat(text):
    """netstat -anoq's text as {"sockets": [Socket]}; a TCP or UDP line it cannot read fails the whole look (an
    answer in another language, a format changed): {"failed": sentence}, never a count short of what was there."""
    found = []
    for line in text.splitlines():
        parts = line.split()
        if not parts or parts[0] not in ("TCP", "UDP"):
            continue
        try:
            if parts[0] == "TCP" and len(parts) == 5:
                found.append(Socket("TCP", parts[3], _port(parts[1]), int(parts[4])))
            elif parts[0] == "UDP" and len(parts) == 4:
                found.append(Socket("UDP", None, _port(parts[1]), int(parts[3])))
            else:
                raise ValueError(line)
        except ValueError:
            return {"failed": "netstat gave a line that could not be read: %r." % line.strip()}
    return {"sockets": found}


def _port(endpoint):
    """The port of `127.0.0.1:5000`, `[::1]:5000`, `[fe80::1%12]:5353`."""
    return int(endpoint.rpartition(":")[2])


def tcpip_events(after=None):
    """The System log's Tcpip port events (TCPIP_EVENTS) newer than record id `after` -- all there are, up to
    EVENTS_AT_MOST, when None -- newest first: {"events": [{"id", "at", "record", "said"}], "bookmark": the newest
    record id seen (`after` when none is new)}, or {"failed": sentence}."""
    query = "*[System[Provider[@Name='Tcpip'] and (%s)%s]]" % (
        " or ".join("EventID=%d" % number for number in sorted(TCPIP_EVENTS)),
        "" if after is None else " and EventRecordID>%d" % int(after))
    try:
        text = processes.output(["wevtutil", "qe", "System", "/q:" + query, "/rd:true", "/c:%d" % EVENTS_AT_MOST,
                                 "/f:xml"], deadline=LOOK_DEADLINE)
    except processes.NoAnswer as e:
        return {"failed": str(e)}
    return read_events(text, after)


def read_events(text, after=None):
    """wevtutil's XML of events (one <Event> after another, no root) as tcpip_events answers; text it cannot read is
    {"failed": sentence}."""
    space = "{http://schemas.microsoft.com/win/2004/08/events/event}"
    try:
        root = ElementTree.fromstring("<Events>%s</Events>" % text)
        events = []
        for event in root.iter(space + "Event"):
            system = event.find(space + "System")
            number = int(system.find(space + "EventID").text)
            moment = datetime.datetime.fromisoformat(system.find(space + "TimeCreated").get("SystemTime"))
            events.append({"id": number, "at": moment.astimezone().isoformat(timespec="seconds"),
                           "record": int(system.find(space + "EventRecordID").text),
                           "said": TCPIP_EVENTS.get(number, "Tcpip event %d." % number)})
    except (ElementTree.ParseError, AttributeError, TypeError, ValueError) as e:
        return {"failed": "wevtutil's events could not be read (%s)." % e}
    events.sort(key=lambda event: event["record"], reverse=True)
    return {"events": events, "bookmark": events[0]["record"] if events else after}


def snapshot(pids, began=None, looked=None):
    """A tree's use of the machine now, as a record holds it. `pids`: the tree's processes, its root first (one
    list: Job.members() or started_here(), never both added up); `began`: its time.time() at start, for `seconds`;
    `looked`: a sockets() answer of this moment, so that two trees are judged against one netstat.
    {"tcp": {state: n} (TIME_WAIT apart), "time_wait": n (pid 0, on the tree's own ports: the SERVER-side figure only, a TIME_WAIT left by closing an
    outgoing connection is on an ephemeral port no tree holds and is in `system` alone; and while two trees share a
    port, as at a hand-over, each reads the port's whole figure, not its own share), "udp": n,
    "listening": [port], "children": n, "handles": n and "threads": n (the most in one process of the tree),
    "private_mb": n (the tree's), "seconds": n, "system": {"tcp": {state: n}, "udp": n, "tcp_ephemeral": n,
    "udp_ephemeral": n}, "said": None or what could not be looked at}. A figure not looked at is None."""
    pids = [int(pid) for pid in pids]
    found = {"tcp": None, "time_wait": None, "udp": None, "listening": None, "children": max(0, len(pids) - 1),
             "handles": None, "threads": None, "private_mb": None,
             "seconds": None if began is None else round(time.time() - began), "system": None, "said": None}
    failed = []
    looked = sockets() if looked is None else looked
    if "failed" in looked:
        failed.append(looked["failed"])
    else:
        found.update(_tree_sockets(looked["sockets"], set(pids)))
    answered = [figures for figures in (processes.counts(pid) for pid in pids) if figures]
    if answered:
        for name in ("handles", "threads"):
            values = [figures[name] for figures in answered if figures[name] is not None]
            found[name] = max(values) if values else None
        values = [figures["private_mb"] for figures in answered if figures["private_mb"] is not None]
        found["private_mb"] = sum(values) if values else None
    else:
        failed.append("No process of the tree could be asked for its handles, threads and memory.")
    found["said"] = " ".join(failed) or None
    return found


def _tree_sockets(listed, pids):
    ours = [socket for socket in listed if socket.pid in pids]
    ports = {socket.port for socket in ours}
    tcp = collections.Counter(socket.state for socket in ours if socket.proto == "TCP" and socket.state != TIME_WAIT)
    time_wait = sum(1 for socket in listed if socket.state == TIME_WAIT and (socket.pid in pids or
                                                                           (socket.pid == 0 and socket.port in ports)))
    system_tcp = collections.Counter(socket.state for socket in listed if socket.proto == "TCP")
    return {"tcp": dict(tcp), "time_wait": time_wait, "udp": sum(1 for socket in ours if socket.proto == "UDP"),
            "listening": sorted({socket.port for socket in ours if socket.state == LISTENING}),
            "system": {"tcp": dict(system_tcp), "udp": sum(1 for socket in listed if socket.proto == "UDP"),
                       "tcp_ephemeral": sum(1 for socket in listed
                                            if socket.proto == "TCP" and socket.port >= EPHEMERAL_FIRST),
                       "udp_ephemeral": sum(1 for socket in listed
                                            if socket.proto == "UDP" and socket.port >= EPHEMERAL_FIRST)}}


#: The layers a record is written in (docs/plans/resource-health.md, "The three layers").
DEV, TEST, PROD = "dev", "test", "prod"
LAYERS = (DEV, TEST, PROD)

#: One limit: its name, the layers it holds in, its starting value, and whether a tree past it may be stopped (the
#: system's totals are recorded and warned, never acted on: other programs hold most of them).
Ceiling = collections.namedtuple("Ceiling", "limit layers value acts")

#: Every limit, the one table (docs/plans/resource-health.md, "Ceilings, starting values": each at least ten times the
#: in-use peak RH5 measured on 2026-12-20 and at most a quarter of what Windows allows; the measured figures beside each).
#: One tree unless the name says otherwise. These are the defaults: this PC's ceilings.json changes any of them.
CEILINGS = (
    Ceiling("tcp_held", LAYERS, 2000, True),             # TCP sockets held, every state but TIME_WAIT; server 30
    Ceiling("time_wait", LAYERS, 4000, True),            # TIME_WAIT on the tree's ports; server 5
    Ceiling("time_wait_churn", LAYERS, 1500, True),      # connections closed a minute, two samples running; server 2
    Ceiling("udp", LAYERS, 200, True),                   # UDP endpoints; 0
    Ceiling("children", LAYERS, 200, True),              # child processes alive; server 7, a test file 11
    Ceiling("handles", LAYERS, 40000, True),             # handles in one process; server 873, a test run 3,749
    Ceiling("threads", LAYERS, 2000, True),              # threads in one process; server 105, a test file 40
    Ceiling("private_mb", (TEST,), 8 * 1024, True),      # private bytes of a test file's tree; 691 MB
    Ceiling("private_mb", (PROD,), 24 * 1024, True),     # a server child's tree: an index 11 GB; a quarter of 96 GB
    Ceiling("seconds", (TEST,), 600, True),              # a test file's wall time (run_tests.FILE_TIMEOUT); 24 s
    Ceiling("seconds", (DEV,), 3600, True),              # an orphan under the checkout
    Ceiling("system_tcp_ephemeral", LAYERS, 4000, False),   # the machine's TCP in the ephemeral range; 680 in use
    Ceiling("system_udp_ephemeral", LAYERS, 4000, False),   # the machine's UDP in the ephemeral range; 87 in use
)

#: This PC's own ceilings, in the records' folder (tagpup.resource_records.folder): a JSON object of limits by their
#: names in CEILINGS, each a number for every layer it holds in or an object of numbers by layer, as
#: {"tcp_held": 3000, "seconds": {"test": 900}}. Read at each check (resource_records.Writer.ceilings): no restart.
CEILINGS_FILE = "ceilings.json"

#: What share of a ceiling is "near" it: a warning, never a stop.
NEAR = 0.5

#: The limits a state is judged by that are no ceiling: warned, never a stop (the server's watch,
#: tagpup.jobs.resource_watch; docs/plans/resource-health.md, "The card" and growth). RH5 kept them (2026-12-20): in
#: use the card's total ran from 576 to 9,994 MiB with the owner's own GPU work and no TagPup work, which no margin of
#: CARD_OVER_MB tells from TagPup's.
#: The card: this process's memory_reserved() above 0 with no work under way for CARD_RESERVED_SECONDS; the card's used
#: total above its baseline by more than CARD_OVER_MB for CARD_OVER_SECONDS while no TagPup work is under way.
CARD_RESERVED_SECONDS = 120

#: How the server is named in the resource records (a `tree` entry's `what`).
SERVER = "server"
CARD_OVER_MB = 512
CARD_OVER_SECONDS = 600
#: Growth: a figure of the tree rising over GROWTH_WINDOW seconds of no work under way, by more than GROWTH_SHARE of
#: where it began and by at least its GROWTH_FLOOR (a socket or two more is not growth), the least of GROWTH_SAMPLES
#: looks at each end (one high look is not growth).
GROWTH_WINDOW = 6 * 3600
GROWTH_SHARE = 0.5
GROWTH_FLOOR = {"handles": 100, "threads": 10, "private_mb": 64, "tcp_held": 10}
GROWTH_SAMPLES = 3


def overrides(read):
    """This PC's changes to CEILINGS from what its CEILINGS_FILE held (`read`, the parsed JSON; None: no file):
    ({(limit, layer): value}, [a sentence for each entry ignored]). A name CEILINGS does not have, a layer the limit
    does not hold in, or a value that is not a positive number is ignored, and the default holds."""
    if read is None:
        return {}, []
    if not isinstance(read, dict):
        return {}, ["%s holds no object of limits: ignored." % CEILINGS_FILE]
    holds = collections.defaultdict(set)
    for ceiling in CEILINGS:
        holds[ceiling.limit].update(ceiling.layers)
    found, ignored = {}, []
    for limit, given in read.items():
        if limit not in holds:
            ignored.append("No limit %r: ignored." % (limit,))
            continue
        for layer, value in (given.items() if isinstance(given, dict) else ((one, given) for one in holds[limit])):
            if layer not in holds[limit]:
                ignored.append("%s holds in no layer %r: ignored." % (limit, layer))
            elif isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < math.inf:
                ignored.append("%s: %r is not a positive number: ignored." % (limit, value))
            else:
                found[(limit, layer)] = value
    return found, ignored


def in_force(layer, changed=None):
    """The ceilings of `layer` as they hold now: [{"limit", "ceiling", "acts", "from"}], `from` "file" for one
    `changed` (overrides' answer) sets, else "default"."""
    changed = changed or {}
    return [{"limit": ceiling.limit, "ceiling": changed.get((ceiling.limit, layer), ceiling.value),
             "acts": ceiling.acts, "from": "file" if (ceiling.limit, layer) in changed else "default"}
            for ceiling in CEILINGS if layer in ceiling.layers]


def over(snapshot, layer, earlier=None, at=1.0, changed=None):
    """The ceilings of `layer` that `snapshot` is past -- or, with `at` NEAR, half way to -- as [{"limit", "value",
    "ceiling", "acts", "from"}]: the value used, and whether it is the default or this PC's file's (`changed`,
    overrides' answer, which the caller reads at each check). `earlier`, the tree's snapshot before this one, is
    needed for the churn of TIME_WAITs (two samples running). A figure that was not looked at (None) is past nothing:
    a failed look is not a healthy one either, and its record says so."""
    found = []
    for ceiling in in_force(layer, changed):
        value = _value(ceiling["limit"], snapshot, earlier)
        if value is not None and value >= ceiling["ceiling"] * at:
            found.append(dict(ceiling, value=value))
    return found


def tcp_held(snapshot):
    """TCP sockets held: the sum of the snapshot's `tcp` states (TIME_WAIT apart); None when it was not looked at. The
    one place the rule is spelled: the ceiling, the graph's point and the exhaustion sentence read it here."""
    held = snapshot.get("tcp")
    if not isinstance(held, dict):
        return None
    return sum(n for n in held.values() if isinstance(n, (int, float)) and not isinstance(n, bool))


def past_said(past, word="past"):
    """What a tree past ceilings is told, the one sentence every layer's stop writes: `tcp_held 25, past its ceiling of
    10 (this PC's ceilings.json)` for each of over()'s answer, joined; `word` "half way to" for one at NEAR."""
    return "; ".join("%s %s, %s its ceiling of %s (%s)" % (
        one["limit"], "{:,}".format(round(one["value"])), word, "{:,}".format(round(one["ceiling"])),
        "this PC's ceilings.json" if one["from"] == "file" else "the default") for one in past)


def _value(limit, snapshot, earlier):
    if limit == "tcp_held":
        return tcp_held(snapshot)
    if limit == "time_wait_churn":
        rates = [_churn(one) for one in (snapshot, earlier or {})]
        return None if None in rates else min(rates)
    if limit.startswith("system_"):
        return (snapshot.get("system") or {}).get(limit[len("system_"):])
    return snapshot.get(limit)


def _churn(snapshot):
    """Connections closed a minute: the TIME_WAITs seen now are those closed in the last TIME_WAIT_SECONDS."""
    count = snapshot.get("time_wait")
    return None if count is None else round(count * 60 / TIME_WAIT_SECONDS)


# ---- The orphan sweep: the development layer -------------------------------------------------------------------------

#: The images of a shell or a sleep, classed SHELL: the only orphans a ceiling may ever end (docs/plans/resource-health.md,
#: "What a ceiling stops"). Every other is OTHER, recorded and never ended: a repo-run server, which the launcher started
#: and left, lives for days with no parent, and so does a CLI index from a console since closed.
SHELL_IMAGES = frozenset({"bash.exe", "sh.exe", "cmd.exe", "powershell.exe", "sleep.exe"})
SHELL, OTHER, BOUNDED = "shell", "other", "bounded"

#: What a tree of a SHELL may hold besides shells: a sleep, a ping and the console host, the loops' own waiting. A tree holding more (a
#: python: an index a dead session's background shell runs) is OTHER, because ending the shell ends it too.
SHELL_TREE_IMAGES = SHELL_IMAGES | {"ping.exe", "conhost.exe"}

#: Which folder an orphan's command line named: the checkout, a worktree of it, or a Claude scratch folder of either.
CHECKOUT, WORKTREE, SCRATCH = "checkout", "worktree", "scratch"

#: The most orphans one sweep names, the oldest first; a sweep that found more says it was cut.
ORPHANS_AT_MOST = 200

#: 1970-01-01 as a Windows FILETIME (100 ns since 1601): processes.started() made an age.
_EPOCH_AS_FILETIME = 116444736000000000


def folders(checkout):
    """The folders a development process of `checkout` names, the longest first: ([(folder, word)], said) -- the
    checkout (the main worktree), each worktree `git worktree list` gives, and the Claude scratch folder of each
    (Claude Code's, in the system's temporary folder: `claude\\<the folder's path, each character but a letter or a
    digit a dash>`); `said` None, or the sentence why only `checkout` was looked for (git missing, or failing)."""
    trees, said = [], None
    try:
        text = processes.output(["git", "-C", checkout, "worktree", "list", "--porcelain"], deadline=LOOK_DEADLINE)
        trees = [line[len("worktree "):].strip() for line in text.splitlines() if line.startswith("worktree ")]
    except processes.NoAnswer as e:
        said = "The worktrees could not be listed (%s): only the checkout was looked for." % e
    trees = trees or [checkout]
    found = {}
    for number, tree in enumerate(trees):
        found.setdefault(_spelled(tree), (os.path.normpath(tree), CHECKOUT if number == 0 else WORKTREE))
    scratch = os.path.join(tempfile.gettempdir(), "claude")
    for tree, _word in list(found.values()):
        folder = os.path.join(scratch, re.sub(r"[^A-Za-z0-9]", "-", tree))
        found.setdefault(_spelled(folder), (folder, SCRATCH))
    return sorted(found.values(), key=lambda entry: len(entry[0]), reverse=True), said


def _spelled(path):
    """`path` as named() compares it: lower case, one forward slash between names."""
    return re.sub(r"[\\/]+", "/", os.path.normpath(path).lower()).rstrip("/")


def named(line, looked_for):
    """The word of the first of `looked_for` (folders()) that command line `line` names -- with back or forward
    slashes, or as Git Bash spells a drive (/c/src/...) -- or None. A folder named only as the start of a longer name
    (`TagPup-public` for `TagPup`) is not named."""
    text = re.sub(r"[\\/]+", "/", line.lower())
    for folder, word in looked_for:
        spelled = _spelled(folder)
        spellings = [spelled] + (["/" + spelled[0] + spelled[2:]] if re.match(r"^[a-z]:/", spelled) else [])
        if any(re.search(re.escape(spelling) + r"(?![\w.-])", text) for spelling in spellings):
            return word
    return None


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


def tree_of(pid, table):
    """`pid` and every process under it in `table` (process_table()), `pid` first: each child of a process in it by
    _started_under. The one tree of the watch, its stops (end_tree) and the sweep."""
    children = collections.defaultdict(list)
    for child, (parent, _image) in table.items():
        if child != parent:
            children[parent].append(child)
    found, waiting = [], [int(pid)]
    while waiting:
        one = waiting.pop(0)
        if one in found:
            continue
        found.append(one)
        waiting.extend(child for child in children.get(one, ())
                       if _started_under(processes.started(child), one, table))
    return found


def orphans(checkout, kept=None):
    """The development layer's sweep: each process now whose parent ended -- its parent's id held by no process, or by
    one that started after it (Windows reuses an id soon: that one is not its parent) -- and whose command line names
    `checkout`, a worktree of it or a Claude scratch folder of either (folders()). The oldest first, at most
    ORPHANS_AT_MOST.

    `kept`, {pid: why}: what the sweep never ends, named by its caller -- core reads neither the server registry
    (tagpup.launcher.running) nor a library's running job_runs rows. An orphan is kept when it or a process under it is
    named: the venv's python.exe is a launcher, and the server the registry names is the child of the orphan.

    {"orphans": [{"tree": {"pid", "what", "started"}, "class": SHELL or OTHER, "under": CHECKOUT, WORKTREE or SCRATCH,
    "seconds": its age, "kept": None or why, "said": a sentence naming no folder}], "folders": how many were looked for,
    "said": None or why only the checkout was, "cut": True when more than ORPHANS_AT_MOST were found} -- the fields of
    a `child` record -- or {"failed": sentence}: never an empty list for a look that did not happen."""
    table = process_table()
    if table is None:
        return {"failed": "Windows' process table could not be read: no orphan was looked for."}
    lines = processes.command_lines()
    if lines is None:
        return {"failed": "The processes' command lines could not be read: no orphan was looked for."}
    looked_for, said = folders(checkout)
    kept = {int(pid): why for pid, why in (kept or {}).items()}
    found = []
    for pid, line in lines.items():
        under = named(line, looked_for) if pid in table else None
        began = processes.started(pid) if under else None   # None too for one ended since the listing
        if began is not None and not _started_under(began, table[pid][0], table):
            found.append((began, pid, under))
    found.sort()
    listed = [_orphan(pid, began, under, table, kept) for began, pid, under in found[:ORPHANS_AT_MOST]]
    return {"orphans": listed, "folders": len(looked_for), "said": said, "cut": len(found) > ORPHANS_AT_MOST}


def _started_under(began, parent, table):
    """Whether a process started at `began` (processes.started) is a child of `parent`, the parent id it was given: that
    process still runs and started before it. A process whose parent ended keeps that parent's id, and Windows gives
    the id to a new process soon: that one is no parent of it. A start that cannot be read (a process ended since the
    table) makes no child."""
    if began is None or parent not in table:
        return False
    parent_began = processes.started(parent)
    return parent_began is not None and parent_began <= began


def _orphan(pid, began, under, table, kept):
    image = table[pid][1]
    kind, because = _class(pid, table)
    what = os.path.splitext(image)[0].lower()
    seconds = max(0, round(time.time() - (began - _EPOCH_AS_FILETIME) / 1e7))
    why = next((kept[one] for one in tree_of(pid, table) if one in kept), None)
    age = "%d min" % (seconds // 60) if seconds < 7200 else "%d h" % (seconds // 3600)
    return {"tree": {"pid": pid, "what": what, "started": began}, "class": kind, "under": under, "seconds": seconds,
            "kept": why, "said": "An orphan %s (%s) under the %s, %s old: its parent ended%s%s." % (
                "shell" if kind == SHELL else "process", what, under, age, "; kept, %s" % why if why else "",
                "; %s" % because if because else "")}


def _class(pid, table):
    """(SHELL, OTHER or BOUNDED, why not a shell or None) of an orphan. SHELL only when it is a shell or a sleep and every
    process under it is a shell, a sleep, a ping or a console host: a tree holding a python is an index or a server, never ended with a
    loop. BOUNDED: a `timeout` is its root, its parent or its sibling (MSYS `timeout` forks and its stub ends, so the
    shell it runs is an orphan of a gone parent while its deadline lives): the loop ends by itself."""
    image = table[pid][1].lower()
    parent = table[pid][0]
    if image == "timeout.exe" or any(
            one_image.lower() == "timeout.exe" and (one == parent or one_parent == parent)
            for one, (one_parent, one_image) in table.items() if one != pid):
        return BOUNDED, "it carries a deadline (timeout) and ends by itself"
    if image not in SHELL_IMAGES:
        return OTHER, None
    if any(table[one][1].lower() not in SHELL_TREE_IMAGES for one in tree_of(pid, table) if one in table):
        return OTHER, "a program other than a shell runs under it"
    return SHELL, None
