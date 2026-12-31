"""A library's tables, and the migrations that bring a library to them.

The only place a table, a column, an index or a trigger is made. There were four:
PhotoIndex.load, the Faces page's start-up (without the write lock), the desktop runner
(whose faces table had none of the columns every screen now filters on), and the tag
tree, which made its own table when it saved. Each carried its own idea of the schema.

A migration runs once per library, in order, and `schema_version` records it. The
first, version 32 (`BASELINE`), makes a NEW library directly in the schema as it stood after the
thirty-second step of the old chain; a later one (33 on) is an ordinary step forward, which a new library takes too,
right after the baseline, from the same runner. A library below the
baseline is refused (`TooOld`), not converted: the steps 1 to 32 were deleted on 2026-10-15
(owner decision: no plan to bring up older versions), and the snapshots and backups below 32 can no longer
be restored. Before that, the conversions of libraries older than 2026-09 had retired on 2026-09-24.

Each migration says what it is (ADDITIVE or DESTRUCTIVE) and names the checks it must
pass; it runs in one transaction, and a failed check rolls it back (CheckFailed). What it
takes first follows from its kind: nothing for one that adds, one full backup for one that
destroys. Every run is recorded in `changes` as "migration N: name" (docs/ARCHITECTURE.md,
phase 7.5), and is not undone: a schema is not.

`ensure` is called wherever a library is opened, including each request that names
one. After the first time in a process it costs a stat.

A library and the code may drift apart (docs/plans/server-install-and-updates.md, D1): each library carries the oldest code
(by its LATEST) that may open it, `schema_version.oldest_reader`, from migration 42 on. A step that only adds, and names the
writer that fills what it adds when older code wrote the row (`Migration.older_writes`), leaves the number where it was, so
the code before it still opens the library (an update rolled back, an old server still draining during a hand-over); any
other step raises it to itself. `opens` is the one judge of whether a version of the code opens a library.
"""
import collections
import contextlib
import contextvars
import json
import logging
import os
import sqlite3
import threading
import time

from tagpup.core import dates, paths
from tagpup.store import db, derived, search_index

logger = logging.getLogger(__name__)

#: What a migration is, which decides what it takes before it runs (docs/ARCHITECTURE.md, phase 7.5):
#:
#: - ADDITIVE adds tables, columns, indexes or triggers, and may fill a column it adds
#:   from the row's own values. Nothing that was there changes: the runner watches every
#:   row while it runs and refuses one that did. No backup.
#: - DESTRUCTIVE drops a column or a table, rewrites values that were there, or loses
#:   information. One full backup first, taken under the write lock; that copy is the only
#:   way back.
ADDITIVE, DESTRUCTIVE = "additive", "destructive"
KINDS = (ADDITIVE, DESTRUCTIVE)

#: One step: its number and name, the function that makes it, its kind and why it is
#: that kind (one line), `touches`, and the checks that must pass before it commits. Every
#: field is required: a migration that does not say what it is cannot be declared.
#:
#: `touches` answers one question, which two readers ask: the tables whose rows the step
#: may write or move (an UPDATE, a delete, a DROP COLUMN's rewrite). The checks look at
#: them (an additive step's RowsKept without names, ForeignKeys, Integrity), and a table
#: the journal keys among them refuses the undo of every change made before the step
#: (journal.schema_gap_blocker). A table that only gains an index, a trigger or a column
#: whose default is, in every row there was, what that row means (an undo putting one back
#: gets the default), or a table that is new and empty, has no row moved: it is not named,
#: and a RowsKept check counts it by name.
#:
#: `older_writes` says whether the code before the step may go on opening a library the step brought forward (D1): a
#: sentence naming the writer that fills what the step adds when older code wrote the row (the indexer, a sync, a derived
#: refill), or None (the default): the step raises the library's oldest reader to itself, and the code before it refuses
#: the library. A sentence is only for what older code's writes leave NULL, meaning "not filled": a nullable column, a new
#: table nothing older keys, an index. It does not qualify (tests/test_migrations.py refuses the first five, an index
#: dropped and a column with a DEFAULT for a step declared with one; review asks the rest): a trigger; a NOT NULL column on a table that was there; a new table the journal
#: keys or cascades to (journal.KEYS, CASCADES); a new table with a foreign key to one that was there (38's shape: older
#: code deletes a photo and its clip's frames stay); a UNIQUE index on a table that was there; a new meaning in a table that
#: was there (37's shape: older code reads a `kind = 'video'` row as a photo); a derived value an older write leaves stale
#: rather than NULL (40's shape: older code writes a photo's metadata and leaves the camera it had); an index dropped;
#: a column with a DEFAULT (older code's rows carry it as if filled); a release that brings a change kind with its own way
#: back or a check before its undo (journal.OWN_UNDO, LATER_OWN, UNDO_CHECKS: the older code has none of them, and would
#: undo such a change, stamped with the library's version as its own are, by the inverse of its rows). A step that is not
#: ADDITIVE cannot name a writer (Migration).
class Migration(collections.namedtuple("Migration", "version name apply kind why touches checks older_writes",
                                       defaults=(None,))):
    """One step, as described above. A step that is not ADDITIVE cannot name a writer for older code: it raises the oldest
    reader, so it is refused where it is declared."""

    __slots__ = ()

    def __new__(cls, *args, **kwargs):
        declared = super().__new__(cls, *args, **kwargs)
        if declared.older_writes is not None and declared.kind != ADDITIVE:
            raise ValueError("migration %d, %s, is %s: only an additive step may let older code open the library"
                             % (declared.version, declared.name, declared.kind))
        return declared


def table_columns(conn, table):
    """The columns of `table` on `conn`, in their order: the one reading of them the schema's watch and the journal share."""
    return [row[1] for row in conn.execute('PRAGMA table_info("%s")' % table)]


#: The first version of the schema this one makes: a new library is made at it (`_baseline`), and a library below it is
#: refused (owner, 2026-10-15: no plan to bring up older versions; a snapshot or backup below it cannot be restored).
BASELINE = 32

#: The day BASELINE was last raised. A raise folds in only steps shipped at least SUPPORT_DAYS before it (owner, 2026-12-26,
#: Q12: a release six months old still brings a library forward): the date in SHIPPED of the newest step folded in, which is
#: the baseline's own version. 32, raised before the window existed, is its one dated exception (owner, 2026-12-27: "Record the exception";
#: tests/test_migrations.py).
BASELINE_RAISED = "2026-10-15"
SUPPORT_DAYS = 183

#: The date each step was released (YYYY-MM-DD), by its version: what the window above counts from. Its own map, not a field
#: of the step: a raise of BASELINE deletes the folded steps and leaves their dates here, so the window is judged against a
#: date written when the step shipped, not one typed at the raise. A new step adds a line; no line is ever removed
#: (tests/test_migrations.py).
SHIPPED = {32: "2026-10-15", 33: "2026-10-18", 34: "2026-10-24", 35: "2026-10-27", 36: "2026-10-28", 37: "2026-11-02",
           38: "2026-11-06", 39: "2026-11-09", 40: "2026-12-09", 41: "2026-12-11", 42: "2026-12-27",
           43: "2026-12-31"}


class NewerLibrary(Exception):
    """A library a newer version of TagPup migrated with a step this one cannot read (`opens` says NEWER: its oldest
    reader is above this version's `LATEST`): an older app that opened it would misread what the newer one wrote and write
    it back wrong (identity stage 2: names without ids, which the newer doctor then overwrites). Refused wherever a library
    is opened;
    `str(e)` is the sentence to show the owner, never a traceback. `found` is the library's version,
    `known` this app's."""

    def __init__(self, name, found, known):
        self.name, self.found, self.known = name, found, known
        super().__init__(newer_sentence(name, found, known))


class TooOld(NewerLibrary):
    """A library whose schema is older than `BASELINE`: this version has no steps to bring it forward. Refused wherever a
    library is opened, as a newer one is (it is a NewerLibrary, so every place that answers one answers this: a 409 page, a
    sentence and exit 1); `str(e)` is the sentence to show the owner. `found` is the library's version, `known` the baseline."""

    def __init__(self, name, found):
        self.name, self.found, self.known = name, found, BASELINE
        Exception.__init__(self, too_old_sentence(name, found))


#: Where a library's backups are, for the owner who has to go back to an older checkout.
BACKUPS_NOTE = ("Your backups are in data/backups (the library's snapshots in data/backups/<library>/daily, weekly "
                "and monthly, the copies taken before a bulk change beside them as <library>.before-...db). To go "
                "back to an older TagPup, prefer to list and restore a snapshot with this version "
                "(`tagpup_cli.py --db <library> snapshots list`, `snapshots restore <name> --apply`). If you copy a "
                "backup over the library file by hand instead: stop every TagPup and delete <library>.db-wal and "
                "<library>.db-shm beside the library first, or the newer version's write-ahead log is replayed over the "
                "older copy and the library is a mixture of both.")


