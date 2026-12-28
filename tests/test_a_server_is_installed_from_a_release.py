"""I73: a server is installed from a release, with no checkout (scripts/install_app.py --release;
docs/plans/server-install-and-updates.md, U3).

Releases of a small repository of the test's own, made by scripts/build_release.py, are installed into an app folder of
the test's own, against a home that is a data folder: each version is its zip's, named by its VERSION.txt; its
environment is built from its own lock (uv a stand-in), once per lock; its one launcher, the CLI's, runs that
environment's Python against the home and updates nothing at its start; no server launcher is written and no running
server handed over or spoken of (a release's server is U4's host's). A fourth release removes the oldest version and the
environment no kept version uses. `latest` installs the release GitHub named, never an older attested zip served under
its name, and needs room for the code alone when the lock's environment is ready. An install cut short after the unzip leaves current.txt and the launchers on the version before, and
the next install finishes it. A disk without room, a home that is no data folder, GitHub not answering and another
install holding the lock each install nothing, saying why. The installer runs on a bare Python.
"""
import contextlib
import functools
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_release  # noqa: E402
import install_app  # noqa: E402
import own_home  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup import config, deploy  # noqa: E402
from tagpup.core import byte_lock, processes  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.deploy import environments, release  # noqa: E402
from tagpup.store import schema  # noqa: E402

LOCK_A = "flask==3.0.0 --hash=sha256:00\n"
LOCK_B = "flask==3.0.1 --hash=sha256:11\n"
#: The four releases: (the second of the commit's minute, its cu121 lock). Their versions sort in this order.
RELEASES = ((11, LOCK_A), (12, LOCK_B), (13, LOCK_B), (14, LOCK_B))


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tree(lock):
    """A small tree of TagPup's shape, whose schema is this checkout's and whose server passes its --check."""
    return {"tagpup_web.py": "import sys\nsys.exit(0 if '--check' in sys.argv else 3)\n",
            "tagpup_cli.py": "print('the CLI')\n",
            "tagpup/__init__.py": "",
            "tagpup/store/__init__.py": "",
            "tagpup/store/schema.py": "LATEST = %d\nBASELINE = %d\n" % (schema.LATEST, schema.BASELINE),
            "scripts/a_program.py": "print('a program')\n",
            "scripts/Install-TagPup.ps1": "Write-Host 'the installer'\n",
            "web/index.html": "<p>a page</p>\n",
            "locks/cpu.txt": "flask==3.0.0 --hash=sha256:22\n",
            "locks/cu121.txt": lock}


def git(repo, second, *args):
    when = "2026-12-27T10:11:%02d+00:00" % second
    done = processes.run(["git", "-c", "user.name=Release Test", "-c", "user.email=release@example.invalid",
                          "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", "-C", repo] + list(args),
                         capture_output=True, text=True, timeout=60,
                         env=dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when))
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def build_releases(folder):
    """[(version, zip path)] of RELEASES, each built by build_release from its own commit into a folder of its own."""
    repo = os.path.join(folder, "repo")
    os.makedirs(repo)
    git(repo, 0, "init", "-q")
    git(repo, 0, "config", "core.autocrlf", "false")   # the locks' bytes as written: their environments' names
    built = []
    for second, lock in RELEASES:
        for name, text in tree(lock).items():
            os.makedirs(os.path.dirname(os.path.join(repo, name)), exist_ok=True)
            with open(os.path.join(repo, name), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
        git(repo, second, "add", "-A")
        git(repo, second, "commit", "-q", "--allow-empty", "-m", "release %d" % second)
        out = os.path.join(folder, "release-%d" % second)
        version = build_release.build(git(repo, second, "rev-parse", "HEAD"), out, repo=repo,
                                      say=lambda line: None)["version"]
        built.append((version, os.path.join(out, release.ZIP % version)))
    return built


class Uv:
    """uv as tagpup.deploy.environments runs it: `venv` makes the environment's python; `pip sync` answers `sync`."""

    def __init__(self, sync=0):
        self.made, self.sync = [], sync

    def __call__(self, args, **kwargs):
        if args[1] == "venv":
            self.made.append(os.path.basename(args[-1]))
            os.makedirs(os.path.dirname(environments.python_of(args[-1])))
            open(environments.python_of(args[-1]), "w").close()
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, self.sync, "", "No space left on device" if self.sync else "")


class AServerInstalledFromARelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = own_home.for_class(cls, prefix="tagpup_releases_")
        cls.releases = build_releases(cls.made.root)

    def setUp(self):
        self.home = own_home.for_test(self)
        self.app = os.path.join(self.home.root, "app")
        with open(os.path.join(self.home.root, config.MACHINE_ROOTS_FILE), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        self.envs = os.path.join(self.app, install_app.ENVS)
        self.attested, self.said = [], []
        self.hand_over = mock.Mock(return_value=True)   # no server is started in a test's home

    def install(self, which, uv=None, variant=install_app.DEFAULT_VARIANT):
        """Install release `which` (0-3) as `--release <zip> --apply` does: under the install lock, attested."""
        uv = uv or Uv()
        held = install_app.take_install_lock(self.app, self.said.append)
        try:
            return install_app.install_release(self.app, self.home.root, self.releases[which][1], variant, apply=True,
                                               say=self.said.append, verify=self.attested.append,
                                               build=functools.partial(environments.environment, run=uv))
        finally:
            held.release()

    def main(self, *args):
        """install_app.main's exit code and what it printed."""
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = install_app.main(list(args))
        return code, printed.getvalue()

    def latest(self, tag, which, free=1 << 40):
        """`--release latest --apply`'s exit code and what it printed, GitHub naming the release `tag` and serving
        release `which`'s zip under that tag's file name, with a SHA256SUMS written to match and its attestation
        passing (as a genuine older build's does: it proves the workflow, not the tag); `free` bytes on the disk."""
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/TagPup", "channel": "prerelease", "variant": "cu121"}, handle)
        source, name = self.releases[which][1], release.ZIP % tag

        def fetch(found, folder, values):
            os.makedirs(folder, exist_ok=True)
            shutil.copyfile(source, os.path.join(folder, name))
            with open(os.path.join(folder, release.SUMS), "w", encoding="utf-8") as handle:
                handle.write("%s  %s\n" % (release.sha256(source), name))
            return {name: os.path.join(folder, name)}

        found = release.Release(tag, {name: "https://example.invalid/" + name})
        with mock.patch.object(release, "find", return_value=found), \
                mock.patch.object(release, "fetch", side_effect=fetch), \
                mock.patch.object(release, "attested_by", return_value=self.attested.append), \
                mock.patch.object(environments, "free_bytes", return_value=free), \
                mock.patch.object(install_app.launches, "hand_over", self.hand_over):
            return self.main("--release", "latest", "--to", self.app, "--home", self.home.root, "--apply")

    def launcher(self, name):
        with open(os.path.join(self.app, name), encoding="utf-8", newline="") as handle:
            return handle.read()

    def test_each_release_runs_its_own_environment_and_a_fourth_removes_the_oldest(self):
        uv = Uv()
        versions = [version for version, _zip in self.releases]
        name, removed, python = self.install(0, uv)
        self.assertEqual((versions[0], []), (name, removed))
        self.assertEqual(versions[0], install_app.read_current(self.app))
        self.assertEqual(environments.python_of(os.path.join(self.envs, digest(LOCK_A))), python)
        self.assertTrue(os.path.isfile(os.path.join(self.app, "versions", name, "tagpup_web.py")))
        self.assertEqual([self.releases[0][1]], self.attested, "its attestation checked")
        self.assertEqual(["TagPup CLI.cmd"], list(install_app.RELEASE_LAUNCHERS))
        for launcher, (script, args) in install_app.RELEASE_LAUNCHERS.items():
            text = self.launcher(launcher)
            self.assertIn('set "TAGPUP_HOME=%s"' % self.home.root, text)
            self.assertIn('"%s" "%%~dp0versions\\%%TAGPUP_VERSION%%\\%s" %s' % (python, script, args), text)
            self.assertNotIn("--if-changed", text, "a release's launcher updates nothing at its start")
            self.assertNotIn("\n", text.replace("\r\n", ""), "cmd.exe wants CRLF throughout")
        for which in (1, 2):   # beside it: the second with a new lock, the third with the second's
            self.assertEqual([], self.install(which, uv)[1])
        self.assertIn(environments.python_of(os.path.join(self.envs, digest(LOCK_B))), self.launcher("TagPup CLI.cmd"))
        self.assertEqual([digest(LOCK_A), digest(LOCK_B)], uv.made, "one environment per lock")
        name, removed, _python = self.install(3, uv)
        self.assertEqual([versions[0]], removed, "KEEP versions kept")
        self.assertEqual(versions[1:], install_app.versions(self.app))
        self.assertEqual([digest(LOCK_B)], sorted(n for n in os.listdir(self.envs)
                                                  if os.path.isdir(os.path.join(self.envs, n))),
                         "the environment no kept version uses is removed")
        self.assertIn("removed      %s (no version kept uses it)" % os.path.join(self.envs, digest(LOCK_A)), self.said)

    def test_latest_installs_the_release_github_named_and_never_another_zip_under_its_name(self):
        """An older attested zip served as the newest release's asset is refused: the zip is checked against the tag
        GitHub named, not against itself."""
        versions = [version for version, _zip in self.releases]
        self.install(1)
        code, printed = self.latest(versions[3], 2)
        self.assertEqual(1, code, printed)
        self.assertIn("Nothing was installed: the zip is of %s, not of the release %s." % (versions[2], versions[3]),
                      printed)
        self.assertEqual(versions[1], install_app.read_current(self.app))
        self.assertNotIn(versions[2], install_app.versions(self.app), "nothing unpacked")
        code, printed = self.latest(versions[2], 2)
        self.assertEqual(0, code, printed)
        self.assertIn("Installed %s." % versions[2], printed)
        self.assertEqual(versions[2], install_app.read_current(self.app))
        self.assertFalse(os.path.exists(os.path.join(self.app, install_app.UPDATES, versions[2])),
                         "the download is removed once it is installed")

    def test_latest_with_its_lock_s_environment_ready_needs_room_for_the_code_alone(self):
        versions = [version for version, _zip in self.releases]
        self.install(1)   # the lock of the release 2 is that of 1, its environment built
        code, printed = self.latest(versions[2], 2, free=1 << 30)
        self.assertEqual(0, code, printed)
        self.assertEqual(versions[2], install_app.read_current(self.app))

    def test_a_release_install_starts_no_server_and_leaves_the_running_one_alone(self):
        """The owner's installed TagPup answers on its port while a staging home's release is installed: no TagPup.cmd
        is written (it would share the owner's server records, port and doors, and make way for the owner's server), no
        hand-over is run, and nothing is said of the owner's server as if the release replaced it."""
        versions = [version for version, _zip in self.releases]
        self.install(1)
        owners = {"version": "20261201-000000-aaaaaaaaaaaa", "pid": 4242, "ports": {"tagpup": 8090}}
        with mock.patch.object(install_app.launches, "running", return_value=[owners]), \
                mock.patch.object(install_app.launches, "hand_over", self.hand_over):
            code, printed = self.main("--release", self.releases[2][1], "--to", self.app, "--home", self.home.root,
                                      "--apply", "--local-build")
        self.assertEqual(0, code, printed)
        self.assertEqual(versions[2], install_app.read_current(self.app))
        self.assertEqual(["TagPup CLI.cmd"], sorted(n for n in os.listdir(self.app) if n.endswith(".cmd")))
        self.hand_over.assert_not_called()
        self.assertNotIn("running ", printed)
        self.assertNotIn("4242", printed)

    def test_the_lock_is_the_variant_machine_json_names(self):
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/TagPup", "channel": "prerelease", "variant": "cpu"}, handle)
        variant = install_app.variant_of(self.home.root)
        self.assertEqual("cpu", variant)
        python = self.install(0, variant=variant)[2]
        self.assertEqual(environments.python_of(os.path.join(self.envs, digest("flask==3.0.0 --hash=sha256:22\n"))),
                         python)

    def test_a_change_of_variant_keeps_the_environment_the_earlier_version_runs_on(self):
        """machine.json's variant changed from cpu to cu121 between two installs: the earlier version, which a server
        may still run, keeps the cpu environment it was installed with."""
        self.install(0, variant="cpu")
        cpu = os.path.join(self.envs, digest("flask==3.0.0 --hash=sha256:22\n"))
        self.install(1)
        self.assertTrue(os.path.isfile(os.path.join(cpu, environments.READY)))
        self.assertTrue(os.path.isdir(os.path.join(self.envs, digest(LOCK_B))))

    def test_an_environment_being_built_is_never_removed_under_its_build(self):
        """An update builds a new lock's environment (its folder there, no ready mark yet) while an install removes the
        environments no kept version uses: the one under its build's lock is kept, and removed once let go."""
        self.install(0)
        building = os.path.join(self.envs, digest(LOCK_B))
        os.makedirs(os.path.join(building, "Lib"))
        kept = [os.path.join(self.app, "versions", self.releases[0][0], "locks", "cu121.txt")]
        held = environments.build_lock(building)
        self.assertTrue(held.acquire(wait=20))
        try:
            self.assertEqual([], environments.remove_unused(self.envs, kept))
            self.assertTrue(os.path.isdir(os.path.join(building, "Lib")))
        finally:
            held.release()
        self.assertEqual([digest(LOCK_B)], environments.remove_unused(self.envs, kept))
        self.assertFalse(os.path.exists(building))

    def test_an_install_cut_short_after_the_unzip_leaves_the_version_before(self):
        before = self.install(0)[0]
        launcher = self.launcher("TagPup CLI.cmd")
        with self.assertRaises(environments.EnvironmentRefused):
            self.install(1, Uv(sync=1))   # the disk filled while the environment was built
        self.assertEqual(before, install_app.read_current(self.app))
        self.assertEqual(launcher, self.launcher("TagPup CLI.cmd"), "the launcher still runs the version before")
        self.assertFalse(os.path.exists(os.path.join(self.envs, digest(LOCK_B), environments.READY)))
        name = self.install(1)[0]
        self.assertEqual(self.releases[1][0], name)
        self.assertEqual(name, install_app.read_current(self.app), "the next install finishes it")

    def test_what_stops_an_install_installs_nothing_and_says_why(self):
        zip_path = self.releases[0][1]
        release_args = ("--release", zip_path, "--to", self.app, "--home", self.home.root, "--apply",
                        "--local-build", "--no-restart")
        with mock.patch.object(environments, "free_bytes", return_value=1 << 30):
            code, printed = self.main(*release_args)
        self.assertEqual(1, code)
        self.assertIn("Nothing was installed: the disk of %s has 1.0 GB free" % self.envs, printed)
        self.assertIn("a new environment among it", printed)
        held = byte_lock.Lock(os.path.join(self.app, deploy.INSTALL_LOCK))
        self.assertTrue(held.acquire(wait=20))
        try:
            with mock.patch.object(install_app, "INSTALL_WAIT", 0):
                code, printed = self.main(*release_args)
        finally:
            held.release()
        self.assertEqual(1, code)
        self.assertIn("another install has not finished in 0 s; nothing was installed.", printed)
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/TagPup", "channel": "latest", "variant": "cu121"}, handle)
        with mock.patch.object(release, "find", side_effect=Unavailable("GitHub did not answer")):
            code, printed = self.main("--release", "latest", "--to", self.app, "--home", self.home.root, "--apply")
        self.assertEqual((1, "Nothing was installed: GitHub did not answer. Try again later.\n"), (code, printed))
        self.assertFalse(os.path.exists(os.path.join(self.app, "versions")))
        self.assertIsNone(install_app.read_current(self.app))

    def test_the_home_is_a_data_folder_never_a_checkout_and_the_folder_is_named(self):
        bare = os.path.join(self.home.root, "bare")
        in_checkout = os.path.join(self.made.root, "repo", "home")
        for folder in (bare, in_checkout):
            os.makedirs(folder)
        with open(os.path.join(in_checkout, config.MACHINE_ROOTS_FILE), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        try:
            for home, sentence in ((bare, "holds no %s" % config.MACHINE_ROOTS_FILE),
                                   (in_checkout, "is in the checkout %s" % os.path.join(self.made.root, "repo"))):
                code, printed = self.main("--release", self.releases[0][1], "--to", self.app, "--home", home)
                self.assertEqual(1, code)
                self.assertIn("Nothing was installed: %s %s" % (home, sentence), printed)
        finally:
            shutil.rmtree(in_checkout)
        code, printed = self.main("--release", self.releases[0][1], "--home", self.home.root)
        self.assertEqual(1, code)
        self.assertIn("--release needs --to", printed, "never the checkout install's folder by default")
        self.assertFalse(os.path.exists(self.app))

    def test_the_installer_runs_on_a_bare_python(self):
        """Before any environment exists: the standard library and TagPup's own modules, no site-packages (-S)."""
        version, zip_path = self.releases[0]
        done = processes.run([getattr(sys, "_base_executable", sys.executable), "-I", "-S",
                              os.path.join(ROOT, "scripts", "install_app.py"), "--release", zip_path, "--to", self.app,
                              "--home", self.home.root, "--local-build"],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn(os.path.join(self.app, "versions", version), done.stdout)
        self.assertIn("Dry run. Nothing was changed.", done.stdout)
        self.assertFalse(os.path.exists(self.app))


if __name__ == "__main__":
    unittest.main()
