/**
 * Owner scenario V64: the ways in to Gather on the TagPup page (docs/plans/gather-redesign.md, V4). A folder's Gather photos
 * for this folder opens a gathering's Name step for the folder in this page (`?view=gathering&folder=<path>`, a step of
 * history): the folder's gathering not finished, this library's (GET /api/gather?folder=), opens in the step's place; with
 * none, the step has the folder chosen and its days from its photos. The rail's Gather opens the Name step with no folder,
 * the library's gatherings not finished listed under it, a backfill too, each a link to its view. A library switched on the
 * step opened for a folder is another page with none of it; another library holding the same folder answers its own
 * gatherings. The workbench's old Gather addresses (a bookmark, a tab open across an update) go to the same place here, a
 * gathering oldest first as every way in opens it; to a contributor the step says Gather is the admin's. The rail follows
 * the view opened in the page, and its Gather pressed on an open gathering opens the Name step. GET /api/gather's
 * gatherings are the real route's (fixtures/gather_review_replies.json `listed`, tests/test_the_gather_review_replies.py);
 * the phone's sentence of the step's address is scenario V23's. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { click, closeAllApps, loadApp, FakeServer, flush, pageExports, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors().filter((e) => !/navigation/i.test(e)), []);
});

const FOLDER = "D:\\Pictures\\2026\\2026-11-27 Harvest Supper";
const FOLDERS = { success: true, folders: [{ path: "D:\\Pictures\\2026", own_photos: 0 }, { path: FOLDER, own_photos: 212 }] };
const LISTED = /\/api\/gather(\?|$)/;

const R = JSON.parse(fs.readFileSync(path.join(import.meta.dirname, "fixtures", "gather_review_replies.json"), "utf8"));
const REAL = R.listed.gatherings[0];

/** A gathering as GET /api/gather lists it: the real route's (gatherings._shown), its id, folder, end and undecided set. */
const gathering = (id, { folder = null, open = true, pending = 0 } = {}) => ({
  ...REAL, id, folder, folder_name: folder ? folder.split("\\").pop() : null, planned: null, open,
  finished_at: open ? null : "2026-12-01T10:00:00Z", counts: { ...REAL.counts, pending },
});
for (const key of ["id", "folder", "folder_name", "planned", "open", "finished_at", "counts", "zone", "window_start", "window_end"]) {
  assert.ok(Object.hasOwn(REAL, key), `GET /api/gather's gathering still says ${key}`);
}
assert.ok(Object.hasOwn(REAL.counts, "pending"));

/** The TagPup page of `library` on `search`, its gatherings `listed(url)`. */
async function page(t, { library = "photo_index", search = `?view=folder&value=${encodeURIComponent(FOLDER)}&recursive=1`, listed = () => ({ success: true, gatherings: [] }), me } = {}) {
  const ctx = await loadViewPage(t, { library, search, me });
  ctx.server.first("/api/folder/indexed", FOLDERS);
  ctx.server.first(LISTED, (url) => listed(url));
  ctx.el = (id) => ctx.document.getElementById(id);
  ctx.field = (label) => ctx.el("gather-name").querySelector(`[aria-label="${label}"]`);
  ctx.chosen = () => ctx.el("gather-name").querySelector('[role="radio"][aria-checked="true"] .gather-card-name').textContent;
  ctx.lists = () =>ctx.server.calls.filter((call) => LISTED.test(call.url.split("#")[0]));
  ctx.rail = (id) => ctx.document.querySelector(`.rail [data-rail="${id}"]`);
  ctx.current = () => [...ctx.document.querySelectorAll('.rail [aria-current="page"]')].map((a) => a.dataset.rail);
  await ctx.settle(100);
  return ctx;
}

