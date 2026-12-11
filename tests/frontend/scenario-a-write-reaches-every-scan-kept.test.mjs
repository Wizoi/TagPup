/**
 * Owner scenario I9, a write's side: this browser keeps each folder's scan for half an hour (web/tagpup/cache.js), and a
 * folder's scan is recursive, so a photo is held by the scan of its own folder and by the scan of every folder above it.
 * A Time Shift is a bulk edit, which forgets every kept scan and reads the folder again (scenario-shifting-a-folders-date-
 * taken.test.mjs; its tests here went with the page's own reply of a shift, #3308 #1359 #3323). The page reloaded, or the
 * library switched, while a save is out never takes its reply: every kept scan holding its photo is forgotten. A save of one
 * photo (its title, its Date Taken) reaches every kept scan holding it, re-keyed when its caption renamed it, and
 * its new Date Taken moves it in the open folder at once (owner, 2026-11-22); its reply taken after the
 * folder was left still reaches that folder's kept scan. A Smart Rename of the subfolder whose names renumber (an old
 * name of one photo the new name of another) leaves the kept parent holding each photo once, under its new name (#3329),
 * and each photo's own suggestions under its new name, in the open folder, its kept scan and the kept parent's (#3336);
 * one that swaps two names the same.
 * A tag write's side of the same: scenario-tagging-many-photos-at-once.test.mjs.
 *
 * Contract table row 23 (pages -> the page's saved scan cache), cache.js photosWritten, recordsWritten and photosGone. The
 * replies are the real entry point's (fixtures/save_replies.json,
 * saved and savedAs; fixtures/rename_replies.json, renamedAs); the records carry `order` as the scan's reply does
 * (fixtures/scan_replies.json, harness.mjs scanned and orderOf).
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import {
  loadApp, FakeServer, closeAllApps, openFolder, click, flush, photoRecord, pageExports, SAVE, saved,
  lastSave, savedAs, SAVE_REPLIES, renamedAs, scanned, orderOf, deletedAs, answerDialogs, LEAVE_OPEN,
} from "./harness.mjs";

afterEach(() => closeAllApps());

const PARENT = "D:\\Pictures\\Regatta";
const CHILD = "D:\\Pictures\\Regatta\\Heats";
const CAMERA = "Tidewater TX R6m2";
const OTHER_CAMERA = "Lanternfly Pixel 8 Pro";

// A record as a scan's reply gives it, with `order`, the server's key of its place (harness.mjs scanned).
const at = (folder, filename, own) => scanned(photoRecord({ path: `${folder}\\${filename}`, filename, camera: OTHER_CAMERA, ...own }));

// A photo's new Date Taken as a write's reply gives it (`written[path]`), with the `order` the server gives it.
const dated = (taken) => ({ taken, order: orderOf(taken) });

// The subfolder: two photos of the camera, one of another between them.
const H1 = at(CHILD, "IMG_0011.jpg", { camera: CAMERA, taken: "2020:06:01 10:10:00" });
const H3 = at(CHILD, "IMG_0013.jpg", { taken: "2020:06:01 10:15:00" });
const H2 = at(CHILD, "IMG_0012.jpg", { camera: CAMERA, taken: "2020:06:01 10:20:00" });
// The parent's own, and its scan holding the subfolder's: in the server's order, the undated after.
const P1 = at(PARENT, "IMG_0001.jpg", { taken: "2020:06:01 10:00:00" });
const P2 = at(PARENT, "IMG_0002.jpg", { taken: "2020:06:01 10:30:00" });
const P3 = at(PARENT, "IMG_0003.jpg", {});
const SCANS = { [CHILD]: [H1, H3, H2], [PARENT]: [P1, H1, H3, H2, P2, P3] };

// What Suggest found, by folder: the suggestions the server gives the page for a folder (a parent's hold its subfolders').
function server(save, scans = SCANS, rename = "chained", suggested = {}) {
  return new FakeServer()
    .first(SAVE, save)
    .on("/api/folder/scan", (url) => (url.includes(encodeURIComponent(CHILD)) ? scans[CHILD] : scans[PARENT])
      .map((record) => ({ ...record })))
    .on("/api/folder/rename-photos", renamedAs(rename, CHILD))
    .on("/api/photo/rotate", { ...SAVE_REPLIES.rotated_picture_changed, pictures_refused: 0 })
    .on("/api/photo/delete", deletedAs("binned"))
    .on("/api/taxonomy/tree", [])
    .on("/api/people", [])
    .on("/api/tags", [])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/folder/suggest-status", (url) => {
      const found = suggested[url.includes(encodeURIComponent(CHILD)) ? CHILD : PARENT];
      return found ? { status: "completed", suggestions: structuredClone(found) } : { status: "idle" };
    });
}

async function page(t, { library = "alpha", storage = {}, save = saved(), scans = SCANS, rename = "chained",
  suggested = {} } = {}) {
  const fake = server(save, scans, rename, suggested);
  const ctx = await loadApp("tagpup", {
    t, server: fake, url: `http://localhost:8090/${library}/`,
    before: (window) => Object.entries(storage).forEach(([key, value]) => window.localStorage.setItem(key, value)),
  });
  ctx.fake = fake;
  // The Delete's and Smart Rename's questions (TagPup's own, Cancel and OK), OK; any other of the page's own left open for the test.
  ctx.dialogs = answerDialogs(ctx, (question) => (question.choices.some(([value]) => value === "ok") ? true : LEAVE_OPEN));
  const $ = (id) => ctx.document.getElementById(id);
  ctx.$ = $;
  ctx.open = async (folder) => {
    await openFolder(ctx, folder);
    await flush(ctx.window, 10);
  };
  ctx.scansOf = (folder) => fake.calls.filter((c) => c.url.includes("/api/folder/scan")
    && (folder === CHILD) === c.url.includes(encodeURIComponent(CHILD))).length;
  ctx.shown = () => [...pageExports(ctx.window, "web/tagpup/state.js").state.folderPhotos]
    .map((p) => [p.filename, p.taken, p.mtime, p.size]);
  // The photo's panel opened from its folder's list, and its title saved with the panel's Save.
  ctx.select = async (record) => {
    click(ctx.window, [...ctx.document.querySelectorAll(".photo-item-file")].find((el) => el.dataset.path === record.path));
    await flush(ctx.window, 6);
  };
  ctx.saveTitle = async (title) => {
    ctx.$("input-photo-title").value = title;
    click(ctx.window, ctx.$("btn-save-title"));
    await flush(ctx.window, 10);
  };
  ctx.kept = () => Object.keys(ctx.storage()).filter((key) => key.startsWith("tagpup_cache_alpha/"));
  ctx.storage = () => Object.fromEntries(Object.keys(ctx.window.localStorage)
    .map((key) => [key, ctx.window.localStorage.getItem(key)]));
  return ctx;
}

const BEFORE = (record) => [record.filename, record.taken, record.mtime, record.size];

test("the page left while a single save is out forgets every kept scan holding its photo", async (t) => {
  // A title save of one photo, its reply never taken: the page reloaded, or another library chosen, with it out.
  const ctx = await page(t, { save: () => new Promise(() => {}) });
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await ctx.select(H1);
  await ctx.saveTitle("Start line");
  assert.equal(lastSave(ctx.fake).path, H1.path, "the save was not sent");
  assert.equal(ctx.kept().length, 2, "both folders kept");
  ctx.window.dispatchEvent(new ctx.window.Event("pagehide"));
  assert.deepEqual(ctx.kept(), [], "a kept scan holding the photo as it was before the save is left");
});

test("a photo turned from its subfolder: the kept parent names the stamp the turn left", async (t) => {
  const ctx = await page(t);
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await ctx.select(H1);
  click(ctx.window, ctx.$("btn-rotate-right"));
  await flush(ctx.window, 10);
  const record = keptOf(ctx, PARENT).find((p) => p.path === H1.path);
  assert.deepEqual([record.mtime, record.size], [1, 1], "the kept parent names the stamp from before the turn");
});

test("a photo deleted from its subfolder: no kept scan holds it, and the parent opened again is scanned", async (t) => {
  const ctx = await page(t);
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await ctx.select(H1);
  click(ctx.window, ctx.$("btn-delete-photo"));
  await flush(ctx.window, 10);
  assert.deepEqual(ctx.kept().map((key) => JSON.parse(ctx.storage()[key]).photos.some((p) => p.path === H1.path)), [false],
    "a kept scan still holds the photo deleted");
  await ctx.open(PARENT);
  assert.equal(ctx.scansOf(PARENT), 2, "the parent was drawn from a kept scan holding the photo deleted");
});

const keptOf = (ctx, folder) => JSON.parse(ctx.storage()[`tagpup_cache_alpha/${folder.toLowerCase()}`]).photos;
const STAMP = (record) => [record.filename, record.title, record.mtime, record.size];

test("a save's reply taken after its folder was left reaches that folder's kept scan and the one open, and the next save names the new stamp", async (t) => {
  const held = [];
  const reply = saved();
  const ctx = await page(t, { save: (url, body) => new Promise((resolve) => held.push(() => resolve(reply(url, body)))) });
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await ctx.select(H1);
  await ctx.saveTitle("Start line");
  await ctx.open(PARENT);
  assert.equal(ctx.scansOf(PARENT), 1, "the parent was scanned again, not drawn from its kept scan");
  held.shift()();
  await flush(ctx.window, 10);
  const after = ["IMG_0011.jpg", "Start line", H1.mtime + 1, H1.size];
  assert.deepEqual(STAMP(pageExports(ctx.window, "web/tagpup/state.js").state.folderPhotos.find((p) => p.path === H1.path)),
    after, "the open parent's record of the photo kept the stamp from before the save");
  assert.deepEqual(STAMP(keptOf(ctx, PARENT).find((p) => p.path === H1.path)), after);
  assert.deepEqual(STAMP(keptOf(ctx, CHILD).find((p) => p.path === H1.path)), after,
    "the folder the save was made in kept the record from before it");

  await ctx.open(CHILD);
  assert.equal(ctx.scansOf(CHILD), 1, "the subfolder was scanned again, not drawn from its kept scan");
  await ctx.select(H1);
  await ctx.saveTitle("Finish line");
  assert.deepEqual(lastSave(ctx.fake).stamp, { mtime: H1.mtime + 1, size: H1.size }, "the next save names the old stamp");
});

test("a title save that renames its photo re-keys it in the kept parent: opened again, a save from it names the new name and stamp", async (t) => {
  const renamed = `${CHILD}\\Regatta - Start line.jpg`;
  const ctx = await page(t, { save: saved({ new_path: renamed }) });
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await ctx.select(H1);
  await ctx.saveTitle("Start line");
  const kept = keptOf(ctx, PARENT);
  assert.equal(kept.filter((p) => p.path === H1.path).length, 0, "the kept parent holds the photo by the name it had");
  assert.deepEqual(STAMP(kept.find((p) => p.path === renamed)), ["Regatta - Start line.jpg", "Start line", H1.mtime + 1, H1.size]);

  await ctx.open(PARENT);
  assert.equal(ctx.scansOf(PARENT), 1, "the parent was scanned again, not drawn from its kept scan");
  await ctx.select({ path: renamed });
  await ctx.saveTitle("Finish line");
  const sent = lastSave(ctx.fake);
  assert.equal(sent.path, renamed);
  assert.deepEqual(sent.stamp, { mtime: H1.mtime + 1, size: H1.size });
});

test("a Date Taken saved moves the photo to its new place at once, in the open folder and the kept parent, as the server orders it", async (t) => {
  const later = "2020:06:01 10:25:00";
  const ctx = await page(t, { save: savedAs(SAVE_REPLIES.dated, { ...dated(later), new_path: H1.path }) });
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await ctx.select(H1);
  ctx.$("input-date-taken").value = "2020-06-01T10:25:00";
  ctx.$("input-date-taken").dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
  await flush(ctx.window, 10);
  const moved = ["IMG_0011.jpg", later, 1, 1];
  assert.deepEqual(ctx.shown(), [BEFORE(H3), BEFORE(H2), moved], "the photo stayed where its old date put it");
  assert.deepEqual([...ctx.document.querySelectorAll(".photo-item-file")].map((el) => el.dataset.path),
    [H3.path, H2.path, H1.path], "the folder's list was not drawn in the new order");
  assert.deepEqual(keptOf(ctx, PARENT).map(BEFORE), [BEFORE(P1), BEFORE(H3), BEFORE(H2), moved, BEFORE(P2), BEFORE(P3)],
    "the kept parent holds the old date, in the old order");
});

// The subfolder before a Smart Rename that renumbers (fixtures/rename_replies.json `chained`): a photo taken first, and two
// Smart-Renamed after it, each moving up one: IMG_0001 -> Regatta - 1, Regatta - 1 -> Regatta - 2, Regatta - 2 -> Regatta - 3.
const R0 = at(CHILD, "IMG_0001.jpg", { taken: "2020:06:01 10:00:00" });
const R1 = at(CHILD, "Regatta - 1.jpg", { taken: "2020:06:01 10:10:00" });
const R2 = at(CHILD, "Regatta - 2.jpg", { taken: "2020:06:01 10:20:00" });
const RENUMBERED = { [CHILD]: [R0, R1, R2], [PARENT]: [P1, R0, R1, R2, P2, P3] };

// The open folder's photos all selected and Smart-Renamed "Regatta" from its panel.
async function renameAll(ctx) {
  for (const box of ctx.document.querySelectorAll(".thumbnail-card .thumbnail-checkbox")) click(ctx.window, box);
  ctx.$("rename-grouping-input").value = "Regatta";
  const apply = ctx.$("btn-apply-rename");
  apply.disabled = false;   // enabled by the panel's own toggle, which is not under test
  click(ctx.window, apply);
  await flush(ctx.window, 10);
}

const offer = (tag) => ({ tags: [{ tag, score: 0.9 }], people: [], title: "" });
// Each suggestion by the photo it is for, by its tag: the page's, or a kept scan's.
const offered = (suggestions) => Object.fromEntries(Object.entries(suggestions).map(([path, s]) => [path, s.tags[0].tag]));
const suggestionsOf = (ctx) => pageExports(ctx.window, "web/tagpup/state.js").state.folderSuggestions;
const keptSuggestionsOf = (ctx, folder) => JSON.parse(ctx.storage()[`tagpup_cache_alpha/${folder.toLowerCase()}`]).suggestions;
const named = (filename) => `${CHILD}\\${filename}`;

test("a Smart Rename that renumbers the subfolder leaves the kept parent holding each photo once, under its new name and stamp", async (t) => {
  const ctx = await page(t, { scans: RENUMBERED });
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await renameAll(ctx);
  assert.deepEqual(new Set(ctx.fake.calls.find((c) => c.url.includes("rename-photos")).body.selection.paths),
    new Set([R0.path, R1.path, R2.path]), "the whole subfolder was not sent");
  const renamed = [["Regatta - 1.jpg", "2020:06:01 10:00:00", 1, 1], ["Regatta - 2.jpg", "2020:06:01 10:10:00", 1, 1],
    ["Regatta - 3.jpg", "2020:06:01 10:20:00", 1, 1]];
  assert.deepEqual(ctx.shown(), renamed, "the open subfolder as the reply gave it");
  const NAMED = (record) => [record.filename, record.taken, record.mtime, record.size, record.path.split("\\").pop()];
  assert.deepEqual(keptOf(ctx, PARENT).map(NAMED), [BEFORE(P1), ...renamed, BEFORE(P2), BEFORE(P3)]
    .map(([filename, ...rest]) => [filename, ...rest, filename]),
  "the kept parent holds a photo twice, or one gone, or a record under a name it no longer has");

  await ctx.open(PARENT);
  assert.equal(ctx.scansOf(PARENT), 1, "the parent was scanned again, not drawn from its kept scan");
  assert.deepEqual(ctx.shown(), [BEFORE(P1), ...renamed, BEFORE(P2), BEFORE(P3)]);
});

test("a Smart Rename of the folder with one of its photos open: the panel is on the photo's new name, and its Delete sends it", async (t) => {
  const ctx = await page(t, { scans: RENUMBERED });
  await ctx.open(CHILD);
  await ctx.select(R1);   // Regatta - 1 is renamed to Regatta - 2 by the reply
  await renameAll(ctx);
  const now = named("Regatta - 2.jpg");
  assert.equal(pageExports(ctx.window, "web/tagpup/state.js").state.activePhotoPath, now, "the panel stayed on the path it had");
  assert.equal(ctx.$("detail-file-name").textContent, "Regatta - 2.jpg", "the panel shows the old name");
  click(ctx.window, ctx.$("btn-delete-photo"));
  await flush(ctx.window, 10);
  const sent = ctx.fake.calls.filter((c) => c.url.includes("/api/photo/delete"));
  assert.equal(sent.length, 1, "Delete found no record and did nothing");
  assert.equal(sent[0].body.path, now);
});

test("a Smart Rename answered after the parent was opened: the parent's list stays its own, its records of the subfolder at their new names", async (t) => {
  const ctx = await page(t, { scans: RENUMBERED });
  let release = null;
  ctx.fake.first("/api/folder/rename-photos", () => new Promise((resolve) => { release = () => resolve(renamedAs("chained", CHILD)()); }));
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await renameAll(ctx);
  await ctx.open(PARENT);
  release();
  await flush(ctx.window, 10);
  assert.deepEqual(ctx.shown().map(([filename]) => filename),
    [P1.filename, "Regatta - 1.jpg", "Regatta - 2.jpg", "Regatta - 3.jpg", P2.filename, P3.filename],
    "the subfolder's records took the open parent's place");
});

test("a Smart Rename that renumbers the subfolder moves each photo's own suggestions to its new name, in the open folder and every scan kept", async (t) => {
  const own = { [R0.path]: offer("Trips/Start"), [R1.path]: offer("Trips/Middle"), [R2.path]: offer("Trips/Finish") };
  const ctx = await page(t, { scans: RENUMBERED,
    suggested: { [CHILD]: own, [PARENT]: { ...own, [P1.path]: offer("Trips/Harbour") } } });
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  assert.deepEqual(offered(suggestionsOf(ctx)), offered(own), "the subfolder's suggestions before the rename");
  await renameAll(ctx);
  const after = { [named("Regatta - 1.jpg")]: "Trips/Start", [named("Regatta - 2.jpg")]: "Trips/Middle",
    [named("Regatta - 3.jpg")]: "Trips/Finish" };
  assert.deepEqual(offered(suggestionsOf(ctx)), after, "a photo holds another's suggestions, or lost its own");
  assert.deepEqual(offered(keptSuggestionsOf(ctx, CHILD)), after, "the open folder's kept scan");
  assert.deepEqual(offered(keptSuggestionsOf(ctx, PARENT)), { [P1.path]: "Trips/Harbour", ...after }, "the kept parent's");
});

// The subfolder before a Smart Rename that swaps two names (fixtures/rename_replies.json `swapped`): Regatta - 1 was dated
// after Regatta - 2, so each takes the other's name; Regatta - 3 keeps its own.
const W1 = at(CHILD, "Regatta - 1.jpg", { taken: "2020:06:01 10:15:00" });
const W2 = at(CHILD, "Regatta - 2.jpg", { taken: "2020:06:01 10:05:00" });
const W3 = at(CHILD, "Regatta - 3.jpg", { taken: "2020:06:01 10:20:00" });
const SWAPPING = { [CHILD]: [W2, W1, W3], [PARENT]: [P1, W2, W1, W3, P2, P3] };

test("a Smart Rename that swaps two names: each photo keeps its own suggestions and records under the other's old name", async (t) => {
  const own = { [W1.path]: offer("Trips/Late"), [W2.path]: offer("Trips/Early"), [W3.path]: offer("Trips/Finish") };
  const ctx = await page(t, { scans: SWAPPING, rename: "swapped", suggested: { [CHILD]: own, [PARENT]: own } });
  await ctx.open(PARENT);
  await ctx.open(CHILD);
  await renameAll(ctx);
  const after = { [named("Regatta - 1.jpg")]: "Trips/Early", [named("Regatta - 2.jpg")]: "Trips/Late",
    [named("Regatta - 3.jpg")]: "Trips/Finish" };
  assert.deepEqual(offered(suggestionsOf(ctx)), after, "a photo holds another's suggestions, or lost its own");
  assert.deepEqual(offered(keptSuggestionsOf(ctx, CHILD)), after, "the open folder's kept scan");
  assert.deepEqual(offered(keptSuggestionsOf(ctx, PARENT)), after, "the kept parent's");
  const swapped = [["Regatta - 1.jpg", "2020:06:01 10:05:00", 2, 2], ["Regatta - 2.jpg", "2020:06:01 10:15:00", 2, 2],
    ["Regatta - 3.jpg", "2020:06:01 10:20:00", 2, 2]];
  assert.deepEqual(ctx.shown(), swapped, "the open subfolder as the reply gave it");
  assert.deepEqual(keptOf(ctx, PARENT).map((record) => [record.filename, record.taken, record.mtime, record.size]),
    [BEFORE(P1), ...swapped, BEFORE(P2), BEFORE(P3)], "the kept parent holds a photo twice, or under the other's name");
});

test("an undo done elsewhere forgets the open library's kept scans, never another library's (#4040)", async (t) => {
  const kept = JSON.stringify({ timestamp: 1, version: 1, photos: [] });
  const ctx = await page(t, { storage: { "tagpup_cache_beta/d:/pictures/regatta": kept, "tagpup_cache_alpha/d:/pictures/old": kept } });
  const forgot = pageExports(ctx.window, "web/tagpup/cache.js").forgetFolderCaches({ before: Date.now() });
  assert.deepEqual(Object.keys(ctx.storage()).filter((key) => key.startsWith("tagpup_cache_")), ["tagpup_cache_beta/d:/pictures/regatta"]);
  assert.equal(forgot, 1);
});
