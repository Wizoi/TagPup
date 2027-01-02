"""Every parameter a route reads is either one the Roots ingress resolves (roots_ingress.KEYS) or reviewed here
as no path.

The ingress turns the values of KEYS into the first place's spelling before any route reads them; a route that
reads a path under another name (`where`, `source_folder`) is served the previous place's spelling after a move,
and writes a second cache entry, serves the old copy or opens the old file (findings #465, #480-#482). KEYS,
LET_THROUGH-style lists are written by hand, and tests/test_roots_ingress.py checks the names it was given, not the
routes that exist. So this reads the routes: the names a handler takes from `request.args` and from the request's
JSON (directly, or through a variable it was assigned to, or its module's body helper, `body = _body()`, or the
`int_arg` helpers), and fails on a name that is neither in KEYS nor in the list below, which says why each is no path.
A new parameter is a decision made here.

The two other hand lists are held to the routes both apps serve the same way (RoutesAreClassified): a route the gate
lets through while the library's roots are not placed (roots_gate.LET_THROUGH) reads no path; and a route that reads a
folder either opens or adds it (roots_ingress.ADDING: a previous place that is gone is refused by name) or is listed in
NOT_ADDING with why not. A new route that reads a folder is a decision made here too.
"""
import ast
import glob
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth, roots_gate, roots_ingress  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Read by a route and no path: a flag, a number, an id, a tag or a person's name, text.
NOT_A_PATH = frozenset({
    # the bin's Empty of everything (tagpup.web.tagpup_routes): the digest of the listing the page was shown
    "seen",
    # the remote door's sign-in and invite (tagpup.web.auth): a person's login, password and token, and a flag; a
    # provider's sign-in: the page to go back to (a path of this site, auth._same_site_path, never a photo's), and the
    # sentence code and the provider it names
    "keep", "login", "password", "token", "next", "said", "by",
    # the activity timeline's kinds of event wanted (`runs`): a word, no path
    "kinds",
    # a passkey's ceremony and the credential the browser made (tagpup.web.auth)
    "ceremony", "credential",
    # a person's own details and password (tagpup.web.account_routes); the admin's of another (accounts_routes): their
    # name, address, role, grants {library file name: role}, whether they may share and whether they are an admin; a
    # sign-in provider's client
    "current", "new", "display_name", "email", "role", "grants", "may_share", "admin", "provider", "client_id",
    "client_secret",
    # when a session to end was opened, and the door an event came by (tagpup.web.accounts_routes)
    "created_at", "door",
    # the newest "asked" instant of the requests to join listed (accounts_routes' turn-away-waiting)
    "through",
    # an invite's token handed to Continue with Google from its welcome page
    "invite",
    # a connected account's service (tagpup.web.connected_routes): google or microsoft, and its callback's state, code and error
    "service", "state", "code", "error",
    # whom a connection is made for (tagpup.web.connected_routes): a person's name or id
    "for_name", "for_person_id",
    # a drop link (tagpup.web.drop_routes): a gathering's id, the instant it closes, a guest's word, an upload's id
    "gathering", "closes_at", "guest", "upload",
    # the admin's Usage view (tagpup.web.usage_routes): a period, what to rank by, a person's login, and recording on or
    # off and whose viewing to clear (a page's offset is below)
    "period", "rank", "on", "who", "everyone",
    # a person's collections (tagpup.web.collections_routes): photo ids to add, remove or count (a folder to add is
    # `folder`); a folder item to remove, as the collection holds it, read from no disk
    "photos", "item",
    # a public link of a collection (tagpup.web.share_routes): the collection's id and whether its name is shown
    "collection", "show_name",
    # an album (tagpup.web.album_routes): its text, photo ids, a crop position, a style, switches and shelf ids
    "description", "cover", "header", "header_y", "header_style", "visibility", "slideshow", "download", "shelves",
    "shelf",
    # a gathering's review queue (tagpup.web.gather_routes): a candidate's status, its stack and its contributor (ids),
    # and in or out of the window (a flag); a candidate's id and which of its pictures
    "status", "stack", "contributor", "out_of_window", "candidate", "view",
    # a gathering made (its window, its zone, the sources switched on), candidates decided or imported (ids), a review's
    # caption; a source added (drop, google_picker or onedrive), its Picker session's id and the OneDrive folder's name as
    # the chooser showed it (its `folder` is a reference); Create folder's name, one level (services.photos.make_folder
    # refuses one Windows would change: a separator among them)
    "window_start", "window_end", "zone", "sources", "candidates", "caption", "source", "session", "folder_name",
    "new_folder",
    # an iCloud shared album's public link pasted as a source (tagpup.web.gather_routes, services.sources.icloud_link
    # .parsed): an https address of icloud.com, sealed and never shown again, never a path of this machine
    "link",
    # a OneDrive connection's folder chooser (tagpup.web.gather_routes): the connection's id (its `folder` is below);
    # a source's Fetch pressed by the owner, a done OneDrive source run again (a flag); the Storage section's Look again
    # (tagpup.web.activity_routes, a flag)
    "account", "again",
    # flags, numbers, modes, text
    "acknowledged", "action", "after", "all", "apply", "base", "before", "bulk", "camera_model", "cloud",
    "date_taken", "day", "direction", "dry_run", "for_good", "force", "group", "grouping", "has_face", "hidden_from_autocomplete",
    "days", "include_hidden", "kind", "what", "lease", "let_go", "level", "limit", "md", "media", "mode", "offset", "only_folder", "op", "order", "override",
    "page", "passcode", "page_writes_tags", "quiet", "raw", "reason", "recursive", "retire", "run", "runs", "scope", "seconds",
    "section", "shift_minutes", "show", "aside", "show_matched", "size", "stamp", "text", "threshold", "title", "undo", "stored", "v",
    "values", "window", "year",
    # ids, names, tags (`among`: a cloud item, a tag alone or a person, services.today.among_of refuses a folder)
    "among", "db_name", "face_id", "face_ids", "id", "ids", "job", "library", "name", "new_name", "old_name", "parent_id",
    "people", "person", "person_id", "person_name", "photo", "records", "tag", "tag_id", "tags", "target_tag", "into", "to", "ticket",
    # a resource warning's key: its kind, layer and subject (a program's name, a limit, a port), never a path; a security
    # value's key (POST /api/activity/security/set), one of security_settings.EDITABLE
    "key",
    # which copy of a clip /api/video-file sends ("playable": the library's playable copy of an HEVC clip)
    "copy",
    # Hold updates' true or false (POST /api/activity/updates/hold)
    "held",
    # The phone alerts' ntfy server, an https address, and topic (POST /api/alerts/set)
    "server", "topic",
    # What visitors at the closed public address are told (POST /api/activity/public-address/close)
    "sentence",
})

