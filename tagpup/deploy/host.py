"""The host: starts the version current.txt names and keeps it running, under the service
(docs/plans/server-install-and-updates.md, U4).

WinSW runs it on the base Python from its own copy in the installed folder: `python -E -s app\\host\\start.py`
(START_PY), which runs the host in the folder `app\\host\\code.txt` names, `app\\host\\<version>\\` holding HOST_FILES
(`put_host`: by scripts/install_app.py --service, and by the host itself when a version brings another host), so a
host is replaced whole by the one write of code.txt. It is the one piece that runs across updates, so it loads the standard library, tagpup.core's processes, serving and dates, and tagpup.deploy's
__init__, never a tagpup layer.

- Run as the system account (LocalSystem: a WinSW service given no account yet), it starts nothing and stops for the
  owner, the reason kept: a server with machine.json's doors would read every file as SYSTEM.
- It starts a version with that version's own --check first, then its server on its port, with an allow-list of
  variables (`environment`): the home, the servers' records and resource records in the installed folder (never the
  user's, so it never finds or drains another TagPup's server), "running under the host", the doors machine.json
  gives, Windows' own, and the programs the server runs by name (uv, gh, ffmpeg: PROGRAMS): a PATH of exactly their
  folders in the tools folder TOOLS records and System32 under SYSTEMROOT, never the user's or the machine's PATH (a
  program run by name is also looked for in the server's own program folder and its current folder, the home, and
  ffmpeg in winget's per-user folders of the service's account, tagpup.config.locate_ffmpeg: folders only that account
  and administrators write), and uv's UV_PYTHON_INSTALL_DIR (the tools folder's UV_PYTHON) and UV_CACHE_DIR (UV_CACHE),
  UV_PYTHON_PREFERENCE only-managed (so uv downloads no Python into the service account's profile); never PYTHON*, nor
  a test's Recycle Bin, Downloads or GPU-lock overrides
  (tagpup.config.own_home_environment, which is for tests). It waits for the server to answer /api/server as that
  version (serving.wait_for) as long as the launcher would: serving.start_wait of what its --check took.
- TOOLS is written whole by the installer alone (`put_tools`: install_app.py --service, given the tools folder
  Install-TagPup.ps1 set administrators-only and unpacked each program's pinned zip into) and read before each start, so the
  installer run again reaches the next server the host starts. A host that finds no TOOLS (an install from before it,
  a by-hand start of a folder --service never set up) starts nothing and stops for the owner, the reason kept; a
  program no longer in its folder (a tool uninstalled) is said, and the server started all the same: what needs it
  says so (the update check on Admin, a --check without ffmpeg).
- A server that ends is started again after a growing wait (FIRST_WAIT doubled up to MOST_WAIT, back to FIRST_WAIT once
  one ran STEADY); one that ends because another answers on its port (serving.PORTS_TAKEN) is waited for alike.
- When the server ends with current.txt naming another version (the update's switch, U5b, exits serving.START_NEW; an
  install by hand), the version before is kept in the state as `previous`, so a reboot mid-update still knows it
  (a host started to find current.txt naming another version than the state's `running`, its server gone -- a power
  cut before it saw the switch's server end -- keeps that `running` as `previous` alike),
  until the new version has run STEADY: one that answers and then ends in its start-up work has not come up. A new
  version that does not come up START_TRIES times in a row (no answer, or an end before STEADY) is rolled back --
  current.txt names `previous` again and it is started -- only when that version's own --check says it opens every
  library (deploy.LIBRARIES_OPEN, D1); else the host stops with the reason kept. Every reason is kept in the state
  (STATE), for Admin; a rollback is said there until a later update has run STEADY, and while it is, the update check
  takes no release as new as the one rolled back from (`rolled_back_from`, tagpup.deploy.updater): it did not come up
  here, and taking it again would roll back again, each round an outage.
- current.txt is read only when nothing runs or the server has ended; a read that fails while the file is there (a
  switch replacing it, a scanner holding it) is tried again, never taken as naming no version.
- Started again after it was killed (WinSW restarts it), it finds the server it started (SERVER: its process id and
  start time) still running and watches it, rather than start another.
- Stopped (WinSW sends Ctrl+C), it asks its server to finish what it is doing (that version's tagpup_web.py --stop,
  which asks until it has or launcher.STOP_DRAIN passes, and says which), ends it when it has not ended within
  serving.STOP_WAIT, and exits.
- A version whose host files are not its own is started by this host first. Once it answers, its host is asked which
  files it is (`host_files`: its --files, isolated, on this Python), they are put beside this host's and code.txt names
  them, and it exits serving.HOST_CHANGED, the server left running: the service starts the new host, which finds it. A
  host that does not run is not taken, said and kept in the state; this one keeps going.
- What is put into HOST is never run there by the one who puts it (`put_host`): the service's account may write HOST,
  and the installer runs as an administrator. The files are proved to run from a copy in the putter's own temporary
  folder, then written into HOST and read back to be those bytes; no write into HOST follows a junction or a link on the
  way (`_folder`).
"""
import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
import time

