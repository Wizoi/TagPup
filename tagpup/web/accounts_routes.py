"""The accounts, for the workbench's Admin, People (web/workbench/users.js, person.js; docs/plans/logins-roles-and-public-access.md,
"Accounts and sign-in" and the Admin, People row of "Where each piece is wired").

The app serves them at both doors: the admin's at the remote door (tagpup.web.auth.NEEDS; capped at the public
door), this PC's at the local one.
Every write goes through tagpup.services.accounts, the only writer of the accounts file, told who asked (`by`: the
admin's person id, None for this PC) and from where (the address the proxy on this PC reports); what it refuses is
answered with its sentence. A file that cannot be read is 503 with its sentence, never answered as if nobody had an
account. The first admin is made at the local door alone (tagpup.web.security.THIS_PC_ONLY: any request reaching this PC's
loopback, `tailscale serve` and a proxy's headers included; the tailnet is this PC, DECISIONS 2026-12-11) and only while
nobody has an account (services.accounts.make_first_admin refuses after). In a container, the private address takes it too,
by the setup code the server printed as it started (security.setup_claim; docs/plans/linux-install.md, "The setup code").

An invite's link is `https://<remote host>/welcome#<token>`: the token in the fragment, so no server log or Referer
holds it; the host is the first of TAGPUP_REMOTE_HOSTS. With none named, the link is its path and the reply says so.

"Continue with Google" is set here, from this PC or by the admin signed in at the private door (DECISIONS
2026-12-20): the client id and secret the owner pasted, kept by tagpup.web.identity.oidc in a file of their own beside
the accounts file, the secret never answered back. Which Google sign-ins are taken is a way in, so at the remote door
it is set or removed only in the RECENT_SIGN_IN after a sign-in, asked by the one writer (oauth_clients.save, remove),
as an email is. The
admin sets the email a person's Google account is matched by (`/api/accounts/email`), at either door.
"""
import logging
import os

from flask import Blueprint, abort, jsonify, make_response, request

from tagpup import logs
from tagpup.core import library as libraries
from tagpup.core import serving
from tagpup.core.result import Unavailable
from tagpup.services import accounts
from tagpup.web import auth, responses, security
from tagpup.web import libraries as web_libraries
from tagpup.web.identity import oidc

logger = logging.getLogger(__name__)
routes = Blueprint("accounts", __name__)

#: How many events a person's page lists, the newest first.
EVENTS_SHOWN = 200
#: What an invite's reply says when no remote name is set.
NO_REMOTE_HOST = ("No remote name is set (TAGPUP_REMOTE_HOSTS), so this is only the link's path: put the address family "
                  "reach TagPup by in front of it.")
NAME_A_PERSON = "Say which person: {\"person_id\": number}."
NAME_A_SESSION = "Say which session: its \"id\" and \"created_at\", as the list gave them."


def _body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _asked_number(name, text):
    """The number `text`, the query's `name`, or None when it has none; anything else ends the request with a 400."""
    if not text:
        return None
    if text.isascii() and text.isdigit() and len(text) <= 19 and responses.is_row_id(int(text)):
        return int(text)
    abort(make_response(responses.error(400, "\"%s\" is a number." % name)))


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
    """The libraries the picker lists, [{name, file}]: `file` is the name a grant is
    asked by (kept case-folded)."""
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


def _people(offered):
    """Everyone with an account, each grant naming its library: `name` the picker's, or null when `offered` holds none
    of that file."""
    found = accounts.people(auth.accounts_file())
    names = {library["file"].casefold(): library["name"] for library in offered}
    for person in found:
        person["grants"] = [{"library": library, "role": role, "name": names.get(library)}
                            for library, role in sorted(person["grants"].items())]
    return found


def _person_now(person_id):
    """The person as they are now, as /api/accounts gives them (None: removed since)."""
    return next((person for person in _people(_offered()) if person["id"] == person_id), None)


def _sessions(person_id):
    """The person's sessions, the asker's own marked: the cookie counts only where it signed the asker in."""
    token = request.cookies.get(auth.COOKIE) if auth.person() is not None else None
    return accounts.sessions_of(auth.accounts_file(), person_id, token)


def _ways_and_sessions(person_id):
    """Where the person is signed in now, the last seen first (accounts.sessions_of), and the passkeys they may sign in
    with (accounts.passkeys_of), each saying its door by its word, as a session does: the private address's is kept as
    none."""
    passkeys = accounts.passkeys_of(auth.accounts_file(), person_id)
    return {"sessions": _sessions(person_id),
            "passkeys": [{**passkey, "door": passkey["door"] or security.REMOTE_DOOR} for passkey in passkeys]}


