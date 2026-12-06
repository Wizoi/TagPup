"""Setting a root on a library, and removing one: the one change that converts a library's paths
(docs/plans/set-roots-for-a-library.md; DECISIONS 2026-12-03, which reopens 2026-10-11 on the new fact that a library
made in the app has no root and nothing could add one).

**Set** (`change`): the root's row inserted, and every path the library holds under its place made the root's row
(`@name/...`, tagpup.store.roots): the path columns (store.roots.PATH_COLUMNS), the SourceFile in photos.raw_metadata
and the paths in suggestions.raw (JSON_COLUMNS), and the folders of the two folder settings; the root's place added to
library.roots, the folders sync walks (one owner for both lists, owner 2026-12-03), and the folders the caller names
added to library.ignored (those under the new root holding no indexed photo: tagpup.services.settings.excluded_under).
**Remove**: the same the other way, the root's row deleted and its line of library.roots made its place again, kept
(the folder walked still). Each in ONE transaction
under the library's write lock, the derived tables rebuilt (derived.rebuild_all) and the rows held to the roots
(roots_check) before the commit; each ONE change of the journal, SET or REMOVE with the root's name, whose rows of the
journaled tables (photos, suggestions, settings) are ordinary RowChanges, so a later change of one of them refuses its
undo (journal.refusal). They are recorded with each converted row's key and paths, and the JSON columns it respelled
(JSON_COLUMNS) by their name alone, their text neither old nor new (_as_recorded): its way back computes them again from
the rows, and a removal of photo_index's root would have recorded 43 MB of raw_metadata twice. The other tables
(change_files, added_folders) are converted by their structure both ways.

**Its undo is its own** (journal.OWN_UNDO, `_way_back`): the other direction run on the rows as they are now, and the
settings as the change found them. A set's undo is refused, besides, while a later change not undone recorded a photo's
path under the root (a photo indexed or deleted under it since): undone after it, that change's own undo would write a
row of a root the library no longer has. The same holds the other way (journal.LATER_OWN, `_stands`): a removal refuses
the undo of an earlier change not undone that recorded a value of the root in any journaled column it respells (not
the JSON columns of an earlier set or removal, which record their names alone, #3681) or a
folder setting's line of it (a sync's removal of a photo under it, a rename, a photo read again, a suggestion, a folder
ignored), shared with it or not, until the removal is undone; a set or a
removal does not refuse an earlier change for the photo and suggestion rows they share (SPELLED), nor for a folder
setting whose lines it only respelled, and refuses it, as any later change does, for a folder setting it added a line
to or took one off: a set adds the root's line to library.roots (and folders to library.ignored), which the earlier
change's undo would write over. An earlier set or removal is refused for any folder setting they share: its own way
back writes the lines it recorded, not respelled (two roots set one after the other: the second first).

**Refused**, nothing written, each reason a count and never a path: a root of that name already (or, removing, none); a
place or address the same as another root's of the library (one inside or over another's is fine: the deeper root wins,
paths.Roots.locate, as the map's own rule has it); rows held by another of the library's roots inside the new root's
place, which it would shadow (moving rows from one root to another is not built); an unfinished change of photo files; a row that does not convert
and back to the same file (spelled by the root's share address, or not what to_row writes); two rows that would become
one; no photo row under the place of a library that holds photos (a wrong place); a row the conversion leaves wrong for
the roots (roots_check), that was not wrong before. An empty library is the row's insert alone.

**Previewed** (`preview`) before either: what it would convert, counted on a read-only connection and with no lock, and
the refusals that need no rewrite (the name, the place, a root nested over it or around it, the rows it would shadow,
an unfinished change, no photo under the place). A dry run of the whole change held the write lock across a rewrite of
every path column, the derived rebuild and two roots checks, then rolled it back: 64.9 s on a copy of photo_index, every
writer of the library waiting. The rest (a row that does not round-trip, two rows becoming one, a row left wrong) the
change finds, once, in its own transaction.

The machine's map is the caller's, written first (tagpup.services.roots.set_root): a map entry for a root no library has
is harmless, where a root's row committed before the map placed it would refuse every request of the library.
"""
import collections
import json
import os

from tagpup.core import machine, paths, validation
from tagpup.store import db, derived, journal, roots_check, schema
from tagpup.store import roots as store_roots

