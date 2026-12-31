"""How a route answers: JSON, a JSON error, an image, or a photo's own bytes.

The old handlers had send_json, send_json_error and send_error each, and the two
apps' photo route differed in two settings; scripts/localserver.py held the one copy
of the photo route for both. The shapes are kept exactly: the pages read them.
"""
import contextlib
import functools
import logging
import secrets

from flask import Response, abort, jsonify, make_response
from werkzeug.exceptions import ServiceUnavailable
from werkzeug.datastructures import Range

from tagpup.core import paths
from tagpup.core.result import SignInAgain
from tagpup.core.result import (
    CHANGED_ON_DISK, CONFIRM, CONFLICT, NOT_APPLIED, REFUSED, SHARE_AWAY, Conflict, NotFound, Refused, Unavailable)
from tagpup.services import photos as photo_actions
from tagpup.web import bytes_served

#: Why a file is not served by its path to a request that is not this PC's own browser (#4293); the one sentence is
#: tagpup.web.security's, which says who that is (own_browser).
BY_ID_ONLY = "From outside this PC's own browser a photo is asked for by its id, not its path"

NAME_A_PASSKEY = "Say which passkey: its \"id\", as the list gave it."

logger = logging.getLogger(__name__)


def is_row_id(value):
    """Whether `value`, as a body sent it, can be a row's id: an int, not a bool, one SQLite holds."""
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2 ** 63


#: What a person at a remote door is told of a failure (told): one fixed sentence and a short reference to the log line
#: that holds what failed, so the owner finds the line the person quotes. At this PC's own door the detail itself.
WENT_WRONG = "Something went wrong (ref %s)"


def _at_home():
    from tagpup.web import security   # here, not at the top: security imports this module
    return security.door() == security.LOCAL_DOOR


def told(detail):
    """What the person who made the request is told of a failure whose own text is `detail` (an exception, or a sentence
    built from one or from a path): at this PC's door the text itself, as ever; at a remote door WENT_WRONG, the text
    going to the server's log under its reference. The one place: error and photo answer a failure (a 5xx but 503)
    through it (_for_the_door), and a route that would say an exception's text in a 4xx, a 503 or a 200 says it through
    it. The line is a warning: what failed is logged at ERROR where it failed (Flask, a route's own log), and a
    reference asked for again and again (a page polling a library that cannot be read) is no new failure."""
    text = str(detail)
    if _at_home():
        return text
    ref = secrets.token_hex(2)
    logger.warning("ref %s, told a remote person: %s", ref, text)
    return WENT_WRONG % ref


def _for_the_door(status, message):
    """`message` as a reply of `status` says it: a failure of the server (5xx) through told; a 503, try again in a moment,
    is a sentence the code wrote for the person (a share away, busy, sign-in unavailable: ANSWERS), said as written and
    logged nowhere, but at a remote door naming no network share (photos.share_unnamed); anything else as it is (a
    refusal's sentence is the service's own, written for the person)."""
    if status == 503:
        return message if _at_home() else photo_actions.share_unnamed(message)
    return told(message) if status >= 500 else message


def error(status, message, **extra):
    """The JSON error every page reads: {"success": false, "error": message}, with
    `status`. The Faces page reads `data.success` on every reply, refusals included,
    and the others treat the key missing as false; one shape, so none has to know.
    `extra` goes in beside them (a bulk write's `written`). At a remote door a failure (a
    5xx but 503) says WENT_WRONG and its reference, the message going to the log (told); a
    503 says its sentence, naming no share (_for_the_door)."""
    return jsonify({"success": False, "error": _for_the_door(status, message), **extra}), status


#: How a refused Result is answered, by its kind (Result.refused_kind): (status, what the reply says beside the error).
#: 409 when the file is no longer the one the page built its record from, `changed_on_disk` telling the page to read it
#: again; 503 when a folder's network share did not answer (try again later); CONFLICT 409, something under way or
#: changed since the page looked (a run of the library while a root is changed); REFUSED, the request is not one that
#: is made, 400; NOT_APPLIED, an undo of a change not applied any more, 400 saying `not_applied` (the page drops its Undo);
#: CONFIRM, a way in asked of a session past its 10 minutes, 409 saying `confirm` and the `ways` (the Result's details)
#: the person may confirm by, so the page asks in place: never 401 (the pages' sign-out) nor `sign_in_again` (a
#: connected account's).
STATUS = {REFUSED: (400, {}), CHANGED_ON_DISK: (409, {"changed_on_disk": True}), SHARE_AWAY: (503, {}),
          CONFLICT: (409, {}), NOT_APPLIED: (400, {"not_applied": True}), CONFIRM: (409, {"confirm": True})}

