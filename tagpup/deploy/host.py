"""The host: starts the version current.txt names and keeps it running, under the service
(docs/plans/server-install-and-updates.md, U4 and "The service installs itself").

WinSW runs it on the base Python from the tools folder, which only administrators write: `python -E -s
<Tools>\\host\\start.py` (START_PY), beside it HOST_FILES in the folder `<Tools>\\host\\code.txt` names, both written by
the installer alone from the release it verified (`put_bootstrap`: scripts/install_app.py --service). That copy
refuses every account but the service's before it opens anything in the installed folder or starts a program
(`bootstrap`, account.refusal), then runs the newer of its own host and the installed folder's (in a container its own
alone: the app volume is written by the uid the server runs as): the folder
`app\\host\\code.txt` names, which the host puts there itself, as the service's account, when a version brings another
host (`put_host`), so a host is replaced whole by the one write of a code.txt. It is the one piece that runs across
updates, so it loads the standard library, tagpup.core's processes, serving and dates, and tagpup.deploy's __init__,
never a tagpup layer; its arguments are only added, never dropped or renamed: the newer host reads the XML an older
installer wrote.

- It runs on an allow-list of its own token (tagpup.deploy.account's `refusal`, whose facts `token_facts` asks of
  Windows in-process: the user SID, and whether Administrators is enabled in it): as the service's own account, the virtual account whose SID the
  XML names (`service_sid`: NT SERVICE\\TagPup's); or, in a tools folder the installer marked -NoService (NO_SERVICE:
  the desktop rehearsal's), as an account of this machine or a domain with Administrators not enabled, a window not
  elevated. LocalSystem, LocalService and NetworkService (both of these hold SeImpersonate: no boundary from SYSTEM),
  an elevated administrator and any other account are refused, said in WinSW's log, with an exit WinSW does not
  restart: a server with machine.json's doors would read every file as that account.
- At a start, before anything is fetched or started, machine.json's repository and channel must be the ones the XML
  names (--repo, --channel): one of another repository (a home holding another machine's file) would have every release
  verified as that repository's, and another channel would take releases the installer was not asked for, so the host
  stops, said. A home with no machine_roots.json is said: its server maps no root until the owner copies it.
- At a start with nothing running, the release the installer dropped is installed (`Host._take_drop`): found only in
  the tools folder the XML names (`<Tools>\\drop\\<tag>`, deploy.DROP), never in the installed folder, the home or by a
  variable; taken when it is newer than the version current.txt names and not as new as the one rolled back from
  (`rolled_back_from`, the update check's gate; in a container the drop is the image's own release, below which no
  version starts, so it is taken whatever the gate says: a new image is a new environment for it); when current.txt
  names none, only when no newer version is in
  `versions` (an update has come since the installer ran: an older release is never put back unasked); of the version
  current.txt names, only for what an install mends (a repair, `Host._mends`): its folder gone, or its environment
  not built (an envs folder removed, machine.json's variant changed, a build ended part-way; in a container the
  environment is the image's, which no install mends). A version with a file changed is no install's to mend
  (`release.take` refuses a folder that is not its zip's unpack): on Windows it is started, and its --check says why;
  in a container it is refused at its start (below). A drop left is said when it is older than the version current.txt names, and what an
  earlier one that failed kept (`drop_not_taken`) is cleared. It is installed by that release's own verified code,
  `install_app.py --release <zip> --tag <tag>` on the host's Python (one that fails stops a container's host, said,
  when current.txt names a version older than it: that version is below the image's floor), isolated, never --local-build
  (`install_command`), with the servers' variables: as an update installs one (tagpup.deploy.install: the zip's hash
  and attestation, held to the drop's tag, each library of the home judged, its environment, its --check), and only
  then does current.txt name it: current.txt naming it after the install ended, however it ended (a stop, an end
  after the write), is what says it was installed. What it says is written to `host\\install.log`. One that fails
  with no version installed stops the host with its last line kept; with one, that is said and kept
  (`drop_not_taken`), and the version current.txt names is started. A stop during it ends its tree: the next start
  installs it again, unless current.txt already names it. Installed over another version, the version to roll back
  to is kept as `previous`, as after an update's switch: the one before, or the one a switch cut short by a power cut
  left there (inferred before the drop is taken).
- It starts a version with that version's own --check first, then its server on its port, with an allow-list of
  variables (`environment`): the home, the servers' records and resource records in the installed folder (never the
  user's, so it never finds or drains another TagPup's server), "running under the host", the doors machine.json
  gives, Windows' own, and the programs the server runs by name (uv, gh, ffmpeg: PROGRAMS): a PATH of exactly their
  folders in the tools folder the XML names (--tools) and System32 under SYSTEMROOT, never the user's or the machine's PATH (a
  program run by name is also looked for in the server's own program folder and its current folder, the home, and
  ffmpeg in winget's per-user folders of the service's account, tagpup.config.locate_ffmpeg: folders only that account
  and administrators write), and uv's UV_PYTHON_INSTALL_DIR (the tools folder's UV_PYTHON) and UV_CACHE_DIR (UV_CACHE),
  UV_PYTHON_PREFERENCE only-managed (so uv downloads no Python into the service account's profile), and TEMP, TMP and
  GH_CONFIG_DIR in the installed folder (TEMP, GH_CONFIG: the service's account's own, never the temporary profile's
  Windows gives a virtual account), and the key its secrets are sealed by, the installer's (KEY_VARIABLE:
  <tools>\\key\\tagpup-key, tagpup.core.sealing); never PYTHON*, nor a test's Recycle Bin, Downloads or GPU-lock overrides
  (tagpup.config.own_home_environment, which is for tests). It waits for the server to answer /api/server as that
  version (serving.wait_for) as long as the launcher would: serving.start_wait of what its --check took.
- Off Windows the host runs only in TagPup's container (IN_A_CONTAINER; docs/plans/linux-install.md, "The container"),
  where its server's variables are an allow-list alike: PATH the tools folder's program folders and /usr/bin:/bin
  (POSIX_PATH), HOME in the installed folder (the image's root is read-only), HF_HOME and TORCH_HOME in the models
  volume (MODELS, read-only to the servers) with HF_HUB_OFFLINE set, so a server asks the Hub nothing and writes nothing
  there, LANG and TZ (FROM_POSIX), and serving.CONTAINER, set by this host alone; never LD_* nor PYTHON*, but the two it
  sets itself: PYTHONDONTWRITEBYTECODE (below) and PYTHONNOUSERSITE (HOME is in the app volume, so a user site there
  would run at every start, outside the check, whatever way the image's Python was made). A machine.json
  giving TAGPUP_ALLOWED_HOSTS stops it, said: the local door answers the container's own loopback alone, with no
  sign-in, and the sidecar reaches the remote door by TAGPUP_REMOTE_HOSTS' names (security.refusal refuses them at
  the local door). Stopped for the owner -- refused at its start, or any reason `Host._stop` keeps -- it stays up,
  idle, until the container is stopped (`stay_stopped`): an exit would have the runtime's `restart: unless-stopped`
  start it again and say the reason again, each round. It hears SIGINT, the image's STOPSIGNAL, as KeyboardInterrupt
  (`hear_the_stop`), as it hears WinSW's Ctrl+C.
- In a container the app volume is written by the uid the server runs as (the updater installs there), so what a
  process running as that uid wrote there would run at the next start. The host that runs is the image's alone (a
  version's host is never taken, nor the volume's run by `bootstrap`: a new host comes with a new image); the servers
  run on the image's Python environment (attestation.Image's `python`, PYTHONDONTWRITEBYTECODE set by the host, so no
  .pyc is written beside a version's files); and the first thing a start and a rollback do is check the version
  (`Host._refused`: the bytecode a Python the host did not start wrote removed, said, attestation.without_bytecode;
  then tagpup.deploy.attestation's `refusal`: no older than the image's release, its kept zip verified by
  gh offline against the image's trust root, every file that zip's member and no other, its lock the image's). A
  version refused is said in a sentence and never tried again: the version before it (`previous`) is started, itself
  checked, or with none the host stops, said with the way out for the kind of refusal (`way_out`). The check stops persistence across a restart through a version's
  files; the model files the servers load are not in the app volume but in the models volume (MODELS), which the
  servers' uid cannot write and the compose file's models step holds to their pins at each `docker compose up`
  (attestation's doc).
- The tools folder is the one the XML names (--tools), which Install-TagPup.ps1 set administrators-only and unpacked
  each program's pinned zip into; nothing in the installed folder names it. A program no longer in its folder (a tool
  uninstalled) is said, and the server started all the same: what needs it says so (the update check on Admin, a
  --check without ffmpeg).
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
- A version whose host files are not the running host's, and newer than the tools folder's host (start.py would run no
  other: a host may so stay newer than the server it watches, after a rollback), is started by this host first. Once it
  answers, its host is asked which
  files it is (`host_files`: its --files, isolated, on this Python), they are written into the installed folder's
  HOST, proved to run from there, and its code.txt names them (`put_host`), and it exits serving.HOST_CHANGED, the
  server left running: the service starts the newer host, which finds it. A host that does not run is not taken, said
  and kept in the state; this one keeps going. Nothing in the installed folder is written or run by an administrator:
  it is the service's account's alone.
"""
import argparse
import hashlib
import json
import os
import signal
import struct
import subprocess
import sys
import time

