"""Albums (docs/plans/albums.md; tagpup.services.albums): a collection its owner publishes, seen by family on the Albums
page, each route the asker's by `actor.login()` in the library the URL names. Who may see or change an album is the
service's one check (albums._may): an album the asker may not see is 404, the body of one not there.

GET /api/albums (the shelves, More albums and the asker's drafts), GET /api/albums/one?id= (one album open: its photos
by day, people, its settings): VIEW at the remote door, a viewer withheld what the views withhold (state.withheld). POST
publish {id, ...changes}, edit {id, ...changes} (Save draft), unpublish {id}, shelves {op, shelf, name, order}: the
admin's (decision A-1), the album's owner's in the service. Whether the asker is the admin is the session's (`_admin`),
handed to the service: the door and the service ask one thing. An album published unlisted or with a passcode (its
`passcode` in the body) has a live link (docs/plans/albums.md, cut 4), whose address /one gives its owner, the admin, as
the Share sheet's (share_routes.addressed: the public door's). GET /api/albums/download?id= (Download): a ZIP of the
originals the asker may see, streamed as it is made, one at a time a person (albums.download). GET
/api/albums/suggest?id= (Picked for you, the editor's Change and Pick again): the admin's, the album's photos best first
for its cover and for its header in one answer (albums.suggested), the prompt's vector made after the first answer, on a
thread of its own, by the process's runtime.
"""
import os
import time
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request

from tagpup.core import actor
from tagpup.core.result import Refused
from tagpup.services import albums
from tagpup.web import auth, responses, security, share_routes, state

routes = Blueprint("albums", __name__)


def _answered(work):
    try:
        return jsonify(dict(work(), success=True))
    except responses.ANSWERED as why:
        return responses.of(why)


def _body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise Refused(albums.ONE_THING)
    return body


def _admin():
    """May this request's session act as the admin in the library the URL names: what the door's ADMIN row asks
    (auth.NEEDS, auth.may), /api/me's `can`. This PC at the local door; at a remote door the person signed in, never an
    admin capped at the public door (auth.Door)."""
    if security.door() == security.LOCAL_DOOR:
        return True
    who = auth.person()
    return who is not None and auth.ADMIN in auth.may(who.role_in(os.path.basename(state.require().path)))


def _id(value):
    """An album id as asked: digits read as a number (the service bounds it), anything else as given."""
    return int(value) if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) < 30 else value


def _changes(body):
    """The album changes the body names, each only when it is there."""
    asked = {"title": body.get("title"), "description": body.get("description"), "cover": body.get("cover"),
             "header": body.get("header"), "header_y": body.get("header_y"), "header_style": body.get("header_style"),
             "visibility": body.get("visibility"), "slideshow": body.get("slideshow"), "people": body.get("people"),
             "download": body.get("download"), "shelves": body.get("shelves"), "passcode": body.get("passcode")}
    return {name: value for name, value in asked.items() if name in body}


@routes.get("/api/albums")
def albums_listed():
    return _answered(lambda: albums.listed(state.require(), actor.login(), withheld=state.withheld(), admin=_admin()))


@routes.get("/api/albums/one")
def album_opened():
    def opened():
        reply = albums.opened(state.require(), actor.login(), _id(request.args.get("id")), withheld=state.withheld(),
                              admin=_admin())
        if reply.get("link"):
            reply["link"] = share_routes.addressed(reply["link"])
        return reply
    return _answered(opened)


@routes.post("/api/albums/publish")
def album_publish():
    return _answered(lambda: albums.publish(state.require(), actor.login(), _id(_body().get("id")), _changes(_body()),
                                            withheld=state.withheld(), admin=_admin()))


@routes.post("/api/albums/edit")
def album_edit():
    return _answered(lambda: albums.edit(state.require(), actor.login(), _id(_body().get("id")), _changes(_body()),
                                         withheld=state.withheld(), admin=_admin()))


@routes.post("/api/albums/unpublish")
def album_unpublish():
    return _answered(lambda: albums.unpublish(state.require(), actor.login(), _id(_body().get("id")), admin=_admin()))


@routes.post("/api/albums/shelves")
def album_shelves():
    return _answered(lambda: albums.shelves(state.require(), actor.login(), _body().get("op"), _id(_body().get("shelf")),
                                            _body().get("name"), _body().get("order"), admin=_admin()))


def _prompt(library):
    """What makes Picked for you's prompt vector (albums.suggest, on its own thread after the answer): Suggest's model
    through the process's runtime (tagpup.runtime.Runtime.text_vector), its wait for the graphics card cut at
    albums.PROMPT_WAIT."""
    runtime = state.runtime()

    def made(text):
        deadline = time.monotonic() + albums.PROMPT_WAIT
        return runtime.text_vector(library, text, "Picked for you in %s" % library.name,
                                   cancelled=lambda: time.monotonic() > deadline)
    return made


@routes.get("/api/albums/suggest")
def album_suggest():
    library = state.require()
    return _answered(lambda: albums.suggested(library, actor.login(), _id(request.args.get("id")), admin=_admin(),
                                              prompt=_prompt(library)))


@routes.get("/api/albums/download")
def album_download():
    """The album's ZIP as an attachment, sent as it is made (albums.download): 404 as /api/albums/one, 400 with a
    sentence while another download of the asker's is being sent. Kept by nothing: the album is live."""
    try:
        made = albums.download(state.require(), actor.login(), _id(request.args.get("id")), withheld=state.withheld())
    except responses.ANSWERED as why:
        return responses.of(why)
    plain = made.name.encode("ascii", "ignore").decode() or "Album.zip"
    return Response(made, mimetype="application/zip", direct_passthrough=True, headers={
        "Content-Disposition": "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (plain, quote(made.name)),
        "Cache-Control": "no-store"})
