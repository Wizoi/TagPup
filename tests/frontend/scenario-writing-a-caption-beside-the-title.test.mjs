/**
 * Scenario F16: somebody writes a photo's caption, the longer text beside its title (web/tagpup/caption-box.js;
 * docs/plans/photo-caption-field.md, cut 3; DECISIONS 2026-12-04, THE CAPTION FIELD).
 *
 * A photo holding a caption opens its box and shows it, and is not an edit -- its caption stored with CRLF either (#3720);
 * edited, its Save writes the caption typed, and the title typed with it, naming the caption the page read exactly as its
 * record holds it, and an undo on the History page shows both back when the page is shown again (the title showed the one saved, an unsaved edit), in a
 * library view too (its photo was not read again). A titled photo with none: the pencil opens the box, Enter is a new line, the pencil
 * does not close over the text however fast it is pressed, and Ctrl+S writes it. An untitled photo's caption waits for a
 * title (#3732), the same save giving both, and a title is not cleared under a caption, in the panel or on a card, in
 * the server's words (save_replies.json `caption_needs_title`, `title_under_caption`). Moving off with a caption typed
 * asks; a save refused as changed on disk keeps the text typed; a clip's box is inert; a refresh bringing a caption opens
 * the box without taking the title being typed, and a caption or a title typed while a save that renames the photo
 * (Smart Rename) is out is kept, its box open, its Save offered. The saves' replies are the real entry point's (harness.mjs saved,
 * changedOnDisk: fixtures/save_replies.json).
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import {
  CLIP_WRITES, FakeServer, SAVE_REPLIES, changedOnDisk, click, closeAllApps, flush, lastSave, loadApp, openFolder,
  pageExports, photoRecord, saveCalls, saved, answerDialogs, LEAVE_OPEN,
} from "./harness.mjs";

const FOLDER = "D:\\Library\\2020";
const STORED = "Gulls over the slipway\r\nat low tide";   // as the file holds it: a CRLF (photo_index holds one so, #3720)
// The server's sentences of its two refusals (tagging.CAPTION_NEEDS_TITLE, TITLE_UNDER_CAPTION), as its route says them.
const NEEDS_TITLE = SAVE_REPLIES.caption_needs_title.error;
const UNDER_CAPTION = SAVE_REPLIES.title_under_caption.error;

const captioned = () => photoRecord({ filename: "a.jpg", title: "Harbour Day", caption: STORED });
const titled = () => photoRecord({ filename: "b.jpg", title: "Start line" });
const untitled = () => photoRecord({ filename: "c.jpg" });

afterEach(() => closeAllApps());

/** The History page answering one change, 12, a `save photo`, and its undo. */
function historyOfOneSave(server) {
  return server
    .on("/api/history/12/undo", () => ({ success: true, dry_run: false, change: 12, attempted: 1, changed: 1, refused: null,
                                       errors: [], differences: [] }))
    .on("/api/history", { library: "photo_index", changes: [{ id: 12, operation: "save photo", status: "applied",
      created: "2026-12-04 10:00:00", applied: "2026-12-04 10:00:01", undone: null, summary: {}, rows: {}, files: {},
      undoable: true }] });
}

/** Change 12 undone on the History page in this browser (its tab, its cookies), then the page shown again. */
async function undoFromHistory(ctx, t) {
  const history = await loadApp("workbench", { t, url: "http://localhost:8090/photo_index/workbench/#history", server: ctx.server,
                                               cookieJar: ctx.dom.cookieJar });
  await flush(history.window, 6);
  const undo = () => history.document.querySelector('.history-undo[data-change="12"]');
  click(history.window, undo());
  await flush(history.window, 6);
  click(history.window, undo());
  await flush(history.window, 12);
  ctx.document.dispatchEvent(new ctx.window.Event("visibilitychange"));
  await flush(ctx.window, 12);
}

