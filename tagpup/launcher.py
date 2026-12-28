"""Replacing a running server with the version being launched
(docs/ARCHITECTURE.md, "The installed copy"; docs/findings.md, #726).

TagPup.cmd installs a newer commit, then start tagpup_web.py --open from
it. A server already answering on the port used to be given the page whatever version
it was, and the owner ended old servers by hand to reach the version installed. Now:

- Every server, once its ports are bound, says where it answers in a record per port in
  the user's servers folder (`folder()`: %LOCALAPPDATA%\\TagPup\\servers, or
  TAGPUP_SERVERS), with a token of its own, the launcher's authority to drain it (HEADER).
  The folder is in the user's own profile, so another user's launcher finds no record; and
  the server takes the token only from this machine (tagpup.web.lifecycle).
- A launcher (`make_way`) asks the server answering on its port which version it is
  (GET /api/server). The version being launched: its page is opened. Any other -- older,
  newer, or one run from a checkout (no version) -- is asked to drain with the record's
  token: refused while a Suggest run, an index or the startup migrations run,
  which the launcher waits out, saying so, with the running page opened meanwhile; once
  drained (nothing in flight, nothing running, nothing new taken), it is ended, and the
  launcher serves in its place.
- A server that does not answer /api/server HUNG_TRIES times in a row, HUNG_TIMEOUT each,
  is ended -- only when its record is alive: the same process id and start time, so this
  user's server and no process that reused its id.
- One that answers with no record -- a version from before records, another user's -- is
  not replaced: the launcher says so and opens its page, as before.

Two launches at once (TagPup.cmd clicked twice) both make way; the
ports decide which serves (tagpup.web.app.bind refuses a port in use), and the other opens
the page of the one that won.

An install by hand (scripts/install_app.py --apply) hands the server over itself
(`hand_over`, #795): the server of an earlier version this installed app runs is made way
for as a launch would (the same make_way, opening no page), and the version installed is
started in its place, on its ports, as a process of its own with a hidden console
(`start_server`): an open page says TagPup was updated, and a reload reaches the new
version. The old server is ended before the new one starts -- they share the ports the
pages and bookmarks use, and two servers starting on one library run its migrations at
once -- so first the new version is checked to start at all (`starts`: its tagpup_web.py
--check, every module the server imports and its prerequisite, ffmpeg); and when it does not answer once started, the
old version is started again. A server run from a checkout, one of another installed
folder are left alone.
Two installs at once take turns (HANDOVER_LOCK); the second leaves the server to the first,
which starts the version current.txt names when it starts it.
"""
import http.client
import json
import logging
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from tagpup import config
from tagpup import logs
from tagpup.core import byte_lock
from tagpup.core import dates
from tagpup.core import library as libraries
from tagpup.core import processes

logger = logging.getLogger(__name__)

#: Where the records are, when not the user's own folder (a test's home, a sandbox).
ENV = "TAGPUP_SERVERS"

#: The header a launcher's drain carries the record's token in.
HEADER = "X-TagPup-Launcher"

#: The header every response carries: the version answering, which a page compares with
#: the one that served it (web/common/api.js). A server run from its code folder has no
#: version's name; it says FROM_A_CHECKOUT.
VERSION_HEADER = "X-TagPup-Version"
FROM_A_CHECKOUT = "checkout"

#: What make_way decides: open the page of the server that answers, or serve.
OPEN, SERVE = "open", "serve"

#: How long /api/server has to answer, and how many unanswered in a row mean it hangs
#: (closer together than a background process would: the owner is waiting at the window).
HUNG_TIMEOUT = 20
HUNG_TRIES = 3

#: How long a drain may wait for the requests in flight; how soon a busy server is asked
#: again; how often the launcher says again what it waits for.
DRAIN_SECONDS = 20
RETRY_BUSY = 10
SAY_AGAIN = 300

#: A drain waits for QUIET seconds with no request -- a page in the middle of a save is not
#: cut -- until it has waited QUIET_PATIENCE for one (a page that asks every few seconds
#: never leaves one); then it takes the next moment with nothing in flight.
QUIET = 15
QUIET_PATIENCE = 120

