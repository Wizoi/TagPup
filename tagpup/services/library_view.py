"""The library as the views see it: which photos a source holds, the cards of a list of ids, and the navigator's counts
(docs/ARCHITECTURE.md, phase 9a; the SQL is tagpup.store.library_view).

A SOURCE says which photos: `all`; a `folder` (by its path, never an id) and, when asked, its subfolders; a
`keyword` -- the tag as the tree spells it -- and everything under it, or `keyword_only`, its node alone; a `person`
(the leaf name, as photo_people holds it: identity by id comes later); a `year`; `year_other`, the photos of a year
whose date names no month of it; a `month` ("2024-06"); `untagged`, the photos with no keyword (no value, as
`all`); a `day`, a window of month-days across a span of years ("12-27..01-02,1990..2025": On This Day, day_of), as
Today shows it: what the library hides from Today left out (services.today.hidden_of; #3942);
`any_of`, a list of those (at most MAX_MEMBERS): the
union of the rows selected in the navigator (phase 9, #672); or a `search` (phase 9e): {"all_of", "any_of", "none_of",
"words"} (search_of). `ids` answers the whole ORDERED list of a source's photo ids with the
TOTAL; `cards` turns any list of ids into cards. A `gathering` (its id) is shown alone: its candidates from the gather file
and its folder's photos (gathering_ids, gathering_cards); no union, search, selection or cover holds one.

* **Order**: by Date Taken (`photos.taken`, ExifTool's text, which sorts as time does), newest first, then id from the
  highest; photos with no date after them (order_of: a request naming none; the owner, 2026-12-12) -- or, asked (`order`,
  store.ORDERS), oldest first (the undated still after the dated, by id), by file name either way (ties by id), by caption either way (ties by id; photos with no
  caption after the captioned, by id in the order's direction, as the undated are), or by file size either way (ties by
  id; a size never read after the rest). Never by file time. The page
  holds the list and asks for the cards of the ids near its window.
* **A card** is small: id, file name, native path, taken, whether the photo is recorded damaged, and the
  thumbnail's URL by id (tagpup.services.thumbnails). One batch read of the columns it needs: no
  raw_metadata, no BLOB, no query for each photo. `cards` looks at no disk unless it is asked to; it may (`check_disk`, which the
  page's route asks): one stat per card, bounded for a network share, adds `stale` -- "changed" when the file's
  size and time no longer describe the row, "missing" when the file is gone -- and nothing to a card whose file
  is as the row says, is on a share that did not answer, cannot be read, or whose row was never stamped.
* **The navigator**: `navigator(library, section)` for `folders`, `keywords`, `people` or `dates`, each one query
  (or one read of a derived table) and a pass in memory -- the keywords' with the count of the photos with no keyword
  beside them, in the same snapshot; native paths, tag paths and names out, never ids. The folders also name the
  folders the library's index queue holds, marked, a folder just added among them before it holds a photo (_folders).
* **A browse row's cover**: `covers(library, section, rows)`, the newest photo of each row's own source, the first the
  phone's Grid shows of it (newest first, `taken-desc`), and its thumbnail's URL: a handful of rows near the phone's screen at a time, ids alone in one transaction.
* **What fails, and how it says so**: a root this machine does not place raises paths.RootsError, whose
  sentence the web layer's gate answers first; a request that cannot mean anything is `Refused`, with why. Reads
  only, on a read-only connection: nothing here migrates or writes a library.
"""
import datetime
import json
import os
import re
import time

from tagpup.core import dates, paths, vocabulary
from tagpup.core.result import NotFound, Refused
from tagpup.files import shares
from tagpup.services import faces as face_actions
from tagpup.services import thumbnails
from tagpup.services import folder_marks
from tagpup.services import gatherings
from tagpup.services import photos as photo_actions
from tagpup.services import roots as roots_service
from tagpup.store import db, gather, gather_review, person_ids
from tagpup.store import library_view as store
from tagpup.store import photos as store_photos
from tagpup.store import roots as store_roots
from tagpup.store import search_index

KINDS = store.KINDS
GATHERING = store.GATHERING
#: Why a gathering is refused where a source of the library's photos is asked: its candidates are not the library's yet.
SHOWN_ALONE = "A gathering is shown by itself: it is not part of a union or a search, nor a source of the library's photos."
SECTIONS = ("folders", "keywords", "people", "dates")

#: How long a batch of cards may spend looking at its files, in seconds: a share that answers every stat slowly (0.3 to 0.9 s)
#: never trips "away", and 200 of them in a row would hold the request for minutes. When the budget is spent the rest of the
#: batch is left unmarked, quietly (findings #570).
STAT_BUDGET_SECONDS = 1.5

#: What a card says of its file when the disk was looked at (`stale`).
CHANGED = "changed"
MISSING = "missing"

#: The most ids `ids` answers for one source, and the most cards `cards_of` answers for one ask.
MAX_IDS = 200_000
MAX_CARDS = 200

#: The most sources a union holds: the navigator's rows a person selected, compressed (a folder with every folder under it
#: is one). A union of more is refused with a sentence; its address would be longer than the server reads.
MAX_MEMBERS = 1000

#: The most browse rows one ask for covers names: the phone's Browse asks for the rows near its screen, 24 at a time
#: (docs/plans/phone-redesign.md).
MAX_COVERS = 24

ORDERS = store.ORDERS

