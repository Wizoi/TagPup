"""Is a file a source sent into a gathering one the owner already has? The duplicate check of event gathering
(docs/plans/event-gathering.md, F3), and the keep rule (owner, 2026-12-15): keep the larger original, list every sender
in provenance, the kept file's sender is the photographer.

A candidate is, in this order:
- seen: a service's item (its remote id, by source and account) the gathering's library was sent before, in this
  gathering or another of the library's. Asked before the item is fetched (`seen`), so nothing is downloaded and no
  candidate added: the gather file takes a remote id once a gathering, source and account (gather, candidates_by_remote_id).
- SAME_FILE: the same bytes (its SHA-256) as an earlier candidate of a gathering of the same library.
- IN_LIBRARY: the same picture as a photo the library holds: its upright decode's fingerprint
  (images.fingerprint, photo_fingerprints' key) equal to a photo's taken within NEAR_SECONDS of it (`in_library`). The
  library is read by when the photo was taken (photos' idx_photos_taken), each photo's row then by its id: the
  fingerprints have no index by hash (photo_index 2026-12-15: 60,079 rows, a hash scan). A photo of no Date Taken is
  not found so (74 of photo_index's fingerprinted photos, 2026-12-15).
- NEAR: taken within NEAR_SECONDS of an earlier candidate of the gathering, and a similar picture (`similar`): a copy
  another sender sent compressed or made smaller. Its stack is the earlier one's.
- NEW.

The fingerprint answers only "the same pixels": a copy a messenger compressed or made smaller decodes to other pixels.
So a near match is by a picture's signature (`picture`): a 64-bit difference hash of its upright decode, and its shape.
On photo_index (2026-12-15, read-only): 150 photos copied at 1,600 px and JPEG quality 55 were 0 to 3 bits from
their original; 300 pairs of different pictures taken in the same second were 13 bits apart or more. NEAR_DISTANCE is
between.

The keep rule (`resolve`): a duplicate is marked DUPLICATE and names what it duplicates, `duplicate_of` the stack's
kept candidate, never another duplicate, or `duplicate_of_photo_id` the library's photo. Of a stack, the larger
original is kept (more pixels, then more bytes, then the first to arrive), taking the review the owner gave the others
(approved, the tags and caption); one the owner already imported or rejected stays the kept one, as the library's
photo does: nothing in the library is replaced. A sender of a duplicate of a photo the library has (the library's own,
or the one a kept candidate became) is added to that photo's provenance, never as its photographer, once a sender; the
senders of a stack not yet imported are the import's to write (`senders`: the kept one's the photographer).

How it fails: two arrivals at once are settled one at a time (`settle`, one IMMEDIATE transaction of the gather file),
each only against the candidates added before it, so two copies settled in either order make one stack; a candidate
already settled is left, and one settled again changes nothing, so a process stopped between a candidate's arrival and
its settle leaves it pending, and settling the gathering's pending ones again settles it. A held file that cannot be decoded is no picture (`picture_of` answers None): a clip, or a
file a sender cut short, is checked by its bytes alone. A library that cannot be read raises from `in_library`, before
anything is written.
"""
import collections
import datetime

from tagpup.files import images
from tagpup.store import db, gather, photo_fingerprints
from tagpup.store import gather_duplicates as store

#: A near match: taken within this many seconds, and a picture within NEAR_DISTANCE bits of the other's signature
#: and of its shape within SHAPE_SLACK.
NEAR_SECONDS = 2
NEAR_DISTANCE = 8
SHAPE_SLACK = 0.02

#: What check answers (a service's item seen before is `seen`'s, asked before it is fetched: no candidate to check).
SAME_FILE, IN_LIBRARY, NEAR, NEW, SETTLED = "same file", "in library", "near", "new", "settled"

#: A decoded picture's measure: its upright size and its signature (8 bytes).
Picture = collections.namedtuple("Picture", "width height signature")
#: A photo of the library: its id and the DocumentID its row holds (None: none).
LibraryPhoto = collections.namedtuple("LibraryPhoto", "photo_id document_id")
#: check's answer: `kind`, the stack's kept candidates it joins (SAME_FILE, NEAR), the library's photo (IN_LIBRARY).
Verdict = collections.namedtuple("Verdict", "kind candidates photo")
#: What resolve changed: the kept candidate (None: the library's photo is kept), the ids it marked DUPLICATE, and
#: the provenance rows it added.
Resolved = collections.namedtuple("Resolved", "kept duplicates credited")
#: One sender of a file the import writes into the library: a provenance row's own columns.
Sender = collections.namedtuple("Sender", "candidate_id contributor_id source remote_id original_name received_at "
                                          "photographer")

