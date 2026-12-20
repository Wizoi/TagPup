/**
 * What the page does with suggestions a Suggest that only looked found (findings #545 and #547).
 *
 * They are kept in the server's memory, for a while, not in the library. When the owner adds the folder
 * the library holds it and the next Suggest must be the run that saves; when the server has let the
 * analysis go the page says so and clears the copy it held. Names are fictional.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, nowOfQueue, photoRecord, flush, click, openFolder, closeAllApps, answerDialogs } from "./harness.mjs";

afterEach(() => closeAllApps());

const FOLDER = "\\\\harbour-nas\\photos\\2019\\Lighthouse Trip";
const A = `${FOLDER}\\IMG_0001.jpg`;
const B = `${FOLDER}\\IMG_0002.jpg`;
const photos = () => [photoRecord({ path: A, filename: "IMG_0001.jpg" }), photoRecord({ path: B, filename: "IMG_0002.jpg" })];

const NOT_HELD = {
  library: "ridge-track", folder: FOLDER, photos: 2, photos_held: 0, photos_not_held: 2,
  folders_not_held: 1, first_not_held: FOLDER, ignored: false, mark: "disk_only", suggest_looks: true,
};
// As the server answers a folder it holds: Suggest saves there (`suggest_looks` false, #4128).
const HELD = { ...NOT_HELD, photos_held: 2, photos_not_held: 0, folders_not_held: 0, first_not_held: null, mark: "held",
  suggest_looks: false };
const offer = { tags: [{ tag: "Trips/Lighthouse", score: 0.9 }], people: [], title: null };
const OFFERS = { [A]: offer, [B]: offer };

/** A server whose library holds the folder once it is added (`state.held`), and whose memory of a look is dropped then. */
function server(state) {
  return new FakeServer()
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["ridge-track"] })
    .on("/api/folder/membership", () => state.membership || (state.held ? HELD : NOT_HELD))
    // The index of an added folder: running at first, then done (what runs, as the header's line hears it, and the
    // folder's status once its run has ended).
    .on("/api/activity/now", nowOfQueue(() => {
      if (!state.held) return { active: [], queued: [] };
      state.indexPolls = (state.indexPolls || 0) + 1;
      // A test that asks what the status line says of the folder's Suggest holds the run: its closing sentence is the
      // line's too, and which of the two came last depended on the load (the header polls every 3 s, Suggest's status every 1 s).
      return state.indexPolls < 2 || state.holdIndex
        ? { active: [{ folder: FOLDER, name: "Lighthouse Trip", percent: 40, message: "Indexing..." }], queued: [] }
        : { active: [], queued: [] };
    }, "ridge-track"))
    .on("/api/folder/index-status", () => (state.held ? { status: "completed", percent: 100, message: "Folder indexed.", folder: FOLDER }
      : { status: "completed", percent: 100, message: "Ready" }))
    .on("/api/folder/add", () => {
      state.held = true;
      state.look = null;   // the server drops the look when the folder is added (tagpup.jobs.suggestions.dropped_by_add)
      return { success: true, status: "running", library: "ridge-track", folder: FOLDER, added: 1, queued: [FOLDER],
        already_queued: [], invalid: [], pending: 1 };
    })
    .on("/api/folder/suggest-start", () => {
      state.look = state.held ? null : OFFERS;
      state.saved = state.held ? OFFERS : state.saved;
      return { success: true, status: "running", in_memory: !state.held };
    })
    .on("/api/folder/suggest-status", () => {
      if (state.look) return { status: "completed", completed: 2, total: 2, in_memory: true, suggestions: state.look };
      if (state.saved) return { status: "completed", completed: 2, total: 2, suggestions: state.saved };
      return { status: "idle" };
    })
    .on("/api/folder/auto-apply", () => state.look || state.saved ? { success: true, written: {}, file_only: 0, with_rows: 1 }
      : { success: false, error: "No suggestions found for this folder" }, {})
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/folder/scan", () => photos());
}

async function open(t, state) {
  const s = server(state);
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/ridge-track/", server: s });
  answerDialogs(ctx, true);   // Apply All's question (dialog.js askYes), OK
  await openFolder(ctx, FOLDER);
  ctx.$ = (id) => ctx.document.getElementById(id);
  ctx.posts = (route) => s.calls.filter((c) => c.method === "POST" && c.url.includes(route));
  ctx.s = s;
  return ctx;
}

