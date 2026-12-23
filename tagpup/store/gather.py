"""The gather file: the owner's event gatherings, what each source sent in, the accounts the sources read, and where each
imported file came from (docs/plans/event-gathering.md).

One SQLite file for the home, `data/gather/gather.db`, never inside a library: a gathering's senders and the family's
connected accounts are the home's, and a library copied to another machine must not carry another person's tokens. It
sits in a folder of its own, as the accounts, usage and collections files do: every .db file in the data folder is a
library to the picker (tagpup.core.library.picker_names), and one named `gather` would be offered, and opened and
migrated as a library.

Its schema has a version of its own, opened, versioned and made whole through the home file's one owner
(tagpup.store.home_file), as the usage and collections files are: the first write of any kind makes it whole in its
IMMEDIATE transaction (a crash before it commits leaves version 0 and no table, which the next write makes whole; two
processes making it at once make it once), and a read of a file not there or not made yet answers `nothing`: nothing
gathered yet. It guards nothing, unlike the accounts file, so an empty answer lets nobody in. A file that cannot be
read or written, or holds a newer version, raises Unavailable; one of an older version is brought up by its first read
or write, each step in `_UPGRADES` in one transaction (a step may remake a table). A rule of the schema a write broke raises its sqlite3.IntegrityError.

What each table holds (wave 2 adds functions over them, never tables):
- `gatherings`: an event's gathering, of one library (`library`, its file key, Library.file_key). Its folder is named
  as the library holds the folder's row (`folder`, its row form, tagpup.store.roots.to_row, compared as the library
  compares paths); the library keeps no folder id that outlives a rename (its `folders` rows are derived and
  renumbered), so a renamed folder is not followed: an import finding the folder gone refuses with a sentence, and the
  owner points the gathering at the folder again (main session, 2026-12-15; point_at). A gathering of no folder (`folder` NULL)
  is a backfill: its window is the span it covers, and its keepers go to the suggested folders of
  the time clusters (F4). The window is two UTC instants and the zone it was set in (an IANA name); the sources
  switched on are `gathering_sources`; the drop link's token is kept only as its SHA-256, its passcode only as a hash.
  `created_by` is the accounts file's people.id.
- `contributors`: who sent into a gathering: an account's person (`person_id`), or a name typed at the drop page, by
  the source they sent through, and the connected account it came through, if any.
- `candidates`: one file a source sent, in the holding area under `held_name`, by its content's SHA-256, until it is
  approved, rejected, imported or found a duplicate: of another candidate (`duplicate_of`) or of a photo the library
  has (`duplicate_of_photo_id`, of the gathering's library); a photo like others taken a moment apart is stacked
  with them (`stack`, the id of the stack's larger original; each member stays as it was, for the owner to keep one or
  more). Its settle keeps its upright size, its picture's signature (empty: a file that did not decode) and its
  fingerprint's hash (tagpup.services.gather_duplicates). A remote id (the service's id of the item) is once per
  gathering, source and account (`account_id` 0: none); `taken_at` is a UTC instant and `taken_from` what it was read
  from. Whether it is out of the window is never stored: `queue` reads it against the window as it is now. The tags
  (a JSON list of full tag paths), title and caption the owner gave it in review are held here until its import writes them
  into the file. `original_name` is the name it was sent under, `file_name` that name made one Windows takes (the
  sent name's characters Windows refuses replaced, tagpup.core.renaming.safe_file_name). `added_by` is who added the
  item to the gathering when its service names another as its sender: the admin who pasted an iCloud album's link (the
  album source's own contributor), the album's item sent by the contributor Apple names; NULL for every other.
  `import_name` is the name
  in the event folder its import chose, recorded before its copy (placing), so an import cut off at any step carries it
  on at that name; `import_copied` says its import renamed its copy there, so a file at that name is its own whatever
  it holds now. An imported one names the library and the photo row it became. A candidate's status is changed
  only through set_status, which refuses to move one out of APPROVED once its import has copied its file into the
  folder or placed it (import_copied, imported_photo_id), but for the import itself: only the import ends it. One with
  only its name recorded is moved, its name forgotten.
- `connected_accounts`: an admin's (`owner_person_id`) connection to a service, whose account it is (a person of the
  accounts file, or a typed name for a family member who has none), the account's stable id at the service
  (`service_account_id`: once an owner and service among the connections not removed, so connecting one again finds
  it) and the name or address it shows, its token (encrypted by tagpup.services.connected_accounts; never read but to
  use it: `ACCOUNT_COLUMNS` leaves it out). A OneDrive connection scans one folder of the account (`folder`: ""
  its Camera Roll, else the folder's reference; NULL until the owner chooses it, once, after signing in; `folder_name`
  as the chooser showed it), the same for every gathering; a second folder is the account connected again, a
  connection of its own (connected_accounts_once keys the folder too). A Google connection's is "", none.
- `source_cursors`: where a source goes on from, by source and gathering or account (0: none) and its place (`place`:
  a OneDrive folder's reference, "" its Camera Roll by date and every other source's): a Picker session's id, a delta
  link, as the service gave it, and when it was kept. One account's Camera Roll and a folder shared with it are two
  sources side by side.
- `provenance`: every sender of a file imported into a library, by the library and the photo's row id (`photos.id`,
  kept across a rename or move, as the photo's every other row is; never a path); at most one of a photo's is its photographer, the kept file's sender.

Instants are UTC text, `2026-12-15T09:30:00Z`, fixed width, as the accounts file's, so they compare as text in SQL. A
person id is the accounts file's people.id, in another file: no foreign key reaches it. The REFERENCES within the file
say what a column names; SQLite does not enforce them on a home file's write (foreign keys are off on every connection
but the indexer's, db.connect), so the services keep the rows whole, as the collections file's do.
"""
import os

