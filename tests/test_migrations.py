"""The migration runner, and a library meeting a step it has not had (docs/DATABASE.md, section 10, "The baseline is the schema at 32"; tagpup.store.schema).

There are twelve real migrations: the baseline (schema 32), which makes a NEW library whole (a library below it is refused);
33, which moves each face's vector to `face_embeddings` under FaceNet's key and drops `faces.embedding`, the empty
`faces_pending` and the redundant `idx_faces_name`, on a library kept at 32 and on a new one alike; 34, which adds the
empty `photo_fingerprints`; 35, which adds `idx_embeddings_stamp`; 36, which adds `job_runs.parent`, `heartbeat` and
`progress`; 37, which adds `photos.kind` and `change_files.patch` and `patch_before`; 38, which adds the empty
`embedding_frames` and the two triggers that take a clip's frames with its photo and its vector; and 39, which adds
`photos.width` and `height`, drops `idx_photo_people_name` and makes `idx_photos_clips`, the clips' ids; and 40, which
adds `photos.camera` and `lens`, filled from each row's stored metadata by today's rule, and `idx_photos_camera`; 41,
which adds `changes.actor` and `job_runs.actor`; 42, which adds `schema_version.oldest_reader`, the oldest code that
may open the library; and 43, which adds `changes.undone_by`, who undid a change (34 to 43 additive: no backup, and a
change made before each stays undoable). Each declares when it shipped, and the baseline folds in only steps shipped
SUPPORT_DAYS before it was raised (32 the one dated exception); a step declared with `older_writes` adds only what the
code before it leaves NULL (checked on synthetic steps, and on 43, the one real step declared with one).
The runner is held to what it promises by SYNTHETIC steps after the latest real one (tests/migration_names.py):

* one that adds takes nothing and is watched to change nothing that was there; one that destroys takes one backup, under
  the write lock. Each runs in one transaction with the checks it names, and a failed check rolls it back. Every run is a
  row of `changes`, and is not undone.
* D8: a library kept at the latest schema meets an additive step and a destructive one: interrupted part-way it resumes; two
  openers apply each once; a failing check leaves the library as it was; one backup, before the destructive step only, and
  none for a library being made; an older app refuses it; a change made before stays undoable across the additive step and
  not across the destructive one. And the owner's library at 32 meets the real 33: one backup, every vector byte for byte
  under FaceNet's key, the table and the index gone, every other row as it was; a face without FaceNet's vector refuses it
  with a sentence and nothing changed, until that face is deleted; a library with no face; a reader mid-read keeps its
  snapshot; a second library in the home is not touched; after it a face's vectors go with the face and move the faces
  generation; killed after the backup it is still at 32 and migrates at the next open; the app before 33 refuses it after.
  The owner's library at 33 meets the real 34: no backup, the table and nothing else, every row as it was, a change made
  at 33 still undoable; killed part way it is still at 33 and migrates at the next open; the app before 34 refuses it
  after; a photo's fingerprint is kept, and reads as none once its photo is deleted. The owner's library at 34 meets the
  real 35: no backup, the index and nothing else, every row as it was, a change made at 34 still undoable, and a sync's
  stamp join answering the same stamps; killed part way it is still at 34 and migrates at the next open; the app before
  35 refuses it after. The owner's library at 35, with its runs (one running), meets the real 36: no backup, the three
  columns NULL in every run and the index, nothing else, a change made at 35 still undoable, a second open a no-op; the
  readers of the runs answer alike at 35 and at 36; two processes opening it at once apply it once; killed part way it is
  still at 35 and migrates at the next open; the app before 36 refuses it after. The owner's library at 36, with a photo
  deleted by a journaled change and a file written, meets the real 37: no backup, every photo a 'photo' and every file
  without a patch, nothing else, the deletion still undoable and the photo back as a 'photo', a second open a no-op; a
  photo the indexer or Suggest adds after it is a 'photo', and no kind but 'photo' and 'video' is stored; the files read
  alike at 36 and at 37; two processes opening it at once apply it once; killed part way it is still at 36 and migrates at
  the next open; the app before 37 refuses it after. The owner's library at 37, with a photo deleted by a journaled change,
  meets the real 38: no backup, the table and its two triggers and nothing else, every vector byte for byte, the deletion
  still undoable, a second open a no-op; two processes opening it at once apply it once; killed part way it is still at 37
  and migrates at the next open; the app before 38 refuses it after. The owner's library at 38, with a photo deleted by a
  journaled change, meets the real 39: no backup, the two columns NULL in every photo, the one index gone and the clips'
  made, nothing else, the deletion still undoable and the photo back with no size, a second open a no-op; a photo the index
  reads after it records its picture's size, one never read or whose header gives none records none; a clip the index
  reads after it is read through the clips' index, a photo is not; two processes opening it at once apply it once; killed part way it is still at 38 and migrates at the next open; the app before 39 refuses it after.
  The owner's library at 39, its photos' cameras and lenses in their stored metadata, with a photo deleted by a journaled
  change, meets the real 40: no backup, the two columns filled as photo_meta.gear names each photo's (NULL for none), the
  index and nothing else, the deletion still undoable and the photo back with its camera, a second open a no-op; two
  processes opening it at once apply it once; killed part way it is still at 39 and migrates at the next open; the app
  before 40 refuses it after. The owner's library at 40, with its runs and a photo deleted by a journaled change, meets
  the real 41: no backup, the two columns NULL in every change and run (this PC, or before accounts) and nothing else,
  the deletion still undoable, a second open a no-op; the app before 41 refuses it after. The owner's library at 41, with a
  photo deleted by a journaled change, meets the real 42: no backup, the column NULL in every record there was and 42 in its
  own, nothing else, the deletion still undoable, a second open a no-op; the app before 42 (from before D1) refuses it after.
  The owner's library at 42, with a change the app at 42 undid, meets the real 43: no backup, the column NULL in every
  change there was (the undone one "not recorded") and nothing else, the deletion still undoable and stamped this PC's
  once undone; the app at 42 still opens it, and its undo leaves the column NULL.
* A library below the baseline is refused with a sentence before anything is written to it, whoever opens it.

A step is declared once, in tests/migration_names.py, not in a list of names in every test that says which ran (#689). However
many destructive steps are pending, one copy from before the first holds the library for all of them: a second was another
3 GB of photo_index, and another of the five kept (#76).

Libraries are seeded in plain SQL, as the indexer stores them, in homes of their own. The names are fictional.
"""
import contextlib
import datetime
import hashlib
import json
import os
import sqlite3
import sys
import textwrap
import threading
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_home  # noqa: E402
import migration_names  # noqa: E402
import photo_rows  # noqa: E402
from face_rows import FACENET, add_vector_of_face, photo_id  # noqa: E402
from journal_library import MODEL, JournalLibrary, vector  # noqa: E402
from migration_names import step  # noqa: E402

from tagpup.core import processes  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.services import journal as journal_service  # noqa: E402
from tagpup.store import db, file_journal, generations, job_runs, journal, photo_fingerprints, photos as store_photos, schema  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Today's dating of the photos, which a library before migration 37 is not dated by (Migrated.date).
DATE_PHOTOS = store_photos.date_photos


def backups(db_path):
    """The copies taken before a migration of this library (the folder is the home's, shared by its libraries)."""
    folder = Library(db_path).backups
    stem = os.path.splitext(os.path.basename(db_path))[0] + ".before-"
    return sorted(name for name in os.listdir(folder) if name.startswith(stem)) if os.path.isdir(folder) else []


def digest(path):
    """The library file's bytes, and its write-ahead log's if it has one: a write not yet checkpointed is in the log."""
    found = hashlib.sha256()
    for each in (path, path + "-wal"):
        if os.path.exists(each):
            with open(each, "rb") as handle:
                found.update(handle.read())
    return found.hexdigest()


class Migrated(JournalLibrary):
    """A library at the latest schema with rows like the owner's, and synthetic migrations after."""

    def setUp(self):
        super().setUp()
        self.steps = contextlib.ExitStack()
        self.addCleanup(self.steps.close)

    def date(self, conn, photo_ids=None):
        """Date the photos `photo_ids` (every one, without) as the app the library was made by did
        (store.photos.date_photos): one made before migration 40 without the camera (migration_names.date_before_40). What
        a class at 36 writes its library with today's journal through (TheOwnersLibraryAt36MeetsMigration37), as the app
        at 36 dated."""
        if "camera" in schema.table_columns(conn, "photos"):
            return DATE_PHOTOS(conn, photo_ids)
        return migration_names.date_before_40(conn, photo_ids)

    def migrate(self, *added):
        """Open the library with the code knowing `added` after the baseline, and go on knowing them: the library is now
        at their version, and what the test does next is done by that code (`older_app` is the code without them)."""
        self.older_app()
        self.steps.enter_context(migration_names.ahead(*added))
        try:
            return schema.ensure(self.db_path)
        except BaseException:
            self.older_app()   # a step that failed: the library is as the code without it finds it
            raise

    def older_app(self):
        """From now on the code knows only the real migrations."""
        self.steps.close()

    def version(self):
        return self.query("SELECT MAX(version) FROM schema_version")[0][0]

    def recorded(self):
        """(operation, schema_version, status, summary) of each change, oldest first."""
        return [(op, version, status, json.loads(summary)) for op, version, status, summary in self.query(
            "SELECT operation, schema_version, status, summary FROM changes ORDER BY id")]

    def newest_change(self):
        return self.query("SELECT MAX(id) FROM changes")[0][0]

    def tables(self):
        return {name for (name,) in self.query("SELECT name FROM sqlite_master WHERE type = 'table'")}


# ---- Additive ------------------------------------------------------------------------------

class AnAdditiveMigration(Migrated):
    @staticmethod
    def add(conn):
        conn.execute("CREATE TABLE albums (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT)")
        conn.execute("CREATE INDEX idx_faces_prob ON faces(prob)")
        conn.execute("ALTER TABLE photos ADD COLUMN rating INTEGER")
        conn.execute("UPDATE photos SET rating = 0")   # a column it adds, filled

    def test_takes_no_backup_and_is_recorded(self):
        self.migrate(step(schema.ADDITIVE, self.add, ("albums", "faces", "photos")))
        self.assertEqual([], backups(self.db_path))
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration %d: a step" % (migration_names.BASE + 1), migration_names.BASE, "applied"),
                         (operation, version, status))
        self.assertEqual(schema.ADDITIVE, summary["kind"])
        self.assertNotIn("rows", summary, "History counts a change's rows from change_rows")
        self.assertEqual(["nothing dropped", "nothing that was there changed", "rows kept", "foreign keys",
                          "integrity"], summary["checks"])

    def test_cannot_be_undone(self):
        # A schema is not undone: the change is at the version before, and refused.
        self.migrate(step(schema.ADDITIVE, self.add, ("albums",)))
        refused = journal_service.undo(Library(self.db_path), self.newest_change(), apply=True).refused
        self.assertIn("a migration is not undone", refused)

    def test_that_changes_a_row_is_rolled_back(self):
        face = self.ids["kept"]

        def rename(conn):
            conn.execute("CREATE TABLE albums (id INTEGER PRIMARY KEY)")
            conn.execute("UPDATE faces SET name = 'Tamsin Rook' WHERE id = ?", (face,))

        with self.assertRaises(schema.CheckFailed) as failed:
            self.migrate(step(schema.ADDITIVE, rename, ("albums",)))
        self.assertEqual("nothing that was there changed", failed.exception.check)
        self.assertIn("faces: 1 updated", str(failed.exception))
        self.assertNotIn("Tamsin", str(failed.exception))
        self.assertEqual(migration_names.BASE, self.version())
        self.assertNotIn("albums", self.tables())
        self.assertEqual([("Rowan Thackeray",)], self.query("SELECT name FROM faces WHERE id = ?", (face,)))

    def test_that_drops_a_column_is_refused(self):
        def drop(conn):
            conn.execute("ALTER TABLE suggestions DROP COLUMN error")

        with self.assertRaises(schema.CheckFailed) as failed:
            self.migrate(step(schema.ADDITIVE, drop, ("suggestions",)))
        self.assertEqual("nothing dropped", failed.exception.check)
        self.assertEqual(migration_names.BASE, self.version())

    def test_counts_only_the_tables_it_touches(self):
        # A rows-kept check once counted every table twice, face_crops (1.4 GB) among them, under the write lock: 26 s on the
        # owner's library. The runner's watch already refuses an additive migration that changed a row anywhere; the count is
        # of the tables it touches (docs/findings.md, #272).
        counted = []
        real = schema._count

        def count(conn, table):
            counted.append(table)
            return real(conn, table)

        from unittest import mock
        with mock.patch.object(schema, "_count", side_effect=count):
            self.migrate(step(schema.ADDITIVE, lambda conn: conn.execute("CREATE INDEX idx_x ON added_folders(added)"),
                              ("added_folders",)))
        self.assertLessEqual(set(counted), {"added_folders"})


