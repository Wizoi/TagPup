"""What the gathering routes and the fetch job ask of the gather file (tagpup.store.gather; docs/plans/event-gathering.md,
F5): the gatherings of a library, one with its senders and sources, its review queue by filter, and each source's
cursor. Each function is handed a connection of gather.read or gather.write, never opens one.

A source added to a gathering is its row of `source_cursors`, by source and gathering, the connection it reads
through and its place (a OneDrive folder's reference; "" its Camera Roll by date and every other's): its `cursor` a JSON object of where it goes on from (a Picker session and the page under way, a
OneDrive folder and its next link), its sender (`contributor`), its state and counts. Removing the
source deletes the row; the fetch reads the row before each item, so one removed stops there.
"""
import json
import secrets

from tagpup.store import gather

#: A source's states (the contract's Source.state).
WAITING, FETCHING, DONE, STOPPED = "waiting", "fetching", "done", "stopped"

#: A gathering's row: its event folder (gather.EVENT_FOLDER) last, the one answer to "a gathering of a folder, made or
#: planned, or a backfill's" its readers ask.
_GATHERING = ("id, library, folder, window_start, window_end, zone, created_at, finished_at, cancelled_at, planned, "
              + gather.EVENT_FOLDER)
#: The cursor key of a OneDrive source's folder name and of an album's name as Apple gave it: written by the service
#: (tagpup.services.gatherings) and read by _CANDIDATE for a candidate's album, both through this one spelling.
FOLDER_NAME = "folder_name"
#: What ends an album item's place in its remote id (album_item): `<place>:<photoGuid>`.
_PLACE_ENDS = ":"
#: A candidate's album (an icloud_link candidate's): its source row by the place its remote id leads with
#: (album_item), read for the album's name as Apple gave it; none once the album is removed from the gathering, as
#: Remove deletes the row.
_ALBUM = ("LEFT JOIN source_cursors s ON c.source = 'icloud_link' AND s.source = c.source AND s.gathering_id ="
          " c.gathering_id AND s.account_id = c.account_id"
          " AND s.place = substr(c.remote_id, 1, instr(c.remote_id, '%s') - 1)" % _PLACE_ENDS)
#: What a candidate's row is read from: its gathering, its sender (k), who added it (a: candidates.added_by) and its album.
_JOINED = (" FROM candidates c JOIN gatherings g ON g.id = c.gathering_id JOIN contributors k ON k.id = c.contributor_id"
           " LEFT JOIN contributors a ON a.id = c.added_by " + _ALBUM)
_CANDIDATE = ("c.id, c.contributor_id, k.display_name, c.source, c.original_name, c.kind, c.size, c.width, c.height,"
              " c.taken_at, COALESCE(%s, 0), c.status, c.stack, c.duplicate_of, c.duplicate_of_photo_id, c.compressed,"
              " c.tags, c.title, c.caption, c.imported_photo_id, c.late, c.added_by, a.display_name,"
              " json_extract(s.cursor, '$.%s')" % (gather._OUT_OF_WINDOW, FOLDER_NAME))
#: A candidate's fields: `added_by_id` and `added_by` the contributor who added an item its service credits to another
#: (the admin who pasted an album's link) and their name, both None for every other; `album` its album's name.
CANDIDATE_KEYS = ("id", "contributor_id", "contributor", "source", "original_name", "kind", "size", "width", "height",
                  "taken_at", "out_of_window", "status", "stack", "duplicate_of", "duplicate_of_photo_id", "compressed",
                  "tags", "title", "caption", "imported_photo_id", "late", "added_by_id", "added_by", "album")
#: A candidate the owner's review may still describe: pending, or approved and its import has not copied or placed it
#: (gather._NOT_COPIED, the rule set_status keeps). The one spelling: describe's refusal and a card's `describable`.
_DESCRIBABLE = "(status IN ('%s', '%s') AND %s)" % (gather.PENDING, gather.APPROVED, gather._NOT_COPIED)
#: A card's tuple (cards_of): CANDIDATE_KEYS and whether describe would take it.
CARD_KEYS = CANDIDATE_KEYS + ("describable",)
#: The fields describe sets, each only when it is given.
DESCRIBED = ("tags", "title", "caption")


