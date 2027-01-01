"""Albums: the owner publishes a collection as an album, and family find it on the Albums page, on shelves
(docs/plans/albums.md).

An album is a layer over ONE collection, keyed by its id: the collection still decides which photos (its photo items and
its folders, live, through services.collections.resolved, the one resolver), and the album adds how they are shown and
who may see them. Publishing copies, moves and writes no photo. Every read and write of an album or a shelf is here; the
file is the home's collections file (tagpup.store.collections, version 5).

**Who may do what** is asked in ONE place, `_may`: the album's owner -- its collection's -- for every change, when they are
the admin (`_may_publish`, decision A-1); to take it back to a draft, any admin of the library (its owner may have stopped
being one); to look at, also anyone holding a role in the library (collections.in_library) once it is published,
whatever its visibility (an unlisted or passcode album only adds a link, cut 4). Whether the asker is the admin is the
session's, handed in by the route as `admin` (what the door's ADMIN row asks, so an admin capped at the public door is
not one here either); never read again from the accounts file. Anyone else, another library's album and none at all
are NotFound alike, so an id tells nothing of another's draft. A family member sees the album, never the collection (A-5).
Each asker is shown only what their own role lets them see (`withheld`, the views' rule, as collections.photo_ids does
it), and an album holding nothing they may see is not shown to them at all.

An album holds no photo list, so a photo added to its collection's folder, deleted or hidden is right at the next read
with no command run; a cover or header photo no longer in the album (as the asker sees it) falls back to its first photo
at read time, never written. Shelves are a library's, in an order; an album sits on any number, and one on none is
listed under "More albums". Drafts are their owner's alone.

**The album's link** (cut 4): an album published `unlisted` or `passcode` has one live link (link_tokens.keep_album_link,
`albums.link_share_id`), made in the write that publishes it or changes its visibility, so the album and its link never
disagree: its photos are the collection's as family see them at each answer, never a frozen list. Back to `family` or to
a draft (unpublish, by its owner or any admin) revokes it in the same write; a new passcode re-hashes it under the same
address; a passcode album asks for one (link_tokens.PASSCODE_NEEDED). Its address is shown to its owner, when the admin,
in `opened` (link_tokens.address). A link made is told to the owner's phone after the write (alerts.LINK_MADE_PUBLIC,
the photos it shows: `linked`). A link visitor is never told who is in it (decision A-2: share_links.about builds what
the link's page is told).

**Picked for you** (`suggest`, cut 3): the album's photos best first for its cover and for its header (one scoring, ranked
twice), from what the library already holds -- the faces the detector is sure of, how sharp and bright the photo's kept grid thumbnail is (a clip's
poster; never a file of a share), and how near its photo vector is to a fixed prompt, whose vector the Suggest model
makes once a model and the home keeps beside the collections file (tagpup.store.prompt_vectors). An ask never waits for it:
none kept, the ask scores without it and the vector is made on a thread of its own afterwards (`_make_prompt_later`), so a
later ask has it. Each part missing -- no thumbnail kept, no vector, the model busy or absent -- is scored without,
silently. Suggestions are made from the photos family see (the
library's hidden tag withheld, whoever asks), so a pick written at Publish is one every family member is shown.
"""
import datetime
import logging
import math
import threading

import numpy as np

from tagpup.core import clustering, validation
from tagpup.core.result import NotFound, Refused
from tagpup.files import images
from tagpup.services import accounts, alerts, collections, library_view, link_tokens, photos, selection, thumbnails
from tagpup.services import settings as library_settings
from tagpup.store import collections as store
from tagpup.store import db
from tagpup.store import embeddings as store_embeddings
from tagpup.store import faces as store_faces
from tagpup.store import library_view as store_view
from tagpup.store import prompt_vectors

logger = logging.getLogger(__name__)

NO_SUCH = "There is no such album"
ASK_THE_ADMIN = "Ask the admin to publish this. Only the admin publishes albums."
ONE_THING = "Name an album by its collection's id, and what to change"
NO_SHELF = "There is no such shelf"
SHELF_TAKEN = "There is a shelf named %s already"
TOO_MANY_SHELVES = "A library has at most %d shelves: delete one first"
SHELVES_CHANGED = "The shelves changed in another window: read them again"
NOT_IN_ALBUM = "Choose a photo of the album"
PASSCODE_AT_PUBLISH = ("A passcode is kept only by a published Passcode album: publish it, or clear the passcode to "
                       "save.")
NO_DOWNLOAD = "This album is not offered for download"

#: The header's styles (full: the default, owner 2026-12-14), who may see an album (family alone, or also anyone holding
#: its link, or anyone holding its link and its passcode), and the page's switches, each on by default.
STYLES = ("full", "fade", "color")
FAMILY = "family"
VISIBILITIES = (FAMILY, "unlisted", "passcode")
SWITCHES = ("slideshow", "people", "download")
MOST_SHELVES = 100
#: What an asker needs: to look at an album, or to take it back to a draft (its owner's, or any admin's).
VIEW, UNPUBLISH = "view", "unpublish"

