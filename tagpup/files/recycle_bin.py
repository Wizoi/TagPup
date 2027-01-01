"""Sending a photo or a clip to the Windows Recycle Bin, where it can be restored from.

Only a photo or clip FILE goes (problem): SHFileOperation with FOF_ALLOWUNDO takes a directory with
everything in it as readily (2026-10-02, the Just-look review, #520). A clip goes as a photo does, up to
MOST_CLIP_BYTES; a larger one is deleted for good, on any drive, only once the owner was told so and confirmed it, never copied
through this PC (too_large_to_copy; DECISIONS 2026-11-02 item 7 and 2026-11-08).

And only a file on a local fixed drive can be restored from the Bin. The Bin is per volume and
there is none on a network share, a mapped network drive or a removable drive: SHFileOperation
reports success for a file on one, and the file is gone for good. Checked 2026-10-02 on a UNC path
to local storage (\\\\localhost\\C$\\...): it reported success, the file was gone, and the Bin's
$Recycle.Bin held no entry for it, where the same file by its local path held one. So `goes_to_bin`
says it beforehand, for the page to tell the owner before it deletes, and the reply after. Nor does a Bin keep a file
larger than its capacity (its per-volume MaxCapacity), or any file when it is set to NukeOnDelete: asked without a
question (FOF_NOCONFIRMATION), Windows deletes such a file for good and reports success. So a file on a drive with a Bin
is first weighed against what that Bin keeps (`keeps_up_to`): one it would not keep is deleted for good only when the
owner was told so and confirmed it (`delete_file`'s `for_good`; DECISIONS 2026-11-08), else refused untouched (NotKept),
and the reply says it was deleted for good, never that it went to the Bin.

**Nothing is deleted for good** (#694, the owner's decision, 2026-10-04). A photo or clip in a place with no Recycle Bin goes
THROUGH THIS PC (`delete_file`, the one way every delete of one takes: Organize's and the bulk Delete's): it is copied under
<Downloads>/TagPup deleted from shares/<server>/<share>/<path> (the Downloads known folder, wherever it was moved), the copy is
checked against the original (size, then a SHA-256 of each), the COPY is sent to this PC's Recycle Bin, and only then is the
original deleted at its place. Each step that fails leaves the original where it is: a copy that fails or differs is taken away; a
Bin that refuses the copy, the copy taken away; an original that cannot be deleted after its copy is in the Bin is still there,
and so the file is there twice -- the error says so. Restored from the Bin, the copy goes back to the mirror folder under
Downloads, not to the share. Before copying, the drive of that folder must have room for the copy and SPARE_BYTES more.

And a copy is made only where it would be KEPT (the owner's review, #703-#706; `can_copy_here`): Windows makes room in a full
Recycle Bin by purging its OLDEST items for good, so the Bin of the Downloads volume must hold what it holds, the copies, and
BIN_MARGIN of its capacity (its per-volume MaxCapacity; a Bin set to NukeOnDelete keeps nothing, and a file larger than the Bin
is not kept either). A Bin that would not keep the copies -- full, set to delete at once, or smaller than one -- is
`copies_not_kept`: the file is then deleted for good where it is only when the owner was told so and confirmed it (the one
confirm path of `for_good`, NotKept with `full` when the Bin is full: the page asks "The Recycle Bin is full: delete
permanently instead?"; owner, 2026-11-12), else refused untouched; no copy is made. The Bin's size is asked of Windows (SHQueryRecycleBinW: 11.8 s for 3,353 items here) once, then counted
on by what this process sends (`note_binned`), and asked again after BIN_FRESH -- and before a delete of one file says the Bin is
full or deletes it for good because it is (`delete_file`'s `fresh`: it may have been emptied since). A copy whose path would be MAX_PATH or more is
refused up front (SHFileOperation takes none). A Downloads folder under OneDrive is refused: a copy would be synced to the cloud
before it was recycled. A `.partial` a crash left for the same name is taken away on the way in.

A file is UNDER DELETE (`being_deleted`) from the first look `delete_file` takes at it to its last step, however that ends: a
copy through this PC can take minutes, and a read of the original as it is removed makes the remove fail, the copy in the Bin
and the file there twice. The server's reader of a file a range at a time (/api/video-file, tagpup.services.photos.video)
refuses one meanwhile; the page cannot know which files a delete holds (a bulk Delete of a Select all names a source).
"""
import collections
import contextlib
import ctypes
import datetime
import hashlib
import os
import re
import shutil
import stat
import threading
import time
import uuid
from typing import NamedTuple

from tagpup.core import paths
from tagpup.files import images, lock_owners, names, shares

#: GetDriveType's answers.
DRIVE_REMOVABLE, DRIVE_FIXED, DRIVE_REMOTE = 2, 3, 4

#: Why a delete there is permanent, as a phrase after "it is" (the page and the reply say them).
NETWORK = "on a network share"
REMOVABLE = "on a removable drive"
SUBST = "on a substituted (SUBST) drive"
NO_BIN = "on a drive without a Recycle Bin"


def _long_path(path):
    """`path` with its 8.3 names spelled out (GetLongPathNameW); as given if Windows cannot say."""
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetLongPathNameW(path, buffer, 32768):
            return buffer.value
    except (OSError, AttributeError):
        pass
    return path


#: The largest clip TagPup sends to a Recycle Bin (DECISIONS 2026-11-08, A5): one up to 2 GiB goes as a photo does -- from a
#: share, a copy of the whole file through this PC, the share read twice to check it --; a larger one is deleted for good once
#: confirmed, on any drive, never copied (too_large_to_copy; DECISIONS 2026-11-02 item 7: a 10 GB copy over the share is the
#: reason). 2,168 of photo_index's 2,179 clips are within it, 11 over, the largest 9,635 MB (counted 2026-11-08).
MOST_CLIP_BYTES = 2 << 30


def too_large_to_copy(file_path, size):
    """Is `file_path` a clip (images.is_clip) of more than MOST_CLIP_BYTES at `size` bytes: one deleted for good once
    confirmed, never sent to a Bin nor copied through this PC. The one rule in Python; store/selection_folders is its SQL
    (`clips_over`, and what bytes_by_folder leaves out of the copies)."""
    return images.is_clip(file_path) and size > MOST_CLIP_BYTES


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


