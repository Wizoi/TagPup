"""A library's journal, as the CLI, the pages and the MCP server's `history` use it: what was changed, and undoing a
change (tagpup.store.journal; docs/ARCHITECTURE.md, phase
7.5).

An undo is a dry run unless told to apply, as every bulk operation is: the dry run is
the rehearsal -- the undo and the change again inside a transaction rolled back -- and
says whether that restored every row exactly, or why the undo would be refused. What a
change holds can name people, so its values are shown only when asked (`reveal`): the
library is photographs of real people, many of them minors.

Whether a change may be undone now has one owner: why_not, which asks UNDO_CHECKS -- every kind of change the code
makes, by its operation's name, with what its way back says of itself -- and the journal's own account (status, schema
version, a newer change of the same rows or files, or of the files of its photos: tagpup.store.journal.refusal). The History dialog lists by it, and the
rehearsal and the undo refuse by it before anything is written: nothing in tagpup/ but this module calls the store's undo
(tests/test_every_change_kind_has_an_undo_check.py). A switch or a retiring landing between the rehearsal and the
undo's write is not asked again (owner, 2026-10-23: accepted). A stamp of a library's settings
(tagpup.services.settings.STAMPS) is never undone: it is the library's first settings, and undone the library held
none -- the next read stamped it again; nor is a migration. A change whose undo would put back a face model the library
may not be switched to now is refused by the switch's own check (tagpup.services.settings.undo_check); a retiring of a
model's vectors never (tagpup.services.retire_photo_vectors.vectors_check); nor a retiring of the old detector's
faces, a kind the live journals hold from a command since deleted (RETIRED): undone, it would bring the old model's
faces back; nor a face pass recorded before such a retiring (pass_check).

Who made each change is its actor (tagpup.core.actor; migration 41): the person signed in at the remote door, or this
PC. This PC and the admin see and undo every change; anyone else lists only their own and undoes only their own
(why_not's first question, NOT_YOURS), a change made before accounts or on this PC among those they do not. History
shows each change's actor by the display name the accounts file holds now, a disabled person's too (_names).

A change of photo files (tagpup.services.file_changes) is undone file by file, and its
rows follow: a file that no longer holds what the change left is refused, named, and the
rest are put back. Its rehearsal reads every file and writes none. Undoing one reads and
writes through the caller's `fields` (runtime.fields).

The undo of a set or a removal of a root (ROOTS) rewrites the paths of the library's rows as the change did, so it is
refused, the rehearsal too, while anything of the library runs, as the change itself is
(tagpup.services.roots_location.not_now: `busy()` what the caller's process runs, then the library's job runs and
batches, any process's); an applied one says so (details["roots_changed"]), and the caller lets go of what it kept of
the library's roots (tagpup.web.history_routes).

Every change one person made since a time is undone in one call (undo_by), the way back from a session in the wrong
hands (docs/plans/door-hardening.md, DC2): the same per-change undo for each, newest first, a dry run unless applied,
the admin's and this PC's alone, recorded as a run of the library's jobs.
"""
import datetime
import logging
import re

from tagpup.core import actor, dates, paths
from tagpup.core.result import NotFound, Result, Unavailable
from tagpup.services import (
    accounts,
    baking,
    bulk_edit,
    convert,
    face_batch,
    face_people,
    file_changes,
    job_runs,
    retire_photo_vectors,
    roots_location,
    sync,
    tagging,
    tags_from_faces,
)
from tagpup.services import photos as photo_actions
from tagpup.services import roots as roots_service
from tagpup.services import settings as library_settings
from tagpup.store import accounts as accounts_store
from tagpup.store import db, file_journal, journal, removals, roots_convert

logger = logging.getLogger(__name__)

#: The retiring of the old detector's faces, by its operation's name with the model key: a kind no code makes any more
#: (RETIRED), which a face pass's undo still asks of (pass_check).
RETIRED_FACES = "retire faces (%s)"

#: The new face model's pass over a folder, by its operation's name with the model key: a kind no code makes any more
#: (RETIRED), which the face gate reads the passes by and pass_check matches.
FACE_PASS = "face pass (%s)"

#: Why a person who is not the admin may not undo a change: it is not theirs (why_not).
NOT_YOURS = "only the admin or this PC can undo a change you did not make"
ADMINS_TO_UNDO = "only the admin can undo this kind of change, at this PC or the private address"

#: How many changes History reads at a time while it gathers its lines (lines).
READ_AT_ONCE = 100

#: Why an undo of a face pass's change is refused while a retiring after it stands (pass_check).
PASS_STANDS_IN = "change %d (retire faces) deleted the old faces this pass's new faces stand in for, and is not undone"


def pass_check(conn, change_id, operation, _summary):
    """Why a face pass's change ("face pass (<key>)") is not undone now, or None: a retiring of the old detector's faces
    under the same key recorded after it stands (applied, not undone): PASS_STANDS_IN, naming the newest such. Undone, the
    pass would take the new model's faces and vectors from photos whose old faces are gone, and the retiring is never
    undone (RETIRED). The journal alone allows it -- each wrote other rows than the other did. Live: photo_index's passes
    before change 3247, ridge-track's before 347, harbour_parkrun's before 1225 (2026-10-26). Removed with RETIRED by the
    baseline migration, which drops the journals holding both. The caller's read-only connection."""
    head, tail = FACE_PASS.split("%s")
    key = operation[len(head):len(operation) - len(tail)]
    later = [kept_id for kept_id, _kept in journal.kept_named(conn, RETIRED_FACES % key) if kept_id > change_id]
    return PASS_STANDS_IN % later[-1] if later else None


#: Why an undo of a "rename tag" or "remove tag" change is refused (tree_edit_check).
TREE_EDIT_NOT_UNDONE = ("change %d (%s): the tag tree's edit is not in the journal, so undone it would put the old tag back "
                        "in the photo files and leave the tree as it is: rename or remove the tag again on the Tags page")


def tree_edit_check(_conn, change_id, operation, _summary):
    """Why a change of photo files by a tag rename or removal is never undone: tags._retag moves or deletes the tag's node
    unjournaled after the files, so the journal holds only the files; undone, they would carry a tag the tree no longer
    holds (a person's faces taken off with it, #4229). Always the sentence. Live: 3 such changes offer Undo (ridge-track 1387
    and 1680, photo_index 7103, 2026-12-09). Asked by why_not before an undo writes."""
    return TREE_EDIT_NOT_UNDONE % (change_id, operation)


