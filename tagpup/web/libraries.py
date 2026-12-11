"""Which library a request is for, the picker that lists, chooses and makes them, and a page served at a name of its
own (page_blueprint).

The first part of a URL names the library -- /ridge-track/api/tags -- and the rest is the
request; the pages fetch relative to /<name>/, so a library's URL is where its page
lives. `LibraryFromUrl` takes the name off the path the way the old servers did, and
hands the route a Library (tagpup.web.state.current). Both old servers had their own
copy of this, word for word (docs/ARCHITECTURE.md, "Runtime").

A named library must exist. Requests used to go ahead against data/<name>.db either
way, and the first handler to open it created it, so a typo in the address bar made
an empty library that then sat in the list. Create makes libraries.

`startup` is the library the server was started on, which a request naming none goes
to, and a bare page request is redirected to. It goes with #100: a library is then
reached by its URL alone, and the picker is what a page without one shows.
"""
import json
import logging
import os
import re

from flask import Blueprint, Response, abort, current_app, g, jsonify, request

from tagpup import config as tagpup_config
from tagpup.core import library as libraries
from tagpup.core import validation
from tagpup.core.library import Library
from tagpup import runtime
from tagpup.services import libraries as library_actions
from tagpup.web import auth, lifecycle, responses

logger = logging.getLogger(__name__)

#: A URL's first part that is a page's own file, or nothing, rather than a library.
PAGE_FILES = frozenset({"index.html", "style.css", "main.js", "favicon.ico", ""})
PAGE_SUFFIXES = (".css", ".js", ".html", ".png", ".jpg", ".jpeg", ".ico", ".webmanifest")

#: The page paths a request without a library is sent to the startup library for: the
#: page, its style, its modules and the shared ones and their stylesheets, and the phone's
#: page, style and manifest (tagpup.web.app).
PAGE_PATHS = ("/", "/index.html", "/style.css", "/mobile.html", "/mobile.css", "/manifest.webmanifest")

#: What a page module's or shared stylesheet's name may be, said once: tagpup.web.app
#: serves by it, PAGE_MODULE routes by it, and tests/test_page_module_names.py holds the
#: page tests' loader (tests/frontend/harness.mjs) to it (#165).
_NAME = r"[A-Za-z0-9_-]+"
MODULE_NAME = re.compile(r"^%s$" % _NAME)
PAGE_MODULE = re.compile(r"^/(?:common/)?%s\.js$|^/common/%s\.css$" % (_NAME, _NAME))

#: The shared files of web/common/ kept in a folder of their own, by (folder, suffix), and what each is sent as: the
#: desktop's fonts (web/common/fonts.css) and the pages' icons (each page's tab icon, the sprite web/common/icons.js
#: names, the header's dog tag picture). Every page's server sends each at common/<folder>/<name>.<suffix>, a name by MODULE_NAME, never cached as
#: every page file is, so an install's are the next load's (tagpup.web.app; page_blueprint).
COMMON_FILES = {
    ("fonts", "woff2"): "font/woff2",
    ("icons", "ico"): "image/x-icon",
    ("icons", "png"): "image/png",
    ("icons", "svg"): "image/svg+xml",
}


#: How every page's own file is sent: never cached, so an install's are the next load's (a page that kept an old script
#: after an install argued with its server for a day). tagpup.web.app sends the apps' pages so too.
NO_CACHE = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"}
HTML_TYPE = "text/html; charset=utf-8"
SCRIPT_TYPE = "application/javascript; charset=utf-8"
STYLE_TYPE = "text/css; charset=utf-8"


def page_blueprint(page, name=None):
    """A Blueprint, called `name` (by default `page`), that serves the page in web/<page>/ at /<page>/: its index.html, its stylesheets (/<page>/<name>.css),
    its modules (/<page>/<name>.js), and the shared modules, stylesheets and COMMON_FILES at /<page>/common/, each
    named by MODULE_NAME and never cached. The page asks for them relative to itself, so a page opened under a library's
    address (/<library>/<page>/) asks for them under it, as every other request of the page."""
    routes = Blueprint(name or page, __name__)

    def own(*parts):
        return os.path.join(os.path.dirname(current_app.config["PAGES"]), page, *parts)

    def common(*parts):
        return os.path.join(current_app.config["COMMON"], *parts)

    def send(path, content_type):
        if not os.path.isfile(path):
            abort(404, description="File %s not found" % os.path.basename(path))
        with open(path, "rb") as handle:
            return Response(handle.read(), content_type=content_type, headers=NO_CACHE)

    def named(folder, name, suffix, content_type):
        if not MODULE_NAME.match(name):
            abort(404, description="File %s.%s not found" % (name, suffix))
        return send(os.path.join(folder, name + "." + suffix), content_type)

    routes.add_url_rule("/%s/" % page, "page", lambda: send(own("index.html"), HTML_TYPE))
    # Its stylesheets: style.css, and a view's own (the workbench's settings.css).
    routes.add_url_rule("/%s/<name>.css" % page, "page_style", lambda name: named(own(), name, "css", STYLE_TYPE))
    routes.add_url_rule("/%s/<name>.js" % page, "page_module", lambda name: named(own(), name, "js", SCRIPT_TYPE))
    routes.add_url_rule("/%s/common/<name>.js" % page, "common_module",
                        lambda name: named(common(), name, "js", SCRIPT_TYPE))
    routes.add_url_rule("/%s/common/<name>.css" % page, "common_style",
                        lambda name: named(common(), name, "css", STYLE_TYPE))
    for kept_in, suffix in COMMON_FILES:
        routes.add_url_rule("/%s/common/%s/<name>.%s" % (page, kept_in, suffix), "common_%s_%s" % (kept_in, suffix),
                            lambda name, kept_in=kept_in, suffix=suffix: named(common(kept_in), name, suffix,
                                                                               COMMON_FILES[kept_in, suffix]))
    return routes


