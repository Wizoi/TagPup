/**
 * Owner scenario V62: comparing a gathering's near matches and giving its candidates a title and caption, in TagPup's own
 * grid (docs/plans/gather-redesign.md, V3). The Near matches chip opens the compare overlay of the gathering's stacks, a
 * pair at a time, the larger first: rapid K, X, B and arrow presses are sent in the order pressed, the last winning and none
 * lost; a frame saved in another tab meanwhile is named as not moved and shown settled, its press sending nothing; no pair
 * is said; Esc and Done give the grid back; a library switched mid-overlay is another page, nothing of A sent to B; K leaves a
 * library duplicate of the pair alone (the one rule of Keep this one); a Near match mark whose stack is settled says so and
 * opens no other pair. The pencil on a card the server says may be described opens its title and caption in a row under the
 * grid: Save sends POST /api/gather/describe with the title and caption alone, so tags given in the workbench meanwhile
 * stay, and says what the server did; the same pencil again keeps what was typed; Close lets an unsaved edit go; the tab
 * closed with the row typed in is asked; a caption with no title is refused on the page (caption-box.js's rules); a save
 * the server refuses, or that fails, is said and its text kept. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { click, closeAllApps, answer, testClock } from "./harness.mjs";
import { loadViewPage, cardOf, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

const SENDERS = ["Wren Halloway", "Rowan Ashdown", "Hazel Gantry"];

/** A gathering as the gather file holds it: each candidate's status, title, caption and tags, and its stack. */
function gathering(candidates = 6) {
  const held = new Map();
  for (let n = 1; n <= candidates; n++) {
    held.set(n, { status: n === 3 ? "rejected" : "pending", title: "", caption: "", tags: n === 1 ? ["Events/Harbour Day"] : [], stack: null, copying: false });
  }
  return { held, described: [], decided: [], hold: false, waiting: [] };
}

/** The card the server answers for a candidate (services.library_view.gathering_cards; `describable` its one rule, held
 * to the server by tests/test_reopening_a_gathering_whose_folder_is_live.py). */
const candidateCard = (g, n) => {
  const c = g.held.get(n);
  return {
    id: -n, candidate: n, name: `PXL_${n}.jpg`, path: "", taken: `2026:06:14 10:00:${String(n * 2).padStart(2, "0")}`,
    thumb: `/api/gather/picture?candidate=${n}&view=thumb`, media: "photo", title: c.title, caption: c.caption,
    describable: ["pending", "approved"].includes(c.status) && !c.copying, status: c.status, source: n % 2 ? "google_picker" : "drop", contributor: SENDERS[n % 3], size: 1000000 * (7 - n),
    width: 4032, height: 3024, stack: c.stack, out_of_window: false, duplicate_of_photo_id: c.status === "duplicate" ? 11 : null, late: false, in_folder: false,
  };
};