#: Every kind of change the code makes, by its operation's name -- a format ("face pass (%s)") for a kind named with a
#: key, matched whole -- and what its way back says of itself:
#: - a sentence: never undone, said before the journal's account (a stamp of the settings; a migration's record, which
#:   has no rows to put back); formatted with the change's id and operation (%(change)d, %(operation)s);
#: - check(conn, change_id, operation, summary): asked after the journal's account allows it, on the same read-only
#:   connection, before an undo writes (never inside its write) -- the way forward's own check where there is one (a
#:   switch of face model);
#: - None: the journal's account is the whole.
#: A kind the code makes and this does not name fails tests/test_every_change_kind_has_an_undo_check.py; a name no code
#: makes any more stays while a live journal holds it (RETIRED). A name neither knows (only a test makes one) gets the
#: journal's account alone.
UNDO_CHECKS = {
    # A stamp of the settings, the library's first (settings.STAMPS: the table cannot name one it leaves out).
    **{stamp: library_settings.NOT_UNDONE for stamp in library_settings.STAMPS - library_settings.RETIRED_STAMPS},
    library_settings.CHANGE: library_settings.undo_check,
    "migration %d: %s": "change %(change)d (%(operation)s): a migration is not undone",
    retire_photo_vectors.VECTORS_OPERATION: retire_photo_vectors.vectors_check,
    face_people.UNNAMED: None,
    face_people.ADDED: None,
    face_people.REMOVED: None,
    journal.PERSON_DELETED: None,
    journal.PERSON_MERGED: None,
    tagging.ADD_TO_ALL: None,
    tags_from_faces.OPERATION: None,
    # The index's bake (file_journal.INTERNAL): no operation; listed nowhere, and erased once it finishes (its conflicts of NOTES kept).
    baking.INDEX_OPERATION: "change %(change)d (%(operation)s): a bake the index wrote is not an operation; it is not undone",
    sync.OPERATION: None,
    "save photo": None,
    "apply all suggestions": None,
    "rename tag": tree_edit_check,
    "remove tag": tree_edit_check,
    tagging.CLEAR_DUPLICATES: None,
    "rename after caption": None,
    "smart rename": None,
    "smart rename: original names": None,
    "time shift": None,
    "rotate": None,
    "faces_from_tags": None,
    # A clip's conversion: its original is deleted for good (tagpup.services.convert); the carry into its copy is a
    # write of fields as Save's.
    convert.OPERATION: "change %(change)d (%(operation)s): not undone, the original is deleted",
    convert.CARRIED: None,
    # A Delete (file_journal.INTERNAL): its record lasts only while it is under way, and the photo is in the Bin.
    file_journal.DELETE: ("change %(change)d (%(operation)s): a Delete is not undone; restore the photo from the "
                          "Recycle Bin"),
    # The setting of a root and its removal: their way back is their own (store.journal.OWN_UNDO), checked before it.
    roots_convert.SET: roots_convert.undo_check,
    roots_convert.REMOVE: roots_convert.undo_check,
}
UNDO_CHECKS.update({operation: None for operation in bulk_edit.OPERATIONS.values()})
UNDO_CHECKS.update({operation: None for operation in face_batch.DESCRIPTIONS.values()})

#: How the operation of a change of the library's roots begins (roots_convert.SET, REMOVE): their undo is refused while
#: anything of the library runs (_why_not).
ROOTS = (roots_convert.SET % "", roots_convert.REMOVE % "")

#: Kinds of change no code makes any more, which the live journals hold (counted read-only 2026-10-23: photo_index 3,247
#: changes, ridge-track 341, harbour_parkrun 1,220): what their way back says of itself, as UNDO_CHECKS.
RETIRED = {
    # The one-off that gave a caption shown as the title its XMP Title (deleted, #3671): 3 applied (app_store 34,
    # ridge-track 1966, photo_index 15184, counted 2026-12-03). A save of their title, undone as Save's is.
    "promote captions to titles": None,
    # The one-off that dated undated photos and clips by their folders (deleted, DECISIONS 2026-11-15): 2 applied in
    # photo_index (changes 10630 and 10631, counted 2026-11-15). A save of their Date Taken, undone as Save's is.
    "date undated photos by their folders": None,
    # The retiring of the old detector's faces: 1 applied in each library (photo_index 3247, ridge-track 347,
    # harbour_parkrun 1225, counted 2026-10-25). Never undone: the faces it deleted are the old model's.
    RETIRED_FACES: ("change %(change)d (%(operation)s): the old detector's faces it deleted are not put back: "
                          "restore the snapshot taken before (TagPup CLI: snapshots list, snapshots restore)"),
    # A stamp of the settings read from config.ini: photo_index 1, ridge-track 1.
    **{stamp: library_settings.NOT_UNDONE for stamp in library_settings.RETIRED_STAMPS},
    # The deletion of the old detector's rows (MTCNN's settings and its detection records), from a command since deleted
    # with the model (2026-10-28): 1 applied in each library (photo_index 4871, ridge-track 371, harbour_parkrun 1235,
    # counted read-only 2026-10-28). Never undone: it would put back settings no validation knows any more and records
    # under a detector no library is on (DECISIONS 2026-10-28, THE OLD MODELS ARE DELETED).
    "delete old detector rows (mtcnn)": ("change %(change)d (%(operation)s): the old detector's settings and detection "
                                         "records it deleted are not put back: the old detector and its settings are "
                                         "deleted, and no library is on it"),
    # The maintenance operations deleted with the MCP server's write tools (DECISIONS 2026-10-28, THE MCP SERVER ONLY
    # READS), counted read-only 2026-10-28: a merge of bare person tags into their People paths, photo_index change 1, and
    # a refresh of rows from their files, ridge-track change 2, each applied. Both are listed in History and can never be
    # undone: the libraries are at schema 35 and each change was made at 9 and 10, so `why_not` refuses on the schema
    # version before it reaches this entry. The entries stay for the journal's own account of a change made at the
    # library's current schema (the tests). dedupe_faces was never applied in any library: a name no table knows gets
    # the journal's account alone, which is what it had.
    "merge_duplicate_person_tags": None,
    "refresh_rows": None,
    # The roots' adoption of a folder and repair of a root's address: 1 adopt in each library, 1 repair in harbour_parkrun.
    "roots adopt: %s": None,
    "roots repair-address: %s": None,
    # The new face model's pass over a folder, from a command since deleted: photo_index 2,500 applied, ridge-track 20
    # applied and 1 undone, harbour_parkrun 8 applied (counted 2026-10-27). Undone while a later retiring stands, it would
    # take the new faces from photos whose old faces are gone (pass_check).
    FACE_PASS: pass_check,
    # A folder's bake, from a command since deleted (the index bakes now, baking.INDEX_OPERATION): photo_index 2,845
    # applied and 6 failed, ridge-track 41, harbour_parkrun 16 (counted 2026-10-27). The journal puts back what each file
    # held; the fingerprint rows stay (baking.follower, #1894).
    baking.OPERATION: None,
    # The relink of renamed photos' rows: harbour_parkrun 1.
    "relink_renamed_photos": None,
    # A bulk edit run as a job, before bulk edits were named by their edit: harbour_parkrun 1 each.
    "bulk people (job %d)": None,
    "bulk tags (job %d)": None,
    # The re-derives of rows from their own raw_metadata, one-offs deleted once each had run (#2734): photo_index holds 2
    # "rederive tags and captions" applied and 1 "rederive clip dates" applied, ridge-track and harbour_parkrun none
    # (counted read-only 2026-11-08). The journal's account is the whole: each is undone from History as a change of
    # rows is.
    "rederive tags and captions": None,
    "rederive clip dates": None,
    # The one-off dating of clips by their names, a program since deleted (it ran 2026-11-13: photo_index change 8261,
    # 669 clips written). As a save of clip files is undone from History: the journal puts back what each held.
    "date clips by their names": None,
    # The one-off writing clips' Date Taken into their QuickTime headers, a program since deleted (it ran 2026-11-14:
    # photo_index changes 8891 and 8892, 778 clips written). As a save of clip files is undone from History: the journal
    # puts back what each held.
    "date clip headers": None,
    # The one-off that stripped the stored rows of the keys a read no longer records, a program since deleted (it ran
    # 2026-11-29: photo_index changes 15084-15114, ridge-track 1963-1964, harbour_parkrun 1250, dance_school 92;
    # 8,807 / 2,169 / 1,305 / 1,284 rows written). A change of photo rows' raw_metadata alone, no file: the journal's
    # account is the whole, undone from History as a change of rows is.
    "strip bare keys": None,
}
UNDO_CHECKS.update(RETIRED)

