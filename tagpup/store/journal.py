"""The journal: each bulk edit of a library recorded as what it found and what it left.

Every bulk operation copied the whole library before it wrote (db.backup: 1.4 GB for
photo_index, five kept), and could be undone only by restoring that copy over
everything done since. Here a change is recorded instead, in the library, one row of
`change_rows` per changed column (migration 9; docs/ARCHITECTURE.md, phase 7.5), with
SQLite's session extension as the model for its semantics -- old and new values,
inverted to undo, applied only where the rows are what the change expects. The
extension itself is reachable from Python only through APSW, a second owner of the
database beside tagpup.store.db, so its semantics are copied, not the library.

A change is a list of `Edit`s: insert, update or delete one row of a table in KEYS,
each with what the plan read of the row (`expect`). Then:

- **apply**: under the write lock, in one transaction, read each row, refuse the whole
  change if any is not what the plan read, write, record, mark it `derived_pending`,
  commit; then rebuild what the change touched of the derived data (each touched
  photo's people and dates) and mark it `applied`. A crash between the two leaves it
  `derived_pending`, and `settle` finishes it the next time a process opens the library.
  An edit marked `skippable` whose row is not what the plan read is left out of the
  change instead, and listed (`Applied.skipped`): only a refresh, whose rows are
  independent, uses it.
- **undo**: the same with old and new swapped, refused when a row is not what the
  change left, when a newer change touched the same rows (named), or when the schema
  has moved on since. Undoing an insert is refused while rows made since depend on the
  row; rows the change itself inserted do not count against an insert's undo (a face and
  the vector given with it go together: `_not_as_left`).
- **rehearse**: the change and its undo inside a transaction that is rolled back,
  saying whether the undo restored every row exactly. Nothing is written.

A change whose rows its writer writes itself is recorded instead (`record`), applied, in
the writer's transaction. A kind whose way back is not the inverse of its rows names its own
(OWN_UNDO): the setting of a root, whose undo converts the root's rows back by their structure. One may be added to in later transactions of its own
(`add_counts`, while `kept`): a retiring of vectors continues its change and adds each
piece's counts in that piece's transaction, so a change stopped part-way says what was
committed. (The face pass, deleted 2026-10-27, added each photo's rows so; its changes
stay in the journals and are undone as recorded.)

Either way a write is refused, before anything is written, when it would leave a row
naming a row that is not there -- a face put back on a photo deleted since, a node under
a parent deleted since -- or break a UNIQUE constraint (`_blocked`): the journal writes
on connections with foreign keys off, so SQLite would not say. Both are read from the
schema, as the cascade guard reads it. An IntegrityError SQLite raises all the same
becomes a Refusal, the transaction rolled back.

A delete takes more than its row: triggers delete a face's crop and a photo's vectors,
people and suggestions, and ON DELETE CASCADE, on a connection with foreign keys on,
a node's children and a photo's faces. The journal writes on connections with foreign
keys off and makes each of those explicit (CASCADES): recorded as deletes of their own,
rebuilt, or forbidden -- but for a cache (CACHES), which the trigger takes and nothing
records. `tests/test_journal_keys_and_cascades.py` holds every cascade of a new library
to one of those, and every journaled table to keys SQLite never hands out again, so an
undo that puts a row back cannot meet a newer one.

A library that holds a root (tagpup.store.roots) holds a photo's path, its raw_metadata's
SourceFile, a suggestion's paths and the folders of the two folder settings as the root's row
(`@pictures/2024/a.jpg`), and the journal speaks of them in that one form: the values an edit
carries -- native, as everything above the store spells them -- are converted before they are
compared with a row or written (`_canonical`), what a change records is the row form, and a
change recorded before the library was adopted, whose values are native, is converted the same
way when it is read (`_load`), so that undoing it writes the row form for a rooted photo and
never a native row beside the rooted one. Both sides of every comparison are converted, so a
row and a value that name the same file are equal however either is spelled. A library with no
roots is read and written exactly as before.

Refusals name tables, row keys and columns, never values: the library is photographs of
real people, many of them minors.
"""
import collections
import json
import logging
import re
import sqlite3
import threading
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from tagpup.core import dates, paths
from tagpup.store import db, derived, faces_detected, file_journal, people, person_ids, schema
from tagpup.store import photos as store_photos
from tagpup.store import roots as store_roots

logger = logging.getLogger(__name__)

#: The tables a change may write, by the columns that key a row. Each key is one SQLite
#: never gives out again: an AUTOINCREMENT id, or the id of a row that has one -- or a
#: name that means the same row whenever it is used (NAMED).
KEYS = {
    "photos": ("id",),
    "faces": ("id",),
    "tag_taxonomy": ("id",),
    "face_embeddings": ("face_id", "model"),
    "embeddings": ("photo_id", "model"),
    # A clip's frames 1 to 4 beside its vector (migration 38): recorded with its photo, put back with it by an undo.
    "embedding_frames": ("photo_id", "model", "frame"),
    "suggestions": ("photo_id",),
    "settings": ("key",),
    # A photo's record of the detector that looked at it, keyed by the photo's id, which SQLite never hands out again
    # (photos is AUTOINCREMENT); no foreign key, a row whose photo is gone being read as none (tagpup.store.faces_detected).
    # Journaled only by the deletion of the old detector's rows (the live journals' "delete old detector rows (mtcnn)",
    # tagpup.services.journal.RETIRED, whose undo is refused): History reads the rows it recorded; the index and Suggest
    # record their detections unjournaled, as indexing is.
    "faces_detected": ("photo_id",),
}

#: Tables keyed by a photo's id without a foreign key to it: (table, the table the id is of).
UNLINKED = {"faces_detected": "photos"}

#: Caches: rows made again from the file whenever they are missing, so never part of a change (owner, 2026-10-27). A face's
#: crop is cut again from its photo when asked for (tagpup.services.photos.face_crop, images.face_crop_of), upright by the
#: Orientation the photo has then. Not in KEYS: no change records one, the trigger face_crops_go_with_their_face takes it
#: with its face and nothing puts it back. A row of one recorded by a change made before (a face pass's inserts, a
#: deletion's) is left out when the change is read (NOT_CACHED: _load and History): an undo neither asks for it nor writes it back.
CACHES = ("face_crops",)

#: The one statement that a cache's rows are not a change's rows, for every read of change_rows that counts, lists or
#: loads what a change wrote (history's counts and keys, _load): a cache's rows an old change recorded stay unread.
NOT_CACHED = " AND table_name NOT IN (%s)" % ",".join("'%s'" % table for table in CACHES)

#: Tables keyed by a name, not by an id SQLite hands out: a row put back under its name is
#: the same thing again -- a setting is "renaming.format" whichever row holds it -- so
#: a key used again cannot mean another row (tests/test_journal_keys_and_cascades.py).
NAMED = ("settings",)

#: Derived tables: never journaled, rebuilt from what a change touched (`_derive`).
DERIVED = derived.ALL

#: Derived columns of journaled tables, rebuilt from the row's other columns after each
#: write (a photo's dates, camera and lens, from its metadata and path: store.photos.date_photos). An inserted photo is
#: recorded as written, before they are filled in, so an undo does not hold a row to them: it would find
#: every inserted photo changed since.
#:
#: A face's `tag_id` is NOT one: it is the person (docs/ARCHITECTURE.md, "People by id, stage 2"), recorded
#: with the change like any column, and `name` beside it is only its cache (`cache_columns`).
DERIVED_COLUMNS = {"photos": ("taken", "year", "camera", "lens")}


def cache_columns(table, values):
    """The columns of a recorded row that only repeat another, so a change is not held to them: a face's `name` beside the
    `tag_id` of its person -- the cache of the node's leaf, which a rename of the node changes without changing the face --
    and, in a row recorded with a name and no `tag_id`, the `tag_id`: it is what the name is, given by the settle that follows
    a write (person_ids). A row recorded with neither, or with a `tag_id`, is held to what it says."""
    if table != "faces":
        return ()
    if values.get("tag_id") is not None:
        return ("name",)
    if "tag_id" in values and values.get("name") is not None:
        return ("tag_id",)
    return ()

RECORDED, REBUILT, FORBIDDEN = "recorded", "rebuilt", "forbidden"

#: What deleting a row of one table takes from another -- (parent, child): (the child's
#: column naming the parent's key, what the journal does). Recorded: deleted first, as
#: rows of the change, so an undo puts them back byte for byte; a deleted face's vectors and
#: a deleted photo's vectors cannot be made again without the file and the models.
#: Rebuilt: derived, made again from the rows. Forbidden: a change deleting the parent
#: is refused unless it deletes the children too -- a node with nodes under it. A cache
#: (CACHES), a face's crop, is none of these: its trigger takes it, and it is cut again.
CASCADES = {
    ("faces", "face_embeddings"): ("face_id", RECORDED),
    ("photos", "faces"): ("photo_id", RECORDED),
    # A clip's frames, found with its photo, before its vector: deleted first, so the vector's trigger finds none.
    ("photos", "embedding_frames"): ("photo_id", RECORDED),
    ("photos", "embeddings"): ("photo_id", RECORDED),
    # The trigger embedding_frames_go_with_their_vector. A cascade is followed by the parent's first key column, so a
    # vector deleted by a change would record every model's frames of its photo: no change deletes a vector but with its
    # photo (forget, a retiring and a replacement write unjournaled), whose frames are all found above.
    ("embeddings", "embedding_frames"): ("photo_id", RECORDED),
    ("photos", "suggestions"): ("photo_id", RECORDED),
    ("photos", "photo_people"): ("photo_id", REBUILT),
    ("photos", "photo_tags"): ("photo_id", REBUILT),
    ("photos", "photo_folder"): ("photo_id", REBUILT),
    # The word index (tagpup.store.search_index): FTS5 tables whose rowid is the photo's id, taken by the trigger
    # search_goes_with_its_photo and made again by _derive's refresh of the photo.
    ("photos", "search_words"): ("rowid", REBUILT),
    ("photos", "search_names"): ("rowid", REBUILT),
    ("tag_taxonomy", "photo_tags"): ("tag_id", REBUILT),
    ("tag_taxonomy", "tag_taxonomy"): ("parent_id", FORBIDDEN),
}

#: The steps of an apply and an undo, in order; `_reached` is told of each.
STEPS = ("forward written", "forward committed", "undo written", "undo committed")

#: How many keys one query asks for.
CHUNK = 500

#: How many rows a rehearsal lists that an undo did not restore.
SHOWN = 20

