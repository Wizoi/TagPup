"""A file of the home with a schema of its own: the usage file (tagpup.store.usage) and the collections file
(tagpup.store.collections), each in a folder of its own in the data folder, never inside a library.

Its schema has a version (PRAGMA user_version), made whole by the first write that finds the file without one, in that
write's IMMEDIATE transaction: two processes making it make it once; the folder is made then too. A read of a file that
is not there, or of one with no schema yet (a first write that raised leaves one, rolled back), answers `nothing`
(nothing kept yet). A file of an older version is brought up to this one by its `upgrades`, each step (it may add
tables and columns, or remake a table) in one IMMEDIATE transaction under the write lock (as the accounts file's): by the first write, or by a read that finds it
older, which writes that once and reads after; of two processes at once one upgrades and the other finds it done. A
file of a newer version (an older app beside a newer one), or one that cannot be read or written,
raises Unavailable with a sentence naming the file; a rule of the schema a write's work broke (a unique index, a
CHECK) raises its sqlite3.IntegrityError, as the accounts file's write does: the file is whole, the write was wrong. Reads
are read-only. Through tagpup.store.db alone, which owns the
journal mode, the busy timeout and the per-file write lock.
"""
import os
import sqlite3

from tagpup.core.result import Unavailable
from tagpup.store import db


class HomeFile:
    """One kind of home file: `what` names it in a sentence ("The usage file"), `tables` its schema, `version` the one
    the code reads and writes, `upgrades` {version: the statements that bring a file of the version before to it}."""

    def __init__(self, what, tables, version, upgrades=None):
        self.what, self.tables, self.version, self.upgrades = what, tables, version, dict(upgrades or {})

    def _unavailable(self, why):
        return Unavailable("%s %s" % (self.what, why))

    @staticmethod
    def _unmade(conn):
        """No schema yet: version 0 and no table, the file a first write makes whole."""
        return (conn.execute("PRAGMA user_version").fetchone()[0] == 0
                and not conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone())

    def _check(self, conn):
        found = conn.execute("PRAGMA user_version").fetchone()[0]
        if found != self.version:
            raise self._unavailable("is of version %d, not %d" % (found, self.version))

    def _older(self, conn):
        """Is the file of a version before this one that `upgrades` brings up to it?"""
        found = conn.execute("PRAGMA user_version").fetchone()[0]
        return 0 < found < self.version and all(step in self.upgrades for step in range(found + 1, self.version + 1))

    def _upgrade(self, conn):
        found = conn.execute("PRAGMA user_version").fetchone()[0]
        for step in range(found + 1, self.version + 1):
            for statement in self.upgrades[step]:
                conn.execute(statement)
        conn.execute("PRAGMA user_version = %d" % self.version)

    def read(self, path, work, nothing=None):
        """`work(cursor)` on the file, read-only; `nothing` when it is not there yet. A file of an older version is
        upgraded first, by one write."""
        if not os.path.isfile(path):   # unbounded: a home file, not a photo
            return nothing
        older = object()

        def checked(cursor):
            if self._unmade(cursor):
                return nothing
            if self._older(cursor):
                return older
            self._check(cursor)
            return work(cursor)
        try:
            found = db.read_with_connection(path, checked)
            if found is older:
                self.write(path, lambda conn: None)
                found = db.read_with_connection(path, checked)
            return found
        except sqlite3.DatabaseError as error:
            raise self._unavailable("cannot be read (%s)" % type(error).__name__) from error

    def write(self, path, work):
        """`work(conn)` in one IMMEDIATE transaction under the file's write lock, committed after; the file made whole
        first, in the same transaction, when it has no schema yet."""
        os.makedirs(os.path.dirname(path), exist_ok=True)

        def run(conn):
            db.begin(conn, immediate=True)
            if self._unmade(conn):
                for statement in self.tables:
                    conn.execute(statement)
                conn.execute("PRAGMA user_version = %d" % self.version)
            elif self._older(conn):
                self._upgrade(conn)
            self._check(conn)
            return work(conn)
        try:
            return db.write_with_connection(path, run, label=self.what)
        except sqlite3.IntegrityError:
            raise
        except sqlite3.DatabaseError as error:
            raise self._unavailable("cannot be written (%s)" % type(error).__name__) from error
