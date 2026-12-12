"""What family look at, reported by the pages (docs/plans/usage-statistics-and-edit-audit.md; tagpup.services.usage).

POST /api/usage answers 204 at once: the service queues the batch and its writer thread writes it, so browsing never
waits on it and a page never handles its failure. At the local door nothing is recorded (this PC, owner 2026-12-12);
at the remote door any signed-in role reports (tagpup.web.auth.NEEDS), the photos it is not shown dropped
(tagpup.web.state.withheld). 400 only for a body that is not a report.
"""
from flask import Blueprint, request

from tagpup.core import actor
from tagpup.services import usage
from tagpup.web import responses, state

routes = Blueprint("usage", __name__)


@routes.post("/api/usage")
def report_usage():
    """Queue a page's batch of what was seen and opened (tagpup.services.usage.report); 204, nothing said."""
    login = actor.login()
    if login is None:
        return "", 204   # this PC: never recorded
    try:
        usage.report(login, state.current(), request.get_json(silent=True), withheld=state.withheld())
    except responses.ANSWERED as why:
        return responses.of(why)
    return "", 204
