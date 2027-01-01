"""Where this machine keeps each root, and moving one: the Faces page's Roots
(docs/ARCHITECTURE.md, "Roots and machines"; tagpup.services.roots_sample for the sample).

A root's rows say `@pictures/2024/a.jpg`; the machine's map (machine_roots.json) says where
`pictures` is. Moving the library to the share, or back, is therefore one edit of the map and
no row, and this is the one place the app makes it:

- `overview` -- each root: its name, the share's address, where this machine keeps it (the first
  place is where files are READ and WRITTEN; the others are where it was, kept so every path is
  still recognised), whether this machine places it at all, and how many rows it holds;
- `change_location` -- a dry run first (a sample of the new place), then the edit.

**Never a row.** The edit is the map's alone (`Machine.set_location`), atomic
and one editor at a time (tagpup.config). The caches that hold this machine's paths are rebuilt by
the store's generations the next time they are asked (the map's change moves the salt), and a
connection that sits idle finds the new map within a second.

**What it refuses, as a sentence, writing nothing**: a root the library does not have; a place that
is not an absolute folder here; a folder that is not there (or whose drive or share is not); one
that would put the root inside, or over, another root of the library, where it was not; a result
that is poor -- more than 5% of the rows looked at are missing, or the place cannot be reached --
unless the request says `override`; and any index, Suggest, sync or batch of photo files of the library running or
queued (`busy`, which the caller says, and the library's own running jobs and batches, any process's, which are read
here: not_now, the one refusal of every change of the library's roots):
a run that holds the map as it was is pinned to it (tagpup.store.roots.pinned), but a person
moving files under it is told, not left to find out. Two requests at once: the claim of the
change in `job_runs` lets one in and tells the other; a second Confirm after the first, or a tab
that came second and found the map moved, is told so and nothing is repeated.

**Logged**: each change is a run in `job_runs` (tagpup.services.job_runs.run) -- "moved root pictures from X to Y" --
which the Activity page shows with the others. A request refused before the claim is not: nothing happened. One the map
refuses at the write (moved since the caller looked) ends failed `refused`, and one that raises failed with the kind the
mapper gives it (job_runs.failure).
"""
import logging
import time

from tagpup.core import paths, runs
from tagpup.core.result import CONFLICT, REFUSED, NotFound, Result
from tagpup.files import shares
from tagpup.store import file_journal, job_runs, root_rows
from tagpup.store import roots as store_roots
from tagpup.services import batches
from tagpup.services import job_runs as runs_service
from tagpup.services import roots_sample

logger = logging.getLogger(__name__)

#: The name of the runs recorded in the library's job_runs.
MOVE_JOB = "change location of root %s"

#: What a library older than the schema says when asked to claim a run (tagpup.store.job_runs: "behind").
BEHIND = ("This library is older than this version of TagPup: open it with TagPup or the CLI once so that it "
          "updates, then try again.")

#: What the server cannot see of what runs, said wherever a change of a root is refused or offered: its own runs,
#: and the jobs the library records, are seen; a run of another program is not.
SEES_ONLY_ITS_OWN = ("Only this server's runs and the jobs the library records are seen: before changing a root, "
                     "stop any index, Suggest or sync you started from the command line.")

def _library_roots(library):
    try:
        return {entry["name"]: entry for entry in store_roots.listing(library.path)}
    except Exception as problem:
        raise NotFound("The library cannot be read: %s" % problem) from None


def _writes_to(places):
    if not places:
        return None
    return "Tags and renames are written to files at %s." % places[0]


def sharing(library, name, others):
    """The libraries among `others` that also hold a root called `name`: the machine's map is one for
    all of them, so moving the root moves it for each. Libraries that cannot be read are left out."""
    found = []
    for other in others:
        if paths.key(other.path) == paths.key(library.path):
            continue
        try:
            if any(entry["name"] == name for entry in store_roots.listing(other.path)):
                found.append(other)
        except Exception as problem:
            logger.info("Could not read the roots of %s: %s", other.name, problem)
    return found


