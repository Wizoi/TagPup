"""The Activity page and what it asks: the background work of every library, in one place
(docs/ARCHITECTURE.md, phase 8.5). It is served at /activity/ -- not under a
library's address: it covers every library in the home's data folder.

Modelled on how Immich (Jobs), Jellyfin (Scheduled Tasks, Logs), Hangfire and Sidekiq
(history, failures kept in view, run now) and Home Assistant (logs by source, filtered,
raw, downloaded) show background work. What it asks:

- GET /api/activity/now, which the page asks every few seconds while it is in view: what
  runs now (activity.runs_now: the runs running in any process -- their `running` rows, an
  index the CLI runs among them, each with its parent, how far it got and whether it is
  stuck -- with what this process's index queue and folder watcher add), each library's
  Suggest runs, and whether the server takes work or waits to move onto a new version,
  serialised as the page reads it. Cheap: memory, and small reads of each library's `job_runs`. Each library also lists its batches of photo files, running or
  waiting (tagpup.services.batches), with the counts of their files.
- GET /api/activity/batches: those batches alone, of every library; POST /api/activity/batches/cancel stops one of
  this process's at its chunk, or never starts it.
- GET /api/activity/jobs: each recurring job, why it is scheduled, and for each library
  its last runs, what each changed as counts and why a failed one failed, and when it is
  due; and Needs you (activity.needs_you): each job whose failures ask the owner to act, with
  what happened and the next step (a resource warning is not one: it is in /attention); POST /api/activity/jobs/run runs one now, on
  the recurring jobs' runner; POST /api/activity/resources/dismiss dismisses a resource warning
  (the `body` of the Dismiss action of its item of attention).
- GET /api/activity/resources?days=7: this PC's resource records as the Resources section draws them
  (resource_health.graphs): every layer's samples as series down-sampled on the server, the events whole with their
  dismissed state, and the ceilings in force with the path of this PC's ceilings file.
- GET /api/activity/storage[?again=1]: every folder TagPup fills on its own, its size, files, oldest item and its disk's
  free space (tagpup.services.storage.look: kept 5 minutes; `again`, Look again, walks now).
- POST /api/activity/models/unload: Unload models now (the server's section); /server says
  what is loaded.
- GET /api/activity/updates: the update check's state (tagpup.deploy.updater.state, through the runtime), in a server
  the host started, where the job `updates` is registered; elsewhere only that it does not check (its updates are
  installed by hand). POST /api/activity/updates/check (Check now: that job started on the runner, one run at a time)
  and /api/activity/updates/hold (Hold updates, or let them go on: who did, at which door, is logged).
- POST /api/alerts/set {"server", "topic"}, /api/alerts/remove and /api/alerts/test: the
  phone alerts' settings (tagpup.services.alerts), written only here, the server being their one writer (owner,
  2026-12-30, Q-H10), and a test alert sent now; asked by the CLI (`tagpup_cli.py alerts`). This PC's own browser's
  alone (security.own_browser, beside THIS_PC_ONLY, which refuses them at the remote door whoever asks): never a proxy
  on this PC. Each answers `alerts`, "set" or "not set", never the server or the topic.
- GET /api/activity/public-address, POST /api/activity/public-address/close {"sentence"} and
  /api/activity/public-address/open: the public address's switch (tagpup.services.public_door), the server its one
  writer (owner, 2026-12-30, Q-H10): Close the public address and Open the public address, asked by Admin and by the
  CLI (`tagpup_cli.py public-address`); at this PC its own browser's alone (security.own_browser), at the private
  address the admin's, who confirms before opening (accounts.unconfirmed).
- GET /api/activity/sync, /snapshots, /server, /timeline: each library's syncs and
  watched folders, its snapshots, the server, and one timeline of what was done.
- GET /api/activity/home and /api/activity/libraries: what the home is now (tagpup.services.home_status): the doors and
  who is signed in at each, the version running and installed, the last hand-over's time, the values fixed outside the
  pages; and a row a library. Asked as a tab is shown, never by the page's poll.
- GET /api/activity/security: every security value, grouped by what it protects, each with its default
  (tagpup.services.security_values, docs/plans/security-page.md), the values held in tagpup/web, tagpup.logs and
  tagpup.jobs given to it as a `Held` read from their constants at each ask; never kept by a browser (no-store).
  POST /api/activity/security/set {"key", "value"}: one editable value changed, in its unit
  (accounts.change_security_value), gated as the public address's switch (_may_switch; the owner's answer Q3): at this
  PC its own browser's alone, at the private address the admin's, who confirms first (accounts.unconfirmed).
- GET /api/activity/attention: what waits for the admin and how many (activity.attention), one item per cause: the
  Admin entry's count. GET /api/activity/overview: that and the cards' facts (home_status.overview).
- GET /api/activity/changes?by=&what=&days=&limit=: every library's History as one list (activity.changes), each line
  naming its library; an undo is that library's own route, /<library>/api/history/<id>/undo. GET
  /api/activity/looked?who=&days=: what people looked at, over every library (usage.looked). Nothing is withheld from
  the admin in either, as in each library's own.
- GET /api/activity/logs and /api/activity/logs/<name>[/raw|/download]: the logs in
  data/logs, each in its group (a program's own, a run's: tagpup.logs.group_of), read from the end and never whole
  (tagpup.logs.read).
- GET /api/activity/logs/errors: how many errors each log's current file holds (tagpup.logs.error_counts), asked beside
  the list, which never waits for it.

It answers this PC, and the admin signed in at the private door (DECISIONS 2026-12-20): at the local door a request
from any other address is refused 403 whatever address the server listens on (tagpup.web.security.THIS_PC_ONLY); at
the remote door each route is the admin's (tagpup.web.auth.NEEDS, ADMIN; a route added with no row there is refused),
and the blueprint is not registered at the public door (tagpup.web.app). What it
shows names folders -- the watched roots, the log lines, a failed run's error -- as
the Faces page's own dialogs do.
"""
import logging
import os
import time
import urllib.parse

