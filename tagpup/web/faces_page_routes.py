"""The Faces page (docs/SPEC_FACES.md): the page itself at /<library>/faces/, and the routes only it reads -- photos
by folder, tag and person, faces and their matches, Identify Faces and the tag merges. It was an app of its own,
TagTuner, on a port of its own, until it became a page of TagPup's (DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP):
what it shares with the other pages -- a photo's file, a face's crop, the people, the folder dialog -- it asks the
routes they ask.

Each route is thin: it reads the request, calls a service, and shapes the reply. What a
server keeps for a library between requests lives in `tagpup.web.state`: here, the
Identify Faces caches and progress (tagpup.jobs.identify). Each was a dict keyed by a thread-local "active library" in the old
server, set at the top of every request and again by hand on every background thread
(docs/findings.md, #44); a value is now looked up by the Library the request names, and
a thread is handed its Library when it starts.

Errors keep the shapes the page reads. A refusal the page shows is JSON
(tagpup.web.responses.error); a bad or missing parameter and a missing face are plain
error pages, as send_error sent them.
"""
import logging

from flask import Blueprint, abort, jsonify, redirect, request

from tagpup.jobs import identify as identify_jobs
from tagpup.jobs import naming_faces
from tagpup.services import face_assignment, face_people
from tagpup.services import faces as faces_service
from tagpup.services import identify as identify_service
from tagpup.services import people as people_service
from tagpup.services import tags as tags_service
from tagpup.core import library as libraries
from tagpup.web import face_routes, responses, state
from tagpup.web.libraries import page_blueprint

logger = logging.getLogger(__name__)

routes = Blueprint("faces_page", __name__)

#: The page's files at /<library>/faces/, as the workbench's are served (tagpup.web.libraries.page_blueprint). Its name
#: is a route, so no library may take it (tagpup.core.library.ROUTES).
PAGE = libraries.FACES_PAGE
page = page_blueprint(PAGE, name="faces_page_files")   # "faces" is tagpup.web.face_routes' blueprint


@page.before_request
def a_library_is_named():
    """The page asked at an address that names no library (/faces/) goes to the page that has one or asks for one, /:
    opened there it would read its own name as the library's (web/common/api.js, libraryIn)."""
    if not request.script_root:
        return redirect("/")
    return None

#: Each library's cached Identify Faces answers (tagpup.jobs.identify.GridCache): the process's,
#: kept in tagpup.web.face_routes, which the reads of faces every page uses.
identify_cache = face_routes.identify_cache

#: How far along each grid being built for a library has got (tagpup.jobs.identify
#: .BuildProgress): written by the request doing the work, or by the build ahead, read by a status request on
#: another thread.
identify_progress = identify_jobs.build_progress

#: The names the page's caches are kept under in the process's idle registry (idle_caches).
POOL, IDENTIFY = "New Person pool", "identify caches"


def _building():
    """Is a grid being built for any library? Its caches are held meanwhile."""
    for library_key in identify_progress.libraries():
        progress = identify_progress.held(library_key)
        if progress is not None and progress.building():
            return True
    return False


def idle_caches(idle):
    """Register what the page keeps only while it is used in the process's idle registry
    (tagpup.core.idle.IdleCaches, the runtime's): New Person's pool of nameless faces --
    about 185 MB on photo_index -- and the rest of Identify Faces' caches -- the queue,
    each grid, the named faces' matrix -- each read again at its next use, never while a
    grid is being built; the Unknown Faces grid built ahead is kept (tagpup.jobs.identify.release_caches)."""
    def release_pools():
        for library_key in identify_cache.libraries():
            cache = identify_cache.held(library_key)
            if cache is not None:
                cache.drop("unnamed_faces")
    idle.register(POOL, release_pools)
    idle.register(IDENTIFY, identify_jobs.release_caches, in_use=_building)
    identify_cache.on_use = lambda: idle.used(IDENTIFY)


def _used(name):
    state.runtime().idle.used(name)


_refuse = face_routes.refuse


_library_there = face_routes.library_there
_named = face_routes.named
_decided = face_routes.decided
_int_arg = face_routes.int_arg
_read_face_ids = face_routes.read_face_ids


#: What a write of faces, tags or rows is answered with while "Name faces from tags" gives names (#871, #872).
NAMING_REFUSAL = "Names are being given from tags; this waits until it finishes."