#: A server whose drains have not ended for IDLE_PATIENCE seconds -- no answer, "another drain" -- while its status says
#: no request in flight and nothing running is idle but will not let go: it is ended (owner, 2026-11-19: an install's
#: drain hung 22 minutes on a server reading requests 0, busy []; a server of 2026-11-19 or later ends such a drain
#: drained itself, tagpup.web.lifecycle). One showing work, or not saying, is waited for as before, never ended.
IDLE_PATIENCE = 30

#: Drained, the server takes work again if it has not been ended within LEASE seconds: the
#: launcher ends it within a second, and a window closed in between leaves no server
#: refusing every request (tagpup.web.lifecycle).
LEASE = 20

#: How long an ended server has to let go of its port; how long something that answers on
#: the port without a record (a server starting, before its record) is waited for.
END_WAIT = 30
STARTING_WAIT = 60


#: How the server exits when another already answers on its ports: not a crash.
PORTS_TAKEN = 3

#: How the server exits when a prerequisite is missing (ffmpeg, config.ffmpeg_problem): it started nothing, and
#: says what to install. The server launchers pause on it, so the sentence stays on the screen.
MISSING_PREREQUISITE = 4

#: The size at which a server's console output (an install's logs.STARTED_LOG) is rotated as the
#: next server starts.
CONSOLE_LOG_MAX = 5 * 1024 * 1024


# ---- Small files, and where the app is installed -----------------------------------------

def default_installed():
    """Where scripts/install_app.py installs the app: %LOCALAPPDATA%\\TagPup."""
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "TagPup")


#: How long the last install's hand-over took: beside current.txt, never in folder(), whose clear_stale removes every
#: file that is no living server's.
LAST_HAND_OVER = "last_hand_over.json"


def last_hand_over(installed):
    """The last hand-over an install finished into `installed` (_hand_over): {"at", "seconds", "old", "new"}, `seconds`
    from asking the old server to finish until the new one answered. None before one, or when it cannot be read."""
    return read_json(os.path.join(installed, LAST_HAND_OVER))


def _handed_over(installed, old, new, seconds):
    """Keep how long the hand-over took. A record that cannot be written is logged: the hand-over is done."""
    try:
        write_json(os.path.join(installed, LAST_HAND_OVER),
                   {"at": dates.recorded(), "seconds": round(seconds, 1), "old": old, "new": new})
    except OSError as e:
        logger.warning("Could not keep how long the hand-over took: %s", e)


def read_current(installed):
    """The version current.txt names in the installed app's folder, or None."""
    try:
        with open(os.path.join(installed, "current.txt"), encoding="utf-8") as handle:
            return handle.read().strip() or None
    except OSError:
        return None


def write_current(installed, name):
    """Make `name` the version the installed app's launchers start: current.txt replaced whole, so a reader finds the
    name before or the name after, never part of one. Written only once the version (and a release's environment) is
    ready: scripts/install_app.py's two installs, and U4's host and U5b's switch."""
    current = os.path.join(installed, "current.txt")
    with open(current + ".writing", "w", encoding="utf-8") as handle:
        handle.write(name)
    os.replace(current + ".writing", current)


def console_python(python=None):
    """python.exe beside `python` (or this interpreter): the server's, whose output goes
    to a file."""
    python = python or sys.executable
    folder, name = os.path.split(python)
    if name.lower() == "pythonw.exe" and os.path.exists(os.path.join(folder, "python.exe")):
        return os.path.join(folder, "python.exe")
    return python


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


#: How long a replace or a delete waits for a reader of the file to let go: on Windows a
#: file another process has open cannot be replaced or deleted, and these are read by
#: the launchers and the installer.
READER_WAIT = 5.0


def _while_read(action, path):
    """`action()`, tried again while a reader holds `path` (PermissionError), for up to
    READER_WAIT."""
    deadline = time.monotonic() + READER_WAIT
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def write_json(path, value):
    """Write `value` whole or not at all: a reader never sees half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".writing", "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=1)
    _while_read(lambda: os.replace(path + ".writing", path), path)


def remove(path):
    """Remove `path`: True if it went. One a reader holds past READER_WAIT is left, and
    logged -- never raised."""
    try:
        _while_read(lambda: os.remove(path), path)
        return True
    except FileNotFoundError:
        return False
    except OSError as e:
        logger.error("Could not remove %s (%s); trying again later.", os.path.basename(path), e)
        return False


def folder():
    """The folder the records are in: the user's own (TAGPUP_SERVERS overrides it)."""
    if not os.environ.get(ENV):
        config.refuse_a_test_run_with_no_home()
    return os.environ.get(ENV) or os.path.join(default_installed(), "servers")