def gatherings(conn, library, folder=None):
    """[(id, library, folder, window_start, window_end, zone, created_at, finished_at, cancelled_at, planned,
    event folder)] of `library`'s gatherings, newest first;
    of the folder `folder` (row form) only, when given."""
    if folder is None:
        return conn.execute("SELECT " + _GATHERING + " FROM gatherings WHERE library = ? ORDER BY id DESC",
                            (library,)).fetchall()
    return conn.execute("SELECT " + _GATHERING + " FROM gatherings WHERE library = ? AND folder = ? ORDER BY id DESC",
                        (library, folder)).fetchall()


def gathering(conn, gathering_id):
    """The gathering's row as `gatherings` gives it, or None."""
    return conn.execute("SELECT " + _GATHERING + " FROM gatherings WHERE id = ?", (gathering_id,)).fetchone()


def switched_on(conn, gathering_id):
    return [row[0] for row in conn.execute("SELECT source FROM gathering_sources WHERE gathering_id = ? ORDER BY source",
                                           (gathering_id,))]


def switch_on(conn, gathering_id, source):
    conn.execute("INSERT OR IGNORE INTO gathering_sources (gathering_id, source) VALUES (?, ?)", (gathering_id, source))


def counts(conn, gathering_id):
    """{status: how many} of the gathering's candidates, every status named."""
    found = dict.fromkeys((gather.PENDING, gather.APPROVED, gather.REJECTED, gather.IMPORTED, gather.DUPLICATE), 0)
    found.update(conn.execute("SELECT status, COUNT(*) FROM candidates WHERE gathering_id = ? GROUP BY status",
                              (gathering_id,)).fetchall())
    return found


def held_names(conn, gathering_id):
    """The held names of the gathering's candidates not imported: what its end lets go of, those still wanted
    (gather_imports.unwanted) kept."""
    return [name for name, in conn.execute(
        "SELECT DISTINCT held_name FROM candidates WHERE gathering_id = ? AND status != ?",
        (gathering_id, gather.IMPORTED))]


def saving(conn, gathering_id):
    """How many of the gathering's approved candidates an import has begun: its name in the folder recorded
    (gather_imports.placing, its first write, before any copy) or placed, not yet imported. A Cancel waits for them."""
    return conn.execute("SELECT COUNT(*) FROM candidates WHERE gathering_id = ? AND status = ?"
                        " AND (import_name IS NOT NULL OR imported_photo_id IS NOT NULL)",
                        (gathering_id, gather.APPROVED)).fetchone()[0]


#: How a gathering ended (finish, how_ended).
FINISHED, CANCELLED = "finished", "cancelled"


def finish(conn, gathering_id, at, cancelled=False):
    """End the gathering at `at`: finished_at, and cancelled_at too when `cancelled`, the one write of either. True, or
    False when it was ended already."""
    return conn.execute("UPDATE gatherings SET finished_at = ?, cancelled_at = ?, updated_at = ? WHERE id = ? AND "
                        + gather.OPEN, (at, at if cancelled else None, at, gathering_id)).rowcount == 1


def how_ended(conn, gathering_id):
    """FINISHED or CANCELLED for an ended gathering, None for an open one or none."""
    row = conn.execute("SELECT finished_at, cancelled_at FROM gatherings WHERE id = ?", (gathering_id,)).fetchone()
    if row is None or gather.is_open(row[0]):
        return None
    return CANCELLED if row[1] is not None else FINISHED


def contributors(conn, gathering_id):
    return conn.execute("SELECT id, display_name, person_id, source, account_id FROM contributors"
                        " WHERE gathering_id = ? ORDER BY id", (gathering_id,)).fetchall()


