"""Connected accounts: an admin's connections to a family member's (or their own) Google Photos and OneDrive, which the
event gathering's sources read (docs/plans/event-gathering.md, G1).

A connection is made by an OAuth code flow with PKCE run by TagPup (`begin`, then `finish` at the callback): the
admin is sent to the service with a state and a verifier's challenge, picks an account there and allows reading, and
comes back with a code, exchanged here with the service's client (tagpup.services.oauth_clients, the client set on
this PC, the one Google's sign-in uses too) for an access token and a refresh token. Who the account is comes from the
service itself, asked with that token (Google's userinfo, Microsoft Graph's /me): its stable id (`service_account_id`)
and the address it shows. Each connection records its admin (`owner_person_id`) and whose account it is: a person of
the accounts file picked, or a typed name for one who has none; the admin's own when neither is given. A connection
is its admin's own (#5402; DECISIONS 2026-12-19): each look at one names the admin asking (`listed`, `connection`,
`begin` signing one in again, `choose_folder`, `remove`), and another admin's answers exactly as one not there; a
gathering's source names whose its connection is (`whose`) and never another admin's account. An admin lowered or
turned off loses theirs (`remove_every`, from tagpup.services.accounts once its write commits). An admin holds
several of one service; the same account connected again by the same admin is that connection signed in again, but a
OneDrive one's: a connection scans one folder of its account, chosen once after signing in (`choose_folder`; its Camera
Roll first offered), so the account connected again is a new connection for another folder (DECISIONS 2026-12-19), and
one whose folder is still to choose is signed in again rather than made twice.

The state of a connection begun is kept in this process (`_ceremonies`), for CEREMONY_SECONDS, and used once: a second
callback with one state, one after a restart, or one of another admin's ceremony is refused and stores nothing.

Signing one in again must bring back the same account at the service; another is refused with a sentence and stores
nothing. Removing one revokes its token at the service where the service offers it (Google; Microsoft offers an app no
revocation of one token), then marks it removed and drops the token. Nothing else is ever changed at a service: the
scopes asked are read-only (SCOPES).

A source asks `access_token` for a token to read with: refreshed when it is about to expire, the refreshed one kept; a
refresh the service refuses as `invalid_grant` (revoked, expired, the password changed) marks the connection
needs_sign_in and raises NotUsable with a sentence. Tokens are kept sealed (tagpup.core.sealing: by the key file,
on Windows and off it; a token an older TagPup sealed by DPAPI is one to sign in again), each for its connection's id, so the gather file copied
elsewhere opens none and a token copied to another connection opens nothing there; a token that cannot be opened here
is a connection to sign in again. With no key to seal with (sealing.refusal), a connection is refused before it
begins, with the sentence why, and a token is never read or stored plain: a key gone meanwhile is sealing.NoKey, an
Unavailable, and marks nothing. No reply, log line or error carries a token, a code or a secret.
"""
import base64
import datetime
import hashlib
import json
import logging
import os
import secrets
import sqlite3
import threading
import time
import urllib.parse
from typing import NamedTuple, Optional

from tagpup.core import sealing
from tagpup.core.result import NotFound, Refused, Result, Unavailable
from tagpup.services import accounts, https_json, oauth_clients
from tagpup.store import connected_accounts as store
from tagpup.store import gather

logger = logging.getLogger(__name__)