_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_YEAR = re.compile(r"^\d{1,4}$")
_DAY = re.compile(r"^(\d{2})-(\d{2})\.\.(\d{2})-(\d{2}),(\d{1,4})\.\.(\d{1,4})$")


def _open(library, withheld=None):
    """A read-only connection to a library; a viewer's when `withheld` names the tag it is not shown the photos of
    (tagpup.web.state.withheld, store.withhold)."""
    if not os.path.exists(library.path):
        raise NotFound("There is no library at %s." % library.path)
    conn = db.connect(db.readonly_uri(library.path), uri=True)
    return store.withhold(conn, withheld) if withheld else conn


def opened(library, withheld=None):
    """A read-only connection to a library, for the services that read beside this one (tagpup.services.selection); a
    viewer's when `withheld` names a tag (_open)."""
    return _open(library, withheld)


# ---- The request's words, read ------------------------------------------------------------------

def source_of(library, kind, value=None, recursive=False, media=None):
    """The store's Source for a request's words, or Refused with why it means nothing; `media` (media_of) the one kind of
    its photos it holds, set on this source alone, never on a union's or a search's members. A folder is
    spelled by its first place when the library has roots (paths.canonical: the web layer's ingress does it
    for the request, this for a caller that is not one) and as the filesystem spells it (paths.stored).

    A union (`any_of`) is a list of sources, each {"kind", "value", "recursive"} -- as JSON text in a request's
    query, as a list in a body -- none of them a union, at least one and at most MAX_MEMBERS; the same source named
    twice is one. A union of one source is that source."""
    only = media_of(media)
    return _source_of(kind, value, recursive, _Canonical(library), member=False)._replace(only=only)


#: What a request's `media` may say: photos alone, videos alone; none (or "") is both.
MEDIA = (store.PHOTO, store.VIDEO)


def media_of(text):
    """The kind of photo a request's `media` keeps (store.PHOTO, store.VIDEO), None for both -- no `media`, or "" --, or
    Refused."""
    if text is None or text == "":
        return None
    if text not in MEDIA:
        raise Refused("media must be one of %s, or none for both." % ", ".join(MEDIA))
    return text


class _Canonical:
    """The library's canonicaliser, asked of its roots once for a request however many folders it names; and what it hides
    from Today, read once for a request however many day windows it names (`hidden`)."""

    def __init__(self, library):
        self.library, self.made, self.found, self.hides = library, False, None, None

    def hidden(self):
        if self.hides is None:
            from tagpup.services import today   # today reads its windows through this module
            self.hides = today.hidden_of(self.library)
        return self.hides

    def __call__(self, folder):
        if not self.made:
            self.found, self.made = roots_service.canonicaliser(self.library), True
        return self.found(folder) if self.found else folder


def _source_of(kind, value, recursive, canonical, member, alone=False):
    """The Source of one request's words; `alone`, a view shown by itself (ids), which alone may be a gathering's."""
    if kind not in KINDS:
        raise Refused("kind must be one of %s." % ", ".join(KINDS))
    if kind in (store.ALL, store.UNTAGGED):
        return store.Source(kind)
    if kind == store.ANY_OF:
        if member:
            raise Refused("A union cannot hold a union.")
        return _union_of(value, canonical)
    if kind == store.SEARCH:
        if member:
            raise Refused("A search cannot hold a search.")
        return _search_of(value, canonical)
    if not isinstance(value, (str, int)) or isinstance(value, bool) or not str(value).strip():
        raise Refused("A %s source needs a value." % kind)
    value = str(value)
    if kind == store.GATHERING:
        if not alone:
            raise Refused(SHOWN_ALONE)
        return store.Source(store.GATHERING, gathering_of(value))
    if kind == store.FOLDER:
        return store.Source(store.FOLDER, canonical(paths.stored(value.strip())), bool(recursive))
    if kind in (store.KEYWORD, store.KEYWORD_ONLY):
        tag = vocabulary.normalize(value)
        if not tag:
            raise Refused("A keyword source needs a tag.")
        return store.Source(kind, tag)
    if kind == store.PERSON:
        return store.Source(store.PERSON, value.strip())
    if kind in (store.YEAR, store.YEAR_OTHER):
        if not _YEAR.match(value.strip()):
            raise Refused("A year is up to four digits, as 2024.")
        return store.Source(kind, int(value.strip()))
    if kind == store.DAY:
        return store.Source(store.DAY, day_of(value.strip()) + (canonical.hidden(),))
    if not _MONTH.match(value.strip()):
        raise Refused("A month is written YYYY-MM, as 2024-06.")
    return store.Source(store.MONTH, value.strip())


def gathering_of(text):
    """The gathering id a request's value names (a whole number), or Refused."""
    text = str(text if text is not None else "").strip()
    if not text.isascii() or not text.isdigit() or len(text) > 18 or int(text) == 0:
        raise Refused("A gathering is named by its id, as 3.")
    return int(text)


def day_of(text):
    """The window a `day` source's text names -- "MM-DD..MM-DD,YYYY..YYYY", the month-days from and to (a window whose first
    is after its last wraps the year end) and the years from and to, all in -- as the store's (md_from, md_to, first_year,
    last_year), or Refused. day_text writes it back."""
    found = _DAY.match(text)
    if found:
        month_from, day_from, month_to, day_to, first_year, last_year = (int(part) for part in found.groups())
        if (all(1 <= month <= 12 and 1 <= day <= store.LONGEST[month - 1]
                for month, day in ((month_from, day_from), (month_to, day_to))) and first_year <= last_year):
            return ("%02d-%02d" % (month_from, day_from), "%02d-%02d" % (month_to, day_to), first_year, last_year)
    raise Refused("A day is written MM-DD..MM-DD,YYYY..YYYY, as 12-27..01-02,1990..2025: two days a year has (02-29 is "
                  "one), the first year not after the last.")


