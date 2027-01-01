"""An iCloud shared album, by its public link, as a source of an event gathering (docs/plans/icloud-shared-album-link.md,
SA1): the owner pastes the album's link (iCloud > the album > Share > Public Website), and its Fetch brings in the
album's photos and videos taken in the gathering's window, only the new ones on each later press, with no Apple ID.

The link's token (the part after `#`) is the album's key: anyone holding it reads the album. It is taken from the one
shape Apple's page gives (`parsed`), kept only sealed (`sealed`, core/sealing: the key file, or this Windows user on this PC; under the
source cursor's `link` key, tagpup.services.gatherings.add_source), opened only to ask Apple (`opened`), and never put
in a sentence, a log line, a key or a file name: the source's place is its SHA-256 (`place_of`), an item's remote id
`<place>:<photoGuid>` (tagpup.store.gather_review.album_item, the store's SQL reading the place back from it).

Apple's album endpoints, as icloud.com/sharedalbum asks them (measured 2026-12-22, docs/plans/apple-id-source.md,
"Shared albums by a public link"): a POST of `webstream` (`{"streamCtag": ...}`) to the album's host, which the token's
first characters name (`host_of`), lists the whole album in one answer: its name, a `streamCtag`, and per item its
`photoGuid`, `dateCreated`, contributor and `derivatives` (Apple's reduced copies: photos about 2048 px, videos 720p
at most). An album kept on another host answers 330 with that host in its JSON body: asked there once (`_posted`),
only when the host is one of Apple's album hosts (`serves_api`). A POST of `webasseturls` (`{"photoGuids": up to
PER_ASK}`) gives each derivative's download address (`url_location` + `url_path`, by its checksum), on Apple's content
hosts (`serves_files`), asked with no cookie and no token; an address lasts a while (`url_expiry`), so they are asked a
page at a time just before the page's downloads (tagpup.services.gather_fetch).

Only new items: the answer's `streamCtag`, sent back, makes Apple list only what was added since (measured: an
album not changed answers 0 items and the same tag). The tag is a shortcut: what came in is skipped by its remote id
(gather_duplicates.seen) whatever Apple lists, and the tag is kept only when a run ends done having listed items, every
one in the gathering's dates, so a cut run, an answer of 0 items, or one holding an item left out by its date (dates
widened later bring it in) lists in full next time.

Which items (the owner, 2026-12-22, "Only the event's dates"): `in_window`, the one place an item is kept or left by
its date. Not measured yet: whether `dateCreated` is the time taken or the upload's; it is changed there if it is the
upload's.
"""
import base64
import datetime
import hashlib
import re
import urllib.parse
from typing import NamedTuple, Optional

from tagpup.core import sealing
from tagpup.core.result import Refused, Unavailable
from tagpup.files import containers
from tagpup.services import https_json
from tagpup.services.sources import onedrive

#: The service, as a sentence names it.
NAME = "Apple"
#: The one link shape taken (Security 4): `https://www.icloud.com/sharedalbum/#<token>`.
SCHEME, HOST, PATH = "https", "www.icloud.com", "/sharedalbum/"
#: A token: letters and digits only, before anything is sent (Security 3). The bounds are generous: Apple's tokens
#: seen are about 15 characters; the alphabet, not the length, is what keeps a path out of an address.
TOKEN = re.compile(r"[A-Za-z0-9]{10,128}")
#: Apple's base-62 digits, by which the token's first characters name its album's host (`host_of`).
_DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_ALBUM_HOST = re.compile(r"p\d{1,3}-sharedstreams\.icloud\.com")
_FILE_HOST = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.icloud-content\.com")
#: A download address's path as Apple gives it: one leading `/`, then no fragment, blank, backslash or `@`. Its query
#: (Apple's signature of the address) is kept: the host is `url_location`'s, checked, and nothing here can change it.
_FILE_PATH = re.compile(r"/(?!/)[^#\s\\@]*")
#: An item's id, as it goes into a request's body and its remote id.
_GUID = re.compile(r"[A-Za-z0-9_-]{1,100}")
#: A source's place: the token's SHA-256, hex.
PLACE = re.compile(r"[0-9a-f]{64}")
#: The video derivative that is its poster frame, a still: never the one downloaded.
POSTER = "PosterFrame"

