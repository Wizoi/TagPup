"""What the Activity page shows of each library, read and never written (docs/ARCHITECTURE.md,
phase 8.5): its syncs, its snapshots, the runs under way, and one timeline of what was done in it -- the
journal's changes, the recurring jobs' runs, the index's runs and the syncs -- newest first.

An index's run is its row of `job_runs` (job_runs.INDEX, written by the server's index queue, tagpup.jobs.indexing):
its tag, which its indexer's own log is named by, is `changed["run"]`; it is part of the run of its row's `parent` and
of each sync its `changed["syncs"]` names (a sync's own row is written only as it ends). Nothing here reads the queue.

Counts, times and run tags (tagpup.core.runs), from the library's own records: `changes`
(tagpup.store.journal) and `job_runs`, the syncs among them (tagpup.store.job_runs.record_sync). A job run's note -- why it failed --
is given as its `error`: the page that asks answers this PC alone (tagpup.web.
activity_routes), and says what went wrong, which a count cannot. A library behind this
version's schema reads as holding none of what it lacks; nothing is migrated by a look.

What runs now (runs_now) is one list of runs: the library's `running` rows of `job_runs`, whichever process owns them,
are the truth; what this process holds in memory (Here: its index queue, its folder watcher's sync) only adds what no
row says yet -- the folders waiting, the folder a walk is at, the own index's message and its run before its row is
read -- and whether a run is stuck is said here, once (STUCK_AFTER).

Needs you is each job whose last run that ended failed asking the owner to act (tagpup.services.job_runs.needs_you),
said with what its kind means (job_runs.FAILURES) and the next step for its job (job_runs.next_step), grouped by kind
across the libraries; and, last, the resource warnings of this PC (tagpup.services.resource_health.warnings), a layer
in place of a library.

Needs attention (attention) is that and what no run says, for the Admin overview and the count on its entry
(docs/plans/admin-redesign.md, AR5): one item per cause, under a key that stays the same while the cause does, and what
could not be read named beside them, so that the count is never taken for the whole when it is not.

Changes (changes) is every library's History as one list, for the Admin's Activity (AR10): each library's lines are its
own (tagpup.services.journal.lines); what is owned here is their merge, newest first, and which library did not answer.
"""
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from tagpup.core import runs
from tagpup.files import shares
from tagpup.services import indexing
from tagpup.services import job_runs as runs_service
from tagpup.services import journal as history
from tagpup.services import resource_health, settings, sync
from tagpup.store import db, job_runs, journal, photos, snapshots

logger = logging.getLogger(__name__)

#: The most entries a timeline gathers from each record.
MOST = 500

#: Each phase a run says it is in (job_runs.PHASES) in the words the page shows: a sync's (sync.PHASE_SAID, the words
#: its walk logs in) and an index's (indexing.PHASE_SAID). The page holds no copy.
PHASE_SAID = dict(sync.PHASE_SAID, **indexing.PHASE_SAID)

#: The seconds without a word of progress after which a run under way is stuck (docs/PLAN_ACTIVITY.md, "Design"); one
#: that has said nothing yet is not. The one statement of the rule: each run of runs_now carries its `state`.
STUCK_AFTER = 300
#: A run's `state` in runs_now, and its `source`: a row alone, or with what this process's queue or watcher holds of it
#: (also a run no row says yet: a folder waiting for the queue, a run before its row is read, a sync of one folder).
RUNNING, STUCK, QUEUED = job_runs.RUNNING, "stuck", "queued"
ROW, QUEUE, WATCHER = "row", "queue", "watcher"


def _look(library):
    return db.connect(db.readonly_uri(library.path), uri=True)


def roots_there(roots):
    """[{"path", "there", "answering"}] of each root folder, asked as a sync asks it (shares.folder_state, bounded on
    a share): a root on a share that does not answer is not answering, never "not there" (#1356), and says since when
    its share has not ("away_since", shares.away_since); one on a local drive that is not connected is not there (#1387)."""
    listed = []
    for root in roots:
        state = shares.folder_state(root)
        listed.append({"path": root, "there": state == "there", "answering": state != "unanswered"})
        if state == "unanswered":
            listed[-1]["away_since"] = shares.away_since(shares.share_of(root))
    return listed