#: Read by a route and a path, resolved somewhere else, each with where.
RESOLVED_ELSEWHERE = {
    # A new library's root: its name and its folder, a place of this machine, never a root's spelling (roots.placeable
    # refuses one that is not a native absolute folder).
    "root": "web/libraries.create_library -> services/libraries.create -> services/roots.placeable",
    # The library view's sources: the service canonicalises every folder of a source or a union
    # (tagpup.services.library_view._source_of; the selection's source is read by the same function).
    # (POST /api/activity/security/set's `value` is a whole number, security_values.length_of: no path.)
    "value": "services/library_view._source_of canonicalises a folder source and each member of a union",
    "rows": "services/library_view.covers -> _source_of canonicalises each browse row's folder source and union",
    "selection": "services/selection.read -> library_view sources; its `paths` are resolved by roots_ingress._selected_paths",
    "params": "bulk edit's parameters: tags and people, by id; the photos are the selection's",
    # The roots routes: a place being chosen, or seen (LEFT_ALONE).
    "location": "/api/roots, left alone on purpose",
    "address": "/api/roots/add: the share's own address of a root, kept as given (/api/roots, left alone on purpose)",
    "from": "/api/roots (a place the page saw) and tags_merge (a tag): left alone / no path",
}

#: URL variables of the routes, and no path.
#: provider: a sign-in provider's name (oidc); token, n and rest: a public link's token, its item, anything else under
#: /s/ (tagpup.web.share_routes), none a path; service: a connected account's service (tagpup.web.connected_routes).
URL_VARIABLES = frozenset({"name", "change_id", "provider", "token", "n", "rest", "service"})

#: Helpers that read a request parameter by a name their caller gives; the callers' literal names are read below.
NAMED_BY_CALLER = {"_int_arg": 0, "int_arg": 0}

