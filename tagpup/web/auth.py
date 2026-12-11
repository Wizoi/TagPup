"""Who is asking at the remote door, and what each route needs of them (docs/plans/logins-roles-and-public-access.md,
"Where each piece is wired" and "The request's path, in order").

`Door` is a WSGI middleware outside the library's (tagpup.web.libraries.LibraryFromUrl) and inside the drain's gate
(tagpup.web.lifecycle): at the remote door it reads the session cookie through the accounts service, answers 401 to a
request with no session unless its route is `public`, and answers a library the person has no grant for 404 exactly
as an unknown library, so no library file is opened, migrated or settled for a stranger. It sets
`environ[PERSON]`: the signed-in Person, or None at the local door, where this PC is trusted as before.

`NEEDS` is the one table of what each route needs at the remote door, by (rule, method): `public`, `view`,
`contribute` or `admin`; `require`, a before_request hook right after tagpup.web.security.guard, holds the person's
role in the URL's library to it. A rule not in it is refused 403 there; one naming no library is refused unless it is
in LIBRARY_FREE. Cut 3a classifies what a viewer's grid, Today, the photo panel and the phone page read; cut 3b the
rest. The local door asks none of this.

Identity is the session cookie alone: no header an identity add-on would read (tagpup.web.identity) is looked at.
"""
import json
import logging
import os
import urllib.parse

from flask import Blueprint, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.http import parse_cookie

from tagpup import config as tagpup_config
from tagpup import launcher
from tagpup.core.result import Unavailable
from tagpup.services import accounts
from tagpup.web import responses, security

logger = logging.getLogger(__name__)

#: Where Door puts the person signed in: a tagpup.services.accounts.Person at the remote door, None at the local one.
PERSON = "tagpup.person"
#: The session cookie: `__Host-` so a browser takes it only Secure, for this host, at Path=/.
COOKIE = "__Host-tagpup"
#: The header only web/common/api.js sends; a form of another site cannot (the plan's "CSRF").
PAGE_HEADER = "X-TagPup"

UNAVAILABLE = "Sign-in is unavailable"
SIGN_IN_FIRST = "Sign in first"
NOT_OFFERED = "This is not offered away from this PC"
NAME_A_LIBRARY = "Name a library"
NOT_YOUR_ROLE = "Your role in this library does not allow this"
NOT_FROM_A_PAGE = "A change is sent by TagPup's own pages only"

PUBLIC, VIEW, CONTRIBUTE, ADMIN = "public", "view", "contribute", "admin"
#: The role a need asks for at least, and each role's rank.
_ROLE = {VIEW: accounts.VIEWER, CONTRIBUTE: accounts.CONTRIBUTOR, ADMIN: accounts.ADMIN}
_RANK = {accounts.VIEWER: 1, accounts.CONTRIBUTOR: 2, accounts.ADMIN: 3}

