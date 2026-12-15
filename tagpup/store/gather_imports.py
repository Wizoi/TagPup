"""What the holding area and an import ask of the gather file (tagpup.store.gather; docs/plans/event-gathering.md, F2):
a file taken in as a candidate once, the approved candidates of a gathering, an approved one placed in its folder, and
one imported with its provenance. Each function is handed a connection of gather.read or gather.write, never opens one.

A candidate's held file is named by its content's SHA-256 (tagpup.files.holding): `held_name` is its `sha256`, so "is the
file still wanted" is asked of candidates_by_hash. A file is wanted while any candidate naming it is pending, approved or
a duplicate (the owner may keep a duplicate after all); rejected and imported ones want it no more.

An approved candidate with `import_name` set and no `imported_photo_id` is placing: its import chose that name in its
folder and may have copied its file there, or not yet. One with `imported_photo_id` set is placed: its file is in the
folder under that photo row, its fields not yet written (or written, the end not yet recorded). The next import carries
either on from there, at that name, never placing it twice (tagpup.services.gather_import). `status` stays APPROVED
until the transaction that writes its provenance: the review sees it approved throughout.
"""
from tagpup.store import gather

#: The states in which a candidate still wants its held file.
_WANTING = (gather.PENDING, gather.APPROVED, gather.DUPLICATE)

#: An approved candidate as an import reads it (approved()).
_APPROVED_COLUMNS = ("id, contributor_id, source, remote_id, held_name, original_name, file_name, sha256, size, kind, tags,"
                     " title, caption, imported_library, imported_photo_id, import_name, created_at")


def gathering(conn, gathering_id):
    """(library, folder) of the gathering: its library's file key and its folder's row form (None for a backfill's);
    None when there is no such gathering."""
    return conn.execute("SELECT library, folder FROM gatherings WHERE id = ?", (gathering_id,)).fetchone()


def taken_in(conn, gathering_id, contributor_id, sha256):
    """The id of the candidate of `gathering_id` that `contributor_id` sent with these bytes already, or None: two
    arrivals of one file from one sender are one candidate."""
    found = conn.execute("SELECT id FROM candidates WHERE sha256 = ? AND gathering_id = ? AND contributor_id = ?"
                         " ORDER BY id LIMIT 1", (sha256, gathering_id, contributor_id)).fetchone()
    return found[0] if found else None


def add_received(conn, gathering_id, contributor_id, source, held_name, sha256, size, kind, original_name, file_name,
                 at, remote_id=None, account_id=0, taken_at=None):
    """A candidate of a file taken in (gather.add_candidate) with the name it was sent under and the name it is imported
    under. Its id; the sqlite3.IntegrityError of a remote id the gathering has from that source and account already."""
    candidate_id = gather.add_candidate(conn, gathering_id, contributor_id, source, held_name, sha256, size, kind, at,
                                        remote_id=remote_id, account_id=account_id, taken_at=taken_at)
    conn.execute("UPDATE candidates SET original_name = ?, file_name = ? WHERE id = ?",
                 (original_name, file_name, candidate_id))
    return candidate_id


def approved(conn, gathering_id):
    """The gathering's approved candidates, oldest first: tuples of _APPROVED_COLUMNS."""
    return conn.execute("SELECT " + _APPROVED_COLUMNS + " FROM candidates WHERE gathering_id = ? AND status = ?"
                        " ORDER BY id", (gathering_id, gather.APPROVED)).fetchall()


def state(conn, candidate_id):
    """(status, import_name, imported_photo_id, import_copied) of the candidate as it is now; None when there is no
    such candidate."""
    return conn.execute("SELECT status, import_name, imported_photo_id, import_copied FROM candidates WHERE id = ?",
                        (candidate_id,)).fetchone()


def placing(conn, candidate_id, name, was=None):
    """Record `name` as the name in its folder that the approved, unplaced candidate's import places it at, where its
    recorded name is still `was` (None: none yet). The name recorded now -- another import's, when it recorded one
    first -- or None when the candidate is no longer approved and unplaced."""
    conn.execute("UPDATE candidates SET import_name = ?, import_copied = 0 WHERE id = ? AND status = ?"
                 " AND imported_photo_id IS NULL AND import_name IS ?", (name, candidate_id, gather.APPROVED, was))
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
    """Mark the placed candidate imported and write its provenance: its sender the photographer, and each candidate
    found a duplicate of it a sender beside. False, and nothing written, when it is not an approved one placed (another
    import ended it first)."""
    row = conn.execute("SELECT gathering_id, contributor_id, source, remote_id, original_name, created_at,"
                       " imported_library, imported_photo_id FROM candidates WHERE id = ? AND status = ?"
                       " AND imported_photo_id IS NOT NULL", (candidate_id, gather.APPROVED)).fetchone()
    if row is None:
        return False
    gathering_id, contributor_id, source, remote_id, original_name, received_at, library, photo_id = row
    gather.set_status(conn, candidate_id, gather.IMPORTED, by_import=True)
    senders = [(contributor_id, candidate_id, source, remote_id, original_name, received_at, 1)]
    senders += [each + (0,) for each in conn.execute(
        "SELECT contributor_id, id, source, remote_id, original_name, created_at FROM candidates"
        " WHERE duplicate_of = ? AND status = ?", (candidate_id, gather.DUPLICATE))]
    conn.executemany(
        "INSERT INTO provenance (library, photo_id, gathering_id, contributor_id, candidate_id, source,"
        " remote_id, original_name, received_at, photographer) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(library, photo_id, gathering_id) + sender for sender in senders])
    return True


def provenance_of(conn, library, photo_id):
    """[(contributor_id, source, original_name, photographer)] of the photo, its photographer first."""
    return conn.execute("SELECT contributor_id, source, original_name, photographer FROM provenance"
                        " WHERE library = ? AND photo_id = ? ORDER BY photographer DESC, id", (library, photo_id)).fetchall()


def unwanted(conn, held_names, settled=()):
    """The names among `held_names` that no candidate wants any more (_WANTING), the candidates `settled` aside (a kept
    candidate's duplicates, once it is imported): the held files to remove."""
    names, settled = sorted(set(held_names)), list(settled)
    if not names:
        return []
    wanted = {name for name, in conn.execute(
        "SELECT DISTINCT sha256 FROM candidates WHERE sha256 IN (%s) AND status IN (?, ?, ?) AND id NOT IN (%s)"
        % (",".join("?" * len(names)), ",".join("?" * len(settled))), names + list(_WANTING) + settled)}
    return [name for name in names if name not in wanted]


def duplicates_of(conn, candidate_id):
    """[(id, held_name)] of the candidates found duplicates of `candidate_id` (its stack)."""
    return conn.execute("SELECT id, held_name FROM candidates WHERE duplicate_of = ? AND status = ?",
                        (candidate_id, gather.DUPLICATE)).fetchall()


def held_names_of(conn, candidate_ids):
    """The held names of the candidates `candidate_ids`."""
    ids = list(candidate_ids)
    if not ids:
        return []
    return [name for name, in conn.execute("SELECT held_name FROM candidates WHERE id IN (%s)"
                                           % ",".join("?" * len(ids)), ids)]
