"""A link's token, its address, its passcode's rule and its kept pictures, and an album's live link kept inside the album's
own write: what both tagpup.services.share_links (the links themselves, the pages' answers) and tagpup.services.albums
(an album's write keeps its link) take, so neither imports the other's other half. share_links sits above albums
(routes -> share_links -> albums.linked / still_linked); albums imports this module alone of the links.

A token is HMAC-SHA256 of its link's id and made_at under the home's link secret (a file beside the collections file:
tagpup.store.share_links.secret_in), base64url, stored as its SHA-256 (`hash_of`), so the admin who made a link may be
given its address again (`address`). Nothing here logs a token; `address` alone returns one.

**A link's limits** (`may_give`; owner, 2026-12-30: "cap them"): a link someone other than the admin gives ends within
the home's sharer_days (tagpup.services.security_settings, read when it is asked: the admin may shorten it), holds at most SHARER_MOST photos, and one of more than SHARER_OPEN photos has a passcode; and that person
gives at most SHARER_LIVE frozen links at once (owner, 2026-12-31), counted by share_links.make in the write that adds
one (a link paused while its maker is away counts; drop links, another table, are not counted); the admin's, and
this PC's, have none. Every writer of a public token asks it before its link is given: share_links.make and update,
an album's link (keep_album_link), a drop link's make and reopen (tagpup.services.sources.drop). Who gives it is who
acts now (tagpup.core.actor: the person signed in, or this PC).
"""
import base64
import datetime
import hashlib
import hmac
import os

from tagpup.core import actor, durations
from tagpup.core.result import NotFound, Refused
from tagpup.files import thumbs
from tagpup.services import accounts, security_settings
from tagpup.store import collections as collections_store
from tagpup.store import share_links as store

#: The folder, in the collections file's, that keeps each link's pictures.
PICTURES = "shared"

NO_SUCH = "There is no such link"
ENDED = "This link has ended"
NO_ADDRESS = "This link's address cannot be made again here: revoke it and make a new link"
#: A passcode's length, as the Share sheet and the album editor take one.
PASSCODE_LENGTH = (6, 64)
PASSCODE = "A passcode is %d to %d characters" % PASSCODE_LENGTH
#: A passcode album's link left with the passcode it holds (keep_album_link), and what a passcode album asks without one.
KEEP = object()
PASSCODE_NEEDED = "Type a passcode for the album's link"
#: A link someone other than the admin gives (may_give): its photos, the photos past which it has a passcode; its end
#: is the home's sharer_days (sharer_days).
SHARER_MOST = 500
SHARER_OPEN = 100
SHARER_LIVE = 10
#: Refused an eleventh: no page lists a sharer's links, so it names each link's collection and library; a paused one
#: may be in a library its maker can no longer open, which the admin alone can then revoke (too_many).
TOO_MANY_LIVE = ("You have %d live links: end or revoke one first. They are of: %s. "
                 "The admin can revoke one in a library you can no longer open.")
AT_MOST = "A link you make holds at most %d photos" % SHARER_MOST
NEEDS_A_PASSCODE = "A link of more than %d photos needs a passcode" % SHARER_OPEN
#: The same of a link already given, which no writer gives a passcode: the way out (share_links.update).
NEEDS_A_NEW_LINK = NEEDS_A_PASSCODE + ": revoke this link and make a new one with a passcode"


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def text(instant):
    return instant.isoformat(timespec="seconds")


