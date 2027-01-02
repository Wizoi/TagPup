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
run is served by this host, its host not taken. The service stopped while an index runs: the server is asked
to finish until it has, or until the stop's time is spent, then ended, and the stop says which.

I81: a server the host starts runs gh, uv and ffmpeg from the tools folder the XML names (--tools) and none from the
PATH the host itself was started with, nor from the tools.json an earlier install left, a stand-in there never run; a
program gone from its folder is said and never looked for on the host's PATH. Its TEMP, TMP and gh's config are
folders of the installed folder, made by the host.

I84: the host's bootstrap in the tools folder runs on an allow-list of its token: as the service's own account, or, in
a -NoService install, as an account's window not elevated; LocalSystem, LocalService, NetworkService, another
service's account and an elevated administrator are refused. The real start.py, as the installer puts it and run as
this test runs (an account that is not the service's), is refused having started no program and opened nothing in the
installed folder. Allowed, it runs the newer of its own host and the one a version brought, the real start.py running
that one. A version no newer than the tools folder's host brings none: start.py would not run it. On a domain
controller (owner, Q2: "A") it runs only as the gMSA the XML names, its SID exactly: a virtual account, a -NoService
tools folder, an account in a group that administers the domain, or one holding a privilege but
SeChangeNotifyPrivilege is refused, the sentence naming the group or right and its command. The token's facts it asks
of Windows (its user, groups and privileges) are what whoami says.

I85: the host installs the release the installer dropped in the tools folder (`<Tools>\\drop\\<tag>`), at a start with
nothing running. The first start installs it, by the drop's own install_app.py, isolated, on the host's Python, with
the servers' variables and never --local-build, and starts it; a newer drop dropped while the server was stopped is
installed and the version before kept to roll back to. Stopped mid-install, the install's tree is ended, current.txt
untouched, and the next start installs it; stopped or ended with an error once current.txt names it, it is installed,
the version before kept. An install that fails with no version stops the host with its last line kept; with one, that
is said and kept and that version started, and no longer kept once an update has overtaken that drop. With the real
install_app.py: a drop with one byte changed, with no attestation's bundle, or a zip of another release under the
drop's tag installs nothing, the reason kept; a whole one is installed and started. A drop under the installed folder
or the home, or named by a variable, is never taken; a machine.json naming another repository or channel than the
XML's stops the host before anything runs. A repair: the drop of the version current.txt names is installed again
when that version's folder is gone or its environment is not built, and left when it is whole (its --check run once a
start) or has a file changed (no install mends it: the stand-in installer refuses such a folder as release.take does).
A drop no newer than the version rolled back from, or older than the one current.txt names, is left, said; with
current.txt naming nothing, one older than a version in `versions` is never put back. A power cut mid-switch, then a
drop: the version that last came up is kept to roll back to.

