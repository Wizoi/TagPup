/**
 * Owner scenario V60: saving and ending a gathering from its head on the TagPup page (docs/plans/gather-redesign.md, V3;
 * DECISIONS 2026-12-18). The head of `?view=gathering&value=3` names the gathering, says how many it brought that are new,
 * kept and rejected, and its dates in its own zone, all as GET /api/gather/one says. Save presses sent fast make one
 * import, sent after the decisions pressed before it, and the head is read again after. Cancel this gathering... asks with
 * the dialog's words: Keep working sends nothing, Cancel gathering sends one cancel, and a gathering cancelled in another
 * tab meanwhile is said so (#5064). Change dates... is filled from the gathering's dates and zone, sends the dates typed in
 * the zone typed, and says how many photos now fall outside and that nothing is deleted (#5065). A library switched
 * mid-gathering is another page: its address carries none of the gathering's view, nothing of library A is sent to
 * library B, and B's head shows B's own gathering, or says A's is not there. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { click, closeAllApps, answer, testClock, pageExports, LEAVE_OPEN } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

/** A gathering as GET /api/gather/one answers it (gatherings._shown): `counts` by status. */
const gathering = (id, counts, extra = {}) => ({
  id, folder: "D:\\Pictures\\2026-06-14 Harbour Day", folder_name: "2026-06-14 Harbour Day", planned: null,
  window_start: "2026-06-13T23:00:00Z", window_end: "2026-06-15T22:59:59Z", zone: "Europe/London", sources: [],
  counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0, ...counts }, created_at: "2026-06-16T09:00:00Z",
  finished_at: null, cancelled_at: null, open: true, contributors: [], added: [], ...extra,
});

async function open(t, { library = "photo_index", id = 3, held, search = `?view=gathering&value=${id}` } = {}) {
  const g = { held, holds: [], imports: 0 };
  const ctx = await loadViewPage(t, {
    library, search,
    onIds: (url) => (!url.includes("kind=gathering") ? { source: {}, total: 1, ids: [11], videos: [], complete: true, of: 1 }
      : g.held ? { source: {}, total: 1, ids: [101], videos: [], complete: true, of: 1, months: [], undated: 0 }
        : answer(404, { success: false, error: "There is no such gathering." })),
    onCards: (asked) => ({ cards: asked.map((each) => cardOf(each, { in_folder: true })) }),
  });
  ctx.server.first("/api/gather/one", () => (g.held ? { success: true, gathering: g.held, fetching: false }
    : answer(404, { success: false, error: "There is no such gathering." })));
  ctx.head = () => ({
    name: ctx.document.getElementById("gather-head-name").textContent,
    counts: ctx.document.getElementById("gather-head-counts").textContent,
    dates: ctx.document.getElementById("gather-head-dates").textContent,
    save: ctx.document.getElementById("btn-gather-save"),
    shown: !ctx.document.getElementById("gather-head").classList.contains("hidden"),
  });
  ctx.statusLine = () => ctx.document.getElementById("status-text").textContent;
  ctx.posts = (route) => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes(route));
  ctx.menu = async (id) => {
    click(ctx.window, ctx.document.getElementById("btn-gather-menu"));
    click(ctx.window, ctx.document.getElementById(id));
    await ctx.settle(60);
  };
  ctx.g = g;
  await ctx.settle(100);
  if (held) await ctx.module("gathering-head.js").readHead();
  await ctx.settle(60);
  return ctx;
}

