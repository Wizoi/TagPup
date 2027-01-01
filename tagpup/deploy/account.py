"""The one judge of the account TagPup's host, and each install it runs, may run as (docs/plans/linux-install.md, J1):
an arm a platform, each on facts the judge reads itself, in-process, never from the arguments or the environment. The
host asks it before it opens anything in the installed folder or starts a program (host.bootstrap), and so does an
install (tagpup.deploy.install.refusal). One of the host's files (host.HOST_FILES): the standard library alone.

- Windows (`refusal`, on the token's facts `token_facts` asks: its user SID, and whether Administrators is enabled in
  it): an allow-list, only the service's virtual account the XML names, or, in a tools folder marked -NoService, an
  account of this machine or a domain with Administrators not enabled (the host's doc says why each other is refused).
- POSIX (`posix_refusal`, on `posix_facts`): TagPup's own user in its container, in the photos group the owner makes
  once, never root (owner, Q13: "A"): an effective uid not 0; the real, effective and saved uids one; no uid, gid or
  group 0; no new privileges to gain (PR_GET_NO_NEW_PRIVS 1); no capability, effective or in the bounding set (CapEff
  and CapBnd 0), and a seccomp filter (Seccomp 2), both read from /proc/self/status; the installed folder and the home
  owned by its effective uid, writable by neither its group nor others (either could replace TagPup's code, or a
  library), and on a filesystem of the server's own disk (tagpup.core.mounts.LOCAL_KINDS, an allow-list), never a
  network's or a program's (FUSE: SQLite's write-ahead log is not safe there; tagpup.core.mounts, the mount table's one
  reader, says which kind each is), and so
  is each mount under either (a second volume at <home>/data, where the libraries are, is judged as the home); and
  a network namespace of its own, never the server's (`network_mode: host`: every program of the server would reach
  the local door, which asks no sign-in), told by a network card among its interfaces (one with a `device` link in
  SYS_NET: a container's own are virtual, a veth's end, a tun, loopback) or a name only a server's own namespace holds
  (HOST_INTERFACES, a runtime's bridges and veths).
  A fact that cannot be read (/proc not mounted, a folder not there, no folder judged) refuses, never allows; each
  reason names the compose file's line, or the volume's fix, that puts it right.
"""
import ctypes
import os
import stat
import sys
from collections import namedtuple
from ctypes import wintypes

from tagpup.core import mounts

#: Which arm judges this process.
WINDOWS = sys.platform == "win32"
#: The accounts the host never runs as, each refused by its name: LocalSystem (a service given no account), and
#: LocalService and NetworkService, which hold SeImpersonate.
REFUSED_ACCOUNTS = {"S-1-5-18": "the system account (LocalSystem)", "S-1-5-19": "LocalService",
                    "S-1-5-20": "NetworkService"}
#: How the SID of a service's virtual account (NT SERVICE\<name>) begins, and an account's of this machine or a domain.
VIRTUAL_ACCOUNT, AN_ACCOUNT = "S-1-5-80-", "S-1-5-21-"
#: WinBuiltinAdministratorsSid (S-1-5-32-544) as CreateWellKnownSid takes it, TOKEN_QUERY, and TokenUser.
_ADMINISTRATORS, _TOKEN_QUERY, _TOKEN_USER = 26, 0x0008, 1


def token_facts():
    """(the user SID of this process's token, whether Administrators is enabled in it), asked of Windows in-process:
    no program started, nothing opened but the process's own token. OSError when Windows does not answer."""
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    advapi32.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    advapi32.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD))
    advapi32.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR))
    advapi32.CreateWellKnownSid.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.POINTER(wintypes.DWORD))
    advapi32.CheckTokenMembership.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL))
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD()
        advapi32.GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(size))
        user = ctypes.create_string_buffer(size.value)   # TOKEN_USER: its SID's address first
        text = wintypes.LPWSTR()
        if not (advapi32.GetTokenInformation(token, _TOKEN_USER, user, size, ctypes.byref(size))
                and advapi32.ConvertSidToStringSidW(ctypes.c_void_p.from_buffer(user).value, ctypes.byref(text))):
            raise ctypes.WinError(ctypes.get_last_error())
        sid = text.value
        kernel32.LocalFree(text)
    finally:
        kernel32.CloseHandle(token)
    administrators, size, member = ctypes.create_string_buffer(68), wintypes.DWORD(68), wintypes.BOOL()
    if not (advapi32.CreateWellKnownSid(_ADMINISTRATORS, None, administrators, ctypes.byref(size))
            and advapi32.CheckTokenMembership(None, administrators, ctypes.byref(member))):
        raise ctypes.WinError(ctypes.get_last_error())
    return sid, bool(member.value)


