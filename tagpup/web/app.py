"""TagPup's Flask app, served by Waitress: one app for each door.

Every page is the one app's: TagPup's own (Home and Browse), the phone's, the Faces page (/<library>/faces/,
tagpup.web.faces_page_routes), the workbench page (/<library>/workbench/: Tags, History, Users, Settings) and the
Activity page. The Faces page was an app of its own, TagTuner, on a port of its own, until it became a page of this one
(DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP): one server, one port, one table of what each route needs.

What the app does for every request is here: refuse a request from anywhere but this machine
(tagpup.web.security), name the library the URL names (tagpup.web.libraries), serve
its page's files, and log every request slower than a second and every one that
failed, with its traceback, to the requests log (tagpup.logs). Each concern's routes are
its own blueprint. Every request passes the process's gate (tagpup.web.lifecycle), which counts it while in
flight and turns it away while the server moves onto a new version.

The app is made once for each door (`door`; docs/plans/logins-roles-and-public-access.md, "Two doors"): the local door
on this PC's port; the remote door on a port of its own (tagpup_web.REMOTE_PORT), bound on loopback for a proxy on this
PC (in a container, on TagPup's address there, for its own sidecar: docs/INVARIANTS.md), where a person
signs in (tagpup.web.auth) and the sign-in pages are served. `by_port` hands each request to its
port's app, so no route asks which door it is on, and counts what each remote door and each person there has in
flight, a request past a share waiting its turn. This PC's door is served by a Waitress server of its own and the remote
doors by another (`server`), so this PC's pages keep their connections and their threads whatever arrives at the private
and public addresses: a request waiting its turn there, or a remote browser's idle connection, holds the remote
server's, never this PC's.
"""
import collections
import errno
import gzip
import logging
import os
import socket
import threading
import time

import waitress
import waitress.server
from flask import Flask, Response, abort, g, request
from waitress import wasyncore
from werkzeug.wsgi import ClosingIterator

from tagpup import config as tagpup_config
from tagpup.core import actor, serving
from tagpup.core.result import Unavailable
from tagpup.logs import REQUESTS
from tagpup.services import accounts, usage
from tagpup.web import (account_routes, accounts_routes, activity_routes, auth, bytes_served, connected_routes, gather_routes, face_routes, faces_page_routes, folder_routes, history_routes,
                        photo_face_routes, libraries, lifecycle as lifecycles, name_faces_routes, responses, roots_gate,
                        roots_ingress, roots_routes, rules_routes, security, settings_routes, state, sync_routes, tagpup_routes,
                        taxonomy_routes, usage_routes, workbench_routes,
                        album_routes, collections_routes, drop_routes, share_routes)

logger = logging.getLogger(__name__)
requests_log = logging.getLogger(REQUESTS)

#: The page's folder, beside the package in the code folder (tagpup.config knows
#: where that is), and the modules the pages share, served to each at common/.
PAGE = os.path.join("web", "tagpup")
COMMON = "common"
#: The largest request body the remote door's apps read, in bytes; a larger one is answered 413 by Flask before any
#: route reads it (#4463), once Waitress has taken it in (MOST_BODY bounds that). The largest a page sends there is a
#: bulk edit of 5,000 photos named by path: 733 KB of the 5,000 longest paths in the largest library, counted
#: 2026-12-12 (its 60,403 ids are 412 KB). The one upload, a drop link's (tagpup.web.drop_routes), comes in chunks
#: of at most drop.MOST_CHUNK (1 MiB), below it: a phone's video is many requests, never one larger body. This PC's own
#: door reads up to MOST_BODY.
MOST_REMOTE_BODY = 2 * 1024 * 1024
#: The largest request body the server takes in at all, on either door, in bytes: Waitress answers a larger one 413
#: before it is spooled (its own default is 1 GiB, spooled to disk before any app runs). Every body a page, the
#: launcher's hand-over or a provider's sign-in sends is JSON or a form, but a drop link's chunk (at most 1 MiB of a
#: guest's file, tagpup.services.sources.drop.MOST_CHUNK), and the CLI and MCP server send none. The largest is a bulk edit of 5,000 photos by path, 733 KB in the largest library (counted 2026-12-12);
#: a whole library of 60,403 photos named by its longest path (224 characters) would be 14 MB. 64 MB is margin above it.
MOST_BODY = 64 * 1024 * 1024
#: The remote door's sign-in and welcome pages, beside the apps' pages (web/signin/), served at /signin and /welcome,
#: and the signed-in person's passkeys at /passkeys.
SIGNIN = "signin"
#: The remote door's own pages: signing in, an invite, and what this site is and keeps (the homepage, privacy policy
#: and terms a sign-in provider such as Google asks a published app for), which anyone may open; and the signed-in
#: person's own account, /account, and their passkeys, /passkeys (tagpup.web.auth.NEEDS says which is whose).
SIGNIN_PAGES = {"/signin": "index.html", "/welcome": "welcome.html", "/account": "account.html", "/about": "about.html",
                "/privacy": "privacy.html", "/terms": "terms.html", "/help": "help.html",
                "/passkeys": "passkeys.html", "/add-phone": "add-phone.html"}