def record_path(port):
    return os.path.join(folder(), "%d.json" % int(port))


# ---- The server's side: saying where it answers ------------------------------------------

def say_where(ports, version, token):
    """The server's, once its ports are bound and before it answers: a record per port.
    The records of servers since ended are cleared first: a server ended without stopping
    -- killed, or its machine turned off -- leaves its own."""
    clear_stale()
    found = {"pid": os.getpid(), "started": processes.started(os.getpid()), "ports": dict(ports),
             "version": version, "token": token}
    for port in sorted(set(ports.values())):
        write_json(record_path(port), found)


def forget(ports):
    """The server's, as it stops: its records, and only its own."""
    for port in sorted(set(ports.values())):
        found = read_json(record_path(port))
        if found and found.get("pid") == os.getpid():
            remove(record_path(port))


# ---- Reading them ---------------------------------------------------------------------------

def record(port):
    """The record of the live server that said it answers on `port`, or None: none, or its
    process has ended (a record left by a server ended without stopping)."""
    found = read_json(record_path(port))
    if not processes.recorded_alive(found):
        return None
    if int(port) not in [value for value in (found.get("ports") or {}).values() if isinstance(value, int)]:
        return None
    return found


def clear_stale():
    """Remove each record whose process has ended. How many."""
    removed = 0
    try:
        names = os.listdir(folder())
    except OSError:
        return 0
    for name in names:
        path = os.path.join(folder(), name)
        if name.endswith(".json") and not processes.recorded_alive(read_json(path)) and remove(path):
            removed += 1
    return removed


def running():
    """Every live server with a record: [record], one per process."""
    seen = {}
    try:
        names = sorted(os.listdir(folder()))
    except OSError:
        return []
    for name in names:
        if name.endswith(".json"):
            found = read_json(os.path.join(folder(), name))
            if processes.recorded_alive(found):
                seen.setdefault(found["pid"], found)
    return list(seen.values())


def versions_running():
    """The installed versions a live server runs from: what an install must not remove."""
    return {found["version"] for found in running() if found.get("version")}


# ---- Asking the server ------------------------------------------------------------------------

def ask(port, timeout=None):
    """GET /api/server on `port`: what it says, or None when nothing answers as a TagPup
    server does within `timeout` (HUNG_TIMEOUT)."""
    timeout = HUNG_TIMEOUT if timeout is None else timeout
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/server" % port, timeout=timeout) as reply:
            value = json.loads(reply.read().decode("utf-8"))
    except (OSError, ValueError, http.client.HTTPException):
        # Not HTTP is no answer too: a port reached as it is let go, or a connection to
        # itself -- the request read back as the reply (http.client.BadStatusLine).
        return None
    return value if isinstance(value, dict) and "version" in value else None


def drain(port, token, quiet=QUIET, seconds=None):
    """POST /api/server/drain with the record's token, after `quiet` seconds with no request,
    for LEASE: {"drained": bool, "waiting_for": [...]}, "refused": the status when the server
    refused it, "no_answer" when nothing answered."""
    seconds = DRAIN_SECONDS if seconds is None else seconds
    request = urllib.request.Request(
        "http://127.0.0.1:%d/api/server/drain" % port, method="POST",
        data=json.dumps({"seconds": seconds, "quiet": quiet, "lease": LEASE}).encode("utf-8"),
        headers={"Content-Type": "application/json", HEADER: token or ""})
    try:
        with urllib.request.urlopen(request, timeout=seconds + 30) as reply:
            value = json.loads(reply.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"drained": False, "refused": e.code}
    except (OSError, ValueError, http.client.HTTPException) as e:
        return {"drained": False, "no_answer": str(e) or type(e).__name__}
    return value if isinstance(value, dict) else {"drained": False, "no_answer": "not JSON"}


def end(found, port, answering, wait=END_WAIT, sleep=time.sleep):
    """End the server `found` names, and what it started, once it is drained or hangs --
    only while its record is alive, so never a process that reused its id -- and wait for
    `port` to be let go. True when it is."""
    if processes.recorded_alive(found):
        processes.kill_tree(found["pid"])
    deadline = time.monotonic() + wait
    while processes.recorded_alive(found) or answering(port):
        if time.monotonic() >= deadline:
            return False
        sleep(0.2)
    for each in sorted(set((found.get("ports") or {}).values())):
        left = read_json(record_path(each))
        if left and left.get("pid") == found.get("pid"):
            remove(record_path(each))
    return True