def day_text(window):
    """A DAY source's value as a request and a reply spell it (day_of reads it); what it hides is never spelled: it is the
    library's, read again with each request."""
    md_from, md_to, first_year, last_year = window[:4]
    return "%s..%s,%d..%d" % (md_from, md_to, first_year, last_year)


def _union_of(value, canonical):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise Refused("A union's value is a list of sources, as [{\"kind\": \"month\", \"value\": \"2024-07\"}].") from None
    if not isinstance(value, list) or not value:
        raise Refused("A union's value is a list of sources, at least one.")
    if len(value) > MAX_MEMBERS:
        raise Refused("That selects %d rows of the navigator; at most %d can be shown at once. Select fewer, or a "
                      "row above them." % (len(value), MAX_MEMBERS))
    members = []
    for each in value:
        if not isinstance(each, dict):
            raise Refused("Each source of a union is {\"kind\": ..., \"value\": ..., \"recursive\": ...}.")
        members.append(_source_of(each.get("kind"), each.get("value"), each.get("recursive"), canonical, member=True))
    members = list(dict.fromkeys(members))
    if len(members) == 1:
        return members[0]
    return store.Source(store.ANY_OF, tuple(members))


#: The parts a search's value may hold; anything else is refused (a misspelt "none_of" would otherwise be a search for more).
SEARCH_PARTS = ("all_of", "any_of", "none_of", "words")

#: The longest text of words a search reads.
MAX_WORDS = 500


def _search_of(value, canonical):
    """A search's Source, from its value -- {"all_of": [source], "any_of": [source], "none_of": [source], "words": text},
    each part optional; as JSON text in a request's query, an object in a body -- or Refused with why it means nothing.

    Each list holds sources of the kinds a union holds, at most MAX_MEMBERS. A union (`any_of`) in `any_of` or `none_of` is
    its sources (OR of an OR); in `all_of` it is one member, its photos ANDed with the rest: the navigator's selection,
    "within" which the search looks. A source named twice in a list is once. Words are text, at most MAX_WORDS
    characters, their blanks made single.

    A search that says nothing more than a source is that source, as a union of one is: no part at all is the whole
    library; `any_of` alone its union; one member of `all_of` alone that member."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise Refused("A search's value is {\"all_of\": [...], \"any_of\": [...], \"none_of\": [...], "
                          "\"words\": \"...\"}.") from None
    if not isinstance(value, dict):
        raise Refused("A search's value is {\"all_of\": [...], \"any_of\": [...], \"none_of\": [...], \"words\": \"...\"}.")
    unknown = sorted(str(key) for key in value if key not in SEARCH_PARTS)
    if unknown:
        raise Refused("A search has no part %s: its parts are %s." % (", ".join(unknown), ", ".join(SEARCH_PARTS)))
    words = value.get("words")
    if words is None:
        words = ""
    if not isinstance(words, str):
        raise Refused("A search's words are text.")
    if len(words) > MAX_WORDS:
        raise Refused("A search's words are at most %d characters." % MAX_WORDS)
    words = " ".join(search_index.terms(words))   # the terms that say something: Refused for too many
    lists = {}
    for part in ("all_of", "any_of", "none_of"):
        named = value.get(part)
        if named is None:
            named = []
        if not isinstance(named, list):
            raise Refused("A search's %s is a list of sources." % part)
        if len(named) > MAX_MEMBERS:
            raise Refused("A search's %s names %d sources; at most %d can be asked at once." % (part, len(named), MAX_MEMBERS))
        found = []
        for each in named:
            if not isinstance(each, dict):
                raise Refused("Each source of a search is {\"kind\": ..., \"value\": ..., \"recursive\": ...}.")
            kind = each.get("kind")
            if kind == store.SEARCH:
                raise Refused("A search cannot hold a search.")
            if kind == store.ANY_OF:
                union = _union_of(each.get("value"), canonical)
                if part != "all_of":
                    found += list(union.value) if union.kind == store.ANY_OF else [union]
                    continue
                found.append(union)
                continue
            found.append(_source_of(kind, each.get("value"), each.get("recursive"), canonical, member=True))
        found = list(dict.fromkeys(found))
        if len(found) > MAX_MEMBERS:
            raise Refused("A search's %s holds %d sources; at most %d can be asked at once." % (part, len(found), MAX_MEMBERS))
        lists[part] = tuple(found)
    all_of, any_of, none_of = lists["all_of"], lists["any_of"], lists["none_of"]
    if not words and not none_of:
        if not all_of:
            if not any_of:
                return store.Source(store.ALL)
            return any_of[0] if len(any_of) == 1 else store.Source(store.ANY_OF, any_of)
        if not any_of and len(all_of) == 1:
            return all_of[0]
    return store.Source(store.SEARCH, store.Search(all_of, any_of, none_of, words))


def described(source):
    """A Source as a reply names it: {"kind", "value", "recursive"}, a union's value the list of its sources so named, a
    search's {"all_of", "any_of", "none_of", "words"} with its lists so named."""
    if source.kind == store.ANY_OF:
        return {"kind": source.kind, "value": [described(member) for member in source.value], "recursive": False}
    if source.kind == store.SEARCH:
        search = source.value
        return {"kind": source.kind, "value": {"all_of": [described(member) for member in search.all_of],
                                               "any_of": [described(member) for member in search.any_of],
                                               "none_of": [described(member) for member in search.none_of],
                                               "words": search.words}, "recursive": False}
    if source.kind == store.DAY:
        return {"kind": source.kind, "value": day_text(source.value), "recursive": False}
    return {"kind": source.kind, "value": source.value, "recursive": source.recursive}


