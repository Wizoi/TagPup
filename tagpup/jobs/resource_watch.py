"""The production layer of resource health: the server watches its own tree and writes down what it used.

The System log held a dozen Tcpip port-exhaustion events and nothing said whose sockets they were; the phone over
Tailscale said "no longer connected" (docs/plans/resource-health.md). The server now records its own tree -- itself,
the children it started and theirs -- as one of its background tasks (tagpup.runtime.RESOURCE_WATCH), and stops a
child of its own past a ceiling (`_ceilings_judged`; the plan's "What a ceiling stops, and only that").

Event-driven first, each record one line of the machine's records (tagpup.resource_records, the writer handed in):

- `start`, a whole look, when the watch starts (the server's start, and again after a drain that took work back);
- `child`, each child started through tagpup.core.processes (`listen`) or seen ended; a child of the server's not
  among `started_here()` (started around the one owner), and a TagPup process this server did not start (a python
  naming a TagPup folder: a CLI index run by hand, another server at a hand-over), each said once, `unexpected` or
  `related`;
- `gpu`, each turn on the card taken or given (this process's through tagpup.ml.gpu.listen, a child's by its holder
  record), and the card's two unexpected states (resources.CARD_*), judged by the work under way, not by the turn
  (the owner's rule, 2026-12-20): `unexpected` true, `why` which;
- `sample`, a whole look after a run of work ended, and every SAMPLE_SECONDS as the net; one that runs past its
  interval skips the next and the following one says `late`;
- `port`, a port listened on in the tree that the server did not bind; `exhaustion`, each Tcpip event since the
  bookmark, with TagPup's share of the system's sockets at that minute; `growth`, a figure rising over
  resources.GROWTH_WINDOW of no work;
- `disk`, at every whole look, for each disk handed in (`disks()`) below resources.DISK_FLOOR: its word, its free and
  total GB; a disk that could not be read is said in the look's `sample`, its last judgment kept;
- `near`, at every whole look, for each tree half way to an acting ceiling of the production layer (resources.over,
  this PC's ceilings.json read at that look) -- and past one, for a tree it never stops: the server's own process (its
  whole tree's children counted) and a TagPup process it did not start;
- `kill`, a child of the server past a ceiling, judged as its own tree (an index child, an ffmpeg; never the server with
  its children): first asked to stop the way its own Cancel asks (`ask_to_stop`: an index child's stop file) and given
  ASK_SECONDS, then ended with its tree (processes.kill_tree); one with no Cancel, an ffmpeg, at once. Its start is
  asked again before the kill: an id Windows gave another process since is never ended. What a kill leaves half done
  is what a power cut leaves: the file journal settles it at the next start;
- the public address, where the install has one (`public_name()`) and it is not closed (`public_closed()`): asked
  once over https every PUBLIC_SECONDS through services.https_json, answered or not handed to the rule that tells the
  owner's phone (services.resource_health.PublicAddress). No record, and no name of it in a log line;
- `end`, one, when the watch stops (a drain, the server's end), within the stop's deadline.

A state (`growth`, the card's two, a `disk`) is written at every look that shows it, after that look's `sample`: the
one reader, tagpup.services.resource_health, resolves it at the first look of this writer without it (its `end` too).

Every record carries the watcher's own counts (`watcher`), so a watcher that grows is seen in its own records. A
look that failed is said, with its figures None, never a zero. No path, library or person goes in a record: a process
is its program's name, a folder a word ("home", "code").

Every SWEEP_SECONDS, when the home is a checkout, the development layer's sweep (`sweep`, resources.orphans) is
written too; it ends only an orphan shell past its hour.

This layer reaches neither the records nor the card (tests/test_layers.py): the server's start hands both in
(tagpup.runtime.resource_watch).
"""
import collections
import datetime
import logging
import os
import queue
import shutil
import threading
import time

from tagpup.core import processes, resources
from tagpup.services import https_json, resource_health

logger = logging.getLogger(__name__)

#: How often the net's whole look is taken (seconds), whatever happened.
SAMPLE_SECONDS = resources.LOOK_SECONDS

#: How often the cheap looks are made (seconds): the children that ended, the card's holder, the work under way. No tool
#: is run for them.
TICK_SECONDS = 5

#: How often the development layer's sweep runs where the home is a checkout (seconds).
SWEEP_SECONDS = 15 * 60

#: The fewest seconds between two whole looks an event asks for: a burst of runs ending makes one sample.
EVENT_SAMPLE_GAP = 5

#: How the server is named in its records.
SERVER = resources.SERVER

#: The looks that cannot read the card a state is kept through, at most: after them it resolves.
BLIND_LOOKS = 6

#: The work the server's models kept loaded are (tagpup.runtime.resource_watch): its own, within its idle release,
#: never a child's.
MODELS_KEPT = "models kept"

#: How long a child past a ceiling, asked to stop the way its own Cancel asks, is given before it is ended (seconds).
ASK_SECONDS = 60

#: The disks the server looks at, by the word its records name each (tagpup.runtime.watched_disks hands them in, a
#: folder of each): the home's (its data folder) and, where it is another disk, Downloads' (the copies of photos
#: deleted from places with no Recycle Bin are made there). How a record's sentence names each.
HOME, DOWNLOADS = "home", "downloads"
DISK_SAID = {HOME: "TagPup's home (its libraries, snapshots and caches)",
             DOWNLOADS: "Downloads (TagPup's copies of deleted photos waiting to be recycled)"}

