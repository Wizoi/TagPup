"""Who is asking at the remote door, and what each route needs of them (docs/plans/logins-roles-and-public-access.md,
"Where each piece is wired" and "The request's path, in order").

`Door` is a WSGI middleware outside the library's (tagpup.web.libraries.LibraryFromUrl) and inside the drain's gate
(tagpup.web.lifecycle): at the remote door it reads the session cookie through the accounts service, answers 401 to a
request with no session unless its route is `public`, and answers a library the person has no grant for 404 exactly
as an unknown library, so no library file is opened, migrated or settled for a stranger. It sets
`environ[PERSON]`: the signed-in Person, or None at the local door, where this PC is trusted as before.

`NEEDS` is the one table of what each route needs at the remote door, by (rule, method): `public`, `view`,
`contribute` or `admin`, or `share`: a viewer's, asked by one who shares publicly (accounts.Person.shares_publicly); `require`, a before_request hook right after tagpup.web.security.guard, holds the person's
role in the URL's library to it. A rule not in it is refused 403 there; one naming no library is refused unless it is
in LIBRARY_FREE. Every route of the app is in it or refused by door whoever asks (tagpup.web.security.refused_by_door;
tests/test_the_remote_door.py, test_every_route_is_classified_for_roles). A route whose need depends on what its body
asks says so in BY_OP. Anyone but the admin is held to the library's own folders for every path a request names
(tagpup.web.roots_ingress.paths_asked): a change only to photos and folders the library holds (services.libraries.split
and holds: a write elsewhere would be its file's alone, with no journal to undo it by); a look only at what the library
offers (services.libraries.offers: under a root and not ignored, or held), a viewer's route a look and a contributor's a
change but for LOOKS. A library view's source names rows, not the disk (ROWS_ONLY). The local door asks none of this.

Identity is the session cookie alone: no header an identity add-on would read (tagpup.web.identity) is looked at. A
passkey (docs/plans/passkeys-and-google-sign-in.md) is one more way to that cookie: its relying party is the configured
name the request came by (`relying_party`), never a name the request makes up. "Continue with Google" is another
(tagpup.web.identity.oidc): a redirect to the provider and back to the address it was begun at (`door_address`), its
state bound to this browser by a cookie of its own (OIDC_COOKIE), its ID token checked by the add-on, and its email
matched to an account the admin made by the accounts service.

The public door (accounts.PUBLIC_DOOR) caps the admin: an admin signed in there, or whose cookie from the private
address a browser sends it (a name's cookie goes to each of its ports), is a contributor in every library and no admin
(accounts.Person.capped_here), so what only the admin may do is never reached through a proxy open to the internet
(owner, 2026-12-12). A session is bound to the door it was opened at: one opened at the public door is capped at every
door, so its cookie, sent or forwarded to the private address, never becomes the admin's there; and the admin signs in
there by a passkey alone, never a password or Google (the accounts service's `_passkey_only`; owner, 2026-12-18).
"""
import functools
import json
import logging
import os
import re
import secrets
import urllib.parse

from flask import Blueprint, jsonify, redirect, request
from werkzeug.exceptions import HTTPException
from werkzeug.http import parse_cookie

from tagpup import config as tagpup_config
from tagpup import launcher, logs
from tagpup.core import actor, serving
from tagpup.core.result import Unavailable
from tagpup.services import accounts
from tagpup.services import libraries as library_actions
from tagpup.services import link_tokens, passkeys, public_door, security_settings
from tagpup.web import responses, roots_ingress, security
from tagpup.web.identity import oidc

logger = logging.getLogger(__name__)

#: Where Door puts the person signed in: a tagpup.services.accounts.Person at the remote door, None at the local one.
PERSON = "tagpup.person"
#: Where acting() keeps whom this PC acts as, once asked in a request at the local door.
ACTING = "tagpup.acting"
#: Where a refusal names the rule that refused the request (Door, require), for Dressed's count; never a sentence.
REFUSED = "tagpup.refused"
#: The session cookie: `__Host-` so a browser takes it only Secure, for this host, at Path=/.
COOKIE = "__Host-tagpup"
#: The cookie that binds a provider's sign-in to the browser that began it: `__Host-`, and SameSite=Lax so the
#: provider's top-level GET back to the callback carries it; it lives as long as a ceremony.
OIDC_COOKIE = "__Host-tagpup-oidc"
#: The header only web/common/api.js sends; a form of another site cannot (the plan's "CSRF").
PAGE_HEADER = "X-TagPup"
#: The writes a page of ours sends as a form, a navigation, which cannot carry PAGE_HEADER: let through without it only
#: with an Origin, which the door checks is one of its own names (security.refusal) and the route that it is the very
#: name the request came by (oidc_start_with_invite).
FORM_POSTS = frozenset({("/api/signin/oidc/<provider>/start", "POST")})

UNAVAILABLE = "Sign-in is unavailable"
SIGN_IN_FIRST = "Sign in first"
NOT_OFFERED = "This is not offered away from this PC"
NAME_A_LIBRARY = "Name a library"
NOT_YOUR_ROLE = "Your role in this library does not allow this"
NOT_A_SHARER = "Ask the admin to share this. Only the admin, or someone the admin allows, makes public links."
NOT_FROM_A_PAGE = "A change is sent by TagPup's own pages only"
OUTSIDE_ROOTS = "Only this library's own folders can be asked for"
NOT_HELD = "Only the photos this library holds can be changed"

PUBLIC, VIEW, CONTRIBUTE, ADMIN = "public", "view", "contribute", "admin"
#: A public link of one's own collection made, updated, its address seen again, revoked: the admin's, and a person's
#: the admin allowed (accounts.Person.shares_publicly), in a library they hold a role in; never the capped admin's.
SHARE = "share"
#: This PC's own door: its desktop, what the remote door refuses whoever asks (security.refused_by_door: a folder
#: dialog, a photo opened in its program, File Explorer). What the admin may do at either door is ADMIN's: a page's
#: control for an admin's route names ADMIN, one for the desktop THIS_PC (web/common/me.js).
THIS_PC = "this-pc"
#: What a page may ask a role for (GET /api/me's `can`, web/common/me.js): NEEDS's levels, then this PC's alone.
CAPABILITIES = (VIEW, CONTRIBUTE, ADMIN, SHARE, THIS_PC)
#: The role a need asks for at least, and each role's rank.
_ROLE = {VIEW: accounts.VIEWER, CONTRIBUTE: accounts.CONTRIBUTOR, ADMIN: accounts.ADMIN}
_RANK = {accounts.VIEWER: 1, accounts.CONTRIBUTOR: 2, accounts.ADMIN: 3}

