"""Who a request may come from: a page on this machine, served by this server.

The apps hold a private photo library and bind a port on the machine, so the Host
check is what keeps a page on the internet from talking to them through the browser,
and the Origin check what keeps another local page from doing the same. Both were
scripts/localserver.py's, run at the top of every handler; here they are one
`before_request` hook, so no route can forget.

The same hook answers what is this PC's alone (THIS_PC_ONLY) to this PC's addresses only, whatever address the server
listens on: a second guard beside the loopback sockets (tagpup.web.app.bind; DECISIONS 2026-09-26, 2026-12-30). Every route is in it or listed with why it is not (tests/test_every_route_answers_this_pc_or_says_why.py).

The app is made for each door (docs/plans/logins-roles-and-public-access.md, "Two doors"): the local door, today's ports, trusts
this PC by its address as before; the remote door, ports of its own a proxy on this PC forwards to, trusts the socket,
not the address (every request a proxy forwards comes from this PC's address). There the Host must be one of
TAGPUP_REMOTE_HOSTS; what acts on this PC's desktop, the launcher's drain and the bootstrap's first admin are refused
by door whatever the role (refused_by_door), the rest of THIS_PC_ONLY is a signed-in person's by their role
(SIGNED_IN_MAY: the admin signed in at the private door has this PC's powers, but its desktop; DECISIONS 2026-12-20);
and no file is served by its path. Who is asking is tagpup.web.auth's.
"""
import os
import urllib.parse

from flask import abort, current_app, request

from tagpup.core import serving
from tagpup.web import responses

#: The only hosts the apps answer to.
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

#: The two doors an app may be (tagpup.web.app.create_app's `door`).
LOCAL_DOOR, REMOTE_DOOR = "local", "remote"
DOORS = (LOCAL_DOOR, REMOTE_DOOR)
# The public door is a remote door on a port of its own where the admin is a contributor (tagpup.web.app.create_app's
# `public`, is_public, tagpup.web.auth), the one a proxy open to the internet forwards to (Tailscale Funnel, a tunnel);
# the remote door proper stays the private address, a tailnet's, where the admin's powers are (the plan's Q5, as the
# owner reshaped it 2026-12-12). Its name, recorded as a session's door, is the accounts service's PUBLIC_DOOR.

#: The headers a proxy adds to what it forwards (a reverse proxy, `tailscale serve`, a tunnel): a request carrying one
#: was not made by this PC's own browser, whatever address it came from (own_browser).
PROXY_HEADERS = ("X-Forwarded-For", "X-Forwarded-Host", "X-Real-Ip", "Forwarded", "Cf-Connecting-Ip",
                 "Cf-Access-Jwt-Assertion", "Tailscale-User-Login")

#: Why a file is not served by its path to a request that is not this PC's own browser (own_browser): from anywhere
#: else a photo or a clip is asked for by its id, a row of the library the URL names (#4293).
BY_ID_ONLY = responses.BY_ID_ONLY

#: The addresses of this PC, as a request's remote address: what answers this PC only (THIS_PC_ONLY)
#: takes a request from one of these and refuses any other.
LOOPBACK = frozenset({"127.0.0.1", "::1", "::ffff:127.0.0.1"})

_VIEWS = "The library's views answer this PC only"
_ACTIVITY = "The Activity page is seen from this PC, or by the admin signed in"
_DESKTOP = "This PC's desktop and folders answer this PC only"

#: What answers this PC only, each a path and every path under it, with the sentence a request from any other address
#: is refused with (403, the pages' JSON error, tagpup.web.responses.error): the library's views carry photo paths and
#: names and the pictures are of people; Name faces from tags works on the whole library; the Activity page covers
#: every library of the home; the roots are this machine's map; a drain is a launch's or an install's on this machine
#: (tagpup.web.lifecycle, which also asks for the launcher's token). Paths as the app sees them, under the library the URL
#: names (tagpup.web.libraries.LibraryFromUrl). The desktop's routes start a program or a dialog on this PC, and the
#: folder names are this PC's (#4294). At the remote door the entries of SIGNED_IN_MAY are a signed-in person's by role,
#: and the rest are refused whoever asks (refused_by_door).
#: The admin's Usage view (tagpup.web.usage_routes): who looked at what, and recording on or off. Not /api/usage itself,
#: which a page reports to at either door.
USAGE_VIEWS = tuple("/api/usage/" + name for name in ("summary", "popular", "people", "person", "recording", "clear"))
_USAGE = "What people look at is shown and changed from this PC, or by the admin signed in"
_COLLECTIONS = "Collections are kept from this PC, or by a person signed in"
_SHARES = "Public links are made and revoked from this PC, or by a person signed in whom the admin allows"
_ALBUMS = "Albums are seen from this PC, or by a person signed in"
_CONNECTED = "Connected accounts are managed from this PC, or by the admin signed in"
_GATHER = "Gatherings are kept from this PC, or by the admin signed in"
_DROP = "Drop links are made and closed from this PC, or by the admin signed in"