def _without_prefix(path):
    """`path` without the \\\\?\\ (or \\\\.\\) prefix: \\\\?\\UNC\\server\\share is \\\\server\\share."""
    for prefix in ("\\\\?\\", "\\\\.\\"):
        if path.startswith(prefix):
            rest = path[len(prefix):]
            return "\\\\" + rest[4:] if rest[:4].upper() == "UNC\\" else rest
    return path


def _real(path):
    """`path` with its links followed (a symlink or junction to a share leads there)."""
    return os.path.realpath(path)


def _mount_point(path):
    """The root of the volume `path` is on: "C:\\", or the folder a volume is mounted in."""
    buffer = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetVolumePathNameW(path, buffer, 32768):
        raise OSError("no volume for %s" % path)
    return buffer.value


def _drive_type(mount):
    return ctypes.windll.kernel32.GetDriveTypeW(mount)


def _dos_device(drive):
    """What the drive letter `drive` ("Z:") stands for: \\Device\\HarddiskVolume3 for a disk,
    \\??\\C:\\dir for a SUBST drive; None if Windows cannot say."""
    buffer = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.QueryDosDeviceW(drive, buffer, 32768):
        return None
    return buffer.value


def _reason_for(path):
    """Why a file at `path`, as spelled, would not go to the Bin, or None."""
    spelled = _without_prefix(paths.stored(path))
    if spelled.startswith("\\\\"):
        return NETWORK
    try:
        # A SUBST drive first: GetVolumePathName cannot say which volume one is on.
        drive = os.path.splitdrive(spelled)[0]
        device = _dos_device(drive) if drive else None
        if device and device.startswith("\\??\\"):
            return SUBST
        mount = _mount_point(spelled)
        kind = _drive_type(mount)
        if kind == DRIVE_REMOTE:
            return NETWORK
        if kind == DRIVE_REMOVABLE:
            return REMOVABLE
        if kind != DRIVE_FIXED:
            return NO_BIN
        if drive and mount.rstrip("\\/") == drive:
            # A bare drive letter must stand for a real disk volume.
            if device is None or not device.startswith("\\Device\\Harddisk"):
                return NO_BIN
    except (OSError, AttributeError, ValueError):
        return NO_BIN
    return None


#: {drive letter: (when asked, whether it is a mapped network drive)}: a drive's type does not change from one card to the
#: next, and asking Windows costs about 0.6 ms (GetVolumePathName), which 200 cards in a batch would pay 200 times.
_drive_kinds = {}
DRIVE_KIND_FRESH = 30.0


def on_a_network_drive(path):
    """Is `path` on a mapped network drive (GetDriveType says remote)? A UNC path is the caller's to tell by its spelling.
    A drive's type, no read of the path, remembered per drive letter for DRIVE_KIND_FRESH seconds; False when Windows
    cannot say."""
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


def no_bin_reason(file_path):
    """Why a file at `file_path` would be deleted for good, not moved to the Recycle Bin -- NETWORK,
    REMOVABLE, SUBST or NO_BIN -- or None when it goes to the Bin. Judged by the path as spelled (a
    SUBST drive resolves to its folder only once its links are followed) and again by where its links
    lead (a junction or symlink to a share); a \\\\?\\ prefix is looked through; when unsure, NO_BIN.
    Reads nothing of the file."""
    reason = _reason_for(file_path)
    if reason:
        return reason
    try:
        real = _real(paths.stored(file_path))
    except OSError:
        return NO_BIN
    return _reason_for(real)


#: The folder under Downloads that copies of photos from places with no Recycle Bin are recycled from (#694).
MIRROR_FOLDER = "TagPup deleted from shares"

#: What must be left free on the drive of the Downloads folder after the copies: a full system disk is worse than a delete refused.
SPARE_BYTES = 1 << 30

#: Windows' FOLDERID_Downloads.
_DOWNLOADS_ID = "{374DE290-123F-4565-9164-39C4925E467B}"


def _known_downloads():
    """The Downloads known folder as Windows says it (SHGetKnownFolderPath): where the owner moved it, if they did. Raises
    OSError when Windows cannot say."""
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    raw = uuid.UUID(_DOWNLOADS_ID).bytes_le
    folder_id = GUID.from_buffer_copy(raw)
    found = ctypes.c_wchar_p()
    shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
    result = shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(found))
    try:
        if result != 0 or not found.value:
            raise OSError("SHGetKnownFolderPath answered %d" % result)
        return found.value
    finally:
        ole32.CoTaskMemFree(found)


def downloads_folder():
    """This PC's Downloads folder: TAGPUP_DOWNLOADS when set (a test's home sets it: no test writes the owner's Downloads), else
    the known folder (SHGetKnownFolderPath, FOLDERID_Downloads: it can have been moved to another drive), else the profile's
    Downloads when Windows cannot say."""
    given = os.environ.get("TAGPUP_DOWNLOADS")
    if given:
        return given
    try:
        return _known_downloads()
    except (OSError, AttributeError, ValueError):
        return os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), "Downloads")


def mirror_root():
    """Where copies of photos from places with no Recycle Bin are put to be recycled, and so where Windows restores them:
    <Downloads>\\TagPup deleted from shares."""
    return os.path.join(downloads_folder(), MIRROR_FOLDER)


def mirror_of(file_path, root=None):
    """Where the copy of `file_path` goes under `root` (mirror_root): \\\\server\\share\\a\\b.jpg at root\\server\\share\\a\\b.jpg,
    E:\\a\\b.jpg at root\\E\\a\\b.jpg; a \\\\?\\ prefix looked through."""
    spelled = _without_prefix(paths.stored(file_path))
    if spelled.startswith("\\\\"):
        rest = spelled[2:]
    else:
        drive, tail = os.path.splitdrive(spelled)
        rest = drive.rstrip(":") + "\\" + tail
    parts = [part for part in re.split(r"[\\/]+", rest) if part]
    return os.path.join(root or mirror_root(), *parts)


def nearest_existing(folder):
    """`folder`, or the nearest folder above it that is there."""
    while folder and not os.path.isdir(folder):
        above = os.path.dirname(folder)
        if above == folder:
            break
        folder = above
    return folder