from tagpup.core import paths
from tagpup.store import home_file

#: The folder in the data folder that holds the gather file, and the file.
FOLDER = "gather"
FILE = "gather.db"

#: The version the code below reads and writes.
SCHEMA_VERSION = 6

#: The sources a gathering may switch on, and a candidate may come from. Not a CHECK in the schema: a CHECK cannot be
#: changed by a step that only adds, and a later source is one more name here.
SOURCES = ("drop", "google_picker", "onedrive", "icloud_link")
#: A candidate's states.
PENDING, APPROVED, REJECTED, IMPORTED, DUPLICATE = "pending", "approved", "rejected", "imported", "duplicate"
#: The states a settle checks a candidate in (tagpup.services.gather_duplicates.check): one approved before its settle
#: is checked too, against the library's photos alone (its file is there until it is imported).
CHECKED = (PENDING, APPROVED)
#: A connection's states.
CONNECTED, NEEDS_SIGN_IN, REMOVED = "connected", "needs_sign_in", "removed"

_TABLES = (
    """CREATE TABLE gatherings (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           library TEXT NOT NULL,
           folder TEXT COLLATE %s,
           window_start TEXT NOT NULL,
           window_end TEXT NOT NULL,
           zone TEXT NOT NULL,
           drop_token_hash TEXT UNIQUE,
           drop_passcode_hash TEXT,
           drop_closes_at TEXT,
           drop_opened_at TEXT,
           drop_closed_at TEXT,
           created_by INTEGER NOT NULL,
           created_at TEXT NOT NULL,
           updated_at TEXT NOT NULL,
           CHECK (window_start <= window_end))""" % paths.COLLATE,
    "CREATE INDEX gatherings_by_folder ON gatherings(library, folder)",
    """CREATE TABLE gathering_sources (
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           source TEXT NOT NULL,
           PRIMARY KEY (gathering_id, source)) WITHOUT ROWID""",
    """CREATE TABLE connected_accounts (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           owner_person_id INTEGER NOT NULL,
           for_person_id INTEGER,
           for_name TEXT,
           service TEXT NOT NULL,
           service_account_id TEXT NOT NULL,
           account_name TEXT NOT NULL,
           token BLOB,
           status TEXT NOT NULL DEFAULT 'connected' CHECK (status IN ('connected', 'needs_sign_in', 'removed')),
           last_used_at TEXT,
           created_at TEXT NOT NULL,
           CHECK ((for_person_id IS NULL) != (for_name IS NULL)))""",
    "CREATE INDEX connected_accounts_by_owner ON connected_accounts(owner_person_id, service)",
    """CREATE UNIQUE INDEX connected_accounts_once ON connected_accounts(owner_person_id, service, service_account_id)
           WHERE status != 'removed'""",
    """CREATE TABLE source_cursors (
           source TEXT NOT NULL,
           gathering_id INTEGER NOT NULL DEFAULT 0,
           account_id INTEGER NOT NULL DEFAULT 0,
           cursor TEXT NOT NULL,
           updated_at TEXT NOT NULL,
           CHECK (gathering_id != 0 OR account_id != 0),
           PRIMARY KEY (source, gathering_id, account_id)) WITHOUT ROWID""",
    """CREATE TABLE contributors (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           display_name TEXT NOT NULL,
           person_id INTEGER,
           source TEXT NOT NULL,
           account_id INTEGER REFERENCES connected_accounts(id),
           created_at TEXT NOT NULL)""",
    "CREATE INDEX contributors_by_gathering ON contributors(gathering_id)",
    """CREATE TABLE candidates (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           source TEXT NOT NULL,
           account_id INTEGER NOT NULL DEFAULT 0,
           remote_id TEXT,
           contributor_id INTEGER NOT NULL REFERENCES contributors(id),
           held_name TEXT NOT NULL,
           original_name TEXT,
           file_name TEXT,
           import_name TEXT,
           import_copied INTEGER NOT NULL DEFAULT 0 CHECK (import_copied IN (0, 1)),
           sha256 TEXT NOT NULL,
           size INTEGER NOT NULL,
           kind TEXT NOT NULL CHECK (kind IN ('photo', 'video')),
           taken_at TEXT,
           taken_from TEXT,
           width INTEGER,
           height INTEGER,
           signature BLOB,
           fingerprint BLOB,
           status TEXT NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending', 'approved', 'rejected', 'imported', 'duplicate')),
           duplicate_of INTEGER REFERENCES candidates(id),
           duplicate_of_photo_id INTEGER,
           stack INTEGER REFERENCES candidates(id),
           compressed INTEGER NOT NULL DEFAULT 0 CHECK (compressed IN (0, 1)),
           tags TEXT,
           title TEXT,
           caption TEXT,
           imported_library TEXT,
           imported_photo_id INTEGER,
           created_at TEXT NOT NULL)""",
    "CREATE INDEX candidates_queue ON candidates(gathering_id, status, taken_at)",
    "CREATE INDEX candidates_by_hash ON candidates(sha256)",
    # The service's id once per gathering, source and account; led by the source and account so "seen before, in any
    # gathering" is read from it too.
    """CREATE UNIQUE INDEX candidates_by_remote_id ON candidates(source, account_id, remote_id, gathering_id)
           WHERE remote_id IS NOT NULL""",
    "CREATE INDEX candidates_by_contributor ON candidates(contributor_id)",
    "CREATE INDEX candidates_by_duplicate ON candidates(duplicate_of) WHERE duplicate_of IS NOT NULL",
    "CREATE INDEX candidates_by_stack ON candidates(stack) WHERE stack IS NOT NULL",
    """CREATE INDEX candidates_by_import ON candidates(imported_library, imported_photo_id)
           WHERE imported_photo_id IS NOT NULL""",
    """CREATE TABLE provenance (
           id INTEGER PRIMARY KEY AUTOINCREMENT,
           library TEXT NOT NULL,
           photo_id INTEGER NOT NULL,
           gathering_id INTEGER NOT NULL REFERENCES gatherings(id),
           contributor_id INTEGER NOT NULL REFERENCES contributors(id),
           candidate_id INTEGER REFERENCES candidates(id),
           source TEXT NOT NULL,
           remote_id TEXT,
           original_name TEXT,
           received_at TEXT NOT NULL,
           photographer INTEGER NOT NULL DEFAULT 0 CHECK (photographer IN (0, 1)))""",
    "CREATE INDEX provenance_by_photo ON provenance(library, photo_id)",
    "CREATE UNIQUE INDEX provenance_photographer ON provenance(library, photo_id) WHERE photographer = 1",
    "CREATE INDEX provenance_by_gathering ON provenance(gathering_id)",
    "CREATE INDEX provenance_by_candidate ON provenance(candidate_id) WHERE candidate_id IS NOT NULL",
)

