"""Libraries and code drift apart (D22, D23; docs/plans/server-install-and-updates.md, D1; tagpup.store.schema.opens).

The owner's scenario: an update while working, then a rollback to the version before, with the libraries open. A step that
only adds, and names the writer that fills what it adds when older code wrote the row (`Migration.older_writes`), leaves the
library's oldest reader where it was: the code before it opens the library as it is and writes it, what it adds is NULL in
the rows that code wrote, and the writer fills them once the newer code is back. A step that destroys raises the number,
and the code before it is refused in the same sentence as ever. During a hand-over the old server, which found the library
current, is no longer refused by the recheck while the new one migrates such a step: both write, nothing is lost. An undo
across a step the code does not know is refused as before (journal.schema_gap_blocker).

The newer code is the real migrations and a synthetic step after them (tests/migration_names.py), in one process: no
subprocess. The library is made the real way in a home of its own; the names are fictional.
"""
import contextlib
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import migration_names  # noqa: E402
import own_home  # noqa: E402
from migration_names import step  # noqa: E402

from tagpup.core.library import Library  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db, journal, schema  # noqa: E402

#: The writer the synthetic step names: what fills a tag's note when older code wrote the row.
WRITER = "fill_notes, the test's refill of a tag's note"


def _add_a_note(conn):
    conn.execute("ALTER TABLE tag_taxonomy ADD COLUMN tagpup_test_note TEXT")


def noting():
    """The newer code's one step: an additive column, NULL until its writer fills it, which the code before it may write past."""
    return step(apply=_add_a_note, older_writes=WRITER, name="a tag carries a note")


def fill_notes(path):
    """The writer the step names, as the newer code runs it: every tag without a note gets one."""
    conn = db.connect(path)
    try:
        conn.execute("UPDATE tag_taxonomy SET tagpup_test_note = 'noted ' || tag WHERE tagpup_test_note IS NULL")
        conn.commit()
    finally:
        conn.close()


def look(path, sql):
    conn = db.connect(db.readonly_uri(path), uri=True)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


class OneLibrary(unittest.TestCase):
    def setUp(self):
        self.path = own_home.for_test(self).library("harbour.db")
        library_actions.create(self.path)
        self.addCleanup(schema.forget)
        # The oldest code a new library names: the last step that moved it, never LATEST by assumption (migration 43
        # only added, so a library made today still names 42).
        self.oldest = self.numbers()[1]

    def write(self, tag, **values):
        """A journaled change, as each version of the app makes one: a node of the tree."""
        return journal.apply(self.path, "add a node", [journal.insert("tag_taxonomy", dict(tag=tag, name=tag, **values))]).change_id

    def notes(self):
        return dict(look(self.path, "SELECT tag, tagpup_test_note FROM tag_taxonomy WHERE tag IN "
                                    "('Alder', 'Birch', 'Cedar', 'Dogwood')"))

    def numbers(self):
        """(the library's version, its oldest reader)."""
        return look(self.path, "SELECT MAX(version), MAX(oldest_reader) FROM schema_version")[0]

    def backups(self):
        folder = Library(self.path).backups
        return [name for name in os.listdir(folder) if name.startswith("harbour.before-")] if os.path.isdir(folder) else []

    def refusal(self, change_id):
        conn = db.connect(db.readonly_uri(self.path), uri=True)
        try:
            return journal.refusal(conn, change_id)
        finally:
            conn.close()


