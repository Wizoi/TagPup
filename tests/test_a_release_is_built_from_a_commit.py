"""I71: a feature's last stage end starts the release of main's tip once its whole run is green here, and GitHub makes a prerelease
of that commit (.github/workflows/release.yml, scripts/build_release.py; docs/plans/server-install-and-updates.md, U2).

A small repository of a test's own is released: the zip holds that commit's programs and locks and nothing else -- not
tests/, not docs/, not a file of the repository's top, not a file left untracked (the libraries' folder is never in git:
.gitignore) -- its release.json and SHA256SUMS agree with the files, and the version
names the commit as install_app.commit_of reads it. A commit whose zip lacks a program is refused by the zip's own
--check, and one missing a launcher by its file list, each leaving the output folder empty. Two builds of one commit are
the same bytes. The workflow itself cannot run before it is merged; its file is read as YAML: only a run started by hand
on main, of the commit it is given, releases, and only such a run is in the releasing group, every run value
reaches a script through env:, the write permissions are the attest and release jobs' alone, neither of which runs
the commit's code, every action is pinned by its commit,
nothing is installed but by its SHA-256 (no package manager; the step's own literal, or the pin of
locks/ffmpeg.json, the commit's, for the ffmpeg build), nothing is taken from the tests run, and no step
marks a release latest. The attestation's bundle is put beside the assets it attests, by the name tagpup.deploy.release
spells, after the attest step and before the release is made (I83). The prune deletes only an old prerelease named as a
version, never the latest. Between the attest job and the release, a read-only container smoke of the run's own
release (TheReleasesContainerSmoke), which the release needs.
tests.yml runs nightly and by hand only (no push, no pull_request_target), on its own commit; its tier `linux` is an
Ubuntu job running only tests/test_on_linux_*.py, the files that hold a Linux-only skip, which tools/run_tests.py leaves
out off Linux, counted.
"""
import contextlib
import datetime
import hashlib
import http.server
import importlib.util
import io
import json
import os
import posixpath
import re
import shlex
import shutil
import socket
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_release  # noqa: E402
import install_app  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tools"))
import run_tests  # noqa: E402

sys.path.insert(0, ROOT)
import tagpup_web  # noqa: E402
from tagpup import config, deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.deploy import attestation, host, release  # noqa: E402
from tagpup.ml import photo_models  # noqa: E402
from tagpup.services import accounts  # noqa: E402
from tagpup.web import lifecycle, security  # noqa: E402

CONTAINER = os.path.join(ROOT, "deploy", "container")
# deploy/container/compose.py is no package's: loaded from its file, as the container's own test does, so the
# test of third-party imports does not read it as one
_SPEC = importlib.util.spec_from_file_location("compose", os.path.join(CONTAINER, "compose.py"))
compose = sys.modules["compose"] = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(compose)

COMMITTED = "2026-12-27T10:11:12+00:00"

#: A small tree of TagPup's shape: the launchers, the code's folders, the locks, and what is not code.
TREE = {
    "tagpup_web.py": "import sys\nfrom tagpup import release_probe  # noqa: F401\nsys.exit(0 if '--check' in sys.argv else 3)\n",
    "tagpup_cli.py": "print('the CLI')\n",
    "tagpup/__init__.py": "",
    "tagpup/release_probe.py": "READY = True\n",
    "tagpup/store/__init__.py": "",
    "tagpup/store/schema.py": "LATEST = 7\nBASELINE = 3\n",
    "scripts/a_program.py": "print('a program')\n",
    "scripts/Install-TagPup.ps1": "Write-Host 'the installer'\n",
    "web/index.html": "<p>a page</p>\n",
    "locks/cpu.txt": "flask==3.0.0 --hash=sha256:00\n",
    "locks/test.txt": "flask==3.0.0 --hash=sha256:00\nruff==0.1 --hash=sha256:11\n",
    "tests/test_something.py": "import unittest\n",
    "docs/notes.md": "not code\n",
    "README.md": "a readme\n",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class ARepository:
    """A git repository of the test's own holding `files`, committed at COMMITTED; `untracked` written, not added."""

    def __init__(self, test, files, untracked=()):
        self.root = tempfile.mkdtemp(prefix="tagpup-release-repo-")
        test.addCleanup(shutil.rmtree, self.root, True)
        for name, text in files.items():
            self.write(name, text)
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "a small tree")
        for name in untracked:
            self.write(name, "LEFT = 'untracked'\n")
        self.commit = self.git("rev-parse", "HEAD")

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_DATE=COMMITTED, GIT_COMMITTER_DATE=COMMITTED)
        done = processes.run(["git", "-c", "user.name=Release Test", "-c", "user.email=release@example.invalid",
                              "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", "-C", self.root] + list(args),
                             capture_output=True, text=True, env=env, timeout=60)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()


