"""On This Day (docs/plans/on-this-day.md, cut 2): the device's date, a day, a week or a month of the year, and the photos
of it in every past year -- one card a year, newest first, its bursts folded to one a minute, five picks and how many
more, a title -- with the hero of them all; and when the window holds nothing, the next one that does and why (`story`).

* **The window** (`window_of`): the day; the week, the day and three either side, wrapping the year end; the calendar
  month, its 1st to its longest day (02-29 for February, so the month holds its batch-dated 1st: store.library_view.DAY).
  Feb 29 shows on Feb 28 and Mar 1 of a year with no 29th. Past years only: the years before the one the window of the
  date began in (the week of Jan 1 began the December before). A day ends at midnight as `taken` reads (the owner,
  2026-12-07: the device's local time, which is what a photo's Date Taken records).
* **A card**: the photos of one year of the window, a wrapping window's January under the year it began in. Bursts
  folded: of the photos (or the clips) of one minute, the best alone is a pick. The best: most faces not excluded, then
  the largest face, then the most stars, then the lowest id -- a total order, so a date gives the same cards and hero
  every time; a clip comes after every photo. `more` is how many of the year's photos in the window are not picked, what
  the grid of the year's window (`window`) holds beyond them. Its title is its first pick's -- the photo the card and the
  stage show first --: its caption, else its folder's name without the date in front ("2016-12-08 - Decorating" says
  "Decorating"; the owner's folders are named so), None for neither (#4087); `ago` how many years before the date's.
* **The hero**: the best photo of the window, never a clip; None when it holds clips alone.
* **The fallback**: a window with nothing in it widens -- the day to the week to the month --, then the nearest
  month-day holding a past year's photo, then, for a library with no photo of a past year, its busiest dates of any year
  (counted in photos) in turn, one a day; `fallback` says which (`shown`) and why (`reason`, a sentence). A window it
  widens to is taken only when it holds a photo, not clips alone (#3920); the window asked is shown with what it holds,
  a clip alone too (no hero). A library with no dated photo says so.

* **The cloud** (`cloud`, cut 3): the people and tags of the photos a window shows, each with how many of them it is on
  and how much more often than in the whole library (`score`).
* **Narrowed to an item** (`story`'s `among`, owner 2026-12-11): the cards, the hero and their counts of the photos of the
  window that also hold one cloud item (its `source`: a tag alone, a person). The window is the one the date shows
  unnarrowed, fallback and reason included, so the cloud it was asked of still describes it and its item counts are the
  narrowed cards' photos; a window none of whose photos holds the item has no card.

Reads only, one read transaction on a read-only connection (tagpup.store.today), so the cards agree with each other while
the indexer writes. Refused: a date that is none, a scope that is none.

* **Hiding** (cut 4; `hide`, `unhide`, `hidden`): a photo, a person (every photo tagged with them, group photos too; a
  face of theirs no tag names can still show) or a month-day in every year leaves every window, the fallback's too, so a
  window whose every photo is hidden falls back as an empty one does, and the hero is never a hidden photo. Each list is
  a setting of the library (HIDDEN), changed only by the settings' journaled change, its edit made of the list the change
  reads: a History line each, undone from History; Today's Undo is an unhide, a change of its own. Per library.
"""
import calendar
import collections
import datetime
import json
import math
import re

from tagpup.core import paths, validation, vocabulary
from tagpup.core.result import NotFound, Refused, Result
from tagpup.services import library_view
from tagpup.services import settings as library_settings
from tagpup.services import thumbnails
from tagpup.store import db, generations, person_ids, taxonomy
from tagpup.store import library_view as view_store
from tagpup.store import today as store

DAY, WEEK, MONTH = "day", "week", "month"
SCOPES = (DAY, WEEK, MONTH)
#: The photos a card shows; the rest are its `more`.
PICKS = 5
#: The days either side of the date a week holds.
WEEK_SIDE = 3
#: The busiest dates a library with no photo of a past year shows in turn, one a day.
BUSIEST = 7