def naming_refusal(library):
    """The 409 a write that sets faces' names, tags or rows is answered with while names are being given from the tags in
    `library` (tagpup.jobs.naming_faces.writing), or None. The Faces page's writes are refused here before each POST; the
    tree's routes ask it for a rename and a delete, and tagpup.web.name_faces_routes for the other writes that the naming
    must not be written over."""
    if library is not None and naming_faces.writing(library):
        return responses.error(409, NAMING_REFUSAL)
    return None


@routes.before_request
def refuse_face_writes_while_naming():
    """A blueprint's before_request: a POST is refused while the library's names are given from tags (naming_refusal).
    The Faces page's routes, and the writes of the faces on the open photo (photo_face_routes)."""
    if request.method != "POST":
        return None
    return naming_refusal(state.current())


# ---- Photos ------------------------------------------------------------------------------

@routes.get("/api/photos")
def photos():
    """The photos with a face still unnamed; with `show_matched=true` (the Show matched
    toggle), the photos whose faces are all named as well."""
    library = state.require()
    mode = request.args.get("mode", "folder-match")
    if not _library_there(library) or mode not in ("folder-match", "unmatched"):
        return jsonify([])
    show_matched = request.args.get("show_matched") == "true"
    return jsonify(identify_service.photos_waiting(library, show_matched=show_matched))


@routes.get("/api/photo-details")
def photo_details():
    library = state.require()
    wanted = request.args.get("path")
    if not wanted:
        abort(400, description="Missing 'path' parameter")
    if not _library_there(library):
        abort(404, description="Database not found")
    photo_path = wanted
    return jsonify(identify_service.photo_details(library, photo_path, _named(library)))


# ---- People and tags -----------------------------------------------------------------------

@routes.get("/api/people-with-counts")
def people_with_counts():
    library = state.require()
    if not _library_there(library):
        return jsonify([])
    return jsonify(people_service.with_counts(library))


@routes.post("/api/tags/merge")
def tags_merge():
    """Rename a tag, or merge it into another, everywhere it lives
    (tagpup.services.tags.merge). Defaults to a dry run: `apply` must be sent
    explicitly, and without it nothing is written and the plan comes back. Every
    destructive script in this repo works that way, and it has caught real mistakes
    before they reached photos."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    with state.fields(library) as fields:
        result = tags_service.merge(library, body.get("from"), body.get("into") or body.get("to"), fields,
                                    retire=bool(body.get("retire")), apply=bool(body.get("apply")))
    if result.refused:
        return responses.refused(result)
    reply = dict(result.details)
    if not result.ok:
        reply["error"] = result.message()
    return jsonify(reply)


def not_renamed(result):
    """The reply to a rename that moved nothing in the tree because photos could not be rewritten: `success` false, `renamed`
    false, the sentence, and the photos that failed (`failed`, [{"path", "why"}], the first 50; `failed_count` all of them). The
    pages say "Not renamed" and keep the old name."""
    return jsonify({"success": False, "renamed": False, "error": result.message(),
                    "photos_affected": result.details.get("photos_affected", 0),
                    "photos_rewritten": result.details.get("photos_rewritten", 0),
                    "failed": result.details.get("failed_photos", []), "failed_count": result.details.get("failed_count", 0)})


@routes.post("/api/person/rename")
def person_rename():
    """Rename a person everywhere (tagpup.services.tags.rename_person): the one person picked -- `person_id`, or `old_name` for a
    page not reloaded since the update, refused naming the candidates when two people are called it."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    try:
        with state.fields(library) as fields:
            result = tags_service.rename_person(library, face_routes.person_arg(body.get("person_id"), body.get("old_name")),
                                                body.get("new_name"), fields)
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Error renaming a person: %s", e)
        abort(500, description="Internal error: %s" % e)
    if result.refused:
        return responses.refused(result)
    if not result.ok and not result.changed:
        return not_renamed(result)
    reply = {"success": True, "photos_affected": result.details["photos_affected"],
             "photos_rewritten": result.details["photos_rewritten"]}
    if not result.ok:
        reply["warning"] = result.message()
        reply["failed"] = result.details.get("failed_photos", [])
    return jsonify(reply)


# ---- Faces: who they resemble --------------------------------------------------------------

@routes.get("/api/face-matches-unmatched")
def face_matches_unmatched():
    library = state.require()
    face_id = _int_arg("id", "id")
    if not _library_there(library):
        return jsonify({"matches": []})
    try:
        _used(POOL)
        return jsonify(identify_service.unnamed_like(
            library, face_id, lambda: identify_jobs.unnamed_faces(library, identify_cache.of(library)), named=_named(library)))
    except responses.ANSWERED as why:
        return responses.of(why)


