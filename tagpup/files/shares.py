"""Looking at a place on the disk that may be a network share that is away, without waiting for it
(docs/ARCHITECTURE.md, "Roots and machines"): the one owner of "a share is away".

A folder on a share that does not answer blocks the call that asks, for as long as Windows waits --
a page's request, a Verify's listing. So every look is made on a thread of its own and waited for a
moment (`bounded`); one that did not answer in time leaves its thread to end when the system lets it (a
daemon), takes the share as AWAY for AWAY_SECONDS -- by its drive, or its server and share, whichever of
its folders was asked -- and no other look at it is started, on another thread, while the first still
waits. A share that answered is not away. Two callers used to keep a cache each (the damaged photos'
lists, and Roots' Verify), one of them unable to say away from missing; this is the one. `stamp_of` is the look at one
file that a page of cards, a thumbnail and a bulk edit's chunk make; `folder_state` the look at a folder; `listing` the
look at what a folder holds, which every walk of photo folders makes (tagpup.files.images.photo_entries); `read_stamp` the
stamp a reader takes before its own read, which is not bounded since the read is not. `reachable_stamp` is stamp_of for a
request that answers with the file's bytes or a picture of them (a thumbnail, a video): a share away, or a file that refuses,
is Unavailable (a 503), never "not there". `read_span` is the one read of a file's bytes a request makes in pieces (a video
played): bounded, but by a longer wait, and not one another look waits behind.

Every look at a photo or a photo's folder outside this module goes through one of them, or is the reader's or writer's
own, named in the guard's list (tests/test_photo_looks_have_one_owner.py).

A look on a network share that says "not found" asks whether the share answers, in `bounded` itself, whoever made the
look: Windows says "not found" of every file on a server asleep, at once or late, in the words it uses for a file deleted,
so a "not found" is a file gone only while its share answers (#2781).

It owns "back" as well as "away": the look that did not answer in time is left running, and when it ends with an answer
the share is awake -- its mark is cleared at once, whoever waits for it (`wait_back`) is woken, and whoever asked to be
told (`on_back`) is told, on that thread. No thread of its own, no polling: a share that answered late (1.3 s for a 1.0 s
moment, 2026-10-27 and 2026-10-28) is back when its answer comes, not when its away window runs out (#2101).

It owns the mounts under a root too (`mounts_under`, Linux): a mount that shows nothing of its own, does not answer, or
was seen under a root before and is not mounted now, is "not confirmed", never a folder emptied.
"""
import collections
import ctypes
import errno
import logging
import os
import posixpath
import threading
import time

from tagpup.core import dates, mounts, paths
from tagpup.core.result import SHARE_AWAY, Result, Unavailable
from tagpup.files import lock_owners

logger = logging.getLogger(__name__)

#: How long a share that did not answer in time is taken as away, in seconds.
AWAY_SECONDS = 30.0

#: How long a request waits to hear from one file on a network share, in seconds.
SHARE_WAIT = 1.0

#: {share key: when it was last taken as away (time.monotonic)}.
_away = {}
#: {share key: when it stopped answering, by the wall clock (time.time)}: kept through the marks a share that stays away
#: renews, until it answers (away_since).
_since = {}
#: {share key: the thread still looking at it}: removed by the look itself as it ends.
_reading = {}
#: {share key: an Event set while the share is not taken as away}: what wait_back waits on.
_back = {}
#: {share key: {callback: None}}: told once, when the share answers again (on_back).
_listeners = {}
_guard = threading.Lock()


def share_of(folder):
    """The key of what `folder` is on: its drive, or its server and share -- what is away when it is."""
    spelled = paths.stored(folder)
    return paths.key(os.path.splitdrive(spelled)[0] or folder)


def on_a_share(path):
    """Is `path` spelled as a network share (\\\\server\\share, or //server/share)?"""
    return str(path).startswith(("\\\\", "//"))


#: GetDriveType's answer for a network drive.
DRIVE_REMOTE = 4

#: {drive letter: (when asked, whether it is a mapped network drive)}: a drive's type does not change from one card to the
#: next, and asking Windows costs about 0.6 ms (GetVolumePathName), which 200 cards in a batch would pay 200 times.
_drive_kinds = {}
DRIVE_KIND_FRESH = 30.0


def _without_prefix(path):
    """`path` without the \\\\?\\ (or \\\\.\\) prefix: \\\\?\\UNC\\server\\share is \\\\server\\share."""
    for prefix in ("\\\\?\\", "\\\\.\\"):
        if path.startswith(prefix):
            rest = path[len(prefix):]
            return "\\\\" + rest[4:] if rest[:4].upper() == "UNC\\" else rest
    return path


def _mount_point(path):
    """The root of the volume `path` is on: "C:\\", or the folder a volume is mounted in."""
    buffer = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetVolumePathNameW(path, buffer, 32768):
        raise OSError("no volume for %s" % path)
    return buffer.value


def _drive_type(mount):
    return ctypes.windll.kernel32.GetDriveTypeW(mount)


def _on_a_mapped_drive(path):
    """Is `path` on a mapped network drive (GetDriveType says remote)? A UNC path is on_a_share's to tell by its
    spelling. A drive's type, no read of the path, remembered per drive letter for DRIVE_KIND_FRESH seconds; False when
    Windows cannot say (and off Windows, which has no drive letters)."""
    try:
        spelled = _without_prefix(paths.stored(path))
        drive = os.path.splitdrive(spelled)[0]
        if spelled.startswith("\\\\") or not drive:
            return False
        key = drive.upper()
        now = time.monotonic()
        held = _drive_kinds.get(key)
        if held is not None and now - held[0] < DRIVE_KIND_FRESH:
            return held[1]
        remote = _drive_type(_mount_point(spelled)) == DRIVE_REMOTE
        _drive_kinds[key] = (now, remote)
        return remote
    except (OSError, AttributeError, ValueError):
        return False


