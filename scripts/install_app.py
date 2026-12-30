"""Install the apps from this checkout, so what you run is not the code being edited.

Run from the repository, TagPup restarts whenever a .py file is saved: the
reloader drops the folder queue and the identify cache and can orphan an indexer, and
a half-made change is what is running. This copies the code into a version folder of
its own and writes launchers that run that copy, with TAGPUP_HOME set to this checkout
so that data/ -- the libraries, which hold their own settings -- stays where it is.
Nothing is copied or expected beside it: config.ini is not read. Saving a file here then changes
nothing that is running. Installing again makes a new version and moves the launchers
to it; the two before it are kept, to go back to by editing current.txt.

    .venv/Scripts/python.exe scripts/install_app.py            # shows what it would do
    .venv/Scripts/python.exe scripts/install_app.py --apply

Start the app with the launchers it writes: TagPup.cmd (started again, it opens its page in the running server --
or, when the running one is another version, has it finish what it is doing and starts in its place:
tagpup.launcher), and TagPup CLI.cmd for indexing and the other CLI commands. TagTuner.cmd, and the TagTuner shortcuts,
an install before the Faces page joined TagPup's wrote; the next install removes them (DECISIONS 2026-12-11, FACES IS A
PAGE OF TAGPUP).

It also makes a shortcut to TagPup, with its icon, on the Desktop and
in the Start menu: a .cmd cannot be pinned to the taskbar or given an icon, and a
shortcut can.

Each launcher first runs this with --if-changed: when the checkout has moved on to a
newer commit -- the installed one among its ancestors -- and holds no uncommitted code,
that commit is installed before the app starts, so a merge reaches the apps at their
next start. An older or unrelated commit (a branch switched back) is never installed so. A checkout in the middle of
an edit is never installed; the version already installed starts instead. Two launchers
started together install one at a time (INSTALL_LOCK), so the second finds the first's
version installed rather than making another.

Installing by hand (--apply) then hands a running server of an earlier version over to the
new one (tagpup.launcher.hand_over, #795): it waits, saying for what, while the server
finishes a Suggest run, an index, a bulk edit or its migrations, ends it once it is
drained (or hangs), and starts the new version on the same ports with no window of its
own and no new browser tab; a page left open says TagPup was updated, and a reload
shows the new version. When the new version does not start, the old one is started
again. With nothing running it only installs. A server run from a checkout is left
alone: the next launch replaces it. --no-restart installs only, leaving a
running server for the next launch of TagPup to replace, as the launchers'
own --if-changed install does. Two installs take turns (INSTALL_LOCK), and so do their
hand-overs. An install never removes a version a running server runs from.

--release installs a release instead (docs/plans/server-install-and-updates.md, U3), into the folder --to names, never
by default the checkout install's: its zip (SHA256SUMS beside it, as the release publishes them; --local-build for one
built here, which has no attestation) or "latest", the newest of machine.json's channel, fetched from GitHub. Its
version is the name its VERSION.txt gives, never git's; tagpup.deploy.release checks and unpacks it, and its Python
environment is built from its own lock (tagpup.deploy.environments: the variant machine.json names, else cu121). The
disk is checked for room first. current.txt names it only once the version and its environment are ready, so an install
cut short leaves the launcher on the version before. Its one launcher, TagPup CLI.cmd, runs that environment's Python
against --home, a data folder holding machine_roots.json and no checkout, and updates nothing at its start: a release
has no checkout to update from. It writes no TagPup.cmd and hands no server over: a release's server is started by the
host (the plan's U4) with the start environment it owns (the servers' records in the home, the doors and port from
machine.json); a TagPup.cmd setting TAGPUP_HOME alone would share the servers' records, port and doors of the
installed TagPup on this machine, and make way for its server (tagpup.launcher.make_way) with a staging home's. The
environments no kept version's locks name are removed. --release runs on a bare Python, before any environment exists:
what it imports is the standard library's and TagPup's own.

--service, after a release install into --to, sets up the service that runs its server (the plan's U4): the host's
files of the release this install_app.py is (the installer's verified copy, never the installed folder's, which the
service's account may write) copied into `host\\` (tagpup.deploy.host.put_host), WinSW's exe (a pinned release, its
SHA-256 checked; --winsw names one downloaded already) and its XML in `service\\`, naming the host as the program on
--host-python (the base Python), and `Start TagPup host.cmd`, the host in a window, for a rehearsal on a desktop; and
the host's record of the tools folder the programs its server runs by name are in (tagpup.deploy.host.put_tools:
--tools, which Install-TagPup.ps1 sets administrators-only and unpacks their pinned zips into), refused, nothing written, for a
program not there. It installs no service and makes no account: that is an administrator's, by hand
(`service\\TagPup.exe install`, then the account in Services).
"""
import argparse
import datetime
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _root  # noqa: E402,F401
from code_snapshot import LOCKS, REPO_ROOT, copy_code  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup import launcher as launches  # noqa: E402
from tagpup.core import byte_lock, paths, processes, serving  # noqa: E402
from tagpup.core.result import Refused, Unavailable  # noqa: E402
from tagpup.services import https_json  # noqa: E402
from tagpup.deploy import host as hosts  # noqa: E402
from tagpup.deploy import (  # noqa: E402
    ENVS, INSTALL_LOCK, MACHINE_FILE, PARTIAL, VARIANTS, MachineError, environments, machine, release)

#: Versions kept: the new one and the two before it.
KEEP = 3