# ---- Destroying ----------------------------------------------------------------------------

class ADestructiveMigration(Migrated):
    @staticmethod
    def drop(conn):
        conn.execute("ALTER TABLE suggestions DROP COLUMN error")

    def test_takes_one_backup_and_names_it(self):
        self.migrate(step(schema.DESTRUCTIVE, self.drop, ("suggestions",)))
        taken = backups(self.db_path)
        self.assertEqual(1, len(taken))
        operation, version, _status, summary = self.recorded()[-1]
        self.assertEqual((schema.DESTRUCTIVE, taken[0]), (summary["kind"], summary["backup"]))
        self.assertEqual(migration_names.BASE, version)
        # The copy is the library as the migration found it.
        conn = db.connect(db.readonly_uri(os.path.join(Library(self.db_path).backups, taken[0])), uri=True)
        self.addCleanup(conn.close)
        self.assertIn("error", [row[1] for row in conn.execute("PRAGMA table_info(suggestions)")])

    def test_two_in_one_run_take_one_backup(self):
        self.migrate(step(schema.DESTRUCTIVE, self.drop, ("suggestions",)),
                     step(schema.DESTRUCTIVE, lambda conn: conn.execute("DROP TABLE tag_embeddings"), (),
                          version=migration_names.BASE + 2))
        self.assertEqual(1, len(backups(self.db_path)))

    def test_backs_up_a_library_with_a_tree_and_no_photos(self):
        # Only photos counted: a library holding a tree, faces' names or a journal and no
        # photo rows lost them to a destructive migration with no copy taken.
        for table in ("suggestions", "embeddings", "face_crops", "faces", "photos"):
            self.execute("DELETE FROM %s" % table)
        self.migrate(step(schema.DESTRUCTIVE, lambda conn: conn.execute("DROP TABLE tag_embeddings"), ()))
        self.assertEqual(1, len(backups(self.db_path)))

    def test_cannot_be_undone_but_by_its_backup(self):
        self.migrate(step(schema.DESTRUCTIVE, self.drop, ("suggestions",)))
        self.assertTrue(journal_service.undo(Library(self.db_path), self.newest_change(), apply=True).refused)


# ---- A failed check ------------------------------------------------------------------------

class AFailedCheck(Migrated):
    def test_rolls_the_migration_back_and_names_the_check(self):
        def lose(conn):
            conn.execute("CREATE TABLE albums (id INTEGER PRIMARY KEY)")
            conn.execute("DELETE FROM faces WHERE id = ?", (self.ids["copy"],))

        faces = self.query("SELECT COUNT(*) FROM faces")[0][0]
        with self.assertRaises(schema.CheckFailed) as failed:
            self.migrate(step(schema.DESTRUCTIVE, lose, ("albums",), checks=(schema.RowsKept(),) + schema.STANDARD))
        self.assertEqual("rows kept", failed.exception.check)
        self.assertIn("Migration %d (a step) was not applied" % (migration_names.BASE + 1), str(failed.exception))
        self.assertIn("faces had %d row(s) and has %d" % (faces, faces - 1), str(failed.exception))
        self.assertEqual(faces, self.query("SELECT COUNT(*) FROM faces")[0][0])
        self.assertNotIn("albums", self.tables())
        self.assertEqual(migration_names.BASE, self.version())
        self.assertEqual([], [r for r in self.recorded() if r[0].startswith("migration")])

    def test_a_row_naming_nothing_is_refused(self):
        def orphan(conn):
            conn.execute("INSERT INTO faces (photo_id, box) VALUES (987654, '[1,2,3,4]')")

        with self.assertRaises(schema.CheckFailed) as failed:
            self.migrate(step(schema.DESTRUCTIVE, orphan, ("faces",), checks=schema.STANDARD))
        self.assertEqual("foreign keys", failed.exception.check)
        self.assertIn("1 row(s) of faces name a row of photos that is not there", str(failed.exception))
        self.assertEqual([], self.query("SELECT id FROM faces WHERE photo_id = 987654"))

    def test_a_row_that_already_named_nothing_does_not_stop_it(self):
        # A library is not held hostage by a row it already had: only what the migration
        # made worse refuses it.
        self.execute("INSERT INTO face_crops (face_id, jpeg) VALUES (987654, x'FFD8')")
        self.migrate(step(schema.ADDITIVE, lambda conn: conn.execute("CREATE INDEX idx_x ON face_crops(jpeg)"),
                          ("face_crops",)))
        self.assertEqual(migration_names.BASE + 1, self.version())


# ---- What a migration is -------------------------------------------------------------------

def window_held():
    """Were the steps BASELINE folds in shipped SUPPORT_DAYS before it was raised? 32 raised on 2026-10-15 is the one dated
    exception (owner, 2026-12-27: "Record the exception (Recommended)"): raised before the window existed."""
    if (schema.BASELINE, schema.BASELINE_RAISED) == (32, "2026-10-15"):
        return True
    raised, folded = (datetime.date.fromisoformat(day) for day in (schema.BASELINE_RAISED, schema.SHIPPED[schema.BASELINE]))
    return (raised - folded).days >= schema.SUPPORT_DAYS


class TheRealMigrations(unittest.TestCase):
    def test_each_says_what_it_is_and_names_its_checks(self):
        (baseline, dropping, fingerprints, stamps, nesting, kinds, frames, sizes, cameras, actors, readers,
         undoers) = schema.MIGRATIONS
        self.assertEqual((32, schema.ADDITIVE), (baseline.version, baseline.kind))
        self.assertEqual((33, schema.DESTRUCTIVE, ("faces_pending", "faces", "face_embeddings"), "face vectors in face_embeddings"),
                         (dropping.version, dropping.kind, dropping.touches, dropping.name))
        self.assertEqual((34, schema.ADDITIVE, ("photo_fingerprints",), "photo fingerprints"),
                         (fingerprints.version, fingerprints.kind, fingerprints.touches, fingerprints.name))
        # No table touched: an index writes no row, so a change made at 34 stays undoable (journal.schema_gap_blocker).
        self.assertEqual((35, schema.ADDITIVE, (), "the vector stamps in an index"),
                         (stamps.version, stamps.kind, stamps.touches, stamps.name))
        self.assertIsNone(journal.schema_gap_blocker(34, 35))
        # `job_runs` is no table the journal keys: a change made at 35 stays undoable.
        self.assertEqual((36, schema.ADDITIVE, ("job_runs",), "runs nest and say how far they got"),
                         (nesting.version, nesting.kind, nesting.touches, nesting.name))
        self.assertNotIn("job_runs", journal.KEYS)
        self.assertIsNone(journal.schema_gap_blocker(35, 36))
        # `change_files` is no table the journal keys, and `photos` is not named: a change made at 36 stays undoable.
        self.assertEqual((37, schema.ADDITIVE, ("change_files",), "photos know their kind; a patch is recorded before it is written"),
                         (kinds.version, kinds.kind, kinds.touches, kinds.name))
        self.assertNotIn("change_files", journal.KEYS)
        self.assertIsNone(journal.schema_gap_blocker(36, 37))
        # No table touched: `embedding_frames`, new and empty, is keyed by the journal, and a change made at 37 stays undoable.
        self.assertEqual((38, schema.ADDITIVE, (), "a clip's frames beside its vector"),
                         (frames.version, frames.kind, frames.touches, frames.name))
        self.assertIn("embedding_frames", journal.KEYS)
        self.assertIsNone(journal.schema_gap_blocker(37, 38))
        # No table touched: two columns NULL in every row there was (a size not read) and an index dropped; a change made
        # at 38 stays undoable.
        self.assertEqual((39, schema.ADDITIVE, (), "a photo knows its picture size"),
                         (sizes.version, sizes.kind, sizes.touches, sizes.name))
        self.assertIsNone(journal.schema_gap_blocker(38, 39))
        # No table touched: two derived columns, which the undo of a change made at 39 fills again (journal._derive).
        self.assertEqual((40, schema.ADDITIVE, (), "a photo knows its camera"),
                         (cameras.version, cameras.kind, cameras.touches, cameras.name))
        self.assertIsNone(journal.schema_gap_blocker(39, 40))
        self.assertEqual(("camera", "lens"), journal.DERIVED_COLUMNS["photos"][-2:])
        # No table touched: a column NULL in every row there was, in two tables the journal does not key.
        self.assertEqual((41, schema.ADDITIVE, (), "a change names who made it"),
                         (actors.version, actors.kind, actors.touches, actors.name))
        self.assertNotIn("changes", journal.KEYS)
        self.assertIsNone(journal.schema_gap_blocker(40, 41))
        # No table touched: a column on the runner's own table, which the journal does not key.
        self.assertEqual((42, schema.ADDITIVE, (), "a library names the oldest code that may open it"),
                         (readers.version, readers.kind, readers.touches, readers.name))
        self.assertNotIn("schema_version", journal.KEYS)
        self.assertIsNone(journal.schema_gap_blocker(41, 42))
        # No table touched: a column NULL in every row there was, in a table the journal does not key; older code may open.
        self.assertEqual((43, schema.ADDITIVE, (), "a change names who undid it"),
                         (undoers.version, undoers.kind, undoers.touches, undoers.name))
        self.assertIsNone(journal.schema_gap_blocker(42, 43))
        self.assertEqual((schema.BASELINE, schema.LATEST, migration_names.BASE, schema.READER_SINCE), (32, 43, 43, 42))
        for migration in schema.MIGRATIONS:
            self.assertIn(migration.kind, schema.KINDS)
            self.assertTrue(migration.why and "\n" not in migration.why)
            names = [check.name for check in migration.checks]
            self.assertIn("foreign keys", names)
            self.assertIn("integrity", names)
            self.assertTrue(any(name.startswith("rows kept") for name in names))

    def test_the_app_before_each_one_keys_only_the_tables_its_library_has(self):
        # `up_to` takes out of the journal's keys what a later migration made (migration_names.JOURNALED_SINCE, kept by
        # hand): a keyed table a migration makes and the list forgets is keyed by the app before it, whose library lacks it.
        home = own_home.for_test(self)
        for version in range(schema.BASELINE, schema.LATEST + 1):
            with self.subTest(version=version), migration_names.up_to(version):
                path = home.library("at_%d.db" % version)
                schema.ensure(path)
                conn = db.connect(db.readonly_uri(path), uri=True)
                try:
                    tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                finally:
                    conn.close()
                self.assertEqual(set(), set(journal.KEYS) - tables)

    def test_each_says_when_it_shipped_and_only_43_lets_older_code_in(self):
        # Every library reads 42 after D1 (docs/plans/server-install-and-updates.md, "The prep's merges"): 32 to 42 each
        # raise the oldest reader; 43 only adds, and the app at 42 goes on opening the library. A destructive step never
        # names a writer for older code.
        # From 32, where the window began: a raise of the baseline deletes steps and keeps their dates.
        self.assertEqual(list(range(32, schema.LATEST + 1)), list(schema.SHIPPED))
        self.assertLessEqual({migration.version for migration in schema.MIGRATIONS}, set(schema.SHIPPED))
        days = [datetime.date.fromisoformat(day) for day in schema.SHIPPED.values()]
        self.assertEqual(sorted(days), days)
        self.assertEqual([43], [migration.version for migration in schema.MIGRATIONS if migration.older_writes is not None])

    def test_the_baseline_folds_in_only_steps_shipped_a_support_window_before_it_was_raised(self):
        """Clockless: the newest step folded in is the baseline's version, its date written when it shipped (SHIPPED), and
        the day of the raise is a constant."""
        self.assertEqual(schema.BASELINE, schema.MIGRATIONS[0].version)
        self.assertTrue(window_held())

    def test_a_raise_that_folds_in_a_step_younger_than_the_window_is_refused(self):
        # 41 shipped 2026-12-11: a raise to it on 2027-05-01 is 141 days later, whatever date was on the line before.
        for raised, held in (("2027-05-01", False), ("2027-06-12", True)):
            with self.subTest(raised=raised), unittest.mock.patch.multiple(schema, BASELINE=41, BASELINE_RAISED=raised):
                self.assertEqual(held, window_held())

    def test_a_migration_that_does_not_say_what_it_is_cannot_be_declared(self):
        with self.assertRaises(TypeError):
            schema.Migration(schema.LATEST + 1, "a step", lambda conn: None)


