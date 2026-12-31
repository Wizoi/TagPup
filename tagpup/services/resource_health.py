"""A resource record made a warning: the one place it happens (docs/plans/resource-health.md, "Warnings"). What it
gives is told to the owner (2026-12-20) on Admin's overview, in Needs attention (web/workbench/admin.js, over GET
/api/activity/overview), counted on the rail's Admin entry (GET /api/activity/attention); both are
tagpup.services.activity.attention, handed warnings(); and marked in the Status page's Resources tab (graphs). Nothing
else shows it.

The records are tagpup.resource_records' (every layer's writers: the tier runner, the sweep, the server's watcher). A
record warns by its kind (WARNED); a `child` or a `gpu` record only when it says `"unexpected": true` (the others of
those kinds are the tree's own children and turns, kept for the graphs).

- **Collapsed** by (kind, layer, subject): one warning with how many records, the first and the last. The subject is
  the tree's `what` and the one field that tells a kind's records apart (WARNED: a kill's or a near's `limit`, an
  unexpected port's `port`, a child's `child.what`, a Tcpip event's `event`), so a kill repeating every minute is one
  warning, its count rising.
- **An event** (a kill, a leak, a Tcpip exhaustion, an unexpected port or child) stays until dismissed. **A state** (near
  a ceiling, growth, the card's two: a TagPup process on it with no work under way, memory the server keeps on it;
  each its `why`, with a next step of its own; a disk TagPup uses below its floor, its `disk` the subject) is written by its writer at every look that
  shows it, and resolves when the newest look of that writer -- its `sample`, or its tree's `end` -- came without it.
- **Dismissed** (dismiss(key)): the time of the warning's newest record is kept in DISMISSED, in the records' folder,
  written whole. A record after it shows the warning again, counted from there; for a state, a new spell after it
  resolved. Dismissing a warning not shown changes nothing: two tabs or a double click are one dismissal. A dismissal
  is kept while a record of its warning is still read (resource_records.read keeps a file by its last write, so a
  record's own time can be past KEEP_DAYS while it is read), and goes with the last of them.
- **A Tcpip port event is told only when the PC was short of ports** (owner, 2026-12-25, #5880): when its
  protocol's ephemeral ports in use on the whole PC, at the minute it was recorded (`system.tcp_ephemeral` or
  `system.udp_ephemeral`), were at least half their ceiling in force (`system_tcp_ephemeral` / `system_udp_ephemeral`),
  or were not counted. Windows logged three from 2026-12-22 to 25 with 33 to 35 UDP and 348 to 424 TCP of 16,384 in
  use; such an event is a mark on the graphs alone, by the one rule in `_shown`.
- **A test run's warnings are not told** (owner, 2026-12-25; reopens #5770, "every layer"): a record whose layer is
  in NOT_TOLD (`test`) is passed over by the one rule in `_shown`, so Needs attention, the rail's count and a dismissal
  agree (a dismiss of a test's key answers 0, as for any warning gone); on 2026-12-24 8 of the 11 things Needs attention
  held were tests that left a process. The graphs keep them: the leak is still marked on the Resources tab's time line,
  and a dismissal made before stays drawn "dismissed".
- **A record that is not whole** (cut short, or with no time, layer or source it can be read by) is passed over; a
  folder that cannot be read is said (`failed`), never read as "no warnings".
- **The graphs** (graphs(): the Status page's Resources section, GET /api/activity/resources): each writer's samples of
  the last days as series, one a layer, source and process (a hand-over's two servers on one port are two), at most
  POINTS points each -- a week of the server's 60 s samples is about 10,000, taken in runs, a point the most of its run
  so a peak is never smoothed away, a look that failed a gap and never a zero; the events that warn, whole, each
  saying whether its warning is dismissed; and the ceilings in force (tagpup.core.resources.in_force) with the path of
  this PC's ceilings file and what of it was ignored, each limit beside what the server's newest look found of it; and
  of each figure the most in the days beside its ceiling, and how that stands (normal, near, past: _stands, the one
  rule, a limit's newest look judged by it too). What each figure, mark and limit is called, its unit and when it warns
  are said here (FIGURES, WARNED, LIMITS): the page holds no copy. Who has the card's turn is asked at each call (gpu.holder_now), never kept.
- **Told to the owner's phone** (docs/plans/door-hardening.md, DH4): tell_new, a look a minute on the server's
  background task (tagpup.runtime's RESOURCE_WARNINGS_TOLD), tells each warning shown that began since this process
  began to tell and since it last saw it: an event (a kill, a port) at each record newer than the last it saw of its key,
  a state (a disk low) once a spell, by the spell's first record (_warning's `began`), never again however long the
  spell outlasts the week read. A disk running low as alerts.DISK_LOW with its free GB, any other as
  alerts.STRUGGLING with how many; seen once alerts.tell queued it, else asked again at the next look. The same rule
  as Needs attention (_shown), so the phone and the page agree; a warning that began before this process began is the
  process before it's to have told.
- **The public address** (DH11; PublicAddress): the server's watch hands each of its looks here, not through the
  records. SILENT_LOOKS in a row unanswered tell alerts.ADDRESS_SILENT once, and again only after it has answered; no
  address to ask (none set, or closed by the owner) begins the count again. Kept in this process's memory: a server
  started while the address is still dark tells it once more.
- **Read again only when the folder changed.** A week of the server's samples is about 10,000 records, 0.1 s to read
  (2026-12-20); it is asked often: Needs attention and the rail's count when shown, when
the page is looked at again and after an action. The answer is kept by the folder's names, sizes
and times and the day, and read again when one of them moves: a record written, a file pruned, a dismissal.
"""
import datetime
import json
import logging
import math
import os
import threading
import time