def contributor_of(conn, gathering_id, source, account_id, display_name, person_id, at):
    """The sender of `gathering_id` through `source` and the connection `account_id`, made the first time."""
    found = conn.execute("SELECT id FROM contributors WHERE gathering_id = ? AND source = ? AND account_id IS ?"
                         " AND display_name = ? ORDER BY id LIMIT 1",
                         (gathering_id, source, account_id, display_name)).fetchone()
    if found:
        return found[0]
    return gather.add_contributor(conn, gathering_id, display_name, source, at, person_id=person_id,
                                  account_id=account_id)


def candidates(conn, gathering_id, status=None, stack=None, out_of_window=None, contributor=None, offset=0, limit=200):
    """(total, [tuples of CANDIDATE_KEYS]) of the gathering's queue as filtered: those in the window first, each part by
    time taken (the undated first), then id."""
    where, args = ["c.gathering_id = ?"], [gathering_id]
    if status is not None:
        where.append("c.status = ?")
        args.append(status)
    if stack is not None:
        where.append("(c.stack = ? OR c.id = ?)")
        args += [stack, stack]
    if out_of_window is not None:
        where.append("COALESCE(%s, 0) = ?" % gather._OUT_OF_WINDOW)
        args.append(int(out_of_window))
    if contributor is not None:
        where.append("c.contributor_id = ?")
        args.append(contributor)
    joined = _JOINED + " WHERE " + " AND ".join(where)
    total = conn.execute("SELECT COUNT(*)" + joined, args).fetchone()[0]
    order = " ORDER BY COALESCE(%s, 0), c.taken_at, c.id LIMIT ? OFFSET ?" % gather._OUT_OF_WINDOW
    return total, conn.execute("SELECT " + _CANDIDATE + joined + order, args + [limit, offset]).fetchall()


def viewed(conn, gathering_id):
    """[(id, taken_at, kind, status, out_of_window, stack, duplicate_of_photo_id, imported_library, imported_photo_id)] of
    every candidate of the gathering, in no order: what its view in the library's grid lists and narrows by
    (tagpup.services.library_view.gathering_ids). No BLOB, no name."""
    return conn.execute(
        "SELECT c.id, c.taken_at, c.kind, c.status, COALESCE(%s, 0), c.stack, c.duplicate_of_photo_id,"
        " c.imported_library, c.imported_photo_id FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
        " WHERE c.gathering_id = ?" % gather._OUT_OF_WINDOW, (gathering_id,)).fetchall()


def cards_of(conn, gathering_id, candidate_ids):
    """[tuples of CARD_KEYS] of those of `candidate_ids` (at most a page of cards) that are the gathering's."""
    return conn.execute("SELECT " + _CANDIDATE + ", " + _DESCRIBABLE + _JOINED + " WHERE c.gathering_id = ? AND c.id IN (%s)"
                        % ",".join("?" * len(candidate_ids)), [gathering_id] + list(candidate_ids)).fetchall()


def describe(conn, gathering_id, candidate_id, fields):
    """The candidate `candidate_id` of the gathering takes the owner's `fields` -- of DESCRIBED, each given its value
    (`tags` a JSON list or None, `title` and `caption` text or None); one not given is left as it is -- while describe
    may take it (_DESCRIBABLE): the import reads them again once it has placed it (gather_import._write_and_end). Rows
    changed."""
    named = [name for name in DESCRIBED if name in fields]
    return conn.execute("UPDATE candidates SET " + ", ".join(name + " = ?" for name in named)
                        + " WHERE id = ? AND gathering_id = ? AND " + _DESCRIBABLE,
                        [fields[name] for name in named] + [candidate_id, gathering_id]).rowcount


def held_of(conn, candidate_id):
    """(library, held_name, kind, file_name) of the candidate: its gathering's library's file key, its held file's name,
    photo or video, and the name it is imported under; None when there is no such candidate."""
    return conn.execute("SELECT g.library, c.held_name, c.kind, c.file_name FROM candidates c JOIN gatherings g"
                        " ON g.id = c.gathering_id WHERE c.id = ?", (candidate_id,)).fetchone()


