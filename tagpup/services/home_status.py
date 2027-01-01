"""What the home is now, as Status shows it to the admin (docs/plans/admin-redesign.md, AR2): `home`, its doors and who is
signed in at each, the version running and the one installed, the public address's switch, whether phone alerts are
set, and the values fixed outside the pages; `libraries`, a row
a library; and `overview`, the facts of the Admin overview's cards (AR5), Security's the catalogue's
(security_values). Each fact is asked of its owner and none
is decided here. What this module owns is the join: which door is which address, and which server's record is this one's.

Reads only: no library is brought up to date, given a setting or written in its journal by being looked at. A part whose
source fails is `{"error": sentence}` alone, and a library that cannot be read is a row saying so, never one missing nor
a count of none. A library another process holds is waited for LOOK_WAIT seconds, not the busy timeout; a folder on a
share is looked at through files.shares (activity.roots_there), which waits a moment and remembers a share away.
"""
import logging
import os
from typing import NamedTuple, Optional, Tuple

from tagpup import launcher
from tagpup import resource_records as records
from tagpup.core import resources
from tagpup.services import accounts, activity, alerts, public_door, resource_health, security_values, settings
from tagpup.services import usage
from tagpup.store import db, generations, job_runs, photos, schema, snapshots

logger = logging.getLogger(__name__)

#: How long one library that another process holds is waited for, in seconds.
LOOK_WAIT = activity.LOOK_WAIT

#: Where a value no page changes is set.
INSTALLER, CODE, CEILINGS = "installer", "code", "ceilings file"

#: The doors, and who may come in at each.
THIS_PC, PRIVATE, PUBLIC = "this-pc", "private", "public"
WHO = {THIS_PC: "Everything, with no sign-in: the owner at this PC",
       PRIVATE: "Every role, by sign-in; an admin gets this PC's powers, Admin included",
       PUBLIC: "Every role, by sign-in; an admin by passkey only, held to contributor, with no Admin"}


class Here(NamedTuple):
    """What the server answering knows and this layer cannot ask: its process, its lifecycle's status and the names its
    doors answer (tagpup.web.lifecycle, tagpup.web.security), and where its home is (tagpup.config)."""
    pid: int
    version: Optional[str]          # the installed version it runs, None from a checkout
    started: str
    busy: Tuple[str, ...]           # what runs beside the requests: what an update waits for
    installed: str                  # the installed app's folder (launcher.default_installed)
    data: str                       # the folder the libraries are in
    local_names: Tuple[str, ...]    # what the local door answers beside this PC's own names
    private_names: Tuple[str, ...]
    public_name: Optional[str]      # None when no public door is reached
    private_door: str               # what a session opened at the private door is recorded as
    run_logs: int                   # how many runs' logs are kept of a library and kind
    may_switch: bool                # may this request close or open the public address


def _part(name, work, *given):
    """`work(*given)`, or {"error": why} when its source fails: the other parts are answered."""
    try:
        return work(*given)
    except Exception as e:
        logger.warning("Could not read %s: %s", name, e)
        return {"error": str(e)}


# ---- The home -------------------------------------------------------------------------------

def home(here, libraries):
    """{"doors", "version", "public_address", "phone_alerts", "fixed"} of the server `here` (Here) over `libraries`, each
    {"error"} alone when it fails. `public_address` is {"closed" (public_door), "may_switch" (by who asks)}, None when
    this server has no public address and none is closed; `phone_alerts` is "set" or "not set", never the server or the topic (alerts.shown)."""
    servers = launcher.running()
    return {"doors": _part("the addresses", _doors, here, servers),
            "version": _part("the version", _version, here, servers, libraries),
            "public_address": _part("the public address's switch", _public_address, here),
            "phone_alerts": _part("the phone alerts' setting", alerts.shown, here.data),
            "fixed": _part("the values fixed outside the pages", _fixed, here)}