from tagpup import launcher
from tagpup import resource_records as records
from tagpup.core import dates, resources
from tagpup.ml import gpu
from tagpup.services import alerts

logger = logging.getLogger(__name__)

#: The dismissed warnings' file, in the records' folder (resource_records.prune deletes only record files).
DISMISSED = "dismissed.json"

#: Whether a warning stays until dismissed, or resolves when its writer's newest look no longer shows it.
EVENT, STATE = "event", "state"

#: What the owner does about each of the card's states (tagpup.jobs.resource_watch writes `why`; the plan's "The card").
UNKNOWN_STEP = ("The graphics card shows a state this version of TagPup does not name. Restart TagPup when "
                "nothing runs, and report it if it happens again.")

CARD_STEPS = {
    "no work": "A TagPup process is on the graphics card while no TagPup work is under way: an index child that "
               "finished and has not exited, a model loaded outside TagPup's own (#750), or the server keeping its "
               "context after its idle release. If it is still there at the next look, end that process and "
               "report it.",
    "server: no work": "This server's own context is on the graphics card after its idle release, with no work under "
                       "way. Restart TagPup when nothing runs, and report it if it happens again.",
    "reserved": "This server keeps memory on the graphics card after its work ended: its idle release did not "
                "give it back. Restart TagPup when nothing runs, and report it if it happens again.",
}

#: A `near`'s next step, by what its tree is to the server (its `stops`, whether TagPup stops that tree at its ceiling:
#: a child of the server) and whether it is past a ceiling: a tree never stopped (the server itself, a TagPup process the
#: server did not start: tagpup.jobs.resource_watch.NEVER_STOPPED) is told so, half way or past; a child of the server
#: past one is stopped, and its record a `kill`.
NEAR_STEPS = {
    "stops": "Watch it: at its ceiling TagPup stops it. If it stays near, find out what it is holding.",
    "never": "TagPup does not stop this one: if it stays near, find out what it is holding, and restart TagPup, or "
             "end that process, when nothing runs.",
    "past": "TagPup does not stop this one: restart TagPup, or end that process, when nothing runs. If it comes back, "
            "find out what it is holding and report it.",
}

#: What a mark of the graphs is, in words, by its kind: WARNED's events, less a ceilings.json entry's, which is no mark.
MARKED = {
    records.EXHAUSTION: "Windows logged a port shortage",
    records.KILL: "Stopped at a ceiling",
    records.PORT: "A port it did not bind",
    records.LEAK: "A test left a process",
    records.CHILD: "A child not started by TagPup",
}

#: What the owner does about a disk running low (tagpup.jobs.resource_watch writes `disk`; resources.DISK_FLOOR).
DISK_STEP = ("Free space on that disk. Status > Resources, under Storage, shows each folder TagPup fills there and how "
             "much it takes: old snapshots and backups are usually the most, and thumbnails and playable copies are made "
             "again when they are needed. Other programs' files on the disk count too. The warning goes by itself at the "
             "server's first look with enough free.")

