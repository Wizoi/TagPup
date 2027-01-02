"""TagPup's routes (docs/SPEC_TAGPUP_GUI.md): the folder view, a photo's metadata,
its faces, Suggest and the bulk writes. The tag tree's routes are the app's
(tagpup.web.taxonomy_routes).

Each route is thin: it reads the request, calls a service, and shapes the reply. What
this server keeps for a library between requests is a `tagpup.core.per_library.PerLibrary`
here: the folder cache. The suggestion runs and the index queue keep theirs in
`tagpup.jobs`.

The old server kept the folder cache in a dict that resolved the library through a
thread-local set at the top of each request, and set again by hand on every background
thread; a thread that forgot was served another library's cache (docs/findings.md,
#44). Here a background thread is handed its Library when it starts.
"""
import logging
import os
import re
import string
import threading

from flask import Blueprint, Response, jsonify, request

from tagpup import config
from tagpup import runtime as runtimes
from tagpup.core import dates, paths, renaming, vocabulary
from tagpup.core.library import picker_name
from tagpup.core.result import Refused, Unavailable
from tagpup.jobs import suggestions as suggestion_jobs
from tagpup.services import bulk_edit
from tagpup.services import convert as clip_conversion
from tagpup.services import faces as face_actions
from tagpup.services import file_changes, file_only, folder_marks
from tagpup.services import libraries as library_actions
from tagpup.services import library_view
from tagpup.services import people as people_service
from tagpup.services import photo_writes
from tagpup.services import photos as photo_actions
from tagpup.services import selection as selection_service
from tagpup.services import tagging as tagging_actions
from tagpup.services import tags as tags_service
from tagpup.services import thumbnails
from tagpup.services import today as on_this_day
from tagpup.services import recent
from tagpup.web import auth, bytes_served, desktop, responses, security, state

logger = logging.getLogger(__name__)

routes = Blueprint("tagpup", __name__)

#: Folder suggestions offered while a path is typed, at most.
AUTOCOMPLETE_LIMIT = 15

#: How long the browser may keep a photo it was sent: the page puts the photo's mtime in
#: the URL, so a rotated photo is asked for again.
PHOTO_CACHE_SECONDS = 86400

#: How long the browser may keep a thumbnail whose URL carries the file's stamp (`v`): a changed file has a
#: new URL, so a year is safe.
THUMB_CACHE_SECONDS = 31536000

#: What the query says when it means yes.
YES = ("1", "true", "yes", "on")


# ---- What the server keeps for each library --------------------------------------------

class FolderCache:
    """What the page was last shown of each folder it opened: {folder key: {photo key:
    page record}}. Written by a scan, kept true by every write the page makes through
    this server, and read by Suggest for the folder's photos.

    A scan is kept with the library's photos and taxonomy counters as they were before the scan
    (`stamp`, tagpup.services.photos.scan_stamp), and `get` hands it back only while they are
    where they were. That is the one way a scan goes stale (contract table row 11): every write
    of a held photo's row moves the photos counter, whoever makes it -- this server's writes,
    the tag tree's rewrites, an undo, a sync, the indexer, a CLI write, a snapshot restore
    -- a move of a root moves it too (its salt), and an edit of the tree moves the taxonomy one.
    The scan after one is read again from the library's rows, at the cost of a stat of each file.
    `peek` is `get` without that check, for a caller that wants the scan's spellings and not its
    content.

    A write to a photo of a folder the library does not hold is its file's only and moves no
    counter: its records are patched (`entries_for`, `move_all`), or, for a time shift, which reads
    nothing back, every map holding a photo it wrote is let go (`let_go_of`). A scan stores its whole recursive walk
    under the scanned folder's key, so a
    photo in a subfolder is filed under an ancestor, not under its own directory; `entries_for`
    finds every map holding a photo, since a folder and a subfolder of it may both have been
    scanned. A map's keys change only here (`move_all`, `forget`) and are read as a copy (`snapshot`), all under the lock:
    a scan of an ancestor never sees a rename half done (#2907).

    None of those moves a counter either, so each moves the cache's own `generation` and marks the photos it changed with
    it, whether a map holds them or not (a scan under way may: it is in no map yet). A scan takes the generation with the
    counters before it reads (`began`); one that holds a photo changed since may hold its file as it was before (a second
    page's scan of a Just-look folder racing a shift's `let_go_of`), and `put` hands it back to its caller without keeping
    it (#4111), at the cost of one more scan of that folder when it is next opened. A scan holding none of them is kept: a
    write in one folder, or a long bulk edit's chunks, let go of no scan of another. The same marks tell a bulk edit's
    reply which of its photos were written again after their chunk (`changed_after`). A mark is a number a photo this
    server wrote, let go with the cache.
    """

    def __init__(self, library=None):
        self._library = library
        self._maps = {}
        self._stamps = {}
        self._lock = threading.Lock()
        #: Moved by every change of a photo's record or key that moves no counter (entries_for, forget, let_go_of, move_all),
        #: and the last one of each photo changed so, {photo key: generation} (_changed_now): a scan that began before a change
        #: of a photo it holds is not kept (put).
        self._generation = 0
        self._changed = {}

    def _changed_now(self, photo_keys):
        """Under the lock: these photos changed now (their records, their keys, their maps let go)."""
        self._generation += 1
        for photo_key in photo_keys:
            self._changed[photo_key] = self._generation

    def stamp(self):
        """The library's photos and taxonomy counters now (photos.scan_stamp): taken before a scan, given to `put` with
        it, so a write that lands during the scan costs one more scan later and is never missed."""
        return photo_actions.scan_stamp(self._library) if self._library is not None else None

    def began(self):
        """What a scan takes before it reads, for `put`: the counters (`stamp`) and the cache's generation."""
        return self.stamp(), self.generation()

    def generation(self):
        """The cache's generation now: what a change after this moment is later than (changed_after)."""
        with self._lock:
            return self._generation

    def changed_after(self, photo_path, generation):
        """Was this photo changed through this cache (a write of this server: entries_for, forget, let_go_of, move_all) after
        `generation`?"""
        with self._lock:
            return self._changed.get(paths.key(photo_path), 0) > generation

    def get(self, folder):
        key = paths.key(folder)
        with self._lock:
            held = self._maps.get(key)
            if held is None:
                return None
            kept = self._stamps.get(key)
        if kept == self.stamp():
            return self.snapshot(folder)
        with self._lock:
            if self._maps.get(key) is held:
                del self._maps[key]
                self._stamps.pop(key, None)
        return None

    def peek(self, folder):
        return self.snapshot(folder)

    def put(self, folder, photos, began=None):
        """Keep a scan; `began` is `self.began()` as it was before the scan (taken now when not given). A scan holding a
        photo changed since it began, which the counters do not see, is not kept (#4111). Returns a copy of it taken under
        the lock, which is what the caller reads (`snapshot`)."""
        stamp, generation = self.began() if began is None else began
        with self._lock:
            if generation != self._generation and any(self._changed.get(key, 0) > generation for key in photos):
                return dict(photos)
            self._maps[paths.key(folder)] = photos
            self._stamps[paths.key(folder)] = stamp
            return dict(photos)

    def clear(self):
        with self._lock:
            self._maps.clear()
            self._stamps.clear()

    def entries_for(self, photo_path):
        """(the photo's mark, every map holding it as (map, record) pairs), for the caller to patch: a scan under way that
        holds it is not kept, and a change of it after this one passes the mark (changed_after)."""
        photo_key = paths.key(photo_path)
        with self._lock:
            self._changed_now([photo_key])
            mark = self._generation
            maps = list(self._maps.items())
        found = []
        for folder_key, photos in maps:
            if not paths.is_under(photo_path, folder_key):
                continue
            record = photos.get(photo_key)
            if record is not None:
                found.append((photos, record))
        return mark, found

    def snapshot(self, folder):
        """A copy of the folder's map taken under the lock, or None when none is held: what `get`, `peek` and `put` hand
        back, since a `move` re-keys the map itself and a reader walking it outside the lock would see it change size
        (#2907, #2910). The records in it are the map's own, so a patch of one (`entries_for`) shows in both; the live
        map is reached only through `entries_for`, `move_all`, `let_go_of` and `forget`."""
        with self._lock:
            held = self._maps.get(paths.key(folder))
            return None if held is None else dict(held)

    def forget(self, photo_path):
        """Take a photo's record out of every map holding it, under the lock (a photo deleted)."""
        photo_key = paths.key(photo_path)
        with self._lock:
            self._changed_now([photo_key])
            for folder_key, photos in self._maps.items():
                if paths.is_under(photo_path, folder_key):
                    photos.pop(photo_key, None)

    def let_go_of(self, photo_paths):
        """Drop every map holding one of these photos, under the lock, once a map: a write whose new records this server
        was not given (a bulk edit's shift reads nothing back), so the folder is scanned again when it is next opened
        rather than shown with what its photos held before (#4084). Returns how many maps were dropped."""
        keys = {paths.key(path) for path in photo_paths}
        with self._lock:
            self._changed_now(keys)
            held = [folder_key for folder_key, photos in self._maps.items() if not keys.isdisjoint(photos)]
            for folder_key in held:
                del self._maps[folder_key]
                self._stamps.pop(folder_key, None)
        return len(held)

    def move_all(self, moves):
        """Re-key each photo's record of [(old path, new path)], in every map holding it, under the lock: the one place a
        route changes a map's keys. Every record is found, and taken out, before any is put back, so a run of numbered
        names shuffled among themselves, or one taking the name of a file moved aside, moves each record once."""
        with self._lock:
            self._changed_now([paths.key(path) for move in moves for path in move])
            found = []
            for old, new in moves:
                old_key = paths.key(old)
                for folder_key, photos in self._maps.items():
                    if paths.is_under(old, folder_key) and old_key in photos:
                        found.append((photos, new, photos.pop(old_key)))
            for photos, new, held in found:
                photos[paths.key(new)] = held


folders = state.PerLibrary(FolderCache)


@routes.before_request
def _a_page_is_looking():
    """Whatever the page asks counts as use of what Suggest only looked at and kept in memory in the library
    the page is in, so it is not let go under an owner who is reviewing it
    (tagpup.jobs.suggestions.touch_looks)."""
    library = state.current()
    suggestion_jobs.touch_looks(library.key if library is not None else None)

#: The name the folder scans are kept under in the process's idle registry.
FOLDER_SCANS = "folder scans"
#: ... and the suggestions of folders the library does not hold, which live in memory only.
LOOKED_SUGGESTIONS = "looked-at suggestions"


