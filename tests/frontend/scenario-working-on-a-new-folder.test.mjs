/**
 * V32: somebody adds a folder and works on it in Organize at once (plan docs/plans/working-on-a-new-folder.md, cut A;
 * findings #3407, #3408). They add it from the folder (the Add question), run Suggest before its index ends, open a view
 * of the library and come back, and the index ends. The page follows the library's queue whoever queued the folder, from
 * what the header's job line hears (web/common/job-line.js, GET /api/activity/now every 3 s; #3960): while the index runs
 * the line's reads are the only reads of it; the page keeps following in a view and after it, does not show the list it
 * kept from before the index, and when the index ends asks its status once, reads again what it wrote -- the Library
 * pane's folders, the open folder, the open view -- and keeps the index's closing sentence on the status line. Around it:
 * rapid folder switches, a reply for the library left, two folders queued with the open one second, an index that starts
 * and ends between two of the line's reads, what runs refused mid-index, and an index cancelled; and more indexes ending
 * than the queue names (#4247): twelve inside one of the line's reads, while the page is hidden, and across a server
 * started again. When the index's status offers Re-examine (`reexamine`: some of
 * the new faces have a likely name, or their matching failed), its Re-examine is a link to TagTuner's Re-examine of that
 * folder (cut D; #3420, #3423), made from the field and never from the words.
 *
 * The queue is the server's as tagpup/jobs/indexing.py IndexQueue gives it: its folders as active() lists them, answered as
 * Now names them (harness.mjs nowOfQueue), each folder's status from status() (READY for one nobody asked about). Folder
 * names are invented.
 */
