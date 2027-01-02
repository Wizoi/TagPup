"""The server's update check: find, download, verify and stage a newer release, and the switch to it when the server is
idle (docs/plans/server-install-and-updates.md, U5a and U5b). Admin's Status, "Check now" and "Hold updates" are U5c's,
through `state`, `check_now` and `hold` alone.

`check` is what the recurring job `updates` runs (tagpup.jobs.recurring, registered only in a server the host started,
tagpup.deploy.UNDER_HOST), in the installed folder `app\\` the running version was installed in:

1. the release source of this home's channel (machine.json: `latest` for the server, `prerelease` for a staging home)
   is asked for its newest release (release.find); one no newer than the running version is never taken: a version's
   name begins with its commit's UTC time, so a release whose name sorts at or below the running one's is not newer;
2. that release's release.json beside its zip says its schema; when a library of the home is below its baseline, the
   newest release between the running one and it that every library opens is taken first, a required stop (D1), looked
   for among every release of the channel back to the running one (release.listed). Which opens is
   release.libraries_judged's (schema.opens) and which verdicts take a release release.refusing's, take's too: nothing
   here compares a schema number or a verdict. In a container (host.IN_A_CONTAINER) a release whose release.json names
   for the machine's variant a lock not the image's, or none (release.lock_named), is not taken, nothing of it
   downloaded (attestation.needs_a_newer_image, the install's own words: the install still asks it of the lock inside
   the zip, which release.json only chooses). Why the newest is not taken is the state's `passed_over` when an older
   one is, the check's failure when none is: it needs a newer image, or not every library opens it;
3. it is downloaded into `updates\\<version>.partial\\` (each file `.part` until whole: release.fetch) and installed
   as every release is (tagpup.deploy.install: room asked; checked and unpacked into `versions\\` under the install
   lock, its attestation by gh never skipped; its environment built when its lock is new; the new version's own
   `--check` run; then the versions and environments no kept version uses removed); only then is it staged. The
   download folder is removed whatever the end, and a `.partial` a restart left is removed by the next check.

`updates\\state.json` is written by `check` and the switch (`Switch`), each under the check's lock, whole or not at all:
when it last checked, the newest release it found, the one it is taking (a required stop, or that newest) and why the
newest is passed over for it (`passed_over`), the one staged, what it waits for, the last failure and how many checks in a row failed; and the switch's own record (`switch`:
what the switch to the version staged waits for, its last failure and how many switches in a row failed, and since when
its drain was first refused, DEFERRED), which only the switch writes and the check carries while that version stays
staged (DEFERRED and REFUSED while any version is: a newer one staged does not start a person's day again). The switch writes the check's keys only to
consume the version it switched to or refused (`staged`, `taking`, `passed_over`, `waits_for`). A failure names no folder. A failure is tried again at the next check (ten minutes); after SAY_AFTER in a row the
check's Result fails and the state says so (`said`, which Admin shows: the job is recorded in no library). A check that
does not reach its end with nothing wrong (held, a drain asking it to stop, an install holding the lock) keeps the last
failure and the count: only a check that ends well sets it back to 0. Two checks at once: the second finds the first's
lock and returns at once, writing nothing. "Hold updates" is a file of its own (HOLD), written by `hold` only: a held
check asks nothing and stages nothing, and one under way when it is pressed stages nothing (asked between its steps).
What a held server waits for is `state`'s answer, from the file as it is now, not what the last check wrote.

A release the host rolled back from (tagpup.deploy.host.rolled_back_from: it passed its --check here and did not come
up) is never taken again, nor any release no newer than it, until a later update has come up: the check waits for a
newer one to be published (WAITS_FOR_NEWER), so a release that does not come up is switched to once, not every check.

`staged` names a version only while it is a candidate: it is cleared when nothing newer than the running version is
published, when the newest is no newer than one the host rolled back from, when this check judged it and took an older one or none (a library restored or copied in since), and when
it is no longer among the channel's releases (withdrawn by the owner), so a withdrawn or refused release never waits
for the switch. A candidate only: the switch judges the libraries again, under the install lock, as it switches,
and reads the hold itself (`state`'s `held`).

The switch (`Switch`, in the server the host started: tagpup_web.main starts it once the server serves) runs on a thread
of its own, woken by a check that ends with a version staged (STAGED) and, after a restart, once FIRST_SWITCH_AFTER the
start, so a version staged before is never lost. Never in the job's run: a drain stops the jobs and waits for them, so
a switch inside the run would wait for itself. Holding the check's lock (one check or one switch at a time, of any
process), the install lock and the hand-over lock (an install, or its hand-over of this server, goes first), it asks the
server's drain for an unattended update (tagpup.web.lifecycle: no Suggest, index, bulk write or migration under way, no
request of a person's in flight and a moment with none; a request no person made holds nothing back and is cut by the
end); while that is refused it says what it waits for (`waits_for`: "1 photo batch ...") and asks again every
SWITCH_EVERY. A person holds it back at most DEFER_AT_MOST from the first refusal of an unbroken run of them
(DEFERRED, and the run's last in REFUSED, kept across a restart in the state, which the new server of a hand-over reads
too, and cleared by the switch). Held, failing or switched off for longer than BROKEN_AFTER, nothing was refused, and the
next refusal starts the day again. Past the day the drain waits for what a person has in flight and then cuts what is
left (Lifecycle.drain_unattended's `cut`), and only other work still refuses it. Drained, it reads the hold again, judges every library with the staged release's own
release.json (release.libraries_judged, first before the drain, so a release it cannot take costs no drain, and again
drained: a migrating release is taken like any other, its migration run as the new version opens each library, which
backs a library up first for a destructive step only, tagpup.store.schema), writes current.txt (serving.write_current:
whole, so a restart finds the old version or the new, never half of one) only while still drained, under the lock a
resume takes, the server then kept closed (Lifecycle.end_drained), then the state, and ends the serve:
tagpup_web.main returns serving.START_NEW and the host starts the new version, its rollback ready. Refused or failed
after the drain, it takes work again first; a failure waits for the next check that stages (STAGED), never a drain a
minute.
"""
import datetime
import logging
import os
import shutil
import threading
import time

