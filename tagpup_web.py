"""Start TagPup: one process, on port 8090 (and the remote door's 8091, where a deployment names its hosts).

    .venv/Scripts/python.exe tagpup_web.py --open tagpup
    .venv/Scripts/python.exe tagpup_web.py --open tagpup --reload

Every page is the one app's, the Faces page among them: it was an app of its own, TagTuner, on port 8080, until it
became a page of TagPup's (DECISIONS 2026-12-11, FACES IS A PAGE OF TAGPUP). Started while the server is already
running, this opens the page in the browser and stops: the installer's TagPup.cmd runs it, so double-clicking it twice
reaches the running server rather than a second one. A server of another version -- older, newer, or run from a
checkout -- is asked to finish what it is doing and is replaced (tagpup.launcher): a
long job is waited out, its page opened meanwhile. `--reload` restarts the process when a .py file
is saved, for development only (scripts/reloader.py); the installed copy never changes
under its server.

It says where it answers in a record of its own (tagpup.launcher), lets a launch or an
install drain it before an update (tagpup.web.lifecycle), and exits PORTS_TAKEN when
another server already answers on its ports (tagpup.core.serving's table of exits). Without ffmpeg (a prerequisite, tagpup.config.ffmpeg_problem) it
starts nothing -- no making way, no ports, no migration -- says what to install and exits MISSING_PREREQUISITE;
`--check` asks only that, for an install's check that a version starts, and prints whether this version opens every
library of its home (tagpup.deploy.LIBRARIES_OPEN), which the host asks before it rolls back to it. Started by the host
(the job `updates` registered), it switches to a version the update check staged once it is idle
(tagpup.deploy.updater.Switch) and exits START_NEW, for the host to start that one, within serving.STOP_WAIT
whatever its way out waits for (`ended`). `--stop` asks the
server on its port to finish what it is doing until it has or launcher.STOP_DRAIN passes, ends it and says which: the
host's stop (tagpup.deploy.host). Beside its requests it runs the background tasks
(tagpup.runtime.BACKGROUND): the recurring jobs, letting idle models go, and watching
each library's folders (tagpup.jobs.watching); and it watches its own tree, writing down what it used
(tagpup.jobs.resource_watch, docs/plans/resource-health.md).
"""
import _thread
import argparse
import logging
import os
import secrets
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from tagpup.core import math_threads  # noqa: E402

math_threads.use(math_threads.WORKING)   # first: before anything loads numpy (tagpup.core.math_threads)

from tagpup import config as tagpup_config  # noqa: E402
from tagpup import deploy  # noqa: E402
from tagpup import launcher  # noqa: E402
from tagpup import logs  # noqa: E402
from tagpup import resource_records  # noqa: E402
from tagpup.core import processes, resources, serving  # noqa: E402
from tagpup.core import library as libraries  # noqa: E402
from tagpup.core.library import Library  # noqa: E402
from tagpup import runtime as runtimes  # noqa: E402
from tagpup.jobs import gather_fetch as fetch_job  # noqa: E402
from tagpup.deploy import release as releases  # noqa: E402
from tagpup.deploy import updater  # noqa: E402
from tagpup.runtime import Runtime  # noqa: E402
from tagpup.services import job_runs as recorded_runs  # noqa: E402
from tagpup.services import libraries as library_actions  # noqa: E402
from tagpup.services import accounts, public_door  # noqa: E402
from tagpup.web import app as web  # noqa: E402
from tagpup.web import auth  # noqa: E402
from tagpup.web import security  # noqa: E402
from tagpup.web.lifecycle import Lifecycle  # noqa: E402

logger = logging.getLogger("tagpup_web")

#: The port TagPup answers on, as it always has.
PORT = 8090
#: The remote door's port (docs/plans/logins-roles-and-public-access.md, "Two doors"): bound on this PC's loopback only,
#: for a proxy on this PC, and only when TAGPUP_REMOTE_HOSTS names the hosts it is reached by.
REMOTE_PORT = 8091
#: The public door's port: the remote door with the admin a contributor (tagpup.services.accounts.PUBLIC_DOOR), for a proxy open to
#: the internet (Tailscale Funnel, a tunnel); bound with the remote door, on this PC's loopback only.
PUBLIC_PORT = 8092

#: The reloader's environment variables: `_CHILD` marks the process holding the
#: server, `_RELOADED` a restart.
RELOADER = "TAGPUP_WEB_RELOADED"