#: The headers every remote-door answer carries: its own pages' code only, never in a frame, no address sent on.
HARDENING = (
    ("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                                "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; "
                                "form-action 'self'; frame-ancestors 'none'"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
)


def _each(need, rules, method="GET"):
    return {(rule, method): need for rule in rules.split()}


#: The pages' own files: their code, style and icons, the same for every library; no photo, path or name.
_PAGE_FILES = ("/ /index.html /style.css /<name>.js /mobile.html /mobile.css /manifest.webmanifest "
               "/mobile-icon-192.png /mobile-icon-512.png /mobile-icon-maskable-512.png")

#: What each route needs at the remote door, by (rule, method). Anything else is refused there.
NEEDS = {
    # The sign-in and welcome pages, their code, and the shared code, style, fonts and icons they load.
    **_each(PUBLIC, "/signin /welcome /signin/<name>.js /signin/<name>.css /common/<name>.js /common/<name>.css "
                    "/common/fonts/<name>.woff2 /common/icons/<name>.ico /common/icons/<name>.png "
                    "/common/icons/<name>.svg"),
    **_each(PUBLIC, "/api/signin /api/welcome", "POST"),
    **_each(VIEW, _PAGE_FILES),
    # Who is signed in, the libraries they are granted, and what a value may be.
    **_each(VIEW, "/api/me /api/databases /api/rules"),
    **_each(VIEW, "/api/signout", "POST"),
    # A viewer's grid, Today, the photo panel and the phone page: reads.
    **_each(VIEW, "/api/library/cards /api/library/covers /api/library/find "
                  "/api/library/ids /api/library/navigator /api/library/photo /api/photo-file /api/photo-thumb "
                  "/api/video-file /api/clip/convert-plan /api/face-crop /api/photo-faces /api/face-matches "
                  "/api/people /api/tags /api/today /api/today/cloud"),
    **_each(VIEW, "/api/library/ids /api/library/selection/tally", "POST"),
    # On This Day's hidden list is the admin's, to see as much as to change (the plan's "Roles and what each may
    # do"). The Folders tab's branches read the disk by path: not offered here (the plan's review, row 10).
    **_each(ADMIN, "/api/today/hidden"),
    **_each(ADMIN, "/api/today/hide /api/today/unhide", "POST"),
}

#: The rules a signed-in person may ask naming no library: the pages' files (a page picks its library) and who they
#: are. Every other rule at the remote door names one.
LIBRARY_FREE = frozenset(_PAGE_FILES.split() + ["/api/me", "/api/databases", "/api/rules", "/api/signout"])


def need_of(rule, method):
    """What `rule` asked by `method` needs at the remote door, or None: not offered there. HEAD is GET's."""
    return NEEDS.get((rule, "GET" if method == "HEAD" else method))


def person():
    """The person signed in for this request at the remote door; None at the local door."""
    return request.environ.get(PERSON)


def accounts_file():
    """The home's accounts file (tagpup.services.accounts.file_in)."""
    return accounts.file_in(tagpup_config.data_dir())


def client_address(environ):
    """The client's address as the proxy on this PC reports it: the rightmost X-Forwarded-For entry, the one that
    proxy appended (cloudflared, tailscale serve and a reverse proxy all append). For the sign-in limits and the events
    only, never for trust; None when there is none. Not read, every sign-in would share one address's limit, so one
    stranger's twenty failures would refuse everyone (the plan's review, row 8)."""
    entries = [entry.strip() for entry in environ.get("HTTP_X_FORWARDED_FOR", "").split(",") if entry.strip()]
    return entries[-1] if entries else None


def _answer(start_response, status, body, kind="application/json", headers=()):
    data = body.encode("utf-8")
    start_response(status, [("Content-Type", kind), ("Content-Length", str(len(data))), *headers])
    return [data]


def _error(start_response, status, sentence):
    return _answer(start_response, status, json.dumps({"success": False, "error": sentence}))


class Door:
    """WSGI: who is asking at the door `door`, before `inner` (a LibraryFromUrl) opens a library. `app` is the Flask app
    whose routes NEEDS classifies."""

    def __init__(self, inner, app, door):
        if door not in security.DOORS:
            raise ValueError("door is %s, not %r" % (" or ".join(security.DOORS), door))
        self.inner, self.app, self.door = inner, app, door

    def __call__(self, environ, start_response):
        environ[PERSON] = None
        if self.door == security.LOCAL_DOOR:
            return self.inner(environ, start_response)
        return self._remote(environ, start_response)

    def _rule(self, path, method):
        try:
            rule, _args = self.app.url_map.bind("door").match(path, method=method, return_rule=True)
        except HTTPException:
            return None
        return rule.rule

    def _remote(self, environ, start_response):
        # The Host first: a request for a name that is not this door's reads nothing (security.guard says it again).
        problem = security.refusal(environ.get("HTTP_HOST", ""), environ.get("HTTP_ORIGIN"), security.remote_hosts())
        if problem:
            return _answer(start_response, "403 FORBIDDEN", problem, "text/plain; charset=utf-8")
        method = environ.get("REQUEST_METHOD", "GET")
        if method not in ("GET", "HEAD") and environ.get("HTTP_X_TAGPUP") != "1":
            return _error(start_response, "403 FORBIDDEN", NOT_FROM_A_PAGE)
        path = environ.get("PATH_INFO") or "/"
        named = self.inner.named_in(path)
        rule = self._rule(named[1] if named else path, method)
        need = need_of(rule, method) if rule else None
        token = parse_cookie(environ).get(COOKIE)
        place = accounts_file()
        try:
            if token:
                who = accounts.session(place, token)
            elif not os.path.isfile(place):   # unbounded: the home's accounts file, not a photo
                raise Unavailable("the accounts file is not there")
            else:
                who = None
        except Unavailable as e:
            logger.warning("%s: %s", UNAVAILABLE, e)
            return _error(start_response, "503 SERVICE UNAVAILABLE", UNAVAILABLE)
        if who is None and need != PUBLIC:
            return self._sign_in_first(environ, start_response)
        if named and (who is None or who.role_in(self.inner.file_name(named[0])) is None):
            return self.inner.no_such_library(start_response, named[0])
        environ[PERSON] = who
        return self.inner(environ, start_response)

    @staticmethod
    def _sign_in_first(environ, start_response):
        """401: the API's JSON error (web/common/api.js goes to the sign-in page), a page sent to /signin?next=."""
        path = environ.get("PATH_INFO") or "/"
        if "/api/" in path + "/" or environ.get("REQUEST_METHOD") not in ("GET", "HEAD"):
            return _error(start_response, "401 UNAUTHORIZED", SIGN_IN_FIRST)
        asked = environ.get("SCRIPT_NAME", "") + path
        if environ.get("QUERY_STRING"):
            asked += "?" + environ["QUERY_STRING"]
        return _answer(start_response, "302 FOUND", "", "text/plain; charset=utf-8",
                       [("Location", "/signin?next=" + urllib.parse.quote(asked, safe=""))])


class Dressed:
    """WSGI, outermost at the remote door, outside the drain's gate: every answer, the gate's own 503 included, carries
    HARDENING, and the version answering (X-TagPup-Version, the launcher's) is told only to a person signed in: the
    repository is public, so a version names the code a stranger faces."""

    def __init__(self, inner):
        self.inner = inner

    def __call__(self, environ, start_response):
        def dressed(status, headers, exc_info=None):
            have = {name.lower() for name, _ in headers}
            if environ.get(PERSON) is None:
                headers = [(name, value) for name, value in headers if name.lower() != launcher.VERSION_HEADER.lower()]
            headers = list(headers) + [(name, value) for name, value in HARDENING if name.lower() not in have]
            return start_response(status, headers, exc_info) if exc_info else start_response(status, headers)
        return self.inner(environ, dressed)


def may_be_someone(environ):
    """Does a request at the remote door carry a session cookie at all? One that does not is a stranger's, and is not
    somebody using the app (tagpup.web.lifecycle's quiet moment), so a scanner at the public name delays no update."""
    return bool(parse_cookie(environ).get(COOKIE))


def require():
    """before_request, right after security.guard: at the remote door the route's NEEDS against the person's role in
    the URL's library; refused 403 with a sentence, nothing done. The local door asks nothing."""
    if security.door() != security.REMOTE_DOOR or request.url_rule is None:
        return None   # no such route: Flask answers it
    need = need_of(request.url_rule.rule, request.method)
    if need is None:
        return responses.error(403, NOT_OFFERED)
    if need == PUBLIC:
        return None
    who = person()
    library = request.environ.get("tagpup.library")
    if library is None:
        if request.url_rule.rule not in LIBRARY_FREE:
            return responses.error(403, NAME_A_LIBRARY)
        role = accounts.ADMIN if who.is_admin else accounts.VIEWER
    else:
        role = who.role_in(os.path.basename(library.path))
    if _RANK[role] < _RANK[_ROLE[need]]:
        return responses.error(403, NOT_YOUR_ROLE)
    return None


# ---- The remote door's own routes: who is signed in, signing in and out, an invite accepted -----------------------

routes = Blueprint("auth", __name__)


def _body():
    """The request's JSON object; anything else (a list, a number, none) is an empty one."""
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _signed_in(result, keep):
    """A signed-in Result answered with its session cookie; a refusal with its sentence."""
    if result.refused:
        return responses.refused(result)
    reply = jsonify({"success": True})
    reply.set_cookie(COOKIE, result.details["token"], max_age=int(accounts.LONG_SESSION.total_seconds()) if keep else None,
                     path="/", secure=True, httponly=True, samesite="Lax")
    return reply


def _unavailable(error):
    logger.warning("%s: %s", UNAVAILABLE, error)
    return responses.error(503, UNAVAILABLE)


@routes.get("/api/me")
def me():
    """Who is signed in: login, display name, whether admin, and their role in each library they are granted (the
    library's file name)."""
    who = person()
    return jsonify({"success": True, "login": who.login, "display_name": who.display_name, "admin": who.is_admin,
                    "roles": dict(who.roles)})


@routes.post("/api/signin")
def sign_in():
    """A session for {"login", "password", "keep"}: its cookie set, `keep` for 30 days, else for the browser's
    session. Every failure says one sentence (accounts.FAILED)."""
    body = _body()
    keep = body.get("keep") is True
    try:
        result = accounts.sign_in(accounts_file(), str(body.get("login") or ""), str(body.get("password") or ""),
                                  security.REMOTE_DOOR, keep=keep, user_agent=request.headers.get("User-Agent"),
                                  address=client_address(request.environ))
    except Unavailable as e:
        return _unavailable(e)
    return _signed_in(result, keep)


@routes.post("/api/welcome")
def welcome():
    """An invite accepted: {"token", "password"}, the person's password set and their session's cookie set."""
    body = _body()
    try:
        result = accounts.accept_invite(accounts_file(), str(body.get("token") or ""), str(body.get("password") or ""),
                                        security.REMOTE_DOOR, user_agent=request.headers.get("User-Agent"),
                                        address=client_address(request.environ))
    except Unavailable as e:
        return _unavailable(e)
    return _signed_in(result, False)


@routes.post("/api/signout")
def sign_out():
    """This browser's session ended and its cookie cleared. Changed: the sessions ended (0 or 1)."""
    try:
        result = accounts.sign_out(accounts_file(), request.cookies.get(COOKIE))
    except Unavailable as e:
        return _unavailable(e)
    reply = jsonify({"success": True, "changed": result.changed})
    reply.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="Lax")
    return reply