#: The kinds of UNDO_CHECKS only the admin may make: by a route tagpup.web.auth.NEEDS gives the admin alone, by one of
#: this PC's alone (security.THIS_PC_ONLY), or by the CLI, a script or a migration. Their undo asks the rank their making
#: did: anyone who does not sees_all() is refused it (ADMINS_TO_UNDO, why_not), their own change included -- the admin
#: capped at the public door, whom a change made at this PC is the own of (tagpup.web.auth.acting). Every other kind
#: is one a contributor's route makes (tests/test_every_change_kind_has_an_undo_check.py names each); a kind no
#: table names (kind_of None: only a test makes one) is refused as these are.
ADMIN_ONLY = frozenset({
    *library_settings.STAMPS, library_settings.CHANGE, "migration %d: %s", retire_photo_vectors.VECTORS_OPERATION,
    journal.PERSON_DELETED, journal.PERSON_MERGED, tags_from_faces.OPERATION, baking.INDEX_OPERATION,
    sync.OPERATION, "rename tag", "remove tag", tagging.CLEAR_DUPLICATES, "smart rename",
    "smart rename: original names", "faces_from_tags", convert.OPERATION, convert.CARRIED, file_journal.DELETE,
    roots_convert.SET, roots_convert.REMOVE, bulk_edit.OPERATIONS["delete"], bulk_edit.OPERATIONS["shift"],
    # Every retired kind was a command's or a script's, but the bulk edits run as a job, a contributor's kind.
    *(set(RETIRED) - {"bulk people (job %d)", "bulk tags (job %d)"}),
})


def _pattern(name):
    """The regular expression an UNDO_CHECKS key matches an operation by: the key whole, a %s any text, a %d digits."""
    return re.compile("".join(".+" if part == "%s" else r"\d+" if part == "%d" else re.escape(part)
                              for part in re.split(r"(%[sd])", name)) + r"\Z", re.S)


_PATTERNED = [(_pattern(name), name) for name in UNDO_CHECKS if "%" in name]


def kind_of(operation):
    """The UNDO_CHECKS key a change made as `operation` is of: the name whole, else the format it matches ("migration
    37: ..." is of "migration %d: %s"); None for a name the table does not hold (only a test makes one)."""
    if operation in UNDO_CHECKS and "%" not in operation:
        return operation
    for pattern, name in _PATTERNED:
        if pattern.match(operation):
            return name
    return None


def undo_rule(operation):
    """What UNDO_CHECKS says of the way back of a change made as `operation`: a sentence, a check, or None (also for a
    name it does not hold)."""
    kind = kind_of(operation)
    return None if kind is None else UNDO_CHECKS[kind]


#: A change a refusal names as "change 7 (operation)": another person's is not named to one who sees only their own.
_NAMED_CHANGE = re.compile(r"change (\d+) \(")
ANOTHERS_WRITE = "a later change by someone else wrote the same photos; the admin can undo it"


def why_not(conn, change_id):
    """Why change `change_id` cannot be undone now, or None when it may be tried: THE one account (#1805), in order -- a
    change this actor did not make, asked by anyone but the admin and this PC (NOT_YOURS: tagpup.core.actor); a kind
    only the admin makes, asked by them too (ADMIN_ONLY, ADMINS_TO_UNDO); then _account's. The caller's connection.
    Reads only."""
    if not actor.sees_all():
        if journal.actor_of(conn, change_id) != actor.login():
            return NOT_YOURS
        described = journal.described(conn, change_id)
        if described is not None and kind_of(described[0]) in ADMIN_ONLY | {None}:
            return ADMINS_TO_UNDO
    why = _account(conn, change_id)
    if why and not actor.sees_all():
        for other in {int(found) for found in _NAMED_CHANGE.findall(why)} - {change_id}:
            if journal.actor_of(conn, other) != actor.login():
                return ANOTHERS_WRITE
    return why


def _account(conn, change_id):
    """why_not for whoever asks: a kind never undone (UNDO_CHECKS' sentence), the journal's (tagpup.store.journal.refusal: no such change, its status, its
    schema version, a newer change of the same rows or files, or of its photos' files), then the kind's own check (UNDO_CHECKS). The caller's
    connection. Reads only."""
    described = journal.described(conn, change_id)
    if described is None:
        return "there is no change %d" % change_id
    operation, summary = described
    rule = undo_rule(operation)
    if isinstance(rule, str):
        return rule % {"change": change_id, "operation": operation}
    reasons = journal.refusal(conn, change_id)
    if reasons:
        return "; ".join(reasons)
    return rule(conn, change_id, operation, summary) if rule is not None else None


def history(library, change_id=None, reveal=False, limit=20):
    """The library's changes, newest first, up to `limit`; or change `change_id` alone,
    with the keys of every row it wrote, and with `reveal` each column's values before
    and after (a BLOB by its size). NotFound for a change the library has not."""
    entries = journal.history(library.path, limit=limit, change_id=change_id, values=reveal)
    reasons = refusals(library, entries)
    for entry in entries:
        entry["why_not"] = reasons[entry["id"]]
    if not reveal:
        for entry in entries:
            entry["summary"] = _without_folder(entry["summary"])
    if change_id is not None and not entries:
        raise NotFound("There is no change %d in the library %s." % (change_id, library.name))
    return {"changes": entries}


def _without_folder(summary):
    """A summary without its folder: a folder is a path, and paths can name people (kept for `reveal` only)."""
    return {key: value for key, value in summary.items() if key != "folder"}


