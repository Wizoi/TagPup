"""Public links (docs/plans/public-share-links.md, cut 1; tagpup.services.share_links).

`public`: GET /s/<token>, the viewer page (web/share/: its own share.js and share.css at /s/, the door's /common/
theme), which reads GET /s/<token>/data (what the link lets the page show: share_links.about) and the pictures, GET
/s/<token>/t/<n> (item n's, for the grid) and GET /s/<token>/i/<n> (item n's, for the viewer); registered only at the
public door and at this PC's own door (tagpup.web.app), `public` in auth.NEEDS. No route here names a library or takes a
photo id: the token names the link, the link its collection, `n` its frozen item. The page is the same for every link
(its Open Graph card the pup and "Photos shared with you", never a photo or a title); an ended link's is answered 410,
and shows it ended.
Each refusal is plain text, its status's one sentence (SAID), never the service's: a token no link has is 404, one that
ended 410; 30 unknown tokens from one address in 10 minutes refuse that address further unknown tokens for 15 minutes,
and more than 30 pictures a second are refused (429). Every /s/ answer carries SHARE_HEADERS and `Cache-Control:
private, no-store`, but a picture `private, max-age=3600`, so no cache between keeps it and a copied address dies with the link. The token is never logged:
`as_logged` is what the requests log writes for a path.

`robots`: /robots.txt at the public door, keeping search engines off /s/.

`admin`: the admin's JSON: POST /api/shares/make {collection, title, days} in the library the URL names (the token in
this answer alone), GET /api/shares (every link of the home), POST /api/shares/revoke {id}. ADMIN at the remote door, the
capped admin of the public door refused; this PC's own at the local door (security.THIS_PC_ONLY).
"""
import os
import re

from flask import Blueprint, Response, current_app, jsonify, request
from markupsafe import escape

from tagpup import config as tagpup_config
from tagpup.core import actor
from tagpup.core.result import Refused
from tagpup.services import photos, share_links
from tagpup.web import auth, libraries, responses, state

public = Blueprint("share_links", __name__)
robots = Blueprint("robots", __name__)
admin = Blueprint("share_admin", __name__)

#: The path every public link is under.
PREFIX = "/s/"
#: Every /s/ answer: kept out of search engines and image search, and no address sent on from it.
SHARE_HEADERS = (("X-Robots-Tag", "noindex, nofollow, noimageindex"), ("Referrer-Policy", "no-referrer"))
#: How long a browser may keep a link's picture: only the browser (responses.KEPT_BY_THE_BROWSER).
PICTURE_SECONDS = 3600
ROBOTS = "User-agent: *\nDisallow: /s/\n"
#: The viewer page's folder beside the apps' pages, and its own files, each served at /s/<name>.
PAGE = "share"
PAGE_FILES = {"share.js": libraries.SCRIPT_TYPE, "share.css": libraries.STYLE_TYPE}
#: What the page holds where this site's address goes: an Open Graph image is an absolute address.
ORIGIN = "{{origin}}"
#: What a refusal under /s/ says, by its status: nothing of the link, the photo or the library.
SAID = {404: share_links.NO_SUCH, 410: share_links.ENDED, 429: share_links.TOO_MANY, 503: photos.PUBLIC_PICTURE_AWAY}
#: What a link's request may raise: answered by _refusal.
_REFUSED = (share_links.TooMany, share_links.Ended) + responses.ANSWERED

_TOKEN_IN_PATH = re.compile(r"^(/s/)[^/?]*")


def as_logged(path):
    """`path` as the requests log may write it: a link's token replaced by <hidden>, and its query left off."""
    if not path.startswith(PREFIX):
        return path
    return _TOKEN_IN_PATH.sub(r"\1<hidden>", path.split("?", 1)[0])


def _address():
    """The asker's address as the sign-in limits read it (auth.client_address), else the socket's."""
    return auth.client_address(request.environ) or request.remote_addr