#: A page's own files and what they are sent as. They are never cached: a page that
#: kept an old script after an install argued with its server for a day.
PAGE_FILES = {
    "index.html": libraries.HTML_TYPE,
    "style.css": libraries.STYLE_TYPE,
}
SCRIPT_TYPE = libraries.SCRIPT_TYPE
STYLE_TYPE = libraries.STYLE_TYPE

#: The phone's page beside TagPup's (docs/plans/phone-viewer.md): its html and style, the manifest that lets the phone
#: keep it on its home screen, and that manifest's icons. Never cached, as the page's own files.
#: Its modules are mobile*.js, served as every page module is.
PHONE_FILES = {
    "mobile.html": PAGE_FILES["index.html"],
    "mobile.css": STYLE_TYPE,
    "manifest.webmanifest": "application/manifest+json",
    "mobile-icon-192.png": "image/png",
    "mobile-icon-512.png": "image/png",
    "mobile-icon-maskable-512.png": "image/png",
}

#: What a module's name may be: a page's modules and the shared ones are all named so,
#: and nothing else in their folders -- nor anything above them -- can be asked for.
#: The router's pattern, so the two cannot drift (#165).
MODULE_NAME = libraries.MODULE_NAME
NO_CACHE = libraries.NO_CACHE

#: A request that takes this long is logged, with its time.
SLOW_REQUEST_SECONDS = 1.0

#: Threads answering this PC's door's requests, on a server of its own (server). The old servers gave every request a
#: thread of its own; a page loading a folder asks for dozens of thumbnails at once.
THREADS = 16

#: Of THREADS' worth of work at once, what no remote door takes: the remote doors work on THREADS less this at most,
#: split equally (by_port), so what this PC's pages wait on (a share's reads, a decode) competes with no more than that.
LOCAL_SHARE = 4
#: Requests one person's may be worked on at once at the remote doors: a handful, fewer than a door's share, so one
#: viewer cannot hold it; the rest wait their turn.
PERSON_SHARE = 4
#: Connections each server holds open at once (Waitress's own default, said here because the remote doors' threads
#: follow from it): this PC's door's server and the remote doors' each their own (server). A connection carries one
#: request at a time, so the remote doors' server starts this many threads: a request past a share waits its turn on a
#: thread that does nothing meanwhile, and none is refused for arriving with the others, however many files a page asks
#: at once through the proxy (the desktop page's 62 module scripts, a grid's screen of covers).
CONNECTIONS = 100
#: How long stopping the servers waits for a loop to end once its sockets are closed (each ends at its next wake).
STOP_SECONDS = 10
#: How long a request waits its turn at most: longer than a screen of covers takes from a share, shorter than the
#: proxy in front waits for an answer.
WAIT_SECONDS = 20
#: What a request that waited WAIT_SECONDS for its turn is answered, 503 with Retry-After as a
#: share away is (responses.of): one sentence whichever share held, and no X-TagPup-Updating, so a page does not wait
#: it out as an update.
BUSY = "TagPup is busy just now: try again in a moment"
#: Where by_port leaves a remote request's place among those in flight, for its person to be counted once known.
IN_FLIGHT = "tagpup.in_flight"


class _App(Flask):
    def log_exception(self, exc_info):
        """Flask's own line for a request that raised, its path as the requests log writes it (a public link's token
        <hidden>, share_routes.as_logged)."""
        self.logger.error("Exception on %s [%s]", share_routes.as_logged(request.path), request.method, exc_info=exc_info)


