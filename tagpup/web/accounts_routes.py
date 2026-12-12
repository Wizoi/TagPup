"""The accounts, for the workbench's Users view (web/workbench/users.js; docs/plans/logins-roles-and-public-access.md,
"Accounts and sign-in" and the Users page's row of "Where each piece is wired").

The app serves them at both doors: the admin's at the remote door (tagpup.web.auth.NEEDS), this PC's at the local one.
Every write goes through tagpup.services.accounts, the only writer of the accounts file, told who asked (`by`: the
admin's person id, None for this PC) and from where (the address the proxy on this PC reports); what it refuses is
answered with its sentence. A file that cannot be read is 503 with its sentence, never answered as if nobody had an
account. The first admin is made at the local door alone (tagpup.web.security.THIS_PC_ONLY: any request reaching this PC's
loopback, `tailscale serve` and a proxy's headers included; the tailnet is this PC, DECISIONS 2026-12-11) and only while
nobody has an account (services.accounts.make_first_admin refuses after).

An invite's link is `https://<remote host>/welcome#<token>`: the token in the fragment, so no server log or Referer
holds it; the host is the first of TAGPUP_REMOTE_HOSTS. With none named, the link is its path and the reply says so.
"""
import logging

from flask import Blueprint, jsonify, request

from tagpup.core import library as libraries
from tagpup.core.result import Unavailable
from tagpup.services import accounts
from tagpup.web import auth, responses, security
from tagpup.web import libraries as web_libraries

logger = logging.getLogger(__name__)
routes = Blueprint("accounts", __name__)

#: How many events the Users view lists, the newest first.
EVENTS_SHOWN = 200
#: What an invite's reply says when no remote name is set.
NO_REMOTE_HOST = ("No remote name is set (TAGPUP_REMOTE_HOSTS), so this is only the link's path: put the address family "
                  "reach TagPup by in front of it.")
NAME_A_PERSON = "Say which person: {\"person_id\": number}."


def _body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _text(value):
    """A text the body sent, trimmed; anything else is an empty one, which the service refuses with its sentence."""
    return value.strip() if isinstance(value, str) else ""


def _by():
    """Who asks: the admin's person id at the remote door, None (this PC) at the local one."""
    who = auth.person()
    return who.id if who is not None else None


def _address():
    return auth.client_address(request.environ)


def _offered():
    """The libraries the picker lists, [{name, file}]: `file` is the name a grant is kept by (case-folded)."""
    test = web_libraries.test_mode()
    return [{"name": name, "file": libraries.for_mode(name + ".db", test)} for name in web_libraries.offered()]


def _unavailable(error):
    logger.warning("The accounts file could not be read: %s", error)
    return responses.of(error)


def _invite_link(result):
    """The reply for an invite made: its one-time link, when it expires, and what is left to say. The link's host is the
    first of TAGPUP_REMOTE_HOSTS; an admin's is the first that names its port, the private address (the public door
    makes the admin a contributor, tagpup.web.auth), when there is one."""
    hosts = security.remote_hosts()
    if result.details.get("admin"):
        hosts = [host for host in hosts if security.hostname_of(host) != host] + list(hosts)
    path = "/welcome#" + result.details["token"]
    return {"link": "https://%s%s" % (hosts[0], path) if hosts else path, "expires_at": result.details["expires_at"],
            "note": None if hosts else NO_REMOTE_HOST}


@routes.get("/api/accounts")
def people():
    """Everyone with an account, each grant naming its library (`name`: the picker's, or null when the picker lists
    none of that file: a library renamed or gone); the libraries the picker lists; `first_admin`: whether this request
    may make the first admin (the local door, nobody yet)."""
    try:
        found = accounts.people(auth.accounts_file())
    except Unavailable as e:
        return _unavailable(e)
    offered = _offered()
    names = {library["file"].casefold(): library["name"] for library in offered}
    for person in found:
        person["grants"] = [{"library": library, "role": role, "name": names.get(library)}
                            for library, role in sorted(person["grants"].items())]
    return jsonify({"success": True, "people": found, "libraries": offered, "you": _by(),
                    "first_admin": not found and security.door() == security.LOCAL_DOOR})


