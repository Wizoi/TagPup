/**
 * Owner scenario V63: naming a new gathering's folder on its Name step on the TagPup page, and saving a backfill
 * (docs/plans/gather-redesign.md, V3; DECISIONS 2026-12-18). `?view=gathering` with no value is the Name step: a new folder
 * (its name, inside which folder), a folder the library has (its days from its photos), or a backfill; Next pressed fast
 * makes one POST /api/gather/create and opens the gathering made in the step's place; a folder with a gathering not
 * finished (409 `gathering`) opens that one; a new folder whose name a folder holds already (409 `folder`) is offered as
 * the gathering's folder. A reply after the step was left is dropped; a library switched mid-step is another page, and B's
 * Name step lists B's folders. Every name is fictional.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { click, closeAllApps, answer, testClock, pageExports } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), []);
});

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
  ctx.said = () => ctx.el("gather-name").querySelector('[role="status"]').textContent;
  ctx.posts = (route) => ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes(route));
  await ctx.settle(100);
  return ctx;
}

describe("naming a new gathering's folder", () => {
  test("the Name step: no candidate asked; a new folder made by Next pressed fast once, the gathering opened in its place", async (t) => {
    const ctx = await naming(t);
    assert.equal(ctx.el("gather-head-name").textContent, "New gathering");
    assert.equal(ctx.el("btn-gather-step-name").getAttribute("aria-current"), "true");
    assert.ok(ctx.el("btn-gather-step-select").disabled && ctx.el("btn-gather-step-approve").disabled);
    assert.ok(ctx.el("gather-chips").hidden || ctx.el("gather-chips").classList.contains("hidden"), "no chips: nothing to show yet");
    assert.deepEqual(ctx.idsAsked, [], "the Name step asks for no ids");
    assert.equal(ctx.server.calls.filter((call) => call.url.includes("/api/gather/")).length, 0);
    assert.deepEqual([...ctx.document.querySelectorAll("#gather-name-inside option")].map((o) => o.value),
      ["D:\\Pictures\\2026\\2026-11-27 Harvest Supper"], "the library's folders holding photos offered");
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
    assert.equal(ctx.window.location.search, "?view=gathering&value=7&order=taken", "the gathering made opens in the step's place");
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
    assert.equal(ctx.field("The folder").value, "have");
    assert.equal(ctx.field("A folder you have").value, "D:\\Pictures\\2026\\2026-11-27 Harvest Supper");
    ctx.server.first("/api/gather/create", answer(409, { success: false, error: "This folder has a gathering not finished.", gathering: 4 }));
    click(ctx.window, ctx.next());
    await ctx.settle(100);
    assert.equal(ctx.posts("/api/gather/create")[1].body.folder, "D:\\Pictures\\2026\\2026-11-27 Harvest Supper");
    assert.equal(ctx.posts("/api/gather/create")[1].body.new_folder, undefined);
    assert.equal(ctx.window.location.search, "?view=gathering&value=4&order=taken");
  });

  test("a folder you have takes its days from its photos; a list that cannot be read is said and a path typed still goes", async (t) => {
    const ctx = await naming(t, { folders: () => answer(503, { success: false, error: "The library is busy." }) });
    assert.match(ctx.said(), /The library's folders could not be listed \(The library is busy\): type the folder's path\./);
    ctx.bulk.tally = { total: 3, tags: [], people: [], taken: { min: "2026:11:08 09:00:00", max: "2026:11:09 18:00:00" } };
    ctx.type("The folder", "have");
    ctx.type("A folder you have", "D:\\Pictures\\2026\\2026-11-08 Cup Final");
    await ctx.settle(60);
    assert.equal(ctx.field("From").value, "2026-11-08");
    assert.equal(ctx.field("To").value, "2026-11-09");
  });

  test("switching library mid-step: a reply after the step was left draws nothing; B's step is B's own", async (t) => {
    const a = await naming(t);
    a.type("The folder", "backfill");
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