from flask import Response, abort, current_app, jsonify, request, send_file

from tagpup import config as tagpup_config
from tagpup import launcher, logs
from tagpup import runtime as runtimes
from tagpup.core import library as libraries
from tagpup.core import paths, runs
from tagpup.jobs import recurring, resource_watch
from tagpup.jobs import suggestions as suggestion_jobs
from tagpup.core.result import Unavailable
from tagpup.services import accounts, activity, alerts, batches, home_status, public_door, resource_health, storage
from tagpup.services import indexing
from tagpup.services import job_runs, security_settings, security_values, usage
from tagpup.services import journal
from tagpup.web import accounts_routes, auth, history_routes, share_routes
from tagpup.web import lifecycle as lifecycles
from tagpup.web import responses, security
from tagpup.web.identity import oidc
from tagpup.web.libraries import NO_CACHE, page_blueprint

logger = logging.getLogger(__name__)

#: The page's folder, beside the other pages, and its route (tagpup.core.library.ROUTES).
PAGE = libraries.ACTIVITY_PAGE
routes = page_blueprint(PAGE)      # the page, its modules and the shared files: one server of them for every page

#: A job's runs listed when the page asks for no number, and the most; the same for the timeline.
RUNS, MOST_RUNS = 10, 50
TIMELINE, MOST_TIMELINE = 50, 500
#: Log records when the page asks for no number, and the most.
LINES, MOST_LINES = 200, 1000


# ---- What it reads from -------------------------------------------------------------------

def _libraries():
    """Every library in the home's data folder: the test libraries for a server started on
    one, as the picker offers them."""
    startup = current_app.config.get("STARTUP_LIBRARY")
    test_mode = startup is not None and libraries.is_test_library(os.path.basename(startup.path))
    return runtimes.home_libraries(test_mode)


def _library_named(name):
    for library in _libraries():
        if library.name.lower() == str(name or "").lower():
            return library
    return None


def _lifecycle():
    return current_app.config["LIFECYCLE"]


def _task(name):
    background = _lifecycle().background
    return background.task(name) if background is not None else None


def recurring_runner():
    """This process's runner of the recurring jobs (tagpup.jobs.recurring.Runner), or None when it runs none (a server a
    test started, TAGPUP_NO_JOBS): Run now's, and the whole sync a folder's Refresh starts (tagpup.web.sync_routes)."""
    return _task(runtimes.RECURRING_JOBS)


def is_syncing(library):
    """Is this process's folder watcher syncing `library` right now? False when it runs none (a test server, a
    TagPup started without its jobs): the answer is what this process knows, not the library's."""
    return any(work.kind == lifecycles.SYNC for work in _lifecycle().under_way(library))


def _stamp(seconds):
    return job_runs.stamp(seconds) if seconds else None


def _int_arg(name, default, most):
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError):
        abort(400, description="%s is a number" % name)
    return max(1, min(value, most))


def _review_url(library_name):
    """Status's Libraries tab with that library's row open at its folders to review (web/activity/libraries.js)."""
    return "/activity/?review=%s#libraries" % urllib.parse.quote(library_name, safe="")


def _logs_for(run, children=None):
    """The logs a run's lines are in, as the page is to read them, the first its own: a run
    of the indexer's own file, then this server's; any other run, this server's, then the
    own files of the runs of the indexer it queued (`children`, activity.index_runs_under). [] for
    none. Named by tagpup.logs alone: the page never spells a log's name."""
    if not run:
        return []
    if run.startswith("index:"):
        return [logs.run_log(indexing.INDEXER_LOG, run), logs.SERVER_LOG]
    return [logs.SERVER_LOG] + [logs.run_log(indexing.INDEXER_LOG, child) for child in (children or {}).get(run, [])]


