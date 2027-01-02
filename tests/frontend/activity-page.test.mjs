/**
 * The Activity page (web/activity/; docs/ARCHITECTURE.md, phase 8.5): each section drawn from what the server answers,
 * Now asked again while the page is in view and not while it is hidden, Run now asked first, "Logs for this run" reading
 * that run's lines (on the Logs tab), every request sent under no library, through api.js's form for what covers every
 * library; each tab asking for what it shows and nothing else, kept in the address, a tab left and come back to reading at
 * once; a server that stops answering asked less and less often, each section's silence said in its own head with Try
 * again, its last answer marked old, a drawing's error never taken for the server's, one section's failing poll backing off
 * alone; a section a module changed (Run now, a run ending in Now, More, Cancel, Unload) asked again by its own poll.
 *
 * Now, Needs you, Scheduled jobs, Recent runs and the list of Logs answer from fixtures/activity.json: the real
 * routes' replies on libraries seeded through the real writers (tests/test_activity_page_replies.py), one morning the
 * owner opens the page on a scenario -- quiet, long_sync, stuck, morning; a log's lines are answered here.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { answer, loadApp, FakeServer, flush, closeAllApps, click, pageExports } from "./harness.mjs";

afterEach(() => closeAllApps());

const SERVED = JSON.parse(fs.readFileSync(new URL("./fixtures/activity.json", import.meta.url), "utf8"));
const RESOURCES = JSON.parse(fs.readFileSync(new URL("./fixtures/resources.json", import.meta.url), "utf8")).empty;

const SYNC = {
  watching: true,
  libraries: [
    { name: "harbour", last_in_step: "2026-09-26 09:00:00", review_folders: 0,
      review: { looked_for: "2026-09-26 08:59:00", folders: [] },
      last_whole: { id: 3, started: "2026-09-26 08:59:00", finished: "2026-09-26 09:00:00", seconds: 60, whole: true,
                    in_step: false, found: { renaming: 2, folders_not_looked_at: 3, roots_not_recorded: 2 }, changed: { rows: 0 },
                    change: null, run: "sync:harbour:20260926T085900",
                    logs: ["tagpup_web.log"] },
      last_folder: { id: 4, started: "2026-09-26 09:10:00", finished: "2026-09-26 09:10:02", seconds: 2, whole: false,
                     in_step: false, found: { not_looked_at: 1309, folders_not_looked_at: 1 }, changed: { rows: 0 },
                     change: null, run: "sync:harbour:20260926T091000", logs: ["tagpup_web.log"] },
      roots: [{ path: "D:\\Photos", there: true, watched: true }, { path: "E:\\Archive", there: false, answering: true, watched: false },
              { path: "\\\\nas\\Pictures", there: false, answering: false, away_since: "2026-09-26 08:33:15", watched: false }],
      watches: ["D:\\Photos"], watcher: { last_event: "2026-09-26 09:59:00", pending_folders: 0, whole_pending: false,
                                          last_sync: null, not_watched: false } },
  ],
};

const SNAPSHOTS = {
  bytes: 3000000000,
  libraries: [{ name: "harbour", bytes: 3000000000, snapshots: [
    { name: "daily/20260926_090000", kind: "daily", taken: "2026-09-26 09:00:00", age_seconds: 3600, bytes: 1500000000 },
    { name: "weekly/20260920_090000", kind: "weekly", taken: "2026-09-20 09:00:00", age_seconds: 522000, bytes: 1500000000 },
  ] }],
};

const SERVER = {
  version: "20260926-090000-abc1234", taking_work: true, busy: [], running_since: "2026-09-26 09:00:00",
  pid: 4242, background: ["recurring jobs", "folder watcher"],
};

// The home's own (/api/activity/home, tests/test_the_admin_reads_what_the_home_is_now.py holds its shape): a hand-over waiting, one library behind.
const HOME = {
  success: true,
  doors: [
    { door: "this-pc", name: "This PC", address: "127.0.0.1:8090", names: [], who: "Everything, with no sign-in", listening: true, sessions: null },
    { door: "private", name: "Private address", address: "harbour.example.org", names: ["den.example.org"], who: "people who sign in",
      listening: true, sessions: 3 },
    { door: "public", name: "Public address", address: null, names: [], who: "people who sign in", listening: false, sessions: 0 },
  ],
  version: { running: "20260926-090000-abc1234", installed: "20260926-100000-def5678", started: "2026-09-26 09:00:00", pid: 4242,
             hand_over: { to: "20260926-100000-def5678", busy: ["an index of harbour"], others: [] },
             last_hand_over: { at: "2026-09-26 09:00:05", seconds: 14.2, old: "20260925-1", new: "20260926-090000-abc1234" },
             migrations: { latest: 1000, waiting: [{ name: "lighthouse", version: 999, pending: 1 }], refused: [],
                           unread: [{ name: "pier", error: "file is not a database" }] } },
  public_address: { closed: false, may_switch: true },
  phone_alerts: "not set",
};

function records(messages, run = null) {
  return {
    name: "tagpup_web.log", bytes: 20480, start: 100, end: 20480, looked_at: 20380, complete: false, rotated: false,
    records: messages.map((message, i) => ({ time: `2026-09-26 10:00:0${i}`, ms: 0, level: "WARNING", thread: "MainThread",
                                             logger: "tagpup.web", runs: run ? [run] : [], message, offset: 100 + i })),
  };
}

/** A server answering `scenario`'s Now, jobs and timeline; `first` routes answered ahead of them. */
function server(scenario = "morning", overrides = {}) {
  const fake = new FakeServer();
  if (overrides.first) for (const [match, body] of overrides.first) fake.on(match, body);
  const served = SERVED[scenario];
  return fake
    .on("/api/activity/now", served.now)
    .on("/api/activity/jobs/run", { success: true, started: true, run_id: 13, run: "job:breakwater:13" })
    .on("/api/activity/jobs", served.jobs)
    .on("/api/activity/sync", SYNC)
    .on("/api/activity/snapshots", SNAPSHOTS)
    .on("/api/activity/server", SERVER)
    .on("/api/activity/home", HOME)
    .on("/api/activity/libraries", served.libraries)
    .on("/api/activity/timeline", served.timeline)
    .on("/api/activity/resources", RESOURCES)
    .on("/api/activity/logs/errors", { "tagpup_web.log": 2, "tagpup_mcp.log": 0 })
    .on("/api/activity/logs/", (url) => records(url.includes("run=") ? ["the run's line"] : ["slow: GET /api/tags took 1.20s"]))
    .on("/api/activity/logs", served.logs);
}

const TABS = ["now", "jobs", "libraries", "resources", "logs"];