#: The headers every answer carries at every door (Hardened): its own pages' code only, never in a frame, no address
#: sent on, and a file read only as the type it was sent as.
HARDENING = (
    ("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                                "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; "
                                "form-action 'self'; frame-ancestors 'none'"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Content-Type-Options", "nosniff"),
)


def _each(need, rules, method="GET"):
    return {(rule, method): need for rule in rules.split()}


#: The pages' own files: their code, style and icons, the same for every library; no photo, path or name.
_PAGE_FILES = ("/ /index.html /style.css /<name>.js /mobile.html /mobile.css /manifest.webmanifest "
               "/mobile-icon-192.png /mobile-icon-512.png /mobile-icon-maskable-512.png")

#: The sign-in page and the pages its footer links, and the files the sign-in pages load: their code, style, the shared
#: code, style, fonts and icons. Read by NEEDS and by SETTING_UP, so a container's first start loads what every start does.
_SIGNIN_PAGES = "/signin /about /privacy /terms /help"
_SIGNIN_FILES = ("/signin/<name>.js /signin/<name>.css /common/<name>.js /common/<name>.css /common/fonts/<name>.woff2 "
                 "/common/icons/<name>.ico /common/icons/<name>.png /common/icons/<name>.svg")

#: What each route needs at the remote door, by (rule, method). Anything else is refused there.
NEEDS = {
    # The sign-in and welcome pages, their code, and the shared code, style, fonts and icons they load.
    **_each(PUBLIC, " ".join((_SIGNIN_PAGES, "/welcome /add-phone", _SIGNIN_FILES))),
    **_each(PUBLIC, "/api/signin /api/welcome", "POST"),
    # The first admin claimed by the setup code, in a container only: security.guard refuses it at every other remote
    # door (security.setup_claim), and the route answers 404 once anyone has an account.
    **_each(PUBLIC, "/api/accounts/first-admin", "POST"),
    # A passkey's sign-in, and an invite accepted with one: their options, then the answer.
    **_each(PUBLIC, "/api/signin/passkey/options /api/signin/passkey /api/welcome/passkey/options /api/welcome/passkey",
            "POST"),
    # The admin's phone link taken on the phone (/add-phone): its options, then the answer; the public door's alone, for
    # the public name (accounts.phone_link_options says so), the link the only authority.
    **_each(PUBLIC, "/api/add-phone/passkey/options /api/add-phone/passkey", "POST"),
    # "Continue with Google": which providers are set, the redirect to one, and the way back from it.
    **_each(PUBLIC, "/api/signin/providers /api/signin/oidc/<provider>/start /api/signin/oidc/<provider>/callback"),
    # An invite accepted with a provider: the welcome page's form (FORM_POSTS), never a link.
    **_each(PUBLIC, "/api/signin/oidc/<provider>/start", "POST"),
    # A public link's page, its data and pictures, and robots.txt: served at the public door only
    # (tagpup.web.share_routes).
    **_each(PUBLIC, "/s/ /s/<path:rest> /s/<token> /s/share.js /s/share.css /s/<token>/data /s/<token>/i/<int:n> "
                    "/s/<token>/t/<int:n> /s/<token>/door /s/<token>/download /robots.txt"),
    **_each(PUBLIC, "/s/<token>/passcode", "POST"),
    # A drop link's: a guest sends files into a gathering, under /s/ as a public link is (tagpup.web.drop_routes).
    **_each(PUBLIC, "/s/<token>/drop /s/drop.js /s/drop.css /s/<token>/drop/data /s/<token>/drop/chunk"),
    **_each(PUBLIC, "/s/<token>/drop/passcode /s/<token>/drop/guest /s/<token>/drop/upload /s/<token>/drop/chunk",
            "POST"),
    **_each(VIEW, _PAGE_FILES),
    # The signed-in person's own passkeys: the page, the list, add and remove.
    **_each(VIEW, "/passkeys /api/passkeys"),
    **_each(VIEW, "/api/passkeys/options /api/passkeys/add /api/passkeys/remove", "POST"),
    # Who is signed in, the libraries they are granted, and what a value may be.
    **_each(VIEW, "/api/me /api/databases /api/rules"),
    **_each(VIEW, "/api/signout", "POST"),
    # What a page saw and opened, reported for the admin's Usage view (tagpup.web.usage_routes): every signed-in role.
    **_each(VIEW, "/api/usage", "POST"),
    # Admin's Looked at and Recording (web/workbench/looked.js, recording.js): what each person looked at, recording on or off, clearing it: the admin's.
    **_each(ADMIN, "/api/usage/summary /api/usage/popular /api/usage/people /api/usage/person /api/usage/recording"),
    **_each(ADMIN, "/api/usage/recording /api/usage/clear", "POST"),
    # A person's own collections (tagpup.web.collections_routes): a viewer keeps them too, never another's.
    # Shared with others (docs/plans/shared-collections.md): who may do what is the service's one check, collections._may.
    **_each(VIEW, "/api/collections /api/collections/photos /api/collections/favorites /api/collections/members"),
    **_each(VIEW, "/api/collections/create /api/collections/rename /api/collections/delete /api/collections/add "
                  "/api/collections/remove /api/collections/favorite /api/collections/members", "POST"),
    # Albums (tagpup.web.album_routes; docs/plans/albums.md): family see the published ones, each withheld as the views
    # withhold; publishing, editing and shelves are the admin's (decision A-1), the album's owner's in the service.
    **_each(VIEW, "/api/albums /api/albums/one /api/albums/download"),
    **_each(ADMIN, "/api/albums/publish /api/albums/edit /api/albums/unpublish /api/albums/shelves", "POST"),
    # Picked for you (the editor's Change and Pick again): the album's photos best first, the admin's as every change.
    **_each(ADMIN, "/api/albums/suggest"),
    # The person's own account (tagpup/web/account_routes.py): the My account page, their name, email and password,
    # and their other devices, listed and signed out; always the session's own, never a person the body names.
    **_each(VIEW, "/account /api/account /api/account/sessions"),
    **_each(VIEW, "/api/account/details /api/account/password /api/account/sign-out-elsewhere "
                  "/api/account/sessions/end", "POST"),
    # The session confirmed in place, by password or a passkey's ceremony (accounts.confirm_by_password, _by_passkey).
    **_each(VIEW, "/api/account/confirm /api/account/confirm/passkey/options /api/account/confirm/passkey", "POST"),
    # The admin's one-time link to add a phone's passkey at the public door (docs/plans/add-a-phone-passkey.md): an
    # admin's, so never a session capped at the public door.
    **_each(ADMIN, "/api/account/phone-link", "POST"),
    # A viewer's grid, Today, the photo panel and the phone page: reads.
    **_each(VIEW, "/api/library/cards /api/library/covers /api/library/find /api/library/recent-folders "
                  "/api/library/ids /api/library/navigator /api/library/photo /api/photo-file /api/photo-thumb "
                  "/api/video-file /api/clip/convert-plan /api/face-crop /api/photo-faces /api/face-matches "
                  "/api/people /api/tags /api/today /api/today/cloud"),
    **_each(VIEW, "/api/library/ids /api/library/selection/tally", "POST"),
    # The Folders tab, people, the tag tree, and the state a page shows beside them: under the library's roots only
    # (OUTSIDE_ROOTS).
    **_each(VIEW, "/api/people-face-samples /api/people-faces /api/taxonomy/tree /api/sync /api/folder/index-status"),
    # Which version answers, for a page signed in.
    **_each(VIEW, "/api/server"),
    # Tag, caption, title, rating, Date Taken, rotate; name, unname and exclude faces; Identify (the Faces page's reads);
    # Suggest; add a tag to the tree (the plan's "Roles and what each may do").
    **_each(CONTRIBUTE, "/api/photos/write /api/library/bulk-edit /api/photo/rotate /api/face/match /api/face/unmatch "
                        "/api/faces/exclude /api/faces/restore /api/faces/match-bulk /api/faces/unmatch-bulk "
                        "/api/photo/automatch /api/photo/unmatch-all /api/folder/automatch /api/photo-faces/suggestions "
                        "/api/folder/suggest-start /api/folder/suggest-cancel /api/folder/auto-apply /api/taxonomy/create",
                    "POST"),
    # A folder opened from the disk: its file names and rows, and the folders under a root, which a viewer is not shown
    # (the hidden tag's photos among them, a folder holding only those); under the library's roots only (OUTSIDE_ROOTS).
    **_each(CONTRIBUTE, "/api/folder/scan /api/folder/membership /api/library/folder-children"),
    # History and undo: a contributor's own changes only, which the journal's service holds them to
    # (tagpup.services.journal.why_not, NOT_YOURS; its lines list no other).
    **_each(CONTRIBUTE, "/api/history /api/history/last-change"),
    **_each(CONTRIBUTE, "/api/history/<int:change_id>/undo", "POST"),
    **_each(CONTRIBUTE, "/api/folder/suggest-status /api/face-matches-unmatched /api/faces/excluded "
                        "/api/people-with-counts /api/person-faces /api/photo-details /api/photos "
                        "/api/unmatched-faces/build-status /api/unmatched-faces/people /api/unmatched-faces/person-matches"),
    # Rename, Smart Rename, delete, Convert, a time shift; index, sync, add and remove folders, the folder manager;
    # rename, merge or delete a tag; the library's settings; On This Day's hidden list, to see as much as to change.
    **_each(ADMIN, "/api/photo/delete /api/photo/smart-rename /api/folder/rename-photos /api/clip/convert "
                   "/api/library/selection/delete-check /api/folder/add /api/folder/remove /api/folder/index-start "
                   "/api/folder/index-cancel /api/sync /api/sync/review/ignore /api/sync/review/include "
                   "/api/taxonomy/rename /api/taxonomy/update /api/taxonomy/delete-check /api/taxonomy/delete-confirm "
                   "/api/person/rename /api/tags/merge /api/settings "
                   "/api/today/hide /api/today/unhide", "POST"),
    # A playable copy of an HEVC clip: a 4K encode on this PC and its disk, the admin's for now (main session,
    # 2026-12-20, docs/plans/hevc-playable-copy.md); playing a made copy is /api/video-file's, a viewer's.
    **_each(ADMIN, "/api/clip/playable-copy", "POST"),
    # What the TagPup bin keeps, and emptying it for good (the Settings page), as a delete is the admin's.
    **_each(ADMIN, "/api/deleted"),
    **_each(ADMIN, "/api/deleted/empty", "POST"),
    **_each(ADMIN, "/api/photo/smart-rename-parts /api/clip/converted /api/folder/indexed /api/folder/on-disk "
                   "/api/folder/subfolders /api/settings /api/today/hidden"),
    # Public links: made of one's own collection in a library, updated, its address again and revoked (their own: the
    # service holds a sharer to the links they made, share_links); every link of the home listed: the admin's.
    **_each(SHARE, "/api/shares/make /api/shares/update /api/shares/revoke", "POST"),
    **_each(SHARE, "/api/shares/address"),
    **_each(ADMIN, "/api/shares /api/collections/shared"),
    # The accounts (Admin, People): the admin's. The first admin is made on this PC only.
    **_each(ADMIN, "/api/accounts /api/accounts/events /api/accounts/sessions"),
    **_each(ADMIN, "/api/accounts/add /api/accounts/invite /api/accounts/grant /api/accounts/disable /api/accounts/let-in "
                   "/api/accounts/enable "
                   "/api/accounts/remove-request /api/accounts/turn-away-waiting /api/accounts/may-share /api/accounts/admin "
                   "/api/accounts/sign-out-everywhere /api/accounts/email /api/accounts/sessions/end "
                   "/api/accounts/passkeys/remove", "POST"),
    # Connected accounts (tagpup.web.connected_routes; docs/plans/event-gathering.md, G1): the admin's at the private
    # door, never the public one (not registered there, and the admin is capped there); the service's callback is the
    # browser's navigation back, carrying the admin's session (SameSite=Lax). Each service's client is this PC's alone.
    **_each(ADMIN, "/api/connected /api/connected/<service>/callback"),
    **_each(ADMIN, "/api/connected/start /api/connected/sign-in-again /api/connected/remove", "POST"),
    # Event gatherings (tagpup.web.gather_routes; F5): the admin's at the private door, in the library the URL names;
    # not registered at the public door.
    **_each(ADMIN, "/api/gather /api/gather/one /api/gather/candidates /api/gather/suggestions "
                   "/api/gather/picture "
                   "/api/gather/onedrive/folders"),
    **_each(ADMIN, "/api/gather/create /api/gather/decide /api/gather/describe /api/gather/finish /api/gather/cancel "
                   "/api/gather/dates "
                   "/api/gather/import /api/gather/folder /api/gather/sources/add "
                   "/api/gather/sources/remove /api/gather/fetch /api/gather/google/session /api/gather/onedrive/choose",
                   "POST"),
    # Drop links (tagpup.web.drop_routes; docs/plans/event-gathering.md, D1): the admin's at the private door, never the
    # public one (not registered there, and the admin is capped there).
    **_each(ADMIN, "/api/drop"),
    **_each(ADMIN, "/api/drop/make /api/drop/close /api/drop/reopen", "POST"),
    # What this PC's own door does that the admin signed in at the private door does too (DECISIONS 2026-12-20): the
    # Status page (tagpup.web.activity_routes) and its files, its reads and writes; the roots (tagpup.web.roots_routes),
    # in the library the URL names; a library made; the sign-in providers (a recent sign-in asked for a write,
    # tagpup.web.accounts_routes); a service's client. Neither the Status page nor the roots is registered at the
    # public door, where the admin is capped.
    **_each(ADMIN, "/activity/ /activity/<name>.js /activity/<name>.css /activity/common/<name>.js "
                   "/activity/common/<name>.css /activity/common/fonts/<name>.woff2 /activity/common/icons/<name>.ico "
                   "/activity/common/icons/<name>.png /activity/common/icons/<name>.svg"),
    **_each(ADMIN, "/api/activity/now /api/activity/batches /api/activity/jobs /api/activity/resources "
                   "/api/activity/sync /api/activity/snapshots /api/activity/server /api/activity/timeline "
                   "/api/activity/logs /api/activity/logs/errors /api/activity/logs/<name> /api/activity/logs/<name>/raw "
                   "/api/activity/logs/<name>/download"),
    **_each(ADMIN, "/api/activity/home /api/activity/libraries"),
    **_each(ADMIN, "/api/activity/attention /api/activity/overview"),
    # Every security value with its default (docs/plans/security-page.md): the admin's, never the public door's capped one.
    **_each(ADMIN, "/api/activity/security"),
    # A value of them changed (Q3): gated beside, as the public address's switch is (activity_routes._may_switch).
    **_each(ADMIN, "/api/activity/security/set", "POST"),
    **_each(ADMIN, "/api/activity/storage"),
    **_each(ADMIN, "/api/activity/changes /api/activity/looked"),
    **_each(ADMIN, "/api/activity/batches/cancel /api/activity/resources/dismiss /api/activity/jobs/run "
                   "/api/activity/models/unload", "POST"),
    # The update check's state, Check now and Hold updates (docs/plans/server-install-and-updates.md, U5c).
    **_each(ADMIN, "/api/activity/updates"),
    **_each(ADMIN, "/api/activity/updates/check /api/activity/updates/hold", "POST"),
    **_each(ADMIN, "/api/activity/public-address"),
    **_each(ADMIN, "/api/activity/public-address/close /api/activity/public-address/open", "POST"),
    **_each(ADMIN, "/api/roots"),
    **_each(ADMIN, "/api/roots/change-location /api/roots/add /api/roots/remove", "POST"),
    **_each(ADMIN, "/api/databases/create", "POST"),
    **_each(ADMIN, "/api/accounts/sign-in-providers /api/connected/clients"),
    **_each(ADMIN, "/api/accounts/sign-in-providers /api/accounts/sign-in-providers/remove /api/connected/clients "
                   "/api/connected/clients/remove", "POST"),
    # The workbench page's files: a contributor's, for History (their own changes); each view's data keeps its own need
    # above, and the page shows a person only the views their role may use (web/workbench/views.js, the rail's `needs`).
    **_each(CONTRIBUTE, "/workbench/ /workbench/<name>.js /workbench/<name>.css /workbench/common/<name>.js "
                   "/workbench/common/<name>.css /workbench/common/fonts/<name>.woff2 /workbench/common/icons/<name>.ico "
                   "/workbench/common/icons/<name>.png /workbench/common/icons/<name>.svg"),
    # The Faces page's files: a contributor's, as its reads and writes are (the rail's `needs`).
    **_each(CONTRIBUTE, "/faces/ /faces/<name>.js /faces/<name>.css /faces/common/<name>.js /faces/common/<name>.css "
                        "/faces/common/fonts/<name>.woff2 /faces/common/icons/<name>.ico /faces/common/icons/<name>.png "
                        "/faces/common/icons/<name>.svg"),
}

#: A route whose need is what its body's `key` asks, by its value: (rule, method) -> (key, {value: need}). NEEDS holds
#: the least of them; a value not listed is the admin's.
BY_OP = {
    # A bulk edit's tags and people are a contributor's; its time shift and its delete the admin's.
    ("/api/library/bulk-edit", "POST"): ("op", {"tags": CONTRIBUTE, "people": CONTRIBUTE}),
}

#: The library views: a `folder` they name is a source of rows (tagpup.services.library_view), read from the library
#: alone, never the disk, so not held to the library's folders (a row outside every root is the library's too).
ROWS_ONLY = frozenset("/api/library/cards /api/library/covers /api/library/find /api/library/ids /api/library/navigator "
                      "/api/library/recent-folders /api/library/selection/tally".split())

#: A contributor's look, asked of what the library offers as a viewer's are, not of what it holds as a change is: the folders
#: on disk under a root, so the Folders tab opens a branch the library holds nothing directly in yet.
LOOKS = frozenset({"/api/library/folder-children"})

#: The rules a signed-in person may ask naming no library: the pages' files (a page picks its library, as the
#: workbench's do), who they are, and what is the home's rather than a library's. Every other rule at the remote door
#: names one. Asked naming no library, a person's role is the admin's or a viewer's (require), so an ADMIN row here
#: (the Status page's, Run now naming its library in its body, a library made) holds only while accounts.ROLES has no
#: admin role of a library: a per-library admin would move the library into the URL.
LIBRARY_FREE = frozenset(_PAGE_FILES.split() + ["/api/me", "/api/databases", "/api/rules", "/api/signout",
                                                "/api/server", "/account", "/api/account", "/api/account/details",
                                                "/api/account/password", "/api/account/sign-out-elsewhere",
                                                "/api/account/sessions", "/api/account/sessions/end",
                                                "/api/account/phone-link", "/api/account/confirm",
                                                "/api/account/confirm/passkey/options",
                                                "/api/account/confirm/passkey",
                                                "/passkeys", "/api/passkeys", "/api/passkeys/options",
                                                "/api/passkeys/add", "/api/passkeys/remove", "/api/shares",
                                                "/api/collections/shared",
                                                "/api/shares/address", "/api/shares/revoke", "/api/connected",
                                                "/api/connected/<service>/callback", "/api/connected/start",
                                                "/api/connected/sign-in-again", "/api/connected/remove",
                                                "/api/drop", "/api/drop/make", "/api/drop/close", "/api/drop/reopen",
                                                "/api/databases/create", "/api/accounts/sign-in-providers",
                                                "/api/accounts/sign-in-providers/remove", "/api/connected/clients",
                                                "/api/connected/clients/remove"]
                         + [rule for rule, _method in NEEDS
                            if rule.startswith(("/workbench/", "/faces/", "/activity/", "/api/activity/"))])


#: The path every public link is under (tagpup.web.share_routes.PREFIX).
SHARED = "/s/"


def need_of(rule, method):
    """What `rule` asked by `method` needs at the remote door, or None: not offered there. HEAD is GET's."""
    return NEEDS.get((rule, "GET" if method == "HEAD" else method))


def person():
    """The person signed in for this request at the remote door; None at the local door."""
    return request.environ.get(PERSON)


def acting():
    """Whose this request's changes are (tagpup.core.actor, set by tagpup.web.app; the accounts file's events): the
    person signed in at the remote door, None there for a stranger; at this PC -- the local door, from this PC's own
    address, the requests that have this PC's powers (security.guard) -- the home's admin account, this PC acting as
    its owner (accounts.this_pcs_owner; docs/plans/collections.md, owner 2026-12-12). None at this PC when there is
    no admin who is not disabled, or the accounts file is not there or cannot be read at once: unnamed, as before
    accounts. The lookup is kept a few seconds (accounts.OWNER_KEPT).
    The remote and public doors never act as the admin but by the admin's own session (Door): no header or Host
    is read here. Who is asking for what they may see and do is still person(): this changes no power."""
    if security.door() != security.LOCAL_DOOR:
        return person()
    if not security.from_this_pc(request.remote_addr):
        return None
    if ACTING not in request.environ:
        request.environ[ACTING] = accounts.this_pcs_owner(accounts_file())
    return request.environ[ACTING]


def shares_publicly():
    """May the asker make public links and be told of them (a collection's `link`): this PC at the local door, or at
    the remote door a person who shares publicly (accounts.Person.shares_publicly: the admin, or one the admin allowed)
    -- never an admin capped at the public door (Door)."""
    if security.door() == security.LOCAL_DOOR:
        return security.from_this_pc(request.remote_addr)
    who = person()
    return who is not None and who.shares_publicly


def sharer():
    """Whose links a public-link route may reach: None for every link (this PC, or the admin signed in), else the
    login of the person asking, held to the links they made (share_links.revoke)."""
    if security.door() == security.LOCAL_DOOR:
        return None
    who = person()
    return None if who.is_admin else who.login


def accounts_file():
    """The home's accounts file (tagpup.services.accounts.file_in)."""
    return accounts.file_in(tagpup_config.data_dir())


def open_accounts():
    """As the remote door starts: the accounts file of an older version brought up to this one, one write (accounts.
    upgrade). A file that is not there yet is made at this version by the first admin; one that cannot be read is
    logged, and the door answers UNAVAILABLE as for any read."""
    try:
        was = accounts.upgrade(accounts_file())
    except Unavailable as e:
        logger.warning("%s: %s", UNAVAILABLE, e)
        return
    if was is not None:
        logger.info("The accounts file was upgraded from version %d.", was)


#: What the remote door answers in a container while nobody in its home has an account (Door._remote): the claim of the
#: first admin by the setup code and the sign-in page it is made on, the pages its footer links, and the files they load
#: (_SIGNIN_PAGES, _SIGNIN_FILES, as NEEDS has them). Everything else is 503 until the admin is made
#: (docs/plans/linux-install.md, "The setup code").
SETTING_UP = frozenset({("/api/accounts/first-admin", "POST"), *_each(PUBLIC, _SIGNIN_PAGES + " " + _SIGNIN_FILES)})


def door_addresses():
    """The remote door's addresses, `https://` and each configured name as written (443 left out, as a browser does),
    in the order of TAGPUP_REMOTE_HOSTS: what a browser's Origin is there, and what a provider is told to send it back
    to (Admin, People lists them to paste into the provider's client)."""
    return ["https://" + (name[:-len(":443")] if name.endswith(":443") else name) for name in security.remote_hosts()]


def private_address():
    """The private address's first door_addresses() entry (security.private_hosts), where a container's first admin is
    claimed by the setup code; None when the remote door names none."""
    private = set(security.private_hosts())
    return next((address for name, address in zip(security.remote_hosts(), door_addresses()) if name in private), None)


def public_address():
    """The public door's address (accounts.PUBLIC_DOOR): `https://` and the name TAGPUP_PUBLIC_HOST declares
    (security.public_host), or None when it is not set. What a public link's address is made of, never this PC's nor
    the private door's."""
    host = security.public_host()
    return None if host is None else "https://" + host


def public_name():
    """The public door's host, the relying party id of a passkey made there (security.public_host without a port), or
    None when no public name is declared: where a phone link is taken (accounts.phone_link_options)."""
    host = security.public_host()
    return None if host is None else security.hostname_of(host)


def relying_party(host=None):
    """The site passkeys are for: the configured name (security.remote_hosts) the request came by, never a name it
    makes up (the door refused any other Host). Its id is that name without its port; its origins every
    door_addresses() entry of that name (`name` and `name:8443` both). Each name is its own site, so a passkey made at
    one door's name signs in only there."""
    host = (request.headers.get("Host", "") if host is None else host).strip().lower()
    names = security.remote_hosts()
    rp_id = security.hostname_of(next(name for name in names if name in (host, security.hostname_of(host))))
    origins = tuple(address for name, address in zip(names, door_addresses()) if security.hostname_of(name) == rp_id)
    return passkeys.RelyingParty(rp_id, origins)


def door_address(host=None):
    """The door_addresses() entry the request came by: its name as configured, exactly or, for a name configured
    without a port, by its host; None for a name not configured (the door refused it before)."""
    host = (request.headers.get("Host", "") if host is None else host).strip().lower()
    pairs = list(zip(security.remote_hosts(), door_addresses()))
    exact = [address for name, address in pairs if host in (name, address[len("https://"):])]
    by_host = [address for name, address in pairs if name == security.hostname_of(host)]
    return (exact + by_host + [None])[0]


#: The environ's word for the remote door a request came to, accounts.PUBLIC_DOOR or security.REMOTE_DOOR, set by
#: Dressed before anything answers there; none at this PC's door.
AT = "tagpup.at"


def client_address(environ):
    """The client's address: from the door's own proxy (security.own_proxy), the rightmost X-Forwarded-For entry, the
    one that proxy appended (cloudflared, tailscale serve and a reverse proxy all append); from any other peer, or with
    none, the socket's. For the sign-in limits and the events only, never for trust. Not read from the proxy, every
    sign-in would share one address's limit, so one stranger's twenty failures would refuse everyone (the plan's
    review, row 8); read from another peer, anyone reaching the door's port would choose the address its failures and
    events are put under."""
    peer = environ.get("REMOTE_ADDR")
    at = environ.get(AT)
    if security.own_proxy(peer, security.LOCAL_DOOR if at is None else security.REMOTE_DOOR,
                          public=at == accounts.PUBLIC_DOOR):
        entries = [entry.strip() for entry in environ.get("HTTP_X_FORWARDED_FOR", "").split(",") if entry.strip()]
        if entries:
            return entries[-1]
    return peer


def _answer(start_response, status, body, kind="application/json", headers=()):
    data = body.encode("utf-8")
    start_response(status, [("Content-Type", kind), ("Content-Length", str(len(data))), *headers])
    return [data]


def _error(start_response, status, sentence):
    return _answer(start_response, status, json.dumps({"success": False, "error": sentence}))


#: What a container's remote or public door tells a peer that is not its own sidecar (security.own_proxy).
NOT_ITS_PROXY = ("TagPup answers here only through its own Tailscale sidecar: open TagPup by its tailnet or public "
                 "name, not by its container's address.")


class Door:
    """WSGI: who is asking at the door `door`, before `inner` (a LibraryFromUrl) opens a library. `app` is the Flask app
    whose routes NEEDS classifies."""

    def __init__(self, inner, app, door, capped=False):
        if door not in security.DOORS:
            raise ValueError("door is %s, not %r" % (" or ".join(security.DOORS), door))
        self.inner, self.app, self.door, self.capped = inner, app, door, capped

    def __call__(self, environ, start_response):
        if self.door == security.LOCAL_DOOR:
            environ[PERSON] = None
            return self.inner(environ, start_response)
        # No PERSON until who is asking is known: the gate outside (tagpup.web.lifecycle) reads it as undecided.
        try:
            return self._remote(environ, start_response)
        finally:
            environ.setdefault(PERSON, None)   # turned away before anybody was named: nobody's

    def _rule(self, path, method):
        try:
            rule, _args = self.app.url_map.bind("door").match(path, method=method, return_rule=True)
        except HTTPException:
            return None
        return rule.rule

    def _remote(self, environ, start_response):
        if serving.in_a_container() and not security.own_proxy(environ.get("REMOTE_ADDR"), security.REMOTE_DOOR,
                                                               public=self.capped):
            # In a container the door's own sidecar first: another container on the network, or a process on the
            # machine Docker runs on, reaching this port directly is told so, and nothing it sent is read.
            environ[REFUSED] = "not_its_proxy"
            return _answer(start_response, "403 FORBIDDEN", NOT_ITS_PROXY, "text/plain; charset=utf-8")
        # The Host first: a request for a name that is not this door's reads nothing (security.guard says it again).
        problem = security.refusal(environ.get("HTTP_HOST", ""), environ.get("HTTP_ORIGIN"), security.remote_hosts())
        if problem:
            environ[REFUSED] = "host_or_origin"
            return _answer(start_response, "403 FORBIDDEN", problem, "text/plain; charset=utf-8")
        if self.capped and public_door.closed(tagpup_config.data_dir()):
            # The public address closed (tagpup.services.public_door): its one sentence, before any accounts read, as
            # plain text with no header of an update (web/common/api.js would send it again for good).
            environ[REFUSED] = logs.ADDRESS_CLOSED
            return _answer(start_response, "503 SERVICE UNAVAILABLE", public_door.sentence(tagpup_config.data_dir()),
                           "text/plain; charset=utf-8")
        method = environ.get("REQUEST_METHOD", "GET")
        path = environ.get("PATH_INFO") or "/"
        named = self.inner.named_in(path)
        rule = self._rule(named[1] if named else path, method)
        if (method not in ("GET", "HEAD") and environ.get("HTTP_X_TAGPUP") != "1"
                and not ((rule, method) in FORM_POSTS and not named and environ.get("HTTP_ORIGIN"))):
            environ[REFUSED] = "not_from_a_page"
            return _error(start_response, "403 FORBIDDEN", NOT_FROM_A_PAGE)
        if rule is None and ((named[1] if named else path) + "/").startswith(SHARED):
            # A public link's path at a door that serves none (the private one): the plain 404 an unknown link has,
            # never the sign-in page, whose `next=` would carry the token.
            environ[REFUSED] = "no_such_link"
            return _answer(start_response, "404 NOT FOUND", link_tokens.NO_SUCH, "text/plain; charset=utf-8")
        need = need_of(rule, method) if rule else None
        token = parse_cookie(environ).get(COOKIE)
        place = accounts_file()
        try:
            if (serving.in_a_container() and not self.capped and not named and (rule, method) in SETTING_UP
                    and not accounts.has_people(place)):
                # A container's first start: its first admin claimed by the setup code, on the sign-in page (SETTING_UP),
                # a cookie of a home before or not; the public door never (capped).
                who = None
            elif token:
                who = accounts.session(place, token)
            elif not accounts.is_there(place):
                raise Unavailable("the accounts file is not there")
            else:
                who = None
        except Unavailable as e:
            logger.warning("%s: %s", UNAVAILABLE, e)
            environ[REFUSED] = "unavailable"
            return _error(start_response, "503 SERVICE UNAVAILABLE", UNAVAILABLE)
        if who is not None and (self.capped or who.door == accounts.PUBLIC_DOOR):
            who = who.capped_here()   # the public door, or a session opened there: an admin is a contributor
        if who is None and need != PUBLIC:
            environ[REFUSED] = "sign_in_first"
            return self._sign_in_first(environ, start_response)
        if named and (who is None or who.role_in(self.inner.file_name(named[0])) is None):
            environ[REFUSED] = "no_such_library"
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


class Hardened:
    """WSGI, outermost at every door, outside the drain's gate: every answer, the gate's own 503 included, carries
    HARDENING, each header the answer did not set itself."""

    def __init__(self, inner):
        self.inner = inner

    def __call__(self, environ, start_response):
        def hardened(status, headers, exc_info=None):
            have = {name.lower() for name, _ in headers}
            headers = list(headers) + [(name, value) for name, value in HARDENING if name.lower() not in have]
            return start_response(status, headers, exc_info) if exc_info else start_response(status, headers)
        return self.inner(environ, hardened)


class Dressed:
    """WSGI at the remote door, outside the drain's gate (Hardened outside it): the version answering (X-TagPup-Version,
    the launcher's) is told only to a person signed in, where this PC's door always tells it: the repository is public,
    so a version names the code a stranger faces. Every answer refused (a rule named it, REFUSED)
    or failed (400 or more, or an exception that leaves it) is counted (`_count`), its first status alone, as asked at
    `at` (accounts.PUBLIC_DOOR or security.REMOTE_DOOR): told here, since the gate answers before the Door runs."""

    def __init__(self, inner, at):
        self.inner, self.at = inner, at

    def __call__(self, environ, start_response):
        environ[AT] = self.at   # which door's proxy says the client's address (client_address)
        answered = []

        def dressed(status, headers, exc_info=None):
            if not answered:
                answered.append(status)
                _count(self.at, environ, status)
            if environ.get(PERSON) is None:
                headers = [(name, value) for name, value in headers if name.lower() != launcher.VERSION_HEADER.lower()]
            return start_response(status, headers, exc_info) if exc_info else start_response(status, headers)
        try:
            return self.inner(environ, dressed)
        except Exception:
            if not answered:   # the server's own 500, which this answer never started
                answered.append("500")
                _count(self.at, environ, "500")
            raise


def _count(at, environ, status):
    """An answer counted among the refusals (tagpup.logs.Refusals), if a rule refused it or its status is 400 or more:
    at which address (accounts.door_words of `at`), its status, the rule's name (never the path asked: a path may hold a link's token), and the client's address."""
    code = int(str(status).split(" ", 1)[0])
    rule = environ.get(REFUSED)
    if rule is None and code < 400:
        return
    logs.REFUSALS_COUNTED.count(accounts.door_words(at), code, rule, client_address(environ))


def require():
    """before_request, right after security.guard: at the remote door the route's NEEDS against the person's role in
    the URL's library; refused 403 with a sentence, nothing done. The local door asks nothing."""
    if security.door() != security.REMOTE_DOOR or request.url_rule is None:
        return None   # no such route: Flask answers it
    need = need_of(request.url_rule.rule, request.method)
    if need is None:
        return _refuse("not_offered", NOT_OFFERED)
    if need == PUBLIC:
        return None
    by_op = BY_OP.get((request.url_rule.rule, request.method))
    if by_op is not None:
        key, needs = by_op
        asked = _body().get(key)
        need = needs.get(asked, ADMIN) if isinstance(asked, str) else ADMIN
    who = person()
    if need == SHARE:
        if not who.shares_publicly:
            return _refuse("not_a_sharer", NOT_A_SHARER)
        need = VIEW
    library = request.environ.get("tagpup.library")
    if library is None:
        if request.url_rule.rule not in LIBRARY_FREE:
            return _refuse("name_a_library", NAME_A_LIBRARY)
        role = accounts.ADMIN if who.is_admin else accounts.VIEWER
    else:
        role = who.role_in(os.path.basename(library.path))
    if _RANK[role] < _RANK[_ROLE[need]]:
        return _refuse("not_your_role", NOT_YOUR_ROLE)
    if role != accounts.ADMIN:
        return _own_folders(library, need)
    return None


def _refuse(rule, sentence):
    """require's 403 with `sentence`, the rule that refused it named for Dressed's count (REFUSED)."""
    request.environ[REFUSED] = rule
    return responses.error(403, sentence)


def _own_folders(library, need):
    """The library's own folders asked for, by a person who is not the admin: None, or the 403 that refuses them."""
    asked = roots_ingress.paths_asked()
    if not asked:
        return None
    if library is None:
        return _refuse("outside_roots", OUTSIDE_ROOTS)
    if need != VIEW and request.url_rule.rule not in LOOKS:
        folders = [path for is_folder, path in asked if is_folder]
        photos = [path for is_folder, path in asked if not is_folder]
        if library_actions.split(library, photos)[1] or not all(library_actions.holds(library, f) for f in folders):
            return _refuse("not_held", NOT_HELD)
        return None
    if request.url_rule.rule in ROWS_ONLY:
        return None
    if not all(library_actions.offers(library, path, roots_ingress.within_roots(library, path), is_folder)
               for is_folder, path in asked):
        return _refuse("outside_roots", OUTSIDE_ROOTS)
    return None


def admin_here(library):
    """May this request act as the admin in `library` (the one the URL names): what the door's ADMIN row asks (NEEDS,
    may), /api/me's `can`. This PC at the local door; at a remote door the person signed in, never an admin capped at the
    public door (Door). A route a viewer reaches asks it for what only an admin sees there (an album's editing, a
    gathering's view of /api/library/ids and /api/library/cards)."""
    if security.door() == security.LOCAL_DOOR:
        return True
    who = person()
    return who is not None and ADMIN in may(who.role_in(os.path.basename(library.path)))


def may(role):
    """The levels of NEEDS a role reaches, least first: what a page offers it (CAPABILITIES)."""
    if role is None:
        return []
    return [need for need in (VIEW, CONTRIBUTE, ADMIN) if _RANK[role] >= _RANK[_ROLE[need]]]


# ---- Who is asking, at both doors ------------------------------------------------------------------------------------

asking = Blueprint("me", __name__)


@asking.get("/api/me")
def me():
    """Who is asking and what they may do in the library the URL names (`role`, and `can`: CAPABILITIES they reach).
    At the remote door the person signed in: login, display name, whether admin, their role in each library granted
    (the library's file name). At the local door this PC, which may do everything."""
    library = request.environ.get("tagpup.library")
    name = os.path.basename(library.path) if library is not None else None
    if security.door() == security.LOCAL_DOOR:
        return jsonify({"success": True, "this_pc": True, "login": None, "display_name": actor.THIS_PC_NAME, "admin": True,
                        "roles": {}, "library": name, "role": accounts.ADMIN, "can": list(CAPABILITIES)})
    who = person()
    role = who.role_in(name) if name else (accounts.ADMIN if who.is_admin else None)
    can = may(role) + ([SHARE] if role is not None and who.shares_publicly else [])
    return jsonify({"success": True, "this_pc": False, "login": who.login, "display_name": who.display_name,
                    "admin": who.is_admin, "capped": who.capped, "roles": dict(who.roles), "library": name, "role": role,
                    "can": can})


# ---- The remote door's own routes: signing in and out, an invite accepted ---------------------------------------------

routes = Blueprint("auth", __name__)


def _body():
    """The request's JSON object; anything else (a list, a number, none) is an empty one."""
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _with_session(reply, token, keep):
    """`reply` carrying the session cookie of `token`, the one place its flags are spelled: `__Host-`, Secure,
    HttpOnly, SameSite=Lax, Path=/, and today's long_session with `keep` (security_settings), else the browser's
    session."""
    kept = security_settings.value("long_session", accounts_file()) if keep else None
    reply.set_cookie(COOKIE, token, max_age=int(kept.total_seconds()) if kept else None,
                     path="/", secure=True, httponly=True, samesite="Lax")
    return reply


def _signed_in(result, keep):
    """A signed-in Result answered with its session cookie; a refusal with its sentence."""
    if result.refused:
        return responses.refused(result)
    return _with_session(jsonify({"success": True}), result.details["token"], keep)


def _unavailable(error):
    logger.warning("%s: %s", UNAVAILABLE, error)
    return responses.error(503, UNAVAILABLE)


def door_here():
    """The door a way in asked here is recorded with, by what this server is and never by a header: the public door's own name there, else the remote door's."""
    return accounts.PUBLIC_DOOR if security.is_public() else security.REMOTE_DOOR


@routes.post("/api/signin")
def sign_in():
    """A session for {"login", "password", "keep"}: its cookie set, `keep` for today's long_session, else for the browser's
    session. Every failure says one sentence (accounts.FAILED); the admin's login at the public door,
    accounts.ADMIN_BY_PASSKEY."""
    body = _body()
    keep = body.get("keep") is True
    try:
        result = accounts.sign_in(accounts_file(), str(body.get("login") or ""), str(body.get("password") or ""),
                                  door_here(), keep=keep, user_agent=request.headers.get("User-Agent"),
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
                                        door_here(), user_agent=request.headers.get("User-Agent"),
                                        address=client_address(request.environ))
    except Unavailable as e:
        return _unavailable(e)
    return _signed_in(result, False)


def _accounts_route(route):
    """A route of the accounts file: Unavailable answered 503 UNAVAILABLE."""
    @functools.wraps(route)
    def answered():
        try:
            return route()
        except Unavailable as e:
            return _unavailable(e)
    return answered


def _ceremony(result):
    """A begun ceremony's id and the browser's options; a refusal with its sentence."""
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "ceremony": result.details["ceremony"], "options": result.details["options"]})


