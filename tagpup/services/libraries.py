"""Making a library, and bringing one up to date: what the picker's Create does, and
what opening a library by its URL does first. And whether a library holds a folder: the
one answer every entry point asks before work that would make rows for its photos.

The old server made a library by opening it through PhotoIndex and then seeding its
tag tree, two old modules the web layer may not import (tests/test_layers.py). A new
library's tables come from tagpup.store.schema, its first nodes -- one face root,
People -- from tagpup.store.taxonomy.seed, and its settings, the defaults, from
tagpup.services.settings.
"""
import logging
import os
import threading
import time

from tagpup.core import paths, validation
from tagpup.core.library import Library, picker_name
from tagpup.core.result import Result
from tagpup.files import images, recycle_bin, shares
from tagpup.services import job_runs, settings
from tagpup.services import roots as roots_service
from tagpup.store import added_folders, db, file_journal, photos, roots_convert, schema, taxonomy
from tagpup.store import roots as store_roots
from tagpup.store import job_runs as run_rows
from tagpup.store import folders as store_folders

logger = logging.getLogger(__name__)



#: Raised for a library made by a newer version of TagPup than this one (tagpup.store.schema.NewerLibrary):
#: its text is the sentence to show the owner. Every entry point answers it with that sentence.
NewerLibrary = schema.NewerLibrary


def bring_up_to_date(db_path):
    """The library's tables, made or migrated (tagpup.store.schema.ensure). Returns the
    names of the migrations applied: none, usually. NewerLibrary for a library made by a newer
    version of TagPup than this one."""
    return schema.ensure(db_path)


reading_newer = schema.reading_newer
newer_note = schema.newer_note
RECOVERY_COMMANDS = schema.RECOVERY_COMMANDS


def newer_problem(db_path):
    """The sentence saying the library at `db_path` is newer than this version of TagPup, or None
    (tagpup.store.schema.newer_problem). Reads only: for an entry point that does not open it
    through bring_up_to_date."""
    return schema.newer_problem(db_path)


#: How many libraries the startup thread has still to bring up to date (bring_up_to_date_in_background):
#: work beside the requests, which /api/server shows and a drain waits for (tagpup.web.lifecycle.long_work).
_bringing = 0
_bringing_guard = threading.Lock()

#: The libraries (by key) the startup thread has not yet looked at: a request for one is answered "updating" at once
#: rather than run the migration on, or wait on the lock of, a server thread (tagpup.web.libraries).
_waiting = {}


def updating(db_path):
    """Is the library at `db_path` being brought up to date by this process just now -- migrating, or still to be looked
    at by the startup thread? A cheap read; a request for it waits (503) instead of holding a thread on the write lock."""
    with _bringing_guard:
        if _waiting.get(db.key(db_path), 0) > 0:
            return True
    return schema.migrating(db_path)


def bringing_up_to_date():
    """How many libraries this process's startup thread has still to bring up to date."""
    with _bringing_guard:
        return _bringing