# ---- D8: a library kept at the baseline meets two new steps --------------------------------

class AKeptLibraryMeetsTwoNewSteps(Migrated):
    """The library has its rows and a change made at the latest schema. The code then knows an additive step (a table) and a
    destructive one (drops `tag_embeddings`) after it."""

    def setUp(self):
        super().setUp()
        self.additive, self.destroying = migration_names.two_steps()
        self.change = journal.apply(self.db_path, "add a node",
                                    [journal.insert("tag_taxonomy", {"tag": "Fresh", "name": "Fresh"})]).change_id

    def test_interrupted_between_the_steps_it_resumes_with_the_one_that_was_not_done(self):
        def crashes(conn):
            conn.execute("DROP TABLE tag_embeddings")
            raise RuntimeError("the power went")

        with self.assertRaises(RuntimeError):
            self.migrate(self.additive, self.destroying._replace(apply=crashes))
        self.assertEqual(self.additive.version, self.version(), "the additive step is done and recorded; the other left no trace")
        self.assertIn("tag_embeddings", self.tables())
        self.assertEqual(1, len(backups(self.db_path)), "taken before the destructive step, and not before the additive")
        self.assertEqual([self.destroying.name], self.migrate(self.additive, self.destroying))
        self.assertEqual(self.destroying.version, self.version())
        self.assertNotIn("tag_embeddings", self.tables())

    def test_two_processes_opening_it_at_once_apply_each_step_once(self):
        code = textwrap.dedent("""
            import sys
            sys.path.insert(0, %(root)r); sys.path.insert(0, %(tests)r)
            import migration_names
            from tagpup.store import schema
            with migration_names.ahead(*migration_names.two_steps()):
                print(len(schema.ensure(%(path)r)))
            """) % {"root": ROOT, "tests": os.path.dirname(os.path.abspath(__file__)), "path": self.db_path}
        env = dict(os.environ, TAGPUP_HOME=self.home.root)
        running = [processes.start([sys.executable, "-c", code], env=env, stdout=-1, stderr=-1, text=True) for _ in range(2)]
        answers = []
        for each in running:
            out, err = each.communicate(timeout=120)
            self.assertEqual(0, each.returncode, err)
            answers.append(out.strip())
        # Each step is a transaction of its own under the write lock: one process may take both, or each may take one
        # (a split depends on timing). What holds either way: the two steps were applied once between the two.
        self.assertEqual(2, sum(int(answer) for answer in answers), answers)
        self.assertEqual([(m.version,) for m in migration_names.REAL + (self.additive, self.destroying)],
                         self.query("SELECT version FROM schema_version ORDER BY version"))
        self.assertEqual(migration_names.operations(self.additive, self.destroying),
                         [row[0] for row in self.query("SELECT operation FROM changes WHERE operation LIKE 'migration %' ORDER BY id")])
        self.assertEqual(1, len(backups(self.db_path)))

    def test_two_threads_opening_it_at_once_apply_each_step_once(self):
        applied, barrier = [], threading.Barrier(2)

        def open_it():
            barrier.wait()
            applied.append(len(schema._ensure(self.db_path)))   # past the in-process memory, as another process would be

        with migration_names.ahead(self.additive, self.destroying):
            threads = [threading.Thread(target=open_it) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(60)
        self.assertEqual([0, 2], sorted(applied))

    def test_a_failing_check_leaves_the_library_as_the_step_found_it(self):
        def lose(conn):
            conn.execute("DELETE FROM faces WHERE id = ?", (self.ids["copy"],))
            conn.execute("DROP TABLE tag_embeddings")

        faces = self.query("SELECT COUNT(*) FROM faces")[0][0]
        failing = self.destroying._replace(apply=lose, checks=(schema.RowsKept(),) + schema.STANDARD)
        with self.assertRaises(schema.CheckFailed) as failed:
            self.migrate(self.additive, failing)
        self.assertEqual("rows kept", failed.exception.check)
        self.assertEqual((self.additive.version, faces), (self.version(), self.query("SELECT COUNT(*) FROM faces")[0][0]))
        self.assertIn("tag_embeddings", self.tables())
        self.assertEqual(migration_names.operations(self.additive),
                         [r[0] for r in self.recorded() if r[0].startswith("migration")])

    def test_one_backup_before_the_destructive_step_only_and_none_for_a_library_being_made(self):
        self.migrate(self.additive)
        self.assertEqual([], backups(self.db_path), "an additive step takes none")
        self.migrate(self.additive, self.destroying)
        [taken] = backups(self.db_path)
        self.assertEqual(taken, self.recorded()[-1][3]["backup"])
        made = self.home.library("made.db")
        with migration_names.ahead(self.additive, self.destroying):
            self.assertEqual([m.name for m in migration_names.REAL] + [self.additive.name, self.destroying.name],
                             schema.ensure(made))
        self.assertEqual([], backups(made), "a library being made has nothing to lose")
        self.assertEqual([(0,)], [(count,) for (count,) in
                                  db_rows(made, "SELECT COUNT(*) FROM changes")], "and no record of each step")

    def test_an_older_app_refuses_what_the_newer_one_migrated(self):
        self.migrate(self.additive, self.destroying)
        self.older_app()
        before = digest(self.db_path)
        with self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((self.destroying.version, migration_names.BASE), (refused.exception.found, refused.exception.known))
        self.assertEqual(refused.exception.args[0], schema.newer_problem(self.db_path))
        self.assertEqual(before, digest(self.db_path), "nothing written")

    def test_a_change_made_before_stays_undoable_across_the_additive_step_and_not_the_destructive_one(self):
        self.migrate(self.additive)
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.change))
        self.migrate(self.additive, self.destroying)
        [why] = journal.refusal(conn, self.change)
        self.assertIn("migration %d" % self.destroying.version, why)
        self.assertIn("is destructive", why)

    def test_the_additive_step_leaves_the_change_undoable_and_undo_puts_the_rows_back(self):
        self.assertEqual(1, len(self.query("SELECT id FROM tag_taxonomy WHERE tag = 'Fresh'")))
        self.migrate(self.additive)
        journal.undo(self.db_path, self.change)
        self.assertEqual([], self.query("SELECT id FROM tag_taxonomy WHERE tag = 'Fresh'"))


# ---- The owner's library at 32 meets migration 33 ------------------------------------------------------------------------