#: Picked for you (`suggest`): for what, and the album's column each fills.
COVER, HEADER = "cover", "header"
PICKED = ((COVER, "cover_id"), (HEADER, "header_id"))
#: The most photos scored for one ask, a sample spread over the album's days; a header is wide at this width / height.
MOST_SCORED = 200
WIDE = 1.4
#: A face the detector is this sure of, or one it recorded no certainty for (80,056 of photo_index's 176,119, counted
#: 2026-12-13), counts; its size counts up to this share of the picture's shorter side; faces count up to this many.
SURE = 0.7
BIG_FACE = 0.3
MOST_FACES = 4
#: The prompt a photo's vector is held against (its vector kept by tagpup.store.prompt_vectors, one a model key), and how
#: long the thread making it waits for the graphics card before it gives up (the next ask tries again).
PROMPT = "a sharp, bright photo of smiling people"
PROMPT_WAIT = 2.0
#: The thread making the prompt's vector, or None: one at a time in this process; an ask meanwhile starts no other.
_prompt_maker = None
_prompt_maker_lock = threading.Lock()


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _people(library):
    """The home's accounts (accounts.people): none when there is no accounts file yet."""
    return accounts.people(accounts.file_in(library.folder))


def _person(people, login):
    return next((person for person in people if person["login"] == login), None)


def _may_publish(admin):
    """Refused unless the asker's session may act as the admin (`admin`, the route's; decision A-1: the admin publishes;
    a contributor or viewer is told to ask). The one check to change to let others publish."""
    if not admin:
        raise Refused(ASK_THE_ADMIN)


def _may(cursor, asker, key, collection_id, need, people=(), admin=False):
    """The album ({column: value}, store.ALBUM_COLUMNS) of collection `collection_id` in the library keyed `key`, when
    `asker` may do what `need` asks: the ONE check (module doc). NotFound otherwise, with the body of an album not there."""
    found = store.album(cursor, key, collection_id) if collections.an_id(collection_id) else None
    if found is not None and need == UNPUBLISH and (admin or found["owner"] == asker):
        _may_publish(admin)
        return found
    if found is not None and need == VIEW and found["owner"] == asker:
        return found
    if found is not None and need == VIEW and _seen_by_family(found):
        person = _person(people, asker)
        if person is not None and collections.in_library(person, key):
            return found
    raise NotFound(NO_SUCH)


def _seen_by_family(album):
    """Family see every published album, whatever its visibility: unlisted and passcode only add a link (cut 4)."""
    return album["published_at"] is not None


def _owned(cursor, asker, key, collection_id):
    """The name of the asker's own collection `collection_id` in the library: what an album is made of. NotFound for
    anyone else's, a member's alike (A-5: an album is its collection's owner's); Refused for their Favorites, each
    person's own (collections.favorites_alone): every album write asks here."""
    found = store.access(cursor, asker, key, collection_id) if collections.an_id(collection_id) else None
    if found is None or found[2] != collections.OWN:
        raise NotFound(collections.NO_SUCH)
    collections.favorites_alone(cursor, asker, key, collection_id)
    return found[0]


def _text(value, kind):
    """`value` trimmed, or Refused with the rule of core.validation's `kind` it breaks (the editor checks the same as it
    is typed)."""
    if not isinstance(value, str):
        raise Refused(ONE_THING)
    value = validation.trim(value)
    problem = validation.problem(kind, value)
    if problem:
        raise Refused(problem)
    return value


def _photo(value):
    if value is not None and not collections.an_id(value):
        raise Refused(NOT_IN_ALBUM)
    return value


def _settings(changes):
    """{column: value} of the album changes asked ({title, description, cover, header, header_y, header_style,
    visibility, slideshow, people, download}, each optional), checked; Refused with a sentence for one out of bounds."""
    if not isinstance(changes, dict):
        raise Refused(ONE_THING)
    found = {}
    if "title" in changes:
        found["title"] = _text(changes["title"], "album title")
    if "description" in changes:
        found["description"] = _text(changes["description"], "album description")
    for name, column in (("cover", "cover_id"), ("header", "header_id")):
        if name in changes:
            found[column] = _photo(changes[name])
    if "header_y" in changes:
        value = changes["header_y"]
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
            raise Refused(ONE_THING)
        found["header_y"] = value
    if "header_style" in changes:
        if changes["header_style"] not in STYLES:
            raise Refused(ONE_THING)
        found["header_style"] = changes["header_style"]
    if "visibility" in changes:
        if changes["visibility"] not in VISIBILITIES:
            raise Refused(ONE_THING)
        found["visibility"] = changes["visibility"]
    for name in SWITCHES:
        if name in changes:
            if not isinstance(changes[name], bool):
                raise Refused(ONE_THING)
            found[name] = int(changes[name])
    return found


def _shelf_ids(value):
    if not isinstance(value, list) or len(value) > MOST_SHELVES or not all(map(collections.an_id, value)):
        raise Refused(ONE_THING)
    return list(dict.fromkeys(value))