def on_a_network_drive(path):
    """Is `path` on a network share: spelled as one (on_a_share), or on a mapped network drive (a drive letter that
    GetDriveType says is remote, _on_a_mapped_drive)? Either can stop answering, and a look at either is made on a
    thread that is waited for (bounded)."""
    return on_a_share(path) or _on_a_mapped_drive(path)


def nearest_existing(folder):
    """`folder`, or the nearest folder above it that is there."""
    while folder and not os.path.isdir(folder):
        above = os.path.dirname(folder)
        if above == folder:
            break
        folder = above
    return folder


def forget():
    """Forget which shares were taken as away, and who waits to be told they are back: what a test, or a Retry, starts
    from."""
    with _guard:
        _away.clear()
        _since.clear()
        _reading.clear()
        _listeners.clear()
        for event in _back.values():
            event.set()


def _left_of_away(since, away_seconds):
    """Seconds left of the window a share found away at `since` (time.monotonic) is taken as away; 0 or less when over.
    The one statement of the window, for bounded (still taken as away) and wait_back (how long to wait)."""
    return since + away_seconds - time.monotonic()


def _mark(share):
    """Take `share` as away from now. Under _guard."""
    _away[share] = time.monotonic()
    _since.setdefault(share, time.time())
    _back.setdefault(share, threading.Event()).clear()


def _answered(share):
    """`share` answered: it is not away. Under _guard; gives back the callbacks to tell (_tell), outside it."""
    _away.pop(share, None)
    _since.pop(share, None)
    event = _back.get(share)
    if event is not None:
        event.set()
    return list(_listeners.pop(share, {}))


def _tell(callbacks, share):
    """Tell each of `callbacks` that `share` is back. Never under _guard; one that raises is logged and the rest told."""
    for callback in callbacks:
        try:
            callback(share)
        except Exception:
            logger.exception("Telling that %s is back failed", share)


def bounded(location, call, seconds, away_seconds=None, waited_behind=True):
    """("ok", what `call()` returned) | ("error", the OSError it raised) | ("away", None): `call` on a
    thread of its own, waited for `seconds`. A share already taken as away answers "away" at once, and
    one whose earlier look still waits is waited for as long as any -- only a wait that timed out
    makes it away. A look that timed out is left to end: when it ends with an answer, the share is back (_answered).
    A `call` that raises "not found" (FileNotFoundError, NotADirectoryError) for a `location` on a network drive asks
    whether its share answers (_share_answers): one that does not answers "away", in time or late, and the look's end does
    not take the share as back; one that does answers the "not found" (a file deleted). The one place of that rule, so no
    caller can forget it (#2781).
    `waited_behind` False: the look is not the share's look under way that the next look waits behind -- a read of a
    file's bytes (read_span), slow by its size and its wait, must not hold every thumbnail's stamp_of behind it, nor
    make the share away by holding them past SHARE_WAIT. Whether this look timed out is its own (`ended`), whoever is
    registered."""
    away_seconds = AWAY_SECONDS if away_seconds is None else away_seconds
    share = share_of(location)
    with _guard:
        since = _away.get(share)
        still = _reading.get(share)
    if since is not None and _left_of_away(since, away_seconds) > 0:
        return "away", None
    if still is not None and still.is_alive():
        still.join(seconds)
        with _guard:
            hung = _reading.get(share) is still
            if hung:
                _mark(share)   # hung again: away from now, not from an old mark that ran out
        if hung:
            return "away", None
    box = {}

    def look():
        asleep = False
        try:
            box["value"] = call()
        except (FileNotFoundError, NotADirectoryError) as problem:
            box["error"] = problem
            asleep = on_a_network_drive(location) and not _share_answers(location)
        except OSError as problem:
            box["error"] = problem
        except Exception as problem:   # a bug in what was asked is its own message, not a hung thread
            logger.exception("The look at %s failed", location)
            box["error"] = OSError(str(problem))
        finally:
            with _guard:
                box["ended"], box["asleep"] = True, asleep
                if _reading.get(share) is thread:
                    del _reading[share]
                # The share answered: an away taken before or during this look is over, but not one the look itself
                # learned (a server that said "not found", _share_answers).
                told = [] if asleep else _answered(share)
            _tell(told, share)

    thread = threading.Thread(target=look, name="ShareLook", daemon=True)
    if waited_behind:
        with _guard:
            _reading[share] = thread
    thread.start()
    thread.join(seconds)
    with _guard:
        hung = not box.get("ended")
        if hung:
            _mark(share)
    if hung:
        logger.info("%s did not answer within %s s; its share is taken as away for %s s, or until it answers.",
                    location, seconds, away_seconds)
        return "away", None
    if box["asleep"]:
        return "away", None
    if "error" in box:
        return "error", box["error"]
    return "ok", box["value"]


def _at_once(call):
    """bounded's answer of `call()`, made here and not bounded: a look at a local disk, which does not stop answering as a
    share does, and whose "not found" is a file gone (#1387)."""
    try:
        return "ok", call()
    except OSError as problem:
        return "error", problem


def _look(location, call, seconds, away_seconds=None):
    """bounded's answer of `call()`: on its thread for a `location` on a network drive (on_a_network_drive), else at
    once (_at_once). The look of stamp_of, folder_state and listing."""
    if on_a_network_drive(location):
        return bounded(location, call, seconds, away_seconds)
    return _at_once(call)


