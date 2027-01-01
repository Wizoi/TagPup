"""Public links (docs/plans/public-share-links.md, cut 1; tagpup.services.share_links).

`public`: GET /s/<token>, the viewer page (web/share/: its own share.js and share.css at /s/, the door's /common/
theme; a drop link's guest's page, drop.html, and its drop.js and drop.css are served from the same folder), which reads GET /s/<token>/data (what the link lets the page show: share_links.about) and the pictures, GET
/s/<token>/t/<n> (item n's, for the grid) and GET /s/<token>/i/<n> (item n's, for the viewer); an album's link also
GET /s/<token>/download (one ZIP of its stripped pictures, share_links.download) and GET /s/<token>/door (its cover at a
few pixels, behind its passcode card, answered without the pass: share_links.door); registered only at the
public door and at this PC's own door (tagpup.web.app), `public` in auth.NEEDS. No route here names a library or takes a
photo id: the token names the link, the link its collection, `n` its frozen item. A passcode link's data and pictures
answer 401 until POST /s/<token>/passcode {passcode} is answered with its pass, kept in PASS_COOKIE (HttpOnly, Secure,
SameSite=Lax, Path=/ as `__Host-` asks, a day) beside the passes to other links the browser holds (MOST_HELD), each
good for its own link alone. The page is the same for every link
(its Open Graph card the pup and "Photos shared with you", never a photo or a title); an ended link's is answered 410,
and shows it ended.
Each refusal is plain text, its status's one sentence (SAID), never the service's: a token no link has is 404, one that
ended 410; 30 unknown tokens from one address in 10 minutes refuse that address further unknown tokens for 15 minutes,
and more than 30 pictures a second are refused (429). Every /s/ answer carries SHARE_HEADERS and `Cache-Control:
private, no-store`, but a picture `private, max-age=3600`, so no cache between keeps it and a copied address dies with the link; the browser's rules
(no frame, no address sent on) it carries as every answer does, from auth.Hardened. The token is never logged:
`as_logged` is what the requests log writes for a path.

`robots`: /robots.txt at the public door, keeping search engines off /s/.

`admin`: the admin's JSON: POST /api/shares/make {collection, title, days, passcode, show_name} in the library the URL names (the token in
this answer alone, with the address to give: the public door's, auth.public_address, never this PC's), POST
/api/shares/update {id} (Update link, in the library the URL names), GET /api/shares/address?id= (a live link's address
again, to the one who made it: decision B-1), GET /api/shares (every link of the home: ADMIN), POST /api/shares/revoke {id}
(a sharer's own links only, auth.sharer). At the remote door `share` (auth.SHARE): the admin, or a person the admin allowed
(accounts.Person.shares_publicly), the capped admin of the public door refused; this PC's own at the local door
(security.THIS_PC_ONLY).
"""
import os
import re
from urllib.parse import quote

from flask import Blueprint, Response, current_app, jsonify, request
from markupsafe import escape

from tagpup import config as tagpup_config
from tagpup.core import actor
from tagpup.core.result import Refused
from tagpup.services import link_tokens, photos, share_links
from tagpup.web import auth, bytes_served, libraries, responses, state

public = Blueprint("share_links", __name__)
robots = Blueprint("robots", __name__)
admin = Blueprint("share_admin", __name__)

#: The path every public link is under (the private door's Door answers it 404 by the same).
PREFIX = auth.SHARED
#: Every /s/ answer: kept out of search engines and image search, and no address sent on from it.
SHARE_HEADERS = (("X-Robots-Tag", "noindex, nofollow, noimageindex"),)
#: How long a browser may keep a link's picture: only the browser (responses.KEPT_BY_THE_BROWSER).
PICTURE_SECONDS = 3600
ROBOTS = "User-agent: *\nDisallow: /s/\n"
#: The viewer page's folder beside the apps' pages, and its own files, each served at /s/<name>.
PAGE = "share"
PAGE_FILES = {"share.js": libraries.SCRIPT_TYPE, "share.css": libraries.STYLE_TYPE,
              "drop.js": libraries.SCRIPT_TYPE, "drop.css": libraries.STYLE_TYPE}
