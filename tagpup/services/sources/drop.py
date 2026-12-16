"""The drop link: anyone holding a gathering's link and its passcode gives their name and sends photos
and videos into the gathering, until the date the owner set; it never lists or shows anything (docs/plans/event-gathering.md,
D1; the owner's decision of 2026-12-15). The routes are tagpup.web.drop_routes'; the guest's page is D2's.

**The link** is kept in its gathering's row (tagpup.store.gather_drop): a random token (TOKEN_BYTES, token_urlsafe), kept
as its SHA-256 alone, so its address is given once, by `make` (making one again gives a new address and the old one
opens nothing); its passcode, which every link has (PASSCODE_LENGTH; the owner's decision of 2026-12-15), kept as scrypt
by the sign-in's own hasher, a link found with none opening nothing; the instant it closes, within MOST_DAYS; when it was
opened and closed. The admin makes, lists, closes and reopens it (`make`, `listed`, `close`, `reopen`). A token no link
has is counted against its address by the public links' own count (share_links.unknown); a link closed, or past its
closing instant, is Ended (410) before anything of the request is read.

**The passcode** is the public links' lock, not a copy of it: share_links.unlock and let_in, given the DropLink, whose id
("drop", the gathering's id) is no public link's; the pass is kept in the same cookie as theirs (share_routes.give_pass).
Every request but the link's `about` and its passcode is let in only by the pass.

**A guest** (`welcome`) gives a name (accounts.display_name_refusal's rule): a contributor of the gathering, through the
drop source. They are given a `guest` word, their contributor id and an HMAC of it, of the gathering and of the
link's token's hash, keyed by the home's link secret (share_links.home_secret), so no guest can make another's: it is
checked with nothing kept (a restart keeps it good) and dies with the token; and an upload is begun only for a
contributor the gathering has through its drop link.

**A file** (`begin`, `receive`) is sent in chunks of at most MOST_CHUNK bytes, below the remote door's MOST_REMOTE_BODY,
each at its offset: `begin` names its size (at most MOST_FILE) and is given an upload id (random, the upload's own
capability); each chunk is appended to the upload's part in INCOMING/<gathering id>/, a folder of this PC's under the
home, outside holding, so nothing is in holding until it is whole. A chunk at another offset than the part's size is
Behind (409, carrying the offset to go on from): a chunk sent again after a cut, or two at once, never writes twice; a
chunk of an upload another request is writing is refused the same way. `progress` says where an upload stands. A chunk
whose write fails is cut back to its offset, Unavailable (503: sent again); a whole file whose taking in failed keeps
its part, and an empty chunk at its end asks again. When the part is whole its kind is told by its bytes alone (`kind_of`:
containers.read, the library's one reading of a file's format; a clip only with a movie box, so a HEIC is none), never
by its name or a Content-Type, and it goes through gather_import.take_in, then its part is removed and a DONE note
kept, so a finish cut off and asked again is taken in once (take_in finds the sender's same bytes). A file of no kind
the library takes is refused and removed.

**Limits**: per address and per link, guests (GUESTS_*), uploads begun (UPLOADS_*) and chunks (CHUNKS_*), by the sign-in
limits' code (accounts.admitted), kept in memory as theirs are; at most MOST_OPEN unfinished uploads a link; none begun
that would leave less than ROOM free on the home's disk. An unfinished upload untouched for PARTIAL_SECONDS is removed
(`sweep`, at each upload begun and each list); a link closed, or made again, removes its unfinished uploads at once, and
a chunk of an upload whose link closed while it was written removes it.

Two at once: the server process serves every door, so the one-writer-an-upload rule is this process's (_busy); two
guests are two uploads and two contributors. A second server process (an install's hand-over) is a moment's overlap: a
chunk at a stale offset is Behind there too.
"""
import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import threading
import time
from typing import NamedTuple

from tagpup.core.result import Conflict, NotFound, Refused, Unavailable
from tagpup.core import paths
from tagpup.files import containers, images
from tagpup.services import accounts, gather_import, link_tokens, share_links
from tagpup.store import gather, gather_drop