def _sync_run(entry, run):
    """The timeline's one entry of a sync a job ran (the `sync` job: the daily sync, a watcher's whole sync): its record's
    `entry` -- kind "sync", what it was and what it counted -- taking the job run's id, tag, times, parent and progress, so
    the index runs it queued (whose `parent` is the job run) and its logs (the job's tag, which its sync's lines carry,
    tagpup.core.runs) are found under it; and, when the run did not end done, its outcome and why (its note)."""
    entry.update(id=run.id, run=_tag(run), time=run.started, finished=run.finished,
                 seconds=seconds_between(run.started, run.finished), parent=run.parent, progress=_progress(run))
    if run.outcome != job_runs.DONE:
        entry.update(outcome=run.outcome, error=run.note)


def _written_inside(entry, run):
    """Whether the sync record whose timeline `entry` is was written inside the job `run`: the entry's "time" (the
    record's `started`, store.job_runs._sync) at or after the run's `started` and, once it ended, at or before its
    `finished`. A `sync` run written before migration 32 names the id of a row of the old sync_runs table, which the
    migration folded into job_runs without rewriting the link: a later record (a watcher's folder sync) can take that
    id, and it is not the run's."""
    return run.started <= entry["time"] and (run.finished is None or entry["time"] <= run.finished)


def _what(run):
    """What a run of a job is called in the timeline: what it says it did (a text in its counts,
    "what"), else the job's name."""
    said = run.changed.get("what")
    return said if isinstance(said, str) and said else run.job


def _tag(run):
    """The tag the lines of `run` carry (tagpup.core.runs): an index's its own, held in its row; any other job's its row's."""
    if run.job == job_runs.INDEX:
        return run.changed.get("run")
    return runs.job_tag(run.library, run.id)


def _progress(run):
    """How far `run` said it got -- {"phase", "said": the phase in words (PHASE_SAID; None for one a newer version
    wrote), "counts", "progressed": when it said so} -- or None before it said."""
    if not run.progress:
        return None
    return dict(run.progress, said=PHASE_SAID.get(run.progress.get("phase")), progressed=run.heartbeat)


def index_runs_under(library, indexes=None):
    """{a run's tag: [the tags of the index runs part of it]}, newest first, from the library's index runs (job_runs.INDEX,
    the newest KEEP_RUNS; `indexes`, when the caller has read them): each under the job run its row names as `parent`
    and under each sync it names (`syncs`). What finds a run's lines in its indexes' own logs
    (tagpup.web.activity_routes)."""
    found = {}
    if indexes is None:
        indexes = job_runs.runs(library.path, job_runs.INDEX, job_runs.KEEP_RUNS)
    for run in indexes:
        under = [runs.job_tag(run.library, run.parent)] if run.parent is not None else []
        for tag in under + list(run.changed.get("syncs") or ()):
            found.setdefault(tag, []).append(_tag(run))
    return found


def under_way(library):
    """The runs of the library still `running`, oldest first, whichever process owns them -- an index the CLI runs among
    them: each {"job", "run_id", "started", "run", "parent", "progress"} (`run` its tag, `parent` the id of the run it is
    part of, `progress` _progress)."""
    return [{"job": run.job, "run_id": run.id, "started": run.started, "run": _tag(run), "parent": run.parent,
             "progress": _progress(run)} for run in job_runs.under_way(library.path)]


@dataclass
class Here:
    """What this process holds of the runs under way that their rows do not say: each library's index queue as
    IndexQueue.now gives it ({"running", "queued"}), by the library's name in lower case; the folder watcher's sync under
    way (Watcher.status's `syncing`: {"library", "folder", "started", "walking_at"}) or None, a sync of a whole library
    being a run of the job `sync_job`; and `logs_of(tag, children)`, the logs a run's lines are in (named by tagpup.logs,
    which this layer does not reach)."""
    queues: dict = field(default_factory=dict)
    syncing: Optional[dict] = None
    sync_job: str = runs_service.SYNC
    logs_of: Callable = lambda tag, children=None: []


def state_of(progressed, now):
    """STUCK when a run last said how far it got (`progressed`, as a run records a time) more than STUCK_AFTER seconds
    before `now`, else RUNNING: one that has said nothing yet is not stuck."""
    return STUCK if progressed and now - job_runs.seconds(progressed) > STUCK_AFTER else RUNNING


