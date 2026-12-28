"""The server's update check: find, download, verify and stage a newer release (docs/plans/server-install-and-updates.md,
U5a). The switch to a staged version is U5b's; Admin's Status, "Check now" and "Hold updates" are U5c's, through
`state`, `check_now` and `hold` alone.

`check` is what the recurring job `updates` runs (tagpup.jobs.recurring, registered only in a server the host started,
tagpup.deploy.UNDER_HOST), in the installed folder `app\\` the running version was installed in:

1. the release source of this home's channel (machine.json: `latest` for the server, `prerelease` for a staging home)
   is asked for its newest release (release.find); one no newer than the running version is never taken: a version's
   name begins with its commit's UTC time, so a release whose name sorts at or below the running one's is not newer;
2. that release's release.json beside its zip says its schema; when a library of the home is below its baseline, the
   newest release between the running one and it that every library opens is taken first, a required stop (D1), looked
   for among every release of the channel back to the running one (release.listed). Which opens is
   release.libraries_judged's (schema.opens) and which verdicts take a release release.refusing's, take's too: nothing
   here compares a schema number or a verdict;
3. it is downloaded into `updates\\<version>.partial\\` (each file `.part` until whole: release.fetch), checked and
   unpacked into `versions\\` under the install lock (release.take, its attestation by gh: never skipped), its
   environment built when its lock is new (environments.environment), and the new version's own `--check` run
   (launcher.starts); only then is it staged. The download folder is removed whatever the end, and a `.partial` a
   restart left is removed by the next check.

`updates\\state.json` is written by `check` alone, whole or not at all: when it last checked, the newest release it
found, the one it is taking (a required stop, or that newest), the one staged, what it waits for, the last failure and
how many checks in a row failed. A failure names no folder. A failure is tried again at the next check (ten minutes); after SAY_AFTER in a row the
check's Result fails and the state says so (`said`, which Admin shows: the job is recorded in no library). A check that
does not reach its end with nothing wrong (held, a drain asking it to stop, an install holding the lock) keeps the last
failure and the count: only a check that ends well sets it back to 0. Two checks at once: the second finds the first's
lock and returns at once, writing nothing. "Hold updates" is a file of its own (HOLD), written by `hold` only: a held
check asks nothing and stages nothing, and one under way when it is pressed stages nothing (asked between its steps).
What a held server waits for is `state`'s answer, from the file as it is now, not what the last check wrote.

`staged` names a version only while it is a candidate: it is cleared when nothing newer than the running version is
published, when this check judged it and took an older one or none (a library restored or copied in since), and when
it is no longer among the channel's releases (withdrawn by the owner), so a withdrawn or refused release never waits
for the switch. A candidate only: the switch (U5b) judges the libraries again, under the install lock, as it switches,
and reads the hold itself (`state`'s `held`).
"""
import datetime
import logging
import os
import shutil
import time

from tagpup import config, deploy, launcher
from tagpup.core import byte_lock, processes
from tagpup.core.result import Refused, Result, Unavailable
from tagpup.deploy import environments, release
from tagpup.services import https_json, job_runs

logger = logging.getLogger(__name__)
#: In the installed folder: the downloads, the state, the hold; beside them the versions and the environments.
UPDATES, VERSIONS, ENVS = "updates", "versions", "envs"
STATE, HOLD, CHECK_LOCK = "state.json", "hold", "check.lock"
#: Inside a version: the locks, one per variant (machine.json's `variant`).
LOCKS = "locks"
#: The job's name, spelt once (tagpup.services.job_runs): Check now starts it on the server's runner.
JOB = job_runs.UPDATES
#: How many checks in a row fail before the failure is said (`said` in the state; Admin says it, U5c).
SAY_AFTER = 3
#: How long a check waits for an install that holds the install lock (scripts/install_app.py) before trying again later.
INSTALL_WAIT = 60
#: What a check waits for, as the state says it.
WAITS_FOR_SWITCH, WAITS_FOR_HOLD, WAITS_FOR_INSTALL = "the switch to it", "updates are held", "an install to end"