# ---- Now -----------------------------------------------------------------------------------

def _row(run):
    """A run that has a row, as Now's `jobs` lists it: the run without what this process holds of it."""
    return {key: value for key, value in run.items() if key != "here"}


def _running(every, watching):
    """What runs now in the libraries `every` (activity.runs_now), with what this process's index queues hold, by library,
    and its watcher (`watching`, its status or None)."""
    queues = current_app.config["RUNTIME"].index_queues.values()     # this process's runtime's
    here = activity.Here(queues={queue.library.lower(): queue.now() for queue in queues if queue.library},
                         syncing=watching["syncing"] if watching else None, sync_job=recurring.SYNC, logs_of=_logs_for)
    return activity.runs_now(every, here)["runs"], here.queues


def _watching():
    watcher = _lifecycle().watcher()
    return watcher.status() if watcher is not None else None


@routes.get("/api/activity/now")
def now():
    """What runs now, in this process and any (activity.runs_now), by library: its rows (`jobs`, but this process's own
    index), this process's index (`indexing`: the run under way and the folders waiting), its Suggest runs and its
    batches; the folder watcher's sync (`syncing`). `indexing.ended` names the last runs of this process's index that
    ended (IndexQueue.now), by which a page sees an index end that started and ended between two of its asks, each by its
    `seq`, and `ended_count` and `ended_from` how many ended since which run: what a page did not hear beyond them. A library
    whose runs could not be read is said by /api/activity/jobs' `error`, which its card reads: Now does not say it a
    second time."""
    every = _libraries()
    watching = _watching()
    running, queues = _running(every, watching)
    suggesting = suggestion_jobs.under_way()
    found = []
    for library in every:
        mine = [run for run in running if run["library"] == library.name]
        own = [run for run in mine if run["source"] == activity.QUEUE]
        queue = queues.get(library.name.lower()) or {}   # none: no index asked of it since this server started
        found.append({"name": library.name,
                      "indexing": {"running": next((run["here"] for run in own if run["state"] != activity.QUEUED), None),
                                   "queued": [run["here"] for run in own if run["state"] == activity.QUEUED],
                                   "ended": queue.get("ended", []), "ended_count": queue.get("ended_count", 0),
                                   "ended_from": queue.get("ended_from")},
                      "suggesting": [run for run in suggesting if run["library"].lower() == library.name.lower()],
                      "jobs": [_row(run) for run in mine if run["run_id"] is not None and run["source"] != activity.QUEUE],
                      "batches": batches.listing(library)})
    status = _lifecycle().status()
    return jsonify({"at": _stamp(time.time()), "libraries": found,
                    "syncing": next((run["here"] for run in running if run["source"] == activity.WATCHER), None),
                    "watching": bool(watching and watching["running"]),
                    "server": {"version": status["version"], "taking_work": status["taking_work"],
                               "requests": status["requests"], "busy": status["busy"]}})


@routes.get("/api/activity/batches")
def batches_now():
    """The batches of photo files running or waiting in every library, whichever process runs them."""
    return jsonify({"batches": [row for library in _libraries() for row in batches.listing(library)]})


@routes.post("/api/activity/batches/cancel")
def cancel_batch():
    """Stop a batch of this process, by the `ticket` /api/activity/batches gives it: a running one ends after its chunk with what
    it wrote applied (History can undo it), a waiting one never starts."""
    body = request.get_json(silent=True) or {}
    library = _library_named(body.get("library"))
    if library is None:
        return responses.error(404, "There is no library called %s" % (body.get("library"),))
    ticket = body.get("ticket")
    if type(ticket) is not int:
        return responses.error(400, "ticket must be a whole number")
    if not batches.cancel(library, ticket):
        return responses.error(404, "This server has no such batch (it may have finished, or another program runs it)")
    return jsonify({"success": True})


# ---- The recurring jobs ------------------------------------------------------------------

def _run_now():
    """The jobs Run now starts, the recurring runner's (POST /api/activity/jobs/run): an index, say, is not one."""
    runner = recurring_runner()
    return tuple(runner.registry.names()) if runner is not None else ()


@routes.get("/api/activity/jobs")
def jobs():
    limit = _int_arg("runs", RUNS, MOST_RUNS)
    listed = []
    libraries = _libraries()
    needs_you = activity.needs_you(libraries, _run_now())
    for library in libraries:
        try:
            done, children = activity.timeline_and_children(library, TIMELINE)
            listed.append({"name": library.name, "jobs": recurring.overview(library, limit=limit),
                           "last_finished": activity.last_finished(done)})
            for job in listed[-1]["jobs"]:
                for run in job["runs"]:
                    run["logs"] = _logs_for(run["run"], children)
        except Exception as e:
            logger.warning("Could not read the jobs of %s: %s", library.name, e)
            listed.append({"name": library.name, "jobs": [], "last_finished": None, "error": responses.told(e)})
    return jsonify({"runs_jobs": recurring_runner() is not None, "check_every": recurring.CHECK_EVERY, "libraries": listed,
                    "needs_you": needs_you})