#: How many times a launcher makes way and tries to bind, and how long between: another
#: launch may take the ports first, or an ended server still be letting them go.
BIND_TRIES = 20
BIND_RETRY_SECONDS = 1.0


def page_url(port):
    return "http://localhost:%d/" % port


def answering(port):
    """Is something already answering on `port` on this machine? (tagpup.core.serving's, which an install asks too.)"""
    return serving.answering(port)


def libraries_line(home):
    """What --check says of the libraries of `home` (tagpup.deploy.LIBRARIES): whether this version opens every one,
    through schema.opens (tagpup.deploy.release.refused_here); one that cannot be read is said, never taken as open."""
    try:
        refused = releases.refused_here(home)
    except releases.ReleaseRefused as e:
        return deploy.LIBRARIES + str(e)
    if not refused:
        return deploy.LIBRARIES_OPEN
    return deploy.LIBRARIES + ", ".join("%s is %s" % (name, why) for name, why in sorted(refused.items()))


def open_page(url):
    """Open `url` in the browser once, from the process that serves.

    The reloader runs a parent supervisor and a child; the child is the one with the
    server. A guard on the restart flag alone opened a tab from each, since neither
    has it on a first start (tests/test_browser_opens_once.py). `serving` means "I am
    the server" -- with the reloader, its child; without it, this process, which
    main() marks as the child for that reason. `restarting` means "this is a restart,
    they already have a tab open".

    Handed to the desktop's shell: explorer.exe gives the address to the Explorer already running and ends, so the
    browser it opens is no child of the server -- whose watch counts its own tree, and would count a browser's dozens
    of processes and its handles as the server's (tagpup.jobs.resource_watch).
    """
    serving = bool(os.environ.get("TAGPUP_WEB_RELOADED_CHILD"))
    restarting = bool(os.environ.get("TAGPUP_WEB_RELOADED"))
    if serving and not restarting:
        processes.start(["explorer.exe", url], what="browser")


def release(sockets):
    """Close the sockets bound for a server that does not serve after all (an early return), so
    a process that goes on -- a test calling main() -- does not hold the ports."""
    for sock in sockets or []:
        sock.close()


def tell(line):
    """Say `line` at the launcher's window and log it (logs.tell)."""
    logs.tell(logger, line)


def public_address_looks():
    """What the resource watch looks at the public address by (tagpup.jobs.resource_watch): its name, asked only where
    a remote door answers it, and whether the owner closed it."""
    return {"public_name": lambda: security.public_host() if security.public_is_remote() else None,
            "public_closed": lambda: public_door.closed(tagpup_config.data_dir())}


def served_libraries(startup=None):
    """The libraries the server serves at start: the startup library, or else each one in
    the data folder (tagpup.runtime.home_libraries; none in a new home). They are brought
    up to date, and of the models they name the warm-up loads the one set most of them
    share (tagpup.runtime.Runtime.warm_up)."""
    if startup is not None:
        return [startup]
    return runtimes.home_libraries()