def _doors(here, servers):
    """A row a door that is set. `listening` is this process's record, written once every door's port is bound
    (launcher.say_where): a record whose process is gone is no door's. `sessions` is None at this PC, where nobody signs
    in, and {"error"} when the accounts cannot be read, never 0."""
    port = next((server["ports"].get("tagpup") for server in servers if server["pid"] == here.pid), None)
    counted = _part("who is signed in", accounts.signed_in_by_door, accounts.file_in(here.data))

    def row(door, name, address, names, recorded=None):
        sessions = None if recorded is None else counted if "error" in counted else counted.get(recorded, 0)
        return {"door": door, "name": name, "address": address, "names": list(names), "who": WHO[door],
                "listening": port is not None, "sessions": sessions}
    doors = [row(THIS_PC, "This PC", "127.0.0.1:%d" % port if port else None, here.local_names)]
    if here.private_names:
        doors.append(row(PRIVATE, accounts.door_words(here.private_door).capitalize(), here.private_names[0], here.private_names[1:], here.private_door))
    if here.public_name:
        doors.append(row(PUBLIC, accounts.door_words(accounts.PUBLIC_DOOR).capitalize(), here.public_name, (), accounts.PUBLIC_DOOR))
    return doors


def _public_address(here):
    closed = public_door.closed(here.data)
    return {"closed": closed, "may_switch": here.may_switch} if closed or here.public_name else None


def _version(here, servers, libraries):
    current = launcher.read_current(here.installed)
    return {"running": here.version, "installed": current, "started": here.started, "pid": here.pid,
            "hand_over": _hand_over(here, servers, current),
            "last_hand_over": launcher.last_hand_over(here.installed),
            "migrations": _migrations(libraries)}


def _hand_over(here, servers, current):
    """The hand-over not done yet, or None: the version installed and not running here (`to`), what this server is `busy`
    with, which it waits for, and the `others` of this installed app's servers alive beside this one. A checkout's
    server, or another folder's, is one of its own, and none is handed over to it nor by it. Once drained a server refuses every request (lifecycle), so that it
    takes no work is never asked here."""
    if here.version is None:
        return None
    others = [{"version": server["version"], "pid": server["pid"], "port": server["ports"].get("tagpup")}
              for server in servers if server["pid"] != here.pid
              and launcher.kind_of(server, here.installed, current) in (launcher.SAME, launcher.REPLACE)]
    if here.version == current and not others:
        return None
    return {"to": current, "busy": list(here.busy), "others": others}


def _migrations(libraries):
    """{"latest", "waiting", "refused", "unread"}: the schema this version knows, the libraries still before it, those it
    will not open (schema.problem_on: migrated by a newer version with a step this one cannot read, as after going back to
    an older one, or below the baseline), and those not read. One a newer version only added to opens, and is none of them."""
    waiting, refused, unread = [], [], []
    for library in libraries:
        found = _part(library.name, _held, library)
        if "schema" not in found:
            unread.append({"name": library.name, "error": found["error"]})
        elif "error" in found:
            refused.append({"name": library.name, "version": found["schema"]["version"], "error": found["error"]})
        elif found["schema"]["pending"]:
            waiting.append({"name": library.name, **found["schema"]})
    return {"latest": schema.LATEST, "waiting": waiting, "refused": refused, "unread": unread}


def _fixed(here):
    """Every value no page changes, from what decides it: {key: {"value", "set_in", "by"}}, `by` the installer's setting."""
    changed, ignored = records.ceilings_read()

    def installer(value, by):
        return {"value": value, "set_in": INSTALLER, "by": by}

    def code(value):
        return {"value": value, "set_in": CODE, "by": None}
    return {"libraries_folder": installer(here.data, "TAGPUP_HOME"),
            "local_names": installer(list(here.local_names), "TAGPUP_ALLOWED_HOSTS"),
            "private_names": installer(list(here.private_names), "TAGPUP_REMOTE_HOSTS"),
            "public_name": installer(here.public_name, "TAGPUP_PUBLIC_HOST"),
            "snapshots_kept": code(dict(snapshots.KEEP)),
            "sign_in_events_days": code(accounts.EVENTS_KEPT.days),
            "looked_at_days": code(usage.DETAIL_DAYS),
            "resource_records_days": code(records.KEEP_DAYS),
            "job_runs_kept": code(job_runs.KEEP_RUNS),
            "run_logs_kept": code(here.run_logs),
            "ceilings": {"value": {"limits": len(resources.CEILINGS), "changed": len(changed), "ignored": ignored},
                         "set_in": CEILINGS, "by": os.path.join(records.folder(), resources.CEILINGS_FILE)}}