def create_app(startup=None, pages=None, *, runtime, lifecycle=None, door=security.LOCAL_DOOR, public=False):
    """TagPup's Flask app: its page from `pages` (the page's folder, by default the one beside the package), `startup`,
    the Library a request naming none is served, and `runtime`, the process's models (tagpup.runtime.Runtime), which
    the routes take from app.config["RUNTIME"]: the apps of one process, one a door, are given the same one.
    `lifecycle` is the process's gate and version (tagpup.web.lifecycle.Lifecycle), one for every app; an app made
    without one has its own. `door` is the door it answers (tagpup.web.security.LOCAL_DOOR, or REMOTE_DOOR:
    tagpup.web.auth), one app for each. `public` makes a remote door the public door, where the admin is a contributor
    (accounts.PUBLIC_DOOR)."""
    if door not in security.DOORS:
        raise ValueError("no such door: %r" % (door,))
    if public and door != security.REMOTE_DOOR:
        raise ValueError("the public door is a remote door")
    app = _App("tagpup.web.app", static_folder=None)
    app.config["DOOR"] = door
    app.config["PUBLIC"] = public
    if door == security.REMOTE_DOOR:
        app.config["MAX_CONTENT_LENGTH"] = MOST_REMOTE_BODY
    app.config["STARTUP_LIBRARY"] = startup
    app.config["RUNTIME"] = runtime
    # What the pages keep only while used, let go on the runtime's idle timer.
    tagpup_routes.idle_caches(runtime.idle)
    faces_page_routes.idle_caches(runtime.idle)
    app.config["LIFECYCLE"] = lifecycle = lifecycle or lifecycles.Lifecycle(version=tagpup_config.code_version(),
                                                                                    runtime=runtime)
    app.config["PAGES"] = pages or os.path.join(tagpup_config.CODE_ROOT, PAGE)
    app.config["COMMON"] = os.path.join(os.path.dirname(app.config["PAGES"]), COMMON)
    app.json.sort_keys = False

    app.before_request(security.guard)
    if door == security.REMOTE_DOOR:
        app.before_request(_within_the_persons_share)
    app.before_request(auth.require)
    app.before_request(libraries.attach_library)
    app.before_request(name_faces_routes.refuse_writes_while_naming)
    app.before_request(roots_gate.guard)
    app.before_request(roots_ingress.guard)
    app.after_request(roots_ingress.mark)
    app.before_request(_start_clock)
    app.before_request(_act_as_the_person)
    app.after_request(_never_cache_json)
    app.after_request(_gzip_big_json)
    app.after_request(_log_slow)
    app.after_request(_count_what_is_served)
    app.teardown_request(_log_failure)
    app.teardown_request(_done_acting)   # the last registered, so the first run: no teardown's raising leaves the person on the thread
    app.register_error_handler(500, _api_failure)
    app.register_blueprint(libraries.picker)
    app.register_blueprint(rules_routes.routes)
    app.register_blueprint(taxonomy_routes.routes)
    app.register_blueprint(settings_routes.routes)
    app.register_blueprint(history_routes.routes)
    app.register_blueprint(sync_routes.routes)
    app.register_blueprint(lifecycles.routes)
    app.register_blueprint(workbench_routes.routes)
    app.register_blueprint(faces_page_routes.page)
    app.register_blueprint(face_routes.routes)
    app.register_blueprint(name_faces_routes.routes)
    app.register_blueprint(folder_routes.routes)
    app.register_blueprint(accounts_routes.routes)
    app.register_blueprint(tagpup_routes.routes)
    app.register_blueprint(faces_page_routes.routes)
    app.register_blueprint(photo_face_routes.routes)
    app.register_blueprint(usage_routes.routes)
    app.register_blueprint(collections_routes.routes)
    app.register_blueprint(album_routes.routes)
    app.register_blueprint(share_routes.admin)
    if not public:
        # The Status page and the roots: wholly the admin's (auth.NEEDS), this PC's and the private door's, never the
        # public door's, where the admin is capped (DECISIONS 2026-12-20).
        app.register_blueprint(activity_routes.routes)
        app.register_blueprint(roots_routes.routes)
        # Connected accounts and drop links: this PC's and the private door's, never the public door's
        # (docs/plans/event-gathering.md).
        app.register_blueprint(connected_routes.routes)
        # Event gatherings: the admin's, as connected accounts are (docs/plans/event-gathering.md, F5).
        app.register_blueprint(gather_routes.routes)
        app.register_blueprint(drop_routes.admin)
    if door == security.LOCAL_DOOR or public:
        # A public link's page and pictures: at the public door, and at this PC to preview; never the private address.
        app.register_blueprint(share_routes.public)
        app.register_blueprint(drop_routes.public)
    if public:
        app.register_blueprint(share_routes.robots)
    app.register_blueprint(auth.asking)
    auth.open_accounts()   # at every door's start: Admin, People on this PC reads the file too
    if door == security.REMOTE_DOOR:
        app.register_blueprint(auth.routes)
        app.register_blueprint(account_routes.routes)
    _page_routes(app)
    # The gate outside who is asking, and who is asking outside the library's middleware: a request turned away while
    # the server drains, or by the remote door, opens no library.
    app.wsgi_app = lifecycle.wrap(auth.Door(
        libraries.LibraryFromUrl(app.wsgi_app, startup, unnamed=door == security.LOCAL_DOOR), app, door,
        capped=public),
        seen=_person_made if door == security.REMOTE_DOOR else None)
    if door == security.REMOTE_DOOR:
        app.wsgi_app = auth.Dressed(app.wsgi_app, accounts.PUBLIC_DOOR if public else security.REMOTE_DOOR)
    app.wsgi_app = auth.Hardened(app.wsgi_app)   # the browser's rules on every answer, this PC's door's too
    return app


def _within_the_persons_share():
    """before_request at a remote door, once the Door has named who is asking: the request counted as its person's among
    those in flight (by_port), waiting its turn while they have PERSON_SHARE in flight already, or answered BUSY when it
    waited WAIT_SECONDS. The requests nobody is signed in for are counted as one person's at their door (_InFlight);
    one not served through by_port (a test's own client) counts nothing."""
    place = request.environ.get(IN_FLIGHT)
    if place is None:
        return None
    who = auth.person()
    if place.as_person(who.id if who is not None else None):
        return None
    return responses.of(Unavailable(BUSY))


def _person_made(environ):
    """The gate's `seen` at a remote door: whether the Door named a person, None while it has not said."""
    return environ[auth.PERSON] is not None if auth.PERSON in environ else None