/** The page opened at the address of `tab` ('' its plain address, which shows Now). */
function open(t, fake = server(), every = 5000, tab = "") {
  return loadApp("activity", { t, server: fake, url: `http://localhost:8090/activity/?every=${every}${tab && `#${tab}`}` });
}

const openTab = (window, id) => click(window, window.document.getElementById(`tab-${id}`));
const said = (document, section) => document.getElementById(`${section}-status`).textContent;

/** The library's row, and the row it opens to (null while it is closed). */
const row = (document, library) => document.querySelector(`tr.library-row[data-library="${library}"]`);
const opened = (document, library) => document.querySelector(`tr.library-detail[data-library="${library}"]`);
const openRow = (window, library) => click(window, row(window.document, library).querySelector("button.open-library"));

const card = (document, library) => document.querySelector(`#now-body .now-library[data-library="${library}"]`);
const asked = (fake, route) => fake.urls().filter((url) => url === route).length;
const posted = (fake) => fake.calls.filter((call) => call.method === "POST");

/** Until `done()` holds, failing saying `what` after `ms`: a page that never gets there fails, never hangs the run. */
async function settled(done, what, ms = 5000) {
  const end = Date.now() + ms;
  while (!done()) {
    if (Date.now() > end) assert.fail(`gave up waiting: ${what}`);
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
}

/** Until the page has asked `route` `times` more times, and drawn the answer; failing, never hanging, if it does not. */
async function polled(window, fake, route, times = 2) {
  const from = asked(fake, route);
  await settled(() => asked(fake, route) >= from + times, `${route} asked ${times} more times`);
  await flush(window, 4);
}

describe("Now: a card a library, its runs as a tree, in the server's words", () => {
  test("the watcher's whole sync is one line with the library's sync row, at its folder, this process's index beneath it", async (t) => {
    const { document, window } = await open(t, server("long_sync"));
    await flush(window, 8);
    const harbour = card(document, "harbour");
    const top = [...harbour.querySelectorAll(":scope > ul.run-tree > li.run")];
    assert.deepEqual(top.map((li) => li.dataset.label), ["sync (folder watcher)"], "one line for the sync, not two");
    assert.match(top[0].textContent, /walking the folders again/);
    assert.match(top[0].textContent, /812 folders, 20,417 photo files/);
    assert.match(top[0].textContent, /at D:\\TagPup\\Pictures\\harbour\\2019\\Regatta/);
    assert.match(top[0].textContent, /running 14 min, last progress 5 s ago/);
    // This process's own index (its queue's) nests by its row's parent, as every run does, its phase in the server's words.
    const beneath = [...top[0].querySelectorAll(":scope > ul.run-tree > li.run")];
    assert.deepEqual(beneath.map((li) => li.dataset.label), ["index of Regatta 2019"], "the index it queued is under it");
    assert.match(beneath[0].querySelector(".phase").textContent, /^reading metadata$/);
    assert.equal(beneath[0].querySelector("progress").getAttribute("aria-valuetext"), "1%, reading metadata");
    assert.match(beneath[0].textContent, /running 4 min, last progress 3 s ago/);
    // The library with nothing running says so, and what finished in it last.
    assert.match(card(document, "lighthouse").textContent, /^lighthouseNothing is running\. The last, .+, finished .+ ago\.$/);
    assert.ok(card(document, "lighthouse").closest(".now-idle-list"), "an idle library is a line in one card, not a card of its own");
    assert.equal(harbour.closest(".now-idle-list"), null, "a library with a run keeps its own card");
    assert.equal(document.getElementById("updated").textContent, "read 15:27:20");
  });

  test("the watcher's line joins the row the server says is its, not any sync row", async (t) => {
    // The server names the watcher's run (`source: "watcher"`); a sync row it does not name is a run of its own.
    const long = SERVED.long_sync.now;
    const harbour = long.libraries[0];
    const jobs = harbour.jobs.map((row) => ({ ...row, source: "row" }));
    const apart = { ...long, libraries: [{ ...harbour, jobs }, ...long.libraries.slice(1)] };
    const { document, window } = await open(t, server("long_sync", { first: [["/api/activity/now", apart]] }));
    await flush(window, 8);
    const top = [...card(document, "harbour").querySelectorAll(":scope > ul.run-tree > li.run")];
    assert.deepEqual(top.map((li) => li.dataset.label), ["sync (folder watcher)", "sync"]);
  });

  test("a run is stuck only when its last progress is over five minutes old; one that said none is not", async (t) => {
    const stuck = SERVED.stuck.now;
    const [harbourNow, lighthouseNow] = stuck.libraries;
    const running = { ...harbourNow.indexing.running, progressed: null, said: null };
    const silent = { ...stuck, libraries: [{ ...harbourNow, indexing: { ...harbourNow.indexing, running } }, lighthouseNow] };
    const { document, window } = await open(t, server("stuck", { first: [["/api/activity/now", silent]] }));
    await flush(window, 8);
    const lighthouse = card(document, "lighthouse");
    assert.match(lighthouse.textContent, /stuck/);
    assert.match(lighthouse.textContent, /writing the tags into the files/);
    assert.match(lighthouse.textContent, /2 of 9 folders done, 14 written, 40 already current/);
    assert.match(lighthouse.textContent, /no progress for 12 min; the share may be away/);
    const harbour = card(document, "harbour");
    assert.equal(harbour.querySelector(".run-line.stuck"), null);
    assert.match(harbour.querySelector('li.run[data-label="index of Regatta 2019"]').textContent, /no progress said yet/);
  });

  test("this process's own index: its queue's words and bar, the folder waiting behind it and Suggest beside", async (t) => {
    const long = SERVED.long_sync.now;
    const harbour = { ...long.libraries[0],
      suggesting: [{ library: "harbour", folder: "Lakes", status: "running", completed: 3, total: 9 }] };
    const { document, window } = await open(t, server("long_sync", { first: [["/api/activity/now", { ...long, libraries: [harbour] }]] }));
    await flush(window, 8);
    const sync = card(document, "harbour").querySelector('li.run[data-label="sync (folder watcher)"]');
    const index = sync.querySelector('li.run[data-label="index of Regatta 2019"]');
    assert.ok(index, card(document, "harbour").textContent);
    assert.equal(index.querySelector("progress").getAttribute("value"), "1");
    assert.match(index.textContent, /Reading metadata: 15% \(120\/800\)/, "the queue's own message: the graphics card's wait is said there");
    assert.match(card(document, "harbour").textContent, /1 waiting.*Harbour Walk/);
    assert.match(card(document, "harbour").textContent, /Lakes.*running, 3 of 9/);
  });

  test("a library with nothing running says what finished in it last, whatever the timeline of every library holds", async (t) => {
    const cut = { entries: [], more: true, limit: 50 };
    const { document, window } = await open(t, server("morning", { first: [["/api/activity/timeline", cut]] }));
    await flush(window, 8);
    assert.match(card(document, "jetty").textContent, /Nothing is running\. The last, sync, finished 2 h ago\./);
    // A server before last_finished: nothing said of the last, never a guess.
    const jobs = { ...SERVED.morning.jobs, libraries: SERVED.morning.jobs.libraries.map(({ last_finished, ...rest }) => rest) };
    const older = await open(t, server("morning", { first: [["/api/activity/jobs", jobs]] }));
    await flush(older.window, 8);
    assert.equal(card(older.document, "jetty").textContent, "jettyNothing is running.");
  });

  test("batches of photo files, running and waiting, with Cancel for this server's own", async (t) => {
    const quiet = SERVED.quiet.now;
    const batches = [
      { ticket: 3, id: 41, operation: "bulk tags", library: "harbour", photos: 60, done: 25, conflict: 1, planned: 34,
        started: 1, state: "running", position: 0, here: true },
      { ticket: 4, id: null, operation: "bulk people", library: "harbour", photos: 40, done: 0, conflict: 0, planned: 0,
        started: null, state: "queued", position: 1, here: true },
      { ticket: null, id: 42, operation: "bulk tags", library: "harbour", photos: 30, done: 2, conflict: 0, planned: 28,
        started: null, state: "running", position: 0, here: false },
    ];
    const now = { ...quiet, libraries: [{ ...quiet.libraries[0], batches }, quiet.libraries[1]] };
    const fake = server("quiet", { first: [["/api/activity/now", now], ["/api/activity/batches/cancel", { success: true }]] });
    const { document, window } = await open(t, fake);
    await flush(window, 6);
    const harbour = card(document, "harbour");
    assert.match(harbour.textContent, /bulk tags.*25 of 60 photos written, 1 changed outside/);
    assert.match(harbour.textContent, /bulk people.*40 photos, 1 ahead; a restart drops it before anything is written/);
    assert.match(harbour.textContent, /2 of 30 photos written \(another program runs it\)/);
    const buttons = harbour.querySelectorAll("button.cancel-batch");
    assert.equal(buttons.length, 2, "another program's batch cannot be cancelled here");
    click(window, buttons[0]);
    await flush(window, 4);
    const posted = fake.calls.filter((call) => call.method === "POST");
    assert.equal(posted.length, 1);
    assert.equal(posted[0].url, "/api/activity/batches/cancel");
    assert.deepEqual(posted[0].body, { library: "harbour", ticket: 3 });
  });

  test("the line read aloud changes with a phase or a ten of percent, never with each poll", async (t) => {
    const long = SERVED.long_sync.now;
    let answer = long;
    const fake = server("long_sync", { first: [["/api/activity/now", () => answer]] });
    const { document, window } = await open(t, fake, 20);
    await flush(window, 8);
    const line = document.getElementById("now-summary");
    assert.equal(line.getAttribute("aria-live"), "polite");
    // Only the line is read aloud: the cards, drawn again at every poll, are not.
    assert.equal(document.getElementById("now-body").getAttribute("aria-live"), null);
    assert.equal(line.textContent,
                 "harbour: sync (folder watcher), walking the folders again. harbour: index of Regatta 2019, reading metadata, 0%.");
    const said = line.firstChild;

    // Three seconds on, more folders walked: the same words, left as they were.
    const [harbourNow, lighthouseNow] = long.libraries;
    const at = (sync, index) => ({ ...long, at: "2026-09-21 15:27:23", libraries: [{ ...harbourNow,
      jobs: [{ ...harbourNow.jobs[0], progress: { ...harbourNow.jobs[0].progress, ...sync } }],
      indexing: { ...harbourNow.indexing, running: { ...harbourNow.indexing.running, ...index } } }, lighthouseNow] });
    answer = at({ counts: { folders: 830, files: 20500 } }, {});
    await polled(window, fake, "/api/activity/now");
    assert.match(document.getElementById("now-body").textContent, /830 folders/);
    assert.equal(line.firstChild, said, "the same words were written again, and read out again");

    // The walk over: said.
    answer = at({ said: "reading what changed" }, { percent: 25 });
    await polled(window, fake, "/api/activity/now");
    assert.equal(line.textContent,
                 "harbour: sync (folder watcher), reading what changed. harbour: index of Regatta 2019, reading metadata, 20%.");

    answer = SERVED.quiet.now;
    await polled(window, fake, "/api/activity/now");
    assert.equal(line.textContent, "Nothing is running.");
  });
});

describe("Now says what waits, and whose library it cannot read", () => {
  test("a library that is none says why on its card, the others drawn; what waits is counted, and led to", async (t) => {
    const fake = server("morning", { first: [["/api/activity/attention", { success: true, items: [], count: 3, stale: [{ source: "sync", error: "locked" }] }]] });
    const { document, window } = await open(t, fake);
    await flush(window, 8);
    assert.match(card(document, "pier").textContent, /Could not read this library: file is not a database/);
    assert.doesNotMatch(card(document, "pier").textContent, /Nothing is running/, "it cannot know");
    assert.match(card(document, "jetty").textContent, /Nothing is running\. The last, sync, finished 2 h ago\./);
    const waiting = document.getElementById("waiting");
    assert.equal(waiting.textContent, "3 things need attention, not all read just now. See Admin");
    assert.equal(waiting.querySelector("a").getAttribute("href"), "/workbench/#admin");
  });
});

describe("the other sections", () => {
  test("Scheduled jobs: each run with its counts and error, a failure flagged, its runs unfolded", async (t) => {
    const { document, window } = await open(t, server(), 5000, "jobs");
    await flush(window, 6);
    const jobs = document.getElementById("jobs-body");
    const sync = jobs.querySelector('.job-card[data-job="sync"]');
    assert.match(sync.textContent, /catch-up/);
    const breakwater = sync.querySelector('tr.job[data-library="breakwater"]');
    assert.ok(breakwater.classList.contains("failing"), "a failed last run is flagged");
    assert.match(breakwater.textContent, /failed last time/);
    assert.match(breakwater.textContent, /The network share C: is not answering just now/);
    assert.ok(!sync.querySelector('tr.job[data-library="jetty"]').classList.contains("failing"),
              "an abandoned run is not a failure");
    assert.equal(sync.querySelectorAll("button.run-now").length, 4);
    click(window, sync.querySelector('tr.job[data-library="harbour"] button.fold'));
    const unfolded = jobs.querySelectorAll('.job-card[data-job="sync"] tr.run');
    assert.equal(unfolded.length, 2);
    assert.match(unfolded[0].textContent, /done/);
    // A sync job's run names its sync's record, which pairs the two in What happened: an id, never said as a count.
    assert.doesNotMatch(jobs.textContent, /record \d/, "a record's id is no count");
  });

  test("a library's row opened: its folders, its syncs, its folders to review and its snapshots", async (t) => {
    const { document, window } = await open(t);
    await flush(window, 6);
    openTab(window, "libraries");
    await flush(window, 6);
    assert.equal(opened(document, "harbour"), null, "a row opened by itself");
    openRow(window, "harbour");
    const sync = opened(document, "harbour");
    assert.match(sync.textContent, /D:\\Photos/);
    assert.match(sync.textContent, /E:\\Archive/);
    assert.match(sync.textContent, /missing/);
    // A root on a share asleep is not answering, never missing.
    const asleep = [...sync.querySelectorAll("ul.roots li")].find(li => /nas/.test(li.textContent));
    assert.match(asleep.textContent, /share not answering since 08:33/, "since when, to the minute");
    assert.doesNotMatch(asleep.textContent, /missing/);
    // A sync that could not look at a folder on a share asleep says so, and is not in step; a record an older TagPup wrote
    // has no roots_not_recorded: its folder is one not looked at, no root unrecorded.
    const line = label => [...sync.querySelectorAll("div.fact")].find(fact => fact.textContent.startsWith(label));
    const NOT_LOOKED_AT = /1 folder not looked at \(a share not answering, a folder not listable, or a mount not confirmed\)/;
    assert.match(line("Last folder sync").textContent, NOT_LOOKED_AT);
    assert.doesNotMatch(line("Last folder sync").textContent, /mounts recorded/);
    assert.match(sync.textContent, /not in step/);
    // A new server's first whole sync of two roots, a share asleep besides: the roots said apart from the folder (#6835).
    // A mount not confirmed keeps a root unrecorded sync after sync: no removal at the next sync is promised.
    assert.match(line("Last whole sync").textContent,
                 /2 roots with no mounts recorded by an earlier sync: nothing removed under them. A sync that confirms every mount under a root records it, and the one after removes what is gone/);
    assert.doesNotMatch(line("Last whole sync").textContent, /until the next sync/);
    assert.match(line("Last whole sync").textContent, NOT_LOOKED_AT);
    assert.doesNotMatch(line("Last whole sync").textContent, /3 folders/, "the roots were counted among the folders");
    // A whole sync held by a rename not finished says so, and both things that settle it.
    assert.match(sync.textContent, /2 names held by a rename not finished \(until it ends, or TagPup's next start settles it\)/);
    assert.match(sync.querySelector('[data-part="review"]').textContent, /None: .* Looked for at 2026-09-26 08:59\. Sync now/);
    assert.equal(sync.querySelectorAll("tr.snapshot").length, 2);
    assert.match(document.getElementById("libraries-body").textContent, /, snapshots 2\.8 GB/);
    assert.match(sync.querySelector('[data-part="snapshots"]').textContent, /1 h/);
  });

  test("Recent runs the morning after: a tree of what ran, each line how it ended and why; an unreadable library said; More", async (t) => {
    // The server leaves the journal's changes out (`kinds=runs`), as the fake does here.
    const morning = SERVED.morning.timeline;
    const timeline = { ...morning, more: true, entries: morning.entries.filter((entry) => entry.kind !== "change") };
    const fake = server("morning", { first: [["/api/activity/timeline", timeline]] });
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 6);
    const body = document.getElementById("runs-body");
    const runs = timeline.entries;
    assert.ok(runs.length < morning.entries.length, "the morning holds a change of the journal, which is no run");
    assert.equal(body.querySelectorAll("li.entry").length, runs.length + 1, "every run, and the unreadable library");
    const top = [...body.querySelectorAll(":scope > ul.run-tree > li.entry")];
    // The library that is no library says so first; it was only logged before.
    assert.ok(top[0].classList.contains("unreadable"));
    assert.match(top[0].textContent, /pier.*Could not read what ran in this library: file is not a database/);
    // The daily sync is one line, never its job's row and its record's both; the index its job queued is beneath it.
    assert.deepEqual(top.slice(1, 8).map((li) => `${li.dataset.kind} ${li.dataset.library}`),
                     ["job jetty", "sync breakwater", "sync jetty", "index harbour", "sync harbour", "index lighthouse", "sync harbour"]);
    // The watcher's long sync, ended as the sync job ends it: its run and its record one line, its index beneath it.
    const beneath = [...top[5].querySelectorAll(":scope > ul.run-tree > li.entry")];
    assert.deepEqual(beneath.map((li) => li.dataset.kind), ["index"], "the index the sync job queued, under it");
    assert.ok(beneath[0].querySelector('button.run-logs[data-run="index:harbour:20260921T152320-4242-1"]'));
    // How each ended, in a word and why: never colour alone.
    const failed = top[2].querySelector(":scope > .run-line");
    assert.equal(failed.querySelector(".badge").textContent, "failed");
    assert.match(failed.querySelector(".error").textContent, /^The network share C: is not answering just now/);
    assert.match(top[1].querySelector(".error").textContent, /the process that started it stopped before it could record its end/);
    assert.match(top[6].querySelector(".error").textContent, /The indexer stopped answering; its process was ended\./);
    assert.equal(top[3].querySelector(".badge").textContent, "in step");
    assert.equal(top[3].querySelector(".error"), null);
    assert.equal(top[5].querySelector(":scope > .run-line .badge").textContent, "in step");
    assert.match(top[5].querySelector(":scope > .run-line").textContent, /sync of the whole library/);
    assert.match(top[5].querySelector(":scope > .run-line .took").textContent, /^took \d+ (s|min)$/);
    assert.doesNotMatch(body.textContent, /record \d/, "a record's id is no count");
    const more = document.getElementById("runs-more");
    assert.equal(more.disabled, false);
    click(window, more);
    await flush(window, 4);
    assert.ok(fake.urls().some((url) => url === "/api/activity/timeline?kinds=runs&limit=100"), fake.urls().join("\n"));
  });

  test("Recent runs nests a folder sync's index by its syncs, an older server's reply is drawn", async (t) => {
    // A page left open across an update: the reply of a server before `unreadable` and before a sync was paired.
    const entry = (fields) => ({ library: "harbour", time: "2026-09-26 09:10:00", finished: "2026-09-26 09:10:05", seconds: 5,
                                 outcome: "completed", counts: {}, error: null, logs: [], ...fields });
    const timeline = { limit: 50, more: false, entries: [
      entry({ kind: "index", what: "index of 1 folder(s)", id: 7, parent: null, syncs: ["sync:harbour:20260926T091000"],
              run: "index:harbour:20260926T091001-4242-1" }),
      entry({ kind: "index", what: "index of 2 folder(s)", id: 8, parent: 4, syncs: [], run: "index:harbour:20260926T090500-4242-2" }),
      entry({ kind: "sync", what: "sync of one folder", outcome: "in step", id: 6, run: "sync:harbour:20260926T091000" }),
    ] };
    const fake = server("quiet", { first: [["/api/activity/timeline", timeline]] });
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 6);
    const top = [...document.querySelectorAll("#runs-body > ul.run-tree > li.entry")];
    assert.deepEqual(top.map((li) => li.dataset.kind), ["index", "sync"]);
    assert.deepEqual([...top[1].querySelectorAll("li.entry")].map((li) => li.dataset.kind), ["index"]);
  });

  test("every request goes under no library, through api.js", async (t) => {
    const fake = server();
    const { window } = await open(t, fake);
    await flush(window, 6);
    for (const id of TABS) {
      openTab(window, id);
      await flush(window, 4);
    }
    assert.ok(fake.urls().length >= 7);
    // /api/rules is every library's and /api/me the person's, asked under none.
    for (const url of fake.urls().filter((each) => !/api\/(rules|me)$/.test(each))) {
      assert.ok(url.startsWith("/api/activity/"), `asked under a library, or not the Activity routes: ${url}`);
    }
  });

  test("it has no File access section and asks nothing of the deleted probes (a server without the route gives 404)", async (t) => {
    const fake = server();
    const { window } = await open(t, fake);
    await flush(window, 6);
    assert.equal(window.document.getElementById("file-access"), null);
    assert.equal(window.document.querySelector('a[href="#file-access"]'), null);
    assert.deepEqual(fake.urls().filter((url) => url.includes("file-access")), []);
  });
});

describe("Status in tabs: each asks for what it shows, and the address keeps it", () => {
  const ROUTES = { home: "/api/activity/home", libraries: "/api/activity/libraries", jobs: "/api/activity/jobs", server: "/api/activity/server", sync: "/api/activity/sync",
                   snapshots: "/api/activity/snapshots", logs: "/api/activity/logs", resources: "/api/activity/resources?days=7",
                   runs: "/api/activity/timeline?kinds=runs&limit=50" };
  const counts = (fake) => Object.fromEntries(Object.entries(ROUTES).map(([name, route]) => [name, asked(fake, route)]));
  const shownTab = (document) => document.querySelector('[role="tab"][aria-selected="true"]').dataset.tab;
  const panes = (document) => TABS.filter((id) => !document.getElementById(`pane-${id}`).hidden);
  const address = (window) => window.location.pathname + window.location.search + window.location.hash;

  test("quick flips between tabs while the server is slow: each tab's answer in its own, one ask of a section at a time, nothing asked for a tab left", async (t) => {
    const held = [];
    let slow = false;
    const inFlight = {};
    let most = 0;
    const gated = (name, body) => () => {
      inFlight[name] = (inFlight[name] || 0) + 1;
      most = Math.max(most, inFlight[name]);
      const gate = slow ? new Promise((resolve) => { held.push(resolve); }) : Promise.resolve();
      return gate.then(() => { inFlight[name] -= 1; return body; });
    };
    const refused = { success: false, error: "the server is moving onto a new version" };
    const fake = server("morning", { first: [["/api/activity/timeline", gated("runs", SERVED.morning.timeline)],
      ["/api/activity/sync", gated("sync", SYNC)], ["/api/activity/resources", gated("resources", refused)]] });
    const { document, window } = await open(t, fake, 15000);
    await flush(window, 6);
    assert.deepEqual(counts(fake), { home: 1, libraries: 0, jobs: 1, server: 1, sync: 0, snapshots: 0, logs: 0, resources: 0, runs: 0 },
                     "Now asked for another tab's");
    slow = true;
    for (const id of ["jobs", "resources", "jobs", "libraries", "jobs", "resources"]) {
      openTab(window, id);
      await flush(window, 1);
    }
    assert.equal(counts(fake).runs, 1, "a tab come back to asked beside its answer on the way");
    slow = false;
    held.splice(0).forEach((resolve) => resolve());
    await flush(window, 8);
    assert.equal(most, 1, "two reads of one section at once");
    assert.equal(shownTab(document), "resources");
    assert.deepEqual(panes(document), ["resources"]);
    assert.equal(counts(fake).runs, 1, "the runs were asked again after their tab was left");
    assert.match(said(document, "resources"), /moving onto a new version/);
    assert.equal(said(document, "runs"), "");

    const before = counts(fake);
    openTab(window, "jobs");
    await flush(window, 6);
    assert.equal(counts(fake).runs, before.runs + 1, "a tab come back to did not read at once");
    assert.equal(counts(fake).jobs, before.jobs + 1);
    assert.equal(counts(fake).resources, before.resources, "the tab left was asked");
  });

  test("a tab chosen replaces the address, and a reload opens it; the arrow keys, Home and End go along the row", async (t) => {
    const { document, window } = await open(t, server(), 15000);
    await flush(window, 4);
    const steps = window.history.length;
    assert.equal(address(window), "/activity/?every=15000", "the page opened plain wrote an address");
    openTab(window, "libraries");
    assert.equal(address(window), "/activity/?every=15000#libraries");
    const key = async (name, reached) => {
      document.activeElement.dispatchEvent(new window.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true }));
      await flush(window, 1);
      assert.equal(shownTab(document), reached, name);
      assert.equal(document.activeElement.id, `tab-${reached}`, name);
      assert.deepEqual([...document.querySelectorAll('[role="tab"]')].filter((tab) => tab.tabIndex === 0).map((tab) => tab.dataset.tab),
                       [reached], "the row is one stop of the Tab key");
      assert.equal(window.location.hash, `#${reached}`);
    };
    document.getElementById("tab-libraries").focus();
    await key("ArrowRight", "resources");
    await key("End", "logs");
    await key("ArrowRight", "now");
    await key("ArrowLeft", "logs");
    await key("Home", "now");
    assert.equal(window.history.length, steps, "a tab made a step of the history");
    const again = await open(t, server(), 15000, "libraries");
    await flush(again.window, 4);
    assert.equal(shownTab(again.document), "libraries");
    assert.deepEqual(panes(again.document), ["libraries"]);
  });

  test("an old bookmark opens the tab that holds its section now; a hash it does not know, Now", async (t) => {
    for (const [hash, id] of [["needs", "now"], ["server", "now"], ["sync", "libraries"], ["snapshots", "libraries"],
                              ["timeline", "jobs"], ["nothing-here", "now"], ["constructor", "now"]]) {
      const { document, window } = await open(t, server(), 15000, hash);
      await flush(window, 2);
      assert.equal(shownTab(document), id, hash);
      assert.equal(window.location.hash, `#${id}`, hash);
    }
    const { document, window } = await open(t, server(), 15000, "resources");
    const go = async (hash) => {
      window.location.hash = hash;
      await new Promise((resolve) => setTimeout(resolve, 20));
    };
    await go("#limits-of-nothing");
    assert.equal(shownTab(document), "now");
    await go("#sync");   // an old link followed while the page is open
    assert.equal(shownTab(document), "libraries");
  });

  test("Logs for this run opens the Logs tab with the run's lines, though its log is newer than the list", async (t) => {
    const { document, window } = await open(t, server(), 5000, "jobs");
    await flush(window, 8);
    click(window, document.querySelector("#runs-body button.run-logs"));
    await flush(window, 8);
    assert.equal(shownTab(document), "logs");
    assert.equal(window.location.hash, "#logs");
    assert.equal(document.activeElement, document.getElementById("tab-logs"), "the focus was left on a hidden button");
    assert.match(document.getElementById("log-records").textContent, /the run's line/);
  });

  test("Logs' head says when the list was read, not when a poll asked it nothing", async (t) => {
    const { document, window } = await open(t, server(), 15000, "logs");
    await flush(window, 8);
    const { state } = pageExports(window, "web/activity/state.js");
    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    const readAt = state.read.logs;
    assert.ok(readAt, "the list was read when the tab opened");
    await new Promise((resolve) => setTimeout(resolve, 30));
    await touched("logs");   // the list is shown and no log followed: the poll asks the server nothing
    await flush(window, 4);
    assert.equal(state.read.logs, readAt, "a poll that asked nothing was taken for a read");
  });

  test("a section that cannot be read says since when and why, its last answer marked old; Try again asks at once, and only it", async (t) => {
    let refuse = false;
    const fake = server("morning", { first: [["/api/activity/snapshots",
      () => (refuse ? { success: false, error: "the folder of the snapshots is not there" } : SNAPSHOTS)]] });
    const { document, window } = await open(t, fake, 15000, "libraries");
    await flush(window, 6);
    refuse = true;
    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    await touched("snapshots");
    await flush(window, 2);
    assert.match(said(document, "snapshots"),
                 /^Snapshots: Not read since \d\d:\d\d: the folder of the snapshots is not there\. Asking again at \d\d:\d\d:\d\d\. Try again$/);
    const section = document.getElementById("libraries-body").closest("section");
    assert.ok(section.classList.contains("old"));
    openRow(window, "harbour");
    assert.equal(opened(document, "harbour").querySelectorAll("tr.snapshot").length, 2, "its last answer went");
    for (const each of ["libraries", "sync", "library-jobs"]) assert.equal(said(document, each), "", each);

    const before = counts(fake);
    const again = document.querySelector("#snapshots-status button");
    again.focus();
    click(window, again);
    await flush(window, 4);
    assert.equal(counts(fake).snapshots, before.snapshots + 1);
    assert.equal(counts(fake).sync, before.sync);
    assert.equal(document.activeElement, again, "a press that failed again lost the focus");
    refuse = false;
    click(window, again);
    await flush(window, 4);
    assert.equal(said(document, "snapshots"), "");
    assert.ok(!section.classList.contains("old"));
    assert.equal(document.activeElement, document.getElementById("pane-libraries"), "the focus was lost with the button");
  });

  test("the jobs unread from the start: said in Scheduled jobs", async (t) => {
    const fake = server("morning", { first: [["/api/activity/jobs", { success: false, error: "database is locked" }]] });
    const { document, window } = await open(t, fake, 15000);
    await flush(window, 6);
    assert.match(said(document, "jobs"), /^Not read yet: database is locked\./);
    assert.equal(said(document, "server"), "");
  });
});

describe("Now is asked while the page is in view, and not while it is hidden", () => {
  test("hidden, it asks nothing; back, it asks at once", async (t) => {
    const fake = server();
    const { document, window } = await open(t, fake, 30);
    const now = () => asked(fake, "/api/activity/now");
    // A count reached, not a count in a window: a machine busy with other test files asks less often, and still gets there.
    await settled(() => now() >= 3, "the page to ask Now three times at every 30 ms");

    let state = "hidden";
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => state });
    document.dispatchEvent(new window.Event("visibilitychange"));
    await flush(window, 2);
    const hiddenFrom = now();
    await new Promise((resolve) => setTimeout(resolve, 200));
    assert.equal(now(), hiddenFrom, "the page asked while hidden");

    state = "visible";
    document.dispatchEvent(new window.Event("visibilitychange"));
    await flush(window, 2);
    assert.ok(now() > hiddenFrom, "the page did not ask again once it was back in view");
  });

  test("a poll waits for the one before it to be answered", async (t) => {
    const fake = server("morning", { first: [["/api/activity/now", () => new Promise(() => {})]] });
    const { window } = await open(t, fake, 20);
    await new Promise((resolve) => setTimeout(resolve, 150));
    await flush(window, 2);
    assert.equal(asked(fake, "/api/activity/now"), 1);
  });
});