#: The first admin's making: this PC's alone (THIS_PC_ONLY), but for the private address's claim by the setup code in a
#: container (setup_claim).
FIRST_ADMIN = "/api/accounts/first-admin"

THIS_PC_ONLY = (
    ("/api/library", _VIEWS),
    ("/api/today", _VIEWS),
    ("/api/photo-thumb", _VIEWS),
    ("/api/video-file", _VIEWS),
    ("/api/clip", _VIEWS),
    ("/api/name-faces", "Naming faces works on the whole library and answers this PC only"),
    ("/activity", _ACTIVITY),
    ("/api/activity", _ACTIVITY),
    # The phone alerts' settings: this PC's alone, refused at the remote door whoever asks.
    ("/api/alerts", "Phone alerts are set on this PC only"),
    ("/api/roots", "Roots are shown and changed from this PC, or by the admin signed in"),
    ("/api/databases/create", "A library is made from this PC, or by the admin signed in"),
    # Before /api/accounts: the first entry a path is under is its own, so the first admin stays refused by door while
    # the accounts and the sign-in providers are the admin's (SIGNED_IN_MAY).
    (FIRST_ADMIN, "The admin account is made on this PC only"),
    ("/api/accounts/sign-in-providers", "Sign-in with Google is set from this PC, or by the admin signed in"),
    ("/api/accounts", "Accounts are managed from this PC, or by the admin signed in"),
    *((path, _USAGE) for path in USAGE_VIEWS),
    ("/api/collections", _COLLECTIONS),
    ("/api/shares", _SHARES),
    ("/api/albums", _ALBUMS),
    # Before /api/connected: its own sentence, to another address at the local door.
    ("/api/connected/clients", "A service's client is set from this PC, or by the admin signed in"),
    ("/api/connected", _CONNECTED),
    ("/api/gather", _GATHER),
    ("/api/drop", _DROP),
    ("/api/server/drain", "Only a launch or an install on this machine may drain this server"),
    ("/api/browse-folder", _DESKTOP),
    ("/api/photo/open", _DESKTOP),
    ("/api/photo/open-explorer", _DESKTOP),
    ("/api/autocomplete-folder", _DESKTOP),
)

#: The entries of THIS_PC_ONLY that are this PC's only because nobody signs in at the local door: the library's views,
#: the accounts and the Usage view, and what the admin signed in at the private door does as this PC does (the Activity
#: page, roots, a library made, the sign-in providers, a service's client; DECISIONS 2026-12-20). On the remote door a
#: signed-in person reaches them by their role (tagpup.web.auth.NEEDS); every other entry the remote door refuses
#: whatever the role (refused_by_door): what acts on this PC's desktop, the drain, the first admin, and Name faces from
#: tags and the folder autocomplete, which no page calls.
SIGNED_IN_MAY = ("/api/library", "/api/today", "/api/photo-thumb", "/api/video-file", "/api/clip", "/activity",
                 "/api/activity", "/api/roots", "/api/databases/create", "/api/accounts/sign-in-providers",
                 "/api/accounts", *USAGE_VIEWS, "/api/collections", "/api/shares", "/api/albums",
                 "/api/connected/clients", "/api/connected", "/api/gather", "/api/drop")

#: The routes that read a file the request names by its path, for an <img> or a <video>: the one kind of request a page
#: of another site can make without an Origin header, so a browser's Sec-Fetch-Site says where it came from (#3724); a
#: thumbnail, a clip or a face's crop as much as the file, since its load or error says what the library holds (#4295).
FILE_READS = ("/api/photo-file", "/api/video-file", "/api/photo-thumb", "/api/clip", "/api/face-crop",
              "/api/albums/download")


def from_this_pc(remote):
    """Is `remote`, a request's address, this PC?"""
    return remote in LOOPBACK