GOOGLE, MICROSOFT = "google", "microsoft"
#: The services an account is connected at, by the name in their routes.
SERVICES = (GOOGLE, MICROSOFT)
LABELS = {name: oauth_clients.LABELS[name] for name in SERVICES}
#: Google's Photos Picker scope: what a person picks, read-only (the Library API reads only app-made items).
PICKER_SCOPE = "https://www.googleapis.com/auth/photospicker.mediaitems.readonly"
#: What each service is asked for: read-only, and a refresh token (Google's `access_type=offline`, Microsoft's
#: `offline_access`).
SCOPES = {GOOGLE: "openid email " + PICKER_SCOPE, MICROSOFT: "Files.Read offline_access User.Read"}
#: The Microsoft tenant a connection is asked at: the owner's Azure app is registered for personal accounts only
#: (owner, 2026-12-15), which answers at `consumers` alone.
MICROSOFT_TENANT = "consumers"
#: Each service's addresses.
ENDPOINTS = {
    GOOGLE: {"authorize": "https://accounts.google.com/o/oauth2/v2/auth",
             "token": "https://oauth2.googleapis.com/token",
             "me": "https://openidconnect.googleapis.com/v1/userinfo",
             "revoke": "https://oauth2.googleapis.com/revoke"},
    MICROSOFT: {"authorize": "https://login.microsoftonline.com/%s/oauth2/v2.0/authorize" % MICROSOFT_TENANT,
                "token": "https://login.microsoftonline.com/%s/oauth2/v2.0/token" % MICROSOFT_TENANT,
                "me": "https://graph.microsoft.com/v1.0/me",
                "revoke": None},
}
#: What the authorization request adds for each: Google issues a refresh token only with offline access and consent
#: asked each time; both offer their account chooser.
_ASKED = {GOOGLE: {"access_type": "offline", "prompt": "consent select_account"},
          MICROSOFT: {"prompt": "select_account"}}

#: How long a connection begun waits for its callback, in seconds.
CEREMONY_SECONDS = 600
#: A token this close to its expiry is refreshed before it is given, in seconds.
EARLY = 120
#: Where a callback with no ceremony to name its page sends the browser (none begun, used already, or lost to a
#: restart): Admin's Sign-in and doors, whose Connected accounts says what happened (web/workbench/connected.js).
CLIENTS_PAGE = "/workbench/#admin/people/signin"
#: The longest typed name of whose account it is.
MOST_NAME = 100
#: The services whose connection scans one folder of the account, chosen once (`choose_folder`).
FOLDERED = (MICROSOFT,)
#: The longest folder name kept, as the folder chooser showed it.
MOST_FOLDER_NAME = 255

#: The sentence of each way a connection's callback ends (`said`), by its code in the page's address.
SAID = {
    "connected": "The %s account is connected.",
    "signed-in-again": "The %s account is signed in again.",
    "already-connected": "That %s account was connected already: it is signed in again.",
    "different-account": "That was a different %s account. Sign in again as the account this connection is for, or "
                         "add the other one as a new connection.",
    "no-photos": "%s was not allowed to share photos. Add the account again and tick the photos box.",
    "cancelled": "The %s sign-in was cancelled. Nothing was connected.",
    "expired": "That %s sign-in took too long, or the server restarted meanwhile. Add the account again.",
    "gone": "That %s connection was removed meanwhile. Add the account again.",
    "away": "%s did not answer. Try again in a moment.",
    "failed": "The %s account could not be connected. Try again.",
}

NO_SERVICE = "Only Google and Microsoft accounts are connected."
NO_ADMIN = "Make the admin account first: a connection is an admin's."
NO_CLIENT = "Set the %s client on this PC first."
NO_SUCH = "That connection is not there any more."
NOT_A_NAME = "Type the name of whose account it is, up to %d characters." % MOST_NAME
AWAY = "%s did not answer, so nothing was removed. Try again in a moment."
NOT_REVOKED = ("Removed. %s offers no way for an app to revoke its access: to end it there too, remove TagPup from the "
               "account's app permissions.")
NOT_CONFIRMED = ("Removed here, but %s did not confirm its access was revoked: to end it there too, remove TagPup from "
                 "the account's app permissions.")
NEEDS_SIGN_IN = "The %s account %s needs to be signed in again."
#: What a reader of a service says of a connection to sign in again (a Picker session asked for, a gathering's fetch).
#: Each says where the accounts are set right: Your accounts, the gear on a gathering's Select step (connections-per-admin
#: C2; Settings keeps only the services' clients).
REFUSED_SIGN_IN = ("%s refused this account's sign-in: sign it in again in Your accounts, the gear on a gathering's Select "
                   "step, then try again.")