#: What a service raises that a route answers with the exception's own sentence (tagpup.core.result; a root this machine
#: does not place, tagpup.core.paths), and how: (status, what the reply says beside the error). NotFound 404; Conflict 409
#: (too many batches wait ahead, a face that cannot be named as things stand, a video being deleted); Refused as a
#: refused Result is (STATUS, 400); a root not placed 409 with `roots_problem`, which raises the pages' banner
#: (web/common/api.js); Unavailable as a share away is, 503, with Retry-After; a connected account to sign in again
#: 409 with `sign_in_again`, never 401 (the pages' own sign-out). The one mapping (of): a route catches
#: ANSWERED and answers of(it); anything else it raised is its own 500 with a sentence, never swallowed here.
class NotYours(Exception):
    """Raised by a route for a request it does not answer to whoever made it (a file by its path, asked by anything
    but this PC's own browser, #4293): a 403 with its sentence."""


ANSWERS = ((NotFound, (404, {})), (Conflict, (409, {})), (Refused, STATUS[REFUSED]),
           (paths.RootsError, (409, {"roots_problem": True})), (Unavailable, STATUS[SHARE_AWAY]),
           (NotYours, (403, {})), (SignInAgain, (409, {"sign_in_again": True})))
ANSWERED = tuple(kind for kind, _answer in ANSWERS)

#: Seconds a 503 tells the page to wait before it asks again (Retry-After): a file that cannot be reached just now
#: (unavailable), and a server or a library being brought up to date (tagpup.web.lifecycle, tagpup.web.libraries).
RETRY_AFTER_SECONDS = 2


def _answer(why):
    """(status, what the reply says beside the error) for `why`, one of ANSWERED: its one row of ANSWERS (no exception is
    two kinds of them; one that is none fails here, loudly)."""
    (answer,) = [answer for kind, answer in ANSWERS if isinstance(why, kind)]
    return answer


def status_of(why):
    """The status `why`, one of ANSWERED, is answered with (ANSWERS), for a route that says its own sentence."""
    return _answer(why)[0]


def of(why, **extra):
    """The JSON error for what a service raised, `why`, one of ANSWERED (ANSWERS): its own sentence, never a traceback.
    An Unavailable carries Retry-After: the page asks again in a moment. `extra` goes in beside (a job already working,
    `job`). From inside a helper that cannot return a reply: abort_with."""
    status, said = _answer(why)
    reply = error(status, str(why), **said, **extra)
    if isinstance(why, Unavailable):
        reply[0].headers["Retry-After"] = str(RETRY_AFTER_SECONDS)
    return reply


def abort_with(why):
    """End the request with of(why), from wherever it was caught, helpers included."""
    abort(make_response(of(why)))


def refused(result, **extra):
    """A refused Result's JSON error, as its kind is answered (STATUS); a CONFIRM carries its `ways`."""
    status, said = STATUS[result.refused_kind]
    if result.refused_kind == CONFIRM:
        said = dict(said, ways=result.details["ways"])
    return error(status, result.refused, **said, **extra)


def folder_refused(folder):
    """None when `folder`, as a request sent it, is a folder now; else the reply that refuses it: 503 with the share's
    sentence when its network share did not answer, 400 when it is not there (tagpup.services.photos.folder_refusal).
    The one check of the routes that act on a folder."""
    refusal = photo_actions.folder_refusal(folder)
    return refused(refusal) if refusal else None


def file_refused(path):
    """None when there is a file at `path`, as a request sent it; else the reply that refuses it: 503 with the share's
    sentence when its network share did not answer (a file not known to be gone, #3068), 400 when it is not there
    (tagpup.services.photos.file_refusal). The one check of the routes that act on one photo."""
    refusal = photo_actions.file_refusal(path)
    return refused(refusal) if refusal else None


#: How a photo's or a video's bytes may be kept: by the browser that asked, for so many seconds, and by no cache between
#: (a proxy or a tunnel's edge would hand its copy of a photo to the next person who asks; #4293).
KEPT_BY_THE_BROWSER = "private, max-age=%d"
#: How an image kept by nothing is sent: a reply saying nothing of it may be kept by the browser on its own heuristics,
#: or by a proxy at the remote door (a face's crop, the Faces page's stored pixels).
KEPT_BY_NOTHING = "private, no-store"


def image(content, content_type, cache_seconds=None):
    """An image's bytes. `cache_seconds` lets the browser keep it that long, and only the browser (KEPT_BY_THE_BROWSER);
    without it nothing keeps it (KEPT_BY_NOTHING)."""
    response = Response(content, mimetype=content_type)
    response.headers["Cache-Control"] = KEPT_BY_THE_BROWSER % cache_seconds if cache_seconds else KEPT_BY_NOTHING
    return response


#: What a request that names no range is answered as: its first span, as a browser's first ask (`bytes=0-`) is.
FROM_THE_START = Range("bytes", [(0, None)])