def refusal(user, administrator, service, marked):
    """Why the host does not run with a token whose user SID is `user`, Administrators enabled in it or not
    (`administrator`); None when it may. An allow-list, the one judge of the account the host runs as: only as
    `service`, the SID of the service's virtual account the XML names; or, the tools folder `marked` -NoService (a
    desktop rehearsal), as an account of this machine or a domain with Administrators not enabled."""
    if user in REFUSED_ACCOUNTS:
        who = REFUSED_ACCOUNTS[user]
    elif administrator:
        who = "an administrator, elevated (%s)" % user
    elif service and service.startswith(VIRTUAL_ACCOUNT) and user == service:
        return None
    elif marked and user.startswith(AN_ACCOUNT):
        return None
    else:
        who = "the account %s" % user
    return ("TagPup's host was started as %s, and runs only as the service's own account (%s)%s: nothing was started"
            % (who, service or "the XML names none: --service-sid",
               ", or, this tools folder being a -NoService install's, from a window that is not elevated" if marked
               else ""))


#: prctl's option asking whether this process may gain no new privileges (linux/prctl.h), and Seccomp's filter mode.
PR_GET_NO_NEW_PRIVS, SECCOMP_FILTER = 39, 2
#: Where the POSIX arm reads this process's capabilities and seccomp mode, its network namespace's interfaces, and
#: which of them is a network card (sysfs, mounted in a container for its own namespace: a folder for each interface).
PROC_STATUS, NET_DEV, SYS_NET = "/proc/self/status", "/proc/self/net/dev", "/sys/class/net"
#: How the interfaces only a server's own network namespace holds begin, never a container's own: a container
#: runtime's bridges (docker0, br-<id>, podman0, cni-podman0) and the server's end of each container's veth pair (a
#: container's own end is its eth0).
HOST_INTERFACES = ("docker", "br-", "veth", "podman", "cni")
#: The write bits of a folder's group and others.
GROUP_OR_OTHER_WRITE = stat.S_IWGRP | stat.S_IWOTH
#: A folder judged: its path, the uid owning it, its permission bits and the kind of filesystem it is on (mounts.Mount's
#: `kind`); the owner and mode None when it cannot be looked at, the kind when the mount table cannot be read.
Folder = namedtuple("Folder", "path owner mode kind")
#: What the POSIX arm is given, each read by `posix_facts` itself: the (real, effective, saved) uids and gids, the
#: supplementary groups, PR_GET_NO_NEW_PRIVS, CapEff, CapBnd and Seccomp of PROC_STATUS, a Folder for each folder
#: judged, the names of the interfaces NET_DEV lists, and those of them that are a network card (`_cards`). A fact not
#: read is None, which `posix_refusal` refuses.
PosixFacts = namedtuple("PosixFacts", "uids gids groups no_new_privs cap_eff cap_bnd seccomp owners interfaces cards")


def posix_facts(folders=()):
    """This process's PosixFacts, read here (never given by the arguments or the environment), a Folder of each of
    `folders` among them: the installed folder and the home."""
    status, interfaces = _status(), _interfaces()
    return PosixFacts(os.getresuid(), os.getresgid(), tuple(os.getgroups()), _no_new_privs(),
                      _number(status, "CapEff", 16), _number(status, "CapBnd", 16), _number(status, "Seccomp", 10),
                      tuple(judged for folder in folders for judged in _folders(folder)), interfaces,
                      _cards(interfaces))


def _status():
    """PROC_STATUS as {its key: its value}; {} when it cannot be read, each fact of it then None."""
    try:
        with open(PROC_STATUS, encoding="ascii", errors="replace") as handle:
            return dict(line.split(":", 1) for line in handle.read().splitlines() if ":" in line)
    except OSError:
        return {}


def _number(status, key, base):
    """The number `status` gives `key` in `base`, or None when it gives none."""
    try:
        return int(status[key].strip(), base)
    except (KeyError, ValueError):
        return None


def _no_new_privs():
    """prctl(PR_GET_NO_NEW_PRIVS): 1 or 0, or None when it cannot be asked or does not answer one of them."""
    try:
        answer = ctypes.CDLL(None, use_errno=True).prctl(PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0)
    except (OSError, AttributeError):
        return None
    return answer if answer in (0, 1) else None


def _folders(folder):
    """The Folder of `folder`, then one of each mount under it (mounts.spanning), each its kind from the mount table: a
    kind None when the table cannot be read (the folder's alone then: no mount under it is known)."""
    try:
        found = os.stat(folder)   # unbounded: the installed folder or the home, a volume of the container
    except OSError:
        return (Folder(folder, None, None, None),)
    try:
        on, under = mounts.spanning(os.path.realpath(folder))
    except OSError:   # the kind then unread, which refuses
        on, under = None, []
    return (Folder(folder, found.st_uid, stat.S_IMODE(found.st_mode), on.kind if on is not None else None),
            ) + tuple(_mount(mount) for mount in under)


def _mount(mount):
    """The Folder of a mount under a folder judged (mounts.Mount), at its point."""
    try:
        found = os.stat(mount.point)   # unbounded: a volume's mount under the home, as the home
    except OSError:
        return Folder(mount.point, None, None, mount.kind)
    return Folder(mount.point, found.st_uid, stat.S_IMODE(found.st_mode), mount.kind)


def _interfaces():
    """The names of the interfaces of this process's network namespace (NET_DEV, after its two lines of headings), or
    None when it cannot be read."""
    try:
        with open(NET_DEV, encoding="ascii", errors="replace") as handle:
            lines = handle.read().splitlines()[2:]
    except OSError:
        return None
    return tuple(line.split(":", 1)[0].strip() for line in lines if ":" in line)


