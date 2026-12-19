/**
 * Owner scenario V63: naming a new gathering's folder on its Name step on the TagPup page, and saving a backfill
 * (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18). `?view=gathering` with no value is the Name step: a new folder
 * (its name, inside which folder), a folder the library has (its days from its photos), or a backfill; Next pressed fast
 * makes one POST /api/gather/create and opens the gathering made in the step's place; a folder with a gathering not
 * finished (409 `gathering`) opens that one; a new folder whose name a folder holds already (409 `folder`) is offered as
 * the gathering's folder. A reply after the step was left is dropped; a library switched mid-step is another page, and B's
 * Name step lists B's folders. A backfill's Save shows its suggested folders: one the library has takes its cluster alone;
 * Create folder pressed twice fast sends one, and a reply naming the folder (taken by another tab) offers Save into it. An
 * event's Save that found its folder gone offers Choose the folder (#5168), as a planned folder's first Save finding a folder
 * made at its name offers that one, answered by the real routes' replies (gather_start_replies.json: the 409 and Choose
 * the folder taking it). Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { click, closeAllApps, answer, testClock, pageExports } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

/** The real routes' replies to a planned folder's first Save and its Choose the folder (tests/test_the_gathering_start_replies.py). */
const START = JSON.parse(fs.readFileSync(new URL("./fixtures/gather_start_replies.json", import.meta.url), "utf8"));
const FOLDERS = { success: true, folders: [{ path: "D:\\Pictures\\2026", own_photos: 0 }, { path: "D:\\Pictures\\2026\\2026-11-27 Harvest Supper", own_photos: 212 }] };

async function naming(t, { library = "photo_index", folders = () => FOLDERS } = {}) {
  const ctx = await loadViewPage(t, { library, search: "" });
  ctx.server.on("/api/folder/indexed", folders);
  await ctx.popTo("?view=gathering");
  ctx.el = (id) => ctx.document.getElementById(id);
  ctx.field = (label) => ctx.el("gather-name").querySelector(`[aria-label="${label}"]`);
  ctx.type = (label, value, kind = "change") => {
    const input = ctx.field(label);
    input.value = value;
    input.dispatchEvent(new ctx.window.Event(kind, { bubbles: true }));
  };
  ctx.next = () => [...ctx.el("gather-name").querySelectorAll("button")].find((b) => b.textContent === "Next: select photos");
  ctx.chosen = () => ctx.el("gather-name").querySelector('[role="radio"][aria-checked="true"] .gather-card-name').textContent;
  ctx.choose = (title) => click(ctx.window, [...ctx.el("gather-name").querySelectorAll('[role="radio"]')]
    .find((card) => card.querySelector(".gather-card-name").textContent === title));
  ctx.said = () => ctx.el("gather-name").querySelector('[role="status"]').textContent;
  ctx.posts = (route) => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes(route));
  await ctx.settle(100);
  return ctx;
}

