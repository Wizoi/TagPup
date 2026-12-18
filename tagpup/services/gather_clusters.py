"""Time clusters to suggested folders (docs/plans/event-gathering.md, F4): a gathering's candidates taken outside its
window, grouped by time into the folders the owner is offered ("Nov 22, 2:10 to 5:40 PM: 18 photos, 3 videos, from 3
people. Create folder?"); a backfill's (a gathering of no folder, a Takeout archive's), every dated one.

The owner's rules (2026-12-15):
* **A cluster** is a run of candidates by time taken with no gap longer than GAP between one and the next (the gap read
  between UTC instants, so a clock change inside an evening splits nothing). It is offered when it holds at least
  FEWEST_ITEMS or comes from at least FEWEST_PEOPLE people; a smaller one is offered nothing, its candidates left where
  the queue has them. A person is their accounts person however many ways they sent in (a drop and a Google pick are
  two contributors, one person); a name typed at the drop page is a person of its own.
* **An existing folder first**: a cluster whose days fall inside the days of a library folder is offered to that folder
  rather than a new one: of a folder of an event's shape alone, its Date Taken spanning at most EVENT_DAYS days (the
  plan's S3 count); of two such, the one whose photos were taken nearest the cluster's times (the time between the
  two spans, none when they overlap: a morning swim and an evening party of one day; main session, 2026-12-15), then
  the narrowest, then the first made. The folders and their dates are the view store's one
  reading of a folder's dates (store.library_view.folders_taken_within, Recent's), read in one statement for every
  cluster at once, however many years a backfill covers.
* **The sentence** says the cluster's span in the gathering's zone (its IANA name, gatherings.zone), the year only
  when the window does not say it, then how many photos and videos, from how many people, and what is offered.
* **Undated candidates are never clustered** (gather.to_cluster reads the dated alone).

**The months** (T2): a gathering's candidates counted by the month they were taken in, in its zone, with each
month's bounds as UTC instants, so the review asks for a month's candidates a page at a time
(/api/gather/candidates' `taken_from` and `taken_before`) rather than one queue of thousands: a Takeout backfill over
years, reviewed month by month. The undated are counted apart.

Reads only: the gather file and the library, read-only, nothing kept. A candidate added afterwards is the next ask's.
Not tagpup.core.clustering's: that groups face vectors by likeness in many dimensions; this is one dimension, time,
cut at its gaps, a sort and one pass.
"""
import collections
import datetime
import os

from tagpup.core import dates
from tagpup.core.result import NotFound, Refused
from tagpup.services import gatherings, library_view, settings
from tagpup.store import gather
from tagpup.store import gather_review
from tagpup.store import library_view as view_store
from tagpup.store import roots as store_roots

#: The longest stretch with nothing taken inside one cluster: an afternoon's pauses stay in it, the next day's party
#: starts another.
GAP = datetime.timedelta(hours=2)
#: A cluster is offered with at least this many candidates, or from at least this many contributors.
FEWEST_ITEMS = 8
FEWEST_PEOPLE = 2
#: A folder a cluster may be offered to spans at most this many days by Date Taken: an event's shape.
EVENT_DAYS = 3

#: How the library spells a Date Taken (photos.taken), and its day alone.
_TAKEN = "%Y:%m:%d %H:%M:%S"
_DAY = "%Y:%m:%d"
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_Cluster = collections.namedtuple("_Cluster", "ids people kinds first last")
#: How the gather file spells an instant.
_INSTANT = "%Y-%m-%dT%H:%M:%SZ"
#: A candidate's statuses, each counted in a month.
_STATUSES = (gather.PENDING, gather.APPROVED, gather.REJECTED, gather.IMPORTED, gather.DUPLICATE)


