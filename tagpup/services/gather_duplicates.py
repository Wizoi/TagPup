"""Is a file a source sent into a gathering one the owner already has? The duplicate check of event gathering
(docs/plans/event-gathering.md, F3), and the keep rule (owner, 2026-12-15): keep the larger original, list every sender
in provenance, the kept file's sender is the photographer.

A candidate is, in this order:
- seen: a service's item (its remote id, by source and account) that reached the library (an imported candidate) or
  that an open gathering of the library holds (two open ones of different folders can bring one id: the second skips
  it); a finished gathering's rejected, pending or duplicate one is let go, to be fetched again (#5061). Asked before the item is fetched (`seen`), so nothing is downloaded and no
  candidate added: the gather file takes a remote id once a gathering, source and account (gather, candidates_by_remote_id).
- IN_LIBRARY: the same picture as a photo the library holds: its upright decode's fingerprint
  (images.fingerprint, photo_fingerprints' key) equal to a photo's taken within NEAR_SECONDS of it (`in_library`). The
  library is read by when the photo was taken (photos' idx_photos_taken), each photo's row then by its id: the
  fingerprints have no index by hash (photo_index 2026-12-15: 60,079 rows, a hash scan). A photo of no Date Taken is
  not found so (74 of photo_index's fingerprinted photos, 2026-12-15).
- SAME_FILE: the same bytes (its SHA-256) as an earlier candidate of a gathering of the same library, its kept one a
  candidate: one whose earlier copy was the library's photo, which the library no longer holds by its date, is checked
  on as if new.
- NEAR: taken within NEAR_SECONDS of an earlier candidate of the gathering, and a similar picture (`similar`): a copy
  another sender sent compressed or made smaller, or the next frame of a burst. Never marked a duplicate: it is
  stacked with them (below).
- NEW.

The fingerprint answers only "the same pixels": a copy a messenger compressed or made smaller decodes to other pixels.
NEAR_SECONDS was 2 and is 5 (owner, 2026-12-18: burst frames and a selfie pair count, shown as a pair): on the live
gatherings, read-only, 705 photos with a signature, the pairs of one gathering within 2, 3, 5 and 8 s were 185, 227, 288
and 361, of which `similar` 71, 76, 79 and 82. A candidate's taken_at is whole seconds, so a pair 2.35 s apart can be 3 apart.
So a near match is by a picture's signature (`picture`): a 64-bit difference hash of its upright decode, and its shape.
On photo_index (2026-12-15, read-only): 150 photos copied at 1,600 px and JPEG quality 55 were 0 to 3 bits from
their original. Of 700 pairs of different photos taken within 2 seconds of each other by one camera into one folder
(2026-12-15, read-only, no second holding more than 5), 34 were within NEAR_DISTANCE bits and 33 of them of one shape:
burst frames, one scene a moment apart, are as alike as a compressed copy. No distance tells the two apart, so only an
exact match (the same remote id, the same bytes, the library's same pixels) is made a duplicate without the owner.

The keep rule (`resolve`): an exact match is marked DUPLICATE and names what it duplicates, `duplicate_of` the kept
candidate, never another duplicate, or `duplicate_of_photo_id` the library's photo. Of the same bytes the earlier is
kept, in whatever status the owner left it (one imported or rejected stays so, as the library's photo does: nothing in
the library is replaced), if it still holds its item (store._HOLDS_ITS_ITEM: imported, a duplicate of a library photo, or
of an open gathering); a finished gathering's rejected or pending one is let go, so the same bytes fetched again are a new
candidate (#5061); it keeps its own review (the tags and caption), or, while pending, takes the duplicate's
when it has none (an approved one's import may be reading its review).
A near match is stacked instead (candidates' `stack`): every member names the
stack's larger original, so the larger is first, and stays pending (or as the owner left it) with its own review; the
owner keeps one or more (F6). One that is like two stacks joins them, under the larger of all.

A sender of a duplicate of a photo the library has (the library's own, or the one a kept candidate became) is added to
that photo's provenance, never as its photographer, once a person (their person id, else the contributor); the
senders of a candidate not yet imported are written by its import through `senders` (the kept one's the photographer).

A candidate the owner approved before its settle (a fetch cut off, a guest's drop a drain let go, the owner approving it on
the next start before settle_left reaches it) is checked as well, against the library alone: a copy of a photo the
library has (IN_LIBRARY, or SAME_FILE of a candidate imported) is marked a duplicate of it, its sender credited, so the
import finds it no longer approved and copies nothing (its own check, gather.set_status, refuses the mark once it has
copied the file). Against another candidate the owner's approval stands: it is never stacked nor made a duplicate.

How it fails: two arrivals at once are settled one at a time (`settle`, one IMMEDIATE transaction of the gather file),
each only against the candidates added before it, so two copies settled in either order make one stack; a candidate
already settled is left, and one settled again changes nothing, so a process stopped between a candidate's arrival and
its settle leaves it pending, and settling the gathering's pending ones again settles it. Each settle keeps the
candidate's picture in its row (size, signature, fingerprint), so a later arrival decodes nothing but itself;
`picture_of` decodes only an earlier photo added and never settled, and its picture is kept as well, so the larger of
a stack is always told by pixels. A held file that cannot be decoded is no picture (`picture_of` answers None): its
row keeps NO_PICTURE, so it is not decoded again, and it is checked by its bytes alone, as a clip is (a clip is never
near). A library that cannot be read raises from `in_library`, before
anything is written.
"""
import collections
import datetime

