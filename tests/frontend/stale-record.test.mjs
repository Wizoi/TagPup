/**
 * A save names the file it was built from, a refusal reads the photo again, and a bulk write names itself
 * (findings #533, #535, #536; docs/ARCHITECTURE.md, phase 9b-2).
 *
 * The panel sends a photo's WHOLE tag list. If another program changed the file since the page read it, that list
 * would write over what the file now holds, so every save sends the stamp (modified time, size) of the record it
 * was built from and the server refuses (409, changed_on_disk) when the file differs. What the page then does:
 * reads the photo again, says so, and writes nothing -- no silent overwrite, no silent merge.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { editReply } from "./view-page.mjs";
import { pressCtrlZ, loadApp, FakeServer, nowOfQueue, photoRecord, flush, click, openFolder, closeAllApps, pageExports, SAVE, saveCalls, lastSave, saved,
  changedOnDisk, TAGS, tagFiles, answerDialogs } from "./harness.mjs";

afterEach(() => closeAllApps());

const FOLDER = "D:\\Library\\2020";
const wait = (window, ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

/** A folder's page server; `save` answers a save (SAVE: saved, changedOnDisk), `extra` other routes by URL. */
function folderServer(extra = {}, save = saved()) {
  const records = [
    photoRecord({ filename: "a.jpg", path: `${FOLDER}\\a.jpg`, mtime: 1700000000.5, size: 2048, tags: ["Trips/Coast"] }),
    photoRecord({ filename: "b.jpg", path: `${FOLDER}\\b.jpg`, mtime: 1700000100.5, size: 4096, tags: ["Activity/Sailing"] }),
  ];
  const server = new FakeServer()
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/folder/scan", () => server.scanned.map((r) => ({ ...r })));
  server.scanned = records;
  Object.entries(extra).forEach(([match, body]) => server.on(match, body));
  server.on(SAVE, save);
  return server;
}

async function openPhoto(ctx, name) {
  ctx.document.querySelector(`#photo-list li[data-path="${FOLDER.replace(/\\/g, "\\\\")}\\\\${name}"]`).click();
  await flush(ctx.window, 6);
}

async function folderPage(t, server) {
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/", server });
  // A selection edit's question is the page's own (bulk-edit.js): its words kept, answered `ctx.answer`.
  answerDialogs(ctx, ({ kind, message }) => {
    if (kind === "say") ctx.alerts.push(message);
    if (kind !== "ask") return true;
    ctx.confirms.push(message);
    return ctx.answer;
  });
  ctx.alerts = [];
  ctx.confirms = [];
  ctx.answer = true;
  await openFolder(ctx, FOLDER);
  return ctx;
}

describe("a save names the stamp of the record it was built from", () => {
  test("adding a tag sends the photo's modified time and size", async (t) => {
    const server = folderServer({}, saved({ mtime: 1700000500.5, size: 2100 }));
    const ctx = await folderPage(t, server);
    await openPhoto(ctx, "a.jpg");
    ctx.document.getElementById("input-add-tag").value = "Trips/Lakes";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await flush(ctx.window, 8);
    assert.deepEqual(lastSave(server).stamp, { mtime: 1700000500.5 - 500, size: 2048 });
  });

  test("after a save the record has the file's new stamp, and the next save names that", async (t) => {
    const server = folderServer({}, saved({ mtime: 1700000500.5, size: 2100 }));
    const ctx = await folderPage(t, server);
    await openPhoto(ctx, "a.jpg");
    ctx.document.getElementById("input-add-tag").value = "Trips/Lakes";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await flush(ctx.window, 8);
    ctx.document.getElementById("input-add-tag").value = "Trips/Harbour";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await flush(ctx.window, 8);
    assert.deepEqual(lastSave(server).stamp, { mtime: 1700000500.5, size: 2100 });
  });
});

