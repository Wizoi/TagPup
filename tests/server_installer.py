"""The server installer's tests' harness (scripts/Install-TagPup.ps1; docs/plans/server-install-and-updates.md, U6
and "The service installs itself"): a release built from this checkout, the stand-ins it runs, and `Installer`,
the scratch home of each test with the helpers that run the installer and read what it left. No test of its
own: test_the_server_installer_runs_once_from_a_verified_release,
test_the_server_installer_repairs_trusting_only_its_tools_folder and
test_the_server_installer_makes_the_home_and_registers_the_service each build on it (#6185, #6187: one file of
them all ran past the test layer's 600 s on GitHub's runner, where a PowerShell start took up to 47 s).

uv, gh, ffmpeg and ffprobe are stand-ins of the test's own: pip's console-script launcher (distlib's t64.exe) with a
script appended, the shape of a program on PATH. uv, gh and ffmpeg are "downloaded" from zips of the test's own: the
installer the release carries is the real one with its pinned URLs and SHA-256s pointed at them (`build`), so its
downloads, hash checks and unpacking all run. The base Python uv "installs" is a stand-in too: the real interpreter,
which gives install_app.py --service WinSW's pinned bytes, which a test cannot download. The service manager is one
too (SC), and so are the domain role and the domain's answer for a gMSA (CONTROLLER_LINE, GMSA_FACTS: GitHub has no
domain; `controller`): the installer the tests run names it instead of System32's sc.exe, which registers a service on the machine
(only the test of the real service manager, on GitHub's elevated runner, runs the attached installer: test_the_server_installer_makes_the_home_and_registers_the_service). PATH,
TEMP and the user's folders point into the test's folder: nothing outside it is read for a program or written.
"""
import ctypes
import functools
import importlib.util
import io
import itertools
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

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_release  # noqa: E402
import install_app  # noqa: E402
import own_home  # noqa: E402
from free_port import free_port  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup import config, deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.deploy import release  # noqa: E402

POWERSHELL = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                          "powershell.exe")
#: Windows PowerShell's own modules, the one PSModulePath of every PowerShell the tests start (the installer's runs and
#: the tests' own reads, `powershell`), as a server has it. A cmdlet outside PowerShell's core (Get-Acl, New-Object) is
#: looked for through every module on the path: GitHub's runner holds hundreds there, and each PowerShell that looked
#: took 30-40 s in the pool (run 52842004570), its file past the test layer's 600 s (#6187); a module planted first on
#: the path that exports one is the one run.
OWN_MODULES = os.path.join(os.path.dirname(POWERSHELL), "Modules")
REPO = "example-owner/TagPup"
#: The scripts install_app.py imports, and the installer: the rest of the tree is TagPup's package, copied whole.
SCRIPTS = ("install_app.py", "_root.py", "code_snapshot.py", "Install-TagPup.ps1")
RUN_SECONDS = 300
#: How long what an installer run started may hold its output once the run has ended, before it is ended too.
HELD_SECONDS = 30
#: The installer's pins of uv's, gh's and ffmpeg's zips, as it spells them; `build` points them at the test's own.
ZIP_LINE = r'^\$%sZip = "https://github\.com/[^"]+\.zip"$'
SHA_LINE = r"^\$%sSha256 = '[0-9a-f]{64}'$"
with open(os.path.join(ROOT, "scripts", "Install-TagPup.ps1"), encoding="utf-8") as _handle:
    _INSTALLER = _handle.read()
#: gh's version is a release's number, ffmpeg's the version BtbN's build says (`n9.1-70-g8012bd6348`).
GH_VERSION, FFMPEG_VERSION = (re.search(r"^\$%sVersion = '([0-9A-Za-z.-]+)'$" % name, _INSTALLER, re.M).group(1)
                              for name in ("Gh", "Ffmpeg"))
