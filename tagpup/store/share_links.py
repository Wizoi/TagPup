"""The public links' rows in the home's collections file (tagpup.store.collections: `shares`, `share_items`), read and
written by tagpup.services.share_links alone, on a cursor or connection that file's `read` and `write` give.

A link names its collection by id; the collection's owner and library are read from the collection's row. Its token is
stored as its SHA-256 alone, and is made again from the home's link secret (`secret_in`, a file beside the collections
file) by tagpup.services.share_links. Its items are frozen when it is made, and again by Update link (`refreeze`, the same id and
token): item `n` (from 1) is a photo id and its document id. A live link (an album's, `live`) holds no items: its
photos are resolved at each answer by tagpup.services.share_links.
"""
import os

from tagpup.core.result import Unavailable

#: The home's link secret, a file beside the collections file, and its length.
SECRET = "share-links.key"
SECRET_BYTES = 32

#: The columns of a link a lookup reads, the collection's owner and library with them (None for a collection deleted),
#: then who made it, whether the page names them, its passcode's hash (None: no passcode), when Update link last
#: froze it (None: never), and whether it is live (an album's).
_LINK = ("s.id, s.collection_id, s.expires_at, s.revoked_at, s.title, c.owner, c.library, "
         "(SELECT COUNT(*) FROM share_items i WHERE i.share_id = s.id), s.made_by, s.show_name, s.passcode_hash, "
         "s.updated_at, s.live")


def secret_in(collections_file, make=False):
    """The home's link secret, SECRET_BYTES kept beside `collections_file`; with `make`, made when it is not there --
    asked only inside a write of that file, whose lock makes two makes at once make one, and written whole before it
    is named (a crash leaves no part of one). None when it is not there and not made; Unavailable for one of another
    length."""
    path = os.path.join(os.path.dirname(collections_file), SECRET)
    try:
        with open(path, "rb") as handle:   # unbounded: the home's own file, not a photo
            held = handle.read()
    except FileNotFoundError:
        if not make:
            return None
        held = os.urandom(SECRET_BYTES)
        part = path + ".part"
        with open(part, "wb") as handle:   # unbounded: the home's own file, not a photo
            handle.write(held)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(part, path)
    if len(held) != SECRET_BYTES:
        raise Unavailable("The public links' key %s is not whole" % SECRET)
    return held


def add(conn, hash_of, collection_id, made_by, now, expires_at, title, photos, passcode_hash, show_name, live=False):
    """A new link of the collection holding `photos`, [(photo id, document id)], as items 1, 2, ... (a `live` link: none);
    its id. Its token hash is `hash_of(its id)`, written in the same transaction (the id is the token's)."""
    share_id = conn.execute("INSERT INTO shares (token_hash, collection_id, made_by, made_at, expires_at, title, "
                            "passcode_hash, show_name, live) VALUES ('making ' || hex(randomblob(16)), ?, ?, ?, ?, ?, ?, ?, ?)",
                            (collection_id, made_by, now, expires_at, title, passcode_hash,
                             int(show_name), int(live))).lastrowid
    conn.execute("UPDATE shares SET token_hash = ? WHERE id = ?", (hash_of(share_id), share_id))
    conn.executemany("INSERT INTO share_items (share_id, n, photo_id, document_id) VALUES (?, ?, ?, ?)",
                     ((share_id, n, photo_id, document_id) for n, (photo_id, document_id) in enumerate(photos, 1)))
    return share_id


def by_hash(conn, token_hash):
    """(id, collection id, expires_at, revoked_at, title, owner, library, count, made_by, show_name, passcode_hash,
    updated_at, live) of the link whose token hashes to `token_hash`, or None."""
    return conn.execute("SELECT %s FROM shares s LEFT JOIN collections c ON c.id = s.collection_id "
                        "WHERE s.token_hash = ?" % _LINK, (token_hash,)).fetchone()


def by_id(conn, share_id):
    """As by_hash, of the link `share_id`."""
    return conn.execute("SELECT %s FROM shares s LEFT JOIN collections c ON c.id = s.collection_id WHERE s.id = ?"
                        % _LINK, (share_id,)).fetchone()


def made_of(conn, share_id):
    """(made_at, token hash) of the link `share_id`, or None: what its token is made again from, and checked by."""
    return conn.execute("SELECT made_at, token_hash FROM shares WHERE id = ?", (share_id,)).fetchone()


