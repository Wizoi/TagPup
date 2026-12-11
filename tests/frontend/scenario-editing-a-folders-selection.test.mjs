/**
 * V22, V34: somebody edits a folder's selection in Organize -- Add tag, a pill's Apply or Remove, a suggestion chip -- and
 * moves on while it is written (plan docs/plans/workbench-cut-4-one-bulk-edit-path.md, cut 4c). Every selection edit is the
 * library view's: asked every time by name and count (bulk-edit.js askThenRun), sent as ONE request with the folder's paths
 * as its records spell them (POST /api/library/bulk-edit, bulk-run.js), shown in the strip, undone from History; its reply names
 * what each photo written holds now, which the folder's records and the scans kept of it take, the folder not read again (#4103):
 * a Just-look folder on a share is not read file by file after each edit. Only what the reply cannot answer, a file the edit found
 * gone, reads the folder again. While one is out the edit controls say the busy sentence; a click while the question is
 * open asks nothing more, and two Apply clicks on one pill make one request. A photo the server could not write because it
 * changed meanwhile (a save let in between its chunks) is reported among the edit's errors. A folder the library does not
 * hold (Just look) is told in the question (files only, which History cannot undo) and in the end sentence. Leaving for
 * another page while an edit is out asks Stay or Leave; another folder asks nothing. More than 5,000 photos are refused
 * with the sentence, nothing sent. An answer that never comes says the edit may still be written; nothing is sent again.
 *
 * It replaces the per-file map of tag changes (pending.js, deleted) and its tests: the drain's chunks and group token,
 * Cancel, the Leave question about changes waiting (#3308: a second way out while a question is open is not asked again,
 * edits.js leaveThen's state.leavePrompt). A single save that failed still waits for its Retry, closing the tab asking
 * (write-queue-status.test.mjs). The folder is invented; the real library is photographs of real people, many of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, click, openFolder, photoRecord, testClock, LEAVE_OPEN } from "./harness.mjs";
import { editReply, loadViewPage, pageErrors, speedUp } from "./view-page.mjs";

beforeEach((t) => testClock(t));

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const FOLDER = "D:\\Library\\2021\\Harbour Walk";
const OTHER = "D:\\Library\\2021\\Hill Fair";
const at = (name) => `${FOLDER}\\${name}`;
const NAMES = ["IMG_0001.jpg", "IMG_0002.JPG", "IMG_0003.jpg"];
const BUSY = "A bulk edit is being written (see the strip at the top). Wait for it to finish.";

const el = (ctx, id) => ctx.document.getElementById(id);
const edits = (ctx) => ctx.server.calls.filter((call) => call.url.includes("/api/library/bulk-edit"));
const scansOf = (ctx, folder) => ctx.server.calls.filter((c) => c.url.includes("/api/folder/scan") && c.url.includes(encodeURIComponent(folder)));
const statusLine = (ctx) => el(ctx, "status-text").textContent;

/**
 * The page in Organize on FOLDER, its photos tagged Trips/Coast, all selected. The bulk edit answers `ctx.reply(body)`
 * (every photo written), held until `ctx.finish()` while `ctx.holding`.
 */
async function organize(t, { membership, count } = {}) {
  const ctx = await loadViewPage(t, { search: "", ...(membership ? { membership } : {}) });
  speedUp(ctx);
  const names = count ? Array.from({ length: count }, (_, n) => `IMG_${n}.jpg`) : NAMES;
  ctx.files = names.map((filename) => photoRecord({ filename, path: at(filename), tags: ["Trips/Coast"] }));
  ctx.server.first("/api/folder/scan", (url) => (url.includes(encodeURIComponent(OTHER)) ? [] : ctx.files));
  ctx.reply = (body) => editReply({ total: body.selection.paths.length, requested: body.selection.paths.length,
    changed: body.selection.paths.length, written: writtenOf(body.selection.paths, body.params) });
  ctx.server.first("/api/library/bulk-edit", (url, body) => {
    if (!ctx.holding) return ctx.reply(body);
    return new Promise((resolve) => { ctx.finish = () => resolve(ctx.reply(body)); });
  });
  ctx.questions = [];
  ctx.alerts = [];
  ctx.answer = true;
  // A selection edit's question (bulk-edit.js): its words kept, `ctx.during` done while it is open, answered `ctx.answer`; the
  // question about leaving is the test's to answer.
  const bulk = (question) => question.choices.some(([value]) => value === "ok");
  ctx.dialogs.answer = (question) => {
    if (question.kind === "say") ctx.alerts.push(question.text);
    if (question.kind !== "ask") return true;
    if (!bulk(question)) return LEAVE_OPEN;
    ctx.questions.push(question.message);
    if (ctx.during) ctx.during();
    return ctx.answer;
  };
  await openFolder(ctx, FOLDER);
  await ctx.settle(60);
  click(ctx.window, el(ctx, "select-all-thumbnails"));
  await ctx.settle(20);
  return ctx;
}