def idle_caches(idle):
    """Register the folder scans in the process's idle registry (tagpup.core.idle, the
    runtime's): each library's scanned folders, let go when unused for the idle period
    and scanned again at their next open; kept while a Suggest run is under way, which
    started from a scan."""
    idle.register(FOLDER_SCANS, folders.release, in_use=lambda: suggestion_jobs.running() > 0)
    folders.on_use = lambda: idle.used(FOLDER_SCANS)
    # What a Suggest in a folder the library does not hold found, kept in memory only.
    # One entry for each library, so one the owner is not working in is let go whatever the other is used for.
    def looks_used(library_key):
        name = "%s (%s)" % (LOOKED_SUGGESTIONS, library_key)
        idle.register(name, lambda: suggestion_jobs.release_looks(library_key),
                      in_use=lambda: suggestion_jobs.running_in(library_key) > 0)
        idle.used(name)
    suggestion_jobs.on_looks_use = looks_used


def _folder_photos(library, folder, force=False):
    """The folder's photos as the page was shown them: the one filler of the cache. Scanned now when they have not
    been, when the library moved since (FolderCache.get), or when `force` (the page's Refresh); an empty folder is
    walked again each time, so photos copied in after it was first opened show. Opening a folder, Suggest (on the
    run's own thread, with the library it was handed) and a time shift. A copy of the kept map (FolderCache.snapshot),
    safe to walk while a write re-keys the map."""
    cache = folders.of(library)
    found = None if force else cache.get(folder)
    if not found:
        began = cache.began()
        with state.fields(library) as fields:
            found = cache.put(folder, photo_actions.scan_folder(library, folder, fields), began)
    return found


def _wanted_path():
    """The request's `path`, or None, as Flask decoded it. The old routes decoded it a
    second time, and a name holding "%41" became one holding "A" (docs/findings.md, #32)."""
    return request.args.get("path") or None


def _a_folder(folder):
    """Is `folder`, as a request sent it, a folder now? Through photos.folder_state, which waits a moment on a network
    share: what the folder box's suggestions ask. A route that acts on a folder refuses it by responses.folder_refused."""
    return isinstance(folder, str) and bool(folder) and photo_actions.folder_state(folder) == "there"


def _sorted(library, folder, photos):
    """A folder's records in the order the page shows them, each a copy carrying its `order` (photos.taken_order), the
    key the page sorts by, and a photo with faces its `faces` mark (faces.marks_under, read now: naming a face changes
    no record the FolderCache keeps): given in the reply, never kept in the FolderCache, whose records a write patches."""
    marks = face_actions.marks_under(library, folder)
    shown = []
    for order, record in sorted(((photo_actions.taken_order(record), record) for record in photos.values()),
                                key=lambda pair: (pair[0], paths.name_order(pair[1].get("path")))):
        mark = marks.get(paths.key(record["path"]))
        shown.append({**record, "order": order, **({"faces": mark} if mark else {})})
    return shown


# ---- The folder ---------------------------------------------------------------------------

@routes.post("/api/browse-folder")
def browse_folder():
    try:
        return jsonify({"path": desktop.ask_for_folder()})
    except Exception as e:
        logger.error("Could not ask for a folder: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/autocomplete-folder")
def autocomplete_folder():
    """Folders on this machine that start with what was typed, for the path box. A
    desktop question, like the folder dialog, so it stays in the web layer."""
    typed = request.args.get("path")
    if not typed:
        return jsonify([])
    return jsonify(_folder_suggestions(typed.strip()))


def _folder_suggestions(typed):
    if not typed:
        return [letter + ":\\" for letter in string.ascii_uppercase
                if photo_actions.file_stamp(letter + ":\\") is not None]
    typed = os.path.expandvars(typed)
    if re.match(r"^[a-zA-Z]$", typed):
        return [typed.upper() + ":\\"]
    if re.match(r"^[a-zA-Z]:$", typed):
        return [typed.upper() + "\\"]
    norm = os.path.normpath(typed)
    if typed.endswith(("\\", "/")):
        base_dir, prefix = norm, ""
    else:
        base_dir, prefix = os.path.dirname(norm), os.path.basename(norm).lower()
    found = []
    try:
        if _a_folder(base_dir):
            for name in photo_actions.subfolders(base_dir) or ():
                if not prefix or name.lower().startswith(prefix):
                    found.append(os.path.join(base_dir, name))
    except Exception:
        pass
    return found[:AUTOCOMPLETE_LIMIT]


@routes.get("/api/folder/scan")
def folder_scan():
    library = state.require()
    folder = _wanted_path()
    if not folder:
        return responses.error(400, "Missing 'path' parameter")
    force = (request.args.get("force") or "false").lower() == "true"
    refused = responses.folder_refused(folder)
    if refused:
        return refused
    folder = paths.stored(folder)
    return jsonify(_sorted(library, folder, _folder_photos(library, folder, force)))


@routes.get("/api/folder/membership")
def folder_membership():
    """What this library holds of a folder (tagpup.services.libraries.membership): what the
    page asks as a folder opens, to ask before adding one the library does not hold. No
    other library is opened. `mark`: the folder's own mark in the Folders tab's words (tagpup.services.folder_marks.mark_of:
    held, new_files, disk_only, ignored, queued, indexing, unanswered; null for a folder gone; none in a could_not_check answer), which with `photos_held` says whether the page
    only looks (disk_only holding none of the library's photos under it: web/tagpup/membership.js); `suggest_looks`, the
    server's own answer of whether Suggest only looks here (libraries.suggest_how's rule), which the page reads for what
    it says of Suggest; `photos_not_held` and `folders_not_held` for the head's Add. Both counts, `suggest_looks` too,
    are absent from a could_not_check answer."""
    library = state.require()
    folder = _wanted_path()
    if not folder:
        return responses.error(400, "Missing 'path' parameter")
    # A folder on a network share is looked at by membership_checked, which tells a share away from a folder gone.
    refused = None if library_actions.on_a_network_drive(folder) else responses.folder_refused(folder)
    if refused:
        return refused
    # Bounded, and one walk of a folder at a time (findings #568): a page asks it of a library view's folder too.
    answer = library_actions.membership_checked(library, folder, runtimes.peek_settings(library).ignored)
    if answer.get("could_not_check"):
        return jsonify(answer)      # a share away or a walk too long: not looked at again for its mark
    try:
        mark = folder_marks.mark_of(library, folder, state.runtime().index_queues.of(library).active,
                                    own=answer.get("photos_direct"))
    except OSError as e:     # the folder was there; Windows will not list it
        return responses.error(403, "TagPup could not list the folders in %s: %s" % (folder, e.strerror or type(e).__name__))
    return jsonify(dict(answer, mark=mark))


@routes.post("/api/folder/add")
def folder_add():
    """Add a folder to this library, as the person asked: "Add to <library>"
    (tagpup.runtime.Runtime.add). It is the library's at once -- Suggest may start --
    and it is queued to be indexed, with its subfolders, as new work: behind the new work asked before it and ahead of
    any job that only re-checks (IndexQueue.start's `new`; docs/plans/new-work-first.md)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    folder = body.get("folder_path")
    refused = responses.folder_refused(folder)
    if refused:
        return refused
    result = state.runtime().add(library, [folder])
    suggestion_jobs.dropped_by_add(library, [folder])
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": result.ok, "status": "running", "library": picker_name(os.path.basename(library.path)),
                    "folder": paths.stored(folder), **result.details})


@routes.get("/api/folder/suggest-status")
def folder_suggest_status():
    library = state.require()
    folder = _wanted_path()
    if not folder:
        return responses.error(400, "Missing 'path' parameter")
    # Under the spellings this server's scan gave the page (tagpup.jobs.suggestions).
    status = suggestion_jobs.runs_for(library).status(folder, folders.of(library).peek(folder))
    return jsonify(people_service.annotate_suggestions(library, status))


@routes.post("/api/folder/suggest-start")
def folder_suggest_start():
    """Suggest tags for a folder's photos (tagpup.jobs.suggestions). 409, nothing started, when the person may not start
    one now: one of theirs is under way, or the process is busy with others' (suggestions.room_for)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    folder = body.get("folder_path")
    refused = responses.folder_refused(folder)
    if refused:
        return refused
    folder = paths.stored(folder)
    # Asked before the folder is walked; start asks it again as it claims the run's place.
    try:
        suggestion_jobs.room_for(library, folder)
    except responses.ANSWERED as why:
        return responses.of(why)
    # In a folder the library holds, Suggest keeps what it finds as rows -- faces, vectors,
    # what it offered -- for every photo it looks at. In one it does not hold it only looks:
    # the photos are analysed against what the library holds and what is found stays in
    # memory, nothing added to the library (tagpup.jobs.suggestions). Decided here, now, by the
    # library's own answer. Its ignored folders are passed over, as sync passes them (not held,
    # not offered); an ignored folder itself is not the library's to suggest in.
    ignored = runtimes.peek_settings(library).ignored
    try:
        refusal, looking = library_actions.suggest_how(library, folder, ignored)
    except Exception as e:
        # Whether the library holds the folder is not known: nothing is run, in memory or
        # in the library.
        logger.error("Could not ask %s whether it holds %s: %s", library.name, folder, e)
        return responses.error(503, "Could not ask %s what it holds just now (%s): nothing was started. Try again."
                               % (picker_name(os.path.basename(library.path)), responses.told(e)))
    if refusal:
        return responses.error(409, refusal)

    def photos():
        # A folder's photos and its clips (scan_folder): a clip is offered tags alone (the suggester's face step).
        in_ignored = library_actions.ignored_photos(ignored)
        return {key: meta for key, meta in _folder_photos(library, folder).items() if not in_ignored(meta["path"])}
    runtime = state.runtime()
    work = suggestion_jobs.work_for(library, photos, runtime, runtime.index_queues.of(library), looking=looking,
                                    held_now=(lambda: not library_actions.suggest_how(library, folder, ignored)[1])
                                    if looking else None)
    try:
        status = suggestion_jobs.runs_for(library).start(folder, work)
    except responses.ANSWERED as why:   # another start took the place since room_for
        return responses.of(why)
    return jsonify({"success": True, "status": status, "in_memory": looking})