#: The most items a listing is read for (Security 5): Apple's own cap on a shared album, so its listing never holds
#: more; an answer that did is looked at for these and keeps no tag (more listed than kept: gather_fetch._Run._album).
MOST_ITEMS = 5000
#: The most of a `webstream` answer read: 525 items are about 1 MiB (Security 5).
MOST_LISTING = 16 << 20
#: Items whose addresses one `webasseturls` asks for.
PER_ASK = 25
#: The largest download taken; an item stating more is not downloaded (Security 5).
MOST_FILE = 200 << 20
#: How long the album's name may be, as a card shows it.
MOST_NAME = 255

NOT_A_LINK = "That is not an iCloud shared-album link."
ALBUM_OFF = ("This album's link no longer opens it: its owner may have turned off Public Website. Ask them for the "
             "link again, or remove the album.")
PASTE_AGAIN = "This album's link cannot be opened on this PC: paste the album's link again."
TOO_LARGE = "This album is too large to read: Apple's listing of it is past %d MB." % (MOST_LISTING >> 20)
EMPTIED = ("The album listed 0 items: nothing new. If it should have photos, ask its owner whether it was "
           "emptied.")
NOT_ITS_HOST = "Apple named a host that is not one of its album hosts"
#: An album whose answer names none.
UNNAMED = "Shared album"


class TooLarge(Exception):
    """A download that sent more than its item stated (`capped`): counted failed, never held."""


class Item(NamedTuple):
    """An item of the album, as a fetch takes it: its `photoGuid`, `dateCreated` as an instant (None: none),
    the chosen derivative's checksum and stated size (0: not stated), and the sender Apple names (None: none)."""
    guid: str
    taken: Optional[str]
    checksum: str
    size: int
    sender: Optional[str]


class Album(NamedTuple):
    """An album's listing: its name, its `streamCtag`, the host it answered on, how many items Apple listed and the
    items kept (`in_window`, at most MOST_ITEMS looked at)."""
    name: str
    ctag: Optional[str]
    host: str
    listed: int
    items: list


def parsed(paste):
    """The token of a pasted album link: the one shape `https://www.icloud.com/sharedalbum/#<token>`, blanks around it
    let go, its token of TOKEN's alphabet naming an album host. Refused, NOT_A_LINK, for anything else: nothing is
    asked of anyone."""
    if not isinstance(paste, str):
        raise Refused(NOT_A_LINK)
    try:
        parts = urllib.parse.urlsplit(paste.strip())
    except ValueError:
        raise Refused(NOT_A_LINK) from None
    if (parts.scheme, parts.netloc, parts.path, parts.query) != (SCHEME, HOST, PATH, ""):
        raise Refused(NOT_A_LINK)
    if not TOKEN.fullmatch(parts.fragment) or host_of(parts.fragment) is None:
        raise Refused(NOT_A_LINK)
    return parts.fragment


def host_of(token):
    """The album's host Apple's page derives from the token's first characters (an `A` then one digit, else two), or
    None when that is not one of its album hosts."""
    try:
        part = (_DIGITS.index(token[1]) if token[0] == "A"
                else _DIGITS.index(token[1]) * 62 + _DIGITS.index(token[2]))
    except (IndexError, ValueError):
        return None
    host = "p%02d-sharedstreams.icloud.com" % part
    return host if serves_api(host) else None


def serves_api(host):
    """Is `host` one of Apple's album hosts, the only ones the token is sent to?"""
    return isinstance(host, str) and bool(_ALBUM_HOST.fullmatch(host))


#: The hosts the listing's requests may go to (gather_fetch's `hosts=`).
takes_token = serves_api


def serves_files(host):
    """Is `host` one of Apple's content hosts, where an item's bytes are downloaded from (or redirected to)?"""
    return isinstance(host, str) and bool(_FILE_HOST.fullmatch(host))


def place_of(token):
    """The source's place, its album key: the token's SHA-256, hex. Never the token itself."""
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def sealed(token):
    """The token as the source's cursor keeps it: sealed for an album link (sealing.ALBUM_LINK), base64. Not yet for
    its row: its readers name none. sealing.NoKey when there is no key to seal with; Unsealable when Windows refuses."""
    return base64.b64encode(sealing.seal(token.encode("ascii"), sealing.ALBUM_LINK, "")).decode("ascii")