def lines(library, limit=20, accounts=None, by=None, kind=None, since=None, until=None, folder=None):
    """The library's history as the History dialog lists it: up to `limit` lines, newest first, each one change (an entry
    of history's, with its why_not, without its folder) -- or the changes of one action of one maker's written in chunks,
    each holding one token in its summary (journal.GROUP: a page's bulk tag write, tagging.change_each), all of them,
    however far back, as ONE line (_group_line). A line is its token AND its maker (_line_key, the actor, None for none):
    the token is whatever the request sent, so the same token from two people is two lines, each under its own maker and
    undone by its own members; a token on one change alone is that change's own line; two groups written at once are two
    lines, by their tokens, never by being next to each other. Anyone but the admin and this PC
    is listed only their own changes; the admin and this PC, the changes of the login `by` alone when it is given
    (Usage's "Their changes in History"), and the answer's `by` says whose, {login, name} (None when everyone's). Each
    entry says who made it, `actor` the display name the home's accounts file `accounts` holds (_names) or None (this
    PC), and an undone one who undid it, `undone_by` (_undone_by: a display name, actor.THIS_PC_NAME, or UNDONE_UNKNOWN).

    History's filters (Audit: docs/plans/usage-statistics-and-edit-audit.md, cut 3), each None for all: `kind`, the
    changes of one kind (kind_of: "migration %d: %s" is one); `since` and `until`, dates ("2026-12-12", this PC's
    days, as changes record their times), the changes made from the first through the last; `folder`, the changes that
    touched a photo under it, now or when it was made (tagpup.store.journal._under_folder), as typed (folders_named: a
    full path, a folder's name or its path under a root, any folder of the library it names). A group found by the filters
    is listed with EVERY change of its token, newer and older, whatever the filters say: it is one action, listed and
    undone whole (a chunk under a folder, the rest under another, is not undone half). The answer's `kinds` are what the person's changes
    hold, [{kind, label}], and `people`, for the admin and this PC alone, who made any, [{login, name}]; `folders`,
    how many of the library's folders `folder` named (None when not asked; 0: the page says no folder is that)."""
    entries, before = [], None
    asked = by if actor.sees_all() and by else None
    by = asked if actor.sees_all() else actor.login()
    made = journal.made(library.path, by=None if actor.sees_all() else by)
    kinds_made = {operation: kind_of(operation) or operation for operation, _ in made}
    named = folders_named(library, folder) if folder else None
    filters = {"since": _day(since), "until": _day(until, after=True),
               "operations": None if kind is None else [made_as for made_as, its in kinds_made.items() if its == kind],
               "among": None if named is None else journal.changes_under(library.path, named) if named else []}
    while True:
        batch = journal.history(library.path, limit=READ_AT_ONCE, before=before, actors=True, by=by, **filters)
        entries += batch
        if len(batch) < READ_AT_ONCE or len(_by_line(entries)) >= limit:
            break
        before = batch[-1]["id"]
    kept = dict(list(_by_line(entries).items())[:limit])
    groups = [key for key in kept if key[0] == journal.GROUP]
    if groups:
        # Every change of a group listed, newest first: past what was read, and those the filters left out -- its own
        # maker's alone: a change of the token by anyone else is in that maker's line, or in none listed.
        for key in groups:
            kept[key] = []
        for member in journal.history(library.path, groups=sorted({token for _, token, _ in groups}), actors=True, by=by):
            key = _line_key(member)
            if key in kept:
                kept[key].append(member)
    members = [entry for line in kept.values() for entry in line]
    reasons = refusals(library, members)
    makers = {login for _, login in made} - {None} if actor.sees_all() else set()
    undoers = {entry["undone_by"] for entry in members} - {None, file_journal.UNDONE_HERE}
    names = _names(accounts, ({entry["actor"] for entry in members} | {asked} | makers | undoers) - {None})
    for entry in members:
        entry["why_not"] = reasons[entry["id"]]
        entry["summary"] = _without_folder(entry["summary"])
        entry["actor"] = names.get(entry["actor"], entry["actor"])
        entry["undone_by"] = _undone_by(entry, names)
    kinds = sorted(set(kinds_made.values()))
    return {"changes": [_group_line(line) if len(line) > 1 else {**line[0], "latest": line[0]["created"]}
                        for line in kept.values()],
            "by": None if asked is None else {"login": asked, "name": names.get(asked, asked)},
            "kinds": [{"kind": each, "label": re.sub(r"%[sd]", "...", each)} for each in kinds],
            "people": sorted(({"login": login, "name": names.get(login, login)} for login in makers),
                             key=lambda person: person["name"].casefold()),
            "folders": None if named is None else len(named)}


#: The most days `days` may name (a date past it is no date).
MOST_DAYS = 36500


def since_days(days):
    """The date ("2026-12-12") `days=n` starts at: today and the n-1 days before, by this PC's clock, as the journal records
    its times, 1 to MOST_DAYS: the one rule of History's `days` (the library's, and the admin's over every library).
    ValueError for a text that is not a number, or a number outside that."""
    days = int(days)
    if not 1 <= days <= MOST_DAYS:
        raise ValueError(days)
    return (datetime.date.today() - datetime.timedelta(days=days - 1)).isoformat()


def folders_named(library, typed):
    """The library's folders (services.photos.indexed_folders: each holding photos, and each above them) that `typed`
    names, as History's folder box takes it: a full path is that folder, spelled by the first place of its root
    (roots.canonical), held or not (a folder renamed since keeps its old changes under its old name); anything else --
    a folder's name, or its path under a root ("Kite day", "2024/Kite day") -- every folder the library holds whose
    path ends in those names, whole names, compared as paths.key compares (without case where the file system is).
    [] when it names none: the page says so, not "no changes". paths.RootsError, with the roots sentence, when this machine
    does not place the library's roots: History is let through the roots gate (roots_gate.LET_THROUGH) to list and undo,
    and a folder is a path it cannot spell then."""
    said = roots_service.problem(library)
    if said:
        raise paths.RootsError(said)
    if paths.is_native_absolute(typed):
        return [roots_service.canonical(library, typed)]
    return photo_actions.held_folders_ending(library, typed)


def _day(day, after=False):
    """A date ("2026-12-12") as the recorded time its day starts at (tagpup.core.dates.RECORDED), or the next day's
    (`after`: changes before it); None for None. ValueError for a text that is not a date."""
    if day is None:
        return None
    start = datetime.date.fromisoformat(day) + datetime.timedelta(days=1 if after else 0)
    return start.strftime("%Y-%m-%d 00:00:00")


def last_change(library, photo_id, accounts=None):
    """Who last changed photo `photo_id`, and when: {by, when} of the newest applied change that touched it
    (tagpup.store.journal.last_change), `by` the display name the accounts file holds now (_names). None when that
    change has no actor (this PC, a sync, every change before migration 41: no older name is said in its place, which
    would name someone who was not last), or none touched it. Anyone but the admin
    and this PC is told of their own newest change alone, asked of the journal by their login: the answer depends on
    nothing anyone else did, so it says nothing of it."""
    found = journal.last_change(library.path, photo_id, by=None if actor.sees_all() else actor.login())
    if found is None:
        return None
    login, applied = found
    if login is None:
        return None
    return {"by": _names(accounts, {login}).get(login, login), "when": applied}


def _names(path, logins):
    """{login: display name} of the people who made changes, read from the home's accounts file now: a rename shows at
    once, a disabled person's name still shows. A login the file no longer holds, or a file that cannot be read (taken
    away, locked), shows as the login itself: History is this PC's whether or not anyone signs in."""
    if not logins or path is None:
        return {}
    try:
        found = accounts_store.read(path, lambda cursor: {
            login: accounts_store.person(cursor, login=login) for login in logins})
    except Unavailable:
        return {}
    return {login: row["display_name"] for login, row in found.items() if row is not None}


