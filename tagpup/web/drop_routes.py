"""Drop links (docs/plans/event-gathering.md, D1; tagpup.services.sources.drop).

`public`: a guest's, under the public links' path (/s/<token>/drop/...), so what keeps a public link's requests -- the
token never logged nor its query (share_routes.as_logged), every answer kept by nothing and out of search engines
(share_routes._dressed), the private door answering /s/ 404 (auth.Door), the passes' cookie (share_routes.give_pass) --
keeps a drop link's: registered where share_routes.public is (the public door and this PC's), `public` in auth.NEEDS.
Every answer is JSON, `success` beside it; a refusal `{success: false, error}`, its status the service's: 404 a token
no link has (UNKNOWN_LIMIT's count) or no such upload, 410 a link closed (or found with no passcode): past its date
a link stays open, each file it takes marked late, until the owner closes it or the gathering ends,
401 a request without the link's pass (every link has a passcode) or a wrong passcode, 429 past a limit (MOST_OPEN
uploads open a link: drop.BUSY; OPEN_A_GUEST a guest or OPEN_AN_ADDRESS an address: drop.SENDING), 400 a request that cannot be made (a guest word not given here, a file past
drop.MOST_FILE, past drop.MOST_HELD at the link: HELD_FULL, a begin with no room on the disk for every upload open:
NO_ROOM, a whole file whose first look finds no kind the library takes: NOT_TAKEN), 409 a chunk not at the upload's offset (`offset` beside
it, to go on from), 413 a chunk past drop.MOST_CHUNK, 503 a part not kept or read just now, or a chunk with no room on
the disk (NO_ROOM, its part kept): sent again.

- GET /s/<token>/drop: the guest's page (web/share/drop.html, drop.js; docs/plans/event-gathering.md, D2), the same
  for every link: 200 for a live link (past its date too), 410 for one closed (the page says it ended, as the viewer's
  does); a token no link has is the plain 404 (share_routes.plain_refusal), past the unknown tokens' limit 429.
- GET /s/<token>/drop/data: {passcode: true, closes_at, late, chunk, most_bytes, at_once}, no pass asked; `late` the
  link past its date now (its files still taken, marked late); `at_once` the most files one guest sends at once
  (drop.OPEN_A_GUEST).
- POST /s/<token>/drop/passcode {passcode}: its pass added to the browser's (share_routes.PASS_COOKIE).
- POST /s/<token>/drop/guest {name}: {guest}, the word the guest's uploads are begun with.
- POST /s/<token>/drop/upload {guest, name, size}: {upload, offset, chunk}; the name kept without unshown characters.
- POST /s/<token>/drop/chunk?upload=&offset=: the body, raw, the file's bytes at `offset` (its Content-Type ignored):
  {offset, size, done}, and `taking_in` once whole: received, its candidate late when this last chunk came past the
  link's date; then the gathering's settle is asked of the fetch job, which takes it in (the kind check, the copy and
  its SHA-256: drop.take_in_whole), dates and checks it on its thread (tagpup.jobs.gather_fetch), not this request's.
- GET /s/<token>/drop/chunk?upload=: {offset, size, done[, taking_in]}, where an upload stands.
A POST at a remote door carries X-TagPup: 1, as every page's does (auth.Door).

`admin`: the admin's JSON, at this PC's door and the private door, never the public one (not registered there; the
admin is capped there): GET /api/drop (every drop link), POST /api/drop/make {gathering, closes_at} (its passcode made
for it, given once),
/api/drop/close {gathering} (its whole uploads left to the fetch job's take-in, asked here), /api/drop/reopen
{gathering, closes_at}.
"""
from flask import Blueprint, jsonify, request

from tagpup import config as tagpup_config
from tagpup.core.result import Refused
from tagpup.jobs import gather_fetch as fetch_job
from tagpup.services import share_links
from tagpup.services.sources import drop
from tagpup.web import responses, share_routes

public = Blueprint("drop_links", __name__)
admin = Blueprint("drop_admin", __name__)

#: What a guest's request may raise, and the status of each kind the pages' JSON error does not name.
_REFUSED = (share_links.TooMany, share_links.Ended, share_links.Closed) + responses.ANSWERED
_LINK_STATUS = ((share_links.Closed, 401), (share_links.TooMany, 429), (share_links.Ended, 410))
#: The guest's page, in share_routes.PAGE's folder.
PAGE = "drop.html"
#: Said for a chunk past drop.MOST_CHUNK, before its body is read.
TOO_LARGE = drop.CHUNK


def _refusal(why):
    for kind, status in _LINK_STATUS:
        if isinstance(why, kind):
            return responses.error(status, str(why))
    return responses.of(why)