def statuses(conn, gathering_id, candidate_ids):
    """{candidate id: (status, import_name, imported_photo_id)} of those of `candidate_ids` that are the gathering's."""
    marks = ",".join("?" * len(candidate_ids))
    return {row[0]: row[1:] for row in conn.execute(
        "SELECT id, status, import_name, imported_photo_id FROM candidates WHERE gathering_id = ? AND id IN (%s)"
        % marks, [gathering_id] + list(candidate_ids))}


#: A candidate a settle checks (gather.CHECKED) and never checked for duplicates (a settle keeps a signature,
#: gather_duplicates.NO_PICTURE for none), gather.CHECKED after it: `unsettled`, `with_unsettled`.
_UNSETTLED = "status IN (?, ?) AND signature IS NULL"


def unsettled(conn, gathering_id):
    """[(id, held_name, kind, taken_at, compressed)] of the gathering's pending or approved candidates never checked for
    duplicates: a guest's drop not settled yet, a fetch cut off between an arrival and its check, the owner perhaps
    approving it meanwhile (its picture kept for the arrivals after it)."""
    return conn.execute("SELECT id, held_name, kind, taken_at, compressed FROM candidates WHERE gathering_id = ?"
                        " AND " + _UNSETTLED + " ORDER BY id",
                        (gathering_id,) + gather.CHECKED).fetchall()


def with_unsettled(conn, library):
    """The ids of the gatherings of `library` (a Library.file_key) not finished that hold candidates `unsettled` gives."""
    return [row[0] for row in conn.execute(
        "SELECT id FROM gatherings WHERE library = ? AND " + gather.OPEN + " AND EXISTS (SELECT 1 FROM candidates"
        " WHERE gathering_id = gatherings.id AND " + _UNSETTLED + ") ORDER BY id",
        (library,) + gather.CHECKED)]


def arrived(conn, candidate_id, taken_at, taken_from, compressed):
    """The candidate's time taken, where it was read from, and whether it is a service's compressed copy."""
    conn.execute("UPDATE candidates SET taken_at = ?, taken_from = ?, compressed = ? WHERE id = ?",
                 (taken_at, taken_from, int(bool(compressed)), candidate_id))


# ---- sources ----

#: The cursor's stamp of the start it belongs to (put_source): a fetch of an earlier start writes nothing over a later.
STARTED = "started"

def open_of_folder(conn, library, folder):
    """The id of the library's unfinished gathering of `folder` (its row form), or of one named with it as the new
    folder its first Save makes (planned), or None."""
    row = conn.execute("SELECT id FROM gatherings WHERE library = ? AND (folder = ? OR planned = ?) AND " + gather.OPEN
                       + " ORDER BY id LIMIT 1", (library, folder, folder)).fetchone()
    return row[0] if row else None


def sources(conn, gathering_id):
    """{(source, account_id, place): the cursor's dict, with `updated_at`} of the gathering's sources."""
    return {(source, account_id, place): dict(json.loads(cursor), updated_at=updated_at)
            for source, account_id, place, cursor, updated_at in conn.execute(
                "SELECT source, account_id, place, cursor, updated_at FROM source_cursors WHERE gathering_id = ?"
                " ORDER BY source, account_id, place", (gathering_id,))}


def source(conn, gathering_id, source_name, account_id, place=""):
    """The source's cursor dict, or None: not added, or removed."""
    row = conn.execute("SELECT cursor FROM source_cursors WHERE source = ? AND gathering_id = ? AND account_id = ?"
                       " AND place = ?", (source_name, gathering_id, account_id, place)).fetchone()
    return json.loads(row[0]) if row else None