def _save(library, asker, collection_id, changes, publish, withheld, admin):
    """{id, changed, published}: the asker's album of their collection made (a draft, titled as the collection, the
    defaults on) or changed, and published when `publish` (kept as published when it is already): one write, so two
    tabs publishing one collection at once make one album, the second an edit (A-4)."""
    asker, key = collections.owner_of(asker), library.file_key
    _may_publish(admin)
    settings = _settings(changes)
    passcode = _passcode(changes.get("passcode"))
    shelves = _shelf_ids(changes["shelves"]) if "shelves" in changes else None
    chosen = {settings[column] for column in ("cover_id", "header_id") if settings.get(column) is not None}
    if chosen:
        def items(cursor):
            _owned(cursor, asker, key, collection_id)
            return store.items(cursor, [collection_id])
        ids, _taken = collections.resolved(library, store.read(collections.file_of(library), items, nothing={}),
                                           withheld).get(collection_id, ([], {}))
        if chosen - set(ids):
            raise Refused(NOT_IN_ALBUM)
    picks = _picks_at_publish(library, asker, key, collection_id, settings) if publish else {}

    def saved(conn):
        name = _owned(conn, asker, key, collection_id)
        now = _now()
        found = store.album(conn, key, collection_id)
        made = found is None
        values = dict({"title": name} if made else {}, **settings)
        # Picked for you, written as the album's choice at Publish where the value is none still -- the body's null, or
        # none chosen before (two tabs: the first's pick is the second's choice): one rule, `_wanted`.
        for column, photo in picks.items():
            if _wanted(column, settings, found):
                values[column] = photo
        count = store.save_album(conn, collection_id, values, now)
        if shelves is not None:
            if set(shelves) - {shelf for shelf, _name in store.shelves(conn, key)}:
                raise Refused(NO_SHELF)
            count += store.shelve(conn, collection_id, shelves)
        if publish:
            count += store.set_published(conn, collection_id, now, now)
        album = store.album(conn, key, collection_id)
        if passcode is not link_tokens.KEEP and (album["published_at"] is None or album["visibility"] != "passcode"):
            raise Refused(PASSCODE_AT_PUBLISH)   # nowhere to keep it: refused in the write, never dropped unsaid
        links, dropped, made = _keep_link(conn, library, album, passcode, now)
        return count + links, album["published_at"] is not None, dropped, made
    changed, published, dropped, made = store.write(collections.file_of(library), saved)
    link_tokens.forget_pictures(library.folder, dropped)
    if made is not None:
        shown = linked(library, collection_id, made)   # None: taken back in another tab since
        alerts.tell(alerts.LINK_MADE_PUBLIC, len(shown[1]) if shown is not None else None)
    return {"id": collection_id, "changed": changed, "published": published}


def _passcode(value):
    """The hash of a passcode typed for the album's link (link_tokens.PASSCODE_LENGTH), or link_tokens.KEEP for none
    typed (the link's own kept)."""
    if value is None or value == "":
        return link_tokens.KEEP
    if not isinstance(value, str) or not link_tokens.PASSCODE_LENGTH[0] <= len(value) <= link_tokens.PASSCODE_LENGTH[1]:
        raise Refused(link_tokens.PASSCODE)
    return accounts.hash_password(value)


def _keep_link(conn, library, album, passcode, now):
    """(links changed, the id of one revoked or None, the id of one made or None): the album's live link made to match
    it, in its write `conn`: one while it is published and not `family`, behind `passcode` (a hash, or link_tokens.KEEP)
    when it is `passcode`."""
    collection_id = album["collection_id"]
    held = store.album_link(conn, collection_id)
    wanted = album["published_at"] is not None and album["visibility"] != FAMILY
    now_id, dropped, changed = link_tokens.keep_album_link(
        library.folder, conn, collections.file_of(library), collection_id, album["owner"], held, wanted,
        passcode if album["visibility"] == "passcode" else None, now)
    if now_id != held:
        store.set_album_link(conn, collection_id, now_id)
    return changed, dropped, now_id if now_id != held else None


def _wanted(column, settings, found):
    """Is the album's `column` (cover_id, header_id) Picked for you at Publish: its value none -- null in `settings`, or
    not named there and none chosen in `found` (the album's row, None before it is made)? Null at Publish means "pick
    for me"."""
    if column in settings:
        return settings[column] is None
    return found is None or found[column] is None


def _picks_at_publish(library, asker, key, collection_id, settings):
    """{column: photo id}: the top suggestion (`suggest`) for each of the album's cover and header `_wanted`, with the
    prompt's vector only as the home keeps it (Publish never waits for the graphics card)."""
    def unchosen(cursor):
        _owned(cursor, asker, key, collection_id)
        found = store.album(cursor, key, collection_id)
        return ([(which, column) for which, column in PICKED if _wanted(column, settings, found)],
                store.items(cursor, [collection_id]))
    wanted, items = store.read(collections.file_of(library), unchosen, nothing=([], {}))
    if not wanted:
        return {}
    ids, taken = _family_sees(library, items).get(collection_id, ([], {}))
    ranked = suggest(library, ids, taken)
    return {column: ranked[which][0]["id"] for which, column in wanted if ranked[which]}