async function open(t, g, { library = "photo_index" } = {}) {
  const ctx = await loadViewPage(t, {
    library, search: "?view=gathering&value=3",
    onIds: (url) => {
      if (!url.includes("kind=gathering")) return { source: {}, total: 1, ids: [11], videos: [], complete: true, of: 1 };
      const near = url.includes("aside=near");
      // an imported candidate is listed as the library photo it became (library_view.gathering_ids)
      const ids = [...g.held.keys()].filter((n) => g.held.get(n).status !== "imported" && (!near || g.held.get(n).stack !== null)).map((n) => -n);
      return { source: {}, total: ids.length, ids, videos: [], complete: true, of: ids.length, months: [], undated: 0 };
    },
    onCards: (asked) => ({ cards: asked.map((id) => (id < 0 && g.held.has(-id) ? candidateCard(g, -id) : id > 0 ? cardOf(id) : null)).filter(Boolean) }),
  });
  ctx.server.first("/api/gather/describe", (url, body) => {
    g.described.push(body);
    if (g.describeReply) return g.describeReply;
    for (const field of ["tags", "title", "caption"]) if (field in body) g.held.get(body.candidate)[field] = body[field];   // one left out is left
    return { success: true, changed: 1, skipped: [] };
  });
  ctx.server.first("/api/gather/decide", (url, body) => {
    const reply = () => {
      g.decided.push(body);
      const moved = body.candidates.filter((n) => g.held.has(n) && !["imported", body.status].includes(g.held.get(n).status));
      moved.forEach((n) => { g.held.get(n).status = body.status; });
      return { success: true, changed: moved.length, unchanged: body.candidates.filter((n) => !moved.includes(n)) };
    };
    return g.hold ? new Promise((resolve) => g.waiting.push(() => resolve(reply()))) : reply();
  });
  ctx.server.first("/api/gather/one", () => answer(404, { success: false, error: "There is no such gathering." }));
  ctx.candidate = (n) => ctx.document.querySelector(`#thumbnails-grid [data-candidate="${n}"]`);
  ctx.pencil = (n) => ctx.candidate(n).querySelector(".gather-describe-pencil");
  ctx.row = () => ctx.document.querySelector(".gather-describe-row");
  ctx.title = () => ctx.row().querySelector(".gather-describe-title");
  ctx.caption = () => ctx.row().querySelector(".gather-describe-caption");
  ctx.button = (word) => [...ctx.row().querySelectorAll("button")].find((each) => each.textContent === word);
  ctx.type = (input, text) => { input.value = text; input.dispatchEvent(new ctx.window.Event("input", { bubbles: true })); };
  ctx.statusLine = () => ctx.document.getElementById("status-text").textContent;
  ctx.overlay = () => ctx.document.querySelector(".gather-compare");
  ctx.frames = () => [...ctx.overlay().querySelectorAll(".gather-compare-one")];
  ctx.press = async (key) => { ctx.key(ctx.overlay(), key); await ctx.settle(10); };
  ctx.answerAll = async () => { while (g.waiting.length) { g.waiting.shift()(); await ctx.settle(60); } await ctx.settle(200); };
  await ctx.settle(100);
  return ctx;
}

/** Candidates 1 and 2 a pair (1 the larger), 4, 5 and 6 a stack of three. */
function stacks(g) {
  [[1, 1], [2, 1], [4, 4], [5, 4], [6, 4]].forEach(([n, stack]) => { g.held.get(n).stack = stack; });
  return g;
}