const cachedSuggestions = (ctx) => {
  for (let i = 0; i < ctx.window.localStorage.length; i++) {
    const key = ctx.window.localStorage.key(i);
    if (key.startsWith("tagpup_cache_")) return JSON.parse(ctx.window.localStorage.getItem(key)).suggestions || {};
  }
  return null;
};

describe("a folder looked at, then added", () => {
  test("Suggest is enabled at once, and the next start is the run that saves", async (t) => {
    const state = { held: false, look: null, saved: null };
    const ctx = await open(t, state);
    click(ctx.window, ctx.$("btn-suggest-tags"));
    await flush(ctx.window, 12);
    assert.equal(ctx.posts("/api/folder/suggest-start").length, 1);
    assert.ok(!ctx.$("btn-suggest-tags").disabled, "the server decides at start what is left to analyse");

    // Add: the library holds the folder, and what is on the page was only in memory.
    click(ctx.window, ctx.$("btn-add-open-folder"));
    await flush(ctx.window);
    click(ctx.window, ctx.$("btn-add-folder"));
    await flush(ctx.window, 12);
    assert.equal(ctx.posts("/api/folder/add").length, 1);
    assert.ok(!ctx.document.body.classList.contains("just-looking"));
    assert.ok(!ctx.$("btn-suggest-tags").disabled, "Suggest stayed off after the folder was added");

    // Indexing running, then done: the page scans the folder again itself (a real request), and Suggest stays
    // enabled; the page does not claim anything was let go.
    const scans = () => ctx.s.calls.filter((c) => c.method === "GET" && c.url.includes("/api/folder/scan")).length;
    const before = scans();
    // Waited for, not for a set time: the header's line asks what runs every 3 s, and on a busy machine the answer that
    // finds it done comes later than that (#721).
    for (const end = Date.now() + 15000; scans() <= before && Date.now() < end;) await flush(ctx.window, 4);
    await flush(ctx.window, 12);
    assert.ok(scans() > before, "the folder was not scanned again when its indexing finished");
    assert.doesNotMatch(ctx.$("status-text").textContent, /let go/);
    assert.ok(!ctx.$("btn-suggest-tags").disabled);
    click(ctx.window, ctx.$("btn-suggest-tags"));
    await flush(ctx.window, 12);
    const starts = ctx.posts("/api/folder/suggest-start");
    assert.equal(starts.length, 2, "Suggest was not started again");
    assert.ok(state.saved, "the second start was not the run that saves");
    assert.equal(state.look, null);
    // What it found is in the library: nothing left to ask for, and no longer marked as in memory.
    assert.ok(!ctx.$("btn-suggest-tags").disabled, "the server decides at start what is left to analyse");
  });
});

describe("a folder added while its Suggest is going", () => {
  test("the page says the folder was added, not that the analysis was let go after a while", async (t) => {
    const state = { held: false, look: null, saved: null, holdIndex: true };
    const ctx = await open(t, state);
    const polls = { count: 0 };
    ctx.s.first("/api/folder/suggest-status", () => {
      polls.count += 1;
      // The first poll finds the run going with something found; the folder is added; the next finds the look gone
      // (the run ended in a folder the library holds, and dropped what it found).
      return polls.count < 3 ? { status: "running", completed: 1, total: 2, in_memory: true, suggestions: { [A]: OFFERS[A] } }
        : { status: "idle" };
    });
    click(ctx.window, ctx.$("btn-suggest-tags"));
    await flush(ctx.window, 12);
    click(ctx.window, ctx.$("btn-add-open-folder"));
    await flush(ctx.window);
    click(ctx.window, ctx.$("btn-add-folder"));
    await flush(ctx.window, 12);
    // Waited for, not for 3.2 s: the page polls Suggest's status about once a second, and the third poll is the one that finds
    // the look gone; under load it came later (#721).
    for (const end = Date.now() + 20000; polls.count < 3 && Date.now() < end;) await flush(ctx.window, 4);
    await flush(ctx.window, 12);
    assert.match(ctx.$("status-text").textContent, /The folder was added: Suggest again to save its suggestions/);
    assert.doesNotMatch(ctx.$("status-text").textContent, /let go after a while/);
    assert.ok(!ctx.$("btn-suggest-tags").disabled);
  });
});

