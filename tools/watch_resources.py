"""Watch what TagPup's processes use of the machine, and sweep the orphans a development session left behind.

docs/plans/resource-health.md, RH3 (the development layer). A Claude session that died left four `until ...; do sleep
N; done` loops polling for two days (2026-12-20), and nothing said so; RH5 measures an idle hour of the installed
server with this.

    .venv/Scripts/python.exe tools/watch_resources.py --sweep
        One look for the orphans of this checkout (tagpup.core.resources.orphans): each process whose parent ended and
        whose command line names the checkout, a worktree of it or the project's Claude scratch folder, classed a shell
        or other. Each is a `child` record of layer dev in the machine's resource folder (dev-sweep-<pid>), the sweep
        one `sample`; a line printed for each. Records only: nothing is ended (RH6 adds the ceiling, for shells alone).

    .venv/Scripts/python.exe tools/watch_resources.py --seconds 3600 --server --out idle.jsonl
        A sample every INTERVAL seconds for N seconds: the TagPup processes found by their command lines (the python
        ones naming the checkout, a worktree or the installed copy, and every process under them: the venv's python.exe
        is a launcher, and the interpreter it starts names no folder), with --server each registered server's tree (the
        servers registry, tagpup.launcher), the machine's socket totals, the card (tagpup.ml.gpu.card_use), and whether a
        test run held RUN_LOCK (tools/run_tests.py) at that moment. Each sample a JSON line in --out (a new file: one
        there already is refused, a measurement never written over; its size bounded by --seconds); the peaks printed
        at the end. A sample that ran past the next one's time skips it and says how many it skipped (`late`).

Read-only on everything it watches: it reads the process table, the registry, the libraries' running jobs (read-only),
the card's holder and the test run's holder record, and takes no lock. What it starts -- netstat, nvidia-smi, git, each
with a deadline and ended with its tree past it -- is ended when it stops, however it stops (Ctrl+C too).
"""
import argparse
import datetime
import json
import os
import re
import socket
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from tagpup.core import math_threads  # noqa: E402

math_threads.use(math_threads.LOOKING)   # first: before anything loads numpy (tagpup.core.math_threads)

import run_tests  # noqa: E402

from tagpup import config, launcher, resource_records  # noqa: E402
from tagpup.core import processes, resources  # noqa: E402
from tagpup.ml import gpu  # noqa: E402
from tagpup.store import file_journal, job_runs  # noqa: E402

#: Seconds between two samples.
INTERVAL = 5

#: What the TagPup processes' command lines name besides the development folders: the installed copy.
INSTALLED = "installed"


def kept():
    """{pid: why} the sweep never ends, each source named here: every server in the servers registry
    (tagpup.launcher.running), and the live owner of every running job_runs row of the home's libraries, read-only;
    and the sentences of what could not be read."""
    found = {record["pid"]: "a server of the registry" for record in launcher.running()}
    said = []
    folder = config.data_dir()
    names = sorted(name for name in os.listdir(folder) if name.endswith(".db")) if os.path.isdir(folder) else []
    for name in names:
        try:
            runs = job_runs.under_way(os.path.join(folder, name))
        except (OSError, sqlite3.Error) as e:
            said.append("The running jobs of a library could not be read (%s)." % type(e).__name__)
            continue
        for run in runs:
            host, pid, _start = file_journal.owner_parts(run.owner or "")
            if pid and host == socket.gethostname() and file_journal.owner_alive(run.owner):
                found.setdefault(pid, "the owner of a running job")
    return found, said