def bring_up_to_date_in_background(libraries_served, then=None):
    """Bring each library the server serves to the current schema on a thread of its own, started as the
    server starts (docs/findings.md, #661): a migration -- 21 takes 17.5 s on photo_index cold -- runs
    then, not in the first request that names the library. The server answers meanwhile: /api/server,
    which a launcher's hand-over asks, names no library, and says the thread is busy; a drain waits
    for it (bringing_up_to_date, #664), so a new version does not end the server part-way through a
    migration. A request for the library meanwhile is answered 503 "updating" at once (`updating`; the pages
    wait that out, #666), not parked on the write lock: sixteen parked threads left /api/server no thread. A library that cannot be brought up to date now -- held by another
    program past the busy timeout -- is logged and left for its first request. A library whose file is
    not there is left alone: bringing it up to date would make it, and the picker offers the default
    library in an empty data folder (#100). Each library brought up to date then has the runs a process that has ended left
`running` marked abandoned (job_runs.sweep_abandoned); a failure of that is logged, and the start goes on. `then(library)`
is called for each library brought up to date, once it no longer reads as `updating`: the server's ask for its Unknown
Faces grid built ahead (tagpup.jobs.identify.BuildAhead), which passed it over while it was migrated, and the settle of
its gatherings' candidates left unsettled (tagpup.jobs.gather_fetch.Fetcher.settle_left); a failure of it is logged,
and the start goes on to the next library. Returns the thread."""
    global _bringing
    there = [library for library in libraries_served if os.path.exists(library.path)]
    with _bringing_guard:
        _bringing += len(there)
        for library in there:
            _waiting[db.key(library.path)] = _waiting.get(db.key(library.path), 0) + 1

    def run():
        global _bringing
        for library in there:
            started = time.time()
            brought = False
            try:
                applied = bring_up_to_date(library.path)
                brought = True
                if applied:
                    logger.info("Brought %s up to date at start (%s) in %.1fs", library.path, ", ".join(applied),
                                time.time() - started)
            except Exception as e:
                logger.warning("Could not bring %s up to date at start: %s", library.path, e)
            else:
                # The runs a process that has ended left `running`: not under way, whatever the page would say.
                try:
                    swept = job_runs.sweep_abandoned(library)
                    if swept:
                        logger.info("%s: %d run(s) left running by a process that ended marked abandoned", library.path,
                                    swept)
                except Exception as e:
                    logger.warning("Could not mark the abandoned runs of %s at start: %s", library.path, e)
            finally:
                with _bringing_guard:
                    _bringing -= 1
                    _waiting[db.key(library.path)] -= 1
            if brought and then is not None:
                try:   # after its counts fall (it no longer reads `updating`), guarded as the sweep is: one library's
                    then(library)   # failure leaves the rest brought up to date and the drain free
                except Exception as e:
                    logger.warning("Could not finish bringing %s up to date at start: %s", library.path, e)

    thread = threading.Thread(target=run, name="BringUpToDateThread", daemon=True)
    thread.start()
    return thread


def create(db_path, root=None, machine=None):
    """Make the library at `db_path`: its folder, its tables, and its first nodes. A
    library already there is brought up to date and its tree left alone.

    With `root`, (a name, a folder of this machine), the library is made holding that root
    (docs/plans/set-roots-for-a-library.md): what would refuse the root is asked first
    (roots.placeable; nothing written on its refusal), then this machine's map is written
    (`machine`, tagpup.services.roots.Machine), then the library is made, then ONE journaled
    change sets the root on it (roots.set_root, on a library of no rows: nothing converted).
    Interrupted after the map, the map keeps a root no library has, which is harmless (the other
    order would refuse every request of the library); after the library is made, the next create
    with the root sets it. A library there already is given the root when it holds no photo under
    its place (the store's dry run, _not_given), and refused when it does: setting a root converts
    rows, its Roots' to do with the dry run shown. One holding the root already is answered as made,
    changed 0 (a second tab, a retry after a reply lost), when this machine's map places the root at
    that folder; when the map places it nowhere it is refused, the map untouched: writing the map at
    the folder typed would open every row of the library there unchecked, and moving a root is Roots'
    Change location, which looks at the photos first.
    The lock is held while the library is looked for, the map written and the library made, never
    across set_root's walk of the root.

    Refused, and nothing made, when its name -- the file's, without ".db" or a test
    prefix -- may not name a library (tagpup.core.validation), and for every refusal of
    the root's; the library made, when the root's change is refused, the sentence says the
    library was made without it. changed: 1 when the library was made, 0 when it was there
    already; details: `root` and `folder` as set, `change` the journal's change of it."""
    result = Result(attempted=1)
    problem = validation.problem("library name", picker_name(os.path.basename(db_path)))
    if problem:
        result.refuse(problem)
        return result
    if root is not None:
        checked, _placed = roots_service.placeable(root[0], root[1], machine)
        if checked.refused:
            return checked
        root = (checked.details["root"], checked.details["location"])
        result.details.update(root=root[0], folder=root[1])
    # Two creates of one library at once (two tabs): one makes it, the other finds it made.
    with db.lock_for(db_path):
        existed = os.path.exists(db_path)
        if existed and root is not None:
            refusal = _not_given(db_path, root, machine)
            if refusal:
                result.refuse(refusal)
                return result
        if root is not None:
            try:
                machine.add(*root)
            except ValueError as problem:   # config.MachineMapError: the map changed since it was read
                result.refuse("The library was not made: %s" % problem)
                return result
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        try:
            bring_up_to_date(db_path)
        except NewerLibrary as e:
            result.refuse(str(e))   # a library of that name is there, from a newer TagPup: not touched
            return result
        taxonomy.seed(db_path)
        if not existed:
            # A new library holds the defaults from the start (tagpup.services.settings): it
            # was made with nothing else, whatever an old config.ini beside it says.
            settings.stamp(Library(db_path), None)
    result.changed = 0 if existed else 1
    if root is None or _holds(db_path, root[0]):
        return result
    made = roots_service.set_root(Library(db_path), root[0], root[1], machine, apply=True)
    if made.refused and not _holds(db_path, root[0]):   # held: another create set it meanwhile
        result.refuse(("The root was not set: %s" if existed else "The library was made, but not its root: %s")
                      % made.refused, made.refused_kind)
        return result
    result.details["change"] = made.details.get("change")
    return result