_MD = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
_YEAR = re.compile(r"^\d{4}$")
#: The date a folder's name starts with (2016, 2016-12, 2016-12-08; -, _ or . between), what a card's title leaves out.
_FOLDER_DATE = re.compile(r"^(?:19|20)\d\d(?:[-_.]\d\d){0,2}(?!\d)")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December")
#: Every month-day some year has, 02-29 among them.
_MONTH_DAYS = frozenset("%02d-%02d" % (month, day) for month in range(1, 13)
                        for day in range(1, view_store.LONGEST[month - 1] + 1))


def date_of(md, year):
    """The device's date, from a request's `md` ("MM-DD") and `year` ("YYYY"), or Refused."""
    found = _MD.match(md or "")
    if found and _YEAR.match(str(year or "")):
        try:
            return datetime.date(int(year), int(found.group(1)), int(found.group(2)))
        except ValueError:
            pass
    raise Refused("The date is md=MM-DD and year=YYYY, a day that year has, as md=06-14&year=2026.")


def _md(date):
    return "%02d-%02d" % (date.month, date.day)


def window_of(md, year, scope):
    """The DAY window (md_from, md_to, first_year, last_year) the date `md` ("MM-DD") of `year` asks for in `scope` (DAY, WEEK,
    MONTH), its years FIRST_PLAUSIBLE_YEAR up to the last before the one this date's window began in; Refused for a date or a
    scope that is none."""
    date = date_of(md, year)
    md = _md(date)
    if scope == DAY:
        md_from = md_to = md
        if not calendar.isleap(date.year) and md in ("02-28", "03-01"):
            md_from, md_to = ("02-28", "02-29") if md == "02-28" else ("02-29", "03-01")
    elif scope == WEEK:
        side = datetime.timedelta(days=WEEK_SIDE)
        md_from, md_to = _md(date - side), _md(date + side)
    elif scope == MONTH:
        md_from, md_to = "%02d-01" % date.month, "%02d-%02d" % (date.month, view_store.LONGEST[date.month - 1])
    else:
        raise Refused("scope must be one of %s." % ", ".join(SCOPES))
    began = date.year - 1 if md_from > md_to and md <= md_to else date.year
    return md_from, md_to, view_store.FIRST_PLAUSIBLE_YEAR, began - 1


def _words(md, year=None):
    month, day = md.split("-")
    return "%s %d%s" % (_MONTHS[int(month) - 1], int(day), "" if year is None else ", %d" % year)


def _asked(scope, md):
    """The window asked, in the reason's words."""
    if scope == DAY:
        return "on " + _words(md)
    if scope == WEEK:
        return "in the week of " + _words(md)
    return "in " + _MONTHS[int(md[:2]) - 1]


def story(library, md, year, scope=None, among=None, withheld=None):
    """{"window", "years", "hero", "fallback"} of the date `md` of `year` in `scope` (None: DAY): `window` the window
    shown (library_view.described: what the grid of it opens), `years` its cards, newest first, each {"year", "ago",
    "title", "window" (that year's alone), "picks": [{"id", "path", "taken", "kind", "thumb", "width", "height", "mtime",
    "faces", "focus", "people"}],
    "more"}, `hero` a photo id or None, `people` everyone on a pick, and `fallback` None when the window asked holds a
    photo, else {"shown": WEEK,
    MONTH, "nearest", "busiest" or "none", "reason": a sentence}. `focus` is the middle of the largest face, as shares
    of the picture's width and height, None for a photo with no face or no stored size (a clip). `thumb` is the
    address of its thumbnail (a clip's poster) as the grid's cards carry it (thumbnails.url), so the page asks the
    copy the browser already holds. A pick's `people` is the node ids of the people on it, in the order its people list
    them ([] for none); the reply's `people` is each of them once, {"id", "name", "tag"} (person_ids.Directory), read in
    the same transaction, so the export says the names the reply was given (#3977). `among` narrows it to the photos
    holding one cloud item: {"kind": "keyword_only" or "person", "value"}, as the cloud's `source` says it (`among_of`)."""
    scope = scope or DAY
    date = date_of(md, year)
    window_of(md, year, scope)   # a scope that is none is refused before the library is opened
    among = among_of(library, among)
    hidden = hidden_of(library)
    conn = library_view.opened(library, withheld)
    try:
        db.begin(conn)
        reply = _story(conn, _md(date), date, scope, hidden)
        if among is not None and reply["window"]:
            window = library_view.day_of(reply["window"]["value"])
            fallback = reply["fallback"] or {}
            reply = _reply(window, store.picks(conn, _day(window, hidden), among), date, fallback.get("shown"),
                           fallback.get("reason"))
        return _with_people(conn, reply)
    finally:
        conn.close()