#: How long an install waits for another's INSTALL_LOCK (held, in the installed folder, while an install looks and
#: installs: a launcher's, a checkout's or a release's).
INSTALL_WAIT = 600

#: In the installed folder: a release install's environments, one per lock (tagpup.deploy.environments), and the
#: release `--release latest` downloads, removed once it is installed.
UPDATES = "updates"
#: The lock a release's environment is built from when machine.json names none: torch's CUDA build, which runs on the
#: processor until a card is there (the plan's Q4, owner 2026-12-26: "Always CUDA build").
DEFAULT_VARIANT = "cu121"

#: Launcher file -> the program it starts, and its arguments.
LAUNCHERS = {
    # --installed: this folder (the server has no use for it now; the launchers pass it).
    "TagPup.cmd": ("tagpup_web.py", '--open tagpup --installed "%~dp0."'),
    "TagPup CLI.cmd": ("tagpup_cli.py", ""),
}

#: Launchers an earlier install wrote for a program that is gone (the Tk runner, retired
#: 2026-10-09; the always-on process's, 2026-10-11; TagTuner's, a page of TagPup's since 2026-12-11). The next install
#: removes one, but only a file this installer wrote.
RETIRED_LAUNCHERS = ("TagPup Runner.cmd", "TagPup Background.pyw", "TagTuner.cmd")
WRITTEN_BY = "Written by scripts/install_app.py"

_STARTS = (
    "@echo off\r\n"
    "rem Written by scripts/install_app.py. Runs the installed {script} with this home.\r\n"
    'set "TAGPUP_HOME={home}"\r\n'
    'cd /d "%TAGPUP_HOME%"\r\n'
)
_RUNS = (
    'set /p TAGPUP_VERSION=<"%~dp0current.txt"\r\n'
    '"{python}" "%~dp0versions\\%TAGPUP_VERSION%\\{script}" {args} %*\r\n'
    "{after}"
)
LAUNCHER = _STARTS + (
    'if exist "%TAGPUP_HOME%\\scripts\\install_app.py" '
    '"{python}" "%TAGPUP_HOME%\\scripts\\install_app.py" --apply --if-changed --to "%~dp0."\r\n'
) + _RUNS
#: A release install's: its home is a data folder, with no checkout to install a newer commit from.
RELEASE_LAUNCHER = _STARTS + _RUNS
#: A release install's launchers: the CLI's alone. Its server is the host's to start (the module's docstring).
RELEASE_LAUNCHERS = {name: LAUNCHERS[name] for name in ("TagPup CLI.cmd",)}

#: What a server launcher does after its server exits: when it did not start for want of a prerequisite (ffmpeg),
#: it waits for a key, so the sentence saying what to install does not flash and vanish. Only on that exit: a
#: server a hand-over ended leaves no window waiting.
SERVER_AFTER = "if %%ERRORLEVEL%% EQU %d pause\r\n" % serving.MISSING_PREREQUISITE


def launcher_text(home, python, script, args, template=LAUNCHER):
    """The .cmd that starts `script` of the current version: a server's pauses on a missing prerequisite."""
    after = SERVER_AFTER if script == "tagpup_web.py" else ""
    return template.format(home=home, python=python, script=script, args=args, after=after)


#: Shortcut -> (the launcher it runs, its icon in web/common/icons, what it says).
SHORTCUTS = {
    "TagPup.lnk": ("TagPup.cmd", "tagpup.ico", "Tag the photos of a folder"),
}

#: Shortcuts, and their icons beside the launchers, an earlier install made for a launcher that is gone (RETIRED_LAUNCHERS):
#: removed where the shortcuts are made, a shortcut only when it runs that launcher of this destination.
RETIRED_SHORTCUTS = {"TagTuner.lnk": "TagTuner.cmd"}
RETIRED_ICONS = ("tagtuner.ico",)

#: Makes one shortcut; its values come in the environment, so no path is quoted here.
SHORTCUT_SCRIPT = (
    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:TAGPUP_LNK); "
    "$s.TargetPath = $env:TAGPUP_TARGET; $s.Arguments = $env:TAGPUP_ARGS; "
    "$s.WorkingDirectory = $env:TAGPUP_WORKDIR; $s.IconLocation = $env:TAGPUP_ICON; "
    "$s.Description = $env:TAGPUP_DESC; $s.Save()"
)


