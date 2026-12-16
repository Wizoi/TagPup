/**
 * The owner moves a camera's Date Taken in a folder by some minutes (Shift Date Taken, web/tagpup/rename.js applyTimeShift):
 * a bulk edit of the camera's photos by path (POST /api/library/bulk-edit, op `shift`; docs/plans/workbench-cut-2-every-verb.md,
 * cut 2b-1, Decided 3 and 5), asked as every selection edit is, shown in the strip, one change History can undo, and the folder
 * read again at the end so each photo shows its new date in its new place (the page keeps no rule of a date's order).
 *
 * What the owner lives through: Cancel sends nothing; a clip is sent with the photos (owner, 2026-12-16), but in a folder
 * the library does not hold (Just look), where a clip is never written; a second Apply while the shift is out sends
 * nothing more; a share that stops part-way says the strip's stopped sentence and the folder is read again (what landed is
 * shown); a shift refused while names are given from tags (409) says why and writes nothing; photos holding no Date Taken are
 * said as such (#3305), never "already as asked"; a folder the library does not hold (Just look) is told in the question.
 * It replaces shifting-a-folders-date-taken.test.mjs (the page's own queue and reply of /api/photos/write op `shift`, deleted).
 * The folder is invented; the real library is photographs of real people, many of them minors.
 */
import { test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, click, openFolder, photoRecord, testClock } from "./harness.mjs";
import { editReply, loadViewPage, pageErrors, speedUp } from "./view-page.mjs";

beforeEach((t) => testClock(t));

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const FOLDER = "D:\\Library\\2020\\Regatta";
const CAMERA = "Tidewater TX R6m2";
const at = (filename) => `${FOLDER}\\${filename}`;
const el = (ctx, id) => ctx.document.getElementById(id);
const shifts = (ctx) => ctx.server.calls.filter((call) => call.url.includes("/api/library/bulk-edit")).map((call) => call.body);
const scans = (ctx) => ctx.server.calls.filter((c) => c.url.includes("/api/folder/scan")).length;
const statusLine = (ctx) => el(ctx, "status-text").textContent;
const order = (ctx) => ctx.state.folderPhotos.map((photo) => photo.filename);
const JUST_LOOK = { library: "photo_index", folder: FOLDER, photos: 5, photos_held: 0, photos_not_held: 5, folders_not_held: 1,
  first_not_held: FOLDER, ignored: false, mark: "disk_only", suggest_looks: true };

/** The folder as the server lists it before the shift, and after it (B moved past C). */
const BEFORE = [
  { filename: "MVI_0004.mp4", media: "video", taken: "2020:06:01 09:00:00" },
  { filename: "IMG_0001.jpg", taken: "2020:06:01 10:00:00" },
  { filename: "IMG_0002.jpg", taken: "2020:06:01 10:20:00" },
  { filename: "IMG_0003.jpg", camera: "Lanternfly Pixel 8 Pro", taken: "2020:06:01 10:40:00" },
  { filename: "IMG_0005.jpg", camera: "Lanternfly Pixel 8 Pro", taken: null },
];
const AFTER = [BEFORE[0], { ...BEFORE[1], taken: "2020:06:01 10:30:00" }, BEFORE[3], { ...BEFORE[2], taken: "2020:06:01 10:50:00" }, BEFORE[4]];

async function organize(t, { membership } = {}) {
  const ctx = await loadViewPage(t, { search: "", ...(membership ? { membership } : {}) });
  speedUp(ctx);
  ctx.listed = BEFORE;
  ctx.server.first("/api/folder/scan", () => ctx.listed.map((own) => photoRecord({ camera: CAMERA, ...own, path: at(own.filename) })));
  ctx.reply = (body) => editReply({ op: "shift", total: body.selection.paths.length, requested: body.selection.paths.length,
    changed: body.selection.paths.length });
  ctx.server.first("/api/library/bulk-edit", (url, body) => {
    const answer = () => { ctx.listed = AFTER; return ctx.reply(body); };
    if (!ctx.holding) return answer();
    return new Promise((resolve) => { ctx.finish = () => resolve(answer()); });
  });
  ctx.questions = [];
  ctx.alerts = [];
  ctx.answer = true;
  // Time shift's question is the page's own (bulk-edit.js): its words kept, answered `ctx.answer`.
  ctx.dialogs.answer = ({ kind, message }) => {
    if (kind === "say") ctx.alerts.push(message);
    if (kind !== "ask") return true;
    ctx.questions.push(message);
    return ctx.answer;
  };
  await openFolder(ctx, FOLDER);
  await ctx.settle(60);
  return ctx;
}