describe("naming a new gathering's folder", () => {
  test("the Name step: no candidate asked; a new folder made by Next pressed fast once, the gathering opened in its place", async (t) => {
    const ctx = await naming(t);
    assert.equal(ctx.el("btn-gather-step-name").getAttribute("aria-current"), "true");
    assert.ok(ctx.el("btn-gather-step-select").disabled && ctx.el("btn-gather-step-approve").disabled);
    assert.ok(ctx.el("gather-strip").classList.contains("hidden"), "no filter strip: nothing to show yet");
    assert.deepEqual(ctx.idsAsked, [], "the Name step asks for no ids");
    assert.equal(ctx.server.calls.filter((call) => call.url.includes("/api/gather/")).length, 0);
    assert.deepEqual([...ctx.document.querySelectorAll("#gather-name-inside option")].map((o) => o.value),
      ["D:\\Pictures\\2026"], "Inside: a folder holding no photos of its own, never a gallery");
    assert.deepEqual([...ctx.document.querySelectorAll("#gather-name-have option")].map((o) => o.value),
      ["D:\\Pictures\\2026\\2026-11-27 Harvest Supper"], "A folder you have: those holding photos of their own");
    ctx.type("Folder name", "2026-12-13 Winter Concert", "input");
    ctx.type("Inside", "D:\\Pictures\\2026");
    ctx.type("From", "2026-12-13", "input");
    ctx.type("To", "2026-12-14", "input");
    ctx.type("Time zone", "Europe/London", "input");
    let release;
    ctx.server.first("/api/gather/create", () => new Promise((resolve) => { release = () => resolve({ success: true, gathering: { id: 7 } }); }));
    for (let n = 0; n < 3; n++) click(ctx.window, ctx.next());
    await ctx.settle(60);
    assert.equal(ctx.posts("/api/gather/create").length, 1, "one create however fast the presses");
    assert.deepEqual(ctx.posts("/api/gather/create")[0].body, { folder: "D:\\Pictures\\2026", window_start: "2026-12-13T00:00:00Z",
      window_end: "2026-12-14T23:59:59Z", zone: "Europe/London", sources: [], new_folder: "2026-12-13 Winter Concert" });
    release();
    await ctx.settle(100);
    assert.equal(ctx.window.location.search, "?view=gathering&value=7", "the gathering made opens in the step's place");
    assert.equal(ctx.state.library.naming, undefined);
  });

  test("a folder standing at the new one's name is offered, and a folder with a gathering not finished opens that one", async (t) => {
    const ctx = await naming(t);
    ctx.type("Folder name", "2026-11-27 Harvest Supper", "input");
    ctx.type("Inside", "D:\\Pictures\\2026");
    ctx.type("From", "2026-11-27", "input");
    ctx.type("To", "2026-11-28", "input");
    ctx.server.first("/api/gather/create", answer(409, { success: false, error: "A folder of that name is there already.",
      folder: "D:\\Pictures\\2026\\2026-11-27 Harvest Supper" }));
    click(ctx.window, ctx.next());
    await ctx.settle(60);
    assert.match(ctx.said(), /A folder of that name is there already\./);
    const into = [...ctx.el("gather-name").querySelectorAll("button")].find((b) => b.textContent === "Gather into that folder");
    click(ctx.window, into);
    assert.equal(ctx.chosen(), "A folder you have");
    assert.equal(ctx.field("A folder you have").value, "D:\\Pictures\\2026\\2026-11-27 Harvest Supper");
    ctx.server.first("/api/gather/create", answer(409, { success: false, error: "This folder has a gathering not finished.", gathering: 4 }));
    click(ctx.window, ctx.next());
    await ctx.settle(100);
    assert.equal(ctx.posts("/api/gather/create")[1].body.folder, "D:\\Pictures\\2026\\2026-11-27 Harvest Supper");
    assert.equal(ctx.posts("/api/gather/create")[1].body.new_folder, undefined);
    assert.equal(ctx.window.location.search, "?view=gathering&value=4");
  });

  test("a folder you have takes its days from its photos; a list that cannot be read is said and a path typed still goes", async (t) => {
    const ctx = await naming(t, { folders: () => answer(503, { success: false, error: "The library is busy." }) });
    assert.match(ctx.said(), /The library's folders could not be listed \(The library is busy\): type the folder's path\./);
    ctx.bulk.tally = { total: 3, tags: [], people: [], taken: { min: "2026:11:08 09:00:00", max: "2026:11:09 18:00:00" } };
    ctx.choose("A folder you have");
    ctx.type("A folder you have", "D:\\Pictures\\2026\\2026-11-08 Cup Final");
    await ctx.settle(60);
    assert.equal(ctx.field("From").value, "2026-11-08");
    assert.equal(ctx.field("To").value, "2026-11-09");
  });

  test("the Name step opened again reads the library's folders again: a folder made since is offered", async (t) => {
    let listed = FOLDERS;
    const ctx = await naming(t, { folders: () => listed });
    await ctx.popTo("?view=all");
    listed = { ...FOLDERS, folders: [...FOLDERS.folders, { path: "D:\\Pictures\\2026\\2026-12-13 Winter Concert", photos: 0, own_photos: 0 }] };
    await ctx.popTo("?view=gathering");
    await ctx.settle(60);
    assert.equal(ctx.server.calls.filter((call) => call.url.includes("/api/folder/indexed")).length, 2);
    assert.ok([...ctx.document.querySelectorAll("#gather-name-inside option")].some((o) => o.value === "D:\\Pictures\\2026\\2026-12-13 Winter Concert"),
      "the folder made on this page since the first read");
  });

  test("a create never answered: a folder's press again opens it; a backfill's says a second may be made", async (t) => {
    const ctx = await naming(t);
    ctx.type("Folder name", "2026-12-13 Winter Concert", "input");
    ctx.type("Inside", "D:\\Pictures\\2026");
    ctx.type("From", "2026-12-13", "input");
    ctx.type("To", "2026-12-14", "input");
    ctx.server.first("/api/gather/create", () => Promise.reject(new TypeError("Failed to fetch")));
    click(ctx.window, ctx.next());
    await ctx.settle(60);
    assert.match(ctx.said(), /may be made\. Press again: a folder's gathering is opened, never made twice\./);
    ctx.choose("A backfill");
    ctx.server.first("/api/gather/create", () => Promise.reject(new TypeError("Failed to fetch")));
    click(ctx.window, ctx.next());
    await ctx.settle(60);
    assert.doesNotMatch(ctx.said(), /never made twice/, "a backfill has no folder to be made once by");
    assert.match(ctx.said(), /may be made\. Look in the list of gatherings before pressing again: a second backfill would be made\./);
  });

  test("switching library mid-step: a reply after the step was left draws nothing; B's step is B's own", async (t) => {
    const a = await naming(t);
    a.choose("A backfill");
    a.type("From", "2026-11-01", "input");
    a.type("To", "2026-12-31", "input");
    let release;
    a.server.first("/api/gather/create", () => new Promise((resolve) => { release = () => resolve({ success: true, gathering: { id: 9 } }); }));
    click(a.window, a.next());
    await a.settle(60);
    await a.module("library-view.js").openLibraryView({ kind: "all" });
    await a.settle(60);
    release();
    await a.settle(100);
    assert.match(a.window.location.search, /^\?view=all/, "the reply for the step left opens nothing");
    const { libraryAddress } = pageExports(a.window, "web/common/library.js");
    a.window.history.replaceState(null, "", "/photo_index/?view=gathering");
    assert.equal(libraryAddress("other"), "/other/", "the Name step does not go with the library");

    const b = await naming(t, { library: "other" });
    assert.ok(b.server.calls.filter((call) => call.url.includes("/api/folder/indexed")).every((call) => call.url.startsWith("/other/")));
    assert.equal(b.field("Folder name").value, "", "nothing typed on A is on B");
  });
});

/** A gathering as GET /api/gather/one answers it: `counts` by status. */
const gathering = (id, counts, extra = {}) => ({
  id, folder: null, folder_name: null, planned: null, window_start: "2026-10-31T23:00:00Z", window_end: "2026-12-31T23:59:59Z",
  zone: "Europe/London", sources: [], counts: { pending: 0, approved: 0, rejected: 0, imported: 0, duplicate: 0, ...counts },
  created_at: "2026-12-01T09:00:00Z", finished_at: null, cancelled_at: null, open: true, contributors: [], added: [], ...extra,
});

async function backfill(t, held) {
  const ctx = await loadViewPage(t, { search: "?view=gathering&value=3",
    onIds: () => ({ source: {}, total: 1, ids: [-101], videos: [], complete: true, of: 1, months: [], undated: 0 }) });
  ctx.server.on("/api/folder/indexed", FOLDERS);
  ctx.server.on("/api/gather/one", () => ({ success: true, gathering: ctx.held, fetching: false }));
  ctx.held = held;
  ctx.el = (id) => ctx.document.getElementById(id);
  ctx.button = (text) => [...ctx.el("gather-save").querySelectorAll("button")].find((b) => b.textContent === text);
  ctx.posts = (route) => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes(route));
  ctx.statusLine = () => ctx.el("status-text").textContent;
  await ctx.module("gathering-head.js").readHead();
  await ctx.settle(60);
  return ctx;
}