# ---- The libraries ---------------------------------------------------------------------------

#: The bytes of each library's photos as indexed, by its path: read again once its photos have changed, from any process
#: (the generations are read before the total, so a write landing during the scan is read at the next look).
_PHOTOS_BYTES = generations.Cache(("photos",), photos.total_size)


def _held(library):
    """{"photos", "photos_bytes", "schema"} of the library, in one look that waits LOOK_WAIT for whoever holds it; {"error",
    "schema"} of one this version will not open, the error what its open says (schema.problem_on), and nothing more read
    of it. Now's Version and install (_migrations) asks it too and shows only the schema: the photos' size is one scan a
    change of the photos, kept by _PHOTOS_BYTES for whichever asks first, so that reader adds no scan a look."""
    def look(cursor):
        conn = cursor.connection
        held = {"schema": {"version": schema.version(conn), "pending": len(schema.pending_on(conn))}}
        refused = schema.problem_on(conn, os.path.basename(library.path))
        if refused:
            return {**held, "error": refused}
        return {**held, "photos": photos.count_all(conn), "photos_bytes": _PHOTOS_BYTES.get(conn, library.path)}
    return db.read_with_connection(library.path, look, timeout=LOOK_WAIT)


def _database(library):
    """{"bytes", "wal_bytes"}: the library's file and its `-wal` (db.on_disk). The `-wal`'s size is the log's, not what
    waits to be written into the file: a checkpoint never shrinks it, so it keeps its size while a process has the library
    open."""
    size, wal = db.on_disk(library.path)
    return {"bytes": size, "wal_bytes": wal}


def _rest(library):
    kept = activity.snapshot_list(library)["snapshots"]
    in_step = activity.sync_state(library)
    return {"roots": activity.roots_there(settings.read(library).roots),
            "last_in_step": in_step["last_in_step"], "review_folders": in_step["review_folders"],
            "snapshots": {"last": max((each["taken"] for each in kept), default=None), "kept": len(kept)},
            "needs": [{"kind": group["kind"], "means": group["means"], "job": item["job"], "sentence": item["sentence"]}
                      for group in activity.needs_you([library]) for item in group["items"]]}


def _row(library):
    held = _part(library.name, _held, library)
    # A library another process holds ends its row here, in one short wait: the rest would wait the busy timeout each. So
    # does one this version will not open.
    rest = {} if "error" in held else _part(library.name, _rest, library)
    # Its size on disk is two stats, which no lock stops: said of a library held or refused too.
    return {"name": library.name, "error": None, "database": _part(library.name, _database, library), **held, **rest}


def libraries(every):
    """A row a library of `every`, in its order: {"name", "error": None, "database" ({"bytes", "wal_bytes"}, or {"error"}
    for a file that cannot be stat'ed), "photos", "photos_bytes", "schema", "roots" (each there or not answering, and
    since when), "last_in_step", "review_folders", "snapshots", "needs"}; {"name", "error", "database"} alone for one that
    cannot be read, with "photos", "photos_bytes" and "schema" when those could be (a root with no location here), and
    with "schema" for one this version will not open."""
    return [_row(library) for library in every]


# ---- The overview -----------------------------------------------------------------------------

#: How many of the newest changes the Activity card lists, and how many of the newest events are read for the last failed
#: sign-in: past them it is said as none lately.
CHANGES_LISTED, EVENTS_LOOKED_AT = 4, 200