import { test, describe, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { advance, answer, answerDialogs, click, flush, FakeServer, LEAVE_OPEN, loadApp, nowOfQueue, openFolder, pageExports,
  photoRecord, testClock } from "./harness.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const ROOT = "D:\\Pictures\\Meet 2026";
const HEAT_1 = `${ROOT}\\Heat 1`;
const HEAT_2 = `${ROOT}\\Heat 2`;
const REGATTA = "D:\\Pictures\\Regatta";
const HARBOUR = "D:\\Pictures\\Harbour";
const READY = { status: "completed", percent: 100, message: "Ready" };
const CLOSING = "Folder indexed. 12 photos read, 12 new. Baked 12 photos. 3 new faces: Re-examine to name them.";
// The index's closing sentences as tagpup/services/indexing.py says them: some new faces with a likely name, and none.
const LIKELY = "Folder indexed. 3 of the 5 new faces have a likely name: open Re-examine on their folder to confirm them.";
const NONE_LIKELY = "Folder indexed. None of the 4 new faces looks enough like anyone named to be proposed: they wait in Identify Faces.";
const FAILED = "Folder indexed. The photos are indexed, but matching their faces failed: RuntimeError: out of memory. Open "
  + "Re-examine on their folder, or run cluster-faces in the TagPup CLI.";
const TUNER = "http://localhost:8091/photo_index/";
const APPS = { this: "tagpup", apps: { tagpup: "http://localhost:8090/photo_index/", tuner: TUNER } };
const reexamineOf = (folder) => `${TUNER}?mode=folder-match&reexamine=${encodeURIComponent(folder)}`;

const nameOf = (folder) => folder.split("\\").pop();
const pathIn = (url) => new URL(url, "http://localhost").searchParams.get("path");

/** The library's index queue, which a test moves on: one folder indexing, the rest waiting, each one's status. Its runs'
 * tags carry `server`, as the server's carry its process (a server started again empties `ended` and counts anew). */
function queueOf(held = [REGATTA, HARBOUR]) {
  const q = { running: null, waiting: [], statuses: {}, held: new Set(held), runs: 0, ended: [], server: "" };
  const status = (folder, values) => { q.statuses[folder] = { percent: 0, folder, ...values }; };
  // Each run by a tag of its own, as the server names it (tagpup/core/runs.py index_tag); its end is kept (IndexQueue.now).
  const start = (folder) => {
    q.runs += 1;
    q.running = { folder, percent: 0, message: "Starting indexing...", run: `index:photo_index:${q.server}${q.runs}` };
    status(folder, { status: "running", message: q.running.message });
  };
  q.add = (folder) => {
    q.held.add(folder);
    if (!q.running) start(folder);
    else {
      q.waiting.push(folder);
      status(folder, { status: "queued", message: "Waiting to be indexed..." });
    }
  };
  q.progress = (percent, message) => {
    Object.assign(q.running, { percent, message });
    status(q.running.folder, { status: "running", percent, message });
  };
  q.finish = (how = "completed", message = CLOSING, reexamine = null) => {
    status(q.running.folder, { status: how, percent: 100, message, ...(reexamine ? { reexamine } : {}) });
    q.ended.push({ run: q.running.run, paths: [q.running.folder] });
    q.running = null;
    const next = q.waiting.shift();
    if (next) start(next);
  };
  q.cancel = (folder) => {
    q.waiting = q.waiting.filter((each) => each !== folder);
    status(folder, { status: "cancelled", message: "Cancelled." });
  };
  q.active = () => ({
    active: q.running ? [{ folder: q.running.folder, name: nameOf(q.running.folder), percent: q.running.percent,
      message: q.running.message }] : [],
    queued: q.waiting.map((folder) => ({ folder, name: nameOf(folder) })),
    busy: Boolean(q.running || q.waiting.length), remaining: (q.running ? 1 : 0) + q.waiting.length,
    run: q.running ? q.running.run : null, ended: q.ended,
  });
  return q;
}

const NOT_HELD = (folder) => ({ library: "photo_index", folder, photos: 2, photos_held: 0, photos_not_held: 2,
  folders_not_held: 1, first_not_held: folder, ignored: false, mark: "disk_only", suggest_looks: true });
const HELD = (folder) => ({ ...NOT_HELD(folder), photos_held: 2, photos_not_held: 0, folders_not_held: 0, first_not_held: null,
  mark: "held", suggest_looks: false });

/** The page on photo_index over `q`; `activeReply` gives the queue's folders instead of `q` when given, and what runs is
 * refused (503, the server starting) while `refused()` says so. */
async function page(t, q, { activeReply, refused = () => false, suggest = () => ({ status: "idle" }), kept = {}, apps = APPS } = {}) {
  const now = nowOfQueue(activeReply || (() => q.active()));
  const server = new FakeServer()
    .on("/api/apps", apps)
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index", "other"], selected: "photo_index" })
    .on("/api/activity/now", (url) => (refused() ? answer(503, { success: false, error: "The server is starting" }) : now(url)))
    .on("/api/folder/index-status", (url) => q.statuses[pathIn(url)] || READY)
    .on("/api/folder/membership", (url) => (q.held.has(pathIn(url)) ? HELD(pathIn(url)) : NOT_HELD(pathIn(url))))
    .on("/api/folder/add", (url, body) => {
      q.add(body.folder_path);
      return { success: true, status: "running", library: "photo_index", folder: body.folder_path, added: 2,
        queued: [body.folder_path], already_queued: [], invalid: [], pending: q.waiting.length + 1 };
    })
    .on("/api/folder/suggest-start", { success: true, status: "running" })
    .on("/api/folder/suggest-status", (url) => suggest(pathIn(url)))
    .on("/api/folder/scan", (url) => {
      const folder = pathIn(url);
      return ["IMG_0001.jpg", "IMG_0002.jpg"].map((filename) => photoRecord({ path: `${folder}\\${filename}`, filename }));
    })
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/library/navigator?section=folders", { folders: [] })
    .on("/api/library/navigator", {})
    .on("/api/library/ids", { source: {}, total: 2, ids: [101, 102], videos: [], complete: true })
    .on("/api/library/cards", (url) => ({
      cards: decodeURIComponent((url.match(/ids=([^&]+)/) || [])[1] || "").split(",").filter(Boolean).map(Number)
        .map((id) => ({ id, name: `IMG_${id}.jpg`, path: `${HARBOUR}\\IMG_${id}.jpg`, taken: "2026:05:01 10:00:00" })),
    }));
  const ctx = await loadApp("tagpup", {
    t, url: "http://localhost:8090/photo_index/", server,
    before: (window) => { for (const [key, value] of Object.entries(kept)) window.localStorage.setItem(key, value); },
  });
  ctx.alerts = [];
  // A sentence the page says (web/common/dialog.js tellOwner) is kept, and left open as every question is: none is expected.
  answerDialogs(ctx, (question) => { if (question.kind === "say") ctx.alerts.push(question.message); return LEAVE_OPEN; });
  const $ = (id) => ctx.document.getElementById(id);
  Object.assign(ctx, {
    $,
    q,
    state: pageExports(ctx.window, "web/tagpup/state.js").state,
    // What the page follows of the queue (its one follower, suggestions.js); the header's line says what runs.
    bar: () => pageExports(ctx.window, "web/tagpup/state.js").state.indexFollow.known.size > 0,
    following: (folder) => [...pageExports(ctx.window, "web/tagpup/state.js").state.indexFollow.known.values()].includes(folder),
    status: () => $("status-text").textContent,
    links: () => [...$("status-text").querySelectorAll("a")].map((a) => ({ text: a.textContent, href: a.href, target: a.target })),
    asks: () => server.urls().filter((u) => u.includes("/api/activity/now")),
    // What the page asks of the queue itself: nothing, but a folder's status at its run's end.
    ownAsks: () => server.urls().filter((u) => u.includes("/api/folder/index-status")),
    statusAsks: () => server.urls().filter((u) => u.includes("/api/folder/index-status")).map(pathIn),
    scans: (folder, forced) => server.urls().filter((u) => u.includes("/api/folder/scan") && pathIn(u) === folder
      && (forced === undefined || u.includes(`force=${forced}`))).length,
    folderReads: () => server.urls().filter((u) => u.includes("/api/library/navigator?section=folders")).length,
    tick: async (ms = 3000) => {   // the header's line asks what runs every 3 s
      await advance(ctx.window, ms);
      await flush(ctx.window, 6);
    },
  });
  return ctx;
}

/** Open `folder` (looked at: nothing asked) and add it by the head's Add, answering its question with Add. */
async function addFromOrganize(ctx, folder) {
  await openFolder(ctx, folder);
  assert.ok(!ctx.$("add-folder-modal").classList.contains("active"), "fixture: opening the folder asked");
  click(ctx.window, ctx.$("btn-add-open-folder"));
  await flush(ctx.window);
  assert.ok(ctx.$("add-folder-modal").classList.contains("active"), "fixture: the Add question was not asked");
  click(ctx.window, ctx.$("btn-add-folder"));
  await flush(ctx.window, 8);
}

describe("V32: a folder added, worked on in Organize, a view and back, and its index ends", () => {
  test("a folder added while the Folders tab is shown: the tab is read again (cut F)", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q);
    await ctx.tick(200);
    const reads = ctx.folderReads();
    assert.ok(reads >= 1, "fixture: the Folders tab was not read as the page started");
    await addFromOrganize(ctx, HEAT_1);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.folderReads(), reads + 1, "the folder just queued is not in the Folders tab");
  });

  test("the page follows the index throughout, reads again what it wrote, and keeps its closing sentence", async (t) => {
    let suggesting = false;
    const q = queueOf();
    const ctx = await page(t, q, {
      suggest: (folder) => (folder === HEAT_1 && suggesting
        ? { status: "preparing", completed: 0, total: 0, message: "Waiting for this folder to be indexed first" }
        : { status: "idle" }),
    });
    await addFromOrganize(ctx, HEAT_1);
    q.progress(30, "Generating embeddings: 30% (3/10)");
    await ctx.tick();
    assert.ok(ctx.following(HEAT_1), "the index is not followed");

    // Suggest before the index ends: it waits, its bar carrying the index's progress (one bar, #2355).
    suggesting = true;
    click(ctx.window, ctx.$("btn-suggest-tags"));
    await ctx.tick(1600);
    assert.ok(!ctx.$("suggest-progress-container").classList.contains("hidden"));
    assert.equal(ctx.$("suggest-progress-bar").style.width, "30%");
    suggesting = false;

    // A view of the library: the index is followed on, in the view.
    pageExports(ctx.window, "web/tagpup/library-view.js").browseWholeLibrary();
    await ctx.tick(200);
    assert.ok(ctx.state.library, "fixture: no view opened");
    q.progress(60, "Generating embeddings: 60% (6/10)");
    const inView = ctx.asks().length;
    await ctx.tick();
    assert.ok(ctx.asks().length > inView && ctx.following(HEAT_1), "the index is no longer followed in a library view");

    // Back to the folder: the list kept from before the index is not shown, it is read again; the index is followed.
    const scansBefore = ctx.scans(HEAT_1);
    ctx.window.history.back();
    await ctx.tick(300);
    assert.equal(ctx.state.library, null, "fixture: Back did not close the view");
    assert.ok(ctx.scans(HEAT_1) > scansBefore, "the folder's kept list from before its index was shown");
    assert.doesNotMatch(ctx.$("list-stats").textContent, /cached/);
    const readBeforeTheEnd = ctx.folderReads();

    // While it ran, the header's line's reads were the only reads of the queue.
    assert.deepEqual(ctx.ownAsks(), [], "the page asked the queue itself while the index ran");

    // The index ends.
    const forced = ctx.scans(HEAT_1, true);
    q.finish();
    await ctx.tick();
    await ctx.tick(200);
    assert.deepEqual(ctx.statusAsks(), [HEAT_1], "the ended index's status was not asked once");
    assert.equal(ctx.scans(HEAT_1, true), forced + 1, "the open folder was not read again when its index ended");
    assert.equal(ctx.status(), `Heat 1: ${CLOSING}`, "the index's closing sentence is not on the status line");
    assert.ok(!ctx.bar(), "the bar stayed up");
    assert.deepEqual(ctx.alerts, []);
    // The Folders tab, on screen, is read again after the navigator's pause (navigator.js NAV_COUNTS_MS): the new folder
    // appears there with its photos (#3407).
    await ctx.tick(1300);
    assert.equal(ctx.folderReads(), readBeforeTheEnd + 1, "the Folders tab was not read again after the index");

    // Nothing is queued: the page asks the queue nothing more of its own.
    await ctx.tick(9000);
    assert.equal(ctx.scans(HEAT_1, true), forced + 1, "the open folder was read again once more");
    assert.deepEqual(ctx.ownAsks().map(pathIn), [HEAT_1], "the page asks the queue on with nothing queued");
  });

  test("an index that starts and ends between two of the line's reads: its end is seen, by its run", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q);
    await openFolder(ctx, HEAT_1);
    await ctx.tick();
    // Queued elsewhere (TagTuner, the Settings page's Manage folders) and indexed at once, between two answers.
    q.add(HEAT_1);
    const now = ctx.server.urls().length;
    q.finish("completed", LIKELY, HEAT_1);
    assert.equal(ctx.server.urls().length, now, "fixture: the page asked while the index ran");
    const forced = ctx.scans(HEAT_1, true);
    await ctx.tick();
    await ctx.tick(200);
    assert.deepEqual(ctx.statusAsks(), [HEAT_1]);
    assert.equal(ctx.scans(HEAT_1, true), forced + 1, "the index that ran between two reads was not seen to end");
    assert.equal(ctx.status(), `Heat 1: ${LIKELY}`);
    assert.deepEqual(ctx.links(), [{ text: "Re-examine", href: reexamineOf(HEAT_1), target: "_blank" }]);
  });

  test("the index ends in a library view: the view is read again", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q);
    await addFromOrganize(ctx, HEAT_1);
    pageExports(ctx.window, "web/tagpup/library-view.js").browseWholeLibrary();
    await ctx.tick(200);
    const ids = () => ctx.server.urls().filter((u) => u.includes("/api/library/ids")).length;
    const before = ids();
    q.finish();
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ids(), before + 1, "the view was not read again when the index ended");
    assert.equal(ctx.status(), `Heat 1: ${CLOSING}`);
  });
});

