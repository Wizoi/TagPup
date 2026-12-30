"""I80: the server's one-time installer and its repair mode (scripts/Install-TagPup.ps1;
docs/plans/server-install-and-updates.md, U6 and "The service installs itself"), run by PowerShell in a home of its own.

A release of a small repository holding TagPup's own package and installer scripts is built by scripts/build_release.py,
and the installer it attached runs against a scratch home: with -WhatIf it prints each step and runs nothing, a
relative path read from where PowerShell stands; given the zip (-Release), it downloads uv and checks its zip, verifies
the release and drops it in the tools folder (the zip, its SHA256SUMS and bundle, the code it unpacked), then hands over
to the dropped release's own install_app.py --service, which writes the host and WinSW's XML there; it installs no
version; run again it repairs from the newest release, the same drop kept; a uv.exe planted in the tools folder is replaced, never run; a changed release, a refused attestation or
a changed uv zip stops it before any of the release runs; an older attested build served under the newest release's
name is refused; two runs at once drop one release, whole; on the prerelease channel it takes the greatest version's
tag.

I87: the installer, run as an administrator, writes, removes and opens nothing under the home or the app folder, which
the service's account may write: run with -NoService, the home and -To absent, they stay absent, and run again with
each a junction to a canary folder, the canary's listing and stamps are unchanged and none of its files opened; -To
for a service install, a -Repo carrying a flag and a -Channel that is none stop it before anything is downloaded; what
answers on -Port (a redirect, a page, 10 MB, terminal escapes, silence) is asked over loopback and decides nothing, the
same exit and none of its bytes printed; a drop a run left half made is made anew, and every other drop removed; the
rehearsal's mark and its host command are written by a -NoService run alone and removed by a service install.

I88: the installer makes the home and its app folder once, empty, protected, granting Administrators, SYSTEM and
NT SERVICE\\TagPup Modify (on each folder itself without Delete) and no one else, as read back; run again both are left
as they are, said, a right given since (Explorer's Continue) said, and a junction the service's account put in the home
keeps its target's rights and stamps (P-S13, observed). A home or an app folder that is a junction, one under a
junction, and a home holding what the installer did not make are refused, nothing granted and no service registered;
one made empty by hand is made again. The service is registered through the service manager (sc.exe, a stand-in here)
as NT SERVICE\\TagPup on demand, WinSW's exe quoted its program, SeChangeNotifyPrivilege alone set and read back, only
then automatic; run again it is read and left; one left on demand with the default privileges (a run ended part way)
is completed, never set automatic first; one changed to LocalSystem, or automatic with more privileges, stops the run,
changing nothing of it. On GitHub's elevated runner alone, the real service manager holds the account, the quoted
program and the one privilege, and the service is removed.

I83: the release is verified against the attestation's bundle published beside it, the installer's gh and
release.attestation_command asked alike; a -Release zip without its bundle stops before anything is put in the tools
folder, and a release downloaded without one is refused before any of it runs. On GitHub's runs alone, the real gh,
with no token and no sign-in, proves this repository's newest release with its bundle, and refuses that valid bundle
asked for another repository's.

I81: the tools folder is set administrators-only on every run, a second run changing nothing and a right added there
since taken away; one the installer did not make is refused before anything runs, an empty one made by hand taken, and
so is one under a folder another account may change, a junction or a subst drive; gh and ffmpeg are unpacked from
their pinned zips into folders made anew, never taken from a folder anyone may write (a DLL beside it neither), and a
download that fails or differs stops it before anything runs, saying what it put. A zip given (-Ffmpeg, -Release) is
copied into the run's own folder, administrators-only, and only the copy read: one swapped for another as soon as the
installer has closed it has nothing of it unpacked or run.

uv, gh, ffmpeg and ffprobe are stand-ins of the test's own: pip's console-script launcher (distlib's t64.exe) with a
script appended, the shape of a program on PATH. uv, gh and ffmpeg are "downloaded" from zips of the test's own: the
installer the release carries is the real one with its pinned URLs and SHA-256s pointed at them (`build`), so its
downloads, hash checks and unpacking all run. The base Python uv "installs" is a stand-in too: the real interpreter,
which gives install_app.py --service WinSW's pinned bytes, which a test cannot download. The service manager is one
too (SC): the installer the tests run names it instead of System32's sc.exe, which registers a service on the machine
(only TheServerInstaller's test on GitHub's elevated runner runs the attached installer, the real sc.exe its). PATH,
TEMP and the user's folders point into the test's folder: nothing outside it is read for a program or written.
"""
import ctypes
import functools
import glob
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock
import zipfile
from ctypes import wintypes
from xml.etree import ElementTree

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_release  # noqa: E402
import install_app  # noqa: E402
import own_home  # noqa: E402
import waiting  # noqa: E402
from free_port import free_port  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup import config, deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.deploy import environments, release  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402

POWERSHELL = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                          "powershell.exe")
REPO = "example-owner/TagPup"
#: The scripts install_app.py imports, and the installer: the rest of the tree is TagPup's package, copied whole.
SCRIPTS = ("install_app.py", "_root.py", "code_snapshot.py", "Install-TagPup.ps1")
RUN_SECONDS = 300
#: The installer's pins of uv's, gh's and ffmpeg's zips, as it spells them; `build` points them at the test's own.
ZIP_LINE = r'^\$%sZip = "https://github\.com/[^"]+\.zip"$'
SHA_LINE = r"^\$%sSha256 = '[0-9a-f]{64}'$"
with open(os.path.join(ROOT, "scripts", "Install-TagPup.ps1"), encoding="utf-8") as _handle:
    _INSTALLER = _handle.read()
GH_VERSION, FFMPEG_VERSION = (re.search(r"^\$%sVersion = '([0-9.]+)'$" % name, _INSTALLER, re.M).group(1)
                              for name in ("Gh", "Ffmpeg"))
#: The entries of ffmpeg's zip the installer takes (gyan.dev's layout).
FFMPEG_ENTRIES = {name: "ffmpeg-%s-full_build/bin/%s" % (FFMPEG_VERSION, name) for name in ("ffmpeg.exe", "ffprobe.exe")}
OLDER = "20200101-000000-0123456789ab"

#: uv as the installer runs it: its version, and the Python it installs. One zip serves every test, so where it logs
#: and the Python it finds come from the test's variables.
UV = '''import json, os, sys
args = sys.argv[1:]
with open(os.environ["TEST_UV_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + chr(10))
if args == ["--version"]:
    print("uv 0.11.24 (a stand-in)")
elif args[:2] == ["python", "install"] and not os.path.exists(os.environ["TEST_UV_PYTHON"]):
    import shutil
    os.makedirs(os.path.dirname(os.environ["TEST_UV_PYTHON"]), exist_ok=True)
    try:
        shutil.copyfile(os.environ["TEST_UV_PYTHON_FROM"], os.environ["TEST_UV_PYTHON"])
    except OSError:   # another run's copy, at once
        pass
elif args[:2] == ["python", "find"]:
    print(os.environ["TEST_UV_PYTHON"])
'''
#: A uv.exe someone who may write the tools folder put there: it says the pinned version, and must never run.
PLANTED = '''import sys
open(%(log)r, "a").write("ran" + chr(10))
print("uv 0.11.24")
'''
#: gh as the installer and install_app.py run it, as the test's TEST_GH says: signed in, the attestation as `attest`
#: says (0 passes), the releases `tags` names listed newest first by GitHub's order, the one `tag` names GitHub's
#: latest, served from `assets`.
GH = '''import json, os, shutil, sys
args = sys.argv[1:]
given = json.load(open(os.environ["TEST_GH"], encoding="utf-8"))
open(os.environ["TEST_RAN_LOG"], "a").write(sys.argv[0] + chr(10))
with open(given["log"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + chr(10))
if args[:2] == ["release", "view"]:
    print(given["tag"])
elif args[:2] == ["release", "list"]:
    print(chr(10).join(given["tags"]))
elif args[:2] == ["release", "download"]:   # as gh does: a pattern no asset matches is passed over
    wanted = [args[i + 1] for i, arg in enumerate(args) if arg == "--pattern"]
    for name in wanted:
        if os.path.exists(os.path.join(given["assets"], name)):
            shutil.copyfile(os.path.join(given["assets"], name), os.path.join(args[args.index("--dir") + 1], name))
elif args[:1] == ["attestation"] and given["attest"]:
    print("Error: verifying with issuer: no attestation matched")
    sys.exit(given["attest"])
'''
FFMPEG = "import os, sys\nopen(os.environ['TEST_RAN_LOG'], 'a').write(sys.argv[0] + chr(10))\nprint('ffmpeg a-stand-in')\n"
#: The service manager as the installer runs it (sc.exe), on the service the test's TEST_SC holds (None: none
#: registered), answering as sc.exe does: qc's and qprivs' lines, 1060 for a service there is not.
SC = '''import json, os, sys
args = sys.argv[1:]
given = json.load(open(os.environ["TEST_SC"], encoding="utf-8"))
with open(given["log"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + chr(10))
verb, rest, service = args[0], args[2:], given["service"]
if verb == given.get("refuse"):
    print("[SC] %s FAILED 5:" % verb + chr(10) + chr(10) + "Access is denied.")
    sys.exit(5)
pairs = {rest[i].rstrip("=").lower(): rest[i + 1] for i in range(0, len(rest) - 1, 2)}
if verb == "create":
    given["service"] = {"account": pairs["obj"], "image": pairs["binpath"], "start": 3, "privileges": []}
elif service is None:
    print("[SC] OpenService FAILED 1060:" + chr(10) + chr(10) + "The specified service does not exist as an installed service.")
    sys.exit(1060)
elif verb == "qc":
    print("[SC] QueryServiceConfig SUCCESS" + chr(10) + chr(10) + "SERVICE_NAME: " + args[1])
    print("        START_TYPE         : %d   %s" % (service["start"], {2: "AUTO_START  (DELAYED)", 3: "DEMAND_START", 4: "DISABLED"}[service["start"]]))
    print("        BINARY_PATH_NAME   : " + service["image"])
    print("        SERVICE_START_NAME : " + service["account"])
elif verb == "qprivs":
    print("[SC] QueryServiceConfig2 SUCCESS" + chr(10) + chr(10) + "SERVICE_NAME: " + args[1])
    for i, name in enumerate(service["privileges"]):
        print("        %s : %s" % ("PRIVILEGES" if i == 0 else "          ", name))
elif verb == "qfailure":
    print("[SC] QueryServiceConfig2 SUCCESS" + chr(10) + chr(10) + "SERVICE_NAME: " + args[1])
    failure = service.get("failure")
    print("        RESET_PERIOD (in seconds)    : %s" % (failure["reset"] if failure else 0))
    if failure:
        print("        FAILURE_ACTIONS              : RESTART -- Delay = %s milliseconds." % failure["actions"].split("/")[1])
elif verb == "privs":
    service["privileges"] = rest[0].split("/")
elif verb == "failure":
    service["failure"] = pairs
elif verb == "config":
    service["start"] = {"delayed-auto": 2, "auto": 2, "demand": 3}[pairs["start"]]
with open(os.environ["TEST_SC"], "w", encoding="utf-8") as handle:
    json.dump(given, handle)
'''
#: The line naming the service manager in the installer, which the tests' copy points at SC.
SC_LINE = '$Sc = "$env:SystemRoot\\System32\\sc.exe"'
#: NT SERVICE\TagPup's SID, and the rights the home and its app folder are made with, as SDDL: the service's account
#: Modify on the folder itself without Delete, and inherit-only on what is beneath; Administrators' and SYSTEM's whole.
ACCOUNT = hosts.service_sid(install_app.SERVICE_ID)
HOME_ACES = {"(A;OICI;FA;;;SY)", "(A;OICI;FA;;;BA)", "(A;;0x1201bf;;;%s)" % ACCOUNT, "(A;OICIIO;0x1301bf;;;%s)" % ACCOUNT}
#: Each item under a folder: its path there, its owner and its rights (SDDL), as Windows reads them.
RIGHTS = (r"$root = $args[0]; foreach ($item in @(Get-Item -LiteralPath $root -Force) + "
          r"@(Get-ChildItem -LiteralPath $root -Recurse -Force)) { $acl = Get-Acl -LiteralPath $item.FullName; "
          r"'{0}|{1}|{2}' -f $item.FullName.Substring($root.Length), $acl.Owner, "
          r"$acl.GetSecurityDescriptorSddlForm('Access') }")