def own_proxy(remote, at=LOCAL_DOOR, public=False):
    """Is `remote`, a request's address, the proxy of the door `at` (LOCAL_DOOR or REMOTE_DOOR; `public`: the public
    door), the one peer whose X-Forwarded-For says the client's address (tagpup.web.auth.client_address)? This PC's
    loopback, where `tailscale serve` or a tunnel on this PC connects from; in a container (serving.in_a_container) the
    remote door's Tailscale sidecar alone (serving.TAILNET_SIDECAR) and the public door's Funnel sidecar alone
    (serving.FUNNEL_SIDECAR), and this PC's door none: its loopback is TagPup's own, and no proxy forwards to it."""
    if not serving.in_a_container():
        return from_this_pc(remote)
    if at != REMOTE_DOOR:
        return False
    return remote == (serving.FUNNEL_SIDECAR if public else serving.TAILNET_SIDECAR)


def _entry(path):
    for prefix, sentence in THIS_PC_ONLY:
        if path == prefix or path.startswith(prefix + "/"):
            return prefix, sentence
    return None, None


def this_pc_only(path):
    """The sentence a request for `path` from another address is refused with, or None when `path` is not this PC's
    alone. `path` is a request's path or a route's rule: every entry of THIS_PC_ONLY is spelled out, so a rule's
    variable parts come after it."""
    return _entry(path)[1]


def refused_by_door(path):
    """The sentence the remote door refuses `path` with whoever asks, or None: what is this PC's alone, but
    SIGNED_IN_MAY's entries, which a signed-in person's role decides."""
    prefix, sentence = _entry(path)
    return None if prefix in SIGNED_IN_MAY else sentence


def setup_claim():
    """Is the request the private address's claim of the first admin by the setup code: a POST of FIRST_ADMIN exactly, no
    library named before it, at a remote door that is not the public one, in a container (serving.in_a_container)? The
    one request of THIS_PC_ONLY the remote door lets through (docs/plans/linux-install.md, "The setup code"); the route
    asks for the code, and answers 404 once anyone has an account."""
    return (door() == REMOTE_DOOR and not is_public() and serving.in_a_container() and request.method == "POST"
            and request.path == FIRST_ADMIN and not request.script_root)


def door():
    """The door of the app answering the request: LOCAL_DOOR or REMOTE_DOOR (tagpup.web.app.create_app). The public door
    is a remote door (is_public)."""
    return current_app.config.get("DOOR", LOCAL_DOOR)


def is_public():
    """Is the app answering the request the public door: a remote door where the admin is a contributor?"""
    return bool(current_app.config.get("PUBLIC"))


def own_browser():
    """Is the request this PC's own browser's: from this PC's address, for one of this PC's names (LOCAL_HOSTS, not a
    name in TAGPUP_ALLOWED_HOSTS), and carrying no header a proxy adds (PROXY_HEADERS)? `tailscale serve` and a tunnel
    connect from this PC's own address, so the address alone cannot say it (DECISIONS 2026-11-14); their Host is the
    name they were reached by. Never on the remote door. What a file named by its path is served to (BY_ID_ONLY,
    #4293)."""
    return (door() == LOCAL_DOOR and from_this_pc(request.remote_addr)
            and hostname_of(request.headers.get("Host", "")) in LOCAL_HOSTS
            and not any(name in request.headers for name in PROXY_HEADERS))


def hostname_of(authority):
    """The host out of a `host[:port]` authority, brackets and all handled.

    `[::1]:8000` -> `::1`, `localhost:8000` -> `localhost`. Returns it lowercased,
    since hostnames are not case-sensitive and the allow-list is written in lower case.
    """
    authority = (authority or "").strip()
    if authority.startswith("["):
        end = authority.find("]")
        if end != -1:
            return authority[1:end].lower()
    return authority.split(":")[0].lower()


def _named(variable):
    named = (name.strip().lower() for name in os.environ.get(variable, "").split(","))
    return tuple(name for name in named if name)


def allowed_hosts():
    """The hosts a request at the local door may be for: this PC's, and the names in TAGPUP_ALLOWED_HOSTS
    (comma-separated, exact): the one name the owner's phone reaches this PC by through `tailscale serve` (DECISIONS
    2026-11-14). It is the server's environment, so a changed name counts from the server's next start."""
    return LOCAL_HOSTS + _named("TAGPUP_ALLOWED_HOSTS")


def remote_hosts():
    """The hosts a request at the remote door may be for: the names in TAGPUP_REMOTE_HOSTS (comma-separated, exact),
    the names a proxy on this PC is reached by (`photos.example.org`); never this PC's own. A name may carry its port
    (`pc.example-tailnet.ts.net:8443`): then only that name at that port is the remote door's, and the local door refuses it,
    so one name a proxy answers on two ports serves both doors (`tailscale serve`, one name a machine). None set: the
    remote door is not bound (tagpup_web.py), and an app of it answers no Host."""
    return _named("TAGPUP_REMOTE_HOSTS")