describe("a server that stops answering: the page asks less and less often, says so, and comes back at once", () => {
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  test("answers saying success: false: each wait twice the last, Now's head saying when it asks again; one answer puts it back", async (t) => {
    let refuse = false;
    const fake = server("morning", { first: [["/api/activity/now",
      () => (refuse ? { success: false, error: "database is locked" } : SERVED.morning.now)]] });
    const { document, window } = await open(t, fake, 20);
    await wait(100);
    const updated = document.getElementById("updated");
    assert.match(updated.textContent, /^read /);

    refuse = true;
    const from = asked(fake, "/api/activity/now");
    // Waiting 40, 80, 160 ms between asks, the fourth is 280 ms after the first; every 20 ms it would be 60 ms. A slow machine
    // only makes the time longer, so the lower bound on the time holds under any load, and no window is waited for.
    const began = Date.now();
    await settled(() => asked(fake, "/api/activity/now") - from >= 4, "the fourth ask while the server refuses");
    assert.ok(Date.now() - began >= 150, `four asks in ${Date.now() - began} ms of no answer: it did not back off`);
    assert.ok(asked(fake, "/api/activity/now") - from <= 6, `asked ${asked(fake, "/api/activity/now") - from} times while it refused`);
    assert.match(said(document, "now"), /^Not read since \d\d:\d\d: database is locked\. Asking again at \d\d:\d\d:\d\d\./);

    refuse = false;
    await polled(window, fake, "/api/activity/now", 1);
    assert.equal(said(document, "now"), "", "the head still says the server is not answering");
    const back = asked(fake, "/api/activity/now");
    await settled(() => asked(fake, "/api/activity/now") - back >= 4, "one answer to put it back to every 20 ms", 2000);
  });

  test("no answer at all (api.js asks once more after 1.5 s): Now's head says so, and the next answer puts it back", async (t) => {
    let down = false;
    const fake = server("morning", { first: [["/api/activity/now",
      () => (down ? Promise.reject(new TypeError("Failed to fetch")) : SERVED.morning.now)]] });
    const { document, window } = await open(t, fake, 20);
    await wait(60);
    down = true;
    await settled(() => /the server did not answer/.test(said(document, "now")), "Now's head to say the server did not answer");
    down = false;
    await polled(window, fake, "/api/activity/now", 1);
    assert.equal(said(document, "now"), "");
  });
});