def order_of(text):
    """The order a request's `order` names (store.ORDERS; none: by Date Taken, newest first -- the owner, 2026-12-12:
    people look for recent photos more than old ones), or Refused."""
    if text is None or text == "":
        return store.TAKEN_DESC
    if text not in store.ORDERS:
        raise Refused("order must be one of %s." % ", ".join(store.ORDERS))
    return text


# ---- The ids ---------------------------------------------------------------------------------------

def ids(library, kind, value=None, recursive=False, cap=None, order=None, media=None, withheld=None, show=None,
        aside=None, data_folder=None):
    """{"source", "order", "media", "total", "ids", "complete", "videos", "of", "months", "undated"}: the whole ordered id
    list of a source, of its
    photos of the one kind `media` names (media_of; None: both), for a page that
    jumps to the middle of it. At most `cap` ids (MAX_IDS); `total` is the source's, `complete` false
    when the list was cut. `videos` the ids of the source's clips, by id (store.view_ids): the view's count by kind is
    their number and `total` less it, the page's to show, never to count (#2569). `of` is how many photos the source holds of
    either kind, `total` when `media` is none (store.view_ids). `months` ([{"month": "YYYY-MM", "count"}]) and `undated`,
    in the two orders by Date Taken: the months of the ids listed in the list's order, one entry for each run, and how many
    of them have no date, after every dated -- what the date strip jumps by (docs/plans/timeline-scrubber.md); `[]` and 0 in
    another order. One transaction of ids and their months alone: no card, no BLOB. A gathering's (`data_folder` the
    home's, where the gather file is) is gathering_ids'; `show` and `aside` are its alone."""
    source = _source_of(kind, value, recursive, _Canonical(library), member=False, alone=True)._replace(only=media_of(media))
    order = order_of(order)
    if source.kind == store.GATHERING:
        return gathering_ids(library, data_folder, source, order, show, aside, MAX_IDS if cap is None else cap, withheld)
    if show or aside:
        raise Refused("show and aside narrow a gathering's view alone.")
    conn = _open(library, withheld)
    try:
        found, total, videos, of, months, undated = store.view_ids(conn, source, MAX_IDS if cap is None else cap, order)
    finally:
        conn.close()
    return {"source": described(source), "order": order, "media": source.only, "total": total, "ids": found,
            "complete": len(found) == total, "videos": videos, "of": of, "months": months, "undated": undated}


def read_ids(text, signed=False):
    """The photo ids a request's `ids=1,2,3` says, each once, in order. Refused for more than MAX_CARDS, for anything
    that is not a whole number, or for one no photo id could be. `signed`: a gathering's view, whose candidates are their
    ids negated (gathering_ids), names some below zero."""
    if text is None or not text.strip():
        raise Refused("ids needs photo ids, as ids=1,2,3.")
    found = []
    for part in text.split(","):
        part = part.strip()
        digits = part[1:] if signed and part.startswith("-") else part
        if not digits.isascii() or not digits.isdigit() or len(digits) > 18:
            raise Refused("ids must be whole numbers separated by commas, as ids=1,2,3.")
        if int(part) not in found:
            found.append(int(part))
    if len(found) > MAX_CARDS:
        raise Refused("Ask for at most %d photos at a time." % MAX_CARDS)
    return found


def photo(library, photo_id, fields, withheld=None):
    """The photo `photo_id` as the page reads a photo of a folder (services.photos.page_record): what the details panel
    shows and edits by path. NotFound when the library has no such photo.

    Built as the folder scan builds one: the file's stamp is taken and set against the row's, and the row's tags,
    people and captions are the record only where it describes the file. A file that differs, or a row with no
    stamp (made for a photo nobody read), is READ with ExifTool; the panel sends the whole tag list on a save, and a
    list built from a row that says less than the file would write over what the file holds. The record's mtime and
    size are the FILE's, which a write then names (tagpup.services.tagging.save_photo). A file that is gone is the
    row's record with `missing` set.

    With `withheld` (a viewer in a library with a hidden tag) the file's metadata is never read: the row decides what
    they are not shown, so it is also what they are told of a photo, as the grid and its bytes follow it until a sync
    brings the row up to the file, whether the file says more or less. With no hidden tag, `withheld` is None for a
    viewer too."""
    conn = _open(library, withheld)
    try:
        row = store.photo_row(conn, photo_id) if 0 < photo_id < 2 ** 62 else None
    finally:
        conn.close()
    if row is None:
        raise NotFound("There is no photo %d in this library." % photo_id)
    path, mtime, size, tags, people, captions, raw, year, kind = row
    stamp = photo_actions.file_stamp(path)
    if stamp is not None and not withheld and not store_photos.describes(mtime, size, stamp):
        record = photo_actions.read_file(library, path, fields, stamp)
    else:
        record = photo_actions.page_record(path, {
            "tags": json.loads(tags) if tags else [], "people": json.loads(people) if people else [],
            "captions": json.loads(captions) if captions else [], "raw_metadata": json.loads(raw) if raw else {},
            "year": year}, mtime if stamp is None else stamp[0], size if stamp is None else stamp[1])
        if stamp is None:
            record["missing"] = True
    record["id"] = photo_id
    record["media"] = kind
    return record