def away_since(share):
    """When `share` (share_of) stopped answering, as the Activity page shows a time ("2026-10-28 08:33:15"), or None
    when it is not taken as away."""
    with _guard:
        since, began = _away.get(share), _since.get(share)
    if since is None or began is None or _left_of_away(since, AWAY_SECONDS) <= 0:
        return None
    return dates.recorded(began)


def on_back(share, callback):
    """Have `callback(share)` called once, on the thread of the look that hears `share` (share_of) answer again: True
    when it is taken as away now and so will be told; False, and nothing kept, when it is not (ask it). Asked again with
    the same callback while away, it is kept once. What the watcher asks for a root that does not answer."""
    with _guard:
        if share not in _away:
            return False
        _listeners.setdefault(share, {})[callback] = None
        return True


#: What stamp_of answers for a file on a share that did not answer in time.
UNANSWERED = object()

#: What stamp_of answers for a file that is there and cannot be read (permissions, a lock): not "not there".
CANNOT_READ = object()


def _share_answers(photo_path):
    """Does the network share the path is on answer? Windows says "not found" at once for a server that is asleep
    (WinError 53), a share name that is not there (67) and a mapped drive that is not connected, the same words it
    uses for a file that was deleted: a file on a share is gone only when the share is there. Asked of a network path
    alone: a local drive letter that is not connected is a drive gone, and what was on it gone (owner, 2026-10-15: no
    USB drives; #1387). The one place that learns a share is away from a quick "not found": one that does not answer
    is taken as away for AWAY_SECONDS from now, as one that did not answer in time is, so the next look -- at a file
    (stamp_of) or a folder (folder_state) -- is answered at once without asking it (#1543). Asked by bounded alone, of
    a look that said "not found" (#2781)."""
    root = os.path.splitdrive(photo_path)[0]
    if not root:
        return True
    if os.path.exists(root + os.sep):
        return True
    share = share_of(root)
    with _guard:
        _mark(share)   # a look answered from the memo never gets here (bounded), so the window runs from this look
    logger.info("%s said it is not there; its share is taken as away for %s s.", root, AWAY_SECONDS)
    return False


def _is_folder(folder):
    """"there" when `folder` is a folder now; raises FileNotFoundError when it is not (not there, or not a folder), the
    "not found" a folder on a share then asks the share by (bounded): os.path.isdir says False, never why."""
    if os.path.isdir(folder):
        return "there"
    raise FileNotFoundError(errno.ENOENT, "not a folder", folder)


def folder_state(folder, seconds=None):
    """"there" when `folder` is a folder; "unanswered" when it is on a network share (UNC, or a mapped network drive)
    that does not answer, did not answer within `seconds` (SHARE_WAIT by default), or is taken as away; otherwise
    "gone" -- a local drive letter that is not connected included. What a sync asks of a root and of a missing row's
    folder: a folder on a share it cannot look at is not a folder gone (#1356); only a share (#1387)."""
    folder = paths.stored(folder)
    state, _found = _look(folder, lambda: _is_folder(folder), SHARE_WAIT if seconds is None else seconds)
    return {"ok": "there", "away": "unanswered"}.get(state, "gone")


def _made(folder):
    os.mkdir(folder)
    return "made"


def make_folder(folder):
    """Make `folder`, one level (its parent must be there): "made"; "taken" when something is at that name already (a
    folder or a file; Windows compares names without case), so a second ask makes none; "unanswered" when it is on a
    network share that did not answer within SHARE_WAIT, or is taken as away -- an ask that timed out may still make it
    when the share answers, so the next ask may find it taken --; "gone" when its parent is not there. Raises the OSError
    of any other refusal (access denied). Bounded as every look (_look). The one maker of a folder in a library
    (tagpup.services.photos.make_folder)."""
    folder = paths.stored(folder)
    state, found = _look(folder, lambda: _made(folder), SHARE_WAIT)
    if state == "ok":
        return "made"
    if state == "away":
        return "unanswered"
    if isinstance(found, FileExistsError):
        return "taken"
    if isinstance(found, (FileNotFoundError, NotADirectoryError)):
        return "gone"
    raise found


# Mounts under a root (Linux). A root can span more than one filesystem: a NAS's child dataset for each year, or a second
# bind mount of a container under the first. A mount is told by its line of the mount table (tagpup.core.mounts) -- its
# filesystem (the device) and the folder of that filesystem it shows (its source) -- never by the device a stat gives,
# which a bind mount of a folder of its parent's own disk shares with its parent. One that shows nothing of its own (its
# parent's device, and the very folder its parent shows there: an unmounted dataset's mount point bound into a container
# on its own), that does not answer, or that a sync saw under the root before and no line names now (a dataset not
# mounted on a Linux host, or under a root bound into a container as one volume) is not confirmed: no row under it is
# removed, and the sync is not in step until it is.

#: What a sync says of a mount point under a root that shows nothing of its own (_its_own).
MOUNT_NOT_THERE_SENTENCE = ("%s is a mount point under a root, and nothing of its own is mounted on it (it shows the "
                            "folder it is mounted on): no row under it is removed, and the library is not in step, "
                            "until it is mounted. If it is a folder of the root's own, bind the root alone.")
#: What a sync says of a mount point under a root that did not answer, or could not be read (mount_state "unanswered").
MOUNT_UNANSWERED_SENTENCE = ("%s is a mount point under a root that did not answer, or could not be read: no row under "
                             "it is removed, and the library is not in step, until it answers.")
#: What a sync says of a mount a sync saw under a root (on the UTC day given) that the mount table names no more.
MOUNT_GONE_SENTENCE = ("%s was a mount under a root when a sync saw it on %s, and it is not mounted now: no row under it "
                       "is removed, and the library is not in step, until it is mounted again.")