#: Each kind of record that warns: EVENT or STATE, the field beside the tree's `what` that names its subject (None:
#: the tree alone), and what the owner does about it (the card's: by its `why`, CARD_STEPS; a near's: NEAR_STEPS).
WARNED = {
    records.KILL: (EVENT, "limit", "Nothing is left running: TagPup stopped it. If it comes back, the job or test that "
                                   "keeps going past its ceiling needs fixing: report it with when it happened."),
    records.LEAK: (EVENT, None, ""),  # a test layer's record: a mark of the graphs only (NOT_TOLD), no step to tell
    records.EXHAUSTION: (EVENT, "event", "The PC was using many of its ports. If TagPup's share is small, another "
                                         "program held them; if it is large, restart TagPup and report it."),
    records.PORT: (EVENT, "port", "TagPup did not open this port on purpose: restart TagPup and report it."),
    records.CHILD: (EVENT, "child", "A process TagPup did not start through its own processes ran in its tree: "
                                    "report it."),
    records.NEAR: (STATE, "limit", NEAR_STEPS),
    records.GROWTH: (STATE, "limit", "Restart TagPup when nothing runs; if it grows again, report it: something holds "
                                     "on to what it no longer uses."),
    records.GPU: (STATE, "why", CARD_STEPS),
    records.CEILINGS: (EVENT, None, "Fix the entry named in ceilings.json; the default holds until then."),
    records.DISK: (STATE, "disk", DISK_STEP),
}

#: Kinds whose records warn only when they say so: the rest of them are a tree's own children and turns.
UNEXPECTED_ONLY = (records.CHILD, records.GPU)

#: A writer's looks: what a state warning's resolution is judged by.
LOOKS = (records.SAMPLE, records.END)

#: The layers whose warnings are not told in Needs attention or counted (owner, 2026-12-25); the graphs hold them.
NOT_TOLD = (resources.TEST,)

#: The layers in the words the page shows.
LAYER_SAID = {resources.DEV: "Development", resources.TEST: "Testing", resources.PROD: "This PC's server"}

#: The most days the graphs reach back: as long as the records are kept.
DAYS = records.KEEP_DAYS

#: The most points a series of the graphs holds: more samples are taken in runs of as many as it takes, each point the
#: most of its run.
POINTS = 2000

#: What a point holds after its time (seconds since the epoch), each a sample's figure or None when it was not looked
#: at, by its name, with the limit it is judged by (resources.CEILINGS), whose words and unit are its graph's; or, for
#: one no limit holds, None and its own: (name, limit, words, unit).
FIGURES = (
    ("tcp", "tcp_held", None, None),
    ("time_wait", "time_wait", None, None),
    ("udp", "udp", None, None),
    ("listening", None, "Ports listened on", ""),
    ("children", "children", None, None),
    ("handles", "handles", None, None),
    ("card_mb", None, "Graphics card memory in use, the whole card", "MB"),
)

#: How a figure stands to its ceiling, the least first, and what the page says of it.
STANDS = {"normal": "normal", "near": "near its ceiling", "past": "past its ceiling"}

#: When a limit warns (tagpup.jobs.resource_watch._ceilings_judged): one acted on, one of a run's time, and the
#: machine's own totals.
_ACTED = ("At half its ceiling. At the ceiling, a run the server started is stopped; the server itself is only warned "
          "about.")
_TIMED = "At its ceiling, a test file or a shell left behind is stopped. The server has no such limit."
_MACHINE = ("Never by itself: other programs hold most of them. Windows logging a port shortage while they are at "
            "half their ceiling is what warns.")

#: How each limit of resources.CEILINGS is said: (words, unit, when it warns), and those the tab shows as tiles.
LIMITS = {
    "tcp_held": ("Network connections held open", "", _ACTED),
    "time_wait": ("Closed connections Windows still keeps", "", _ACTED),
    "time_wait_churn": ("Connections closed each minute", "", _ACTED),
    "udp": ("UDP ports in use", "", _ACTED),
    "children": ("Processes it started", "", _ACTED),
    "handles": ("Handles, in its busiest process", "", _ACTED),
    "threads": ("Threads, in its busiest process", "", _ACTED),
    "private_mb": ("Memory", "MB", _ACTED),
    "seconds": ("How long a run lasts", "s", _TIMED),
    "system_tcp_ephemeral": ("TCP ports in use on the whole PC", "", _MACHINE),
    "system_udp_ephemeral": ("UDP ports in use on the whole PC", "", _MACHINE),
}
TILES = ("tcp_held", "udp", "children", "private_mb")

#: Dismissals are read and written whole, one at a time in this process.
_turn = threading.Lock()

#: The last answer of each folder, by what the folder held when it was read: {folder: (held, answer)}.
_kept = {}

#: The last graphs of each folder and days, by what the folder held: {(folder, days, bound): (held, answer)}.
_graphed = {}

#: How often tell_new looks, in seconds: the server's resource watch samples once a minute.
TELL_EVERY = 60
#: What this process last saw of each warning, by its key: the time of its newest record, at a look that did not tell it
#: or once it was told; and since when it tells: a warning that began before is the process before it's (a hand-over,
#: a restart), not told again. One entry a key: as many as the warnings shown in a week.
_seen = {}
_telling_since = datetime.datetime.now(datetime.timezone.utc)
#: Whether tell_new's last look could not read the records: a failure is logged once, not each minute.
_unread = False