#: A link's token: as many random bytes as a public link's, so one shape is looked up under /s/.
TOKEN_BYTES = share_links.TOKEN_BYTES
#: The folder beside the gather file that unfinished uploads are written in, one folder a gathering.
INCOMING = "incoming"
#: The most bytes one chunk carries: below the remote door's MOST_REMOTE_BODY (2 MiB, tagpup.web.app).
MOST_CHUNK = 1024 * 1024
#: The largest file a guest may send: a phone's long video.
MOST_FILE = 4 * 1024 * 1024 * 1024
#: The longest name a file is sent under.
MOST_NAME = 255
#: The most unfinished uploads a link holds at once.
MOST_OPEN = 50
#: What an upload begun must leave free on the home's disk.
ROOM = 2 * 1024 * 1024 * 1024
#: An unfinished upload untouched this long, in seconds, is removed; a finished one's note too.
PARTIAL_SECONDS = 24 * 60 * 60
#: The longest a link may stay open, in days from now.
MOST_DAYS = 30
#: The shortest and longest passcode a link is made with: longer than a public link's least, since the passcode's lock
#: is the link's own (share_links.LINK_PASSCODE_LIMIT) and a drop link is the one door a stranger can send through.
PASSCODE_LENGTH = (8, link_tokens.PASSCODE_LENGTH[1])
#: Guests named, uploads begun and chunks sent: from one address, and to one link from every address.
GUESTS_PER_ADDRESS = accounts.Limit(20, 60 * 60.0, 0.0)
GUESTS_PER_LINK = accounts.Limit(300, 60 * 60.0, 0.0)
UPLOADS_PER_ADDRESS = accounts.Limit(500, 60 * 60.0, 0.0)
UPLOADS_PER_LINK = accounts.Limit(5000, 60 * 60.0, 0.0)
CHUNKS_PER_ADDRESS = accounts.Limit(40, 1.0, 0.0)
CHUNKS_PER_LINK = accounts.Limit(200, 1.0, 0.0)
#: An upload's files in its gathering's folder: what it was begun with, its bytes so far, and what became of it.
META, PART, DONE = ".json", ".part", ".done"
#: What a file is named by, for each kind its bytes tell (kind_of): the endings its sent name may keep, the first given to
#: one whose name ends otherwise; the library's own (images.PHOTO_TYPES, VIDEO_TYPES), by the MIME type of each.
_MP4, _MOV = ([ending for ending, mime in images.VIDEO_TYPES.items() if mime == wanted]
              for wanted in ("video/mp4", "video/quicktime"))
ENDINGS = dict({kind: tuple(ending for ending, mime in images.PHOTO_TYPES.items() if mime == containers.MIME_TYPES[kind])
                for kind in ("jpeg", "png", "tiff")}, mov=tuple(_MOV + _MP4), mp4=tuple(_MP4 + _MOV))