def _who_asks():
    return dict(user_agent=request.headers.get("User-Agent"), address=client_address(request.environ))


@routes.post("/api/signin/passkey/options")
@_accounts_route
def passkey_sign_in_options():
    """The options to sign in with a passkey, and the ceremony they belong to: {"ceremony", "options"}."""
    return _ceremony(accounts.passkey_sign_in_options(accounts_file(), relying_party(),
                                                      address=client_address(request.environ), door=door_here()))


@routes.post("/api/signin/passkey")
@_accounts_route
def passkey_sign_in():
    """A session for {"ceremony", "credential", "keep"}, the credential navigator.credentials.get()'s answer: its cookie
    set as /api/signin's. Every failure says accounts.FAILED."""
    body = _body()
    keep = body.get("keep") is True
    return _signed_in(accounts.sign_in_with_passkey(accounts_file(), body.get("ceremony"), body.get("credential"),
                                                    relying_party(), door_here(), keep=keep, **_who_asks()),
                      keep)


@routes.post("/api/welcome/passkey/options")
@_accounts_route
def welcome_passkey_options():
    """The options to accept the invite {"token"} with a passkey: {"ceremony", "options"}."""
    body = _body()
    return _ceremony(accounts.welcome_options(accounts_file(), str(body.get("token") or ""), relying_party(),
                                              address=client_address(request.environ)))