describe("saving a backfill into folders", () => {
  test("Save into a folder the library has sends its cluster alone; two Saves into one new folder: one sent, the folder taken elsewhere offered", async (t) => {
    const ctx = await backfill(t, gathering(3, { pending: 4, approved: 3 }));
    const cupFinal = { first: "2026-11-08T09:00:00Z", last: "2026-11-08T12:00:00Z", candidates: [101], photos: 1, videos: 0, people: 1,
      folder: "D:\\Pictures\\2026\\2026-11-08 Cup Final", folder_name: "2026-11-08 Cup Final", sentence: "Nov 8: 1 photo, from 1 person. Add to 2026-11-08 Cup Final?", new_name: null, parent: null };
    const august = { first: "2026-08-15T09:00:00Z", last: "2026-08-15T18:00:00Z", candidates: [102, 103], photos: 2, videos: 0, people: 2,
      folder: null, folder_name: null, sentence: "Aug 15: 2 photos, from 2 people. Create folder?", new_name: "2026-08-15", parent: "D:\\Pictures" };
    let listed = [cupFinal, august];
    ctx.server.on("/api/gather/suggestions", () => ({ success: true, gathering: 3, suggestions: listed }));
    assert.equal(ctx.el("btn-gather-save").textContent, "Save 3 to folders");
    click(ctx.window, ctx.el("btn-gather-save"));
    await ctx.settle(60);
    assert.match(ctx.el("gather-save").textContent, /Create folder\?/);
    ctx.server.first("/api/gather/import", { success: true, changed: 1, imported: { 101: 11 }, not_imported: [],
      files_written: 1, skipped: [], errors: [], indexing: true });
    listed = [august];   // the server's next read: the Cup Final cluster saved
    click(ctx.window, ctx.button("Save into 2026-11-08 Cup Final"));
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/import")[0].body, { id: 3, folder: "D:\\Pictures\\2026\\2026-11-08 Cup Final", candidates: [101] },
      "the Cup Final cluster alone: the Aug 15 photos are not filed into it");
    assert.equal(ctx.button("Save into 2026-11-08 Cup Final"), undefined, "the saved cluster's row is gone: the suggestions read again");
    assert.doesNotMatch(ctx.el("gather-save").textContent, /Nov 8: 1 photo/);
    let release;
    ctx.server.first("/api/gather/import", () => new Promise((resolve) => { release = () => resolve(answer(409, { success: false,
      error: "There is a folder named 2026-08-15 in D:\\Pictures already: choose another name, or import into that one.",
      new_folder: "D:\\Pictures\\2026-08-15" })); }));
    click(ctx.window, ctx.button("Create folder"));
    click(ctx.window, ctx.button("Create folder"));
    await ctx.settle(60);
    assert.equal(ctx.posts("/api/gather/import").length, 2, "one Create folder however fast the presses");
    assert.deepEqual(ctx.posts("/api/gather/import")[1].body,
      { id: 3, folder: "D:\\Pictures", new_folder: "2026-08-15", candidates: [102, 103] });
    release();
    await ctx.settle(200);
    assert.match(ctx.statusLine(), /There is a folder named 2026-08-15/);
    ctx.server.first("/api/gather/import", { success: true, changed: 2, imported: { 102: 12, 103: 13 }, not_imported: [],
      files_written: 2, skipped: [], errors: [], indexing: true, new_folder: "D:\\Pictures\\2026-08-15" });
    click(ctx.window, ctx.button("Save into 2026-08-15"));
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/import")[2].body, { id: 3, folder: "D:\\Pictures\\2026-08-15", candidates: [102, 103] });
  });

  test("an event's Save that found its folder gone offers Choose the folder, which points the gathering at it", async (t) => {
    const ctx = await backfill(t, gathering(3, { approved: 2 }, { folder: "D:\\Pictures\\2026\\2026-11-08 Cup Final", folder_name: "2026-11-08 Cup Final" }));
    ctx.server.first("/api/gather/import", answer(400, { success: false, folder_gone: true,
      error: "The event folder is not where it was: it may have been renamed or moved outside TagPup. Choose the folder where it is now, then import." }));
    click(ctx.window, ctx.el("btn-gather-save"));
    await ctx.settle(200);
    assert.match(ctx.el("gather-save").textContent, /The event folder is not where it was\. Choose the folder where it is now/);
    const field = ctx.el("gather-save").querySelector('[aria-label="The event folder where it is now"]');
    field.value = "D:\\Pictures\\2026\\2026-11-08 Cup Final (moved)";
    ctx.server.first("/api/gather/folder", { success: true, changed: 1, gathering: { ...ctx.held, folder_name: "2026-11-08 Cup Final (moved)" } });
    click(ctx.window, ctx.button("Choose the folder"));
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/folder")[0].body, { id: 3, folder: "D:\\Pictures\\2026\\2026-11-08 Cup Final (moved)" });
    assert.match(ctx.statusLine(), /The gathering's folder is 2026-11-08 Cup Final \(moved\) now: Save again\./);
    assert.ok(ctx.el("gather-save").classList.contains("hidden"));
  });

  test("a planned folder's first Save finding a folder made at its name offers that folder to choose", async (t) => {
    const there = START.save_planned_there, chosen = START.choose_planned_there;
    const ctx = await backfill(t, gathering(3, { approved: 2 }, { folder_name: "Regatta Morning", planned: there.reply.folder }));
    ctx.server.first("/api/gather/import", answer(there.status, there.reply));
    click(ctx.window, ctx.el("btn-gather-save"));
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/import")[0].body, { id: 3 });
    assert.match(ctx.statusLine(), /stands in D:\\Pictures already/);
    const field = ctx.el("gather-save").querySelector('[aria-label="The gathering\'s folder"]');
    assert.ok(field, "Choose the folder is offered, not a dead end");
    assert.equal(field.value, there.reply.folder, "the folder standing there, filled in");
    ctx.server.first("/api/gather/folder", answer(chosen.status, chosen.reply));
    click(ctx.window, ctx.button("Choose the folder"));
    await ctx.settle(200);
    assert.deepEqual(ctx.posts("/api/gather/folder")[0].body, { id: 3, folder: there.reply.folder });
    assert.match(ctx.statusLine(), /The gathering's folder is Regatta Morning now: Save again\./);
    assert.ok(ctx.el("gather-save").classList.contains("hidden"));
  });
});