#: The entries of ffmpeg's zip the installer takes, as its $FfmpegFiles names them: {name in <Tools>' folder: entry}.
FFMPEG_ENTRIES = dict(re.findall(r"'(ffmpeg\.exe|ffprobe\.exe)' = '([^']+)'",
                                 re.search(r"^\$FfmpegFiles = @\{[^}]*\}", _INSTALLER, re.M).group(0)))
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
#: latest, served from `assets`; the trust root `trust_root` says (None: Sigstore not reached), each run of it noted in
#: `trusts` (the gh run, its GH_CONFIG_DIR and what that folder held).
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
elif args[:2] == ["attestation", "trusted-root"]:
    config = os.environ.get("GH_CONFIG_DIR", "")
    with open(given["trusts"], "a", encoding="utf-8") as log:
        log.write(json.dumps([sys.argv[0], config, sorted(os.listdir(config)) if os.path.isdir(config) else None])
                  + chr(10))
    if given["trust_root"] is None:
        print("Error: failed to fetch the trusted root: tuf-repo-cdn.sigstore.dev did not answer", file=sys.stderr)
        sys.exit(1)
    print(given["trust_root"])
elif args[:1] == ["attestation"] and given["attest"]:
    print("Error: verifying with issuer: no attestation matched")
    sys.exit(given["attest"])
'''
#: The trust root the stand-in gh gives by default.
TRUST_ROOT = '{"mediaType": "application/vnd.dev.sigstore.trustedroot+json;version=0.1", "a": "stand-in"}'
FFMPEG = "import os, sys\nopen(os.environ['TEST_RAN_LOG'], 'a').write(sys.argv[0] + chr(10))\nprint('ffmpeg a-stand-in')\n"
#: The service manager as the installer runs it (sc.exe), on the service the test's TEST_SC holds (None: none
#: registered), answering as sc.exe does: qc's and qprivs' lines, 1060 for a service there is not. Its state (1 STOPPED,
#: until started) is TEST_SC's too: a start answers START_PENDING for `pending` queries, then `starts_to` (4 RUNNING; 1,
#: a host that ended at once); a start of one running, 1056.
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
elif verb == "start":
    if given.get("state", 1) == 4:
        print("[SC] StartService FAILED 1056:" + chr(10) + chr(10) + "An instance of the service is already running.")
        sys.exit(1056)
    given["state"] = 2 if given.get("pending") else given["starts_to"]
    print("SERVICE_NAME: " + args[1] + chr(10) + "        STATE              : 2  START_PENDING")
elif verb == "query":
    state = given.get("state", 1)
    print("SERVICE_NAME: " + args[1] + chr(10) + "        TYPE               : 10  WIN32_OWN_PROCESS")
    print("        STATE              : %d  %s" % (state, {1: "STOPPED", 2: "START_PENDING", 4: "RUNNING"}[state]))
    if state == 2:
        given["pending"] -= 1
        given["state"] = 2 if given["pending"] > 0 else given["starts_to"]
with open(os.environ["TEST_SC"], "w", encoding="utf-8") as handle:
    json.dump(given, handle)
'''
#: The line naming the service manager in the installer, which the tests' copy points at SC.
SC_LINE = '$Sc = "$env:SystemRoot\\System32\\sc.exe"'
#: The line reading the domain role, and the function asking the domain for a gMSA, which the tests' copy answers from
#: TEST_CONTROLLER ("1": a domain controller) and TEST_GMSA (a JSON of the function's fields: `Installer.controller`).
CONTROLLER_LINE = ("$Controller = (Get-ItemProperty -LiteralPath "
                   "'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\ProductOptions').ProductType -eq 'LanmanNT'")
GMSA_FACTS = re.compile(r"^function Get-ServiceAccountFacts\(.*?^}\n", re.M | re.S)
GMSA_STANDIN = ("function Get-ServiceAccountFacts([string]$name) {\n"
                "    return Get-Content -LiteralPath $env:TEST_GMSA -Raw | ConvertFrom-Json\n}\n")
