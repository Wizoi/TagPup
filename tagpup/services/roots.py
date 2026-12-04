"""A library's roots: listing them, checking them, and placing them in a sandbox
(docs/ARCHITECTURE.md, "Roots and machines").

A library holds a photo's path as a root's name and the path under it, so that the library
does not say where a machine keeps its photos; each machine says where it keeps each root
(machine_roots.json, tagpup.config). The conversion that put a library's paths under a root
(`roots adopt`) and the repair of a root's address (`roots repair-address`) are gone: all three
live libraries had been adopted (DECISIONS, 2026-10-11). A change of where a machine keeps a
root is the map's alone (tagpup.services.roots_location).

The machine's map is the entry point's to hand in (`Machine`): this layer does not import
tagpup.config.
"""
import contextlib
import functools
import inspect
import os
from dataclasses import dataclass
from typing import Callable

from tagpup.core import paths, validation
from tagpup.core.result import NotFound, Refused, Result
from tagpup.files import shares
from tagpup.services import roots_location
from tagpup.store import db, roots_check, roots_convert
from tagpup.store import roots as store_roots


@dataclass(frozen=True)
class Machine:
    """What an entry point hands in of this machine: `roots()` the map as {name: (locations)},
    `add(name, location)` writes the root into it (True if written, False if it already places
    the root there), `path()` where the file is. tagpup.config's machine_roots,
    add_machine_root and machine_roots_path. `set_location(name, location, expected=, must_exist=)`
    moves a root it already places (tagpup.config; TagTuner's Roots, tagpup.services.roots_location);
    none where the entry point does not move roots."""
    roots: Callable
    add: Callable
    path: Callable
    set_location: Callable = None


#: The library's roots were changed, by another process, while a run held them: what a pinned run
#: raises. Re-exported for the entry points, which stop cleanly on it.
RootsChanged = store_roots.RootsChanged

#: The exit code of a process that stopped for it (EX_TEMPFAIL: try again), which the process that
#: started it -- the server's index queue -- turns into a sentence.
EXIT_ROOTS_CHANGED = 75

#: What the owner is told when a run stops for it.
STOPPED = ("The library's roots were changed by another process while this ran, so it stopped: what it would "
           "write from here would be spelled by roots the library no longer has. Nothing was written wrongly; "
           "start it again.")


class Unplaced(Refused):
    """A run asked for the library's roots and this machine does not place one (or its map cannot
    be read): the message names machine_roots.json and the line to add."""


@contextlib.contextmanager
def pinned(library):
    """Hold the library's Roots, and this machine's map as it is now, for a whole run -- an index
    run, a sync pass, a change of photo files: every path of it is converted by one map however
    often the map is edited meanwhile (a Change location is refused while a run is under way, and a
    connection that opened later would otherwise convert by the new map half-way). A change of the
    library's own roots by another process stops the run: RootsChanged, which the entry point
    answers with STOPPED.

    A library that is not there, or has no roots, holds nothing. Unplaced (a Refused, the sentence
    naming machine_roots.json) when the library holds a root this machine does not place: the run
    could not name one photo's file."""
    if not os.path.exists(library.path):
        yield None
        return
    stack = contextlib.ExitStack()
    try:
        roots = stack.enter_context(store_roots.pinned(library.path))
    except ValueError as why:   # paths.RootsError, config.MachineMapError
        raise Unplaced(str(why)) from None
    with stack:
        if roots is not None and roots.unmapped:
            raise Unplaced(roots.what_to_add(roots.unmapped[0]))
        yield roots


def stopped(why):
    """The sentence for a run that did not run, or stopped: `why` a RootsChanged or an Unplaced."""
    return STOPPED if isinstance(why, RootsChanged) else str(why)


def _roots_of(library):
    """The Roots a path of the library is canonicalised by, None when it has none or this machine
    cannot say (the gate and `problem` tell the owner; a path is then left as given)."""
    try:
        roots = store_roots.roots_for(library)
    except Exception:
        return None
    return None if roots.identity else roots


def canonical(library, path):
    """`path` spelled by the first place of its root (paths.canonical): THE boundary an old
    place's spelling is resolved at, so every file operation of a service is at the place the
    owner was told writes go to, and the page's next answer names it."""
    return paths.canonical(path, _roots_of(library)) if path else path


def canonicaliser(library):
    """A function that spells a path by the first place of its root (paths.canonical), made once from
    the library's roots -- for an ingress that resolves many -- or None for a library that has none
    or whose roots this machine cannot place (the gate tells the owner)."""
    roots = _roots_of(library)
    if roots is None:
        return None

    def canonical_of(path):
        return paths.canonical(path, roots)

    canonical_of.roots = roots
    return canonical_of


