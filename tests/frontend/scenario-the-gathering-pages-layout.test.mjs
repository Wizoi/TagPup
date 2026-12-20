/**
 * Owner scenario V65: the gathering page's layout on the TagPup page (docs/plans/gather-redesign.md, owner sweep 1, W1b;
 * DECISIONS 2026-12-19, "THE GATHERING VIEW HAS NO NAVIGATOR"). The Name step (`?view=gathering`) shows no navigator, one
 * "New gathering" heading and no select-all box, and an index the status poll hears ending while it is open asks the
 * library for nothing (no "Could not refresh the view: A gathering source needs a value."); leaving it for a library view
 * brings the navigator and the box back. From anchors To, on the Name step and in Change dates: To's earliest day is From's,
 * and To takes From's day when it has none or an earlier one, so its picker opens at From's month. A gathering opened while
 * a source fetches (DECISIONS 2026-12-19, "A GATHERING'S FILTER IS ONE TITLED DROPDOWN IN A STRIP ABOVE THE PHOTOS") has one
 * strip under its header box and above its photos: Showing (one choice), the count of what it shows with the candidate
 * set aside outside the dates named (as the live gathering's 16 shown, 1 outside the dates), and the fetch's line, there on
 * Approve as on Select. Choices made fast: the last wins, no grid of an earlier one; a reload keeps the choice; a folder's
 * view after it has the navigator back and no strip. A gathering has no Selection details panel (DECISIONS 2026-12-19, "THE
 * GATHERING VIEW HAS NO SELECTION DETAILS PANEL"): nothing is counted or asked for it, and the grid takes the width; a
 * folder's view after it, quickly or not, has the panel back counting its selection. The select-all box always carries
 * its label, "Select all" or "N selected", in a folder's view and in a gathering, the count of the view open (owner,
 * 2026-12-19: "That box by itself is confusing"). Every name is fictional.
 */
import fs from "node:fs";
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
async function openGathering(t, { held, ids, search = "?view=gathering&value=3", accounts = [] }) {
  const ctx = await loadViewPage(t, { search, onIds: (url) => ids(url), onCards: (asked) => ({ cards: asked.map((each) => cardOf(each)) }) });
  ctx.g = { held };
  ctx.server.first("/api/gather/one", () => ({ success: true, gathering: ctx.g.held, fetching: false }))
    .first(/\/api\/drop$/, { success: true, links: [] })
    .first("/api/connected", { success: true, accounts, said: null, can_return: true, no_address: "" });
  ctx.el = (id) => ctx.document.getElementById(id);
  await ctx.settle(100);
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(100);
  return ctx;
}

/** Gathering 4's view as the server answers it: 17 candidates, the 17th taken outside the dates and so set aside; the
 * undecided all but the kept first; two rejected among them; anything else of the library three photos. */
const CANDIDATES = Array.from({ length: 17 }, (_, n) => -(n + 1));
function gatheringIds(url) {
  if (!url.includes("kind=gathering")) return { source: {}, total: 3, ids: [11, 12, 13], videos: [], complete: true, of: 3 };
  const query = new URL(url, "http://localhost:8090").searchParams;
  const show = query.get("show") || "all";
  const aside = query.get("aside") || "";
  const ids = aside === "dates" ? [-17] : aside ? [] : { all: CANDIDATES.slice(0, 16), undecided: CANDIDATES.slice(1, 16),
    kept: [-1], rejected: [-2, -3] }[show];
  return { source: {}, total: ids.length, ids, videos: [], complete: true, of: ids.length, months: [], undated: 0,
    set_aside: { library: 0, dates: 1 } };
}
const FETCHING = gathering(4, { pending: 16, approved: 1 }, { added: [{ source: "onedrive", account_id: 7, connection: "yours", folder: "", folder_name: "",
  state: "waiting", said: null, fetched: 0, seen: 0, failed: 0, updated_at: "2026-06-16T09:00:00Z" }] });
