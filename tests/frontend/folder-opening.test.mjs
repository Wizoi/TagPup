/**
 * Opening a folder from the disk, and the one head that says which folder is open.
 *
 * Choosing a folder opens it: there is no Scan Folder step. A folder is opened from the Folders tab, its `?path=` address, Back
 * or Forward (web/tagpup/folder.js openFolder); the path box and Browse of Organize's pane went with cut 1-4 of
 * docs/plans/workbench-cut-1-tree-lists-the-disk.md. Where you are is said by the head every view has (#library-strip): the
 * folder's own name, its whole path to hover for, and the window's title, which is what you see when the window is not focused.
 * A folder the disk refuses -- a share that does not answer -- is said in the head, never shown as an empty folder.
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, openFolder } from "./harness.mjs";

const FOLDER = "D:/Photos/Cross Country/2026-09-16 - FW XC at Gull Point";

function server() {
  return new FakeServer()
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/autocomplete-folder", [])
    .on("/api/folder/scan", [
      photoRecord({ filename: "a.jpg" }),
      photoRecord({ filename: "b.jpg" }),
    ]);
}

const load = (t, search = "") =>
  loadApp("tagpup", { t, url: `http://localhost:8090/photo_index/${search}`, server: server() });

const scans = (ctx) => ctx.server.urls().filter((u) => u.includes("/api/folder/scan")).length;

describe("choosing a folder opens it", () => {
  test("opening it scans it, without a further click, and writes nothing", async (t) => {
    const ctx = await load(t);
    await openFolder(ctx, FOLDER);
    assert.equal(scans(ctx), 1, "choosing a folder did not open it");
    assert.equal(ctx.document.querySelectorAll("li[data-path]").length, 2);
    assert.equal(ctx.server.calls.filter((c) => c.method === "POST").length, 0, "opening a folder wrote something");
  });

  test("its address opens it: a reload or a bookmark", async (t) => {
    const ctx = await load(t, `?path=${encodeURIComponent(FOLDER)}`);
    await flush(ctx.window, 6);
    assert.equal(scans(ctx), 1, "the address did not open the folder");
    assert.equal(ctx.document.getElementById("library-strip-source").textContent, "2026-09-16 - FW XC at Gull Point");
  });

  test("no folder named does nothing rather than erroring", async (t) => {
    const ctx = await load(t);
    await openFolder(ctx, "");
    assert.equal(scans(ctx), 0);
  });

  test("the folder open, by any spelling, is not read again for nothing", async (t) => {
    const ctx = await load(t);
    await openFolder(ctx, FOLDER);
    await openFolder(ctx, FOLDER);
    await openFolder(ctx, FOLDER + "/");
    assert.equal(scans(ctx), 1, "the open folder was scanned again for nothing");
  });

  test("choosing a different folder does open it", async (t) => {
    const ctx = await load(t);
    await openFolder(ctx, FOLDER);
    await openFolder(ctx, "D:/Photos/Cross Country/2026-09-12 - Cedar Hollow");
    assert.equal(scans(ctx), 2, "a different folder was not opened");
  });
});

describe("the head says which folder is open", () => {
  test("the folder's own name, its whole path to hover for, and the window's title", async (t) => {
    const ctx = await load(t);
    const strip = ctx.document.getElementById("library-strip");
    assert.ok(strip.classList.contains("hidden"), "a head was shown before a folder is open");
    await openFolder(ctx, FOLDER);
    const name = ctx.document.getElementById("library-strip-source");
    assert.ok(!strip.classList.contains("hidden"), "the head stayed hidden");
    assert.equal(name.textContent, "2026-09-16 - FW XC at Gull Point");
    assert.equal(name.title, FOLDER);
    assert.equal(ctx.document.getElementById("library-strip-total").textContent, "2 photos");
    // What you see in the taskbar with several folders open at once.
    assert.match(ctx.document.title, /2026-09-16 - FW XC at Gull Point/);
  });

  test("a share that does not answer is said in the head, never shown as an empty folder; Refresh asks again", async (t) => {
    const ctx = await load(t);
    const away = "The network share is not answering. Try again.";
    ctx.server.first("/api/folder/scan", { success: false, error: away }, { status: 503 });
    await openFolder(ctx, FOLDER);
    const status = ctx.document.getElementById("library-strip-status");
    assert.ok(!ctx.document.getElementById("library-strip").classList.contains("hidden"));
    assert.equal(status.textContent, `Could not open 2026-09-16 - FW XC at Gull Point: ${away}`);
    assert.ok(status.classList.contains("library-strip-problem"));
    assert.equal(ctx.document.querySelectorAll("li[data-path]").length, 0);
    ctx.server.routes.shift();   // the share answers again
    ctx.document.getElementById("btn-library-refresh").click();
    await flush(ctx.window, 6);
    assert.equal(scans(ctx), 2, "Refresh did not ask the disk again");
    assert.equal(status.textContent, "");
    assert.equal(ctx.document.querySelectorAll("li[data-path]").length, 2);
  });
});

describe("the heavier work is labelled as heavier", () => {
  test("Suggest Tags now says what it starts", async (t) => {
    // "Suggest Tags" reads like a menu item; it runs CLIP over every photo in the
    // folder and takes minutes. The name should set that expectation.
    const ctx = await load(t);
    const button = ctx.document.getElementById("btn-suggest-tags");
    assert.match(button.textContent, /Start Photo Analysis/);
  });
});