def overview(library, machine, others=()):
    """Each root of the library with where this machine keeps it: {"roots": [{"name", "address",
    "added", "places", "active", "previous", "writes_to", "writes_to_place", "mapped", "rows",
    "shared_with"}], "map", "problem"}. `writes_to_place` is the folder files are written to (the page
    compares it with `active` as paths; the server owns which it is). `shared_with` is the names of the libraries among
    `others` that hold a root of that name (the map is one for them all). `problem` is the sentence
    when the map cannot be read; the roots are then listed without places. Reads only."""
    found = _library_roots(library)
    answer = {"library": library.name, "map": machine.path(), "roots": [], "problem": None}
    try:
        placed = machine.roots()
    except ValueError as problem:
        placed = {}
        answer["problem"] = str(problem)
    for name, entry in sorted(found.items()):
        places = list(placed.get(name, ()))
        try:
            rows = root_rows.count(library.path, name) if places else None
        except ValueError:
            rows = None
        answer["roots"].append({
            "name": name, "address": entry["address"], "added": entry["added"], "places": places,
            "active": places[0] if places else None, "previous": places[1] if len(places) > 1 else None,
            "writes_to": _writes_to(places), "writes_to_place": places[0] if places else None, "mapped": bool(places), "rows": rows,
            "shared_with": [other.name for other in sharing(library, name, others)]})
    return answer


def _places(machine, name):
    return list(machine.roots().get(name, ()))


def under_way(library, name=None, others=(), busy=None):
    """The sentences for what runs in the library, or is queued: `busy()` what the caller knows of (its process's
    queue), then the library's own job runs and batches of photo files, any process's (_running_here); with root `name`,
    the runs of each library among `others` that holds it too (the map is one for them all). [] when nothing: what the
    dialog says before a change (tagpup.web.roots_routes) and not_now refuses by."""
    said = list(busy() if busy is not None else []) + _running_here(library)
    for other in (sharing(library, name, others) if name else []):
        said += ["in %s, which uses this root too, %s" % (other.name, each) for each in _running_here(other)]
    return said


def not_now(library, name=None, others=(), busy=None):
    """The one refusal of a change of the library's roots while anything of it runs (under_way) -- a move of one
    (change_location), a set or a removal (tagpup.services.roots.set_root, remove_root) and the undo of either
    (tagpup.services.journal.rehearse) -- or None: a run holds its paths as the roots were, and would stop at its next
    write (tagpup.store.roots.RootsChanged) rather than be told before."""
    said = under_way(library, name, others, busy)
    return ("Not changed: %s. Wait for it to finish or cancel it, then try again. %s" % (
        "; ".join(said), SEES_ONLY_ITS_OWN)) if said else None


def _running_here(library):
    """The sentences for what is running in the library according to its own records -- any process's -- and not ended:
    its job runs (a sync, a scheduled job, an index, of which two processes can each have one beside a newer one that
    ended), each job once, and its batches of photo files (tagpup.services.batches.listing: this process's, running,
    waiting or stopping, and another's running change), each by its photos, operation and state. A run whose process has
    ended is not counted (it is abandoned when the next one claims; its change is settled at the next open), nor the run
    this thread is in (job_runs.this_threads): the run that asks, an undo of a person's changes undoing a root's change
    among them (tagpup.services.journal.undo_by), is not in its own way. Never raises for a library whose journal cannot
    be read (listing logs it)."""
    said = []
    asking = runs_service.this_threads(library)
    for run in job_runs.under_way(library.path):
        if run.job.startswith(MOVE_JOB % "") or run.id == asking:
            continue
        if run.owner and not file_journal.owner_alive(run.owner):
            continue
        sentence = "the %s job is running" % run.job
        if sentence not in said:
            said.append(sentence)
    said += ["a %s of %s photos (%s) is %s" % (batches.WORD, "{:,}".format(row["photos"]), row["operation"], row["state"])
             for row in batches.listing(library)]
    return said


def _relation(path, other):
    if paths.key(path) == paths.key(other):
        return "same"
    if paths.is_under(path, other):
        return "inside"
    if paths.is_under(other, path):
        return "over"
    return None


def _overlap(library_names, name, current, candidate, machine):
    """A sentence when `candidate` would put root `name` inside, or over, another root of the
    library where the current place is not -- the same files would then be reachable under two
    roots, and a path would be held by the one and looked up by the other -- else None."""
    for other, places in machine.roots().items():
        if other == name or other not in library_names:
            continue
        for place in places:
            now_ = _relation(current, place) if current else None
            then = _relation(candidate, place)
            if then is not None and then != now_:
                return ("%s is %s %s, a place of the root %s: the same photos would be reachable under two roots, "
                        "and the library would look for each in the wrong one." % (
                            candidate, {"same": "the same place as", "inside": "inside", "over": "over"}[then],
                            place, other))
    return None