from tagpup import deploy
from tagpup.core import dates, processes, serving

#: In the installed folder: the host's folder, holding its state (for Admin), the server it started, what the service
#: runs (START) and which folder beside it holds the host's code (CODE).
HOST, STATE, SERVER, START, CODE = "host", "state.json", "server.json", "start.py", "code.txt"
#: In HOST: the tools folder the installer put the programs a server runs in (`put_tools`, `read_tools`).
TOOLS = "tools.json"
#: The programs a server the host starts runs by name, each in its folder of the tools folder TOOLS names (the
#: installer copies them there, scripts/Install-TagPup.ps1, which spells the same folders): uv (a new lock's
#: environment, tagpup.deploy.environments), gh (a release's attestation, tagpup.deploy.release), ffmpeg and ffprobe
#: (tagpup.config.locate_ffmpeg). Programs are only added, never dropped or renamed: an older host reads TOOLS.
PROGRAMS = (("uv", ""), ("gh", "gh"), ("ffmpeg", "ffmpeg"), ("ffprobe", "ffmpeg"))
#: In the tools folder: the Pythons uv installs (UV_PYTHON_INSTALL_DIR), the host's own among them.
UV_PYTHON = "python"
#: uv takes only a Python it installed into UV_PYTHON_INSTALL_DIR, never downloading another (the installer sets it alike
#: for its own run, scripts/Install-TagPup.ps1).
UV_PYTHON_PREFERENCE = "only-managed"
#: In the installed folder: the uv cache of the servers the host starts, which the service's account writes (uv refuses
#: to start on a cache it cannot write), on the disk of the environments (ENVS), so uv links their packages rather than
#: copy them. The installer's own run keeps its cache in its tools folder (scripts/Install-TagPup.ps1).
UV_CACHE = os.path.join("cache", "uv")
#: What the host is, as copied into a folder of HOST: what it imports and nothing else
#: (test_the_host_is_the_files_it_copies, tests/test_the_host_keeps_the_server_running.py, holds it so).
HOST_FILES = ("tagpup/__init__.py", "tagpup/core/__init__.py", "tagpup/core/dates.py", "tagpup/core/processes.py",
              "tagpup/core/serving.py", "tagpup/deploy/__init__.py", "tagpup/deploy/host.py")
#: Windows' own variables, which a Python child needs to run at all; any other is the host's to give.
FROM_WINDOWS = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "USERNAME",
                "USERDOMAIN", "COMPUTERNAME", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
                "ALLUSERSPROFILE", "PUBLIC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES",
                "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "OS")
