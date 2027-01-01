"""The drop link: anyone holding a gathering's link and its passcode gives their name and sends photos
and videos into the gathering, until the owner closes it; it never lists or shows anything (docs/plans/event-gathering.md,
D1; the owner's decision of 2026-12-15). Past the date the owner set (its closing instant) the link stays open and each
file it takes in is marked late (candidates.late; DECISIONS 2026-12-18, "A GUEST MAY BEGIN NEW UPLOADS AFTER THE LINK'S
END"). The routes are tagpup.web.drop_routes'; the guest's page is D2's.

**The link** is kept in its gathering's row (tagpup.store.gather_drop): a random token (TOKEN_BYTES, token_urlsafe), kept
as its SHA-256 alone, so its address is given once, by `make` (making one again gives a new address and the old one
opens nothing); its passcode, which every link has (the owner's decision of 2026-12-15), made by `make` and given once
for the admin to copy, never typed (PASSCODE_CHARACTERS of PASSCODE_ALPHABET; the main session's decision of
2026-12-15), kept as scrypt by the sign-in's own hasher, a link found with none opening nothing; the instant it
closes, within the home's drop_most_days (security_settings, read when asked: the admin may shorten it; as
link_tokens.may_give lets whoever acts give it: the admin alone makes one); when it was
opened and closed. The admin makes, lists, closes and reopens it (`make`, `listed`, `close`, `reopen`). A token no link
has is counted against its address by the public links' own count (share_links.unknown); a link closed -- by the
owner's Close, or by its gathering's end, which closes it (its candidates are wanted by nothing, so a file sent then
would be swept away) -- is Ended (410) before anything of the request is read; a link past its closing instant is not
(`_late`). Every file a guest was told was sent ("Sent.": its note marked whole) reaches the review (DECISIONS
2026-12-31, "GATHER: CLOSE AND FINISH KEEP EVERY FILE A GUEST WAS TOLD WAS SENT"): the owner's Close removes only the
uploads being sent and leaves the whole ones to the fetch job's take-in; Finish, while one waits, closes the link, says
how many and asks the take-in, and the next Finish ends the gathering (tagpup.services.gatherings.end); Cancel and Make a
new link remove them with the rest. A finished gathering's link is neither made nor reopened.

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
its part, and an empty chunk at its end asks again. When the part is whole its last chunk's request takes a first look
at its bytes alone, never its name or a Content-Type (`_first_look`: its format by containers.format_of, the library's
one telling of it, a few small reads), refuses and removes a file of no kind the library takes, and marks the upload's
note whole: late when its last chunk was taken past the link's closing instant, and a mark of the link it was sent by
(`_mark`). The guest is answered "whole, being taken in" (`taking_in`), and every later chunk or progress of it the same.
The fetch job takes it in on its own thread, never a request's (`take_in_whole`, asked by
tagpup.services.gather_fetch before each settle and fetch of the gathering, and at the server's start: an upload left
whole by a drain or a crash is taken in on the next pass): `kind_of` (a header that decodes, read a bounded number of
times whatever the file holds), then gather_import.take_in (the copy and its SHA-256) under the link the note marks,
then its part is removed and a DONE note kept, so a pass cut off and run again takes it in once (take_in finds the
sender's same bytes). One whose header does not decode is removed there, and so is one whose link was made again
meanwhile or whose gathering was cancelled: its guest was told it was received, and nothing more. A Close does not
refuse it: the note is marked whole only in a write of the gather file that finds its link still open (`_whole`), so a
Close and a last chunk at once are one before the other, and the take-in admits it by its link's mark alone.

**Limits**: per address and per link, guests (GUESTS_*), uploads begun (UPLOADS_*) and chunks (CHUNKS_*), by the sign-in
limits' code (accounts.admitted), kept in memory as theirs are; at most MOST_GUESTS guests a gathering's drop link takes
from its making or opening again, counted in the write that adds one (`welcome`), so a link a stranger names again and
again past the hours' limits holds a bounded list for the owner, and the owner's Make a new link (or Open again) takes
guests once more; at most MOST_OPEN uploads being sent a link, of which
OPEN_A_GUEST a guest and OPEN_AN_ADDRESS an address (the address's limit key, kept in the upload's note), so no one guest
holds the link's every place, and MOST_HELD bytes a link holds (taken in and not yet imported or rejected, whole and
waiting, and being sent); a whole upload waiting for the fetch job holds no place of a file being sent, so a guest's
next file never waits on the job (its bytes are bounded by MOST_HELD and the disk's claims, its number by
UPLOADS_*); the disk is never filled: each unfinished upload of the home claims the rest of its part and the copy
take_in makes of it, and none is begun, nor a chunk kept, while the claims would leave less than ROOM free. An upload's place is counted and claimed under one lock
(_begin_guard), so two begun at once never both take the last. An unfinished upload no chunk has reached for
PARTIAL_SECONDS is removed, its claim with it (`sweep`, at each list, and at each upload begun before its places are
counted), but never a whole one, which leaves by its take-in; a link closed removes its uploads being sent at once and
leaves its whole ones to their take-in, a link made again or a gathering ended removes them all (`remove_unfinished`),
and a chunk of an upload whose link closed while it was written removes it.

Two at once: the server process serves every door, so the one-writer-an-upload rule is this process's (_busy), the
fetch job's take-in of a whole one among its writers; two guests are two uploads and two contributors. A second server process (an install's hand-over) is a moment's overlap: a
chunk at a stale offset is Behind there too, and a whole mark is written under the gather file's write lock, which is
the machine's, so a Close or a Finish in either process lands before it or after it.
"""
import base64
import datetime
import functools
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
import zlib
from typing import NamedTuple

from tagpup.core.result import Conflict, NotFound, Refused, Unavailable
from tagpup.core import durations, paths
from tagpup.files import containers
from tagpup.services import accounts, gather_import, link_tokens, security_settings, share_links
from tagpup.store import gather, gather_drop

logger = logging.getLogger(__name__)