def _holds(db_path, name):
    """Does the library at `db_path` hold root `name`?"""
    return any(each["name"] == name for each in store_roots.listing(db_path))


def _not_given(db_path, root, machine):
    """Why a library there already is not given `root` by a create, or None: one made by a newer TagPup, the store's
    refusal of the root (its dry run, which walks nothing: roots_convert.change), or photos under its place. One holding
    the root already: None when this machine's map places it at that folder (the map as it is now, under the create's
    lock), else refused (a map placing it at another folder refused it before: roots.placeable)."""
    try:
        bring_up_to_date(db_path)
    except NewerLibrary as e:
        return str(e)
    if _holds(db_path, root[0]):
        if any(paths.same(root[1], place) for place in machine.roots().get(root[0], ())):
            return None
        return ("A library called %s holds the root %s already, and this PC does not keep that root anywhere: open the "
                "library and say where it is with Roots' Change location, which looks at its photos there first."
                % (picker_name(os.path.basename(db_path)), root[0]))
    report = roots_convert.change(db_path, root[0], [root[1]])
    if report["refused"]:
        return "The root was not set: %s." % "; ".join(report["refused"])
    under = report["converted"].get("photos.path", 0)
    if under:
        return ("A library called %s is there already and holds %d photo(s) under %s: open it and set its root there, "
                "where what it converts is shown first." % (picker_name(os.path.basename(db_path)), under, root[1]))
    return None


# ---- Does a library hold a folder -------------------------------------------------------
#
# The owner opened a folder of another library's in TagPup with ridge-track selected, and
# Suggest made 25 rows for its photos in ridge-track without asking; the folder watcher then
# kept the folder in step, read its tags and grew ridge-track's tag tree from them
# (2026-09-28). Which folders are the library's is tagpup.store.folders' to say; these
# ask it, for a page to ask before anything is done in one.

def _read(db_path, read, default):
    """`read(conn)` on a read-only connection to the library at `db_path`, or `default`
    for one that is not there, which holds nothing. A library that is there and cannot
    be read just now raises: taken for one holding nothing, a moment's lock answered a
    write or a Suggest in a folder it holds with 409, sending the owner to Add it."""
    if not os.path.exists(db_path):
        return default
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        return read(conn)
    finally:
        conn.close()