#: The key of a change's summary naming the one action of the owner's it is a write of: a page's bulk tag write sent in
#: chunks, each chunk a change of its own (tagpup.services.tagging.change_each, its `group`). History lists the changes
#: holding one token, by one maker, as one line and undoes them newest first (tagpup.services.journal.lines; what joins
#: a line is tagpup.services.journal._line_key's alone). No column: the summary is the change's own free-form account
#: (plan one-queue-for-tag-changes, cut 2).
GROUP = "group"

#: What a group token may be: letters, digits and `_.:-`, at most 64, so that it can hold no path, name or tag.
GROUP_TOKEN = re.compile(r"[A-Za-z0-9_.:-]{1,64}")


def group_problem(group):
    """Why `group` cannot be a change's group token (GROUP), or None: None (no group) or a GROUP_TOKEN."""
    if group is None or (isinstance(group, str) and GROUP_TOKEN.fullmatch(group)):
        return None
    return "A group is 1 to 64 letters, digits or _.:- (it names one action's writes, never a photo or a tag)."


@dataclass
class Edit:
    """One row a change writes. `expect` is what the plan read of it, by column; `values`
    are the columns an update writes, or an inserted row's. Made by insert(), update()
    and delete()."""
    action: str
    table: str
    key: Optional[tuple] = None
    expect: Dict[str, Any] = field(default_factory=dict)
    values: Dict[str, Any] = field(default_factory=dict)
    #: What the operation counts the edit as, if it counts by kind.
    kind: str = ""
    #: When the row is not what the plan read, leave this edit out of the change and list
    #: it (Applied.skipped) instead of refusing the whole change. For an operation whose
    #: rows do not depend on each other -- a refresh, where one row saved in the app while
    #: the files were read must not throw away the rest of the read.
    skippable: bool = False


def insert(table, values, kind=""):
    return Edit("insert", table, None, {}, dict(values), kind)


def update(table, key, expect, values, kind="", skippable=False):
    return Edit("update", table, tuple(key), dict(expect), dict(values), kind, skippable)


def delete(table, key, expect, kind="", skippable=False):
    return Edit("delete", table, tuple(key), dict(expect), {}, kind, skippable)


@dataclass
class RowChange:
    """A row as a change found and left it. `old` is None for an insert, `new` for a
    delete; an update holds only the columns it changed."""
    action: str
    table: str
    key: Optional[tuple]
    old: Optional[Dict[str, Any]]
    new: Optional[Dict[str, Any]]
    kind: str = ""
    #: An edit's own row, not a cascade the journal added.
    top: bool = True
    children: List["RowChange"] = field(default_factory=list)


class Refusal(Exception):
    """A change, or an undo, refused before anything was written. `reasons` names each
    row, newer change or schema that stands in the way."""

    def __init__(self, reasons):
        self.reasons = list(reasons)
        text = "; ".join(self.reasons[:10])
        if len(self.reasons) > 10:
            text += "; and %d more" % (len(self.reasons) - 10)
        super().__init__(text)


@dataclass
class Applied:
    """What an apply wrote. `change_id` is None when nothing needed writing."""
    change_id: Optional[int] = None
    #: The edits that changed a row.
    changed: int = 0
    #: Every row written, cascades included.
    rows: int = 0
    by_kind: Dict[str, int] = field(default_factory=dict)
    #: The derived data is rebuilt. False leaves the change `derived_pending`, finished
    #: the next time the library is opened.
    settled: bool = True
    #: (row, why) of each skippable edit left out: its row was not what the plan read.
    skipped: List[Tuple[str, str]] = field(default_factory=list)


@dataclass
class Undone:
    change_id: int
    rows: int
    settled: bool


@dataclass
class Rehearsal:
    """A change applied and undone inside a transaction rolled back."""
    #: Why applying it would be refused now; nothing else is then filled in.
    refused: Optional[str] = None
    rows: int = 0
    changed: int = 0
    #: The undo restored every row the change touched, byte for byte.
    exact: bool = False
    #: "<table> <key>: <columns>" of the rows it did not.
    differences: List[str] = field(default_factory=list)
    #: The touched photos' people came back as the rule makes them from the rows as
    #: they were.
    derived_exact: bool = False
    #: Photos whose people were not what the rule makes them before the change: a writer
    #: that did not rebuild. The change rebuilds them, and its undo does not unbuild them.
    derived_stale: int = 0
    #: [row, why] of each skippable edit applying would leave out.
    skipped: List[List[str]] = field(default_factory=list)

    def as_dict(self):
        return asdict(self)


def _reached(step):
    """A step of an apply or an undo is done (STEPS). Nothing happens here; the tests stop
    the process at each step by patching it."""


def _now():
    return dates.recorded()


def _named(table, key):
    return "%s %s" % (table, "/".join(str(k) for k in key))


def row_name(table, key):
    """How a refusal or a skip (Applied.skipped, Rehearsal.skipped) names the row of `table` keyed `key`: a caller asks
    whether one of its edits was skipped by this, never by reading the text."""
    return _named(table, tuple(key))


def _where(table):
    return " AND ".join('"%s" = ?' % column for column in KEYS[table])


def _read(conn, table, key, columns):
    row = conn.execute('SELECT %s FROM "%s" WHERE %s' % (", ".join('"%s"' % c for c in columns), table,
                                                         _where(table)), tuple(key)).fetchone()
    return None if row is None else dict(zip(columns, row))


def _canonical(roots, table, key, values):
    """`values` ({column: value}) of the row keyed `key` of `table` as the library holds
    them: the paths in them as their row form (tagpup.store.roots.row_value). The same
    dict for a library with no roots."""
    if roots.identity:
        return values
    return store_roots.row_values(roots, table, values, key[0] if table == "settings" and key else None)


def _canonical_value(roots, table, key, column, value):
    if roots.identity:
        return value
    return store_roots.row_value(roots, table, column, value, key[0] if table == "settings" and key else None)


# ---- Reading a change against the rows --------------------------------------------------

def _resolve(conn, edits):
    """(the rows `edits` would write, cascades first, as they stand; (row, why) of each
    skippable edit left out). Refusal when any other is not what the plan read, or when
    writing them would leave a row naming one that is not there or break a UNIQUE
    constraint (_blocked). Reads only."""
    columns = {}
    roots = store_roots.roots_for(conn)

    def cols(table):
        if table not in columns:
            columns[table] = schema.table_columns(conn, table)
        return columns[table]

    refusals, top, seen, skipped = [], [], set(), []
    deletes = collections.defaultdict(dict)
    for edit in edits:
        if edit.table not in KEYS:
            raise ValueError("%s is not a table a change writes%s" % (
                edit.table, ": it is derived, and rebuilt" if edit.table in DERIVED else ""))
        if edit.action not in ("insert", "update", "delete"):
            raise ValueError("an edit inserts, updates or deletes, not %r" % (edit.action,))
        unknown = (set(edit.expect) | set(edit.values)) - set(cols(edit.table))
        if unknown:
            raise ValueError("%s has no column %s" % (edit.table, ", ".join(sorted(unknown))))
        if edit.action == "insert":
            key = None
            if all(column in edit.values for column in KEYS[edit.table]):
                key = tuple(edit.values[column] for column in KEYS[edit.table])
                if (edit.table, key) in seen:
                    raise ValueError("%s is written twice in one change" % _named(edit.table, key))
                seen.add((edit.table, key))
                if _read(conn, edit.table, key, KEYS[edit.table]) is not None:
                    refusals.append("%s is already there" % _named(edit.table, key))
                    continue
            elif len(KEYS[edit.table]) > 1:
                raise ValueError("a row of %s is inserted with its key" % edit.table)
            top.append(RowChange("insert", edit.table, key, None,
                                 dict(_canonical(roots, edit.table, key, edit.values)), edit.kind))
            continue

        key = tuple(edit.key)
        if (edit.table, key) in seen:
            raise ValueError("%s is written twice in one change" % _named(edit.table, key))
        seen.add((edit.table, key))
        wanted = cols(edit.table) if edit.action == "delete" else list(dict.fromkeys(list(edit.expect)
                                                                                     + list(edit.values)))
        row = _read(conn, edit.table, key, wanted)
        if row is None:
            if edit.skippable:
                skipped.append((_named(edit.table, key), "gone since the plan read it"))
            else:
                refusals.append("%s is gone" % _named(edit.table, key))
            continue
        cached = cache_columns(edit.table, edit.expect)
        differs = [column for column, value in edit.expect.items() if column not in cached
                   and not schema.same_stored(_canonical_value(roots, edit.table, key, column, row[column]),
                                 _canonical_value(roots, edit.table, key, column, value))]
        if differs:
            if edit.skippable:
                skipped.append((_named(edit.table, key), "not what the plan read: %s changed" % ", ".join(differs)))
            else:
                refusals.append("%s is not what the plan read: %s changed"
                                % (_named(edit.table, key), ", ".join(differs)))
            continue
        if edit.action == "update":
            wanted_values = _canonical(roots, edit.table, key, edit.values)
            changed = {column: value for column, value in wanted_values.items()
                       if not schema.same_stored(_canonical_value(roots, edit.table, key, column, row[column]), value)}
            if changed:
                top.append(RowChange("update", edit.table, key, {c: row[c] for c in changed}, changed, edit.kind))
            continue
        if edit.table == "tag_taxonomy" and conn.execute(
                "SELECT 1 FROM faces WHERE tag_id = ? LIMIT 1", (key[0],)).fetchone():
            refusals.append("%s is the person of faces: unname them first (or merge it into the person they are)"
                            % _named(edit.table, key))
            continue
        change = RowChange("delete", edit.table, key, row, None, edit.kind)
        top.append(change)
        deletes[edit.table][key] = change

    # What the deletes take with them, a level at a time: photos, then their faces, then
    # the faces' vectors (a crop, a cache, the trigger takes). One query per table and chunk, not one per row.
    planned = {(table, key) for table, rows in deletes.items() for key in rows}
    level = deletes
    while level:
        found = collections.defaultdict(dict)
        for (parent, child), (column, how) in CASCADES.items():
            parents = level.get(parent)
            if not parents or how == REBUILT:
                continue
            by_value = {change.old[KEYS[parent][0]]: change for change in parents.values()}
            child_columns = cols(child) if how == RECORDED else list(dict.fromkeys(KEYS[child] + (column,)))
            values = list(by_value)
            for start in range(0, len(values), CHUNK):
                chunk = values[start:start + CHUNK]
                for row in conn.execute('SELECT %s FROM "%s" WHERE "%s" IN (%s)' % (
                        ", ".join('"%s"' % c for c in child_columns), child, column, ",".join("?" * len(chunk))),
                        chunk).fetchall():
                    row = dict(zip(child_columns, row))
                    child_key = tuple(row[c] for c in KEYS[child])
                    if (child, child_key) in planned:
                        continue
                    owner = by_value[row[column]]
                    if how == FORBIDDEN:
                        refusals.append("%s has %s under it, which the change does not delete"
                                        % (_named(parent, owner.key), _named(child, child_key)))
                        continue
                    cascade = RowChange("delete", child, child_key, row, None, top=False)
                    owner.children.append(cascade)
                    planned.add((child, child_key))
                    found[child][child_key] = cascade
        level = found
    if refusals:
        raise Refusal(refusals)

    ordered = []

    def emit(change):
        for child in change.children:
            emit(child)
        ordered.append(change)

    for change in top:
        emit(change)
    refusals = _blocked(conn, ordered)
    if refusals:
        raise Refusal(refusals)
    return ordered, skipped


