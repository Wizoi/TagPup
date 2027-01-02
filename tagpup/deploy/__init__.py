"""Installing TagPup from a release and keeping it up to date (docs/plans/server-install-and-updates.md, U3-U5).

`release` reads and checks a release and unpacks it into a version's folder; `environments` builds the Python
environment of a version's lock. This module holds only what the host (U4) also reads, so it imports the standard
library alone: the variable that says a process runs under the host, the one reader of this machine's deployment
values, `machine.json` in the home, where in an installed folder a version's Python is (`folder_of`, `python_of`) and whether it is built
(`ready`), the
line a version's `--check` prints of the libraries, which of two versions is newer (`newer`, by VERSION_NAME's
STAMP), where the programs an install runs are (`program`: gh and uv), how this platform spells a program's file and a
lock's name (`program_file`, `lock_name`), and where the installer drops the release the
host installs at a start (DROP), and the server's key (KEY_FOLDER).

machine.json is the owner's, copied from their private repository (its values are no product's): nothing in TagPup
writes it, no route and no job. Its keys:

    repo       the GitHub repository releases come from, "<owner>/<name>"
    channel    "latest" (only a release the owner promoted) or "prerelease" (every release built: a staging home)
    variant    the lock a version's environment is built from: "cpu" or "cu121" (locks/<variant>.txt)
    api_base   GitHub's API, https://api.github.com when left out; any other only an https address of this machine
               (a test's own server)
    doors      {door variable: value}: the names the doors answer by, for the host to set (DOOR_VARIABLES); on a
               domain controller never TAGPUP_PUBLIC_HOST (PUBLIC_DOOR): only the tailnet door opens there

A key it does not know is refused (a misspelt key would otherwise be a value silently left at nothing).
"""
import hashlib
import ipaddress
import json
import os
import re
import sys
import urllib.parse
from collections import namedtuple

#: The environment variable the host (U4) sets to "1" in the server it starts: only such a process checks for updates
#: (U5), so the owner's installed copy, a checkout and a test never update themselves.
UNDER_HOST = "TAGPUP_UNDER_HOST"

MACHINE_FILE = "machine.json"
#: In the home: where this machine keeps each root of the libraries (tagpup.config.MACHINE_ROOTS_FILE, spelled here
#: because the host imports no tagpup layer; tests/test_the_host_keeps_the_server_running.py holds the two equal).
MACHINE_ROOTS_FILE = "machine_roots.json"
#: A release's zip, by its tag (an asset of the release, and the file of a drop).
ZIP = "TagPup-%s.zip"
#: In the tools folder: the releases the installer verified, each in a folder named by its tag (`<Tools>\drop\<tag>`)
#: holding its zip (ZIP), SHA256SUMS and the attestation's bundle beside it, and in DROP_CODE the code it unpacked from
#: that zip. The host installs one at a start by that code's scripts/install_app.py (tagpup.deploy.host). Only the
#: installer's elevated run writes or removes them (scripts/Install-TagPup.ps1); the service's account only reads them.
DROP, DROP_CODE = "drop", "code"
#: In the tools folder: the folder of the key a server seals its secrets by (tagpup.core.sealing), which only the
#: installer's elevated run makes (scripts/Install-TagPup.ps1, with rights of its own: the service's account reads it,
#: Users do not), the key's file in it (made by scripts/install_app.py --service), and the variable the host names it to
#: its server by. tagpup.core.sealing spells the three again (this package imports the standard library alone):
#: tests/test_the_key_file_on_windows.py holds them equal, and to the ps1's.
KEY_FOLDER, KEY_NAME, KEY_VARIABLE = "key", "tagpup-key", "TAGPUP_KEY"
#: In the tools folder: the trust root gh verifies a kept release against offline and the file naming the repository and
#: signer workflow releases come from (tagpup.deploy.attestation.trust_in), which scripts/install_app.py --service
#: writes at every run of the installer as administrator; the service's account only reads them (#6848).
TRUST = "trust"
#: The variable the host names the tools folder to its servers by on Windows (host.environment): where an install finds
#: TRUST. Never read as the host's own: the host's tools folder is its --tools.
TOOLS_VARIABLE = "TAGPUP_TOOLS"
#: In the installed folder: held by every install while it writes the versions folder (a checkout's install,
#: scripts/install_app.py; a release's, tagpup.deploy.install, at `release.take` and at the prune, never over an
#: environment's build; tagpup.deploy.release.take runs only under it).
INSTALL_LOCK = "install.lock"
#: A version's folder while a release is unpacked into it (`versions/<version>.partial`): no version yet, named by
#: nothing, removed by the next unpack.
PARTIAL = ".partial"
CHANNELS = ("latest", "prerelease")
VARIANTS = ("cpu", "cu121")
GITHUB_API = "https://api.github.com"
#: A version's name, as the release workflow names a tag: the commit's UTC time and 12 characters of it.
VERSION_NAME = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{12}$")
#: How long the commit's time at the start of a version's name is.
STAMP = len("YYYYMMDD-HHMMSS")
#: The doors' variables machine.json may give: tagpup.config.DOOR_VARIABLES, spelled here because the host imports no
#: tagpup layer (tests/test_a_release_is_installed_whole.py holds the two equal).
DOOR_VARIABLES = ("TAGPUP_REMOTE_HOSTS", "TAGPUP_PUBLIC_HOST", "TAGPUP_ALLOWED_HOSTS")
#: The public door's variable, which `machine` refuses on a domain controller (owner, linux-install Q14: only the
#: tailnet door there).
PUBLIC_DOOR = DOOR_VARIABLES[1]
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$")
_KEYS = {"repo", "channel", "variant", "api_base", "doors"}