_TAKEN_AT = "%Y-%m-%dT%H:%M:%SZ"   # a candidate's taken_at, UTC (gather)
_TAKEN = "%Y:%m:%d %H:%M:%S"       # a photo's taken, as the library holds it (dates.date_taken), its offset after
_FIXED = (gather.IMPORTED, gather.REJECTED)
_SWAPPED = (gather.PENDING, gather.APPROVED)


def picture(img):
    """The Picture of `img`, a photo's upright decode (images.opened(path, upright=True)): its size and a 64-bit
    difference hash, each bit whether a pixel of its 9 by 8 grey reduction is brighter than the next to its right."""
    grey = img.convert("L").resize((9, 8)).tobytes()
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (grey[row * 9 + col] > grey[row * 9 + col + 1])
    return Picture(img.size[0], img.size[1], bits.to_bytes(8, "big"))


def similar(one, other):
    """Are the Pictures `one` and `other` one picture, one maybe compressed or made smaller: of one shape and their
    signatures at most NEAR_DISTANCE bits apart?"""
    if one is None or other is None:
        return False
    shape, other_shape = one.width * other.height, other.width * one.height
    if abs(shape - other_shape) > SHAPE_SLACK * max(shape, other_shape):
        return False
    differ = int.from_bytes(one.signature, "big") ^ int.from_bytes(other.signature, "big")
    return bin(differ).count("1") <= NEAR_DISTANCE


def seen(cur, library, source, account_id, remote_id):
    """The first candidate of a gathering of `library` (its file key) that `source` sent as `remote_id` through the
    connection `account_id` (0: none), or None: asked before the item is fetched; one seen is not fetched again."""
    return store.seen(cur, library, source, account_id, remote_id)


def in_library(library_path, fingerprint, taken):
    """The LibraryPhoto of the library at `library_path` whose fingerprint row is `fingerprint` (images.fingerprint of
    the file's upright decode) and that was taken within NEAR_SECONDS of `taken` (the file's Date Taken as the library
    spells it, dates.date_taken), or None; None at once for no fingerprint (a clip) or no Date Taken. A library that
    cannot be read raises."""
    if fingerprint is None or taken is None:
        return None
    at = datetime.datetime.strptime(taken[:19], _TAKEN)   # every live taken is so spelled (2026-12-15)
    start = (at - datetime.timedelta(seconds=NEAR_SECONDS)).strftime(_TAKEN)
    end = (at + datetime.timedelta(seconds=NEAR_SECONDS)).strftime(_TAKEN) + "~"   # its offset sorts before "~"
    row = db.read_with_connection(library_path, lambda cur: photo_fingerprints.taken_with(
        cur, (images.FINGERPRINT_KEY, fingerprint), start, end))
    return LibraryPhoto(*row) if row else None


def _root(cur, row):
    """The kept Candidate of `row`'s stack (a duplicate names its kept one), or a LibraryPhoto when its stack's is the
    library's."""
    if row.status == gather.DUPLICATE and row.duplicate_of_photo_id is not None:
        return LibraryPhoto(row.duplicate_of_photo_id, store.document_credited(cur, row.id))
    if row.status == gather.DUPLICATE and row.duplicate_of is not None:
        return store.candidate(cur, row.duplicate_of)
    return row


def check(cur, candidate_id, its_picture, library_photo, picture_of):
    """What the candidate `candidate_id` duplicates: a Verdict, read only, against the candidates added before it.
    `its_picture` is its Picture (None: no picture, a clip); `library_photo` what in_library found of it (None: none);
    `picture_of({candidate id: held name})` gives {candidate id: Picture or None} of the earlier candidates taken near it,
    decoded from the holding area. A candidate not pending is SETTLED: another's arrival settled it."""
    row = store.candidate(cur, candidate_id)
    if row.status != gather.PENDING:
        return Verdict(SETTLED, (), None)
    same = store.first_of_same_bytes(cur, candidate_id, row.library)
    if same is not None:
        root = _root(cur, store.candidate(cur, same))
        if isinstance(root, LibraryPhoto):
            return Verdict(IN_LIBRARY, (), root)
        return Verdict(SAME_FILE, (root.id,), None)
    if library_photo is not None:
        return Verdict(IN_LIBRARY, (), library_photo)
    if its_picture is None or row.taken_at is None:
        return Verdict(NEW, (), None)
    at = datetime.datetime.strptime(row.taken_at, _TAKEN_AT)
    slack = datetime.timedelta(seconds=NEAR_SECONDS)
    near = store.taken_between(cur, row.gathering_id, (at - slack).strftime(_TAKEN_AT),
                               (at + slack).strftime(_TAKEN_AT), candidate_id)
    pictures = picture_of(dict(near)) if near else {}
    roots = []
    for other_id, _held in near:
        if not similar(its_picture, pictures.get(other_id)):
            continue
        root = _root(cur, store.candidate(cur, other_id))
        if isinstance(root, LibraryPhoto):
            return Verdict(IN_LIBRARY, (), root)
        if root.id not in roots and root.id != candidate_id:   # settled again: its stack's are its own
            roots.append(root.id)
    if roots:
        return Verdict(NEAR, tuple(roots), None)
    return Verdict(NEW, (), None)