# ---- What the schema asks of a row ---------------------------------------------------------

def _primary(conn, table):
    return tuple(row[1] for row in sorted(conn.execute('PRAGMA table_info("%s")' % table),
                                          key=lambda row: row[5]) if row[5])


def _foreign_keys(conn, table):
    """[(columns, parent table, parent columns)] of every foreign key of `table`, from the
    schema."""
    found = {}
    for row in conn.execute('PRAGMA foreign_key_list("%s")' % table):
        number, _seq, parent, column, parent_column = row[:5]
        found.setdefault(number, (parent, [], []))
        found[number][1].append(column)
        found[number][2].append(parent_column)
    keys = []
    for parent, columns, parent_columns in found.values():
        if any(c is None for c in parent_columns):
            parent_columns = _primary(conn, parent)   # REFERENCES t: its primary key
        keys.append((tuple(columns), parent, tuple(parent_columns)))
    return keys


def _uniques(conn, table):
    """[(columns, collations)] of every UNIQUE constraint and unique index of `table` but
    its key, which the journal checks itself. A partial index, or one on an expression, is
    left to the backstop: SQLite raises, and the write becomes a Refusal."""
    found = []
    for row in conn.execute('PRAGMA index_list("%s")' % table):
        name, unique, origin, partial = row[1], row[2], row[3], row[4]
        if not unique or origin == "pk" or partial:
            continue
        info = [r for r in conn.execute('PRAGMA index_xinfo("%s")' % name) if r[5]]
        if any(r[2] is None for r in info):
            continue
        found.append((tuple(r[2] for r in info), tuple(r[4] or "BINARY" for r in info)))
    return found


def _who(change):
    return _named(change.table, change.key) if change.key is not None else "a new row of %s" % change.table


def _existing(conn, table, columns, wanted):
    """{values: [key of each row of `table` holding them in `columns`]} for each tuple in
    `wanted`. One query per chunk when the columns are one, as a foreign key's are."""
    keys = KEYS.get(table) or _primary(conn, table)
    selected = ", ".join('"%s"' % c for c in keys + tuple(columns))
    found = collections.defaultdict(list)
    wanted = list(wanted)
    if len(columns) == 1:
        for start in range(0, len(wanted), CHUNK):
            chunk = [values[0] for values in wanted[start:start + CHUNK]]
            for row in conn.execute('SELECT %s FROM "%s" WHERE "%s" IN (%s)' % (
                    selected, table, columns[0], ",".join("?" * len(chunk))), chunk):
                found[tuple(row[len(keys):])].append(tuple(row[:len(keys)]))
        return found
    where = " AND ".join('"%s" = ?' % c for c in columns)
    for values in wanted:
        for row in conn.execute('SELECT %s FROM "%s" WHERE %s' % (selected, table, where), values):
            found[values].append(tuple(row[:len(keys)]))
    return found


def _blocked(conn, writes):
    """Why writing `writes`, in order, would leave a row naming a row that is not there,
    or break a UNIQUE constraint: [] when it would not. Every foreign key and UNIQUE of the
    tables written, read from the schema -- faces.photo_id, tag_taxonomy.parent_id,
    face_embeddings.face_id, tag_taxonomy.tag, photos.path... A parent the same writes insert
    counts as there, one they delete as gone; a value a row they delete or move held is
    free. Names rows and columns, never values. Reads only."""
    constraints = {}

    def of(table):
        if table not in constraints:
            constraints[table] = (_foreign_keys(conn, table), _uniques(conn, table))
        return constraints[table]

    def values_of(change, columns):
        """The row's `columns` once `change` is written; None when one is NULL, which
        neither a foreign key nor a UNIQUE constraint holds to anything."""
        if change.action == "insert" or all(c in change.new for c in columns):
            values = tuple(change.new.get(c) for c in columns)
        else:
            row = _read(conn, change.table, change.key, list(columns)) or {}
            values = tuple(change.new[c] if c in change.new else row.get(c) for c in columns)
        return None if any(v is None for v in values) else values

    written = [change for change in writes if change.action != "delete"]
    deleted = {(change.table, change.key) for change in writes if change.action == "delete"}
    reasons = []

    # Foreign keys: each value a written row names, looked up once per parent and chunk.
    needed = collections.defaultdict(lambda: collections.defaultdict(list))
    for change in written:
        for columns, parent, parent_columns in of(change.table)[0]:
            if change.action == "update" and not set(columns) & set(change.new):
                continue
            values = values_of(change, columns)
            if values is not None:
                needed[(parent, parent_columns)][values].append((change, columns))
    for (parent, parent_columns), by_values in needed.items():
        inserted = {tuple(c.new.get(p) for p in parent_columns) for c in written
                    if c.action == "insert" and c.table == parent}
        missing = [values for values in by_values if values not in inserted]
        there = _existing(conn, parent, parent_columns, missing) if missing else {}
        by_key = parent_columns == (KEYS.get(parent) or _primary(conn, parent))
        for values in missing:
            if any((parent, key) not in deleted for key in there.get(values, ())):
                continue
            for change, columns in by_values[values]:
                reasons.append("%s: %s names %s, which is not there" % (
                    _who(change), ", ".join(columns), _named(parent, values) if by_key else "a row of %s" % parent))

    # UNIQUE: a value another row holds, or another written row claims.
    claimed = {}
    for change in written:
        for columns, collations in of(change.table)[1]:
            if change.action == "update" and not set(columns) & set(change.new):
                continue
            values = values_of(change, columns)
            if values is None:
                continue
            slot = (change.table, columns, values)
            if slot in claimed:
                reasons.append("%s: %s is the same as %s's, which the change also writes"
                               % (_who(change), ", ".join(columns), _who(claimed[slot])))
                continue
            claimed[slot] = change
            moved = {c.key for c in written if c.action == "update" and c.table == change.table
                     and set(columns) & set(c.new)}
            where = " AND ".join('"%s" = ? COLLATE %s' % (c, collation) for c, collation in zip(columns, collations))
            for row in conn.execute('SELECT %s FROM "%s" WHERE %s' % (
                    ", ".join('"%s"' % c for c in KEYS[change.table]), change.table, where), values):
                key = tuple(row)
                if key == change.key or (change.table, key) in deleted or key in moved:
                    continue
                reasons.append("%s: %s is taken by %s" % (_who(change), ", ".join(columns),
                                                          _named(change.table, key)))
    return reasons


def _integrity(error):
    """A Refusal for an IntegrityError SQLite raised all the same: its message names the
    constraint, the table and the column, never a value."""
    return Refusal(["the database refused a row: %s" % error])


def _write(conn, changes):
    """Write `changes` in order. An insert without its key learns it, and every inserted
    row is read back whole, as stored."""
    for change in changes:
        table = change.table
        if change.action == "insert":
            columns = list(change.new)
            cursor = conn.execute('INSERT INTO "%s" (%s) VALUES (%s)' % (
                table, ", ".join('"%s"' % c for c in columns), ",".join("?" * len(columns))),
                [change.new[c] for c in columns])
            if change.key is None:
                change.key = (cursor.lastrowid,)
            change.new = _read(conn, table, change.key, schema.table_columns(conn, table))
        elif change.action == "update":
            columns = list(change.new)
            conn.execute('UPDATE "%s" SET %s WHERE %s' % (table, ", ".join('"%s" = ?' % c for c in columns),
                                                          _where(table)),
                         [change.new[c] for c in columns] + list(change.key))
        else:
            conn.execute('DELETE FROM "%s" WHERE %s' % (table, _where(table)), tuple(change.key))


def _record(conn, change_id, changes):
    rows = []
    for change in changes:
        key = schema.row_key(change.key)
        if change.action == "update":
            rows += [(change_id, "update", change.table, key, c, change.old[c], change.new[c]) for c in change.new]
        elif change.action == "delete":
            rows += [(change_id, "delete", change.table, key, c, v, None) for c, v in change.old.items()]
        else:
            rows += [(change_id, "insert", change.table, key, c, None, v) for c, v in change.new.items()]
    conn.executemany("INSERT INTO change_rows (change_id, action, table_name, row_key, column_name, old, new)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?)", rows)


def _load(conn, change_id, canonical=True):
    """The rows change `change_id` wrote, in the order it wrote them: with their paths in the
    form the library holds them in now (a change made before the library was adopted by a root
    recorded them native), unless not `canonical`, which is for showing what was recorded. A
    cache's rows a change recorded before it was one (CACHES, NOT_CACHED) are not among them."""
    changes, index = [], {}
    for action, table, key_text, column, old, new in conn.execute(
            "SELECT action, table_name, row_key, column_name, old, new FROM change_rows"
            " WHERE change_id = ?" + NOT_CACHED + " ORDER BY id", (change_id,)):
        slot = (action, table, key_text)
        change = index.get(slot)
        if change is None:
            change = RowChange(action, table, tuple(json.loads(key_text)),
                               None if action == "insert" else {}, None if action == "delete" else {})
            index[slot] = change
            changes.append(change)
        if change.old is not None:
            change.old[column] = old
        if change.new is not None:
            change.new[column] = new
    roots = store_roots.roots_for(conn) if canonical else None
    if roots is not None and not roots.identity:
        for change in changes:
            if change.old is not None:
                change.old = _canonical(roots, change.table, change.key, change.old)
            if change.new is not None:
                change.new = _canonical(roots, change.table, change.key, change.new)
    return changes