#: The looks in a row the public address does not answer before the phone is told.
SILENT_LOOKS = 3


class PublicAddress:
    """What the looks at the public address have found (the module's "The public address")."""

    def __init__(self):
        self._unanswered, self._told = 0, False

    def looked(self, answered):
        """One look: True answered, False not, None nothing to ask. Whether this look told the phone: an alert that
        was not queued is asked again at the next look."""
        if answered is not False:
            self._unanswered = 0
            if answered:
                self._told = False
            return False
        self._unanswered += 1
        if self._told or self._unanswered < SILENT_LOOKS:
            return False
        self._told = alerts.tell(alerts.ADDRESS_SILENT)
        if self._told:
            logger.warning("The public address did not answer %d looks in a row.", self._unanswered)
        return self._told


def warnings(where=None):
    """The warnings the records in `where` (the records' folder) give now: {"warnings": [{"key", "kind", "layer",
    "layer_said", "subject", "stays", "sentence", "next_step", "count", "since", "last"}], "failed": None or the sentence
    why the folder could not be read, "cut": the records' read stopped at its bound}, newest first. `since` and `last`
    are local times, YYYY-MM-DD HH:MM:SS: of the first and newest record shown."""
    try:
        return _answered(where or records.folder())[0]
    except (OSError, ValueError) as e:
        return {"warnings": [], "failed": "TagPup could not read its resource records: %s" % e, "cut": False}


def _answered(where):
    """(what warnings answers, the warnings shown with their records: _shown's), read again only when the folder
    changed. OSError or ValueError when it cannot be read."""
    held = _held(where)
    if where in _kept and _kept[where][0] == held:
        return _kept[where][1:]
    read = records.read(where)
    dismissed = _dismissed(where)
    shown = _shown(read["records"], dismissed, records.ceilings_read(where)[0])
    answer = {"warnings": [_public(each) for each in shown], "failed": None, "cut": read["cut"]}
    _kept[where] = (held, answer, shown)
    return answer, shown


def tell_new(where=None):
    """Tell the owner's phone each warning shown now (the one rule, _shown) that began (_warning's `began`) since this
    process began to tell and after the newest record of it this process saw (_seen): a disk running low as
    alerts.DISK_LOW with its free GB, one each; the others as one alerts.STRUGGLING with how many. How many alerts.tell
    queued: one it did not (its kind's budget spent, the queue full, no sender) is asked again at the next look. A
    folder that cannot be read tells nothing: Needs attention says it (warnings' `failed`), and this logs its class once
    until it is read again."""
    global _unread
    try:
        shown = _answered(where or records.folder())[1]
    except (OSError, ValueError) as e:
        if not _unread:
            logger.warning("Resource warnings are not told by phone: the records cannot be read (%s).",
                           type(e).__name__)
        _unread = True
        return 0
    _unread = False
    new = []
    for each in shown:
        if each["began"] >= _telling_since and (each["key"] not in _seen or each["began"] > _seen[each["key"]]):
            new.append(each)
        else:
            _seen[each["key"]] = each["through"]
    told = [each for each in new if each["kind"] == records.DISK
            and alerts.tell(alerts.DISK_LOW, int(each["newest"]["free_gb"]))]
    others = [each for each in new if each["kind"] != records.DISK]
    if others and alerts.tell(alerts.STRUGGLING, len(others) if len(others) > 1 else None):
        told.extend(others)
    _seen.update((each["key"], each["through"]) for each in told)
    return len(told)