#: The journal's names of the two changes, with the root's name.
SET = "set root: %s"
REMOVE = "remove root: %s"
#: One root's place inside another's, as a refusal says it: (the outer, the inner).
AROUND = "the root %s is set around the place of the root %s"

#: How many rows of a table are read at once.
CHUNK = 2000

#: The columns of JSON holding paths: (table, its key, the column, to the row form, to the native form of one root's rows).
JSON_COLUMNS = (("photos", "id", "raw_metadata", store_roots.raw_to_row, store_roots.raw_to_native),
                ("suggestions", "photo_id", "raw", store_roots.suggested_to_row, store_roots.suggested_to_native))

#: The tables whose rows are each one file or folder: two of them that would become one refuse the change.
ONE_ROW_A_PATH = ("photos", "added_folders")

ROOTS_SETTING, IGNORED_SETTING = store_roots.FOLDER_SETTINGS


def _tables():
    """{table: (its key, [path columns], [(JSON column, to row, to native)])}, in the order PATH_COLUMNS lists them."""
    found = {}
    for table, key, column in store_roots.PATH_COLUMNS:
        found.setdefault(table, (key, [], []))[1].append(column)
    for table, key, column, to_row, to_native in JSON_COLUMNS:
        found.setdefault(table, (key, [], []))[2].append((column, to_row, to_native))
    return found


#: The journaled tables whose rows a set or a removal converts by their spelling alone (_shift): a later one shares a row
#: of them with an earlier change without refusing its undo. The settings rows it writes are not among them (_settings).
SPELLED = frozenset(table for table in _tables() if table in journal.KEYS)


# ---- One value ---------------------------------------------------------------------------------------------------------

def _to_row(value, roots, name, counts):
    """(`value`, a native path, as root `name`'s row; whether it changed). One under no root or another's stays as it
    is; so does one under the root only by its share's address, or one that does not come back from its row as itself,
    counted `irreversible`, which refuses the change."""
    if not value or value.startswith(paths.ROOT_MARK):
        return value, False
    found = roots.locate(value)
    if found is None or found[0] != name:
        return value, False
    try:
        row = paths.to_row(value, roots)
        placed = any(paths.same(value, place) or paths.is_under(value, place) for place in roots.locations[name])
        if placed and paths.to_row(paths.from_row(row, roots), roots) == row:
            return row, True
    except paths.RootsError:
        pass
    counts["irreversible"] += 1
    return value, False


def _to_native(value, roots, name, counts):
    """_to_row the other way: a row of root `name` as this machine's path, any other value as it is."""
    if not store_roots.of_root(value, name):
        return value, False
    try:
        return paths.from_row(value, roots), True
    except paths.RootsError:
        counts["irreversible"] += 1
        return value, False


def _claim(seen, key, changed):
    """Note a row's final spelling: `seen` is {folded spelling: [rows, rows that changed]}."""
    held = seen.setdefault(key, [0, 0])
    held[0] += 1
    held[1] += 1 if changed else 0


def _clashes(seen):
    """How many rows would become one with another where at least one of them changed (two that already were one, a
    duplicate neither converts, are the doctor's: checks.one_file_two_rows)."""
    return sum(rows - 1 for rows, changed in seen.values() if rows > 1 and changed)


# ---- The tables --------------------------------------------------------------------------------------------------------

def _shift(conn, roots, name, forward, counts):
    """Convert every path of root `name` in the tables -- native under its place to its row, or its rows to native --
    in the caller's transaction: the rows of the journaled tables as RowChanges, returned for the caller to write and
    record (journal.write_rows); the others written here once no two rows would become one. Counts the rows changed by
    table, `irreversible` and `collisions`."""
    step = _to_row if forward else _to_native
    changes, writes = [], []
    for table, (key, columns, json_columns) in _tables().items():
        names = columns + [column for column, _to_row_form, _to_native_form in json_columns]
        seen, last = {}, None
        while True:
            rows = conn.execute("SELECT %s, %s FROM %s%s ORDER BY %s LIMIT ?" % (
                key, ", ".join(names), table, "" if last is None else " WHERE %s > ?" % key, key),
                ([] if last is None else [last]) + [CHUNK]).fetchall()
            if not rows:
                break
            last = rows[-1][0]
            for row in rows:
                held, new = dict(zip(names, row[1:])), {}
                for column in columns:
                    value, changed = step(held[column], roots, name, counts)
                    if changed:
                        new[column] = value
                for column, to_row_form, to_native_form in json_columns:
                    text = held[column]
                    value = to_row_form(text, roots) if forward else to_native_form(text, roots, name)
                    if text and value != text:
                        new[column] = value
                if table in ONE_ROW_A_PATH:
                    _claim(seen, store_roots.path_order(new.get("path", held["path"]) or ""), "path" in new)
                if not new:
                    continue
                counts[table] += 1
                if table in journal.KEYS:
                    changes.append(journal.RowChange("update", table, (row[0],), {c: held[c] for c in new}, new))
                else:
                    writes.append(("UPDATE %s SET %s WHERE %s = ?" % (table, ", ".join("%s = ?" % c for c in new), key),
                                   list(new.values()) + [row[0]]))
        counts["collisions"] += _clashes(seen)
    if not counts["collisions"]:
        for sql, params in writes:
            conn.execute(sql, params)
    return changes