@routes.get("/api/activity/resources")
def resources_over_time():
    """This PC's resource records of the last `days` days (default and most: as long as they are kept), as the
    Resources section draws them: resource_health.graphs. Records that cannot be read are its `failed`, never none."""
    return jsonify(resource_health.graphs(_int_arg("days", resource_health.DAYS, resource_health.DAYS)))


@routes.get("/api/activity/storage")
def storage_now():
    """Every folder TagPup fills on its own (storage.look), the answer kept a while; `again=1` (Look again) walks now."""
    home = storage.Home(data=tagpup_config.data_dir(), libraries=tuple(_libraries()), logs=logs.log_dir())
    return jsonify(storage.look(home, again=request.args.get("again") == "1"))


@routes.post("/api/activity/resources/dismiss")
def dismiss_resource_warning():
    """Dismiss a resource warning by its `key` (Needs you's): it stays gone until a record after it shows it again.
    Idempotent: a warning not shown (dismissed by another tab, resolved) is `dismissed: 0`."""
    body = request.get_json(silent=True) or {}
    key = body.get("key")
    if not isinstance(key, str) or not key:
        return responses.error(400, "key must be the warning's key")
    try:
        dismissed = resource_health.dismiss(key)
    except (OSError, ValueError) as e:
        return responses.error(503, "TagPup could not dismiss the warning: %s" % responses.told(e))
    return jsonify({"success": True, "dismissed": dismissed})


@routes.post("/api/activity/jobs/run")
def run_job():
    """Run a recurring job now for a library, on the runner of this process's recurring
    jobs: answered once the run has started or been refused (a run holds it already)."""
    body = request.get_json(silent=True) or {}
    runner = recurring_runner()
    if runner is None:
        return responses.error(409, recurring.said("no runner"))
    job = runner.registry.get(body.get("job") or "")
    if job is None:
        return responses.error(404, "There is no recurring job called %s" % (body.get("job"),))
    library = _library_named(body.get("library"))
    if job.per_library and library is None:
        return responses.error(404, "There is no library called %s" % (body.get("library"),))
    outcome = runner.start_job(job.name, library)
    if outcome is None:
        return jsonify({"success": True, "started": None, "run_id": None, "why": recurring.said("not yet")})
    if outcome.ran:
        return jsonify({"success": True, "started": True, "run_id": outcome.run_id,
                        "run": runs.job_tag(outcome.library, outcome.run_id)})
    why = recurring.said(outcome.why)
    return jsonify({"success": False, "started": False, "run_id": None, "why": why,
                    "error": "Not started: %s." % why})


# ---- Updates (docs/plans/server-install-and-updates.md, U5c) -------------------------------------------------------

#: What Status is told of the update check, picked by name from its state (tagpup.deploy.updater.state): what the file
#: may come to hold besides reaches no page unlisted.
UPDATE_FACTS = ("checked", "running", "found", "taking", "passed_over", "staged", "waits_for", "failure", "failures",
                "held", "said")
#: What a server that does not check for updates says of them, and to a write asked of it.
BY_HAND = "Updates are installed by hand on this machine."


def _updating():
    """This process's recurring jobs when they check for updates (the job `updates` registered: a server the host
    started, tagpup.runtime.host_jobs), else None: the owner's installed copy, a checkout, a test's server."""
    runner = recurring_runner()
    return runner if runner is not None and runner.registry.get(recurring.UPDATES) is not None else None


def _updates_said(**more):
    found = runtimes.update_state()
    return jsonify(dict({name: found.get(name) for name in UPDATE_FACTS}, success=True, updates=True, **more))


@routes.get("/api/activity/updates")
def updates():
    """The update check's state, read only; `updates` false and BY_HAND, nothing more, in a server that does not check. A
    state not written yet, or not whole, is no check yet: `checked` null."""
    if _updating() is None:
        return jsonify({"success": True, "updates": False, "message": BY_HAND})
    return _updates_said()


@routes.post("/api/activity/updates/check")
def check_updates_now():
    """Check now: the job `updates` started on this process's runner, answered once it has started or been refused (a
    check under way already: one run, whatever the clicks)."""
    runner = _updating()
    if runner is None:
        return responses.error(409, BY_HAND)
    outcome = runtimes.check_updates_now(runner)
    if outcome is None:
        return jsonify({"success": True, "started": None, "why": recurring.said("not yet")})
    if outcome.ran:
        return jsonify({"success": True, "started": True, "why": None})
    why = recurring.said(outcome.why)
    return jsonify({"success": False, "started": False, "why": why, "error": "Not started: %s." % why})