describe("V32: around it", () => {
  test("a sync's batch ends all at once: the view is read again once, not once per folder (#3410)", async (t) => {
    // IndexQueue.active lists each folder of a `together` job as its own running entry; they leave the list in one tick.
    const q = queueOf([REGATTA, ROOT, HEAT_1, HEAT_2]);
    let batch = [HEAT_1, HEAT_2];
    q.active = () => ({
      active: batch.map((folder) => ({ folder, name: nameOf(folder), percent: 50, message: "Reading metadata: 50%" })),
      queued: [], busy: batch.length > 0, remaining: batch.length,
    });
    for (const folder of batch) q.statuses[folder] = { status: "running", percent: 50, folder, message: "Reading metadata" };
    const ctx = await page(t, q);
    await openFolder(ctx, ROOT);
    // The header's line asks once the page heard it is at this PC (web/common/me.js): its first answer, the batch
    // running, may land after the folder opened, whose Folders tab that reads again after the navigator's pause.
    await ctx.tick(1400);
    assert.ok(ctx.following(HEAT_1) && ctx.following(HEAT_2), "the batch's folders are not followed");
    const forced = ctx.scans(ROOT, true);
    const folderReads = ctx.folderReads();
    batch = [];
    // One run: the server gives the batch's folders one status, named by its first folder (tagpup/jobs/indexing.py).
    const ended = { status: "completed", percent: 100, folder: HEAT_1, message: "Folder indexed. 10 photos read, 10 new." };
    for (const folder of [HEAT_1, HEAT_2]) q.statuses[folder] = { ...ended };
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.scans(ROOT, true), forced + 1, "the open folder was read again once per folder of the batch");
    await ctx.tick(1300);   // the navigator's pause (navigator.js NAV_COUNTS_MS)
    assert.equal(ctx.folderReads(), folderReads + 1, "the Folders tab was read again once per folder of the batch");
    assert.equal(ctx.status(), "Heat 1: Folder indexed. 10 photos read, 10 new.", "the batch's sentence was said once per folder (#3417)");
  });

  test("a list kept before an index that ended is not shown after a reload (#3411)", async (t) => {
    const q = queueOf();
    const first = await page(t, q);
    await addFromOrganize(first, HEAT_1);
    q.progress(50, "Reading metadata: 50%");
    await openFolder(first, HARBOUR);   // another folder is open when the index ends: the kept list of Heat 1 is not read again
    await first.tick();
    const browser = () => Object.fromEntries(Object.keys(first.window.localStorage)
      .map((key) => [key, first.window.localStorage.getItem(key)]));
    assert.ok(Object.keys(browser()).some((key) => key.startsWith("tagpup_cache_")), "fixture: no scan was kept");
    q.finish();
    await first.tick();
    await first.tick(200);
    // F5: the page is loaded again over the same browser storage, the queue idle, and the folder opened within 30 minutes.
    const reloaded = await page(t, queueOf(), { kept: browser() });
    await openFolder(reloaded, HEAT_1);
    await reloaded.tick(200);
    assert.equal(reloaded.scans(HEAT_1), 1, "the list kept from before the index was shown");
    assert.doesNotMatch(reloaded.$("list-stats").textContent, /cached/);
  });

  test("rapid folder switches while an index runs: one ask out at a time, and only a folder it holds is read again", async (t) => {
    const q = queueOf([REGATTA, HARBOUR, HEAT_1]);
    q.add(HEAT_1);   // queued elsewhere (TagTuner, a watcher's sync): the page learns of it from the queue
    let out = 0;
    let most = 0;
    const ctx = await page(t, q, {
      activeReply: () => {
        out += 1;
        most = Math.max(most, out);
        return new Promise((resolve) => setTimeout(() => {
          out -= 1;
          resolve(q.active());
        }, 40));
      },
    });
    await ctx.tick(100);
    assert.ok(ctx.bar(), "an index the page did not start is not shown");

    for (const folder of [REGATTA, HARBOUR, HEAT_1, REGATTA, HARBOUR]) await openFolder(ctx, folder, { settle: 1 });
    await ctx.tick(200);
    assert.equal(most, 1, "two asks of the queue were out at once");
    assert.equal(ctx.state.scannedFolder, HARBOUR);

    // It ends with Harbour open: Harbour holds none of its photos, so it is not read again; the sentence is said.
    const forced = ctx.scans(HARBOUR, true);
    q.finish();
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.scans(HARBOUR, true), forced, "a folder the index did not touch was read again");
    assert.equal(ctx.status(), `Heat 1: ${CLOSING}`);

    // Heat 1 opened again: the list this browser kept from before its index is not shown.
    const scans = ctx.scans(HEAT_1);
    await openFolder(ctx, HEAT_1);
    await ctx.tick(200);
    assert.equal(ctx.scans(HEAT_1), scans + 1, "the kept list from before the index was shown");
  });

  test("a scan out when its folder's index ends reads the folder again as it lands", async (t) => {
    const q = queueOf([REGATTA, HEAT_1]);
    q.add(HEAT_1);
    const ctx = await page(t, q);
    let release = null;
    ctx.server.first("/api/folder/scan", (url) => new Promise((resolve) => {
      const folder = pathIn(url);
      const reply = ["IMG_0001.jpg"].map((filename) => photoRecord({ path: `${folder}\\${filename}`, filename }));
      if (release) resolve(reply);
      else release = () => resolve(reply);
    }));
    await openFolder(ctx, HEAT_1, { settle: 2 });
    q.finish();
    await ctx.tick();
    assert.equal(ctx.scans(HEAT_1), 1, "fixture: the first scan is still out");
    release();
    await ctx.tick(200);
    assert.equal(ctx.scans(HEAT_1), 2, "the scan taken before the end was shown");
    assert.equal(ctx.state.scannedFolder, HEAT_1);
    assert.equal(ctx.status(), `Heat 1: ${CLOSING}`);
  });

  test("switching library mid-index: the answer of the library left is dropped", async (t) => {
    const q = queueOf([REGATTA, HEAT_1]);
    q.add(HEAT_1);
    let release = null;
    const ctx = await page(t, q, {
      activeReply: () => new Promise((resolve) => { release = () => resolve(q.active()); }),
    });
    assert.ok(release, "fixture: the queue was not asked at load");
    ctx.window.history.pushState({}, "", "/other/");
    release();
    await ctx.tick(3000);
    assert.ok(!ctx.bar(), "the queue of the library left was shown");
    q.finish();
    await ctx.tick(6000);
    assert.deepEqual(ctx.statusAsks(), [], "the library left's folders were followed");
  });

  test("two folders queued, the open one second in line: each end is its own, the open one read again at its own", async (t) => {
    const q = queueOf([REGATTA, HEAT_1, HEAT_2]);
    q.add(HEAT_2);
    q.add(HEAT_1);
    const ctx = await page(t, q);
    await openFolder(ctx, HEAT_1);
    q.progress(40, "Reading metadata: 40%");
    await ctx.tick();
    assert.ok(ctx.following(HEAT_2) && ctx.following(HEAT_1));
    const percent = () => pageExports(ctx.window, "web/tagpup/suggestions.js").indexPercent();
    assert.equal(percent(), 0, "the open folder waits: its index has not started");

    const forced = ctx.scans(HEAT_1, true);
    q.finish("completed", "Folder indexed. 5 photos read, 5 new.");
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.scans(HEAT_1, true), forced, "the open folder was read again at the other folder's end");
    assert.equal(ctx.status(), "Heat 2: Folder indexed. 5 photos read, 5 new.");
    assert.ok(ctx.following(HEAT_1) && !ctx.following(HEAT_2));

    q.progress(50, "Generating embeddings: 50%");
    await ctx.tick();
    assert.equal(percent(), 50);
    q.finish();
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.scans(HEAT_1, true), forced + 1, "the open folder was not read again at its own end");
    assert.equal(ctx.status(), `Heat 1: ${CLOSING}`);
    assert.ok(!ctx.bar());
    assert.deepEqual(ctx.statusAsks(), [HEAT_2, HEAT_1], "each end's status was not asked once");
  });

  test("an index cancelled before it started: nothing is read again, and the other is followed to its end", async (t) => {
    const q = queueOf([REGATTA, HEAT_1, HEAT_2]);
    q.add(HEAT_2);
    q.add(HEAT_1);
    const ctx = await page(t, q);
    await openFolder(ctx, HEAT_1);
    const forced = ctx.scans(HEAT_1, true);
    q.cancel(HEAT_1);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.scans(HEAT_1, true), forced, "a cancelled index wrote nothing, and the folder was read again");
    assert.ok(ctx.following(HEAT_2) && !ctx.following(HEAT_1));
    q.finish();
    await ctx.tick();
    await ctx.tick(200);
    assert.ok(!ctx.bar());
    assert.deepEqual(ctx.statusAsks(), [HEAT_2], "a folder that never ran was asked about");
  });

  test("what runs refused mid-index (the server starting): the page works on, says nothing wrong, and sees the end at the next answer", async (t) => {
    let refusing = false;
    const q = queueOf();
    const ctx = await page(t, q, { refused: () => refusing });
    await addFromOrganize(ctx, HEAT_1);
    assert.match(ctx.status(), /Added to photo_index; indexing it now/);
    await ctx.tick();
    assert.ok(ctx.following(HEAT_1));
    refusing = true;
    q.finish();   // it ends while nothing answers
    const forced = ctx.scans(HEAT_1, true);
    await ctx.tick(20000);
    assert.equal(ctx.scans(HEAT_1, true), forced, "fixture: the end was heard while what runs was refused");
    assert.doesNotMatch(ctx.status(), /error|fail|could not/i, "the status line says something went wrong");
    assert.ok(!ctx.$("status-dot").className.includes("error"), "the status line says something went wrong");
    assert.deepEqual(ctx.alerts, []);
    assert.equal(ctx.state.scannedFolder, HEAT_1, "the folder is still open");
    refusing = false;
    await ctx.tick(60000);   // the line's next ask, after its longest wait (poll.js)
    await ctx.tick(200);
    assert.equal(ctx.scans(HEAT_1, true), forced + 1, "the end was not seen at the next answer");
    assert.equal(ctx.status(), `Heat 1: ${CLOSING}`);
    assert.deepEqual(ctx.statusAsks(), [HEAT_1]);
  });
});

