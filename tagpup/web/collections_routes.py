"""A person's collections (docs/plans/collections.md; tagpup.services.collections): each route the asker's own, by
`owner = actor.login()` -- the person signed in at the remote door, the home's admin at this PC (tagpup.web.auth.acting) --
in the library the URL names. Another person's collection id is 404, the same body as one that is not there. With no one
to keep them for (this PC with no admin account) a route refuses with a sentence (services.collections.NO_ONE).

GET /api/collections (each counted, with its cover; `photos=1,2,3`, or `photos=` for none: the panel's light read,
names and how many of those each keeps, nothing counted), GET /api/collections/photos?id= (a collection open:
its ids, as the grid pages them through /api/library/cards, oldest first or `order=taken-desc` newest first, the people
and tags on them with `cloud=1` (its cloud), and with `among` (a cloud item's source, JSON) the ids of those holding it, and `link`, its live public link's options and how many
photos Update link would add, share_links.of_collection, or null: null too for anyone but this PC and an admin signed
in who is not capped at the public door, auth.shares_publicly, and to them `link_lifetimes`, the lifetimes a link may
be given and its default, share_links.lifetimes, the admin's too); POST create {name}, rename {id, name}, delete {id}, add and
remove {id, photos: [ids]}, add {id, folder} and remove {id, item}: a folder item named as the collection holds it, not a
path the door vets (taking one's own item out reads no disk). VIEW at the remote door (tagpup.web.auth.NEEDS): a viewer
keeps collections too, and is not shown in them what the views withhold from them (tagpup.web.state.withheld).

Shared collections (docs/plans/shared-collections.md): GET /api/collections/members?id= (who the asker's own collection
is shared with, and the family accounts it may be shared with, each by account id and name, never a login) and POST
/api/collections/members {id, person: an account id, role: "view" | "add" | null} (null takes them off), the owner's alone; who may do what with a collection is the service's
one check (collections._may), so every route above answers a member as their role allows. A member's opened reply has
no `link`: public links are the owner's.

A person's Favorites (docs/plans/favorites.md): GET /api/collections/favorites?ids= (which of those photos are hearted,
up to /api/library/cards' cap) and POST /api/collections/favorite {ids, on} (hearted or not, their Favorites made by the
first heart), each the asker's own as every collection is.

GET /api/collections/shared is no asker's: what everyone shares, for Admin's Sharing, the admin's alone and the home's,
whatever library the URL names: names and counts, never a photo.
"""
from flask import Blueprint, jsonify, request

from tagpup import config
from tagpup.core import actor
from tagpup.core.result import Refused
from tagpup.services import albums, collections, library_view, link_tokens, share_links
from tagpup.web import auth, responses, state

routes = Blueprint("collections", __name__)


def _answered(work):
    try:
        return jsonify(dict(work(), success=True))
    except responses.ANSWERED as why:
        return responses.of(why)


def _body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise Refused(collections.ONE_THING)
    return body


def _id(value):
    """A collection id as asked: digits read as a number (the service bounds it), anything else as given."""
    return int(value) if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) < 30 else value


@routes.get("/api/collections")
def collections_listed():
    """The asker's collections in this library, each with its count and cover; or, `photos` given, which hold those."""
    def listed():
        asked = request.args.get("photos")
        holding = None if asked is None else library_view.read_ids(asked) if asked.strip() else []
        return collections.listed(state.require(), actor.login(), holding, withheld=state.withheld())
    return _answered(listed)


@routes.get("/api/collections/photos")
def collection_photos():
    """One collection open: its photos' ids in the views' order, its photo items and its folders, its live public
    link (null for none): counted from the ids just resolved, not resolved again; the limits on a link the asker
    makes (null for none); and, to whoever may share publicly, the lifetimes a link may be given and its default."""
    def opened():
        library, owner = state.require(), actor.login()
        reply = collections.opened(library, owner, _id(request.args.get("id")), withheld=state.withheld(),
                                   order=request.args.get("order"), among=request.args.get("among"),
                                   cloud=request.args.get("cloud") == "1")
        shares = auth.shares_publicly()
        link = share_links.of_collection(library, owner, reply["id"], reply["ids"]) if shares else None
        return dict(reply, link=link, link_limits=link_tokens.limits(library.folder) if shares else None,
                    link_lifetimes=share_links.lifetimes(library.folder) if shares else None)
    return _answered(opened)


@routes.get("/api/collections/favorites")
def collection_favorites():
    """Which of `ids` the asker's Favorites holds."""
    def hearted():
        library, asked = state.require(), library_view.read_ids(request.args.get("ids"))
        found = collections.hearted(library, actor.login(), asked, withheld=state.withheld())
        return {"hearted": [photo_id for photo_id in asked if photo_id in found]}
    return _answered(hearted)


@routes.post("/api/collections/favorite")
def collection_favorite():
    """`ids` hearted (`on` true) or not: the server's count and which of them are hearted now."""
    return _answered(lambda: collections.favorite(state.require(), actor.login(), _body().get("ids"), _body().get("on"),
                                                  withheld=state.withheld()))


@routes.get("/api/collections/members")
def collection_members():
    """Who the asker's own collection is shared with, and who it may be shared with."""
    return _answered(lambda: collections.members(state.require(), actor.login(), _id(request.args.get("id"))))


@routes.get("/api/collections/shared")
def collections_shared():
    """Every collection shared with someone, and every published album, of the whole home."""
    return _answered(lambda: dict(collections.shared_by_everyone(config.data_dir()),
                                  albums=albums.published_by_everyone(config.data_dir())))


@routes.post("/api/collections/members")
def collection_member():
    """An account made a member of the asker's own collection, with a role, or taken off (role null)."""
    return _answered(lambda: collections.set_member(state.require(), actor.login(), _id(_body().get("id")),
                                                    _body().get("person"), _body().get("role")))


@routes.post("/api/collections/create")
def collection_create():
    return _answered(lambda: collections.create(state.require(), actor.login(), _body().get("name")))


@routes.post("/api/collections/rename")
def collection_rename():
    return _answered(lambda: collections.rename(state.require(), actor.login(), _id(_body().get("id")), _body().get("name")))


@routes.post("/api/collections/delete")
def collection_delete():
    return _answered(lambda: collections.delete(state.require(), actor.login(), _id(_body().get("id"))))


@routes.post("/api/collections/add")
def collection_add():
    return _answered(lambda: collections.add(state.require(), actor.login(), _id(_body().get("id")), _body().get("photos"),
                                             _body().get("folder"), withheld=state.withheld()))


@routes.post("/api/collections/remove")
def collection_remove():
    return _answered(lambda: collections.remove(state.require(), actor.login(), _id(_body().get("id")),
                                                _body().get("photos"), _body().get("item"), withheld=state.withheld()))
