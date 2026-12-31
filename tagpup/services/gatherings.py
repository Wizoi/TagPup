"""A library's event gatherings as the routes ask for them (docs/plans/event-gathering.md, F5; docs/SPEC_TAGPUP_GUI.md,
`/api/gather`): made, listed, read, their review queue, the owner's approve and reject (through gather.set_status, the
one status writer), a candidate's tags, title and caption, and their sources added and removed
(tagpup.store.gather_review). The fetch is
tagpup.services.gather_fetch's, run by the job; the import gather_import's; the suggested folders gather_clusters'.

Reads raise NotFound for a gathering not there or of another library (the same answer); a request not one that is made
raises Refused with its sentence. A folder is named by its path and kept in its row form (store.roots.to_row).
"""
import datetime
import json
import logging
import os
from typing import NamedTuple, Optional

from tagpup.core import actor, dates, paths, validation
from tagpup.core.result import CONFLICT, SHARE_AWAY, Conflict, NotFound, Refused, Result, SignInAgain, Unavailable
from tagpup.files import holding, images, shares, thumbs
from tagpup.services import connected_accounts, gather_import, held_clips, libraries, photos
from tagpup.services.sources import drop, google_picker, icloud_link, onedrive
from tagpup.store import db, folders, gather, gather_drop, gather_imports
from tagpup.store import gather_review as store
from tagpup.store import roots as store_roots

logger = logging.getLogger(__name__)

NO_SUCH = "That gathering is not there any more."
ONE_OPEN = "This folder is being gathered already: that gathering is opened instead."
NOT_HELD = "The folder is not one of the library's: add it to the library first."
NO_EVENT_FOLDER = "A backfill has no event folder: it names the folder each import files into."
GATHERED_ALREADY = "That folder has a gathering of its own not finished: open that one, or choose another folder."
#: A new folder named at a gathering's start that stands on the disk already: never gathered into unasked.
PLANNED_THERE = "A folder %s stands in %s already: choose it as the gathering's folder, or name another."
NO_WINDOW = "A gathering's window is two times, its start before its end."
NO_ZONE = "That time zone is not one this PC knows."
NO_SOURCE = "A gathering's sources are some of: %s." % ", ".join(gather.SOURCES)
NO_STATUS = "A candidate is approved, rejected or pending."
NO_CANDIDATE = "That candidate is not there any more."
NOT_HELD_NOW = "This candidate's file is no longer held: it was imported or let go."
UNREADABLE = "This candidate's file cannot be read just now: try again in a moment."
NO_VIEW = "A candidate's picture is its thumb or its full view."
NOT_PLAYABLE = "This video cannot be played."
#: A candidate's pictures (the contract's `view`) and their longest side: its thumbnail, as the library's are, and the
#: full view, as large as a public link's picture.
VIEWS = {"thumb": thumbs.SIZE, "full": images.PUBLIC_SIDE}
PICKS = store.PICKS
FINISHED = "This gathering is finished: its held files were let go."
CANCELLED = "This gathering was cancelled: its held files were let go."
STILL_FETCHING = "This gathering is being fetched now: wait for it to finish, or remove its sources, then finish it."
#: Finish while files a guest was told were sent wait for their take-in (DECISIONS 2026-12-31, "GATHER: CLOSE AND FINISH
#: KEEP EVERY FILE A GUEST WAS TOLD WAS SENT"): the guest link closed by that press, the next press finishes. Many, one.
TAKING_IN = ("%d files a guest sent are being taken in: look at them in the review, then Finish.",
             "1 file a guest sent is being taken in: look at it in the review, then Finish.")
#: Finish while a guest's upload note is held open by another program: whether one waits cannot be said, so nothing ends.
GUEST_NOTE_BUSY = "What a guest sent could not be looked at just now: press Finish again in a moment."
#: Finish while kept ones are not saved: kept in another tab since this Save read them, or another tab's Save of them
#: still under way (each stays approved until its file is written).
STILL_APPROVED = ("%d kept are not saved yet: kept, or being saved, in another tab meanwhile. Save them, or move them "
                  "back, then finish the gathering.")
#: Step 4's Save N and finish when its Save left kept ones (finish): the gathering stays open, what was saved and what is
#: left said, and why the first one left was not saved.
NOT_FINISHED = "Saved %d. %d kept are not saved yet, so the gathering is not finished: %s"
#: How a gathering ends (end): the owner's Finish, or Cancel.
FINISH, CANCEL = "finish", "cancel"
NO_END = "A gathering ends by finish or cancel."
ENDED = "This gathering is %s already."
SAVING = ("%d kept photos are being saved: let the save end (or save again to carry it on), then cancel the "
          "gathering.")
NOT_PENDING = ("This candidate's tags, title and caption no longer change: only a pending one, or an approved one "
               "not yet being imported, does.")
#: The service of the connection each source reads through.
SERVICE_OF = {"google_picker": connected_accounts.GOOGLE, "onedrive": connected_accounts.MICROSOFT}
NO_PICKER = "Google would not open its picker for this account (it answered %d): try again in a moment."
NO_PICKER_API = "Google refused the photo picker for this account (is the Photos Picker API enabled for the client?)"
NO_SESSION = "Google answered with no picker to open"
NOT_A_SESSION = "A Picker session is named by letters, digits, - and _ alone."
CHOOSE_FOLDER = "Choose this OneDrive account's folder first."
ALBUM_THERE = "This album is in the gathering already."
NO_ALBUM = "An album is named by its place, as the gathering's reply gives it."
#: Who added an album pasted where no admin is known (auth.acting None: no admin made yet, or the accounts file not read
#: at once), or whose name the accounts file did not give: this PC, never the album, which is no one who adds.
THIS_PC = actor.THIS_PC_NAME


_SIGN_IN_AGAIN = connected_accounts.REFUSED_SIGN_IN % connected_accounts.LABELS[connected_accounts.GOOGLE]


class Told(Conflict):
    """A 409 whose reply says more beside its sentence, `extra` (the route puts it in beside), for the page to act on."""

    def __init__(self, sentence, **extra):
        super().__init__(sentence)
        self.extra = extra


class Finished(NamedTuple):
    """What step 4's one button did (finish): `saved` the Save's Result (None when no kept one waited), `ended` end's
    Result (None when it did not finish), `refused` the Conflict end raised after a whole Save (its fetch under way, a
    kept one added meanwhile, ended already in another tab) or its Unavailable (a guest's upload note held open), None
    when it ended or was not asked."""
    saved: Optional[Result]
    ended: Optional[Result]
    refused: Optional[Exception]


class AlreadyGathering(Told):
    """The folder has an unfinished gathering already: `gathering` is its id, so the page opens that one."""

    def __init__(self, gathering_id):
        super().__init__(ONE_OPEN, gathering=gathering_id)


class _Ended(Exception):
    """end's write found the gathering ended already, `how` (gather_review.FINISHED or CANCELLED)."""

    def __init__(self, how):
        super().__init__(how)
        self.how = how


def gather_path(data_folder):
    """The gather file of the home whose data folder is `data_folder`."""
    return gather.file_in(data_folder)


def _now():
    return gather_import.now()


def _library_conn(library):
    return db.connect(db.readonly_uri(library.path), uri=True)