#: A link's token: as many random bytes as a public link's, so one shape is looked up under /s/.
TOKEN_BYTES = share_links.TOKEN_BYTES
#: The folder beside the gather file that unfinished uploads are written in, one folder a gathering.
INCOMING = "incoming"
#: The most bytes one chunk carries: below the remote door's MOST_REMOTE_BODY (2 MiB, tagpup.web.app).
MOST_CHUNK = 1024 * 1024
_GB = 1024 * 1024 * 1024
#: The largest file a guest may send: a phone's long video.
MOST_FILE = 2 * _GB
#: The longest name a file is sent under.
MOST_NAME = 255
#: The most unfinished uploads a link holds at once; of them, the most one guest, and one address, holds.
MOST_OPEN = 10
OPEN_A_GUEST = 3
OPEN_AN_ADDRESS = 3
#: The most bytes a link holds: its guests' files in holding, not yet imported or rejected, and its uploads open.
MOST_HELD = 40 * _GB
#: What the home's disk keeps free whatever every upload open claims.
ROOM = 2 * _GB
#: An unfinished upload no chunk has reached this long, in seconds, is removed and its place freed; a finished one's
#: note too (a finish asked again after it is taken in once all the same: take_in finds the sender's same bytes).
PARTIAL_SECONDS = 15 * 60
#: How long, in seconds, a note another thread or program holds (PermissionError on Windows: read as it is written
#: over or removed, or written over as it is read) is tried again for, before the request is told to ask again (503).
NOTE_HELD_SECONDS = 0.5
#: A link's passcode, made for it: its characters, none read as another (no 0, O, o, 1, l or I), and how many. Made, not
#: typed, since the passcode's lock is the link's own (share_links.LINK_PASSCODE_LIMIT) and a drop link is the one door a
#: stranger can send through: some 70 bits, read aloud or copied into a message.
PASSCODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz"
PASSCODE_CHARACTERS = 12
#: Guests named, uploads begun and chunks sent: from one address, and to one link from every address.
GUESTS_PER_ADDRESS = accounts.Limit(20, 60 * 60.0, 0.0)
GUESTS_PER_LINK = accounts.Limit(300, 60 * 60.0, 0.0)
UPLOADS_PER_ADDRESS = accounts.Limit(500, 60 * 60.0, 0.0)
UPLOADS_PER_LINK = accounts.Limit(5000, 60 * 60.0, 0.0)
CHUNKS_PER_ADDRESS = accounts.Limit(40, 1.0, 0.0)
CHUNKS_PER_LINK = accounts.Limit(200, 1.0, 0.0)
#: The most guests a gathering's drop link takes from its making or opening again (gather_drop.guests): a team's or a
#: wedding's guests many times over, each phone handed on a name of its own (live: at most 1 a gathering, counted
#: 2026-12-31). A new link starts a new count, so a link a stranger filled is the owner's to replace.
MOST_GUESTS = 500
#: The most boxes kind_of walks at a clip's top level, and inside its movie box: a phone's clip has fewer than ten of each.
MOST_BOXES = 64
#: The most markers kind_of walks before a JPEG's first scan: a phone's photo has some twenty, one with a depth map's
#: extended XMP a few hundred.
MOST_SEGMENTS = 1024
#: The most pixels a JPEG sent here may say it holds: below the library's own cap (the pixel cap Pillow is given in
#: tagpup.files.images), a phone's largest photo (16320 x 12240, 199.8 MP) within it (the live libraries' largest JPEG
#: 192.9 MP, counted 2026-12-31).
MOST_PIXELS = 200 * 1000 * 1000
#: The most pixels a PNG or a TIFF sent here may say it holds: lossless, decoded whole with no reduced decode, so a
#: cap of its own, a scan's or a screenshot's many times over (the live libraries' largest 7.1 MP, counted 2026-12-31).
MOST_LOSSLESS_PIXELS = 50 * 1000 * 1000
#: How much of a JPEG is read at a time looking for its end, when its last two bytes are not it.
_SCAN = 1024 * 1024
_JPEG_END = b"\xff\xd9"
_PNG_HEADER = b"\x00\x00\x00\x0dIHDR"
_PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"
#: A TIFF's ImageWidth and ImageLength tags.
_TIFF_SIDES = (256, 257)
#: A JPEG's frame headers, which carry its height and width: every SOFn but DHT (C4), JPG (C8) and DAC (CC).
_FRAMES = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
#: An upload's files in its gathering's folder: what it was begun with, its bytes so far, and what became of it.
META, PART, DONE = ".json", ".part", ".done"