def suggest(library, gather_path, gathering_id):
    """{"gathering", "suggestions": [{"first", "last", "candidates", "photos", "videos", "people", "folder",
    "folder_name", "sentence", "new_name", "parent"}]} of the gathering `gathering_id` in the gather file at `gather_path`, of `library` (a
    Library): each cluster offered, oldest first: its first and last time taken (UTC instants), its candidates' ids in
    time order, how many photos, videos and contributors, and the folder it is offered to (as the library holds its
    path, and its name), None for a new folder; a new one's name, its day or days ("2026-11-22", "2026-11-22 to
    2026-11-23", as most of the owner's folder names begin) and where it is made (_parent), else None. NotFound for a gathering that is not there or of another library
    (gatherings.owned); Refused for one whose zone this PC does not know."""
    def read(conn):
        gatherings.owned(conn, library, gathering_id)
        return gather.to_cluster(conn, gathering_id)
    found = gather.read(gather_path, read)
    if found is None:
        raise NotFound(gatherings.NO_SUCH)
    (_library, row_folder, window_start, window_end, zone_name), candidates = found
    zone = _zone(zone_name)
    window = {_local(window_start, zone).year, _local(window_end, zone).year}
    clusters = [cluster for cluster in _clusters(candidates)
                if len(cluster.ids) >= FEWEST_ITEMS or len(cluster.people) >= FEWEST_PEOPLE]
    spans = [(_local(cluster.first, zone), _local(cluster.last, zone)) for cluster in clusters]
    homes = _homes(library, spans)
    parent = _parent(library, row_folder) if None in homes else None
    suggestions = []
    for cluster, (first, last), home in zip(clusters, spans, homes):
        photos = cluster.kinds.get("photo", 0)
        videos = cluster.kinds.get("video", 0)
        offer = "Create folder?" if home is None else "Add to %s?" % home.name
        sentence = "%s: %s, from %s. %s" % (_when(first, last, len(window) > 1 or first.year not in window
                                                  or last.year != first.year),
                                           _items(photos, videos), _count(len(cluster.people), "person", "people"),
                                           offer)
        suggestions.append({"first": cluster.first, "last": cluster.last, "candidates": cluster.ids, "photos": photos,
                            "videos": videos, "people": len(cluster.people),
                            "folder": None if home is None else home.path,
                            "folder_name": None if home is None else home.name, "sentence": sentence,
                            "new_name": _new_name(first, last) if home is None else None,
                            "parent": parent if home is None else None})
    return {"gathering": gathering_id, "suggestions": suggestions}


def months(library, gather_path, gathering_id):
    """{"gathering", "zone", "months": [{"month": "2019-07", "from", "before", "total", "counts"}], "undated": {"total",
    "counts"}} of the gathering `gathering_id`: each month that holds a candidate, oldest first, as the gathering's zone
    reads it, `from` and `before` its first instant and the next month's (UTC), `counts` {status: how many}, every status
    named; the undated apart. One read of the gather file. NotFound and Refused as `suggest`'s."""
    def read(conn):
        return gatherings.owned(conn, library, gathering_id), gather_review.taken_and_status(conn, gathering_id)
    found = gather.read(gather_path, read)
    if found is None:
        raise NotFound(gatherings.NO_SUCH)
    row, taken = found
    zone = _zone(row[5])
    counted, undated = collections.defaultdict(collections.Counter), collections.Counter()
    for taken_at, status in taken:
        if taken_at is None:
            undated[status] += 1
        else:
            local = _local(taken_at, zone)
            counted[(local.year, local.month)][status] += 1
    shown = []
    for year, month in sorted(counted):
        following = (year + 1, 1) if month == 12 else (year, month + 1)
        shown.append(dict(_counted(counted[(year, month)]), month="%04d-%02d" % (year, month),
                          **{"from": _utc(year, month, zone), "before": _utc(*following, zone)}))
    return {"gathering": gathering_id, "zone": row[5], "months": shown, "undated": _counted(undated)}


def _counted(counter):
    return {"total": sum(counter.values()), "counts": {status: counter.get(status, 0) for status in _STATUSES}}


def _utc(year, month, zone):
    """The first instant of the month in `zone`, as the gather file spells an instant."""
    return datetime.datetime(year, month, 1, tzinfo=zone).astimezone(datetime.timezone.utc).strftime(_INSTANT)


def _zone(name):
    """The gathering's zone; Refused when this PC has no zone of that name (a Python with no time zone data knows
    none: zoneinfo reads the system's, and Windows keeps none it can read)."""
    try:
        return dates.zone_named(name)
    except ValueError:
        raise Refused("The gathering's time zone, %s, is not one this PC knows." % name) from None


def _local(instant, zone):
    """A UTC instant as the gathering's files spell it ("2026-12-15T09:30:00Z") in `zone`."""
    return datetime.datetime.fromisoformat(instant).astimezone(zone)


def _clusters(candidates):
    """The runs of `candidates` ([(id, contributor_id, person_id, kind, taken_at)] by taken_at) with no gap longer than
    GAP, each with who sent it (a person by their person id, a typed name by its contributor id): one pass."""
    found, run, last = [], None, None
    for candidate_id, contributor_id, person_id, kind, taken_at in candidates:
        at = datetime.datetime.fromisoformat(taken_at)
        if run is None or at - last > GAP:
            run = _Cluster([], set(), collections.Counter(), taken_at, taken_at)
            found.append(run)
        run.ids.append(candidate_id)
        run.people.add(("contributor", contributor_id) if person_id is None else ("person", person_id))
        run.kinds[kind] += 1
        found[-1] = run = run._replace(last=taken_at)
        last = at
    return found