def public_host():
    """The public door's name, as a stranger's browser reaches it: TAGPUP_PUBLIC_HOST, one name, declared
    and never guessed from TAGPUP_REMOTE_HOSTS (where the private door's name may come first). A proxy open to the
    internet answers it at 443 (Tailscale Funnel, a tunnel), so a `:443` is left off. None when it is not set."""
    named = _named("TAGPUP_PUBLIC_HOST")
    if not named:
        return None
    return named[0][:-len(":443")] if named[0].endswith(":443") else named[0]


def _names_the_public(host, public):
    """Is the remote door's name `host` the public door's name `public` (public_host), with or without its `:443`."""
    return public is not None and host in (public, public + ":443")


def public_is_remote():
    """Is the public door's name (public_host) one the remote door answers (remote_hosts, with or without its `:443`):
    else no request reaches a public door, and nothing is made for one."""
    public = public_host()
    return any(_names_the_public(host, public) for host in remote_hosts())


def private_hosts():
    """The remote door's names but the public door's (remote_hosts less public_host, with or without its `:443`): the
    private address, where the admin's powers are. All of remote_hosts when no public name is declared: the public
    name is declared, never guessed (public_host)."""
    public = public_host()
    return [host for host in remote_hosts() if not _names_the_public(host, public)]


def both_doors():
    """The names both doors would answer, sorted: in TAGPUP_ALLOWED_HOSTS and TAGPUP_REMOTE_HOSTS, or a name of this PC's
    own (at any port) named for the remote door. A tunnel pointed at the local door would be let in by such a name with
    no sign-in, so the server does not start with one (tagpup_web.py)."""
    local = allowed_hosts()
    return sorted(name for name in remote_hosts() if name in local or hostname_of(name) in LOCAL_HOSTS)


def _admits(authority, allowed, barred=()):
    """Is `authority` (`host[:port]`) one of `allowed`: a name without a port by its host, a name with one exactly; and
    not one of `barred` (the remote door's names with a port, at the local door)."""
    authority = (authority or "").strip().lower()
    if authority in barred:
        return False
    return hostname_of(authority) in allowed or authority in allowed


def hosts_of(which):
    """The hosts a request at door `which` may be for."""
    return remote_hosts() if which == REMOTE_DOOR else allowed_hosts()


def refusal(host, origin=None, allowed=None, barred=()):
    """Why a request with these Host and Origin headers is refused, or None. `allowed` is the door's hosts (hosts_of),
    the local door's when not given; `barred`, names it refuses though their host is allowed (barred_at)."""
    allowed = allowed_hosts() if allowed is None else allowed
    if not _admits(host, allowed, barred):
        return "Forbidden: Invalid Host Header"
    if origin and not _admits(urllib.parse.urlparse(origin).netloc, allowed, barred):
        return "Forbidden: Cross-Origin Requests Denied"
    return None


def barred_at(which):
    """The names door `which` refuses though their host is its own: at the local door, the remote door's names."""
    return () if which == REMOTE_DOOR else remote_hosts()


def cross_site(path, fetch_site):
    """Is this a request for a file's bytes (FILE_READS) that a page of another site made? A browser says so in
    Sec-Fetch-Site: 'cross-site'. Our own pages ask 'same-origin'; a request that says nothing (a program, an old
    browser) is not a page's embed and passes."""
    return fetch_site == "cross-site" and any(path == route or path.startswith(route + "/") for route in FILE_READS)


def guard():
    """Refuse the request, 403, unless its Host and Origin are its door's (hosts_of), and one for what is this PC's
    alone: at the local door from any other address (this_pc_only), at the remote door from anyone (refused_by_door),
    whatever its method (OPTIONS and HEAD too). Registered as the first before_request hook on every app
    (tagpup.web.app), so a refused request reaches no other hook and no route."""
    which = door()
    problem = refusal(request.headers.get("Host", ""), request.headers.get("Origin"), hosts_of(which), barred_at(which))
    if problem:
        abort(403, description=problem)
    if cross_site(request.path, request.headers.get("Sec-Fetch-Site")):
        return responses.error(403, "A file is not served to a page of another site")
    if which == REMOTE_DOOR:
        sentence = None if setup_claim() else refused_by_door(request.path)
    else:
        sentence = this_pc_only(request.path) if not from_this_pc(request.remote_addr) else None
    if sentence is not None:
        return responses.error(403, sentence)
    return None