def _inverse(change):
    action = {"insert": "delete", "delete": "insert", "update": "update"}[change.action]
    return RowChange(action, change.table, change.key,
                     None if change.new is None else dict(change.new),
                     None if change.old is None else dict(change.old), change.kind, change.top)


def _again(change):
    """A copy of `change` to write once more: _write fills an insert's row in."""
    return RowChange(change.action, change.table, change.key,
                     None if change.old is None else dict(change.old),
                     None if change.new is None else dict(change.new), change.kind, change.top)


def _not_as_left(conn, change_id, changes):
    """Why the rows are not what change `change_id` left them: [] when they are."""
    reasons = []
    roots = store_roots.roots_for(conn)
    # The rows the change itself inserted: the undo deletes them too, so a child row among them (a face's vector given
    # with it) is not one made since.
    inserted = {(change.table, tuple(change.key)) for change in changes if change.action == "insert"}
    for change in changes:
        if change.action == "delete":
            if _read(conn, change.table, change.key, KEYS[change.table]) is not None:
                reasons.append("%s is there again" % _named(change.table, change.key))
            continue
        row = _read(conn, change.table, change.key, list(change.new))
        if row is None:
            reasons.append("%s is gone" % _named(change.table, change.key))
            continue
        derived = DERIVED_COLUMNS.get(change.table, ()) + cache_columns(change.table, change.new)
        differs = [c for c in change.new if c not in derived
                   and not schema.same_stored(_canonical_value(roots, change.table, change.key, c, row[c]), change.new[c])]
        if differs:
            reasons.append("%s is not what change %d left: %s changed"
                           % (_named(change.table, change.key), change_id, ", ".join(differs)))
            continue
        if change.action == "insert":
            # Undoing an insert deletes the row: not while anything since depends on it.
            for (parent, child), (column, how) in CASCADES.items():
                if parent != change.table or how == REBUILT:
                    continue
                keys = KEYS[child]
                if any((child, tuple(row)) not in inserted for row in conn.execute(
                        'SELECT %s FROM "%s" WHERE "%s" = ?' % (", ".join('"%s"' % c for c in keys), child, column),
                        (change.new[KEYS[parent][0]],))):
                    reasons.append("%s has rows in %s made since" % (_named(change.table, change.key), child))
            if change.table == "tag_taxonomy" and conn.execute(
                    "SELECT 1 FROM faces WHERE tag_id = ? LIMIT 1", (change.key[0],)).fetchone():
                # A face named by it, by hand or by a guess, is that person's: the node is not taken from under it (the trigger
                # person_tag_not_deleted_while_named would refuse the delete; this says so first, as _resolve does).
                reasons.append("%s is the person of faces: unname them first (or merge it into the person they are)"
                               % _named(change.table, change.key))
    return reasons


def _newer_overlapping(conn, change_id):
    """(id, operation, table) of each change after `change_id`, applied and not undone, that
    touched a row it touched, and the table of such a row."""
    return conn.execute(
        "SELECT DISTINCT c.id, c.operation, theirs.table_name FROM"
        " (SELECT DISTINCT table_name, row_key FROM change_rows WHERE change_id = ?) mine"
        " JOIN change_rows theirs ON theirs.table_name = mine.table_name AND theirs.row_key = mine.row_key"
        " JOIN changes c ON c.id = theirs.change_id"
        " WHERE theirs.change_id > ? AND c.undone IS NULL AND c.status IN ('applied', 'derived_pending')"
        " ORDER BY c.id", (change_id, change_id)).fetchall()


#: Why a change of rows is not undone once a later change wrote the file of one of its photos (_files_since): the file's
#: change put in the row what the file holds (store_photos.FOLLOWED), and undoing it stamps the row again.
FILE_WRITTEN_SINCE = ("change %(other)d (%(operation)s) wrote the files of %(photos)d of its photos after it: their rows say"
                      " what the files hold now, not what change %(change)d left, and undoing change %(other)d does not"
                      " put them back")
#: A change of photo files met by an internal one (file_journal.INTERNAL: the index's bake) writing one of its files:
#: one writer of a file at a time; the bake finishes in a moment, or one a stop left is settled at the next start.
FILE_BEING_WRITTEN = ("change %(change)d: one of its photo files is being written now; try again in a moment (one a"
                      " stopped app left part-written is settled when it starts again)")
#: ... or renamed it: the row has the file's new name (store_photos.MOVED), until the rename is undone.
FILE_RENAMED_SINCE = ("change %(other)d (%(operation)s), applied after it, renamed the files of %(photos)d of its photos:"
                      " undo it first")


def _listed(columns):
    return ", ".join("'%s'" % column for column in columns)


def _files_since(conn, change_id):
    """(id, operation, renamed, photos) of each change after `change_id` that wrote, or renamed, the file of a photo whose
    row `change_id` recorded in a column that write puts in the row (store_photos.FOLLOWED, MOVED): a change of photo
    files records its row in change_files' transaction, not in change_rows, so _newer_overlapping does not see it. A write
    of fields counts done or undone (its undo stamps the row again), a rename until it is undone; a file still `writing`
    may be written. Driven by the later change_files rows (idx_change_files_change), each looked up in change_rows by its
    photo's key (idx_change_rows_row; the key spelt as schema.row_key spells it). An internal change
    (file_journal.INTERNAL: the index's bake) is none: the next index writes the file from the rows again."""
    internal, params = file_journal.not_internal("c.operation")
    return conn.execute(
        "SELECT f.change_id, c.operation, f.new_path IS NOT NULL, COUNT(DISTINCT f.photo_id) FROM change_files f"
        " JOIN changes c ON c.id = f.change_id"
        " WHERE f.change_id > ? AND f.photo_id IS NOT NULL AND %s"
        " AND f.state IN ('writing', 'done', 'undone') AND (f.new_path IS NULL OR f.state != 'undone')"
        " AND EXISTS (SELECT 1 FROM change_rows r WHERE r.table_name = 'photos'"
        " AND r.row_key = '[' || f.photo_id || ']' AND r.change_id = ?"
        " AND CASE WHEN f.new_path IS NULL THEN r.column_name IN (%s) ELSE r.column_name IN (%s) END)"
        " GROUP BY f.change_id, c.operation, f.new_path IS NOT NULL ORDER BY f.change_id"
        % (internal, _listed(store_photos.FOLLOWED), _listed(store_photos.MOVED)),
        (change_id, *params, change_id)).fetchall()


# ---- Derived data ------------------------------------------------------------------------

def _touched(conn, changes):
    """(the photos whose people come from rows the change touched, the photos whose date
    it may have moved, the tree nodes it touched as (tag, name) before and after, the photos
    whose keyword, folder or metadata rows (tagpup.store.derived) it may have moved, the ids of
    the nodes)."""
    photo_ids, dated, nodes, listed, node_ids = set(), set(), [], set(), set()
    for change in changes:
        values = [d for d in (change.old, change.new) if d]
        columns = set().union(*values) if values else set()
        # An insert not yet written has no key and nothing derived from it: its photo
        # does not exist yet. Once the forward writes it, it has both.
        if change.table == "photos":
            if change.key is None:
                continue
            photo_ids.add(change.key[0])
            if change.action != "update" or columns & {"path", "raw_metadata"}:
                dated.add(change.key[0])
            if change.action != "update" or columns & {"tags", "path", "raw_metadata", "captions"}:
                listed.add(change.key[0])
        elif change.table == "faces":
            found = {d["photo_id"] for d in values if "photo_id" in d}
            if not found and change.key is not None:
                row = _read(conn, "faces", change.key, ["photo_id"])
                found = {row["photo_id"]} if row else set()
            photo_ids |= found
        elif change.table == "tag_taxonomy":
            if change.key is not None:
                node_ids.add(change.key[0])
            nodes += [(d.get("tag"), d.get("name")) for d in values]
            if not {"tag", "name"} <= columns and change.key is not None:
                row = _read(conn, "tag_taxonomy", change.key, ["tag", "name"])
                if row:
                    nodes.append((row["tag"], row["name"]))
    return photo_ids, dated, nodes, listed, node_ids


def _face_photos(conn, changes):
    """The photos whose face rows `changes` wrote: inserted, updated, deleted -- or put back or taken away by an
    undo, which is the same changes the other way."""
    found = set()
    for change in changes:
        if change.table != "faces":
            continue
        values = [d for d in (change.old, change.new) if d]
        here = {d["photo_id"] for d in values if "photo_id" in d}
        if not here and change.key is not None:
            row = _read(conn, "faces", change.key, ["photo_id"])
            if row:
                here.add(row["photo_id"])
        found |= here
    return found


def _derive(conn, changes):
    """Rebuild what `changes` touched of the derived data: the people of each photo whose
    keywords or faces changed or whose keywords a changed node names, the dates of each photo
    whose metadata or path changed, and the keyword, folder and metadata rows of each photo whose
    keywords, path or metadata changed, was made or was deleted and of each whose keywords a changed
    node names (tagpup.store.derived); and the person each face of the photos it touched names, by
    id -- every face's and every listed person's when it touched the tree (tagpup.store.person_ids).
    The generations move by their triggers. Returns how many photos' people changed."""
    photo_ids, dated, nodes, listed, _node_ids = _touched(conn, changes)
    changed = 0
    # A photo left with no face row is no longer one whose faces were detected: Suggest detects it again
    # (docs/findings.md, #779; the one owner is tagpup.store.faces_detected, as for tagpup.store.faces).
    faces_detected.forget_faceless(conn, sorted(_face_photos(conn, changes)))
    if nodes:
        changed += people.follow_nodes(conn, nodes)
    if photo_ids:
        person_ids.follow_faces(conn, sorted(photo_ids))
        changed += people.rebuild(conn, sorted(photo_ids))
    if nodes:
        person_ids.sync(conn)
    if dated:
        store_photos.date_photos(conn, sorted(dated))
    if listed:
        derived.refresh_photos(conn, sorted(listed))
    if nodes:
        derived.follow_nodes(conn, [tag for tag, _name in nodes])
    return changed


def _settle_change(conn, change_id, changes):
    """Rebuild the derived data of a change left derived_pending, and mark it applied or
    undone. False, logged, when the rebuild fails: it stays derived_pending."""
    try:
        db.begin(conn, immediate=True)
        try:
            _derive(conn, changes)
            conn.execute("UPDATE changes SET status = CASE WHEN undone IS NULL THEN 'applied' ELSE 'undone' END"
                         " WHERE id = ? AND status = 'derived_pending'", (change_id,))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
    except Exception:
        logger.exception("Change %d: rebuilding what it touched failed; it is finished the next time the"
                         " library is opened", change_id)
        return False
    return True