describe("saving and ending a gathering from its head", () => {
  test("the head says the server's counts and dates; Save pressed fast makes one import, and the head is read again", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 5, approved: 2, rejected: 1, imported: 4 }) });
    const head = ctx.head();
    assert.ok(head.shown);
    assert.equal(head.name, "2026-06-14 Harbour Day");
    assert.equal(head.counts, "8 new \u00b7 2 kept \u00b7 1 rejected \u00b7 4 saved");
    assert.match(head.dates, /Jun 14, 2026 \u2013 Jun 15, 2026/, "the dates in the gathering's own zone");
    assert.equal(head.save.textContent, "Save 2 more", "it has saved into its folder already");
    let release;
    ctx.server.first("/api/gather/import", () => new Promise((resolve) => { release = () => resolve(
      { success: true, changed: 2, imported: { 1: 501, 2: 502 }, not_imported: [], files_written: 2, skipped: [], errors: [], indexing: true }); }));
    for (let n = 0; n < 4; n++) click(ctx.window, head.save);
    await ctx.settle(60);
    assert.equal(ctx.posts("/api/gather/import").length, 1, "one Save however fast the presses");
    assert.ok(ctx.head().save.disabled);
    ctx.g.held = gathering(3, { pending: 5, rejected: 1, imported: 6 });
    release();
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/import")[0].body, { id: 3 });
    assert.match(ctx.statusLine(), /Saved 2\. The folder is being indexed\./);
    assert.equal(ctx.head().save.textContent, "Save 0 more");
    assert.ok(ctx.head().save.disabled, "nothing kept to save");
  });

  test("Cancel asks with the dialog's words; Keep working sends nothing; Cancel gathering sends one; ended elsewhere is said", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 113, approved: 1, rejected: 8, duplicate: 1 }, { folder: null, folder_name: null }) });
    assert.equal(ctx.head().name, "A backfill");
    assert.ok(ctx.head().save.disabled, "a backfill is saved from the suggested folders");
    const asked = [];
    ctx.dialogs.answer = (question) => { asked.push(question); return "keep"; };
    await ctx.menu("btn-gather-cancel");
    assert.equal(asked[0].title, "Cancel this gathering?");
    assert.match(asked[0].text, /The 123 photos not saved yet are let go, the 1 you kept among them\. Nothing reaches your library\./);
    assert.deepEqual(asked[0].choices, [["keep", "Keep working"], ["cancel", "Cancel gathering"]]);
    assert.equal(ctx.posts("/api/gather/cancel").length, 0, "Keep working sends nothing");
    ctx.server.first("/api/gather/cancel", () => {
      ctx.g.held = gathering(3, { pending: 113, approved: 1, rejected: 8, duplicate: 1 }, { folder: null, folder_name: null, open: false, finished_at: "x", cancelled_at: "x" });
      return { success: true, changed: 123, files: 123, bytes: 0, link_closed: 0, uploads: 0, fetching: false };
    });
    ctx.dialogs.answer = () => "cancel";
    await ctx.menu("btn-gather-cancel");
    await ctx.settle(200);
    assert.equal(ctx.posts("/api/gather/cancel").length, 1);
    assert.match(ctx.statusLine(), /Cancelled: 123 held files let go\./);
    assert.match(ctx.head().counts, /Cancelled$/);
    assert.ok(ctx.head().save.hidden && ctx.document.getElementById("btn-gather-menu").hidden, "an ended gathering offers nothing");
  });

  test("a gathering cancelled in another tab: the cancel's refusal is said, and the head shows it ended", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 4, approved: 1 }) });
    ctx.server.first("/api/gather/cancel", () => {
      ctx.g.held = gathering(3, { pending: 4, approved: 1 }, { open: false, finished_at: "x", cancelled_at: "x" });
      return answer(409, { success: false, error: "This gathering was cancelled already.", ended: "cancelled", files: 0, bytes: 0 });
    });
    ctx.dialogs.answer = () => "cancel";
    await ctx.menu("btn-gather-cancel");
    await ctx.settle(200);
    assert.match(ctx.statusLine(), /This gathering was cancelled already, perhaps in another tab\./);
    assert.match(ctx.head().counts, /Cancelled$/);
  });

  test("Change dates: filled from the gathering, sent in the zone typed; narrowing says how many fall outside, nothing deleted", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 9, approved: 2 }) });
    const typed = [];
    ctx.dialogs.answer = (question) => {
      const [from, to] = ctx.document.querySelectorAll(".gather-dates-question input[type=date]");
      const zone = ctx.document.querySelector(".gather-dates-question input[type=text]");
      typed.push([question.title, from.value, to.value, zone.value]);
      to.value = "2026-06-14";
      zone.value = "America/Los_Angeles";
      return "change";
    };
    ctx.server.first("/api/gather/dates", (url, body) => {
      ctx.g.held = gathering(3, { pending: 9, approved: 2 }, { window_end: body.window_end, zone: body.zone });
      return { success: true, changed: 1, gathering: ctx.g.held, inside: 4, outside: 7 };
    });
    await ctx.menu("btn-gather-dates");
    await ctx.settle(200);
    assert.deepEqual(typed, [["Change dates", "2026-06-14", "2026-06-15", "Europe/London"]]);
    assert.deepEqual(ctx.posts("/api/gather/dates").map((call) => call.body), [{ id: 3, zone: "America/Los_Angeles",
      window_start: "2026-06-14T07:00:00Z", window_end: "2026-06-15T06:59:59Z" }]);
    assert.match(ctx.statusLine(), /Dates changed\. 7 of the photos gathered are outside them: .*Nothing is deleted\./);
  });

  test("Finish with kept ones unsaved asks: save them first, or let them go", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 1, approved: 2 }) });
    ctx.server.first("/api/gather/finish", () => answer(409, { success: false, still_approved: 2,
      error: "2 approved ones are not imported yet: import them, or move them back, then finish the gathering." }));
    const asked = [];
    ctx.dialogs.answer = (question) => { asked.push(question); return "back"; };
    await ctx.menu("btn-gather-finish");
    assert.equal(asked[0].text, "2 kept photos are not saved yet: save 2 first, or let them go?");
    assert.deepEqual(asked[0].choices.map(([value]) => value), ["back", "let-go", "save"]);
    assert.equal(ctx.posts("/api/gather/decide").length + ctx.posts("/api/gather/import").length, 0, "Back changes nothing");
  });

  test("switching library mid-gathering: nothing of library A reaches B, and B's head is B's own", async (t) => {
    const a = await open(t, { held: gathering(3, { approved: 2 }) });
    a.server.first("/api/gather/import", () => new Promise(() => {}));   // A's Save still out as the owner switches
    click(a.window, a.head().save);
    await a.settle(60);
    const { libraryAddress } = pageExports(a.window, "web/common/library.js");
    a.window.history.replaceState(null, "", "/photo_index/?view=gathering&value=3&show=kept&aside=near");
    assert.equal(libraryAddress("other"), "/other/", "none of the gathering's view goes with the library");
    assert.ok(a.server.calls.filter((call) => call.url.includes("/api/gather/")).every((call) => call.url.startsWith("/photo_index/")));

    const plain = await open(t, { library: "other", search: "" });
    assert.ok(!plain.head().shown, "B opened with no view: no gathering's head");
    assert.equal(plain.server.calls.filter((call) => call.url.includes("/api/gather/")).length, 0, "nothing of A's gathering asked of B");

    const typedBack = await open(t, { library: "other" });   // A's address typed on B: B has no gathering 3
    await typedBack.module("gathering-head.js").readHead();
    await typedBack.settle(60);
    assert.equal(typedBack.head().counts, "There is no such gathering.");
    assert.ok(typedBack.head().save.hidden && typedBack.document.getElementById("btn-gather-menu").hidden);
    assert.equal(typedBack.server.calls.filter((call) => call.method === "POST" && call.url.includes("/api/gather/")).length, 0);

    const own = await open(t, { library: "other", id: 5, held: gathering(5, { pending: 2, approved: 1 }, { folder_name: "2026-08-02 Fell Walk" }) });
    assert.equal(own.head().name, "2026-08-02 Fell Walk");
    assert.equal(own.head().counts, "3 new \u00b7 1 kept \u00b7 0 rejected");
    assert.ok(own.server.calls.filter((call) => call.url.includes("/api/gather/")).every((call) => call.url.startsWith("/other/")));
  });
});