#: The kinds a cloud item's source is, what Today may be narrowed to.
AMONG_KINDS = (view_store.KEYWORD_ONLY, view_store.PERSON)


def among_of(library, among):
    """The Source of a cloud item's `source` ({"kind", "value"}: a dict, or its JSON text as a request's query says it),
    None for none, or Refused: a tag alone or a person, what the cloud lists."""
    if among is None or among == "":
        return None
    if isinstance(among, str):
        try:
            among = json.loads(among)
        except ValueError:
            among = None
    if not isinstance(among, dict) or among.get("kind") not in AMONG_KINDS:
        raise Refused('Narrow Today to one item of its cloud: {"kind": "keyword_only" or "person", "value": ...}.')
    return library_view.source_of(library, among["kind"], among.get("value"))


def _with_people(conn, reply):
    """`reply` with each pick's people and everyone of them once beside the cards (people_of)."""
    reply["people"] = people_of(conn, [pick for card in reply["years"] for pick in card["picks"]])
    return reply


def people_of(conn, picks):
    """Everyone on `picks` (pick_of's dicts) once, as person_ids.Directory names them, each pick given its `people` (store.people:
    one statement for every pick): what the export names (#3977), Today's cards and Recent's folders alike."""
    held = store.people(conn, [pick["id"] for pick in picks])
    for pick in picks:
        pick["people"] = held.get(pick["id"], [])
    shown = {person for ids in held.values() for person in ids}
    return [record for record in person_ids.Directory.read(conn).records() if record["id"] in shown]


def _story(conn, md, date, scope, hidden):
    first = store.first_year(conn)
    if first is None:
        return _reply(None, [], date, "none", "No photo in this library has a date.")
    asked = _asked(scope, md)
    last = None
    for each in SCOPES[SCOPES.index(scope):]:
        window = window_of(md, date.year, each)
        window, last = (window[0], window[1], max(first, window[2]), window[3]), window[3]
        found = store.picks(conn, _day(window, hidden))
        if found and each == scope:
            return _reply(window, found, date)
        if _photo_in(found):
            shown = ("the week of " + _words(md)) if each == WEEK else ("all of " + _MONTHS[date.month - 1])
            return _reply(window, found, date, each, "No photos from past years %s: showing %s." % (asked, shown))
    for other in sorted(store.month_days(conn, first, last) & _MONTH_DAYS, key=lambda other: (_apart(md, other), other)):
        window = (other, other, first, last)
        found = store.picks(conn, _day(window, hidden))
        if _photo_in(found):
            return _reply(window, found, date, "nearest", "No photos from past years %s: showing %s, the nearest day that "
                                                          "has some." % (asked, _words(other)))
    days = store.busiest(conn, first, date.year, BUSIEST)
    for turn in range(len(days)):
        day = datetime.date.fromisoformat(days[(date.toordinal() + turn) % len(days)])
        window = (_md(day), _md(day), day.year, day.year)
        found = store.picks(conn, _day(window, hidden))
        if _photo_in(found):
            return _reply(window, found, date, "busiest", "No photos from past years in this library: showing %s, one of "
                                                          "its busiest days." % _words(_md(day), day.year))
    return _reply(None, [], date, "none", "No photo in this library has a date a window can show.")


def _photo_in(found):
    """Does a window's picks hold a photo, not clips alone: what a window the fallback widens to must hold (#3920)."""
    return any(pick.kind != view_store.VIDEO for pick in found)