def runs_now(libraries, here, now=None):
    """What runs now in `libraries`: {"runs": [...]}.
    Each run {"run" (its tag), "run_id" (its row's id, None while no row says it), "job", "library", "parent" (the id of
    the run it is part of), "state" (RUNNING, STUCK or QUEUED), "started", "progress" (_progress, its row's), "logs",
    "source" (ROW, QUEUE or WATCHER)}, and for one this process holds, "here": what it holds, in the words the page has
    always read it in -- the own index's queue entry with its row's id, parent and phase in words (`said`); a folder
    waiting, {"name", "folders"}; the watcher's sync with how far its walk got (`progress`: its row's counts and the
    folder it is at, null for a sync of one folder or a library whose runs cannot be read). The own index's row is that
    run, never a second one; with no row read yet its parent is the one its queue's tags name (runs.parent_of, the rule
    its claim records by). One library that cannot be read leaves the others said, and is logged; why is said to the page
    by /api/activity/jobs' `error`, not here."""
    now = time.time() if now is None else now
    found = []
    for library in libraries:
        try:
            rows = under_way(library)
        except Exception as e:
            logger.warning("Could not read the running jobs of %s: %s", library.name, e)
            rows = None
        found += _library_runs(library, rows, here, now)
    return {"runs": found}


def _library_runs(library, rows, here, now):
    """runs_now's runs of one library, from its `running` rows (None when they could not be read) and `here`."""
    name = library.name
    queue = here.queues.get(name.lower()) or {"running": None, "queued": []}
    own, mine, listed, children = queue["running"], None, [], None
    for row in rows or ():
        run = dict(row, library=name, source=ROW, state=state_of((row["progress"] or {}).get("progressed"), now))
        if own is not None and run["run"] == own["run"]:
            mine = run
            continue
        if run["job"] != job_runs.INDEX and children is None:
            try:
                children = index_runs_under(library)
            except Exception as e:
                logger.warning("Could not read the index runs of %s: %s", name, e)
                children = {}
        run["logs"] = here.logs_of(run["run"], children)
        listed.append(run)
    if own is not None:
        said = ((mine or {}).get("progress") or {}).get("said")
        run = {"run": own["run"], "run_id": mine["run_id"] if mine else None, "job": job_runs.INDEX, "library": name,
               "parent": mine["parent"] if mine else runs.parent_of(name, own.get("parents") or ()),
               "state": state_of(own.get("progressed"), now), "started": own["started"],
               "progress": mine["progress"] if mine else None, "logs": here.logs_of(own["run"]), "source": QUEUE}
        run["here"] = dict(own, logs=run["logs"], run_id=run["run_id"], parent=run["parent"], said=said,
                           state=run["state"])
        listed.append(run)
    for waiting in queue["queued"]:
        listed.append({"run": None, "run_id": None, "job": job_runs.INDEX, "library": name, "parent": None,
                       "state": QUEUED, "started": None, "progress": None, "logs": [], "source": QUEUE,
                       "here": waiting})
    syncing = here.syncing
    if syncing is not None and syncing["library"].lower() == name.lower():
        _watched(syncing, listed, rows, here.sync_job, now, name)
    return listed


def _watched(syncing, listed, rows, sync_job, now, name):
    """The watcher's sync under way made one of `listed`, as runs_now gives it: a sync of the whole library is the
    library's running row of `sync_job` there (the same walk, one run), its phase and counts that row's and the folder its walk is
    at this process's, which shows before the row has said anything (its counts trail the folder by up to 10 s). Only the
    watcher's claim and the daily sync job hold that row, so while the watcher's claim waits for the job's run, the run
    shown is the job's. A sync of one folder records no run while it runs: it says no progress, its folder names it.
    A run with a row is stuck or running by the row's heartbeat (its `state`), whatever phase it says; only a run with
    no row is by what the watcher holds."""
    syncing = dict(syncing)
    at = syncing.pop("walking_at")
    row = next((run for run in listed if run["job"] == sync_job and run["source"] == ROW), None)
    if syncing["folder"] is not None or rows is None:
        syncing["progress"] = None
    else:
        walked = sync.walked(row["progress"]) if row is not None else None
        syncing["progress"] = dict(walked or {}, folder=at) if walked is not None or at is not None else None
    if row is not None and syncing["folder"] is None:
        run = row
        syncing["state"] = row["state"]
    else:
        run = {"run": None, "run_id": None, "job": sync_job, "library": name, "parent": None, "started":
               syncing["started"], "progress": None, "logs": []}
        listed.insert(0, run)
        syncing["state"] = state_of((syncing["progress"] or {}).get("progressed"), now)
    run.update(source=WATCHER, here=syncing, state=syncing["state"])