from tagpup import deploy
from tagpup.core import dates, processes, serving
from tagpup.deploy import account, attestation

#: In the installed folder: the host's folder, holding its state (for Admin), the server it started, and which folder
#: beside it holds the host a version brought (CODE). In the tools folder, a folder of the same name: what the service
#: runs (START) and its own CODE.
HOST, STATE, SERVER, START, CODE = "host", "state.json", "server.json", "start.py", "code.txt"
#: The code folder of the host that is running: what a version's host is compared with (`host_differs`).
RUNNING = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: In the tools folder: the service's folder (WinSW's exe and its XML), and in it the mark of an install made with
#: -NoService (the installer's elevated run alone may write there): a desktop rehearsal, the host run in a window.
SERVICE, NO_SERVICE = "service", "no-service"
#: The programs a server the host starts runs by name, each in its folder of the tools folder the XML names (the
#: installer copies them there, scripts/Install-TagPup.ps1, which spells the same folders): uv (a new lock's
#: environment, tagpup.deploy.environments), gh (a release's attestation, tagpup.deploy.release), ffmpeg and ffprobe
#: (tagpup.config.locate_ffmpeg). Programs are only added, never dropped or renamed: a host reads them by its own list.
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
#: In the installed folder: the TEMP and TMP of the servers the host starts, and gh's config folder (GH_CONFIG_DIR).
TEMP, GH_CONFIG = "temp", os.path.join("config", "gh")
#: In the installed folder's HOST: what the last install from a drop said.
INSTALL_LOG = "install.log"
#: The longest an install from a drop is waited for: its environment's build is bounded at an hour
#: (environments.BUILD_SECONDS) and its other steps at minutes each; past it, its tree is ended as at a stop.
INSTALL_MOST = 2 * 3600
#: What the host is, as copied into a folder of HOST: what it imports and nothing else
#: (test_the_host_is_the_files_it_copies, tests/test_the_host_keeps_the_server_running.py, holds it so).
HOST_FILES = ("tagpup/__init__.py", "tagpup/core/__init__.py", "tagpup/core/dates.py", "tagpup/core/processes.py",
              "tagpup/core/serving.py", "tagpup/core/mounts.py", "tagpup/core/paths.py", "tagpup/deploy/__init__.py",
              "tagpup/deploy/account.py", "tagpup/deploy/attestation.py", "tagpup/deploy/host.py")