@routes.post("/api/welcome/passkey")
@_accounts_route
def welcome_passkey():
    """The invite accepted with a passkey: {"token", "ceremony", "credential", "name"}, the passkey added and the
    session's cookie set; the person has no password."""
    body = _body()
    return _signed_in(accounts.accept_invite_with_passkey(
        accounts_file(), str(body.get("token") or ""), body.get("ceremony"), body.get("credential"), body.get("name"),
        relying_party(), door_here(), **_who_asks()), False)


@routes.post("/api/add-phone/passkey/options")
@_accounts_route
def add_phone_options():
    """The options for the phone that opened the admin's link {"token"} to make a passkey for the public name:
    {"ceremony", "options"}; the link is not spent."""
    body = _body()
    return _ceremony(accounts.phone_link_options(accounts_file(), str(body.get("token") or ""), relying_party(),
                                                 door_here(), public_name(), address=client_address(request.environ)))


@routes.post("/api/add-phone/passkey")
@_accounts_route
def add_phone():
    """The admin's link taken: {"token", "ceremony", "credential", "name"}, the passkey added for the public door and
    the phone's session cookie set, capped as every public door's session is."""
    body = _body()
    return _signed_in(accounts.add_passkey_from_phone_link(
        accounts_file(), str(body.get("token") or ""), body.get("ceremony"), body.get("credential"), body.get("name"),
        relying_party(), door_here(), public_name(), **_who_asks()), False)


