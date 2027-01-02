"""I70: a package is added to the runtime list, or the locks are made again: GitHub's runs install locks/cpu.txt and
then locks/test.txt over it, a server installs locks/cpu.txt's twin locks/cu121.txt, so a green run on GitHub is a run
of what a server holds. The lists and every lock agree: each name of a list pinned in its locks within the list's
bounds, nothing in a lock its list does not reach, the CPU and CUDA locks the same pins but torch's build, the test lock
holding every one of locks/cpu.txt's pins and hashes. Every third-party module tagpup/ imports is on the runtime list,
and nothing only
tests/, tools/ or scripts/ import is; what those three import is named on one of the two lists, not left to arrive as
another package's dependency (tools/lock_packages.py makes the locks). A developer's setup.ps1 installs them the same
way: its dry run is held to GitHub's commands. A release carries every lock in locks/: each is one of these, and the
Linux locks hold the Windows locks' versions but torch's (past CVE-2025-32434, which Windows's CUDA index never
reaches) and no package only Windows needs.

I95: every reader of ffmpeg -- the server's installer, its tests' harness, tests.yml and release.yml -- takes the one
build locks/ffmpeg.json pins (a BtbN month-end autobuild, from the release that mirrors it), none another, and the pin
is renewed by its date; on Windows the pinned build does what TagPup asks of ffmpeg (its Linux half:
tests/test_on_linux_the_pinned_ffmpeg.py)."""
import ast
import calendar
import datetime
import importlib.metadata
import os
import re
import shutil
import sys
import tempfile
import unittest

import yaml
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
import lock_packages  # noqa: E402
from tagpup.core import processes  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tests"))
import server_installer  # noqa: E402
from server_installer import OWN_MODULES  # noqa: E402
from test_on_linux_the_pinned_ffmpeg import asked_of_the_pin, the_pin  # noqa: E402

RUNTIME, TEST = "requirements.txt", "requirements-test.txt"
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]*\])?==(\S+)")
#: the folders whose modules are TagPup's own, imported by their bare name from a program's sys.path
OWN = ("", "scripts", "tools", "tests")

#: run by hand in a Python of its own, never by a test run or a server: what it imports is on neither list
#: (its own docstring; DECISIONS 2026-10-18, no second runtime in the project)
BY_HAND = os.path.join("scripts", "make_scrfd_torchscript.py")

#: What reads ffmpeg's pin: the server's installer, its tests' harness and GitHub's two workflows.
INSTALLER, WORKFLOWS = "scripts/Install-TagPup.ps1", (".github/workflows/tests.yml", ".github/workflows/release.yml")
#: Another ffmpeg than the pin: gyan.dev's builds (the installer's and release.yml's before it), Chocolatey's.
OTHER_FFMPEG = re.compile(r"(?i)gyan|choco install ffmpeg|essentials_build")

def read(relative):
    with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
        return handle.read()


def job_script(workflow, job):
    """The scripts of `job`'s steps in the workflow's text `workflow`, one after another."""
    return "\n".join(step.get("run", "") for step in yaml.safe_load(workflow)["jobs"][job]["steps"])


def listed(relative):
    """A list's requirements by name, following its `-r` lines."""
    found = {}
    for line in read(relative).splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("-r "):
            found.update(listed(line[3:].strip()))
        elif line:
            requirement = Requirement(line)
            found[canonicalize_name(requirement.name)] = requirement
    return found


def own_only(relative):
    """The names a list adds to the lists it includes."""
    text = read(relative)
    included = {}
    for line in text.splitlines():
        if line.strip().startswith("-r "):
            included.update(listed(line.strip()[3:].strip()))
    return {name: r for name, r in listed(relative).items() if name not in included}


def read_lock(relative):
    """{name: (version, [hashes], {what brought it in})} and the lock's indexes, as uv writes them."""
    pins, indexes, current, in_via = {}, [], None, False
    for raw in read(relative).splitlines():
        line = raw.strip()
        if line.startswith(("--index-url ", "--extra-index-url ")):
            indexes.append(line.split()[1])
            continue
        match = PIN.match(raw)
        if match:
            current, in_via = canonicalize_name(match.group(1)), False
            pins[current] = (match.group(2), [], set())
        elif current and line.startswith("--hash="):
            pins[current][1].append(line[len("--hash="):].rstrip(" \\"))
        elif current and line.startswith("# via"):
            in_via = True
            if line[len("# via"):].strip():
                pins[current][2].add(line[len("# via"):].strip())
        elif current and in_via and line.startswith("#   "):
            pins[current][2].add(line[1:].strip())
    return pins, indexes