def graphs(days=DAYS, where=None):
    """The records of the last `days` days (at most DAYS) as the Resources section draws them: {"series": [{"layer",
    "source", "pid", "what", "first", "last", "samples", "every", "points": [[t, *FIGURES]]}], "marks": [{"t", "at",
    "layer", "source", "kind", "words", "subject", "said", "key", "dismissed"}], "figures": [{"figure", "words",
    "unit", "limit", "size", "peaks": {layer or "all": {"layer", "most", "ceiling", "stands", "said"}}}],
    "ceilings": {"file", "ignored", "limits": [{"limit", "words", "unit", "warns", "tile", "acts", "now", "stands",
    "layers": {layer: {"ceiling", "from", "warns_at"}}}]}, "looked": when the server last looked, or None, "looked_said": the sentence for it ("" when the records could not be read), "card": {"used_mb",
    "total_mb"} as that look found it, "turn": who has the card now, in a sentence, "layers": LAYER_SAID, "folder",
    "days", "now", "cut", "failed"}. A limit's `now` is what that look found, None when it was not read;
    its `warns_at`, where a warning is written before the ceiling, None in a layer that has none. A figure's `peaks`:
    _peaks.
    A series is one writer's samples by its layer, source and process, oldest first, `every` samples a point (1 when it
    holds no more than POINTS); a mark is a record of an event that warns (WARNED's events: a kill, a leak, a Tcpip
    exhaustion, an unexpected port or child), `dismissed` when a dismissal covers it. `t` is seconds since the
    epoch, `at` the time as TagPup records one. A folder that cannot be read is `failed`, never no records."""
    where = where or records.folder()
    days = max(1, min(int(days), DAYS))
    now = time.time()
    try:
        asked = (where, days, records.READ_AT_MOST)
        held = _held(where)
        if asked in _graphed and _graphed[asked][0] == held:
            # Nothing moved: only the moment is new, and who has the card.
            return dict(_graphed[asked][1], now=round(now), turn=_turn_said())
    except OSError:
        asked = held = None
    answer = _graphs(days, where, now)
    if answer["failed"] is None and asked is not None:
        _graphed[asked] = (held, answer)
    return dict(answer, turn=_turn_said())


def _turn_said():
    """Who has the graphics card's turn now, in a sentence."""
    holder = gpu.holder_now()
    if holder is None:
        return "Its turn: no one."
    return "Its turn: %s, since %s." % (holder["what"], _said(datetime.datetime.fromtimestamp(holder["since"]))[:16])


LOOKED_NEVER = "This PC's server has written no look at what it uses in these days."
LOOKED_AT = "As this PC's server found them at %s; it looks %s."


def _every_said():
    seconds = resources.LOOK_SECONDS
    return "once a minute" if seconds == 60 else "every %d seconds" % seconds


def _graphs(days, where, now):
    changed, ignored = records.ceilings_read(where)
    answer = {"series": [], "marks": [], "figures": [],
              "ceilings": _ceilings(where, changed, ignored), "looked": None, "looked_said": LOOKED_NEVER, "card": _card({}), "layers": LAYER_SAID, "folder": where, "days": days, "now": round(now), "cut": False, "failed": None}
    try:
        read = records.read(where, days, records.READ_AT_MOST)
        dismissed = _dismissed(where)
    except (OSError, ValueError) as e:
        answer["failed"] = "TagPup could not read its resource records: %s" % e
        answer["looked_said"] = ""   # the looks may be there, unread: nothing is said of them
        return answer
    oldest = now - days * 86400
    samples, looks = {}, {}
    for record in reversed(read["records"]):   # oldest first
        when = _time(record)
        if when is None or not _whole(record) or when.timestamp() < oldest:
            continue
        if record["kind"] == records.SAMPLE:
            tree = record.get("tree") if isinstance(record.get("tree"), dict) else {}
            pid = tree.get("pid") if isinstance(tree.get("pid"), int) else None
            writer = (record["layer"], record["source"], pid)
            samples.setdefault(writer, (tree.get("what"), []))[1].append([round(when.timestamp())] + _figures(record))
            if record["layer"] == resources.PROD:
                earlier, looks[writer] = looks.get(writer), record
                newest = (when, record, earlier)
        elif _warns(record) and WARNED[record["kind"]][0] == EVENT and record["kind"] != records.CEILINGS:
            key = _key(record)
            answer["marks"].append({"t": round(when.timestamp()), "at": _said(when), "layer": record["layer"],
                                    "source": record["source"], "kind": record["kind"],
                                    "words": MARKED[record["kind"]], "subject": _subject(record),
                                    "said": record.get("said"), "key": key,
                                    "dismissed": _covered(when, dismissed.get(key))})
    if looks:
        when, look, earlier = newest
        answer.update(looked=round(when.timestamp()), looked_said=LOOKED_AT % (_said(when), _every_said()),
                      card=_card(look),
                      ceilings=_ceilings(where, changed, ignored, look, earlier))
    for (layer, source, pid), (what, points) in samples.items():
        points.sort(key=lambda point: point[0])
        every = max(1, math.ceil(len(points) / POINTS))
        answer["series"].append({"layer": layer, "source": source, "pid": pid, "what": what,
                                 "first": points[0][0], "last": points[-1][0], "samples": len(points), "every": every,
                                 "points": [_most(points[at:at + every]) for at in range(0, len(points), every)]})
    answer["series"].sort(key=lambda each: (each["layer"], each["first"]))
    answer["marks"].sort(key=lambda each: each["t"])
    answer["figures"] = _figures_said(answer["series"], answer["ceilings"]["limits"], answer["card"])
    answer["cut"] = read["cut"]
    return answer


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _card(sample):
    """The graphics card's memory as a sample found it, MiB: in use and in all, None when it was not read."""
    card = sample.get("gpu") if isinstance(sample.get("gpu"), dict) else {}
    return {"used_mb": _number(card.get("used_mb")), "total_mb": _number(card.get("total_mb"))}