describe("a save names what the page read, and an undo keeps the record current (#549, #551, #552)", () => {
  test("a save sends the tags and caption as the record read them", async (t) => {
    const server = folderServer({}, saved({ mtime: 1700000500.5, size: 2100, base: { tags: ["Trips/Coast", "Trips/Lakes"], title: "" } }));
    const ctx = await folderPage(t, server);
    await openPhoto(ctx, "a.jpg");
    ctx.document.getElementById("input-add-tag").value = "Trips/Lakes";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await flush(ctx.window, 8);
    assert.deepEqual(lastSave(server).base, { tags: ["Trips/Coast"], title: "" });
    ctx.document.getElementById("input-add-tag").value = "Trips/Harbour";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await flush(ctx.window, 8);
    assert.deepEqual(lastSave(server).base, { tags: ["Trips/Coast", "Trips/Lakes"], title: "" },
      "the next save names the file as the last reply said it was left");
  });

  test("carry forward, then undo, then a tag: the folder read again after the undo is the next save's, no refusal", async (t) => {
    const server = folderServer({}, saved({ mtime: 1700000500.5, size: 2100, base: { tags: ["Activity/Sailing", "Trips/Coast"], title: "" } }));
    // The journal's undo of the copy's change takes Trips/Coast off again, the file's stamp a second later; the page
    // reads the folder again (undo.js), and the next save is built from that read.
    server.on(/\/api\/history\/\d+\/undo/, (u, body) => ({ success: true, refused: null, changed: body.apply ? 1 : 0, errors: [] }));
    const ctx = await folderPage(t, server);
    await openPhoto(ctx, "b.jpg");
    click(ctx.window, ctx.document.getElementById("btn-carry-forward"));
    await flush(ctx.window, 10);
    assert.ok(lastSave(server), "carried");
    server.scanned = [server.scanned[0], { ...server.scanned[1], tags: ["Activity/Sailing"], mtime: 1700000501.5, size: 2100 }];
    pressCtrlZ(ctx);
    await flush(ctx.window, 10);
    ctx.document.getElementById("input-add-tag").value = "Trips/Lakes";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await flush(ctx.window, 10);
    const sent = lastSave(server);
    assert.deepEqual(sent.stamp, { mtime: 1700000501.5, size: 2100 });
    assert.deepEqual(sent.base.tags, ["Activity/Sailing"]);
  });

  test("a photo ExifTool could not read is not saved from, and nothing is sent", async (t) => {
    const server = folderServer();
    server.scanned = [{ ...server.scanned[0], tags: [], unreadable: true, read_error: "File is empty" }, server.scanned[1]];
    const ctx = await folderPage(t, server);
    await openPhoto(ctx, "a.jpg");
    ctx.document.getElementById("input-add-tag").value = "Trips/Lakes";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await flush(ctx.window, 8);
    assert.equal(saveCalls(server).length, 0);
    assert.match(ctx.document.getElementById("status-text").textContent, /could not be read just now: reopen it/);
  });
});

describe("in a view of the library", () => {
  const ID = 4242;
  const record = (extra = {}) => photoRecord({
    id: ID, filename: "v.jpg", path: "D:\\Library\\Photos\\v.jpg", tags: ["Trips/Coast"], mtime: 1700000000.5, size: 2048,
    taken: "2020:01:01 10:00:00", ...extra,
  });

  async function view(t, { photo, save = saved({ mtime: 1700000600.5, size: 2200 }) } = {}) {
    const server = folderServer({}, save);
    const state = { photo: photo || record() };
    server
      .on("/api/library/ids", { total: 1, ids: [ID], complete: true })
      .on("/api/library/cards", { cards: [{ id: ID, name: "v.jpg", path: state.photo.path, taken: "2020:01:01 10:00:00",
        thumb: `/api/photo-thumb?id=${ID}&v=1700000000.5` }] })
      .on("/api/library/photo", () => ({ photo: state.photo }));
    const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/?view=all", server });
    ctx.state = state;
    ctx.server = server;
    await wait(ctx.window, 200);
    await flush(ctx.window, 6);
    return ctx;
  }

  test("a refusal reads the photo again from the library and shows what the file holds", async (t) => {
    const ctx = await view(t, { save: changedOnDisk() });
    ctx.document.querySelector(".btn-thumbnail-detail").click();
    await wait(ctx.window, 80);
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/library/photo")).length, 1);
    ctx.state.photo = record({ tags: ["Trips/Coast", "Trips/Lakes"], mtime: 1700009000.5, size: 3000 });   // changed under the page
    ctx.document.getElementById("input-add-tag").value = "Activity/Sailing";
    click(ctx.window, ctx.document.getElementById("btn-add-tag"));
    await wait(ctx.window, 120);
    // Read again twice: once to send it once more (refused again: the server compares what the page read, V33), once to show it.
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/library/photo")).length, 3, "read again");
    const saves = saveCalls(ctx.server).map((call) => call.body);
    assert.equal(saves.length, 2, "sent once more, never a third time");
    assert.match(ctx.document.getElementById("status-text").textContent, /changed on disk/);
    assert.match(ctx.document.getElementById("detail-tags").textContent, /Trips\/Lakes/, "the panel shows the file's tags now");
    assert.equal(saves[0].stamp.size, 2048, "the refused save named the stamp it was built from");
    assert.deepEqual(saves[1].base.tags, ["Trips/Coast"], "the second named what the page read");
  });

});