/** Shift `camera`'s photos by `minutes` from the Time shift panel. */
async function shift(ctx, camera = CAMERA, minutes = "30") {
  if (el(ctx, "timeshift-panel").classList.contains("hidden")) click(ctx.window, el(ctx, "btn-toggle-timeshift"));
  el(ctx, "timeshift-camera-select").value = camera;
  el(ctx, "timeshift-minutes-input").value = minutes;
  click(ctx.window, el(ctx, "btn-apply-timeshift"));
  await ctx.settle(60);
}

test("a camera's photos and its clip are asked about and sent by path as one bulk edit; the folder is read again in its new order", async (t) => {
  const ctx = await organize(t);
  ctx.answer = false;
  await shift(ctx);
  assert.match(ctx.questions[0], /^Shift Date Taken \(Tidewater TX R6m2\) 30 minutes later on 2 photos, 1 video\? This changes the photo files .* History lists it as one change and can undo it\.$/);
  assert.deepEqual(shifts(ctx), [], "Cancel sent the shift");
  assert.equal(el(ctx, "timeshift-minutes-input").value, "30", "Cancel kept the minutes");
  ctx.answer = true;
  const before = scans(ctx);
  await shift(ctx);
  assert.deepEqual(shifts(ctx), [{ op: "shift", selection: { paths: [at("MVI_0004.mp4"), at("IMG_0001.jpg"), at("IMG_0002.jpg")] },
    params: { minutes: 30 } }]);
  assert.ok(scans(ctx) > before, "the folder was not read again");
  assert.deepEqual(order(ctx), ["MVI_0004.mp4", "IMG_0001.jpg", "IMG_0003.jpg", "IMG_0002.jpg", "IMG_0005.jpg"], "the new dates' order");
  assert.equal(el(ctx, "timeshift-minutes-input").value, "0", "the minutes are put back once it is written");
  assert.match(statusLine(ctx), /^Shifted Date Taken \(Tidewater TX R6m2\) 30 minutes later on 2 photos, 1 video; 0 errors\./);
  assert.equal(ctx.server.calls.filter((c) => c.url.includes("/api/photos/write")).length, 0, "a shift went through the photo queue");
});

test("every camera, earlier: the folder's photos and its clip", async (t) => {
  const ctx = await organize(t);
  await shift(ctx, "All Cameras", "-90");
  assert.deepEqual(shifts(ctx)[0].selection.paths, ["MVI_0004.mp4", "IMG_0001.jpg", "IMG_0002.jpg", "IMG_0003.jpg", "IMG_0005.jpg"].map(at));
  assert.match(ctx.questions[0], /^Shift Date Taken 90 minutes earlier on 4 photos, 1 video\?/);
});

test("every camera in a folder the library does not hold (Just look): its photos and not its clip, which is never written there", async (t) => {
  const ctx = await organize(t, { membership: JUST_LOOK });
  await shift(ctx, "All Cameras", "-90");
  assert.deepEqual(shifts(ctx)[0].selection.paths, ["IMG_0001.jpg", "IMG_0002.jpg", "IMG_0003.jpg", "IMG_0005.jpg"].map(at));
});

test("a second Apply while the shift is out sends nothing more and says why", async (t) => {
  const ctx = await organize(t);
  ctx.holding = true;
  await shift(ctx);
  assert.equal(el(ctx, "btn-apply-timeshift").disabled, true, "Apply stayed on while the shift was out");
  await shift(ctx, CAMERA, "15");
  assert.equal(shifts(ctx).length, 1, "a second shift went beside the first");
  ctx.finish();
  await ctx.settle(60);
  assert.equal(el(ctx, "btn-apply-timeshift").disabled, false);
});