def not_held(library, photo_paths, ignored=None, leave_out_ignored=True):
    """The folders of `photo_paths` that are not the library's (tagpup.store.folders),
    each once, as stored, in path order: those it must be asked to add before any row is
    made for their photos (tagpup.store.photos.ensure_row). One query a folder, not a
    photo.

    `ignored` are the library's ignored folders, read from its settings unless given. An
    ignored folder is never the library's; unless not `leave_out_ignored` it is left out
    here too -- not to be offered, as sync passes it over (tagpup.services.sync). Writes
    keep them (split): a photo there is not the library's to write."""
    wanted = {}
    for photo_path in photo_paths:
        folder = os.path.dirname(paths.stored(photo_path))
        wanted.setdefault(paths.key(folder), folder)
    if not wanted:
        return []
    ordered = [wanted[key] for key in sorted(wanted)]

    def read(conn):
        found = store_folders.ignored(conn) if ignored is None else list(ignored)
        # A write keeps a folder with rows of its own held whatever is ignored (leave_out_ignored False):
        # the rows are the library's and the settings promise they stay in step (#521).
        return [folder for folder in ordered
                if not (leave_out_ignored and store_folders.is_ignored(folder, found))
                and not (store_folders.holds(conn, folder, found)
                         or (not leave_out_ignored and store_folders.has_rows(conn, folder)))]

    there = [f for f in ordered if not (leave_out_ignored and ignored and store_folders.is_ignored(f, ignored))]
    return _read(library.path, read, there)


def holds(library, folder, ignored=None):
    """Does the library hold `folder` itself -- it has a row directly in it, or it was added -- now? Its
    own answer (tagpup.store.folders.holds); a library that cannot be read just now raises, as not_held does."""
    return not not_held(library, [os.path.join(folder, "-")], ignored, leave_out_ignored=False)


def offers(library, path, placed, folder):
    """Does the library offer `path` -- a folder when `folder`, else a photo -- to a person who is not the admin, to look
    at? Its own answer: a folder it holds (holds), or the photo's folder; else `placed` -- the path lies under a place of
    one of its roots, the caller's look at them (tagpup.web.roots_ingress.within_roots) -- and not in or under one of its
    ignored folders, which the owner left out. A library that cannot be read just now raises, as holds does."""
    if holds(library, path if folder else os.path.dirname(paths.stored(path))):
        return True
    return placed and not _read(library.path, lambda conn: store_folders.ignored_test(store_folders.ignored(conn))(path), True)


def held_under(library, folder):
    """How many photos under `folder`, at any depth, the library holds; 0 for one not there."""
    return _read(library.path, lambda conn: photos.count_under(conn, folder), 0)


def _under_any(folder, folders):
    return any(paths.same(folder, other) or paths.is_under(folder, other) for other in folders)


def ignored_photos(ignored):
    """A test of a photo path: is the photo in one of the library's `ignored` folders, or under one? For a scan of many
    photos (an index of a root: 60,270 in photo_index): the ignored folders are keyed once and each folder asked once,
    by the spelling its listing gave its photos, not each photo (#3217: 3.6 s an index before it read a photo)."""
    in_ignored = store_folders.ignored_test(ignored)
    answers = {}

    def test(photo_path):
        folder = os.path.dirname(photo_path)
        if folder not in answers:
            answers[folder] = in_ignored(os.path.dirname(paths.stored(photo_path)))
        return answers[folder]
    return test