def _name(version):
    return version or "from a checkout"


def answering(port):
    """Is something already answering on `port` on this machine?"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


#: Said where a drain starts (owner, 2026-10-15): a drain sees only this server's own work, never a CLI write (an index, a
#: `sync --apply`, an `embed-photos`, a `retire-photo-vectors --apply`) in another process, and the new version migrates the library as it starts. An update installed while a CLI write runs
#: neither waits for it nor resumes it: the CLI keeps running the old version's folder.
BEFORE_UPDATING = ("Finish a CLI write -- index, sync --apply, embed-photos, retire-photo-vectors -- "
                   "before updating: the running server cannot see them, and the new version "
                   "migrates the library as it starts.")


def make_way(port, version, say, open_page, answering, sleep=time.sleep, clock=time.monotonic, page=True):
    """Before a launcher of `version` serves on `port`: what answers there, if anything,
    and whether to replace it (module doc). (OPEN or SERVE, whether `open_page()` was
    already called: the page of the server answering, opened while it finishes a long job.)
    `say(line)` tells the owner, at the launcher's window. Not `page`: an install's, which
    opens no page and says what it leaves running instead."""
    then = "opening its page" if page else "leaving it running"
    stopping = "closing this window" if page else "stopping this install (Ctrl+C)"
    opened = False
    said, said_at = None, None
    unanswered = 0
    starting_since = None
    #: Since when the drain has waited only for a moment with no request; since when it has not ended otherwise.
    quiet_since = stuck_since = None
    while True:
        if not answering(port):
            return SERVE, opened
        status = ask(port)
        theirs = record(port)
        if status is None:
            if theirs is None:
                # Something holds the port without a record: a server starting (its record
                # comes once it serves), or no TagPup server of this user's.
                starting_since = clock() if starting_since is None else starting_since
                if clock() - starting_since >= STARTING_WAIT:
                    say("Port %d answers, but not as a TagPup server this user started; %s." % (port, then))
                    return OPEN, opened
                sleep(1)
                continue
            unanswered += 1
            if unanswered < HUNG_TRIES:
                say("TagPup %s (process %s) is not answering; asking again (%d of %d)."
                    % (_name(theirs.get("version")), theirs.get("pid"), unanswered, HUNG_TRIES))
                continue
            say("TagPup %s (process %s) has not answered for %d tries of %d s; ending it."
                % (_name(theirs.get("version")), theirs.get("pid"), HUNG_TRIES, HUNG_TIMEOUT))
            if not end(theirs, port, answering, sleep=sleep):
                say("It did not end; %s, on port %d." % (then, port))
                return OPEN, opened
            continue
        unanswered = 0
        starting_since = None
        running_version = status.get("version")
        if running_version == version:
            return OPEN, opened
        if theirs is None or theirs.get("version") != running_version:
            say("TagPup %s answers on port %d and cannot be asked to make way for %s: it was started before "
                "a launch could replace it, or by another user. Close its window (or end it in Task Manager) "
                "and launch again; %s now." % (_name(running_version), port, _name(version), then))
            return OPEN, opened
        if said is None:
            say("TagPup %s is running (process %s); handing over to %s."
                % (_name(running_version), theirs.get("pid"), _name(version)))
            say(BEFORE_UPDATING)
            said, said_at = "", clock()
        patient = quiet_since is not None and clock() - quiet_since >= QUIET_PATIENCE
        answer = drain(port, theirs.get("token"), quiet=0 if patient else QUIET)
        if answer.get("drained"):
            say("TagPup %s finished what it was doing; ending it and starting %s."
                % (_name(running_version), _name(version)))
            if not end(theirs, port, answering, sleep=sleep):
                say("It did not end; %s, on port %d." % (then, port))
                return OPEN, opened
            continue
        if answer.get("refused"):
            say("TagPup %s refused to make way (%s); %s." % (_name(running_version), answer["refused"], then))
            return OPEN, opened
        reasons = answer.get("waiting_for") or ["the server"]
        in_use = not answer.get("no_answer") and all(reason.startswith("a request ") for reason in reasons)
        stuck_since = None if in_use else (clock() if stuck_since is None else stuck_since)
        if stuck_since is not None and clock() - stuck_since >= IDLE_PATIENCE:
            now = ask(port)
            if (now is not None and now.get("taking_work") is False and now.get("requests") == 0
                    and "busy" in now and not now["busy"]):
                say("TagPup %s is idle but would not let go; ending it." % _name(running_version))
                if not end(theirs, port, answering, sleep=sleep):
                    say("It did not end; %s, on port %d." % (then, port))
                    return OPEN, opened
                continue
        if answer.get("no_answer"):
            continue   # asked again: gone (serve), or hanging (counted above)
        if in_use:
            # Someone is using the page: the moment after their last request, or, after
            # QUIET_PATIENCE, the next with nothing in flight.
            quiet_since = clock() if quiet_since is None else quiet_since
            reasons = ["a moment with no request: the app is in use"]
        else:
            quiet_since = None
        waiting = ", ".join(reasons)
        if waiting != said or clock() - said_at >= SAY_AGAIN:
            say("TagPup %s is busy (%s): %s takes over when that ends. It answers meanwhile; %s leaves the "
                "update to the next launch." % (_name(running_version), waiting, _name(version), stopping))
            said, said_at = waiting, clock()
        if not opened:
            open_page()
            opened = True
        sleep(RETRY_BUSY)


# ---- An install's hand-over (#795) -----------------------------------------------------------

#: Held, in the installed app's folder, while an install hands a server over: a second
#: install leaves it to the first, which starts what current.txt names when it starts it.
HANDOVER_LOCK = "handover.lock"

#: How long the check that a version starts at all may take (its tagpup_web.py --check, about
#: 2 s here, 36-41 s under another suite's load); how long a server an install started has
#: to answer as its version: START_MULTIPLE times what that check took, never under
#: START_WAIT (a quiet machine's 2 s would give 20 s) nor over START_CEILING (#807).
CHECK_WAIT = 120
START_WAIT = 120
START_MULTIPLE = 10
START_CEILING = 600
SAY_WAITING = 30

#: What an install does with each server running (`kind_of`).
SAME, CHECKOUT, ELSEWHERE, REPLACE = "same", "checkout", "elsewhere", "replace"


def kind_of(found, installed, current):
    """What an install of `current` into `installed` does with the server `found` names:
    SAME (it runs `current`), CHECKOUT (run from a checkout: a developer's, left to the next launch), ELSEWHERE (a
    version this installed folder does not hold), or REPLACE."""
    version = found.get("version")
    if version == current:
        return SAME
    if not version:
        return CHECKOUT
    if not os.path.isdir(os.path.join(installed, "versions", version)):
        return ELSEWHERE
    return REPLACE


def ports_of(found):
    """The port a record names, as the owner reads it: TagPup's (a record of before the Faces page joined it also names
    TagTuner's, which no server answers now)."""
    return str(_main_port(found))