def _family_sees(library, items):
    """collections.resolved of `items` as family see them: the library's hidden tag withheld, whoever asks."""
    return collections.resolved(library, items, library_settings.family_withheld(library))


def publish(library, asker, collection_id, changes=None, withheld=None, admin=False):
    """The asker's album of their collection published, made first when there is none, with `changes` (as `edit`).
    `admin`: may the asker's session act as the admin (module doc)."""
    return _save(library, asker, collection_id, changes or {}, True, withheld, admin)


def edit(library, asker, collection_id, changes, withheld=None, admin=False):
    """The asker's album of their collection changed, or made as a draft (Save draft): `changes` {title, description,
    cover, header (photo ids of the album, or null: its first photo), header_y (0-100), header_style, visibility,
    slideshow, people, download (true or false), shelves: [shelf ids] (exactly those it sits on)}, each optional."""
    return _save(library, asker, collection_id, changes, False, withheld, admin)


def unpublish(library, asker, collection_id, admin=False):
    """{id, changed, published: false}: the album back to a draft, its owner's alone again; any admin's to do, also
    to an album of someone who is the admin no longer."""
    asker, key = collections.owner_of(asker), library.file_key

    def drafted(conn):
        _may(conn, asker, key, collection_id, UNPUBLISH, admin=admin)
        now = _now()
        count = store.set_published(conn, collection_id, None, now)
        linked, dropped, _made = _keep_link(conn, library, store.album(conn, key, collection_id), link_tokens.KEEP,
                                            now)   # a draft has no link: none is made
        return count + linked, dropped
    changed, dropped = store.write(collections.file_of(library), drafted)
    link_tokens.forget_pictures(library.folder, dropped)
    return {"id": collection_id, "changed": changed, "published": False}


def shelves(library, asker, op, shelf=None, name=None, order=None, admin=False):
    """{changed, id, shelves: [{id, name}] in order}: the library's shelves changed, the admin's: `op` "create" (`name`;
    `id` the new shelf's), "rename" (`shelf`, `name`), "order" (`order`: every shelf's id, in the order wanted) or
    "delete" (`shelf`: its albums stay, on their other shelves or under More albums)."""
    asker, key = collections.owner_of(asker), library.file_key
    _may_publish(admin)
    if op in ("create", "rename"):
        name = _text(name, "shelf name")
    if op in ("rename", "delete") and not collections.an_id(shelf):
        raise Refused(NO_SHELF)
    if op == "order":
        order = _shelf_ids(order)
    elif op not in ("create", "rename", "delete"):
        raise Refused(ONE_THING)

    def changed(conn):
        held = [each for each, _name in store.shelves(conn, key)]
        made = None
        if op in ("rename", "delete") and shelf not in held:
            raise NotFound(NO_SHELF)
        if op in ("create", "rename"):
            other = store.shelf_named(conn, key, name)
            if other is not None and (op == "create" or other != shelf):   # a rename keeps its own name
                raise Refused(SHELF_TAKEN % name)
        if op == "create":
            if len(held) >= MOST_SHELVES:
                raise Refused(TOO_MANY_SHELVES % MOST_SHELVES)
            made = store.add_shelf(conn, key, name)
            count = 1
        elif op == "rename":
            count = store.rename_shelf(conn, key, shelf, name)
        elif op == "order":
            if sorted(order) != sorted(held):
                raise Refused(SHELVES_CHANGED)
            count = store.order_shelves(conn, key, order)
        else:
            count = store.delete_shelf(conn, key, shelf)
        return count, made, store.shelves(conn, key)
    count, made, rows = store.write(collections.file_of(library), changed)
    return {"changed": count, "id": made, "shelves": [{"id": each, "name": called} for each, called in rows]}


def _day(taken):
    """The day a photo was taken, YYYY-MM-DD, from photos.taken as the index recorded it ("2020:06:14 10:00:00"), or
    None for none."""
    return taken[:10].replace(":", "-") if taken else None


def _first(chosen, ids, there):
    """The chosen photo when the album holds it for this asker, else its first photo (None for none)."""
    return chosen if chosen in there else (ids[0] if ids else None)


# ---- Picked for you ------------------------------------------------------------------

def suggested(library, asker, collection_id, admin=False, prompt=None):
    """{cover, header: [{id, score, reason}] best first, scored, count}: the asker's own album's photos (or a
    collection's not yet one) suggested for its cover and its header, `suggest`'s; the admin's (A-1), as every change of
    an album. `prompt`, the route's: makes the prompt's vector afterwards when the home keeps none (`suggest`)."""
    asker, key = collections.owner_of(asker), library.file_key
    _may_publish(admin)

    def items(cursor):
        try:
            _owned(cursor, asker, key, collection_id)
        except Refused:
            raise NotFound(NO_SUCH) from None
        return store.items(cursor, [collection_id])
    ids, taken = _family_sees(library, store.read(collections.file_of(library), items, nothing={})).get(
        collection_id, ([], {}))
    ranked = suggest(library, ids, taken, prompt)
    return dict(ranked, scored=len(ranked[COVER]), count=len(ids))


