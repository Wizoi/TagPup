"""The signed-in person's own account, for the My account page (web/signin/account.js, at /account): their name and
email, their password, and their other devices signed out. The remote door's only (tagpup.web.app registers it with
tagpup.web.auth.routes); this PC's own door has no person.

Every route works on the session the request's cookie is, never on a person id the body names, so nobody can change
anyone's account but their own; the admin's Users view (tagpup/web/accounts_routes.py) is where anyone else's is
changed. Each write goes through tagpup.services.accounts (`your_account`, `change_your_details`,
`change_your_password`, `sign_out_elsewhere`): a new email or password asks for the current password, under the sign-in
limits. A file that cannot be read is 503 with auth.UNAVAILABLE.
"""
import logging

from flask import Blueprint, jsonify, request

from tagpup.core.result import Unavailable
from tagpup.services import accounts
from tagpup.web import auth, responses

logger = logging.getLogger(__name__)
routes = Blueprint("account", __name__)


def _unavailable(error):
    logger.warning("%s: %s", auth.UNAVAILABLE, error)
    return responses.error(503, auth.UNAVAILABLE)


def _body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _text(value):
    """A text the body sent; anything else is None, which the service refuses or reads as none."""
    return value if isinstance(value, str) else None


def _token():
    return request.cookies.get(auth.COOKIE)


def _address():
    return auth.client_address(request.environ)


def _answered(work):
    """`work()` -> Result, answered with what it changed (and its details), or its refusal: 401 when the session ended
    (signed out, disabled or reset meanwhile); 503 on a file unread."""
    try:
        result = work()
    except Unavailable as e:
        return _unavailable(e)
    if result.refused == accounts.SIGNED_OUT:
        return responses.error(401, auth.SIGN_IN_FIRST)   # the page goes to sign in (web/common/api.js)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed, **result.details})


@routes.get("/api/account")
def account():
    """{"success", "login", "display_name", "email", "admin", "elsewhere": their other sessions open, "capped": an
    admin at the public door, a contributor here (tagpup.web.auth)}."""
    try:
        found = accounts.your_account(auth.accounts_file(), _token())
    except Unavailable as e:
        return _unavailable(e)
    if found is None:
        return responses.error(401, auth.SIGN_IN_FIRST)
    who = auth.person()
    return jsonify({"success": True, **found, "capped": bool(who is not None and who.capped)})


@routes.post("/api/account/details")
def details():
    """{"display_name", "email" (empty for none), "password" (asked only when the email changes)}."""
    body = _body()
    return _answered(lambda: accounts.change_your_details(
        auth.accounts_file(), _token(), _text(body.get("display_name")), _text(body.get("email")),
        _text(body.get("password")), address=_address()))


@routes.post("/api/account/password")
def password():
    """{"current", "new"}: the password changed; their other sessions end, this one stays."""
    body = _body()
    return _answered(lambda: accounts.change_your_password(
        auth.accounts_file(), _token(), _text(body.get("current")), _text(body.get("new")), address=_address()))


@routes.post("/api/account/sign-out-elsewhere")
def sign_out_elsewhere():
    """Every session of theirs but this browser's ended. Changed: how many."""
    return _answered(lambda: accounts.sign_out_elsewhere(auth.accounts_file(), _token(), address=_address()))