def item(conn, share_id, n):
    """(photo id, document id as its row held it) of item `n` of the link, or None."""
    return conn.execute("SELECT photo_id, document_id FROM share_items WHERE share_id = ? AND n = ?", (share_id, n)).fetchone()


def items_of(conn, share_id):
    """[(n, photo id, document id)] of the link's items, in order."""
    return conn.execute("SELECT n, photo_id, document_id FROM share_items WHERE share_id = ? ORDER BY n",
                        (share_id,)).fetchall()


def photo_ids_of(conn, share_id):
    """{photo id} of the link's items."""
    return {row[0] for row in conn.execute("SELECT photo_id FROM share_items WHERE share_id = ?", (share_id,))}


def refreeze(conn, share_id, photos, now):
    """The link's items made `photos`, [(photo id, document id)], as items 1, 2, ..., and its updated_at `now`."""
    conn.execute("DELETE FROM share_items WHERE share_id = ?", (share_id,))
    conn.executemany("INSERT INTO share_items (share_id, n, photo_id, document_id) VALUES (?, ?, ?, ?)",
                     ((share_id, n, photo_id, document_id) for n, (photo_id, document_id) in enumerate(photos, 1)))
    conn.execute("UPDATE shares SET updated_at = ? WHERE id = ?", (now, share_id))


#: A frozen link (the Share sheet's, never an album's) not ended at the instant given: not revoked, not expired. With
#: its collection joined, so a deleted collection's link is none: the one predicate live_of and live_of_maker share.
_LIVE = ("FROM shares s JOIN collections c ON c.id = s.collection_id "
         "WHERE s.revoked_at IS NULL AND s.live = 0 AND (s.expires_at IS NULL OR s.expires_at > ?)")


def live_of_maker(conn, made_by, now):
    """[(its collection's name, the library's file key)] of the links of _LIVE's kind `made_by` gives at `now` (its
    text), in every library of the home, by library then name: what a link's maker is capped by and told when refused
    (link_tokens.may_give), asked in the write that adds one."""
    return conn.execute("SELECT c.name, c.library %s AND s.made_by = ? ORDER BY c.library, c.name" % _LIVE,
                        (now, made_by)).fetchall()


def live_of(conn, owner, library, collection_id, now):
    """(id, made_at, expires_at, title, has a passcode, show_name, updated_at, count) of the newest frozen link of the
    owner's collection in `library` that has not ended at `now` (its text), or None: its album's live link is not the
    collection's Share sheet's."""
    return conn.execute(
        "SELECT s.id, s.made_at, s.expires_at, s.title, s.passcode_hash IS NOT NULL, s.show_name, s.updated_at, "
        "(SELECT COUNT(*) FROM share_items i WHERE i.share_id = s.id) "
        "%s AND s.collection_id = ? AND c.owner = ? AND c.library = ? ORDER BY s.id DESC LIMIT 1" % _LIVE,
        (now, collection_id, owner, library)).fetchone()


def open_passcode(conn, share_id, now):
    """(its passcode's hash or None,) of the link `share_id` when it has not ended at `now`, or None."""
    return conn.execute("SELECT passcode_hash FROM shares WHERE id = ? AND revoked_at IS NULL "
                        "AND (expires_at IS NULL OR expires_at > ?)", (share_id, now)).fetchone()


def set_passcode(conn, share_id, passcode_hash):
    """Links changed: the link's passcode's hash made `passcode_hash` (None: no passcode)."""
    return conn.execute("UPDATE shares SET passcode_hash = ? WHERE id = ? AND passcode_hash IS NOT ?",
                        (passcode_hash, share_id, passcode_hash)).rowcount


def revoke(conn, share_id, now):
    """Links revoked: the link, unless it was already."""
    return conn.execute("UPDATE shares SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL", (now, share_id)).rowcount


def every(conn):
    """[(id, collection id, collection name or None, library or None, made_by, made_at, expires_at, revoked_at, title,
    count, has a passcode, live)] of every link of the home, newest first."""
    return conn.execute(
        "SELECT s.id, s.collection_id, c.name, c.library, s.made_by, s.made_at, s.expires_at, s.revoked_at, s.title, "
        "(SELECT COUNT(*) FROM share_items i WHERE i.share_id = s.id), s.passcode_hash IS NOT NULL, s.live "
        "FROM shares s LEFT JOIN collections c ON c.id = s.collection_id ORDER BY s.id DESC").fetchall()
