"""Actions on photo files, and reading a folder of them for the page."""
import collections
import contextlib
import functools
import json
import logging
import os
import threading
import time
import zipfile
import re
import sqlite3

from tagpup.core import dates, fields as core_fields, paths, photo_meta, renaming, validation, vocabulary
from tagpup.core import library as core_library
from tagpup.core.result import CONFLICT, SHARE_AWAY, Conflict, NotFound, Refused, Result, Unavailable
from tagpup.files import convertible, field_values, images, names, recycle_bin, shares, thumbs, video_frames
from tagpup.services import batches, clip_makings, file_changes, file_only, job_runs, libraries, rotation, thumbnails
from tagpup.services import roots as roots_service
from tagpup.services import settings as library_settings
from tagpup.store import db, faces, file_journal, generations, photos, taxonomy
from tagpup.store import journal as store_journal
from tagpup.store import roots as store_roots
from tagpup.store import folders as store_folders
from tagpup.store import library_view as store_view

logger = logging.getLogger(__name__)

#: Photos read from disk in one ExifTool call. A folder of thousands is read in these.
READ_BATCH = 500


# ---- A folder, as the page sees it --------------------------------------------------------

_DERIVE = object()


def date_fields(raw_meta, path, media, year=_DERIVE):
    """(year as shown, Date Taken) of a photo by the one rule a page record and a record patched after a save share;
    `year` is the one an index row already holds, derived from the metadata when not given."""
    if year is _DERIVE:
        year = dates.photo_year(raw_meta, path, media)
    return dates.shown_year(None if year is None else str(year)), dates.date_taken(raw_meta, path, media)


def page_record(path, meta, mtime=0.0, size=0):
    """One photo as the TagPup page reads it, from what was read of it: `meta` is a
    record from the file reader or an index row (tags, people, captions, raw_metadata).

    "path" is the stored spelling whatever the caller had, so the browser only ever
    sees one spelling of a photo and hands back the one the index uses. `taken` is when
    it was taken as the library records it, which the page reads rather than fields of
    its own (docs/findings.md, #67). This was scripts/metadata.build_photo_ui_record.
    """
    path = paths.stored(path)
    raw_meta = meta.get("raw_metadata", {})
    # 'photo' or 'video', as the index gives a row its kind (images.kind_of, photos.kind): what it is dated by as well.
    media = images.kind_of(path)
    year, taken = date_fields(raw_meta, path, media, meta["year"] if "year" in meta else _DERIVE)
    gear = photo_meta.gear(raw_meta)
    title, caption = _texts(raw_meta)
    record = {
        "path": path,
        "filename": os.path.basename(path),
        "tags": meta.get("tags", []),
        "people": meta.get("people", []),
        # The title by the one rule the save compares by (fields.title_of over what the file holds), never the
        # stored `captions`, whose order is the indexer's of the day: a row stored before the title came first showed
        # its Description while the save read its Title, and every save of it was refused as changed on disk (#2582).
        "title": title,
        # Its caption by the one rule (fields.caption_of over what the file holds): "" while its Description is the
        # title shown, so no text is shown twice.
        "caption": caption,
        "mtime": mtime,
        "size": size,
        "year": year,
        "taken": taken,
        "raw_metadata": raw_meta,
        # The camera and lens it was taken with, named as a search finds them (photo_meta.gear): "" for what the
        # metadata does not say, which the panel shows as nothing.
        "camera": gear.camera or "",
        "lens": gear.lens or "",
        # A library card carries the kind as well: the page plays a video and draws it by its poster, never asks
        # /api/photo-file for it (media.js, grid.js).
        "media": media,
        # What a save may change of it, by name (field_values.writes): the page offers no other edit of it.
        "writes": list(field_values.writes(path)),
    }
    if meta.get("read_error"):
        # ExifTool could not read it: it shows as holding nothing, which a save must not take for what the file holds.
        record["unreadable"] = True
        record["read_error"] = meta["read_error"]
    return record


def _texts(raw_meta):
    """(title, caption) of a photo as the page shows them, from its raw metadata: fields.title_of and fields.caption_of,
    the one rule of each; page_record's, and a record's kept after a save (rederive_texts)."""
    return core_fields.title_of(raw_meta), core_fields.caption_of(raw_meta)


def file_stamp(path):
    """(mtime, size) of the file at `path` as it is now, or None when there is none, it cannot be read, or its share does
    not answer (tagpup.files.shares.known_stamp): the look at a file for the pages and the jobs, which may not import
    tagpup.files. With folder_state, subfolders and folder_contents, their one door to tagpup.files.shares."""
    return shares.known_stamp(path)


def folder_state(folder):
    """"there", "gone" or "unanswered" (a network share's that did not answer in time) of `folder` now
    (tagpup.files.shares.folder_state): the look at a folder for the pages and the jobs."""
    return shares.folder_state(folder)


def share_unnamed(sentence):
    """`sentence`, a refusal's or an Unavailable's, naming no network share (tagpup.files.shares.unnamed): what a person
    at a remote door is told of a share that did not answer."""
    return shares.unnamed(sentence)


def folder_refusal(folder, state=None):
    """None when `folder` is a folder now; else a Result refused with the one sentence of why, 503's for a share that did
    not answer (tagpup.files.shares.folder_refusal): the refusal of a folder for the pages, the jobs and the CLI."""
    return shares.folder_refusal(folder, state)


def kept_folder_refusal(folder):
    """None unless `folder` is in the TagPup bin; else the Result refusing it (tagpup.files.shares.bin_refusal): the
    ask, with no look at the disk, of a route whose folder may be gone."""
    return shares.bin_refusal(folder)


def file_refusal(path):
    """None when there is a file at `path` now; else a Result refused with the one sentence of why, 503's for a share
    that did not answer, never "not there" (tagpup.files.shares.file_refusal): the refusal of one photo for the routes."""
    return shares.file_refusal(path)


#: make_folder's refusals.
NO_FOLDER_NAME = "Name the new folder."
NOT_A_FOLDER_NAME = "%s is not a name Windows takes for a folder: try %s."
NOT_THE_LIBRARYS = "A folder is made only where the library holds folders: choose a folder it holds, or one above them."
FOLDER_TAKEN = "There is a folder named %s in %s already: choose another name, or import into that one."
PARENT_GONE = "%s is not there: choose the folder to make the new one in."
NOT_MADE = "The folder could not be made: %s"
PARENT_IS_A_GALLERY = ("%s holds photos of its own: a new folder is made inside a folder that holds none (a year folder), "
                       "never inside a gallery.")
PARENT_IGNORED = ("%s is one of the library's ignored folders: add it to the library from the Library page first, "
                  "or choose another folder to make the new one in.")


def folder_to_make(library, parent, name):
    """make_folder's rules of the folder `name` in `parent` (a path) for `library`, asked of the names and the library
    alone: nothing looked at on the disk, nothing made. A Result with details `folder` (as stored), the folder
    make_folder would make; refused for a name Windows would change (renaming.safe_file_name: its characters, a trailing
    dot or space, a device's name) or none, a folder that would be in the TagPup bin or the bin's own name
    (shares.bin_refusal), a parent under which the library holds nothing (store.folders.holds_within)
    or one it ignores, or one holding photos or clips directly (a gallery: store.folders.of_one). What a gathering named with a new folder is checked by (gatherings.create) before its first Save
    makes it."""
    result = Result(attempted=1)
    name = name.strip() if isinstance(name, str) else ""
    if not name or not name.strip(" ."):
        result.refuse(NO_FOLDER_NAME)
        return result
    safe = renaming.safe_file_name(name)
    if safe != name:
        result.refuse(NOT_A_FOLDER_NAME % (name, safe or "another"))
        return result
    if not isinstance(parent, str) or validation.problem("folder", parent):
        result.refuse(PARENT_GONE % parent if isinstance(parent, str) and parent else NOT_THE_LIBRARYS)
        return result
    parent = paths.stored(parent)
    in_bin = shares.bin_refusal(paths.stored(os.path.join(parent, name)))
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        within = store_folders.holds_within(conn, parent)
        ignored = within and store_folders.is_ignored(parent, store_folders.ignored(conn))
        gallery = within and bool(store_folders.of_one(conn, parent).rows)   # a clip counts as a photo
    finally:
        conn.close()
    if not within:
        result.refuse(NOT_THE_LIBRARYS)
        return result
    if in_bin is not None:   # named as the bin's folder is: the next delete there would find a folder not TagPup's
        return in_bin
    if gallery:   # a gallery inside a gallery breaks the library's layout (DECISIONS 2026-12-19)
        result.refuse(PARENT_IS_A_GALLERY % parent)
        return result
    if ignored:   # the add would take the ignore off and walk its subtree: the owner's to do, from the Library
        result.refuse(PARENT_IGNORED % parent)
        return result
    result.details["folder"] = paths.stored(os.path.join(parent, name))
    return result


def make_folder(library, parent, name):
    """Make the folder `name` in `parent` (a path) for `library`: one level, nothing else made (tagpup.files.shares
    .make_folder, bounded as every look). A Result: `changed` 1 with details `folder` (as stored) when made; refused,
    nothing made, for a name or parent folder_to_make refuses, a parent not there, its share not answering (SHARE_AWAY,
    503), any other refusal of the disk's -- and for a name taken (CONFLICT, 409), details `folder` that one, so two
    asks make one folder and the page may import into it."""
    result = folder_to_make(library, parent, name)
    if result.refused:
        return result
    folder = result.details.pop("folder")
    parent, name = paths.stored(parent), name.strip()
    try:
        made = shares.make_folder(folder)
    except OSError as e:
        result.refuse(NOT_MADE % (e.strerror or e))
        return result
    if made == "unanswered":
        return shares.folder_refusal(parent, "unanswered")
    if made == "gone":
        result.refuse(PARENT_GONE % parent)
        return result
    result.details["folder"] = folder
    if made == "taken":
        result.refuse(FOLDER_TAKEN % (name, parent), CONFLICT)
        return result
    result.changed = 1
    return result


def subfolders(folder):
    """The names of the folders `folder` holds, in its listing's order (tagpup.files.shares.listing, waited for on a
    share), none a walk never goes into (images.NEVER_WALKED: the TagPup bin's, an appliance's); None when its share did
    not answer. Raises the listing's OSError. What the folder pickers list."""
    listed = shares.listing(folder)
    if listed is shares.UNANSWERED:
        return None
    return [entry.name for entry in listed if entry.is_dir() and paths.name_key(entry.name) not in images.NEVER_WALKED]


def folder_contents(folder):
    """(the names of the folders `folder` holds that a walk goes into -- not a link or a junction (images.walks_into),
    as an index of the folder above walks --, how many photos and clips it holds directly (images.is_media)), in its
    listing's order, from one listing (tagpup.files.shares.listing, waited for on a share): counted by the entries' names
    and kinds, which a listing on Windows carries, no file stat'd. None when its share did not answer. Raises the
    listing's OSError (FileNotFoundError or NotADirectoryError: not there). What the Folders tab marks a folder by
    (tagpup.services.folder_marks); subfolders is the folder pickers'."""
    listed = shares.listing(folder)
    if listed is shares.UNANSWERED:
        return None
    walked, media = images.split_listing(listed)
    return [entry.name for entry in walked], len(media)


def changed_on_disk(path, stamp):
    """Is the file at `path` other than the one a page's record was built from, `stamp` = (mtime, size)? The row
    comparison the folder scan trusts a row by (store.photos.describes); a file that is gone is changed."""
    return not photos.describes(stamp[0], stamp[1], file_stamp(path))


def read_file(library, path, fields, stamp=None):
    """The page record of one photo read from its FILE with ExifTool, as the folder scan reads a photo whose row
    does not describe it (the library's people vocabulary told to the reader). mtime and size are the file's:
    `stamp`, (mtime, size), when the caller has just taken it."""
    stamp = stamp or file_stamp(path) or (None, None)
    return _read(library, [(path, stamp[0], stamp[1])], fields)[paths.key(path)]


def taken_order(record):
    """The folder view's order for a page record: when it was taken, then file time."""
    return dates.date_taken_sort_key(record.get("raw_metadata", {}), record.get("path"), record["media"],
                                     record.get("mtime", 0.0))


@roots_service.canonical_args("folder")
def scan_stamp(library):
    """What the library's photos and tag tree were at this moment, to be taken BEFORE a scan and kept with it
    (tagpup.web.tagpup_routes.FolderCache): the photos and taxonomy counters that the triggers move for a write from any
    process -- this server, an index, a CLI `sync --apply` or undo, a snapshot restore, a tree edit (a file read
    from disk is told the tree's people) -- and that a move of a root moves (generations' salt), so a scan kept past one
    is read again. None when the library cannot be read just now: a scan is then kept as it was, and a scan of an
    unreadable library fails by itself."""
    try:
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            return generations.values(conn, ("photos", "taxonomy"))
        finally:
            conn.close()
    except Exception as e:
        logger.warning("Could not read the library's generations for a folder scan: %s", e)
        return None