describe("an update hands the server over: each poll says its own silence, and only its own", () => {
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  test("every route away, then back, on Libraries: the page stays there, Now's answer clears its head while a slower poll, still waiting, says so in its own", async (t) => {
    let down = false;
    const gated = (body) => () => (down ? { success: false, error: "the server is moving onto a new version" } : body);
    const fake = new FakeServer()
      .on("/api/activity/now", gated(SERVED.morning.now))
      .on("/api/activity/jobs", gated(SERVED.morning.jobs))
      .on("/api/activity/sync", gated(SYNC))
      .on("/api/activity/snapshots", gated(SNAPSHOTS))
      .on("/api/activity/server", gated(SERVER))
      .on("/api/activity/home", gated(HOME))
      .on("/api/activity/libraries", gated(SERVED.morning.libraries))
      .on("/api/activity/timeline", gated(SERVED.morning.timeline))
      .on("/api/activity/logs", SERVED.morning.logs);
    // Every 25 ms: the snapshots every second, a failed ask of them waiting two.
    const { document, window } = await open(t, fake, 25, "sync");
    await wait(150);

    down = true;
    await settled(() => asked(fake, "/api/activity/snapshots") >= 2 && /moving onto a new version/.test(said(document, "now")),
                  "the snapshots asked while the server is away", 6000);
    down = false;
    await polled(window, fake, "/api/activity/now", 2);
    assert.equal(said(document, "now"), "", "Now answers again, and its head still says the server did not answer");
    assert.match(said(document, "snapshots"), /^Snapshots: Not read since .* Asking again at \d\d:\d\d:\d\d\./,
                 "the snapshots wait to be asked again, and their section does not say so");
    await settled(() => said(document, "snapshots") === "", "the snapshots' next answer to clear their line", 8000);
    assert.equal(said(document, "now"), "");
    assert.equal(window.location.hash, "#libraries");
  });

  test("one route failing is said in its own section and nowhere else", async (t) => {
    let refuse = true;
    const fake = server("morning", { first: [["/api/activity/timeline",
      () => (refuse ? { success: false, error: "database is locked" } : SERVED.morning.timeline)]] });
    const { document, window } = await open(t, fake, 20, "jobs");
    await settled(() => said(document, "runs") !== "", "Recent runs to say it failed");
    assert.match(said(document, "runs"), /^Not read yet: database is locked\. Asking again at /);
    assert.match(document.getElementById("updated").textContent, /^read /, "one route failing said the whole server did not answer");
    for (const section of ["jobs", "sync", "snapshots", "server", "logs"]) assert.equal(said(document, section), "", section);
    // The runs back off alone: every 200 ms the jobs are asked about five times a second, the runs (400, 800 ms) twice at most.
    const timelineAsks = () => fake.urls().filter((url) => url.startsWith("/api/activity/timeline")).length;
    const jobsFrom = asked(fake, "/api/activity/jobs");
    const timelineFrom = timelineAsks();
    // Six asks of the jobs at every 200 ms take about a second; the runs, backing off, have asked twice at most by then.
    await settled(() => asked(fake, "/api/activity/jobs") - jobsFrom >= 6, "six asks of the jobs", 6000);
    assert.ok(timelineAsks() - timelineFrom <= 4, `the failing timeline asked ${timelineAsks() - timelineFrom} times while the jobs asked six`);
    refuse = false;
    await settled(() => said(document, "runs") === "", "the runs' next answer to clear its line");
    await flush(window, 2);
  });

  test("a section that fails to draw is the page's error, not the server's: logged, and asked again on time", async (t) => {
    const fake = server("morning", { first: [["/api/activity/server", { ...SERVER, background: 5 }]] });
    const { document, window, consoleErrors } = await open(t, fake, 20);
    await wait(100);
    const from = asked(fake, "/api/activity/server");
    // Every 200 ms six asks take about a second; backing off (400, 800, 1600 ms) the sixth would be seconds later.
    await settled(() => asked(fake, "/api/activity/server") - from >= 6, "six asks of the server's section, not backing off", 4000);
    await flush(window, 2);
    assert.equal(said(document, "server"), "");
    assert.match(document.getElementById("updated").textContent, /^read /);
    assert.ok(consoleErrors.some((line) => /Could not draw/.test(String(line))), consoleErrors.join("\n"));
  });

  test("a server away for long: Now is asked once a minute at the longest, never less often", async (t) => {
    let refuse = false;
    const fake = server("morning", { first: [["/api/activity/now",
      () => (refuse ? { success: false, error: "database is locked" } : SERVED.morning.now)]] });
    // Now every 15 s: failing, it waits 30 s, then 60 s, then 60 s again.
    const { document, window } = await open(t, fake, 15000);
    await flush(window, 6);
    refuse = true;
    const { state } = pageExports(window, "web/activity/state.js");
    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    const now = pageExports(window, "web/common/poll.js").pollers.find((each) => each.name === "now");
    const waits = [];
    for (let i = 0; i < 4; i += 1) {
      await touched("now");
      await flush(window, 2);
      waits.push(Math.round((now.nextAt - Date.now()) / 1000));
    }
    assert.deepEqual(waits, [30, 60, 60, 60]);
    assert.match(said(document, "now"), /^Not read since /);
  });
});

describe("a section a module changed is asked again by its own poll, at once, never beside it (touched, poll.js)", () => {
  const timelineReads = (fake) => fake.urls().filter((url) => url.startsWith("/api/activity/timeline"));

  test("no module asks a polled section itself: its load is called by its poller alone (main.js hands it over uncalled)", () => {
    const folder = new URL("../../web/activity/", import.meta.url);
    const loads = ["loadNow", "loadJobs", "loadSync", "loadServer", "loadRuns", "loadSnapshots", "loadResources", "loadLogs",
                   "loadHome", "loadLibraries"];
    const called = [];
    for (const file of fs.readdirSync(folder).filter((name) => name.endsWith(".js"))) {
      const text = fs.readFileSync(new URL(file, folder), "utf8");
      for (const load of loads) {
        const calls = text.split(`${load}(`).length - 1 - text.split(`function ${load}(`).length + 1;
        if (calls) called.push(`${file}: ${load}()`);
      }
    }
    assert.deepEqual(called, [], "a section asked beside its poll: touched() asks it through the poll");
  });

  test("a run ends in Now: Scheduled jobs and Recent runs are read at once; the same runs, or a restarting server's refusal, read neither", async (t) => {
    let now = SERVED.long_sync.now;
    const fake = server("long_sync", { first: [["/api/activity/now", () => now]] });
    // Every 15 s: no poll of the jobs or the timeline comes by itself while the test runs.
    const { document, window } = await open(t, fake, 15000, "jobs");
    await flush(window, 6);
    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    const reads = () => [asked(fake, "/api/activity/jobs"), timelineReads(fake).length];
    const from = reads();
    await touched("now");
    await flush(window, 4);
    assert.deepEqual(reads(), from, "the same runs read the jobs again");

    now = { success: false, error: "the server is moving onto a new version" };
    await touched("now");
    await flush(window, 4);
    assert.deepEqual(reads(), from, "a refused answer read the jobs again");

    now = SERVED.quiet.now;   // the sync and its index ended while the server was away
    await touched("now");
    await flush(window, 6);
    assert.deepEqual(reads(), [from[0] + 1, from[1] + 1], "the ended run did not read the jobs and the timeline at once");
    assert.match(card(document, "harbour").textContent, /Nothing is running/);
  });

  test("300 photos copied into a watched folder: Nows carrying a sync of one folder after another read nothing; a whole sync starting and ending does", async (t) => {
    const quiet = SERVED.quiet.now;
    const whole = SERVED.long_sync.now.syncing;
    let now = quiet;
    const fake = server("quiet", { first: [["/api/activity/now", () => now]] });
    const { window } = await open(t, fake, 15000, "jobs");
    await flush(window, 6);
    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    const reads = () => [asked(fake, "/api/activity/jobs"), timelineReads(fake).length];
    const from = reads();
    for (let i = 0; i < 6; i += 1) {
      now = { ...quiet, syncing: { library: "harbour", folder: "D:\\TagPup\\Pictures\\harbour\\Import", progress: null,
                                   started: `2026-09-21 15:13:${String(10 + i).padStart(2, "0")}`, state: "running" } };
      await touched("now");
      await flush(window, 2);
      now = quiet;
      await touched("now");
      await flush(window, 2);
    }
    assert.deepEqual(reads(), from, "a sync of one folder read the jobs or the timeline");

    now = { ...quiet, syncing: whole };
    await touched("now");
    await flush(window, 6);
    assert.deepEqual(reads(), [from[0] + 1, from[1] + 1], "a whole sync starting did not read at once");
    now = quiet;
    await touched("now");
    await flush(window, 6);
    assert.deepEqual(reads(), [from[0] + 2, from[1] + 2], "a whole sync ending did not read at once");
  });

  test("More while the timeline is being read: one read at a time, the longer one asked after it and drawn last", async (t) => {
    let release = null;
    let inFlight = 0;
    let most = 0;
    const entries = SERVED.morning.timeline.entries;
    const timelineRead = (url) => {
      const limit = Number(new URL(url, "http://localhost").searchParams.get("limit"));
      inFlight += 1;
      most = Math.max(most, inFlight);
      const answer = limit > 50 ? { ...SERVED.morning.timeline, entries, more: false }
        : { ...SERVED.morning.timeline, entries: entries.slice(0, 1), more: true };
      const gate = limit > 50 || !release ? Promise.resolve() : new Promise((resolve) => { release = resolve; });
      return gate.then(() => {
        inFlight -= 1;
        return answer;
      });
    };
    const fake = server("morning", { first: [["/api/activity/timeline", timelineRead]] });
    const { document, window } = await open(t, fake, 15000, "jobs");
    await flush(window, 6);
    const drawn = () => document.querySelectorAll("#runs-body li.entry").length;
    const short = drawn();

    // The timeline's poll asks, and the server is slow to answer it; More is clicked meanwhile.
    release = true;
    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    touched("runs");
    await flush(window, 2);
    click(window, document.getElementById("runs-more"));
    await flush(window, 2);
    assert.equal(timelineReads(fake).length, 2, "More read the timeline beside the read in flight");

    release();
    await flush(window, 8);
    assert.equal(most, 1, "two reads of the timeline at once");
    assert.deepEqual(timelineReads(fake).map((url) => new URL(url, "http://localhost").searchParams.get("limit")), ["50", "50", "100"]);
    assert.ok(drawn() > short, "the shorter answer was drawn over More's");
  });

  test("two jobs run in quick succession while the jobs are being read: one more read, after the one in flight", async (t) => {
    let quick = true;
    let release;
    let gate = Promise.resolve();
    let inFlight = 0;
    let most = 0;
    const readAt = [];
    const jobsRead = () => {
      readAt.push(Date.now());
      inFlight += 1;
      most = Math.max(most, inFlight);
      return (quick ? Promise.resolve() : gate).then(() => {
        inFlight -= 1;
        return SERVED.morning.jobs;
      });
    };
    const fake = server("morning", { first: [["/api/activity/jobs/run", { success: true, started: true, run_id: 13 }],
                                              ["/api/activity/jobs", jobsRead]] });
    // Every 10 ms: the jobs are asked every 100.
    const { document, window } = await open(t, fake, 10, "jobs");
    await flush(window, 6);
    const reads = () => asked(fake, "/api/activity/jobs");

    // The next poll of the jobs hangs on a slow server.
    quick = false;
    gate = new Promise((resolve) => { release = resolve; });
    const before = reads();
    await settled(() => reads() > before, "the next poll of the jobs");
    assert.equal(inFlight, 1);
    const hanging = reads();

    const runFor = async (library) => {
      click(window, document.querySelector(`.job-card[data-job="sync"] tr.job[data-library="${library}"] button.run-now`));
      await flush(window, 1);
      click(window, document.querySelector("#jobs-body .confirm button.confirm-run"));
      await flush(window, 4);
    };
    await runFor("harbour");
    await runFor("jetty");
    assert.deepEqual(fake.calls.filter((call) => call.method === "POST").map((call) => call.body.library), ["harbour", "jetty"]);
    assert.equal(reads(), hanging, "Run now read the jobs beside the poll in flight");

    quick = true;
    const released = Date.now();
    release();
    await flush(window, 6);
    assert.equal(most, 1, "two reads of the jobs at once");
    assert.ok(reads() > hanging, "the jobs were not read again after the runs");
    assert.ok(readAt[hanging] - released < 100, "the read after the runs waited for the next poll");
    assert.match(document.getElementById("jobs-body").textContent, /Started \(run 13\)/);
  });
});

describe("Run now is asked first, and answered where it was clicked", () => {
  const inJobs = (document, library) =>
    document.querySelector(`.job-card[data-job="sync"] tr.job[data-library="${library}"] button.run-now`);

  test("the first click asks; Cancel sends nothing; Run sends the job and the library", async (t) => {
    const fake = server();
    const { document, window } = await open(t, fake);
    await flush(window, 6);

    click(window, inJobs(document, "harbour"));
    await flush(window, 2);
    const confirm = document.querySelector(".confirm");
    assert.ok(confirm, "Run now did not ask first");
    assert.match(confirm.textContent, /Run sync for harbour now\?/);
    assert.equal(posted(fake).length, 0, "sent before it was confirmed");

    click(window, confirm.querySelector("button.cancel-run"));
    await flush(window, 2);
    assert.equal(document.querySelector(".confirm"), null);
    assert.equal(posted(fake).length, 0);

    click(window, inJobs(document, "harbour"));
    await flush(window, 2);
    click(window, document.querySelector(".confirm button.confirm-run"));
    await flush(window, 6);
    assert.equal(posted(fake).length, 1);
    assert.equal(posted(fake)[0].url, "/api/activity/jobs/run");
    assert.deepEqual(posted(fake)[0].body, { job: "sync", library: "harbour" });
    assert.match(document.getElementById("jobs-body").textContent, /Started \(run 13\)/);
  });

  test("a second click while the first is on its way sends nothing, and the first answer stays", async (t) => {
    let answer;
    const answered = new Promise((resolve) => { answer = resolve; });
    const fake = server("morning", { first: [["/api/activity/jobs/run", () => answered]] });
    const { document, window } = await open(t, fake);
    await flush(window, 6);

    click(window, inJobs(document, "harbour"));
    await flush(window, 2);
    const confirm = document.querySelector(".confirm button.confirm-run");
    click(window, confirm);
    click(window, confirm);   // a double click: the button is gone from the page, not its listener
    await flush(window, 2);
    assert.equal(posted(fake).length, 1, "Run now was sent twice");
    assert.equal(inJobs(document, "harbour").disabled, true, "Run now is offered again while its run is being asked for");
    click(window, inJobs(document, "harbour"));
    await flush(window, 2);
    assert.equal(document.querySelector(".confirm"), null, "a disabled Run now asked again");

    answer({ success: true, started: true, run_id: 13, run: "job:harbour:13" });
    await flush(window, 8);
    assert.equal(posted(fake).length, 1);
    assert.match(document.getElementById("jobs-body").textContent, /Started \(run 13\)/);
    assert.equal(inJobs(document, "harbour").disabled, false);
  });

  test("a job not started says why", async (t) => {
    const fake = server("morning", { first: [["/api/activity/jobs/run", { success: false, started: false, why: "a run of it is under way already",
                                                                           error: "Not started: a run of it is under way already." }]] });
    const { document, window } = await open(t, fake);
    await flush(window, 6);
    click(window, inJobs(document, "jetty"));
    await flush(window, 2);
    click(window, document.querySelector(".confirm button.confirm-run"));
    await flush(window, 6);
    assert.match(document.getElementById("jobs-body").textContent, /Not started: a run of it is under way already/);
  });
});