@routes.post("/api/accounts/first-admin")
def first_admin():
    """The first account, an admin, from {"login", "display_name", "password", "email"}; refused once anyone has one.
    This PC's alone (security.THIS_PC_ONLY): refused at the remote door, answered to whatever reaches the local one."""
    body = _body()
    try:
        password = body.get("password")
        result = accounts.make_first_admin(auth.accounts_file(), _text(body.get("login")),
                                           _text(body.get("display_name")),
                                           password if isinstance(password, str) else "", _text(body.get("email")) or None)
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed, "person_id": result.details["person_id"]})


@routes.post("/api/accounts/add")
def add():
    """A person added from {"login", "display_name", "email", "grants": {library file name: role}} and invited: the
    reply holds the invite's one-time link, given this once. Added and not invited (the file went away between), the
    reply is the 503 and the list shows them with no password: New invite makes the link."""
    body = _body()
    grants = body.get("grants") or {}
    if not isinstance(grants, dict):
        return responses.error(400, "Grants are {library file name: \"viewer\" or \"contributor\"}.")
    path = auth.accounts_file()
    try:
        added = accounts.add_person(path, _text(body.get("login")), _text(body.get("display_name")),
                                    _text(body.get("email")) or None, grants, by=_by(), address=_address())
        if added.refused:
            return responses.refused(added)
        invited = accounts.invite(path, added.details["person_id"], by=_by(), address=_address())
    except Unavailable as e:
        return _unavailable(e)
    if invited.refused:
        return responses.refused(invited)
    return jsonify({"success": True, "changed": added.changed, "person_id": added.details["person_id"],
                    **_invite_link(invited)})


def _about_a_person(person_id, work, reply=None):
    """A write about the person `person_id` (as the body sent it): `work(path, person_id, by, address)` -> Result,
    answered with what it changed, or its refusal."""
    if not isinstance(person_id, int) or isinstance(person_id, bool):
        return responses.error(400, NAME_A_PERSON)
    try:
        result = work(auth.accounts_file(), person_id, _by(), _address())
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed, **(reply(result) if reply else {})})


@routes.post("/api/accounts/invite")
def invite():
    """A new invite for {"person_id"}: the link given this once; their earlier link, password and sessions end (a
    reset)."""
    body = _body()
    return _about_a_person(body.get("person_id"), accounts.invite, _invite_link)


@routes.post("/api/accounts/grant")
def grant():
    """{"person_id", "library": file name, "role": "viewer" | "contributor" | null}: the role set, or taken away."""
    body = _body()
    library, role = body.get("library"), body.get("role")
    if not isinstance(library, str) or not (role is None or isinstance(role, str)):
        return responses.error(400, "A grant is a library's file name and viewer, contributor or null.")
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.set_grant(
        path, person_id, library, role, by, address))


@routes.post("/api/accounts/disable")
def disable():
    """{"person_id"}: they may no longer sign in, their sessions ended. The last admin who can sign in is refused."""
    body = _body()
    return _about_a_person(body.get("person_id"), accounts.disable)


@routes.post("/api/accounts/sign-out-everywhere")
def sign_out_everywhere():
    """{"person_id"}: every session of theirs ended. Changed: how many."""
    body = _body()
    return _about_a_person(body.get("person_id"), accounts.sign_out_everywhere)


@routes.get("/api/accounts/events")
def events():
    """The newest EVENTS_SHOWN events, newest first: at, person_id, kind, address, detail. None yet when nobody has an
    account."""
    path = auth.accounts_file()
    try:
        found = accounts.events(path, newest=EVENTS_SHOWN) if accounts.has_people(path) else []
    except Unavailable as e:
        return _unavailable(e)
    return jsonify({"success": True, "events": [{"at": at, "person_id": person_id, "kind": kind, "address": address,
                                                 "detail": detail} for at, person_id, kind, address, detail in found]})