@routes.get("/api/passkeys")
@_accounts_route
def my_passkeys():
    """The signed-in person's passkeys: {"passkeys": [{"id", "name", "created", "last_used", "door"}]}, door "public"
    for one made by a phone link."""
    return jsonify({"success": True, "passkeys": accounts.passkeys_of(accounts_file(), person().id)})


@routes.post("/api/passkeys/options")
@_accounts_route
def add_passkey_options():
    """The options for the signed-in person to add a passkey: {"ceremony", "options"}; refused
    (accounts.CONFIRM_TO_ADD_A_PASSKEY, 409 `confirm`) unless they confirmed it's them in the last ten minutes
    (accounts._passkeys_proven)."""
    return _ceremony(accounts.passkey_options(accounts_file(), person(), relying_party()))


@routes.post("/api/passkeys/add")
@_accounts_route
def add_passkey():
    """{"ceremony", "credential", "name"}: the passkey added to the signed-in person's. {"changed", "passkey_id"}."""
    body = _body()
    result = accounts.add_passkey(accounts_file(), person(), body.get("ceremony"), body.get("credential"),
                                  body.get("name"), relying_party(), address=client_address(request.environ))
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed, "passkey_id": result.details["passkey_id"]})


@routes.post("/api/passkeys/remove")
@_accounts_route
def remove_passkey():
    """{"id"}: one of the signed-in person's own passkeys removed. {"changed": 0 or 1}; refused as
    accounts.remove_passkey says (409 `confirm` unless they confirmed it's them in the last ten minutes)."""
    body = _body()
    asked = body.get("id")
    if not responses.is_row_id(asked):
        return responses.error(400, responses.NAME_A_PASSKEY)
    who = person()
    result = accounts.remove_passkey(accounts_file(), who.id, asked, by=who.id,
                                     address=client_address(request.environ), asker=who)
    if result.refused:
        return responses.refused(result)
    return jsonify({"success": True, "changed": result.changed})


