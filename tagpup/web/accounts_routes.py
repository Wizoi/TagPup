"""The accounts, for the workbench's Users view (web/workbench/users.js; docs/plans/logins-roles-and-public-access.md,
"Accounts and sign-in" and the Users page's row of "Where each piece is wired").

The app serves them at both doors: the admin's at the remote door (tagpup.web.auth.NEEDS; capped at the public
door), this PC's at the local one.
Every write goes through tagpup.services.accounts, the only writer of the accounts file, told who asked (`by`: the
admin's person id, None for this PC) and from where (the address the proxy on this PC reports); what it refuses is
answered with its sentence. A file that cannot be read is 503 with its sentence, never answered as if nobody had an
account. The first admin is made at the local door alone (tagpup.web.security.THIS_PC_ONLY: any request reaching this PC's
loopback, `tailscale serve` and a proxy's headers included; the tailnet is this PC, DECISIONS 2026-12-11) and only while
nobody has an account (services.accounts.make_first_admin refuses after).

An invite's link is `https://<remote host>/welcome#<token>`: the token in the fragment, so no server log or Referer
holds it; the host is the first of TAGPUP_REMOTE_HOSTS. With none named, the link is its path and the reply says so.

"Continue with Google" is set here, from this PC or by the admin signed in at the private door (DECISIONS
2026-12-20): the client id and secret the owner pasted, kept by tagpup.web.identity.oidc in a file of their own beside
the accounts file, the secret never answered back. Which Google sign-ins are taken is a way in, so at the remote door
it is set or removed only in the RECENT_SIGN_IN after a sign-in (accounts.signed_in_lately), as an email is. The
admin sets the email a person's Google account is matched by (`/api/accounts/email`), at either door.
"""
import logging
import os

from flask import Blueprint, jsonify, request

from tagpup.core import library as libraries
from tagpup.core.result import Unavailable
from tagpup.services import accounts
from tagpup.web import auth, responses, security
from tagpup.web import libraries as web_libraries
from tagpup.web.identity import oidc

logger = logging.getLogger(__name__)
routes = Blueprint("accounts", __name__)

#: How many events the Users view lists, the newest first.
EVENTS_SHOWN = 200
#: What an invite's reply says when no remote name is set.
NO_REMOTE_HOST = ("No remote name is set (TAGPUP_REMOTE_HOSTS), so this is only the link's path: put the address family "
                  "reach TagPup by in front of it.")
NAME_A_PERSON = "Say which person: {\"person_id\": number}."
#: Why the admin's session opened more than accounts.RECENT_SIGN_IN ago does not set or remove the Google client at the
#: remote door: it decides which Google sign-ins are taken, a way in, as an email is (accounts.SIGN_IN_TO_SET_AN_EMAIL).
SIGN_IN_TO_SET_GOOGLE = ("To set sign-in with Google, sign out and sign in again first: it is set only in the 10 "
                         "minutes after a sign-in.")


def _body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _text(value):
    """A text the body sent, trimmed; anything else is an empty one, which the service refuses with its sentence."""
    return value.strip() if isinstance(value, str) else ""


def _by():
    """Who asks: the admin's person id -- signed in at the remote door, the one this PC acts as at the local one
    (auth.acting) -- or None: this PC, acting as no one (the first admin's making)."""
    who = auth.acting()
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
    first of TAGPUP_REMOTE_HOSTS; an admin's is the first of the private address's (security.private_hosts: the public
    door makes the admin a contributor and takes no password of theirs, tagpup.web.auth), when there is one."""
    hosts = security.remote_hosts()
    if result.details.get("admin"):
        hosts = security.private_hosts() + list(hosts)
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
    """A person added from {"login", "display_name", "email", "grants": {library file name: role}, "admin": bool (false
    when not sent)} and invited: the reply holds the invite's one-time link, given this once (an admin's the private
    address's). Added and not invited (the file went away between), the reply is the 503 and the list shows them with no
    password: New invite makes the link."""
    body = _body()
    grants = body.get("grants") or {}
    if not isinstance(grants, dict):
        return responses.error(400, "Grants are {library file name: \"viewer\" or \"contributor\"}.")
    is_admin = body.get("admin", False)
    if not isinstance(is_admin, bool):
        return responses.error(400, accounts.NOT_AN_ADMIN_SWITCH)
    path = auth.accounts_file()
    try:
        added = accounts.add_person(path, _text(body.get("login")), _text(body.get("display_name")),
                                    _text(body.get("email")) or None, grants, is_admin, by=_by(), address=_address())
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


def _connections_removed(result):
    """How many connected accounts a lowering or a turning off removed (accounts._connections_ended)."""
    return {"connections_removed": result.details.get("connections_removed", 0)}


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


@routes.post("/api/accounts/may-share")
def may_share():
    """{"person_id", "may_share": bool}: whether the person may make public links of their own collections; refused
    for an admin, who always may (accounts.set_may_share)."""
    body = _body()
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.set_may_share(
        path, person_id, body.get("may_share"), by, address))


@routes.post("/api/accounts/admin")
def admin():
    """{"person_id", "admin": bool}: the person made an admin or no longer one, every session of theirs ended
    (accounts.set_admin), and one lowered loses their connected accounts (`connections_removed`, how many); refused
    for the last admin who can sign in and for one asking to join. The admin's at the private address (auth.NEEDS;
    capped at the public door) and this PC's."""
    body = _body()
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.set_admin(
        path, person_id, body.get("admin"), by, address), _connections_removed)