@routes.post("/api/folder/suggest-cancel")
def folder_suggest_cancel():
    """Stop a folder's Suggest (tagpup.jobs.suggestions.SuggestionRuns.cancel): at once while
    it waits for the folder's index or for the graphics card, else once the photos in hand
    are done; what it kept stays. `cancelled`: whether a run was told to stop."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    folder = body.get("folder_path")
    if not folder or not isinstance(folder, str):
        return responses.error(400, "Missing 'folder_path'")
    return jsonify({"success": True, "cancelled": suggestion_jobs.runs_for(library).cancel(folder)})


@routes.post("/api/folder/auto-apply")
def folder_auto_apply():
    library = state.require()
    body = request.get_json(silent=True) or {}
    folder = body.get("folder_path")
    refused = responses.folder_refused(folder)
    if refused:
        return refused
    suggestions = suggestion_jobs.runs_for(library).suggestions(folder)
    if suggestions is None:
        return responses.error(400, "No suggestions found for this folder")
    photo_paths = body.get("photo_paths")
    if photo_paths:
        wanted = {paths.key(p) for p in photo_paths}
        suggestions = {k: v for k, v in suggestions.items() if paths.key(k) in wanted}
    # Apply exactly what the panel offered (tagpup.core.suggesting.offered_tags), a person filed as a
    # click on their chip files them (tagging.person_filer), the tree read once.
    try:
        # The page's records are told in the order the files were written.
        with file_changes.batch_exclusively(library, "apply suggestions", len(suggestions)):
            with state.fields(library) as fields:
                result = tagging_actions.apply_suggestions(library, suggestions, fields)
            if result.refused:
                return _refused_after_writing(library, result)
            records_written(library, result)
    except responses.ANSWERED as why:
        # Conflict: too many batches wait ahead (tagpup.services.batches); Refused: more photos than a write may name
        # (file_changes.too_many), or cancelled before its turn. Nothing was written.
        return responses.of(why)
    except Exception as e:
        logger.error("Error auto-applying suggestions: %s", e)
        return responses.error(500, str(e))
    # `change`: the id of the held photos' change (None: nothing held was written), which History undoes (the header Undo).
    if not result.ok:
        logger.error("Error auto-applying suggestions: %s", result.message())
        return responses.error(500, result.message(), written=_written_tags(result), change=result.details.get("change"))
    return jsonify({"success": True, "written": _written_tags(result), "change": result.details.get("change"),
                    **_where(result)})


@routes.post("/api/folder/rename-photos")
def folder_rename_photos():
    """Smart Rename of a `selection` -- {"ids"}, {"source", "excluded"} or {"paths"}, as /api/library/bulk-edit takes it
    (tagpup.services.selection.resolve) -- with `grouping`: one folder's photos (photos.smart_rename refuses more before a
    file is read or renamed; a view's selected rows are read first, for their paths and order). A folder opened from the disk (by paths) is numbered in its scan's order, what the page shows; a view's photos by
    the index's Date Taken then id (photos.in_rename_order). `updated_photos`, the folder as the page is about to show it,
    answers a selection by paths alone: a view reads its own photos again."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    grouping = (body.get("grouping") or "").strip()
    try:
        chosen = selection_service.read(library, body.get("selection"))
        resolved = selection_service.resolve(library, chosen)
    except responses.ANSWERED as why:
        return responses.of(why)
    if not resolved.ids and not resolved.no_row:
        return responses.error(400, "No photos selected for renaming")
    folder = None
    try:
        if chosen.paths is not None:
            photo_paths = [paths.stored(p) for p in chosen.paths]
        else:
            photo_paths = photo_actions.in_rename_order(library, resolved.ids)
        folders = photo_actions.folders_of(photo_paths)
        if len(folders) == 1:
            (folder,) = folders.values()
            refused = responses.folder_refused(folder)
            if refused:
                return refused
        if chosen.paths is not None and folder is not None:
            # A folder from the disk: in the order the page shows it, its scan's -- when each was taken, then its name
            # (paths.name_order) -- the scan kept while the library has not moved and read again when it has (_folder_photos: a
            # kept scan gone stale answered nothing, and every photo sorted by its file time, #3769). Keyed by paths.key.
            known = _folder_photos(library, folder)

            def taken(photo_path):
                record = known.get(paths.key(photo_path))
                return photo_actions.taken_order(record) if record else "~"

            photo_paths = sorted(photo_paths, key=lambda p: (taken(p), paths.name_order(p)))
        with state.fields(library) as fields:
            result = photo_actions.smart_rename(library, photo_paths, grouping, state.rename_format(library), fields)
        if result.refused:
            return responses.refused(result)
        # What the server keeps follows every photo the rename wrote, and every file it moved aside, whatever stopped
        # it after (#2892): the records of each folder map holding one -- this folder's, and an ancestor's whose walk
        # took it in -- under its new name with its file's stamp, and Suggest's looks (#547). A held photo's saved
        # suggestions are kept by its id, and went with its row.
        renamed = result.details.get("renamed") or {}
        _followed_rename(library, [(old, new, old in renamed)
                                   for old, new in (result.details.get("updated_paths") or {}).items()]
                         + [(old, new, True) for old, new in (result.details.get("moved_aside") or {}).items()])
        if not result.ok and not renamed:
            return responses.error(500, result.message())
        if chosen.paths is None:
            # A view's photos: the page reads the view again; no folder is scanned for it.
            reply = {"updated_paths": result.details["updated_paths"], **_where(result)}
            if not result.ok:
                return responses.error(500, result.message(), **reply)
            return jsonify({"success": True, "index_rows_moved": result.details["index_rows_moved"],
                            "index_skipped": [new for _, new in result.details["index_skipped"]], **reply})
        # The folder as the page is about to show it, its clips with its photos: the scan kept, followed, while the
        # library has not moved; scanned again when it has (a held photo's row moved; FolderCache.get).
        try:
            photos = _folder_photos(library, folder)
        except Exception as again:
            if result.ok:
                raise
            # Some were renamed before it stopped (the second part of a mixed rename) and the folder cannot be
            # scanned just now: a plain error (the page's Refresh reads the files).
            logger.error("Could not read %s again after a part-way rename: %s", folder, again)
            return responses.error(500, result.message())
        if not result.ok:
            # The page is told which names changed, so it shows them instead of the old ones.
            return responses.error(500, result.message(), updated_paths=result.details["updated_paths"],
                                   updated_photos=_sorted(library, folder, photos))
    except Exception as e:
        # The rename mostly raises when it renamed nothing, but it can raise with files already moved (the move-aside of
        # a file not asked for, outside rename_all's try; file_changes.rename failing in _record_renames after
        # rename_all returned): then no follow-up ran, the answer is a 500, and the kept scans serve the old names until
        # the library's counter moves, the idle period lets them go or the page's Refresh reads the files (#2906).
        logger.error("Error smart renaming photos: %s", e, exc_info=True)
        return responses.error(500, str(e))
    return jsonify({
        "success": True,
        "updated_paths": result.details["updated_paths"],
        "updated_photos": _sorted(library, folder, photos),
        "index_rows_moved": result.details["index_rows_moved"],
        "index_skipped": [new for _, new in result.details["index_skipped"]],
        **_where(result),
    })


# ---- One photo ---------------------------------------------------------------------------

@routes.get("/api/face-crop")
def face_crop():
    """A face's crop (tagpup.services.photos.face_crop)."""
    library = state.require()
    face_id, refusal = _id_asked()
    if refusal is not None:
        return refusal
    try:
        crop = photo_actions.face_crop(library, face_id, state.withheld())
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error serving face crop %s: %s", face_id, e)
        return responses.error(500, str(e))
    return responses.image(crop, "image/jpeg")


@routes.get("/api/photo-file")
def photo_file():
    # By its id, or by its path to this PC's own browser only (#4293); turned upright, and kept by the browser for a
    # day (PHOTO_CACHE_SECONDS). `stored=1`, the Faces page's, is the pixels as stored, kept by nothing: it draws face
    # boxes over them in their coordinates (docs/findings.md, #1).
    stored = request.args.get("stored") == "1"
    return responses.photo(request.args.get("id"), request.args.get("path"), request.args.get("size"),
                           upright=not stored, cache_seconds=None if stored else PHOTO_CACHE_SECONDS,
                           library_of=state.require, own_browser=security.own_browser(), withheld=state.withheld())


@routes.get("/api/library/navigator")
def library_navigator():
    """The counts of one section of the navigator (tagpup.services.library_view.navigator); the folders name those
    this library's index queue holds (IndexQueue.active)."""
    library = state.require()
    try:
        return jsonify(library_view.navigator(library, request.args.get("section"),
                                              state.runtime().index_queues.of(library).active, state.withheld()))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading the navigator: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/library/folder-children")
def library_folder_children():
    """The folders a branch of the Folders tab shows from the disk, each with its mark (tagpup.services.folder_marks):
    those `path` holds, or the library's roots when no `path` is given. Marked by this library's rows, settings and index
    queue (IndexQueue.active) alone. Refused 503 with the share's sentence when
    `path` is on a network share that did not answer, 400 when it is not there, 403 when Windows will not list it."""
    library = state.require()
    folder = _wanted_path()
    in_bin = photo_actions.kept_folder_refusal(folder)
    if in_bin is not None:
        return responses.refused(in_bin)
    try:
        found = folder_marks.children(library, folder, state.runtime().index_queues.of(library).active)
    except responses.ANSWERED as why:
        return responses.of(why)
    except (FileNotFoundError, NotADirectoryError):
        return responses.refused(photo_actions.folder_refusal(folder, "gone"))
    except OSError as e:
        # A listing that failed as the share went, or the folder with it, is refused as every page refuses it (folder_state's
        # word, #3976); a folder that is there but will not be listed: Windows refused it. Not the server's fault.
        refusal = photo_actions.folder_refusal(folder)
        if refusal is not None:
            return responses.refused(refusal)
        return responses.error(403, "TagPup could not list the folders in %s: %s" % (folder, e.strerror or type(e).__name__))
    if found is None:
        return responses.refused(photo_actions.folder_refusal(folder, "unanswered"))
    return jsonify(found)


def _source_asked():
    """(kind, value, recursive, order, media) a library view's request names: the query of a GET, or the JSON body
    of a POST -- a union of 1,000 folders on a share is longer than an address the server reads (#696), so the page sends
    a union in a body. A folder is named by `folder`, which the Roots ingress resolves through the first place of its root
    like every path of a request (in the query or the body); the other kinds by `value` (a union's: its list, or that list
    as JSON text)."""
    if request.method == "POST":
        body = request.get_json(silent=True)
        body = body if isinstance(body, dict) else {}
        kind = body.get("kind")
        value = (body.get("folder") or body.get("value")) if kind == "folder" else body.get("value")
        return kind, value, body.get("recursive") is True, body.get("order"), body.get("media")
    kind = request.args.get("kind")
    value = (request.args.get("folder") or request.args.get("value")) if kind == "folder" else request.args.get("value")
    return (kind, value, (request.args.get("recursive") or "").lower() in YES, request.args.get("order"),
            request.args.get("media"))


def _shown_asked():
    """(show, aside) a gathering's view asks (library_view.gathering_ids): the query of a GET, the body of a POST."""
    if request.method == "POST":
        body = request.get_json(silent=True)
        body = body if isinstance(body, dict) else {}
        return body.get("show"), body.get("aside")
    return request.args.get("show"), request.args.get("aside")


