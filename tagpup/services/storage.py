"""What TagPup keeps on this PC's disks on its own, beside the libraries: a row for each folder it fills -- what it holds,
how many files, its oldest, its disk's free space -- for the Resources tab's Storage section (docs/plans/storage-view.md,
SV2; GET /api/activity/storage). Nothing here writes.

Each folder is asked of its owner (FOLDERS), never spelled here. Every folder is listed through tagpup.files.shares.listing,
which answers a share that stops answering as UNANSWERED (the row is "cut"), and each entry's size and time are its own
listing's (`entry.stat(follow_symlinks=False)`): no file is opened, no link or junction followed, and a file Windows keeps
elsewhere (OneDrive's "on demand": OFFLINE, RECALL_ON_DATA_ACCESS) is counted "not on this disk", its bytes not added --
a read of it would download it. A walk stops at WALK_ENTRIES entries or WALK_SECONDS a folder, "cut", its numbers "at
least". Only a folder's own listing failing is its row's error (never 0 files); a file or subfolder gone meanwhile (an
upload's folder removed at its Close, a pruned backup) is passed over, one that cannot be read counted as refused.

A look walks every folder once, ~0.2 s warm on the owner's home, so its answer is kept KEEP_SECONDS (look; Look again's
`again` walks now, unless the last walk ended under AGAIN_SECONDS ago, so a request repeated by another site's page walks
no more often): one walk at a time, a second asker waiting WAIT_SECONDS at most for it, else given the last answer, said
to be so.
"""
import itertools
import os
import shutil
import stat
import threading
import time
from typing import NamedTuple

from tagpup import resource_records
from tagpup.core import dates, paths, result
from tagpup.core import library as libraries
from tagpup.files import holding, recycle_bin, shares
from tagpup.ml import photo_models
from tagpup.services import gather_import, link_tokens
from tagpup.services import photos as photo_actions
from tagpup.services.sources import drop
from tagpup.store import gather, gather_imports, snapshots

#: The most entries a folder's walk counts, and the most seconds it takes: past either it is cut, "at least".
WALK_ENTRIES = 200_000
WALK_SECONDS = 5.0
#: How long an answer is given again before a look walks anew, and how long a second asker waits for a walk under way.
KEEP_SECONDS = 300.0
WAIT_SECONDS = 10.0
#: How old the kept answer must be for Look again to walk anew.
AGAIN_SECONDS = 5.0

#: A file whose bytes Windows keeps elsewhere (OFFLINE, RECALL_ON_DATA_ACCESS), and a link or junction (REPARSE_POINT).
_ELSEWHERE = 0x1000 | 0x400000
_REPARSE = 0x400

UNDER_WAY = "A look is under way: this is the one before it."
NONE_YET = "A look is under way: ask again in a moment."
UNDER_ONEDRIVE = "Under OneDrive (%s): not looked at, since a look would download its files."


class Home(NamedTuple):
    """What a look is asked of: the home's data folder, its libraries (tagpup.core.library.Library) and its log folder."""
    data: str
    libraries: tuple
    logs: str


class Folder(NamedTuple):
    """A row: its key, its words, `where(home)` the paths it is (a folder or a file each, asked of their owners), and
    whether it gives a line for each entry at its top. `per_disk`: `where(home)` gives a list of paths for each disk,
    and each is a row of its own."""
    key: str
    words: str
    where: object
    lines: bool = False
    per_disk: bool = False


def _kept_by_disk(home):
    """[[the kept folders on one disk]] of the TagPup bin in the root folders of the home's libraries (photos.kept_roots:
    one whose roots this machine does not place has none here; the other libraries' rows and every other row stand),
    asked of the bin's owner (recycle_bin.deleted_folders: a root that does not answer is left out, never counted as
    holding none). Every library's roots are asked at once, so a nested root's kept folder is found at its own top,
    once."""
    found = {}
    for kept in recycle_bin.deleted_folders(photo_actions.kept_roots(home.libraries))[0]:
        found.setdefault(kept.device, []).append(kept.folder)
    return list(found.values())