# ---- Apply, undo, rehearse -----------------------------------------------------------

def _forward(conn, operation, changes, summary):
    """Write the resolved `changes` and record them as a change, derived_pending. Returns
    its id. The caller holds the transaction."""
    _write(conn, changes)
    now = _now()
    change_id = conn.execute(
        "INSERT INTO changes (operation, status, schema_version, created, applied, summary)"
        " VALUES (?, 'derived_pending', ?, ?, ?, ?)",
        (operation, schema.version(conn), now, now, json.dumps(summary or {}, sort_keys=True))).lastrowid
    file_journal.made_by(conn, "changes", change_id)
    _record(conn, change_id, changes)
    return change_id


def record(conn, operation, changes, summary=None, schema_version=None):
    """Record rows the caller has already written as an applied change, without writing
    them: a migration's (tagpup.store.schema), which its own SQL wrote and the runner's
    watch saw. `changes` are RowChanges of tables in KEYS, in the order they were written
    -- an insert's `new` and a delete's `old` the whole row, an update's the columns it
    changed -- and may be none: the change then only says the operation ran.
    `schema_version` is the version its rows belong to (the library's, without); an undo
    at another is refused. `summary` is kept with it, counts and never names (how many rows
    of each table a change holds is History's, from change_rows: `history`). The caller
    holds the transaction and commits. Returns the change's id."""
    _recordable(change.table for change in changes)
    now = _now()
    change_id = conn.execute(
        "INSERT INTO changes (operation, status, schema_version, created, applied, summary)"
        " VALUES (?, 'applied', ?, ?, ?, ?)",
        (operation, schema.version(conn) if schema_version is None else schema_version, now, now,
         json.dumps(summary or {}, sort_keys=True))).lastrowid
    file_journal.made_by(conn, "changes", change_id)
    _record(conn, change_id, changes)
    return change_id


def record_rows(conn, change_id, changes):
    """Add `changes` (RowChanges of tables in KEYS) to the rows of change `change_id`, in the caller's transaction: a change of photo
    files that also writes rows (tagpup.store.face_batches) records them as the plan reads them. The rows are written by the caller,
    when the file's step is done, not here."""
    _recordable(change.table for change in changes)
    _record(conn, change_id, changes)


def _recordable(tables):
    """Refuse a table a change does not record (KEYS)."""
    unknown = sorted(set(tables) - set(KEYS))
    if unknown:
        raise ValueError("%s is not a table a change records" % unknown[0])


def add_counts(conn, change_id, counts):
    """Add `counts` to the summary of change `change_id`, in the caller's transaction: the one way a change added to a
    piece at a time keeps its counts at what was committed (a retiring of vectors, after its write)."""
    if not counts:
        return
    (text,) = conn.execute("SELECT summary FROM changes WHERE id = ?", (change_id,)).fetchone()
    summary = json.loads(text or "{}")
    for name, count in counts.items():
        summary[name] = summary.get(name, 0) + count
    conn.execute("UPDATE changes SET summary = ? WHERE id = ?", (json.dumps(summary, sort_keys=True), change_id))


def kept(conn, change_id):
    """Is change `change_id` applied and neither undone nor being undone: may a writer still add rows to it?"""
    row = conn.execute("SELECT status, undone FROM changes WHERE id = ?", (change_id,)).fetchone()
    return row is not None and row[0] == "applied" and row[1] is None


def recorded_values(conn, change_ids, table, action, column):
    """{change id: {value}} of `column` in the rows of `table` each of `change_ids` recorded as `action` ("insert": the
    value it wrote; "delete": the value the row held): the photos a change's faces were in, say. By the index of the
    rows of a change (named: the planner otherwise takes the one of a table's rows, every change's); a value only of the
    column asked, no other column's (no crop or vector) read."""
    if action not in ("insert", "delete"):
        raise ValueError("an insert's or a delete's values, not an %s's" % action)
    found = {}
    ids = list(change_ids)
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start:start + CHUNK]
        for change_id, value in conn.execute(
                "SELECT DISTINCT change_id, %s FROM change_rows INDEXED BY idx_change_rows_change WHERE change_id IN (%s)"
                " AND table_name = ? AND action = ?"
                " AND column_name = ?" % ("new" if action == "insert" else "old", ",".join("?" * len(chunk))),
                chunk + [table, action, column]):
            found.setdefault(change_id, set()).add(value)
    return found


def kept_named(conn, operation):
    """[(id, summary)] of the changes called `operation` that are applied and not undone, oldest first, each summary read
    from its JSON: the caller picks among them by what the summary says (the face pass: its folder)."""
    return [(change_id, json.loads(summary or "{}")) for change_id, summary in conn.execute(
        "SELECT id, summary FROM changes WHERE operation = ? AND status = 'applied' AND undone IS NULL ORDER BY id",
        (operation,))]


#: What the journal calls the face rows a tree edit changed (taxonomy.delete_branch with force; people.merge_person).
PERSON_DELETED = "person deleted (force): faces unnamed"
PERSON_MERGED = "person merged: faces renamed"

#: What History says of those two changes: honest about what an undo gives back (the tree rows are not journaled): nothing, since
#: the person's node is gone and a face is named by a node only (an undo is refused: _unfiled).
PERSON_NOTES = {
    PERSON_DELETED: "the deleted person is not kept, so the faces cannot be given back to them: name them again",
    PERSON_MERGED: "the merged person is not kept, so the faces cannot be given back to them: name them again",
}

#: Rows a face costs the journal when a person is deleted with force or merged: name, name_source and tag_id.
ROWS_A_FACE = 3