@routes.get("/api/person-faces")
def person_faces():
    library = state.require()
    person = face_routes.person_arg(request.args.get("person_id"), request.args.get("name"))
    if person is None:
        abort(400, description="Missing 'name' parameter")
    limit, page = 100, 1
    try:
        if request.args.get("limit") is not None:
            limit = int(request.args.get("limit"))
    except Exception:
        pass
    try:
        if request.args.get("page") is not None:
            page = int(request.args.get("page"))
    except Exception:
        pass
    if not _library_there(library):
        return jsonify({"faces": [], "total_count": 0, "has_more": False})
    try:
        # A read: the person by their id; a name one person has is that person, a name two people have is refused naming their
        # paths, a name nobody is called holds nothing.
        person = people_service.for_reading(library, person)
        if person is None:
            return jsonify({"faces": [], "total_count": 0, "has_more": False})
        return jsonify(identify_service.person_faces(library, person, limit, page))
    except responses.ANSWERED as why:
        return responses.of(why)


@routes.get("/api/faces/excluded")
def faces_excluded():
    """List excluded faces so they can be reviewed and restored."""
    library = state.require()
    if not _library_there(library):
        return jsonify({"faces": [], "total_count": 0})
    return jsonify(identify_service.excluded(library, faces_service.DEFAULT_REASON))


# ---- Identify Faces ---------------------------------------------------------------------------

def _grid_key():
    """What a request calls the grid it asks for or the progress of: the id of the person's node when the page has it, else the
    name (a bucket)."""
    return request.args.get("person_id") or request.args.get("name")


@routes.get("/api/unmatched-faces/people")
def unmatched_faces_people():
    library = state.require()
    if not _library_there(library):
        return jsonify([])
    # The queue is cached against the faces and photos; who is shared is the tree's, read now, on a copy.
    waiting = [dict(each) for each in identify_jobs.queue(library, identify_cache.of(library))]
    return jsonify(people_service.annotate(library, waiting))


@routes.get("/api/unmatched-faces/person-matches")
def unmatched_faces_person_matches():
    library = state.require()
    person = face_routes.person_arg(request.args.get("person_id"), request.args.get("name"))
    if person is None:
        abort(400, description="Missing 'name' parameter")
    if not _library_there(library):
        return jsonify({"faces": [], "total_count": 0, "has_more": False})
    asked = _grid_key()
    try:
        # A read: the person by their id, a name one person has as that person (an old page; typed or external), a name two
        # people have refused naming their paths, a name nobody is called holds nothing.
        person = people_service.for_reading(library, person)
    except responses.ANSWERED as why:
        return responses.of(why)
    if person is None:
        return jsonify({"faces": [], "total_count": 0, "has_more": False})
    return jsonify(identify_jobs.grid(library, identify_cache.of(library),
                                      identify_progress.of(library), person, progress_key=asked))


@routes.get("/api/unmatched-faces/build-status")
def unmatched_faces_build_status():
    """How far along is the grid somebody is waiting for? Deliberately cheap and
    deliberately not cached: it is polled while another thread does the slow work, and
    it touches no database at all."""
    library = state.require()
    key = _grid_key()
    if not key:
        abort(400, description="Missing 'name' parameter")
    return jsonify(identify_progress.of(library).of(key))


# ---- Faces: the writes -------------------------------------------------------------------------

# The writes of one face, /api/face/match, /api/face/unmatch and /api/faces/exclude, are Organize's too: served once, by
# tagpup.web.photo_face_routes, whose blueprint refuses them while names are given from tags as this one does.
_faces_write = face_routes.faces_write