/** The page on a folder of `records` (`scan.records` may be changed later: the next scan answers it), alerts kept. */
async function page(t, records, routes = () => {}) {
  const scan = { records };
  const server = new FakeServer();
  routes(server);
  server
    .on("/api/apps", { this: "tagpup", apps: {} })
    .on("/api/taxonomy/tree", [])
    .on("/api/people", [])
    .on("/api/tags", [])
    .on("/api/databases", { databases: ["photo_index"] })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", () => scan.records.map((record) => ({ ...record })))
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 });
  const ctx = await loadApp("tagpup", { t, server });
  ctx.alerts = [];
  answerDialogs(ctx, (q) => { if (q.kind === "say") ctx.alerts.push(q.message); return q.kind === "say" ? true : LEAVE_OPEN; });
  await openFolder(ctx, FOLDER, { settle: 8 });
  return Object.assign(ctx, { server, scan, el: (id) => ctx.document.getElementById(id) });
}

async function openPhoto(ctx, filename) {
  const row = [...ctx.document.querySelectorAll("li[data-path]")].find((li) => li.dataset.path.endsWith(`\\${filename}`));
  click(ctx.window, row);
  await flush(ctx.window, 8);
}

async function type(ctx, id, text) {
  const box = ctx.el(id);
  box.focus();
  box.value = text;
  box.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
  await flush(ctx.window, 2);
}

function key(ctx, target, name, extra = {}) {
  return target.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true, ...extra }));
}

const open = (ctx) => !ctx.el("caption-edit-group").classList.contains("hidden");
const lf = (text) => text.replace(/\r\n?/g, "\n");
const unsaved = (ctx) => !ctx.el("btn-save-details").disabled;
const note = (ctx) => (ctx.el("caption-note").classList.contains("hidden") ? "" : ctx.el("caption-note").textContent);

