"""I70: a package is added to the runtime list, or the locks are made again: GitHub's runs install locks/cpu.txt and
then locks/test.txt over it, a server installs locks/cpu.txt's twin locks/cu121.txt, so a green run on GitHub is a run
of what a server holds. The lists and every lock agree: each name of a list pinned in its locks within the list's
bounds, nothing in a lock its list does not reach, the CPU and CUDA locks the same pins but torch's build, the test lock
holding every one of locks/cpu.txt's pins and hashes. Every third-party module tagpup/ imports is on the runtime list,
and nothing only
tests/, tools/ or scripts/ import is; what those three import is named on one of the two lists, not left to arrive as
another package's dependency (tools/lock_packages.py makes the locks)."""
import ast
import importlib.metadata
import os
import re
import sys
import unittest

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lock_packages  # noqa: E402

RUNTIME, TEST = "requirements.txt", "requirements-test.txt"
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]*\])?==(\S+)")
#: the folders whose modules are TagPup's own, imported by their bare name from a program's sys.path
OWN = ("", "scripts", "tools", "tests")

#: run by hand in a Python of its own, never by a test run or a server: what it imports is on neither list
#: (its own docstring; DECISIONS 2026-10-18, no second runtime in the project)
BY_HAND = os.path.join("scripts", "make_scrfd_torchscript.py")

def read(relative):
    with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
        return handle.read()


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
    def test_every_name_of_a_list_is_pinned_in_its_locks_within_the_lists_bounds(self):
        for lock, (source, _, _) in lock_packages.LOCKS.items():
            pins, _ = read_lock(lock)
            for name, requirement in listed(source).items():
                self.assertIn(name, pins, "%s is on %s but not in %s: run tools/lock_packages.py" % (name, source, lock))
                self.assertTrue(requirement.specifier.contains(pins[name][0], prereleases=True),
                                "%s pins %s %s, outside %s's %s" % (lock, name, pins[name][0], source, requirement))

    def test_nothing_is_in_a_lock_its_list_does_not_reach(self):
        for lock, (source, _, _) in lock_packages.LOCKS.items():
            pins, _ = read_lock(lock)
            sources = [source] + ([RUNTIME] if source == TEST else [])
            self.assertEqual([], sorted(set(pins) - brought_by(pins, sources)),
                             "in %s, brought in by nothing on %s: run tools/lock_packages.py" % (lock, source))

    def test_every_pin_carries_its_hashes_and_the_lock_names_its_torch_index(self):
        for lock, (_, index, _) in lock_packages.LOCKS.items():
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
        workflow = read(".github/workflows/tests.yml")
        strategy = " ".join(lock_packages.INDEX_STRATEGY)
        self.assertIn("uv pip sync --python $py --require-hashes %s locks/cpu.txt" % strategy, workflow)
        self.assertIn("uv pip install --python $py --require-hashes %s -r locks/test.txt" % strategy, workflow)
        self.assertNotIn("pip install", workflow.replace("uv pip install", ""), "a package not from a lock")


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