NO_GATHERING = "There is no such gathering."
NO_LINK = "This gathering has no drop link: make one first."
PASSCODE = "A drop link's passcode is %d to %d characters." % PASSCODE_LENGTH
CLOSES = "A drop link closes at an instant to come, within %d days, written as 2026-12-31T23:59:59Z." % MOST_DAYS
CLOSED_ALREADY = "This drop link closed at the instant it was set to: give it a new closing date to open it again."
WHO_FIRST = "Give your name first."
NO_UPLOAD = "There is no such upload: begin the file again."
TOO_BIG = "A file sent here is at most %d GB." % (MOST_FILE // (1024 * 1024 * 1024))
EMPTY = "That file is empty."
NAME = "A file is sent with its name, at most %d characters." % MOST_NAME
CHUNK = "A part of a file is at most %d bytes." % MOST_CHUNK
PAST_END = "That part runs past the end of the file."
BUSY = "Too many files are being sent to this link just now. Try again in a while."
NO_ROOM = "There is no room for this file just now. Ask the person who shared the link."
NOT_TAKEN = "Only photos (JPEG, PNG, TIFF) and videos (MOV, MP4) can be sent here; this file is neither."
BEHIND = "This part was not the next one: go on from the offset given."
NOT_KEPT = "This part could not be kept just now. Send it again in a moment."

_UPLOAD = re.compile(r"\A[A-Za-z0-9_-]{24}\Z")
_GUEST = re.compile(r"\A([1-9][0-9]{0,17})\.([A-Za-z0-9_-]{43})\Z")
_INSTANT = "%Y-%m-%dT%H:%M:%SZ"


class DropLink(NamedTuple):
    """A live drop link, as a request for it is answered. `id` keys its passcode's lock and passes
    (share_links.unlock): ("drop", the gathering's id), no public link's."""
    id: tuple
    gathering_id: int
    passcode_hash: str
    closes_at: str


class Behind(Conflict):
    """A chunk at another offset than the upload's part holds, or one sent while another of the same upload is being
    written: 409, with the offset to go on from."""
    def __init__(self, offset):
        super().__init__(BEHIND)
        self.offset = offset


def _gather_path(data_folder):
    return gather.file_in(data_folder)


def _folder(data_folder, gathering_id=None):
    incoming = os.path.join(os.path.dirname(_gather_path(data_folder)), INCOMING)
    return incoming if gathering_id is None else os.path.join(incoming, str(int(gathering_id)))


def _now():
    return time.strftime(_INSTANT, time.gmtime())


def _closing(closes_at):
    """`closes_at` as the gather file keeps an instant, when it is one to come within MOST_DAYS; else Refused(CLOSES)."""
    try:
        instant = datetime.datetime.strptime(closes_at, _INSTANT).replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        raise Refused(CLOSES) from None
    now = datetime.datetime.now(datetime.timezone.utc)
    if not now < instant <= now + datetime.timedelta(days=MOST_DAYS):
        raise Refused(CLOSES)
    return instant.strftime(_INSTANT)


def _gathering(gathering_id):
    """`gathering_id` when it is a gathering's id, a whole number; else NotFound."""
    if not isinstance(gathering_id, int) or isinstance(gathering_id, bool) or gathering_id <= 0:
        raise NotFound(NO_GATHERING)
    return gathering_id


def _ended(closes_at, closed_at):
    return closed_at is not None or closes_at is None or closes_at <= _now()


# ---- the admin's ----

def make(data_folder, gathering_id, closes_at, passcode):
    """A new drop link for the gathering, open until `closes_at` (an instant to come, _INSTANT), behind `passcode`
    (PASSCODE_LENGTH), replacing the link it had: {gathering, token, path, closes_at, passcode: True}, the token given
    here alone. The old link's unfinished uploads are removed. NotFound for no such gathering; Refused for a closing
    instant or a passcode that cannot be, none included."""
    gathering_id = _gathering(gathering_id)
    closes = _closing(closes_at)
    if not isinstance(passcode, str) or not PASSCODE_LENGTH[0] <= len(passcode) <= PASSCODE_LENGTH[1]:
        raise Refused(PASSCODE)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    passcode_hash = accounts.hash_password(passcode)
    if not gather.write(_gather_path(data_folder), lambda conn: gather_drop.set_link(
            conn, gathering_id, link_tokens.hash_of(token), passcode_hash, closes, _now())):
        raise NotFound(NO_GATHERING)
    _remove_unfinished(data_folder, gathering_id)
    return {"gathering": gathering_id, "token": token, "path": "/s/%s/drop" % token, "closes_at": closes,
            "passcode": True}


def listed(data_folder):
    """{links: [{gathering, library, folder, passcode, closes_at, opened_at, closed_at, live, guests, files,
    uploading}]}: every gathering's drop link, the newest gathering first; `uploading`, its unfinished uploads. Never a
    token. Unfinished uploads past PARTIAL_SECONDS are removed first."""
    sweep(data_folder)
    rows = gather.read(_gather_path(data_folder), gather_drop.links, [])
    return {"links": [{"gathering": row[0], "library": row[1], "folder": row[2], "passcode": bool(row[3]),
                       "closes_at": row[4], "opened_at": row[5], "closed_at": row[6], "live": not _ended(row[4], row[6]),
                       "guests": row[7], "files": row[8], "uploading": len(_uploads(data_folder, row[0]))}
                      for row in rows]}


def close(data_folder, gathering_id):
    """Close the gathering's drop link now: from the next request its every route answers 410, and its unfinished
    uploads are removed. {changed: 0 or 1, removed: the unfinished uploads removed}. NotFound for no link."""
    gathering_id = _gathering(gathering_id)
    def closed(conn):
        if not (gather_drop.link_of(conn, gathering_id) or (False,))[0]:
            raise NotFound(NO_LINK)
        return gather_drop.close(conn, gathering_id, _now())
    changed = gather.write(_gather_path(data_folder), closed)
    return {"changed": changed, "removed": _remove_unfinished(data_folder, gathering_id)}


def reopen(data_folder, gathering_id, closes_at=None):
    """Open the gathering's drop link again under its token and passcode, until `closes_at` (None: the instant it was
    set to, which must be to come). {changed: 1}. NotFound for no link; Refused(CLOSED_ALREADY) for no new instant past
    the old one."""
    gathering_id = _gathering(gathering_id)
    closes = None if closes_at in (None, "") else _closing(closes_at)

    def opened(conn):
        link = gather_drop.link_of(conn, gathering_id)
        if not (link or (False,))[0]:
            raise NotFound(NO_LINK)
        until = closes or link[2]
        if until <= _now():
            raise Refused(CLOSED_ALREADY)
        return gather_drop.reopen(conn, gathering_id, until, _now())
    return {"changed": gather.write(_gather_path(data_folder), opened)}


# ---- the guest's ----

def lookup(data_folder, token, address):
    """The live DropLink `token` opens, asked from `address`. NotFound for a token no link has, counted against the
    address, TooMany while it is refused (share_links.unknown); Ended for a link closed or past its closing instant, or
    one with no passcode (no make writes one: it fails closed, since share_links.let_in lets anyone into such a link)."""
    row = None
    if share_links.is_token(token):
        row = gather.read(_gather_path(data_folder),
                          lambda cursor: gather_drop.by_token_hash(cursor, link_tokens.hash_of(token)))
    if row is None:
        share_links.unknown(data_folder, address)
    gathering_id, passcode_hash, closes_at, closed_at = row
    if passcode_hash is None or _ended(closes_at, closed_at):
        raise share_links.Ended(link_tokens.ENDED)
    return DropLink(("drop", gathering_id), gathering_id, passcode_hash, closes_at)


def about(link):
    """What the guest's page is told of the live `link`: that it asks a passcode (every link does), when it closes, and
    how files are sent. Nothing of the gathering, its folder or its library."""
    return {"passcode": True, "closes_at": link.closes_at, "chunk": MOST_CHUNK,
            "most_bytes": MOST_FILE}


def _home(data_folder):
    return paths.key(data_folder)


def _admit(data_folder, link, address, per_address, per_link, what):
    home = _home(data_folder)
    if not (accounts.admitted((what, home, link.gathering_id, accounts.address_key(address)), per_address)
            and accounts.admitted((what, home, link.gathering_id), per_link)):
        raise share_links.TooMany(share_links.TOO_MANY)


def _mac(secret, token, gathering_id, contributor_id):
    said = ("drop guest %d %d %s" % (gathering_id, contributor_id, link_tokens.hash_of(token))).encode("ascii")
    digest = hmac.new(secret, said, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def welcome(data_folder, link, token, name, address):
    """A guest who gave `name`: a contributor of the link's gathering, through the drop source. {guest}: the word
    their uploads are begun with. Refused for a name that cannot be one (accounts.display_name_refusal); TooMany past
    GUESTS_PER_ADDRESS or GUESTS_PER_LINK."""
    refusal = accounts.display_name_refusal(name)
    if refusal is not None:
        raise Refused(refusal)
    _admit(data_folder, link, address, GUESTS_PER_ADDRESS, GUESTS_PER_LINK, "drop guests")
    secret = share_links.home_secret(data_folder, make=True)
    contributor_id = gather.write(_gather_path(data_folder), lambda conn: gather.add_contributor(
        conn, link.gathering_id, name.strip(), gather_drop.SOURCE, _now()))
    return {"guest": "%d.%s" % (contributor_id, _mac(secret, token, link.gathering_id, contributor_id))}


def _guest(data_folder, link, token, guest):
    """The contributor id of `guest`, a word welcome gave for this link, of a drop guest of its gathering; else
    Refused(WHO_FIRST)."""
    found = _GUEST.match(guest) if isinstance(guest, str) else None
    secret = share_links.home_secret(data_folder) if found else None
    if secret is None or not hmac.compare_digest(
            found.group(2), _mac(secret, token, link.gathering_id, int(found.group(1)))):
        raise Refused(WHO_FIRST)
    contributor_id = int(found.group(1))
    if not gather.read(_gather_path(data_folder),
                       lambda cursor: gather_drop.is_guest(cursor, link.gathering_id, contributor_id), False):
        raise Refused(WHO_FIRST)
    return contributor_id


def _uploads(data_folder, gathering_id):
    """The ids of the gathering's unfinished uploads."""
    try:
        names = os.listdir(_folder(data_folder, gathering_id))   # unbounded: the home's own folder, not a photo's
    except FileNotFoundError:
        return []
    return [name[:-len(META)] for name in names if name.endswith(META)]


def _write_whole(path, value):
    part = path + ".new"
    with open(part, "w", encoding="utf-8") as handle:   # unbounded: the home's own folder, not a photo's
        json.dump(value, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(part, path)


def begin(data_folder, link, token, guest, name, size, address):
    """An upload begun by `guest` (welcome's) of a file named `name` of `size` bytes: {upload, offset: 0, chunk}.
    Refused for a guest not given here, a size of none or past MOST_FILE, a name that is none, or no ROOM left on the
    disk; TooMany past UPLOADS_PER_ADDRESS, UPLOADS_PER_LINK, or MOST_OPEN unfinished uploads at the link."""
    contributor_id = _guest(data_folder, link, token, guest)
    if not isinstance(size, int) or isinstance(size, bool) or size > MOST_FILE:
        raise Refused(TOO_BIG)
    if size <= 0:
        raise Refused(EMPTY)
    if not isinstance(name, str) or not name.strip() or len(name) > MOST_NAME:
        raise Refused(NAME)
    _admit(data_folder, link, address, UPLOADS_PER_ADDRESS, UPLOADS_PER_LINK, "drop uploads")
    sweep(data_folder)
    folder = _folder(data_folder, link.gathering_id)
    os.makedirs(folder, exist_ok=True)
    if len(_uploads(data_folder, link.gathering_id)) >= MOST_OPEN:
        raise share_links.TooMany(BUSY)
    if shutil.disk_usage(folder).free < size + ROOM:   # unbounded: the home's own folder, not a photo's
        raise Refused(NO_ROOM)
    upload = secrets.token_urlsafe(18)
    _write_whole(os.path.join(folder, upload + META), {"gathering": link.gathering_id, "contributor": contributor_id,
                                                       "size": size, "name": name})
    return {"upload": upload, "offset": 0, "chunk": MOST_CHUNK}


_busy = set()   # the uploads a request is writing now, in this process
_busy_guard = threading.Lock()


def _take(upload):
    with _busy_guard:
        if upload in _busy:
            return False
        _busy.add(upload)
        return True


def _let_go(upload):
    with _busy_guard:
        _busy.discard(upload)


def _read_meta(path):
    try:
        with open(path, encoding="utf-8") as handle:   # unbounded: the home's own folder, not a photo's
            return json.load(handle)
    except FileNotFoundError:
        return None


def _held(part):
    try:
        return os.path.getsize(part)   # unbounded: the home's own folder, not a photo's
    except FileNotFoundError:
        return 0


def progress(data_folder, link, upload):
    """{offset, size, done}: where `upload` stands, to go on from after a cut. NotFound for no such upload of the link."""
    base = _base(data_folder, link, upload)
    meta = _read_meta(base + META)
    if meta is not None and meta.get("gathering") == link.gathering_id:
        return {"offset": _held(base + PART), "size": meta["size"], "done": False}
    done = _read_meta(base + DONE)
    if done is not None and done.get("gathering") == link.gathering_id:
        return {"offset": done["size"], "size": done["size"], "done": True}
    raise NotFound(NO_UPLOAD)


def _base(data_folder, link, upload):
    if not isinstance(upload, str) or not _UPLOAD.match(upload):
        raise NotFound(NO_UPLOAD)
    return os.path.join(_folder(data_folder, link.gathering_id), upload)


def _still_open(data_folder, gathering_id):
    link = gather.read(_gather_path(data_folder), lambda cursor: gather_drop.link_of(cursor, gathering_id))
    return link is not None and link[0] and not _ended(link[2], link[3])


def receive(data_folder, link, upload, offset, data, address):
    """`data`, the part of `upload` at `offset`, appended to it: {offset, size, done}, and `new` once it is whole and
    taken in (False: this guest sent these bytes already). Behind (409) for another offset than the part holds, or
    while another request writes the upload; Refused for a part past MOST_CHUNK or past the file's end, or a whole file
    of no kind the library takes (removed); NotFound for no such upload; Ended for a link closed meanwhile (the upload
    removed); TooMany past CHUNKS_PER_ADDRESS or CHUNKS_PER_LINK."""
    base = _base(data_folder, link, upload)
    if len(data) > MOST_CHUNK:
        raise Refused(CHUNK)
    _admit(data_folder, link, address, CHUNKS_PER_ADDRESS, CHUNKS_PER_LINK, "drop chunks")
    if not _take(upload):
        raise Behind(_held(base + PART))
    try:
        if not _still_open(data_folder, link.gathering_id):
            _remove(base)
            raise share_links.Ended(link_tokens.ENDED)
        meta = _read_meta(base + META)
        if meta is None or meta.get("gathering") != link.gathering_id:
            return _done_again(data_folder, link, upload)
        part, size = base + PART, meta["size"]
        held = _held(part)
        if offset != held:
            raise Behind(held)
        if held + len(data) > size:
            raise Refused(PAST_END)
        if data:
            try:
                _append(part, held, data)
            except OSError as problem:
                raise Unavailable(NOT_KEPT) from problem
        if not _still_open(data_folder, link.gathering_id):
            _remove(base)
            raise share_links.Ended(link_tokens.ENDED)
        if held + len(data) < size:
            return {"offset": held + len(data), "size": size, "done": False}
        return _finish(data_folder, link, base, meta)
    finally:
        _let_go(upload)


def _done_again(data_folder, link, upload):
    told = progress(data_folder, link, upload)
    return dict(told, new=False)


def _append(part, held, data):
    """Write `data` at `held`, the end of the part (a new one at 0), cut back to `held` when the write fails."""
    with open(part, "r+b" if held else "wb") as handle:   # unbounded: the home's own folder, not a photo's
        try:
            handle.seek(held)
            handle.write(data)
            handle.flush()
        except BaseException:
            handle.truncate(held)
            raise


def kind_of(path, sent_name):
    """(the candidate's kind, 'photo' or 'video', the name it is taken in under) of the whole file at `path` by its bytes
    alone (containers.read): a JPEG with its picture, a PNG, a TIFF sent as a .tif or .tiff (another name over a TIFF's
    bytes is a camera's raw file, which the library takes as no photo) are photos; a MOV or MP4, a clip with its movie
    box, a video. The sent name keeps its ending when it is one of the kind's (ENDINGS), else is given the kind's.
    None for any other file: a HEIC (a box file with no movie), a file of any other format, a JPEG cut short."""
    with open(path, "rb") as handle:   # unbounded: the home's own folder, not a photo's
        start = handle.read(containers.START)
        layout = containers.read(handle, start)
    stem, ending = os.path.splitext(os.path.basename(sent_name))
    if isinstance(layout, containers.Jpeg) and layout.has_picture:
        kind, endings = "photo", ENDINGS["jpeg"]
    elif isinstance(layout, containers.Png):
        kind, endings = "photo", ENDINGS["png"]
    elif isinstance(layout, containers.TiffFile) and ending.lower() in ENDINGS["tiff"]:
        kind, endings = "photo", ENDINGS["tiff"]
    elif isinstance(layout, containers.Video) and any(box.type == "moov" for box in layout.boxes):
        kind, endings = "video", ENDINGS["mov" if start[8:12] == b"qt  " else "mp4"]
    else:
        return None
    if ending.lower() in endings:
        return kind, stem + ending
    return kind, (stem or kind) + endings[0]


def _finish(data_folder, link, base, meta):
    part = base + PART
    found = kind_of(part, meta["name"])
    if found is None:
        _remove(base)
        raise Refused(NOT_TAKEN)
    kind, name = found
    try:
        with open(part, "rb") as stream:   # unbounded: the home's own folder, not a photo's
            taken = gather_import.take_in(_gather_path(data_folder), link.gathering_id, meta["contributor"],
                                          gather_drop.SOURCE, stream, name, kind)
    except OSError as problem:   # the holding area's write: the whole part stays, and its last part sent again ends it
        raise Unavailable(NOT_KEPT) from problem
    if taken.refused:
        _remove(base)
        raise Refused(taken.refused)
    _write_whole(base + DONE, {"gathering": link.gathering_id, "size": meta["size"]})
    _remove(base, keep_done=True)
    return {"offset": meta["size"], "size": meta["size"], "done": True, "new": taken.details["new"]}


def _remove(base, keep_done=False):
    for ending in (PART, META) + (() if keep_done else (DONE,)):
        try:
            os.remove(base + ending)
        except FileNotFoundError:
            pass


def _remove_unfinished(data_folder, gathering_id):
    """Remove the gathering's unfinished uploads that no request is writing (one being written removes itself when it
    finds its link closed). The number removed."""
    removed = 0
    for upload in _uploads(data_folder, gathering_id):
        if _take(upload):
            try:
                _remove(os.path.join(_folder(data_folder, gathering_id), upload))
                removed += 1
            finally:
                _let_go(upload)
    return removed


def sweep(data_folder):
    """Remove every upload, finished or not, untouched for PARTIAL_SECONDS and no request is writing. The number of
    unfinished ones removed."""
    incoming, removed = _folder(data_folder), 0
    try:
        gatherings = os.listdir(incoming)   # unbounded: the home's own folder, not a photo's
    except FileNotFoundError:
        return 0
    stale = time.time() - PARTIAL_SECONDS
    for gathering in gatherings:
        folder = os.path.join(incoming, gathering)
        try:
            entries = list(os.scandir(folder))   # unbounded: the home's own folder, not a photo's
        except OSError:
            continue
        newest = {}
        for entry in entries:
            upload, ending = os.path.splitext(entry.name)
            if ending in (META, PART, DONE) and _UPLOAD.match(upload):
                newest[upload] = max(newest.get(upload, 0), entry.stat().st_mtime)
        for upload, touched in newest.items():
            if touched < stale and _take(upload):
                try:
                    removed += os.path.exists(os.path.join(folder, upload + META))   # unbounded: the home's own folder
                    _remove(os.path.join(folder, upload))
                finally:
                    _let_go(upload)
    return removed