describe("a bulk write from a selection names itself", () => {
  async function selectionOf(t, count) {
    const records = Array.from({ length: count }, (_, i) => photoRecord({ filename: `IMG_${i}.jpg`, path: `${FOLDER}\\IMG_${i}.jpg` }));
    const server = folderServer().on(TAGS, tagFiles(records))
      .on("/api/library/bulk-edit", (url, body) => editReply({ total: body.selection.paths.length, requested: body.selection.paths.length,
        changed: body.selection.paths.length }));
    server.scanned = records;
    const ctx = await folderPage(t, server);
    ctx.document.getElementById("select-all-thumbnails").click();
    await flush(ctx.window, 4);
    ctx.document.getElementById("bulk-add-tags-input").value = "Trips/Lighthouse";
    return ctx;
  }
  // A folder's selection is the library's bulk edit, by path (bulk-edit.js): never the photo write queue's.
  const bulkCalls = (ctx) => ctx.server.calls.filter((c) => c.url.includes("/api/library/bulk-edit")).length;
  const asked = (ctx) => ctx.confirms.filter((m) => /Lighthouse/.test(m));

  test("a selection of 300 asks 'Add Trips/Lighthouse to 300 photos?' and writes only on yes", async (t) => {
    const ctx = await selectionOf(t, 300);
    ctx.answer = false;
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-tags"));
    await flush(ctx.window, 8);
    assert.equal(asked(ctx).length, 1);
    assert.match(asked(ctx)[0], /^Add Trips\/Lighthouse to 300 photos\? This changes the photo files/);
    assert.equal(bulkCalls(ctx), 0);
    ctx.answer = true;
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-tags"));
    await flush(ctx.window, 8);
    assert.equal(bulkCalls(ctx), 1, "nothing was written on yes, or more than once");
    assert.equal(ctx.server.calls.filter((c) => TAGS(c.url, c.body)).length, 0, "a selection's edit went through the photo queue");
  });

  test("a selection of two is asked about too: every selection asks (plan workbench-cut-4)", async (t) => {
    const ctx = await selectionOf(t, 2);
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-tags"));
    await flush(ctx.window, 8);
    assert.equal(asked(ctx).length, 1);
    assert.match(asked(ctx)[0], /^Add Trips\/Lighthouse to 2 photos\?/);
    assert.equal(bulkCalls(ctx), 1, "nothing was written");
  });

  test("a selection over 5,000 is refused with the sentence and nothing is sent", async (t) => {
    const ctx = await selectionOf(t, 5001);
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-tags"));
    await flush(ctx.window, 8);
    assert.ok(ctx.alerts.some((m) => /Select up to 5,000 photos at a time \(5,001 are selected\)/.test(m)));
    assert.equal(bulkCalls(ctx), 0);
  });
});

describe("a bulk write refused or cancelled makes no tree node (#554)", () => {
  const taxonomyWrites = (ctx) => ctx.server.calls.filter((c) => c.method === "POST" && c.url.includes("/api/taxonomy/"));
  async function many(t, count) {
    const records = Array.from({ length: count }, (_, i) => photoRecord({ filename: `IMG_${i}.jpg`, path: `${FOLDER}\\IMG_${i}.jpg` }));
    const server = folderServer().on(TAGS, tagFiles(records));
    server.scanned = records;
    const ctx = await folderPage(t, server);
    ctx.document.getElementById("select-all-thumbnails").click();
    await flush(ctx.window, 4);
    return ctx;
  }

  test("over 5,000: refused before the new person or tag is resolved", async (t) => {
    const ctx = await many(t, 5001);
    ctx.document.getElementById("bulk-add-tags-input").value = "Brand/New Tag";
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-tags"));
    // The second press is a task of its own, as the owner's is: the first's refusal has let go of the bulk edit's hold by then.
    await flush(ctx.window, 2);
    ctx.document.getElementById("bulk-add-people-input").value = "Fictional Newcomer";
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-people"));
    await flush(ctx.window, 10);
    assert.deepEqual(taxonomyWrites(ctx), []);
    assert.ok(ctx.alerts.length >= 2);
  });

  test("cancelled at the question: nothing is created", async (t) => {
    const ctx = await many(t, 300);
    ctx.answer = false;
    ctx.document.getElementById("bulk-add-tags-input").value = "Brand/New Tag";
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-tags"));
    ctx.document.getElementById("bulk-add-people-input").value = "Fictional Newcomer";
    click(ctx.window, ctx.document.getElementById("btn-bulk-add-people"));
    await flush(ctx.window, 10);
    assert.deepEqual(taxonomyWrites(ctx), []);
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("photos/write")).length, 0);
  });
});

describe("a late reply about the folder after a view opened", () => {
  test("the queue's reply shows the library's index over the view, and nothing of the folder's", async (t) => {
    // The library's queue is the library's, not the folder's: a view shows its indexes too (#3408), and the folder left
    // behind gives Suggest's bar no progress to carry.
    const server = folderServer();
    let release;
    server.first("/api/activity/now", nowOfQueue(() => new Promise((resolve) => {
      release = () => resolve({ active: [{ folder: "D:\\Library\\2020", name: "2020", percent: 40, message: "Indexing..." }],
        queued: [] });
    })));
    const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/?path=D%3A%5CLibrary%5C2020", server });
    server.on("/api/library/ids", { total: 0, ids: [], complete: true });
    pageExports(ctx.window, "web/tagpup/library-view.js").openLibraryView({ kind: "all" });
    await flush(ctx.window, 6);
    release();
    await flush(ctx.window, 6);
    const followed = pageExports(ctx.window, "web/tagpup/state.js").state.indexFollow.known;
    assert.deepEqual([...followed.values()], ["D:\\Library\\2020"], "the library's index over the view is not followed");
    assert.ok(ctx.document.getElementById("suggest-progress-container").classList.contains("hidden"));
    assert.equal(pageExports(ctx.window, "web/tagpup/suggestions.js").indexPercent(), null);
  });
});