def _main_port(found):
    ports = found.get("ports") or {}
    return ports.get("tagpup") or sorted(ports.values())[0]


def server_command(python, code, ports):
    """The command line of the server of the code in `code` on the port of `ports` (a record's, {"tagpup": port}),
    opening no page. A record of a server from before the Faces page joined TagPup's also names TagTuner's port,
    "tuner", which the new server does not answer (DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP)."""
    return [console_python(python), os.path.join(code, "tagpup_web.py"), "--open", "none",
            "--tagpup-port", str(int(ports["tagpup"]))]


def _environment(home):
    return dict(os.environ, TAGPUP_HOME=home)


def starts(python, code, home):
    """Does the server of `code` start at all -- does its tagpup_web.py load its start-up
    imports, and find ffmpeg running (its --check)? None when it does, else why not: the last line it
    printed, the sentence that says what to install when ffmpeg is missing."""
    try:
        done = processes.run([console_python(python), os.path.join(code, "tagpup_web.py"), "--check"],
                             cwd=home, env=_environment(home), stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, errors="replace", timeout=CHECK_WAIT)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    if done.returncode == 0:
        return None
    last = [line.strip() for line in (done.stderr or "").splitlines() if line.strip()]
    return "it exited with %s%s" % (done.returncode, ": " + last[-1] if last else "")


def started_log(home):
    """Where a server an install started writes what it prints, in its home's data/logs: its log is
    logs.SERVER_LOG, and this holds what comes before it -- a traceback that stops it starting."""
    return os.path.join(home, config.DATA, "logs", logs.STARTED_LOG)