#: The base Python: the real one, but for WinSW's pinned SHA-256, for the release's code. Each run is logged: a release
#: refused is one none of whose code ran.
PYTHON = '''import os, runpy, sys
args = sys.argv[1:]
with open(os.environ["TEST_PY_LOG"], "a", encoding="utf-8") as log:
    log.write(repr(args[:2]) + chr(10))
while args[0] in ("-E", "-s", "-I", "-B"):
    sys.dont_write_bytecode = sys.dont_write_bytecode or args[0] == "-B"
    args.pop(0)
# The release's scripts/install_app.py: its own folder, and the one above it.
sys.path[:0] = [os.path.dirname(os.path.abspath(args[0])), os.path.dirname(os.path.dirname(os.path.abspath(args[0])))]
from tagpup.deploy import release
real = release.sha256
release.sha256 = lambda path: %(winsw)r if os.path.basename(path).startswith("TagPup.exe") else real(path)
sys.argv = args
runpy.run_path(args[0], run_name="__main__")
'''


def http(status, body, headers=b""):
    return b"HTTP/1.1 %s\r\n%sContent-Length: %d\r\n\r\n%s" % (status, headers, len(body), body)


#: A version the installer must never print: what a redirect leads to, or what 10 MB begin with.
UNPRINTED = "20991231-235959-feedfacefeed"
#: What anyone's program on -Port answers, given the port of one answering UNPRINTED as a server would (None: nothing,
#: the connection held open), and what of it must not be printed.
ANSWERS = {
    "a redirect": (lambda target: http(b"302 Found", b"", b"Location: http://127.0.0.1:%d/api/server\r\n" % target),
                   UNPRINTED),
    "a page": (lambda target: http(b"200 OK", b"<html><body>marker-page<script>alert(1)</script></body></html>",
                                   b"Content-Type: text/html\r\n"), "marker-page"),
    "10 MB": (lambda target: http(b"200 OK", b'{"version": "%s", "pad": "%s"}' % (UNPRINTED.encode(), b"x" * (10 << 20)),
                                  b"Content-Type: application/json\r\n"), UNPRINTED),
    "terminal escapes": (lambda target: http(b"200 OK", b'{"version": "\x1b[31mmarker-escape\x1b[0m"}',
                                             b"Content-Type: application/json\r\nX-Note: \x1b[2J\r\n"), "marker-escape"),
    "silence": (lambda target: None, None),
}


def standin(path, script):
    """A program at `path` that runs `script` on the base Python: distlib's launcher, a shebang, the script zipped."""
    pip = importlib.util.find_spec("pip")
    assert pip is not None, "pip's distlib launcher makes the stand-ins: the test environment is made with pip"
    with open(os.path.join(os.path.dirname(pip.origin), "_vendor", "distlib", "t64.exe"), "rb") as handle:
        launcher = handle.read()
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr("__main__.py", script)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(launcher + b'#!"' + sys._base_executable.encode() + b'"\n' + body.getvalue())