def disk_mark(path, mtime, size):
    """What the disk says of the file a row describes: MISSING when it is not there, CHANGED when its size and time are
    other than the row's (the folder scan's own test, store.photos.describes), else None. None too when the file
    cannot be read, when its share did not answer in time (a share found away is answered at once, so a page of cards
    on it waits once: shares.stamp_of), and when the row was never stamped -- Suggest's row for a photo nobody
    read holds no size or time to compare, and 'changed' would claim a difference nothing knows of."""
    stamp = shares.stamp_of(path)
    if stamp is None:
        return MISSING
    if stamp is shares.CANNOT_READ or stamp is shares.UNANSWERED:
        return None
    if mtime is None or size is None:
        return None
    return None if store_photos.describes(mtime, size, stamp) else CHANGED


def find(library, photo_path, withheld=None):
    """The id of the photo at `photo_path`, as the move from a folder on disk to its library view looks for the photo it
    was looking at (phase 9c): None when the library holds no photo there (asked speculatively, so not an error: a 404 is
    a line in the browser's console each time). Refused for a path that is not text."""
    if not isinstance(photo_path, str) or not photo_path.strip():
        raise Refused("find needs the path of a photo.")
    conn = _open(library, withheld)
    try:
        found = store.photo_id_of(conn, paths.stored(photo_path.strip()))
    finally:
        conn.close()
    return found


def _cards(conn, photo_ids, check_disk=False):
    held = store.card_rows(conn, photo_ids)
    marks = face_actions.marks(conn, list(held))   # `faces`: every face named, or one waiting (faces.mark_of)
    found = []
    started = time.monotonic()
    for photo_id in photo_ids:
        row = held.get(photo_id)
        if row is None:
            continue   # deleted since the page was read
        path, mtime, size, taken, kind, captions = row
        # `media`: 'photo' or 'video' (photos.kind), which the page shows a picture or plays by (/api/video-file);
        # `mtime`: the row's stamp, which the page versions the file's address by (web/common/file-addresses.js);
        # `title`: what the card is labelled by, as a folder's card is (grid.js), else a view read again showed file
        # names where the photos have titles (2026-12-11).
        card = {"id": photo_id, "name": os.path.basename(path), "path": path, "taken": taken,
                "thumb": thumbnails.url(photo_id, mtime), "mtime": mtime, "media": kind, "title": _title(captions)}
        if photo_id in marks:
            card["faces"] = marks[photo_id]
        if check_disk and time.monotonic() - started < STAT_BUDGET_SECONDS:
            mark = disk_mark(path, mtime, size)
            if mark:
                card["stale"] = mark
        found.append(card)
    return found


def _title(captions):
    """A card's title from its row's stored `captions` (JSON text): the first, which store.photos writes as
    fields.extract_captions orders them, so it is fields.title_of of the row's metadata (counted 2026-12-11: no row of
    the five libraries differs); "" for none. The row's raw_metadata is not read for a card."""
    held = json.loads(captions) if captions else []
    return held[0] if held else ""


def cards(library, photo_ids, check_disk=False, withheld=None):
    """The cards of the photos `photo_ids`, in that order: those that have no photo (deleted since) are left out.
    One read in batches, whatever the number; with `check_disk`, one stat of each file besides (at most MAX_CARDS
    when the ids come from read_ids), adding `stale` where the disk differs from the row."""
    conn = _open(library, withheld)
    try:
        return _cards(conn, list(photo_ids), check_disk)
    finally:
        conn.close()


# ---- A gathering's view (docs/plans/gather-redesign.md, V1) ------------------------------------------------

#: What a gathering's view shows of its candidates (`show`, the page's Show): every one, the undecided, the kept or the
#: rejected (their status). Its library photos are shown with every one, and with no Set aside; Saved shows those its
#: imports became alone (step 4's grid: DECISIONS 2026-12-19, "A GATHERING ENDS AT ITS STEP 4"), no candidate.
SHOWS = {"all": None, "undecided": gather.PENDING, "kept": gather.APPROVED, "rejected": gather.REJECTED,
         "saved": gather.IMPORTED}
#: Which candidates set aside it shows (`aside`, the page's Set aside), alone: those a photo of the library has already
#: (duplicate_of_photo_id), those taken outside the gathering's dates (out_of_window), the near matches to check (stacked).
#: The first two are listed under their Set aside alone, never with no Set aside, whatever the Show; a near match is in
#: both (the main session, 2026-12-18: the canvas's chips hold what is set aside, a near match is still to decide).
#: A duplicate of another candidate (duplicate_of) is listed nowhere: the one it repeats is.
ASIDE = ("library", "dates", "near")
#: A gathering's view is read by Date Taken alone, either way.
GATHERING_ORDERS = (store.TAKEN, store.TAKEN_DESC)
#: How a library photo's `taken` is spelled (ExifTool's text): a candidate's card and the date strip say its time so.
_TAKEN_TEXT = "%Y:%m:%d %H:%M:%S"