describe("V32: more indexes end than the queue names (#4247)", () => {
  // Manage folders ticked on more than ten small subfolders: each is its own run, and each ends in a moment.
  const HEATS = Array.from({ length: 15 }, (_, at) => `${ROOT}\\Heat ${at + 1}`);
  const INDEXED = "Folder indexed.";
  const keptOf = (ctx, folder) => Object.keys(ctx.window.localStorage)
    .filter((key) => key.startsWith("tagpup_cache_") && key.toLowerCase().endsWith(folder.toLowerCase().split("\\").pop()));
  /** `folders` queued and each indexed to its end between two of the line's reads. */
  const runEach = (q, folders) => {
    folders.forEach((folder) => q.add(folder));
    folders.forEach(() => q.finish("completed", INDEXED));
  };
  const shown = (ctx, visible) => {
    Object.defineProperty(ctx.document, "visibilityState", { configurable: true, get: () => (visible ? "visible" : "hidden") });
    ctx.document.dispatchEvent(new ctx.window.Event("visibilitychange"));
  };

  /** The page open on Heat 1, Heat 2's list kept in this browser before it; the line has heard the queue idle. */
  async function openOnHeat1(t, options) {
    const q = queueOf();
    const ctx = await page(t, q, options);
    await openFolder(ctx, HEAT_2);
    await openFolder(ctx, HEAT_1);
    await ctx.tick();
    assert.equal(keptOf(ctx, HEAT_2).length, 1, "fixture: Heat 2's list was not kept");
    return { q, ctx };
  }

  /** The two runs the answer does not name, Heat 1's and Heat 2's, ended: their count is said, every list kept is
   * forgotten and the open folder (Heat 1, one of them) is read again; the ten it names are each said once. */
  function heardTwelve(ctx, forced, named) {
    assert.deepEqual(ctx.statusAsks(), named, "each named end's status was not asked once");
    assert.equal(ctx.scans(HEAT_1, true), forced + 1, "the open folder, indexed by a run not named, was not read again");
    assert.deepEqual(keptOf(ctx, HEAT_2), [], "the list kept from before Heat 2's index was not forgotten");
    assert.match(ctx.status(), /^Heat 3: Folder indexed\. .*Heat 12: Folder indexed\. 2 more indexes ended meanwhile: Status says how\.$/);
  }

  test("twelve indexes end inside one of the line's reads: the ten named are said, the other two counted, and the open folder read again", async (t) => {
    const { q, ctx } = await openOnHeat1(t);
    const forced = ctx.scans(HEAT_1, true);
    runEach(q, HEATS.slice(0, 12));
    await ctx.tick();
    await ctx.tick(200);
    heardTwelve(ctx, forced, HEATS.slice(2, 12));
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.statusAsks().length, 10, "an end was said twice");
  });

  test("the page hidden while twelve indexes end: nothing is asked meanwhile, and shown again it hears them all", async (t) => {
    const { q, ctx } = await openOnHeat1(t);
    const forced = ctx.scans(HEAT_1, true);
    shown(ctx, false);
    const asked = ctx.asks().length;
    runEach(q, HEATS.slice(0, 12));
    await ctx.tick(60000);
    assert.equal(ctx.asks().length, asked, "fixture: the line asked while the page was hidden");
    shown(ctx, true);
    await ctx.tick(200);
    await ctx.tick(200);
    heardTwelve(ctx, forced, HEATS.slice(2, 12));
  });

  test("the server started again: the old server's ends are not said twice, and the new one's twelve are all heard", async (t) => {
    let restarting = false;
    const { q, ctx } = await openOnHeat1(t, { refused: () => restarting });
    runEach(q, HEATS.slice(12, 15));   // heard from the old server
    await ctx.tick();
    await ctx.tick(200);
    assert.deepEqual(ctx.statusAsks(), HEATS.slice(12, 15), "fixture: the old server's ends were not heard");
    const forced = ctx.scans(HEAT_1, true);
    restarting = true;
    Object.assign(q, { server: "b", ended: [], runs: 0 });   // its queue is a new one, counting its ends from 1
    runEach(q, HEATS.slice(0, 12));
    await ctx.tick(20000);
    restarting = false;
    await ctx.tick(60000);   // the line's next ask, after its longest wait (poll.js)
    await ctx.tick(200);
    heardTwelve(ctx, forced, [...HEATS.slice(12, 15), ...HEATS.slice(2, 12)]);
  });
});