def membership(library, folder, ignored=()):
    """What `library` holds of `folder`, for the page to say before anything is done in it:
    {"library" (its name, as the address bar has it), "folder" (as stored), "photos" (on
    disk under it, at any depth), "photos_held" (the library's rows under it), "photos_direct" (the photos and clips directly in it, or None when it
    could not be listed),
    "photos_ignored" (photos in its ignored folders, never offered),
    "photos_not_held" (photos in folders under it the library holds none directly in,
    ignored folders left out),
    "folders_not_held", "first_not_held" (the first such folder, or None),
    "suggest_looks" (Suggest would only look here, keeping what it finds in memory: suggest_how's answer, by the same
    rule, suggest_looks, over the same unheld folders),
    "permanent_delete" (the place has no Recycle Bin: since #694 a photo deleted there is not deleted for good but goes
    through this PC's Recycle Bin, tagpup.files.recycle_bin.delete_file; the name is kept) and "permanent_reason" (why, as a phrase:
    "on a network share", "on a removable drive", "on a substituted (SUBST) drive", "on a drive without a
    Recycle Bin"; None otherwise; tagpup.files.recycle_bin.no_bin_reason), "ignored" (the folder is one of `ignored` or
    under one), and "root", "over_root", "root_said", "root_warns": which of the library's roots holds it (tagpup.services.roots.placer;
    the page prints `root_said` as it comes, as a warning when `root_warns`)}. One walk of the folder, no file read. Only `library` is opened: the page
    asking is in one library, which does not open, read or name another (2026-10-02)."""
    folder = paths.stored(folder)
    reason = recycle_bin.no_bin_reason(folder)
    unlisted = []
    on_disk = [entry.path for entry in images.photo_entries(folder, unlisted)]
    # What the folder holds directly, counted from this walk, so its mark lists nothing again (#4083); None when the walk
    # could not list the folder itself (the mark then asks, and says why).
    own = None if any(paths.same(each, folder) for each in unlisted) else sum(
        1 for each in on_disk if paths.key(os.path.dirname(each)) == paths.key(folder))
    unheld = not_held(library, on_disk, ignored)
    unheld_keys = {paths.key(each) for each in unheld}
    in_ignored = ignored_photos(ignored)
    return {
        "library": picker_name(os.path.basename(library.path)),
        "folder": folder,
        "photos": len(on_disk),
        "photos_direct": own,
        "photos_held": held_under(library, folder),
        "photos_ignored": sum(1 for p in on_disk if in_ignored(p)),
        "photos_not_held": sum(1 for p in on_disk if paths.key(os.path.dirname(p)) in unheld_keys),
        "folders_not_held": len(unheld),
        "first_not_held": unheld[0] if unheld else None,
        "suggest_looks": suggest_looks(unheld),
        "ignored": _under_any(folder, ignored),
        **roots_service.placer(library)(folder),
        "permanent_delete": reason is not None,
        "permanent_reason": reason,
    }


#: How long a membership walk may take before the answer is "could not check", in seconds.
MEMBERSHIP_DEADLINE = 12.0

_walks = {}                  # {(library key, folder key): the _Walk under way}
_walks_guard = threading.Lock()


class _Walk:
    """One membership walk of one folder, under way or done: whoever asks for the same folder meanwhile is answered by it."""

    def __init__(self):
        self.done = threading.Event()
        self.answer = None
        self.error = None


def on_a_network_drive(folder):
    """Is `folder` on a network share (a UNC path or a mapped drive)? What a page's request must not look at itself: it may
    stop answering (tagpup.files.shares)."""
    return shares.on_a_network_drive(folder)


def could_not_check(folder, why):
    """The answer of membership_checked when the folder could not be walked in time: no counts, and why."""
    return {"folder": paths.stored(folder), "could_not_check": True, "why": why}


def membership_checked(library, folder, ignored=(), deadline=None):
    """membership, for a page's request (phase 9c, findings #568): the walk is made on a thread of its own and waited for
    `deadline` seconds, and a second request for the same folder while one walk is under way is answered by it -- never a
    second walk of one folder, however often the view is opened. A folder on a network share (a UNC path or a mapped
    drive) must first say it is there within a second (tagpup.files.shares.folder_state), else the answer is
    could_not_check("the network share is away") and no thread is left walking it. A walk that outlives the deadline
    answers could_not_check("it took too long") and goes on; a request while it still runs is answered by it, one after it ends makes a new walk. A
    walk that raised raises here."""
    folder = paths.stored(folder)
    waited = MEMBERSHIP_DEADLINE if deadline is None else deadline
    if shares.on_a_network_drive(folder):
        state = shares.folder_state(folder)
        if state == "unanswered":
            return could_not_check(folder, "the network share is away")
        if state != "there":
            return could_not_check(folder, "the folder could not be reached")
    key = (library.key, paths.key(folder))
    with _walks_guard:
        walk = _walks.get(key)
        mine = walk is None
        if mine:
            walk = _walks[key] = _Walk()
    if mine:
        def run():
            try:
                walk.answer = membership(library, folder, ignored)
            except BaseException as problem:   # handed to whoever waits, not lost on this thread
                walk.error = problem
            finally:
                with _walks_guard:
                    if _walks.get(key) is walk:
                        del _walks[key]
                walk.done.set()
        threading.Thread(target=run, name="MembershipWalk", daemon=True).start()
    if not walk.done.wait(waited):
        return could_not_check(folder, "it took too long")
    if walk.error is not None:
        raise walk.error
    return walk.answer