def overview(here, every, attention, running, next_sync):
    """{"attention", "status", "people", "changes", "settings", "security", "unread"}: what the Admin overview shows, a part a card
    and each {"error"} alone when it fails, of the server `here` (Here) over the libraries `every`; `unread`, [{"name",
    "error"}], the libraries no card could read. `attention`, `running` and `next_sync` are called for what another layer
    reads: activity.attention's answer, given the libraries that answer and those that do not, and, of those that answer,
    the runs under way (activity.runs_now) and when the next daily sync is due."""
    accounts_file = accounts.file_in(here.data)
    answers, unread = activity.answering(every)
    return {"attention": _part("what needs attention", attention, answers, unread),
            "status": _status_card(here, lambda: running(answers), lambda: next_sync(answers)),
            "people": _part("the people", _people_card, accounts_file),
            "changes": _part("the newest changes", _changes_card, answers, accounts_file),
            "settings": _part("the settings", _settings_card, here, every),
            "security": _part("the security values", _security_card), "unread": unread}


def _status_card(here, running, next_sync):
    """Each fact its own part: a share or a record unread takes none of the others."""
    def doors():
        rows = _doors(here, launcher.running())
        return {"listening": sum(row["listening"] for row in rows), "set": len(rows)}

    def runs():
        return [{key: run[key] for key in ("library", "job", "state", "progress")} for run in running()]

    def used():
        found = resource_health.graphs(1)
        if found["failed"]:
            return {"error": found["failed"]}
        return {"card": found["card"], "turn": found["turn"], "looked_said": found["looked_said"],
                "limits": [{"limit": limit["limit"], "words": limit["words"], "unit": limit["unit"], "now": limit["now"],
                            "stands": limit["stands"], "ceiling": limit["layers"][resources.PROD]["ceiling"]}
                           for limit in found["ceilings"]["limits"] if limit["tile"] and resources.PROD in limit["layers"]]}
    return {"doors": _part("the addresses", doors), "running": _part("what runs now", runs),
            "version": _part("the version", lambda: {"running": here.version, "started": here.started,
                                                     "installed": launcher.read_current(here.installed)}),
            "resources": _part("what TagPup uses", used), "next_sync": _part("the next sync", next_sync)}


def _people_card(accounts_file):
    """{"people": [{"id", "name", "disabled"}] (those let in), "asking", "signed_in": {door: sessions}, "last_failed": {"at",
    "address"} of the newest failed sign-in, or None}."""
    everyone = accounts.people(accounts_file)
    if not everyone:
        return {"people": [], "asking": 0, "signed_in": {}, "last_failed": None}
    failed = next(({"at": at, "address": address} for at, _who, kind, address, *_
                   in accounts.events(accounts_file, newest=EVENTS_LOOKED_AT) if kind == "failed"), None)
    return {"people": [{"id": person["id"], "name": person["display_name"], "disabled": person["disabled"] is not None}
                       for person in everyone if person["asked"] is None],
            "asking": sum(person["asked"] is not None for person in everyone),
            "signed_in": accounts.signed_in_by_door(accounts_file), "last_failed": failed}


def _changes_card(answers, accounts_file):
    """{"newest": [{"library", "id", "created", "latest", "operation", "status", "photos", "actor" (None: this PC)}],
    "unread": [{"name", "error"}]}: the newest changes of every library that answers, as /api/activity/changes lists them
    (activity.changes_among: a write in chunks placed by `latest`, its newest chunk); `unread`, those whose History cannot
    be read (a root this PC has no place for), which take none of the others' changes."""
    unread = []
    found = activity.changes_among(answers, unread, limit=CHANGES_LISTED, accounts=accounts_file)["changes"]
    return {"newest": [{"photos": sum(change["files"].values()),
                        **{key: change[key] for key in ("library", "id", "created", "latest", "operation", "status", "actor")}}
                       for change in found],
            "unread": unread}


def _settings_card(here, every):
    """{"libraries": how many, "recording": is what the family look at kept, "fixed": how many values no page changes}."""
    return {"libraries": len(every), "recording": usage.recording(usage.file_of(every[0])) if every else None,
            "fixed": len(_fixed(here))}


def _security_card():
    """{"groups": how many, "values": how many}: what Admin > Security shows, counted in the catalogue (security_values),
    whose values the page reads of GET /api/activity/security."""
    return {"groups": len(security_values.GROUPS),
            "values": sum(len(group.values) for group in security_values.GROUPS)}