#: Who undid a change whose undo recorded no one: undone before migration 43, or by the code before it.
UNDONE_UNKNOWN = "someone not recorded"


def _undone_by(entry, names):
    """Who undid the change of the History entry `entry`, in words: the display name of the login `names` holds (else the
    login), actor.THIS_PC_NAME for this PC (file_journal.UNDONE_HERE), UNDONE_UNKNOWN for an undo that recorded no one,
    never a guess; None for a change not undone."""
    if entry["status"] != "undone":
        return None
    undid = entry["undone_by"]
    if undid is None:
        return UNDONE_UNKNOWN
    return actor.THIS_PC_NAME if undid == file_journal.UNDONE_HERE else names.get(undid, undid)


def _by_line(entries):
    """{key: its entries, newest first} of `entries` (newest first, each with its `actor`), in the order of each line's
    newest, keyed by _line_key."""
    found = {}
    for entry in entries:
        found.setdefault(_line_key(entry), []).append(entry)
    return found


def _line_key(entry):
    """The one key of the History line `entry` (an entry with its `actor`) is in, which the list groups by and the group's
    refill fills by: a change of a group (journal.GROUP in its summary) under (GROUP, its token, who made it -- a login, or
    None for this PC and every change before migration 41), any other under ("change", its id). The token alone never
    joins two makers' changes: it is whatever the request sent (POST /api/photos/write `group`)."""
    token = entry["summary"].get(journal.GROUP)
    return (journal.GROUP, token, entry["actor"]) if token else ("change", entry["id"])


def _group_line(members):
    """One line of History for the changes of one group by one maker (`members`, newest first, each with its why_not, all
    of one _line_key: its `actor` is theirs): what is left of
    it -- the changes not undone, or all of them once every one is -- its photos (the photo files WRITTEN, the sum of its
    files, not the photos a chunk planned: a photo skipped is not counted), rows and files summed, `writes` how many
    changes, and `members` those not undone, {"id", "why_not"} newest first, which the dialog's Undo posts one at a time
    through the one per-change undo (a newer write of a file is undone before an older one: journal.refusal). Undoable
    while one of them is; else why not, as its newest says. `created` is the oldest's shown; `latest` when the newest of
    all of them was made, undone or not, which is where the admin's list places the line (activity.changes, over the libraries); lines gives every line its own."""
    left = [entry for entry in members if entry["status"] != "undone"]
    shown = left or members
    newest = shown[0]
    token = newest["summary"][journal.GROUP]
    files = _summed(entry["files"] for entry in shown)
    return {**newest, "created": shown[-1]["created"], "latest": members[0]["created"],
            "summary": {journal.GROUP: token, "photos": sum(files.values())},
            "rows": _summed(entry["rows"] for entry in shown), "files": files,
            "why_not": None if any(entry["why_not"] is None for entry in left) else newest["why_not"],
            "group": token, "writes": len(shown),
            "members": [{"id": entry["id"], "why_not": entry["why_not"]} for entry in left]}


def _summed(counts):
    """The counts of `counts` ({key: count, or counts of their own}: rows by table and action, files by state) added up."""
    total = {}
    for each in counts:
        for key, value in each.items():
            total[key] = _summed([total.get(key, {}), value]) if isinstance(value, dict) else total.get(key, 0) + value
    return total


def _why_not(library, change_id, busy=None, anyone=False):
    """why_not, on a read-only connection of `library`'s own (`anyone`: _account's, asked by whoever); then, for a change
    of the library's roots (ROOTS), the refusal of a change of its roots while anything of it runs (roots_location.not_now,
    `busy()` the caller's process): (why, whether it is a change of the roots)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        why = (_account if anyone else why_not)(conn, change_id)
        described = journal.described(conn, change_id)
    finally:
        conn.close()
    of_roots = described is not None and described[0].startswith(ROOTS)
    if why is None and of_roots:
        why = roots_location.not_now(library, busy=busy)
    return why, of_roots


def undo_rows(library, change_id):
    """Undo change `change_id`'s rows at once, with no rehearsal: what face_people.undo_unnaming does to name a removal's
    faces again. Refusal (tagpup.store.journal.Refusal), nothing written, when why_not says so, or the journal does in its
    write -- whoever made the unnaming: it follows an undo the actor was let make. Returns what it wrote
    (tagpup.store.journal.Undone)."""
    why, _of_roots = _why_not(library, change_id, anyone=True)
    if why:
        raise journal.Refusal([why])
    return journal.undo(library.path, change_id)


def refusals(library, entries):
    """{id: why it cannot be undone now, or None} of each of `entries`, entries of
    `library`'s history ({"id", ...}): what the History dialog shows instead of an Undo
    button, why_not of each on one read-only connection -- the account the rehearsal
    and the undo refuse by, so a change offered is one they do not refuse out of hand."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return {entry["id"]: why_not(conn, entry["id"]) for entry in entries}
    finally:
        conn.close()


def rehearse(library, change_id, fields=None, busy=None):
    """Undo change `change_id` and apply it again inside a transaction rolled back. A
    Result: `attempted` is the rows the undo would write; details["rehearsal"] says
    whether the round trip restored every row exactly. Refused, before a row is read,
    when why_not says so, and a change of the library's roots while anything of it runs (`busy()`: the caller's process;
    _why_not). A change of photo files is rehearsed by reading them (file_changes.rehearse_undo)."""
    if file_changes.writes_files(library, change_id):
        return file_changes.rehearse_undo(library, change_id, fields, why_not)
    result = Result(details={"dry_run": True, "change": change_id})
    why, of_roots = _why_not(library, change_id, busy)
    if of_roots:
        result.details["roots_changed"] = False
    if why:
        result.refuse(why)
        return result
    rehearsal = journal.rehearse_undo(library.path, change_id)
    result.details["rehearsal"] = rehearsal.as_dict()
    if rehearsal.refused:
        result.refuse(rehearsal.refused)
    result.attempted = rehearsal.rows
    return result


def undo(library, change_id, apply=False, fields=None, busy=None):
    """Undo change `change_id`: a rehearsal unless `apply`. Applied, a Result whose
    `changed` is the rows the undo wrote back; refused, naming the rows, the newer change
    or the schema in the way, with nothing written -- and when the rehearsal, which runs
    first, finds the round trip does not restore every row exactly, and for a change of the library's roots while
    anything of it runs (`busy()`: what the caller's process runs; rehearse). An applied undo of a change of the roots
    says details["roots_changed"] True. A change of photo
    files puts back every file still holding what it left, `changed` counting them, and
    names the rest in its errors, the faces following the files put back (file_changes.undo)."""
    if file_changes.writes_files(library, change_id):
        return file_changes.undo(library, change_id, fields, why_not, apply=apply)
    rehearsal = rehearse(library, change_id, busy=busy)
    if not apply or rehearsal.refused:
        return rehearsal
    rehearsed = rehearsal.details["rehearsal"]
    if not rehearsed["exact"]:
        rehearsal.details["dry_run"] = False
        rehearsal.refuse("Nothing was written: undoing it and applying it again did not restore every row"
                         " exactly: %s" % "; ".join(rehearsed["differences"]))
        return rehearsal
    result = Result(attempted=rehearsal.attempted, details={"dry_run": False, "change": change_id})
    try:
        undone = journal.undo(library.path, change_id)
    except journal.Refusal as e:
        result.refuse("Nothing was written: %s" % e)
        return result
    result.changed = undone.rows
    if "roots_changed" in rehearsal.details:
        result.details["roots_changed"] = True
    if not undone.settled:
        result.fail("the people and dates of the photos it touched",
                    "not rebuilt yet; they are, the next time the library is opened")
    return result


