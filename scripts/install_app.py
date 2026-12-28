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
"""
import argparse
import datetime
import os
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _root  # noqa: E402,F401
from code_snapshot import REPO_ROOT, copy_code  # noqa: E402
from tagpup import config as tagpup_config  # noqa: E402
from tagpup import launcher as launches  # noqa: E402
from tagpup.core import byte_lock, paths, processes  # noqa: E402
from tagpup.deploy import INSTALL_LOCK, PARTIAL  # noqa: E402

#: Versions kept: the new one and the two before it.
KEEP = 3

#: How long an install waits for another's INSTALL_LOCK (held, in the installed folder, while an install looks and
#: installs: a launcher's, a checkout's or a release's).
INSTALL_WAIT = 600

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

LAUNCHER = (
    "@echo off\r\n"
    "rem Written by scripts/install_app.py. Runs the installed {script} with this home.\r\n"
    'set "TAGPUP_HOME={home}"\r\n'
    'cd /d "%TAGPUP_HOME%"\r\n'
    'if exist "%TAGPUP_HOME%\\scripts\\install_app.py" '
    '"{python}" "%TAGPUP_HOME%\\scripts\\install_app.py" --apply --if-changed --to "%~dp0."\r\n'
    'set /p TAGPUP_VERSION=<"%~dp0current.txt"\r\n'
    '"{python}" "%~dp0versions\\%TAGPUP_VERSION%\\{script}" {args} %*\r\n'
    "{after}"
)

#: What a server launcher does after its server exits: when it did not start for want of a prerequisite (ffmpeg),
#: it waits for a key, so the sentence saying what to install does not flash and vanish. Only on that exit: a
#: server a hand-over ended leaves no window waiting.
SERVER_AFTER = "if %%ERRORLEVEL%% EQU %d pause\r\n" % launches.MISSING_PREREQUISITE


def launcher_text(home, python, script, args):
    """The .cmd that starts `script` of the current version: a server's pauses on a missing prerequisite."""
    after = SERVER_AFTER if script == "tagpup_web.py" else ""
    return LAUNCHER.format(home=home, python=python, script=script, args=args, after=after)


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
    # Checked where current.txt will send the launchers, by the version's name, before
    # it moves: ae726d6 copied the code elsewhere under a variable that still said
    # "the version's folder", a version without its programs became current, and
    # every launcher failed.
    version = os.path.join(destination, "versions", name)
    missing = [script for script, _args in LAUNCHERS.values()
               if not os.path.isfile(os.path.join(version, script))]
    if missing:
        raise RuntimeError("the new version %s lacks %s; the launchers still start %s"
                           % (version, ", ".join(sorted(set(missing))), previous))
    with open(os.path.join(folder, "VERSION.txt"), "w", encoding="utf-8") as handle:
        handle.write("%s\nfrom %s\n" % (name, REPO_ROOT))
    for old_launcher in RETIRED_LAUNCHERS:
        retire_launcher(destination, old_launcher, say)
    for launcher, (script, args) in LAUNCHERS.items():
        # newline="" keeps the CRLFs the template already has: cmd.exe wants them.
        with open(os.path.join(destination, launcher), "w", encoding="utf-8", newline="") as handle:
            handle.write(launcher_text(home, python, script, args))
    current = os.path.join(destination, "current.txt")
    with open(current + ".writing", "w", encoding="utf-8") as handle:
        handle.write(name)
    os.replace(current + ".writing", current)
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
    for line in still_running(name, destination, hand_over):
        say(line)
    # Said, not refused: the install is the code; ffmpeg is the machine's, installed beside it (owner, 2026-11-06).
    problem = tagpup_config.ffmpeg_problem()
    if problem:
        say("%s. TagPup and the CLI's index will not start until it is installed." % problem)
    return name, removed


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
    parser.add_argument("--to", default=default_destination(),
                        help="where to install (default: %(default)s)")
    parser.add_argument("--home", default=tagpup_config.home(),
                        help="TAGPUP_HOME for the installed apps (default: %(default)s)")
    parser.add_argument("--python", default=default_python(),
                        help="the interpreter the launchers use (default: %(default)s)")
    parser.add_argument("--no-shortcuts", action="store_true",
                        help="make no shortcuts on the Desktop or in the Start menu")
    parser.add_argument("--no-restart", action="store_true",
                        help="with --apply: install only, leaving a server of an earlier version running for the next "
                             "launch of TagPup to replace")
    args = parser.parse_args(argv)
    destination, home = os.path.abspath(args.to), os.path.abspath(args.home)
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
    lock = byte_lock.Lock(os.path.join(destination, INSTALL_LOCK))
    if not lock.acquire(0):
        print("another install is running; waiting for it (at most %d s)..." % INSTALL_WAIT, flush=True)
        if not lock.acquire(INSTALL_WAIT):
            print("another install has not finished in %d s; nothing was installed." % INSTALL_WAIT)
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