NOT_SET = "The %s client is not set on this PC."
NOT_CONNECTED = ("That connection is not there: add the account again in Your accounts, the gear on a gathering's "
                 "Select step.")
WRONG_SERVICE = "That connection is not one of %s."
FOLDER_KEPT = "This connection's folder is chosen already: for another folder, connect the account again."
SAME_FOLDER = "This account is connected for that folder already."
NO_FOLDER_NAME = "Send the folder's name as the folder chooser showed it, up to %d characters." % MOST_FOLDER_NAME


class NotUsable(Exception):
    """A connection that gives no token: it needs signing in again, or its client is not set. The sentence says which;
    never a token."""


class RefusedTwice(NotUsable):
    """The service answered 401 to the connection's token and again to it refreshed (`asked`): now marked to sign in
    again. No sentence of its own: the reader says REFUSED_SIGN_IN with its service's name."""


_ceremonies = {}   # state -> what the callback needs; used once
_ceremonies_lock = threading.Lock()
_refresh_locks = {}   # account id -> its lock: one refresh of a token at a time in this process
_refresh_locks_lock = threading.Lock()


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _gather_file(data_folder):
    return gather.file_in(data_folder)


def _clients_folder(data_folder):
    return os.path.dirname(accounts.file_in(data_folder))


def said(code, service):
    """The sentence of a callback's `code` (SAID) for `service`; None for a code there is none of."""
    if code not in SAID or service not in SERVICES:
        return None
    return SAID[code] % LABELS[service]


def forget():
    """Every connection begun and not finished forgotten, as a restart does."""
    with _ceremonies_lock:
        _ceremonies.clear()


# --- a service, over HTTPS ---

def _ask(url, form=None, bearer=None):
    """(HTTP status, the JSON object answered, {} for none) of a request to a service (https_json.ask). Unavailable
    when it does not answer, or answers 5xx."""
    status, answer = https_json.ask(url, form, bearer)
    return status, answer or {}


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _client(data_folder, service):
    """The service's client set on this PC, or None."""
    return oauth_clients.configured(_clients_folder(data_folder)).get(service)


def _held(answer, kept_refresh=None):
    """What is kept of a token answer: its access token, refresh token (the one kept when the answer brings none, as
    Google's refresh does not) and when the access token expires (epoch seconds)."""
    return {"access_token": answer.get("access_token"), "refresh_token": answer.get("refresh_token") or kept_refresh,
            "expires_at": time.time() + float(answer.get("expires_in") or 0)}


def _sealed(held, account_id):
    """`held` sealed for the gather file's connection `account_id`. sealing.NoKey when there is no key to seal with."""
    return sealing.seal(json.dumps(held).encode("utf-8"), sealing.CONNECTED_ACCOUNT, str(account_id))


def _opened(sealed, account_id):
    """What _sealed sealed for `account_id`; None when it cannot be opened here (another key, an older TagPup's DPAPI,
    or another connection's) or is not one. sealing.NoKey when there is no key to open with."""
    try:
        held = json.loads(sealing.unseal(sealed, sealing.CONNECTED_ACCOUNT, str(account_id)).decode("utf-8"))
    except (sealing.Unsealable, ValueError, TypeError):
        return None
    return held if isinstance(held, dict) else None


# --- connecting ---