#: What a tree judged by the ceilings is to the server: a child of its own, which a ceiling stops; and what it never
#: stops, only records -- itself, and a TagPup process it did not start. (The server starts no child to outlive it:
#: tagpup.launcher.start_server is the launchers' and the installer's.)
CHILD, ITSELF, RELATED = "child", "itself", "related"

#: What each tree that is never stopped is called when it is past a ceiling.
NEVER_STOPPED = {
    ITSELF: "TagPup never stops the server itself: restart it when nothing runs.",
    RELATED: "It is a TagPup process this server did not start (a CLI run by hand, another server): left running.",
}


#: How often the public address is asked, and the most one ask takes, in seconds.
PUBLIC_SECONDS = 180.0
PUBLIC_TIMEOUT = 10.0


class Watch:
    """The server's resource watch: a background task (tagpup.runtime.Background) with start(), stop(timeout) and
    busy(), always False -- a sampler a drain need not wait for.

    `writer`: the server's records (tagpup.resource_records.Writer, its layer and source chosen by the caller);
    `ports`: the ports the server bound; `work()`: what runs now, [(kind, subject)] (the subject is compared, never
    written); `card_use()`, `card_holder()` and `card_turns(listener)`: tagpup.ml.gpu's card_use, holder_now (a holder's record while its process still holds the turn: asked of the process, no tool run) and listen;
    `kept()`: {pid: why} the sweep keeps; `sweep_writer` and `checkout`: the development layer's sweep, where the home is
    a checkout; `related`: [(folder, word)] whose naming makes a python a TagPup process; `runners()`: {pid: start} of
    the processes owning a run still running in the server's libraries (a CLI's index, its bake included), None when
    one could not be read -- asked only of a TagPup process on the card that this server did not start. The timings are
    a test's. `ask_to_stop(pid)`: ask the child `pid` to stop the way its own Cancel asks, whether it was asked (an
    index child's queue knows its run; None: no child can be asked, each is ended at once). `disks()`: [(word, folder)],
    a folder on each disk to look at, one a disk (HOME, DOWNLOADS). `public_name()`: the name of the public address to
    ask, None where the install has none; `public_closed()`: is it closed (services.public_door), then not asked."""

    def __init__(self, writer, *, ports, work, card_use, card_holder, card_turns, kept=dict, sweep_writer=None,
                 checkout=None, related=(), runners=dict, ask_to_stop=None, disks=list, sample_seconds=SAMPLE_SECONDS,
                 tick_seconds=TICK_SECONDS, sweep_seconds=SWEEP_SECONDS, ask_seconds=ASK_SECONDS, clock=time.monotonic,
                 public_name=lambda: None, public_closed=lambda: False, public_seconds=PUBLIC_SECONDS):
        self._public_name, self._public_closed, self._public_seconds = public_name, public_closed, public_seconds
        #: Kept across a stop taken back (a drain), so an address already told is not told again.
        self._public = resource_health.PublicAddress()
        self._writer, self._ports = writer, sorted(set(ports))
        self._ask_to_stop, self._ask_seconds = ask_to_stop, ask_seconds
        self._work, self._card_use, self._card_holder, self._card_turns = work, card_use, card_holder, card_turns
        self._runners, self._disks = runners, disks
        self._kept, self._sweep_writer, self._checkout = kept, sweep_writer, checkout
        self._related_folders = list(related)
        self._sample_seconds, self._tick_seconds, self._sweep_seconds = sample_seconds, tick_seconds, sweep_seconds
        self._clock = clock
        self._thread = None
        self._stop = threading.Event()
        self._heard = queue.Queue()
        self._unlisten = []
        self._end_lock = threading.Lock()
        #: This run's end is written: nothing more is (a look a hung stop left behind). A start begins a new run.
        self._ended = False
        self._began = time.time()
        self._pid = os.getpid()
        self._counts = collections.Counter()
        #: Each run's memory (`state`, a _State) is its own thread's: a look a stop left behind, still in a tool's
        #: deadline when a start began the next run, reads and writes only its own run's, and writes no record.
        self._local = threading.local()

    @property
    def _state(self):
        return self._local.state

    @_state.setter
    def _state(self, state):
        self._local.state = state

    # ---- The background task ---------------------------------------------------------------------------------------

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop = stop = threading.Event()
        self._heard = queue.Queue()
        with self._end_lock:
            self._ended = False
        self._unlisten = [processes.listen(self._heard_child), self._card_turns(self._heard_turn)]
        self._thread = threading.Thread(target=self._run, args=(stop,), name="ResourceWatchThread", daemon=True)
        self._thread.start()
        return self._thread

    def stop(self, timeout=30):
        """Stop watching: one `end` record, within `timeout` -- the thread's own when it ends in time, else this one's
        (a look held up by a tool that does not answer, ended at its deadline). Whether the thread ended."""
        stop = self._stop
        stop.set()
        self._heard.put(None)
        for unlisten in self._unlisten:
            unlisten()
        self._unlisten = []
        thread, self._thread = self._thread, None
        if thread is None:
            return True
        thread.join(max(0.0, timeout - 0.5) if timeout > 1 else timeout / 2)
        if thread.is_alive():
            self._end("Stopped while a look was under way; it is left to end on its own.", stop)
        return not thread.is_alive()

    def busy(self):
        return False

    # ---- What it hears ---------------------------------------------------------------------------------------------

    def _heard_child(self, entry):
        """processes.listen: a child started, on the thread that started it. The watcher's own looks (netstat, wevtutil,
        nvidia-smi, git) are counted, not recorded: any run's, a look a stop left behind among them."""
        if getattr(self._local, "watching", False):
            self._counts["looks"] += 1
            return
        self._heard.put(("child", entry))

    def _heard_turn(self, event):
        """tagpup.ml.gpu.listen: this process took the card's turn or gave it up."""
        self._heard.put(("turn", event))

    # ---- The loop --------------------------------------------------------------------------------------------------

    def _run(self, stop):
        self._local.watching = True
        self._state = _State(self._clock(), stop)
        self._guarded(self._starting)
        now = self._clock()
        next_sample, next_tick = now + self._sample_seconds, now + self._tick_seconds
        next_sweep = now if self._sweep_writer is not None and self._checkout else None
        next_public = now + self._public_seconds   # not at the start: the server is only just answering
        while not stop.is_set():
            wait = max(0.0, min(when for when in (next_sample, next_tick, next_sweep, next_public) if when is not None) - self._clock())
            try:
                heard = self._heard.get(timeout=wait)
            except queue.Empty:
                heard = None
            if stop.is_set():
                break
            if heard is not None:
                self._guarded(self._record_heard, heard)
                continue
            now = self._clock()
            if now >= next_tick:
                self._guarded(self._tick)
                next_tick = now + self._tick_seconds
            if now >= next_sample:
                self._guarded(self._sample, "sample")
                after = self._clock()
                next_sample = now + self._sample_seconds
                while next_sample <= after:   # past its interval: the next is skipped, and the one after says so
                    next_sample += self._sample_seconds
                    self._state.late += 1
                    self._counts["late"] += 1
            if next_sweep is not None and now >= next_sweep:
                self._guarded(self._sweep)
                next_sweep = self._clock() + self._sweep_seconds
            if now >= next_public:
                self._guarded(self._public_looked)
                next_public = self._clock() + self._public_seconds
        self._end("Stopped: a drain, or the server's end.", stop)

    def _guarded(self, step, *args):
        """One step; one that fails is logged and counted, and the watch goes on: a watcher that dies is no watcher."""
        try:
            step(*args)
        except Exception:
            self._counts["failed"] += 1
            logger.exception("The resource watch failed at %s.", step.__name__)

    def _write(self, kind, **fields):
        stop = getattr(self._local, "state", None) and self._state.stop
        if kind != "end" and stop is not None and stop.is_set():   # its run stopped: a look left behind writes nothing
            return
        if fields.get("kept"):   # a state this look could not judge, the last look's judgment written again
            fields["said"] += " This look could not read the card: the state before it is kept."
        fields["watcher"] = {"samples": self._counts["samples"], "records": self._counts["records"],
                             "looks": self._counts["looks"], "late": self._counts["late"],
                             "failed": self._counts["failed"], "queued": self._heard.qsize(),
                             "ms": self._counts["ms"]}
        try:
            if self._writer.write(kind, **fields):
                self._counts["records"] += 1
        except OSError as e:
            self._counts["failed"] += 1
            logger.warning("A resource record could not be written: %s", e)

    def _end(self, said, stop):
        """The one `end` record of the run `stop` belongs to: none for a run a later start() replaced."""
        with self._end_lock:
            if self._ended or stop is not self._stop:
                return
            self._ended = True
        figures = processes.counts(self._pid) or {}
        self._write("end", tree=self._tree_entry(), children=len(processes.started_here()),
                    handles=figures.get("handles"), threads=figures.get("threads"),
                    private_mb=figures.get("private_mb"), seconds=round(time.time() - self._began), said=said)

    # ---- The records -----------------------------------------------------------------------------------------------

    def _tree_entry(self):
        return {"pid": self._pid, "what": SERVER, "started": processes.started(self._pid)}

    def _starting(self):
        self._state.children = {entry["pid"]: entry for entry in processes.started_here()}
        self._state.work_before = collections.Counter(self._work())
        self._state.last_work = sorted({kind for kind, _subject in self._state.work_before}) or self._state.last_work
        self._state.holder = (self._card_holder() or {}).get("pid")
        looked = resources.tcpip_events()
        self._state.bookmark = looked.get("bookmark")
        self._sample("start", events_said=looked.get("failed"))

    def _record_heard(self, heard):
        kind, entry = heard
        if kind == "child":
            self._state.children[entry["pid"]] = entry
            self._write("child", tree={key: entry[key] for key in ("pid", "what", "started")},
                        outlives=entry["outlives"], said="A child started: %s (process %d)." % (entry["what"],
                                                                                              entry["pid"]))
        else:
            self._write("gpu", turn=entry["turn"], pid=entry["pid"], ours=True,
                        said="This server %s the graphics card's turn." % (
                            "took" if entry["turn"] == "taken" else "gave up"))

    def _tick(self):
        """The cheap looks: a child ended, a turn taken or given by another TagPup process, a run of work ended."""
        here = {entry["pid"] for entry in processes.started_here()}
        for pid in sorted(set(self._state.children) - here):
            entry = self._state.children.pop(pid)
            self._write("child", tree={key: entry[key] for key in ("pid", "what", "started")}, ended=True,
                        said="A child ended: %s (process %d)." % (entry["what"], pid))
        holder = (self._card_holder() or {}).get("pid")
        if holder != self._state.holder:
            if self._state.holder is not None and self._state.holder != self._pid:
                self._write("gpu", turn="given", pid=self._state.holder, ours=False,
                            said="Process %d gave up the graphics card's turn." % self._state.holder)
            if holder is not None and holder != self._pid:
                self._write("gpu", turn="taken", pid=holder, ours=False,
                            said="Process %d took the graphics card's turn." % holder)
            self._state.holder = holder
        work = collections.Counter(self._work())
        ended = self._state.work_before - work
        self._state.work_before = work
        if work:
            self._state.last_work = sorted({kind for kind, _subject in work})
        if ended and self._clock() - self._state.sampled >= EVENT_SAMPLE_GAP:
            kinds = sorted({kind for kind, _subject in ended})
            self._sample("sample", after="Looked after %s ended." % ", ".join(kinds))
        self._asked_judged()

    def _sample(self, kind, after=None, events_said=None):
        """A whole look: the tree's sockets, children, handles, threads and memory beside the system's, the card, the
        TagPup processes it did not start, and the Tcpip events since the bookmark; then the judgments."""
        began = self._clock()
        now = began
        known = {entry["pid"] for entry in processes.started_here()} | set(self._state.children)
        table = processes.process_table()
        tree = self._tree(table)
        known |= {entry["pid"] for entry in processes.started_here()}
        looked = resources.sockets()
        snapshot = resources.snapshot(tree, began=self._began, looked=looked)
        card = self._card_use()
        holder = (card.get("holder") or {}).get("pid")
        related = self._related(set(tree), looked)
        events = self._new_events()
        disks, disks_said = self._disks_looked()
        said = [snapshot["said"], card.get("said"), events_said, disks_said, after]
        if self._state.late:
            said.append("The look before took past its %g s: %d look(s) skipped." % (self._sample_seconds,
                                                                                    self._state.late))
        unexpected = self._unexpected_children(table, known)
        self._counts["ms"] = round((self._clock() - began) * 1000)   # the whole look's, the watcher's own cost
        self._counts["samples"] += 1
        self._state.sampled = now
        self._write(kind, tree=self._tree_entry(), ports=self._ports, late=self._state.late or None,
                    **{name: snapshot[name] for name in ("tcp", "time_wait", "udp", "listening", "children", "handles",
                                                         "threads", "private_mb", "seconds", "system")},
                    gpu=self._card_figures(card, set(tree) | related["pids"], holder), related=related["figures"],
                    work=sorted({kind_ for kind_, _subject in self._state.work_before}),
                    said=" ".join(sentence for sentence in said if sentence) or None)
        self._state.late = 0
        self._disks_judged(disks)   # first: a judgment that fails after the sample must not end a disk's spell
        for record in unexpected:
            self._write("child", **record)
        for record in related["records"]:
            self._write("child", **record)
        self._ports_judged(snapshot, looked, table)
        self._card_judged(card, set(tree), related["pids"], holder, now)
        self._growth_judged(snapshot, card, now)
        self._exhaustion(events, snapshot, related["figures"])
        self._ceilings_judged(table, tree, looked, related["pids"])

    def _tree(self, table):
        """This process and every process under it, by the process table (resources.tree_of)."""
        return [self._pid] if table is None else resources.tree_of(self._pid, table)

    def _unexpected_children(self, table, known):
        """A child of this process never among started_here() (`known`, read before and after the table) at two looks
        running: one started around tagpup.core.processes -- not one of its own that ended between two reads. Said
        once."""
        if table is None:
            return []
        mine = processes.started(self._pid) or 0
        candidates, found = {}, []
        for pid, (parent, image) in sorted(table.items()):
            if parent != self._pid or pid == self._pid or pid in known:
                continue
            began = processes.started(pid)
            if began is None or began < mine:
                continue
            candidates[pid] = began
            if self._state.candidates.get(pid) != began or pid in self._state.unexpected:
                continue
            self._state.unexpected.add(pid)
            what = os.path.splitext(image)[0].lower()
            found.append({"tree": {"pid": pid, "what": what, "started": began}, "unexpected": True,
                          "said": "A child the server did not start through tagpup.core.processes: %s (process %d)."
                                  % (what, pid)})
        self._state.candidates = candidates
        return found

    def _related(self, tree, looked):
        """The TagPup processes this server did not start: each python whose command line names one of the related
        folders, outside the tree. {"pids", "figures": {"processes", "tcp", "udp"} or None, "records": [child]}, a
        record for each one seen first or seen gone."""
        lines = processes.command_lines(python_only=True) if self._related_folders else None
        if lines is None:
            return {"pids": set(), "figures": None, "records": []}
        now = {}
        for pid, line in lines.items():
            word = resources.named(line, self._related_folders)
            if word and pid not in tree and pid != self._pid:
                now[pid] = word
        records = []
        for pid in sorted(set(now) - set(self._state.related)):
            records.append({"tree": {"pid": pid, "what": "python", "started": processes.started(pid)}, "related": True,
                            "under": now[pid], "said": "A TagPup process this server did not start: python (process "
                                                       "%d), naming the %s." % (pid, now[pid])})
        for pid in sorted(set(self._state.related) - set(now)):
            records.append({"tree": {"pid": pid, "what": "python", "started": None}, "related": True, "ended": True,
                            "said": "A TagPup process this server did not start ended: process %d." % pid})
        self._state.related = now
        figures = {"processes": len(now), "tcp": None, "udp": None}
        if "sockets" in looked:
            figures["tcp"] = sum(1 for one in looked["sockets"] if one.pid in now and one.proto == "TCP")
            figures["udp"] = sum(1 for one in looked["sockets"] if one.pid in now and one.proto == "UDP")
        return {"pids": set(now), "figures": figures, "records": records}

    def _ports_judged(self, snapshot, looked, table):
        """A port listened on in the tree that the server did not bind: said once while it is listened on."""
        listening = set(snapshot["listening"] or [])
        for port in sorted(listening - set(self._ports) - self._state.ports):
            holders = sorted({one.pid for one in looked.get("sockets", ())
                              if one.port == port and one.state == resources.LISTENING})
            names = ["%s (process %d)" % (os.path.splitext((table or {}).get(pid, (0, "?"))[1])[0].lower(), pid)
                     for pid in holders]
            self._write("port", port=port, pids=holders,
                        said="Port %d is listened on by %s, a port the server did not bind." % (
                            port, ", ".join(names) or "a process of its tree"))
        self._state.ports = listening - set(self._ports) if snapshot["listening"] is not None else self._state.ports

    def _card_figures(self, card, ours, holder):
        on = card.get("on_card")
        return {"used_mb": card.get("used_mb"), "total_mb": card.get("total_mb"),
                "ours_on_card": None if on is None else sorted(set(on) & ours),
                "turn": self._pid if card.get("holds_turn") else holder, "reserved_mb": card.get("reserved_mb")}

    def _card_judged(self, card, tree, related, holder, now):
        """The card's unexpected states (docs/plans/resource-health.md, "The card"), judged by the work under way (the
        owner's rule, 2026-12-20), the turn one of its reasons: a TagPup process of `tree` or `related` on the card with
        no work under way, two looks running (a finished index child that has not exited, a model loaded outside
        tagpup.ml, #750, the server's context kept after its idle release); this process's memory kept on the card with
        no work under way for resources.CARD_RESERVED_SECONDS. The card's total is not judged: the owner's own GPU work
        is no state of TagPup's (#5486). Each a `gpu` record,
        `unexpected` true and `why` which, written at every look that shows it. A look that cannot judge a state
        (nvidia-smi missing, failing or past its deadline: `on_card` None) writes the last look's
        judgment of it again, `kept` true: the reader ends a state's spell at a look without it, and a dismissal with
        it, and a look that saw nothing is not a look that saw the state gone."""
        state = self._state
        holds = bool(card.get("holds_turn"))
        asked, said_now = [], {}   # said_now: {(why, pid): fields} of the states this look shows

        def runners():   # the libraries asked only when a judgment needs them, once a look
            if not asked:
                asked.append(self._runners())
            return asked[0]

        def under_way(pid):
            if pid == holder or (pid == self._pid and holds):
                return True   # it holds the turn
            if pid == self._pid:
                return bool(self._state.work_before)   # its own work, its models kept within the idle release among it
            if pid in tree:   # a child of a run of the server's (the index child is its queue's, claimed by the server)
                return any(kind != MODELS_KEPT for kind, _subject in self._state.work_before)
            found = runners()   # one this server did not start: the owner of a run still running (a CLI's index)
            return found is None or (pid in found and found[pid] == processes.started(pid))

        def shows(why, pid, **fields):
            said_now[(why, pid)] = fields
            state.blind.pop((why, pid), None)
            self._write("gpu", unexpected=True, why=why, **fields)

        def kept(why):   # this look could not judge it: the last look's judgment holds, while what it did read allows
            for (why_, pid), fields in state.card_said.items():
                if why_ != why:
                    continue
                if why == "no work" and (holds or holder is not None or under_way(pid)
                                         or processes.started(pid) != (fields.get("tree") or {}).get("started")):
                    continue   # work holds the turn, or the pid ended or is another process's now: it is not on the card
                if self._blind((why_, pid)):
                    said_now[(why_, pid)] = fields
                    self._write("gpu", unexpected=True, why=why_, kept=True, **fields)

        try:
            on = card.get("on_card")
            if on is None:
                kept("no work")
            else:
                idle = {pid for pid in set(on) & (tree | related) if not under_way(pid)}
                for pid in sorted(idle & state.suspects):   # two looks running: not one between a run's end and exit
                    what = SERVER if pid == self._pid else (self._state.children.get(pid) or {}).get("what") or "python"
                    last = state.last_work if pid not in related else []
                    shows("no work", pid, tree={"pid": pid, "what": what, "started": processes.started(pid)},
                          last=last or None,
                          said="Process %d of TagPup (%s) is on the graphics card with no TagPup work under way%s."
                               % (pid, what, "; the last work under way was %s" % ", ".join(last) if last else ""))
                state.suspects = idle
            reserved = card.get("reserved_mb")   # torch's own figure: read whether or not nvidia-smi answered
            if reserved and not under_way(self._pid):
                state.reserved_since = now if state.reserved_since is None else state.reserved_since
                if now - state.reserved_since >= resources.CARD_RESERVED_SECONDS:
                    shows("reserved", self._pid, tree=self._tree_entry(), reserved_mb=reserved,
                          said="This server keeps %d MB on the graphics card with no work under way, for %d s." % (
                              reserved, round(now - state.reserved_since)))
            else:
                state.reserved_since = None
        finally:
            state.card_said = said_now

    def _blind(self, key):
        """Whether a state may be kept through one more look that could not judge it: at most BLIND_LOOKS in a row."""
        blind = self._state.blind
        blind[key] = blind.get(key, 0) + 1
        if blind[key] > BLIND_LOOKS:
            del blind[key]
            return False
        return True

    def _growth_judged(self, snapshot, card, now):
        """A figure of the tree rising over resources.GROWTH_WINDOW of no work under way -- the window begun again
        whenever work runs or the card's turn is held -- by more than resources.GROWTH_SHARE and its floor. Written at
        every look that shows it; a figure the window's first or last looks never read (the process table unread)
        is not judged, and the last look's judgment of it is written again, `kept` true."""
        state = self._state
        said_now = {}   # {figure: fields} of the growth this look shows
        try:
            if self._state.work_before or card.get("holds_turn"):
                state.idle.clear()
                return
            figures = {"handles": snapshot["handles"], "threads": snapshot["threads"],
                       "private_mb": snapshot["private_mb"],
                       "tcp_held": None if snapshot["tcp"] is None else sum(snapshot["tcp"].values())}
            state.idle.append((now, figures))
            if now - state.idle[0][0] < resources.GROWTH_WINDOW:
                return
            while len(state.idle) > 2 * resources.GROWTH_SAMPLES and now - state.idle[1][0] >= resources.GROWTH_WINDOW:
                state.idle.popleft()
            looks, ends = list(state.idle), resources.GROWTH_SAMPLES
            for name, floor in resources.GROWTH_FLOOR.items():
                first = [figures_[name] for _t, figures_ in looks[:ends] if figures_[name] is not None]
                last = [figures_[name] for _t, figures_ in looks[-ends:] if figures_[name] is not None]
                if not first or not last:
                    if name in state.growth_said and self._blind(name):   # the last look's holds
                        said_now[name] = state.growth_said[name]
                        self._write("growth", kept=True, **said_now[name])
                    continue
                began, now_value = min(first), min(last)
                if now_value > began * (1 + resources.GROWTH_SHARE) and now_value - began >= floor:
                    state.blind.pop(name, None)
                    said_now[name] = {"limit": name, "value": now_value, "baseline": began,
                                      "said": "The server's %s rose from %d to %d over %d h with no work under way." % (
                                          name.replace("_", " "), began, now_value, resources.GROWTH_WINDOW // 3600)}
                    self._write("growth", **said_now[name])
        finally:
            state.growth_said = said_now

    def _new_events(self):
        """The Tcpip port events since the bookmark, oldest first; none when the look failed (the next looks again)."""
        looked = resources.tcpip_events(self._state.bookmark)
        if "failed" in looked:
            return []
        events = looked["events"]
        if self._state.bookmark is None:   # none yet (none at the start, or its look failed): only what came after it
            began = datetime.datetime.fromtimestamp(self._began).astimezone()
            events = [event for event in events if datetime.datetime.fromisoformat(event["at"]) >= began]
        self._state.bookmark = looked["bookmark"]
        return list(reversed(events))

    def _exhaustion(self, events, snapshot, related):
        """Each Tcpip port event with TagPup's share of the system's sockets this minute."""
        system = snapshot["system"] or {}
        held = None if snapshot["tcp"] is None else sum(snapshot["tcp"].values())
        for event in events:
            share = ("TagPup's tree held %s TCP (%s in TIME_WAIT on its ports) and %s UDP%s, of the system's %s TCP "
                     "and %s UDP." % (
                         _figure(held), _figure(snapshot["time_wait"]), _figure(snapshot["udp"]),
                         "" if not related else ", its other processes %s TCP and %s UDP" % (
                             _figure(related["tcp"]), _figure(related["udp"])),
                         _figure(sum((system.get("tcp") or {}).values()) if system.get("tcp") is not None else None),
                         _figure(system.get("udp"))))
            self._write("exhaustion", event=event["id"], at=event["at"], record=event["record"], tcp=snapshot["tcp"],
                        time_wait=snapshot["time_wait"], udp=snapshot["udp"], system=snapshot["system"],
                        related=related, said="%s At that minute %s" % (event["said"], share))

    # ---- The public address -----------------------------------------------------------------------------------------

    def _public_looked(self):
        """One look at the public address, its answer (None: none to ask, or closed) handed to the rule."""
        name = self._public_name()
        asked = name is not None and not self._public_closed()
        self._public.looked(_answers(name) if asked else None)

    # ---- The disks ---------------------------------------------------------------------------------------------------

    def _disks_looked(self):
        """Each disk handed in, looked at once (shutil.disk_usage of its folder): ({word: (free, total) or None when it
        could not be read}, the sentence of those that could not, or None)."""
        looked, failed = {}, []
        for word, folder in self._disks():
            try:
                usage = shutil.disk_usage(folder)
                looked[word] = (usage.free, usage.total)
            except OSError as e:
                looked[word] = None
                failed.append("The disk of %s could not be read: %s." % (DISK_SAID[word], e))
        return looked, " ".join(failed) or None

    def _disks_judged(self, looked):
        """A disk below resources.DISK_FLOOR: a `disk` state, written at every look that shows it. A disk this look
        could not read is neither low nor fine: the last look's judgment of it is written again, for as long as it
        cannot be read (BLIND_LOOKS is the card's: a disk is the machine's, and is as full while unread)."""
        state = self._state
        said_now = {}   # {word: fields} of the disks this look shows low
        try:
            for word, figures in looked.items():
                if figures is None:
                    if word in state.disk_said:
                        said_now[word] = state.disk_said[word]
                        self._write("disk", **dict(said_now[word], said=said_now[word]["said"] + (
                            " This look could not read the disk: the state before it is kept.")))
                    continue
                free, total = figures
                if not resources.disk_low(free, total):
                    continue
                said_now[word] = {"disk": word, "free_gb": _gb(free), "total_gb": _gb(total),
                                  "said": "The disk of %s has %s GB free of %s GB (%d%%): below its floor, %s GB." % (
                                      DISK_SAID[word], _gb(free), _gb(total), 100 * free // total,
                                      _gb(resources.disk_floor(total)))}
                self._write("disk", **said_now[word])
        finally:
            state.disk_said = said_now

    # ---- The ceilings -----------------------------------------------------------------------------------------------

    def _ceilings_judged(self, table, tree, looked, related):
        """Each tree by resources.over() at the production layer's ceilings, this PC's ceilings.json read now (the
        server's ceilings wherever it runs; its records keep their layer): a child of the server, as its own tree,
        past an acting one is stopped (_stop_child); half way, or past one for a tree never stopped (NEVER_STOPPED), is a
        `near` record. A child already asked to stop is waited for (_asked_judged), not judged again."""
        changed = self._changed()
        previous, self._state.previous = self._state.previous, {}
        judged = [(self._tree_entry(), [self._pid], ITSELF)]
        for entry in processes.started_here():
            if table is not None and entry["pid"] in table and entry["pid"] not in self._state.stopping:
                judged.append((entry, resources.tree_of(entry["pid"], table), CHILD))
        for pid in sorted(related):
            judged.append(({"pid": pid, "what": "python", "started": processes.started(pid)},
                           resources.tree_of(pid, table) if table is not None and pid in table else [pid], RELATED))
        for entry, pids, role in judged:
            snapshot = resources.snapshot(pids, looked=looked)
            if role == ITSELF:   # its own process judged alone, the children of its whole tree counted
                snapshot["children"] = max(0, len(tree) - 1)
            self._state.previous[entry["pid"]] = snapshot
            halfway = [one for one in resources.over(snapshot, resources.PROD, previous.get(entry["pid"]),
                                                     at=resources.NEAR, changed=changed) if one["acts"]]
            past = [one for one in halfway if one["value"] >= one["ceiling"]]
            if past and role == CHILD:
                self._stop_child(entry, past)
                continue
            for one in halfway:
                over = one["value"] >= one["ceiling"]
                self._write("near", tree={key: entry[key] for key in ("pid", "what", "started")}, limit=one["limit"],
                            value=one["value"], ceiling=one["ceiling"], past=over, stops=role == CHILD,
                            **{"from": one["from"]},
                            said="%s: %s.%s" % (self._called(entry, role),
                                                 resources.past_said([one], "past" if over else "half way to"),
                                                 " " + NEVER_STOPPED[role] if over else ""))

    def _changed(self):
        """This PC's ceilings.json, read now (resource_records.Writer.ceilings), or as last read when its `ceilings`
        record cannot be written."""
        try:
            self._state.changed = self._writer.ceilings()
        except OSError as e:
            self._counts["failed"] += 1
            logger.warning("This PC's ceilings could not be read: %s", e)
        return self._state.changed

    @staticmethod
    def _called(entry, role):
        if role == ITSELF:
            return "The server's own process"
        return "%s (process %d), %s" % (entry["what"], entry["pid"], {
            CHILD: "a child of the server", RELATED: "a TagPup process this server did not start"}[role])

    def _stop_child(self, entry, past):
        """A child of the server past a ceiling: asked to stop the way its own Cancel asks, and waited for
        (_asked_judged); one that cannot be asked -- an ffmpeg, which has no Cancel -- ended at once."""
        asked = False
        if self._ask_to_stop is not None:
            try:
                asked = bool(self._ask_to_stop(entry["pid"]))
            except Exception:
                logger.exception("Asking process %d to stop failed.", entry["pid"])
        if asked:
            self._state.stopping[entry["pid"]] = {"entry": entry, "past": past, "asked_at": self._clock()}
            logger.warning("%s, went past a ceiling (%s): asked to stop, ended %d s on if it has not.",
                           self._called(entry, CHILD), resources.past_said(past), self._ask_seconds)
        else:
            self._kill(entry, past, asked=False)

    def _asked_judged(self):
        """A child asked to stop: one that ended is written so; one still running ASK_SECONDS on is ended."""
        for pid, asked in list(self._state.stopping.items()):
            entry = asked["entry"]
            if processes.started(pid) != entry["started"]:
                del self._state.stopping[pid]
                self._killed(entry, asked["past"], [pid], True, "it stopped when asked")
            elif self._clock() - asked["asked_at"] >= self._ask_seconds:
                del self._state.stopping[pid]
                self._kill(entry, asked["past"], asked=True)

    def _kill(self, entry, past, asked):
        """End child `entry` and its tree (end_tree): an id since given to another process is never ended."""
        ended = end_tree(entry)
        if ended is None:
            logger.info("%s ended before it was stopped.", self._called(entry, CHILD))
            return
        self._killed(entry, past, ended, asked, (
            "asked to stop the way its own Cancel asks, it still ran %d s on: ended with its tree" % self._ask_seconds
            if asked else "it has no Cancel: ended at once with its tree"))

    def _killed(self, entry, past, ended, asked, how):
        first = past[0]
        said = "%s, went past a ceiling: %s. %s%s (%d process(es): %s)." % (
            self._called(entry, CHILD), resources.past_said(past), how[0].upper(), how[1:], len(ended),
            ", ".join("pid %d" % one for one in ended) or "none")
        logger.warning(said)
        self._write("kill", tree={key: entry[key] for key in ("pid", "what", "started")}, limit=first["limit"],
                    value=first["value"], ceiling=first["ceiling"], ended=ended, asked_to_stop_first=asked, said=said,
                    **{"from": first["from"]})

    # ---- The development layer's sweep -----------------------------------------------------------------------------

    def _sweep(self):
        kept = dict(self._kept())
        kept.setdefault(self._pid, "this server")
        sweep(self._checkout, kept, self._sweep_writer)


def _answers(name):
    """Did https://`name`/signin answer: any status under 500, its body unread past one byte. The sign-in page is
    served with no session, so the look is not counted among the door's refused requests (tagpup.logs.Refusals)."""
    try:
        https_json.ask("https://%s/signin" % name, timeout=PUBLIC_TIMEOUT, most_bytes=0)
    except Exception:   # Unavailable, or what http.client raises for a name it cannot spell: each may name the host
        return False
    return True


def _figure(value):
    return "?" if value is None else "{:,}".format(value)


def _gb(byte_count):
    """Bytes as the GB every size on Status is said in (10**9, web/activity/format.js `bytes`): the warning names the
    disk in the unit of the Storage rows its step sends the owner to, never Explorer's 2**30."""
    return round(byte_count / 10 ** 9, 1)


class _State:
    """What one watch has seen since it started: the judgments' memory."""

    def __init__(self, now, stop=None):
        self.stop = stop             # the run's (Watch.stop sets it)
        self.children = {}           # {pid: started_here() entry} of the children seen running
        self.work_before = collections.Counter()   # the work under way at the last look, [(kind, subject)] counted
        self.holder = None           # the card's holder at the last look, when it lives
        self.bookmark = None         # the System log's, of the Tcpip events said
        self.sampled = now - EVENT_SAMPLE_GAP
        self.late = 0
        self.suspects = set()        # TagPup pids on the card with no work under way, at the last look
        self.last_work = []          # the kinds of the server's work last under way, for the card's warning
        self.reserved_since = None
        self.card_said = {}          # {(why, pid): fields} of the card's states the last look showed
        self.growth_said = {}        # {figure: fields} of the growth the last look showed
        self.disk_said = {}          # {word: fields} of the disks the last look showed low
        self.blind = {}              # {state: n} the looks in a row that could not judge it and kept it
        self.idle = collections.deque()
        self.unexpected = set()      # the children said not started through processes
        self.candidates = {}         # {pid: start} of the children not started through processes, at the last look
        self.related = {}            # {pid: word} of the TagPup processes not started here, at the last look
        self.ports = set()           # the ports not bound by the server said while they are listened on
        self.changed = {}            # this PC's ceilings.json as last read
        self.previous = {}           # {pid: snapshot} of each tree the ceilings judged at the last look (the churn's)
        self.stopping = {}           # {pid: {"entry", "past", "asked_at"}} of the children asked to stop


def end_tree(tree):
    """End process `tree["pid"]` and every process under it (resources.tree_of; processes.kill_tree, its ids given, so
    an id Windows reused never leads it into another program), its start (`tree["started"]`) asked first: the ids
    ended, or None when that id is no longer that process -- it ended, or Windows gave the id to another process since
    the judgment -- and nothing is ended."""
    pid = tree["pid"]
    table = processes.process_table()
    pids = resources.tree_of(pid, table) if table is not None and pid in table else [pid]
    before = {one: processes.started(one) for one in pids}
    if before[pid] is None or before[pid] != tree["started"]:
        return None
    processes.kill_tree(pid, tree=pids)
    return [one for one, began in before.items() if began is not None and processes.started(one) != began]


def sweep(checkout, kept, writer, unread=()):
    """The development layer's sweep of `checkout` (resources.orphans), written by `writer` (layer dev, source `sweep`):
    a `child` record for each orphan not kept (one `kept` -- a server of the registry, the owner of a running job --
    is counted, not written each sweep), then a `sample` record counting them; a failed look one `sample` saying so.
    `unread`: the sentences of what the caller could not read of `kept`.

    It ends only an orphan shell (resources.SHELL: a shell or a sleep whose whole tree is shells, sleeps and their
    waiting) past the development layer's ceiling of `seconds` (an hour; this PC's ceilings.json read now), with its
    tree (end_tree), a `kill` record for it. Never one `kept`, never a python -- a repo-run server the launcher started
    and left, a CLI from a closed console, each living for days with no parent -- nor a loop bounded by `timeout`.
    The orphans' answer, as resources.orphans gives it, its `said` the sweep's whole sentence, and `ended`: [pid]."""
    found = resources.orphans(checkout, kept)
    if "failed" in found:
        writer.write("sample", children=None, said=found["failed"])
        return found
    try:
        changed = writer.ceilings()
    except OSError:   # its `ceilings` record could not be written: the defaults hold
        changed = {}
    named = [orphan for orphan in found["orphans"] if not orphan["kept"]]
    ended = []
    for orphan in named:
        writer.write("child", **orphan)
        if orphan["class"] == resources.SHELL:
            past = [one for one in resources.over({"seconds": orphan["seconds"]}, resources.DEV, changed=changed)
                    if one["acts"]]
            if past:
                ended += _end_orphan(orphan, past, writer)
    cut = "More than %d orphans: the oldest %d are named." % ((resources.ORPHANS_AT_MOST,) * 2) if found["cut"] else None
    said = " ".join(sentence for sentence in [found["said"], *unread, cut] if sentence) or None
    writer.write("sample", children=len(named), kept=len(found["orphans"]) - len(named), ended=len(ended), said=said)
    return dict(found, said=said, ended=ended)


def _end_orphan(orphan, past, writer):
    """End an orphan shell past its ceiling (end_tree) and write its `kill`: the ids ended."""
    ended = end_tree(orphan["tree"])
    if ended is None:   # it ended since the look, or its id is another process's now
        return []
    first = past[0]
    writer.write("kill", tree=orphan["tree"], limit=first["limit"], value=first["value"], ceiling=first["ceiling"],
                 ended=ended, asked_to_stop_first=False, **{"from": first["from"]},
                 said="An orphan shell (%s) under the %s: %s. Its parent ended and a shell has no Cancel: ended with "
                      "its tree (%d process(es): %s)." % (orphan["tree"]["what"], orphan["under"],
                                                         resources.past_said(past), len(ended),
                                                         ", ".join("pid %d" % one for one in ended) or "none"))
    return ended
