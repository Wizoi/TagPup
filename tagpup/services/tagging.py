"""Actions on photos' tags and titles."""
import logging
import os

from tagpup.core import dates, fields as core_fields, paths, suggesting, validation, vocabulary
from tagpup.core.result import CHANGED_ON_DISK, CHANGED_ON_DISK_SENTENCE, Result
from tagpup.files import field_values, images, metadata, names
from tagpup.services import batches, file_changes, file_only, libraries
from tagpup.services import photos as photo_actions
from tagpup.services import roots as roots_service
from tagpup.store import db, derived, journal, person_ids, photos, taxonomy

logger = logging.getLogger(__name__)



def refuse_under_people(library, tags):
    """Rule (a), the owner's own writes *(owner, 2026-10-09)*: the sentence that refuses `tags` when one of them would be a new
    tag under a person that faces or photos carry ("Sam is a person (12 faces, 40 photos); a person cannot have tags under
    them. Choose another group."), else None. A tag the tree has already is not new, and a keyword read from a file is never
    refused (the indexer does not come here). The one keyword writer asks it for every write the owner makes: a photo's save,
    Add to all selected, Apply All, the bulk Tags edit."""
    tags = [vocabulary.normalize(tag) for tag in dict.fromkeys(tags) if vocabulary.SEPARATOR in vocabulary.normalize(tag)]
    if not tags or not os.path.exists(library.path):
        return None
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        for tag in tags:
            taxonomy.refuse_child_of_person(conn, tag)
    except person_ids.PersonHasNoChildren as why:
        return str(why)
    finally:
        conn.close()
    return None


def give_nodes(library, tags):
    """Give each of `tags`, the tags the owner is about to write to held photos, that the tree does not hold its node
    (derived.make_nodes, taxonomy.ensure_node: the one maker), before they are written: every tag has an id (owner,
    2026-10-10), and a tag with none is on no tag view, no count and not on the Tags page. The index makes the node of a
    keyword it reads; the owner's own writes (a photo's save, Add to all selected, Apply All, the bulk Tags edit) make it
    here, after refuse_under_people has let them through. A write refused or stopped afterwards leaves the node on no
    photo, as a node made on the Tags page is. Returns how many nodes were made."""
    tags = [tag for tag in dict.fromkeys(tags) if isinstance(tag, str) and tag.strip()]
    if not tags or not os.path.exists(library.path):
        return 0
    return db.write_with_connection(library.path, lambda conn: derived.make_nodes(conn, [tags]),
                                    label="give the tags written their nodes")


def _held_title(now):
    """The title the file holds, as the page shows it (fields.title_of: its Title, else its Description)."""
    return core_fields.title_of({field: now.get(field) for field in core_fields.CAPTION_FIELDS})


#: Every field _differs_from_base reads of the file: the fields its tags come from and every field its title is
#: shown from -- XMP:Title, else a clip's QuickTime Title, else IPTC:ObjectName, else the Description a photo with no
#: title shows as its title (fields.CAPTION_FIELDS). The save once read the description fields alone, found no title on a photo titled only,
#: and refused every save from the page of it as changed on disk (6,123 photos of one library, 2026-11-06).
BASE_READ = tuple(dict.fromkeys(core_fields.TAG_SOURCE_FIELDS + core_fields.CAPTION_FIELDS))
#: Every date field a Date Taken is read from (dates.date_taken): what a save of a date compares,
#: read only for a base holding one, so a tag or title save of a clip does not walk its QuickTime headers.
DATE_READ = tuple(dict.fromkeys(dates.DATE_TAKEN_FIELDS + dates.CLIP_XMP_DATE_FIELDS + dates.CLIP_DATE_FIELDS))


#: Why a caption is refused on a photo that would hold no title of its own after the save: its Description would be
#: the title shown (fields.title_of), and the next save would move it into the title (_caption_moved).
CAPTION_NEEDS_TITLE = "A caption needs a title: type the title first."
#: Why a save is refused that clears the title of a photo holding its own title and a caption and leaves the caption:
#: its Description would be the title shown, and the next save would clear it from every caption field
#: (_caption_moved), the caption lost with no word. Clearing both in one save is not refused.
TITLE_UNDER_CAPTION = ("A title cannot be cleared while the photo has a caption: clear the caption too, or give it a "
                       "title.")


def _differs_from_base(now, base, path):
    """Does the file hold other tags, another title, another caption or another Date Taken than the page read (`base`,
    {"tags", "title"}, "caption" where the page sends a caption and "date_taken" where it sends a date)? The tags as a
    SET of keyword paths, the title and the caption trimmed as the reader trims them (fields.caption_of: its line breaks
    as stored), the date as the index stores it (dates.date_taken, the form of a row's `taken`; none and "" are the
    same): what a save writes over. `now` holds BASE_READ, and DATE_READ for a base with a date; `path` says photo or
    clip (a clip's date is read as the index reads it)."""
    if "caption" in base and core_fields.caption_of(now) != core_fields.trimmed(base["caption"] or ""):
        return True
    if "date_taken" in base:
        held = dates.date_taken(now, path, dates.VIDEO if images.is_clip(path) else None)
        if (held or "").strip() != (base["date_taken"] or "").strip():
            return True
    return (set(_tags_held(now)) != set(base.get("tags") or [])
            or _held_title(now) != core_fields.trimmed(base.get("title") or ""))