def begin(data_folder, owner_person_id, service, redirect_uri_of, for_name=None, account_id=None, next_path="/"):
    """A connection begun for the admin `owner_person_id`: to `service` for a new connection (whose account it is: the
    typed `for_name`, or the admin's own when none), or the connection `account_id`
    signed in again (its service is the connection's). Result: refused with a sentence, or details["url"], where the
    browser is sent; the callback at `redirect_uri_of(service)` finishes it. Unavailable when the gather, accounts or
    clients file cannot be read."""
    result = Result(attempted=1)
    if owner_person_id is None:
        result.refuse(NO_ADMIN)
        return result
    no_key = sealing.refusal()
    if no_key:
        result.refuse(no_key)
        return result
    hint = None
    if account_id is not None:
        row = gather.read(_gather_file(data_folder), lambda cursor: store.one(cursor, account_id, owner_person_id))
        if row is None or row["status"] == gather.REMOVED:   # another admin's too: the same answer
            result.refuse(NO_SUCH)
            return result
        service, for_person_id, for_name, hint = row["service"], None, None, row["account_name"]
        # (the connection's own whose is kept by the callback; nothing is asked here)
    elif service not in SERVICES:
        result.refuse(NO_SERVICE)
        return result
    else:
        for_person_id = None
        why = _whose_refusal(for_name)
        if why:
            result.refuse(why)
            return result
        if for_name is not None:
            for_name = for_name.strip()
        else:
            for_person_id = owner_person_id
    client = _client(data_folder, service)
    if client is None:
        result.refuse(NO_CLIENT % LABELS[service])
        return result
    state, verifier, redirect_uri = secrets.token_urlsafe(32), secrets.token_urlsafe(48), redirect_uri_of(service)
    now = time.monotonic()
    with _ceremonies_lock:
        for kept in [kept for kept, ceremony in _ceremonies.items() if ceremony["until"] <= now]:
            del _ceremonies[kept]
        _ceremonies[state] = {"owner": owner_person_id, "service": service, "for_person_id": for_person_id,
                              "for_name": for_name, "account_id": account_id, "verifier": verifier,
                              "redirect_uri": redirect_uri, "next": next_path, "until": now + CEREMONY_SECONDS}
    query = {"response_type": "code", "client_id": client["client_id"], "redirect_uri": redirect_uri,
             "scope": SCOPES[service], "state": state, **_ASKED[service],
             "code_challenge": _b64url(hashlib.sha256(verifier.encode("ascii")).digest()),
             "code_challenge_method": "S256"}
    if hint:
        query["login_hint"] = hint
    result.details["url"] = ENDPOINTS[service]["authorize"] + "?" + urllib.parse.urlencode(query)
    return result


def _whose_refusal(for_name):
    """Why the typed name cannot be whose account it is; None when it can, or when none was typed."""
    if for_name is None:
        return None
    name = for_name.strip() if isinstance(for_name, str) else ""
    if not name or len(name) > MOST_NAME or any(ord(c) < 0x20 or ord(c) == 0x7F for c in name):
        return NOT_A_NAME
    return None


def _ended(result, code, next_path=CLIENTS_PAGE):
    result.details.update({"said": code, "next": next_path})
    if code not in ("connected", "signed-in-again", "already-connected"):
        result.refuse(code)
    return result


def finish(data_folder, asker_person_id, service, state, code=None, error=None):
    """Back from the service at the callback: the ceremony of `state` used once (it must be `asker_person_id`'s and of
    `service`), `code` exchanged, who the account is asked of the service, and the connection written. Result:
    details["said"] (a SAID code; refused with it when nothing was connected) and details["next"], where to send the
    browser; details["account_id"] when connected. Unavailable when the gather or clients file cannot be read."""
    result = Result(attempted=1)
    with _ceremonies_lock:
        ceremony = _ceremonies.pop(state, None) if isinstance(state, str) else None
    if ceremony is None:
        return _ended(result, "expired")
    next_path = ceremony["next"]
    if ceremony["until"] <= time.monotonic():
        return _ended(result, "expired", next_path)
    if ceremony["service"] != service or ceremony["owner"] != asker_person_id:
        return _ended(result, "failed", next_path)
    if error or not isinstance(code, str) or not code or len(code) > 4096:
        return _ended(result, "cancelled", next_path)
    client = _client(data_folder, service)
    if client is None:
        return _ended(result, "failed", next_path)
    try:
        status, answer = _ask(ENDPOINTS[service]["token"], form={
            "grant_type": "authorization_code", "code": code, "redirect_uri": ceremony["redirect_uri"],
            "client_id": client["client_id"], "client_secret": client["client_secret"],
            "code_verifier": ceremony["verifier"]})
        if status != 200 or not isinstance(answer.get("access_token"), str):
            logger.warning("%s refused the code (%d).", LABELS[service], status)
            return _ended(result, "failed", next_path)
        if service == GOOGLE and PICKER_SCOPE not in str(answer.get("scope", "")).split():
            return _ended(result, "no-photos", next_path)
        account = _who(service, answer["access_token"])
    except Unavailable as e:
        logger.warning("%s did not answer: %s", LABELS[service], e)
        return _ended(result, "away", next_path)
    if account is None:
        return _ended(result, "failed", next_path)
    held = _held(answer)
    said_code, account_id = gather.write(_gather_file(data_folder),
                                         lambda conn: _keep(conn, ceremony, service, account, held))
    if account_id is not None:
        result.changed, result.details["account_id"] = 1, account_id
        logger.info("A %s account was connected (%s, connection %d).", LABELS[service], said_code, account_id)
    return _ended(result, said_code, next_path)