class TheOwnersLibraryAt32MeetsMigration33(Migrated):
    """Made and seeded by the app before 33, as the three live libraries are (at 32, each face's vector in `faces.embedding`,
    2,048 bytes; `faces_pending` empty, `idx_faces_name` there), then opened by this one."""

    NAME = "face vectors in face_embeddings"
    DROPPED = {("table", "faces_pending"), ("index", "idx_faces_name")}
    #: Made by 33, and made again without the column (the faces table, and its generation trigger, which named it).
    MADE = {("table", "face_embeddings"), ("trigger", "face_embeddings_go_with_their_face")} | {
        ("trigger", "generation_face_embeddings_" + event) for event in ("insert", "update", "delete")}
    REMADE = {("table", "faces"), ("trigger", "generation_faces_update")}

    def setUp(self):
        with migration_names.up_to(schema.BASELINE):
            super().setUp()
        self.assertEqual(schema.BASELINE, self.version())
        self.assertLessEqual(self.DROPPED, set(self.objects()))
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(33))   # the app with 33 as its latest: 34 is its own class's

    def detected(self, conn, path, box, embedding, crop, prob):
        """Record a face as the indexer at 32 did: its vector in `faces.embedding`, its crop in `face_crops`."""
        face_id = conn.execute("INSERT INTO faces (photo_id, box, embedding, prob) VALUES (?, ?, ?, ?)",
                               (photo_id(conn, path), json.dumps(box), embedding, prob)).lastrowid
        if crop:
            conn.execute("INSERT INTO face_crops (face_id, jpeg) VALUES (?, ?)", (face_id, crop))
        return face_id

    def objects(self):
        """{(type, name): sql} of every table, index and trigger."""
        return {(kind, name): sql for kind, name, sql in self.query(
            "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite%'")}

    def counts(self):
        return {name: self.query("SELECT COUNT(*) FROM %s" % name)[0][0] for (kind, name) in self.objects() if kind == "table"}

    @staticmethod
    def as_33_leaves(dump, columns):
        """`dump` (the library at 32, `columns` its faces' columns) as 33 leaves it: each face without its vector, and the
        vector, byte for byte and of the type it was stored as, in `face_embeddings` under FaceNet's key."""
        at = 2 * columns.index("embedding")   # a dump's row is each value, then its type
        found = dict(dump)
        found["faces"] = [row[:at] + row[at + 2:] for row in dump["faces"]]
        found["face_embeddings"] = [(row[0], "integer", FACENET, "text") + row[at:at + 2] for row in dump["faces"]]
        return found

    def test_it_takes_one_backup_moves_every_vector_and_leaves_every_other_row(self):
        objects, counts, dump = self.before
        columns = [row[1] for row in self.query("PRAGMA table_info(faces)")]
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(33, self.version())
        after = self.objects()
        self.assertLessEqual(self.MADE | self.REMADE, set(after))
        self.assertEqual({k: v for k, v in objects.items() if k not in self.DROPPED | self.REMADE},
                         {k: v for k, v in after.items() if k not in self.MADE | self.REMADE})
        self.assertNotIn("embedding", [row[1] for row in self.query("PRAGMA table_info(faces)")])
        counts.pop("faces_pending")
        counts["schema_version"] += 1
        counts["changes"] += 1   # the migration's own record
        counts["face_embeddings"] = counts["faces"]
        self.assertEqual(counts, self.counts())
        self.assertEqual(self.as_33_leaves(dump, columns), self.dump())
        [taken] = backups(self.db_path)
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 33: " + self.NAME, 32, "applied", schema.DESTRUCTIVE, taken, {"face vectors": 4}),
                         (operation, version, status, summary["kind"], summary["backup"], summary["took"]))
        self.assertIn("every face's vector copied", summary["checks"])
        backup = db_rows(os.path.join(Library(self.db_path).backups, taken),
                         "SELECT type, name FROM sqlite_master WHERE name IN ('faces_pending', 'idx_faces_name')")
        self.assertEqual(self.DROPPED, set(backup), "the copy is the way back")
        plan = " ".join(r[3] for r in self.query("EXPLAIN QUERY PLAN SELECT id FROM faces WHERE name = ?", ("x",)))
        self.assertIn("idx_faces_person", plan, "a lookup by name still has an index")
        self.assertEqual([], schema.ensure(self.db_path))

    def test_a_face_without_facenets_vector_refuses_it_with_a_sentence_until_that_face_is_deleted(self):
        # 0 such faces in the three live libraries (2026-10-18): the check stands between a vector of another length, or
        # none, and filing it as FaceNet's.
        conn = db.connect(self.db_path)
        try:
            path = conn.execute("SELECT path FROM photos WHERE id = ?", (self.ids["prize"],)).fetchone()[0]
            short = self.detected(conn, path, [5, 5, 40, 40], vector(5, 256), None, 0.97)
            none = self.detected(conn, path, [50, 5, 90, 40], None, None, 0.96)
            conn.commit()
        finally:
            conn.close()
        held = (self.objects(), self.counts(), self.dump())
        with self.assertRaises(schema.CheckFailed) as refused:
            schema.ensure(self.db_path)
        self.assertEqual("every face's vector copied", refused.exception.check)
        self.assertIn("Migration 33 (%s) was not applied" % self.NAME, str(refused.exception))
        self.assertIn("2 face(s) hold no vector of FaceNet's length (2048 bytes)", str(refused.exception))
        self.assertIn("remove those faces, and open it again", str(refused.exception))
        self.assertEqual(32, self.version())
        self.assertEqual(held, (self.objects(), self.counts(), self.dump()), "nothing was changed")
        self.execute("DELETE FROM faces WHERE id IN (?, ?)", (short, none))
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(33, self.version())
        self.assertEqual(self.query("SELECT id FROM faces ORDER BY id"),
                         self.query("SELECT face_id FROM face_embeddings WHERE model = ? ORDER BY face_id", (FACENET,)))

    def test_a_kept_library_with_no_face_is_migrated(self):
        self.execute("DELETE FROM faces")   # its crops go with it (face_crops_go_with_their_face)
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(33, self.version())
        self.assertEqual([(0,)], self.query("SELECT COUNT(*) FROM face_embeddings"))
        self.assertEqual({"face vectors": 0}, self.recorded()[-1][3]["took"])

    def test_a_reader_mid_read_keeps_what_it_was_reading_and_its_next_read_is_of_33(self):
        reader = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(reader.close)
        reader.execute("BEGIN")
        first = reader.execute("SELECT id, embedding FROM faces ORDER BY id").fetchall()
        self.assertEqual([self.NAME], schema.ensure(self.db_path), "a reader does not hold the migration back")
        self.assertEqual(first, reader.execute("SELECT id, embedding FROM faces ORDER BY id").fetchall(),
                         "the read it was in the middle of is of the library as it was")
        reader.rollback()
        self.assertEqual(first, reader.execute("SELECT face_id, vector FROM face_embeddings WHERE model = ? ORDER BY face_id",
                                               (FACENET,)).fetchall())

    def test_of_two_libraries_in_one_home_only_the_one_opened_is_migrated(self):
        other = self.home.library("cove.db")
        with migration_names.up_to(schema.BASELINE):
            schema.ensure(other)
            conn = db.connect(other)
            try:
                self.detected(conn, os.path.join(self.home.root, "Cove", "cove_001.jpg"), [1, 2, 30, 40], vector(9), None, 0.99)
                conn.commit()
            finally:
                conn.close()
        before = digest(other)
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(before, digest(other), "the other library's file is as it was")
        self.assertEqual([(32,)], db_rows(other, "SELECT MAX(version) FROM schema_version"))
        self.assertEqual([], backups(other))
        self.assertEqual(1, len(backups(self.db_path)))

    def test_after_it_a_deleted_face_takes_its_vectors_and_a_written_vector_moves_the_faces_generation(self):
        schema.ensure(self.db_path)
        face = self.ids["copy"]
        conn = db.connect(self.db_path)
        try:
            moved = generations.value(conn, "faces")
            add_vector_of_face(conn, face, vector(7), "scrfd-adaface")   # a second model's vector beside FaceNet's
            conn.commit()
            self.assertEqual(moved + 1, generations.value(conn, "faces"), "a grid of the faces is stale")
            self.assertEqual(2, conn.execute("SELECT COUNT(*) FROM face_embeddings WHERE face_id = ?", (face,)).fetchone()[0])
            conn.execute("DELETE FROM faces WHERE id = ?", (face,))
            conn.commit()
            self.assertEqual(0, conn.execute("SELECT COUNT(*) FROM face_embeddings WHERE face_id = ?", (face,)).fetchone()[0])
        finally:
            conn.close()

    def test_killed_after_the_backup_it_is_still_at_32_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 33]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the vectors copied and the column dropped, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 33) + (real._replace(apply=killed),)
            schema.LATEST = 33
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(1, len(backups(self.db_path)), "the backup was taken")
        self.assertEqual(32, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump()), "as it was")
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(33, self.version())
        self.assertFalse(self.DROPPED & set(self.objects()))

    def test_the_app_before_33_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(schema.BASELINE), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((33, 32), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


# ---- The owner's library at 33 meets migration 34 ------------------------------------------------------------------------

class TheOwnersLibraryAt33MeetsMigration34(Migrated):
    """Made and seeded by the app before 34, as the three live libraries are (at 33), with a change of rows made at 33,
    then opened by this one (owner, 2026-10-24; docs/PHASE6_DESIGN.md, section 7)."""

    NAME = "photo fingerprints"
    KEY = "upright-sha256-1"

    def setUp(self):
        with migration_names.up_to(33):
            super().setUp()
            self.change = journal.apply(self.db_path, "add a node",
                                        [journal.insert("tag_taxonomy", {"tag": "Fresh", "name": "Fresh"})]).change_id
        self.assertEqual(33, self.version())
        self.assertNotIn("photo_fingerprints", self.tables())
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(34))   # the app with 34 as its latest: 35 is its own class's

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def test_it_adds_the_empty_table_takes_no_backup_and_a_change_made_at_33_stays_undoable(self):
        objects, counts, dump = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(34, self.version())
        after = self.objects()
        self.assertEqual({("table", "photo_fingerprints")}, set(after) - set(objects), "the table and nothing else")
        self.assertEqual(objects, {k: v for k, v in after.items() if k != ("table", "photo_fingerprints")})
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1, photo_fingerprints=0)
        self.assertEqual(counts, self.counts())
        self.assertEqual(dump, self.dump(), "every row as it was")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 34: " + self.NAME, 33, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertNotIn("backup", summary)
        self.assertIn("nothing that was there changed", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.change))
        journal.undo(self.db_path, self.change)
        self.assertEqual([], self.query("SELECT id FROM tag_taxonomy WHERE tag = 'Fresh'"))
        self.assertEqual([], schema.ensure(self.db_path))

    def test_killed_part_way_it_is_still_at_33_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 34]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the table made, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 34) + (real._replace(apply=killed),)
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(33, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump()), "as it was")
        self.assertEqual([], backups(self.db_path))
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(34, self.version())

    def test_the_app_before_34_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(33), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((34, 33), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")

    def test_after_it_a_photos_fingerprint_is_kept_and_reads_as_none_once_the_photo_is_deleted(self):
        schema.ensure(self.db_path)
        first, second = hashlib.sha256(b"the upright decode").digest(), hashlib.sha256(b"decoded again").digest()
        conn = db.connect(self.db_path)
        try:
            photo_fingerprints.put(conn, self.ids["prize"], self.KEY, first)
            photo_fingerprints.put(conn, self.ids["prize"], self.KEY, second)   # in place of the first
            conn.commit()
            self.assertEqual((self.KEY, second), photo_fingerprints.get(conn, self.ids["prize"]))
            self.assertIsNone(photo_fingerprints.get(conn, self.ids["start"]), "none recorded")
            path = conn.execute("SELECT path FROM photos WHERE id = ?", (self.ids["prize"],)).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(1, store_photos.forget_photo(self.db_path, path)["photos"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertIsNone(photo_fingerprints.get(conn, self.ids["prize"]), "its photo is gone")
        self.assertEqual([(1,)], conn.execute("SELECT COUNT(*) FROM photo_fingerprints").fetchall(),
                         "the row stays: no foreign key, no trigger, nothing the journal accounts for")


# ---- The owner's library at 34 meets migration 35 ------------------------------------------------------------------------

class TheOwnersLibraryAt34MeetsMigration35(Migrated):
    """Made and seeded by the app before 35, as the three live libraries are (at 34, each photo's vector in `embeddings` with
    the stamp of its file), with a change of rows made at 34, then opened by this one (owner, 2026-10-27;
    docs/PLAN_KEEP_IN_STEP.md, cut 1c)."""

    NAME = "the vector stamps in an index"
    INDEX = ("index", "idx_embeddings_stamp")

    def setUp(self):
        with migration_names.up_to(34):
            super().setUp()
            self.change = journal.apply(self.db_path, "add a node",
                                        [journal.insert("tag_taxonomy", {"tag": "Fresh", "name": "Fresh"})]).change_id
        self.assertEqual(34, self.version())
        self.assertNotIn(self.INDEX, set(self.objects()))
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(35))   # the app with 35 as its latest: 36 is its own class's

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def stamp_join(self):
        """What the query a sync asks of the vectors' stamps (store.photos.stamps with `vector_stamps`) answers."""
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            return sorted(store_photos.stamps(conn, vector_stamps=MODEL))
        finally:
            conn.close()

    def test_it_adds_the_index_takes_no_backup_and_a_change_made_at_34_stays_undoable(self):
        objects, counts, dump = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(35, self.version())
        after = self.objects()
        self.assertEqual({self.INDEX}, set(after) - set(objects), "the index and nothing else")
        self.assertEqual(objects, {k: v for k, v in after.items() if k != self.INDEX})
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(dump, self.dump(), "every row as it was")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 35: " + self.NAME, 34, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertNotIn("backup", summary)
        self.assertIn("nothing that was there changed", summary["checks"])
        self.assertIn("rows kept in embeddings", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.change))
        journal.undo(self.db_path, self.change)
        self.assertEqual([], self.query("SELECT id FROM tag_taxonomy WHERE tag = 'Fresh'"))
        self.assertEqual([], schema.ensure(self.db_path))

    def test_a_syncs_stamp_join_answers_as_before_and_reads_no_vector(self):
        """The query names the index (INDEXED BY), so it can only run at 35; at 34 the same join is asked by hand."""
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            answer = sorted(conn.execute(
                "SELECT p.id, p.path, p.mtime, p.size, e.mtime, e.size FROM photos p"
                " LEFT JOIN embeddings e ON e.photo_id = p.id AND e.model = ?", (MODEL,)).fetchall())
        finally:
            conn.close()
        self.assertEqual(3, sum(1 for row in answer if row[-1] is not None), "each seeded photo holds a stamped vector")
        schema.ensure(self.db_path)
        after = sorted((r[0], r[1], r[2], r[3]) + (r[4] or (None, None)) for r in self.stamp_join())
        self.assertEqual(answer, after)
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            seen = []
            conn.set_trace_callback(seen.append)
            store_photos.stamps(conn, vector_stamps=MODEL)
            conn.set_trace_callback(None)
            [sql] = [q for q in seen if "embeddings" in q]
            plan = " ".join(str(r[-1]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql).fetchall())
        finally:
            conn.close()
        self.assertIn("COVERING INDEX idx_embeddings_stamp", plan)

    def test_killed_part_way_it_is_still_at_34_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 35]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the index made, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 35) + (real._replace(apply=killed),)
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(34, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump()), "as it was")
        self.assertEqual([], backups(self.db_path))
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(35, self.version())
        self.assertIn(self.INDEX, set(self.objects()))

    def test_the_app_before_35_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(34), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((35, 34), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


# ---- The owner's library at 35 meets migration 36 ------------------------------------------------------------------------

class TheOwnersLibraryAt35MeetsMigration36(Migrated):
    """Made and seeded by the app before 36, as the three live libraries are (at 35, 323, 112 and 96 runs in `job_runs`, one
    of photo_index's running under the owner's server, counted 2026-10-29), with its runs written by the writers of runs and a
    change of rows made at 35, then opened by this one (owner, 2026-10-28; DECISIONS, "ACTIVITY REWORK";
    docs/PLAN_ACTIVITY.md, B2)."""

    NAME = "runs nest and say how far they got"
    INDEX = ("index", "idx_job_runs_parent")
    TABLE = ("table", "job_runs")
    ADDED = ("parent", "heartbeat", "progress")

    def setUp(self):
        with migration_names.up_to(35):
            super().setUp()
            self.change = journal.apply(self.db_path, "add a node",
                                        [journal.insert("tag_taxonomy", {"tag": "Fresh", "name": "Fresh"})]).change_id
            # The runs as the app at 35 leaves them: a job that ended, one under way, and a sync's record. Its claim inserted
            # the columns there were at 35 (today's names a parent), its finish and record_sync are today's.
            ended = self.claimed_at_35("snapshots", 1790000000.0)
            job_runs.finish(self.db_path, ended, job_runs.DONE, 1790000060.0, {"changed": 1, "bytes": 4096})
            self.running = self.claimed_at_35("sync", 1790000100.0)
            job_runs.record_sync(self.db_path, job_runs.stamp(1790000200.0), True, True, {"new": 2}, {"new": 2})
        self.assertEqual(35, self.version())
        self.assertNotIn(self.INDEX, set(self.objects()))
        self.before = (self.objects(), self.counts(), self.dump(), self.runs())
        self.read_at_35 = self.readers()
        self.enterContext(migration_names.up_to(36))   # the app with 36 as its latest: 37 is its own class's

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def claimed_at_35(self, job, now):
        """A run begun by this process as the claim of the app at 35 inserted one. Its id."""
        return self.execute("INSERT INTO job_runs (job, library, started, outcome, owner) VALUES (?, 'harbour', ?, 'running', ?)",
                            (job, job_runs.stamp(now), file_journal.owner()))

    def runs(self, columns=None):
        """Every run, each value with the type SQLite stored it as, by id: the columns there were at 35 unless named."""
        columns = columns or [row[1] for row in self.query("PRAGMA table_info(job_runs)") if row[1] not in self.ADDED]
        typed = ", ".join("%s, typeof(%s)" % (c, c) for c in columns)
        return self.query("SELECT %s FROM job_runs ORDER BY id" % typed)

    def readers(self):
        """What each reader of the runs answers: the pages', the MCP's and the recurring runner's."""
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        try:
            syncs = (job_runs.recent_syncs(conn), job_runs.last_sync(conn))
        finally:
            conn.close()
        return (job_runs.latest(self.db_path), job_runs.runs(self.db_path), job_runs.get(self.db_path, self.running), syncs)

    def test_it_adds_the_columns_takes_no_backup_and_a_change_made_at_35_stays_undoable(self):
        objects, counts, dump, runs = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(36, self.version())
        after = self.objects()
        self.assertEqual({self.INDEX}, set(after) - set(objects), "the index and nothing else new")
        self.assertEqual({k: v for k, v in objects.items() if k != self.TABLE},
                         {k: v for k, v in after.items() if k not in (self.INDEX, self.TABLE)}, "nothing else changed")
        columns = [row[1] for row in self.query("PRAGMA table_info(job_runs)")]
        self.assertEqual(list(self.ADDED), columns[-3:], "added at the end")
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(dump, self.dump(), "every row as it was")
        self.assertEqual(runs, self.runs(), "every run as it was")
        self.assertEqual([(3,)], self.query("SELECT COUNT(*) FROM job_runs WHERE parent IS NULL AND heartbeat IS NULL"
                                            " AND progress IS NULL"), "NULL in every run there was")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 36: " + self.NAME, 35, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertNotIn("backup", summary)
        self.assertIn("nothing that was there changed", summary["checks"])
        self.assertIn("rows kept", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.change))
        journal.undo(self.db_path, self.change)
        self.assertEqual([], self.query("SELECT id FROM tag_taxonomy WHERE tag = 'Fresh'"))
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")
        plan = " ".join(str(r[-1]) for r in self.query("EXPLAIN QUERY PLAN SELECT id FROM job_runs WHERE parent = ?", (1,)))
        self.assertIn("idx_job_runs_parent", plan)

    def test_the_readers_of_the_runs_answer_alike_at_35_and_at_36(self):
        """The MCP server and the Activity page read a library without migrating it: at 35 until the owner's server opens it."""
        schema.ensure(self.db_path)
        self.assertEqual(36, self.version())
        self.assertEqual(self.read_at_35, self.readers())
        latest, listed, running, (recent, last) = self.read_at_35
        self.assertEqual(3, len(listed))
        self.assertEqual(job_runs.RUNNING, running.outcome)
        self.assertEqual((1, True), (len(recent), last["last_run"]["in_step"]))

    def test_two_processes_opening_it_at_once_apply_it_once(self):
        code = ("import sys; sys.path.insert(0, %r); from tagpup.store import schema;"
                " schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version <= 36); schema.LATEST = 36;"
                " print(len(schema.ensure(%r)))" % (ROOT, self.db_path))   # each the app with 36 as its latest
        env = dict(os.environ, TAGPUP_HOME=self.home.root)
        running = [processes.start([sys.executable, "-c", code], env=env, stdout=-1, stderr=-1, text=True) for _ in range(2)]
        answers = []
        for each in running:
            out, err = each.communicate(timeout=120)
            self.assertEqual(0, each.returncode, err)
            answers.append(out.strip())
        self.assertEqual(1, sum(int(answer) for answer in answers), answers)
        self.assertEqual(36, self.version())
        self.assertEqual(self.before[3], self.runs())
        self.assertEqual(["migration 36: " + self.NAME], [op for op, *_ in self.recorded() if op.startswith("migration 36")])

    def test_killed_part_way_it_is_still_at_35_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 36]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the columns and the index made, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 36) + (real._replace(apply=killed),)
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(35, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump(), self.runs()), "as it was")
        self.assertEqual([], backups(self.db_path))
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(36, self.version())
        self.assertIn(self.INDEX, set(self.objects()))

    def test_the_app_before_36_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(35), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((36, 35), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


# ---- The owner's library at 36 meets migration 37 ------------------------------------------------------------------------

class TheOwnersLibraryAt36MeetsMigration37(Migrated):
    """Made and seeded by the app before 37, as the three live libraries are (at 36: 59,523, 2,065 and 1,309 photos, none
    whose path has a video's extension; 51,451, 4,696 and 4,318 files in `change_files`, none `writing`; counted read-only
    2026-11-02), with a file of a change of photo files written and a photo deleted by a journaled change at 36, then opened
    by this one (owner, 2026-11-02; DECISIONS, "VIDEO: THE OWNERS' PLANS AND THE OWNER'S ANSWERS", 4)."""

    NAME = "photos know their kind; a patch is recorded before it is written"
    PHOTOS, FILES = ("table", "photos"), ("table", "change_files")

    def setUp(self):
        with migration_names.up_to(36), unittest.mock.patch.object(store_photos, "date_photos", self.date):
            super().setUp()
            self.whole = self.dump()
            # A file of a change of photo files as the app at 36 leaves one: planned, marked writing with its stamp, done.
            start = self.query("SELECT path FROM photos WHERE id = ?", (self.ids["start"],))[0][0]
            self.saved, [planned] = file_journal.plan(self.db_path, "save photo", [
                {"photo_id": self.ids["start"], "path": start, "before": {"XMP:Title": ["Start line"]},
                 "after": {"XMP:Title": ["Finish line"]}}])
            # By the statements the app at 36 ran (file_journal.writing, then mark): today's also erase a patch's record,
            # a column a library at 36 does not have, and no app at 37 writes a library before it migrates it.
            conn = db.connect(self.db_path)
            try:
                conn.execute("UPDATE change_files SET state = 'writing', note = NULL, stamp = ? WHERE id = ?",
                             ("[1727000000.5, 4812346]", planned.id))
                conn.commit()
                conn.execute("UPDATE change_files SET state = 'done', note = NULL WHERE id = ?", (planned.id,))
                conn.commit()
            finally:
                conn.close()
            self.deletion = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["prize"],), {})]).change_id
        self.assertEqual(36, self.version())
        self.before = (self.objects(), self.counts(), self.dump())
        self.files_at_36 = file_journal.files_of(self.db_path, self.saved)
        self.enterContext(migration_names.up_to(37))   # the app with 37 as its latest: 38 is its own class's

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    @staticmethod
    def as_37_leaves(dump):
        """`dump` (a library at 36) as 37 leaves it: each photo a 'photo', stored as text."""
        return dict(dump, photos=[row + ("photo", "text") for row in dump["photos"]])

    def test_it_adds_the_columns_takes_no_backup_and_a_photo_deleted_at_36_comes_back_a_photo(self):
        objects, counts, dump = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(37, self.version())
        after = self.objects()
        self.assertEqual({k: v for k, v in objects.items() if k not in (self.PHOTOS, self.FILES)},
                         {k: v for k, v in after.items() if k not in (self.PHOTOS, self.FILES)}, "nothing else changed")
        self.assertEqual("kind", [row[1] for row in self.query("PRAGMA table_info(photos)")][-1], "added at the end")
        self.assertEqual(["patch", "patch_before"], [row[1] for row in self.query("PRAGMA table_info(change_files)")][-2:])
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(self.as_37_leaves(dump), self.dump(), "every row as it was, each photo a 'photo'")
        self.assertEqual([(1,)], self.query("SELECT COUNT(*) FROM change_files WHERE patch IS NULL AND patch_before IS NULL"),
                         "no file there was holds a patch")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 37: " + self.NAME, 36, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertNotIn("backup", summary)
        self.assertIn("nothing that was there changed", summary["checks"])
        self.assertIn("rows kept in photos, change_files", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.deletion))
        journal.undo(self.db_path, self.deletion)
        self.assertEqual(self.as_37_leaves(self.whole), self.dump(), "the photo back, a 'photo', with all it took")
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")

    def test_a_photo_added_after_it_is_a_photo_and_no_other_kind_is_stored(self):
        """The writers of photo rows name no kind: the indexer's read and Suggest's row of a photo it never read. They are
        today's, which write a library at the latest schema only: it is taken on past 37 first."""
        schema.ensure(self.db_path)
        self.files_at_37 = file_journal.files_of(self.db_path, self.saved)
        self.enterContext(migration_names.up_to(migration_names.BASE))
        schema.ensure(self.db_path)
        conn = db.connect(self.db_path)
        self.addCleanup(conn.close)
        read = photo_rows.add_read(conn, os.path.join(self.home.root, "Harbour Regatta", "regatta_004.jpg"),
                                   {"XMP:Subject": ["Activity/Sailing"], "EXIF:DateTimeOriginal": "2024:06:02 10:00:00"})
        unread = photo_rows.add_unread(conn, os.path.join(self.home.root, "Harbour Regatta", "regatta_005.jpg"))
        conn.commit()
        self.assertEqual([("photo",), ("photo",)],
                         conn.execute("SELECT kind FROM photos WHERE id IN (?, ?)", (read, unread)).fetchall())
        for wrong in ("clip", "Video", None):
            with self.subTest(kind=wrong), self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE photos SET kind = ? WHERE id = ?", (wrong, read))
        conn.rollback()
        self.assertEqual(self.files_at_36, self.files_at_37, "the files read alike at 36 and 37")

    def test_two_processes_opening_it_at_once_apply_it_once(self):
        code = ("import sys; sys.path.insert(0, %r); from tagpup.store import schema;"
                " schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version <= 37); schema.LATEST = 37;"
                " print(len(schema.ensure(%r)))" % (ROOT, self.db_path))   # each the app with 37 as its latest
        env = dict(os.environ, TAGPUP_HOME=self.home.root)
        running = [processes.start([sys.executable, "-c", code], env=env, stdout=-1, stderr=-1, text=True) for _ in range(2)]
        answers = []
        for each in running:
            out, err = each.communicate(timeout=120)
            self.assertEqual(0, each.returncode, err)
            answers.append(out.strip())
        self.assertEqual(1, sum(int(answer) for answer in answers), answers)
        self.assertEqual(37, self.version())
        self.assertEqual(self.as_37_leaves(self.before[2]), self.dump())
        self.assertEqual(["migration 37: " + self.NAME], [op for op, *_ in self.recorded() if op.startswith("migration 37")])

    def test_killed_part_way_it_is_still_at_36_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 37]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the columns made, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 37) + (real._replace(apply=killed),)
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(36, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump()), "as it was")
        self.assertEqual([], backups(self.db_path))
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(37, self.version())

    def test_the_app_before_37_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(36), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((37, 36), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


class TheOwnersLibraryAt37MeetsMigration38(Migrated):
    """Made and seeded by the app before 38, as the three live libraries are (at 37: 59,618, 2,065 and 1,309 vectors in
    `embeddings`, one model each; 2,179, 5 and 0 clips, none with a vector; counted read-only 2026-11-06), with a photo and
    its vector deleted by a journaled change at 37, then opened by this one (owner, 2026-11-06; DECISIONS, "MIGRATION 38: A
    CLIP'S FRAMES BESIDE ITS VECTOR")."""

    NAME = "a clip's frames beside its vector"
    MADE = {("table", "embedding_frames"), ("trigger", "embedding_frames_go_with_their_photo"),
            ("trigger", "embedding_frames_go_with_their_vector")}

    def setUp(self):
        with migration_names.up_to(37):
            super().setUp()
            self.whole = self.dump()
            self.deletion = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["prize"],), {})]).change_id
        self.assertEqual(37, self.version())
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(38))   # the app with 38 as its latest

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def test_it_adds_the_empty_table_keeps_every_vector_byte_for_byte_and_a_deletion_at_37_stays_undoable(self):
        objects, counts, dump = self.before
        self.assertEqual(2, len(dump["embeddings"]), "the vectors of the two photos left, as the indexer stored them")
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(38, self.version())
        after = self.objects()
        self.assertEqual(self.MADE, set(after) - set(objects), "the table and its two triggers, nothing else new")
        self.assertEqual(objects, {k: v for k, v in after.items() if k not in self.MADE}, "nothing else changed")
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1, embedding_frames=0)
        self.assertEqual(counts, self.counts())
        self.assertEqual(dump, self.dump(), "every row as it was, each vector byte for byte")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 38: " + self.NAME, 37, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertIn("nothing that was there changed", summary["checks"])
        self.assertIn("rows kept in embeddings", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.deletion))
        journal.undo(self.db_path, self.deletion)
        self.assertEqual(self.whole, self.dump(), "the photo back with its vector, and no frame")
        self.assertEqual([(0,)], self.query("SELECT COUNT(*) FROM embedding_frames"))
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")

    def test_two_processes_opening_it_at_once_apply_it_once(self):
        code = ("import sys; sys.path.insert(0, %r); from tagpup.store import schema;"
                " schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version <= 38); schema.LATEST = 38;"
                " print(len(schema.ensure(%r)))" % (ROOT, self.db_path))   # each the app with 38 as its latest
        env = dict(os.environ, TAGPUP_HOME=self.home.root)
        running = [processes.start([sys.executable, "-c", code], env=env, stdout=-1, stderr=-1, text=True) for _ in range(2)]
        answers = []
        for each in running:
            out, err = each.communicate(timeout=120)
            self.assertEqual(0, each.returncode, err)
            answers.append(out.strip())
        self.assertEqual(1, sum(int(answer) for answer in answers), answers)
        self.assertEqual(38, self.version())
        self.assertEqual(self.before[2], self.dump())
        self.assertEqual(["migration 38: " + self.NAME], [op for op, *_ in self.recorded() if op.startswith("migration 38")])

    def test_killed_part_way_it_is_still_at_37_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 38]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the table made, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 38) + (real._replace(apply=killed),)
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(37, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump()), "as it was")
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(38, self.version())

    def test_the_app_before_38_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(37), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((38, 37), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


class TheOwnersLibraryAt38MeetsMigration39(Migrated):
    """Made and seeded by the app before 39, as the three live libraries are (at 38: 61,797, 2,070 and 1,309 photo rows,
    2,179, 5 and 0 of them clips; 79,482, 2,825 and 1,076 rows in `photo_people`, `idx_photo_people_name` on each; no
    picture size in any row; counted read-only 2026-11-09), with a photo deleted by a journaled change at 38, then opened
    by this one (owner, 2026-11-09; DECISIONS, "MIGRATION 39: A PHOTO'S PICTURE SIZE")."""

    NAME = "a photo knows its picture size"
    PHOTOS, DROPPED, ADDED = ("table", "photos"), ("index", "idx_photo_people_name"), ("index", "idx_photos_clips")

    def setUp(self):
        with migration_names.up_to(38):
            super().setUp()
            self.whole = self.dump()
            self.deletion = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["prize"],), {})]).change_id
        self.assertEqual(38, self.version())
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(39))   # the app with 39 as its latest

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    @staticmethod
    def as_39_leaves(dump):
        """`dump` (a library at 38) as 39 leaves it: each photo with no size, stored as NULL."""
        return dict(dump, photos=[row + (None, "null", None, "null") for row in dump["photos"]])

    def test_it_adds_the_columns_drops_the_index_and_a_photo_deleted_at_38_comes_back_with_no_size(self):
        objects, counts, dump = self.before
        self.assertIn(self.DROPPED, objects)
        self.assertTrue(dump["photo_people"], "people listed, as the owner's photos list them")
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(39, self.version())
        after = self.objects()
        self.assertEqual({self.DROPPED}, set(objects) - set(after), "the index gone, nothing else")
        self.assertEqual({self.ADDED: "CREATE INDEX idx_photos_clips ON photos(id) WHERE kind = 'video'"},
                         {k: v for k, v in after.items() if k not in objects}, "the clips' index made, nothing else")
        self.assertEqual({k: v for k, v in objects.items() if k not in (self.PHOTOS, self.DROPPED)},
                         {k: v for k, v in after.items() if k not in (self.PHOTOS, self.ADDED)}, "nothing else changed")
        self.assertEqual(["kind", "width", "height"], [row[1] for row in self.query("PRAGMA table_info(photos)")][-3:],
                         "added at the end")
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(self.as_39_leaves(dump), self.dump(), "every row as it was, no photo with a size")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 39: " + self.NAME, 38, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertNotIn("backup", summary)
        self.assertIn("nothing that was there changed", summary["checks"])
        self.assertIn("rows kept in photos, photo_people", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.deletion))
        journal.undo(self.db_path, self.deletion)
        self.assertEqual(self.as_39_leaves(self.whole), self.dump(), "the photo back, with all it took and no size")
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")

    def test_a_photo_read_after_it_records_its_picture_size_and_one_with_none_records_null(self):
        """The index records the size its header gives (the stored pixels: 300 x 200 for a JPEG turned by Orientation 6);
        a header that gives none (a file that is no picture), or a row Suggest makes of a photo never read, holds NULL,
        never a size of 0."""
        from PIL import Image
        schema.ensure(self.db_path)
        folder = os.path.join(self.home.root, "Harbour Regatta")
        os.makedirs(folder, exist_ok=True)
        turned, broken = os.path.join(folder, "regatta_004.jpg"), os.path.join(folder, "regatta_006.jpg")
        exif = Image.Exif()
        exif[0x0112] = 6
        Image.new("RGB", (300, 200), "teal").save(turned, "JPEG", exif=exif)
        with open(broken, "wb") as handle:
            handle.write(b"no picture here")
        conn = db.connect(self.db_path)
        self.addCleanup(conn.close)
        fields = {"XMP:Subject": ["Activity/Sailing"], "EXIF:DateTimeOriginal": "2024:06:02 10:00:00"}
        read = photo_rows.add_read(conn, turned, fields)
        unparsed = photo_rows.add_read(conn, broken, fields)
        unread = photo_rows.add_unread(conn, os.path.join(folder, "regatta_005.jpg"))
        conn.commit()
        self.assertEqual([(read, 300, 200), (unparsed, None, None), (unread, None, None)],
                         conn.execute("SELECT id, width, height FROM photos WHERE id IN (?, ?, ?) ORDER BY id",
                                      (read, unparsed, unread)).fetchall())

    def test_a_clip_read_after_it_is_read_through_the_clips_index_and_a_photo_is_not(self):
        """The view's clip statement under the Videos filter (library_view.view_ids: `p.kind = ?`, bound) seeks the
        clips' index and finds the clip the index records, never a photo."""
        schema.ensure(self.db_path)
        folder = os.path.join(self.home.root, "Harbour Regatta")
        conn = db.connect(self.db_path)
        self.addCleanup(conn.close)
        fields = {"EXIF:DateTimeOriginal": "2024:06:02 10:00:00"}
        clip = photo_rows.add_read(conn, os.path.join(folder, "regatta_start.mp4"), fields)
        photo = photo_rows.add_read(conn, os.path.join(folder, "regatta_007.jpg"), fields)
        conn.commit()
        statement = "SELECT p.id FROM photos p WHERE p.kind = ? ORDER BY p.id"
        self.assertIn("idx_photos_clips", "\n".join(row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + statement, ("video",))))
        found = [photo_id for (photo_id,) in conn.execute(statement, ("video",))]
        self.assertIn(clip, found)
        self.assertNotIn(photo, found)

    def test_two_processes_opening_it_at_once_apply_it_once(self):
        code = ("import sys; sys.path.insert(0, %r); from tagpup.store import schema;"
                " schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version <= 39); schema.LATEST = 39;"
                " print(len(schema.ensure(%r)))" % (ROOT, self.db_path))   # each the app with 39 as its latest
        env = dict(os.environ, TAGPUP_HOME=self.home.root)
        running = [processes.start([sys.executable, "-c", code], env=env, stdout=-1, stderr=-1, text=True) for _ in range(2)]
        answers = []
        for each in running:
            out, err = each.communicate(timeout=120)
            self.assertEqual(0, each.returncode, err)
            answers.append(out.strip())
        self.assertEqual(1, sum(int(answer) for answer in answers), answers)
        self.assertEqual(39, self.version())
        self.assertIn(self.ADDED, self.objects())
        self.assertEqual(self.as_39_leaves(self.before[2]), self.dump())
        self.assertEqual(["migration 39: " + self.NAME], [op for op, *_ in self.recorded() if op.startswith("migration 39")])

    def test_killed_part_way_it_is_still_at_38_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 39]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the columns added, one index dropped and one made, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 39) + (real._replace(apply=killed),)
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(38, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump()), "as it was")
        self.assertNotIn(self.ADDED, self.objects())
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(39, self.version())
        self.assertIn(self.ADDED, self.objects())

    def test_the_app_before_39_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(38), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((39, 38), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


class TheOwnersLibraryAt39MeetsMigration40(Migrated):
    """Made and seeded by the app before 40, as the five live libraries are (at 39: 60,390, 2,187, 1,309, 1,935 and 1,284
    photo rows; 55,064, 2,180, 1,304, 1,772 and 1,280 of them name a camera by photo_meta.gear, 1,411, 1,412, 2, 1,772 and
    1,280 a lens, none a lens without a camera; counted read-only 2026-12-09), each photo's camera in its stored metadata
    as the indexer stores it, with a photo deleted by a journaled change at 39, then opened by this one (owner, 2026-12-09;
    docs/plans/camera-column.md; DECISIONS, "A DERIVED COLUMN'S MIGRATION FILLS IT BY TODAY'S RULE")."""

    NAME = "a photo knows its camera"
    PHOTOS, ADDED = ("table", "photos"), ("index", "idx_photos_camera")
    GEAR = {"start": {"EXIF:Make": "Tidewater", "EXIF:Model": "Tidewater TX R6m2", "EXIF:LensModel": "TX24-70mm f/2.8L",
                      "EXIF:LensMake": "Tidewater"},
            "prize": {"EXIF:Make": "Lanternfly", "EXIF:Model": "Pixel 8 Pro"}}
    #: What 40 fills each with: a model that says its make alone and the lens with its maker before it; the make before a
    #: model that lacks it; NULL for a photo that names none.
    NAMED = {"start": ("Tidewater TX R6m2", "Tidewater TX24-70mm f/2.8L"), "finish": (None, None),
             "prize": ("Lanternfly Pixel 8 Pro", None)}

    def setUp(self):
        with migration_names.up_to(39):
            super().setUp()
            conn = db.connect(self.db_path)
            try:
                for key, gear in self.GEAR.items():
                    (held,) = conn.execute("SELECT raw_metadata FROM photos WHERE id = ?", (self.ids[key],)).fetchone()
                    conn.execute("UPDATE photos SET raw_metadata = ? WHERE id = ?",
                                 (json.dumps(dict(json.loads(held), **gear)), self.ids[key]))
                conn.commit()
            finally:
                conn.close()
            self.whole = self.dump()
            self.deletion = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["prize"],), {})]).change_id
        self.assertEqual(39, self.version())
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(40))   # the app with 40 as its latest

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def as_40_leaves(self, dump):
        """`dump` (a library at 39) as 40 leaves it: each photo with its camera and lens, NULL for none."""
        named = {self.ids[key]: pair for key, pair in self.NAMED.items()}
        typed = [lambda value: (value, "null" if value is None else "text")] * 2
        return dict(dump, photos=[row + typed[0](named[row[0]][0]) + typed[1](named[row[0]][1]) for row in dump["photos"]])

    def test_it_fills_each_photos_camera_from_its_metadata_and_a_photo_deleted_at_39_comes_back_with_its_camera(self):
        objects, counts, dump = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(40, self.version())
        after = self.objects()
        self.assertEqual({self.ADDED: "CREATE INDEX idx_photos_camera ON photos(camera, lens)"},
                         {k: v for k, v in after.items() if k not in objects}, "the index made, nothing else")
        self.assertEqual({k: v for k, v in objects.items() if k != self.PHOTOS},
                         {k: v for k, v in after.items() if k not in (self.PHOTOS, self.ADDED)}, "nothing else changed")
        self.assertEqual(["width", "height", "camera", "lens"], [row[1] for row in self.query("PRAGMA table_info(photos)")][-4:],
                         "added at the end")
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(self.as_40_leaves(dump), self.dump(), "every row as it was, each with its camera and lens")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 40: " + self.NAME, 39, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertNotIn("backup", summary)
        self.assertIn("nothing that was there changed", summary["checks"])
        self.assertIn("rows kept in photos", summary["checks"])
        self.assertEqual({"photos named a camera or a lens": 1}, summary["took"], "what it wrote, not what it read")
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], store_photos.stale_columns(conn), "what date_photos writes")
        self.assertEqual([], journal.refusal(conn, self.deletion))
        journal.undo(self.db_path, self.deletion)
        self.assertEqual(self.as_40_leaves(self.whole), self.dump(), "the photo back, its camera filled in the undo")
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")

    def test_two_processes_opening_it_at_once_apply_it_once(self):
        code = ("import sys; sys.path.insert(0, %r); from tagpup.store import schema;"
                " schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version <= 40); schema.LATEST = 40;"
                " print(len(schema.ensure(%r)))" % (ROOT, self.db_path))   # each the app with 40 as its latest
        env = dict(os.environ, TAGPUP_HOME=self.home.root)
        running = [processes.start([sys.executable, "-c", code], env=env, stdout=-1, stderr=-1, text=True) for _ in range(2)]
        answers = []
        for each in running:
            out, err = each.communicate(timeout=120)
            self.assertEqual(0, each.returncode, err)
            answers.append(out.strip())
        self.assertEqual(1, sum(int(answer) for answer in answers), answers)
        self.assertEqual(40, self.version())
        self.assertEqual(self.as_40_leaves(self.before[2]), self.dump())
        self.assertEqual(["migration 40: " + self.NAME], [op for op, *_ in self.recorded() if op.startswith("migration 40")])

    def test_killed_part_way_it_is_still_at_39_and_migrates_at_the_next_open(self):
        code = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %(root)r)
            from tagpup.store import schema
            [real] = [m for m in schema.MIGRATIONS if m.version == 40]

            def killed(conn):
                real.apply(conn)
                os._exit(9)   # the power goes: the columns added and filled, the index made, nothing committed

            schema.MIGRATIONS = tuple(m for m in schema.MIGRATIONS if m.version < 40) + (real._replace(apply=killed),)
            schema.ensure(%(path)r)
            """) % {"root": ROOT, "path": self.db_path}
        child = processes.start([sys.executable, "-c", code], env=dict(os.environ, TAGPUP_HOME=self.home.root),
                                stdout=-1, stderr=-1, text=True)
        _out, err = child.communicate(timeout=120)
        self.assertEqual(9, child.returncode, err)
        self.assertEqual(39, self.version())
        self.assertEqual(self.before, (self.objects(), self.counts(), self.dump()), "as it was")
        schema.forget()
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(40, self.version())
        self.assertEqual(self.as_40_leaves(self.before[2]), self.dump())

    def test_the_app_before_40_refuses_it_after(self):
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(39), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((40, 39), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


class TheOwnersLibraryAt40MeetsMigration41(Migrated):
    """Made and seeded by the app before 41, as the six live libraries are (at 40: 9, 32, 1,953, 84, 11,771 and 1,395
    changes, 144, 90, 389, 154, 564 and 333 runs; counted read-only 2026-12-11), with a run recorded and a photo deleted
    by a journaled change at 40, then opened by this one (owner, 2026-12-11; docs/plans/logins-roles-and-public-access.md,
    "Who made a change")."""

    NAME = "a change names who made it"
    CHANGES, RUNS = ("table", "changes"), ("table", "job_runs")

    def setUp(self):
        with migration_names.up_to(40):
            super().setUp()
            self.deletion = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["prize"],), {})]).change_id
            self.run_id = job_runs.claim(self.db_path, "snapshots", "library", 1790000000.0).run_id
            self.whole = self.dump()
        self.assertEqual(40, self.version())
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(41))   # the app with 41 as its latest: 42 is its own class's

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def test_it_adds_the_two_columns_null_in_every_row_and_a_change_made_at_40_stays_undoable(self):
        objects, counts, dump = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual(41, self.version())
        after = self.objects()
        self.assertEqual(set(objects), set(after), "no table, index or trigger made or dropped")
        self.assertEqual({k: v for k, v in objects.items() if k not in (self.CHANGES, self.RUNS)},
                         {k: v for k, v in after.items() if k not in (self.CHANGES, self.RUNS)}, "nothing else changed")
        for table in ("changes", "job_runs"):
            self.assertEqual("actor", [row[1] for row in self.query("PRAGMA table_info(%s)" % table)][-1], "added at the end")
        self.assertEqual([(None,)] * (counts["changes"] + 1), self.query("SELECT actor FROM changes"),
                         "this PC's, or before accounts: its own record too")
        self.assertEqual([(None,)], self.query("SELECT actor FROM job_runs WHERE id = ?", (self.run_id,)))
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(dump, self.dump(), "every row as it was")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 41: " + self.NAME, 40, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertIn("rows kept in changes, job_runs", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.deletion))
        journal.undo(self.db_path, self.deletion)
        self.assertNotEqual(dump, self.dump())
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")

    def test_the_app_before_41_refuses_it_after(self):
        """An installed server at 40 still running while a new one migrated the library (an update) refuses it."""
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(40), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((41, 40), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


# ---- The owner's library at 41 meets migration 42 ------------------------------------------------------------------------

class TheOwnersLibraryAt41MeetsMigration42(Migrated):
    """Made and seeded by the app before 42, as the eight live libraries are (all at 41, counted read-only 2026-12-27), with
    a photo deleted by a journaled change at 41, then opened by this one (owner, 2026-12-27: "Yes, migration 42";
    docs/plans/server-install-and-updates.md, D1)."""

    NAME = "a library names the oldest code that may open it"
    RECORD = ("table", "schema_version")

    def setUp(self):
        with migration_names.up_to(41):
            super().setUp()
            self.deletion = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["prize"],), {})]).change_id
        self.assertEqual(41, self.version())
        self.before = (self.objects(), self.counts(), self.dump())
        self.enterContext(migration_names.up_to(42))   # the app with 42 as its latest: 43 is its own class's

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def test_it_adds_the_column_null_in_every_record_there_was_and_its_own_says_42(self):
        objects, counts, dump = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual([(None,)] * counts["schema_version"] + [(42,)],
                         self.query("SELECT oldest_reader FROM schema_version ORDER BY version"))
        after = self.objects()
        self.assertEqual({k: v for k, v in objects.items() if k != self.RECORD},
                         {k: v for k, v in after.items() if k != self.RECORD}, "nothing else changed")
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(dump, self.dump(), "every row as it was")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 42: " + self.NAME, 41, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertIn("rows kept in schema_version", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.deletion))
        journal.undo(self.db_path, self.deletion)
        self.assertNotEqual(dump, self.dump())
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")

    def test_the_app_before_42_refuses_it_after(self):
        """Code from before D1 (an installed copy at 41, still running or put back) refuses a library at 42 by its version,
        as it refuses any newer library: the one-way step the owner chose."""
        schema.ensure(self.db_path)
        before = digest(self.db_path)
        with migration_names.up_to(41), self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.db_path)
        self.assertEqual((42, 41), (refused.exception.found, refused.exception.known))
        self.assertEqual(before, digest(self.db_path), "nothing written")


# ---- The owner's library at 42 meets migration 43 ------------------------------------------------------------------------

class TheOwnersLibraryAt42MeetsMigration43(Migrated):
    """Made and seeded by the app before 43, as the eight live libraries are (all at 42; 1 change of the two largest
    journals' 13,425 undone, the second library's, counted read-only 2026-12-31), with a photo deleted and the deletion undone by
    that app, and another photo deleted, then opened by this one (owner, 2026-12-31: "Record + redo (Recommended)";
    docs/plans/door-hardening.md, DC2)."""

    NAME = "a change names who undid it"

    def setUp(self):
        with migration_names.up_to(42):
            super().setUp()
            undone = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["finish"],), {})]).change_id
            journal.undo(self.db_path, undone)
            self.undone = undone
            self.deletion = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["prize"],), {})]).change_id
        self.assertEqual(42, self.version())
        self.before = (self.objects(), self.counts(), self.dump())

    objects = TheOwnersLibraryAt32MeetsMigration33.objects
    counts = TheOwnersLibraryAt32MeetsMigration33.counts

    def test_it_adds_the_column_null_in_every_change_there_was_and_an_undo_since_names_who(self):
        objects, counts, dump = self.before
        self.assertEqual([self.NAME], schema.ensure(self.db_path))
        self.assertEqual([(None,)] * (counts["changes"] + 1), self.query("SELECT undone_by FROM changes"),
                         "not recorded: the change the app at 42 undid too, and the step's own record")
        self.assertEqual([("undone",)], self.query("SELECT status FROM changes WHERE id = ?", (self.undone,)))
        self.assertEqual([(None,)], self.query("SELECT oldest_reader FROM schema_version WHERE version = 43"),
                         "it only adds: the app at 42 may go on opening the library")
        after = self.objects()
        self.assertEqual({k: v for k, v in objects.items() if k not in (("table", "changes"), ("table", "schema_version"))},
                         {k: v for k, v in after.items() if k not in (("table", "changes"), ("table", "schema_version"))},
                         "nothing else changed")
        counts.update(schema_version=counts["schema_version"] + 1, changes=counts["changes"] + 1)
        self.assertEqual(counts, self.counts())
        self.assertEqual(dump, self.dump(), "every row as it was")
        self.assertEqual([], backups(self.db_path), "an additive migration takes none")
        operation, version, status, summary = self.recorded()[-1]
        self.assertEqual(("migration 43: " + self.NAME, 42, "applied", schema.ADDITIVE),
                         (operation, version, status, summary["kind"]))
        self.assertIn("rows kept in changes", summary["checks"])
        conn = db.connect(db.readonly_uri(self.db_path), uri=True)
        self.addCleanup(conn.close)
        self.assertEqual([], journal.refusal(conn, self.deletion))
        journal.undo(self.db_path, self.deletion)
        self.assertEqual([(file_journal.UNDONE_HERE,)],
                         self.query("SELECT undone_by FROM changes WHERE id = ?", (self.deletion,)),
                         "an undo since names who: this PC")
        schema.forget()
        self.assertEqual([], schema.ensure(self.db_path), "a second open applies nothing")

    def test_the_app_at_42_still_opens_it_and_its_undo_leaves_the_column_empty(self):
        schema.ensure(self.db_path)
        with migration_names.up_to(42):
            self.assertEqual([], schema.ensure(self.db_path), "opened as it is, nothing migrated")
            # A change it makes now is at the library's own version, 43, which it may undo (a change from before 43
            # it refuses: migration 43 is not in its list, journal.schema_gap_blocker).
            made = journal.apply(self.db_path, "delete", [journal.delete("photos", (self.ids["finish"],), {})]).change_id
            journal.undo(self.db_path, made)
        self.assertEqual([("undone", None)],
                         self.query("SELECT status, undone_by FROM changes WHERE id = ?", (made,)),
                         "undone by the app at 42: not recorded")


# ---- What the code before a step meets in a library the step brought forward (D1) ----------------------------------------

@contextlib.contextmanager
def knowing(steps):
    """Within it the code knows `steps` and none after."""
    with unittest.mock.patch.object(schema, "MIGRATIONS", tuple(steps)), \
            unittest.mock.patch.object(schema, "LATEST", steps[-1].version):
        schema.forget()
        try:
            yield
        finally:
            schema.forget()


def structure(path):
    """(the triggers, {table: {"columns": {name: (notnull, default)}, "parents": tables its foreign keys name,
    "indexes": {name: unique}}}) of the library at `path`."""
    conn = db.connect(db.readonly_uri(path), uri=True)
    try:
        triggers = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
        tables = {}
        for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            if table.startswith("sqlite_"):
                continue
            tables[table] = {"columns": {row[1]: (row[3], row[4])
                                         for row in conn.execute('PRAGMA table_info("%s")' % table)},
                             "parents": {row[2] for row in conn.execute('PRAGMA foreign_key_list("%s")' % table)},
                             "indexes": {row[1]: row[2] for row in conn.execute('PRAGMA index_list("%s")' % table)}}
        return triggers, tables
    finally:
        conn.close()


def what_older_code_trips_on(test, migration):
    """What the code before `migration` would break in a library the step brought forward, for a step declared with
    `older_writes` (schema.Migration): the step run on a scratch library at the version before it, the schema compared.
    The new meaning (37's shape) and the stale derived value (40's) are review's: no schema shows them."""
    path = own_home.for_test(test).library("scratch_%d.db" % migration.version)
    before_it = tuple(m for m in migration_names.REAL if m.version < migration.version)
    with knowing(before_it):
        schema.ensure(path)
    triggers, was = structure(path)
    with knowing(before_it + (migration,)):
        schema.ensure(path)
    triggers_now, now = structure(path)
    problems = ["a trigger %s" % name for name in sorted(triggers_now - triggers)]
    cascaded = {table for pair in journal.CASCADES for table in pair}
    for table, shape in sorted(now.items()):
        if table in was:
            added = {column: given for column, given in shape["columns"].items() if column not in was[table]["columns"]}
            problems += ["a NOT NULL column %s.%s" % (table, column)
                         for column, (notnull, _) in sorted(added.items()) if notnull]
            problems += ["a column with a DEFAULT %s.%s" % (table, column)
                         for column, (notnull, default) in sorted(added.items())
                         if not notnull and default is not None and default.upper() != "NULL"]
            problems += ["a UNIQUE index %s on %s" % (index, table)
                         for index, unique in sorted(shape["indexes"].items()) if unique and index not in was[table]["indexes"]]
            # A table or column gone is refused by the runner itself (schema._dropped); an index is not.
            problems += ["a dropped index %s on %s" % (index, table)
                         for index in sorted(set(was[table]["indexes"]) - set(shape["indexes"]))]
            continue
        if table in journal.KEYS or table in cascaded:
            problems.append("a new table %s the journal keys or cascades to" % table)
        problems += ["a new table %s with a foreign key to %s" % (table, parent) for parent in sorted(shape["parents"] & set(was))]
    return problems