/**
 * A tags edit's `written` as the route makes it (tagpup_routes._bulk_written): each path's tags after the edit, its people, and the
 * stamp the write left; every photo here held Trips/Coast before.
 */
function writtenOf(paths, { add = [], remove = [] }) {
  const tags = [...new Set(["Trips/Coast", ...add])].filter((tag) => !remove.includes(tag));
  return Object.fromEntries(paths.map((path) => [path, { tags, people: [], mtime: 1700000000, size: 2048 }]));
}

/** Add `tag` to the selection with the panel's field. */
async function addTag(ctx, tag) {
  el(ctx, "bulk-add-tags-input").value = tag;
  click(ctx.window, el(ctx, "btn-bulk-add-tags"));
  await ctx.settle(40);
}

const tagChip = (ctx, name) => [...ctx.document.querySelectorAll("#selection-tags-list .selection-summary-chip")]
  .find((chip) => chip.textContent.includes(name));

describe("V22: editing a folder's selection", () => {
  test("asked every time by name and count; Cancel sends nothing; OK sends one request of the paths as listed", async (t) => {
    const ctx = await organize(t);
    ctx.answer = false;
    await addTag(ctx, "Places/Beach");
    assert.equal(ctx.questions.length, 1);
    assert.match(ctx.questions[0], /^Add Places\/Beach to 3 photos\? This changes the photo files .* History lists it as one change and can undo it\.$/);
    assert.equal(edits(ctx).length, 0, "Cancel sent the edit");
    ctx.answer = true;
    const before = scansOf(ctx, FOLDER).length;
    await addTag(ctx, "Places/Beach");
    await addTag(ctx, "Places/Pier");
    assert.equal(ctx.questions.length, 3, "a second edit was not asked about");
    // The paths as the folder's records spell them (IMG_0002.JPG): finding the rows of another spelling is the server's.
    assert.deepEqual(edits(ctx)[0].body, { op: "tags", selection: { paths: NAMES.map(at) }, params: { add: ["Places/Beach"], remove: [] } });
    assert.equal(edits(ctx).length, 2);
    assert.equal(scansOf(ctx, FOLDER).length, before, "the folder was read again though the replies said what each photo holds");
    for (const record of ctx.state.folderPhotos) {
      assert.deepEqual(record.tags, ["Trips/Coast", "Places/Pier"], "a record did not take the second edit's reply");
      assert.equal(record.mtime, 1700000000, "a record kept the stamp from before the edit");
    }
    assert.match(statusLine(ctx), /^Added Places\/Pier to 3 photos/);
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("/api/photos/write")).length, 0, "an edit went through the photo queue");
  });

  test("while one is out: the controls say the busy sentence, a pill's Remove asks nothing and sends nothing", async (t) => {
    const ctx = await organize(t);
    ctx.holding = true;
    await addTag(ctx, "Places/Beach");
    assert.equal(edits(ctx).length, 1);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, true);
    assert.equal(el(ctx, "btn-bulk-add-tags").title, BUSY);
    const remove = tagChip(ctx, "Trips/Coast").querySelector(".selection-summary-chip-remove");
    assert.equal(remove.getAttribute("aria-disabled"), "true");
    assert.equal(remove.title, BUSY);
    click(ctx.window, remove);
    click(ctx.window, remove);
    await ctx.settle(20);
    assert.equal(ctx.questions.length, 1, "a click while the edit was out asked again");
    assert.equal(edits(ctx).length, 1, "a second edit went beside the first");
    ctx.finish();
    await ctx.settle(60);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, false);
  });

  test("rapid clicks: a click while the question is open asks nothing more; two clicks on one pill make one request", async (t) => {
    const ctx = await organize(t);
    const remove = () => tagChip(ctx, "Trips/Coast").querySelector(".selection-summary-chip-remove");
    ctx.during = () => { ctx.during = null; click(ctx.window, remove()); };   // clicked again while the question is open
    click(ctx.window, remove());
    await ctx.settle(60);
    assert.equal(ctx.questions.length, 1, "the click while the question was open asked again");
    assert.equal(edits(ctx).length, 1);
    assert.deepEqual(edits(ctx)[0].body.params, { add: [], remove: ["Trips/Coast"] });
  });

  test("a photo changed meanwhile (a save let in between the edit's chunks) is reported among its errors", async (t) => {
    const ctx = await organize(t);
    const why = "IMG_0002.JPG changed on disk since TagPup read it; it was not written. Read it again and make the edit once more.";
    ctx.reply = () => editReply({ total: 3, requested: 3, changed: 2, error_count: 1, errors: [{ id: 12, name: "IMG_0002.JPG", why }] });
    await addTag(ctx, "Places/Beach");
    assert.match(statusLine(ctx), /^Added Places\/Beach to 2 photos/);
    assert.ok(ctx.document.querySelector(".batch-strip").textContent.includes(why), "the strip does not name the photo left");
  });

  test("a folder the library does not hold (Just look): files only in the question and in the end sentence", async (t) => {
    const ctx = await organize(t, { membership: { library: "photo_index", folder: FOLDER, photos: 3, photos_held: 0,
      photos_not_held: 3, folders_not_held: 1, first_not_held: FOLDER, ignored: false, mark: "disk_only", suggest_looks: true } });
    ctx.reply = () => editReply({ total: 3, requested: 3, changed: 3, file_only: 3, with_rows: 0 });
    await addTag(ctx, "Places/Beach");
    assert.match(ctx.questions[0], /written to their files only, and History cannot undo those/);
    assert.match(statusLine(ctx), /Written to the files only: .* does not hold this folder\./);
  });

  test("more than 5,000 photos: refused with the sentence, nothing asked or sent", async (t) => {
    const ctx = await organize(t, { count: 5001 });
    await addTag(ctx, "Places/Beach");
    assert.deepEqual(ctx.alerts, ["Select up to 5,000 photos at a time (5,001 are selected)."]);
    assert.equal(ctx.questions.length, 0);
    assert.equal(edits(ctx).length, 0);
  });

  test("an answer that never comes says the edit may still be written; nothing is sent again", async (t) => {
    const ctx = await organize(t);
    ctx.reply = () => { throw new Error("connection reset"); };
    await addTag(ctx, "Places/Beach");
    assert.match(statusLine(ctx), /did not answer .* may still be being written, or may be written already/);
    assert.equal(edits(ctx).length, 1);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, false, "the controls stayed held");
  });
});

