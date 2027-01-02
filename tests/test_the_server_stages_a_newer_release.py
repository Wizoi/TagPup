"""I74, I75, I82, I83: the server finds, downloads, verifies and stages a newer release by itself, and only a server the
host started does (tagpup.deploy.updater, the recurring job `updates`; docs/plans/server-install-and-updates.md, U5a); it
installs it as every release is installed (tagpup.deploy.install): room asked first, and once staged the versions and
environments no kept version uses removed. It verifies each against the attestation's bundle published beside it, with
no gh sign-in; a release published without one is refused, said, never verified another way.

GitHub is a small HTTPS server of the test's own on a free port of this machine (a certificate made here, trusted
through SSL_CERT_FILE), serving releases made as scripts/build_release.py makes one; gh and uv are stand-ins that
answer as they do (the attestation's command, an environment's folder), and the new version's --check is a stand-in
too. Nothing switches: a staged version waits for the switch (U5b). Every test runs in a home of its own, as an
account not elevated (tests/not_elevated.py: GitHub's runner is an elevated administrator, whom an install
refuses). In a container (host.IN_A_CONTAINER, patched) a release whose release.json beside its zip names a lock not
the image's is not downloaded, and the state says it needs a newer image; the image's files are made in the home.
"""
import datetime
import hashlib
import http.server
import ipaddress
import json
import os
import pathlib
import ssl
import subprocess
import sys
import threading
import unittest
import zipfile
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
import own_home  # noqa: E402
from test_a_release_is_installed_whole import REPO, make_release  # noqa: E402
from waiting import wait_until  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup import deploy, runtime  # noqa: E402
from tagpup.core import byte_lock, serving  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup.core.result import Result  # noqa: E402
from tagpup.deploy import attestation, environments, host, release, updater  # noqa: E402
from tagpup.jobs import recurring  # noqa: E402
from tagpup.services import job_runs  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.store import db, schema  # noqa: E402
import not_elevated  # noqa: E402

RUNNING = "20261201-090000-aaaaaaaaaaaa"
#: The cpu lock a release make_release makes holds, and the one a newer release's would (another image's).
LOCK, NEWER_LOCK = "flask==3.0.0\n", "flask==3.1.0\n"
V2, V3, V4 = "20261210-090000-bbbbbbbbbbbb", "20261220-090000-cccccccccccc", "20261227-090000-dddddddddddd"


def certificate(folder):
    """(certificate file, key file) for 127.0.0.1, valid for an hour."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
            .sign(key, hashes.SHA256()))
    paths = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
    with open(paths[0], "wb") as handle:
        handle.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(paths[1], "wb") as handle:
        handle.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    return paths


class GitHub(http.server.ThreadingHTTPServer):
    """A release source: `files` {path: bytes}, `asked` every path asked, `cut` paths answered half, `gate` an Event
    the API's answer waits for (two checks at once)."""
    daemon_threads = True

    def __init__(self, cert, key):
        super().__init__(("127.0.0.1", 0), Answer)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        self.socket = context.wrap_socket(self.socket, server_side=True)
        self.files, self.asked, self.cut, self.gate = {}, [], set(), None
        self.base = "https://127.0.0.1:%d" % self.server_address[1]