def _answered(work):
    try:
        return jsonify(dict(work(), success=True))
    except drop.Behind as why:   # a chunk not at the upload's offset: the offset to go on from beside its 409
        return responses.of(why, offset=why.offset)
    except _REFUSED as why:
        return _refusal(why)


def _data_folder():
    return tagpup_config.data_dir()


def _link(token, unlocked=True):
    """The live DropLink `token` opens; with `unlocked`, a passcode link only to a browser holding its pass."""
    link = drop.lookup(_data_folder(), token, share_routes.asker())
    if unlocked:
        share_links.let_in(_data_folder(), link, share_routes.held_passes())
    return link


def _body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


@public.get("/s/<token>/drop")
def drop_page(token):
    """The guest's page: 200 for a live link (past its date too), 410 for one closed (the page, asking its data, says the
    link ended: ask for a new one), as share_routes.shared answers the viewer's."""
    try:
        _link(token, unlocked=False)
    except share_links.Ended:
        return share_routes.page(PAGE, 410)
    except _REFUSED as why:
        return share_routes.plain_refusal(why)
    return share_routes.page(PAGE)


@public.get("/s/<token>/drop/data")
def drop_data(token):
    """What the guest's page is told: whether a passcode is asked, when the link closes, how files are sent."""
    return _answered(lambda: drop.about(_link(token, unlocked=False)))


@public.post("/s/<token>/drop/passcode")
def drop_passcode(token):
    """The link's passcode: right, its pass is added to the browser's; wrong 401, past the tries 429."""
    try:
        link = _link(token, unlocked=False)
        given = share_links.unlock(_data_folder(), link, _body().get("passcode"), share_routes.asker())
    except _REFUSED as why:
        return _refusal(why)
    return share_routes.give_pass(jsonify({"success": True}), given)


@public.post("/s/<token>/drop/guest")
def drop_guest(token):
    """A guest gives their name: {guest}."""
    def welcomed():
        link = _link(token)
        return drop.welcome(_data_folder(), link, token, _body().get("name"), share_routes.asker())
    return _answered(welcomed)


@public.post("/s/<token>/drop/upload")
def drop_upload(token):
    """A file begun: {upload, offset, chunk}."""
    def begun():
        link = _link(token)
        body = _body()
        return drop.begin(_data_folder(), link, token, body.get("guest"), body.get("name"), body.get("size"),
                          share_routes.asker())
    return _answered(begun)


def _offset():
    asked = request.args.get("offset", "")
    if not (asked.isascii() and asked.isdigit() and len(asked) <= 12):
        raise Refused(drop.BEHIND)
    return int(asked)


@public.post("/s/<token>/drop/chunk")
def drop_chunk(token):
    """The upload's bytes at `offset`, the body raw, read only once the link, its pass and the offset's shape are
    good: {offset, size, done[, taking_in]}. A body whose length says more than drop.MOST_CHUNK is 413, unread; one sent with
    no length is read to one byte past it, and refused by the service when longer."""
    if (request.content_length or 0) > drop.MOST_CHUNK:
        return responses.error(413, TOO_LARGE)

    def received():
        link = _link(token)
        offset = _offset()
        data = request.stream.read(drop.MOST_CHUNK + 1)
        told = drop.receive(_data_folder(), link, request.args.get("upload"), offset, data, share_routes.asker())
        if told["done"]:
            fetch_job.FETCHER.settle(_data_folder(), link.gathering_id)
        return told
    return _answered(received)


@public.get("/s/<token>/drop/chunk")
def drop_progress(token):
    """Where an upload stands: {offset, size, done}."""
    return _answered(lambda: drop.progress(_data_folder(), _link(token), request.args.get("upload")))


@admin.get("/api/drop")
def drop_links():
    return _answered(lambda: drop.listed(_data_folder()))


@admin.post("/api/drop/make")
def drop_make():
    def made():
        body = _body()
        return share_routes.addressed(drop.make(_data_folder(), body.get("gathering"), body.get("closes_at")))
    return _answered(made)


@admin.post("/api/drop/close")
def drop_close():
    """The link closed (drop.close): {changed, removed: the uploads being sent removed, taking_in: the files its guests
    were told were sent, left to reach the review}; the gathering's settle asked of the fetch job while any wait, as a
    last chunk asks it, so a take-in that failed before is tried again."""
    def closed():
        body = _body()
        answer = drop.close(_data_folder(), body.get("gathering"))
        if answer["taking_in"]:
            fetch_job.FETCHER.settle(_data_folder(), body.get("gathering"))
        return answer
    return _answered(closed)


@admin.post("/api/drop/reopen")
def drop_reopen():
    def reopened():
        body = _body()
        return drop.reopen(_data_folder(), body.get("gathering"), body.get("closes_at"))
    return _answered(reopened)
