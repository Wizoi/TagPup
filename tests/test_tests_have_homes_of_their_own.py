"""A test, a measurement's sandbox and a test's processes each live in a home of their own, and leave none behind.

No test uses the checkout's data/ folder or config.ini (docs/findings.md, #14): they are the folder and
settings of the app somebody is using. Tests made their libraries in data/ and wrote config.ini; their files
turned up in the library picker, a library left by a run on a later schema broke a run on an earlier one, and
the files that used the fixed names could not run at once. A test that needs a library, settings, logs or
anything beside them takes a home from tests/own_home.py. What counts as naming the checkout's is
tools/run_tests.py's SHARED, which also decides whether a file must run alone.

A measurement's sandbox is a home of its own as well (#796): its server wrote its records of where it answers
into the owner's %LOCALAPPDATA%\\TagPup\\servers and took the owner's turn on the graphics card. One helper
(tagpup.config.own_home_environment) says what a home is; no script spells it by hand, no spawn in scripts/
lacks it, no sandbox server runs the recurring jobs (#324), and a server started as the sandboxes start theirs,
under an owner's profile of the test's own, writes nothing in it.

A test run started any way has a home of its own or is refused (#5842): one file run by plain unittest in the owner's
checkout upgraded the live accounts file, and the running server refused it for 55 minutes.

A test that starts servers ends every process it started, and every one they started, however it ends
(own_home.end_processes, #727): a hand-over test once left four running for hours. The reaper that removes the
homes after the run outlives the test process on purpose and says nothing of it (#743).

Lifted: the three files this one took in (sandboxes, ended processes, the reaper) and their separate "the guard sees it"
tests, now asserted beside the scan they check. Each rule fails when its break is made in a scratch copy: a test file
naming config.ini; a sandbox server started without TAGPUP_NO_JOBS; a script spawn with env=dict(os.environ); a script
writing TAGPUP_HOME = sandbox; TAGPUP_SERVERS dropped from own_home_environment; end_processes killing nothing; the
reaper's handle left running (returncode not set).
"""
import ast
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from unittest import mock

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(WORKSPACE_DIR, "tests")
for folder in (WORKSPACE_DIR, os.path.join(WORKSPACE_DIR, "scripts"), os.path.join(WORKSPACE_DIR, "tools"), TESTS):
    sys.path.insert(0, folder)

import code_snapshot  # noqa: E402
import own_home  # noqa: E402
from waiting import wait_until  # noqa: E402
import run_tests  # noqa: E402
import sandbox  # noqa: E402
from free_port import free_port  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup import launcher  # noqa: E402
from tagpup.core import processes  # noqa: E402
from tagpup.store import accounts, db  # noqa: E402

Q = '"'   # so that the spellings below are not themselves what they describe

#: A sandbox's environment spelled by hand: its home alone, the user's folders left as they were.
BY_HAND = re.compile(r"""TAGPUP_HOME\s*=\s*(sandbox|home)\b|environ\[["']TAGPUP_HOME["']\]\s*=""")

#: Spawns in scripts/ that need no home of their own, and why: the reloader passes the environment of the
#: process it restarts on unchanged.
SPAWN_EXCEPTIONS = {"reloader.py": "restarts the process it runs in"}

#: A query of the machine, not a TagPup process: git, powershell, nvidia-smi (the card's use, sandbox.Sampler).
QUERIES = ("git", "powershell", "nvidia-smi")

#: Starts a process of its own from the same folder and exits, leaving it running: what a process handing over does.
STARTER = '''import os, sys
sys.path.insert(0, %r)
from tagpup.core import processes
here = os.path.dirname(os.path.abspath(__file__))
processes.start([sys.executable, os.path.join(here, "waits.py")], own_group=True)
''' % WORKSPACE_DIR

#: Starts the reaper as the first test home does, collects garbage, and ends as a test process does.
REAPER_PROGRAM = """
import gc, os, sys, tempfile
sys.path.insert(0, %r)
import own_home
own_home._reap_after_exit(tempfile.mkdtemp(prefix="tagpup_reaper_quiet_"))
gc.collect()
print("collected")
"""

#: What an editor's test adapter does: unittest.main from a script that is not in tests/ (the main program is no unittest).
RUNS_IT_BY_MAIN = "import unittest; unittest.main(module='tests.test_fictional_app', argv=['x'])"