def _page_routes(app):
    """The page's index.html and style.css, its modules (/<name>.js) and the shared
    ones (/common/<name>.js), the shared stylesheets (/common/<name>.css: the theme, the
    tag editor's) and the shared files in a folder (/common/fonts/<name>.woff2,
    /common/icons/<name>.ico or .svg: libraries.COMMON_FILES), and the phone's page (PHONE_FILES).
    The page asks for them relative to itself, so each is asked for under the
    library's URL like every other request."""
    def send(folder, name, content_type):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            abort(404, description="File %s not found" % name)
        with open(path, "rb") as handle:
            content = handle.read()
        return Response(content, content_type=content_type, headers=NO_CACHE)

    def module(folder, name):
        if not MODULE_NAME.match(name):
            abort(404, description="File %s.js not found" % name)
        return send(folder, name + ".js", SCRIPT_TYPE)

    def stylesheet(folder, name):
        if not MODULE_NAME.match(name):
            abort(404, description="File %s.css not found" % name)
        return send(folder, name + ".css", STYLE_TYPE)

    def common_file(name, folder, suffix):
        if not MODULE_NAME.match(name):
            abort(404, description="File %s.%s not found" % (name, suffix))
        return send(os.path.join(app.config["COMMON"], folder), name + "." + suffix, libraries.COMMON_FILES[folder, suffix])

    page = app.config["PAGES"]
    app.add_url_rule("/", "index", lambda: send(page, "index.html", PAGE_FILES["index.html"]))
    app.add_url_rule("/index.html", "index_html", lambda: send(page, "index.html", PAGE_FILES["index.html"]))
    app.add_url_rule("/style.css", "style", lambda: send(page, "style.css", PAGE_FILES["style.css"]))
    for name, content_type in PHONE_FILES.items():
        endpoint = "phone_" + name.replace(".", "_").replace("-", "_")
        app.add_url_rule("/" + name, endpoint, lambda name=name, content_type=content_type: send(page, name, content_type))
    app.add_url_rule("/<name>.js", "script", lambda name: module(page, name))
    app.add_url_rule("/%s/<name>.js" % COMMON, "common_script", lambda name: module(app.config["COMMON"], name))
    app.add_url_rule("/%s/<name>.css" % COMMON, "common_style", lambda name: stylesheet(app.config["COMMON"], name))
    for folder, suffix in libraries.COMMON_FILES:
        app.add_url_rule("/%s/%s/<name>.%s" % (COMMON, folder, suffix), "common_%s_%s" % (folder, suffix), common_file,
                         defaults={"folder": folder, "suffix": suffix})
    # The help and its style answer at every door, the same text for everyone: a clip that will not play links to it
    # from both pages (docs/plans/video-help.md). The other sign-in pages, and their code, are the remote door's alone.
    remote = app.config["DOOR"] == security.REMOTE_DOOR
    signin = os.path.join(os.path.dirname(page), SIGNIN)
    for rule, name in SIGNIN_PAGES.items():
        if remote or rule == "/help":
            app.add_url_rule(rule, "signin_" + name.split(".")[0], lambda name=name: send(signin, name, PAGE_FILES["index.html"]))
    if remote:
        app.add_url_rule("/%s/<name>.js" % SIGNIN, "signin_script", lambda name: module(signin, name))
    app.add_url_rule("/%s/<name>.css" % SIGNIN, "signin_style", lambda name: stylesheet(signin, name))


def _start_clock():
    g.request_started = time.perf_counter()


def _never_cache_json(response):
    """A JSON reply is never kept by the browser, as both old servers sent them: a page
    that kept an old answer argued with its server."""
    if response.mimetype == "application/json":
        response.headers.update(NO_CACHE)
    return response


#: A JSON reply of at least this many bytes is gzipped for a client that accepts it: the navigator's folders (792 KB for
#: 2,746 folders) and a view's order (236 KB for 41,000 ids) are long lists of repeating text, which shrink to a fifth or less.
GZIP_FROM = 100_000


def _accepts_gzip(header):
    """Does an Accept-Encoding header accept gzip? `gzip;q=0` and `identity;q=1, gzip;q=0` say no (RFC 9110)."""
    for item in header.lower().split(","):
        name, _, params = item.partition(";")
        if name.strip() not in ("gzip", "x-gzip"):
            continue
        quality = 1.0
        for param in params.split(";"):
            key, _, value = param.partition("=")
            if key.strip() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        return quality > 0
    return False


def _gzip_big_json(response):
    """Compress a long JSON reply when the client sent Accept-Encoding: gzip (findings #572). The page's fetch undoes it
    unseen. A reply that is streamed, already encoded, or not a plain 200 is left as it is."""
    if (response.status_code != 200 or response.mimetype != "application/json" or response.direct_passthrough
            or "Content-Encoding" in response.headers or not _accepts_gzip(request.headers.get("Accept-Encoding", ""))):
        return response
    data = response.get_data()
    if len(data) < GZIP_FROM:
        return response
    response.set_data(gzip.compress(data, compresslevel=5))
    response.headers["Content-Encoding"] = "gzip"
    response.headers.add("Vary", "Accept-Encoding")
    return response