#: The job an undo of one person's changes since a time is a run of (undo_by): its row on the Activity page, counts
#: only, never a login; one run at a time in a library.
UNDO_BY = "undo by person"

#: Why undo_by is refused: asked by anyone but the admin and this PC; while a run of it holds the library; a run that
#: could not be begun (the claim's why: the library being written, or behind this version's schema).
ADMINS_TO_UNDO_BY = "only the admin can undo a person's changes, at this PC or the private address"
UNDO_BY_RUNNING = "an undo of a person's changes is under way in this library: let it finish, then ask again"
UNDO_BY_NOT_BEGUN = "the undo could not be begun (%s): nothing was undone; ask again"
#: Why undo_by is refused for a login the journal of the library holds no change by, ever, and no account signs in as
#: (a misspelling): the login as kept (accounts.login_as_kept), the library's name.
NO_SUCH_LOGIN = ("no account signs in as %s, and no change of %s was ever made by that login: nothing to undo. History "
                 "names who made each change")

#: What a run of undo_by stopped part-way (Ctrl+C, a hand-over) says as its run's failure.
UNDO_BY_STOPPED = "stopped before its end: the changes it undid stay undone, and the same undo again undoes the rest"

#: The note of a run of undo_by that ended: how many it undid and refused.
UNDID = "undid %d, refused %d"

#: What undo_by says of a change it undid but for some of its photo files, which the per-change undo left as they were
#: (each named, with why: a file changed since by something else): how many, then each.
PART_LEFT = "%d of its photo file(s) left as they were: %s"

#: What undo_by says of each change: undone by this run, undone before it (an earlier run, a History Undo), refused,
#: and in a dry run one it would undo.
UNDONE, UNDONE_BEFORE, REFUSED, WOULD_UNDO = "undone", "undone before", "refused", "would undo"

#: What undo_by says of each change the login undid since the time (migration 43): put back by this run, put back before
#: it (an earlier run), refused, and in a dry run one it would put back; and of a change the login made since the time
#: and undid, which it leaves undone: undo --by wants it undone.
PUT_BACK, PUT_BACK_BEFORE, WOULD_PUT_BACK = "put back", "put back before", "would put back"
UNDONE_BY_THEM = "undone by them"

#: Added to UNDID when the run had changes to put back: how many it put back and refused.
PUT_BACK_NOTE = "; put back %d, refused %d"

#: Why undo --by does not put back a change of a kind going forward by a rule of its own, which UNDO_CHECKS holds a
#: check of its way back for (the roots, the settings, a face model's pass): its rows given again would pass over it.
OWN_RULE_NOT_PUT_BACK = ("change %d (%s) goes forward by a rule of its own: make it again where it is made, not by "
                         "undo --by")
#: What undo_by says of a change it undid that is put back in part: how many of its photo files are not put back yet.
NOT_ALL_PUT_BACK = "%d of its photo file(s) not put back yet"

#: A refusal that undoing the newer change it names does not lift: a later write of the photo's file, which counts
#: undone or not (tagpup.store.journal._files_since).
_STAYS = _pattern(re.sub(r"%\((\w+)\)([sd])", r"%\2", journal.FILE_WRITTEN_SINCE))


def moment(text):
    """A time as the journal records a change's (tagpup.core.dates.RECORDED), from `text` as a person types it: a date
    ("2026-12-30", its start) or a date and time ("2026-12-30 14:05"), by this PC's clock, as changes record theirs; one
    with its zone ("2026-12-30T14:05Z", an instant as the accounts file spells it: dates.INSTANT) read on this PC's clock.
    ValueError for a text that is neither."""
    found = datetime.datetime.fromisoformat(text.strip())
    if found.tzinfo is not None:
        found = found.astimezone().replace(tzinfo=None)
    return found.strftime(dates.RECORDED)


def put_back(library, change_id, apply=False, fields=None, done=frozenset()):
    """Put back undone change `change_id` (undo --by, owner 2026-12-31: "Record + redo"): a NEW change of the same
    operation, made by whoever runs it, its summary naming the change it puts back (store.journal.PUT_BACK), so that it is
    undone in turn by its kind's own check. Its rows given again what the change gave them (store.journal.put_back_edits,
    applied as any change: refused, nothing written, where a row moved on since the undo, named); its photo files written
    again, but those `done` names (paths.key: put back already), file_changes.put_back: a file changed since is left as it
    is and named. A kind going forward by a rule of its own (a check in UNDO_CHECKS: the roots, the settings) is refused
    in one sentence (OWN_RULE_NOT_PUT_BACK). A dry run unless `apply`. A Result."""
    change = file_journal.change(library.path, change_id)
    if change is not None and callable(undo_rule(change.operation)):
        return Result.refusing(OWN_RULE_NOT_PUT_BACK % (change_id, change.operation))
    if file_changes.writes_files(library, change_id):
        return file_changes.put_back(library, change_id, fields, apply=apply, done=done)
    result = Result(details={"dry_run": not apply, "change": change_id})
    try:
        operation, edits = journal.put_back_edits(library.path, change_id)
        if not apply:
            rehearsal = journal.rehearse(library.path, operation, edits)
            result.attempted = rehearsal.rows
            if rehearsal.refused:
                result.refuse(rehearsal.refused)
            return result
        applied = journal.apply(library.path, operation, edits, summary={journal.PUT_BACK: change_id})
    except journal.Refusal as e:
        return Result.refusing(str(e))
    result.attempted = result.changed = applied.rows
    result.details["put_back_as"] = applied.change_id
    return result