def known_folders(*names):
    """Where Windows keeps each of `names` ('Desktop', 'Programs'), wherever that is (a
    Desktop moved into OneDrive, say); [] when it cannot say."""
    script = "; ".join("[Environment]::GetFolderPath('%s')" % name for name in names)
    try:
        out = processes.run(["powershell", "-NoProfile", "-Command", script],
                            capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def make_shortcut(link, target, arguments, workdir, icon, description):
    """Make the shortcut `link`. Whether it is there after."""
    env = dict(os.environ, TAGPUP_LNK=link, TAGPUP_TARGET=target, TAGPUP_ARGS=arguments,
               TAGPUP_WORKDIR=workdir, TAGPUP_ICON=icon, TAGPUP_DESC=description)
    try:
        processes.run(["powershell", "-NoProfile", "-Command", SHORTCUT_SCRIPT],
                      env=env, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass
    return os.path.exists(link)


def shortcut_folders():
    """The Desktop and the Start menu's Programs folder, wherever Windows keeps them
    (a Desktop moved into OneDrive, say)."""
    return known_folders("Desktop", "Programs")


def make_shortcuts(destination, folders, say=print):
    """Put the icons beside the launchers and a shortcut to each app in each of
    `folders`: cmd.exe running the launcher, which can be pinned to the taskbar.
    Returns the shortcuts made."""
    made = []
    retire_shortcuts(destination, folders, say)
    for icon in {icon for _cmd, icon, _desc in SHORTCUTS.values()}:
        shutil.copyfile(os.path.join(REPO_ROOT, "web", "common", "icons", icon),
                        os.path.join(destination, icon))
    cmd = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
    for folder in folders:
        for name, (launcher, icon, description) in SHORTCUTS.items():
            link = os.path.join(folder, name)
            if make_shortcut(link, cmd, '/c "%s"' % os.path.join(destination, launcher),
                                        destination, os.path.join(destination, icon), description):
                made.append(link)
            else:
                say("could not make the shortcut %s" % link)
    return made


def retire_shortcuts(destination, folders, say=print):
    """Remove each shortcut of RETIRED_SHORTCUTS in `folders` that runs its launcher in `destination` (a shortcut names
    its target in UTF-16), and the retired icons beside the launchers. One of that name the owner made stays."""
    for folder in folders:
        for name, launcher in RETIRED_SHORTCUTS.items():
            link = os.path.join(folder, name)
            try:
                with open(link, "rb") as handle:
                    content = handle.read()
            except OSError:
                continue
            if os.path.join(destination, launcher).lower().encode("utf-16-le") not in content.lower():
                say("left alone   %s (not a shortcut this installer made)" % link)
                continue
            try:
                os.remove(link)
            except OSError as error:
                say("could not remove %s: %s" % (link, error))
                continue
            say("removed      %s (the launcher it ran is gone)" % link)
    for icon in RETIRED_ICONS:
        try:
            os.remove(os.path.join(destination, icon))
        except OSError:
            pass   # not there


def default_destination():
    return launches.default_installed()


def default_python():
    """The checkout's virtualenv, which has the app's packages; else this interpreter."""
    venv = os.path.join(REPO_ROOT, ".venv", "Scripts", "python.exe")
    return venv if os.path.exists(venv) else sys.executable


def git(*args):
    try:
        return processes.run(["git", "-C", REPO_ROOT] + list(args), capture_output=True,
                              text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def version_name(now=None):
    """When it was installed, from which commit, and whether uncommitted code came too."""
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d-%H%M%S")
    commit = git("rev-parse", "--short", "HEAD") or "nogit"
    dirty = "-uncommitted" if git("status", "--porcelain", "--untracked-files=no") else ""
    return "%s-%s%s" % (stamp, commit, dirty)


def is_ancestor(commit):
    """Is `commit` HEAD or one of its ancestors -- is HEAD the same or newer? False for a
    commit git does not know."""
    try:
        return processes.run(["git", "-C", REPO_ROOT, "merge-base", "--is-ancestor", commit, "HEAD"],
                             capture_output=True, text=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def commit_of(version):
    """The commit a version's name says it came from, or None."""
    parts = (version or "").rstrip("+").split("-")
    return parts[2] if len(parts) >= 3 else None


def stale(current, commit, dirty):
    """Should the installed version `current` be replaced by the checkout at `commit`?
    Only when the checkout's code is all committed (not `dirty`) and the version came
    from another commit, or from this one with uncommitted code."""
    if not commit or dirty:
        return False
    if not current:
        return True
    parts = current.rstrip("+").split("-")
    return len(parts) < 3 or parts[2] != commit or "uncommitted" in parts[3:]


def update(destination, home, python, say=print):
    """Install the checkout's commit if the installed version is `stale`; what a
    launcher runs before it starts its app. Never stops the app from starting: a
    failed install leaves the version there was. Returns the version installed, or None.
    One at a time: two launchers started together both run this, and the
    second, once the first is done, finds its version installed."""
    lock = byte_lock.Lock(os.path.join(destination, INSTALL_LOCK))
    if not lock.acquire(0):
        # The other launcher's install: say so, or the window is blank while it copies.
        say("TagPup: another install is running; waiting for it (at most %d s)..." % INSTALL_WAIT)
        if not lock.acquire(INSTALL_WAIT):
            say("TagPup: another install has not finished in %ds; starting the installed version." % INSTALL_WAIT)
            return None
    try:
        return _update(destination, home, python, say)
    finally:
        lock.release()


def _update(destination, home, python, say):
    commit = git("rev-parse", "--short", "HEAD")
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    current = read_current(destination)
    if not stale(current, commit, dirty):
        if dirty and stale(current, commit, False):
            say("TagPup: the checkout has uncommitted changes, so %s was not installed; "
                "starting the installed version." % commit)
        return None
    installed = commit_of(current)
    if installed and not is_ancestor(installed):
        # A checkout moved back, or onto an unrelated branch: never installed on its own
        # -- a launch installs unattended. By hand: install_app.py --apply.
        say("TagPup: the checkout's %s is not newer than the installed %s, so it was not installed; "
            "starting the installed version." % (commit, installed))
        return None
    say("TagPup: installing %s before starting..." % commit)
    try:
        name, _removed = install(destination, home, python, apply=True, say=lambda line: None)
    except Exception as error:   # the app still starts, from the version there was
        say("TagPup: could not install (%s); starting the installed version." % error)
        return None
    say("TagPup: installed %s. A server of another version still running makes way for it as "
        "the app starts." % name)
    return name


def is_link(path):
    """A symlink or an NTFS junction. A recursive delete must never go through either."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def read_current(destination):
    try:
        with open(os.path.join(destination, "current.txt"), encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return None


def versions(destination):
    folder = os.path.join(destination, "versions")
    if not os.path.isdir(folder):
        return []
    return sorted(name for name in os.listdir(folder)   # a release's unpack under way, or cut short, is no version
                  if os.path.isdir(os.path.join(folder, name)) and not name.endswith(PARTIAL))


def to_remove(existing, new, previous, in_use=()):
    """The versions to delete: all but the newest KEEP, never the new or the previous one,
    nor one a running server runs from (`in_use`)."""
    ordered = sorted(set(existing) | {new})
    return [name for name in ordered[:-KEEP] if name not in (new, previous) and name not in set(in_use)]


def open_by_running_pythons(destination, names, lines):
    """The versions among `names` that a running python has open: the version's folder is in the command line of a
    python process (`lines`, processes.python_command_lines), however it was started. A server that began before
    records existed, or by hand, has none to be found by (docs/findings.md, #756)."""
    text = [paths.name_key(line) for line in lines]
    return {name for name in names
            if any(paths.key(os.path.join(destination, "versions", name)) + os.sep in line for line in text)}


def leave_what_is_open(destination, removing, say):
    """`removing` without the versions a running python has open. When the running programs cannot be
    listed nothing can be shown not to be open, and no old version is removed this time."""
    if not removing:
        return removing
    lines = processes.python_command_lines()
    if lines is None:
        say("keeping      %s (the running programs could not be listed to see whether one has them open)"
            % ", ".join(removing))
        return []
    held = open_by_running_pythons(destination, removing, lines)
    for name in removing:
        if name in held:
            say("keeping      %s (a running program has it open)" % os.path.join(destination, "versions", name))
    return [name for name in removing if name not in held]


def retire_launcher(destination, name, say=print):
    """Remove the launcher `name` a past install wrote and nothing starts now. A file of that
    name this installer did not write (no WRITTEN_BY line) is the owner's and stays.

    Its shortcuts go first, from the Desktop and the Start menu (shortcut_folders), whatever this install makes: a
    launcher's own install and --no-shortcuts make none, and a shortcut left would open nothing. Asked only when such a
    launcher is removed, so an install with nothing to retire runs no PowerShell; and before the launcher goes, so an
    install stopped between the two asks again at the next."""
    path = os.path.join(destination, name)
    if not os.path.isfile(path):
        return False
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            written_here = WRITTEN_BY in handle.read()
        if not written_here:
            say("left alone   %s (not written by this installer)" % path)
            return False
        if name in RETIRED_SHORTCUTS.values():
            retire_shortcuts(destination, shortcut_folders(), say)
        os.remove(path)
    except OSError as error:
        say("could not remove %s: %s" % (path, error))
        return False
    say("removed      %s (the program it started is gone)" % path)
    return True


def install(destination, home, python, name=None, apply=False, say=print, shortcuts_in=(), hand_over=False):
    """Install a new version, and make shortcuts to the apps in each folder of
    `shortcuts_in`. Returns (the version's name, the versions removed). `hand_over`: what
    it says of each server running is what the hand-over that follows does with it."""
    name = name or version_name()
    folder = os.path.join(destination, "versions", name)
    while os.path.exists(folder):   # two installs in one second
        name += "+"
        folder = os.path.join(destination, "versions", name)
    previous = read_current(destination)
    # A server started by a launcher runs from its version until the next launch replaces it.
    removing = to_remove(versions(destination), name, previous, launches.versions_running())
    # And by what is running, whatever the records say: a server of before they existed left a version's
    # folder empty under it (#756).
    removing = leave_what_is_open(destination, removing, say)

    say("install      %s" % folder)
    say("home         %s  (data/)" % home)
    say("python       %s" % python)
    say("launchers    %s" % ", ".join(os.path.join(destination, n) for n in LAUNCHERS))
    if previous:
        say("replacing    %s" % previous)
    for old in removing:
        say("removing     %s" % os.path.join(destination, "versions", old))
    for place in shortcuts_in:   # not `folder`: that is the version's, copied into below
        say("shortcuts    %s" % ", ".join(os.path.join(place, n) for n in SHORTCUTS))
    if not apply:
        say("\nDry run. Nothing was changed. Re-run with --apply to install.")
        return name, []

    copy_code(folder, REPO_ROOT, launchers=True)
    has_its_programs(destination, name, previous)
    with open(os.path.join(folder, "VERSION.txt"), "w", encoding="utf-8") as handle:
        handle.write("%s\nfrom %s\n" % (name, REPO_ROOT))
    return name, make_current(destination, home, python, name, removing, say, LAUNCHER, shortcuts_in, hand_over)


def has_its_programs(destination, name, previous):
    """Raises unless the version `name` holds every launcher's program. Checked where current.txt will send the
    launchers, by the version's name, before it moves: ae726d6 copied the code elsewhere under a variable that still
    said "the version's folder", a version without its programs became current, and every launcher failed."""
    version = os.path.join(destination, "versions", name)
    missing = [script for script, _args in LAUNCHERS.values()
               if not os.path.isfile(os.path.join(version, script))]
    if missing:
        raise RuntimeError("the new version %s lacks %s; the launchers still start %s"
                           % (version, ", ".join(sorted(set(missing))), previous))


def make_current(destination, home, python, name, removing, say, template, shortcuts_in=(), hand_over=False,
                 launchers=LAUNCHERS):
    """Make the ready version `name` the one the launchers (`launchers`, from `template`, run by `python`) start, then
    remove the old versions `removing`: the versions removed. What it says of the servers running is said only when a
    server launcher is among them."""
    for old_launcher in RETIRED_LAUNCHERS:
        retire_launcher(destination, old_launcher, say)
    for launcher, (script, args) in launchers.items():
        # newline="" keeps the CRLFs the template already has: cmd.exe wants them.
        with open(os.path.join(destination, launcher), "w", encoding="utf-8", newline="") as handle:
            handle.write(launcher_text(home, python, script, args, template))
    serving.write_current(destination, name)
    if shortcuts_in:
        make_shortcuts(destination, shortcuts_in, say)

    removed = []
    for old in removing:
        path = os.path.join(destination, "versions", old)
        if is_link(path):
            say("left alone   %s (a link, not a version this made)" % path)
            continue
        shutil.rmtree(path, ignore_errors=True)
        if os.path.exists(path):
            say("could not remove %s; a program started from it may still be running" % path)
        else:
            removed.append(old)
    say("\nInstalled %s. Start the apps with the launchers above." % name)
    if any(script == "tagpup_web.py" for script, _args in launchers.values()):
        for line in still_running(name, destination, hand_over):
            say(line)
    # Said, not refused: the install is the code; ffmpeg is the machine's, installed beside it (owner, 2026-11-06).
    problem = tagpup_config.ffmpeg_problem()
    if problem:
        say("%s. TagPup and the CLI's index will not start until it is installed." % problem)
    return removed


def release_home_problem(home):
    """Why `home` cannot be a release install's TAGPUP_HOME, or None: it is a data folder of this machine's (its
    machine_roots.json says where the roots are), never code (tagpup_web.py takes a home holding .git for a developer's
    checkout)."""
    if not os.path.isfile(os.path.join(home, tagpup_config.MACHINE_ROOTS_FILE)):
        return ("%s holds no %s, so the launchers would start TagPup on a home that maps no root. Run the install "
                "again with --home naming the data folder whose %s says where this machine keeps the roots"
                % (home, tagpup_config.MACHINE_ROOTS_FILE, tagpup_config.MACHINE_ROOTS_FILE))
    folder = home
    while True:
        if os.path.exists(os.path.join(folder, ".git")):
            return ("%s is in the checkout %s: a release's home is a data folder of its own, never code"
                    % (home, folder))
        if os.path.dirname(folder) == folder:
            return None
        folder = os.path.dirname(folder)


def variant_of(home):
    """The lock a release's environment is built from: the one machine.json in `home` names, else DEFAULT_VARIANT.
    MachineError when machine.json is there and wrong."""
    if os.path.isfile(os.path.join(home, MACHINE_FILE)):
        return machine(home).variant
    return DEFAULT_VARIANT


def zip_holds(zip_path, variant):
    """(the version the release's zip names in its VERSION.txt, the bytes of its code, its lock of `variant`): what it
    is installed as and the room it needs. Only read here: tagpup.deploy.release.take checks the zip whole."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            name = archive.read(tagpup_config.VERSION_FILE).decode("utf-8").splitlines()[0].strip()
            lock = archive.read("%s/%s.txt" % (LOCKS, variant))
            return name, sum(info.file_size for info in archive.infolist()), lock
    except (OSError, KeyError, IndexError, ValueError, zipfile.BadZipFile) as e:
        raise release.ReleaseRefused("%s is not a release's zip holding a %s and a %s lock (%s)" % (
            os.path.basename(zip_path), tagpup_config.VERSION_FILE, variant, type(e).__name__)) from None


def install_release(destination, home, zip_path, variant, apply=False, say=print, verify=None, local_build=False,
                    build=environments.environment, tag=None):
    """Install the release whose zip is `zip_path` (SHA256SUMS beside it) into `destination`, its environment built from
    its lock of `variant` by `build`; `verify` its attestation (tagpup.deploy.release.take). `tag`: the release GitHub
    named (`latest`), which take refuses a zip of another version for, an older attested build under its file name among
    them; a zip given by hand is the version its VERSION.txt names. The caller holds INSTALL_LOCK. Returns (the
    version's name, the versions removed, the environment's Python); Refused or Unavailable, with current.txt and the
    launchers as they were, when it cannot."""
    named, code_bytes, lock = zip_holds(zip_path, variant)
    name = tag or named
    envs, versions_folder = os.path.join(destination, ENVS), os.path.join(destination, "versions")
    previous = read_current(destination)
    removing = leave_what_is_open(destination, to_remove(versions(destination), name, previous,
                                                         launches.versions_running()), say)
    python = environments.python_of(environments.folder_of(envs, lock))
    say("install      %s  (release %s)" % (os.path.join(versions_folder, name), os.path.basename(zip_path)))
    say("home         %s  (data/)" % home)
    say("python       %s  (the %s lock's environment)" % (python, variant))
    say("launchers    %s" % ", ".join(os.path.join(destination, n) for n in RELEASE_LAUNCHERS))
    if previous:
        say("replacing    %s" % previous)
    for old in removing:
        say("removing     %s" % os.path.join(versions_folder, old))
    if not apply:
        say("\nDry run. Nothing was changed. Re-run with --apply to install.")
        return name, [], python
    environments.room(envs, code_bytes, lock)
    folder, manifest, _verdicts = release.take(zip_path, os.path.join(os.path.dirname(zip_path), release.SUMS), name,
                                               versions_folder, home, verify=verify, local_build=local_build)
    python = environments.python_of(build(envs, os.path.join(folder, LOCKS, variant + ".txt"),
                                          sha256=(manifest.get("locks") or {}).get(variant + ".txt")))
    has_its_programs(destination, name, previous)
    removed = make_current(destination, home, python, name, removing, say, RELEASE_LAUNCHER,
                           launchers=RELEASE_LAUNCHERS)
    # Every variant's: machine.json's variant changed since (cpu to cu121) leaves a kept version, the running server's
    # among them, on the environment of the variant it was installed with.
    kept = [os.path.join(versions_folder, kept, LOCKS, each + ".txt") for kept in versions(destination)
            for each in VARIANTS]
    for gone in environments.remove_unused(envs, kept):
        say("removed      %s (no version kept uses it)" % os.path.join(envs, gone))
    return name, removed, python


def latest_release(destination, home, apply, say):
    """The zip of the newest release of machine.json's channel, downloaded into UPDATES when `apply` (under
    INSTALL_LOCK), with its attestation's `verify`: (zip path or None on a dry run, the release, verify). Refused,
    MachineError or Unavailable (GitHub not answering) before anything is written."""
    values = machine(home)
    found = release.find(values)
    if found is None:
        raise release.ReleaseRefused("%s has no release on its %s channel yet" % (values.repo, values.channel))
    if not apply:
        return None, found, None
    environments.room(os.path.join(destination, ENVS), environments.VERSION_BYTES)
    paths = release.fetch(found, os.path.join(destination, UPDATES, found.tag), values)
    return paths[release.ZIP % found.tag], found, release.attested_by(values.repo)


def take_install_lock(destination, say=print):
    """INSTALL_LOCK held, waiting for another install as long as INSTALL_WAIT, or None when it did not finish."""
    lock = byte_lock.Lock(os.path.join(destination, INSTALL_LOCK))
    if not lock.acquire(0):
        say("another install is running; waiting for it (at most %d s)..." % INSTALL_WAIT)
        if not lock.acquire(INSTALL_WAIT):
            say("another install has not finished in %d s; nothing was installed." % INSTALL_WAIT)
            return None
    return lock


def main_release(args, say=print):
    """`install_app.py --release`: the exit code."""
    if args.to is None:
        say("Nothing was installed: --release needs --to, the folder to install the release into (%s is the checkout "
            "install's)." % default_destination())
        return 1
    destination, home = os.path.abspath(args.to), os.path.abspath(args.home)
    problem = release_home_problem(home)
    if problem:
        say("Nothing was installed: %s." % problem)
        return 1
    lock = take_install_lock(destination, say) if args.apply else None
    if args.apply and lock is None:
        return 1
    try:
        variant, verify, tag = variant_of(home), None, None
        if args.release == "latest":
            zip_path, found, verify = latest_release(destination, home, args.apply, say)
            if zip_path is None:
                say("release      %s, the newest of machine.json's channel (downloaded on --apply)" % found.tag)
                say("\nDry run. Nothing was changed. Re-run with --apply to install.")
                return 0
            tag = found.tag
        else:
            zip_path = os.path.abspath(args.release)
            verify = None if args.local_build else release.attested_by(machine(home).repo)
        install_release(destination, home, zip_path, variant, apply=args.apply, say=say, verify=verify,
                        local_build=args.local_build, tag=tag)
        if args.release == "latest":
            shutil.rmtree(os.path.dirname(zip_path), ignore_errors=True)
    except (Refused, MachineError) as refused:
        say("Nothing was installed: %s." % refused)
        return 1
    except Unavailable as unavailable:
        say("Nothing was installed: %s. Try again later." % unavailable)
        return 1
    finally:
        if lock is not None:
            lock.release()
    return 0   # no server of a release install runs to hand over: the host's (the module's docstring)


# ---- The service (docs/plans/server-install-and-updates.md, U4) -----------------------------------------------------

#: The service's name, and its folder in the installed one: WinSW's exe and its XML (named alike: WinSW reads the XML
#: beside it), its logs, and the host started by hand.
SERVICE_ID, SERVICE, HOST_BY_HAND = "TagPup", "service", "Start TagPup host.cmd"
#: WinSW, pinned (the maintained v2 line; owner, 2026-12-28): the release's x64 exe and its SHA-256, taken from its
#: download on 2026-12-28 (18,845,338 bytes; GitHub lists the same size and digest). Other bytes are refused.
WINSW_VERSION = "v2.15.0"
WINSW_URL = "https://github.com/winsw/winsw/releases/download/%s/WinSW-x64.exe" % WINSW_VERSION
WINSW_SHA256 = "224bc2a25e9a7897cd465fa77e1e042d8fe317e48ab45c6f8ae1f15452f8f99a"
#: WinSW's log of the host and its server's output, rolled by size (KB), and how many rolled files are kept.
LOG_KB, LOGS_KEPT = 10240, 8


def host_command(python, destination, home, port):
    """The host's command line, run in `destination`'s HOST: its START, which runs the host's copy CODE names,
    `python` ignoring every PYTHON* variable and the user's site packages (-E -s)."""
    return [python, "-E", "-s", os.path.join(destination, hosts.HOST, hosts.START), "--installed", destination,
            "--home", home, "--port", str(int(port))]


def service_xml(python, destination, home, port):
    """WinSW's XML for the service: the host as its program, started again when it fails, its output rolled by size
    into SERVICE; a stop sends it Ctrl+C and gives it time to have its server finish (serving.STOP_WAIT). No account:
    the administrator gives it one."""
    command = host_command(python, destination, home, port)
    service = ElementTree.Element("service")
    for tag, text in (("id", SERVICE_ID), ("name", "TagPup"),
                      ("description", "TagPup's server, started and watched by its host"),
                      ("executable", command[0]), ("arguments", subprocess.list2cmdline(command[1:])),
                      ("workingdirectory", os.path.join(destination, hosts.HOST)),
                      ("logpath", os.path.join(destination, SERVICE)),
                      ("startmode", "Automatic"), ("delayedAutoStart", "true"),
                      ("stoptimeout", "%d sec" % (serving.STOP_WAIT + 30)), ("resetfailure", "1 hour")):
        ElementTree.SubElement(service, tag).text = text
    ElementTree.SubElement(service, "onfailure", action="restart", delay="10 sec")
    log = ElementTree.SubElement(service, "log", mode="roll-by-size")
    ElementTree.SubElement(log, "sizeThreshold").text = str(LOG_KB)
    ElementTree.SubElement(log, "keepFiles").text = str(LOGS_KEPT)
    ElementTree.indent(service)
    return ElementTree.tostring(service, encoding="unicode") + "\n"


def winsw_exe(target, given=None, sha256=WINSW_SHA256, get=https_json.download):
    """Put WinSW's exe at `target`: the file `given`, else the pinned release downloaded, only when its SHA-256 is the
    pinned one. Refused or Unavailable, nothing at `target`, when not. One there already with the pinned SHA-256 is
    left: it is the running service's own image when --service is run again, which Windows will not replace."""
    if os.path.isfile(target) and release.sha256(target) == sha256:
        return
    part = target + ".part"
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if given:
        shutil.copyfile(given, part)
    else:
        def write(stream):
            with open(part, "wb") as handle:
                shutil.copyfileobj(stream, handle)
        status, _ = get(WINSW_URL, write, hosts=lambda host: host == "github.com" or host.endswith(".githubusercontent.com"))
        if status != 200:
            raise Unavailable("GitHub answered %d for WinSW" % status)
    if release.sha256(part) != sha256:
        os.remove(part)
        raise release.ReleaseRefused("%s is not WinSW %s: its SHA-256 is not the one pinned"
                                     % (given or WINSW_URL, WINSW_VERSION))
    os.replace(part, target)


def install_service(destination, home, python, port, apply=False, say=print, winsw=None, sha256=WINSW_SHA256,
                    get=https_json.download, tools=None):
    """`install_app.py --service` into the release install `destination` (the module's doc): the exit code. `tools`
    the tools folder the installer put the programs of tagpup.deploy.host.PROGRAMS in."""
    name = read_current(destination)
    if paths.same(destination, default_destination()):
        say("Nothing was written: %s is this user's installed TagPup, whose servers' records a service's server would "
            "share; the service is a release install's, in a folder of its own (--to)." % destination)
        return 1
    if name is None or not os.path.isdir(os.path.join(destination, "versions", name)):
        say("Nothing was written: %s names no installed version; install a release into it first (--release)."
            % destination)
        return 1
    try:
        machine(home)
    except MachineError as e:
        say("Nothing was written: the host reads this machine's machine.json: %s." % e)
        return 1
    why = hosts.tools_refusal(tools)
    if why:
        say("Nothing was written: the host records the tools folder the programs its server runs are in, and %s "
            "(Install-TagPup.ps1 names it: --tools)." % why)
        return 1
    folder = os.path.join(destination, SERVICE)
    say("host         %s  (TagPup %s's)" % (os.path.join(destination, hosts.HOST), name))
    say("tools        %s  (the server's programs, with System32 its PATH; uv's Pythons in %s)"
        % (tools, os.path.join(tools, hosts.UV_PYTHON)))
    say("uv cache     %s  (the servers')" % os.path.join(destination, hosts.UV_CACHE))
    say("service      %s, %s  (WinSW, from %s)" % (os.path.join(folder, SERVICE_ID + ".exe"),
                                                    os.path.join(folder, SERVICE_ID + ".xml"), winsw or WINSW_URL))
    say("by hand      %s" % os.path.join(folder, HOST_BY_HAND))
    say("runs         %s" % subprocess.list2cmdline(host_command(python, destination, home, port)))
    if not apply:
        say("\nDry run. Nothing was changed. Re-run with --apply to write them.")
        return 0
    try:
        winsw_exe(os.path.join(folder, SERVICE_ID + ".exe"), winsw, sha256, get)
    except (Refused, Unavailable) as e:
        say("Nothing was written: %s." % e)
        return 1
    try:
        hosts.put_host(REPO_ROOT, destination, name)
        hosts.put_tools(destination, tools)
    except (OSError, ValueError) as e:
        say("The host was not put in place, and the service's XML not written: %s." % e)
        return 1
    with open(os.path.join(folder, SERVICE_ID + ".xml"), "w", encoding="utf-8") as handle:
        handle.write(service_xml(python, destination, home, port))
    with open(os.path.join(folder, HOST_BY_HAND), "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("@echo off\nrem %s --service. The host in this window, for a rehearsal on a desktop: Ctrl+C stops "
                     "it and its server.\ncd /d \"%s\"\n%s\n" % (WRITTEN_BY, os.path.join(destination, hosts.HOST),
                                                            subprocess.list2cmdline(host_command(python, destination,
                                                                                                 home, port))))
    say("To install the service (an administrator's, once): %s install, then give it its account in Services. "
        "Only administrators and that account may write %s, and only administrators %s (the installer sets it so): "
        "whoever can write there runs code as the service. To remove it: sc.exe delete %s, never that exe once its "
        "account may write %s." % (os.path.join(folder, SERVICE_ID + ".exe"), destination, tools, SERVICE_ID,
                                   destination))
    return 0


def main_service(args, say=print):
    """`install_app.py --service`: the exit code, under the install lock (an install or an update writes the host too)."""
    if args.to is None or args.port is None:
        say("Nothing was written: --service needs --to, the folder a release was installed into, and --port, the one "
            "its server answers on.")
        return 1
    destination = os.path.abspath(args.to)
    lock = take_install_lock(destination, say) if args.apply else None
    if args.apply and lock is None:
        return 1
    try:
        return install_service(destination, os.path.abspath(args.home), args.host_python, args.port, apply=args.apply,
                               say=say, winsw=args.winsw, tools=args.tools)
    finally:
        if lock is not None:
            lock.release()


def still_running(name, destination=None, hand_over=False):
    """What to say of each server running another version than `name`, just installed into
    `destination`: the hand-over that follows replaces it (`hand_over`), or else the next
    launch; one run from a checkout or from another
    installed folder is left to the next launch."""
    lines = []
    for found in sorted(launches.running(), key=lambda each: sorted((each.get("ports") or {}).values())):
        kind = launches.kind_of(found, destination or default_destination(), name)
        if kind == launches.SAME:
            continue
        where = "TagPup %s (process %s, port %s)" % (found.get("version") or "run from a checkout", found.get("pid"),
                                                    launches.ports_of(found))
        if kind == launches.REPLACE and hand_over:
            lines.append("running      %s: handing it over to %s, once it has finished what it is doing (below)"
                         % (where, name))
        elif kind == launches.REPLACE or not hand_over:
            lines.append("running      %s: the next launch of TagPup replaces it with %s, once it has "
                         "finished what it is doing" % (where, name))
        else:
            lines.append("running      %s: %s, so the install leaves it alone; the next launch of TagPup "
                         "replaces it with %s" % (where, "run from a checkout" if kind == launches.CHECKOUT
                                                  else "not a version of this installed app", name))
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="install; the default is a dry run")
    parser.add_argument("--if-changed", action="store_true",
                        help="with --apply: install only if the checkout's commit is not the one "
                             "installed and it holds no uncommitted code (what the launchers run)")
    parser.add_argument("--to", default=None,
                        help="where to install (default: %s)" % default_destination())
    parser.add_argument("--home", default=tagpup_config.home(),
                        help="TAGPUP_HOME for the installed apps (default: %(default)s)")
    parser.add_argument("--python", default=default_python(),
                        help="the interpreter the launchers use (default: %(default)s)")
    parser.add_argument("--no-shortcuts", action="store_true",
                        help="make no shortcuts on the Desktop or in the Start menu")
    parser.add_argument("--no-restart", action="store_true",
                        help="with --apply: install only, leaving a server of an earlier version running for the next "
                             "launch of TagPup to replace (a release install hands no server over)")
    parser.add_argument("--release", metavar="ZIP_OR_LATEST",
                        help="install a release, not this checkout: its zip (SHA256SUMS beside it) or 'latest', the "
                             "newest of machine.json's channel; needs --to")
    parser.add_argument("--local-build", action="store_true",
                        help="with --release <zip>: a zip built on this machine, which has no attestation")
    parser.add_argument("--service", action="store_true",
                        help="set up the service of the release install --to names: the host, WinSW's exe and XML")
    parser.add_argument("--port", type=int, default=None,
                        help="with --service: the port its server answers on (TagPup's own is tagpup_web.PORT)")
    parser.add_argument("--host-python", default=getattr(sys, "_base_executable", sys.executable),
                        help="with --service: the base Python the host runs on (default: %(default)s)")
    parser.add_argument("--winsw", default=None,
                        help="with --service: WinSW-x64.exe %s, downloaded already (else it is fetched)" % WINSW_VERSION)
    parser.add_argument("--tools", default=None,
                        help="with --service: the tools folder the programs its server runs by name are in, which "
                             "Install-TagPup.ps1 set administrators-only (tagpup.deploy.host.PROGRAMS)")
    args = parser.parse_args(argv)
    if args.release:
        return main_release(args, say=lambda line: print(line, flush=True))
    if args.service:
        return main_service(args, say=lambda line: print(line, flush=True))
    destination, home = os.path.abspath(args.to or default_destination()), os.path.abspath(args.home)
    if args.if_changed and args.apply:
        update(destination, home, args.python)
        return 0
    shortcuts = () if args.no_shortcuts else shortcut_folders()
    if not args.apply:
        install(destination, home, args.python, shortcuts_in=shortcuts, hand_over=not args.no_restart)
        return 0
    if not launches.has_libraries(home):
        # --home defaults to this checkout, a worktree's when an agent runs it: the launchers would
        # all name it as TAGPUP_HOME. Before anything is written, a server or not (#816).
        print("Nothing was installed: " + launches.no_library_said(home), flush=True)
        return 1
    # One install at a time, a launcher's among them; the hand-over after it, which may wait
    # for a long job, holds a lock of its own and lets the launchers install meanwhile.
    lock = take_install_lock(destination, say=lambda line: print(line, flush=True))
    if lock is None:
        return 1
    try:
        install(destination, home, args.python, apply=True, shortcuts_in=shortcuts, hand_over=not args.no_restart)
    finally:
        lock.release()
    if args.no_restart:
        return 0
    return 0 if launches.hand_over(destination, args.python, home, say=lambda line: print(line, flush=True)) else 1


if __name__ == "__main__":
    sys.exit(main())