def scan_folder(library, folder, fields):
    """The photos under `folder`, at any depth, as page records keyed by paths.key:
    opening a folder in TagPup.

    A photo whose index row matches the file's mtime and size is taken from the row;
    the rest are read with ExifTool, in batches. A row with no stamp -- made for a
    photo Suggest saw but the index never read -- is read now (docs/findings.md, #94).
    The reader is told what the library says about people, as the indexer is; the
    server's scan used the default face roots alone.

    A clip is listed beside the photos (`media` 'video'). One the index has recorded carries its row's `id` and `thumb`,
    its poster by id (thumbnails.url, as a library card's): the only way a clip's picture is served, made by B1's bounded
    ffmpeg runs, so a folder of fifty clips is not fifty at once. One the index has not recorded has neither, and the
    page shows it a placeholder until the next open after the index records it (the photos counter moved: scan_stamp).
    """
    folder = paths.stored(folder)
    listed = images.stamps_under(folder)
    if not listed:
        return {}

    known = _rows_under(library, folder)
    found, to_read = {}, []
    for key, (file, mtime, size) in listed.items():   # the stamps the listing gave: no look at each file (#2104)
        row = known.get(key)
        if row and photos.describes(row["mtime"], row["size"], (mtime, size)):
            found[key] = page_record(row["path"], row, mtime, size)
        else:
            to_read.append((file, mtime, size))

    if to_read:
        logger.info("Scan found %d new/modified files in %s. Running ExifTool...", len(to_read), folder)
        try:
            found.update(_read(library, [(f, mt, sz) for f, mt, sz in to_read], fields))
        except Exception as e:
            logger.error("Error running ExifTool during scan: %s", e)
    return _with_posters(found, known)


def _rows_under(library, folder):
    """{paths.key: what the index holds of it} of each photo and clip under `folder` (photos.rows_under): what
    scan_folder trusts a row by, and a recorded clip's id. Empty, logged, when the library cannot be read: the folder
    is then read from its files, and a clip shows its placeholder."""
    known = {}
    try:
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            for path, mtime, size, tags, people, captions, raw_meta, photo_id, kind in photos.rows_under(conn, folder):
                known[paths.key(path)] = {
                    "path": paths.stored(path), "mtime": mtime, "size": size, "id": photo_id, "kind": kind,
                    "tags": json.loads(tags) if tags else [],
                    "people": json.loads(people) if people else [],
                    "captions": json.loads(captions) if captions else [],
                    "raw_metadata": json.loads(raw_meta) if raw_meta else {},
                }
        finally:
            conn.close()
    except Exception as e:
        logger.warning("Failed to query index DB for folder scan cache: %s", e)
    return known


def _with_posters(found, known):
    """`found`, each clip the index has recorded (`known`, _rows_under) given its row's `id` and `thumb`, its poster by
    id: the one place a folder's clip gets the picture the page draws it by (scan_folder)."""
    for key, record in found.items():
        row = known.get(key)
        if row and row["kind"] == "video":
            # Its poster is stamped by the file as listed: the cache keys a poster by the file's stamp, not the row's.
            record["id"] = row["id"]
            record["thumb"] = thumbnails.url(row["id"], record["mtime"])
    return found


def _read(library, files, fields):
    """{paths.key: page record} of `files`, each (path, mtime, size), mtime and size the
    reader's when None, read by the library's reader (Fields.whole) in batches of READ_BATCH."""
    people = taxonomy.people_vocabulary(library.path)
    found = {}
    for start in range(0, len(files), READ_BATCH):
        batch = files[start:start + READ_BATCH]
        for (file, mtime, size), meta in zip(batch, fields.whole([f for f, _, _ in batch], people=people)):
            found[paths.key(file)] = page_record(
                file, meta, meta["mtime"] if mtime is None else mtime, meta["size"] if size is None else size)
    return found