describe("V22: what an edit's reply answers is not read again (#4103)", () => {
  const JUST_LOOK = { library: "photo_index", folder: FOLDER, photos: 3, photos_held: 0, photos_not_held: 3, folders_not_held: 1,
    first_not_held: FOLDER, ignored: false, mark: "disk_only", suggest_looks: true };
  const kept = (ctx) => JSON.parse(ctx.window.localStorage.getItem(Object.keys(ctx.window.localStorage).find((key) => key.startsWith("tagpup_cache_"))));

  test("a Just-look folder: the list, the open photo's pills and the scan kept take the reply; nothing is read again", async (t) => {
    const ctx = await organize(t, { membership: JUST_LOOK });
    ctx.module("photo.js").selectPhoto(at(NAMES[1]));
    await ctx.settle(20);
    const before = scansOf(ctx, FOLDER).length;
    await addTag(ctx, "Places/Beach");
    assert.equal(scansOf(ctx, FOLDER).length, before, "the Just-look folder was read again file by file");
    assert.equal(ctx.state.activePhotoPath, at(NAMES[1]), "the open photo was closed");
    const pills = [...ctx.document.querySelectorAll("#detail-tags .tag-pill")].map((pill) => pill.textContent);
    assert.ok(pills.includes("Places/Beach"), `the open photo's pills: ${pills}`);
    assert.ok(kept(ctx).photos.every((record) => record.tags.includes("Places/Beach") && record.size === 2048),
      "the scan kept in this browser holds the photos as they were before the edit");
    assert.match(statusLine(ctx), /^Added Places\/Beach to 3 photos/);
  });

  test("an edit stopped part-way: the photos it wrote take the reply, the one it left keeps what it held; nothing is read again", async (t) => {
    const ctx = await organize(t);
    const stopped = "Stopped as you asked after 2 of 3 photos: History lists the change.";
    ctx.reply = (body) => editReply({ total: 3, requested: 3, changed: 2, error_count: 1, stopped,
      written: writtenOf(body.selection.paths.slice(0, 2), body.params) });
    const before = scansOf(ctx, FOLDER).length;
    await addTag(ctx, "Places/Beach");
    assert.equal(scansOf(ctx, FOLDER).length, before);
    assert.deepEqual(Array.from(ctx.state.folderPhotos, (record) => record.tags.includes("Places/Beach")), [true, true, false]);
    assert.deepEqual(Array.from(ctx.state.folderPhotos, (record) => record.mtime), [1700000000, 1700000000, 1600000000]);
  });

  test("a file the edit found gone: the reply cannot say so, and the folder is read again", async (t) => {
    const ctx = await organize(t);
    ctx.reply = (body) => editReply({ total: 3, requested: 3, changed: 2, skipped_missing: 1,
      written: writtenOf(body.selection.paths.slice(0, 2), body.params) });
    const before = scansOf(ctx, FOLDER).length;
    ctx.files = ctx.files.slice(0, 2);   // deleted in Explorer meanwhile
    await addTag(ctx, "Places/Beach");
    assert.equal(scansOf(ctx, FOLDER).length, before + 1, "the folder was not read again for the photo gone");
    assert.equal(ctx.state.folderPhotos.length, 2);
  });
});