#: When the owner ended the gathering, by Finish or Cancel (tagpup.services.gatherings.end): its held files let go,
#: nothing more to it.
_FINISHED = ("ALTER TABLE gatherings ADD COLUMN finished_at TEXT",)
_TABLES += _FINISHED

#: A source keyed by its place too (O1): SQLite widens a primary key only by making the table again, its rows copied, a
#: OneDrive source's place its cursor's folder.
_PLACES = (
    """CREATE TABLE source_cursors_by_place (
           source TEXT NOT NULL,
           gathering_id INTEGER NOT NULL DEFAULT 0,
           account_id INTEGER NOT NULL DEFAULT 0,
           place TEXT NOT NULL DEFAULT '',
           cursor TEXT NOT NULL,
           updated_at TEXT NOT NULL,
           CHECK (gathering_id != 0 OR account_id != 0),
           PRIMARY KEY (source, gathering_id, account_id, place)) WITHOUT ROWID""",
    """INSERT INTO source_cursors_by_place (source, gathering_id, account_id, place, cursor, updated_at)
           SELECT source, gathering_id, account_id,
                  CASE WHEN source = 'onedrive' AND json_valid(cursor)
                       THEN COALESCE(json_extract(cursor, '$.folder'), '') ELSE '' END,
                  cursor, updated_at FROM source_cursors""",
    "DROP TABLE source_cursors",
    "ALTER TABLE source_cursors_by_place RENAME TO source_cursors",
)
_TABLES += _PLACES