def _apart(md, other):
    """How many days apart two month-days are, around the year (a leap year's, so 02-29 is one)."""
    days = abs(datetime.date(2000, *map(int, md.split("-"))).toordinal()
               - datetime.date(2000, *map(int, other.split("-"))).toordinal())
    return min(days, 366 - days)


def _rank(pick):
    """The best first: a photo before a clip, then most faces, the largest face, the most stars, the lowest id."""
    area = (pick.box[2] - pick.box[0]) * (pick.box[3] - pick.box[1]) if pick.box else 0
    return pick.kind == view_store.VIDEO, -pick.faces, -area, -(pick.rating or 0), pick.id


def _folded(held):
    """The best of each minute's photos, and of each minute's clips: a burst is one pick."""
    best = {}
    for pick in held:
        key = (pick.kind, pick.taken[:16])
        if key not in best or _rank(pick) < _rank(best[key]):
            best[key] = pick
    return list(best.values())


def _title(pick):
    """The words under a card's year: its first pick's caption, else the name of the folder it is in without the date in
    front (and the dash after it); None for a folder with no date in front or nothing after it (#4087)."""
    if pick.title:
        return pick.title
    return undated(paths.row_name(paths.row_parent(pick.path)))


def undated(folder):
    """A folder's name without the date in front and the dash after it ("2016-12-08 - Decorating" says "Decorating"; the
    owner's folders are named so); None for a name with no date in front or nothing after it: Today's card titles and
    Recent's folders."""
    dated = _FOLDER_DATE.match(folder)
    return (folder[dated.end():].lstrip(" -_.") or None) if dated else None


def best(held):
    """The picks of `held` (store Picks of one card or folder, its undated photos left out): its bursts folded, best first,
    at most PICKS (_rank)."""
    return sorted(_folded([pick for pick in held if pick.taken]), key=_rank)[:PICKS]


def pick_of(pick):
    """A pick as a reply carries it: what the stage, the wall, the print shown large and the export read."""
    return {"id": pick.id, "path": pick.path, "taken": pick.taken, "kind": pick.kind,
            "thumb": thumbnails.url(pick.id, pick.mtime), "width": pick.width, "height": pick.height, "mtime": pick.mtime,
            "faces": pick.faces, "focus": _focus(pick)}


def _focus(pick):
    if not pick.box or not pick.width or not pick.height:
        return None
    x1, y1, x2, y2 = pick.box
    return [round((x1 + x2) / 2 / pick.width, 3), round((y1 + y2) / 2 / pick.height, 3)]


def _day(window, hidden):
    """The DAY source of `window` as Today shows it, without what `hidden` (view_store.Hidden) hides."""
    return view_store.Source(view_store.DAY, tuple(window) + (hidden,))


def _described(window):
    return library_view.described(_day(window, view_store.NOTHING_HIDDEN))


def _reply(window, found, date, shown=None, reason=None):
    years = collections.defaultdict(list)
    md_from = window[0] if window else None
    for pick in found:
        year = int(pick.taken[:4])
        if window[0] > window[1] and "%s-%s" % (pick.taken[5:7], pick.taken[8:10]) < md_from:
            year -= 1   # a wrapping window's January, under the year it began in
        years[year].append(pick)
    cards = []
    for year in sorted(years, reverse=True):
        held = years[year]
        chosen = best(held)
        cards.append({"year": year, "ago": date.year - year, "title": _title(chosen[0]),
                      "window": _described((window[0], window[1], year, year)),
                      "picks": [pick_of(pick) for pick in chosen],
                      "more": len(held) - len(chosen)})
    photos = [pick for pick in found if pick.kind != view_store.VIDEO]
    return {"window": _described(window) if window else None, "years": cards,
            "hero": min(photos, key=_rank).id if photos else None,
            "fallback": None if shown is None else {"shown": shown, "reason": reason}}


# ---- Hiding (cut 4) ------------------------------------------------------------------------------------------------