def too_old_sentence(what, found):
    """The one sentence for a library (`what` is its file name) below the baseline."""
    return ("%s is older than TagPup can bring forward (its schema is %d; the oldest this version opens is %d): restore a "
            "newer snapshot (`tagpup_cli.py --db <library> snapshots list`, then `snapshots restore <name> --apply`)."
            % (what, found, BASELINE))


def newer_sentence(what, found, known, recover=True):
    """The one sentence for something made by a newer TagPup than this one: a library (`what` is its file
    name) or a snapshot of one (snapshots.restore uses it). It says which app to start, and, for a library
    (`recover`), where the backups are and how to go back."""
    said = ("%s was made by a newer version of TagPup (its schema is %d; this version knows up to %d), so this "
            "version will not open it: it would misread it and write it wrong. Start the newest TagPup you have "
            "installed (its launcher, TagPup.cmd, installs and starts the current version)."
            % (what, found, known))
    return said + " " + BACKUPS_NOTE if recover else said


# ---- What may open a library newer than this version -----------------------------------------
#
# ONE owner of which operations may: `reading_newer()`. Inside it `ensure` lets a newer library through
# without migrating, settling or writing anything, so the recovery tools of an older checkout still work:
# listing and restoring snapshots, reading the journal, the doctor's report, the MCP's read tools. An entry point
# enters it only for an operation of RECOVERY (the CLI's commands by name; the MCP's read tools; the doctor's
# report); everything that writes through the app is outside it, and `ensure` refuses.

#: The CLI commands that may open a newer library: the journal's read and the snapshots (list and restore).
RECOVERY_COMMANDS = ("history", "snapshots")

_reading_newer = contextvars.ContextVar("tagpup_reading_newer", default=False)


@contextlib.contextmanager
def reading_newer():
    """Within it, `ensure` lets a library newer than this version through, changing nothing."""
    token = _reading_newer.set(True)
    try:
        yield
    finally:
        _reading_newer.reset(token)


def newer_note(db_path):
    """One line saying the library at `db_path` is newer (or older, below BASELINE) than this version opens and is being
    read as it is, or None."""
    refused = _refused_at(db_path)
    if refused is None:
        return None
    verdict, found = refused
    if verdict == TOO_OLD:
        return ("Note: %s is older than TagPup can bring forward (schema %d; the oldest this version opens is %d): it is only "
                "read, nothing is written." % (os.path.basename(db_path), found, BASELINE))
    return ("Note: %s is from a newer TagPup (schema %d; this version knows %d): it is only read, nothing is written."
            % (os.path.basename(db_path), found, LATEST))


