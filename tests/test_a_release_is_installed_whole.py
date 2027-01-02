"""I72: a release is installed whole, or not at all (tagpup.deploy; docs/plans/server-install-and-updates.md, U3a).

A release zip made as scripts/build_release.py makes one (its write_zip, its manifest's form) is checked and unpacked in
a home of its own: a wrong hash is refused before anything else, and so is an attestation gh does not give (gh run with
exactly the arguments that prove this repository's release workflow on main built it, against the bundle beside the zip;
missing, failing or past its time refuses), a zip with no bundle beside it before gh runs (I83), a release with no bundle
before anything is downloaded and a bundle larger than any as it downloads (I83), a zip given by hand unless it is a
local build, a member that would land outside the version's folder, a
manifest inside the zip that names another version, and a release that cannot open a library of the home. An unpack
cut short (a crash, a full disk) leaves no version under its name, and the next one removes what it left; two at once
take turns and unpack once. An environment is built once per lock's bytes, used by a second version with the same lock,
rebuilt when an interrupted or failed build left it without its mark; two builds of one lock take turns. machine.json is
read only as it may be written. Nothing here reaches the network: GitHub is a stand-in, uv installs a wheel made here.

In a container (I90, L7b): an install keeps each version's zip and bundle beside it and prunes them with it, asks gh
offline against the image's trust root for the image's repository and signer, builds no environment, and refuses a
release whose lock is not the image's ("needs a newer image") before gh is asked; the host's check at a start
(attestation.refusal) passes a version that is its zip's unpack exactly and refuses one changed, added to or short a
file, held to another release's zip, with no bundle, gh or signer file, or older than the image's own release, which
is checked against the image's drop with no gh. Each refusal is a sentence with its kind (#6848): a version that differs,
one below the floor, or a check that could not read, which is never an acceptance. A junction or link in a version is
refused by both of the check's walks, nothing beyond it read or removed; a __pycache__ held open is a failed try, said
with how it is removed. On Windows under a host (#6848, the owner's answers 1 and 3) an install verifies a release
offline against the tools folder's trust folder, by the repository and signer its signer file names; with no trust
folder yet, as the caller's verify says (online).
"""
import base64
import hashlib
import io
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tarfile
import threading
import unittest
import uuid
import zipfile
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_release  # noqa: E402
import not_elevated  # noqa: E402
import own_home  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lock_packages  # noqa: E402
from waiting import wait_until  # noqa: E402

sys.path.insert(0, ROOT)
from tagpup import config, deploy  # noqa: E402
from tagpup.core import byte_lock, processes  # noqa: E402
from tagpup.core.result import Unavailable  # noqa: E402
from tagpup.deploy import account  # noqa: E402
from tagpup.deploy import attestation, environments, install, release  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402
from tagpup.store import schema  # noqa: E402

TAG = "20261227-101112-0123456789ab"
REPO = "example-owner/TagPup"