#: A test file that builds the web app and makes no home: what upgraded the owner's accounts file (#5842).
BUILDS_THE_APP = """
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tagpup.runtime import Runtime
from tagpup.web import app


class BuildsTheApp(unittest.TestCase):
    def test_it_is_built(self):
        self.assertTrue(app.create_app(runtime=Runtime()))


if __name__ == "__main__":
    unittest.main()
"""

#: A test file that asks where the records of servers or of resources are (ASKS says which), with no home of its own.
ASKS_THE_RECORD_FOLDERS = """
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tagpup import launcher, resource_records


class AsksFolders(unittest.TestCase):
    def test_it_asks(self):
        {"servers": launcher, "resources": resource_records}[os.environ["ASKS"]].folder()


if __name__ == "__main__":
    unittest.main()
"""


def source(name):
    with open(os.path.join(TESTS, name), encoding="utf-8") as handle:
        return handle.read()


def scripts():
    """(name, source) of every program in scripts/."""
    folder = os.path.join(WORKSPACE_DIR, "scripts")
    for name in sorted(os.listdir(folder)):
        if name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                yield name, handle.read()


def _starts(tree):
    """Each call of processes.start / processes.run in `tree`."""
    return [node for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("start", "run")
            and getattr(node.func.value, "id", None) == "processes"]


def spawns_without_a_home(text):
    """Each processes.start / run in `text` whose env is not a call of `environment(...)` of a sandbox: [line]."""
    found = []
    for node in _starts(ast.parse(text)):
        command = node.args[0] if node.args else None
        while isinstance(command, ast.BinOp):   # ["git", ...] + list(args)
            command = command.left
        if (isinstance(command, ast.List) and command.elts and isinstance(command.elts[0], ast.Constant)
                and command.elts[0].value in QUERIES):
            continue
        env = [kw.value for kw in node.keywords if kw.arg == "env"]
        if not (env and isinstance(env[0], ast.Call) and getattr(env[0].func, "id", None) == "environment"):
            found.append(node.lineno)
        elif env[0].args and isinstance(env[0].args[0], ast.Call) and getattr(env[0].args[0].func, "attr", None) == "home":
            found.append(node.lineno)   # the owner's home is not a sandbox's (#817)
    return found


def servers_with_jobs(text):
    """Each processes.start in `text` of tagpup_web.py whose environment does not set TAGPUP_NO_JOBS: [line]. A
    server in a sandbox would snapshot the library copy a minute in (#324)."""
    found = []
    for node in _starts(ast.parse(text)):
        if node.func.attr != "start" or not node.args or "tagpup_web.py" not in ast.dump(node.args[0]):
            continue
        env = [kw.value for kw in node.keywords if kw.arg == "env"]
        if not (env and isinstance(env[0], ast.Call) and any(kw.arg == "TAGPUP_NO_JOBS" for kw in env[0].keywords)):
            found.append(node.lineno)
    return found