def start_server(python, code, home, ports):
    """Start the server of `code` on `ports`, `home` its home: a process of its own that
    outlives the install -- a hidden console and a process group of its own
    (tagpup.core.processes), its output in logs.STARTED_LOG -- opening no page. The Popen."""
    log_path = started_log(home)
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    try:   # rotated as each starts
        if os.path.getsize(log_path) > CONSOLE_LOG_MAX:
            os.replace(log_path, log_path + ".1")
    except OSError:
        pass
    with open(log_path, "ab") as output:
        return processes.start(server_command(python, code, ports), own_group=True, cwd=home, env=_environment(home),
                               stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)


def start_wait(checked):
    """How long to wait for a server to answer, when the check that it starts took `checked`
    seconds: START_MULTIPLE times that, between START_WAIT and START_CEILING."""
    return max(START_WAIT, min(START_CEILING, int(START_MULTIPLE * checked)))


class Failed(str):
    """Why a wait ended unanswered. `answers` is the version that answers the port instead
    when one does (a launch took the ports): not a server that failed to start."""
    answers = None


def wait_for(port, version, started, wait=START_WAIT, sleep=time.sleep, clock=time.monotonic, say=None):
    """Wait for `version` to answer on `port`: the server `started` (the Popen of start_server), or one a launch
    started meanwhile. None once it answers, else why
    not -- a `Failed` naming what answers instead, when the server started has exited and
    another version answers: stop at once, nothing is wrong with it (#806). `say` tells the
    owner every SAY_WAITING seconds that it still waits."""
    began = clock()
    deadline, said = began + wait, began
    while True:
        status = ask(port, timeout=5)
        if status is not None and status.get("version") == version:
            return None
        if started.poll() is not None:
            if status is not None:
                why = Failed("it exited with %s, and TagPup %s answers on port %d instead"
                             % (started.poll(), _name(status.get("version")), port))
                why.answers = _name(status.get("version"))
                return why
            if not answering(port):
                return "it exited with %s" % started.poll()
        if clock() >= deadline:
            return "it did not answer in %d s" % wait
        if say is not None and clock() - said >= SAY_WAITING:
            said = clock()
            say("Still waiting for TagPup %s to import and start (%d of %d s)." % (_name(version), clock() - began, wait))
        sleep(0.5)


def has_libraries(home):
    """Does the data folder of `home` hold a library the picker offers (core.library.picker_names,
    the one rule: a .db file without the test prefix)? picker_names offers the default name for
    an empty folder, which is not a library there."""
    try:
        files = os.listdir(os.path.join(home, config.DATA))
    except OSError:
        return False
    return any(name + ".db" in files for name in libraries.picker_names(files, False))


def no_library_said(home):
    """What an install says when `home` holds no library, #816."""
    return ("%s holds no library (no library file in its data folder), so the launchers would start TagPup on "
            "none. Run the install again with --home naming the folder whose data/ holds the libraries "
            "(what TAGPUP_HOME is in the launchers)." % os.path.join(home, config.DATA))


def hand_over(installed, python, home, say, sleep=time.sleep, clock=time.monotonic):
    """After an install into `installed`: hand each server of an earlier version this
    installed app runs over to the version current.txt names (module doc), `home` the new
    one's home. `say(line)` tells the owner, at the install's window. False when a server
    was not handed over: left running (busy and refusing, not this user's), or the new
    version did not start."""
    lock = byte_lock.Lock(os.path.join(installed, HANDOVER_LOCK))
    if not lock.acquire(0):
        say("Another install is handing the running server over; it starts the version installed last.")
        return True
    try:
        current = read_current(installed)
        replacing = [found for found in running() if kind_of(found, installed, current) == REPLACE]
        if replacing and not has_libraries(home):
            # --home defaults to the installer's own folder, a worktree's when an agent runs it:
            # a server started there would show an empty picker where the owner's has libraries.
            say("TagPup %s was left running: %s" % (", ".join(_name(found.get("version")) for found in replacing),
                                                      no_library_said(home)))
            return False
        return all([_hand_over(found, installed, python, home, say, sleep, clock) for found in replacing])
    finally:
        lock.release()