#: A gathering's end and what is still to come (docs/plans/gather-redesign.md, S2): `cancelled_at`, set with finished_at
#: when the owner cancelled it (gather_review.finish); `planned`, the new folder named at its start, in its row form
#: (S5 writes it); a candidate's `late`, 1 for one a guest sent past its drop link's closing instant (S6 writes it).
_ENDS = (
    "ALTER TABLE gatherings ADD COLUMN planned TEXT COLLATE %s" % paths.COLLATE,
    "ALTER TABLE gatherings ADD COLUMN cancelled_at TEXT",
    "ALTER TABLE candidates ADD COLUMN late INTEGER NOT NULL DEFAULT 0 CHECK (late IN (0, 1))",
)
_TABLES += _ENDS

#: The one folder a OneDrive connection scans (DECISIONS 2026-12-19, "A ONEDRIVE SOURCE IS AN ACCOUNT AND A FOLDER"):
#: every connection kept before scans "" (its Camera Roll, the by-date source's; none for Google), the column's
#: default; a new Microsoft connection is written NULL, its folder still to choose (tagpup.services.connected_accounts).
#: Connected once by owner, service, account and folder, so the account connected again is a second folder's.
_FOLDERS = (
    "ALTER TABLE connected_accounts ADD COLUMN folder TEXT DEFAULT ''",
    "ALTER TABLE connected_accounts ADD COLUMN folder_name TEXT NOT NULL DEFAULT ''",
    "DROP INDEX connected_accounts_once",
    """CREATE UNIQUE INDEX connected_accounts_once
           ON connected_accounts(owner_person_id, service, service_account_id, folder) WHERE status != 'removed'""",
)
_TABLES += _FOLDERS