def _title_written(path, now, wanted):
    """The title fields a save of `path` writes, of `wanted` (fields.title_fields of the title saved): none when the file
    holds its title only in a clip's QuickTime Title (fields.CLIP_TITLE; 2,017 of the 2,018 photo_index clips holding
    one, counted 2026-11-08) and the save keeps that title, so a tag save of one makes no XMP copy of it; a title changed is written to XMP:Title
    (the writer patches a clip's XMP alone), the QuickTime Title left as it was; a title cleared clears XMP:Title and a
    clip's QuickTime Title too, so no title comes back (DECISIONS 2026-11-08, #2652, #2657). `now` holds BASE_READ."""
    title = core_fields.trimmed(wanted.get("XMP:Title") or "")
    in_xmp = any(core_fields.trimmed(held) for held in core_fields.field_values(now.get("XMP:Title")))
    if not in_xmp and _holds_text(now, core_fields.CLIP_TITLE, title):
        return {name: value for name, value in wanted.items() if name not in core_fields.title_fields("")}
    if not title and images.is_clip(path) and core_fields.field_values(now.get(core_fields.CLIP_TITLE)):
        return {**wanted, core_fields.CLIP_TITLE: ""}
    return wanted


def _caption_moved(path, now):
    """The caption fields a save clears, {field: ""}: on a photo holding no title of its own, whose page shows its
    Description as the title, every caption field holding that very text, whatever title is saved -- the same text
    (the promotion), another, or none. The text shown as the title moves out of the caption in one rule: a save of the
    same moves it into the title and leaves no copy behind, a changed title replaces it, a cleared one clears it, and
    no save leaves it to come back as the title (DECISIONS 2026-11-06, THE TITLE AND THE CAPTION ARE TWO VALUES;
    #2583). A photo with a title of its own keeps its Description, and a caption field holding other text is never
    written. A clip's caption is not written (fields.CLIP_WRITES): it answers none, so a clip's save reads what it was
    admitted with (file_changes.leave_out_clips) and is never refused at its write for a field it did not ask (#2663).
    `now` holds BASE_READ and the caption fields."""
    shown = _held_title(now)
    if not shown or core_fields.holds_title(now) or images.is_clip(path):
        return {}
    return {field: "" for field in core_fields.caption_fields("") if _holds_text(now, field, shown)}


def _title_and_caption(path, now, wanted, caption=None):
    """The title and caption fields a save writes, of `wanted` (fields.title_fields of the title saved, and the date
    fields a save of a date asks): the title where _title_written puts it, the dates where the file holds them
    (fields.held_dates), the caption fields holding the text the photo showed as its title cleared (_caption_moved),
    and then, a save of a `caption`, the caption (_caption_written). The one rule of a save (save_photo).
    `now` holds BASE_READ and the caption fields."""
    after = core_fields.held_dates(_title_written(path, now, wanted), now)
    after.update(_caption_moved(path, now))
    if caption is not None:
        after.update(_caption_written(now, after, caption))
    return after


def _caption_written(now, after, caption):
    """The caption fields a save of `caption` writes, laid over the title's (`after`): written before _caption_moved,
    the promotion of a Description shown as the title cleared the new caption. None when the file would hold that
    Description already (fields.description_of of what it holds with `after` written: a caption cleared with the title
    in one save, compared by caption_of, read "" against "" and left the Description to be shown as the title); else
    XMP's and IPTC's copies, and EXIF's
    only where the file holds one (DECISIONS 2026-12-04, THE CAPTION FIELD). A caption cleared so clears every copy the
    file holds, IPTC's too, else the reader takes IPTC's (8,368 photo_index photos hold their Description in IPTC alone,
    counted 2026-12-04); one set leaves IPTC's as it was where the writer patches XMP alone (fields.XMP_ONLY). A
    Description the photo showed as its title is its title from this save: the page sends that text as the title
    (DECISIONS 2026-12-04). `now` holds the caption fields."""
    caption = core_fields.trimmed(caption)
    if core_fields.description_of({**now, **after}) == caption:
        return {}
    return {field: caption for field in core_fields.caption_fields(caption)
            if field.startswith(("XMP:", "IPTC:"))
            or any(core_fields.trimmed(held) for held in core_fields.field_values(now.get(field)))}


def _holds_text(now, field, text):
    """Does `field` of `now` (what a file holds, or a row's raw_metadata) hold `text`, trimmed as the reader trims it?
    The one test of a caption field holding the title: a save's (_caption_moved) and the sweep's (duplicate_captions)."""
    return text in (core_fields.trimmed(held) for held in core_fields.field_values(now.get(field)))


# ---- The one-off sweep of captions that repeat the title -------------------------------------------------------------

#: The caption fields the sweep clears where they hold the photo's own title (duplicate_captions): every field a caption
#: is held in but Windows' Comment (fields.SWEPT_CAPTION_FIELDS).
DUPLICATE_FIELDS = core_fields.SWEPT_CAPTION_FIELDS
#: What the sweep reads of each file: the title fields and DUPLICATE_FIELDS, by their prefixed names (BASE_READ's reason).
DUPLICATE_READ = tuple(dict.fromkeys(tuple(core_fields.title_fields("")) + DUPLICATE_FIELDS))
#: The sweep's change, as History names it.
CLEAR_DUPLICATES = "clear duplicate captions"
#: Why a photo the index named is left alone when its file is read: no caption field holds its title (any more).
NO_DUPLICATE = "no caption field holds its title"


def duplicate_captions(meta):
    """The DUPLICATE_FIELDS of `meta` (what a file holds, or a row's raw_metadata) holding the photo's own title exactly,
    trimmed (fields.own_title: XMP:Title, else a clip's QuickTime Title, else IPTC:ObjectName); [] for a photo with no title of its own. A caption
    holding the title and more ("Relay at the lake" beside the title "Relay") is not one."""
    title = core_fields.own_title(meta)
    return [field for field in DUPLICATE_FIELDS if _holds_text(meta, field, title)] if title else []