def _folder_row(library, folder, planned=None):
    """The folder `folder` (a path) in its row form; Refused when the library does not hold it or it is not there.
    `planned`, the path a gathering not yet saved was named with (point_at): a folder standing at it is held as its first
    Save holds the folder it made (_held_as_made: added, not indexed), the offer PLANNED_THERE makes; a folder not there
    is refused before anything is added, never made."""
    state = shares.folder_state(folder)
    if state == "gone":
        raise Refused(NOT_HELD)
    if state != "there":
        raise Unavailable(shares.folder_refusal(folder, state).refused)
    if planned is not None and paths.same(folder, planned):
        held = _held_as_made(library, Result(details={"folder": folder}), CHOOSE_AGAIN)
        if held.refused:
            raise Refused(held.refused)
    conn = _library_conn(library)
    try:
        if not folders.holds(conn, paths.stored(folder)):
            raise Refused(NOT_HELD)
        return store_roots.to_row(conn, folder)
    finally:
        conn.close()


def _shown(library, gather_path, row, conn, rows_to_paths):
    """A gathering's dict: `planned` the new folder it was named with until its first Save has made it (saved_into),
    `folder` null till then; `folder_name` its event folder's name (gather.EVENT_FOLDER: its folder's, or the planned
    one's), null for a backfill's alone: the pages' one test of an event's gathering."""
    gathering_id, _library, folder, start, end, zone, created_at, finished_at, cancelled_at, planned, event = row
    path = rows_to_paths(folder) if folder is not None and planned is None else None
    named = rows_to_paths(event) if event is not None else None
    return {"id": gathering_id, "folder": path, "folder_name": os.path.basename(named) if named else None,
            "planned": rows_to_paths(planned) if planned is not None else None,
            "window_start": start, "window_end": end, "zone": zone, "sources": store.switched_on(conn, gathering_id),
            "counts": store.counts(conn, gathering_id), "created_at": created_at, "finished_at": finished_at,
            "cancelled_at": cancelled_at, "open": gather.is_open(finished_at)}


def _paths_of(library):
    conn = _library_conn(library)
    try:
        roots = store_roots.roots_for(conn)
    finally:
        conn.close()
    return lambda value: paths.from_row(value, roots)


def _planned_row(library, parent, name):
    """The new folder `name` in `parent` a gathering is named with, in its row form: checked as Create folder checks it
    (photos.folder_to_make) and nothing made; its first Save makes it (saved_into). Refused with the rule's sentence;
    Told (409, `folder` its path) when a folder stands there already, for the page to offer it as the gathering's
    folder; Unavailable when its share does not answer."""
    named = photos.folder_to_make(library, parent, name)
    if named.refused:
        raise Refused(named.refused)
    folder = named.details["folder"]
    looked = _planned_free(folder)
    if looked.refused_kind == CONFLICT:
        raise Told(looked.refused, folder=folder)
    if looked.refused:
        raise Unavailable(looked.refused)
    conn = _library_conn(library)
    try:
        return store_roots.to_row(conn, folder)
    finally:
        conn.close()


def _planned_free(folder):
    """The one look at a planned folder (a path) before anything is made, create's and a first Save's: a Result refused
    CONFLICT with details `folder` when a folder stands there (PLANNED_THERE: another's, never gathered into unasked),
    refused SHARE_AWAY when its share does not answer; else not refused."""
    state = shares.folder_state(folder)
    if state == "unanswered":
        return shares.folder_refusal(folder, state)
    result = Result()
    if state == "there":
        result.details["folder"] = folder
        result.refuse(PLANNED_THERE % (os.path.basename(folder), os.path.dirname(folder)), CONFLICT)
    return result


def _window_checked(window_start, window_end, zone):
    """Refused unless `window_start` and `window_end` are two UTC instants in order and `zone` a time zone this PC knows:
    a gathering's window as it is made (create) and changed (redate), checked in this one place."""
    if not all(isinstance(at, str) and _instant(at) for at in (window_start, window_end)) or window_start > window_end:
        raise Refused(NO_WINDOW)
    try:
        dates.zone_named(zone if isinstance(zone, str) else "")
    except ValueError:
        raise Refused(NO_ZONE) from None


def create(library, data_folder, folder, window_start, window_end, zone, sources, created_by, new_folder=None):
    """A new gathering of `folder` (a path; None: a backfill's): its shown dict. With `new_folder`, a name, `folder` is
    its parent: the gathering is named with that new folder (_planned_row), `planned`, made by its first Save."""
    _window_checked(window_start, window_end, zone)
    if not isinstance(sources, list) or any(source not in gather.SOURCES for source in sources):
        raise Refused(NO_SOURCE)
    if new_folder is not None:
        row_folder, row_planned = None, _planned_row(library, folder, new_folder)
    else:
        row_folder, row_planned = (_folder_row(library, folder) if folder else None), None
    gather_path = gather.file_in(data_folder)
    to_paths = _paths_of(library)

    def work(conn):
        keyed = row_folder if row_folder is not None else row_planned
        if keyed is not None:   # asked in the write that adds one: two creates at once make one, a planned folder too
            already = store.open_of_folder(conn, library.file_key, keyed)
            if already is not None:
                raise AlreadyGathering(already)
        gathering_id = gather.add_gathering(conn, library.file_key, row_folder, window_start, window_end, zone,
                                            sorted(set(sources)), created_by or 0, _now(), planned=row_planned)
        return _shown(library, gather_path, store.gathering(conn, gathering_id), conn, to_paths)
    return gather.write(gather_path, work)


def point_at(library, data_folder, gathering_id, folder):
    """The gathering `gathering_id` pointed at the folder `folder` (a path) after its event folder was renamed or moved
    outside TagPup (gather_import.FOLDER_GONE): the folder keyed as `create` keys it, one the library holds and is
    there; or a gathering named with a new folder pointed at a folder there instead (planned cleared: the page's
    offer when a folder stood at the planned name). The folder at the gathering's own planned name is added to the
    library first when it does not hold it (_folder_row: a folder just made in Explorer has no row); any other folder
    must be held already. {"changed": 0 | 1, "gathering": its shown dict}. NotFound for none or another library's;
    Refused for a finished one, a backfill's, or a folder not held (or not there: nothing is made); Conflict when that
    folder has another gathering not finished (the one-a-folder rule `create` keeps, asked in the write); Unavailable
    when its share does not answer. Two at once add the folder once (libraries.add) and point once (the second's
    changed 0); cut off after the add, the folder is the library's and the next Choose points at it."""
    gather_path = gather.file_in(data_folder)
    to_paths = _paths_of(library)
    planned = gather.read(gather_path, lambda conn: _planned_open(conn, library, gathering_id))
    row_folder = (_folder_row(library, folder, to_paths(planned[9]) if planned is not None else None)
                  if isinstance(folder, str) and folder else None)
    if row_folder is None:
        raise Refused(NOT_HELD)

    def work(conn):
        row = open_row(conn, library, gathering_id)
        if row[10] is None:   # no event folder, made or planned (gather.EVENT_FOLDER)
            raise Refused(NO_EVENT_FOLDER)
        already = store.open_of_folder(conn, library.file_key, row_folder)
        if already not in (None, gathering_id):
            raise Conflict(GATHERED_ALREADY)
        changed = gather.point_at(conn, gathering_id, row_folder, _now())
        return {"changed": changed, "gathering": _shown(library, gather_path, store.gathering(conn, gathering_id), conn,
                                                        to_paths)}
    return gather.write(gather_path, work)