def room_for(byte_count, root=None):
    """None when the drive of the copies' folder has room for `byte_count` more and SPARE_BYTES to spare; else the sentence."""
    root = root or mirror_root()
    try:
        free = shutil.disk_usage(nearest_existing(root)).free
    except OSError as e:
        return "Could not tell how much room there is on this PC for the copies (%s). Nothing was deleted." % (e.strerror or e)
    if free >= byte_count + SPARE_BYTES:
        return None
    mb = 1024 * 1024
    return ("There is not room on this PC for the copies: %s MB needed in %s and %s MB free on its drive, keeping 1 GB spare. "
            "Nothing was deleted." % ("{:,}".format(-(-byte_count // mb)), root, "{:,}".format(free // mb)))


#: The Recycle Bin (SHFileOperation) takes no path of this many characters or more.
MAX_PATH = 260

#: What is kept free of the Recycle Bin's capacity: a Bin filled to the brim purges its oldest items for the next file.
BIN_MARGIN = 0.05

#: How long the Bin's size, as Windows last said it plus what this process sent since, is trusted before it is asked again.
BIN_FRESH = 600.0

#: The Bin's per-volume settings, under HKEY_CURRENT_USER.
_BITBUCKET = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume"

_bin_lock = threading.Lock()
_bin_seen = {}      # {volume key: [when asked (monotonic), bytes Windows said, bytes this process sent since]}
_bin_asked = [0]    # how many times Windows was asked a Bin's size (a count, not a time: the clock's tick is 15 ms)


def forget_bin():
    """Forget what was asked of the Bins (a test; nothing else needs to)."""
    with _bin_lock:
        _bin_seen.clear()


def _volume_root(path):
    """The volume the folder `path` is (or would be) on: "C:\\"."""
    return _mount_point(nearest_existing(path) or path)


def _volume_guid(mount):
    buffer = ctypes.create_unicode_buffer(300)
    if not ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(mount, buffer, 300):
        raise OSError("no volume name for %s" % mount)
    found = re.search(r"\{[0-9A-Fa-f-]+\}", buffer.value)
    if not found:
        raise OSError("no volume GUID for %s" % mount)
    return found.group(0)


def _registry_value(key_path, name):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
        return winreg.QueryValueEx(key, name)[0]


def _test_bin():
    """TAGPUP_RECYCLE_BIN, "capacity MB,used MB,nuke": a test home's Bin (tests/own_home.py), or None."""
    given = os.environ.get("TAGPUP_RECYCLE_BIN")
    if not given:
        return None
    capacity, used, nuke = (int(part) for part in given.split(","))
    return capacity << 20, used << 20, bool(nuke)


def _bin_settings(mount):
    """(the Bin's capacity in bytes, whether it is set to delete at once) of the volume `mount`, from its BitBucket key. A volume
    with no key has Windows' default, taken as 5 % of the volume (a guess on the safe side)."""
    test = _test_bin()
    if test is not None:
        return test[0], test[2]
    key = _BITBUCKET + "\\" + _volume_guid(mount)
    try:
        capacity = int(_registry_value(key, "MaxCapacity")) << 20
    except OSError:
        capacity = shutil.disk_usage(mount).total // 20
    try:
        nuke = bool(_registry_value(key, "NukeOnDelete"))
    except OSError:
        nuke = False
    return capacity, nuke


def _query_bin(mount):
    """What the Bin of `mount` holds now, in bytes (SHQueryRecycleBinW: seconds on a Bin of thousands of items)."""
    from ctypes import wintypes

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]

    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    result = ctypes.windll.shell32.SHQueryRecycleBinW(mount, ctypes.byref(info))
    if result != 0:
        raise OSError("SHQueryRecycleBinW answered %d" % result)
    return int(info.i64Size)


def _bin_size(mount):
    test = _test_bin()
    return test[1] if test is not None else _query_bin(mount)


def _bin_used(mount, fresh=False):
    """The Bin's size: as Windows last said it plus what this process has sent since; asked again when `fresh` or older than
    BIN_FRESH."""
    key = paths.key(mount)
    with _bin_lock:
        seen = _bin_seen.get(key)
        if seen is not None and not fresh and time.monotonic() - seen[0] < BIN_FRESH:
            return seen[1] + seen[2]
    size = _bin_size(mount)
    with _bin_lock:
        _bin_seen[key] = [time.monotonic(), size, 0]
        _bin_asked[0] += 1
    return size


def note_binned(folder, byte_count):
    """`byte_count` more went to the Bin of the volume of `folder` from this process: counted until the Bin is asked again."""
    try:
        key = paths.key(_volume_root(folder))
    except (OSError, AttributeError, ValueError):
        return
    with _bin_lock:
        if key in _bin_seen:
            _bin_seen[key][2] += byte_count


def _mb(byte_count):
    return "{:,} MB".format(-(-int(byte_count) // (1 << 20)))


def keeps_up_to(path):
    """The largest file, in bytes, the Recycle Bin of the volume `path` is on (where its links lead) keeps: its capacity
    (_bin_settings), 0 when it is set to delete at once. Raises OSError when Windows cannot say."""
    return _keeps(bin_mount(path))


def keeps_up_to_by_folder(folders):
    """{folder of `folders`: keeps_up_to of it, or None when Windows cannot say}, each volume's Bin asked once: the delete
    question's look at a selection's folders (a Select all of photo_index is about 2,600 folders on two drives). Asked afresh on
    every call: a Bin set smaller between the question and the start is seen by the start."""
    by_mount, found = {}, {}
    for folder in folders:
        try:
            mount = bin_mount(folder)
            key = paths.key(mount)
            if key not in by_mount:
                by_mount[key] = _keeps(mount)
            found[folder] = by_mount[key]
        except OSError:
            found[folder] = None
    return found


def bin_mount(path):
    """The volume whose Recycle Bin a file at `path` would go to (where its links lead). Raises OSError."""
    try:
        return _mount_point(_real(paths.stored(path)))
    except (AttributeError, ValueError) as e:
        raise OSError(str(e)) from None


def _keeps(mount):
    """keeps_up_to of the volume `mount`."""
    try:
        capacity, nuke = _bin_settings(mount)
    except (AttributeError, ValueError) as e:
        raise OSError(str(e)) from None
    return 0 if nuke else capacity


def would_keep(size, kept):
    """Would a Bin that keeps files of up to `kept` bytes (keeps_up_to) keep a file of `size`: never one set to delete at once
    (`kept` 0), an empty file not either. The one rule; store/selection_folders.larger_than is its SQL."""
    return kept > 0 and size <= kept


class NotKept(OSError):
    """A file the Recycle Bin of its drive would not keep (keeps_up_to) -- or, from a place with no Bin, this PC's Bin would not
    keep its copy (copies_not_kept) --, asked to be deleted without `for_good`: nothing was touched. The page names it and asks;
    confirmed, it is deleted for good. `full`: this PC's Bin is only full (BIN_FULL), so the page asks in those words."""

    def __init__(self, sentence, full=False):
        super().__init__(sentence)
        self.full = full


def not_kept(file_path, kept):
    """The sentence of NotKept for `file_path`, whose drive's Bin keeps files of up to `kept` bytes."""
    why = ("the Recycle Bin of its drive is set to delete files at once" if kept <= 0
           else "it is larger than the Recycle Bin of its drive keeps (%s)" % _mb(kept))
    return _not_kept_said(file_path, why)


def clip_not_kept(file_path, size):
    """The sentence of NotKept for the clip `file_path` of `size` bytes, over MOST_CLIP_BYTES (too_large_to_copy)."""
    return _not_kept_said(file_path, "it is a video of %s, larger than the %s TagPup copies to a Recycle Bin"
                          % (_mb(size), _mb(MOST_CLIP_BYTES)))


def _not_kept_said(file_path, why):
    name = os.path.basename(paths.stored(file_path))
    return "%s would be deleted for good, not moved to the Recycle Bin: %s. Nothing was deleted." % (name, why)


def _remove_for_good(source):
    """Remove `source`, confirmed for good: an OSError with a sentence when it cannot be (a player holding it open: who,
    lock_owners.explain; a share that refused), the file then still where it was."""
    try:
        os.remove(source)
    except OSError as e:
        raise OSError("It could not be deleted (%s): it is still where it was, and nothing was deleted."
                      % lock_owners.explain(e, source, e.strerror or str(e))) from None


#: What copies_not_kept says of this PC's Recycle Bin: full (Windows would make room by purging its oldest items for good), or
#: keeping none of the copies (set to delete at once, or smaller than one of them).
BIN_FULL, BIN_KEEPS_NONE = "full", "keeps none"


def copies_not_kept(byte_count, largest, root=None, fresh=False):
    """None when the Bin of the copies' volume will keep `byte_count` more of copies (the largest `largest`) and what it holds,
    with BIN_MARGIN of its capacity spare; else (BIN_FULL or BIN_KEEPS_NONE, the phrase of why). Raises OSError (AttributeError,
    ValueError) when Windows cannot say. `fresh`: ask Windows the Bin's size now (the question before a delete), else trust what
    was asked within BIN_FRESH and what was sent since."""
    root = root or mirror_root()
    mount = _volume_root(root)
    capacity, nuke = _bin_settings(mount)
    return _refusal(mount, capacity, nuke, _bin_used(mount, fresh), byte_count, largest)


def _refusal(mount, capacity, nuke, used, byte_count, largest):
    """copies_not_kept's answer of the Bin of `mount`, of `capacity` bytes holding `used`: the one rule of what a Bin keeps."""
    if nuke:
        return BIN_KEEPS_NONE, "this PC's Recycle Bin on %s deletes files at once (it is set not to keep them)" % mount
    if largest > capacity:
        return BIN_KEEPS_NONE, ("a file of %s is larger than this PC's Recycle Bin on %s (%s), which could not keep it"
                                % (_mb(largest), mount, _mb(capacity)))
    if used + byte_count > capacity * (1 - BIN_MARGIN):
        return BIN_FULL, ("this PC's Recycle Bin on %s is full: it holds %s of %s, and %s %s; Windows would make room by "
                          "deleting its oldest items for good"
                          % (mount, _mb(used), _mb(capacity), "the copy is" if byte_count == largest else "the copies are",
                             _mb(byte_count)))
    return None


def kept_in_turn(sizes, root=None):
    """[None, or why it is not kept -- BIN_FULL or BIN_KEEPS_NONE --, for each of `sizes`]: what the Bin of the volume of `root`
    (the copies' folder when None) does with files of these sizes sent to it one after another, as a bulk Delete's start sends
    them: each weighed alone (copies_not_kept of one file) with what the ones before it put in the Bin counted, so the Bin keeps
    each while it has room for it and not the others. The Bin's size as last asked (copies_not_kept, `fresh`, just before)
    and what was sent since. Raises OSError (AttributeError, ValueError) as copies_not_kept does."""
    root = root or mirror_root()
    mount = _volume_root(root)
    capacity, nuke = _bin_settings(mount)
    used = _bin_used(mount)
    found = []
    for size in sizes:
        refused = _refusal(mount, capacity, nuke, used, size, size)
        if refused is None:
            used += size
        found.append(refused[0] if refused else None)
    return found


def bin_volume(folder):
    """Which Recycle Bin a file of `folder` goes to -- or its copy, when `folder` is the copies' (mirror_root) --: the key of its
    volume, as copies_not_kept and note_binned weigh it. Raises OSError (AttributeError, ValueError) when Windows cannot say."""
    return paths.key(_volume_root(folder))


def cannot_tell(e):
    """The sentence when Windows could not say what this PC's Bin keeps (copies_not_kept raised `e`)."""
    return "Could not tell how much this PC's Recycle Bin can keep (%s). Nothing was deleted." % (getattr(e, "strerror", None) or e)


def room_for_copies(byte_count, largest, root=None, fresh=False):
    """None when the Bin of the copies' volume will keep them (copies_not_kept); else the sentence that refuses them."""
    try:
        refused = copies_not_kept(byte_count, largest, root, fresh)
    except (OSError, AttributeError, ValueError) as e:
        return cannot_tell(e)
    if refused is None:
        return None
    kind, why = refused
    advice = "Empty the Recycle Bin, or delete fewer photos. " if kind == BIN_FULL else ""
    return "%s%s. %sNothing was deleted." % (why[0].upper(), why[1:], advice)


def cloud_synced(folder):
    """The OneDrive folder `folder` is under (Known Folder Move puts Downloads there), or None."""
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        top = os.environ.get(name)
        if top and (paths.key(folder) + "\\").startswith(paths.key(top).rstrip("\\") + "\\"):
            return top
    return None


def cannot_make_copies(byte_count, root=None):
    """None when copies of `byte_count` can be made under the mirror folder; else the sentence: Downloads synced to OneDrive, or
    no room on its drive (#703, #706). Whether this PC's Bin keeps them is copies_not_kept's."""
    root = root or mirror_root()
    synced = cloud_synced(root)
    if synced:
        return ("The Downloads folder is under OneDrive (%s): a copy of a deleted photo would be synced to the cloud before it was "
                "recycled. Nothing was deleted." % synced)
    return room_for(byte_count, root)


def can_copy_here(byte_count, largest, root=None, fresh=False):
    """None when copies of `byte_count` (the largest `largest`) can be made under the mirror folder and kept by this PC's Recycle
    Bin; else the sentence: cannot_make_copies, or a Bin that would not keep them (room_for_copies)."""
    return cannot_make_copies(byte_count, root) or room_for_copies(byte_count, largest, root, fresh)


def too_long(target):
    """The sentence when the copy at `target` (or its `.partial`) would be MAX_PATH characters or more, else None (#704)."""
    longest = len(target) + len(".partial")
    if longest < MAX_PATH:
        return None
    return ("Its copy's path would be %d characters under %s, and the Recycle Bin takes none of %d or more: it was left where it "
            "is." % (len(target), os.path.dirname(target), MAX_PATH))


def _clear_partials(target):
    """Take away `.partial` copies of `target`'s name -- `name.jpg.partial`, `name (2).jpg.partial` -- that a crash left (#706)."""
    folder = os.path.dirname(target)
    stem, ext = os.path.splitext(os.path.basename(target))
    pattern = re.compile(r"^%s(?: \(\d+\))?%s\.partial$" % (re.escape(stem), re.escape(ext)), re.IGNORECASE)
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        if pattern.match(name):
            _take_away(os.path.join(folder, name))


def _hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _free_name(target):
    """`target`, or `name (2).jpg` and so on when a copy of that name is in the mirror already (an earlier one, restored),
    or in the TagPup bin's day folder. A link there is a name taken, whether or not what it points at is."""
    first, n = target, 1
    while os.path.lexists(target):
        n += 1
        target = names.numbered(first, n)
    return target


def _take_away(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _one_not_kept(size, folder, fresh):
    """copies_not_kept of one file of `size` into the Bin of the volume of `folder`. `fresh`: a Bin that looks full by the size
    remembered (up to BIN_FRESH old, and what was sent since) is asked of Windows again before that is acted on -- a delete of
    one file, whose refusal is the owner's question and whose OK deletes for good: the owner may have emptied the Bin since it
    was asked (one query, and only when it looks full). Not `fresh`: a bulk Delete's file, weighed by what its start asked
    (selection.deleted_for_good) and what the run has sent since, not one query a file."""
    with _bin_lock:
        asked = _bin_asked[0]
    refused = copies_not_kept(size, size, folder)
    with _bin_lock:
        just_asked = _bin_asked[0] != asked      # the reading that found it full was taken now: as fresh as one asked again
    if fresh and refused and refused[0] == BIN_FULL and not just_asked:
        refused = copies_not_kept(size, size, folder, fresh=True)
    return refused


def recycle_through_this_pc(file_path, root=None, for_good=False, fresh=True):
    """Delete `file_path`, in a place with no Recycle Bin, through this PC (the module's docstring): copy, check, the copy to this
    PC's Recycle Bin, then the original. Returns (where the copy was put -- so where Windows restores it --, None), or, when this
    PC's Bin would not keep the copy (copies_not_kept) and `for_good` (the owner was told and confirmed), (None, why it was deleted
    for good): it is then removed where it is, no copy made; unconfirmed, NotKept, nothing touched (`fresh`: _one_not_kept's).
    Raises ValueError for a
    path that is no photo or clip file (problem) and OSError, with a sentence, for any step that failed: the original is then left where it
    is (and, when only its own delete failed, is there twice: the error says so)."""
    why, long = _judged(file_path)
    if why:
        raise ValueError(why)
    source = paths.stored(file_path)
    root = root or mirror_root()
    size = os.path.getsize(source)
    refused = cannot_make_copies(size, root)
    if refused:
        raise OSError(refused)
    try:
        not_kept_here = _one_not_kept(size, root, fresh)
    except (OSError, AttributeError, ValueError) as e:
        raise OSError(cannot_tell(e)) from None
    if not_kept_here:
        kind, why = not_kept_here
        if not for_good:
            raise NotKept(_not_kept_said(source, why), full=kind == BIN_FULL)
        _remove_for_good(source)
        return None, BIN_FULL_WHY if kind == BIN_FULL else COPY_NOT_KEPT
    _clear_partials(mirror_of(source, root))
    target = _free_name(mirror_of(source, root))
    long = too_long(target)
    if long:
        raise OSError(long)
    partial = target + ".partial"
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if no_bin_reason(target):
            raise OSError("%s has no Recycle Bin either" % os.path.dirname(target))
        shutil.copy2(source, partial)
        if os.path.getsize(partial) != size or _hash(partial) != _hash(source):
            raise OSError("the copy did not match the file")
        os.replace(partial, target)
    except OSError as e:
        why = lock_owners.explain(e, getattr(e, "filename", None) or source, e.strerror or str(e))
        _take_away(partial)
        _take_away(target)
        raise OSError("Could not copy it to this PC to recycle it there (%s): the original was left where it is."
                      % why) from None
    held = None
    try:
        moved = send_to_recycle_bin(target)
    except OSError as e:
        moved, held = False, lock_owners.explain(e, target, e.strerror or str(e))   # asked before the copy is taken away
    except Exception:
        moved = False
    if not moved:
        _take_away(target)
        raise OSError("This PC's Recycle Bin would not take the copy%s: the original was left where it is."
                      % (" (%s)" % held if held else ""))
    note_binned(root, size)
    try:
        os.remove(source)
    except OSError as e:
        raise OSError("A copy is in this PC's Recycle Bin, but the original could not be deleted (%s): it is still where it was, so "
                      "the file is there twice." % lock_owners.explain(e, source, e.strerror or str(e))) from None
    return target, None


# ---- The TagPup bin: a delete off Windows (docs/plans/linux-install.md, "The TagPup bin") -------------------------------

#: Is a delete a rename into the TagPup bin (off Windows), not a send to the Recycle Bin? One switch, read at each delete.
KEPT = os.name != "nt"


class Keeping(NamedTuple):
    """What a library's delete is kept by: its root folders (native), and its settings deleted.keep_days and
    deleted.cap_percent (tagpup.services.settings); `others`, the root folders of the home's other libraries
    (tagpup.services.photos.kept_roots), whose nested roots' mounts are never this library's tops (_tops). None where a
    delete has no library (a Just-look file): asked."""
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
#: A kept folder or day folder that is a link, not a folder, or not TagPup's own: the delete is refused, nothing moved.
NOT_OURS = ("%s is not TagPup's own folder (a folder, not a link, owned by TagPup's user and open to no one else): "
            "nothing was deleted. Move it away by hand, and TagPup makes its own.")

#: Linux's table of this process's mounts: the one source of the tops a kept folder is at (_mounts_under).
MOUNT_TABLE = "/proc/self/mountinfo"

_used_lock = threading.Lock()
_used = {}   # {paths.key of a kept folder: its bytes, summed once a process (deleted_bytes) and counted on since}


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


def _own_folder(folder, device):
    """Make `folder` (0700) unless it is there, and answer only once it is ours (_ours) on `device`: else OSError NOT_OURS."""
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    st = os.lstat(folder)
    if not _ours(st) or st.st_dev != device:
        raise OSError(NOT_OURS % folder)


def _mounts_under(root):
    """The mount points under `root` (MOUNT_TABLE, its fifth field with its octal escapes): each the top of a filesystem
    of its own, a child dataset or a bind mount. The table names where a folder really is, so a root reached through a
    link is compared by where it leads (os.path.realpath), and each point is spelled under `root` as given, as a delete
    spells its kept folder. [] where there is no such table (Windows)."""
    try:
        with open(MOUNT_TABLE, encoding="utf-8") as table:
            lines = table.read().splitlines()
    except OSError:
        return []
    real, found = os.path.realpath(root), set()
    for line in lines:
        parts = line.split(" ")
        if len(parts) > 4:
            point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parts[4])
            if paths.is_under(point, real):
                found.add(paths.stored(os.path.join(root, os.path.relpath(point, real))))
    return sorted(found)


def _tops(root, others=()):
    """The tops of `root`: the root itself, and each mount point under it (_mounts_under) but one at or under another
    library's root nested in it (`others`: a child dataset the inner library is rooted at, say), which is that
    library's top, its kept folder kept by that library's days. The one rule of a root's tops, read by a delete
    (_top_of) and by the daily job and the storage view (deleted_folders). A delete of this library's photo below such a
    mount is kept at a top above it, a rename the system refuses across the mount (EXDEV), so it is asked
    (names.MoveRefused)."""
    nested = [other for other in others if paths.is_under(other, root)]
    return [paths.stored(root)] + [point for point in _mounts_under(root) if not any(
        paths.key(point) == paths.key(other) or paths.is_under(point, other) for other in nested)]


def _top_of(folder, root, others=()):
    """The top a photo in `folder` is kept at: the deepest of `root`'s tops (_tops) holding `folder` -- the very tops
    deleted_folders looks at, so what a delete keeps the daily job expires and the storage view counts. A rename that
    would still cross a filesystem the table names no mount of (a btrfs subvolume) is refused EXDEV by the system, and
    asked (names.MoveRefused)."""
    return max((top for top in _tops(root, others) if paths.key(top) == paths.key(folder) or paths.is_under(folder, top)),
               key=len)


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


def _summed(folder, device):
    """The bytes of the files under `folder`, by listings (shares.listing), each entry's own lstat: no link followed, no
    other filesystem walked into. Raises OSError for a listing that failed or did not answer."""
    total, pending = 0, [folder]
    while pending:
        listed = shares.listing(pending.pop())
        if listed is shares.UNANSWERED:
            raise OSError("its disk did not answer")
        for entry in listed:
            st = _lstat(entry)
            if _plain_folder(st):
                if st.st_dev == device:
                    pending.append(entry.path)
            elif stat.S_ISREG(st.st_mode):
                total += st.st_size
    return total


def deleted_bytes(folder, device):
    """The bytes the kept folder `folder` holds: summed once a process (_summed) and counted on by what this process
    keeps and expires since. Only the server deletes a photo, so the count can only be high, which only asks sooner."""
    key = paths.key(folder)
    with _used_lock:
        if key in _used:
            return _used[key]
    try:
        total = _summed(folder, device)
    except FileNotFoundError:
        total = 0
    with _used_lock:
        return _used.setdefault(key, total)


def _counted(folder, change):
    key = paths.key(folder)
    with _used_lock:
        if key in _used:
            _used[key] = max(0, _used[key] + change)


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


def _remove_tree(folder, device):
    """Remove `folder` and all below it, bottom up, by listings: a link or junction is removed itself, never followed; a
    folder on another filesystem is left (and so is `folder`). (files removed, their bytes, entries left)."""
    files = size = left = 0
    listed = shares.listing(folder)
    if listed is shares.UNANSWERED:
        raise OSError("its disk did not answer")
    for entry in listed:
        st = _lstat(entry)
        if _plain_folder(st):
            if st.st_dev != device:
                left += 1
                continue
            more = _remove_tree(entry.path, device)
            files, size, left = files + more[0], size + more[1], left + more[2]
        elif stat.S_ISDIR(st.st_mode):
            os.rmdir(entry.path)          # a junction: the link goes, what it points at stays
        else:
            os.unlink(entry.path)         # a file, or a link (never what it points at)
            files += 1
            size += st.st_size if stat.S_ISREG(st.st_mode) else 0
    if not left:
        os.rmdir(folder)
    return files, size, left


def _expire_kept(kept, keep_days, now):
    """Remove for good each day folder directly in `kept` (a Kept) past `keep_days`: its name a day (DAY_FORMAT) whose
    end is `keep_days` days before `now` or more, AND its own modified time as old; a plain folder of TagPup's own
    (_ours, lstat) on the kept folder's filesystem. Anything else in it is left. (days, files, bytes, left)."""
    cutoff = now - keep_days * _DAY_SECONDS
    days = files = size = left = 0
    listed = shares.listing(kept.folder)
    if listed is shares.UNANSWERED:
        raise OSError("its disk did not answer")
    for entry in listed:
        day = _day_of(entry.name)
        if day is None or day + _DAY_SECONDS > cutoff:
            continue
        st = _lstat(entry)
        if not _ours(st) or st.st_dev != kept.device or st.st_mtime > cutoff:
            continue
        removed = _remove_tree(entry.path, kept.device)
        days += not removed[2]
        files, size, left = files + removed[0], size + removed[1], left + removed[2]
    _counted(kept.folder, -size)
    return days, files, size, left


def expire(keeping, now=None):
    """Remove for good what the kept folders of `keeping`'s roots hold past its keep_days (_expire_kept): the daily job's
    and each delete's. A root that does not answer, or a kept folder that cannot be listed, is skipped and counted in
    `away`, never taken as empty. The caller holds the lock of changes of photo files (file_changes.exclusively). Expired."""
    now = time.time() if now is None else now
    found, away = deleted_folders(keeping.roots, keeping.others)
    days = files = size = left = 0
    missed = len(away)
    for kept in found:
        try:
            counts = _expire_kept(kept, keeping.keep_days, now)
        except OSError:
            missed += 1
            continue
        days, files, size, left = days + counts[0], files + counts[1], size + counts[2], left + counts[3]
    return Expired(days, files, size, left, missed)


def _kept_not_kept(source, why):
    return "%s would be deleted for good, not kept in TagPup's bin: %s. Nothing was deleted." % (
        os.path.basename(source), why)


def _delete_kept(source, size, for_good, keeping):
    """Delete the file `source` of `size` bytes into the TagPup bin: renamed (names.move, never a copy) to
    <top>/DELETED_FOLDER/<UTC day>/<its path below the top>, the top the highest folder of its root on its own
    filesystem (_top_of), a second of one name on one day numbered as _free_name numbers (names.numbered), and one
    found there under a name already (a delete killed between the move's link and its unlink) finished by
    names.finish_move, so the settle's second send keeps it once. First what is past the age there goes
    (_expire_kept). Asked, NotKept, nothing touched -- and with `for_good` removed where it is -- when it is under none of
    `keeping`'s roots (or there is no `keeping`), when it is larger than the cap (deleted.cap_percent of its disk), when the
    kept folder's bytes with it would pass the cap, and when its volume will not move it (names.MoveRefused). A kept or
    day folder that is a link or not TagPup's own refuses it (NOT_OURS)."""
    def for_good_or_asked(why, full=False):
        if not for_good:
            raise NotKept(_kept_not_kept(source, why), full=full)
        _remove_for_good(source)
        return {"through_this_pc": False, "reason": None, "copy": None, "for_good": True, "why_for_good": why}

    rooted = [paths.stored(root) for root in (keeping.roots if keeping else ()) if paths.is_under(source, root)]
    if not rooted:
        return for_good_or_asked(UNDER_NO_ROOT_WHY)
    root = max(rooted, key=len)
    top = _top_of(os.path.dirname(source), root, keeping.others)
    device = _device(top)
    kept = Kept(os.path.join(top, paths.DELETED_FOLDER), root, device)
    now = time.time()
    if os.path.lexists(kept.folder):
        if not _ours(os.lstat(kept.folder)):
            raise OSError(NOT_OURS % kept.folder)
        _expire_kept(kept, keeping.keep_days, now)
    cap = shutil.disk_usage(top).total * keeping.cap_percent // 100
    if size > cap:
        return for_good_or_asked(LARGER_THAN_CAP_WHY % (keeping.cap_percent, _mb(cap)))
    if deleted_bytes(kept.folder, device) + size > cap:
        return for_good_or_asked(OVER_CAP_WHY % (keeping.cap_percent, _mb(cap)), full=True)
    _own_folder(kept.folder, device)
    day = os.path.join(kept.folder, time.strftime(DAY_FORMAT, time.gmtime(now)))
    _own_folder(day, device)
    wanted = os.path.join(day, os.path.relpath(source, top))
    os.makedirs(os.path.dirname(wanted), 0o700, exist_ok=True)
    part = os.path.dirname(wanted)
    while paths.key(part) != paths.key(day):    # a link planted in the day folder is never moved through
        st = os.lstat(part)
        if not _plain_folder(st) or st.st_dev != device:
            raise OSError(NOT_OURS % part)
        part = os.path.dirname(part)
    n = 1
    while True:
        target = names.numbered(wanted, n)
        if os.path.lexists(target):            # a name taken, a link at it too (_free_name's rule) ...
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
            return for_good_or_asked(NOT_MOVED_WHY % refusal.strerror)
        except OSError as e:
            raise OSError("It could not be moved into TagPup's bin (%s): it is still where it was, and nothing was "
                          "deleted." % lock_owners.explain(e, source, e.strerror or str(e))) from None
    _counted(kept.folder, size)
    return {"through_this_pc": False, "reason": None, "copy": None, "for_good": False, "why_for_good": None}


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


def delete_file(file_path, for_good=False, fresh=True, keeping=None):
    """Delete a photo or clip FILE the one way every delete of one takes (#694): to its own Recycle Bin, or -- where its place has none
    -- through this PC (recycle_through_this_pc). {"through_this_pc": bool, "reason": why its place has no Bin or None, "copy":
    where the copy was put, or None, "for_good": bool, "why_for_good": the phrase of why it was deleted for good, or None}.
    Raises ValueError (problem) or OSError with a sentence; the original is then still there. Deleted for good only with
    `for_good` (the owner was told and confirmed), else NotKept, nothing touched: a clip over MOST_CLIP_BYTES on any drive
    (too_large_to_copy: removed where it is, no copy made, no Bin asked), and a file its own drive's Bin would not keep
    (keeps_up_to). The file is under delete (being_deleted) until this returns or raises: the panel's delete and each of a bulk
    Delete's alike. `fresh`: a Bin that looks full is asked again first (_one_not_kept); a bulk Delete's file says False.
    Off Windows (KEPT) it is renamed into the TagPup bin instead, by `keeping` (a Keeping: the library's roots and its
    two settings; None asks): _delete_kept."""
    with _deleting(file_path):
        return _delete_file(file_path, for_good, fresh, keeping)


#: Why a file was deleted for good, as the reply says it after "Deleted for good, as you confirmed: ".
BIN_WOULD_NOT_KEEP = "the Recycle Bin of its drive would not keep it"
CLIP_NOT_COPIED = "a video this large is not copied to a Recycle Bin"
OWN_BIN_FULL_WHY = "the Recycle Bin of its drive is full"
BIN_FULL_WHY = ("this PC's Recycle Bin, which keeps the copies of files from places with no Recycle Bin, is full")
COPY_NOT_KEPT = ("this PC's Recycle Bin, which keeps the copies of files from places with no Recycle Bin, would not keep its copy")


def _delete_file(file_path, for_good, fresh, keeping):
    why, long = _judged(file_path)
    if why:
        raise ValueError(why)
    source = paths.stored(file_path)
    if KEPT:
        try:
            size = os.lstat(source).st_size
        except OSError as e:
            raise OSError("Could not look at the file (%s). Nothing was deleted." % (e.strerror or e)) from None
        return _delete_kept(source, size, for_good, keeping)
    if images.is_clip(long):
        # A clip over MOST_CLIP_BYTES is weighed before its place: on a share it would be a copy of gigabytes through this PC.
        try:
            size = os.path.getsize(source)
        except OSError as e:
            raise OSError("Could not tell how large the video is (%s). Nothing was deleted." % (e.strerror or e)) from None
        if too_large_to_copy(long, size):
            if not for_good:
                raise NotKept(clip_not_kept(source, size))
            _remove_for_good(source)
            return {"through_this_pc": False, "reason": None, "copy": None, "for_good": True, "why_for_good": CLIP_NOT_COPIED}
    reason = no_bin_reason(file_path)
    if reason:
        copy, why_for_good = recycle_through_this_pc(file_path, for_good=for_good, fresh=fresh)
        return {"through_this_pc": copy is not None, "reason": reason, "copy": copy, "for_good": copy is None,
                "why_for_good": why_for_good}
    try:
        size, kept = os.path.getsize(source), keeps_up_to(source)
    except OSError as e:
        raise OSError("Could not tell whether the Recycle Bin of its drive can keep it (%s). Nothing was deleted."
                      % (e.strerror or e)) from None
    if not would_keep(size, kept):
        if not for_good:
            raise NotKept(not_kept(source, kept))
        _remove_for_good(source)
        return {"through_this_pc": False, "reason": None, "copy": None, "for_good": True, "why_for_good": BIN_WOULD_NOT_KEEP}
    try:
        refused = _one_not_kept(size, os.path.dirname(source), fresh)
    except (OSError, AttributeError, ValueError) as e:
        raise OSError(cannot_tell(e)) from None
    if refused and refused[0] == BIN_FULL:
        # Its own drive's Bin keeps the file but is nearly full: Windows would purge its oldest items for good to take it. Asked, as
        # a share's file is when this PC's Bin is full (owner, 2026-11-12): never sent to the Bin unweighed.
        if not for_good:
            raise NotKept(_not_kept_said(source, refused[1]), full=True)
        _remove_for_good(source)
        return {"through_this_pc": False, "reason": None, "copy": None, "for_good": True, "why_for_good": OWN_BIN_FULL_WHY}
    try:
        moved = send_to_recycle_bin(file_path)
    except OSError as e:     # another program holds it open (send_to_recycle_bin): who, when this PC can tell
        raise OSError("Failed to move file to Recycle Bin (%s)" % lock_owners.explain(e, source, e.strerror or str(e))) from None
    if not moved:
        raise OSError("Failed to move file to Recycle Bin")
    note_binned(os.path.dirname(source), size)
    return {"through_this_pc": False, "reason": None, "copy": None, "for_good": False, "why_for_good": None}


def goes_to_bin(file_path):
    """Can a file at `file_path` be restored from the Recycle Bin after it is sent there? Only one on a
    fixed local disk with a real volume (no_bin_reason)."""
    return no_bin_reason(file_path) is None


def send_to_recycle_bin(file_path):
    """Move the photo or clip file to the Recycle Bin; False when Windows would not. Raises ValueError,
    moving nothing, for anything `problem` names, and the OSError of a sharing or lock violation (lock_owners.SHARING:
    another program holds it open) for its caller to say who. A file for which `no_bin_reason` names a reason is
    deleted permanently, and Windows says it succeeded."""
    from ctypes import wintypes

    # SHFileOperationW wants native separators, which is what stored() gives.
    why = problem(file_path)
    if why:
        raise ValueError(why)
    file_path = paths.stored(file_path)

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.WORD),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_ALLOWUNDO = 0x0040
    FOF_NOCONFIRMATION = 0x0010
    FOF_NOERRORUI = 0x0400
    FOF_SILENT = 0x0004

    pFrom = file_path + "\0\0"

    fileop = SHFILEOPSTRUCTW()
    fileop.hwnd = None
    fileop.wFunc = FO_DELETE
    fileop.pFrom = pFrom
    fileop.pTo = None
    fileop.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT
    fileop.fAnyOperationsAborted = False
    fileop.hNameMappings = None
    fileop.lpszProgressTitle = None

    SHFileOperationW = ctypes.windll.shell32.SHFileOperationW
    SHFileOperationW.argtypes = [ctypes.POINTER(SHFILEOPSTRUCTW)]
    SHFileOperationW.restype = ctypes.c_int

    res = SHFileOperationW(ctypes.byref(fileop))
    if res in lock_owners.SHARING:
        raise ctypes.WinError(res)
    return res == 0 and not fileop.fAnyOperationsAborted