Machine = namedtuple("Machine", "repo channel variant api_base doors")

#: In the installed folder: the versions, and one Python environment per lock; inside a version, its locks, one per
#: variant (machine.json's `variant`).
VERSIONS, ENVS, LOCKS = "versions", "envs", "locks"

#: The line a version's `tagpup_web.py --check` prints of its home's libraries (U4): LIBRARIES_OPEN when that version
#: opens every one (tagpup.deploy.release.refused_here, through schema.opens), else LIBRARIES and why not. The host
#: rolls back to a version only on LIBRARIES_OPEN: one from before it prints neither, and does not open a library at 42.
LIBRARIES = "libraries: "
LIBRARIES_OPEN = LIBRARIES + "every library opens"


class MachineError(ValueError):
    """machine.json is missing, unreadable or says something it may not; the sentence names which."""


def is_loopback(url):
    """Is `url`'s host this machine (127.0.0.1, ::1, localhost)?"""
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def newer(tag, than):
    """Is the version `tag` newer than the version `than`? It compares their first STAMP characters as text: a version
    named as VERSION_NAME names one begins with its commit's UTC time, so the later commit's is greater, and two commits
    of one second are neither (as `is_ancestor` takes neither of two unrelated commits). A name that is no version is
    compared by its first STAMP characters all the same, never refused here: a checkout install's (its install's local
    time, then its commit) by that time, and none ("", current.txt naming nothing) is older than every version. A
    caller that must not take a name that is no version asks VERSION_NAME first (the updater asks it of the running
    version)."""
    return tag[:STAMP] > than[:STAMP]


def program_file(name):
    """The file of the program `name` on this platform: `<name>.exe` on Windows, `<name>` elsewhere."""
    return name + ".exe" if os.name == "nt" else name


#: The variants with a lock on Linux: locks/linux-cpu.txt alone (tools/lock_packages.py; no Linux server TagPup runs on
#: has a card's lock).
LINUX_VARIANTS = ("cpu",)


def lock_name(variant):
    """The file of the lock of `variant` (machine.json's) for this platform, in a version's LOCKS: `<variant>.txt` on
    Windows, as every release has named it; `linux-<variant>.txt` on Linux. MachineError, in a sentence, for a variant
    with no lock on Linux (cu121): the host refuses it at its start, and an install before it opens the zip."""
    if os.name == "nt":
        return "%s.txt" % variant
    if variant not in LINUX_VARIANTS:
        raise MachineError("%s's variant is %s, and a release holds no %s lock for Linux: TagPup's container runs "
                           "the %s variant (\"variant\": \"%s\")" % (MACHINE_FILE, variant, variant,
                                                                     LINUX_VARIANTS[0], LINUX_VARIANTS[0]))
    return "linux-%s.txt" % variant


def lock_names():
    """The files of the locks of every variant this platform has (`lock_name`), in a version's LOCKS."""
    return tuple(lock_name(variant) for variant in VARIANTS if os.name == "nt" or variant in LINUX_VARIANTS)


def program(name, environ=None):
    """The full path of the program `name` (gh, uv): its `program_file` in the first folder of PATH holding it. Never the
    working folder, which CreateProcess (and Python 3.11's shutil.which on Windows) looks in before PATH, a server's
    being its home; nor a folder PATH names relatively or by a drive's working folder (`.`, `bin`, `\\bin`, `C:bin`).
    Off Windows a path has no drive: every absolute folder is looked in.
    FileNotFoundError when no folder holds it: its callers say the program is not installed."""
    environ = os.environ if environ is None else environ
    for folder in environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip().strip('"')
        if os.path.isabs(folder) and (os.name != "nt" or os.path.splitdrive(folder)[0]):
            path = os.path.join(folder, program_file(name))
            if os.path.isfile(path):   # unbounded: a folder of this machine's PATH
                return path
    raise FileNotFoundError("%s is in no folder of PATH" % program_file(name))


