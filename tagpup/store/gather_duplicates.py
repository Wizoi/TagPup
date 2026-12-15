"""The reads and writes of an event gathering's duplicate check (tagpup.services.gather_duplicates, which holds the rule;
docs/plans/event-gathering.md, F3): over the gather file's candidates and provenance (tagpup.store.gather); its read
of a library is photo_fingerprints.taken_with. Each lookup is by an index (EXPLAIN QUERY PLAN, 2026-12-15):
candidates_by_remote_id, candidates_by_hash, candidates_queue, candidates_by_duplicate, candidates_by_stack and
provenance_by_photo."""
import collections

from tagpup.store import gather

#: A candidate as the duplicate check reads it, with its gathering's library (its file key).
Candidate = collections.namedtuple(
    "Candidate", "id gathering_id library contributor_id source remote_id original_name held_name size width height "
                 "taken_at status duplicate_of duplicate_of_photo_id stack tags caption imported_library "
                 "imported_photo_id created_at")
#: One sender of a kept candidate or of its duplicate: a provenance row's own columns.
CopySender = collections.namedtuple("CopySender",
                                    "candidate_id contributor_id source remote_id original_name received_at")
#: The signature a settle keeps of a held file that did not decode: settled, no picture, never decoded again.
NO_PICTURE = b""

_CANDIDATE = ("SELECT c.id, c.gathering_id, g.library, c.contributor_id, c.source, c.remote_id, c.original_name,"
              " c.held_name, c.size, c.width, c.height, c.taken_at, c.status, c.duplicate_of, c.duplicate_of_photo_id,"
              " c.stack, c.tags, c.caption, c.imported_library, c.imported_photo_id, c.created_at"
              " FROM candidates c JOIN gatherings g ON g.id = c.gathering_id")

_STATUSES = (gather.PENDING, gather.APPROVED, gather.REJECTED, gather.IMPORTED, gather.DUPLICATE)


def seen(cur, library, source, account_id, remote_id):
    """The first candidate of a gathering of `library` that `source` sent as `remote_id` through the connection
    `account_id` (0: none), or None."""
    row = cur.execute("SELECT c.id FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
                      " WHERE c.source = ? AND c.account_id = ? AND c.remote_id = ? AND g.library = ?"
                      " ORDER BY c.id LIMIT 1", (source, account_id, remote_id, library)).fetchone()
    return row[0] if row else None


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
    """The first candidate added before `candidate_id`, of a gathering of `library`, of the same SHA-256, or None."""
    row = cur.execute("SELECT c.id FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
                      " WHERE c.sha256 = (SELECT sha256 FROM candidates WHERE id = ?) AND c.id < ? AND g.library = ?"
                      " ORDER BY c.id LIMIT 1", (candidate_id, candidate_id, library)).fetchone()
    return row[0] if row else None


def taken_between(cur, gathering_id, start, end, before_id):
    """[(id, held name, width, height, signature)] of the photos of `gathering_id` added before `before_id` and taken
    from `start` to `end` (UTC instants, as taken_at), in any status, as they came; the signature None when no settle
    kept one yet, NO_PICTURE when its file did not decode. A clip is never a near match: none is read."""
    return cur.execute("SELECT id, held_name, width, height, signature FROM candidates WHERE gathering_id = ?"
                       " AND status IN (?, ?, ?, ?, ?) AND taken_at BETWEEN ? AND ? AND id < ? AND kind = 'photo'"
                       " ORDER BY id",
                       (gathering_id,) + _STATUSES + (start, end, before_id)).fetchall()


def keep_picture(conn, candidate_id, width, height, signature, fingerprint):
    """Keep the candidate's decoded picture: its upright size, its signature (NO_PICTURE: its file did not decode)
    and its fingerprint's hash, so a later arrival reads them instead of decoding its held file again."""
    conn.execute("UPDATE candidates SET width = ?, height = ?, signature = ?, fingerprint = ? WHERE id = ?",
                 (width, height, signature, fingerprint, candidate_id))


def document_credited(cur, candidate_id):
    """The DocumentID the provenance row of `candidate_id`'s sender holds (None: none, or no row)."""
    row = cur.execute("SELECT document_id FROM provenance WHERE candidate_id = ? LIMIT 1", (candidate_id,)).fetchone()
    return row[0] if row else None


def document_of(cur, library, photo_id):
    """The DocumentID a provenance row of the photo `photo_id` of `library` holds, or None."""
    row = cur.execute("SELECT document_id FROM provenance WHERE library = ? AND photo_id = ? AND document_id IS NOT NULL"
                      " LIMIT 1", (library, photo_id)).fetchone()
    return row[0] if row else None


def mark_in_library(conn, candidate_id, photo_id):
    """Mark the pending candidate `candidate_id` a duplicate of the library's photo `photo_id`. Rows changed (0: it
    was not pending)."""
    return conn.execute("UPDATE candidates SET status = ?, duplicate_of_photo_id = ? WHERE id = ? AND status = ?",
                        (gather.DUPLICATE, photo_id, candidate_id, gather.PENDING)).rowcount


def give_review(conn, candidate_id, status, tags, caption):
    """The candidate `candidate_id` takes `status` and the owner's `tags` and `caption` (a stack's kept one, the
    review of its stack)."""
    conn.execute("UPDATE candidates SET status = ?, tags = ?, caption = ? WHERE id = ?",
                 (status, tags, caption, candidate_id))


def restack(conn, candidate_ids, top_id):
    """The candidates `candidate_ids` take the stack `top_id` (the id of its larger original)."""
    conn.execute("UPDATE candidates SET stack = ? WHERE id IN (%s)" % ", ".join("?" * len(candidate_ids)),
                 (top_id,) + tuple(candidate_ids))


def mark_duplicate(conn, candidate_id, kept_id):
    """Mark the candidate `candidate_id` a duplicate of `kept_id`, and its own duplicates duplicates of `kept_id`: a
    duplicate names its stack's kept one, never another duplicate."""
    conn.execute("UPDATE candidates SET duplicate_of = ? WHERE duplicate_of = ?", (kept_id, candidate_id))
    conn.execute("UPDATE candidates SET status = ?, duplicate_of = ? WHERE id = ?",
                 (gather.DUPLICATE, kept_id, candidate_id))


def credit(conn, library, photo_id, document_id, sender):
    """Add the Candidate `sender`'s sender to the provenance of the photo `photo_id` of `library`, not as its
    photographer, once a contributor. 1 when added, 0 when they were there."""
    if conn.execute("SELECT 1 FROM provenance WHERE library = ? AND photo_id = ? AND contributor_id = ?",
                    (library, photo_id, sender.contributor_id)).fetchone():
        return 0
    conn.execute("INSERT INTO provenance (library, photo_id, document_id, gathering_id, contributor_id, candidate_id,"
                 " source, remote_id, original_name, received_at, photographer) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
                 (library, photo_id, document_id, sender.gathering_id, sender.contributor_id, sender.id, sender.source,
                  sender.remote_id, sender.original_name, sender.created_at))
    return 1


def copies(cur, kept_id):
    """[CopySender] of the candidate `kept_id`, then of each of its duplicates, as they came."""
    rows = cur.execute("SELECT id, contributor_id, source, remote_id, original_name, created_at FROM candidates"
                       " WHERE id = ? UNION ALL SELECT id, contributor_id, source, remote_id, original_name, created_at"
                       " FROM candidates WHERE duplicate_of = ?", (kept_id, kept_id)).fetchall()
    return [CopySender(*row) for row in sorted(rows, key=lambda row: (row[0] != kept_id, row[0]))]