def undo_by(library, login, since, apply=False, fields=None, busy=None):
    """Undo every change the person `login` made in `library` from `since` on (a recorded time: moment), newest first,
    each through the one per-change undo (`undo`, with `fields` and `busy` as it takes them), in its own transaction:
    never another person's change, since the journal lists `login`'s alone (_made_since). `login` as typed is read as
    sign-in reads it (accounts.login_as_kept: "Tern" is tern), and one the journal holds no change by, ever, that no
    account signs in as either, is refused (NO_SUCH_LOGIN): a misspelling is never told there is nothing since. A person
    the accounts no longer hold is found by the changes alone. The admin's and this PC's alone (ADMINS_TO_UNDO_BY). A
    change the undo refuses, or that raises, is named by id with its reason and the loop goes on: a newer change of the
    same rows or files by someone else (the admin's later edit) refuses the one it follows, and stays.

    A dry run unless `apply`: each change not undone already, WOULD_UNDO or REFUSED by why_not's reason (and, for a
    change of the library's roots, roots_location.not_now's, as the undo asks it) as it holds once the newer ones it
    would undo are undone (_holding); nothing written, no run recorded. Its photo files are read when each is undone, not
    before: a file changed since by something else is left as it is and named then (PART_LEFT). Applied, a run of UNDO_BY
    (tagpup.services.job_runs.run): one at a time in the library, a second refused (UNDO_BY_RUNNING); its counts and
    note on the Activity page. Interrupted part-way (Ctrl+C, a hand-over, a crash), each change is as one undo leaves
    it, and the same call again resumes: it reads the person's changes again and tries only those not undone, so none
    is undone twice.

    Beside them, every change `login` undid from `since` on, whenever made (_undid_since: migration 43), newest undo first,
    but one they made since then (it stays undone, said UNDONE_BY_THEM): a stolen session's undos. Each is put back
    (put_back, a new change of whoever runs this) after the undos, refused and named where a row or a photo file moved
    on since. What is put back is asked per photo file (store.journal.put_back_by, _left): a change is PUT_BACK only once
    every file its undo put back is written again or holds what the change gave it already (the edit made again by hand:
    file_changes.put_back's held_already, never written), PUT_BACK_BEFORE when it was before the run, and REFUSED while
    any is left (a file changed since, one that could not be written, the rest of a run stopped part way), so the same
    call again tries the files left and writes none twice. A change that rides with another listed (a put back of it, the
    unnaming of the faces its files took a person off: removals.FILES_CHANGE) is not listed: putting back the change it
    rides with makes it again (the faces follow the files written, file_changes.put_back). details["undid"] says each, {id, operation, created, undone, status, why}, status
    one of PUT_BACK, PUT_BACK_BEFORE, REFUSED or WOULD_PUT_BACK, and ["put_back"], ["put_back_before"],
    ["would_put_back"] and ["refused_put_back"] how many.

    What it says is read back from the journal after the last undo, never what was attempted: details["changes"], newest
    first, {id, operation, created, status, why}, status one of UNDONE, UNDONE_BEFORE, REFUSED (why: the undo's
    refusal, or what it raised) or WOULD_UNDO; details["undone"], ["refused"], ["undone_before"] and ["would_undo"] how
    many; `changed` the changes this run undid, `attempted` those it tried (or would), a refused one among `skipped`;
    details["login"] the login as kept."""
    if not actor.sees_all():
        return Result.refusing(ADMINS_TO_UNDO_BY)
    login = accounts.login_as_kept(login)
    listed = _made_since(library, login, since)
    undid = _undid_since(library, login, since, {entry["id"] for entry in listed})
    if not listed and not undid and not _anyone(library, login):
        return Result.refusing(NO_SUCH_LOGIN % (login, library.name))
    result = Result(details={"dry_run": not apply, "login": login})
    if not apply:
        return _counted(result, _would_undo(library, listed, busy, login),
                        _would_put_back(library, undid, fields, login))
    with job_runs.run(library, UNDO_BY, library.name, stopped=UNDO_BY_STOPPED) as run:
        if not run:
            return Result.refusing(UNDO_BY_RUNNING if run.why == "running" else UNDO_BY_NOT_BEGUN % run.why)
        whys = {}
        for entry in listed:
            if entry["status"] == "undone":
                continue
            try:
                done = undo(library, entry["id"], apply=True, fields=fields, busy=busy)
            except Exception as e:
                logger.error("Undoing change %d of %s, among a person's, stopped: %s", entry["id"], library.name, e,
                             exc_info=True)
                whys[entry["id"]] = "%s: %s" % (type(e).__name__, e)
                continue
            if done.refused:
                whys[entry["id"]] = done.refused
            elif done.errors:
                whys[entry["id"]] = PART_LEFT % (len(done.errors), "; ".join("%s: %s" % each for each in done.errors))
        put = journal.put_back_by(library.path, [entry["id"] for entry in undid], login)
        before = _left(library, undid, put)
        lefts, dones = {}, {}
        for entry in undid:
            if not before[entry["id"]]:
                continue
            try:
                done = put_back(library, entry["id"], apply=True, fields=fields, done=put.get(entry["id"], frozenset()))
            except Exception as e:
                logger.error("Putting back change %d of %s, among a person's undos, stopped: %s", entry["id"],
                             library.name, e, exc_info=True)
                lefts[entry["id"]] = "%s: %s" % (type(e).__name__, e)
                continue
            dones[entry["id"]] = done
            if done.refused:
                lefts[entry["id"]] = done.refused
            elif done.errors:
                lefts[entry["id"]] = PART_LEFT % (len(done.errors), "; ".join("%s: %s" % each for each in done.errors))
        _counted(result, _read_back(library, listed, whys, login), _put_back_read(library, undid, lefts, before, login, dones))
        note = UNDID % (result.details["undone"], result.details["refused"])
        if undid:
            note += PUT_BACK_NOTE % (result.details["put_back"], result.details["refused_put_back"])
        run.ends(result=result, note=note)
    return result


def _undid_since(library, login, since, made):
    """Every change `login` undid in `library` from the recorded time `since` on and that is undone still, whenever it was
    made, but those among `made` (ids: theirs since then, which stay undone), newest undo first: entries of
    tagpup.store.journal.history (`undid`), read READ_AT_ONCE at a time; but one that rides with another listed (_rides)."""
    entries, before = [], None
    while True:
        batch = journal.history(library.path, limit=READ_AT_ONCE, before=before, undid=(login, since))
        entries += batch
        if len(batch) < READ_AT_ONCE:
            break
        before = batch[-1]["id"]
    ids = {entry["id"] for entry in entries}
    return sorted((entry for entry in entries if entry["id"] not in made and _rides(entry) not in ids),
                  key=lambda entry: (entry["undone"], entry["id"]), reverse=True)


def _rides(entry):
    """The id of the change the History entry `entry` rides with, or None: the change a put back puts back
    (journal.PUT_BACK), one undone by the same person is that change to put back again; the change of photo files an
    unnaming of faces follows (removals.FILES_CHANGE), which its put back unnames again (live: 14 unnamings that follow a
    change of photo files, the second library 8, photo_index 6, counted read-only 2026-12-31)."""
    summary = entry["summary"]
    if journal.PUT_BACK in summary:
        return summary[journal.PUT_BACK]
    return summary.get(removals.FILES_CHANGE) if entry["operation"] == face_people.UNNAMED else None


def _left(library, undid, put):
    """{change id: how much of it is left to put back} of `undid`, `put` store.journal.put_back_by's answer: a change of
    photo files, its files its undo put back that no put back wrote again; any other, 1 until a change puts it back."""
    left = {}
    for entry in undid:
        keys = {paths.key(row.path) for row in file_journal.files_of(library.path, entry["id"]) if row.state == "undone"}
        done = put.get(entry["id"])
        left[entry["id"]] = len(keys - (done or set())) if keys else int(done is None)
    return left