#: The folders TagPup fills on its own, in the order shown. The TagPup bin's kept folders (docs/plans/linux-install.md,
#: "The TagPup bin") are a row for each disk one lies on, asked of the bin's owner; none while there is none.
FOLDERS = (
    Folder("holding", "Gathered photos waiting", lambda home: [gather_import.holding_folder(gather.file_in(home.data))]),
    Folder("incoming", "Uploads under way", lambda home: [drop.incoming_folder(home.data)]),
    Folder("backups", "Snapshots and backups", lambda home: [libraries.backups_folder(home.data)], lines=True),
    Folder("audit", "Write audit", lambda home: [libraries.audit_folder(home.data)]),
    Folder("logs", "Logs", lambda home: [home.logs]),
    Folder("resources", "Resource records", lambda home: [resource_records.folder()]),
    Folder("cache", "Thumbnails and playable copies", lambda home: [libraries.cache_folder(home.data)], lines=True),
    Folder("links", "Pictures of public links", lambda home: [link_tokens.pictures_folder(home.data)]),
    Folder("traces", "Face resolution traces", lambda home: [library.face_trace_file for library in home.libraries]),
    Folder("models", "Models", lambda home: photo_models.model_files()),
    Folder("recycle", "Copies waiting to be recycled", lambda home: [recycle_bin.mirror_root()]),
    Folder("deleted", "Deleted photos kept for their days", _kept_by_disk, per_disk=True),
)

_walking = threading.Lock()
_kept = {}   # {the data folder: the last answer}
_walks = itertools.count(1)   # each walk's number: a walk that ended after a request asked has a higher one


def look(home, again=False):
    """Every row of FOLDERS for `home` (a Home), as GET /api/activity/storage answers: the answer kept, when younger than
    KEEP_SECONDS (asked `again`, than AGAIN_SECONDS), `under_way` while another walk is; else a walk, one at a time. A walk
    that ended while this waited for it is this one's answer; one still under way after WAIT_SECONDS gives the last answer,
    `under_way`: the page asks again until it is given one that is not."""
    key = paths.key(os.path.abspath(home.data))
    asked = time.monotonic()
    last = _kept.get(key)
    if last and asked - last["_ended"] < (AGAIN_SECONDS if again else KEEP_SECONDS):
        return _shown(last, under_way=_walking.locked())
    seen = last["_walk"] if last else 0
    if not _walking.acquire(timeout=WAIT_SECONDS):
        return _shown(_kept.get(key), under_way=True)
    try:
        last = _kept.get(key)
        if last and last["_walk"] > seen:
            return _shown(last)
        started = time.monotonic()
        disks = {}   # one look a volume, so the rows of a disk give one free space
        rows = [row for folder in FOLDERS for row in _rows(home, folder, disks) if row is not None]
        ended = time.monotonic()
        _kept[key] = {"_walk": next(_walks), "_ended": ended, "at": dates.recorded(time.time()),
                      "seconds": round(ended - started, 3), "folders": rows}
        return _shown(_kept[key])
    finally:
        _walking.release()


def forget():
    """Forget the kept answers (a test's; nothing else needs to)."""
    _kept.clear()


def _shown(answer, under_way=False):
    if answer is None:
        return {"at": None, "seconds": None, "kept": KEEP_SECONDS, "folders": [], "under_way": True, "said": NONE_YET}
    shown = {name: value for name, value in answer.items() if not name.startswith("_")}
    return {**shown, "kept": KEEP_SECONDS, "under_way": under_way, "said": UNDER_WAY if under_way else None}