from tagpup import config, deploy, launcher
from tagpup.core import byte_lock, processes, serving
from tagpup.core.result import Refused, Result, Unavailable
from tagpup.deploy import VERSIONS, attestation, host, install, release
from tagpup.services import https_json, job_runs

logger = logging.getLogger(__name__)
#: In the installed folder: the downloads, the state, the hold; beside them the versions and the environments.
UPDATES = "updates"
STATE, HOLD, CHECK_LOCK = "state.json", "hold", "check.lock"
#: The job's name, spelt once (tagpup.services.job_runs): Check now starts it on the server's runner.
JOB = job_runs.UPDATES
#: How many checks in a row fail before the failure is said (`said` in the state; Admin says it, U5c).
SAY_AFTER = 3
#: How long a check waits for an install that holds the install lock (scripts/install_app.py) before trying again later:
#: at the unpack and at the prune, never over another's build (tagpup.deploy.install).
INSTALL_WAIT = 60
#: What a check waits for, as the state says it.
WAITS_FOR_SWITCH, WAITS_FOR_HOLD, WAITS_FOR_INSTALL = "the switch to it", "updates are held", "an install to end"
#: ... after the host rolled back from a release (its name filled in).
WAITS_FOR_NEWER = "a release newer than %s, which did not come up here"
#: Why a release is not taken when a library of the home neither opens it nor is brought forward by it (release.refusing).
NOT_OPENED = "not every library of this home opens it"
#: How long after the server starts the switch first looks for a version staged before a restart, and how often it asks
#: the drain again while the server is busy (seconds).
FIRST_SWITCH_AFTER, SWITCH_EVERY = 30, 60
#: Set by a check that ends with a version staged, its lock let go: the process's switch wakes (Switch).
STAGED = threading.Event()
#: How long somebody using the app may hold back an update nobody started (owner, 2026-12-30): from the first time the
#: switch's drain was refused (DEFERRED in its record, seconds since the epoch), after which its drain cuts what is in
#: flight. An update lands within a day even while a person is signed in.
DEFER_AT_MOST = 24 * 3600
DEFERRED = "deferred_since"
#: When the drain was last refused (REFUSED). A gap longer than BROKEN_AFTER, far over SWITCH_EVERY, is time nobody held
#: the update back (held, a switch failing, the server off): the day starts again at the next refusal.
REFUSED = "refused_at"
BROKEN_AFTER = 3600