#: What mounts_under finds under a root: the mount points it confirmed, [(point, the sentence saying why)] of those
#: it did not, and those on a network filesystem: named by the table, never looked at.
Mounts = collections.namedtuple("Mounts", "confirmed not_confirmed on_a_network", defaults=((),))


def _under(root, table):
    """[(point, Mount)] of each mount of `table` (tagpup.core.mounts.read) under `root`, its point spelled under `root` as
    given (paths.stored), as a row under the root and a kept folder are. The table names where a folder really is, so a
    root reached through a link is compared by where it leads (os.path.realpath). No look at the root for an empty table
    (Windows)."""
    if not table:
        return []
    real = os.path.realpath(root)
    return [(paths.stored(os.path.join(root, os.path.relpath(mount.point, real))), mount)
            for mount in table if paths.is_under(mount.point, real)]


def mount_points_under(root):
    """The mount points under `root`, each the top of a filesystem of its own (a child dataset, a bind mount), spelled
    under `root` as given (_under, the one answer of which mounts are under a root, and how they are spelled), sorted.
    One read of the mount table (tagpup.core.mounts.read, which raises the OSError of a read that fails); [] on Windows.
    """
    return sorted({point for point, _mount in _under(root, mounts.read())})


def _its_own(mount, table):
    """Does `mount` (a Mount of `table`) show a folder of its own? Not when it is of the filesystem its parent folder is
    on and shows the very folder that filesystem holds at its point: a bind of the folder it is mounted on, holding
    nothing but it (the mount point of a dataset not mounted, bound into a container on its own). A bind of another
    folder of the same disk shows its own; so does a filesystem of its own (another device). Its parent folder is on a
    mount of the table always (Linux lists "/")."""
    parent = mounts.on(os.path.dirname(mount.point), table)
    if parent.device != mount.device:
        return True
    below = os.path.relpath(mount.point, parent.point).replace(os.sep, "/")
    return posixpath.normpath(posixpath.join(parent.source, below)) != posixpath.normpath(mount.source)


def _mounted(mount):
    """"there" when `mount` lists. Raises the OSError of a listing that failed."""
    _list(mount)
    return "there"


def mount_state(mount, seconds=None):
    """"there" when `mount` lists (_mounted), or "unanswered": a mount whose listing failed, or did not answer within
    `seconds` (SHARE_WAIT by default), is not confirmed, never taken as empty. On a thread of its own, waited for
    (bounded)."""
    mount = paths.stored(mount)
    state, found = bounded(mount, lambda: _mounted(mount), SHARE_WAIT if seconds is None else seconds)
    return found if state == "ok" else "unanswered"


def mounts_under(folder, seen=None, seconds=None):
    """Mounts of what is mounted under `folder` (a root's first place, there), the shallowest first: each mount the
    table names under it (_under: a root reached through a link, by where it leads; each point spelled under `folder`)
    is confirmed when it shows a folder of its own (_its_own) and lists (mount_state, each within
    `seconds`), else not confirmed; and each point of `seen` ({point: the UTC day a sync first confirmed it}, the home's
    remembered mounts, tagpup.store.mounts_seen) under `folder` that no line names is not confirmed (MOUNT_GONE_SENTENCE).
    A mount on a network filesystem is neither, and not looked at: every listing passes over it (listing), a folder
    the walk did not look at, so a row under it is never removed while it is mounted. It is named as `on_a_network`, for
    the sync to remember as it remembers one confirmed: the table named it, which is what a point of `seen` says, so
    one not mounted at a later sync is not confirmed (MOUNT_GONE_SENTENCE), never its mount point's empty folder.
    A row under one not confirmed is never removed (tagpup.services.sync). One read of the mount table (tagpup.core.
    mounts.read, which raises the OSError of a read that fails); none on Windows, where nothing is mounted under a
    folder."""
    folder = paths.stored(folder)
    table = mounts.read()
    named = {paths.key(point): (point, mount) for point, mount in _under(folder, table)}
    confirmed, not_confirmed, on_a_network = [], [], []
    for point, mount in sorted(named.values(), key=lambda found: len(paths.key(found[0]))):
        if mounts.remote(mounts.on(mount.point, table).kind):
            on_a_network.append(point)    # never looked at: every listing passes over it (listing)
        elif not _its_own(mount, table):
            not_confirmed.append((point, MOUNT_NOT_THERE_SENTENCE % point))
        elif mount_state(point, seconds) != "there":
            not_confirmed.append((point, MOUNT_UNANSWERED_SENTENCE % point))
        else:
            confirmed.append(point)
    for point, day in sorted((seen or {}).items(), key=lambda item: len(paths.key(item[0]))):
        if paths.is_under(point, folder) and paths.key(point) not in named:
            point = paths.stored(point)
            not_confirmed.append((point, MOUNT_GONE_SENTENCE % (point, day)))
    return Mounts(confirmed, not_confirmed, tuple(on_a_network))


#: What a folder on a network share that did not answer is refused with: the share is named (its server and share, or
#: its drive letter), never the folder, whose path names people; the owner is told to try again, not that the folder is
#: wrong (#2129).
SHARE_AWAY_SENTENCE = "The network share %s is not answering just now. Try again when it is back."
#: SHARE_AWAY_SENTENCE as a person away from home is told it (unnamed): the server and the share are the house's.
SHARE_AWAY_UNNAMED = "The network share is not answering just now. Try again when it is back."
#: What a folder that is not there, or is not a folder, is refused with.
NOT_A_FOLDER_SENTENCE = "Path is not a valid directory: %s"
#: What a photo that is not there, or cannot be read, is refused with by a route that acts on one photo.
NOT_A_FILE_SENTENCE = "Invalid file path"


