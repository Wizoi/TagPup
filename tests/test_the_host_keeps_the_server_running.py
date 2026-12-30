"""I76: the host starts the version current.txt names and keeps it running, and rolls an update back that does not
start (tagpup.deploy.host; docs/plans/server-install-and-updates.md, U4).

Versions of a stand-in server -- a tagpup_web.py of a few lines answering /api/server as its folder's name, or ending at
once -- in an installed folder of the test's own home, on a free port, with the host's files as the installer copies
them. The machine restarted mid-update: the host starts what current.txt names, with only the variables it allows. A
new version that ends three times at start, or answers and then ends three times before it has run steady: the version
before is started again, the reason kept for Admin, when its own --check says it opens every library; refused, and the host stopped with the reason, when it says one does not or
says nothing of them (a version from before it could). The host ended and started again finds the server it started
and starts no second one; stopped, it ends that server. A version bringing another host is started by this one, and
its host -- the files that host says it is -- taken once it answers, the server left running; one whose host does not
run is served by this host, its host not taken. Run as the system account (a service given no account yet), it starts
nothing and stops, saying so. The service stopped while an index runs: the server is asked
to finish until it has, or until the stop's time is spent, then ended, and the stop says which.

I81: a server the host starts runs gh, uv and ffmpeg from the tools folder the installer recorded (tools.json) and none
from the PATH the host itself was started with, a stand-in there never run; a program gone from its folder is said
and never looked for on the host's PATH, and the installer run again reaches the next server the host starts; a host with no
record starts nothing and stops, saying why.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, ROOT)
import own_home  # noqa: E402
from free_port import free_port  # noqa: E402
from stand_in_programs import standin  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import deploy  # noqa: E402
from tagpup.core import processes, serving  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402

V1, V2 = "20261227-101100-aaaaaaaaaaaa", "20261227-101200-bbbbbbbbbbbb"
NEWER = deploy.LIBRARIES + "photo_index.db is newer"
#: The variables the stand-in says it was given.
SEEN = ("TAGPUP_UNDER_HOST", "TAGPUP_HOME", "TAGPUP_SERVERS", "TAGPUP_RESOURCES", "TAGPUP_GPU_LOCK", "TAGPUP_DOWNLOADS",
        "TAGPUP_RECYCLE_BIN", "TAGPUP_PUBLIC_HOST", "PATH", "PYTHONPATH", "UV_PYTHON_INSTALL_DIR",
        "UV_PYTHON_PREFERENCE", "UV_CACHE_DIR")
#: A program the stand-in server runs by name, as tagpup.deploy.release runs gh: what it printed, None when not found.
SAYS = "print(%r)\n"
STAND_IN = '''import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
import time
if "--check" in sys.argv:
    time.sleep({slow!r} and 0.5)
    print({libraries!r})
    sys.exit(0)
if "--stop" in sys.argv:
    sys.exit(0)
if {ends!r}:
    sys.exit(1)
time.sleep({slow!r} and 2)


def ran(name):   # by name, as tagpup.deploy.release runs gh: through the version's own tagpup.core.processes
    from tagpup.core import processes
    try:
        return processes.run([name], capture_output=True, text=True, timeout=60).stdout.strip()
    except FileNotFoundError:
        return None


RAN = {{name: ran(name) for name in {ran!r}}}
if {dies!r}:   # answers, then ends in its start-up work
    import threading
    threading.Timer(0.5, os._exit, (1,)).start()
ANSWER = json.dumps({{"version": os.path.basename(os.path.dirname(os.path.abspath(__file__))), "pid": os.getpid(),
                      "seen": {{name: os.environ.get(name) for name in {seen!r}}}, "ran": RAN}}).encode("utf-8")


class Answer(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(ANSWER)

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--tagpup-port") + 1])), Answer).serve_forever()
'''


OUR_IMPORTS = "from tagpup.core import dates, processes, serving\n"


class Enough(Exception):
    """What the test's sleep raises once what it waits for has happened: the host's loop is left there."""


class TheHost(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="host_")
        self.addCleanup(own_home.end_processes, self.home.root)
        self.installed = os.path.join(self.home.root, "app")
        self.port = free_port()
        self.said = []
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": "example-owner/tagpup", "channel": "prerelease", "variant": "cpu",
                       "doors": {"TAGPUP_PUBLIC_HOST": "tagpup.example.invalid"}}, handle)
        hosts.put_host(ROOT, self.installed, "build")   # as scripts/install_app.py --service puts it
        # Where the installer found the programs: each in a folder of its own, ffprobe beside ffmpeg.
        # The tools folder the installer put the programs in, each in its folder there (ffprobe beside ffmpeg).
        self.tools = self.programs(os.path.join(self.home.root, "recorded"), "recorded")
        hosts.put_tools(self.installed, self.tools)   # as scripts/install_app.py --service records it

    def programs(self, tools, says):
        """`tools`, holding each program in its folder, saying `says` and its name."""
        for name, folder in hosts.PROGRAMS:
            standin(os.path.join(tools, folder, name + ".exe"), SAYS % ("%s %s" % (says, name)))
        return tools

    def path_planted(self):
        """The host's own variables, with gh, uv and ffmpeg of someone else's first on PATH: never run."""
        planted = os.path.join(self.home.root, "planted")
        for name in ("gh", "uv", "ffmpeg"):
            standin(os.path.join(planted, name + ".exe"), SAYS % "planted")
        return dict(os.environ, PATH=planted + os.pathsep + os.environ["PATH"])

    def version(self, name, libraries=deploy.LIBRARIES_OPEN, ends=False, slow=False, dies=False, host=None, ran=()):
        code = os.path.join(self.installed, deploy.VERSIONS, name)
        for each in hosts.HOST_FILES:   # a release holds the host it was built with: this one
            os.makedirs(os.path.dirname(os.path.join(code, each)), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, each), os.path.join(code, each))
        with open(os.path.join(code, "tagpup_web.py"), "w", encoding="utf-8") as handle:
            handle.write(STAND_IN.format(libraries=libraries, ends=ends, slow=slow, dies=dies, seen=SEEN, ran=ran))
        if host is not None:   # another host: (what its host.py has instead of this one's imports, a module it adds
            imports, added = host[:2]   # and, False, that its HOST_FILES leaves the module out)
            listed = host[2] if len(host) > 2 else True
            path = os.path.join(code, "tagpup", "deploy", "host.py")
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn(OUR_IMPORTS, text)
            with open(path, "w", encoding="utf-8") as handle:
                text = text.replace(OUR_IMPORTS, imports)
                if listed:
                    text = text.replace('HOST_FILES = ("tagpup/__init__.py",',
                                        'HOST_FILES = (%r, "tagpup/__init__.py",' % added)
                handle.write(text)
            with open(os.path.join(code, added), "w", encoding="utf-8") as handle:
                handle.write("# A module a later host imports.\n")

    def updating(self, previous, new):
        """Mid-update, as the host keeps it: current.txt names `new`, the state `previous`."""
        serving.write_current(self.installed, new)
        os.makedirs(os.path.join(self.installed, hosts.HOST), exist_ok=True)
        with open(os.path.join(self.installed, hosts.HOST, hosts.STATE), "w", encoding="utf-8") as handle:
            json.dump({"previous": previous, "running": None}, handle)

    def host(self, until, clock=time.monotonic, environ=None):
        """A host whose waits are short and which is left (Enough) once `until()` holds."""
        deadline = time.monotonic() + 60

        def sleep(_seconds):
            if until():
                raise Enough
            self.assertLess(time.monotonic(), deadline, "the host never got there: %s" % self.said)
            time.sleep(0.05)
        return hosts.Host(self.installed, self.home.root, self.port, environ=environ,
                          python=lambda code: sys.executable, output=subprocess.DEVNULL, sleep=sleep, clock=clock,
                          say=self.said.append)

    def answers(self, version):
        status = serving.ask(self.port, timeout=2)
        return status if status is not None and status.get("version") == version else None

    def test_the_machine_restarted_mid_update_starts_what_current_txt_names(self):
        self.version(V1)
        self.version(V2)
        self.updating(V1, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V2)).run()
        seen = self.answers(V2)["seen"]
        self.assertEqual({"TAGPUP_UNDER_HOST": "1", "TAGPUP_HOME": self.home.root,
                          "TAGPUP_SERVERS": os.path.join(self.installed, "servers"),
                          "TAGPUP_RESOURCES": os.path.join(self.installed, "resources"), "TAGPUP_GPU_LOCK": None,
                          "TAGPUP_DOWNLOADS": None, "TAGPUP_RECYCLE_BIN": None,
                          "TAGPUP_PUBLIC_HOST": "tagpup.example.invalid", "PYTHONPATH": None,
                          "PATH": os.pathsep.join([self.tools, os.path.join(self.tools, "gh"),
                                                   os.path.join(self.tools, "ffmpeg"),
                                                   os.path.join(os.environ["SYSTEMROOT"], "System32")]),
                          "UV_PYTHON_INSTALL_DIR": os.path.join(self.tools, "python"),
                          "UV_PYTHON_PREFERENCE": hosts.UV_PYTHON_PREFERENCE,
                          "UV_CACHE_DIR": os.path.join(self.installed, "cache", "uv")}, seen,
                         "only the variables the host allows; a test's own-home ones never")
        state = hosts.Host(self.installed, self.home.root, self.port).state()
        self.assertEqual((V2, V1), (state["running"], state["previous"]), "V1 kept until V2 has run steady")

    def test_a_version_that_ends_three_times_at_start_is_rolled_back_with_the_reason_kept(self):
        self.version(V1)
        self.version(V2, ends=True)
        self.updating(V1, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1)).run()
        self.assertEqual(V1, serving.read_current(self.installed))
        tries = [line for line in self.said if line.startswith("TagPup %s did not start" % V2) and "before" not in line]
        self.assertEqual(hosts.START_TRIES, len(tries), self.said)
        state = hosts.Host(self.installed, self.home.root, self.port).state()
        self.assertEqual((V2, V1), (state["rolled_back"]["from"], state["rolled_back"]["to"]))
        self.assertIn("History refuses to undo", state["rolled_back"]["why"])
        self.assertEqual((V1, None), (state["running"], state["previous"]))

    def test_a_version_slow_to_start_under_load_is_waited_for_as_the_launcher_would(self):
        """A loaded machine: the --check takes 50 s and the server answers at 200 s (the host's clock runs a hundred
        times fast). The wait is serving.start_wait of the check, not START_WAIT, so nothing is ended or counted."""
        self.version(V1, slow=True)
        serving.write_current(self.installed, V1)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1) or any("did not start" in line for line in self.said),
                      clock=lambda: 100 * time.monotonic()).run()
        self.assertEqual([], [line for line in self.said if "did not start" in line])
        self.assertTrue(self.answers(V1))

    def test_a_version_that_answers_and_then_ends_in_its_start_up_is_rolled_back(self):
        self.version(V1)
        self.version(V2, dies=True)
        self.updating(V1, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1) or len([line for line in self.said if " ended with " in line])
                      > hosts.START_TRIES).run()
        self.assertEqual(V1, serving.read_current(self.installed), self.said)
        state = hosts.Host(self.installed, self.home.root, self.port).state()
        self.assertIn("after it answered", state["rolled_back"]["why"])

    def test_an_update_that_has_run_steady_is_no_longer_rolled_back_nor_an_earlier_rollback_said(self):
        self.version(V2)
        self.updating(V1, V2)
        hosts.Host(self.installed, self.home.root, self.port)._keep(rolled_back={"from": "x", "to": V1, "why": "..."})
        later = {"by": 0}

        def steady():
            if self.answers(V2):
                later["by"] += hosts.STEADY + 1
            return hosts.Host(self.installed, self.home.root, self.port).state().get("previous") is None
        with self.assertRaises(Enough):
            self.host(until=steady, clock=lambda: time.monotonic() + later["by"]).run()
        state = hosts.Host(self.installed, self.home.root, self.port).state()
        self.assertEqual((V2, None, None), (state["running"], state["previous"], state["rolled_back"]))

    def test_a_current_txt_that_cannot_be_read_for_a_moment_is_read_again(self):
        """An update's switch replacing it, or a scanner holding it, as the host reads: not "names no version"."""
        self.version(V1)
        serving.write_current(self.installed, V1)
        real, failed = serving.read_current, []

        def read_current(installed):
            if not failed:
                failed.append(True)
                return None
            return real(installed)
        with mock.patch.object(serving, "read_current", side_effect=read_current), self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1)).run()
        self.assertIsNone(hosts.Host(self.installed, self.home.root, self.port).state().get("stopped"))

    def test_a_rollback_is_refused_when_the_version_before_does_not_open_every_library(self):
        for case, libraries, why in (("it says one is newer", NEWER, "photo_index.db is newer"),
                                     ("it says nothing of them", "", hosts.NO_LIBRARY_LINE)):
            with self.subTest(case):
                self.setUp()
                self.version(V1, libraries=libraries)
                self.version(V2, ends=True)
                self.updating(V1, V2)
                self.assertEqual(0, self.host(until=lambda: False).run(), "stopped for the owner: not restarted")
                self.assertEqual(V2, serving.read_current(self.installed), "current.txt left as the update wrote it")
                state = hosts.Host(self.installed, self.home.root, self.port).state()
                self.assertIn(why, state["stopped"])
                self.assertEqual(V1, state["previous"], "a restart of the machine judges it again")
                self.assertFalse(serving.answering(self.port))

    def test_a_versions_own_check_says_whether_it_opens_every_library(self):
        """What the host rolls back on: tagpup_web.py --check's line, through schema.opens by its own numbers."""
        import tagpup_web
        from tagpup.store import schema
        schema.ensure(self.home.library("photo_index.db"))
        self.assertEqual(deploy.LIBRARIES_OPEN, tagpup_web.libraries_line(self.home.root))
        with mock.patch.object(schema, "LATEST", schema.READER_SINCE - 1):   # code from before the step it records
            self.assertEqual(deploy.LIBRARIES + "photo_index.db is " + schema.NEWER,
                             tagpup_web.libraries_line(self.home.root))

    def test_the_host_ended_and_started_again_finds_the_server_it_started(self):
        self.version(V1)
        serving.write_current(self.installed, V1)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1)).run()
        first = self.answers(V1)["pid"]
        again = self.host(until=lambda: True)   # its first look at the server it found
        with self.assertRaises(Enough):
            again.run()
        self.assertIsNone(again.server, "no second server started")
        self.assertEqual(first, self.answers(V1)["pid"])
        self.assertTrue(any("still running; watching it" in line for line in self.said), self.said)
        again.stop()   # the stand-in's --stop ends nothing: the host ends it
        wait_until(lambda: not serving.answering(self.port), what="the server ended")
        self.assertIsNone(again.state()["running"])

    def test_the_service_stopped_while_an_index_runs_asks_until_the_server_has_finished(self):
        """tagpup_web.py --stop, the host's stop: a drain refused at once while a job runs is asked again, and the
        server ended once drained; one still busy when the stop's time is spent is ended, saying so."""
        import io
        from contextlib import redirect_stdout
        import tagpup_web
        from tagpup import launcher
        found = {"pid": 1, "version": V1, "token": "t"}
        busy = {"drained": False, "waiting_for": ["indexing photo_index"]}
        for case, answers, drains, said in (("it finishes", [busy, busy, {"drained": True}], 3, "finished what it was"),
                                            ("it is still busy", lambda *_a, **_k: busy, None, "ended before it finished "
                                                                                    "(indexing photo_index)")):
            with self.subTest(case), redirect_stdout(io.StringIO()) as out, \
                    mock.patch.object(launcher, "record", return_value=found), \
                    mock.patch.object(launcher, "drain", side_effect=answers) as drain, \
                    mock.patch.object(launcher, "end", return_value=True) as end, \
                    mock.patch.object(launcher, "RETRY_STOP", 0.05), \
                    mock.patch.object(launcher, "STOP_DRAIN", 0.3 if drains is None else 60):
                self.assertEqual(0, tagpup_web.main(["--stop", "--tagpup-port", str(self.port)]))
                if drains is not None:
                    self.assertEqual(drains, drain.call_count, "asked again until drained")
                self.assertGreater(drain.call_count, 1, "a refusal is not the end of the asking")
                end.assert_called_once()
                self.assertIn(said, out.getvalue())
        silent = {"drained": False, "no_answer": "timed out"}
        with redirect_stdout(io.StringIO()) as out, mock.patch.object(launcher, "record", return_value=found), \
                mock.patch.object(launcher, "drain", return_value=silent), \
                mock.patch.object(launcher, "end", return_value=True), mock.patch.object(launcher, "STOP_DRAIN", 60):
            self.assertEqual(0, tagpup_web.main(["--stop", "--tagpup-port", str(self.port)]))
        self.assertIn("(it did not answer), after 0 s of asking", out.getvalue())

    def test_a_version_bringing_another_host_is_started_first_and_its_host_taken_once_it_answers(self):
        """Its host imports a module this one's list does not hold: the files it says it is are taken, beside this
        host's, and the service's start.py runs it."""
        self.version(V2, host=("from tagpup.core import dates, extra, processes, serving\n", "tagpup/core/extra.py"))
        serving.write_current(self.installed, V2)
        self.assertEqual(serving.HOST_CHANGED, self.host(until=lambda: False).run())
        self.assertTrue(self.answers(V2), "the server is left running for the new host")
        self.assertEqual(os.path.join(self.installed, hosts.HOST, V2), hosts.host_code(self.installed))
        done = processes.run([sys.executable, "-E", "-s", os.path.join(self.installed, hosts.HOST, hosts.START),
                              "--files"], cwd=os.path.join(self.installed, hosts.HOST), capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("tagpup/core/extra.py", done.stdout.split())
        again = self.host(until=lambda: True)
        with self.assertRaises(Enough):
            again.run()
        self.assertIsNone(again.server, "the next host watches the server it finds")

    def test_a_version_whose_host_does_not_run_is_served_by_this_host(self):
        self.version(V2, host=("import tagpup.core.nothing_such\n", "tagpup/core/extra.py"))
        serving.write_current(self.installed, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: any("was not taken" in line for line in self.said)).run()
        self.assertTrue(self.answers(V2))
        self.assertEqual(os.path.join(self.installed, hosts.HOST, "build"), hosts.host_code(self.installed))
        self.assertIn("nothing_such", hosts.Host(self.installed, self.home.root, self.port).state()["host_not_taken"])

    def test_a_host_that_imports_a_file_its_list_leaves_out_is_not_taken(self):
        """It runs from its release, which holds the whole package, and would not from the files copied."""
        self.version(V2, host=("from tagpup.core import dates, extra, processes, serving\n", "tagpup/core/extra.py",
                               False))
        serving.write_current(self.installed, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: any("was not taken" in line for line in self.said)).run()
        self.assertEqual(os.path.join(self.installed, hosts.HOST, "build"), hosts.host_code(self.installed))
        self.assertIn("extra", hosts.Host(self.installed, self.home.root, self.port).state()["host_not_taken"])

    def test_the_service_run_as_the_system_account_starts_nothing_and_says_so(self):
        self.version(V1)
        serving.write_current(self.installed, V1)
        self.assertTrue(hosts.account_sid().startswith("S-1-5-"), "whoami read")
        self.assertNotEqual(hosts.SYSTEM_SID, hosts.account_sid())
        with mock.patch.object(hosts, "account_sid", return_value=hosts.SYSTEM_SID):
            self.assertEqual(0, self.host(until=lambda: False).run(), "stopped for the owner: not restarted")
        self.assertIn("system account", hosts.Host(self.installed, self.home.root, self.port).state()["stopped"])
        self.assertFalse(serving.answering(self.port))

    def test_a_server_runs_the_programs_the_installer_recorded_and_none_on_the_hosts_path(self):
        """I81: under the service, gh (the update check's attestation), uv (a new lock's environment) and ffmpeg are
        found in the tools folder the installer recorded, never by the PATH the host was started with."""
        self.version(V1, ran=("gh", "uv", "ffmpeg"))
        serving.write_current(self.installed, V1)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1), environ=self.path_planted()).run()
        self.assertEqual({"gh": "recorded gh", "uv": "recorded uv", "ffmpeg": "recorded ffmpeg"},
                         self.answers(V1)["ran"])

    def test_the_installer_run_again_reaches_the_next_server_and_a_program_gone_is_said(self):
        """I81: gh uninstalled since the installer ran is said, and not looked for on the host's PATH; the installer
        run again (another tools folder) while the server runs, its hand-over ending it: the server the host starts
        next runs the gh it recorded."""
        self.version(V1, ran=("gh",))
        serving.write_current(self.installed, V1)
        gone = os.path.join(self.tools, "gh")
        os.remove(os.path.join(gone, "gh.exe"))
        moved = self.programs(os.path.join(self.home.root, "moved"), "moved")
        seen = []

        def until():
            status = self.answers(V1)
            if status is None:
                return False
            seen.append(status["ran"]["gh"])
            if len(seen) == 1:
                hosts.put_tools(self.installed, moved)
                processes.kill_tree(status["pid"])
            return status["ran"]["gh"] == "moved gh"
        with self.assertRaises(Enough):
            self.host(until=until, environ=self.path_planted()).run()
        self.assertIsNone(seen[0], "the gh on the host's PATH is never run")
        self.assertEqual("moved gh", seen[-1])
        self.assertIn("gh not found at %s: run the installer again (Install-TagPup.ps1)." % gone, self.said)

    def test_a_host_with_no_record_of_where_its_programs_are_starts_nothing_and_says_so(self):
        self.version(V1)
        serving.write_current(self.installed, V1)
        os.remove(os.path.join(self.installed, hosts.HOST, hosts.TOOLS))
        self.assertEqual(0, self.host(until=lambda: False).run(), "stopped for the owner: not restarted")
        stopped = hosts.Host(self.installed, self.home.root, self.port).state()["stopped"]
        for said in (os.path.join(self.installed, hosts.HOST, hosts.TOOLS), "it is not there",
                     "run the installer again (Install-TagPup.ps1)"):
            self.assertIn(said, stopped)
        self.assertFalse(serving.answering(self.port))

    def test_the_host_is_the_files_it_copies(self):
        """What the host imports is in HOST_FILES, or the standard library: a copy of them runs on the base Python."""
        modules = {name[:-3].replace("/", ".").replace(".__init__", ""): name for name in hosts.HOST_FILES}
        for name in hosts.HOST_FILES:
            with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                found = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                         ["%s.%s" % (node.module, a.name) for a in node.names] if isinstance(node, ast.ImportFrom)
                         else [])
                for each in found:
                    if each.split(".")[0] in sys.stdlib_module_names:
                        continue
                    self.assertTrue(each in modules or each.rsplit(".", 1)[0] in modules,
                                    "%s imports %s, which the host's copy does not hold" % (name, each))


if __name__ == "__main__":
    unittest.main()