def _homes(library, spans):
    """The existing folder each span ((first, last), local) is offered to, None for a new one: one read of the folders
    taken within all of them, each folder of an event's shape filed under each of its days, then the folder of the
    span's first day taken nearest its times."""
    if not spans:
        return []
    first = min(start for start, _end in spans).strftime(_DAY) + " 00:00:00"
    before = (max(end for _start, end in spans).date() + datetime.timedelta(days=1)).strftime(_DAY) + " 00:00:00"
    conn = library_view.opened(library)
    try:
        folders = view_store.folders_taken_within(conn, first, before)
    finally:
        conn.close()
    by_day = collections.defaultdict(list)
    for folder in folders:
        oldest, newest = _day_of(folder.oldest), _day_of(folder.newest)
        if (newest - oldest).days < EVENT_DAYS:
            for offset in range((newest - oldest).days + 1):
                by_day[oldest + datetime.timedelta(days=offset)].append(folder)
    homes = []
    for start, end in spans:
        start, end = start.replace(tzinfo=None), end.replace(tzinfo=None)
        inside = [(_apart(folder, start, end), _day_of(folder.newest) - _day_of(folder.oldest), folder.id, folder)
                  for folder in by_day.get(start.date(), ()) if _day_of(folder.newest) >= end.date()]
        homes.append(min(inside)[3] if inside else None)
    return homes


def _parent(library, row_folder):
    """Where a new folder is made, a path: beside the event folder (`row_folder`, its row form), else in the library's
    first root (its settings' library.roots); None for a backfill of a library with no root (the owner picks)."""
    roots = [] if row_folder is not None else settings.read(library).roots
    if row_folder is None and not roots:
        return None
    conn = library_view.opened(library)
    try:
        if row_folder is not None:
            return os.path.dirname(store_roots.from_row(conn, row_folder))
        return store_roots.from_row(conn, roots[0])
    finally:
        conn.close()


def _new_name(first, last):
    """A new folder's name: the cluster's day, "2026-11-22", or its first and last, "2026-11-22 to 2026-11-23"."""
    if first.date() == last.date():
        return first.strftime("%Y-%m-%d")
    return "%s to %s" % (first.strftime("%Y-%m-%d"), last.strftime("%Y-%m-%d"))


def _apart(folder, start, end):
    """The time between a folder's photos (its oldest to newest Date Taken, as the library spells them) and a span (local,
    naive), none when they overlap."""
    oldest = datetime.datetime.strptime(folder.oldest[:19], _TAKEN)
    newest = datetime.datetime.strptime(folder.newest[:19], _TAKEN)
    return max(oldest - end, start - newest, datetime.timedelta(0))


def _day_of(taken):
    """The day of a Date Taken as the library spells it ("2026:11:22 14:10:00", some with a zone after)."""
    return datetime.datetime.strptime(taken[:10], _DAY).date()


def _when(first, last, with_year):
    """"Nov 22, 2:10 to 5:40 PM"; "Nov 22, 11:50 AM to 1:15 PM"; "Nov 22, 9:10 PM to Nov 23, 1:40 AM"; the year after
    each day when `with_year`."""
    def day(at):
        return "%s %d%s" % (_MONTHS[at.month - 1], at.day, ", %d" % at.year if with_year else "")

    def clock(at):
        return "%d:%02d" % (at.hour % 12 or 12, at.minute)

    def noon(at):
        return "AM" if at.hour < 12 else "PM"
    if first.date() != last.date():
        return "%s, %s %s to %s, %s %s" % (day(first), clock(first), noon(first), day(last), clock(last), noon(last))
    if (first.hour, first.minute) == (last.hour, last.minute):
        return "%s, %s %s" % (day(first), clock(first), noon(first))
    if noon(first) == noon(last):
        return "%s, %s to %s %s" % (day(first), clock(first), clock(last), noon(last))
    return "%s, %s %s to %s %s" % (day(first), clock(first), noon(first), clock(last), noon(last))


def _count(n, one, many):
    return "%d %s" % (n, one if n == 1 else many)


def _items(photos, videos):
    """"18 photos, 3 videos"; a kind there is none of left out."""
    return ", ".join(_count(n, one, many) for n, one, many in ((photos, "photo", "photos"), (videos, "video", "videos"))
                     if n)
