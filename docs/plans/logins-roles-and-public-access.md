# Logins, roles and public access: family can sign in from anywhere and see only what their role allows
Status: a design; cut 0 built (bfcdc938). Written 2026-12-11 at the owner's request; reshaped the same day to the
add-on model (owner, 2026-12-11: "native login support vs cloudflare", nothing in a private repository that could
benefit others), see "Sign-in: the native core and identity add-ons". Supersedes
[family-read-only-access-over-tailscale.md](family-read-only-access-over-tailscale.md) (its route table and its "a new route
is refused until classified" rule are kept; its trust in a header from a loopback address is replaced, see "Two doors").
Live count: not a data feature. Accounts today: 0. The surface, counted from the code 2026-12-11: 119 route declarations
in `tagpup/web/` (68 GET, 50 POST, 1 any), 41 of them in `tagpup_routes.py` and 21 in `faces_page_routes.py`; 11 path prefixes
answer this PC only (`security.THIS_PC_ONLY`). Six library files in the owner's home.
Domains: Integration (the servers, the doors, the guards, the routes, the pages' shell); Data (the accounts file, the
journal's actor column, the one migration); Views (what a viewer's grid lists, the hidden tag); Files (the file-serving
routes keyed by id). Integration reviews the seams; the security reviewer (`.claude/agents/tagpup-security-reviewer.md`)
reviews every cut.

## In one screen (the phone summary)

- **Three roles.** Admin (you: everything), Contributor (tags, captions, names faces, rates, dates; cannot delete,
  rename, sync, change settings or roots, or manage people's accounts), Viewer (sees everything a photo is about: its
  caption, title, tags, people and faces, dates and metadata; searches, On This Day, shares a picture; writes nothing).
  A person is given a role **per library**, so a viewer of one library does not even learn the others exist. Hiding a
  photo's details is for **guests and public links**, a later step, not for family viewers (owner, 2026-12-11).
- **Accounts live in one new file beside the libraries** (`data/accounts/accounts.db`, a folder of its own so the picker never offers it as a library), not in any library: a person spans
  libraries. Passwords are stored as scrypt hashes; a session is a random token in a cookie the page's scripts cannot
  read; signing out everywhere, disabling a person, or changing their role takes effect on their next request.
- **No email server.** You add a person and TagPup gives you a one-time invite link (valid 7 days) to text them; they
  choose their password. A forgotten password is a new link from you. Google sign-in is an optional later cut.
- **Two doors.** The door you use today (this PC, port 8090) stays exactly as it is: no login, full access.
  A second door, on its own ports and also bound to this PC only, is the only thing a phone or the internet is ever
  pointed at, and every request through it needs a signed-in session. Which door a request came through is decided by
  the port it arrived on, never by its address or a header, so a proxy can never turn a stranger into "this PC".
- **One table decides every route.** Each route is `public` (the sign-in page), `view`, `contribute` or `admin`, or this
  PC only. A route nobody classified is refused, and a test fails the build until it is classified.
- **Who did what.** Every change in a library's history records the person who made it; a contributor can undo only
  their own changes.
- **Sign-in is TagPup's own; anything else is an add-on.** The core is native sign-in: TagPup's accounts, passwords and
  session cookie, which work on any door with nothing else installed. An **identity add-on** (Cloudflare Access,
  Tailscale's identity headers, later OpenID Connect) is a module in this repository behind one small interface: it
  only says *who* a request is, verified its own way, and the core decides what that person may do. A door is
  configured with at most one add-on, by environment values; with none it uses native sign-in. Which add-on a
  deployment uses, and its values (a team domain, an audience tag, a host name), are configuration in that
  deployment's private repository, never code there (owner, 2026-12-11).
- **Phase two, the internet.** One way the add-ons serve: **Cloudflare Tunnel** to `photos.example.org`, with the
  **Cloudflare Access** add-on as the one sign-in on that name (a Google account or an emailed code; no TagPup password
  for family, owner 2026-12-11). No router port is opened, the home IP is never published, and no dynamic DNS is
  needed: the tunnel dials out. The price is that Cloudflare decrypts the traffic at its edge. Plex's own trick
  (publishing the home IP under a name with a wildcard certificate) is explained below and not recommended for a
  library of children's photographs.
- **The security review found two serious holes in the code of the time** (a library name from the URL could reach files
  outside the data folder; `/api/photo-file` served any picture on the PC), reachable from a web page you open and from
  your tailnet. Cut 0 closed the first and cut 1 the second.
- **Build order.** Cut 0, then five cuts for phase one, each under the branch budget; phase two is configuration plus
  one small cut. Nothing in phase two is switched on until phase one's security review closes with no `data` or `wrong` row.

## How comparable self-hosted apps do it, and what we take

Read 2026-12-11; each product's docs, links at the end.

| App | Roles | Scope of a grant | Sign-in | Remote access | What TagPup takes |
|---|---|---|---|---|---|
| **Plex** | Owner; Friends (other Plex accounts); Managed (Home) users | Per library; labels allow or exclude items per friend (Plex Pass) | A Plex account, at plex.tv | The server reports its public IP to plex.tv and gets a certificate for `*.<id>.plex.direct`; needs a forwarded port (32400) or falls back to Plex's slow relay | Per-library grants; a label (tag) that hides items from a person; the idea of an outer service that knows the address. Not the open port. |
| **Immich** | Admin; user | Per user's own library; albums shared as editor or viewer; partner sharing of a whole library | Local password, or OAuth/OIDC with a role claim | You bring a reverse proxy | Editor/viewer as the two non-admin levels; the first account is the admin; OIDC as a later option. |
| **PhotoPrism** | Admin, (manager), user, contributor, viewer, guest (most in paid editions) | Library-wide; guest limited to shared links; contributor to an upload folder | Local password; OIDC in paid editions | You bring a proxy | That six roles is too many for a family; viewers cannot see "private" photos (our hidden tag). |
| **Jellyfin** | Administrator; user with checkboxes | Per library ("enable access to these libraries"); allowed and blocked tags; parental rating | Local password; SSO by plugin | You bring a proxy | Per-library access as the unit; **blocked** tags work reliably, **allowed** tags are reported flaky, so we take block-only. |
| **Nextcloud** | Admin; group admin; user | Per share; groups | Local password, 2FA apps, OIDC/SAML apps | You bring a proxy | Brute-force throttling per address and per account; "sign out every device" from the admin page. |

The lesson across all five: **roles are few, and the real control is which libraries a person sees.** Every app that let
roles multiply (PhotoPrism) ended up with documentation that cannot say what a role does. Three roles and a per-library
grant is the whole model; the hidden tag is the one fine-grained control, and it is optional.

## Roles and what each may do

A person holds one role per library they are granted. There is no "global contributor". The admin is home-wide: the
first account made, and any account the admin marks admin. A library a person is not granted does not exist for them: its
URL answers 404 exactly as an unknown name does, and the picker does not list it.

| Action (route group) | Viewer | Contributor | Admin | This PC, no login |
|---|---|---|---|---|
| Home / On This Day, the grid, folders, people, tags, search, a photo large, a clip plays | yes | yes | yes | yes |
| Share on Today (an image painted in the browser, no metadata) | yes | yes | yes | yes |
| See what a photo is about: caption, title, tags, people and faces, Date Taken, its XMP and camera fields, location | yes | yes | yes | yes |
| Download the original file | yes (owner, 2026-12-11) | yes | yes | yes |
| Tag, caption, title, rating, Date Taken, rotate | no | yes | yes | yes |
| Name, unname, exclude faces; Identify Faces; Suggest | no | yes | yes | yes |
| Add a tag to the tree, rename a tag | no | yes (add); rename no | yes | yes |
| History: see changes | no | own only | all | all |
| Undo a change | no | own only | any | any |
| Rename files, Smart Rename, delete, Convert, Make smaller, time shift a folder | no | no | yes | yes |
| Index, sync, add folders, the folder manager | no | no | yes | yes |
| Library settings, On This Day's hidden list | no | no | yes | yes |
| Accounts: add, invite, change role, disable, sign out everywhere | no | no | yes | yes |
| Activity page, roots, make a library, Name faces from tags, drain | no | no | no (this PC only, as today) | yes |

Why contributors cannot delete or rename: those are the only writes that move or remove the owner's files, and a
rename across a share is not undone by the journal alone. Every contributor write is a journaled field change that the
admin can undo from History by the person's name.

**Viewers see what the photos are about (owner, 2026-12-11).** A viewer is family: they see the same metadata a
contributor does (the caption and the rest of the XMP, the people and their faces, the tags, the dates); they only cannot
change it. No viewer projection strips anything. What a photo's details reveal is limited only for the two kinds of
access that come after phase one and are not family: a **guest** (a person given a few albums or photos, not a library)
and a **public link** (anyone holding it). Those get a stripped projection, designed when they are planned: a re-encoded
picture with no metadata, no paths, no names unless the sharer ticks them, as On This Day's Share already does.

**The hidden tag (optional, cut 5).** A library setting names one tag (default `Private`); a photo carrying it, or a tag
under it, is left out of every list a **viewer** is shown, and its file and thumbnail answer 404 to them. Block-only,
as Jellyfin's reliable half: there is no "allowed tag" mode. It is enforced in one place, the Views domain's query
builder (`tagpup.store.library_view`), never in a page.

## Accounts and sign-in

**Where they live.** `data/accounts/accounts.db`, a SQLite file in a folder of its own beside the libraries (every `.db` in `data/` is a library to the picker) in `TAGPUP_HOME`, opened only through
`tagpup/store/db.py` (journal mode, busy timeout, write lock) by a new repository `tagpup/store/accounts.py`, changed
only by a new service `tagpup/services/accounts.py`. Not in a library: a person spans libraries, and a library copied to
another machine must not carry its owner's password hashes with it. Not in `config.ini` (nothing reads it).

| Table | Columns | Note |
|---|---|---|
| `people` | id, login (unique, case-folded), email (unique, case-folded, nullable), display_name, password_hash (nullable: a person who signs in only through an identity add-on has none), is_admin, disabled_at, created_at, password_changed_at | login is what they type for native sign-in; email is who an add-on says they are; display name is what History shows |
| `grants` | person_id, library (the library's file name, case-folded), role (`viewer` / `contributor`) | admin needs no grant |
| `sessions` | token_hash (SHA-256 of the token), person_id, created_at, last_seen_at, expires_at, door, user_agent, address | the token itself is never stored |
| `invites` | token_hash, person_id, expires_at, used_at | one use, 7 days |
| `events` | at, person_id, kind (`signed in`, `failed`, `locked`, `invited`, `role changed`, ...), address, detail | the audit trail; kept 1 year |

**Passwords.** `hashlib.scrypt`, in the standard library (no new dependency), at OWASP's minimum (N=2^17, r=8, p=1,
which needs `maxmem` raised above Python's 32 MiB default), a 16-byte random salt, the parameters stored with the hash
so they can be raised later and rehashed at the next sign-in. Argon2id is OWASP's first choice and would need the
`argon2-cffi` package; scrypt is its named alternative and keeps the install unchanged. At least 10 characters, checked
against a short list of the most common passwords; no composition rules.

**Sessions.** A 32-byte token from `secrets.token_urlsafe`, sent once in a cookie named `__Host-tagpup`, `HttpOnly`,
`Secure` (the remote door is always reached over HTTPS through the proxy), `SameSite=Lax`, `Path=/`. Stored only as its
SHA-256. Lifetime: 30 days sliding for a viewer, 12 hours sliding for an admin or contributor on the remote door, with
"keep me signed in" giving 30 days. The server keeps an in-memory map from token hash to (person, role per library,
expiry), refreshed from the file at most every 30 seconds and dropped at once by any change the same process makes
(disable, role change, sign out everywhere), so a thumbnail burst does not read SQLite fifty times and a revocation made
on the Users page is immediate; one made by another process is picked up within 30 seconds; a refresh that fails fails
closed (503 on the remote door), never keeping the old map. At most two passwords are hashed at once, and the sign-in
limits are checked before hashing (each scrypt hash holds about 128 MiB). `last_seen_at` is written at most once a minute per session.

**Invites, not email.** Admin adds a person (login, display name, role per library) on the Users page; the server
returns a one-time link `https://<remote host>/welcome#<token>` (the token in the fragment, so it is never in a server
log or a Referer). The person opens it, chooses a password, and is signed in. Reset is a new invite, which ends their
sessions. The very first account is made on the local door ("Make the admin account"), never on the remote door.

**Brute force.** Per account: after 5 failures in 15 minutes, 15 minutes locked (an `events` row, the Users page shows
it). Per address (the client's address as the proxy reports it, read only on the remote door, see "Two doors"): 20
failures in 15 minutes and the address is refused sign-in for an hour. Every failure answers in the same time and with
the same sentence whether or not the login exists. In memory, one server process: a restart clears the counters and
that is acceptable (an edge add-on in phase two, where one is configured, is the second layer).

**The layers, in the order a request meets them** (asked by the owner, 2026-12-11: "is it just a session id?"):
(1) an edge identity add-on where the door has one (Cloudflare Access: a Google sign-in or an emailed code from a list,
its signed token checked by TagPup on every request; phase two); (2) the door, by port: the internet reaches only the signed-in door; (3) the session cookie,
a 256-bit token stored hashed, `HttpOnly`, `Secure`, `SameSite`, expiring and revocable; (4) the route table, a role
check on the server for every route and op, unlisted refused; (5) per-library grants, an ungranted library answering as
an unknown one; (6) brute-force limits per account and per address, one sentence for every failure; (7) CSRF and browser
hardening, `X-TagPup` on writes, Origin, CSP, no framing; (8) the audit trail, sign-in events and the journal's actor.
Passwords are hashed (scrypt, salted, one-way), never encrypted. Later, if wanted: passkeys or TOTP for admin and
contributors, asking for the password again before account changes or deletes, a notice on a new device.

**Second factor.** Not in phase one. An edge add-on such as Cloudflare Access (a Google account or an emailed code) is
in effect the second factor for anyone coming through it. TOTP for admins is an optional later cut if the owner wants
admin on the internet without Access.

**Google sign-in (optional, later).** An OpenID Connect add-on, the person's verified email matched to an account the
admin made (never self-registration). Worth it only if family find passwords a burden; needs a public HTTPS redirect URL,
so it comes after phase two.

## Sign-in: the native core and identity add-ons

Owner, 2026-12-11: custom work such as a Cloudflare integration is an add-on to TagPup, native sign-in is the core,
and nothing goes in a private repository that could benefit others. So every piece of sign-in code is in this
repository; a deployment chooses among the pieces with environment values.

**The core (always there).** Accounts, grants, sessions, invites and events (`tagpup/store/accounts.py`,
`tagpup/services/accounts.py`), the native password sign-in and its session cookie, the doors, the route table and the
role check. A door with no add-on configured uses native sign-in; that is the default for every remote door.

**The interface an add-on fills** (`tagpup/web/identity/__init__.py`, one module per add-on beside it):

| Member | What it is |
|---|---|
| `name` | the value a deployment writes to choose it (`cloudflare-access`, `tailscale`, later `oidc`) |
| `configure(environ_values)` | reads its own settings from the environment at start; missing or malformed settings stop the door from starting, never open it |
| `who(request_environ)` | the verified identity (`{"email"}` or `{"login"}`), `None` when the request carries none, or a refusal sentence when it carries one that fails verification |
| `client_address(request_environ)` | the client's address as this add-on's proxy reports it, for the sign-in limits and the audit only, never for trust |

What an add-on never does: grant a role, make an account, or open a library. Its identity is matched case-folded to
an account the admin made (`people.email`, or `people.login` for an add-on that names logins); no account, or a
disabled one, is refused with "You have not been invited". The core then issues its own session cookie, so a burst of
thumbnails checks one signature, not fifty, and revocation works the same whatever the add-on.

**Choosing one, per door, by environment.** `TAGPUP_IDENTITY_<DOOR>` names the add-on of a door (`<DOOR>` is `REMOTE`
or `PUBLIC`; unset is native). Each add-on reads its own values: `cloudflare-access` reads `TAGPUP_CF_ACCESS_TEAM` (the
team domain whose published keys sign the token) and `TAGPUP_CF_ACCESS_AUD` (the application's audience tag);
`tailscale` reads nothing more. A door whose add-on is named but not configured does not start. The admin role is never
granted through a door whose add-on is `cloudflare-access` (owner Q5), whatever the account.

| Add-on | Verifies by | Trust it needs | Fits |
|---|---|---|---|
| native (core) | TagPup's password, then its session cookie | none beyond TagPup | any door; the default |
| `cloudflare-access` | `Cf-Access-Jwt-Assertion`: signature against the team's published keys, the audience, expiry | the door's only upstream is a Cloudflare tunnel | the public door, family on any phone |
| `tailscale` | `Tailscale-User-Login`, which `tailscale serve` sets and strips from what a client sends | every process that can reach the door's loopback port is trusted to be `tailscale serve`; so it is opt-in, never the default | the tailnet door, when the owner wants no TagPup password there |
| `oidc` (later) | an OpenID Connect code flow | a public HTTPS redirect URL | if family find passwords a burden |

A test per add-on drives it with a forged header, a wrong signature, an expired token, an unknown person and a
disabled one, and every one is refused; a guard test fails the build if any module outside `tagpup/web/identity/`
reads an identity header (`Cf-Access-*`, `Tailscale-User-*`).

## Two doors: the one structural change

Today the servers trust a request by where it came from: bound to loopback, `security.guard` checks the Host and Origin,
and `THIS_PC_ONLY` refuses a request whose `remote_addr` is not loopback. **A reverse proxy on this PC breaks that
trust**: `tailscale serve` and `cloudflared` both connect from 127.0.0.1, so every request they forward already looks like
this PC. That is how the owner's phone reaches the this-PC-only views today (DECISIONS 2026-11-14), and it is exactly why
the same set-up cannot be pointed at the internet.

The fix is to decide trust by **which socket the request arrived on**, which a proxy cannot fake:

| | Local door (today's) | Remote door (new) |
|---|---|---|
| Ports | 8090 (unchanged) | 8091 (new, `tagpup_web.REMOTE_PORT`) |
| Bound to | loopback | loopback (the proxy is on this PC); never `--listen lan` |
| Who is asking | this PC's user: full access, no login (owner may opt in, Q1) | the signed-in person, or nobody |
| Host header accepted | `localhost`, `127.0.0.1`, `::1` only | only the names in `TAGPUP_REMOTE_HOSTS` (a deployment's tailnet name, `photos.example.org`) |
| `THIS_PC_ONLY` routes | answer | refused 403, whatever the role |
| Proxy headers (`X-Forwarded-For`, `Forwarded`, `Cf-Connecting-Ip`, `Tailscale-User-*`) | a request carrying one is refused: a proxy was pointed at the wrong door | the client's address read by the door's identity add-on (`client_address`), for the sign-in limits and the audit only, never for trust |
| Who is asking | n/a | the native session cookie, or the door's identity add-on and then a native session |
| Without a session | n/a | only `public` routes (the sign-in page, its script and style, the welcome page) |

The Host rule makes a misconfigured proxy fail closed: point `cloudflared` at 8090 and every request is refused,
because its Host is `photos.example.org`, which the local door no longer accepts. The proxy-header rule catches a
proxy that rewrites Host to `localhost`. **The owner's tailnet stays on the local door** (owner, 2026-12-11:
"Tailscale and running local PCs seem the same"): `TAGPUP_ALLOWED_HOSTS` keeps naming the phone's tailnet name there,
and a request for that name may carry `tailscale serve`'s headers; a proxy header on a request for a local name is
still refused. The remote door is for family and the internet. A deployment that does not trust its tailnet points
`tailscale serve` at 8091 and leaves `TAGPUP_ALLOWED_HOSTS` unset. The launcher's token for the local door (Q1) waits
until it can let the trusted tailnet in too; until then the local door's trust is as before.

The door is told to the app by `by_port` (it already picks the app by `SERVER_PORT`): the remote port's app is built
with `door="remote"`, one Flask app per (kind, door), so no route ever asks which door it is on; the guards do.

## Where each piece is wired

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| The doors: which ports, which door each is, binding | `tagpup/web/app.py` (`create_app(..., door=)`, `bind_all`, `by_port`), `tagpup_web.PORTS` | Integration | existing, extended |
| Who is asking: the session cookie to a person, before any library is opened | `tagpup/web/auth.py`, a WSGI middleware `auth.Door` wrapped **outside** `libraries.LibraryFromUrl` and inside `lifecycle.wrap` | Integration | new |
| Who an identity add-on says a request is (Cloudflare Access, Tailscale, later OIDC), matched to an account | `tagpup/web/identity/`, one module per add-on behind one interface, chosen per door by `TAGPUP_IDENTITY_<DOOR>`; read by `auth.Door` only | Integration | new (the interface in cut 3, the add-ons in phase two) |
| Whether the person may see the library the URL names | `auth.Door`, using `libraries.names_a_library` and the URL split `LibraryFromUrl` uses (one parser, exported) | Integration | new, reusing |
| What each route needs: `public`, `view`, `contribute`, `admin`, or this PC only; keyed by (route, op) for a route whose body names an op (`/api/library/bulk-edit`'s tags, people, shift, delete), an op not listed refused; a route naming no library refused on the remote door unless classified library-free | one table `auth.NEEDS` beside `security.THIS_PC_ONLY`, read by one `before_request` guard registered right after `security.guard` | Integration | new |
| A route nobody classified | `tests/test_every_route_is_classified_for_roles.py`: every rule of the app's `url_map`, both doors, is in `NEEDS` or `THIS_PC_ONLY`; the default for an unlisted rule at run time is refuse | Integration | new guard |
| Accounts, grants, sessions, invites, events | `tagpup/store/accounts.py` over `data/accounts/accounts.db` (`accounts.file_in`), through `store/db.py` | Data | new |
| Making and changing accounts, checking a password, issuing a session | `tagpup/services/accounts.py` (the only writer), returns `Result` | Data (as stored), Integration (as used) | new |
| Who made a change | `changes.actor` (TEXT, null = this PC or before this feature), set by `services/journal.py` from the actor every service is handed; one migration | Data | new column |
| A contributor undoes only their own | `services/journal.py` undo, refused unless the actor is admin, this PC, or the change's own actor | Data | existing, one check |
| Who started a job | `job_runs.actor`, the same migration; the job runs with the role of the person who started it, checked at the route that starts it | Integration / Data | new column |
| What a viewer's lists leave out (the hidden tag) | `tagpup/store/library_view.py`, the one query builder of every view, given the viewer's role | Views | existing, one clause |
| A file's bytes for a page | `/api/photo-file`, `/api/photo-thumb`, `/api/video-file` accept a photo **id** on the remote door and serve only a row of the library the URL names; the `path=` form answers the local door only | Files / Integration | existing, changed |
| What a viewer gets for a picture and in a reply | the same as a contributor (owner, 2026-12-11); a stripped projection is for guests and public links, planned with them | Views, Files | existing, unchanged |
| The pages: sign-in, 401 to the sign-in page, hiding what the role cannot do | `web/common/api.js` (a 401 goes to `/signin?next=`), `web/common/me.js` (reads `GET /api/me`: login, role, what it may do), `web/signin/` (the page) | Integration | new and existing |
| Users page | `web/workbench/users.js`, a view of the workbench (the rail's Settings group), over `/api/accounts/*` (admin) | Integration | new |
| The CLI and the MCP server | unchanged: they are this PC's user (local door's trust); the CLI's journal actor is `this PC (CLI)` | Integration | existing |
| The indexer and other child processes | unchanged: started by the server or the CLI, they carry the run's actor in the arguments they already take | Integration | existing |
| Security headers on the remote door | `auth.Door`'s `after_request`: `Content-Security-Policy` (self only), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: private` on images | Integration | new |

### The request's path, in order

1. `lifecycle.wrap` (drain gate, unchanged).
2. **`auth.Door`** (new, WSGI): on the remote door, read the cookie, find the session; no session and the path is not
   `public` -> 401 (JSON for `/api/`, a redirect to `/signin` for a page); a library the person has no grant for -> 404
   with the same body as an unknown library. Sets `environ["tagpup.person"]`. On the local door, refuses a request
   carrying a proxy header and sets the person to "this PC". **No library file is opened, migrated or settled before this
   step passes**, which matters: `LibraryFromUrl` resolves (and may migrate) a library, and `attach_library` settles a
   half-done change on the first request; neither may be caused by a stranger.
3. `LibraryFromUrl` (unchanged).
4. `security.guard` (Host per door, Origin, Sec-Fetch-Site, `THIS_PC_ONLY` refused on the remote door by door, not address).
5. **`auth.require`** (new, `before_request`): the route's entry in `NEEDS` against the person's role for this library.
   Refused -> 403 with a sentence (`responses.error`), nothing written, nothing journaled.
6. `attach_library`, `name_faces_routes.refuse_writes_while_naming`, `roots_gate`, `roots_ingress` (unchanged).
7. The route. A service is handed the actor (`g.person`) and passes it to the journal; it does not check roles.

**Why the route table, not decorators.** The codebase already holds its route rules in tables with a test that every
route is listed (`THIS_PC_ONLY`, `name_faces_routes.GUARDED`, `roots_ingress.KEYS`). A decorator can be forgotten; a table
with a guard test cannot. The services stay free of roles: authorization is a property of the door and the route, and a
service called from the CLI is this PC's.

**CSRF.** The Origin check already refuses a cross-site request with an Origin, and `SameSite=Lax` keeps the cookie off
a cross-site POST. To close the gap of a write sent without an Origin, the remote door requires every non-GET request to
carry `X-TagPup: 1`, which only `web/common/api.js` sets and a cross-site form cannot.

## Failure modes the build must answer

- A proxy is pointed at the local door: refused, every request (Host, then proxy headers). Test: a request to the local
  app with Host `photos.example.org`, and one with Host `localhost` plus `X-Forwarded-For`.
- A request on the remote door with a forged `Tailscale-User-Login` or `Cf-Access-Authenticated-User-Email`: ignored
  unless the door's add-on is the one that reads it; identity is the session cookie, or what the door's add-on verified.
- A viewer guesses `/api/photo-file?path=C:\Users\...\secret.jpg`: the `path=` form is not served on the remote door;
  the id form serves only a row of a library they are granted, and not a hidden one.
- A viewer opens an old page and presses Save: 403 with a sentence, nothing written, nothing journaled.
- The admin disables a person mid-session: the next request is 401; a job they started finishes (it was allowed when
  started) and History names them.
- Two tabs, one signs out: the other's next request is 401 and the page goes to sign-in, keeping its address in `next`.
- A server update while people are signed in: sessions are in the file, so the new server knows them; the in-memory map
  is rebuilt from the file at start.
- `accounts.db` is missing or unreadable at start: the remote door answers 503 "Sign-in is unavailable" to everything;
  the local door is unaffected. It never falls back to open.
- A library is renamed: its grants are keyed by file name, so the rename service renames the grants in the same step
  (Data's review); a grant naming no library is shown on the Users page as such.
- A new route is added and not classified: `test_every_route_is_classified_for_roles` fails the build; at run time it
  is refused on the remote door.
- Clock change on the PC: expiry compares stored UTC instants; a session never lives longer than `expires_at`.
- The person's role changes while their page is open: the page's buttons are from `/api/me` at load; the server
  refuses by the new role at once; the page learns on the next 403 and reloads `me`.

## Steady state, migration, one-offs

Steady-state writer: `services/accounts.py` is the only writer of `accounts.db`; `services/journal.py` the only writer
of `changes.actor`. A photo added or changed afterwards needs nothing from this feature.
Migration: one, adding `changes.actor` and `job_runs.actor` (nullable, no backfill: null reads "this PC, or before
accounts"). Under CLAUDE.md's rule it waits until no other migration is in flight, and is installed and run on the
live libraries before any later one starts. `accounts.db` is a new file with its own schema version, made at the first
start that has none.
One-offs: none.

## Cuts (phase one)

Each one concern, under 1,200 added lines, the security reviewer and the named owner reviewing it.

0. **Integration: close today's holes (B-1, B-3, B-4).** Built, bfcdc938. A library name must be one the data folder lists; the desktop
   and folder-listing routes join `THIS_PC_ONLY`; `browse-folder` becomes a POST; the three image routes join
   `FILE_READS`. Worth doing now whatever the owner decides about logins. (About 150 lines with tests.)
1. **Files: name a photo by id.** `/api/photo-file`, `/api/photo-thumb`, `/api/video-file` and every write route that
   names a photo take ids resolved to a row of the URL's library; every page asks for a photo with an id by its id;
   `path=` (a photo of a folder no library holds: Just look) answers this PC's own browser only, a request for a
   local Host carrying no proxy header, so a `tailscale serve` or tunnel request is refused it on today's one door
   too; `Cache-Control: private` on images (done, f5b7d371). Fixes B-2 (#4293). (Files, Integration; about 500 lines.)
2. **Data: accounts.** `store/accounts.py`, `services/accounts.py`, the scrypt hashing, sessions, invites, events, the
   lock-out; the `changes.actor` / `job_runs.actor` migration; the journal's own-change undo rule. No route yet.
   (Data; about 700 lines.)
3. **Integration: the remote door.** Needs cut 2's sessions (cut 2a built, 2f18f796). Built in two merges: **3a** the
   door itself (ports, `door=`, `auth.Door`, sign-in, sign-out, `/api/me`, the Host and proxy rules, the headers, and
   `auth.NEEDS` with the routes a viewer's grid, Today and the phone need; anything unlisted refused on the remote
   door); **3b** every other route classified and the guard test that fails on an unclassified one. The second ports, `create_app(door=)`, `auth.Door`, `auth.NEEDS` with all 119
   routes classified, `auth.require`, the classification guard test, the Host-per-door and proxy-header rules,
   `TAGPUP_REMOTE_HOSTS` replacing `TAGPUP_ALLOWED_HOSTS`, the security headers, `/api/me`, `/api/signin`,
   `/api/signout`, and the empty identity interface (`tagpup/web/identity/`, native only). (Integration; about 900
   lines, half the table and its test.)
4. **Pages: sign-in and Users.** `web/signin/`, the welcome page, `api.js`'s 401 and `X-TagPup`, `me.js` hiding what the
   role cannot do (desktop, phone), the workbench Users view (add, invite link, role per library, disable, sign out
   everywhere, the event list), History's actor column and own-only undo. (Integration; about 900 lines.)
5. **Views: the hidden tag (optional).** The `Private` tag left out of every list, file and crop a viewer is served,
   with a test per route family. (Views and Files; about 300 lines.) The owner's call (Q2).

Phase two's cut, the add-ons: `cloudflare-access` and `tailscale` in `tagpup/web/identity/`, the public door (8092),
their refusal tests and the header guard (about 400 lines). **The public door is built (2026-12-12)**, before the add-ons,
for option C below: see "Option C as built: Tailscale Funnel to the public door".

Later, its own plan: **guests and public links**, the stripped projection (no metadata, paths or names unless chosen).

Then the owner, with no merge: make the admin account on this PC, invite one family member, point `tailscale serve` at
8091, and live with it on the tailnet for a week before phase two.

## Phase two: reaching TagPup from the internet

### What Plex does, and why not copy it

Plex Media Server tells plex.tv its current public IP. plex.tv holds a wildcard certificate for `*.<server-id>.plex.direct`
and answers DNS for a name that encodes the IP (e.g. `203-0-113-7.<id>.plex.direct` resolves to `203.0.113.7`), so a
client anywhere gets real HTTPS straight to the home router, where port 32400 is forwarded (by UPnP or by hand). When the
port is not reachable, Plex falls back to its relay. It works because Plex runs the DNS and the certificate authority
relationship for you. For TagPup the same shape is "dynamic DNS + an open port + our own certificate": possible, but it
publishes the home IP and puts a home PC's TagPup directly on the internet.

On "a Google service that redirects to the dynamic IP": an HTTP redirect cannot carry HTTPS to a home IP (the browser
would then talk to the IP, and the certificate must match the name it was sent to), and Google Domains' own dynamic DNS
was retired in January 2024 when its domains moved to Squarespace. The working version of the idea is DNS, not a
redirect, and Cloudflare's tunnel removes the need for it entirely.

### The options

| Option | How it works | Cost | Home IP published | Port opened | TLS ends at | Identity before TagPup | Fits |
|---|---|---|---|---|---|---|---|
| **A. Cloudflare Tunnel + Access** (recommended) | `cloudflared` on the PC dials out to Cloudflare; `photos.example.org` is proxied through the tunnel to 127.0.0.1:8091; Access asks for a Google account or an emailed code on a list you keep | Free (Access free to 50 people) | No | No | Cloudflare's edge (it sees the traffic) | Yes: Access, then TagPup's own sign-in | Family on any phone, no app to install |
| **B. Tailscale (Serve) for everyone** | Each person installs Tailscale and joins your tailnet; `tailscale serve` to 8091 | Free, up to 6 people on the Personal plan | No | No | The PC (end to end) | Yes: the tailnet, then TagPup | You and 1-2 contributors; awkward for grandparents |
| **C. Tailscale Funnel** | Public HTTPS on `<pc>.<tailnet>.ts.net`, relayed to the PC | Free; unpublished bandwidth limits; ports 443/8443/10000 only | No | No | The PC | None (Funnel carries no identity) | Not your domain; no outer gate |
| **D. Port forward + Caddy + dynamic DNS** | Router forwards 443 to Caddy on the PC; Caddy gets a Let's Encrypt certificate; a script updates `photos.example.org`'s A record via the DNS provider's API (Cloudflare API, or Google Cloud DNS at about $0.20 a month) | Free to $3/yr | Yes | Yes (443) | The PC | None unless you add one | Most control; most exposure; fails behind carrier-grade NAT |
| **E. Google Cloud VM as front door** | A small VM with a static IP runs Caddy and reaches the PC over Tailscale or WireGuard | e2-micro free tier in some US regions, egress beyond 1 GiB/month billed (photos add up) | No (the VM's is) | No | The VM (yours) | Optional (Google's IAP needs a paid load balancer) | If you specifically want Google; more parts to patch |

### Recommendation: A, with B kept for the admin

- **Family (viewers, contributors) use `https://photos.example.org`** through Cloudflare Tunnel, with a Cloudflare
  Access policy listing their email addresses (Google sign-in or a one-time emailed code). Anyone not on the list never
  reaches the PC.
- **One sign-in, not two (owner, 2026-12-11).** On the public name, the `cloudflare-access` add-on *is* the sign-in:
  it verifies the signed `Cf-Access-Jwt-Assertion` on every request (signature against the team's published keys, the
  application's audience, expiry) and the core takes the person from its verified email, matched case-folded to
  `people.email`, an account the admin made. No TagPup password for family; nothing for them to forget or reset. A valid token whose email has no
  account, or a disabled one, is refused with "You have not been invited" and opens no library. Two lists (Access's
  emails, TagPup's accounts) fail closed both ways: on Access but not TagPup is refused by TagPup, on TagPup but not
  Access never reaches the PC; the Users page shows each person's Access line to copy. Native passwords and the
  sign-in page remain for the tailnet door, unless its add-on is `tailscale`.
- **Three doors, each its own port.** The public door (8092, the tunnel's only target: `TAGPUP_IDENTITY_PUBLIC=
  cloudflare-access`, never admin), the tailnet door (8091, `tailscale serve`'s target: native sign-in, or
  `TAGPUP_IDENTITY_REMOTE=tailscale`), and the local door (8090, the launcher's token). Which rule applies is decided by the port, as in "Two doors".
- **The admin keeps Tailscale** for full access from a phone, and the Access policy can refuse the admin login on the
  public name entirely (Q5): the most powerful account is never reachable from the open internet.
- **The Faces page is a page of TagPup on its doors, not a door of its own** (it was TagTuner, on 8080 and 8081, until
  2026-12-11): what the role table lets a contributor do there is `NEEDS`'s, as for any other page. (Written when it was a
  second app: "TagTuner (8081) is not published in phase two: Identify Faces is a contributor tool, reached over Tailscale.")

What it takes from the owner (no code): move the family domain's nameservers to Cloudflare (the registrar stays where it
is; needs the current registrar, Q6), install `cloudflared` as a Windows service, create the tunnel and the Access
application, set `TAGPUP_REMOTE_HOSTS`, `TAGPUP_IDENTITY_PUBLIC=cloudflare-access` and the add-on's two values. The
phase-two cut is the add-ons' (see Cuts): any deployment can choose the same add-on with its own values.

### Option C as built: Tailscale Funnel to the public door (owner, 2026-12-12)

The owner chose Funnel for family without Tailscale: "I don't need it using my domain, but need it to find my server".
No identity add-on is involved: Funnel carries no identity, so TagPup's native sign-in is the only gate, and the rules
below are what make that enough.

- **Its own port, the admin a contributor there (owner, 2026-12-12, reshaping Q5).** Funnel forwards to the public
  door, 8092, which is the remote door with the admin capped: an admin signed in there, or whose cookie from the private
  address a browser sends it (a name's cookie goes to every port), is a contributor in every library and no admin
  (`accounts.Person.capped_here`, applied by `auth.Door` before any library opens), and My account says so. An admin's
  sign-in failures there count under that door's own login key, so strangers guessing cannot lock the admin out of the
  private address; an admin's invite link names the private address (the first entry of `TAGPUP_REMOTE_HOSTS` with its
  port). The tailnet keeps `tailscale serve` on 8443 to the remote door, 8091, where the
  admin signs in. The door is decided by the socket, never by the Host: Funnel picks its target by the name and the port
  it listens on and passes any Host a client sends.
- **Nothing else is opened.** Funnel is per port: only 443 is public; 8443 (the remote door) and 8090 (this PC's door)
  stay `tailnet only`.
- **The sign-in limits see the real address.** `tailscale serve` and Funnel set `X-Forwarded-For` to the client's
  address and drop the one a client sent (checked 2026-12-12 through the public relay: the event named the public address,
  and a forged header was ignored), so `auth.client_address` counts each stranger apart: 5 failures a login in 15 minutes,
  20 an address.
- **What is public by it.** The sign-in and welcome pages and the shared files they load; everything else answers 401 or
  goes to `/signin`, and the version answering is told to no stranger (`auth.Dressed`).

- **A name of its own (owner, 2026-12-12).** The public name is not the PC's: a ts.net name is a machine's, and the
  owner did not want the PC's own name public. A second Tailscale node, `tagpup`, runs on the same PC beside the
  machine's own Tailscale (a second `tailscaled` in userspace networking, `-windows-mode=dev`, its own state folder and
  pipe), and only it has Funnel on; the PC's own name keeps the tailnet-only doors. Its traffic reaches the public door
  on loopback like any proxy's. Tailscale Services (`svc:`) would give a name without a node, but are tailnet-only:
  Funnel takes a node.

The commands, with the deployment's names (its private repository holds the values):

```
:: the second node, once (a login link to approve), and at every logon after (a Startup entry that runs it hidden)
tailscaled.exe -windows-mode=dev -tun=userspace-networking -statedir=%USERPROFILE%\.tagpup\tailscale-node -socket=\\.\pipe\tailscale-tagpup -port=0
tailscale --socket=\\.\pipe\tailscale-tagpup up --hostname=tagpup --unattended
tailscale --socket=\\.\pipe\tailscale-tagpup funnel --bg --https=443 http://127.0.0.1:8092
:: the PC's own node: tailnet only
tailscale serve --bg --https=8443 http://127.0.0.1:8091
setx TAGPUP_REMOTE_HOSTS "tagpup.<tailnet>.ts.net,<pc>.<tailnet>.ts.net:8443"   # the public name first: invite links use it
setx TAGPUP_ALLOWED_HOSTS "<pc>.<tailnet>.ts.net:8090"
```

Then install again so the server starts with them. Off: the same `funnel --https=443 off` on the second node's
socket. Funnel needs HTTPS certificates and the `funnel` attribute in the tailnet's policy; on a personal tailnet both
were on already. Turn key expiry off for the `tagpup` node in the admin console, or it signs out after 180 days.

### Security implications, honestly

- **Cloudflare sees the photos.** TLS ends at its edge; this is the price of not opening a port. If that is unacceptable
  for photos of children, option B (Tailscale for everyone) is the end-to-end alternative.
- **Video through Cloudflare.** Cloudflare's terms restrict serving video and large files through its CDN on free plans;
  whether a tunnel's traffic counts is not stated plainly in what was read (2026-12-11). At family scale it is unlikely
  to matter, but a viewer is served the reduced copy of a clip where one exists, and if Cloudflare objects the fallback is
  B for video.
- **Two gates, not one.** Access stops scanners, password spraying and anyone not invited before they reach the PC;
  TagPup's sign-in and roles decide what an invited person may do. A bug in either alone does not expose the library.
- **The PC is still the server.** Windows updates, the TagPup install, and `cloudflared` itself must be kept current; a
  compromise of the PC is a compromise of the library whatever the front door.
- **Option D's exposure** in one line: every bot on the internet finds port 443 on the home IP within hours, and the IP
  locates the house.

## Security review

The charter is `.claude/agents/tagpup-security-reviewer.md`. Its first review of this design ran 2026-12-11 (read-only,
against the trunk); each cut gets its own.

**In today's code, before anything is exposed** (recorded as rows B-1 to B-4 in
`docs/findings_pending/claude-project-thread-romipb.md`, numbered at merge; read from the code, not yet run in a sandbox):

- **B-1, data.** A library's name from the URL is joined into a file path with no check, and the library is opened (and
  migrated) before the Host check runs: a URL segment that decodes to `..\..\` or `\\host\share` reaches files outside the
  data folder, or makes the PC look up a network share. Reachable today from a web page the owner opens and from the
  tailnet. Fix: a library name must be one the data folder lists. **This is cut 0.**
- **B-2, data.** `/api/photo-file?path=` served any image the PC can open, not only the library's. Fixed by cut 1
  (#4293).
- **B-3, wrong.** `/api/photo/open`, `open-explorer`, `browse-folder` and `autocomplete-folder` start programs or list
  folders on this PC for anyone who reaches the server. Fix: this PC only. Part of cut 0.
- **B-4, low.** Three image routes are missing from the cross-site embed check. Part of cut 0.

**Holes the review found in the first draft of this design, and how the design now answers each:**

| # | Hole | Answer, now in the design |
|---|---|---|
| 1 | A URL that names no library is served the startup library, so a viewer of library X could read `photo_index` | On the remote door, a request naming no library is refused unless its route is classified as library-free (the picker, `/api/me`, sign-in); the bare `/` redirect names only a granted library |
| 2 | One route, several roles: `/api/library/bulk-edit` takes `op` tags, people, shift or delete | `auth.NEEDS` is keyed by (route, op) for the routes that take an op; the guard test lists each route's ops, and an op not listed is refused |
| 3 | Contributor writes name a photo by path; a path outside the library is written unjournaled ("Just look") | On the remote door every route that names a photo takes ids, resolved to a row of the URL's library by one helper in `services/photos`; Just look's file-only writes answer the local door only. Cut 1 covers the write routes too |
| 4 | Stripping GPS from a viewer's picture does not strip it from `/api/library/photo`'s `raw_metadata`, and every card carries a full path | Moot for viewers: the owner decided (2026-12-11) that a viewer sees a photo's metadata, people and paths as a contributor does, so nothing is stripped for them. The stripped projection, one place in `services/library_view` and the face services, belongs to guests and public links when they are planned. The hidden tag is still tested per route family (grid, search, people, faces, crops, Today, TagTuner), since the review's point that faces and search bypass the grid's query stands |
| 5 | Checking Cloudflare Access's token was "optional", and "no admin on the public name" was left to Access's policy | On a door whose add-on is `cloudflare-access`, every request needs a valid `Cf-Access-Jwt-Assertion` (the team's key, the application's audience), and the admin role is never granted through that door |
| 6 | Held: a hole of the local door not yet fixed, described here with its fix (cut 3) | Owner question 1: the launcher's per-install token cookie (cut 3) |
| 7 | Hashing a password with scrypt takes about 128 MiB; 16 sign-ins at once hold every thread and 2 GiB | At most two hashes at a time (a semaphore in `services/accounts`), and the address and account limits are checked before hashing |
| 8 | `X-Forwarded-For` is appended to, so its first entry is the client's choice | The door's add-on says the address (`client_address`: `Cf-Connecting-Ip` for `cloudflare-access`, the rightmost `X-Forwarded-For` entry for `tailscale`); with native sign-in alone the rightmost `X-Forwarded-For` entry, the one the proxy on this PC appended, for the limits and the events only (were nothing read, every sign-in would share one address's limit, and one stranger's twenty failures would refuse everyone) |
| 9 | A refresh of the session map that fails would keep revoked sessions alive | A failed refresh fails closed (503 on the remote door); a change made by another process (the CLI, the other server during a hand-over) is picked up within the 30 seconds, which the design now says instead of "next request" |
| 10 | Routes the role table did not place | `/api/photo/open`, `open-explorer`, `browse-folder`, `autocomplete-folder`, `folder/on-disk`, `folder/scan`, `library/folder-children?path=` go to this PC only; `/api/databases` lists granted libraries only; `/api/apps` names the public URL on the remote door |

**What holds** (scenarios the design withstands, so the next review need not repeat them): a proxy cannot fake the door
(Waitress sets `SERVER_PORT` from the socket and trusts no forwarded header); a proxy pointed at the local door is
refused by the Host rule; DNS rebinding is refused by the Host allow-list; CSRF by `SameSite=Lax`, the Origin check and
`X-TagPup`; forged identity headers are never read; the drain stays this PC only behind its token; sessions and invites
as specified; locking out the admin is harmless because the admin uses the local door; a video range is capped at 4 MiB.

## Questions for the owner

1. **Local door login.** Keep this PC login-free (as today: anything that reaches 127.0.0.1:8090 is admin, including
   another Windows user or a forward set up later), add a per-install token the launcher hands your browser (no typing,
   closes that gap), or require the admin sign-in on this PC too? Recommended: the launcher's token.
   **Answered (owner, 2026-12-11): B, the launcher's per-install token cookie.** A part of cut 3 (the doors).
2. **Hidden tag (cut 5).** Do you want a `Private` tag that hides photos from viewers? Recommended: yes, it is the one
   fine-grained control worth having.
   **Answered (owner, 2026-12-11): yes, build it (cut 5).**
3. **Originals for viewers.** Viewers see every detail on screen (decided 2026-12-11); may they also download the
   original file? Recommended: yes, since nothing in it is hidden from them any more.
   **Answered (owner, 2026-12-11): yes, viewers may download originals.**
4. **Contributors and deletes.** Confirm contributors cannot delete or rename files (recommended), or name what they may.
   **Answered (owner, 2026-12-11): files stay admin-only, as the role table says.**
5. **Admin on the public name.** Refuse the admin account on `photos.example.org` and use Tailscale for admin work?
   Recommended: yes.
   **Answered (owner, 2026-12-11): yes, admin is refused on the public name; admin work over Tailscale or this PC.**
6. **Domain.** Where is the family domain registered today (Squarespace, since Google Domains moved there?), and is
   anything already hosted on it (email, a website) that the nameserver move must carry over?
   The answer is the deployment's, kept in its private repository, not here. A domain that carries mail needs
   the nameserver move done with care: export the registrar's zone first, let Cloudflare's import
   read it, compare record by record (MX, SPF/DKIM/DMARC TXT, any CNAMEs and verification records), keep every mail
   record "DNS only" (not proxied), lower the TTLs a day ahead, switch on a quiet evening, and send and receive a test
   email before adding the tunnel's name. The registration itself stays where it is.

## What is public and what is private (owner, 2026-12-11)

TagPup's repository is public, and so is everything that makes it secure: the roles, the doors, the route table, the
sign-in, this plan and the security reviewer's charter. Security that depends on the code being secret is not security.
What is one family's deployment lives in a **private repository** of that deployment, and never here:

| Private repository | Never in either repository (stays on the PC) |
|---|---|
| `cloudflared` config: the tunnel's name and id, its ingress (the public name to 127.0.0.1:8092) | the tunnel's credentials file or token |
| Cloudflare Access: the application, its audience tag, the policy and its list of emails (as a documented script or Terraform) | Cloudflare API tokens |
| DNS: the zone export from the registrar, the move's checklist and its result | TagPup's `accounts.db` (hashes, sessions) |
| The PC's environment for TagPup (`TAGPUP_REMOTE_HOSTS`, which add-on each door uses, the add-on's values such as the team domain and audience tag), `tailscale serve` commands | Tailscale auth keys |
| The runbook: install, rotate, revoke a person, what to do if the PC is lost | |

TagPup reads every deployment value from the environment, so its code names no domain, team or account; this plan
uses `photos.example.org` for the public name. The private repository holds values and a runbook only, never code:
an integration one deployment needs is an add-on here, where any deployment can use it (owner, 2026-12-11). One more rule: a finding that describes how to exploit an unfixed hole
is pushed to the public repository together with its fix, not before (B-1 to B-3 wait for cut 0).
7. (Answered 2026-12-11: viewers see everything a photo is about; restriction is for guests and public links.)
8. **How long a contributor stays signed in on a phone.** Recommended: 12 hours, with 30 days for viewers only.
   **Answered (owner, 2026-12-11): as recommended** (viewers 30 days; contributors 12 hours idle, 30 days with "keep me
   signed in").
9. **The internet option.** Cloudflare Tunnel with the Cloudflare Access add-on (recommended, Access as the one
   sign-in on the public name), or Tailscale for everyone if Cloudflare seeing the traffic is not acceptable; TagPup's
   own sign-in works behind either. Which add-on a deployment uses is its own choice, written in its configuration in
   its private repository.

## Sources (read 2026-12-11)

- Plex: restricting shares, https://support.plex.tv/articles/204232573-restricting-the-shares/ ; plex.direct remote
  access as described in Plex's forums, https://forums.plex.tv/t/secure-remote-access-with-my-custom-domain/777697
- Immich: https://docs.immich.app/features/sharing/ , https://docs.immich.app/administration/oauth
- PhotoPrism: https://docs.photoprism.app/user-guide/users/roles/
- Jellyfin parental controls and tags: https://docs.elfhosted.com/guides/families/jellyfin-parental-controls/
- Cloudflare: Access free plan, https://www.cloudflare.com/plans/sase-zero-trust/ ; terms and video,
  https://blog.cloudflare.com/updated-tos/ , https://www.cloudflare.com/supplemental-terms/
- Tailscale: Funnel, https://tailscale.com/kb/1223/funnel ; Serve identity headers, https://tailscale.com/kb/1312/serve ;
  pricing, https://tailscale.com/blog/pricing-v4
- Google Domains dynamic DNS retired: https://docs.cloud.google.com/domains/docs/faq ; Cloud DNS pricing,
  https://cloud.google.com/dns/pricing
- OWASP Password Storage Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