#: Who added a candidate its service credits to another (docs/plans/icloud-shared-album-link.md, SA2; the main session,
#: 2026-12-22): the admin who pasted an iCloud album's link, kept on the candidate since it has no place and Remove deletes
#: the album's source row; NULL for every candidate kept before and every one of another source.
_ADDED_BY = ("ALTER TABLE candidates ADD COLUMN added_by INTEGER REFERENCES contributors(id)",)
_TABLES += _ADDED_BY

#: What each version adds to the one before it, by the version it makes: additions (a table, a column, an index), and
#: a key widened by making its table again with every row (3).
#: 1 to 2: a gathering's finished_at, NULL for every gathering kept before (none finished). 2 to 3: a source's place.
#: 3 to 4: a gathering's planned folder and cancelled_at, NULL for every one kept before (none cancelled); a candidate's
#: late, 0 for each kept before. 4 to 5: a connection's folder, "" for every one kept before (its Camera Roll), and
#: its index widened by it. 5 to 6: a candidate's added_by, NULL for every one kept before.
_UPGRADES = {2: _FINISHED, 3: _PLACES, 4: _ENDS, 5: _FOLDERS, 6: _ADDED_BY}

#: A connected account's columns but its token: a list reads these, never the BLOB it does not use.
ACCOUNT_COLUMNS = ("id, owner_person_id, for_person_id, for_name, service, service_account_id, account_name, status, "
                   "last_used_at, created_at, folder, folder_name")

_FILE = home_file.HomeFile("The gather file", _TABLES, SCHEMA_VERSION, _UPGRADES)


def file_in(data_folder):
    """Where the gather file of the home whose data folder is `data_folder` lives."""
    return os.path.join(data_folder, FOLDER, FILE)


def read(path, work, nothing=None):
    """`work(cursor)` on the gather file, read-only; `nothing` when it is not there or not made yet (home_file)."""
    return _FILE.read(path, work, nothing)


def write(path, work):
    """`work(conn)` in one IMMEDIATE transaction on the gather file, under its write lock, committed after; the file made
    whole first when it is not yet (home_file)."""
    return _FILE.write(path, work)


#: A candidate its import has not yet copied into its folder nor placed there: the review may still change it (set_status,
#: gather_review.describe); once copied or placed only its import ends it.
_NOT_COPIED = "(import_copied = 0 AND imported_photo_id IS NULL)"

#: A gathering not ended (its finished_at is set once, by gather_review.finish, and never cleared): the one spelling
#: of the rule, composed by every query of the gatherings (its table's alias before it where it joins); `is_open` asks
#: it of a row read.
OPEN = "finished_at IS NULL"

#: A gathering's event folder, its row form: its folder, or the new folder it was named with (planned) until its first
#: Save has made it; NULL for a backfill's alone. The one spelling of "a gathering of a folder" (an event's) against a
#: backfill's: gather_review._GATHERING's last column, which the services read, and to_cluster.
EVENT_FOLDER = "COALESCE(folder, planned)"


def is_open(finished_at):
    """Is a gathering whose row was read with `finished_at` not finished (OPEN, of a value read)?"""
    return finished_at is None


def set_status(conn, candidate_id, new, *, by_import=False):
    """Move the candidate to the status `new`: the one change of a candidate's status (the review, the duplicate check,
    the import). False, and nothing changed, when there is no such candidate, or it is APPROVED and its import has
    copied its file into the event folder or placed it (import_copied, imported_photo_id) and this is not the import
    (`by_import`). Moved by another writer, an approved one whose import only recorded its name forgets the name: that
    import ends it SETTLED when it reads it again, and a copy it renamed into place meanwhile it removes itself (its
    placed record refused)."""
    return conn.execute(
        "UPDATE candidates SET status = ?, import_name = CASE WHEN ? = 0 AND status = ? THEN NULL ELSE import_name END"
        " WHERE id = ? AND (? OR status != ? OR " + _NOT_COPIED + ")",
        (new, 1 if by_import else 0, APPROVED, candidate_id, 1 if by_import else 0, APPROVED)).rowcount == 1