#: The gMSA the owner made by the guide, as the domain answers for it: its name as the service manager spells it, its
#: SID, its class, no service principal name, no delegation, in no group but its primary one (Domain Computers), its
#: password read by this computer alone, usable by this computer.
COMPUTER = "CN=PICTURES,OU=Domain Controllers,DC=example,DC=test"
GMSA = {"Name": "EXAMPLE\\tagpup-svc$", "Sid": "S-1-5-21-1444444444-1555555555-1666666666-1105",
        "Class": "msDS-GroupManagedServiceAccount", "Spns": [], "Unconstrained": False, "Transition": False,
        "DelegatesTo": [], "ActedFor": False, "Groups": [], "PrimaryGroup": 515, "Retrievers": [COMPUTER],
        "Computer": COMPUTER, "Usable": True}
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


def timed(line):
    """`line` on stderr at once: what each installer run and each read of rights took, so a file the test layer ends
    at its wall time says where its time went (#6187: a PowerShell start took up to 47 s on GitHub's loaded runner)."""
    sys.stderr.write("[installer] %s\n" % line)
    sys.stderr.flush()


def read_lines(stream, lines, first, began):
    """Each line of `stream` into `lines` as it comes; `first` given the second since `began` of the first line of
    either of a run's streams."""
    for line in iter(stream.readline, ""):
        if not first:
            first.append(time.monotonic() - began)
        lines.append(line)
    stream.close()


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


def powershell(script):
    """A Windows PowerShell command the tests run themselves, `script` (completed): its own modules alone
    (OWN_MODULES), whatever this machine's PSModulePath holds."""
    return processes.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True,
                         timeout=RUN_SECONDS, stdin=subprocess.DEVNULL, env=dict(os.environ, PSModulePath=OWN_MODULES))


@functools.lru_cache(maxsize=None)
def owned_by_administrators():
    """Whether what this account makes is owned by Administrators: its token's default owner, the fact
    Install-TagPup.ps1's $Owner asks to call a run an administrator's. An elevated UAC token's owner is Administrators;
    the built-in Administrator's, elevated with no UAC (GitHub's runner), is the account itself, which the installer
    grants by name as it does an account not elevated (#6188). IsUserAnAdmin() says elevated, a different fact."""
    done = powershell("[Security.Principal.WindowsIdentity]::GetCurrent().Owner.Value")
    assert done.returncode == 0, done.stderr
    return done.stdout.strip() == "S-1-5-32-544"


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


def swap_once_read(lock, given, planted, swapped, done, held=None):
    """What an account that may write the folder of a file an administrator gives could do: once another process has
    opened `given` (`lock`, its oplock, broken) and closed it, replace it with `planted` (`swapped` set). `held`, if
    given, is called while that open waits on the oplock: the reader stands still until it returns."""
    while not done.is_set() and kernel32().WaitForSingleObject(lock[1].event, 50) != 0:
        pass
    if held and not done.is_set():
        held()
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


