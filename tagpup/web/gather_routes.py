"""Event gathering's routes (docs/plans/event-gathering.md, F5; the contract: docs/SPEC_TAGPUP_GUI.md, `/api/gather`):
a library's gatherings made, listed and read, the review queue, approve and reject, a pending candidate's tags, title
and caption, the import, the suggested folders, and the sources added, removed and fetched again.

The admin's, at this PC's door and the private remote door (tagpup.web.auth.NEEDS, ADMIN), in the library the URL
names: never the public door, which this blueprint is not registered on (tagpup.web.app). A Takeout's parts are paths of
this PC: that route is this PC's alone (security.THIS_PC_ONLY). A fetch runs on the fetch job's thread
(tagpup.jobs.gather_fetch), never the request's; the import is refused while names are given from tags
(name_faces_routes.GUARDED) and queues the folder's index after.
"""
from flask import Blueprint, jsonify, request

from tagpup import config as tagpup_config
from tagpup import runtime as runtimes
from tagpup.core.result import Refused
from tagpup.jobs import gather_fetch as fetch_job
from tagpup.services import gather_clusters, gather_import, gatherings
from tagpup.web import auth, responses, state

routes = Blueprint("gather", __name__)

MOST = 1000


def _answered(work):
    try:
        return jsonify(dict(work(), success=True))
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


def _data():
    return tagpup_config.data_dir()


def _asker():
    who = auth.acting()
    return None if who is None else who.id


def _fetch(library, gathering_id):
    fetch_job.FETCHER.ask(library, _data(), gathering_id)
    return {"fetching": True}


@routes.get("/api/gather")
def gather_listed():
    return _answered(lambda: {"gatherings": gatherings.listed(state.require(), _data(), request.args.get("folder"))})


@routes.post("/api/gather/create")
def gather_create():
    def made():
        body = _body()
        return {"gathering": gatherings.create(state.require(), _data(), body.get("folder"), body.get("window_start"),
                                               body.get("window_end"), body.get("zone"), body.get("sources"),
                                               _asker())}
    return _answered(made)


@routes.get("/api/gather/one")
def gather_one():
    def read():
        gathering_id = _int(request.args.get("id"))
        return {"gathering": gatherings.one(state.require(), _data(), gathering_id),
                "fetching": fetch_job.FETCHER.fetching(gathering_id)}
    return _answered(read)


@routes.get("/api/gather/candidates")
def gather_candidates():
    def read():
        out = request.args.get("out_of_window")
        offset = _int(request.args.get("offset"), 0)
        total, found = gatherings.candidates(
            state.require(), _data(), _int(request.args.get("id")), request.args.get("status") or None,
            _int(request.args.get("stack")), None if out not in ("0", "1") else out == "1",
            _int(request.args.get("contributor")), offset, min(_int(request.args.get("limit"), 200), MOST))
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


@routes.post("/api/gather/describe")
def gather_describe():
    def described():
        body = _body()
        result = gatherings.describe(state.require(), _data(), _int(body.get("id")), _int(body.get("candidate")),
                                     body.get("tags"), body.get("title"), body.get("caption"))
        return {"changed": result.changed, "skipped": result.skipped}
    return _answered(described)


@routes.post("/api/gather/import")
def gather_import_approved():
    library = state.require()
    try:
        body = _body()
        gathering_id = _int(body.get("id"))
    except Refused as why:
        return responses.of(why)
    queue = state.runtime().index_queues.of(library)
    with state.fields(library) as fields:
        result = gather_import.import_approved(library, fields, gatherings.gather_path(_data()), gathering_id,
                                               folder=body.get("folder"), indexing=queue)
    if result.refused:
        return responses.refused(result)
    indexing = False
    if result.changed:
        queue.start([result.details["folder"]], runtimes.index_folder(library, subfolders=False), new=True)
        indexing = True
    return jsonify({"success": True, "changed": result.changed, "imported": result.details.get("imported", {}),
                    "not_imported": result.details.get("not_imported", []),
                    "files_written": result.details.get("files_written", 0), "skipped": result.skipped,
                    "errors": result.errors, "indexing": indexing})


@routes.get("/api/gather/suggestions")
def gather_suggestions():
    return _answered(lambda: gather_clusters.suggest(state.require(), gatherings.gather_path(_data()),
                                                     _int(request.args.get("id"))))


@routes.post("/api/gather/sources/add")
def gather_source_add():
    def added():
        body, library = _body(), state.require()
        gathering_id = _int(body.get("id"))
        source = body.get("source")
        shown = gatherings.add_source(
            library, _data(), gathering_id, source, account_id=_int(body.get("account"), 0),
            where=body.get("session") if source == "google_picker" else body.get("folder"),
            fetching=lambda key: fetch_job.FETCHER.fetching(key[0]))
        return dict(_fetch(library, gathering_id), source=shown)
    return _answered(added)


@routes.post("/api/gather/sources/takeout")
def gather_source_takeout():
    def added():
        body, library = _body(), state.require()
        gathering_id = _int(body.get("id"))
        shown = gatherings.add_source(library, _data(), gathering_id, "takeout", parts=body.get("parts"),
                                      name=body.get("name"), fetching=lambda key: fetch_job.FETCHER.fetching(key[0]))
        return dict(_fetch(library, gathering_id), source=shown)
    return _answered(added)


@routes.post("/api/gather/sources/remove")
def gather_source_remove():
    def removed():
        body = _body()
        return {"changed": gatherings.remove_source(state.require(), _data(), _int(body.get("id")), body.get("source"),
                                                    _int(body.get("account"), 0))}
    return _answered(removed)


@routes.post("/api/gather/fetch")
def gather_fetch_again():
    def again():
        library = state.require()
        body = _body()
        gathering_id = _int(body.get("id"))
        gatherings.one(library, _data(), gathering_id)   # NotFound for none, or another library's
        return _fetch(library, gathering_id)
    return _answered(again)