def opened(kept):
    """The token `sealed` kept. Refused, PASTE_AGAIN, when it cannot be opened here (another key, Windows user or PC,
    or not one): nothing is asked of Apple. sealing.NoKey when there is no key to open with."""
    try:
        token = sealing.unseal(base64.b64decode(kept, validate=True), sealing.ALBUM_LINK, "").decode("ascii")
    except (sealing.Unsealable, ValueError, TypeError):
        raise Refused(PASTE_AGAIN) from None
    if not TOKEN.fullmatch(token):
        raise Refused(PASTE_AGAIN)
    return token


def gone(status):
    """Stop the source for an answer about the album, not an item: a 429 is Apple asking to wait (later); any other
    4xx is the album's link no longer opening it (Public Website turned off, or the album deleted): ALBUM_OFF, never
    "Fetch again later". A 5xx is https_json's Unavailable already."""
    if status == 429:
        raise Unavailable("%s asked TagPup to wait" % NAME)
    if 400 <= status < 500:
        raise Refused(ALBUM_OFF)


def _posted(host, token, endpoint, body, most):
    """(host, status, answer) of POSTing `body` to the album's `endpoint` on `host`, asked once more on the host a
    330 names when that is one of Apple's album hosts (one hop); Unavailable for another, or a second 330."""
    status, answer = https_json.ask("https://%s/%s/sharedstreams/%s" % (host, token, endpoint), body=body,
                                    hosts=serves_api, most_bytes=most)
    if status != 330:
        return host, status, answer
    moved = (answer or {}).get("X-Apple-MMe-Host")
    if not serves_api(moved) or moved == host:
        raise Unavailable(NOT_ITS_HOST)
    status, answer = https_json.ask("https://%s/%s/sharedstreams/%s" % (moved, token, endpoint), body=body,
                                    hosts=serves_api, most_bytes=most)
    if status == 330:
        raise Unavailable(NOT_ITS_HOST)
    return moved, status, answer


def listed(token, ctag, window):
    """The album's Album, asked with `ctag` (None: in full), its items those `in_window(window)`. Refused, ALBUM_OFF,
    when its link no longer opens it, TOO_LARGE past MOST_LISTING; Unavailable when Apple is away or asks to wait."""
    host, status, answer = _posted(host_of(token), token, "webstream", {"streamCtag": ctag}, MOST_LISTING)
    gone(status)
    if status != 200:
        raise Unavailable("%s answered %d to the album's listing" % (NAME, status))
    if answer is None:
        raise Refused(TOO_LARGE)
    photos = answer.get("photos") if isinstance(answer.get("photos"), list) else []
    items = [each for each in (_item(photo) for photo in photos[:MOST_ITEMS]) if each and in_window(each, window)]
    name = answer.get("streamName")
    name = name.strip()[:MOST_NAME] if isinstance(name, str) and name.strip() else UNNAMED
    tag = answer.get("streamCtag") if isinstance(answer.get("streamCtag"), str) else None
    return Album(name, tag, host, len(photos), items)


def in_window(item, window):
    """Is `item` one a Fetch takes: its `dateCreated` within the gathering's `window` (start, end: UTC instants)
    widened by onedrive.MARGIN, the most a zone is from UTC, either side, as a OneDrive listing by date is; or no
    `dateCreated` at all (never left out for a missing date). None for `window`: every item. The file's own Date Taken
    still wins once it is downloaded (gather_fetch.arrive). The one place an item is kept by its date."""
    if window is None or item.taken is None:
        return True
    low, high = (_shifted(window[0], -onedrive.MARGIN), _shifted(window[1], onedrive.MARGIN))
    return low <= item.taken <= high


def addresses(token, host, guids):
    """{checksum: download address} of the items `guids` (at most PER_ASK), each an `https://` address of Apple's
    content host and path as `_address` checks them; one that is not, left out. Refused/Unavailable as `listed`'s."""
    _host, status, answer = _posted(host, token, "webasseturls", {"photoGuids": list(guids)}, https_json.MOST_BYTES)
    gone(status)
    if status != 200 or answer is None:
        raise Unavailable("%s answered %d to the album's download addresses" % (NAME, status))
    found = {}
    items = answer.get("items") if isinstance(answer.get("items"), dict) else {}
    for checksum, entry in items.items():
        url = _address(entry)
        if url is not None:
            found[checksum] = url
    return found


