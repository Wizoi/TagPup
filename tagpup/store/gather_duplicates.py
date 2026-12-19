"""The reads and writes of an event gathering's duplicate check (tagpup.services.gather_duplicates, which holds the rule;
docs/plans/event-gathering.md, F3): over the gather file's candidates and provenance (tagpup.store.gather); its read
of a library is photo_fingerprints.taken_with. Each lookup is by an index (EXPLAIN QUERY PLAN, 2026-12-15):
candidates_by_remote_id, candidates_by_hash, candidates_queue, candidates_by_duplicate, candidates_by_stack and
provenance_by_photo."""
import collections

from tagpup.store import gather

#: A candidate as the duplicate check reads it, with its gathering's library (its file key) and its sender's person
#: (the accounts file's people.id; None: a name typed at the drop page).
Candidate = collections.namedtuple(
    "Candidate", "id gathering_id library contributor_id person_id source remote_id original_name held_name size width "
                 "height taken_at status duplicate_of duplicate_of_photo_id stack tags caption imported_library "
                 "imported_photo_id created_at")
#: One sender of a kept candidate or of its duplicate: a provenance row's own columns, and the sender's person.
CopySender = collections.namedtuple("CopySender",
                                    "candidate_id gathering_id contributor_id source remote_id original_name received_at "
                                    "person_id")
#: The signature a settle keeps of a held file that did not decode: settled, no picture, never decoded again.
NO_PICTURE = b""

_CANDIDATE = ("SELECT c.id, c.gathering_id, g.library, c.contributor_id, p.person_id, c.source, c.remote_id,"
              " c.original_name, c.held_name, c.size, c.width, c.height, c.taken_at, c.status, c.duplicate_of,"
              " c.duplicate_of_photo_id, c.stack, c.tags, c.caption, c.imported_library, c.imported_photo_id,"
              " c.created_at FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
              " JOIN contributors p ON p.id = c.contributor_id")

#: A candidate (alias c) that reached the library: imported, or a duplicate of a library photo. Takes one parameter,
#: gather.IMPORTED.
_IN_LIBRARY = "(c.status = ? OR c.duplicate_of_photo_id IS NOT NULL)"
#: A candidate (alias c, of its gathering g) that still holds its item: one that reached the library (_IN_LIBRARY) or
#: that an open gathering holds. The one rule of both the fetch's `seen` and the same-bytes check, spelled here alone
#: (tests/test_rules_have_one_owner.py): a finished gathering's rejected, pending or other duplicate candidate is let
#: go, so its item comes again as a new candidate. Takes one parameter, gather.IMPORTED.
_HOLDS_ITS_ITEM = "(" + _IN_LIBRARY + " OR g." + gather.OPEN + ")"
#: Who holds a service's item (`seen`, `holders`): the first candidate holding it, its gathering, and whether it reached
#: the library (else the open gathering `gathering_id` holds it). One that reached the library is named before one an
#: open gathering holds.
Holder = collections.namedtuple("Holder", "candidate_id gathering_id in_library")
#: Remote ids asked in one statement by `holders`, under SQLite's limit of bound parameters.
_ASKED_AT_ONCE = 500

_STATUSES = (gather.PENDING, gather.APPROVED, gather.REJECTED, gather.IMPORTED, gather.DUPLICATE)


def seen(cur, library, source, account_id, remote_id):
    """The Holder of the item `source` sent as `remote_id` through the connection `account_id` (0: none) to a gathering
    of `library`, that a fetch must not bring again, or None: a candidate that still holds its item (_HOLDS_ITS_ITEM).
    A finished gathering's rejected, pending or duplicate candidate is let go, so its item can be fetched into a new
    gathering. Two open gatherings, of different folders, can each have brought the one remote id: the second skips it,
    the first holds it, and the Holder names it. Each call is its own read, so a gathering finishing while a fetch runs
    frees its items for the next item's call."""
    return holders(cur, library, source, account_id, [remote_id]).get(remote_id)


def holders(cur, library, source, account_id, remote_ids):
    """{remote id: Holder} of those of `remote_ids` that `seen` would skip, read in statements of _ASKED_AT_ONCE (a
    count's: the whole listing at once). By candidates_by_remote_id (EXPLAIN QUERY PLAN, 2026-12-19)."""
    found, asked = {}, list(dict.fromkeys(remote_ids))
    for at in range(0, len(asked), _ASKED_AT_ONCE):
        part = asked[at:at + _ASKED_AT_ONCE]
        rows = cur.execute("SELECT c.remote_id, c.id, c.gathering_id, " + _IN_LIBRARY + " FROM candidates c"
                           " JOIN gatherings g ON g.id = c.gathering_id WHERE c.source = ? AND c.account_id = ?"
                           " AND c.remote_id IN (%s) AND g.library = ? AND " % ", ".join("?" * len(part))
                           + _HOLDS_ITS_ITEM + " ORDER BY 4 DESC, c.id",
                           (gather.IMPORTED, source, account_id, *part, library, gather.IMPORTED)).fetchall()
        for remote_id, candidate_id, gathering_id, in_library in rows:
            found.setdefault(remote_id, Holder(candidate_id, gathering_id, bool(in_library)))
    return found


def candidate(cur, candidate_id):
    """The Candidate with id `candidate_id`, or None."""
    row = cur.execute(_CANDIDATE + " WHERE c.id = ?", (candidate_id,)).fetchone()
    return Candidate(*row) if row else None


def stacked_with(cur, candidate_ids):
    """[Candidate] of `candidate_ids` and of every stack one of them is in, by id."""
    marks = ", ".join("?" * len(candidate_ids))
    return [Candidate(*row) for row in cur.execute(
        _CANDIDATE + " WHERE c.id IN (%s) OR c.stack IN (SELECT stack FROM candidates WHERE id IN (%s)"
        " AND stack IS NOT NULL) ORDER BY c.id" % (marks, marks), tuple(candidate_ids) * 2).fetchall()]