class AReleaseOfACommit(unittest.TestCase):

    def out(self):
        folder = tempfile.mkdtemp(prefix="tagpup-release-out-")
        self.addCleanup(shutil.rmtree, folder, True)
        return folder

    def build(self, repo):
        out = self.out()
        manifest = build_release.build(repo.commit, out, repo=repo.root, say=lambda line: None)
        return out, manifest

    def test_the_zip_holds_the_commits_code_and_its_manifest_and_sums_agree(self):
        repo = ARepository(self, TREE, untracked=["tagpup/untracked_notes.py"])
        out, manifest = self.build(repo)

        stamp = datetime.datetime.fromisoformat(COMMITTED).strftime("%Y%m%d-%H%M%S")
        version = "%s-%s" % (stamp, repo.commit[:build_release.SHORT])
        zip_name = "TagPup-%s.zip" % version
        self.assertEqual(sorted([zip_name, "release.json", "Install-TagPup.ps1", "SHA256SUMS"]), sorted(os.listdir(out)))
        unpacked = self.out()
        with zipfile.ZipFile(os.path.join(out, zip_name)) as archive:
            held = {name: archive.read(name) for name in archive.namelist()}
            archive.extractall(unpacked)
        self.assertEqual(sorted(["tagpup_web.py", "tagpup_cli.py", "tagpup/__init__.py", "tagpup/release_probe.py",
                                 "tagpup/store/__init__.py", "tagpup/store/schema.py", "scripts/a_program.py",
                                 "scripts/Install-TagPup.ps1", "web/index.html", "locks/cpu.txt", "locks/test.txt", "VERSION.txt", "release.json"]),
                         sorted(held), "the programs, the locks, the version and the manifest; never tests/, docs/, "
                                       "a file of the repository's top or one left untracked")

        with open(os.path.join(out, "release.json"), "rb") as handle:
            beside = handle.read()
        self.assertEqual(beside, held["release.json"], "the manifest beside the zip is the one inside it")
        self.assertEqual(manifest, json.loads(beside))
        self.assertEqual({"format": build_release.FORMAT, "version": version, "commit": repo.commit,
                          "schema": {"latest": 7, "baseline": 3},
                          "locks": {"cpu.txt": sha256(held["locks/cpu.txt"]),
                                    "test.txt": sha256(held["locks/test.txt"])},
                          "min_host": build_release.MIN_HOST}, manifest,
                         "the commit's own schema numbers, not this checkout's; each lock by the hash of its bytes")
        self.assertEqual(repo.commit[:build_release.SHORT], install_app.commit_of(version))
        self.assertEqual(version, config.code_version(unpacked), "the name a server reads of the unpacked zip")

        with open(os.path.join(out, "SHA256SUMS"), encoding="utf-8") as handle:
            sums = dict(reversed(line.split("  ", 1)) for line in handle.read().splitlines())
        with open(os.path.join(out, "Install-TagPup.ps1"), "rb") as handle:
            self.assertEqual(held["scripts/Install-TagPup.ps1"], handle.read(), "the installer is the commit's")
        for name in (zip_name, "release.json", "Install-TagPup.ps1"):
            with open(os.path.join(out, name), "rb") as handle:
                self.assertEqual(sha256(handle.read()), sums.pop(name), name)
        self.assertEqual({}, sums, "SHA256SUMS names every asset and nothing else")

    def test_a_zip_missing_a_program_is_refused_and_leaves_nothing(self):
        # A module the server imports was never committed: the zip lacks it, and the zip's own --check fails.
        lacks_a_module = ARepository(self, {k: v for k, v in TREE.items() if k != "tagpup/release_probe.py"},
                                     untracked=["tagpup/release_probe.py"])
        # A launcher was never committed: the zip's file list refuses it before anything runs.
        lacks_a_launcher = ARepository(self, {k: v for k, v in TREE.items() if k != "tagpup_cli.py"})
        # The server's installer was never committed: a release a server cannot be installed or repaired from.
        lacks_the_installer = ARepository(self, {k: v for k, v in TREE.items() if k != "scripts/Install-TagPup.ps1"})
        for repo, said in ((lacks_a_module, "--check exited"), (lacks_a_launcher, "tagpup_cli.py is missing"),
                           (lacks_the_installer, "Install-TagPup.ps1 is missing")):
            with self.subTest(said):
                out = self.out()
                with self.assertRaises(build_release.ReleaseRefused) as refused:
                    build_release.build(repo.commit, out, repo=repo.root, say=lambda line: None)
                self.assertIn(said, str(refused.exception))
                self.assertEqual([], os.listdir(out), "a refused build publishes nothing")

    def test_two_builds_of_one_commit_are_the_same_bytes(self):
        repo = ARepository(self, TREE)
        first, _ = self.build(repo)
        second, _ = self.build(repo)
        self.assertEqual(sorted(os.listdir(first)), sorted(os.listdir(second)))
        for name in os.listdir(first):
            with open(os.path.join(first, name), "rb") as one, open(os.path.join(second, name), "rb") as two:
                self.assertEqual(one.read(), two.read(), name)


def workflow(name):
    with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as handle:
        document = yaml.safe_load(handle)
    # YAML 1.1 reads the key `on` as True.
    document["on"] = document.pop(True, document.get("on"))
    return document