describe("the server let the analysis go", () => {
  async function lookedAt(t) {
    const state = { held: false, look: null, saved: null };
    const ctx = await open(t, state);
    click(ctx.window, ctx.$("btn-suggest-tags"));
    await flush(ctx.window, 12);
    assert.deepEqual(Object.keys(cachedSuggestions(ctx) || {}), [A, B], "the page did not keep what it was shown");
    return { ctx, state };
  }

  test("Apply All says so, forgets the copy it held, and enables Suggest", async (t) => {
    const { ctx, state } = await lookedAt(t);
    state.look = null;   // idle release
    ctx.document.querySelectorAll(".thumbnail-card .thumbnail-checkbox")[1].click();
    ctx.$("btn-folder-auto-apply").disabled = false;
    click(ctx.window, ctx.$("btn-folder-auto-apply"));
    await flush(ctx.window, 14);
    assert.equal(ctx.posts("/api/folder/auto-apply").length, 1);
    assert.match(ctx.$("status-text").textContent, /The analysis was let go after a while; run Suggest again/);
    assert.deepEqual(cachedSuggestions(ctx), {}, "the copy in this browser's cache stayed");
    assert.ok(!ctx.$("btn-suggest-tags").disabled, "Suggest stayed off");
    assert.ok(ctx.$("btn-folder-auto-apply").disabled);
  });

  test("a status of idle for a folder that showed in-memory suggestions says so too", async (t) => {
    const { ctx, state } = await lookedAt(t);
    state.look = null;
    // Away and back: the folder opens from this browser's cache, and the page asks the status as it opens.
    await openFolder(ctx, `${FOLDER}2`, { settle: 10 });
    await openFolder(ctx, FOLDER, { settle: 14 });
    assert.match(ctx.$("status-text").textContent, /The analysis was let go after a while; run Suggest again/);
    assert.deepEqual(cachedSuggestions(ctx), {});
    assert.ok(!ctx.$("btn-suggest-tags").disabled);
  });
});

describe("a folder the library holds, with a new subfolder copied in", () => {
  // Every other verb is the library's here (Decided 7); Suggest runs in memory, as the server's suggest_how rules, and the
  // membership reply's `suggest_looks` is how the page knows.
  const MOSTLY = { ...HELD, photos: 3, photos_held: 2, photos_not_held: 1, folders_not_held: 1, first_not_held: `${FOLDER}\\Scans`,
    mark: "new_files", suggest_looks: true };

  async function openWith(t, membership) {
    return open(t, { held: false, look: null, saved: null, membership });
  }

  test("the head says Suggest analyses without adding, and Suggest is offered again after its run in memory", async (t) => {
    const ctx = await openWith(t, MOSTLY);
    assert.ok(!ctx.document.body.classList.contains("just-looking"), "the other verbs are the library's");
    assert.match(ctx.$("library-strip-status").textContent, /not in ridge-track\. Suggest analyses the photos without adding them\.$/);
    click(ctx.window, ctx.$("btn-suggest-tags"));
    await flush(ctx.window, 12);
    assert.equal(ctx.posts("/api/folder/suggest-start").length, 1);
    assert.ok(!ctx.$("btn-suggest-tags").disabled, "the server decides at start what is left to analyse");
  });

  test("a year folder above only held folders says nothing of looking", async (t) => {
    const ctx = await openWith(t, { ...HELD, mark: "disk_only", suggest_looks: false });
    assert.equal(ctx.$("library-strip-status").textContent, "");
    assert.ok(!ctx.document.body.classList.contains("just-looking"));
  });

  test("a year folder holding none while the event folder under it is still indexed: looked at, Suggest not said to only look (#4126)", async (t) => {
    // The server's answer: nothing held under it yet, and Suggest saves there (suggest_how agrees).
    const ctx = await openWith(t, { ...NOT_HELD, suggest_looks: false });
    const said = ctx.$("library-strip-status").textContent;
    assert.match(said, /^Not in ridge-track: /);
    assert.doesNotMatch(said, /Suggest analyses/);
  });

  test("a share that could not be checked says nothing of Suggest looking", async (t) => {
    const ctx = await openWith(t, { folder: FOLDER, could_not_check: true, why: "the share is away" });
    assert.equal(ctx.$("library-strip-status").textContent,
      "Could not check what ridge-track holds of this folder: the share is away.");
  });
});