#: What can be hidden from Today, and the setting of the library that lists each (validation.SETTINGS, group "today").
PHOTO, PERSON, MONTH_DAY = "photo", "person", "day"
HIDDEN = {PHOTO: "today.hidden_photos", PERSON: "today.hidden_people", MONTH_DAY: "today.hidden_days"}
#: How a list is written: as the setting's rule reads it (validation.SETTINGS: separator ",").
_SEPARATOR = ","


def _listed(text):
    return [item.strip() for item in (text or "").split(_SEPARATOR) if item.strip()]


def _lists(library):
    """{kind: [the list's texts, the oldest hidden first]} of the library's settings, read, never written."""
    values = library_settings.read(library).values
    return {kind: _listed(values[setting]) for kind, setting in HIDDEN.items()}


def _as_hidden(lists):
    return view_store.Hidden(frozenset(map(int, lists[PHOTO])), frozenset(map(int, lists[PERSON])),
                             frozenset(lists[MONTH_DAY]))


def hidden_of(library):
    """What the library hides from Today (store.library_view.Hidden), read from its settings: a library holding none of the
    three hides nothing."""
    return _as_hidden(_lists(library))


def _key(kind, key):
    """The text a list holds for `key` of `kind`, or Refused: an id a whole number from 1 (a photo's, a person's node's),
    a month-day "MM-DD" some year has."""
    if kind not in HIDDEN:
        raise Refused("What is hidden from Today is one of %s." % ", ".join(HIDDEN))
    if kind == MONTH_DAY:
        text = key if isinstance(key, str) else ""
    else:
        text = str(key) if isinstance(key, int) and not isinstance(key, bool) else ""
    problem = validation.problem(validation.setting_kind(HIDDEN[kind]), text) if text else "Say which %s." % kind
    if problem:
        raise Refused(problem)
    return text


def _there(library, kind, key):
    """Raise unless the photo or the person `key` names is one now: NotFound for an id no photo or no person has (a
    person merged or deleted meanwhile), Refused for a group of people. A month-day always is."""
    if kind == MONTH_DAY:
        return
    conn = library_view.opened(library)
    try:
        db.begin(conn)
        if kind == PHOTO:
            if not store.held(conn, [int(key)]):
                raise NotFound("This library has no photo %s." % key)
            return
        try:
            person_ids.resolve(conn, int(key))
        except person_ids.StalePerson:
            raise NotFound("This library has no person %s: merged or deleted since the page read it." % key) from None
        except person_ids.GroupNotPerson:
            raise Refused("%s is a group of people, not a person: hide each person of it." % key) from None
    finally:
        conn.close()


#: How many times a change of a hidden list is made when another change of it lands between its read and its write, and
#: the words of the journal's refusal of that (journal.apply: the row is not what the change read).
CHANGE_TURNS = 3
MOVED = "is not what the plan read"


def _changed(library, kind, edit):
    """The settings' change of the list of `kind`, `edit` handed the list as the change reads it; a Result: `changed`
    1 when the list changed, 0 when it already said so, details["change"] the History entry, refused as the change
    refuses (another change of the list since it was read: nothing written)."""
    def edited(text):
        items = edit(_listed(text))
        return None if items is None else _SEPARATOR.join(items)
    for turn in range(CHANGE_TURNS):
        result = library_settings.change(library, {HIDDEN[kind]: edited})
        if MOVED not in (result.refused or ""):
            break
        # Another hide landed between this change's read of the list and its write: the edit is of the list alone, so it
        # is made again on the list as it is now (#3935).
    return Result(attempted=1, changed=result.changed, refused=result.refused,
                  details={"change": result.details.get("change")})