describe("the ways in to Gather", () => {
  test("Gather photos for this folder: the Name step for it, a step of history; its gathering not finished opens in its place", async (t) => {
    const ctx = await page(t, { listed: (url) => ({ success: true, gatherings: url.includes("folder=") ? [gathering(9, { folder: FOLDER, open: false }), gathering(4, { folder: FOLDER, pending: 3 })] : [] }) });
    const before = ctx.window.history.length;
    const item = ctx.el("btn-gather-folder");
    assert.ok(!item.classList.contains("hidden") && !item.disabled, "a folder's view offers it");
    assert.deepEqual(ctx.current(), ["browse"]);
    item.click();
    await ctx.settle(100);
    assert.deepEqual(ctx.current(), ["gather"], "the rail follows the view opened in the page");
    assert.equal(ctx.lists().length, 1);
    assert.ok(ctx.lists()[0].url.startsWith(`/photo_index/api/gather?folder=${encodeURIComponent(FOLDER)}`), "asked of this library, for the folder");
    assert.equal(ctx.window.location.search, "?view=gathering&value=4", "the open one, not the finished one, in the step's place");
    assert.equal(ctx.state.library.order, "taken", "oldest first");
    assert.equal(ctx.window.history.length, before + 1, "one step of history: Back returns to the folder");
  });

  test("a folder with no gathering: the step has it chosen and its days from its photos; Next makes it for the folder", async (t) => {
    const ctx = await page(t);
    ctx.bulk.tally = { total: 3, tags: [], people: [], taken: { min: "2026:11:27 09:00:00", max: "2026:11:28 18:00:00" } };
    ctx.el("btn-gather-folder").click();
    await ctx.settle(100);
    assert.equal(new URLSearchParams(ctx.window.location.search).get("folder"), FOLDER, "the address names the folder: reload and Back keep it");
    assert.equal(ctx.state.library.naming, true);
    assert.equal(ctx.chosen(), "A folder you have");
    assert.equal(ctx.field("A folder you have").value, FOLDER);
    assert.equal(ctx.field("From").value, "2026-11-27");
    assert.equal(ctx.field("To").value, "2026-11-28");
    assert.equal(ctx.el("gather-name").querySelector(".gather-name-open"), null, "no list of gatherings on a folder's step");
    assert.deepEqual(ctx.current(), ["gather"], "Gather current on the Name step");
    assert.equal(ctx.rail("gather").getAttribute("href"), ctx.window.location.pathname + ctx.window.location.search, "pressed here: nothing to open");
  });

  test("a folder whose photos span more than 3 days: its days filled in, and said to check", async (t) => {
    const ctx = await page(t);
    ctx.bulk.tally = { total: 90, tags: [], people: [], taken: { min: "2026:11:20 09:00:00", max: "2026:11:28 18:00:00" } };
    ctx.el("btn-gather-folder").click();
    await ctx.settle(100);
    assert.equal(ctx.field("From").value, "2026-11-20");
    assert.equal(ctx.field("To").value, "2026-11-28");
    assert.match(ctx.el("gather-name").textContent, /This folder's photos span 9 days: check From and To\./);
  });

  test("the folder's gatherings unreadable: said, and the step still offers the folder", async (t) => {
    const ctx = await page(t, { listed: () => new Promise((_, reject) => reject(new Error("The server did not answer."))) });
    ctx.bulk.tally = { total: 3, tags: [], people: [], taken: { min: "2026:11:27 09:00:00", max: "2026:11:28 18:00:00" } };
    ctx.el("btn-gather-folder").click();
    await ctx.settle(100);
    assert.equal(ctx.field("A folder you have").value, FOLDER);
    assert.equal(ctx.field("From").value, "2026-11-27");
    assert.match(ctx.el("gather-name").querySelector(".gather-problem").textContent, /Next opens it if it has one/,
      "said, and still said once the folder's days arrived");
  });

  test("the rail's Gather: the Name step, the library's gatherings not finished under it, a backfill too, each opening its view", async (t) => {
    const ctx = await page(t, { search: "", listed: () => ({ success: true, gatherings: [gathering(3, { pending: 113 }), gathering(2, { folder: FOLDER, open: false }), gathering(1, { open: false })] }) });
    const gather = ctx.document.querySelector('.rail [data-rail="gather"]');
    assert.equal(gather.getAttribute("href"), "/photo_index/?view=gathering", "the rail's Gather is this page's Name step");
    await ctx.popTo("?view=gathering");
    await ctx.settle(60);
    assert.equal(gather.getAttribute("aria-current"), "page");
    assert.equal(ctx.document.querySelector('.rail [data-rail="browse"]').getAttribute("aria-current"), null, "Browse is not current on a gathering");
    assert.equal(ctx.document.querySelector('.rail [data-rail="browse"]').getAttribute("href"), "/photo_index/", "Browse leaves the gathering");
    const links = [...ctx.el("gather-name").querySelectorAll(".gather-name-open a")];
    assert.deepEqual(links.map((a) => [a.textContent, a.getAttribute("href")]), [["A backfill", "?view=gathering&value=3"]], "the finished ones are not listed");
    assert.match(links[0].parentElement.textContent, /113 undecided/);
    const ctrl = new ctx.window.MouseEvent("click", { bubbles: true, cancelable: true, button: 0, ctrlKey: true });
    links[0].dispatchEvent(ctrl);
    assert.ok(!ctrl.defaultPrevented, "a Ctrl-click is the browser's: a new tab at the link's address");
    await ctx.settle(20);
    assert.equal(ctx.window.location.search, "?view=gathering", "this page stays");
    click(ctx.window, links[0]);
    await ctx.settle(100);
    assert.equal(ctx.window.location.search, "?view=gathering&value=3");
    assert.equal(ctx.state.library.order, "taken", "oldest first");
    assert.deepEqual(ctx.current(), ["gather"], "a gathering open: Gather current");
    assert.equal(gather.getAttribute("href"), "/photo_index/?view=gathering", "and pressed, it opens the Name step");
    click(ctx.window, gather);
    await ctx.settle(60);
    assert.deepEqual([...ctx.document.querySelectorAll(".rail .going")].map((a) => a.dataset.rail), ["gather"],
      "Gather pressed on an open gathering goes to its Name step");
  });

  test("a contributor at the Name step's address (an old Gather bookmark): Gather is the admin's, nothing asked of the server", async (t) => {
    const ctx = await page(t, { search: `?view=gathering&folder=${encodeURIComponent(FOLDER)}`, me: { can: ["view", "contribute"] } });
    assert.match(ctx.el("gather-name").textContent, /Gather is the admin's/);
    assert.equal(ctx.el("gather-name").querySelector("input, select"), null, "no form to fill");
    assert.equal(ctx.lists().length, 0, "no list asked: the server would refuse it");
  });

  test("switching library on the step opened for a folder: none of it goes; another library holding the folder answers its own", async (t) => {
    const a = await page(t, { listed: () => ({ success: true, gatherings: [] }) });
    a.el("btn-gather-folder").click();
    await a.settle(100);
    const { libraryAddress } = pageExports(a.window, "web/common/library.js");
    assert.equal(libraryAddress("other"), "/other/", "the folder is A's: B opens with no view named");
    const b = await page(t, { library: "other", search: "", listed: () => ({ success: true, gatherings: [] }) });
    await b.popTo(`?view=gathering&folder=${encodeURIComponent(FOLDER)}`);   // A's address typed on B
    await b.settle(60);
    assert.equal(b.lists().length, 1);
    assert.ok(b.lists().every((call) => call.url.startsWith("/other/")), "B's gatherings asked of B");
    assert.equal(b.field("A folder you have").value, FOLDER, "B, holding the same folder, names its own gathering of it");
    assert.ok(a.server.calls.every((call) => !call.url.startsWith("/other/")));
  });

});

describe("the workbench's old Gather addresses", () => {
  for (const [hash, search] of [["#gather", "?view=gathering"], ["#gather?id=3", "?view=gathering&value=3"],
    [`#gather?folder=${encodeURIComponent(FOLDER)}`, `?${new URLSearchParams([["view", "gathering"], ["folder", FOLDER]])}`]]) {
    test(`${hash.slice(0, 18)} goes to the same place on the TagPup page`, async (t) => {
      const server = new FakeServer().on("/api/databases", { databases: ["meadow"] });
      const ctx = await loadApp("workbench", { t, server, url: `http://localhost:8090/meadow/workbench/${hash}` });
      await flush(ctx.window, 4);
      const link = ctx.document.querySelector("#view a");
      assert.equal(link.getAttribute("href"), `/meadow/${search}`);
      assert.match(link.textContent, /Gather is on the TagPup page now/);
      assert.ok(ctx.consoleErrors.some((e) => /navigation/i.test(e && e.message ? e.message : String(e))), "the address is replaced");
    });
  }

  test("#gather?id=3 opens the gathering oldest first, as every way in on the page opens it", async (t) => {
    const ctx = await page(t, { search: "?view=gathering&value=3" });
    assert.equal(ctx.state.library.order, "taken");
    assert.equal(ctx.window.location.search, "?view=gathering&value=3", "the order an address names none of is not written");
  });
});
