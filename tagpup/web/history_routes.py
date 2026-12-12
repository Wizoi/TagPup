"""A library's recent changes, and undoing one, which every page uses: what the
library's History page shows (web/workbench/history.js; docs/ARCHITECTURE.md, phase
7.5; docs/findings.md, #266).

Every bulk edit, file write and settings change is a change of the library's journal
(tagpup.services.journal), and until now only the CLI and the MCP server could list or
undo one. GET lists the library the URL names' last changes, newest first: what each
was, when, what it touched by count, and whether it can be undone -- or why not, as the
journal's one account says it (tagpup.services.journal.why_not, on every entry). No values are
sent -- a change's rows can name people -- and the summary holds counts only. The writes of one action
sent in chunks, each a change holding one group token, are one line (tagpup.services.journal.lines). POST
rehearses the undo of one (`apply` false: nothing is written, and the answer says what
would be put back and what refused) or makes it (`apply` true): a change of rows only
where the rehearsal restores every row exactly, a change of photo files file by file,
each file no longer holding what the change left refused and named by photo id. The
folder scans TagPup keeps follow by themselves: an undo moves the photos counter
(tagpup.web.tagpup_routes.FolderCache). The undo of a set or a removal of a root is refused while anything of the
library runs here (tagpup.web.lifecycle.running_for) or in its job runs and batches, as the change itself is
(tagpup.services.journal.rehearse); once applied, what this process kept of the library's roots is let go
(roots_gate, roots_ingress), as after the change (tagpup.web.roots_routes).

At the remote door a contributor reaches both (tagpup.web.auth.NEEDS): the service lists them their own changes alone
and refuses the undo of any other (tagpup.services.journal.why_not, NOT_YOURS). Each line says who made it, `actor`, a
display name, or null for this PC. `?by=<login>` lists that person's changes alone, for the admin and this PC (Usage's
link); the answer's `by` says whose, {login, name}, or null. Anyone else is listed their own whatever `by` says.
"""
import logging

from flask import Blueprint, jsonify, request

from tagpup.services import journal as journal_service
from tagpup.web import lifecycle as lifecycles
from tagpup.web import auth, responses, roots_gate, roots_ingress, state

logger = logging.getLogger(__name__)
routes = Blueprint("history", __name__)

#: Changes listed when the page asks for no number, and the most it may ask for.
LIMIT = 20
MOST = 100


def _listed(entry):
    """An entry as the History page lists it: offered to be undone unless the journal says why
    not (its `why_not`, journal_service.why_not: the account the rehearsal and the undo
    refuse by). A change of files whose files have changed since is still offered; its
    rehearsal reads them. A line of a group's changes (tagpup.services.journal.lines) says so: its `group`, `writes`
    and `members`, the changes the page's Undo posts one at a time, newest first."""
    why_not = entry["why_not"]
    group = {key: entry[key] for key in ("group", "writes", "members")} if "members" in entry else {}
    return {"id": entry["id"], "operation": entry["operation"], "status": entry["status"],
            "created": entry["created"], "applied": entry["applied"], "undone": entry["undone"],
            "summary": entry["summary"], "rows": entry["rows"], "files": entry["files"], "actor": entry["actor"],
            "undoable": why_not is None, "why_not": why_not, **group}


@routes.get("/api/history")
def library_history():
    library = state.require()
    try:
        limit = int(request.args.get("limit", LIMIT))
    except ValueError:
        return responses.error(400, "Say how many changes to list as a number: ?limit=20.")
    try:
        found = journal_service.lines(library, limit=max(1, min(limit, MOST)), accounts=auth.accounts_file(),
                                      by=request.args.get("by") or None)
    except Exception as e:
        return responses.error(500, str(e))
    return jsonify({"library": library.name, "by": found["by"],
                    "changes": [_listed(entry) for entry in found["changes"]]})


def _answer(result, change_id):
    rehearsal = result.details.get("rehearsal") or {}
    answer = {"success": result.ok, "dry_run": result.details.get("dry_run", True), "change": change_id,
              "attempted": result.attempted, "changed": result.changed, "refused": result.refused,
              "errors": [{"what": what, "why": why} for what, why in result.errors],
              "differences": list(rehearsal.get("differences") or []),
              "would_put_back": rehearsal.get("rows", 0), "faces_left": result.details.get("faces_left", 0),
              "begun": bool(result.details.get("begun"))}
    if not result.ok:
        answer["error"] = result.message()
    if result.refused:
        answer.update(responses.STATUS[result.refused_kind][1])     # `not_applied`: asking again never passes
    return answer


@routes.post("/api/history/<int:change_id>/undo")
def undo_change(change_id):
    library = state.require()
    body = request.get_json(silent=True) or {}
    apply = body.get("apply") is True
    try:
        with state.fields(library) as fields:
            result = journal_service.undo(library, change_id, apply=apply, fields=fields,
                                          busy=lambda: lifecycles.running_for(library))
    except responses.ANSWERED as why:
        return responses.of(why)
    except Exception as e:
        logger.error("Could not undo change %d of %s: %s", change_id, library.name, e, exc_info=True)
        return responses.error(500, str(e))
    if result.details.get("roots_changed"):
        roots_gate.forget(library)
        roots_ingress.forget(library)
    # Refused, nothing was written: 400, as every route answers a refusal.
    return jsonify(_answer(result, change_id)), (400 if result.refused else 200)