describe("V34: moving on while a folder's edit is written", () => {
  test("another folder asks nothing; the edit's end leaves that folder as it is", async (t) => {
    const ctx = await organize(t);
    ctx.holding = true;
    await addTag(ctx, "Places/Beach");
    await openFolder(ctx, OTHER);
    await ctx.settle(40);
    assert.equal(ctx.questions.length, 1, "opening another folder asked about the edit out");
    assert.equal(ctx.document.querySelector(".waiting-changes-modal.active"), null);
    const scans = scansOf(ctx, OTHER).length;
    ctx.finish();
    await ctx.settle(60);
    assert.equal(ctx.state.scannedFolder, OTHER);
    assert.equal(scansOf(ctx, OTHER).length, scans, "the edit's end read the other folder again");
  });

  test("another page asks Stay (first) or Leave; Stay keeps the page and says how the edit ended", async (t) => {
    const ctx = await organize(t);
    ctx.holding = true;
    await addTag(ctx, "Places/Beach");
    let went = 0;
    ctx.module("edits.js").leaveThen(() => { went += 1; }, () => {}, null, { page: "Settings" });
    await ctx.settle(10);
    const asked = ctx.document.querySelector(".waiting-changes-modal.active");
    assert.ok(asked, "another page did not ask about the edit out");
    assert.match(asked.textContent, /Settings opens in a new page/);
    // A second way out while it is asked waits its turn (#3308).
    ctx.module("edits.js").leaveThen(() => { went += 1; }, () => {}, null, { page: "People" });
    asked.querySelector("[data-choice='stay']").click();
    await ctx.settle(10);
    assert.equal(went, 0);
    ctx.finish();
    await ctx.settle(60);
    assert.match(statusLine(ctx), /^Added Places\/Beach to 3 photos/);
  });
});

describe("#3323: the page left while a folder's tags edit is out", () => {
  for (const held of [true, false]) test(`forgets every kept scan holding its photos, ${held ? "held" : "Just-look"} folder`, async (t) => {
    const ctx = await organize(t, held ? {} : { membership: { library: "photo_index", folder: FOLDER, photos: 3, photos_held: 0,
      photos_not_held: 3, folders_not_held: 1, first_not_held: FOLDER, ignored: false, mark: "disk_only", suggest_looks: true } });
    const kept = () => Object.keys(ctx.window.localStorage).filter((key) => key.startsWith("tagpup_cache_"));
    assert.equal(kept().length, 1, "the folder's scan is kept");
    ctx.holding = true;
    await addTag(ctx, "Trips/Lake");
    assert.equal(edits(ctx).length, 1, "the edit is out");
    ctx.window.dispatchEvent(new ctx.window.Event("pagehide"));
    assert.deepEqual(kept(), [], "a kept scan holding the photos with their old tags is left");
  });
});