const MICROSOFT = [{ id: 7, service: "microsoft", account_name: "wren.ashby@example.org", for_name: null, status: "connected",
  folder: "", folder_name: "" }];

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

  test("the filter strip: Showing above the photos, what it shows counted, the fetch's line on every step", async (t) => {
    const ctx = await openGathering(t, { held: FETCHING, ids: gatheringIds, search: "?view=gathering&value=4", accounts: MICROSOFT });
    ctx.server.first("/api/gather/fetch", { success: true, fetching: true });   // the fetch goes on while the owner looks
    const strip = ctx.el("gather-strip");
    const grid = ctx.el("thumbnails-grid");
    assert.ok(!strip.classList.contains("hidden"), "a gathering made has its filter strip");
    assert.ok(!ctx.el("folder-view-top").contains(strip) && strip.nextElementSibling === grid, "under the header box, above the photos");
    assert.ok(strip.contains(ctx.el("gather-showing-menu")) && strip.contains(ctx.el("gather-select-said")), "Showing and the fetch's line are in it");
    assert.equal(ctx.el("btn-gather-showing").textContent.replace(/\s+/g, " ").trim(), "Showing: All \u25BE");
    assert.equal(ctx.el("gather-strip-count").textContent, "16 shown, 1 outside the dates", "the shown ones, the one set aside named");
    assert.equal(ctx.el("library-strip-total").textContent, "", "no second count beside the heading");
    // A source pressed on Select: its line stays in sight on Approve.
    click(ctx.window, ctx.el("btn-gather-step-select"));
    await ctx.settle(100);
    click(ctx.window, [...ctx.document.querySelectorAll(".gather-card-onedrive button")].find((b) => b.textContent === "Bring in new photos"));
    await ctx.settle(60);
    click(ctx.window, ctx.el("btn-gather-step-approve"));
    await ctx.settle(60);
    assert.ok(ctx.el("gather-select").classList.contains("hidden"), "on Approve");
    assert.match(ctx.el("gather-select-said").textContent, /Bringing in from Camera Roll/, "the fetch's line on Approve too");
    // One choice: its items, and a choice reopening the gathering showing that part.
    const choose = (selector) => {
      click(ctx.window, ctx.el("btn-gather-showing"));
      click(ctx.window, ctx.document.querySelector(`#gather-showing-menu ${selector}`));
    };
    assert.deepEqual([...ctx.document.querySelectorAll("#gather-showing-menu [role=menuitemradio]")].map((item) => item.textContent),
      ["All", "Undecided", "Kept", "Rejected", "Saved", "Already in the library", "Outside the dates", "Near matches to check"]);
    choose('[data-show="undecided"]');
    await ctx.settle(100);
    assert.match(ctx.idsAsked.at(-1), /kind=gathering&value=4&order=taken&show=undecided$/);
    assert.equal(ctx.el("gather-strip-count").textContent, "15 shown, 1 outside the dates");
    assert.match(ctx.el("gather-select-said").textContent, /Bringing in from Camera Roll/, "the line stays through a choice");
    // Rapid choices, their reads answered late: the last wins, no grid of an earlier one.
    ctx.hold.ids = true;
    choose('[data-show="kept"]');
    choose('[data-aside="dates"]');
    choose('[data-show="rejected"]');
    await ctx.settle(20);
    ctx.hold.ids = false;
    await ctx.release("ids");
    await ctx.settle(200);
    assert.deepEqual(ctx.state.library.ids, [-2, -3], "the last choice's photos");
    assert.equal(ctx.el("gather-showing-current").textContent, "Rejected");
    assert.equal(ctx.el("gather-strip-count").textContent, "2 shown, 1 outside the dates");
    assert.equal(ctx.window.location.search, "?view=gathering&value=4&show=rejected");
    choose('[data-aside="dates"]');
    await ctx.settle(100);
    assert.equal(ctx.window.location.search, "?view=gathering&value=4&aside=dates", "a Set aside keeps no Show beside it");
    assert.equal(ctx.el("gather-strip-count").textContent, "1 shown", "what it shows is the one set aside");
    // A folder's view after it: the navigator back, no strip, its count beside its heading.
    await ctx.popTo("?view=year&value=2026");
    assert.ok(strip.classList.contains("hidden") && !ctx.document.body.classList.contains("gathering-open"));
    assert.equal(ctx.el("library-strip-total").textContent, "3 photos");

    const reloaded = await openGathering(t, { held: FETCHING, ids: gatheringIds, search: "?view=gathering&value=4&aside=dates" });
    assert.equal(reloaded.el("gather-showing-current").textContent, "Outside the dates", "a reload keeps the choice");
    assert.equal(reloaded.document.querySelector('#gather-showing-menu [data-aside="dates"]').getAttribute("aria-checked"), "true");
  });

  test("a gathering has no Selection details panel, the grid the width; a folder's view after it has the panel back, counting", async (t) => {
    const ctx = await openGathering(t, { held: FETCHING, ids: gatheringIds, search: "?view=gathering&value=4", accounts: MICROSOFT });
    // The page's own stylesheet, so what is shown is what the browser would show (jsdom lays nothing out: out of the row is
    // what leaves the grid the width).
    const sheet = ctx.document.createElement("style");
    sheet.textContent = fs.readFileSync(new URL("../../web/tagpup/style.css", import.meta.url), "utf8");
    ctx.document.head.appendChild(sheet);
    const shown = (id) => ctx.window.getComputedStyle(id === "sidebar" ? ctx.document.querySelector("aside.sidebar") : ctx.el(id)).display !== "none";
    // A candidate's card has no data-id (grid.js): the gathering's are told by their place, -1 first.
    const pick = (id) => click(ctx.window, (id < 0 ? ctx.real()[-id - 1] : ctx.cardById(id)).querySelector(".thumbnail-checkbox"));
    const asked = (part) => ctx.server.calls.filter((call) => call.url.includes(part)).length;
    pick(-4);
    pick(-5);
    await ctx.settle(400);
    assert.deepEqual(ctx.selectedIds(), [-4, -5], "two candidates selected");
    assert.ok(!shown("folder-selection-sidebar"), "no Selection details panel in a gathering");
    assert.ok(!shown("sidebar"), "nor a navigator");
    assert.equal(ctx.el("selection-tags-list").textContent.trim(), "", "nothing painted in it: no 'Not counted'");
    assert.equal(asked("/api/library/selection/tally"), 0, "nothing counted for it");
    assert.equal(asked("/api/collections"), 0, "nor its collections asked");
    assert.ok(!ctx.el("gather-decide-row").classList.contains("hidden"), "Keep, Reject and Undo follow the selection");
    // Quickly to a folder's view and back, then to the folder's view to stay: the panel follows the view.
    await ctx.popTo("?view=year&value=2026");
    await ctx.popTo("?view=gathering&value=4");
    assert.ok(!shown("folder-selection-sidebar"), "back in the gathering: no panel");
    await ctx.popTo("?view=year&value=2026");
    await ctx.settle(100);
    assert.ok(shown("folder-selection-sidebar"), "a folder's view has its panel back");
    assert.ok(shown("sidebar"));
    ctx.bulk.tally = { total: 2, tags: [{ tag: "Trips/Harbour", count: 2 }], more_tags: 0, people: [], more_people: 0 };
    pick(11);
    pick(12);
    await ctx.settle(700);
    assert.equal(ctx.el("selection-summary-count").textContent, "Selected: 2");
    assert.equal(asked("/api/library/selection/tally"), 1, "the folder's selection counted");
    assert.match(ctx.el("selection-tags-list").textContent, /Trips\/Harbour \(2\)/, "with its counts");
  });

  test("the select-all box always says what it is for: Select all, then N selected, in a folder's view and in a gathering", async (t) => {
    const ctx = await openGathering(t, { held: FETCHING, ids: gatheringIds, search: "?view=gathering&value=4", accounts: MICROSOFT });
    const box = ctx.el("select-all-thumbnails");
    // What the owner sees beside the box, which is also its name: the label it sits in.
    const said = () => (ctx.el("select-all-box").classList.contains("hidden") ? null : box.labels[0].textContent.trim());
    const pick = (id) => click(ctx.window, (id < 0 ? ctx.real()[-id - 1] : ctx.cardById(id)).querySelector(".thumbnail-checkbox"));
    assert.equal(said(), "Select all", "a gathering, nothing selected");
    assert.equal(box.getAttribute("aria-label"), null, "no second name over the one shown");
    pick(-4);
    pick(-5);
    assert.equal(said(), "2 selected");
    // To a folder's view with the gathering's selection made: the label follows the count of the view open.
    await ctx.popTo("?view=folder&value=D%3A%5CPictures%5C2026");
    await ctx.settle(100);
    assert.deepEqual(ctx.selectedIds(), [], "a selection is the view's");
    assert.equal(said(), "Select all", "a folder's view, nothing selected");
    pick(11);
    pick(12);
    assert.equal(said(), "2 selected");
    click(ctx.window, box);
    assert.equal(said(), "3 selected", "all of the folder's three");
    click(ctx.window, box);
    assert.equal(said(), "Select all", "then none");
    // Back to the gathering, and its Name step: the box and its label go together.
    await ctx.popTo("?view=gathering&value=4");
    await ctx.settle(100);
    assert.equal(said(), "Select all");
    ctx.server.on("/api/folder/indexed", { success: true, folders: [] }).on(/\/api\/gather$/, { success: true, gatherings: [] });
    await ctx.popTo("?view=gathering");
    await ctx.settle(100);
    assert.equal(said(), null, "nothing to select on the Name step: no box, no label");
  });
});