def _local_taken(instant, zone):
    """A candidate's `taken_at` (a UTC instant) as a library photo's `taken` text: its wall clock in the gathering's zone."""
    if instant is None:
        return None
    when = datetime.datetime.strptime(instant, dates.INSTANT).replace(tzinfo=datetime.timezone.utc)
    return when.astimezone(zone).strftime(_TAKEN_TEXT)


def _library_items(library, folder, imported, zone, withheld):
    """The library photos a gathering's view holds, each once, as (instant, 0, photo id, view id, taken, kind): the
    photos of its folder (row form; None, or a folder the library no longer holds: none) and those its imports became
    (`imported`, {photo id: (taken_at, kind)}) that the library still has. One read-only transaction of the library."""
    conn = _open(library, withheld)
    try:
        db.begin(conn)
        taken, clips = {}, set()
        if folder is not None:
            source = store.Source(store.FOLDER, paths.from_row(folder, store_roots.roots_for(conn)), False)
            taken = store.source_taken(conn, source)
            clips = set(store.source_taken(conn, source._replace(only=store.VIDEO)))
        held = store.existing_ids(conn, [photo_id for photo_id in imported if photo_id not in taken])
    finally:
        conn.close()
    items = [(dates.instant_of(text, zone), 0, photo_id, photo_id, text,
              store.VIDEO if photo_id in clips else store.PHOTO) for photo_id, text in taken.items()]
    return items + [(imported[photo_id][0], 0, photo_id, photo_id, _local_taken(imported[photo_id][0], zone),
                     imported[photo_id][1]) for photo_id in held]


def gathering_ids(library, data_folder, source, order, show, aside, cap, withheld=None):
    """`ids`' reply for a gathering's view, with its `show` and `aside`: the candidates of the gathering (each its id
    NEGATED, so no candidate is taken for a library photo of the same number) that `show` (SHOWS) and `aside` (ASIDE) keep
    (with no Set aside, none a photo of the library has or taken outside the dates),
    and with every one and no Set aside the library's photos of its folder (its own, not its subfolders') and those its
    imports became (an imported candidate is shown once, as the library photo it is); Saved, those its imports became alone. By Date Taken (`order`,
    GATHERING_ORDERS: the candidate's taken_at, the photo's taken read in the gathering's zone), then library photos before
    candidates and each by its own id, all in the order's direction; the undated after. `set_aside` counts, whatever the
    Show, the candidates of each Set aside but Near matches (ASIDE's "library" and "dates": what each would list, of the
    kind shown; one in a library copy taken outside the dates is of "library" alone), so the page names what no Set aside leaves out. NotFound for a gathering not there or of another
    library; no gather file (nothing gathered yet) is an empty view."""
    if order not in GATHERING_ORDERS:
        raise Refused("A gathering is shown by Date Taken: order is taken or taken-desc.")
    show = show or "all"
    if show not in SHOWS:
        raise Refused("show must be one of %s." % ", ".join(SHOWS))
    if aside not in (None, "") + ASIDE:
        raise Refused("aside must be one of %s, or none." % ", ".join(ASIDE))
    aside = aside or None
    reply = {"source": described(source), "order": order, "media": source.only, "show": show, "aside": aside}
    found = gather.read(gather.file_in(data_folder), lambda conn: (gatherings.owned(conn, library, source.value),
                                                                   gather_review.viewed(conn, source.value)))
    if found is None:
        return dict(reply, total=0, ids=[], complete=True, videos=[], of=0, months=[], undated=0,
                    set_aside={"library": 0, "dates": 0})
    row, candidates = found
    zone = dates.zone_named(row[5])
    items, imported = [], {}
    set_aside = {"library": 0, "dates": 0}
    for candidate_id, taken_at, kind, status, out, stack, in_library, imported_into, photo_id in candidates:
        if status == gather.IMPORTED:
            if imported_into == library.file_key and photo_id is not None:
                imported[photo_id] = (taken_at, kind)
            continue
        if status == gather.DUPLICATE and in_library is None:
            continue   # a duplicate of a candidate shown: the one it repeats stands for it
        # The one Set aside that takes it out of the plain view, the library first: it is listed under that alone and
        # counted in that bucket alone, so the strip's numbers add up to the gathering.
        reason = "library" if in_library is not None else "dates" if out else None
        if reason and source.only in (None, kind):
            set_aside[reason] += 1
        if SHOWS[show] not in (None, status) or (aside == "near" and stack is None) \
                or (aside in ("library", "dates") and reason != aside) or (aside is None and reason):
            continue
        items.append((taken_at, 1, candidate_id, -candidate_id, _local_taken(taken_at, zone), kind))
    if show == "all" and aside is None:
        items += _library_items(library, row[2], imported, zone, withheld)
    elif show == "saved" and aside is None:   # an imported candidate is no candidate (above): the photo it became
        items += _library_items(library, None, imported, zone, withheld)
    of = len(items)
    if source.only is not None:
        items = [each for each in items if each[5] == source.only]
    newest = order == store.TAKEN_DESC
    dated = sorted((each for each in items if each[0] is not None), key=lambda each: each[:3], reverse=newest)
    undated = sorted((each for each in items if each[0] is None), key=lambda each: each[1:3], reverse=newest)
    listed = (dated + undated)[:cap]
    return dict(reply, total=len(items), ids=[each[3] for each in listed], complete=len(listed) == len(items),
                videos=sorted(each[3] for each in items if each[5] == store.VIDEO), of=of,
                months=store.month_runs([(each[3], (each[4] or "")[:7]) for each in dated[:cap]]),
                undated=len(listed) - min(len(dated), len(listed)), set_aside=set_aside)