#: Windows' own variables, which a Python child needs to run at all; any other is the host's to give.
FROM_WINDOWS = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "USERPROFILE", "USERNAME", "USERDOMAIN",
                "COMPUTERNAME", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "ALLUSERSPROFILE",
                "PUBLIC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES",
                "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "OS")
#: Off Windows the host runs only in TagPup's container (the module's doc; owner: "Id want an appcontainer").
IN_A_CONTAINER = not account.WINDOWS
#: A container's own variables a server is given from the host's: its language and its time zone.
FROM_POSIX = ("LANG", "TZ")
#: The system's program folders a container's server has on PATH, after the tools folder's.
POSIX_PATH = ("/usr/bin", "/bin")
#: In the installed folder, in a container: the servers' HOME; the image's root is read-only.
SERVER_HOME = "home"
#: In a container, the models volume's mount point (deploy/container/compose.py's MODELS), read-only to the servers and
#: filled at each `docker compose up` by the models step (tagpup.ml.models_folder): its folders HF_HOME and TORCH_HOME,
#: models_folder.HOMES' (deploy imports no ml: tests/test_the_container_is_defined_safely.py holds them equal).
MODELS = "/var/lib/tagpup/models"
MODEL_HOMES = {"HF_HOME": "huggingface", "TORCH_HOME": "torch"}
#: The door variable a container refuses (deploy.DOOR_VARIABLES): the names the local door would answer besides its
#: loopback's, with no sign-in.
ALLOWED_HOSTS = "TAGPUP_ALLOWED_HOSTS"
#: The way out a container's stop names when a version is refused with none before it (docs/CONTAINER.md, "When a start
#: refuses"): an empty app volume installs the image's release. The same image pulled again changes nothing.
FROM_THE_IMAGE = ("To start from the image's release, the home kept: docker compose down, docker volume rm tagpup_app, "
                  "docker compose up -d")
#: How a container takes another image (docs/CONTAINER.md, "What the image is, and what updates it").
ANOTHER_IMAGE = "download its compose file (docs/CONTAINER.md), then docker compose up -d"
#: How long the host of a container, stopped for the owner, sleeps between looks: it only waits to be stopped.
IDLE_LOOK = 3600
#: Starts in a row of a new version that did not come up before it is rolled back.
START_TRIES = 3
#: The wait before a start after a failure, doubling up to MOST_WAIT; a server that ran STEADY starts the count again.
FIRST_WAIT, MOST_WAIT, STEADY = 5, 300, 600
#: How often the host looks; how many times a current.txt that is there but cannot be read is tried.
LOOK_EVERY, READ_TRIES = 1.0, 10
NO_LIBRARY_LINE = "it says nothing of the libraries (a version from before TagPup could tell)"
#: What `host_files` runs, isolated (-I: no PYTHON* variable, no user site, nor the folder it runs in on sys.path) and
#: writing no bytecode beside the files it asks (-B): the host of the folder given asked which files it is.
FILES_ASK = "import sys; sys.path.insert(0, sys.argv[1]); from tagpup.deploy import host; sys.exit(host.main(['--files']))"
#: START, which the service runs and nothing writes but the installer (`put_bootstrap`): the host in the folder CODE
#: names refuses, or runs the newer of it and the installed folder's (`bootstrap`).
START_PY = '''"""TagPup's host as the service starts it (tagpup.deploy.host.bootstrap): the host in the folder code.txt beside
this names refuses every account but the service's before anything in the installed folder is opened, then the newer
of it and the installed folder's host runs."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
with open(os.path.join(HERE, "code.txt"), encoding="utf-8") as handle:
    OWN = os.path.join(HERE, handle.read().strip())
sys.path.insert(0, OWN)
from tagpup.deploy import host  # noqa: E402

CODE = host.bootstrap(HERE, sys.argv[1:])
if CODE is None:
    host.stay_stopped()   # in a container, idle until stopped
    sys.exit(0)   # refused, and said: an exit WinSW does not restart
if CODE != OWN:   # the installed folder's host is newer: it is imported in this one's place
    for name in [name for name in sys.modules if name == "tagpup" or name.startswith("tagpup.")]:
        del sys.modules[name]
    sys.path[0] = CODE
    from tagpup.deploy import host  # noqa: E402,F811
sys.exit(host.main(sys.argv[1:]))
'''


class Refusal(attestation.Reason):
    """Why a version is not started: it is refused at its start (a container's), which no try again mends; its `kind`
    is the check's."""