def git(repo, *args):
    when = "2026-12-27T10:11:12+00:00"
    done = processes.run(["git", "-c", "user.name=Release Test", "-c", "user.email=release@example.invalid",
                          "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", "-C", repo] + list(args),
                         capture_output=True, text=True, timeout=120,
                         env=dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when))
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def pinned_zip(folder, name, entries):
    """The zip `name` in `folder` of stand-ins: {entry: its script}."""
    path = os.path.join(folder, name)
    os.makedirs(folder, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for entry, script in entries.items():
            standin(os.path.join(folder, "made", entry), script)
            archive.write(os.path.join(folder, "made", entry), entry)
    return path


def pointed_at(script, zips):
    """The installer's text with its pins -- each zip's URL and SHA-256 -- naming the test's zips instead."""
    for name, zip_path in zips.items():
        url, sha = re.compile(ZIP_LINE % name, re.M), re.compile(SHA_LINE % name, re.M)
        assert len(url.findall(script)) == 1 and len(sha.findall(script)) == 1, "the installer's %s pins moved" % name
        script = url.sub(lambda _: '$%sZip = "file:///%s"' % (name, zip_path.replace("\\", "/")), script)
        script = sha.sub(lambda _: "$%sSha256 = '%s'" % (name, release.sha256(zip_path).lower()), script)
    return script


def build(folder, zips):
    """(version, the build's output folder) of a release whose package and installer scripts are this checkout's, the
    installer's pins naming the zips `zips` ({"Uv": its path, ...})."""
    repo = os.path.join(folder, "repo")
    shutil.copytree(os.path.join(ROOT, "tagpup"), os.path.join(repo, "tagpup"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    os.makedirs(os.path.join(repo, "scripts"))
    for name in SCRIPTS:
        shutil.copyfile(os.path.join(ROOT, "scripts", name), os.path.join(repo, "scripts", name))
    with open(os.path.join(repo, "scripts", "Install-TagPup.ps1"), encoding="utf-8") as handle:
        script = handle.read()
    with open(os.path.join(repo, "scripts", "Install-TagPup.ps1"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(pointed_at(script, zips))
    for name, text in {"tagpup_web.py": "import sys\nsys.exit(0 if '--check' in sys.argv else 3)\n",
                       "tagpup_cli.py": "print('the CLI')\n", "web/index.html": "<p>a page</p>\n",
                       "locks/cpu.txt": "flask==3.0.0 --hash=sha256:22\n",
                       "locks/cu121.txt": "flask==3.0.0 --hash=sha256:33\n"}.items():
        os.makedirs(os.path.dirname(os.path.join(repo, name)), exist_ok=True)
        with open(os.path.join(repo, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    git(repo, "init", "-q")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "a release")
    out = os.path.join(folder, "release")
    return build_release.build(git(repo, "rev-parse", "HEAD"), out, repo=repo, say=lambda line: None)["version"], out


def tree(folder, leave=()):
    """{relative path: size} of every file under `folder`, but the top folders `leave` names."""
    found = {}
    for here, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if here != folder or d not in leave]
        for name in names:
            found[os.path.relpath(os.path.join(here, name), folder)] = os.path.getsize(os.path.join(here, name))
    return found


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def write_bytes(path, data):
    with open(path, "wb") as handle:
        handle.write(data)


@functools.lru_cache(maxsize=None)
def kernel32():
    """kernel32, with the signatures of what the oplocks below call."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype, k.CreateEventW.restype = wintypes.HANDLE, wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE]
    k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                  wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


class Overlapped(ctypes.Structure):
    _fields_ = [("internal", ctypes.c_void_p), ("internal_high", ctypes.c_void_p), ("offset", wintypes.DWORD),
                ("offset_high", wintypes.DWORD), ("event", wintypes.HANDLE)]


def oplock(path):
    """A batch oplock on `path` (FSCTL_REQUEST_BATCH_OPLOCK): (its handle, its OVERLAPPED, whose event Windows sets as
    another process opens the file to read or change it, that open waiting until the handle is closed; a look at its
    attributes, as Test-Path's, breaks nothing), or None while another process has the file open (measured
    2026-12-29: until that process ends, so None says an open came, not that it is still open)."""
    k = kernel32()
    handle = k.CreateFileW(path, 0x80000000, 7, None, 3, 0x40000000, None)   # GENERIC_READ, every share, overlapped
    lapped = Overlapped(event=k.CreateEventW(None, True, False, None))
    if k.DeviceIoControl(handle, 0x90008, None, 0, None, 0, None, ctypes.byref(lapped)) or ctypes.get_last_error() != 997:
        k.CloseHandle(handle)
        k.CloseHandle(lapped.event)
        return None
    return handle, lapped


def let_go(lock):
    k = kernel32()
    k.CloseHandle(lock[0])
    k.WaitForSingleObject(lock[1].event, 5000)   # the request ended: its OVERLAPPED may go
    k.CloseHandle(lock[1].event)


def swap_once_read(lock, given, planted, swapped, done):
    """What an account that may write the folder of a file an administrator gives could do: once another process has
    opened `given` (`lock`, its oplock, broken) and closed it, replace it with `planted` (`swapped` set)."""
    while not done.is_set() and kernel32().WaitForSingleObject(lock[1].event, 50) != 0:
        pass
    let_go(lock)
    began = time.monotonic()
    while not done.is_set() and time.monotonic() - began < 5:   # until the reader's open has come
        again = oplock(given)
        if again is None:
            break
        let_go(again)
    while not done.is_set():   # the reader's handle refuses a delete until it is closed
        try:
            os.replace(planted, given)
            swapped.set()
            return
        except PermissionError:
            pass


def broken(lock):
    """Has another process opened the file `lock` (its oplock) holds?"""
    return kernel32().WaitForSingleObject(lock[1].event, 0) == 0


def stamps(folder):
    """{path under `folder`: (size, written, changed, read)} of everything beneath it, as Windows keeps them."""
    found = {}
    for here, dirs, names in os.walk(folder):
        for name in dirs + names:
            seen = os.lstat(os.path.join(here, name))
            found[os.path.relpath(os.path.join(here, name), folder)] = (
                seen.st_size if name in names else 0, seen.st_mtime_ns, seen.st_ctime_ns, seen.st_atime_ns)
    return found


def junction(link, target):
    done = processes.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr


class Listener:
    """Anyone's program on a port of its own: each connection read to its headers' end, then sent `answer` (bytes), or
    held open saying nothing (None) until the test ends."""

    def __init__(self, test, answer):
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.socket.settimeout(0.5)
        self.port, self.answer, self.done = self.socket.getsockname()[1], answer, threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()
        test.addCleanup(self.close)

    def serve(self):
        deadline = time.monotonic() + RUN_SECONDS
        while not self.done.is_set() and time.monotonic() < deadline:
            try:
                connection, _ = self.socket.accept()
            except OSError:   # no one asked in half a second, or the socket closed
                continue
            with connection:
                try:
                    connection.settimeout(5)
                    asked = b""
                    while b"\r\n\r\n" not in asked and len(asked) < 65536:
                        more = connection.recv(4096)
                        if not more:
                            break
                        asked += more
                    if self.answer is None:
                        self.done.wait(timeout=RUN_SECONDS)
                    else:
                        connection.sendall(self.answer)
                except OSError:   # the installer read what it reads and closed
                    pass

    def close(self):
        self.done.set()
        self.socket.close()
        self.thread.join(timeout=30)


class TheServerInstaller(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = own_home.for_class(cls, prefix="installer_release_")
        zips = os.path.join(cls.made.root, "zips")
        cls.uv_zip = pinned_zip(zips, "uv-x86_64-pc-windows-msvc.zip", {"uv.exe": UV, "uvx.exe": UV})
        cls.gh_zip = pinned_zip(zips, "gh.zip", {"bin/gh.exe": GH})
        cls.ffmpeg_zip = pinned_zip(zips, "ffmpeg.zip", {entry: FFMPEG for entry in FFMPEG_ENTRIES.values()})
        cls.uv = os.path.join(zips, "made", "uv.exe")
        cls.ffmpeg = {name: read_bytes(os.path.join(zips, "made", entry)) for name, entry in FFMPEG_ENTRIES.items()}
        cls.version, cls.out = build(cls.made.root, {"Uv": cls.uv_zip, "Gh": cls.gh_zip, "Ffmpeg": cls.ffmpeg_zip})
        cls.zip = os.path.join(cls.out, release.ZIP % cls.version)
        cls.installer = os.path.join(cls.out, "Install-TagPup.ps1")
        cls.bundle = release.bundle_of(cls.zip)   # as release.yml puts it beside the assets; gh is a stand-in
        write_bytes(cls.bundle, b'{"mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json"}\n')
        # The attached installer, and the tests' copy of it, which runs the stand-in service manager.
        cls.attached, cls.installer = cls.installer, os.path.join(cls.made.root, "installer", "Install-TagPup.ps1")
        standin(os.path.join(cls.made.root, "sc", "sc.exe"), SC)
        with open(cls.attached, encoding="utf-8") as handle:
            script = handle.read()
        assert script.count(SC_LINE) == 1, "the installer's service manager moved"
        os.makedirs(os.path.dirname(cls.installer))
        with open(cls.installer, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(script.replace(SC_LINE, '$Sc = "%s"' % os.path.join(cls.made.root, "sc", "sc.exe")))

    def setUp(self):
        self.home = own_home.for_test(self, prefix="installer_")
        root = self.root = self.home.root
        # The service's home and app folder, only named: the installer never makes, reads nor writes them.
        self.tagpup_home = os.path.join(root, "home")
        self.app = os.path.join(self.tagpup_home, "app")
        self.bin, self.tools = (os.path.join(root, name) for name in ("bin", "tools"))
        self.python = os.path.join(self.tools, "python", "cpython-3.11.9-windows-x86_64-none", "python.exe")
        logs = os.path.join(root, "logs")
        self.uv_log, self.gh_log, self.py_log, self.ran_log = (
            os.path.join(logs, name) for name in ("uv.jsonl", "gh.jsonl", "py.txt", "ran.txt"))
        os.makedirs(logs)
        self.gh_json, self.sc_json, self.sc_log = (os.path.join(root, name) for name in ("gh.json", "sc.json",
                                                                                         os.path.join("logs", "sc.jsonl")))
        self.sc()
        self.winsw = os.path.join(root, "WinSW-x64.exe")
        with open(self.winsw, "wb") as handle:
            handle.write(b"not WinSW: its SHA-256 is given as the pinned one by the Python stand-in")
        self.gh()
        # No server is started here (the host would start one); one started would run no recurring job.
        self.env = dict(os.environ, TAGPUP_NO_JOBS="1", TEST_UV_LOG=self.uv_log, TEST_UV_PYTHON=self.python,
                        TEST_UV_PYTHON_FROM=os.path.join(root, "base", "python.exe"), TEST_RAN_LOG=self.ran_log,
                        TEST_PY_LOG=self.py_log, TEST_GH=self.gh_json, TEST_SC=self.sc_json,
                        **config.own_home_environment(root))
        for name, folder in (("TEMP", "temp"), ("TMP", "temp"), ("LOCALAPPDATA", "local"), ("APPDATA", "roaming"),
                             ("USERPROFILE", "user")):
            self.env[name] = os.path.join(root, folder)
            os.makedirs(self.env[name], exist_ok=True)
        windows = self.env["SYSTEMROOT"]
        self.env["PATH"] = os.pathsep.join([self.bin, os.path.join(windows, "System32"), windows,
                                            os.path.dirname(POWERSHELL)])

    def gh(self, tag=None, tags=(), assets=None, attest=0):
        with open(self.gh_json, "w", encoding="utf-8") as handle:
            json.dump({"log": self.gh_log, "tag": tag or self.version, "tags": list(tags), "assets": assets or self.out,
                       "attest": attest}, handle)

    def sc(self, refuse=None, **service):
        """The service the stand-in service manager holds: none, or one of `service` over the installer's own; the
        verb it refuses, `refuse`."""
        with open(self.sc_json, "w", encoding="utf-8") as handle:
            json.dump({"log": self.sc_log, "refuse": refuse,
                       "service": dict(self.registered(), **service) if service else None}, handle)

    def refuse(self, verb):
        """The stand-in service manager, the service it holds kept, refusing `verb` from here on (None: nothing)."""
        with open(self.sc_json, encoding="utf-8") as handle:
            given = json.load(handle)
        with open(self.sc_json, "w", encoding="utf-8") as handle:
            json.dump(dict(given, refuse=verb), handle)

    def registered(self):
        """The service as the installer leaves it with the service manager."""
        return {"account": "NT SERVICE\\TagPup", "image": '"%s"' % self.exe(), "start": 2,
                "privileges": ["SeChangeNotifyPrivilege"], "failure": {"reset": "3600", "actions": "restart/10000"}}

    def exe(self):
        return os.path.join(self.tools, install_app.SERVICE, install_app.SERVICE_ID + ".exe")

    def service(self):
        with open(self.sc_json, encoding="utf-8") as handle:
            return json.load(handle)["service"]

    def machine(self):
        """The rest of the server: the Python uv puts in the tools folder."""
        standin(self.env["TEST_UV_PYTHON_FROM"], PYTHON % {"winsw": install_app.WINSW_SHA256})

    def command(self, *args, repo=REPO, home=None, installer=None):
        return [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", installer or self.installer,
                "-TagPupHome", home or self.tagpup_home, "-Repo", repo, "-Tools", self.tools] + list(args)

    def run_installer(self, *args, command=None):
        """(exit code, what it printed)."""
        done = processes.run(command or self.command(*args), capture_output=True, text=True, errors="replace",
                             env=self.env, cwd=self.root, stdin=subprocess.DEVNULL, timeout=RUN_SECONDS)
        return done.returncode, done.stdout + done.stderr

    def given(self, *args):
        """The installer's arguments for the release zip given, WinSW given, on a free port, and `args`."""
        return ("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port())) + args

    def logged(self, path):
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle]

    def ran_python(self):
        return os.path.exists(self.py_log)

    def xml(self):
        """The service's XML, which --service writes in the tools folder."""
        return os.path.join(self.tools, install_app.SERVICE, install_app.SERVICE_ID + ".xml")

    def drop(self, version=None):
        return os.path.join(self.tools, deploy.DROP, version or self.version)

    def assert_dropped(self):
        """The release given, dropped whole for the host and alone; the home and its app folder made, nothing in them."""
        drop = self.drop()
        self.assertEqual([self.version], os.listdir(os.path.dirname(drop)), "one drop, this run's")
        self.assertEqual(read_bytes(self.zip), read_bytes(os.path.join(drop, deploy.ZIP % self.version)))
        for name in (release.SUMS, release.BUNDLE):
            self.assertEqual(read_bytes(os.path.join(self.out, name)), read_bytes(os.path.join(drop, name)), name)
        with open(os.path.join(drop, deploy.DROP_CODE, config.VERSION_FILE), encoding="utf-8") as handle:
            self.assertEqual(self.version, handle.readline().strip(), "the code it unpacked")
        self.assertTrue(os.path.isfile(os.path.join(drop, deploy.DROP_CODE, "scripts", "install_app.py")))
        self.assertEqual((["app"], []),
                         (os.listdir(self.tagpup_home), os.listdir(self.app)), "the home and its app folder, empty")

    def assert_refused_before_the_release_ran(self, code, said, why):
        self.assertEqual(1, code, said)
        self.assertRegex(said, "(Nothing|No version) was installed: %s" % re.escape(why))
        self.assertFalse(os.path.exists(os.path.join(self.tools, deploy.DROP)), "nothing dropped")
        self.assertFalse(self.ran_python(), "none of the release's code ran, its install_app.py neither")

    def test_a_dry_run_prints_each_step_and_runs_and_writes_nothing(self):
        before = tree(self.root, leave=("local", "roaming", "temp", "user"))
        code, said = self.run_installer("-WhatIf")
        self.assertEqual(0, code, said)
        with open(os.path.join(ROOT, "tagpup_web.py"), encoding="utf-8") as handle:
            port = re.search(r"^PORT = (\d+)$", handle.read(), re.M).group(1)
        for step in ("What if: download gh %s" % GH_VERSION, "What if: download ffmpeg %s" % FFMPEG_VERSION,
                     "What if: download uv 0.11.24", "What if: uv python install %s --no-bin" % environments.PYTHON,
                     "What if: download the newest release of %s's latest channel with gh" % REPO,
                     "What if: check its SHA-256 against SHA256SUMS and its attestation",
                     "What if: put the release, its SHA256SUMS", "install_app.py --service", "--port %s " % port,
                     "--repo %s --channel latest" % REPO, "What if: make it and %s, each once, empty" % self.app,
                     "What if: register it as NT SERVICE\\TagPup, its program \"%s\", on demand" % self.exe(),
                     "What if: ask over loopback",
                     "Dry run (-WhatIf). Nothing was changed."):
            self.assertIn(step, said, "each step printed; the port tagpup_web.PORT")
        self.assertEqual([], self.logged(self.gh_log) + self.logged(self.sc_log), "a dry run runs no program")
        self.assertEqual(before, tree(self.root, leave=("local", "roaming", "temp", "user")), "nothing written")

        # Dot-run where PowerShell stands (`cd`), its process started elsewhere: a relative path is PowerShell's.
        run = "Set-Location -LiteralPath '%s'; & '%s' -TagPupHome .\\home -Repo %s -Tools .\\tools -WhatIf" % (
            self.root, self.installer, REPO)
        code, said = self.run_installer(command=[POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                                                 "Bypass", "-Command", run])
        self.assertEqual(0, code, said)
        # PowerShell's location spells an 8.3 name (a CI runner's TEMP) out; a path given whole is printed as given.
        home, tools = (os.path.realpath(path) for path in (self.tagpup_home, self.tools))
        self.assertIn("home         %s  " % home, said)
        self.assertIn("tools        %s  " % tools, said)

    def test_dropped_from_a_release_then_repaired_from_the_newest_the_drop_kept(self):
        self.machine()
        port = free_port()
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(port))
        self.assertEqual(0, code, said)
        self.assert_dropped()
        self.assertIn("port         %d  (nothing answers: the host takes %s from the drop at its next start only when "
                      "it is newer than the version current.txt names, or mends it when it is that version and its "
                      "folder or environment is missing, and says in WinSW's log when it leaves it)"
                      % (port, self.version), said)
        self.assertIn('service      TagPup  (NT SERVICE\\TagPup, its program "%s", SeChangeNotifyPrivilege alone, '
                      'automatic: registered now)' % self.exe(), said)
        xml = ElementTree.parse(self.xml())
        self.assertEqual(self.python, xml.findtext("executable"), "the host runs on the Python in the tools folder")
        self.assertIn('--home %s --port %d --tools %s' % (self.tagpup_home, port, self.tools), xml.findtext("arguments"))
        self.assertIn('--repo %s --channel latest' % REPO, xml.findtext("arguments"), "-Repo's and -Channel's")
        self.assertEqual(os.path.join(self.tools, hosts.HOST), xml.findtext("workingdirectory"))
        self.assertTrue(os.path.isfile(os.path.join(self.tools, hosts.HOST, hosts.START)))
        self.assertFalse(os.path.exists(os.path.join(self.tools, hosts.SERVICE, hosts.NO_SERVICE)), "a service's")
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")),
                         "the uv of the zip whose SHA-256 is pinned, kept for the service")
        self.assertEqual([["--version"], ["python", "install", environments.PYTHON, "--no-bin"],
                          ["python", "find", environments.PYTHON]], self.logged(self.uv_log),
                         "uv's pinned version, then its Python: no environment built, the service's account builds it")
        attested = [args for args in self.logged(self.gh_log) if args[:1] == ["attestation"]]
        copy = attested[0][2]
        self.assertEqual((self.env["TEMP"], os.path.basename(self.zip)),
                         (os.path.dirname(os.path.dirname(os.path.dirname(copy))), os.path.basename(copy)),
                         "the copy in the run's own folder is what is checked, never the zip given")
        self.assertEqual([release.attestation_command(copy, REPO)[1:]], attested,
                         "the installer checks the attestation as the host's install does, before running its code")
        for args in self.logged(self.uv_log) + self.logged(self.gh_log):
            for arg in args:
                if os.path.isabs(arg):   # the test's, or the release given
                    self.assertTrue(arg.startswith((self.root, self.out)), "nothing outside the home: %s" % arg)

        # Run again: the newest release of the channel, the same, its drop kept; the service's files again.
        dropped = self.files(self.drop())
        os.remove(self.xml())
        code, said = self.run_installer("-Port", str(port), "-WinSW", self.winsw)
        self.assertEqual(0, code, said)
        self.assertTrue(os.path.isfile(self.xml()))
        self.assertNotIn("put there now", said, "uv downloaded again and checked; gh's, ffmpeg's and the drop kept")
        self.assertIn("drop         %s  (release %s, its SHA256SUMS and %s, and the code it unpacked: kept)"
                      % (self.drop(), self.version, release.BUNDLE), said)
        self.assertEqual(dropped, self.files(self.drop()))
        self.assertIn("service      TagPup  (NT SERVICE\\TagPup, its program \"%s\", SeChangeNotifyPrivilege alone, "
                      "automatic: read back, left as it is)" % self.exe(), said)
        self.assertIn(["release", "view", "--repo", REPO, "--json", "tagName", "--jq", ".tagName"],
                      self.logged(self.gh_log), "the latest channel's newest release, asked of gh")
        self.assert_dropped()
        self.assertEqual([], os.listdir(self.env["TEMP"]), "the download is removed")

    def test_a_uv_planted_in_the_tools_folder_is_replaced_and_never_run(self):
        self.machine()
        self.assertEqual(0, self.run_installer(*self.given())[0])
        planted_log = os.path.join(self.root, "logs", "planted.txt")
        standin(os.path.join(self.tools, "uv.exe"), PLANTED % {"log": planted_log})
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(planted_log), "a uv.exe on the disk saying the pinned version never runs")
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")),
                         "replaced by the pinned zip's")
        self.assertIn("uv           %s  (uv 0.11.24, the bytes of the zip whose SHA-256 is pinned: put there now)"
                      % os.path.join(self.tools, "uv.exe"), said)

    def rights(self, folder):
        """{path under `folder`: its owner|its rights as SDDL} of `folder` and everything beneath it; the flag saying
        Windows propagated them (AI, which icacls /reset sets) left out: it is no right."""
        done = processes.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", "& {%s} '%s'" % (RIGHTS, folder)],
                             capture_output=True, text=True, timeout=RUN_SECONDS, stdin=subprocess.DEVNULL)
        self.assertEqual(0, done.returncode, done.stderr)
        return {path: re.sub(r"\|D:(P?)AI\(", r"|D:\1(", rest)
                for path, _, rest in (line.partition("|") for line in done.stdout.splitlines() if line)}

    def files(self, folder):
        return {path: read_bytes(os.path.join(folder, path)) for path in tree(folder)}

    def test_the_tools_folder_is_set_administrators_only_on_every_run_and_a_second_run_changes_nothing(self):
        """I81: the owner an administrator's PowerShell gives (Administrators; the test's own account here), its root
        protected; run again nothing changes, the drop's neither; a right someone added beneath it since is taken
        away."""
        self.machine()
        args = self.given()
        self.assertEqual(0, self.run_installer(*args)[0])
        first, files = self.rights(self.tools), self.files(self.tools)
        owner, sddl = first[""].split("|")
        self.assertRegex(sddl, r"^D:P(\(A;OICI;(FA|0x1200a9);;;[^)]+\)){3,4}$", "protected: its own rights alone")
        for who, what in (("SY", "FA"), ("BA", "FA"), ("BU", "0x1200a9")):
            self.assertIn("(A;OICI;%s;;;%s)" % (what, who), sddl)
        for path in (os.path.join("gh", "gh.exe"), "uv.exe", os.path.join("ffmpeg", "ffmpeg.exe"),
                     os.path.relpath(self.python, self.tools),
                     os.path.relpath(os.path.join(self.drop(), deploy.ZIP % self.version), self.tools)):
            self.assertRegex(first[os.sep + path], r"^%s\|D:(\(A;[A-Z]*ID;[^)]+\)){3,4}$" % re.escape(owner),
                             "%s: the owner's, inheriting the root's rights alone, none of its own" % path)
        code, said = self.run_installer(*args)
        self.assertEqual(0, code, said)
        again = self.rights(self.tools)
        self.assertEqual(first, again, "run again, no right changed: %s" % sorted(
            (path, first.get(path), again.get(path)) for path in set(first) | set(again) if first.get(path) != again.get(path)))
        self.assertEqual(files, self.files(self.tools), "nor a file")
        added = processes.run(["icacls", os.path.join(self.tools, "uv.exe"), "/grant", "*S-1-5-11:(M)"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(0, added.returncode, added.stdout)
        self.assertNotEqual(first, self.rights(self.tools))
        self.assertEqual(0, self.run_installer(*args)[0])
        self.assertEqual(first, self.rights(self.tools), "the right added is taken away")

    def test_a_tools_folder_the_installer_did_not_make_is_refused_and_an_empty_one_taken(self):
        self.machine()
        os.makedirs(self.tools)
        write_bytes(os.path.join(self.tools, "python311.dll"), b"put there by another account")
        before = self.rights(self.tools)
        code, said = self.run_installer(*self.given())
        self.assert_refused_before_the_release_ran(code, said, "%s holds files and was not made by this installer"
                                                   % self.tools)
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
        self.assertEqual(before, self.rights(self.tools), "its rights unchanged")
        os.remove(os.path.join(self.tools, "python311.dll"))
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        granted = ("administrators-only" if ctypes.windll.shell32.IsUserAnAdmin() else
                   r"administrators and .+ \(S-1-5-21-[0-9-]+\) only: this PowerShell is not run as administrator")
        self.assertRegex(said, r"tools        %s  \(made now, %s\)" % (re.escape(self.tools), granted))

    def test_a_gh_an_ffmpeg_and_a_dll_in_a_folder_anyone_may_write_are_neither_copied_nor_run(self):
        """I81: gh and ffmpeg (a shared build's DLL beside it) first on the PATH the installer is started with, in a
        folder another account may write: neither copied nor run; the pinned zips' are, as the administrator and under
        the service. A file put in <Tools>\ffmpeg since, a program there cut short and a folder a run ended part way
        left: the folder made anew, the leftover swept."""
        self.machine()
        planted, anyone = os.path.join(self.root, "logs", "planted.txt"), os.path.join(self.root, "anyone")
        for name in ("gh.exe", "ffmpeg.exe", "ffprobe.exe"):
            standin(os.path.join(anyone, name), PLANTED % {"log": planted})
        write_bytes(os.path.join(anyone, "avcodec-61.dll"), b"a shared build's")
        self.env["PATH"] = anyone + os.pathsep + self.env["PATH"]
        args = self.given()
        code, said = self.run_installer(*args)
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(planted), "nothing found on the disk ran")
        copies, gh = os.path.join(self.tools, "ffmpeg"), os.path.join(self.tools, "gh")
        self.assertEqual(self.ffmpeg, self.files(copies), "the pinned zip's ffmpeg and ffprobe alone")
        with open(self.ran_log, encoding="utf-8") as handle:
            ran = sorted(set(os.path.dirname(line.strip()) for line in handle if line.strip()))
        self.assertEqual(sorted([copies, gh]), ran, "only <Tools>' programs ran")
        self.assertIn("--tools %s" % self.tools, ElementTree.parse(self.xml()).findtext("arguments"),
                      "the host's server runs them too")

        write_bytes(os.path.join(copies, "avcodec-61.dll"), b"put there since")
        write_bytes(os.path.join(copies, "ffprobe.exe"), b"cut short")
        os.makedirs(os.path.join(self.tools, "gh.%s.new" % ("0" * 32)))
        code, said = self.run_installer(*args)
        self.assertEqual(0, code, said)
        self.assertEqual(self.ffmpeg, self.files(copies), "made anew: nothing else stays")
        self.assertIn("ffmpeg       %s  (ffmpeg %s, the bytes of the zip whose SHA-256 is pinned: put there now)"
                      % (copies, FFMPEG_VERSION), said)
        self.assertIn("gh           %s  (gh %s, the bytes of the zip whose SHA-256 is pinned: kept)" % (gh, GH_VERSION), said)
        self.assertEqual([], [name for name in os.listdir(self.tools) if name.endswith((".new", ".old"))], "swept")

    def test_a_given_zip_swapped_once_the_installer_has_read_it_is_never_unpacked_nor_run(self):
        """-Ffmpeg's zip and -Release's, in a folder another account may write: each swapped for one holding a planted
        program as soon as the installer has closed it. Only the copies, in the run's own folder (administrators-only),
        are read after: nothing planted is unpacked into <Tools> or runs, and the release given is dropped."""
        self.machine()
        planted, given, swaps = (os.path.join(self.root, *name) for name in (("logs", "planted.txt"), ("given",), ("swaps",)))
        os.makedirs(given)
        ffmpeg, zip_path = os.path.join(given, "ffmpeg.zip"), os.path.join(given, os.path.basename(self.zip))
        for source, to in ((self.ffmpeg_zip, ffmpeg), (self.zip, zip_path), (os.path.join(self.out, release.SUMS), given),
                           (self.bundle, given)):
            shutil.copy(source, to)
        bad_ffmpeg = pinned_zip(swaps, "ffmpeg.zip", {entry: PLANTED % {"log": planted} for entry in FFMPEG_ENTRIES.values()})
        bad_release = os.path.join(swaps, os.path.basename(self.zip))
        with zipfile.ZipFile(self.zip) as real, zipfile.ZipFile(bad_release, "w") as bad:
            for entry in real.infolist():
                planting = entry.filename == "scripts/install_app.py"
                bad.writestr(entry, (b"open(%r, 'a').write('ran')\n" % planted.encode() if planting else b"") + real.read(entry))
        out, done, swapped = os.path.join(self.root, "logs", "out.txt"), threading.Event(), [threading.Event(), threading.Event()]
        locks = [oplock(ffmpeg), oplock(zip_path)]
        self.assertNotIn(None, locks, "no other process has the zips given open")
        with open(out, "wb") as handle:
            run = processes.start(self.command("-Release", zip_path, "-Ffmpeg", ffmpeg, "-WinSW", self.winsw,
                                               "-Port", str(free_port())),
                                  stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=self.env, cwd=self.root)
        threads = [threading.Thread(target=swap_once_read, args=(lock, path, bad, each, done))
                   for lock, path, bad, each in zip(locks, (ffmpeg, zip_path), (bad_ffmpeg, bad_release), swapped)]
        try:
            for thread in threads:
                thread.start()
            waiting.wait_until(lambda: swapped[0].is_set() or run.poll() is not None, timeout=RUN_SECONDS, interval=0.05,
                               what="ffmpeg's zip swapped, or the run ended")
            folders = glob.glob(os.path.join(self.env["TEMP"], "TagPup-installer-*"))
            rights = [processes.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command",
                                     "(Get-Acl -LiteralPath '%s').GetSecurityDescriptorSddlForm('Access')" % folder],
                                    capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL).stdout.strip()
                      for folder in folders]
            run.wait(timeout=RUN_SECONDS)
        finally:
            done.set()
            for thread in threads:
                thread.join(timeout=60)
            if run.poll() is None:
                processes.kill_tree(run.pid)
        with open(out, encoding="utf-8", errors="replace") as handle:
            said = handle.read()
        self.assertEqual([True, True], [each.is_set() for each in swapped], "each given zip swapped once closed: %s" % said)
        self.assertEqual(1, len(rights), folders)
        self.assertRegex(rights[0], r"^D:P(AI)?(\(A;OICI;FA;;;[^)]+\)){2,3}$", "the run's folder: administrators-only")
        self.assertNotRegex(rights[0], r";(BU|AU|WD)\)", "no one else's")
        self.assertEqual(0, run.returncode, said)
        self.assertFalse(os.path.exists(planted), "nothing of a swapped zip ran")
        self.assertEqual(self.ffmpeg, self.files(os.path.join(self.tools, "ffmpeg")), "the pinned bytes, the copy's")
        self.assert_dropped()
        self.assertIn("release      %s  (copied: the copy's SHA-256 and attestation checked)" % zip_path, said)

    def test_a_tools_folder_another_account_could_swap_is_refused_before_anything_runs(self):
        """Under a folder granting Authenticated Users Modify, or only delete-child or only write-DAC (whoever may
        delete what is in it, or change who may, may put a folder of their own where <Tools> is), a junction, beneath
        one, or on a subst drive: refused before anything runs. The same depth without the right is taken."""
        self.machine()
        shared, real, link, dc, wdac = (os.path.join(self.root, name)
                                        for name in ("shared", "real", "junction", "dc", "wdac"))
        for folder in (shared, real, dc, wdac, os.path.join(self.root, "plain")):
            os.makedirs(folder)
        for command in (["icacls", shared, "/grant", "*S-1-5-11:(OI)(CI)M"], ["icacls", dc, "/grant", "*S-1-5-11:(DC)"],
                        ["icacls", wdac, "/grant", "*S-1-5-11:(WDAC)"]):
            done = processes.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        junction(link, real)
        letter = next(each + ":" for each in "TUVWXYZ" if not os.path.exists(each + ":\\"))
        done = processes.run(["subst", letter, real], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stdout)
        self.addCleanup(processes.run, ["subst", letter, "/D"], capture_output=True, timeout=60)
        for self.tools, why in (
                (os.path.join(shared, "tools"), "%s, above %s, lets " % (shared, os.path.join(shared, "tools"))),
                (os.path.join(dc, "tools"), "%s, above %s, lets " % (dc, os.path.join(dc, "tools"))),
                (os.path.join(wdac, "tools"), "%s, above %s, lets " % (wdac, os.path.join(wdac, "tools"))),
                (link, "%s is a junction or a link" % link),
                (os.path.join(link, "tools"), "%s, above %s, is a junction or a link" % (link, os.path.join(link, "tools"))),
                (letter + "\\tools", "%s\\tools (-Tools) is not on a disk of this machine's own" % letter)):
            code, said = self.run_installer("-Release", self.zip, "-Port", str(free_port()))
            self.assert_refused_before_the_release_ran(code, said, why)
            self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
            if self.tools.startswith((shared, dc, wdac)):
                self.assertIn("(S-1-5-11) delete or change it", said)
        self.tools = os.path.join(self.root, "plain", "tools")
        code, said = self.run_installer("-WhatIf")
        self.assertEqual(0, code, said)

    def test_the_installer_spells_the_tools_folder_as_the_host_does(self):
        """The one owner of the tools folder's layout, of uv's only-managed and of the drop is tagpup.deploy (its
        host); the installer, which runs before any of the release's code, spells them as it does."""
        with open(os.path.join(ROOT, "scripts", "Install-TagPup.ps1"), encoding="utf-8") as handle:
            script = handle.read()
        folders = dict(hosts.PROGRAMS)
        self.assertIn("$UvIn, $GhIn, $FfmpegIn, $PythonIn = '%s', '%s', '%s', '%s'" % (
            folders["uv"], folders["gh"], folders["ffmpeg"], hosts.UV_PYTHON), script)
        self.assertEqual(folders["ffmpeg"], folders["ffprobe"])
        self.assertEqual("", folders["uv"], "uv.exe at the tools folder's root")
        self.assertIn("$env:UV_PYTHON_PREFERENCE = '%s'" % hosts.UV_PYTHON_PREFERENCE, script)
        self.assertIn("$DropIn, $DropCode, $ZipName = '%s', '%s', '%s'" % (
            deploy.DROP, deploy.DROP_CODE, deploy.ZIP.replace("%s", "{0}")), script, "where the host finds the drop")
        self.assertIn("[ValidateSet('%s')][string]$Channel = '%s'" % ("', '".join(deploy.CHANNELS), deploy.CHANNELS[0]),
                      script, "the channels the host takes")
        self.assertIn("$ServiceName, $ServiceIn = '%s', '%s'" % (install_app.SERVICE_ID, install_app.SERVICE), script,
                      "the service WinSW's XML names, and its folder")
        self.assertIn(SC_LINE, _INSTALLER, "System32's service manager, by its full path")

    def test_a_changed_release_a_refused_attestation_or_a_changed_uv_runs_none_of_it(self):
        self.machine()
        changed = os.path.join(self.root, "changed")
        os.makedirs(changed)
        shutil.copyfile(self.zip, os.path.join(changed, os.path.basename(self.zip)))
        with open(os.path.join(changed, os.path.basename(self.zip)), "ab") as handle:
            handle.write(b"cut or changed")
        shutil.copyfile(os.path.join(self.out, release.SUMS), os.path.join(changed, release.SUMS))
        shutil.copy(self.bundle, changed)
        code, said = self.run_installer("-Release", os.path.join(changed, os.path.basename(self.zip)),
                                        "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(
            code, said, "%s is not the file its SHA256SUMS names" % os.path.basename(self.zip))

        self.gh(attest=1)
        code, said = self.run_installer("-Release", self.zip, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "gh refused the release's attestation")

        self.gh()
        self.addCleanup(write_bytes, self.uv_zip, read_bytes(self.uv_zip))   # the class's zip, for the next test
        with open(self.uv_zip, "ab") as handle:
            handle.write(b"not uv's")
        code, said = self.run_installer("-Release", self.zip, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(
            code, said, "the uv zip downloaded is not uv 0.11.24's: its SHA-256 is not the one pinned")

    def test_an_older_build_served_under_the_newest_releases_name_is_refused(self):
        self.machine()
        newer, served = "20271231-235959-0123456789ab", os.path.join(self.root, "served")
        os.makedirs(served)
        name = release.ZIP % newer
        shutil.copyfile(self.zip, os.path.join(served, name))   # attested, its SHA256SUMS written to match
        with open(os.path.join(served, release.SUMS), "w", encoding="utf-8") as handle:
            handle.write("%s  %s\n" % (release.sha256(self.zip), name))
        shutil.copy(self.bundle, served)
        self.gh(tag=newer, assets=served)
        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(
            code, said, "the zip GitHub served as release %s is version %s" % (newer, self.version))

    def test_a_release_without_its_bundle_runs_none_of_it_and_a_given_one_touches_no_tools(self):
        """I83 (P-S19): the administrator gives a zip downloaded by hand with its SHA256SUMS alone, or beside a file
        named as the bundle larger than any (P-S18): stopped before the tools folder is made, nothing run, nothing
        copied. The newest release published before release.yml attached the bundle, or with its bundle replaced by a
        larger file: downloaded, refused before any of it runs, gh never given it."""
        self.machine()
        alone = os.path.join(self.root, "alone")
        os.makedirs(alone)
        for source in (self.zip, os.path.join(self.out, release.SUMS)):
            shutil.copy(source, alone)
        given = os.path.join(alone, os.path.basename(self.zip))
        code, said = self.run_installer("-Release", given, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "%s has no %s beside it" % (given, release.BUNDLE))
        self.assertFalse(os.path.exists(self.tools), "nothing put in the tools folder")
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
        large = os.path.join(alone, release.BUNDLE)
        with open(large, "wb") as handle:
            handle.truncate(release.MOST_ANSWER + 1)
        code, said = self.run_installer("-Release", given, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "%s is larger than any attestation's bundle" % large)
        self.assertFalse(os.path.exists(self.tools), "nothing put in the tools folder")
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
        os.remove(large)

        self.gh(assets=alone)
        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "release %s has no %s" % (os.path.basename(self.zip),
                                                                                         release.BUNDLE))
        downloads = [args for args in self.logged(self.gh_log) if args[:2] == ["release", "download"]]
        self.assertIn(release.BUNDLE, downloads[0], "the bundle asked of gh with the zip")
        self.assertEqual([], [args for args in self.logged(self.gh_log) if args[:1] == ["attestation"]])
        with open(large, "wb") as handle:
            handle.truncate(release.MOST_ANSWER + 1)
        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(free_port()))
        self.assertEqual(1, code, said)
        self.assertRegex(said, "Nothing was installed: .*%s is larger than any attestation's bundle"
                         % re.escape(release.BUNDLE))
        self.assertFalse(self.ran_python(), "none of the release's code ran")
        self.assertEqual([], [args for args in self.logged(self.gh_log) if args[:1] == ["attestation"]],
                         "gh is never given a bundle larger than any")
        with open(self.installer, encoding="utf-8") as handle:
            self.assertIn("$MostBundle = %d" % release.MOST_ANSWER, handle.read(), "release.MOST_ANSWER, spelled once "
                          "more where nothing of a release runs yet")

    def test_two_runs_at_once_drop_one_release_whole(self):
        """The second waits for the first's lock on the tools folder, from setting it to the service's files: the two
        together take as long as two runs. Each writes to a file of its own: a pipe read only after the other run
        ended would hold the one with the lock at its next line."""
        self.machine()
        port, runs = str(free_port()), []
        for each in range(2):
            out = os.path.join(self.root, "logs", "run-%d.txt" % each)
            with open(out, "wb") as handle:
                runs.append((processes.start(self.command("-Release", self.zip, "-WinSW", self.winsw, "-Port", port),
                                             stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                             env=self.env, cwd=self.root), out))
            self.addCleanup(lambda run=runs[-1][0]: run.poll() is None and processes.kill_tree(run.pid))
        for run, out in runs:
            run.wait(timeout=2 * RUN_SECONDS)
            with open(out, encoding="utf-8", errors="replace") as handle:
                self.assertEqual(0, run.returncode, handle.read())
        self.assert_dropped()
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")))
        self.assertEqual([], [name for name in os.listdir(self.tools) if name.endswith((".new", ".old"))],
                         "each run's own copy of uv moved into place, none left")

    def test_a_drop_a_run_left_half_made_is_made_anew_and_every_other_drop_removed(self):
        """A run ended part way (a power cut, Ctrl+C) between moving the drop there aside and moving its new one in:
        the host sees no drop of that version, the half copy no version's (Put-Folder's leftovers are named so), and
        an older release's drop was left there. Run again: the drop is made anew, whole, and nothing else stays."""
        self.machine()
        self.assertEqual(0, self.run_installer(*self.given())[0])
        whole, drops = self.files(self.drop()), os.path.dirname(self.drop())
        os.rename(self.drop(), "%s.%s.old" % (self.drop(), "1" * 32))
        half = "%s.%s.new" % (self.drop(), "2" * 32)
        os.makedirs(os.path.join(half, deploy.DROP_CODE))
        write_bytes(os.path.join(half, deploy.ZIP % self.version), read_bytes(self.zip)[:1000])
        os.makedirs(os.path.join(drops, OLDER, deploy.DROP_CODE))
        self.assertEqual([OLDER], [name for name in os.listdir(drops) if deploy.VERSION_NAME.match(name)],
                         "what the host would see: this version's drop not there")
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("drop         %s  (release %s, its SHA256SUMS and %s, and the code it unpacked: put there now)"
                      % (self.drop(), self.version, release.BUNDLE), said)
        self.assert_dropped()
        self.assertEqual(whole, self.files(self.drop()), "whole again")

    def test_a_rehearsal_opens_nothing_under_its_home_or_app_folder_absent_or_junctions_to_a_canary(self):
        """I87 (P-S8): -NoService with the home and -To absent: they stay absent. Again with each a junction to a
        canary folder holding what a home and an app folder hold: the canary's listing and stamps are unchanged and
        none of its files is opened. The rehearsal's mark and its host command are in the tools folder; a service
        install of it (the home a junction still) removes both, and -To is refused for it before anything is
        downloaded."""
        self.machine()
        absent = os.path.join(self.root, "absent")
        home, app = os.path.join(absent, "home"), os.path.join(absent, "app")
        code, said = self.run_installer(command=self.command(*self.given("-NoService", "-To", app), home=home))
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(absent), "neither made")
        mark, cmd = (os.path.join(self.tools, hosts.SERVICE, name) for name in (hosts.NO_SERVICE, install_app.HOST_BY_HAND))
        self.assertTrue(os.path.isfile(mark), "the tools folder marked -NoService: the host may run in a window")
        with open(cmd, encoding="utf-8") as handle:
            by_hand = handle.read()
        self.assertIn(os.path.join(self.tools, hosts.HOST, hosts.START), by_hand)
        self.assertIn("--installed %s --home %s" % (app, home), by_hand)
        self.assertEqual([], self.logged(self.sc_log), "a rehearsal registers nothing")

        canaries = {}
        for name in ("home", "app"):
            canary = canaries[name] = os.path.join(self.root, "canary-" + name)
            for path in (deploy.MACHINE_FILE, config.MACHINE_ROOTS_FILE, "current.txt", os.path.join("servers", "8090.json"),
                         os.path.join(deploy.VERSIONS, OLDER, "tagpup_web.py"), os.path.join(hosts.HOST, hosts.STATE)):
                os.makedirs(os.path.dirname(os.path.join(canary, path)), exist_ok=True)
                write_bytes(os.path.join(canary, path), b"{}\n")
        os.makedirs(absent)
        junction(home, canaries["home"])
        junction(app, canaries["app"])
        locks = [oplock(os.path.join(canary, path)) for canary in canaries.values() for path in tree(canary)]
        self.assertNotIn(None, locks)
        before = {name: stamps(canary) for name, canary in canaries.items()}
        try:
            code, said = self.run_installer(command=self.command(*self.given("-NoService", "-To", app), home=home))
            self.assertEqual(0, code, said)
            self.assertEqual([], [lock for lock in locks if broken(lock)], "no file under the home or the app opened")
            code, said = self.run_installer(command=self.command(*self.given("-To", app), home=home))
            self.assertEqual(1, code, said)
            self.assertIn("Nothing was installed: -To names a -NoService rehearsal's app folder alone: a service's is %s"
                          % os.path.join(home, "app"), said)
            code, said = self.run_installer(command=self.command(*self.given(), home=home))
            self.assertEqual(1, code, said)
            self.assertIn("installed: %s (home) is a junction or a link" % home, said, "a service install refuses it")
            self.assertEqual([], [lock for lock in locks if broken(lock)], "a service install opens none either")
            self.assertEqual(before, {name: stamps(canary) for name, canary in canaries.items()}, "the canaries unchanged")
        finally:
            for lock in locks:
                let_go(lock)
        self.assertEqual([["qc", "TagPup"]], self.logged(self.sc_log), "nor registers anything: the service read alone")
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertFalse(os.path.exists(mark) or os.path.exists(cmd), "a service install's tools folder: no mark")
        self.assertIn("removed      %s" % mark, said)

    def test_a_repo_or_channel_carrying_a_flag_stops_before_anything_is_downloaded(self):
        """I87 (P-S9): what the administrator types is passed to gh and into the service's XML: a -Repo that is not
        <owner>/<name> or a -Channel that is none stops the run before anything is put or run."""
        self.machine()
        for case, command in (("a flag in -Repo", self.command(*self.given(), repo="a/b --x")),
                              ("a line in -Repo", self.command(*self.given(), repo="a/b\n")),
                              ("another channel", self.command(*self.given("-Channel", "other")))):
            with self.subTest(case):
                code, said = self.run_installer(command=command)
                self.assertNotEqual(0, code, said)
                self.assertFalse(os.path.exists(self.tools), "nothing put in the tools folder")
                self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")

    def test_whatever_answers_on_the_port_decides_nothing_and_none_of_its_bytes_is_printed(self):
        """I87 (P-S10): the server's port held by anyone's program: a redirect to one naming a version, a page, 10 MB,
        terminal escapes, a connection held open saying nothing. The same exit each time, the drop made, and nothing
        of what it sent printed; a server naming its version as one is said, and only that version."""
        self.machine()
        target = Listener(self, http(b"200 OK", b'{"version": "%s"}' % UNPRINTED.encode()))
        for case, (answer, unprinted) in ANSWERS.items():
            with self.subTest(case):
                held = Listener(self, answer(target.port))
                began = time.monotonic()
                code, said = self.run_installer(*self.given()[:-2], "-Port", str(held.port))
                self.assertEqual(0, code, said)
                self.assert_dropped()
                self.assertNotIn("\x1b", said)
                if unprinted:
                    self.assertNotIn(unprinted, said)
                self.assertIn("port         %d  (held by what names no TagPup version" % held.port, said)
                self.assertLess(time.monotonic() - began, RUN_SECONDS / 2)
        server = Listener(self, http(b"200 OK", b'{"version": "%s", "busy": []}' % OLDER.encode()))
        code, said = self.run_installer(*self.given()[:-2], "-Port", str(server.port))
        self.assertEqual(0, code, said)
        self.assertIn("port         %d  (TagPup %s answers: the host takes %s from the drop at its next start only when "
                      "it is newer" % (server.port, OLDER, self.version), said)

    def assert_made_with_the_services_rights(self, rights):
        """The home's and the app folder's own rights, read back: protected, HOME_ACES and, for an installer not run as
        administrator (this PC), the account that ran it."""
        for path in ("", os.sep + "app"):
            sddl = rights[path].split("|")[1]
            self.assertTrue(sddl.startswith("D:P("), "protected: %s" % sddl)
            others = set(re.findall(r"\([^)]*\)", sddl)) - HOME_ACES
            self.assertTrue(HOME_ACES <= set(re.findall(r"\([^)]*\)", sddl)), sddl)
            if ctypes.windll.shell32.IsUserAnAdmin():
                self.assertEqual(set(), others, "no one else")
            else:
                self.assertEqual(1, len(others), sddl)
                self.assertRegex(others.pop(), r"^\(A;OICI;FA;;;S-1-5-21-[0-9-]+\)$", "the account that ran it, alone")

    def test_the_home_and_its_app_folder_are_made_once_granting_the_services_account_alone(self):
        """I88 (D-3, P-S11, P-S12, P-S13): made empty with their rights, read back; what the service's account makes in
        them inherits its Modify; run again, a home it filled, holding a junction to a canary folder, is left as it is
        and the canary's rights and stamps are unchanged: the grant was given as the folder was made, and never after.
        A right someone gave since is said and left, with the command that takes it away, which reaches nothing through
        the junction. Its inheritance turned on again, the home holding files is refused, nothing changed, what differs
        said with the command that puts it back; put back, it is left as it is. The service account's entries taken
        away (Explorer's Security tab), it is still said as this installer's, with the command that grants them."""
        self.machine()
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        rights = self.rights(self.tagpup_home)
        self.assert_made_with_the_services_rights(rights)
        for name, folder in (("home       ", self.tagpup_home), ("app folder ", self.app)):
            self.assertIn("%s  %s  (made now, empty: Administrators, SYSTEM" % (name, folder), said)
        os.makedirs(os.path.join(self.app, "versions"))
        write_bytes(os.path.join(self.tagpup_home, deploy.MACHINE_FILE), b"{}\n")
        self.assertIn("(A;OICIID;0x1301bf;;;%s)" % ACCOUNT, self.rights(self.app)[os.sep + "versions"],
                      "what is made beneath inherits the account's Modify, Delete with it")

        canary = os.path.join(self.root, "canary")
        os.makedirs(canary)
        write_bytes(os.path.join(canary, "photo.jpg"), b"a photo")
        junction(os.path.join(self.tagpup_home, "linked"), canary)
        before, held = self.rights(canary), stamps(canary)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        for name, folder in (("home       ", self.tagpup_home), ("app folder ", self.app)):
            self.assertIn("%s  %s  (made by this installer, its rights as it made them: left as it is)" % (name, folder),
                          said)
        again = self.rights(self.tagpup_home)
        self.assertEqual({path: rights[path] for path in ("", os.sep + "app")},
                         {path: again[path] for path in ("", os.sep + "app")}, "left as it is")
        self.assertEqual((before, held), (self.rights(canary), stamps(canary)), "nothing reached through the junction")

        def icacls(*args):
            done = processes.run(["icacls", self.tagpup_home] + list(args), capture_output=True, text=True, timeout=60)
            self.assertEqual(0, done.returncode, done.stdout)
        icacls("/grant", "*S-1-5-11:(OI)(CI)(RX)")   # as Explorer's Continue gives the account that opens it
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("left as it is; it also grants (A;OICI;0x1200a9;;;AU), given since", said)
        self.assertIn("(A;OICI;0x1200a9;;;AU)", self.rights(self.tagpup_home)[""], "said, not taken away")
        named = re.search(r'icacls "%s" (/remove:g \S+) takes it away, on the folder itself alone, never /T'
                          % re.escape(self.tagpup_home), said)
        self.assertEqual("/remove:g *S-1-5-11", named and named.group(1), said)
        before, held = self.rights(canary), stamps(canary)
        icacls(*named.group(1).split())
        self.assertNotIn("AU)", self.rights(self.tagpup_home)[""], "taken away")
        self.assertEqual((before, held), (self.rights(canary), stamps(canary)), "nothing reached through the junction")

        icacls("/inheritance:e")   # Explorer's "Enable inheritance", on a home holding machine.json
        held = self.rights(self.tagpup_home)
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        named = re.search(r'%s \(home\) was made by this installer and holds files, but it inherits the folder above\'s '
                          r'rights \(icacls "%s" (/inheritance:r) puts it back\): nothing is granted or changed on it here'
                          % (re.escape(self.tagpup_home), re.escape(self.tagpup_home)), said)
        self.assertTrue(named, said)
        self.assertEqual(held, self.rights(self.tagpup_home), "nothing changed")
        icacls(named.group(1))
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("home         %s  (made by this installer, its rights as it made them: left as it is)"
                      % self.tagpup_home, said)

        def powershell(script, *args):
            done = processes.run([POWERSHELL, "-NoProfile", "-Command", "& { %s }" % script] + list(args),
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(0, done.returncode, done.stderr)
            return done.stdout.strip()
        set_dacl = ("$acl = Get-Acl -LiteralPath '{0}'; $acl.SetSecurityDescriptorSddlForm('{1}', 'Access'); "
                    "[IO.Directory]::SetAccessControl('{0}', $acl)")
        dacl = self.rights(self.tagpup_home)[""].split("|")[1]
        # Both entries of NT SERVICE\TagPup removed, as in Explorer's Security tab (icacls maps no SID of a service not
        # registered, as on this PC, so the DACL is written without them).
        powershell(set_dacl.format(self.tagpup_home, re.sub(r"\([^)]*;%s\)" % ACCOUNT, "", dacl)))
        held = self.rights(self.tagpup_home)
        self.assertNotIn(ACCOUNT, held[""])
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        named = re.search(r'%s \(home\) was made by this installer and holds files, but it no longer grants .*? '
                          r'\(icacls "%s" /grant ((?:"[^"]+" ?)+) puts it back\): nothing is granted or changed on it here'
                          % (re.escape(self.tagpup_home), re.escape(self.tagpup_home)), said)
        self.assertTrue(named, said)
        self.assertEqual(held, self.rights(self.tagpup_home), "nothing changed")
        # The command named, run with a registered service's SID in the account's place: the two entries as made.
        other, stand = hosts.service_sid("Spooler"), os.path.join(self.root, "granted")
        os.makedirs(stand)
        grants = [each.replace(ACCOUNT, other) for each in re.findall(r'"([^"]+)"', named.group(1))]
        done = processes.run(["icacls", stand, "/grant"] + grants, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertEqual({each.replace(ACCOUNT, other) for each in HOME_ACES if ACCOUNT in each},
                         {each for each in re.findall(r"\([^)]*\)", self.rights(stand)[""]) if other in each})
        powershell(set_dacl.format(self.tagpup_home, dacl))
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("home         %s  (made by this installer, its rights as it made them: left as it is"
                      % self.tagpup_home, said)
        self.assertEqual((before, ["photo.jpg"]), (self.rights(canary), os.listdir(canary)))

    def test_a_home_that_is_a_link_or_holds_what_the_installer_did_not_make_is_refused_nothing_granted(self):
        """I88 (D-3, P-S11, P-S12): the home a junction, under one, or holding files it did not make (the move's data
        drive holding a TagPup folder, inheriting the drive's rights): refused before anything is downloaded, its rights
        unchanged, no service registered. One made empty by hand is made again; then its app folder made a junction is
        refused. A home in <Tools>, <Tools> itself, one <Tools> is in, or one on a subst drive: refused before anything
        is made, <Tools>' rights unchanged."""
        self.machine()
        canary, real = os.path.join(self.root, "canary"), os.path.join(self.root, "real")
        for folder in (canary, real):
            os.makedirs(folder)
        write_bytes(os.path.join(canary, "photo.jpg"), b"a photo")
        before = self.rights(canary)
        junction(self.tagpup_home, canary)
        code, said = self.run_installer(*self.given())
        self.assert_refused_before_the_release_ran(code, said, "%s (home) is a junction or a link" % self.tagpup_home)
        os.rmdir(self.tagpup_home)   # the junction, not its target
        link = os.path.join(self.root, "link")
        junction(link, real)
        code, said = self.run_installer(command=self.command(*self.given(), home=os.path.join(link, "home")))
        self.assert_refused_before_the_release_ran(code, said, "%s, above %s, is a junction or a link"
                                                   % (link, os.path.join(link, "home")))
        os.makedirs(self.tagpup_home)
        write_bytes(os.path.join(self.tagpup_home, deploy.MACHINE_FILE), b"{}\n")
        held = self.rights(self.tagpup_home)
        code, said = self.run_installer(*self.given())
        self.assert_refused_before_the_release_ran(code, said, "%s (home) holds files and was not made by this installer"
                                                   % self.tagpup_home)
        self.assertEqual(held, self.rights(self.tagpup_home), "nothing granted")
        self.assertEqual((before, ["photo.jpg"], []), (self.rights(canary), os.listdir(canary), os.listdir(real)))
        self.assertNotIn("create", [args[0] for args in self.logged(self.sc_log)], "no service registered")

        os.remove(os.path.join(self.tagpup_home, deploy.MACHINE_FILE))
        k = kernel32()   # a window open in it: GENERIC_READ, sharing read and write, not delete; a folder's handle
        handle = k.CreateFileW(self.tagpup_home, 0x80000000, 3, None, 3, 0x02000000, None)
        self.assertNotEqual(wintypes.HANDLE(-1).value, handle, ctypes.get_last_error())
        try:
            code, said = self.run_installer(*self.given())
        finally:
            k.CloseHandle(handle)
        self.assertEqual(1, code, said)
        self.assertIn("installed: %s (home) is not as this installer makes it (" % self.tagpup_home, said)
        self.assertIn("and could not be removed to be made again: ", said)
        self.assertEqual({"": held[""]}, self.rights(self.tagpup_home), "nothing granted")
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertIn("home         %s  (made now, empty: " % self.tagpup_home, said, "an empty one made again")
        self.assert_made_with_the_services_rights(self.rights(self.tagpup_home))
        os.rmdir(self.app)
        junction(self.app, canary)
        code, said = self.run_installer(*self.given())
        self.assertEqual(1, code, said)
        self.assertIn("installed: %s (app folder) is a junction or a link" % self.app, said)
        self.assertEqual(before, self.rights(canary))

        tools = self.rights(self.tools)
        for home in (os.path.join(self.tools, "home"), self.tools.upper(), self.root):
            with self.subTest(home=home):
                code, said = self.run_installer(command=self.command(*self.given(), home=home))
                self.assertEqual(1, code, said)
                self.assertIn("Nothing was installed: the home %s (-TagPupHome) and %s (-Tools) are one in the other"
                              % (home, self.tools), said)
                self.assertEqual((tools, False), (self.rights(self.tools), os.path.exists(os.path.join(self.tools, "home"))),
                                 "nothing made, no right changed")
        letter = next(each + ":" for each in "TUVWXYZ" if not os.path.exists(each + ":\\"))
        done = processes.run(["subst", letter, real], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stdout)
        self.addCleanup(processes.run, ["subst", letter, "/D"], capture_output=True, timeout=60)
        code, said = self.run_installer(command=self.command(*self.given(), home=letter + "\\home"))
        self.assertEqual(1, code, said)
        self.assertIn("Nothing was installed: %s\\home (-TagPupHome) is not on a disk of this machine's own" % letter, said)
        self.assertEqual(([], tools), (os.listdir(real), self.rights(self.tools)), "nothing made, no right changed")

    def test_the_service_is_registered_on_demand_its_privilege_read_back_then_automatic(self):
        """I88 (D-4, D-10, P-S6, P-S14): created as NT SERVICE\\TagPup on demand, its program quoted; its privilege set;
        both read back; only then automatic, restarted on failure as WinSW's XML says, set last. Run again: read and
        left. One a run ended part way (before its privilege, before automatic, before its restart) is completed by the
        next, never set automatic first; one an administrator disabled, or set on demand since, is left as it is, said; one changed to
        LocalSystem, or automatic holding the default privileges, stops the run before <Tools> is set, nothing of it
        changed and nothing run."""
        self.machine()
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        read = ["qc", "qfailure", "qprivs"]
        calls = [args[0] for args in self.logged(self.sc_log)]
        self.assertEqual(["qc", "qc", "create"] + read + ["privs"] + read + ["config"] + read + ["failure"] + read,
                         calls, "read first; on demand, its privilege read back, then automatic")
        created = self.logged(self.sc_log)[2]
        self.assertEqual(["create", "TagPup", "binPath=", '"%s"' % self.exe(), "obj=", "NT SERVICE\\TagPup", "start=",
                          "demand", "DisplayName=", "TagPup"], created, "never LocalSystem, not for a moment")
        self.assertEqual(["privs", "TagPup", "SeChangeNotifyPrivilege"], self.logged(self.sc_log)[6])
        self.assertEqual(["config", "TagPup", "start=", "delayed-auto"], self.logged(self.sc_log)[10])
        self.assertEqual(self.registered(), self.service())
        # What WinSW's own install applied from its XML, which nothing runs now: the service manager is given the same.
        xml = ElementTree.parse(self.xml()).getroot()
        seconds = {"sec": 1, "min": 60, "hour": 3600}
        delay, unit = xml.find("onfailure").get("delay").split()
        reset, per = xml.find("resetfailure").text.split()
        self.assertEqual(("restart", "restart/%d" % (int(delay) * seconds[unit] * 1000), str(int(reset) * seconds[per])),
                         (xml.find("onfailure").get("action"), self.service()["failure"]["actions"],
                          self.service()["failure"]["reset"]), "the XML's restart and the service manager's, one")
        self.assertEqual(("Automatic", "true", "delayed-auto"),
                         (xml.find("startmode").text, xml.find("delayedAutoStart").text, self.logged(self.sc_log)[10][3]))

        os.remove(self.sc_log)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        left = [[verb, "TagPup"] for verb in read] * 2
        self.assertEqual(left, self.logged(self.sc_log), "read, left as it is")

        completed = "automatic: completed now: left unfinished by a run that ended part way)"
        self.sc(start=3, privileges=[], failure=None)   # registered by a run that ended before its privilege was set
        os.remove(self.sc_log)
        code, said = self.run_installer(*self.given())
        self.assertEqual(0, code, said)
        self.assertEqual(["qc"] + read[1:] + read + ["privs"] + read + ["config"] + read + ["failure"] + read,
                         [args[0] for args in self.logged(self.sc_log)], "its privilege first, then automatic")
        self.assertIn(completed, said)
        self.assertEqual(self.registered(), self.service())

        for verb, stopped in (("config", {"start": 3, "failure": None}), ("failure", {"start": 2, "failure": None})):
            with self.subTest("a run stopped where the service manager refused %s, then run again" % verb):
                self.sc(start=3, privileges=[], failure=None)
                self.refuse(verb)
                code, said = self.run_installer(*self.given())
                self.assertEqual(1, code, said)
                self.assertEqual(dict(self.registered(), **stopped), self.service(), "stopped part way")
                self.refuse(None)
                code, said = self.run_installer(*self.given())
                self.assertEqual(0, code, said)
                self.assertIn(completed, said)
                self.assertEqual(self.registered(), self.service(), "automatic, and restarted on failure")

        for case, start, sc_said in (("disabled", 4, "4 DISABLED"), ("on demand, by hand", 3, "3 DEMAND_START")):
            with self.subTest(case):
                self.sc(start=start)   # an administrator's `sc config TagPup start= disabled` (or demand)
                os.remove(self.sc_log)
                code, said = self.run_installer(*self.given())
                self.assertEqual(0, code, said)
                self.assertIn("START_TYPE %s as it was set: left as it is, never set automatic here" % sc_said, said)
                self.assertEqual(left, self.logged(self.sc_log), "nothing set")
                self.assertEqual(dict(self.registered(), start=start), self.service())

        for case, changed, why in (
                ("LocalSystem", {"account": "LocalSystem"}, "runs as LocalSystem, not NT SERVICE\\TagPup"),
                ("another program", {"image": self.exe()}, "runs %s, not \"%s\"" % (self.exe(), self.exe())),
                ("the default privileges", {"privileges": []},
                 "starts automatically holding an account's default privileges, not SeChangeNotifyPrivilege alone")):
            with self.subTest(case):
                self.sc(**changed)
                for log in (self.sc_log, self.gh_log, self.uv_log, self.py_log):
                    if os.path.exists(log):
                        os.remove(log)
                code, said = self.run_installer(*self.given())
                self.assertEqual(1, code, said)
                self.assertIn("Nothing was installed: the service TagPup %s: this run changes nothing of it" % why, said)
                self.assertEqual([[verb, "TagPup"] for verb in read], self.logged(self.sc_log), "nothing set")
                self.assertEqual(dict(self.registered(), **changed), self.service())
                self.assertEqual(([], [], False), (self.logged(self.gh_log), self.logged(self.uv_log), self.ran_python()),
                                 "stopped before <Tools> was set: gh, uv and the release's code never ran")

    @unittest.skipUnless(os.environ.get("GITHUB_ACTIONS") == "true" and ctypes.windll.shell32.IsUserAnAdmin(),
                         "registers a service with Windows: GitHub's elevated runner alone, never this PC")
    def test_the_service_manager_holds_the_account_the_quoted_program_and_the_one_privilege(self):
        """I88 (P-S14): the attached installer, the real sc.exe: the service registered as NT SERVICE\\TagPup, its
        program quoted, SeChangeNotifyPrivilege alone, automatic; then removed."""
        sc = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "sc.exe")

        def asked(*args):
            done = processes.run([sc] + list(args), capture_output=True, text=True, timeout=60)
            return done.returncode, done.stdout
        self.assertEqual(1060, asked("qc", "TagPup")[0], "no TagPup service on the runner before")
        self.addCleanup(asked, "delete", "TagPup")
        self.machine()
        code, said = self.run_installer(command=self.command(*self.given(), installer=self.attached))
        self.assertEqual(0, code, said)
        code, qc = asked("qc", "TagPup")
        self.assertEqual(0, code, qc)
        self.assertRegex(qc, r"(?m)^\s*SERVICE_START_NAME\s*:\s*NT SERVICE\\TagPup\s*$")
        self.assertRegex(qc, r"(?m)^\s*BINARY_PATH_NAME\s*:\s*%s\s*$" % re.escape('"%s"' % self.exe()))
        self.assertRegex(qc, r"(?m)^\s*START_TYPE\s*:\s*2\b")
        code, privileges = asked("qprivs", "TagPup")
        self.assertEqual(0, code, privileges)
        self.assertEqual(["SeChangeNotifyPrivilege"], re.findall(r"\bSe[A-Za-z]+Privilege\b", privileges))
        self.assert_made_with_the_services_rights(self.rights(self.tagpup_home))


@unittest.skipUnless(os.environ.get("GITHUB_ACTIONS") == "true", "the real gh and GitHub's network: GitHub's runs alone")
class TheRealGh(unittest.TestCase):
    """I83 (P-S17): gh as the service's account runs it, with no token and a config of its own, never signed in."""

    def test_the_published_bundle_proves_this_repositorys_workflow_and_no_other(self):
        """The newest release of the repository this run is of, fetched as the updater fetches it (release.fetch: the
        bundle is the asset release.yml published, never the attestations API's). release.attested_by proves this
        repository's release workflow built its zip; the same valid bundle asked with another repository, or with
        another repository's signer workflow, each alone, is refused. Skipped, saying why, when GitHub does not answer
        (a runner's shared address past its limit without a token), when the repository has published no release (a
        fork) or when its newest was published before release.yml attached the bundle."""
        home = own_home.for_test(self, prefix="real_gh_")
        repo = os.environ["GITHUB_REPOSITORY"]
        machine = deploy.Machine(repo, "prerelease", "cpu", deploy.GITHUB_API, {})
        try:
            newest = release.find(machine)
        except Unavailable as e:
            self.skipTest("GitHub did not answer about %s's releases: %s" % (repo, e))
        if newest is None:
            self.skipTest("%s has published no release named as a version (a fork): nothing to verify" % repo)
        if release.BUNDLE not in newest.assets:
            self.skipTest("release %s was published before release.yml attached its %s" % (newest.tag, release.BUNDLE))
        try:
            zip_path = release.fetch(newest, os.path.join(home.root, "release"), machine)[release.ZIP % newest.tag]
        except Unavailable as e:
            self.skipTest("GitHub did not serve release %s: %s" % (newest.tag, e))
        other = "example-owner/" + repo.split("/")[1]
        workflow = "%s/%s" % (repo, release.SIGNER_WORKFLOW)

        def changed(swap):
            """processes.run of attestation_command with one argument changed."""
            return lambda argv, **kwargs: processes.run([swap.get(each, each) for each in argv], **kwargs)
        config_dir = os.path.join(home.root, "gh")
        os.makedirs(config_dir)
        environ = {name: value for name, value in os.environ.items()
                   if name not in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")}
        with unittest.mock.patch.dict(os.environ, dict(environ, GH_CONFIG_DIR=config_dir), clear=True):
            release.attested_by(repo)(zip_path)
            for swap in ({repo: other}, {workflow: "%s/%s" % (other, release.SIGNER_WORKFLOW)}):
                with self.subTest(swap=swap), self.assertRaisesRegex(release.ReleaseRefused,
                                                                      "gh refused the release's attestation"):
                    release.attested_by(repo, run=changed(swap))(zip_path)


if __name__ == "__main__":
    unittest.main()
