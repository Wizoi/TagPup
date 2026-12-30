"""I80: the server's one-time installer and its repair mode (scripts/Install-TagPup.ps1;
docs/plans/server-install-and-updates.md, U6), run by PowerShell in a home of its own.

A release of a small repository holding TagPup's own package and installer scripts is built by scripts/build_release.py,
and the installer it attached runs against a scratch home: with -WhatIf it prints each step and runs nothing, a
relative path read from where PowerShell stands; given the zip (-Release), it downloads uv and checks its zip, verifies
the release, asks the release's code whether ffmpeg runs and hands over to the release's own install_app.py, which
installs the version as an update does (no launcher) and writes the host and WinSW's XML, and installs no service; run again it repairs from
the newest release, the home kept; a uv.exe planted in the tools folder is replaced, never run; a changed release, a
refused attestation or a changed uv zip stops it before any of the release runs; a machine.json naming another
repository is refused; an older attested build served under the newest release's name is refused; two runs at once
install one version; without ffmpeg it says what to install and installs nothing; on the staging home's prerelease
channel it takes the greatest version's tag, and a server of this install that answers is handed over once its job
ends, never ended while it works; a port another install's TagPup answers on is said before anything is installed;
a record naming a process that is no server of this install has nothing ended; a full disk under uv's cache is said.

I83: the release is verified against the attestation's bundle published beside it, the installer's gh and
install_app.py's asked alike; a -Release zip without its bundle stops before anything is put in the tools folder, and a
release downloaded without one is refused before any of it runs. On GitHub's runs alone, the real gh, with no token
and no sign-in, proves this repository's newest release with its bundle, and refuses that valid bundle asked for
another repository's.

I81: the tools folder is set administrators-only on every run, a second run changing nothing and a right added there
since taken away; one the installer did not make is refused before anything runs, an empty one made by hand taken, and
so is one under a folder another account may change, a junction or a subst drive; gh and ffmpeg are unpacked from
their pinned zips into folders made anew, never taken from a folder anyone may write (a DLL beside it neither), and a
download that fails or differs stops it before anything runs, saying what it put. A zip given (-Ffmpeg, -Release) is
copied into the run's own folder, administrators-only, and only the copy read: one swapped for another as soon as the
installer has closed it has nothing of it unpacked or run.

uv, gh, ffmpeg and ffprobe are stand-ins of the test's own: pip's console-script launcher (distlib's t64.exe) with a
script appended, the shape of a program on PATH, so install_app.py finds uv and gh by name as it does on a server. uv,
gh and ffmpeg are "downloaded" from zips of the test's own: the installer the release carries is the real one with
its pinned URLs and SHA-256s pointed at them (`build`), so its downloads, hash checks and unpacking all run. The base Python uv
"installs" is a stand-in too: the real interpreter, which gives install_app.py the two things of a server a test
cannot have, WinSW's pinned bytes (a download) and the free disk an environment needs. PATH, TEMP and the user's
folders point into the home: nothing outside it is read for a program or written.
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
from tagpup.core import processes, serving  # noqa: E402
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

#: uv as the installer and install_app.py run it: its version, the Python it installs, an environment made. One zip
#: serves every test, so where it logs and the Python it finds come from the test's variables.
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
elif args[:1] == ["venv"]:
    os.makedirs(os.path.join(args[-1], "Scripts"), exist_ok=True)
    made = os.path.join(args[-1], "Scripts", "python.exe")
    if os.path.exists(os.environ["TEST_UV_PYTHON"]):   # the base Python's stand-in: the version's --check runs on it
        import shutil
        shutil.copyfile(os.environ["TEST_UV_PYTHON"], made)
    else:
        open(made, "w").close()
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
#: Each item under a folder: its path there, its owner and its rights (SDDL), as Windows reads them.
RIGHTS = (r"$root = $args[0]; foreach ($item in @(Get-Item -LiteralPath $root -Force) + "
          r"@(Get-ChildItem -LiteralPath $root -Recurse -Force)) { $acl = Get-Acl -LiteralPath $item.FullName; "
          r"'{0}|{1}|{2}' -f $item.FullName.Substring($root.Length), $acl.Owner, "
          r"$acl.GetSecurityDescriptorSddlForm('Access') }")
#: The base Python: the real one, but for WinSW's pinned SHA-256 and the disks' room (TEST_CACHE_FREE: the bytes free
#: under uv's cache), for the release's code. Each run is logged: a release refused is one none of whose code ran.
PYTHON = '''import os, runpy, sys
args = sys.argv[1:]
with open(os.environ["TEST_PY_LOG"], "a", encoding="utf-8") as log:
    log.write(repr(args[:2]) + chr(10))
while args[0] in ("-E", "-s", "-I"):
    args.pop(0)
# A program's own folder, and the one above it: a version's tagpup_web.py and the release's scripts/install_app.py.
sys.path[:0] = [args[2]] if args[0] == "-c" else [os.path.dirname(os.path.abspath(args[0])),
                                                  os.path.dirname(os.path.dirname(os.path.abspath(args[0])))]
from tagpup.deploy import environments, release
real = release.sha256
release.sha256 = lambda path: %(winsw)r if os.path.basename(path).startswith("TagPup.exe") else real(path)
environments.free_bytes = lambda folder: (int(os.environ.get("TEST_CACHE_FREE", 1 << 40))
                                          if folder.endswith(os.path.join("cache", "uv")) else 1 << 40)
if args[0] == "-c":
    sys.argv = ["-c"] + args[2:]
    exec(compile(args[1], "<string>", "exec"), {"__name__": "__main__"})
    sys.exit(0)
sys.argv = args
runpy.run_path(args[0], run_name="__main__")
'''
#: A server of an earlier version, the tagpup_web.py of that version's folder run as a host runs it
#: (serving.server_command), two hours into a job: the first drain is refused for the job; the next, once it has
#: finished, is taken; each drain is logged. Its record goes where its host has its servers keep them (TAGPUP_SERVERS,
#: by the launcher's own say_where) and names it, or the process TEST_NAMES gives: what whoever took the server would
#: write to have an administrator's run end a process of theirs.
SERVER = '''import http.server, json, os, sys
sys.path.insert(0, %(root)r)
from tagpup import launcher
from tagpup.core import processes
port, version = int(sys.argv[-1]), os.path.basename(os.path.dirname(os.path.abspath(__file__)))
drains = []
class Server(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def answer(self, value):
        body = json.dumps(value).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        self.answer({"version": version, "requests": 0, "taking_work": True,
                     "busy": [] if drains else ["Name faces from tags"]})
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        drains.append(self.path)
        with open(os.environ["TEST_DRAINS"], "a", encoding="utf-8") as handle:
            handle.write(self.path + chr(10))
        self.answer({"drained": True} if len(drains) > 1 else
                    {"drained": False, "waiting_for": ["Name faces from tags"]})
served = http.server.ThreadingHTTPServer(("127.0.0.1", port), Server)
launcher.say_where({"web": port}, version, "a-token")
named = int(os.environ["TEST_NAMES"])
if named:
    launcher.write_json(launcher.record_path(port), dict(launcher.read_json(launcher.record_path(port)), pid=named,
                                                         started=processes.started(named)))
print("ready", flush=True)
served.serve_forever()
'''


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

    def setUp(self):
        self.home = own_home.for_test(self, prefix="installer_")
        root = self.root = self.home.root
        self.app, self.bin, self.tools = (os.path.join(root, name) for name in ("app", "bin", "tools"))
        self.python = os.path.join(self.tools, "python", "cpython-3.11.9-windows-x86_64-none", "python.exe")
        logs = os.path.join(root, "logs")
        self.uv_log, self.gh_log, self.py_log, self.ran_log = (
            os.path.join(logs, name) for name in ("uv.jsonl", "gh.jsonl", "py.txt", "ran.txt"))
        os.makedirs(logs)
        with open(os.path.join(root, config.MACHINE_ROOTS_FILE), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        self.machine_json()
        self.gh_json = os.path.join(root, "gh.json")
        self.winsw = os.path.join(root, "WinSW-x64.exe")
        with open(self.winsw, "wb") as handle:
            handle.write(b"not WinSW: its SHA-256 is given as the pinned one by the Python stand-in")
        self.gh()
        # No server is started here (the host would start one); one started would run no recurring job.
        self.env = dict(os.environ, TAGPUP_NO_JOBS="1", TEST_UV_LOG=self.uv_log, TEST_UV_PYTHON=self.python,
                        TEST_UV_PYTHON_FROM=os.path.join(root, "base", "python.exe"), TEST_RAN_LOG=self.ran_log,
                        TEST_PY_LOG=self.py_log, TEST_GH=self.gh_json, **config.own_home_environment(root))
        for name, folder in (("TEMP", "temp"), ("TMP", "temp"), ("LOCALAPPDATA", "local"), ("APPDATA", "roaming"),
                             ("USERPROFILE", "user")):
            self.env[name] = os.path.join(root, folder)
            os.makedirs(self.env[name], exist_ok=True)
        windows = self.env["SYSTEMROOT"]
        self.env["PATH"] = os.pathsep.join([self.bin, os.path.join(windows, "System32"), windows,
                                            os.path.dirname(POWERSHELL)])

    def machine_json(self, repo=REPO, channel="latest"):
        with open(os.path.join(self.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": repo, "channel": channel, "variant": "cpu"}, handle)

    def gh(self, tag=None, tags=(), assets=None, attest=0):
        with open(self.gh_json, "w", encoding="utf-8") as handle:
            json.dump({"log": self.gh_log, "tag": tag or self.version, "tags": list(tags), "assets": assets or self.out,
                       "attest": attest}, handle)

    def machine(self):
        """The rest of the server: the Python uv puts in the tools folder."""
        standin(self.env["TEST_UV_PYTHON_FROM"], PYTHON % {"winsw": install_app.WINSW_SHA256})

    def command(self, *args):
        return [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", self.installer,
                "-TagPupHome", self.root, "-Repo", REPO, "-Tools", self.tools] + list(args)

    def run_installer(self, *args, command=None):
        """(exit code, what it printed)."""
        done = processes.run(command or self.command(*args), capture_output=True, text=True, errors="replace",
                             env=self.env, cwd=self.root, stdin=subprocess.DEVNULL, timeout=RUN_SECONDS)
        return done.returncode, done.stdout + done.stderr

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

    def assert_refused_before_the_release_ran(self, code, said, why):
        self.assertEqual(1, code, said)
        self.assertRegex(said, "(Nothing|No version) was installed: %s" % re.escape(why))
        self.assertFalse(os.path.exists(os.path.join(self.app, deploy.VERSIONS)))
        self.assertFalse(self.ran_python(), "none of the release's code ran, its config nor its install_app.py")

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
                     "install_app.py --release", "install_app.py --service", "--port %s " % port,
                     "What if: hand over", "Dry run (-WhatIf). Nothing was changed."):
            self.assertIn(step, said, "each step printed; the port tagpup_web.PORT")
        self.assertEqual([], self.logged(self.gh_log), "a dry run runs no program")
        self.assertEqual(before, tree(self.root, leave=("local", "roaming", "temp", "user")), "nothing written")

        # Dot-run where PowerShell stands (`cd`), its process started elsewhere: a relative path is PowerShell's.
        run = "Set-Location -LiteralPath '%s'; & '%s' -TagPupHome . -Repo %s -Tools .\\tools -WhatIf" % (
            self.root, self.installer, REPO)
        code, said = self.run_installer(command=[POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                                                 "Bypass", "-Command", run])
        self.assertEqual(0, code, said)
        # PowerShell's location spells an 8.3 name (a CI runner's TEMP) out; a path given whole is printed as given.
        home, tools = (os.path.realpath(path) for path in (self.root, self.tools))
        self.assertIn("home         %s  " % home, said)
        self.assertIn("tools        %s  " % tools, said)

        os.remove(os.path.join(self.root, config.MACHINE_ROOTS_FILE))
        code, said = self.run_installer("-WhatIf")
        self.assertEqual(1, code, said)
        self.assertIn("Nothing was installed: %s holds no machine_roots.json" % self.root, said)

    def test_installed_from_a_release_then_repaired_from_the_newest_the_home_kept(self):
        self.machine()
        port = free_port()
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(port))
        self.assertEqual(0, code, said)
        with open(os.path.join(self.app, "current.txt"), encoding="utf-8") as handle:
            self.assertEqual(self.version, handle.read().strip())
        self.assertEqual([], [name for name in os.listdir(self.app) if name.endswith(".cmd")],
                         "a release install writes no launcher an administrator would double-click")
        with open(self.py_log, encoding="utf-8") as handle:
            self.assertTrue(any("tagpup_web.py" in line and "'--check'" in line for line in handle),
                            "the version's own --check ran before current.txt named it")
        self.assertIn("No service was registered here", said, "no service is installed")
        xml = ElementTree.parse(self.xml())
        self.assertEqual(self.python, xml.findtext("executable"), "the host runs on the Python in the tools folder")
        self.assertIn('--home %s --port %d --tools %s' % (self.root, port, self.tools), xml.findtext("arguments"))
        self.assertEqual(os.path.join(self.tools, hosts.HOST), xml.findtext("workingdirectory"))
        self.assertTrue(os.path.isfile(os.path.join(self.tools, hosts.HOST, hosts.START)))
        self.assertEqual([], [name for name in (hosts.HOST, install_app.SERVICE)
                              if os.path.exists(os.path.join(self.app, name))], "the service's files: in <Tools>")
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")),
                         "the uv of the zip whose SHA-256 is pinned, kept for the service")

        uv = self.logged(self.uv_log)
        self.assertEqual([["--version"], ["python", "install", environments.PYTHON, "--no-bin"],
                          ["python", "find", environments.PYTHON]], uv[:3], "uv's pinned version, then its Python")
        self.assertEqual(["python", "venv", "pip"], [args[0] for args in uv[3:]], "install_app.py found the same uv by name")
        attested = [args for args in self.logged(self.gh_log) if args[:1] == ["attestation"]]
        copy = attested[0][2]
        self.assertEqual((self.env["TEMP"], os.path.basename(self.zip)),
                         (os.path.dirname(os.path.dirname(os.path.dirname(copy))), os.path.basename(copy)),
                         "the copy in the run's own folder is what is checked, never the zip given")
        self.assertEqual([release.attestation_command(copy, REPO)[1:]] * 2, attested,
                         "the installer checks the attestation as install_app.py does, before running its code")
        for args in self.logged(self.uv_log) + self.logged(self.gh_log):
            for arg in args:
                if os.path.isabs(arg):   # the home's, or the release given
                    self.assertTrue(arg.startswith((self.root, self.out)), "nothing outside the home: %s" % arg)

        # Run again: the newest release of the channel and the service's files again, the home as it was.
        home_before = tree(self.root, leave=("app", "tools", "local", "roaming", "temp", "user", "logs"))
        os.remove(self.xml())
        code, said = self.run_installer("-Port", str(port), "-WinSW", self.winsw)
        self.assertEqual(0, code, said)
        self.assertTrue(os.path.isfile(self.xml()))
        self.assertNotIn("put there now", said, "uv downloaded again and checked, gh's and ffmpeg's copies kept")
        self.assertIn(["release", "view", "--repo", REPO, "--json", "tagName", "--jq", ".tagName"],
                      self.logged(self.gh_log), "the latest channel's newest release, asked of gh")
        self.assertEqual(home_before, tree(self.root, leave=("app", "tools", "local", "roaming", "temp", "user", "logs")),
                         "the home is kept")
        self.assertEqual([], os.listdir(self.env["TEMP"]), "the download is removed")

    def test_a_uv_planted_in_the_tools_folder_is_replaced_and_never_run(self):
        self.machine()
        self.assertEqual(0, self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))[0])
        planted_log = os.path.join(self.root, "logs", "planted.txt")
        for folder in (self.tools, os.path.join(self.app, "tools")):   # and where an earlier installer kept it
            standin(os.path.join(folder, "uv.exe"), PLANTED % {"log": planted_log})
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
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
        protected; run again nothing changes; a right someone added beneath it since is taken away."""
        self.machine()
        args = ("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
        self.assertEqual(0, self.run_installer(*args)[0])
        first, files = self.rights(self.tools), self.files(self.tools)
        owner, sddl = first[""].split("|")
        self.assertRegex(sddl, r"^D:P(\(A;OICI;(FA|0x1200a9);;;[^)]+\)){3,4}$", "protected: its own rights alone")
        for who, what in (("SY", "FA"), ("BA", "FA"), ("BU", "0x1200a9")):
            self.assertIn("(A;OICI;%s;;;%s)" % (what, who), sddl)
        for path in (os.path.join("gh", "gh.exe"), "uv.exe", os.path.join("ffmpeg", "ffmpeg.exe"),
                     os.path.relpath(self.python, self.tools)):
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
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
        self.assert_refused_before_the_release_ran(code, said, "%s holds files and was not made by this installer"
                                                   % self.tools)
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")
        self.assertEqual(before, self.rights(self.tools), "its rights unchanged")
        os.remove(os.path.join(self.tools, "python311.dll"))
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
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
        args = ("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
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
        are read after: nothing planted is unpacked into <Tools> or runs, and the version given is installed."""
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
        with open(os.path.join(self.app, "current.txt"), encoding="utf-8") as handle:
            self.assertEqual(self.version, handle.read().strip())
        self.assertIn("release      %s  (copied: the copy's SHA-256 and attestation checked)" % zip_path, said)

    def test_a_tools_folder_another_account_could_swap_is_refused_before_anything_runs(self):
        """Under a folder granting Authenticated Users Modify, or only delete-child or only write-DAC (whoever may
        delete what is in it, or change who may, may put a folder of their own where <Tools> is), a junction, beneath
        one, or on a subst drive: refused before anything runs. The same depth without the right is taken."""
        self.machine()
        shared, real, junction, dc, wdac = (os.path.join(self.root, name)
                                            for name in ("shared", "real", "junction", "dc", "wdac"))
        for folder in (shared, real, dc, wdac, os.path.join(self.root, "plain")):
            os.makedirs(folder)
        for command in (["icacls", shared, "/grant", "*S-1-5-11:(OI)(CI)M"], ["icacls", dc, "/grant", "*S-1-5-11:(DC)"],
                        ["icacls", wdac, "/grant", "*S-1-5-11:(WDAC)"], ["cmd", "/c", "mklink", "/J", junction, real]):
            done = processes.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        letter = next(each + ":" for each in "TUVWXYZ" if not os.path.exists(each + ":\\"))
        done = processes.run(["subst", letter, real], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stdout)
        self.addCleanup(processes.run, ["subst", letter, "/D"], capture_output=True, timeout=60)
        for self.tools, why in (
                (os.path.join(shared, "tools"), "%s, above %s, lets " % (shared, os.path.join(shared, "tools"))),
                (os.path.join(dc, "tools"), "%s, above %s, lets " % (dc, os.path.join(dc, "tools"))),
                (os.path.join(wdac, "tools"), "%s, above %s, lets " % (wdac, os.path.join(wdac, "tools"))),
                (junction, "%s is a junction or a link" % junction),
                (os.path.join(junction, "tools"), "%s, above %s, is a junction or a link" % (junction, os.path.join(junction, "tools"))),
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
        """The one owner of the tools folder's layout and of uv's only-managed is tagpup.deploy.host; the installer,
        which runs before any of the release's code, spells them as it does."""
        with open(os.path.join(ROOT, "scripts", "Install-TagPup.ps1"), encoding="utf-8") as handle:
            script = handle.read()
        folders = dict(hosts.PROGRAMS)
        self.assertIn("$UvIn, $GhIn, $FfmpegIn, $PythonIn = '%s', '%s', '%s', '%s'" % (
            folders["uv"], folders["gh"], folders["ffmpeg"], hosts.UV_PYTHON), script)
        self.assertEqual(folders["ffmpeg"], folders["ffprobe"])
        self.assertEqual("", folders["uv"], "uv.exe at the tools folder's root")
        self.assertIn("$env:UV_PYTHON_PREFERENCE = '%s'" % hosts.UV_PYTHON_PREFERENCE, script)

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

        self.machine_json(repo="someone-else/TagPup")
        code, said = self.run_installer("-Release", self.zip, "-Port", str(free_port()))
        self.assertEqual(1, code, said)
        self.assertIn("says releases come from someone-else/TagPup, not %s (-Repo)" % REPO, said)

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
        self.assertEqual(1, code, said)
        self.assertIn("No version was installed: the zip GitHub served as release %s is version %s" % (newer, self.version),
                      said)
        self.assertFalse(os.path.exists(os.path.join(self.app, deploy.VERSIONS)))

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

    def test_two_runs_at_once_install_one_version(self):
        self.machine()
        port = str(free_port())
        runs = [processes.start(self.command("-Release", self.zip, "-WinSW", self.winsw, "-Port", port),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env=self.env, cwd=self.root) for _ in range(2)]
        for run in runs:
            said, _ = run.communicate(timeout=RUN_SECONDS)
            self.assertEqual(0, run.returncode, said.decode("utf-8", "replace"))
        self.assertEqual([self.version], os.listdir(os.path.join(self.app, deploy.VERSIONS)),
                         "one version, whole: the install lock had them take turns")
        self.assertEqual(read_bytes(self.uv), read_bytes(os.path.join(self.tools, "uv.exe")))
        self.assertEqual([], [name for name in os.listdir(self.tools) if name.endswith((".new", ".old"))],
                         "each run's own copy of uv moved into place, none left")

    def test_a_pinned_download_that_fails_or_differs_stops_before_anything_runs(self):
        """ffmpeg's download fails: said, before any program ran, naming what this run did put (gh); -Ffmpeg naming a zip
        of other bytes is refused alike; the pinned zip downloaded already (-Ffmpeg) is taken, and nothing downloaded."""
        self.machine()
        args = ("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
        given = os.path.join(self.root, "ffmpeg-%s-full_build.zip" % FFMPEG_VERSION)
        os.replace(self.ffmpeg_zip, given)
        self.addCleanup(os.replace, given, self.ffmpeg_zip)
        code, said = self.run_installer(*args)
        self.assert_refused_before_the_release_ran(code, said, "ffmpeg %s could not be downloaded" % FFMPEG_VERSION)
        self.assertIn("Put in %s for the next run: gh %s." % (self.tools, GH_VERSION), said, "what it put, and only that")
        self.assertEqual([], self.logged(self.gh_log), "nothing ran: gh neither")

        other = os.path.join(self.root, "other.zip")
        write_bytes(other, b"not ffmpeg's")
        code, said = self.run_installer(*(args + ("-Ffmpeg", other)))
        self.assert_refused_before_the_release_ran(code, said, "the ffmpeg zip %s (-Ffmpeg) is not ffmpeg %s's: its SHA-256 "
                                                   "is not the one pinned" % (other, FFMPEG_VERSION))
        code, said = self.run_installer(*(args + ("-Ffmpeg", given)))
        self.assertEqual(0, code, said)
        self.assertEqual(self.ffmpeg, self.files(os.path.join(self.tools, "ffmpeg")))

    def test_a_repair_hands_a_busy_server_of_this_install_over_once_its_job_ends(self):
        """The desktop staging home: the prerelease channel, its host running the version before in a window."""
        with open(self.installer, encoding="utf-8") as handle:
            self.assertIn("$VersionName = '%s'" % deploy.VERSION_NAME.pattern, handle.read(),
                          "the tags release._of_channel keeps, spelled once more where nothing of a release runs yet")
        self.machine()
        self.machine_json(channel="prerelease")
        # GitHub lists by creation: an older release published last, and a tag that is no version, come first.
        self.gh(tags=["v1.0", OLDER, self.version])
        port = free_port()
        server, drains = self.serve(port, self.app)

        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(port))
        self.assertEqual(0, code, said)
        downloaded = [args[2] for args in self.logged(self.gh_log) if args[:2] == ["release", "download"]]
        self.assertEqual([self.version], downloaded, "the greatest version's tag, as release.find takes it")
        self.assertIn("TagPup %s is busy (Name faces from tags)" % OLDER, said, "it waited for the job")
        self.assertIn("TagPup %s finished what it was doing; ending it" % OLDER, said)
        self.assertIn("TagPup %s is what current.txt names: the host starts it" % self.version, said)
        with open(drains, encoding="utf-8") as handle:
            self.assertEqual(2, len(handle.read().split()), "asked while busy, ended only once it had finished")
        server.wait(timeout=30)

    def serve(self, port, installed, names=0):
        """(the server of OLDER answering on `port`, of the installed folder `installed`; where its drains are logged).
        `names`: the process its record names instead of itself."""
        code, drains = os.path.join(installed, deploy.VERSIONS, OLDER), os.path.join(self.root, "logs", "drains.txt")
        os.makedirs(code)
        with open(os.path.join(code, "tagpup_web.py"), "w", encoding="utf-8") as handle:
            handle.write(SERVER % {"root": ROOT})
        server = processes.start(serving.server_command(sys.executable, code, port), stdout=subprocess.PIPE,
                                 stdin=subprocess.DEVNULL, cwd=self.root,
                                 env=dict(self.env, TAGPUP_SERVERS=os.path.join(installed, "servers"),
                                          TEST_DRAINS=drains, TEST_NAMES=str(names)))
        self.addCleanup(server.stdout.close)
        self.addCleanup(lambda: server.poll() is None and processes.kill_tree(server.pid))
        self.assertEqual(b"ready", server.stdout.readline().strip())
        return server, drains

    def assert_held_and_nothing_ended(self, code, said, server, drains):
        self.assertEqual(1, code, said)
        self.assertIn("No version was installed: port", said)
        self.assertIn("end it, or run this again with -Port naming a free one", said)
        self.assertNotIn("Task Manager", said, "never the launcher's sentence for a server it cannot ask")
        self.assertFalse(os.path.exists(os.path.join(self.app, install_app.SERVICE)), "no service file names the port")
        self.assertFalse(os.path.exists(os.path.join(self.app, "current.txt")))
        self.assertFalse(os.path.exists(drains), "what answers was never asked to finish")
        self.assertIsNone(server.poll(), "and still runs")

    def test_a_port_another_installs_tagpup_answers_on_is_said_before_anything_is_installed(self):
        """The rehearsal run with -Port left at the installed TagPup's: a TagPup server, but no record of this install."""
        self.machine()
        port = free_port()
        server, drains = self.serve(port, os.path.join(self.root, "another"))
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(port))
        self.assert_held_and_nothing_ended(code, said, server, drains)
        self.assertIn("TagPup %s answers on port %d, and no record in %s names it: it is not a server of this install."
                      % (OLDER, port, os.path.join(self.app, "servers")), said)

    def test_a_record_naming_a_process_that_is_no_server_of_this_install_has_nothing_ended(self):
        """Whoever took the server writes its record: an administrator's run ends no process that file alone names."""
        self.machine()
        bystander = processes.start([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
        self.addCleanup(lambda: (processes.kill_tree(bystander.pid), bystander.stdin.close(), bystander.wait(30)))
        port = free_port()
        server, drains = self.serve(port, self.app, names=bystander.pid)
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(port))
        self.assertIsNone(bystander.poll(), "the process the record named still runs: " + said)
        self.assert_held_and_nothing_ended(code, said, server, drains)
        self.assertIn("names process %d, which Windows does not show running a version of %s" % (bystander.pid, self.app),
                      said)

    def test_a_full_disk_under_uvs_cache_is_said_before_anything_is_installed(self):
        """The server: the tools on the system disk, the installed folder on another, so uv copies where it would link."""
        self.machine()
        self.env["TEST_CACHE_FREE"] = str(1 << 30)
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
        self.assertEqual(1, code, said)
        self.assertIn("Nothing was installed: the disk of %s, where uv keeps the packages it downloads, has 1.0 GB "
                      "free and a new environment needs about 8.0 GB there" % os.path.join(self.tools, "cache", "uv"), said)
        self.assertFalse(os.path.exists(os.path.join(self.app, deploy.VERSIONS)))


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