def _settings(conn, roots, name, forward, ignored, counts):
    """The two folder settings converted a line at a time, the root's line added to library.roots (unless a line holds
    its place already), and `ignored` added to library.ignored: their RowChanges. A removal converts the root's line back
    to its place and keeps it: the folder is walked still, as before the set when a line held it, and a photo in a new
    folder of it is indexed."""
    step = _to_row if forward else _to_native
    mark, place = paths.ROOT_MARK + name, roots.locations[name][0]
    changes = []
    for key in store_roots.FOLDER_SETTINGS:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        lines = validation.folder_list(row[0]) if row else []
        new = [step(line, roots, name, counts)[0] for line in lines]
        if key == ROOTS_SETTING and forward and not any(
                line == mark or (not line.startswith(paths.ROOT_MARK) and paths.is_under(place, line)) for line in new):
            new.append(mark)
        if key == IGNORED_SETTING:
            new += [step(paths.stored(folder), roots, name, counts)[0] for folder in ignored]
        if new == lines:
            continue
        value = validation.FOLDER_SEPARATOR.join(new)
        changes.append(journal.RowChange("update", "settings", (key,), {"value": row[0]}, {"value": value}) if row
                       else journal.RowChange("insert", "settings", (key,), None, {"key": key, "value": value}))
    return changes


def _roots_with(conn, name, address, places):
    """The Roots of the library on `conn` with root `name` at `places` (the share's `address`), or without it when
    `places` is None: its other roots where this machine's map places them."""
    logical = store_roots.logical(conn)
    held = machine.roots_of(logical) if logical else machine.IDENTITY
    located = {other: list(found) for other, found in held.locations.items() if other != name}
    logical.pop(name, None)
    if places is not None:
        logical[name], located[name] = address or "", list(places)
    return paths.Roots.of(logical, located, held.map_file)


def _under(conn, roots, name):
    """{table.column: rows} of the path columns holding root `name` or a path under it, read now."""
    place = roots.locations[name][0]
    counted = {}
    for table, _key, column in store_roots.PATH_COLUMNS:
        where, params = store_roots.sql_at_or_under(column, place, roots)
        counted["%s.%s" % (table, column)] = conn.execute(
            "SELECT COUNT(*) FROM %s WHERE %s" % (table, where), params).fetchone()[0]
    return counted


def _own(conn, roots, name):
    """{table.column: rows} of the path columns that are root `name`'s own (`@name`, `@name/...`), read now: what a
    removal converts, and what it must leave naming it (none). _under under that root alone: a root wholly inside its
    place has rows of its own, which _under, under all the library's roots, counts too."""
    alone = paths.Roots.of({name: roots.logical.get(name, "")}, {name: list(roots.locations[name])}, roots.map_file)
    return _under(conn, alone, name)


def _native_under(conn, place):
    """{table.column: rows} of the path columns spelled natively at or under `place`, read now: what a set converts
    (a row inside a deeper root's place is that root's row, `@inner/...`, and is not among them)."""
    counted = {}
    for table, _key, column in store_roots.PATH_COLUMNS:
        where, params = store_roots.sql_at_or_under(column, place, machine.IDENTITY)
        counted["%s.%s" % (table, column)] = conn.execute(
            "SELECT COUNT(*) FROM %s WHERE %s" % (table, where), params).fetchone()[0]
    return counted


def _broken(conn, roots):
    """{(kind, row)} of the rows roots_check finds wrong under `roots`."""
    found, _why = roots_check.broken(conn, roots)
    return {(kind, row) for kind, rows in found.items() for row in rows}