def people_of_each(library, tags_of):
    """{path: everyone in it} of each photo `tags_of` names ({path: the tags it holds now}), by its keywords and its named
    faces (tagpup.core.vocabulary.people_in_photo), the library read once: its people and each photo's named faces through
    one connection, for the photos a write just wrote (tagpup.web.tagpup_routes.records_written: a chunk of a bulk edit)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        known = taxonomy.people_vocabulary(conn=conn)
        return {path: vocabulary.people_in_photo(tags, faces.face_refs(path, conn=conn), known)
                for path, tags in tags_of.items()}
    finally:
        conn.close()


def record_written(record, path, tags, people, flat, hierarchical, dates_written=None, texts_written=None):
    """Bring a page record up to date with the keywords just written to its photo: its
    tags, every keyword field of its raw metadata, and its people (`people`, people_of_each's for those tags: read once for
    every record of the photo); with `dates_written` ({field: value}, the save's
    `details["dates"]`), the date fields it wrote (fields.record_fields); with `texts_written` (the save's
    `details["texts"]`), the title and caption fields it wrote, and its title and caption by page_record's rule.

    Every keyword field, not just the XMP pair: the page re-derives tags from the raw
    metadata, and a stale IPTC:Keywords brought a removed tag straight back.
    """
    raw_meta = core_fields.record_keyword_fields(record.setdefault("raw_metadata", {}), flat, hierarchical)
    record["tags"] = list(tags)
    record["people"] = list(people)
    if dates_written:
        core_fields.record_fields(raw_meta, dates_written)
        rederive_dates(record, path)
    if texts_written is not None:
        core_fields.record_fields(raw_meta, texts_written)
        rederive_texts(record)
    return raw_meta


def rederive_dates(record, path):
    """The date-derived fields of a page record (its `year` and `taken`) by page_record's own rule from its raw metadata
    as patched: the one place a record kept after a save takes the dates the file holds now (#3320, #3321)."""
    record["year"], record["taken"] = date_fields(record["raw_metadata"], path, images.kind_of(paths.stored(path)))


def rederive_texts(record):
    """The title and caption of a page record by page_record's own rule (_texts) from its raw metadata as patched: the one
    place a record kept after a save takes the title and caption the file shows now. A save writes the title fields
    alone, and a title cleared over a Description shows that Description as the title (#3719)."""
    record["title"], record["caption"] = _texts(record["raw_metadata"])


#: What page_copy refuses a photo whose file is not there with: the request named the photo, so its path is not said
#: back (at a remote door it would name the share and its folders).
NO_FILE = "The photo's file is not there."


#: The sizes, in pixels on a photo's long side, the pages ask a copy at (web/: a folder's grid 300, the photo panel 800,
#: the phone's Photo screen 1024, Today's and an album's headers, the slideshow's SIZES, the Faces page's 512 and 1024,
#: Looked at's 240): a copy is made at these alone (page_size), so the copies a person can have made of a photo are
#: these few, each the browser keeps a day. tests/test_the_pages_ask_copies_at_the_servers_sizes.py reads the pages'
#: sizes and holds them equal to this list. A program's sizes are PROGRAM_SIZES'.
PAGE_SIZES = frozenset((240, 300, 512, 800, 1024, 1080, 1280, 1600, 2048, 2560, 3200, 3840))
#: The sizes a program that is not a page asks /api/photo-file at, kept whatever the pages come to ask: 2048, a picture
#: frame's sync at this PC's door.
PROGRAM_SIZES = frozenset((2048,))
#: Why a copy at any other size is not made: a 400.
NOT_A_PAGE_SIZE = "A photo's copy is made only at the sizes the pages show it at."


def page_size(asked):
    """The long side a request's copy of a photo is made at, `asked` as the request sent it: None (no size, or an empty
    one) for the file itself; else one of PAGE_SIZES or PROGRAM_SIZES, or Refused NOT_A_PAGE_SIZE for anything else (another number, no
    number at all)."""
    if not asked:
        return None
    try:
        size = int(asked)
    except ValueError:
        raise Refused(NOT_A_PAGE_SIZE) from None
    if size not in PAGE_SIZES | PROGRAM_SIZES:
        raise Refused(NOT_A_PAGE_SIZE)
    return size


#: Decodes worked on at once at each remote address (a photo's copy made, a clip's header read by ffprobe; decoding): a
#: few, so copies asked at one address hold a few of this PC's cores and never another address's turns. This PC's own
#: door takes no turn of them: its pages are bounded by its own server's threads (tagpup.web.app, by_port).
DECODES_AT_A_DOOR = 3
#: Of them, one person's at once across the remote addresses; their next waits its turn.
DECODES_A_PERSON = 2
#: How long a decode waits its turn at most: past it the request is told BUSY.
DECODE_WAIT_SECONDS = 10
#: What a decode that found no turn in DECODE_WAIT_SECONDS is told: 503 with Retry-After, never as an update. The
#: sentence tagpup.web.app's BUSY says for a request past its address's share, so nobody is told which turn held.
BUSY = "TagPup is busy just now: try again in a moment"


#: Whose turn a public link's picture is made on, in place of a person: (A_LINK, the link's id). Never its asker's
#: address, which a stranger changes (share_links.PICTURE_RATE counts that).
A_LINK = "link"


class _Decodes:
    """The decodes under way at the remote addresses (decoding): how many at each address, of each person's (a public
    link's as one person's), of all the links' together, and what is being made."""

    def __init__(self):
        self._turn = threading.Condition()
        self._at = collections.Counter()        # address -> decodes under way there
        self._of = collections.Counter()        # person id -> their decodes under way
        self._links = collections.Counter()     # address -> the links' decodes under way there, together
        self._making = set()                    # the pictures being made on a turn that named one
        self._asking = collections.Counter()    # (address, link) -> its requests waiting for a turn there

    @contextlib.contextmanager
    def turn(self, door, person, making=None, wait=None):
        a_link = isinstance(person, tuple) and person[0] == A_LINK

        def another_link_waits():
            return any(at == door and link != person and not self._of[link] for at, link in self._asking)

        def free():
            return (self._at[door] < DECODES_AT_A_DOOR and self._of[person] < DECODES_A_PERSON
                    and not (a_link and self._links[door] >= DECODES_AT_A_DOOR - 1)
                    and not (a_link and self._of[person] and another_link_waits())
                    and (making is None or making not in self._making))
        with self._turn:
            if a_link:
                self._asking[door, person] += 1
            try:
                if not self._turn.wait_for(free, DECODE_WAIT_SECONDS if wait is None else
                                           min(wait, DECODE_WAIT_SECONDS)):
                    raise Unavailable(BUSY)
            finally:
                if a_link:
                    self._asking[door, person] -= 1
                    if not self._asking[door, person]:
                        del self._asking[door, person]
                    self._turn.notify_all()
            self._at[door] += 1
            self._of[person] += 1
            self._links[door] += a_link
            if making is not None:
                self._making.add(making)
        try:
            yield
        finally:
            with self._turn:
                self._at[door] -= 1
                self._of[person] -= 1
                self._links[door] -= a_link
                self._making.discard(making)
                self._turn.notify_all()


_DECODES = _Decodes()


def decoding(door, person, making=None, wait=None):
    """A turn to decode at the remote address `door` (accounts.PUBLIC_DOOR or the private address's) for `person` (an id):
    entered once that address has fewer than DECODES_AT_A_DOOR under way and the person fewer than DECODES_A_PERSON, held
    until the block ends however it ends (a share gone mid-read included). Raises Unavailable BUSY when no turn came in
    DECODE_WAIT_SECONDS, or in `wait` seconds where that is less. One for the process: the addresses' requests are all its server's.

    A public link's pictures take these turns too, its `person` (A_LINK, id): the links together hold at most one turn
    fewer than an address has, so a person signed in there always finds one; a link holding one already takes no other
    while another link with none waits at that address, so one busy link never keeps them all. `making` names the picture the turn makes
    and keeps: the next turn to name it waits for this one to end, then finds it kept."""
    return _DECODES.turn(door, person, making, wait)


#: A copy at least this long on its long side, in pixels, or at least FULL_SHARE of the photo's long side, is the photo
#: full-size: a download, as the file itself is; a smaller one is a view (owner, 2026-12-31).
FULL_SIDE, FULL_SHARE = 2560, 0.8


def full_size(copy):
    """Whether `copy` (an images.Copy: its long side and its photo's) is the photo full-size, FULL_SIDE or more on its long
    side or FULL_SHARE of the photo's or more: a download, as the file itself is; smaller, a view. A photo whose row holds
    no size (images.kept_copy: a photo Suggest added and the index never read) is asked FULL_SIDE alone. The one rule a page's copy
    (page_copy), its thumbnail (tagpup.web.tagpup_routes.photo_thumb) and a public link's picture
    (tagpup.services.share_links.picture) are counted by."""
    return copy.side >= FULL_SIDE or copy.photo_side is not None and copy.side >= FULL_SHARE * copy.photo_side


def page_copy(photo_path, max_size=None, upright=True):
    """(bytes, content type, whole) of a photo for a page: the file itself, or with `max_size`
    a JPEG no larger than that on a side -- turned upright by its Orientation when
    `upright`. A copy that cannot be made falls back to the file. `whole` is what was sent, said here alone: True for the
    file itself (its fallback too) and for a copy full-size (full_size), False for a smaller one (what tagpup.web.bytes_served counts a download or a view; never the
    request's size).

    Refused for a file the servers do not send: the path is the page's to name. A file on a share that did not answer,
    or one there that cannot be read, is Unavailable, try again (shares.reachable_stamp), never NotFound.
    """
    if not images.is_servable(photo_path):
        raise Refused("Forbidden: Invalid file type requested")
    if paths.in_bin(photo_path):
        raise NotFound(paths.IN_THE_BIN)
    if shares.reachable_stamp(photo_path) is None:
        raise NotFound(NO_FILE)
    if max_size:
        try:
            copy = images.smaller_copy(photo_path, max_size, upright)
            return copy, "image/jpeg", full_size(copy)
        except Exception as e:
            logger.warning("Could not make a smaller copy of %s: %s", photo_path, e)
    with open(photo_path, "rb") as f:
        return f.read(), images.content_type(photo_path), True


#: The most bytes one answer to a range of a video sends (tagpup.web.responses.ranged): a browser playing a video asks
#: `bytes=N-` and asks again from where an answer ended, so a cap keeps one request from holding one of the server's
#: threads (waitress has 16) and its buffer for the length of a whole film.
VIDEO_SPAN = 4 * 1024 * 1024
#: The bytes read from a video's file at a time (shares.read_span), each read opening and closing the file.
VIDEO_READ = 1024 * 1024

#: A video as /api/video-file answers it: its native path, and the stamp (size, mtime) its bytes are read against.
Video = collections.namedtuple("Video", "path size mtime content_type")

#: Why a video's bytes are not read while a delete of its file is under way (recycle_bin.being_deleted): a 409.
BEING_DELETED = "This video is being deleted."
#: Why a path that names no clip by its name (images.is_clip) is not served as one: a 400, and its file is not looked at.
NOT_A_CLIP = "This file is not a video."


#: What a public link answers for a photo whose picture cannot be given: never its path.
NO_PUBLIC_PICTURE = "This picture cannot be shown"
PUBLIC_PICTURE_AWAY = "This picture cannot be reached just now. Try again in a moment."


def public_copy(photo_path, small=False, side=None):
    """The JPEG a public link gives of the photo at `photo_path` (images.public_copy; `small`, its grid's; `side`, at
    most so many pixels, a passcode door's), never the file itself: NotFound
    for a file that is not there, not a photo or does not decode; Unavailable when its network share does not answer
    (shares.file_refusal). No sentence names the path."""
    if not images.is_photo(photo_path):
        raise NotFound(NO_PUBLIC_PICTURE)
    refusal = shares.file_refusal(photo_path)
    if refusal is not None:
        if refusal.refused_kind == SHARE_AWAY:
            raise Unavailable(PUBLIC_PICTURE_AWAY)
        raise NotFound(NO_PUBLIC_PICTURE)
    try:
        return images.public_copy(photo_path, side or (images.PUBLIC_GRID_SIDE if small else images.PUBLIC_SIDE))
    except OSError as e:
        logger.warning("A public link's picture could not be made: %s", type(e).__name__)
        raise NotFound(NO_PUBLIC_PICTURE) from None


def _from_index(library, work):
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return work(conn)
    finally:
        conn.close()


def shared_photos(library, photo_ids):
    """[(id, document_id)] of `photo_ids`, in their order, that are photos and not clips: what a public link freezes
    (tagpup.services.share_links.make). The document id stays with the photo through a rename or a move."""
    found = _from_index(library, lambda conn: photos.photo_documents(conn, list(photo_ids)))
    return [(photo_id, found[photo_id]) for photo_id in photo_ids if photo_id in found]


def shared_row(library, photo_id):
    """(document_id, native path, mtime, size, (width, height)) of photo `photo_id`, a photo and not a clip, or None: one
    read by primary key, nothing of its file (what a public link's picture is kept by, and the size of the picture it
    is made from). paths.RootsError for a photo under a root this machine does not place."""
    row = _from_index(library, lambda conn: photos.stamped_row(conn, photo_id))
    return None if row is None or row[2] != "photo" else (row[5], row[1], row[3], row[4], (row[6], row[7]))


def photo_path(library, photo_id, withheld=None):
    """The native path of photo `photo_id` of `library`, a photo and not a clip (photos.kind): what /api/photo-file
    serves a request naming its photo by id (tagpup.web.responses.photo). Raises NotFound -- with its sentence -- for an
    id the library has no photo of, and for a clip's (its picture is its poster, by thumbnails.url);
    paths.RootsError for a photo under a root this machine does not place. Whether its file is there is page_copy's. A
    photo a viewer is not shown (`withheld`, tagpup.web.state.withheld) is no photo to them."""
    row = None
    if 0 < photo_id < 2 ** 63:   # an id SQLite cannot hold names no photo: a sentence, not an overflow
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            row = None if store_view.withholds(conn, withheld, photo_id) else photos.path_and_kind(conn, photo_id)
        finally:
            conn.close()
    if row is None or row[1] == "video":
        raise NotFound("There is no photo %d in this library." % photo_id)
    return row[0]


def video(library, photo_id, withheld=None):
    """The Video of photo `photo_id` of `library`. Raises NotFound -- with its sentence -- for an id the library has no
    photo of, one that is a photo and not a video (photos.kind), and one whose file is not there; Unavailable when the
    file is on a share that is away or refuses to be read (shares.reachable_stamp: a 503, try again);
    paths.RootsError for a video under a root this machine does not place; Conflict (BEING_DELETED) while a delete of its
    file is under way (recycle_bin.being_deleted), from the panel's Delete or a bulk Delete, in any library holding it. A
    clip a viewer is not shown (`withheld`, photo_path's) is no video to them."""
    row = None
    if 0 < photo_id < 2 ** 63:   # an id SQLite cannot hold names no photo: a sentence, not an overflow
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            row = None if store_view.withholds(conn, withheld, photo_id) else photos.path_and_kind(conn, photo_id)
        finally:
            conn.close()
    if row is None or row[1] != "video":
        raise NotFound("There is no video %d in this library." % photo_id)
    return video_at(row[0], "The file of video %d is not there." % photo_id)


def video_at(path, gone="This video's file is not there."):
    """The Video of the clip at `path`: the one rule for which clip a path names and whether its bytes may be served,
    whether the path is a library's row's (`video`) or the page's, for a clip of a folder no library holds (Organize of
    a folder before it is indexed; DECISIONS 2026-12-04, A CLIP IS PLAYED AND CONVERTED BY PATH). Refused for a path that
    names no clip by its name (images.is_clip, as the index gives a row its kind), its file not looked at; Conflict
    (BEING_DELETED) while a delete of its file is under way (recycle_bin.being_deleted, by paths.key: however the path is
    spelled); Unavailable when its share is away or the file refuses to be read (shares.reachable_stamp: one bounded
    look, a 503); NotFound, saying `gone`, when its file is not there."""
    if not images.is_clip(path):
        raise Refused(NOT_A_CLIP)
    if recycle_bin.being_deleted(path):
        raise Conflict(BEING_DELETED)
    if paths.in_bin(path):
        raise NotFound(paths.IN_THE_BIN)
    stamp = shares.reachable_stamp(path, "video")
    if stamp is None:
        raise NotFound(gone)
    return Video(path, stamp[1], stamp[0], images.content_type(path))


#: Seconds ffprobe may take to say what a clip holds (clip_plan): its header, read once; past it, killed with its tree.
PLAN_SECONDS = 20


def clip_plan(found, find_ffmpeg):
    """What the clip `found` (a Video: `video`, by a library's id, or `video_at`, by its path) needs before a browser
    plays it, as /api/clip/convert-plan answers it: {"action", "sentence"}, tagpup.files.convertible's plan of what
    ffprobe finds in it (video_frames.streams, one run within PLAN_SECONDS; `find_ffmpeg` is
    tagpup.config.locate_ffmpeg). Raises Unavailable with ffprobe's sentence when it could not be read just now (its
    share away, the deadline passed, ffmpeg gone); Refused with it when ffprobe cannot read the file as a video. Reads
    the file's header; writes nothing."""
    tools = find_ffmpeg()
    if tools.problem:
        raise Unavailable(tools.problem)
    held = video_frames.streams(tools, found.path, PLAN_SECONDS)
    if held.problem:
        raise (Refused if held.whose == video_frames.THE_FILE else Unavailable)(held.problem)
    plan = convertible.plan_for(os.path.splitext(found.path)[1], held.video, held.audio)
    return {"action": plan.action, "sentence": plan.reason, "replaces": convertible.REPLACES[plan.action],
            "copy": convertible.plays_from_a_copy(held.video)}


#: What /api/clip/playable-copy and /api/video-file's `copy=playable` say (docs/plans/hevc-playable-copy.md, H2b).
NO_COPY = "There is no playable copy of this video yet: ask for one first."
NOT_COPIED = "A playable copy is made only of an HEVC video; this one plays as it is, or needs Convert."
COPY_GONE = "This video's file could not be read just now, so its playable copy was not made: ask again."
#: A clip whose row holds no document id: its copy has nothing to be kept by (18 .mp4 clips of kr_band, counted
#: read-only 2026-12-20; every other library's clips hold one).
NO_IDENTITY = "This video has no document id in the library, so no playable copy can be kept of it."


def _document_of(library, photo_id, withheld):
    """The document id of video `photo_id` of `library` (photos.stamped_row: what its copy is keyed by); NotFound as
    `video`'s for an id that is no video of the library, or one a viewer is not shown; Refused (NO_IDENTITY) for one
    whose row holds none."""
    row = None
    if 0 < photo_id < 2 ** 63:
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            row = None if store_view.withholds(conn, withheld, photo_id) else photos.stamped_row(conn, photo_id)
        finally:
            conn.close()
    if row is None or row[2] != "video":
        raise NotFound("There is no video %d in this library." % photo_id)
    if not row[5]:
        raise Refused(NO_IDENTITY)
    return row[5]


def _plays_from_a_copy(_extension, video, _audio):
    """clip_makings' `Asked.copies` of a library clip: a copy is made only of an HEVC clip (convertible)."""
    return convertible.plays_from_a_copy(video)


@contextlib.contextmanager
def _copy_reading(copy):
    """clip_makings' read guard of a library clip's copy: the copy's folder made, and an Event only clip_makings.stop
    sets (a write of the clip). Whether the clip can be read is the making's look (shares.stamp_of)."""
    os.makedirs(os.path.dirname(copy), exist_ok=True)   # unbounded: the library's cache, this PC's
    yield threading.Event()


def playable_copy(library, photo_id, withheld, find_ffmpeg, wait=None):
    """Start or join the making of the playable copy of the library's video `photo_id` (the owner's click, POST
    /api/clip/playable-copy; docs/plans/hevc-playable-copy.md, H2b): an H.264 copy of an HEVC clip this browser does
    not decode, made by clip_makings into the library's cache (Library.playable, thumbs.copy_path: keyed by its
    document id, so kept through a save), the original never touched. clip_makings.Made: `converted` once the copy is
    there, `under_way` while it is made (a second ask joins), `problem` (and `again`) else; one of a clip that needs no
    copy answers its own file, not converted (the route's NOT_COPIED). A copy of an older document id is removed. Raises
    what `video` raises (NotFound, Conflict, Unavailable); Unavailable without ffmpeg. `wait`, a test's."""
    found = video(library, photo_id, withheld)
    copy = thumbs.copy_path(library.playable, photo_id, _document_of(library, photo_id, withheld))
    if os.path.isfile(copy):   # unbounded: the library's cache, this PC's; renamed into place whole, once verified
        return clip_makings.Made(None, copy, images.content_type(copy), True, False, None)
    thumbs.remove_copies(library.playable, photo_id, keep=copy)
    asked = clip_makings.Asked(found.path, os.path.splitext(found.path)[1], None, copy,
                               functools.partial(_copy_reading, copy), COPY_GONE, _plays_from_a_copy)
    return clip_makings.ask(asked, find_ffmpeg, wait=wait)


def copy_of(library, photo_id, withheld=None):
    """The Video of the playable copy of the library's video `photo_id` (playable_copy's), read through video_bytes as
    the clip is: NotFound(NO_COPY) when none is made; NotFound as `video`'s for an id that is no video of the
    library."""
    copy = thumbs.copy_path(library.playable, photo_id, _document_of(library, photo_id, withheld))
    try:
        found = os.stat(copy)   # unbounded: the library's cache, this PC's
    except FileNotFoundError:
        raise NotFound(NO_COPY) from None
    return Video(copy, found.st_size, found.st_mtime, images.content_type(copy))


def video_bytes(video, start, length):
    """The bytes of `video` from `start`, `length` of them, a VIDEO_READ at a time (shares.read_span, the file opened and
    closed for each): what an answer to a range streams. Ends early -- a short answer, which the browser asks again
    from where it stopped -- when the file changed since `video` was looked at, cannot be read, its share stopped
    answering, or a delete of it began (recycle_bin.being_deleted: the browser's next ask is refused), with one line in the
    log; never raises once the answer has begun."""
    end = start + length
    while start < end:
        if recycle_bin.being_deleted(video.path) or paths.in_bin(video.path):
            logger.info("A video's answer ended at byte %d of %d: its file is being deleted", start, video.size)
            return
        try:
            piece = shares.read_span(video.path, start, min(VIDEO_READ, end - start), (video.mtime, video.size))
        except (OSError, Unavailable) as why:
            logger.info("A video's answer ended at byte %d of %d: %s", start, video.size, why)
            return
        if not piece:
            return
        yield piece
        start += len(piece)


#: The note a ZIP ends with when a file of it was not put in whole (originals_zip, pictures_zip).
NOT_INCLUDED = "Not included.txt"
#: What the note says of a picture that could not be made (pictures_zip): nothing of its file.
NOT_MADE = "not there now"
#: A picture's time in a ZIP of public pictures: the format's first instant, so it carries none of the photo's.
NO_TIME = (1980, 1, 1, 0, 0, 0)
ONE_DOWNLOAD = "A download of yours is under way: when it has finished, ask again."
MANY_DOWNLOADS = "Many downloads are under way just now. Try again in a few minutes."
#: Whose ZIP is being sent (one at a time each, docs/plans/albums.md A-3): a person's login, a link visitor's address;
#: held in this process alone, so a restart frees it with the download it cut.
_sending = set()
_sending_lock = threading.Lock()


class Download:
    """A ZIP as it is sent (`name`, the file's; iterate it for the bytes; `holds`, the ids of the photos it is made of,
    an album's or a link's, for tagpup.web.bytes_served to count): close() -- the server's, when the answer ended,
    was cut or never began -- ends the sender's turn (`download`)."""

    def __init__(self, name, chunks, key, holds=()):
        self.name, self._chunks, self._key, self.holds = name, chunks, key, tuple(holds)

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._chunks)

    def close(self):
        self._chunks.close()
        with _sending_lock:
            _sending.discard(self._key)