def _put_said(entry, status, why=None):
    return {**_said(entry, status, why), "undone": entry["undone"]}


def _would_put_back(library, undid, fields, login):
    """undo_by's dry run of the changes it would put back, `undid` (newest undo first): each put back already, every file
    of it written again or holding what the change gave it (PUT_BACK_BEFORE), else what put_back's dry run says of what
    is left of it as the library holds now, nothing written."""
    put = journal.put_back_by(library.path, [entry["id"] for entry in undid], login)
    left = _left(library, undid, put)
    said = []
    for entry in undid:
        if not left[entry["id"]]:
            said.append(_put_said(entry, PUT_BACK_BEFORE))
            continue
        found = put_back(library, entry["id"], fields=fields, done=put.get(entry["id"], frozenset()))
        if not found.refused and not found.errors and found.details.get("held_already", 0) >= left[entry["id"]]:
            said.append(_put_said(entry, PUT_BACK_BEFORE))
            continue
        why = found.refused or (PART_LEFT % (len(found.errors), "; ".join("%s: %s" % each for each in found.errors))
                                if found.errors else None)
        said.append(_put_said(entry, REFUSED if found.refused else WOULD_PUT_BACK, why))
    return said


def _put_back_read(library, undid, lefts, before, login, dones):
    """undo_by's report of `undid` read from the journal again now (_left), less the files each put back of this run
    (`dones`, by id) found holding what the change gave them already: PUT_BACK by this run (every file of it put back
    again), PUT_BACK_BEFORE it (nothing left in `before`, read before the run, or nothing written and nothing left), else
    REFUSED with `lefts`' reason (by id), or how many of its files are left (NOT_ALL_PUT_BACK)."""
    now = _left(library, undid, journal.put_back_by(library.path, [entry["id"] for entry in undid], login))
    said = []
    for entry in undid:
        done = dones.get(entry["id"])
        if done is not None:
            now[entry["id"]] -= done.details.get("held_already", 0)
        if not before[entry["id"]] or (not now[entry["id"]] and done is not None and not done.changed):
            said.append(_put_said(entry, PUT_BACK_BEFORE))
        elif not now[entry["id"]]:
            said.append(_put_said(entry, PUT_BACK))
        else:
            said.append(_put_said(entry, REFUSED, lefts.get(entry["id"]) or NOT_ALL_PUT_BACK % now[entry["id"]]))
    return said


def _made_since(library, login, since):
    """Every change `login` made in `library` from the recorded time `since` on, newest first: entries of
    tagpup.store.journal.history (`by`, `since`), read READ_AT_ONCE at a time."""
    entries, before = [], None
    while True:
        batch = journal.history(library.path, limit=READ_AT_ONCE, before=before, by=login, since=since)
        entries += batch
        if len(batch) < READ_AT_ONCE:
            return entries
        before = batch[-1]["id"]


def _anyone(library, login):
    """Is `login` someone: a maker of any change of `library`'s journal, or a person the home's accounts file holds
    (_names; one not made yet, or that cannot be read, holds no one)?"""
    if journal.history(library.path, limit=1, by=login):
        return True
    held = accounts.file_in(library.folder)
    return accounts.is_there(held) and bool(_names(held, {login}))


def _before(entry, login):
    """What undo_by says of a change of `login`'s undone before it ran: UNDONE_BEFORE, saying UNDONE_BY_THEM when they
    undid it themselves."""
    return _said(entry, UNDONE_BEFORE, UNDONE_BY_THEM if entry.get("undone_by") == login else None)


def _said(entry, status, why=None):
    return {"id": entry["id"], "operation": entry["operation"], "created": entry["created"], "status": status,
            "why": why}


def _would_undo(library, listed, busy=None, login=None):
    """undo_by's dry run of `listed` (newest first): each undone already, or what the undo's account says of it once the
    newer ones it would undo are (_holding), on one read-only connection: why_not, then for a change of the library's
    roots roots_location.not_now (`busy()` the caller's process), asked once, as _why_not asks them of each undo."""
    said, ahead, roots_now = [], set(), []
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        for entry in listed:
            if entry["status"] == "undone":
                said.append(_before(entry, login))
                continue
            why = why_not(conn, entry["id"])
            if why is None and entry["operation"].startswith(ROOTS):
                if not roots_now:
                    roots_now.append(roots_location.not_now(library, busy=busy))
                why = roots_now[0]
            why = _holding(why, entry["id"], ahead)
            said.append(_said(entry, REFUSED if why else WOULD_UNDO, why))
            if not why:
                ahead.add(entry["id"])
    finally:
        conn.close()
    return said


def _holding(why, change_id, ahead):
    """What of `why` (why_not's for change `change_id`, its reasons joined as _account joins them) still holds once the
    changes `ahead` (newer ones the same run undoes first) are undone: a reason naming only changes among them, as the
    journal names a newer change in the way, is lifted -- unless undoing it does not lift it (_STAYS). None when none
    holds."""
    if why is None:
        return None
    held = []
    for reason in why.split("; "):
        named = {int(found) for found in _NAMED_CHANGE.findall(reason)} - {change_id}
        if not named or not named <= ahead or _STAYS.match(reason):
            held.append(reason)
    return "; ".join(held) or None


def _read_back(library, listed, whys, login=None):
    """undo_by's report of `listed` (newest first, as read before the run), each change's status read from the journal
    again now: UNDONE by this run, UNDONE_BEFORE it, else REFUSED with `whys`' reason (by id)."""
    if not listed:
        return []
    now = {entry["id"]: entry["status"]
           for entry in journal.history(library.path, limit=len(listed), among=[entry["id"] for entry in listed])}
    said = []
    for entry in listed:
        if entry["status"] == "undone":
            said.append(_before(entry, login))
        elif now.get(entry["id"]) == "undone":
            said.append(_said(entry, UNDONE, whys.get(entry["id"])))
        else:
            said.append(_said(entry, REFUSED, whys.get(entry["id"])))
    return said


def _counted(result, said, put=()):
    """`result` holding `said` (undo_by's changes) and `put` (the changes it puts back), and their counts."""
    statuses = [entry["status"] for entry in said]
    puts = [entry["status"] for entry in put]
    result.details.update(changes=said, undone=statuses.count(UNDONE), refused=statuses.count(REFUSED),
                          undone_before=statuses.count(UNDONE_BEFORE), would_undo=statuses.count(WOULD_UNDO),
                          undid=list(put), put_back=puts.count(PUT_BACK), put_back_before=puts.count(PUT_BACK_BEFORE),
                          would_put_back=puts.count(WOULD_PUT_BACK), refused_put_back=puts.count(REFUSED))
    result.attempted = len(said) - statuses.count(UNDONE_BEFORE) + len(puts) - puts.count(PUT_BACK_BEFORE)
    result.changed = statuses.count(UNDONE) + puts.count(PUT_BACK)
    for entry in list(said) + list(put):
        if entry["status"] == REFUSED:
            result.skip("change %d" % entry["id"], entry["why"])
    return result