def installed_of(code_root=config.CODE_ROOT):
    """The installed folder a version runs from: `<installed>\\versions\\<version>\\` (the host starts only such)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(code_root)))


# --- what U5c reads and asks ---------------------------------------------------------------------------------------

def state(installed):
    """What the last check found (state.json: `checked`, `running`, `found`, `taking`, `passed_over`, `staged`, `waits_for`,
    `failure`, `failures`; {} before the first), with `held` (hold's file there) and `said` (SAY_AFTER failures in a
    row). `waits_for` agrees with `held` as it is now: a check writes it, Hold and Resume do not. Read only."""
    found = launcher.read_json(os.path.join(installed, UPDATES, STATE)) or {}
    held, waits_for, switch = _held(installed), found.get("waits_for"), found.get("switch") or {}
    failure, failures = found.get("failure"), found.get("failures")
    # The switch's own failures in a row, of the version it was to switch to; but not over a check's that is said
    # while the switch's is not yet.
    if switch.get("failure") and (int(switch.get("failures") or 0) >= SAY_AFTER or int(failures or 0) < SAY_AFTER):
        failure, failures = switch["failure"], switch.get("failures")
    if held:
        waits_for = WAITS_FOR_HOLD
    elif found.get("staged") and switch.get("version") == found["staged"] and switch.get("waits_for"):
        waits_for = switch["waits_for"]   # what the switch's drain was refused for
    elif waits_for == WAITS_FOR_HOLD:   # resumed since that check
        waits_for = WAITS_FOR_SWITCH if found.get("staged") else None
    return dict(found, waits_for=waits_for, failure=failure, failures=failures, held=held,
                said=int(failures or 0) >= SAY_AFTER)


def _record(found):
    """The switch's own record in the state `found` when it is of the version staged; else a new one, holding only when
    its drain was refused (DEFERRED, REFUSED) while a version is staged: a person holds back the updates a day, not
    each."""
    record = dict(found.get("switch") or {})
    if record.get("version") == found.get("staged"):
        return record
    if not found.get("staged"):
        return {}
    return {key: record[key] for key in (DEFERRED, REFUSED) if record.get(key) is not None}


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
        result = _check(installed, home, running, stopping or (lambda: False), get, run, starts, clock)
    finally:
        byte_lock.unlock(fd)
        os.close(fd)
    if result.details["state"]["staged"] and not _held(installed):
        STAGED.set()
    return result


def _check(installed, home, running, stopping, get, run, starts, clock):
    folder = os.path.join(installed, UPDATES)
    before = launcher.read_json(os.path.join(folder, STATE)) or {}
    staged = before.get("staged")
    if staged and not os.path.isdir(os.path.join(installed, VERSIONS, staged)):   # unbounded: own; an install pruned it
        staged = None
    now = {"checked": datetime.datetime.fromtimestamp(clock()).isoformat(timespec="seconds"), "running": running,
           "found": before.get("found"), "taking": None, "passed_over": None, "staged": staged, "waits_for": None,
           "failure": None,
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
    carried = _record(dict(before, staged=now["staged"])) if now["staged"] else {}
    if carried:
        now["switch"] = carried   # the switch's, of the version that stays staged; a person's day whichever is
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
    if not deploy.VERSION_NAME.match(running or ""):
        raise Refused("the running version %s is not a release's: only a release updates itself" % running)
    machine = deploy.machine(home)
    newest = release.find(machine, get)
    now["found"] = newest.tag if newest else None
    if newest is None or not deploy.newer(newest.tag, running):
        now["staged"] = None   # nothing newer is published: one staged before was withdrawn
        return
    failed = host.rolled_back_from(installed)
    if failed and not deploy.newer(newest.tag, failed):
        now["staged"], now["waits_for"] = None, WAITS_FOR_NEWER % failed
        return
    listed = []

    def channel():   # every release of the channel newer than the running one, asked of GitHub once a check
        if not listed:
            listed.append(release.listed(machine, running, get))
        return listed[0]
    taking, why = _first_that_opens(newest, machine, home, channel, get, failed)
    if taking is None:
        now["staged"] = None   # every release of the channel was judged, the staged one among them
        raise release.ReleaseRefused("TagPup %s is not taken: %s" % (newest.tag, why))
    now["taking"], now["passed_over"] = taking.tag, why
    if taking.tag != now["staged"]:
        if now["staged"] and (now["staged"] > taking.tag or now["staged"] not in {each.tag for each in channel()}):
            now["staged"] = None   # judged and refused by this check (newer than what it takes), or withdrawn
        go_on()
        _stage(taking, machine, installed, home, go_on, get, run, starts)
        now["staged"] = taking.tag
    now["waits_for"] = WAITS_FOR_SWITCH


def _first_that_opens(newest, machine, home, channel, get, failed=None):
    """The newest release newer than the running version, up to `newest`, that can be taken here (`_takes`: a required
    stop when it is not `newest`), among `channel()`, but `failed` (rolled back from), and why `newest` is not taken:
    (it, None) for `newest`; (an older one, why); (None, why) when none can."""
    why = _takes(newest, machine, home, get)
    if why is None:
        return newest, None
    for each in channel():
        if each.tag < newest.tag and each.tag != failed and _takes(each, machine, home, get) is None:
            return each, why
    return None, why


def _takes(each, machine, home, get):
    """None when the release `each` can be taken here, else why not, a clause of "it" (the state's `passed_over`), from
    its release.json beside its zip (release.beside), before anything of it is downloaded: in a container its lock of
    the machine's variant (release.lock_named) is the image's (attestation.needs_a_newer_image, by the hash; none named
    is not the image's, and an image's lock that cannot be read takes nothing), and every library of the home opens it
    or is brought forward by it (NOT_OPENED)."""
    manifest = release.beside(each, machine, get)
    if host.IN_A_CONTAINER:
        why = attestation.needs_a_newer_image(release.lock_named(manifest, machine.variant), attestation.IMAGE,
                                              hashed=True)
        if why:
            return why
    return NOT_OPENED if release.refusing(release.libraries_judged(manifest, home)) else None


def _stage(taking, machine, installed, home, go_on, get, run, starts):
    """Download `taking` and install it (tagpup.deploy.install: room, take, its environment, its --check, the prune)."""
    download = os.path.join(installed, UPDATES, taking.tag + deploy.PARTIAL)
    try:
        paths = release.fetch(taking, download, machine, get)
        go_on()
        install.install(installed, home, paths[release.ZIP % taking.tag], machine.variant, tag=taking.tag,
                        verify=release.attested_by(machine.repo, run), say=lambda line: logger.info("Update: %s", line),
                        wait=INSTALL_WAIT, run=run, starts=starts, go_on=go_on)
    except install.Busy:   # an install under way: nothing wrong, the next check goes on
        raise _NotNow(WAITS_FOR_INSTALL) from None
    finally:
        shutil.rmtree(download, ignore_errors=True)   # what is left, the next check removes


# --- the switch ----------------------------------------------------------------------------------------------------

class Switch:
    """The switch of the server running version `running` from `installed`, for the home `home` (the module's doc).
    `drain(quiet, cut)` is the server's drain for an unattended update (Lifecycle.drain_unattended), `resume()` takes work
    again (Lifecycle.resume), `ending(act)` does `act()` only while still drained and keeps the server closed after it
    (Lifecycle.end_drained), `end()` ends the serve; `switched` names the version once current.txt names it. `clock` is
    the wall clock DEFERRED is kept in, across a restart."""

    def __init__(self, installed, home, running, drain, resume, ending, end, asked=STAGED, clock=time.time):
        self.installed, self.home, self.running = installed, home, running
        self._drain, self._resume, self._ending, self._end, self._asked = drain, resume, ending, end, asked
        self._clock = clock
        self._stop = threading.Event()
        self.switched = None

    def start(self):
        threading.Thread(target=self._loop, name="UpdateSwitchThread", daemon=True).start()

    def stop(self):
        self._stop.set()
        self._asked.set()

    def _loop(self):
        wait = FIRST_SWITCH_AFTER
        while not self._stop.is_set():
            self._asked.wait(wait)   # a check that staged, or the next ask while the server is busy
            if self._stop.is_set():
                return
            self._asked.clear()
            try:
                again = self.once()
            except Exception:
                logger.exception("The switch to a staged version failed")
                again = False   # the next check that stages asks again: never a drain a minute
            if self.switched:
                return
            wait = SWITCH_EVERY if again else None

    def once(self):
        """One try: True when it is to be tried again soon (the server busy, a check or an install under way); False
        when switched, or nothing to switch to, or failed: the next check that stages asks again (STAGED)."""
        folder = os.path.join(self.installed, UPDATES)
        os.makedirs(folder, exist_ok=True)
        fd = byte_lock.try_lock(os.path.join(folder, CHECK_LOCK))
        if fd is None:
            return True   # a check: it wakes the switch again when it stages
        locks = [byte_lock.Lock(os.path.join(self.installed, name)) for name in (deploy.INSTALL_LOCK,
                                                                                 launcher.HANDOVER_LOCK)]
        taken = []
        try:
            for lock in locks:
                if not lock.acquire():
                    self._keep(waits_for=WAITS_FOR_INSTALL)
                    return True
                taken.append(lock)
            return self._once()
        finally:
            for lock in taken:
                lock.release()
            byte_lock.unlock(fd)
            os.close(fd)

    def _keep(self, check=None, **switch):
        """The state as it is, the switch's own record (`switch` in the state: what it waits for and its failures in a
        row, for the version staged) changed by `switch`, and the check's keys `check` (the switch consumes the version
        it switches to or refuses); written only when that changes it. The check carries the record while that version
        stays staged, so neither writer overwrites the other's."""
        path = os.path.join(self.installed, UPDATES, STATE)
        before = launcher.read_json(path) or {}
        record = _record(before)
        record.update(switch, version=before.get("staged"))
        after = dict(before, switch=record)
        after.update(check or {})
        if after != before:
            launcher.write_json(path, after)

    def _staged(self):
        """The version staged when it is one this server may switch to now, else None."""
        staged = (launcher.read_json(os.path.join(self.installed, UPDATES, STATE)) or {}).get("staged")
        if not staged or _held(self.installed) or not deploy.newer(staged, self.running or ""):
            return None
        if serving.read_current(self.installed) != self.running:
            return None   # installed by hand since this server started: the host starts that one
        return staged if os.path.isdir(os.path.join(self.installed, VERSIONS, staged)) else None   # unbounded: own

    def _refused(self, staged):
        """{library: why} the staged release's own release.json refuses; raises what makes the switch a failure."""
        manifest = launcher.read_json(os.path.join(self.installed, VERSIONS, staged, release.MANIFEST))
        if not manifest:
            raise release.ReleaseRefused("versions\\%s holds no %s" % (staged, release.MANIFEST))
        return release.refusing(release.libraries_judged(manifest, self.home))

    def _once(self):
        staged = self._staged()
        if staged is None:
            return False
        try:   # first with the server serving, so a release that cannot be taken costs no drain
            refused = self._refused(staged)
        except (Refused, Unavailable, OSError) as e:
            return self._failed(str(e) or type(e).__name__)
        if refused:
            return self._failed(self._cannot_open(staged, refused), staged=None)
        record = _record(launcher.read_json(os.path.join(self.installed, UPDATES, STATE)) or {})
        now = self._clock()
        since, last = record.get(DEFERRED), record.get(REFUSED)
        if since is None or last is None or now - last > BROKEN_AFTER:
            since = now   # the one place the day is judged: a run of refusals broken off is not counted
        answer = self._drain(launcher.QUIET, cut=now - since >= DEFER_AT_MOST)
        if not answer.get("drained"):
            self._keep(waits_for=", ".join(answer.get("waiting_for") or []) or WAITS_FOR_SWITCH,
                       **{DEFERRED: since, REFUSED: now})
            return True
        try:
            if _held(self.installed):   # Hold pressed while it drained
                self._resume()
                return False
            refused = self._refused(staged)   # again, drained: a library copied in meanwhile
            if refused:
                self._resume()
                return self._failed(self._cannot_open(staged, refused), staged=None)
            if not self._ending(lambda: serving.write_current(self.installed, staged)):
                self._resume()   # drained too long ago: work taken again, or taken now
                self._keep(waits_for=WAITS_FOR_SWITCH)
                return True
        except (Refused, Unavailable, OSError) as e:
            self._resume()
            return self._failed(str(e) or type(e).__name__)
        except BaseException:
            self._resume()   # drained and not switched: never left closed
            raise
        self.switched = staged
        logger.info("Switched to TagPup %s: current.txt names it; ending this server for the host to start it.", staged)
        try:
            self._keep({"staged": None, "taking": None, "passed_over": None, "waits_for": None, "switch": None})
        except OSError:
            logger.warning("The update's state was not written; the next check writes it.", exc_info=True)
        self._end()
        return False

    @staticmethod
    def _cannot_open(staged, refused):
        return "release %s cannot open %s" % (staged, "; ".join(
            "%s (%s)" % (name, why) for name, why in sorted(refused.items())))

    def _failed(self, why, **check):
        """Count a failed switch in its own record (said after SAY_AFTER in a row, as a check's): False, for the next
        check that stages asks again."""
        record = _record(launcher.read_json(os.path.join(self.installed, UPDATES, STATE)) or {})
        failure = _without_folders(why, installed=self.installed, home=self.home)
        logger.warning("The switch to a staged version failed: %s", failure)
        self._keep(check, waits_for=None, failure=failure, failures=int(record.get("failures") or 0) + 1)
        return False