test("a share that stops part-way: the strip's stopped sentence, and the folder read again", async (t) => {
  const ctx = await organize(t);
  const stopped = "The photo's file did not answer after 1 of 2 photos: the time shift stopped there. History lists what was written.";
  ctx.reply = () => editReply({ op: "shift", total: 2, requested: 2, changed: 1, stopped, error_count: 1,
    errors: [{ id: null, name: "IMG_0002.jpg", why: stopped }] });
  const before = scans(ctx);
  await shift(ctx);
  assert.equal(statusLine(ctx), stopped);
  assert.ok(scans(ctx) > before, "what landed is not shown");
});

test("refused while names are given from tags: the server's sentence, nothing written, the folder as it was", async (t) => {
  const ctx = await organize(t);
  const why = "Names are being given from tags: wait for it to finish, then shift.";
  ctx.server.first("/api/library/bulk-edit", { success: false, error: why }, { status: 409 });
  const before = order(ctx);
  await shift(ctx);
  assert.equal(statusLine(ctx), why);
  assert.deepEqual(order(ctx), before);
  assert.equal(el(ctx, "timeshift-minutes-input").value, "30", "the minutes stay to try again");
});

test("photos holding no Date Taken are said as such, not as already as asked (#3305)", async (t) => {
  const ctx = await organize(t);
  ctx.reply = () => editReply({ op: "shift", total: 4, requested: 4, changed: 3, unchanged: 1 });
  await shift(ctx, "All Cameras");
  assert.match(statusLine(ctx), /^Shifted Date Taken 30 minutes later on 3 photos and videos; 1 had no Date Taken to move; 0 errors\./);
});

test("photos on a share that did not answer are errors: the strip says the run is not all done, never that they had no Date Taken", async (t) => {
  const ctx = await organize(t);
  const why = "its folder could not be reached just now (a network share that did not answer), so nothing was written to it";
  ctx.reply = () => editReply({ op: "shift", total: 2, requested: 2, changed: 0, unchanged: 0, error_count: 2,
    errors: [{ id: null, name: "IMG_0001.jpg", why }, { id: null, name: "IMG_0002.jpg", why }] });
  await shift(ctx);
  assert.match(statusLine(ctx), /2 errors/);
  assert.doesNotMatch(statusLine(ctx), /had no Date Taken/);
  assert.ok(el(ctx, "status-dot").className.includes("error"), "the strip is an error, not ready");
});

test("a folder the library does not hold (Just look): files only in the question", async (t) => {
  const ctx = await organize(t, { membership: { library: "photo_index", folder: FOLDER, photos: 5, photos_held: 0,
    photos_not_held: 5, folders_not_held: 1, first_not_held: FOLDER, ignored: false, mark: "disk_only", suggest_looks: true } });
  ctx.reply = () => editReply({ op: "shift", total: 2, requested: 2, changed: 2, file_only: 2, with_rows: 0 });
  await shift(ctx);
  assert.match(ctx.questions[0], /written to their files only, and History cannot undo those/);
  assert.match(statusLine(ctx), /Written to the files only: .* does not hold this folder\./);
});

const kept = (ctx) => Object.keys(ctx.window.localStorage).filter((key) => key.startsWith("tagpup_cache_"));

for (const held of [true, false]) test(`the page left while a folder's shift is out forgets every kept scan holding its photos (#3323), ${held ? "held" : "Just-look"} folder`, async (t) => {
  const ctx = await organize(t, held ? {} : { membership: JUST_LOOK });
  assert.equal(kept(ctx).length, 1, "the folder's scan is kept");
  ctx.holding = true;
  await shift(ctx);
  assert.equal(shifts(ctx).length, 1, "the shift is out");
  ctx.window.dispatchEvent(new ctx.window.Event("pagehide"));
  assert.deepEqual(kept(ctx), [], "a kept scan holding the photos with their old dates is left");
  ctx.window.dispatchEvent(new ctx.window.Event("pagehide"));
  assert.deepEqual(kept(ctx), [], "the page left twice (bfcache)");
});

test("pagehide with no shift out, or after its reply, forgets nothing of its own", async (t) => {
  const ctx = await organize(t);
  ctx.window.dispatchEvent(new ctx.window.Event("pagehide"));
  assert.equal(kept(ctx).length, 1, "nothing is out: the kept scan stays");
  await shift(ctx);
  await ctx.settle(60);
  const now = kept(ctx).length;
  ctx.window.dispatchEvent(new ctx.window.Event("pagehide"));
  assert.equal(kept(ctx).length, now, "the reply came: pagehide forgets nothing more");
});