def _figures(sample):
    """FIGURES of a sample record: a figure it does not hold as a number (a look that failed) None."""
    held = resources.tcp_held(sample)
    listening = sample.get("listening")
    return [held, _number(sample.get("time_wait")), _number(sample.get("udp")),
            len(listening) if isinstance(listening, list) else None, _number(sample.get("children")),
            _number(sample.get("handles")), _card(sample)["used_mb"]]


def _most(run):
    """One point for a run of samples: the first's time, and each figure the most of the run (None when none had it)."""
    point = [run[0][0]]
    for at in range(1, len(FIGURES) + 1):
        values = [each[at] for each in run if each[at] is not None]
        point.append(max(values) if values else None)
    return point


def _figures_said(series, limits, card):
    """FIGURES as the graphs show them: each its words and unit (its limit's, when one holds it), the `size` it cannot
    pass (the card's memory; None for the others), and its _peaks."""
    limits = {limit["limit"]: limit for limit in limits}
    said = []
    for at, (name, limit, words, unit) in enumerate(FIGURES, start=1):
        judged = limits[limit] if limit else {"words": words, "unit": unit, "layers": {}}   # a name CEILINGS lacks is an error
        said.append({"figure": name, "words": judged["words"], "unit": judged["unit"], "limit": limit,
                     "size": card["total_mb"] if name == "card_mb" else None,
                     "peaks": _peaks(series, at, judged["layers"])})
    return said


def _peaks(series, at, held):
    """The most of the figure `at` of a point in the days, for each layer with a series and for "all" of them: {layer:
    {"layer", "most": None when no look read it, "ceiling": None when no limit holds it, "stands": a name of STANDS or
    None, "said": its words, or ""}}. "all" is the layer nearest its own ceiling, one that stands worse before one that
    does not: a test run is warned of nothing at half its ceiling, and never hides that the server was."""
    peaks = {}
    for layer in sorted({each["layer"] for each in series}):
        read = [point[at] for each in series if each["layer"] == layer for point in each["points"]
                if point[at] is not None]
        most, limit = max(read, default=None), held.get(layer, {"ceiling": None, "warns_at": None})
        stands = _stands(most, limit["ceiling"], limit["warns_at"])
        peaks[layer] = {"layer": layer, "most": most, "ceiling": limit["ceiling"], "stands": stands,
                        "said": STANDS.get(stands, "")}

    def nearest(peak):
        if peak["most"] is None:
            return (-1, 0)
        return (list(STANDS).index(peak["stands"] or "normal"), peak["most"] / (peak["ceiling"] or 1))

    if peaks:
        peaks["all"] = max(peaks.values(), key=nearest)
    return peaks


def _stands(value, ceiling, warns_at):
    """How `value` stands to its ceiling, a name of STANDS: at the ceiling it is past it, as resources.over judges it;
    None when it was not read or has no ceiling."""
    if value is None or ceiling is None:
        return None
    if value >= ceiling:
        return "past"
    return "near" if warns_at is not None and value >= warns_at else "normal"


def _ceilings(where, changed, ignored, look=None, earlier=None):
    """The limits in force in every layer, in CEILINGS' order, each its value and whether it is the default or this
    PC's file's, and where it warns before that (`warns_at`: resources.NEAR of an acting limit of the server's, whose
    watch alone writes a `near`; None for the others), in LIMITS' words; and what `look`, the server's newest (`earlier`, the one before it), found of each
    that holds for it: the figure, None when not read, and how it stands near its ceiling, or ""."""
    look = look or {}
    limits = {}
    for ceiling in resources.CEILINGS:
        words, unit, warns = LIMITS[ceiling.limit]
        limits[ceiling.limit] = {"limit": ceiling.limit, "words": words, "unit": unit, "warns": warns,
                                 "tile": ceiling.limit in TILES, "acts": ceiling.acts,
                                 "now": resources.value_of(ceiling.limit, look, earlier),
                                 "stands": "", "layers": {}}
    for layer in resources.LAYERS:
        for ceiling in resources.in_force(layer, changed):
            warns_at = ceiling["ceiling"] * resources.NEAR if ceiling["acts"] and layer == resources.PROD else None
            limits[ceiling["limit"]]["layers"][layer] = {"ceiling": ceiling["ceiling"], "from": ceiling["from"],
                                                         "warns_at": warns_at}
    for limit in limits.values():
        servers = limit["layers"].get(resources.PROD)
        if servers is None:
            limit["now"] = None   # no limit of the server's
        elif limit["acts"]:   # one that never acts is shown, not stood at: its words say "never by itself"
            stands = _stands(limit["now"], servers["ceiling"], servers["warns_at"])
            limit["stands"] = STANDS[stands].capitalize() if stands in ("near", "past") else ""
    return {"file": os.path.join(where, resources.CEILINGS_FILE), "ignored": ignored, "limits": list(limits.values())}


