/**
 * Owner scenario: the server moves onto a new version while a photo write
 * is in flight (docs/ARCHITECTURE.md phase 8; web/common/api.js's fetchThroughAnUpdate,
 * covered alone in server-update.test.mjs). Here the write is a real entry in the
 * page's write queue (web/tagpup/write-queue.js), a pill taken off the open photo (edits.js removePhotoTags): the queued
 * write must still complete,
 * the queue's indicator must say so, and the queue must not be left stuck for what is
 * clicked next.
 *
 * Against the real server (tests/test_pages_against_the_real_server.py runs it): a library view is opened while the new
 * version migrates its library. tagpup/web/libraries.py answers 503 X-TagPup-Updating at once, the page waits it out
 * (web/common/api.js), and the view shows the library's photos with no error (#1225; the page half alone, from a fake,
 * is library-view.test.mjs).
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import {
  loadApp, FakeServer, photoRecord, flush, click, openFolder, closeAllApps, pageExports, realLibrary, until, REAL, TAGS, tagFiles,
} from "./harness.mjs";

const OFFERED = ["Cross Country", "Harbourside"];

const PHOTOS = [
  photoRecord({ filename: "a.jpg", tags: OFFERED.slice(), people: [] }),
  photoRecord({ filename: "b.jpg", tags: [], people: [] }),
];

/** The folder open on a.jpg, which holds both tags as pills. */
async function loadOpen(t) {
  const server = new FakeServer()
    .on("/api/tags", OFFERED)
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", () => PHOTOS.map((p) => ({ ...p, tags: p.tags.slice(), people: [] })))
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on(TAGS, tagFiles(PHOTOS))
    .on("/api/folder/suggest-status", { status: "idle" });
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/", server });
  await openFolder(ctx, "D:/Library/2020");
  click(ctx.window, ctx.document.querySelector(`li[data-path="${PHOTOS[0].path.replace(/\\/g, "\\\\")}"]`));
  await flush(ctx.window, 8);
  return ctx;
}

const pill = (ctx, name) => [...ctx.document.querySelectorAll("#detail-tags .tag-pill")].find((p) => p.textContent === name);
const box = (ctx) => ctx.document.getElementById("write-queue");
const said = (ctx) => box(ctx).querySelector(".write-queue-status").textContent;
const bulkWrites = (ctx) => ctx.bulkTagsCalls;

/**
 * Make `photos/write` answer, in order: 503 while the server drains, nothing while it
 * restarts, then the page's FakeServer's real reply (tagFiles) -- exactly what fetchThroughAnUpdate
 * retries through (server-update.test.mjs) -- while every other route still answers through the
 * page's FakeServer. `ctx.bulkTagsCalls` counts every attempt, scripted or not.
 */
function throughAnUpdate(ctx) {
  const scripted = [
    () => ({
      ok: false,
      status: 503,
      headers: { get: (name) => ({ "X-TagPup-Updating": "1", "Retry-After": "0" }[name] ?? null) },
      json: () => Promise.resolve({ success: false, updating: true, error: "TagPup is updating." }),
    }),
    () => Promise.reject(new TypeError("Failed to fetch")),
  ];
  ctx.bulkTagsCalls = [];
  const serverFetch = ctx.window.fetch;
  ctx.window.fetch = (input, init) => {
    const url = typeof input === "string" ? input : String(input && input.url);
    if (url.includes("photos/write")) {
      ctx.bulkTagsCalls.push(url);
      if (scripted.length) return Promise.resolve(scripted.shift()());
    }
    return serverFetch(input, init);
  };
}

afterEach(() => closeAllApps());

describe("a library view opened while its library is migrated, against the server", { skip: !REAL }, () => {
  test("the page waits the migration out and shows the library's photos, no error", async (t) => {
    // The seed holds a.jpg, b.jpg and c.jpg, and the server migrates the library as the page opens on it.
    const real = await realLibrary("migrating");
    const ctx = await loadApp("tagpup", { server: real.server, url: real.url + "?view=all", t });
    const { state } = pageExports(ctx.window, "web/tagpup/state.js");
    const grid = ctx.document.getElementById("thumbnails-grid");
    const shown = () => [...grid.querySelectorAll(".thumbnail-card:not(.placeholder)")]
      .map((card) => (card.getAttribute("data-path") || "").split(/[\\/]/).pop()).filter(Boolean).sort();
    const held = ["a.jpg", "b.jpg", "c.jpg"];
    await until(ctx, () => state.library && state.library.complete && held.every((name) => shown().includes(name)),
      () => "the view's photos, shown " + JSON.stringify(shown()), 60);
    assert.ok(ctx.server.urls().some((u) => u.includes("/api/library/ids")), "the view never asked for its photos");
    assert.doesNotMatch(grid.textContent, /updating|could not|error/i);
  });
});

describe("a write queued just as the server updates", () => {
  test("completes, the queue says so, and the next write is unaffected", async (t) => {
    const ctx = await loadOpen(t);
    throughAnUpdate(ctx);

    click(ctx.window, pill(ctx, "Cross Country"));
    await flush(ctx.window, 4);
    assert.equal(said(ctx), "Saving 1 of 1...", "the queue does not show the write as under way");

    // fetchThroughAnUpdate waits RESTART_RETRY_MS (1s) between the drain and the
    // restart answering; give it real time to run out, not fake ticks.
    for (let i = 0; i < 40 && said(ctx) !== "All changes saved"; i++) {
      await new Promise((resolve) => setTimeout(resolve, 50));
      await flush(ctx.window, 2);
    }

    assert.equal(said(ctx), "All changes saved", "the queue never showed the write as done");
    assert.equal(bulkWrites(ctx).length, 3, "the write did not retry through the 503 and the restart");
    assert.ok(!box(ctx).classList.contains("write-queue-failed"), "the write that outlasted the update is marked failed");

    // What is clicked next is not stuck behind the update: one request, no retry needed.
    click(ctx.window, pill(ctx, "Harbourside"));
    await flush(ctx.window, 8);
    assert.equal(bulkWrites(ctx).length, 4);
    assert.equal(said(ctx), "All changes saved");
  });
});