# --- what the scenario tests prove the schema with; wave 2's services add the rest ---

def add_gathering(conn, library, folder, window_start, window_end, zone, sources, created_by, at, planned=None):
    """A gathering of the folder `folder` (its row form; None: a backfill's, of no folder, or one named with a new folder,
    `planned`, its row form, made by its first Save) of `library` (its file key), with `sources` switched on. Its id."""
    gathering_id = conn.execute(
        "INSERT INTO gatherings (library, folder, planned, window_start, window_end, zone, created_by, created_at,"
        " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (library, folder, planned, window_start, window_end, zone, created_by, at, at)).lastrowid
    conn.executemany("INSERT INTO gathering_sources (gathering_id, source) VALUES (?, ?)",
                     [(gathering_id, source) for source in sources])
    return gathering_id


def point_at(conn, gathering_id, folder, at):
    """The gathering `gathering_id`, of a folder or named with a new one (planned) and not finished, now of the folder
    `folder` (its row form), planned cleared: the one write of a gathering's folder, after its folder was renamed or
    moved outside TagPup, or chosen in place of the planned one (gatherings.point_at), and after its first Save made the
    planned one (gatherings.saved_into). 1 when it changed, else 0 (a backfill's, a finished one, none, or that folder
    already)."""
    return conn.execute("UPDATE gatherings SET folder = ?, planned = NULL, updated_at = ? WHERE id = ?"
                        " AND (folder IS NOT NULL OR planned IS NOT NULL) AND (folder IS NOT ? OR planned IS NOT NULL)"
                        " AND finished_at IS NULL", (folder, at, gathering_id, folder)).rowcount


def making(conn, gathering_id, at):
    """The gathering `gathering_id`, named with a new folder (planned) and not finished, marked as making it: its folder
    set to the planned one, planned kept until point_at clears it. Written before the folder is made, so a folder at
    the planned name of a gathering so marked is its own (a Save cut off part way), and of one not marked another's
    (gatherings.saved_into). 1 when it marked it, else 0 (marked already, nothing planned, finished, or none)."""
    return conn.execute("UPDATE gatherings SET folder = planned, updated_at = ? WHERE id = ? AND folder IS NULL"
                        " AND planned IS NOT NULL AND finished_at IS NULL", (at, gathering_id)).rowcount


def unmarked(conn, gathering_id, at):
    """`making`'s mark taken off the gathering `gathering_id` (its folder NULL again, planned kept), by the Save that
    wrote it when its make made nothing: the next Save looks at the disk again, so a folder made at the planned name
    meanwhile is another's. 1 when it did, else 0 (pointed meanwhile, not marked, finished, or none)."""
    return conn.execute("UPDATE gatherings SET folder = NULL, updated_at = ? WHERE id = ? AND folder = planned"
                        " AND finished_at IS NULL", (at, gathering_id)).rowcount


def redate(conn, gathering_id, window_start, window_end, zone, at):
    """The gathering `gathering_id`, not ended (OPEN: finished or cancelled both set finished_at), now of the window `window_start`..`window_end` set in `zone`: the one
    write of a gathering's window after it is made (gatherings.redate). No candidate is written: whether one is out of
    the window is read against it as it is now (_OUT_OF_WINDOW). 1 when it changed, else 0 (an ended one, none, or
    those dates already)."""
    return conn.execute("UPDATE gatherings SET window_start = ?, window_end = ?, zone = ?, updated_at = ? WHERE id = ? AND "
                        + OPEN + " AND (window_start != ? OR window_end != ? OR zone != ?)",
                        (window_start, window_end, zone, at, gathering_id, window_start, window_end, zone)).rowcount


def gatherings_of(conn, library, folder):
    """[(id, window_start, window_end, zone)] of the gatherings of `folder` in `library`, oldest first."""
    return conn.execute("SELECT id, window_start, window_end, zone FROM gatherings WHERE library = ? AND folder = ?"
                        " ORDER BY id", (library, folder)).fetchall()


def add_contributor(conn, gathering_id, display_name, source, at, person_id=None, account_id=None):
    """Somebody who sends into `gathering_id`. Their id."""
    return conn.execute(
        "INSERT INTO contributors (gathering_id, display_name, person_id, source, account_id, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)", (gathering_id, display_name, person_id, source, account_id, at)).lastrowid


def add_candidate(conn, gathering_id, contributor_id, source, held_name, sha256, size, kind, at, remote_id=None,
                  account_id=0, taken_at=None):
    """A file a source sent into `gathering_id`, pending. Its id; sqlite3.IntegrityError for a remote id the gathering
    has from that source and account already."""
    return conn.execute(
        "INSERT INTO candidates (gathering_id, source, account_id, remote_id, contributor_id, held_name, sha256, size,"
        " kind, taken_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (gathering_id, source, account_id, remote_id, contributor_id, held_name, sha256, size, kind, taken_at,
         at)).lastrowid