@routes.post("/api/accounts/email")
def email():
    """{"person_id", "email"}: the email their Google account is matched by, set or changed, or removed ("");
    refused for one that is not an address or is someone's already, and at the remote door when the admin signed in
    more than ten minutes ago (accounts.SIGN_IN_TO_SET_AN_EMAIL: an email is a way in)."""
    body = _body()
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.set_email(
        path, person_id, body.get("email"), by, address, asker=auth.person()))


def _providers_folder():
    return os.path.dirname(auth.accounts_file())


def _not_lately():
    """The 400 that refuses a provider's write by a session at the remote door opened more than RECENT_SIGN_IN ago, or
    None: this PC is not asked, as for an email."""
    asker = auth.person()
    if asker is not None and not accounts.signed_in_lately(asker):
        return responses.error(400, SIGN_IN_TO_SET_GOOGLE)
    return None


def _providers_reply(changed=None):
    """Each provider set on this PC ({name: {"client_id", "secret_set"}}, never the secret), and the addresses to give
    the provider's client as its redirect addresses, one a remote door's name."""
    try:
        providers = oidc.shown(_providers_folder())
    except Unavailable as e:
        return _unavailable(e)
    reply = {"success": True, "providers": providers,
             "redirect_uris": [address + "/api/signin/oidc/google/callback" for address in auth.door_addresses()]}
    if changed is not None:
        reply["changed"] = changed
    return jsonify(reply)


@routes.get("/api/accounts/sign-in-providers")
def sign_in_providers():
    """The providers set on this PC, as _providers_reply. This PC's, and the admin's at the private door."""
    return _providers_reply()


@routes.post("/api/accounts/sign-in-providers")
def save_sign_in_provider():
    """{"provider": "google", "client_id", "client_secret"}: set, trimmed; a secret left empty keeps the one set. The
    reply is _providers_reply's with `changed`, which says only whether a secret is set. At the remote door, refused
    SIGN_IN_TO_SET_GOOGLE to a session opened more than RECENT_SIGN_IN ago."""
    refused = _not_lately()
    if refused is not None:
        return refused
    body = _body()
    try:
        changed, why = oidc.save(_providers_folder(), body.get("provider"), body.get("client_id"),
                                 body.get("client_secret"))
    except Unavailable as e:
        return _unavailable(e)
    if why:
        return responses.error(400, why)
    return _providers_reply(changed)


@routes.post("/api/accounts/sign-in-providers/remove")
def remove_sign_in_provider():
    """{"provider"}: its settings removed, so the sign-in page offers it no more. Changed: 0 when it was not set.
    Refused at the remote door as the save is."""
    refused = _not_lately()
    if refused is not None:
        return refused
    try:
        changed = oidc.remove(_providers_folder(), _body().get("provider"))
    except Unavailable as e:
        return _unavailable(e)
    return _providers_reply(changed)


@routes.post("/api/accounts/let-in")
def let_in():
    """{"person_id", "grants": {library file name: "viewer" | "contributor"}}: a person asking to join let in, their
    roles set and their asking ended in one write. Changed: 0 when they were not asking (a second press)."""
    body = _body()
    grants = body.get("grants")
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.let_in(
        path, person_id, grants, by, address))


@routes.post("/api/accounts/remove-request")
def remove_request():
    """{"person_id"}: one who asked to join and was not let in (asking or turned away) removed with everything of
    theirs. Changed: 0 when they are gone already; refused for anyone else."""
    body = _body()
    return _about_a_person(body.get("person_id"), accounts.remove_request)


@routes.post("/api/accounts/disable")
def disable():
    """{"person_id"}: they may no longer sign in, their sessions ended, their connected accounts removed
    (`connections_removed`, how many). The last admin who can sign in is refused."""
    body = _body()
    return _about_a_person(body.get("person_id"), accounts.disable, _connections_removed)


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
