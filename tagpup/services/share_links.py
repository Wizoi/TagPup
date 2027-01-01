"""Public links: anyone holding a link sees one collection's photos as stripped pictures, and nothing else of the library
(docs/plans/public-share-links.md, cut 1).

A link is made by the admin (the routes ask it: tagpup.web.auth.NEEDS) of a collection of their own, and **frozen**:
`make` asks the one resolver, collections.photo_ids, with the library's hidden tag withheld, and keeps the photos among
them (no clip: cut 3's), each id with its document id, as the link's items 1, 2, ... in the home's collections file
(tagpup.store.share_links). Its token is HMAC-SHA256 of its id and made_at under the home's link secret (32 random
bytes in a file beside the collections file, made by the first make: store.secret_in), base64url, and stored as its
SHA-256: a lookup is by that hash, and the admin who made it may be given its address again (`link_tokens.address`; the plan's
decision B-1, which can be flipped by giving tokens random again). Revoke and a new link give a new id, so a new
address; Update link keeps it. A link ends when it expires (EXPIRY_DAYS,
default_days) or is revoked, by `revoke` or by its collection deleted (tagpup.store.collections.delete, in the same
transaction); an ended link answers Ended (410), a token no link has NotFound (404).

What the viewer page is told of a live link (`about`): its title, how many pictures it holds, and the name of the
person who made it when the link shows it (show_name), nothing else. Each picture comes in two sizes: the grid's
(images.PUBLIC_GRID_SIDE, `small`) and the viewer's.

Every picture asks again (`picture`): item `n` of a live link, then whether the collection still holds that photo now --
the library still has it, the library's hidden tag does not withhold it, it is still a photo item or under a folder item
(collections.holding) and its row still has the document id it was frozen with (a restored library reuses ids; a rename keeps it) -- or
NotFound, and that item's kept picture is dropped. The picture is made once for each link, item and row stamp
(photos.public_copy: at most 2,048 px, from its pixels alone; a photo written since is made again) and kept in the
collections file's folder, `shared/<link id>/` (the grid's in its `grid/`), so a second view reads no photo file; a link revoked takes its pictures
with it, and an ended link's go at its next request, or when the admin lists or makes links.

A link someone other than the admin makes ends within its home's sharer_days, holds at most SHARER_MOST photos, and past
SHARER_OPEN has a passcode (link_tokens.may_give, asked by `make` and `update`). Each link made is told to the owner's phone (alerts'
LINK_MADE_PUBLIC, its photos), after its write.

A link may carry a passcode (`make`), kept as scrypt by the sign-in's own hasher (accounts.hash_password). Its page's
data and pictures are then let in (`let_in`) only by a pass. `unlock` admits every try, right or wrong, before its
hash (accounts.admitted: PASSCODE_TRIES' 10 at one link from one address in 15 minutes), so
neither the right passcode nor a crowd of wrong ones keeps the doors' threads hashing; then checks it under the sign-in
limits' code (accounts.checked_under: PASSCODE_LIMIT's 5 wrong at one link from one address lock that address's tries
there 15 minutes, even the right one; LINK_PASSCODE_LIMIT's 25 wrong from any addresses lock it for everyone) and gives
a pass, a random token good for that link and that passcode alone for PASS_SECONDS. A pass is kept as its SHA-256 in
this process's memory, as the limits are: a restart asks the passcode again. Past MOST_PASSES live passes a new one is
refused (PASSES_FULL), never a viewer's pass let go.

A token that no link has counts against the address that sent it: UNKNOWN_LIMIT's 30 in 10 minutes refuse that address
further unknown tokens for 15 minutes (`lookup`; a live link still opens); one address is given at most PICTURE_RATE's
30 pictures a second (`picture`); both by the sign-in limits' own code (tagpup.services.accounts: failed, locked,
admitted; an IPv6 address counted by its /64).

A link holds its photos as they were when it was made until the admin presses Update link (`update`; decision 2): its
items are frozen again from what the collection holds now, under the same token and id, items numbered afresh in the
collection's order, and the kept pictures of each item whose photo changed dropped. What the collection's page tells
the admin of its link (`of_collection`) counts the photos Update link would add from the collection as the page has
just resolved it: no second resolve.
**An album's link** (docs/plans/albums.md, cut 4) is **live** (`shares.live`): made, re-hashed and revoked by
`link_tokens.keep_album_link` inside the album's own write (tagpup.services.albums), never Updated, never the collection's Share
sheet's (`of_collection`, `make`'s ONE_LIVE ask frozen links alone), until revoked (no expiry: it ends when the album goes
back to family or to a draft). It holds no items: each answer asks its album afresh (`_album`: albums.linked, the one
place a link's album and photos are read: the items its owner added, as family see them, photos not clips), so a photo
newly hidden drops at once and a folder's new photo appears, a member's addition never shows, and an album taken back,
back to family or given another link since answers Ended; item `n` is the n-th of that list, and one past its end is
NotFound. What its page is told (`about`) is built here, from the album's own fields and item numbers alone, never a
card, a person, a name, a path or a file name (decision A-2): title, description, the header's style and crop and the
header's and cover's item numbers, Slideshow and Download, and a `version` that changes with the list. A passcode
album's door may show its cover (`door`): DOOR_SIDE pixels on its longer side, made by the server, so nothing
recognisable is given before the passcode. Download (`download`, decision A-3) is one ZIP of the link's stripped pictures
(photos.pictures_zip), made as it is sent, each named by its number alone, one at a time from one address
(photos.download, the one turn both ZIP senders take).
Nothing here logs or returns a token but `make`'s answer (link_tokens.address's beside it). A link's token, address, passcode rule and kept pictures' folder are tagpup.services.link_tokens', which albums imports instead of this module, so the two never import each other.
"""
import contextlib
import datetime
import hashlib
import os
import re
import secrets
import threading
import time
from typing import NamedTuple