def redate(library, data_folder, gathering_id, window_start, window_end, zone):
    """Change dates (DECISIONS 2026-12-18, "... CANCEL AND CHANGE DATES AS DRAWN"): the gathering's window and zone, checked
    as create checks them (_window_checked), written in one write of the gather file (gather.redate) and nothing else:
    whether a candidate is outside the dates is read against the window as it is now (gather._OUT_OF_WINDOW), so a
    narrowing deletes nothing (those outside it sit behind Set aside's "outside the dates", a kept one still kept, no
    held file let go); after a widening a fetch skips a source walked to its end and resumes a stopped one with the new
    window for the rest of its listing (gather_fetch._Run), and a source started over (sources/add, or a done OneDrive
    source pressed `again`: added_source) walks the new dates from its start; a fetch running keeps the window and zone it read as it began (gather_fetch.fetch). Of two at once the last written wins. {"changed": 0 | 1 (0: those
    dates already), "gathering": its shown dict, "inside", "outside": how many of its candidates are taken inside and
    outside the dates now, counted in that write (gather.window_counts)}. NotFound for none or another library's;
    Refused for an ended one, said as finished or cancelled (open_row)."""
    _window_checked(window_start, window_end, zone)
    gather_path = gather.file_in(data_folder)
    to_paths = _paths_of(library)

    def work(conn):
        open_row(conn, library, gathering_id)
        changed = gather.redate(conn, gathering_id, window_start, window_end, zone, _now())
        inside, outside = gather.window_counts(conn, gathering_id)
        return {"changed": changed, "inside": inside, "outside": outside,
                "gathering": _shown(library, gather_path, store.gathering(conn, gathering_id), conn, to_paths)}
    return gather.write(gather_path, work)


#: new_folder's refusals.
NONE_APPROVED = "None of these is approved: approve the ones to file, then Create folder."
NOT_ADDED = "The folder %s was made, but not added to the library: %s %s"
ADD_THEN_IMPORT = "Add it, then import into it."   # Create folder's: the owner adds it
SAVE_AGAIN = "Save again to add it."   # a planned gathering's first Save: the next Save adds it itself
CHOOSE_AGAIN = "Choose it again to add it."   # Choose the folder at a planned name (point_at): the next Choose adds it


def _not_indexed(_folders):
    """Add's queue for a folder Create folder made: no index now. It is empty; an index queued on it would make the
    import that follows refuse it as being indexed, and the import queues the folder's own index after it."""
    return Result()


def new_folder(library, data_folder, gathering_id, parent, name, candidates):
    """Create folder: the folder `name` made in `parent` (photos.make_folder: one level, where the library holds folders)
    and added to the library as TagPup's Add adds one (libraries.add, which takes it off the ignored list), not
    indexed (_not_indexed): the folder a suggested folder's `candidates` are imported into next
    (gather_import.import_approved). A Result: `changed` 1 and details `folder` once made and added; refused, details
    `folder` when one stands at that name (CONFLICT: taken, two asks make one; made but not added), none otherwise.
    Nothing is made for a gathering finished (Refused), not there or another library's (NotFound), or when none of
    `candidates` is approved (Refused): an empty folder would be all it made."""
    wanted = set(candidates or ())

    def read(conn):
        open_row(conn, library, gathering_id)
        return any(row[0] in wanted for row in gather_imports.approved(conn, gathering_id))
    found = gather.read(gather.file_in(data_folder), read)
    if found is None:
        raise NotFound(NO_SUCH)
    if not found:
        raise Refused(NONE_APPROVED)
    made = photos.make_folder(library, parent, name)
    if made.refused and not (made.refused_kind == CONFLICT and made.details.get("folder")):
        return made
    return _held_as_made(library, made, ADD_THEN_IMPORT)   # a folder taken and held already is the page's to import into, as it is


def _held_as_made(library, made, then):
    """`made`, photos.make_folder's Result with its folder standing (made, or taken: CONFLICT), the folder added to the
    library as Add adds one (libraries.add, which takes it off the ignored list), not indexed (_not_indexed), when the
    library does not hold it yet; refused NOT_ADDED, `changed` 0, when the library does not hold it after (what it did,
    not what it asked), `then` the sentence's end for the case. Create folder's (new_folder), a planned folder's first
    Save's (saved_into) and Choose the folder's at a planned name (point_at, through _folder_row)."""
    folder = made.details["folder"]
    if libraries.holds(library, folder):
        return made
    added = libraries.add(library, [folder], _not_indexed)
    if added.refused or not libraries.holds(library, folder):
        made.changed = 0
        made.refuse(NOT_ADDED % (os.path.basename(folder),
                                 added.refused or "the library does not hold it (its share may not have answered).",
                                 then))
    return made


def _planned_open(conn, library, gathering_id):
    """The gathering's row when it is `library`'s, not ended and named with a new folder not yet made (planned); else
    None: saved_into has nothing to make, and the import answers as for any gathering."""
    row = store.gathering(conn, gathering_id) if isinstance(gathering_id, int) else None
    if row is None or row[1] != library.file_key or not gather.is_open(row[7]) or row[9] is None:
        return None
    return row


def saved_into(library, data_folder, gathering_id):
    """The first Save of a gathering named with a new folder (create's `new_folder`; DECISIONS 2026-12-18, "Gather is a
    folder that does not exist yet"): that folder made by Create folder (photos.make_folder) and added to the library
    without an index (_held_as_made, as new_folder adds one), then the gathering pointed at it (gather.point_at: folder
    set, planned cleared), before the import files into it. A Result: `changed` 1 when this Save made the folder,
    details `folder` (its path) once it stands; nothing to do (changed 0, no details) for a gathering not named with
    one, made already, ended, not there or another library's: the import answers those. Refused with nothing made: a
    folder standing at the planned name before any Save began making it (CONFLICT, details `folder`; never filed into
    unasked: the page offers it, point_at), the share not answering (SHARE_AWAY), the parent not there; refused when
    the folder made could not be added to the library (it stays, and the next Save adds it).

    Cut off part way (a crash, an update mid-Save): the folder is made only after the gathering is marked as making it
    (gather.making: folder set, planned kept), so a folder at the planned name of a marked gathering is its own and the
    next Save finds it, adds it if need be and points; unmarked, a folder there is another's. A make that made nothing
    for certain (its parent, a rule, the disk's refusal) lets go of the mark this Save wrote (gather.unmarked), so no
    folder made there after is taken as its own; a share that did not answer keeps it (shares.make_folder: the ask may
    still make the folder), so the next Save finds the folder its own. Two Saves at once: the
    mark is written in the gather file's write (once), the disk makes one folder (the second finds it taken: its own),
    and the pointing is asked again in its write, so neither undoes what the other chose."""
    gather_path = gather.file_in(data_folder)
    result = Result()
    row = gather.read(gather_path, lambda conn: _planned_open(conn, library, gathering_id))
    if row is None:
        return result
    planned, marked = row[9], 0
    folder = _paths_of(library)(planned)
    if row[2] is None:   # no Save has begun making it: a folder there now is another's
        looked = _planned_free(folder)
        if looked.refused:
            return looked

        def mark(conn):
            if _planned_open(conn, library, gathering_id) is None:   # ended, or made by another Save, meanwhile
                return None
            return gather.making(conn, gathering_id, _now())   # 0 when another Save marked it first: one mark
        marked = gather.write(gather_path, mark)
        if marked is None:
            return result
    made = photos.make_folder(library, os.path.dirname(folder), os.path.basename(folder))
    if made.refused and made.refused_kind != CONFLICT:   # nothing made: its share, its parent, a rule
        # this Save's mark let go when nothing was made for certain: the next looks again. Kept for a share that did not
        # answer (it may make the folder late) and for a mark of a Save cut off: its folder may stand
        if marked and made.refused_kind != SHARE_AWAY:
            gather.write(gather_path, lambda conn: gather.unmarked(conn, gathering_id, _now()))
        return made
    made = _held_as_made(library, made, SAVE_AGAIN)   # taken: this gathering's own, made by a Save cut off or beside this one
    if made.refused and made.refused_kind != CONFLICT:
        return made

    def point(conn):
        now = _planned_open(conn, library, gathering_id)
        if now is not None and now[9] == planned:   # still that one: a folder chosen meanwhile is not undone
            gather.point_at(conn, gathering_id, planned, _now())
    gather.write(gather_path, point)
    result.changed = made.changed
    result.details["folder"] = made.details["folder"]
    return result