class AnUpdateRolledBackAndForwardWithTheLibraryOpen(OneLibrary):
    """D22: old code, new code, old code, new code on one library."""

    def test_nothing_is_lost_and_the_named_writer_fills_what_the_older_code_left_null(self):
        added = noting()
        alder = self.write("Alder")                                    # the version installed today
        with migration_names.ahead(added):                             # updated
            self.assertEqual([added.name], schema.ensure(self.path))
            self.write("Birch", tagpup_test_note="noted Birch")
        self.assertEqual((schema.LATEST + 1, self.oldest), self.numbers(), "the step left the oldest reader where it was")
        # Rolled back, the library open: the code before the step opens it as it is and writes it.
        self.assertIsNone(schema.newer_problem(self.path))
        self.assertEqual([], schema.ensure(self.path), "nothing migrated")
        cedar = self.write("Cedar")
        self.assertEqual({"Alder": None, "Birch": "noted Birch", "Cedar": None}, self.notes())
        self.assertEqual([], self.refusal(cedar), "its own change, made at the library's version, stays undoable")
        [why] = self.refusal(alder)
        self.assertIn("migration %d is not known" % added.version, why, "a change made before the step it does not know")
        with migration_names.ahead(added):                             # updated again
            self.assertEqual([], schema.ensure(self.path))
            self.assertEqual([], self.refusal(alder), "the newer code knows the step only added")
            fill_notes(self.path)
            self.write("Dogwood", tagpup_test_note="noted Dogwood")
        self.assertEqual({"Alder": "noted Alder", "Birch": "noted Birch", "Cedar": "noted Cedar", "Dogwood": "noted Dogwood"},
                         self.notes())
        self.assertEqual(((schema.LATEST + 1, self.oldest), []), (self.numbers(), self.backups()))

    def test_the_updater_judges_a_library_by_a_releases_numbers_before_a_rollback(self):
        added = noting()
        with migration_names.ahead(added):
            schema.ensure(self.path)
            # Asked by the newer code, of the release before it, and of one older than the library's oldest reader.
            self.assertEqual((schema.OPENS, added.version),
                             schema.judged(self.path, schema.BASELINE, added.version - 1))
            self.assertEqual((schema.NEWER, added.version),
                             schema.judged(self.path, schema.BASELINE, self.oldest - 1))
            self.assertEqual((schema.TOO_OLD, added.version),
                             schema.judged(self.path, added.version + 1, added.version + 1))

    def test_a_step_that_destroys_refuses_the_older_code_with_its_sentence(self):
        added = noting()
        destroying = migration_names.two_steps()[1]._replace(version=added.version + 1)
        with migration_names.ahead(added, destroying):
            self.assertEqual([added.name, destroying.name], schema.ensure(self.path))
        self.assertEqual((destroying.version, destroying.version), self.numbers())
        with self.assertRaises(schema.NewerLibrary) as refused:
            schema.ensure(self.path)
        self.assertEqual((destroying.version, schema.LATEST), (refused.exception.found, refused.exception.known))
        self.assertEqual(schema.newer_problem(self.path), str(refused.exception))
        self.assertIn("made by a newer version of TagPup", str(refused.exception))
        with self.assertRaises(schema.NewerLibrary):
            self.write("Cedar")
        self.assertEqual({}, self.notes(), "nothing written")


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@contextlib.contextmanager
def the_new_server(*steps):
    """The new version beside the old in a hand-over: it knows `steps` after the real ones. The old one's memory of the
    library is left as it was (another process's would be): the new one opens past it (schema._ensure)."""
    with mock.patch.object(schema, "MIGRATIONS", migration_names.REAL + steps), \
            mock.patch.object(schema, "LATEST", steps[-1].version):
        yield


class AHandOverWhileTheNewServerMigrates(OneLibrary):
    """D23: the old server found the library current and holds a read mark, as a server's thread does; the new one migrates
    an additive step and both go on writing."""

    def setUp(self):
        super().setUp()
        self.clock = Clock()
        patch = mock.patch.object(schema, "_clock", self.clock)
        patch.start()
        self.addCleanup(patch.stop)
        self.assertEqual([], schema.ensure(self.path), "found current, and remembered")
        self.reader = db.connect(db.readonly_uri(self.path), uri=True)
        self.reader.execute("BEGIN")
        self.reader.execute("SELECT COUNT(*) FROM schema_version").fetchall()
        self.addCleanup(self.reader.close)

    def test_the_recheck_lets_the_old_server_write_and_nothing_either_wrote_is_lost(self):
        added, stat = noting(), schema._identity(self.path)
        self.write("Alder")
        with the_new_server(added):
            self.assertEqual([added.name], schema._ensure(self.path))
            self.write("Birch", tagpup_test_note="noted Birch")
        self.assertEqual(stat, schema._identity(self.path), "the premise: the main file is not written, the recheck is asked")
        self.clock.now += schema.RECHECK_SECONDS + 1
        with mock.patch.object(schema, "_still_current", wraps=schema._still_current) as asked:
            self.assertEqual([], schema.ensure(self.path))
        self.assertEqual(1, asked.call_count)
        self.write("Cedar")                                            # the old server, still draining
        with the_new_server(added):
            self.write("Dogwood", tagpup_test_note="noted Dogwood")
            fill_notes(self.path)
        self.assertEqual({"Alder": "noted Alder", "Birch": "noted Birch", "Cedar": "noted Cedar", "Dogwood": "noted Dogwood"},
                         self.notes())
        self.assertEqual(((added.version, self.oldest), []), (self.numbers(), self.backups()))


class TheOneJudge(unittest.TestCase):
    """schema.opens, by the numbers alone: what the updater asks of a release's baseline and LATEST too."""

    def test_its_four_answers(self):
        for found, reader, said in ((31, None, schema.TOO_OLD), (0, None, schema.TOO_OLD), (40, None, schema.MIGRATES),
                                    (42, None, schema.OPENS), (44, 42, schema.OPENS), (44, 43, schema.NEWER),
                                    (44, 44, schema.NEWER)):
            with self.subTest(found=found, reader=reader):
                self.assertEqual(said, schema.opens(found, reader, 32, 42))


if __name__ == "__main__":
    unittest.main()
