/**
 * Owner scenario V71: finishing a gathering at its step 4 on the TagPup page (docs/plans/gather-redesign.md, Y10; DECISIONS
 * 2026-12-19, "A GATHERING ENDS AT ITS STEP 4, FINISH, WITH ONE BUTTON"). The strip reads Name, Select, Approve, Finish, and
 * the head's menu has no Finish. Finish pressed shows what was saved (the grid its Saved), the kept ones not saved, the
 * undecided let go with a way back to Approve, and the open guest link's uploads, every count GET /api/gather/one's. Save 2
 * and finish pressed fast sends one finish; finished, the step shows done and read-only. A finish whose Save the share cut
 * short (the real route's reply) leaves it open, the count read again and the button still there, why said. Nothing kept
 * is a plain Finish. Back to Approve gives back the Show held before step 4; a step's grid replaces the address, and the
 * browser's Back from step 4 shows Approve, never step 4 over every one. A finished gathering opened by its address offers no
 * press. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { click, closeAllApps, answer, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

/** The write replies as the real routes made them (tests/test_a_gathering_fetched_reviewed_and_imported.py). */
const REPLIES = JSON.parse(fs.readFileSync(path.join(import.meta.dirname, "fixtures", "gather_replies.json"), "utf8"));

const gathering = (counts, extra = {}) => ({
  id: 3, folder: "D:\\Pictures\\2026-06-14 Harbour Day", folder_name: "2026-06-14 Harbour Day", planned: null,
  window_start: "2026-06-13T23:00:00Z", window_end: "2026-06-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0, ...counts }, created_at: "2026-06-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added: [], guest_link: null, ...extra,
});

async function open(t, held) {
  const g = { held };
  const ctx = await loadViewPage(t, {
    library: "photo_index", search: "?view=gathering&value=3",
    onIds: () => ({ source: {}, total: 1, ids: [101], videos: [], complete: true, of: 1, months: [], undated: 0 }),
    onCards: (asked) => ({ cards: asked.map((each) => cardOf(each, { in_folder: true })) }),
  });
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: g.held, fetching: false }));
  ctx.g = g;
  ctx.el = (id) => ctx.document.getElementById(id);
  ctx.step4 = () => ctx.el("gather-finish");
  ctx.button = () => ctx.document.getElementById("btn-gather-finish-now");
  ctx.finishes = () => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes("/api/gather/finish"));
  ctx.statusLine = () => ctx.el("status-text").textContent;
  ctx.press = async (id) => {
    click(ctx.window, ctx.el(id));
    await ctx.settle(200);
  };
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(60);
  return ctx;
}