@routes.post("/api/activity/updates/hold")
def hold_updates():
    """Hold updates (`held` true) or let them go on (false), read by the check: the state as it is then, and
    `changed` 1 when it was not so before."""
    body = request.get_json(silent=True)
    held = body.get("held") if isinstance(body, dict) else None
    if not isinstance(held, bool):
        return responses.error(400, "held must be true or false")
    if _updating() is None:
        return responses.error(409, BY_HAND)
    before = bool(runtimes.update_state().get("held"))
    try:
        now = runtimes.hold_updates(held)
    except OSError as e:
        logger.warning("Could not %s updates: %s", "hold" if held else "resume", e)
        return responses.error(503, "TagPup could not %s updates: try again." % ("hold" if held else "resume"))
    if now != before:
        who = auth.acting()
        logger.info("Updates %s by %s at the %s door.", "held" if now else "resumed",
                    who.login if who else "this PC", security.door())
    return _updates_said(changed=int(now != before))


# ---- Phone alerts ----------------------------------------------------------------------------

def _alerts_answer(act):
    """`act(data folder)`'s Result answered with `alerts` ("set" or "not set") and `changed`; refused with its sentence;
    before `act` runs, a 403 with THIS_PC_ONLY's sentence to anything but this PC's own browser (security.own_browser):
    a proxy on this PC (`tailscale serve`) reaches the local door from this PC's address."""
    if not security.own_browser():
        return responses.error(403, security.this_pc_only(request.path))
    data = tagpup_config.data_dir()
    try:
        result = act(data)
        said = alerts.shown(data)
    except Unavailable as e:
        logger.warning("Phone alerts: %s", e)
        return responses.of(e)
    if result.refused:
        return responses.refused(result, alerts=said)
    return jsonify({"success": True, "alerts": said, "changed": result.changed})


@routes.post("/api/alerts/set")
def set_alerts():
    """{"server", "topic"}: the ntfy server and topic phone alerts go to, written (alerts.save): _alerts_answer's."""
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    return _alerts_answer(lambda data: alerts.save(data, body.get("server"), body.get("topic")))


@routes.post("/api/alerts/remove")
def remove_alerts():
    """The phone alerts' settings removed (alerts.remove): _alerts_answer's, `changed` 0 when none were set."""
    return _alerts_answer(alerts.remove)


@routes.post("/api/alerts/test")
def test_alerts():
    """A test alert sent now (alerts.send_test), answered once the ntfy server took it, 503 with why when it did not:
    _alerts_answer's."""
    return _alerts_answer(alerts.send_test)


# ---- The public address's switch ------------------------------------------------------------

def _public_address_said(data, **more):
    """Whether the public address is closed, and what its visitors are told then (None while open)."""
    closed = public_door.closed(data)
    return jsonify({"success": True, "closed": closed, "sentence": public_door.sentence(data) if closed else None,
                    **more})


def _may_switch():
    """May this request close or open the public address, or change a security value (the owner's answer Q3, one gate
    for both)? At this PC, its own browser's alone (security.own_browser): a proxy on this PC reaches the local door from
    this PC's address. At the private address the Door let only the admin in (auth.NEEDS). Status and Admin > Security
    are told too (_here, may_edit), and draw no control that would be refused."""
    return security.door() != security.LOCAL_DOOR or security.own_browser()


def _switch_public_address(act):
    """`act(data folder, who asks)`'s Result answered as _public_address_said with `changed` and what its details hold;
    refused with its sentence (a confirm with its ways), and an Unavailable with its own; both say `closed`, since a
    close whose accounts write failed has closed the address by its file already. Before `act` runs, a 403 with
    THIS_PC_ONLY's sentence to a request that may not switch it (_may_switch)."""
    if not _may_switch():
        return responses.error(403, security.this_pc_only(request.path))
    data = tagpup_config.data_dir()
    try:
        result = act(data, auth.person())
    except Unavailable as e:
        logger.warning("The public address's switch: %s", e)
        return responses.of(e, closed=public_door.closed(data))
    if result.refused:
        return responses.refused(result, closed=public_door.closed(data))
    return _public_address_said(data, changed=result.changed, ended=result.details.get("ended", 0))


@routes.get("/api/activity/public-address")
def public_address():
    """Whether the public address is closed: _public_address_said's."""
    return _public_address_said(tagpup_config.data_dir())


