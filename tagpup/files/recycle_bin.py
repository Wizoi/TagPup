"""A photo or clip deleted by TagPup is kept in TagPup's bin, on every system (docs/plans/linux-install.md, "The TagPup
bin"; owner, Q5: "One path for all recycling"): renamed -- never copied -- into <top>/DELETED_FOLDER/<UTC day>/<its
path below the top>, the top the highest folder of its root on its own filesystem, and removed for good past the
library's deleted.keep_days (expire, each delete's and the daily job's). Items an older TagPup sent to the Windows
Recycle Bin stay there.

Only a photo or clip FILE goes (problem): a folder, a path that is not there, a file of no photo kind is refused.

What it keeps is listed (deleted_files: each file's root, day, path below the day and size; names only, never a picture)
and emptied by the owner, one file or all, for good (remove_deleted), by the one remover of the bin (_remove_tree).

It is asked, never done quietly (NotKept: the page asks "delete for good?", and `for_good` confirms it), when the file
is under none of the library's roots (a Just-look file), when it is larger than deleted.cap_percent of its disk, when
the kept folder's bytes with it would pass that cap, when its volume will not move it (names.MoveRefused), and when
the kept folder cannot be made there (a root whose top TagPup's account may not make a folder in). Never a
purge of other kept files, never a copy: a clip is an ordinary file against the cap.

The kept folder is TagPup's own: off Windows made 0700 and owned by TagPup's user, on Windows hidden (one Windows
call), inheriting its root's rights; one that is a link, or not TagPup's own, refuses the delete (NOT_OURS).

A file is UNDER DELETE (being_deleted) from the first look `delete_file` takes at it to its last step, however that
ends: the server's reader of a file a range at a time (/api/video-file, tagpup.services.photos.video) refuses one
meanwhile; the page cannot know which files a delete holds (a bulk Delete of a Select all names a source).
"""
import collections
import contextlib
import ctypes
import datetime
import hashlib
import os
import shutil
import stat
import threading
import time
from typing import NamedTuple

from tagpup.core import paths
from tagpup.files import images, lock_owners, names, shares


def _long_path(path):
    """`path` with its 8.3 names spelled out (GetLongPathNameW); as given if Windows cannot say."""
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetLongPathNameW(path, buffer, 32768):
            return buffer.value
    except (OSError, AttributeError):
        pass
    return path


def _judged(file_path):
    """(why `file_path` is no photo or clip file, or None; its LONG name: A4413~1.JPG may be holiday.jpgold, #530)."""
    given = str(file_path or "")
    name = os.path.basename(given.rstrip("\\/")) or given
    if not given or given[-1] in "\\/" or not os.path.isfile(paths.stored(given)):
        return "%s is not a file; only a photo or video file is deleted" % name, None
    long = _long_path(paths.stored(given))
    if not os.path.isfile(long) or not images.is_media(long):
        return "%s is not a photo or video; only a photo or video file is deleted" % os.path.basename(long), long
    return None, long


def problem(file_path):
    """Why `file_path` may not be deleted, or None: no existing regular file (a folder, a path with a trailing separator,
    one that is not there), no photo or clip by its extension (images.is_media). The path is judged by its LONG name
    (_judged)."""
    return _judged(file_path)[0]