def change_location(library, name, location, machine, apply=False, override=False, expected=None, busy=None,
                    now=time.time, seconds=None, others=()):
    """Move root `name` to `location` on this machine. A dry run unless `apply`: details["verify"] says what a sample of
    the place holds, details["would_refuse"] why it would be refused. `override` accepts a poor
    result. `expected` is the place the caller saw the root at: the map having moved since
    refuses (another tab, a hand edit). `busy()` returns the sentences for what the caller knows is
    running or queued for the library (and for those among `others` that hold the root too, whose runs
    the map's move would reach just the same: the map is the machine's, one for all of them). A Result: `changed` 1 when the map was written, 0 when
    the root was at that place already (details["unchanged"]); `refused` with the sentence when it
    was not, nothing written."""
    result = Result(details={"dry_run": not apply, "root": name})
    try:
        name = paths.root_name(name)
        found = _library_roots(library)
        result.details["shared_with"] = [other.name for other in sharing(library, name, others)]
        if name not in found:
            raise NotFound("This library has no root called %s." % name)
        if machine.set_location is None:
            result.refuse("This program does not move roots.")
            return result
        places = _places(machine, name)
    except NotFound:
        raise
    except ValueError as problem:
        result.refuse(str(problem))
        return result
    result.details.update(root=name, places=places, current=places[0] if places else None)
    if not isinstance(location, str) or not paths.is_native_absolute(location):
        result.refuse("%r is not an absolute folder on this machine: a drive and folder (D:\\Photos) or a share "
                      "(\\\\server\\share\\Photos)." % (location,))
        return result
    location = paths.stored(location)
    result.details["location"] = location
    # In the TagPup bin, or on a network filesystem: refused before the place is looked at (roots_sample.reach).
    no_place = shares.refusal_with_no_look(location)
    if no_place is not None:
        result.refuse("Not changed. " + no_place.refused)
        return result
    if places and paths.key(places[0]) == paths.key(location):
        result.details["unchanged"] = True
        result.details["message"] = "%s is at %s already; nothing to change." % (name, location)
        return result

    reached = roots_sample.reach(location, seconds)
    if reached["state"] in ("no_drive", "no_folder", "unreadable"):
        result.details["reach"] = reached
        result.refuse("Not changed. " + reached["message"])
        return result
    try:
        checked = roots_sample.verify(library, name, location, machine, seconds=seconds)
    except (NotFound, ValueError) as problem:
        result.refuse(str(problem))
        return result
    result.details["verify"] = checked
    try:
        clash = _overlap(found, name, places[0] if places else None, location, machine)
    except ValueError as problem:
        result.refuse(str(problem))
        return result
    if clash:
        result.refuse("Not changed. " + clash)
        return result
    if checked["poor"] and not override:
        why = " ".join(checked["poor_why"])
        result.details["would_refuse"] = why
        result.refuse("Not changed: %s Say override to change it anyway." % why)
        return result
    result.details["writes_to"] = _writes_to([location])
    if not apply:
        return result

    # The map is one for every library that holds the root: a run in one of them is held up too.
    running_now = not_now(library, name, others, busy)
    if running_now:
        result.refuse(running_now, kind=CONFLICT)
        return result
    with runs_service.run(library, MOVE_JOB % name, library.name, now, raises=True) as run:
        if not run:
            result.refuse("Not changed: " + (BEHIND if run.why == "behind" else
                                             "another change of %s is under way; try again in a moment." % name),
                          kind=CONFLICT)
            return result
        # The run's tag on its lines: "Logs for this run" of a move shows them (#2301).
        with runs.running(runs.job_tag(library.name, run.run_id)):
            try:
                written = machine.set_location(name, location, expected=expected, must_exist=False)
            except ValueError as problem:
                run.ends(failed=runs_service.Failure(runs_service.REFUSED, str(problem)),
                         counts={"what": "change of location of root %s refused" % name})
                result.refuse(str(problem), kind=CONFLICT if "changed since you looked" in str(problem) else REFUSED)
                return result
            result.attempted = 1
            result.details["places"] = written["places"]
            if not written["changed"]:
                run.ends(counts={"what": "change of location of root %s: it was at %s already" % (name, location)})
                result.details["unchanged"] = True
                result.details["message"] = "%s is at %s already; nothing to change." % (name, location)
                return result
            before = written["previous"][0] if written["previous"] else None
            what = "moved root %s to %s%s" % (name, written["places"][0], " (was %s)" % before if before else "")
            run.ends(counts={"what": what, "rows": checked["rows"], "checked": checked["checked"],
                             "missing": checked["missing"], "override": int(bool(override and checked["poor"]))})
            logger.info("%s in %s", what, library.name)
    result.changed = 1
    result.details["message"] = what
    return result