@routes.post("/api/faces/match-bulk")
def faces_match_bulk():
    """Name many faces as one person (tagpup.services.faces.name_faces)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    face_ids, person = body.get("face_ids"), face_routes.person_arg(body.get("person_id"), body.get("person_name"))
    if not face_ids or not isinstance(face_ids, list) or person is None:
        abort(400, description="Missing or invalid face_ids or person_name")
    try:
        face_ids = [int(fid) for fid in face_ids]
    except (ValueError, TypeError):
        abort(400, description="Invalid parameters format")
    try:
        plan = face_assignment.plan_name(library, face_ids, person)
    except responses.ANSWERED as why:
        return responses.of(why)
    outcome = face_routes.assigned(library, plan)
    return face_routes.with_warning(
        {"success": True,
         "person": people_service.annotate(library, [{"name": plan.person_name, "person_id": plan.person_id}])[0]["person"],
         "matched": len(outcome.applied), "matched_ids": outcome.applied, "skipped_excluded": plan.skipped_excluded,
         "tags_written": outcome.files, "not_named": outcome.left, "change": outcome.change}, outcome)


@routes.post("/api/faces/unmatch-bulk")
def faces_unmatch_bulk():
    """Take the names off many faces (tagpup.services.faces.unname_faces)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    face_ids = body.get("face_ids")
    if not face_ids or not isinstance(face_ids, list):
        abort(400, description="Missing or invalid face_ids")
    try:
        face_ids = [int(fid) for fid in face_ids]
    except (ValueError, TypeError):
        abort(400, description="Invalid face_ids format")
    outcome = face_routes.assigned(library, face_assignment.plan_unname(library, face_ids))
    return face_routes.with_warning({"success": True, "changed": len(outcome.applied) + outcome.plain,
                                     "tags_removed": outcome.files, "change": outcome.change, "left": outcome.left}, outcome)


@routes.post("/api/photo/unmatch-all")
def photo_unmatch_all():
    """Take the names off every face in a photo, and the tags of the people they named
    (tagpup.services.face_people.unname_photo)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    photo_path = body.get("photo_path")
    if not photo_path:
        abort(400, description="Missing photo_path")
    writer = face_routes.writer_for(library, bool(body.get("page_writes_tags")))
    result = _faces_write(library, lambda lib: face_people.unname_photo(lib, photo_path, writer))
    return jsonify({"success": True, **face_routes.tags_reply(result)})


@routes.post("/api/photo/automatch")
def photo_automatch():
    """Automatch a photo's faces, and put the people it named on the photo
    (tagpup.services.face_people.automatch_photo)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    photo_path = body.get("photo_path")
    if not photo_path:
        abort(400, description="Missing photo_path")
    writer = face_routes.writer_for(library)
    result = _faces_write(
        library, lambda lib: face_people.automatch_photo(lib, photo_path, _decided(lib), writer))
    return jsonify({"success": True, "matched_count": result.changed, **face_routes.tags_reply(result)})


@routes.post("/api/folder/automatch")
def folder_automatch():
    """Automatch a folder's faces (tagpup.services.faces.automatch_folder): Re-examine
    this folder. With "dry_run": true, what it would do, and nothing written."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    folder_path = body.get("folder_path")
    if not folder_path:
        abort(400, description="Missing folder_path")
    # Anything but no flag, or a false one, rehearses: "false" as text is the safe mistake.
    rehearse = bool(body.get("dry_run"))
    if rehearse:
        result = _faces_write(
            library, lambda lib: faces_service.automatch_folder(lib, folder_path, _decided(lib), rehearse=True))
        details = result.details
        return jsonify({"success": True, "dry_run": True, "matched_count": result.changed,
                        "faces": details.get("faces", 0), "photos": details.get("photos", 0),
                        "people": details.get("people", {}), "renamed": details.get("renamed", 0)})
    # Applied: the guesses AND the people's tags, as one batch. The faces and photos are what was written, not proposed.
    outcome = face_routes.assigned(library, face_assignment.plan_guesses(library, folder_path, _decided(library)))
    named = outcome.applied
    written = faces_service.written_report(library, named, folder_path)
    people, photos_named, remaining = written["people"], written["photos"], written["remaining_counts"]
    return face_routes.with_warning(
        {"success": True, "dry_run": False, "matched_count": len(named), "faces": len(named), "photos": len(photos_named),
         "people": people, "renamed": 0, "remaining_counts": remaining, "photos_named": photos_named,
         "tags_written": outcome.files, "change": outcome.change}, outcome)


@routes.post("/api/faces/restore")
def faces_restore():
    """Bring excluded faces back, unnamed (tagpup.services.faces.restore)."""
    library = state.require()
    body = request.get_json(silent=True) or {}
    face_ids = _read_face_ids(body)
    if face_ids is None:
        abort(400, description="Missing or invalid face_ids")
    result = _faces_write(library, lambda lib: faces_service.restore(lib, face_ids))
    return jsonify({"success": True, "restored": result.changed})