class NoTestNamesTheCheckoutsDataOrSettings(unittest.TestCase):
    def test_no_file_in_tests_does_so_the_runner_runs_none_of_them_alone(self):
        found = [name for name in sorted(os.listdir(TESTS))
                 if name.endswith(".py") and run_tests.SHARED.search(source(name))
                 and name[:-3] not in run_tests.READS_CODE_NOT_DATA]
        self.assertEqual([], found, "give these a home of their own (tests/own_home.py)")
        self.assertEqual([], [module for module in run_tests.test_files() if run_tests.uses_the_checkout(module)])

    def test_each_exemption_is_a_file_that_still_needs_it(self):
        for module in run_tests.READS_CODE_NOT_DATA:
            self.assertTrue(run_tests.SHARED.search(source(module + ".py")),
                            "%s no longer names config.ini; drop it from READS_CODE_NOT_DATA" % module)

    def test_what_counts_as_naming_them(self):
        for text in ("os.path.join(WORKSPACE_DIR, %sdata%s, %stest_x.db%s)" % (Q, Q, Q, Q),
                     "os.path.join(project_root, %sdata%s, %stest_x.db%s)" % (Q, Q, Q, Q),
                     "os.path.join(WORKSPACE_DIR, %sconfig.ini%s)" % (Q, Q),
                     "os.path.join(%sdata%s, %sphoto_index.db%s)" % (Q, Q, Q, Q),
                     "set_active_db_path(%sdata/regatta.db%s)" % (Q, Q),
                     "open(%sconfig.ini%s)" % (Q, Q)):
            self.assertTrue(run_tests.SHARED.search(text), text)
        for text in ("home.library(%stest_x.db%s)" % (Q, Q),
                     "os.path.join(self.home, %sdata%s, %sharbour.db%s)" % (Q, Q, Q, Q),
                     "config.config_path(self.home)",
                     "re.compile(r%sdata%s.get%s)" % (Q, chr(92), Q),
                     "the checkout's config.ini, in a sentence"):
            self.assertFalse(run_tests.SHARED.search(text), text)

    def test_a_home_is_tagpup_home_while_it_is_open_and_gone_after(self):
        before = os.environ.get("TAGPUP_HOME")
        home = own_home.OwnHome("tagpup_own_home_")
        try:
            self.assertEqual(os.path.normcase(tagpup_config.home()), os.path.normcase(home.root))
            self.assertEqual(os.path.normcase(tagpup_config.data_dir()), os.path.normcase(home.data))
            self.assertEqual(os.path.normcase(tagpup_config.library_path("harbour.db")),
                             os.path.normcase(home.library("harbour.db")))
        finally:
            home.close()
        self.assertEqual(before, os.environ.get("TAGPUP_HOME"))
        self.assertFalse(os.path.exists(home.root))

    def test_one_for_a_test_goes_when_the_test_does(self):
        test = unittest.TestCase()
        home = own_home.for_test(test)
        self.assertTrue(os.path.isdir(home.data))
        test.doCleanups()
        self.assertFalse(os.path.exists(home.root))

    def test_one_holding_a_git_repository_goes_too(self):
        # git writes its objects read-only, and on Windows a removal that ignores errors left each such home
        # behind: 119 installer_release_* folders in %TEMP%, each its repo/.git (#6095).
        test = unittest.TestCase()
        home = own_home.for_test(test)
        objects = os.path.join(home.root, "repo", ".git", "objects", "01")
        os.makedirs(objects)
        held = os.path.join(objects, "9d4e9b34a552518f466c84b3d3004ba0a33f98")
        with open(held, "wb") as handle:
            handle.write(b"x")
        os.chmod(held, stat.S_IREAD)
        test.doCleanups()
        self.assertFalse(os.path.exists(home.root))


