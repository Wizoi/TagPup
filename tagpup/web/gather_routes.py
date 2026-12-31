"""Event gathering's routes (docs/plans/event-gathering.md, F5; the contract: docs/SPEC_TAGPUP_GUI.md, `/api/gather`):
a library's gatherings made, listed and read, the review queue, approve and reject, a candidate's tags, title and
caption, Finish and Cancel, the import, the suggested folders, and the sources added, removed and fetched again; a candidate's picture;
a OneDrive connection's folders, for the owner to choose one (tagpup.services.sources.onedrive.folders); a Google
Picker session made for a gathering (G2).

The admin's, at this PC's door and the private remote door (tagpup.web.auth.NEEDS, ADMIN), in the library the URL
names: never the public door, which this blueprint is not registered on (tagpup.web.app). A fetch runs on the fetch job's thread
(tagpup.jobs.gather_fetch), never the request's; the import is refused while names are given from tags
(name_faces_routes.GUARDED) and queues the folder's index after.
"""
from flask import Blueprint, jsonify, request

from tagpup import config as tagpup_config
from tagpup import runtime as runtimes
from tagpup.core.result import CONFLICT, Refused
from tagpup.jobs import gather_fetch as fetch_job
from tagpup.services import gather_clusters, gather_fetch, gather_import, gatherings
from tagpup.services import photos as photo_actions
from tagpup.services.sources import onedrive
from tagpup.web import auth, responses, state

routes = Blueprint("gather", __name__)

MOST = 1000
#: Seconds the browser may keep a candidate's picture: its held file never changes under its id.
HELD_SECONDS = 86400


def _answered(work):
    try:
        return jsonify(dict(work(), success=True))
    except gatherings.Told as why:   # a 409 saying more beside it: the folder's open gathering, kept ones unsaved
        return responses.of(why, **why.extra)
    except responses.ANSWERED as why:
        return responses.of(why)


def _body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise Refused("Send the request's fields as JSON.")
    return body


def _int(value, default=None):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) < 18:
        return int(value)
    return default


def _ids(value):
    """The candidate ids a request names, or None when it names none; Refused for anything but a list of ids."""
    if value is None:
        return None
    ids = [_int(each) for each in value] if isinstance(value, list) else [None]
    if None in ids:
        raise Refused("Send the candidates as a list of ids.")
    return ids


def _data():
    return tagpup_config.data_dir()


def _asker():
    who = auth.acting()
    return None if who is None else who.id


@routes.get("/api/gather")
def gather_listed():
    return _answered(lambda: {"gatherings": gatherings.listed(state.require(), _data(), request.args.get("folder"))})


@routes.post("/api/gather/create")
def gather_create():
    def made():
        body = _body()
        return {"gathering": gatherings.create(state.require(), _data(), body.get("folder"), body.get("window_start"),
                                               body.get("window_end"), body.get("zone"), body.get("sources"),
                                               _asker(), new_folder=body.get("new_folder"))}
    return _answered(made)


@routes.post("/api/gather/dates")
def gather_dates():
    def redated():
        body = _body()
        return gatherings.redate(state.require(), _data(), _int(body.get("id")), body.get("window_start"),
                                 body.get("window_end"), body.get("zone"))
    return _answered(redated)


@routes.get("/api/gather/one")
def gather_one():
    def read():
        gathering_id = _int(request.args.get("id"))
        # asked before and after the read, so a settle ending during it is not missed: the page reads again while True
        before = fetch_job.FETCHER.fetching(gathering_id)
        return {"gathering": gatherings.one(state.require(), _data(), gathering_id, held=fetch_job.FETCHER.held,
                                            asker=_asker()),
                "fetching": before or fetch_job.FETCHER.fetching(gathering_id)}
    return _answered(read)


@routes.get("/api/gather/candidates")
def gather_candidates():
    def read():
        out = request.args.get("out_of_window")
        offset = _int(request.args.get("offset"), 0)
        total, found = gatherings.candidates(
            state.require(), _data(), _int(request.args.get("id")), request.args.get("status") or None,
            _int(request.args.get("stack")), None if out not in ("0", "1") else out == "1",
            _int(request.args.get("contributor")), offset, min(_int(request.args.get("limit"), 200), MOST),
            asker=_asker())
        return {"candidates": found, "total": total, "offset": offset}
    return _answered(read)


@routes.post("/api/gather/decide")
def gather_decide():
    def decided():
        body = _body()
        result = gatherings.decide(state.require(), _data(), _int(body.get("id")), body.get("candidates"),
                                   body.get("status"))
        return {"changed": result.changed, **result.details}
    return _answered(decided)


def _indexing(library, queue, result):
    """The folder a Save placed photos in queued to be indexed (without its subfolders): whether it was."""
    if not result.changed:
        return False
    queue.start([result.details["folder"]], runtimes.index_folder(library, subfolders=False), new=True)
    return True