from tagpup.core import dates
from tagpup.files import images
from tagpup.store import db, gather, photo_fingerprints
from tagpup.store import gather_duplicates as store

#: A near match: taken within this many seconds (5: burst frames and a selfie pair count, shown as a pair, never
#: hidden; measured on the live gatherings 2026-12-18, pairs that pass `similar` within 2, 3, 5, 8 s: 71, 76, 79, 82), and a picture within NEAR_DISTANCE bits of the other's signature
#: and of its shape within SHAPE_SLACK.
NEAR_SECONDS = 5
NEAR_DISTANCE = 8
SHAPE_SLACK = 0.02

#: What check answers (a service's item seen before is `seen`'s, asked before it is fetched: no candidate to check).
SAME_FILE, IN_LIBRARY, NEAR, NEW, SETTLED = "same file", "in library", "near", "new", "settled"

#: A decoded picture's measure: its upright size, its signature (8 bytes) and its fingerprint's hash
#: (images.fingerprint, under images.FINGERPRINT_KEY; None when not taken).
Picture = collections.namedtuple("Picture", "width height signature fingerprint")
#: check's answer: `kind`, the stack's kept candidates it joins (SAME_FILE, NEAR), the library's photo id (IN_LIBRARY).
Verdict = collections.namedtuple("Verdict", "kind candidates photo")
#: What resolve changed: the kept candidate (None: the library's photo is kept, or none), the ids it marked
#: DUPLICATE, the provenance rows it added, and the ids whose stack it set (a near match).
Resolved = collections.namedtuple("Resolved", "kept duplicates credited stacked")
#: One sender of a file the import writes into the library: a provenance row's own columns.
Sender = collections.namedtuple("Sender", "candidate_id gathering_id contributor_id source remote_id original_name "
                                          "received_at photographer person_id")

_TAKEN_AT = "%Y-%m-%dT%H:%M:%SZ"   # a candidate's taken_at, UTC (gather)
_TAKEN = "%Y:%m:%d %H:%M:%S"       # a photo's taken, as the library holds it (dates.date_taken), its offset after
_DECODED = (gather.PENDING, gather.APPROVED)   # whose held file is there: the import releases the others'



def picture(img):
    """The Picture of `img`, a photo's upright decode (images.opened(path, upright=True)): its size, a 64-bit
    difference hash, each bit whether a pixel of its 9 by 8 grey reduction is brighter than the next to its right, and
    its fingerprint (what in_library is asked with)."""
    grey = img.convert("L").resize((9, 8)).tobytes()
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (grey[row * 9 + col] > grey[row * 9 + col + 1])
    return Picture(img.size[0], img.size[1], bits.to_bytes(8, "big"), images.fingerprint(img))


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
    """Who holds the item `source` sent as `remote_id` through the connection `account_id` (0: none) to a gathering of
    `library` (its file key): a store.Holder (the gathering, and whether it reached the library), or None: asked before
    the item is fetched; one seen is not fetched again."""
    return store.seen(cur, library, source, account_id, remote_id)