def _rows(home, folder, disks):
    """The rows of `folder`: one, or for a folder `per_disk` one for each disk its paths are on; one whose paths could not
    be asked (result.Refused: a library of the home that cannot be read, photos.kept_roots) is one row saying why."""
    if not folder.per_disk:
        return [_row(home, folder, disks)]
    try:
        groups = folder.where(home)
    except result.Refused as why:
        return [{**_row(home, folder._replace(where=lambda _home: [], per_disk=False), disks), "error": str(why)}]
    return [_row(home, folder._replace(where=lambda _home, at=where: at, per_disk=False), disks) for where in groups]


def _row(home, folder, disks):
    """The row of `folder` (a Folder); None for the recycle copies while their folder is not there."""
    where = [os.path.normpath(path) for path in folder.where(home)]
    row = {"key": folder.key, "words": folder.words, "paths": where, "there": False, "bytes": 0, "files": 0,
           "oldest": None, "cut": False, "refused": 0, "elsewhere": 0, "at_least": False, "error": None, "said": None}
    row.update(_disk(where[0] if where else home.data, disks))
    if folder.key == "recycle":
        synced = recycle_bin.cloud_synced(where[0])
        if synced:
            if not _listed(where[0]):
                return None
            return {**row, "there": True, "said": UNDER_ONEDRIVE % synced}
    tally = _Tally(folder.lines)
    for path in where:
        tally.top(path)
    if folder.key == "recycle" and not tally.there:
        return None
    row.update(there=tally.there, bytes=tally.bytes, files=tally.files, cut=tally.cut, refused=tally.refused,
               elsewhere=tally.elsewhere, at_least=tally.cut or tally.refused > 0, error=tally.error,
               oldest=dates.recorded(tally.oldest) if tally.oldest is not None else None)
    if folder.lines:
        row["lines"] = [{"name": name, **counts} for name, counts in sorted(tally.lines.items())]
    if folder.key == "holding":
        row.update(_held(home, where[0]))
    return row


def _listed(path):
    """Is `path` in its folder's listing? Which downloads nothing, under OneDrive too."""
    try:
        found = shares.listing(os.path.dirname(path))
    except OSError:
        return False
    return found is not shares.UNANSWERED and any(paths.key(entry.path) == paths.key(path) for entry in found)


def _disk(path, disks):
    """{"free", "total"} in bytes of the disk `path` is on (or would be), asked once a volume; None each when it cannot be
    asked."""
    volume = paths.key(os.path.splitdrive(path)[0] or path)
    if volume not in disks:
        nearest = recycle_bin.nearest_existing(path)
        try:
            usage = shutil.disk_usage(nearest)
            disks[volume] = {"free": usage.free, "total": usage.total}
        except OSError:
            disks[volume] = {"free": None, "total": None}
    return disks[volume]


def born(st):
    """When the file of the stat `st` was made: its birth time where the system gives one, else st_ctime (Windows' creation
    time; a copy keeps its photo's modified time, so that would mislead). Seconds since the epoch."""
    return getattr(st, "st_birthtime", None) or st.st_ctime