def _save_refused(result, **extra):
    """A Save refused whole, as the page answers it: its event folder gone (`folder_gone`: Choose the folder,
    gatherings.point_at, /api/gather/folder), or a folder standing at its planned name (`folder`, to offer)."""
    return responses.refused(result, **extra,
                             **({"folder_gone": True} if result.refused == gather_import.FOLDER_GONE else {}),
                             **({"folder": result.details["folder"]}
                                if result.refused_kind == CONFLICT and "folder" in result.details else {}))


@routes.post("/api/gather/finish")
def gather_finish():
    """Step 4's one button (gatherings.finish): the kept ones not yet saved saved, the folder then queued to be indexed,
    and the gathering finished only when none is left kept. A Save refused whole is answered as the import's refusal;
    one leaving kept ones, 409 saying what was saved and what is left; end's refusal after a whole Save as it says it,
    `saved` and `indexing` beside each. A refusal raised (not there; ended before the Save recorded a name, which no end
    passes once one is recorded; its share away making its planned folder) comes before the Save placed anything:
    `saved` 0, nothing queued. A guest's file told "Sent." and not yet taken in refuses the end, 409 with `taking_in`
    (its link closed by it, the take-in asked: gatherings.end), so the next press finishes."""
    library = state.require()
    try:
        body = _body()
        gathering_id = _int(body.get("id"))
        queue = state.runtime().index_queues.of(library)
        with state.fields(library) as fields:
            done = gatherings.finish(library, _data(), gathering_id, fields, fetch_job.FETCHER.fetching, indexing=queue,
                                     settle=fetch_job.FETCHER.settle)
    except responses.ANSWERED as why:
        return responses.of(why, saved=0, indexing=False)
    saved = done.saved
    said = {"saved": saved.changed if saved else 0, "indexing": saved is not None and _indexing(library, queue, saved)}
    if saved is not None and saved.refused:
        return _save_refused(saved, **said)
    if done.ended is None and done.refused is None:   # the Save left kept ones: not finished
        left = saved.details["not_imported"]
        why = next((sentence for _what, sentence in saved.errors), "")
        return responses.error(409, gatherings.NOT_FINISHED % (saved.changed, len(left), why), **said,
                               not_saved=left, errors=saved.errors)
    if done.refused is not None:
        return responses.of(done.refused, **getattr(done.refused, "extra", {}), **said)
    return jsonify({"success": True, "changed": done.ended.changed, **done.ended.details, **said})


@routes.post("/api/gather/cancel")
def gather_cancel():
    def ended():
        body = _body()
        result = gatherings.end(state.require(), _data(), _int(body.get("id")), gatherings.CANCEL,
                                fetching=fetch_job.FETCHER.fetching)
        return {"changed": result.changed, **result.details}
    return _answered(ended)


@routes.post("/api/gather/describe")
def gather_describe():
    def described():
        body = _body()
        left = gatherings.UNCHANGED     # a field the body leaves out is left as the candidate holds it
        result = gatherings.describe(state.require(), _data(), _int(body.get("id")), _int(body.get("candidate")),
                                     body.get("tags", left), body.get("title", left), body.get("caption", left))
        return {"changed": result.changed, "skipped": result.skipped}
    return _answered(described)


@routes.get("/api/gather/picture")
def gather_picture():
    try:
        shown = gatherings.picture(state.require(), _data(), _int(request.args.get("candidate")),
                                   request.args.get("view"), tagpup_config.locate_ffmpeg)
    except responses.ANSWERED as why:
        return responses.of(why)
    if shown.under_way:
        return jsonify({"success": True, "under_way": True}), 202
    if shown.video is None:
        return responses.image(shown.content, "image/jpeg", HELD_SECONDS)
    reply = responses.ranged(request.range, shown.video.size, shown.video.content_type,
                             lambda start, length: photo_actions.video_bytes(shown.video, start, length),
                             photo_actions.VIDEO_SPAN)
    if reply.status_code != 416:
        reply.headers["Cache-Control"] = responses.KEPT_BY_THE_BROWSER % HELD_SECONDS
    return reply