def _who(service, access_token):
    """(the account's stable id, the address it shows) as the service answers for the token; None when it does not."""
    status, me = _ask(ENDPOINTS[service]["me"], bearer=access_token)
    if status != 200:
        return None
    if service == GOOGLE:
        found, shown = me.get("sub"), me.get("email")
    else:
        found, shown = me.get("id"), me.get("mail") or me.get("userPrincipalName")
    if not isinstance(found, str) or not found or not isinstance(shown, str) or not shown:
        return None
    return found, shown


def _keep(conn, ceremony, service, account, held):
    """The connection written in one transaction, its token `held` sealed for its id: (SAID code, the connection's id,
    or None when nothing was kept). A new one is added and then given its sealed token in the same transaction."""
    found, shown = account
    if ceremony["account_id"] is not None:
        row = store.one(conn, ceremony["account_id"], ceremony["owner"])
        if row is None or row["status"] == gather.REMOVED:
            return "gone", None
        if row["service_account_id"] != found:
            return "different-account", None
        store.signed_in_again(conn, row["id"], shown, _sealed(held, row["id"]))
        return "signed-in-again", row["id"]
    foldered = service in FOLDERED   # connected again: another folder's, unless one still waits for its folder
    kept = store.found(conn, ceremony["owner"], service, found, unchosen=foldered)
    if kept is not None:
        store.signed_in_again(conn, kept, shown, _sealed(held, kept))
        return "already-connected", kept
    added = store.add(conn, ceremony["owner"], ceremony["for_person_id"], ceremony["for_name"], service, found, shown,
                      None, _now(), folder=None if foldered else "")
    store.signed_in_again(conn, added, shown, _sealed(held, added))
    return "connected", added


# --- what a page and a source read ---

def listed(data_folder, asker):
    """The connections of the admin `asker` not removed, as dicts of gather.ACCOUNT_COLUMNS (never the token): another
    admin's are not listed; [] for no asker, and when the gather file is not there yet. Unavailable when it cannot be
    read."""
    return gather.read(_gather_file(data_folder), lambda cursor: store.listed(cursor, asker), nothing=[])


def connection(data_folder, asker, account_id, service):
    """The connection `account_id` of the admin `asker` as `listed` shows it, for a source of `service` to read
    through: Refused with a sentence when it is not there, is removed, is another admin's (NOT_CONNECTED, the same
    answer) or is another service's. Unavailable when the gather file cannot be read."""
    shown = gather.read(_gather_file(data_folder), lambda cursor: store.one(cursor, account_id, asker))
    if shown is None or shown["status"] == gather.REMOVED:
        raise Refused(NOT_CONNECTED)
    if shown["service"] != service:
        raise Refused(WRONG_SERVICE % LABELS[service])
    return shown


#: Whose the connection a gathering's source reads through is, to the admin asking (`whose`): theirs, another admin's
#: (its account's address never named to them), or removed (or never there).
YOURS, ANOTHER, GONE = "yours", "another", "removed"
#: How a source of a connection not the asking admin's, and its sender, are named to them: its service and the admin who
#: connected it, as Users names them (owner, 2026-12-20: admins know each other; only the address stays hidden).
BY_ANOTHER = "%s account, connected by %s"
#: What such a source says in place of a sentence naming its account's address (one to sign in again: NEEDS_SIGN_IN).
SIGN_IN_BY_ANOTHER = "Needs signing in again by %s."
#: The connecting admin, when their name cannot be read (the accounts file unavailable, or the person gone).
SOME_ADMIN = "another admin"