@routes.post("/api/activity/public-address/close")
def close_public_address():
    """{"sentence": what visitors are told, or none}: the public address closed and the sessions opened there ended
    (public_door.close): `changed` 1 when it was open or told another sentence, `ended` the sessions ended."""
    body = request.get_json(silent=True)
    said = body.get("sentence") if isinstance(body, dict) else None
    return _switch_public_address(lambda data, who: public_door.close(
        data, said, by=who.id if who else None, address=auth.client_address(request.environ)))


@routes.post("/api/activity/public-address/open")
def open_public_address():
    """The public address opened again (public_door.reopen): `changed` 0 when it was open; the admin at the private
    address is asked to confirm first (409 `confirm`)."""
    return _switch_public_address(lambda data, who: public_door.reopen(
        data, who, by=who.id if who else None, address=auth.client_address(request.environ)))


# ---- Sync and the watcher -----------------------------------------------------------------

@routes.get("/api/activity/sync")
def sync_state():
    watching = _watching()
    listed = []
    for library in _libraries():
        entry = {"name": library.name}
        try:
            entry.update(activity.sync_state(library))
            children = activity.index_runs_under(library)
            for which in ("last_whole", "last_folder"):
                if entry.get(which):
                    entry[which]["logs"] = _logs_for(entry[which]["run"], children)
        except Exception as e:
            logger.warning("Could not read the syncs of %s: %s", library.name, e)
            entry["error"] = responses.told(e)
        try:
            roots = runtimes.peek_settings(library).roots
        except Exception:
            roots = []
        watched = {}
        for root in (watching or {}).get("roots", []):
            if library.name in root["libraries"]:
                watched[paths.key(root["path"])] = root
        entry["roots"] = [dict(each, watched=bool(watched.get(paths.key(each["path"]), {}).get("watched")))
                          for each in activity.roots_there(roots)]
        entry["watches"] = sorted({root["path"] for root in watched.values() if root["watched"]}, key=paths.key)
        entry["watcher"] = (watching or {}).get("libraries", {}).get(library.name)
        listed.append(entry)
    return jsonify({"watching": bool(watching and watching["running"]), "libraries": listed})


# ---- Snapshots ----------------------------------------------------------------------------

@routes.get("/api/activity/snapshots")
def snapshot_list():
    listed = []
    for library in _libraries():
        try:
            listed.append(dict(activity.snapshot_list(library), name=library.name))
        except Exception as e:
            listed.append({"name": library.name, "snapshots": [], "bytes": 0, "error": responses.told(e)})
    return jsonify({"libraries": listed, "bytes": sum(each["bytes"] for each in listed)})


# ---- The server ----------------------------------------------------------------------------

def _models():
    """What the server has loaded, for the page: names, whether a run uses them, and since when."""
    state = current_app.config["RUNTIME"].models_state()
    after = state["release_after"]
    if state["loaded"]:
        used = state["last_used"]
        text = "Loaded: %s." % " and ".join(state["loaded"])
        if state["in_use"]:
            text += " In use by %s." % " and ".join(state["held_by"])
        elif used is not None:
            text += " Last used %s ago." % _span(used)
            if after:
                text += " Let go after %d minutes unused." % round(after / 60)
    else:
        text = "Not loaded; loads when Suggest or indexing needs it."
    return {"loaded": state["loaded"], "in_use": state["in_use"], "held_by": state["held_by"],
            "last_used_seconds": state["last_used"],
            "release_after_minutes": round(after / 60, 2) if after else None, "text": text}


def _span(seconds):
    if seconds < 90:
        return "%d seconds" % round(seconds)
    return "%d minutes" % round(seconds / 60)


@routes.post("/api/activity/models/unload")
def unload_models():
    """Unload models now: every model let go and the graphics card given up at once, unless
    a run is using them (a Suggest, the startup warm-up), which is named in a sentence and nothing touched."""
    done = current_app.config["RUNTIME"].unload_models_now()
    if done["busy"]:
        return responses.error(409, "In use by %s: they are let go when it ends." % " and ".join(done["held_by"]),
                               unloaded=[])
    names = done["unloaded"]
    return jsonify({"success": True, "unloaded": names, "models": _models(),
                    "message": ("Unloaded %s; the graphics card is free." % " and ".join(names)) if names
                    else "Nothing was loaded."})


@routes.get("/api/activity/server")
def server():
    lifecycle = _lifecycle()
    status = lifecycle.status()
    background = lifecycle.background
    return jsonify({"models": _models(), "version": status["version"],
                    "taking_work": status["taking_work"], "busy": status["busy"],
                    "running_since": _stamp(lifecycle.started), "pid": os.getpid(),
                    "background": background.names() if background is not None else []})