def brought_by(pins, sources):
    """The names reached from the lists `sources` through what brought each in."""
    reached = {name for name, (_, _, via) in pins.items() if any("-r " + s in via for s in sources)}
    while True:
        more = {name for name, (_, _, via) in pins.items() if name not in reached
                and any(canonicalize_name(v.split("[")[0]) in reached for v in via if not v.startswith("-"))}
        if not more:
            return reached
        reached |= more


def without_build(version):
    return version.split("+", 1)[0]


def third_party_imports(relatives):
    """The top-level modules the Python files under `relatives` import that are neither the standard library's nor
    TagPup's own."""
    own = {os.path.splitext(n)[0] for folder in OWN for n in os.listdir(os.path.join(ROOT, folder))
           if n.endswith(".py") or os.path.isdir(os.path.join(ROOT, folder, n))}
    found = set()
    for relative in relatives:
        for node in ast.walk(ast.parse(read(relative))):
            if isinstance(node, ast.Import):
                found |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                found.add(node.module.split(".")[0])
    return {m for m in found if m not in sys.stdlib_module_names and m not in own and m != "__future__"}


def python_files(*tops):
    for top in tops:
        if top.endswith(".py"):
            yield top
            continue
        for folder, _, names in os.walk(os.path.join(ROOT, top)):
            yield from (os.path.relpath(os.path.join(folder, n), ROOT) for n in names if n.endswith(".py"))


def distributions(modules):
    """module -> the canonical names of the installed distributions that hold it."""
    held = importlib.metadata.packages_distributions()
    return {m: {canonicalize_name(d) for d in held.get(m, ())} for m in modules}


class EachLockIsWhatItsListSays(unittest.TestCase):
    def test_every_lock_a_release_carries_is_one_the_tool_makes_and_every_one_it_makes_is_there(self):
        """scripts/build_release.py lists every file in locks/, so one the tool no longer makes would ship stale."""
        self.assertEqual(sorted(lock_packages.LOCKS),
                         sorted("locks/" + n for n in os.listdir(os.path.join(ROOT, "locks")) if n.endswith(".txt")))

    def test_every_name_of_a_list_is_pinned_in_its_locks_within_the_lists_bounds(self):
        for lock, (source, _, _, _) in lock_packages.LOCKS.items():
            pins, _ = read_lock(lock)
            for name, requirement in listed(source).items():
                self.assertIn(name, pins, "%s is on %s but not in %s: run tools/lock_packages.py" % (name, source, lock))
                self.assertTrue(requirement.specifier.contains(pins[name][0], prereleases=True),
                                "%s pins %s %s, outside %s's %s" % (lock, name, pins[name][0], source, requirement))

    def test_nothing_is_in_a_lock_its_list_does_not_reach(self):
        for lock, (source, _, _, _) in lock_packages.LOCKS.items():
            pins, _ = read_lock(lock)
            sources = [source] + ([RUNTIME] if source == TEST else [])
            self.assertEqual([], sorted(set(pins) - brought_by(pins, sources)),
                             "in %s, brought in by nothing on %s: run tools/lock_packages.py" % (lock, source))

    def test_every_pin_carries_its_hashes_and_the_lock_names_its_torch_index(self):
        for lock, (_, index, _, _) in lock_packages.LOCKS.items():
            pins, indexes = read_lock(lock)
            self.assertEqual([], [name for name, (_, hashes, _) in pins.items() if not hashes], lock)
            self.assertEqual(["https://pypi.org/simple", index], indexes, lock)