#: A gathering's view is an admin's, as every gather route is (auth.NEEDS), though these routes are a viewer's.
GATHERING_IS_THE_ADMINS = "A gathering is the admin's to look through."


@routes.route("/api/library/ids", methods=["GET", "POST"])
def library_ids():
    """The whole ordered id list of a source, for a grid that jumps to the middle of it
    (tagpup.services.library_view.ids); a gathering's, its candidates and its folder's photos, for the admin alone."""
    library = state.require()
    kind, value, recursive, order, media = _source_asked()
    show, aside = _shown_asked()
    if kind == library_view.GATHERING and not auth.admin_here(library):
        return responses.error(403, GATHERING_IS_THE_ADMINS)
    try:
        return jsonify(library_view.ids(library, kind, value, recursive, order=order, media=media,
                                        withheld=state.withheld(), show=show, aside=aside, data_folder=config.data_dir()))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading the ids of a source: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/library/cards")
def library_cards():
    """The cards of the photos named by `ids` (at most 200), in that order; an id the library has no photo of is
    left out (tagpup.services.library_view.cards). Each card's file is looked at, once (`stale`: changed on disk, or
    missing), which the page marks on the card. With `kind=gathering&value=<id>`, the cards of that gathering's view
    (library_view.gathering_cards: its candidates by their ids negated), for the admin alone."""
    library = state.require()
    gathering = request.args.get("kind") == library_view.GATHERING
    if gathering and not auth.admin_here(library):
        return responses.error(403, GATHERING_IS_THE_ADMINS)
    try:
        if gathering:
            return jsonify({"cards": library_view.gathering_cards(
                library, config.data_dir(), library_view.gathering_of(request.args.get("value")),
                library_view.read_ids(request.args.get("ids"), signed=True), state.withheld())})
        return jsonify({"cards": library_view.cards(library, library_view.read_ids(request.args.get("ids")),
                                                     check_disk=True, withheld=state.withheld())})
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading cards of the library: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/library/covers")
def library_covers():
    """The cover of each browse row the page names (`rows`, at most 24): the first photo of the row's source and its
    thumbnail's URL, for the phone's Browse (tagpup.services.library_view.covers)."""
    library = state.require()
    try:
        return jsonify(library_view.covers(library, request.args.get("section"), request.args.get("rows"),
                                           state.withheld()))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading the covers of browse rows: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/library/recent-folders")
def library_recent_folders():
    """The folders holding the photos taken last, newest first, `limit` of them after the first `offset`, only those holding
    a photo with a cloud item when `among` names one (its `source` as JSON), each with Today's picks of it, and the cloud of
    the first page: the desktop's Recent view (tagpup.services.recent.folders)."""
    library = state.require()
    try:
        return jsonify(recent.folders(library, request.args.get("limit"), request.args.get("offset"),
                                      request.args.get("among"), state.withheld()))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading the recent folders: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/today")
def today_story():
    """On This Day's cards of the device's date (`md`, `year`) in its `scope` -- day, week or month --, the hero and the
    fallback with its reason, narrowed to the photos holding a cloud item when `among` names one (its `source` as JSON)
    (tagpup.services.today.story)."""
    library = state.require()
    try:
        return jsonify(on_this_day.story(library, request.args.get("md"), request.args.get("year"),
                                         request.args.get("scope"), request.args.get("among"), state.withheld()))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading On This Day: %s", e, exc_info=True)
        return responses.error(500, str(e))


# ---- On This Day: what is hidden from it (docs/plans/on-this-day.md, cut 4) ----

@routes.get("/api/today/hidden")
def today_hidden():
    """What the library hides from On This Day, the last hidden first, for the Hidden sheet
    (tagpup.services.today.hidden)."""
    library = state.require()
    try:
        return jsonify(on_this_day.hidden(library))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading what On This Day hides: %s", e, exc_info=True)
        return responses.error(500, str(e))


def _today_hiding(change):
    """Hide or unhide (`change`, services.today.hide or unhide) the one thing the body names -- {"photo": id},
    {"person": id} or {"day": "MM-DD"} --, as a change of the library's settings: {"success", "changed", "change"}."""
    library = state.require()
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    asked = {on_this_day.PHOTO: body.get("photo"), on_this_day.PERSON: body.get("person"),
             on_this_day.MONTH_DAY: body.get("day")}
    named = [(kind, key) for kind, key in asked.items() if key is not None]
    if len(named) != 1 or len(body) != 1:
        return responses.error(400, 'Name one thing: {"photo": id}, {"person": id} or {"day": "MM-DD"}.')
    try:
        state.settings(library)   # a library holding none is stamped before it is changed
        result = change(library, *named[0])
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error changing what On This Day hides: %s", e, exc_info=True)
        return responses.error(500, str(e))
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed, "change": result.details.get("change")})


@routes.post("/api/today/hide")
def today_hide():
    """Hide a photo, a person or a month-day of every year from On This Day (tagpup.services.today.hide)."""
    return _today_hiding(on_this_day.hide)


@routes.post("/api/today/unhide")
def today_unhide():
    """Show again in On This Day what was hidden (tagpup.services.today.unhide)."""
    return _today_hiding(on_this_day.unhide)


@routes.get("/api/today/cloud")
def today_cloud():
    """On This Day's cloud: the people and tags of the photos Today shows of a `window` (the `day` source's text the
    story answered), scored, or by count when `raw`, at most `limit` (tagpup.services.today.cloud)."""
    library = state.require()
    try:
        return jsonify(on_this_day.cloud(library, request.args.get("window"),
                                         (request.args.get("raw") or "").lower() in YES, request.args.get("limit"),
                                         state.withheld()))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading On This Day's cloud: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/library/photo")
def library_photo():
    """One photo of the library, by id, as a folder's scan describes it -- tags, people, title, raw metadata -- from the
    library's row (tagpup.services.library_view.photo): what the details panel opens a card in a library view with."""
    library = state.require()
    wanted = request.args.get("id") or ""
    if not (wanted.isascii() and wanted.isdigit()):
        # Digits only, as `ids` of the cards route: int() would read 1_0 as 10 and +5 as 5.
        return responses.error(400, "id must be a whole number.")
    photo_id = int(wanted)
    try:
        with state.fields(library) as fields:
            return jsonify({"photo": library_view.photo(library, photo_id, fields, state.withheld())})
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading photo %s of the library: %s", photo_id, e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/library/find")
def library_find():
    """The id of the photo at `path`, to land on it in a library view when the move is made from the folder it is in
    (tagpup.services.library_view.find); `id` null when the library holds no photo there."""
    library = state.require()
    try:
        return jsonify({"id": library_view.find(library, request.args.get("path"), state.withheld())})
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error finding a photo of the library: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.post("/api/library/selection/tally")
def library_selection_tally():
    """The tags and people a selection of photos carries, with how many photos carry each (phase 9d-1,
    tagpup.services.selection.tally): `selection` is a list of ids or a source minus the ids excluded."""
    library = state.require()
    body = request.get_json(silent=True)
    try:
        return jsonify(selection_service.tally(library, selection_service.read(
            library, body.get("selection") if isinstance(body, dict) else None), state.withheld()))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error tallying a selection: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.post("/api/library/selection/delete-check")
def library_selection_delete_check():
    """What a Delete of a selection would do with its files (#674, tagpup.services.selection.where_deleted): how many photos,
    and which of them TagPup's bin would not keep and would be deleted for good -- what the question before a Delete says.
    Nothing is deleted."""
    library = state.require()
    body = request.get_json(silent=True)
    try:
        return jsonify(selection_service.where_deleted(library, selection_service.read(
            library, body.get("selection") if isinstance(body, dict) else None)))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error checking where a delete would go: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.post("/api/library/bulk-edit")
def library_bulk_edit():
    """Edit a selection of photos by id, in this request (tagpup.services.bulk_edit): `{"op": "tags"|"people"|"shift"|"delete",
    "selection": SELECTION, "params": {...}}` answers when it is done, with what each photo came to: `changed` (of them
    `file_only` and `with_rows`, _where's words), `unchanged`, `skipped_missing`, `error_count` and the first 50 `errors`. A
    folder's paths no row is at are written by a tags or people edit (to their files only in a folder not held) and left by
    a delete. At most 5,000 photos (a selection of more
    is refused, nothing read); about a twentieth of a second each, so a large one takes minutes and the page says so.
    The edit is read and checked first (a tag the rules refuse, a name two people have), then the selection is resolved
    on the server, then written as one journaled change; it goes on to its end if the page stops waiting."""
    library = state.require()
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    try:
        edit = bulk_edit.prepare(library, body.get("op"), body.get("params", {}))
        resolved = selection_service.resolve(library, selection_service.read(library, body.get("selection")))
        # A delete deletes exactly the photos its question named, or nothing (#691).
        bulk_edit.refuse_if_changed(edit, resolved.ids, selection_service.token_of,
                                    lambda ids: selection_service.deleted_for_good(library, ids))
        # The server's kept scans take what each photo written now holds, as a write of the page's does: a photo of a folder
        # the library does not hold moves no counter, so nothing else would tell them (the photos the write left are not told).
        # Told a chunk at a time under the lock (records_written, through the batch), so a save let in between two chunks is
        # told after its photo's chunk, not put back by it; what each photo held when its chunk was told is kept with its
        # mark (`told`), so the reply leaves out a photo written again since (_bulk_written). A tag or people edit only: a
        # shift's result carries no tags, a delete none. A shift reads nothing back, so the scans kept of the folders
        # holding a photo it wrote are let go, once a folder, and read again when next opened (#4084).
        tagging = edit.op in (bulk_edit.TAGS, bulk_edit.PEOPLE)
        told = {}
        with state.fields(library) as fields:
            out = bulk_edit.run(library, edit, resolved.ids, fields, resolved.no_row,
                                told=(lambda result: told.update(records_written(library, result))) if tagging else None)
        if out.result is not None and edit.op == bulk_edit.SHIFT:
            folders.of(library).let_go_of(out.result.details.get("written") or {})
        written = _bulk_written(library, told)
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        # Not the text of the exception: it can name a path. The photos written before it keep the edit (History lists them).
        logger.error("Error in a bulk edit: %s", e, exc_info=True)
        return responses.error(500, "The bulk edit stopped (%s); the server's log says why. Photos already written keep the "
                                    "edit: make it again to do the rest." % type(e).__name__)
    # A folder's paths no row is at are among the photos it did, not missing, when the edit took them (Outcome.no_row).
    # `total`: the photos the edit took (a shift's narrowed to its camera's photos, never a clip: bulk_edit.run).
    return jsonify({"success": True, "op": edit.op, "total": out.taken, "requested": resolved.requested,
                    "missing": resolved.missing - out.no_row, "excluded": resolved.excluded, **out.reply(),
                    **({"written": written} if tagging else {})})