class Whose(NamedTuple):
    """A connection as one admin may be told of it (`whose`): `connection` YOURS, ANOTHER or GONE; `folder`, the folder
    it scans (None removed); `yours`, whether it is the asking admin's (removed or not); `by`, the display name of the
    admin who connected it; `account_name`, kept only to hide it (`said_to`), never sent."""
    connection: str
    folder: Optional[str]
    yours: bool
    by: str
    account_name: Optional[str]


#: A connection not in the gather file: removed, nobody's.
NONE = Whose(GONE, None, False, SOME_ADMIN, None)


def admins_named(data_folder):
    """{person id: display name} of everyone in the accounts file, as Users shows them, for `whose`; {} when it cannot
    be read (each connecting admin is then SOME_ADMIN)."""
    try:
        return {person["id"]: person["display_name"] for person in accounts.people(accounts.file_in(data_folder))}
    except Unavailable as e:
        logger.warning("The admins' names are not read: %s", e)
        return {}


def whose(cursor, asker, names):
    """{connection id: Whose} of every connection, to the admin `asker`, read with `cursor`, the caller's own read of the
    gather file (tagpup.services.gatherings), each admin named from `names` (admins_named). A connection not in it is
    NONE."""
    return {account_id: Whose(GONE if status == gather.REMOVED else YOURS if owner == asker else ANOTHER,
                              None if status == gather.REMOVED else folder, owner == asker,
                              names.get(owner) or SOME_ADMIN, account_name)
            for account_id, owner, status, folder, account_name in store.whose(cursor)}


def named(known, account_id, service, name):
    """The name a source of the connection `account_id` of `service`, or its sender, is shown by to the admin `known`
    (whose's) was read for: `name` for their own connection; for another admin's, removed or not, its service and that
    admin (BY_ANOTHER), never its address: an admin sees only the accounts they set up (#5402)."""
    held = known.get(account_id, NONE)
    return name if held.yours else BY_ANOTHER % (LABELS[service], held.by)


def said_to(known, account_id, said):
    """A source's sentence as the admin `known` was read for may read it: one naming another admin's account (a sign-in
    it needs: NEEDS_SIGN_IN) is SIGN_IN_BY_ANOTHER, naming that admin; any other as it is."""
    held = known.get(account_id, NONE)
    named_there = said and not held.yours and held.account_name and held.account_name in said
    return SIGN_IN_BY_ANOTHER % held.by if named_there else said


def choose_folder(data_folder, asker, account_id, folder, folder_name):
    """The one folder the admin `asker`'s OneDrive connection `account_id` scans for every gathering, chosen once (`folder`: "" its
    Camera Roll, else a reference the source checked: tagpup.services.sources.onedrive.choose, the one caller), with its
    name as the chooser showed it. Result: changed 1 and details["account"], the connection as `listed` shows it.
    Refused with a sentence, nothing changed, for a connection not there, another admin's or not Microsoft's, one whose folder is chosen
    already (two presses at once: the second), a name too long, or the account connected for that folder already.
    Unavailable when the gather file cannot be written."""
    result = Result(attempted=1)
    if not isinstance(folder_name, str) or len(folder_name.strip()) > MOST_FOLDER_NAME:
        result.refuse(NO_FOLDER_NAME)
        return result

    def work(conn):
        row = store.one(conn, account_id, asker)
        if row is None or row["status"] == gather.REMOVED:
            return NO_SUCH
        if row["service"] not in FOLDERED:
            return WRONG_SERVICE % LABELS[MICROSOFT]
        return None if store.folder_chosen(conn, account_id, folder, folder_name.strip() if folder else "") \
            else FOLDER_KEPT
    try:
        refused = gather.write(_gather_file(data_folder), work)
    except sqlite3.IntegrityError:
        refused = SAME_FOLDER
    if refused:
        result.refuse(refused)
        return result
    result.changed = 1
    result.details["account"] = connection(data_folder, asker, account_id, MICROSOFT)
    return result