@routes.get("/api/accounts")
def people():
    """Everyone with an account, each grant naming its library (`name`: the picker's, or null when the picker lists
    none of that file: a library renamed or gone); the libraries the picker lists; `first_admin`: whether this request
    may make the first admin (the local door, nobody yet)."""
    offered = _offered()
    try:
        found = _people(offered)
    except Unavailable as e:
        return _unavailable(e)
    return jsonify({"success": True, "people": found, "libraries": offered, "you": _by(),
                    "first_admin": not found and security.door() == security.LOCAL_DOOR})


@routes.post("/api/accounts/first-admin")
def first_admin():
    """The first account, an admin, from {"login", "display_name", "password", "email"}; refused once anyone has one.
    This PC's alone (security.THIS_PC_ONLY), answered to whatever reaches the local door; at the remote door only the
    private address's claim in a container (security.setup_claim), with the setup code ("code") the server printed, and
    404 there once anyone has an account, as a route that is not there."""
    body = _body()
    remote = security.door() == security.REMOTE_DOOR
    code = body.get("code") if remote else None
    address = _address() if remote else None
    try:
        if remote and accounts.has_people(auth.accounts_file()):
            abort(404)
        password = body.get("password")
        result = accounts.make_first_admin(auth.accounts_file(), _text(body.get("login")),
                                           _text(body.get("display_name")),
                                           password if isinstance(password, str) else "", _text(body.get("email")) or None,
                                           code=(code if isinstance(code, str) else "") if remote else None,
                                           address=address)
    except Unavailable as e:
        return _unavailable(e)
    if remote and result.refused == accounts.FIRST_ADMIN_MADE:
        abort(404)   # a claim that lost the race to another
    if result.refused:
        return responses.refused(result)
    if remote:
        # Said where the code was printed (stdout: `docker logs`), and logged: a claim by someone else is seen there.
        logs.tell(logger, "the admin was made at %s from %s." % (result.details["made_at"],
                                                                 "an address the proxy did not give"
                                                                 if address == serving.TAILNET_SIDECAR else address))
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
    answered with what it changed and, whatever it changed, the person, their sessions and their passkeys as they are
    now (the page draws them from this); or its refusal."""
    if not responses.is_row_id(person_id):
        return responses.error(400, NAME_A_PERSON)
    try:
        result = work(auth.accounts_file(), person_id, _by(), _address())
        if result.refused:
            return responses.refused(result)
        return jsonify({"success": True, "changed": result.changed, "person": _person_now(person_id),
                        **_ways_and_sessions(person_id), **(reply(result) if reply else {})})
    except Unavailable as e:
        return _unavailable(e)


def _connections_removed(result):
    """How many connected accounts a lowering or a turning off removed (accounts._connections_ended)."""
    return {"connections_removed": result.details.get("connections_removed", 0)}


@routes.post("/api/accounts/invite")
def invite():
    """A new invite for {"person_id"}: the link given this once; their earlier link, password and sessions end (a
    reset). At the remote door, refused when the admin signed in more than ten minutes ago and has not confirmed it is
    them since (accounts.SIGN_IN_TO_INVITE, 409 `confirm`), as an email is."""
    body = _body()
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.invite(
        path, person_id, by, address, asker=auth.person()), _invite_link)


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
    more than ten minutes ago and has not confirmed it is them since (accounts.SIGN_IN_TO_SET_AN_EMAIL, 409
    `confirm`: an email is a way in)."""
    body = _body()
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.set_email(
        path, person_id, body.get("email"), by, address, asker=auth.person()))