def _index_outcome(run):
    """What an index's run says it came to: one that ended `done` completed, or was cancelled (counted so); any other
    outcome (failed, abandoned, running) is its own."""
    if run.outcome == job_runs.DONE:
        return "cancelled" if run.changed.get("cancelled") else "completed"
    return run.outcome


def seconds_between(started, finished):
    """How long from `started` to `finished` (as the records spell a time), or None."""
    if not started or not finished:
        return None
    try:
        return max(0, int(job_runs.seconds(finished) - job_runs.seconds(started)))
    except (TypeError, ValueError):
        return None


def _sync_entry(library, record):
    if record is None:
        return None
    return {"id": record["id"], "started": record["started"], "finished": record["finished"],
            "seconds": seconds_between(record["started"], record["finished"]), "whole": record["whole"],
            "in_step": record["in_step"], "found": runs_service.shown_counts(record["found"]),
            "changed": runs_service.shown_counts(record["changed"]),
            "change": record["change_id"], "run": runs.sync_tag(library.name, record["started"])}


def sync_state(library):
    """{"last_in_step", "last_whole", "last_folder", "review_folders"}: when the library was
    last in step with its folders, its newest sync of the whole library and of one folder,
    and how many folders under its roots wait to be reviewed now (sync.waiting_for_review;
    None before any sync)."""
    conn = _look(library)
    try:
        last = job_runs.last_sync(conn)
        whole = job_runs.newest_sync(conn, whole=True)
        folder = job_runs.newest_sync(conn, whole=False)
        review = sync.waiting_for_review(library, conn)
    finally:
        conn.close()
    return {"last_in_step": last["last_in_step"], "last_whole": _sync_entry(library, whole),
            "last_folder": _sync_entry(library, folder), "review_folders": review}


def snapshot_list(library, now=None):
    """{"snapshots": [{"name", "kind", "taken", "age_seconds", "bytes"}], "bytes"}: the
    library's snapshots, newest first within each kind, and the disk they take together.
    Nothing is opened: the journal's changes since each (tagpup.services.snapshots.listing)
    are the restore's to count."""
    now = time.time() if now is None else now
    found = snapshots.listed(library.path)
    return {"snapshots": [{"name": each.name, "kind": each.kind,
                           "taken": job_runs.stamp(each.taken),
                           "age_seconds": max(0, int(now - each.taken)), "bytes": each.size} for each in found],
            "bytes": sum(each.size for each in found)}


def timeline(library, limit=50):
    """What was done in `library`: timeline_and_children's entries."""
    return timeline_and_children(library, limit)[0]