def _bulk_written(library, told):
    """A tags or people edit's `written`, for the page: what each photo it wrote, or found holding the edit already, held
    when its chunk was told (`told`, records_written's {path: (what it holds now, its mark)}), so the page's records take it
    as a one-photo write's reply is taken and nothing is scanned again (#4103). A photo written again by this server after
    its chunk was told -- a save let in between two chunks -- is not named: the save's own reply told the page what it
    holds, and the chunk's tags and stamp would put that back. Nor is a photo the edit did not write (an error, one left by
    a stop): no chunk told it."""
    cache = folders.of(library)
    return {path: now for path, (now, mark) in told.items() if not cache.changed_after(path, mark)}


def _id_of(wanted):
    """The whole number a request's `id` names, `wanted` as the request gave it (a query's text, a body's number): the
    one parse of an `id` and its sentences, Refused (400) when it is missing or names no whole number (#3725)."""
    if wanted is None or wanted == "":
        raise Refused("Missing 'id' parameter")
    try:
        return int(str(wanted))     # by its text: a body's 2.5 or true names no id
    except ValueError:
        raise Refused("Invalid 'id' parameter") from None


def _id_asked():
    """(the id the request's `id` names, None), or (None, the 400 reply): what the routes that answer a photo's
    picture or a face's crop by id read (_id_of)."""
    try:
        return _id_of(request.args.get("id")), None
    except Refused as why:
        return None, responses.of(why)


@routes.get("/api/photo-thumb")
def photo_thumb():
    """A photo's thumbnail by id, from the cache (tagpup.services.thumbnails). The URL carries the file's stamp
    (`v`, the modified time the card holds), so a thumbnail whose `v` is the file's is kept by the browser for a
    year; any other is revalidated by its ETag. A clip's is its poster frame. A photo that cannot be shown is a small placeholder (header
    X-TagPup-Thumb says which: damaged, unreadable, last known); an id with no photo is a 404 sentence. It says whether
    it is the photo full-size (bytes_served.sent: photos.full_size of its copy, a photo of 375 px or less), as every copy
    does."""
    library = state.require()
    photo_id, refusal = _id_asked()
    if refusal is not None:
        return refusal
    try:
        thumb = thumbnails.serve(library, photo_id, config.locate_ffmpeg, state.withheld())
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error serving the thumbnail of photo %s: %s", photo_id, e, exc_info=True)
        return responses.error(500, "The thumbnail could not be made: %s" % e)
    reply = Response(b"" if thumb.etag and request.if_none_match.contains(thumb.etag) else thumb.content,
                     status=304 if thumb.etag and request.if_none_match.contains(thumb.etag) else 200,
                     mimetype="image/jpeg")
    reply.headers["X-TagPup-Thumb"] = thumb.kind
    stamped = False
    try:
        stamped = thumb.is_version(float(request.args.get("v")))
    except (TypeError, ValueError):
        pass
    if thumb.etag:
        reply.set_etag(thumb.etag)
    reply.headers["Cache-Control"] = ("private, max-age=%d, immutable" % THUMB_CACHE_SECONDS
                                      if thumb.kind == thumbnails.OK and thumb.etag and stamped else "no-cache")
    return bytes_served.sent(reply, thumb.copy is not None and photo_actions.full_size(thumb.copy))


#: What /api/video-file, /api/clip/convert-plan and /api/clip/convert answer a request naming its clip by neither or
#: both of `id` and `path`.
ONE_OF_ID_OR_PATH = "Name the video by its 'id' or by its 'path': one of the two."
#: What /api/clip/playable-copy and /api/video-file's `copy=playable` answer a clip named by its path: a copy is kept by
#: the clip's row (its document id), which a clip of a folder no library holds has none of.
COPY_BY_ID = "Name the video by its 'id': a playable copy is kept only of a video of the library."


def _clip_asked(library, body=None):
    """The Video (tagpup.services.photos) the request names by exactly one of `id`, a video of the library, and `path`,
    any clip this PC reaches, one of a folder no library holds included (DECISIONS 2026-12-04, A CLIP IS PLAYED AND
    CONVERTED BY PATH; the path is the first place's spelling already, roots_ingress): in its query, or in `body`, its
    JSON body. Raises Refused (400) for neither or both, and for an id that is no number (_id_of); NotYours (403) for
    a path asked by anything but this PC's own browser (security.own_browser, #4293); what photos.video and video_at
    raise otherwise."""
    if body is None:
        wanted_id, wanted_path = request.args.get("id"), request.args.get("path")
    else:
        wanted_id, wanted_path = body.get("id"), body.get("path")
    if bool(wanted_id) == bool(wanted_path):
        raise Refused(ONE_OF_ID_OR_PATH)
    if wanted_path:
        if not security.own_browser():
            raise responses.NotYours(security.BY_ID_ONLY)
        return photo_actions.video_at(wanted_path)
    return photo_actions.video(library, _id_of(wanted_id), state.withheld())


@routes.get("/api/video-file")
def video_file():
    """A video's bytes by its id or its path (_clip_asked), a range at a time as the browser asks (tagpup.services.photos.video, video_bytes;
    tagpup.web.responses.ranged): 206 with at most VIDEO_SPAN bytes of a range (no range is the first), 416 for a range
    that cannot be answered. The URL carries the file's modified time (`v`), so the browser may keep the pieces a day,
    as a photo; Last-Modified is the file's. 404 for an id that is no video of the library or whose file is gone, 400 for
    neither or both of `id` and `path`, a non-numeric id, or a path that names no clip, 503 with Retry-After when the file cannot be reached just now (a share away), 409 "This video is being deleted."
    while a delete of its file is under way (tagpup.files.recycle_bin.being_deleted). A stream that cannot go on (the
    file changed, the share stopped answering, its delete began) ends short, and the browser asks again. To this PC only (403).
    `copy=playable` (with `id`): the bytes of its playable copy instead (photos.copy_of, made by POST
    /api/clip/playable-copy; the URL's `v` is the copy's), the clip's own rules above asked first; 404 NO_COPY when
    none is made, 400 for a clip named by its path or another `copy`."""
    library = state.require()
    copy = request.args.get("copy")
    if copy not in (None, "playable"):
        return responses.error(400, 'copy must be "playable".')
    if copy and request.args.get("path"):
        return responses.error(400, COPY_BY_ID)
    try:
        video = _clip_asked(library)
        if copy:
            video = photo_actions.copy_of(library, _id_of(request.args.get("id")), state.withheld())
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error reading a video: %s", e, exc_info=True)
        return responses.error(500, "The video could not be read (%s); the server's log says why." % type(e).__name__)
    reply = responses.ranged(request.range, video.size, video.content_type,
                             lambda start, length: photo_actions.video_bytes(video, start, length),
                             photo_actions.VIDEO_SPAN)
    if reply.status_code != 416:
        reply.headers["Cache-Control"] = responses.KEPT_BY_THE_BROWSER % PHOTO_CACHE_SECONDS
        reply.last_modified = video.mtime
    return reply


@routes.get("/api/clip/convert-plan")
def clip_convert_plan():
    """What a clip needs before a browser plays it (tagpup.services.photos.clip_plan, tagpup.files.convertible), named
    by its id or its path as /api/video-file's (_clip_asked): {"action": "NOTHING" | "REENCODE", "sentence", "replaces",
    "copy"} (`copy`: an HEVC clip, which POST /api/clip/playable-copy makes a playable copy of), asked by
    the photo panel when the browser did not play it (web/tagpup/media.js). Errors as /api/video-file's (404, 400, 409,
    503 with Retry-After), and 503 with
    ffprobe's sentence when it could not read the file just now, 400 with it when it cannot read it as a video. Reads
    the file's header through ffprobe, bounded, on the request's turn to decode (responses.decoding: past the wait, 503
    with Retry-After); writes nothing. Needs VIEW (auth.NEEDS), asked by both pages."""
    library = state.require()
    try:
        clip = _clip_asked(library)
        with responses.decoding():
            return jsonify(photo_actions.clip_plan(clip, config.locate_ffmpeg))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error asking what a video needs to play: %s", e, exc_info=True)
        return responses.error(500, "What the video needs to play could not be read (%s); the server's log says why."
                               % type(e).__name__)


@routes.post("/api/clip/playable-copy")
def clip_playable_copy():
    """The owner's click on an HEVC clip this browser does not decode (convert-plan's `copy`): start or join the making
    of its playable copy, an H.264 copy kept in the library's cache, never in a photo folder, the original untouched
    (tagpup.services.photos.playable_copy; docs/plans/hevc-playable-copy.md). Body {"id"}: a clip named by its path is
    refused 400 (COPY_BY_ID). 200 {"under_way": true} while it is made (ask again: a second ask joins it), {"ready":
    true, "v"} once it is there (play it at /api/video-file?id=&copy=playable&v=); 400 with a sentence for the file's
    own problem or a clip that needs no copy (NOT_COPIED); 503 with Retry-After for a moment's (the share, an update's
    drain, the disk full, the clip written meanwhile) and without ffmpeg; 404, 409 and 503 as /api/video-file's.
    Writes only under the library's cache."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    if body.get("path"):
        return responses.error(400, COPY_BY_ID)
    try:
        photo_id = _id_of(body.get("id"))
        made = photo_actions.playable_copy(library, photo_id, state.withheld(), config.locate_ffmpeg)
        if made.converted:
            # Whole seconds, as the copy's Last-Modified gives them: a page that found the copy and one that made it agree.
            return jsonify({"ready": True, "v": int(photo_actions.copy_of(library, photo_id, state.withheld()).mtime)})
        if made.under_way:
            return jsonify({"under_way": True})
        raise (Unavailable if made.again else Refused)(made.problem or photo_actions.NOT_COPIED)
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error making a video's playable copy: %s", e, exc_info=True)
        return responses.error(500, "The video's playable copy could not be made (%s); the server's log says why."
                               % type(e).__name__)


@routes.post("/api/clip/convert")
def clip_convert_start():
    """The panel's Convert (`mode` "convert", a clip that does not play) and Make smaller (MP4) (`mode` "shrink", one that
    does) of one clip, named by its id or its path as /api/video-file's (_clip_asked: a clip of a folder no library holds
    is converted by its path, its change this library's, DECISIONS 2026-12-04): tagpup.services.convert.start, a batch of
    one on a thread of the server, answered at once with its `ticket` (the Activity strip lists it, Cancel by it);
    /api/clip/converted?ticket= says how it ended. Body {"id" or "path", "mode", "stamp": {"mtime", "size"}}. Refused
    409 while its folder waits or runs in this library's index queue. The panel's confirm is convert-plan's `replaces`."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    mode = body.get("mode")
    if mode not in clip_conversion.MODES:
        return responses.error(400, 'mode must be "convert" or "shrink".')
    stamp, why = _stamp_of(body.get("stamp"))
    if why or stamp is None:
        return responses.error(400, why or 'stamp must be {"mtime": number, "size": number}.')
    try:
        source = _clip_asked(library, body).path
        result = clip_conversion.start(library, config.locate_ffmpeg, source, mode, stamp,
                                       state.runtime().index_queues.of(library),
                                       done=lambda source, how: _clip_converted(library, source, how))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error starting a video's conversion: %s", e, exc_info=True)
        return responses.error(500, "The video could not be converted (%s); the server's log says why." % type(e).__name__)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "ticket": result.details["ticket"], "library": library.name})