# ---- What stands in the way ------------------------------------------------------------------------------------------

def _same_place(roots, name):
    """The roots of `roots` other than `name` whose place or address is the same as one of `name`'s. One inside or over
    another's is not among them: the deeper root wins (paths.Roots.locate; paths.check_locations, the map's rule)."""
    def places(each):
        address = roots.logical.get(each, "")
        return list(roots.locations.get(each, ())) + ([address] if paths.is_native_absolute(address) else [])
    mine = places(name)
    return sorted(other for other in roots.logical if other != name and any(
        paths.same(a, b) for a in mine for b in places(other)))


def _early(conn, name, forward, roots):
    """What refuses the change before a row is read: sentences, never a path."""
    reasons = ["the library has a root called %s already" % name] if forward and name in store_roots.logical(conn) else []
    reasons += ["the place of the root %s is the same as that of the library's root %s: one root holds each folder"
                % (name, other) for other in (_same_place(roots, name) if forward else [])]
    planned = conn.execute("SELECT COUNT(*) FROM changes WHERE status = 'planned'").fetchone()[0]
    if planned:
        reasons.append("%d change(s) of photo files are not finished: let TagPup finish them, or undo them, first" % planned)
    return reasons


def _later(conn, change_id, name):
    """Why the undo of the set of root `name`, change `change_id`, is refused by a later change: each one not undone
    that recorded a photo's path under the root, and each later set of a root around it (_later_around)."""
    named = {}
    for later, operation, old, new in journal.later_values(conn, change_id, "photos", "path"):
        if store_roots.of_root(old, name) or store_roots.of_root(new, name):
            named.setdefault(later, operation)
    return ["change %d (%s), applied after it, recorded photos under the root %s: undo it first" % (later, operation, name)
            for later, operation in named.items()] + _later_around(conn, change_id, name)


def _around(held, name, others):
    """Those of `others`, roots the library holds ({name: address} `held`), whose place this machine keeps over root
    `name`'s: while one is set, `name`'s rows made native again lie inside its place (the roots check's "left wrong").
    The map read only when there is one to ask of."""
    others = sorted({other for other in others if other != name and other in held})
    if not others or name not in held:
        return []
    placed = machine.roots_of({each: held[each] for each in [name, *others]}).locations
    return [other for other in others
            if any(paths.is_under(mine, theirs) for mine in placed.get(name, ()) for theirs in placed.get(other, ()))]


def _later_around(conn, change_id, name):
    """Each later set, applied and not undone, of another root the library holds whose place this machine keeps over
    root `name`'s (_around): undoing `name` first would leave its rows native inside that root's place, so that set is
    undone first. The later changes by their id (the primary key)."""
    later = [(found, operation[len(SET % ""):]) for found, operation in conn.execute(
        "SELECT id, operation FROM changes WHERE id > ? AND undone IS NULL AND status IN ('applied', 'derived_pending')"
        " ORDER BY id", (change_id,)) if operation.startswith(SET % "")]
    outer = _around(store_roots.logical(conn), name, [other for _found, other in later])
    return ["change %d (%s), applied after it, %s: undo it first" % (found, SET % other, AROUND % (other, name))
            for found, other in later if other in outer]


def _holds_root(name):
    """{(table, column): holds(key_text, value)}, whether one recorded value holds a row of root `name`, for each
    journaled column _shift respells -- a path column, a JSON column (by its own conversion to native: whether it
    changes, the root placed anywhere) -- and the folder settings' lines."""
    placed = paths.Roots.of({name: ""}, {name: [paths.stored(os.path.abspath(os.sep))]})
    tests = {("settings", "value"): lambda key_text, value: json.loads(key_text)[0] in store_roots.FOLDER_SETTINGS and any(
        store_roots.of_root(line, name) for line in validation.folder_list(value or ""))}
    for table, (_key, columns, json_columns) in _tables().items():
        if table in journal.KEYS:
            tests.update({(table, column): lambda _key_text, value: store_roots.of_root(value, name) for column in columns})
            tests.update({(table, column): lambda _key_text, value, to_native=to_native: bool(value) and to_native(
                value, placed, name) != value for column, _to_row_form, to_native in json_columns})
    return tests