#: What the page holds where this site's address goes: an Open Graph image is an absolute address.
ORIGIN = "{{origin}}"
#: The cookie holding the passes this browser was given, the newest first, joined by ".", and how many it keeps.
PASS_COOKIE = "__Host-tagpup-s"
MOST_HELD = 8
#: What a refusal under /s/ says, by its status: nothing of the link, the photo or the library (a 401's and a 429's
#: say their own: share_links.Closed, share_links.TooMany).
SAID = {404: link_tokens.NO_SUCH, 409: share_links.CHANGED, 410: link_tokens.ENDED, 503: photos.PUBLIC_PICTURE_AWAY}
#: What a link made says when no public name is set: its path alone.
NO_PUBLIC_NAME = ("No public name is set (TAGPUP_PUBLIC_HOST), so this is only the link's path: put the public "
                  "address before it.")
#: What a link's request may raise: answered by plain_refusal.
_REFUSED = (share_links.TooMany, share_links.Ended, share_links.Closed) + responses.ANSWERED

_TOKEN_IN_PATH = re.compile(r"^(/s/)[^/?]*")
#: Said beside a passcode link's 401 when it has a door picture (an album's), so the page asks /door for no other.
DOOR_HEADER = "X-Share-Door"


def as_logged(path):
    """`path` as the requests log may write it: a link's token replaced by <hidden>, and its query left off."""
    if not path.startswith(PREFIX):
        return path
    return _TOKEN_IN_PATH.sub(r"\1<hidden>", path.split("?", 1)[0])


def asker():
    """The asker's address as the sign-in limits read it (auth.client_address), else the socket's: a public link's and
    a drop link's (tagpup.web.drop_routes)."""
    return auth.client_address(request.environ) or request.remote_addr


def _plain(status, sentence):
    return Response(sentence, status=status, mimetype="text/plain")


def plain_refusal(why):
    """The plain answer to what a link's request raised: its status's sentence (SAID), a 401's or a 429's its own; a 503
    asked again in a moment. A page's refusal under /s/, a drop link's too (tagpup.web.drop_routes)."""
    if isinstance(why, (share_links.Closed, share_links.TooMany)):
        return _plain(401 if isinstance(why, share_links.Closed) else 429, str(why))
    status = 410 if isinstance(why, share_links.Ended) else \
        responses.status_of(why)
    reply = _plain(status, SAID[status])
    if status == 503:
        reply.headers["Retry-After"] = str(responses.RETRY_AFTER_SECONDS)
    return reply


def held_passes():
    """The passes this browser holds, newest first: to public links and drop links alike, each good for its own."""
    return [held for held in request.cookies.get(PASS_COOKIE, "").split(".") if held][:MOST_HELD]


def _link(token, unlocked=True):
    """(the live Link, None) or (None, the answer refusing it): with `unlocked`, a passcode link only to a browser
    holding its pass; an album's 401 says it has a door picture (DOOR_HEADER)."""
    link = None
    try:
        link = share_links.lookup(tagpup_config.data_dir(), token, asker())
        if unlocked:
            share_links.let_in(tagpup_config.data_dir(), link, held_passes())
        return link, None
    except _REFUSED as why:
        refusal = plain_refusal(why)
        if link is not None and link.live and isinstance(why, share_links.Closed):
            refusal.headers[DOOR_HEADER] = "1"
        return None, refusal


@public.after_app_request
def _dressed(response):
    """Every answer under /s/, a refusal or a 404 of Flask's own as much as a picture, carries SHARE_HEADERS and is kept
    by nothing unless it says otherwise (a picture)."""
    if request.path.startswith(PREFIX):
        for name, value in SHARE_HEADERS:
            response.headers[name] = value
        response.headers.setdefault("Cache-Control", responses.KEPT_BY_NOTHING)
    return response