def is_page_path(path):
    """Is `path` one of the page's own files, asked for without a library?"""
    return path in PAGE_PATHS or bool(PAGE_MODULE.match(path))


def names_a_library(first):
    """Does the first part of a URL name a library, rather than a route or a page file
    (tagpup.core.library.ROUTES, which a library may not be called)?"""
    return first not in libraries.ROUTES and first not in PAGE_FILES and not first.endswith(PAGE_SUFFIXES)


#: What a request for a library that is being brought up to date is told (the pages wait it out: web/common/api.js).
UPDATING_SENTENCE = "This library is being brought up to date by a new version of TagPup. This is sent again in a moment."


class Updating(Exception):
    """The library a request names is being migrated just now."""


class LibraryFromUrl:
    """WSGI middleware: /<name>/<rest> becomes <rest> for the app, with the Library in
    `environ["tagpup.library"]` and /<name> on SCRIPT_NAME, so url_for still builds the
    page's URLs. A name that is no library is answered 404 here. `unnamed`: a request naming no library is served the
    startup library (the local door); the remote door's names one or is served none (tagpup.web.auth)."""

    def __init__(self, app, startup=None, unnamed=True):
        self.app = app
        self.startup = startup
        self.unnamed = unnamed

    def _startup_file(self):
        return os.path.basename(self.startup.path) if self.startup is not None else None

    @staticmethod
    def named_in(path):
        """(the name, the rest of the path) when the first part of `path` names a library, else None: the one split of
        a URL, which tagpup.web.auth.Door asks before this middleware opens anything."""
        match = re.match(r"^/([^/]+)(/.*)?$", path or "/")
        if match and names_a_library(match.group(1)):
            return match.group(1), match.group(2) or "/"
        return None

    def file_name(self, name):
        """The file name of the library `name` names, as the data folder lists it and a grant names it."""
        return libraries.for_mode(name + ".db", libraries.is_test_library(self._startup_file() or ""))

    @staticmethod
    def no_such_library(start_response, name):
        """What a name that is no library is answered: a library a person is not granted is answered alike."""
        start_response("404 NOT FOUND", [("Content-Type", "text/plain; charset=utf-8")])
        return [("There is no library called %s" % name).encode("utf-8")]

    def resolve(self, name):
        """The Library `name` names, or None. Test mode follows the startup library: a
        server started on a test library serves test libraries. A name is a library only as a file the data folder lists,
        spelled as it is listed: the name comes from the URL, and joined into a path unchecked it reached any .db on the
        PC (..\\, a drive, a share the PC then looked up) and opened it before security.guard ran (#4292)."""
        file_name = self.file_name(name)
        if file_name == self._startup_file():
            # The startup library is the file the server was started on. Looking it up
            # by name in the data folder found the same file only while it lived there.
            library = self.startup
        else:
            data_dir = tagpup_config.data_dir()
            if file_name not in (os.listdir(data_dir) if os.path.isdir(data_dir) else ()):
                return None
            library = Library(tagpup_config.library_path(file_name))
        # A library first reached by its URL was never opened through the index, and
        # without its generations every cache on it goes stale. When that cannot happen
        # just now, the library is served as it is and the next request tries again:
        # failing the request failed every page and file (docs/findings.md, #57).
        if library_actions.updating(library.path):
            raise Updating(library.path)   # being migrated: __call__ answers 503 at once, holding no thread on the lock
        try:
            library_actions.bring_up_to_date(library.path)
        except library_actions.NewerLibrary:
            raise   # served by no version older than the library: __call__ says so
        except Exception as e:
            logger.warning("Could not bring %s up to date: %s", library.path, e)
        return library

    @staticmethod
    def _refuse_newer(environ, start_response, sentence):
        """A library made by a newer TagPup is not served, page or API: the sentence says which app to start
        (409, as a refused write is). The pages read the API's JSON error; a browser shown a page gets the text."""
        if "/api/" in (environ.get("PATH_INFO") or "") + "/":
            body = json.dumps({"success": False, "error": sentence}).encode("utf-8")
            start_response("409 CONFLICT", [("Content-Type", "application/json")])
        else:
            body = sentence.encode("utf-8")
            start_response("409 CONFLICT", [("Content-Type", "text/plain; charset=utf-8")])
        return [body]

    @staticmethod
    def _refuse_updating(environ, start_response):
        """503 with Retry-After and X-TagPup-Updating, as a drain answers (tagpup.web.lifecycle): the API's JSON is
        waited out and sent again by the pages; a browser shown a page gets a short text that asks again by itself."""
        headers = [("Retry-After", str(responses.RETRY_AFTER_SECONDS)), (lifecycle.UPDATING_HEADER, "1"), ("Cache-Control", "no-store")]
        if "/api/" in (environ.get("PATH_INFO") or "") + "/":
            body = json.dumps({"success": False, "updating": True, "error": UPDATING_SENTENCE}).encode("utf-8")
            kind = "application/json"
        else:
            body = ('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="%d">'
                    '<title>Updating</title><body style="font-family:sans-serif;margin:3em"><p>%s</p></body>'
                    % (responses.RETRY_AFTER_SECONDS, UPDATING_SENTENCE)).encode("utf-8")
            kind = "text/html; charset=utf-8"
        start_response("503 SERVICE UNAVAILABLE", headers + [("Content-Type", kind), ("Content-Length", str(len(body)))])
        return [body]

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO") or "/"
        environ["tagpup.library"] = None
        named = self.named_in(path)
        if named:
            name, rest = named
            try:
                library = self.resolve(name)
            except library_actions.NewerLibrary as e:
                return self._refuse_newer(environ, start_response, str(e))
            except Updating:
                return self._refuse_updating(environ, start_response)
            if library is None:
                return self.no_such_library(start_response, name)
            environ["tagpup.library"] = library
            environ["SCRIPT_NAME"] = environ.get("SCRIPT_NAME", "") + "/" + name
            environ["PATH_INFO"] = rest
        elif self.startup is not None and self.unnamed:
            if is_page_path(path):
                location = "/%s%s" % (libraries.picker_name(self._startup_file()), path)
                if environ.get("QUERY_STRING"):
                    location += "?" + environ["QUERY_STRING"]
                start_response("302 FOUND", [("Location", location)])
                return [b""]
            environ["tagpup.library"] = self.startup
        return self.app(environ, start_response)