def timeline_and_children(library, limit=50, changes=True):
    """(the entries, index_runs_under) of `library`, from one read of its index runs. The entries: what was done in
    `library`, newest first, at most `limit` entries: each
    {"kind": "change" | "job" | "index" | "sync", "library", "time", "finished", "seconds",
    "what", "outcome", "counts", "id", "run", "error"}, a job's and an index's also its "parent" and "progress"
    (under_way), an index's also its "syncs" (the tags of the syncs it is part of: a folder sync's index, whose own
    row has no parent while the sync runs). A sync's change of the journal is its sync's entry, not one of its own; so is
    the run of the job that ran it, when the run names its record (sync.RECORD) among the syncs read here and the record
    was written inside the run (_written_inside, _sync_run): a record gone, an id that is now another job's, or one a
    later sync took, is no sync of the run's, and the run stands as a job. An index's run says how many
    folders it indexed, never which (its row holds no path); its error is its note only when it failed or was abandoned.
    `changes=False` leaves the journal's changes out, so the `limit` entries are all runs and syncs."""
    limit = max(1, min(int(limit), MOST))
    entries = []
    conn = _look(library)
    try:
        syncs = job_runs.recent_syncs(conn, limit)
    finally:
        conn.close()
    sync_changes, by_record = set(), {}
    for record in syncs:
        entry = _sync_entry(library, record)
        if record["change_id"]:
            sync_changes.add(record["change_id"])
        entries.append({"kind": "sync", "library": library.name, "time": record["started"],
                        "finished": record["finished"], "seconds": entry["seconds"],
                        "what": "sync of the whole library" if record["whole"] else "sync of one folder",
                        "outcome": "in step" if record["in_step"] else "not in step",
                        "counts": dict(entry["changed"], **{"found_" + k: v for k, v in entry["found"].items()
                                                            if k in ("new", "missing", "moved", "changed")}),
                        "id": record["id"], "run": entry["run"], "error": None})
        by_record[record["id"]] = entries[-1]
    indexes = job_runs.runs(library.path, job_runs.INDEX, job_runs.KEEP_RUNS)
    for run in job_runs.runs(library.path, None, limit, exclude=job_runs.SYNC_JOBS + (job_runs.INDEX,)) + indexes:
        named = by_record.get(run.changed.get(sync.RECORD)) if run.job != job_runs.INDEX else None
        paired = by_record.pop(named["id"]) if named is not None and _written_inside(named, run) else None
        if paired is not None:
            _sync_run(paired, run)
            continue
        entries.append({"kind": "job", "library": library.name, "time": run.started, "finished": run.finished,
                        "seconds": seconds_between(run.started, run.finished), "what": _what(run),
                        "outcome": run.outcome, "counts": runs_service.shown_counts(run.changed), "id": run.id,
                        "run": _tag(run), "error": run.note, "parent": run.parent, "progress": _progress(run)})
        if run.job == job_runs.INDEX:
            entries[-1].update(kind="index", what="index of %d folder(s)" % run.changed.get("folders", 0),
                               outcome=_index_outcome(run), syncs=list(run.changed.get("syncs") or ()),
                               error=run.note if run.outcome in (job_runs.FAILED, job_runs.ABANDONED) else None)
    for change in journal.history(library.path, limit=limit) if changes else ():
        if change["id"] in sync_changes:
            continue
        rows = sum(count for actions in (change.get("rows") or {}).values() for count in actions.values())
        files = sum((change.get("files") or {}).values())
        counts = runs_service.shown_counts(change.get("summary"))
        counts.update(rows=rows, files=files)
        entries.append({"kind": "change", "library": library.name, "time": change["created"],
                        "finished": change["applied"] or change["undone"], "seconds": None,
                        "what": change["operation"], "outcome": change["status"], "counts": counts,
                        "id": change["id"], "run": None, "error": None})
    entries.sort(key=lambda entry: entry["time"] or "", reverse=True)
    return entries[:limit], index_runs_under(library, indexes)


def last_finished(entries):
    """What finished last among a library's timeline `entries` (timeline_and_children's): {"what", "kind", "outcome",
    "finished"} of the one that finished newest, or None when none has finished. Asked of each library's own entries,
    never of the timeline of every library together, whose newest cut can hold none of a quiet library's."""
    done = [entry for entry in entries if entry["finished"]]
    if not done:
        return None
    newest = max(done, key=lambda entry: entry["finished"])
    return {name: newest[name] for name in ("what", "kind", "outcome", "finished")}


def _failed_in(library, run_now):
    """[(kind, item)] of needs_you in one library, by its jobs' names; raises when the library cannot be read."""
    found = []
    for (job, name), (_last, ended) in sorted(job_runs.latest(library.path).items(),
                                              key=lambda each: (each[0][0], each[0][1] or "")):
        if ended is None or ended.outcome != job_runs.FAILED:
            continue
        failed = runs_service.needs_you(runs_service.runs_of(library, job, name))
        if failed:
            kind, here = runs_service.kind_of(failed[0]), job in run_now
            found.append((kind, {
                "library": library.name, "job": job, "sentence": failed[0].note, "count": len(failed),
                "since": failed[-1].started, "last": failed[0].finished, "run": _tag(failed[0]),
                "run_now": here, "next_step": runs_service.next_step(kind, job, here)}))
    return found


#: Needs you's group of the resource warnings, after the jobs' kinds.
RESOURCES = "resources"


