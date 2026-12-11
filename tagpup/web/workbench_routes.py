"""The workbench page: a library's Settings, History and Tags, each a view its address's hash names
(/<library>/workbench/#settings; docs/plans/workbench-cut-3-the-rail.md). Both apps serve it alike, as they serve the
Activity page (tagpup.web.libraries.page_blueprint), but under the library's address: the page is one library's, and
every request it makes names that library (web/common/api.js). Its name is a route, so no library may take it
(tagpup.core.library.ROUTES).

The page's files alone: what a view shows it reads from the routes that exist (the library's settings, its history,
the tag tree), each with its own rules. A page file holds no photo, path or name, so it is answered as the apps' own
pages are, to whoever the server answers (tests/test_every_route_answers_this_pc_or_says_why.py).
"""
from flask import redirect, request

from tagpup.core import library as libraries
from tagpup.web.libraries import page_blueprint

PAGE = libraries.WORKBENCH_PAGE
routes = page_blueprint(PAGE)


@routes.before_request
def a_library_is_named():
    """The page asked at an address that names no library (/workbench/) goes to the page that has one or asks for one,
    /: opened there it would read its own name as the library's (web/common/api.js, libraryIn)."""
    if not request.script_root:
        return redirect("/")
    return None
