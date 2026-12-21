"""Connected accounts' routes (tagpup.services.connected_accounts; docs/plans/event-gathering.md, G1): the list, a
connection begun, its callback, one signed in again, one removed, and each service's client set on this PC.

The admin's, at this PC's door and the private remote door (tagpup.web.auth.NEEDS, ADMIN): never the public door,
which this blueprint is not registered on (tagpup.web.app) and where the admin is capped anyway. The client settings
are this PC's and that admin's, as the Users view's sign-in providers are: Google's, a way in, set at the remote door
only in the 10 minutes after a sign-in (oauth_clients.save, remove: the one writer asks it). Whose connection a request
makes is the asker's: at the remote door the admin signed in, at this PC this PC's owner (auth.acting); each route
reads, signs in again and removes only the asker's own, another admin's answering as one not there (#5402).

A connection's callback is `/api/connected/<service>/callback` at `http://localhost:<port>` (this PC) and at each
remote door's address (auth.door_addresses, the public door's left out): the address a start was asked at is the one
the service is told to send the browser back to. The callback sends the browser back to the page's `next` (a path of
this site) with `connected=<a SAID code>&service=<service>`; GET /api/connected?said=<code>&service=<service> says the
sentence. No reply carries a token, a code or a secret.
"""
import logging
import os
import urllib.parse

from flask import Blueprint, jsonify, redirect, request

from tagpup import config as tagpup_config
from tagpup.core.result import Unavailable
from tagpup.services import connected_accounts, oauth_clients
from tagpup.web import auth, responses, security

logger = logging.getLogger(__name__)
routes = Blueprint("connected", __name__)

CALLBACK = "/api/connected/%s/callback"
NO_ADDRESS = ("This address is not one a service can send the browser back to: add or sign in an account from this PC's "
              "own browser, or from the private address you sign in at.")


def _body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _data_folder():
    return tagpup_config.data_dir()


def _clients_folder():
    return os.path.dirname(auth.accounts_file())


def _asker():
    """The admin a connection is made for: the person signed in at the remote door, this PC's owner at this PC."""
    who = auth.acting()
    return None if who is None else who.id


def _unavailable(error):
    logger.warning("Connected accounts are unavailable: %s", error)
    return responses.of(error)


def _local_base():
    """This PC's address as a service sends the browser back to it: `http://localhost:<port>`, whatever name of this PC
    the request came by (the client lists localhost)."""
    port = request.host.rpartition(":")[2] if request.host.rpartition(":")[2].isdigit() else "80"
    return "http://localhost:%s" % port


def _base():
    """The address of the door the request came by, as the callback is registered at; None at a name not configured,
    and at this PC's door reached by a name not this PC's own (an allowed tailnet name), whose way back the service
    would send to a localhost the asking device does not have."""
    if security.door() == security.LOCAL_DOOR:
        return _local_base() if security.hostname_of(request.host) in security.LOCAL_HOSTS else None
    return auth.door_address()


def _int_or_none(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


@routes.get("/api/connected")
def listed():
    """{"accounts": [the asker's connections not removed, their columns but the token], "said": the sentence of `said` for
    `service` (a callback's code), or null, "can_return": whether a service can send the browser back to the door
    asked (_base, the start's own check), "no_address": NO_ADDRESS, the sentence a page says when it cannot}."""
    try:
        rows = connected_accounts.listed(_data_folder(), _asker())
    except Unavailable as e:
        return _unavailable(e)
    return jsonify({"success": True, "accounts": rows,
                    "said": connected_accounts.said(request.args.get("said"), request.args.get("service")),
                    "can_return": _base() is not None, "no_address": NO_ADDRESS})


def _begun(result):
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "url": result.details["url"]})


@routes.post("/api/connected/start")
def start():
    """{"service": "google" | "microsoft", "for_name": a typed name (absent: the
    admin's own), "next": the page's path}: {"url"} the page sends the browser to; refused 400 with a sentence."""
    body, base = _body(), _base()
    if base is None:
        return responses.error(400, NO_ADDRESS)
    for_name = body.get("for_name") if isinstance(body.get("for_name"), str) else None
    try:
        return _begun(connected_accounts.begin(
            _data_folder(), _asker(), body.get("service"), lambda service: base + CALLBACK % service,
            for_name=for_name, next_path=body.get("next")))
    except Unavailable as e:
        return _unavailable(e)