from tagpup.core import durations, paths
from tagpup.core import library as core_library
from tagpup.core.result import Conflict, NotFound, Refused, Unavailable
from tagpup.files import images, thumbs
from tagpup.services import accounts, albums, alerts, collections, link_tokens, photos, security_settings
from tagpup.services import settings as library_settings
from tagpup.store import collections as collections_store
from tagpup.store import share_links as store

#: The bytes of a token, and of a pass (secrets.token_urlsafe): 43 characters of the URL-safe alphabet.
TOKEN_BYTES = 32
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")
#: How long a link lives, in days, as the Share sheet offers it (None: until revoked): security_settings' fixed
#: LINK_LIFETIMES, and none. The one given unless another is chosen is the home's (default_days).
EXPIRY_DAYS = tuple(lifetime // durations.DAY for lifetime in security_settings.LINK_LIFETIMES) + (None,)
#: make's `days` when none is chosen: the home's default, read as the link is made (default_days).
UNCHOSEN = object()
#: The longest title a link may carry.
MOST_TITLE = 80
#: Unknown tokens from one address: 30 in 10 minutes refuse it for 15 minutes.
UNKNOWN_LIMIT = accounts.Limit(30, 10 * 60.0, 15 * 60.0)
#: Pictures to one address: 30 a second.
PICTURE_RATE = accounts.Limit(30, 1.0, 0.0)
#: How long one ZIP waits for turns to decode, all its pictures together: past it, one still given none is named in the
#: ZIP's note.
ZIP_WAITS_SECONDS = 300
#: The folder, in a link's pictures (link_tokens.pictures_of), of the grid's.
GRID = "grid"
#: The folder of a passcode album's door picture, beside the grid's.
DOOR = "door"

NOTHING_TO_SHARE = "This collection holds no photo to share"
NO_IDENTITY = ("This collection's photos have no document id yet, so a link cannot hold them: TagPup gives "
               "each one when it indexes their folder again")
#: What a lifetime not among EXPIRY_DAYS is refused, made from them (EXPIRY_DAYS is fixed: said once, at import).
_LASTS = [durations.said(days * durations.DAY) for days in EXPIRY_DAYS if days is not None]
HOW_LONG = "A link lasts %s or %s, or until it is revoked" % (", ".join(_LASTS[:-1]), _LASTS[-1])
TITLE = "A link's title is at most %d characters" % MOST_TITLE
NO_PICTURE = "There is no such picture"
ONE_LIVE = "This collection has a live link already: update it, or revoke it and make a new one"
CHANGED = "This album has changed since the page was opened: open it again."
NEEDS_PASSCODE = "This link needs its passcode"
WRONG_PASSCODE = "That passcode is not right"
#: Passcode tries, right or wrong, each a hash: from one address at one link.
PASSCODE_TRIES = accounts.Limit(10, 15 * 60.0, 0.0)
#: Wrong passcodes: at one link from one address, as for one login; at one link from every address, more.
PASSCODE_LIMIT = accounts.ACCOUNT_LIMIT
LINK_PASSCODE_LIMIT = accounts.Limit(25, 15 * 60.0, 15 * 60.0)
#: How long the right passcode lets a browser in, and the most live passes kept.
PASS_SECONDS = 24 * 60 * 60
MOST_PASSES = 10000
TOO_MANY = "Too many requests came from here. Try again later."
PASSES_FULL = "Too many people are viewing links just now. Try again later."
#: A passcode door's cover: so few pixels on its longer side that nothing in it can be recognised.
DOOR_SIDE = 16
#: How many link downloads the home sends at once, whatever their addresses: each makes its pictures from the photos.
LINK_DOWNLOADS = 3


def home_secret(data_folder, make=False):
    """The home's link secret (store.secret_in, beside the collections file): the key every public link's token is made
    under, and a drop link's guest words (tagpup.services.sources.drop). With `make`, made in a write of the collections
    file when it is not there yet; None when it is not there and not made."""
    place = collections_store.file_in(data_folder)
    held = store.secret_in(place)
    if held is None and make:
        held = collections_store.write(place, lambda conn: store.secret_in(place, make=True))
    return held


class Ended(Exception):
    """A link that expired or was revoked: answered 410."""


class TooMany(Exception):
    """An address refused for a while: unknown tokens for those it sent (UNKNOWN_LIMIT), pictures for asking too fast
    (PICTURE_RATE). Answered 429."""


class Closed(Exception):
    """A passcode link asked without its pass (NEEDS_PASSCODE), or a wrong passcode (WRONG_PASSCODE): answered 401."""


class Link(NamedTuple):
    """A live link, as a request for it is answered."""
    id: int
    collection_id: int
    owner: str
    library: str
    title: str
    count: int
    made_by: str
    show_name: bool
    passcode_hash: str = None
    updated_at: str = None
    live: bool = False


def _now():
    return link_tokens.now()


def _file(data_folder):
    return collections_store.file_in(data_folder)


def _held(shared):
    """Of `shared`, [(photo id, document id)] as photos.shared_photos answers them, those a link can hold: each with a
    document id (a link's item is checked by it; a photo the index has given none yet is left out). The one rule of what
    a link holds, for what it freezes (_frozen) and what Update link would add (of_collection)."""
    return [(photo_id, document) for photo_id, document in shared if document]


def _frozen(library, owner, collection_id):
    """[(photo id, document id)] a link of the collection holds now: its photos the hidden tag does not withhold, each
    with the document id its row holds (a link's item is checked by it; a photo the index has given none yet is left
    out). Refused(NOTHING_TO_SHARE) for none, Refused(NO_IDENTITY) when only photos of no document id are left."""
    shared = photos.shared_photos(library, collections.photo_ids(library, owner, collection_id,
                                                                library_settings.family_withheld(library)))
    frozen = _held(shared)
    if not frozen:
        raise Refused(NO_IDENTITY if shared else NOTHING_TO_SHARE)
    return frozen


def default_days(data_folder):
    """The lifetime, in days, a link made now in the home of `data_folder` is given unless another is chosen, read now:
    its link_default_days (security_settings, which the admin may shorten), and for whoever has a sharer's limits
    (link_tokens.limits) the lesser of it and their longest (the plan's rule across the two), the longest of
    EXPIRY_DAYS within both, so it is one the Share sheet offers and `make` takes."""
    longest = security_settings.value("link_default_days", accounts.file_in(data_folder))
    limits = link_tokens.limits(data_folder)
    if limits is not None:
        longest = min(longest, limits["days"] * durations.DAY)
    return max(days for days in EXPIRY_DAYS if days is not None and days * durations.DAY <= longest)


def lifetimes(data_folder):
    """{days, default}: the lifetimes a link may be given (EXPIRY_DAYS, None: until it is revoked) and the one given
    unless another is chosen in the home of `data_folder` (default_days), read when asked, given in the collection's
    reply (tagpup.web.collections_routes) for the Share sheet to offer and preselect, so no page keeps a copy (the
    sheet reads them from SP3b, docs/plans/security-page.md; until then it offers its own and sends its choice); a
    sharer's cap on them is link_tokens.limits'."""
    return {"days": list(EXPIRY_DAYS), "default": default_days(data_folder)}


def make(library, owner, collection_id, title="", days=UNCHOSEN, passcode=None, show_name=False):
    """{id, token, path, count, expires_at, passcode}: a new link of the owner's collection, holding the photos it holds
    now that the hidden tag does not withhold, behind `passcode` when one is given (None or "": none), naming its maker
    to its viewers only when `show_name` is True (written into the row, whatever the table's default). The token is in
    this answer and link_tokens.address's alone. Conflict(ONE_LIVE) for a collection with a live link, asked in the write
    itself, so two at once on one collection make one link. Refused past the limits of whoever makes it
    (link_tokens.may_give). `days` UNCHOSEN: the home's default now (default_days). The owner's phone is told, after
    the write (alerts.LINK_MADE_PUBLIC, its photos)."""
    if days is UNCHOSEN:
        days = default_days(library.folder)
    if days not in EXPIRY_DAYS:
        raise Refused(HOW_LONG)
    title = title.strip() if isinstance(title, str) else ""
    if len(title) > MOST_TITLE:
        raise Refused(TITLE)
    if passcode is not None and passcode != "" and (
            not isinstance(passcode, str) or not link_tokens.PASSCODE_LENGTH[0] <= len(passcode) <= link_tokens.PASSCODE_LENGTH[1]):
        raise Refused(link_tokens.PASSCODE)
    # The owner's alone, asked before anything of it is read: a member may look at it, never publish it
    # (docs/plans/shared-collections.md).
    collections.must_own(library, owner, collection_id)
    passcode_hash = accounts.hash_password(passcode) if passcode else None
    frozen = _frozen(library, owner, collection_id)
    now, place = _now(), collections.file_of(library)
    ends = now + datetime.timedelta(days=days) if days else None
    expires_at = link_tokens.text(ends) if ends else None

    def made(conn):
        if collections_store.one(conn, owner, library.file_key, collection_id) is None:
            raise NotFound(collections.NO_SUCH)   # deleted since it was read
        if store.live_of(conn, owner, library.file_key, collection_id, link_tokens.text(now)) is not None:
            raise Conflict(ONE_LIVE)
        # Counted in this write, so two at once never make one more than link_tokens.SHARER_LIVE.
        link_tokens.may_give(library.folder, ends, len(frozen), passcode_hash is not None, now,
                             live=store.live_of_maker(conn, owner, link_tokens.text(now)))
        secret = store.secret_in(place, make=True)
        share_id = store.add(conn, lambda made_id: link_tokens.hash_of(link_tokens.token_of(secret, made_id, link_tokens.text(now))), collection_id, owner,
                             link_tokens.text(now), expires_at, title, frozen, passcode_hash, show_name is True)
        return share_id, link_tokens.token_of(secret, share_id, link_tokens.text(now))
    share_id, token = collections_store.write(place, made)
    _sweep(library.folder, now)
    alerts.tell(alerts.LINK_MADE_PUBLIC, len(frozen))
    return {"id": share_id, "token": token, "path": "/s/" + token, "count": len(frozen), "expires_at": expires_at,
            "passcode": passcode_hash is not None}


def update(library, share_id, asker):
    """{added, removed, count}: the live link `share_id` that `asker` made, of a collection in `library`, frozen again from the photos the
    collection holds now that the hidden tag does not withhold (as `make` freezes them), under its same token and id:
    how many photos it holds that it did not, how many it no longer holds, and how many it holds. The kept pictures of
    each item whose photo changed are dropped. NotFound for a link of another library, another's, or none; Refused(link_tokens.ENDED) for one
    that ended (its collection deleted among them), before or while the photos were read; Refused(NOTHING_TO_SHARE),
    the link left as it was, for a
    collection that holds no photo to share now, Refused(NO_IDENTITY) for one whose photos have no document id yet: a
    photo of none is left out (_held), so `count` can be smaller than the collection; refused, the link left as it was,
    past the limits of whoever asks (link_tokens.may_give: its end, the photos it would hold, its passcode; an end past
    a longest shortened since it was made refused in link_tokens.outlasts' words, the link keeping its end). One that
    gained a photo is told to the owner's phone as `make` tells it. Two at once
    are one after the other: the second changes nothing."""
    if not link_tokens.an_id(share_id):
        raise NotFound(link_tokens.NO_SUCH)
    row = collections_store.read(collections.file_of(library), lambda cursor: store.by_id(cursor, share_id))
    if row is None or row[6] not in (library.file_key, None) or row[8] != asker or row[12]:   # an album's is live
        raise NotFound(link_tokens.NO_SUCH)
    if link_tokens.ended(row, _now()):
        raise Refused(link_tokens.ENDED)
    owner, collection_id = row[5], row[1]
    frozen = _frozen(library, owner, collection_id)
    now = _now()
    link_tokens.may_give(library.folder, datetime.datetime.fromisoformat(row[2]) if row[2] else None, len(frozen),
                         bool(row[10]), now,
                         link_tokens.NEEDS_A_NEW_LINK, too_long=link_tokens.outlasts)

    def refrozen(conn):
        if link_tokens.ended(store.by_id(conn, share_id), now):   # revoked, or its collection deleted, while the photos were read
            raise Refused(link_tokens.ENDED)
        old = store.items_of(conn, share_id)
        store.refreeze(conn, share_id, frozen, link_tokens.text(now))
        return old
    old = collections_store.write(collections.file_of(library), refrozen)
    whole = link_tokens.pictures_of(library.folder, share_id)
    for n, photo_id, document in old:
        if n > len(frozen) or frozen[n - 1] != (photo_id, document):
            thumbs.remove(whole, n)
            thumbs.remove(os.path.join(whole, GRID), n)
    was, now_held = {photo_id for _n, photo_id, _document in old}, {photo_id for photo_id, _document in frozen}
    if now_held - was:
        alerts.tell(alerts.LINK_MADE_PUBLIC, len(frozen))
    return {"added": len(now_held - was), "removed": len(was - now_held), "count": len(frozen)}


def of_collection(library, owner, collection_id, ids):
    """{id, made_at, expires_at, title, passcode, show_name, updated_at, count, new} of the newest live link of the
    owner's collection in `library`, or None: `new`, how many of `ids` -- the collection's photos as its page has just
    resolved them (collections.opened) -- Update link would add: those the link does not hold, asked again only for
    the hidden tag, for being photos, not clips, and for a document id (_held). One read of the link's photo ids; no
    second resolve."""
    def read(cursor):
        row = store.live_of(cursor, owner, library.file_key, collection_id, link_tokens.text(_now()))
        return (row, store.photo_ids_of(cursor, row[0])) if row is not None else (None, set())
    row, held = collections_store.read(collections.file_of(library), read, nothing=(None, set()))
    if row is None:
        return None
    unheld = [photo_id for photo_id in ids if photo_id not in held]
    if unheld:
        kept = collections.holding(library, owner, collection_id, unheld, library_settings.family_withheld(library))
        unheld = [photo_id for photo_id, _document in _held(photos.shared_photos(library, [i for i in unheld if i in kept]))]
    return {"id": row[0], "made_at": row[1], "expires_at": row[2], "title": row[3], "passcode": bool(row[4]),
            "show_name": bool(row[5]), "updated_at": row[6], "count": row[7], "new": len(unheld)}


def revoke(data_folder, share_id, asker=None):
    """{changed}: the link revoked, and its pictures dropped; an album's live link, its album set back to family in the
    same write (store.link_revoked). A link revoked already changes nothing. With `asker` (a
    sharer who is not the admin) only a link that login made: another's is NotFound, as none is."""
    if not link_tokens.an_id(share_id):
        raise NotFound(link_tokens.NO_SUCH)
    now = link_tokens.text(_now())

    def revoked(conn):
        row = store.by_id(conn, share_id)
        if row is None or (asker is not None and row[8] != asker):
            raise NotFound(link_tokens.NO_SUCH)
        changed = store.revoke(conn, share_id, now)
        if changed and row[12]:
            collections_store.link_revoked(conn, share_id, now)
        return changed
    changed = collections_store.write(_file(data_folder), revoked)
    thumbs.remove_all(link_tokens.pictures_of(data_folder, share_id))
    return {"changed": changed}


def listed(data_folder):
    """{shares: [{id, collection_id, collection, library, made_by, made_at, expires_at, revoked_at, title, count, passcode,
    live, paused, album}]}:
    every link of the home, newest first (the admin's view). A deleted collection's name and library are null. `paused`:
    not ended, but its maker may no longer share it (link_tokens.maker_away), so it answers 410 until they may again; not `live`.
    `album`: an album's live link: it freezes none, so its count is what it shows now (albums.linked), 0 once ended."""
    now = _now()
    rows = collections_store.read(_file(data_folder), store.every, nothing=[])
    _sweep(data_folder, now, rows)
    sharing = {}

    def paused(made_by, library):
        if (made_by, library) not in sharing:
            sharing[made_by, library] = not accounts.still_shares(accounts.file_in(data_folder), made_by, library)
        return sharing[made_by, library]
    shares = []
    for row in rows:
        open_ = row[7] is None and (row[6] is None or row[6] > link_tokens.text(now)) and row[2] is not None
        held = open_ and paused(row[4], row[3])
        count = row[9] if not row[11] else _album_count(data_folder, row) if open_ and not held else 0
        shares.append({"id": row[0], "collection_id": row[1], "collection": row[2], "library": row[3],
                       "made_by": row[4], "made_at": row[5], "expires_at": row[6], "revoked_at": row[7],
                       "title": row[8], "count": count, "passcode": bool(row[10]), "live": open_ and not held,
                       "paused": held, "album": bool(row[11])})
    return {"shares": shares}


def _album_count(data_folder, row):
    """How many photos the album's live link of `row` (store.every's) shows now: albums.linked's, as the link's page is
    told; 0 when its library is gone or the album no longer gives this link."""
    try:
        found = albums.linked(library_of(data_folder, row[3]), row[1], row[0])
    except NotFound:
        return 0
    return len(found[1]) if found is not None else 0


def _sweep(data_folder, now, rows=None):
    """The kept pictures of every link that has ended dropped (one whose collection was deleted among them)."""
    folder = os.path.join(data_folder, collections_store.FOLDER, link_tokens.PICTURES)
    if not os.path.isdir(folder):   # unbounded: the home's own folder, not a photo
        return
    if rows is None:
        rows = collections_store.read(_file(data_folder), store.every, nothing=[])
    for row in rows:
        if row[7] is not None or (row[6] is not None and row[6] <= link_tokens.text(now)) or row[2] is None:
            thumbs.remove_all(link_tokens.pictures_of(data_folder, row[0]))


def maker_of(data_folder, token_hash):
    """(id, its maker's login) of the link whose token hashes to `token_hash`, whatever its state: who a day's mark names
    (tagpup.services.usage). NotFound when no link has it."""
    row = collections_store.read(_file(data_folder), lambda cursor: store.by_hash(cursor, token_hash))
    if row is None:
        raise NotFound(link_tokens.NO_SUCH)
    return row[0], row[8]


def is_token(token):
    """Is `token` of a token's shape (TOKEN_BYTES of token_urlsafe), a public link's or a drop link's? Only one that is
    is looked up."""
    return isinstance(token, str) and bool(_TOKEN.match(token))


def unknown(data_folder, address):
    """Raise for a token no link has, asked from `address`: NotFound, counted against the address under UNKNOWN_LIMIT,
    or TooMany while the address is refused. One count for every kind of link under /s/ (a drop link's too:
    tagpup.services.sources.drop), so guessing at one kind is not a second budget."""
    key = ("share", paths.key(data_folder), accounts.address_key(address))
    if accounts.locked(key):
        raise TooMany(TOO_MANY)
    accounts.failed(key, UNKNOWN_LIMIT)
    raise NotFound(link_tokens.NO_SUCH)


def lookup(data_folder, token, address):
    """The live Link `token` opens, asked from `address`, whatever that address's lock: viewers behind one address are
    not locked out of a link they hold by a stranger beside them. NotFound for a token no link has (one not of a token's
    shape is not looked up), counted against the address, or TooMany while the address is refused; Ended for one
    expired, revoked or whose collection was deleted, or whose maker may no longer share it (link_tokens.maker_away)."""
    row = None
    if is_token(token):
        row = collections_store.read(_file(data_folder), lambda cursor: store.by_hash(cursor, link_tokens.hash_of(token)))
    if row is None:
        unknown(data_folder, address)
    if link_tokens.ended(row, _now()):
        thumbs.remove_all(link_tokens.pictures_of(data_folder, row[0]))
        raise Ended(link_tokens.ENDED)
    if link_tokens.maker_away(data_folder, row):
        raise Ended(link_tokens.ENDED)
    return Link(row[0], row[1], row[5], row[6], row[4], row[7], row[8], bool(row[9]), row[10], row[11], bool(row[12]))


_passes = {}   # a pass's SHA-256 -> (the home, the link's id, its passcode's hash then, until when: _tick's)
_passes_guard = threading.Lock()


def _tick():
    return time.monotonic()


def unlock(data_folder, link, passcode, address):
    """A new pass to the live `link` for the right `passcode` asked from `address`, or None for a link with no passcode.
    `link` is any link with an `id` and a `passcode_hash`: a public link's, or a drop link's, whose id ("drop", the
    gathering's id) no public link's number equals, so each lock and pass is its own link's alone (the one lock,
    tagpup.services.sources.drop).
    TooMany, the right passcode too, past the address's tries at the link, while the link is locked for the address
    or for everyone, or (PASSES_FULL) past MOST_PASSES live passes; Closed(WRONG_PASSCODE) for a wrong one, counted
    against both locks. A passcode longer than any is checked as an empty one."""
    if link.passcode_hash is None:
        return None
    home, asker = paths.key(data_folder), accounts.address_key(address)
    if not accounts.admitted(("passcode tries", home, link.id, asker), PASSCODE_TRIES):
        raise TooMany(TOO_MANY)
    keys = [(("passcode", home, link.id, asker), PASSCODE_LIMIT), (("passcode", home, link.id), LINK_PASSCODE_LIMIT)]
    typed = passcode if isinstance(passcode, str) and len(passcode) <= link_tokens.PASSCODE_LENGTH[1] else ""
    right = accounts.checked_under(keys, typed, link.passcode_hash)
    if right is None:
        raise TooMany(TOO_MANY)
    if not right:
        raise Closed(WRONG_PASSCODE)
    token, now = secrets.token_urlsafe(TOKEN_BYTES), _tick()
    with _passes_guard:
        if len(_passes) >= MOST_PASSES:
            for old in [old for old, kept in _passes.items() if kept[3] <= now]:
                del _passes[old]
            if len(_passes) >= MOST_PASSES:
                raise TooMany(PASSES_FULL)
        _passes[link_tokens.hash_of(token)] = (home, link.id, link.passcode_hash, now + PASS_SECONDS)
    return token


def let_in(data_folder, link, passes):
    """Nothing for a link with no passcode, or when one of `passes` (what the browser holds) is a pass to it, to its
    passcode now, not yet over; else Closed(NEEDS_PASSCODE)."""
    if link.passcode_hash is None:
        return
    held, now = (link_pass for link_pass in passes if isinstance(link_pass, str) and _TOKEN.match(link_pass)), _tick()
    wanted = (paths.key(data_folder), link.id, link.passcode_hash)
    with _passes_guard:
        for link_pass in held:
            kept = _passes.get(link_tokens.hash_of(link_pass))
            if kept is not None and kept[:3] == wanted and kept[3] > now:
                return
    raise Closed(NEEDS_PASSCODE)


def about(data_folder, link):
    """{title, count, shared_by, version}: what the viewer page shows of the live `link`, and nothing the link's options
    do not allow: `shared_by`, the display name of the person who made it, only when it shows it (show_name) and they
    still have an account; else the key is not there. `version`, for a link Update link has frozen again, a word that
    changes with each Update and says nothing of when: the page puts it in its picture addresses, so a picture a
    browser kept from before (PICTURE_SECONDS) is not shown for an item renumbered. Unavailable when the accounts file
    cannot be read. A live link's is its album's (`_album_told`)."""
    if link.live:
        return _album_told(data_folder, link)
    told = {"title": link.title, "count": link.count}
    if link.updated_at:
        told["version"] = hashlib.sha256(("%d %s" % (link.id, link.updated_at)).encode("ascii")).hexdigest()[:12]
    if link.show_name:
        person = accounts.person_by_identity(accounts.file_in(data_folder), login=link.made_by)
        if person is not None:
            told["shared_by"] = person.display_name
    return told


def library_of(data_folder, key):
    """The Library a link's collection is in, by its file key (Link.library): the data folder's file of that name.
    NotFound when it is gone."""
    library = core_library.in_home(data_folder, key)
    if library is None:
        raise NotFound(NO_PICTURE)
    return library


def _album(data_folder, link):
    """(the Library, the album {column: value, cover, header}, [(photo id, document id)] numbered from 1) of the live
    `link`, as albums.linked gives them; Ended for an album that no longer gives this link (taken back to a draft or to
    family, deleted, or another link made since: its write revoked this one, and the next lookup says so)."""
    library = library_of(data_folder, link.library)
    found = albums.linked(library, link.collection_id, link.id)
    if found is None:
        raise Ended(link_tokens.ENDED)
    return (library,) + found


def _number(held, photo_id):
    """The item number of `photo_id` among `held`, or None (no photo: an album holding none)."""
    return next((n for n, (each, _document) in enumerate(held, 1) if each == photo_id), None)


def _version(link, held):
    """A word that changes with the list of photos a live link holds, and says nothing of them."""
    return hashlib.sha256(repr((link.id, held)).encode("utf-8")).hexdigest()[:12]


def _album_told(data_folder, link):
    """{title, count, version, album: {description, header_style, header_y, header, cover, slideshow, download}}: what a
    live link's page is told, from the album's own fields and item numbers alone (decision A-2: never a card, a person,
    a name, a path or a file name). `version` changes with the list of photos, so a picture kept from before is not
    shown for an item renumbered."""
    _library, album, held = _album(data_folder, link)
    return {"title": album["title"], "count": len(held), "version": _version(link, held), "album": {
        "description": album["description"], "header_style": album["header_style"], "header_y": album["header_y"],
        "header": _number(held, album["header"]), "cover": _number(held, album["cover"]),
        "slideshow": bool(album["slideshow"]), "download": bool(album["download"])}}


def _made(data_folder, link, n, photo_id, document, small, door=False, turn=None):
    """The JPEG of item `n` (`photo_id`, frozen or resolved with `document`), an images.Copy: kept from a view before, or made now from
    its photo (`small`: the grid's; `door`: a passcode door's, DOOR_SIDE pixels). NotFound for a photo the library no
    longer has, or no longer with `document`, or whose root this machine does not place; Unavailable when its share does
    not answer, or photos.BUSY when it got no `turn`. A picture is made on a turn to decode (`turn`(what is made):
    photos.decoding bound to the asker's door and this link; None: this PC, none to wait for); one kept takes none."""
    whole = link_tokens.pictures_of(data_folder, link.id)
    folder = os.path.join(whole, DOOR) if door else os.path.join(whole, GRID) if small else whole
    try:
        row = photos.shared_row(library_of(data_folder, link.library), photo_id)
    except paths.RootsError:   # its root not placed on this machine: no picture, and nothing said of roots
        row = None
    if row is None or row[0] != document:
        for each in (whole, os.path.join(whole, GRID), os.path.join(whole, DOOR)):
            thumbs.remove(each, n)
        raise NotFound(NO_PICTURE)
    _stored, native, mtime, size, photo_size = row
    key = thumbs.short_hash(document)
    kept = thumbs.read(folder, n, key, mtime, size)
    if kept is not None:
        return images.kept_copy(kept, photo_size)
    with contextlib.nullcontext() if turn is None else turn((folder, n)):
        kept = thumbs.read(folder, n, key, mtime, size)   # made while this one waited its turn
        if kept is not None:
            return images.kept_copy(kept, photo_size)
        data = photos.public_copy(native, side=DOOR_SIDE) if door else photos.public_copy(native, small)
        try:
            thumbs.write(folder, n, key, mtime, size, data)
        except OSError:
            pass   # a folder that cannot be written costs only the keeping
        if _revoked_meanwhile(data_folder, link.id):
            thumbs.remove_all(whole)
    return data


def door(data_folder, link, address, turn=None):
    """The JPEG a passcode album's door shows behind its card: its cover at DOOR_SIDE pixels, stretched by the page, so
    nothing in it is recognisable to someone without the passcode; kept as the grid's pictures are (`_made`). TooMany past PICTURE_RATE; NotFound for a
    link that is not an album's, or an album holding nothing."""
    if not accounts.admitted(("picture", paths.key(data_folder), accounts.address_key(address)), PICTURE_RATE):
        raise TooMany(TOO_MANY)
    if not link.live:
        raise NotFound(NO_PICTURE)
    _library, album, held = _album(data_folder, link)
    n = _number(held, album["cover"])
    if n is None:
        raise NotFound(NO_PICTURE)
    return _made(data_folder, link, n, *held[n - 1], False, door=True, turn=turn)


def download(data_folder, link, address, turn=None):
    """photos.Download of one ZIP of the live `link`'s pictures as it holds them now, each as its page is given it (at
    most 2,048 px, nothing of its file: decision A-3), named by its number alone ("0007.jpg"), made as it is sent, each
    asked again just before it is made (`_still_given`): one the link no longer gives -- ended, its photo hidden or taken
    out since the ZIP began -- is named in its note (photos.NOT_INCLUDED), never sent. One made now takes a `turn` to
    decode (`_made`), asked again while there is none, ZIP_WAITS_SECONDS of waiting at most across the ZIP.
    NotFound for a link that is not an album's or whose album's Download is off; TooMany while another download from
    this address is being sent (photos.download: one at a time), or LINK_DOWNLOADS of the home's links are."""
    if not link.live:
        raise NotFound(NO_PICTURE)
    library, album, held = _album(data_folder, link)
    if not album["download"]:
        raise NotFound(NO_PICTURE)
    digits = max(4, len(str(len(held))))
    waited = 0.0

    @contextlib.contextmanager
    def within_the_wait(making):
        """`turn`, waiting no longer than the ZIP has left to wait (none left: only a turn free now)."""
        nonlocal waited
        asked, entered = time.monotonic(), False
        try:
            with turn(making, wait=max(0, ZIP_WAITS_SECONDS - waited)):
                waited, entered = waited + time.monotonic() - asked, True
                yield
        finally:
            if not entered:
                waited += time.monotonic() - asked

    def made(n, photo_id, document):
        while True:
            if not _still_given(data_folder, library, link, photo_id):
                raise NotFound(NO_PICTURE)
            try:
                return _made(data_folder, link, n, photo_id, document, False,
                             turn=None if turn is None else within_the_wait)
            except Unavailable as why:
                if str(why) != photos.BUSY or waited >= ZIP_WAITS_SECONDS:
                    raise
    pictures = [("%0*d.jpg" % (digits, n), lambda n=n, photo_id=photo_id, document=document: made(n, photo_id, document))
                for n, (photo_id, document) in enumerate(held, 1)]
    try:
        return photos.download(album["title"], photos.pictures_zip(pictures),
                               ("link", paths.key(data_folder), accounts.address_key(address)), LINK_DOWNLOADS,
                               holds=[photo_id for photo_id, _document in held])
    except Refused as why:
        raise TooMany(str(why)) from None


def _still_given(data_folder, library, link, photo_id):
    """Does the live `link` still give `photo_id` now: the link not ended, its maker still sharing, and the album still
    showing that photo to the link (albums.still_linked: no resolve of the whole album)? One read of the link's row,
    one of the album's items and one of the library."""
    row = collections_store.read(_file(data_folder), lambda cursor: store.by_id(cursor, link.id))
    if row is None or link_tokens.ended(row, _now()) or link_tokens.maker_away(data_folder, row):
        return False
    return photo_id in (albums.still_linked(library, link.collection_id, link.id, [photo_id]) or ())


def picture(data_folder, link, n, address, small=False, version=None, turn=None):
    """(the JPEG, its photo's id, whether it is the photo full-size: photos.full_size, the rule a page's copy is counted
    by) of item `n` of the live `link`, asked from `address` (`small`: the grid's): kept from a view before, or made now
    from its photo. TooMany past PICTURE_RATE; NotFound for an item the link does not have, and for a photo the collection no
    longer holds, the library no longer has or the hidden tag now withholds, or whose root this machine does not place;
    Unavailable when its share does not answer. A live link's item `n` is the n-th it holds now (`_album`): asked with
    a `version` (the page's, from `about`) the list no longer has, Conflict(CHANGED), so the page reads it again rather
    than show another photo under item `n`'s place."""
    if not accounts.admitted(("picture", paths.key(data_folder), accounts.address_key(address)), PICTURE_RATE):
        raise TooMany(TOO_MANY)
    if not isinstance(n, int) or n < 1:
        raise NotFound(NO_PICTURE)
    if link.live:
        held = _album(data_folder, link)[2]
        if version and version != _version(link, held):
            raise Conflict(CHANGED)
        if n > len(held):
            raise NotFound(NO_PICTURE)
        photo_id, document = held[n - 1]
        made = _made(data_folder, link, n, photo_id, document, small, turn=turn)
        return made, photo_id, photos.full_size(made)
    item = collections_store.read(_file(data_folder), lambda cursor: store.item(cursor, link.id, n)) \
        if n <= link.count else None
    if item is None:
        raise NotFound(NO_PICTURE)
    photo_id, document = item
    library = library_of(data_folder, link.library)
    try:
        held = photo_id in collections.holding(library, link.owner, link.collection_id, [photo_id], library_settings.family_withheld(library))
    except paths.RootsError:   # its root not placed on this machine: no picture, and nothing said of roots
        held = False
    if not held:
        thumbs.remove(link_tokens.pictures_of(data_folder, link.id), n)
        thumbs.remove(os.path.join(link_tokens.pictures_of(data_folder, link.id), GRID), n)
        raise NotFound(NO_PICTURE)
    made = _made(data_folder, link, n, photo_id, document, small, turn=turn)
    return made, photo_id, photos.full_size(made)


def _revoked_meanwhile(data_folder, share_id):
    """Was the link revoked while its picture was made? Then what was kept for it goes with it."""
    row = collections_store.read(_file(data_folder), lambda cursor: store.by_id(cursor, share_id))
    return row is None or row[3] is not None