def suggest_how(library, folder, ignored=None):
    """How Suggest may run in `folder` for `library`: (why not, looking). `why not` is a
    sentence when the folder itself is one the library ignores (its Library settings): not
    its to suggest in. Otherwise None, and `looking`: True when some folder of photos under
    it is not the library's, so the run only looks -- it analyses the photos against what
    the library holds, keeps what it finds in memory and adds nothing to the library
    (tagpup.jobs.suggestions); False when the library holds every folder of photos under
    it but its ignored ones, which a run leaves out, and the run keeps what it suggests in
    the library, as always. The library's own answer, here and now, never a page's flag;
    a library that cannot be read just now raises, as not_held does, and nothing is run."""
    if ignored is None:
        ignored = _read(library.path, store_folders.ignored, [])
    if ignored and store_folders.is_ignored(folder, ignored):
        return _ignored_message(library, folder), False
    return None, suggest_looks(not_held(library, images.photos_under(folder), ignored))


def suggest_looks(unheld):
    """The one rule of Suggest only looking: some folder of photos under the folder is not the library's (`unheld`, what
    not_held answers for its photos). suggest_how asks it before a run; membership carries it for the page to say."""
    return bool(unheld)


def _ignored_message(library, folder):
    name = picker_name(os.path.basename(library.path))
    return ("%s is ignored in %s (its Library settings): it is not %s's."
            % (paths.stored(folder), name, name))


def split(library, photo_paths):
    """(the photos of `photo_paths` in a folder the library holds, those in one it does not),
    each in the order given: decided here, now, by the library's own answer (tagpup.store.
    folders.holds) and never by what a page says. A photo of the first is written as
    always -- its row, the journal, what derives from it. A photo of the second is written
    to its file only (tagpup.services.file_only): Just look in TagPup. An ignored folder
    is not held unless it has rows (#521). A library that cannot be read just now raises, as not_held does: a moment's
    lock must not write rows for photos the library does not hold, nor skip them for ones
    it does."""
    unheld = {paths.key(folder) for folder in not_held(library, photo_paths, leave_out_ignored=False)}
    held, loose = [], []
    for photo_path in photo_paths:
        (loose if paths.key(os.path.dirname(paths.stored(photo_path))) in unheld else held).append(photo_path)
    return held, loose


def record_added(library, folders, subfolders=True):
    """Record each of `folders` that is a full path on disk as added to the library, with
    its subfolders unless not `subfolders` (tagpup.store.added_folders): the library's from
    now on, before the index has read a photo of it. No row is made: Suggest makes one for
    a photo it keeps something of, the indexer as it reads each. Returns how many were not
    added before."""
    return _record(library, _addable(folders), subfolders)


def _record(library, wanted, subfolders=True):
    if not wanted:
        return 0
    return db.write_with_connection(
        library.path, lambda conn: sum(added_folders.record(conn, folder, subfolders) for folder in wanted),
        label="add %d folder(s)" % len(wanted))


def _record_held(library, wanted):
    """The Add's record (_record), refused in its own transaction when the ignored list hides one of `wanted` as it
    stands at the write: an Ignore of a folder above it saved after the Add took its entries off the list (any process:
    the write lock is SQLite's, taken first) would leave it recorded and never the library's (store.folders.holds), its
    photos left out silently. (how many were not added before, the folders the list hides -- none recorded then)."""
    if not wanted:
        return 0, []

    def record(conn):
        db.begin(conn, immediate=True)
        ignored = store_folders.ignored_test(store_folders.ignored(conn))
        hidden = [folder for folder in wanted if ignored(folder)]
        if hidden:
            return 0, hidden
        return sum(added_folders.record(conn, folder, True) for folder in wanted), []
    return db.write_with_connection(library.path, record, label="add %d folder(s)" % len(wanted))


