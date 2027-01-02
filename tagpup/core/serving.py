"""What a TagPup server and the program that started it say to each other, in the standard library alone: the launcher
(tagpup.launcher) and the host (tagpup.deploy.host, which loads no tagpup layer: it runs across updates) both read it.

- how a server exits (the table below), which its starter acts on;
- current.txt, the version an installed folder starts (`read_current`, `write_current`), and the command line of its
  server (`server_command`);
- GET /api/server, which version answers on a port (`ask`, `answering`), and the wait for a server just started to
  answer as its version (`wait_for`), as long as `start_wait` gives from what its --check took;
- a POST to this PC's server (`post`: the launcher's drain, the CLI's commands the server is the one writer of). Each
  is asked through no proxy (LOCAL): HTTP_PROXY, or Windows' own proxy, passes no loopback address by, and would be
  handed a drain token or the phone alerts' topic over plain http.
"""
import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.request

# ---- How a server exits: one table (docs/plans/server-install-and-updates.md, U4) ----------------------------------

#: Another already answers on its ports: not a crash.
PORTS_TAKEN = 3
#: A prerequisite is missing (ffmpeg, config.ffmpeg_problem): it started nothing, and says what to install. The server
#: launchers pause on it, so the sentence stays on the screen.
MISSING_PREREQUISITE = 4
#: The update switched current.txt to a newer version (U5b): the host starts that one, its rollback ready. Not a crash.
START_NEW = 5
#: The host's own: the version it is to start carries another host, copied into its place; the service starts it again.
HOST_CHANGED = 6

#: Set, to anything, in a container alone (the host sets it there, tagpup.deploy.host): a server started with it in a
#: home with no accounts file and no library prints a one-time setup code, and the private address takes the first
#: admin by it (tagpup.services.accounts.mint_setup_code; docs/plans/linux-install.md, "The setup code"). Windows never
#: sets it: the service's stdout is a log file there, and the first admin is made at this PC's door.
CONTAINER = "TAGPUP_CONTAINER"


def in_a_container():
    """Was this server started in a container (CONTAINER)?"""
    return bool(os.environ.get(CONTAINER))


# ---- A container's own network (docs/plans/linux-install.md, "The container"; DECISIONS 2027-01-01) ------------------
# In a container TagPup has a network namespace of its own on the compose project's one network, so no sidecar shares
# its loopback, where this PC's door asks no sign-in. The network and its three addresses are named here once, read by
# the compose file's generator, and never by an argument, an option or an environment value: what a configuration
# carries cannot widen a door. Outside a container none of them is read.

#: The compose project's network, a private /24 outside the ranges Docker, Podman, Kubernetes and Tailscale give out by
#: default and the ones a home router hands out.
CONTAINER_NETWORK = "10.213.47.0/24"
#: TagPup's own address there, the one the remote and public doors listen on (tagpup.web.app.bind_all).
CONTAINER_ADDRESS = "10.213.47.10"
#: The Tailscale sidecar's, the one peer the remote door takes in a container (tagpup.web.security.own_proxy).
TAILNET_SIDECAR = "10.213.47.20"
#: The Funnel sidecar's, the one peer the public door takes in a container.
FUNNEL_SIDECAR = "10.213.47.30"


#: How this PC's own servers are asked: never through a proxy (the module's doc).
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))

#: How long /api/server has to answer (closer together than a background process would: the owner is waiting at the
#: window).
HUNG_TIMEOUT = 20
#: How long a server just started has to answer as its version, at least; how often a wait says it still waits.
START_WAIT = 120
SAY_WAITING = 30
#: How long the check that a version starts at all may take (its tagpup_web.py --check, about 2 s here, 36-41 s under
#: another suite's load); a server just started has START_MULTIPLE times what that check took to answer, never under
#: START_WAIT (a quiet machine's 2 s would give 20 s) nor over START_CEILING (#807). The launcher's install and the
#: host both wait so.
CHECK_WAIT = 120
START_MULTIPLE = 10
START_CEILING = 600
#: How long a server's stop (its tagpup_web.py --stop: the host's, when the service stops or Windows shuts down) may take
#: before the host ends the server itself; WinSW's stop timeout is longer (scripts/install_app.py).
STOP_WAIT = 60


def start_wait(checked):
    """How long to wait for a server to answer, when the check that it starts took `checked`
    seconds: START_MULTIPLE times that, between START_WAIT and START_CEILING."""
    return max(START_WAIT, min(START_CEILING, int(START_MULTIPLE * checked)))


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


def server_command(python, code, port):
    """The command line of the server of the code in `code`, run by `python`, on `port`, opening no page."""
    return [python, os.path.join(code, "tagpup_web.py"), "--open", "none", "--tagpup-port", str(int(port))]


def name_of(version):
    """A version as the owner reads it."""
    return version or "from a checkout"


def ask(port, timeout=None):
    """GET /api/server on `port`: what it says, or None when nothing answers as a TagPup
    server does within `timeout` (HUNG_TIMEOUT)."""
    timeout = HUNG_TIMEOUT if timeout is None else timeout
    try:
        with LOCAL.open("http://127.0.0.1:%d/api/server" % port, timeout=timeout) as reply:
            value = json.loads(reply.read().decode("utf-8"))
    except (OSError, ValueError, http.client.HTTPException):
        # Not HTTP is no answer too: a port reached as it is let go, or a connection to
        # itself -- the request read back as the reply (http.client.BadStatusLine).
        return None
    return value if isinstance(value, dict) and "version" in value else None


def post(port, path, body, headers=None, timeout=None):
    """POST `body` as JSON to `path` of this PC's server on `port`, through no proxy (LOCAL), waiting at most `timeout`
    seconds: (its status, the JSON object it answered, or None). OSError or http.client.HTTPException when nothing
    answered as a server does."""
    request = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method="POST",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers=dict(headers or {}, **{"Content-Type": "application/json"}))
    try:
        with LOCAL.open(request, timeout=timeout) as reply:
            status, raw = reply.status, reply.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    try:
        answer = json.loads(raw)
    except ValueError:
        answer = None
    return status, answer if isinstance(answer, dict) else None


def answering(port):
    """Is something already answering on `port` on this machine?"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


class Failed(str):
    """Why a wait ended unanswered. `answers` is the version that answers the port instead
    when one does (a launch took the ports): not a server that failed to start."""
    answers = None


def wait_for(port, version, started, wait=START_WAIT, sleep=time.sleep, clock=time.monotonic, say=None):
    """Wait for `version` to answer on `port`: the server `started` (the Popen of its start), or one a launch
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
                             % (started.poll(), name_of(status.get("version")), port))
                why.answers = name_of(status.get("version"))
                return why
            if not answering(port):
                return "it exited with %s" % started.poll()
        if clock() >= deadline:
            return "it did not answer in %d s" % wait
        if say is not None and clock() - said >= SAY_WAITING:
            said = clock()
            say("Still waiting for TagPup %s to import and start (%d of %d s)." % (name_of(version), clock() - began, wait))
        sleep(0.5)
