"""What the holding area and an import ask of the gather file (tagpup.store.gather; docs/plans/event-gathering.md, F2):
a file taken in as a candidate once, the approved candidates of a gathering, an approved one placed in its folder, and
one imported with its provenance. Each function is handed a connection of gather.read or gather.write, never opens one.

A candidate's held file is named by its content's SHA-256 (tagpup.files.holding): `held_name` is its `sha256`, so "is the
file still wanted" is asked of candidates_by_hash, by hash, in the transaction that removes it (unwanted). A file is
wanted while any candidate naming it, of a gathering not finished, is pending, approved, a duplicate (the owner may
keep a duplicate after all) or rejected (a reject is undone by moving it back to pending, which must find its file).
An imported one wants it no more; nor does a duplicate whose keeper (`duplicate_of`) is imported -- its file is let go
with the keeper's, so the review moves it no more (let_go_with_keeper) -- nor any candidate of an ended gathering
(tagpup.services.gatherings.end: finished or cancelled; neither ends one while an import of it has begun, and an
import's placing refuses an ended one): a file the end could not remove is the sweep's.

An approved candidate with `import_name` set and no `imported_photo_id` is placing: its import chose that name in its
folder and may have copied its file there, or not yet. One with `imported_photo_id` set is placed: its file is in the
folder under that photo row, its fields not yet written (or written, the end not yet recorded). The next import carries
either on from there, at that name, never placing it twice (tagpup.services.gather_import). `status` stays APPROVED
until the transaction that writes its provenance: the review sees it approved throughout.
"""
from tagpup.store import gather

#: The states in which a candidate still wants its held file: the one rule of it (unwanted).
_WANTING = (gather.PENDING, gather.APPROVED, gather.DUPLICATE, gather.REJECTED)
#: A candidate `c` that is a duplicate whose keeper is imported: its file let go with the keeper's.
_KEEPER_IMPORTED = ("(c.status = '%s' AND EXISTS (SELECT 1 FROM candidates k WHERE k.id = c.duplicate_of"
                    " AND k.status = '%s'))" % (gather.DUPLICATE, gather.IMPORTED))

#: An approved candidate as an import reads it (approved()).
_APPROVED_COLUMNS = ("id, contributor_id, source, remote_id, held_name, original_name, file_name, sha256, size, kind, tags,"
                     " title, caption, imported_library, imported_photo_id, import_name, created_at")


def finished(cursor, gathering_id):
    """Is `gathering_id` a finished gathering (its finished_at set)? False for no such gathering."""
    row = cursor.execute("SELECT NOT (" + gather.OPEN + ") FROM gatherings WHERE id = ?", (gathering_id,)).fetchone()
    return bool(row and row[0])


def taken_in(conn, gathering_id, contributor_id, sha256):
    """The id of the candidate of `gathering_id` that `contributor_id` sent with these bytes already, or None: two
    arrivals of one file from one sender are one candidate."""
    found = conn.execute("SELECT id FROM candidates WHERE sha256 = ? AND gathering_id = ? AND contributor_id = ?"
                         " ORDER BY id LIMIT 1", (sha256, gathering_id, contributor_id)).fetchone()
    return found[0] if found else None


def add_received(conn, gathering_id, contributor_id, source, held_name, sha256, size, kind, original_name, file_name,
                 at, remote_id=None, account_id=0, taken_at=None, late=False, added_by=None):
    """A candidate of a file taken in (gather.add_candidate) with the name it was sent under and the name it is imported
    under, `late` for a guest's file taken past its drop link's closing instant, `added_by` the contributor who added it
    when its service names another as its sender (None: none). Its id; the sqlite3.IntegrityError of a remote id the
    gathering has from that source and account already."""
    candidate_id = gather.add_candidate(conn, gathering_id, contributor_id, source, held_name, sha256, size, kind, at,
                                        remote_id=remote_id, account_id=account_id, taken_at=taken_at)
    conn.execute("UPDATE candidates SET original_name = ?, file_name = ?, late = ?, added_by = ? WHERE id = ?",
                 (original_name, file_name, int(bool(late)), added_by, candidate_id))
    return candidate_id


def approved(conn, gathering_id):
    """The gathering's approved candidates, oldest first: tuples of _APPROVED_COLUMNS."""
    return conn.execute("SELECT " + _APPROVED_COLUMNS + " FROM candidates WHERE gathering_id = ? AND status = ?"
                        " ORDER BY id", (gathering_id, gather.APPROVED)).fetchall()


def reviewed(conn, gathering_id):
    """{candidate id: (tags, title, caption)} of the gathering's approved candidates as the review left them now."""
    return {row[0]: row[1:] for row in conn.execute(
        "SELECT id, tags, title, caption FROM candidates WHERE gathering_id = ? AND status = ?",
        (gathering_id, gather.APPROVED))}


def state(conn, candidate_id):
    """(status, import_name, imported_photo_id, import_copied) of the candidate as it is now; None when there is no
    such candidate."""
    return conn.execute("SELECT status, import_name, imported_photo_id, import_copied FROM candidates WHERE id = ?",
                        (candidate_id,)).fetchone()