def _addable(folders):
    """Each of `folders` that is a full path on disk, as stored, and none in the TagPup bin (shares.folder_refusal):
    what record_added records."""
    return [paths.stored(folder) for folder in folders
            if isinstance(folder, str) and not validation.problem("folder", folder)
            and shares.folder_refusal(folder) is None]


#: What a removal of a folder waits for while a live process runs it for the library, its row in job_runs any process's:
#: a whole sync, which queues the folders of the new files it finds, and an index of another process's (the CLI's `index`
#: or `sync --apply`; this process's are its queue's, asked folder by folder). A run's row names no folder (counts only),
#: so either holds the whole library. The sentence each is refused with, shown as it is.
REMOVAL_WAITS = {
    job_runs.SYNC: "Not removed: a sync of this library is under way. Remove the folder when it has finished.",
    job_runs.INDEX: ("Not removed: this library is being indexed by another TagPup process (the CLI, say) just now. "
                     "Remove the folder when that index has finished."),
}

_changing_guard = threading.Lock()
_changing = {}


def _folders_changing(library):
    """The lock an Add holds from recording its folders to queueing them, and a removal from its answer to its write:
    one of them at a time for a library in this process, so neither lands in the other's gap (#3228)."""
    with _changing_guard:
        return _changing.setdefault(library.key, threading.Lock())


def removal_refusal(library, folder, queue, conn, alive):
    """Why `folder` may not be removed from `library` just now -- the sentence, shown as it is -- or None. While it, a
    folder above it or one below it waits in `queue` (this process's index queue for the library) or is being indexed,
    its bake included (IndexQueue.overlaps): the index would be refused at its next batch (store.photos.record_indexed
    raises NotHeld) and stop, failed, part-way. While a live process runs a job of REMOVAL_WAITS for the library: its
    row in job_runs, read on `conn` (the removal's own write, `remove`), `alive` whether each owner lives
    (store.job_runs.owners_alive, asked before the write); a row whose process has ended (a crash, a CLI closed) is not
    waited for. This library's queue and runs only: another library holding the folder is its own. The one answer to
    "may this folder be removed now?"."""
    busy = queue.overlaps(folder)
    if busy and busy["status"] == "running":
        return ("Not removed: %s is being indexed in this library just now. Remove the folder when its index has "
                "finished." % busy["folder"])
    if busy:
        return ("Not removed: %s waits to be indexed in this library. Cancel it, or remove the folder when its index "
                "has finished." % busy["folder"])
    me = file_journal.owner()
    for _run_id, job, owner in run_rows.running_of(conn, tuple(REMOVAL_WAITS)):
        if job == job_runs.INDEX and owner == me:
            continue   # this process's queue's, answered above folder by folder
        if run_rows.lives(owner, alive):
            return REMOVAL_WAITS[job]
    return None


def remove(library, folder, queue):
    """Take `folder`'s photos and faces out of `library` (tagpup.services.faces.remove_folder, its Result), or raise
    Conflict with removal_refusal's sentence, nothing removed. Asked inside the removal's write and under the lock an
    Add holds (_folders_changing): an Add in this process, or a run another process claims (a CLI index claims its row
    before it records its folders added), lands before the answer or after the write, never between (#3228, #3229)."""
    from tagpup.services import faces as faces_service   # faces reaches settings, which reaches this module
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        # Asked before the write lock is taken: it may read the process list (store.job_runs.claim).
        alive = run_rows.owners_alive([(run_id, owner) for run_id, _job, owner
                                       in run_rows.running_of(conn, tuple(REMOVAL_WAITS))])
    finally:
        conn.close()
    with _folders_changing(library):
        return faces_service.remove_folder(
            library, folder, refused=lambda write: removal_refusal(library, folder, queue, write, alive))


def _named(folders, most=3):
    shown = folders[:most] + (["%d more" % (len(folders) - most)] if len(folders) > most else [])
    return " and ".join([", ".join(shown[:-1]), shown[-1]]) if len(shown) > 1 else shown[0]