def _providers_folder():
    return os.path.dirname(auth.accounts_file())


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
    oauth_clients.SIGN_IN_TO_SET_GOOGLE as 409 `confirm` to a session not proven in the last RECENT_SIGN_IN."""
    body = _body()
    try:
        result = oidc.save(_providers_folder(), body.get("provider"), body.get("client_id"),
                           body.get("client_secret"), asker=auth.person(),
                           accounts_file=auth.accounts_file())
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return _providers_reply(result.changed)


@routes.post("/api/accounts/sign-in-providers/remove")
def remove_sign_in_provider():
    """{"provider"}: its settings removed, so the sign-in page offers it no more. Changed: 0 when it was not set.
    Refused at the remote door as the save is."""
    try:
        result = oidc.remove(_providers_folder(), _body().get("provider"), asker=auth.person(),
                             accounts_file=auth.accounts_file())
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return _providers_reply(result.changed)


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


@routes.post("/api/accounts/turn-away-waiting")
def turn_away_waiting():
    """{"through": the newest "asked" the page listed}: every request to join waiting that asked then or before turned
    away in one write (accounts.turn_away_waiting); one that came after the page was read stays. Changed: how many."""
    body = _body()
    try:
        result = accounts.turn_away_waiting(auth.accounts_file(), body.get("through"), _by(), _address())
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed})


@routes.post("/api/accounts/disable")
def disable():
    """{"person_id"}: they may no longer sign in, their sessions ended, their connected accounts removed
    (`connections_removed`, how many). The last admin who can sign in is refused."""
    body = _body()
    return _about_a_person(body.get("person_id"), accounts.disable, _connections_removed)


@routes.post("/api/accounts/enable")
def enable():
    """{"person_id"}: one turned off may sign in again, by the ways in they had (accounts.enable). Changed: 0 when they
    are on already; refused for one asking to join, or turned away."""
    body = _body()
    return _about_a_person(body.get("person_id"), accounts.enable)


@routes.post("/api/accounts/sign-out-everywhere")
def sign_out_everywhere():
    """{"person_id"}: every session of theirs ended. Changed: how many. The admin's own, at the remote door, asks what
    `/api/account/sign-out-elsewhere` asks (accounts._may_end_others, 409 `confirm`)."""
    body = _body()
    return _about_a_person(body.get("person_id"), lambda path, person_id, by, address: accounts.sign_out_everywhere(
        path, person_id, by, address, asker=auth.person()))


@routes.get("/api/accounts/sessions")
def sessions():
    """?person=<id>: _ways_and_sessions."""
    person_id = _asked_number("person", request.args.get("person"))
    if person_id is None:
        return responses.error(400, "Say whose: ?person=<id>.")
    try:
        return jsonify({"success": True, **_ways_and_sessions(person_id)})
    except Unavailable as e:
        return _unavailable(e)


@routes.post("/api/accounts/sessions/end")
def end_session():
    """{"person_id", "id", "created_at"}: that one session ended, the asker's own included. Another of the admin's own,
    at the remote door, asks what `/api/account/sessions/end` asks (accounts._may_end_others, 409 `confirm`). Changed: 0
    when it had ended already."""
    body = _body()
    person_id, session_id, created_at = body.get("person_id"), body.get("id"), body.get("created_at")
    if not responses.is_row_id(session_id) or not isinstance(created_at, str):
        return responses.error(400, NAME_A_SESSION)
    return _about_a_person(
        person_id, lambda path, person_id, by, address: accounts.end_session(
            path, person_id, session_id, created_at, by, address, asker=auth.person(),
            token=request.cookies.get(auth.COOKIE)))


@routes.post("/api/accounts/passkeys/remove")
def remove_passkey():
    """{"person_id", "id"}: that one passkey removed, no session ended; their last way in is refused. The admin's own, at
    the remote door, asks what `/api/passkeys/remove` asks (accounts._may_remove_passkey, 409 `confirm`). Changed: 0
    when it is gone already."""
    body = _body()
    person_id, passkey_id = body.get("person_id"), body.get("id")
    if not responses.is_row_id(passkey_id):
        return responses.error(400, responses.NAME_A_PASSKEY)
    return _about_a_person(
        person_id, lambda path, person_id, by, address: accounts.remove_passkey(
            path, person_id, passkey_id, by, address, asker=auth.person()))


@routes.get("/api/accounts/events")
def events():
    """The newest EVENTS_SHOWN events, newest first: id, at, person_id, kind, address, detail, door; narrowed by
    ?person=, ?kind=, ?door= and ?days=, and by ?before=<id> the next ones older, `more` when there are. Of
    all kept, whatever was asked: `doors_since`, when the oldest that holds a door was, and `kinds`, theirs; `kept_days`,
    how long an event is kept (accounts.EVENTS_KEPT), which the page says. None yet when nobody has an account."""
    path = auth.accounts_file()
    narrowed = {"person_id": _asked_number("person", request.args.get("person")), "kind": request.args.get("kind") or None,
                "door": request.args.get("door") or None, "days": _asked_number("days", request.args.get("days")),
                "before": _asked_number("before", request.args.get("before"))}
    try:
        known = accounts.has_people(path)
        found = accounts.events(path, newest=EVENTS_SHOWN + 1, **narrowed) if known else []
        since, kinds = (accounts.doors_since(path), accounts.event_kinds(path)) if known else (None, [])
    except Unavailable as e:
        return _unavailable(e)
    return jsonify({"success": True, "doors_since": since, "kinds": kinds, "kept_days": accounts.EVENTS_KEPT.days,
                    "more": len(found) > EVENTS_SHOWN, "events": [
        {"id": event_id, "at": at, "person_id": person_id, "kind": kind, "address": address, "detail": detail,
         "door": door} for at, person_id, kind, address, detail, door, event_id in found[:EVENTS_SHOWN]]})