I90: the owner's NAS restarts TagPup's container while an index runs. The host of a container gives its server an
allow-list alone: the container's language and time zone, PATH the tools folder's program folders and /usr/bin:/bin,
HOME and the model caches in the installed folder, the variable that says it is in a container; never a loader's
(LD_*) nor Python's (PYTHON*) variable but the two it sets (no bytecode, no user site). With the doors it is given, a request at the local door by the sidecar's name
is refused (security.refusal, the Host). A machine.json giving TAGPUP_ALLOWED_HOSTS stops it before anything starts,
said and kept, and it stays up idle until the container is stopped, when it ends 0. A restart after a file in the app
volume changed (L7b): the version is checked before it starts, against the zip kept beside it (gh, the tools folder's,
asked with the image's trust root) or the image's own drop; one with a file changed is refused in a sentence and the
version before it started, itself checked; one with a file added, or whose lock is not the image's ("needs a
newer image"), with no version before it, stops the host idle, nothing started; the bytecode a Python the host did not
start wrote beside a version's files (the CLI by `docker exec`) is removed before the check, said, and the version
started. After a rollback, an image of the release rolled back from installs it (nothing older than the image's release
starts); its drop failing over an older version stops the host, said, never "started". A version bringing another host
is served by the image's host, the volume's never run by start.py nor put there. The Linux side of it (the lock names,
SIGINT, the volumes' modes and filesystems, the server's own network, a link in a version) is
tests/test_on_linux_the_host_in_a_container.py's; the check itself, on a release's real zip, is
tests/test_a_release_is_installed_whole.py's.
"""
import ast
import builtins
import contextlib
import csv
import io
import json
import os
import py_compile
import runpy
import shutil
import subprocess
import sys
import time
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, ROOT)
import own_home  # noqa: E402
from free_port import free_port  # noqa: E402
from stand_in_programs import standin  # noqa: E402
from waiting import wait_until  # noqa: E402

from tagpup import config, deploy  # noqa: E402
from tagpup.core import processes, serving  # noqa: E402
from tagpup.deploy import account, attestation, environments, release  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402
from tagpup.store import schema  # noqa: E402
import not_elevated  # noqa: E402

V1, V2, V3 = "20261227-101100-aaaaaaaaaaaa", "20261227-101200-bbbbbbbbbbbb", "20261227-101300-dddddddddddd"
#: The cpu lock every version of the stand-in holds, whose environment an install builds (its ready mark).
LOCK = b"flask==3.0.0 --hash=sha256:22\n"
#: The name the sidecar reaches TagPup by (TAGPUP_REMOTE_HOSTS): fictional.
SIDECAR = "tagpup.example-tailnet.ts.net"
#: In the home: one line a version's --check, naming it.
CHECKED = "checked.txt"
BOOTSTRAP = "20261227-101000-cccccccccccc"
NEWER = deploy.LIBRARIES + "photo_index.db is newer"
#: The variables the stand-in says it was given.
SEEN = ("TAGPUP_UNDER_HOST", "TAGPUP_HOME", "TAGPUP_SERVERS", "TAGPUP_RESOURCES", "TAGPUP_GPU_LOCK",
        "TAGPUP_PUBLIC_HOST", "PATH", "PYTHONPATH", "UV_PYTHON_INSTALL_DIR",
        "UV_PYTHON_PREFERENCE", "UV_CACHE_DIR", "TEMP", "TMP", "GH_CONFIG_DIR")
#: The SID of the service's own account, NT SERVICE\TagPup, which the XML names.
SERVICE = "S-1-5-80-3199705602-2397356259-3658175422-271674979-2736414741"
#: An administrator's account of a machine, and the mark of a tools folder an install made with -NoService.
OWNER = not_elevated.OWNER
#: Their tokens' facts (account.WindowsFacts), neither elevated.
AS_SERVICE, AS_OWNER = not_elevated.FACTS._replace(user=SERVICE), not_elevated.FACTS
#: A domain's SID and its forest root's (Schema and Enterprise Admins are the root's), and the facts of a gMSA's token
#: on a domain controller as the service manager gives it: in Domain Computers, as a service, holding its one privilege.
DOMAIN, FOREST = "S-1-5-21-1444444444-1555555555-1666666666-", "S-1-5-21-1777777777-1888888888-1999999999-"
GMSA = account.WindowsFacts(DOMAIN + "1105", False, (
    (DOMAIN + "515", "Domain Computers"), ("S-1-5-6", "SERVICE"), ("S-1-5-11", "Authenticated Users"),
    ("S-1-5-5-0-412345", None)), ("SeChangeNotifyPrivilege",), True)
#: The repository machine.json names and the XML's --repo.
REPO = "example-owner/tagpup"
#: A program the stand-in server runs by name, as tagpup.deploy.release runs gh: what it printed, None when not found.
SAYS = "print(%r)\n"
STAND_IN = '''import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
import time
if "--check" in sys.argv:
    with open({checked!r}, "a", encoding="utf-8") as handle:   # in the home: its working folder
        handle.write(os.path.basename(os.path.dirname(os.path.abspath(__file__))) + "\\n")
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
#: A drop's install_app.py, a stand-in: it says how it was run, then does what the home's install-does.txt says --
#: "install" (the version prepared for it, then current.txt), "fail" (a last line, exit 1), "hang" (as an environment's
#: build: a child of its own, both waiting), or, once current.txt names it, "late" (exit 1) or "settle" (waiting). As
#: release.take, a version folder there that is not the prepared one is refused; as the environment's build, the
#: environment of its lock is made ready when it is not.
FAKE_INSTALL = '''import filecmp, json, os, shutil, sys, time
sys.path.insert(0, {root!r})
from tagpup import deploy
from tagpup.core import processes
args = sys.argv[1:]
home, installed, tag = (args[args.index(flag) + 1] for flag in ("--home", "--to", "--tag"))
with open(os.path.join(home, "install-ran.json"), "w", encoding="utf-8") as handle:
    json.dump({{"argv": sys.argv, "isolated": sys.flags.isolated, "utf8": sys.flags.utf8_mode,
               "path": os.environ.get("PATH"),
               "under_host": os.environ.get("TAGPUP_UNDER_HOST")}}, handle)
with open(os.path.join(home, "install-does.txt"), encoding="utf-8") as handle:
    does = handle.read().strip()
if does == "hang":
    child = processes.start([sys.executable, "-c", "import time; time.sleep(600)"])
    with open(os.path.join(home, "install-building.json"), "w", encoding="utf-8") as handle:
        json.dump([os.getpid(), child.pid], handle)
    time.sleep(600)
if does == "fail":
    print("building the environment")
    print("Nothing was installed: the disk of the environments is full.")
    sys.exit(1)
prepared, folder = os.path.join(home, "prepared", tag), os.path.join(installed, "versions", tag)
if not os.path.isdir(folder):
    shutil.copytree(prepared, folder)
elif filecmp.cmpfiles(prepared, folder, ["tagpup_web.py"], shallow=False)[0] != ["tagpup_web.py"]:
    print("Nothing was installed: versions/%s is there but is not this zip's unpack." % tag)
    sys.exit(1)
with open(os.path.join(folder, "locks", "cpu.txt"), "rb") as handle:
    built = deploy.folder_of(os.path.join(installed, "envs"), handle.read())
if not deploy.ready(built):
    os.makedirs(built, exist_ok=True)
    with open(os.path.join(built, deploy.READY), "w", encoding="ascii") as handle:
        handle.write(os.path.basename(built))
with open(os.path.join(installed, "current.txt"), "w", encoding="utf-8") as handle:
    handle.write(tag)
if does == "late":
    sys.exit(1)
if does == "settle":
    time.sleep(600)
print("Installed %s." % tag)
'''


class Enough(Exception):
    """What the test's sleep raises once what it waits for has happened: the host's loop is left there."""


class TheHost(unittest.TestCase):
    def setUp(self):
        self.home = own_home.for_test(self, prefix="host_")
        self.addCleanup(own_home.end_processes, self.home.root)
        # Every server the host starts inherits this environment (or one made from it): it runs no recurring job.
        no_jobs = mock.patch.dict(os.environ, {"TAGPUP_NO_JOBS": "1"})
        no_jobs.start()
        self.addCleanup(no_jobs.stop)
        self.installed = os.path.join(self.home.root, "app")
        self.port = free_port()
        self.said = []
        self.prepared = os.path.join(self.home.root, "prepared")
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": REPO, "channel": "prerelease", "variant": "cpu",
                       "doors": {"TAGPUP_PUBLIC_HOST": "tagpup.example.invalid"}}, handle)
        # The tools folder the XML names, each program in its folder there (ffprobe beside ffmpeg), and the host the
        # service starts, as scripts/install_app.py --service puts it from an older release.
        self.tools = self.programs(os.path.join(self.home.root, "recorded"), "recorded")
        hosts.put_bootstrap(ROOT, self.tools, BOOTSTRAP)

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

    def version(self, name, libraries=deploy.LIBRARIES_OPEN, ends=False, slow=False, dies=False, host=None, ran=(),
                root=None):
        """Version `name` of the stand-in server in the installed folder's versions, or in `root`."""
        code = os.path.join(root or os.path.join(self.installed, deploy.VERSIONS), name)
        for each in hosts.HOST_FILES:   # a release holds the host it was built with: this one
            os.makedirs(os.path.dirname(os.path.join(code, each)), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, each), os.path.join(code, each))
        with open(os.path.join(code, "tagpup_web.py"), "w", encoding="utf-8") as handle:
            handle.write(STAND_IN.format(libraries=libraries, ends=ends, slow=slow, dies=dies, seen=SEEN, ran=ran,
                                         checked=CHECKED))
        os.makedirs(os.path.join(code, deploy.LOCKS), exist_ok=True)
        with open(os.path.join(code, deploy.LOCKS, "cpu.txt"), "wb") as handle:
            handle.write(LOCK)
        if root is None:   # installed: its environment built
            os.makedirs(self.environment(), exist_ok=True)
            with open(os.path.join(self.environment(), deploy.READY), "w", encoding="ascii") as handle:
                handle.write(os.path.basename(self.environment()))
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

    def environment(self):
        """The folder of the environment of LOCK in the installed folder."""
        return deploy.folder_of(os.path.join(self.installed, deploy.ENVS), LOCK)

    def checks(self):
        """The versions whose --check ran, in order."""
        try:
            with open(os.path.join(self.home.root, CHECKED), encoding="utf-8") as handle:
                return handle.read().split()
        except FileNotFoundError:
            return []

    def updating(self, previous, new):
        """Mid-update, as the host keeps it: current.txt names `new`, the state `previous`."""
        serving.write_current(self.installed, new)
        os.makedirs(os.path.join(self.installed, hosts.HOST), exist_ok=True)
        with open(os.path.join(self.installed, hosts.HOST, hosts.STATE), "w", encoding="utf-8") as handle:
            json.dump({"previous": previous, "running": None}, handle)

    def host(self, until, clock=time.monotonic, environ=None, stop=None, repo=REPO, channel="prerelease",
             container=False, image=None):
        """A host whose waits are short and which is left (Enough) once `until()` holds, or stopped as the service stops
        it (Ctrl+C) once `stop()` does; `container`, a container's host, holding `image`."""
        deadline = time.monotonic() + 60

        def sleep(_seconds):
            if stop is not None and stop():
                raise KeyboardInterrupt
            if until():
                raise Enough
            self.assertLess(time.monotonic(), deadline, "the host never got there: %s" % self.said)
            time.sleep(0.05)
        return hosts.Host(self.installed, self.home.root, self.port, tools=self.tools, environ=environ,
                          python=lambda code: sys.executable, output=subprocess.DEVNULL, sleep=sleep, clock=clock,
                          say=self.said.append, repo=repo, channel=channel, container=container, image=image)

    def image(self, lock=LOCK):
        """What a container's image holds, made in the home: its trust root, the file naming the repository and signer,
        its environment's lock; and the release it bakes in the tools folder's drop, older than every version here."""
        folder = os.path.join(self.home.root, "image")
        os.makedirs(folder, exist_ok=True)
        image = attestation.Image(os.path.join(folder, "trusted_root.jsonl"), os.path.join(folder, "signer.json"),
                                  sys.executable, os.path.join(folder, "lock.txt"))
        for path, data in ((image.trust_root, b"{}\n"), (image.lock, lock), (image.signer, json.dumps(
                {"repo": REPO, "signer": REPO + "/" + attestation.SIGNER_WORKFLOW}).encode("utf-8"))):
            with open(path, "wb") as handle:
                handle.write(data)
        os.makedirs(os.path.join(self.tools, deploy.DROP, BOOTSTRAP), exist_ok=True)
        return image

    def released(self, name):
        """Version `name` as its release's unpack: its VERSION.txt, the zip of its files kept beside it, as the install
        keeps it, with its bundle."""
        code = os.path.join(self.installed, deploy.VERSIONS, name)
        with open(os.path.join(code, attestation.VERSION_FILE), "w", encoding="utf-8") as handle:
            handle.write(name + "\n")
        kept = attestation.kept_zip(self.installed, name)
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        with zipfile.ZipFile(kept, "w", zipfile.ZIP_DEFLATED) as archive:
            for top, _dirs, files in os.walk(code):
                for each in files:
                    archive.write(os.path.join(top, each), os.path.relpath(os.path.join(top, each), code))
        with open(attestation.bundle_of(kept), "w", encoding="utf-8") as handle:
            handle.write("{}\n")

    def baked(self, tag, does="install"):
        """The release `tag` a container's image bakes in its drop: dropped (`drop`), its zip beside the drop's code,
        of the version the install puts in `versions`, with its VERSION.txt."""
        folder = self.drop(tag, does=does)
        prepared = os.path.join(self.prepared, tag)
        with open(os.path.join(prepared, attestation.VERSION_FILE), "w", encoding="utf-8") as handle:
            handle.write(tag + "\n")
        with zipfile.ZipFile(os.path.join(folder, deploy.ZIP % tag), "w", zipfile.ZIP_DEFLATED) as archive:
            for top, _dirs, files in os.walk(prepared):
                for each in files:
                    archive.write(os.path.join(top, each), os.path.relpath(os.path.join(top, each), prepared))
        return folder

    def doors(self, **doors):
        """machine.json giving `doors`, and the machine it is."""
        with open(os.path.join(self.home.root, deploy.MACHINE_FILE), "w", encoding="utf-8") as handle:
            json.dump({"repo": REPO, "channel": "prerelease", "variant": "cpu", "doors": doors}, handle)
        return deploy.machine(self.home.root)

    def arguments(self):
        """The host's arguments as the XML gives them."""
        return ["--installed", self.installed, "--home", self.home.root, "--port", str(self.port), "--tools",
                self.tools, "--service-sid", SERVICE, "--repo", REPO, "--channel", "prerelease"]

    def drop(self, tag, does="install", where=None):
        """The release `tag` dropped as the installer drops it (`where`: another folder than the tools folder's drop),
        its install_app.py the stand-in, doing `does`, the version it installs prepared: its folder."""
        folder = os.path.join(where or os.path.join(self.tools, deploy.DROP), tag)
        scripts = os.path.join(folder, deploy.DROP_CODE, "scripts")
        os.makedirs(scripts)
        with open(os.path.join(scripts, "install_app.py"), "w", encoding="utf-8") as handle:
            handle.write(FAKE_INSTALL.format(root=ROOT))
        self.does(does)
        if not os.path.isdir(os.path.join(self.prepared, tag)):
            self.version(tag, root=self.prepared)
        return folder

    def does(self, what):
        with open(os.path.join(self.home.root, "install-does.txt"), "w", encoding="utf-8") as handle:
            handle.write(what)

    def ran(self):
        """How the drop's install_app.py was run, or None when it was not."""
        try:
            with open(os.path.join(self.home.root, "install-ran.json"), encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            return None

    def state(self):
        return hosts.Host(self.installed, self.home.root, self.port).state()

    def served(self, version):
        """A host run until `version` answers, then stopped as the service stops it."""
        host = self.host(until=lambda: self.answers(version))
        with self.assertRaises(Enough):
            host.run()
        host.stop()
        wait_until(lambda: not serving.answering(self.port), what="the server ended")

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
                          "TAGPUP_PUBLIC_HOST": "tagpup.example.invalid", "PYTHONPATH": None,
                          "PATH": os.pathsep.join([self.tools, os.path.join(self.tools, "gh"),
                                                   os.path.join(self.tools, "ffmpeg"),
                                                   os.path.join(os.environ["SYSTEMROOT"], "System32")]),
                          "UV_PYTHON_INSTALL_DIR": os.path.join(self.tools, "python"),
                          "UV_PYTHON_PREFERENCE": hosts.UV_PYTHON_PREFERENCE,
                          "UV_CACHE_DIR": os.path.join(self.installed, "cache", "uv"),
                          "TEMP": os.path.join(self.installed, "temp"), "TMP": os.path.join(self.installed, "temp"),
                          "GH_CONFIG_DIR": os.path.join(self.installed, "config", "gh")}, seen,
                         "only the variables the host allows; a test's own-home ones never")
        for folder in (seen["TEMP"], seen["GH_CONFIG_DIR"]):
            self.assertTrue(os.path.isdir(folder), "the service account's own, never a temporary profile's")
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
                self.assertTrue(state["stopped"].endswith("Install a version that starts."), "off a container")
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
        taken = os.path.join(self.installed, hosts.HOST, V2)
        self.assertEqual((V2, taken), hosts.host_in(os.path.join(self.installed, hosts.HOST)))
        self.assertEqual(taken, hosts.bootstrap(os.path.join(self.tools, hosts.HOST), self.arguments(),
                                                facts=AS_SERVICE), "the service's start.py runs the newer host")
        self.assertIn("tagpup/core/extra.py", hosts.host_files(taken)[1])
        again = self.host(until=lambda: True)
        with self.assertRaises(Enough):
            again.run()
        self.assertIsNone(again.server, "the next host watches the server it finds")

    def test_a_version_rolled_back_to_below_the_tools_folders_host_brings_no_host(self):
        """The installer run with a newer release, whose host the tools folder holds, and the older version before it
        served again: start.py would run the tools folder's host whatever app\\host named, so nothing is taken and the
        host is not restarted."""
        hosts.put_bootstrap(ROOT, self.tools, "20261228-101000-dddddddddddd")
        self.version(V1, host=("from tagpup.core import dates, extra, processes, serving\n", "tagpup/core/extra.py"))
        serving.write_current(self.installed, V1)
        looks = []
        with self.assertRaises(Enough):   # its second look at the server: past the answer, where a host is taken
            self.host(until=lambda: self.answers(V1) and (looks.append(1) or len(looks) > 2)).run()
        self.assertEqual((None, None), hosts.host_in(os.path.join(self.installed, hosts.HOST)), "none taken")

    def test_a_version_whose_host_does_not_run_is_served_by_this_host(self):
        self.version(V2, host=("import tagpup.core.nothing_such\n", "tagpup/core/extra.py"))
        serving.write_current(self.installed, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: any("was not taken" in line for line in self.said)).run()
        self.assertTrue(self.answers(V2))
        self.assertEqual((None, None), hosts.host_in(os.path.join(self.installed, hosts.HOST)), "none taken")
        self.assertIn("nothing_such", hosts.Host(self.installed, self.home.root, self.port).state()["host_not_taken"])

    def test_a_host_that_imports_a_file_its_list_leaves_out_is_not_taken(self):
        """It runs from its release, which holds the whole package, and would not from the files copied."""
        self.version(V2, host=("from tagpup.core import dates, extra, processes, serving\n", "tagpup/core/extra.py",
                               False))
        serving.write_current(self.installed, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: any("was not taken" in line for line in self.said)).run()
        self.assertEqual((None, None), hosts.host_in(os.path.join(self.installed, hosts.HOST)), "none taken")
        self.assertIn("extra", hosts.Host(self.installed, self.home.root, self.port).state()["host_not_taken"])

    def test_the_host_runs_only_as_the_services_own_account_or_unelevated_in_a_rehearsal(self):
        """I84: the allow-list over tokens (user SID, Administrators enabled, the tools folder marked -NoService),
        account.refusal's Windows arm."""
        for case, user, administrator, marked, allowed in (
                ("the service's own account", SERVICE, False, False, True),
                ("the service's own account, a rehearsal's tools folder", SERVICE, False, True, True),
                ("LocalSystem", "S-1-5-18", True, False, False),
                ("LocalSystem, a rehearsal's tools folder", "S-1-5-18", True, True, False),
                ("LocalService", "S-1-5-19", False, False, False),
                ("LocalService, a rehearsal's tools folder", "S-1-5-19", False, True, False),
                ("NetworkService", "S-1-5-20", False, False, False),
                ("NetworkService, a rehearsal's tools folder", "S-1-5-20", False, True, False),
                ("another service's account", hosts.service_sid("Spooler"), False, True, False),
                ("an elevated administrator", OWNER, True, False, False),
                ("an elevated administrator, a rehearsal's tools folder", OWNER, True, True, False),
                ("an administrator not elevated (a filtered token)", OWNER, False, False, False),
                ("an administrator not elevated, a rehearsal's tools folder", OWNER, False, True, True)):
            with self.subTest(case):
                facts = AS_OWNER._replace(user=user, administrator=administrator)
                why = account.refusal(facts, SERVICE, marked)
                self.assertEqual(allowed, why is None, why)
                if why is not None:
                    self.assertIn("runs only as the service's own account (%s)" % SERVICE, why)
        self.assertIsNotNone(account.refusal(AS_SERVICE, None, False), "an XML naming no account allows none")
        system = AS_OWNER._replace(user="S-1-5-18", administrator=True)
        self.assertIn("LocalSystem", account.refusal(system, "S-1-5-18", False), "nor one naming SYSTEM")
        with self.assertRaises(TypeError, msg="two facts are no token: never taken as off a controller"):
            account.refusal((SERVICE, False), SERVICE, False)

        here = os.path.join(self.tools, hosts.HOST)
        with redirect_stdout(io.StringIO()) as out:
            self.assertIsNone(hosts.bootstrap(here, self.arguments(), facts=AS_OWNER))
        self.assertIn("Refused: TagPup's host was started as the account %s" % OWNER, out.getvalue())
        mark = os.path.join(self.tools, hosts.SERVICE, hosts.NO_SERVICE)   # what an install made with -NoService leaves
        os.makedirs(os.path.dirname(mark))
        open(mark, "w").close()
        self.assertEqual(os.path.join(here, BOOTSTRAP), hosts.bootstrap(here, self.arguments(), facts=AS_OWNER),
                         "the rehearsal's window: its own host, none brought by a version")
        with redirect_stdout(io.StringIO()):
            self.assertIsNone(hosts.bootstrap(here, self.arguments(), facts=AS_OWNER._replace(administrator=True)),
                              "elevated: never")

    def test_on_a_domain_controller_the_host_runs_only_as_the_gmsa_the_xml_names(self):
        """I84 on a domain controller (owner, Q2: "A"): the owner made the gMSA by the guide and the installer named it
        in the XML; the judge lets it run, and refuses each other token, each sentence naming the fix."""
        self.assertIsNone(account.refusal(GMSA, GMSA.user, False), "the gMSA the XML names")
        for case, facts, service, marked, said in (
                ("a -NoService tools folder", GMSA, GMSA.user, True, "a -NoService install's"),
                ("the service's virtual account", GMSA._replace(user=SERVICE), SERVICE, False,
                 "the XML names %s, and a virtual account reaches the network as the domain controller's own computer "
                 "account: Install-TagPup.ps1 -ServiceAccount <the gMSA>" % SERVICE),
                ("an XML naming no account", GMSA, None, False, "the XML names no account"),
                ("another account of the domain", GMSA._replace(user=DOMAIN + "1106"), GMSA.user, False,
                 "it is not the account the XML names (%s)" % GMSA.user),
                ("LocalSystem", GMSA._replace(user="S-1-5-18", administrator=True), GMSA.user, False, "LocalSystem"),
                ("an elevated administrator", GMSA._replace(administrator=True), GMSA.user, False,
                 "an administrator, elevated"),
                ("a privilege granted it", GMSA._replace(privileges=GMSA.privileges + ("SeImpersonatePrivilege",)),
                 GMSA.user, False, "it holds SeImpersonatePrivilege: the service holds SeChangeNotifyPrivilege alone "
                 "(sc.exe privs TagPup SeChangeNotifyPrivilege"),
                ("a disabled privilege is still held", GMSA._replace(privileges=("SeBackupPrivilege",)), GMSA.user,
                 False, "it holds SeBackupPrivilege")):
            with self.subTest(case):
                why = account.refusal(facts, service, marked)
                self.assertIsNotNone(why)
                self.assertIn(said, why)
                self.assertTrue(why.endswith("nothing was started"), why)
        for sid, name in ((DOMAIN + "512", "Domain Admins"), (DOMAIN + "516", "Domain Controllers"),
                          (FOREST + "518", "Schema Admins"), (FOREST + "519", "Enterprise Admins"),
                          ("S-1-5-32-544", "Administrators"), ("S-1-5-32-548", "Account Operators"),
                          ("S-1-5-32-549", "Server Operators"), ("S-1-5-32-550", "Print Operators"),
                          ("S-1-5-32-551", "Backup Operators"), (DOMAIN + "1101", "DnsAdmins"),
                          (DOMAIN + "526", "Key Admins"), (FOREST + "527", "Enterprise Key Admins"),
                          (DOMAIN + "520", "Group Policy Creator Owners"), (DOMAIN + "517", "Cert Publishers"),
                          ("S-1-5-32-578", "Hyper-V Administrators")):
            with self.subTest(name):
                why = account.refusal(GMSA._replace(groups=GMSA.groups + ((sid, name),)), GMSA.user, False)
                self.assertIsNotNone(why)
                self.assertIn("it is in %s, which administers the domain: Remove-ADGroupMember -Identity '%s' "
                              "-Members '%s'" % (name, name, GMSA.user), why)
        self.assertIsNotNone(account.refusal(GMSA._replace(controller=False), GMSA.user, False),
                             "off a domain controller the XML names the virtual account alone")
        # An administrator of the domain starts the host's command in a window not elevated (UAC filters the token):
        # told it is not the service's account, never a command taking their own account out of Domain Admins.
        administrator = account.WindowsFacts(DOMAIN + "1104", False, (
            (DOMAIN + "512", "Domain Admins"), ("S-1-5-32-544", "Administrators")),
            ("SeChangeNotifyPrivilege", "SeShutdownPrivilege"), True)
        why = account.refusal(administrator, GMSA.user, False)
        self.assertIn("it is not the account the XML names (%s)" % GMSA.user, why)
        self.assertNotIn("Remove-ADGroupMember", why)
        self.assertNotIn("SeShutdownPrivilege", why, "what it holds is said of the XML's account alone")

        here = os.path.join(self.tools, hosts.HOST)
        arguments = [GMSA.user if word == SERVICE else word for word in self.arguments()]
        self.assertEqual(os.path.join(here, BOOTSTRAP), hosts.bootstrap(here, arguments, facts=GMSA))
        mark = os.path.join(self.tools, hosts.SERVICE, hosts.NO_SERVICE)
        os.makedirs(os.path.dirname(mark))
        open(mark, "w").close()
        with redirect_stdout(io.StringIO()) as out:
            self.assertIsNone(hosts.bootstrap(here, arguments, facts=GMSA), "never a rehearsal's on a controller")
        self.assertIn("a -NoService install's, which a domain controller never runs", out.getvalue())

    def test_on_a_domain_controller_only_the_tailnet_door_opens(self):
        """I84 on a domain controller (owner, Q14: "A"): machine.json giving the public door stops the host before
        anything is started, in a sentence naming what to remove; the tailnet door alone starts as anywhere."""
        self.version(V1)
        serving.write_current(self.installed, V1)   # machine.json (setUp) gives TAGPUP_PUBLIC_HOST
        with mock.patch.object(deploy, "domain_controller", return_value=True), \
                mock.patch.object(processes, "start") as started, mock.patch.object(processes, "run") as ran:
            self.assertEqual(0, self.host(until=lambda: False).run())
        self.assertEqual([], started.mock_calls + ran.mock_calls, "nothing fetched, installed or started")
        self.assertIn("%s gives TAGPUP_PUBLIC_HOST, and this machine is a domain controller, which opens only the "
                      "tailnet door (TAGPUP_REMOTE_HOSTS), never the public door: remove TAGPUP_PUBLIC_HOST from its "
                      "doors" % os.path.join(self.home.root, deploy.MACHINE_FILE), self.state()["stopped"])
        self.assertIn("turn Funnel off for it (tailscale funnel reset)", self.state()["stopped"])
        self.assertEqual({"TAGPUP_PUBLIC_HOST": "tagpup.example.invalid"},
                         self.doors(TAGPUP_PUBLIC_HOST="tagpup.example.invalid").doors, "off a domain controller")
        with mock.patch.object(deploy, "domain_controller", return_value=True):
            self.assertEqual({"TAGPUP_REMOTE_HOSTS": "tagpup.tailnet.invalid"},
                             self.doors(TAGPUP_REMOTE_HOSTS="tagpup.tailnet.invalid").doors)
            with self.assertRaises(Enough):
                self.host(until=lambda: self.answers(V1)).run()

    def run_start(self, patched):
        """start.py as the installer put it in the tools folder, run in this process with its own copy of the host
        imported, `patched(that copy's host)` in force: (the exit code, what it printed)."""
        start = os.path.join(self.tools, hosts.HOST, hosts.START)
        ours = {name: sys.modules.pop(name) for name in list(sys.modules) if name.split(".")[0] == "tagpup"}
        path = list(sys.path)
        try:
            sys.path.insert(0, hosts.host_in(os.path.join(self.tools, hosts.HOST))[1])
            from tagpup.deploy import host as copied   # the tools folder's copy, which start.py imports
            self.assertTrue(copied.__file__.startswith(self.tools), copied.__file__)
            with patched(copied), mock.patch.object(sys, "argv", [start] + self.arguments()), \
                    redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as ended:
                runpy.run_path(start, run_name="__main__")
        finally:
            for name in [name for name in sys.modules if name.split(".")[0] == "tagpup"]:
                del sys.modules[name]
            sys.modules.update(ours)
            sys.path[:] = path
        return ended.exception.code, out.getvalue()

    def test_the_real_start_py_refused_starts_no_program_and_opens_nothing_in_the_installed_folder(self):
        """I84: start.py as the installer puts it in the tools folder, its own copy of the host imported, run as this
        test runs: an account that is not the service's (an elevated administrator on GitHub's runner, not elevated
        here), no -NoService mark. The installed folder holds a newer host a version brought, never opened."""
        brought = os.path.join(self.installed, hosts.HOST)
        os.makedirs(brought)
        with open(os.path.join(brought, hosts.CODE), "w", encoding="utf-8") as handle:
            handle.write(V2)
        opened, programs, real_open = [], [], builtins.open

        def spied_open(path, *args, **kwargs):
            opened.append(os.path.abspath(path) if isinstance(path, str) else path)
            return real_open(path, *args, **kwargs)

        @contextlib.contextmanager
        def spied(copied):
            with mock.patch.object(copied.processes, "run") as ran, \
                    mock.patch.object(copied.processes, "start") as started, \
                    mock.patch.object(subprocess, "Popen") as popen, mock.patch.object(builtins, "open", spied_open):
                yield
                programs.extend(ran.mock_calls + started.mock_calls + popen.mock_calls)
        code, said = self.run_start(spied)
        self.assertEqual(0, code, "an exit WinSW does not restart")
        self.assertEqual([], programs, "no program started")
        self.assertEqual([], [each for each in opened if str(each).startswith(self.installed)],
                         "nothing in the installed folder opened")
        self.assertIn("Refused: TagPup's host was started as", said)
        self.assertIn("runs only as the service's own account (%s)" % SERVICE, said)

    def test_the_real_start_py_runs_the_newer_host_a_version_brought(self):
        """After an update that brought another host, the service's next start: the tools folder's start.py drops the
        host it judged with and runs the installed folder's, which says here which file it is."""
        brought = os.path.join(self.installed, hosts.HOST)
        for each in hosts.HOST_FILES:
            os.makedirs(os.path.dirname(os.path.join(brought, V2, each)), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, each), os.path.join(brought, V2, each))
        newer = os.path.join(brought, V2, "tagpup", "deploy", "host.py")
        with open(newer, "a", encoding="utf-8") as handle:
            handle.write("\n\ndef main(argv=None):\n    print('the host of ' + os.path.abspath(__file__))\n"
                         "    return 7\n")
        with open(os.path.join(brought, hosts.CODE), "w", encoding="utf-8") as handle:
            handle.write(V2)
        code, said = self.run_start(
            lambda copied: mock.patch.object(copied.account, "token_facts", return_value=AS_SERVICE))
        self.assertEqual((7, "the host of %s\n" % newer), (code, said))

    def test_the_tokens_facts_are_what_whoami_says(self):
        """I84: the user SID, whether Administrators is enabled, the groups and the privileges, asked in-process, and
        whether this machine is a domain controller, against Windows' whoami and its product type."""
        facts = account.token_facts()
        whoami = os.path.join(os.environ["SYSTEMROOT"], "System32", "whoami.exe")

        def asked(*what):
            said = processes.run([whoami, *what, "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=60)
            return list(csv.reader(io.StringIO(said.stdout)))
        self.assertEqual(asked("/user")[0][-1], facts.user)
        groups = asked("/groups")
        line = [row for row in groups if row[2] == "S-1-5-32-544"]
        self.assertEqual(bool(line) and "Enabled group" in line[0][3], facts.administrator, line)
        # whoami lists every group of the token but its logon session's (S-1-5-5-<x>-<y>)
        self.assertEqual(sorted(row[2] for row in groups),
                         sorted(sid for sid, _name in facts.groups if not sid.startswith("S-1-5-5-")))
        self.assertEqual(sorted(row[0] for row in asked("/priv")), sorted(facts.privileges))
        self.assertEqual(sys.getwindowsversion().product_type == 2, facts.controller)
        if not facts.controller:
            self.assertEqual({None}, {name for _sid, name in facts.groups}, "names are read on a controller alone")

    def test_a_server_runs_the_programs_the_xml_names_and_none_on_the_hosts_path_nor_an_old_record(self):
        """I81: under the service, gh (the update check's attestation), uv (a new lock's environment) and ffmpeg are
        found in the tools folder the XML names, never by the PATH the host was started with, nor by the tools.json an
        earlier install left in the installed folder."""
        self.version(V1, ran=("gh", "uv", "ffmpeg"))
        serving.write_current(self.installed, V1)
        environ = self.path_planted()
        os.makedirs(os.path.join(self.installed, hosts.HOST))
        with open(os.path.join(self.installed, hosts.HOST, "tools.json"), "w", encoding="utf-8") as handle:
            json.dump({"tools": self.programs(os.path.join(self.home.root, "left"), "left")}, handle)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1), environ=environ).run()
        self.assertEqual({"gh": "recorded gh", "uv": "recorded uv", "ffmpeg": "recorded ffmpeg"},
                         self.answers(V1)["ran"])

    def test_a_program_gone_from_the_tools_folder_is_said_and_never_looked_for_on_the_hosts_path(self):
        """I81: gh uninstalled since the installer ran is said, and not looked for on the host's PATH."""
        self.version(V1, ran=("gh",))
        serving.write_current(self.installed, V1)
        gone = os.path.join(self.tools, "gh")
        os.remove(os.path.join(gone, "gh.exe"))
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1), environ=self.path_planted()).run()
        self.assertIsNone(self.answers(V1)["ran"]["gh"], "the gh on the host's PATH is never run")
        self.assertIn("gh not found at %s: run the installer again (Install-TagPup.ps1)." % gone, self.said)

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

    # ---- I90: the host in a container -------------------------------------------------------------------------------

    def test_a_containers_server_is_given_the_allow_list_and_no_loader_or_python_variable(self):
        machine = self.doors(TAGPUP_REMOTE_HOSTS=SIDECAR, TAGPUP_PUBLIC_HOST=SIDECAR)
        container = {"LD_PRELOAD": "/data/planted.so", "LD_LIBRARY_PATH": "/data", "PYTHONPATH": "/data",
                     "PYTHONHOME": "/data", "PYTHONSTARTUP": "/data/planted.py", "HOME": "/root", "LANG": "C.UTF-8",
                     "TZ": "Europe/Berlin", "PATH": "/data/planted:/usr/local/bin:/usr/bin", "TAGPUP_RECYCLE_BIN": "/"}
        given = hosts.environment(self.installed, self.home.root, machine, self.tools, container, container=True)
        self.assertEqual({"LANG", "TZ", "PATH", "HOME", "HF_HOME", "TORCH_HOME", "HF_HUB_OFFLINE", serving.CONTAINER,
                          "TAGPUP_HOME", "TAGPUP_SERVERS", "TAGPUP_RESOURCES", deploy.UNDER_HOST, "TEMP", "TMP",
                          "GH_CONFIG_DIR", "UV_PYTHON_INSTALL_DIR", "UV_PYTHON_PREFERENCE", "UV_CACHE_DIR",
                          "TAGPUP_REMOTE_HOSTS", "TAGPUP_PUBLIC_HOST", "PYTHONDONTWRITEBYTECODE", "PYTHONNOUSERSITE"},
                         set(given))
        self.assertEqual(("C.UTF-8", "Europe/Berlin", "1", "1", "1", "1"), (
            given["LANG"], given["TZ"], given[serving.CONTAINER], given["PYTHONDONTWRITEBYTECODE"],
            given["PYTHONNOUSERSITE"], given["HF_HUB_OFFLINE"]),
            "no .pyc written beside a version's files; no user site under HOME, the app volume's, whatever the image's "
            "Python is; the Hub never asked, so nothing written on the read-only models mount")
        path = given["PATH"].split(os.pathsep)
        self.assertEqual(["/usr/bin", "/bin"], path[-2:], "the system's program folders last, the planted none")
        self.assertTrue(all(folder.startswith(self.tools) for folder in path[:-2]), path)
        self.assertTrue(given["HOME"].startswith(self.installed + os.sep), "the image's root is read-only")
        for name in ("HF_HOME", "TORCH_HOME"):   # I138: the models volume, which the servers' uid cannot write
            self.assertEqual(hosts.MODELS + "/" + hosts.MODEL_HOMES[name], given[name])
            self.assertFalse(given[name].startswith(self.installed), "never the app volume, which the updater writes")
        with mock.patch.dict(os.environ, given, clear=True):
            self.assertTrue(serving.in_a_container(), "the server knows it is in a container")
        windows = hosts.environment(self.installed, self.home.root, machine, self.tools, {"SYSTEMROOT": "/windows"},
                                    container=False)
        self.assertNotIn(serving.CONTAINER, windows, "set by the host of a container alone")
        self.assertEqual(self.tools, windows[deploy.TOOLS_VARIABLE], "on Windows an install finds the installer's trust "
                                                                     "folder by it (#6848)")
        self.assertNotIn(deploy.TOOLS_VARIABLE, given, "a container's trust is the image's")

    def test_at_a_containers_local_door_the_sidecars_name_is_refused(self):
        """The line that refuses it is security.refusal's, the Host; the sidecar's serve file is L9's test."""
        from tagpup.web import security
        machine = self.doors(TAGPUP_REMOTE_HOSTS=SIDECAR)
        given = hosts.environment(self.installed, self.home.root, machine, self.tools, {}, container=True)
        with mock.patch.dict(os.environ, given, clear=True):   # the doors read the server's variables when asked
            local = (security.hosts_of(security.LOCAL_DOOR), security.barred_at(security.LOCAL_DOOR))
            for host in (SIDECAR, SIDECAR + ":443", SIDECAR + ":%d" % self.port):
                self.assertEqual("Forbidden: Invalid Host Header", security.refusal(host, None, *local), host)
            self.assertIsNone(security.refusal("127.0.0.1:%d" % self.port, None, *local), "its own loopback's")
            self.assertIsNone(security.refusal(SIDECAR, None, security.hosts_of(security.REMOTE_DOOR),
                                               security.barred_at(security.REMOTE_DOOR)), "the remote door's name")

    def test_a_containers_machine_json_giving_allowed_hosts_stops_it_idle_until_the_container_stops(self):
        self.version(V1)
        serving.write_current(self.installed, V1)
        self.doors(TAGPUP_ALLOWED_HOSTS=SIDECAR)
        idle = []
        host = self.host(until=lambda: False, stop=lambda: idle.append(1) or len(idle) > 2, container=True)
        self.assertEqual(0, host.run(), "the container's stop, heard in the idle, ends it 0")
        self.assertEqual(3, len(idle), "it stayed up, idle, until stopped")
        self.assertFalse(serving.answering(self.port), "nothing was started")
        self.assertIn("TAGPUP_ALLOWED_HOSTS", self.state()["stopped"])
        self.assertTrue(any(line.startswith("Stopped: ") and "nothing was started" in line for line in self.said),
                        self.said)
        self.assertIn("TagPup stays stopped until its container is stopped or restarted, once what stopped it is put "
                      "right.", self.said)

    def test_in_a_container_a_version_bringing_another_host_is_served_by_the_images_host_never_the_volumes(self):
        """The app volume is written by the uid the server runs as: the host start.py runs is the image's, and a
        version's host is never put in the volume, which start.py would run in its place."""
        self.version(V2, host=("from tagpup.core import dates, extra, processes, serving\n", "tagpup/core/extra.py"))
        self.released(V2)
        serving.write_current(self.installed, V2)
        host = self.host(until=lambda: self.answers(V2), container=True, image=self.image())
        with self.assertRaises(Enough):
            host.run()
        host.stop()
        self.assertEqual((None, None), hosts.host_in(os.path.join(self.installed, hosts.HOST)), "no host put there")
        newer = "29991231-000000-ffffffffffff"
        os.makedirs(os.path.join(self.installed, hosts.HOST, newer))
        with open(os.path.join(self.installed, hosts.HOST, hosts.CODE), "w", encoding="utf-8") as handle:
            handle.write(newer)   # as a process running as the uid could write it
        here = os.path.join(self.tools, hosts.HOST)
        for container, runs in ((True, here), (False, self.installed)):
            with self.subTest(container=container), mock.patch.object(hosts, "IN_A_CONTAINER", container):
                self.assertTrue(hosts.bootstrap(here, self.arguments(), facts=AS_SERVICE).startswith(runs))

    def test_in_a_container_a_version_with_a_file_changed_is_refused_and_the_version_before_started_itself_checked(self):
        """A restart after a file in the app volume changed, mid-update: the version current.txt names is refused in a
        sentence, nothing of it run, and the version before it is checked and started."""
        self.version(V1)
        self.version(V2)
        self.released(V1)
        self.released(V2)
        with open(os.path.join(self.installed, deploy.VERSIONS, V2, "tagpup_web.py"), "a", encoding="utf-8") as handle:
            handle.write("# a line a process running as the uid wrote\n")
        self.updating(V1, V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1), container=True, image=self.image()).run()
        refused = "TagPup %s is refused at its start: tagpup_web.py is not its release's" % V2
        self.assertIn(refused + ".", self.said)
        self.assertEqual([V1, V1], self.checks(), "the version before's, at the rollback and at its start; the "
                                                  "refused one's never")
        self.assertEqual(V1, serving.read_current(self.installed))
        self.assertEqual({"from": V2, "to": V1}, {k: self.state()["rolled_back"][k] for k in ("from", "to")})
        self.assertIn(refused, self.state()["rolled_back"]["why"])

    def test_in_a_container_an_update_that_does_not_start_with_the_version_before_not_started_names_the_way_out(self):
        """V2 does not come up and V1, before it, is not started either: what the log says ends with a way out that
        works, for why V1 was not or, where that one is nearer, why V2 was refused; never "Install a version" (no server
        runs to install from), and never "as new as" V2, whose own image installs nothing over it."""
        newer = "take an image of a release newer than TagPup " + V2 + ": " + hosts.ANOTHER_IMAGE
        restart = "restart the container: docker compose restart tagpup"
        # V1's --check answer; V1 changed in the app volume; the image's release V2; what V2 is refused for at its start.
        for case, libraries, change, floor, refused, ends in (
                ("a file of V1 differs", deploy.LIBRARIES_OPEN, True, False, None, hosts.FROM_THE_IMAGE),
                ("V1 is older than the image's release", deploy.LIBRARIES_OPEN, False, True, None, newer),
                ("V1 does not open the libraries", NEWER, False, False, None, newer),
                ("V1 below, a file of V2 differs", deploy.LIBRARIES_OPEN, False, True, "differs",
                 hosts.FROM_THE_IMAGE),
                ("V1 below, V2's zip cannot be read", deploy.LIBRARIES_OPEN, False, True, "unreadable", restart),
                ("V1 does not open the libraries, a file of V2 differs", NEWER, False, False, "differs", newer),
                ("V1 does not open the libraries, V2 needs a newer image", NEWER, False, False, "lock",
                 NEWER + ".")):
            with self.subTest(case):
                self.setUp()
                self.version(V1, libraries=libraries)
                self.version(V2, ends=True)
                if refused == "lock":
                    with open(os.path.join(self.installed, deploy.VERSIONS, V2, deploy.LOCKS, "cpu.txt"),
                              "wb") as handle:
                        handle.write(b"flask==3.1.0" + bytes([10]))
                self.released(V1)
                self.released(V2)
                image = self.image()
                if floor:
                    self.version(V2, ends=True, root=self.prepared)   # the image's V2 is the installed one's files
                    dropped = self.baked(V2)
                if refused == "unreadable":
                    with open(os.path.join(dropped, deploy.ZIP % V2), "wb") as handle:
                        handle.write(b"cut short")
                for name, differs in ((V1, change), (V2, refused == "differs")):
                    if differs:
                        with open(os.path.join(self.installed, deploy.VERSIONS, name, "tagpup_web.py"), "a",
                                  encoding="utf-8") as handle:
                            handle.write("# changed")
                self.updating(V1, V2)
                self.assertEqual(0, self.host(until=lambda: False, stop=lambda: bool(self.state().get("stopped")),
                                              container=True, image=image).run(), self.said)
                stopped = self.state()["stopped"]
                self.assertIn("TagPup %s did not start" % V2, stopped)
                self.assertTrue(stopped.endswith(ends), stopped)
                self.assertNotIn("Install a version", stopped)
                self.assertNotIn("as new as TagPup", stopped)
                if refused == "lock":
                    self.assertIn("(pull the new image)", stopped)
                    self.assertNotIn("newer than TagPup", stopped)

    def test_in_a_container_a_file_added_or_a_lock_not_the_images_with_no_version_before_stops_it_nothing_started(self):
        """No version before it is kept (the last update ran steady): the host stops, said, idle until the container
        stops, never trying again; a release whose lock is not the image's needs a newer image."""
        self.version(V1)
        self.released(V1)
        serving.write_current(self.installed, V1)
        added = os.path.join(self.installed, deploy.VERSIONS, V1, "tagpup", "usercustomize.py")
        with open(added, "wb") as handle:
            handle.write(b"# planted\n")
        from_the_image = ("so nothing was started. To start from the image's release, the home kept: docker "
                          "compose down, docker volume rm tagpup_app, docker compose up -d")
        for lock, why, ends in ((LOCK, "tagpup/usercustomize.py is not a file of its release", from_the_image),
                                (b"flask==3.1.0\n", "it needs a newer image: its lock is not the one the image's Python "
                                 "environment was built from (pull the new image)", "so nothing was started.")):
            with self.subTest(why):
                self.said.clear()
                self.assertEqual(0, self.host(until=lambda: False, stop=lambda: True, container=True,
                                              image=self.image(lock)).run())
                stopped = self.state()["stopped"]
                self.assertIn("TagPup %s is refused at its start: %s. No version before it is kept" % (V1, why),
                              stopped)
                self.assertTrue(stopped.endswith(ends), stopped)
                self.assertIn("Stopped: " + stopped, self.said)
                self.assertEqual(([], False), (self.checks(), serving.answering(self.port)), "nothing was started")
            if os.path.isfile(added):
                os.remove(added)   # the next: the version whole, its lock not the image's

    def test_in_a_container_the_way_out_the_stop_names_starts_the_same_images_release(self):
        """A file of the version changed in the app volume, no version before it: the same image restarted installs
        nothing over it; the app volume removed, as the stop says, the image's release is installed and starts."""
        self.version(V1)
        self.released(V1)
        serving.write_current(self.installed, V1)
        image = self.image()
        self.baked(V1)
        with open(os.path.join(self.installed, deploy.VERSIONS, V1, "tagpup_web.py"), "a", encoding="utf-8") as handle:
            handle.write("# a line a process running as the uid wrote\n")
        self.assertEqual(0, self.host(until=lambda: False, stop=lambda: True, container=True, image=image).run())
        self.assertIn("docker volume rm tagpup_app", self.state()["stopped"])
        self.assertIsNone(self.ran(), "the same image: nothing installed, as pulling it again would")
        shutil.rmtree(self.installed)
        host = self.host(until=lambda: self.answers(V1), stop=lambda: bool(self.state().get("stopped")),
                         container=True, image=image)
        with self.assertRaises(Enough, msg=self.said):
            host.run()
        host.stop()
        self.assertEqual(V1, serving.read_current(self.installed))

    def test_in_a_container_bytecode_a_python_not_the_hosts_wrote_is_removed_before_the_check_and_the_version_started(self):
        """The owner ran the CLI by `docker exec` (the image's environment, not the host's): Python wrote bytecode beside
        the version's files. At the next restart, the last update steady, that bytecode is removed, said, and the
        version checked and started; a .pyc is never run in its source's place."""
        self.version(V1)
        self.released(V1)
        serving.write_current(self.installed, V1)
        code = os.path.join(self.installed, deploy.VERSIONS, V1)
        written = [py_compile.compile(os.path.join(code, *each.split("/")), doraise=True)
                   for each in ("tagpup/deploy/host.py", "tagpup/core/serving.py")]
        self.assertTrue(all(os.path.isfile(each) for each in written), written)
        host = self.host(until=lambda: self.answers(V1), stop=lambda: bool(self.state().get("stopped")),
                         container=True, image=self.image())
        with self.assertRaises(Enough, msg=self.said):
            host.run()
        host.stop()
        self.assertIn("TagPup %s: 2 bytecode folders (__pycache__) a Python the host did not start wrote beside its "
                      "files were removed before its check." % V1, self.said)
        self.assertEqual([], [each for each in written if os.path.exists(os.path.dirname(each))])
        self.assertEqual([V1], self.checks())

    def test_in_a_container_bytecode_another_user_wrote_stops_it_saying_how_to_remove_it(self):
        """The owner ran the CLI by `docker exec -u root`: the bytecode is root's, which TagPup's uid cannot remove.
        No version before it is kept: the host stops, and what it says names the command that removes it."""
        self.version(V1)
        self.released(V1)
        serving.write_current(self.installed, V1)
        code = os.path.join(self.installed, deploy.VERSIONS, V1)
        py_compile.compile(os.path.join(code, "tagpup", "core", "serving.py"), doraise=True)
        remove = shutil.rmtree

        def roots(path, *args, **kwargs):   # Windows has no directory of another user's to make here
            if os.path.basename(path) == "__pycache__":
                raise PermissionError(13, "Permission denied")
            return remove(path, *args, **kwargs)

        with mock.patch.object(attestation.shutil, "rmtree", roots):
            self.assertEqual(0, self.host(until=lambda: False, stop=lambda: True, container=True,
                                          image=self.image()).run())
        self.assertTrue(self.state()["stopped"].endswith("restart the container: docker compose restart tagpup"))
        self.assertIn("its tagpup/core/__pycache__ could not be removed (PermissionError): a Python run as another user "
                      "wrote it (docker exec -u root); remove it (docker exec -u root <TagPup's container> find %s "
                      "-name __pycache__ -exec rm -rf {} +), then restart the container" % code, self.state()["stopped"])
        self.assertEqual(([], False), (self.checks(), serving.answering(self.port)), "nothing was started")

    def test_in_a_container_an_image_of_the_release_rolled_back_from_installs_it_though_the_gate_would_leave_it(self):
        """The update to V2 did not come up and was rolled back to V1; the owner pulls the image published for V2. V1 is
        below that image's floor, so the image's release is installed and started, never left for the gate."""
        self.version(V1)
        self.released(V1)
        serving.write_current(self.installed, V1)
        hosts.Host(self.installed, self.home.root, self.port)._keep(previous=None, running=V1, rolled_back={
            "from": V2, "to": V1, "why": "..."})
        image = self.image()
        drop = self.baked(V2)
        host = self.host(until=lambda: self.answers(V2), stop=lambda: bool(self.state().get("stopped")),
                         container=True, image=image)
        with self.assertRaises(Enough, msg=self.said):
            host.run()
        host.stop()
        self.assertIn("Installing TagPup %s from %s (newer than %s, and the release this image holds: taken though TagPup "
                      "%s did not start here and was rolled back from, since a container starts no version older than "
                      "its image's); what it says goes to %s." % (
                          V2, drop, V1, V2, os.path.join(self.installed, hosts.HOST, hosts.INSTALL_LOG)), self.said)
        self.assertEqual((V2, V1), (serving.read_current(self.installed), self.state()["previous"]),
                         "V1 kept to roll back to, as after any install of the drop")

    def test_in_a_container_a_drop_that_fails_over_an_older_version_stops_it_saying_the_next_start_installs_it(self):
        """The version current.txt names is older than the image's release: its start would refuse it, so the failed
        install stops the host, said with its last line, never "started"."""
        self.version(V1)
        self.released(V1)
        serving.write_current(self.installed, V1)
        image = self.image()
        self.baked(V2, does="fail")
        self.assertEqual(0, self.host(until=lambda: False, stop=lambda: bool(self.state().get("stopped")),
                                      container=True, image=image).run())
        stopped = self.state()["stopped"]
        self.assertTrue(stopped.startswith("TagPup %s, which the installer dropped, was not installed (it exited with 1): "
                                           "Nothing was installed: the disk of the environments is full. TagPup %s, "
                                           "which current.txt names, is not started: it is older than TagPup %s, the "
                                           "release this image holds" % (V2, V1, V2)), stopped)
        self.assertTrue(stopped.endswith("the container's next start installs TagPup %s again" % V2), stopped)
        self.assertEqual(([], False), (self.checks(), serving.answering(self.port)), "nothing was started")
        self.assertFalse([line for line in self.said if "is started" in line], self.said)

    # ---- I85: the installer's drop -----------------------------------------------------------------------------------

    def test_the_first_start_installs_the_drop_by_its_own_code_isolated_and_starts_it(self):
        drop = self.drop(V1)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1)).run()
        ran = self.ran()
        command = hosts.install_command(sys.executable, drop, V1, self.installed, self.home.root)
        self.assertEqual(command[4:], ran["argv"], "the drop's install_app.py --release, held to the drop's tag")
        self.assertEqual([sys.executable, "-I", "-X", "utf8"], command[:4])
        self.assertEqual((1, 1), (ran["isolated"], ran["utf8"]))
        self.assertNotIn("--local-build", command, "its attestation checked as a download's is")
        servers = hosts.environment(self.installed, self.home.root, deploy.machine(self.home.root), self.tools)
        self.assertEqual((servers["PATH"], "1"), (ran["path"], ran["under_host"]), "the servers' variables")
        self.assertEqual(sys.executable, hosts.Host(self.installed, self.home.root, self.port).base,
                         "the host's own Python: the XML's, the tools folder's")
        under = hosts.install_command(os.path.join(self.tools, "python", "python.exe"), drop, V1, self.installed,
                                      self.home.root)
        self.assertEqual([], [each for each in (under[0], under[4], under[6]) if not each.startswith(self.tools + os.sep)],
                         "the Python, the script and the zip all under --tools")
        self.assertEqual(V1, serving.read_current(self.installed))
        self.assertIn("Installing TagPup %s from %s (newer than nothing: current.txt names no version); what it says "
                      "goes to %s." % (V1, drop, os.path.join(self.installed, hosts.HOST, hosts.INSTALL_LOG)), self.said)
        self.assertIn("%s holds no %s: TagPup's server maps no root of the libraries until it is copied there."
                      % (self.home.root, deploy.MACHINE_ROOTS_FILE), self.said, "said, not refused")
        self.assertEqual(config.MACHINE_ROOTS_FILE, deploy.MACHINE_ROOTS_FILE)
        nowhere = os.path.join(self.home.root, "programs")   # config may not import deploy: its spelling held to it
        os.makedirs(nowhere)
        open(os.path.join(nowhere, deploy.program_file("tagpup-on-no-path")), "w").close()
        self.assertEqual(os.path.join(nowhere, deploy.program_file("tagpup-on-no-path")),
                         config._program("tagpup-on-no-path", [nowhere]), "a program's file spelled as deploy spells it")
        self.assertEqual((None, None), (self.state().get("previous"), self.state().get("stopped")))

    def test_a_newer_drop_put_while_the_server_was_stopped_is_installed_keeping_the_one_before(self):
        """The installer run again with a newer zip while the service was stopped (a repair run): the newest drop."""
        self.version(V1)
        serving.write_current(self.installed, V1)
        self.drop(V1)
        self.drop(V2)
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V2)).run()
        self.assertEqual(V2, self.ran()["argv"][self.ran()["argv"].index("--tag") + 1])
        self.assertEqual((V2, V1), (self.state()["running"], self.state()["previous"]), "V1 kept to roll back to")

    def test_a_service_stopped_mid_install_ends_its_tree_and_the_next_start_installs_it(self):
        self.drop(V1, does="hang")
        building = os.path.join(self.home.root, "install-building.json")
        self.assertEqual(0, self.host(until=lambda: False, stop=lambda: os.path.exists(building)).run())
        with open(building, encoding="utf-8") as handle:
            tree = json.load(handle)
        wait_until(lambda: not any(processes.is_alive(pid) for pid in tree), what="the install's tree ended")
        self.assertIsNone(serving.read_current(self.installed), "current.txt untouched")
        self.assertIn("Stopped during the install of TagPup %s: it was ended, current.txt is as it was, and the next "
                      "start installs it again." % V1, self.said)
        self.does("install")
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1)).run()

    def test_an_install_stopped_or_ended_once_current_txt_names_its_version_installed_it(self):
        """Its last step is current.txt: stopped (the service's stop, the server's PC shutting down) or ended with an
        error after it, the version is installed and the one before kept to roll back to."""
        self.version(V1)
        serving.write_current(self.installed, V1)
        self.drop(V2, does="settle")
        self.assertEqual(0, self.host(until=lambda: False,
                                      stop=lambda: serving.read_current(self.installed) == V2).run())
        self.assertIn("Stopped as the install of TagPup %s ended, after current.txt named it." % V2, self.said)
        self.assertEqual(V1, self.state().get("previous"), "V1 kept to roll back to")
        os.remove(os.path.join(self.home.root, "install-ran.json"))
        self.served(V2)
        self.assertIsNone(self.ran(), "installed: not installed again")
        self.drop(V3, does="late")
        self.served(V3)
        self.assertIn("TagPup %s is installed from %s." % (V3, os.path.join(self.tools, deploy.DROP, V3)), self.said)
        self.assertEqual((V1, None), (self.state().get("previous"), self.state().get("drop_not_taken")),
                         "V2 never ran steady: V1 is still the one to go back to")

    def test_a_drop_that_failed_and_was_overtaken_by_an_update_is_no_longer_kept_as_not_installed(self):
        self.version(V1)
        serving.write_current(self.installed, V1)
        self.drop(V2, does="fail")
        self.served(V1)
        self.assertTrue(self.state().get("drop_not_taken"))
        self.version(V3)
        serving.write_current(self.installed, V3)   # the update check took V3 from the channel and switched
        self.served(V3)
        self.assertIsNone(self.state().get("drop_not_taken"))
        self.assertIn("TagPup %s, which the installer dropped, is not installed: TagPup %s, which current.txt names, is "
                      "newer." % (V2, V3), self.said)

    def test_a_drop_after_a_power_cut_mid_switch_keeps_the_version_that_last_came_up_to_go_back_to(self):
        self.version(V1)
        self.version(V2)
        serving.write_current(self.installed, V2)   # the switch wrote current.txt, and the power went
        hosts.Host(self.installed, self.home.root, self.port)._keep(running=V1)
        self.drop(V3)   # the installer run before the next start
        self.served(V3)
        self.assertEqual(V1, self.state().get("previous"), "V2 never came up")

    def test_a_current_txt_naming_nothing_never_puts_an_older_drop_over_a_newer_version(self):
        self.version(V2)   # an update has come since the installer dropped V1
        self.drop(V1)
        self.assertEqual(0, self.host(until=lambda: False).run())
        self.assertIsNone(self.ran(), "nothing installed")
        self.assertIn("names no version", self.state()["stopped"])
        self.assertIn("TagPup %s, which the installer dropped, is not installed: current.txt names no version, and "
                      "TagPup %s, newer, is in %s." % (V1, V2, os.path.join(self.installed, deploy.VERSIONS)), self.said)

    def test_an_install_that_fails_stops_the_host_with_no_version_and_starts_the_one_there_with_one(self):
        self.drop(V1, does="fail")
        self.assertEqual(0, self.host(until=lambda: False).run())
        line = "Nothing was installed: the disk of the environments is full."
        self.assertIn(line, self.state()["stopped"], "its last line, kept for Admin")
        self.assertIsNone(serving.read_current(self.installed))
        self.version(V1)
        serving.write_current(self.installed, V1)
        self.drop(V2, does="fail")
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1)).run()
        kept = self.state()["drop_not_taken"]
        self.assertTrue(kept.startswith("TagPup %s, which the installer dropped, was not installed (it exited with 1)"
                                        % V2) and kept.endswith(line), kept)
        self.assertIsNone(self.state().get("stopped"))

    def test_a_changed_drop_installs_nothing_and_the_reason_is_kept(self):
        """The real install_app.py of the drop: one byte changed, no attestation's bundle, a zip of another release
        under the drop's tag (gh, the tools folder's stand-in, says yes: the bundle proves the workflow, not the tag).
        The child asks its own token: the drop's code is a copy whose token is an account not elevated."""
        drop = os.path.join(self.tools, deploy.DROP, V1)
        not_elevated.copy_code(ROOT, os.path.join(drop, deploy.DROP_CODE))
        lock = LOCK
        ready = self.environment()   # its lock's environment built
        os.makedirs(ready)
        with open(os.path.join(ready, environments.READY), "w", encoding="ascii") as handle:
            handle.write(os.path.basename(ready))
        for case, of, changed, bundle, said in (
                ("one byte changed", V1, True, True, "is not the file its SHA256SUMS names"),
                ("no bundle", V1, False, False, "has no %s beside it" % release.BUNDLE),
                ("another release's zip", BOOTSTRAP, False, True, "the zip is of %s, not of the release %s"
                 % (BOOTSTRAP, V1))):
            with self.subTest(case):
                zip_path = os.path.join(drop, deploy.ZIP % V1)
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
                    archive.writestr(config.VERSION_FILE, of + "\n")
                    archive.writestr(release.MANIFEST, json.dumps({"format": 1, "version": of, "schema": {
                        "latest": schema.LATEST, "baseline": schema.BASELINE}}))
                    archive.writestr("locks/cpu.txt", lock)
                with open(os.path.join(drop, release.SUMS), "w", encoding="utf-8") as handle:
                    handle.write("%s  %s\n" % (release.sha256(zip_path), os.path.basename(zip_path)))
                if changed:
                    with open(zip_path, "r+b") as handle:
                        handle.seek(-3, os.SEEK_END)
                        byte = handle.read(1)
                        handle.seek(-3, os.SEEK_END)
                        handle.write(bytes([byte[0] ^ 1]))
                if bundle:
                    with open(os.path.join(drop, release.BUNDLE), "w", encoding="utf-8") as handle:
                        handle.write("{}\n")
                elif os.path.exists(os.path.join(drop, release.BUNDLE)):
                    os.remove(os.path.join(drop, release.BUNDLE))
                self.assertEqual(0, self.host(until=lambda: False).run())
                self.assertIn(said, self.state()["stopped"])
                self.assertIsNone(serving.read_current(self.installed), "no current.txt")
                self.assertEqual([], [name for name in os.listdir(os.path.join(self.installed, deploy.VERSIONS))]
                                 if os.path.isdir(os.path.join(self.installed, deploy.VERSIONS)) else [], "no version")
        with self.subTest("whole"):   # its environment's Python a stand-in that runs the script it is given
            standin(deploy.python_of(ready), "import runpy, sys\nsys.argv = sys.argv[1:]\n"
                                             "runpy.run_path(sys.argv[0], run_name='__main__')\n")
            self.version(V1, root=os.path.join(self.home.root, "release"))
            unpacked = os.path.join(self.home.root, "release", V1)
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(config.VERSION_FILE, V1 + "\n")
                archive.writestr(release.MANIFEST, json.dumps({"format": 1, "version": V1, "schema": {
                    "latest": schema.LATEST, "baseline": schema.BASELINE}, "locks": {"cpu.txt": os.path.basename(ready)}}))
                for folder, _subfolders, files in os.walk(unpacked):
                    for name in files:
                        path = os.path.join(folder, name)
                        archive.write(path, os.path.relpath(path, unpacked).replace(os.sep, "/"))
            with open(os.path.join(drop, release.SUMS), "w", encoding="utf-8") as handle:
                handle.write("%s  %s\n" % (release.sha256(zip_path), os.path.basename(zip_path)))
            with self.assertRaises(Enough):
                self.host(until=lambda: self.answers(V1)).run()
            self.assertIn("TagPup %s is installed from %s." % (V1, drop), self.said)
            self.assertEqual(V1, serving.read_current(self.installed))

    def test_a_drop_anywhere_but_the_tools_folder_or_named_by_a_variable_is_never_taken(self):
        for where in (self.installed, self.home.root):
            self.drop(V1, where=os.path.join(where, deploy.DROP))
        planted = dict(os.environ, TAGPUP_DROP=os.path.join(self.installed, deploy.DROP),
                       TAGPUP_TOOLS=self.installed)
        self.assertEqual(0, self.host(until=lambda: False, environ=planted).run())
        self.assertIsNone(self.ran(), "nothing installed")
        self.assertIn("names no version", self.state()["stopped"])

    def test_a_machine_json_of_another_repository_or_channel_stops_the_host_before_anything_runs(self):
        self.drop(V1)
        for repo in ("someone-else/tagpup", None):
            with self.subTest(repo):
                with mock.patch.object(processes, "start") as started, mock.patch.object(processes, "run") as ran:
                    self.assertEqual(0, self.host(until=lambda: False, repo=repo).run())
                self.assertEqual([], started.mock_calls + ran.mock_calls, "nothing fetched, installed or started")
                self.assertIn("says releases come from %s, and this service was set up for %s (--repo): nothing was "
                              "fetched or started" % (REPO, repo or "none"), self.state()["stopped"])
        for channel in ("latest", None):   # machine.json's is prerelease: edited after the installer ran
            with self.subTest(channel):
                with mock.patch.object(processes, "start") as started, mock.patch.object(processes, "run") as ran:
                    self.assertEqual(0, self.host(until=lambda: False, channel=channel).run())
                self.assertEqual([], started.mock_calls + ran.mock_calls, "nothing fetched, installed or started")
                self.assertIn("says releases are taken from the channel prerelease, and this service was set up for %s "
                              "(--channel): nothing was fetched or started" % (channel or "none"),
                              self.state()["stopped"])
        self.assertIsNone(self.ran())
        with self.assertRaises(Enough):   # GitHub's names ignore case, and so does the installer's comparison
            self.host(until=lambda: self.answers(V1), repo=REPO.upper()).run()

    def test_the_drop_of_the_version_named_is_installed_again_only_for_what_an_install_mends(self):
        self.drop(V1)
        os.makedirs(self.installed)
        serving.write_current(self.installed, V1)
        self.served(V1)   # its folder gone
        self.assertTrue(any("a repair: its folder %s is missing" % os.path.join(self.installed, deploy.VERSIONS, V1)
                            in line for line in self.said), self.said)
        os.remove(os.path.join(self.home.root, "install-ran.json"))
        os.remove(os.path.join(self.home.root, CHECKED))
        self.served(V1)   # whole: left
        self.assertIsNone(self.ran(), "a whole version is not installed again")
        self.assertEqual([V1], self.checks(), "one --check a start: the start's")
        os.remove(os.path.join(self.environment(), deploy.READY))   # its environment's build ended part-way
        self.served(V1)
        self.assertTrue(any(line.startswith("Installing TagPup %s" % V1) and "a repair: its environment %s is not built"
                            % os.path.basename(self.environment()) in line for line in self.said), self.said)
        self.assertTrue(deploy.ready(self.environment()), "built by the install")
        self.assertIsNone(self.state().get("previous"), "the same version: nothing to roll back to")
        os.remove(os.path.join(self.home.root, "install-ran.json"))
        with open(os.path.join(self.installed, deploy.VERSIONS, V1, "tagpup_web.py"), "w", encoding="utf-8") as handle:
            handle.write("raise SystemExit(3)\n")   # a file of it changed: its --check fails, and take refuses it
        with self.assertRaises(Enough):
            self.host(until=lambda: any("did not start" in line for line in self.said)).run()
        self.assertIsNone(self.ran(), "no install mends a file changed")
        self.assertIn("TagPup %s did not start (its --check exited with 3)." % V1, self.said)

    def test_a_drop_no_newer_than_the_version_rolled_back_from_or_than_current_is_left(self):
        self.version(V1)
        serving.write_current(self.installed, V1)
        hosts.Host(self.installed, self.home.root, self.port)._keep(rolled_back={"from": V2, "to": V1, "why": "..."})
        self.drop(V2)
        self.served(V1)
        self.assertIsNone(self.ran())
        self.assertIn("TagPup %s, which the installer dropped, is not installed: TagPup %s did not start here and was "
                      "rolled back from, and %s is no newer." % (V2, V2, V2), self.said)
        shutil.rmtree(os.path.join(self.tools, deploy.DROP))
        self.drop(BOOTSTRAP)   # older than the version current.txt names: an update has come since
        with self.assertRaises(Enough):
            self.host(until=lambda: self.answers(V1)).run()
        self.assertIsNone(self.ran())
        self.assertIn("TagPup %s, which the installer dropped, is not installed: TagPup %s, which current.txt names, is "
                      "newer." % (BOOTSTRAP, V1), self.said)


if __name__ == "__main__":
    unittest.main()