def _instant(text):
    try:
        datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def listed(library, data_folder, folder=None):
    """[shown dict] of the library's gatherings, newest first; of `folder` (a path) only, when given."""
    gather_path = gather.file_in(data_folder)
    to_paths = _paths_of(library)
    if folder:
        conn = _library_conn(library)
        try:
            row_folder = store_roots.to_row(conn, folder)
        finally:
            conn.close()
    else:
        row_folder = None
    return gather.read(gather_path, lambda conn: [_shown(library, gather_path, row, conn, to_paths)
                                                  for row in store.gatherings(conn, library.file_key, row_folder)], [])


def owned(conn, library, gathering_id):
    """The gathering's row (store.gathering's), when it is `library`'s; NotFound for one not there or of another
    library, the same answer: the one place that asks, every gather route's (gather_clusters' too)."""
    row = store.gathering(conn, gathering_id) if isinstance(gathering_id, int) else None
    if row is None or row[1] != library.file_key:
        raise NotFound(NO_SUCH)
    return row


def open_row(conn, library, gathering_id):
    """owned's row of a gathering not ended (gather.is_open); Refused for an ended one, said as finished or cancelled
    (its held files are gone). The
    one question a service asks of a gathering it acts on: the fetch and the settle ask it too
    (tagpup.services.gather_fetch)."""
    row = owned(conn, library, gathering_id)
    if not gather.is_open(row[7]):
        raise Refused(FINISHED if row[8] is None else CANCELLED)
    return row


def save(library, data_folder, gathering_id, fields, folder=None, indexing=None, candidates=None):
    """Save: the gathering's approved candidates imported (gather_import.import_approved: `fields`, `folder`,
    `indexing` and `candidates` are its; its Result). The one place a Save asks whether the gathering may be imported,
    open_row: in the one read that finds its approved candidates, and again in the write that records each one's name
    before its copy (gather_imports.placing), so a Cancel or Finish landing before a name is recorded is raised as how it
    ended (Refused), never shown as each kept photo settled, and nothing is placed; one landing after is refused itself
    (end's SAVING). With no `folder` named, a gathering named with a new folder has it made and is pointed at it
    first (saved_into), its refusal returned with nothing imported (CONFLICT: details `folder`, the one there, for
    the page to offer). NotFound for a gathering not there or of another library."""
    if not folder:
        made = saved_into(library, data_folder, gathering_id)
        if made.refused:
            return made

    def asked(conn):
        return open_row(conn, library, gathering_id)[2]
    gather_path = gather.file_in(data_folder)
    kept = gather.read(gather_path, lambda conn: (asked(conn), gather_imports.approved(conn, gathering_id)))
    if kept is None:
        raise NotFound(NO_SUCH)
    return gather_import.import_approved(library, fields, gather_path, gathering_id, kept, asked, folder=folder,
                                         indexing=indexing, candidates=candidates)


def one(library, data_folder, gathering_id, held, asker):
    """The shown dict of the gathering with its `contributors`, its `guest_link` while its drop link is open
    ({"files": the files its guests sent}, else None: what a Finish closes) and `added` sources, those in `held(gathering_id)` (the
    keys of the sources whose fetch runs or waits: tagpup.jobs.gather_fetch.Fetcher.held, asked before and after the
    read, so a run begun or ended during it is not missed) shown fetching (_source_shown). `held` has no default: a
    caller that named no runs would show a source under way as stopped, CUT_OFF. Each source says whose its connection
    is to the admin `asker` (`connection`: connected_accounts.whose, read in this one read), and `past`, a OneDrive
    source of a folder its connection does not scan. Another admin's account's address is never sent: its sender is
    named by its service and that admin (_senders), its sentence by connected_accounts.said_to."""
    gather_path = gather.file_in(data_folder)
    to_paths = _paths_of(library)
    names = connected_accounts.admins_named(data_folder)
    before = held(gathering_id)

    def work(conn):
        shown = _shown(library, gather_path, owned(conn, library, gathering_id), conn, to_paths)
        files = gather_drop.open_files(conn, gathering_id)
        shown["guest_link"] = None if files is None else {"files": files}
        whose = connected_accounts.whose(conn, asker, names)
        senders = _senders(conn, gathering_id, whose)
        shown["contributors"] = [dict(zip(("id", "display_name", "person_id", "source", "account_id"), row),
                                      display_name=senders[row[0]]) for row in store.contributors(conn, gathering_id)]
        added = store.sources(conn, gathering_id)
        running = before | held(gathering_id)
        shown["added"] = []
        for keyed, cursor in added.items():
            source, account_id, place = keyed
            known = whose.get(account_id, connected_accounts.NONE)
            one_source = _source_shown(source, account_id, cursor, keyed in running and store.to_fetch(cursor),
                                       _held(conn, to_paths, gathering_id, cursor.get("held")))
            shown["added"].append(dict(one_source, said=connected_accounts.said_to(whose, account_id, one_source["said"]),
                                       connection=known.connection if source in SERVICE_OF else None,
                                       past=source == "onedrive" and known.folder != place))
        return shown
    found = gather.read(gather_path, work)
    if found is None:
        raise NotFound(NO_SUCH)
    return found


#: A source whose row says fetching that no run holds: the server stopped under it without its drain (its window
#: closed mid-fetch); its cursor keeps where it was.
CUT_OFF = "Stopped part way when TagPup closed: Fetch again goes on from here."