def _cards(interfaces):
    """The names of `interfaces` that are a machine's network card, each with a `device` link in its SYS_NET folder (a
    NIC of the server's own namespace, a VM's virtio card: a container's own interfaces are virtual and have none), or
    None when it cannot be told: the interfaces not read, or one SYS_NET has no folder of (no sysfs, or one of
    another namespace)."""
    if interfaces is None:
        return None
    cards = []
    for name in interfaces:
        folder = os.path.join(SYS_NET, name)
        if not os.path.isdir(folder):   # unbounded: sysfs, the kernel's, never a photo
            return None
        if os.path.lexists(os.path.join(folder, "device")):   # unbounded: sysfs, the kernel's
            cards.append(name)
    return tuple(cards)


def _unread(what):
    return "%s could not be read, and TagPup does not run where it cannot see its own privileges" % what


def posix_refusal(facts):
    """Why TagPup does not run with the PosixFacts `facts`, or None when it may (the module's doc): a sentence naming
    the account and, for each reason, the fix."""
    real, effective, saved = facts.uids
    reasons = []
    if effective == 0:
        reasons.append("it is root: the compose file's `user:` names TagPup's own uid and gid, never 0 (568:568 by "
                       "default)")
    elif 0 in facts.uids or 0 in facts.gids or 0 in facts.groups:
        reasons.append("it holds a uid, gid or group 0, root's: the compose file's `user:` and `group_add` name no 0")
    if not real == effective == saved:
        reasons.append("its real, effective and saved uids differ (%d, %d, %d): it is started as its own user, never "
                       "through a set-uid program" % facts.uids)
    if facts.no_new_privs is None:
        reasons.append(_unread("whether it may gain new privileges (PR_GET_NO_NEW_PRIVS)"))
    elif facts.no_new_privs != 1:
        reasons.append("it may gain new privileges: the compose file's `security_opt: [no-new-privileges:true]`")
    if facts.cap_eff is None or facts.cap_bnd is None:
        reasons.append(_unread("its capabilities (CapEff and CapBnd of %s)" % PROC_STATUS))
    elif facts.cap_eff or facts.cap_bnd:
        reasons.append("it holds capabilities (CapEff %x, CapBnd %x): the compose file's `cap_drop: [ALL]`, and no "
                       "`cap_add`" % (facts.cap_eff, facts.cap_bnd))
    if facts.seccomp is None:
        reasons.append(_unread("its seccomp mode (Seccomp of %s)" % PROC_STATUS))
    elif facts.seccomp != SECCOMP_FILTER:
        reasons.append("no seccomp filter holds it (Seccomp %d): the compose file keeps the container runtime's "
                       "default profile, never `seccomp=unconfined`" % facts.seccomp)
    for folder in facts.owners:
        if folder.owner is None:
            reasons.append(_unread("the owner of %s" % folder.path))
            continue
        if folder.owner != effective and effective != 0:   # root's fix is its `user:`, never a chown to root
            reasons.append("%s is owned by uid %d, not TagPup's: its volume is given to TagPup's uid (chown %d)"
                           % (folder.path, folder.owner, effective))
        if folder.mode & GROUP_OR_OTHER_WRITE:
            reasons.append("%s may be written by its group or by others (mode %04o), who could replace TagPup's code "
                           "or a library: its volume is TagPup's alone (chmod go-w %s)" % (folder.path, folder.mode,
                                                                                           folder.path))
        if folder.kind is None:
            reasons.append(_unread("the filesystem %s is on (%s)" % (folder.path, mounts.MOUNT_TABLE)))
        elif folder.kind not in mounts.LOCAL_KINDS:
            reasons.append("%s is on a %s filesystem, not a disk of the server's own (%s), where SQLite's write-ahead "
                           "log is not known to be safe: its volume is a named volume on the server's own disk"
                           % (folder.path, folder.kind, ", ".join(sorted(mounts.LOCAL_KINDS))))
    if not facts.owners:   # a caller that judged no folder has not looked
        reasons.append(_unread("the owners of the installed folder and the home"))
    if facts.interfaces is None:
        reasons.append(_unread("its network interfaces (%s)" % NET_DEV))
    elif facts.cards is None:
        reasons.append(_unread("which of its network interfaces is a network card (%s)" % SYS_NET))
    else:
        theirs = sorted(set(facts.cards) | {name for name in facts.interfaces if name.startswith(HOST_INTERFACES)})
        if theirs:
            reasons.append("it shares the server's own network (%s), where every program of the server reaches its "
                           "local door, which asks no sign-in: the compose file gives it the sidecar's network "
                           "(`network_mode: service:<the sidecar>`), never `network_mode: host`" % ", ".join(theirs[:3]))
    if not reasons:
        return None
    return ("TagPup was started as uid %d, gid %d (groups %s), and runs only as its own user with no privilege to "
            "gain: %s" % (effective, facts.gids[1], ", ".join(str(group) for group in facts.groups) or "none",
                          "; ".join(reasons)))