def old_place_sentence(library, original, canonical_path):
    """Why a folder typed in an old place's spelling cannot be used: it does not exist at the first place.
    Names the root, the previous place `original` is under and the first place `canonical_path` is."""
    roots = _roots_of(library)
    found = roots.locate(original) if roots is not None else None
    if found is None:
        return "%s is not a folder." % original
    name = found[0]
    previous = next((place for place in roots.locations.get(name, ())[1:]
                     if paths.same(original, place) or paths.is_under(original, place)), "its previous place")
    first = roots.locations[name][0]
    return ("%s is under %s, the previous place of root %s, and does not exist at its current place (%s) as %s. "
            "Nothing was done. Use the folder at the current place." % (original, previous, name, first, canonical_path))


def _one(each, roots):
    """A path, or a (path, ...) tuple whose first is one (a suggestion's write)."""
    if isinstance(each, str):
        return paths.canonical(each, roots)
    if isinstance(each, (tuple, list)) and each and isinstance(each[0], str):
        return type(each)([paths.canonical(each[0], roots), *each[1:]])
    return each


def canonical_args(*names, both=()):
    """Decorator for a service whose first argument is the library: the arguments `names` -- a
    path, a list of paths, or a dict keyed by paths -- are resolved by the first place of their
    root before the service sees them; those in `both` are dicts of path to path (renames), whose
    values are resolved too. A library with no roots is not touched, and costs one read of its
    roots table."""
    def decorate(function):
        signature = inspect.signature(function)

        @functools.wraps(function)
        def run(*args, **kwargs):
            bound = signature.bind(*args, **kwargs)
            roots = _roots_of(bound.arguments.get(next(iter(signature.parameters))))
            if roots is not None:
                for name in (*names, *both):
                    given = bound.arguments.get(name)
                    if isinstance(given, str):
                        bound.arguments[name] = paths.canonical(given, roots)
                    elif isinstance(given, dict):
                        both_ways = name in both
                        bound.arguments[name] = {
                            paths.canonical(key_, roots): (paths.canonical(value, roots)
                                                           if both_ways and isinstance(value, str) else value)
                            for key_, value in given.items()}
                    elif isinstance(given, (list, tuple, set)):
                        bound.arguments[name] = [_one(each, roots) for each in given]
            return function(*bound.args, **bound.kwargs)
        return run
    return decorate


def listing(library, machine=None):
    """The library's roots: [{"name", "address", "added", "locations", "mapped"}], where this
    machine keeps each (`machine`, the map; none when there is none to ask). Reads only."""
    _there(library)
    found = store_roots.listing(library.path)
    placed = machine.roots() if machine is not None else {}
    return {"roots": [dict(entry, locations=list(placed.get(entry["name"], ())),
                           mapped=entry["name"] in placed) for entry in found],
            "map": machine.path() if machine is not None else None}


def _there(library):
    """NotFound when there is no library file at `library.path`."""
    if not os.path.exists(library.path):
        raise NotFound("There is no library at %s." % library.path)


def check(library):
    """What is wrong with the library's roots, as counts: [] when nothing, else a sentence for
    each -- first, when this machine's map cannot place a root, that, naming the file and the
    line to add. Reads only; tagpup.store.checks is the doctor's account of the same."""
    _there(library)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        try:
            return roots_check.verify(conn, store_roots.roots_for(conn))
        except ValueError as problem:   # paths.RootsError, config.MachineMapError
            return [str(problem)]
    finally:
        conn.close()


def problem(library):
    """Why the library's photos cannot be read on this machine, or None: it holds a root and
    this machine's map (machine_roots.json) is unreadable or does not place it. The message
    names the file and the line to add. What an entry point asks when it opens a library, so
    that the owner is told at once and not by the first photo that fails to open -- the store
    refuses every path of such a library either way (paths.UnmappedRoot); it is never read as
    an empty one."""
    if not os.path.exists(library.path):
        return None
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        try:
            store_roots.roots_for(conn)
        except ValueError as why:   # paths.RootsError, config.MachineMapError
            return str(why)
        for name in store_roots.logical(conn):
            if name not in store_roots.roots_for(conn).locations:
                return store_roots.roots_for(conn).what_to_add(name)
        return None
    finally:
        conn.close()