class WhatTheCodeBeforeAStepMeets(unittest.TestCase):
    """A step declared with `older_writes` lets the code before it open the library (schema.opens); it qualifies only if
    it is additive (refused where declared otherwise), it takes nothing away and that code's writes leave what it adds NULL. Of the real steps only 43 is declared with one, so the check is held to its word by
    synthetic steps, each adding to `tag_taxonomy` or a table of its own."""

    WRITER = "the test's refill"

    def tripped(self, *statements, keyed=False):
        def apply(conn):
            for statement in statements:
                conn.execute(statement)
        declared = step(apply=apply, older_writes=self.WRITER)
        keys = {migration_names.STEP_TABLE: ("id",)} if keyed else {}
        with unittest.mock.patch.dict(journal.KEYS, keys):
            return what_older_code_trips_on(self, declared)

    def test_every_real_step_declared_with_a_writer_passes(self):
        for migration in schema.MIGRATIONS:
            if migration.older_writes is not None:
                with self.subTest(version=migration.version):
                    self.assertEqual([], what_older_code_trips_on(self, migration))

    def test_a_nullable_column_an_index_and_a_table_of_its_own_pass(self):
        self.assertEqual([], self.tripped("ALTER TABLE tag_taxonomy ADD COLUMN tagpup_test_note TEXT",
                                          "CREATE INDEX tagpup_test_by_note ON tag_taxonomy(tagpup_test_note)",
                                          "CREATE TABLE %s (id INTEGER PRIMARY KEY, note TEXT NOT NULL)"
                                          % migration_names.STEP_TABLE))

    def test_each_shape_the_older_code_breaks_is_named(self):
        table = migration_names.STEP_TABLE
        shapes = {
            "a trigger tagpup_test_goes": ("CREATE TABLE %s (id INTEGER PRIMARY KEY)" % table,
                                           "CREATE TRIGGER tagpup_test_goes AFTER DELETE ON photos BEGIN DELETE FROM %s; END"
                                           % table),
            "a NOT NULL column tag_taxonomy.tagpup_test_rank": (
                "ALTER TABLE tag_taxonomy ADD COLUMN tagpup_test_rank INTEGER NOT NULL DEFAULT 0",),
            "a new table %s with a foreign key to photos" % table: (
                "CREATE TABLE %s (id INTEGER PRIMARY KEY, photo_id INTEGER REFERENCES photos(id))" % table,),
            "a UNIQUE index tagpup_test_once on tag_taxonomy": (
                "CREATE UNIQUE INDEX tagpup_test_once ON tag_taxonomy(tag, name)",),
            "a column with a DEFAULT tag_taxonomy.tagpup_test_shape": (
                "ALTER TABLE tag_taxonomy ADD COLUMN tagpup_test_shape TEXT DEFAULT 'still'",),
            "a dropped index idx_embeddings_stamp on embeddings": ("DROP INDEX idx_embeddings_stamp",),
        }
        for problem, statements in shapes.items():
            with self.subTest(problem):
                self.assertEqual([problem], self.tripped(*statements))
        with self.subTest("keyed"):
            self.assertEqual(["a new table %s the journal keys or cascades to" % table],
                             self.tripped("CREATE TABLE %s (id INTEGER PRIMARY KEY)" % table, keyed=True))