def unnamed(sentence):
    """`sentence` naming no share: SHARE_AWAY_UNNAMED for SHARE_AWAY_SENTENCE of any share, any other sentence as it is.
    What a person at a remote door is told of a share that did not answer (tagpup.web.responses)."""
    before, after = SHARE_AWAY_SENTENCE.split("%s")
    return SHARE_AWAY_UNNAMED if sentence.startswith(before) and sentence.endswith(after) else sentence


def _refused_as_away(result, path):
    """Refuse `result` as SHARE_AWAY with SHARE_AWAY_SENTENCE, naming `path`'s share, never `path` (it names people)."""
    result.refuse(SHARE_AWAY_SENTENCE % os.path.splitdrive(paths.stored(path))[0], SHARE_AWAY)


#: Why a folder in the TagPup bin (paths.in_bin) is no folder to add, index, scan, sync, list or make a root of.
IN_THE_BIN_SENTENCE = ("%s is in TagPup's bin (" + paths.DELETED_FOLDER + "): it holds the photos TagPup deleted, "
                       "which are never a library's, walked or shown. To put one back, move it out of the bin by hand.")


def bin_refusal(folder):
    """None unless `folder` is a kept folder of the TagPup bin or inside one (paths.in_bin, by its parts: no look); else
    a Result refused with IN_THE_BIN_SENTENCE. Asked by refusal_with_no_look (folder_refusal's, a root's Change
    location's), and by the asks of a folder that may be gone (a sync of one folder, the Folders tab's children)."""
    if not paths.in_bin(folder):
        return None
    result = Result(attempted=1)
    result.refuse(IN_THE_BIN_SENTENCE % folder)
    return result


#: Why a folder on a network filesystem (Linux: an NFS or SMB mount, or a program's, FUSE) is no folder to add, index,
#: sync, list or make a root of: a look at one is not bounded as a share's is on Windows, so a server that stops
#: answering would hold the walk, the page and every request behind it. Its folder, then its filesystem's kind.
ON_A_NETWORK_FILESYSTEM_SENTENCE = ("%s is on a network filesystem (%s): TagPup on Linux keeps only folders on this "
                                    "machine's own disks, since a look at a network filesystem that stops answering is "
                                    "never bounded. Run TagPup on the machine whose disk holds it (a NAS appliance's "
                                    "container), or copy the photos onto a disk of this one.")


#: How many links _real follows before it takes the rest of a path as it is spelled: Linux's own bound (MAXSYMLINKS), so
#: links in a loop end it, as os.path.realpath ends.
_LINKS_FOLLOWED = 40
#: How Windows begins a junction's target (os.readlink): a path with no limit on its length.
_LONG_PREFIX = "\\\\?\\"


def _components(path):
    """(its anchor: "/", a drive's "C:\\", or "" for a relative path; [its names]) of `path`, with no look. A path as
    Windows gives a junction's target (os.readlink: "\\\\?\\C:\\...") is taken as the plain one."""
    if os.altsep:
        path = path.replace(os.altsep, os.sep)
    if path.startswith(_LONG_PREFIX):
        path = path[len(_LONG_PREFIX):]
    drive, rest = os.path.splitdrive(path)
    anchor = drive + os.sep if rest.startswith(os.sep) else drive
    return anchor, [name for name in rest.split(os.sep) if name not in ("", os.curdir)]


def _real(folder, table):
    """(where `folder` really is, the kind of the network's or program's filesystem (mounts.remote) it is on, or None) by
    `table` (mounts.read), with no look at anything on one: each name of the path is asked of the table (mounts.on)
    before it is looked at, a link followed where it leads a name at a time (os.readlink), and the first name on a
    network filesystem ends it, the rest taken as spelled. Not os.path.realpath, which looks at every name of the path
    (lstat), the mount's point and all below it, on the calling thread with no bound: a hard NFS mount whose server
    stopped answering would hold the very check that keeps it from being looked at."""
    anchor, rest = _components(folder if os.path.isabs(folder) else os.path.join(os.getcwd(), folder))
    real, links = anchor, 0
    while rest:
        name = rest.pop(0)
        if name == os.pardir:
            real = os.path.dirname(real)
            continue
        real = os.path.join(real, name)
        mount = mounts.on(real, table)
        if mount is not None and mounts.remote(mount.kind):
            return os.path.join(real, *rest), mount.kind
        if links == _LINKS_FOLLOWED:
            continue
        try:
            target = os.readlink(real)
        except OSError:     # not a link, or not there: taken as it is spelled, as os.path.realpath takes it
            continue
        links += 1
        anchor, names = _components(target)
        real = anchor or os.path.dirname(real)
        rest = names + rest
    mount = mounts.on(real, table)
    return real, (mount.kind if mount is not None and mounts.remote(mount.kind) else None)


def network_places(folders):
    """{paths.key(place): (place, its filesystem's kind: "nfs4", "cifs", "fuse.sshfs")} of what a walk of `folders`
    passes over (listing, which asks it of each folder it lists: the one place a walk is kept off one), each on a
    network's or a program's filesystem (mounts.remote): each of `folders` on one, by the mount
    it is on where it really is (a folder reached through a link by where it leads), and under each that is not, each
    mount point on one (the later of two mounts at one point), spelled under the folder as given (_under). Nothing on
    one is looked at (_real). One read of the mount table (which raises the OSError of a read that fails: no folder is
    taken as local from a table not read); {} on Windows, where there is none, and on a machine with no such mount,
    with no look."""
    table = mounts.read()
    if not any(mounts.remote(mount.kind) for mount in table):
        return {}
    found = {}
    for folder in folders:
        kind = _real(folder, table)[1]
        if kind is not None:
            found[paths.key(folder)] = (paths.stored(folder), kind)
            continue
        # _real found every name of the folder on this machine's disks: _under's resolve looks at nothing else.
        for point, mount in _under(folder, table):
            kind = mounts.on(mount.point, table).kind
            if mounts.remote(kind):
                found[paths.key(point)] = (point, kind)
    return found