def folder_of(envs, lock):
    """Where under `envs` the environment of the lock whose bytes are `lock` is: named by their SHA-256."""
    return os.path.join(envs, hashlib.sha256(lock).hexdigest())


def python_of(folder):
    """The Python of the environment at `folder`, where this platform's `uv venv` puts it: `Scripts/python.exe` on
    Windows, `bin/python` elsewhere."""
    return os.path.join(folder, "Scripts" if os.name == "nt" else "bin", program_file("python"))


#: In an environment's folder: the mark that it is built, holding the folder's name (tagpup.deploy.environments writes it
#: last).
READY = "ready"


def ready(folder):
    """Is the environment at `folder` built: its mark there naming it. False only when the mark is not there; OSError or
    ValueError when it is there and cannot be read (a scanner holding it)."""
    try:
        with open(os.path.join(folder, READY), encoding="ascii") as handle:
            return handle.read().strip() == os.path.basename(folder)
    except FileNotFoundError:
        return False


#: sys.getwindowsversion()'s product_type of a domain controller (VER_NT_DOMAIN_CONTROLLER).
DOMAIN_CONTROLLER = 2


def domain_controller():
    """Is this machine a Windows domain controller: its product type, as Windows tells Python, VER_NT_DOMAIN_CONTROLLER.
    False off Windows. Read by the account judge (tagpup.deploy.account.token_facts), by `machine`, which refuses
    the public door's variable there, and by the server (tagpup_web), which never binds the public door's port there."""
    version = getattr(sys, "getwindowsversion", None)
    return version is not None and version().product_type == DOMAIN_CONTROLLER


def machine(home):
    """This machine's deployment values, from `home`'s machine.json. MachineError when it is missing or wrong, or
    gives the public door (PUBLIC_DOOR) on a domain controller (`domain_controller`): the host stops on it before
    anything is started, and an install before it writes."""
    path = os.path.join(home, MACHINE_FILE)
    try:
        with open(path, encoding="utf-8-sig") as handle:
            values = json.load(handle)
    except FileNotFoundError:
        raise MachineError("%s holds no %s: copy this machine's from the private repository" % (home, MACHINE_FILE)) \
            from None
    except (OSError, ValueError) as e:
        raise MachineError("%s could not be read: %s" % (path, e)) from None
    if not isinstance(values, dict):
        raise MachineError("%s is not an object" % path)
    unknown = sorted(set(values) - _KEYS)
    if unknown:
        raise MachineError("%s has keys TagPup does not know: %s" % (path, ", ".join(unknown)))
    repo, channel, variant = values.get("repo"), values.get("channel"), values.get("variant")
    api_base = values.get("api_base", GITHUB_API)
    doors = values.get("doors", {})
    if not isinstance(repo, str) or not _REPO.match(repo):
        raise MachineError("%s: repo is not <owner>/<name>" % path)
    if channel not in CHANNELS:
        raise MachineError("%s: channel is not one of %s" % (path, ", ".join(CHANNELS)))
    if variant not in VARIANTS:
        raise MachineError("%s: variant is not one of %s" % (path, ", ".join(VARIANTS)))
    if not isinstance(api_base, str) or not (api_base == GITHUB_API
                                             or (api_base.startswith("https://") and is_loopback(api_base))):
        raise MachineError("%s: api_base is %s or an https address of this machine" % (path, GITHUB_API))
    if not isinstance(doors, dict) or not all(k in DOOR_VARIABLES and isinstance(v, str) for k, v in doors.items()):
        raise MachineError("%s: doors gives only %s, each a string" % (path, ", ".join(DOOR_VARIABLES)))
    if PUBLIC_DOOR in doors and domain_controller():
        raise MachineError("%s gives %s, and this machine is a domain controller, which opens only the tailnet door "
                           "(TAGPUP_REMOTE_HOSTS), never the public door: remove %s from its doors, and its name from "
                           "TAGPUP_REMOTE_HOSTS when it is there too, and turn Funnel off for it (tailscale funnel "
                           "reset): the public door's port is never bound here" % (path, PUBLIC_DOOR, PUBLIC_DOOR))
    return Machine(repo, channel, variant, api_base.rstrip("/"), dict(doors))