def _address(entry):
    """The download address of a `webasseturls` entry, `https://` + its `url_location` + its `url_path`, or None when
    the location is not one of Apple's content hosts or the path not of _FILE_PATH's shape (Security 3)."""
    if not isinstance(entry, dict):
        return None
    location, path = entry.get("url_location"), entry.get("url_path")
    if not serves_files(location) or not isinstance(path, str) or not _FILE_PATH.fullmatch(path):
        return None
    return "https://" + location + path


#: Why a download's bytes are not taken: those of a kind the library does not take (head_kind's "heif"), and any other.
NOT_TAKEN_HEIF = "it is a HEIF picture (a HEIC, say): not a kind the library takes"
NOT_TAKEN_OTHER = "it is not a photo or video"


class NotTaken(Exception):
    """A download whose first bytes are of no kind the library takes (containers.ENDINGS): never held, and final: Apple
    sends the same bytes again, so the item is counted not taken, not missed. `why` is the sentence."""

    def __init__(self, why):
        super().__init__(why)
        self.why = why


def named(stream, item):
    """(`stream` again, its name, its kind) for a download: the name is the item's own id (Apple's `photoGuid`, whole)
    and the ending its first bytes say (containers.head_kind, ENDINGS), never any part of the address. Reads only the
    first containers.HEAD bytes, which the returned stream gives again before the rest. Raises NotTaken for bytes the
    library does not take (a file shorter than a head too), and whatever the stream raised."""
    head = b""
    while len(head) < containers.HEAD:
        piece = stream.read(containers.HEAD - len(head))
        if not piece:
            break
        head += piece
    found = containers.head_kind(head)
    if found not in containers.ENDINGS:
        raise NotTaken(NOT_TAKEN_HEIF if found == "heif" else NOT_TAKEN_OTHER)
    return _Headed(head, stream), item.guid + containers.ENDINGS[found][0], containers.MEDIA[found]


class _Headed:
    """A stream whose first bytes were read already, giving them again before the rest."""

    def __init__(self, head, stream):
        self._head, self._stream = head, stream

    def read(self, size=-1):
        if size < 0:
            head, self._head = self._head, b""
            return head + self._stream.read(-1)
        head, self._head = self._head[:size], self._head[size:]
        return head if head else self._stream.read(size)


def capped(stream, item):
    """`stream` read as holding reads it, raising TooLarge once it has sent more than `item` stated (MOST_FILE when it
    stated none)."""
    return _Capped(stream, item.size or MOST_FILE)


class _Capped:
    def __init__(self, stream, most):
        self._stream, self._left = stream, most

    def read(self, size=-1):
        piece = self._stream.read(size)
        self._left -= len(piece)
        if self._left < 0:
            raise TooLarge()
        return piece


def _item(photo):
    """The Item of a listed `photo`, or None for one with no id of its shape or no derivative to download."""
    if not isinstance(photo, dict) or not isinstance(photo.get("photoGuid"), str):
        return None
    if not _GUID.fullmatch(photo["photoGuid"]):
        return None
    video = photo.get("mediaAssetType") == "video"
    chosen = _chosen(photo.get("derivatives"), video)
    if chosen is None:
        return None
    return Item(photo["photoGuid"], _instant(photo.get("dateCreated")),
                chosen["checksum"], _number(chosen.get("fileSize")), _sender(photo))


def _chosen(derivatives, video):
    """The derivative downloaded: the largest (its pixels, then its size), a video's never its poster frame."""
    best = None
    for key, each in (derivatives.items() if isinstance(derivatives, dict) else ()):
        if not isinstance(each, dict) or not isinstance(each.get("checksum"), str) or (video and key == POSTER):
            continue
        rank = (_number(each.get("width")) * _number(each.get("height")), _number(each.get("fileSize")))
        if best is None or rank > best[0]:
            best = (rank, each)
    return None if best is None else best[1]


def _sender(photo):
    """The contributor Apple names for `photo` (its `contributorFullName`), or None."""
    name = photo.get("contributorFullName")
    return (name.strip()[:MOST_NAME] or None) if isinstance(name, str) else None


def _number(value):
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return 0


def _instant(value):
    """Apple's `dateCreated` ("2026-11-22T10:00:00Z") as the gather file keeps an instant, or None."""
    if not isinstance(value, str) or len(value) < 19:
        return None
    try:
        return datetime.datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S").strftime(onedrive.INSTANT)
    except ValueError:
        return None


def _shifted(instant, by):
    return (datetime.datetime.strptime(instant, onedrive.INSTANT) + by).strftime(onedrive.INSTANT)