def _as_sent():
    """The request as the browser sent it, library and all: the middleware has taken
    the library off the path by now. A sign-in route's query is left off, and a connected account's callback's: a
    provider's callback carries its one-use code and state there; a public link's token is <hidden>
    (share_routes.as_logged)."""
    path = request.path
    no_query = path.startswith("/api/signin/") or (path.startswith("/api/connected/") and path.endswith("/callback"))
    sent = path if no_query else request.full_path.rstrip("?")
    return "%s %s" % (request.method, request.script_root + share_routes.as_logged(sent))


def _log_slow(response):
    started = getattr(g, "request_started", None)
    if started is not None:
        took = time.perf_counter() - started
        if took >= SLOW_REQUEST_SECONDS:
            requests_log.warning("slow: %s took %.2fs", _as_sent(), took)
    return response


def _count_what_is_served(response):
    """after_request: a photo's bytes sent at a remote door (tagpup.web.bytes_served, its one table) counted as its
    person's or its public link's (tagpup.services.usage.served), which may tell the owner's phone and refuses nothing.
    Only what was sent (200, or a range's 206), its bytes (its Content-Length, from its range's start; a ZIP's, a
    bytes_served.Counted, when it ends, and each photo it holds as taken whole now, as it begins); never this PC's
    door, never the admin's at the private door. The admin's session at the public door, capped to a contributor there,
    is counted as anyone's (owner, 2026-12-31)."""
    if response.status_code not in (200, 206) or security.door() == security.LOCAL_DOOR or request.url_rule is None:
        return response
    who = auth.person()
    if who is not None and who.is_admin:
        return response
    taken = bytes_served.taken(request.url_rule.rule, request.args, request.view_args, who, response)
    if taken is not None:
        library, home = state.current(), tagpup_config.data_dir()
        if isinstance(response.response, bytes_served.Counted):
            usage.served(*taken, home=home, library=library, holds=response.response.holds)
            response.response.told = lambda sent: usage.served(*taken, home=home, library=library, sent=sent)
        else:
            usage.served(*taken, home=home, library=library, sent=response.content_length or 0,
                         start=response.content_range.start or 0)
    return response


def _api_failure(error):
    """A request to /api/ that failed with no answer of its own -- a service raised (a library whose write lock a CLI
    run holds past the busy timeout), or a route aborted 500 -- answered with the JSON error both pages read
    (responses.error), the exception's own sentence at this PC and a fixed one with its log reference at a remote door
    (responses.told): Flask's HTML page read as JSON was "Unexpected token '<'" (#3199).
    Flask has logged it already, and _log_failure logs it with its traceback. Any other path keeps Flask's page. A 500
    handler, not one for Exception: an app in testing mode still lets the exception out to the test."""
    if "/api/" not in request.path:
        return error
    raised = error.original_exception
    return responses.error(500, str(raised) if raised is not None else error.description)


#: Where a request keeps the token of the person it acts as, until its teardown lets go (_act_as_the_person).
_ACTING = "tagpup.actor_token"


def _act_as_the_person():
    """before_request, the last, once the library is open (a migration it ran is this PC's): what this request changes
    is the person's signed in at the remote door, and at this PC the home's admin's (auth.acting, the one rule;
    tagpup.core.actor, the one carrier; the journal stamps each change with it). Let go at its teardown, so a thread
    the server reuses carries nobody's. The token is kept with this request (its environ), not in `g`: `g` is the app
    context's, which a request of this app made while another is under way in the same thread shares (Flask's test
    client answering a second tab inside the first), so the second's token replaced the first's, the first's end found
    none and its person stayed on the thread: this PC's later changes were stamped as theirs (#6400)."""
    who = auth.acting()
    request.environ[_ACTING] = actor.begin(None if who is None else actor.Actor(who.login, who.is_admin))


def _done_acting(_error):
    token = request.environ.pop(_ACTING, None)
    if token is not None:
        actor.end(token)


def _log_failure(error):
    """A request that raised, logged with its traceback: the console it went to before
    is gone when the window closes."""
    if error is not None:
        requests_log.error("a request failed: %s", _as_sent(), exc_info=error)


# ---- One process, a port for each door ---------------------------------------------------------