class OnlyAStepThatAddsMayLetOlderCodeIn(unittest.TestCase):
    def test_a_destructive_step_that_names_a_writer_cannot_be_declared(self):
        with self.assertRaisesRegex(ValueError, "only an additive step"):
            step(schema.DESTRUCTIVE, migration_names._drop_tag_embeddings, (), older_writes="a writer")


def db_rows(path, sql):
    conn = db.connect(db.readonly_uri(path), uri=True)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


# ---- A library below the baseline ----------------------------------------------------------

class ALibraryBelowTheBaseline(unittest.TestCase):
    """A library older than TagPup can bring forward is refused, not converted, whatever opens it (owner, 2026-10-15; the
    baseline moved from 14 to 32 the same day: every live library is at 32, the snapshots and backups below it cannot be
    restored)."""

    def library_at(self, version):
        home = own_home.for_test(self)
        path = home.library("harbour.db")
        schema.ensure(path)
        conn = db.connect(path)
        try:
            conn.execute("DELETE FROM schema_version")
            conn.execute("INSERT INTO schema_version (version, name, applied_at) VALUES (?, 'an old step', '2026-09-01 00:00:00')",
                         (version,))
            conn.commit()
        finally:
            conn.close()
        schema.forget()
        return path

    def test_is_refused_with_a_sentence_and_nothing_is_written_or_backed_up(self):
        for version in (31, 13):
            with self.subTest(version=version):
                path = self.library_at(version)
                before = digest(path)
                with self.assertRaises(schema.TooOld) as refused:
                    schema.ensure(path)
                self.assertIsInstance(refused.exception, schema.NewerLibrary, "every place that answers a newer library answers it")
                self.assertIn("older than TagPup can bring forward", str(refused.exception))
                self.assertIn("restore a newer snapshot", str(refused.exception))
                self.assertEqual((version, schema.BASELINE), (refused.exception.found, refused.exception.known))
                self.assertEqual(before, digest(path), "not even the table of migrations is written")
                self.assertEqual([], backups(path))
                self.assertFalse(schema.migrating(path))
                self.assertEqual(refused.exception.args[0], schema.newer_problem(path))   # the CLI, the MCP and the doctor
                with self.assertRaises(schema.TooOld):
                    schema.ensure(path)   # and again: nothing was remembered as current

    def test_the_recovery_tools_still_read_it_as_it_is(self):
        path = self.library_at(31)
        before = digest(path)
        with schema.reading_newer():
            self.assertEqual([], schema.ensure(path))
        self.assertIn("older than TagPup can bring forward", schema.newer_note(path))
        self.assertEqual(before, digest(path))

    def test_a_current_library_is_opened_without_a_write_a_migration_or_a_backup(self):
        home = own_home.for_test(self)
        path = home.library("harbour.db")
        schema.ensure(path)
        schema.forget(path)
        before = digest(path)
        self.assertIsNone(schema.newer_problem(path))
        self.assertEqual([], schema.ensure(path))
        self.assertEqual(before, digest(path))
        self.assertEqual([], backups(path))
        self.assertEqual(schema.LATEST, schema.version_of(path))

    def test_an_empty_file_is_a_new_library_not_an_old_one(self):
        home = own_home.for_test(self)
        path = home.library("harbour.db")
        conn = db.connect(path)
        conn.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
        conn.commit()
        conn.close()   # a crash between the table of migrations and the baseline leaves exactly this
        self.assertIsNone(schema.newer_problem(path))
        self.assertEqual([m.name for m in schema.MIGRATIONS], schema.ensure(path))
        self.assertEqual([], backups(path))