class TheReleaseWorkflow(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.release = workflow("release.yml")
        cls.steps = [(job, step) for job, body in cls.release["jobs"].items() for step in body["steps"]]

    def test_only_a_run_of_main_started_by_hand_releases(self):
        self.assertEqual({"workflow_dispatch": {"inputs": {"commit": {
            "description": "The commit the whole suite was green on: refused unless it is main's tip",
            "required": True, "type": "string"}}}}, self.release["on"],
            "a feature's last stage end starts it once the whole suite is green here; no GitHub run of the suite gates it")
        condition = self.release["jobs"]["build"]["if"]
        self.assertEqual("github.ref == 'refs/heads/main'", condition)
        self.assertEqual(["build", "build", "build"], [self.release["jobs"]["attest"]["needs"]]
                         + [self.release["jobs"][job]["needs"][0] for job in ("smoke", "release")],
                         "every job but the build's needs it, so a run of another branch makes nothing")
        # A run that will not release never takes the releasing group: it would cancel main's waiting release.
        self.assertEqual({"group": "${{ %s && 'release' || format('not-a-release-{0}', github.run_id) }}"
                                   % condition, "cancel-in-progress": False}, self.release["concurrency"],
                         "the group is `release` exactly when the build job's `if` holds, else the run's own")
        self.assertFalse([job for job, body in self.release["jobs"].items() if "concurrency" in body],
                         "the whole run, build to release, is the one group's")
        checkout = [(job, step) for job, step in self.steps if step.get("uses", "").startswith("actions/checkout@")]
        self.assertEqual(["build", "smoke"], [job for job, _step in checkout], "the jobs that write check out nothing")
        for _job, step in checkout:
            self.assertEqual("${{ github.sha }}", step["with"]["ref"])
            self.assertIs(False, step["with"]["persist-credentials"])
        self.assertTrue(any("merge-base --is-ancestor" in step.get("run", "") for _job, step in self.steps),
                        "the commit is refused unless main holds it")
        tested = [step for _job, step in self.steps if step.get("env", {}).get("TESTED")]
        self.assertEqual(1, len(tested))
        self.assertEqual({"HEAD_SHA": "${{ github.sha }}", "TESTED": "${{ inputs.commit }}"}, tested[0]["env"])
        self.assertEqual(['[ "$TESTED" = "$HEAD_SHA" ] || {',
                          '  echo "::error::main\'s tip is $HEAD_SHA, not $TESTED, the commit the suite was green on: '
                          'no release"; exit 1; }'], tested[0]["run"].splitlines()[:2],
                         "the built commit is refused, before anything else, unless it is the one the suite was green on")

    def test_only_the_attest_and_release_jobs_write(self):
        self.assertEqual({}, self.release["permissions"])
        self.assertEqual({"build": {"contents": "read"},
                          "attest": {"contents": "read", "id-token": "write", "attestations": "write"},
                          "smoke": {"contents": "read"}, "release": {"contents": "write"}},
                         {job: body["permissions"] for job, body in self.release["jobs"].items()})

    def test_run_values_reach_a_script_only_through_env_and_actions_are_pinned(self):
        for job, step in self.steps:
            self.assertNotIn("${{", step.get("run", ""), "%s: %s" % (job, step.get("name")))
            uses = step.get("uses")
            if uses:
                self.assertRegex(uses, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$", "pinned by its commit")
                self.assertFalse(uses.startswith("actions/cache"), "nothing taken from another run")
                self.assertNotIn("run-id", step.get("with", {}), "no artifact of the tests run")

    def test_nothing_unpinned_is_installed_in_the_job_that_writes_the_zip(self):
        # A package manager's install script runs as administrator on the runner that then writes dist/.
        for job, step in self.steps:
            script = step.get("run", "")
            self.assertNotRegex(script, r"\b(choco|winget|scoop)\b|\bnpm (install|ci)\b|\bpip install\b",
                                "%s: %s" % (job, step.get("name")))
            for line in script.splitlines():
                if "uv pip" in line:
                    self.assertIn("--require-hashes", line, "the packages only by the lock's hashes")
            if re.search(r"\b(curl|wget|Invoke-WebRequest)\b", script):
                self.assertIn("sha256sum -c", script, "a download is refused unless its SHA-256 is the pinned one")
                pinned = [value for name, value in step.get("env", {}).items() if name.endswith("_SHA256")]
                if "json.load(open('locks/ffmpeg.json'))" in script:
                    # The ffmpeg build's pin is the checked-out commit's locks/ffmpeg.json, as every other reader's
                    # (tests/test_github_tests_what_a_server_installs.py): no second copy of it in the step.
                    self.assertEqual([], pinned, step.get("name"))
                    self.assertIn("b['sha256']", script)
                    self.assertRegex(script, r'echo "\$sha256  \$zip" \| sha256sum -c -')
                    continue
                self.assertEqual(1, len(pinned), step.get("name"))
                self.assertRegex(pinned[0], r"^[0-9a-f]{64}$")

    def test_every_asset_is_attested_and_no_step_marks_a_release_latest(self):
        attest = [step for _job, step in self.steps if "attest-build-provenance" in step.get("uses", "")]
        self.assertEqual("dist/*", attest[0]["with"]["subject-path"])
        scripts = "\n".join(step.get("run", "") for _job, step in self.steps)
        self.assertEqual(["--latest=false"] * 2, re.findall(r"--latest\S*", scripts),
                         "the draft and its publishing both say not latest, and nothing else names latest")
        self.assertNotIn("make_latest", scripts)
        create = [line for line in scripts.splitlines() if "gh release create" in line]
        self.assertEqual(1, len(create))
        self.assertIn("--draft", create[0], "drafted first: immutable releases lock what was published")
        self.assertIn("--prerelease", create[0])

    def test_the_attestations_bundle_is_published_beside_the_assets_it_attests(self):
        """I83: a server verifies a release against its bundle alone (release.attested_by --bundle), so the bundle the
        attest step wrote is an asset by the name release.BUNDLE, put in dist/ after the attestation signed what dist/
        held and before `gh release create dist/*` publishes it."""
        publish = self.release["jobs"]["attest"]["steps"]

        def where(holds):
            found = [n for n, step in enumerate(publish) if holds(step)]
            self.assertEqual(1, len(found))
            return found[0]
        attest = where(lambda step: "attest-build-provenance" in step.get("uses", ""))
        bundle = where(lambda step: "bundle-path" in str(step.get("env", {})))
        upload = where(lambda step: "upload-artifact" in step.get("uses", ""))
        self.assertTrue(attest < bundle < upload, "attested, the bundle put in dist/, then handed on")
        self.assertEqual(("release-attested", "dist/"), (publish[upload]["with"]["name"], publish[upload]["with"]["path"]))
        released = self.release["jobs"]["release"]["steps"]
        self.assertEqual({"name": "release-attested", "path": "dist"}, released[0]["with"], "what the smoke ran")
        create = [step for step in released if "gh release create" in step.get("run", "")]
        self.assertEqual(1, len(create))
        self.assertEqual("attest", publish[attest].get("id"))
        self.assertEqual({"BUNDLE": "${{ steps.attest.outputs.bundle-path }}"}, publish[bundle]["env"])
        self.assertEqual(['test -s "$BUNDLE"', 'cp "$BUNDLE" dist/%s' % release.BUNDLE],
                         publish[bundle]["run"].splitlines(), "an empty or missing bundle fails the run unpublished")
        self.assertIn("dist/*", create[0]["run"])

    def test_the_published_bundle_verifies_the_zip_as_a_server_verifies_it_before_it_is_published(self):
        """I83 (scenario 16): the bundle the attest step wrote is proven, by the real gh with no token and a config of
        its own, to verify the zip as release.attested_by asks it, after it is put in dist/ and before `gh release
        create`: a bundle of another shape (an upgrade of the attest action) fails the run unpublished, never a release
        every server refuses."""
        publish = self.release["jobs"]["attest"]["steps"]
        names = [step.get("name") for step in publish]
        verify = names.index("The bundle verifies the zip as a server verifies it, with no token")
        self.assertTrue(names.index("The attestation's bundle, beside the assets") < verify
                        < [n for n, step in enumerate(publish) if "upload-artifact" in step.get("uses", "")][0],
                        "verified before the attested assets go on to the smoke and the release")
        step = publish[verify]
        self.assertEqual({"REPO": "${{ github.repository }}", "VERSION": "${{ needs.build.outputs.version }}"},
                         step["env"], "no GH_TOKEN: verified as a server is, never signed in")
        ran = shlex.split(step["run"].replace("\\\n", " "))
        self.assertEqual('GH_CONFIG_DIR=$(mktemp -d)', ran[0])
        with mock.patch.object(deploy, "program", lambda name, environ=None: name):   # attestation.command's
            asked = release.attestation_command("dist/" + release.ZIP % "$VERSION", "$REPO")
        self.assertEqual([each.replace(os.sep, "/") for each in asked], ran[1:])

    def test_the_prune_deletes_only_old_prereleases_of_this_workflow_and_never_the_latest(self):
        # The step holds contents: write: a promoted release (no longer a prerelease) and the latest stay, and only a
        # tag spelled as a version is ever looked at.
        prune = [step for job, step in self.steps
                 if job == "release" and step.get("name") == "Delete prereleases older than 30 days"]
        self.assertEqual(1, len(prune))
        script = prune[0]["run"]
        selected = re.search(r"select\((.*)\)\s*\|\s*\[\.tag_name", script, re.S)
        self.assertTrue(selected, script)
        self.assertTrue(selected.group(1).startswith(".prerelease and (.draft | not) and (.tag_name | test("),
                        selected.group(1))
        pattern = re.search(r'test\("([^"]+)"\)', selected.group(1)).group(1)
        version = "20261227-101112-" + "0123456789abcdef"[:build_release.SHORT]
        self.assertRegex(version, pattern, "a version's name is a tag the prune may delete")
        for other in ("v1.0", version + "-extra", "x" + version):
            self.assertNotRegex(other, pattern)
        self.assertIn('[ "$tag" != "$latest" ] || continue', script)
        self.assertIn("releases/latest", script)
        deletes = [(job, step.get("name")) for job, step in self.steps
                   for line in step.get("run", "").splitlines() if "gh release delete" in line]
        self.assertEqual([("release", "Publish as a prerelease, drafted first"),
                          ("release", "Delete prereleases older than 30 days")], deletes,
                         "a release is deleted only by the prune, or as a draft an interrupted run left")
        publish = [step["run"] for _job, step in self.steps
                   if step.get("name") == "Publish as a prerelease, drafted first"][0].splitlines()
        at = [n for n, line in enumerate(publish) if "gh release delete" in line][0]
        self.assertIn('--json isDraft --jq .isDraft 2> /dev/null)" = "true" ]', publish[at - 1],
                      "the publish step deletes only a draft")


def _env_file(path):
    with open(path, encoding="utf-8") as handle:
        return dict(line.rstrip("\n").split("=", 1) for line in handle if line.strip())


class _Door(http.server.ThreadingHTTPServer):
    """A door on this machine's loopback answering GET /<status> with that status and a body naming it; `asked` holds
    each request's (Host, X-Forwarded-For)."""
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Answer)
        self.asked = []
        self.base = "http://127.0.0.1:%d" % self.server_address[1]


class _Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.asked.append((self.headers.get("Host"), self.headers.get("X-Forwarded-For")))
        body = ("answered " + self.path).encode()
        self.send_response(int(self.path.strip("/")))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TheReleasesContainerSmoke(unittest.TestCase):
    """The release's container smoke (docs/plans/linux-install.md, "How it is proven"; DECISIONS 2027-01-01, the
    release's container smoke runs in a read-only job of its own): between the attest job and the release, a job that
    may write nothing and hands docker no token builds the image from this run's own release by the Dockerfile's named
    context `release` (with none, the published image still downloads the release by its tag), runs it in a network of
    its own placed as the compose file places TagPup and its Tailscale sidecar, and asks it what the plan asks, in the
    plan's order, each check a step of its own, so a red run says which one failed and publishes nothing. It first runs
    on GitHub, at the next release: here its definition is read, its one Python step run, on the commit's own
    compose.py and tagpup.core.serving, and its checks' request (ask.py) run against a port nothing listens on and a
    door of this machine's own."""

    @classmethod
    def setUpClass(cls):
        cls.release = workflow("release.yml")
        cls.jobs = cls.release["jobs"]
        cls.smoke = cls.jobs["smoke"]["steps"]
        with open(os.path.join(ROOT, "deploy", "container", "Dockerfile"), encoding="utf-8") as handle:
            cls.dockerfile = handle.read()

    def step(self, name):
        found = [step for step in self.smoke if step.get("name") == name]
        self.assertEqual(1, len(found), name)
        return found[0]

    def placed(self):
        """The smoke's Python step, run as GitHub runs it on the commit's checkout: (its GITHUB_ENV, its .args files).
        The photos folder's group is the runner's, never 0 there (set-up refuses 0); a folder here has none."""
        step = [step for step in self.smoke if step.get("shell") == "python3 {0}"]
        self.assertEqual(1, len(step), "one Python step places the smoke")
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch, True)
        github_env = os.path.join(scratch, "github.env")
        environ = {"REPO": "example-owner/TagPup", "RUN_ID": "4242", "RUNNER_TEMP": scratch,
                   "GITHUB_WORKSPACE": ROOT, "GITHUB_ENV": github_env}
        real = os.stat

        def stat(path, *args, **kwargs):
            found = real(path, *args, **kwargs)
            return os.stat_result(found[:5] + (1001,) + found[6:]) if os.path.basename(path) == "photos" else found
        with mock.patch.dict(os.environ, environ), mock.patch.object(sys, "path", [CONTAINER] + sys.path), \
                mock.patch.object(os, "stat", stat):
            exec(compile(step[0]["run"], "release.yml", "exec"), {"__name__": "__main__"})
        values = _env_file(github_env)
        args = {}
        for name in ("network", "tagpup", "probe", "models"):
            with open(os.path.join(values["SMOKE"], name + ".args"), encoding="utf-8") as handle:
                args[name] = handle.read().splitlines()
        return values, args

    def ask(self, *argv, forwarded=None):
        """The step's own ask.py, run as the runner's python3 runs it: (None, its output) when it passes, else (its exit
        message, its output). An exception it raises (a traceback, exit 1 on the runner) fails the test."""
        text = re.search(r"<<'ASK'\n(.*?)\nASK$", self.step("The checks' request")["run"], re.M | re.S).group(1)
        out = io.StringIO()
        environ = {"FORWARDED": forwarded} if forwarded else {}
        with mock.patch.object(sys, "argv", ["ask.py"] + list(argv)), contextlib.redirect_stdout(out), \
                mock.patch.dict(os.environ, environ):
            for name in ("FORWARDED", "BODY"):
                if name not in environ:
                    os.environ.pop(name, None)
            try:
                exec(compile(text, "ask.py", "exec"), {"__name__": "__main__"})
            except SystemExit as stopped:
                return str(stopped.code), out.getvalue()
        return None, out.getvalue()

    def test_a_port_nothing_listens_on_answers_closed_and_only_closed_passes_there(self):
        """Check 6's second request: the local door listens on TagPup's own loopback alone, so from the runner its
        port refuses the connection; ask.py says `closed`, and a check expecting an answer there fails by its message."""
        with socket.socket() as held:
            held.bind(("127.0.0.1", 0))
            port = held.getsockname()[1]
        url = "http://127.0.0.1:%d/api/server" % port
        host = "127.0.0.1:%d" % port
        self.assertEqual((None, ""), self.ask("closed", "GET", url, host))
        failed, _ = self.ask("200", "GET", url, host)
        self.assertEqual("\nGET %s for %s answered closed, not 200" % (url, host), failed)

    def test_an_answer_passes_only_when_its_status_is_the_one_expected(self):
        door = _Door()
        threading.Thread(target=door.serve_forever, daemon=True).start()
        self.addCleanup(door.server_close)
        self.addCleanup(door.shutdown)
        self.assertEqual((None, "answered /403"), self.ask("403", "GET", door.base + "/403", "tagpup.example-tailnet.ts.net",
                                                           forwarded="100.64.0.7"))
        self.assertEqual((None, "answered /200"), self.ask("200", "GET", door.base + "/200", "127.0.0.1:8091"))
        failed, said = self.ask("200", "GET", door.base + "/403", "tagpup.example-tailnet.ts.net")
        self.assertEqual(("\nGET %s/403 for tagpup.example-tailnet.ts.net answered 403, not 200" % door.base, "answered /403"),
                         (failed, said))
        failed, _ = self.ask("closed", "GET", door.base + "/200", "127.0.0.1:8091")
        self.assertEqual("\nGET %s/200 for 127.0.0.1:8091 answered 200, not closed" % door.base, failed)
        self.assertEqual([("tagpup.example-tailnet.ts.net", "100.64.0.7"), ("127.0.0.1:8091", None),
                          ("tagpup.example-tailnet.ts.net", None), ("127.0.0.1:8091", None)], door.asked,
                         "the Host each check names, and X-Forwarded-For only when FORWARDED is set")

    def test_attest_then_the_smoke_then_the_release_which_alone_writes_it(self):
        self.assertEqual("build", self.jobs["attest"]["needs"])
        self.assertEqual(["build", "attest"], self.jobs["smoke"]["needs"])
        self.assertEqual(["build", "smoke"], self.jobs["release"]["needs"], "a failed smoke publishes nothing")
        self.assertEqual({"contents": "read"}, self.jobs["smoke"]["permissions"], "the smoke runs the commit's code")
        smoke = json.dumps(self.smoke)
        for token in ("github.token", "secrets.", "GH_TOKEN", "docker login", "docker push"):
            self.assertNotIn(token, smoke, "no token reaches docker, and nothing is pushed")
        self.assertEqual({"name": "release-attested", "path": "dist"},
                         [step["with"] for step in self.smoke if "download-artifact" in step.get("uses", "")][0])

    def test_the_image_is_built_from_the_runs_release_and_else_downloads_it_by_its_tag(self):
        assets = (deploy.ZIP % "${TAG}", release.SUMS, release.BUNDLE)
        stage = re.search(r"^FROM scratch AS release\n(.*?)\n\n", self.dockerfile, re.M | re.S)
        self.assertTrue(stage, "a stage named release, which a context of that name replaces")
        self.assertLess(stage.start(), self.dockerfile.index(" AS fetch\n"), "defined before the fetch stage copies it")
        self.assertEqual(["https://github.com/${REPO}/releases/download/${TAG}/" + name for name in assets],
                         re.findall(r"https://\S+", stage.group(1)), "with no context: the release by its tag")
        self.assertIn("\nCOPY --from=release %s /fetch/release/\n" % " ".join(assets), self.dockerfile)
        self.assertNotRegex(self.dockerfile, r"curl[^\n]*/\$TAG/", "the fetch stage downloads no release itself")
        build = self.step("The image, built from this run's release by the named context release")
        self.assertEqual({"REPO": "${{ github.repository }}", "VERSION": "${{ needs.build.outputs.version }}"},
                         build["env"])
        ran = shlex.split(build["run"].replace("\\\n", " "))
        self.assertEqual(["DOCKER_BUILDKIT=1", "docker", "build", "-f", "deploy/container/Dockerfile",
                          "--build-context", "release=dist", "--build-arg", "REPO=$REPO", "--build-arg",
                          "TAG=$VERSION", "-t", "$IMAGE", "."], ran)

    def test_tagpup_and_its_probe_are_placed_as_the_compose_file_places_tagpup_and_its_sidecar(self):
        values, args = self.placed()
        defined = compose.compose("ghcr.io/example-owner/tagpup@sha256:" + "0" * 64)
        service = defined["services"]["tagpup"]
        net = values["NET"]
        self.assertEqual(["--driver", "bridge", "--subnet",
                          defined["networks"][compose.NETWORK]["ipam"]["config"][0]["subnet"], net], args["network"])
        tagpup, probe = args["tagpup"], args["probe"]

        def flag(each, name):
            return [each[n + 1] for n, arg in enumerate(each) if arg == name]
        self.assertEqual([net], flag(tagpup, "--network"))
        self.assertEqual([service["networks"][compose.NETWORK]["ipv4_address"]], flag(tagpup, "--ip"))
        self.assertEqual([defined["services"]["tailscale"]["networks"][compose.NETWORK]["ipv4_address"]],
                         flag(probe, "--ip"), "the probe holds the Tailscale sidecar's address")
        for each in (tagpup, probe):
            self.assertEqual(service["read_only"], "--read-only" in each)
            self.assertEqual(service["cap_drop"], flag(each, "--cap-drop"))
            self.assertEqual(service["security_opt"], flag(each, "--security-opt"))
            self.assertEqual(service["tmpfs"], flag(each, "--tmpfs"))
            self.assertEqual([service["restart"]], flag(each, "--restart"))
            self.assertEqual(["1001"], flag(tagpup, "--group-add"), "the photos folder's group, as compose's group_add")
        for each in (tagpup, probe):
            self.assertEqual(["%d:%d" % (compose.UID, compose.GID)], flag(each, "--user"),
                             "compose's user by default: %s" % service["user"])
            self.assertFalse({"-p", "--publish", "-P", "--publish-all", "--privileged"} & set(each), "no port published")
            self.assertTrue(all(value.endswith("4242") for value in flag(each, "--name")), "the run's id")
        self.assertEqual(["2m"], [service["stop_grace_period"]], "the stop's grace, as --stop-timeout spells it:")
        self.assertEqual(["120"], flag(tagpup, "--stop-timeout"))
        mounts = dict(reversed(m.split(",")[1:3]) for m in flag(tagpup, "--mount"))
        self.assertEqual({"target=" + compose.APP: "source=tagpup-smoke-4242-app",
                          "target=" + compose.HOME: "source=tagpup-smoke-4242-home",
                          "target=" + compose.MODELS: "source=tagpup-smoke-4242-models",
                          "target=" + compose.PHOTOS: "source=" + os.path.join(values["SMOKE"], "photos"),
                          "target=" + compose.KEY_FILE: "source=" + values["KEY"]}, mounts,
                         "three named volumes, the photos folder bound, the key a mount of its own")
        self.assertEqual(["type=volume", "type=volume", "type=volume", "type=bind", "type=bind"],
                         [m.split(",")[0] for m in flag(tagpup, "--mount")])
        self.assertEqual(["models:%s:ro" % compose.MODELS],
                         [mount for mount in service["volumes"]
                          if isinstance(mount, str) and mount.startswith("models:")])
        self.assertEqual([",readonly"], [m[-9:] for m in flag(tagpup, "--mount") if "target=" + compose.MODELS in m],
                         "I138: TagPup mounts the models volume read-only, as compose's")
        self.assertTrue(flag(tagpup, "--mount")[-1].endswith(",readonly"), "the key as a secret is: read-only")
        self.assertTrue(values["KEY"].startswith("/dev/shm/"), "sealing refuses a key on a volume's device")
        self.assertEqual([values["IMAGE"], "latest"], tagpup[-2:], "compose's command: the channel, latest by default")
        self.assertEqual([values["IMAGE"], "infinity"], probe[-2:])
        self.assertEqual(["sleep"], flag(probe, "--entrypoint"), "the image's own Python, and no Tailscale")
        with open(os.path.join(values["SMOKE"], "home", compose.MACHINE), encoding="utf-8") as handle:
            doors = json.load(handle)["doors"]
        self.assertEqual({"TAGPUP_REMOTE_HOSTS": values["PRIVATE"]}, doors, "set-up's own home: the private door alone")
        self.assertEqual("%s %s" % (compose.MACHINE, compose.ROOTS), values["HOME_FILES"])
        self.assertEqual((str(tagpup_web.PORT), str(tagpup_web.REMOTE_PORT), attestation.IMAGE.python),
                         (values["LOCAL_PORT"], values["REMOTE_PORT"], values["PYTHON"]))
        self.assertEqual((posixpath.join(compose.APP, host.HOST, host.SERVER), posixpath.join(compose.APP, deploy.VERSIONS)),
                         (values["SERVER_FILE"], values["VERSIONS"]))

    def test_the_models_step_runs_as_compose_runs_it_with_no_network_on_an_empty_volume_and_drop(self):
        """I138: compose's models step before TagPup, as its depends_on: its flags, its uid, the models volume read-write
        and set-up's empty drop folder read-only and nothing else, its entrypoint; `--network none`, so the fill ends 0
        and names each file missing (the shell step fails on a name it does not find), and nothing is downloaded."""
        values, args = self.placed()
        fill = compose.compose("ghcr.io/example-owner/tagpup@sha256:" + "0" * 64)["services"][compose.FILL]
        models = args["models"]

        def flag(name):
            return [models[n + 1] for n, arg in enumerate(models) if arg == name]
        self.assertEqual(["none"], flag("--network"), "no route: the smoke downloads nothing")
        self.assertEqual((fill["read_only"], fill["cap_drop"], fill["security_opt"], fill["tmpfs"], [fill["restart"]]),
                         ("--read-only" in models, flag("--cap-drop"), flag("--security-opt"), flag("--tmpfs"),
                          flag("--restart")))
        self.assertEqual(["no"], flag("--restart"))
        self.assertEqual([fill["user"]], flag("--user"))
        drop = os.path.join(values["SMOKE"], compose.FACE_MODELS)
        self.assertEqual(["type=volume,source=tagpup-smoke-4242-models,target=" + compose.MODELS,
                          "type=bind,source=%s,target=%s,readonly" % (drop, compose.DROP)], flag("--mount"),
                         "the volume TagPup then mounts read-only, and the drop; no app, home, photos or key")
        self.assertTrue(os.path.isdir(drop), "set-up's drop folder (set-up makes it empty: TheModelsMount)")
        self.assertEqual([fill["entrypoint"][0]], flag("--entrypoint"))
        self.assertEqual([values["IMAGE"]] + fill["entrypoint"][1:], models[-len(fill["entrypoint"]):])
        self.assertTrue(all(value.endswith("4242") for value in flag("--name")), "the run's id")
        self.assertEqual(photo_models.face_weights()[-1], values["MISSING"].split()[-1])
        self.assertEqual(sorted([f for m in photo_models.MODELS.values() for f in m["files"]] + photo_models.face_weights()),
                         sorted(values["MISSING"].split()), "each pinned file and face weight, said missing")
        self.assertIn("tagpup-smoke-4242-models", values["VOLUMES"].split(), "removed by the last step")
        run = self.step("TagPup and the probe, in a network of their own shaped as compose's")["run"]
        self.assertLess(run.index('"$SMOKE/models.args"'), run.index("docker create"), "the fill before TagPup")
        self.assertIn('grep -qF "$file" "$SMOKE/models.log"', run)
        self.assertIn('docker rm -f "$PROBE" "$TAGPUP" "$FILL"', self.smoke[-1]["run"])

    def test_a_flag_of_the_compose_files_the_smoke_does_not_know_fails_it(self):
        with mock.patch.dict(sys.modules["compose"].LOCKED, {"pids_limit": 100}), self.assertRaises(KeyError):
            self.placed()

    def test_the_checks_run_in_the_plans_order_and_the_last_step_removes_everything(self):
        names = [step.get("name") for step in self.smoke]
        checks = [name for name in names if re.match(r"\d\. ", name or "")]
        self.assertEqual([
            "1. The local door, on TagPup's own loopback, gives the version",
            "2. The local door refuses the tailnet's name as Host",
            "3. From the sidecar's address, before the first admin, the remote door answers 503",
            "4. The log holds one setup code, and the first admin is claimed with it once",
            "5. After the claim, the remote door asks for a session (401), and the claim is gone (404)",
            "6. From the runner, the remote door refuses (403) and the local door's port is closed",
            "7. The server killed, the host starts it again",
            "8. One installed file changed, the version is refused at its start"], checks)
        before = names.index(checks[0])
        self.assertEqual(["The key, in /dev/shm", "TagPup and the probe, in a network of their own shaped as compose's",
                          "TagPup's first start answers at its local door"], names[before - 3:before])
        self.assertEqual(checks, names[before:before + len(checks)])
        failed, last = self.smoke[-2:]
        self.assertEqual("failure()", failed["if"])
        self.assertEqual("always()", last["if"], "whatever came before")
        for removed in ('docker rm -f "$PROBE" "$TAGPUP"', 'docker network rm "$NET"', 'docker volume rm "$volume"',
                        'sudo rm -f "$KEY"'):
            self.assertIn(removed, last["run"])
        runs = "\n".join(step.get("run", "") for step in self.smoke)
        self.assertIn(security.FIRST_ADMIN, runs)
        self.assertIn("/api/server", runs)
        self.assertEqual(lifecycle.STATUS, "/api/server")
        said = self.step(checks[3])["env"]["SAID"]
        self.assertIn(said + " C0DE . ", accounts.setup_code_said("C0DE", "https://tagpup.example-tailnet.ts.net"))
        with open(os.path.join(ROOT, "tagpup", "deploy", "host.py"), encoding="utf-8") as handle:
            self.assertIn('"TagPup %s is refused at its start: %s"', handle.read())
        self.assertIn('grep -cF "TagPup $VERSION is refused at its start"', self.step(checks[7])["run"])