def _held(where):
    """What the folder holds, as far as an answer depends on it: each file's name, size and time, and the day."""
    try:
        names = sorted(os.listdir(where))   # unbounded: the records' folder, this PC's own
    except FileNotFoundError:
        names = []
    found = [datetime.date.today()]
    for name in names:
        try:
            stat = os.stat(os.path.join(where, name))   # unbounded: the records' folder, this PC's own
        except FileNotFoundError:
            continue
        found.append((name, stat.st_size, stat.st_mtime_ns))
    return tuple(found)


def dismiss(key, where=None):
    """Dismiss the warning `key` (warnings()' `key`) until a record after its newest shows it again: 1 when it was
    shown and is dismissed now, 0 when it was not shown (dismissed already, resolved, or no such key). Raises OSError
    when the records or the dismissed file cannot be read or written."""
    where = where or records.folder()
    with _turn:
        dismissed = _dismissed(where)
        listed = records.read(where)["records"]
        found = [each for each in _shown(listed, dismissed, records.ceilings_read(where)[0]) if each["key"] == key]
        if not found:
            return 0
        read = {_key(record) for record in listed if _time(record) is not None and _whole(record) and _warns(record)}
        kept = {name: when for name, when in dismissed.items() if name in read}   # the others' records are gone
        kept[key] = found[0]["through"]
        launcher.write_json(os.path.join(where, DISMISSED),
                            {"dismissed": {name: when.isoformat() for name, when in sorted(kept.items())}})
        return 1


def _covered(when, covered):
    """Whether a dismissal (`covered`, the time of the newest record it covered, or None) covers a record made at `when`:
    Needs attention and the Resources marks both ask here."""
    return covered is not None and when <= covered


def _dismissed(where):
    """{key: the time of the newest record its dismissal covered}; none when the file is not there yet."""
    try:
        with open(os.path.join(where, DISMISSED), encoding="utf-8") as handle:
            held = json.load(handle)
    except FileNotFoundError:
        return {}
    return {str(key): datetime.datetime.fromisoformat(when) for key, when in held["dismissed"].items()}


def _time(record):
    try:
        return datetime.datetime.fromisoformat(record["t"])   # Writer.write's, with its offset
    except (KeyError, TypeError, ValueError):
        return None


def _whole(record):
    return (record.get("layer") in resources.LAYERS and isinstance(record.get("source"), str)
            and isinstance(record.get("kind"), str))


def _warns(record):
    return record["kind"] in WARNED and (record["kind"] not in UNEXPECTED_ONLY or record.get("unexpected") is True)


def _key(record):
    return "%s|%s|%s" % (record["kind"], record["layer"], _subject(record))


def _subject(record):
    tree = record.get("tree") if isinstance(record.get("tree"), dict) else {}
    parts = [str(tree["what"])] if tree.get("what") else []
    field = WARNED[record["kind"]][1]
    value = record.get(field) if field else None
    if isinstance(value, dict):
        value = value.get("what")
    if value is not None:
        parts.append(("port %s" if field == "port" else "event %s" if field == "event" else "%s") % (value,))
    return ": ".join(parts) or record["source"]


