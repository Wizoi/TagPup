"""The signed-in person's own account, for the My account page (web/signin/account.js, at /account): their name and
email, their password, where they are signed in, and those devices signed out. The remote door's only (tagpup.web.app registers it with
tagpup.web.auth.routes); this PC's own door has no person. The admin makes a one-time link here to add a phone's
passkey at the public door (`make_phone_link`; docs/plans/add-a-phone-passkey.md). A session past its 10 minutes
confirms it is them here, by password or passkey (`confirm_by_password`, `confirm_by_passkey`;
docs/plans/confirm-in-place.md), when making a way in answered 409 `confirm`.

Every route works on the session the request's cookie is, never on a person id the body names, so nobody can change
anyone's account but their own; Admin, People (tagpup/web/accounts_routes.py) is where anyone else's is
changed. Each write goes through tagpup.services.accounts (`your_account`, `change_your_details`,
`change_your_password`, `end_your_session`, `sign_out_elsewhere`): a new email or password asks for the current password, under the sign-in
limits. A file that cannot be read is 503 with auth.UNAVAILABLE.
"""
import logging

from flask import Blueprint, jsonify, request

from tagpup.core.result import Unavailable
from tagpup.services import accounts
from tagpup.web import accounts_routes, auth, responses, security

logger = logging.getLogger(__name__)
routes = Blueprint("account", __name__)

#: What making a phone link answers with no public door's name the remote door answers (security.public_is_remote).
NO_PUBLIC_ADDRESS = ("There is no public address on this PC to add a phone for: TAGPUP_PUBLIC_HOST must be set to one of "
                     "the names in TAGPUP_REMOTE_HOSTS.")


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


def _phone_address():
    """The public door's address a phone link is made of (auth.public_address), when its name is one the remote door
    answers (security.public_is_remote); else None. Never the private address's name."""
    return auth.public_address() if security.public_is_remote() else None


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
    """{"success", "login", "display_name", "email", "admin", "capped": an admin at the public door, a contributor
    here (tagpup.web.auth), "public_address": the public door's (null when there is none), where a phone link is
    taken}."""
    try:
        found = accounts.your_account(auth.accounts_file(), _token())
    except Unavailable as e:
        return _unavailable(e)
    if found is None:
        return responses.error(401, auth.SIGN_IN_FIRST)
    who = auth.person()
    return jsonify({"success": True, **found, "capped": bool(who is not None and who.capped),
                    "public_address": _phone_address()})


@routes.post("/api/account/details")
def details():
    """{"display_name", "email" (empty for none), "password" (asked only when the email changes)}."""
    body = _body()
    return _answered(lambda: accounts.change_your_details(
        auth.accounts_file(), _token(), _text(body.get("display_name")), _text(body.get("email")),
        auth.door_here(), _text(body.get("password")), address=_address()))


@routes.post("/api/account/phone-link")
def phone_link():
    """The signed-in admin's one-time link to add a phone's passkey at the public door: {"success", "link", "expires_at"},
    the link `<public address>/add-phone#<token>`, given this once; 400 with one sentence when there is no public
    address."""
    address = _phone_address()
    if address is None:
        return responses.error(400, NO_PUBLIC_ADDRESS)
    try:
        result = accounts.make_phone_link(auth.accounts_file(), auth.person(), address=_address())
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "link": address + "/add-phone#" + result.details["token"],
                    "expires_at": result.details["expires_at"]})


@routes.post("/api/account/confirm")
def confirm():
    """{"password"}: this session confirmed by the person's password, so it makes a way in for the next 10 minutes;
    {"success", "changed": 1}. A wrong one 400 with its sentence; one that locks the login ends this session, 401."""
    body = _body()
    return _answered(lambda: accounts.confirm_by_password(
        auth.accounts_file(), auth.person(), _token(), _text(body.get("password")), auth.door_here(),
        address=_address()))


@routes.post("/api/account/confirm/passkey/options")
def confirm_passkey_options():
    """The options to confirm this session with one of the person's passkeys of the private address:
    {"success", "changed": 1, "ceremony", "options"}."""
    return _answered(lambda: accounts.confirm_passkey_options(auth.accounts_file(), auth.person(),
                                                              auth.relying_party()))


@routes.post("/api/account/confirm/passkey")
def confirm_passkey():
    """{"ceremony", "credential"}: this session confirmed by the passkey that answers the confirm's ceremony;
    {"success", "changed": 1}, else 400 with its sentence (401 when the session is no more)."""
    body = _body()
    return _answered(lambda: accounts.confirm_by_passkey(
        auth.accounts_file(), auth.person(), _token(), body.get("ceremony"), body.get("credential"),
        auth.relying_party(), auth.door_here(), address=_address()))


@routes.post("/api/account/password")
def password():
    """{"current", "new"}: the password changed; their other sessions end, this one stays."""
    body = _body()
    return _answered(lambda: accounts.change_your_password(
        auth.accounts_file(), _token(), _text(body.get("current")), _text(body.get("new")), auth.door_here(),
        address=_address()))


@routes.post("/api/account/sign-out-elsewhere")
def sign_out_elsewhere():
    """Every session of theirs but this browser's ended. Changed: how many. 409 `confirm` when this session was not
    proven in the last 10 minutes (accounts._may_end_others); a capped one 400 with its sentence."""
    return _answered(lambda: accounts.sign_out_elsewhere(auth.accounts_file(), auth.person(), _token(),
                                                         address=_address()))


@routes.get("/api/account/sessions")
def sessions():
    """{"success", "sessions"}: where they are signed in now, this browser first, then the last seen; no address."""
    try:
        found = accounts.your_sessions(auth.accounts_file(), _token())
    except Unavailable as e:
        return _unavailable(e)
    if found is None:
        return responses.error(401, auth.SIGN_IN_FIRST)
    return jsonify({"success": True, "sessions": found})


@routes.post("/api/account/sessions/end")
def end_session():
    """{"id", "created_at"}, as the list gave them: that one session of theirs ended. Changed: 0 when it is no session of
    theirs, or no more. The reply has the list as it now is: {"sessions"}. Another than this browser's asks what
    sign_out_elsewhere asks (409 `confirm`, or 400 capped)."""
    body = _body()
    session_id, created_at = body.get("id"), body.get("created_at")
    if not responses.is_row_id(session_id) or not isinstance(created_at, str):
        return responses.error(400, accounts_routes.NAME_A_SESSION)
    return _answered(lambda: accounts.end_your_session(
        auth.accounts_file(), auth.person(), _token(), session_id, created_at, address=_address()))