NO_GATHERING = "There is no such gathering."
NO_LINK = "This gathering has no drop link: make one first."
CLOSED_ALREADY = "This drop link's date has passed: give it a new date to open it again."
FINISHED = "This gathering is finished: it takes no more files, so it has no drop link to open."
WHO_FIRST = "Give your name first."
NO_UPLOAD = "There is no such upload: begin the file again."
TOO_BIG = "A file sent here is at most %d GB." % (MOST_FILE // _GB)
EMPTY = "That file is empty."
NAME = "A file is sent with its name, at most %d characters." % MOST_NAME
CHUNK = "A part of a file is at most %d bytes." % MOST_CHUNK
PAST_END = "That part runs past the end of the file."
BUSY = "Too many files are being sent to this link just now. Try again in a while."
SENDING = "%d files are being sent from here already: wait for one to finish." % OPEN_A_GUEST
NO_ROOM = "There is no room for this file just now. Ask the person who shared the link."
HELD_FULL = "This link has taken all it can hold for now. Ask the person who shared it."
GUESTS_FULL = "This link has taken all the names it can. Ask the person who shared it."
NOT_TAKEN = "Only photos (JPEG, PNG, TIFF) and videos (MOV, MP4) can be sent here; this file is neither."
BEHIND = "This part was not the next one: go on from the offset given."
NOT_KEPT = "This part could not be kept just now. Send it again in a moment."

_UPLOAD = re.compile(r"\A[A-Za-z0-9_-]{24}\Z")
_GUEST = re.compile(r"\A([1-9][0-9]{0,17})\.([A-Za-z0-9_-]{43})\Z")
_INSTANT = "%Y-%m-%dT%H:%M:%SZ"


class _Open(NamedTuple):
    """An unfinished upload of the home, as its note and part say: its gathering, its guest, the address it was begun
    from (accounts.address_key), its size, the bytes its part holds, and whether it is whole (received, waiting for
    the fetch job's take-in: it holds no place of a file being sent, only its bytes and its claim)."""
    gathering: int
    contributor: int
    address: object
    size: int
    held: int
    whole: bool

    def claim(self):
        """What it is yet to take of the disk: the rest of its part and take_in's copy of it; a whole one's copy alone
        (its part's bytes: none once its part is gone)."""
        return self.held if self.whole else 2 * self.size - self.held

    def holds(self):
        """The bytes it is counted for against MOST_HELD: a whole one its part's (once its part is gone it is in
        holding, gather_drop.held_bytes's), one being sent its size."""
        return self.held if self.whole else self.size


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


def incoming_folder(data_folder, gathering_id=None):
    """Where the home's drop uploads under way are written, a folder a gathering (`gathering_id`): read it only; `sweep`
    and `listed` remove the unfinished ones."""
    incoming = os.path.join(os.path.dirname(_gather_path(data_folder)), INCOMING)
    return incoming if gathering_id is None else os.path.join(incoming, str(int(gathering_id)))


def _now():
    return time.strftime(_INSTANT, time.gmtime())


def _instant(text):
    """The instant `text` (_INSTANT, as the gather file keeps one) names."""
    return datetime.datetime.strptime(text, _INSTANT).replace(tzinfo=datetime.timezone.utc)


def longest(data_folder):
    """The longest a drop link of the home of `data_folder` may stay open, from now: its drop_most_days, read now
    (security_settings; docs/plans/security-page.md, Q2)."""
    return security_settings.value("drop_most_days", accounts.file_in(data_folder))


def closes(data_folder):
    """Why a drop link's closing date is refused, made from `longest` when it is refused, so no sentence keeps a copy
    taken at import."""
    return "A drop link closes at an instant to come, within %s, written as 2026-12-31T23:59:59Z." % durations.said(
        longest(data_folder))


def _closing(data_folder, closes_at):
    """`closes_at` as the gather file keeps an instant, when it is one to come within `longest`; else
    Refused(closes())."""
    try:
        instant = _instant(closes_at)
    except (TypeError, ValueError):
        raise Refused(closes(data_folder)) from None
    now = datetime.datetime.now(datetime.timezone.utc)
    if not now < instant <= now + longest(data_folder):
        raise Refused(closes(data_folder))
    return instant.strftime(_INSTANT)


def _given(data_folder, closes):
    """Refused past the limits of whoever gives a drop link closing at `closes` (link_tokens.may_give): every drop link
    has a passcode, and shows no photo."""
    link_tokens.may_give(data_folder, _instant(closes), 0, True)


def _gathering(gathering_id):
    """`gathering_id` when it is a gathering's id, a whole number; else NotFound."""
    if not isinstance(gathering_id, int) or isinstance(gathering_id, bool) or gathering_id <= 0:
        raise NotFound(NO_GATHERING)
    return gathering_id


def _late(closes_at, at):
    """Is the instant `at` past the drop link's closing instant `closes_at`, the date the owner set? A link past it stays
    open, and a file it takes in then is marked late: only the owner's Close, or the gathering's end (which closes it:
    gatherings.end), stops it (DECISIONS 2026-12-18). At the instant itself is past it."""
    return closes_at <= at


def _open(closed_at):
    """Is a drop link open, by the instant it was closed (`closed_at`, None for none)? Until the owner's Close, or the
    gathering's end (gatherings.end), closes it: past its date too (`_late`; DECISIONS 2026-12-18)."""
    return closed_at is None


def _mark(passcode_hash):
    """What an upload's note keeps of the link it was sent by: a hash of its passcode's hash, which `make` makes anew for
    each link and `reopen` keeps, so the fetch job asks the same question of a whole upload with no DropLink."""
    return hashlib.sha256(passcode_hash.encode("utf-8")).hexdigest()


def _of_link(row, mark):
    """Is `row`, the gathering's drop link as gather_drop.link_of reads it, still the link of `mark` (`_mark`) a request
    came by, open or closed: not replaced by a new one (`make` makes each link its own passcode; `reopen` keeps it)?"""
    return row is not None and bool(row[0]) and row[1] is not None and _mark(row[1]) == mark


def _still_open(row, mark):
    """Is `row` (`_of_link`'s) still the live link of `mark`: its link, and open?"""
    return _of_link(row, mark) and _open(row[3])


# ---- the admin's ----

def make(data_folder, gathering_id, closes_at):
    """A new drop link for the gathering, its date `closes_at` (an instant to come, _INSTANT: a file taken past it is
    marked late, `_late`), open until the owner's Close or the gathering's end, behind a passcode made
    for it (PASSCODE_CHARACTERS of PASSCODE_ALPHABET), replacing the link it had: {gathering, token, path, closes_at,
    passcode}, the token and the passcode given here alone. The old link's unfinished uploads are removed. NotFound for
    no such gathering; Refused for a closing instant that cannot be, and Refused(FINISHED) for a finished gathering."""
    gathering_id = _gathering(gathering_id)
    closes = _closing(data_folder, closes_at)
    _given(data_folder, closes)
    passcode = "".join(secrets.choice(PASSCODE_ALPHABET) for _ in range(PASSCODE_CHARACTERS))
    token = secrets.token_urlsafe(TOKEN_BYTES)
    passcode_hash = accounts.hash_password(passcode)
    def made(conn):
        link = gather_drop.link_of(conn, gathering_id)
        if link is None:
            return 0
        if not gather.is_open(link[4]):
            raise Refused(FINISHED)
        return gather_drop.set_link(conn, gathering_id, link_tokens.hash_of(token), passcode_hash, closes, _now())
    if not gather.write(_gather_path(data_folder), made):
        raise NotFound(NO_GATHERING)
    remove_unfinished(data_folder, gathering_id, whole_too=True)
    return {"gathering": gathering_id, "token": token, "path": "/s/%s/drop" % token, "closes_at": closes,
            "passcode": passcode}


def listed(data_folder):
    """{links: [{gathering, library, folder, passcode, closes_at, opened_at, closed_at, live, late, guests, files,
    uploading, made_by}]}: every gathering's drop link, the newest gathering first; `live` until it is closed (the owner's Close,
    or the gathering's end), `late` for a live one past its closing instant (it takes files, each marked late);
    `uploading`, its uploads being sent (not one received whole and waiting for the fetch job); `made_by`, the account id of who made the gathering. Never a token. Unfinished uploads past PARTIAL_SECONDS are removed first."""
    sweep(data_folder)
    rows = gather.read(_gather_path(data_folder), gather_drop.links, [])
    sending = [upload.gathering for upload in _unfinished(data_folder) if not upload.whole]
    now = _now()
    return {"links": [{"gathering": row[0], "library": row[1], "folder": row[2], "passcode": bool(row[3]),
                       "closes_at": row[4], "opened_at": row[5], "closed_at": row[6], "live": _open(row[6]),
                       "late": _open(row[6]) and _late(row[4], now),
                       "guests": row[7], "files": row[8], "uploading": sending.count(row[0]),
                       "made_by": row[9]}
                      for row in rows]}


def close(data_folder, gathering_id):
    """Close the gathering's drop link now: from the next request its every route answers 410, its uploads being sent are
    removed, and a file whose last chunk lands meanwhile is refused, unless its whole mark was written first (`_whole`:
    in a write of the gather file, so one or the other). The whole ones, each guest told "Sent.", are left for the fetch
    job's take-in, which admits them by their link's mark (`_admitted`): every one reaches the review (DECISIONS
    2026-12-31). {changed: 0 or 1, removed: the uploads being sent removed, taking_in: the whole ones left to be taken
    in (`waiting_in`), for the caller to ask the take-in of}. NotFound for no link."""
    gathering_id = _gathering(gathering_id)
    def closed(conn):
        if not (gather_drop.link_of(conn, gathering_id) or (False,))[0]:
            raise NotFound(NO_LINK)
        return gather_drop.close(conn, gathering_id, _now())
    changed = gather.write(_gather_path(data_folder), closed)
    removed = remove_unfinished(data_folder, gathering_id, whole_too=False)
    return {"changed": changed, "removed": removed, "taking_in": waiting_in(data_folder, gathering_id)}


def reopen(data_folder, gathering_id, closes_at=None):
    """Open the gathering's drop link again under its token and passcode, its date `closes_at` (None: the date it had,
    which must be to come: one it would be past at once, `_late`, is refused). {changed: 1}. NotFound for no link; Refused(CLOSED_ALREADY) for no new instant past
    the old one; Refused(FINISHED) for a finished gathering."""
    gathering_id = _gathering(gathering_id)
    closes = None if closes_at in (None, "") else _closing(data_folder, closes_at)

    def opened(conn):
        link = gather_drop.link_of(conn, gathering_id)
        if not (link or (False,))[0]:
            raise NotFound(NO_LINK)
        if not gather.is_open(link[4]):
            raise Refused(FINISHED)
        until = closes or link[2]
        if _late(until, _now()):
            raise Refused(CLOSED_ALREADY)
        _given(data_folder, until)
        return gather_drop.reopen(conn, gathering_id, until, _now())
    return {"changed": gather.write(_gather_path(data_folder), opened)}


# ---- the guest's ----

def lookup(data_folder, token, address):
    """The live DropLink `token` opens, asked from `address`: one past its closing instant too (`_late`). NotFound for a
    token no link has, counted against the address, TooMany while it is refused (share_links.unknown); Ended for a link
    closed (the owner's Close, or the gathering's end) or one with no passcode (no make writes one: it fails closed, since
    share_links.let_in lets anyone into such a link)."""
    row = None
    if share_links.is_token(token):
        row = gather.read(_gather_path(data_folder),
                          lambda cursor: gather_drop.by_token_hash(cursor, link_tokens.hash_of(token)))
    if row is None:
        share_links.unknown(data_folder, address)
    gathering_id, passcode_hash, closes_at, closed_at = row
    if passcode_hash is None or not _open(closed_at):
        raise share_links.Ended(link_tokens.ENDED)
    return DropLink(("drop", gathering_id), gathering_id, passcode_hash, closes_at)


def about(link):
    """What the guest's page is told of the live `link`: that it asks a passcode (every link does), its date
    (`closes_at`) and whether it is past it now (`late`: the files sent are still taken, marked late), and how files are
    sent: in parts of `chunk`, at most `at_once` at a time (OPEN_A_GUEST). Nothing of the gathering, its folder or its
    library."""
    return {"passcode": True, "closes_at": link.closes_at, "late": _late(link.closes_at, _now()), "chunk": MOST_CHUNK,
            "most_bytes": MOST_FILE, "at_once": OPEN_A_GUEST}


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
    their uploads are begun with. Refused for a name that cannot be one (accounts.display_name_refusal), and past
    MOST_GUESTS guests the gathering's drop link took since it was made or opened again, asked in the write that adds
    this one (GUESTS_FULL); TooMany past GUESTS_PER_ADDRESS or GUESTS_PER_LINK."""
    refusal = accounts.display_name_refusal(name)
    if refusal is not None:
        raise Refused(refusal)
    _admit(data_folder, link, address, GUESTS_PER_ADDRESS, GUESTS_PER_LINK, "drop guests")
    secret = share_links.home_secret(data_folder, make=True)

    def added(conn):
        if gather_drop.guests(conn, link.gathering_id) >= MOST_GUESTS:
            raise Refused(GUESTS_FULL)
        return gather.add_contributor(conn, link.gathering_id, name.strip(), gather_drop.SOURCE, _now())
    contributor_id = gather.write(_gather_path(data_folder), added)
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
        names = os.listdir(incoming_folder(data_folder, gathering_id))   # unbounded: the home's own folder, not a photo's
    except FileNotFoundError:
        return []
    return [name[:-len(META)] for name in names if name.endswith(META)]


def _write_whole(path, value):
    part = path + ".new"
    with open(part, "w", encoding="utf-8") as handle:   # unbounded: the home's own folder, not a photo's
        json.dump(value, handle)
        handle.flush()
        os.fsync(handle.fileno())
    _when_let_go(lambda: os.replace(part, path))


def _when_let_go(act):
    """act(), done again while another thread or program holds its note (PermissionError on Windows: every begin and
    chunk reads every note of the home while a last chunk writes its own over and the fetch job removes those it took
    in), for at most NOTE_HELD_SECONDS; then Unavailable(NOT_KEPT) (503: asked again)."""
    deadline = time.monotonic() + NOTE_HELD_SECONDS
    while True:
        try:
            return act()
        except PermissionError as problem:
            if time.monotonic() >= deadline:
                raise Unavailable(NOT_KEPT) from problem
        time.sleep(0.01)   # a reader's or a writer's moment, within the deadline above


def _unfinished(data_folder):
    """[_Open] of every unfinished upload of the home: not one whose DONE note says it is taken in, its files being
    removed (it is in holding, gather_drop.held_bytes's)."""
    found = []
    for gathering in _gatherings(data_folder):
        folder = incoming_folder(data_folder, gathering)
        for upload in _uploads(data_folder, gathering):
            meta = _read_meta(os.path.join(folder, upload + META))
            if meta is not None and not _held(os.path.join(folder, upload + DONE)):   # finished or removed since listed
                found.append(_Open(gathering, meta["contributor"], meta["address"], meta["size"],
                                   _held(os.path.join(folder, upload + PART)), bool(meta.get("whole"))))
    return found


def _gatherings(data_folder):
    try:
        names = os.listdir(incoming_folder(data_folder))   # unbounded: the home's own folder, not a photo's
    except FileNotFoundError:
        return []
    return [int(name) for name in names if name.isascii() and name.isdigit()]


def _room_for(data_folder, folder, unfinished, size=0, refusal=Refused):
    """`refusal`(NO_ROOM) unless the disk holding `folder` keeps ROOM free once every upload of `unfinished`
    (_unfinished's) and one more of `size` have written the rest of their parts and take_in its copy of each."""
    claimed = sum(upload.claim() for upload in unfinished) + 2 * size
    if shutil.disk_usage(folder).free < claimed + ROOM:   # unbounded: the home's own folder, not a photo's
        raise refusal(NO_ROOM)


_begin_guard = threading.Lock()   # an upload's place counted and claimed at once (MOST_OPEN, OPEN_*, MOST_HELD, ROOM)


def begin(data_folder, link, token, guest, name, size, address):
    """An upload begun by `guest` (welcome's) of a file named `name` of `size` bytes: {upload, offset: 0, chunk}. The
    name is kept without the characters a name may not hold (accounts.shown_only: control characters, bidi marks).
    Refused for a guest not given here, a size of none or past MOST_FILE, a name that is none, past MOST_HELD at the
    link (HELD_FULL), or no ROOM left on the disk once every upload open is whole and copied (NO_ROOM); TooMany past
    UPLOADS_PER_ADDRESS, UPLOADS_PER_LINK, OPEN_A_GUEST uploads being sent by the guest or OPEN_AN_ADDRESS from the
    address (SENDING), or MOST_OPEN at the link (BUSY): a whole one waiting for the fetch job's take-in is counted in
    MOST_HELD and the disk's claims, never as a file being sent. Uploads no chunk reached for PARTIAL_SECONDS are freed
    first."""
    contributor_id = _guest(data_folder, link, token, guest)
    if not isinstance(size, int) or isinstance(size, bool) or size > MOST_FILE:
        raise Refused(TOO_BIG)
    if size <= 0:
        raise Refused(EMPTY)
    name = accounts.shown_only(name) if isinstance(name, str) else None
    if name is None or not name.strip() or len(name) > MOST_NAME:
        raise Refused(NAME)
    _admit(data_folder, link, address, UPLOADS_PER_ADDRESS, UPLOADS_PER_LINK, "drop uploads")
    folder = incoming_folder(data_folder, link.gathering_id)
    os.makedirs(folder, exist_ok=True)
    asker = accounts.address_key(address)
    with _begin_guard:
        sweep(data_folder)
        unfinished = _unfinished(data_folder)
        here = [upload for upload in unfinished if upload.gathering == link.gathering_id]
        sending = [upload for upload in here if not upload.whole]   # a whole one is received: no file being sent
        if (sum(upload.contributor == contributor_id for upload in sending) >= OPEN_A_GUEST
                or sum(upload.address == asker for upload in sending) >= OPEN_AN_ADDRESS):
            raise share_links.TooMany(SENDING)
        if len(sending) >= MOST_OPEN:
            raise share_links.TooMany(BUSY)
        held = gather.read(_gather_path(data_folder), lambda cursor: gather_drop.held_bytes(cursor, link.gathering_id), 0)
        if held + sum(upload.holds() for upload in here) + size > MOST_HELD:
            raise Refused(HELD_FULL)
        _room_for(data_folder, folder, unfinished, size)
        upload = secrets.token_urlsafe(18)
        _write_whole(os.path.join(folder, upload + META), {"gathering": link.gathering_id, "contributor": contributor_id,
                                                           "address": asker, "size": size, "name": name})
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
    """The upload note at `path`, None when there is none; one held as it is written over or removed is read again
    (`_when_let_go`)."""
    def read():
        try:
            with open(path, encoding="utf-8") as handle:   # unbounded: the home's own folder, not a photo's
                return json.load(handle)
        except FileNotFoundError:
            return None
    return _when_let_go(read)


def _held(part):
    try:
        return os.path.getsize(part)   # unbounded: the home's own folder, not a photo's
    except FileNotFoundError:
        return 0


def progress(data_folder, link, upload):
    """{offset, size, done}: where `upload` stands, to go on from after a cut, and `taking_in` once it is whole and the
    fetch job is to take it in (`_taking_in`). NotFound for no such upload of the link."""
    base = _base(data_folder, link, upload)
    meta = _read_meta(base + META)
    if meta is not None and meta.get("gathering") == link.gathering_id:
        if meta.get("whole"):
            return _taking_in(meta)
        return {"offset": _held(base + PART), "size": meta["size"], "done": False}
    done = _read_meta(base + DONE)
    if done is not None and done.get("gathering") == link.gathering_id:
        return {"offset": done["size"], "size": done["size"], "done": True}
    raise NotFound(NO_UPLOAD)


def _base(data_folder, link, upload):
    if not isinstance(upload, str) or not _UPLOAD.match(upload):
        raise NotFound(NO_UPLOAD)
    return os.path.join(incoming_folder(data_folder, link.gathering_id), upload)


def _open_until(data_folder, link):
    """The closing instant of the live `link`, read now, while it is still the gathering's open link (past that instant
    too); None once it is closed (the owner's Close, or the gathering's end), made again (`make`) or gone."""
    row = gather.read(_gather_path(data_folder), lambda cursor: gather_drop.link_of(cursor, link.gathering_id))
    return row[2] if _still_open(row, _mark(link.passcode_hash)) else None


def receive(data_folder, link, upload, offset, data, address):
    """`data`, the part of `upload` at `offset`, appended to it: {offset, size, done}, and `taking_in` once it is whole:
    its first look taken (`_first_look`) and its note marked whole, late when this, its last chunk, was taken past the
    link's closing instant, for the fetch job to take in (`take_in_whole`), never this request. A chunk of a whole one
    is answered the same, never Behind while the fetch job holds it. Behind (409) for another offset than the part
    holds, or while another request writes the upload; Refused for a part past MOST_CHUNK or past the file's end, or a
    whole file whose first look finds no kind the library takes (removed); Unavailable (503: sent again) for no ROOM left
    on the disk once every upload open is whole and copied (NO_ROOM: the part kept, to go on from), or a part or note
    not read or written just now; NotFound for no such upload; Ended for a link closed meanwhile (the upload removed);
    TooMany past CHUNKS_PER_ADDRESS or CHUNKS_PER_LINK."""
    base = _base(data_folder, link, upload)
    if len(data) > MOST_CHUNK:
        raise Refused(CHUNK)
    _admit(data_folder, link, address, CHUNKS_PER_ADDRESS, CHUNKS_PER_LINK, "drop chunks")
    told = _read_meta(base + META)
    if told is not None and told.get("gathering") == link.gathering_id and told.get("whole"):
        return _taking_in(told)
    if not _take(upload):
        raise Behind(_held(base + PART))
    try:
        if _open_until(data_folder, link) is None:
            _remove(base)
            raise share_links.Ended(link_tokens.ENDED)
        meta = _read_meta(base + META)
        if meta is None or meta.get("gathering") != link.gathering_id:
            return progress(data_folder, link, upload)
        if meta.get("whole"):
            return _taking_in(meta)
        part, size = base + PART, meta["size"]
        held = _held(part)
        if offset != held:
            raise Behind(held)
        if held + len(data) > size:
            raise Refused(PAST_END)
        if data:
            _room_for(data_folder, os.path.dirname(part), _unfinished(data_folder), refusal=Unavailable)
            try:
                _append(part, held, data)
            except OSError as problem:
                raise Unavailable(NOT_KEPT) from problem
        closes_at = _open_until(data_folder, link)
        if closes_at is None:
            _remove(base)
            raise share_links.Ended(link_tokens.ENDED)
        if held + len(data) < size:
            return {"offset": held + len(data), "size": size, "done": False}
        # Late by the instant its last chunk is taken, under the date the link has then, not its first: the file
        # arrives when it is whole, so one begun before the date and finished after it arrives late (the owner's
        # decision: "begun before or after it"), and a guest cannot keep a file early by beginning it early.
        return _whole(data_folder, link, base, meta, _late(closes_at, _now()))
    finally:
        _let_go(upload)


def _whole(data_folder, link, base, meta, late):
    """The upload at `base` whole: its first look taken on this request, then its note marked whole for the fetch job, in
    a write of the gather file that finds `link` still the gathering's open link (`_still_open`): of a Close, a make or
    the gathering's end and this last chunk at once, the first write wins, so its guest is told "Sent." only for a file
    the take-in admits (`_admitted`), else Ended and none of it kept. The one writer of a whole mark."""
    try:
        with open(base + PART, "rb") as handle:   # unbounded: the home's own folder, not a photo's
            looked = _first_look(handle, handle.seek(0, 2), meta["name"])
    except OSError as problem:   # the part could not be read just now: it stays, and its last part sent again ends it
        raise Unavailable(NOT_KEPT) from problem
    if looked is None:
        _remove(base)
        raise Refused(NOT_TAKEN)
    mark = _mark(link.passcode_hash)
    whole = dict(meta, whole=True, late=late, link=mark)

    def marked(conn):   # the gather file's write lock, the machine's: an install's second process waits on it too
        if not _still_open(gather_drop.link_of(conn, link.gathering_id), mark):
            return False
        _write_whole(base + META, whole)
        return True
    try:
        still_open = gather.write(_gather_path(data_folder), marked)
    except OSError as problem:   # the note could not be written just now: its last part sent again ends it
        raise Unavailable(NOT_KEPT) from problem
    if not still_open:
        _remove(base)
        raise share_links.Ended(link_tokens.ENDED)
    return _taking_in(whole)


def _taking_in(meta):
    """What a guest is told of an upload whole and being taken in: its file received, nothing of what is found in it."""
    return {"offset": meta["size"], "size": meta["size"], "done": True, "taking_in": True}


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
    """(the candidate's kind, 'photo' or 'video', the name it is taken in under) of the whole file at `path`, by its bytes
    alone: its format by containers.format_of, then its header read whole, a bounded number of reads whatever the file
    holds (never a walk of each box or segment of a file a stranger sent; a JPEG's end looked for at most
    MOST_FILE / _SCAN reads, as a file sent here is at most MOST_FILE). Photos: a JPEG whose markers reach its first
    scan within MOST_SEGMENTS, its frame within MOST_PIXELS, its end (EOI) after the scan; a PNG whose IHDR is whole
    and within MOST_LOSSLESS_PIXELS and that ends with its IEND; a TIFF whose first IFD lies whole in the file and says its
    width and length (ImageWidth, ImageLength) within MOST_LOSSLESS_PIXELS, sent as a .tif or .tiff (another name over a TIFF's bytes is a camera's raw file, which the library takes as no photo). A video: a
    MOV or MP4 whose ftyp names no HEIF brand (containers.HEIF_BRANDS) and whose movie box, among its first MOST_BOXES boxes, holds
    a track among its first MOST_BOXES. The sent name keeps its ending when it is one of the kind's (containers.ENDINGS), else is
    given the kind's. None for any other file: a HEIC or HEIF sequence, a file of any other format, one cut short, a
    header past the file's end. Raises the OSError of a read that failed."""
    with open(path, "rb") as handle:   # unbounded: the home's own folder, not a photo's
        size = handle.seek(0, 2)
        found, start = _first_look(handle, size, sent_name) or (None, b"")
        stem, ending = os.path.splitext(os.path.basename(sent_name))
        if found == "jpeg" and _jpeg_whole(handle, size):
            kind, endings = "photo", containers.ENDINGS["jpeg"]
        elif found == "png" and _png_whole(handle, size):
            kind, endings = "photo", containers.ENDINGS["png"]
        elif found == "tiff" and _tiff_whole(handle, size, start):
            kind, endings = "photo", containers.ENDINGS["tiff"]
        elif found == "clip" and _clip_whole(handle, size):
            kind, endings = "video", containers.ENDINGS[containers.head_kind(_at(handle, 0, containers.HEAD))]
        else:
            return None
    if ending.lower() in endings:
        return kind, stem + ending
    return kind, (stem or kind) + endings[0]


def _first_look(handle, size, sent_name):
    """(its format, its first bytes) of the whole file open in `handle`, of `size` bytes, sent as `sent_name`, by a first
    look at its bytes in a few small reads: containers.format_of's, a TIFF's only under one of its endings (another name
    over a TIFF's bytes is a camera's raw file), a clip's only when its ftyp names no HEIF brand; None for any other.
    The last chunk's request asks it, and kind_of before its deeper checks."""
    start = _at(handle, 0, containers.START)
    found = containers.format_of(start)
    ending = os.path.splitext(os.path.basename(sent_name))[1].lower()
    if found == "tiff" and ending not in containers.ENDINGS["tiff"]:
        return None
    if found == "clip" and not _no_heif_brand(handle, size):
        return None
    return (found, start) if found is not None else None


def _at(handle, offset, count):
    handle.seek(offset)
    return handle.read(count)


def _jpeg_whole(handle, size):
    """Does the JPEG open in `handle` decode: its markers reach its first scan within MOST_SEGMENTS, each whole, its
    frame header says at most MOST_PIXELS, and its end (EOI) lies after the scan -- the file's last two bytes, or
    found further on (a phone's motion photo keeps its clip after the end), read _SCAN bytes at a time: at most
    MOST_FILE / _SCAN reads, once, when the file is whole."""
    offset, pixels, scan = 2, 0, None
    for _walked in range(MOST_SEGMENTS):
        head = _at(handle, offset, 4)
        if len(head) < 2 or head[0] != 0xFF:
            return False
        marker = head[1]
        if marker == 0xFF:                                  # a fill byte before a marker
            offset += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:      # a marker with no length
            offset += 2
            continue
        length = int.from_bytes(head[2:4], "big") if len(head) == 4 else 0
        if marker == 0xD9 or length < 2 or offset + 2 + length > size:
            return False
        if marker in _FRAMES:
            frame = _at(handle, offset + 4, 5)
            pixels = int.from_bytes(frame[1:3], "big") * int.from_bytes(frame[3:5], "big") if len(frame) == 5 else 0
        offset += 2 + length
        if marker == 0xDA:
            scan = offset
            break
    if scan is None or not 0 < pixels <= MOST_PIXELS:
        return False
    if _at(handle, size - 2, 2) == _JPEG_END:
        return True
    while scan < size:
        block = _at(handle, scan, _SCAN + 1)
        if _JPEG_END in block:
            return True
        scan += _SCAN
    return False


def _png_whole(handle, size):
    """Does the PNG open in `handle` decode: its IHDR whole (its CRC right), of at most MOST_LOSSLESS_PIXELS, and its
    last chunk its IEND?"""
    head = _at(handle, 8, 25)
    if len(head) < 25 or not head.startswith(_PNG_HEADER) or zlib.crc32(head[4:21]) != int.from_bytes(head[21:], "big"):
        return False
    pixels = int.from_bytes(head[8:12], "big") * int.from_bytes(head[12:16], "big")
    return 0 < pixels <= MOST_LOSSLESS_PIXELS and size >= 8 + 25 + 12 and _at(handle, size - 12, 12) == _PNG_END


def _tiff_whole(handle, size, start):
    """Does the TIFF open in `handle` hold its first IFD whole within the file, saying its ImageWidth and ImageLength
    (one SHORT or LONG each) of at most MOST_LOSSLESS_PIXELS? The IFD is read in one read (at most 65535 entries of 12 bytes)."""
    order, first = containers.tiff_head(start)
    big = "little" if order == "<" else "big"
    count = _at(handle, first, 2) if first >= 8 else b""
    entries = int.from_bytes(count, big) if len(count) == 2 else 0
    table = _at(handle, first + 2, 12 * entries) if entries else b""
    sides = {}
    for at in range(0, len(table) - 11, 12):
        tag, kind = int.from_bytes(table[at:at + 2], big), int.from_bytes(table[at + 2:at + 4], big)
        if tag in _TIFF_SIDES and kind in (3, 4) and int.from_bytes(table[at + 4:at + 8], big) == 1:
            sides[tag] = int.from_bytes(table[at + 8:at + (10 if kind == 3 else 12)], big)
    pixels = sides[256] * sides[257] if len(sides) == 2 else 0
    return 0 < pixels <= MOST_LOSSLESS_PIXELS and first + 2 + 12 * entries + 4 <= size


def _box(handle, offset, end, wanted):
    """(its body's offset, its end) of the first box of type `wanted` among those from `offset` to `end`, walking at
    most MOST_BOXES headers; None for none: a header not whole, a box running past `end`, or MOST_BOXES walked first."""
    for _walked in range(MOST_BOXES):
        head = _at(handle, offset, 16) if offset + 8 <= end else b""
        if len(head) < 8:
            return None
        length, kind, header = int.from_bytes(head[:4], "big"), head[4:8], 8
        if length == 1:
            length, header = (int.from_bytes(head[8:16], "big"), 16) if len(head) == 16 else (0, 16)
        elif length == 0:                                   # the last box, to the end
            length = end - offset
        if length < header or offset + length > end:
            return None
        if kind == wanted:
            return offset + header, offset + length
        offset += length
    return None


def _no_heif_brand(handle, size):
    """Does the box file open in `handle` have an ftyp naming no HEIF brand (containers.HEIF_BRANDS)?"""
    ftyp = _box(handle, 0, size, b"ftyp")
    if ftyp is None:
        return False
    named = _at(handle, ftyp[0], min(ftyp[1] - ftyp[0], 4 * MOST_BOXES))
    return not containers.brands_of(named) & containers.HEIF_BRANDS


def _clip_whole(handle, size):
    """Is the box file open in `handle`, its ftyp naming no HEIF brand (`_first_look`), a clip: a track (trak) in its
    movie box?"""
    movie = _box(handle, 0, size, b"moov")
    return movie is not None and _box(handle, movie[0], movie[1], b"trak") is not None


def waiting(data_folder):
    """The ids of the home's gatherings holding whole uploads not yet taken in: a drain or a crash before the fetch job's
    pass, taken in by the next (tagpup.services.gather_fetch.left_unsettled)."""
    return [gathering for gathering in _gatherings(data_folder) if waiting_in(data_folder, gathering)]


def waiting_in(data_folder, gathering_id):
    """How many whole uploads of the gathering wait for the fetch job's take-in (`_whole_note`), each guest told "Sent.":
    what a Close leaves to reach the review, and what a Finish waits for (tagpup.services.gatherings.end)."""
    folder = incoming_folder(data_folder, gathering_id)
    return sum(_whole_note(os.path.join(folder, upload), gathering_id) is not None
               for upload in _uploads(data_folder, gathering_id))


def _whole_note(base, gathering_id):
    """The note of the whole upload at `base` of the gathering waiting for its take-in, or None for one not whole, gone
    or left without its part (`_waiting`)."""
    meta = _read_meta(base + META)
    return meta if meta is not None and meta.get("gathering") == gathering_id and _waiting(meta, base) else None


def _waiting(meta, base):
    """Is the upload of `meta` at `base` whole and waiting for the fetch job's take-in: marked whole, its part there? A
    whole note left without its part (its take-in's or its refusal's remove met another program holding the note open)
    is settled: the sweep removes it as it does any upload left."""
    return meta is not None and bool(meta.get("whole")) and _held(base + PART) > 0


def take_in_whole(data_folder, gathering_id, stopping):
    """Take in each whole upload of the gathering that no request holds, until `stopping()` says stop: the fetch job's,
    on its thread, before each settle and fetch of the gathering (tagpup.services.gather_fetch), never a request's.
    Each: kind_of, then gather_import.take_in, marked late as its note says, its candidate added only while the link
    the note marks is still the gathering's link, open or closed since (take_in's `admit`), then its part removed and a
    DONE note kept. One whose header does not decode, or whose link was made again, is removed; one that cannot be read or
    copied just now is left whole for the next pass, and the log says so. The number taken in new."""
    taken_in = 0
    for upload in _uploads(data_folder, gathering_id):
        if stopping():
            break
        if _take(upload):
            try:
                taken_in += _take_in(data_folder, gathering_id, os.path.join(incoming_folder(data_folder, gathering_id),
                                                                             upload))
            finally:
                _let_go(upload)
    if taken_in:
        logger.info("Gathering %d: %d whole drop upload(s) taken in", gathering_id, taken_in)
    return taken_in


def _take_in(data_folder, gathering_id, base):
    part = base + PART
    try:
        meta = _whole_note(base, gathering_id)
        if meta is None:   # still being sent, taken in by a pass before, or left without its part
            return 0
        found = kind_of(part, meta["name"])
        if found is not None:
            with open(part, "rb") as stream:   # unbounded: the home's own folder, not a photo's
                taken = gather_import.take_in(_gather_path(data_folder), gathering_id, meta["contributor"],
                                              gather_drop.SOURCE, stream, found[1], found[0], late=meta["late"],
                                              admit=lambda conn: _admitted(conn, gathering_id, meta["link"]))
            if not taken.refused:   # a DONE note not written: the next pass takes it in once (the same bytes)
                _write_whole(base + DONE, {"gathering": gathering_id, "size": meta["size"]})
    except (OSError, Unavailable):   # its note, its part or the holding area's write: it stays whole for the next
        # pass, and the pass goes on to the next upload
        logger.warning("A whole drop upload of gathering %d was not taken in just now: left for the next pass",
                       gathering_id, exc_info=True)
        return 0
    if found is None or taken.refused:
        logger.info("A whole drop upload of gathering %d was not taken (%s): removed", gathering_id,
                    "its header does not decode" if found is None else taken.refused)
        _remove(base)
        return 0
    _remove(base, keep_done=True)
    return int(bool(taken.details["new"]))


def _admitted(conn, gathering_id, mark):
    """take_in's `admit` for a guest's file: None while the link of `mark` (`_mark`) is still the gathering's link, open
    or closed since, in the write that adds the candidate: its note was marked whole only while that link was open
    (`_whole`), so a Close keeps it, and a make that lands while the file is copied into holding takes nothing (take_in
    refuses an ended gathering itself); else ENDED."""
    return None if _of_link(gather_drop.link_of(conn, gathering_id), mark) else link_tokens.ENDED


def _remove(base, keep_done=False):
    """Remove the upload's files at `base`, its note first, so one cut off part way leaves no note but a part (or a DONE
    note) the sweep removes. One held open is removed once let go (`_when_let_go`: a request reading every note); one
    another program holds open longer (an antivirus, a backup) is left for the sweep, and the log says so: a whole note
    left without its part waits for nothing (`_waiting`)."""
    for ending in (META, PART) + (() if keep_done else (DONE,)):
        try:
            _when_let_go(functools.partial(_unlink, base + ending))
        except Unavailable:
            logger.warning("A drop upload's %s file is held open by another program: left for the sweep", ending)


def _unlink(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def remove_unfinished(data_folder, gathering_id, whole_too):
    """Remove the gathering's unfinished uploads that no request is writing nor the fetch job taking in, after the write
    that ended its link (one being written removes itself when it finds its link closed): the whole ones too when
    `whole_too` (`make`, gatherings.end: one being taken in is refused by take_in's `admit`), else only the ones being
    sent (`close`: a whole one is left for its take-in). Whole is asked of each note once it is held (`_waiting`, as the
    sweep asks it), so a last chunk's mark landing before is seen. One whose note another program holds open past
    NOTE_HELD_SECONDS is left for the sweep and the log says so, never a failed Close or Finish. The number removed."""
    removed = 0
    for upload in _uploads(data_folder, gathering_id):
        if _take(upload):
            try:
                base = os.path.join(incoming_folder(data_folder, gathering_id), upload)
                if whole_too or not _waiting(_read_meta(base + META), base):
                    _remove(base)
                    removed += 1
            except Unavailable:
                logger.warning("A drop upload's note of gathering %d is held open: left for the sweep", gathering_id)
            finally:
                _let_go(upload)
    return removed


def sweep(data_folder):
    """Remove every upload, finished or not, no chunk has reached for PARTIAL_SECONDS (its note's and its part's last
    write) and no request is writing, and so free its place and its claim; never a whole one waiting with its part
    (`_waiting`), which leaves by its take-in (`take_in_whole`) or its link's end. The number of unfinished ones
    removed."""
    incoming, removed = incoming_folder(data_folder), 0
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
            base = os.path.join(folder, upload)
            if touched < stale and _take(upload):
                try:
                    meta = _read_meta(base + META)
                    if _waiting(meta, base):
                        continue
                    removed += meta is not None
                    _remove(base)
                finally:
                    _let_go(upload)
    return removed