def follow_merge(conn, joined):
    """Carry Today's hidden people through a merge of two people, on the merge's connection and in its transaction
    (tagpup.services.tags._move): a person hidden who was joined into another (`joined`: {the id of each node joined: the
    id of the node it joined}) is hidden as the person kept, and listed once -- where the merged one was, unless the
    person kept was listed already. One journaled change of the settings (settings.change_on), so the list and the tree
    commit or roll back together, and History's undo of it puts the list back as it was; its summary says `joined`, the
    nodes the merge joined, which a hide's never says. Nothing written when the list names none of `joined` (#3937)."""
    if not joined:
        return None

    def edited(text):
        items = _listed(text)
        if not any(int(item) in joined for item in items):
            return None
        carried = []
        for item in items:
            kept = str(joined.get(int(item), item))
            if kept not in carried and (kept == item or kept not in items):
                carried.append(kept)
        return _SEPARATOR.join(carried)
    return library_settings.change_on(conn, {HIDDEN[PERSON]: edited}, summary={"joined": len(joined)})


def hide(library, kind, key):
    """Hide from Today the photo (`kind` PHOTO, `key` its id), the person (PERSON, their node's id) or the month-day of
    every year (MONTH_DAY, "MM-DD"), as one journaled change of the library's settings: in History, undone there. Hiding
    what is hidden changes nothing (`changed` 0). Raises Refused for a kind or a key that is none, or a group of people;
    NotFound for a photo or a person the library does not hold now."""
    text = _key(kind, key)
    _there(library, kind, text)
    return _changed(library, kind, lambda items: None if text in items else items + [text])


def unhide(library, kind, key):
    """Show again in Today what `hide` hid, as one journaled change of the library's settings; `changed` 0 when it is not
    hidden. A photo deleted or a person merged since is unhidden all the same (the list drops its id). Raises Refused for
    a kind or a key that is none."""
    text = _key(kind, key)
    return _changed(library, kind, lambda items: [item for item in items if item != text] if text in items else None)


def hidden(library):
    """{"photos": [{"id", "kind", "mtime", "thumb"}], "people": [{"id", "name", "tag"}], "days": ["MM-DD"]}: what the library hides
    from Today, the last hidden first, for the Hidden sheet. A photo deleted since is left out (its id is never given
    again: AUTOINCREMENT); a person merged or deleted since is listed with `name` and `tag` None, to be unhidden."""
    order = {kind: list(reversed(items)) for kind, items in _lists(library).items()}
    lists = _as_hidden(order)
    conn = library_view.opened(library)
    try:
        db.begin(conn)
        photos = store.held(conn, lists.photos) if lists.photos else {}
        people = person_ids.Directory.read(conn) if lists.people else None
    finally:
        conn.close()
    return {"photos": [{"id": int(key), "kind": photos[int(key)][0], "mtime": photos[int(key)][1],
                        "thumb": thumbnails.url(int(key), photos[int(key)][1])}
                       for key in order[PHOTO] if int(key) in photos],
            "people": [people.of_id(int(key)) or {"id": int(key), "name": None, "tag": None} for key in order[PERSON]],
            "days": order[MONTH_DAY]}

# ---- The cloud (cut 3) ---------------------------------------------------------------------------------------------------

#: The most items a cloud lists: the desktop's, the phone's (owner, 2026-12-06, Q12).
CLOUD_DESKTOP, CLOUD_PHONE = 30, 15
#: The fewest of the window's photos an item is on to be in the cloud.
CLOUD_LEAST = 2

#: The whole library's tally (store.library_view.tally of ALL), what a window's shares are weighed against: per library file,
#: built again once a photo, a face or the tag tree moves (store.generations; a person put on a photo moves `photos`). About
#: 240 ms on photo_index, read once and not every time the page asks.
_overall = generations.Cache(generations.NAMES,
                             lambda conn: view_store.tally(conn, source=view_store.Source(view_store.ALL)))


def limit_of(text):
    """How many items a request's `limit` asks for: none is CLOUD_DESKTOP, the phone asks CLOUD_PHONE; Refused for anything
    but a whole number from 1 to CLOUD_DESKTOP."""
    if text is None or text == "":
        return CLOUD_DESKTOP
    if not re.fullmatch(r"\d{1,2}", str(text)) or not 1 <= int(text) <= CLOUD_DESKTOP:
        raise Refused("limit is how many items the cloud lists, 1 to %d (the phone asks %d)." % (CLOUD_DESKTOP, CLOUD_PHONE))
    return int(text)