def in_library(library_path, fingerprint, taken):
    """The id of the photo of the library at `library_path` whose fingerprint row is `fingerprint` (a Picture's: the hash
    of the file's upright decode) and that was taken within NEAR_SECONDS of `taken` (the file's Date Taken as the library
    spells it, dates.date_taken), or None; None at once for no fingerprint (a clip) or no Date Taken, or one that is no
    date (dates.wall_clock). A library that cannot be read raises."""
    at = dates.wall_clock(taken) if fingerprint is not None else None
    if at is None:   # no fingerprint (a clip), no Date Taken, or one that is no date ("0000:00:00 00:00:00")
        return None
    start = (at - datetime.timedelta(seconds=NEAR_SECONDS)).strftime(_TAKEN)
    end = (at + datetime.timedelta(seconds=NEAR_SECONDS)).strftime(_TAKEN) + "~"   # its offset sorts before "~"
    return db.read_with_connection(library_path, lambda cur: photo_fingerprints.taken_with(
        cur, (images.FINGERPRINT_KEY, fingerprint), start, end))


def _root(cur, row):
    """The kept Candidate of `row` (a duplicate names its kept one), or None for a duplicate of the library's photo."""
    if row.status != gather.DUPLICATE:
        return row
    return store.candidate(cur, row.duplicate_of) if row.duplicate_of is not None else None


def check(cur, candidate_id, its_picture, library_photo, picture_of):
    """What the candidate `candidate_id` duplicates: a Verdict, read only, against the candidates added before it.
    `its_picture` is its Picture (None: no picture, a clip); `library_photo` the photo id in_library found of it (None: none);
    `picture_of({candidate id: held name})` gives {candidate id: Picture or None} of the earlier candidates taken near it,
    decoded from the holding area. A candidate neither pending nor approved is SETTLED: another's arrival settled it, or
    the owner. One approved is checked against the library alone (the module): SETTLED unless it is a copy of a photo
    the library has. NEAR names the stacks it joins by a member each (a duplicate's kept one); a duplicate of the
    library's photo is in no stack."""
    row = store.candidate(cur, candidate_id)
    if row.status not in gather.CHECKED:
        return Verdict(SETTLED, (), None)
    if library_photo is not None:
        return Verdict(IN_LIBRARY, (), library_photo)
    same = store.first_of_same_bytes(cur, candidate_id, row.library)
    root = _root(cur, store.candidate(cur, same)) if same is not None else None
    if row.status == gather.APPROVED and (root is None or root.status != gather.IMPORTED):
        return Verdict(SETTLED, (), None)   # the owner's approval stands against a candidate not in the library
    if root is not None:
        return Verdict(SAME_FILE, (root.id,), None)
    if its_picture is None or row.taken_at is None:
        return Verdict(NEW, (), None)
    at = datetime.datetime.strptime(row.taken_at, _TAKEN_AT)
    slack = datetime.timedelta(seconds=NEAR_SECONDS)
    near = store.taken_between(cur, row.gathering_id, (at - slack).strftime(_TAKEN_AT),
                               (at + slack).strftime(_TAKEN_AT), candidate_id)
    pictures = {other_id: Picture(width, height, signature, None)
                for other_id, _held, width, height, signature, _status in near if signature}   # NO_PICTURE: no picture
    undecoded = {other_id: held for other_id, held, _w, _h, signature, status in near
                 if signature is None and status in _DECODED}   # never settled; another's held file may be gone
    if undecoded:   # added and not settled yet (a process stopped between): decoded from the holding area
        pictures.update(picture_of(undecoded))
    roots = []
    for other_id, *_rest in near:
        if not similar(its_picture, pictures.get(other_id)):
            continue
        root = _root(cur, store.candidate(cur, other_id))
        if root is None:
            continue   # the library's photo's copy: not a candidate the owner reviews, no stack to join
        if root.id not in roots and root.id != candidate_id:   # settled again: its stack's are its own
            roots.append(root.id)
    if roots:
        return Verdict(NEAR, tuple(roots), None)
    return Verdict(NEW, (), None)


def _larger(members):
    """The larger original of `members`: more pixels (none: a file that did not decode), then more bytes, then the first
    to arrive."""
    return max(members, key=lambda member: ((member.width or 0) * (member.height or 0), member.size, -member.id))