def gathering_cards(library, data_folder, gathering_id, view_ids, withheld=None):
    """The cards of a gathering's view of the ids `view_ids` (gathering_ids': a library photo by its id, a candidate by its
    id negated), in that order, those not there left out. A library photo's is `cards`' (its file looked at), with
    `in_folder` true; a candidate's from the gather file in the same shape -- `name` the name it was sent under, `path`
    "", `taken` its wall clock in the gathering's zone, `thumb` its picture (/api/gather/picture; None once the
    gathering is finished: its held files were let go) -- with its `candidate` id, `status`, `source`, `contributor`,
    `size`, `width`, `height`, `stack`, `out_of_window`, `duplicate_of_photo_id`, `late` (a guest sent it past its
    drop link's date), `added_by` (who added an item its service credits to `contributor`: the admin who pasted an
    album's link; None for every other) and `album` (its album's name, while the album is in the gathering), the
    `caption` the owner gave it and `describable` (POST /api/gather/describe would take it:
    gather_review's one rule), `in_folder` false. NotFound for a
    gathering not there or of another library; no gather file is no card."""
    wanted = [-each for each in view_ids if each < 0]
    found = gather.read(gather.file_in(data_folder), lambda conn: (
        gatherings.owned(conn, library, gathering_id),
        gather_review.cards_of(conn, gathering_id, wanted) if wanted else []))
    if found is None:
        return []
    row, rows = found
    zone, ended = dates.zone_named(row[5]), not gather.is_open(row[7])
    held = {}
    for each in rows:
        one = dict(zip(gather_review.CARD_KEYS, each))
        held[-one["id"]] = {
            "id": -one["id"], "candidate": one["id"], "name": one["original_name"] or "", "path": "",
            "taken": _local_taken(one["taken_at"], zone),
            "thumb": None if ended else "/api/gather/picture?candidate=%d&view=thumb" % one["id"],
            "media": one["kind"], "title": one["title"] or "", "status": one["status"], "source": one["source"],
            "contributor": one["contributor"], "size": one["size"], "width": one["width"], "height": one["height"],
            "stack": one["stack"], "out_of_window": bool(one["out_of_window"]),
            "duplicate_of_photo_id": one["duplicate_of_photo_id"], "late": bool(one["late"]),
            "added_by": one["added_by"], "album": one["album"],
            "caption": one["caption"] or "", "describable": bool(one["describable"]), "in_folder": False}
    photo_ids = [each for each in view_ids if each > 0]
    if photo_ids:
        held.update((card["id"], dict(card, in_folder=True))
                    for card in cards(library, photo_ids, check_disk=True, withheld=withheld))
    return [held[each] for each in view_ids if each in held]


# ---- A browse row's cover ---------------------------------------------------------------------------

#: What a cover request's rows are, said when they are not.
ROWS_SAID = ("rows are a list of {\"id\": the row's id, \"kind\": ..., \"value\": ..., \"recursive\": ...}: each row "
             "and the source a tap on it opens.")


def covers(library, section, rows, withheld=None):
    """{"section", "covers": [{"id", "photo", "thumb"}]}: for each browse row of `section` (SECTIONS) the page names,
    the newest photo of the row's own source -- the photos a tap on the row opens, the first of them as a view opened with
    no order shows them, newest first (store.TAKEN_DESC: the undated after the dated, the last by id first; the owner, 2026-12-12:
    a person's cover is who they are now, not their earliest photo) -- and the URL of its thumbnail (thumbnails.url: a clip's is its poster),
    in the order asked. `photo` and `thumb` are None for a row whose source holds no photo now: a folder emptied, a tag
    no photo carries any more, a row the library no longer has.

    `rows` is a list -- or that list as JSON text, a request's -- of at most MAX_COVERS {"id", "kind", "value",
    "recursive"}: the row's id as the page's model names it (navigator-model.js), which the reply gives back, and its
    source as the page would open it (`specOfMembers`: one source, or a union of the rows under it); a row named twice is
    once. Refused for anything else, with why. Every row's first photo is read in ONE transaction, ids alone
    (store.all_ids, the read `ids` makes, capped at one), and their stamps in one more read of it (store.card_rows): no
    BLOB, no card, no disk looked at; `p.taken` is indexed, read either way. The rows of the phone's Browse are counted per level (the widest of the live
    libraries, 2026-11-23: 257 keywords, 203 folders), so the page asks for those near its screen, never a level whole."""
    if section not in SECTIONS:
        raise Refused("section must be one of %s." % ", ".join(SECTIONS))
    canonical = _Canonical(library)
    asked = [(row_id, _source_of(each.get("kind"), each.get("value"), each.get("recursive"), canonical, member=False))
             for row_id, each in _rows_of(rows)]
    conn = _open(library, withheld)
    try:
        db.begin(conn)
        first = {row_id: store.all_ids(conn, source, 1, store.TAKEN_DESC)[0] for row_id, source in asked}
        stamps = store.card_rows(conn, [found[0] for found in first.values() if found])
    finally:
        conn.close()
    said = []
    for row_id, _ in asked:
        photo_id = first[row_id][0] if first[row_id] else None
        said.append({"id": row_id, "photo": photo_id,
                     "thumb": None if photo_id is None else thumbnails.url(photo_id, stamps[photo_id][1])})
    return {"section": section, "covers": said}