def say_setup_code(data_folder, door_address):
    """A container's first start: the setup code for its first admin minted (accounts.mint_setup_code) and printed, the
    one line holding it, to stdout alone -- never through logging, whose file the Activity page serves and backups hold.
    Why none was minted is said at stdout too, and logged (tell): in a container stdout is all its owner reads before
    an admin exists; nothing of a code in it."""
    code, why = accounts.mint_setup_code(data_folder, door_address)
    if code is not None:
        print(accounts.setup_code_said(code, door_address), flush=True)
    elif why is not None:
        tell(why)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tagpup-port", type=int, default=PORT)
    parser.add_argument("--tagpup-remote-port", type=int, default=REMOTE_PORT)
    parser.add_argument("--tagpup-public-port", type=int, default=PUBLIC_PORT)
    parser.add_argument("--db", default=None,
                        help="serve this library (a name in the data folder, or a path) to a URL naming "
                             "none, making it if it is missing: for a sandbox or a test. Normally none: a "
                             "page is reached by its library's URL, and the browser remembers the last one "
                             "(docs/findings.md, #100).")
    parser.add_argument("--open", choices=("tagpup", "none"), default="none",
                        help="open TagPup's page in the browser once the server answers")
    parser.add_argument("--reload", action="store_true", help="restart when a .py file is saved (development)")
    parser.add_argument("--release-models-after", type=float, metavar="MINUTES",
                        default=runtimes.RELEASE_MODELS_AFTER_MINUTES,
                        help="let the models go when none has been used for this long; the next Suggest loads "
                             "them again; 0 keeps them (default: %(default)s)")
    parser.add_argument("--warm-up", action="store_true",
                        help="load the models at start, for a first Suggest that does not wait for them. "
                             "Off by default: they load when Suggest or indexing first needs them (about 15 s), "
                             "and sit on the graphics card only while they are used")
    parser.add_argument("--installed", default=None,
                        help="the installed app's folder, which the launchers name (kept so they need no change)")
    parser.add_argument("--check", action="store_true",
                        help="only check that the server could start: its start-up imports load and ffmpeg runs; "
                             "exits %d with what to install when ffmpeg does not run; prints whether this version "
                             "opens every library of the home" % serving.MISSING_PREREQUISITE)
    parser.add_argument("--stop", action="store_true",
                        help="only ask the server on --tagpup-port (its record in this user's servers folder) to "
                             "finish what it is doing, then end it, saying whether it had: the host's stop")
    args = parser.parse_args(argv)

    if args.check:
        problem = tagpup_config.ffmpeg_problem()
        if problem:
            print(problem, file=sys.stderr, flush=True)
            return serving.MISSING_PREREQUISITE
        print(libraries_line(tagpup_config.home()), flush=True)
        return 0
    if args.stop:
        found = launcher.record(args.tagpup_port)
        if found is None:
            print("No TagPup server of this user's answers on port %d." % args.tagpup_port, flush=True)
            return 0
        _drained, ended = launcher.stop(found, args.tagpup_port, answering, say=lambda line: print(line, flush=True))
        return 0 if ended else 1

    # Without the reloader this process is the server, which is what the child flag
    # means; setting it here lets the log and the browser ask one question either way.
    if not args.reload:
        os.environ[RELOADER + "_CHILD"] = "1"

    # The serving process writes the log; the reloader's supervisor only restarts it,
    # and two processes rotating one file fail on Windows.
    if os.environ.get(RELOADER + "_CHILD"):
        logger.info("Logging to %s", logs.to_file(logs.SERVER_PROGRAM))

    # A name both doors answer would let a tunnel pointed at the local door in with no sign-in: nothing is started, before
    # making way, so a server already running stays.
    both = security.both_doors()
    if both:
        tell("Not started: %s is named for both this PC and a private or public address, in TAGPUP_ALLOWED_HOSTS and "
             "TAGPUP_REMOTE_HOSTS; name it in one."
             % ", ".join(both))
        logger.error("Not started: %s named for both doors.", ", ".join(both))
        return 2

    # ffmpeg is a prerequisite of the server (owner, 2026-11-06): without it nothing is started -- before making way,
    # so a new version without it never drains the old server -- and the window says what to install.
    problem = tagpup_config.ffmpeg_problem()
    if problem:
        tell("Not started: " + problem)
        logger.error("Not started: %s", problem)
        return serving.MISSING_PREREQUISITE

    if os.environ.get(RELOADER + "_CHILD"):
        # The runs' logs kept to the last few of each library and kind, as the server starts (DECISIONS 2026-10-28).
        runtimes.retire_run_logs()

    # The launcher's record names the ports by app (tagpup.launcher.say_where), as it did when there were two.
    ports = {"tagpup": args.tagpup_port}
    # The remote door only where a deployment names the hosts a proxy reaches it by; said once, so a door that does
    # not answer is not a mystery.
    # The public door beside it, never on a domain controller (owner, linux-install Q14: only the tailnet door there):
    # not bound, so a Funnel or proxy pointed at its port finds nothing, whatever names the variables give.
    remote_ports = [args.tagpup_remote_port] if security.remote_hosts() else []
    controller = deploy.domain_controller()
    public_ports = [args.tagpup_public_port] if remote_ports and not controller else []
    if os.environ.get(RELOADER + "_CHILD"):
        logger.info("The remote door: %s", ("port %d, the public door (the admin a contributor) port %d"
                                            % (remote_ports[0], public_ports[0]) if public_ports else
                                            "port %d, the public door not bound: this machine is a domain controller"
                                            % remote_ports[0]) if remote_ports
                    else "not bound, TAGPUP_REMOTE_HOSTS is not set")
    version = tagpup_config.code_version()
    sockets = None
    opened = False
    if args.open != "none":
        # What answers on the port: this version's server (its page is opened), or another
        # version's, which makes way (tagpup.launcher). Then the ports, bound before anything
        # else is started: a launch that loses them to another opens the winner's page.
        url = page_url(args.tagpup_port)
        for _attempt in range(BIND_TRIES):
            way, shown = launcher.make_way(args.tagpup_port, version, say=tell,
                                           open_page=lambda: open_page(url), answering=answering)
            opened = opened or shown
            if way == launcher.OPEN:
                if not opened:
                    open_page(url)
                return 0
            if args.reload:
                break   # the reloader's child binds, in serve()
            try:
                sockets = web.bind_all([args.tagpup_port], remote=remote_ports + public_ports)
                break
            except OSError as e:
                tell("The ports are not free yet (%s); trying again." % e)
                time.sleep(BIND_RETRY_SECONDS)
        else:
            logger.error("Could not bind port %d after %d tries; see the lines above.", args.tagpup_port, BIND_TRIES)
            return 1
    if sockets is None and (not args.reload or os.environ.get(RELOADER + "_CHILD")):
        # No launcher makes way (a server an install starts, a
        # sandbox's, the reloader's child -- not its parent, which only restarts it): the ports are still bound first, before a migration, the folder watcher or
        # any model is started, so a start that loses them -- a launch took them while an
        # install waited out a job -- exits at once having begun nothing (docs/findings.md, #805).
        try:
            sockets = web.bind_all([args.tagpup_port], remote=remote_ports + public_ports)
        except OSError as e:
            logger.warning("The ports are held by another server (%s); this one is not started.", e)
            return serving.PORTS_TAKEN

    if args.reload:
        from reloader import start_reloader_thread
        start_reloader_thread(RELOADER)

    startup = None
    if args.db:
        db_path = args.db if os.path.isabs(args.db) else tagpup_config.library_path(libraries.file_name_for(args.db))
        if not os.path.exists(db_path):
            logger.info("No library at %s; making one.", db_path)
            made = library_actions.create(db_path)
            if made.refused:
                # A name the library-name rule refuses makes nothing; serving it would
                # answer every request against a library that is not there.
                logger.error("Could not make a library at %s: %s", db_path, made.refused)
                release(sockets)
                return 2
        startup = Library(db_path)
    # The process's models, one per set of settings a library names, given to the app of each door;
    # one set warmed on a thread of their own -- the startup library's, or the one most
    # libraries in the data folder share -- never a library held open (#99) -- and let go
    # after they have gone unused for a while.
    idle = args.release_models_after * 60 if args.release_models_after and args.release_models_after > 0 else None
    # It keeps its models between runs -- with 0, for good -- and gives them up, with its
    # turn on the graphics card, when another process waits for it (tagpup.ml.gpu, #774).
    runtime = Runtime(idle_after=idle, keep_models=True)
    # A change of photo files a kill left half done is settled on a thread, not in the request that opens its library.
    runtimes.settle_on_a_thread()
    # Held files no gathering's candidate wants (a crash between a release and its removal left them) removed beside the
    # serving.
    runtimes.sweep_holding()
    # What runs beside the requests (tagpup.runtime.BACKGROUND): the recurring jobs --
    # snapshots -- of every library in the data folder, in the
    # process that runs them (none a test started), and letting idle models go
    # (docs/ARCHITECTURE.md, phase 8).
    background = runtimes.background(runtime)
    # A launcher of another version drains this server with the token in its record
    # (tagpup.launcher), written once it serves.
    launch_token = secrets.token_hex(16)
    lifecycle = Lifecycle(version=version, background=background, launcher_token=launch_token, runtime=runtime)
    # Where the update check runs (a server the host started, tagpup.runtime.host_jobs), the switch to what it staged,
    # once idle; its end ends the serve as Ctrl+C at the window does (Waitress closes in its own thread, serve returns).
    runner = background.task(runtimes.RECURRING_JOBS)
    switch = (updater.Switch(updater.installed_of(), tagpup_config.home(), version, drain=lifecycle.drain_unattended,
                             resume=lifecycle.resume, ending=lifecycle.end_drained, end=_thread.interrupt_main)
              if runner is not None and runner.registry.get(recorded_runs.UPDATES) is not None else None)
    apps = {args.tagpup_port: web.create_app(startup=startup, runtime=runtime, lifecycle=lifecycle)}
    apps.update({port: web.create_app(startup=startup, runtime=runtime, lifecycle=lifecycle, door=security.REMOTE_DOOR)
                 for port in remote_ports})
    apps.update({port: web.create_app(startup=startup, runtime=runtime, lifecycle=lifecycle, door=security.REMOTE_DOOR,
                                      public=True) for port in public_ports})
    # Each library's migrations now, beside the serving, not in the first request (#661); a drain
    # waits for them (Lifecycle.long_work, #664).
    # A library passed over by the Unknown Faces build ahead while it was migrated is asked when its migration ends, and
    # its gatherings' candidates a drain or a crash left never settled (a guest's drop) are settled then.
    def brought_up_to_date(library):
        runtime.grids_ahead.ask(library)
        fetch_job.FETCHER.settle_left(tagpup_config.data_dir(), library)
    library_actions.bring_up_to_date_in_background(served_libraries(startup), then=brought_up_to_date)
    if args.warm_up and not os.environ.get("TAGPUP_WEB_NO_WARMUP"):
        runtime.warm_up_in_background(served_libraries(startup))
    # Its own tree watched and written down (tagpup.jobs.resource_watch): the layer `prod` installed, `dev` from a
    # checkout; the ports it bound are its own, any other its tree listens on is said; the servers of the registry are
    # what the development layer's sweep keeps, where the home is a checkout.
    if runtimes.watches_resources():
        home = tagpup_config.home()
        checkout = home if os.path.exists(os.path.join(home, ".git")) else None
        # Its records are named by the local door's port as bound (the first socket bind_all binds; port 0 chosen).
        source = sockets[0].getsockname()[1] if sockets else args.tagpup_port
        background.add(runtimes.RESOURCE_WATCH, runtimes.resource_watch(
            runtime, resource_records.Writer(resources.PROD if version else resources.DEV, source),
            ports=sorted({sock.getsockname()[1] for sock in sockets}) if sockets else sorted(apps),
            work=lambda: ([(work.kind, work.library) for work in lifecycle.under_way()]
                          + [(name, None) for name in background.busy()]),
            kept=lambda: {record["pid"]: "a server of the registry" for record in launcher.running()},
            sweep_writer=resource_records.Writer(resources.DEV, "sweep") if checkout else None, checkout=checkout,
            related=[(home, "home"), (ROOT, "code"), (launcher.default_installed(), "installed")],
            runners=lambda: recorded_runs.owners_running(served_libraries(startup)),
            disks=runtimes.watched_disks(tagpup_config.data_dir()), **public_address_looks()))
    background.start()
    # A public address found closed is closed again (its phone alert told by the sender just started, if anything was
    # left): a close a crash cut after its switch file leaves no session opened there signed in.
    public_door.settle(tagpup_config.data_dir())
    if os.environ.get(RELOADER + "_CHILD"):
        # A container's first start prints the setup code its private address takes the first admin by; a restart
        # replaces it (docs/plans/linux-install.md, "The setup code").
        say_setup_code(tagpup_config.data_dir(), auth.private_address() if remote_ports else None)

    def ready():
        launcher.say_where(ports, version, launch_token)
        if switch is not None:
            switch.start()
        # Not again when the page of the server it replaced was opened while it waited:
        # that page says it was updated (web/common/api.js).
        if args.open != "none" and not opened:
            open_page(page_url(args.tagpup_port))
    try:
        web.serve(apps, ready=ready, sockets=sockets)
    finally:
        if switch is not None:
            switch.stop()
        release(sockets)   # waitress closed them when it served; a serve that returned early did not
        background.stop()
        launcher.forget(ports)
    return serving.START_NEW if switch is not None and switch.switched else 0


def ended(code, wait=serving.STOP_WAIT):
    """Exit with `code`. A server that switched (START_NEW) ends within `wait` seconds whatever its way out waits for:
    the interpreter's exit waits for every thread that is not a daemon (a run's end still being written to a library
    that does not answer, job_runs.RunEnd), and the host only waits for the process, no version serving meanwhile."""
    if code == serving.START_NEW:
        timer = threading.Timer(wait, os._exit, (code,))
        timer.daemon = True
        timer.start()
    sys.exit(code)


if __name__ == "__main__":
    ended(main())