class WhatTheTestsWorkflowRuns(unittest.TestCase):
    """tests.yml runs every tier each night and a tier by hand, never on a push (owner, 2026-12-30: a stage end runs its
    tests here, a feature's last the whole suite), and no release follows a run of it (owner, 2026-12-31)."""

    @classmethod
    def setUpClass(cls):
        cls.tests = workflow("tests.yml")
        cls.steps = cls.tests["jobs"]["suite"]["steps"]

    def test_it_runs_nightly_and_by_hand_only(self):
        self.assertEqual(["schedule", "workflow_dispatch"], sorted(self.tests["on"]),
                         "no push and no pull_request_target")
        tier = self.tests["on"]["workflow_dispatch"]["inputs"]["tier"]
        self.assertEqual(("choice", ["all", "fast", "map", "linux"], "all"),
                         (tier["type"], tier["options"], tier["default"]), "GitHub refuses a tier not listed")

    def test_the_runs_name_says_its_tier(self):
        plan = [step for step in self.steps if step.get("id") == "plan"][0]
        expression = plan["env"]["TIER"]
        self.assertEqual("${{ inputs.tier || 'all' }}", expression, "the nightly run, with no inputs, is every tier")
        self.assertEqual("tests, tier " + expression, self.tests["run-name"], "the name is the tier the plan runs")
        args = dict(re.findall(r'^\s*(\w+)\) echo "args=(.*)" ;;$', plan["run"], re.M))
        self.assertEqual({"all": "", "fast": "--fast", "map": "map"}, args, "all is tools/run_tests.py with no tier")
        options = self.tests["on"]["workflow_dispatch"]["inputs"]["tier"]["options"]
        self.assertEqual(sorted(options), sorted(list(args) + ["linux"]),
                         "every tier but linux is the suite's; linux is the Linux job's alone")
        suite = [step for step in self.steps if step.get("name") == "The suite"][0]
        self.assertEqual(".venv/Scripts/python.exe -u tools/run_tests.py --jobs 4 ${{ steps.plan.outputs.args }}",
                         suite["run"], "the runner has 4 cores, and MAX_JOBS was measured on 16")

    def test_it_tests_its_own_commit(self):
        for job, body in self.tests["jobs"].items():
            checkout = [step for step in body["steps"] if step.get("uses", "").startswith("actions/checkout@")]
            self.assertEqual(1, len(checkout), job)
            self.assertNotIn("ref", checkout[0].get("with", {}),
                             "%s: the run's own github.sha: a branch named would be its tip when the checkout happens, "
                             "which a push between could move past the commit the run is named for" % job)

    def test_the_linux_tier_runs_only_the_files_that_skip_off_linux_each_night_and_by_hand(self):
        """Owner, Q8: "The Linux test job should only be for specic Linux only things, not common code." The stage end
        starts tier linux by hand on its merged trunk and waits on it (DECISIONS 2027-01-01); the nightly run, tier all,
        runs both jobs; tier linux runs the Linux job alone, and no other tier runs it. What it runs is a name, and the
        name is the skip: the files holding a Linux-only skip are exactly tests/test_on_linux_*.py, so none is left out
        of the job, no common file is in it (tests/test_the_test_map.py, which reads every file's text), and the
        Windows suite leaves exactly those out, counted."""
        jobs = self.tests["jobs"]
        self.assertEqual(["linux", "suite"], sorted(jobs))
        self.assertEqual("inputs.tier != 'linux'", jobs["suite"]["if"], "the nightly run has no tier: every tier")
        self.assertEqual("(inputs.tier || 'all') == 'all' || inputs.tier == 'linux'", jobs["linux"]["if"])
        self.assertEqual("ubuntu-latest", jobs["linux"]["runs-on"])
        ran = [step["run"] for step in jobs["linux"]["steps"] if "unittest" in step.get("run", "")]
        self.assertEqual(['.venv/bin/python -m unittest discover -s tests -t . -p "%s*.py"' % run_tests.LINUX_ONLY],
                         ran, "one run, of the Linux files alone; never tools/run_tests.py, which leaves them out")
        named = [name for name in run_tests.test_files() if name.startswith(run_tests.LINUX_ONLY)]
        self.assertTrue(named, "the stage merged its Linux files")
        here, left = run_tests.linux_only(["test_vocabulary"] + named, "win32")
        self.assertEqual((["test_vocabulary"], named), (here, left), "off Linux the suite leaves them out, counted")
        self.assertEqual((["test_vocabulary"] + named, []), run_tests.linux_only(["test_vocabulary"] + named, "linux"))


if __name__ == "__main__":
    unittest.main()
