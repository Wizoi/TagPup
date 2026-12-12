"""Recent (docs/plans/recent-folders.md; designed, docs/plans/recent-redesign.md, cut A): the folders holding the photos
taken last, newest first, each with Today's picks of its photos, its name without the date in front, its count and dates,
and the cloud of the people and tags on them (GET /api/library/recent-folders).

* **Which folders**: store.library_view.recent_folders, a walk down idx_photos_taken that stops; `limit` of them
  (LIMITS: the page's "Last 12 / 24 / 48 / 96"; refused above the last) after the first `offset` (Show more), and `more`
  whether another comes after. `among` (a cloud item's source: a tag alone, a person, as Today's story takes it) lists
  only the folders holding a photo with it.
* **Each folder's picks**: Today's rule (services.today.best: bursts folded, most faces, the largest face, the most stars;
  a clip after every photo), of the folder's dated photos -- of those holding `among` when it is given --, so the first
  is its cover; `more` the folder's other photos. Its `title` is its name without the date in front (services.today.undated),
  else its name.
* **The cloud**: of the first page alone, unnarrowed (offset 0, no `among`): the people and tags of the photos of the
  folders listed, scored by Today's rule (services.today.cloud_of), so an item pressed narrows a list it describes and the
  page keeps it while narrowed.

Reads only, one read transaction on a read-only connection; on a viewer's (withheld) the hidden tag's photos are in no
folder, pick, count or cloud item. Nothing is stored: a photo added afterwards is the next ask's.
"""
import re

from tagpup.core.result import Refused
from tagpup.services import library_view
from tagpup.services import today
from tagpup.store import db
from tagpup.store import library_view as view_store
from tagpup.store import today as today_store

#: How many folders the page offers to list at once; the first is none asked, the last the most a request may ask.
LIMITS = (12, 24, 48, 96)
DEFAULT_LIMIT = 24


def limit_of(text):
    """How many folders a request's `limit` asks: none is DEFAULT_LIMIT; Refused for anything but 1 to the last of LIMITS."""
    if text is None or text == "":
        return DEFAULT_LIMIT
    if not re.fullmatch(r"\d{1,3}", str(text)) or not 1 <= int(text) <= LIMITS[-1]:
        raise Refused("limit is how many folders Recent lists, 1 to %d." % LIMITS[-1])
    return int(text)


def offset_of(text):
    """How many folders a request's `offset` passes over (Show more): none is 0; Refused for anything but a whole number."""
    if text is None or text == "":
        return 0
    if not re.fullmatch(r"\d{1,6}", str(text)):
        raise Refused("offset is how many of the recent folders to pass over, a whole number.")
    return int(text)


def folders(library, limit=None, offset=None, among=None, withheld=None):
    """{"folders": [{"path", "name", "title", "count", "newest", "oldest", "picks", "more"}], "people", "more", "offset",
    "limit", "cloud"}: `picks` as /api/today's (services.today.pick_of, each with its `people`), `people` everyone on them
    once, `more` whether a folder comes after these, `cloud` {"total", "items"} of the first page unnarrowed, else None."""
    limit, offset = limit_of(limit), offset_of(offset)
    among = today.among_of(library, among)
    conn = library_view.opened(library, withheld)
    try:
        db.begin(conn)
        found, more = view_store.recent_folders(conn, limit, offset, among)
        held = today_store.in_folders(conn, [folder.id for folder in found], among)
        shown = []
        for folder in found:
            picks = [today.pick_of(pick) for pick in today.best(held.get(folder.id, []))]
            shown.append({"path": folder.path, "name": folder.name, "title": today.undated(folder.name) or folder.name,
                          "count": folder.count, "newest": folder.newest, "oldest": folder.oldest, "picks": picks,
                          "more": max(folder.count - len(picks), 0)})
        people = today.people_of(conn, [pick for folder in shown for pick in folder["picks"]])
        cloud = None
        if offset == 0 and among is None and found:
            items, total = today.cloud_of(conn, [pick.id for each in held.values() for pick in each], withheld=withheld)
            cloud = {"total": total, "items": items}
    finally:
        conn.close()
    return {"folders": shown, "people": people, "more": more, "offset": offset, "limit": limit, "cloud": cloud}
