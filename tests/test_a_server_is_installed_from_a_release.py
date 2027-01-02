"""I73, I82: a server is installed from a release, with no checkout, through the one install path the update takes too
(tagpup.deploy.install; scripts/install_app.py --release; docs/plans/server-install-and-updates.md, U3 and "The service
installs itself").

Releases of a small repository of the test's own, made by scripts/build_release.py, are installed into an app folder of
the test's own, against a home that is a data folder: each version is its zip's, named by its VERSION.txt; its
environment is built from its own lock (uv a stand-in, found by its full path on PATH), once per lock, its --check run
(a stand-in) before current.txt names it; no launcher is written and no running server handed over or spoken of (a
release's server is U4's host's). A fourth release removes the oldest version and the environment no kept version uses,
but never the version the host's state would roll back to or rolled back to. `latest` installs the release GitHub
named, never an older attested zip served under its name, nor a zip given with the tag of a drop it is not of (--tag),
and needs room for the code alone when the lock's environment is ready. An install cut short after the unzip, or stopped there, leaves current.txt on the version before, and the next
install finishes it; a lock changed in the version's folder after the unzip builds nothing. Two installs at once take
turns at the unzip and the prune only: one is never kept waiting by the other's build. A disk without room, a home in a
checkout, GitHub not answering and another install holding the lock each install nothing, saying why; a home with no
machine_roots.json yet is installed for (the host says it). The installer runs on a bare Python.

I86: an administrator runs a drop's install_app.py --release by hand, elevated, or a service is registered as
LocalSystem: refused, nothing under the home or the installed folder opened; the service's account and a window not
elevated install. Every other test here runs as an account not elevated (the token's facts given: GitHub's runner is an
elevated administrator).
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest
import zipfile
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_release  # noqa: E402
import install_app  # noqa: E402
import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup import config, deploy, launcher  # noqa: E402
from tagpup.core import byte_lock, processes, serving  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.deploy import account, environments, host, release  # noqa: E402
from tagpup.deploy import install as installs  # noqa: E402
from tagpup.store import schema  # noqa: E402
import not_elevated  # noqa: E402

LOCK_A = "flask==3.0.0 --hash=sha256:00\n"
LOCK_B = "flask==3.0.1 --hash=sha256:11\n"
#: A token's facts (account.WindowsFacts): an account of this machine, not elevated, the account a desktop sandbox
#: installs as; the service's own virtual account; and on a domain controller, the gMSA the owner made by the guide.
OWNER = not_elevated.FACTS
SERVICE = OWNER._replace(user=host.service_sid("TagPup"))
DOMAIN = "S-1-5-21-1444444444-1555555555-1666666666-"
GMSA = account.WindowsFacts(DOMAIN + "1105", False, ((DOMAIN + "515", "Domain Computers"), ("S-1-5-6", "SERVICE")),
                            ("SeChangeNotifyPrivilege",), True)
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
    """uv as tagpup.deploy.environments runs it: `venv` makes the environment's python (after `hold`, when given);
    `pip sync` answers `sync`."""

    def __init__(self, sync=0, hold=None):
        self.made, self.sync, self.hold, self.argv = [], sync, hold, []

    def __call__(self, args, **kwargs):
        self.argv.append(list(args))
        if args[1] == "venv":
            if self.hold:
                self.hold()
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
        self.real_environment = environments.environment
        self.home = own_home.for_test(self)
        self.app = os.path.join(self.home.root, "app")
        with open(os.path.join(self.home.root, config.MACHINE_ROOTS_FILE), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        self.envs = os.path.join(self.app, deploy.ENVS)
        self.attested, self.said, self.checked = [], [], []
        self.hand_over = mock.Mock(return_value=True)   # no server is started in a test's home
        # gh and uv where a server's PATH has them, stand-ins: what runs them is a stand-in too (Uv, attested).
        tools = os.path.join(self.home.root, "tools")
        os.makedirs(tools)
        for name in ("gh.exe", "uv.exe"):
            open(os.path.join(tools, name), "w").close()
        for patched in (mock.patch.dict(os.environ, {"PATH": tools + os.pathsep + os.environ.get("PATH", "")}),
                        mock.patch.object(launcher, "starts", side_effect=self.starts)):
            patched.start()
            self.addCleanup(patched.stop)
        not_elevated.for_test(self)

    def starts(self, python, code, home):
        """The version's --check: it starts."""
        self.checked.append((python, code, home))

    def install(self, which, uv=None, variant=install_app.DEFAULT_VARIANT, app=None, **kwargs):
        """Install release `which` (0-3) as `--release <zip> --apply` does: tagpup.deploy.install, attested, then
        current.txt."""
        app = app or self.app
        done = installs.install(app, self.home.root, self.releases[which][1], variant, say=self.said.append,
                                verify=self.attested.append, run=uv or Uv(), **kwargs)
        serving.write_current(app, done.name)
        return done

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

    def launchers(self):
        return sorted(name for name in os.listdir(self.app) if name.endswith(".cmd"))

    def test_each_release_runs_its_own_environment_and_a_fourth_removes_the_oldest(self):
        uv = Uv()
        versions = [version for version, _zip in self.releases]
        done = self.install(0, uv)
        self.assertEqual((versions[0], []), (done.name, done.removed))
        self.assertEqual(versions[0], install_app.read_current(self.app))
        self.assertEqual(environments.python_of(os.path.join(self.envs, digest(LOCK_A))), done.python)
        self.assertTrue(os.path.isfile(os.path.join(self.app, "versions", done.name, "tagpup_web.py")))
        self.assertEqual([self.releases[0][1]], self.attested, "its attestation checked")
        self.assertEqual([(done.python, done.folder, self.home.root)], self.checked, "its --check, on its environment")
        self.assertEqual([], self.launchers(), "a release install writes no launcher: its server is the host's")
        sync = uv.argv[-1]
        self.assertTrue(os.path.isabs(sync[0]) and sync[1:3] == ["pip", "sync"], sync)
        self.assertTrue({"--no-build", "--require-hashes"} <= set(sync), "from wheels alone, every hash checked")
        for which in (1, 2):   # beside it: the second with a new lock, the third with the second's
            self.assertEqual([], self.install(which, uv).removed)
        self.assertEqual([digest(LOCK_A), digest(LOCK_B)], uv.made, "one environment per lock")
        done = self.install(3, uv)
        self.assertEqual([versions[0]], done.removed, "KEEP versions kept")
        self.assertEqual(versions[1:], install_app.versions(self.app))
        self.assertEqual([digest(LOCK_B)], sorted(n for n in os.listdir(self.envs)
                                                  if os.path.isdir(os.path.join(self.envs, n))),
                         "the environment no kept version uses is removed")
        self.assertIn("removed      %s (no version kept uses it)" % os.path.join(self.envs, digest(LOCK_A)), self.said)

    def test_latest_installs_the_release_github_named_and_never_another_zip_under_its_name(self):
        """An older attested zip served as the newest release's asset is refused: the zip is checked against the tag
        GitHub named, not against itself. So is a zip given with the tag of the drop it lies in (--tag, the host's)."""
        versions = [version for version, _zip in self.releases]
        self.install(1)
        code, printed = self.latest(versions[3], 2)
        self.assertEqual(1, code, printed)
        self.assertIn("Nothing was installed: the zip is of %s, not of the release %s." % (versions[2], versions[3]),
                      printed)
        code, printed = self.main("--release", self.releases[2][1], "--tag", versions[3], "--to", self.app, "--home",
                                  self.home.root, "--apply", "--local-build")
        self.assertEqual(1, code, printed)
        self.assertIn("Nothing was installed: the zip is of %s, not of the release %s." % (versions[2], versions[3]),
                      printed)
        self.assertEqual(versions[1], install_app.read_current(self.app))
        self.assertNotIn(versions[2], install_app.versions(self.app), "nothing unpacked")
        code, printed = self.latest(versions[2], 2)
        self.assertEqual(0, code, printed)
        self.assertIn("\nInstalled %s.\n" % versions[2], printed)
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
        self.assertEqual([], self.launchers())
        self.hand_over.assert_not_called()
        self.assertNotIn("running ", printed)
        self.assertNotIn("4242", printed)

    def test_an_elevated_or_system_account_installs_nothing_and_opens_nothing_under_the_home_or_the_app(self):
        """I86 (P-S20): the administrator repairs by hand, running the drop's install_app.py --release elevated: refused
        before machine.json, current.txt or a version is opened, through main and through install() alike."""
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/TagPup", "channel": "latest", "variant": "cpu"}, handle)
        real_open, opened = open, []

        def watched(path, *args, **kwargs):
            opened.append(os.path.abspath(str(path)))
            return real_open(path, *args, **kwargs)
        for who, facts, said in (("an administrator, elevated", OWNER._replace(administrator=True),
                                  "runs as %s, elevated" % OWNER.user),
                                 ("LocalSystem", OWNER._replace(user="S-1-5-18"),
                                  "runs as the system account (LocalSystem)")):
            with self.subTest(who), mock.patch.object(account, "token_facts", return_value=facts), \
                    mock.patch("builtins.open", watched):
                code, printed = self.main("--release", self.releases[0][1], "--to", self.app, "--home", self.home.root,
                                          "--local-build", "--apply")
                with self.assertRaisesRegex(release.ReleaseRefused, "written by the service's account alone"):
                    installs.install(self.app, self.home.root, self.releases[0][1], "cpu", say=self.said.append,
                                     local_build=True)
            self.assertEqual(1, code, printed)
            self.assertIn("Nothing was installed: this install %s, and the installed folder is written by the "
                          "service's account alone" % said, printed)
            self.assertEqual([], [path for path in opened if path.startswith(self.home.root)], "nothing opened")
            self.assertFalse(os.path.exists(self.app), "nothing made")
        for who, facts in (("the service's own account", SERVICE), ("a window not elevated", OWNER)):
            with self.subTest(who):
                self.assertIsNone(installs.refusal(facts))

    def test_on_a_domain_controller_the_gmsa_installs_and_an_account_in_a_group_that_administers_it_does_not(self):
        """I86 on a domain controller (owner, Q2: "A"): the host starts the drop's install as the gMSA the XML names,
        which installs; the same account in Domain Admins, or a domain user's window holding a user's privileges,
        installs nothing, the sentence naming the group or right. An administrator of the domain in a window not
        elevated (UAC filters the token) is told the service installs, never a command taking them out of a group;
        the controller's Administrator, elevated, is told so once, its SID once."""
        self.install(1)
        with mock.patch.object(account, "token_facts", return_value=GMSA), \
                mock.patch.object(install_app.launches, "hand_over", self.hand_over):
            code, printed = self.main("--release", self.releases[2][1], "--to", self.app, "--home", self.home.root,
                                      "--apply", "--local-build")
        self.assertEqual(0, code, printed)
        self.assertEqual(self.releases[2][0], install_app.read_current(self.app))
        in_admins = GMSA._replace(groups=GMSA.groups + ((DOMAIN + "512", "Domain Admins"),))
        with mock.patch.object(account, "token_facts", return_value=in_admins):
            code, printed = self.main("--release", self.releases[3][1], "--to", self.app, "--home", self.home.root,
                                      "--apply", "--local-build")
        self.assertEqual(1, code, printed)
        self.assertIn("Nothing was installed: this install runs as the account %s on a domain controller" % GMSA.user,
                      printed)
        self.assertIn("it is in Domain Admins", printed)
        self.assertEqual(self.releases[2][0], install_app.read_current(self.app), "nothing installed")
        user = OWNER._replace(controller=True, privileges=("SeChangeNotifyPrivilege", "SeIncreaseWorkingSetPrivilege"))
        self.assertIn("it holds SeIncreaseWorkingSetPrivilege", installs.refusal(user))
        filtered = account.WindowsFacts(DOMAIN + "1104", False, (
            (DOMAIN + "512", "Domain Admins"), ("S-1-5-32-544", "Administrators"), (DOMAIN + "513", "Domain Users")),
            ("SeChangeNotifyPrivilege", "SeShutdownPrivilege"), True)
        elevated = filtered._replace(administrator=True)
        for who, facts in (("a domain admin's window, not elevated", filtered), ("the Administrator, elevated", elevated)):
            with self.subTest(who):
                why = installs.refusal(facts)
                self.assertIn("a release is installed by the service's group-managed service account alone", why)
                self.assertNotIn("Remove-ADGroupMember", why, "never a command taking the runner out of a group")
                self.assertEqual(1, why.count(facts.user), why)

    def test_the_lock_is_the_variant_machine_json_names(self):
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/TagPup", "channel": "prerelease", "variant": "cpu"}, handle)
        variant = install_app.variant_of(self.home.root)
        self.assertEqual("cpu", variant)
        python = self.install(0, variant=variant).python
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
        before = self.install(0).name
        with self.assertRaises(environments.EnvironmentRefused):
            self.install(1, Uv(sync=1))   # the disk filled while the environment was built
        self.assertEqual(before, install_app.read_current(self.app))
        self.assertFalse(os.path.exists(os.path.join(self.envs, digest(LOCK_B), environments.READY)))
        name = self.install(1).name
        self.assertEqual(self.releases[1][0], name)
        self.assertEqual(name, install_app.read_current(self.app), "the next install finishes it")

    def test_an_install_stopped_once_it_has_unzipped_leaves_current_txt_and_the_next_finishes_it(self):
        """I82: the service stopped (or the machine lost power) between the unzip and the environment's build: the
        version is there, unpacked whole, with no environment and nothing naming it; the next install takes it again
        and finishes."""
        before = self.install(0).name

        class Stopped(BaseException):
            pass

        def stop():
            raise Stopped()
        uv = Uv()
        with self.assertRaises(Stopped):
            installs.install(self.app, self.home.root, self.releases[1][1], install_app.DEFAULT_VARIANT,
                             say=self.said.append, verify=self.attested.append, run=uv, go_on=stop)
        self.assertEqual(before, install_app.read_current(self.app))
        self.assertIn(self.releases[1][0], installs.versions(self.app), "unpacked whole")
        self.assertEqual([], uv.argv, "no environment was begun")
        done = self.install(1, uv)
        self.assertEqual(self.releases[1][0], install_app.read_current(self.app))
        self.assertEqual([digest(LOCK_B)], uv.made)
        self.assertEqual([], done.removed)

    def test_a_lock_changed_in_the_versions_folder_after_the_unzip_builds_nothing(self):
        """I82: the version's folder is the service account's to write: a lock changed there between `take` and the
        build is not the one release.json names, so nothing is built and current.txt stays."""
        before = self.install(0).name
        lock = os.path.join(self.app, deploy.VERSIONS, self.releases[1][0], deploy.LOCKS, "cu121.txt")

        def changed():
            if os.path.isfile(lock):
                with open(lock, "w", encoding="utf-8") as handle:
                    handle.write("evil==1.0 --hash=sha256:66\n")
        uv = Uv()
        with self.assertRaisesRegex(environments.EnvironmentRefused, "not the one its release's release.json names"):
            installs.install(self.app, self.home.root, self.releases[1][1], install_app.DEFAULT_VARIANT,
                             say=self.said.append, verify=self.attested.append, run=uv, go_on=changed)
        self.assertEqual([], uv.argv, "nothing was built")
        self.assertEqual(before, install_app.read_current(self.app))
        self.assertFalse(os.path.exists(os.path.join(self.envs, digest("evil==1.0 --hash=sha256:66\n"))))

    def test_the_prune_never_removes_the_version_the_host_rolls_back_to_or_rolled_back_to(self):
        """I82: an update arrived (the host's state keeps `previous` until it has come up), or the host rolled back
        (`rolled_back.to`, which current.txt names until a later update): a fourth install keeps that version, which
        would otherwise be the oldest and removed, and its environment."""
        versions = [version for version, _zip in self.releases]
        for kept in ({"previous": versions[0]}, {"rolled_back": {"from": versions[2], "to": versions[0], "why": "x"}}):
            app = os.path.join(self.home.root, "app-%s" % sorted(kept)[0])
            with self.subTest(kept=sorted(kept)[0]):
                for which in (0, 1, 2):
                    self.install(which, app=app)
                os.makedirs(os.path.join(app, host.HOST))
                with open(os.path.join(app, host.HOST, host.STATE), "w", encoding="utf-8") as handle:
                    json.dump(dict(kept, running=versions[2]), handle)
                done = self.install(3, app=app)
                self.assertEqual([], done.removed)
                self.assertEqual(versions, installs.versions(app))
                self.assertTrue(os.path.isfile(os.path.join(app, deploy.ENVS, digest(LOCK_A), environments.READY)),
                                "the environment it runs on is kept")

    def test_two_installs_at_once_wait_for_each_other_only_at_the_unzip_and_the_prune(self):
        """I82: the update's stage builds a new lock's environment (an hour, at most) while the owner installs a release
        by hand: the by-hand one unzips, checks and prunes at once (the lock waited for 0 s), the build goes on, and
        then the update's own prune runs; nothing either needs is removed."""
        versions = [version for version, _zip in self.releases]
        self.install(1)   # LOCK_B's environment built
        building, go, results = threading.Event(), threading.Event(), []
        uv = Uv(hold=lambda: (building.set(), go.wait(30)))
        update = threading.Thread(target=lambda: results.append(installs.install(
            self.app, self.home.root, self.releases[0][1], install_app.DEFAULT_VARIANT, say=self.said.append,
            verify=self.attested.append, run=uv)))
        update.start()
        try:
            wait_until(building.is_set, what="the update's build of LOCK_A's environment")
            by_hand = installs.install(self.app, self.home.root, self.releases[2][1], install_app.DEFAULT_VARIANT,
                                       say=self.said.append, verify=self.attested.append, run=Uv(), wait=0)
            self.assertTrue(update.is_alive(), "the by-hand install did not wait for the build")
        finally:
            go.set()
            update.join(30)
        self.assertEqual((versions[2], []), (by_hand.name, by_hand.removed))
        self.assertEqual([versions[0]], [done.name for done in results], "the update finished too")
        self.assertEqual(versions[:3], installs.versions(self.app))
        for lock in (LOCK_A, LOCK_B):
            self.assertTrue(os.path.isfile(os.path.join(self.envs, digest(lock), environments.READY)))

    def test_a_by_hand_install_of_an_older_release_is_not_pruned_before_current_txt_names_it(self):
        """I82: the owner installs a release older than the newest three by hand, and another install arrives as
        current.txt is about to be written: it waits its turn, so current.txt never names a version that is gone."""
        for which in (1, 2, 3):
            self.install(which)
        older, write, met = self.releases[0][0], serving.write_current, []

        def another_arrives(app, name):
            try:
                installs.install(app, self.home.root, self.releases[3][1], install_app.DEFAULT_VARIANT,
                                 say=self.said.append, verify=self.attested.append, run=Uv())
            except installs.Busy:
                met.append("waits")
            write(app, name)

        with mock.patch.object(serving, "write_current", side_effect=another_arrives), \
                mock.patch.object(environments, "environment", side_effect=self.built), \
                mock.patch.object(release, "attested_by", return_value=self.attested.append):
            with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
                json.dump({"repo": "example-owner/TagPup", "channel": "latest", "variant": "cu121"}, handle)
            code, printed = self.main("--release", self.releases[0][1], "--to", self.app, "--home", self.home.root,
                                      "--apply", "--no-restart")
        self.assertEqual(0, code, printed)
        self.assertEqual(older, install_app.read_current(self.app))
        self.assertTrue(os.path.isdir(os.path.join(self.app, deploy.VERSIONS, older)), "current.txt names nothing")
        self.assertEqual(["waits"], met)

    def test_a_version_another_install_pruned_while_its_environment_built_is_not_installed(self):
        """I82: the same older release, pruned during its build by an install that finished meanwhile: the by-hand
        install says so and leaves current.txt as it was, and running it again installs it."""
        for which in (1, 2, 3):
            self.install(which)
        before, steps = install_app.read_current(self.app), []

        def meanwhile():
            steps.append(1)
            if len(steps) == 2:   # its environment built, its --check not yet run
                self.install(3)
        with self.assertRaisesRegex(release.ReleaseRefused, "removed version .* while this one built"):
            self.install(0, go_on=meanwhile)
        self.assertEqual(before, install_app.read_current(self.app))
        self.assertEqual(self.releases[0][0], self.install(0).name)

    def test_a_zip_that_unpacks_without_bound_is_refused_before_it_is_read(self):
        """I82: a release whose asset and SHA256SUMS were replaced on the way (P-S18's case): the running server asks
        the zip its version and lock before gh has proved it, and reads no more of either than a release's holds."""
        folder = os.path.join(self.home.root, "bomb")
        os.makedirs(folder)
        zip_path = os.path.join(folder, release.ZIP % "bomb")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(config.VERSION_FILE, "20260101-000000-0123456789ab\n" + " " * release.MOST_ANSWER)
            archive.writestr("%s/cu121.txt" % deploy.LOCKS, LOCK_A)
        with open(os.path.join(folder, release.SUMS), "w", encoding="utf-8") as handle:
            handle.write("%s  %s\n" % (release.sha256(zip_path), os.path.basename(zip_path)))
        with self.assertRaisesRegex(release.ReleaseRefused, "VERSION.txt is too large"):
            installs.install(self.app, self.home.root, zip_path, install_app.DEFAULT_VARIANT, say=self.said.append,
                             verify=self.attested.append, run=Uv())
        self.assertEqual([], self.attested)
        self.assertEqual([], installs.versions(self.app))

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
        self.assertIn("Nothing was installed: another install has not finished in 0 s. Try again later.", printed)
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/TagPup", "channel": "latest", "variant": "cu121"}, handle)
        with mock.patch.object(release, "find", side_effect=Unavailable("GitHub did not answer")):
            code, printed = self.main("--release", "latest", "--to", self.app, "--home", self.home.root, "--apply")
        self.assertEqual((1, "Nothing was installed: GitHub did not answer. Try again later.\n"), (code, printed))
        self.assertFalse(os.path.exists(os.path.join(self.app, "versions")))
        self.assertIsNone(install_app.read_current(self.app))

    def built(self, envs, lock_path, sha256=None, run=None):
        """environments.environment for a run through install_app.main, which hands no uv of its own."""
        return self.real_environment(envs, lock_path, sha256=sha256, run=Uv())

    def test_the_home_is_a_data_folder_never_a_checkout_and_the_folder_is_named(self):
        bare = os.path.join(self.home.root, "bare")
        in_checkout = os.path.join(self.made.root, "repo", "home")
        for folder in (bare, in_checkout):
            os.makedirs(folder)
        with open(os.path.join(in_checkout, config.MACHINE_ROOTS_FILE), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        try:
            code, printed = self.main("--release", self.releases[0][1], "--to", self.app, "--home", in_checkout)
            self.assertEqual(1, code)
            self.assertIn("Nothing was installed: %s is in the checkout %s" % (
                in_checkout, os.path.join(self.made.root, "repo")), printed)
        finally:
            shutil.rmtree(in_checkout)
        code, printed = self.main("--release", self.releases[0][1], "--to", self.app, "--home", bare, "--local-build")
        self.assertEqual(0, code, "a home with no %s yet is the host's to say, at its start" % config.MACHINE_ROOTS_FILE)
        self.assertIn("Dry run. Nothing was changed.", printed)
        code, printed = self.main("--release", self.releases[0][1], "--home", self.home.root)
        self.assertEqual(1, code)
        self.assertIn("--release needs --to", printed, "never the checkout install's folder by default")
        self.assertFalse(os.path.exists(self.app))

    def test_the_installer_runs_on_a_bare_python(self):
        """Before any environment exists: the standard library and TagPup's own modules, no site-packages (-S). The
        child asks its own token: the code is a copy whose token is an account not elevated."""
        version, zip_path = self.releases[0]
        code = not_elevated.copy_code(ROOT, os.path.join(self.home.root, "code"))
        done = processes.run([getattr(sys, "_base_executable", sys.executable), "-I", "-S",
                              os.path.join(code, "scripts", "install_app.py"), "--release", zip_path, "--to", self.app,
                              "--home", self.home.root, "--local-build"],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn(os.path.join(self.app, "versions", version), done.stdout)
        self.assertIn("Dry run. Nothing was changed.", done.stdout)
        self.assertFalse(os.path.exists(self.app))


if __name__ == "__main__":
    unittest.main()