def way_out(container, kind, new, new_kind=None):
    """The way out a stop names when TagPup `new` did not start and no version was started in its place. `kind`: the
    check's (attestation.Reason) for the version refused last, None for one not refused (its --check failed).
    `new_kind`: in a roll-back, the kind `new` itself was refused as, None when it was not refused."""
    if not container:
        return "Install a version that starts."
    # `new`'s own remedy is the nearer one: a newer image or a file to put right starts it whatever the version before
    # lacks, and an empty app volume mends its files only when the image's release is newer than the one before.
    if new_kind and (new_kind != attestation.DIFFERS or kind == attestation.BELOW):
        kind = new_kind
    if kind == attestation.DIFFERS:
        return FROM_THE_IMAGE
    if kind == attestation.BELOW:   # an empty app volume installs the image's release, which may be `new`
        return ("This image's release is newer than it, and may be the one that did not start: take an image of a "
                "release newer than TagPup %s: %s" % (new, ANOTHER_IMAGE))
    if kind == attestation.LOCK_DIFFERS:   # the refusal names it: pull the new image
        return ""
    if kind == attestation.UNREADABLE:
        return "Once that is put right, restart the container: docker compose restart tagpup"
    # not "as new as": `new`'s own image installs nothing over the folder of `new` that is there (`_mends`)
    return "To start again, take an image of a release newer than TagPup %s: %s" % (new, ANOTHER_IMAGE)


def _said(line):
    print("%s %s" % (dates.recorded(), line), flush=True)


def environment(installed, home, machine, tools, environ=None, container=IN_A_CONTAINER):
    """The variables a server the host starts has, and no other (the module's doc); `tools` the tools folder.
    `container`: the container's arm (IN_A_CONTAINER), else Windows'."""
    environ = os.environ if environ is None else environ
    given = {name: environ[name] for name in (FROM_POSIX if container else FROM_WINDOWS) if name in environ}
    given.update({"TAGPUP_HOME": home, "TAGPUP_SERVERS": os.path.join(installed, "servers"),
                  "TAGPUP_RESOURCES": os.path.join(installed, "resources"), deploy.UNDER_HOST: "1",
                  "TEMP": os.path.join(installed, TEMP), "TMP": os.path.join(installed, TEMP),
                  "GH_CONFIG_DIR": os.path.join(installed, GH_CONFIG)})
    folders = []
    for _name, folder in PROGRAMS:
        if os.path.normpath(os.path.join(tools, folder)) not in folders:
            folders.append(os.path.normpath(os.path.join(tools, folder)))
    system = list(POSIX_PATH) if container else [os.path.join(environ["SYSTEMROOT"], "System32")]
    given.update({"PATH": os.pathsep.join(folders + system),
                  "UV_PYTHON_INSTALL_DIR": os.path.join(tools, UV_PYTHON), "UV_PYTHON_PREFERENCE": UV_PYTHON_PREFERENCE,
                  "UV_CACHE_DIR": os.path.join(installed, UV_CACHE)})
    if not container:   # the server's key, the installer's (a container's is its compose secret, sealing.KEY_FILE),
        # and the tools folder, whose trust folder an install verifies a release against (tagpup.deploy.install.trust)
        given[deploy.KEY_VARIABLE] = os.path.join(tools, deploy.KEY_FOLDER, deploy.KEY_NAME)
        given[deploy.TOOLS_VARIABLE] = tools
    if container:   # no bytecode beside a version's files: its start removes what another Python wrote
        given.update({"HOME": os.path.join(installed, SERVER_HOME), serving.CONTAINER: "1", "HF_HUB_OFFLINE": "1",
                      "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"})
        given.update({name: MODELS + "/" + below for name, below in MODEL_HOMES.items()})
    given.update(machine.doors)
    return given


def hear_the_stop():
    """Off Windows, hear SIGINT -- the container's stop, the image's STOPSIGNAL -- as KeyboardInterrupt, as WinSW's
    Ctrl+C is heard, even in a process started with it ignored (Python leaves an ignored SIGINT ignored)."""
    if not account.WINDOWS:
        signal.signal(signal.SIGINT, signal.default_int_handler)


def stay_stopped(container=IN_A_CONTAINER, sleep=time.sleep, say=_said):
    """The host stopped for the owner, its reason said: in a container, stay up, idle, until stopped (KeyboardInterrupt),
    so the runtime does not start it again to say the reason again (the module's doc); elsewhere return at once: WinSW
    does not restart the host's exit."""
    if not container:
        return
    try:   # a stop heard while it is said is the stop too
        say("TagPup stays stopped until its container is stopped or restarted, once what stopped it is put right.")
        while True:
            sleep(IDLE_LOOK)
    except KeyboardInterrupt:
        return


def missing(tools):
    """The programs of PROGRAMS not in their folder of the tools folder `tools`: (name, its folder) each."""
    return [(name, os.path.normpath(os.path.join(tools, folder))) for name, folder in PROGRAMS
            if not os.path.isfile(os.path.join(tools, folder, deploy.program_file(name)))]  # unbounded: a program's folder


def tools_refusal(tools):
    """Why `tools` cannot be the tools folder the XML names (no full path names it, or a program of PROGRAMS is not in
    its folder there), or None: install_app.py --service says it before it writes anything."""
    if not tools or not os.path.isabs(tools):
        return "no full path names the tools folder"
    gone = missing(tools)
    return "%s is not in %s" % (deploy.program_file(gone[0][0]), gone[0][1]) if gone else None