def _recorded_of(conn, change_id, name):
    """Did change `change_id` record a value of root `name`, before or after: a photo's path, the SourceFile in its
    raw_metadata, a path in a suggestion (every journaled column _shift respells), a folder setting's line? Its rows of
    those columns by idx_change_rows_change, the first found ends the read. A set or a removal recorded its JSON columns'
    text as NULL (_as_recorded): its paths and its settings name the root, and its way back puts back no other value."""
    holds = _holds_root(name)
    for table, column, key_text, old, new in conn.execute(
            "SELECT table_name, column_name, row_key, old, new FROM change_rows WHERE change_id = ? AND (%s)"
            % " OR ".join("(table_name = ? AND column_name = ?)" for _each in holds),
            [change_id] + [part for each in holds for part in each]):
        if any(holds[table, column](key_text, value) for value in (old, new)):
            return True
    return False


def _added_or_took(conn, change_id, later_id):
    """Did change `later_id`, a set or a removal, add a line to or take one off a setting change `change_id` recorded too,
    not only respell its lines (a conversion keeps their number)?"""
    return any(len(validation.folder_list(old or "")) != len(validation.folder_list(new or "")) for old, new in conn.execute(
        "SELECT old, new FROM change_rows WHERE change_id = ? AND table_name = 'settings' AND column_name = 'value'"
        " AND row_key IN (SELECT row_key FROM change_rows WHERE change_id = ? AND table_name = 'settings')",
        (later_id, change_id)))


def _stands(conn, change_id, later_id, operation, shared):
    """journal.LATER_OWN's way of a set or a removal of a root, change `later_id`, applied after change `change_id`: why
    it refuses the earlier one's undo, or None. A removal refuses it when the earlier change recorded a value of the root
    (_recorded_of): undone after the removal, it would put back a value of a root the library no
    longer has. Either refuses it for a row they share that it did not only respell (SPELLED, a setting's lines
    converted): a line it added to a folder setting or took off; and for any folder setting they share when the earlier
    change is a set or a removal itself, whose way back (_way_back) writes the settings as it recorded them, not in the
    library's form now, so a line the later one only respelled would lose its root's mark."""
    if operation.startswith(REMOVE % "") and _recorded_of(conn, change_id, operation[len(REMOVE % ""):]):
        return ("change %d (%s), applied after it, removed the root %s of rows it recorded: undo it first"
                % (later_id, operation, operation[len(REMOVE % ""):]))
    if shared - SPELLED - {"settings"} or ("settings" in shared and (
            journal.described(conn, change_id)[0].startswith((SET % "", REMOVE % ""))
            or _added_or_took(conn, change_id, later_id))):
        return journal.CHANGED_SINCE % {"other": later_id, "operation": operation}
    return None


# ---- The change --------------------------------------------------------------------------------------------------------

def _prepare(conn, name, address, places, forward):
    """The head of a set (`forward`) or removal on `conn`, read only: (the report, the library's Roots with the root
    at `places`, the share's address), the report refused by what needs no rewrite -- a name the library has (or, removing,
    has not), a place this machine does not keep, _early's, the rows a new root would shadow, and the rows a removal would
    leave inside the place of a root set around it. What the change and its preview both ask first."""
    report = {"root": name, "refused": []}
    holding = store_roots.logical(conn)
    if not forward:
        if name not in holding:
            report["refused"].append("the library has no root called %s" % name)
            return report, None, address
        address = holding[name]
    if places is None:
        held = machine.roots_of({name: address or ""})
        places = held.locations.get(name)
        if not places:
            report["refused"].append(held.what_to_add(name))
            return report, None, address
    roots = _roots_with(conn, name, address, places)
    report["address"] = address or ""
    reasons = report["refused"] = _early(conn, name, forward, roots)
    if reasons:
        return report, roots, address
    if forward:
        # Rows another of the library's roots holds inside the new root's place: the deeper root would take them, and the
        # conversion does not move rows from one root to another. Only a root whose place holds the new one's has such
        # rows: the roots check is read only then.
        before_roots = _roots_with(conn, name, None, None)
        outer = [other for other, found in before_roots.locations.items()
                 if any(paths.is_under(mine, theirs) for mine in places for theirs in found)]
        shadowed = sum(1 for kind, _row in _broken(conn, roots) - _broken(conn, before_roots)
                       if kind == roots_check.SHADOWED) if outer else 0
        if shadowed:
            reasons.append("%d row(s) held under another of the library's roots lie inside the place of the root %s, "
                           "which would take them (the deeper root wins): moving rows from one root to another is not "
                           "built" % (shadowed, name))
        return report, roots, address
    # A root removed while another holds its place: its rows, native again, would lie inside that one's place.
    outer = _around(holding, name, holding)
    own = sum(_own(conn, roots, name).values()) if outer else 0
    if own:
        reasons.append("%d row(s) would be left wrong for the library's roots (roots check)%s" % (own, "".join(
            "; %s: remove it, or undo its set, first" % (AROUND % (other, name)) for other in outer)))
    return report, roots, address


