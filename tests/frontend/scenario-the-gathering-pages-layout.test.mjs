/**
 * Owner scenario V65: the gathering page's layout on the TagPup page (docs/plans/gather-redesign.md, owner sweep 1, W1b;
 * DECISIONS 2026-12-19, "THE GATHERING VIEW HAS NO NAVIGATOR"). The Name step (`?view=gathering`) shows no navigator, one
 * "New gathering" heading and no select-all box, and an index the status poll hears ending while it is open asks the
 * library for nothing (no "Could not refresh the view: A gathering source needs a value."); leaving it for a library view
 * brings the navigator and the box back. From anchors To, on the Name step and in Change dates: To's earliest day is From's,
 * and To takes From's day when it has none or an earlier one, so its picker opens at From's month. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { click, closeAllApps, testClock } from "./harness.mjs";
import { cardOf, loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const RELAY_DAY = "D:\\Pictures\\2026\\2026-05-02 Relay Day";
const INDEXING = { active: [{ folder: RELAY_DAY, name: "2026-05-02 Relay Day", percent: 40, message: "Indexing r1.jpg" }], queued: [] };
const IDLE = { active: [], queued: [] };

/** Gathering `id` as GET /api/gather/one answers it. */
const gathering = (id, counts = {}, extra = {}) => ({
  id, folder: "D:\\Pictures\\2026-06-14 Harbour Day", folder_name: "2026-06-14 Harbour Day", planned: null,
  window_start: "2026-06-13T23:00:00Z", window_end: "2026-06-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0, ...counts }, created_at: "2026-06-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added: [], ...extra,
});

/** The TagPup page on gathering 3, `held` what its head reads; `ids(url)` what its view's ids answer. */
async function openGathering(t, { held, ids, search = "?view=gathering&value=3" }) {
  const ctx = await loadViewPage(t, { search, onIds: (url) => ids(url), onCards: (asked) => ({ cards: asked.map((each) => cardOf(each)) }) });
  ctx.g = { held };
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: ctx.g.held, fetching: false }))
    .first(/\/api\/drop$/, { success: true, links: [] })
    .first("/api/connected", { success: true, accounts: [], said: null, can_return: true, no_address: "" });
  ctx.el = (id) => ctx.document.getElementById(id);
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  return ctx;
}

/** `input` given `value` as typed. */
const typeInto = (ctx, input, value) => {
  input.value = value;
  input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
};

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

  test("From anchors To on the Name step and in Change dates", async (t) => {
    const ctx = await loadViewPage(t, { search: "" });
    ctx.server.on("/api/folder/indexed", { success: true, folders: [] }).on(/\/api\/gather$/, { success: true, gatherings: [] });
    await ctx.popTo("?view=gathering");
    await ctx.settle(100);
    const day = (label) => ctx.document.querySelector(`#gather-name [aria-label="${label}"]`);
    typeInto(ctx, day("From"), "2026-12-13");
    assert.equal(day("To").min, "2026-12-13", "no day before From's");
    assert.equal(day("To").value, "2026-12-13", "an empty To takes From's day: its picker opens at From's month");
    typeInto(ctx, day("To"), "2026-12-20");
    typeInto(ctx, day("From"), "2026-12-15");
    assert.equal(day("To").value, "2026-12-20", "a later To stays");
    typeInto(ctx, day("From"), "2026-12-24");
    assert.equal(day("To").value, "2026-12-24", "an earlier To follows From");

    const head = await openGathering(t, { held: gathering(3, { pending: 2 }),
      ids: () => ({ source: {}, total: 0, ids: [], videos: [], complete: true, of: 0, months: [], undated: 0 }) });
    const seen = [];
    head.dialogs.answer = () => {
      const [from, to] = head.document.querySelectorAll(".gather-dates-question input[type=date]");
      seen.push([from.value, to.value, to.min]);
      typeInto(head, from, "2026-06-18");
      seen.push([from.value, to.value, to.min]);
      return "back";
    };
    click(head.window, head.el("btn-gather-menu"));
    click(head.window, head.el("btn-gather-dates"));
    await head.settle(60);
    assert.deepEqual(seen, [["2026-06-14", "2026-06-15", "2026-06-14"], ["2026-06-18", "2026-06-18", "2026-06-18"]],
      "Change dates' To is anchored to its From the same way");
  });
});
