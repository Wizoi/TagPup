"""Pairing a missing row with the file it became: what sync uses when it finds files new where rows are missing.

Renaming a photo outside TagPup leaves its index row behind: the row still names the old
file, which no longer exists, so the photo looks unindexed while its row looks dead. The row
is the valuable half -- it carries the photo's embedding and its faces, including the names
somebody assigned by hand.

A dead row is matched to a file by the identity indexing recorded for it (the file's
DocumentID), else by the name TagPup's renamer kept in `XMP-xmpMM:PreservedFileName`,
matched against the stem of the row's file name in the same folder -- extensions ignored on
both sides, since the preserved name is usually the RAW original (.CR3) and the indexed file
the JPEG made from it. `could_pair` says which files are worth reading, `claims_of` reads
them, `pair` matches, `edits_for` makes the journaled re-pointing (sync applies it; a row whose
new name already has one is left). The folder-wide command that used this on its own is gone
(owner, 2026-10-10).
"""
import os

from tagpup.core import fields as core_fields, paths
from tagpup.files import identity, names
from tagpup.store import db, journal
from tagpup.store import faces as store_faces
from tagpup.store import photos as store_photos

#: The two fields a dead row is matched to a file by, read by their owners (files.identity, files.names).
MATCHED_BY = [identity.DOCUMENT_ID_FIELD, core_fields.PRESERVED_NAME]

#: The files read between two tells of how far a read has got (claims_of's `told`): a JPEG on the share is about 0.07 s
#: (photo_index, 2026-11-30), so a tell every second or so, and every few minutes at the in_place.SECONDS a file may take
#: before it is NotAnswered; each is ExifTool's batch for the files that are not JPEGs (fewer than field_values.READ_BATCH,
#: a command each).
TOLD_EVERY = 10


def stem_of(path):
    return os.path.splitext(os.path.basename(str(path)))[0].strip().lower()


def _read_files(found, wanted, fields, told=None):
    """{field: its values} of `wanted` of each photo in `found` it read, and its SourceFile (the path given), through the
    one batch reader (field_values.Fields.read). A photo it could not read, or did not answer for, is not among them. An
    ExifTool that will not start is raised, never read as files holding no claim: pairing nothing would leave a whole
    sync to remove rows a DocumentID could relink. Only reads.

    Read TOLD_EVERY files a call, all in one Fields.together(): a share that does not answer one file leaves it and every
    later file NotAnswered at once, one deadline for the whole read, as one call did. `told(done, of)`, when given, is
    called after each: the files read so far of those to read, for the caller to say how far it got (#3628)."""
    if not found:
        return []
    held = {}
    with fields.together():
        for start in range(0, len(found), TOLD_EVERY):
            held.update(fields.read(found[start:start + TOLD_EVERY], list(wanted)))
            if told is not None:
                told(min(start + TOLD_EVERY, len(found)), len(found))
    return [dict(values, SourceFile=path) for path in found
            for values in (held.get(paths.key(path)),) if isinstance(values, dict)]


def _by_identity(rows):
    """{DocumentID: the file claiming it} of what ExifTool answered, an identity two files
    claim left out."""
    by_id = {}
    for row in rows:
        key = core_fields.read_document_id(row)
        source = row.get("SourceFile")
        if not key or not source:
            continue
        # Two files claiming one identity is a copy, not a rename; neither can be matched
        # to a row without guessing which. Stored form: this is what a row is re-pointed
        # at, and ExifTool answers with forward slashes.
        by_id[key] = None if key in by_id else paths.stored(source)
    return {k: v for k, v in by_id.items() if v}


def _by_original(rows):
    """{(folder key, original stem): the file claiming it} of what ExifTool answered, a
    key two files claim left out."""
    by_original = {}
    for row in rows:
        original = names.preserved_name(row)
        source = row.get("SourceFile")
        if not original or not source:
            continue
        key = (paths.key(os.path.dirname(paths.stored(source))), stem_of(original))
        # Two files claiming one original cannot be told apart; leave both.
        by_original[key] = None if key in by_original else paths.stored(source)
    return {k: v for k, v in by_original.items() if v}


def claims_of(files, fields, told=None):
    """(preserved names, identities) of `files`, as preserved_names and identities give
    them for a folder, read in one pass: what sync matches its missing rows against among
    the files it found new (tagpup.services.sync). `told(done, of)`, how far the read has got (_read_files). Only
    reads."""
    rows = _read_files(list(files), MATCHED_BY, fields, told)
    return _by_original(rows), _by_identity(rows)


def could_pair(dead, files, row_identity):
    """The `files` (paths) `pair` could match one of the `dead` rows (paths as stored) to, by its two rules: every file
    when a dead row holds an identity (`row_identity`, {path: document_id}; a file of any folder can claim it), else only
    the files in a dead row's own folder (a preserved name matches only there). What a sync reads (claims_of) when the
    stamps left rows: a row no file can pair costs no read (#3630). Reads nothing."""
    if any(row_identity.get(old) for old in dead):
        return list(files)
    folders = {paths.key(os.path.dirname(old)) for old in dead}
    return [path for path in files if paths.key(os.path.dirname(path)) in folders]


def pair(dead, lookup, by_identity, row_identity, live):
    """([(old, new)], [old unmatched]): each dead row (path as stored) matched to a file,
    by its identity (`row_identity`, {path: document_id}) in `by_identity`, else by its
    stem in its own folder in `lookup` (preserved_names). A file a row already names
    (`live`, their keys) or another dead row has been matched to is not matched again."""
    pairs, unmatched, claimed = [], [], set()
    for old in dead:
        # Identity first: it survives a move and a rename by any tool. The preserved
        # filename is the fallback, and only ever worked for TagPup's own renames.
        new = (by_identity.get(row_identity.get(old, ""))
               or lookup.get((paths.key(os.path.dirname(old)), stem_of(old))))
        if not new:
            unmatched.append(old)
            continue
        key = paths.key(new)
        # Never point two rows at one file, and never collide with a row already there.
        if key in live or key in claimed:
            unmatched.append(old)
            continue
        claimed.add(key)
        pairs.append((old, new))
    return pairs, unmatched


def moves_with_faces(conn, pairs):
    """[{from, to, faces, named}] of (old, new) pairs: the faces each row takes with it."""
    moves = []
    for old, new in pairs:
        faces, named = store_faces.counts_on(conn, old)
        moves.append({"from": old, "to": new, "faces": faces, "named": named})
    return moves


def edits_for(library, moves):
    """([journal edits], [(old, new) left where they are]) for `moves`: each row found at
    its old path re-pointed at its new one while it still names the old, a skippable edit
    -- rows do not depend on each other. A row whose new name already has one is left
    where it is: re-pointing rows at a path that had rows made 233 duplicate faces. A
    move whose old path has no row has nothing to move."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        at_old = store_photos.rows_of(conn, [move["from"] for move in moves])
        at_new = store_photos.rows_of(conn, [move["to"] for move in moves])
    finally:
        conn.close()
    edits, skipped = [], []
    for move in moves:
        found = at_old.get(paths.key(move["from"]))
        if found is None:
            continue
        if paths.key(move["to"]) in at_new and not paths.same(move["from"], move["to"]):
            skipped.append((move["from"], move["to"]))
            continue
        photo_id, stored, _identity = found
        edits.append(journal.update("photos", (photo_id,), {"path": stored}, {"path": paths.stored(move["to"])},
                                    kind="relinked", skippable=True))
    return edits, skipped