@routes.get("/api/clip/converted")
def clip_converted():
    """How the conversion `ticket` (POST /api/clip/convert) ended: {"done": false} while it is under way; else {"done":
    true} and what _clip_converted made of it. 404 for a ticket this server has none of."""
    library = state.require()
    ticket = request.args.get("ticket", "")
    if not (ticket.isascii() and ticket.isdigit()):
        return responses.error(400, "ticket must be a whole number")
    try:
        ended = clip_conversion.outcome(library, int(ticket))
    except responses.ANSWERED as why:
        return responses.of(why)
    return jsonify({"done": False} if ended is None else {"done": True, **ended})


def _clip_converted(library, source, how):
    """What the panel reads of a conversion of the clip at `source` that ended, `how` (convert.start's `done`, on its
    thread): convert_clip's Result, or what it raised. Converted: the folder maps follow it to its MP4 and take its stamp,
    and Suggest's looks are kept under the new name, as a Smart Rename does: {"success": true, "new_path", "renamed",
    "size_before", "size_after", "mtime", "size", "original_kept"?}. Refused: {"success": false, "error",
    "changed_on_disk"?, "size_before"?, "size_after"?}."""
    if isinstance(how, BaseException):
        if isinstance(how, responses.ANSWERED):
            return {"success": False, "error": str(how)}
        logger.error("Error converting %s: %s", source, how, exc_info=how)
        return {"success": False, "error": "The video could not be converted (%s); the server's log says why."
                % type(how).__name__}
    sizes = {key: how.details[key] for key in ("size_before", "size_after") if key in how.details}
    if not how.changed:
        return {"success": False, "error": how.message(), **responses.STATUS[how.refused_kind][1], **sizes}
    new_path = how.details["path"]
    renamed = not paths.same(source, new_path)
    left = photo_actions.file_stamp(new_path)
    _followed_rename(library, [(source, new_path, renamed)], stamps={paths.key(new_path): left})
    reply = {"success": True, "new_path": new_path, "renamed": renamed, **sizes, **_stamp_reply(left)}
    if how.details.get("original_kept"):
        reply["original_kept"] = how.details["original_kept"]
    return reply


@routes.post("/api/photo/open-explorer")
def photo_open_explorer():
    body = request.get_json(silent=True) or {}
    photo_path = body.get("path")
    refused = responses.file_refused(photo_path)
    if refused:
        return refused
    try:
        desktop.show_in_explorer(photo_path)
    except Exception as e:
        logger.error("Error opening explorer for %s: %s", photo_path, e)
        return responses.error(500, str(e))
    return jsonify({"success": True})


@routes.post("/api/photo/open")
def photo_open():
    """Open a photo in the application Windows associates with its type."""
    body = request.get_json(silent=True) or {}
    photo_path = paths.stored(body.get("path") or "")
    refused = responses.file_refused(photo_path)
    if refused:
        return refused
    if not desktop.is_openable(photo_path):
        return responses.error(400, "Not a photo file")
    try:
        desktop.open_photo(photo_path)
    except Exception as e:
        logger.error("Error opening %s: %s", photo_path, e)
        return responses.error(500, str(e))
    return jsonify({"success": True})


@routes.post("/api/photo/rotate")
def photo_rotate():
    library = state.require()
    body = request.get_json(silent=True) or {}
    photo_path = body.get("path")
    direction = body.get("direction")
    refused = responses.file_refused(photo_path)
    if refused:
        return refused
    photo_path = paths.stored(photo_path)
    try:
        # Anything but an explicit direction is refused by the service, with the
        # "rotate direction" kind's message, rather than taken for a right turn.
        with state.fields(library) as fields:
            result = photo_actions.rotate(library, photo_path, direction, fields)
        if result.refused:
            return responses.refused(result)
        if not result.ok:
            logger.error("Error rotating image %s: %s", photo_path, result.message())
            return responses.error(500, result.message())
        for _held, record in folders.of(library).entries_for(photo_path)[1]:
            record["mtime"] = result.details["mtime"]
            record["size"] = result.details["size"]
    except Exception as e:
        logger.error("Error rotating image %s: %s", photo_path, e)
        return responses.error(500, str(e))
    # The new mtime, which versions the page's image URLs: thumbnails are cached for a
    # day, so without a new URL the grid kept the old turn.
    return jsonify({"success": True, "mtime": result.details["mtime"], "size": result.details["size"], **_where(result),
                    **_pictures_refused(result)})


@routes.post("/api/photo/delete")
def photo_delete():
    library = state.require()
    body = request.get_json(silent=True) or {}
    photo_path = body.get("path")
    refused = responses.file_refused(photo_path)
    if refused:
        return refused
    try:
        with state.fields(library) as fields:
            result = photo_actions.delete(library, photo_path, fields, body.get("for_good") is True)
        if result.refused:
            # A file TagPup's bin would not keep: named (`not_kept`), for the page to ask, then send `for_good`.
            not_kept = result.details.get("not_kept")
            return (responses.refused(result, not_kept=not_kept, bin_full=result.details.get("bin_full", 0)) if not_kept
                    else responses.refused(result))
        if not result.ok:
            return responses.error(500, result.message())
        folders.of(library).forget(photo_path)
    except Exception as e:
        logger.error("Error deleting image %s: %s", photo_path, e)
        return responses.error(500, str(e))
    # What happened, never what was meant: kept in TagPup's bin for its days, or deleted for good as confirmed.
    name = picker_name(os.path.basename(library.path))
    for_good = bool(result.details.get("for_good"))
    keep_days = result.details.get("keep_days")
    where = ("Deleted for good, as you confirmed: %s." % result.details.get("why_for_good") if for_good
             else "Kept in TagPup's bin for %d days." % keep_days)
    reply = {"success": True, "for_good": for_good, "keep_days": keep_days, **_where(result)}
    if result.details.get(file_only.FILE_ONLY):
        # A photo of a folder the library does not hold: the file only.
        reply["message"] = "%s Nothing in %s changed: it does not hold this folder." % (where, name)
    else:
        reply["message"] = where
    return jsonify(reply)


#: The most files /api/deleted lists: its `count` and `bytes` are of every file, and a whole Empty removes them all.
DELETED_LISTED = 1000

#: What names a file of the bin to a page and back, in the order the service names it (recycle_bin.named).
_DELETED_NAMED = ("root", "top", "day", "path", "size")


def _deleted_reply(listing):
    """What a page is told of a recycle_bin.DeletedListing: the first DELETED_LISTED files, each by what names it and
    the day it goes: its root folder as the library's settings give it (the library.roots line the admin reads at
    /api/settings too), never the file's own place on the server; how many in all and their bytes, whether the list is cut, the roots that did not
    answer (`away`) and the digest a whole Empty is held to (`seen`)."""
    shown = listing.files[:DELETED_LISTED]
    return {"files": [{key: getattr(each, key) for key in _DELETED_NAMED + ("goes",)} for each in shown],
            "count": len(listing.files), "bytes": sum(each.size for each in listing.files),
            "cut": len(listing.files) > len(shown), "away": listing.away, "seen": listing.seen}


@routes.get("/api/deleted")
def deleted_photos():
    """What the library's TagPup bin keeps (tagpup.services.photos.deleted)."""
    library = state.require()
    try:
        listing = photo_actions.deleted(library)
    except responses.ANSWERED as why:
        return responses.of(why)
    return jsonify({"success": True, **_deleted_reply(listing)})


def _deleted_item(sent):
    """(the item a request names, in _DELETED_NAMED's order, or None; why it cannot be read)."""
    if sent is None:
        return None, None
    ok = (isinstance(sent, dict) and all(isinstance(sent.get(key), str) for key in _DELETED_NAMED[:4])
          and isinstance(sent.get("size"), int) and not isinstance(sent.get("size"), bool))
    if not ok:
        return None, "item must be {\"root\", \"top\", \"day\", \"path\": text, \"size\": number}, as /api/deleted lists it."
    return tuple(sent[key] for key in _DELETED_NAMED), None


@routes.post("/api/deleted/empty")
def empty_deleted_photos():
    """Remove for good one file of the library's TagPup bin (`item`) or all it holds (`all`, held to `seen`), and list
    it again (tagpup.services.photos.empty_deleted)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    item, why = _deleted_item(body.get("item"))
    if why:
        return responses.error(400, why)
    if item is None and (body.get("all") is not True or not isinstance(body.get("seen"), str)):
        return responses.error(400, "Say what to empty: {\"item\": a file /api/deleted lists} or {\"all\": true, "
                                    "\"seen\": its seen}.")
    try:
        result = photo_actions.empty_deleted(library, item, body.get("seen"))
        listing = photo_actions.deleted(library)
    except responses.ANSWERED as why:
        return responses.of(why)
    if result.refused:
        return responses.refused(result, **_deleted_reply(listing))
    size, left = result.details["bytes"], result.details["left"]
    message = "Removed %d file%s for good." % (result.changed, "" if result.changed == 1 else "s")
    if left:
        message += " %d could not be removed (open in another program, or its disk stopped answering): still kept." % left
    if listing.away:
        message += (" %d root folder%s did not answer: %s kept files were not listed, and none was removed."
                    % (len(listing.away), "" if len(listing.away) == 1 else "s", "its" if len(listing.away) == 1 else "their"))
    return jsonify({"success": True, "removed": result.changed, "removed_bytes": size, "left": left, "message": message,
                    **_deleted_reply(listing)})


def _stamp_of(sent):
    """((mtime, size) a write names, or None; why it cannot be read): the `stamp` of a request, {"mtime", "size"}, is
    the file's stamp as the record the page built the write from had it (docs: findings #533); absent is no check."""
    if sent is None:
        return None, None
    ok = (isinstance(sent, dict) and all(isinstance(sent.get(key), (int, float)) and not isinstance(sent.get(key), bool)
                                         for key in ("mtime", "size")))
    if not ok:
        return None, "stamp must be {\"mtime\": number, \"size\": number}."
    return (float(sent["mtime"]), int(sent["size"])), None