def placer(library):
    """Which of the library's roots holds a folder, on this machine (docs/plans/set-roots-for-a-library.md, design 6): a
    function of a native folder answering {"root": the root whose place is it or holds it, the deepest of several (the
    rule of paths.Roots.locate), else None; "over_root": [the library's roots whose place lies inside it]; "root_said":
    what the pages print of it -- "under pictures", "outside every root", "over the root parkrun", joined -- or None for
    a library with no root}. The library's roots are read once (store.roots.roots_for), however many folders are asked:
    a page's list of hundreds of folders is one read. Nothing asks the disk. What Manage folders and the Add dialog show;
    a folder under no root may still be added (the owner's answer, 2026-12-03)."""
    roots = store_roots.roots_for(library)
    if roots.identity:
        return lambda _folder: {"root": None, "over_root": [], "root_said": None}

    def where(folder):
        found = roots.locate(folder)
        over = sorted(name for name, places in roots.locations.items()
                      if any(paths.is_under(place, folder) for place in places))
        said = ["under %s" % found[0]] if found else ([] if over else ["outside every root"])
        said += ["over the root %s" % name for name in over]
        return {"root": found[0] if found else None, "over_root": over, "root_said": ", ".join(said)}
    return where


# ---- Setting a root, and removing one -----------------------------------------------------------------------------

def _clash(placed, name, location):
    """The sentence when this machine's map would not keep root `name` at `location`, by the map's own rules: `name`
    kept at another place (config.add_machine_root), or the place kept under another name (paths.check_locations,
    which every load of the map applies; a place inside or over another root's is kept, the deeper root winning).
    None when the root may be kept there: at its own place already, the root is shared."""
    if placed.get(name):
        if any(paths.same(location, place) for place in placed[name]):
            return None
        return ("This machine keeps a root called %s at %s already: give the new root another name, or choose that "
                "folder." % (name, placed[name][0]))
    try:
        paths.check_locations({**placed, name: [location]})
    except paths.RootsError as problem:
        return "This machine's map cannot keep the root %s there: %s." % (name, problem)
    return None


def _not_now(library, busy):
    """The refusal while anything runs in the library (roots_location.under_way): a run holds its paths as the roots
    were, and would stop for the change (store.roots.RootsChanged) rather than be told before."""
    said = roots_location.under_way(library, busy=busy)
    return ("Not changed: %s. Wait for it to finish or cancel it, then try again. %s" % (
        "; ".join(said), roots_location.SEES_ONLY_ITS_OWN)) if said else None


def _converted(result, report):
    """`result` told what the store's change said: refused with its sentences, else its counts."""
    result.details.update({key: report[key] for key in ("root", "converted", "rows", "settings", "change")
                           if key in report})
    if report["refused"]:
        result.refuse("Not changed: " + "; ".join(report["refused"]) + ".")
    return result


def placeable(name, location, machine):
    """May root `name` be kept at `location`, a folder of this machine? (a Result, refused with the one sentence of why
    when not -- a name or folder that is not one, a folder not there (a share that does not answer is told as such),
    a map that keeps the name elsewhere or another root at the folder (_clash) -- its details the root's name
    folded and the folder as stored; this machine's map as read.) Writes nothing: what set_root and a library made
    with its root (tagpup.services.libraries.create) ask before anything is written."""
    result = Result()
    try:
        name = paths.root_name(name)
    except ValueError as problem:
        result.refuse(str(problem))
        return result, {}
    if not isinstance(location, str) or not paths.is_native_absolute(location):
        result.refuse("%r is not an absolute folder on this machine: a drive and folder (D:\\Photos) or a share "
                      "(\\\\server\\share\\Photos)." % (location,))
        return result, {}
    location = paths.stored(location)
    result.details.update(root=name, location=location)
    refusal = shares.folder_refusal(location)
    if refusal is not None:
        refusal.details.update(result.details)
        return refusal, {}
    try:
        placed = machine.roots()
    except ValueError as problem:
        result.refuse(str(problem))
        return result, {}
    clash = _clash(placed, name, location)
    if clash:
        result.details["conflict"] = False
        result.refuse(clash)
    return result, placed