def suggest(library, photo_ids, taken=None, prompt=None):
    """{COVER: [{id, score, reason}], HEADER: [...]}: at most MOST_SCORED of `photo_ids` (a sample spread over their days,
    `taken` {photo id: photos.taken}) scored once and ranked best first for an album's cover and for its header, the
    photos' own order between equal scores. A score is of the faces the detector is sure of (SURE, not excluded, not in
    the background) by count and size, how sharp and bright the photo's kept thumbnail is (a clip's poster:
    thumbnails.kept, never a file), and how near its vector is to PROMPT among those scored; the header's ranking weighs
    WIDE photos first. `reason` says what stands out ("sharp · bright · 3 faces"). Each part a photo lacks scores
    nothing, silently. The prompt's vector is the home's kept one; none kept, `prompt(text)` -> (model key, vector), the
    route's (tagpup.runtime.Runtime.text_vector), makes it afterwards on a thread of its own (`_make_prompt_later`)
    and this ask goes without it: an ask never waits for a model to load."""
    sample = _sample(list(photo_ids), taken or {})
    if not sample:
        return {COVER: [], HEADER: []}
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    try:
        rows = store_view.pick_rows(conn, sample)
        faces = store_faces.boxes_by_photo(conn, sample)
        model = library_settings.photo_key_on(conn)
        vectors = store_embeddings.vectors_of(conn, sample, model)
    finally:
        conn.close()
    pictures = thumbnails.kept(library, {photo_id: row[0] for photo_id, row in rows.items()})
    near = _nearness(vectors, _prompt_vector(library, model, prompt) if vectors else None)
    scored = [(n, photo_id) + _score(rows[photo_id], faces.get(photo_id, ()), pictures.get(photo_id), near.get(photo_id))
              for n, photo_id in enumerate(sample) if photo_id in rows]

    def ranked(header):
        each = []
        for n, photo_id, score, said, wide in scored:
            if header and wide:
                score, said = score + 1.1, said + ["wide"]   # above every other part together: wide photos first
            each.append((-score, n, {"id": photo_id, "score": round(score, 3), "reason": " \u00b7 ".join(said)}))
        return [one for _score_, _n, one in sorted(each, key=lambda one: one[:2])]
    return {COVER: ranked(False), HEADER: ranked(True)}


