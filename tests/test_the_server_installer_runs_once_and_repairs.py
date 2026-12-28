"""I80: the server's one-time installer and its repair mode (scripts/Install-TagPup.ps1;
docs/plans/server-install-and-updates.md, U6), run by PowerShell in a home of its own.

A release of a small repository holding TagPup's own package and installer scripts is built by scripts/build_release.py,
and the installer it attached runs against a scratch home: with -WhatIf it prints each step and runs nothing; given the
zip (-Release), it verifies it, asks the release's code whether ffmpeg runs and hands over to the release's own
install_app.py, which writes the version, the CLI's launcher, the host and WinSW's XML, and installs no service; run
again it repairs from the newest release, the home kept; an older attested build served under the newest release's name
is refused; two runs at once install one version; without ffmpeg it says what to install and installs nothing.

uv, gh, ffmpeg and ffprobe are stand-ins of the test's own: pip's console-script launcher (distlib's t64.exe) with a
script appended, the shape of a program on PATH, so install_app.py finds uv and gh by name as it does on a server. The
base Python uv "installs" is one too: the real interpreter, which gives install_app.py the two things of a server a
test cannot have, WinSW's pinned bytes (a download) and the free disk an environment needs. PATH, TEMP and the user's
folders point into the home: nothing outside it is read for a program or written.
"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
from xml.etree import ElementTree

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
from tagpup.deploy import environments, release  # noqa: E402

POWERSHELL = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                          "powershell.exe")
REPO = "example-owner/TagPup"
#: The scripts install_app.py imports, and the installer: the rest of the tree is TagPup's package, copied whole.
SCRIPTS = ("install_app.py", "_root.py", "code_snapshot.py", "Install-TagPup.ps1")
RUN_SECONDS = 300

#: uv as the installer and install_app.py run it: its version, the Python it installs, an environment made.
UV = '''import json, os, sys
args = sys.argv[1:]
with open(%(log)r, "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + chr(10))
if args == ["--version"]:
    print("uv %(version)s (a stand-in)")
elif args[:2] == ["python", "find"]:
    print(%(python)r)
elif args[:1] == ["venv"]:
    os.makedirs(os.path.join(args[-1], "Scripts"), exist_ok=True)
    open(os.path.join(args[-1], "Scripts", "python.exe"), "w").close()
'''
#: gh as the installer and install_app.py run it: signed in, every attestation passing, the release GitHub names
#: served from the build's folder.
GH = '''import json, os, shutil, sys
args = sys.argv[1:]
with open(%(log)r, "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + chr(10))
if args[:2] == ["release", "view"]:
    print(%(tag)r)
elif args[:2] == ["release", "download"]:
    wanted = [args[i + 1] for i, arg in enumerate(args) if arg == "--pattern"]
    for name in wanted:
        shutil.copyfile(os.path.join(%(assets)r, name), os.path.join(args[args.index("--dir") + 1], name))
'''
FFMPEG = "print('ffmpeg version a-stand-in')\n"
#: The base Python: the real one, but for WinSW's pinned SHA-256 and the disk's room, for install_app.py alone.
PYTHON = '''import os, runpy, sys
args = sys.argv[1:]
while args[0] in ("-E", "-s"):
    args.pop(0)
if args[0] == "-c":
    sys.argv = ["-c"] + args[2:]
    exec(compile(args[1], "<string>", "exec"), {"__name__": "__main__"})
    sys.exit(0)
sys.argv = args
if os.path.basename(args[0]) == "install_app.py":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(args[0]))))
    from tagpup.deploy import environments, release
    real = release.sha256
    release.sha256 = lambda path: %(winsw)r if os.path.basename(path).startswith("TagPup.exe") else real(path)
    environments.free_bytes = lambda folder: 1 << 40
runpy.run_path(args[0], run_name="__main__")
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


def build(folder):
    """(version, the build's output folder) of a release whose package and installer scripts are this checkout's."""
    repo = os.path.join(folder, "repo")
    shutil.copytree(os.path.join(ROOT, "tagpup"), os.path.join(repo, "tagpup"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    os.makedirs(os.path.join(repo, "scripts"))
    for name in SCRIPTS:
        shutil.copyfile(os.path.join(ROOT, "scripts", name), os.path.join(repo, "scripts", name))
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


class TheServerInstaller(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = own_home.for_class(cls, prefix="installer_release_")
        cls.version, cls.out = build(cls.made.root)
        cls.zip = os.path.join(cls.out, release.ZIP % cls.version)
        cls.installer = os.path.join(cls.out, "Install-TagPup.ps1")

    def setUp(self):
        self.home = own_home.for_test(self, prefix="installer_")
        root = self.root = self.home.root
        self.app, self.bin = os.path.join(root, "app"), os.path.join(root, "bin")
        self.python = os.path.join(root, "py", "python.exe")
        self.uv_log, self.gh_log = os.path.join(root, "logs", "uv.jsonl"), os.path.join(root, "logs", "gh.jsonl")
        os.makedirs(os.path.dirname(self.uv_log))
        with open(os.path.join(root, config.MACHINE_ROOTS_FILE), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        with open(os.path.join(root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": REPO, "channel": "latest", "variant": "cpu"}, handle)
        self.winsw = os.path.join(root, "WinSW-x64.exe")
        with open(self.winsw, "wb") as handle:
            handle.write(b"not WinSW: its SHA-256 is given as the pinned one by the Python stand-in")
        standin(os.path.join(self.bin, "gh.exe"), GH % {"log": self.gh_log, "tag": self.version, "assets": self.out})
        # No server is started here (the host would start one); one started would run no recurring job.
        self.env = dict(os.environ, TAGPUP_NO_JOBS="1", **config.own_home_environment(root))
        for name, folder in (("TEMP", "temp"), ("TMP", "temp"), ("LOCALAPPDATA", "local"), ("APPDATA", "roaming"),
                             ("USERPROFILE", "user")):
            self.env[name] = os.path.join(root, folder)
            os.makedirs(self.env[name], exist_ok=True)
        windows = self.env["SYSTEMROOT"]
        self.env["PATH"] = os.pathsep.join([self.bin, os.path.join(windows, "System32"), windows,
                                            os.path.dirname(POWERSHELL)])

    def machine(self, ffmpeg=True):
        """The rest of the server: uv in the installed folder's tools (as a run before put it), its Python, ffmpeg."""
        standin(os.path.join(self.app, "tools", "uv.exe"),
                UV % {"log": self.uv_log, "version": "0.11.24", "python": self.python})
        standin(self.python, PYTHON % {"winsw": install_app.WINSW_SHA256})
        if ffmpeg:
            for name in ("ffmpeg.exe", "ffprobe.exe"):
                standin(os.path.join(self.bin, name), FFMPEG)

    def command(self, *args):
        return [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", self.installer,
                "-TagPupHome", self.root] + list(args)

    def run_installer(self, *args):
        """(exit code, what it printed)."""
        done = processes.run(self.command(*args), capture_output=True, text=True, errors="replace", env=self.env,
                             cwd=self.root, stdin=subprocess.DEVNULL, timeout=RUN_SECONDS)
        return done.returncode, done.stdout + done.stderr

    def logged(self, path):
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle]

    def test_a_dry_run_prints_each_step_and_runs_and_writes_nothing(self):
        before = tree(self.root, leave=("local", "roaming", "temp", "user"))
        code, said = self.run_installer("-WhatIf")
        self.assertEqual(0, code, said)
        with open(os.path.join(ROOT, "tagpup_web.py"), encoding="utf-8") as handle:
            port = re.search(r"^PORT = (\d+)$", handle.read(), re.M).group(1)
        for step in ("What if: download uv 0.11.24", "What if: uv python install %s" % environments.PYTHON,
                     "What if: download the newest release of %s's latest channel with gh" % REPO,
                     "What if: check its SHA-256 against SHA256SUMS and its attestation",
                     "install_app.py --release", "install_app.py --service", "--port %s " % port,
                     "Dry run (-WhatIf). Nothing was changed."):
            self.assertIn(step, said, "each step printed; the port tagpup_web.PORT")
        self.assertEqual([], self.logged(self.gh_log), "a dry run runs no program: gh is found, never asked")
        self.assertEqual(before, tree(self.root, leave=("local", "roaming", "temp", "user")), "nothing written")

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
        self.assertTrue(os.path.isfile(os.path.join(self.app, "TagPup CLI.cmd")))
        self.assertIn("To install the service (an administrator's, once)", said, "no service is installed")
        xml = ElementTree.parse(os.path.join(self.app, install_app.SERVICE, install_app.SERVICE_ID + ".xml"))
        self.assertEqual(self.python, xml.findtext("executable"), "the host runs on the Python uv put there")
        self.assertIn('--home %s --port %d' % (self.root, port), xml.findtext("arguments"))
        self.assertTrue(os.path.isfile(os.path.join(self.app, install_app.SERVICE, install_app.HOST_BY_HAND)))

        uv = self.logged(self.uv_log)
        self.assertEqual([["--version"], ["python", "install", environments.PYTHON],
                          ["python", "find", environments.PYTHON]], uv[:3], "uv's pinned version, then its Python")
        self.assertEqual(["venv", "pip"], [args[0] for args in uv[3:]], "install_app.py found the same uv by name")
        attested = [args for args in self.logged(self.gh_log) if args[:1] == ["attestation"]]
        self.assertEqual([release.attestation_command(self.zip, REPO)[1:]] * 2, attested,
                         "the installer checks the attestation as install_app.py does, before running its code")
        for args in self.logged(self.uv_log) + self.logged(self.gh_log):
            for arg in args:
                if os.path.isabs(arg):   # the home's, or the release given
                    self.assertTrue(arg.startswith((self.root, self.out)), "nothing outside the home: %s" % arg)

        # Run again: the newest release of the channel and the service's files again, the home as it was.
        home_before = tree(self.root, leave=("app", "local", "roaming", "temp", "user", "logs"))
        os.remove(os.path.join(self.app, install_app.SERVICE, install_app.SERVICE_ID + ".xml"))
        os.remove(os.path.join(self.app, "TagPup CLI.cmd"))
        code, said = self.run_installer("-Port", str(port), "-WinSW", self.winsw)
        self.assertEqual(0, code, said)
        self.assertTrue(os.path.isfile(os.path.join(self.app, install_app.SERVICE, install_app.SERVICE_ID + ".xml")))
        self.assertTrue(os.path.isfile(os.path.join(self.app, "TagPup CLI.cmd")))
        self.assertIn(["release", "view", "--repo", REPO, "--json", "tagName", "--jq", ".tagName"],
                      self.logged(self.gh_log), "the latest channel's newest release, asked of gh")
        self.assertEqual(home_before, tree(self.root, leave=("app", "local", "roaming", "temp", "user", "logs")),
                         "the home is kept")
        self.assertEqual([], os.listdir(self.env["TEMP"]), "the download is removed")

    def test_an_older_build_served_under_the_newest_releases_name_is_refused(self):
        self.machine()
        newer, served = "20271231-235959-0123456789ab", os.path.join(self.root, "served")
        os.makedirs(served)
        name = release.ZIP % newer
        shutil.copyfile(self.zip, os.path.join(served, name))   # attested, its SHA256SUMS written to match
        with open(os.path.join(served, release.SUMS), "w", encoding="utf-8") as handle:
            handle.write("%s  %s\n" % (release.sha256(self.zip), name))
        standin(os.path.join(self.bin, "gh.exe"), GH % {"log": self.gh_log, "tag": newer, "assets": served})
        code, said = self.run_installer("-WinSW", self.winsw, "-Port", str(free_port()))
        self.assertEqual(1, code, said)
        self.assertIn("Nothing was installed: the zip GitHub served as release %s is version %s" % (newer, self.version),
                      said)
        self.assertFalse(os.path.exists(os.path.join(self.app, deploy.VERSIONS)))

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

    def test_without_ffmpeg_it_says_what_to_install_and_installs_nothing(self):
        self.machine(ffmpeg=False)
        code, said = self.run_installer("-Release", self.zip, "-WinSW", self.winsw, "-Port", str(free_port()))
        self.assertEqual(1, code, said)
        self.assertIn("Nothing was installed: %s" % config.FFMPEG_MISSING, said)
        self.assertFalse(os.path.exists(os.path.join(self.app, "current.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.app, deploy.VERSIONS)))


if __name__ == "__main__":
    unittest.main()