describe("V32: the index's new faces offer Re-examine, a link to TagTuner's", () => {
  test("a likely name found: the sentence's Re-examine opens TagTuner's Re-examine of the folder", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q);
    await addFromOrganize(ctx, HEAT_1);
    q.finish("completed", LIKELY, HEAT_1);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.status(), `Heat 1: ${LIKELY}`, "the link changed the sentence's words");
    assert.deepEqual(ctx.links(), [{ text: "Re-examine", href: reexamineOf(HEAT_1), target: "_blank" }]);
  });

  test("the matching of the new faces failed: its Re-examine is a link too (#3420)", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q);
    await addFromOrganize(ctx, HEAT_1);
    q.finish("completed", FAILED, HEAT_1);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.status(), `Heat 1: ${FAILED}`);
    assert.deepEqual(ctx.links(), [{ text: "Re-examine", href: reexamineOf(HEAT_1), target: "_blank" }]);
  });

  test("the words without the status's field link nothing: the field is the offer (#3423)", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q);
    await addFromOrganize(ctx, HEAT_1);
    q.finish("completed", LIKELY);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.status(), `Heat 1: ${LIKELY}`);
    assert.deepEqual(ctx.links(), []);
  });

  test("no new face with a likely name: the sentence says so and links nothing", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q);
    await addFromOrganize(ctx, HEAT_1);
    q.finish("completed", NONE_LIKELY);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.status(), `Heat 1: ${NONE_LIKELY}`);
    assert.deepEqual(ctx.links(), []);
  });

  test("a sync's batch, one status named by its first folder (#3417): one link, to that folder", async (t) => {
    const q = queueOf([REGATTA, ROOT, HEAT_1, HEAT_2]);
    let batch = [HEAT_1, HEAT_2];
    q.active = () => ({
      active: batch.map((folder) => ({ folder, name: nameOf(folder), percent: 50, message: "Reading metadata: 50%" })),
      queued: [], busy: batch.length > 0, remaining: batch.length,
    });
    for (const folder of batch) q.statuses[folder] = { status: "running", percent: 50, folder, message: "Reading metadata" };
    const ctx = await page(t, q);
    await openFolder(ctx, ROOT);
    await ctx.tick(200);
    batch = [];
    const ended = { status: "completed", percent: 100, folder: HEAT_1, message: LIKELY, reexamine: HEAT_1 };
    for (const folder of [HEAT_1, HEAT_2]) q.statuses[folder] = { ...ended };
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.status(), `Heat 1: ${LIKELY}`);
    assert.deepEqual(ctx.links().map((link) => link.href), [reexamineOf(HEAT_1)]);
  });

  test("no TagTuner to point at: the words stay words", async (t) => {
    const q = queueOf();
    const ctx = await page(t, q, { apps: { this: "tagpup", apps: {} } });
    await addFromOrganize(ctx, HEAT_1);
    q.finish("completed", LIKELY, HEAT_1);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.status(), `Heat 1: ${LIKELY}`);
    assert.deepEqual(ctx.links(), []);
  });

  test("a status said before TagTuner's address is known keeps its own words", async (t) => {
    let answer = null;
    const q = queueOf();
    const ctx = await page(t, q, { apps: () => new Promise((resolve) => { answer = resolve; }) });
    await addFromOrganize(ctx, HEAT_1);
    q.finish("completed", LIKELY, HEAT_1);
    await ctx.tick();
    await ctx.tick(200);
    assert.equal(ctx.status(), `Heat 1: ${LIKELY}`);
    assert.ok(answer, "fixture: TagTuner's address was not asked");
    pageExports(ctx.window, "web/tagpup/status.js").setStatus("ready", "Saved 1 photo", { transient: false });
    answer(APPS);
    await flush(ctx.window, 6);
    assert.equal(ctx.status(), "Saved 1 photo");
    assert.deepEqual(ctx.links(), []);
  });
});