#: Functions that read a parameter by a name from a table, each with the table: its names are classified below.
NAMED_BY_TABLE = {"require": "auth.BY_OP, the key each route's role is asked by"}

#: The parameters that name a folder; on an /api/folder/ route, `path` does too.
FOLDER_KEYS = frozenset({"folder", "folder_path", "folder_paths"})

#: Routes outside /api/folder/ whose `path` is a folder too: the Folders tab opens a branch from the disk (#3973).
FOLDER_PATH_ROUTES = frozenset({"/api/library/folder-children"})

#: Routes that read a folder and are not roots_ingress.ADDING, each with why: a folder at a previous place that is gone is
#: then answered as the route answers any folder that is not there.
NOT_ADDING = {
    "/api/folder/auto-apply": "writes what a run of the page's open folder offered",
    "/api/folder/automatch": "reads the faces of photos the library holds",
    "/api/folder/index-cancel": "names a folder queued, by its key",
    "/api/folder/index-status": "names a folder queued, by its key",
    "/api/folder/on-disk": "asks whether folders the library holds are still there; a gone one answers gone",
    "/api/folder/remove": "takes the library's rows away; the folder need not exist",
    "/api/folder/suggest-cancel": "names a run, by its folder's key",
    "/api/folder/suggest-start": "the folder the page has open, scanned first",
    "/api/folder/suggest-status": "names a run, by its folder's key",
    "/api/collections/add": "adds the photos the library holds under the folder: its rows, not the disk",
    "/api/gather": "filters the library's gatherings by the folder each was made for: a gone one lists none",
    "/api/gather/create": "a folder the library holds, refused when not there in the gathering's own sentence",
    "/api/gather/folder": "Choose the folder: a folder the library holds, refused when not there in the gathering's own sentence",
    "/api/gather/import": ("the event folder or the place Create folder makes one in, refused when gone in the import's "
                           "own sentence (FOLDER_GONE, which the page answers with Choose the folder)"),
    "/api/gather/onedrive/folders": "a OneDrive folder's reference, never a path: onedrive.checked refuses a slash",
    "/api/gather/onedrive/choose": "a OneDrive folder's reference, never a path: onedrive.checked refuses a slash",
    "/api/gather/sources/remove": "which OneDrive source of the account, its folder's reference, never a path",
    "/api/gather/fetch": "which OneDrive source of the account to fetch, its folder's reference, never a path",
    "/api/history": "filters the journal by a folder the library holds or held: its rows and the paths changes recorded",
    "/api/library/ids": "a library view's folder source: the library's rows, not the disk",
    "/api/name-faces/scope": "counts what the library holds under the folder",
    "/api/name-faces/start": "names faces the library holds under the folder",
    "/api/sync": "a folder the library holds; a gone one is what sync is for",
    "/api/sync/review/ignore": "a folder sync found, recorded as ignored",
    "/api/sync/review/include": "a folder sync found, queued as found",
}


#: Routes the gate lets through while the roots are unplaced that read a path on one request only: each route's path
#: keys, each with the refusal that request gets (a RootsError, 409, with the roots sentence); the rest of the route reads
#: no path. The keys the route reads must be exactly these, so a second one read later is classified here first.
LET_THROUGH_READING = {
    "/api/history": {"folder": "refused by journal.folders_named (tests/test_roots_unplaced.py)"},
}


def _is_request(node, names):
    return (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "request"
            and node.attr in names)


def _source(value, helpers=None):
    """'args' or 'body' for the expression request.args / the request's JSON (possibly `... or {}`, or `... if ...
    else {}`), or a call of one of `helpers` {name: 'args' or 'body'}, its module's functions that return one."""
    if isinstance(value, ast.BoolOp):
        value = value.values[0]
    if isinstance(value, ast.IfExp):
        value = value.body
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and not value.args:
        return (helpers or {}).get(value.func.id)
    if _is_request(value, ("args",)):
        return "args"
    if isinstance(value, ast.Call) and _is_request(value.func, ("get_json",)):
        return "body"
    if _is_request(value, ("json",)):
        return "body"
    return None


