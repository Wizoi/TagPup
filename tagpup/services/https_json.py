"""The one way TagPup asks a sign-in provider or a connected service over HTTPS for a JSON object: "Continue with
Google" (tagpup.web.identity.oidc) and the connected accounts (tagpup.services.connected_accounts) both ask through
`ask`, and their tests fake it here. A source of an event gathering downloads a file's bytes through `download`
(tagpup.services.gather_fetch), faked here too.

Only https is asked, and a redirect is never followed (a token or a form is sent only where the caller named, a
3xx answered as its status); an answer is read up to MOST_BYTES within a timeout; a 4xx answer's body is read too (a token
endpoint says `invalid_grant` there); a service that does not answer, is cut mid-answer or answers 5xx is Unavailable,
never a 500. What a status means is the caller's. Nothing here logs a form, a token or an answer.
"""
import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

from tagpup.core.result import Unavailable

#: The most a request may take, in seconds, unless the caller says.
TIMEOUT = 15.0
#: The most of an answer read.
MOST_BYTES = 1 << 20


class _Body:
    """An answer's bytes as `download`'s `take` reads them: the service stopping mid-answer (a short body, a reset, a
    timeout) is Unavailable, told apart from what `take` itself raises (a disk that is full)."""

    def __init__(self, reply, host):
        self._reply, self._host = reply, host

    def read(self, size=-1):
        try:
            return self._reply.read(size)
        except (OSError, http.client.HTTPException) as e:
            said = "%s stopped answering part way through a file (%s)" % (self._host, type(e).__name__)
        raise Unavailable(said)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect not followed: urllib answers its 3xx as an HTTPError, its status the caller's to read."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect())


def ask(url, form=None, bearer=None, timeout=TIMEOUT):
    """(HTTP status, the JSON object answered, or None when the answer is not one or is past MOST_BYTES): `form`
    POSTed when given, `bearer` sent as the access token when given. Unavailable when `url` is not https, or the
    service does not answer, is cut mid-answer, or answers 5xx."""
    host = urllib.parse.urlsplit(url).netloc
    if not url.startswith("https://"):
        raise Unavailable("%s is not asked: only https" % host)
    headers = {"Accept": "application/json"}
    if bearer is not None:
        headers["Authorization"] = "Bearer " + bearer
    data = urllib.parse.urlencode(form).encode("ascii") if form is not None else None
    try:
        with _OPENER.open(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as reply:
            status, body = reply.status, reply.read(MOST_BYTES + 1)
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            body = e.read(MOST_BYTES + 1) if e.fp is not None else b""
        except (OSError, http.client.HTTPException):
            body = b""
        e.close()
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:   # HTTPException: cut mid-answer
        raise Unavailable("%s did not answer (%s)" % (host, type(e).__name__)) from None
    if status >= 500:
        raise Unavailable("%s answered %d" % (host, status))
    try:
        answer = json.loads(body) if len(body) <= MOST_BYTES else None
    except ValueError:
        answer = None
    return status, answer if isinstance(answer, dict) else None


def download(url, take, bearer=None, timeout=TIMEOUT * 4):
    """GET `url` and hand the open answer, a stream of its bytes, to `take(stream)` when the service answers 200: (200,
    what `take` returned); any other status (a 4xx, a redirect not followed) is (status, None), its body unread.
    Unavailable as `ask`'s: not https, no answer, 5xx, or cut mid-answer, also while `take` reads (_Body). What `take`
    raises of its own goes on."""
    host = urllib.parse.urlsplit(url).netloc
    if not url.startswith("https://"):
        raise Unavailable("%s is not asked: only https" % host)
    headers = {} if bearer is None else {"Authorization": "Bearer " + bearer}
    taking = []   # what `take` raised: its own, never the service's not answering
    try:
        with _OPENER.open(urllib.request.Request(url, headers=headers), timeout=timeout) as reply:
            if reply.status != 200:
                return reply.status, None
            try:
                return 200, take(_Body(reply, host))
            except BaseException as e:
                taking.append(e)
                raise
    except urllib.error.HTTPError as e:
        e.close()
        if e.code >= 500:
            raise Unavailable("%s answered %d" % (host, e.code)) from None
        return e.code, None
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        if taking and taking[0] is e:
            raise
        raise Unavailable("%s did not answer (%s)" % (host, type(e).__name__)) from None