def sweep(checkout=ROOT, say=print):
    """One look for the orphans of `checkout` (this one's, unless told), written as records (layer dev, source
    `sweep`): 0, or 1 when the look failed."""
    held, unread = kept()
    found = resources.orphans(checkout, held)
    writer = resource_records.Writer(resources.DEV, "sweep")
    if "failed" in found:
        writer.write(resource_records.SAMPLE, children=None, said=found["failed"])
        say(found["failed"])
        return 1
    kept_ones = [orphan for orphan in found["orphans"] if orphan["kept"]]
    named = [orphan for orphan in found["orphans"] if not orphan["kept"]]
    for orphan in named:   # a kept one (the live server) is counted, not written each sweep
        writer.write(resource_records.CHILD, **orphan)
    cut = "More than %d orphans: the oldest %d are named." % ((resources.ORPHANS_AT_MOST,) * 2) if found["cut"] else None
    said = " ".join(sentence for sentence in [found["said"], *unread, cut] if sentence) or None
    shells = sum(1 for orphan in named if orphan["class"] == resources.SHELL)
    writer.write(resource_records.SAMPLE, children=len(named), kept=len(kept_ones), said=said)
    say("%d orphan(s) under %d folder(s): %d shell, %d other or bounded, %d kept." % (
        len(found["orphans"]), found["folders"], shells, len(named) - shells, len(kept_ones)))
    for orphan in found["orphans"]:
        say("  %(pid)8d  " % orphan["tree"] + orphan["said"])
    if said:
        say(said)
    say("Recorded in %s." % writer.path())
    return 0


def run_lock_held():
    """Did a test run hold RUN_LOCK at this moment, as the record its holder writes beside it says? Read, never the lock
    taken: taking it even a moment would make a run starting then wait. None when the record cannot be read."""
    try:
        with open(run_tests.RUN_LOCK + ".holder.json", encoding="utf-8") as handle:
            return processes.recorded_alive(json.load(handle))
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return None


def _role(line):
    """The module or script a python command line runs -- `tagpup.mcp`, `tagpup_web.py` -- without its folder."""
    found = re.search(r"-m\s+([\w.]+)|([\w.-]+\.py)\b", line)
    return (found.group(1) or found.group(2)) if found else None


def _image(table, pid):
    """A process's program, as the process table names it: `ffmpeg`, `python`."""
    return os.path.splitext(table.get(pid, (None, ""))[1])[0].lower() or None


def _measurer(table):
    """This process and every one under it, with the venv's python.exe launcher above it (the same program, and it names
    the checkout too): the watcher is not one of the processes it measures."""
    top = os.getpid()
    while table and _image(table, table.get(top, (None, ""))[0]) == "python":
        top = table[top][0]
    return set(resources.tree_of(top, table)) if table else {os.getpid()}


def sample(looked_for, server, late=0):
    """One sample as a JSON-able dict (the record's shape, docs/plans/resource-health.md)."""
    table = resources.process_table() or {}
    lines = processes.command_lines(python_only=True) or {}
    ours = [pid for pid, line in lines.items() if resources.named(line, looked_for)]
    ours = {one for pid in ours for one in resources.tree_of(pid, table)} if table else set(ours)
    ours = sorted(ours - _measurer(table))   # not the measurer
    looked = resources.sockets()
    tagpup = resources.snapshot(ours, looked=looked)
    del tagpup["children"]   # the TagPup processes are not one tree
    found = {"t": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "late": late,
             "run_lock_held": run_lock_held(), "system": tagpup.pop("system"),
             "tagpup": dict(tagpup, processes=[{"pid": pid, "what": _role(lines.get(pid, "")) or _image(table, pid)}
                                              for pid in ours])}
    watched = set(ours)
    if server:
        found["servers"] = []
        for record in launcher.running():
            tree = resources.tree_of(record["pid"], table) if table else [record["pid"]]
            watched.update(tree)
            found["servers"].append(dict(resources.snapshot(tree, looked=looked), pid=record["pid"],
                                         ports=sorted(set((record.get("ports") or {}).values())),
                                         version=record.get("version")))
    card = gpu.card_use()
    found["gpu"] = {"used_mb": card["used_mb"], "total_mb": card["total_mb"],
                    "ours_on_card": None if card["on_card"] is None else sorted(watched & set(card["on_card"])),
                    "turn": card["holder"], "said": card["said"]}
    return found