describe("Scenario F16: a caption beside the title", () => {
  test("a photo's caption opens its box and is no edit (CRLF too); edited and saved it names the caption read; undone, it shows again", async (t) => {
    const ctx = await page(t, [captioned(), titled()], historyOfOneSave);
    ctx.server.on((url, body) => url.includes("/api/photos/write") && body && body.op === "set", saved());
    await openPhoto(ctx, "a.jpg");
    assert.ok(open(ctx), "the box of a photo holding a caption is closed");
    assert.equal(ctx.el("btn-edit-caption").getAttribute("aria-expanded"), "true");
    assert.equal(lf(ctx.el("input-photo-caption").value), lf(STORED));
    assert.ok(!unsaved(ctx), "a caption stored with CRLF is an unsaved edit (#3720)");
    assert.notEqual(ctx.document.activeElement, ctx.el("input-photo-caption"), "the box opening took the caret");

    // Moving on asks nothing; a photo with no caption closes the box, and coming back opens it.
    key(ctx, ctx.document.body, "ArrowDown");
    await flush(ctx.window, 8);
    assert.equal(ctx.document.querySelector(".unsaved-edits-modal.active"), null, "asked to save a caption not edited");
    assert.ok(!open(ctx), "the box stayed open on a photo with no caption");
    key(ctx, ctx.document.body, "ArrowUp");
    await flush(ctx.window, 8);
    assert.ok(open(ctx));

    await type(ctx, "input-photo-caption", "Gulls over the slipway\nat high tide  ");
    await type(ctx, "input-photo-title", "Harbour Night");
    assert.ok(unsaved(ctx));
    click(ctx.window, ctx.el("btn-save-caption"));
    await flush(ctx.window, 10);
    const sent = lastSave(ctx.server);
    assert.equal(sent.caption, "Gulls over the slipway\nat high tide");
    assert.equal(sent.base.caption, STORED, "the base is not the caption exactly as the record holds it");
    assert.equal(sent.title, "Harbour Night", "the title typed with the caption is not its save's");
    assert.ok(!unsaved(ctx), "the caption saved is still an edit");

    // Undone from History: the folder is read again, holding the caption as it was, and the box shows it.
    ctx.scan.records = [captioned(), titled()];
    await undoFromHistory(ctx, t);
    assert.equal(lf(ctx.el("input-photo-caption").value), lf(STORED), "the undone caption is not shown");
    assert.equal(ctx.el("input-photo-title").value, "Harbour Day", "the undone title is not shown");
    assert.ok(!unsaved(ctx), "the caption undone shows as an unsaved edit");
  });

  test("in a library view, a caption saved and undone from History shows the photo's own again, no unsaved edit", async (t) => {
    const library = { record: { ...captioned(), id: 41 } };
    const server = historyOfOneSave(new FakeServer())
      .on("/api/apps", { this: "tagpup", apps: {} })
      .on("/api/taxonomy/tree", [])
      .on("/api/people", [])
      .on("/api/tags", [])
      .on("/api/databases", { databases: ["photo_index"] })
      .on("/api/folder/suggest-status", { status: "idle" })
      .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
      .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
      .on("/api/library/ids", { total: 1, ids: [41], complete: true })
      .on("/api/library/cards", () => ({ cards: [{ id: 41, name: "a.jpg", path: library.record.path, taken: null,
        title: library.record.title, thumb: `/api/photo-thumb?id=41&v=${library.record.mtime}` }] }))
      .on("/api/library/photo", () => ({ photo: { ...library.record } }))
      .on((url, body) => url.includes("/api/photos/write") && body && body.op === "set", saved());
    const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/?view=all", server });
    Object.assign(ctx, { server, el: (id) => ctx.document.getElementById(id) });
    for (let turn = 0; turn < 40 && !ctx.document.querySelector(".btn-thumbnail-detail"); turn += 1) await flush(ctx.window, 4);
    click(ctx.window, ctx.document.querySelector(".btn-thumbnail-detail"));
    for (let turn = 0; turn < 40 && !open(ctx); turn += 1) await flush(ctx.window, 4);
    assert.equal(lf(ctx.el("input-photo-caption").value), lf(STORED), "the view's photo is not shown");

    await type(ctx, "input-photo-caption", "Gulls at high tide");
    click(ctx.window, ctx.el("btn-save-caption"));
    await flush(ctx.window, 10);
    assert.equal(lastSave(ctx.server).caption, "Gulls at high tide");
    assert.ok(!unsaved(ctx), "the caption saved is still an edit");

    // Undone: the library holds the photo as it was before the save, at a stamp of its own.
    library.record = { ...captioned(), id: 41, mtime: 1600000300 };
    await undoFromHistory(ctx, t);
    assert.equal(lf(ctx.el("input-photo-caption").value), lf(STORED), "the undone caption is not shown");
    assert.ok(!unsaved(ctx), "the caption undone shows as an unsaved edit");
  });

  test("a titled photo's caption: the pencil opens it, Enter is a new line, the pencil keeps typed text open, Ctrl+S writes it", async (t) => {
    const ctx = await page(t, [titled()]);
    ctx.server.on((url, body) => url.includes("/api/photos/write") && body && body.op === "set", saved());
    await openPhoto(ctx, "b.jpg");
    assert.ok(!open(ctx), "the box is open on a photo with no caption");
    click(ctx.window, ctx.el("btn-edit-caption"));
    assert.ok(open(ctx));
    assert.equal(ctx.document.activeElement, ctx.el("input-photo-caption"));

    await type(ctx, "input-photo-caption", "Heat 1\nLane 4");
    key(ctx, ctx.el("input-photo-caption"), "Enter");
    await flush(ctx.window, 6);
    assert.equal(saveCalls(ctx.server).length, 0, "Enter in the caption saved it");
    for (let i = 0; i < 3; i += 1) click(ctx.window, ctx.el("btn-edit-caption"));
    assert.ok(open(ctx), "the pencil closed the box over a caption not saved");

    key(ctx, ctx.el("input-photo-caption"), "s", { ctrlKey: true });
    await flush(ctx.window, 10);
    const sent = lastSave(ctx.server);
    assert.equal(sent.caption, "Heat 1\nLane 4");
    assert.equal(sent.base.caption, "");
    click(ctx.window, ctx.el("btn-edit-caption"));
    assert.ok(!open(ctx), "the pencil does not close the box once the caption is written");
  });

  test("an untitled photo's caption waits for a title, which the same save gives; a title is not cleared under a caption", async (t) => {
    const ctx = await page(t, [untitled(), captioned()]);
    ctx.server.on((url, body) => url.includes("/api/photos/write") && body && body.op === "set", saved());
    await openPhoto(ctx, "c.jpg");
    click(ctx.window, ctx.el("btn-edit-caption"));
    await type(ctx, "input-photo-caption", "The finish, from the far end");
    assert.equal(note(ctx), NEEDS_TITLE);
    assert.ok(ctx.el("btn-save-caption").disabled && ctx.el("btn-save-details").disabled);
    key(ctx, ctx.el("input-photo-caption"), "s", { ctrlKey: true });
    await flush(ctx.window, 8);
    assert.equal(saveCalls(ctx.server).length, 0, "a caption with no title was sent");
    assert.deepEqual(ctx.alerts, [NEEDS_TITLE]);

    await type(ctx, "input-photo-title", "Finish");
    assert.equal(note(ctx), "");
    assert.ok(!ctx.el("btn-save-caption").disabled);
    click(ctx.window, ctx.el("btn-save-caption"));
    await flush(ctx.window, 10);
    assert.equal(saveCalls(ctx.server).length, 1);
    assert.deepEqual([lastSave(ctx.server).title, lastSave(ctx.server).caption], ["Finish", "The finish, from the far end"]);

    // The title of a photo holding a caption, cleared: the caption would be shown as its title. Refused, nothing sent;
    // the caption cleared with it, the save goes.
    await openPhoto(ctx, "a.jpg");
    await type(ctx, "input-photo-title", "");
    assert.equal(note(ctx), UNDER_CAPTION);
    assert.ok(ctx.el("btn-save-details").disabled, "Save is offered for a title cleared under its caption");
    key(ctx, ctx.el("input-photo-title"), "Enter");
    await flush(ctx.window, 8);
    assert.equal(saveCalls(ctx.server).length, 1, "the title was cleared under its caption");
    assert.equal(ctx.alerts.at(-1), UNDER_CAPTION);
    await type(ctx, "input-photo-caption", "");
    assert.equal(note(ctx), "");
    click(ctx.window, ctx.el("btn-save-details"));
    await flush(ctx.window, 10);
    assert.deepEqual([saveCalls(ctx.server).length, lastSave(ctx.server).title, lastSave(ctx.server).caption], [2, "", ""],
      "the title and the caption cleared together were not sent");
  });

  test("a card's title is not cleared under its caption either", async (t) => {
    const ctx = await page(t, [captioned()]);
    click(ctx.window, ctx.document.querySelector(".thumbnail-card .editable-title"));
    const input = ctx.document.querySelector(".thumbnail-filename-input");
    input.value = "";
    key(ctx, input, "Enter");
    await flush(ctx.window, 8);
    assert.equal(saveCalls(ctx.server).length, 0, "the card's title was cleared under its caption");
    assert.deepEqual(ctx.alerts, [UNDER_CAPTION]);
  });

  test("a caption and a title typed while a save that renames the photo is out are kept, the box open, Save offered", async (t) => {
    const ctx = await page(t, [photoRecord({ filename: "2020 - 01 - Start.jpg", title: "Start" })]);
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const renamed = saved({ new_path: `${FOLDER}\\2020 - 01 - Heat 2.jpg` });
    ctx.server.on((url, body) => url.includes("/api/photos/write") && body && body.op === "set",
      (url, body) => gate.then(() => renamed(url, body)));
    await openPhoto(ctx, "2020 - 01 - Start.jpg");
    await type(ctx, "input-photo-title", "Heat 2");
    key(ctx, ctx.el("input-photo-title"), "Enter");
    await flush(ctx.window, 4);
    assert.equal(saveCalls(ctx.server).length, 1, "the title was not sent");
    // While the save is out: a caption typed in its box, and the title typed on.
    click(ctx.window, ctx.el("btn-edit-caption"));
    await type(ctx, "input-photo-caption", "Lane 4, the fastest heat");
    await type(ctx, "input-photo-title", "Heat 2, lane 4");
    release();
    await flush(ctx.window, 12);
    assert.ok(ctx.document.querySelector('li[data-path$="2020 - 01 - Heat 2.jpg"]'), "the photo is not shown at its new name");
    assert.equal(ctx.el("input-photo-caption").value, "Lane 4, the fastest heat", "the caption typed was wiped");
    assert.ok(open(ctx), "the box of the caption typed was closed");
    assert.equal(ctx.el("input-photo-title").value, "Heat 2, lane 4", "the title typed was wiped");
    assert.ok(unsaved(ctx), "the caption typed is not offered to Save");
  });

  test("moving off a caption typed asks; Discard puts the photo's caption back", async (t) => {
    const ctx = await page(t, [captioned(), titled()]);
    await openPhoto(ctx, "a.jpg");
    await type(ctx, "input-photo-caption", "Half a thought");
    ctx.document.activeElement.blur();
    key(ctx, ctx.document.body, "ArrowDown");
    await flush(ctx.window, 6);
    assert.ok(ctx.document.querySelector(".unsaved-edits-modal.active"), "left a caption typed without asking");
    click(ctx.window, ctx.document.querySelector('.unsaved-edits-modal [data-choice="discard"]'));
    await flush(ctx.window, 8);
    key(ctx, ctx.document.body, "ArrowUp");
    await flush(ctx.window, 8);
    assert.equal(lf(ctx.el("input-photo-caption").value), lf(STORED));
    assert.ok(!unsaved(ctx));
  });

  test("a save refused as changed on disk, twice, keeps the caption typed and names the caption first read both times", async (t) => {
    const record = { ...captioned(), id: 7 };
    const ctx = await page(t, [captioned()], (server) => server
      .on("/api/library/find", { id: 7 })
      .on("/api/library/photo", { photo: { ...record, caption: "Another program's words" } }));
    ctx.server.on((url, body) => url.includes("/api/photos/write") && body && body.op === "set", changedOnDisk());
    await openPhoto(ctx, "a.jpg");
    await type(ctx, "input-photo-caption", "Gulls at high tide");
    click(ctx.window, ctx.el("btn-save-caption"));
    await flush(ctx.window, 20);
    const sent = saveCalls(ctx.server).map((call) => call.body);
    assert.equal(sent.length, 2, "not sent once more after the refusal");
    assert.deepEqual(sent.map((body) => body.base.caption), [STORED, STORED]);
    assert.equal(ctx.el("input-photo-caption").value, "Gulls at high tide", "the caption typed was lost");
    assert.match(ctx.document.getElementById("status-text").textContent, /changed on disk/);
  });

  test("a clip's caption box is inert, its pencil disabled with a tooltip saying why, and no banner", async (t) => {
    const clip = photoRecord({ filename: "d.mp4", title: "Relay", writes: CLIP_WRITES, kind: "video" });
    const ctx = await page(t, [clip]);
    await openPhoto(ctx, "d.mp4");
    assert.equal(ctx.el("btn-edit-caption").getAttribute("aria-disabled"), "true");
    assert.match(ctx.el("btn-edit-caption").title, /A video has a title only/);
    assert.ok(ctx.el("caption-edit-group").hasAttribute("inert"));
    assert.ok(ctx.el("photo-missing-note").classList.contains("hidden"));
  });

  test("a refresh that brings a caption opens the box, keeping the title being typed and its caret", async (t) => {
    const ctx = await page(t, [titled()]);
    await openPhoto(ctx, "b.jpg");
    await type(ctx, "input-photo-title", "Start line, heat 2");
    ctx.scan.records = [{ ...titled(), caption: "Written by another program" }];
    pageExports(ctx.window, "web/tagpup/folder.js").scanFolder(true, { keepTyped: true });
    await flush(ctx.window, 12);
    assert.ok(open(ctx), "the caption that arrived is not shown");
    assert.equal(ctx.el("input-photo-caption").value, "Written by another program");
    assert.equal(ctx.el("input-photo-title").value, "Start line, heat 2");
    assert.equal(ctx.document.activeElement, ctx.el("input-photo-title"));
  });

  test("the page's sentences are the server's refusals (tagging.CAPTION_NEEDS_TITLE, TITLE_UNDER_CAPTION)", async (t) => {
    const ctx = await page(t, [titled()]);
    const box = pageExports(ctx.window, "web/common/photo-write.js");
    assert.deepEqual([SAVE_REPLIES.status.caption_needs_title, SAVE_REPLIES.status.title_under_caption], [400, 400]);
    assert.deepEqual([box.CAPTION_NEEDS_TITLE, box.TITLE_UNDER_CAPTION], [NEEDS_TITLE, UNDER_CAPTION],
      "the page says another sentence than the server");
  });
});