def _plain(status, sentence):
    return Response(sentence, status=status, mimetype="text/plain")


def _refusal(why):
    """The plain answer to what a link's request raised: its status's sentence (SAID); a 503 asked again in a moment."""
    status = 429 if isinstance(why, share_links.TooMany) else 410 if isinstance(why, share_links.Ended) else \
        responses.status_of(why)
    reply = _plain(status, SAID[status])
    if status == 503:
        reply.headers["Retry-After"] = str(responses.RETRY_AFTER_SECONDS)
    return reply


def _link(token):
    """(the live Link, None) or (None, the answer refusing it)."""
    try:
        return share_links.lookup(tagpup_config.data_dir(), token, _address()), None
    except _REFUSED as why:
        return None, _refusal(why)


@public.after_app_request
def _dressed(response):
    """Every answer under /s/, a refusal or a 404 of Flask's own as much as a picture, carries SHARE_HEADERS, and is kept
    by nothing unless it says otherwise (a picture)."""
    if request.path.startswith(PREFIX):
        for name, value in SHARE_HEADERS:
            response.headers[name] = value
        response.headers.setdefault("Cache-Control", responses.KEPT_BY_NOTHING)
    return response


def _page_file(name):
    with open(os.path.join(os.path.dirname(current_app.config["PAGES"]), PAGE, name), "rb") as handle:
        return handle.read()


@public.get("/s/<token>")
def shared(token):
    """The viewer page, the same for every link: 200 for a live one, 410 for one that ended (the page says so); a token
    no link has is the plain 404."""
    _found, refusal = _link(token)
    if refusal is not None and refusal.status_code != 410:
        return refusal
    page = _page_file("index.html").decode("utf-8").replace(ORIGIN, str(escape(request.host_url.rstrip("/"))))
    return Response(page, status=200 if refusal is None else 410, content_type=libraries.HTML_TYPE,
                    headers=libraries.NO_CACHE)


@public.get("/s/share.js")
@public.get("/s/share.css")
def shared_page_file():
    """The viewer page's own script and stylesheet."""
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
        return _refusal(why)
    return jsonify(dict(told, success=True))


def _picture(token, n, small):
    link, refusal = _link(token)
    if refusal is not None:
        return refusal
    try:
        data = share_links.picture(tagpup_config.data_dir(), link, n, _address(), small)
    except _REFUSED as why:   # 404 gone, withheld or out of the collection; 429 too fast; 503 its share asleep
        return _refusal(why)
    return responses.image(data, "image/jpeg", PICTURE_SECONDS)


@public.get("/s/<token>/i/<int:n>")
def shared_picture(token, n):
    """Item `n`'s picture: a JPEG at most 2,048 px, nothing of its file."""
    return _picture(token, n, False)


@public.get("/s/<token>/t/<int:n>")
def shared_grid_picture(token, n):
    """Item `n`'s picture for the grid: at most images.PUBLIC_GRID_SIDE, made as the viewer's is."""
    return _picture(token, n, True)


@public.get("/s/")
@public.get("/s/<path:rest>")
def shared_nothing(rest=""):
    """Anything else under /s/: 404, as an unknown link is, never the sign-in page."""
    return _plain(404, share_links.NO_SUCH)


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
        raise Refused(share_links.NO_SUCH)
    return body


@admin.post("/api/shares/make")
def share_make():
    def made():
        body = _body()
        return share_links.make(state.require(), actor.login(), body.get("collection"), body.get("title", ""),
                                body.get("days", share_links.DEFAULT_DAYS))
    return _answered(made)


@admin.get("/api/shares")
def shares_listed():
    return _answered(lambda: share_links.listed(tagpup_config.data_dir()))


@admin.post("/api/shares/revoke")
def share_revoke():
    def revoked():
        body = _body()
        return share_links.revoke(tagpup_config.data_dir(), body.get("id"))
    return _answered(revoked)