@routes.post("/api/gather/import")
def gather_import_approved():
    """The approved candidates imported (gatherings.save): every one, or a suggested folder's alone
    (`candidates`), into the folder named (`folder`) or the gathering's own; with `new_folder`, a name, Create folder:
    that folder made in `folder` and added first (gatherings.new_folder), every reply after it naming it (`new_folder`),
    as a refusal of one taken does, so the page offers to import into the one there. With neither, a gathering named
    with a new folder has it made and is pointed at it first (gatherings.save's saved_into); a folder that stood there
    is said with `folder`, its path, for the page to offer it."""
    library = state.require()
    made = {}
    try:
        body = _body()
        gathering_id = _int(body.get("id"))
        candidates, folder = _ids(body.get("candidates")), body.get("folder")
        if "new_folder" in body:
            new = gatherings.new_folder(library, _data(), gathering_id, folder, body.get("new_folder"), candidates)
            made = {"new_folder": new.details["folder"]} if "folder" in new.details else {}
            if new.refused:
                return responses.refused(new, **made)
            folder = new.details["folder"]
        queue = state.runtime().index_queues.of(library)
        with state.fields(library) as fields:
            result = gatherings.save(library, _data(), gathering_id, fields, folder=folder, indexing=queue,
                                     candidates=candidates)
    except responses.ANSWERED as why:   # an ended gathering said as it ended, nothing scanned; one not there, 404
        return responses.of(why, **made)
    if result.refused:
        return _save_refused(result, **made)
    indexing = _indexing(library, queue, result)
    return jsonify({"success": True, "changed": result.changed, "imported": result.details.get("imported", {}),
                    "not_imported": result.details.get("not_imported", []),
                    "files_written": result.details.get("files_written", 0), "skipped": result.skipped,
                    "errors": result.errors, "indexing": indexing, **made})


@routes.post("/api/gather/folder")
def gather_point_at():
    """The gathering pointed at its event folder where it is now, after a rename or move outside TagPup
    (gatherings.point_at)."""
    def pointed():
        body = _body()
        return gatherings.point_at(state.require(), _data(), _int(body.get("id")), body.get("folder"))
    return _answered(pointed)


@routes.get("/api/gather/suggestions")
def gather_suggestions():
    return _answered(lambda: gather_clusters.suggest(state.require(), gatherings.gather_path(_data()),
                                                     _int(request.args.get("id"))))


@routes.get("/api/gather/onedrive/folders")
def gather_onedrive_folders():
    """A OneDrive folder's own folders and how many photos and videos it holds; `folder` is an item's reference, never
    a path ("" the drive's root)."""
    return _answered(lambda: onedrive.folders(_data(), _asker(), _int(request.args.get("account")),
                                              request.args.get("folder", "")))


@routes.post("/api/gather/onedrive/choose")
def gather_onedrive_choose():
    """The one folder a OneDrive connection scans for every gathering, chosen once after signing in
    (onedrive.choose): `folder` a reference ("" its Camera Roll), never a path."""
    def chosen():
        body = _body()
        result = onedrive.choose(_data(), _asker(), _int(body.get("account")), body.get("folder"),
                                 body.get("folder_name", ""))
        if result.refused:
            raise Refused(result.refused)
        return {"changed": result.changed, "account": result.details["account"]}
    return _answered(chosen)


@routes.post("/api/gather/sources/add")
def gather_source_add():
    def added():
        body = _body()
        source = body.get("source")
        where = body.get("link") if source == "icloud_link" else body.get("session")
        return {"source": gatherings.add_source(state.require(), _data(), _int(body.get("id")), source,
                                                account_id=_int(body.get("account"), 0), where=where, asker=_asker())}
    return _answered(added)


@routes.post("/api/gather/google/session")
def gather_google_session():
    """A new Google Picker session for the gathering, added as its google_picker source (gatherings.picker_session).
    A connection to sign in again is 409 with `sign_in_again`, never 401: the page reads a 401 as TagPup's own
    sign-in ended (web/common/api.js)."""
    def made():
        body = _body()
        return gatherings.picker_session(state.require(), _data(), _int(body.get("gathering")),
                                         _int(body.get("account"), 0), _asker())
    return _answered(made)


@routes.post("/api/gather/sources/remove")
def gather_source_remove():
    def removed():
        body = _body()
        return {"changed": gatherings.remove_source(state.require(), _data(), _int(body.get("id")), body.get("source"),
                                                    _int(body.get("account"), 0), body.get("folder", ""))}
    return _answered(removed)


@routes.post("/api/gather/fetch")
def gather_fetch_again():
    """The one source the body names fetched on the job's thread (its own press: no other source begun); a done one is
    not queued (gatherings.added_source), the gathering's candidates never checked settled instead, as a fetch checks
    them first, unless the body says `again` (the owner's own press, never the page's asking): a done OneDrive source
    is then started over and fetched. A source of a connection not the asker's is refused before the job is asked."""
    def again():
        library, body = state.require(), _body()
        gathering_id = _int(body.get("id"))
        keyed, to_fetch = gatherings.added_source(library, _data(), gathering_id, body.get("source"),
                                                  _int(body.get("account"), 0), body.get("folder", ""),
                                                  again=body.get("again") is True, asker=_asker())
        if to_fetch:
            fetch_job.FETCHER.ask(library, _data(), gathering_id, keyed)
        elif gathering_id in gather_fetch.left_unsettled(_data(), library):
            fetch_job.FETCHER.settle(_data(), gathering_id)
        return {"fetching": to_fetch}
    return _answered(again)