def first_of_same_bytes(cur, candidate_id, library):
    """The first candidate added before `candidate_id`, of a gathering of `library`, of the same SHA-256, that still holds
    its item (_HOLDS_ITS_ITEM), or None."""
    row = cur.execute("SELECT c.id FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
                      " WHERE c.sha256 = (SELECT sha256 FROM candidates WHERE id = ?) AND c.id < ? AND g.library = ?"
                      " AND " + _HOLDS_ITS_ITEM + " ORDER BY c.id LIMIT 1",
                      (candidate_id, candidate_id, library, gather.IMPORTED)).fetchone()
    return row[0] if row else None


def taken_between(cur, gathering_id, start, end, before_id):
    """[(id, held name, width, height, signature, status)] of the photos of `gathering_id` added before `before_id` and taken
    from `start` to `end` (UTC instants, as taken_at), in any status, as they came; the signature None when no settle
    kept one yet, NO_PICTURE when its file did not decode. A clip is never a near match: none is read."""
    return cur.execute("SELECT id, held_name, width, height, signature, status FROM candidates WHERE gathering_id = ?"
                       " AND status IN (?, ?, ?, ?, ?) AND taken_at BETWEEN ? AND ? AND id < ? AND kind = 'photo'"
                       " ORDER BY id",
                       (gathering_id,) + _STATUSES + (start, end, before_id)).fetchall()


def keep_picture(conn, candidate_id, width, height, signature, fingerprint):
    """Keep the candidate's decoded picture: its upright size, its signature (NO_PICTURE: its file did not decode)
    and its fingerprint's hash, so a later arrival reads them instead of decoding its held file again."""
    conn.execute("UPDATE candidates SET width = ?, height = ?, signature = ?, fingerprint = ? WHERE id = ?",
                 (width, height, signature, fingerprint, candidate_id))


def mark_in_library(conn, candidate_id, photo_id):
    """Mark the candidate `candidate_id` a duplicate of the library's photo `photo_id` (its status through
    gather.set_status first: nothing written when that refuses, an approved one its import has copied). Rows changed."""
    if not gather.set_status(conn, candidate_id, gather.DUPLICATE):
        return 0
    conn.execute("UPDATE candidates SET duplicate_of_photo_id = ? WHERE id = ?", (photo_id, candidate_id))
    return 1


def give_review(conn, candidate_id, tags, caption):
    """The candidate `candidate_id` takes the owner's `tags` and `caption` (a kept one, its duplicate's review)."""
    conn.execute("UPDATE candidates SET tags = ?, caption = ? WHERE id = ?", (tags, caption, candidate_id))


def restack(conn, candidate_ids, top_id):
    """The candidates `candidate_ids` take the stack `top_id` (the id of its larger original)."""
    conn.execute("UPDATE candidates SET stack = ? WHERE id IN (%s)" % ", ".join("?" * len(candidate_ids)),
                 (top_id,) + tuple(candidate_ids))


def mark_duplicate(conn, candidate_id, kept_id):
    """Mark the candidate `candidate_id` a duplicate of `kept_id`, and its own duplicates duplicates of `kept_id`: a
    duplicate names its stack's kept one, never another duplicate. Its status through gather.set_status first: False,
    nothing written, when that refuses (an approved one its import has copied)."""
    if not gather.set_status(conn, candidate_id, gather.DUPLICATE):
        return False
    conn.execute("UPDATE candidates SET duplicate_of = ? WHERE duplicate_of = ?", (kept_id, candidate_id))
    conn.execute("UPDATE candidates SET duplicate_of = ? WHERE id = ?", (kept_id, candidate_id))
    return True


def credit(conn, library, photo_id, senders):
    """Add each of `senders` (gather_duplicates.Sender) to the provenance of the photo `photo_id` of `library`, once a
    person: by their person id, else (a name typed at the drop page) by the contributor. One there already is left,
    but for the photographer, who takes the place of their row there (a copy credited before the import ended). The
    rows added."""
    added = 0
    for sender in senders:
        there = conn.execute("SELECT v.id, v.photographer FROM provenance v JOIN contributors p ON p.id = v.contributor_id"
                             " WHERE v.library = ? AND v.photo_id = ? AND (v.contributor_id = ? OR p.person_id = ?)",
                             (library, photo_id, sender.contributor_id, sender.person_id)).fetchall()
        if there and not (sender.photographer and not any(photographer for _id, photographer in there)):
            continue
        conn.executemany("DELETE FROM provenance WHERE id = ?", [(row_id,) for row_id, _p in there])
        conn.execute("INSERT INTO provenance (library, photo_id, gathering_id, contributor_id, candidate_id, source,"
                     " remote_id, original_name, received_at, photographer) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (library, photo_id, sender.gathering_id, sender.contributor_id, sender.candidate_id,
                      sender.source, sender.remote_id, sender.original_name, sender.received_at, sender.photographer))
        added += 1
    return added


def copies(cur, kept_id):
    """[CopySender] of the candidate `kept_id`, then of each of its duplicates, as they came."""
    columns = ("c.id, c.gathering_id, c.contributor_id, c.source, c.remote_id, c.original_name, c.created_at,"
               " p.person_id"
               " FROM candidates c JOIN contributors p ON p.id = c.contributor_id")
    rows = cur.execute("SELECT %s WHERE c.id = ? UNION ALL SELECT %s WHERE c.duplicate_of = ?" % (columns, columns),
                       (kept_id, kept_id)).fetchall()
    return [CopySender(*row) for row in sorted(rows, key=lambda row: (row[0] != kept_id, row[0]))]