def _as_recorded(changes):
    """`changes`, a set's or a removal's RowChanges as written, as the journal keeps them: each JSON column a row's
    conversion respelled (JSON_COLUMNS) named, with NULL old and new. The row's key and column stand in the journal's
    account still (journal.refusal: a later change of the row, or a write of its photo's file into a FOLLOWED column,
    refuses the undo); the way back (_way_back) computes the text again from the rows and reads only the settings
    recorded, so no reader takes the text, and photo_index holds 43 MB of raw_metadata under its root."""
    blank = {(table, column) for table, _key, column, _to_row_form, _to_native_form in JSON_COLUMNS}
    kept = []
    for each in changes:
        columns = [column for column in each.new if (each.table, column) in blank]
        kept.append(journal.RowChange(each.action, each.table, each.key, dict(each.old, **dict.fromkeys(columns)),
                                      dict(each.new, **dict.fromkeys(columns))) if columns else each)
    return kept


def preview(db_path, name, places=None, address="", remove=False):
    """What change() would do, with no lock taken and nothing written: the report of a dry run -- {"root", "refused",
    "address", "converted": {table.column: rows}} -- counted on a read-only connection. Refused by what needs no
    rewrite (_prepare) and, for a set into a library of photos, no photo row under the place; the refusals only the
    rewrite finds are the change's. What a dialog's Check and the set's first step ask: the owner's press of the change
    is what holds the write lock, once."""
    name = paths.root_name(name)
    forward = not remove
    conn = db.connect(db.readonly_uri(db_path), uri=True)
    try:
        report, roots, address = _prepare(conn, name, address, places, forward)
        if report["refused"]:
            return report
        report["converted"] = _native_under(conn, roots.locations[name][0]) if forward else _own(conn, roots, name)
        photos = conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
        if forward and photos and not report["converted"]["photos.path"]:
            report["refused"].append("none of the library's %d photo row(s) is under the root's place: a wrong place "
                                     "would leave every row outside it" % photos)
        return report
    finally:
        conn.close()


def _convert(conn, name, address, places, forward, ignored=(), settings=None):
    """Set root `name` (`forward`) or remove it, on `conn`, in its transaction: (the report, the RowChanges written).
    `places` are where this machine keeps the root (None: where its map does); `address` the share's (a removal's is
    the library's); `settings` the settings rows to write instead of converting them (an undo's, as recorded). Nothing
    is written when the report says it is refused."""
    report, roots, address = _prepare(conn, name, address, places, forward)
    if report["refused"]:
        return report, []
    reasons = report["refused"]
    before_roots = roots if not forward else _roots_with(conn, name, None, None)
    broken_before, under_before = _broken(conn, before_roots), _under(conn, roots, name)
    counts = collections.Counter()
    changes = _shift(conn, roots, name, forward, counts)
    changes += _settings(conn, roots, name, forward, ignored, counts) if settings is None else settings
    photos = conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
    if counts["irreversible"]:
        reasons.append("%d row(s) do not convert to the root's row and back to the same file (spelled by its share's "
                       "address, or not what TagPup writes)" % counts["irreversible"])
    if counts["collisions"]:
        reasons.append("%d row(s) would become the same row as another: merge them first" % counts["collisions"])
    if forward and settings is None and photos and not counts["photos"]:
        reasons.append("none of the library's %d photo row(s) is under the root's place: a wrong place would leave every "
                       "row outside it" % photos)
    if reasons:
        return report, []
    journal.write_rows(conn, changes)
    if forward:
        store_roots.insert(conn, name, address or "")
    else:
        store_roots.delete(conn, name)
    derived.rebuild_all(conn)
    after_roots = roots if forward else _roots_with(conn, name, None, None)
    wrong = len(_broken(conn, after_roots) - broken_before)
    if wrong:
        reasons.append("%d row(s) would be left wrong for the library's roots (roots check)" % wrong)
    under_after = _under(conn, roots, name)
    left = 0 if forward else sum(_own(conn, roots, name).values())
    if left:
        reasons.append("%d row(s) would still name the root %s: they do not convert back to this machine's paths"
                       % (left, name))
    report.update(converted={column: abs(under_after[column] - under_before[column]) for column in under_after},
                  rows={table: counts[table] for table in _tables() if counts[table]},
                  settings=sorted(change.key[0] for change in changes if change.table == "settings"))
    return report, changes


