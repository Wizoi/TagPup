"""A library's event gatherings as the routes ask for them (docs/plans/event-gathering.md, F5; docs/SPEC_TAGPUP_GUI.md,
`/api/gather`): made, listed, read, their review queue, the owner's approve and reject (through gather.set_status, the
one status writer), a pending candidate's tags, title and caption, and their sources added and removed
(tagpup.store.gather_review). The fetch is
tagpup.services.gather_fetch's, run by the job; the import gather_import's; the suggested folders gather_clusters'.

Reads raise NotFound for a gathering not there or of another library (the same answer); a request not one that is made
raises Refused with its sentence. A folder is named by its path and kept in its row form (store.roots.to_row).
"""
import datetime
import json
import os

from tagpup.core import dates, paths, validation
from tagpup.core.result import Conflict, NotFound, Refused, Result, Unavailable
from tagpup.files import shares
from tagpup.services import connected_accounts, gather_import
from tagpup.store import db, folders, gather
from tagpup.store import gather_review as store
from tagpup.store import roots as store_roots

NO_SUCH = "That gathering is not there any more."
NOT_HELD = "The folder is not one of the library's: add it to the library first."
NO_WINDOW = "A gathering's window is two times, its start before its end."
NO_ZONE = "That time zone is not one this PC knows."
NO_SOURCE = "A gathering's sources are some of: %s." % ", ".join(gather.SOURCES)
NO_STATUS = "A candidate is approved, rejected or pending."
NO_CONNECTION = "That connection is not there: add the account again under Connected accounts."
WRONG_SERVICE = "That connection is not one of %s."
NAME_IT = "Say whose Takeout this is: their name is its sender's."
NO_PART = "A Takeout part is not there: %s"
FETCHING_NOW = "This source is being fetched now: remove it or wait for it to finish first."
PICKS = {"google_picker": "session", "onedrive": "folder"}
NOT_PENDING = "Only a pending candidate's tags, title and caption change: move it back to pending first."
#: The service of the connection each source reads through.
SERVICE_OF = {"google_picker": connected_accounts.GOOGLE, "onedrive": connected_accounts.MICROSOFT}


def gather_path(data_folder):
    """The gather file of the home whose data folder is `data_folder`."""
    return gather.file_in(data_folder)


def _now():
    return gather_import.now()


def _library_conn(library):
    return db.connect(db.readonly_uri(library.path), uri=True)


def _folder_row(library, folder):
    """The folder `folder` (a path) in its row form; Refused when the library does not hold it or it is not there."""
    state = shares.folder_state(folder)
    if state == "gone":
        raise Refused(NOT_HELD)
    if state != "there":
        raise Unavailable(shares.folder_refusal(folder, state).refused)
    conn = _library_conn(library)
    try:
        if not folders.holds(conn, paths.stored(folder)):
            raise Refused(NOT_HELD)
        return store_roots.to_row(conn, folder)
    finally:
        conn.close()


def _shown(library, gather_path, row, conn, rows_to_paths):
    gathering_id, _library, folder, start, end, zone, created_at = row
    path = rows_to_paths(folder) if folder is not None else None
    return {"id": gathering_id, "folder": path, "folder_name": os.path.basename(path) if path else None,
            "window_start": start, "window_end": end, "zone": zone, "sources": store.switched_on(conn, gathering_id),
            "counts": store.counts(conn, gathering_id), "created_at": created_at}


def _paths_of(library):
    conn = _library_conn(library)
    try:
        roots = store_roots.roots_for(conn)
    finally:
        conn.close()
    return lambda value: paths.from_row(value, roots)


def create(library, data_folder, folder, window_start, window_end, zone, sources, created_by):
    """A new gathering of `folder` (a path; None: a backfill's): its shown dict."""
    if not all(isinstance(at, str) and _instant(at) for at in (window_start, window_end)) or window_start > window_end:
        raise Refused(NO_WINDOW)
    try:
        dates.zone_named(zone if isinstance(zone, str) else "")
    except ValueError:
        raise Refused(NO_ZONE) from None
    if not isinstance(sources, list) or any(source not in gather.SOURCES for source in sources):
        raise Refused(NO_SOURCE)
    row_folder = _folder_row(library, folder) if folder else None
    gather_path = gather.file_in(data_folder)
    to_paths = _paths_of(library)

    def work(conn):
        gathering_id = gather.add_gathering(conn, library.file_key, row_folder, window_start, window_end, zone,
                                            sorted(set(sources)), created_by or 0, _now())
        return _shown(library, gather_path, store.gathering(conn, gathering_id), conn, to_paths)
    return gather.write(gather_path, work)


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