def _hand_over(found, installed, python, home, say, sleep, clock):
    old, ports, port = found.get("version"), dict(found.get("ports") or {}), _main_port(found)
    new = read_current(installed)
    back = os.path.join(installed, "current.txt")
    checking = clock()
    why = starts(python, os.path.join(installed, "versions", new), home)
    checked = clock() - checking
    if why:
        say("TagPup %s does not start (%s), so TagPup %s was left running. The launchers start %s now: run "
            "TagPup.cmd to see why, or write %s in %s to go back." % (new, why, old, new, old, back))
        return False
    started, asked = None, clock()
    try:
        way, _shown = make_way(port, new, say=say, open_page=lambda: None, answering=answering, sleep=sleep,
                               clock=clock, page=False)
        if way == OPEN:
            # Left running (make_way said why), or already the new version: a launch was quicker.
            status = ask(port, timeout=5)
            return bool(status) and status.get("version") == new
        new = read_current(installed) or new   # another install's, since
        started = start_server(python, os.path.join(installed, "versions", new), home, ports)
        wait = start_wait(checked)
        say("Waiting for TagPup %s to import and start (importing alone took %.0f s; up to %d s)."
            % (new, checked, wait))
        why = wait_for(port, new, started, wait=wait, sleep=sleep, clock=clock, say=say)
        if why is None:
            _handed_over(installed, old, new, clock() - asked)
            now = record(port) or {}
            if started.poll() is not None:
                say("TagPup %s answers on port %s (process %s): a launch of it took the ports first, and the server "
                    "this install started stood down. A page left open says TagPup was updated; a reload shows %s."
                    % (new, ports_of(found), now.get("pid"), new))
            else:
                say("TagPup %s answers on port %s (process %s), with no window of its own: a page left open says "
                    "TagPup was updated, and a reload shows %s. The next install or launch of another version "
                    "replaces it." % (new, ports_of(found), now.get("pid"), new))
            return True
        if getattr(why, "answers", None):
            say("TagPup %s did not start here (%s). What answers is left running; nothing else was done. "
                "Install again, or launch TagPup, when you want %s." % (new, why, new))
            return False
        if started.poll() is None:
            processes.kill_tree(started.pid)
        say("TagPup %s did not start (%s); what it said is in %s." % (new, why, started_log(home)))
        started = None
        return _start_again(found, installed, python, home, say, sleep, clock, new, back)
    except KeyboardInterrupt:
        if started is not None and started.poll() is None:
            say("Stopped: TagPup %s was started (process %s) and goes on without this window." % (new, started.pid))
        elif answering(port):
            say("Stopped: TagPup %s still answers on port %s; the next launch of TagPup replaces it."
                % (_name(old), ports_of(found)))
        else:
            say("Stopped: TagPup %s was ended and nothing answers on port %s; start TagPup."
                % (_name(old), ports_of(found)))
        raise


def _start_again(found, installed, python, home, say, sleep, clock, new, back):
    """The new version did not start, and the old was ended: start the old again, so the
    pages answer as they did. False: the hand-over failed either way."""
    old, ports, port = found.get("version"), dict(found.get("ports") or {}), _main_port(found)
    code = os.path.join(installed, "versions", old)
    if answering(port) or not os.path.isfile(os.path.join(code, "tagpup_web.py")):
        say("TagPup %s was not started again (%s). Start TagPup: its window says why %s does not start."
            % (old, "something answers on port %d" % port if answering(port) else "its folder is gone", new))
        return False
    again = start_server(python, code, home, ports)
    why = wait_for(port, old, again, sleep=sleep, clock=clock)
    if why is None:
        # Not "as before": TagPup `new` may have brought the libraries to its schema before it failed, and
        # `old` cannot be run against a migrated library (a version with the newer-library check refuses it; an
        # older one would write it with old rules). Writing `old` in current.txt is therefore no way back (#1042).
        say("Started TagPup %s again (process %s), but its pages may refuse a library that TagPup %s had already "
            "brought up to date. The launchers start %s now: run TagPup.cmd to see why it does not start and start "
            "the newest TagPup. Writing %s in %s does not roll back a library that was updated; for that restore a "
            "snapshot (tagpup_cli.py snapshots list, then snapshots restore <name> --apply)."
            % (old, again.pid, new, new, old, back))
        return False
    if again.poll() is None:
        processes.kill_tree(again.pid)
    say("TagPup %s did not start again either (%s): nothing answers on port %s. Start TagPup."
        % (old, why, ports_of(found)))
    return False