class Installer(unittest.TestCase):
    """The installer's release, its stand-ins and a scratch home for each test, with the helpers that run and read it:
    no test of its own (this module's docstring names the files that build on it)."""

    @classmethod
    def setUpClass(cls):
        cls.made = own_home.for_class(cls, prefix="installer_release_")
        root = os.path.realpath(cls.made.root)   # its long name (#6187; setUp)
        zips = os.path.join(root, "zips")
        cls.uv_zip = pinned_zip(zips, "uv-x86_64-pc-windows-msvc.zip", {"uv.exe": UV, "uvx.exe": UV})
        cls.gh_zip = pinned_zip(zips, "gh.zip", {"bin/gh.exe": GH})
        cls.ffmpeg_zip = pinned_zip(zips, "ffmpeg.zip", {entry: FFMPEG for entry in FFMPEG_ENTRIES.values()})
        cls.uv = os.path.join(zips, "made", "uv.exe")
        cls.ffmpeg = {name: read_bytes(os.path.join(zips, "made", entry)) for name, entry in FFMPEG_ENTRIES.items()}
        cls.version, cls.out = build(root, {"Uv": cls.uv_zip, "Gh": cls.gh_zip, "Ffmpeg": cls.ffmpeg_zip})
        cls.zip = os.path.join(cls.out, release.ZIP % cls.version)
        cls.installer = os.path.join(cls.out, "Install-TagPup.ps1")
        cls.bundle = release.bundle_of(cls.zip)   # as release.yml puts it beside the assets; gh is a stand-in
        write_bytes(cls.bundle, b'{"mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json"}\n')
        # The attached installer, and the tests' copy of it, which runs the stand-in service manager.
        cls.attached, cls.installer = cls.installer, os.path.join(root, "installer", "Install-TagPup.ps1")
        standin(os.path.join(root, "sc", "sc.exe"), SC)
        with open(cls.attached, encoding="utf-8") as handle:
            script = handle.read()
        assert script.count(SC_LINE) == 1, "the installer's service manager moved"
        assert script.count(CONTROLLER_LINE) == 1 and len(GMSA_FACTS.findall(script)) == 1, "the domain's reads moved"
        os.makedirs(os.path.dirname(cls.installer))
        script = GMSA_FACTS.sub(lambda _: GMSA_STANDIN, script.replace(SC_LINE, '$Sc = "%s"' % os.path.join(
            root, "sc", "sc.exe")).replace(CONTROLLER_LINE, "$Controller = $env:TEST_CONTROLLER -eq '1'"))
        with open(cls.installer, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(script)

    def setUp(self):
        self.home = own_home.for_test(self, prefix="installer_")
        self.runs = itertools.count(1)
        # Its long name: GitHub's TEMP is an 8.3 short path (C:\Users\USER~1), and PowerShell gives what is in a
        # folder its long name, so the installer's and RIGHTS' paths would not start with the one named (#6187).
        root = self.root = os.path.realpath(self.home.root)
        # The service's home and app folder, only named: the installer never makes, reads nor writes them.
        self.tagpup_home = os.path.join(root, "home")
        self.app = os.path.join(self.tagpup_home, "app")
        self.bin, self.tools = (os.path.join(root, name) for name in ("bin", "tools"))
        self.python = os.path.join(self.tools, "python", "cpython-3.11.9-windows-x86_64-none", "python.exe")
        logs = os.path.join(root, "logs")
        self.uv_log, self.gh_log, self.py_log, self.ran_log, self.trusts = (
            os.path.join(logs, name) for name in ("uv.jsonl", "gh.jsonl", "py.txt", "ran.txt", "trusts.jsonl"))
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
        self.env["PSModulePath"] = OWN_MODULES

    def gh(self, tag=None, tags=(), assets=None, attest=0, trust_root=TRUST_ROOT):
        with open(self.gh_json, "w", encoding="utf-8") as handle:
            json.dump({"log": self.gh_log, "tag": tag or self.version, "tags": list(tags), "assets": assets or self.out,
                       "attest": attest, "trust_root": trust_root, "trusts": self.trusts}, handle)

    def sc(self, refuse=None, state=1, starts_to=4, pending=0, **service):
        """The service the stand-in service manager holds: none, or one of `service` over the installer's own, in
        `state` (1 STOPPED, 4 RUNNING); the verb it refuses, `refuse`; the state a start leads to, `starts_to`, after
        `pending` queries answered START_PENDING."""
        with open(self.sc_json, "w", encoding="utf-8") as handle:
            json.dump({"log": self.sc_log, "refuse": refuse, "state": state, "starts_to": starts_to, "pending": pending,
                       "service": dict(self.registered(), **service) if service else None}, handle)

    def controller(self, on=True, **gmsa):
        """The tests' copy of the installer on a domain controller (`on`) or not, the domain answering for the gMSA
        GMSA with `gmsa` over it."""
        self.env["TEST_CONTROLLER"] = "1" if on else "0"
        self.env["TEST_GMSA"] = os.path.join(self.root, "gmsa.json")
        with open(self.env["TEST_GMSA"], "w", encoding="utf-8") as handle:
            json.dump(dict(GMSA, **gmsa), handle)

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

    def state(self):
        """The service's state as the stand-in service manager holds it (1 STOPPED, 4 RUNNING)."""
        with open(self.sc_json, encoding="utf-8") as handle:
            return json.load(handle).get("state", 1)

    def log_folder(self):
        """WinSW's log folder, as install_app.py's XML names it (logpath) and the installer names it to the owner."""
        return os.path.join(self.app, install_app.SERVICE)

    def machine(self):
        """The rest of the server: the Python uv puts in the tools folder."""
        standin(self.env["TEST_UV_PYTHON_FROM"], PYTHON % {"winsw": install_app.WINSW_SHA256})

    def copy_machine_json(self):
        """The owner's copy of this machine's machine.json into the home, the last file: the installer looks only at
        whether it is there, and opens nothing of it."""
        with open(os.path.join(self.tagpup_home, "machine.json"), "w", encoding="utf-8") as handle:
            handle.write("{}")

    def command(self, *args, repo=REPO, home=None, installer=None):
        return [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", installer or self.installer,
                "-TagPupHome", home or self.tagpup_home, "-Repo", repo, "-Tools", self.tools] + list(args)

    def run_installer(self, *args, command=None):
        """(exit code, what it printed). In a job of its own: past RUN_SECONDS it is ended with everything it started
        and the test fails naming its last line, and what it started that still holds its output HELD_SECONDS after it
        ended is ended, its pids named: subprocess.run's timeout ends the process alone, then waits on its output for as
        long as a child holds it, and the file ran to the test layer's 600 s alone on GitHub's run 52812324554 saying
        only dots (#6187). Each run's time, and its first line's, said on stderr (timed)."""
        said, began, job = "%s run %d" % (self._testMethodName, next(self.runs)), time.monotonic(), processes.Job()
        out, err, first = [], [], []
        try:
            child = processes.start(command or self.command(*args), job=job, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, errors="replace",
                                    env=self.env, cwd=self.root)
            readers = [threading.Thread(target=read_lines, args=(stream, lines, first, began), daemon=True)
                       for stream, lines in ((child.stdout, out), (child.stderr, err))]
            for reader in readers:
                reader.start()
            try:
                code = child.wait(timeout=RUN_SECONDS)
            except subprocess.TimeoutExpired:
                ended = job.end()
                child.wait(timeout=HELD_SECONDS)
                for reader in readers:
                    reader.join(HELD_SECONDS)
                self.fail("%s: still running after %d s, ended with the %d process(es) it started; its last line: %s"
                          % (said, RUN_SECONDS, len(ended), (out + err or ["none"])[-1].rstrip()))
            for reader in readers:
                reader.join(HELD_SECONDS)
            if any(reader.is_alive() for reader in readers):
                held = ["pid %d" % pid for pid in job.end()]
                for reader in readers:
                    reader.join(HELD_SECONDS)
                self.fail("%s: ended (exit %d), but what it started held its output %d s later: %s"
                          % (said, code, HELD_SECONDS, ", ".join(held) or "none listed"))
        finally:
            job.close()
        timed("%s: %.1f s, its first line at %s, exit %d" % (
            said, time.monotonic() - began, "%.1f s" % first[0] if first else "none", code))
        return code, "".join(out) + "".join(err)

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

    def rights(self, folder):
        """{path under `folder`: its owner|its rights as SDDL} of `folder` and everything beneath it; the flag saying
        Windows propagated them (AI, which icacls /reset sets) left out: it is no right."""
        began = time.monotonic()
        done = powershell("& {%s} '%s'" % (RIGHTS, folder))
        self.assertEqual(0, done.returncode, done.stderr)
        timed("%s rights: %.1f s" % (self._testMethodName, time.monotonic() - began))
        return {path: re.sub(r"\|D:(P?)AI\(", r"|D:\1(", rest)
                for path, _, rest in (line.partition("|") for line in done.stdout.splitlines() if line)}

    def files(self, folder):
        return {path: read_bytes(os.path.join(folder, path)) for path in tree(folder)}