def duplicate_candidates(library):
    """([path] of the photos whose index row holds a caption repeating its title, {what: how many}), read from the
    index alone, no file: the photos the sweep reads. The row holds XMP's description and IPTC's caption, not EXIF's
    ImageDescription (fields.as_read), which the file's read finds. A clip is left out: the sweep writes photos only.
    Counts: `photos` read, `to read` (the paths), each of DUPLICATE_FIELDS the rows hold so, `captions kept` (a photo with
    a title of its own and a caption holding other text), `clips left alone` (a clip whose row holds one),
    `newly shown IPTC captions` (a photo whose XMP Description is cleared while a different IPTC caption remains)."""
    counts = {"photos": 0, "to read": 0}
    counts.update({field: 0 for field in DUPLICATE_FIELDS if core_fields.scan_reads(field)})
    counts.update({"captions kept": 0, "clips left alone": 0, "newly shown IPTC captions": 0})
    found = []
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        for path, raw in photos.raw_rows(conn):
            repeated = duplicate_captions(raw)
            if images.is_clip(path):
                counts["clips left alone"] += bool(repeated)
                continue
            counts["photos"] += 1
            title = core_fields.own_title(raw)
            if title and any(text != title for field in DUPLICATE_FIELDS
                             for text in (core_fields.trimmed(held) for held in core_fields.field_values(raw.get(field)))):
                counts["captions kept"] += 1
            if repeated:
                found.append(path)
                # XMP's Description (the caption shown first) cleared while a different IPTC caption stays: the photo
                # shows that one from now on (104 in photo_index, 2026-11-06).
                if "XMP:Description" in repeated and any(
                        text and text != title for text in (core_fields.trimmed(held) for held in
                                                            core_fields.field_values(raw.get("IPTC:Caption-Abstract")))):
                    counts["newly shown IPTC captions"] += 1
                for field in repeated:
                    if field in counts:
                        counts[field] += 1
    finally:
        conn.close()
    counts["to read"] = len(found)
    return found, counts


def clear_duplicate_captions(library, fields, apply=False, on_planned=None, on_chunk=None):
    """The one-off sweep (scripts/clear_duplicate_captions.py): clear each of DUPLICATE_FIELDS that holds the photo's
    own title exactly (duplicate_captions), in every photo the index names (duplicate_candidates). A caption that differs
    is kept, Windows' Comment (XPComment) is never written, a clip never read. The title and the caption are two values (DECISIONS
    2026-11-06), and a save stops making new copies; this clears the copies made before.

    A dry run (the default) reads the index alone and writes nothing: the Result's details["counts"]. With `apply`, one
    change of photo files (file_changes.write_fields, uncapped: a batch, its chunks of batches.CHUNK, the lock let go
    between them, Cancel or Ctrl+C honoured, each file read again before its write and a file changed since a conflict,
    each row following its file in the transaction that marks it done), undoable as one. A photo whose file no longer
    holds a repeated caption, or cannot be read, is skipped, counted by why in details["left alone"] ({"nothing to
    clear", "unreadable", "away": on a share that did not answer, given one more look by write_fields}); re-run, the
    photos done are no longer named by the index,
    so a run stopped part-way is continued by running it again. `on_planned(change_id)` and `on_chunk(done, of)` are
    file_changes.write_fields's: the script says how far it has got."""
    found, counts = duplicate_candidates(library)
    if not apply or not found:
        result = Result(attempted=len(found), details={"change": None, "conflicts": [], "written": {}})
    else:
        def plan_one(_path, held):
            repeated = duplicate_captions(held)
            if not repeated:
                return file_changes.skip(NO_DUPLICATE)
            return file_changes.Plan(after={field: "" for field in repeated}, detail=repeated)

        result = file_changes.write_fields(library, CLEAR_DUPLICATES, fields, found, list(DUPLICATE_READ), plan_one,
                                           summary={"photos": len(found)}, unreadable="skip", uncapped=True, patient=True,
                                           on_planned=on_planned, on_chunk=on_chunk)
    # Why each photo was left alone: a share that did not answer is not "nothing to clear" (#2622).
    away = {paths.key(path) for path in result.details.get("not_answered", [])}
    left = {"nothing to clear": 0, "unreadable": 0, "away": 0}
    for path, why in result.skipped:
        left["away" if paths.key(path) in away else "nothing to clear" if why == NO_DUPLICATE else "unreadable"] += 1
    result.details.update(counts=counts, dry_run=not apply)
    result.details["left alone"] = left
    return result