def _taken_off(unignoring):
    """The Add's note of what its edit of the ignored list did (settings.Unignoring), as it did it."""
    entries, many = unignoring.taken, len(unignoring.taken) > 1
    note = "%s %s on the ignored list and %s been taken off." % (
        " and ".join(entries), "were" if many else "was", "have" if many else "has")
    if unignoring.put:
        note += " Ignored in %s place, the other folders holding photos: %s." % (
            "their" if many else "its", _named(unignoring.put))
    if unignoring.left:
        note += " Left to review, as ignoring it would ignore the added folder: %s." % _named(unignoring.left)
    if unignoring.unlisted:
        note += " Left to review (could not be listed): %s." % _named(unignoring.unlisted)
    return note


@roots_service.canonical_args("folders")
def add(library, folders, queue):
    """Add `folders` to the library, as asked: "Add to <library>" in TagPup, the Faces page's Add
    Folder. Each folder is recorded as added, with its subfolders (record_added), so it is
    the library's at once and Suggest may start before the index reaches it; then
    `queue(folders)` (the index queue's start) indexes them, the indexer making each row
    as it reads the photo. No row is made here: making one for every photo up front made
    tens of thousands of unstamped rows for a large tree, which sync read again while the
    indexer read them too.

    An ignored entry that is one of the folders, or above one, is taken off first (settings.Unignoring; owner,
    2026-11-19): an ignored folder is never the library's (tagpup.store.folders.holds), so one added and left on was
    recorded and queued, and its index left every photo out, silently. In place of an entry above one, its other
    folders holding photos are ignored (owner, 2026-12-04, #3690: a library made with a root starts with the root on
    the list, and its first Add offered every other folder for review). The walk that finds them is before the lock (a
    removal does not wait for it); the edit, the record and the queue are under it, so a second Add in this process
    reads the list the first left. Taken off before it is recorded: an add interrupted between the two leaves the
    folder off the list and not added -- offered for review -- which the next Add settles; the other order left it added
    and ignored. A change the settings refuse (another process changed them since they were read, a share that did not
    answer the walk) refuses the add, nothing recorded or queued; so does an Ignore saved between the edit and the record
    that hides one of the folders (_record_held, asked at the record's write).

    A folder that is no full path or not on disk is not recorded, and is handed on for the
    queue to report. A Result: `changed`, the folders not added before; details, the
    queue's (`queued`, `already_queued`, `invalid`, `pending`), `added`, the same count,
    `unignored`, the ignored entries taken off, `ignored_instead`, the folders put on in their place, and `note`, the
    sentence that says so (and names any folder left to review) when there were any; refused as the queue refuses."""
    result = Result(attempted=len(folders))
    wanted = _addable(folders)
    unignoring = settings.Unignoring(library, wanted)
    with _folders_changing(library):
        change = unignoring.apply()
        if change is not None and not change.ok:
            result.details.update(unignored=[], ignored_instead=[])
            result.refuse("Not added: %s is on the ignored list and could not be taken off it: %s"
                          % (" and ".join(unignoring.taken), change.message()))
            return result
        result.details.update(unignored=unignoring.taken, ignored_instead=unignoring.put)
        if unignoring.taken:
            result.details["note"] = _taken_off(unignoring)
        # Before the queue: its worker may start at once, and a Suggest asked for as soon as
        # this returns must find the folder the library's. Recorded and queued as one step against a removal (remove).
        made, hidden = _record_held(library, wanted)
        if hidden:
            result.refuse("Not added: %s was put on the ignored list meanwhile, by an Ignore saved since the Add took it "
                          "off: add the folder again." % " and ".join(hidden))
            return result
        outcome = queue(folders)
    result.details.update(outcome.details)
    result.details.update(added=made)
    result.changed = made
    for what, why in outcome.skipped:
        result.skip(what, why)
    for what, why in outcome.errors:
        result.fail(what, why)
    if outcome.refused:
        result.refuse(outcome.refused, outcome.refused_kind)
    return result
