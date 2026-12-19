/**
 * Owner scenario V65: the gathering page's layout on the TagPup page (docs/plans/gather-redesign.md, owner sweep 1, W1b;
 * DECISIONS 2026-12-19, "THE GATHERING VIEW HAS NO NAVIGATOR"). The Name step (`?view=gathering`) shows no navigator, one
 * "New gathering" heading and no select-all box, and an index the status poll hears ending while it is open asks the
 * library for nothing (no "Could not refresh the view: A gathering source needs a value."); leaving it for a library view
 * brings the navigator and the box back. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const RELAY_DAY = "D:\\Pictures\\2026\\2026-05-02 Relay Day";
const INDEXING = { active: [{ folder: RELAY_DAY, name: "2026-05-02 Relay Day", percent: 40, message: "Indexing r1.jpg" }], queued: [] };
const IDLE = { active: [], queued: [] };

describe("the gathering page's layout", () => {
  test("the Name step: no navigator, one heading, no select-all box, and an index ending asks nothing of it", async (t) => {
    const queue = { now: INDEXING };
    const ctx = await loadViewPage(t, { search: "?view=year&value=2026", queue: () => queue.now,
      indexStatus: () => ({ status: "completed", percent: 100, message: "Folder indexed. 3 photos read, 3 new." }) });
    ctx.server.on("/api/folder/indexed", { success: true, folders: [{ path: "D:\\Pictures\\2026", own_photos: 0 }] })
      .on(/\/api\/gather$/, { success: true, gatherings: [] });
    const el = (id) => ctx.document.getElementById(id);
    const body = ctx.document.body;
    assert.ok(!body.classList.contains("gathering-open"), "a library view keeps its navigator");
    await ctx.popTo("?view=gathering");
    await ctx.settle(100);
    assert.ok(body.classList.contains("gathering-open"), "the Name step has no navigator: the stylesheet hides it under this");
    assert.equal(el("library-strip-source").textContent, "New gathering");
    assert.equal(el("gather-head-name").textContent, "", "the head names a gathering made, not the step");
    assert.equal((el("folder-view-top").textContent.match(/New gathering/g) || []).length, 1, "one heading");
    assert.ok(el("select-all-box").classList.contains("hidden"), "nothing to select on the Name step");
    const tagsRead = () => ctx.server.calls.filter((call) => call.url.includes("/api/tags")).length;
    const before = tagsRead();
    queue.now = IDLE;   // the index the status poll follows ends while the step is open
    assert.ok(await ctx.until(() => tagsRead() > before, 20000), "the page heard the index end");
    await ctx.settle(200);
    assert.ok(!ctx.idsAsked.some((url) => url.includes("kind=gathering")), "the Name step asks for no ids, refreshed or not");
    assert.equal(el("library-strip-status").textContent, "", "no refresh error");
    await ctx.popTo("?view=year&value=2026");
    assert.ok(!body.classList.contains("gathering-open"), "leaving the gathering brings the navigator back");
    assert.ok(!el("select-all-box").classList.contains("hidden"));
  });
});