def _held(conn, to_paths, gathering_id, counts):
    """A Source's `held`: who holds the items its fetch skipped, from its cursor's counts by holder (`counts`,
    gather_fetch.HELD: {"library" or a gathering's id: n}; None, a cursor kept before them, holds none):
    {"library": n reached the library, "here": n this gathering holds, "gatherings": [{"id", "folder_name" (null: a
    backfill), "open" (False: finished or cancelled since, its items let go), "count"}], most first}."""
    counts = dict(counts or {})
    shown = {"library": counts.pop("library", 0), "here": counts.pop(str(gathering_id), 0), "gatherings": []}
    for holder, count in sorted(counts.items(), key=lambda each: (-each[1], int(each[0]))):
        row = store.gathering(conn, int(holder))   # a gathering is never deleted: ended, its row stays
        named = to_paths(row[10]) if row[10] is not None else None
        shown["gatherings"].append({"id": row[0], "folder_name": os.path.basename(named) if named else None,
                                    "open": gather.is_open(row[7]), "count": count})
    return shown


def _source_shown(source, account_id, cursor, running=False, held=None):
    """The Source as the contract shows it: one state at a time with its own sentence, and who holds what its fetch
    skipped (`held`, _held's; a source just started holds none). A source whose fetch runs or waits (`running`, never a
    done one: store.to_fetch) is fetching, saying nothing of an earlier run (Google's "not finished", a refusal); one
    whose row says fetching that no run holds is stopped, CUT_OFF. A OneDrive source's `folder` and `folder_name`, an
    album's place and name; never an album's `link`."""
    state, said = cursor.get("state", store.WAITING), cursor.get("said")
    if running:
        state, said = store.FETCHING, None
    elif state == store.FETCHING:
        state, said = store.STOPPED, CUT_OFF
    return {"source": source, "account_id": account_id, "state": state,
            "said": said, "fetched": cursor.get("fetched", 0), "seen": cursor.get("seen", 0),
            "failed": cursor.get("failed", 0), "updated_at": cursor.get("updated_at"),
            "held": held or {"library": 0, "here": 0, "gatherings": []},
            "folder": cursor.get("folder") if source in ("onedrive", "icloud_link") else None,
            "folder_name": cursor.get(store.FOLDER_NAME, "") if source in ("onedrive", "icloud_link") else None}


def _senders(conn, gathering_id, whose):
    """{contributor id: the name the admin `whose` (connected_accounts.whose) was read for is shown}: a guest's and the
    admin's own connection's as kept, another admin's connection's by its service and that admin
    (connected_accounts.named). The one rule of a sender's name in a reply: the gathering's contributors and its queue's
    `contributor`."""
    return {contributor_id: connected_accounts.named(whose, account_id, SERVICE_OF[source], name)
            if source in SERVICE_OF else name
            for contributor_id, name, _person, source, account_id in store.contributors(conn, gathering_id)}


def candidates(library, data_folder, gathering_id, status=None, stack=None, out_of_window=None, contributor=None,
               offset=0, limit=200, *, asker):
    """(total, [Candidate dict]) of the gathering's queue as filtered (store.candidates), each one's `contributor` and
    `added_by` named as the admin `asker` may see them (_senders)."""
    if status is not None and status not in (gather.PENDING, gather.APPROVED, gather.REJECTED, gather.IMPORTED,
                                             gather.DUPLICATE):
        raise Refused("A candidate's status is one of pending, approved, rejected, imported, duplicate.")

    names = connected_accounts.admins_named(data_folder)

    def work(conn):
        owned(conn, library, gathering_id)
        return (store.candidates(conn, gathering_id, status, stack, out_of_window, contributor, offset, limit),
                _senders(conn, gathering_id, connected_accounts.whose(conn, asker, names)))
    found = gather.read(gather.file_in(data_folder), work)
    if found is None:
        raise NotFound(NO_SUCH)
    (total, rows), senders = found
    return total, [dict(each, contributor=senders.get(each["contributor_id"], each["contributor"]),
                        added_by=senders.get(each["added_by_id"], each["added_by"]))
                   for each in map(_candidate_shown, rows)]


def _candidate_shown(row):
    """The contract's Candidate of a tuple of store.CANDIDATE_KEYS."""
    each = dict(zip(store.CANDIDATE_KEYS, row))
    each.update(out_of_window=bool(each["out_of_window"]), compressed=bool(each["compressed"]), late=bool(each["late"]),
                tags=json.loads(each["tags"]) if each["tags"] else [])
    return each


class Picture(NamedTuple):
    """What /api/gather/picture answers: a JPEG (`content`); a video's bytes, sent a range at a time (`video`, a
    photos.Video); or neither, its poster or playable copy still being made (`under_way`)."""
    content: Optional[bytes] = None
    video: Optional[photos.Video] = None
    under_way: bool = False


def picture(library, data_folder, candidate_id, view, find_ffmpeg):
    """The candidate's picture from the holding area, by its id alone (the contract's /api/gather/picture): a photo's
    JPEG at the size of `view` (VIEWS), upright, made from its pixels alone (images.smaller_copy); a video's poster or
    what a browser plays of it (held_clips, F8). A photo that does not decode is the placeholder. NotFound for a
    candidate not there or of another library's gathering, or whose file is no longer held; Unavailable when it cannot
    be read just now. `find_ffmpeg` is tagpup.config.locate_ffmpeg."""
    if view not in VIEWS:
        raise Refused(NO_VIEW)
    gather_path = gather.file_in(data_folder)
    found = gather.read(gather_path, lambda conn: store.held_of(conn, candidate_id)) \
        if isinstance(candidate_id, int) else None
    if found is None or found[0] != library.file_key:
        raise NotFound(NO_CANDIDATE)
    _library, held_name, kind, name = found
    folder = gather_import.holding_folder(gather_path)
    if kind == "video":
        return _clip_picture(folder, held_name, name, view, find_ffmpeg)
    try:
        return Picture(images.smaller_copy(holding.path_of(folder, held_name), VIEWS[view], True))
    except FileNotFoundError:
        raise NotFound(NOT_HELD_NOW) from None
    except Exception as error:
        if images.is_damage(error):
            return Picture(thumbs.placeholder())
        if isinstance(error, OSError):
            raise Unavailable(UNREADABLE) from error
        raise



def _clip_picture(folder, held_name, name, view, find_ffmpeg):
    """A held clip's Picture: its poster (`thumb`) or what a browser plays (`full`), as held_clips.ask has them now."""
    clip = held_clips.ask(folder, held_name, os.path.splitext(name or "")[1], find_ffmpeg)
    made = clip.poster if view == "thumb" else clip.playable
    if made is None:
        if clip.under_way:
            return Picture(under_way=True)
        if view == "thumb":
            return Picture(thumbs.placeholder())
        raise Refused(clip.problem or NOT_PLAYABLE)
    if view == "thumb":
        try:
            with open(made, "rb") as handle:
                return Picture(handle.read())
        except FileNotFoundError:
            raise NotFound(NOT_HELD_NOW) from None
    stamp = shares.reachable_stamp(made, "video")
    if stamp is None:
        raise NotFound(NOT_HELD_NOW)
    return Picture(video=photos.Video(made, stamp[1], stamp[0], clip.media_type))