def change(db_path, name, places=None, address="", remove=False, ignored=(), apply=False):
    """Set root `name` on the library at `db_path` -- at `places`, where this machine keeps it, the first where its paths
    are put; with the share's own `address` -- or `remove` it: a dry run unless `apply`, the same transaction rolled back.
    {"root", "refused": [sentences], "converted": {table.column: rows, re-read}, "rows": {table: rows written},
    "settings": [keys written], "change": its id once applied}. `ignored`: folders the set adds to library.ignored."""
    name = paths.root_name(name)
    schema.ensure(db_path)
    with db.lock_for(db_path):
        conn = db.connect(db_path)
        try:
            db.begin(conn, immediate=True)
            try:
                report, _changes = _convert(conn, name, address, places, not remove, ignored)
                if report["refused"] or not apply:
                    conn.rollback()
                    return report
                summary = {"root": name, "address": report["address"], "converted": report["converted"]}
                report["change"] = journal.record(conn, (REMOVE if remove else SET) % name, _as_recorded(_changes),
                                                  summary)
                journal._reached("forward written")
                conn.commit()
                return report
            except BaseException:
                conn.rollback()
                raise
        finally:
            conn.close()


# ---- The way back ------------------------------------------------------------------------------------------------------

def undo_refusals(conn, change_id):
    """Why the set of a root, change `change_id`, is not undone now beyond the journal's account: [] when it may be."""
    found = journal.described(conn, change_id)
    return _later(conn, change_id, found[1]["root"]) if found and found[0].startswith(SET % "") else []


def undo_check(conn, change_id, operation, summary):
    """tagpup.services.journal.UNDO_CHECKS' check of a set or a removal of a root, change `change_id`, on a read-only
    connection: why its undo is refused before a row is read -- a later change that recorded photos under the root, or
    set a root around it; a change of photo files not finished; undoing a removal, a root of that name again, one nesting with it, or a map that
    does not place it -- or None. What only the rows can say (a row that does not convert back, two that would become
    one) is the rehearsal's, which runs the way back itself."""
    name = summary["root"]
    if operation.startswith(SET % ""):
        reasons = undo_refusals(conn, change_id) or _early(conn, name, False, None)
    else:
        address = summary.get("address", "")
        held = machine.roots_of({name: address})
        places = held.locations.get(name)
        reasons = _early(conn, name, True, _roots_with(conn, name, address, places)) if places else [
            held.what_to_add(name)]
    return "; ".join(reasons) or None


def _way_back(conn, change_id, recorded, again):
    """journal.OWN_UNDO's way back of a set or a removal of a root, change `change_id` (`again`: the change once more):
    the other direction on the rows as they are now, the settings it recorded put back as it found them (again: as it
    left them). Refusal for every reason the change itself refuses, and for a later change (undo_refusals)."""
    operation, summary = journal.described(conn, change_id)
    forward = operation.startswith(REMOVE % "") != bool(again)
    reasons = [] if again else undo_refusals(conn, change_id)
    settings = []
    for each in recorded:
        if each.table != "settings":
            continue
        if again:
            settings.append(each)
        elif each.action == "insert":
            settings.append(journal.RowChange("delete", "settings", each.key, dict(each.new), None))
        else:
            settings.append(journal.RowChange("update", "settings", each.key, dict(each.new), dict(each.old)))
    report, _changes = _convert(conn, summary["root"], summary.get("address", ""), None, forward, settings=settings) if not reasons else (
        {"refused": reasons}, [])
    if report["refused"]:
        raise journal.Refusal(report["refused"])


journal.OWN_UNDO.update({SET % "": _way_back, REMOVE % "": _way_back})
journal.LATER_OWN.update({SET % "": _stands, REMOVE % "": _stands})