def placing(conn, candidate_id, name, was=None):
    """Record `name` as the name in its folder that the approved, unplaced candidate's import places it at, where its
    recorded name is still `was` (None: none yet). The name recorded now -- another import's, when it recorded one
    first -- or None when the candidate is no longer approved and unplaced: the import's first write, before any copy;
    gatherings.save asks open_row in the same write, so an end (gatherings.end, refused once a name is recorded) and an
    import are ordered by the gather file's write lock, and nothing is copied from a file an end let go."""
    conn.execute("UPDATE candidates SET import_name = ?, import_copied = 0 WHERE id = ? AND status = ?"
                 " AND imported_photo_id IS NULL AND import_name IS ?",
                 (name, candidate_id, gather.APPROVED, was))
    found = conn.execute("SELECT import_name FROM candidates WHERE id = ? AND status = ? AND imported_photo_id IS NULL",
                         (candidate_id, gather.APPROVED)).fetchone()
    return found[0] if found else None


def copied(conn, candidate_id, name):
    """Record that the candidate's import renamed its copy into place at its recorded `name`: a file there is its own,
    whatever it holds, until its first row is recorded (placed, unplaced: the mark cleared)."""
    conn.execute("UPDATE candidates SET import_copied = 1 WHERE id = ? AND import_name = ?", (candidate_id, name))


def placed(conn, candidate_id, library, photo_id, was=None):
    """Record that the approved candidate's file is in its folder as the photo `photo_id` of `library`, where it was
    recorded placed as `was` (None: not placed; a photo id: placed again, its file gone). False when it is not
    approved, or another import recorded it placed meanwhile."""
    return conn.execute("UPDATE candidates SET imported_library = ?, imported_photo_id = ?, import_copied = 0"
                        " WHERE id = ? AND status = ? AND imported_photo_id IS ?",
                        (library, photo_id, candidate_id, gather.APPROVED, was)).rowcount == 1


def unplaced(conn, candidate_id):
    """Forget the photo row an approved candidate was placed as: the row is gone, so its import places it again at its
    recorded name (import_name, kept)."""
    conn.execute("UPDATE candidates SET imported_library = NULL, imported_photo_id = NULL, import_copied = 0"
                 " WHERE id = ? AND status = ?",
                 (candidate_id, gather.APPROVED))


def imported(conn, candidate_id, at):
    """Mark the placed candidate imported: (library, photo id) of the photo it became, whose provenance the caller
    writes in this transaction (gather_duplicates.credit_import). None, and nothing changed, when it is not an approved
    one placed (another import ended it first)."""
    row = conn.execute("SELECT imported_library, imported_photo_id FROM candidates WHERE id = ? AND status = ?"
                       " AND imported_photo_id IS NOT NULL", (candidate_id, gather.APPROVED)).fetchone()
    if row is None:
        return None
    gather.set_status(conn, candidate_id, gather.IMPORTED, by_import=True)
    return tuple(row)


def provenance_of(conn, library, photo_id):
    """[(contributor_id, source, original_name, photographer)] of the photo, its photographer first."""
    return conn.execute("SELECT contributor_id, source, original_name, photographer FROM provenance"
                        " WHERE library = ? AND photo_id = ? ORDER BY photographer DESC, id", (library, photo_id)).fetchall()


def wanted_by(conn, held_names):
    """{held name: [(gathering id, its library's file key)]} of the names among `held_names` a candidate wants (the
    module), each gathering once however many of its senders sent the file, by id; a name no candidate wants is not
    there (unwanted)."""
    names = sorted(set(held_names))
    if not names:
        return {}
    wanting = {}
    for name, gathering_id, library in conn.execute(
            "SELECT DISTINCT c.sha256, g.id, g.library FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
            " WHERE c.sha256 IN (%s) AND c.status IN (%s) AND g.%s AND NOT %s ORDER BY c.sha256, g.id"
            % (",".join("?" * len(names)), ",".join("?" * len(_WANTING)), gather.OPEN, _KEEPER_IMPORTED),
            names + list(_WANTING)):
        wanting.setdefault(name, []).append((gathering_id, library))
    return wanting


def unwanted(conn, held_names):
    """The names among `held_names` that no candidate wants any more, as the gather file holds them now (the module): the
    held files to remove. Asked in the transaction that removes them, never of ids read before it."""
    wanted = wanted_by(conn, held_names)
    return [name for name in sorted(set(held_names)) if name not in wanted]


def let_go_with_keeper(conn, candidate_ids):
    """The ids among `candidate_ids` of duplicates whose keeper is imported: their files are let go (unwanted), so the
    review does not move them."""
    ids = list(candidate_ids)
    if not ids:
        return set()
    return {row[0] for row in conn.execute("SELECT c.id FROM candidates c WHERE c.id IN (%s) AND %s"
                                           % (",".join("?" * len(ids)), _KEEPER_IMPORTED), ids)}


def sizes_of(conn, held_names):
    """{held name: its size in bytes} of `held_names`."""
    names = list(held_names)
    if not names:
        return {}
    return dict(conn.execute("SELECT sha256, MAX(size) FROM candidates WHERE sha256 IN (%s) GROUP BY sha256"
                             % ",".join("?" * len(names)), names).fetchall())


def duplicates_of(conn, candidate_id):
    """[(id, held_name)] of the candidates found duplicates of `candidate_id` (its stack)."""
    return conn.execute("SELECT id, held_name FROM candidates WHERE duplicate_of = ? AND status = ?",
                        (candidate_id, gather.DUPLICATE)).fetchall()