describe("comparing and describing a gathering's candidates", () => {
  test("near pairs worked through with rapid keys: the last press wins, none lost; a frame saved elsewhere is shown settled", async (t) => {
    const g = stacks(gathering());
    const ctx = await open(t, g);
    assert.ok(ctx.candidate(2).querySelector(".gather-near-mark") && !ctx.candidate(3).querySelector(".gather-near-mark"));
    click(ctx.window, ctx.document.getElementById("btn-gather-showing"));
    click(ctx.window, ctx.document.querySelector('#gather-showing-menu [data-aside="near"]'));
    await ctx.settle(200);
    assert.ok(ctx.overlay().classList.contains("active"));
    assert.equal(ctx.overlay().querySelector("h2").textContent, "Near match 1 of 2");
    assert.equal(ctx.overlay().querySelector(".gather-compare-apart").textContent, "Taken 2 seconds apart and look alike: keep one, or both.");
    assert.deepEqual(ctx.frames().map((f) => f.querySelector(".gather-compare-name").textContent), ["PXL_1.jpg", "PXL_2.jpg"], "the larger first");
    assert.ok(ctx.frames()[0].querySelector(".gather-compare-suggested"));
    assert.deepEqual([...ctx.frames()[0].querySelectorAll(".gather-compare-field span:first-child")].map((s) => s.textContent),
      ["Taken", "Size", "From"], "only the fields that differ: both are photos");
    g.hold = true;
    await ctx.press("k");                  // keep 1, the other rejected
    await ctx.press("ArrowRight");
    await ctx.press("k");                  // no: keep 2
    await ctx.press("x");                  // and reject it after all
    assert.ok(ctx.frames()[1].querySelector(".decision-mark").classList.contains("saving"), "the press shown at once, saving");
    await ctx.answerAll();
    assert.deepEqual(g.decided.map((b) => [b.candidates, b.status]),
      [[[1], "approved"], [[2], "rejected"], [[2], "approved"], [[1], "rejected"], [[2], "rejected"]], "every press, in order");
    assert.deepEqual([g.held.get(1).status, g.held.get(2).status], ["rejected", "rejected"], "the last press on each wins");
    assert.ok(g.decided.every((b) => b.id === 3));

    click(ctx.window, ctx.overlay().querySelector(".gather-compare-foot .btn-accent"));
    await ctx.settle(20);
    assert.equal(ctx.overlay().querySelector("h2").textContent, "Near match 2 of 2");
    assert.equal(ctx.frames().length, 3);
    g.held.get(5).status = "imported";      // saved in another tab meanwhile
    g.hold = false;
    await ctx.press("k");
    await ctx.settle(300);
    assert.deepEqual(g.decided.slice(5).map((b) => [b.candidates, b.status]), [[[4], "approved"], [[5, 6], "rejected"]]);
    assert.match(ctx.statusLine(), /Not moved: PXL_5\.jpg/);
    assert.equal(ctx.frames()[1].querySelector(".gather-compare-status").textContent, "Imported", "read again as the server holds it");
    await ctx.press("ArrowRight");
    await ctx.press("x");
    await ctx.settle(100);
    assert.equal(g.decided.length, 7, "a saved frame's press sends nothing");
    assert.equal(ctx.statusLine(), "This one is saved already: it keeps its place.");
    click(ctx.window, ctx.overlay().querySelector(".gather-compare-foot .btn-accent"));
    await ctx.settle(20);
    assert.ok(!ctx.overlay().classList.contains("active"), "Done gives the grid back");
    assert.equal(ctx.statusLine(), "That was the last near match.");
    assert.ok(ctx.candidate(4).querySelector(".decision-mark").classList.contains("decision-approved"), "the grid follows");
  });

  test("no pair is said; a library switched mid-overlay: nothing of A lands on B", async (t) => {
    const plain = await open(t, gathering());
    click(plain.window, plain.document.getElementById("btn-gather-showing"));
    click(plain.window, plain.document.querySelector('#gather-showing-menu [data-aside="near"]'));
    await plain.settle(200);
    assert.equal(plain.statusLine(), "No near matches to check in this gathering.");
    assert.ok(!plain.overlay() || !plain.overlay().classList.contains("active"));

    const g = stacks(gathering());
    const a = await open(t, g);
    click(a.window, a.candidate(4).querySelector(".gather-near-mark"));
    await a.settle(200);
    assert.equal(a.overlay().querySelector("h2").textContent, "Near match 2 of 2", "a stacked card opens its own pair");
    g.hold = true;
    await a.press("b");                    // Keep all three, still out as the owner switches
    await a.press("Escape");
    assert.ok(!a.overlay().classList.contains("active"), "Esc gives the grid back");
    const b = await open(t, stacks(gathering()), { library: "other" });
    assert.equal(b.server.calls.filter((call) => call.method === "POST").length, 0, "B sends nothing of A's");
    assert.ok(!b.overlay(), "B opens no overlay of its own");
    await a.answerAll();
    assert.deepEqual(g.decided.map((body) => [body.candidates, body.status]), [[[4, 5, 6], "approved"]]);
    assert.ok(a.server.calls.filter((call) => call.url.includes("/api/gather/")).every((call) => call.url.startsWith("/photo_index/")));
  });

  test("a title saved from a card's pencil, its tags left as the server holds them; Close lets an unsaved edit go", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    assert.ok(ctx.pencil(1) && ctx.pencil(2), "a pending candidate offers its title and caption");
    assert.equal(ctx.pencil(3), null, "a rejected one does not: the server changes only a pending or kept one");
    click(ctx.window, ctx.pencil(1));
    await ctx.settle(20);
    assert.ok(!ctx.row().classList.contains("hidden"), "the row opens under the grid");
    assert.equal(ctx.row().querySelector(".gather-describe-name").textContent, "PXL_1.jpg");
    assert.equal(ctx.state.selectedPhotos?.size ?? 0, 0);
    ctx.type(ctx.title(), "Encore, all three choirs");
    g.held.get(1).tags = ["Events/Harbour Day", "People/Wren Ashby"];   // tagged in the workbench after the card was read
    click(ctx.window, ctx.button("Save"));
    await ctx.settle(200);
    assert.deepEqual(g.described, [{ id: 3, candidate: 1, title: "Encore, all three choirs", caption: "" }], "the title and caption alone");
    assert.deepEqual(g.held.get(1).tags, ["Events/Harbour Day", "People/Wren Ashby"], "the workbench's tags kept");
    assert.equal(ctx.statusLine(), "Saved the title and caption of PXL_1.jpg.");
    assert.ok(ctx.row().classList.contains("hidden"), "saved, the row gives the grid back");
    assert.equal(ctx.candidate(1).querySelector(".thumbnail-filename").textContent, "Encore, all three choirs", "the card read again");

    click(ctx.window, ctx.pencil(2));
    await ctx.settle(20);
    ctx.type(ctx.caption(), "The harbour at dusk");
    assert.equal(ctx.row().querySelector(".gather-describe-note").textContent, "A caption needs a title: type the title first.");
    assert.ok(ctx.button("Save").disabled, "caption-box.js's rule: a caption needs a title");
    ctx.type(ctx.title(), "Dusk");
    click(ctx.window, ctx.button("Close"));
    await ctx.settle(60);
    assert.ok(ctx.row().classList.contains("hidden"));
    assert.equal(g.described.length, 1, "Close sends nothing");
    click(ctx.window, ctx.pencil(2));
    await ctx.settle(20);
    assert.deepEqual([ctx.title().value, ctx.caption().value], ["", ""], "what was typed and closed is gone");
  });

  test("the same pencil pressed again keeps what was typed; the tab closed with it typed in is asked", async (t) => {
    const ctx = await open(t, gathering());
    const leaving = () => !ctx.window.dispatchEvent(new ctx.window.Event("beforeunload", { cancelable: true }));
    click(ctx.window, ctx.pencil(1));
    await ctx.settle(20);
    assert.equal(leaving(), false, "nothing typed: the tab goes unasked");
    ctx.type(ctx.title(), "Encore");
    ctx.type(ctx.caption(), "All three choirs");
    click(ctx.window, ctx.pencil(1));
    await ctx.settle(20);
    assert.deepEqual([ctx.title().value, ctx.caption().value], ["Encore", "All three choirs"], "the second press resets nothing");
    assert.equal(ctx.document.activeElement, ctx.title(), "the row takes the focus again");
    assert.equal(leaving(), true, "typed and not saved: the tab asks before it goes, as the panel's typed text does");
    click(ctx.window, ctx.button("Close"));
    await ctx.settle(20);
    assert.equal(leaving(), false);
  });

  test("the pencil follows the card's describable, not its status: an approved candidate the import is copying has none", async (t) => {
    const g = gathering();
    g.held.get(2).status = "approved";
    g.held.get(4).status = "approved";
    g.held.get(4).copying = true;      // Save to the folder pressed, the import copying it: approved, not describable
    const ctx = await open(t, g);
    assert.ok(ctx.pencil(1) && ctx.pencil(2), "pending and approved, not copied: offered");
    assert.equal(ctx.pencil(4), null, "approved and being copied: the server would refuse it, so no pencil");
    assert.equal(ctx.pencil(3), null, "rejected: none");
  });

  test("the describe row sits in the sticky foot of the scroller and opening it does not scroll the grid", async (t) => {
    const ctx = await open(t, gathering(30));
    click(ctx.window, ctx.pencil(1));      // the row is built at its first press
    await ctx.settle(20);
    const scroller = ctx.row().parentElement;
    const css = fs.readFileSync(new URL("../../web/tagpup/style.css", import.meta.url), "utf8");
    const rule = css.match(/\.gather-describe-row\s*\{[^}]*\}/)[0];
    assert.match(rule, /position:\s*sticky/);
    assert.match(rule, /bottom:\s*0/);
    scroller.scrollTop = 40;
    let scrolled = 0;
    ctx.window.Element.prototype.scrollIntoView = () => { scrolled++; };
    const focused = [];
    const focus = ctx.title().focus.bind(ctx.title());
    ctx.title().focus = (options) => { focused.push(options); focus(options); };
    click(ctx.window, ctx.pencil(1));      // the same pencil again
    await ctx.settle(20);
    ctx.title().value = "";
    click(ctx.window, ctx.button("Close"));
    await ctx.settle(20);
    click(ctx.window, ctx.pencil(2));      // another card's
    await ctx.settle(20);
    assert.deepEqual(focused.map((o) => o && o.preventScroll), [true, true], "every focus leaves the scroll alone");
    assert.equal(scrolled, 0);
    assert.equal(scroller.scrollTop, 40);
  });

  test("K leaves a library duplicate of the pair alone; a Near match mark whose stack is settled says so", async (t) => {
    const g = stacks(gathering());
    g.held.get(6).status = "duplicate";      // the library holds it: set aside, still in its stack
    const ctx = await open(t, g);
    click(ctx.window, ctx.candidate(4).querySelector(".gather-near-mark"));
    await ctx.settle(200);
    assert.equal(ctx.frames().length, 3);
    await ctx.press("k");
    await ctx.settle(200);
    assert.deepEqual(g.decided.map((b) => [b.candidates, b.status]), [[[4], "approved"], [[5], "rejected"]],
      "the open frames settled; the duplicate left, as the workbench's and the phone's Keep this one leave it");
    await ctx.press("Escape");

    g.held.get(1).status = "imported";       // K and Save to the folder on the first pair, in another tab
    g.held.get(2).status = "rejected";
    click(ctx.window, ctx.candidate(2).querySelector(".gather-near-mark"));
    await ctx.settle(200);
    assert.ok(!ctx.overlay().classList.contains("active"), "no other pair opened in its place");
    assert.equal(ctx.statusLine(), "This photo has no near match left to check: the rest of its stack is saved or set aside.");
  });

  test("a save refused, or failing, is said and its text kept; another card's pencil waits for it", async (t) => {
    const g = gathering();
    const ctx = await open(t, g);
    click(ctx.window, ctx.pencil(2));
    await ctx.settle(20);
    ctx.type(ctx.title(), "Harbour lights");
    g.describeReply = { success: true, changed: 0, skipped: [["candidate 2", "It was decided or saved meanwhile: nothing was changed."]] };
    click(ctx.window, ctx.button("Save"));
    await ctx.settle(200);
    assert.equal(ctx.statusLine(), "It was decided or saved meanwhile: nothing was changed.");
    assert.equal(ctx.title().value, "Harbour lights", "the text kept");
    g.describeReply = answer(400, { success: false, error: "This gathering is finished: nothing more changes in it." });
    click(ctx.window, ctx.button("Save"));
    await ctx.settle(200);
    assert.equal(ctx.statusLine(), "This gathering is finished: nothing more changes in it.");
    assert.ok(!ctx.row().classList.contains("hidden"));
    click(ctx.window, ctx.pencil(4));
    await ctx.settle(20);
    assert.equal(ctx.statusLine(), "Save or Close the title and caption of PXL_2.jpg first.");
    assert.equal(ctx.title().value, "Harbour lights", "the one typed stays open");
  });
});