def service_sid(name):
    """The SID of the virtual account of the service `name` (NT SERVICE\\<name>), as Windows derives it and `sc.exe
    showsid` prints it: S-1-5-80- and the five little-endian words of the SHA-1 of the name in capitals, in UTF-16LE.
    The installer computes it for the XML; the host runs only as it."""
    words = struct.unpack("<5I", hashlib.sha1(name.upper().encode("utf-16-le")).digest())
    return account.VIRTUAL_ACCOUNT + "-".join(str(word) for word in words)


def bootstrap(here, argv, facts=None):
    """START's, from the host folder `here` of the tools folder (the module's doc): the code folder of the host to run
    -- the installed folder's when its CODE names a newer version than `here`'s, else `here`'s own -- or None, refused
    by the account judge (tagpup.deploy.account) and said, nothing in the installed folder opened and no program
    started. `facts`: on Windows the token's (account.WindowsFacts), else the
    process's (account.PosixFacts, the installed folder and the home judged), read by the judge (`token_facts`,
    `posix_facts`) unless a test gives them: GitHub's runner is an elevated administrator."""
    hear_the_stop()
    args = _arguments(argv)
    if account.WINDOWS:
        marked = os.path.isfile(os.path.join(os.path.dirname(here), SERVICE, NO_SERVICE))  # unbounded: the tools folder
        why = account.refusal(account.token_facts() if facts is None else facts, args.service_sid, marked)
    else:
        why = account.posix_refusal(account.posix_facts((args.installed, args.home)) if facts is None else facts)
    if why is not None:
        print("%s Refused: %s." % (dates.recorded(), why), flush=True)
        return None
    own, own_code = host_in(here)
    if IN_A_CONTAINER:   # the image's host alone: the app volume is written by the uid the server runs as
        return own_code
    name, code = host_in(os.path.join(args.installed, HOST))
    return code if code is not None and deploy.newer(name, own) else own_code


def _replace(path, data):
    """Write the bytes `data` to `path` whole: beside it, then one move."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".writing", "wb") as handle:
        handle.write(data)
    os.replace(path + ".writing", path)


def host_in(folder):
    """(the version the host folder `folder`'s CODE names, its code folder there), or (None, None) when it names none."""
    try:
        with open(os.path.join(folder, CODE), encoding="utf-8") as handle:
            name = handle.read().strip()
    except OSError:
        return None, None
    return (name, os.path.join(folder, name)) if name else (None, None)


def host_differs(code, running):
    """Are the host files of the version at `code` not those of the host at `running`, the one that runs? This host's
    list: a version whose list differs has another host.py, which differs."""
    for name in HOST_FILES:
        try:
            with open(os.path.join(code, name), "rb") as theirs, open(os.path.join(running, name), "rb") as mine:
                if theirs.read() != mine.read():
                    return True
        except FileNotFoundError:
            return True
    return False


def host_files(code):
    """(why the host of the version at `code` does not run on this Python, or None; the files it says it is). It runs
    `code`'s host: only code the caller trusts (a version the host has started; the copy `put_host` just wrote)."""
    try:
        done = processes.run([sys.executable, "-I", "-B", "-c", FILES_ASK, code], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, errors="replace", timeout=serving.CHECK_WAIT)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e) or type(e).__name__, ()
    files = tuple(line.strip() for line in (done.stdout or "").splitlines() if line.strip())
    if done.returncode != 0 or not files:
        last = [line.strip() for line in (done.stderr or "").splitlines() if line.strip()]
        return "its host exited with %s%s" % (done.returncode, ": " + last[-1] if last else ""), ()
    return None, files


def put_host(code, folder, name, files=HOST_FILES):
    """Make the host files `files` of the version `name` at `code` the host of the host folder `folder`: each written
    whole into its folder `name`, that copy proved to run where it was written (`host_files`), then CODE naming it,
    replaced whole. The host's own into the installed folder's HOST, as the service's account, when a version brings
    another (`Host._took_host`); the installer's into the tools folder's (`put_bootstrap`). OSError, CODE unchanged,
    when one cannot be read or written or the copy does not run."""
    for each in files:
        with open(os.path.join(code, each), "rb") as handle:
            _replace(os.path.join(folder, name, each), handle.read())
    why, _files = host_files(os.path.join(folder, name))
    if why is not None:
        raise OSError("its files, copied, do not run: %s" % why)
    _replace(os.path.join(folder, CODE), name.encode("utf-8"))


def put_bootstrap(code, tools, name):
    """The installer's alone (scripts/install_app.py --service, from the release it verified at `code`, the version
    `name`): the host the service starts, its files and START, into the tools folder `tools`' HOST. OSError as
    `put_host`."""
    put_host(code, os.path.join(tools, HOST), name)
    _replace(os.path.join(tools, HOST, START), START_PY.encode("utf-8"))


def install_command(python, drop, tag, installed, home):
    """What the host runs to install the release `tag` dropped at `drop`: that release's own verified code's
    install_app.py --release on `python` (the host's own, the tools folder's, which the XML names), isolated (-I: no
    PYTHON* variable, no user site, nor the script's folder first on sys.path), writing UTF-8 whatever the console's
    code page (-X utf8: INSTALL_LOG is read so, and a path no code page holds is printed, not an error), the zip held
    to the drop's tag; never --local-build, so its attestation is checked as a download's is."""
    return [python, "-I", "-X", "utf8", os.path.join(drop, deploy.DROP_CODE, "scripts", "install_app.py"), "--release",
            os.path.join(drop, deploy.ZIP % tag), "--tag", tag, "--to", installed, "--home", home, "--apply"]