def ranged(asked, size, content_type, send, span):
    """The answer to a request for a file's bytes a range at a time (a video's, /api/video-file). `asked` is the
    request's Range as werkzeug reads it (request.range: None for none, and for one that does not parse); `size` the
    file's; `send(start, length)` gives the bytes, a piece at a time, streamed as they come.

    Never the whole file in one answer: no range is FROM_THE_START (a page's <video> always sends one; an answer of a
    whole film would hold one of the server's threads until the client had read it). A range that cannot be answered
    -- several, one starting past the end, a suffix longer than the file, any range of a file of no bytes -- 416 with
    `Content-Range: bytes */size`. Else 206 with the bytes from its start, at most `span` of them: a browser playing a
    video asks again from where an answer ended."""
    found = (FROM_THE_START if asked is None else asked).range_for_length(size)
    if found is None:
        refused = Response(b"", status=416)
        refused.headers["Content-Range"] = "bytes */%d" % size
        refused.headers["Accept-Ranges"] = "bytes"
        return refused
    start, stop = found
    stop = min(stop, start + span)
    reply = Response(send(start, stop - start), status=206, mimetype=content_type, direct_passthrough=True)
    reply.headers["Content-Range"] = "bytes %d-%d/%d" % (start, stop - 1, size)
    reply.headers["Content-Length"] = str(stop - start)
    reply.headers["Accept-Ranges"] = "bytes"
    return reply


def decoding():
    """The turn the request decodes a photo's copy or reads a clip's header on (photos.decoding): at a remote door its
    address's and its person's (auth.door_here, auth.person: the routes that decode need a person signed in); at this
    PC's door none to wait for, its pages bounded by their own server's threads (tagpup.web.app, by_port)."""
    turn = bound_decoding()
    return contextlib.nullcontext() if turn is None else turn()


def bound_decoding(person=None):
    """decoding's turn bound to this request's door now, to be taken later, outside the request too (a ZIP's stream):
    photos.decoding awaiting only what it makes, for `person` (None: who is signed in); None at this PC's door."""
    if _at_home():
        return None
    from tagpup.web import auth   # here, not at the top: auth imports this module
    return functools.partial(photo_actions.decoding, auth.door_here(), auth.person().id if person is None else person)


#: What /api/photo-file answers a request naming its photo by neither or both of `id` and `path`.
ONE_OF_ID_OR_PATH = "Name the photo by its 'id' or by its 'path': one of the two."


def photo(wanted_id, wanted_path, size, upright, cache_seconds=None, *, library_of, own_browser, withheld=None):
    """GET /api/photo-file?id=<photo id>|path=<photo>[&size=<pixels>]: a photo for an <img>, or a
    smaller copy of it (tagpup.services.photos.page_copy) at one of the sizes the pages ask (photos.page_size; any
    other size, a number or not, 400). `wanted_id`, `wanted_path` and `size` are
    the request's `id`, `path` and `size`, or None. The photo
    is named by exactly one of `id`, a photo row of the library `library_of()` gives
    (tagpup.services.photos.photo_path), and `path`, any image this PC opens: a photo of a folder no
    library holds (Just look), served only when `own_browser` (tagpup.web.security.own_browser), and
    refused 403 otherwise (#4293). An id a viewer is not shown (`withheld`, tagpup.web.state.withheld) is a 404 as an id
    of no photo. Errors go out as plain error pages.

    The pages differ in `upright` and `cache_seconds`. A copy is turned upright and the
    browser keeps it for a day: the pages put the file's mtime in the URL, so a rotated
    photo is asked for again. The Faces page draws face boxes over its photos in the
    stored pixels' coordinates (docs/findings.md, #1), so it asks for them as stored
    (`stored=1`), and keeps nothing.

    A copy is made on the request's turn to decode (decoding): past the wait, 503 with Retry-After, as a share away is.
    """
    if bool(wanted_id) == bool(wanted_path):
        abort(400, description=ONE_OF_ID_OR_PATH)
    if wanted_path and not own_browser:
        abort(403, description=BY_ID_ONLY)
    photo_path = wanted_path   # as Flask decoded it, once (docs/findings.md, #32)
    try:
        max_size = photo_actions.page_size(size)
        if wanted_id:
            try:
                photo_id = int(wanted_id)
            except ValueError:
                raise Refused("The photo's id must be a number.") from None
            photo_path = photo_actions.photo_path(library_of(), photo_id, withheld)
        with decoding() if max_size else contextlib.nullcontext():
            content, content_type, whole = photo_actions.page_copy(photo_path, max_size, upright)
    except ANSWERED as why:
        status = _answer(why)[0]
        said = _for_the_door(status, str(why))
        if isinstance(why, Unavailable):   # try again in a moment, as of() says it
            raise ServiceUnavailable(description=said, retry_after=RETRY_AFTER_SECONDS) from None
        abort(status, description=said)   # a plain error page, as ANSWERS has its status
    except Exception as e:
        logger.error("Error serving %s: %s", photo_path, e)
        abort(500, description="Error serving file: %s" % e)
    return bytes_served.sent(image(content, content_type, cache_seconds), whole)
