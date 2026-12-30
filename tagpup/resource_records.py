"""The machine's resource records: what each layer's tree used, one JSON line a record, one writer a file.

Sockets, children and the card belong to the PC, not to a library (docs/plans/resource-health.md): the records are in
the user's own folder beside the server registry (`folder()`: %LOCALAPPDATA%\\TagPup\\resources, or
TAGPUP_RESOURCES, which a home of its own moves: tagpup.config.own_home_environment), written by the server, a test run
and the sweep, which are no home's: `Writer(layer, source).write(SAMPLE, tcp={...}, said=None)`.

- **One writer a file.** `<layer>-<source>-<pid>-<yyyymmdd>.jsonl`: the server `prod-<port>-<pid>`, a test run
  `test-run-<pid>`, the sweep `dev-sweep-<pid>`. No lock between processes: a hand-over's two servers, or a server and
  a test run at once, write two files. A writer moves to the next day's file at midnight.
- **A line whole or not at all.** One write of the line, opened for append; a reader passes over a line that is not a
  whole record -- the last one, cut short by a kill.
- **Seven days**, by the file's date: a writer deletes older files when it starts and when it moves to a new day.
- **Bounded.** A file takes no more samples once it holds FILE_CAP bytes: one `capped` record says so, and events and
  kills still go in. read() takes the newest files first and stops at READ_AT_MOST bytes.

No path of a photo, no library's name and no person goes in a record: what a tree is called is its program's name
(tagpup.core.processes.program_name) or a fixed word.
"""
import datetime
import json
import os
import re
import threading
import time

from tagpup import config, launcher, logs
from tagpup.core import resources

#: Where the records are, when not the user's own folder (a test's home, a sandbox).
ENV = "TAGPUP_RESOURCES"

#: What a record is (its "kind"): the one list, the writers of every layer use these names.
SAMPLE = "sample"            # a look at the tree: its sockets, children, handles, threads, memory, the card
START = "start"              # the tree began (a server, a test run, a test file)
END = "end"                  # the tree ended, or its writer stopped
CHILD = "child"              # a child started or ended, or one not started here was seen
PORT = "port"                # a port listened on that the tree did not bind
GPU = "gpu"                  # a turn on the card taken or given, or a process on the card with no turn
EXHAUSTION = "exhaustion"    # a Tcpip port-exhaustion event in the System log
NEAR = "near"                # half way to a ceiling
GROWTH = "growth"            # handles, threads, memory or sockets rising with no work under way
LEAK = "leak"                # a test file that left a process or a listening port behind
KILL = "kill"                # a tree past a ceiling, stopped
CAPPED = "capped"            # this file reached FILE_CAP: no more samples in it
CEILINGS = "ceilings"        # this PC's ceilings.json had an entry that was ignored
DISK = "disk"                # a disk TagPup uses below its floor (resources.DISK_FLOOR)
KINDS = (SAMPLE, START, END, CHILD, PORT, GPU, EXHAUSTION, NEAR, GROWTH, LEAK, KILL, CAPPED, CEILINGS, DISK)

#: How long a file is kept, by its date (days).
KEEP_DAYS = 7

#: The most a file holds before it takes no more samples: the server's 60 s sample is about 0.9 MB a day.
FILE_CAP = 16 * 2 ** 20

#: The most read() reads, newest files first.
READ_AT_MOST = 64 * 2 ** 20

#: A record file's name: `<layer>-<source>-<pid>-<yyyymmdd>.jsonl`. Nothing else in the folder is deleted.
NAME = re.compile(r"^(%s)-([A-Za-z0-9_]+)-(\d+)-(\d{8})\.jsonl$" % "|".join(resources.LAYERS))

_SOURCE = re.compile(r"^[A-Za-z0-9_]+$")

#: This process's writes take turns (two writers of one name: two apps a test makes); the files capped already.
_lock = threading.Lock()
_capped = set()


def folder():
    """The folder the records are in: the user's own (TAGPUP_RESOURCES overrides it)."""
    if not os.environ.get(ENV):
        config.refuse_a_test_run_with_no_home()
    return os.environ.get(ENV) or os.path.join(launcher.default_installed(), "resources")


