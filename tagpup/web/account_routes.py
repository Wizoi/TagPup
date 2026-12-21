"""The signed-in person's own account, for the My account page (web/signin/account.js, at /account): their name and
email, their password, and their other devices signed out. The remote door's only (tagpup.web.app registers it with
tagpup.web.auth.routes); this PC's own door has no person. The admin makes a one-time link here to add a phone's
passkey at the public door (`make_phone_link`; docs/plans/add-a-phone-passkey.md).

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
from tagpup.web import auth, responses, security

logger = logging.getLogger(__name__)
routes = Blueprint("account", __name__)

#: What making a phone link answers with no public door's name the remote door answers.
NO_PUBLIC_ADDRESS = "No public address is set on this PC, so there is no public door to add a phone for."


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
    answers (security.remote_hosts, with or without its `:443`); else None. Never the private address's name."""
    host = security.public_host()
    names = security.remote_hosts()
    return auth.public_address() if host is not None and (host in names or host + ":443" in names) else None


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
    admin at the public door, a contributor here (tagpup.web.auth), "public_address": the public door's (null when
    there is none), where a phone link is taken}."""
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
        _text(body.get("password")), address=_address()))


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