def network_refusal(folder):
    """None unless `folder` is on a network filesystem (network_places); else a Result refused with
    ON_A_NETWORK_FILESYSTEM_SENTENCE, naming its kind. Asked by refusal_with_no_look, before the folder is looked at."""
    _place, kind = network_places([folder]).get(paths.key(folder), (None, None))
    if kind is None:
        return None
    result = Result(attempted=1)
    result.refuse(ON_A_NETWORK_FILESYSTEM_SENTENCE % (paths.stored(folder), kind))
    return result


def refusal_with_no_look(folder):
    """None, or the refusal of `folder` made before any look at it: bin_refusal's for one in the TagPup bin, then
    network_refusal's for one on a network filesystem. Asked by folder_refusal, and by a root's Change location
    (tagpup.services.roots_location), which looks at the place only after it."""
    in_bin = bin_refusal(folder)
    return in_bin if in_bin is not None else network_refusal(folder)


def folder_refusal(folder, state=None):
    """None when `folder` is a folder now; else a Result refused with the one sentence of why, the same on every page,
    service and in the CLI (#2129): SHARE_AWAY_SENTENCE, refused as SHARE_AWAY (a route answers 503), for a folder
    whose network share did not answer; NOT_A_FOLDER_SENTENCE for one that is not there or not a folder; and first,
    with no look, refusal_with_no_look's: one in the TagPup bin, or on a network filesystem (Linux; the mount table
    alone). `state` is folder_state's answer when the caller has it already (a listing of the folder that did not
    answer: "unanswered")."""
    refused = refusal_with_no_look(folder)
    if refused is not None:
        return refused
    result = Result(attempted=1)
    state = folder_state(folder) if state is None else state
    if state == "there":
        return None
    if state == "unanswered":
        _refused_as_away(result, folder)
    else:
        result.refuse(NOT_A_FOLDER_SENTENCE % folder)
    return result


def file_refusal(path):
    """None when there is a file (or a folder) at `path`, as a request sent it, now (stamp_of); else a Result refused
    with why, as folder_refusal's: SHARE_AWAY_SENTENCE, refused as SHARE_AWAY (a route answers 503), when it is on a
    network share that did not answer -- not known to be gone, so never refused as gone (#3068) --; NOT_A_FILE_SENTENCE
    when it is not there, or is there and cannot be read."""
    stamp = stamp_of(path) if isinstance(path, str) and path else None
    if isinstance(stamp, tuple):
        return None
    result = Result(attempted=1)
    if stamp is UNANSWERED:
        _refused_as_away(result, path)
    else:
        result.refuse(NOT_A_FILE_SENTENCE)
    return result


def _stat(photo_path):
    """(mtime, size) of the file, asked of the disk now; raises the OSError of the look."""
    stat = os.stat(photo_path)
    return (stat.st_mtime, stat.st_size)


def stamp_of(photo_path):
    """(mtime, size) of the file now; None when it is not there (a local drive letter that is not connected
    included, #1387); CANNOT_READ when it is there and cannot be read; UNANSWERED when it is on a share that did not
    answer within SHARE_WAIT (or is away). What a page's request asks of one file, without waiting on a share gone
    away, and without taking a file it cannot read for one that is gone. A share found away is answered UNANSWERED at
    once for AWAY_SECONDS and no second thread is started while one still waits, so a page of cards on an away share
    costs one wait and not one for each. A file "not found" on a network share that does not answer (a server asleep,
    WinError 53) is UNANSWERED: not known to be gone, and the share is away, not the file unreadable (#1543; bounded)."""
    state, found = _look(photo_path, lambda: _stat(photo_path), SHARE_WAIT, AWAY_SECONDS)
    if state == "ok":
        return found
    if state == "away":
        return UNANSWERED
    return None if isinstance(found, (FileNotFoundError, NotADirectoryError)) else CANNOT_READ


#: How often a patient wait for a share asks whether it is to stop, in seconds.
STOP_EVERY = 0.5


def wait_back(share, seconds, stop=None):
    """Wait, at most `seconds`, until `share` (share_of) is no longer taken as away: the look that did not answer in time
    answered after all (bounded: the share is awake, and the wait ends at that moment), or the window it is taken as away
    for ran out. True when it is not taken as away (ask it again: a fresh look), False when it still is, or when `stop()`,
    asked every STOP_EVERY seconds, said stop. A share found away by a quick "not found" has no look to end: its window,
    or `seconds`, is waited out. The one patient wait: a walk's (Walk, patient) and a sync's root."""
    deadline = time.monotonic() + seconds
    while True:
        with _guard:
            since, event = _away.get(share), _back.get(share)
        left_away = _left_of_away(since, AWAY_SECONDS) if since is not None else 0
        if left_away <= 0:
            return True
        left = deadline - time.monotonic()
        if left <= 0 or (stop is not None and stop()):
            return False
        event.wait(min(left, left_away, STOP_EVERY))


#: How long the listing of one folder on a network share is waited for, in seconds: longer than SHARE_WAIT, since a folder
#: of thousands of photos is one answer of many parts; a share that has not given it in this long has stopped answering,
#: and the walk goes on without that folder (#2104). Windows itself waits minutes.
LISTING_WAIT = 10.0


def _list(folder):
    """The entries of `folder`, read to the end; raises the OSError of the listing."""
    with os.scandir(folder) as found:
        return list(found)