def needs_you(libraries, run_now=(), resources=None):
    """What the owner must act on in `libraries`, grouped by kind in the order of job_runs.FAILURES: [{"kind", "means",
    "items": [{"library", "job", "sentence", "count", "since", "last", "run", "run_now", "next_step"}]}], each item a job
    of a library whose failed runs since its last done one ask him to act (runs_service.needs_you, of the rows
    runs_service.runs_of reads): the newest's sentence (its note, which can name a folder: for the page that answers this
    PC alone) and tag, how many failed, when the first started and the newest finished, whether the page's Run now
    starts it (`run_now`, the jobs this process's recurring runner has) and the next step, naming how the job is run
    again (runs_service.next_step). A library that cannot be read is logged and left out; the others are said. A kind
    this version does not know reads as an error (runs_service.kind_of), so no row of a library leaves out the rest.
    `resources`, resource_health.warnings()' answer, adds the group RESOURCES, its items the warnings (a `layer` in
    place of a library), when there is one, or with `failed` when the records could not be read."""
    found = {}
    for library in libraries:
        try:
            for kind, item in _failed_in(library, run_now):
                found.setdefault(kind, []).append(item)
        except Exception as e:
            logger.warning("Could not read what needs you in %s: %s", library.name, e)
    groups = [{"kind": kind, "means": means, "items": found[kind]}
              for kind, (means, _next_step, _asks) in runs_service.FAILURES.items() if kind in found]
    if resources and (resources["warnings"] or resources["failed"]):
        groups.append({"kind": RESOURCES, "means": resource_health.MEANS, "items": resources["warnings"],
                       "failed": resources["failed"]})
    return groups


# ---- Needs attention ---------------------------------------------------------------------------

#: How bad an item of attention is, the worst first: something does not work, something waits, something to know.
URGENT, WARNING, INFO = SEVERITIES = ("urgent", "warning", "info")

#: How long one library that another process holds is waited for, in seconds: one short wait, not a busy timeout a read.
LOOK_WAIT = 1.0

#: Where an item sends the admin: a tab of Status, or the view of the people.
AT_NOW, AT_JOBS, AT_LIBRARIES, AT_RESOURCES = ("/activity/#" + tab for tab in ("now", "jobs", "libraries", "resources"))
AT_PEOPLE = "/workbench/#admin/people"

#: The kinds of failure whose cause is the library's, whichever of its jobs met it.
ONE_CAUSE = (runs_service.SHARE, runs_service.LOCKED)


@dataclass(frozen=True)
class Asked:
    """What attention is told, this layer not reading it: the jobs this process's runner starts, the resource warnings
    (resource_health.warnings), how many ask to join (accounts.asking: None, not read), the version running (None from a
    checkout), the one installed (None, not read), and the address of a library's folders to review, by its name."""
    run_now: tuple
    resources: dict
    asking: Optional[int]
    running: Optional[str]
    installed: Optional[str]
    review_url: Callable


def attention(looked, unread, asked):
    """What waits for the admin, in the libraries `looked` at and `asked` (Asked), `unread` those that did not answer
    (answering's two lists, asked once by the caller: each library held costs a wait): {"items": [{"key", "severity", "title", "why",
    "next", "actions": [{"label", "address"} | {"label", "post", "body", "confirm"}]}], "count", "stale": [{"source",
    "error"}]}, the worst first. `address` and `post` are paths on this server; `confirm`: asked in place first.

    One item per cause: a share that does not answer is one however many libraries and failed runs met it, and stays the
    same item, by its key, until each run that met it is made good. A source that could not be read is in `stale`: the
    count is then of the rest."""
    items, stale, failed = [], [], {}

    def read(source, work, *given):
        """`work(*given)`, or [] and `source` stale when it cannot be read."""
        try:
            return work(*given)
        except Exception as e:
            logger.warning("Could not read what needs attention in %s: %s", source, e)
            stale.append({"source": source, "error": str(e)})
            return []

    stale += [{"source": library["name"], "error": library["error"]} for library in unread]
    on_shares = _network_shares({library.name: read(library.name, _roots, library) for library in looked})
    for library in looked:
        mine = [share for share in on_shares.values() if library.name in share["libraries"]]
        for kind, item in read(library.name, _failed_in, library, asked.run_now):
            if kind == runs_service.SHARE and mine:
                next((share for share in mine if share["away_since"]), mine[0])["failed"].append(item)
            else:
                cause = (kind, library.name) + (() if kind in ONE_CAUSE else (item["job"],))
                failed.setdefault(cause, []).append(item)
        items += read(library.name, _to_review, library, asked.review_url)
    items += [_share_item(key, share) for key, share in on_shares.items() if share["away_since"] or share["failed"]]
    items += [_failed_item(cause, runs_failed) for cause, runs_failed in failed.items()]
    items += [_warning_item(warning) for warning in asked.resources["warnings"]]
    if asked.resources["failed"]:
        stale.append({"source": "resource warnings", "error": asked.resources["failed"]})
    if asked.asking is None:
        stale.append({"source": "people asking to join", "error": "The accounts file could not be read."})
    elif asked.asking:
        items.append(_asking_item(asked.asking))
    if asked.running and not asked.installed:
        stale.append({"source": "the version installed", "error": "Which version is installed could not be read."})
    elif asked.running and asked.installed != asked.running:
        items.append(_version_item(asked.running, asked.installed))
    items.sort(key=lambda item: SEVERITIES.index(item["severity"]))
    return {"items": items, "count": len(items), "stale": stale}