def download(title, chunks, key, most=None, holds=()):
    """A Download of the ZIP `chunks` (originals_zip's or pictures_zip's, not begun), named for `title`, the turn of
    `key` (who asks: one ZIP at a time each, both senders) taken here; Refused(ONE_DOWNLOAD) while another of theirs is
    being sent. With `most`, at most so many at once of every key alike but for its last part (a home's link visitors,
    whatever their addresses): Refused(MANY_DOWNLOADS) past it. `holds`: what the ZIP is made of (Download.holds)."""
    with _sending_lock:
        refused = ONE_DOWNLOAD if key in _sending else MANY_DOWNLOADS if most is not None and sum(
            1 for each in _sending if each[:-1] == key[:-1]) >= most else None
        if refused is not None:
            chunks.close()
            raise Refused(refused)
        _sending.add(key)
    return Download((renaming.safe_file_name(title, spare=len(".zip")) or "Album") + ".zip", chunks, key, holds)


class _Sink:
    """What zipfile writes a ZIP into: kept until drained, a piece at a time, never the whole ZIP (it cannot seek, so
    zipfile writes each entry's sizes after its bytes)."""

    def __init__(self):
        self.pieces = []

    def write(self, data):
        self.pieces.append(bytes(data))
        return len(data)

    def flush(self):
        pass

    def drained(self):
        found, self.pieces = b"".join(self.pieces), []
        return found


def _zip_name(path, taken):
    """The file's name in the ZIP, made unique without case among `taken` (two folders' IMG_0001.jpg: the second
    "IMG_0001 (2).jpg"), and added to it."""
    first = os.path.basename(path)
    name, n = first, 1
    while name.casefold() in taken:
        n += 1
        name = names.numbered(first, n)
    taken.add(name.casefold())
    return name


def _zip_time(mtime):
    """A file's modified time as a ZIP entry's (local, from 1980, the format's first year)."""
    return max(time.localtime(mtime)[:6], (1980, 1, 1, 0, 0, 0))


def _sent_zip(entries):
    """The bytes of a ZIP of `entries`, stored as they are (a photo is compressed already), made as it is sent, at most
    a piece held at once: each (ZipInfo, its pieces, why_cut(error)), or (name, None, why) for one not put in. One whose
    pieces fail part way (OSError, Unavailable) is not in the ZIP whole: the ZIP ends with NOT_INCLUDED naming each and
    why, so what was sent is what the ZIP says. Never raises once begun."""
    sink, missed = _Sink(), []
    archive = zipfile.ZipFile(sink, "w", zipfile.ZIP_STORED)
    for info, pieces, why in entries:
        if pieces is None:
            missed.append((info, why))
            continue
        with archive.open(info, "w") as entry:
            try:
                for piece in pieces:
                    entry.write(piece)
                    yield sink.drained()
            except (OSError, Unavailable) as error:
                missed.append((info.filename, why(error)))
        yield sink.drained()
    if missed:
        archive.writestr(NOT_INCLUDED, "These files of the album are not in this ZIP whole:\r\n" + "".join(
            "%s: %s\r\n" % (name, why) for name, why in missed))
    archive.close()
    yield sink.drained()


def originals_zip(files):
    """The bytes of a ZIP of the files `files` (native paths, in order), made as it is sent (_sent_zip): each file read
    a READ_PIECE at a time through shares.read_span against the stamp it was looked at with (a share that stops
    answering is bounded, never a request stalled). Names are each file's own, made unique without case. A file gone,
    on a share that is away, unreadable, or changed while read is named in NOT_INCLUDED, and why; so is one in the
    TagPup bin (paths.in_bin), never looked at."""
    def entries():
        taken = {NOT_INCLUDED.casefold()}
        for path in files:
            if paths.in_bin(path):         # a row an older TagPup made in a kept folder: never its bytes
                yield os.path.basename(path), None, paths.IN_THE_BIN_NOTE
                continue
            stamp = shares.stamp_of(path)
            why = shares.not_stamped(stamp)
            if why is not None:
                yield os.path.basename(path), None, why
                continue
            info = zipfile.ZipInfo(_zip_name(path, taken), _zip_time(stamp[0]))
            info.file_size = stamp[1]
            yield info, shares.file_pieces(path, stamp), (
                lambda error, path=path: "cut short: " + shares.why_not_read(path, error))
    return _sent_zip(entries())


def pictures_zip(pictures):
    """The bytes of a ZIP of public pictures, made as it is sent (_sent_zip), one at a time: `pictures` [(name, make)],
    make() the picture's bytes (a public link's, stripped: never a file of the library), or NotFound or Unavailable for
    one not there now, named in NOT_INCLUDED; any other error of make() is named there too (and logged by its kind),
    never the ZIP cut short. Each entry carries its name and NO_TIME alone."""
    def entries():
        for name, make in pictures:
            try:
                data = make()
            except Exception as error:   # a stream begun is never broken: what it could not make, its note names
                if not isinstance(error, (NotFound, Unavailable)):
                    logger.warning("A picture of a ZIP could not be made: %s", type(error).__name__)
                yield name, None, NOT_MADE
                continue
            info = zipfile.ZipInfo(name, NO_TIME)
            info.file_size = len(data)
            yield info, (data,), None
    return _sent_zip(entries())


#: How long a look at a photo's header waits on a network share, and how long a share that did not
#: answer is taken as away (tagpup.files.shares.bounded).
SHAPE_WAIT = 1.0
SHAPE_AWAY = 30.0


def box_shape(photo_path):
    """What a page needs to draw a face's box over the photo: {"size": [width, height] of the
    pixels the boxes are in (the file as stored; images.shown_shape), or None when the file
    cannot be read -- no size, no box, rather than a box on the wrong face (#787) --, "turn": the
    Orientation (orientation.boxes_turn) the boxes are turned by onto the picture as shown. Only the
    header is read, once (a TIFF is decoded, and its boxes turn with
    it: its turn is always 1). On a network share or drive the look is
    bounded (tagpup.files.shares.bounded): a share that does not answer in a second gives no size
    and no box, and is not asked again for a while, never a request stalled for as long as Windows
    waits (#836)."""
    none = {"size": None, "turn": 1}
    if shares.on_a_network_drive(photo_path):
        state, shape = shares.bounded(photo_path, lambda: images.shown_shape(photo_path), SHAPE_WAIT, SHAPE_AWAY)
    else:
        # A local disk is not a share that can stop answering: a slow look (a decoded TIFF, a disk
        # spinning up) must not mark the drive away for every photo on it (#842).
        try:
            state, shape = "ok", images.shown_shape(photo_path)
        except Exception as error:
            state, shape = "error", error
    if state != "ok":
        if state == "error":
            logger.info("No size for %s: %s", photo_path, shape)
        return none
    width, height, _oriented, turn = shape
    if width <= 0 or height <= 0:
        return none
    return {"size": [width, height], "turn": turn}


def face_crop(library, face_id, withheld=None):
    """A face's crop, as JPEG bytes: kept in its row, or cut from its photo and kept
    there the first time it is asked for. Both servers had a copy of this, and each
    wrote the crop back on a connection of its own, without the write lock. A face on a
    photo a viewer is not shown (`withheld`, photo_path's) is no face to them.

    Raises ValueError for a box that cannot be read.
    """
    found = faces.crop_of(library.path, face_id)
    if found and withheld:
        conn = db.connect(db.readonly_uri(library.path), uri=True)
        try:
            found = None if store_view.withholds(conn, withheld, face_id=face_id) else found
        finally:
            conn.close()
    if not found:
        raise NotFound("Face not found")
    photo_path, box, crop = found
    if crop:
        return crop
    if not photo_path or not shares.there(photo_path):
        raise NotFound("Original photo not found")
    box = images.parse_box(box)
    if len(box) < 4:
        raise ValueError("Invalid bounding box")
    crop = images.face_crop(photo_path, box)
    try:
        faces.cache_crop(library.path, face_id, crop)
    except Exception as e:
        logger.warning("Could not cache face crop %s: %s", face_id, e)
    return crop


@roots_service.canonical_args("photo_paths")
def preserve_names(library, photo_paths, fields, split=None):
    """Write each photo's current name into its XMP-xmpMM:PreservedFileName where it holds
    none -- the name it had before Smart Rename first renamed it, which later renames
    leave alone, and which relink_photos finds a renamed photo by -- as one change of
    photo files, `smart rename: original names` (tagpup.services.file_changes), which
    can be undone. A photo holding one already is skipped; a held one that cannot be read is
    skipped too, as its row keeps its record. A Result, as write_fields'. A photo of a folder
    the library does not hold has the name written to its file only (tagpup.services.
    file_only): no journal change, no row; one ExifTool cannot read or write is an error, so
    Smart Rename renames none: its PreservedFileName is the only record of the name it had,
    and a photo left out keeps a name the numbering may give another (#523). `split` is (held, loose) as the caller decided it
    (libraries.split): Smart Rename decides once and hands it on, so the folder added in between
    cannot send the names one way and the renames the other (#524).

    A file-only rename has no journal: if it stops part-way, run Smart Rename on the folder again
    -- it regenerates the same names -- and a file left named tmp_rename_* is a photo waiting for
    its new name.
    """
    def plan_one(path, held):
        # A clip's is patched into its XMP, as its tags are (fields.CLIP_WRITES, "name"; field_values.write).
        if held.get(core_fields.PRESERVED_NAME):
            return file_changes.skip("keeps the name it had before it was first renamed")
        return file_changes.Plan(after={core_fields.PRESERVED_NAME: os.path.basename(path)})

    if split is None:
        held, loose = libraries.split(library, photo_paths)
    else:
        wanted = {paths.key(path) for path in photo_paths}
        held, loose = [[path for path in side if paths.key(path) in wanted] for side in split]
    journaled = file_changes.write_fields(
        library, "smart rename: original names", fields, held, list(_PRESERVE_READ), plan_one,
        summary={"photos": len(held)}, unreadable="skip") if held else None
    files = file_only.write_fields(fields, loose, list(_PRESERVE_READ), plan_one) if loose else None
    return file_only.combined(journaled, files)


#: What preserve_names reads and writes of each file: the name it had before its first rename.
_PRESERVE_READ = (core_fields.PRESERVED_NAME,)