class _Tally:
    """What the walk of one row found."""

    def __init__(self, lines):
        self.lines = {} if lines else None
        self.there, self.bytes, self.files, self.refused, self.elsewhere = False, 0, 0, 0, 0
        self.entries, self.cut, self.error, self.oldest = 0, False, None, None
        self.deadline = time.monotonic() + WALK_SECONDS

    def top(self, path):
        """Walk `path`, a folder, or a file named in its folder's listing; not there adds nothing."""
        try:
            found = shares.listing(path)
        except FileNotFoundError:
            return
        except NotADirectoryError:
            self._file_in(path)
            return
        except OSError as problem:
            self.error = self.error or "TagPup could not read %s: %s." % (path, problem.strerror or problem)
            return
        self.there = True
        self._walk(found, None)

    def _file_in(self, path):
        try:
            found = shares.listing(os.path.dirname(path))
        except FileNotFoundError:
            return
        except OSError as problem:
            self.error = self.error or "TagPup could not read %s: %s." % (os.path.dirname(path), problem.strerror or problem)
            return
        if found is shares.UNANSWERED:
            self.cut = True
            return
        entry = next((entry for entry in found if paths.key(entry.path) == paths.key(path)), None)
        if entry is not None:
            self.there = True
            self._entry(entry, None, [])

    def _walk(self, found, line):
        stack = [(found, line)]
        while stack and not self.cut:
            found, line = stack.pop()
            if found is shares.UNANSWERED:
                self.cut = True
                break
            below = []
            for entry in found:
                self.entries += 1
                if self.entries > WALK_ENTRIES or time.monotonic() > self.deadline:
                    self.cut = True
                    break
                self._entry(entry, line if line is not None or self.lines is None else entry.name, below)
            for folder, line_of in below if not self.cut else ():
                try:
                    stack.append((shares.listing(folder), line_of))
                except FileNotFoundError:
                    pass   # gone meanwhile: an upload's folder removed at its Close, a pruned snapshot
                except OSError:
                    self.refused += 1

    def _entry(self, entry, line, below):
        try:
            st = entry.stat(follow_symlinks=False)
        except FileNotFoundError:
            return
        except OSError:
            self.refused += 1
            return
        attributes = getattr(st, "st_file_attributes", 0)
        if attributes & _ELSEWHERE:
            self.elsewhere += 1
            return
        if attributes & _REPARSE or stat.S_ISLNK(st.st_mode):
            return
        if stat.S_ISDIR(st.st_mode):
            below.append((entry.path, line))
            if line is not None:
                self.lines.setdefault(line, {"bytes": 0, "files": 0})
            return
        self.files += 1
        self.bytes += st.st_size
        if line is not None:
            counts = self.lines.setdefault(line, {"bytes": 0, "files": 0})
            counts["bytes"] += st.st_size
            counts["files"] += 1
        if not entry.name.endswith(snapshots.PARTIAL):
            made = born(st)
            self.oldest = made if self.oldest is None else min(self.oldest, made)


def _held(home, folder):
    """The holding row's own: each gathering a held file waits for, its library's name (None: the library is gone) and
    id, how many distinct held files and their bytes, how many of them another gathering wants too; the held files no
    gathering wants, removed at the next release or start; the bytes of arrivals under way. The row's total is the
    walk's, never a sum of these."""
    try:
        held, arriving = holding.room_taken(folder)
    except OSError as problem:
        return {"gatherings": [], "unwanted": None, "arriving": None,
                "gatherings_error": "TagPup could not read the held files: %s." % (problem.strerror or problem)}
    names = sorted(held)
    try:
        wanting = gather.read(gather.file_in(home.data), lambda cursor: gather_imports.wanted_by(cursor, names), {})
    except (OSError, result.Unavailable) as problem:   # the gather file held or damaged: said in the row, the walk's kept
        return {"gatherings": [], "unwanted": None, "arriving": arriving,
                "gatherings_error": "TagPup could not read the gather file: %s." % problem}
    found, names_of = {}, {}
    for name in names:
        for gathering_id, library in wanting.get(name, ()):
            line = found.setdefault(gathering_id, {"gathering": gathering_id, "library": library, "files": 0, "bytes": 0,
                                                   "shared": 0})
            line["files"] += 1
            line["bytes"] += held[name]
            line["shared"] += len(wanting[name]) > 1
    for line in found.values():
        key = line["library"]
        if key not in names_of:
            library = libraries.in_home(home.data, key)
            names_of[key] = library.name if library else None
        line["library"] = names_of[key]
        line["said"] = None if names_of[key] else "Its library is no longer in this home."
    unwanted = [name for name in names if name not in wanting]
    return {"gatherings": [found[gathering_id] for gathering_id in sorted(found)], "arriving": arriving,
            "unwanted": {"files": len(unwanted), "bytes": sum(held[name] for name in unwanted),
                         "said": "No gathering wants these: removed at the next release or start."},
            "gatherings_error": None}
