"""The mount table: the mounts this process sees, read from Linux's own table of them, the one reader of it.

A root can span more than one filesystem on a Linux server (a NAS's child dataset for each year, or a second bind mount
of a container under the first). What is mounted where, and which folder of which filesystem each mount shows, is read
here alone, and which mounts are under a folder is `under`'s one answer. Two ask it: tagpup.files.shares, which spells
the mounts under a root under the root as given (a root reached through a link by where it leads), for a sync, which
confirms each before it removes a row under it, and for tagpup.files.recycle_bin, whose kept folder is at the top of
each filesystem a root spans; and the host's judge of its volumes (tagpup.deploy.account, through `spanning`, one of the
host's files, which cannot ask shares), which refuses a home or an installed folder any filesystem of which is not the
server's own disk's: a second volume at <home>/data, where the libraries are, is judged as the home is.

Windows has no such table: MOUNT_TABLE is not there, and `read` answers no mount.
"""
import collections
import re

from tagpup.core import paths

#: Where Linux lists the mounts this process sees (proc(5), mountinfo).
MOUNT_TABLE = "/proc/self/mountinfo"

#: A line of the mount table: the folder it is mounted on, its filesystem's kind, the filesystem (its device, "major:minor")
#: and the folder of that filesystem it shows there (its root: "/" for a whole filesystem, a folder of it for a bind).
Mount = collections.namedtuple("Mount", "point kind device source")

#: The kinds of filesystem that are a network's or a program's (FUSE), not a disk of this machine's: a look at one is not
#: bounded as a share's is on Windows (remote).
REMOTE_KINDS = frozenset({"nfs", "nfs4", "cifs", "smb3", "9p", "fuse"})
#: The kinds of filesystem that are a disk of this machine's, where SQLite's write-ahead log and its locks are safe: the
#: one list a home or an installed folder, and each mount under either, is allowed on (tagpup.deploy.account), any
#: other kind refused, named anywhere or not (fuseblk, virtiofs, ceph, vboxsf, drvfs). An allow-list, as REMOTE_KINDS is
#: not: it bounds a look, where a kind not named is looked at unbounded, no worse than a disk.
LOCAL_KINDS = frozenset({"ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "f2fs", "bcachefs", "overlay", "tmpfs"})

_ESCAPED = re.compile(r"\\([0-7]{3})")


def _unescaped(field):
    """A folder as mountinfo spells it: a space, tab, newline or backslash in it written as an octal escape."""
    return _ESCAPED.sub(lambda found: chr(int(found.group(1), 8)), field)


def read():
    """[Mount] of every mount this process sees, in the table's order (a later mount at one point is over the earlier);
    [] where there is no table (Windows). Raises the OSError of a read that fails otherwise: no mount is taken as there,
    nor as absent, from a table not read."""
    try:
        with open(MOUNT_TABLE, encoding="utf-8", errors="surrogateescape") as table:
            lines = table.read().splitlines()
    except FileNotFoundError:
        return []
    mounts = []
    for line in lines:
        fields = line.split(" ")
        # "36 35 98:0 /mnt1 /mnt/parent rw,noatime master:1 - ext3 /dev/root rw": the device third, the folder of it
        # shown fourth, the point fifth, the kind after "-".
        mounts.append(Mount(_unescaped(fields[4]), fields[fields.index("-", 6) + 1], fields[2], _unescaped(fields[3])))
    return mounts


def remote(kind):
    """Is a filesystem of `kind` a network's or a program's (REMOTE_KINDS, and every "fuse.<program>")?"""
    return kind in REMOTE_KINDS or kind.startswith("fuse.")


def under(folder, table):
    """[Mount] of `table` (read) mounted under `folder`, a folder where it really is (os.path.realpath), as the table
    names it: one a point, the later of two at one point (the one seen there), in the table's order."""
    found = {}
    for mount in table:
        if paths.is_under(mount.point, folder):
            found[paths.key(mount.point)] = mount
    return list(found.values())


def spanning(folder):
    """(the Mount `folder` is on (on), [each Mount under it] (under)): the filesystems a folder where it really is
    spans, by one read of the table (read, whose OSError it raises); (None, []) where there is no table (Windows)."""
    table = read()
    return on(folder, table), under(folder, table)


def on(folder, table):
    """The Mount of `table` (read) `folder` is on: the deepest at or above it, the later of two at one point; None when
    the table names none (Windows)."""
    found = None
    for mount in table:
        if (paths.same(mount.point, folder) or paths.is_under(folder, mount.point)) and (
                found is None or len(paths.key(mount.point)) >= len(paths.key(found.point))):
            found = mount
    return found