def _lock_of(account_id):
    with _refresh_locks_lock:
        return _refresh_locks.setdefault(account_id, threading.Lock())


def access_token(data_folder, account_id, refused=None):
    """A fresh access token of the connection `account_id`, for a source to read with: the one kept, or one refreshed
    when it is within EARLY of its expiry, or is `refused`, the token the service just answered 401 (the refreshed token
    kept; one refreshed meanwhile by another reader is returned as it is). Its last use is stamped. NotFound when there is no
    such connection or it was removed; NotUsable (a sentence) when it needs signing in again -- a refresh the service
    refused as invalid_grant marks it so -- or its client is not set; Unavailable when the service does not answer or
    the gather file cannot be read."""
    path = _gather_file(data_folder)
    with _lock_of(account_id):
        kept = gather.read(path, lambda cursor: store.token_of(cursor, account_id))
        if kept is None or kept[1] == gather.REMOVED:
            raise NotFound("connection %s" % account_id)
        service, status, account_name, sealed = kept
        if status == gather.NEEDS_SIGN_IN:
            raise NotUsable(NEEDS_SIGN_IN % (LABELS[service], account_name))
        held = _opened(sealed, account_id)
        if held is None or not held.get("access_token"):
            return _needs_sign_in(path, account_id, service, account_name, "its token cannot be opened here")
        if held["access_token"] != refused and float(held.get("expires_at") or 0) - EARLY > time.time():
            if not gather.write(path, lambda conn: store.used(conn, account_id, _now())):
                raise NotFound("connection %s" % account_id)
            return held["access_token"]
        return _refreshed(data_folder, path, account_id, service, account_name, held)


def _refreshed(data_folder, path, account_id, service, account_name, held):
    client = _client(data_folder, service)
    if client is None:
        raise NotUsable(NOT_SET % LABELS[service])
    if not held.get("refresh_token"):
        return _needs_sign_in(path, account_id, service, account_name, "it has no refresh token")
    status, answer = _ask(ENDPOINTS[service]["token"], form={
        "grant_type": "refresh_token", "refresh_token": held["refresh_token"], "client_id": client["client_id"],
        "client_secret": client["client_secret"]})
    if status == 200 and isinstance(answer.get("access_token"), str):
        sealed = _sealed(_held(answer, kept_refresh=held["refresh_token"]), account_id)
        if not gather.write(path, lambda conn: store.used(conn, account_id, _now(), sealed)):
            raise NotFound("connection %s" % account_id)
        return answer["access_token"]
    if answer.get("error") == "invalid_grant":
        return _needs_sign_in(path, account_id, service, account_name, "the service refused its refresh")
    raise Unavailable("%s refused the refresh (%d %s)" % (LABELS[service], status, answer.get("error", "")))


def _needs_sign_in(path, account_id, service, account_name, why):
    """The connection marked needs_sign_in; NotUsable raised with its sentence."""
    gather.write(path, lambda conn: store.needs_sign_in(conn, account_id))
    logger.warning("A %s connection (%d) needs signing in again: %s.", LABELS[service], account_id, why)
    raise NotUsable(NEEDS_SIGN_IN % (LABELS[service], account_name))


def asked(data_folder, account_id, call, bearer):
    """`call(token)`'s (status, answer), asked with the connection's token `bearer`: the one rule of a 401 to a token,
    for every reader of a service (a gathering's fetch, a Picker session). A 401 is asked once more with the token
    refreshed (it may have run out at the service first); a second marks the connection (refused_by_service) and raises
    RefusedTwice. A call sent no token (`bearer` None: an address that carries its own) is asked once, its 401 the
    caller's. NotFound and NotUsable as access_token's, for the refresh."""
    status, answer = call(bearer)
    if status != 401 or not bearer:
        return status, answer
    status, answer = call(access_token(data_folder, account_id, refused=bearer))
    if status == 401:
        refused_by_service(data_folder, account_id)
        raise RefusedTwice()
    return status, answer