def _base_of(sent):
    """(the `base` a write names, {"tags": [str], "title": str} and the "caption" and "date_taken" it carries, None) or
    (None, why it cannot be read). A null one is
    refused as a shape: a page refuses a save from a photo it could not read before sending it, in its own words
    (web/common/photo-write.js UNREADABLE_SAVE)."""
    ok = (isinstance(sent, dict) and isinstance(sent.get("tags", []), list)
          and all(isinstance(tag, str) for tag in sent.get("tags", [])) and isinstance(sent.get("title", ""), str)
          and isinstance(sent.get("date_taken", ""), str) and isinstance(sent.get("caption", ""), str))
    if not ok:
        return None, ('base must be {"tags": [text], "title": text, "caption": text (a save of a caption), '
                      '"date_taken": text (a save of a date)}.')
    base = {"tags": sent.get("tags", []), "title": sent.get("title", "")}
    for key in ("caption", "date_taken"):
        if key in sent:
            base[key] = sent[key]
    return base, None


def _stamp_reply(stamp):
    """{"mtime", "size"} of a file's `stamp`, (mtime, size) as it was just looked at (None: none, said as nothing), for
    the page's record: the stamp its next write names."""
    return {"mtime": stamp[0], "size": stamp[1]} if stamp else {}


def _followed_rename(library, moves, stamps=None):
    """What the server keeps of photos follows a write of them that may have renamed them: `moves`, [(old path, new
    path, renamed)], `renamed` as the write says (a Smart Rename of one photo or of a folder's, a file that rename moved
    aside, a save renaming a photo after its title, a clip's conversion to its MP4): the one follow-up of them all
    (#2852, #2892). Renamed, Suggest's looks are kept under the new name (#547, #2415) and every folder map holding the
    photo, found under the name it had -- the folder's, and an ancestor's whose recursive walk took it in --, holds its
    record under the new path (a rename stays in the same directory). Every record is found before any moves, so a run
    that shuffles numbered names among themselves, or takes the name of a file moved aside, moves each record once.
    Renamed or not, each record takes the file's stamp now: the write wrote the file, and the next save from the record
    names that stamp (one look at each file a map holds). Memory only, nothing of the library's: a crash loses it with
    the maps, which are scanned again. `library` is the one the write was made in, handed on: the conversion's
    follow-up runs on its own thread, after the request that asked for it was answered. `stamps`, {paths.key(new
    path): (mtime, size) or None}, the files the caller looked at already since the write, not looked at again (None:
    there was none to see). The records, in the order of `moves`, for a write that tells them more of what it wrote."""
    moves = list(moves)
    renames = {old: new for old, new, renamed in moves if renamed}
    if renames:
        suggestion_jobs.runs_for(library).renamed(renames)
    cache = folders.of(library)
    found = [(old, new, renamed, cache.entries_for(old)[1]) for old, new, renamed in moves]
    records = []
    for _old, new, renamed, entries in found:
        for _held, record in entries:
            if renamed:
                record["path"] = new
                record["filename"] = os.path.basename(new)
            records.append(record)
        seen = stamps or {}
        written_stamp = (seen[paths.key(new)] if paths.key(new) in seen else photo_actions.file_stamp(new)) if entries \
            else None
        for _held, record in entries:
            _stamped(record, written_stamp)
    # The keys move last, under the cache's lock, all of them at once (#2907).
    cache.move_all([(old, new) for old, new, renamed, entries in found if renamed and entries])
    return records


@routes.get("/api/photo/smart-rename-parts")
def photo_smart_rename_parts():
    """What the photo's name holds of a Smart Rename name, for the box beside it: its grouping and number."""
    library = state.require()
    photo_path = request.args.get("path")
    if not photo_path:
        return responses.error(400, "Missing path")
    parts = renaming.parts_of(state.rename_format(library), os.path.splitext(os.path.basename(photo_path))[0])
    return jsonify({"grouping": parts[0] if parts else "", "number": parts[1] if parts else None})


@routes.post("/api/photo/smart-rename")
def photo_smart_rename():
    library = state.require()
    body = request.get_json(silent=True) or {}
    photo_path = body.get("path")
    if not photo_path:
        return responses.error(400, "Missing path")
    photo_path = paths.stored(photo_path)
    grouping = (body.get("grouping") or "").strip()
    try:
        with state.fields(library) as fields:
            result = photo_actions.smart_rename_one(library, photo_path, grouping, state.rename_format(library), fields)
        if result.refused:
            return responses.refused(result)
        if not result.ok:
            return responses.error(500, result.message())
        new_path = result.details["new_path"]
        renamed = bool(result.details["renamed"])
        # Keeping the name it had wrote the file too (photos.preserve_names): the records take its stamp all the same.
        left = photo_actions.file_stamp(new_path)
        _followed_rename(library, [(photo_path, new_path, renamed)], stamps={paths.key(new_path): left})
    except Exception as e:
        logger.error("Error smart renaming %s: %s", photo_path, e, exc_info=True)
        return responses.error(500, str(e))
    return jsonify({"success": True, "new_path": new_path, "renamed": renamed,
                    "updated_paths": result.details["updated_paths"], **_where(result), **_stamp_reply(left)})


