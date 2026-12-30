"""A link's token, its address, its passcode's rule and its kept pictures, and an album's live link kept inside the album's
own write: what both tagpup.services.share_links (the links themselves, the pages' answers) and tagpup.services.albums
(an album's write keeps its link) take, so neither imports the other's other half. share_links sits above albums
(routes -> share_links -> albums.linked / still_linked); albums imports this module alone of the links.

A token is HMAC-SHA256 of its link's id and made_at under the home's link secret (a file beside the collections file:
tagpup.store.share_links.secret_in), base64url, stored as its SHA-256 (`hash_of`), so the admin who made a link may be
given its address again (`address`). Nothing here logs a token; `address` alone returns one.
"""
import base64
import datetime
import hashlib
import hmac
import os

from tagpup.core.result import NotFound, Refused
from tagpup.files import thumbs
from tagpup.services import accounts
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


def keep_album_link(conn, place, collection_id, owner, share_id, wanted, passcode, instant):
    """(its live link's id now or None, the id of one revoked or None, links changed): album `collection_id`'s live link
    `share_id` (or None) made to match the album, inside the album's own write `conn` on the collections file `place`
    (tagpup.services.albums), at `instant` (text): `wanted` (published, not family) and none open, a new one of
    `owner`'s, behind `passcode` (a hash; None: no passcode; KEEP: the one it holds), until revoked, naming nobody; open,
    its passcode made `passcode`'s; not `wanted`, revoked. Refused(PASSCODE_NEEDED) for KEEP with no passcode to keep."""
    held = store.open_passcode(conn, share_id, instant) if share_id is not None else None
    if not wanted:
        return None, share_id if held is not None and store.revoke(conn, share_id, instant) else None, int(held is not None)
    if passcode is KEEP:
        if held is None or held[0] is None:
            raise Refused(PASSCODE_NEEDED)
        passcode = held[0]
    if held is not None:
        return share_id, None, store.set_passcode(conn, share_id, passcode)
    secret = store.secret_in(place, make=True)
    made = store.add(conn, lambda made_id: hash_of(token_of(secret, made_id, instant)), collection_id, owner, instant,
                     None, "", [], passcode, False, live=True)
    return made, None, 1


def forget_pictures(data_folder, share_id):
    """The kept pictures of link `share_id` (None: none) dropped: one an album's write revoked."""
    if share_id is not None:
        thumbs.remove_all(pictures_of(data_folder, share_id))