def _shown(listed, dismissed, changed):
    """The warnings `listed` (resource_records.read's records) give, less those `dismissed` covers, newest first; each
    with `through`, the time of its newest record, and `began`, of the record that began it (_warning). A Tcpip port event the PC was not short of ports for is passed over
    (_short, by the ceilings in force: `changed`, ceilings_read's)."""
    timed = sorted(((when, record) for when, record in ((_time(each), each) for each in listed)
                    if when is not None and _whole(record)), key=lambda each: each[0], reverse=True)
    groups, spells = {}, {}
    seen_since, looked, closed, writers_keys = {}, set(), set(), {}
    for when, record in timed:   # newest first; one writer's records of one second keep its file's order
        if record["layer"] in NOT_TOLD:
            continue
        writer = (record["layer"], record["source"])
        if record["kind"] in LOOKS:
            for key in writers_keys.get(writer, ()):
                if key not in seen_since.get(writer, ()):
                    closed.add((key, writer))   # a look of its writer came without it: its spell ends here
            seen_since[writer] = set()
            looked.add(writer)
            continue
        if not _warns(record) or (record["kind"] == records.EXHAUSTION and not _short(record, changed)):
            continue
        key = _key(record)
        groups.setdefault(key, {"kind": record["kind"], "layer": record["layer"], "subject": _subject(record),
                                "records": []})
        groups[key]["records"].append((when, record))
        if WARNED[record["kind"]][0] == STATE:
            if key not in writers_keys.setdefault(writer, set()):
                writers_keys[writer].add(key)
                if writer in looked:
                    closed.add((key, writer))   # not in its writer's newest look: resolved
            if (key, writer) not in closed:
                spells.setdefault(key, []).append((when, record))
                seen_since.setdefault(writer, set()).add(key)
    shown = []
    for key, group in groups.items():
        stays = WARNED[group["kind"]][0]
        covered = dismissed.get(key)
        if stays == EVENT:
            taken = [each for each in group["records"] if not _covered(each[0], covered)]
        else:
            taken = sorted(spells.get(key, []), key=lambda each: each[0], reverse=True)
            if taken and covered is not None and taken[-1][0] <= covered:
                taken = []   # the spell the dismissal covered goes on
        if taken:
            shown.append(_warning(key, group, stays, taken))
    shown.sort(key=lambda each: each["through"], reverse=True)
    return shown


def _warning(key, group, stays, listed):
    """The warning of `listed`, its records shown, newest first. `began`: when what is told of it began, an event's
    newest record (each is one that happened), a state's first (its spell's, which goes on)."""
    newest = listed[0][1]
    sentence = newest.get("said") or "%s: %s." % (group["kind"], group["subject"])
    if group["kind"] == records.EXHAUSTION:
        sentence = "%s %s" % (sentence, _share(newest))
    step = WARNED[group["kind"]][2]
    return {"key": key, "kind": group["kind"], "layer": group["layer"], "layer_said": LAYER_SAID[group["layer"]],
            "subject": group["subject"], "stays": stays, "sentence": sentence,
            "next_step": step if isinstance(step, str) else step.get(_step_of(newest), UNKNOWN_STEP), "count": len(listed),
            "since": _said(listed[-1][0]),
            "last": _said(listed[0][0]), "through": listed[0][0],
            "began": listed[0][0] if stays == EVENT else listed[-1][0], "newest": newest}


def _step_of(record):
    """The next step of a kind with more than one: a near's, whether it is past its ceiling; the card's, its why, and for
    "no work" whose pid it is (the server's own is not ended by the owner)."""
    if record["kind"] == records.NEAR:
        return "past" if record.get("past") else "stops" if record.get("stops") else "never"
    if record["why"] == "no work" and (record.get("tree") or {}).get("what") == resources.SERVER:
        return "server: no work"
    return record["why"]


def _short(record, changed):
    """Whether the PC was short of ports as the Tcpip event `record` was recorded: its protocol's ephemeral ports in use
    on the whole PC at least half their ceiling in force, or not counted (a look that failed hides no shortage)."""
    udp = record.get("event") == 4266
    used = (record.get("system") or {}).get("udp_ephemeral" if udp else "tcp_ephemeral")
    limit = "system_udp_ephemeral" if udp else "system_tcp_ephemeral"
    ceiling = next(each["ceiling"] for each in resources.in_force(record["layer"], changed) if each["limit"] == limit)
    return _number(used) is None or used >= ceiling * resources.NEAR


def _share(record):
    """TagPup's share of the system's sockets of the event's protocol at the minute it was recorded."""
    system = record.get("system") or {}
    if record.get("event") == 4266:
        ours, total, what = record.get("udp"), system.get("udp"), "UDP endpoints"
    else:
        held = resources.tcp_held(record)
        ours = None if held is None else held + (record.get("time_wait") or 0)
        total, what = sum((system.get("tcp") or {}).values()) or None, "TCP sockets"
    if ours is None or not total:
        return "TagPup's share of the sockets at that minute was not recorded."
    return "TagPup held %d of the %d %s at that minute (%d%%)." % (ours, total, what, round(100 * ours / total))


def _said(moment):
    return dates.recorded(moment.timestamp())


#: What a warning holds for this module alone, never answered: its newest record's time, when it began, its newest record.
_OWN = ("through", "began", "newest")


def _public(warning):
    return {name: value for name, value in warning.items() if name not in _OWN}