describe("finishing a gathering at its step 4", () => {
  test("step 4 says the server's counts; Save 2 and finish pressed fast sends one finish, then shows it done", async (t) => {
    const ctx = await open(t, gathering({ imported: 4, approved: 2, pending: 1 }, { guest_link: { files: 3 } }));
    assert.deepEqual([...ctx.el("gather-steps").querySelectorAll("button")].map((b) => b.textContent.slice(1)), ["Name", "Select", "Approve", "Finish"]);
    assert.equal(ctx.el("btn-gather-finish"), null, "Finish is no longer in the head's menu");
    assert.ok(ctx.step4().classList.contains("hidden"), "never jumped to");
    await ctx.press("btn-gather-step-finish");
    const text = ctx.step4().textContent;
    assert.match(text, /4 saved to \u201c2026-06-14 Harbour Day\u201d/);
    assert.match(text, /2 kept, not saved yet\./);
    assert.match(text, /1 undecided will be let go\./);
    assert.match(text, /Finishing closes the guest link \(3 uploads so far\)\./);
    assert.ok(ctx.server.calls.some((call) => call.url.includes("/api/library/ids") && call.url.includes("show=saved")), "the grid shows the saved ones");
    assert.equal(ctx.button().textContent, "Save 2 and finish");
    let release;
    ctx.server.first("/api/gather/finish", () => new Promise((resolve) => { release = () => resolve(
      { ...REPLIES.finish.reply, saved: 2, indexing: true, link_closed: 1 }); }));
    for (let n = 0; n < 4; n++) click(ctx.window, ctx.button());
    await ctx.settle(60);
    assert.equal(ctx.finishes().length, 1, "one finish however fast the presses");
    assert.ok(ctx.button().disabled && ctx.el("btn-gather-save").disabled, "nothing else pressed while it is out");
    ctx.g.held = gathering({ imported: 6, pending: 1 }, { open: false, finished_at: "2026-06-20T10:00:00Z" });
    release();
    await ctx.settle(300);
    assert.deepEqual(ctx.finishes()[0].body, { id: 3 });
    assert.equal(ctx.statusLine(), "Saved 2 to “2026-06-14 Harbour Day”. Finished: nothing more is saved into it. Its guest link is closed. The folder is being indexed.");
    const where = new URLSearchParams(ctx.window.location.search);
    assert.deepEqual([where.get("view"), where.get("value")], ["folder", "D:\\Pictures\\2026-06-14 Harbour Day"], "Finish goes to its folder's view");
    assert.equal(ctx.button(), null, "finished: no press");
  });

  test("a finish that saved nothing into a planned new folder opens no folder and says it was not made", async (t) => {
    const ctx = await open(t, gathering({ pending: 2 }, { folder: null, planned: "D:\\Pictures\\2026-06-14 Harbour Day" }));
    await ctx.press("btn-gather-step-finish");
    ctx.server.first("/api/gather/finish", () => {
      ctx.g.held = gathering({ pending: 2 }, { folder: null, planned: "D:\\Pictures\\2026-06-14 Harbour Day", open: false, finished_at: "2026-06-20T10:00:00Z" });
      return { ...REPLIES.finish.reply, saved: 0, indexing: false };
    });
    click(ctx.window, ctx.button());
    await ctx.settle(300);
    assert.equal(new URLSearchParams(ctx.window.location.search).get("view"), "gathering", "stays on the gathering");
    assert.match(ctx.statusLine(), /^Finished: .* No photo was saved, so the folder “2026-06-14 Harbour Day” was not made\.$/);
  });

  test("a Save cut short: not finished, the count read again, why said, and the button stays", async (t) => {
    const ctx = await open(t, gathering({ approved: 2 }));
    await ctx.press("btn-gather-step-finish");
    ctx.server.first("/api/gather/finish", () => {
      ctx.g.held = gathering({ approved: 1, imported: 1 });
      return answer(REPLIES.finish_not_saved.status, { ...REPLIES.finish_not_saved.reply, saved: 1,
        error: "Saved 1. 1 kept are not saved yet, so the gathering is not finished: Its share stopped answering: the import stopped here." });
    });
    click(ctx.window, ctx.button());
    await ctx.settle(300);
    const text = ctx.step4().textContent;
    assert.match(text, /1 saved to/);
    assert.match(text, /1 kept, not saved yet\./);
    assert.match(text, /Its share stopped answering/);
    assert.equal(ctx.button().textContent, "Save 1 and finish");
    assert.ok(!ctx.button().disabled);
    assert.ok(!ctx.el("btn-gather-step-finish").classList.contains("gather-step-done"), "not finished");
  });

  test("refused for a guest's file being taken in: the closed link and the removed uploads are said too", async (t) => {
    const ctx = await open(t, gathering({ pending: 1 }, { guest_link: { files: 1 } }));
    await ctx.press("btn-gather-step-finish");
    ctx.server.first("/api/gather/finish", () => {
      ctx.g.held = gathering({ pending: 1 });
      return answer(REPLIES.finish_taking_in.status, { ...REPLIES.finish_taking_in.reply, link_closed: 1, uploads: 2 });
    });
    click(ctx.window, ctx.button());
    await ctx.settle(300);
    assert.equal(ctx.step4().querySelector(".gather-problem").textContent, "1 file a guest sent is being taken in: look at it in "
      + "the review, then Finish. Its guest link is closed. 2 uploads still being sent were removed.");
  });

  test("nothing kept: a plain Finish; Back to Approve shows the grid's every one again", async (t) => {
    const ctx = await open(t, gathering({ imported: 3, pending: 2 }));
    await ctx.press("btn-gather-step-finish");
    assert.equal(ctx.button().textContent, "Finish");
    assert.ok(ctx.el("btn-gather-step-approve").classList.contains("gather-step-done"), "saved, and none kept waits");
    click(ctx.window, ctx.step4().querySelector("button"));
    await ctx.settle(200);
    assert.ok(ctx.step4().classList.contains("hidden"));
    assert.equal(ctx.el("btn-gather-step-approve").getAttribute("aria-current"), "true");
  });

  test("Back to Approve gives back the Show held before step 4; Back in the browser leaves step 4 too", async (t) => {
    const ctx = await open(t, gathering({ imported: 3, approved: 1, pending: 2 }));
    click(ctx.window, ctx.document.querySelector('#gather-showing-menu [data-show="kept"]'));
    await ctx.settle(200);
    assert.match(ctx.window.location.search, /show=kept/);
    const places = ctx.window.history.length;
    await ctx.press("btn-gather-step-finish");
    assert.match(ctx.window.location.search, /show=saved/);
    assert.equal(ctx.window.history.length, places, "a step's grid replaces the address: no place for Back");
    click(ctx.window, ctx.step4().querySelector("button"));
    await ctx.settle(200);
    assert.match(ctx.window.location.search, /show=kept/, "the Show held before step 4, not every one");
    assert.equal(ctx.window.history.length, places);
    assert.equal(ctx.el("btn-gather-step-approve").getAttribute("aria-current"), "true");
    await ctx.press("btn-gather-step-finish");
    ctx.window.history.back();
    await ctx.settle(300);
    assert.doesNotMatch(ctx.window.location.search, /show=/, "Back returns to the place before Showing Kept");
    assert.ok(ctx.step4().classList.contains("hidden"), "step 4 is not drawn over the grid of every one");
    assert.equal(ctx.el("btn-gather-step-approve").getAttribute("aria-current"), "true");
  });

  test("a finished gathering opened by its address is read-only", async (t) => {
    const ctx = await open(t, gathering({ imported: 5, pending: 2 }, { open: false, finished_at: "2026-06-20T10:00:00Z" }));
    assert.ok(!ctx.el("gather-steps").hidden);
    assert.ok(ctx.el("btn-gather-step-select").disabled && ctx.el("btn-gather-step-approve").disabled);
    assert.ok(ctx.el("btn-gather-save").hidden && ctx.el("btn-gather-menu").hidden);
    await ctx.press("btn-gather-step-finish");
    assert.match(ctx.step4().textContent, /5 saved/);
    assert.equal(ctx.button(), null);
    assert.equal(ctx.finishes().length, 0);
  });
});