#: Starts in a row of a new version that did not come up before it is rolled back.
START_TRIES = 3
#: The wait before a start after a failure, doubling up to MOST_WAIT; a server that ran STEADY starts the count again.
FIRST_WAIT, MOST_WAIT, STEADY = 5, 300, 600
#: How often the host looks; how many times a current.txt that is there but cannot be read is tried.
LOOK_EVERY, READ_TRIES = 1.0, 10
NO_LIBRARY_LINE = "it says nothing of the libraries (a version from before TagPup could tell)"
#: The account the host never runs a server as: LocalSystem, a WinSW service's until it is given one.
SYSTEM_SID = "S-1-5-18"
#: What `host_files` runs, isolated (-I: no PYTHON* variable, no user site, nor the folder it runs in on sys.path):
#: the host of the folder given asked which files it is.
FILES_ASK = "import sys; sys.path.insert(0, sys.argv[1]); from tagpup.deploy import host; sys.exit(host.main(['--files']))"
#: START, which the service runs and nothing rewrites but --service: the host in the folder CODE names.
START_PY = '''"""TagPup's host as the service starts it: the host in the folder code.txt beside this names (tagpup.deploy.host)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
with open(os.path.join(HERE, "code.txt"), encoding="utf-8") as handle:
    sys.path.insert(0, os.path.join(HERE, handle.read().strip()))
from tagpup.deploy import host  # noqa: E402

sys.exit(host.main())
'''


def environment(installed, home, machine, tools, environ=None):
    """The variables a server the host starts has, and no other (the module's doc); `tools` the tools folder."""
    environ = os.environ if environ is None else environ
    given = {name: environ[name] for name in FROM_WINDOWS if name in environ}
    given.update({"TAGPUP_HOME": home, "TAGPUP_SERVERS": os.path.join(installed, "servers"),
                  "TAGPUP_RESOURCES": os.path.join(installed, "resources"), deploy.UNDER_HOST: "1"})
    folders = []
    for _name, folder in PROGRAMS:
        if os.path.normpath(os.path.join(tools, folder)) not in folders:
            folders.append(os.path.normpath(os.path.join(tools, folder)))
    given.update({"PATH": os.pathsep.join(folders + [os.path.join(environ["SYSTEMROOT"], "System32")]),
                  "UV_PYTHON_INSTALL_DIR": os.path.join(tools, UV_PYTHON), "UV_PYTHON_PREFERENCE": UV_PYTHON_PREFERENCE,
                  "UV_CACHE_DIR": os.path.join(installed, UV_CACHE)})
    given.update(machine.doors)
    return given


def missing(tools):
    """The programs of PROGRAMS not in their folder of the tools folder `tools`: (name, its folder) each."""
    return [(name, os.path.normpath(os.path.join(tools, folder))) for name, folder in PROGRAMS
            if not os.path.isfile(os.path.join(tools, folder, name + ".exe"))]  # unbounded: a program's folder


def tools_refusal(tools):
    """Why `tools` cannot be recorded as the tools folder (no full path names it, or a program of PROGRAMS is not in its
    folder there), or None: put_tools refuses by it, and install_app.py --service says it before it writes anything."""
    if not tools or not os.path.isabs(tools):
        return "no full path names the tools folder"
    gone = missing(tools)
    return "%s.exe is not in %s" % gone[0] if gone else None


def put_tools(installed, tools):
    """Record for the host of `installed` the tools folder its servers' programs are in (TOOLS, replaced whole). The
    installer's alone (install_app.py --service, given it by Install-TagPup.ps1, which set it and put them there).
    ValueError, nothing written, with `tools_refusal`'s sentence."""
    why = tools_refusal(tools)
    if why:
        raise ValueError(why)
    _replace(installed, os.path.join(installed, HOST, TOOLS), json.dumps({"tools": tools}, indent=1).encode("utf-8"))


def read_tools(installed):
    """(why the record of the tools folder cannot be read, or None; the tools folder, as put_tools writes it)."""
    path = os.path.join(installed, HOST, TOOLS)
    try:
        with open(path, encoding="utf-8") as handle:
            tools = json.load(handle)["tools"]
        if not isinstance(tools, str) or not os.path.isabs(tools):
            raise ValueError("it names no full path")
    except (OSError, ValueError, KeyError, TypeError) as e:
        said = "it is not there" if isinstance(e, FileNotFoundError) else str(e) or type(e).__name__
        return ("%s, where the installer records the folder of the programs the server runs (%s), could not be read "
                "(%s): run the installer again (Install-TagPup.ps1)"
                % (path, ", ".join(name for name, _folder in PROGRAMS), said)), None
    return None, tools


def account_sid():
    """The security identifier of the account this process runs as, as whoami says it."""
    done = processes.run(["whoami", "/user", "/fo", "csv", "/nh"], stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, errors="replace", timeout=30)
    return (done.stdout or "").strip().rsplit(",", 1)[-1].strip().strip('"')


