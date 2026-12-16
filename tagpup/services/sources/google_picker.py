"""Google Photos Picker as a source of an event gathering (docs/plans/event-gathering.md): the items a person picked in
one Picker session, a page at a time, and each one's download.

Google's Library API reads only what the app made (since 2025-03-31); the Picker is the one way to a person's own photos:
they pick, then the session's media items are listed (MEDIA_ITEMS, `sessionId`, a page token) and each is downloaded
from its `baseUrl` with the account's token: `=d` a photo (its Exif kept, but GPS), `=dv` a video, which Google gives
only once processed and always re-encoded: a compressed copy (`compressed`). The download links last 60 minutes from
the listing (a 403 or 404 after: `expired`).

The time taken: a picked item's `createTime` is when Google says it was taken, an instant, and is kept only where the
file holds no Date Taken of its own (tagpup.services.gather_fetch: the file's wins, read in the gathering's zone). A
"storage saver" photo is Google's re-encode of the original with its Exif, so its Date Taken is the original's to the
second; its video's QuickTime date too. Both are near matches of the original the owner or a guest sends otherwise
(gather_duplicates, within NEAR_SECONDS).

The session: the admin presses Pick from Google, a session is asked for with the connection's token (`open_session`,
tagpup.services.gatherings.picker_session) and its `pickerUri` opened in a new tab, where the person picks; Google then
marks it `mediaItemsSet`, and its listing answers. A session fetched whole is deleted at Google (`end_session`,
tagpup.services.gather_fetch), best effort: one left there runs out by itself (its `expireTime`).
"""
import http
import re
import urllib.parse

from tagpup.services import https_json

SESSIONS = "https://photospicker.googleapis.com/v1/sessions"
MEDIA_ITEMS = "https://photospicker.googleapis.com/v1/mediaItems"
PAGE = 100
#: The service, as a sentence names it.
NAME = "Google"
#: The Picker's own host: its listing is asked there with the account's token.
PICKER_HOST = "photospicker.googleapis.com"
#: The hosts of a picked item's bytes: its baseUrl's, and any it redirects to.
FILE_HOSTS = ".googleusercontent.com"
#: A listing's 400 while the person has not finished picking: Google's `error.status` then.
NOT_PICKED_YET = "FAILED_PRECONDITION"
#: The most a session's delete waits for Google, in seconds: best effort, never what holds a fetch or a press up.
END_SECONDS = 5.0


#: A Picker session's id, as Google gives one: letters, digits, - and _ alone, since it goes into an address's path (a
#: delete) and its query (a listing); at most MOST_SESSION long.
MOST_SESSION = 128
_SESSION = re.compile(r"\A[A-Za-z0-9_-]+\Z")


def is_session(value):
    """Is `value` of a Picker session id's shape?"""
    return isinstance(value, str) and len(value) <= MOST_SESSION and bool(_SESSION.match(value))


def open_session(bearer):
    """(status, answer) of asking Google for a new Picker session with the account's token `bearer` (https_json.ask:
    Unavailable when Google does not answer)."""
    return https_json.ask(SESSIONS, bearer=bearer, hosts=takes_token, body={})


def end_session(session, bearer):
    """(status, answer) of deleting the Picker session `session` at Google."""
    return https_json.ask(SESSIONS + "/" + urllib.parse.quote(session, safe=""), bearer=bearer, hosts=takes_token,
                          method=http.HTTPMethod.DELETE, timeout=END_SECONDS)


def session_of(answer):
    """(session id, picker uri, seconds to wait between polls: its pollingConfig's pollInterval, "5s") of a new
    session's answer; None when it is not one of these (no session, no https picker address, no interval)."""
    answer = answer or {}
    session, uri = answer.get("id"), answer.get("pickerUri")
    interval = (answer.get("pollingConfig") or {}).get("pollInterval")
    if not isinstance(session, str) or not session or not isinstance(uri, str) or not uri.startswith("https://"):
        return None
    try:
        seconds = float(interval[:-1]) if interval.endswith("s") else None
    except (AttributeError, ValueError):
        seconds = None
    return None if seconds is None else (session, uri, seconds)


def page_url(session, token=None):
    query = {"sessionId": session, "pageSize": PAGE}
    if token:
        query["pageToken"] = token
    return MEDIA_ITEMS + "?" + urllib.parse.urlencode(query)


def items(answer):
    """[(remote id, file name, kind, taken instant, download url, compressed)] of a listing's answer, and its next page's
    token (None: the last)."""
    found = []
    for item in answer.get("mediaItems") or ():
        media = item.get("mediaFile") or {}
        video = item.get("type") == "VIDEO"
        if not item.get("id") or not media.get("baseUrl"):
            continue
        found.append((item["id"], media.get("filename") or item["id"], "video" if video else "photo",
                      _instant(item.get("createTime")), media["baseUrl"] + ("=dv" if video else "=d"), video))
    return found, answer.get("nextPageToken") or None


def not_picked_yet(answer):
    """Is a listing's 400 answer Google saying the person has not finished picking (NOT_PICKED_YET), rather than
    refusing the session (an unknown or expired one)?"""
    error = (answer or {}).get("error")
    return isinstance(error, dict) and error.get("status") == NOT_PICKED_YET


def takes_token(host):
    """May the account's token be sent to `host`? The Picker's and the items' own hosts only, whatever a listing names."""
    return host == PICKER_HOST or serves_files(host)


def serves_files(host):
    """Is `host` one an item's bytes are downloaded from (or redirected to)?"""
    return host.endswith(FILE_HOSTS)


def _instant(value):
    """Google's createTime ("2026-12-15T09:30:00.123Z") as the gather file keeps an instant, or None."""
    return value[:19] + "Z" if isinstance(value, str) and len(value) >= 19 else None