class Listing(list):
    """What listing gives of a folder: its entries, and `passed_over`, the paths of those it left out, each a mount on a
    network filesystem (network_places): a folder not looked at, which the walk says as one it could not list."""
    passed_over = ()


def listing(folder):
    """What `folder` holds: its os.DirEntry each, read to the end (on Windows each carries its kind and stamp, so asking
    an entry `is_dir()` or `stat()` asks the disk nothing more). Raises the OSError the listing raised (a folder not there,
    one that cannot be read, a listing that failed part-way). UNANSWERED when the folder is on a network share (UNC, or a
    mapped network drive) that did not give the listing within LISTING_WAIT, or is taken as away: what was not listed was
    not looked at, which is not "not there" (#1356). A listing that does not answer leaves its thread to end and takes the
    share as away, so a walk's next folder on it is answered at once (bounded).
    Nothing on a network filesystem is looked at (Linux; network_places, one read of the mount table, whose OSError is
    raised as the listing's): a folder on one is UNANSWERED, unasked, and an entry that is a mount on one is left out of
    the Listing and named in its `passed_over`, so its entry is never asked its kind or stamp. The one place of that
    rule: every walk and every look at what a folder holds is a listing, and no caller can leave it out."""
    folder = paths.stored(folder)
    on_a_network = network_places([folder])
    if paths.key(folder) in on_a_network:
        return UNANSWERED
    state, found = _look(folder, lambda: _list(folder), LISTING_WAIT)
    if state == "error":
        raise found
    if state != "ok":
        return UNANSWERED
    if not on_a_network:
        return Listing(found)
    listed = Listing(entry for entry in found if paths.key(entry.path) not in on_a_network)
    listed.passed_over = [entry.path for entry in found if paths.key(entry.path) in on_a_network]
    return listed


def reachable_stamp(path, what="photo"):
    """(mtime, size) of the file now (stamp_of), or None when it is not there; raises Unavailable, with the sentence the
    owner is shown, `what` naming the file ("photo", "video"), when it is on a share that did not answer in time (or is
    taken as away: answered at once) and when it is there and cannot be read. What a request that answers with the file's
    bytes or a picture of them asks (tagpup.services.thumbnails.serve, tagpup.services.photos.video): a 503, try again, and
    never a verdict."""
    stamp = stamp_of(path)
    if stamp is UNANSWERED:
        raise Unavailable("The network share this %s is on is away just now: try again in a moment." % what)
    if stamp is CANNOT_READ:
        raise Unavailable("The %s's file cannot be read (it is there, but permissions or another program refuse it): "
                          "try again in a moment." % what)
    return stamp


#: How long one read of a file's bytes on a network share is waited for, in seconds: a piece of a file (a video's or a
#: photo's, at most a MiB, read_span) is many answers of the share's, not one,
#: so longer than SHARE_WAIT; a share that has not given it in this long has stopped answering, and is taken as away, as
#: a listing that does not answer is (LISTING_WAIT).
READ_WAIT = 10.0


class FileChanged(OSError):
    """The file read_span was to read is no longer the one whose stamp it was given: rewritten, or another file put at its
    name. Nothing of it is answered; the reader asks for the file again."""


def _read_span(path, start, length, stamp):
    """read_span's read, asked of the disk now. Opened sharing delete as well as read and write, so TagPup's own rename
    or replace of the file is not refused for the length of the read."""
    with lock_owners.opened(path, lock_owners.ALL_SHARING) as handle:
        found = os.fstat(handle.fileno())
        if (found.st_mtime, found.st_size) != tuple(stamp):
            raise FileChanged("The file changed since it was looked at.")
        handle.seek(start)
        return handle.read(length)


def read_span(path, start, length, stamp):
    """`length` bytes of the file at `path` from `start` (fewer at its end), read only while the file is the one stamped
    `stamp` (mtime, size, as reachable_stamp gave it; the open handle's own stamp is compared, so a file replaced between
    the look and the read is not read): what a video is played by, a piece at a time. The file is opened, read and closed
    in this one call, never held between two: a handle held while a video plays would refuse a save in place of it
    (in_place._alone shares nothing); the read's own open lets the file be renamed or replaced (lock_owners.opened).

    Raises FileChanged, the OSError of the open or the read, and Unavailable (SHARE_AWAY_SENTENCE) for a file on a network
    share that did not give it within READ_WAIT, or is taken as away; the share is then away (bounded), so the next
    request is answered at once. The read on a share is bounded but not waited behind (bounded's `waited_behind`)."""
    if not on_a_network_drive(path):
        return _read_span(path, start, length, stamp)
    state, found = bounded(path, lambda: _read_span(path, start, length, stamp), READ_WAIT, waited_behind=False)
    if state == "away":
        raise Unavailable(SHARE_AWAY_SENTENCE % os.path.splitdrive(paths.stored(path))[0])
    if state == "error":
        raise found
    return found


#: Why a file's bytes were not read, as a run over many files counts it (tools/metadata_check.py):
#: the one spelling of each, why_not_read and read_whole's.
GONE, NOT_ANSWERED, UNREADABLE, CHANGED = "gone", "not_answered", "unreadable", "changed while read"
#: The bytes read_whole reads at a time, each piece one read_span: a large photo on a slow share is many waits of
#: READ_WAIT, not one it cannot be read within (a video is played by pieces of the same size, services.photos.VIDEO_READ).
READ_PIECE = 1024 * 1024


def not_stamped(stamp):
    """Why a file whose stamp_of is `stamp` is not read: GONE, NOT_ANSWERED or UNREADABLE; None for a stamp."""
    if stamp is None:
        return GONE
    if stamp is UNANSWERED:
        return NOT_ANSWERED
    if stamp is CANNOT_READ:
        return UNREADABLE
    return None