# ---- "Continue with Google": a provider's sign-in (tagpup.web.identity.oidc) -----------------------------------------

_BINDING = re.compile(r"^[A-Za-z0-9_-]{43}$")
#: What a start or a callback answers when the browser says another page fetched it (an image, a frame, a script):
#: only a tap, a navigation, goes to the provider and back.
NOT_A_NAVIGATION = "Continue with Google is opened by a tap on the sign-in page"
#: What a start naming an invite answers unless it is the welcome page's own form: a link or another site's page.
INVITE_BY_FORM = "An invite is accepted with Google from its welcome page"


def _fetched_by_a_page():
    """Did the browser say this request is not a navigation (Sec-Fetch-Dest other than `document`)? Another site's
    <img> to the start or the callback says `image`; a browser too old to say anything is let through, the binding
    cookie and the limits then answering for it."""
    dest = request.headers.get("Sec-Fetch-Dest")
    return dest is not None and dest != "document"


def _providers_folder():
    """The folder the providers file is kept in: the accounts file's."""
    return os.path.dirname(accounts_file())


def same_site_path(text):
    """`text` when it is a path of this site (`/...`, never `//` or a backslash, which a browser reads as another
    site, and no control character), else `/`."""
    if (not isinstance(text, str) or not text.startswith("/") or text.startswith("//") or "\\" in text
            or len(text) > 2000 or any(ord(c) < 0x20 or ord(c) == 0x7F for c in text)):
        return "/"
    return text


