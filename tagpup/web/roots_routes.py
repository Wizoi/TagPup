"""The Roots routes (docs/plans/set-roots-for-a-library.md, design 7), opened from the Settings page
(web/common/roots-dialog.js): each root of the library and where this machine keeps it, Change location (the map's edit
alone, never a row: tagpup.services.roots_location), and setting a root or removing one (tagpup.services.roots.set_root,
remove_root: the library's rows under the root's place converted in ONE journaled change, undone from History).

One blueprint registered in the app (tagpup.web.app), as the folder routes are, but not at the public door. The map is
this machine's, so these answer this PC, or the admin signed in at the private door (tagpup.web.security.THIS_PC_ONLY
and SIGNED_IN_MAY, "/api/roots"; auth.NEEDS, ADMIN; DECISIONS 2026-12-20); the roots gate lets them through for a library
whose root the map does not place, since this is where that is put right (tagpup.web.roots_gate.LET_THROUGH).

Every change is a dry run unless `dry_run` is false, and is refused, with the run named, while anything of the library
runs in this server (an index, Suggest, a sync: tagpup.web.lifecycle.running_for), in its own job runs or batches of
photo files (any process's: tagpup.services.roots_location.not_now), or in another library of the home holding a root of
that name (the map is one for them all): a run holding the roots as they were would otherwise stop at its next write
(store.roots.RootsChanged). Naming faces is refused before any of it (tagpup.web.name_faces_routes.GUARDED).
"""
from flask import Blueprint, jsonify, request

from tagpup import runtime as runtimes
from tagpup.core import paths
from tagpup.services import roots as roots_service
from tagpup.services import roots_location
from tagpup.core.result import Refused
from tagpup.web import responses, roots_gate, roots_ingress, state
from tagpup.web import libraries as web_libraries
from tagpup.web import lifecycle as lifecycles

routes = Blueprint("roots", __name__)


def _others():
    """The libraries of this home (the test ones in test mode): those that may hold a root of the same name."""
    return runtimes.home_libraries(web_libraries.test_mode())


def _busy(library, name=None):
    """What runs for `library` in this process (tagpup.web.lifecycle.running_for) and, for root `name`, in each other
    library of the home that holds it too: the machine's map is one for them all."""
    said = lifecycles.running_for(library)
    if name:
        try:
            name = paths.root_name(name)
        except ValueError:
            return said     # not a root's name: the service refuses it with its sentence
        for other in roots_location.sharing(library, name, _others()):
            said += ["%s (in %s, which uses this root too)" % (each, other.name) for each in lifecycles.running_for(other)]
    return said


def _roots_answer(call):
    """`call()`, its refusals as the page reads them: a map that cannot be used (config.MachineMapError) or a root it does
    not place (paths.RootsError) 400 -- this dialog is where they are put right, so no banner is raised -- and what the
    service refused as every route answers it (tagpup.web.responses.of)."""
    try:
        return call()
    except ValueError as e:
        responses.abort_with(Refused(str(e)))
    except responses.ANSWERED as why:
        responses.abort_with(why)


def _body():
    return request.get_json(silent=True) or {}


def _root_named(body):
    name = body.get("root")
    if not isinstance(name, str) or not name:
        responses.abort_with(Refused("Missing root: the name of one of the library's roots"))
    return name


def _changed(library, result, apply):
    """The reply to a change of the library's roots (a move, a set, a removal): 200, or refused with the service's
    sentence as its kind is answered (responses.STATUS: 409 for a run under way or the map moved since the page looked,
    503 for a share that did not answer, else 400). Once the map or the roots changed, what this process kept of them is let go: the
    connections find the new map by themselves within a second, and every cache keyed by the library's generations is
    built again (tagpup.store.generations), TagPup's folder scans among them."""
    if apply and result.refused is None:
        roots_gate.forget(library)
        roots_ingress.forget(library)
    answer = {"success": result.refused is None, "dry_run": not apply, "changed": result.changed,
              "error": result.refused, **{key: value for key, value in result.details.items() if key != "dry_run"}}
    if result.refused is None:
        return jsonify(answer), 200
    status, said = responses.STATUS[result.refused_kind]
    return jsonify({**answer, **said}), status


@routes.get("/api/roots")
def roots_list():
    """Each root of the library and where this machine keeps it, what runs in it now (`busy`: what a change of a root is
    refused beside, roots_location.under_way), and what the server cannot see of what runs (`sees_only_its_own`,
    roots_location.SEES_ONLY_ITS_OWN), which the dialog prints before a move."""
    library = state.require()
    found = _roots_answer(lambda: roots_location.overview(library, runtimes.machine(), _others()))
    found["busy"] = roots_location.under_way(library, busy=lambda: _busy(library))
    found["sees_only_its_own"] = roots_location.SEES_ONLY_ITS_OWN
    return jsonify(found)


@routes.post("/api/roots/change-location")
def roots_change_location():
    """Move a root to `location` on this machine. A dry run unless `dry_run` is false: the sample
    of what the new place holds, and why it would be refused. `from` is the place the page saw."""
    library = state.require()
    body = _body()
    name = _root_named(body)
    apply = body.get("dry_run") is False
    result = _roots_answer(lambda: roots_location.change_location(
        library, name, body.get("location"), runtimes.machine(), apply=apply, override=body.get("override") is True,
        expected=body.get("from") or None, busy=lambda: _busy(library, name), others=_others()))
    return _changed(library, result, apply)


@routes.post("/api/roots/add")
def roots_add():
    """Set root `root` on the library at `location`, a folder of this PC (tagpup.services.roots.set_root): the rows under
    it converted to the root's, in one journaled change. A dry run unless `dry_run` is false: what it would convert, by
    table. `address` is the share's own address of the root, if it has one."""
    library = state.require()
    body = _body()
    name = _root_named(body)
    apply = body.get("dry_run") is False
    address = body.get("address") if isinstance(body.get("address"), str) else ""
    result = _roots_answer(lambda: roots_service.set_root(library, name, body.get("location"), runtimes.machine(),
                                                          address=address, apply=apply, busy=lambda: _busy(library, name)))
    return _changed(library, result, apply)


@routes.post("/api/roots/remove")
def roots_remove():
    """Remove root `root` from the library (tagpup.services.roots.remove_root): its rows made this PC's paths again, in
    one journaled change; the machine's map keeps the root. A dry run unless `dry_run` is false."""
    library = state.require()
    body = _body()
    name = _root_named(body)
    apply = body.get("dry_run") is False
    result = _roots_answer(lambda: roots_service.remove_root(library, name, apply=apply,
                                                             busy=lambda: _busy(library, name)))
    return _changed(library, result, apply)
