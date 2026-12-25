"""What family look at, reported by the pages (docs/plans/usage-statistics-and-edit-audit.md; tagpup.services.usage).

POST /api/usage answers 204 at once: the service queues the batch and its writer thread writes it, so browsing never
waits on it and a page never handles its failure. At the local door nothing is recorded (this PC, owner 2026-12-12);
at the remote door any signed-in role reports (tagpup.web.auth.NEEDS), the photos it is not shown dropped
(tagpup.web.state.withheld). 400 only for a body that is not a report.

Admin's Looked at (web/workbench/looked.js) and Recording (web/workbench/recording.js) read the library's: GET /api/usage/summary, /popular, /people and
/person, each for a `period` (7, 30, 365 or all); reads whether recording is on and whose viewing is recorded (GET
/api/usage/recording), turns recording on or off (POST /api/usage/recording) and clears what was recorded of one person
or everyone (POST /api/usage/clear). All ADMIN at the remote door; nothing is withheld.
"""
from flask import Blueprint, jsonify, request

from tagpup.core import actor
from tagpup.core.result import Refused
from tagpup.services import accounts, usage
from tagpup.web import auth, responses, security, state

routes = Blueprint("usage", __name__)


@routes.post("/api/usage")
def report_usage():
    """Queue a page's batch of what was seen and opened (tagpup.services.usage.report); 204, nothing said."""
    if security.door() == security.LOCAL_DOOR:
        return "", 204   # this PC: never recorded, by the door, though it acts as the admin (auth.acting)
    try:
        usage.report(actor.login(), state.current(), request.get_json(silent=True), withheld=state.withheld())
    except responses.ANSWERED as why:
        return responses.of(why)
    return "", 204


def _answered(work):
    try:
        return jsonify(dict(work(), success=True))
    except responses.ANSWERED as why:
        return responses.of(why)


def _who_asks():
    """(the accounts file, the admin's person id -- signed in, or the one this PC acts as -- or None for this PC acting
    as no one, their address): whom a change's event names (auth.acting)."""
    person = auth.acting()
    return auth.accounts_file(), person.id if person is not None else None, auth.client_address(request.environ)


def _period():
    return request.args.get("period", "30")


@routes.get("/api/usage/summary")
def usage_summary():
    """Popular's counts, areas of interest and quiet areas (tagpup.services.usage.summary)."""
    return _answered(lambda: usage.summary(state.require(), _period(), request.args.get("rank", "opened")))


@routes.get("/api/usage/popular")
def usage_popular():
    """Popular's photos, a page at a time from `offset` (tagpup.services.usage.popular); 400 for an offset that is not a
    whole number (isdecimal: "²" is a digit int() refuses)."""
    offset = request.args.get("offset", "0")

    def page():
        if not offset.isdecimal():
            raise Refused("An offset is a whole number")
        return usage.popular(state.require(), _period(), request.args.get("rank", "opened"), int(offset))
    return _answered(page)


@routes.get("/api/usage/people")
def usage_people():
    """Each person of the library, their days and counts; and whether recording is on (tagpup.services.usage.people)."""
    return _answered(lambda: usage.people(state.require(), _period(), accounts.people(auth.accounts_file())))


@routes.get("/api/usage/person")
def usage_person():
    """One person's folders by time and recently opened (tagpup.services.usage.person)."""
    return _answered(lambda: usage.person(state.require(), _period(), request.args.get("login")))


@routes.get("/api/usage/recording")
def usage_recorded():
    """Whether recording is on, and the logins the usage file names in any library (tagpup.services.usage.recorded)."""
    return _answered(lambda: usage.recorded(usage.file_of(state.require()), accounts.people(auth.accounts_file())))


@routes.post("/api/usage/recording")
def usage_recording():
    """Record, or stop recording, what people look at: {on: true or false}. Rows changed."""
    on = (request.get_json(silent=True) or {}).get("on")

    def turned():
        if not isinstance(on, bool):
            raise Refused("Say on: true or false")
        return {"recording": on, "changed": usage.set_recording(usage.file_of(state.require()), on, *_who_asks())}
    return _answered(turned)


@routes.post("/api/usage/clear")
def usage_clear():
    """Clear the recorded viewing of {who: a login} or {everyone: true}, in every library. Rows deleted."""
    body = request.get_json(silent=True) or {}

    def cleared():
        who = body.get("who")
        if body != {"everyone": True} and (set(body) != {"who"} or not isinstance(who, str) or not who):
            raise Refused("Name a person, or everyone")
        return {"cleared": usage.clear(usage.file_of(state.require()), who, *_who_asks()), "who": who}
    return _answered(cleared)