class _InFlight:
    """The requests in flight at the remote doors, each from when by_port hands it to its door's app until its body has
    been sent or closed: at most `share` worked on at each remote door, and at most PERSON_SHARE of one person's across
    them. The requests nobody is signed in for hold at most a door's share less one there, whatever they wait on
    (a public link's picture its decode turn, photos.decoding), so a person signed in there always finds a place. A
    request past any of these waits its turn, at most WAIT_SECONDS, then is refused (the remote doors' server gives
    every connection a thread to wait on, so the connections it holds bound the waiting); a person's request waiting for
    their own gives its door's place back meanwhile, so their requests do not hold the door against the next person. A
    refusal's few bytes, sent at once, count nowhere. One for the remote doors' server, so a person is counted across
    both remote doors."""

    def __init__(self, share):
        self.share = share
        self._turn = threading.Condition()
        self._at = collections.Counter()        # port -> requests worked on there
        self._of = collections.Counter()        # person id -> requests worked on at the remote doors

    def enter(self, port):
        """A place for a request at the remote door on `port`, once that door has fewer than its share worked on; None
        when it waits WAIT_SECONDS."""
        with self._turn:
            if not self._turn.wait_for(lambda: self._at[port] < self.share, WAIT_SECONDS):
                return None
            self._at[port] += 1
        return _Place(self, port)

    def _as_person(self, place, person):
        port = place.port
        most = PERSON_SHARE
        if person is None:   # nobody signed in: all of them at this door, as one
            person, most = (None, port), self.share - 1
        with self._turn:
            if place.person is not None:
                return True
            if self._of[person] >= most:
                self._at[port] -= 1
                self._turn.notify_all()
                if not self._turn.wait_for(lambda: self._of[person] < most and self._at[port] < self.share,
                                           WAIT_SECONDS):
                    place.left = True   # its door's place already given back
                    return False
                self._at[port] += 1
            self._of[person] += 1
            place.person = person
            return True

    def _leave(self, place):
        with self._turn:
            if place.left:
                return
            place.left = True
            self._at[place.port] -= 1
            if place.person is not None:
                self._of[place.person] -= 1
                if not self._of[place.person]:
                    del self._of[place.person]
            self._turn.notify_all()


class _Place:
    """One request's place among those in flight (_InFlight): its door's, and its person's once counted."""

    def __init__(self, among, port):
        self.among, self.port, self.person, self.left = among, port, None, False

    def as_person(self, person):
        """Count the request as `person`'s too (None: nobody signed in), once they have fewer worked on than they
        may: False, its place left, when it waits WAIT_SECONDS."""
        return self.among._as_person(self, person)

    def leave(self):
        """The request is answered: its place is free again, once however often this is called."""
        self.among._leave(self)


def _busy(app, environ, start_response):
    """A request that found no turn at its remote door: BUSY, 503 with Retry-After, through what every remote answer is
    dressed in (auth.Hardened, auth.Dressed), the door's app having done nothing with it."""
    with app.app_context():
        reply = app.make_response(responses.of(Unavailable(BUSY)))
    reply.headers["Cache-Control"] = "no-store"
    at = accounts.PUBLIC_DOOR if app.config.get("PUBLIC") else security.REMOTE_DOOR
    return auth.Hardened(auth.Dressed(reply, at))(environ, start_response)


def _remote_ports(apps):
    return {port for port, app in apps.items() if app.config["DOOR"] == security.REMOTE_DOOR}