def _larger(members, picture_of):
    """The larger original of `members`: more pixels, then more bytes, then the first to arrive; by bytes alone when one
    is no picture (a clip, a file that does not decode)."""
    held = {member.id: member.held_name for member in members}
    pictures = picture_of(held) if picture_of is not None else {}
    if all(pictures.get(member.id) is not None for member in members):
        return max(members, key=lambda member: (pictures[member.id].width * pictures[member.id].height, member.size,
                                                -member.id))
    return max(members, key=lambda member: (member.size, -member.id))


def resolve(conn, candidate_id, verdict, picture_of=None):
    """Settle the candidate `candidate_id` by `verdict` (check's), in the caller's transaction of the gather file: mark
    the stack's losers DUPLICATE, naming the kept candidate or the library's photo, and credit each loser's sender on the
    library's photo when there is one. `picture_of`, as check's, tells the larger of a stack. A Resolved of what
    changed."""
    row = store.candidate(conn, candidate_id)
    if verdict.kind in (NEW, SETTLED) or row.status != gather.PENDING:
        return Resolved(None, (), 0)
    if verdict.kind == IN_LIBRARY:
        photo = verdict.photo
        if not store.mark_in_library(conn, candidate_id, photo.photo_id):
            return Resolved(None, (), 0)
        return Resolved(None, (candidate_id,), store.credit(conn, row.library, photo.photo_id, photo.document_id, row))
    members = [store.candidate(conn, kept_id) for kept_id in verdict.candidates] + [row]
    fixed = [member for member in members if member.status in _FIXED]
    kept = fixed[0] if fixed else _larger(members, picture_of)
    if kept.status in _SWAPPED:
        approved = any(member.status == gather.APPROVED for member in members)
        review = next((member for member in members if member.tags or member.caption), kept)
        store.give_review(conn, kept.id, gather.APPROVED if approved else kept.status, review.tags, review.caption)
    marked, credited = [], 0
    for member in members:
        if member.id == kept.id or member.status in _FIXED:
            continue   # an imported or rejected one is the owner's review: never made a duplicate after it
        store.mark_duplicate(conn, member.id, kept.id)
        marked.append(member.id)
        if kept.status == gather.IMPORTED:
            document_id = store.document_of(conn, kept.imported_library, kept.imported_photo_id)
            credited += store.credit(conn, kept.imported_library, kept.imported_photo_id, document_id, member)
    return Resolved(kept.id, tuple(marked), credited)


def settle(gather_path, candidate_id, its_picture, library_photo, picture_of):
    """Check the candidate `candidate_id` and resolve it, in one IMMEDIATE transaction of the gather file at
    `gather_path`, so two arrivals settle one at a time (check's arguments; each held file decoded once).
    (Verdict, Resolved)."""
    known = {candidate_id: its_picture}

    def once(held):
        missing = {other: name for other, name in held.items() if other not in known}
        if missing:
            known.update(picture_of(missing))
        return {other: known.get(other) for other in held}

    def work(conn):
        verdict = check(conn, candidate_id, its_picture, library_photo, once)
        return verdict, resolve(conn, candidate_id, verdict, once)
    return gather.write(gather_path, work)


def senders(cur, kept_id):
    """[Sender] of the candidate `kept_id` and its stack, for the import to write into the provenance of the photo it
    becomes: the kept one's sender first, the photographer, then each duplicate's sender not listed yet, as they came."""
    found, listed = [], set()
    for sender in store.stack(cur, kept_id):
        if sender.contributor_id not in listed:
            listed.add(sender.contributor_id)
            found.append(Sender(*sender, photographer=int(sender.candidate_id == kept_id)))
    return found