def _renamable(result, photo_paths, held, loose):
    """The paths of `photo_paths` a Smart Rename may rename, in order: every photo, and a clip of a folder the library
    holds (`held`), whose name preserve_names keeps by the journaled patch of its XMP (file_changes.leave_out_clips
    admits a write reading _PRESERVE_READ). A clip of a folder it does not hold (`loose`) is left out, its error in
    `result` (images.CLIP_NOT_EDITED: file_only writes no clip, with no journal to settle a patch a crash cut short), and
    keeps its name, as a photo whose name could not be kept is not renamed."""
    kept = {paths.key(p) for p in file_changes.leave_out_clips(result, held, read=_PRESERVE_READ)}
    kept |= {paths.key(p) for p in file_changes.leave_out_clips(result, loose)}
    return [p for p in photo_paths if paths.key(p) in kept]


#: The details key of the keys of the clips a rename left out because their writer refused them (_rename_numbered).
LEFT_OUT = "left_out"

#: Smart Rename's refusal of photos of more than one folder (smart_rename), and the page's reason its button is off.
ONE_FOLDER = ("Smart Rename numbers one folder's photos at a time: the selection is in %d folders. Select the photos of "
              "one folder.")


def one_folder(folders):
    """The sentence Smart Rename refuses photos of `folders` folders with (ONE_FOLDER), or None for one: what smart_rename
    refuses, and what a selection's tally answers the page, whose button says it (tagpup.services.selection.tally)."""
    return ONE_FOLDER % folders if folders > 1 else None


def folders_of(photo_paths):
    """{paths.key(folder): folder} of the folders `photo_paths` are in: a photo's folder is the one its path names. What
    Smart Rename refuses more than one of (one_folder), and what a selection by paths counts as its folders
    (tagpup.services.selection.tally)."""
    found = {}
    for photo_path in photo_paths:
        folder = os.path.dirname(photo_path)
        found.setdefault(paths.key(folder), folder)
    return found


def _writer_refused(kept):
    """The keys of the files preserve_names' Result `kept` failed because their writer refused them before a byte was
    written (file_changes.WRITER_REFUSED's keys): left out of a Smart Rename, not the error that stops it. A clip's writer
    refuses one it cannot patch (field_values._clip_written); in_place refuses a clip or a photo another program holds
    open (OpenElsewhere), and a photo's layout its rewrite refuses (#4245). Each keeps its name."""
    return {paths.key(path) for path in kept.details.get(file_changes.WRITER_REFUSED, ())}