def by_port(apps, threads=THREADS):
    """A WSGI app answering each request with the app for the port it arrived on: `apps` maps port to app. The local
    door's requests are let through as they come; the remote doors share `threads` less LOCAL_SHARE equally, a request
    past its door's share waiting its turn (_InFlight), each person there at most PERSON_SHARE worked on, and nobody
    signed in at most the door's share less one (_within_the_persons_share)."""
    remote = _remote_ports(apps)
    in_flight = _InFlight((threads - LOCAL_SHARE) // len(remote) if remote else 0)

    def dispatch(environ, start_response):
        port = int(environ.get("SERVER_PORT") or 0)
        app = apps.get(port)
        if app is None:
            start_response("404 NOT FOUND", [("Content-Type", "text/plain; charset=utf-8")])
            return [b"No app answers on this port"]
        if port not in remote:
            return app(environ, start_response)
        place = in_flight.enter(port)
        if place is None:
            return _busy(app, environ, start_response)
        environ[IN_FLIGHT] = place
        try:
            body = app(environ, start_response)
        except BaseException:
            place.leave()
            raise
        return ClosingIterator(body, place.leave)
    return dispatch


#: The errors that mean this machine has no IPv6 loopback, not that the port is taken:
#: the server then listens on 127.0.0.1 alone.
_NO_IPV6 = {errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT, getattr(errno, "WSAEADDRNOTAVAIL", -1),
            getattr(errno, "WSAEAFNOSUPPORT", -1), 10049, 10047}


def _listening(family, host, port):
    """One listening socket on (host, port), bound exclusively where Windows offers it."""
    exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if exclusive is not None:
            sock.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if family == socket.AF_INET6:
            try:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            except (AttributeError, OSError):
                pass   # a v6-only platform; localhost pays the fallback
        sock.bind((host, port))
        sock.listen(128)
        return sock
    except BaseException:
        sock.close()
        raise


def _no_ipv6(error):
    return error.errno in _NO_IPV6 or getattr(error, "winerror", None) in _NO_IPV6


def bind(port):
    """The listening sockets for `port` -- a list -- that fail loudly if the port is in use.

    Waitress sets SO_REUSEADDR on a socket it binds itself. On POSIX that only skips
    TIME_WAIT, which a restarting server wants; on Windows it lets a second socket bind
    a port a live server already holds, and the two then take each other's connections
    -- two test runs did exactly that, and one run's requests reached the other's
    server (scripts/localserver.py). So the sockets are bound here, with
    SO_EXCLUSIVEADDRUSE where there is one, and handed to Waitress bound.

    127.0.0.1 and ::1 *(owner, 2026-09-26)*, one socket each, so `localhost` answers at
    once whichever address the browser tries first -- losing IPv6 cost two seconds a
    request from a browser that tries it first (tests/test_local_server_socket.py) --
    and nothing off this machine can connect at all. A machine without an IPv6 loopback
    gets 127.0.0.1 alone; a port another holds on either address is refused. Nothing widens it: who is away comes
    through a proxy on this PC, to the remote door's ports. The one exception is a container's remote doors, which
    bind_all binds on TagPup's own address in its own network (serving.CONTAINER_ADDRESS), never here.
    """
    for _attempt in range(5 if port == 0 else 1):
        v4 = _listening(socket.AF_INET, "127.0.0.1", port)
        chosen = v4.getsockname()[1]
        if not socket.has_ipv6:
            return [v4]
        try:
            return [v4, _listening(socket.AF_INET6, "::1", chosen)]
        except OSError as e:
            if _no_ipv6(e):
                logger.warning("No IPv6 loopback on this machine (%s): listening on 127.0.0.1 only.", e)
                return [v4]
            v4.close()
            if port != 0:
                raise
            # A free port chosen for IPv4 that another holds on ::1: choose again.
    raise OSError("could not find a port free on both 127.0.0.1 and ::1")


class NotInItsNetwork(RuntimeError):
    """In a container, TagPup's own address (serving.CONTAINER_ADDRESS) is not this machine's: the server starts
    nothing. Not an OSError, so no start reads it as ports another server holds and waits for them."""


#: The errors that mean an address is not this machine's (EADDRNOTAVAIL, and Windows' own number for it).
_NOT_HERE = {errno.EADDRNOTAVAIL, getattr(errno, "WSAEADDRNOTAVAIL", -1), 10049}


def _in_its_network(port):
    """The one listening socket of a container's remote door on `port`: TagPup's own address in its own network
    (serving.CONTAINER_ADDRESS), IPv4 alone. A machine that does not have it fails closed (NotInItsNetwork); a port
    another holds there is refused as on loopback (an OSError), so the hand-over's new server waits for the old one's
    as it does for this PC's door's."""
    try:
        return [_listening(socket.AF_INET, serving.CONTAINER_ADDRESS, port)]
    except OSError as e:
        if e.errno in _NOT_HERE or getattr(e, "winerror", None) in _NOT_HERE:
            raise NotInItsNetwork(
                "TagPup is started as in a container, but this machine does not have TagPup's address %s: start the "
                "container from TagPup's compose file, which gives it that address (docs/CONTAINER.md)."
                % serving.CONTAINER_ADDRESS) from e
        raise


def bind_all(ports, remote=()):
    """The listening sockets for every port of `ports`, in order, then for every port of `remote`, the remote doors',
    on this PC's loopback like the rest (the proxy that forwards to them is on this PC): all of them, or none --
    a port another holds closes the ones already bound, and raises. What a launcher binds
    before it does anything else, so two launches at once do not both start a server
    (tagpup.launcher). Nothing widens it but a container (serving.in_a_container): there the remote doors listen on
    TagPup's own address in its own network alone (_in_its_network), where their sidecars reach them, and this PC's door
    stays on its loopback, which no sidecar shares."""
    container = serving.in_a_container()
    sockets = []
    try:
        for port in ports:
            sockets += bind(port)
        for port in remote:
            sockets += _in_its_network(port) if container else bind(port)
    except BaseException:
        for sock in sockets:
            sock.close()
        raise
    return sockets


def serve(apps, ready=None, threads=THREADS, sockets=None):
    """Serve `apps` (port -> app) from this process until stopped, on this machine's
    loopback addresses (bind), or on `sockets` already bound
    (bind_all). `ready()` is called once the ports are bound and before the first request
    is answered: what opens the browser, since a page opened before that has nothing to
    reach."""
    if sockets is None:
        sockets = bind_all([port for port, app in apps.items() if app.config["DOOR"] == security.LOCAL_DOOR],
                           remote=[port for port, app in apps.items() if app.config["DOOR"] == security.REMOTE_DOOR])
    logger.info("Serving %s, %s", ", ".join("TagPup (%s door) on port %d" % (
        accounts.PUBLIC_DOOR if app.config.get("PUBLIC") else app.config["DOOR"], port)
                                            for port, app in apps.items()),
                "the remote doors on TagPup's address in its container's network, %s" % serving.CONTAINER_ADDRESS
                if serving.in_a_container() else "on this PC only")
    # An interrupt ends the serve -- Ctrl+C, or the update's switch (tagpup.deploy.updater.Switch, which ready()
    # starts) -- and the servers' run catches it only in this PC's door's loop, stopping every door's (_Servers). One
    # arriving before that, while a loaded machine is still starting Waitress's threads, ends the serve the same way
    # (docs/findings.md, #6296).
    try:
        if ready is not None:
            ready()
        server(apps, sockets, threads).run()
    except KeyboardInterrupt:
        logger.info("Stopped while still starting.")


def server(apps, sockets, threads=THREADS):
    """The Waitress servers of `apps` (port -> app) on `sockets`, not yet running (serve runs them, _Servers): one for
    this PC's door, with `threads` and CONNECTIONS connections of its own, and one for the remote doors, so nothing that
    arrives at the private or public address takes a connection or a thread from this PC's pages. Each remote door works
    on at most its share of `threads` (by_port), and the rest wait their turn: the remote doors' server holds at most
    CONNECTIONS connections and starts a thread for each, so a request that has a connection has a thread to wait on.
    A socket whose port no remote door has is this PC's door's. Every header a request carries reaches the apps:
    Waitress would strip X-Forwarded-For, X-Forwarded-Host and Forwarded from a request that came through no proxy it
    trusts, and those are what tell tagpup.web.security that a proxy, not this PC's own browser, made it (own_browser,
    #4293). No app reads them as the client's address. A body over MOST_BODY is refused by Waitress before it is read
    in."""
    remote = _remote_ports(apps)
    groups = (({port: app for port, app in apps.items() if port not in remote},
               [sock for sock in sockets if sock.getsockname()[1] not in remote], threads),
              ({port: apps[port] for port in remote}, [sock for sock in sockets if sock.getsockname()[1] in remote],
               CONNECTIONS))
    served = []
    for doors, bound, count in groups:
        if not doors:
            continue
        socket_map = {}
        made = waitress.create_server(by_port(doors, threads), map=socket_map, sockets=bound,
                                      connection_limit=CONNECTIONS, threads=count, ident="TagPup",
                                      clear_untrusted_proxy_headers=False, max_request_body_size=MOST_BODY)
        served.append((made, socket_map))
    return _Servers(served)


class _Servers:
    """The doors' Waitress servers, run as one: each with its own loop, socket map, connections and threads. `run` runs
    the first (this PC's door's) on the calling thread, where an interrupt lands (Ctrl+C, the update's switch,
    tagpup.deploy.updater.Switch), and each other on a thread of its own. Whichever loop ends, by an interrupt, `close`
    or an error, ends the others, and `run` returns once every loop has ended and every socket is closed: no door is
    left served alone and no port held. A loop's error is raised from `run` once all are stopped."""

    def __init__(self, served):
        self._served = served       # [(waitress server, its socket map)], this PC's door's first
        # Each loop's trigger, which runs a call on that loop's own thread (a socket closed from another thread is met
        # closed by its select), pulled once to stop it: once its loop has closed it, never again.
        self._triggers = [next((each.trigger for each in list(socket_map.values())
                                if isinstance(each, waitress.server.BaseWSGIServer)), None)
                          for _made, socket_map in served]
        self._turn = threading.Lock()
        self._started = False
        self._running = [trigger is not None for trigger in self._triggers]

    def run(self):
        with self._turn:
            if self._started or not any(self._running):
                return
            self._started = True
        failed = []
        beside = [threading.Thread(target=self._beside, args=(each, failed), name="TagPup remote addresses", daemon=True)
                  for each in self._served[1:]]
        try:
            for thread in beside:
                thread.start()
            try:
                self._loop(*self._served[0])
            except (KeyboardInterrupt, SystemExit):
                pass   # Ctrl+C at the window, or the update's switch: every door stops
        finally:
            self.close()
            for thread in beside:
                thread.join(STOP_SECONDS)
                if thread.is_alive():
                    logger.warning("A server's loop did not end within %d s of being stopped.", STOP_SECONDS)
            with self._turn:
                self._running = [False] * len(self._served)
            for made, socket_map in self._served:
                wasyncore.close_all(socket_map)
                made.task_dispatcher.set_thread_count(0)   # every pool told at once, then each waited for
            for made, _map in self._served:
                made.task_dispatcher.shutdown()
        if failed:
            raise failed[0]

    @staticmethod
    def _loop(made, socket_map):
        wasyncore.loop(timeout=made.adj.asyncore_loop_timeout, map=socket_map, use_poll=made.adj.asyncore_use_poll)

    def _beside(self, served, failed):
        """A loop beside the first: however it ends, every other ends with it."""
        try:
            self._loop(*served)
        except BaseException as error:
            logger.exception("A server's loop failed: every door stops.")
            failed.append(error)
        finally:
            self.close()

    def close(self):
        """End every loop: its sockets closed on its own thread, or here when nothing runs them yet."""
        with self._turn:
            for n, ((_made, socket_map), trigger) in enumerate(zip(self._served, self._triggers)):
                if not self._started:
                    wasyncore.close_all(socket_map)
                    self._running[n] = False
                elif self._running[n]:
                    self._running[n] = False
                    trigger.pull_trigger(lambda socket_map=socket_map: wasyncore.close_all(socket_map))