def cloud(library, window, raw=False, limit=None, withheld=None):
    """{"window", "total", "raw", "items"}: the people and the tags of the photos Today shows of `window` (a `day` source's
    text, "MM-DD..MM-DD,YYYY..YYYY": the reply's `window` of /api/today, or a card's), `total` how many photos those are.
    Each item {"kind": "person" or "tag", "count", "score", "source"} -- a person's with "person" ("id:<n>", its node),
    "name" and "tag" (person_ids.Directory), a tag's with "tag" -- is on `count` of them, at least CLOUD_LEAST, counted as
    the grid of `{"kind": "search", "value": {"all_of": [window, source]}}` counts (store.library_view.tally: a tag its
    exact node, a person's photo_people). `score` is count x log2(lift), lift its share of these photos over its share of
    the whole library's (an item no likelier here than anywhere scores 0 or less). Listed by score, or by count when `raw`,
    then by name; at most `limit` (limit_of). People and keywords only: not a group of people (person_ids: a node holding
    faces with nodes under it), nor a tag hidden from autocomplete or under one (vocabulary.hidden_by), nor a person node
    that is a group's now (`nameless`). One read transaction, so the photos, both tallies and the tree agree; a tag renamed
    since the last ask moves the taxonomy's generation, and the baseline is read again under its new name."""
    window = library_view.day_of(str(window or ""))
    limit = limit_of(limit)
    hidden = hidden_of(library)
    conn = library_view.opened(library, withheld)
    try:
        db.begin(conn)
        found = store.picks(conn, _day(window, hidden))
        items, shown = cloud_of(conn, [pick.id for pick in found], raw, limit, withheld)
    finally:
        conn.close()
    return {"window": _described(window), "total": shown, "raw": bool(raw), "items": items}


def cloud_of(conn, ids, raw=False, limit=CLOUD_DESKTOP, withheld=None):
    """(items, total) of the photos `ids`, as `cloud` lists them, read in the caller's transaction on `conn` (opened with
    `withheld`): Today's window and Recent's folders weighed by the one rule."""
    here = view_store.tally(conn, ids=ids)
    overall = _overall.get(conn, (paths.key(db.file_of(conn)), withheld))
    people = person_ids.read(conn)
    hidden_tags = taxonomy.hidden_tags(conn)
    shown, whole = here["total"], overall["total"]
    groups = {group.tag for group in people.groups.values()}
    everyone = person_ids.Directory(people.listing)
    nameless = set(here["nameless"])
    tags, persons = dict(overall["tags"]), {ref.id: count for ref, count in overall["people"]}
    items = []
    for tag, count in here["tags"]:
        if count >= CLOUD_LEAST and tag not in groups and not vocabulary.hidden_by(tag, hidden_tags):
            items.append(_item({"kind": "tag", "tag": tag}, count, shown, tags[tag], whole,
                               view_store.Source(view_store.KEYWORD_ONLY, tag)))
    for ref, count in here["people"]:
        if count < CLOUD_LEAST or ref in nameless:
            continue
        person = everyone.of_id(ref.id)   # a person node in this transaction: not nameless
        if not vocabulary.hidden_by(person["tag"], hidden_tags):
            items.append(_item({"kind": "person", "person": "id:%d" % ref.id, "name": person["name"], "tag": person["tag"]},
                               count, shown, persons[ref.id], whole, view_store.Source(view_store.PERSON, person["tag"])))
    items.sort(key=lambda item: ((-item["count"], -item["score"]) if raw else (-item["score"], -item["count"]))
               + (vocabulary.tag_sort_key(item.get("name") or vocabulary.leaf_of(item["tag"])), item["tag"]))
    return items[:limit], shown


def _item(named, count, shown, overall, whole, source):
    """An item of the cloud: what names it, its count, its score (the window's share over the library's) and its source."""
    lift = (count / shown) / (overall / whole)
    return dict(named, count=count, score=round(count * math.log2(lift), 3), source=library_view.described(source))
