"""The one judge of the account TagPup's host, and each install it runs, may run as (docs/plans/linux-install.md, J1):
an arm a platform, each on facts the judge reads itself, in-process, never from the arguments or the environment. The
host asks it before it opens anything in the installed folder or starts a program (host.bootstrap), and so does an
install (tagpup.deploy.install.refusal). One of the host's files (host.HOST_FILES): the standard library alone.

- Windows (`refusal`, on the token's facts `token_facts` asks, a WindowsFacts: its user SID, whether Administrators is
  enabled in it, its groups and privileges, and whether this machine is a domain controller): an allow-list, only the
  service's virtual account the XML names, or, in a tools folder marked -NoService, an account of this machine or a
  domain with Administrators not enabled (the host's doc says why each other is refused). On a domain controller
  (owner, Q2: "A"), where a virtual account reaches the network as the controller's own computer account and
  Administrators is the domain's, only the group-managed service account the XML names, its SID exactly: in no group
  that administers the domain (CONTROLLER_GROUPS, DnsAdmins by its name) and holding no privilege but ONLY_PRIVILEGE;
  never a -NoService tools folder's. What a token holds, and the command that removes it, is said of the XML's own
  account alone, never of another's (an administrator's window). An install there (`install_refusal_on_a_controller`)
  reads no XML: a token of the domain's, not elevated, holding nothing the service's never holds, installs.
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

from tagpup import deploy
from tagpup.core import mounts

#: Which arm judges this process.
WINDOWS = sys.platform == "win32"
#: The accounts the host never runs as, each refused by its name: LocalSystem (a service given no account), and
#: LocalService and NetworkService, which hold SeImpersonate.
REFUSED_ACCOUNTS = {"S-1-5-18": "the system account (LocalSystem)", "S-1-5-19": "LocalService",
                    "S-1-5-20": "NetworkService"}
#: How the SID of a service's virtual account (NT SERVICE\<name>) begins, and an account's of this machine or a domain.
VIRTUAL_ACCOUNT, AN_ACCOUNT = "S-1-5-80-", "S-1-5-21-"
#: WinBuiltinAdministratorsSid (S-1-5-32-544) as CreateWellKnownSid takes it, TOKEN_QUERY, and TokenUser, TokenGroups
#: and TokenPrivileges (TOKEN_INFORMATION_CLASS).
_ADMINISTRATORS, _TOKEN_QUERY, _TOKEN_USER, _TOKEN_GROUPS, _TOKEN_PRIVILEGES = 26, 0x0008, 1, 2, 3
#: What the Windows arm is given, each read by `token_facts` itself: the token's user SID; whether Administrators is
#: enabled in it; its groups, a (SID, name) pair for each present in it, a deny-only one among them, the name read on a
#: domain controller alone (None elsewhere: off one a name may be asked of another machine); the names of its
#: privileges, each present, a disabled one among them; and whether this machine is a domain controller
#: (deploy.domain_controller). The last three default to none and False, as a caller naming only the first two means.
WindowsFacts = namedtuple("WindowsFacts", "user administrator groups privileges controller", defaults=((), (), False))
#: On a domain controller, the groups the service's account is never in, by SID, each with the name
#: Remove-ADGroupMember takes: builtin ones by their SID, the domain's by their RID (the last word of a SID beginning
#: AN_ACCOUNT); DnsAdmins, which has no fixed RID, by its name (DNS_ADMINS). Administrators in any state: a deny-only
#: Administrators is an administrator's token, filtered.
CONTROLLER_GROUPS = {"S-1-5-32-544": "Administrators", "S-1-5-32-548": "Account Operators",
                     "S-1-5-32-549": "Server Operators", "S-1-5-32-550": "Print Operators",
                     "S-1-5-32-551": "Backup Operators", "S-1-5-32-578": "Hyper-V Administrators"}
DOMAIN_GROUPS = {"512": "Domain Admins", "516": "Domain Controllers", "517": "Cert Publishers",
                 "518": "Schema Admins", "519": "Enterprise Admins", "520": "Group Policy Creator Owners",
                 "521": "Read-only Domain Controllers", "526": "Key Admins", "527": "Enterprise Key Admins"}
DNS_ADMINS = "DnsAdmins"
#: The one privilege the service's token holds (its required privileges, Install-TagPup.ps1's $Privilege, which the
#: service manager keeps it to); on a domain controller the judge refuses a token holding any other.
ONLY_PRIVILEGE = "SeChangeNotifyPrivilege"


class _SidAndAttributes(ctypes.Structure):
    _fields_ = (("sid", ctypes.c_void_p), ("attributes", wintypes.DWORD))


class _Luid(ctypes.Structure):
    _fields_ = (("low", wintypes.DWORD), ("high", wintypes.LONG))


class _LuidAndAttributes(ctypes.Structure):
    _fields_ = (("luid", _Luid), ("attributes", wintypes.DWORD))


def _entries(buffer, kind):
    """The array of `kind` a TOKEN_GROUPS or TOKEN_PRIVILEGES in `buffer` holds: its DWORD count first, the array at
    the next offset `kind` is aligned to (8 for SID_AND_ATTRIBUTES on 64-bit Windows, a pointer in it)."""
    count, align = wintypes.DWORD.from_buffer(buffer).value, ctypes.alignment(kind)
    offset = -(-ctypes.sizeof(wintypes.DWORD) // align) * align
    return (kind * count).from_buffer(buffer, offset)


def token_facts():
    """This process's WindowsFacts, asked of Windows in-process: no program started, nothing opened but the process's
    own token (and, on a domain controller, the names of its groups, which the controller itself answers). OSError
    when Windows does not answer."""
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
    advapi32.LookupPrivilegeNameW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(_Luid), wintypes.LPWSTR,
                                              ctypes.POINTER(wintypes.DWORD))
    advapi32.LookupAccountSidW.argtypes = (wintypes.LPCWSTR, ctypes.c_void_p, wintypes.LPWSTR,
                                           ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR,
                                           ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD))
    controller = deploy.domain_controller()

    def information(token, kind):
        size = wintypes.DWORD()
        advapi32.GetTokenInformation(token, kind, None, 0, ctypes.byref(size))
        found = ctypes.create_string_buffer(size.value)
        if not advapi32.GetTokenInformation(token, kind, found, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        return found

    def sid_text(address):
        text = wintypes.LPWSTR()
        if not advapi32.ConvertSidToStringSidW(address, ctypes.byref(text)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return text.value
        finally:
            kernel32.LocalFree(text)

    def name_of(address):   # on a domain controller alone; None for a SID it does not map (a logon session's)
        if not controller:
            return None
        name, domain, use = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256), wintypes.DWORD()
        if not advapi32.LookupAccountSidW(None, address, name, ctypes.byref(wintypes.DWORD(256)), domain,
                                          ctypes.byref(wintypes.DWORD(256)), ctypes.byref(use)):
            return None
        return name.value

    def privilege(luid):
        name, size = ctypes.create_unicode_buffer(64), wintypes.DWORD(64)
        if not advapi32.LookupPrivilegeNameW(None, ctypes.byref(luid), name, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        return name.value

    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        sid = sid_text(ctypes.c_void_p.from_buffer(information(token, _TOKEN_USER)).value)   # its SID's address first
        groups = tuple((sid_text(group.sid), name_of(group.sid))
                       for group in _entries(information(token, _TOKEN_GROUPS), _SidAndAttributes))
        privileges = tuple(privilege(each.luid)
                           for each in _entries(information(token, _TOKEN_PRIVILEGES), _LuidAndAttributes))
    finally:
        kernel32.CloseHandle(token)
    administrators, size, member = ctypes.create_string_buffer(68), wintypes.DWORD(68), wintypes.BOOL()
    if not (advapi32.CreateWellKnownSid(_ADMINISTRATORS, None, administrators, ctypes.byref(size))
            and advapi32.CheckTokenMembership(None, administrators, ctypes.byref(member))):
        raise ctypes.WinError(ctypes.get_last_error())
    return WindowsFacts(sid, bool(member.value), groups, privileges, controller)


def _in_the_domains_groups(groups):
    """The names of the groups of `groups` ((SID, name) pairs) the service's account is never in on a domain
    controller (CONTROLLER_GROUPS, DOMAIN_GROUPS, DNS_ADMINS), each once."""
    found = []
    for sid, name in groups:
        group = (CONTROLLER_GROUPS.get(sid) or (sid.startswith(AN_ACCOUNT) and DOMAIN_GROUPS.get(sid.rsplit("-", 1)[-1]))
                 or (name and name.lower() == DNS_ADMINS.lower() and DNS_ADMINS))
        if group and group not in found:
            found.append(group)
    return found


def _extra_privileges(facts):
    """The privileges of a token of `facts` the service's never holds on a domain controller, each once."""
    return sorted(set(facts.privileges) - {ONLY_PRIVILEGE})