def set_root(library, name, location, machine, address="", apply=False, busy=None):
    """Set root `name` on the library at `location`, a folder of this machine (docs/plans/set-roots-for-a-library.md):
    every path the library holds under it becomes the root's row, its place added to the folders sync walks, and each
    folder under it holding photos and no indexed photo ignored (settings.excluded_under, 2026-09-26), in ONE journaled
    change, undone as one (tagpup.store.roots_convert). A dry run unless `apply`: details say what it would convert,
    counted with no lock (roots_convert.preview); the change itself is made once, by the apply.
    `address` is the share's own address of the root, if it has one. `busy()` says what the caller's process runs.

    Refused, nothing written: a name or folder that is not one; a folder not there (a share that does not answer is
    told as such); a map that keeps the name elsewhere, or another root at the folder (inside or over another root's
    place is fine: the deeper root wins); anything
    running in the library; and every refusal of the store's change. The map is written only once the dry run passes,
    and before the change (a map entry for a root no library has is harmless; a root's row before the map places it
    refuses every request). A Result: `changed` the photo rows converted, re-read."""
    result, placed = placeable(name, location, machine)
    result.details["dry_run"] = not apply
    if result.refused:
        return result
    name, location = result.details["root"], result.details["location"]
    busy_now = _not_now(library, busy)
    if busy_now:
        result.details["conflict"] = True
        result.refuse(busy_now)
        return result
    places = list(placed.get(name, ())) or [location]
    # settings reaches sync, which reaches this module.
    from tagpup.services import settings as library_settings
    held = library_settings.of(library).values
    ignored = library_settings.excluded_under(library, [location], validation.folder_list(held[library_settings.ROOTS]),
                                              validation.folder_list(held[library_settings.IGNORED]))
    result.details["ignored"] = len(ignored)
    report = roots_convert.preview(library.path, name, places, address)
    if report["refused"] or not apply:
        return _converted(result, report)
    try:
        machine.add(name, location)
    except ValueError as problem:   # config.MachineMapError: the map changed since it was read
        result.refuse("Not changed: %s" % problem)
        return result
    _converted(result, roots_convert.change(library.path, name, places, address, ignored=ignored, apply=True))
    if not result.refused:
        result.changed = result.details["converted"].get("photos.path", 0)
    return result


def remove_root(library, name, apply=False, busy=None):
    """Remove root `name` from the library: every row of it made this machine's path again, its line of the folders
    sync walks made its place again (kept: the folder is walked still), the root's row deleted, in ONE journaled change undone as one (tagpup.store.roots_convert). A
    dry run unless `apply`, counted with no lock (roots_convert.preview). The machine's map keeps the root (another library may hold it; an undo needs it).
    Refused, nothing written: a name the library has not, anything running in it, a row that would still name the
    root, and every refusal of the store's change. A Result: `changed` the photo rows converted back, re-read."""
    result = Result(details={"dry_run": not apply})
    try:
        name = paths.root_name(name)
    except ValueError as problem:
        result.refuse(str(problem))
        return result
    busy_now = _not_now(library, busy)
    if busy_now:
        result.details["conflict"] = True
        result.refuse(busy_now)
        return result
    _converted(result, roots_convert.change(library.path, name, remove=True, apply=True) if apply
               else roots_convert.preview(library.path, name, remove=True))
    if apply and not result.refused:
        result.changed = result.details["converted"].get("photos.path", 0)
    return result


class SandboxError(Refused):
    """A measurement sandbox that cannot be made safe: a root of its library copy it did not place,
    a place outside it, a map that is not its own."""


def unplaced(library, machine):
    """The names of the library's roots that `machine`'s map does not place: what a sandbox that
    runs the library's copy must find empty before it starts a server."""
    placed = machine.roots()
    return [entry["name"] for entry in store_roots.listing(library.path) if not placed.get(entry["name"])]


def place_in_sandbox(library, sandbox, machine, folder_for=None):
    """Make a copy of `library`, run in the folder `sandbox` as its TAGPUP_HOME, safe: write the
    sandbox's OWN machine map (`machine`, whose file must lie in `sandbox`) placing each root of the
    copy at `folder_for(name)` -- by default `sandbox/roots/<name>`, made empty -- and never at the
    real photos. A converted library copy would otherwise point, through the machine's map, at the
    real files: a sandbox server would read them, and a write it made (a tag, a rename) would reach
    the owner's photos. Returns {root name: its place}; {} for a library with no roots, which writes
    no map.

    SandboxError, nothing written to the real map, for a map file outside the sandbox, a place
    outside it, and -- after placing -- any root of the copy the map does not place."""
    if not paths.is_under(machine.path(), sandbox):
        raise SandboxError("the sandbox's machine map is %s, which is not inside the sandbox (%s): placing "
                           "roots there would change the real map" % (machine.path(), sandbox))
    placed = {}
    for entry in store_roots.listing(library.path):
        name = entry["name"]
        place = folder_for(name) if folder_for is not None else os.path.join(sandbox, "roots", name)
        if not paths.is_under(place, sandbox):
            raise SandboxError("root %s would be placed at %s, outside the sandbox (%s): the copy would reach "
                               "real photos" % (name, place, sandbox))
        placed[name] = paths.stored(place)
    for name, place in placed.items():
        os.makedirs(place, exist_ok=True)
        machine.add(name, place)
    missing = unplaced(library, machine)
    if missing:
        raise SandboxError("the sandbox's map (%s) does not place %s: its copy of the library would refuse every "
                           "photo, or reach the real ones" % (machine.path(), ", ".join(missing)))
    return placed