describe("Now's doors and version, and the libraries' rows: asked when shown, each part its own", () => {
  const text = (document, id) => document.getElementById(id).textContent;

  test("the doors and the version are drawn; a part the server could not read says why in its place, never a 0", async (t) => {
    let home = HOME;
    const fake = server("quiet", { first: [["/api/activity/home", () => home]] });
    const { document, window } = await open(t, fake);
    await flush(window, 6);
    const cells = (door) => [...document.querySelectorAll(`#doors-body tr[data-door="${door}"] td`)].map((td) => td.textContent);
    assert.deepEqual(cells("this-pc"), ["This PC", "127.0.0.1:8090", "Everything, with no sign-in", "Listening", "-"]);
    assert.deepEqual(cells("private"), ["Private address", "harbour.example.orgalso den.example.org", "people who sign in", "Listening", "3"]);
    assert.deepEqual(cells("public"), ["Public address", "-", "people who sign in", "Not listening", "0"]);
    const version = text(document, "version-body");
    assert.match(version, /Running20260926-090000-abc1234Installed20260926-100000-def5678/);
    assert.match(version, /to 20260926-100000-def5678, not done yet.*waits for: an index of harbour/);
    assert.match(version, /The last install's, 2026-09-26 09:00:05, took 14 s/);
    assert.match(version, /lighthouse: 1 waiting, at schema 999.*pier: not read: file is not a database/);

    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    home = { ...HOME, doors: [{ ...HOME.doors[1], sessions: { error: "database is locked" } }], version: { error: "the registry is not there" } };
    await touched("home");
    await flush(window, 2);
    assert.equal(cells("private")[4], "not read: database is locked");
    assert.equal(text(document, "version-body"), "Could not read the version: the registry is not there");
    home = { ...HOME, doors: { error: "no installation record" }, version: { ...HOME.version, hand_over: null, last_hand_over: null } };
    await touched("home");
    await flush(window, 2);
    assert.equal(text(document, "doors-body"), "Could not read the addresses: no installation record");
    assert.match(text(document, "version-body"), /none in progressNone recorded yet/);
  });

  test("the home and the rows are asked when their tab is shown and by Try again, never by the poll", async (t) => {
    let down = false;
    const fake = server("quiet", { first: [
      ["/api/activity/home", () => (down ? { success: false, error: "TagPup is updating" } : HOME)],
      ["/api/activity/libraries", () => (down ? { success: false, error: "TagPup is updating" } : SERVED.quiet.libraries)]] });
    const { document, window } = await open(t, fake, 20);
    const homes = () => asked(fake, "/api/activity/home");
    const rows = () => asked(fake, "/api/activity/libraries");
    await polled(window, fake, "/api/activity/now", 8);
    assert.deepEqual([homes(), rows()], [1, 0]);
    openTab(window, "libraries");
    await polled(window, fake, "/api/activity/now", 8);
    assert.deepEqual([homes(), rows()], [1, 1]);
    down = true;
    openTab(window, "now");
    await settled(() => said(document, "doors") !== "", "the doors to say they were not read");
    for (const part of ["doors", "version"]) {
      assert.match(said(document, part), /^Not read since \d\d:\d\d: TagPup is updating\. Try again$/, "a time to ask again is promised");
    }
    assert.match(text(document, "doors-body"), /This PC/, "its last answer went");
    await polled(window, fake, "/api/activity/now", 8);
    assert.equal(homes(), 2, "a failed ask was asked again by itself");
    down = false;
    click(window, document.querySelector("#version-status button"));
    await settled(() => said(document, "doors") === "", "Try again to read the home");
    assert.deepEqual([homes(), said(document, "version")], [3, ""]);
  });

  test("a sync started from a row, another row opened while it runs, the first pressed again: one sent, both rows open", async (t) => {
    let answer;
    const answered = new Promise((resolve) => { answer = resolve; });
    let jobs = SERVED.morning.jobs;
    const fake = server("morning", { first: [["/api/activity/jobs/run", () => answered], ["/api/activity/jobs", () => jobs]] });
    const { document, window } = await open(t, fake, 20, "libraries");
    await settled(() => row(document, "harbour") && !/Not read/.test(text(document, "libraries-body")), "the rows");
    openRow(window, "harbour");
    const syncNow = (library) => opened(document, library).querySelector("button.run-now");
    assert.equal(syncNow("harbour").textContent, "Sync now");
    click(window, syncNow("harbour"));
    assert.match(opened(document, "harbour").textContent, /Run sync for harbour now\?/);
    assert.equal(posted(fake).length, 0, "sent before it was confirmed");
    const confirm = opened(document, "harbour").querySelector("button.confirm-run");
    click(window, confirm);
    click(window, confirm);
    openRow(window, "jetty");
    click(window, syncNow("harbour"));
    await polled(window, fake, "/api/activity/now", 6);
    assert.ok(opened(document, "harbour") && opened(document, "jetty"), "a row opened was closed by the poll");
    assert.deepEqual([syncNow("harbour").disabled, syncNow("jetty").disabled], [true, false]);
    assert.equal(document.querySelector(".confirm"), null, "asked again while the first is on its way");

    // Started: the jobs say it runs, and the first is no longer offered.
    jobs = { ...jobs, libraries: jobs.libraries.map((each) => (each.name !== "harbour" ? each
      : { ...each, jobs: each.jobs.map((job) => (job.name === "sync" ? { ...job, running: true } : job)) })) };
    answer({ success: true, started: true, run_id: 13, run: "job:harbour:13" });
    await settled(() => /Started \(run 13\)/.test(opened(document, "harbour").textContent), "the row to say it started");
    await polled(window, fake, "/api/activity/jobs", 1);
    click(window, syncNow("harbour"));
    assert.equal(syncNow("harbour").disabled, true);
    assert.deepEqual(posted(fake).map((call) => call.body), [{ job: "sync", library: "harbour" }]);
    assert.doesNotMatch(opened(document, "jetty").textContent, /Started/);
  });

  test("a row drawn again only when it changed, the focus kept on its button", async (t) => {
    let now = SERVED.quiet.now;
    const { document, window } = await open(t, server("quiet", { first: [["/api/activity/now", () => now]] }), 5000, "libraries");
    await flush(window, 8);
    openRow(window, "harbour");
    const button = row(document, "harbour").querySelector("button.open-library");
    button.focus();
    const { askAgain: touched } = pageExports(window, "web/common/poll.js");
    await touched("now", "sync", "jobs");
    await flush(window, 2);
    assert.equal(row(document, "harbour").querySelector("button.open-library"), button, "drawn again with nothing new to say");
    assert.match(row(document, "harbour").textContent, /idle/);
    now = SERVED.long_sync.now;
    await touched("now");
    await flush(window, 4);
    assert.match(row(document, "harbour").textContent, /sync/);
    assert.equal(document.activeElement, row(document, "harbour").querySelector("button.open-library"), "the focus went");
    assert.ok(opened(document, "harbour"));
  });

  test("a keyboard press of Sync now keeps the focus where it was: on Run", async (t) => {
    const { document, window } = await open(t, server("quiet"), 5000, "libraries");
    await flush(window, 8);
    openRow(window, "harbour");
    const sync = () => opened(document, "harbour").querySelector('[data-part="sync"]');
    sync().querySelector("button.run-now").focus();
    click(window, sync().querySelector("button.run-now"));
    await flush(window, 2);
    assert.equal(document.activeElement, sync().querySelector("button.confirm-run"), "the focus jumped away from the Sync part");
  });

  test("a library that cannot be read says why, its numbers not read and never 0, the other rows drawn", async (t) => {
    const { document, window } = await open(t, server(), 5000, "libraries");
    await flush(window, 8);
    // Its file's size is two stats, which a file that is no database still answers.
    assert.match(row(document, "pier").textContent, /^piernot read1\.1 MBnot read.*cannot be read$/);
    assert.doesNotMatch(row(document, "pier").textContent.replace("1.1 MB", ""), /\d/);
    assert.match(row(document, "breakwater").textContent, /sync: share/);
    openRow(window, "pier");
    assert.match(opened(document, "pier").textContent, /Could not read this library: file is not a database/);
    openRow(window, "breakwater");
    assert.match(opened(document, "breakwater").querySelector('[data-part="needs"]').textContent, /sync: The network share C: is not answering/);
  });

  test("the line below the rows: the snapshots not read yet until they answer, a library not read making the photos at least", async (t) => {
    let answer;
    const later = new Promise((resolve) => { answer = resolve; });
    const fake = server("morning", { first: [["/api/activity/snapshots", () => later]] });
    const { document, window } = await open(t, fake, 5000, "libraries");
    await flush(window, 8);
    const total = () => document.querySelector("#libraries-body p.total").textContent;
    // Five files of 1.1 MB; four libraries' photos of 17 bytes each read, pier's not.
    assert.equal(total(), "Libraries 5.7 MB, their photos at least 68 bytes as indexed, snapshots not read yet");
    answer(SNAPSHOTS);
    await flush(window, 8);
    assert.equal(total(), "Libraries 5.7 MB, their photos at least 68 bytes as indexed, snapshots 2.8 GB");
  });

  test("the line below the rows when no library's photos could be read: not read, never 0", async (t) => {
    const held = { libraries: SERVED.morning.libraries.libraries.map(({ name, database }) => ({ name, error: "database is locked", database })) };
    const { document, window } = await open(t, server("morning", { first: [["/api/activity/libraries", held]] }), 5000, "libraries");
    await flush(window, 8);
    assert.equal(document.querySelector("#libraries-body p.total").textContent,
                 "Libraries 5.7 MB, their photos not read, snapshots 2.8 GB");
  });

  test("an opened row says what of its file's size is its write-ahead log, which a checkpoint does not shrink", async (t) => {
    const libraries = { libraries: SERVED.morning.libraries.libraries.map((each) => (each.name !== "harbour" ? each
      : { ...each, database: { bytes: 4_160_000_000, wal_bytes: 12_000_000 } })) };
    const { document, window } = await open(t, server("morning", { first: [["/api/activity/libraries", libraries]] }), 5000, "libraries");
    await flush(window, 8);
    assert.equal(row(document, "harbour").querySelectorAll("td")[2].textContent, "3.9 GB");
    openRow(window, "harbour");
    assert.equal(opened(document, "harbour").querySelector('[data-part="database"] p').textContent,
                 "3.9 GB, of it 11.4 MB in its write-ahead log");
    openRow(window, "jetty");
    assert.equal(opened(document, "jetty").querySelector('[data-part="database"]'), null, "an empty -wal: nothing said of it");
  });
});

describe("A library's folders to review, in its row", () => {
  const SCANS = "D:\\Photos\\<b>Scans</b>";
  const SLIDES = "D:\\Photos\\Slides & negatives";
  // The server's own reply (fixtures/activity.json: jetty's), its folders and its time changed to the scenario's.
  const JETTY = SERVED.morning.sync.libraries.find((library) => library.name === "jetty");
  const folder = (path, ignore_refused = null) => ({ ...JETTY.review.folders[0], path, photos: 1204, ignore_refused });
  const found = (name, folders) => ({ ...JETTY, name, review_folders: folders && folders.length,
                                      review: folders && { ...JETTY.review, looked_for: "2026-09-26 08:59:00", folders } });
  const reviewed = (document, library = "harbour") => opened(document, library).querySelector('[data-part="review"]');
  const line = (document, path, library) => [...reviewed(document, library).querySelectorAll("li")].find((li) => li.dataset.folder === path);
  const presses = (li) => [...li.querySelectorAll("button")].map((button) => button.textContent);
  const button = (li, does) => li.querySelector(`button[data-does="${does}"]`);

  /** The Libraries tab, `waiting` ({library: its folders}) as each answer of the sync has it, a press answered by hand:
   *  `ctx.held` the answers waiting, by route. */
  async function reviewing(t, waiting, { query = "", shown = ["harbour"], first = [], before } = {}) {
    const held = {};
    const ctx = { waiting, held };
    const by_hand = (url) => new Promise((resolve, reject) => { held[url] = { resolve, reject }; });
    const fake = server("quiet", { first: [
      ...first,
      ["/api/sync/review/", by_hand],
      ["/api/activity/sync", () => ({ watching: true, libraries: Object.entries(ctx.waiting).map(([name, folders]) => found(name, folders)) })],
    ] });
    Object.assign(ctx, await loadApp("activity", { t, server: fake, before, url: `http://localhost:8090/activity/?every=5000${query}#libraries` }), { fake });
    await flush(ctx.window, 8);
    shown.forEach((name) => openRow(ctx.window, name));
    const { askAgain: touched } = pageExports(ctx.window, "web/common/poll.js");
    ctx.asks = async (...sections) => { await touched(...sections); await flush(ctx.window, 4); };
    ctx.answers = async (url, body) => { held[url].resolve(body); await flush(ctx.window, 6); };
    return ctx;
  }
  const INCLUDE = "/harbour/api/sync/review/include";
  const IGNORE = "/harbour/api/sync/review/ignore";

  test("Include pressed twice, then Ignore, on a slow server: sent once, and an answer from before it brings no button back", async (t) => {
    const ctx = await reviewing(t, { harbour: [folder(SCANS), folder(SLIDES)] });
    const { document, window, fake } = ctx;
    assert.match(line(document, SCANS).textContent, /^D:\\Photos\\<b>Scans<\/b>1,204 photosIncludeIgnore$/, "a path is text");
    assert.match(reviewed(document).textContent, /Looked for at 2026-09-26 08:59\. Sync now looks again/);
    const [include, ignore] = ["include", "ignore"].map((does) => button(line(document, SCANS), does));
    include.focus();
    click(window, include);
    click(window, include);
    click(window, ignore);
    assert.deepEqual(presses(line(document, SCANS)), [], "still offered while it is on its way");
    assert.equal(document.activeElement, line(document, SCANS), "the focus went to another folder's button, or nowhere");
    await ctx.asks("sync");
    assert.deepEqual(presses(line(document, SCANS)), [], "an answer asked before it was done brought the buttons back");
    assert.deepEqual(presses(line(document, SLIDES)), ["Include", "Ignore"]);
    // The second click of a double click, on the folder that moved up into the place of the one settled.
    button(line(document, SLIDES), "include").dispatchEvent(new window.MouseEvent("click", { bubbles: true, detail: 2 }));
    assert.deepEqual(posted(fake).map((call) => [call.url, call.body]), [[INCLUDE, { folder: SCANS }]]);

    ctx.waiting = { harbour: [folder(SLIDES)] };
    const before = asked(fake, "/api/activity/now");
    await ctx.answers(INCLUDE, { success: true, queued: 1 });
    assert.equal(line(document, SCANS), undefined);
    assert.match(row(document, "harbour").textContent, /1 folder to review/);
    assert.equal(document.activeElement, reviewed(document), "the focus was lost with the line");
    assert.ok(asked(fake, "/api/activity/now") > before, "the index it queued waits for Now's poll");
    // Undone in History, or found again: it can be settled again.
    ctx.waiting = { harbour: [folder(SCANS), folder(SLIDES)] };
    await ctx.asks("sync");
    assert.deepEqual(presses(line(document, SCANS)), ["Include", "Ignore"]);
  });

  test("a press refused, or not answered, says why in its own line, its buttons back; one that cannot be ignored says why", async (t) => {
    const why = "ignoring D:\\Photos would hide D:\\Photos\\2025, which the library holds: remove it from the library first.";
    const ctx = await reviewing(t, { harbour: [folder(SCANS), folder(SLIDES, why)], lighthouse: [folder(SCANS)] }, { shown: ["harbour", "lighthouse"] });
    const { document, window, fake } = ctx;
    const others = () => [line(document, SLIDES).textContent, line(document, SCANS, "lighthouse").textContent];
    const before = others();
    assert.ok(button(line(document, SLIDES), "ignore").disabled);
    assert.match(before[0], /Cannot be ignored: ignoring .* remove it from the library first\./);
    button(line(document, SLIDES), "ignore").click();   // as a browser does: a disabled button hears none
    assert.equal(posted(fake).length, 0, "an Ignore known to be refused was sent");

    click(window, button(line(document, SCANS), "include"));
    await flush(window, 2);
    await ctx.answers(INCLUDE, answer(503, { success: false, error: "The network share is not answering just now." }));
    assert.match(line(document, SCANS).textContent, /IncludeIgnoreCould not include it: The network share is not answering just now\.$/);
    assert.deepEqual(others(), before, "another line changed, or the other library's of the same folder");
    await ctx.asks("sync");
    assert.match(line(document, SCANS).textContent, /Could not include it/, "a poll took the reason away");

    click(window, button(line(document, SCANS), "ignore"));
    assert.doesNotMatch(line(document, SCANS).textContent, /Could not/);
    await flush(window, 2);
    ctx.held[IGNORE].reject(new Error("connection reset"));
    await flush(window, 6);
    assert.match(line(document, SCANS).textContent, /IncludeIgnoreCould not ignore it: .*connection reset/);
    assert.deepEqual(others(), before);
  });

  test("the library's sync runs while the row is open: the list and the focus stay, then the new list, the focus on its folder", async (t) => {
    const ctx = await reviewing(t, { harbour: [folder(SCANS), folder(SLIDES)] });
    const { document } = ctx;
    assert.match(opened(document, "harbour").querySelector('[data-part="sync"]').textContent,
                 /No root folders: .* offers a new folder inside one of them to review\./, "said none is offered, above two");
    button(line(document, SLIDES), "ignore").focus();
    await ctx.asks("sync", "now");
    assert.equal(document.activeElement, button(line(document, SLIDES), "ignore"));
    ctx.waiting = { harbour: [folder("D:\\Photos\\Attic"), folder("D:\\Photos\\Box"), folder(SLIDES)] };
    await ctx.asks("sync");
    assert.equal(reviewed(document).querySelectorAll("li").length, 3);
    assert.equal(document.activeElement, button(line(document, SLIDES), "ignore"), "the focus is on another folder's button");
  });

  test("not counted yet, none waiting and not read are each said, never as a 0", async (t) => {
    const ctx = await reviewing(t, { harbour: null, lighthouse: [] }, { shown: ["harbour", "lighthouse"] });
    assert.match(reviewed(ctx.document).textContent, /^Folders to reviewNot counted yet\. Sync now looks for them\.$/);
    assert.match(reviewed(ctx.document, "lighthouse").textContent, /^Folders to reviewNone: every folder found is in the library or ignored\. Looked for at /);
    ctx.waiting = { lighthouse: [] };
    await ctx.asks("sync");
    assert.equal(reviewed(ctx.document).textContent, "Folders to reviewnot read");
  });

  test("Review folders' address opens the row at them once: a poll does not do it again, the address no longer asks it", async (t) => {
    const ctx = await reviewing(t, { harbour: [folder(SCANS)] }, { query: "&review=harbour", shown: [] });
    const { document, window } = ctx;
    assert.equal(document.activeElement, reviewed(document));
    assert.equal(opened(document, "lighthouse"), null);
    assert.equal(window.location.search + window.location.hash, "?every=5000#libraries");
    openRow(window, "harbour");
    document.getElementById("tab-libraries").focus();
    await ctx.asks("libraries", "sync");
    assert.equal(opened(document, "harbour"), null, "opened again after it was closed");
    assert.equal(document.activeElement, document.getElementById("tab-libraries"), "a poll took the focus");
  });

  for (const scrolled of [false, true]) {
    test(`Review folders' list is brought back into view as the jobs answer late${scrolled ? ", but not once the admin has scrolled" : ", and by no poll after"}`, async (t) => {
      let jobs;
      const late = new Promise((resolve) => { jobs = () => resolve(SERVED.quiet.jobs); });
      const ctx = await reviewing(t, { harbour: [folder(SCANS)] },
                                  { query: "&review=harbour", shown: [], first: [["/api/activity/jobs", () => late]] });
      const { document, window } = ctx;
      const brought = [];
      window.Element.prototype.scrollIntoView = function () { brought.push(this); };
      if (scrolled) window.dispatchEvent(new window.Event("wheel"));
      jobs();
      await flush(window, 6);
      assert.ok(opened(document, "harbour").querySelector('[data-part="sync"] button.run-now'), "the row did not grow");
      assert.deepEqual(brought.map((part) => part === reviewed(document)), scrolled ? [] : [true]);
      ctx.waiting = { harbour: [folder(SCANS), folder(SLIDES)] };
      await ctx.asks("sync", "jobs");
      assert.equal(reviewed(document).querySelectorAll("li").length, 2);
      assert.equal(brought.length, scrolled ? 0 : 1, "a poll scrolled the page");
    });
  }

  test("Review folders' list is brought back into view once the page's fonts are in, after every answer, and not again after", async (t) => {
    // #5879: the fonts swapped in after the last answer rewrapped the paths above the list, 15px, below a phone's window.
    let typeSet;
    const fonts = { status: "loading", ready: new Promise((resolve) => { typeSet = resolve; }) };
    const brought = [];
    const ctx = await reviewing(t, { harbour: [folder(SCANS)] }, { query: "&review=harbour", shown: [], before: (window) => {
      Object.defineProperty(window.document, "fonts", { value: fonts, configurable: true });
      window.Element.prototype.scrollIntoView = function () { brought.push(this); };
    } });
    const { document, window } = ctx;
    await ctx.asks("now", "jobs");
    const before = brought.length;
    assert.ok(before > 0, "never brought into view");
    fonts.status = "loaded";
    typeSet();
    await flush(window, 4);
    assert.deepEqual(brought.slice(before).map((part) => part === reviewed(document)), [true], "not brought in as the fonts came");
    await ctx.asks("sync", "jobs", "now");
    assert.equal(brought.length, before + 1, "a poll scrolled the page");
  });

  test("the address of a library since taken away opens nothing, and is forgotten", async (t) => {
    const ctx = await reviewing(t, { harbour: [folder(SCANS)] }, { query: "&review=old%20pier%20%26%20quay", shown: [] });
    assert.equal(ctx.document.querySelector("tr.library-detail"), null);
    assert.equal(ctx.window.location.search, "?every=5000");
    assert.equal(ctx.document.activeElement, ctx.document.body);
  });
});

describe("Unload models now", () => {
  const LOADED = { loaded: ["CLIP", "faces"], in_use: false, last_used_seconds: 120, release_after_minutes: 5,
                   text: "Loaded: CLIP and faces. Last used 2 minutes ago. Let go after 5 minutes unused." };
  const NONE = { loaded: [], in_use: false, last_used_seconds: null, release_after_minutes: 5,
                 text: "Not loaded; loads when Suggest or indexing needs it." };
  const button = (document) => document.getElementById("unload-models");

  test("the line says what is loaded and the button unloads, asking the server once", async (t) => {
    let models = LOADED;
    const fake = server("quiet", { first: [
      ["/api/activity/server", () => ({ ...SERVER, models })],
      ["/api/activity/models/unload", () => { models = NONE; return { success: true, unloaded: ["CLIP", "faces"],
                                                                      message: "Unloaded CLIP and faces; the graphics card is free.", models: NONE }; }],
    ] });
    const { document, window } = await open(t, fake, 5000, "resources");
    await flush(window, 6);
    const always = document.getElementById("resources-models");
    assert.match(always.textContent, /Loaded: CLIP and faces\. Last used 2 minutes ago/);
    assert.equal(button(document).disabled, false);
    assert.doesNotMatch(document.getElementById("server-body").textContent, /Loaded/, "on Now too");
    const asked = () => fake.calls.filter((call) => call.url.includes("/api/activity/resources")).length;
    const before = asked();
    click(window, button(document));
    click(window, button(document));
    await flush(window, 8);
    assert.equal(fake.calls.filter((call) => call.method === "POST").length, 1);
    assert.match(always.textContent, /Unloaded CLIP and faces; the graphics card is free/);
    assert.match(always.textContent, /Not loaded; loads when Suggest or indexing needs it/);
    assert.equal(button(document).disabled, true, "offered with nothing loaded");
    assert.ok(asked() > before, "whose turn the card is was not asked again");
  });

  test("a refusal under a running Suggest is shown as the server said it", async (t) => {
    const fake = server("quiet", { first: [
      ["/api/activity/server", { ...SERVER, models: { ...LOADED, in_use: true } }],
      ["/api/activity/models/unload", { success: false, error: "In use by Suggest Regatta (harbour): they are let go when it ends.", unloaded: [] }],
    ] });
    const { document, window } = await open(t, fake, 5000, "resources");
    await flush(window, 6);
    button(document).focus();
    click(window, button(document));
    await flush(window, 8);
    assert.match(document.getElementById("resources-models").textContent, /In use by Suggest Regatta \(harbour\): they are let go when it ends\./);
    assert.equal(button(document).disabled, false);
    assert.equal(document.activeElement, button(document), "the keyboard lost its place as the tile was drawn again");
  });
});

describe("Logs", () => {
  const INDEX_RUN = "index:harbour:20260921T152320-4242-1";
  const INDEX_LOG = "indexer-harbour-20260921T152320-4242-1.log";
  const LIGHTHOUSE_LOG = "indexer-lighthouse-20260921T151320-4242-2.log";
  const SCRIPT_LOG = "mint_identities-harbour-20260921T143000-4242-1.log";
  const TEST_LOG = "run_tests-20260921-150500.log";
  const REMOVED = { success: false, removed: true,
                    error: "The log of this run was removed: the last 5 runs' logs of each library and kind are kept." };

  const shelf = (document, section) => document.querySelector(`#log-sections details.log-shelf[data-section="${section}"]`);
  const logsIn = (document, section) => [...shelf(document, section).querySelectorAll("button.log-file")]
    .map((button) => button.dataset.log);
  const listed = (document, name) => document.querySelector(`#log-sections button.log-file[data-log="${name}"]`);
  const shown = (document, id) => !document.getElementById(id).classList.contains("hidden");
  const choose = (window, id, value) => {
    const select = window.document.getElementById(id);
    select.value = value;
    select.dispatchEvent(new window.Event("change"));
  };
  const followOn = (window) => {
    const follow = window.document.getElementById("log-follow");
    follow.checked = true;
    follow.dispatchEvent(new window.Event("change"));
  };
  const reads = (fake) => fake.urls().filter((url) => url.startsWith("/api/activity/logs/") && !url.endsWith("/errors"));

  /** The morning's listing with `indexers` more runs of the indexer and `tests` more failed test runs, each older than
   *  the last, made from the listing's own entries as the server sends them. */
  function many(indexers, tests) {
    const reply = SERVED.morning.logs;
    const like = (name) => reply.logs.find((file) => file.name === name);
    const more = [];
    for (let n = 0; n < indexers; n++) {
      const name = `indexer-harbour-202609${10 + n}T080000-4242-1.log`;
      more.push({ ...like(INDEX_LOG), name, program: name.slice(0, -4), source: `Indexer, harbour, 09-${10 + n} 08:00`,
                  modified: like(INDEX_LOG).modified - (20 - n) * 86400 });
    }
    for (let n = 0; n < tests; n++) {
      const name = `run_tests-202609${10 + n}-080000.log`;
      more.push({ ...like(TEST_LOG), name, program: name.slice(0, -4), source: `Test run, 09-${10 + n} 08:00`,
                  modified: like(TEST_LOG).modified - (20 - n) * 86400 });
    }
    return { ...reply, logs: reply.logs.concat(more) };
  }

  test("the logs listed in their sections, each in a few words and its size, scripts and test runs set aside, none read", async (t) => {
    // #3629: forty runs' logs in one row of buttons, each "last written <date>, <size>", a one-off script's by its
    // file's name, and the web server's 4 MB log read as the page opened, under them.
    const fake = server();
    const { document, window } = await open(t, fake, 5000, "logs");
    await flush(window, 8);
    await flush(window, 2);
    const sections = [...document.querySelectorAll("#log-sections details.log-shelf")];
    assert.deepEqual(sections.map((each) => [each.dataset.section, each.querySelector("summary").textContent, each.open]), [
      ["system", "The programs' own logs(2)", true], ["indexer", "Indexer runs(2)", true],
      ["scripts", "One-off scripts(1)", false], ["run_tests", "Test runs(1)", false]]);
    assert.deepEqual(logsIn(document, "system"), ["tagpup_web.log", "tagpup_mcp.log"]);
    assert.deepEqual(logsIn(document, "indexer"), [LIGHTHOUSE_LOG, INDEX_LOG]);
    assert.deepEqual(logsIn(document, "scripts"), [SCRIPT_LOG]);
    assert.deepEqual(logsIn(document, "run_tests"), [TEST_LOG]);
    // A run's log: what ran, the library and when, then its size; its file's name and last write only its title.
    const lighthouse = listed(document, LIGHTHOUSE_LOG);
    assert.equal(lighthouse.querySelector("span").textContent, "Indexer, lighthouse, 09-21 15:13");
    assert.equal(lighthouse.querySelector("small").textContent, "137 bytes");
    assert.match(lighthouse.title, new RegExp(`^${LIGHTHOUSE_LOG}, last written \\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d$`));
    assert.equal(listed(document, SCRIPT_LOG).querySelector("span").textContent, "mint_identities, harbour, 09-21 14:30");
    assert.match(listed(document, "tagpup_web.log").querySelector("small").textContent, /^82 bytes, \d{4}-\d\d-\d\d \d\d:\d\d$/);
    assert.equal(document.getElementById("log-kept").textContent, "The last 5 runs' logs of each library and kind are kept.");
    assert.equal(document.getElementById("log-library"), null, "a Library filter beside the sections");
    // The list, and no log read until one is chosen.
    assert.ok(shown(document, "log-list"));
    assert.equal(shown(document, "log-view"), false);
    assert.deepEqual(reads(fake), []);
  });

  test("a section of many runs lists its newest five and the rest behind Show N older, kept as the list is drawn again", async (t) => {
    const fake = server().first(/\/api\/activity\/logs$/, many(6, 11));
    const { document, window } = await open(t, fake, 5000, "logs");
    await flush(window, 8);
    assert.equal(logsIn(document, "indexer").length, 5);
    assert.deepEqual(logsIn(document, "indexer").slice(0, 2), [LIGHTHOUSE_LOG, INDEX_LOG], "the newest first");
    const older = () => shelf(document, "indexer").querySelector("button.log-older-toggle");
    assert.equal(older().textContent, "Show 3 older");
    assert.equal(older().getAttribute("aria-expanded"), "false");
    older().focus();
    click(window, older());
    assert.equal(logsIn(document, "indexer").length, 8);
    assert.equal(older().textContent, "Show only the newest 5");
    assert.equal(document.activeElement, older(), "the keyboard's focus left the button pressed");
    // The test runs, set aside, opened by the owner; a log chosen and Back: the list as the owner left it.
    const tests = shelf(document, "run_tests");
    assert.equal(tests.open, false);
    tests.open = true;
    tests.dispatchEvent(new window.Event("toggle"));
    click(window, listed(document, "tagpup_web.log"));
    await flush(window, 6);
    click(window, document.getElementById("log-back"));
    await flush(window, 2);
    assert.equal(shelf(document, "run_tests").open, true);
    assert.equal(logsIn(document, "run_tests").length, 5);
    assert.equal(logsIn(document, "indexer").length, 8);
  });

  test("a log chosen is shown in place of the list under its title, and Back returns with the focus on its button", async (t) => {
    const fake = server();
    const { document, window } = await open(t, fake, 20, "logs");
    await flush(window, 8);
    followOn(window);
    const web = listed(document, "tagpup_web.log");
    web.focus();
    click(window, web);
    await flush(window, 6);
    assert.equal(shown(document, "log-list"), false);
    assert.ok(shown(document, "log-view"));
    assert.equal(document.getElementById("log-title").textContent, "Web server");
    assert.equal(document.getElementById("log-state").textContent, "", "a program's own log said to be a run's");
    assert.match(document.getElementById("log-about").textContent, /^tagpup_web\.log, 20\.0 KB, last written after \d{4}-/);
    assert.equal(document.activeElement, document.getElementById("log-back"), "the focus left on a hidden button");
    const read = reads(fake).at(-1);
    assert.ok(read.startsWith("/api/activity/logs/tagpup_web.log?"), read);
    assert.match(read, /level=INFO/);
    assert.match(document.getElementById("log-records").textContent, /slow: GET \/api\/tags/);
    assert.equal(document.getElementById("log-raw").getAttribute("href"), "/api/activity/logs/tagpup_web.log/raw");
    assert.equal(document.getElementById("log-download").getAttribute("href"), "/api/activity/logs/tagpup_web.log/download");
    await settled(() => reads(fake).some((url) => url.includes("after=")), "the log to be followed");
    click(window, document.getElementById("log-back"));
    await flush(window, 2);
    assert.ok(shown(document, "log-list"));
    assert.equal(document.activeElement.dataset.log, "tagpup_web.log");
    assert.equal(document.activeElement.getAttribute("aria-pressed"), "true");
    const asked = reads(fake).length;
    await new Promise((resolve) => setTimeout(resolve, 120));
    assert.equal(reads(fake).length, asked, "the list shown, the log was still followed");
  });

  test("Logs for this run of a stuck index: the run's title, stuck, its lines alone; let go, the log's own words", async (t) => {
    // The owner's #3629: a stuck run's Logs for this run showed a pill among the filters and two lines, nothing saying
    // which run they were or how it stood.
    const fake = server("stuck").first(/\/api\/activity\/logs$/, SERVED.morning.logs);
    const { document, window } = await open(t, fake, 5000, "logs");
    await flush(window, 8);
    click(window, document.querySelector(`#now-body button.run-logs[data-log="${LIGHTHOUSE_LOG}"]`));
    await flush(window, 8);
    assert.ok(shown(document, "log-view"));
    assert.equal(document.getElementById("log-title").textContent, "index, lighthouse");
    assert.equal(document.getElementById("log-state").textContent, "stuck");
    assert.ok(document.querySelector("#log-state .badge-bad"));
    assert.match(document.getElementById("log-about").textContent, /^in Indexer, lighthouse, 09-21 15:13: indexer-lighthouse/);
    assert.equal(shown(document, "log-run"), true);
    assert.match(reads(fake).at(-1), /run=index%3Alighthouse%3A/);
    click(window, document.getElementById("log-run-clear"));
    await flush(window, 6);
    assert.equal(document.getElementById("log-title").textContent, "Indexer, lighthouse, 09-21 15:13");
    assert.equal(document.getElementById("log-state").textContent, "stuck", "its own log, its run still Now's");
    assert.doesNotMatch(reads(fake).at(-1), /run=/);
  });

  test("a run opened while stuck, and gone from Now, is ended, never still stuck", async (t) => {
    let answer = SERVED.stuck.now;
    const fake = server("stuck", { first: [["/api/activity/now", () => answer], [/\/api\/activity\/logs$/, SERVED.morning.logs]] });
    const { document, window } = await open(t, fake, 20, "logs");
    await flush(window, 8);
    click(window, document.querySelector(`#now-body button.run-logs[data-log="${LIGHTHOUSE_LOG}"]`));
    await flush(window, 8);
    assert.equal(document.getElementById("log-state").textContent, "stuck");
    answer = SERVED.morning.now;
    await settled(() => document.getElementById("log-state").textContent !== "stuck", "the run to leave Now");
    assert.equal(document.getElementById("log-state").textContent, "ended");
  });

  test("the chosen log's size is the one the last read found, not the listing's from the page's opening", async (t) => {
    const grown = (url) => ({ ...records(["a line"]), bytes: 5000000 });
    const fake = server("morning", { first: [[/tagpup_web\.log\?.*after=/, grown]] });
    const { document, window } = await open(t, fake, 20, "logs");
    await flush(window, 8);
    followOn(window);
    click(window, listed(document, "tagpup_web.log"));
    await settled(() => /4\.8 MB/.test(document.getElementById("log-about").textContent), "the head to show the grown size");
    assert.doesNotMatch(document.getElementById("log-about").textContent, /82 bytes/);
  });

  test("Back to a log behind Show older opens that section's older logs and focuses its button", async (t) => {
    const fake = server().first(/\/api\/activity\/logs$/, many(6, 11));
    const { document, window } = await open(t, fake, 5000, "logs");
    await flush(window, 8);
    const name = "indexer-harbour-20260915T080000-4242-1.log";
    assert.equal(listed(document, name), null, "the log is behind Show older");
    const { chooseLog } = pageExports(window, "web/activity/logs.js");
    await chooseLog(name);
    click(window, document.getElementById("log-back"));
    await flush(window, 2);
    assert.ok(listed(document, name), "the chosen log's button was not drawn");
    assert.equal(document.activeElement, listed(document, name));
    assert.equal(listed(document, name).getAttribute("aria-pressed"), "true");
  });

  test("a mouse click on a log leaves the focus alone; a keyboard activation puts it on Back", async (t) => {
    const { document, window } = await open(t, server(), 5000, "logs");
    await flush(window, 8);
    const web = listed(document, "tagpup_web.log");
    web.focus();
    web.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 }));
    await flush(window, 6);
    assert.notEqual(document.activeElement, document.getElementById("log-back"));
    click(window, document.getElementById("log-back"));
    await flush(window, 2);
    click(window, listed(document, "tagpup_web.log"));   // detail 0: Enter or Space on the button
    await flush(window, 6);
    assert.equal(document.activeElement, document.getElementById("log-back"));
  });

  test("Logs for this run of a run that ended says how it ended, as its line did", async (t) => {
    const fake = server();
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 8);
    click(window, document.querySelector(`#runs-body button.run-logs[data-run="${INDEX_RUN}"][data-log="${INDEX_LOG}"]`));
    await flush(window, 6);
    assert.equal(document.getElementById("log-title").textContent, "index of 1 folder(s), harbour");
    assert.equal(document.getElementById("log-state").textContent, "completed");
    const read = reads(fake).at(-1);
    assert.ok(read.startsWith(`/api/activity/logs/${INDEX_LOG}?`), read);
    assert.match(read, /run=index%3Aharbour%3A20260921T152320-4242-1/);
    assert.match(read, /level=INFO/);
    assert.match(document.getElementById("log-records").textContent, /the run's line/);
    assert.equal(document.querySelector("#log-sections button.chosen").dataset.log, INDEX_LOG, "the run's log is the one chosen");
  });

  test("a run's log removed between the listing and the read says why where its lines would be", async (t) => {
    const fake = server().first(`/api/activity/logs/${LIGHTHOUSE_LOG}?`, REMOVED, { status: 404 });
    const { document, window } = await open(t, fake, 20, "logs");
    await flush(window, 8);
    followOn(window);
    click(window, listed(document, LIGHTHOUSE_LOG));
    await flush(window, 6);
    assert.equal(document.getElementById("log-records").textContent, REMOVED.error);
    assert.equal(document.getElementById("log-older").disabled, true);
    for (const id of ["log-raw", "log-download"]) {
      const link = document.getElementById(id);
      assert.equal(link.hasAttribute("href"), false, `${id} still points at a log that is not there`);
      assert.equal(link.getAttribute("aria-disabled"), "true", id);
    }
    await new Promise((resolve) => setTimeout(resolve, 120));
    assert.equal(reads(fake).filter((url) => url.includes(`${LIGHTHOUSE_LOG}?`) && url.includes("after=")).length, 0,
                 "a log that is not there was followed");
    click(window, document.getElementById("log-back"));
    click(window, listed(document, "tagpup_web.log"));
    await flush(window, 6);
    assert.match(document.getElementById("log-records").textContent, /slow: GET \/api\/tags/);
    assert.equal(document.getElementById("log-raw").getAttribute("href"), "/api/activity/logs/tagpup_web.log/raw");
    assert.equal(document.getElementById("log-raw").hasAttribute("aria-disabled"), false);
  });

  test("a log removed by a server's start while the page follows it says why, and the poll is not failing", async (t) => {
    const fake = server().first(/tagpup_web\.log\?.*after=/, REMOVED, { status: 404 });
    // A poll slower than the test looks: the next tick would clear a failure line, so it is read as the removal is said.
    const { document, window } = await open(t, fake, 200, "logs");
    await flush(window, 8);
    click(window, listed(document, "tagpup_web.log"));
    await flush(window, 6);
    followOn(window);
    const followed = () => fake.urls().filter((url) => /tagpup_web\.log\?.*after=/.test(url)).length;
    await settled(() => document.getElementById("log-records").textContent === REMOVED.error, "the removal to be said");
    await flush(window, 6);
    assert.equal(document.getElementById("logs-status").textContent, "", "a removed log read as the server failing");
    const asked = followed();
    await new Promise((resolve) => setTimeout(resolve, 150));
    assert.equal(followed(), asked, "a log that is not there was followed on");
    assert.equal(document.getElementById("logs-status").textContent, "", "a removed log read as the server failing");
    assert.equal(document.getElementById("log-raw").hasAttribute("href"), false);
  });

  test("a newly chosen log is not followed from the previous log's end while its first read is in flight", async (t) => {
    let first = 0;
    const slowNewLog = (url) => {
      if (url.includes("after=")) return { ...records(["a later line"]), end: 20500 };
      first += 1;
      const reply = { ...records(["the new log's line"]), end: 777 };
      return first === 1 ? new Promise((resolve) => setTimeout(() => resolve(reply), 150)) : reply;
    };
    const fake = server().first(`/api/activity/logs/${LIGHTHOUSE_LOG}?`, slowNewLog);
    const { document, window } = await open(t, fake, 20, "logs");
    await flush(window, 8);
    click(window, listed(document, "tagpup_web.log"));
    followOn(window);
    await flush(window, 6);
    click(window, document.getElementById("log-back"));
    click(window, listed(document, LIGHTHOUSE_LOG));
    await new Promise((resolve) => setTimeout(resolve, 100));
    const onNew = () => fake.urls().filter((url) => url.startsWith(`/api/activity/logs/${LIGHTHOUSE_LOG}?`) && url.includes("after="));
    assert.deepEqual(onNew(), [], "the new log was followed before its first read answered");
    await settled(() => onNew().length > 0, "the new log to be followed once read");
    assert.ok(onNew().every((url) => url.includes("after=777")), onNew().join("\n"));
  });

  test("a log removed and shown as such stays the chosen one when Logs for this run is overtaken by a filter", async (t) => {
    let listings = 0;
    const withoutIt = () => {
      listings += 1;
      const reply = SERVED.morning.logs;
      if (listings < 2) return reply;
      const gone = { ...reply, logs: reply.logs.filter((file) => file.name !== LIGHTHOUSE_LOG) };
      return new Promise((resolve) => setTimeout(() => resolve(gone), 100));
    };
    const fake = server().first(/\/api\/activity\/logs$/, withoutIt)
      .first(`/api/activity/logs/${LIGHTHOUSE_LOG}?`, REMOVED, { status: 404 });
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 8);
    openTab(window, "logs");
    await flush(window, 4);
    click(window, listed(document, LIGHTHOUSE_LOG));
    await flush(window, 6);
    assert.equal(document.getElementById("log-records").textContent, REMOVED.error);
    openTab(window, "jobs");
    await flush(window, 4);
    click(window, document.querySelector(`#runs-body button.run-logs[data-run="${INDEX_RUN}"][data-log="${INDEX_LOG}"]`));
    choose(window, "log-level", "ERROR");
    await new Promise((resolve) => setTimeout(resolve, 200));
    await flush(window, 6);
    assert.equal(document.getElementById("log-records").textContent, REMOVED.error);
    assert.equal(document.querySelector("button.log-file.chosen"), null,
                 "a button is chosen whose log is not the one shown");
  });

  test("Older on a log removed meanwhile says why where its lines would be", async (t) => {
    const fake = server().first(/tagpup_web\.log\?.*before=/, REMOVED, { status: 404 });
    const { document, window } = await open(t, fake, 5000, "logs");
    await flush(window, 8);
    click(window, listed(document, "tagpup_web.log"));
    await flush(window, 6);
    click(window, document.getElementById("log-older"));
    await flush(window, 6);
    assert.equal(document.getElementById("log-records").textContent, REMOVED.error);
    assert.equal(document.getElementById("log-older").disabled, true);
  });

  test("rapid clicks on two runs' logs show the last one clicked, however slowly the first listing answers", async (t) => {
    let listings = 0;
    const slowFirstClick = () => {
      listings += 1;
      const reply = SERVED.morning.logs;
      return listings === 1 ? new Promise((resolve) => setTimeout(() => resolve(reply), 80)) : reply;
    };
    const fake = server().first(/\/api\/activity\/logs$/, slowFirstClick);
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 8);
    const link = (run) => document.querySelector(`#runs-body button.run-logs[data-run="${run}"][data-log^="indexer-"]`);
    click(window, link(INDEX_RUN));
    click(window, link("index:lighthouse:20260921T151320-4242-2"));
    await new Promise((resolve) => setTimeout(resolve, 150));
    await flush(window, 6);
    assert.equal(document.querySelector("#log-sections button.chosen").dataset.log, LIGHTHOUSE_LOG, "an older click won");
    const read = fake.urls().filter((url) => url.includes("/api/activity/logs/") && url.includes("run=")).at(-1);
    assert.ok(read.startsWith(`/api/activity/logs/${LIGHTHOUSE_LOG}?`), read);
  });

  test("Logs for this run of a run that wrote no log says so, in the server's words", async (t) => {
    const waited = "indexer-harbour-20260921T154720-4242-3.log";
    const fake = server().first(`/api/activity/logs/${waited}?`, SERVED.morning.missing_log, { status: 404 });
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 8);
    click(window, document.querySelector(`#runs-body button.run-logs[data-log="${waited}"]`));
    await flush(window, 8);
    assert.equal(document.getElementById("log-records").textContent, "This run has written no log of its own (yet).");
    assert.equal(document.getElementById("log-run").classList.contains("hidden"), false);
    assert.equal(document.getElementById("log-about").textContent, waited, "a log the listing does not hold: its name");
  });

  test("a data folder with no logs yet says so", async (t) => {
    const { document, window } = await open(t, server("quiet"), 5000, "logs");
    await flush(window, 8);
    assert.equal(document.getElementById("log-sections").textContent, "No program or run has written a log yet.");
    assert.equal(document.getElementById("log-records").textContent, "Choose a log.");
  });

  test("a log with no line to show says so: of the run asked for, or under the filters", async (t) => {
    // #2299: a roots move or a CLI's sync whose log holds none of its lines answers with "No line of this run's
    // matches."; a log the filters leave empty with "No lines match.". Each in its own situation, back again when the
    // run is let go.
    const fake = server("morning", { first: [["/api/activity/logs/", records([])]] });
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 8);
    openTab(window, "logs");
    await flush(window, 4);
    const said = () => document.getElementById("log-records").textContent;
    click(window, listed(document, "tagpup_web.log"));
    await flush(window, 6);
    assert.equal(said(), "No lines match.");
    click(window, document.querySelector(`#runs-body button.run-logs[data-run="${INDEX_RUN}"][data-log="${INDEX_LOG}"]`));
    await flush(window, 6);
    assert.ok(fake.urls().some((url) => url.startsWith(`/api/activity/logs/${INDEX_LOG}?`) && url.includes("run=")));
    assert.equal(said(), "No line of this run's matches.");
    click(window, document.getElementById("log-run-clear"));
    await flush(window, 6);
    assert.equal(said(), "No lines match.");
  });

  test("a run's log is the one the server names, never one the page spells", async (t) => {
    // The indexer's log is named from the run's tag, where a library called "Harbour Photos"
    // is Harbour_Photos (tagpup.logs.run_log); a page spelling it from the library's name
    // asked for a file there is not.
    const named = "indexer-Harbour_Photos-20260926T091000-4242-1.log";
    const timeline = { limit: 50, more: false, entries: [
      { kind: "index", library: "Harbour Photos", time: "2026-09-26 09:10:00", finished: "2026-09-26 09:20:00",
        seconds: 600, what: "index of Regatta 2019", outcome: "completed", counts: { folders: 1 }, id: null,
        run: "index:Harbour_Photos:20260926T091000-4242-1", error: null, logs: [named, "tagpup_web.log"] },
    ] };
    const fake = server("quiet", { first: [["/api/activity/timeline", timeline]] });
    const { document, window } = await open(t, fake, 5000, "jobs");
    await flush(window, 8);
    const links = [...document.querySelectorAll("#runs-body button.run-logs")];
    assert.equal(links.length, 2, "a link for each log the run wrote in");
    click(window, links[0]);
    await flush(window, 6);
    const read = fake.urls().filter((url) => url.includes("/api/activity/logs/") && url.includes("run=")).at(-1);
    assert.ok(read.startsWith(`/api/activity/logs/${named}?`), read);
    click(window, links[1]);
    await flush(window, 6);
    const second = fake.urls().filter((url) => url.includes("/api/activity/logs/") && url.includes("run=")).at(-1);
    assert.ok(second.startsWith("/api/activity/logs/tagpup_web.log?"), second);
  });

  test("Follow asks only for what was written since, and Older for what came before", async (t) => {
    const fake = server();
    const { document, window } = await open(t, fake, 30, "logs");
    await flush(window, 8);
    click(window, listed(document, "tagpup_web.log"));
    followOn(window);
    await new Promise((resolve) => setTimeout(resolve, 120));
    assert.ok(fake.urls().some((url) => /\/api\/activity\/logs\/tagpup_web\.log\?.*after=20480/.test(url)), fake.urls().join("\n"));
    click(window, document.getElementById("log-older"));
    await flush(window, 4);
    assert.ok(fake.urls().some((url) => /before=100/.test(url)), "Older did not read from where the last read began");
  });

  test("Follow draws what was written since, with nothing logged as broken", async (t) => {
    const fake = server("morning", { first: [["/api/activity/logs/", (url) => (url.includes("after=")
      ? { ...records(["a line written since"]), start: 20480, end: 20600 }
      : records(["the first line"]))]] });
    const { document, window, consoleErrors } = await open(t, fake, 30, "logs");
    await flush(window, 8);
    click(window, listed(document, "tagpup_web.log"));
    followOn(window);
    await settled(() => /a line written since/.test(document.body.textContent), "the followed line to be drawn");
    assert.deepEqual(consoleErrors, [], "Follow's answer was thrown away");
  });

  test("a log rolled over while it is followed says so, until it is read again", async (t) => {
    const fake = server("morning", { first: [["/api/activity/logs/errors", {}], ["/api/activity/logs/", (url) => (url.includes("after=")
      ? { ...records(["<b>the new file's line</b>"]), start: 0, end: 60, rotated: url.includes("after=20480") }
      : records(["the first line"]))]] });
    const { document, window } = await open(t, fake, 30, "logs");
    await flush(window, 8);
    const rolled = document.getElementById("log-rolled");
    click(window, listed(document, "tagpup_web.log"));
    await flush(window, 6);
    assert.equal(rolled.textContent, "");
    followOn(window);
    await settled(() => /rolled over while it was followed/.test(rolled.textContent), "the roll over said");
    const view = document.getElementById("log-view");
    assert.doesNotMatch(view.textContent, /the first line/, "the old file's lines under the new one's");
    assert.match(view.textContent, /<b>the new file's line<\/b>/, "a line drawn as markup");
    click(window, listed(document, "tagpup_web.log"));
    assert.equal(rolled.textContent, "");
    await flush(window, 6);   // its read drawn before the page closes
  });

  test("each log says how many errors it holds once counted; the list never waits for it, one not counted says none", async (t) => {
    let count;
    const counting = new Promise((resolve) => { count = resolve; });
    const world = { errors: () => counting };
    const fake = server("morning", { first: [["/api/activity/logs/errors", () => world.errors()]] });
    const { document, window } = await open(t, fake, 5000, "logs");
    await flush(window, 8);
    const errors = (name) => listed(document, name).querySelector(".log-errors").textContent;
    const button = listed(document, "tagpup_web.log");
    assert.equal(errors("tagpup_web.log"), "", "listed before the count came");
    count({ "tagpup_web.log": 2, "tagpup_mcp.log": 0, [INDEX_LOG]: 1 });
    await settled(() => errors("tagpup_web.log"), "the counts drawn");
    assert.deepEqual(["tagpup_web.log", "tagpup_mcp.log", INDEX_LOG, LIGHTHOUSE_LOG].map(errors),
                     ["2 errors in this file", "no errors in this file", "1 error in this file", ""]);
    assert.ok(button.isConnected, "the list was drawn again under the pointer");
    assert.equal(document.getElementById("log-errors-said").textContent, "");
    world.errors = () => answer(500, { success: false, error: "the disk is not answering" });
    openTab(window, "jobs");
    await flush(window, 4);
    openTab(window, "logs");   // come back to: listed and counted again
    await settled(() => document.getElementById("log-errors-said").textContent, "a count that failed said");
    assert.equal(errors("tagpup_web.log"), "", "a count of before the failure kept as if it were now's");
  });

  test("Follow reads nothing while another tab is shown, and follows again once Logs is back", async (t) => {
    const fake = server();
    const { document, window } = await open(t, fake, 20, "logs");
    await flush(window, 8);
    click(window, listed(document, "tagpup_web.log"));
    await flush(window, 6);
    const followed = () => fake.urls().filter((url) => /\/api\/activity\/logs\/tagpup_web\.log\?.*after=/.test(url)).length;
    followOn(window);
    await settled(() => followed() > 0, "Follow to read");
    openTab(window, "resources");
    await flush(window, 4);
    const left = followed();
    await new Promise((resolve) => setTimeout(resolve, 200));
    assert.equal(followed(), left, "Logs was still followed under another tab");
    openTab(window, "logs");
    await settled(() => followed() > left, "Follow to read once Logs is back");
    assert.ok(shown(document, "log-view"), "the log followed was not left open");
  });
});