def _on_a_controller(facts, service, marked):
    """Why a token of `facts` (not a REFUSED_ACCOUNTS', not an elevated administrator's) does not run the service on a
    domain controller, each reason naming its fix: [] when it may (the module's doc). Its groups and privileges are
    judged only when it is the XML's account: a command removing another account from a group would be followed on an
    administrator's own."""
    reasons = []
    if marked:
        reasons.append("this tools folder is a -NoService install's, which a domain controller never runs: "
                       "Install-TagPup.ps1 without -NoService")
    if not (service and service.startswith(AN_ACCOUNT)):
        reasons.append("the XML names %s, and a virtual account reaches the network as the domain controller's own "
                       "computer account: Install-TagPup.ps1 -ServiceAccount <the gMSA>"
                       % (service or "no account (--service-sid)"))
        return reasons
    if facts.user != service:
        reasons.append("it is not the account the XML names (%s): the service runs as that account alone, from the "
                       "service manager (sc.exe start TagPup)" % service)
        return reasons
    reasons += ["it is in %s, which administers the domain: Remove-ADGroupMember -Identity '%s' -Members '%s'"
                % (group, group, facts.user) for group in _in_the_domains_groups(facts.groups)]
    extra = _extra_privileges(facts)
    if extra:
        reasons.append("it holds %s: the service holds %s alone (sc.exe privs TagPup %s; sc.exe qprivs TagPup says "
                       "them), and no user right in the domain controllers' policy grants the account another"
                       % (", ".join(extra), ONLY_PRIVILEGE, ONLY_PRIVILEGE))
    return reasons