class SomebodyRunsOneTestFileInTheOwnersCheckout(unittest.TestCase):
    """In a copy of the code whose own data/ holds an accounts file the running server's version made."""

    def setUp(self):
        home = own_home.for_test(self, prefix="checkout_")
        self.checkout = os.path.join(home.root, "checkout")
        code_snapshot.copy_code(self.checkout)
        os.makedirs(os.path.join(self.checkout, "tests"))
        for name in ("__init__.py", "own_home.py"):
            shutil.copy2(os.path.join(TESTS, name), os.path.join(self.checkout, "tests", name))
        with open(os.path.join(self.checkout, "tests", "test_fictional_app.py"), "w", encoding="utf-8") as handle:
            handle.write(BUILDS_THE_APP)
        self.data = os.path.join(self.checkout, "data")
        path = accounts.file_in(self.data)
        os.makedirs(os.path.dirname(path))
        older = accounts.SCHEMA_VERSION - 1

        def as_the_version_before(conn):
            for statements in [accounts._TABLES] + [accounts._UPGRADES[step] for step in range(2, older + 1)]:
                for statement in statements:
                    conn.execute(statement)
            conn.execute("PRAGMA user_version = %d" % older)
        db.write_with_connection(path, as_the_version_before)
        # The owner's shell: their doors named, no test's home given.
        given = own_home.environment(home.root)
        self.shell = {name: value for name, value in os.environ.items() if name not in given}
        self.shell.pop("TAGPUP_TEST_EXIFTOOL", None)
        self.shell.update(TAGPUP_REMOTE_HOSTS="photoserver.example-tailnet.ts.net",
                          LOCALAPPDATA=os.path.join(home.root, "owner_profile"))

    def held(self):
        """{path: bytes} of every file in the checkout's data/."""
        found = {}
        for folder, _folders, names in os.walk(self.data):
            for name in names:
                with open(os.path.join(folder, name), "rb") as handle:
                    found[os.path.join(folder, name)] = handle.read()
        return found

    def test_however_it_is_started_it_has_a_home_or_is_refused_and_the_owners_data_is_untouched(self):
        ways = {"by its module": (["-m", "unittest", "tests.test_fictional_app"], True),
                "by the documented discover": (["-m", "unittest", "discover", "-s", "tests", "-t", "."], True),
                "by a discover without -t": (["-m", "unittest", "discover", "-s", "tests"], False),
                "by unittest.main from a script outside tests/": (["-c", RUNS_IT_BY_MAIN], True),
                "as a program": ([os.path.join("tests", "test_fictional_app.py")], False)}
        before = self.held()
        self.assertIn(accounts.file_in(self.data), before)
        for inherited in ({}, {"TAGPUP_HOME": self.checkout}):   # an installed launcher's shell names the checkout
            for way, (words, has_a_home) in ways.items():
                with self.subTest(way, **inherited):
                    done = processes.run([sys.executable] + words, cwd=self.checkout, env={**self.shell, **inherited},
                                         capture_output=True, text=True, timeout=120)
                    self.assertEqual(before, self.held(), "it reached the owner's data")
                    self.assertIn("Ran 1 test", done.stderr)
                    self.assertEqual(has_a_home, done.returncode == 0, done.stderr)
                    self.assertEqual(not has_a_home, tagpup_config.NO_TEST_HOME in done.stderr, done.stderr)

    def test_a_file_run_as_a_program_with_no_home_is_refused_where_it_asks_for_the_record_folders(self):
        with open(os.path.join(self.checkout, "tests", "test_asks_folders.py"), "w", encoding="utf-8") as handle:
            handle.write(ASKS_THE_RECORD_FOLDERS)
        profile = self.shell["LOCALAPPDATA"]
        for variable in ("TAGPUP_SERVERS", "TAGPUP_RESOURCES"):
            self.shell.pop(variable, None)
        for asks in ("servers", "resources"):
            done = processes.run([sys.executable, os.path.join("tests", "test_asks_folders.py")], cwd=self.checkout,
                                 env={**self.shell, "ASKS": asks}, capture_output=True, text=True, timeout=120)
            self.assertNotEqual(0, done.returncode, done.stderr)
            self.assertIn(tagpup_config.NO_TEST_HOME, done.stderr, asks)
        self.assertFalse(os.path.exists(profile), "it read or made something under the owner's profile")

    def test_the_package_and_the_files_share_one_own_home_module_so_one_reaper_runs(self):
        code = "import tests, own_home, sys; print('tests.own_home' in sys.modules, own_home._reap_list)"
        done = processes.run([sys.executable, "-c", code], cwd=self.checkout, env=self.shell, capture_output=True,
                             text=True, timeout=120)
        self.assertEqual("False", done.stdout.split()[0], done.stdout + done.stderr)

    def test_the_mark_is_spelled_the_same_where_the_package_reads_it_and_where_the_product_does(self):
        self.assertIn('os.environ.get("%s")' % tagpup_config.TEST_HOME, source("__init__.py"))

    def test_the_runner_gives_each_file_its_own_home_and_nothing_of_the_shells(self):
        given = os.path.join(self.checkout, "given")
        with mock.patch.dict(os.environ, {**self.shell, "TAGPUP_HOME": self.checkout,
                                          "TAGPUP_SERVERS": self.checkout, "TAGPUP_RESOURCES": self.checkout}, clear=True):
            env = run_tests.file_env("test_fictional_app", given, {})
        self.assertEqual(own_home.environment(given), {name: env.get(name) for name in own_home.environment(given)})
        # ...and the home it gave is the one the file has: the tests package gives no second.
        said = processes.run([sys.executable, "-m", "unittest", "tests.test_says_its_home"], cwd=self.said_home(), env=env,
                             capture_output=True, text=True, timeout=120)
        self.assertIn("home=%s;" % os.path.normcase(given), said.stdout, said.stderr)

    def said_home(self):
        """The checkout, with a test file that says the home it has."""
        with open(os.path.join(self.checkout, "tests", "test_says_its_home.py"), "w", encoding="utf-8") as handle:
            handle.write("import os\nfrom tagpup import config\nprint('home=%s;' % os.path.normcase(config.home()))\n")
        return self.checkout