def _page_file(name):
    with open(os.path.join(os.path.dirname(current_app.config["PAGES"]), PAGE, name), "rb") as handle:
        return handle.read()


def page(name, status=200):
    """A page of PAGE's served under /s/, the viewer's or a drop link's guest's (tagpup.web.drop_routes): `name`, the
    door's own address where its card names one (ORIGIN), kept by nothing."""
    origin = auth.door_address() or request.host_url.rstrip("/")   # the door's https name; this PC's preview its own
    text = _page_file(name).decode("utf-8").replace(ORIGIN, str(escape(origin)))
    return Response(text, status=status, content_type=libraries.HTML_TYPE, headers=libraries.NO_CACHE)


@public.get("/s/<token>")
def shared(token):
    """The viewer page, the same for every link: 200 for a live one, 410 for one that ended (the page says so); a token
    no link has is the plain 404."""
    _found, refusal = _link(token, unlocked=False)
    if refusal is not None and refusal.status_code != 410:
        return refusal
    return page("index.html", 200 if refusal is None else 410)


@public.get("/s/share.js")
@public.get("/s/share.css")
@public.get("/s/drop.js")
@public.get("/s/drop.css")
def shared_page_file():
    """The pages' own scripts and stylesheets: the viewer's, and a drop link's guest's (which wears share.css too)."""
    name = request.path[len(PREFIX):]
    return Response(_page_file(name), content_type=PAGE_FILES[name], headers=libraries.NO_CACHE)


@public.get("/s/<token>/data")
def shared_data(token):
    """What the page shows of the link: its title, how many pictures, and who shared it when the link says so."""
    link, refusal = _link(token)
    if refusal is not None:
        return refusal
    try:
        told = share_links.about(tagpup_config.data_dir(), link)
    except _REFUSED as why:
        return plain_refusal(why)
    return jsonify(dict(told, success=True))


@public.post("/s/<token>/passcode")
def shared_passcode(token):
    """The link's passcode: right, its pass is added to the browser's (PASS_COOKIE); wrong 401, locked 429."""
    link, refusal = _link(token, unlocked=False)
    if refusal is not None:
        return refusal
    body = request.get_json(silent=True)
    try:
        given = share_links.unlock(tagpup_config.data_dir(), link, body.get("passcode") if isinstance(body, dict) else None,
                                   asker())
    except _REFUSED as why:
        return plain_refusal(why)
    return give_pass(jsonify({"success": True}), given)


def give_pass(reply, given):
    """`reply` with the pass `given` (share_links.unlock's; None: none) put first among those the browser holds."""
    if given is not None:
        reply.set_cookie(PASS_COOKIE, ".".join(([given] + held_passes())[:MOST_HELD]), max_age=share_links.PASS_SECONDS,
                         path="/", secure=True, httponly=True, samesite="Lax")
    return reply


def _turn(link):
    """The turn `link`'s pictures are decoded on (responses.bound_decoding), the link's own whoever asks."""
    return responses.bound_decoding((photos.A_LINK, link.id))


def _picture(token, n, small):
    link, refusal = _link(token)
    if refusal is not None:
        return refusal
    try:
        data, photo_id, whole = share_links.picture(tagpup_config.data_dir(), link, n, asker(), small, request.args.get("v"),
                                             _turn(link))
    except _REFUSED as why:   # 404 gone, withheld or out of the collection; 409 an album changed; 429; 503 its share asleep
        return plain_refusal(why)
    return bytes_served.showing(bytes_served.sent(responses.image(data, "image/jpeg", PICTURE_SECONDS), whole), photo_id)


@public.get("/s/<token>/i/<int:n>")
def shared_picture(token, n):
    """Item `n`'s picture: a JPEG at most 2,048 px, nothing of its file."""
    return _picture(token, n, False)