def in_rename_order(library, photo_ids):
    """The paths of the photos `photo_ids` (a library view's selection, resolved) in the order Smart Rename numbers them:
    by the index's Date Taken then file name then id, the undated last (store.library_view.taken_paths): a tie of one
    second is numbered by file name, as a folder is (#4081), while the grid's own tie-break stays the id (all_ids), so
    among photos sharing a second the numbers may run against the order on screen (#4149); never a kept scan or a file
    time (#3769). A folder opened from the disk is numbered in its scan's order
    instead, what the page shows it in (tagpup.web.tagpup_routes.folder_rename_photos)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        return store_view.taken_paths(conn, photo_ids)
    finally:
        conn.close()


@roots_service.canonical_args("photo_paths")
@file_changes.exclusively()
def smart_rename(library, photo_paths, grouping, rename_format, fields):
    """Number photos in the order given and name each for it: "<grouping> - <index> -
    <caption>" in `rename_format`, the caption being the one on the photo. Smart Rename.

    Each photo stays in its own folder. A file already holding one of the new names is
    moved aside to "<name>_conflict_<n>". The files are renamed all together or not at
    all (tagpup.files.names.rename_all), as one change of photo files (tagpup.services.
    file_changes): the renames and moves aside planned and committed first, and marked
    done in the transaction that tells the index where they went -- their rows carry
    their embeddings and faces, names included, and one rename that did not tell it
    stranded 78 rows holding 234 faces. The change can be undone. A photo no longer on
    disk keeps its number, unused. First each photo keeps the name it had before its
    first rename (preserve_names), a change of its own; one whose name could not be
    kept is an error, and nothing is renamed -- but a file its writer refused (a clip not patchable, a clip or photo
    open in another program) is left out, its error, its number unused, and the others are renamed (_writer_refused).

    details: `updated_paths`, old -> new for every photo, those already so named
    included; `renamed`, those whose name changed; `moved_aside`, the files moved out
    of the way; `index_rows_moved`; `index_skipped`, the (old, new) pairs whose new name
    already had rows in the index, left as they were; `change`.

    The photos of a folder the library does not hold (Just look) are renamed, all together
    or not at all, with no journal change and no row to move (tagpup.services.file_only);
    their failure says how to recover. `file_only` and `with_rows` count the photos renamed
    each way: one of them, the folder being held or not.

    Refused, and nothing read or renamed, for more photos than a write may name (file_changes.too_many), for photos of
    more than one folder (ONE_FOLDER: one sequence is one folder's; folders_of, by the folder each path names) and
    for a grouping that may not be used (tagpup.core.validation). The grouping is used trimmed as the rules trim it
    (validation.trim): the rules allow blanks at its ends, and a trailing space -- from
    a caller that does not strip, or before a U+FEFF, which strip() leaves -- put a
    double space before every photo's number.
    """
    result = Result(attempted=len(photo_paths))
    # The cap of a write of photo files, asked before a caption is read (file_changes.too_many).
    problem = (validation.problem("grouping", grouping) or file_changes.too_many(len(photo_paths))
               or one_folder(len(folders_of(photo_paths))))
    if problem:
        result.refuse(problem)
        return result
    width = len(str(len(photo_paths)))
    numbers = {path: str(index).zfill(width) for index, path in enumerate(photo_paths, start=1)}
    return _rename_numbered(library, result, photo_paths, validation.trim(grouping), rename_format, fields,
                            numbers, move_aside=True)


@roots_service.canonical_args("photo_path")
@file_changes.exclusively()
def smart_rename_one(library, photo_path, grouping, rename_format, fields):
    """Smart Rename of the one photo `photo_path` (the photo screen's button beside its file name): smart_rename's
    renaming, journal, index rows and undo, but the number is the one its name holds (renaming.parts_of: kept when the
    grouping changes, DECISIONS 2026-11-05), and a photo whose name holds none takes the next after the highest its
    folder's names give `grouping` ("1" when none does; as wide as that highest, "08" after "07"). Numbered in the
    lock of changes of photo files, so two at once never take one number.

    A file that already holds the new name is not moved aside, as a folder's rename moves it (the photos of that
    rename are renumbered together, this one alone): refused, and nothing written. Refused too for a grouping that may
    not be used, a folder not there or on a share that does not answer (shares.folder_refusal, SHARE_AWAY), and a photo
    no longer there, a clip of a folder the library does not hold (_renamable, its sentence) and a clip its writer
    refuses (images.CLIP_NOT_PATCHED, in_place.OPEN_ELSEWHERE: the clip keeps its name). The name already right
    is no change (`renamed` empty). details: smart_rename's, and `new_path`."""
    result = Result(attempted=1)
    problem = validation.problem("grouping", grouping)
    if problem:
        result.refuse(problem)
        return result
    if not _renamable(result, [photo_path], *libraries.split(library, [photo_path])):
        result.refuse(images.CLIP_NOT_EDITED)   # the one photo asked for: the request is refused, nothing is done
        return result
    folder = os.path.dirname(photo_path)
    refusal = shares.folder_refusal(folder)
    if refusal is None and not shares.there(photo_path):
        refusal = Result(attempted=1)
        refusal.refuse("%s is not in its folder any more: it was moved, renamed or deleted. Refresh the folder."
                       % os.path.basename(photo_path))
    grouping = validation.trim(grouping)
    number, refusal = (None, refusal) if refusal else _number_of(photo_path, grouping, rename_format)
    if refusal:
        result.refuse(refusal.refused, refusal.refused_kind)
        return result
    _rename_numbered(library, result, [photo_path], grouping, rename_format, fields, {photo_path: number},
                     move_aside=False)
    if result.details.pop(LEFT_OUT, None):
        # The one clip asked for is left out because its writer refused it (CLIP_NOT_PATCHED, in_place.OPEN_ELSEWHERE):
        # the request is refused, as a clip of a folder not held is, not an error of the server.
        why = result.errors[0][1]
        result.errors.clear()
        result.refuse(why)
        return result
    result.details["new_path"] = result.details.get("updated_paths", {}).get(photo_path, photo_path)
    return result


def _number_of(photo_path, grouping, rename_format):
    """(the number smart_rename_one gives the photo, None) or (None, a Result refused): the number its name holds, or
    the next after the highest its folder's names give `grouping` (compared as Windows compares names, case aside)."""
    own = renaming.parts_of(rename_format, os.path.splitext(os.path.basename(photo_path))[0])
    if own:
        return own[1], None
    folder = os.path.dirname(photo_path)
    entries = shares.listing(folder)
    if entries is shares.UNANSWERED:
        return None, shares.folder_refusal(folder, "unanswered")
    wanted = grouping.casefold()
    taken = [parts[1] for parts in (renaming.parts_of(rename_format, os.path.splitext(entry.name)[0])
                                    for entry in entries) if parts and parts[0].casefold() == wanted]
    if not taken:
        return "1", None
    highest = max(taken, key=int)
    return str(int(highest) + 1).zfill(len(highest)), None


def _rename_numbered(library, result, photo_paths, grouping, rename_format, fields, numbers, move_aside):
    """smart_rename's renaming of `photo_paths`, each to the number `numbers` gives it, into `result`. `move_aside`: a
    file outside them holding a new name is moved aside (names.aside_for); without it, the rename is refused."""
    held, loose = libraries.split(library, photo_paths)
    # A clip of a folder the library does not hold is not renamed (_renamable): its error, its number left unused as a
    # photo's no longer on disk is. Asked here, not left to the names kept: their failure would stop every rename.
    present = [p for p in _renamable(result, photo_paths, held, loose) if shares.there(p)]
    captions = names.read_for_renaming(fields, present)
    renames = {}
    for old_path in photo_paths:
        if old_path not in captions:
            continue
        base = renaming.file_base(rename_format, grouping, numbers[old_path], captions[old_path])
        renames[old_path] = os.path.join(os.path.dirname(old_path), base + os.path.splitext(old_path)[1])
    if not move_aside:
        refusal = _name_taken(renames)
        if refusal:
            result.refuse(refusal.refused, refusal.refused_kind)
            return result
    kept = preserve_names(library, present, fields, split=(held, loose))
    if kept.refused:
        result.refuse(kept.refused)
        return result
    # A file whose writer refused it (a clip's boxes not patchable, open in another program) keeps its name, its number
    # left unused, as a clip of a folder not held does: its error, and the others are renamed (no bytes of it written).
    left_out = _writer_refused(kept)
    for what, why in kept.errors:
        if paths.key(what) in left_out:
            result.fail(what, why)
    if left_out:
        result.details[LEFT_OUT] = sorted(left_out)
    errors = [(what, why) for what, why in kept.errors if paths.key(what) not in left_out]
    if errors:
        # Nothing is renamed, as when this write raised: a photo renamed without the
        # name it had is found again only by its identity.
        for what, why in errors:
            result.fail(what, "the name it had before its first rename could not be kept: %s" % why)
        return result
    renames = {old: new for old, new in renames.items() if paths.key(old) not in left_out}

    # One folder (ONE_FOLDER), held or not: its rows move with its files in one journaled change, or its files alone.
    done, moved_aside, skipped, moved, change, with_rows, files_only = {}, {}, [], 0, None, 0, 0

    def report():
        renamed = {old: new for old, new in done.items() if old != new}
        result.changed = len(renamed)
        result.details.update(updated_paths=done, renamed=renamed, moved_aside=moved_aside,
                              index_rows_moved=moved, index_skipped=skipped, change=change,
                              **{file_only.WITH_ROWS: with_rows, file_only.FILE_ONLY: files_only})

    if renames:     # none when every photo is gone, or each a clip its writer refused
        aside = names.aside_for(renames) if move_aside else {}
        try:
            if held:
                # The rows move in the transaction that marks the files done, the files moved
                # aside and renamed into their names in one call, so each frees its name for the
                # next within it.
                outcome = file_changes.rename(library, "smart rename", renames, aside, fields,
                                              summary={"photos": len(renames)})
                skipped, moved, change = list(outcome.skipped or []), outcome.moved, outcome.change_id
            else:
                outcome = file_only.rename(renames, aside)
        except names.RenameFailed as failure:
            # All together or not at all: every photo that could be was put back (names.rename_all).
            report()
            said = failure.message()
            if not held:
                said += " If it stops part-way, run Smart Rename on the folder again: it regenerates the same names. A file left named tmp_rename_* is a photo waiting for its new name; the name it had is in its PreservedFileName."
            result.fail("smart rename", said)
            return result
        done.update(outcome.done)
        moved_aside.update(outcome.moved_aside)
        changed = sum(1 for old, new in outcome.done.items() if old != new)
        with_rows, files_only = (changed, 0) if held else (0, changed)

    report()
    for old_path, new_path in skipped:
        logger.warning("Renamed %s to %s, but the index already has rows for the new "
                       "name; left both as they were.", old_path, new_path)
    logger.info("Renamed %d photo(s) (%d to files only); moved %d index row(s).", result.changed, files_only, moved)
    return result


def _name_taken(renames):
    """A Result refused when a file outside `renames` already holds one of their new names (or its share does not say),
    else None: smart_rename_one's check, made before anything is written. A rename onto the photo's own name in
    another case is no other file."""
    own = {paths.key(old) for old in renames}
    for new in renames.values():
        if paths.key(new) in own:
            continue
        stamp = shares.stamp_of(new)
        if stamp is None:
            continue
        if stamp is shares.UNANSWERED:
            return shares.folder_refusal(os.path.dirname(new), "unanswered")
        refusal = Result(attempted=1)
        refusal.refuse("Another file in the folder is already named %s: type another grouping, or rename that file "
                       "first. Nothing was renamed." % os.path.basename(new))
        return refusal
    return None


def date_shift_plan(minutes):
    """The `plan_one` of a Date Taken shift by `minutes` (tagpup.services.file_changes.write_fields): each date the photo
    holds is moved by the same minutes; one it does not hold is not made, and a photo holding none is skipped. The plan
    of Camera Time Shift (shift_date_taken); a date the shift would move out of range is left alone. A clip's is
    _clip_shift's: the date the library shows of it, moved, saved as its panel's Date Taken saves one."""

    def plan_one(path, held):
        if images.is_clip(path):
            return _clip_shift(held, minutes)
        after = {}
        for field in dates.DATE_TAKEN_FIELDS:
            values = held.get(field) or []
            moved = dates.shifted(values[0], minutes) if len(values) == 1 else None
            if moved is not None:
                after[field] = [moved]
        return file_changes.Plan(after=after) if after else file_changes.skip("holds no Date Taken to move")
    return plan_one


def _clip_shift(held, minutes):
    """The Plan of a time shift of a clip holding `held`: the Date Taken the library dates it by from its own dates
    (dates.date_taken: its XMP date, else Apple's CreationDate, else its QuickTime CreateDate as local time; never its
    file name's), moved by `minutes`, written as a Date Taken save of a clip writes one (fields.date_taken_fields: its
    XMP dates, an xmp:CreateDate only where it held one, and its QuickTime headers). Skipped when it holds no date;
    raises, the clip the shift's error, for a date its QuickTime headers cannot hold (field_values.clip_date_refused).
    Owner, 2026-12-16: a time shift moves the selection's clips with its photos."""
    taken = dates.date_taken(held, None, dates.VIDEO)
    moved = dates.shifted(taken, minutes) if taken else None
    if moved is None:
        return file_changes.skip("holds no Date Taken to move")
    after = core_fields.held_dates(core_fields.date_taken_fields(moved, clip=True), held)
    problem = field_values.clip_date_refused(after[core_fields.CLIP_HEADER_DATES[0]])
    if problem:
        raise ValueError(problem)
    return file_changes.Plan(after={field: [value] for field, value in after.items()})


@roots_service.canonical_args("photo_paths")
def shift_date_taken(library, photo_paths, minutes, fields):
    """Move Date Taken in each photo by `minutes`, and tell the index. Time Shift.

    One change of photo files (tagpup.services.file_changes): every photo's dates read,
    each moved by the minutes (tagpup.core.dates.shifted), the plan committed, then each
    file written and its row recorded as it is marked done -- its new Date Taken, which
    orders photos and picks the era a face is compared against, and its new mtime and
    size, without which the next scan distrusts it. The change can be undone.

    `changed` is the files written: a photo that could not be read, or holds no date to
    move, is skipped; one that could not be written, or changed outside between the plan
    and its write, is an error. Nothing is read back for a page: the bulk edit's caller lets go of the scans it kept of
    the folders written (#4084), read again when next opened. details: `written`, the photos written
    (file_changes.write_fields'; a stopped shift's, those before the stop); `change`. Refused, and nothing written, for a
    shift that is not a whole number of minutes (tagpup.core.validation).
    """
    problem = validation.problem("time shift", minutes)
    if problem:
        result = Result(attempted=len(photo_paths))
        result.refuse(problem)
        return result
    # Photos of folders the library does not hold are shifted in their files only (tagpup.services.file_only).
    held, loose = libraries.split(library, photo_paths)

    plan_one = date_shift_plan(minutes)

    try:
        journaled = file_changes.write_fields(
            library, "time shift", fields, held, core_fields.DATE_SOURCE_FIELDS, plan_one,
            summary={"photos": len(held), "minutes": minutes},
            unreadable="skip") if held else None
        files = file_only.write_fields(fields, loose, dates.DATE_TAKEN_FIELDS, plan_one, unreadable="skip") if loose else None
        return file_only.combined(journaled, files)
    except Exception as e:
        result = Result(attempted=len(photo_paths))
        result.fail("time shift", e)
        return result


@roots_service.canonical_args("photo_path")
def delete(library, photo_path, fields, for_good=False):
    """Keep a photo or a clip in TagPup's bin, and forget it: its row, faces, cached
    embedding (a clip's frames with it) and thumbnail or poster. Clicking Delete in Organize's
    panel (a library view's bulk Delete is delete_in_chunks).

    The file goes first. A photo that could not be moved stays in the library, and its
    rows with it.

    A photo of a folder the library does not hold (Just look) is kept in TagPup's bin as a held photo is when it is
    under one of the library's roots, and under none it is asked, deleted for good once confirmed; nothing else
    happens: it has no row to forget (tagpup.services.file_only).

    Only an existing photo or clip FILE is deleted, in a held folder or not: a folder, a .txt, a
    path that is not there or ends in a separator is refused, and nothing is moved (#520). It is renamed into TagPup's
    bin at the top of its root (tagpup.files.recycle_bin.delete_file), on a share as on a local disk, and any step that
    fails leaves it, and its rows, where they are. A file the bin would not keep (past its cap, larger than it, a move
    refused) is deleted for good only with `for_good`, else refused untouched (file_only.send: details `not_kept`). The
    rows go only once the file is.

    Under the lock of changes of photo files, the file judged in it: a Delete waits for a write under way, a write for
    it, and of two Deletes of one photo the second finds it gone and is refused. A held photo's Delete is one change of
    the journal (plan_deletes, file_journal.DELETE: internal, never listed nor undone; delete_planned): a stop between
    its file and its rows is finished by the next settle (settle_delete). A photo of a folder the library does not hold
    has no record: it has no row to forget. A held photo's Delete first settles what a process no longer running left half done
    (file_changes.settle, as a write and a rename do), so it never plans over a change left on that photo (#3263); a share that
    does not answer leaves that change for the next settle, and the Delete goes on as it would.

    details: `removed`, the rows removed from each table (None for such a photo);
    `file_only` and `with_rows`, 1 for the way it was done; `for_good` (it was deleted for good, confirmed),
    `why_for_good` and `keep_days` (the days TagPup's bin keeps it).
    """
    result = Result(attempted=1)
    with file_changes.exclusively():
        held, loose = libraries.split(library, [photo_path])
        if held:
            settle_before_delete(library, fields)
        why = recycle_bin.problem(photo_path)
        if why:
            result.refuse(why)
            return result
        try:
            keeping = keeping_of(library)
        except Refused as why:
            result.refuse(str(why))
            return result
        if loose:
            result = file_only.delete(photo_path, for_good, keeping)
            result.details.update({file_only.FILE_ONLY: result.changed, file_only.WITH_ROWS: 0})
            return result
        change_id, rows = plan_deletes(library, [(_photo_id_at(library, photo_path), photo_path, for_good, None)])
        try:
            delete_planned(library, rows, result, keeping)
        except Exception:
            end_deletes(library, change_id)
            raise
        end_deletes(library, change_id)
    if result.changed:
        result.details.update({file_only.FILE_ONLY: 0, file_only.WITH_ROWS: 1})
    return result


def keeping_of(library):
    """What a delete of `library`'s photo is kept by (recycle_bin.Keeping): its root folders and its settings
    deleted.keep_days and deleted.cap_percent, and the root folders of the home's other libraries (kept_roots), read
    once a Delete, a bulk Delete, a settle or the daily job (expire_deleted), each before it plans or moves anything.
    A library beside it that cannot be read is
    Refused(NEIGHBOUR_NOT_READ) naming its file (kept_roots), never taken as rooted nowhere: its nested root's kept
    folder would be kept in and expired by this library's days."""
    held = library_settings.read(library)
    others = [other for other in core_library.libraries_in(library.folder, core_library.is_test_library(library.path))
              if other != library]
    return recycle_bin.Keeping(_roots_of(library, held), held.deleted_keep_days, held.deleted_cap_percent,
                               kept_roots(others))


def _roots_of(library, held=None):
    """The root folders of `library` the TagPup bin keeps its deletes under, native, each once: every line of its
    settings' library.roots (the folders sync walks; `held`, its settings.read when the caller has it) and the place on
    this machine of each root of its `roots` table (tagpup.store.roots: the roots its rows are stored by, `@name/...`),
    so a library whose setting was never given its root's line keeps its deletes all the same (1 live library: one root
    row, 1,309 photos in its row form, no library.roots line; B2's review, 2027-01-01). The one reader of a library's
    roots for the bin (keeping_of, kept_roots). paths.UnmappedRoot for a root this machine does not place; the
    sqlite3.DatabaseError of a file that is no library."""
    held = library_settings.read(library) if held is None else held
    table = store_roots.roots_for(library)
    places = list(held.roots) + [paths.from_row(paths.ROOT_MARK + name, table) for name in sorted(table.logical)]
    seen, roots = set(), []
    for place in places:
        if paths.key(place) not in seen:
            seen.add(paths.key(place))
            roots.append(paths.stored(place))
    return tuple(roots)


#: Why nothing is deleted or removed from the TagPup bin while a library file of the home cannot be read (kept_roots):
#: the file's name and SQLite's words, no path.
NEIGHBOUR_NOT_READ = ("TagPup could not read the library file %s in the data folder (%s), so it does not know that "
                      "library's root folders, where a deleted photo may be kept: nothing is deleted or removed from "
                      "TagPup's bin until that file is repaired or moved out of the data folder.")


def kept_roots(libraries):
    """The root folders of `libraries`, each library's as the bin reads them (_roots_of, which writes nothing): the
    roots the TagPup bin keeps deletes at, a delete's other libraries (keeping_of) and the storage view's
    (tagpup.services.storage). A library whose roots this machine does not place (paths.UnmappedRoot: brought
    here before the Roots dialog placed them) has no folder here to keep a delete in, so none. One whose file is no
    database, or holds no settings (a file copied or half copied in, a library made and not yet stamped: the picker
    offers every .db), is a library whose roots are not known: Refused(NEIGHBOUR_NOT_READ) naming it."""
    roots = []
    for library in libraries:
        try:
            roots += _roots_of(library)
        except paths.UnmappedRoot:
            continue
        except sqlite3.DatabaseError as why:
            raise Refused(NEIGHBOUR_NOT_READ % (os.path.basename(library.path), why)) from None
    return tuple(roots)


def expire_deleted(library):
    """Remove for good what the TagPup bin keeps in `library`'s root folders past its days (recycle_bin.expire), under
    the lock of changes of photo files: the daily job's (tagpup.jobs.recurring). Reads no row and writes none. Result:
    `changed` the files removed; details `days`, `bytes`, `left` (entries a removal left: another filesystem), `away`
    (roots or kept folders that did not answer, skipped). Nothing, said in `unplaced`, for a library whose roots this machine does not place yet (paths.UnmappedRoot): a
    known state, no delete can have been kept here, never a failed run retried each hour. A library of the home that
    cannot be read (kept_roots) refuses the run with its sentence, nothing removed."""
    try:
        keeping = keeping_of(library)
    except paths.UnmappedRoot:
        result = Result(attempted=0)
        result.details.update(unplaced=True)
        return result
    except Refused as why:
        result = Result(attempted=0)
        result.refuse(str(why))
        return result
    with file_changes.exclusively():
        expired = recycle_bin.expire(keeping)
    result = Result(attempted=expired.files)
    result.changed = expired.files
    result.details.update(days=expired.days, bytes=expired.bytes, left=expired.left, away=expired.away)
    return result


# ---- What the bin holds, and emptying it (the Settings page; docs/plans/linux-install.md, "See and empty") -------------

#: Why a whole Empty of the bin removed nothing: the bin is not what the page listed (a delete kept a file since, another
#: tab emptied it first, a root that did not answer answers now). The reply lists it again.
DELETED_CHANGED = ("TagPup's bin changed since it was listed: nothing was removed. Look at what it holds now, and empty "
                   "it again if you still want to.")
#: Why an Empty of one file removed nothing: no file the bin lists now is the one the page named (removed since, in
#: another tab; another file kept at its name; a name no listing gives: a link, a folder, a path outside the bin).
DELETED_GONE = ("%s is not in TagPup's bin as it was listed (removed since, or another file kept at its name): nothing "
                "was removed.")
#: Why an Empty was not begun: its run could not be claimed (another process empties this library's bin).
DELETED_NOT_BEGUN = "The Empty of TagPup's bin was not begun (%s): nothing was removed."


def deleted(library):
    """What the TagPup bin keeps of `library`'s photos: every file of its kept folders (recycle_bin.deleted_files over
    its own roots, keeping_of: the outer library of a nested pair never lists the inner's), names and sizes only, no row
    read or written. A recycle_bin.DeletedListing; a root or kept folder that did not answer is in its `away`, never
    taken as holding none. paths.UnmappedRoot for a root this machine does not place; Refused(NEIGHBOUR_NOT_READ) for a
    library of the home that cannot be read."""
    return recycle_bin.deleted_files(keeping_of(library))


def empty_deleted(library, item=None, seen=None):
    """Remove for good from the TagPup bin of `library` the file `item` names (recycle_bin.named of a file `deleted`
    listed: root, top, day, path, size) or, with no `item`, every file it holds, while it holds exactly what the listing
    the owner confirmed saw (`seen`, its digest). Under the lock of changes of photo files (a delete keeps nothing in it
    meanwhile, and two Empties are one after the other), the bin is listed again and only what that listing gives is
    removed (recycle_bin.remove_deleted): nothing a page spells as a path, no link followed, under the library's own
    roots only (an `item`: its own day alone listed, so a Remove of one file holds the lock for that day's walk); else
    refused, CONFLICT, nothing removed (DELETED_CHANGED, DELETED_GONE), and no run recorded. What it
    removed is one run of job_runs.EMPTIED (DELETED_NOT_BEGUN when it cannot be claimed): who emptied it is the run's
    actor, as every run's is (file_journal.made_by), and its note its counts. Not journaled: no row of the library
    changes.
    Result: `changed` the files removed, `attempted` those chosen; details `bytes` removed, `left` (files still kept: held
    open, their disk stopped answering), `away` (roots not listed). Raises as `deleted` does."""
    keeping = keeping_of(library)
    with file_changes.exclusively():
        listing = recycle_bin.deleted_files(keeping, None if item is None else (item[0], item[2]))
        if item is None:
            chosen = listing.files
            if seen != listing.seen:
                return Result.refusing(DELETED_CHANGED, CONFLICT)
        else:
            chosen = [each for each in listing.files if recycle_bin.named(each) == tuple(item)]
            if not chosen:
                return Result.refusing(DELETED_GONE % os.path.basename(str(item[3])), CONFLICT)
        with job_runs.run(library, job_runs.EMPTIED, library.name) as run:
            if not run:
                return Result.refusing(DELETED_NOT_BEGUN % run.why, CONFLICT)
            removed, size, left = recycle_bin.remove_deleted(chosen)
            result = Result(attempted=len(chosen), changed=removed)
            result.details.update(bytes=size, left=left, away=len(listing.away))
            run.ends(result, note="emptied %d of %d file(s) of TagPup's bin, for good" % (removed, len(chosen)))
    logger.info("%s: %d file(s), %d byte(s), removed for good from TagPup's bin; %d left", library.name, removed, size,
                left)
    return result


# ---- A Delete's record -----------------------------------------------------------------------

#: The steps of a Delete of a held photo, in order; `_reached` is told of each.
DELETE_STEPS = ("delete planned", "delete writing", "delete sent")

#: What a Delete whose share stopped answering at its bin step is told (the route's error, the page's alert): its file is
#: left `writing`, and the next settle sends it once the share answers, if it is still the file the Delete stamped.
DELETED_WHEN_THE_SHARE_ANSWERS = ("The share did not answer: the photo is deleted when the share answers, unless another "
                                  "file has taken its place.")

#: What a Delete is told when the look at its file before the bin step gave no answer (a share away, a file held open).
NOTHING_DELETED_NO_LOOK = "The share did not answer: nothing was deleted. Try again when it does."
NOTHING_DELETED_CANNOT_READ = "This photo could not be read (no permission), so nothing was deleted."

#: What each photo a bulk Delete had not reached is told when the owner stopped it (Cancel): taken out, nothing deleted.
STOPPED_NOT_DELETED = "stopped as asked: not deleted"

#: What each is told when an update stopped it (Batch.for_an_update): left for the next start, which deletes it
#: (settle_delete).
DELETED_WHEN_TAGPUP_STARTS = "stopped for an update: it is deleted when TagPup starts again"

#: The key of a Delete change's summary that says how many of its photos a bulk Delete stopped by an update left `planned`
#: for the next start (end_deletes), which settle_delete deletes instead of withdrawing them. Never the change's owner: a
#: settle put aside releases a change a dead process planned as a clean stop does (#3256). Taken off before the first of them
#: is begun, so that a stop that is not clean from then on leaves the rest to be withdrawn (the owner's answer 4).
LEFT_FOR_THE_NEXT_START = "left for the next start"


def settle_before_delete(library, fields):
    """What a process no longer running left half done on a photo is finished (file_changes.settle, as a write and a rename
    do) before a Delete, single or bulk, looks at its files, so it never plans over a change left on one (#3263, #3279); a
    share that does not answer leaves that change for the next settle. The caller holds the lock of changes of photo files."""
    file_changes.settle(library, fields)


def _reached(step):
    """A step of a Delete is done (DELETE_STEPS). Nothing happens here; the tests stop a Delete at each by patching it."""


def _photo_id_at(library, photo_path):
    """The id of the row of `photo_path` in `library`, or None."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        found = store_roots.photo_ids_at(conn, [photo_path])
    finally:
        conn.close()
    return found[0] if found else None


def plan_deletes(library, deletes):
    """Commit ONE change of file_journal.DELETE, owned by this process: a row `planned` for each of `deletes`, (photo id or
    None, path, for_good, look) -- a photo of a folder the library holds, named by the id of its row (the id its thumbnail
    goes by); `for_good` in its fields_after, for a settle that sends it again; and `look`, the stamp the caller's own look
    at the file found (shares.stamp_of, None for none), in its fields_before: the file the Delete is of, which delete_planned
    marks `writing` with instead of looking again, and which a resume after a clean stop deletes only while it is there
    (settle_delete). Returns (change id, [FileRow]). The caller holds the lock of changes of photo files, has settled what a
    process no longer running left half done (settle_before_delete) before it looked at the files, and ends the change
    (end_deletes)."""
    files = [{"photo_id": photo_id, "path": path, "after": {"for_good": bool(for_good)},
              "before": {"stamp": list(look)} if look else {}} for photo_id, path, for_good, look in deletes]
    planned = file_journal.plan(library.path, file_journal.DELETE, files, summary={"photos": len(files)})
    _reached("delete planned")
    return planned


def _look_of(row):
    """The stamp of the file the Delete `row` is of, as its plan recorded it (plan_deletes), or None."""
    return tuple(row.before["stamp"]) if row.before.get("stamp") else None


def delete_planned(library, rows, result, keeping):
    """Carry out the Deletes `rows` (plan_deletes), one at a time: each marked `writing` with the stamp of the file at its
    path (its plan's look, else shares.stamp_of now; with no stamp it is taken out, nothing sent and nothing promised, as a
    settle could not tell it from another file put at its path), moved into TagPup's bin (file_only.send), then
    forgotten (_forget), its rows removed in the transaction that marks it done. One the bin step did not move is
    settled by what is at its path (_by_look): gone, forgotten; there, taken out of the change, nothing deleted; on a share
    that does not answer, left `writing` for a settle. `result` is told of each. The caller holds the lock of changes of
    photo files, and ends the change (end_deletes). `keeping`: keeping_of(library), read once by the caller."""
    for row in rows:
        unsettled = file_changes.unsettled(row.path)
        if unsettled:
            # A settle in this process still has this file to write: a Delete now would leave it a conflict (#3280).
            file_journal.withdraw(library.path, [row.id])
            result.refuse(unsettled)
            continue
        stamp = _look_of(row) or shares.stamp_of(row.path)
        if stamp is shares.UNANSWERED or stamp is shares.CANNOT_READ:
            # No stamp, so a settle could not tell this file from another put at its path: nothing is sent, nothing is promised.
            file_journal.withdraw(library.path, [row.id])
            result.fail(row.path, NOTHING_DELETED_CANNOT_READ if stamp is shares.CANNOT_READ else NOTHING_DELETED_NO_LOOK)
            continue
        file_journal.writing(library.path, row.id, stamp if isinstance(stamp, tuple) else None)
        _reached("delete writing")
        if file_only.send(row.path, row.after.get("for_good", False), result, keeping) is None:
            _by_look(library, row, result, redo=False, keeping=keeping)
            continue
        _reached("delete sent")
        _forget(library, row, result)


def delete_in_chunks(library, deletes, told):
    """Delete `deletes` (plan_deletes's: a library view's bulk Delete, tagpup.services.bulk_edit) as ONE change, a
    batches.CHUNK of photos at a time, the lock
    of changes of photo files let go between chunks and a stop asked taken there (file_changes.between_chunks, of the batch
    this thread carries out). `told(row, result)` after each photo, with its Result.

    Asked to stop by the owner (Cancel): the photos not reached are taken out of the change, nothing deleted, each told
    STOPPED_NOT_DELETED. By an update (Batch.for_an_update; a Cancel in the same chunk is the owner's): they are left `planned`, the change released with how many in its
    summary (LEFT_FOR_THE_NEXT_START), each told DELETED_WHEN_TAGPUP_STARTS, and the next start deletes them (settle_delete).
    The caller holds the lock. What keeps its deletes (keeping_of) is asked first: Refused there, nothing is planned."""
    keeping = keeping_of(library)
    change_id, rows = plan_deletes(library, deletes)
    batch, left = batches.current(), 0
    try:
        for n, row in enumerate(rows):
            turn = n and n % batches.CHUNK == 0
            if turn and not file_changes.between_chunks(batch):
                left = len(rows) - n if batch.for_an_update else 0
                for rest in rows[n:]:
                    stopped = Result(attempted=1)
                    stopped.refuse(DELETED_WHEN_TAGPUP_STARTS if left else STOPPED_NOT_DELETED)
                    told(rest, stopped)
                break
            result = Result(attempted=1)
            delete_planned(library, [row], result, keeping=keeping)
            told(row, result)
    finally:
        end_deletes(library, change_id, left)


def _forget(library, row, result):
    """The photo of the Delete `row` has left its folder: its rows go (store.photos.forget_photo) in the transaction
    that marks `row` done, then its thumbnail (by the id the plan read while the row was there). `result` counts it."""
    result.details["removed"] = photos.forget_photo(
        library.path, row.path, also=lambda conn: file_journal.set_state(conn, row.id, "done"))
    thumbnails.forget(library, [row.photo_id] if row.photo_id is not None else [])
    result.changed += 1


def _by_look(library, row, result, redo, keeping):
    """Settle the Delete `row`, `writing`, by what is at its path now (shares.stamp_of). Gone: its rows go (_forget).
    On a share that does not answer: left `writing`, never decided on, `result` failed with DELETED_WHEN_THE_SHARE_ANSWERS,
    and False. There: with `redo` (a settle: a stop
    came before the bin step or between the move's link and its unlink) it is moved into the bin again and
    forgotten -- only while it is the file the Delete stamped (`row.stamp`): another file put at its path meanwhile is
    taken out of the change, nothing deleted, its row left as it is, and skipped in `result`, as _settle_files holds out
    a file holding another's write (#1937) --, else -- the bin step failed and said why -- it is taken out of the change,
    nothing deleted. True when the row is settled."""
    stamp = shares.stamp_of(row.path)
    if stamp is shares.UNANSWERED:
        result.fail(row.path, DELETED_WHEN_THE_SHARE_ANSWERS)
        return False
    if stamp is None:
        _forget(library, row, result)
        return True
    if redo and stamp != row.stamp:
        file_journal.withdraw(library.path, [row.id])
        result.skip(row.path, "another file is at its path")
        return True
    if redo:
        if file_only.send(row.path, row.after.get("for_good", False), result, keeping=keeping) is not None:
            _forget(library, row, result)
            return True
        return _by_look(library, row, result, redo=False, keeping=keeping)
    file_journal.withdraw(library.path, [row.id])
    return True


def end_deletes(library, change_id, left=0):
    """The Deletes of change `change_id` end, done or stopped: each file still `planned` is taken out of it, nothing
    deleted, and the change finishes, erased (file_journal.INTERNAL), or, a file left `writing`, is released for the
    next settle. `left`: so many files still `planned` were left by an update's stop (delete_in_chunks): they stay, the
    change says how many (LEFT_FOR_THE_NEXT_START), and it is released for the next start to delete them."""
    if left:
        _left_for_the_next_start(library, change_id, left)
        logger.info("%s: change %d (%s): %d photo(s) of a Delete stopped for an update are deleted when TagPup starts "
                    "again", library.path, change_id, file_journal.DELETE, left)
        file_journal.release(library.path, change_id)
        return
    file_journal.withdraw(library.path, [row.id for row in file_journal.files_of(library.path, change_id)
                                         if row.state == "planned"])
    if file_journal.finish(library.path, change_id) is None:
        file_journal.release(library.path, change_id)


def _left_for_the_next_start(library, change_id, count):
    """Add `count` (taken off when negative) to how many photos change `change_id` leaves for the next start."""
    db.write_with_connection(
        library.path, lambda conn: store_journal.add_counts(conn, change_id, {LEFT_FOR_THE_NEXT_START: count}),
        label="change %d: photos left for the next start" % change_id)


def settle_delete(library, change):
    """Settle a Delete `change` a stop left (file_changes._finish routes it here). A file still `planned` was never
    begun. Left by an update's stop (the change's LEFT_FOR_THE_NEXT_START, never its `owner`: a settle put aside releases
    one a dead process planned, as a clean stop would, #3256), it is deleted now, a line saying how many -- the count taken
    off first, so a stop that is not clean from then on leaves the rest to be withdrawn; while this process is itself
    handing over (batches.closing) the change is left as it is, and one an update stops part-way is left again with the
    rest. Else it is never begun now (the owner's answer 4): it is taken out, nothing deleted, and a warning names the
    change and how many, no path. Each file `writing` is settled by a look (_by_look, redo): gone, its rows go; there and
    the file it stamped, it is moved into the bin; another file at its path, taken out, nothing deleted, with a warning (the
    change, a count, no path); on a share that does not answer, left for the next settle. Each resumed is looked at once
    (_resume): deleted (delete_planned) only while it is the file its plan looked at; anything else is taken out, nothing
    deleted, its rows and faces kept -- it was never begun, so a file gone (removed, its folder renamed, its drive not
    connected) is not the Delete's doing --, with a warning. True when the change is finished. While a library of the
    home cannot be read (keeping_of: Refused), the change is left as it is for the next settle, with a warning."""
    try:
        keeping = keeping_of(library)
    except Refused as why:
        logger.warning("%s: change %d (%s) is left for the next settle: %s", library.path, change.id, change.operation, why)
        return False
    left = change.summary.get(LEFT_FOR_THE_NEXT_START, 0)
    if left and batches.closing():
        return False
    rows = file_journal.files_of(library.path, change.id)
    planned = [row for row in rows if row.state == "planned"]
    if left:
        _left_for_the_next_start(library, change.id, -left)
        logger.info("%s: change %d (%s): deleting the %d photo(s) a Delete stopped for an update left for this start",
                    library.path, change.id, change.operation, len(planned))
    elif planned:
        logger.warning("%s: change %d (%s): %d photo(s) were still to be deleted when TagPup stopped; they were not "
                       "deleted", library.path, change.id, change.operation, len(planned))
        file_journal.withdraw(library.path, [row.id for row in planned])
        planned = []
    result, finished, kept = Result(attempted=len(rows)), True, {NOT_FOUND: 0, NO_ANSWER: 0}
    with file_changes.exclusively():
        for row in rows:
            if row.state == "writing":
                _by_look(library, row, result, redo=True, keeping=keeping)
        for n, row in enumerate(planned):
            if batches.closing():
                end_deletes(library, change.id, len(planned) - n)
                finished = False
                break
            _resume(library, row, result, kept, keeping)
    for why, count in kept.items():
        if count:
            logger.warning("%s: change %d (%s): %d photo(s) it was to delete %s; they were not deleted and keep their rows",
                           library.path, change.id, change.operation, count, why)
    if result.skipped:
        logger.warning("%s: change %d (%s): %d photo(s) it was deleting had another file put at their path; that file "
                       "was not deleted", library.path, change.id, change.operation, len(result.skipped))
    if not result.ok:
        logger.warning("%s: change %d (%s): %s", library.path, change.id, change.operation, result.message())
    return finished and file_journal.finish(library.path, change.id) is not None


#: Why a photo an update's stop left for this start was taken out of its Delete (settle_delete's warning).
NOT_FOUND = "were not found or could not be read"
NO_ANSWER = "were on a share that did not answer"


def _resume(library, row, result, kept, keeping):
    """Delete the photo of `row`, left `planned` by an update's stop, by one look at its file now: the file its plan looked
    at, deleted (delete_planned, with that look); another file at its path, taken out and skipped in `result`; none there,
    one that cannot be read, or one planned with no look, taken out and counted in kept[NOT_FOUND]; on a share that does not
    answer, taken out too (the change no longer counts it for another start) and counted in kept[NO_ANSWER]. A row taken
    out keeps the photo's row and faces."""
    look, now = _look_of(row), shares.stamp_of(row.path)
    if look is not None and now == look:
        delete_planned(library, [row], result, keeping=keeping)
        return
    file_journal.withdraw(library.path, [row.id])
    if now is shares.UNANSWERED:
        kept[NO_ANSWER] += 1
    elif look is None or not isinstance(now, tuple):
        kept[NOT_FOUND] += 1
    else:
        result.skip(row.path, "another file is at its path")


def rotate_plan(direction):
    """The `plan_one` of a quarter turn or a mirror (tagpup.services.file_changes.write_fields): the Orientation the photo
    holds, turned, composed with the one already there (a phone photo stored sideways, 6, turned left is 1, not 8;
    mirrored, 5); one it holds none of is taken for 1. `detail` is what a turn reports of the photo."""

    def plan_one(_path, held):
        new = rotation.next_orientation(direction, held.get(rotation.FIELD))
        return file_changes.Plan(after={rotation.FIELD: [str(new)]}, detail={"orientation": new, "faces_turned": 0})
    return plan_one


@roots_service.canonical_args("photo_paths")
def rotate_photos(library, photo_paths, direction, fields):
    """Turn photos a quarter left or right, or mirror them left to right ("mirror"), as ONE journaled change "rotate" (tagpup.services.file_changes.write_fields):
    each photo's Orientation planned from what the file holds, written, and its row recorded as it is marked done -- with
    the face boxes the turn moves and the vectors it makes stale (tagpup.services.rotation), in the same transaction. A crash
    between the file and its rows is settled forward at the next start; History's Undo turns the files and the boxes back.
    More than batches.CHUNK photos are a batch like any other (claim, chunks, Cancel, progress), over batches.MAX_BATCH refused.

    Only the file's Orientation changes; its pixels do not (tagpup.services.rotation.FIELD). Face boxes are in
    the coordinates Pillow shows the photo in: for most formats the stored pixels, which do not move, so the boxes stay where
    they are. Pillow applies a TIFF's Orientation as it loads it, so a TIFF's boxes turn with the photo. The index row gets
    the file's new mtime and size (only when it described the file just before, #249), or the folder scan would distrust it.

    A photo of a folder the library does not hold (Just look) is turned by the same plan in its file only, unjournaled
    (file_only.write_fields). A file
    ExifTool cannot write is that photo's error (DECISIONS 2026-10-15). details: `written`
    {path: {"orientation", "faces_turned"}} and `change`, as write_fields gives them, `file_only` and `with_rows`. Refused,
    touching nothing, for a direction that is not a "rotate direction".
    """
    result = Result(attempted=len(photo_paths))
    refused = validation.problem("rotate direction", direction)
    if refused:
        result.refuse(refused)
        return result
    held, loose = libraries.split(library, photo_paths)
    try:
        journaled = file_changes.write_fields(
            library, "rotate", fields, held, [rotation.FIELD], rotate_plan(direction),
            summary={"photos": len(held), "direction": direction}) if held else None
        files = file_only.write_fields(fields, loose, [rotation.FIELD], rotate_plan(direction)) if loose else None
        return file_only.combined(journaled, files)
    except Exception as e:
        result = Result(attempted=len(photo_paths))
        result.fail("rotate", e)
        return result


def rotate(library, photo_path, direction, fields):
    """Turn a photo a quarter left or right, or mirror it. Clicking Rotate Left, Rotate Right or Mirror: rotate_photos of one
    photo.

    details: `mtime` and `size` of the file now (the pages version image URLs by mtime, because thumbnails are cached for a
    day), its `orientation`, `faces_turned`, and `change` (History's id of the turn; None for a photo of a folder the library
    does not hold). A photo left alone is an error here, not a quiet nothing.
    """
    result = rotate_photos(library, [photo_path], direction, fields)
    if result.refused or result.errors:
        return result
    turned = next((detail for key, detail in result.details.get("written", {}).items()
                   if paths.same(key, photo_path)), None) if result.changed else None
    if turned is None:
        result.fail(photo_path, "; ".join(why for _what, why in result.skipped) or "it was not turned")
        return result
    mtime, size = shares.known_stamp(photo_path) or (None, None)
    result.details.update(turned)
    result.details.update(mtime=mtime, size=size)
    return result


def count_photos(folder, recursive=True):
    """(how many photos and clips are under `folder`, has it subfolders): what the folder picker
    shows beside each folder, what indexing it would add. `recursive` counts every depth; else the folder's own
    files only. What counts as a photo is tagpup.files.images' (docs/findings.md, #72)."""
    count, has_subdirs = 0, False
    try:
        if recursive:
            # The one walk (tagpup.files.images.photo_entries), which goes into no junction.
            count = sum(1 for _entry in images.photo_entries(folder))
            has_subdirs = images.has_subfolders(folder)
        else:
            listed = shares.listing(folder)
            walked, media = images.split_listing(() if listed is shares.UNANSWERED else listed)
            has_subdirs, count = bool(walked), len(media)
    except OSError:
        pass
    return count, has_subdirs


def indexed_by_folder(library):
    """{paths.key of a folder: photos the library holds directly in it}, each folder of
    the library (tagpup.store.folders): one added and not read yet holds 0. Lets the
    folder picker show what is already in rather than offering it as if new; a library
    that cannot be read just now counts as holding nothing."""
    try:
        conn = db.connect(db.readonly_uri(library.path), uri=True)
    except Exception:
        return {}
    try:
        return {paths.key(folder): count for folder, count in store_folders.of(conn).listed()}
    except Exception:
        return {}
    finally:
        conn.close()


def held_folders_ending(library, typed):
    """Every folder of indexed_folders whose path ends in the names `typed` holds ("Kite day", "2024/Kite day"), whole
    names, compared as paths.key compares; [] for a text with no name."""
    names = [paths.name_key(name) for name in re.split(r"[\\/]+", typed) if name]
    return [each["path"] for each in indexed_folders(library) if paths.ends_with_names(each["path"], names)]


def indexed_folders(library):
    """The folders Remove Folder offers, by path: each the library holds photos directly
    in, and each folder above those up to (not including) its drive's root, which holds
    none of its own -- removing a folder takes every folder under it
    (store.photos.remove_under), so a parent removes a season in one step. Each is
    {"path" (as stored), "photos" (every photo under it: what removing it takes),
    "own_photos" (those directly in it; 0 for a folder above)}. Manage Folders offers
    these rather than the disk's folders, so a folder deleted from disk can still be taken
    out (#47). The library's folders are tagpup.store.folders': a folder added and not read
    yet is listed, holding none, and can be removed. Whether each is on disk is asked
    apart, of the folders a page shows (folder_states): looking at all of them took 22 s
    for photo_index's 2,660, nearly all on a share (2026-11-19)."""
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        held = store_folders.of(conn).listed()
    finally:
        conn.close()
    # {key: [spelling, photos under it, photos directly in it]}
    listed = {paths.key(folder): [folder, 0, count] for folder, count in held}
    for folder, count in held:
        # Up through its ancestors, adding its photos to each; one not yet listed is
        # listed under the spelling of the first folder found below it.
        current = folder
        while True:
            parent = os.path.dirname(current)
            if parent == current:
                break   # a drive's root: never offered
            entry = listed.setdefault(paths.key(current), [current, 0, 0])
            entry[1] += count
            current = parent
    return [{"path": folder, "photos": under, "own_photos": own}
            for _key, (folder, under, own) in sorted(listed.items())]


#: The most folders one folder_states asks about: a page asks of the rows it shows.
FOLDER_STATES_MOST = 100


def folder_states(folders):
    """[{"path", "state"}] of each of `folders`, in order: "there", "gone" or "unanswered" (a share that did not
    answer), tagpup.files.shares.folder_state's words. Each look is bounded on a share."""
    return [{"path": folder, "state": shares.folder_state(folder)} for folder in folders]


def is_photo(path):
    """Does `path` name a photo, by its extension (tagpup.files.images)? The web layer
    asks before opening one on the desktop."""
    return images.is_photo(path)