@routes.post("/api/photos/write")
def photos_write():
    """The one entry point of a page's write of photo files (plan one-write-path; tagpup.services.photo_writes): `op`
    (PAGE_OPS: a time shift is a bulk edit's, POST /api/library/bulk-edit op `shift`), `group`, `changes` {path: {"id":
    photo id or null, the op's fields}}. Answered in one envelope
    whatever the op (_envelope): 200 when the write ran, a photo that failed among its `errors` and the others written;
    a refusal as its kind is answered (responses.refused: 409 `changed_on_disk` for a stale record or an id no longer at
    its path), the envelope beside the error. A write that raised (a share that stopped answering while one photo's
    save read it) is a 500 with its sentence, as every route answers one, never a page of HTML the page cannot read."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    op = body.get("op")
    if op not in PAGE_OPS:
        return responses.error(400, "op must be one of: %s." % ", ".join(PAGE_OPS))
    if op == photo_writes.TAGS:
        changes, why = _tag_changes(body.get("changes"))
    else:
        changes, why = _set_change(body.get("changes"))
    if why:
        return responses.error(400, why)
    if op == photo_writes.SET:
        ((path, (photo_id, _own)),) = changes.items()
        refused = responses.file_refused(path)
        # A path with no file: 400 for a photo named by its path alone; one named by its id is answered under the lock
        # (_moved: 409 when it was renamed since the page read it). A share that did not answer (503) refuses either.
        if refused and (photo_id is None or refused[1] != 400):
            return refused
    try:
        result, stamps = _write(library, op, changes, group=body.get("group"))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error writing photos (%s): %s", op, e, exc_info=True)
        return responses.error(500, str(e))
    reply = _envelope(op, changes, result, stamps)
    if result.refused:
        return responses.refused(result, **reply)
    return jsonify(reply)


def _write(library, op, changes, group=None):
    """The one write of photo files a page asks (POST /api/photos/write): the service's write (tagpup.services.photo_writes) and, once, here, what the server keeps of the photos told
    what it wrote (_told). A batch (over batches.CHUNK photos) takes its turn before the lock, and more than a write may
    name is refused before it (file_changes.batch_exclusively); the lock is held here, through every file (the service
    takes none: an id is checked under this hold), and the records are told under it, in the order the files were
    written. (the Result, {path: what the reply names of it, _told's} of each photo written). Raises responses.ANSWERED."""
    with file_changes.batch_exclusively(library, photo_writes.OPERATIONS[op], len(changes)):
        with state.fields(library) as fields:
            result = photo_writes.write(library, op, changes, fields,
                                        state.rename_format(library) if op == photo_writes.SET else None,
                                        group=group)
        return result, _told(library, op, changes, result)


def _told(library, op, changes, result):
    """The server's records of the photos `result` wrote take what their files hold now, and the reply names the same: a
    tag write's (records_written, the photos written before a failure or a stop included), a save's followed to the name
    a caption gave it (_followed_rename) with its title and caption. {path: what the reply names of it} of each photo
    written: a tag write's {"tags", "people", "mtime", "size"} (records_written's), a save's under the path it was asked by,
    with its "base", "new_path", "rename_failed" and "taken" (_envelope)."""
    if op == photo_writes.TAGS:
        told = records_written(library, result) if result.details.get("written") else {}
        return {path: now for path, (now, _mark) in told.items()}
    if not result.ok:
        return {}
    ((asked, (_id, _own)),) = changes.items()
    photo_path = paths.stored(asked)
    details = result.details
    new_path, renamed, tags = details["new_path"], details["renamed"], details["tags"]
    # The stamp the write recorded, taken after it; a rename, or a file not written, is looked at once.
    left = details.get("stamp") or photo_actions.file_stamp(new_path)
    people = photo_actions.people_of_each(library, {new_path: tags})[new_path]
    for record in _followed_rename(library, [(photo_path, new_path, renamed)], stamps={paths.key(new_path): left}):
        # Its title and caption as the file shows them now, by page_record's rule (#3719).
        raw_meta = photo_actions.record_written(record, new_path, tags, people, details["flat"], details["hierarchical"],
                                                details["dates"], details["texts"])
        record["tags"] = vocabulary.extract_tags(raw_meta)
    return {asked: {"tags": tags, "people": people, "base": details["base"], "new_path": new_path,
                    "rename_failed": details.get("rename_failed"), **_stamp_reply(left),
                    **(_taken_reply(details["taken"], left) if details["taken"] is not None else {"taken": None})}}


def _envelope(op, changes, result, written):
    """The one reply of POST /api/photos/write, whatever its op: `success` (nothing failed or was refused), `changed`,
    `attempted`, `skipped_missing` and `skipped` [{"path", "why"}], `error_count` and `errors` [{"path", "id", "why"}],
    `stopped` ({"after", "of"} when a stop ended it part-way, else null), `change` (the journal's, null for a file-only
    write), `file_only` and `with_rows`, `written` {path: {"mtime", "size"}, and a tag write's and a set's "tags" and
    "people" (everyone in the photo by the server's rule, photos.people_of_each: its keywords and its named faces), a set's
    "taken" and with it "order" (_taken_reply: the date the write left the photo with, on every save; "taken" null and no
    "order" when it has none -- a page takes them only from a save that sent a date), "base", "new_path", "rename_failed"}
    (`written`, _told's: what the server's records of them took), and `pictures_refused` and the faces it changed when there
    are any. What was written, not attempted."""
    ids = {paths.key(path): photo_id for path, (photo_id, _own) in changes.items()}
    details = result.details
    return {"success": result.ok, "changed": result.changed, "attempted": result.attempted,
            "skipped_missing": details.get(tagging_actions.SKIPPED_MISSING, 0),
            "skipped": [{"path": what, "why": why} for what, why in result.skipped],
            "error_count": len(result.errors),
            "errors": [{"path": what, "id": ids.get(paths.key(what)), "why": why} for what, why in result.errors],
            "stopped": details.get("stopped"), "change": details.get("change"), **_where(result), "written": written,
            **_pictures_refused(result), **_faces_unnamed(result)}


def _taken_reply(taken, stamp):
    """{"taken", "order"} of a photo a write gave the Date Taken `taken`, its file's `stamp` (mtime, size) after it: its
    date as the library spells it, and its place in its folder as a scan gives it (`order`, _sorted), so the page moves
    it there without a rule of its own."""
    return {"taken": taken, "order": dates.taken_sort_key(taken, stamp[0] if stamp else 0.0)}


#: The ops a page sends to POST /api/photos/write; a time shift is a bulk edit's (POST /api/library/bulk-edit op `shift`).
PAGE_OPS = (photo_writes.TAGS, photo_writes.SET)

#: What one photo of a bulk tag write's `changes` may say: the tags to add and the tags to take off.
CHANGE_KEYS = ("add", "remove")

#: What one photo of a write's `set` may say, beside its `id` (tagpup.services.photo_writes).
SET_KEYS = ("title", "tags", "date_taken", "stamp", "base", "caption")


def _photo_id(sent):
    """(the photo id a write names a photo by, None for none; why it cannot be read)."""
    if sent is None or (isinstance(sent, int) and not isinstance(sent, bool)):
        return sent, None
    return None, "id must be a photo id or null."


def _entries(changes, allowed, shape):
    """({path: (id or None, its entry)}, None) of a write's `changes`, {path: {...}}: each photo named once (under one
    spelling of its path), its entry an object of no key but `allowed`, its "id" a photo id or null; or (None, the
    sentence that refuses it, ending in `shape`)."""
    if not isinstance(changes, dict):
        return None, shape
    if not changes:
        return None, "The write names no photo. " + shape
    found, named = {}, set()
    for path, change in changes.items():
        if not path or not isinstance(change, dict) or set(change) - set(allowed):
            return None, shape
        if paths.key(path) in named:
            return None, "A photo is named once in a request: %s is named twice. " % os.path.basename(path) + shape
        named.add(paths.key(path))
        photo_id, why = _photo_id(change.get("id"))
        if why:
            return None, why + " " + shape
        found[path] = (photo_id, change)
    return found, None


def _tag_changes(changes):
    """({path: (id or None, {"add": [tags to add], "remove": [tags to take off]})}, None) of a tag write's `changes`,
    {path: {"id": photo id or null, "add": [tag], "remove": [tag]}} (a list left out is none), or (None, the sentence that
    refuses it). Nothing is checked of the tags here: what is added is the service's to check
    (tagpup.services.tagging.change_tags_of)."""
    shape = 'Send changes as {path: {"id": photo id or null, "add": [tags], "remove": [tags]}}, one entry for each photo.'
    found, why = _entries(changes, CHANGE_KEYS + ("id",), shape)
    if why:
        return None, why
    for path, (photo_id, change) in found.items():
        lists = tuple(change.get(key, []) for key in CHANGE_KEYS)
        if not all(isinstance(tags, list) and all(isinstance(tag, str) for tag in tags) for tags in lists):
            return None, shape
        found[path] = (photo_id, dict(zip(CHANGE_KEYS, lists)))
    return found, None


def _set_change(changes):
    """({path: (id or None, {"title", "tags", "date_taken", "stamp", "base", "caption"} as tagging.save_photo takes
    them)}, None) of a `set`'s `changes`, ONE photo's, or (None, the sentence that refuses it). Its photo read as every
    op's are (_entries). A set names the `base` its record read, always; a set of a caption (a text: none or null leaves
    the caption alone) names the caption it read in it, else it would write over a caption another program changed,
    and a base's caption is compared only for a set of a caption."""
    shape = ('Send changes as {path: {"id": photo id or null, "title": text, "tags": [tags], "date_taken": text, '
             '"caption": text, "stamp": {"mtime": number, "size": number}, "base": {"tags": [tags], "title": text, '
             '"caption": text (with a caption)}}}, one photo.')
    if isinstance(changes, dict) and len(changes) > 1:
        return None, shape
    found, why = _entries(changes, ("id", *SET_KEYS), shape)
    if why:
        return None, why
    ((path, (photo_id, change)),) = found.items()
    if "base" not in change:
        return None, shape
    stamp, why = _stamp_of(change.get("stamp"))
    base, why_base = _base_of(change["base"])
    if why or why_base:
        return None, why or why_base
    caption = change.get("caption")
    if caption is None:
        base.pop("caption", None)
    elif not isinstance(caption, str) or "caption" not in base:
        return None, shape
    return {path: (photo_id, {"title": change.get("title"), "tags": change.get("tags", []),
                              "date_taken": change.get("date_taken"), "stamp": stamp, "base": base,
                              "caption": caption})}, None


def _faces_unnamed(result):
    """What a write of tags says of the faces it changed, [{"id", "name"}] each: `named_faces`, those the one-face rule named
    (#788); `unnamed_faces`, those a person taken off unnamed (#908), for the page's Undo to name again; `renamed_faces`, those a
    person put back named again; `faces_problem`, a sentence, when they could not be followed. The page reads the open photo's
    faces again when one is listed (web/tagpup/photo.js facesFollowReply). Only what happened, nothing when no face was touched."""
    said = {}
    if result.details.get("named_faces"):
        said["named_faces"] = result.details["named_faces"]
    if result.details.get("unnamed_faces"):
        said["unnamed_faces"] = result.details["unnamed_faces"]
    if result.details.get("renamed_faces"):
        said["renamed_faces"] = result.details["renamed_faces"]
    if result.details.get("faces_problem"):
        said["faces_problem"] = result.details["faces_problem"]
    return said


def _where(result):
    """What a write says of where it wrote (tagpup.services.file_only): {"file_only": files
    written with no row, because the library does not hold their folder, "with_rows": files
    written in a held folder, which History lists (a file not indexed yet has no row but is journaled)}. What was written, not attempted."""
    return {file_only.FILE_ONLY: result.details.get(file_only.FILE_ONLY, 0),
            file_only.WITH_ROWS: result.details.get(file_only.WITH_ROWS, 0)}


def _pictures_refused(result):
    """{"pictures_refused": n} when n writes of this request changed the picture's bytes, were discarded and made again
    (tagpup.services.file_changes; DECISIONS 2026-11-03), else {}: the page says so in a sentence."""
    refused = result.details.get("pictures_refused")
    return {"pictures_refused": refused} if refused else {}


def _written_tags(result):
    """{path: the tags it holds now} of each photo a bulk write wrote, or found holding
    them already (`written` in its details), for the page."""
    return {path: list(tags) for path, (tags, _flat, _hierarchical) in result.details["written"].items()}


def _refused_after_writing(library, result):
    """The reply to Apply All refused: the cached records of what it wrote before it was say so (records_written), as
    for a failure, and the reply says which (_refused_reply)."""
    if result.details.get("written"):
        records_written(library, result)
    return _refused_reply(result)


def _refused_reply(result):
    """The reply to a bulk write that was refused. One that stopped half-way (its roots changed) has written
    some files: the page is told which -- the one owner of that answer for the bulk tag write and Apply All
    (findings #878); the records were told by the write's caller."""
    if result.details.get("written"):
        return responses.refused(result, written=_written_tags(result), change=result.details.get("change"))
    return responses.refused(result)


def _stamps_after(result):
    """{path: (mtime, size), or None} of each photo a bulk write wrote or found holding its tags (`written` in its
    details): the stamp the write recorded its row with, taken after the write (file_changes.write_fields' `stamps`; a
    None there was looked at and gave none, and is not looked at again), else the file's now, looked at once (a file of
    a folder the library does not hold, one that held the tags already, a write that says no stamps)."""
    recorded = result.details.get("stamps") or {}
    return {path: recorded[paths.key(path)] if paths.key(path) in recorded else photo_actions.file_stamp(path)
            for path in result.details["written"]}


def records_written(library, result):
    """What each photo a tag write wrote (`written` in its details; the photos written before a failure or a stop
    included) holds now, read in this one place: its tags, everyone in it by the one rule (photos.people_of_each: its
    keywords and its named faces, the library read once for them all) and its stamp after the write (_stamps_after).
    Every record of it the server keeps -- a folder's scan and an ancestor's that walked into it -- takes it, and the
    page's take it from the reply. {path: ({"tags", "people", "mtime", "size"}, its mark)}: the mark
    FolderCache.entries_for set, which a later change of the photo passes (changed_after: a save let in between two
    chunks of a bulk edit)."""
    written = result.details["written"]
    stamps = _stamps_after(result)
    people = photo_actions.people_of_each(library, {path: list(tags) for path, (tags, _flat, _hierarchical) in written.items()})
    cache = folders.of(library)
    told = {}
    for path, (tags, flat, hierarchical) in written.items():
        now = {"tags": list(tags), "people": people[path], **_stamp_reply(stamps[path])}
        mark, entries = cache.entries_for(path)
        for _held, record in entries:
            photo_actions.record_written(record, path, now["tags"], now["people"], flat, hierarchical)
            _stamped(record, stamps[path])
        told[path] = (now, mark)
    return told


def _stamped(record, stamp):
    """A kept record takes its file's `stamp` (mtime, size) after a write (None: none was seen, left as it was), or the
    next save from it is refused as changed on disk."""
    if stamp:
        record["mtime"], record["size"] = stamp


# ---- Autocomplete -----------------------------------------------------------------

@routes.get("/api/tags")
def tags():
    try:
        return jsonify(tags_service.autocomplete(state.require(), state.withheld()))
    except Exception as e:
        logger.error("Could not list the tags: %s", e, exc_info=True)
        return responses.error(500, str(e))


@routes.get("/api/people")
def people():
    """The people with a person tag, each `{id, name, tag}` (tagpup.services.people.records); ?include_hidden=1 adds those
    hidden from autocomplete."""
    try:
        library = state.require()
        return jsonify(people_service.records(library, include_hidden=request.args.get("include_hidden") == "1",
                                              withheld=state.withheld()))
    except Exception as e:
        logger.error("Could not list the people: %s", e, exc_info=True)
        return responses.error(500, str(e))