@routes.post("/api/connected/sign-in-again")
def sign_in_again():
    """{"id": a connection's id, "next"}: {"url"} to sign that account in again; the same account must come back."""
    body, base = _body(), _base()
    account_id = _int_or_none(body.get("id"))
    if base is None:
        return responses.error(400, NO_ADDRESS)
    if account_id is None:
        return responses.error(400, connected_accounts.NO_SUCH)
    try:
        return _begun(connected_accounts.begin(
            _data_folder(), _asker(), None, lambda service: base + CALLBACK % service, account_id=account_id,
            next_path=body.get("next")))
    except Unavailable as e:
        return _unavailable(e)


@routes.get("/api/connected/<service>/callback")
def callback(service):
    """Back from the service: {"state", "code"} or its "error". The browser sent on to the page that began it with
    `connected=<code>&service=<service>` (connected_accounts.SAID), whether it was connected or not."""
    args = request.args
    try:
        result = connected_accounts.finish(_data_folder(), _asker(), service, args.get("state"), args.get("code"),
                                           args.get("error"))
        code, next_path = result.details["said"], result.details["next"]
    except Unavailable as e:
        logger.warning("Connected accounts are unavailable: %s", e)
        code, next_path = "failed", connected_accounts.SETTINGS_PAGE
    # The one place `next` is held to a path of this site: what the page sent is kept as it came.
    target, hash_mark, fragment = auth.same_site_path(next_path).partition("#")
    query = urllib.parse.urlencode({"connected": code, "service": service
                                    if service in connected_accounts.SERVICES else ""})
    return redirect(target + ("&" if "?" in target else "?") + query + hash_mark + fragment, code=302)


@routes.post("/api/connected/remove")
def remove():
    """{"id"}: revoked at the service where it offers it, then removed, its token dropped: {"changed", "revoked",
    "said": a sentence when it could not be revoked there, or null}. Refused 400, nothing changed, when the service did
    not answer the revocation."""
    account_id = _int_or_none(_body().get("id"))
    if account_id is None:
        return responses.error(400, connected_accounts.NO_SUCH)
    try:
        result = connected_accounts.remove(_data_folder(), _asker(), account_id)
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed, "revoked": result.details.get("revoked", False),
                    "said": result.details.get("said")})


# --- each service's client, on this PC alone ---

def _clients_reply(changed=None):
    """{"clients": {service: {"client_id", "secret_set"}} (never the secret), "redirect_uris": {service: [the callback
    at this PC and at each remote door's address but the public one]}}, with `changed` after a write."""
    try:
        clients = oauth_clients.shown(_clients_folder(), connected_accounts.SERVICES)
    except Unavailable as e:
        return _unavailable(e)
    public = auth.public_address()
    bases = [_local_base()] + [address for address in auth.door_addresses() if address != public]
    reply = {"success": True, "clients": clients,
             "redirect_uris": {service: [base + CALLBACK % service for base in bases]
                               for service in connected_accounts.SERVICES}}
    if changed is not None:
        reply["changed"] = changed
    return jsonify(reply)


@routes.get("/api/connected/clients")
def clients():
    """Each service's client set on this PC, as _clients_reply."""
    return _clients_reply()


@routes.post("/api/connected/clients")
def save_client():
    """{"service", "client_id", "client_secret"}: set, trimmed; an empty secret keeps the one set. Google's client is
    the one its sign-in uses too, refused at the remote door as the sign-in providers' save is. _clients_reply's with
    `changed`."""
    body = _body()
    try:
        result = oauth_clients.save(_clients_folder(), body.get("service"), body.get("client_id"),
                                    body.get("client_secret"), asker=auth.person(),
                                    accounts_file=auth.accounts_file())
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return _clients_reply(result.changed)


@routes.post("/api/connected/clients/remove")
def remove_client():
    """{"service"}: its client removed (Google's ends its sign-in too, refused as the save is). _clients_reply's with
    `changed` (0: not set)."""
    try:
        result = oauth_clients.remove(_clients_folder(), _body().get("service"), asker=auth.person(),
                                      accounts_file=auth.accounts_file())
    except Unavailable as e:
        return _unavailable(e)
    if result.refused:
        return responses.refused(result)
    return _clients_reply(result.changed)