#: A candidate `c` taken outside its gathering `g`'s window as it is now: the one reading of it, the queue's and its
#: counts'. NULL for an undated one.
_OUT_OF_WINDOW = "(c.taken_at < g.window_start OR c.taken_at > g.window_end)"


def queue(conn, gathering_id, status=PENDING):
    """[(id, contributor_id, sha256, taken_at, out_of_window)] of the gathering's candidates in `status`, by time taken,
    the undated first (in candidates_queue's order: no sort of its own). `out_of_window` (0 or 1) is read against the
    gathering's window as it is now; an undated one is never out of it."""
    return conn.execute(
        "SELECT c.id, c.contributor_id, c.sha256, c.taken_at,"
        " COALESCE(%s, 0)"
        " FROM candidates c JOIN gatherings g ON g.id = c.gathering_id"
        " WHERE c.gathering_id = ? AND c.status = ? ORDER BY c.taken_at, c.id" % _OUT_OF_WINDOW,
        (gathering_id, status)).fetchall()


def window_counts(conn, gathering_id):
    """(inside, outside): how many of the gathering's candidates, of every status, are taken inside its window as it is
    now and how many outside it (_OUT_OF_WINDOW); an undated one is inside, as queue reads it."""
    return tuple(conn.execute(
        "SELECT COUNT(*) - COALESCE(SUM(COALESCE(%s, 0)), 0), COALESCE(SUM(COALESCE(%s, 0)), 0)"
        " FROM candidates c JOIN gatherings g ON g.id = c.gathering_id WHERE c.gathering_id = ?"
        % (_OUT_OF_WINDOW, _OUT_OF_WINDOW), (gathering_id,)).fetchone())


#: The states of a candidate still to be filed: what the time clusters group (tagpup.services.gather_clusters).
UNFILED = (PENDING, APPROVED)


def to_cluster(conn, gathering_id):
    """((library, window_start, window_end, zone), [(id, contributor_id, person_id, kind, taken_at)]) of the gathering,
    or None when there is none: a backfill's candidates still to be filed (UNFILED) that are dated, by time taken, then
    id; none of a gathering of a folder or named with a new one (EVENT_FOLDER): its photos out of its dates are kept or
    rejected in the queue, never clustered (the owner, 2026-12-19)."""
    gathering = conn.execute("SELECT library, window_start, window_end, zone, " + EVENT_FOLDER + " IS NULL"
                             " FROM gatherings WHERE id = ?", (gathering_id,)).fetchone()
    if gathering is None:
        return None
    if not gathering[4]:
        return tuple(gathering[:4]), []
    candidates = conn.execute(
        "SELECT c.id, c.contributor_id, k.person_id, c.kind, c.taken_at FROM candidates c"
        " JOIN contributors k ON k.id = c.contributor_id"
        " WHERE c.gathering_id = ? AND c.status IN (%s) AND c.taken_at IS NOT NULL"
        " ORDER BY c.taken_at, c.id" % ",".join("?" * len(UNFILED)), (gathering_id,) + UNFILED).fetchall()
    return tuple(gathering[:4]), candidates
