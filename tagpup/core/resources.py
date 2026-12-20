"""What the machine gives a tree of processes: its sockets, the Tcpip port events, a tree's snapshot, and the ceilings.

The owner (2026-12-20): ports, UDP, TCP and the card are to be checked in development, testing and production, so
that they stay managed and healthy (docs/plans/resource-health.md). The System log held a dozen Tcpip port-exhaustion
events in twelve days and nothing said whose sockets they were. Every layer now writes down what its tree used
(tagpup.resource_records); this module is how it looks, through the tools Windows already has, each run through
tagpup.core.processes with a deadline -- no psutil:

- sockets(): one `netstat -anoq`, every TCP socket in every state (BOUND too, the `q`) and every UDP endpoint. A
  TIME_WAIT has no process (pid 0); it is a tree's when its local port is one the tree holds or listens on.
- tcpip_events(after): the System log's Tcpip events 4227 (a connection refused for a port in TIME_WAIT), 4231 (TCP's
  ephemeral ports ran out) and 4266 (UDP's), newer than a bookmark: the newest record id a caller has seen.
- snapshot(pids): a tree's sockets, children, handles, threads and private bytes, beside the system's totals, as a
  record holds them.
- CEILINGS and over(): every limit, its starting value and its layer, and which a snapshot is past.

A look that fails says so -- `failed`, or `said` in a snapshot, with the figures None -- and is never read as zero.
The card is the models' owner's: tagpup.ml.gpu.card_use.
"""
import collections
import datetime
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
    if not found:
        return {"failed": "netstat listed no socket."}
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
    list: Job.members() or started_here(), never both added up). `began`: when the tree started (time.time()), for
    its `seconds`. `looked`: a sockets() answer already taken this moment, so that two trees judged together are
    judged against one netstat.

    {"tcp": {state: n} (TIME_WAIT apart), "time_wait": n (pid 0, on the tree's own ports), "udp": n,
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
#: measured normal and at most a quarter of what Windows allows; RH5 measures and sets them). One tree unless the name
#: says otherwise.
CEILINGS = (
    Ceiling("tcp_held", LAYERS, 2000, True),             # TCP sockets held, every state but TIME_WAIT; server 24
    Ceiling("time_wait", LAYERS, 4000, True),            # TIME_WAIT on the tree's ports; system 46
    Ceiling("time_wait_churn", LAYERS, 1500, True),      # connections closed a minute, two samples running
    Ceiling("udp", LAYERS, 200, True),                   # UDP endpoints; 0
    Ceiling("children", LAYERS, 64, True),               # child processes alive; server 0-2
    Ceiling("handles", LAYERS, 20000, True),             # handles in one process; server 814
    Ceiling("threads", LAYERS, 1000, True),              # threads in one process; server 102
    Ceiling("private_mb", (TEST,), 6 * 1024, True),      # private bytes of a test file's tree
    Ceiling("private_mb", (PROD,), 16 * 1024, True),     # private bytes of a server child's tree
    Ceiling("seconds", (TEST,), 600, True),              # a test file's wall time (tools/run_tests.py FILE_TIMEOUT)
    Ceiling("seconds", (DEV,), 3600, True),              # an orphan under the checkout
    Ceiling("system_tcp_ephemeral", LAYERS, 8000, False),   # the machine's TCP in the ephemeral range; 423 in all
    Ceiling("system_udp_ephemeral", LAYERS, 4000, False),   # the machine's UDP in the ephemeral range; 64 in all
)

#: What share of a ceiling is "near" it: a warning, never a stop.
NEAR = 0.5


def over(snapshot, layer, earlier=None, at=1.0):
    """The ceilings of `layer` that `snapshot` is past -- or, with `at` NEAR, half way to -- as [{"limit", "value",
    "ceiling", "acts"}]. `earlier`, the tree's snapshot before this one, is needed for the churn of TIME_WAITs (two
    samples running). A figure that was not looked at (None) is past nothing: a failed look is not a healthy one
    either, and its record says so."""
    found = []
    for ceiling in CEILINGS:
        if layer not in ceiling.layers:
            continue
        value = _value(ceiling.limit, snapshot, earlier)
        if value is not None and value >= ceiling.value * at:
            found.append({"limit": ceiling.limit, "value": value, "ceiling": ceiling.value, "acts": ceiling.acts})
    return found


def _value(limit, snapshot, earlier):
    if limit == "tcp_held":
        return None if snapshot.get("tcp") is None else sum(snapshot["tcp"].values())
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