def _here():
    """What home_status is told of this server (home_status.Here)."""
    lifecycle = _lifecycle()
    status = lifecycle.status()
    return home_status.Here(
        pid=os.getpid(), version=status["version"], started=_stamp(lifecycle.started),
        busy=tuple(status["busy"]), installed=launcher.default_installed(), data=tagpup_config.data_dir(),
        local_names=tuple(name for name in security.allowed_hosts() if name not in security.LOCAL_HOSTS),
        private_names=tuple(security.private_hosts()),
        public_name=security.public_host() if security.public_is_remote() else None,
        private_door=security.REMOTE_DOOR, run_logs=logs.KEEP_RUN_LOGS, may_switch=_may_switch())


@routes.get("/api/activity/home")
def home():
    return jsonify(home_status.home(_here(), _libraries()))


@routes.get("/api/activity/libraries")
def library_rows():
    return jsonify({"libraries": home_status.libraries(_libraries())})


# ---- The security values --------------------------------------------------------------------

def _held():
    """The security values held above the services, read from their constants now (security_values.Held)."""
    from tagpup.web import app as web_app   # here, not at the top: app imports this module
    return security_values.Held(
        threads=web_app.THREADS, local_share=web_app.LOCAL_SHARE, person_share=web_app.PERSON_SHARE,
        connections=web_app.CONNECTIONS, wait_seconds=web_app.WAIT_SECONDS, most_remote_body=web_app.MOST_REMOTE_BODY,
        most_body=web_app.MOST_BODY, retry_after_seconds=responses.RETRY_AFTER_SECONDS,
        picture_seconds=share_routes.PICTURE_SECONDS, passes_a_browser_keeps=share_routes.MOST_HELD,
        events_shown=accounts_routes.EVENTS_SHOWN, provider_timeout=oidc.TIMEOUT, discovery_kept=oidc.DISCOVERY_KEPT,
        provider_away_kept=oidc.AWAY_KEPT, clock_leeway=oidc.LEEWAY, top_addresses=logs.TOP_ADDRESSES,
        addresses_held=logs.ADDRESSES_HELD, refusals_kept_days=logs.REFUSALS_KEPT_DAYS,
        public_seconds=resource_watch.PUBLIC_SECONDS, public_timeout=resource_watch.PUBLIC_TIMEOUT)


def _security_answer(**more):
    """The security values now (security_values.answer), the file named by its whole path at this PC alone: a remote
    admin is told its name; a browser keeps no copy."""
    place = accounts.file_in(tagpup_config.data_dir())
    file = security_settings.beside(place)
    shown = file if security.door() == security.LOCAL_DOOR else os.path.basename(file)
    answer = jsonify(dict(security_values.answer(_held(), place, _may_switch(), shown), **more))
    answer.headers.update(NO_CACHE)
    return answer


@routes.get("/api/activity/security")
def security_values_now():
    """Every security value with its default, the admin's (auth.NEEDS): _security_answer's."""
    return _security_answer()


@routes.post("/api/activity/security/set")
def set_security_value():
    """{"key", "value"}: that value changed, `value` in its unit (accounts.change_security_value): _security_answer's
    with `changed` and `told` (whether the phone was told: phone alerts set and the alert queued); refused with why (400,
    a confirm 409 with its ways); a request that may not change one 403 THIS_PC_ONLY's sentence (_may_switch)."""
    if not _may_switch():
        return responses.error(403, security.this_pc_only(request.path))
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    key = body.get("key") if isinstance(body.get("key"), str) else ""
    length = security_values.value_of(key, body.get("value"))
    if length is None:
        return responses.error(400, "That is no value of a security setting that may be changed.")
    data = tagpup_config.data_dir()
    try:
        result = accounts.change_security_value(accounts.file_in(data), key, length, auth.person(),
                                                auth.client_address(request.environ))
    except Unavailable as e:
        logger.warning("A security value: %s", e)
        return responses.of(e)
    if result.refused:
        return responses.refused(result)
    try:
        told = bool(result.details["told"]) and alerts.shown(data) == alerts.SET
    except Unavailable:   # the phone alerts file unreadable: the value is changed, the phone was not told
        told = False
    return _security_answer(changed=result.changed, told=told)


# ---- The Admin overview ---------------------------------------------------------------------

def _attention(here, looked, unread):
    return activity.attention(looked, unread, activity.Asked(
        run_now=_run_now(), resources=resource_health.warnings(), asking=accounts.asking(accounts.file_in(here.data)),
        running=here.version, installed=launcher.read_current(here.installed), review_url=_review_url))


@routes.get("/api/activity/attention")
def attention():
    """What waits for the admin and how many, one item per cause, read now and kept nowhere (activity.attention)."""
    return jsonify(_attention(_here(), *activity.answering(_libraries())))


def _next_sync(every):
    """When the daily sync is due next, of the library due first; None when this process runs no jobs."""
    if recurring_runner() is None:
        return None
    return min((job["next_due"] for library in every for job in recurring.status(library) if job["name"] == recurring.SYNC),
               default=None)


