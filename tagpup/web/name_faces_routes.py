"""The routes of the button "Name faces from tags", which every page uses (docs/ARCHITECTURE.md, "Name faces from tags", #789).

The Faces page's Folder Matches header, the Tags page's header and TagPup's folder from the disk start the same job
(tagpup.jobs.naming_faces): its plan is read first and shown as a question, and only the answer Yes writes. The page polls
`status`; a job it did not start (another page, another tab, a page that was reloaded) is found by `current`. The job works on the
whole library, or, when the page asks (`only_folder`), on the folder it has open and its subfolders (#994); `scope` gives the
counts the dialog's choice between the two shows. Either way it answers this PC only, as the library's views do (tagpup.web.security.THIS_PC_ONLY).

Every reply is `{"success": true, ...}` or the JSON error both pages read. A job that is already working answers 409 with its
status in `job`, so a page that asked again shows it instead.
"""
import logging

from flask import Blueprint, jsonify, request

from tagpup.core.result import NotFound
from tagpup.jobs import naming_faces
from tagpup.web import lifecycle as lifecycles
from tagpup.web import responses, state, faces_page_routes

logger = logging.getLogger(__name__)

routes = Blueprint("name_faces", __name__)


#: The writes the job's plan must not be written over (#871): adding or indexing folders, a sync's apply, a bulk edit
#: whatever its op (its `shift` among them: DECISIONS 2026-11-20 as amended 2026-12-08, #3286),
#: the one entry point of a page's write of photo files, Apply All of Suggest's, and deleting photos; and what can put faces' names, tags or the tree back or
#: elsewhere without going through those: History's Undo, a branch's flags; and a change of the library's roots (Roots,
#: tagpup.web.roots_routes: a set or removal rewrites the rows' paths, a move re-places them).
#: Keyed as Flask names the route (`<int:change_id>` stays in it). Answered 409 while names are given (the one owner of the
#: refusal is faces_page_routes.naming_refusal, which the Faces page's own writes ask too); reads are never refused. Every other write
#: route is guarded, or allowed with a reason, in tests/test_write_routes_are_classified.py.
GUARDED = frozenset((
    "/api/folder/index-start", "/api/folder/add", "/api/sync/review/include", "/api/library/bulk-edit",
    "/api/photos/write", "/api/folder/auto-apply",
    "/api/photo/delete", "/api/sync", "/api/history/<int:change_id>/undo", "/api/taxonomy/update",
    "/api/folder/remove", "/api/roots/add", "/api/roots/remove", "/api/roots/change-location",
    "/api/gather/import", "/api/gather/finish"))

#: Routes of GUARDED that only write when the body says so: a rehearsal (Undo, sync without `apply`).
#: A run-now of the recurring `sync` is not here: the Activity page names the library in the body, not the URL, so no route
#: guard sees it; tagpup.runtime.Runtime.sync refuses an applied sync itself, for that and the scheduled job and the watcher.
WRITES_WHEN = {
    "/api/sync": lambda body: body.get("apply") is True,
    "/api/history/<int:change_id>/undo": lambda body: body.get("apply") is True,
    "/api/roots/add": lambda body: body.get("dry_run") is False,
    "/api/roots/remove": lambda body: body.get("dry_run") is False,
    "/api/roots/change-location": lambda body: body.get("dry_run") is False,
}


def refuse_writes_while_naming():
    """app.before_request: a write of GUARDED is refused while the library's names are being written."""
    if request.method != "POST":
        return None
    library = state.current()
    rule = request.url_rule.rule if request.url_rule is not None else request.path
    at = rule.find("/api/")
    if library is None or at < 0 or rule[at:] not in GUARDED:
        return None
    writes = WRITES_WHEN.get(rule[at:])
    if writes is not None and not writes(request.get_json(silent=True) or {}):
        return None     # a rehearsal reads
    return faces_page_routes.naming_refusal(library)


def _busy(library):
    """What runs in this process that the job must not run beside, as sentences: the index queue, Suggest and a sync
    (tagpup.web.lifecycle.running_for)."""
    return lifecycles.running_for(library)