@file_changes.exclusively()
@roots_service.canonical_args("photo_path")
def save_photo(library, photo_path, title, tags, date_taken, fields, rename_format, stamp=None, *, base, caption=None):
    """Save one photo's title, tags, Date Taken and caption -- the photo panel -- and rename it
    after its new title if Smart Rename named it.

    The title is written to the title fields alone (fields.title_fields); the caption fields holding the Description a
    photo with no title showed as its title are cleared (_caption_moved; DECISIONS 2026-11-06). `caption`, None for a
    save that leaves the caption alone, is then written to the caption fields (_caption_written; DECISIONS 2026-12-04,
    THE CAPTION FIELD), held to the validation kind "caption"; a clip's is refused before anything is read
    (images.CLIP_NOT_EDITED: a clip's caption is not written, fields.CLIP_WRITES), and a save of one names the caption
    its page read (`base["caption"]`). A caption that is not empty is refused (CAPTION_NEEDS_TITLE), nothing written, on
    a photo that would hold no title of its own after the save, the title this save sends counted: its Description would
    be shown as its title, and the next save would move it there. So is a save that clears the title of a photo holding
    its own title and a caption and leaves it a Description (TITLE_UNDER_CAPTION): a photo showing its Description as
    its title, holding no caption, is not refused, and neither is a save clearing the title and the caption together.

    `tags` is the photo's whole tag list. Only the ones the file does not hold yet are
    checked (tagpup.core.validation): one written by another program must not stop the
    photo being saved, least of all a save that removes it. A new one that may not be
    set refuses the save and nothing is written; the others go in in their one spelling,
    as the tag tree holds them. The title is held to its rules the same way (validation kind "title").

    The write is a change of photo files (tagpup.services.file_changes), which can be
    undone: the photo's keyword, caption and date fields, before and after, committed
    first, and the row told what the file holds as it is marked done. It was written
    with ExifTool of its own and recorded nowhere (docs/findings.md, #266). A file
    holding it all already is not written: `changed` is 0. A write that fails is in the Result's
    errors (the route answers 500 from them); nothing is renamed.

    A rename is a change of its own in the library's journal (file_changes.rename: in History, undoable), which
    moves the photo's index row -- embedding, faces and all -- rather than leaving them behind; then the row gets
    what the file holds now. A rename that fails leaves the file as it was: `renamed` False, `rename_failed` says why. A failure recording
    it is logged, not raised: the file is written either way. The read, the write and the
    rename hold the lock of changes of photo files (file_changes.exclusively): a write
    between the read and the write was overwritten.

    A photo in a folder the library does not hold (Just look) is written to its file only
    (tagpup.services.file_only): no row, no journal change (`change` is None), nothing
    derived, nothing recorded of it afterwards; the caption still renames it after itself.
    The library's own answer decides, here, now. A photo that does not decode is refused.

    `stamp`, (mtime, size), is the file's stamp as the record the page built the save from had it: a file whose stamp
    is not that has changed since the page read it, and the save is refused (as CHANGED_ON_DISK, the web route's
    409) and writes nothing -- the whole tag list it carries may be missing what the file now holds. None (a record
    with no stamp, findings #533) is no check.

    `base`, {"tags": [...], "title": "..."}, is the tags and caption the page read of the photo: the stamp can be
    kept (a copy keeps its times; a same-length rename of a tag then the time put back), so under the same lock,
    after the read of the file's current state, the file's tags (as a set) and caption are compared with `base` and
    any difference refuses the save the same way, writing nothing. Every save names one: the one entry point refuses
    a `set` without it, or with a null one, as a shape (tagpup.web.tagpup_routes._set_change), and a page never saves
    from the record of a photo ExifTool could not read when it was opened: it refuses that save itself, in its own
    words (web/common/photo-write.js UNREADABLE_SAVE).

    details: `new_path`, `renamed`, `tags` as written, `flat` and `hierarchical` as
    written, `texts`, the title and caption fields the write set ({field: value}), `change`, `stamp`, the file's (mtime, size) as the write recorded it, after the write, when it wrote the
    file and did not rename it (None: the caller looks), `dates`, the date fields the write set ({field: value}; a clip's XMP:CreateDate only where it
    held one, fields.held_dates), `taken`, the Date Taken saved as the library spells it (None when none was sent),
    `base`, the tags, title and caption the file holds after the write (the page's next `base`); `file_only` and `with_rows`,
    how many files (0 or 1) were written each way; `pictures_refused` when the write
    changed the picture's bytes and was made again (file_changes); `named_faces` ([{"id", "name"}]) when the tags written named
    a face (the one-face rule, as the row was recorded), and the faces of a person it took off that it unnamed
    (file_changes.FACES_SAID: the write's finish follows them, before the rename moves the row).
    """
    if caption is not None and "caption" not in base:
        raise ValueError("A save of a caption names the caption its page read (base['caption']).")
    result = Result(attempted=1)
    _held, loose = libraries.split(library, [photo_path])
    files_only = bool(loose)
    wanted = core_fields.title_fields(title or "")
    if date_taken:
        wanted.update(core_fields.date_taken_fields(date_taken, clip=images.is_clip(photo_path)))
    photo_path = paths.stored(photo_path)
    # A clip this save may not write is refused with its own sentence before anything is compared (#2584); one it may
    # write is compared by its title as the page shows it, its QuickTime Title among the fields read (BASE_READ).
    # The read is the write's (write_fields asks again with all of it, _caption_moved clearing no caption of a clip): the
    # fields it writes and the ones its tags come from. A file of a folder the library does not hold names none, as
    # file_only asks.
    clip_read = None if files_only else _save_read(core_fields.keyword_fields([], []), wanted,
                                                   () if caption is None else core_fields.caption_fields(""))
    if not file_changes.leave_out_clips(Result(), [photo_path], read=clip_read):
        result.refuse(images.CLIP_NOT_EDITED)
        return result
    # A clip's Date Taken goes into its QuickTime headers too, which hold no date before 1904 or after early 2040: the
    # digits asked are the ones the write sets (date_taken_fields), a zone left out, as Convert's carry asks.
    problem = date_taken and images.is_clip(photo_path) and field_values.clip_date_refused(
        wanted[core_fields.CLIP_HEADER_DATES[0]])
    if problem:
        result.refuse(problem)
        return result
    if stamp is not None and photo_actions.changed_on_disk(photo_path, stamp):
        result.refuse(CHANGED_ON_DISK_SENTENCE, CHANGED_ON_DISK)
        return result
    # One Fields and one read before the write: the tags the file holds, the plan's before, and the name Smart Rename
    # kept; one deadline from the read to the write's end (Fields.together).
    read = list(dict.fromkeys(SAVE_READ + BASE_READ + (DATE_READ if "date_taken" in base else ()) + tuple(wanted)
                              + core_fields.HELD_CAPTION_FIELDS))
    with fields.together():
        now = fields.read_one(photo_path, read)
        if _differs_from_base(now, base, photo_path):
            result.refuse(CHANGED_ON_DISK_SENTENCE, CHANGED_ON_DISK)
            return result
        held = set(_tags_held(now))
        problem = (validation.first_problem("tag", (t for t in tags if t not in held))
                   or (None if files_only else refuse_under_people(library, [t for t in tags if t not in held]))
                   or _text_problem("title", title, now)
                   or (None if caption is None else _text_problem("caption", caption, now)))
        if problem:
            result.refuse(problem)
            return result
        tags = [t if t in held else vocabulary.normalize(t) for t in tags]
        if not files_only:
            give_nodes(library, [t for t in tags if t not in held])
        flat, hierarchical = core_fields.expand_tag_fields(tags)
        after = dict(core_fields.keyword_fields(flat, hierarchical))
        after.update(_title_and_caption(photo_path, now, wanted, caption))
        left = {**now, **after}
        if not core_fields.holds_title(left) and core_fields.description_of(left):
            if core_fields.trimmed(caption or ""):
                result.refuse(CAPTION_NEEDS_TITLE)
                return result
            if core_fields.caption_of(now):
                result.refuse(TITLE_UNDER_CAPTION)
                return result
        asked = core_fields.date_taken_fields(date_taken, clip=images.is_clip(photo_path)) if date_taken else ()
        dates_written = {field: after[field] for field in asked if field in after}
        plan = lambda _path, _held: file_changes.Plan(after=after)   # noqa: E731
        if files_only:
            written = file_only.write_fields(fields, [photo_path], list(after), plan, held={paths.key(photo_path): now})
        else:
            # Read back whole and recorded so, stamped, as the file is marked done: the save's row, once.
            written = file_changes.write_fields(library, "save photo", fields, [photo_path], _save_read(after), plan,
                                                summary={"photos": 1}, held={paths.key(photo_path): now}, whole=True,
                                                faces_follow=True)
            result.details.update({key: written.details[key] for key in file_changes.FACES_SAID if key in written.details})
        if not written.ok:
            # A refusal before the record (no ExifTool to start, the roots changed meanwhile) is the save's, in its words.
            if written.refused:
                result.refuse(written.refused, written.refused_kind)
            result.errors.extend(written.errors)
            result.changed = written.changed
            return result
        result.changed = written.changed
        kept = now.get(core_fields.PRESERVED_NAME) or [""]
        new_path, _skipped, rename_failed = _rename_after_caption(
            library, photo_path, paths.stored(metadata.title_filename(photo_path, title, rename_format, kept[0])),
            files_only)
        renamed = not paths.same(new_path, photo_path)
        if rename_failed:
            result.details["rename_failed"] = rename_failed
        if written.details.get("pictures_refused"):
            result.details["pictures_refused"] = written.details["pictures_refused"]
        if written.details.get("named_faces"):
            result.details["named_faces"] = written.details["named_faces"]
        if not renamed:
            result.details["stamp"] = (written.details.get("stamps") or {}).get(paths.key(photo_path))
        result.details.update(new_path=new_path, renamed=renamed, tags=tags, flat=flat,
                              hierarchical=hierarchical, change=written.details["change"],
                              dates=dates_written, taken=core_fields.date_taken_value(date_taken) if date_taken else None,
                              base={"tags": _tags_held(after), "title": _held_title({**now, **after}),
                                    "caption": core_fields.caption_of({**now, **after})},
                              texts={field: value for field, value in after.items()
                                     if field in core_fields.HELD_CAPTION_FIELDS})
        touched = 1 if (written.changed or renamed) else 0
        result.details.update({file_only.FILE_ONLY: touched if files_only else 0,
                               file_only.WITH_ROWS: 0 if files_only else touched})
    return result