def _back_to_sign_in(code, provider, next_path=None):
    """The sign-in page, told to say the sentence of `code` (accounts.SAID) and where to go once signed in."""
    query = {"said": code, "by": provider}
    if next_path and same_site_path(next_path) != "/":
        query["next"] = next_path
    return redirect("/signin?" + urllib.parse.urlencode(query), code=302)


def _configured(provider):
    """The provider's settings on this PC, or None when it is not set; a file that cannot be read is logged and taken
    as none set, so the page offers passwords and passkeys still."""
    try:
        return oidc.configured(_providers_folder()).get(provider)
    except Unavailable as e:
        logger.warning("Sign-in with a provider is unavailable: %s", e)
        return None


@routes.get("/api/signin/providers")
def sign_in_providers():
    """The providers a person may sign in with here, [{"name", "label"}], and the sentence of the sign-in page's
    `said` code for the provider `by` (accounts.SAID), or null."""
    try:
        names = sorted(oidc.configured(_providers_folder()))
    except Unavailable as e:
        logger.warning("Sign-in with a provider is unavailable: %s", e)
        names = []
    by = request.args.get("by")
    return jsonify({"success": True, "said": accounts.said(request.args.get("said"), oidc.LABELS.get(by, "Google")),
                    "providers": [{"name": name, "label": "Continue with " + oidc.LABELS[name]} for name in names]})