def installed_of(code_root=config.CODE_ROOT):
    """The installed folder a version runs from: `<installed>\\versions\\<version>\\` (the host starts only such)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(code_root)))


# --- what U5c reads and asks ---------------------------------------------------------------------------------------

def state(installed):
    """What the last check found (state.json: `checked`, `running`, `found`, `taking`, `staged`, `waits_for`,
    `failure`, `failures`; {} before the first), with `held` (hold's file there) and `said` (SAY_AFTER failures in a
    row). `waits_for` agrees with `held` as it is now: a check writes it, Hold and Resume do not. Read only."""
    found = launcher.read_json(os.path.join(installed, UPDATES, STATE)) or {}
    held, waits_for = _held(installed), found.get("waits_for")
    if held:
        waits_for = WAITS_FOR_HOLD
    elif waits_for == WAITS_FOR_HOLD:   # resumed since that check
        waits_for = WAITS_FOR_SWITCH if found.get("staged") else None
    return dict(found, waits_for=waits_for, held=held, said=int(found.get("failures") or 0) >= SAY_AFTER)


def _held(installed):
    return os.path.exists(os.path.join(installed, UPDATES, HOLD))   # unbounded: the installed copy's own folder


def hold(installed, on):
    """Hold updates (`on`) or let them go on: a check reads it. Returns whether they are held now."""
    path = os.path.join(installed, UPDATES, HOLD)
    if on:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="ascii") as handle:
            handle.write("held\n")
    else:
        launcher.remove(path)
    return _held(installed)


def check_now(runner):
    """Ask the server's recurring jobs (tagpup.jobs.recurring.Runner) to run the job now: Runner.start_job's Outcome so
    far ("running" when a check is under way). KeyError in a process not under the host, where the job is not."""
    return runner.start_job(JOB)


# --- the check -----------------------------------------------------------------------------------------------------

class _NotNow(Exception):
    """The check ends before its end with nothing wrong (a drain asked it to stop; an install holds the lock): what it
    did is kept, the failures in a row stay as they were, the next check goes on. `waits_for` as the state says it."""

    def __init__(self, waits_for=None):
        super().__init__(waits_for)
        self.waits_for = waits_for


def check(installed, home, running, stopping=None, get=https_json.download, run=processes.run, starts=launcher.starts,
          clock=time.time):
    """One check (the module's steps) by the version `running` (its name) installed in `installed`, for the home `home`.
    A Result: changed 1 when a version was staged; a failure skipped (said in the state), or failed once SAY_AFTER in a
    row. `run` runs gh and uv (tagpup.core.processes.run), `starts` the new version's --check."""
    folder = os.path.join(installed, UPDATES)
    os.makedirs(folder, exist_ok=True)
    fd = byte_lock.try_lock(os.path.join(folder, CHECK_LOCK))
    if fd is None:
        return Result(skipped=[("update", "a check is under way")])
    try:
        return _check(installed, home, running, stopping or (lambda: False), get, run, starts, clock)
    finally:
        byte_lock.unlock(fd)
        os.close(fd)


def _check(installed, home, running, stopping, get, run, starts, clock):
    folder = os.path.join(installed, UPDATES)
    before = launcher.read_json(os.path.join(folder, STATE)) or {}
    staged = before.get("staged")
    if staged and not os.path.isdir(os.path.join(installed, VERSIONS, staged)):   # unbounded: own; an install pruned it
        staged = None
    now = {"checked": datetime.datetime.fromtimestamp(clock()).isoformat(timespec="seconds"), "running": running,
           "found": before.get("found"), "taking": None, "staged": staged, "waits_for": None, "failure": None,
           "failures": 0}
    carried = {"failure": before.get("failure"), "failures": int(before.get("failures") or 0)}
    result = Result(attempted=1)
    try:
        for name in os.listdir(folder):   # unbounded: the installed copy's own folder
            if name.endswith(deploy.PARTIAL):   # a download a restart or a crash cut short
                shutil.rmtree(os.path.join(folder, name))
        if _held(installed):   # asks nothing: not a check, so `checked` stays the last one's
            now.update(carried, checked=before.get("checked"), waits_for=WAITS_FOR_HOLD)
        else:
            def go_on():   # between the steps: a drain, or Hold pressed since the check began
                if stopping():
                    raise _NotNow()
                if _held(installed):
                    raise _NotNow(WAITS_FOR_HOLD)
            _look(installed, home, running, go_on, get, run, starts, now)
            result.changed = int(bool(now["staged"]) and now["staged"] != staged)
            if result.changed:
                logger.info("Staged TagPup %s: it waits for the switch to it.", now["staged"])
    except _NotNow as e:
        now.update(carried, waits_for=e.waits_for or before.get("waits_for"))
    except (Refused, Unavailable, deploy.MachineError, OSError) as e:
        now["failure"] = _without_folders(str(e) or type(e).__name__, installed=installed, home=home)
        now["failures"] = carried["failures"] + 1
        (result.fail if now["failures"] >= SAY_AFTER else result.skip)("update", now["failure"])
        logger.warning("The update check failed (%d in a row): %s", now["failures"], now["failure"])
    launcher.write_json(os.path.join(folder, STATE), now)
    result.details["state"] = now
    return result


def _without_folders(why, **folders):
    """`why` with each folder of this machine named by what it is (`<home>`): Status shows the sentence, and no reply
    names a folder. An OSError spells its path with each backslash doubled."""
    for name, folder in sorted(folders.items(), key=lambda item: -len(item[1])):
        for spelt in (folder.replace(os.sep, os.sep * 2), folder):
            why = why.replace(spelt, "<%s>" % name)
    return why


def _look(installed, home, running, go_on, get, run, starts, now):
    """Find what to take and stage it, filling `now`; raises what makes the check a failure."""
    if not release.VERSION_NAME.match(running or ""):
        raise Refused("the running version %s is not a release's: only a release updates itself" % running)
    machine = deploy.machine(home)
    newest = release.find(machine, get)
    now["found"] = newest.tag if newest else None
    if newest is None or not release.newer(newest.tag, running):
        now["staged"] = None   # nothing newer is published: one staged before was withdrawn
        return
    listed = []

    def channel():   # every release of the channel newer than the running one, asked of GitHub once a check
        if not listed:
            listed.append(release.listed(machine, running, get))
        return listed[0]
    taking = _first_that_opens(newest, machine, home, channel, get)
    if taking is None:
        now["staged"] = None   # every release of the channel was judged, the staged one among them
        raise release.ReleaseRefused("no release newer than %s opens every library of this home" % running)
    now["taking"] = taking.tag
    if taking.tag != now["staged"]:
        if now["staged"] and (now["staged"] > taking.tag or now["staged"] not in {each.tag for each in channel()}):
            now["staged"] = None   # judged and refused by this check (newer than what it takes), or withdrawn
        go_on()
        _stage(taking, machine, installed, home, go_on, get, run, starts)
        now["staged"] = taking.tag
    now["waits_for"] = WAITS_FOR_SWITCH


def _first_that_opens(newest, machine, home, channel, get):
    """The newest release newer than the running version, up to `newest`, that every library of the home opens or is
    brought forward by (a required stop when it is not `newest`), among `channel()`; None when none does."""
    if _opens_every_library(newest, machine, home, get):
        return newest
    for each in channel():
        if each.tag < newest.tag and _opens_every_library(each, machine, home, get):
            return each
    return None


def _opens_every_library(each, machine, home, get):
    return not release.refusing(release.libraries_judged(release.beside(each, machine, get), home))


def _stage(taking, machine, installed, home, go_on, get, run, starts):
    """Download, check and unpack `taking`, build its environment and run its --check."""
    download = os.path.join(installed, UPDATES, taking.tag + deploy.PARTIAL)
    try:
        paths = release.fetch(taking, download, machine, get)
        go_on()
        held = byte_lock.Lock(os.path.join(installed, deploy.INSTALL_LOCK))
        if not held.acquire(wait=INSTALL_WAIT):   # an install under way: nothing wrong, the next check goes on
            raise _NotNow(WAITS_FOR_INSTALL)
        try:
            version, _manifest, _verdicts = release.take(
                paths[release.ZIP % taking.tag], paths[release.SUMS], taking.tag, os.path.join(installed, VERSIONS),
                home, verify=release.attested_by(machine.repo, run))
        finally:
            held.release()
    finally:
        shutil.rmtree(download, ignore_errors=True)   # what is left, the next check removes
    go_on()
    environment = environments.environment(os.path.join(installed, ENVS),
                                           os.path.join(version, LOCKS, machine.variant + ".txt"), run=run)
    go_on()
    why = starts(environments.python_of(environment), version, home)
    if why:
        raise release.ReleaseRefused("version %s does not start here: %s" % (taking.tag, why))
    go_on()
