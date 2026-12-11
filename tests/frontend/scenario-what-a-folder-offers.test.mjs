/**
 * Owner scenario (V32): a folder opened from the disk -- or a view of the library -- offers each verb from one table
 * (web/tagpup/verbs.js, docs/plans/workbench-cut-2-every-verb.md): on, off saying why, or off with the head's one Add to
 * the library beside it. In a folder the library does not hold, Smart Rename, Time shift and Show in library are on (they
 * write the files, or open the view), and what needs a row of the library's -- naming faces -- is off with
 * "Needs the folder in ridge-track" and Add. The page stands where state.scannedFolder and the membership reply put it, never
 * where an answer about a folder left behind would (#4051).
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, click, openFolder, pageExports, closeAllApps, SAVE, saved } from "./harness.mjs";

afterEach(() => closeAllApps());

const FOLDER = "D:/Trips/2019/Lighthouse";
const OTHER = "D:/Trips/2020/Harbour";
const NOT_HELD = { library: "ridge-track", folder: FOLDER, photos: 2, photos_held: 0, photos_not_held: 2, folders_not_held: 1,
  first_not_held: FOLDER, ignored: false, mark: "disk_only", suggest_looks: true };
const HELD = { ...NOT_HELD, photos_held: 2, photos_not_held: 0, folders_not_held: 0, first_not_held: null, mark: "held", suggest_looks: false };

function server(membership) {
  return new FakeServer()
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/taxonomy/create", { success: true })
    .on("/api/databases", { databases: ["ridge-track", "photo_index"] })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/membership", membership)
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on(SAVE, saved())
    .on("/api/folder/scan", (url) => {
      const folder = decodeURIComponent(url.split("path=")[1] || "").split("&")[0];
      return [photoRecord({ path: `${folder}/a.jpg`, filename: "a.jpg" }),
        photoRecord({ path: `${folder}/b.jpg`, filename: "b.jpg" })];
    });
}

async function open(t, membership, folder = FOLDER) {
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/ridge-track/", server: server(membership) });
  ctx.$ = (id) => ctx.document.getElementById(id);
  await openFolder(ctx, folder);
  await flush(ctx.window, 6);
  return ctx;
}

const shown = (el) => !el.classList.contains("hidden");

describe("a folder the library does not hold", () => {
  test("Smart Rename, Time shift and Show in library are on; naming faces is held back, with Add in the head", async (t) => {
    const ctx = await open(t, NOT_HELD);
    for (const id of ["btn-toggle-rename", "btn-toggle-timeshift", "btn-show-in-library"]) {
      assert.ok(shown(ctx.$(id)) && !ctx.$(id).disabled, `${id} is not on`);
    }
    assert.ok(shown(ctx.$("btn-add-open-folder")), "no Add beside it");
    assert.equal(ctx.$("btn-add-open-folder").textContent, "Add to ridge-track");
    assert.ok(ctx.$("faces-strip").classList.contains("verb-held-back"), "the faces strip is not held back");
  });

  test("Add, and the folder is the library's: every verb is on and no Add is left", async (t) => {
    const ctx = await open(t, NOT_HELD);
    ctx.server.on("/api/folder/add", { success: true, added: 1, queued: [FOLDER], already_queued: [], invalid: [], pending: 1 });
    click(ctx.window, ctx.$("btn-add-open-folder"));
    await flush(ctx.window);
    click(ctx.window, ctx.$("btn-add-folder"));
    await flush(ctx.window, 8);
    assert.ok(!shown(ctx.$("btn-add-open-folder")), "Add is still offered");
    assert.ok(!ctx.$("faces-strip").classList.contains("verb-held-back"));
  });
});

describe("a folder the library holds", () => {
  test("offers every verb, and no Add", async (t) => {
    const ctx = await open(t, HELD);
    for (const id of ["btn-toggle-rename", "btn-toggle-timeshift", "btn-show-in-library"]) {
      assert.ok(shown(ctx.$(id)) && !ctx.$(id).disabled, `${id} is not on`);
    }
    assert.ok(!shown(ctx.$("btn-add-open-folder")));
    assert.ok(!ctx.$("faces-strip").classList.contains("verb-held-back"));
    assert.equal(ctx.$("library-strip-status").textContent, "");
  });
});

describe("is the folder the library's: the membership reply's mark (#4049)", () => {
  // A year folder of held event folders with one new one copied in: the server counts photos not held under it, and marks the
  // folder by what the library holds of it -- new_files for one it holds photos in, disk_only for one it holds none in directly
  // (photo_index: 50 such folders above held ones, 2026-12-08), photos_held saying what it holds under it.
  const MOSTLY = { ...NOT_HELD, photos: 41, photos_held: 40, photos_not_held: 1 };
  for (const [what, found] of [["new_files", { ...MOSTLY, mark: "new_files" }],
    ["disk_only with held folders under it", { ...MOSTLY, mark: "disk_only", suggest_looks: true }],
    ["indexing", { ...NOT_HELD, mark: "indexing" }], ["queued", { ...NOT_HELD, mark: "queued" }]]) {
    test(`a folder marked ${what} is never said "Not in", and its verbs are on`, async (t) => {
      const ctx = await open(t, found);
      assert.ok(!ctx.document.body.classList.contains("just-looking"), "it is looked at");
      assert.doesNotMatch(ctx.$("library-strip-status").textContent, /Not in/);
      assert.ok(!ctx.$("faces-strip").classList.contains("verb-held-back"));
    });
  }

  test("a tag typed on a photo of a folder the library holds most of reaches the library's tag tree", async (t) => {
    const ctx = await open(t, { ...MOSTLY, mark: "new_files" });
    click(ctx.window, ctx.document.querySelectorAll(".photo-item-file")[0]);
    await flush(ctx.window, 6);
    ctx.$("input-add-tag").value = "Trips/Lighthouse";
    click(ctx.window, ctx.$("btn-save-details"));
    await flush(ctx.window, 10);
    const created = ctx.server.calls.filter((c) => c.method === "POST" && c.url.includes("/api/taxonomy/create"));
    assert.ok(created.length > 0, "the tag tree was skipped as if the folder were looked at");
  });

  test("a share that could not be checked is not said \"Not in\": the head says why, and offers no Add", async (t) => {
    const ctx = await open(t, { folder: FOLDER, could_not_check: true, why: "the network share is away" });
    assert.ok(!ctx.document.body.classList.contains("just-looking"));
    assert.equal(ctx.$("library-strip-status").textContent,
      "Could not check what ridge-track holds of this folder: the network share is away.");
    assert.ok(!shown(ctx.$("btn-add-open-folder")));
  });

  test("a folder the library holds none of, nothing under it either, is looked at", async (t) => {
    const ctx = await open(t, NOT_HELD);
    assert.ok(ctx.document.body.classList.contains("just-looking"));
    assert.match(ctx.$("library-strip-status").textContent, /^Not in ridge-track: /);
  });
});

describe("one Add", () => {
  test("the page has one Add to the library, in the head, and one line saying what the library holds", async (t) => {
    const ctx = await open(t, NOT_HELD);
    assert.equal(ctx.document.querySelectorAll("#moves-banner, #btn-moves-add").length, 0, "a second Add is back");
    assert.ok(ctx.$("library-strip").contains(ctx.$("btn-add-open-folder")), "the Add is not the head's");
  });
});

describe("an answer about a folder left behind", () => {
  test("is not taken for the folder open: its verbs are the open folder's", async (t) => {
    let answerFirst = null;
    const membership = (url) => (url.includes(encodeURIComponent(FOLDER))
      ? new Promise((resolve) => { answerFirst = () => resolve(NOT_HELD); })
      : { ...HELD, folder: OTHER });
    const ctx = await open(t, membership);
    await openFolder(ctx, OTHER);
    await flush(ctx.window, 6);
    assert.ok(answerFirst, "the first folder was never asked about");
    answerFirst();
    await flush(ctx.window, 6);
    assert.ok(!ctx.$("faces-strip").classList.contains("verb-held-back"), "the first folder's answer held the faces strip back in the second");
    assert.ok(!shown(ctx.$("btn-add-open-folder")), "the first folder's answer offered Add in the second");
    assert.ok(!ctx.document.body.classList.contains("just-looking"));
  });
});

describe("a second folder read while the first is open", () => {
  test("the head names the folder being read, not the one still open (#4051)", async (t) => {
    const ctx = await open(t, HELD);
    ctx.server.first("/api/folder/scan", () => new Promise(() => {}));
    await openFolder(ctx, OTHER);
    assert.equal(ctx.$("library-strip-status").textContent, "Reading the folder from the disk...");
    assert.equal(ctx.$("library-strip-source").textContent, "Harbour");
  });
});

describe("a Refresh of the folder open", () => {
  test("keeps what the library said of it while the new answer is out (#4127)", async (t) => {
    let asked = 0, answer = null;
    const membership = () => (++asked === 1 ? NOT_HELD : new Promise((resolve) => { answer = () => resolve(NOT_HELD); }));
    const ctx = await open(t, membership);
    const said = ctx.$("library-strip-status").textContent;
    pageExports(ctx.window, "web/tagpup/folder.js").scanFolder(true);   // Refresh
    await flush(ctx.window, 6);
    assert.ok(answer, "the refresh never asked again");
    assert.equal(ctx.$("library-strip-status").textContent, said, "the folder looked at was forgotten while it was asked");
    answer();
    await flush(ctx.window, 6);
    assert.equal(ctx.$("library-strip-status").textContent, said);
  });
});