@routes.get("/api/signin/oidc/<provider>/start")
def oidc_start(provider):
    """To the provider, to sign in with it: its ceremony begun (accounts.oidc_begin) and this browser bound to it by
    OIDC_COOKIE (one it has kept, so two taps make two ceremonies of one browser), and `next` (a path of this site) and
    `keep` ("1") kept for the way back. Anything that stops it, the provider not set or not answering among them, sends
    the browser back to the sign-in page with its sentence. One naming an invite is refused 403: an invite is accepted
    only by the welcome page's form (oidc_start_with_invite), so a link cannot start it."""
    if _fetched_by_a_page():
        return responses.error(403, NOT_A_NAVIGATION)
    if "invite" in request.args:
        return responses.error(403, INVITE_BY_FORM)
    return _oidc_start(provider, same_site_path(request.args.get("next")), request.args.get("keep") == "1", None)


@routes.post("/api/signin/oidc/<provider>/start")
def oidc_start_with_invite(provider):
    """The welcome page's Continue with Google: its form, {"invite": the invite's token} in the body, never the
    address. Begun as oidc_start, the invite's hash kept with the ceremony so the way back accepts that invite with this
    Google account, and only when the form's Origin is the door's own name the request came by (door_address): another
    site's form, or one with no Origin, is refused 403 with nothing begun."""
    if _fetched_by_a_page():
        return responses.error(403, NOT_A_NAVIGATION)
    origin, base = (request.headers.get("Origin") or "").strip().lower(), door_address()
    if base is None or origin != base.lower():
        return responses.error(403, INVITE_BY_FORM)
    invite = request.form.get("invite")
    if not isinstance(invite, str) or not invite:
        return _back_to_sign_in("invite-gone", provider)
    return _oidc_start(provider, "/", False, invite)


def _oidc_start(provider, next_path, keep, invite):
    """A provider's ceremony begun, with `invite` (an invite's token) or None, and the browser sent to the provider."""
    settings, base = _configured(provider), door_address()
    if settings is None or base is None:
        return _back_to_sign_in("failed", provider, next_path)
    binding = request.cookies.get(OIDC_COOKIE)
    if not isinstance(binding, str) or not _BINDING.match(binding):
        binding = secrets.token_urlsafe(32)
    nonce, verifier = oidc.new_secrets()
    redirect_uri = "%s/api/signin/oidc/%s/callback" % (base, provider)
    try:   # the limits first, then the provider: a flood of starts never reaches it
        began = accounts.oidc_begin(accounts_file(), provider, {"nonce": nonce, "verifier": verifier,
                                                                "redirect_uri": redirect_uri, "next": next_path,
                                                                "keep": keep},
                                    binding, address=client_address(request.environ), invite=invite,
                                    door=door_here())
    except Unavailable as e:
        logger.warning("%s: %s", UNAVAILABLE, e)
        return _back_to_sign_in("failed", provider, next_path)
    if began.refused:
        return _back_to_sign_in(began.details.get("said", "failed"), provider, next_path)
    try:
        target = oidc.start_url(provider, settings["client_id"], redirect_uri,
                                                            began.details["ceremony"], nonce, verifier)
    except Unavailable as e:   # its ceremony is left to expire, counted as begun
        logger.warning("%s did not answer: %s", oidc.LABELS[provider], e)
        return _back_to_sign_in("away", provider, next_path)
    reply = redirect(target, code=302)
    reply.set_cookie(OIDC_COOKIE, binding, max_age=int(accounts.CEREMONY_LIFETIME.total_seconds()), path="/",
                     secure=True, httponly=True, samesite="Lax")
    return reply


@routes.get("/api/signin/oidc/<provider>/callback")
def oidc_callback(provider):
    """Back from the provider: {"state", "code"} (or its "error"). The ceremony used once and checked against this
    browser's OIDC_COOKIE, the code exchanged and the ID token checked (oidc.verified_email), the email matched to an
    account (accounts.sign_in_with_oidc): the session's cookie set and the browser sent on to `next`, else back to the
    sign-in page with its sentence. The binding cookie is cleared either way, so of two ceremonies one browser began,
    the first back wins and the second is refused."""
    if _fetched_by_a_page():
        return responses.error(403, NOT_A_NAVIGATION)   # the binding cookie kept: the tap's own way back still comes
    settings, args = _configured(provider), request.args

    def check(values):
        if not args.get("code"):
            return None, None, None, "no code (cancelled at the provider, or refused there)"
        try:
            return (*oidc.verified_email(provider, settings, args.get("code"), values["redirect_uri"], values["nonce"],
                                         values["verifier"]), None)
        except oidc.Refused as e:
            return None, None, None, str(e)
    if settings is None:
        reply = _back_to_sign_in("failed", provider)
    else:
        try:
            result = accounts.sign_in_with_oidc(
                accounts_file(), provider, oidc.LABELS[provider], args.get("state"), request.cookies.get(OIDC_COOKIE),
                check, door_here(), **_who_asks())
        except Unavailable as e:
            logger.warning("%s: %s", UNAVAILABLE, e)
            result = None
        if result is None or result.refused:
            details = result.details if result is not None else {}
            reply = _back_to_sign_in(details.get("said", "failed"), provider, details.get("next"))
        else:
            reply = _with_session(redirect(same_site_path(result.details["next"]), code=302), result.details["token"],
                                  result.details["keep"])
    reply.delete_cookie(OIDC_COOKIE, path="/", secure=True, httponly=True, samesite="Lax")
    return reply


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