def _last_line(path):
    """The last line of the file at `path` that says something, or None."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = [line.strip() for line in handle if line.strip()]
    return lines[-1] if lines else None


def rolled_back_from(installed):
    """The version the host of `installed` rolled back from (its state's `rolled_back`), until a later update has run
    STEADY; else None. Read only: the update check's, which takes no release as new as it."""
    return (Host(installed, None, None).state().get("rolled_back") or {}).get("from")


class Host:
    """The host of the installed folder `installed`, serving the home `home` on `port` (the module's doc). `python`:
    the Python of a version's code folder (its lock's environment); `output`: where its servers' output goes (the
    host's own, which WinSW writes to its log); `tools`: the tools folder the XML names; `repo`: the repository the
    XML names (--repo), `channel` its --channel; `base`: the Python a drop is installed on, the host's own unless a
    test gives another; `container`: whether it lives as a container's host (IN_A_CONTAINER: stopped, it stays up idle;
    it refuses TAGPUP_ALLOWED_HOSTS; it checks a version before it starts it, takes no version's host and runs the
    servers on the image's Python), its server's variables being this platform's (`environment`) whatever a test gives;
    `image`: what the image holds (attestation.IMAGE unless a test gives another)."""

    def __init__(self, installed, home, port, tools=None, environ=None, python=None, output=None, sleep=time.sleep,
                 clock=time.monotonic, say=None, repo=None, base=None, channel=None, container=IN_A_CONTAINER,
                 image=None):
        self.installed, self.home, self.port, self.tools, self.repo = installed, home, port, tools, repo
        self.channel, self.container, self.image = channel, container, image or attestation.IMAGE
        self.base = base or sys.executable
        self.environ, self.output, self.sleep, self.clock = environ, output, sleep, clock
        self.python = python or self._python
        self.say = say or _said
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
        """Stop for the owner: the reason kept, and an exit WinSW does not restart; in a container, once stopped
        (`stay_stopped`)."""
        self.say("Stopped: " + reason)
        self._keep(stopped=reason, running=None)
        stay_stopped(self.container, self.sleep, self.say)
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

    def _environment_of(self, code):
        """The folder of the environment of machine.json's variant's lock of the version at `code`. OSError."""
        with open(os.path.join(code, deploy.LOCKS, deploy.lock_name(self.variant)), "rb") as handle:
            lock = handle.read()
        return deploy.folder_of(os.path.join(self.installed, deploy.ENVS), lock)

    def _python(self, code):
        return self.image.python if self.container else deploy.python_of(self._environment_of(code))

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

    def _environment(self):
        """Set the variables the servers have (`environment`) and make their TEMP and gh's config folder; a program
        not in its folder of the tools folder is said."""
        for name, folder in missing(self.tools):
            self.say("%s not found at %s: %s." % (name, folder, "pull TagPup's image again" if IN_A_CONTAINER
                                                  else "run the installer again (Install-TagPup.ps1)"))
        self.env = environment(self.installed, self.home, self.machine, self.tools, self.environ)
        for folder in (TEMP, GH_CONFIG) + ((SERVER_HOME,) if IN_A_CONTAINER else ()):
            os.makedirs(os.path.join(self.installed, folder), exist_ok=True)

    def _start(self, name):
        """Start version `name` and wait for it to answer: None once it does, else why not (a serving.Failed whose
        `answers` names the version answering instead, when another holds the port; a Refusal, in a container, when the
        version is refused, nothing started)."""
        self.server = None
        refused = self._refused(name)
        if refused:
            return refused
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

    def _refused(self, name):
        """In a container, why version `name` is not started (attestation.refusal), a Refusal; else None."""
        if not self.container:
            return None
        removed, why = attestation.without_bytecode(self._code(name))
        if removed:
            self.say("TagPup %s: %d bytecode folder%s (%s) a Python the host did not start wrote beside its files %s "
                     "removed before its check." % (name, removed, "s" if removed > 1 else "", attestation.BYTECODE,
                                                    "were" if removed > 1 else "was"))
        why = why or attestation.refusal(self.installed, name, self.variant, self._drop(), self.image, self.env)
        return Refusal("TagPup %s is refused at its start: %s" % (name, why), why.kind) if why else None

    def _roll_back(self, new, previous, why):
        """Version `new` did not come up after the update from `previous`, or was refused: current.txt names `previous`
        again when it is not refused itself and its own --check says it opens every library. None when rolled back,
        else the host's exit, stopped for the owner."""
        failed, said = self._refused(previous), ""
        if not failed:
            failed, said = self._program(previous, "--check")
        lines = [line.strip() for line in said.splitlines() if line.startswith(deploy.LIBRARIES)]
        if failed or deploy.LIBRARIES_OPEN not in lines:
            stopped = "TagPup %s did not start (%s), and TagPup %s, the version before it, was not started in its " \
                      "place: %s. %s" % (new, why, previous, failed or (lines[-1] if lines else NO_LIBRARY_LINE),
                                         way_out(self.container, getattr(failed, "kind", None), new,
                                                 getattr(why, "kind", None)))
            return self._stop(stopped.rstrip())
        serving.write_current(self.installed, previous)
        sentence = ("TagPup %s did not start (%s), so TagPup %s, the version before it, was started again. History "
                    "refuses to undo the changes made with %s until a version as new is installed again."
                    % (new, why, previous, new))
        self.say(sentence)
        self._keep(previous=None, rolled_back={"from": new, "to": previous, "why": sentence})
        return None

    def _took_host(self, name):
        """After version `name` answers: when it brings another host that start.py would run (`bootstrap`: newer than
        the tools folder's) and that runs, that host made the one the service starts (the module's doc), True; else
        False, a host that does not run said and kept as `host_not_taken`."""
        code = self._code(name)
        own = host_in(os.path.join(self.tools, HOST))[0]
        if self.container or not (deploy.newer(name, own or "") and host_differs(code, RUNNING)):   # the image's host
            return False
        why, files = host_files(code)
        if why is None:
            try:
                put_host(code, os.path.join(self.installed, HOST), name, files)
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

    # ---- the installer's drop -------------------------------------------------------------------------------------

    def _drop(self):
        """(the tag, the folder) of the newest release dropped in the tools folder the XML names, or None when it holds
        none. Only there: never the installed folder, the home or a variable."""
        folder = os.path.join(self.tools, deploy.DROP)
        try:
            tags = sorted(name for name in os.listdir(folder) if deploy.VERSION_NAME.match(name))  # unbounded: the tools folder
        except FileNotFoundError:
            return None
        return (tags[-1], os.path.join(folder, tags[-1])) if tags else None

    def _newest_installed(self):
        """The newest version with a folder in `versions`, or None."""
        try:
            names = sorted(name for name in os.listdir(os.path.join(self.installed, deploy.VERSIONS))  # unbounded: the installed folder
                           if deploy.VERSION_NAME.match(name))
        except FileNotFoundError:
            return None
        return names[-1] if names else None

    def _mends(self, name):
        """What an install of version `name` again mends (the module's doc): "a repair: ..." when its folder is gone or
        the environment of machine.json's variant is not built, else None. No --check: the start runs that, once."""
        code = self._code(name)
        if not os.path.isdir(code):   # unbounded: the installed folder, not a photo
            return "a repair: its folder %s is missing" % code
        if self.container:   # the image's environment: no install mends it
            return None
        try:
            folder = self._environment_of(code)
            if deploy.ready(folder):
                return None
        except (OSError, ValueError):   # no lock of the variant, or a mark held for a moment: no install mends it
            return None
        return "a repair: its environment %s is not built" % os.path.basename(folder)

    def _wanted(self, tag, current):
        """Why the drop `tag` is installed over the version `current` names, or None when it is left (the module's
        doc), said when it is left for the rollback, for a newer version installed, or as older than `current`."""
        if current is None:
            there = self._newest_installed()
            if there is not None and deploy.newer(there, tag):
                self.say("TagPup %s, which the installer dropped, is not installed: current.txt names no version, and "
                         "TagPup %s, newer, is in %s." % (tag, there, os.path.join(self.installed, deploy.VERSIONS)))
                return None
        if current is None or deploy.newer(tag, current):
            failed = rolled_back_from(self.installed)   # the update check's gate, read as it reads it
            if failed and not deploy.newer(tag, failed) and self.container:   # the image's floor: nothing older starts
                return ("newer than %s, and the release this image holds: taken though TagPup %s did not start here "
                        "and was rolled back from, since a container starts no version older than its image's"
                        % (current or "nothing: current.txt names no version", failed))
            if failed and not deploy.newer(tag, failed):
                self.say("TagPup %s, which the installer dropped, is not installed: TagPup %s did not start here and "
                         "was rolled back from, and %s is no newer." % (tag, failed, tag))
                return None
            return "newer than %s" % (current or "nothing: current.txt names no version")
        if tag != current:
            self.say("TagPup %s, which the installer dropped, is not installed: TagPup %s, which current.txt names, is "
                     "newer." % (tag, current))
            return None
        return self._mends(tag)

    def _take_drop(self):
        """With nothing running, install the release the installer dropped when it is wanted (`_wanted`): None to go
        on to the version current.txt names, else the host's exit (stopped for the owner, nothing installed)."""
        found = self._drop()
        current = self._current()
        why = found and self._wanted(found[0], current)
        if not why:
            if self.state().get("drop_not_taken"):   # an earlier drop's failure: that drop is gone or not wanted now
                self._keep(drop_not_taken=None)
            return None
        tag, drop = found
        log = self._path(INSTALL_LOG)
        self.say("Installing TagPup %s from %s (%s); what it says goes to %s." % (tag, drop, why, log))
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "w", encoding="utf-8") as out:
            child = processes.start(install_command(self.base, drop, tag, self.installed, self.home), own_group=True,
                                    cwd=self.home, env=self.env, stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT)
            deadline = self.clock() + INSTALL_MOST
            try:
                while child.poll() is None and self.clock() < deadline:
                    self.sleep(LOOK_EVERY)
            except KeyboardInterrupt:   # the service stopped
                processes.kill_tree(child.pid)
                if self._installed(tag, current, child.poll()):
                    self.say("Stopped as the install of TagPup %s ended, after current.txt named it." % tag)
                else:
                    self.say("Stopped during the install of TagPup %s: it was ended, current.txt is as it was, and the "
                             "next start installs it again." % tag)
                raise
            if child.poll() is None:
                processes.kill_tree(child.pid)
        if self._installed(tag, current, child.poll()):
            self.say("TagPup %s is installed from %s." % (tag, drop))
            return None
        now = self._current()
        sentence = "TagPup %s, which the installer dropped, was not installed (it exited with %s): %s" % (
            tag, "nothing, ended after %d s" % INSTALL_MOST if child.poll() is None else child.poll(),
            _last_line(log) or "it said nothing")
        if now is None:
            return self._stop(sentence)
        floor = self.container and attestation.below_the_image(now, found)   # its start would refuse it
        if floor:
            return self._stop("%s. TagPup %s, which current.txt names, is not started: %s; once what it says is put "
                              "right, the container's next start installs TagPup %s again" % (
                                  sentence.rstrip("."), now, floor, tag))
        self.say("%s. TagPup %s is started." % (sentence.rstrip("."), now))
        self._keep(drop_not_taken=sentence)
        return None

    def _installed(self, tag, current, code):
        """After the install of the drop `tag` over the version `current` names ended with `code` (None: ended by the
        host): was it installed -- current.txt names it now and named another before, however the install ended (its
        last step is that write), or, a repair, it exited 0 -- the version to roll back to kept as `previous`."""
        now = self._current()
        if now != tag or (current == tag and code != 0):
            return False
        self._keep(drop_not_taken=None, previous=self.state().get("previous") or (
            current if current not in (None, tag) else None))
        return True

    # ---- the host's life ------------------------------------------------------------------------------------------

    def run(self):
        """Start and watch the version current.txt names until stopped: the host's exit code. The account it runs as
        is judged before, by START (`bootstrap`)."""
        try:
            machine = deploy.machine(self.home)
            deploy.lock_name(machine.variant)   # a variant with no lock on this platform (cu121 on Linux), said
        except deploy.MachineError as e:
            return self._stop(str(e))
        if self.container and ALLOWED_HOSTS in machine.doors:
            return self._stop("%s gives %s, and a container's local door answers its own loopback alone, with no "
                              "sign-in: the names the sidecar reaches TagPup by are TAGPUP_REMOTE_HOSTS', the remote "
                              "door's; nothing was started" % (os.path.join(self.home, deploy.MACHINE_FILE),
                                                               ALLOWED_HOSTS))
        if machine.repo.casefold() != (self.repo or "").casefold():   # GitHub's names ignore case, as the installer's
            return self._stop("%s says releases come from %s, and this service was set up for %s (--repo): nothing "
                              "was fetched or started" % (os.path.join(self.home, deploy.MACHINE_FILE), machine.repo,
                                                          self.repo or "none"))
        if machine.channel != self.channel:
            return self._stop("%s says releases are taken from the channel %s, and this service was set up for %s "
                              "(--channel): nothing was fetched or started" % (
                                  os.path.join(self.home, deploy.MACHINE_FILE), machine.channel, self.channel or "none"))
        if not os.path.isfile(os.path.join(self.home, deploy.MACHINE_ROOTS_FILE)):   # unbounded: the home, not a photo
            self.say("%s holds no %s: TagPup's server maps no root of the libraries until it is copied there."
                     % (self.home, deploy.MACHINE_ROOTS_FILE))
        self.variant, self.machine = machine.variant, machine
        self._environment()
        running = self._adopted()
        if running is None:
            kept, current = self.state(), self._current()
            if kept.get("previous") is None and current is not None and kept.get("running") not in (None, current):
                # The switch wrote current.txt and the power went before its server's end: the version that last came
                # up is the one to go back to, before a drop is installed over the one that did not.
                self._keep(previous=kept["running"])
            try:
                stopped = self._take_drop()
            except KeyboardInterrupt:
                return 0
            if stopped is not None:
                return stopped
        previous = self.state().get("previous")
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
                    why = self._start(current)
                    if isinstance(why, Refusal):   # no try again mends it: the version before, or a stop
                        if not previous:
                            stopped = "%s. No version before it is kept to start in its place, so nothing was " \
                                      "started. %s" % (why, way_out(self.container, why.kind, current))
                            return self._stop(stopped.rstrip())
                        self.say(why + ".")
                        self._keep(running=None)
                        tries = START_TRIES
                        continue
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