def watch(seconds, server=False, out=None, taken=None, say=print):
    """Sample every INTERVAL seconds for `seconds`, each added to `taken` (a list: what a Ctrl+C leaves is kept) and a
    line in `out`, a new file, when given. The samples taken."""
    looked_for, said = resources.folders(ROOT)
    looked_for = looked_for + [(launcher.default_installed(), INSTALLED)]
    if said:
        say(said)
    say("The watcher's own process and its children are not counted among the TagPup processes.")
    taken = [] if taken is None else taken
    handle = open(out, "x", encoding="utf-8") if out else None
    try:
        began, slot, late = time.monotonic(), 0, 0
        while slot * INTERVAL < seconds:
            wait = began + slot * INTERVAL - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            found = sample(looked_for, server, late)
            taken.append(found)
            if handle:
                handle.write(json.dumps(found, separators=(",", ":")) + "\n")
                handle.flush()
            due = int((time.monotonic() - began) // INTERVAL) + 1
            late, slot = max(0, due - slot - 1), max(slot + 1, due)
    finally:
        if handle:
            handle.close()
    return taken


def _peak(samples, *path):
    values = []
    for found in samples:
        for step in path:
            found = found.get(step) if isinstance(found, dict) else None
        if isinstance(found, dict):   # sockets by state: the sum
            found = sum(found.values())
        if found is not None:
            values.append(found)
    return max(values) if values else None


def summary(samples):
    """The peaks of `samples`, as lines to print."""
    lines = ["%d sample(s), %d skipped as late, %d while a test run held RUN_LOCK." % (
        len(samples), sum(found["late"] for found in samples), sum(1 for found in samples if found["run_lock_held"]))]
    for title, path in (("TagPup processes", ("tagpup",)), ("System", ("system",))):
        lines.append("%s, peaks: %s" % (title, ", ".join("%s %s" % (name, _peak(samples, *path, name))
                                                       for name in ("tcp", "time_wait", "udp", "handles", "threads",
                                                                    "private_mb", "tcp_ephemeral", "udp_ephemeral")
                                                       if any(name in (found.get(path[0]) or {}) for found in samples))))
    for number in range(max((len(found.get("servers") or ()) for found in samples), default=0)):
        servers = [{"server": found["servers"][number]} for found in samples if len(found.get("servers") or ()) > number]
        lines.append("Server %d, peaks: %s" % (number + 1, ", ".join(
            "%s %s" % (name, _peak(servers, "server", name))
            for name in ("tcp", "time_wait", "udp", "children", "handles", "threads", "private_mb"))))
    lines.append("Card, peak used: %s MB; TagPup processes on it: %s." % (
        _peak(samples, "gpu", "used_mb"),
        sorted({pid for found in samples for pid in (found["gpu"]["ours_on_card"] or ())}) or "none"))
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sweep", action="store_true", help="one look for orphans, written as records")
    parser.add_argument("--seconds", type=int, help="sample every %d s for this many seconds" % INTERVAL)
    parser.add_argument("--server", action="store_true", help="with --seconds: each registered server's tree too")
    parser.add_argument("--out", help="with --seconds: a new file, each sample a JSON line in it")
    args = parser.parse_args(argv)
    if args.sweep == (args.seconds is not None):
        parser.error("say --sweep, or --seconds N")
    if args.out and os.path.exists(args.out):
        parser.error("--out names a file that is there already: a measurement is never written over")
    taken = []
    try:
        if args.sweep:
            return sweep()
        try:
            watch(args.seconds, args.server, args.out, taken)
        except KeyboardInterrupt:
            print("Stopped.")
        for line in summary(taken):
            print(line)
        return 0
    finally:
        for child in processes.started_here():   # a look a Ctrl+C left running
            processes.kill_tree(child["pid"])


if __name__ == "__main__":
    sys.exit(main())