def _held(func, helpers):
    """{variable: 'args' or 'body'} of the names `func` assigns the request's parameters to, one at a time or as one of
    a tuple (`body, library = _body(), state.require()`)."""
    held = {}
    for node in ast.walk(func):
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1):
            continue
        target, value = node.targets[0], node.value
        pairs = (zip(target.elts, value.elts) if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple)
                 and len(target.elts) == len(value.elts) else [(target, value)])
        for name, given in pairs:
            if isinstance(name, ast.Name) and _source(given, helpers):
                held[name.id] = _source(given, helpers)
    return held


def body_helpers(tree):
    """{name: 'args' or 'body'} of a module's undecorated functions of no parameter that return the request's
    parameters (`def _body(): body = request.get_json(silent=True); return body if isinstance(body, dict) else {}`)."""
    found = {}
    for func in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        if func.decorator_list or func.args.args or func.args.vararg or func.args.kwarg:
            continue
        held = _held(func, {})

        def kind(value):
            value = value.body if isinstance(value, ast.IfExp) else value
            return held.get(value.id) if isinstance(value, ast.Name) else _source(value)
        kinds = {kind(node.value) for node in ast.walk(func) if isinstance(node, ast.Return) and node.value is not None}
        if len(kinds) == 1 and None not in kinds:
            found[func.name] = kinds.pop()
    return found


def parameters_read():
    """{name: [(file, function), ...]} of the request parameters the web layer's handlers read; and the
    [(file, function)] that read one by a name they were not given as a literal."""
    found, unnamed, variables = {}, [], []
    for file in sorted(glob.glob(os.path.join(ROOT, "tagpup", "web", "*.py"))):
        with open(file, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        base = os.path.basename(file)
        if base == "roots_ingress.py":
            continue                         # the ingress reads KEYS by name; it is what is being checked
        helpers = body_helpers(tree)
        for func in ast.walk(tree):
            if isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for decorator in func.decorator_list:
                    for node in ast.walk(decorator):
                        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "<" in node.value:
                            variables.append(node.value)
        for func in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            held = _held(func, helpers)

            def kind_of(expr):
                return held.get(expr.id) if isinstance(expr, ast.Name) else _source(expr, helpers)

            for node in ast.walk(func):
                key, holder = None, None
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ("get", "getlist", "pop") and node.args):
                    holder, first = kind_of(node.func.value), node.args[0]
                elif isinstance(node, ast.Subscript):
                    holder, first = kind_of(node.value), node.slice
                elif (isinstance(node, ast.Compare) and isinstance(node.ops[0], ast.In)):
                    holder, first = kind_of(node.comparators[0]), node.left
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in NAMED_BY_CALLER \
                        and node.args:
                    holder, first = "args", node.args[NAMED_BY_CALLER[node.func.id]]
                else:
                    continue
                if not holder:
                    continue
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    key = first.value
                    found.setdefault(key, []).append((base, func.name))
                else:
                    unnamed.append((base, func.name))
    return found, unnamed, variables