def _rename_after_caption(library, photo_path, wanted, files_only):
    """(the photo's path now, the (old, new) pairs whose new name the index already had, why the rename failed
    or None). The rename of a photo of the library is a change in its journal (file_changes.rename: in
    History, undoable, its row moving with it); a photo of a folder it does not hold is renamed alone, as Smart
    Rename does it. A rename that fails leaves the file as it was and is reported, not raised: the fields were
    written."""
    if wanted == photo_path:
        return photo_path, [], None
    try:
        if files_only:
            done = file_only.rename({photo_path: wanted}, {})
        else:
            done = file_changes.rename(library, "rename after caption", {photo_path: wanted}, {}, summary={"photos": 1})
    except Exception as e:
        logger.warning("Could not rename %s after its caption: %s", photo_path, e)
        return photo_path, [], e.message() if isinstance(e, names.RenameFailed) else str(e)
    if done.skipped:
        logger.warning("Renamed %s after its caption, but the index already had rows at the new name: %s",
                       photo_path, done.skipped)
    return paths.stored(done.done.get(photo_path, wanted)), done.skipped or [], None


def _text_problem(kind, text, now):
    """Why `text` cannot be set on the photo as its `kind` ("title" or "caption", tagpup.core.validation), or None. A text
    the file holds already is not being set: one another program wrote is kept, as a tag is. `now`, the save's read of the
    file, holds every field a title or caption is held in (fields.HELD_CAPTION_FIELDS: EXIF's too), and the text is
    compared as the reader trims the file's."""
    problem = validation.problem(kind, text or "")
    if not problem:
        return None
    return None if core_fields.trimmed(text) in core_fields.captions_held(now) else problem


#: What a bulk write says of a photo whose file is gone (the page starts the reason with "missing, ").
MISSING_WHY = "missing, nothing is written to it: its file is not on disk"

#: details key: how many photos of a bulk write were left out because their files are gone.
SKIPPED_MISSING = "skipped_missing"


def leave_out_missing(photo_paths):
    """(`photo_paths` but those whose file is gone, [(path, why)] of those left out) (file_changes.file_states). A bulk write
    skips them and writes the rest: the library still holds the row of a missing photo and a view shows it
    (phase 9c), so a selection can name one. A file that cannot be read, or on a share that does not answer, is NOT
    missing: the write meets it (file_changes.write_fields makes a photo on a share asleep its error: at once in a capped
    write, after one more look once the share's window is over in a patient one, the caption sweep's), and stops at it as for any read or
    write error of a present file."""
    states = file_changes.file_states(photo_paths)
    return ([path for path, state in states if state != file_changes.GONE],
            [(path, MISSING_WHY) for path, state in states if state == file_changes.GONE])