class GithubRunsWhatAServerRuns(unittest.TestCase):
    def test_the_cpu_and_cuda_locks_differ_only_in_torchs_build(self):
        cpu, _ = read_lock("locks/cpu.txt")
        cuda, _ = read_lock("locks/cu121.txt")
        self.assertEqual({n: without_build(v) for n, (v, _, _) in cpu.items()},
                         {n: without_build(v) for n, (v, _, _) in cuda.items()})
        builds = {n: (v.partition("+")[2], cuda[n][0].partition("+")[2]) for n, (v, _, _) in cpu.items() if v != cuda[n][0]}
        self.assertEqual({"torch": ("cpu", "cu121"), "torchvision": ("cpu", "cu121")}, builds)

    def test_the_test_lock_holds_every_pin_and_hash_of_the_cpu_lock(self):
        cpu, _ = read_lock("locks/cpu.txt")
        test, _ = read_lock("locks/test.txt")
        self.assertEqual({n: (v, sorted(h)) for n, (v, h, _) in cpu.items()},
                         {n: (test[n][0], sorted(test[n][1])) for n in cpu if n in test})

    def test_githubs_install_is_the_cpu_lock_then_the_test_lock_by_their_hashes(self):
        """The suite's on Windows, and the Linux job's from the Linux locks (tier linux), each the runtime lock then the
        test lock over it, by their hashes."""
        workflow = read(".github/workflows/tests.yml")
        strategy = " ".join(lock_packages.INDEX_STRATEGY)
        for job, (runtime, test) in (("suite", ("cpu", "test")), ("linux", ("linux-cpu", "linux-test"))):
            installs = [line.strip() for line in job_script(workflow, job).splitlines() if line.strip().startswith("uv pip ")]
            self.assertEqual(["uv pip sync --python $py --require-hashes %s locks/%s.txt" % (strategy, runtime),
                              "uv pip install --python $py --require-hashes %s -r locks/%s.txt" % (strategy, test)],
                             installs, job)
        self.assertNotIn("pip install", workflow.replace("uv pip install", ""), "a package not from a lock")

    def test_github_tests_and_releases_with_the_uv_a_servers_installer_puts(self):
        """The locks are made and synced by one uv: the one the server's installer pins (scripts/Install-TagPup.ps1)."""
        pinned = re.search(r"^\$UvVersion = '([0-9.]+)'$", read("scripts/Install-TagPup.ps1"), re.M).group(1)
        for workflow, jobs in ((".github/workflows/tests.yml", 2), (".github/workflows/release.yml", 1)):
            steps = re.findall(r"uses: astral-sh/setup-uv@\w+\n\s+with:\n(?:\s+[\w-]+: .*\n)*?\s+version: \"([^\"]+)\"",
                               read(workflow))
            self.assertEqual([pinned] * jobs, steps, "%s's setup-uv is the installer's uv" % workflow)