def attach_library():
    """before_request: the request's Library, from the middleware, for tagpup.web.state, and its step before the first
    write (runtime.settle_before_writes): the first request this server answers for a library, whatever it asks --
    the startup library's, one switched to, one named by none -- takes a change of photo files a kill left half done
    onto a thread of its own before the route runs (#3904)."""
    g.library = request.environ.get("tagpup.library")
    if g.library is not None:
        runtime.settle_before_writes(g.library)


def test_mode():
    """Was this server started on a test library?"""
    startup = current_app.config.get("STARTUP_LIBRARY")
    return startup is not None and libraries.is_test_library(os.path.basename(startup.path))


# ---- The picker, which both apps serve alike --------------------------------------------

picker = Blueprint("libraries", __name__)


def offered():
    """The library names the picker offers, sorted, whoever asks (tagpup.core.library.picker_names)."""
    data_dir = tagpup_config.data_dir()
    files = os.listdir(data_dir) if os.path.exists(data_dir) else []
    return sorted(libraries.picker_names(files, test_mode()))


@picker.get("/api/databases")
def list_libraries():
    """The libraries the picker offers. A server started on a test library offers only
    test libraries (tagpup.core.library). Which one was chosen last is the browser's
    to remember (docs/findings.md, #100): the server kept it in config.ini, and wrote
    that file on every choice."""
    names = offered()
    person = auth.person()
    if person is not None:   # the remote door: only the libraries the person is granted (tagpup.web.auth)
        names = [name for name in names if person.role_in(libraries.for_mode(name + ".db", test_mode()))]
    return jsonify({"databases": names})


@picker.post("/api/databases/create")
def create_library():
    """Make the library named, unless it is there already, with the root `root` ({"name", "folder"}) when one is
    given: this machine's map is written for it, so this PC only asks (tagpup.web.security.THIS_PC_ONLY). Its name
    and its root are the service's to check (tagpup.services.libraries.create)."""
    body = request.get_json(silent=True) or {}
    db_name = body.get("db_name")
    if not db_name or not isinstance(db_name, str):
        return responses.error(400, validation.problem("library name", ""))
    root = body.get("root")
    if root is not None and not isinstance(root, dict):
        return responses.error(400, "A root is a name and a folder of this PC.")
    db_name = libraries.file_name_for(db_name)
    db_path = tagpup_config.library_path(libraries.for_mode(db_name, test_mode()))
    result = library_actions.create(db_path, root=None if root is None else (root.get("name"), root.get("folder")),
                                    machine=runtime.machine())
    if result.refused:
        return responses.refused(result)
    made = {"success": True, "db_name": os.path.splitext(db_name)[0]}
    if root is not None:
        made.update(root=result.details["root"], folder=result.details["folder"])
    return jsonify(made)
