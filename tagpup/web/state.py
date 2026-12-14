"""The library a request names, for the routes.

What a server keeps for each library it serves is a `PerLibrary`
(tagpup.core.per_library), imported here so a route module needs one import.
"""
import os

from flask import current_app, g

from tagpup.core.per_library import PerLibrary  # noqa: F401  (the routes' import)


def current():
    """The Library the request names (tagpup.web.libraries), or None when the URL names
    none -- the picker, the page before a library is chosen."""
    return getattr(g, "library", None)


def require():
    """The request's Library, or a 404 for a request that names none but needs one."""
    from flask import abort
    library = current()
    if library is None:
        abort(404, description="No library: choose one first")
    return library


def withheld():
    """The tag whose photos the person asking is not shown, for a service to hand tagpup.store.library_view.withhold: what
    family are not shown (settings.family_withheld, the library's hidden tag) for anyone at the remote door who is not a contributor or the admin of the
    request's library; None at the local door (this PC), for a contributor and the admin, and for a request naming no
    library. Read each request: a setting changed while a viewer's page is open holds from their next request."""
    from tagpup.services import accounts
    from tagpup.services import settings as library_settings
    from tagpup.web import auth, security
    library = current()
    if library is None or security.door() != security.REMOTE_DOOR:
        return None
    who = auth.person()
    if who is not None and who.role_in(os.path.basename(library.path)) in (accounts.CONTRIBUTOR, accounts.ADMIN):
        return None
    return library_settings.family_withheld(library)


def runtime():
    """The process's models and index queues (tagpup.runtime.Runtime) the app was made with."""
    return current_app.config["RUNTIME"]


def settings(library):
    """The library's settings (tagpup.runtime.library_settings): stamped the first time a
    library holding none is opened. Reading them settles nothing (tagpup.web.libraries.attach_library did)."""
    from tagpup import runtime as runtimes
    return runtimes.library_settings(library)


def fields(library):
    """The face for one operation's reads and writes of the library's photo files (tagpup.runtime.fields): a route's,
    in a `with` block around the call it serves, never kept."""
    from tagpup import runtime as runtimes
    return runtimes.fields(library)


def rename_format(library):
    """The pattern Smart Rename names the library's photos with."""
    return settings(library).rename_format