def hash_of(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def token_of(secret, share_id, made_at):
    """A link's token: HMAC-SHA256 of its id and made_at under the home's secret, base64url without padding."""
    mac = hmac.new(secret, ("%d %s" % (share_id, made_at)).encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode("ascii")


def pictures_folder(data_folder):
    """The folder keeping every public link's frozen pictures, a folder a link (pictures_of)."""
    return os.path.join(data_folder, collections_store.FOLDER, PICTURES)


def pictures_of(data_folder, share_id):
    """The folder keeping link `share_id`'s pictures."""
    return os.path.join(pictures_folder(data_folder), str(share_id))


def ended(row, instant):
    """Has the link of `row` (store.by_hash's) ended at `instant`?"""
    _id, _collection, expires_at, revoked_at = row[:4]
    return revoked_at is not None or (expires_at is not None and expires_at <= text(instant)) or row[5] is None


def too_many(live):
    """TOO_MANY_LIVE of `live`, [(collection name, library file key)] as store.live_of_maker gives them."""
    return TOO_MANY_LIVE % (len(live), ", ".join("%s (%s)" % (name, os.path.splitext(key)[0]) for name, key in live))


def sharer_days(data_folder):
    """The longest a link someone other than the admin gives may last, in the home of `data_folder`, now
    (security_settings' sharer_days, which the admin may shorten: docs/plans/security-page.md, Q2)."""
    return security_settings.value("sharer_days", accounts.file_in(data_folder))


def ends_within(data_folder):
    """Why a sharer's link past sharer_days is refused, made from the value when it is refused, so no sentence keeps a
    copy taken at import."""
    return "A link you make ends within %s" % durations.said(sharer_days(data_folder))


def outlasts(data_folder):
    """Why Update link is refused on a sharer's link made before the admin shortened sharer_days, whose end lies past
    the longest now: it keeps its end (docs/plans/security-page.md, Q4) and is not given more photos for longer than a
    link made now may last; the way on said, as NEEDS_A_NEW_LINK says it of the passcode."""
    return ends_within(data_folder) + ": this one ends later, so revoke it and make a new one"


def may_give(data_folder, ends, count, passcode, at=None, unprotected=NEEDS_A_PASSCODE, live=None,
             too_long=ends_within):
    """Refused unless whoever acts now may give a public link, in the home of `data_folder`, that ends at `ends` (an
    aware datetime; None: until it is revoked), holds `count` photos and has a passcode or none (`passcode`), given at
    `at` (now when None): the admin, or this PC, any link (tagpup.core.actor.sees_all); anyone else one that ends
    within sharer_days of `at`, read now (ends_within), holds at most SHARER_MOST photos (AT_MOST) and, past
    SHARER_OPEN, has a passcode (`unprotected`); a link past sharer_days is refused in `too_long(data_folder)`'s
    words (update's: outlasts).
    The ONE rule of a link's limits (module doc): `count` is asked only of a link with an end, so a link with none may
    give None. `live`, given only for a link being added, is the live links its maker gives already (store.live_of_maker):
    SHARER_LIVE or more is refused (too_many), read in the write that adds it."""
    if actor.sees_all():
        return
    if live is not None and len(live) >= SHARER_LIVE:
        raise Refused(too_many(live))
    if ends is None or ends > (at or now()) + sharer_days(data_folder):
        raise Refused(too_long(data_folder))
    if count > SHARER_MOST:
        raise Refused(AT_MOST)
    if count > SHARER_OPEN and not passcode:
        raise Refused(unprotected)


def limits(data_folder):
    """{days, most, open, live}: may_give's limits on whoever acts now in the home of `data_folder`, read now, told so
    a page offers no more than them; None for who has none (the admin, this PC)."""
    if actor.sees_all():
        return None
    return {"days": sharer_days(data_folder) // durations.DAY, "most": SHARER_MOST, "open": SHARER_OPEN,
            "live": SHARER_LIVE}


def an_id(share_id):
    return isinstance(share_id, int) and not isinstance(share_id, bool) and 0 < share_id < 2 ** 63


def maker_away(data_folder, row):
    """May the person who made the link of `row` (store.by_hash's) no longer share it: disabled, the library's role or
    the admin's switch taken away (accounts.still_shares)? An album's live link needs its maker to be the admin: its
    maker is the album's owner, who published it as the admin (albums._may_publish), and no writer makes an admin a
    non-admin (accounts has none), so for them still_shares asks exactly that -- not disabled, still in the library --
    with no second check written for a case nothing makes. Its pictures are kept: given back, the link answers again
    as it was. An accounts file that cannot be read answers 503 (Unavailable): closed, never open."""
    return not accounts.still_shares(accounts.file_in(data_folder), row[8], row[6])


def address(data_folder, share_id, asker):
    """{id, token, path}: the live link `share_id` that `asker` made, its token made again from the home's secret and
    checked against its stored hash. NotFound for no such link or another's; Refused(ENDED) for one that ended;
    Refused(NO_ADDRESS) when the token cannot be made again (the secret file gone or not this link's)."""
    if not an_id(share_id):
        raise NotFound(NO_SUCH)
    place = collections_store.file_in(data_folder)
    row, made = collections_store.read(place, lambda cursor: (store.by_id(cursor, share_id),
                                                              store.made_of(cursor, share_id)), nothing=(None, None))
    if row is None or row[8] != asker:
        raise NotFound(NO_SUCH)
    if ended(row, now()) or maker_away(data_folder, row):
        raise Refused(ENDED)
    secret = store.secret_in(place)
    token = token_of(secret, share_id, made[0]) if secret is not None else None
    if token is None or not hmac.compare_digest(hash_of(token), made[1]):
        raise Refused(NO_ADDRESS)
    return {"id": share_id, "token": token, "path": "/s/" + token}


def keep_album_link(data_folder, conn, place, collection_id, owner, share_id, wanted, passcode, instant):
    """(its live link's id now or None, the id of one revoked or None, links changed): album `collection_id`'s live link
    `share_id` (or None) made to match the album, inside the album's own write `conn` on the collections file `place`
    of the home of `data_folder` (tagpup.services.albums), at `instant` (text): `wanted` (published, not family) and none open, a new one of
    `owner`'s, behind `passcode` (a hash; None: no passcode; KEEP: the one it holds), until revoked, naming nobody, as
    `may_give` lets whoever acts give one; open, its passcode made `passcode`'s; not `wanted`, revoked.
    Refused(PASSCODE_NEEDED) for KEEP with no passcode to keep."""
    held = store.open_passcode(conn, share_id, instant) if share_id is not None else None
    if not wanted:
        return None, share_id if held is not None and store.revoke(conn, share_id, instant) else None, int(held is not None)
    if passcode is KEEP:
        if held is None or held[0] is None:
            raise Refused(PASSCODE_NEEDED)
        passcode = held[0]
    if held is not None:
        return share_id, None, store.set_passcode(conn, share_id, passcode)
    may_give(data_folder, None, None, passcode is not None)
    secret = store.secret_in(place, make=True)
    made = store.add(conn, lambda made_id: hash_of(token_of(secret, made_id, instant)), collection_id, owner, instant,
                     None, "", [], passcode, False, live=True)
    return made, None, 1


def forget_pictures(data_folder, share_id):
    """The kept pictures of link `share_id` (None: none) dropped: one an album's write revoked."""
    if share_id is not None:
        thumbs.remove_all(pictures_of(data_folder, share_id))