def make_release(folder, tag=TAG, inside=None, latest=None, baseline=None, members=(), form=None):
    """(zip, SHA256SUMS) of a release as build_release makes one, the attestation's bundle beside them as release.yml
    puts it (a stand-in: gh is one here too); `inside` the version its own files name, `members` more (ZipInfo, bytes)
    added before the sums are written, `form` its release.json's format."""
    code = os.path.join(folder, "code")
    lock, cuda = "flask==3.0.0\n", "flask==3.0.0 --index-url cu121\n"
    manifest = {"format": build_release.FORMAT if form is None else form, "version": inside or tag, "commit": "0123456789ab" + "0" * 28,
                "schema": {"latest": schema.LATEST if latest is None else latest,
                           "baseline": schema.BASELINE if baseline is None else baseline},
                "locks": {"cpu.txt": hashlib.sha256(lock.encode("utf-8")).hexdigest(),
                          "cu121.txt": hashlib.sha256(cuda.encode("utf-8")).hexdigest()},
                "min_host": build_release.MIN_HOST}
    files = {"tagpup_web.py": "print('serving')\n", "tagpup/__init__.py": "", "locks/cpu.txt": lock,
             "locks/cu121.txt": cuda,
             build_release.MANIFEST: json.dumps(manifest), config.VERSION_FILE: "%s\nfrom commit x\n" % (inside or tag)}
    for name, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(code, name)), exist_ok=True)
        with open(os.path.join(code, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    zip_path = os.path.join(folder, release.ZIP % tag)
    build_release.write_zip(code, zip_path, build_release.datetime.datetime(2026, 12, 27, 10, 11, 12))
    with zipfile.ZipFile(zip_path, "a") as archive:
        for info, data in members:
            archive.writestr(info, data)
    sums = os.path.join(folder, release.SUMS)
    with open(sums, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("%s  %s\n" % (build_release.sha256(zip_path), os.path.basename(zip_path)))
    with open(os.path.join(folder, release.BUNDLE), "w", encoding="utf-8", newline="\n") as handle:
        handle.write('{"mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json"}\n')
    return zip_path, sums


class Releases(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.versions = os.path.join(self.home.root, "app", "versions")
        self.made = os.path.join(self.home.root, "made")
        os.makedirs(self.made)
        self.verified = []

    def verify(self, zip_path):
        self.verified.append(zip_path)

    def take(self, zip_path, sums, tag=TAG, **kwargs):
        """release.take as an install runs it: under the install lock, waiting for another's."""
        kwargs.setdefault("verify", self.verify)
        held = byte_lock.Lock(os.path.join(os.path.dirname(self.versions), deploy.INSTALL_LOCK))
        self.assertTrue(held.acquire(wait=20))
        try:
            return release.take(zip_path, sums, tag, self.versions, self.home.root, **kwargs)
        finally:
            held.release()

    def held(self):
        return sorted(os.listdir(self.versions)) if os.path.isdir(self.versions) else []

    def test_a_good_release_is_unpacked_under_its_name_and_its_libraries_judged(self):
        schema.ensure(self.home.library("photo_index.db"))
        folder, manifest, verdicts = self.take(*make_release(self.made))
        self.assertEqual(os.path.join(self.versions, TAG), folder)
        self.assertEqual([TAG], self.held())
        self.assertTrue(os.path.isfile(os.path.join(folder, "tagpup_web.py")))
        self.assertEqual({"photo_index.db": schema.OPENS}, verdicts)
        self.assertEqual(TAG, manifest["version"])
        self.assertEqual(1, len(self.verified))
        again = os.path.join(self.home.root, "again")
        os.makedirs(again)
        later = "20261228-101112-0123456789ab"
        self.assertEqual(schema.MIGRATES, self.take(*make_release(again, tag=later, latest=schema.LATEST + 1),
                                                    tag=later)[2]["photo_index.db"])

    def test_a_release_that_cannot_open_a_library_is_refused(self):
        schema.ensure(self.home.library("photo_index.db"))
        for latest, baseline, said in ((schema.READER_SINCE - 1, schema.BASELINE, schema.NEWER),
                                       (schema.LATEST + 2, schema.LATEST + 1, schema.TOO_OLD)):
            made = os.path.join(self.made, said)
            os.makedirs(made)
            with self.assertRaisesRegex(release.ReleaseRefused, "photo_index.*%s" % said):
                self.take(*make_release(made, latest=latest, baseline=baseline))
        with open(self.home.library("broken.db"), "wb") as handle:
            handle.write(b"not a library" * 100)
        os.makedirs(os.path.join(self.made, "fine"))
        with self.assertRaisesRegex(release.ReleaseRefused, "broken could not be read"):
            self.take(*make_release(os.path.join(self.made, "fine")))
        self.assertEqual([], self.held())

    def test_a_library_being_made_while_an_update_is_checked_does_not_refuse_it(self):
        """New library pressed while the update is checked, or a create that stopped: an empty file, as the server
        reads it (made when opened), not a library too old for every release."""
        schema.ensure(self.home.library("photo_index.db"))
        open(self.home.library("stray.db"), "wb").close()
        self.assertIsNone(schema.newer_problem(self.home.library("stray.db")), "the server opens the home")
        verdicts = self.take(*make_release(self.made))[2]
        self.assertEqual({"photo_index.db": schema.OPENS, "stray.db": schema.MIGRATES}, verdicts)
        self.assertEqual([TAG], self.held())

    def test_a_wrong_hash_is_refused_before_the_attestation_or_the_unzip(self):
        zip_path, sums = make_release(self.made)
        with open(zip_path, "r+b") as handle:
            handle.seek(40)
            handle.write(b"X")
        with self.assertRaisesRegex(release.ReleaseRefused, "not the file its SHA256SUMS names"):
            self.take(zip_path, sums)
        self.assertEqual(([], []), (self.verified, self.held()))

    def test_an_attestation_refused_or_missing_unpacks_nothing(self):
        zip_path, sums = make_release(self.made)

        def refuse(_zip):
            raise release.ReleaseRefused("gh refused the release's attestation: no matching attestations")
        with self.assertRaisesRegex(release.ReleaseRefused, "no matching"):
            self.take(zip_path, sums, verify=refuse)
        with self.assertRaisesRegex(release.ReleaseRefused, "no attestation.*local build"):
            self.take(zip_path, sums, verify=None)
        self.assertEqual([], self.held())
        self.take(zip_path, sums, verify=None, local_build=True)
        self.assertEqual([TAG], self.held())

    def test_gh_is_asked_exactly_and_any_failure_of_it_refuses(self):
        """Against the bundle beside the zip, never GitHub's API: no token, no sign-in. A zip with none beside it (a
        release published before its workflow attached one), or with one larger than any bundle (P-S18: a zip given by
        hand, beside a file another account wrote), is refused before gh runs (I83, P-S17)."""
        asked = []

        def gh(returncode=0, raises=None, said=""):
            def run(args, **kwargs):
                asked.append((args, kwargs["timeout"]))
                if raises:
                    raise raises
                return subprocess.CompletedProcess(args, returncode, "", said)
            return run
        zip_path = os.path.join(self.made, "x.zip")
        with self.assertRaisesRegex(release.ReleaseRefused, "x.zip has no attestation.jsonl beside it.*not verified any "
                                                            "other way"):
            release.attested_by(REPO, run=gh())(zip_path)
        self.assertEqual([], asked, "gh is not asked without the bundle: nothing is looked up another way")
        with open(os.path.join(self.made, release.BUNDLE), "wb") as handle:
            handle.truncate(release.MOST_ANSWER + 1)
        with self.assertRaisesRegex(release.ReleaseRefused, "attestation.jsonl is larger than any attestation's bundle"):
            release.attested_by(REPO, run=gh())(zip_path)
        self.assertEqual([], asked, "gh never reads a bundle larger than any")
        open(os.path.join(self.made, release.BUNDLE), "w").close()
        release.attested_by(REPO, run=gh())(zip_path)
        self.assertEqual((["attestation", "verify", zip_path, "--repo", REPO, "--signer-workflow",
                           REPO + "/.github/workflows/release.yml", "--source-ref", "refs/heads/main",
                           "--deny-self-hosted-runners", "--bundle", os.path.join(self.made, "attestation.jsonl")],
                          release.GH_SECONDS), (asked[0][0][1:], asked[0][1]))
        self.assertNotIn("--custom-trusted-root", asked[0][0])
        for run, said in ((gh(1, said="x\nerror: no attestations found"), "no attestations found"),
                          (gh(raises=FileNotFoundError()), "gh is not installed"),
                          (gh(raises=subprocess.TimeoutExpired("gh", 1)), "TimeoutExpired")):
            with self.assertRaisesRegex(release.ReleaseRefused, said):
                release.attested_by(REPO, run=run)(zip_path)

    def test_gh_and_uv_run_by_their_full_path_from_path_never_from_the_working_folder(self):
        """A server's working folder is its home: a gh.exe or uv.exe there, or in a folder PATH names relatively, is
        never run; the one in PATH's first full folder holding it is, and with none the program is not installed."""
        here, tools = os.path.join(self.made, "home"), os.path.join(self.made, "tools")
        for folder in (here, os.path.join(here, "bin"), tools):
            os.makedirs(folder, exist_ok=True)
            for name in ("gh.exe", "uv.exe"):
                open(os.path.join(folder, name), "w").close()
        open(os.path.join(here, release.BUNDLE), "w").close()   # beside "x.zip"
        ran, before = [], os.getcwd()

        def run(args, **kwargs):
            ran.append(args[0])
            if args[1] == "venv":
                os.makedirs(args[-1])
            return subprocess.CompletedProcess(args, 0, "", "")
        os.chdir(here)
        try:
            for path, found in ((os.pathsep.join(["", ".", "bin", tools]), True), (os.pathsep.join([".", "bin"]), False)):
                ran.clear()
                with self.subTest(path=path), mock.patch.dict(os.environ, {"PATH": path}):
                    if found:
                        self.assertEqual(os.path.join(tools, "gh.exe"), release.attestation_command("x.zip", REPO)[0])
                        release.attested_by(REPO, run=run)("x.zip")
                        environments.environment(os.path.join(self.made, "envs"), os.path.join(here, "gh.exe"),
                                                 sha256=hashlib.sha256(b"").hexdigest(), run=run)
                        self.assertEqual([os.path.join(tools, "gh.exe")] + [os.path.join(tools, "uv.exe")] * 3, ran)
                    else:
                        with self.assertRaisesRegex(release.ReleaseRefused, "gh is not installed"):
                            release.attested_by(REPO, run=run)("x.zip")
                        with self.assertRaisesRegex(environments.EnvironmentRefused, "uv is not installed"):
                            environments.environment(os.path.join(self.made, "envs2"), os.path.join(here, "gh.exe"),
                                                     sha256=hashlib.sha256(b"").hexdigest(), run=run)
                        self.assertEqual([], ran)
        finally:
            os.chdir(before)

    def test_a_member_outside_the_versions_folder_refuses_the_whole_zip(self):
        link = zipfile.ZipInfo("tagpup/elsewhere")
        link.external_attr = 0o120777 << 16
        for number, (info, data) in enumerate(((zipfile.ZipInfo("../escaped.py"), b"x"),
                                               (zipfile.ZipInfo("C:/escaped.py"), b"x"),
                                               (zipfile.ZipInfo("/escaped.py"), b"x"),
                                               (zipfile.ZipInfo("\\\\server\\share\\escaped.py"), b"x"),
                                               (link, b"C:/Windows"))):
            made = os.path.join(self.made, str(number))
            os.makedirs(made)
            with self.assertRaisesRegex(release.ReleaseRefused, "outside the version's folder"):
                self.take(*make_release(made, members=[(info, data)]))
        self.assertEqual([], self.held())
        self.assertFalse(os.path.exists(os.path.join(self.home.root, "app", "escaped.py")))

    def test_the_version_is_the_one_named_inside_the_zip_and_must_be_the_tag(self):
        for tag, inside, said in (("20261227-101112-ffffffffffff", TAG, "not of the release"),
                                  ("1.0", "1.0", "no version as a release names one")):
            made = os.path.join(self.made, inside)
            os.makedirs(made, exist_ok=True)
            with self.assertRaisesRegex(release.ReleaseRefused, said):
                self.take(*make_release(made, tag=tag, inside=inside), tag=tag)
        self.assertEqual([], self.held())

    def test_a_release_of_a_newer_format_is_refused_with_nothing_unpacked(self):
        """A later TagPup publishes its release.json in a format this reader does not know."""
        with self.assertRaisesRegex(release.ReleaseRefused, "of a format this TagPup does not read"):
            self.take(*make_release(self.made, form=release.FORMAT + 1))
        self.assertEqual([], self.held())

    def test_an_unpack_cut_short_leaves_nothing_under_the_versions_name(self):
        zip_path, sums = make_release(self.made)
        os.makedirs(os.path.join(self.versions, "20261201-000000-aaaaaaaaaaaa" + release.PARTIAL, "tagpup"))

        def disk_full(archive, path):
            os.makedirs(path)
            with open(os.path.join(path, "tagpup_web.py"), "w") as handle:
                handle.write("print(")
            raise OSError(28, "No space left on device")
        with mock.patch.object(zipfile.ZipFile, "extractall", disk_full):
            with self.assertRaises(OSError):
                self.take(zip_path, sums)
        self.assertEqual([], self.held(), "a crash's .partial is removed, a full disk's never named")
        self.take(zip_path, sums)
        self.assertEqual([TAG], self.held())

    def test_what_will_not_go_stops_only_the_unpack_over_it_and_says_so(self):
        """A leftover holding a file that will not be removed: another version's stays and the release is taken; this
        version's own is never unpacked over, and the refusal is one the next check tries again."""
        zip_path, sums = make_release(self.made)
        for name, taken in (("20251201-000000-ffffffffffff", True), (TAG, False)):
            with self.subTest(left=name):
                stuck = os.path.join(self.versions, name + release.PARTIAL, "held.txt")
                os.makedirs(os.path.dirname(stuck))
                with open(stuck, "w", encoding="ascii") as handle:
                    handle.write("x")
                os.chmod(stuck, stat.S_IREAD)   # Windows removes no read-only file
                try:
                    if taken:
                        self.take(zip_path, sums)
                        self.assertIn(TAG, self.held())
                        shutil.rmtree(os.path.join(self.versions, TAG))
                    else:
                        with self.assertRaisesRegex(Unavailable, "could not be removed"):
                            self.take(zip_path, sums)
                        self.assertNotIn(TAG, self.held())
                finally:
                    os.chmod(stuck, stat.S_IWRITE)

    def test_a_version_folder_answers_only_for_the_zip_it_was_unpacked_from(self):
        """A local build of a tag, then the attested zip of that tag; a version cut short since it was unpacked."""
        planted = os.path.join(self.made, "planted")
        os.makedirs(planted)
        folder = self.take(*make_release(planted, members=[(zipfile.ZipInfo("tagpup/planted.py"), b"x")]),
                           verify=None, local_build=True)[0]
        attested = os.path.join(self.made, "attested")
        os.makedirs(attested)
        with self.assertRaisesRegex(release.ReleaseRefused, "is not this zip's unpack"):
            self.take(*make_release(attested))
        self.assertEqual([os.path.join(attested, release.ZIP % TAG)], self.verified, "checked, then refused")
        self.assertEqual(folder, self.take(*make_release(planted, members=[(zipfile.ZipInfo("tagpup/planted.py"),
                                                                             b"x")]), verify=None, local_build=True)[0],
                         "the same zip again finds its own unpack")
        os.remove(os.path.join(folder, "tagpup_web.py"))   # a clean-up cut short
        with self.assertRaisesRegex(release.ReleaseRefused, "is not this zip's unpack"):
            self.take(*make_release(planted, members=[(zipfile.ZipInfo("tagpup/planted.py"), b"x")]),
                      verify=None, local_build=True)

    def test_a_version_folder_that_cannot_be_read_for_a_moment_is_tried_again(self):
        """Another program holds the mark, then a member, of the version already there."""
        zip_path, sums = make_release(self.made)
        folder = self.take(zip_path, sums)[0]
        real_open, real_size = open, os.path.getsize

        def held_mark(path, mode="r", *args, **kwargs):
            if os.path.basename(path) == release.MARK:
                raise PermissionError(13, "held")
            return real_open(path, mode, *args, **kwargs)

        def held_member(path):
            if os.path.basename(path) == "tagpup_web.py":
                raise PermissionError(13, "held")
            return real_size(path)

        for held in (mock.patch.object(release, "open", held_mark, create=True),
                     mock.patch.object(release.os.path, "getsize", held_member)):
            with held, self.assertRaisesRegex(Unavailable, "could not be read"):
                self.take(zip_path, sums)
        self.assertEqual(folder, self.take(zip_path, sums)[0], "nothing was removed: the next try finds it whole")

    def test_two_installs_at_once_take_turns_on_the_install_lock_and_unpack_once(self):
        zip_path, sums = make_release(self.made)
        with self.assertRaisesRegex(release.ReleaseRefused, "only by an install holding install.lock"):
            release.take(zip_path, sums, TAG, self.versions, self.home.root, verify=self.verify)
        self.assertEqual(([], []), (self.verified, self.held()))
        started, go, waiting = threading.Event(), threading.Event(), threading.Event()
        real_extract, real_try = zipfile.ZipFile.extractall, byte_lock.try_lock
        extracted, results = [], []

        def slow_extract(archive, path):
            extracted.append(path)
            started.set()
            go.wait(20)
            real_extract(archive, path)

        def try_lock(path):
            fd = real_try(path)
            if fd is None and threading.current_thread().name == "second":
                waiting.set()
            return fd
        with mock.patch.object(zipfile.ZipFile, "extractall", slow_extract), \
                mock.patch.object(byte_lock, "try_lock", try_lock):
            first = threading.Thread(target=lambda: results.append(self.take(zip_path, sums)[0]))
            first.start()
            wait_until(started.is_set, what="the first unpack under way")
            second = threading.Thread(target=lambda: results.append(self.take(zip_path, sums)[0]), name="second")
            second.start()
            wait_until(waiting.is_set, what="the second waiting for the first")
            go.set()
            first.join(20)
            second.join(20)
        self.assertEqual([os.path.join(self.versions, TAG)] * 2, results)
        self.assertEqual(1, len(extracted))


class Uv:
    """uv, as `environments` runs it: names a base python on `python find`, makes the environment's python on `venv`,
    answers `pip sync` with `sync`."""

    def __init__(self, sync=0, said="", hold=None):
        self.calls, self.sync, self.said, self.hold = [], sync, said, hold

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        if args[1] == "python":
            return subprocess.CompletedProcess(args, 0, sys.executable, "")
        if args[1] == "venv":
            os.makedirs(os.path.dirname(environments.python_of(args[-1])))
            open(environments.python_of(args[-1]), "w").close()
            if self.hold:
                self.hold()
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, self.sync, "", self.said)


class Environments(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)
        self.envs = os.path.join(self.home.root, "app", "envs")
        self.lock = os.path.join(self.home.root, "cpu.txt")
        with open(self.lock, "wb") as handle:
            handle.write(b"flask==3.0.0 --hash=sha256:00\n")
        self.digest = hashlib.sha256(b"flask==3.0.0 --hash=sha256:00\n").hexdigest()

    def test_one_environment_per_locks_bytes_reused_by_a_second_version(self):
        uv = Uv()
        folder = environments.environment(self.envs, self.lock, sha256=self.digest, run=uv)
        self.assertEqual(os.path.join(self.envs, self.digest), folder)
        self.assertEqual(["python", "venv", "pip"], [c[1] for c in uv.calls])
        self.assertIn("--require-hashes", uv.calls[2])
        self.assertIn("--no-build", uv.calls[2], "from wheels alone: no package's own code runs at an install")
        second_version = os.path.join(self.home.root, "next", "cpu.txt")
        os.makedirs(os.path.dirname(second_version))
        with open(self.lock, "rb") as source, open(second_version, "wb") as handle:
            handle.write(source.read())
        self.assertEqual(folder, environments.environment(self.envs, second_version, sha256=self.digest, run=uv))
        self.assertEqual(3, len(uv.calls), "a lock of the same bytes builds nothing")

    def test_an_installer_building_a_new_locks_environment_runs_nothing_under_its_folder(self):
        """The service's account may write the installed folder while the elevated installer builds there: a python it
        put in the environment between two uv steps must not be run."""
        uv = Uv()
        folder = environments.environment(self.envs, self.lock, sha256=self.digest, run=uv)
        under = os.path.normcase(folder) + os.sep
        for call in uv.calls:
            ran = [call[0]] + [call[i + 1] for i, arg in enumerate(call) if arg == "--python"]
            self.assertEqual([], [path for path in ran if os.path.normcase(path).startswith(under)], call)
        self.assertEqual(folder, uv.calls[-1][uv.calls[-1].index("--prefix") + 1], "installed into it all the same")

    def test_a_build_cut_short_or_failed_is_removed_and_built_again(self):
        left = os.path.join(self.envs, self.digest, "Lib")
        os.makedirs(left)   # what a killed build leaves: no mark
        with self.assertRaisesRegex(environments.EnvironmentRefused, "No space left"):
            environments.environment(self.envs, self.lock, sha256=self.digest, run=Uv(2, "error: No space left on device (os error 112)"))
        self.assertFalse(os.path.exists(left))
        self.assertFalse(os.path.exists(os.path.join(self.envs, self.digest, environments.READY)))
        uv = Uv()
        environments.environment(self.envs, self.lock, sha256=self.digest, run=uv)
        self.assertEqual(3, len(uv.calls))
        with self.assertRaisesRegex(environments.EnvironmentRefused, "uv is not installed"):
            environments.environment(os.path.join(self.home.root, "envs2"), self.lock, sha256=self.digest,
                                     run=mock.Mock(side_effect=FileNotFoundError()))

    def test_a_lock_that_is_not_the_one_release_json_names_builds_nothing(self):
        """The version's folder is the service account's to write: a lock changed there after `take` checked the zip
        is neither built nor taken from an environment already ready under its bytes."""
        uv = Uv()
        environments.environment(self.envs, self.lock, sha256=self.digest, run=uv)
        for named in ("0" * 64, hashlib.sha256(b"flask==2.0.0 --hash=sha256:00\n").hexdigest()):
            with self.assertRaisesRegex(environments.EnvironmentRefused, "not the one its release's release.json names"):
                environments.environment(self.envs, self.lock, sha256=named, run=uv)
        self.assertEqual(3, len(uv.calls), "nothing more was run")
        self.assertEqual([self.digest], [n for n in os.listdir(self.envs) if os.path.isdir(os.path.join(self.envs, n))])

    def test_a_ready_mark_that_cannot_be_read_removes_nothing(self):
        """A version runs from the environment while its mark cannot be read for a moment: refused, its files kept."""
        folder = os.path.join(self.envs, self.digest)
        kept = os.path.join(folder, "Lib", "site-packages", "flask.py")
        os.makedirs(os.path.dirname(kept))
        open(kept, "w").close()
        os.makedirs(os.path.join(folder, environments.READY))   # there, and no open reads it
        uv = Uv()
        with self.assertRaisesRegex(environments.EnvironmentRefused, "cannot be read.*nothing was removed"):
            environments.environment(self.envs, self.lock, sha256=self.digest, run=uv)
        self.assertTrue(os.path.isfile(kept))
        self.assertEqual([], uv.calls)

    def test_two_builds_of_one_lock_take_turns_and_the_second_uses_the_first(self):
        go, waiting, building = threading.Event(), threading.Event(), threading.Event()
        real_try, results = byte_lock.try_lock, []

        def try_lock(path):
            fd = real_try(path)
            if fd is None:
                waiting.set()
            return fd
        uv = Uv(hold=lambda: (building.set(), go.wait(20)))
        with mock.patch.object(byte_lock, "try_lock", try_lock):
            first = threading.Thread(target=lambda: results.append(environments.environment(self.envs, self.lock, sha256=self.digest, run=uv)))
            first.start()
            wait_until(building.is_set, what="the first build under way")
            second = threading.Thread(target=lambda: results.append(environments.environment(self.envs, self.lock, sha256=self.digest, run=uv)))
            second.start()
            wait_until(waiting.is_set, what="the second build waiting")
            go.set()
            first.join(20)
            second.join(20)
        self.assertEqual([os.path.join(self.envs, self.digest)] * 2, results)
        self.assertEqual(3, len(uv.calls), "built once")

    def test_uv_installs_a_lock_over_a_local_wheel_offline(self):
        wheels = os.path.join(self.home.root, "wheels")
        os.makedirs(wheels)
        wheel = os.path.join(wheels, "tinypkg-1.0-py3-none-any.whl")
        files = {"tinypkg/__init__.py": b"READY = 'yes'\n",
                 "tinypkg-1.0.dist-info/METADATA": b"Metadata-Version: 2.1\nName: tinypkg\nVersion: 1.0\n",
                 "tinypkg-1.0.dist-info/WHEEL": b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n"
                                                b"Tag: py3-none-any\n"}
        record = "".join("%s,sha256=%s,%d\n" % (name, base64.urlsafe_b64encode(hashlib.sha256(data).digest())
                                                .rstrip(b"=").decode(), len(data)) for name, data in files.items())
        with zipfile.ZipFile(wheel, "w") as archive:
            for name, data in files.items():
                archive.writestr(name, data)
            archive.writestr("tinypkg-1.0.dist-info/RECORD", record + "tinypkg-1.0.dist-info/RECORD,,\n")
        with open(wheel, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        with open(self.lock, "w", encoding="utf-8") as handle:
            handle.write("--no-index\n--find-links %s\ntinypkg==1.0 --hash=sha256:%s\n" % (pathlib.Path(wheels).as_uri(), digest))
        with open(self.lock, "rb") as handle:
            wheel_lock = hashlib.sha256(handle.read()).hexdigest()
        with mock.patch.dict(os.environ, {"UV_CACHE_DIR": os.path.join(self.home.root, "uv-cache"),
                                          "UV_PYTHON_DOWNLOADS": "never", "UV_OFFLINE": "1"}):
            folder = environments.environment(self.envs, self.lock, sha256=wheel_lock, python=sys.executable)
        done = processes.run([environments.python_of(folder), "-c", "import tinypkg; print(tinypkg.READY)"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual("yes", done.stdout.strip(), done.stderr)

    def test_a_lock_naming_a_package_with_no_wheel_is_refused_and_runs_none_of_its_code(self):
        """uv offline over a local source distribution whose own build backend (in its tree, needing nothing to be
        downloaded) would leave a mark: --no-build refuses it before any of it runs, and tools/lock_packages.py locks
        every list with --no-build, so no lock names one."""
        sources = os.path.join(self.home.root, "sources")
        os.makedirs(sources)
        mark = os.path.join(self.home.root, "built.txt")
        sdist = os.path.join(sources, "tinysrc-1.0.tar.gz")
        members = {"tinysrc-1.0/PKG-INFO": b"Metadata-Version: 2.1\nName: tinysrc\nVersion: 1.0\n",
                   "tinysrc-1.0/pyproject.toml": b'[build-system]\nrequires = []\nbuild-backend = "backend"\n'
                                                 b'backend-path = ["."]\n',
                   "tinysrc-1.0/backend.py": ("open(%r, 'w').write('built')\n" % mark).encode("utf-8")}
        with tarfile.open(sdist, "w:gz") as archive:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        with open(sdist, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        with open(self.lock, "w", encoding="utf-8") as handle:
            handle.write("--no-index\n--find-links %s\ntinysrc==1.0 --hash=sha256:%s\n" % (pathlib.Path(sources).as_uri(), digest))
        with open(self.lock, "rb") as handle:
            source_lock = hashlib.sha256(handle.read()).hexdigest()
        with mock.patch.dict(os.environ, {"UV_CACHE_DIR": os.path.join(self.home.root, "uv-cache"),
                                          "UV_PYTHON_DOWNLOADS": "never", "UV_OFFLINE": "1"}):
            with self.assertRaises(environments.EnvironmentRefused) as refused:
                environments.environment(self.envs, self.lock, sha256=source_lock, python=sys.executable)
        self.assertRegex(str(refused.exception), "uv pip sync failed: .*(build|wheel)")
        self.assertFalse(os.path.exists(mark), "the package's own code never ran")
        self.assertFalse(os.path.exists(os.path.join(self.envs, source_lock, environments.READY)))
        self.assertIn("--no-build", lock_packages.compile_command("uv", "locks/cu121.txt"))


class Machine(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self)

    def write(self, values):
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump(values, handle)

    def test_machine_json_is_read_only_as_it_may_be_written(self):
        with self.assertRaisesRegex(deploy.MachineError, "holds no machine.json"):
            deploy.machine(self.home.root)
        good = {"repo": REPO, "channel": "prerelease", "variant": "cu121", "doors": {"TAGPUP_PUBLIC_HOST": "door.example"}}
        self.write(good)
        self.assertEqual(deploy.Machine(REPO, "prerelease", "cu121", deploy.GITHUB_API,
                                        {"TAGPUP_PUBLIC_HOST": "door.example"}), deploy.machine(self.home.root))
        self.write({**good, "api_base": "https://127.0.0.1:8765/"})
        self.assertEqual("https://127.0.0.1:8765", deploy.machine(self.home.root).api_base)
        for wrong, said in (({"chanel": "latest"}, "keys TagPup does not know"), ({"repo": "x"}, "repo"),
                            ({"channel": "nightly"}, "channel"), ({"variant": "rocm"}, "variant"),
                            ({"api_base": "https://api.example.com"}, "api_base"),
                            ({"api_base": "http://127.0.0.1:8765"}, "api_base"),
                            ({"doors": {"PATH": "C:/"}}, "doors")):
            self.write({**good, **wrong})
            with self.assertRaisesRegex(deploy.MachineError, said):
                deploy.machine(self.home.root)
        self.assertEqual(config.DOOR_VARIABLES, deploy.DOOR_VARIABLES)

    def test_a_channels_release_is_found_and_fetched_only_from_githubs_hosts(self):
        machine = deploy.Machine(REPO, "prerelease", "cpu", deploy.GITHUB_API, {})
        assets = [{"name": n, "browser_download_url": "https://github.com/%s/releases/download/%s/%s" % (REPO, TAG, n)}
                  for n in (release.ZIP % TAG, release.MANIFEST, release.SUMS, release.BUNDLE)]
        listed = [{"tag_name": TAG, "prerelease": True, "assets": assets},
                  {"tag_name": "20261101-000000-aaaaaaaaaaaa", "assets": []}, {"tag_name": "v-not-ours"}]
        asked = []

        def github(url, take, hosts=None):
            asked.append((url, hosts))
            if "/releases" in url and "/download/" not in url:
                return 200, take(_Stream(json.dumps(listed).encode()))
            if url.endswith(release.SUMS):
                return 200, take(_Stream(b"cut sho", stop=True))
            return 200, take(_Stream(b"bytes of " + url.encode()))
        found = release.find(machine, get=github)
        self.assertEqual(TAG, found.tag)
        self.assertEqual("https://api.github.com/repos/%s/releases?per_page=30" % REPO, asked[0][0])
        self.assertFalse(asked[0][1]("github.com"), "the API is asked at the API's host alone")
        folder = os.path.join(self.home.root, "updates")
        with self.assertRaises(Unavailable):
            release.fetch(found, folder, machine, get=github)
        hosts = asked[1][1]
        self.assertTrue(hosts("github.com") and hosts("release-assets.githubusercontent.com"))
        self.assertFalse(hosts("github.com.example") or hosts("127.0.0.1"))
        self.assertEqual(sorted([release.ZIP % TAG, release.MANIFEST, release.SUMS + ".part"]), sorted(os.listdir(folder)))
        with self.assertRaises(Unavailable):
            release.find(machine._replace(channel="latest"), get=lambda url, take, hosts=None: (403, None))

    def test_a_download_larger_than_any_release_is_refused_and_leaves_only_its_part(self):
        """A zip larger than any release; a bundle asset replaced by a file larger than any answer (I83, P-S18); a
        release with no bundle, the prereleases before release.yml attached one, downloads nothing (I83)."""
        machine = deploy.Machine(REPO, "prerelease", "cpu", deploy.GITHUB_API, {})
        found = release.Release(TAG, {n: "https://github.com/%s/releases/download/%s/%s" % (REPO, TAG, n)
                                      for n in (release.ZIP % TAG, release.MANIFEST, release.SUMS, release.BUNDLE)})
        folder = os.path.join(self.home.root, "updates")
        asked = []

        def twenty(url, take, hosts=None):
            asked.append(url)
            return 200, take(_Stream(b"x" * 20))
        with mock.patch.object(release, "MOST_ASSET", 8):
            with self.assertRaisesRegex(release.ReleaseRefused, "larger than any release"):
                release.fetch(found, folder, machine, get=twenty)
        self.assertEqual([release.ZIP % TAG + ".part"], os.listdir(folder))
        shutil.rmtree(folder)
        with mock.patch.object(release, "MOST_ANSWER", 8):
            with self.assertRaisesRegex(release.ReleaseRefused, "attestation.jsonl is larger than any attestation's"):
                release.fetch(found, folder, machine, get=twenty)
        self.assertEqual(sorted([release.ZIP % TAG, release.MANIFEST, release.SUMS, release.BUNDLE + ".part"]),
                         sorted(os.listdir(folder)), "the zip of 20 bytes taken, the bundle of 20 refused")
        asked.clear()
        found.assets.pop(release.BUNDLE)
        with self.assertRaisesRegex(release.ReleaseRefused, "release %s has no attestation.jsonl" % TAG):
            release.fetch(found, os.path.join(self.home.root, "other"), machine, get=twenty)
        self.assertEqual([], asked, "nothing downloaded")

    def test_the_latest_channel_takes_only_a_release_the_owner_promoted(self):
        """channel "latest" in the server's machine.json: GitHub's latest alone, never a prerelease nor a draft; a
        repository with none yet is None, one GitHub does not show (a typo in `repo`) is said, not waited on for ever."""
        machine = deploy.Machine(REPO, "latest", "cpu", deploy.GITHUB_API, {})
        asked, answers = [], {}

        def github(url, take, hosts=None):
            asked.append(url)
            status, body = answers["latest" if url.endswith("/latest") else "list"]
            return status, take(_Stream(json.dumps(body).encode())) if status == 200 else None
        promoted = {"tag_name": TAG, "prerelease": False, "draft": False, "assets": []}
        answers["latest"] = (200, promoted)
        self.assertEqual(TAG, release.find(machine, get=github).tag)
        self.assertEqual(["https://api.github.com/repos/%s/releases/latest" % REPO], asked)
        for marked in ({"prerelease": True}, {"draft": True}):
            answers["latest"] = (200, {**promoted, **marked})
            self.assertIsNone(release.find(machine, get=github), marked)
        answers.update(latest=(404, None), list=(200, []))
        self.assertIsNone(release.find(machine, get=github), "a repository with no release promoted yet")
        answers["list"] = (404, None)
        for channel in ("latest", "prerelease"):
            with self.assertRaisesRegex(deploy.MachineError, "no repository %s.*machine.json" % REPO):
                release.find(machine._replace(channel=channel), get=github)

    def test_the_names_agree_with_what_the_release_workflow_builds(self):
        with open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8") as handle:
            self.assertIn(deploy.VERSION_NAME.pattern, handle.read())
        self.assertEqual((build_release.FORMAT, build_release.MANIFEST, build_release.SUMS, build_release.ZIP),
                         (release.FORMAT, release.MANIFEST, release.SUMS, release.ZIP), "build_release imports them")
        self.assertTrue(deploy.VERSION_NAME.match("20261227-101112-" + "a" * build_release.SHORT))
        with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as handle:
            self.assertIn('python-version: "%s"' % environments.PYTHON, handle.read())


CONTAINED = ("20261227-101112-0123456789ab", "20261228-101112-123456789abc", "20261229-101112-23456789abcd",
             "20261230-101112-3456789abcde")


def unlink(link):
    """Take away the link at `link`, never what it points at: a junction is removed as a folder, a symlink as a file."""
    if os.name == "nt":
        os.rmdir(link)
    else:
        os.remove(link)


class InAContainer(unittest.TestCase):
    """A container's installs and the host's check of a version at its start, on releases made as build_release makes
    them, the image's files made in a home of the test's own."""

    def setUp(self):
        self.home = own_home.for_test(self)
        self.installed = os.path.join(self.home.root, "app")
        os.makedirs(self.installed)
        tools = os.path.join(self.home.root, "tools")
        os.makedirs(tools)
        open(os.path.join(tools, deploy.program_file("gh")), "w").close()
        self.environ = {"PATH": tools}
        folder = os.path.join(self.home.root, "image")
        os.makedirs(folder)
        self.image = attestation.Image(os.path.join(folder, "trusted_root.jsonl"), os.path.join(folder, "signer.json"),
                                       sys.executable, os.path.join(folder, "lock.txt"))
        for path, data in ((self.image.trust_root, "{}\n"), (self.image.lock, "flask==3.0.0\n"), (self.image.signer,
                           json.dumps({"repo": REPO, "signer": REPO + "/" + attestation.SIGNER_WORKFLOW}))):
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(data)
        self.asked, self.said = [], []
        self.zips = {}
        for tag in CONTAINED:
            made = os.path.join(self.home.root, "made", tag)
            os.makedirs(made)
            self.zips[tag] = make_release(made, tag)[0]
        for patched in (mock.patch.object(hosts, "IN_A_CONTAINER", True), mock.patch.object(attestation, "IMAGE", self.image),
                        mock.patch.dict(os.environ, {"PATH": tools + os.pathsep + os.environ.get("PATH", "")})):
            patched.start()
            self.addCleanup(patched.stop)

    def gh(self, args, **kwargs):
        self.asked.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    def install(self, tag):
        return install.install(self.installed, self.home.root, self.zips[tag], "cpu", say=self.said.append, run=self.gh,
                               starts=lambda *_args: None,
                               facts=not_elevated.FACTS._replace(user=account.VIRTUAL_ACCOUNT + "1-2-3"))

    def refusal(self, name, baked=CONTAINED[0], **kwargs):
        kwargs.setdefault("environ", self.environ)
        kwargs.setdefault("run", self.gh)
        drop = os.path.dirname(self.zips[baked])   # the image's drop holds the release it bakes, its zip
        return attestation.refusal(self.installed, name, "cpu", (baked, drop), self.image, **kwargs)

    def test_an_install_keeps_each_versions_zip_and_bundle_and_prunes_them_with_it_building_no_environment(self):
        for tag in CONTAINED:
            done = self.install(tag)
            self.assertEqual(self.image.python, done.python, "the server runs on the image's Python environment")
            kept = attestation.kept_zip(self.installed, tag)
            with open(kept, "rb") as handle, open(self.zips[tag], "rb") as made:
                self.assertEqual(made.read(), handle.read(), "the zip it was unpacked from, kept beside it")
            self.assertTrue(os.path.isfile(attestation.bundle_of(kept)), "and its bundle")
        self.assertEqual(len(CONTAINED), len(self.asked), "gh once an install, and no uv")
        for args, tag in zip(self.asked, CONTAINED):
            self.assertEqual(["--repo", REPO, "--signer-workflow", REPO + "/" + attestation.SIGNER_WORKFLOW,
                              "--custom-trusted-root", self.image.trust_root],
                             [args[args.index("--repo")], args[args.index("--repo") + 1], args[args.index("--signer-workflow")],
                              args[args.index("--signer-workflow") + 1]] + args[-2:], "offline, the image's root and signer")
            self.assertEqual(self.zips[tag], args[3])
        newest = sorted(CONTAINED)[-install.KEEP:]
        self.assertEqual(newest, sorted(os.listdir(os.path.join(self.installed, deploy.VERSIONS))))
        self.assertEqual(newest, sorted(os.listdir(os.path.join(self.installed, attestation.KEPT))),
                         "the kept zips pruned with their versions")
        self.assertFalse(os.path.isdir(os.path.join(self.installed, deploy.ENVS)) and
                         os.listdir(os.path.join(self.installed, deploy.ENVS)), "no environment built")
        self.assertIsNone(self.refusal(CONTAINED[-1]), "the host starts what the install kept")

    def test_a_release_whose_lock_is_not_the_images_needs_a_newer_image_and_nothing_is_asked_or_written(self):
        with open(self.image.lock, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("flask==3.1.0\n")
        with self.assertRaisesRegex(release.ReleaseRefused, "TagPup %s was not installed: it needs a newer image: .*"
                                    "%s" % (CONTAINED[0], attestation.NEWER_IMAGE)):
            self.install(CONTAINED[0])
        self.assertEqual(([], []), (self.asked, os.listdir(self.installed)), "gh never asked, nothing written")

    def test_the_hosts_check_refuses_a_version_that_is_not_exactly_its_attested_release(self):
        """What a process running as the uid could leave in the app volume, each refused at the next start."""
        for tag in CONTAINED[:3]:
            self.install(tag)
        self.asked.clear()
        self.assertIsNone(self.refusal(CONTAINED[0]), "the image's own release, its drop's zip")
        self.assertEqual([], self.asked, "checked against the root-owned drop, with no gh")
        self.assertIsNone(self.refusal(CONTAINED[1]))
        self.assertEqual(1, len(self.asked))
        below = self.refusal(CONTAINED[1], baked=CONTAINED[2])
        self.assertRegex(below, "older than TagPup %s, the release this image holds" % CONTAINED[2])
        self.assertEqual(attestation.BELOW, below.kind)
        code = os.path.join(self.installed, deploy.VERSIONS, CONTAINED[1])
        kept = attestation.kept_zip(self.installed, CONTAINED[1])

        def broken(how, why, put_back, kind=attestation.DIFFERS):
            with self.subTest(how):
                said = self.refusal(CONTAINED[1])
                self.assertRegex(said or "", why)
                self.assertEqual(kind, said.kind)
                put_back()
                self.assertIsNone(self.refusal(CONTAINED[1]), "whole again")

        web = os.path.join(code, "tagpup_web.py")
        with open(web, "rb") as handle:
            original = handle.read()

        def restore():
            with open(web, "wb") as handle:
                handle.write(original)
        with open(web, "ab") as handle:
            handle.write(b"# a line\n")
        broken("a file changed", "^tagpup_web.py is not its release's$", restore)
        with open(web, "wb") as handle:
            handle.write(original.replace(b"serving", b"servin!"))   # the same size
        broken("a file changed, its size kept", "^tagpup_web.py is not its release's$", restore)
        added = os.path.join(code, "tagpup", "__pycache__", "__init__.cpython-311.pyc")
        os.makedirs(os.path.dirname(added))
        open(added, "wb").close()
        broken("a .pyc added", "^tagpup/__pycache__/__init__.cpython-311.pyc is not a file of its release$",
               lambda: shutil.rmtree(os.path.dirname(added)))
        os.remove(web)
        broken("a file removed", "^tagpup_web.py of its release is missing$", restore)
        shutil.copyfile(kept, kept + ".whole")
        shutil.copyfile(self.zips[CONTAINED[2]], kept)
        broken("another release's zip kept under its name", "^the zip it is held to is of TagPup %s$" % CONTAINED[2],
               lambda: os.replace(kept + ".whole", kept))
        os.replace(attestation.bundle_of(kept), kept + ".bundle")
        broken("no bundle", "has no %s beside it" % attestation.BUNDLE,
               lambda: os.replace(kept + ".bundle", attestation.bundle_of(kept)))
        os.replace(kept, kept + ".gone")
        broken("no zip kept", "^no zip of its release is kept for it", lambda: os.replace(kept + ".gone", kept))
        os.replace(self.image.signer, self.image.signer + ".gone")
        broken("the image's signer file unreadable", "naming the repository releases come from, could not be read",
               lambda: os.replace(self.image.signer + ".gone", self.image.signer), attestation.UNREADABLE)
        self.assertEqual(attestation.UNREADABLE, self.refusal(CONTAINED[1], environ={"PATH": ""}).kind)
        self.assertRegex(self.refusal(CONTAINED[1], environ={"PATH": ""}), "^gh is not installed")

        def past_its_time(args, **kwargs):
            raise subprocess.TimeoutExpired(args, attestation.GH_SECONDS)
        self.assertEqual(attestation.UNREADABLE, self.refusal(CONTAINED[1], run=past_its_time).kind,
                         "gh past its time: a failed try, never a refusal")
        refused = self.refusal(CONTAINED[1], run=lambda args, **kwargs: subprocess.CompletedProcess(
            args, 1, "", "the bundle does not verify\n"))
        self.assertRegex(refused, "^gh refused the release's attestation: the bundle does not verify$")
        self.assertEqual(attestation.DIFFERS, refused.kind)
        none = attestation.refusal(self.installed, CONTAINED[1], "cpu", None, self.image)
        self.assertRegex(none, "holds no release")
        self.assertEqual(attestation.BELOW, none.kind)

    def link(self, link, target):
        """A junction at `link` to the folder `target` on Windows (what the service's account can make with no
        privilege, and what os.walk and S_ISLNK do not take for a link on Python 3.11), a symlink elsewhere."""
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(target, link)
        else:
            os.symlink(target, link, target_is_directory=True)
        self.addCleanup(lambda: os.path.lexists(link) and unlink(link))

    def test_a_junction_in_a_version_is_refused_by_both_walks_and_nothing_beyond_it_is_read_or_removed(self):
        """#6848: the service's account puts a junction in a kept version, to a folder of the home holding a
        __pycache__: the bytecode walk removes nothing at all, not even the version's own bytecode, and the check
        refuses the version as differing, never reading through it; taken away, the version is whole again."""
        self.install(CONTAINED[0])
        self.install(CONTAINED[1])
        code = os.path.join(self.installed, deploy.VERSIONS, CONTAINED[1])
        beyond = os.path.join(self.home.root, "beyond")
        os.makedirs(os.path.join(beyond, attestation.BYTECODE))
        open(os.path.join(beyond, attestation.BYTECODE, "planted.pyc"), "wb").close()
        own = os.path.join(code, "tagpup", attestation.BYTECODE)
        os.makedirs(own)
        self.link(os.path.join(code, "tagpup", "linked"), beyond)
        removed, why = attestation.without_bytecode(code)
        self.assertEqual((0, "tagpup/linked is a link", attestation.DIFFERS), (removed, why, why.kind))
        self.assertTrue(os.path.isfile(os.path.join(beyond, attestation.BYTECODE, "planted.pyc")), "nothing beyond it")
        self.assertTrue(os.path.isdir(own), "nothing removed while a link is anywhere in the version")
        refused = self.refusal(CONTAINED[1])
        self.assertEqual(("tagpup/linked is a link", attestation.DIFFERS), (refused, refused.kind))
        unlink(os.path.join(code, "tagpup", "linked"))
        self.assertEqual((1, None), attestation.without_bytecode(code), "its own bytecode, once no link is there")
        self.assertIsNone(self.refusal(CONTAINED[1]), "whole again")
        self.assertTrue(os.path.isdir(os.path.join(beyond, attestation.BYTECODE)))
        whole = os.path.join(self.installed, deploy.VERSIONS, CONTAINED[0])
        moved = whole + ".moved"
        os.replace(whole, moved)
        self.link(whole, moved)
        self.assertEqual("its folder is a link", attestation.without_bytecode(whole)[1], "the version's folder itself")
        self.assertEqual("its folder is a link", self.refusal(CONTAINED[0]))

    def test_a_pycache_held_open_is_a_failed_try_said_with_how_it_is_removed(self):
        """A __pycache__ another account wrote, or a program holds open, cannot be removed: a failed try (UNREADABLE),
        never an acceptance, in the words of the platform the host runs on: a container's for the image, Windows'
        for the installer's trust folder."""
        self.install(CONTAINED[1])
        code = os.path.join(self.installed, deploy.VERSIONS, CONTAINED[1])
        held = os.path.join(code, "tagpup", attestation.BYTECODE)
        os.makedirs(held)
        trust = attestation.Trust(self.image.trust_root, self.image.signer)
        for image, words in ((self.image, "docker exec -u root"), (trust, "Remove-Item -LiteralPath '%s'" % held)):
            with self.subTest(type(image).__name__), \
                    mock.patch.object(attestation.shutil, "rmtree", side_effect=PermissionError(13, "held")):
                removed, why = attestation.without_bytecode(code, image)
                self.assertEqual((0, attestation.UNREADABLE), (removed, why.kind))
                self.assertIn("its tagpup/%s could not be removed (PermissionError)" % attestation.BYTECODE, why)
                self.assertIn(words, why)

    def test_on_windows_an_install_verifies_offline_against_the_installers_trust_folder(self):
        """#6848 (the owner's answers 1 and 3): under a host whose tools folder holds the trust folder, gh is asked
        offline against its root, for the repository and signer its signer file names, whatever the caller would have
        verified by, and a release gh refuses there is said with the installer's way out (a trust root older than the
        release's signing is refused as any); with no trust folder, the caller's verify (online), as before."""
        tools = os.path.join(self.home.root, "host-tools")
        trust = os.path.join(tools, deploy.TRUST)
        os.makedirs(trust)
        named = "example-other/TagPup"   # not the caller's: the signer file alone names it
        with open(os.path.join(trust, attestation.TRUST_ROOT), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        with open(os.path.join(trust, attestation.SIGNER), "w", encoding="utf-8") as handle:
            json.dump({"repo": named, "signer": named + "/" + attestation.SIGNER_WORKFLOW}, handle)
        verified, stop = [], uuid.uuid4().hex

        def go_on():   # past the unpack and the keep: no environment is built here
            raise Unavailable(stop)

        def windows(tag, run=self.gh, raised=Unavailable):
            with mock.patch.object(hosts, "IN_A_CONTAINER", False), \
                    mock.patch.dict(os.environ, {deploy.TOOLS_VARIABLE: tools}), self.assertRaises(raised) as caught:
                install.install(self.installed, self.home.root, self.zips[tag], "cpu", say=self.said.append,
                                run=run, verify=verified.append, go_on=go_on, starts=lambda *_args: None,
                                facts=not_elevated.FACTS._replace(user=account.VIRTUAL_ACCOUNT + "1-2-3"))
            return str(caught.exception)

        def rotated(args, **_kwargs):   # gh as it answers a bundle signed after the trust root it is given
            return subprocess.CompletedProcess(args, 1, "", "Error: verifying with issuer: certificate not trusted\n")
        said = windows(CONTAINED[1], rotated, release.ReleaseRefused)
        self.assertIn("gh refused the release's attestation: Error: verifying with issuer: certificate not trusted; if "
                      "it was signed after %s was written, %s" % (os.path.join(trust, attestation.TRUST_ROOT),
                                                                  attestation.FROM_THE_INSTALLER), said)
        self.assertEqual([], verified)
        self.assertEqual(stop, windows(CONTAINED[0]))
        self.assertEqual([], verified, "the caller's verify never asked")
        self.assertEqual(1, len(self.asked))
        args = self.asked[0]
        self.assertEqual([named, named + "/" + attestation.SIGNER_WORKFLOW, os.path.join(trust, attestation.TRUST_ROOT)],
                         [args[args.index("--repo") + 1], args[args.index("--signer-workflow") + 1],
                          args[args.index("--custom-trusted-root") + 1]])
        self.assertIn("attestation  offline, against %s  (releases of %s)" % (os.path.join(trust, attestation.TRUST_ROOT),
                                                                                named), self.said)
        self.asked.clear()
        shutil.rmtree(trust)
        windows(CONTAINED[1])
        self.assertEqual(([os.path.basename(self.zips[CONTAINED[1]])], []),
                         ([os.path.basename(each) for each in verified], self.asked), "no trust folder: the caller's verify")

    def test_the_version_file_is_spelled_once_for_the_host(self):
        self.assertEqual(config.VERSION_FILE, attestation.VERSION_FILE, "the host may not import tagpup.config")


class _Stream:
    def __init__(self, data, stop=False):
        self.data, self.stop = data, stop

    def read(self, size=-1):
        if not self.data and self.stop:
            raise Unavailable("github.com stopped answering part way through a file")
        data, self.data = (self.data, b"") if size < 0 else (self.data[:size], self.data[size:])
        return data


if __name__ == "__main__":
    unittest.main()