def to_fetch(cursor):
    """Does a press fetch the source whose cursor is `cursor`: added and not done. A done source is fetched again only
    once it is started over: a new session or folder (put_source), or the owner's own press on a done OneDrive source
    (runs_again, in that press's write). The one rule, asked where a press is taken (gatherings.added_source), where its
    run begins (gather_fetch._Run._begin) and where a source is shown fetching (gatherings.one): none of them, nor the
    page's asking for Google's picks, presses a done source again."""
    return cursor is not None and cursor.get("state") != DONE


#: What a source's cursor says of the source itself, kept when it starts over; the rest is a run's (page, walk, said,
#: counts).
PICKS = {"google_picker": "session", "onedrive": "folder", "icloud_link": "link"}   # what a source is told to fetch
#: An album's `ctag` too: the tag its last done run listed up to (tagpup.services.gather_fetch._Run._album).
OWN = (*PICKS.values(), FOLDER_NAME, "contributor", "ctag")


def album_item(place, guid):
    """An album item's remote id, as gather_duplicates.seen keys it: its album's place and its `photoGuid`. The one
    spelling of its shape, which _ALBUM reads the place back from (tagpup.services.sources.icloud_link's place_of: a
    SHA-256 in hex, holding no _PLACE_ENDS)."""
    return place + _PLACE_ENDS + guid


def from_start(cursor):
    """`cursor`'s own keys (OWN) and none of a run's: the source listed from its start, waiting, its counts this run's."""
    return dict({key: cursor[key] for key in OWN if key in cursor}, state=WAITING, fetched=0, seen=0, failed=0)


def runs_again(source_name, cursor):
    """Does the owner's own press run the source again (DECISIONS 2026-12-18, "GATHER: A DONE SOURCE RUNS AGAIN ON THE
    OWNER'S PRESS"): a done OneDrive source, or a done iCloud shared album (its `ctag` kept: only what was added since),
    listed from its start (from_start) over the gathering's window as it is then, what it brought before skipped as
    seen (gather_duplicates.seen) and none of it changed. Not a Picker session: one fetched whole is deleted at Google,
    so its again is a new session (gatherings.picker_session)."""
    return source_name in ("onedrive", "icloud_link") and cursor is not None and not to_fetch(cursor)


def put_source(conn, gathering_id, source_name, account_id, cursor, at, place=""):
    """Add the source, or start it over, with `cursor` (a dict) and a STARTED stamp of this start's own: the cursor
    kept."""
    cursor = dict(cursor, **{STARTED: secrets.token_hex(8)})
    conn.execute("INSERT OR REPLACE INTO source_cursors (source, gathering_id, account_id, place, cursor, updated_at)"
                 " VALUES (?, ?, ?, ?, ?, ?)", (source_name, gathering_id, account_id, place, json.dumps(cursor), at))
    return cursor


def same_start(conn, gathering_id, source_name, account_id, cursor, place=""):
    """Is the source there still, as the start `cursor` was read from (its STARTED stamp)? A source removed, or removed
    and added again, is not."""
    now = source(conn, gathering_id, source_name, account_id, place)
    return now is not None and now.get(STARTED) == cursor.get(STARTED)


def move_source(conn, gathering_id, source_name, account_id, cursor, at, place=""):
    """Keep where the source goes on from: True; False, nothing written, when it was removed meanwhile or started over
    (same_start): a fetch never writes over a newer start. Asked in the caller's write transaction, so a start between
    the two never comes."""
    if not same_start(conn, gathering_id, source_name, account_id, cursor, place):
        return False
    return conn.execute("UPDATE source_cursors SET cursor = ?, updated_at = ? WHERE source = ? AND gathering_id = ?"
                        " AND account_id = ? AND place = ?", (json.dumps(cursor), at, source_name, gathering_id,
                                                              account_id, place)).rowcount == 1


def remove_source(conn, gathering_id, source_name, account_id, place=""):
    return conn.execute("DELETE FROM source_cursors WHERE source = ? AND gathering_id = ? AND account_id = ?"
                        " AND place = ?", (source_name, gathering_id, account_id, place)).rowcount