def answering(libraries):
    """(those of `libraries` that answer a read within LOOK_WAIT, [{"name", "error"}] of the others): one another process
    holds costs a page one short wait, where each read of it would wait the busy timeout. The read is photos.count_all,
    an index's length: schema.version answers 0 for a library that is held."""
    answers, unread = [], []
    for library in libraries:
        try:
            db.read_with_connection(library.path, lambda cursor: photos.count_all(cursor.connection), timeout=LOOK_WAIT)
            answers.append(library)
        except Exception as e:
            logger.warning("Could not read %s: %s", library.name, e)
            unread.append({"name": library.name, "error": str(e)})
    return answers, unread


def changes(libraries, by=None, kind=None, since=None, limit=20, accounts=None):
    """The newest `limit` changes of `libraries` together, as each one's History lists them (tagpup.services.journal.lines:
    made by the login `by`, of the kind `kind`, from the date `since` (journal.since_days); `accounts` the home's accounts
    file): {"changes": [the line, with its "library" and "latest"], "more": are there older ones, "by", "kinds", "people":
    lines' own, of every library that answered, "unread": [{"name", "error"}]}. A line is placed by its newest change,
    `latest`: a write in chunks is made over minutes, and its `created` is the first of them. No cursor: a change's id is
    one library's, so older lines are a larger `limit`. A library that does not answer, or whose History cannot be read,
    is named in `unread` and takes none of the others' lines."""
    answers, unread = answering(libraries)
    return changes_among(answers, unread, by, kind, since, limit, accounts)


def changes_among(answers, unread, by=None, kind=None, since=None, limit=20, accounts=None):
    """`changes` of `answers`, libraries already known to answer (answering): a page that has asked once does not wait
    again for a held one. A library whose History cannot be read is appended to `unread`, the list given."""
    lines, asked, kinds, people = [], None, {}, {}
    for library in answers:
        try:
            found = history.lines(library, limit + 1, accounts, by=by, kind=kind, since=since)
        except Exception as e:
            logger.warning("Could not read the changes of %s: %s", library.name, e)
            unread.append({"name": library.name, "error": str(e)})
            continue
        lines += [{"library": library.name, **line} for line in found["changes"]]
        asked = found["by"]
        kinds.update((each["kind"], each) for each in found["kinds"])
        people.update((each["login"], each) for each in found["people"])
    lines.sort(key=lambda line: line["latest"], reverse=True)
    return {"changes": lines[:limit], "more": len(lines) > limit, "by": asked,
            "kinds": [kinds[each] for each in sorted(kinds)],
            "people": sorted(people.values(), key=lambda person: person["name"].casefold()), "unread": unread}


def _roots(library):
    return settings.read(library).roots


def _network_shares(roots):
    """{share (shares.share_of): {"name", "libraries", "away_since", "failed": []}} of the network shares the `roots`
    ({library: its root folders}) are on: each looked at once, at the first root on it (roots_there: a bounded look that
    a share taken as away answers without a wait), `away_since` None for one that answers."""
    found = {}
    for library, folders in roots.items():
        for folder in folders:
            if shares.on_a_network_drive(folder):
                share = found.setdefault(shares.share_of(folder), {
                    "name": os.path.splitdrive(folder)[0], "at": folder, "libraries": [], "failed": []})
                if library not in share["libraries"]:
                    share["libraries"].append(library)
    for share in found.values():
        share["away_since"] = roots_there([share.pop("at")])[0].get("away_since")
    return found