class Writer:
    """The records of one tree: `layer` (resources.DEV, TEST or PROD) and `source`, the word naming who writes (a
    server's port, "run", "sweep"), in this process's own file of the day; `one_file`, the day of its first write for
    good (a run, whose `start` and `end` a reader pairs by the file: one past midnight is not one killed)."""

    def __init__(self, layer, source, where=None, one_file=False):
        if layer not in resources.LAYERS:
            raise ValueError("No layer %r: one of %s." % (layer, ", ".join(resources.LAYERS)))
        if not _SOURCE.match(str(source)):
            raise ValueError("A source is letters, digits or _: %r." % (source,))
        self.layer, self.source = layer, str(source)
        self.where = where or folder()
        self._day = None
        self.one_file, self._first = one_file, None
        self._ignored = []

    def path(self):
        """Today's file of this writer (the first one's, for `one_file`)."""
        if self._first:
            return self._first
        path = os.path.join(self.where, "%s-%s-%d-%s.jsonl" % (self.layer, self.source, os.getpid(),
                                                                datetime.date.today().strftime("%Y%m%d")))
        if self.one_file:
            self._first = path
        return path

    def write(self, kind, **fields):
        """Add one record of `kind` (one of KINDS) with `fields`, as one whole line. True when it was written; False
        for a sample a file at FILE_CAP turned away (its one `capped` record written in its place, the first time).
        Raises OSError when the line could not be written whole."""
        if kind not in KINDS:
            raise ValueError("No record kind %r." % (kind,))
        record = {"t": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "layer": self.layer,
                  "source": self.source, "kind": kind, **fields}
        with _lock:
            path = self._today()
            try:
                size = os.path.getsize(path)   # unbounded: the records' folder, this PC's own
            except FileNotFoundError:
                size = 0
            if kind == SAMPLE and size >= FILE_CAP:
                if path in _capped:
                    return False
                _capped.add(path)
                record = {"t": record["t"], "layer": self.layer, "source": self.source, "kind": CAPPED,
                          "said": "This file reached %d MB: it takes no more samples today; events and kills still "
                                  "go in." % (FILE_CAP // 2 ** 20)}
                _append(path, record)
                return False
            _append(path, record)
            return True

    def ceilings(self):
        """This PC's changes to the ceilings, read now from resources.CEILINGS_FILE in this writer's folder (a change
        holds from the next check, no restart): resources.overrides' {(limit, layer): value}, for resources.over. An
        entry that cannot be taken is ignored, its default holding, and said in one `ceilings` record -- again only
        when what is ignored changes; a file that cannot be read is all ignored, the same way (ceilings_read)."""
        changed, ignored = ceilings_read(self.where)
        if ignored and ignored != self._ignored:
            self.write(CEILINGS, said=" ".join(ignored))
        self._ignored = ignored
        return changed

    def _today(self):
        path = self.path()
        if path != self._day:   # the first write, or a new day: the folder made, the old files gone
            os.makedirs(self.where, exist_ok=True)
            prune(self.where)
            self._day = path
        return path


def ceilings_read(where=None):
    """This PC's ceilings file in `where` (the records' folder), read now and written nothing: resources.overrides'
    ({(limit, layer): value}, [a sentence for each entry ignored]). No file is no change; a file that cannot be read
    (held open by an editor, not text, not JSON) is all ignored, said in one sentence, and the defaults hold."""
    try:
        with open(os.path.join(where or folder(), resources.CEILINGS_FILE), encoding="utf-8") as handle:
            return resources.overrides(json.load(handle))
    except FileNotFoundError:
        return {}, []
    except (OSError, ValueError) as e:   # its path not said
        return {}, ["%s could not be read (%s): the defaults hold." % (resources.CEILINGS_FILE,
                                                                        getattr(e, "strerror", None) or e)]


def _append(path, record):
    line = (json.dumps(record, separators=(",", ":")) + "\n").encode("ascii")
    handle = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0))
    try:
        written = os.write(handle, line)
    finally:
        os.close(handle)
    if written != len(line):
        raise OSError("A resource record was cut short: %d of %d bytes written." % (written, len(line)))


def prune(where=None, days=KEEP_DAYS):
    """Delete the record files in `where` last written more than `days` ago: the number deleted. Nothing but a record
    file's name is touched (the dismissed warnings live in this folder too)."""
    where = where or folder()
    oldest = time.time() - days * 86400
    removed = 0
    for name, path, written, _size in _files(where):
        if written < oldest and launcher.remove(path):
            removed += 1
    return removed


def _files(where):
    """(name, path, last written, size) of each record file in `where`, newest first."""
    try:
        names = [name for name in os.listdir(where) if NAME.match(name)]   # unbounded: the records' folder, this PC's own
    except FileNotFoundError:
        return []
    found = []
    for name in names:
        path = os.path.join(where, name)
        try:
            stat = os.stat(path)   # unbounded: the records' folder, this PC's own
        except FileNotFoundError:
            continue
        found.append((name, path, stat.st_mtime, stat.st_size))
    found.sort(key=lambda entry: (entry[2], entry[0]), reverse=True)
    return found


def read(where=None, days=KEEP_DAYS, at_most=READ_AT_MOST):
    """The records of the last `days` days: {"records": [record], "cut": True when the bound stopped the read}, the
    newest file first and, in each file, its newest record first. A line that is not a whole record (the last, cut
    short by a kill) is passed over."""
    oldest = time.time() - days * 86400
    records, left, cut = [], at_most, False
    for _name, path, written, size in _files(where or folder()):
        if written < oldest:
            break
        if left <= 0:
            cut = True
            break
        try:
            if size > left:
                data, cut = logs.tail_of(path, left), True
            else:
                with open(path, "rb") as handle:
                    data = handle.read()
        except FileNotFoundError:
            continue
        left -= len(data)
        records.extend(reversed(_whole_records(data)))
        if cut:
            break
    return {"records": records, "cut": cut}


def _whole_records(data):
    found = []
    for line in data.split(b"\n"):
        try:
            record = json.loads(line)
        except ValueError:   # empty, or cut short (UnicodeDecodeError is a ValueError)
            continue
        if isinstance(record, dict):
            found.append(record)
    return found