def _owned(conn, library, gathering_id):
    row = store.gathering(conn, gathering_id) if isinstance(gathering_id, int) else None
    if row is None or row[1] != library.file_key:
        raise NotFound(NO_SUCH)
    return row


def one(library, data_folder, gathering_id):
    """The shown dict of the gathering with its `contributors` and `added` sources."""
    gather_path = gather.file_in(data_folder)
    to_paths = _paths_of(library)

    def work(conn):
        shown = _shown(library, gather_path, _owned(conn, library, gathering_id), conn, to_paths)
        shown["contributors"] = [dict(zip(("id", "display_name", "person_id", "source", "account_id"), row))
                                 for row in store.contributors(conn, gathering_id)]
        shown["added"] = [_source_shown(source, account_id, cursor)
                          for (source, account_id), cursor in store.sources(conn, gathering_id).items()]
        return shown
    found = gather.read(gather_path, work)
    if found is None:
        raise NotFound(NO_SUCH)
    return found


def _source_shown(source, account_id, cursor):
    return {"source": source, "account_id": account_id, "state": cursor.get("state", store.WAITING),
            "said": cursor.get("said"), "fetched": cursor.get("fetched", 0), "seen": cursor.get("seen", 0),
            "failed": cursor.get("failed", 0), "updated_at": cursor.get("updated_at")}


def candidates(library, data_folder, gathering_id, status=None, stack=None, out_of_window=None, contributor=None,
               offset=0, limit=200):
    """(total, [Candidate dict]) of the gathering's queue as filtered (store.candidates)."""
    if status is not None and status not in (gather.PENDING, gather.APPROVED, gather.REJECTED, gather.IMPORTED,
                                             gather.DUPLICATE):
        raise Refused("A candidate's status is one of pending, approved, rejected, imported, duplicate.")

    def work(conn):
        _owned(conn, library, gathering_id)
        return store.candidates(conn, gathering_id, status, stack, out_of_window, contributor, offset, limit)
    found = gather.read(gather.file_in(data_folder), work)
    if found is None:
        raise NotFound(NO_SUCH)
    total, rows = found
    shown = []
    for row in rows:
        each = dict(zip(store.CANDIDATE_KEYS, row))
        each.update(out_of_window=bool(each["out_of_window"]), compressed=bool(each["compressed"]),
                    tags=json.loads(each["tags"]) if each["tags"] else [])
        shown.append(each)
    return total, shown


def decide(library, data_folder, gathering_id, candidate_ids, status):
    """Move each of `candidate_ids` to `status` (approved, rejected, pending) through gather.set_status; an imported one,
    or one whose import has begun, is left. A Result: `changed`, details `unchanged` [ids], `released` held files."""
    if status not in (gather.APPROVED, gather.REJECTED, gather.PENDING):
        raise Refused(NO_STATUS)
    if not isinstance(candidate_ids, list) or not all(isinstance(each, int) for each in candidate_ids):
        raise Refused("Name the candidates by their ids.")
    gather_path = gather.file_in(data_folder)
    result = Result(attempted=len(candidate_ids))

    def work(conn):
        _owned(conn, library, gathering_id)
        moved = []
        found = store.statuses(conn, gathering_id, candidate_ids) if candidate_ids else {}
        for candidate_id in candidate_ids:
            now = found.get(candidate_id)
            if now is None or now[0] == gather.IMPORTED or now[0] == status:
                continue
            if gather.set_status(conn, candidate_id, status):
                moved.append(candidate_id)
        return moved
    moved = gather.write(gather_path, work)
    result.changed = len(moved)
    released = gather_import.release(gather_path, moved) if status == gather.REJECTED and moved else 0
    result.details.update(unchanged=[each for each in candidate_ids if each not in moved], released=released)
    return result