def refused_by_service(data_folder, account_id):
    """The connection `account_id` marked needs_sign_in because the service answered 401 to a token that looked good
    (a listing or a download): Your accounts and the OneDrive card then offer Sign in again. Changed 1, or 0 for one not connected
    (removed, or already marked)."""
    changed = gather.write(_gather_file(data_folder), lambda conn: store.needs_sign_in(conn, account_id))
    if changed:
        logger.warning("A connection (%d) was refused by its service: it needs signing in again.", account_id)
    return changed


# --- removing ---

def remove(data_folder, asker, account_id, away_removes=False):
    """The admin `asker`'s connection `account_id` removed: its token revoked at the service where it offers revocation
    (Google), then marked removed and its token dropped. Result: changed 1, or 0 for one removed already, not there or
    another admin's (the same answer; nothing asked of the service); refused with a sentence, nothing changed, when the
    service does not answer the revocation, unless `away_removes` (remove_every): then removed all the same, not
    revoked; details["revoked"] whether it was revoked there, and details["said"], a sentence when it could not be
    (Microsoft, or a token not opened here). A token that cannot be opened for want of a key (sealing.NoKey) is one
    not opened: removed and dropped all the same, not revoked, so an admin lowered keeps none. Unavailable when the
    gather file cannot be read."""
    result = Result(attempted=1)
    path = _gather_file(data_folder)
    row = gather.read(path, lambda cursor: None if store.one(cursor, account_id, asker) is None
                      else store.token_of(cursor, account_id))
    if row is None or row[1] == gather.REMOVED:
        return result
    service, _status, _name, kept = row
    try:
        held = _opened(kept, account_id) if kept is not None else None
    except sealing.NoKey as e:
        logger.warning("A %s connection (%d) is removed with its token not opened: %s", LABELS[service], account_id, e)
        held = None
    revoke = ENDPOINTS[service]["revoke"]
    result.details["revoked"] = False
    if revoke is None:
        result.details["said"] = NOT_REVOKED % LABELS[service]
    elif held is not None and (held.get("refresh_token") or held.get("access_token")):
        try:
            status, answer = _ask(revoke, form={"token": held.get("refresh_token") or held["access_token"]})
        except Unavailable as e:
            logger.warning("%s did not answer the revocation: %s", LABELS[service], e)
            if not away_removes:
                result.refuse(AWAY % LABELS[service])
                return result
            status, answer = None, {}
        # 400 invalid_token: revoked or expired there already, which is what was asked.
        result.details["revoked"] = status == 200 or answer.get("error") == "invalid_token"
    if not result.details["revoked"] and "said" not in result.details:
        result.details["said"] = NOT_CONFIRMED % LABELS[service]   # refused there, or a token not opened here
    result.changed = gather.write(path, lambda conn: store.removed(conn, account_id))
    if result.changed:
        logger.info("A %s connection (%d) was removed; revoked there: %s.", LABELS[service], account_id,
                    result.details["revoked"])
    return result


def remove_every(data_folder, person_id):
    """Every connection of the person `person_id` removed through `remove`, its revocation asked as there but its token
    dropped whatever the service answers, or if it does not answer: an admin lowered or turned off (owner, 2026-12-20),
    asked by tagpup.services.accounts once that write has committed. Result: attempted and changed, how many;
    details["not_revoked"]: the ids of those removed whose service revokes (Google) but did not confirm it. Unavailable
    when the gather file cannot be read or written (those removed before it stay removed)."""
    result, not_revoked = Result(), []
    for row in listed(data_folder, person_id):
        one = remove(data_folder, person_id, row["id"], away_removes=True)
        result.attempted += 1
        result.changed += one.changed
        if one.changed and ENDPOINTS[row["service"]]["revoke"] is not None and not one.details["revoked"]:
            not_revoked.append(row["id"])
    result.details["not_revoked"] = not_revoked
    return result