def decide(library, data_folder, gathering_id, candidate_ids, status):
    """Move each of `candidate_ids` to `status` (approved, rejected, pending) through gather.set_status; an imported one,
    one whose import has begun, and a duplicate whose keeper is imported (its file let go with the keeper's:
    gather_imports.let_go_with_keeper) are left; a rejected one keeps its held file, so moving it back to pending always
    finds it (end lets it go). A Result: `changed`, details `unchanged` [ids]. Refused for a finished gathering."""
    if status not in (gather.APPROVED, gather.REJECTED, gather.PENDING):
        raise Refused(NO_STATUS)
    if not isinstance(candidate_ids, list) or not all(isinstance(each, int) for each in candidate_ids):
        raise Refused("Name the candidates by their ids.")
    gather_path = gather.file_in(data_folder)
    result = Result(attempted=len(candidate_ids))

    def work(conn):
        open_row(conn, library, gathering_id)
        moved = []
        found = store.statuses(conn, gathering_id, candidate_ids) if candidate_ids else {}
        let_go = gather_imports.let_go_with_keeper(conn, candidate_ids)
        for candidate_id in candidate_ids:
            now = found.get(candidate_id)
            if now is None or now[0] == gather.IMPORTED or now[0] == status or candidate_id in let_go:
                continue
            if gather.set_status(conn, candidate_id, status):
                moved.append(candidate_id)
        return moved
    moved = gather.write(gather_path, work)
    result.changed = len(moved)
    result.details.update(unchanged=[each for each in candidate_ids if each not in moved])
    return result


def end(library, data_folder, gathering_id, how, fetching, settle=None):
    """The one way a gathering ends (`how`): the owner's Finish, or Cancel (DECISIONS 2026-12-18). In one write of the
    gather file it is marked ended (gather_review.finish: finished_at, and cancelled_at for a cancel) and its drop link
    closed (a guest's file would be wanted by nothing; take_in refuses an ended gathering in its own write, so nothing
    arrives after it); then its unfinished uploads are removed (drop.remove_unfinished, as drop.close does) and its held
    files let go (let_go_of_ended). Finish asks first, in that write: while a guest's files told "Sent." wait for their
    take-in (drop.waiting_in, asked before `fetching`, so a guest sending every few seconds cannot hold Finish off), their
    drop link is closed in that same write and committed, its uploads being sent removed (as drop.close), the take-in
    asked (`settle(data_folder, gathering_id)`, the fetch job's: services do not import jobs) and Told with `taking_in`,
    `link_closed`, `uploads` and a sentence giving the count (TAKING_IN), so
    every file the guest was told was sent is in the review before the next press finishes (DECISIONS 2026-12-31);
    then Conflict while `fetching(gathering_id)` (its fetch or settle runs or waits), and Told with `still_approved`
    while it holds approved candidates. Cancel lets go of
    every candidate not imported, approved ones too, but a file another open gathering's candidate still wants
    (gather_imports.unwanted, the one rule); it is Told with `saving` while an import of it has begun (a name recorded:
    gather_imports.placing, written after gatherings.save's open_row in the same write, so of an import and a Cancel at
    once the first write wins and nothing is copied from a file let go); while its fetch runs or waits the end is written and the files are let go
    once it stops (the fetch job's let_go_of_ended), said by `fetching`. Told with `ended` for a gathering ended
    already (another press, another tab), with what an end cut off part way had left and this one let go (`files`,
    `bytes`). A Result: `changed` the files removed, details `files` and `bytes` removed, `link_closed` (1: its open drop
    link closed), `uploads` (the unfinished uploads removed) and `fetching`."""
    if how not in (FINISH, CANCEL):
        raise Refused(NO_END)
    gather_path = gather.file_in(data_folder)
    if gather.read(gather_path, lambda conn: owned(conn, library, gathering_id)) is None:
        raise NotFound(NO_SUCH)   # no gather file: nothing gathered, none made by asking

    def work(conn):   # asked in the write: of two ends at once, the first ends it and the second is told
        owned(conn, library, gathering_id)
        ended = store.how_ended(conn, gathering_id)
        if ended is not None:
            raise _Ended(ended)
        # A last chunk's whole mark is written in a gather write that finds the link open (drop._whole): one landing
        # before this write is counted here, one after it finds the link closed and its guest is not told "Sent."
        try:
            sent = drop.waiting_in(data_folder, gathering_id) if how == FINISH else 0
        except Unavailable as why:
            raise Unavailable(GUEST_NOTE_BUSY) from why
        if sent:
            return gather_drop.close(conn, gathering_id, _now()), False, sent
        busy = fetching(gathering_id)
        if how == FINISH:
            if busy:
                raise Conflict(STILL_FETCHING)
            approved = store.counts(conn, gathering_id)[gather.APPROVED]
            if approved:
                raise Told(STILL_APPROVED % approved, still_approved=approved)
        else:
            saving = store.saving(conn, gathering_id)
            if saving:
                raise Told(SAVING % saving, saving=saving)
        at = _now()
        store.finish(conn, gathering_id, at, cancelled=how == CANCEL)
        return gather_drop.close(conn, gathering_id, at), busy, 0
    try:
        link_closed, busy, sent = gather.write(gather_path, work)
    except _Ended as why:
        files, size = (0, 0) if fetching(gathering_id) else let_go_of_ended(data_folder, gathering_id)
        raise Told(ENDED % why.how, ended=why.how, files=files, bytes=size) from None
    if sent:   # the link closed and committed, as a Close closes it: the take-in asked, the owner told, nothing ended
        uploads = drop.remove_unfinished(data_folder, gathering_id, whole_too=False)
        settle(data_folder, gathering_id)
        raise Told(TAKING_IN[1] if sent == 1 else TAKING_IN[0] % sent, taking_in=sent, link_closed=link_closed,
                   uploads=uploads)
    # outside the write, as drop.close removes them; a whole one too: none waited at the write, none is marked after it
    uploads = drop.remove_unfinished(data_folder, gathering_id, whole_too=True)
    busy = busy and fetching(gathering_id)   # stopped since the write: its job may have looked before the end landed
    files, size = (0, 0) if busy else let_go_of_ended(data_folder, gathering_id)
    result = Result(attempted=1, changed=files)
    result.details.update(files=files, bytes=size, link_closed=link_closed, uploads=uploads, fetching=busy)
    return result


def finish(library, data_folder, gathering_id, fields, fetching, indexing=None, settle=None):
    """Step 4's one button, Save N and finish or Finish (DECISIONS 2026-12-19, "A GATHERING ENDS AT ITS STEP 4, FINISH,
    WITH ONE BUTTON"): the kept candidates not yet saved saved by the one Save (save, into the gathering's own folder;
    `fields` and `indexing` are its), then the gathering ended by the one end (end, FINISH: its drop link closed and the
    held files of the candidates not kept let go) only when that Save left none kept. A Finished: a Save refused whole or
    leaving any kept is returned with nothing ended; end's refusal after a whole Save is returned beside it, so what was
    saved is still answered. A gathering ended already is not saved into: end says how it ended. Nothing is cancelled and
    no kept one's held file is let go: end refuses while any is approved, and while a guest's file told "Sent." waits for
    its take-in (`settle`, end's: the fetch job's), so the next press finishes.

    Interrupted between the two (an update, a crash): what was saved is saved and the gathering open, so the next press
    finds none waiting and finishes; never finished with a kept one unsaved. Two presses at once (two tabs): each kept one
    is placed once (gather_imports.placing, in the gather file's write), and of the two ends the second is told `ended`.
    NotFound for a gathering not there or of another library."""
    gather_path = gather.file_in(data_folder)

    def waiting(conn):
        row = owned(conn, library, gathering_id)
        return store.counts(conn, gathering_id)[gather.APPROVED] if gather.is_open(row[7]) else 0
    kept = gather.read(gather_path, waiting)
    if kept is None:
        raise NotFound(NO_SUCH)
    saved = save(library, data_folder, gathering_id, fields, indexing=indexing) if kept else None
    if saved is not None and (saved.refused or saved.details.get("not_imported")):
        return Finished(saved, None, None)
    try:
        return Finished(saved, end(library, data_folder, gathering_id, FINISH, fetching, settle), None)
    except (Conflict, Unavailable) as why:   # Told among them: its fetch, a kept one added meanwhile, ended already
        return Finished(saved, None, why)