def _reply(call):
    """`call()`'s Job as the page reads it, or its refusal as the JSON error: a job number that is not one, or a root not
    placed (paths.RootsError: the gate, tagpup.web.roots_gate, answers it before a route runs), 400; what the service
    refused as every route answers it (tagpup.web.responses.of), a job already working with that job in `job`."""
    try:
        return call()
    except ValueError as why:
        return responses.error(400, str(why))
    except naming_faces.AlreadyWorking as why:
        return responses.of(why, job=why.job)
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as why:
        logger.error("Name faces from tags: %s", why, exc_info=True)
        return responses.error(500, "Naming faces could not be started or read; the server's log says why.")


def _job_number(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError("job must be a whole number.") from None


@routes.post("/api/name-faces/start")
def name_faces_start():
    """Read the plan of naming faces from tags, as a job (tagpup.jobs.naming_faces.start): nothing is written. `folder`, the folder
    the page has open, is the one whose faces the result counts; with `only_folder` true the plan, and so the apply, are limited to
    it and its subfolders (a folder the library holds no photo under is refused, 400). A plan already waiting for its answer is
    returned as it is, when it is for the same scope; else 409 with that plan in `job`."""
    library = state.require()
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    folder = body.get("folder") if isinstance(body.get("folder"), str) and body.get("folder") else None

    runtime = state.runtime()

    def start():
        # Its names written (on the job's own thread), the Unknown Faces grid is built ahead again (face_routes.built_again).
        job = naming_faces.start(library, folder, busy=lambda: _busy(library),
                                 only_folder=body.get("only_folder") is True,
                                 written=lambda: runtime.grids_ahead.ask(library))
        return jsonify({"success": True, "status": job.status()})
    return _reply(start)


@routes.get("/api/name-faces/status")
def name_faces_status():
    """How the job is getting on (tagpup.jobs.naming_faces.status): its state, step, percent, plan and what it wrote. From memory
    if this process runs it, else from the library's record of the run (a restart says so). Without `job`, the library's latest."""
    library = state.require()

    def read():
        wanted = request.args.get("job")
        found = naming_faces.status(library, _job_number(wanted) if wanted else None)
        if found is None:
            raise NotFound("There is no such job in this library.")
        return jsonify({"success": True, "status": found})
    return _reply(read)


@routes.get("/api/name-faces/scope")
def name_faces_scope():
    """What the dialog's choice between "only this folder" and the whole library shows (tagpup.jobs.naming_faces.scope), counts
    only: `library` and `folder` ({named, unnamed, photos}; null with `why` when the library holds no photo under `folder` or none
    is given) and `job`, the one a page opening the dialog should pick up. Reads only."""
    library = state.require()
    return _reply(lambda: jsonify({"success": True, **naming_faces.scope(library, request.args.get("folder") or None)}))


@routes.get("/api/name-faces/current")
def name_faces_current():
    """The job a page opening the library should pick up: working, or waiting for its answer, in this process; `{"status": null}`
    when there is none."""
    library = state.require()
    return _reply(lambda: jsonify({"success": True, "status": naming_faces.current(library)}))


@routes.post("/api/name-faces/confirm")
def name_faces_confirm():
    """The answer Yes to the plan of job `job`: write its names (one change of the library's journal)."""
    library = state.require()
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}

    def confirm():
        job = naming_faces.confirm(library, _job_number(body.get("job")), busy=lambda: _busy(library))
        return jsonify({"success": True, "status": job.status()})
    return _reply(confirm)


@routes.post("/api/name-faces/cancel")
def name_faces_cancel():
    """Stop job `job`, or answer No to its plan: nothing is written by a Cancel before the names are written, and a write
    begun finishes whole (tagpup.jobs.naming_faces, "What Cancel does"). One that has ended is no error."""
    library = state.require()
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}

    def cancel():
        return jsonify({"success": True, "status": naming_faces.cancel(library, _job_number(body.get("job")))})
    return _reply(cancel)