#: What the journal calls a change that adds and removes tags on a selection (History's `operation`).
ADD_TO_ALL = "add to all selected"


def change_tags(library, photo_paths, add, remove, fields, operation=ADD_TO_ALL, stop_at_first_error=True,
                persons=None, group=None):
    """Add the same tags to many photos and take the same tags off them: change_tags_of, each photo given `add` and
    `remove`. A bulk edit of a selection (tagpup.services.bulk_edit) passes its own `operation` and
    `stop_at_first_error=False`."""
    return change_tags_of(library, {path: (add, remove) for path in photo_paths}, fields, operation=operation,
                          stop_at_first_error=stop_at_first_error, persons=persons, group=group)


@roots_service.canonical_args("changes")
def change_tags_of(library, changes, fields, operation=ADD_TO_ALL, stop_at_first_error=True, persons=None,
                   group=None):
    """Give each photo in `changes` (path -> (tags to add, tags to take off)) its own tags added and taken off, as ONE
    change of photo files (change_each). A page's tag write (POST /api/photos/write, op `tags`) sends each file's own.

    `operation` names the change in the journal. `stop_at_first_error=False` (a bulk edit's): a photo that cannot be
    read or written is an error and the others are written all the same. `persons` ({paths.key(path): the tags added
    that are people}): a person the file already names is not added again (_change_each). `fields`: the operation's
    Fields (field_values.opened), which every file is read and written through. `group`: as change_each's.

    A photo whose file is gone is left out and listed in the result's skips (details[SKIPPED_MISSING] says how many);
    the photos after it are written. Only a read or write ERROR of a present file stops the run
    (_change_each).

    What is added is checked (tagpup.core.validation) and written in its one spelling;
    what is taken off is not: taking a bad tag off must stay possible. One that may not
    be set refuses the whole change, and nothing is written.

    A person really taken off a photo is off its faces (#908): the change's finish follows the files it wrote, whole or
    stopped part-way (file_changes.finish_forward), said in the details (file_changes.FACES_SAID)."""
    adds = list(dict.fromkeys(tag for add, _remove in changes.values() for tag in add))
    problem = validation.first_problem("tag", adds) or refuse_under_people(library, adds)
    if problem:
        return _refused(len(changes), problem)
    present, gone = leave_out_missing(list(changes))
    result = (change_each(library, {path: ([vocabulary.normalize(tag) for tag in changes[path][0]], changes[path][1])
                                    for path in present},
                          fields, operation, persons=persons, stop_at_first_error=stop_at_first_error,
                          group=group, faces_follow=True)
              if present else _refused(0, None))
    if not result.refused:
        result.attempted += len(gone)
        for path, why in gone:
            result.skip(path, why)
    result.details[SKIPPED_MISSING] = len(gone)
    return result


@roots_service.canonical_args("additions")
def add_tags(library, additions, fields, persons=None):
    """Add each photo in `additions` (path -> tags) its own tags. Apply All on a folder's
    suggestions: suggestions deal in people's bare names, which are written as the tags
    they are filed under. A photo with nothing to add is left alone. See change_each.
    A tag that may not be set refuses the whole of it, and nothing is written.

    `persons` ({paths.key(path): the tags of `additions` that are people}): a person the file already
    names is not added again (_change_each)."""
    return change_each(library, {path: (tags, ()) for path, tags in additions.items()}, fields,
                       "apply all suggestions", persons=persons)


@roots_service.canonical_args("changes")
def change_each(library, changes, fields, operation, persons=None, stop_at_first_error=True,
                unpooled=None, on_planned=None, group=None, faces_follow=False):
    """Give each photo in `changes` (path -> (tags to add, tags to take off)) its own, as ONE change of
    photo files named `operation` in the journal. A photo with nothing to add or take off is left alone.
    Held photos are written with their rows and journaled; a photo in a folder
    the library does not hold (Just look: what Suggest offered it was analysed in memory) is written to
    its file only (tagpup.services.file_only): no row, no journal change, and the tag tree is only read,
    so a person or tag the tree does not hold is written as it is offered; for a held photo it is given its node
    first (give_nodes). The library's own answer
    decides, per photo, now. What is added is checked (tagpup.core.validation); what is taken off is not.

    `persons`: as add_tags'. `fields`: as change_tags'. `stop_at_first_error` False: a photo that cannot be read or written is an error and the others are
    written, as a bulk edit does; a stop of the held photos' write (Cancel, an update, a share that stopped answering)
    stops the whole, the loose photos not begun. Apply All's own is add_tags; the faces' (tagpup.services.face_people) adds and takes
    off a person per photo. `unpooled`: the caller asks which faces the held photos' records take out of identity work;
    `on_planned` is told the id of the held photos' change (file_changes.write_fields).

    `group`: the token of the one action of the owner's this is a chunk of (journal.GROUP, written in the change's
    summary): History lists the chunks as one line and undoes them together. A group it cannot carry (batches.group_problem)
    refuses the whole of it, nothing written. `faces_follow`: as file_changes.write_fields' (change_tags_of's); the loose
    photos have no faces to follow."""
    adds = dict.fromkeys(t for add, _remove in changes.values() for t in add)
    problem = (validation.first_problem("tag", adds) or refuse_under_people(library, adds)
               or batches.group_problem(group, len(changes)))
    if problem:
        return _refused(len(changes), problem)
    refused = _refused(len(changes), None)
    held, loose = libraries.split(library, [path for path, (add, remove) in changes.items() if add or remove])

    def plan_of(chosen):
        return [(path, list(changes[path][0]), changes[path][1]) for path in chosen]
    done = None
    if held:
        give_nodes(library, [tag for path in held for tag in changes[path][0]])
    if held or not loose:
        done = _change_each(library, plan_of(held), fields, operation, persons=persons,
                            stop_at_first_error=stop_at_first_error, unpooled=unpooled, on_planned=on_planned,
                            group=group, faces_follow=faces_follow)
    if not loose:
        return file_only.combined(done, None)
    if done is not None and (done.details.get("stopped") or done.details.get("cancelled")):
        # The held part stopped: asked to (Cancel, an update's stop_all), or at a file whose share stopped answering, which
        # asks no stop of the batch (file_changes._share_stopped). The loose part is not begun -- none of its files read,
        # each a wait on that share, nor written --, and the held part's sentence says the stop once.
        done.attempted += len(loose)
        return file_only.combined(done, None)
    if stop_at_first_error and done is not None and not done.ok:
        done.attempted += len(loose)
        for path in loose:
            done.skip(path, "not written: an earlier photo failed")
        return file_only.combined(done, None)
    files = _change_each(library, plan_of(loose), fields, operation, files_only=True, persons=persons,
                         stop_at_first_error=stop_at_first_error)
    return file_only.combined(done, files)