def _mb(byte_count):
    return "{:,} MB".format(-(-int(byte_count) // (1 << 20)))


class NotKept(OSError):
    """A file TagPup's bin would not keep (_delete_kept: under no root, larger than the cap, past the cap, a move
    refused), asked to be deleted without `for_good`: nothing was touched. The page names it and asks; confirmed, it is
    deleted for good. `full`: the bin is only full (OVER_CAP_WHY), so the page asks in those words."""

    def __init__(self, sentence, full=False):
        super().__init__(sentence)
        self.full = full


def _unlink(path):
    """Remove the file or link `path` (never what a link points at): the one remover of a file of the bin and of one
    deleted for good. On Windows an unlink is refused (WinError 5) a file whose read-only attribute is set -- a photo
    copied from a CD or a camera card, which the rename into the bin took all the same -- so that attribute is cleared
    and the file removed; a link keeps its refusal. Any other refusal is the caller's (a player holding it open)."""
    try:
        os.unlink(path)
    except PermissionError:
        if os.name != "nt":
            raise
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not st.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
            raise
        os.chmod(path, stat.S_IWRITE)
        os.unlink(path)


def _remove_for_good(source):
    """Remove `source`, confirmed for good (_unlink): an OSError with a sentence when it cannot be (a player holding it
    open: who, lock_owners.explain; a share that refused), the file then still where it was."""
    try:
        _unlink(source)
    except OSError as e:
        raise OSError("It could not be deleted (%s): it is still where it was, and nothing was deleted."
                      % lock_owners.explain(e, source, e.strerror or str(e))) from None


# ---- The TagPup bin (docs/plans/linux-install.md, "The TagPup bin") -----------------------------------------------------

class Keeping(NamedTuple):
    """What a library's delete is kept by: its root folders (native), and its settings deleted.keep_days and
    deleted.cap_percent (tagpup.services.settings); `others`, the root folders of the home's other libraries
    (tagpup.services.photos.kept_roots), whose nested roots' mounts are never this library's tops (_tops). Every delete
    has one, a Just-look file's too (tagpup.services.photos.keeping_of): a file under none of its roots is asked."""
    roots: tuple
    keep_days: int
    cap_percent: int
    others: tuple = ()


#: A kept folder of the bin that is there and TagPup's own (deleted_folders): its path, the root it is at the top of or
#: under, and its filesystem (st_dev).
Kept = collections.namedtuple("Kept", "folder root device")

#: The day folder's name under a kept folder: the UTC day of the delete.
DAY_FORMAT = "%Y-%m-%d"
_DAY_SECONDS = 24 * 3600

#: Why a delete is asked for good rather than kept, after "... deleted for good, not kept in TagPup's bin: ".
UNDER_NO_ROOT_WHY = "it is in none of the library's root folders, where TagPup keeps what it deletes"
OVER_CAP_WHY = "what TagPup keeps of deleted photos on its disk would pass %d%% of the disk (%s)"
LARGER_THAN_CAP_WHY = "it is larger than the %d%% of its disk TagPup keeps of deleted photos (%s)"
NOT_MOVED_WHY = "TagPup could not move it into its bin: %s"
NOT_MADE_WHY = "TagPup could not make its bin's folder beside it (%s)"
#: A kept folder or day folder that is a link, not a folder, or not TagPup's own: the delete is refused, nothing moved.
NOT_OURS = ("%s is not TagPup's own folder (a folder, not a link, owned by TagPup's user and open to no one else): "
            "nothing was deleted. Move it away by hand, and TagPup makes its own.")

_used_lock = threading.Lock()
_used = {}   # {paths.key of a kept folder: its bytes, summed once a process (deleted_bytes) and counted on since}
_arriving = {}   # {paths.key of a kept folder being summed: [[bytes kept in it meanwhile], one a sum under way]}


def _plain_folder(st):
    """Is the lstat `st` a folder itself: not a link, not a junction or other reparse point."""
    return (stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode)
            and not getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _lstat(entry):
    """The lstat of a listing's entry, its filesystem (st_dev) with it: a DirEntry's own stat gives st_dev 0 on Windows."""
    return os.lstat(entry.path)


def _ours(st):
    """Is the lstat `st` a folder of the bin as TagPup makes them: a plain folder and, off Windows, owned by TagPup's user
    with no right for its group or others (0700). On Windows it inherits its root's rights."""
    if not _plain_folder(st):
        return False
    return os.name == "nt" or (st.st_uid == os.geteuid() and not st.st_mode & 0o077)


def _hide(folder):
    """Hide the kept folder `folder` on Windows (one Windows call: Explorer and a share's listing leave it out); off
    Windows the dot of its name does. What a failed call leaves is a folder shown, nothing else."""
    if os.name == "nt":
        ctypes.windll.kernel32.SetFileAttributesW(folder, stat.FILE_ATTRIBUTE_HIDDEN)


def _own_folder(folder, device, hidden=False):
    """Make `folder` (0700; `hidden`, the kept folder itself, _hide) unless it is there, and answer only once it is ours
    (_ours) on `device`: else OSError NOT_OURS."""
    try:
        os.mkdir(folder, 0o700)
        if hidden:
            _hide(folder)
    except FileExistsError:
        pass
    st = os.lstat(folder)
    if not _ours(st) or st.st_dev != device:
        raise OSError(NOT_OURS % folder)


def _tops(root, others=()):
    """The tops of `root`: the root itself, and each mount point under it (shares.mount_points_under, spelled under
    `root` as given, as a delete spells its kept folder, the very points a sync confirms) but one at or under another
    library's root nested in it (`others`: a child dataset the inner library is rooted at, say), which is that
    library's top, its kept folder kept by that library's days. The one rule of a root's tops, read by a delete
    (_top_of) and by the daily job and the storage view (deleted_folders). A delete of this library's photo below such a
    mount is kept at a top above it, a rename the system refuses across the mount (EXDEV), so it is asked
    (names.MoveRefused)."""
    nested = [other for other in others if paths.is_under(other, root)]
    return [paths.stored(root)] + [point for point in shares.mount_points_under(root) if not any(
        paths.key(point) == paths.key(other) or paths.is_under(point, other) for other in nested)]


def _holds(folder, inner):
    return paths.key(folder) == paths.key(inner) or paths.is_under(inner, folder)


def _root_of(folder, keeping):
    """The root of `keeping` (a Keeping) a file in `folder` is kept by: the deepest holding it; None when none does (a
    Just-look file outside every root), which is asked (UNDER_NO_ROOT_WHY)."""
    rooted = [paths.stored(root) for root in keeping.roots if _holds(root, folder)]
    return max(rooted, key=len) if rooted else None


def _top_of(folder, tops):
    """The top a photo in `folder` is kept at: the deepest of its root's tops (_tops) holding `folder` -- the very tops
    deleted_folders looks at, so what a delete keeps the daily job expires and the storage view counts. A rename that
    would still cross a filesystem the table names no mount of (a btrfs subvolume) is refused EXDEV by the system, and
    asked (names.MoveRefused)."""
    return max((top for top in tops if _holds(top, folder)), key=len)


def _cap(top, keeping):
    """The bytes a kept folder at `top` may hold: keeping.cap_percent of the disk `top` is on."""
    return shutil.disk_usage(top).total * keeping.cap_percent // 100


def _device(top):
    """The filesystem of the top `top`: os.stat, following a root that is a link to where its photos are, as a rename
    into it does; a kept folder and its days below it are each asked by lstat, never followed."""
    return os.stat(top).st_dev


def deleted_folders(roots, others=()):
    """([Kept], [the roots that did not answer]): each kept folder of the bin at a top of `roots` (_tops: the root itself
    or a mount point under it but one at or under a root of `others`, the home's other libraries) that is there and
    TagPup's own (_ours) on its top's filesystem. A root is looked at once, bounded (shares.bounded); one that does not
    answer is said, never taken as holding none. A kept folder of another library's root nested inside one of `roots`
    is at no top of these, a mount or not, so never one of them. A kept folder two of `roots` reach (a root and a mount
    point under it that is a root too) is given once."""
    found, away, seen = [], [], set()
    for root in roots:
        root = paths.stored(root)
        if paths.key(root) in seen:
            continue
        seen.add(paths.key(root))
        state, _answer = shares.bounded(root, lambda there=root: os.lstat(there), shares.LISTING_WAIT)
        if state != "ok":
            away.append(root)
            continue
        for top in _tops(root, others):
            folder = os.path.join(top, paths.DELETED_FOLDER)
            if paths.key(folder) in seen:
                continue
            try:
                device, st = _device(top), os.lstat(folder)
            except OSError:
                continue
            if _ours(st) and st.st_dev == device:
                seen.add(paths.key(folder))
                found.append(Kept(folder, root, st.st_dev))
    return found, away


def _files_in(folder, device):
    """Each regular file under `folder`, (its path, its lstat), by listings (shares.listing), each entry's own lstat: no
    link followed, no other filesystem walked into. A folder or file below `folder` gone mid-walk (an expiry removing a
    day past its days meanwhile) holds nothing; `folder` itself not there raises FileNotFoundError, and a listing that
    failed or did not answer OSError. The one walk of the bin's files: its sum (_summed) and its listing
    (deleted_files)."""
    pending = [folder]
    while pending:
        below = pending.pop()
        try:
            listed = shares.listing(below)
        except FileNotFoundError:
            if below == folder:
                raise
            continue
        if listed is shares.UNANSWERED:
            raise OSError("its disk did not answer")
        for entry in listed:
            try:
                st = _lstat(entry)
            except FileNotFoundError:
                continue
            if _plain_folder(st):
                if st.st_dev == device:
                    pending.append(entry.path)
            elif stat.S_ISREG(st.st_mode):
                yield entry.path, st


def _summed(folder, device):
    """The bytes of the files under `folder` (_files_in): `folder` not there raises FileNotFoundError, and a listing that
    failed or did not answer OSError."""
    return sum(st.st_size for _path, st in _files_in(folder, device))


def deleted_bytes(folder, device):
    """The bytes the kept folder `folder` holds: summed once a process (_summed) and counted on by what this process
    keeps and expires since. Only the server deletes a photo, so the count can only be high, which only asks sooner: a
    sum taken while a delete keeps a file there (the bulk Delete's question beside a Delete in another tab) adds that
    file's bytes after it (_arriving), whether the walk saw it or not, and one an expiry empties meanwhile is never
    taken down by it. Two sums of one folder under way (that question and that Delete, both the process's first) each
    take their own out at their end, by identity: the two hold equal bytes until a file is kept."""
    key = paths.key(folder)
    arrived = [0]
    with _used_lock:
        if key in _used:
            return _used[key]
        _arriving.setdefault(key, []).append(arrived)
    total = None
    try:
        total = _summed(folder, device)
    except FileNotFoundError:
        total = 0
    finally:
        with _used_lock:      # one hold: a file kept between the sum's end and its store is in one or the other
            _arriving[key] = [other for other in _arriving[key] if other is not arrived]
            if not _arriving[key]:
                del _arriving[key]
            if total is not None:
                total = _used.setdefault(key, total + arrived[0])
    return total


def _counted(folder, change):
    key = paths.key(folder)
    with _used_lock:
        if key in _used:
            _used[key] = max(0, _used[key] + change)
        for arrived in _arriving.get(key, ()):
            arrived[0] += max(change, 0)


def forget_deleted():
    """Forget the summed kept folders (a test's; a process sums each once)."""
    with _used_lock:
        _used.clear()


def _day_of(name):
    """The UTC midnight (seconds) the day folder `name` is of, or None when it is not a day as DAY_FORMAT writes one."""
    try:
        day = datetime.datetime.strptime(name, DAY_FORMAT).replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    return day.timestamp() if day.strftime(DAY_FORMAT) == name else None


Expired = collections.namedtuple("Expired", "days files bytes left away")


def _goes(when, st, keep_days):
    """The moment (seconds) the day folder of the day `when` (_day_of), whose lstat is `st`, is removed for good from:
    keep_days after the end of its day AND after its own modified time, which a delete into it, an Empty of one of its
    files or a file put back from it by hand moves on. The one rule of when a day goes: the expiry's (_expire_kept) and
    what the listing says (deleted_files' `goes`)."""
    return max(when + _DAY_SECONDS, st.st_mtime) + keep_days * _DAY_SECONDS


def _remove_tree(folder, device, chosen, counts):
    """Remove `folder` and all below it, bottom up, by listings -- or, `chosen` given (the paths.key of files), those
    files alone and the folders they leave empty, `folder` with them: a link or junction is removed itself, never
    followed (and, `chosen` given, never removed, as no listing of the bin names one); a folder on another filesystem is
    left (and so is `folder`), and so is an entry that will not go (a file another program holds open, WinError 32):
    counted, and the rest removed all the same, the next expiry trying it again; a file `chosen` does not name is left
    and not counted. The bin's one remover of what it keeps: the expiry's (_expire_kept) and an Empty's
    (remove_deleted). It adds to `counts` ([files removed, their bytes, entries left]) as it goes, so a listing that
    fails or does not answer part-way, which it raises as OSError, leaves there what it had removed by then: a write
    says what it changed, never only what it attempted."""
    listed = shares.listing(folder)
    if listed is shares.UNANSWERED:
        raise OSError("its disk did not answer")
    left = counts[2]
    for entry in listed:
        st = _lstat(entry)
        if _plain_folder(st):
            if st.st_dev == device:
                _remove_tree(entry.path, device, chosen, counts)
            elif chosen is None:
                counts[2] += 1
            continue
        if chosen is not None and paths.key(entry.path) not in chosen:
            continue
        try:
            if stat.S_ISDIR(st.st_mode):
                os.rmdir(entry.path)      # a junction: the link goes, what it points at stays
                continue
            _unlink(entry.path)           # a file, or a link (never what it points at)
        except OSError:
            counts[2] += 1
            continue
        counts[0] += 1
        counts[1] += st.st_size if stat.S_ISREG(st.st_mode) else 0
    if counts[2] == left:                 # nothing left below `folder`
        try:
            os.rmdir(folder)
        except OSError:
            if chosen is None:
                counts[2] += 1            # chosen: a folder still holding what was not chosen stays, as it should


def _expire_kept(kept, keep_days, now, counts):
    """Remove for good each day folder directly in `kept` (a Kept) gone by `now` (_goes: keep_days after its name's day
    and its own modified time); a plain folder of TagPup's own (_ours, lstat) on the kept folder's
    filesystem. Anything else in it is left. It adds to `counts` ([days, files, bytes, left]) as it goes, so a listing
    that fails or does not answer part-way (OSError) leaves there what went before it (_remove_tree), and the kept
    folder's sum is taken down by what went, whenever it stops."""
    try:
        _expire_days(kept, keep_days, now, counts)
    finally:
        _counted(kept.folder, -counts[2])


def _expire_days(kept, keep_days, now, counts):
    listed = shares.listing(kept.folder)
    if listed is shares.UNANSWERED:
        raise OSError("its disk did not answer")
    for entry in listed:
        when = _day_of(entry.name)
        if when is None:
            continue
        st = _lstat(entry)
        if not _ours(st) or st.st_dev != kept.device or _goes(when, st, keep_days) > now:
            continue
        day = [0, 0, 0]
        try:
            _remove_tree(entry.path, kept.device, None, day)
        finally:
            counts[1], counts[2], counts[3] = counts[1] + day[0], counts[2] + day[1], counts[3] + day[2]
        counts[0] += not day[2]


def expire(keeping, now=None):
    """Remove for good what the kept folders of `keeping`'s roots hold past its keep_days (_expire_kept): the daily job's
    and each delete's. A root that does not answer, or a kept folder that cannot be listed, is skipped and counted in
    `away`, never taken as empty. The caller holds the lock of changes of photo files (file_changes.exclusively). Expired."""
    now = time.time() if now is None else now
    found, away = deleted_folders(keeping.roots, keeping.others)
    days = files = size = left = 0
    missed = len(away)
    for kept in found:
        counts = [0, 0, 0, 0]
        try:
            _expire_kept(kept, keeping.keep_days, now, counts)
        except OSError:
            missed += 1                   # what it removed before it stopped is counted all the same
        days, files, size, left = days + counts[0], files + counts[1], size + counts[2], left + counts[3]
    return Expired(days, files, size, left, missed)


# ---- What the bin holds, and emptying it (the Settings page; docs/plans/linux-install.md, "See and empty") -------------

#: A file the TagPup bin keeps (deleted_files): the root it was deleted under, as the library's roots give it; its top
#: below that root ("" the root itself, else a mount point's path below it, "/" between); the UTC day of its delete (its
#: day folder's name); its path below that day folder ("/" between: its path below its top, where it is put back by
#: hand); its bytes; and the UTC day the daily job removes it from (_goes, as the expiry asks it). `native`, where
#: it is, and `kept`, its Kept, are the server's: never sent, never taken from a page.
Deleted = collections.namedtuple("Deleted", "root top day path size goes native kept")

#: What deleted_files answers: `files`, every file kept, in (root, top, day, path) order; `away`, the roots whose kept
#: folders did not answer, never taken as holding none; `seen`, a digest of `files` by what names each (named), which a
#: whole Empty is held to: the bin emptied only while it holds exactly what the owner was shown.
DeletedListing = collections.namedtuple("DeletedListing", "files away seen")


def named(deleted):
    """What names the Deleted `deleted` to a page and back: (root, top, day, path, size). The size too, so a file kept
    later at a name an Empty freed is another file."""
    return deleted.root, deleted.top, deleted.day, deleted.path, deleted.size


def _slashed(relative):
    return relative.replace(os.sep, "/")


def _day_files(kept, day, keeping):
    """The Deleted of the day folder `day` (a listing's entry) of the Kept `kept`: none unless its name is a day
    (DAY_FORMAT) and it is a plain folder of TagPup's own on the kept folder's filesystem (_ours, lstat), as the expiry
    asks, whatever its age; gone meanwhile, none. OSError when a listing below it fails or does not answer."""
    when = _day_of(day.name)
    if when is None:
        return []
    try:
        st = _lstat(day)
        if not _ours(st) or st.st_dev != kept.device:
            return []
        top = os.path.dirname(kept.folder)
        top_below = "" if paths.key(top) == paths.key(kept.root) else _slashed(os.path.relpath(top, kept.root))
        goes = time.strftime(DAY_FORMAT, time.gmtime(_goes(when, st, keeping.keep_days)))
        return [Deleted(kept.root, top_below, day.name, _slashed(os.path.relpath(path, day.path)), file_st.st_size, goes,
                        path, kept) for path, file_st in _files_in(day.path, kept.device)]
    except FileNotFoundError:
        return []


def deleted_files(keeping, only=None):
    """What the kept folders of `keeping`'s roots hold (deleted_folders: this library's tops only, so the outer library
    of a nested pair never lists the inner's), every regular file of each day folder the expiry would look at, by
    bounded listings (shares.listing), lstat, no link followed and no other filesystem walked into: a DeletedListing. A
    root that does not answer, or a kept folder whose listing fails or does not answer, is in `away`, its files not
    listed and never taken as gone. `only`, a (root, day) of a Deleted: that day's folders alone are walked, as an
    Empty of one file asks under the lock of changes of photo files. Reads, never removes."""
    found, away = deleted_folders(keeping.roots, keeping.others)
    away, files = list(away), []
    for kept in found:
        if only is not None and kept.root != only[0]:
            continue
        try:
            listed = shares.listing(kept.folder)
            if listed is shares.UNANSWERED:
                raise OSError("its disk did not answer")
            files += [each for day in listed if only is None or day.name == only[1]
                      for each in _day_files(kept, day, keeping)]
        except FileNotFoundError:
            continue                      # the kept folder gone since the look: it holds nothing
        except OSError:
            if kept.root not in away:
                away.append(kept.root)
    files.sort(key=lambda each: (each.root, each.top, each.day, each.path))
    digest = hashlib.sha256("\n".join("\0".join(map(str, named(each))) for each in files).encode("utf-8"))
    return DeletedListing(files, away, digest.hexdigest()[:32])


def remove_deleted(files):
    """Remove for good each of `files` (Deleted, of a deleted_files taken under the lock of changes of photo files,
    file_changes.exclusively), by the bin's one remover (_remove_tree), a day folder at a time, choosing those files
    alone: a file kept beside them since, a link, anything no listing gave is left; the folders they leave empty go, the
    day's with them. Each file is gone or still kept, whenever it stops: the next listing says which. The kept folders'
    sums are counted down by what went, a day whose disk stopped answering part-way too. (files removed, their bytes,
    files left: held open, or their disk stopped answering)."""
    days = {}
    for each in files:
        days.setdefault((each.kept, each.day), []).append(each)
    removed = size = left = 0
    for (kept, day), chosen in days.items():
        counts = [0, 0, 0]
        try:
            _remove_tree(os.path.join(kept.folder, day), kept.device, {paths.key(each.native) for each in chosen}, counts)
        except OSError:
            counts[2] = len(chosen) - counts[0]   # what it had not removed when it stopped is still kept
        removed, size, left = removed + counts[0], size + counts[1], left + counts[2]
        _counted(kept.folder, -counts[1])
    return removed, size, left


#: Where a delete from one folder is kept (deleted_places): its kept folder, the bytes that may hold (_cap), and the bytes
#: it holds (deleted_bytes).
Place = collections.namedtuple("Place", "folder cap used")


def _place(top, keeping):
    """The Place of a delete kept at the top `top`, or None when its disk cannot be asked or does not answer: its cap and
    filesystem asked bounded (shares.bounded), its sum by bounded listings (_summed)."""
    state, disk = shares.bounded(top, lambda: (_cap(top, keeping), _device(top)), shares.LISTING_WAIT)
    if state != "ok":
        return None
    kept_folder = os.path.join(top, paths.DELETED_FOLDER)
    try:
        return Place(kept_folder, disk[0], deleted_bytes(kept_folder, disk[1]))
    except OSError:
        return None


def deleted_places(keeping, folders):
    """{paths.key of each of `folders` (native): the Place a delete of a file in it is kept at, or None when it is under
    none of `keeping`'s roots (asked, UNDER_NO_ROOT_WHY)} by the rule _delete_kept keeps one by (_root_of, _top_of,
    _cap, deleted_bytes), for a question that weighs many files before they go (tagpup.services.selection). Each root's
    tops are asked once, each top's disk once and bounded (_place): a share that stops answering is said in the
    question's time, never waited on for the system's. A folder whose disk cannot be asked or does not answer is left
    out: the delete of each of its files asks again (one whose share is away refused untouched, delete_planned). Nothing
    is expired here: what the delete expires first only makes room, which only asks less."""
    found, tops, places = {}, {}, {}
    for folder in folders:
        root = _root_of(folder, keeping)
        if root is None:
            found[paths.key(folder)] = None
            continue
        try:
            if paths.key(root) not in tops:
                tops[paths.key(root)] = _tops(root, keeping.others)
            top = _top_of(folder, tops[paths.key(root)])
        except OSError:
            continue
        if paths.key(top) not in places:
            places[paths.key(top)] = _place(top, keeping)
        if places[paths.key(top)] is not None:
            found[paths.key(folder)] = places[paths.key(top)]
    return found


def _kept_not_kept(source, why):
    return "%s would be deleted for good, not kept in TagPup's bin: %s. Nothing was deleted." % (
        os.path.basename(source), why)


def _delete_kept(source, size, for_good, keeping):
    """Delete the file `source` of `size` bytes into the TagPup bin: renamed (names.move, never a copy) to
    <top>/DELETED_FOLDER/<UTC day>/<its path below the top>, the top the highest folder of its root on its own
    filesystem (_top_of), a second of one name on one day numbered (names.numbered), and one
    found there under a name already (a delete killed between the move's link and its unlink) finished by
    names.finish_move, so the settle's second send keeps it once. First what is past the age there goes
    (_expire_kept; one that fails, a listing that did not answer, fails no delete: the daily job counts it). Asked,
    NotKept, nothing touched -- and with `for_good` removed where it is -- when it is under none of
    `keeping`'s roots, when it is larger than the cap (deleted.cap_percent of its disk), when the
    kept folder's bytes with it would pass the cap, when its volume will not move it (names.MoveRefused), and when its
    kept or day folder may not be made (NOT_MADE_WHY). A kept or day folder that is a link or not TagPup's own refuses
    it (NOT_OURS)."""
    def for_good_or_asked(why, full=False):
        if not for_good:
            raise NotKept(_kept_not_kept(source, why), full=full)
        _remove_for_good(source)
        return {"for_good": True, "why_for_good": why, "keep_days": None}

    root = _root_of(os.path.dirname(source), keeping)
    if root is None:
        return for_good_or_asked(UNDER_NO_ROOT_WHY)
    top = _top_of(os.path.dirname(source), _tops(root, keeping.others))
    device = _device(top)
    kept = Kept(os.path.join(top, paths.DELETED_FOLDER), root, device)
    now = time.time()
    if os.path.lexists(kept.folder):
        if not _ours(os.lstat(kept.folder)):
            raise OSError(NOT_OURS % kept.folder)
        try:
            _expire_kept(kept, keeping.keep_days, now, [0, 0, 0, 0])
        except OSError:
            pass
    cap = _cap(top, keeping)
    if size > cap:
        return for_good_or_asked(LARGER_THAN_CAP_WHY % (keeping.cap_percent, _mb(cap)))
    if deleted_bytes(kept.folder, device) + size > cap:
        return for_good_or_asked(OVER_CAP_WHY % (keeping.cap_percent, _mb(cap)), full=True)
    day = os.path.join(kept.folder, time.strftime(DAY_FORMAT, time.gmtime(now)))
    wanted = os.path.join(day, os.path.relpath(source, top))
    try:
        _own_folder(kept.folder, device, hidden=True)
        _own_folder(day, device)
        os.makedirs(os.path.dirname(wanted), 0o700, exist_ok=True)
    except PermissionError as e:
        return for_good_or_asked(NOT_MADE_WHY % (e.strerror or type(e).__name__))
    part = os.path.dirname(wanted)
    while paths.key(part) != paths.key(day):    # a link planted in the day folder is never moved through
        st = os.lstat(part)
        if not _plain_folder(st) or st.st_dev != device:
            raise OSError(NOT_OURS % part)
        part = os.path.dirname(part)
    n = 1
    while True:
        target = names.numbered(wanted, n)
        if os.path.lexists(target):            # a name taken, a link at it too ...
            if names.finish_move(source, target):
                break          # ... by this file: a delete killed between the move's link and its unlink, finished
            n += 1
            continue
        try:
            names.move(source, target)
            break
        except FileExistsError:
            continue           # another delete took the name between the look and the move: the next one
        except names.MoveRefused as refusal:
            return for_good_or_asked(NOT_MOVED_WHY % refusal.strerror.rstrip("."))
        except OSError as e:
            raise OSError("It could not be moved into TagPup's bin (%s): it is still where it was, and nothing was "
                          "deleted." % lock_owners.explain(e, source, e.strerror or str(e))) from None
    _counted(kept.folder, size)
    return {"for_good": False, "why_for_good": None, "keep_days": keeping.keep_days}


_under_delete_lock = threading.Lock()
_under_delete = {}      # {paths.key of a file: how many deletes of it are under way (two pages may delete one file at once)}


@contextlib.contextmanager
def _deleting(file_path):
    """`file_path` is under delete (being_deleted) for the length of the block, and released however the block ends."""
    key = paths.key(file_path)
    with _under_delete_lock:
        _under_delete[key] = _under_delete.get(key, 0) + 1
    try:
        yield
    finally:
        with _under_delete_lock:
            _under_delete[key] -= 1
            if not _under_delete[key]:
                del _under_delete[key]


def being_deleted(file_path):
    """Is a delete of `file_path` under way in this process (delete_file, from its first look to its last step)? Only the server
    deletes a photo or clip, so this process is the one that knows."""
    key = paths.key(file_path)
    with _under_delete_lock:
        return key in _under_delete


def delete_file(file_path, for_good=False, *, keeping):
    """Delete a photo or clip FILE the one way every delete of one takes: renamed into TagPup's bin by `keeping` (a
    Keeping: the library's roots and its two settings, tagpup.services.photos.keeping_of; required, so no delete is
    asked "for good" for want of one), _delete_kept. {"for_good": bool,
    "why_for_good": the phrase of why it was deleted for good, or None, "keep_days": the days it is kept, or None}.
    Raises ValueError (problem) or OSError with a sentence; the original is then still there. Deleted for good only with
    `for_good` (the owner was told and confirmed), else NotKept, nothing touched. The file is under delete
    (being_deleted) until this returns or raises: the panel's delete and each of a bulk Delete's alike."""
    with _deleting(file_path):
        return _delete_file(file_path, for_good, keeping)


def _delete_file(file_path, for_good, keeping):
    why, _long = _judged(file_path)
    if why:
        raise ValueError(why)
    source = paths.stored(file_path)
    try:
        size = os.lstat(source).st_size
    except OSError as e:
        raise OSError("Could not look at the file (%s). Nothing was deleted." % (e.strerror or e)) from None
    return _delete_kept(source, size, for_good, keeping)