class ANewLibrary(unittest.TestCase):
    def test_is_made_without_a_backup_or_a_record_of_each_step(self):
        # Making a library is not migrating one: there is nothing to keep or undo.
        home = own_home.for_test(self)
        path = home.library("harbour.db")
        schema.ensure(path)
        self.assertEqual([], backups(path))
        self.assertEqual([(0,)], db_rows(path, "SELECT COUNT(*) FROM changes"))
        self.assertEqual([(version, None) for version in range(32, 42)] + [(42, 42), (43, None)],
                         db_rows(path, "SELECT version, oldest_reader FROM schema_version ORDER BY version"),
                         "made through 43; 42 says the oldest code that may open it, and 43 only added")
        self.assertEqual([], db_rows(path, "SELECT name FROM sqlite_master WHERE name IN ('faces_pending', 'idx_faces_name',"
                                           " 'idx_photo_people_name')"),
                         "made at the baseline and taken to 39 by the same runner")
        self.assertEqual([("CREATE INDEX idx_photos_clips ON photos(id) WHERE kind = 'video'",)],
                         db_rows(path, "SELECT sql FROM sqlite_master WHERE name = 'idx_photos_clips'"),
                         "the clips' index from migration 39, as a library migrated to 39 has it")
        self.assertEqual([("idx_embeddings_stamp",)], db_rows(path, "SELECT name FROM sqlite_master WHERE name = 'idx_embeddings_stamp'"),
                         "the index from migration 35, not the baseline")
        self.assertEqual([("face_embeddings",)], db_rows(path, "SELECT name FROM sqlite_master WHERE name = 'face_embeddings'"))
        self.assertNotIn("embedding", [row[1] for row in db_rows(path, "PRAGMA table_info(faces)")])
        self.assertEqual(["parent", "heartbeat", "progress", "actor"], [row[1] for row in db_rows(path, "PRAGMA table_info(job_runs)")][-4:],
                         "the runs' columns from migration 36")
        self.assertEqual(["kind", "width", "height", "camera", "lens"],
                         [row[1] for row in db_rows(path, "PRAGMA table_info(photos)")][-5:],
                         "the kind from migration 37, the picture's size from 39")
        self.assertEqual(["patch", "patch_before"], [row[1] for row in db_rows(path, "PRAGMA table_info(change_files)")][-2:],
                         "the patch's record from migration 37")

    def test_made_by_two_processes_at_once_is_made_once(self):
        home = own_home.for_test(self)
        path = home.library("harbour.db")
        code = ("import sys; sys.path.insert(0, %r); from tagpup.store import schema; print(len(schema.ensure(%r)))"
                % (ROOT, path))
        env = dict(os.environ, TAGPUP_HOME=home.root)
        running = [processes.start([sys.executable, "-c", code], env=env, stdout=-1, stderr=-1, text=True) for _ in range(2)]
        answers = []
        for each in running:
            out, err = each.communicate(timeout=120)
            self.assertEqual(0, each.returncode, err)
            answers.append(out.strip())
        self.assertEqual(12, sum(int(answer) for answer in answers), answers)
        self.assertEqual([(version,) for version in range(32, 44)],
                         db_rows(path, "SELECT version FROM schema_version ORDER BY version"))


if __name__ == "__main__":
    unittest.main()