class PersonFiler:
    """name -> the tag a suggested person is written as, the rule a click on the suggestion's chip
    follows (the page's resolveTagOrPerson): a name the tree files once is that path; a name it does
    not hold is filed under the library's one people root (People/<name>). A name it files twice, or
    one it files nowhere in a tree with several people roots, is None: the page asks, and Apply All,
    with nobody to ask, refuses (`why_not`). It wrote the bare name, a keyword that names nobody. The
    tree is read once, here, and only read: the node of a person filed at a new place is made by the write
    (give_nodes, for a held photo)."""

    def __init__(self, library):
        self.filed, self.roots = taxonomy.people_filing(library.path)

    def __call__(self, name):
        name = (name or "").strip()
        return vocabulary.person_tag(name, self.filed.get(vocabulary.key(name), []), self.roots)

    def names_already(self, tags, name, known):
        """Do the keywords `tags` name one of the people `name` is filed as (by the id of their node)? Such a photo has
        them, whichever: nothing is asked of it."""
        return any(vocabulary.names_same_person(known, tag, path)
                   for path in self.filed.get(vocabulary.key(name), []) for tag in tags)

    def why_not(self, names):
        """The sentence refusing a run that names `names`, people this cannot file."""
        said = []
        for name in names:
            paths_ = self.filed.get(vocabulary.key(name), [])
            if len(paths_) > 1:
                said.append("%s is filed under %s" % (name, " and ".join(paths_)))
            else:
                said.append("%s is not filed, and the library has several people roots (%s)" % (name, ", ".join(self.roots)))
        return ("Nothing was written: %s. Add them on a photo, choosing which, then Apply All again."
                % "; ".join(said))


def person_filer(library):
    """The PersonFiler of `library`'s tree as it stands."""
    return PersonFiler(library)


def apply_suggestions(library, suggestions, fields):
    """Apply All: write each photo of `suggestions` ({path: its entry}, what Suggest offered) the tags and
    people the panel showed (tagpup.core.suggesting.offered_tags), and nothing else. A person is filed as a click on
    their chip files them (person_filer) and is left out when the file already names them by the id of their node
    (vocabulary.names_same_person; a keyword spelled like their leaf is nobody, #1394), read from the file as it is under
    the write's lock. A person it cannot file (a name filed twice, or nowhere among several people roots) refuses the
    run before anything is written, unless the photo's file already names one of the people filed as that name (read
    here, of those photos alone): that photo has them. A file that cannot be read names nobody, and the run is refused.
    Held or not held (add_tags)."""
    file_person = person_filer(library)
    asked = {path: [name for name in ((person.get("name") or "").strip() for person in entry["people"])
                    if name and file_person(name) is None]
             for path, entry in suggestions.items()}
    unfiled = set()
    if any(asked.values()):
        known = taxonomy.people_vocabulary(library.path)
        read = fields.read([path for path, names in asked.items() if names], KEYWORD_READ)
        held = {key: ([] if isinstance(fields_, Exception) else list(_tags_held(fields_))) for key, fields_ in read.items()}
        unfiled = {name for path, names in asked.items() for name in names
                   if not file_person.names_already(held.get(paths.key(path), []), name, known)}
    if unfiled:
        return _refused(len(suggestions), file_person.why_not(sorted(unfiled, key=vocabulary.tag_sort_key)))
    additions, persons = {}, {}
    for path, entry in suggestions.items():
        # A person the photo already has, whom the tree files twice, is no tag to add (None).
        additions[path] = [tag for tag in suggesting.offered_tags(entry, file_person) if tag is not None]
        offered = {file_person(person["name"]) for person in entry["people"]
                   if (person.get("name") or "").strip()} - {None}
        persons[paths.key(path)] = offered
    return add_tags(library, additions, fields, persons=persons)


def _refused(attempted, problem):
    """A bulk change refused before anything was written; `written` is empty."""
    result = Result(attempted=attempted)
    result.details["written"] = {}
    if problem:
        result.refuse(problem)
    return result


#: What a keyword write reads of each file: the fields its tags come from, and every
#: field it writes (tagpup.core.fields.keyword_fields), which the journal records before
#: and after.
KEYWORD_READ = tuple(dict.fromkeys(core_fields.TAG_SOURCE_FIELDS + tuple(core_fields.keyword_fields([], []))))

#: What a save reads of the file before it writes, beside the caption and date fields
#: it writes: the fields its tags come from and every keyword field (KEYWORD_READ), and
#: the name Smart Rename kept, by which a new caption renames it.
SAVE_READ = KEYWORD_READ + (core_fields.PRESERVED_NAME,)


def _save_read(*written):
    """What a save of a held photo says it reads (file_changes.write_fields' `read`): the fields of each of `written` and
    every field its tags come from (fields.TAG_SOURCE_FIELDS)."""
    return list(dict.fromkeys([field for each in written for field in each] + list(core_fields.TAG_SOURCE_FIELDS)))