def _sample(ids, taken, most=MOST_SCORED):
    """At most `most` of `ids`, spread over the days they were taken (`taken`): each day as many as the others, as far as
    it holds them, evenly through it; more days than `most`, one from each of `most` days evenly through them."""
    if len(ids) <= most:
        return ids
    days = {}
    for photo_id in ids:
        days.setdefault(_day(taken.get(photo_id)), []).append(photo_id)
    groups = list(days.values())
    if len(groups) >= most:
        return [group[len(group) // 2] for group in (groups[int(i * len(groups) / most)] for i in range(most))]
    quota, left = [0] * len(groups), most
    while left:
        for i, group in enumerate(groups):
            if left and quota[i] < len(group):
                quota[i] += 1
                left -= 1
    return [group[int((k + 0.5) * len(group) / q)] for group, q in zip(groups, quota) for k in range(q)]


def _nearness(vectors, target):
    """{photo id: 0-1}: how near each vector is to the prompt's, the nearest of them 1 and the farthest 0 (a model's
    likeness is read against the others', never as a number of its own); none without a prompt or two to compare."""
    if target is None:
        return {}
    target = target / (np.linalg.norm(target) or 1.0)
    likeness = {}
    for photo_id, held in vectors.items():
        vector = np.frombuffer(held, dtype=np.float32)
        if vector.shape == target.shape:
            likeness[photo_id] = float(np.dot(vector, target) / (np.linalg.norm(vector) or 1.0))
    if len(likeness) < 2:
        return {}
    low, high = min(likeness.values()), max(likeness.values())
    return {photo_id: (value - low) / (high - low) if high > low else 0.0 for photo_id, value in likeness.items()}


def _within(value):
    return min(1.0, max(0.0, value))


def _score(row, faces, picture, near):
    """(score, [what stands out], wide) of one photo: its row (path, kind, width, height), its faces [(box, prob)], its
    kept thumbnail's bytes or None, its nearness to the prompt or None; `wide` when its picture is WIDE (a header's)."""
    _path, _kind, width, height = row
    size = (width, height) if width and height else None
    sure = [box for box in (images.parse_box(held) for held, prob in faces if prob is None or prob >= SURE)
            if not clustering.is_background(box, size)]
    said = []
    score = 0.35 * min(len(sure), MOST_FACES) / MOST_FACES
    if sure and size:
        score += 0.15 * _within(max(min(b[2] - b[0], b[3] - b[1]) for b in sure) / min(size) / BIG_FACE)
    shape = size
    if picture is not None:
        edges, brightness, contrast, shape = images.looks(picture)
        sharp = _within((math.log10(max(edges, 1.0)) - 1.5) / 1.5)
        light = 0.7 * _within(1 - abs(brightness - 130) / 130) + 0.3 * _within(contrast / 55)
        score += 0.25 * sharp + 0.15 * light
        said += ["sharp"] if sharp >= 0.7 else ["blurry"] if sharp <= 0.2 else []
        said += ["bright"] if light >= 0.7 and brightness >= 110 else ["dark"] if brightness < 60 else []
    if near is not None:
        score += 0.15 * near
    if sure:
        said.append("%d face%s" % (len(sure), "" if len(sure) == 1 else "s"))
    return score, said, bool(shape and shape[0] >= WIDE * shape[1])


def _prompt_file(library):
    return prompt_vectors.file_beside(collections.file_of(library))


def _kept_prompt(library, model):
    """The prompt's vector the home keeps for photo model `model`, or None: none kept, kept for other words, or a file
    that cannot be read (tagpup.store.prompt_vectors: made again)."""
    held = prompt_vectors.kept(_prompt_file(library), model, PROMPT)
    return None if held is None else np.frombuffer(held, dtype=np.float32)


def _prompt_vector(library, model, prompt):
    """PROMPT's vector under photo model `model` as the home keeps it, or None; none kept and a `prompt` to make it,
    made afterwards (`_make_prompt_later`): this ask goes on without it."""
    vector = _kept_prompt(library, model)
    if vector is None and prompt is not None:
        _make_prompt_later(library, model, prompt)
    return vector


def _make_prompt_later(library, model, prompt):
    """PROMPT's vector made by `prompt` on a thread of its own and kept, unless one is being made already in this process.
    Interrupted (the process ends) it keeps nothing, and the next ask starts it again; the model busy (the card's wait
    cut at PROMPT_WAIT, another set held), absent, on another key or failing keeps nothing either, said in the log."""
    global _prompt_maker

    def make():
        try:
            if _kept_prompt(library, model) is not None:   # another process kept it meanwhile
                return
            made_for, made = prompt(PROMPT)
            if made_for != model:
                return
            if not prompt_vectors.keep(_prompt_file(library), model, PROMPT, np.asarray(made, dtype=np.float32).tobytes()):
                logger.info("Picked for you could not keep the prompt's vector: it is made again next time")
        except Exception as why:   # the model busy, absent or failing: the next ask tries again
            logger.info("Picked for you goes on without the prompt's vector: %s", why)
    with _prompt_maker_lock:
        if _prompt_maker is not None and _prompt_maker.is_alive():
            return
        _prompt_maker = threading.Thread(target=make, name="album prompt", daemon=True)
        _prompt_maker.start()


def listed(library, asker, withheld=None, admin=False):
    """{shelves: [{id, name, albums}], more: [album], drafts: [album]}: the library's albums the asker may
    see, published, on each shelf in order and the rest under "More albums" (newest published first), and the asker's
    own drafts (newest changed first); a shelf holding none they may see is left out but for the admin (`admin`, the
    session's), who keeps the shelves. Whether the asker may publish is /api/me's `can`, not told here. An album: {id,
    title, count, first, last (days taken), published_at (null for a draft), cover: its card or null, live: does its
    collection hold a folder, mine; to
    its owner also visibility and published}, each from its collection's summary (collections.summaries: no folder's
    every photo read). One of someone else's holding nothing the asker may see is not listed."""
    asker, key = collections.owner_of(asker), library.file_key
    person = _person(_people(library), asker)
    family = person is not None and collections.in_library(person, key)

    def read(cursor):
        seen = [album for album in store.albums_of(cursor, key)
                if album["owner"] == asker or (family and _seen_by_family(album))]
        return (seen, store.shelves(cursor, key), store.placed(cursor, key),
                store.items(cursor, [album["collection_id"] for album in seen]))
    seen, rows, placed, items = store.read(collections.file_of(library), read, nothing=([], [], [], {}))
    summary = collections.summaries(library, items, {album["collection_id"]: album["cover_id"] for album in seen},
                                    withheld)
    seen = [album for album in seen if album["owner"] == asker or summary[album["collection_id"]][0]]
    covers = [summary[album["collection_id"]][4] for album in seen]
    cards = {card["id"]: card for card in library_view.cards(
        library, [cover for cover in covers if cover is not None], withheld=withheld)}

    def card(album):
        collection_id = album["collection_id"]
        count, _first_photo, low, high, cover = summary[collection_id]
        found = {"id": collection_id, "title": album["title"], "count": count, "first": _day(low),
                 "last": _day(high), "cover": cards.get(cover),
                 "live": any(kind == store.FOLDER_ITEM for kind, _photo, _folder in items[collection_id]),
                 "mine": album["owner"] == asker, "published_at": album["published_at"]}
        if found["mine"]:
            found.update(visibility=album["visibility"], published=album["published_at"] is not None)
        return found
    published = {album["collection_id"]: album for album in seen if album["published_at"] is not None}
    shelved = {}
    for shelf, collection_id in placed:
        if collection_id in published:
            shelved.setdefault(shelf, []).append(collection_id)
    on_a_shelf = {collection_id for each in shelved.values() for collection_id in each}
    newest = sorted(published.values(), key=lambda album: album["published_at"], reverse=True)
    drafts = sorted((album for album in seen if album["published_at"] is None), key=lambda album: album["changed"],
                    reverse=True)
    return {"shelves": [{"id": shelf, "name": name, "albums": [card(published[each]) for each in shelved.get(shelf, [])]}
                        for shelf, name in rows if admin or shelved.get(shelf)],
            "more": [card(album) for album in newest if album["collection_id"] not in on_a_shelf],
            "drafts": [card(album) for album in drafts]}


def published_by_everyone(data_folder):
    """[{id, title, library: its file key, made_by: a login, visibility, count}] of every published album of the home, any
    library's: the admin's (Admin, Sharing), beside collections.shared_by_everyone and as it: names and counts alone, no
    draft among them (`_seen_by_family`)."""
    def read(cursor):
        seen = [album for album in store.every_album(cursor) if _seen_by_family(album)]
        return seen, store.items(cursor, [album["collection_id"] for album in seen])
    seen, items = store.read(store.file_in(data_folder), read, nothing=([], {}))
    counts = collections.counted(data_folder, {album["collection_id"]: album["library"] for album in seen}, items)
    return [{"id": album["collection_id"], "title": album["title"], "library": album["library"],
             "made_by": album["owner"], "visibility": album["visibility"], "count": counts[album["collection_id"]]}
            for album in seen]


def _unsaved(cursor, asker, key, collection_id):
    """The album the asker's own collection would be made as, not yet saved (store.album_defaults, titled as the
    collection): what Publish as album opens the editor on, writing nothing until Save draft or Publish. NotFound, the
    body of an album not there, for anything else (another's collection, their Favorites, none)."""
    try:
        name = _owned(cursor, asker, key, collection_id)
    except (NotFound, Refused):
        raise NotFound(NO_SUCH) from None
    return dict(store.album_defaults(cursor), collection_id=collection_id, owner=asker, name=name, title=name,
                cover_id=None, header_id=None, published_at=None, changed=None)


def opened(library, asker, collection_id, withheld=None, admin=False):
    """{id, title, description, header_style, header_y, slideshow, people_shown (the People switch), download, cover,
    header (the chosen photo, or the first when the album no longer holds it for this asker), count, days: [{day: YYYY-MM-DD or null (undated, last), ids}] by Date Taken, oldest first, people: [{name, count,
    person, person_id}] and more_people (the views' names, selection.people's; given when the People switch is on, and to
    the owner), live, mine; to its owner also visibility, published, shelves: [shelf ids], and cover_moved and
    header_moved (the editor's "Picked again": a chosen photo the album no longer holds), collection (its name), saved
    (false: not yet an album, its defaults shown, to the admin -- `admin`, the session's -- of their own collection)}:
    one album open; to its owner when the admin, also `link`: {id, path, count, of} of its live link (`count` of the
    album's `of` photos as a link shows them, its owner's additions alone: `_link_told`), or null. NotFound for an
    album the asker may not see, or one of someone else's holding nothing they may see."""
    asker, key, people = collections.owner_of(asker), library.file_key, _people(library)

    def read(cursor):
        try:
            album = _may(cursor, asker, key, collection_id, VIEW, people)
        except NotFound:
            if not admin or store.album(cursor, key, collection_id) is not None:
                raise
            album = _unsaved(cursor, asker, key, collection_id)
        return (album, store.items(cursor, [collection_id])[collection_id],
                [shelf for shelf, each in store.placed(cursor, key) if each == collection_id],
                store.album_link(cursor, collection_id))
    found = store.read(collections.file_of(library), read, nothing=None)
    if found is None:
        raise NotFound(NO_SUCH)
    album, items, on, link_id = found
    ids, taken = collections.resolved(library, {collection_id: items}, withheld)[collection_id]
    mine = album["owner"] == asker
    if not ids and not mine:
        raise NotFound(NO_SUCH)
    there = set(ids)
    days = []
    for photo_id in ids:
        day = _day(taken[photo_id])
        if not days or days[-1]["day"] != day:
            days.append({"day": day, "ids": []})
        days[-1]["ids"].append(photo_id)
    named = {"people": [], "more_people": 0}
    if ids and (album["people"] or mine):
        tally = selection.people(library, selection.Selection(ids, None, (), None), withheld)
        named = {"people": [{name: each[name] for name in ("name", "count", "person", "person_id")}
                            for each in tally["people"]], "more_people": tally["more_people"]}
    reply = {"id": collection_id, "title": album["title"], "description": album["description"],
             "header_style": album["header_style"], "header_y": album["header_y"],
             "slideshow": bool(album["slideshow"]), "people_shown": bool(album["people"]),
             "download": bool(album["download"]),
             "cover": _first(album["cover_id"], ids, there), "header": _first(album["header_id"], ids, there),
             "count": len(ids), "days": days, "live": any(kind == store.FOLDER_ITEM for kind, _p, _f in items),
             "mine": mine, **named}
    if mine:
        reply.update(visibility=album["visibility"], published=album["published_at"] is not None, shelves=on,
                     collection=album["name"], saved=album["changed"] is not None,
                     cover_chosen=album["cover_id"] is not None, header_chosen=album["header_id"] is not None,
                     cover_moved=album["cover_id"] is not None and album["cover_id"] not in there,
                     header_moved=album["header_id"] is not None and album["header_id"] not in there,
                     link=_link_told(library, collection_id, items, link_id, asker) if admin else None)
    return reply


def _link_items(cursor, key, collection_id, share_id):
    """(the album, the items its owner added) of collection `collection_id` while its live link is `share_id`: published,
    not family's alone, and naming that link; else None (taken back, back to family, or another link made since)."""
    album = store.album(cursor, key, collection_id)
    if album is None or album["published_at"] is None or album["visibility"] == FAMILY \
            or store.album_link(cursor, collection_id) != share_id:
        return None
    return album, store.items(cursor, [collection_id], by=album["owner"])[collection_id]


def linked(library, collection_id, share_id):
    """(the album {column: value, cover, header}, [(photo id, document id)]) a live link `share_id` shows of album
    `collection_id`, or None when the album no longer gives that link (_link_items): the photos (not clips: a link's
    pictures are photos.shared_photos') of the items its owner added -- a member's addition is never made public (main
    session, 2026-12-14), folders as much as photos -- as family see them (_family_sees), in the views' order; `cover`
    and `header` the chosen photo when it is among them, else the first (`_first`, the one fallback), None for none. The
    ONE place a link's album and its photos are read (tagpup.services.share_links numbers them)."""
    found = store.read(collections.file_of(library), lambda cursor: _link_items(cursor, library.file_key, collection_id,
                                                                                share_id), nothing=None)
    if found is None:
        return None
    album, items = found
    ids, _taken = _family_sees(library, {collection_id: items}).get(collection_id, ([], {}))
    held = photos.shared_photos(library, ids)
    there = [photo_id for photo_id, _document in held]
    return dict(album, cover=_first(album["cover_id"], there, set(there)),
                header=_first(album["header_id"], there, set(there))), held


def still_linked(library, collection_id, share_id, photo_ids):
    """The ids of `photo_ids` the live link `share_id` of album `collection_id` shows now, as `linked` would, without
    resolving the album (collections.kept): what a link's Download asks before each picture. None when the album no
    longer gives that link."""
    found = store.read(collections.file_of(library), lambda cursor: _link_items(cursor, library.file_key, collection_id,
                                                                                share_id), nothing=None)
    if found is None:
        return None
    return collections.kept(library, found[1], photo_ids, library_settings.family_withheld(library))


def _link_told(library, collection_id, items, share_id, asker):
    """{id, path, count, of} of the album's live link, made again for its owner (link_tokens.address), or None: none, or
    ended (revoked from the links page, its maker no longer the admin). `count`: the photos the link shows (`linked`:
    its owner's additions alone); `of`: the photos of all the album's `items` on the same terms (photos, not clips, as
    family see them), so the editor can say a member's additions are not on the link."""
    if share_id is None:
        return None
    try:
        made = link_tokens.address(library.folder, share_id, asker)
    except (NotFound, Refused):
        return None
    shown = linked(library, collection_id, share_id)
    every, _taken = _family_sees(library, {collection_id: items}).get(collection_id, ([], {}))
    return {"id": made["id"], "path": made["path"], "count": len(shown[1]) if shown else 0,
            "of": len(photos.shared_photos(library, every))}


def download(library, asker, collection_id, withheld=None):
    """Download: a Download of the ZIP of the original files of the photos and clips of album `collection_id` the asker
    may see, as `opened` shows them (the same check and the same withholding). NotFound as `opened`; Refused when the
    album's Download switch is off for someone not its owner, and while another download of the asker's is being sent
    (photos.download: one at a time a person, a link's visitors too)."""
    asker, key, people = collections.owner_of(asker), library.file_key, _people(library)

    def read(cursor):
        return _may(cursor, asker, key, collection_id, VIEW, people), store.items(cursor, [collection_id])[collection_id]
    found = store.read(collections.file_of(library), read, nothing=None)
    if found is None:
        raise NotFound(NO_SUCH)
    album, items = found
    if not album["download"] and album["owner"] != asker:
        raise Refused(NO_DOWNLOAD)
    files = collections.files_of(library, items, withheld)
    if not files and album["owner"] != asker:
        raise NotFound(NO_SUCH)
    return photos.download(album["title"], photos.originals_zip([path for _photo_id, path in files]), ("person", asker),
                           holds=[photo_id for photo_id, _path in files])