def let_go_of_ended(data_folder, gathering_id):
    """The held files of the ended gathering `gathering_id` that no candidate wants any more removed
    (gather_import.remove_unwanted, which says in the log what it could not): (files removed, their bytes); (0, 0)
    for an open gathering or none. end's second step, and the fetch job's once the gathering's fetch has stopped
    (tagpup.jobs.gather_fetch). Cut off before it (a server update, a crash), the files are wanted by nothing, so the
    sweep as the server starts removes them (gather_import.swept), as does the next end asked of it."""
    gather_path = gather.file_in(data_folder)
    names = gather.read(gather_path, lambda conn: store.held_names(conn, gathering_id)
                        if store.how_ended(conn, gathering_id) is not None else [], [])
    removed, _left, size = gather_import.remove_unwanted(gather_path, names)
    return removed, size


#: A field of describe its caller leaves out (absent from the request): the candidate keeps it as it is.
UNCHANGED = object()


def describe(library, data_folder, gathering_id, candidate_id, tags=UNCHANGED, title=UNCHANGED, caption=UNCHANGED):
    """Give the candidate `candidate_id` the owner's `tags` (full tag paths), `title` and `caption`, each checked as the
    import checks them (validation); one left UNCHANGED is left as the candidate holds it, so a page sends only the fields
    it edits and never another page's as it last read them. A Result: `changed` 0 or 1; nothing changed, said, for one
    describe no longer takes (store.describe)."""
    if not isinstance(candidate_id, int) or isinstance(candidate_id, bool):
        raise Refused("Name the candidate by its id.")
    fields, problem = {}, None
    if tags is not UNCHANGED:
        if not isinstance(tags, list) or not all(isinstance(each, str) for each in tags):
            raise Refused("A candidate's tags are a list of full tag paths.")
        tags = list(dict.fromkeys(each.strip() for each in tags if each.strip()))
        problem = validation.first_problem("tag", tags)
        fields["tags"] = json.dumps(tags) if tags else None
    for name, value in (("title", title), ("caption", caption)):
        if value is UNCHANGED:
            continue
        value = validation.trim(value) if isinstance(value, str) else ""
        problem = problem or (validation.problem(name, value) if value else None)
        fields[name] = value or None
    if not fields:
        raise Refused("Name what to change: the candidate's tags, title or caption.")
    if problem:
        raise Refused(problem)
    result = Result(attempted=1)

    def work(conn):
        open_row(conn, library, gathering_id)
        return store.describe(conn, gathering_id, candidate_id, fields)
    result.changed = gather.write(gather.file_in(data_folder), work)
    if not result.changed:
        result.skip("candidate %d" % candidate_id, NOT_PENDING)
    return result


def _started(conn, gathering_id, keyed, shown, cursor):
    """The source `keyed` added to the gathering, or started over, from `cursor` (what it is told to fetch), its sender
    the connection `shown`'s, in the caller's write: its cursor, waiting."""
    source, account_id, place = keyed
    contributor = store.contributor_of(conn, gathering_id, source, account_id, shown["for_name"] or shown["account_name"],
                                       shown["for_person_id"], _now())
    store.switch_on(conn, gathering_id, source)
    kept = store.from_start(dict(cursor, contributor=contributor))
    store.put_source(conn, gathering_id, source, account_id, kept, _now(), place)
    return kept


def add_source(library, data_folder, gathering_id, source, account_id=0, where=None, *, asker):
    """Add the admin `asker`'s connection's Picker session (`where`) to the gathering as its google_picker source, or start it over (a
    OneDrive source starts on its card's one press instead: added_source); or an iCloud shared album by its pasted
    link (`where`: _album_added). Its sender made; the Source shown, waiting:
    its fetch is its own press's (/api/gather/fetch). Started over while its fetch runs, the run stops at its next item
    and writes nothing over the new start (its STARTED stamp: gather_review.move_source), what it took in kept; the
    session it replaces is no longer the row's from this one write, and is deleted at Google after it, best effort
    (end_session), so its tab says it ended."""
    if source == "icloud_link":
        return _album_added(library, data_folder, gathering_id, where, asker)
    gather_path = gather.file_in(data_folder)
    if source != "google_picker":
        raise Refused(NO_SOURCE)
    if not isinstance(where, str) or not where:
        raise Refused("Name the Picker session to fetch.")
    if not google_picker.is_session(where):   # it goes into Google's addresses
        raise Refused(NOT_A_SESSION)
    shown = _connection(data_folder, asker, source, account_id)

    replaced = []   # the Picker session this start replaces, ended at Google after the write

    def work(conn):
        open_row(conn, library, gathering_id)
        now = store.source(conn, gathering_id, source, account_id)
        if now is not None and now.get("session") not in (None, where):
            replaced.append(now["session"])
        kept = _started(conn, gathering_id, (source, account_id, ""), shown, {"session": where})
        return _source_shown(source, account_id, dict(kept, updated_at=_now()))
    shown = gather.write(gather_path, work)
    for session in replaced:   # its open tab then says the session ended; nothing reads it again
        end_session(data_folder, account_id, session)
    return shown


def _album_added(library, data_folder, gathering_id, link, asker):
    """The iCloud shared album of the pasted `link` added to the gathering (icloud_link): its token taken in its one
    shape (Refused, nothing asked, for any other), the album asked once for its name (Refused, ALBUM_OFF, for a link
    that no longer opens it; Unavailable when Apple is away), then kept in one write as the source keyed by its place,
    the token's SHA-256, the token sealed under its cursor's `link` and never anywhere else; its sender the admin
    `asker`. An album the gathering has already is refused,
    ALBUM_THERE, before Apple is asked and again in the write (two pastes at once). The Source shown, waiting: its
    fetch is its own press's. Its sender, who added each of its items, is the admin `asker` by their name, THIS_PC
    when no admin is known."""
    token = icloud_link.parsed(link)
    keyed = ("icloud_link", 0, icloud_link.place_of(token))
    gather_path = gather.file_in(data_folder)

    def not_there(conn):
        open_row(conn, library, gathering_id)
        if store.source(conn, gathering_id, *keyed) is not None:
            raise Refused(ALBUM_THERE)
        return True
    if gather.read(gather_path, not_there) is None:
        raise NotFound(NO_SUCH)
    name = icloud_link.listed(token, None, None).name
    told = {"link": icloud_link.sealed(token), "folder": keyed[2], store.FOLDER_NAME: name}
    shown = {"for_name": connected_accounts.admins_named(data_folder).get(asker), "account_name": THIS_PC,
             "for_person_id": asker}

    def work(conn):
        not_there(conn)
        kept = _started(conn, gathering_id, keyed, shown, told)
        return _source_shown(keyed[0], 0, dict(kept, updated_at=_now()))
    return gather.write(gather_path, work)


