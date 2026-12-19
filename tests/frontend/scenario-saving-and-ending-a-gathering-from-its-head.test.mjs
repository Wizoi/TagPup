/**
 * Owner scenario V60: saving and ending a gathering from its head on the TagPup page (docs/plans/gather-redesign.md, V3;
 * DECISIONS 2026-12-18). The head of `?view=gathering&value=3` names the gathering, says how many it brought that are new,
 * kept and rejected, and its dates in its own zone, all as GET /api/gather/one says. Save presses sent fast make one
 * import, sent after the decisions pressed before it, and nothing more is pressed until the head is read again after it.
 * Keep all undecided keeps the undecided the grid shows, none set aside as taken outside the dates. Finish with kept ones
 * unsaved asks; Save N first saves them, then finishes, and a link it did not close is not said closed. Cancel this
 * gathering... asks with the dialog's words, the same count of new photos as the head: Keep working sends nothing, Cancel
 * gathering sends one cancel, and a gathering cancelled in another tab meanwhile is said so (#5064). Change dates... is filled from the gathering's dates and zone, sends the dates typed in
 * the zone typed, and says how many photos now fall outside and that nothing is deleted (#5065). A library switched
 * mid-gathering is another page: its address carries none of the gathering's view, nothing of library A is sent to
 * library B, and B's head shows B's own gathering, or says A's is not there. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { click, closeAllApps, answer, testClock, pageExports, LEAVE_OPEN } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

/** The write replies as the real routes made them (fixtures/gather_replies.json, tests/test_a_gathering_fetched_reviewed_and_imported.py). */
const REPLIES = JSON.parse(fs.readFileSync(path.join(import.meta.dirname, "fixtures", "gather_replies.json"), "utf8"));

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
    let reread;
    ctx.server.first("/api/gather/one", () => new Promise((resolve) => { reread = () => resolve(
      { success: true, gathering: gathering(3, { pending: 5, rejected: 1, imported: 6 }), fetching: false }); }));
    release();
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/import")[0].body, { id: 3 });
    assert.match(ctx.statusLine(), /Saved 2\. The folder is being indexed\./);
    assert.equal(ctx.head().save.textContent, "Saving...", "the head waits for the gathering read again");
    assert.ok(ctx.head().save.disabled && ctx.document.getElementById("btn-gather-menu").disabled);
    click(ctx.window, ctx.head().save);
    await ctx.settle(60);
    assert.equal(ctx.posts("/api/gather/import").length, 1, "no second import of nothing before the head is read again");
    reread();
    await ctx.settle(200);
    assert.equal(ctx.head().save.textContent, "Save 0 more");
    assert.ok(ctx.head().save.disabled, "nothing kept to save");
  });

  test("an import cut off half way: what was saved and what is left kept said, with why it stopped; Save again carries on", async (t) => {
    const ctx = await open(t, { held: gathering(3, { approved: 2 }) });
    ctx.server.first("/api/gather/import", () => {
      ctx.g.held = gathering(3, { approved: 1, imported: 1 });
      return REPLIES.import_cut_off.reply;   // the real route's, its share stopping after the first photo
    });
    click(ctx.window, ctx.head().save);
    await ctx.settle(200);
    assert.equal(ctx.statusLine(), "Saved 1. 1 left kept: Save again carries on where it stopped. "
      + "Its share stopped answering: the import stopped here. The folder is being indexed.");
    assert.equal(ctx.head().counts, "1 new \u00b7 1 kept \u00b7 0 rejected \u00b7 1 saved", "the gathering read again: the one left is still kept");
    assert.equal(ctx.head().save.textContent, "Save 1 more");
    ctx.server.first("/api/gather/import", () => {
      ctx.g.held = gathering(3, { imported: 2 });
      return { ...REPLIES.import_cut_off.reply, changed: 1, imported: { 2: 3 }, not_imported: [], errors: [] };
    });
    click(ctx.window, ctx.head().save);
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/import").map((call) => call.body), [{ id: 3 }, { id: 3 }], "Save again sends the same Save");
    assert.match(ctx.statusLine(), /^Saved 1\. The folder is being indexed\.$/);
  });

  test("Cancel asks with the dialog's words; Keep working sends nothing; Cancel gathering sends one; ended elsewhere is said", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 113, approved: 1, rejected: 8, duplicate: 1 }, { folder: null, folder_name: null }) });
    assert.equal(ctx.head().name, "A backfill");
    assert.equal(ctx.head().save.textContent, "Save 1 to folders", "a backfill is saved into folders from its suggested folders");
    const asked = [];
    ctx.dialogs.answer = (question) => { asked.push(question); return "keep"; };
    await ctx.menu("btn-gather-cancel");
    assert.equal(asked[0].title, "Cancel this gathering?");
    assert.equal(ctx.head().counts, "122 new \u00b7 1 kept \u00b7 8 rejected");
    assert.match(asked[0].text, /The 122 new photos not saved yet are let go, the 1 you kept among them\. Nothing reaches your library\./,
      "the head's count of new photos");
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

  test("Keep all undecided keeps the undecided the grid shows: none set aside as taken outside the dates", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 3, approved: 1 }) });
    // The server holds three undecided, one taken outside the dates: the grid with no Set aside shows two.
    ctx.server.first("/api/gather/candidates", { success: true, total: 3, candidates: [
      { id: 101, status: "pending", out_of_window: 0 }, { id: 102, status: "pending", out_of_window: 0 },
      { id: 103, status: "pending", out_of_window: 1 }] });
    ctx.server.first((url) => url.includes("/api/library/ids") && url.includes("show=undecided"),
      { source: {}, total: 2, ids: [-102, -101], videos: [], complete: true, of: 2, months: [], undated: 0 });
    ctx.server.first("/api/gather/decide", (url, body) => ({ success: true, changed: body.candidates.length, unchanged: [] }));
    assert.equal(ctx.document.getElementById("btn-gather-keep-all").textContent, "Keep all undecided");
    await ctx.menu("btn-gather-keep-all");
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/decide").map((call) => call.body), [{ id: 3, candidates: [102, 101], status: "approved" }],
      "the one outside the dates is not kept: the owner never saw it");
  });

  test("Keep all undecided waits for a reject still out: the one just rejected is not kept", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 2 }) });
    let sent;
    ctx.server.first("/api/gather/decide", (url, body) => (body.status === "rejected"
      ? new Promise((resolve) => { sent = () => resolve({ success: true, changed: 1, unchanged: [] }); })
      : { success: true, changed: body.candidates.length, unchanged: [] }));
    // The ids the grid shows undecided: the server's, as it holds them once the reject has landed.
    ctx.server.first((url) => url.includes("/api/library/ids") && url.includes("show=undecided"),
      () => ({ source: {}, total: 1, ids: [-102], videos: [], complete: true, of: 1, months: [], undated: 0 }));
    ctx.module("gathering-decide.js").decideByMark({ candidate: 101, status: "approved" });   // a mark pressed: approved steps to rejected
    await ctx.settle(20);
    await ctx.menu("btn-gather-keep-all");
    await ctx.settle(60);
    assert.deepEqual(ctx.server.calls.filter((call) => call.url.includes("/api/library/ids") && call.url.includes("show=undecided")), [],
      "the ids are not asked while the reject is out");
    sent();
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/decide").map((call) => call.body),
      [{ id: 3, candidates: [101], status: "rejected" }, { id: 3, candidates: [102], status: "approved" }],
      "the rejected one is not kept");
  });

  test("Finish's Save first saves, then finishes; nothing else is pressed while it saves; no link said closed that was not", async (t) => {
    const ctx = await open(t, { held: gathering(3, { pending: 1, approved: 2 }) });
    let finishes = 0;
    ctx.server.first("/api/gather/finish", () => (++finishes === 1 ? answer(409, { success: false, still_approved: 2,
      error: "2 approved ones are not imported yet: import them, or move them back, then finish the gathering." })
      : { success: true, changed: 1, files: 1, bytes: 0, link_closed: 0, uploads: 0, fetching: false }));
    let release;
    ctx.server.first("/api/gather/import", () => new Promise((resolve) => { release = () => resolve(
      { success: true, changed: 2, imported: { 1: 501, 2: 502 }, not_imported: [], files_written: 2, skipped: [], errors: [], indexing: false }); }));
    ctx.dialogs.answer = () => "save";
    await ctx.menu("btn-gather-finish");
    assert.equal(ctx.posts("/api/gather/import").length, 1);
    assert.equal(ctx.head().save.textContent, "Saving...");
    assert.ok(ctx.head().save.disabled && ctx.document.getElementById("btn-gather-menu").disabled, "nothing else while the Save is out");
    ctx.g.held = gathering(3, { pending: 1, imported: 2 });
    release();
    await ctx.settle(300);
    assert.equal(ctx.posts("/api/gather/finish").length, 2, "Finish asked again once the kept ones are saved");
    assert.equal(ctx.statusLine(), "Finished: nothing more is saved into it.", "no guest link was closed");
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