def why_not_read(path, error):
    """Why the read of the file at `path` failed, from `error`, what it raised (None: a read on a share not answered in
    time, bounded's "away"): NOT_ANSWERED, CHANGED, GONE or UNREADABLE. A file "not found" is looked at again (stamp_of),
    so one on a share that does not answer is not counted gone. The one triage of a read of a library's file that
    failed, for a run that counts them and goes on."""
    if error is None or isinstance(error, Unavailable):
        return NOT_ANSWERED
    if isinstance(error, FileChanged):
        return CHANGED
    if isinstance(error, (FileNotFoundError, NotADirectoryError)):
        return not_stamped(stamp_of(path)) or UNREADABLE
    return UNREADABLE


def file_pieces(path, stamp):
    """The pieces of the file at `path` stamped `stamp` (a stamp_of that is a stamp), each a READ_PIECE or less, read in
    order one read_span at a time, so at most a piece is held. Raises what read_span raises, and FileChanged for a file
    that ended before its stamped size. The one loop of a file's bytes against its stamp: read_whole joins it, the ZIP of
    an album's originals (tagpup.services.photos.originals_zip) streams it."""
    at = 0
    while at < stamp[1]:
        piece = read_span(path, at, min(READ_PIECE, stamp[1] - at), stamp)
        if not piece:
            raise FileChanged("The file ended before the size it was looked at with.")
        yield piece
        at += len(piece)


def read_whole(path, stamp=None):
    """("read", the bytes of the file at `path`) | (why it was not read, None: why_not_read's words), never raising:
    stamp_of (or `stamp`, what the caller's stamp_of found), then the file read a READ_PIECE at a time against that
    stamp (read_span: the file opened and closed for each, a file that changed between two pieces not read). What a
    run that copies a library's files reads them by (tools/metadata_check.py), and the daily review of what
    writes changed (tagpup.services.picture_scrub)."""
    stamp = stamp_of(path) if stamp is None else stamp
    why = not_stamped(stamp)
    if why:
        return why, None
    try:
        return "read", b"".join(file_pieces(path, stamp))
    except (OSError, Unavailable) as error:
        return why_not_read(path, error), None


def there(path):
    """Is there a file or a folder at `path` that the look could see (stamp_of gave its stamp)? False for one not there,
    one that cannot be read, and one on a share that does not answer: what a check before a write or an open asks, which
    os.path.exists answered after Windows's wait on a share that dropped."""
    return isinstance(stamp_of(path), tuple)


def known_stamp(photo_path):
    """(mtime, size) of the file now (stamp_of), or None when it is not known: not there, not readable, or on a share that
    did not answer. What a row's stamp or a vector's is taken from, where "not known" is stored as nothing."""
    stamp = stamp_of(photo_path)
    return stamp if isinstance(stamp, tuple) else None


def read_stamp(photo_path):
    """(mtime, size) of the file now, or None when it cannot be read: the stamp a reader takes just before it reads the
    file (the indexer's decode, Suggest's), recorded with what it read. Not bounded, by design: the read that follows has
    no deadline either (docs/INVARIANTS.md, "The indexer's per-photo reads have no deadline"), and a stamp given up on a
    share slow to answer would cost the photo the vector made of it. Every other look at one file asks stamp_of."""
    try:
        stat = os.stat(photo_path)
    except OSError:
        return None
    return (stat.st_mtime, stat.st_size)


class Walk:
    """One pass over many photos or folders (a warm, a repair, a bake, a sync's roots): each share found away is asked
    ONCE, its photos counted as skipped, not asked again and never counted as unreadable. The one owner of this rule; the
    passes used to write it each (#1543). `away` names the shares found away (share_of: a drive, or \\\\server\\share), in
    the order found; `skipped` counts the looks it answered unasked or not answered (photos, for stamp_of).

    A `patient` walk (a bake's, a sync's: a run over a library's files, not a page) takes no share as away on one slow
    answer: a share asleep is slower than SHARE_WAIT to give its first answer (1.3 s, measured 2026-10-27), and an
    impatient walk then counted every photo on it unreachable in seconds. It waits for the share to be back (wait_back, at
    most `wait` seconds, `stop()` asked as it waits) and asks the same photo or folder once more; only a share that does
    not answer that either is found away. Once per share, so a share that stays away costs one wait and one look, not one
    for each photo."""

    def __init__(self, patient=False, stop=None, wait=None):
        self.away = []
        self.skipped = 0
        self._shares = set()
        self.patient, self.stop = patient, stop
        self.wait = AWAY_SECONDS if wait is None else wait
        self._waited = set()

    def _ask(self, path, ask, unanswered):
        """`ask()`, the look at `path`, except `unanswered` at once, unasked, for a share this walk found away; asked once
        more after the share is back, for a patient walk."""
        share = share_of(path) if on_a_network_drive(path) else None
        if share is not None and share in self._shares:
            self.skipped += 1
            return unanswered
        found = ask()
        if found == unanswered and self.patient and share not in self._waited:
            self._waited.add(share)
            logger.info("%s did not answer; waiting for it to be back before asking it once more.", share)
            if wait_back(share, self.wait, self.stop):
                found = ask()
        if found == unanswered:
            self._shares.add(share)
            self.away.append(share)
            self.skipped += 1
        return found

    def folder_state(self, folder, seconds=None):
        """`folder_state(folder, seconds)`, except "unanswered" at once, unasked, for a share this walk found away."""
        return self._ask(folder, lambda: folder_state(folder, seconds), "unanswered")

    def stamp_of(self, photo_path):
        """`stamp_of(photo_path)`, except UNANSWERED at once, unasked, for a share this walk found away."""
        return self._ask(photo_path, lambda: stamp_of(photo_path), UNANSWERED)
