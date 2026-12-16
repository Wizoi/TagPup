"""What a page sends to the one entry point of a write of photo files, POST /api/photos/write (plan one-write-path;
tagpup.web.tagpup_routes.photos_write), built as the pages build it, for a test that drives a write through the route.

    tags(changes, group)      a tag write of the page's photos: {path: {"add": [...], "remove": [...]}},
                              each photo named by its path (and its row's "id" when the entry gives one).
    record(library, path)     the page's record of a photo, as opening its folder gives it (photos.scan_folder).
    set_from(record, ...)     one photo's save from that record (web/common/photo-write.js postPhotoMetadata): its title,
                              tags, Date Taken and caption, the record's id and stamp, and the base it read.
    save(library, path, ...)  the two together: the record read now, the save made from it.
    base_of(record)           the base a page keeps of its record (photo-write.js baseOf): the tags and title it read.
    base(library, path)       the base of the photo at `path` as the page has it now: what a save names (a test that
                              calls tagging.save_photo itself names it as the entry point does).
    shift(paths, minutes)     a Time Shift of the photos the page chose: a bulk edit, op `shift`, of them by path
                              (POST BULK_EDIT; web/tagpup/bulk-edit.js shiftDateTaken).
    shift_all(library, folder, minutes)
                              a folder's Time Shift for every camera: each photo of the folder, never a clip, as the page
                              counts them (rename.js onCamera with "All Cameras").
    why(reply)                the sentence a page shows of a write that failed or was refused.
    saved(reply)              a save's reply as the page reads it, its one photo's part of `written` at the top.

A test's record is made by the code that makes the page's (CLAUDE.md, "A test's data is made by the code that makes the
real thing"); nothing here writes, and the reply is the route's envelope, read as it is.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tagpup.core import paths  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.files import field_values  # noqa: E402
from tagpup.services import libraries, photos  # noqa: E402

ROUTE = "/api/photos/write"
#: Where a page's Time Shift goes: a bulk edit of the photos by path (tagpup.services.bulk_edit, op `shift`).
BULK_EDIT = "/api/library/bulk-edit"


def tags(changes, group=None):
    """The body of a chunk of the page's tag queue: `changes` {path: {"add": [tags], "remove": [tags]}, an "id" too
    when the test names the row}."""
    body = {"op": "tags", "changes": changes}
    if group is not None:
        body["group"] = group
    return body


def record(library, path):
    """The page's record of the photo at `path`, as opening its folder gives it (photos.scan_folder: from its row when
    the row describes the file, else read from the file). `library`, a Library or its database's path."""
    library = library if isinstance(library, Library) else Library(library)
    with field_values.opened() as fields:
        return photos.scan_folder(library, os.path.dirname(path), fields)[paths.key(path)]


def set_from(found, title=None, tags=None, date_taken=None, path=None, caption=None, **named):
    """The body of one photo's save from its page record `found`: `title` and `tags` as typed (the record's when not
    given), `date_taken` and `caption` when one is asked, the record's id and stamp, and the base it read. `path`, the
    one the page names (the record's); `named`, a "stamp", "base" or "id" the test names instead of the record's (a
    stale record)."""
    own = {"id": found.get("id"), "title": (found.get("title") or "") if title is None else title,
           "tags": list(found.get("tags") or []) if tags is None else list(tags),
           "stamp": {"mtime": found["mtime"], "size": found["size"]},
           "base": base_of(found), **named}
    if date_taken is not None:
        own["date_taken"] = date_taken
        if "base" not in named:    # a save of a date names the date the page read (photo-write.js baseSent)
            own["base"] = {**own["base"], "date_taken": found.get("taken") or ""}
    if caption is not None:
        own["caption"] = caption
        if "base" not in named:    # a save of a caption names the caption the page read (DECISIONS 2026-12-04)
            own["base"] = {**own["base"], "caption": found.get("caption") or ""}
    return {"op": "set", "changes": {path or found["path"]: own}}


def save(library, path, title=None, tags=None, date_taken=None, **named):
    """The body of a save of the photo at `path` from the record the page has of it now, named by `path` as asked."""
    return set_from(record(library, path), title, tags, date_taken, path=path, **named)


def base_of(found):
    """The base a page keeps of its record `found` (web/common/photo-write.js baseOf): the tags and title it read of the
    photo, which its save names and the server compares with the file under its lock (tagging.save_photo `base`)."""
    return {"tags": list(found.get("tags") or []), "title": found.get("title") or ""}


def base(library, path):
    """The base of the photo at `path` as the page has it now, on opening its folder (record)."""
    return base_of(record(library, path))


def why(reply):
    """The sentence a page shows of a write that did not succeed (photo-write.js postPhotoMetadata): the refusal's
    `error`, else the first photo's error."""
    return reply.get("error") or (reply.get("errors") or [{}])[0].get("why")


def saved(reply):
    """A save's reply as the page reads it (photo-write.js postPhotoMetadata: `{...data, ...data.written[path]}`): the
    one photo's part of `written` -- its new_path, taken, base, stamp, rename_failed -- beside what the reply says of
    the whole write. A reply that wrote nothing is itself."""
    written = list((reply.get("written") or {}).values())
    return {**reply, **written[0]} if len(written) == 1 else reply


def shift(photo_paths, minutes):
    """The body of a Time Shift of the photos at `photo_paths` by `minutes`, as the page sends it to BULK_EDIT
    (web/tagpup/bulk-edit.js shiftDateTaken): a bulk edit, op `shift`, of a selection by paths."""
    return {"op": "shift", "selection": {"paths": list(photo_paths)}, "params": {"minutes": minutes}}


def shift_all(library, folder, minutes):
    """The body of a folder's Time Shift for every camera: each photo of its scan, and each clip when the library holds
    the folder (rename.js onCamera: a clip of a folder looked at is never written), by its path, as the page sends it.
    `library`, a Library or its database's path."""
    library = library if isinstance(library, Library) else Library(library)
    with field_values.opened() as fields:
        found = photos.scan_folder(library, folder, fields).values()
    listed = [each["path"] for each in found]
    _held, loose = libraries.split(library, listed)
    return shift([each["path"] for each in found if each["media"] == "photo" or not loose], minutes)
