"""I71: a feature's last stage end starts the release of main's tip once its whole run is green here, and GitHub makes a prerelease
of that commit (.github/workflows/release.yml, scripts/build_release.py; docs/plans/server-install-and-updates.md, U2).

A small repository of a test's own is released: the zip holds that commit's programs and locks and nothing else -- not
tests/, not docs/, not a file of the repository's top, not a file left untracked (the libraries' folder is never in git:
.gitignore) -- its release.json and SHA256SUMS agree with the files, and the version
names the commit as install_app.commit_of reads it. A commit whose zip lacks a program is refused by the zip's own
--check, and one missing a launcher by its file list, each leaving the output folder empty. Two builds of one commit are
the same bytes. The workflow itself cannot run before it is merged; its file is read as YAML: only a run started by hand
on main, of the commit it is given, releases, and only such a run is in the releasing group, every run value
reaches a script through env:, the write permissions are the publish job's alone, every action is pinned by its commit,
nothing is installed but by its SHA-256 (no package manager; the step's own literal, or the pin of
locks/ffmpeg.json, the commit's, for the ffmpeg build), nothing is taken from the tests run, and no step
marks a release latest. The attestation's bundle is put beside the assets it attests, by the name tagpup.deploy.release
spells, after the attest step and before the release is made (I83). The prune deletes only an old prerelease named as a
version, never the latest.
tests.yml runs nightly and by hand only (no push, no pull_request_target), on its own commit; its tier `linux` is an
Ubuntu job running only tests/test_on_linux_*.py, the files that hold a Linux-only skip, which tools/run_tests.py leaves
out off Linux, counted.
"""
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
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
from tagpup import config, deploy  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.deploy import release  # noqa: E402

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
        self.assertEqual(["build"], [self.release["jobs"]["publish"]["needs"]])
        # A run that will not release never takes the releasing group: it would cancel main's waiting release.
        self.assertEqual({"group": "${{ %s && 'release' || format('not-a-release-{0}', github.run_id) }}"
                                   % condition, "cancel-in-progress": False}, self.release["concurrency"],
                         "the group is `release` exactly when the build job's `if` holds, else the run's own")
        self.assertFalse([job for job, body in self.release["jobs"].items() if "concurrency" in body],
                         "the whole run, build and publish, is the one group's")
        checkout = [step for _job, step in self.steps if step.get("uses", "").startswith("actions/checkout@")]
        self.assertEqual(1, len(checkout))
        self.assertEqual("${{ github.sha }}", checkout[0]["with"]["ref"])
        self.assertIs(False, checkout[0]["with"]["persist-credentials"])
        self.assertTrue(any("merge-base --is-ancestor" in step.get("run", "") for _job, step in self.steps),
                        "the commit is refused unless main holds it")
        tested = [step for _job, step in self.steps if step.get("env", {}).get("TESTED")]
        self.assertEqual(1, len(tested))
        self.assertEqual({"HEAD_SHA": "${{ github.sha }}", "TESTED": "${{ inputs.commit }}"}, tested[0]["env"])
        self.assertEqual(['[ "$TESTED" = "$HEAD_SHA" ] || {',
                          '  echo "::error::main\'s tip is $HEAD_SHA, not $TESTED, the commit the suite was green on: '
                          'no release"; exit 1; }'], tested[0]["run"].splitlines()[:2],
                         "the built commit is refused, before anything else, unless it is the one the suite was green on")

    def test_only_the_publish_job_writes(self):
        self.assertEqual({}, self.release["permissions"])
        self.assertEqual({"contents": "read"}, self.release["jobs"]["build"]["permissions"])
        self.assertEqual({"contents": "write", "id-token": "write", "attestations": "write"},
                         self.release["jobs"]["publish"]["permissions"])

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
        publish = self.release["jobs"]["publish"]["steps"]

        def where(holds):
            found = [n for n, step in enumerate(publish) if holds(step)]
            self.assertEqual(1, len(found))
            return found[0]
        attest = where(lambda step: "attest-build-provenance" in step.get("uses", ""))
        bundle = where(lambda step: "bundle-path" in str(step.get("env", {})))
        create = where(lambda step: "gh release create" in step.get("run", ""))
        self.assertTrue(attest < bundle < create, "attested, the bundle put in dist/, then published")
        self.assertEqual("attest", publish[attest].get("id"))
        self.assertEqual({"BUNDLE": "${{ steps.attest.outputs.bundle-path }}"}, publish[bundle]["env"])
        self.assertEqual(['test -s "$BUNDLE"', 'cp "$BUNDLE" dist/%s' % release.BUNDLE],
                         publish[bundle]["run"].splitlines(), "an empty or missing bundle fails the run unpublished")
        self.assertIn("dist/*", publish[create]["run"])

    def test_the_published_bundle_verifies_the_zip_as_a_server_verifies_it_before_it_is_published(self):
        """I83 (scenario 16): the bundle the attest step wrote is proven, by the real gh with no token and a config of
        its own, to verify the zip as release.attested_by asks it, after it is put in dist/ and before `gh release
        create`: a bundle of another shape (an upgrade of the attest action) fails the run unpublished, never a release
        every server refuses."""
        publish = self.release["jobs"]["publish"]["steps"]
        names = [step.get("name") for step in publish]
        verify = names.index("The bundle verifies the zip as a server verifies it, with no token")
        self.assertTrue(names.index("The attestation's bundle, beside the assets") < verify
                        < [n for n, step in enumerate(publish) if "gh release create" in step.get("run", "")][0])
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
                 if job == "publish" and step.get("name") == "Delete prereleases older than 30 days"]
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
        self.assertEqual([("publish", "Publish as a prerelease, drafted first"),
                          ("publish", "Delete prereleases older than 30 days")], deletes,
                         "a release is deleted only by the prune, or as a draft an interrupted run left")
        publish = [step["run"] for _job, step in self.steps
                   if step.get("name") == "Publish as a prerelease, drafted first"][0].splitlines()
        at = [n for n, line in enumerate(publish) if "gh release delete" in line][0]
        self.assertIn('--json isDraft --jq .isDraft 2> /dev/null)" = "true" ]', publish[at - 1],
                      "the publish step deletes only a draft")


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
        of the job, no common file is in it, and the Windows suite leaves exactly those out, counted."""
        jobs = self.tests["jobs"]
        self.assertEqual(["linux", "suite"], sorted(jobs))
        self.assertEqual("inputs.tier != 'linux'", jobs["suite"]["if"], "the nightly run has no tier: every tier")
        self.assertEqual("(inputs.tier || 'all') == 'all' || inputs.tier == 'linux'", jobs["linux"]["if"])
        self.assertEqual("ubuntu-latest", jobs["linux"]["runs-on"])
        ran = [step["run"] for step in jobs["linux"]["steps"] if "unittest" in step.get("run", "")]
        self.assertEqual(['.venv/bin/python -m unittest discover -s tests -t . -p "%s*.py"' % run_tests.LINUX_ONLY],
                         ran, "one run, of the Linux files alone; never tools/run_tests.py, which leaves them out")
        skips = re.compile(r"@unittest\.skipUnless\((?:ON_LINUX|sys\.platform\.startswith\(\"linux\"\))")
        tests = os.path.join(ROOT, "tests")
        holding = []
        for name in sorted(os.listdir(tests)):
            if name.startswith("test_") and name.endswith(".py"):
                with open(os.path.join(tests, name), encoding="utf-8") as handle:
                    if skips.search(handle.read()):
                        holding.append(name[:-3])
        named = [name for name in run_tests.test_files() if name.startswith(run_tests.LINUX_ONLY)]
        self.assertTrue(named, "the stage merged its Linux files")
        self.assertEqual(named, holding, "a Linux-only skip is in a file the Linux job runs, and only there")
        here, left = run_tests.linux_only(["test_vocabulary"] + named, "win32")
        self.assertEqual((["test_vocabulary"], named), (here, left), "off Linux the suite leaves them out, counted")
        self.assertEqual((["test_vocabulary"] + named, []), run_tests.linux_only(["test_vocabulary"] + named, "linux"))


if __name__ == "__main__":
    unittest.main()