def version_of(db_path):
    """The schema version of the library file at `db_path`, read only; 0 for none."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        return version(conn)
    finally:
        conn.close()


def newer_problem(db_path):
    """The sentence (NewerLibrary's) when the library at `db_path` is newer than this version opens (`opens`: NEWER), or
    older than BASELINE (TooOld's), else None, also for a file that is not there or not a library yet. Reads only: for an
    entry point that looks at a library without opening it through `ensure` (the MCP's tools, the CLI's group, the doctor).
    A file that cannot be read just now (locked, not a database) is not decided here: it says None, and the
    open that follows says why; `ensure` refuses a newer library whatever this answered."""
    refused = _refused_at(db_path)
    return None if refused is None else _sentence(os.path.basename(db_path), *refused)


def problem_on(conn, name):
    """newer_problem of the library on `conn`, whose file is `name`, for a caller already reading it. A read that fails
    raises."""
    refused = _refused(conn)
    return None if refused is None else _sentence(name, *refused)


def _sentence(name, verdict, found):
    return newer_sentence(name, found, LATEST) if verdict == NEWER else too_old_sentence(name, found)


def _refused(conn):
    """(verdict, found) when this version will not open the library on `conn`: NEWER, or TOO_OLD for one that is made (a
    file with no table but the record of migrations is being made, not old); else None."""
    verdict, found = _to_open(conn)
    if verdict in (NEWER, TOO_OLD):
        return verdict, found
    return None


def _refused_at(db_path):
    """_refused of the library file at `db_path`, read only; None for a file that is not there or cannot be read just now."""
    if not os.path.exists(db_path):
        return None
    try:
        conn = db.connect(db.readonly_uri(db_path), uri=True)
        try:
            return _refused(conn)
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def row_key(key):
    """How `change_rows.row_key` spells a row's key (a tuple of its key columns' values): the journal writes it so, and the
    stores that look up a change's rows by a key (removals, face_batches) ask by it. Read back with json.loads."""
    return json.dumps(list(key))


def _baseline(conn):
    """A NEW library, made directly in the schema a library had after migration 32 (owner, 2026-10-15: migrations 1 to 32 are
    collapsed; the steps from 33 follow it, on a new library as on a kept one). It is frozen: what a later step changes is
    that step's, not an edit here, so a library made today and one kept since 32 are one schema. Every table, index and trigger of that schema, in the one transaction the runner gives it: a
    failure leaves a library with no table, which the next open makes again. Not a migration of an older library: one below
    BASELINE is refused (`_migrate`). Checked once against the library the old chain made and the three live libraries
    (2026-10-15: every table, column, index, foreign key and trigger identical; docs/DATABASE.md, section 10, "The baseline is the schema at 32")."""
    for statement in (
        "CREATE TABLE photos (id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL UNIQUE, mtime REAL, size INTEGER,"
        " tags TEXT, captions TEXT, raw_metadata TEXT, document_id TEXT, taken TEXT, year INTEGER)",
        "CREATE TABLE faces (id INTEGER PRIMARY KEY AUTOINCREMENT, photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,"
        " box TEXT, embedding BLOB, name TEXT, prob REAL, name_source TEXT, excluded INTEGER DEFAULT 0, excluded_reason TEXT,"
        " tag_id INTEGER)",
        "CREATE TABLE face_crops (face_id INTEGER PRIMARY KEY REFERENCES faces(id) ON DELETE CASCADE, jpeg BLOB NOT NULL)",
        "CREATE TABLE embeddings (photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE, model TEXT NOT NULL,"
        " mtime REAL, size INTEGER, vector BLOB NOT NULL, PRIMARY KEY (photo_id, model))",
        "CREATE TABLE photo_people (photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,"
        " position INTEGER NOT NULL, name TEXT NOT NULL, source TEXT NOT NULL CHECK (source IN ('keyword', 'face')),"
        " tag_id INTEGER, PRIMARY KEY (photo_id, position))",
        "CREATE TABLE suggestions (photo_id INTEGER PRIMARY KEY REFERENCES photos(id) ON DELETE CASCADE, tags TEXT,"
        " people TEXT, title TEXT, raw TEXT, before_consensus INTEGER NOT NULL DEFAULT 0, error TEXT, model TEXT, created TEXT)",
        "CREATE TABLE tag_taxonomy (id INTEGER PRIMARY KEY AUTOINCREMENT, tag TEXT UNIQUE, parent_id INTEGER, name TEXT,"
        " has_face INTEGER DEFAULT 0, hidden_from_autocomplete INTEGER DEFAULT 0,"
        " FOREIGN KEY(parent_id) REFERENCES tag_taxonomy(id) ON DELETE CASCADE)",
        "CREATE TABLE tag_embeddings (tag TEXT, prompt TEXT, model_name TEXT, pretrained TEXT, embedding BLOB,"
        " PRIMARY KEY (tag, prompt, model_name, pretrained))",
        "CREATE TABLE generations (name TEXT PRIMARY KEY, value INTEGER NOT NULL)",
        "CREATE TABLE changes (id INTEGER PRIMARY KEY AUTOINCREMENT, operation TEXT NOT NULL, status TEXT NOT NULL CHECK"
        " (status IN ('planned', 'applied', 'derived_pending', 'undone', 'failed', 'pruned')),"
        " schema_version INTEGER NOT NULL, created TEXT NOT NULL, applied TEXT, undone TEXT, summary TEXT, owner TEXT)",
        "CREATE TABLE change_rows (id INTEGER PRIMARY KEY, change_id INTEGER NOT NULL REFERENCES changes(id),"
        " action TEXT NOT NULL CHECK (action IN ('insert', 'update', 'delete')),"
        " table_name TEXT NOT NULL, row_key TEXT NOT NULL, column_name TEXT NOT NULL, old, new)",
        "CREATE TABLE change_files (id INTEGER PRIMARY KEY AUTOINCREMENT, change_id INTEGER NOT NULL REFERENCES changes(id),"
        " photo_id INTEGER, path TEXT NOT NULL, new_path TEXT, fields_before TEXT NOT NULL, fields_after TEXT NOT NULL,"
        " state TEXT NOT NULL CHECK (state IN ('planned', 'writing', 'done', 'conflict', 'undone')), note TEXT, stamp TEXT)",
        "CREATE TABLE settings (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL)",
        "CREATE TABLE job_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL, library TEXT COLLATE NOCASE,"
        " started TEXT NOT NULL, finished TEXT, outcome TEXT NOT NULL CHECK"
        " (outcome IN ('running', 'done', 'failed', 'abandoned')), changed TEXT, owner TEXT, note TEXT)",
        # The folders asked to be added, the photos whose faces are to be detected (a mark whose photo is gone is read as none;
        # migration 33 drops it) and those whose faces were detected, and the library's roots (tagpup.store.added_folders, faces_detected, roots).
        "CREATE TABLE added_folders (path TEXT PRIMARY KEY COLLATE %s, subfolders INTEGER NOT NULL, added TEXT NOT NULL)"
        % paths.COLLATE,
        "CREATE TABLE faces_pending (photo_id INTEGER PRIMARY KEY, since TEXT NOT NULL)",
        "CREATE TABLE faces_detected (photo_id INTEGER PRIMARY KEY, detector TEXT NOT NULL, mtime REAL, size INTEGER,"
        " found INTEGER NOT NULL, at TEXT NOT NULL)",
        "CREATE TABLE roots (name TEXT PRIMARY KEY NOT NULL, address TEXT NOT NULL, added TEXT NOT NULL)",
        # What the library views stand on, derived from the photos (tagpup.store.derived).
        "CREATE TABLE photo_tags (photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,"
        " tag_id INTEGER NOT NULL REFERENCES tag_taxonomy(id) ON DELETE CASCADE, PRIMARY KEY (photo_id, tag_id)) WITHOUT ROWID",
        "CREATE TABLE folders (id INTEGER PRIMARY KEY AUTOINCREMENT, parent_id INTEGER REFERENCES folders(id) ON DELETE CASCADE,"
        " path TEXT NOT NULL UNIQUE COLLATE %s, name TEXT NOT NULL)" % paths.COLLATE,
        "CREATE TABLE photo_folder (photo_id INTEGER PRIMARY KEY REFERENCES photos(id) ON DELETE CASCADE,"
        " folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE)",
        "CREATE INDEX idx_photos_document_id ON photos(document_id)",
        "CREATE INDEX idx_photos_taken ON photos(taken, id)",
        "CREATE INDEX idx_photos_year ON photos(year, taken, id)",
        "CREATE INDEX idx_faces_photo_id ON faces(photo_id)",
        "CREATE INDEX idx_faces_name ON faces(name)",
        # Identify Faces filters on `excluded` and `name` together, on every load. Leading with `excluded` answers a count of
        # the excluded bucket from the index alone, without touching rows that carry a 2 KB embedding.
        "CREATE INDEX idx_faces_identify ON faces(excluded, name)",
        # A person read by id: `WHERE tag_id = ?` needs these, and the pairs of name and id come out of idx_faces_person.
        "CREATE INDEX idx_faces_person ON faces(name, tag_id)",
        "CREATE INDEX idx_faces_tag ON faces(tag_id)",
        "CREATE INDEX idx_photo_people_name ON photo_people(name)",
        "CREATE INDEX idx_photo_people_tag ON photo_people(tag_id, photo_id)",
        "CREATE INDEX idx_tag_taxonomy_tag ON tag_taxonomy(tag)",
        "CREATE INDEX idx_change_rows_change ON change_rows(change_id)",
        "CREATE INDEX idx_change_rows_row ON change_rows(table_name, row_key)",
        "CREATE INDEX idx_changes_status ON changes(status)",
        "CREATE INDEX idx_change_files_change ON change_files(change_id)",
        "CREATE INDEX idx_job_runs_job ON job_runs(job, library, id)",
        # A tag's photos, by one seek, and covering: the photo ids come out of the index.
        "CREATE INDEX idx_photo_tags_tag ON photo_tags(tag_id, photo_id)",
        "CREATE INDEX idx_folders_parent ON folders(parent_id)",
        "CREATE INDEX idx_photo_folder_folder ON photo_folder(folder_id)",
        # A crop, an embedding, a person's line, a suggestion and the derived rows go with their photo, face or node, on any
        # connection: only one connection in the app turns foreign keys on, so ON DELETE CASCADE alone would leave them behind.
        "CREATE TRIGGER face_crops_go_with_their_face AFTER DELETE ON faces"
        " BEGIN DELETE FROM face_crops WHERE face_id = OLD.id; END",
        "CREATE TRIGGER embeddings_go_with_their_photo AFTER DELETE ON photos"
        " BEGIN DELETE FROM embeddings WHERE photo_id = OLD.id; END",
        "CREATE TRIGGER photo_people_go_with_their_photo AFTER DELETE ON photos"
        " BEGIN DELETE FROM photo_people WHERE photo_id = OLD.id; END",
        "CREATE TRIGGER suggestions_go_with_their_photo AFTER DELETE ON photos"
        " BEGIN DELETE FROM suggestions WHERE photo_id = OLD.id; END",
        "CREATE TRIGGER derived_go_with_their_photo AFTER DELETE ON photos BEGIN"
        " DELETE FROM photo_tags WHERE photo_id = OLD.id; DELETE FROM photo_folder WHERE photo_id = OLD.id; END",
        "CREATE TRIGGER photo_tags_go_with_their_node AFTER DELETE ON tag_taxonomy"
        " BEGIN DELETE FROM photo_tags WHERE tag_id = OLD.id; END",
        # The backstop for a person that faces name: the DELETE of a node of the tag tree a face names aborts, whichever
        # connection deletes it (an old checkout, a script, an undo). The tree edits that delete a person the right way
        # unname or repoint their faces first, so the trigger sees nothing.
        "CREATE TRIGGER person_tag_not_deleted_while_named BEFORE DELETE ON tag_taxonomy"
        " WHEN EXISTS (SELECT 1 FROM faces WHERE tag_id = OLD.id)"
        " BEGIN SELECT RAISE(ABORT, 'person_tag_not_deleted_while_named'); END",
    ):
        conn.execute(statement)
    # The word index a search matches words in (two contentless FTS5 tables and the trigger that takes a deleted photo's rows),
    # and the two indexes a library view orders by file name and by caption with: expressions of built-in functions, so nothing
    # writes them but SQLite (tagpup.store.search_index, library_view).
    from tagpup.store import library_view   # the store imports this module
    for statement in search_index.CREATE:
        conn.execute(statement)
    conn.execute("CREATE INDEX %s ON photos(%s COLLATE NOCASE, id)" % (library_view.NAME_INDEX, library_view.name_sql("path")))
    conn.execute("CREATE INDEX %s ON photos(%s COLLATE NOCASE, id)" % (library_view.CAPTION_INDEX,
                                                                     library_view.caption_sql("captions")))
    # What moves each generation (tagpup.store.generations). Faces: whatever changes who a face is -- a crop being cached is not
    # that. The tree: any node's path, name, place or face flag. Photos: any change to a row, and to a photo's people.
    for name, table, update in (("faces", "faces", "UPDATE OF name, name_source, excluded, embedding, photo_id, tag_id"),
                                ("taxonomy", "tag_taxonomy", "UPDATE OF tag, name, parent_id, has_face"),
                                ("photos", "photos", "UPDATE")):
        conn.execute("INSERT INTO generations (name, value) VALUES (?, 0)", (name,))
        bump = "BEGIN UPDATE generations SET value = value + 1 WHERE name = '%s'; END" % name
        for event, when in (("insert", "INSERT"), ("delete", "DELETE"), ("update", update)):
            conn.execute("CREATE TRIGGER generation_%s_%s AFTER %s ON %s %s" % (name, event, when, table, bump))
    for event in ("insert", "delete"):
        conn.execute("CREATE TRIGGER generation_photos_people_%s AFTER %s ON photo_people"
                     " BEGIN UPDATE generations SET value = value + 1 WHERE name = 'photos'; END" % (event, event.upper()))
    # Paths compare the way the filesystem does (paths.sql_equals): without case on Windows. An equality under a collation
    # can only use an index declared with it.
    if paths.COLLATE != "BINARY":
        conn.execute("CREATE INDEX idx_photos_path_nocase ON photos(path COLLATE %s)" % paths.COLLATE)


# ---- What a migration holds true before it commits ----------------------------------------

#: The runner's own tables: it writes them as it records each migration.
RUNNER_TABLES = ("schema_version", "changes", "change_rows")

#: Tables any migration may change and nothing records: the counters its triggers move
#: (tagpup.store.generations); every derived table (derived.ALL: each photo's people, the folders, the word index); and the
#: shadow tables FTS5 keeps for the word index (search_index.SHADOWS), which SQLite writes and on a virtual one of which no
#: trigger can be made.
UNWATCHED = ("generations",) + derived.ALL + search_index.SHADOWS


class CheckFailed(RuntimeError):
    """A check a migration names, or one its kind implies, found something wrong before it
    committed. Everything it did is rolled back. `check` is the check's name, `problems`
    what it found: tables, counts and keys, never values."""

    def __init__(self, check, problems, migration=None):
        self.check, self.problems, self.migration = check, list(problems), migration
        super().__init__(self._text())

    def _text(self):
        shown = "; ".join(self.problems[:5])
        if len(self.problems) > 5:
            shown += "; and %d more" % (len(self.problems) - 5)
        where = ("Migration %d (%s) was not applied" % (self.migration.version, self.migration.name)
                 if self.migration else "Nothing was changed")
        return "%s: its check %r failed: %s" % (where, self.check, shown)

    def of(self, migration):
        """This failure, naming the migration it stopped."""
        self.migration = migration
        self.args = (self._text(),)
        return self


def _tables_now(conn):
    return [name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            if not name.startswith("sqlite_")]


def _quoted(name):
    return '"%s"' % name.replace('"', '""')


def _literal(text):
    return "'%s'" % text.replace("'", "''")


def _count(conn, table):
    return conn.execute("SELECT COUNT(*) FROM %s" % _quoted(table)).fetchone()[0]


def _require(check, problems):
    if problems:
        raise CheckFailed(check, problems)


class Check:
    """One thing a migration holds true. `before` reads, in the migration's transaction,
    what `after` compares with; `after` returns what is wrong, [] when nothing is."""
    name = ""

    def before(self, conn, migration):
        return None

    def after(self, conn, migration, state):
        return []


class RowsKept(Check):
    """The tables named -- without names, every table the library had but those in `but`
    and those the migration drops -- have as many rows after as before.

    Without names, an additive migration's are only the tables it touches: the runner's
    watch refuses one that changed a row anywhere else, and counting every table, twice,
    took 26 s on the owner's library under the write lock, most of it face_crops
    (docs/findings.md, #272)."""

    def __init__(self, *tables, but=()):
        self.tables, self.but = tables, tuple(but)
        self.name = "rows kept" + (" in " + ", ".join(tables) if tables else "")

    def before(self, conn, migration):
        present = set(_tables_now(conn))
        tables = self.tables
        if not tables:
            among = migration.touches if migration.kind == ADDITIVE else present
            tables = sorted(t for t in among if t not in RUNNER_TABLES and t not in self.but)
        return {table: _count(conn, table) for table in tables if table in present}

    def after(self, conn, migration, state):
        present = set(_tables_now(conn))
        problems = []
        for table, was in state.items():
            if table not in present:
                if self.tables:
                    problems.append("%s is gone" % table)
                continue
            now = _count(conn, table)
            if now != was:
                problems.append("%s had %d row(s) and has %d" % (table, was, now))
        return problems


def _violations(conn, tables):
    """Counter of (table, parent) -> rows of `tables`, and of every table naming one of
    them, whose foreign key names a row that is not there (PRAGMA foreign_key_check)."""
    present = set(_tables_now(conn))
    named = {t for t in tables if t in present}
    checked = set(named)
    for table in present:
        if any(row[2] in named for row in conn.execute("PRAGMA foreign_key_list(%s)" % _quoted(table))):
            checked.add(table)
    found = collections.Counter()
    for table in sorted(checked):
        for row in conn.execute("PRAGMA foreign_key_check(%s)" % _quoted(table)):
            found[(row[0], row[2])] += 1
    return found


def _worse(before, after):
    return ["%d row(s) of %s name a row of %s that is not there" % (after[key] - before.get(key, 0), key[0], key[1])
            for key in sorted(after) if after[key] > before.get(key, 0)]


class ForeignKeys(Check):
    """PRAGMA foreign_key_check on the tables the migration touches and every table naming
    one of them: no row names a row that is not there, but those that already did. The
    runner writes with foreign keys off, so SQLite would not say."""
    name = "foreign keys"

    def before(self, conn, migration):
        return _violations(conn, migration.touches)

    def after(self, conn, migration, state):
        return _worse(state, _violations(conn, migration.touches))


class Integrity(Check):
    """PRAGMA quick_check on each table the migration touches: its pages, its rows and
    their constraints."""
    name = "integrity"

    def after(self, conn, migration, state):
        present = set(_tables_now(conn))
        problems = []
        for table in migration.touches:
            if table in present:
                found = [row[0] for row in conn.execute("PRAGMA quick_check(%s)" % _quoted(table))]
                if found != ["ok"]:
                    problems += ["%s: %s" % (table, text) for text in found[:5]]
        return problems


STANDARD = (ForeignKeys(), Integrity())


def same_stored(a, b):
    """Equal as SQLite stores them: 1 is not 1.0, nor b'1' '1'. The journal's comparison of a row with what a change read is
    this one."""
    return type(a) is type(b) and a == b


class _Watch:
    """Every row of every table the library has, as a migration changes it: TEMP triggers
    on each, which the connection alone sees and which go with the transaction if it is
    rolled back. What SQLite's session extension records, which is reachable from Python
    only through APSW (tagpup.store.journal)."""

    TABLE = "tagpup_migration_watch"

    def __init__(self, conn):
        self.conn = conn
        self.columns = {t: table_columns(conn, t) for t in _tables_now(conn)
                        if t not in RUNNER_TABLES and t not in UNWATCHED}
        conn.execute("CREATE TEMP TABLE %s (seq INTEGER PRIMARY KEY, action TEXT NOT NULL, tbl TEXT NOT NULL,"
                     " rid INTEGER, col TEXT, old, new)" % self.TABLE)
        self.triggers = []
        for number, table in enumerate(sorted(self.columns)):
            self._install(number, table, self.columns[table])

    def _install(self, number, table, columns):
        into = "INSERT INTO %s (action, tbl, rid, col, old, new)" % self.TABLE
        name = _literal(table)
        update = ["%s SELECT 'rekey', %s, OLD.rowid, NULL, NULL, NULL WHERE OLD.rowid IS NOT NEW.rowid;"
                  % (into, name)]
        delete = []
        for column in columns:
            q = _quoted(column)
            update.append("%s SELECT 'update', %s, OLD.rowid, %s, OLD.%s, NEW.%s"
                          " WHERE OLD.%s IS NOT NEW.%s OR typeof(OLD.%s) != typeof(NEW.%s);"
                          % (into, name, _literal(column), q, q, q, q, q, q))
            delete.append("%s VALUES ('delete', %s, OLD.rowid, %s, OLD.%s, NULL);" % (into, name, _literal(column), q))
        insert = ["%s VALUES ('insert', %s, NEW.rowid, NULL, NULL, NULL);" % (into, name)]
        for event, body in (("INSERT", insert), ("UPDATE", update), ("DELETE", delete)):
            trigger = "tagpup_watch_%d_%s" % (number, event.lower())
            self.conn.execute("CREATE TEMP TRIGGER %s AFTER %s ON main.%s BEGIN %s END"
                              % (trigger, event, _quoted(table), " ".join(body)))
            self.triggers.append(trigger)

    def finish(self):
        """([(table, rowid, before, after)] of every row not what it was, in the order it
        was first written, and the tables a row of which moved to another rowid). `before`
        is None for a row the migration made, `after` for one it deleted; an update's
        `before` holds the columns it changed, a deleted row's every column. The triggers
        and their table go."""
        rows, order, moved = {}, [], set()
        for action, table, rid, column, old in self.conn.execute(
                "SELECT action, tbl, rid, col, old FROM temp.%s ORDER BY seq" % self.TABLE):
            if action == "rekey":
                moved.add(table)
                continue
            entry = rows.get((table, rid))
            if entry is None:
                entry = rows[(table, rid)] = (action, {})
                order.append((table, rid))
            if action != "insert":
                entry[1].setdefault(column, old)
        for trigger in self.triggers:
            self.conn.execute("DROP TRIGGER IF EXISTS temp.%s" % trigger)
        self.conn.execute("DROP TABLE temp.%s" % self.TABLE)

        present = set(_tables_now(self.conn))
        by_table = collections.defaultdict(list)
        for table, rid in order:
            by_table[table].append(rid)
        now = {}
        for table, rids in by_table.items():
            if table not in present:
                continue
            columns = table_columns(self.conn, table)
            for start in range(0, len(rids), 500):
                chunk = rids[start:start + 500]
                for row in self.conn.execute("SELECT rowid, %s FROM %s WHERE rowid IN (%s)" % (
                        ", ".join(_quoted(c) for c in columns), _quoted(table), ",".join("?" * len(chunk))), chunk):
                    now[(table, row[0])] = dict(zip(columns, row[1:]))
        seen = []
        for table, rid in order:
            first, before = rows[(table, rid)]
            after = now.get((table, rid))
            if first == "insert":
                if after is not None:
                    seen.append((table, rid, None, after))
            elif after is None:
                seen.append((table, rid, before, None))
            else:
                changed = {c: v for c, v in before.items() if c in after and not same_stored(v, after[c])}
                if changed:
                    seen.append((table, rid, changed, after))
        return seen, sorted(moved)


def _shape(conn):
    return {table: table_columns(conn, table) for table in _tables_now(conn)}


def _dropped(conn, shape):
    """What of `shape` -- tables and their columns -- the library no longer has."""
    now = _shape(conn)
    problems = []
    for table, columns in sorted(shape.items()):
        if table not in now:
            problems.append("%s is gone" % table)
        else:
            problems += ["%s.%s is gone" % (table, c) for c in columns if c not in now[table]]
    return problems


def _tally(seen, moved):
    """'<table>: n inserted, n updated, n deleted' of each table rows of which changed."""
    counts = collections.defaultdict(collections.Counter)
    for table, _rid, before, after in seen:
        counts[table]["inserted" if before is None else "deleted" if after is None else "updated"] += 1
    problems = ["%s: %s" % (table, ", ".join("%d %s" % (n, what) for what, n in sorted(c.items())))
                for table, c in sorted(counts.items())]
    return problems + ["%s: a row moved to another rowid" % table for table in moved]


#: The key the face vectors every library held before migration 33 are kept under: FaceNet's, as the faces.model setting
#: names it (tagpup.core.validation.MTCNN_FACENET). Spelled here, not imported: a migration is frozen.
FACENET_KEY = "mtcnn-facenet"

#: FaceNet's vector: 512 float32, the length every face's embedding had in the three live libraries (2026-10-18).
FACENET_BYTES = 2048


class FaceVectorsCopied(Check):
    """Migration 33's own: before, every face holds FaceNet's vector (a blob of FACENET_BYTES), or nothing is changed; after,
    `face_embeddings` holds one row under FACENET_KEY for each face there was, and `faces` holds no vector."""
    name = "every face's vector copied"

    def before(self, conn, migration):
        bad = conn.execute("SELECT COUNT(*) FROM faces WHERE typeof(embedding) != 'blob' OR LENGTH(embedding) != ?",
                           (FACENET_BYTES,)).fetchone()[0]
        _require(self.name, ["%d face(s) hold no vector of FaceNet's length (%d bytes), which the migration would file as "
                             "FaceNet's: nothing was changed; restore the library from a snapshot taken before they were "
                             "written, or remove those faces, and open it again" % (bad, FACENET_BYTES)] if bad else [])
        return _count(conn, "faces")

    def after(self, conn, migration, state):
        problems = []
        copied = conn.execute("SELECT COUNT(*) FROM face_embeddings WHERE model = ?", (FACENET_KEY,)).fetchone()[0]
        if copied != state:
            problems.append("%d face(s) and %d vector(s) under %s" % (state, copied, FACENET_KEY))
        if "embedding" in table_columns(conn, "faces"):
            problems.append("faces.embedding is still there")
        return problems


def _face_vectors_in_a_table_of_their_own(conn):
    """Migration 33 (owner, 2026-10-16 and 2026-10-18): each face's vector moves to `face_embeddings`, keyed by the face and the
    face model that made it, FaceNet's for every one a library holds (FACENET_KEY; FaceVectorsCopied refuses a face whose vector
    is not FaceNet's length), and `faces.embedding` is dropped: a vector has one home, and another model's sit beside it. A
    face's vectors go with the face (a trigger, as its crop does), and a vector written or removed moves the faces generation
    as a face's name does. With it the two drops parked on 2026-10-15: `faces_pending`, which nothing reads or writes (0 rows in
    the three live libraries), and `idx_faces_name`, the first column of `idx_faces_person (name, tag_id)`, which serves every
    lookup by name in its place (#1472). No statement says IF EXISTS: every library at 32 has what it drops. One transaction
    (the runner's): interrupted at any statement, nothing of it is committed and the library is at 32."""
    conn.execute("DROP TABLE faces_pending")
    conn.execute("DROP INDEX idx_faces_name")
    conn.execute("CREATE TABLE face_embeddings (face_id INTEGER NOT NULL REFERENCES faces(id) ON DELETE CASCADE,"
                 " model TEXT NOT NULL, vector BLOB NOT NULL, PRIMARY KEY (face_id, model))")
    copied = conn.execute("INSERT INTO face_embeddings (face_id, model, vector) SELECT id, ?, embedding FROM faces ORDER BY id",
                          (FACENET_KEY,)).rowcount
    conn.execute("CREATE TRIGGER face_embeddings_go_with_their_face AFTER DELETE ON faces"
                 " BEGIN DELETE FROM face_embeddings WHERE face_id = OLD.id; END")
    # The faces generation's update trigger names the column, and SQLite drops a column a trigger names without a word: made
    # again without it, before the drop.
    bump = "BEGIN UPDATE generations SET value = value + 1 WHERE name = 'faces'; END"
    conn.execute("DROP TRIGGER generation_faces_update")
    conn.execute("CREATE TRIGGER generation_faces_update AFTER UPDATE OF name, name_source, excluded, photo_id, tag_id ON faces "
                 + bump)
    for event in ("insert", "update", "delete"):
        conn.execute("CREATE TRIGGER generation_face_embeddings_%s AFTER %s ON face_embeddings %s" % (event, event.upper(), bump))
    conn.execute("ALTER TABLE faces DROP COLUMN embedding")
    return {"face vectors": copied}


def _photo_fingerprints(conn):
    """Migration 34 (owner, 2026-10-24; docs/PHASE6_DESIGN.md, section 7): `photo_fingerprints`, one row for each photo whose
    picture has been fingerprinted -- the key of the way it was taken (`upright-sha256-1`) and the hash -- a fact about the
    picture, which a bake writes into the file and the read side compares. No foreign key and no trigger, as `faces_detected`:
    a row whose photo is gone is read as none, a photo's id never being handed out again. Spelled here, not imported from
    tagpup.store.photo_fingerprints: a migration is frozen. Additive: a new table, empty, and nothing that was there changes."""
    conn.execute("CREATE TABLE photo_fingerprints (photo_id INTEGER PRIMARY KEY, key TEXT NOT NULL, hash BLOB NOT NULL)")


def _vector_stamps_covered(conn):
    """Migration 35 (owner, 2026-10-27; docs/PLAN_KEEP_IN_STEP.md, cut 1c): an index on `embeddings` (photo_id, model, mtime,
    size), so the vector-stamp join every sync and index start makes (store.photos.stamps, `vector_stamps`) is answered from
    the index alone and reads no vector: 1.2 to 5.1 s cold on photo_index with the vectors read, 0.26 s without. Spelled here,
    not imported: a migration is frozen. Additive: an index, and nothing that was there changes."""
    conn.execute("CREATE INDEX idx_embeddings_stamp ON embeddings (photo_id, model, mtime, size)")


def _runs_nest_and_say_how_far(conn):
    """Migration 36 (owner, 2026-10-28; DECISIONS, "ACTIVITY REWORK"; docs/PLAN_ACTIVITY.md, B2): three columns of
    `job_runs` -- `parent`, the run that queued this one; `heartbeat`, when it last said how far it got; `progress`, JSON
    counts and a phase from a fixed vocabulary, never a path (tagpup.services.job_runs.progress) -- and an index by parent,
    so a run's children are found without a scan. Every row that was there holds NULL in each, which reads as no parent and
    no progress. Spelled here, not imported: a migration is frozen. Additive: three columns added at the end and an index;
    `job_runs` is no table the journal keys, so a change made at 35 stays undoable (journal.schema_gap_blocker)."""
    conn.execute("ALTER TABLE job_runs ADD COLUMN parent INTEGER")
    conn.execute("ALTER TABLE job_runs ADD COLUMN heartbeat TEXT")
    conn.execute("ALTER TABLE job_runs ADD COLUMN progress TEXT")
    conn.execute("CREATE INDEX idx_job_runs_parent ON job_runs(parent)")


def _photos_know_their_kind_and_a_patch_is_recorded(conn):
    """Migration 37 (owner, 2026-11-02; DECISIONS, "VIDEO: THE OWNERS' PLANS AND THE OWNER'S ANSWERS", 4): `photos.kind`,
    'photo' or 'video' and nothing else (the CHECK), 'photo' in every row there was and in every row a writer inserts without
    naming it -- Files decides it once from the extension, in a later merge, and every reader reads the column; and the
    journal's write-ahead record of an in-place patch of a file, `change_files.patch` (JSON, the byte ranges the patch
    writes) and `patch_before` (the bytes those ranges held, saved before the patch and erased when the row leaves `writing`:
    a crash record, not a second undo), NULL in every row there was. Spelled here, not imported: a migration is frozen.
    Additive: three columns added at the end; a constant default rewrites no row (SQLite answers it from the schema for a row
    stored without it), and the CHECK reads each photo once to test it."""
    conn.execute("ALTER TABLE photos ADD COLUMN kind TEXT NOT NULL DEFAULT 'photo' CHECK (kind IN ('photo', 'video'))")
    conn.execute("ALTER TABLE change_files ADD COLUMN patch TEXT")
    conn.execute("ALTER TABLE change_files ADD COLUMN patch_before BLOB")


def _a_clips_frames_beside_its_vector(conn):
    """Migration 38 (owner, 2026-11-06; DECISIONS, "MIGRATION 38: A CLIP'S FRAMES BESIDE ITS VECTOR"): `embedding_frames`,
    a clip's frames 1 to 4 under one photo model, beside its frame 0, which is its row in `embeddings` and carries the stamp:
    a clip is matched on its best frame. The key of `embeddings` is not widened, which would rewrite every photo's vector.
    A frame never outlives its vector: two triggers take a photo's frames with the photo and a vector's with the vector
    (forgotten, retired); a vector replaced (INSERT OR REPLACE fires no delete trigger) has its frames replaced by its one
    writer, store.embeddings.put. Spelled here, not imported: a migration is frozen. Additive: a new table, empty, and
    two triggers; nothing that was there changes."""
    conn.execute("CREATE TABLE embedding_frames (photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,"
                 " model TEXT NOT NULL, frame INTEGER NOT NULL, vector BLOB NOT NULL, PRIMARY KEY (photo_id, model, frame))")
    conn.execute("CREATE TRIGGER embedding_frames_go_with_their_photo AFTER DELETE ON photos"
                 " BEGIN DELETE FROM embedding_frames WHERE photo_id = OLD.id; END")
    conn.execute("CREATE TRIGGER embedding_frames_go_with_their_vector AFTER DELETE ON embeddings"
                 " BEGIN DELETE FROM embedding_frames WHERE photo_id = OLD.photo_id AND model = OLD.model; END")


def _a_photo_knows_its_picture_size(conn):
    """Migration 39 (owner, 2026-11-09; DECISIONS, "MIGRATION 39: A PHOTO'S PICTURE SIZE"): `photos.width` and `height`, the
    picture's size in its stored pixels, the frame its face boxes are in (images.picture_size, read from the header by the
    index of the photo), so that every "face in the background" rule can ask the share of the picture's shorter side a
    face takes (clustering.is_background). NULL in every row there was, which reads as a size not read: no row holds one
    to fill it from (raw_metadata names none), and the rows there were are filled by a one-off script that reads each
    file's header, never here. A clip keeps NULL. And `idx_photo_people_name` goes: no statement needs it (the pairs of
    name and id, person_ids._pairs, read photo_people faster without it, 26 ms against 38 on photo_index, 2026-11-09).
    And `idx_photos_clips`, the clips' ids alone (a partial index, `WHERE kind = 'video'`), which a library view's clip
    statement and its count under the Videos filter read instead of a scan of photos (#2644; DECISIONS 2026-11-08, "THE
    PARTIAL INDEX ON CLIPS RIDES WITH THE NEXT MIGRATION THAT HAS ITS OWN REASON"; owner 2026-11-09: in 39). Spelled here,
    not imported: a migration is frozen. Additive: two columns added at the end, NULL in every row there was, an index
    dropped and one made, which move no row."""
    conn.execute("ALTER TABLE photos ADD COLUMN width INTEGER")
    conn.execute("ALTER TABLE photos ADD COLUMN height INTEGER")
    conn.execute("DROP INDEX idx_photo_people_name")
    conn.execute("CREATE INDEX idx_photos_clips ON photos(id) WHERE kind = 'video'")


def _a_photo_knows_its_camera(conn):
    """Migration 40 (owner, 2026-12-09; DECISIONS, "A DERIVED COLUMN'S MIGRATION FILLS IT BY TODAY'S RULE";
    docs/plans/camera-column.md): `photos.camera` and `lens`, the photo's camera and lens as photo_meta.gear names them, NULL
    for none ("" is never stored), so a selection's tally, a camera search and a Time shift's photos by camera read an index
    (`idx_photos_camera ON photos(camera, lens)`) instead of every photo's metadata. Filled here from each row's stored
    raw_metadata (no file is opened), through TODAY's rule (store.photos.gear_of, photo_meta.gear): the recorded exception
    to "a migration is frozen" -- a derived column's right value is today's rule's at any later date, and every later write
    re-derives it (store.photos.date_photos). Additive: two columns added at the end and filled, which the runner's watch
    (made on the columns there were) does not see, and an index, which moves no row. Returns how many rows it filled."""
    from tagpup.store import photos as store_photos   # today's rule (the exception above); it imports nothing of this
    conn.execute("ALTER TABLE photos ADD COLUMN camera TEXT")
    conn.execute("ALTER TABLE photos ADD COLUMN lens TEXT")
    conn.execute("CREATE INDEX idx_photos_camera ON photos(camera, lens)")
    filled, last = 0, -1
    while True:
        chunk = conn.execute("SELECT id, raw_metadata FROM photos WHERE id > ? ORDER BY id LIMIT 2000", (last,)).fetchall()
        if not chunk:
            return {"photos named a camera or a lens": filled}
        last = chunk[-1][0]
        named = [gear + (photo_id,) for photo_id, gear in ((photo_id, store_photos.gear_of(raw_json))
                                                            for photo_id, raw_json in chunk) if gear.camera or gear.lens]
        conn.executemany("UPDATE photos SET camera = ?, lens = ? WHERE id = ?", named)
        filled += len(named)


def _a_change_names_who_made_it(conn):
    """Migration 41 (owner, 2026-12-11; docs/plans/logins-roles-and-public-access.md, "Who made a change", "Steady state,
    migration, one-offs"): `changes.actor` and `job_runs.actor`, the login of the person signed in at the remote door who
    made the change or started the run (tagpup.core.actor), NULL for this PC -- and in every row there was, which reads
    "this PC, or before accounts". No backfill. Spelled here, not imported: a migration is frozen. Additive: two columns
    added at the end; neither table is one the journal keys, so a change made at 40 stays undoable."""
    conn.execute("ALTER TABLE changes ADD COLUMN actor TEXT")
    conn.execute("ALTER TABLE job_runs ADD COLUMN actor TEXT")


def _a_library_names_the_oldest_code_that_may_open_it(conn):
    """Migration 42 (owner, 2026-12-27; docs/plans/server-install-and-updates.md, D1): `schema_version.oldest_reader`, the
    oldest code (by its LATEST) that may open the library, which the runner writes in the record of each step that raises
    it, from this one on (READER_SINCE). NULL in every row there was: no code before 42 reads the number. Additive: one
    column on the runner's own table, which the journal does not key."""
    conn.execute("ALTER TABLE schema_version ADD COLUMN oldest_reader INTEGER")


def _a_change_names_who_undid_it(conn):
    """Migration 43 (owner, 2026-12-31: "Record + redo (Recommended)"; docs/plans/door-hardening.md, DC2):
    `changes.undone_by`, who undid a change, written beside `undone` by the undo (tagpup.store.file_journal.undone_by): the
    login of the person signed in at the remote door, or file_journal.UNDONE_HERE for this PC. NULL in every row there was,
    and in a row older code undoes, which reads "not recorded". No backfill: who undid a change before it is not known.
    Spelled here, not imported: a migration is frozen. Additive: one column at the end of a table the journal does not
    key, so a change made at 42 stays undoable."""
    conn.execute("ALTER TABLE changes ADD COLUMN undone_by TEXT")


MIGRATIONS = (
    Migration(BASELINE, "the baseline: a new library, as migration 32 left one", _baseline, ADDITIVE,
              "makes every table, index and trigger of a new library in one transaction; a library below it is refused, not "
              "converted (steps 1 to 32 were deleted on 2026-10-15)",
              (),
              (RowsKept(),) + STANDARD),
    # Among what it touches, `faces` (rewritten without its vectors) and `face_embeddings`: the foreign keys of each and of
    # every table naming them, and their integrity. Every table's rows are counted (RowsKept), and every vector (its own check).
    Migration(33, "face vectors in face_embeddings", _face_vectors_in_a_table_of_their_own, DESTRUCTIVE,
              "drops faces.embedding once each vector is copied under FaceNet's key, and drops faces_pending (empty in every "
              "live library) and a redundant index; one backup first, no undo",
              ("faces_pending", "faces", "face_embeddings"),
              (RowsKept(but=("faces_pending",)), FaceVectorsCopied()) + STANDARD),
    Migration(34, "photo fingerprints", _photo_fingerprints, ADDITIVE,
              "adds the empty table photo_fingerprints, one row a photo, no foreign key; nothing that was there changes, so "
              "no backup",
              ("photo_fingerprints",),
              (RowsKept(but=("photo_fingerprints",)),) + STANDARD),
    # It touches no table (Migration, `touches`): an index moves no row. The watch holds every row as it was, and
    # `embeddings` is counted by name.
    Migration(35, "the vector stamps in an index", _vector_stamps_covered, ADDITIVE,
              "adds idx_embeddings_stamp on embeddings (photo_id, model, mtime, size), so a sync reads no vector; nothing "
              "that was there changes, so no backup",
              (),
              (RowsKept("embeddings"),) + STANDARD),
    # It names `job_runs`, which the journal does not key: a change made at 35 stays undoable. The watch holds every row as
    # it was (an added column is NULL in each, which the watch's triggers, made on the columns there were, do not see).
    Migration(36, "runs nest and say how far they got", _runs_nest_and_say_how_far, ADDITIVE,
              "adds job_runs.parent, heartbeat and progress (NULL in every row there was) and an index by parent; nothing "
              "that was there changes, so no backup",
              ("job_runs",),
              (RowsKept(),) + STANDARD),
    # It names `change_files`, which the journal does not key, and not `photos` (Migration, `touches`), whose rows it does
    # not move: every photo row there was is a photo (no path of the three libraries had a video's extension, counted
    # 2026-11-02), so a row an undo puts back without the column is one, as the default says. The watch holds every row as
    # it was; `photos` is counted by name.
    Migration(37, "photos know their kind; a patch is recorded before it is written", _photos_know_their_kind_and_a_patch_is_recorded,
              ADDITIVE,
              "adds photos.kind ('photo' in every row there was) and change_files.patch and patch_before (NULL in every row "
              "there was); nothing that was there changes, so no backup",
              ("change_files",),
              (RowsKept("photos", "change_files"),) + STANDARD),
    # It touches no table (Migration, `touches`): `embedding_frames` is new and empty, and its triggers move no row; a
    # change made at 37 that put back a clip's vector puts it back with no frames, as it was. The watch holds every row as
    # it was, and `embeddings` is counted by name.
    Migration(38, "a clip's frames beside its vector", _a_clips_frames_beside_its_vector, ADDITIVE,
              "adds the empty table embedding_frames, a clip's frames 1 to 4 beside its vector, and the triggers that take "
              "them with the photo or the vector; nothing that was there changes, so no backup",
              (),
              (RowsKept("embeddings"),) + STANDARD),
    # It touches no table (Migration, `touches`): two columns NULL in every row there was, which is what a row put back by
    # the undo of a change made at 38 means (a size not read), and an index dropped and one made, which move no row. The
    # watch holds every row as it was; `photos` and `photo_people` are counted by name.
    Migration(39, "a photo knows its picture size", _a_photo_knows_its_picture_size, ADDITIVE,
              "adds photos.width and height (NULL in every row there was), drops idx_photo_people_name, which no "
              "statement needs, and makes idx_photos_clips, the clips' ids; nothing that was there changes, so no backup",
              (),
              (RowsKept("photos", "photo_people"),) + STANDARD),
    # It touches no table (Migration, `touches`): the two columns it fills are derived, and a row put back by the undo of a
    # change made at 39 (without them) is filled again in that undo's transaction (journal._derive, store.photos.date_photos;
    # journal.DERIVED_COLUMNS), so a change made at 39 stays undoable. The watch holds every row as it was in the columns
    # there were; `photos` is counted by name.
    Migration(40, "a photo knows its camera", _a_photo_knows_its_camera, ADDITIVE,
              "adds photos.camera and lens and idx_photos_camera, and fills the two from each row's stored metadata by "
              "today's photo_meta.gear (no file opened); nothing that was there changes, so no backup",
              (),
              (RowsKept("photos"),) + STANDARD),
    # It touches no table (Migration, `touches`): a column NULL in every row there was, which is what the journal's own
    # record and a run's mean for this PC; neither `changes` nor `job_runs` is keyed by the journal. The watch holds every
    # row as it was; both are counted by name.
    Migration(41, "a change names who made it", _a_change_names_who_made_it, ADDITIVE,
              "adds changes.actor and job_runs.actor (NULL in every row there was: this PC, or before accounts); nothing "
              "that was there changes, so no backup",
              (),
              (RowsKept("changes", "job_runs"),) + STANDARD),
    # It touches no table (Migration, `touches`): a column on the runner's own table, NULL in every row there was. Its own
    # record writes 42, so every library reads 42, and the code before it refuses a library at 42 by its version, as that
    # code refuses any newer library (the one-way step; owner, 2026-12-27). `schema_version` is counted by name.
    Migration(42, "a library names the oldest code that may open it", _a_library_names_the_oldest_code_that_may_open_it,
              ADDITIVE,
              "adds schema_version.oldest_reader (NULL in every row there was), which the runner writes for each step the "
              "code before it cannot read; nothing that was there changes, so no backup",
              (),
              (RowsKept("schema_version"),) + STANDARD),
    # It touches no table (Migration, `touches`): a column NULL in every row there was, which reads "not recorded", as it
    # reads in a row the code before it undoes -- so that code may go on opening the library (older_writes), its undo
    # leaving the column NULL. `changes` is counted by name.
    Migration(43, "a change names who undid it", _a_change_names_who_undid_it, ADDITIVE,
              "adds changes.undone_by (NULL in every row there was: not recorded); nothing that was there changes, so no "
              "backup",
              (),
              (RowsKept("changes"),) + STANDARD,
              older_writes="the undo of a change, which writes who undid it beside when (tagpup.store.file_journal."
                           "undone_by); an undo by the code before it leaves the column NULL, which reads \"not recorded\""),
)

LATEST = MIGRATIONS[-1].version


def _has_tables(conn):
    """Has the library on `conn` any table but the record of its migrations: is it made, or an empty file?"""
    return bool([t for t in _tables_now(conn) if t != "schema_version"])


def version(conn):
    """The last migration applied to the library on `conn`; 0 for none."""
    try:
        row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
    except sqlite3.OperationalError:
        return 0
    return row[0] or 0


#: The first step whose record may say the oldest code that may open the library (it adds `oldest_reader`): the runner
#: writes the number from it on, in the transaction that records a step that raises it.
READER_SINCE = 42


def oldest_reader(conn):
    """The oldest code (by its LATEST) that may open the library on `conn`: the largest number its steps recorded. Asked
    only of a library above the judging code's LATEST (`_judged_on`), which went through READER_SINCE; a read that fails
    raises."""
    return conn.execute("SELECT MAX(oldest_reader) FROM schema_version").fetchone()[0]


#: What `opens` says of a library and a version of the code.
OPENS, MIGRATES, NEWER, TOO_OLD = "opens", "migrates", "newer", "too old"


def opens(found, reader, baseline, latest):
    """The one judge of whether code whose schema runs from `baseline` to `latest` opens a library at schema `found` whose
    oldest reader is `reader` (oldest_reader; asked only when `found` > `latest`, else None):

    - OPENS: as it is, nothing migrated: at the code's version, or newer by steps that only added (Migration.older_writes),
      which older code may read and write;
    - MIGRATES: behind the code, which brings it forward (ensure);
    - NEWER: a newer TagPup migrated it with a step this code cannot read;
    - TOO_OLD: below the baseline, which nothing brings forward. A file not made yet is at 0 too: only its caller can tell
      one being made from one that is old (`_has_tables`).

    Pure: the schema's own callers pass this version's numbers, the updater a release manifest's."""
    if found < baseline:
        return TOO_OLD
    if found < latest:
        return MIGRATES
    if found == latest or reader <= latest:
        return OPENS
    return NEWER


def _judged_on(conn, baseline=None, latest=None):
    """(`opens`' verdict, the version) of the library on `conn`, for code from `baseline` to `latest`: this version's
    numbers unless given (read at the call: a test gives the code more steps)."""
    baseline = BASELINE if baseline is None else baseline
    latest = LATEST if latest is None else latest
    found = version(conn)
    return opens(found, oldest_reader(conn) if found > latest else None, baseline, latest), found


def _to_open(conn, baseline=None, latest=None):
    """`_judged_on` as an open acts on it: a file with no table but the record of migrations is being made, not old (a
    New library under way, or one whose create stopped), so the code that opens it makes it: MIGRATES, never TOO_OLD."""
    verdict, found = _judged_on(conn, baseline, latest)
    if verdict == TOO_OLD and not _has_tables(conn):
        return MIGRATES, found
    return verdict, found


def judged(db_path, baseline=None, latest=None):
    """(`opens`' verdict, the version) of the library file at `db_path` (a snapshot, say), read only: by this version's
    numbers, or by a release's (`baseline`, `latest` of its manifest: what the updater asks before a rollback or a required
    stop; a release since D1, whose `latest` is at least READER_SINCE). A read that fails raises."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        return _judged_on(conn, baseline, latest)
    finally:
        conn.close()


def judged_to_open(db_path, baseline, latest):
    """`judged` as `ensure` acts on it (`_to_open`: a file being made is MIGRATES), by a release's numbers: what the updater
    asks of each library before it installs that release (tagpup.deploy.release). Read only; a read that fails raises."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        return _to_open(conn, baseline, latest)
    finally:
        conn.close()


def pending_on(conn):
    """The migrations the library on `conn` has not had, in order. Reads only."""
    current = version(conn)
    return [m for m in MIGRATIONS if m.version > current]


def pending(db_path):
    """pending_on, of the library file at `db_path` opened read-only."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        return pending_on(conn)
    finally:
        conn.close()


#: Libraries this process has found current, by what the file is and when it last
#: changed. A file deleted and made again at the same path is a different file; one a
#: backup was copied over keeps its id and creation time on Windows, but not its
#: modified time (docs/findings.md, #56). Either is looked at again, as is a library
#: whose file a checkpoint has written to since: one query, now and then.
#:
#: The stat of the main file does NOT see a newer app's commit: in WAL mode a commit goes to the
#: -wal file, and the main file stays as it was while any connection holds a read mark. So a
#: library found current is also asked its version again once RECHECK_SECONDS have passed since it
#: was last asked (a read-only query): a long-lived server, MCP or watcher is refused within that
#: bound after a newer app migrates the library (docs/findings.md, the newer-library guard).
_current = {}
_current_guard = threading.Lock()
RECHECK_SECONDS = 2.0
_clock = time.monotonic


def forget(db_path=None):
    """Forget that this process found the library at `db_path` current -- every library, without one -- so the next
    `ensure` reads the file: for a test that changes a library, or the code's migrations, behind the process's back."""
    with _current_guard:
        if db_path is None:
            _current.clear()
        else:
            _current.pop(db.key(db_path), None)


def _still_current(path):
    """False when the library at `path`, found current, is now newer than this version opens (`opens`: a newer app
    migrated it with a step this one cannot read; one that only added is still current), or cannot be read just now:
    `ensure` then looks at it in full and says why."""
    try:
        conn = db.connect(db.readonly_uri(path), uri=True)
        try:
            return _judged_on(conn)[0] != NEWER
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def _identity(db_path):
    try:
        stat = os.stat(db_path)
    except OSError:
        return None
    return (stat.st_ino, stat.st_ctime_ns, stat.st_mtime_ns, stat.st_size)


def ensure(db_path):
    """Bring the library at `db_path` to the current schema, creating it if need be.

    Returns the names of the migrations applied: none, usually. Each runs in a
    transaction of its own, under the library's write lock, so two programs opening
    the same library at once apply it once, and a check it names that fails rolls it
    back (CheckFailed). What each takes first follows from its kind (ADDITIVE,
    DESTRUCTIVE); each is recorded in the journal. A library this process has already
    found current costs a stat and no connection, except that its version is read again
    (read only) every RECHECK_SECONDS, so a newer app's step that this version cannot read
    refuses a process that has run on it for hours: NewerLibrary within that bound. A library
    newer by steps that only added (`opens`: OPENS) is opened as it is: no lock, nothing migrated.

    The first time a process opens a library, a change of the journal that a crash left
    `derived_pending` is finished (tagpup.store.journal.settle).
    """
    key = db.key(db_path)
    identity = _identity(db_path)
    with _current_guard:
        seen = _current.get(key)
    if identity is not None and seen is not None and seen[0] == identity:
        if _clock() - seen[1] < RECHECK_SECONDS:
            return []
        if _still_current(db_path):
            with _current_guard:
                _current[key] = (identity, _clock())
            return []
        with _current_guard:
            _current.pop(key, None)
    try:
        applied = _ensure(db_path)
    except NewerLibrary:
        if _reading_newer.get():
            return []   # reading_newer(): as it is, nothing migrated, settled or remembered
        raise
    from tagpup.store import journal   # the journal imports this module
    journal.settle_once(db_path)
    with _current_guard:
        _current[key] = (_identity(db_path), _clock())
    return applied


#: The libraries this process is migrating just now, by the database's key, and how many threads are. A request for
#: one must not wait on its write lock holding a server thread (tagpup.web.libraries answers it 503 at once).
_migrating = {}


def migrating(db_path):
    """Is a thread of this process migrating (or making) the library at `db_path` just now? A cheap read, no connection."""
    with _current_guard:
        return _migrating.get(db.key(db_path), 0) > 0


def _ensure(db_path):
    conn = db.connect(db_path, timeout=30.0)
    try:
        verdict, found = _judged_on(conn)
        if verdict == NEWER:
            raise NewerLibrary(os.path.basename(db_path), found, LATEST)
        if verdict == OPENS:
            return []   # at this version, or newer by steps that only added: before the runner's lock, nothing written
        key = db.key(db_path)
        with _current_guard:
            _migrating[key] = _migrating.get(key, 0) + 1
        try:
            return _migrate(db_path, conn)
        finally:
            with _current_guard:
                _migrating[key] -= 1
    finally:
        conn.close()


def _migrate(db_path, conn):
    with db.lock_for(db_path):
        db.begin(conn, immediate=True)
        try:
            # A library with no tables yet is being made, not migrated: nothing to back
            # up, watch or record. One below the baseline has nothing here to bring it forward: refused before anything is
            # written to it (not even the table of migrations), under the lock, so a library another process has just made
            # is read as made.
            made = not _has_tables(conn)
            verdict, found = _to_open(conn)
            if verdict == TOO_OLD:
                raise TooOld(os.path.basename(db_path), found)
            conn.execute("CREATE TABLE IF NOT EXISTS schema_version ("
                         " version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        run = _Run(db_path, conn, made)
        return [migration.name for migration in MIGRATIONS if run.migrate(migration)]


class _Run:
    """One pass of the runner over a library, under its write lock: the backup it has
    taken, if any -- one, from before the first migration that needs it, holds the
    library for every one after it too."""

    def __init__(self, db_path, conn, made):
        self.db_path, self.conn, self.made = db_path, conn, made
        self.backup = None
        self.backed_up = False
        self.note = None   # what the migration just run says it did, if it says (its return value)

    def migrate(self, migration):
        """Apply `migration` if the library has not had it. True when it was applied."""
        conn = self.conn
        if version(conn) >= migration.version:
            return False
        started = time.time()
        # The first of SQLite's twelve steps: foreign keys off, which only takes effect
        # outside a transaction. Dropping a table with them on deletes every row naming it.
        conn.execute("PRAGMA foreign_keys = OFF")
        db.begin(conn, immediate=True)
        try:
            # Again inside the transaction: another process may have got here first.
            if version(conn) >= migration.version:
                conn.rollback()
                return False
            from tagpup.store import journal   # the journal imports this module
            summary = {"kind": migration.kind}
            if migration.kind == DESTRUCTIVE:
                summary["backup"] = self._backup(migration)
            summary["checks"] = self._apply(migration)
            if self.note:
                summary["took"] = self.note
            if migration.version < READER_SINCE:   # the column comes with READER_SINCE
                conn.execute("INSERT INTO schema_version (version, name, applied_at) VALUES (?, ?, ?)",
                             (migration.version, migration.name, dates.recorded()))
            else:
                # A step the code before it cannot read raises the oldest reader to itself; one that only adds leaves it.
                conn.execute("INSERT INTO schema_version (version, name, applied_at, oldest_reader) VALUES (?, ?, ?, ?)",
                             (migration.version, migration.name, dates.recorded(),
                              migration.version if migration.older_writes is None else None))
            self._record(journal, migration, summary)
            conn.commit()
        except CheckFailed as e:
            conn.rollback()
            raise e.of(migration) from None
        except BaseException:
            conn.rollback()
            raise
        logger.info("%s: migration %d, %s (%s), %.1fs", self.db_path, migration.version, migration.name,
                    migration.kind, time.time() - started)
        return True

    def _backup(self, migration):
        """The file name of the one backup of this run, taken now if it has not been: with
        this connection holding the write lock, so the copy is the library as the
        migration finds it. None for a library with nothing in it to lose, and for one being made: the baseline writes the
        tables, and the first migration after it (a destructive one) must not copy what the baseline has just made."""
        if not self.backed_up and not self.made and _has_rows(self.conn):
            self.backup = db.backup(self.db_path, "migration-%d" % migration.version)
            logger.info("Backed up to %s", self.backup)
        self.backed_up = True
        return os.path.basename(self.backup) if self.backup else None

    def _apply(self, migration):
        """Run `migration` and its checks, in the transaction. Returns the names of the
        checks it passed."""
        conn = self.conn
        states = [check.before(conn, migration) for check in migration.checks]
        shape = _shape(conn) if migration.kind != DESTRUCTIVE else None
        watch = _Watch(conn) if migration.kind == ADDITIVE and not self.made else None
        try:
            done = migration.apply(conn)
            self.note = done if isinstance(done, dict) else None   # a migration may say what it took (a dict of counts)
        except sqlite3.OperationalError as e:
            # A watched column dropped or renamed: the watch's triggers name it.
            if watch and "tagpup_watch_" in str(e):
                raise CheckFailed("nothing dropped", ["it altered a column the runner watches: %s" % e]) from None
            raise
        seen, moved = watch.finish() if watch else ([], [])
        passed = []
        if shape is not None:
            _require("nothing dropped", _dropped(conn, shape))
            passed.append("nothing dropped")
        if watch:
            _require("nothing that was there changed", _tally(seen, moved))
            passed.append("nothing that was there changed")
        for check, state in zip(migration.checks, states):
            _require(check.name, check.after(conn, migration, state))
            passed.append(check.name)
        return passed

    def _record(self, journal, migration, summary):
        """Record the migration as a change of the journal, with no rows, at the version before it, so the journal
        refuses to undo it: a schema is not undone."""
        if self.made:
            return
        journal.record(self.conn, "migration %d: %s" % (migration.version, migration.name), [], summary,
                       schema_version=migration.version - 1)


def _has_rows(conn):
    """Has the library anything a backup would keep: a row in any table but the record of
    its migrations and the counters? Not only photos: a tree or a journal is worth one."""
    for table in _tables_now(conn):
        if table in ("schema_version", "generations"):
            continue
        if conn.execute("SELECT 1 FROM %s LIMIT 1" % _quoted(table)).fetchone():
            return True
    return False
