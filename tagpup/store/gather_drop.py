"""What a gathering's drop link asks of the gather file (tagpup.store.gather; docs/plans/event-gathering.md, D1): the link
kept in its gathering's row -- its token as its SHA-256 alone, its passcode as a hash, the instant it closes, when it was
opened and when it was closed -- and what the admin's list counts of it. Each function is handed a connection of
gather.read or gather.write, never opens one; the rules are tagpup.services.sources.drop's.
"""
from tagpup.store import gather

#: The source a drop link's guests and files are of (one of tagpup.store.gather.SOURCES).
SOURCE = "drop"
#: A gathering whose drop link is open: made, and not closed (the owner's Close, or the gathering's end): close's and
#: open_files' one test.
_OPEN = "drop_token_hash IS NOT NULL AND drop_closed_at IS NULL"


def by_token_hash(cursor, token_hash):
    """(gathering id, passcode hash, closes at, closed at) of the gathering whose drop link's token hashes to
    `token_hash`; None for none (gatherings.drop_token_hash is UNIQUE)."""
    return cursor.execute("SELECT id, drop_passcode_hash, drop_closes_at, drop_closed_at FROM gatherings"
                          " WHERE drop_token_hash = ?", (token_hash,)).fetchone()


def link_of(cursor, gathering_id):
    """(has a link, passcode hash, closes at, closed at, the gathering's finished at) of the gathering's drop link; None
    for no such gathering."""
    return cursor.execute("SELECT drop_token_hash IS NOT NULL, drop_passcode_hash, drop_closes_at, drop_closed_at,"
                          " finished_at FROM gatherings WHERE id = ?", (gathering_id,)).fetchone()


def set_link(conn, gathering_id, token_hash, passcode_hash, closes_at, at):
    """Give the gathering a new drop link, open from `at`, replacing any it had (its old token then opens nothing), and
    switch its drop source on. 1, or 0 for no such gathering."""
    changed = conn.execute(
        "UPDATE gatherings SET drop_token_hash = ?, drop_passcode_hash = ?, drop_closes_at = ?, drop_opened_at = ?,"
        " drop_closed_at = NULL, updated_at = ? WHERE id = ?",
        (token_hash, passcode_hash, closes_at, at, at, gathering_id)).rowcount
    if changed:
        conn.execute("INSERT OR IGNORE INTO gathering_sources (gathering_id, source) VALUES (?, ?)",
                     (gathering_id, SOURCE))
    return changed


def close(conn, gathering_id, at):
    """Close the gathering's open drop link at `at`. 1, or 0 when it has none or it is closed already."""
    return conn.execute("UPDATE gatherings SET drop_closed_at = ?, updated_at = ? WHERE id = ? AND " + _OPEN,
                        (at, at, gathering_id)).rowcount


def open_files(cursor, gathering_id):
    """How many files the guests have sent through the gathering's drop link while it is open (its candidates of the drop
    source, every status); None when it has no link open: what a Finish closes (gatherings.one's `guest_link`)."""
    row = cursor.execute("SELECT (SELECT COUNT(*) FROM candidates c WHERE c.gathering_id = g.id AND c.source = ?)"
                         " FROM gatherings g WHERE g.id = ? AND " + _OPEN, (SOURCE, gathering_id)).fetchone()
    return None if row is None else row[0]


def reopen(conn, gathering_id, closes_at, at):
    """Open the gathering's drop link again from `at`, under the same token, closing at `closes_at`. 1, or 0 when it has
    no link."""
    return conn.execute("UPDATE gatherings SET drop_closed_at = NULL, drop_opened_at = ?, drop_closes_at = ?,"
                        " updated_at = ? WHERE id = ? AND drop_token_hash IS NOT NULL",
                        (at, closes_at, at, gathering_id)).rowcount


def is_guest(cursor, gathering_id, contributor_id):
    """Is `contributor_id` a contributor of `gathering_id` through its drop link?"""
    return cursor.execute("SELECT 1 FROM contributors WHERE id = ? AND gathering_id = ? AND source = ?",
                          (contributor_id, gathering_id, SOURCE)).fetchone() is not None


def guests(cursor, gathering_id):
    """How many guests the gathering's drop link has taken since it was made or opened again (`drop_opened_at`, written
    by set_link and reopen in the same instant format as a contributor's `created_at`): its contributors of the drop
    source named since then (contributors_by_gathering)."""
    return cursor.execute("SELECT COUNT(*) FROM contributors c JOIN gatherings g ON g.id = c.gathering_id"
                          " WHERE c.gathering_id = ? AND c.source = ? AND c.created_at >= g.drop_opened_at",
                          (gathering_id, SOURCE)).fetchone()[0]


def held_bytes(cursor, gathering_id):
    """The bytes the gathering's drop guests sent that holding keeps: its candidates of the drop source not yet
    imported or rejected (gather_import.release removes those)."""
    return cursor.execute("SELECT COALESCE(SUM(size), 0) FROM candidates WHERE gathering_id = ? AND source = ?"
                          " AND status NOT IN ('imported', 'rejected')", (gathering_id, SOURCE)).fetchone()[0]


def links(cursor):
    """[(gathering id, library, folder, has a passcode, closes at, opened at, closed at, guests, files, the account id
    of who made the gathering)] of every gathering with a drop link, the newest gathering first: its guests (contributors through the drop link) and the files
    they sent (candidates of the drop source), counted per gathering (contributors_by_gathering, candidates_queue)."""
    return cursor.execute(
        "SELECT g.id, g.library, " + gather.EVENT_FOLDER + ", g.drop_passcode_hash IS NOT NULL, g.drop_closes_at, g.drop_opened_at,"
        " g.drop_closed_at,"
        " (SELECT COUNT(*) FROM contributors k WHERE k.gathering_id = g.id AND k.source = ?),"
        " (SELECT COUNT(*) FROM candidates c WHERE c.gathering_id = g.id AND c.source = ?), g.created_by"
        " FROM gatherings g WHERE g.drop_token_hash IS NOT NULL ORDER BY g.id DESC", (SOURCE, SOURCE)).fetchall()