def _folder(installed, folder):
    """Make `folder`, in `installed`, a folder at a time: OSError when `installed` or a folder on the way is a junction
    or a link, which would take the write elsewhere (the service's account, which may write HOST, can make one)."""
    here = installed
    for part in [None] + os.path.relpath(folder, installed).split(os.sep):
        here = here if part is None else os.path.join(here, part)
        try:
            attributes = os.lstat(here).st_file_attributes  # unbounded: the installed folder, not a photo
        except FileNotFoundError:
            os.mkdir(here)
            continue
        if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError("%s is a junction or a link, which a write into the host's folder never follows: remove it, "
                          "then run the installer again" % here)


def _replace(installed, path, data):
    """Write the bytes `data` to `path`, in `installed`, whole: beside it, then one move, no folder on the way a link."""
    _folder(installed, os.path.dirname(path))
    with open(path + ".writing", "wb") as handle:
        handle.write(data)
    os.replace(path + ".writing", path)


def host_code(installed):
    """The folder of the host the service starts: the one HOST's CODE names, or None."""
    try:
        with open(os.path.join(installed, HOST, CODE), encoding="utf-8") as handle:
            name = handle.read().strip()
    except OSError:
        return None
    return os.path.join(installed, HOST, name) if name else None


def host_differs(code, installed):
    """Are the host files of the version at `code` not the ones the service starts? This host's list: a version whose
    list differs has another host.py, which differs."""
    ours = host_code(installed)
    if ours is None:
        return True
    for name in HOST_FILES:
        try:
            with open(os.path.join(code, name), "rb") as theirs, open(os.path.join(ours, name), "rb") as mine:
                if theirs.read() != mine.read():
                    return True
        except FileNotFoundError:
            return True
    return False


def host_files(code):
    """(why the host of the version at `code` does not run on this Python, or None; the files it says it is). It runs
    `code`'s host: only code the caller trusts (a version the host has started; `put_host`'s own copy)."""
    try:
        done = processes.run([sys.executable, "-I", "-c", FILES_ASK, code], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, errors="replace", timeout=serving.CHECK_WAIT)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e) or type(e).__name__, ()
    files = tuple(line.strip() for line in (done.stdout or "").splitlines() if line.strip())
    if done.returncode != 0 or not files:
        last = [line.strip() for line in (done.stderr or "").splitlines() if line.strip()]
        return "its host exited with %s%s" % (done.returncode, ": " + last[-1] if last else ""), ()
    return None, files


def put_host(code, installed, name, files=HOST_FILES):
    """Make the host files `files` of the version `name` at `code` the host the service starts: proved to run from a
    copy of their bytes in this process's own temporary folder, which holds only these files (`host_files`), then
    written into HOST's folder `name`, each replaced whole and read back to be those bytes, then CODE naming it,
    replaced whole (and START written when it is not START_PY): the installer's (--service, from the release it
    verified) and the host's own when a version brings another. What is in HOST is never run here (the module's doc).
    OSError, CODE unchanged, when one cannot be read or written, does not read back, or the copy does not run."""
    taken = {}
    for each in files:
        with open(os.path.join(code, each), "rb") as handle:
            taken[each] = handle.read()
    with tempfile.TemporaryDirectory(prefix="tagpup-host-") as proof:
        for each, data in taken.items():
            os.makedirs(os.path.dirname(os.path.join(proof, each)), exist_ok=True)
            with open(os.path.join(proof, each), "wb") as handle:
                handle.write(data)
        why, _files = host_files(proof)
    if why is not None:
        raise OSError("its files, copied alone, do not run: %s" % why)
    for each, data in taken.items():
        target = os.path.join(installed, HOST, name, each)
        _replace(installed, target, data)
        with open(target, "rb") as handle:
            if handle.read() != data:
                raise OSError("%s does not read back as the bytes of %s" % (target, os.path.join(code, each)))
    start = os.path.join(installed, HOST, START)
    try:
        with open(start, encoding="utf-8") as handle:
            written = handle.read() == START_PY
    except OSError:
        written = False
    if not written:
        _replace(installed, start, START_PY.encode("utf-8"))
    _replace(installed, os.path.join(installed, HOST, CODE), name.encode("utf-8"))