def _keywords_plan(tags):
    """The Plan of a file whose tags are to be `tags`: every keyword field, and the tags
    and their two forms as written (details["written"])."""
    flat, hierarchical = core_fields.expand_tag_fields(tags)
    return file_changes.Plan(after=core_fields.keyword_fields(flat, hierarchical), detail=(tags, flat, hierarchical))


def _tags_held(held):
    return vocabulary.extract_tags({field: held.get(field) for field in core_fields.TAG_SOURCE_FIELDS})


def keywords_planner(library, edit):
    """The `plan_one` of a write of keywords (file_changes.write_fields) whose photos each get their own change: `edit(path, held)`
    gives the (tags to add, tags to take off) for a photo that holds the tags `held`. Each write replaces the photo's whole keyword
    set, in the file's order with what is added after (a set's order changed from run to run, and a file holding every tag already
    was written again for its order)."""
    def plan_one(path, held):
        held_tags = list(_tags_held(held))
        add, remove = edit(path, held_tags)
        tags = [tag for tag in dict.fromkeys(held_tags + list(add)) if tag not in set(remove)]
        return _keywords_plan(tags)
    return plan_one


def _change_each(library, plan, fields, operation, files_only=False, persons=None, stop_at_first_error=True,
                 unpooled=None, on_planned=None, group=None, faces_follow=False):
    """Write each photo in `plan` -- (path, tags to add, tags to take off) -- as one change
    of photo files (tagpup.services.file_changes): planned from what every file holds,
    committed, then written a file at a time, each recorded in its row as it is marked
    done. The change can be undone.

    Each write replaces the photo's whole keyword set, so it starts from what the file
    holds now -- never from a cache that may be cold or an index that may never have
    seen the photo. People are written as the tags they are filed under, and the index
    is told what was written. A file changed outside between the plan and its write is
    a conflict, reported and not overwritten.

    Stops at the first photo that cannot be read or written, which is the error; the
    photos before it keep their changes (unless not `stop_at_first_error`: each such photo is an error and the others
    are written). details: `written`, path -> (tags, flat,
    hierarchical) for each photo written, and `change`. With `files_only` (photos of folders
    the library does not hold: tagpup.services.file_only) the files are written and nothing
    else is: no journal change (`change` is None), no row.

    `persons` ({paths.key(path): tags that are people}): of what is added, a person the file already names
    is left out -- by the id of their node (two people called alike are two: vocabulary.names_same_person) --
    read from the file here, under the lock, as the page leaves out one the photo already has. `group`: the token
    the change's summary carries (change_each).
    """
    known = taxonomy.people_vocabulary(library.path) if persons else None
    wanted = {paths.key(path): (add, remove) for path, add, remove in plan}

    def edit(path, held_tags):
        add, remove = wanted[paths.key(path)]
        mine = (persons or {}).get(paths.key(path), ())
        return [tag for tag in add
                if not (tag in mine and any(vocabulary.names_same_person(known, tag, there) for there in held_tags))], remove

    plan_one = keywords_planner(library, edit)

    if files_only:
        return file_only.write_fields(fields, [path for path, _a, _r in plan], KEYWORD_READ, plan_one,
                                      stop_at_first_error=stop_at_first_error)
    return file_changes.write_fields(library, operation, fields, [path for path, _a, _r in plan],
                                     KEYWORD_READ, plan_one,
                                     summary={"photos": len(plan), **({journal.GROUP: group} if group else {})},
                                     stop_at_first_error=stop_at_first_error, unpooled=unpooled,
                                     on_planned=on_planned, faces_follow=faces_follow)


@roots_service.canonical_args("photo_paths")
def replace_tag(library, photo_paths, old, new, fields):
    """Rename the tag `old` to `new` -- and every tag under it -- on each photo in
    `photo_paths`, or take it off without `new`: in the file, then in the index.

    Renaming or deleting a node of the tag tree, merging one tag into another and
    renaming a person all come here. Each photo is written through the one keyword
    writer and recorded through the one recorder,
    as a bulk edit is: this used to write its own rows, recording two of the keyword
    fields and not the file's new mtime, so a renamed tag's photos were re-read on every
    scan and a stale IPTC:Keywords was re-derived straight back into the tags.

    Each photo's keywords are read from its file first. The write replaces the whole
    keyword set, and the index can lag the file: starting from the index's copy dropped
    a keyword written elsewhere since, and wrote back one taken off elsewhere (finding
    #30). A photo whose file does not carry the tag is left alone, and its row, which
    said it did, is made to say what the file holds.

    attempted: the photos the index has a row for. changed: the files rewritten, as one
    change of photo files (tagpup.services.file_changes), which can be undone. A photo not
    carrying the tag is skipped; one that could not be read or written, or that changed
    outside between the plan and its write, is an error.
    """
    rows = photos.read_tags(library.path, photo_paths)
    def plan_one(path, held):
        new_tags, changed = vocabulary.retag(_tags_held(held), old, new)
        if not changed:
            # Its row is made to say what the file holds (file_changes.write_fields).
            return file_changes.skip("does not carry the tag")
        return _keywords_plan(new_tags)

    operation = "rename tag" if new else "remove tag"
    # A photo whose file is gone (or whose root is not there) carries nothing to rewrite: skipped, so it does not hold the tree
    # back. One that is there and cannot be written (a share that does not answer, a locked file) is an error that does.
    present, gone = leave_out_missing([path for path, _t, _r in rows])
    # The tag tree's rewrite has no cap (owner, 2026-10-11): it has progress, and Cancel, as every batch.
    result = file_changes.write_fields(library, operation, fields, present, KEYWORD_READ, plan_one,
                                       summary={"photos": len(present)}, uncapped=True)
    result.skipped.extend(gone)
    return result