class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        github = self.server
        github.asked.append(self.path)
        if github.gate is not None and "/releases" in self.path:
            github.gate.wait(20)
        body = github.files.get(self.path)
        if body is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body[:len(body) // 2] if self.path in github.cut else body)

    def log_message(self, *args):
        pass


class Stand_ins:
    """gh and uv as they answer (processes.run), and the new version's --check (launcher.starts)."""

    def __init__(self):
        self.ran, self.checked = [], []
        #: {version: why its --check fails here}.
        self.why_not = {}

    def run(self, args, **kwargs):
        self.ran.append(list(args))
        if os.path.basename(args[0]) == "uv.exe" and args[1] == "venv":
            os.makedirs(args[-1])
        return subprocess.CompletedProcess(args, 0, "", "")

    def starts(self, python, code, home):
        self.checked.append((python, code, home))
        return self.why_not.get(os.path.basename(code))


class TheServerStagesANewerRelease(unittest.TestCase):
    """I74."""

    def setUp(self):
        self.home = own_home.for_test(self)
        not_elevated.for_test(self)
        self.installed = os.path.join(self.home.root, "app")
        self.github = GitHub(*certificate(self.home.root))
        threading.Thread(target=self.github.serve_forever, daemon=True).start()
        self.addCleanup(self.github.server_close)
        self.addCleanup(self.github.shutdown)
        tools = os.path.join(self.home.root, "tools")   # gh and uv where a server's PATH has them: run by stand-ins
        os.makedirs(tools)
        for name in ("gh.exe", "uv.exe"):
            open(os.path.join(tools, name), "w").close()
        environ = mock.patch.dict(os.environ, {"SSL_CERT_FILE": os.path.join(self.home.root, "cert.pem"),
                                               "PATH": tools + os.pathsep + os.environ.get("PATH", "")})
        environ.start()
        self.addCleanup(environ.stop)
        self.machine({"repo": REPO, "channel": "prerelease", "variant": "cpu", "api_base": self.github.base})
        self.published, self.sums = [], {}
        self.stand_ins = Stand_ins()

    def machine(self, values):
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump(values, handle)

    def publish(self, tag, latest=None, baseline=None, prerelease=True, bundle=True):
        """A release of `tag` in the channel, its assets served (the attestation's bundle unless not `bundle`, as a
        release published before release.yml attached it): (its zip, its SHA256SUMS)."""
        made = os.path.join(self.home.root, "made", tag)
        os.makedirs(made)
        zip_path, sums = make_release(made, tag, latest=latest, baseline=baseline)
        with zipfile.ZipFile(zip_path) as archive:
            manifest = archive.read(release.MANIFEST)
        assets = {}
        bundled = ((release.BUNDLE, pathlib.Path(release.bundle_of(zip_path)).read_bytes()),) if bundle else ()
        for name, body in ((release.ZIP % tag, pathlib.Path(zip_path).read_bytes()), (release.MANIFEST, manifest),
                           (release.SUMS, pathlib.Path(sums).read_bytes())) + bundled:
            path = "/assets/%s/%s" % (tag, name)
            self.github.files[path] = body
            assets[name] = self.github.base + path
        self.published.append({"tag_name": tag, "draft": False, "prerelease": prerelease,
                               "assets": [{"name": n, "browser_download_url": u} for n, u in assets.items()]})
        self.serve()
        return zip_path, sums

    def serve(self):
        """The release list as GitHub answers it, newest first: the first 30, each page of release.PAGE, the latest."""
        newest = sorted(self.published, key=lambda r: r["tag_name"], reverse=True)
        base = "/repos/%s/releases" % REPO
        self.github.files[base + "?per_page=30"] = json.dumps(newest[:30]).encode()
        for page in range(1, len(newest) // release.PAGE + 2):
            self.github.files[base + "?per_page=%d&page=%d" % (release.PAGE, page)] = json.dumps(
                newest[(page - 1) * release.PAGE:page * release.PAGE]).encode()
        promoted = [r for r in newest if not r["prerelease"]]
        if promoted:
            self.github.files[base + "/latest"] = json.dumps(promoted[0]).encode()

    def check(self, running=RUNNING, stopping=None):
        return updater.check(self.installed, self.home.root, running, stopping=stopping, run=self.stand_ins.run,
                             starts=self.stand_ins.starts)

    def withdraw(self, tag):
        """The owner deletes the release `tag` on GitHub."""
        self.published = [r for r in self.published if r["tag_name"] != tag]
        self.serve()

    def state(self, *keys):
        found = updater.state(self.installed)
        return tuple(found[key] for key in keys)

    def versions(self):
        folder = os.path.join(self.installed, updater.VERSIONS)
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def downloads(self):
        return [name for name in os.listdir(os.path.join(self.installed, updater.UPDATES))
                if name not in (updater.STATE, updater.CHECK_LOCK)]

    def zips_asked(self):
        return [path.split("/")[2] for path in self.github.asked if path.endswith(".zip")]

    def test_a_newer_release_is_staged_ready_and_nothing_switches(self):
        self.publish(V2)
        result = self.check()
        self.assertEqual((True, 1), (result.ok, result.changed))
        self.assertEqual([V2], self.versions())
        state = updater.state(self.installed)
        self.assertEqual((V2, V2, None, V2, updater.WAITS_FOR_SWITCH, None, 0, False),
                         (state["found"], state["taking"], state["passed_over"], state["staged"], state["waits_for"],
                          state["failure"], state["failures"], state["said"]))
        version = os.path.join(self.installed, updater.VERSIONS, V2)
        gh = [args for args in self.stand_ins.ran if os.path.basename(args[0]) == "gh.exe"]
        self.assertEqual([release.attestation_command(os.path.join(self.installed, updater.UPDATES, V2 + deploy.PARTIAL,
                                                                   release.ZIP % V2), REPO)], gh)
        (python, code, home), = self.stand_ins.checked
        self.assertEqual((version, self.home.root), (code, home))
        envs = os.listdir(os.path.join(self.installed, deploy.ENVS))
        self.assertEqual(environments.python_of(os.path.join(self.installed, deploy.ENVS, sorted(envs)[0])), python)
        self.assertEqual([], self.downloads())
        self.assertFalse(os.path.exists(os.path.join(self.installed, "current.txt")), "a check never switches")
        again = self.check()
        self.assertEqual((True, 0), (again.ok, again.changed))
        self.assertEqual([V2], self.zips_asked(), "a version staged is not downloaded again")

    def test_a_release_with_no_bundle_is_refused_said_and_never_verified_another_way(self):
        """I83: the update check finds a release published before release.yml attached the attestation's bundle, the
        service's account never signed in to gh: nothing of it is downloaded nor verified another way, the reason is in
        the state; the next release, with its bundle, is staged."""
        self.publish(V2, bundle=False)
        self.check()
        self.assertEqual(([], [], [], 1), (self.versions(), self.zips_asked(), self.stand_ins.ran,
                                           updater.state(self.installed)["failures"]))
        self.assertIn("release %s has no %s" % (V2, release.BUNDLE), updater.state(self.installed)["failure"])
        self.publish(V3)
        self.assertEqual(1, self.check().changed)
        self.assertEqual(([V3], V3), (self.versions(), updater.state(self.installed)["staged"]))

    def test_a_download_cut_half_way_or_a_wrong_hash_is_tried_again_and_said_after_three(self):
        self.publish(V2)
        zip_path = "/assets/%s/%s" % (V2, release.ZIP % V2)
        sums_path = "/assets/%s/%s" % (V2, release.SUMS)
        good_sums = self.github.files[sums_path]
        self.github.cut.add(zip_path)
        first = self.check()
        self.assertTrue(first.ok, "one failure is not said yet")
        self.assertEqual(([], [], 1), (self.versions(), self.downloads(), updater.state(self.installed)["failures"]))
        self.github.cut.clear()
        self.github.files[sums_path] = b"%s  %s\n" % (b"0" * 64, (release.ZIP % V2).encode())
        self.assertTrue(self.check().ok)
        third = self.check()
        state = updater.state(self.installed)
        self.assertFalse(third.ok, "the third failure in a row ends the job's run failed")
        self.assertEqual(([], [], 3, True, None), (self.versions(), self.downloads(), state["failures"],
                                                   state["said"], state["staged"]))
        self.assertIn(release.SUMS, state["failure"])
        self.github.files[sums_path] = good_sums
        self.assertEqual(1, self.check().changed)
        self.assertEqual((0, False, V2), tuple(updater.state(self.installed)[k] for k in ("failures", "said", "staged")))

    def test_a_download_a_restart_cut_short_is_removed_by_the_next_check(self):
        left = os.path.join(self.installed, updater.UPDATES, V2 + deploy.PARTIAL)
        os.makedirs(left)
        with open(os.path.join(left, release.ZIP % V2 + ".part"), "wb") as handle:
            handle.write(b"PK half")
        self.publish(V2)
        self.assertEqual(1, self.check().changed)
        self.assertEqual(([V2], []), (self.versions(), self.downloads()))

    def test_with_no_network_nothing_changes(self):
        self.publish(V2)
        self.check()
        self.github.shutdown()
        self.github.server_close()
        result = self.check()
        state = updater.state(self.installed)
        self.assertEqual((True, 0, [V2], V2, 1), (result.ok, result.changed, self.versions(), state["staged"],
                                                  state["failures"]))

    def test_a_newer_release_while_one_is_staged_takes_the_newest_skipping_between(self):
        self.publish(V2)
        self.check()
        self.publish(V3)
        self.publish(V4)
        self.assertEqual(1, self.check().changed)
        self.assertEqual(([V2, V4], V4), (self.versions(), updater.state(self.installed)["staged"]))
        self.assertEqual([V2, V4], self.zips_asked(), "the release between is never downloaded")

    def test_two_checks_at_once_one_runs_and_the_other_writes_nothing(self):
        self.publish(V2)
        self.github.gate = threading.Event()
        first = []
        worker = threading.Thread(target=lambda: first.append(self.check()))
        worker.start()
        wait_until(lambda: self.github.asked, what="the first check asks GitHub")
        second = self.check()
        self.assertEqual([("update", "a check is under way")], second.skipped)
        self.assertFalse(os.path.exists(os.path.join(self.installed, updater.UPDATES, updater.STATE)))
        self.github.gate.set()
        worker.join(30)
        self.assertEqual((1, [V2]), (first[0].changed, self.versions()))

    def test_a_release_no_newer_than_the_running_version_is_never_taken(self):
        self.publish("20261101-090000-eeeeeeeeeeee")
        self.publish("20261201-090000-ffffffffffff")   # the running version's second, another commit
        result = self.check()
        state = updater.state(self.installed)
        self.assertEqual((True, 0, [], None, "20261201-090000-ffffffffffff"),
                         (result.ok, result.changed, self.versions(), state["staged"], state["found"]))
        self.assertEqual([], self.zips_asked())

    def test_a_library_below_the_newest_baseline_takes_a_required_stop_first(self):
        library_actions.create(self.home.library("photo_index.db"))
        self.publish(V2)
        self.publish(V3, latest=schema.LATEST + 2, baseline=schema.LATEST + 1)
        self.assertEqual(1, self.check().changed)
        state = updater.state(self.installed)
        self.assertEqual((V3, V2, V2, [V2], updater.NOT_OPENED),
                         (state["found"], state["taking"], state["staged"], self.versions(), state["passed_over"]))

    def test_on_the_latest_channel_a_stop_promoted_long_ago_is_found(self):
        """Every push publishes a prerelease: on "latest" the newest 30 held no promoted release but the newest, so a
        required stop promoted a month before was never found and every check failed."""
        self.machine({"repo": REPO, "channel": "latest", "variant": "cpu", "api_base": self.github.base})
        library_actions.create(self.home.library("photo_index.db"))
        self.publish(V2, prerelease=False)
        self.published += [{"tag_name": "20261215-%06d-%012x" % (i, i), "draft": False, "prerelease": True,
                            "assets": []} for i in range(150)]
        self.publish(V3, latest=schema.LATEST + 2, baseline=schema.LATEST + 1, prerelease=False)
        self.assertEqual(1, self.check().changed)
        state = updater.state(self.installed)
        self.assertEqual((V3, V2, V2, [V2]), (state["found"], state["taking"], state["staged"], self.versions()))

    def test_a_verdict_that_neither_opens_nor_migrates_refuses_the_release(self):
        """Which verdicts let a release be taken is one rule (release.refusing), the updater's and take's: a verdict
        schema.opens adds later is refused by both, never taken by one."""
        library_actions.create(self.home.library("photo_index.db"))
        zip_path, sums = self.publish(V2)
        with mock.patch.object(schema, "judged_to_open", return_value=("a verdict not known yet", None)):
            self.assertEqual(0, self.check().changed)
            held = byte_lock.Lock(os.path.join(self.installed, deploy.INSTALL_LOCK))
            self.assertTrue(held.acquire(wait=5))
            try:
                with self.assertRaises(release.ReleaseRefused):
                    release.take(zip_path, sums, V2, os.path.join(self.installed, updater.VERSIONS), self.home.root,
                                 verify=lambda path: None)
            finally:
                held.release()
        self.assertEqual(([], None), (self.versions(), updater.state(self.installed)["staged"]))

    def test_a_held_updater_asks_nothing_and_stages_nothing(self):
        self.publish(V2)
        self.assertTrue(updater.hold(self.installed, True))
        result = self.check()
        self.assertEqual((True, 0, [], [], updater.WAITS_FOR_HOLD, True),
                         (result.ok, result.changed, self.versions(), self.github.asked,
                          updater.state(self.installed)["waits_for"], updater.state(self.installed)["held"]))

    def test_hold_pressed_while_a_check_is_under_way_stages_nothing(self):
        self.publish(V2)
        run, starts = self.stand_ins.run, self.stand_ins.starts

        def held_as_the_environment_is_built(args, **kwargs):
            if os.path.basename(args[0]) == "uv.exe" and args[1] == "venv":
                updater.hold(self.installed, True)
            return run(args, **kwargs)

        def held_as_its_check_runs(*args):
            updater.hold(self.installed, True)
            return starts(*args)

        for when, stand_ins in (("building", {"run": held_as_the_environment_is_built, "starts": starts}),
                                ("checking", {"run": run, "starts": held_as_its_check_runs})):
            with self.subTest(when=when):
                updater.hold(self.installed, False)
                result = updater.check(self.installed, self.home.root, RUNNING, **stand_ins)
                self.assertEqual((True, 0), (result.ok, result.changed))
                self.assertEqual((None, updater.WAITS_FOR_HOLD, 0), self.state("staged", "waits_for", "failures"))
        updater.hold(self.installed, False)
        self.assertEqual(1, self.check().changed, "resumed, the next check stages it")

    def test_a_failure_names_no_folder(self):
        os.remove(os.path.join(self.home.root, deploy.MACHINE_FILE))
        self.check()
        said = self.state("failure")[0]
        self.assertIn(deploy.MACHINE_FILE, said)
        self.assertNotIn(os.path.basename(self.home.root), said)
        self.machine({"repo": REPO, "channel": "prerelease", "variant": "cpu", "api_base": self.github.base})
        self.publish(V2)
        blocked = os.path.join(self.installed, updater.UPDATES, V2 + deploy.PARTIAL)
        with mock.patch.object(release, "fetch",
                               side_effect=PermissionError(13, "Permission denied", os.path.join(blocked, "a.zip"))):
            self.check()
        said = self.state("failure")[0]
        self.assertIn("Permission denied", said)
        self.assertNotIn(os.path.basename(self.home.root), said)

    def test_a_release_whose_check_fails_here_is_not_staged_and_the_one_staged_before_stays(self):
        self.publish(V2)
        self.check()
        self.publish(V3)
        self.stand_ins.why_not = {V3: "ffmpeg is not installed"}
        result = self.check()
        self.assertEqual((True, 0), (result.ok, result.changed))
        self.assertEqual((V3, V2, 1), self.state("taking", "staged", "failures"))
        self.assertIn("ffmpeg is not installed", self.state("failure")[0])
        self.stand_ins.why_not = {}
        self.assertEqual(1, self.check().changed, "a machine fixed since takes it with no command")
        self.assertEqual((V3, 0), self.state("staged", "failures"))

    def installed_before(self, *names):
        """Versions installed before this check, each with its locks, the one environment they name ready, and an
        environment no version names any more; current.txt names the running one."""
        envs = os.path.join(self.installed, deploy.ENVS)
        for name in names:
            for variant in ("cpu", "cu121"):
                lock = os.path.join(self.installed, updater.VERSIONS, name, deploy.LOCKS, variant + ".txt")
                os.makedirs(os.path.dirname(lock), exist_ok=True)
                with open(lock, "wb") as handle:
                    handle.write(b"flask==2.0.0 --hash=sha256:00\n")
        for lock in (b"flask==2.0.0 --hash=sha256:00\n", b"flask==1.0.0 --hash=sha256:00\n"):
            folder = deploy.folder_of(envs, lock)
            os.makedirs(folder)
            with open(os.path.join(folder, environments.READY), "w", encoding="ascii") as handle:
                handle.write(os.path.basename(folder))
        serving.write_current(self.installed, RUNNING)
        return envs

    def test_an_update_with_a_new_lock_asks_room_first_then_prunes_what_no_kept_version_uses(self):
        """I82: each update with a new lock would keep about 5 GB more: the update asks the disk for room before it
        unpacks, and once staged it removes the versions but the newest three (never the running one) and the
        environments none of them uses."""
        old = ["20261101-090000-111111111111", "20261102-090000-222222222222"]
        envs = self.installed_before(*(old + [RUNNING]))
        unused = deploy.folder_of(envs, b"flask==1.0.0 --hash=sha256:00\n")
        self.publish(V2)
        with mock.patch.object(environments, "free_bytes", return_value=1 << 30):
            result = self.check()
        self.assertEqual((True, 0, None), (result.ok, result.changed, self.state("staged")[0]))
        self.assertIn("the disk of <installed>\\envs has 1.0 GB free", self.state("failure")[0])
        self.assertEqual(old + [RUNNING], self.versions(), "nothing unpacked")
        self.assertEqual(1, self.check().changed)
        self.assertEqual([old[1], RUNNING, V2], self.versions(), "the oldest removed, the running one kept")
        self.assertFalse(os.path.exists(unused), "the environment no kept version uses removed")
        self.assertTrue(os.path.isdir(deploy.folder_of(envs, b"flask==2.0.0 --hash=sha256:00\n")))
        self.assertEqual(RUNNING, serving.read_current(self.installed), "the switch's to write, not the update's")

    def test_a_drain_mid_check_stages_nothing_unchecked_and_keeps_the_failures_in_a_row(self):
        self.publish(V2)
        zip_path = "/assets/%s/%s" % (V2, release.ZIP % V2)
        self.github.cut.add(zip_path)
        self.check()
        self.check()
        self.github.cut.clear()
        unpacked = lambda: V2 in self.versions()   # noqa: E731 -- asked between the check's steps
        stopped = self.check(stopping=unpacked)
        self.assertEqual((True, 0, [V2], []), (stopped.ok, stopped.changed, self.versions(), self.stand_ins.checked))
        self.assertEqual((None, 2), self.state("staged", "failures"), "unpacked, not checked: not staged")
        self.assertTrue(updater.hold(self.installed, True))
        self.check()
        self.assertEqual((2, updater.WAITS_FOR_HOLD), self.state("failures", "waits_for"), "held is no success either")
        updater.hold(self.installed, False)
        held = byte_lock.Lock(os.path.join(self.installed, deploy.INSTALL_LOCK))
        self.assertTrue(held.acquire(wait=5))
        try:
            with mock.patch.object(updater, "INSTALL_WAIT", 0.2):
                self.check()
        finally:
            held.release()
        self.assertEqual((None, 2, updater.WAITS_FOR_INSTALL), self.state("staged", "failures", "waits_for"),
                         "an install under way is not a failure")
        self.publish(V3)
        self.github.cut.add("/assets/%s/%s" % (V3, release.ZIP % V3))
        self.assertFalse(self.check().ok, "the third failure in a row with no success between is said")
        self.assertEqual((3, True), self.state("failures", "said"))

    def test_a_staged_release_withdrawn_is_no_longer_staged(self):
        self.publish(V2)
        self.check()
        self.withdraw(V2)
        self.check()
        self.assertEqual((None, None), self.state("found", "staged"), "nothing newer published")
        self.publish(V3)
        self.check()
        self.withdraw(V3)
        self.publish(V4)
        self.github.cut.add("/assets/%s/%s" % (V4, release.ZIP % V4))
        self.check()
        self.assertEqual((V4, None, 1), self.state("taking", "staged", "failures"),
                         "its replacement failed to stage: the withdrawn one is not left for the switch")

    def test_a_staged_release_a_library_restored_since_cannot_open_is_no_longer_staged(self):
        library_actions.create(self.home.library("photo_index.db"))
        self.publish(V2)
        self.check()
        with mock.patch.object(schema, "judged_to_open", return_value=(schema.TOO_OLD, None)):
            self.assertEqual(0, self.check().changed)
        self.assertEqual((None, 1), self.state("staged", "failures"))

    def contained(self, lock):
        """This server in a container whose image's Python environment was built from the lock text `lock` (None: the
        image's lock cannot be read), its trust root and signer file made in the home: the image's (attestation.IMAGE)."""
        folder = os.path.join(self.home.root, "image")
        os.makedirs(folder, exist_ok=True)
        image = attestation.Image(os.path.join(folder, "trusted_root.jsonl"), os.path.join(folder, "signer.json"),
                                  sys.executable, os.path.join(folder, "lock.txt"))
        for path, text in ((image.trust_root, "{}\n"), (image.lock, lock),
                           (image.signer, json.dumps({"repo": REPO, "signer": REPO + "/" + attestation.SIGNER_WORKFLOW}))):
            if text is None:
                if os.path.exists(path):
                    os.remove(path)
                continue
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
        for patched in (mock.patch.object(host, "IN_A_CONTAINER", True), mock.patch.object(attestation, "IMAGE", image)):
            patched.start()
            self.addCleanup(patched.stop)
        return image

    def locks_beside(self, tag, locks):
        """The release.json beside release `tag`'s zip names `locks` ({file: SHA-256}) in its own's place; its zip, and the
        release.json inside it, unchanged."""
        path = "/assets/%s/%s" % (tag, release.MANIFEST)
        manifest = json.loads(self.github.files[path])
        manifest["locks"] = locks
        self.github.files[path] = json.dumps(manifest).encode()

    def test_in_a_container_a_release_needing_a_newer_image_is_not_downloaded_and_the_state_says_so(self):
        """The Update page of a container, the newest release's lock not the image's: nothing of it is fetched, the
        failure says the fix; an image's lock that cannot be read takes nothing; a release.json that lies is still
        refused by the install's own check of the lock in the zip; the new image pulled, the release is staged."""
        self.contained(NEWER_LOCK)
        self.publish(V2)
        result = self.check()
        self.assertEqual((0, [], [], []), (result.changed, self.zips_asked(), self.versions(), self.stand_ins.ran))
        failure, staged = self.state("failure", "staged")
        self.assertIsNone(staged)
        for said in ("TagPup %s is not taken" % V2, "needs a newer image", attestation.NEWER_IMAGE):
            self.assertIn(said, failure)
        self.contained(None)
        self.check()
        self.assertEqual(([], []), (self.zips_asked(), self.versions()), "an image's lock not read takes nothing")
        self.assertIn("could not be read", self.state("failure")[0])
        self.contained(LOCK)
        for lying in (["cpu.txt"], "x", {"cpu.txt": 7}):   # `locks` not an object, a hash not a string: it names none
            self.locks_beside(V2, lying)
            self.assertEqual(0, self.check().changed)
            self.assertEqual([], self.zips_asked(), "a release.json naming no lock of the image's is not downloaded")
            self.assertIn("TagPup %s is not taken: it needs a newer image" % V2, self.state("failure")[0])
        self.contained(NEWER_LOCK)
        self.locks_beside(V2, {"cpu.txt": hashlib.sha256(NEWER_LOCK.encode()).hexdigest()})   # a lying release.json
        self.check()
        self.assertEqual(([V2], []), (self.zips_asked(), self.versions()), "downloaded, and refused by the install")
        self.assertIn("TagPup %s was not installed: it needs a newer image" % V2, self.state("failure")[0])
        self.locks_beside(V2, {"cpu.txt": hashlib.sha256(LOCK.encode()).hexdigest()})
        image = self.contained(LOCK)   # the new image pulled
        self.assertEqual(1, self.check().changed)
        self.assertEqual(([V2, V2], [V2], V2, None), (self.zips_asked(), self.versions()) + self.state("staged", "failure"))
        (python, _code, _home), = self.stand_ins.checked
        self.assertEqual(image.python, python, "on the image's own Python environment")
        gh, = [args for args in self.stand_ins.ran if os.path.basename(args[0]) == "gh.exe"]
        self.assertEqual(["--custom-trusted-root", image.trust_root], gh[-2:])

    def test_in_a_container_an_older_release_whose_lock_is_the_images_is_taken_and_one_naming_none_is_not(self):
        self.contained(LOCK)
        library_actions.create(self.home.library("photo_index.db"))
        self.publish(V2)
        self.publish(V3)
        self.locks_beside(V3, {"cpu.txt": hashlib.sha256(NEWER_LOCK.encode()).hexdigest()})
        self.publish(V4)
        self.locks_beside(V4, {})   # names no lock of the variant
        self.assertEqual(1, self.check().changed)
        self.assertEqual((V4, V2, V2, None), self.state("found", "taking", "staged", "failure"))
        self.assertEqual([V2], self.zips_asked())
        passed_over, = self.state("passed_over")
        for said in ("it needs a newer image", attestation.NEWER_IMAGE):
            self.assertIn(said, passed_over, "why the newest is passed over for the one taken first")

    def test_outside_a_container_the_lock_release_json_names_chooses_nothing(self):
        with mock.patch.object(host, "IN_A_CONTAINER", False):
            self.publish(V2)
            self.locks_beside(V2, {})
            self.assertEqual(1, self.check().changed)
        self.assertEqual(([V2], V2), (self.zips_asked(), self.state("staged")[0]))

    def test_only_a_release_updates_itself(self):
        """A version an install made from a checkout (a commit's 7 characters), or one with no name, started under the
        host, never stages a release over itself."""
        self.publish(V2)
        for running in ("abc1234", None):
            result = self.check(running)
            self.assertEqual((0, [], []), (result.changed, self.versions(), self.github.asked), running)
            self.assertIn("only a release updates itself", self.state("failure")[0])

    def test_the_updater_never_installs_a_local_build(self):
        with open(updater.__file__, encoding="utf-8") as handle:
            self.assertNotIn("local_build", handle.read(), "an update is always attested (release.attested_by)")


class OnlyAServerTheHostStartedChecks(unittest.TestCase):
    """I75."""

    def setUp(self):
        self.home = own_home.for_test(self)

    def test_the_job_is_registered_only_under_the_host(self):
        for environ, names in (({}, []), ({deploy.UNDER_HOST: "0"}, []), ({deploy.UNDER_HOST: "1"}, [recurring.UPDATES])):
            registry = recurring.Registry()
            runtime.host_jobs(environ, registry)
            self.assertEqual(names, registry.names(), environ)
        job = registry.get(recurring.UPDATES)
        self.assertEqual((False, recurring.CHECK_EVERY, recurring.CATCH_UP, True),
                         (job.per_library, job.period.seconds, job.reason, job.stops))
        self.assertNotIn(recurring.UPDATES, recurring.JOBS.names(), "this process is no host's: it never updates")
        self.assertIs(runtime.check_for_updates, runtime.recurring_jobs()._given[recurring.UPDATES])

    def test_it_runs_while_the_first_library_is_behind_or_unreadable_and_is_recorded_in_none(self):
        """A release whose migration failed on the home's first library by name left that library behind; its run was
        claimed there, so the check that would fetch the fix never ran, and said nothing."""
        cove, harbour = (Library(self.home.library(name)) for name in ("cove.db", "harbour.db"))
        for library in (harbour, cove):
            library_actions.create(library.path)
        conn = db.connect(cove.path)
        try:
            conn.execute("DELETE FROM schema_version WHERE version = (SELECT MAX(version) FROM schema_version)")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual([schema.LATEST], [step.version for step in schema.pending(cove.path)])
        registry = recurring.Registry()
        recurring.register_updates(registry)
        checks = []
        runner = recurring.Runner(lambda: [harbour, cove], registry,
                                  given={recurring.UPDATES: lambda stopping: checks.append(1) or Result(attempted=1)})
        self.assertEqual([(True, None)], [(o.ran, o.why) for o in runner.run_due()])
        with open(cove.path, "wb") as handle:
            handle.write(b"not a database")
        self.assertEqual([(True, None)], [(o.ran, o.why) for o in runner.run(recurring.UPDATES)])
        self.assertEqual([1, 1], checks)
        self.assertEqual([], job_runs.runs(harbour, recurring.UPDATES), "its record is the check's own state")
        self.assertEqual([], recurring.status(harbour, registry), "no library's Jobs lists it")

    def test_one_check_at_a_time_and_a_drain_waits_only_once_it_asks(self):
        registry = recurring.Registry()
        recurring.register_updates(registry)
        going, asked = threading.Event(), []

        def check(stopping):
            going.set()
            wait_until(stopping, what="the drain asks the check to stop")
            asked.append(True)
            return Result(attempted=1)

        runner = recurring.Runner(lambda: [], registry, given={recurring.UPDATES: check})
        self.assertTrue(runner.start_job(recurring.UPDATES).ran)
        going.wait(20)
        self.assertFalse(runner.busy(), "a check under way does not hold a drain until it is asked to stop")
        self.assertEqual("running", runner.start_job(recurring.UPDATES).why, "one check at a time")
        self.assertTrue(runner.stop())
        wait_until(lambda: not runner.busy(), what="the check ends at its next step")
        self.assertEqual([True], asked)


if __name__ == "__main__":
    unittest.main()