def _and(names):
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _n(count, one, many):
    return "%d %s" % (count, one if count == 1 else many)


def _to(label, address):
    return {"label": label, "address": address}


def _again(runs_failed):
    """The Run now of each failed run this process's runner starts, asked in place first as the page's own is."""
    return [{"label": "Run %s of %s now" % (item["job"], item["library"]), "post": "/api/activity/jobs/run",
             "body": {"job": item["job"], "library": item["library"]}, "confirm": True}
            for item in runs_failed if item["run_now"]]


def _failed_said(runs_failed):
    """What the newest of the failed runs said, how many there were and since when."""
    newest = max(runs_failed, key=lambda item: item["last"])
    return "%s Failed %s since %s." % (newest["sentence"], _n(sum(item["count"] for item in runs_failed), "time", "times"),
                                       min(item["since"] for item in runs_failed))


def _share_item(key, share):
    """One item for a share that is away, or that a run met away and no run has made good since it came back. Nothing is
    run again while it is away: the folder watcher syncs its libraries when it answers."""
    item = {"key": "share:" + key, "severity": URGENT}
    if share["away_since"]:
        return dict(item, title="%s cannot be synced: the share %s is not answering" % (_and(share["libraries"]), share["name"]),
                    why="It has not answered since %s. Changes on disk are not seen until it does." % share["away_since"],
                    next="Check that the computer sharing the photos is awake and on the network.",
                    actions=[_to("Open Libraries", AT_LIBRARIES)])
    return dict(item, title="Not in step since the share %s was away: %s" % (
                    share["name"], _and(sorted({failed["library"] for failed in share["failed"]}))),
                why=_failed_said(share["failed"]), next=share["failed"][0]["next_step"],
                actions=_again(share["failed"]) + [_to("Open Libraries", AT_LIBRARIES)])


def _failed_item(cause, runs_failed):
    kind, library = cause[:2]
    return {"key": ":".join(("failed",) + cause), "severity": URGENT,
            "title": "%s: %s failed" % (library, _and([item["job"] for item in runs_failed])),
            "why": "%s %s" % (runs_service.FAILURES[kind][0], _failed_said(runs_failed)),
            "next": runs_failed[0]["next_step"], "actions": _again(runs_failed) + [_to("Open Jobs", AT_JOBS)]}


def _to_review(library, review_url):
    """[the item] of the library's folders to review, as many as wait now (sync_state), or []."""
    count = sync_state(library)["review_folders"]
    if not count:
        return []
    return [{"key": "review:" + library.name, "severity": WARNING,
             "title": "%s has %s waiting for review" % (library.name, _n(count, "folder", "folders")),
             "why": "Found on disk under its folders, and neither in the library nor ignored.",
             "next": "Add them to the library, or ignore them.",
             "actions": [_to("Review folders", review_url(library.name))]}]


def _warning_item(warning):
    return {"key": "resource:" + warning["key"], "severity": WARNING, "title": warning["sentence"],
            "why": "%s: seen %s, last at %s." % (warning["layer_said"], _n(warning["count"], "time", "times"), warning["last"]),
            "next": warning["next_step"],
            "actions": [_to("Open Resources", AT_RESOURCES),
                        {"label": "Dismiss", "post": "/api/activity/resources/dismiss", "body": {"key": warning["key"]},
                         "confirm": False}]}


def _asking_item(count):
    return {"key": "asking", "severity": WARNING, "title": "%s asking to join" % _n(count, "person is", "people are"),
            "why": "They signed in with an account no one has let in, and see nothing until someone does.",
            "next": "Let them in, choosing what they may see, or turn them away.",
            "actions": [_to("Open People & access", AT_PEOPLE)]}


def _version_item(running, installed):
    return {"key": "version:" + installed, "severity": INFO, "title": "Another TagPup is installed than the one running",
            "why": "Running %s; %s is installed." % (running, installed),
            "next": "The server moves to it when its work is done. If it does not, start TagPup again on this PC.",
            "actions": [_to("Open Status", AT_NOW)]}