def _rows_of(rows):
    """[(row id, {"kind", "value", "recursive"})] of a cover request's `rows`, each row once, or Refused."""
    if isinstance(rows, str):
        try:
            rows = json.loads(rows)
        except ValueError:
            raise Refused(ROWS_SAID) from None
    if not isinstance(rows, list) or not rows:
        raise Refused(ROWS_SAID)
    if len(rows) > MAX_COVERS:
        raise Refused("Ask for the covers of at most %d rows at a time." % MAX_COVERS)
    named = {}
    for each in rows:
        if not isinstance(each, dict) or not isinstance(each.get("id"), str) or not each["id"]:
            raise Refused(ROWS_SAID)
        named.setdefault(each["id"], each)
    return list(named.items())


# ---- The navigator ----------------------------------------------------------------------------------

def navigator(library, section, indexing=None, withheld=None):
    """The counts of one section of the navigator: `folders` {"folders": [{path, name, parent, direct,
    recursive, queue}]} (_folders; `indexing`, a function answering what the library's index queue holds now,
    IndexQueue.active, asked before the tree is read), `keywords` {"keywords": [{tag, name, parent, count}], "untagged":
    the photos with no keyword} -- both read in one snapshot, so a photo tagged meanwhile is counted once --, `people` {"people": [{name, count, group, person}],
    "groups": [{tag, name, parent, count}], "unfiled"} -- each person under the tag of the branch they are filed in (None:
    not filed), the branches above people with the photos naming anyone under them, and the photos naming someone not
    filed (store.people_groups) --, `dates` {"years": [{year, count, months: [{month, count}], other}], "undated"}. Each
    is one read of the library."""
    if section not in SECTIONS:
        raise Refused("section must be one of %s." % ", ".join(SECTIONS))
    conn = _open(library, withheld)
    try:
        if section == "folders":
            # The queue first: a folder whose index ends between the two reads is marked once more, and the page reads
            # the section again while one is marked; read after, it would show unmarked with its last photos uncounted.
            held = indexing() if indexing else None
            return {"folders": _folders(store.folders(conn), held)}
        if section == "keywords":
            db.begin(conn)
            return {"keywords": _keywords(store.keyword_counts(conn)), "untagged": store.count(conn, store.Source(store.UNTAGGED))}
        if section == "people":
            counted = store.people_counts(conn)
            group_of, groups, unfiled = store.people_groups(conn, counted)
            tag_of = {group["id"]: group["tag"] for group in groups}
            everyone = person_ids.Directory.read(conn)
            # `group` is the navigator's own (the tag of the branch the person is filed in); `person` is the person.
            return {"people": [{"name": person.name, "count": count,
                                "group": group_of.get(person.id),
                                "person": everyone.of_id(person.id), "person_id": person.id}
                               for person, count in counted],
                    "groups": [{"tag": group["tag"], "name": group["name"], "parent": tag_of.get(group["parent_id"]),
                                "count": group["count"]}
                               for group in sorted(groups, key=lambda group: vocabulary.tag_sort_key(group["tag"]))],
                    "unfiled": unfiled}
        return store.date_counts(conn)
    finally:
        conn.close()


def _folders(tree, held=None):
    """The Folders tab's list, parents before children: each folder of the tree with `queue` -- INDEXING or QUEUED
    while the library's index queue (`held`, IndexQueue.active's answer) is indexing it or holds it waiting
    (folder_marks.queue_marks, the one reading of the queue's words), else None --
    and each folder the queue holds that the tree has not yet, counted 0 under the nearest folder above it that is listed
    (paths.row_parent, the rule the tree's own parents are made by), so a folder just added is in the tab at once. As
    its photos are indexed the tree holds it and it is the tree's row, once, its mark kept until the queue lets it go.
    Another library's queue is its own: `held` is this library's."""
    marks = folder_marks.queue_marks(held)
    path_of = {each["id"]: each["path"] for each in tree}
    listed = {}
    for each in tree:
        key = paths.key(each["path"])
        listed[key] = {"path": each["path"], "name": each["name"], "parent": path_of.get(each["parent_id"]),
                       "direct": each["direct"], "recursive": each["recursive"], "queue": marks.pop(key, (None, None))[1]}
    for key, (job, mark) in marks.items():
        listed[key] = {"path": job["folder"], "name": job["name"], "parent": None, "direct": 0, "recursive": 0,
                       "queue": mark}
    for key, (job, _mark) in marks.items():
        above = paths.row_parent(job["folder"])
        while above is not None and paths.key(above) not in listed:
            above = paths.row_parent(above)
        if above is not None:
            listed[key]["parent"] = listed[paths.key(above)]["path"]
    return sorted(listed.values(), key=lambda each: store_roots.path_order(each["path"]))


def _keywords(nodes):
    tag_of = {node["id"]: node["tag"] for node in nodes}
    return [{"tag": node["tag"], "name": node["name"], "parent": tag_of.get(node["parent_id"]), "count": node["count"]}
            for node in sorted(nodes, key=lambda node: vocabulary.tag_sort_key(node["tag"]))]