class ALinuxServerInstallsWhatAWindowsOneDoes(unittest.TestCase):
    def test_the_linux_locks_hold_the_windows_locks_versions_but_torchs_past_its_cve(self):
        """Every version a Windows lock shares, but the tool's APART_ON_LINUX: torch past 2.5.1 (CVE-2025-32434, a
        weights_only=True load running code; PyTorch's CUDA 12.1 index, a Windows server's, ends at 2.5.1), its
        torchvision and the sympy it drags, each at the version the tool names, torch and torchvision the CPU build."""
        apart = lock_packages.APART_ON_LINUX
        for linux, windows in (("locks/linux-cpu.txt", "locks/cpu.txt"), ("locks/linux-test.txt", "locks/test.txt")):
            here, _ = read_lock(linux)
            there, _ = read_lock(windows)
            shared = [n for n in here if n in there and n not in apart]
            self.assertEqual({n: there[n][0] for n in shared}, {n: here[n][0] for n in shared}, linux)
            self.assertEqual([], [n for n in apart if n not in here], linux)
            self.assertEqual([], [n for n, version in apart.items()
                                  if not Requirement(n + version).specifier.contains(here[n][0])], linux)
            torch, torchvision = Version(here["torch"][0]), Version(here["torchvision"][0])
            self.assertGreaterEqual(Version(torch.public), Version("2.6"), linux)
            self.assertEqual(("cpu", "cpu"), (torch.local, torchvision.local), linux)

    def test_the_linux_locks_hold_no_package_only_windows_needs(self):
        for lock in ("locks/linux-cpu.txt", "locks/linux-test.txt"):
            pins, _ = read_lock(lock)
            self.assertEqual([], sorted({"pywin32", "colorama"} & set(pins)), lock)

    def test_the_linux_test_lock_holds_every_pin_and_hash_of_the_linux_cpu_lock(self):
        cpu, _ = read_lock("locks/linux-cpu.txt")
        test, _ = read_lock("locks/linux-test.txt")
        self.assertEqual({n: (v, sorted(h)) for n, (v, h, _) in cpu.items()},
                         {n: (test[n][0], sorted(test[n][1])) for n in cpu if n in test})
        self.assertEqual([], sorted(set(cpu) - set(test)))

    def test_every_reader_of_ffmpeg_takes_the_one_month_end_build_the_pin_names(self):
        pin = the_pin()
        stamp = re.fullmatch(r"autobuild-(\d{4})-(\d{2})-(\d{2})-\d{2}-\d{2}", pin["tag"])
        year, month, day = (int(part) for part in stamp.groups())
        self.assertEqual(calendar.monthrange(year, month)[1], day, "a month-end autobuild, which BtbN keeps")
        self.assertEqual("ffmpeg-" + pin["tag"], pin["mirror"])
        for build, program in (("win64-gpl", "ffmpeg.exe"), ("linux64-gpl", "ffmpeg")):
            archive = pin[build]
            stem = re.fullmatch(r"(ffmpeg-%s-%s-[0-9.]+)\.(zip|tar\.xz)" % (re.escape(pin["version"]), build),
                                archive["asset"]).group(1)
            self.assertRegex(archive["sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual({"ffmpeg": "%s/bin/%s" % (stem, program),
                              "ffprobe": "%s/bin/%s" % (stem, program.replace("ffmpeg", "ffprobe"))},
                             {name: archive[name] for name in ("ffmpeg", "ffprobe")}, build)

        windows, script = pin["win64-gpl"], read(INSTALLER)
        literal = {name: re.search(r"^\$Ffmpeg%s = (.+)$" % name, script, re.M).group(1)
                   for name in ("Version", "Mirror", "Zip", "Sha256")}
        self.assertEqual({"Version": "'%s'" % pin["version"], "Mirror": "'%s'" % pin["mirror"],
                          "Zip": '"https://github.com/$Repo/releases/download/$FfmpegMirror/%s"' % windows["asset"],
                          "Sha256": "'%s'" % windows["sha256"]}, literal, "the installer's literals are the pin's")
        entries = {"ffmpeg.exe": windows["ffmpeg"], "ffprobe.exe": windows["ffprobe"]}
        self.assertEqual(entries, server_installer.FFMPEG_ENTRIES, "the installer's $FfmpegFiles, as its harness reads them")
        self.assertEqual(pin["version"], server_installer.FFMPEG_VERSION)

        # The build each job's machine runs: the Windows jobs' win64-gpl, tests.yml's Linux job's linux64-gpl.
        builds = {(WORKFLOWS[0], "suite"): "win64-gpl", (WORKFLOWS[0], "linux"): "linux64-gpl",
                  (WORKFLOWS[1], "build"): "win64-gpl"}
        for workflow in WORKFLOWS:
            self.assertEqual(sorted(job for w, job in builds if w == workflow),
                             sorted(job for job, body in yaml.safe_load(read(workflow))["jobs"].items()
                                    if any("ffmpeg" in step.get("name", "") for step in body["steps"])), workflow)
        for (workflow, job), build in builds.items():
            steps = [step for step in yaml.safe_load(read(workflow))["jobs"][job]["steps"]
                     if "ffmpeg" in step.get("name", "")]
            self.assertEqual(1, len(steps), (workflow, job))
            run, env = steps[0]["run"], steps[0].get("env", {})
            self.assertIn("json.load(open('locks/ffmpeg.json'))", run, workflow)
            self.assertIn("p['%s']" % build, run, (workflow, job))
            self.assertIn('"https://github.com/$REPO/releases/download/$mirror/$asset"', run, "%s: the mirror" % workflow)
            self.assertRegex(run, r'echo "\$sha256  \$(zip|archive)" \| sha256sum -c -', workflow)
            self.assertEqual("${{ github.repository }}", env.get("REPO"), workflow)
            self.assertNotRegex(run, r"[0-9a-f]{64}|\b\d+\.\d+(\.\d+)?\b", "%s: no version nor SHA-256 but the file's" % workflow)
            self.assertEqual({}, {name: value for name, value in env.items() if name.endswith("_SHA256")},
                             "%s: the file's pin alone, no copy of it" % workflow)

    def test_a_release_is_refused_a_pinned_build_that_was_not_asked_what_tagpup_asks(self):
        """A pin renewed with a build lacking something, every local run skipping the check: release.yml runs the
        command below on the build it has just put on the PATH, and anything but the pin doing all of it ends the step."""
        steps = yaml.safe_load(read(WORKFLOWS[1]))["jobs"]["build"]["steps"]
        asking = [i for i, step in enumerate(steps) if "asked_of_the_pin" in step.get("run", "")]
        put = [i for i, step in enumerate(steps) if "ffmpeg" in step.get("name", "") and "GITHUB_PATH" in step.get("run", "")]
        zipped = [i for i, step in enumerate(steps) if "build_release.py" in step.get("run", "")]
        self.assertEqual([1, 1, 1], [len(asking), len(put), len(zipped)])
        self.assertTrue(put[0] < asking[0] < zipped[0], "after the build is on the PATH, before the zip is written")
        command = re.fullmatch(r'\.venv/Scripts/python\.exe -c "([^"]+)"', steps[asking[0]]["run"].strip()).group(1)
        no_ffmpeg = dict(os.environ, PATH="", GITHUB_ACTIONS="true")
        done = processes.run([sys.executable, "-c", command], cwd=ROOT, env=no_ffmpeg, capture_output=True, text=True,
                             timeout=120)
        self.assertNotEqual(0, done.returncode, done.stdout)
        self.assertIn("not the pinned build", done.stderr)

    def test_a_renewal_mirrors_the_pin_as_a_prerelease(self):
        """A mirror release made with no --prerelease is the repository's latest: a server on the latest channel then
        finds no version, and an install stops. The renewal's own words carry the flag."""
        about = the_pin()["about"]
        self.assertRegex(about, r"gh release create <mirror> [^`]*--prerelease[^`]*`")

    def test_no_reader_of_ffmpeg_takes_another_build(self):
        for relative in (INSTALLER, "tests/server_installer.py") + WORKFLOWS:
            self.assertEqual([], OTHER_FFMPEG.findall(read(relative)), relative)

    def test_the_ffmpeg_pin_is_renewed_by_its_date(self):
        """Past its renew_by date the pin is taken again: a newer month-end autobuild's assets, each SHA-256 from its
        checksums.sha256 and GitHub's digest, mirrored as a prerelease (locks/ffmpeg.json's about)."""
        renew_by = datetime.date.fromisoformat(the_pin()["renew_by"])
        self.assertLessEqual(datetime.date.today(), renew_by, "locks/ffmpeg.json is past its renew_by date")

    @unittest.skipUnless(sys.platform == "win32", "the Windows server's ffmpeg: tests/test_on_linux_the_pinned_ffmpeg.py on Linux")
    def test_the_pinned_windows_build_does_what_tagpup_asks_of_ffmpeg(self):
        asked_of_the_pin(self)


