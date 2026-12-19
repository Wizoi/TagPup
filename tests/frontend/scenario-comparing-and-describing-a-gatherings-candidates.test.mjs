/**
 * Owner scenario V62: comparing a gathering's near matches and giving its candidates a title and caption, in TagPup's own
 * grid (docs/plans/gather-redesign.md, V3). The pencil on a pending or kept candidate's card opens its title and caption in
 * a row under the grid: Save sends POST /api/gather/describe with the card's tags as they are and says what the server did;
 * Close lets an unsaved edit go; a caption with no title is refused on the page (caption-box.js's rules); a save the server
 * refuses, or that fails, is said and its text kept. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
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
    held.set(n, { status: n === 3 ? "rejected" : "pending", title: "", caption: "", tags: n === 1 ? ["Events/Harbour Day"] : [], stack: null });
  }
  return { held, described: [], decided: [] };
}

/** The card the server answers for a candidate (services.library_view.gathering_cards). */
const candidateCard = (g, n) => {
  const c = g.held.get(n);
  return {
    id: -n, candidate: n, name: `PXL_${n}.jpg`, path: "", taken: `2026:06:14 10:00:${String(n * 2).padStart(2, "0")}`,
    thumb: `/api/gather/picture?candidate=${n}&view=thumb`, media: "photo", title: c.title, caption: c.caption, tags: c.tags,
    status: c.status, source: n % 2 ? "google_picker" : "drop", contributor: SENDERS[n % 3], size: 1000000 * (7 - n),
    width: 4032, height: 3024, stack: c.stack, out_of_window: false, duplicate_of_photo_id: null, late: false, in_folder: false,
  };
};

async function open(t, g, { library = "photo_index" } = {}) {
  const ctx = await loadViewPage(t, {
    library, search: "?view=gathering&value=3",
    onIds: (url) => {
      if (!url.includes("kind=gathering")) return { source: {}, total: 1, ids: [11], videos: [], complete: true, of: 1 };
      const near = url.includes("aside=near");
      const ids = [...g.held.keys()].filter((n) => !near || g.held.get(n).stack !== null).map((n) => -n);
      return { source: {}, total: ids.length, ids, videos: [], complete: true, of: ids.length, months: [], undated: 0 };
    },
    onCards: (asked) => ({ cards: asked.map((id) => (id < 0 && g.held.has(-id) ? candidateCard(g, -id) : id > 0 ? cardOf(id) : null)).filter(Boolean) }),
  });
  ctx.server.first("/api/gather/describe", (url, body) => {
    g.described.push(body);
    if (g.describeReply) return g.describeReply;
    Object.assign(g.held.get(body.candidate), { title: body.title, caption: body.caption, tags: body.tags });
    return { success: true, changed: 1, skipped: [] };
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
  await ctx.settle(100);
  return ctx;
}

describe("comparing and describing a gathering's candidates", () => {
  test("a title saved from a card's pencil, the card's tags sent back as they are; Close lets an unsaved edit go", async (t) => {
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
    click(ctx.window, ctx.button("Save"));
    await ctx.settle(200);
    assert.deepEqual(g.described, [{ id: 3, candidate: 1, tags: ["Events/Harbour Day"], title: "Encore, all three choirs", caption: "" }]);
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