def read_faces(conn, face_ids):
    """{face id: (name, name_source, tag_id)} of `face_ids` as they stand, to be handed to record_faces after the write. Chunked."""
    found = {}
    ids = sorted(face_ids)
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        found.update((face_id, (name, source, person)) for face_id, name, source, person in conn.execute(
            "SELECT id, name, name_source, tag_id FROM faces WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk))
    return found


def record_faces(conn, operation, before):
    """Record, in the caller's transaction, the face rows a tree edit has just changed -- `before` is read_faces' answer from
    before the write -- as ONE applied change `operation` (counts only in its summary), so History can put the faces' names and
    who decided them back as they were. The person's id is recorded with them (cache_columns): an undo puts the id back, and when the
    node is gone (a force delete, a merge) the undo is refused (_unfiled): a face is never left with a name and no node. The tree rows
    themselves are not journaled (as before). Nothing when no face changed. Returns the change's id or None. The caller commits."""
    if not before:
        return None
    now = read_faces(conn, before)
    changes = []
    columns = ("name", "name_source", "tag_id")
    for face_id, was in sorted(before.items()):
        left = now.get(face_id)
        if left is None or left == was:
            continue
        changes.append(RowChange("update", "faces", (face_id,), dict(zip(columns, was)), dict(zip(columns, left)),
                                 "face identity"))
    return record(conn, operation, changes, {"faces": len(changes), "note": PERSON_NOTES.get(operation, "")}) if changes else None


def apply(db_path, operation, edits, summary=None, refused=None):
    """Apply `edits` to the library at `db_path` as one change named `operation`, with
    `summary` (counts, never names) kept with it. Refusal, with nothing written, when a
    row is not what the plan read, or when `refused(conn)`, asked on the write's own connection under its lock before
    anything is written, gives a sentence (a rule of the rows as they stand at the write: settings.change's ignored
    folders). Returns what it wrote (Applied)."""
    schema.ensure(db_path)
    with db.lock_for(db_path):
        conn = db.connect(db_path)
        try:
            db.begin(conn, immediate=True)
            try:
                why = refused(conn) if refused is not None else None
                if why:
                    raise Refusal([why])
                try:
                    changes, skipped = _resolve(conn, edits)
                    change_id = _forward(conn, operation, changes, summary) if changes else None
                except sqlite3.IntegrityError as e:
                    raise _integrity(e) from e
                _reached("forward written")
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            applied = _applied(change_id, changes, skipped)
            if change_id is None:
                return applied
            _reached("forward committed")
            applied.settled = _settle_change(conn, change_id, changes)
            logger.info("%s: change %d, %s, wrote %d row(s)", db_path, change_id, operation, len(changes))
            return applied
        finally:
            conn.close()


def apply_on(conn, operation, edits, summary=None):
    """apply(), on the caller's connection and in its transaction, which the caller commits: for a change that stands or
    falls with another write of that transaction, so that a crash leaves both or neither -- Today's hidden people carried
    through a merge of two people (tagpup.services.settings.change_on). What it touches of the derived data is rebuilt
    before the caller commits, so it is recorded applied, never left derived_pending. Refusal as apply's, nothing of it
    written (the caller rolls back). Returns what it wrote (Applied)."""
    try:
        changes, skipped = _resolve(conn, edits)
        change_id = _forward(conn, operation, changes, summary) if changes else None
    except sqlite3.IntegrityError as e:
        raise _integrity(e) from e
    if change_id is not None:
        _derive(conn, changes)
        conn.execute("UPDATE changes SET status = 'applied' WHERE id = ?", (change_id,))
    return _applied(change_id, changes, skipped)


def _applied(change_id, changes, skipped):
    return Applied(change_id, sum(1 for c in changes if c.top), len(changes),
                   dict(collections.Counter(c.kind for c in changes if c.top and c.kind)), skipped=list(skipped))


def _writes_files(conn, change_id):
    return conn.execute("SELECT 1 FROM change_files WHERE change_id = ? LIMIT 1", (change_id,)).fetchone() is not None


def schema_gap_blocker(version, current):
    """Why a change made at schema `version` may not mean what it did in a library at `current`:
    a sentence naming the first migration in between that could have changed it, or None when none
    could. A migration cannot have if it is ADDITIVE and touches no table a change can name or the
    journal keys (KEYS): `touches` is the tables whose rows it may move (schema.Migration), which the
    runner's checks look at too, so adding a table, an index, a trigger or a column with a default
    moves no row a journaled change recorded.
    Every other migration blocks, and so does one that is not in the list: what cannot be classified is
    never exempt. A change made at a schema NEWER than the library's blocks too (an older version of the
    app opened it), and so does one made BELOW the baseline (schema.BASELINE): its steps are gone.
    An older version opening a library a newer one only added to (schema.opens) has none of the steps it lacks in its
    list, so a change made before them is refused ("not known"), and one made at the library's own version is not."""
    if version > current:
        return "migration %d is not applied here" % version
    if version < schema.BASELINE:
        # The steps below the baseline are deleted (owner, 2026-10-15): what they did to this change's rows is not known.
        return "it was made before the baseline, schema %d, whose steps TagPup no longer has" % schema.BASELINE
    known = {migration.version: migration for migration in schema.MIGRATIONS}
    # Not DERIVED: every undo rebuilds the derived tables from the rows it wrote (_derive), so a
    # migration that makes or fills one changes nothing an older change's rows mean.
    journaled = set(KEYS)
    for number in range(version + 1, current + 1):
        migration = known.get(number)
        if migration is None:
            return "migration %d is not known" % number
        if migration.kind != schema.ADDITIVE:
            return "migration %d, %s, is %s" % (number, migration.name, migration.kind)
        touched = sorted(set(migration.touches) & journaled)
        if touched:
            return "migration %d, %s, touches %s" % (number, migration.name, ", ".join(touched))
    return None


def not_applied(change_id, status):
    """Why change `change_id`, whose status is `status`, is not applied: not finished, or undone already (whatever it
    is but applied); None when it is applied. The refusal of its undo that asking again never passes
    (tagpup.core.result.NOT_APPLIED: a page drops its Undo); refusal's first part."""
    if status in ("derived_pending", "planned"):
        return "change %d is not finished; it is, the next time its file can be read" % change_id
    if status != "applied":
        return "change %d is %s" % (change_id, status)
    return None


def refusal(conn, change_id):
    """Why change `change_id` cannot be undone now, as the journal alone can say --
    without reading a row's values or a photo file -- or [] when it may be tried: the
    journal's part of the one account, tagpup.services.journal.why_not, which adds what
    each kind of change says of its own way back (UNDO_CHECKS: a migration's record, a
    stamp, a switch of face model...) and is asked before every undo in tagpup/. An undo
    of rows (_undo_in) is refused by this part again in its transaction.

    No such change; not finished; not applied. A change of files: a newer change
    not undone wrote one of its files (file_journal.newer_overlapping). A change of rows:
    made at another schema version, or a newer change not undone wrote one of its rows, or a
    later change of photo files wrote or renamed the file of one of its photos (_files_since).
    The caller's connection."""
    row = conn.execute("SELECT operation, status, schema_version FROM changes WHERE id = ?",
                       (change_id,)).fetchone()
    if row is None:
        return ["there is no change %d" % change_id]
    _operation, status, version = row
    files = _writes_files(conn, change_id)
    gone = not_applied(change_id, status)
    if gone:
        return [gone]
    if files:
        return [FILE_BEING_WRITTEN % {"change": change_id} if name in file_journal.INTERNAL else
                "change %d (%s), applied after it, wrote the same photo files: undo it first" % (other, name)
                for other, name in file_journal.newer_overlapping(conn, change_id)]
    current = schema.version(conn)
    if version != current:
        blocking = schema_gap_blocker(version, current)
        if blocking is not None:
            return ["change %d was made at schema %d and the library is at %d: its rows may not mean"
                    " what they did (%s)" % (change_id, version, current, blocking)]
    return (_later_rows(conn, change_id)
            + [(FILE_RENAMED_SINCE if renamed else FILE_WRITTEN_SINCE)
               % {"other": other, "operation": name, "photos": photos, "change": change_id}
               for other, name, renamed, photos in _files_since(conn, change_id)])


#: Why a change of rows is not undone once a later change, not undone, changed one of its rows.
CHANGED_SINCE = "change %(other)d (%(operation)s), applied after it, changed the same rows: undo it first"


def _later_rows(conn, change_id):
    """The sentences of the changes after change `change_id`, applied and not undone, that refuse its undo for its rows,
    in their order: each that changed one of the same rows (_newer_overlapping, CHANGED_SINCE), and each of a kind that
    says itself how it stands (LATER_OWN), sharing rows with it or not."""
    shared = {}
    for other, name, table in _newer_overlapping(conn, change_id):
        shared.setdefault((other, name), set()).add(table)
    for other, name in _later_own_changes(conn, change_id):
        shared.setdefault((other, name), set())
    found = []
    for (other, name), tables in sorted(shared.items()):
        why = _later_own(name)
        sentence = (CHANGED_SINCE % {"other": other, "operation": name} if why is None
                    else why(conn, change_id, other, name, frozenset(tables)))
        if sentence:
            found.append(sentence)
    return found


def _later_own_changes(conn, change_id):
    """(id, operation) of each change after `change_id`, applied and not undone, of a kind in LATER_OWN: its operation
    read by the range of its start, never a function of the column."""
    if not LATER_OWN:
        return []
    starts = sorted(LATER_OWN)
    return conn.execute(
        "SELECT id, operation FROM changes WHERE id > ? AND undone IS NULL AND status IN ('applied', 'derived_pending')"
        " AND (%s) ORDER BY id" % " OR ".join("(operation >= ? AND operation < ?)" for _start in starts),
        [change_id] + [bound for start in starts for bound in (start, start[:-1] + chr(ord(start[-1]) + 1))]).fetchall()


def actor_of(conn, change_id):
    """Who made change `change_id`: the login of the person signed in at the remote door (migration 41;
    tagpup.core.actor), or None for this PC, before accounts, or a change the journal has not. The caller's connection."""
    row = conn.execute("SELECT actor FROM changes WHERE id = ?", (change_id,)).fetchone()
    return None if row is None else row[0]


def made_by_each(conn, since):
    """{login: how many changes they made} since the time `since` (text, as changes.created is): the changes made and
    kept or undone since, not one planned or failed, nor an internal one. A scan of `changes`, which holds no BLOB."""
    internal, params = file_journal.not_internal("operation")
    return dict(conn.execute(
        "SELECT actor, COUNT(*) FROM changes WHERE actor IS NOT NULL AND created >= ? "
        "AND status NOT IN ('planned', 'failed') AND " + internal + " GROUP BY actor", (since,) + tuple(params)))


def described(conn, change_id):
    """(operation, summary) of change `change_id` -- its name and its summary read from its JSON -- or None for a change
    the journal has not. The caller's connection."""
    row = conn.execute("SELECT operation, summary FROM changes WHERE id = ?", (change_id,)).fetchone()
    return None if row is None else (row[0], json.loads(row[1]) if row[1] else {})


def _unfiled(conn, writes):
    """Why writing `writes` would leave a face, or a listed person, naming a person whose node is not in the tag tree (a person
    deleted or merged away since): [] when it would not. A person is the id of a node and no other way (owner, 2026-10-11), so
    such a row is not given back. A node the same writes insert counts as there. Names no one. Reads only."""
    wanted = {(change.new or {}).get("tag_id") for change in writes
              if change.table in person_ids.TABLES and change.action != "delete"}
    wanted.discard(None)
    if not wanted:
        return []
    known = person_ids.read(conn).node_names
    inserted = {change.key[0] for change in writes if change.table == "tag_taxonomy" and change.action == "insert" and change.key}
    gone = [person for person in wanted if person not in known and person not in inserted]
    return ["%d person(s) the rows to put back are named after are no longer in the tag tree: the faces are not given back to them; "
            "name them again" % len(gone)] if gone else []


#: The kinds of change whose way back is their own, not the inverse of the rows they recorded: {the start of their
#: operation's name: way(conn, change_id, recorded, again)}, which writes the way back (again: the change once more, for
#: the rehearsal's round trip) in the caller's transaction, `recorded` the change's rows as recorded (RowChanges), and
#: raises Refusal. Their rows still stand for the journal's account (refusal: a later change of one of them refuses).
#: A kind in it may record a column by its name alone, old and new NULL (roots_convert._as_recorded: the metadata text
#: of every photo it converts); no reader but its own way back may take such a NULL for a value (#3681).
#: Filled by tagpup.store.roots_convert, which this module imports at its end so that every process that can undo a
#: change has them.
OWN_UNDO = {}

#: How a later change of a kind whose way back is its own stands against the undo of an earlier change, in place of the
#: rule of the rows they share (CHANGED_SINCE): {the start of its operation: why(conn, change_id, later_id, operation,
#: shared)}, a sentence refusing the undo of change `change_id`, or None; `shared` the tables of the rows both recorded
#: (empty: none). A set of a root changed only the spelling of the photo rows it shares, the earlier change's values read
#: in the library's form now (_load), not of the settings rows (its line in library.roots); a removal of one refuses an
#: earlier change that recorded a row of its root, shared or not. Filled by tagpup.store.roots_convert with OWN_UNDO.
LATER_OWN = {}


def _later_own(name):
    """LATER_OWN's way of the change whose operation is `name`, or None for a kind that has none."""
    return next((why for start, why in LATER_OWN.items() if name.startswith(start)), None)


def _own(conn, change_id):
    """The way back of change `change_id` when its kind has its own (OWN_UNDO), else None."""
    found = described(conn, change_id)
    if found is None:
        return None
    return next((way for start, way in OWN_UNDO.items() if found[0].startswith(start)), None)


def write_rows(conn, changes):
    """Write `changes` (RowChanges of tables in KEYS, each read in this transaction) as an apply writes them, in the
    caller's transaction, for a change that records them itself (`record`) and rebuilds the derived data itself before
    its commit: the setting of a root (tagpup.store.roots_convert), which rebuilds it whole."""
    _recordable(change.table for change in changes)
    _write(conn, changes)


def later_values(conn, change_id, table, column):
    """[(id, operation, old, new)] of each value of `table`.`column` that a change after `change_id`, applied and not
    undone, recorded: what a kind whose way back is its own (OWN_UNDO) asks of the changes after it. The changes after
    it first, then each one's rows by their index (CROSS JOIN keeps that order): led by the table's rows instead, the
    plan walked every row of `photos` the journal holds (photo_index, 2026-12-03: 0.69 s against under a millisecond)."""
    return conn.execute(
        "SELECT c.id, c.operation, r.old, r.new FROM changes c CROSS JOIN change_rows r ON r.change_id = c.id"
        " WHERE c.id > ? AND c.undone IS NULL AND c.status IN ('applied', 'derived_pending')"
        " AND r.table_name = ? AND r.column_name = ? ORDER BY c.id", (change_id, table, column)).fetchall()


def _undo_in(conn, change_id):
    """_undo_rows, a root this machine does not place or a map that cannot be read being a
    refusal that says so, not an error."""
    try:
        return _undo_rows(conn, change_id)
    except paths.RootsError as problem:
        raise Refusal([str(problem)]) from None


def _undo_rows(conn, change_id):
    """Check change `change_id` may be undone (refusal), and write its inverse. Returns
    its rows. The caller holds the transaction."""
    if _writes_files(conn, change_id):
        # Its rows follow its files: an undo rewrites the files, and they bring the rows.
        raise Refusal(["change %d wrote photo files: it is undone file by file"
                       " (tagpup.services.file_changes)" % change_id])
    reasons = refusal(conn, change_id)
    if reasons:
        raise Refusal(reasons)
    own = _own(conn, change_id)
    if own is not None:
        changes = _load(conn, change_id, canonical=False)
        own(conn, change_id, changes, False)
    else:
        changes = _load(conn, change_id)
        reasons = _not_as_left(conn, change_id, changes)
        inverse = [_inverse(change) for change in reversed(changes)]
        if not reasons:
            reasons = _blocked(conn, inverse) + _unfiled(conn, inverse)
        if reasons:
            raise Refusal(reasons)
        try:
            _write(conn, inverse)
        except sqlite3.IntegrityError as e:
            raise _integrity(e) from e
    conn.execute("UPDATE changes SET status = 'derived_pending', undone = ? WHERE id = ?", (_now(), change_id))
    file_journal.undone_by(conn, change_id)
    return changes


def undo(db_path, change_id):
    """Undo change `change_id` of the library at `db_path`. Refusal, with nothing
    written, when it may not be (_undo_in). Returns what it wrote (Undone)."""
    schema.ensure(db_path)
    with db.lock_for(db_path):
        conn = db.connect(db_path)
        try:
            db.begin(conn, immediate=True)
            try:
                changes = _undo_in(conn, change_id)
                _reached("undo written")
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            _reached("undo committed")
            settled = _settle_change(conn, change_id, changes)
            logger.info("%s: change %d undone, %d row(s)", db_path, change_id, len(changes))
            return Undone(change_id, len(changes), settled)
        finally:
            conn.close()


def _snapshot(conn, changes):
    """({(table, key): the whole row, or None}, the people of every photo the change may
    touch) of the rows `changes` name, as they stand."""
    rows, columns = {}, {}
    for change in changes:
        if change.key is None:
            continue
        if change.table not in columns:
            columns[change.table] = schema.table_columns(conn, change.table)
        rows[(change.table, change.key)] = _read(conn, change.table, change.key, columns[change.table])
    photo_ids, _dated, nodes, kept, node_ids = _touched(conn, changes)
    photo_ids = sorted(photo_ids | set(people.photos_named_by(conn, nodes) if nodes else ()))
    listed = []
    for start in range(0, len(photo_ids), CHUNK):
        chunk = photo_ids[start:start + CHUNK]
        listed += conn.execute("SELECT photo_id, position, tag_id, name, source FROM photo_people WHERE photo_id IN (%s)"
                               " ORDER BY photo_id, position" % ",".join("?" * len(chunk)), chunk).fetchall()
    return rows, (listed, derived.listing(conn, set(photo_ids) | kept, node_ids))


def _differences(before, after):
    found = []
    for (table, key), now in after.items():
        was = before.get((table, key))
        if was is None and now is None:
            continue
        if was is None or now is None:
            found.append("%s: %s" % (_named(table, key), "still there" if was is None else "not put back"))
            continue
        differs = [c for c in was if not schema.same_stored(was[c], now.get(c))]
        if differs:
            found.append("%s: %s" % (_named(table, key), ", ".join(differs)))
    return found


def _rehearsed(conn, before, changes, restore, count, stale):
    """The Rehearsal of rows `changes` touched, `before` a snapshot of them, once
    `restore` has run."""
    try:
        restore()
    except sqlite3.IntegrityError as e:
        return Rehearsal(rows=len(changes), changed=count,
                         differences=["the undo was refused: %s" % _integrity(e)], derived_stale=stale)
    except Refusal as e:
        return Rehearsal(rows=len(changes), changed=count, differences=["the undo was refused: %s" % e],
                         derived_stale=stale)
    rows, listed = _snapshot(conn, changes)
    differences = _differences(before[0], rows)
    return Rehearsal(rows=len(changes), changed=count, exact=not differences, differences=differences[:SHOWN],
                     derived_exact=before[1] == listed, derived_stale=stale)


def rehearse(db_path, operation, edits, summary=None):
    """Apply `edits` and undo them inside a transaction that is rolled back, and say
    whether the undo restored every row it touched exactly (Rehearsal). Nothing is
    written; `refused` says why applying would be refused now."""
    schema.ensure(db_path)
    with db.lock_for(db_path):
        conn = db.connect(db_path)
        try:
            db.begin(conn, immediate=True)
            try:
                try:
                    changes, skipped = _resolve(conn, edits)
                except Refusal as e:
                    return Rehearsal(refused=str(e))
                skipped = [list(s) for s in skipped]
                if not changes:
                    return Rehearsal(exact=True, derived_exact=True, skipped=skipped)
                # The people as the rule makes them from the rows as they are, so that a
                # photo some writer left stale is not blamed on the undo. An insert has no
                # key yet, and nothing derived: the forward gives it both.
                stale = _derive(conn, changes)
                before = _snapshot(conn, changes)
                try:
                    change_id = _forward(conn, operation, changes, summary)
                except sqlite3.IntegrityError as e:
                    return Rehearsal(refused=str(_integrity(e)))
                _derive(conn, changes)
                conn.execute("UPDATE changes SET status = 'applied' WHERE id = ?", (change_id,))

                def undo_it():
                    _derive(conn, _undo_in(conn, change_id))

                rehearsal = _rehearsed(conn, before, changes, undo_it, sum(1 for c in changes if c.top), stale)
                rehearsal.skipped = skipped
                return rehearsal
            finally:
                conn.rollback()
        finally:
            conn.close()


def rehearse_undo(db_path, change_id):
    """Undo change `change_id` and write it again inside a transaction that is rolled
    back, and say whether that restored every row exactly (Rehearsal). Nothing is
    written; `refused` says why undoing would be refused now."""
    schema.ensure(db_path)
    with db.lock_for(db_path):
        conn = db.connect(db_path)
        try:
            db.begin(conn, immediate=True)
            try:
                try:
                    changes = _load(conn, change_id)
                except paths.RootsError as e:
                    return Rehearsal(refused=str(e))
                stale = _derive(conn, changes)
                before = _snapshot(conn, changes)
                try:
                    _undo_in(conn, change_id)
                except Refusal as e:
                    return Rehearsal(refused=str(e))
                _derive(conn, changes)
                own = _own(conn, change_id)

                def again():
                    if own is not None:
                        own(conn, change_id, _load(conn, change_id, canonical=False), True)
                    else:
                        _write(conn, [_again(change) for change in changes])
                    _derive(conn, changes)

                rehearsal = _rehearsed(conn, before, changes, again, len(changes), stale)
                return rehearsal
            finally:
                conn.rollback()
        finally:
            conn.close()


# ---- Settling at start, history, pruning -------------------------------------------------

def settle(db_path):
    """Finish every change of the library at `db_path` left derived_pending: rebuild what
    it touched and mark it applied, or undone. Returns how many were finished."""
    conn = db.connect(db_path)
    try:
        pending = [change_id for (change_id,) in conn.execute(
            "SELECT id FROM changes WHERE status = 'derived_pending' ORDER BY id")]
        finished = 0
        with db.lock_for(db_path):
            for change_id in pending:
                if _settle_change(conn, change_id, _load(conn, change_id)):
                    finished += 1
                    logger.info("%s: change %d, left half-done, is finished", db_path, change_id)
        return finished
    finally:
        conn.close()


_settled = set()
_settled_guard = threading.Lock()


def settle_once(db_path):
    """settle, the first time this process opens the library at `db_path`: at start."""
    key = db.key(db_path)
    with _settled_guard:
        if key in _settled:
            return 0
        _settled.add(key)
    return settle(db_path)


def old_values(conn, change_ids, table, keys, column):
    """{change id: {key: what `column` of the row `key` (a tuple) of `table` held before it}} of each of `change_ids` that
    updated any of `keys`: what an undo of each would put back, one read for all the keys, by the rows' index
    (table_name, row_key). A key a change did not update is not in its dict. The caller's connection; reads only."""
    found = {}
    change_ids = list(change_ids)
    wanted = [schema.row_key(key) for key in keys]
    for start in range(0, len(change_ids), CHUNK):
        chunk = change_ids[start:start + CHUNK]
        for change_id, row_key, old in conn.execute(
                "SELECT change_id, row_key, old FROM change_rows WHERE table_name = ? AND row_key IN (%s)"
                " AND action = 'update' AND column_name = ? AND change_id IN (%s)" % (
                    ",".join("?" * len(wanted)), ",".join("?" * len(chunk))),
                [table] + wanted + [column] + chunk).fetchall():
            found.setdefault(change_id, {})[tuple(json.loads(row_key))] = old
    return found


def _shown(value):
    return "<%d bytes>" % len(value) if isinstance(value, bytes) else value


def history(db_path, limit=20, change_id=None, values=False, before=None, groups=(), actors=False, by=None,
            operations=None, since=None, until=None, among=None, undid=None):
    """The library's changes, newest first (or change `change_id` alone): id, operation,
    status, schema version, when made, applied and undone, its summary, how many rows
    of each table it inserted, updated and deleted, and how many photo files it planned
    in each state (tagpup.store.file_journal). One change also lists its row keys,
    and with `values` each column's old and new value (a BLOB by its size): these can
    hold names. An internal change (file_journal.INTERNAL: the index's bake, while it is under way) is not
    listed: it is no operation of the owner's. `before`: only the changes older than that id. `groups`: only the
    changes whose summary's GROUP is one of these tokens, every one of them (no `limit`): History completing a group's
    line (tagpup.services.journal.lines). A scan of `changes`, which holds no BLOB (10,296 rows, 1.1 MB of summaries
    in the largest library, counted 2026-11-16), asked only when a line listed is a group. `actors`: each entry
    also says who made it (`actor`, a login or None: migration 41) and who undid it (`undone_by`, a login,
    file_journal.UNDONE_HERE, or None: migration 43), and `by` lists only the changes that login made --
    asked by History's page alone, whose library is open and so migrated (the MCP server's look reads one that may not
    be). A scan of `changes` too, 11,771 rows in the largest library (counted 2026-12-11).

    History's filters (tagpup.services.journal.lines): `operations`, only changes made as one of these; `since` and
    `until`, only those made from and before these recorded times (tagpup.core.dates.recorded); `among`, only the
    changes of these ids (a folder's, changes_under: read once a request, not once a batch); `undid`, (login, time), only
    the changes undone still that login undid from that recorded time on, whenever made (undo --by: migration 43), each
    with its `actor` and `undone_by`."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        internal, params = file_journal.not_internal("operation")
        query = ("SELECT id, operation, status, schema_version, created, applied, undone, summary%s FROM changes"
                 " WHERE " % (", actor, undone_by" if actors or by is not None or undid is not None else ", NULL, NULL")
                 + internal)
        if undid is not None:
            query, params = query + " AND status = 'undone' AND undone_by = ? AND undone >= ?", params + tuple(undid)
        if by is not None:
            query, params = query + " AND actor = ?", params + (by,)
        if operations is not None:
            query += " AND operation IN (%s)" % ",".join("?" * len(operations))
            params += tuple(operations)
        if since is not None:
            query, params = query + " AND created >= ?", params + (since,)
        if until is not None:
            query, params = query + " AND created < ?", params + (until,)
        if among is not None:
            query, params = query + " AND id IN (SELECT value FROM json_each(?))", params + (json.dumps(list(among)),)
        if change_id is not None:
            query, params = query + " AND id = ?", params + (change_id,)
        if before is not None:
            query, params = query + " AND id < ?", params + (before,)
        if groups:
            query += " AND json_extract(summary, '$.%s') IN (%s)" % (GROUP, ",".join("?" * len(groups)))
            params += tuple(groups)
        else:
            query, params = query + " ORDER BY id DESC LIMIT ?", params + (max(0, limit),)
        found = conn.execute(query + (" ORDER BY id DESC" if groups else ""), params).fetchall()
        entries = []
        for cid, operation, status, version, created, applied, undone, summary, made_by, undone_by in found:
            entries.append({"id": cid, "operation": operation, "status": status, "schema_version": version,
                            "created": created, "applied": applied, "undone": undone,
                            "summary": json.loads(summary) if summary else {}, "rows": {}, "files": {}})
            if actors or by is not None or undid is not None:
                entries[-1].update(actor=made_by, undone_by=undone_by)
        by_id = {entry["id"]: entry for entry in entries}
        ids = list(by_id)
        for cid, states in file_journal.counts(conn, ids).items():
            by_id[cid]["files"] = states
        for start in range(0, len(ids), CHUNK):
            chunk = ids[start:start + CHUNK]
            for cid, table, action, count in conn.execute(
                    "SELECT change_id, table_name, action, COUNT(DISTINCT row_key) FROM change_rows"
                    " WHERE change_id IN (%s)" % ",".join("?" * len(chunk)) + NOT_CACHED
                    + " GROUP BY change_id, table_name, action",
                    chunk):
                by_id[cid]["rows"].setdefault(table, {})[action] = count
        if change_id is not None and entries:
            # The keys alone: the old and new values -- a deleted face's vector, and its crop in a
            # change made before a crop was a cache (CACHES), which no read here takes -- are read only when asked for.
            keys = collections.defaultdict(list)
            for table, key_text in conn.execute(
                    "SELECT table_name, row_key FROM change_rows WHERE change_id = ?" + NOT_CACHED
                    + " GROUP BY action, table_name, row_key ORDER BY MIN(id)", (change_id,)):
                keys[table].append(json.loads(key_text))
            entries[0]["keys"] = dict(keys)
            if values:
                changes = _load(conn, change_id, canonical=False)
                entries[0]["values"] = [{
                    "action": change.action, "table": change.table, "key": list(change.key),
                    "old": None if change.old is None else {c: _shown(v) for c, v in change.old.items()},
                    "new": None if change.new is None else {c: _shown(v) for c, v in change.new.items()},
                } for change in changes]
        return entries
    finally:
        conn.close()


def _under_folder(conn, folders):
    """(SQL, params): the ids of the changes that touched a photo under any of `folders`, any depth, in one scan -- a file of one written
    (change_files, its state done), or its row (change_rows of `photos`) -- whether the photo is under it now (by its
    id: a folder renamed since keeps its old changes) or its file was then (by the path the change recorded: a photo
    moved out since, or forgotten). A scan of change_files, which has no index of its photos (108,704 rows in the
    largest library, about 315 ms warm, counted 2026-12-12); the photos by the path index; change_rows by its row index."""
    photos, photo_params = _any_under(conn, "path", folders)
    files, file_params = _any_under(conn, "f.path", folders)
    return ("SELECT f.change_id FROM change_files f WHERE f.state = 'done' AND (f.photo_id IN"
            " (SELECT id FROM photos WHERE " + photos + ") OR " + files + ")"
            " UNION SELECT r.change_id FROM change_rows r WHERE r.table_name = 'photos' AND r.row_key IN"
            " (SELECT '[' || id || ']' FROM photos WHERE " + photos + ")",
            photo_params + file_params + photo_params)


def _any_under(conn, column, folders):
    """(SQL, params): `column` under any of `folders` (store_roots.sql_under, each on its index's range), ORed."""
    parts = [store_roots.sql_under(conn, column, folder) for folder in folders]
    return "(" + " OR ".join(sql for sql, _ in parts) + ")", sum((params for _, params in parts), ())


def changes_under(db_path, folders):
    """The ids of the changes that touched a photo under any of `folders` (_under_folder), ascending: History's folder
    filter, read once for a request (about 315 ms on the largest library, counted 2026-12-12), however many batches it
    lists."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        under, params = _under_folder(conn, folders)
        return sorted(row[0] for row in conn.execute(under, params))
    finally:
        conn.close()


#: The key of a change's summary naming the undone change it puts back (put_back_edits, and the photo files'
#: tagpup.services.file_changes.put_back): the change put back again, by a run of undo --by (migration 43).
PUT_BACK = "put_back"

#: Why an undone change's rows are not put back: a change that added or deleted rows (an id handed out once is never
#: handed out again for another row: put back by hand). A kind going forward by a rule of its own (the roots, the
#: settings) is refused before, by tagpup.services.journal.put_back.
ROWS_NOT_PUT_BACK = "it added or deleted rows (%s): put back by hand, not by undo --by"


def put_back_edits(db_path, change_id):
    """(operation, [Edit]) of putting back change `change_id`, undone: each row it updated given again the values the change
    gave it, held to the values the change found there (but for the derived columns and a face's cache: DERIVED_COLUMNS,
    cache_columns), so that apply refuses a row moved on since its undo, named. Refusal for a change that added or
    deleted a row (ROWS_NOT_PUT_BACK)."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        operation = described(conn, change_id)[0]
        recorded = _load(conn, change_id)
    finally:
        conn.close()
    added = sorted({change.table for change in recorded if change.action != "update"})
    if added:
        raise Refusal([ROWS_NOT_PUT_BACK % ", ".join(added)])
    edits = []
    for change in recorded:
        loose = set(DERIVED_COLUMNS.get(change.table, ())) | set(cache_columns(change.table, change.old))
        edits.append(update(change.table, change.key, {k: v for k, v in change.old.items() if k not in loose},
                            change.new, change.kind))
    return operation, edits


def put_back_by(db_path, change_ids, login):
    """{undone change id: the keys (paths.key) of the photo files put back again} of each of `change_ids` that a change
    naming it (PUT_BACK) puts back, a change of rows with an empty set, or that has a file a put back found held again
    (file_journal.HELD_AGAIN: no change writes it, and what the photo is edited to later changes nothing): what is put back is asked per photo file, never
    per change, so that a put back stopped part way, or one that left a file, is finished by the next undo --by. A put
    back counts while it stands, and once undone by anyone but `login` (the admin's decision that it was unwanted); one
    `login` undid is that person's undo again, and its change is put back again. A scan of `changes`, no BLOB, then the
    put backs' files and the changes' own by their change (idx_change_files_change)."""
    if not change_ids:
        return {}
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        puts = dict(conn.execute(
            "SELECT id, json_extract(summary, '$.%s') FROM changes WHERE (status != 'undone' OR undone_by IS NOT ?)"
            " AND json_extract(summary, '$.%s') IN (SELECT value FROM json_each(?))" % (PUT_BACK, PUT_BACK),
            (login, json.dumps(list(change_ids)))))
        written = file_journal.written(conn, list(puts))
        held = file_journal.held_again(conn, list(change_ids))
    finally:
        conn.close()
    found = {}
    for put, undone in puts.items():
        found.setdefault(undone, set()).update(paths.key(path) for path in written.get(put, ()))
    for undone, kept in held.items():
        found.setdefault(undone, set()).update(paths.key(path) for path in kept)
    return found


def made(db_path, by=None):
    """[(operation, actor)] of every change the library's History lists (none internal), each pair once: the kinds and
    the people its filters offer; `by`, the changes that login made alone. A scan of `changes` (11,772 rows in the
    largest library, 3 ms, counted 2026-12-12)."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        internal, params = file_journal.not_internal("operation")
        query = "SELECT DISTINCT operation, actor FROM changes WHERE " + internal
        if by is not None:
            query, params = query + " AND actor = ?", params + (by,)
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


def last_change(db_path, photo_id, by=None):
    """(actor, applied) of the newest applied change that touched photo `photo_id`: wrote its file (change_files,
    done) or its row (change_rows of `photos`), `actor` None for one made with no one signed in (this PC, a sync,
    every change before migration 41); None when none did. `by`, a login: the newest of that login's changes alone,
    so what a contributor is told depends on nothing anyone else did. The changes with an actor,
    newest first, each asked by its own indexes: nearly every photo was touched by a recent change (60,340 of 60,403 in
    the largest library), found in under a millisecond; about 120 ms for a photo none touched (counted 2026-12-12),
    since change_files has no index of photos."""
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        mine, params = ("", ()) if by is None else (" AND c.actor = ?", (by,))
        return conn.execute(
            "SELECT c.actor, c.applied FROM changes c WHERE c.status = 'applied'" + mine +
            " AND (EXISTS (SELECT 1 FROM change_files f WHERE f.change_id = c.id AND f.photo_id = ? AND f.state = 'done')"
            " OR EXISTS (SELECT 1 FROM change_rows r WHERE r.table_name = 'photos' AND r.row_key = ?"
            " AND r.change_id = c.id)) ORDER BY c.id DESC LIMIT 1", params + (photo_id, json.dumps([photo_id]))).fetchone()
    finally:
        conn.close()


# The kinds whose way back is their own fill OWN_UNDO as they are imported: imported here, at the end, so that every process
# that holds this module holds them (a set root undone as the inverse of its rows would leave rows no root reads).
from tagpup.store import roots_convert  # noqa: E402,F401