@routes.get("/api/activity/overview")
def overview():
    here, every = _here(), _libraries()
    return jsonify(home_status.overview(here, every, attention=lambda looked, unread: _attention(here, looked, unread),
                                        running=lambda answers: _running(answers, _watching())[0],
                                        next_sync=_next_sync))


# ---- What was done ---------------------------------------------------------------------------

@routes.get("/api/activity/timeline")
def timeline():
    limit = _int_arg("limit", TIMELINE, MOST_TIMELINE)
    kinds = request.args.get("kinds", "")
    if kinds not in ("", "runs"):
        abort(400, description="kinds is runs, or left out for the changes too")
    entries, children, unreadable = [], {}, []
    for library in _libraries():
        try:
            found, children[library.name] = activity.timeline_and_children(library, limit, changes=kinds != "runs")
            entries += found
        except Exception as e:
            logger.warning("Could not read what was done in %s: %s", library.name, e)
            unreadable.append({"library": library.name, "error": responses.told(e)})
    entries.sort(key=lambda entry: entry["time"] or "", reverse=True)
    for entry in entries[:limit]:
        entry["logs"] = _logs_for(entry["run"], children.get(entry["library"]))
    return jsonify({"limit": limit, "entries": entries[:limit], "more": len(entries) > limit,
                    "unreadable": unreadable})


@routes.get("/api/activity/changes")
def changes():
    """History's filters and bounds (tagpup.web.history_routes), over every library."""
    try:
        since = journal.since_days(request.args["days"]) if request.args.get("days") else None
    except ValueError:
        return responses.error(400, "Say the days as a number (?days=7).")
    return jsonify(activity.changes(
        _libraries(), by=request.args.get("by") or None, kind=request.args.get("what") or None, since=since,
        limit=_int_arg("limit", history_routes.LIMIT, history_routes.MOST), accounts=accounts.file_in(tagpup_config.data_dir())))


@routes.get("/api/activity/looked")
def looked():
    try:
        return jsonify(usage.looked(_libraries(), accounts.people(accounts.file_in(tagpup_config.data_dir())),
                                    who=request.args.get("who") or None, days=_int_arg("days", 30, usage.DETAIL_DAYS)))
    except responses.ANSWERED as why:
        return responses.of(why)


# ---- The logs --------------------------------------------------------------------------------

@routes.get("/api/activity/logs")
def log_list():
    """The logs in data/logs, each with its group, a run's kind and library, and the section the Activity page lists it
    in; the sections in order, each in words and whether it is set aside at first (tagpup.logs.SECTIONS), and how many
    runs' logs of a library and kind are kept. The page groups the logs from it and holds no copy of a section."""
    return jsonify({"folder": logs.log_dir(), "server": logs.SERVER_LOG, "logs": logs.log_files(),
                    "levels": list(logs.LEVELS), "groups": [logs.SYSTEM, logs.RUN], "keep_runs": logs.KEEP_RUN_LOGS,
                    "sections": [{"section": section, "words": words, "aside": aside}
                                 for section, words, aside in logs.SECTIONS]})


@routes.get("/api/activity/logs/errors")
def log_errors():
    """How many errors each log holds in its current file, {name: count}; a log that could not be counted has none."""
    return jsonify(logs.error_counts())


def _offset(name, value):
    if value in (None, ""):
        return None
    try:
        return max(0, int(value))
    except ValueError:
        abort(400, description="%s is an offset in the file, a number" % name)


@routes.get("/api/activity/logs/<name>")
def log_lines(name):
    level = request.args.get("level") or None
    if level is not None and level.upper() not in logs.LEVELS:
        return responses.error(400, "level is one of %s" % ", ".join(logs.LEVELS))
    run = request.args.get("run") or None
    if run is not None and not runs.is_tag(run):
        return responses.error(400, "run is a run's tag, as job:<library>:<id>")
    found = logs.read(name, limit=_int_arg("limit", LINES, MOST_LINES), level=level,
                      text=request.args.get("text") or None, run=run,
                      before=_offset("before", request.args.get("before")),
                      after=_offset("after", request.args.get("after")))
    if found is None:
        why, removed = logs.why_missing(name)
        return responses.error(404, why, removed=removed)
    for record in found["records"]:
        record.pop("text", None)
    return jsonify(found)


@routes.get("/api/activity/logs/<name>/raw")
def log_raw(name):
    data = logs.tail(name)
    if data is None:
        abort(404, description="There is no log called %s in data/logs" % name)
    return Response(data, content_type="text/plain; charset=utf-8", headers=NO_CACHE)


@routes.get("/api/activity/logs/<name>/download")
def log_download(name):
    path = logs.log_path(name)
    if path is None:
        abort(404, description="There is no log called %s in data/logs" % name)
    return send_file(path, mimetype="text/plain", as_attachment=True, download_name=name, max_age=0)