#: What a refusal of the host says was done as the account (an install says its own).
HOST_STARTED = "TagPup's host was started"


def refusal(facts, service, marked, doing=HOST_STARTED):
    """Why the host does not run with a token of `facts` (a WindowsFacts, or a tuple of its fields); None when it may.
    An allow-list, the one judge of the account the host runs as: only as `service`, the SID of the service's virtual
    account the XML names; or, the tools folder `marked` -NoService (a desktop rehearsal), as an account of this
    machine or a domain with Administrators not enabled; on a domain controller, only as `service`, the gMSA's SID
    (the module's doc). `doing`: what the sentence says was done as that account (an install's, its own)."""
    facts = WindowsFacts(*facts)
    user = facts.user
    if user in REFUSED_ACCOUNTS:
        who = REFUSED_ACCOUNTS[user]
    elif facts.administrator:
        who = "an administrator, elevated (%s)" % user
    elif facts.controller:
        reasons = _on_a_controller(facts, service, marked)
        if not reasons:
            return None
        return ("%s as the account %s on a domain controller, where it runs only as the service's group-managed "
                "service account the XML names (%s), in no group that administers the domain and holding %s alone: %s"
                "%s" % (doing, user, service or "none: --service-sid", ONLY_PRIVILEGE, "; ".join(reasons),
                        "; nothing was started" if doing == HOST_STARTED else ""))
    elif service and service.startswith(VIRTUAL_ACCOUNT) and user == service:
        return None
    elif marked and user.startswith(AN_ACCOUNT):
        return None
    else:
        who = "the account %s" % user
    return ("%s as %s, and runs only as the service's own account (%s)%s%s"
            % (doing, who, service or "the XML names none: --service-sid",
               ", or, this tools folder being a -NoService install's, from a window that is not elevated" if marked
               else "", ": nothing was started" if doing == HOST_STARTED else ""))


def install_refusal_on_a_controller(facts):
    """Why an install with a token of `facts` (a WindowsFacts, on a domain controller) does not install there: None
    when it may. A release is installed there by the service's gMSA alone, as the host installs the drop at its start,
    having judged the account against the SID the XML names; an install reads no XML, so it allows a token of the
    domain's accounts, not elevated, in no group that administers the domain and holding ONLY_PRIVILEGE alone, and
    says of each other only what it holds, never a command to change an account it cannot tell is the service's."""
    user = facts.user
    held = ["it is in %s" % group for group in _in_the_domains_groups(facts.groups)]
    extra = _extra_privileges(facts)
    if extra:
        held.append("it holds %s" % ", ".join(extra))
    if user in REFUSED_ACCOUNTS:
        who = REFUSED_ACCOUNTS[user]
    elif facts.administrator:
        who = "an administrator, elevated (%s)" % user
    elif not user.startswith(AN_ACCOUNT):
        who = "the account %s, not one of the domain's" % user
    elif not held:
        return None
    else:
        who = "the account %s" % user
    return ("this install runs as %s on a domain controller, where a release is installed by the service's "
            "group-managed service account alone, as its host does at the service's start (sc.exe start TagPup), "
            "in no group that administers the domain and holding %s alone%s"
            % (who, ONLY_PRIVILEGE, ": " + "; ".join(held) if held else ""))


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