def _connection(data_folder, asker, source, account_id):
    """The shown row of the admin `asker`'s connection `account_id` a `source` reads through
    (connected_accounts.connection: Refused for one not there, or another admin's)."""
    return connected_accounts.connection(data_folder, asker, account_id, SERVICE_OF[source])


def picker_session(library, data_folder, gathering_id, account_id, asker):
    """A new Google Picker session asked for with the admin `asker`'s connection `account_id`'s token and added as the gathering's
    google_picker source in the same call (add_source: a second press starts that source over with the new session):
    {"session", "picker_uri", "poll_after", "source": the Source as add_source shows it} for the page, which opens the picker in a new tab. Its fetch is Fetch's,
    once the person has picked. Refused (nothing asked of Google) for a gathering finished, a connection not there or
    of the other service; SignInAgain when the connection needs signing in again, or Google refuses its token twice
    (then marked so); Unavailable when Google does not answer. A session made and then not added (the gathering
    finished meanwhile) is deleted at Google, best effort."""
    _connection(data_folder, asker, "google_picker", account_id)
    if gather.read(gather.file_in(data_folder), lambda conn: open_row(conn, library, gathering_id)) is None:
        raise NotFound(NO_SUCH)
    status, answer = _of_the_connection(data_folder, asker, account_id, lambda: connected_accounts.asked(
        data_folder, account_id, google_picker.open_session, connected_accounts.access_token(data_folder, account_id)))
    if status == 429:
        raise Unavailable("Google asked TagPup to wait")
    if status == 403:
        raise Refused(NO_PICKER_API)
    if status != 200:
        raise Refused(NO_PICKER % status)
    made = google_picker.session_of(answer)
    if made is None:
        if isinstance((answer or {}).get("id"), str) and answer["id"]:   # made, but not one to offer: not left there
            end_session(data_folder, account_id, answer["id"])
        raise Unavailable(NO_SESSION)
    session, picker_uri, poll_after = made
    try:
        shown = add_source(library, data_folder, gathering_id, "google_picker", account_id, where=session, asker=asker)
    except Exception:   # not added: the session made for it is not left at Google
        end_session(data_folder, account_id, session)
        raise
    return {"session": session, "picker_uri": picker_uri, "poll_after": poll_after, "source": shown}


def _of_the_connection(data_folder, asker, account_id, work):
    """What `work()` answers, asking Google with the connection's token: SignInAgain when Google refused it twice or it
    needs signing in again (marked so), Refused when it gives none otherwise (its client not set here) or is gone."""
    try:
        return work()
    except connected_accounts.RefusedTwice:
        raise SignInAgain(_SIGN_IN_AGAIN) from None
    except NotFound:
        raise Refused(connected_accounts.NOT_CONNECTED) from None
    except connected_accounts.NotUsable as why:
        if connected_accounts.connection(data_folder, asker, account_id,
                                         connected_accounts.GOOGLE)["status"] == gather.NEEDS_SIGN_IN:
            raise SignInAgain(_SIGN_IN_AGAIN) from None
        raise Refused(str(why)) from None


def end_session(data_folder, account_id, session):
    """The Picker session `session` deleted at Google, best effort: what happened is said in the log only (one left
    there runs out by itself). True when Google said it was deleted."""
    try:
        status, _answer = google_picker.end_session(session, connected_accounts.access_token(data_folder, account_id))
    except Exception as e:   # best effort: whatever stops it is the log's, never the caller's
        logger.info("A Picker session was not deleted at Google: %s", type(e).__name__)
        return False
    if status not in (200, 204):
        logger.info("A Picker session was not deleted at Google: it answered %d", status)
    return status in (200, 204)


def source_key(source, account_id=0, folder=""):
    """(source, account_id, place), a source's key as store.sources keys it, from what a request names: a OneDrive
    source by its `folder` too ("" or None its Camera Roll by date), an album by its place (`folder`, as the reply
    gives it; Refused, NO_ALBUM, for anything else). Refused for a source that is not fetched."""
    if source not in PICKS:
        raise Refused(NO_SOURCE)
    if source == "icloud_link":
        if not isinstance(folder, str) or not icloud_link.PLACE.fullmatch(folder):
            raise Refused(NO_ALBUM)
        return source, account_id, folder
    return source, account_id, onedrive.checked(folder if folder is not None else "") if source == "onedrive" else ""


NO_SUCH_SOURCE = "That source is not one of this gathering's any more."


def added_source(library, data_folder, gathering_id, source, account_id=0, folder="", again=False, *, asker):
    """(The key (source_key) of a source added to the gathering, which a press names (its Fetch), and whether a press
    fetches it now: store.to_fetch, False for a done one). A OneDrive source is its connection's one folder's
    (connected_accounts.choose_folder), whatever `folder` a request names. `again`, the owner's own press (never the
    page's asking): the OneDrive card's one verb, Bring in new photos, adds its source in this one write when the
    gathering has none, or starts a done one over (store.runs_again), its window the gathering's when its run begins;
    a second such press finds it started, not done, and queues behind it: one run. NotFound for a gathering not there or
    of another library, or a source not added to it; Refused for an ended one pressed `again`, a connection not the
    admin `asker`'s (not there, removed, another admin's: the fetch is never asked), of another service, or a OneDrive
    one whose folder is still to choose."""
    shown = _connection(data_folder, asker, source, account_id) if source in SERVICE_OF else None
    scans = shown if source == "onedrive" else None
    if scans is not None and scans["folder"] is None:
        raise Refused(CHOOSE_FOLDER)
    keyed = source_key(source, account_id, scans["folder"] if scans is not None else folder)

    def work(conn):
        (open_row if again else owned)(conn, library, gathering_id)
        cursor = store.source(conn, gathering_id, *keyed)
        if again and cursor is None and scans is not None:   # the card's first press: its folder over the dates
            _started(conn, gathering_id, keyed, scans, {"folder": keyed[2], store.FOLDER_NAME: scans["folder_name"]})
            return True
        if again and store.runs_again(source, cursor):
            store.put_source(conn, gathering_id, *keyed[:2], store.from_start(cursor), _now(), keyed[2])
            return True
        return None if cursor is None else store.to_fetch(cursor)
    gather_path = gather.file_in(data_folder)
    to_fetch = gather.write(gather_path, work) if again else gather.read(gather_path, work)
    if to_fetch is None:
        raise NotFound(NO_SUCH_SOURCE)
    return keyed, to_fetch


def remove_source(library, data_folder, gathering_id, source, account_id, folder=""):
    """The source taken off the gathering (its fetch stops after its item): how many were (0 or 1). A OneDrive source
    is named by its `folder` too ("" its Camera Roll by date)."""
    _source, _account, place = source_key(source, account_id, folder)

    def work(conn):
        owned(conn, library, gathering_id)
        return store.remove_source(conn, gathering_id, source, account_id, place)
    return gather.write(gather.file_in(data_folder), work)