def resolve(conn, candidate_id, verdict):
    """Settle the candidate `candidate_id` by `verdict` (check's), in the caller's transaction of the gather file. An
    exact match is marked DUPLICATE, naming the kept candidate or the library's photo, its sender credited on the
    library's photo when there is one; a near match joins the stacks it is like under their larger original (by the
    sizes the settles kept), every member left as it was. A Resolved of what changed."""
    row = store.candidate(conn, candidate_id)
    if verdict.kind in (NEW, SETTLED) or row.status not in gather.CHECKED:
        return Resolved(None, (), 0, ())
    if verdict.kind == IN_LIBRARY:
        photo_id = verdict.photo
        if not store.mark_in_library(conn, candidate_id, photo_id):
            return Resolved(None, (), 0, ())
        credited = store.credit(conn, row.library, photo_id, [_sender_of(row)])
        return Resolved(None, (candidate_id,), credited, ())
    if verdict.kind == NEAR:
        members = store.stacked_with(conn, verdict.candidates + (candidate_id,))
        top = _larger(members)
        restacked = tuple(member.id for member in members if member.stack != top.id)
        if restacked:
            store.restack(conn, restacked, top.id)
        return Resolved(None, (), 0, restacked)
    kept = store.candidate(conn, verdict.candidates[0])   # SAME_FILE: the earlier copy's kept one
    # Only a pending one takes it: an approved one's import may be reading its review now (gather_import).
    if kept.status == gather.PENDING and not (kept.tags or kept.caption) and (row.tags or row.caption):
        store.give_review(conn, kept.id, row.tags, row.caption)
    if not store.mark_duplicate(conn, candidate_id, kept.id):
        return Resolved(None, (), 0, ())
    credited = 0
    if kept.status == gather.IMPORTED:   # in_library did not find its photo: one of no Date Taken
        credited = store.credit(conn, kept.imported_library, kept.imported_photo_id, [_sender_of(row)])
    return Resolved(kept.id, (candidate_id,), credited, ())


def settle(gather_path, candidate_id, its_picture, library_photo, picture_of):
    """Keep the candidate `candidate_id`'s Picture, and each earlier one's `picture_of` decodes, then check it and
    resolve it, in one IMMEDIATE transaction of the gather file at `gather_path`, so two arrivals settle one at a time
    (check's arguments). (Verdict, Resolved)."""
    def work(conn):
        def decoded(held):
            found = picture_of(held)
            for other_id in held:
                _keep(conn, other_id, found.get(other_id))
            return found
        _keep(conn, candidate_id, its_picture)
        verdict = check(conn, candidate_id, its_picture, library_photo, decoded)
        return verdict, resolve(conn, candidate_id, verdict)
    return gather.write(gather_path, work)


def _keep(conn, candidate_id, its_picture):
    """Keep the Picture `its_picture` in the candidate's row; NO_PICTURE for None (its file did not decode)."""
    if its_picture is None:
        store.keep_picture(conn, candidate_id, None, None, store.NO_PICTURE, None)
    else:
        store.keep_picture(conn, candidate_id, its_picture.width, its_picture.height, its_picture.signature,
                           its_picture.fingerprint)


def senders(cur, kept_id):
    """[Sender] of the candidate `kept_id` and its duplicates, for the import to write into the provenance of the photo it
    becomes: the kept one's sender first, the photographer, then who added it (an album's item: the admin who pasted the
    album's link, never the photographer), then each duplicate's sender and who added it, each not listed yet (a person
    once, by their person id, else the contributor), as they came."""
    found, listed = [], set()
    for sender in store.copies(cur, kept_id):
        for contributor_id, person_id, photographer in (
                (sender.contributor_id, sender.person_id, sender.candidate_id == kept_id),
                (sender.added_by, sender.added_by_person, False)):
            who = ("person", person_id) if person_id is not None else ("contributor", contributor_id)
            if contributor_id is not None and who not in listed:
                listed.add(who)
                found.append(Sender(sender.candidate_id, sender.gathering_id, contributor_id, sender.source,
                                    sender.remote_id, sender.original_name, sender.received_at,
                                    photographer=int(photographer), person_id=person_id))
    return found


def credit_import(conn, kept_id, library, photo_id):
    """Write the provenance of the photo `photo_id` of `library` that the candidate `kept_id` became, in the import's
    transaction of the gather file (tagpup.services.gather_import): its `senders`, once a person as a copy's
    credit is (store.credit). The rows written."""
    return store.credit(conn, library, photo_id, senders(conn, kept_id))


def _sender_of(row):
    """The Sender of the Candidate `row`, a duplicate of a photo the library has: never its photographer."""
    return Sender(row.id, row.gathering_id, row.contributor_id, row.source, row.remote_id, row.original_name,
                  row.created_at, 0, row.person_id)