class NoSandboxIsMadeByHand(unittest.TestCase):
    def test_a_sandbox_server_runs_no_recurring_jobs(self):
        found = ["%s:%s" % (name, lines) for name, text in scripts() for lines in [servers_with_jobs(text)] if lines]
        self.assertEqual([], found, "pass environment(sandbox, TAGPUP_NO_JOBS='1')")
        start = "processes.start([sys.executable, os.path.join(s, 'tagpup_web.py')], env=%s)" + chr(10)
        self.assertEqual([1], servers_with_jobs(start % "environment(s)"))
        self.assertEqual([], servers_with_jobs(start % "environment(s, TAGPUP_NO_JOBS='1')"))
        self.assertEqual([], servers_with_jobs("processes.start(['git', 'status'])" + chr(10)))

    def test_every_spawn_in_scripts_runs_in_a_home_of_its_own(self):
        found = ["%s:%s" % (name, lines) for name, text in scripts() for lines in [spawns_without_a_home(text)]
                 if lines and name not in SPAWN_EXCEPTIONS]
        self.assertEqual([], found, "pass env=sandbox.environment(home), or list the script in SPAWN_EXCEPTIONS with why")
        self.assertEqual([2], spawns_without_a_home("x = 1\nprocesses.start(cmd)\n"))
        self.assertEqual([1], spawns_without_a_home("processes.run(cmd, env=dict(os.environ))\n"))
        self.assertEqual([], spawns_without_a_home("processes.start(cmd, env=environment(sandbox))\n"))
        self.assertEqual([1], spawns_without_a_home("processes.start(cmd, env=environment(tagpup_config.home()))\n"))

    def test_every_script_takes_its_sandboxs_environment_from_the_helper(self):
        found = ["%s:%d" % (name, number) for name, text in scripts() if name != "install_app.py"   # its launchers name the owner's home
                 for number, line in enumerate(text.splitlines(), 1) if BY_HAND.search(line)]
        self.assertEqual([], found, "use sandbox.environment(sandbox) or sandbox.enter(sandbox)")

    def test_a_sandbox_that_loads_models_shares_the_owners_card_line(self):
        from tagpup.ml import gpu
        with mock.patch.dict(os.environ, {gpu.ENV: "elsewhere"}):
            self.assertNotIn(gpu.ENV, sandbox.environment(r"C:\x"))
            sandbox.enter(r"C:\x")
            self.assertNotIn(gpu.ENV, os.environ)
            for name in ("TAGPUP_SERVERS", "TAGPUP_HOME"):
                os.environ.pop(name, None)

    def test_a_tests_home_is_what_the_helper_says_and_it_moves_every_folder_of_the_users_own(self):
        home = own_home.for_test(self, prefix="sandbox_helper_")
        for name, value in tagpup_config.own_home_environment(home.root).items():
            self.assertEqual(value, os.environ.get(name), name)
        env = tagpup_config.own_home_environment(r"C:\x")
        from tagpup.core import sealing
        self.assertEqual({"TAGPUP_HOME", "TAGPUP_SERVERS", "TAGPUP_RESOURCES", "TAGPUP_GPU_LOCK", sealing.KEY_VARIABLE,
                          tagpup_config.UNDER_HOST, *tagpup_config.DOOR_VARIABLES}, set(env))
        self.assertEqual(os.path.normcase(r"C:\x"), os.path.normcase(os.path.dirname(os.path.dirname(
            env[sealing.KEY_VARIABLE]))), "a home of its own seals by its own key, never the desktop's")
        self.assertEqual({""}, {env[name] for name in tagpup_config.DOOR_VARIABLES}, "a home of its own named a door")
        from tagpup import deploy
        self.assertEqual((deploy.UNDER_HOST, "0"), (tagpup_config.UNDER_HOST, env[deploy.UNDER_HOST]),
                         "a sandbox started from the hosted server's environment staged into the real installed folder")
        for name in ("TAGPUP_SERVERS", "TAGPUP_RESOURCES", "TAGPUP_GPU_LOCK"):
            self.assertEqual(os.path.normcase(r"C:\x"), os.path.normcase(os.path.dirname(env[name])), name)

    @unittest.skipUnless(os.name == "nt", "the owner's folders are Windows'")
    def test_a_sandbox_server_writes_nothing_under_the_owners_folders(self):
        home = own_home.for_test(self, prefix="sandbox_server_")
        self.addCleanup(own_home.end_processes, home.root)
        owner = os.path.join(home.root, "owner_profile")
        os.makedirs(owner)
        # ffmpeg, a prerequisite of the server: the machine's, found before the profile is the test's (winget's
        # folder is under the real one), and handed over on PATH.
        tools = tagpup_config.locate_ffmpeg()
        if tools.problem:
            self.skipTest(tools.problem)
        # The owner's shell: their profile (here the test's), none of a home's folders set.
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": owner}):
            for name in tagpup_config.own_home_environment(home.root):
                os.environ.pop(name, None)
            # ...and their doors' names, saved in their user environment: a sandbox binds none of the owner's doors.
            os.environ.update(TAGPUP_REMOTE_HOSTS="photoserver.example-tailnet.ts.net",
                              TAGPUP_PUBLIC_HOST="photoserver.example-tailnet.ts.net")
            env = sandbox.environment(home.root, TAGPUP_NO_JOBS="1", TAGPUP_NO_MODEL_WEIGHTS="1",
                                      TAGPUP_WEB_NO_WARMUP="1", TAGPUP_WEB_RELOADED="1")
        env["PATH"] = os.path.dirname(tools.ffmpeg) + os.pathsep + env.get("PATH", "")
        port = free_port()
        log = open(os.path.join(home.root, "server.log"), "wb")
        self.addCleanup(log.close)
        server = processes.start([sys.executable, os.path.join(WORKSPACE_DIR, "tagpup_web.py"),
                                  "--tagpup-port", str(port)],
                                 env=env, cwd=home.root, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        self.addCleanup(lambda: server.poll() is None and processes.kill_tree(server.pid))
        def answers():
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/api/server" % port, timeout=5) as reply:
                    return json.loads(reply.read().decode("utf-8")) is not None
            except OSError:
                self.assertIsNone(server.poll(), "the server exited")
                return False
        wait_until(answers, 90, 0.2, "the server to answer")
        # Its records are the sandbox's (written once it serves, before it answers) ... and nothing is under the owner's profile.
        self.assertEqual(["%d.json" % port], os.listdir(os.path.join(home.root, "servers")))
        self.assertEqual([], [os.path.join(r, n) for r, _d, names in os.walk(owner) for n in names])
        self.assertEqual([], os.listdir(owner))


@unittest.skipUnless(os.name == "nt", "a process's command line is read from Windows")
class EndingWhatATestStarted(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="ended_")
        self.addCleanup(own_home.end_processes, self.home.root)

    def test_a_process_left_by_one_the_test_started_is_ended_too(self):
        for name, text in (("starts.py", STARTER), ("waits.py", "import time\ntime.sleep(600)\n")):
            with open(os.path.join(self.home.root, name), "w", encoding="utf-8") as handle:
                handle.write(text)
        first = processes.start([sys.executable, os.path.join(self.home.root, "starts.py")],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: first.poll() is None and processes.kill_tree(first.pid))
        self.assertEqual(0, first.wait(timeout=60))
        # What the test knows of has ended; what it left has not, and no record names it.
        wait_until(lambda: own_home._named_under(self.home.root), 30, 0.2, "the process it starts to run")
        self.assertTrue(own_home.end_processes(self.home.root))
        self.assertEqual([], own_home._named_under(self.home.root), "a process started from the home still runs")

    def test_a_server_named_only_by_its_record_is_ended(self):
        """A server run from the code's folder names no home on its command line."""
        script = ("import sys, time; sys.path.insert(0, %r); from tagpup import launcher; "
                  "launcher.say_where({'tagpup': 1}, None, 't'); time.sleep(600)" % WORKSPACE_DIR)
        server = processes.start([sys.executable, "-c", script], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: server.poll() is None and processes.kill_tree(server.pid))
        wait_until(lambda: self.assertIsNone(server.poll(), "it did not start") or launcher.record(1) is not None,
                   60, 0.1, "it to say where it answers")
        recorded = launcher.record(1)["pid"]
        self.assertTrue(own_home.ran_processes(self.home.root))
        own_home.end_processes(self.home.root)
        self.assertIsNotNone(server.wait(timeout=30))
        self.assertIsNone(processes.started(recorded))


class TheReaperIsHeld(unittest.TestCase):
    def test_collecting_garbage_while_it_runs_warns_of_nothing(self):
        done = processes.run([sys.executable, "-W", "default", "-c", REAPER_PROGRAM % TESTS],
                             capture_output=True, text=True, timeout=60, cwd=tempfile.gettempdir())
        self.assertIn("collected", done.stdout, done.stderr)
        self.assertNotIn("ResourceWarning", done.stderr)


if __name__ == "__main__":
    unittest.main()