def _arguments(argv):
    """The host's arguments, as the XML in the tools folder gives them (scripts/install_app.py --service)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--installed", help="the installed folder (app): current.txt, versions, envs")
    parser.add_argument("--home", help="the home: the data folder, holding machine.json")
    parser.add_argument("--port", type=int, help="the port the server answers on")
    parser.add_argument("--tools", help="the tools folder: the programs the server runs by name (PROGRAMS), uv's "
                                        "Pythons, and the host START runs first")
    parser.add_argument("--service-sid", help="the SID of the service's virtual account, the one the host runs as "
                                              "(service_sid, which the installer computed)")
    parser.add_argument("--repo", help="the GitHub repository the installer was given, releases come from")
    parser.add_argument("--channel", choices=deploy.CHANNELS, help="the channel the installer was given")
    parser.add_argument("--files", action="store_true",
                        help="only print the files this host is, one a line: what the host before it copies")
    args = parser.parse_args(argv)
    if not args.files and None in (args.installed, args.home, args.port, args.tools):
        parser.error("--installed, --home, --port and --tools are needed")
    return args


def main(argv=None):
    hear_the_stop()
    args = _arguments(argv)
    if args.files:
        print("\n".join(HOST_FILES))
        return 0
    return Host(os.path.abspath(args.installed), os.path.abspath(args.home), args.port,
                tools=os.path.abspath(args.tools), repo=args.repo, channel=args.channel).run()