def describe(library, data_folder, gathering_id, candidate_id, tags, title, caption):
    """Give the pending candidate `candidate_id` the owner's `tags` (full tag paths), `title` and `caption`, each checked
    as the import checks them (validation). A Result: `changed` 0 or 1; nothing changed, said, for one not pending."""
    if not isinstance(candidate_id, int) or isinstance(candidate_id, bool):
        raise Refused("Name the candidate by its id.")
    if not isinstance(tags, list) or not all(isinstance(each, str) for each in tags):
        raise Refused("A candidate's tags are a list of full tag paths.")
    tags = list(dict.fromkeys(each.strip() for each in tags if each.strip()))
    title, caption = (validation.trim(each) if isinstance(each, str) else "" for each in (title, caption))
    problem = (validation.first_problem("tag", tags) or (validation.problem("title", title) if title else None)
               or (validation.problem("caption", caption) if caption else None))
    if problem:
        raise Refused(problem)
    result = Result(attempted=1)

    def work(conn):
        _owned(conn, library, gathering_id)
        return store.describe(conn, gathering_id, candidate_id, json.dumps(tags) if tags else None, title or None,
                              caption or None)
    result.changed = gather.write(gather.file_in(data_folder), work)
    if not result.changed:
        result.skip("candidate %d" % candidate_id, NOT_PENDING)
    return result


def add_source(library, data_folder, gathering_id, source, account_id=0, where=None, parts=None, name=None,
               fetching=lambda key: False):
    """Add `source` to the gathering, or start it over: a connection's Picker session or OneDrive folder (`where`), or a
    Takeout's `parts` sent by `name`. Its sender made; the Source shown. `fetching((gathering, source, account))` says
    whether the job is fetching it now (Conflict)."""
    gather_path = gather.file_in(data_folder)
    if source in PICKS:
        if not isinstance(where, str) or not where:
            raise Refused("Name the %s to fetch." % ("Picker session" if source == "google_picker" else "folder"))
        shown = next((row for row in connected_accounts.listed(data_folder) if row["id"] == account_id), None)
        if shown is None or shown["status"] == gather.REMOVED:
            raise Refused(NO_CONNECTION)
        if shown["service"] != SERVICE_OF[source]:
            raise Refused(WRONG_SERVICE % connected_accounts.LABELS[SERVICE_OF[source]])
        who, person_id, cursor = shown["for_name"] or shown["account_name"], shown["for_person_id"], {PICKS[source]: where}
    elif source == "takeout":
        if not isinstance(parts, list) or not parts or not all(isinstance(part, str) for part in parts):
            raise Refused(NO_PART % "name at least one")
        if not isinstance(name, str) or not name.strip():
            raise Refused(NAME_IT)
        missing = [part for part in parts if shares.there(part) is not True]
        if missing:
            raise Refused(NO_PART % os.path.basename(missing[0]))
        account_id, who, person_id, cursor = 0, name.strip(), None, {"parts": parts}
    else:
        raise Refused(NO_SOURCE)
    if fetching((gathering_id, source, account_id)):
        raise Conflict(FETCHING_NOW)

    def work(conn):
        _owned(conn, library, gathering_id)
        contributor = store.contributor_of(conn, gathering_id, source, account_id or None, who, person_id, _now())
        store.switch_on(conn, gathering_id, source)
        kept = dict(cursor, contributor=contributor, state=store.WAITING, fetched=0, seen=0, failed=0)
        store.put_source(conn, gathering_id, source, account_id, kept, _now())
        return _source_shown(source, account_id, dict(kept, updated_at=_now()))
    return gather.write(gather_path, work)


def remove_source(library, data_folder, gathering_id, source, account_id):
    """The source taken off the gathering (its fetch stops after its item): how many were (0 or 1)."""
    def work(conn):
        _owned(conn, library, gathering_id)
        return store.remove_source(conn, gathering_id, source, account_id)
    return gather.write(gather.file_in(data_folder), work)