def calls():
    """{(file, function): the names of the functions it calls by a bare name}, for the web layer's modules."""
    found = {}
    for file in sorted(glob.glob(os.path.join(ROOT, "tagpup", "web", "*.py"))):
        with open(file, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        for func in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            found[(os.path.basename(file), func.name)] = {
                node.func.id for node in ast.walk(func) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    return found


def reads_of_routes():
    """{rule: the parameters its handler reads, with those of its own module's functions it calls, at any depth} of every
    /api/ route the two apps serve, as the gate sees the path."""
    found, _unnamed, _variables = parameters_read()
    direct = {}
    for key, wheres in found.items():
        for where in wheres:
            direct.setdefault(where, set()).add(key)
    called = calls()

    def reads(where, seen):
        if where in seen:
            return set()
        seen.add(where)
        names = set(direct.get(where, ()))
        for name in called.get(where, ()):
            names |= reads((where[0], name), seen)
        return names

    routes = {}
    app = web.create_app(runtime=Runtime())
    for rule in app.url_map.iter_rules():
        if rule.rule.startswith("/api/"):
            view = app.view_functions[rule.endpoint]
            routes[rule.rule] = reads((os.path.basename(view.__code__.co_filename), view.__name__), set())
    return routes


class RoutesAreClassified(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes = reads_of_routes()

    def test_the_scan_finds_the_routes(self):
        self.assertGreater(len(self.routes), 80, "the scan found almost no route")
        self.assertIn("path", self.routes["/api/folder/scan"], "a parameter read through a helper is not seen")
        self.assertIn("folder", self.routes["/api/gather/import"], "a body read through its module's _body() is not seen")
        self.assertIn("folder", self.routes["/api/gather/folder"], "nor one read as one of a tuple")

    def test_a_route_let_through_without_placed_roots_reads_no_path(self):
        let_through = {rule: sorted(reads & set(roots_ingress.KEYS)) for rule, reads in self.routes.items()
                       if rule.startswith(roots_gate.LET_THROUGH)}
        self.assertEqual({}, {rule: keys for rule, keys in let_through.items()
                              if keys and keys != sorted(LET_THROUGH_READING.get(rule, ()))},
                         "roots_gate.LET_THROUGH lets a route through that reads a photo's path: take it out, or refuse "
                         "that read while the roots are unplaced and list the route and its key in LET_THROUGH_READING")
        self.assertEqual([], sorted(rule for rule in LET_THROUGH_READING if not let_through.get(rule)),
                         "LET_THROUGH_READING names a route that is not let through or reads no path")
        self.assertEqual([], [prefix for prefix in roots_gate.LET_THROUGH
                              if not any(rule.startswith(prefix) for rule in self.routes)], "a prefix no route has")

    def test_a_route_that_reads_a_folder_adds_it_or_says_why_not(self):
        reading = {rule for rule, reads in self.routes.items()
                   if reads & FOLDER_KEYS or ((rule.startswith("/api/folder/") or rule in FOLDER_PATH_ROUTES) and "path" in reads)}
        self.assertEqual([], sorted(reading - set(roots_ingress.ADDING) - set(NOT_ADDING)),
                         "a route reads a folder: add it to roots_ingress.ADDING if it opens or adds the folder, else to "
                         "NOT_ADDING with why")
        self.assertEqual([], sorted(set(roots_ingress.ADDING) - reading), "ADDING names a route that reads no folder")
        self.assertEqual([], sorted(set(NOT_ADDING) - reading), "NOT_ADDING names a route that reads no folder")
        self.assertEqual(set(), set(roots_ingress.ADDING) & set(NOT_ADDING))


class EveryParameterIsClassified(unittest.TestCase):
    def test_a_parameter_read_is_resolved_by_the_ingress_or_reviewed_as_no_path(self):
        found, _unnamed, _variables = parameters_read()
        self.assertGreater(len(found), 60, "the scan found almost nothing: it no longer reads the routes")
        known = set(roots_ingress.KEYS) | NOT_A_PATH | set(RESOLVED_ELSEWHERE)
        unclassified = {key: where[:3] for key, where in found.items() if key not in known}
        self.assertEqual({}, unclassified,
                         "a route reads a parameter that is neither in roots_ingress.KEYS nor reviewed in this file as "
                         "no path: if it holds a path, add it to KEYS (the ingress resolves it through the root's first "
                         "place), else to NOT_A_PATH")

    def test_every_key_the_ingress_resolves_is_read_by_a_route(self):
        found, _unnamed, _variables = parameters_read()
        self.assertEqual([], [key for key in roots_ingress.KEYS if key not in found])

    def test_a_name_is_never_both_resolved_and_called_no_path(self):
        self.assertEqual(set(), set(roots_ingress.KEYS) & (NOT_A_PATH | set(RESOLVED_ELSEWHERE)))

    def test_a_parameter_read_by_a_name_that_is_not_a_literal_is_a_helper_whose_callers_give_literals(self):
        _found, unnamed, _variables = parameters_read()
        helpers = set(NAMED_BY_CALLER) | set(NAMED_BY_TABLE)
        self.assertEqual([], [where for where in unnamed if where[1] not in helpers],
                         "a handler reads a parameter by a name it computes: classify it by hand")

    def test_a_name_a_table_reads_by_is_no_path(self):
        self.assertLessEqual({key for key, _needs in auth.BY_OP.values()}, NOT_A_PATH)

    def test_a_url_variable_is_no_path(self):
        _found, _unnamed, variables = parameters_read()
        names = set()
        for text in variables:
            for part in text.split("<")[1:]:
                names.add(part.split(">")[0].split(":")[-1])
        self.assertLessEqual(names, URL_VARIABLES)


if __name__ == "__main__":
    unittest.main()