@unittest.skipUnless(shutil.which("powershell"), "setup.ps1 needs Windows PowerShell")
class ADevelopersSetupInstallsWhatGithubInstalls(unittest.TestCase):
    """setup.ps1 and setup.bat, run in a folder of their own holding only them and the locks. PATH holds Windows and
    nothing else: no uv and no python, so a script that did not stop at -DryRun could install nothing."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name
        for name in ("setup.ps1", "setup.bat"):
            shutil.copy(os.path.join(ROOT, name), self.folder)
        shutil.copytree(os.path.join(ROOT, "locks"), os.path.join(self.folder, "locks"))
        system = os.path.join(os.environ["SystemRoot"], "System32")
        self.environment = dict(os.environ, PSModulePath=OWN_MODULES, PATH=os.pathsep.join(
            [system, os.path.join(system, "WindowsPowerShell", "v1.0")]))

    def run_here(self, *command):
        return processes.run(list(command), cwd=self.folder, env=self.environment, input="\n",
                             capture_output=True, text=True, timeout=120)

    def dry_run(self, variant):
        return self.run_here(shutil.which("powershell"), "-NoProfile", "-ExecutionPolicy", "Bypass",
                             "-File", "setup.ps1", "-Variant", variant, "-DryRun")

    def keep_a_venv_of(self, line):
        os.mkdir(os.path.join(self.folder, ".venv"))
        with open(os.path.join(self.folder, ".venv", "pyvenv.cfg"), "w", encoding="ascii") as handle:
            handle.write("home = C:\\Python\n%s\n" % line)

    def test_the_dry_run_prints_githubs_commands_for_each_variant_and_writes_nothing(self):
        workflow = read(".github/workflows/tests.yml")
        python = lock_packages.PLATFORM[lock_packages.PLATFORM.index("--python-version") + 1]
        self.assertIn('python-version: "%s"' % python, workflow)
        github = [line.strip().replace("$py", ".venv/Scripts/python.exe")
                  for line in job_script(workflow, "suite").splitlines() if line.strip().startswith("uv pip ")]
        self.assertEqual(2, len(github))
        sync, install = github
        before = sorted(os.listdir(self.folder))
        for variant in ("cpu", "cu121"):
            with self.subTest(variant=variant):
                result = self.dry_run(variant)
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                printed = [line for line in result.stdout.splitlines() if line.startswith("uv ")]
                self.assertEqual(3, len(printed), result.stdout)
                self.assertEqual("uv venv --python %s .venv" % python, printed[0])
                self.assertEqual(sync.replace("locks/cpu.txt", "locks/%s.txt" % variant), printed[1])
                if variant == "cpu":
                    self.assertEqual(install, printed[2])
                else:
                    start = install.replace("-r locks/test.txt", "--no-deps -r ")
                    self.assertTrue(printed[2].startswith(start), printed[2])
                    self.assertRegex(printed[2], r"tagpup-test-lock-\d+\.txt$")
                for command in printed[1:]:
                    self.assertIn(" ".join(lock_packages.INDEX_STRATEGY), command)
        self.assertEqual(before, sorted(os.listdir(self.folder)))

    def test_over_cuda_the_test_lock_leaves_every_package_the_cuda_lock_holds(self):
        test, _ = read_lock("locks/test.txt")
        # a third package with a build per variant: one only the test lock holds, added to the CUDA lock
        cuda, _ = read_lock("locks/cu121.txt")
        another = sorted(set(test) - set(cuda))[0]
        with open(os.path.join(self.folder, "locks", "cu121.txt"), "a", encoding="ascii") as handle:
            handle.write("%s==%s+cu121 \\\n    --hash=sha256:0\n" % (another, test[another][0]))
        result = self.dry_run("cu121")
        self.assertIn("Leaving %d pins of locks/test.txt to locks/cu121.txt." % (len(set(test) & set(cuda)) + 1),
                      result.stdout)

    def test_a_kept_venv_of_another_python_stops_it_saying_to_remove_it(self):
        self.keep_a_venv_of("version = 3.12.4")
        result = self.dry_run("cu121")
        self.assertEqual(1, result.returncode, result.stdout)
        self.assertIn("is Python 3.12.4", result.stdout)
        self.assertIn("Remove the .venv folder", result.stdout)
        self.assertNotIn("uv pip", result.stdout)

    def test_a_kept_venv_of_python_3_11_is_synced(self):
        self.keep_a_venv_of("version_info = 3.11.9")
        result = self.dry_run("cpu")
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertNotIn("uv venv", result.stdout)
        self.assertIn("uv pip sync", result.stdout)

    def test_setup_bat_passes_its_arguments_on_and_ends_as_setup_did(self):
        bat = os.path.join(self.folder, "setup.bat")
        result = self.run_here("cmd", "/c", bat, "-Variant", "cpu", "-DryRun")
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("locks/cpu.txt", result.stdout)
        self.assertNotIn("cu121", result.stdout)
        self.keep_a_venv_of("version = 3.12.4")
        result = self.run_here("cmd", "/c", bat, "-DryRun")
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)


class TheListsAreWhatTheCodeImports(unittest.TestCase):
    def test_every_third_party_module_tagpup_imports_is_on_the_runtime_list(self):
        runtime = set(listed(RUNTIME))
        held = distributions(third_party_imports(python_files("tagpup", "tagpup_cli.py", "tagpup_web.py")))
        self.assertEqual({}, {m: sorted(d) for m, d in held.items() if not d & runtime},
                         "imported by tagpup/ but not on requirements.txt (or not installed)")

    def test_every_third_party_module_the_tests_tools_and_scripts_import_is_on_a_list(self):
        named = set(listed(TEST))
        held = distributions(third_party_imports(
            f for f in python_files("tests", "tools", "scripts") if f != BY_HAND))
        self.assertEqual({}, {m: sorted(d) for m, d in held.items() if not d & named},
                         "imported by tests/, tools/ or scripts/ but on neither list (or not installed)")

    def test_nothing_only_the_tests_tools_or_scripts_import_is_on_the_runtime_list(self):
        product = set().union(*distributions(third_party_imports(
            python_files("tagpup", "tagpup_cli.py", "tagpup_web.py"))).values())
        elsewhere = set().union(*distributions(third_party_imports(python_files("tests", "tools", "scripts"))).values())
        self.assertEqual([], sorted((elsewhere - product) & set(listed(RUNTIME))),
                         "only tests/, tools/ or scripts/ import these: they belong on requirements-test.txt")
        self.assertEqual([], sorted(product & set(own_only(TEST))), "tagpup/ imports these: requirements.txt")


if __name__ == "__main__":
    unittest.main()