@public.get("/s/<token>/t/<int:n>")
def shared_grid_picture(token, n):
    """Item `n`'s picture for the grid: at most images.PUBLIC_GRID_SIDE, made as the viewer's is."""
    return _picture(token, n, True)


@public.get("/s/<token>/door")
def shared_door(token):
    """An album link's cover, so few pixels nothing in it is recognisable, for its passcode card: no pass asked."""
    link, refusal = _link(token, unlocked=False)
    if refusal is not None:
        return refusal
    try:
        data = share_links.door(tagpup_config.data_dir(), link, asker(), _turn(link))
    except _REFUSED as why:
        return plain_refusal(why)
    return responses.image(data, "image/jpeg", PICTURE_SECONDS)


@public.get("/s/<token>/download")
def shared_download(token):
    """An album link's pictures, one ZIP sent as it is made (share_links.download): 404 for a link that is not an
    album's or whose Download is off, 429 while another from this address is being sent."""
    link, refusal = _link(token)
    if refusal is not None:
        return refusal
    try:
        made = share_links.download(tagpup_config.data_dir(), link, asker(), _turn(link))
    except _REFUSED as why:
        return plain_refusal(why)
    return _sent_zip(made)


def _sent_zip(made):
    """The answer of a link's ZIP (photos.Download), streamed as it is made, its bytes counted when it ends
    (bytes_served.Counted: the day's total of what was sent, docs/plans/door-hardening.md, DV8)."""
    plain = made.name.encode("ascii", "ignore").decode() or "Album.zip"
    return Response(bytes_served.Counted(made), mimetype="application/zip", direct_passthrough=True, headers={
        "Content-Disposition": "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (plain, quote(made.name))})


@public.get("/s/")
@public.get("/s/<path:rest>")
def shared_nothing(rest=""):
    """Anything else under /s/: 404, as an unknown link is, never the sign-in page."""
    return _plain(404, link_tokens.NO_SUCH)


@robots.get("/robots.txt")
def robots_txt():
    return Response(ROBOTS, mimetype="text/plain")


def _answered(work):
    try:
        return jsonify(dict(work(), success=True))
    except responses.ANSWERED as why:
        return responses.of(why)


def _body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise Refused(link_tokens.NO_SUCH)
    return body


@admin.post("/api/shares/make")
def share_make():
    def made():
        body = _body()
        link = share_links.make(state.require(), actor.login(), body.get("collection"), body.get("title", ""),
                                body.get("days", share_links.DEFAULT_DAYS), body.get("passcode"),
                                body.get("show_name", False))
        return addressed(link)
    return _answered(made)


def addressed(link):
    """`link` ({path, ...}) with the address to give, the public door's, and a note when there is none."""
    door = auth.public_address()
    return dict(link, address=door + link["path"] if door else None, note=None if door else NO_PUBLIC_NAME)


@admin.get("/api/shares/address")
def share_address():
    """A live link's address again, to the admin who made it; never logged (the query holds only its id)."""
    def again():
        asked = request.args.get("id", "")
        share_id = int(asked) if asked.isascii() and asked.isdigit() and len(asked) < 20 else None
        return addressed(link_tokens.address(tagpup_config.data_dir(), share_id, actor.login()))
    return _answered(again)


@admin.post("/api/shares/update")
def share_update():
    def updated():
        body = _body()
        return share_links.update(state.require(), body.get("id"), actor.login())
    return _answered(updated)


@admin.get("/api/shares")
def shares_listed():
    return _answered(lambda: share_links.listed(tagpup_config.data_dir()))


@admin.post("/api/shares/revoke")
def share_revoke():
    def revoked():
        body = _body()
        return share_links.revoke(tagpup_config.data_dir(), body.get("id"), auth.sharer())
    return _answered(revoked)