def rolled_back_from(installed):
    """The version the host of `installed` rolled back from (its state's `rolled_back`), until a later update has run
    STEADY; else None. Read only: the update check's, which takes no release as new as it."""
    return (Host(installed, None, None).state().get("rolled_back") or {}).get("from")


class Host:
    """The host of the installed folder `installed`, serving the home `home` on `port` (the module's doc). `python`:
    the Python of a version's code folder (its lock's environment); `output`: where its servers' output goes (the
    host's own, which WinSW writes to its log)."""

    def __init__(self, installed, home, port, environ=None, python=None, output=None, sleep=time.sleep,
                 clock=time.monotonic, say=None):
        self.installed, self.home, self.port = installed, home, port
        self.environ, self.output, self.sleep, self.clock = environ, output, sleep, clock
        self.python = python or self._python
        self.say = say or (lambda line: print("%s %s" % (dates.recorded(), line), flush=True))
        self.server, self.found, self.variant, self.env, self.machine = None, None, None, None, None

    # ---- what the host keeps ---------------------------------------------------------------------------------------

    def _path(self, name):
        return os.path.join(self.installed, HOST, name)

    def _read(self, name):
        try:
            with open(self._path(name), encoding="utf-8") as handle:
                value = json.load(handle)
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, name, value):
        os.makedirs(os.path.dirname(self._path(name)), exist_ok=True)
        with open(self._path(name) + ".writing", "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=1)
        os.replace(self._path(name) + ".writing", self._path(name))

    def state(self):
        """What the host keeps for Admin: `running`, `previous` (the version before an update that has not come up
        yet), `rolled_back` {from, to, why}, `stopped` (why the host stopped for the owner), `at`."""
        return self._read(STATE)

    def _keep(self, **values):
        state = self.state()
        state.update(values, at=dates.recorded())
        self._write(STATE, state)

    def _stop(self, reason):
        """Stop for the owner: the reason kept, and an exit WinSW does not restart."""
        self.say("Stopped: " + reason)
        self._keep(stopped=reason, running=None)
        return 0

    # ---- a version ------------------------------------------------------------------------------------------------

    def _current(self):
        """The version current.txt names; None only when it names none (not there, or empty after READ_TRIES)."""
        for _ in range(READ_TRIES):
            name = serving.read_current(self.installed)
            if name is not None or not os.path.exists(os.path.join(self.installed, "current.txt")):  # unbounded: the installed folder, not a photo
                return name
            self.sleep(LOOK_EVERY)
        return None

    def _code(self, name):
        return os.path.join(self.installed, deploy.VERSIONS, name)

    def _python(self, code):
        with open(os.path.join(code, deploy.LOCKS, self.variant + ".txt"), "rb") as handle:
            lock = handle.read()
        return deploy.python_of(deploy.folder_of(os.path.join(self.installed, deploy.ENVS), lock))

    def _program(self, name, *args):
        """(why `tagpup_web.py <args>` of version `name` failed or None, what it printed)."""
        code = self._code(name)
        try:
            done = processes.run([self.python(code), os.path.join(code, "tagpup_web.py")] + list(args), cwd=self.home,
                                 env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                 errors="replace", timeout=serving.CHECK_WAIT if "--check" in args else serving.STOP_WAIT)
        except (OSError, subprocess.SubprocessError) as e:
            return str(e) or type(e).__name__, ""
        if done.returncode == 0:
            return None, done.stdout or ""
        last = [line.strip() for line in (done.stderr or "").splitlines() if line.strip()]
        return "its %s exited with %s%s" % (args[0], done.returncode, ": " + last[-1] if last else ""), done.stdout or ""

    def _tools(self):
        """Read where the programs a server runs are (TOOLS) and set the variables the next server has from it: None,
        or why it cannot be read. A program no longer in the folder recorded is said."""
        why, tools = read_tools(self.installed)
        if why is not None:
            return why
        for name, folder in missing(tools):
            self.say("%s not found at %s: run the installer again (Install-TagPup.ps1)." % (name, folder))
        self.env = environment(self.installed, self.home, self.machine, tools, self.environ)
        return None

    def _start(self, name):
        """Start version `name` and wait for it to answer: None once it does, else why not (a serving.Failed whose
        `answers` names the version answering instead, when another holds the port)."""
        self.server = None
        checking = self.clock()
        why, _said = self._program(name, "--check")
        checked = self.clock() - checking
        if why:
            return why
        code = self._code(name)
        self.server = processes.start(serving.server_command(self.python(code), code, self.port), own_group=True,
                                      cwd=self.home, env=self.env, stdin=subprocess.DEVNULL, stdout=self.output,
                                      stderr=subprocess.STDOUT)
        self.found = {"pid": self.server.pid, "started": processes.started(self.server.pid), "version": name}
        self._write(SERVER, self.found)
        why = serving.wait_for(self.port, name, self.server, wait=serving.start_wait(checked), sleep=self.sleep,
                               clock=self.clock)
        if why is not None and self.server.poll() is None:
            processes.kill_tree(self.server.pid)
        return why

    def _adopted(self):
        """The version of the server this host started before it was itself ended, when it still runs; else None."""
        found = self._read(SERVER)
        if not processes.recorded_alive(found):
            return None
        self.found = found
        self.say("TagPup %s (process %s), started before, is still running; watching it." % (found["version"],
                                                                                          found["pid"]))
        return found["version"]

    def _ended(self):
        """(Has the server watched ended, its exit code: None while it runs, and for one this host did not start)."""
        if self.server is not None:
            code = self.server.poll()
            return (code is not None, code)
        return (not processes.recorded_alive(self.found), None)

    def _roll_back(self, new, previous, why):
        """Version `new` did not come up after the update from `previous`: current.txt names `previous` again when its
        own --check says it opens every library. None when rolled back, else the host's exit, stopped for the owner."""
        failed, said = self._program(previous, "--check")
        lines = [line.strip() for line in said.splitlines() if line.startswith(deploy.LIBRARIES)]
        if failed or deploy.LIBRARIES_OPEN not in lines:
            return self._stop("TagPup %s did not start (%s), and TagPup %s, the version before it, was not started in "
                              "its place: %s. Install a version that starts." % (
                                  new, why, previous, failed or (lines[-1] if lines else NO_LIBRARY_LINE)))
        serving.write_current(self.installed, previous)
        sentence = ("TagPup %s did not start (%s), so TagPup %s, the version before it, was started again. History "
                    "refuses to undo the changes made with %s until a version as new is installed again."
                    % (new, why, previous, new))
        self.say(sentence)
        self._keep(previous=None, rolled_back={"from": new, "to": previous, "why": sentence})
        return None

    def _took_host(self, name):
        """After version `name` answers: when it brings another host that runs, that host made the one the service
        starts (the module's doc), True; else False, a host that does not run said and kept as `host_not_taken`."""
        code = self._code(name)
        if not host_differs(code, self.installed):
            return False
        why, files = host_files(code)
        if why is None:
            try:
                put_host(code, self.installed, name, files)
            except OSError as e:
                why = str(e)
        if why is not None:
            sentence = "TagPup %s brings a host of its own that was not taken (%s); this host keeps watching it." % (
                name, why)
            self.say(sentence)
            self._keep(host_not_taken=sentence)
            return False
        self.say("TagPup %s brings a host of its own; it takes over watching TagPup %s." % (name, name))
        self._keep(host_not_taken=None)
        return True

    # ---- the host's life ------------------------------------------------------------------------------------------

    def run(self):
        """Start and watch the version current.txt names until stopped: the host's exit code."""
        if account_sid() == SYSTEM_SID:
            return self._stop("the service runs as the system account (LocalSystem), which TagPup's server never runs "
                              "as: give it its own account in Services (the service's Log On), then start it again")
        try:
            machine = deploy.machine(self.home)
        except deploy.MachineError as e:
            return self._stop(str(e))
        self.variant, self.machine = machine.variant, machine
        why = self._tools()
        if why is not None:
            return self._stop(why)
        read = True   # TOOLS is read again before each start but the first
        running = self._adopted()
        kept = self.state()
        previous = kept.get("previous")
        if running is None and previous is None and kept.get("running") not in (None, self._current()):
            previous = kept["running"]   # the switch wrote current.txt and the power went before its server's end
            self._keep(previous=previous)
        tries = failures = 0
        up_since, why = self.clock(), None
        try:
            while True:
                if running is None:
                    current = self._current()
                    if current is None:
                        return self._stop("%s names no version" % os.path.join(self.installed, "current.txt"))
                    if previous and tries >= START_TRIES:
                        stopped = self._roll_back(current, previous, why)
                        if stopped is not None:
                            return stopped
                        previous, tries, failures = None, 0, 0
                        continue
                    why = None if read else self._tools()
                    if why is not None:
                        return self._stop(why)
                    read = False
                    why = self._start(current)
                    if why is None:
                        running, up_since = current, self.clock()
                        self.say("TagPup %s answers on port %d." % (current, self.port))
                        self._keep(running=current, stopped=None)
                        if self._took_host(current):
                            return serving.HOST_CHANGED
                        continue
                    failures += 1
                    taken = getattr(why, "answers", None) or (self.server is not None
                                                             and self.server.poll() == serving.PORTS_TAKEN)
                    tries += 0 if taken else 1
                    self.say("TagPup %s did not start (%s)." % (current, why))
                    self._keep(running=None)
                    if not (previous and tries >= START_TRIES):
                        self.sleep(min(MOST_WAIT, FIRST_WAIT * 2 ** (failures - 1)))
                    continue
                ended, code = self._ended()
                if not ended:
                    if previous and self.clock() - up_since >= STEADY:   # the update has come up
                        previous, tries = None, 0
                        self._keep(previous=None, rolled_back=None)
                    self.sleep(LOOK_EVERY)
                    continue
                now = self._current()
                if now is None:
                    return self._stop("%s names no version" % os.path.join(self.installed, "current.txt"))
                if now != running:   # an update's switch (START_NEW), or an install by hand
                    self.say("TagPup %s ended; current.txt names %s: starting it." % (running, now))
                    # The version to go back to is the last one that came up: an update not yet STEADY is not.
                    previous, running, tries, failures = previous or running, None, 0, 0
                    self._keep(previous=previous, running=None)
                    continue
                steady = self.clock() - up_since >= STEADY
                failures = 1 if steady else failures + 1
                why = "it ended with %s, %d s after it answered" % (code, self.clock() - up_since)
                tries += 1 if previous else 0
                self.say("TagPup %s %s; starting it again." % (running, why))
                running, self.server = None, None
                self._keep(running=None)
                if code != serving.START_NEW and not (previous and tries >= START_TRIES):
                    self.sleep(min(MOST_WAIT, FIRST_WAIT * 2 ** (failures - 1)))
        except KeyboardInterrupt:
            self.stop()
            return 0

    def stop(self):
        """Ask the server this host started (or found) to finish what it is doing and end, and end it when it has not:
        one still starting too."""
        if self.found is None or self._ended()[0]:
            return
        self.say("Stopping: asking TagPup %s to finish what it is doing." % self.found["version"])
        why, said = self._program(self.found["version"], "--stop", "--tagpup-port", str(self.port))
        for line in [line.strip() for line in said.splitlines() if line.strip()] + (["Its stop: " + why] if why else []):
            self.say(line)
        if not self._ended()[0]:
            processes.kill_tree(self.found["pid"])
        self._keep(running=None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--installed", help="the installed folder (app): current.txt, versions, envs")
    parser.add_argument("--home", help="the home: the data folder, holding machine.json")
    parser.add_argument("--port", type=int, help="the port the server answers on")
    parser.add_argument("--files", action="store_true",
                        help="only print the files this host is, one a line: what the host before it copies")
    args = parser.parse_args(argv)
    if args.files:
        print("\n".join(HOST_FILES))
        return 0
    if None in (args.installed, args.home, args.port):
        parser.error("--installed, --home and --port are needed")
    return Host(os.path.abspath(args.installed), os.path.abspath(args.home), args.port).run()


if __name__ == "__main__":
    sys.exit(main())
