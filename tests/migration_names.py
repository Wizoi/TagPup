"""Synthetic migrations for the tests that need a library BEHIND the code, or the runner doing a step (docs/DATABASE.md,
"The baseline").

The real migrations 1 to 31 are gone (the baseline, schema 32, makes a new library whole, and 33 follows it), so a library is
made at the latest real schema. A test that needs one behind the code makes it: the library is made the real way
(`schema.ensure`) and the code is given a step it has not yet run, for as long as the test says:

    with migration_names.ahead():                        # one additive step, the latest real + 1
        schema.ensure(path)                              # -> ["a step"]
    self.enterContext(migration_names.ahead(step(...)))  # for the whole test

`step` is the migration a test declares (version = the latest + 1 unless given). The steps are the test's; nothing here is a
real schema change, so a test that holds a library at a version holds it with these. `up_to(32)` is the app before the real
migration 33: a library it makes is at 32, as the owner's were, and it refuses one at 33. A step keeps `older_writes` None
(it raises the library's oldest reader: the code before it refuses the library) unless the test declares the writer.
"""
import contextlib
import json
from unittest import mock

from tagpup.core import dates, paths
from tagpup.store import file_journal, journal, schema
from tagpup.store import photos as store_photos
from tagpup.store import roots as store_roots

#: The migrations the code really has: `ahead` adds to these, however many times it is nested.
REAL = schema.MIGRATIONS

#: The latest real schema: what `schema.LATEST` is outside `ahead`, which changes it for as long as it holds.
BASE = REAL[-1].version

#: The tables the journal keys that a real migration made, by its version: the app before it neither keys nor cascades to
#: them (`up_to`), so a journaled delete on a library without the table plans no read of it. Kept by hand: a migration
#: that makes a table it adds to `journal.KEYS` adds it here too, which
#: test_migrations.TheRealMigrations.test_the_app_before_each_one_keys_only_the_tables_its_library_has holds.
JOURNALED_SINCE = {33: ("face_embeddings",), 38: ("embedding_frames",)}

#: The migration that records who undid a change: the app before it wrote no one (`up_to`).
UNDONE_BY_SINCE = 43

#: The migration that gave a photo's row its camera and lens: the app before it dated a photo's `taken` and `year` alone
#: (`date_before_40`), which `up_to` an earlier version dates by.
CAMERA_SINCE = 40


def date_before_40(conn, photo_ids=None):
    """store.photos.date_photos as the app before migration 40 ran it: `taken` and `year` alone, by today's rule
    (tagpup.core.dates); a library before 37 has no `kind`, every row of it a photo (37 gave each 'photo')."""
    kind = "kind" if "kind" in schema.table_columns(conn, "photos") else "'photo'"
    query, params = "SELECT id, path, raw_metadata, %s FROM photos" % kind, ()
    if photo_ids is not None:
        params = tuple(photo_ids)
        query += " WHERE id IN (%s)" % ",".join("?" * len(params))
    roots = store_roots.roots_for(conn)
    for row_id, path, raw_json, of_kind in conn.execute(query, params).fetchall():
        try:
            raw = json.loads(raw_json) if raw_json else {}
        except ValueError:
            raw = {}
        native = paths.from_row(path, roots)
        conn.execute("UPDATE photos SET taken = ?, year = ? WHERE id = ?",
                     (dates.date_taken(raw, native, of_kind), dates.photo_year(raw, native, of_kind), row_id))


#: The table the default step makes (and touches): one of its own, no table the journal keys.
STEP_TABLE = "tagpup_test_step"


def _add_the_step_table(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS %s (id INTEGER PRIMARY KEY)" % STEP_TABLE)


def _drop_tag_embeddings(conn):
    conn.execute("DROP TABLE tag_embeddings")


def step(kind=schema.ADDITIVE, apply=None, touches=None, checks=None, version=None, name="a step", older_writes=None):
    """A migration after the last, for a test: by default an additive one that adds a table of its own, which raises the
    library's oldest reader (`older_writes` None: the code before it refuses the library)."""
    if apply is None:
        apply = _add_the_step_table
        touches = (STEP_TABLE,) if touches is None else touches
    touches = tuple(touches or ())
    return schema.Migration(version or schema.LATEST + 1, name, apply, kind, "a test's", touches,
                            (schema.RowsKept(but=touches),) + schema.STANDARD if checks is None else checks,
                            older_writes=older_writes)


def two_steps():
    """The two steps after the latest real one, as a test declares them: an additive one that adds a table, then a destructive one that drops
    `tag_embeddings` (a table the journal does not key, empty or not)."""
    first = step()
    return first, step(schema.DESTRUCTIVE, _drop_tag_embeddings, (), version=first.version + 1, name="a step that destroys")


@contextlib.contextmanager
def ahead(*steps):
    """Within it the code knows `steps` (one default additive step when none is given) after the latest real migration, so a
    library at the baseline is behind them. The libraries this process found current are forgotten on the way in and out: the
    next open reads the file."""
    steps = steps or (step(),)
    with mock.patch.object(schema, "MIGRATIONS", REAL + tuple(steps)), \
            mock.patch.object(schema, "LATEST", steps[-1].version):
        schema.forget()
        try:
            yield steps
        finally:
            schema.forget()
    schema.forget()


@contextlib.contextmanager
def up_to(version):
    """Within it the code knows the real migrations up to `version` and none after: the app as it was before the next one was
    written, its journal keying none of the tables a later one made (JOURNALED_SINCE), before 40 dating a photo without its
    camera (date_before_40), before 43 stamping no one as having undone a change (file_journal.undone_by), and before 42 judging a newer library by its version alone (schema.READER_SINCE). The libraries this process found current are forgotten on the way in and out."""
    kept = tuple(m for m in REAL if m.version <= version)
    later = {table for since, tables in JOURNALED_SINCE.items() if since > version for table in tables}
    keys = {table: key for table, key in journal.KEYS.items() if table not in later}
    cascades = {pair: how for pair, how in journal.CASCADES.items() if pair[1] not in later and pair[0] not in later}
    dating = (mock.patch.object(store_photos, "date_photos", date_before_40) if version < CAMERA_SINCE
              else contextlib.nullcontext())
    # The app before READER_SINCE never read a library's oldest reader: it refused every newer library by its version.
    reading = (mock.patch.object(schema, "oldest_reader", schema.version) if version < schema.READER_SINCE
               else contextlib.nullcontext())
    # The app before 43 stamped no one as having undone a change.
    undoing = (mock.patch.object(file_journal, "undone_by", lambda conn, change_id: None) if version < UNDONE_BY_SINCE
               else contextlib.nullcontext())
    with mock.patch.object(schema, "MIGRATIONS", kept), mock.patch.object(schema, "LATEST", kept[-1].version), \
            mock.patch.object(journal, "KEYS", keys), mock.patch.object(journal, "CASCADES", cascades), dating, reading, \
            undoing:
        schema.forget()
        try:
            yield kept
        finally:
            schema.forget()


def operations(*steps):
    """What the journal calls those migrations (`changes.operation`): ["migration 33: a step", ...]."""
    return ["migration %d: %s" % (m.version, m.name) for m in steps]
