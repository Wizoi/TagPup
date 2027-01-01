/**
 * The clip panel's Convert and Make smaller (MP4) (web/tagpup/clip-convert.js; POST /api/clip/convert, a batch of one on
 * a thread of the server, read by its ticket at /api/clip/converted): C7, the page's side. Convert is offered for a clip
 * the browser does not play whose plan (asked once, by media.js, when it failed) is REENCODE; Make smaller for one that
 * plays with a picture, its plan asked only when it is clicked. The question (TagPup's own) is the plan's `replaces`; the
 * ticket is read until it ends; the clip's record follows its MP4 and the sizes are said. How it fails: rapid clicks (one
 * request), a Cancel at the question (nothing sent), a second click, Enter or an arrow while it is asked and another photo
 * opened under it (the clip asked about is converted), stepping to another photo while it converts (the photo shown now is not
 * touched), the Cancel of one under way (by its ticket), a stamp the clip no longer has (409 changed_on_disk: read
 * again, said), and the clip read again after the server ended its conversion and before the page read that end (tagged
 * since, in another window): the end changes only the name and stamp of a record still naming the file converted (#3331).
 * A scan this browser keeps holding the clip with an older stamp (tagged since, from the phone) holds it under its MP4's
 * name after a Convert that renamed it, its suggestions with it, since no file is left at the old name (#3337); after a
 * Make smaller, which keeps the name, a record with an older stamp is left as it was (the stamp says it is not the file's).
 *
 * An HEVC clip this browser does not decode (its plan says `copy`, its action NOTHING) is offered neither Convert nor
 * Make smaller: it plays from a playable copy (C13, the page's side; docs/plans/hevc-playable-copy.md, H3). One made
 * already (another page's) plays at once, and again when the clip is shown again; else Make a playable copy is offered to
 * the admin (a viewer is told what the browser cannot decode, and nothing more), its click asked once however often
 * clicked and asked again while the server says it is under way, the player pointed at the copy only once it is ready. A
 * refusal (400, 503) is said in its own sentence; a clip left while its copy is made is said nothing of, and plays from
 * its copy when it is shown again. While such a clip plays from no copy, "Why won't this play?" links to the Help's
 * entry (docs/plans/video-help.md), to anyone; gone once the copy plays and on another photo; never for a clip that does
 * not play for another reason. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, CLIP_WRITES, LEAVE_OPEN, answer as replied, pageExports, scanned, convertedAs, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors, recordOf, speedUp } from "./view-page.mjs";

const CLIP_CHANGED = "This clip changed on disk since it was opened (another window, or it was converted already). "
  + "It was read again: look at it, then convert it again.";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

const CLIP = 13;
const MTIME = 1600000123.5;
const MB = 1024 * 1024;
const OLD = "D:\\Library\\2020\\Event 01\\IMG_13.wmv";
const NEW = "D:\\Library\\2020\\Event 01\\IMG_13.mp4";
const REPLACES = "IMG_13.wmv is replaced by an MP4 of it; the original is deleted for good once its copy is verified.";
const el = (ctx, id) => ctx.document.getElementById(id);
const video = (ctx) => el(ctx, "main-video");
const status = (ctx) => el(ctx, "status-text").textContent;
const shown = (ctx, id) => !el(ctx, id).classList.contains("hidden");
/** The sentences the batch strip shows (the one under the status line, with History and Dismiss). */
const stripSaid = (ctx) => [...ctx.document.querySelectorAll(".batch-strip-sentence")].map((each) => each.textContent);
const callsTo = (ctx, path) => ctx.server.calls.filter((call) => call.url.split("?")[0].endsWith(path));

/**
 * A view of eight photos, the third a .wmv clip of 120 MB; the player's pause() and load() stubbed (jsdom has neither).
 * The server converts: `ctx.ends` is what /api/clip/converted answers, in turn (the last one kept), each a body or a
 * function returning one.
 */
async function viewWithAClip(t, { plan = { action: "REENCODE", sentence: "It needs converting.", replaces: REPLACES }, path = OLD, now = () => ({}), me } = {}) {
  const ctx = await loadViewPage(t, {
    search: "?view=all",
    me,
    cardExtra: (id) => ({ media: id === CLIP ? "video" : "photo" }),
    onPhoto: (id) => ({
      photo: recordOf(id, id === CLIP ? clipRecord({ path, ...now() }) : {}),
    }),
    before: (window) => {
      window.HTMLMediaElement.prototype.pause = () => {};
      window.HTMLMediaElement.prototype.load = () => {};
    },
  });
  speedUp(ctx);
  // Every sentence the status line said: a success's is transient, gone again after its few seconds (made fast here).
  ctx.said = [];
  new ctx.window.MutationObserver(() => ctx.said.push(status(ctx)))
    .observe(el(ctx, "status-text"), { childList: true, characterData: true, subtree: true });
  ctx.ends = [{ done: false }];
  // The page's question (dialog.js askYes), answered yes unless a test says otherwise (ctx.dialogs.answer): its words.
  ctx.dialogs.answer = true;
  Object.defineProperty(ctx, "confirmed", { get: () => ctx.dialogs.asked.map((question) => question.text) });
  ctx.server
    .first("/api/video-file", {}, { status: 206 })
    .first("/api/clip/convert", { success: true, ticket: 7, library: "photo_index" })
    .first("/api/clip/converted", () => {
      const next = ctx.ends.length > 1 ? ctx.ends.shift() : ctx.ends[0];
      return typeof next === "function" ? next() : next;
    })
    .first("/api/clip/convert-plan", () => plan)
    .first("/api/activity/batches/cancel", { success: true });
  return ctx;
}

const open = async (ctx, id) => {
  ctx.cardById(id).querySelector(".btn-thumbnail-detail").click();
  await ctx.settle(80);
};
/** The browser cannot play it (a format error): media.js asks its plan. */
const fails = async (ctx) => {
  Object.defineProperty(video(ctx), "error", { value: { code: 4 }, configurable: true });
  video(ctx).dispatchEvent(new ctx.window.Event("error"));
  await ctx.settle(40);
};
/** It plays, with a picture `width` wide. */
const plays = async (ctx, width = 160) => {
  Object.defineProperty(video(ctx), "videoWidth", { value: width, configurable: true });
  video(ctx).dispatchEvent(new ctx.window.Event("loadeddata"));
  await ctx.settle(20);
};
const press = async (ctx, key) => {
  ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
  await ctx.settle(120);
};
const converted = { done: true, success: true, new_path: NEW, renamed: true, size_before: 120 * MB, size_after: 18 * MB, mtime: 1700000000.25, size: 18 * MB };
/** The clip's record as the library gives it, at `path` (its file's name with it), `own` over the rest. */
const clipRecord = ({ path, ...own }) => ({ media: "video", filename: path.split("\\").pop(), path, mtime: MTIME, size: 120 * MB,
  writes: CLIP_WRITES, tags: [], ...own });

describe("the clip panel's Convert and Make smaller (MP4)", () => {
  test("a clip the browser cannot play, planned REENCODE: Convert offered, confirmed by its `replaces`, read to its end, followed to its MP4", async (t) => {
    const ctx = await viewWithAClip(t);
    await open(ctx, CLIP);
    assert.equal(shown(ctx, "btn-clip-convert"), false, "nothing offered before the plan is read");
    await fails(ctx);
    assert.equal(shown(ctx, "clip-help"), false, "a clip that needs converting is not sent to the graphics card's help");
    assert.equal(shown(ctx, "btn-clip-convert"), true, "Convert is offered");
    assert.equal(shown(ctx, "btn-clip-shrink"), false, "Make smaller is not");
    assert.equal(callsTo(ctx, "/api/clip/convert-plan").length, 1, "the plan media.js asked is the one used");

    el(ctx, "btn-clip-convert").click();
    el(ctx, "btn-clip-convert").click();
    await ctx.settle(5);
    assert.deepEqual(ctx.confirmed, [REPLACES], "the question is the plan's sentence, asked once");
    assert.deepEqual(ctx.dialogs.asked.map((question) => [question.title, question.choices]),
      [["Convert IMG_13.wmv?", [["cancel", "Cancel"], ["ok", "Convert"]]]], "it names the clip and its verb");
    assert.equal(el(ctx, "btn-clip-convert").disabled, true, "the buttons are inert while it is under way");
    await ctx.until(() => callsTo(ctx, "/api/clip/convert").length > 0);
    assert.equal(callsTo(ctx, "/api/clip/convert").length, 1, "rapid clicks send one conversion");
    assert.deepEqual(callsTo(ctx, "/api/clip/convert")[0].body, { id: CLIP, mode: "convert", stamp: { mtime: MTIME, size: 120 * MB } });
    assert.equal(callsTo(ctx, "/api/clip/convert-plan").length, 1, "the plan is not asked a second time");
    assert.ok(await ctx.until(() => shown(ctx, "btn-clip-convert-cancel") && callsTo(ctx, "/api/clip/converted").length >= 2));
    assert.match(el(ctx, "clip-convert-note").textContent, /Converting IMG_13\.wmv/);
    ctx.ends = [converted];

    assert.ok(await ctx.until(() => ctx.said.some((each) => /Converted/.test(each))), `the end is said (${ctx.said})`);
    assert.ok(ctx.said.includes("Converted IMG_13.mp4: 120 MB to 18.0 MB"), ctx.said.join(" | "));
    assert.deepEqual(stripSaid(ctx), ["Converted IMG_13.mp4: 120 MB to 18.0 MB"], "the strip says the page's sentence, with the file's name");
    assert.ok(callsTo(ctx, "/api/clip/converted").length >= 3, "its ticket is read until it ends");
    assert.ok(callsTo(ctx, "/api/clip/converted").every((call) => call.url.endsWith("?ticket=7")));
    const record = ctx.state.folderPhotos.find((photo) => photo.id === CLIP);
    assert.equal(record.path, NEW, "the clip's record follows its MP4");
    assert.equal(record.mtime, converted.mtime, "and takes its stamp, the next write's");
    assert.equal(ctx.state.activePhotoPath, NEW, "the panel shows it under its new name");
    assert.ok((video(ctx).getAttribute("src") || "").includes(`v=${encodeURIComponent(converted.mtime)}`), "and plays the MP4, asked by its new stamp");
    assert.equal(shown(ctx, "btn-clip-convert-cancel"), false);
    assert.equal(shown(ctx, "clip-convert-note"), false);
    const asked = callsTo(ctx, "/api/clip/converted").length;
    await ctx.settle(120);
    assert.equal(callsTo(ctx, "/api/clip/converted").length, asked, "the reading stops at its end");
  });

  test("a conversion done whose original stayed says so as a sentence of its own: a capital, one full stop", async (t) => {
    const ctx = await viewWithAClip(t);
    await open(ctx, CLIP);
    await fails(ctx);
    ctx.ends = [convertedAs("end", "original_kept", converted)];
    el(ctx, "btn-clip-convert").click();
    const expected = "Converted IMG_13.mp4: 120 MB to 18.0 MB. It was converted, but its original changed meanwhile (another program "
      + "wrote it), so it is not deleted: it and its verified copy are both kept, and the next sync finds it as a clip of its own.";
    assert.ok(await ctx.until(() => stripSaid(ctx).length > 0), "the end is said");
    assert.deepEqual(stripSaid(ctx), [expected]);
  });

  test("a clip that plays with a picture: Make smaller offered, nothing asked until it is clicked; a shrink no smaller says the server's sentence", async (t) => {
    const ctx = await viewWithAClip(t, { plan: { action: "NOTHING", sentence: "", replaces: REPLACES } });
    await open(ctx, CLIP);
    await plays(ctx);
    assert.equal(shown(ctx, "btn-clip-shrink"), true, "Make smaller is offered");
    assert.equal(shown(ctx, "btn-clip-convert"), false);
    assert.equal(callsTo(ctx, "/api/clip/convert-plan").length, 0, "a clip that plays asks nothing of ffprobe");

    const LEFT = "its MP4 came out no smaller than it is: left as it is";
    ctx.ends = [{ done: true, success: false, error: LEFT, size_before: 120 * MB, size_after: 130 * MB }];
    el(ctx, "btn-clip-shrink").click();
    assert.ok(await ctx.until(() => callsTo(ctx, "/api/clip/convert").length > 0));
    assert.equal(callsTo(ctx, "/api/clip/convert-plan").length, 1, "its plan is asked once, at the click");
    assert.deepEqual(ctx.confirmed, [REPLACES]);
    assert.equal(callsTo(ctx, "/api/clip/convert")[0].body.mode, "shrink");
    assert.ok(await ctx.until(() => status(ctx).includes(LEFT)), `the server's sentence is said (${status(ctx)})`);
    assert.deepEqual(stripSaid(ctx), [`Could not convert IMG_13.wmv: ${LEFT}`], "the strip names the file and gives the server's sentence");
    assert.equal(ctx.state.folderPhotos.find((photo) => photo.id === CLIP).path, OLD, "the clip is left as it is");
    assert.equal(el(ctx, "btn-clip-shrink").disabled, false, "it may be asked again");
  });

  test("a clip that fails and is planned NOTHING (damaged) offers neither; Cancel at the question sends nothing", async (t) => {
    const ctx = await viewWithAClip(t, { plan: { action: "NOTHING", sentence: "Its file may be damaged.", replaces: REPLACES } });
    await open(ctx, CLIP);
    await fails(ctx);
    assert.equal(shown(ctx, "btn-clip-convert") || shown(ctx, "btn-clip-shrink"), false, "a clip that does not play and needs nothing offers no conversion");
    assert.equal(shown(ctx, "clip-help"), false, "a damaged clip is not sent to the graphics card's help");

    const other = await viewWithAClip(t);
    other.dialogs.answer = false;
    await open(other, CLIP);
    await fails(other);
    el(other, "btn-clip-convert").click();
    await other.settle(60);
    assert.deepEqual(other.confirmed, [REPLACES]);
    assert.equal(callsTo(other, "/api/clip/convert").length, 0, "Cancel at the question sends nothing");
    assert.equal(el(other, "btn-clip-convert").disabled, false);
  });

  test("its question open: a second click, Enter and an arrow ask nothing more; another photo opened under it, the yes converts the clip asked about", async (t) => {
    const ctx = await viewWithAClip(t);
    ctx.dialogs.answer = LEAVE_OPEN;
    await open(ctx, CLIP);
    await fails(ctx);
    el(ctx, "btn-clip-convert").click();
    await ctx.settle(5);
    el(ctx, "btn-clip-convert").click();
    await press(ctx, "Enter");
    await press(ctx, "ArrowRight");
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 1, "asked twice");
    assert.equal(ctx.state.activePhotoPath, OLD, "an arrow stepped under the question");
    assert.equal(callsTo(ctx, "/api/clip/convert").length, 0, "sent before the answer");
    pageExports(ctx.window, "web/tagpup/photo.js").openLibraryPhoto(14);
    await ctx.settle(80);
    const here = ctx.state.activePhotoPath;
    assert.notEqual(here, OLD, "another photo opened");
    ctx.document.querySelector(".page-question .btn-primary").click();
    assert.ok(await ctx.until(() => callsTo(ctx, "/api/clip/convert").length > 0), "the yes sent nothing");
    await ctx.settle(20);
    assert.equal(callsTo(ctx, "/api/clip/convert").length, 1, "one conversion");
    assert.deepEqual(callsTo(ctx, "/api/clip/convert")[0].body, { id: CLIP, mode: "convert", stamp: { mtime: MTIME, size: 120 * MB } },
      "the clip asked about is the one converted");
    assert.equal(ctx.dialogs.asked.length, 1);
    assert.equal(ctx.state.activePhotoPath, here, "the photo shown now stays shown");
  });

  test("another photo opened under the question, the yes refused 409 (changed on disk): the clip is said, the open photo's record and its save left alone", async (t) => {
    const ctx = await viewWithAClip(t);
    ctx.dialogs.answer = LEAVE_OPEN;
    await open(ctx, CLIP);
    await fails(ctx);
    ctx.server.first("/api/clip/convert", { success: false, error: "This video changed on disk.", changed_on_disk: true }, { status: 409 });
    el(ctx, "btn-clip-convert").click();
    await ctx.settle(5);
    pageExports(ctx.window, "web/tagpup/photo.js").openLibraryPhoto(14);
    await ctx.settle(80);
    const here = ctx.state.activePhotoPath;
    ctx.document.querySelector(".page-question .btn-primary").click();
    assert.ok(await ctx.until(() => status(ctx) === CLIP_CHANGED), `said (${status(ctx)})`);
    assert.ok(ctx.state.folderPhotos.some((photo) => photo.path === here), "the open photo's record was replaced by the clip's");
    assert.equal(ctx.state.activePhotoPath, here);
    const title = el(ctx, "input-photo-title");
    title.value = "Harbour at dusk";
    title.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    await ctx.settle(10);
    const before = ctx.server.calls.length;
    await pageExports(ctx.window, "web/tagpup/edits.js").saveDetailEdits();
    await ctx.settle(50);
    assert.ok(ctx.server.calls.slice(before).some((call) => call.url.split("?")[0].endsWith("/api/photos/write")),
      "the title typed on the open photo was not sent");
  });

  test("the yes refused 409 while another photo is open: the clip's card in the grid takes what the library holds now (#4193)", async (t) => {
    let title = "";
    const ctx = await viewWithAClip(t, { now: () => ({ title }) });
    ctx.dialogs.answer = LEAVE_OPEN;
    await open(ctx, CLIP);
    await fails(ctx);
    ctx.server.first("/api/clip/convert", { success: false, error: "This video changed on disk.", changed_on_disk: true }, { status: 409 });
    el(ctx, "btn-clip-convert").click();
    await ctx.settle(5);
    pageExports(ctx.window, "web/tagpup/photo.js").openLibraryPhoto(14);
    await ctx.settle(80);
    assert.equal(ctx.state.library.cards.get(CLIP).title || "", "");
    title = "Harbour at dusk";   // another window gave the clip a title: why the stamp was refused
    ctx.document.querySelector(".page-question .btn-primary").click();
    assert.ok(await ctx.until(() => status(ctx) === CLIP_CHANGED), `said (${status(ctx)})`);
    assert.equal(ctx.state.library.cards.get(CLIP).title, "Harbour at dusk", "the card kept its old title until Refresh view");
  });

  test("a yes the server refuses (503: the share asleep) is said, the clip left as it is, and Convert may be pressed again", async (t) => {
    const ctx = await viewWithAClip(t);
    // The route itself: a string route is a prefix, and would answer the plan and the ticket read too.
    ctx.server.first((url) => /\/api\/clip\/convert(\?|$)/.test(url),
      { success: false, error: "the share did not answer" }, { status: 503 });
    await open(ctx, CLIP);
    await fails(ctx);
    el(ctx, "btn-clip-convert").click();
    assert.ok(await ctx.until(() => /the share did not answer/.test(status(ctx))), ctx.said.join(" | "));
    assert.equal(status(ctx), "Not converted: the share did not answer", ctx.said.join(" | "));
    const queued = [...ctx.document.querySelectorAll(".write-queue-state")].map((each) => each.textContent);
    assert.ok(queued.includes("failed: Not converted: the share did not answer"), `the queue's line (${queued.join(" | ")})`);
    assert.equal(ctx.state.folderPhotos.find((photo) => photo.id === CLIP).path, OLD);
    assert.equal(el(ctx, "btn-clip-convert").disabled, false, "it may be asked again");
    assert.equal(shown(ctx, "clip-convert-note"), false, "no line of a conversion under way is left");
  });

  test("stepped to another photo while it converts: its end is taken by the clip's record, the photo shown now is not touched", async (t) => {
    const ctx = await viewWithAClip(t);
    let finish;
    ctx.ends = [() => new Promise((resolve) => { finish = resolve; })];
    await open(ctx, CLIP);
    await fails(ctx);
    el(ctx, "btn-clip-convert").click();
    assert.ok(await ctx.until(() => finish !== undefined), "the ticket is being read");
    await press(ctx, "ArrowRight");
    const here = ctx.state.activePhotoPath;
    assert.notEqual(here, OLD, "stepped on");
    assert.equal(shown(ctx, "btn-clip-convert-cancel"), false, "a photo shows no conversion of another");
    finish(converted);
    assert.ok(await ctx.until(() => ctx.said.some((each) => /Converted/.test(each))));
    assert.equal(ctx.state.activePhotoPath, here, "the photo shown now stays shown");
    assert.equal(video(ctx).getAttribute("src"), null, "and no clip is played in its place");
    const now = ctx.state.folderPhotos.find((photo) => ctx.state.activePhotoPath === photo.path);
    assert.ok(now && now.id !== CLIP && now.path !== NEW, "its record is its own");
    assert.ok(ctx.cardsAsked.some((ids) => ids.includes(CLIP)), "the clip's card is asked for again under its new name");
  });

  test("Cancel while it converts: asked of the server by its ticket, and the end it reaches said", async (t) => {
    const ctx = await viewWithAClip(t);
    await open(ctx, CLIP);
    await fails(ctx);
    el(ctx, "btn-clip-convert").click();
    assert.ok(await ctx.until(() => shown(ctx, "btn-clip-convert-cancel")));
    el(ctx, "btn-clip-convert-cancel").click();
    await ctx.settle(20);
    const cancels = callsTo(ctx, "/api/activity/batches/cancel");
    assert.equal(cancels.length, 1);
    assert.deepEqual(cancels[0].body, { library: "photo_index", ticket: 7 });
    assert.ok(!cancels[0].url.startsWith("/photo_index/"), "asked of the site, naming its library");
    assert.equal(el(ctx, "btn-clip-convert-cancel").disabled, true, "pressed once");
    ctx.ends = [{ done: true, success: false, error: "Cancelled: IMG_13.wmv is left as it is." }];
    assert.ok(await ctx.until(() => /Cancelled/.test(status(ctx))), `its end is said (${status(ctx)})`);
    assert.deepEqual(stripSaid(ctx), ["Could not convert IMG_13.wmv: Cancelled: IMG_13.wmv is left as it is."]);
    assert.equal(ctx.state.folderPhotos.find((photo) => photo.id === CLIP).path, OLD);
    assert.equal(el(ctx, "btn-clip-convert").disabled, false);
  });

  test("a copy whose share did not answer for its size is said without one, not as 1 MB", async (t) => {
    const ctx = await viewWithAClip(t, { plan: { action: "NOTHING", sentence: "", replaces: REPLACES } });
    await open(ctx, CLIP);
    await plays(ctx);
    ctx.ends = [{ ...converted, size_after: null }];
    el(ctx, "btn-clip-shrink").click();
    assert.ok(await ctx.until(() => stripSaid(ctx).length > 0));
    assert.deepEqual(stripSaid(ctx), ["Made smaller IMG_13.mp4: 120 MB"]);
  });

  test("Make smaller says so in the strip, with the sizes as the Size line says them (#6610); no photo count is ever said for a conversion", async (t) => {
    const ctx = await viewWithAClip(t, { plan: { action: "NOTHING", sentence: "", replaces: REPLACES } });
    await open(ctx, CLIP);
    await plays(ctx);
    ctx.ends = [{ ...converted, size_after: 4 * MB }];
    el(ctx, "btn-clip-shrink").click();
    assert.ok(await ctx.until(() => stripSaid(ctx).length > 0));
    assert.deepEqual(stripSaid(ctx), ["Made smaller IMG_13.mp4: 120 MB to 4.0 MB"]);
    assert.ok(!/photo/.test(stripSaid(ctx)[0]));
  });

  for (const [what, path, end] of [
    ["Convert, its MP4 a name of its own", OLD, converted],
    ["Make smaller, an MP4 keeping its name", NEW, { ...converted, new_path: NEW, renamed: false }],
  ]) {
    test(`${what}: the clip read again after the server ended it and tagged since keeps its tags and stamp when the page reads the end`, async (t) => {
      const ctx = await viewWithAClip(t, path === OLD ? { path } : { path, plan: { action: "NOTHING", sentence: "", replaces: REPLACES } });
      let finish;
      ctx.ends = [() => new Promise((resolve) => { finish = resolve; })];
      await open(ctx, CLIP);
      if (path === OLD) await fails(ctx); else await plays(ctx);
      el(ctx, path === OLD ? "btn-clip-convert" : "btn-clip-shrink").click();
      assert.ok(await ctx.until(() => finish !== undefined), "the ticket is being read");
      // The server has ended the conversion; the clip, read again before this page reads that end, is its MP4 as the
      // library holds it now: tagged since (another window), its stamp the one that save left.
      const since = clipRecord({ path: NEW, mtime: end.mtime + 60, size: end.size + 512, tags: ["Places/Harbour"] });
      ctx.server.first("/api/library/photo", (url) => {
        const id = Number(url.match(/id=(\d+)/)[1]);
        return { photo: recordOf(id, id === CLIP ? since : {}) };
      });
      await press(ctx, "ArrowRight");
      await press(ctx, "ArrowLeft");
      assert.equal(ctx.state.folderPhotos.find((photo) => photo.id === CLIP).mtime, since.mtime, "the clip was not read again");
      finish(end);
      assert.ok(await ctx.until(() => ctx.said.some((each) => /(Converted|Made smaller) IMG_13\.mp4/.test(each))), ctx.said.join(" | "));
      const record = ctx.state.folderPhotos.find((photo) => photo.id === CLIP);
      assert.deepEqual([record.path, record.filename, record.tags, record.mtime, record.size],
        [NEW, "IMG_13.mp4", ["Places/Harbour"], since.mtime, since.size],
        "the record from the click was copied over the clip as the library holds it now");
    });
  }

  for (const [what, path, end] of [
    ["Convert, its MP4 a name of its own", OLD, converted],
    ["Make smaller, an MP4 keeping its name", NEW, { ...converted, new_path: NEW, renamed: false }],
  ]) {
    test(`${what}: a scan this browser keeps holding the clip with an older stamp, when the conversion ends`, async (t) => {
      const ctx = await viewWithAClip(t, path === OLD ? { path } : { path, plan: { action: "NOTHING", sentence: "", replaces: REPLACES } });
      // The clip's folder kept by this browser from before the clip was tagged on the phone: its stamp older than the one
      // the panel converts from, its suggestions under the name it had.
      const { folderCacheKey, CACHE_VERSION } = pageExports(ctx.window, "web/tagpup/cache.js");
      const key = folderCacheKey("D:\\Library\\2020\\Event 01");
      const older = scanned(clipRecord({ path, mtime: MTIME - 600, size: 120 * MB - 512, taken: "2020:01:01 10:00:00" }));
      const offer = { tags: [{ tag: "Places/Harbour", score: 0.9 }], people: [], title: "" };
      ctx.window.localStorage.setItem(key, JSON.stringify({ version: CACHE_VERSION, timestamp: Date.now(), photos: [older],
        suggestions: { [path]: offer }, inMemory: false }));
      ctx.ends = [end];
      await open(ctx, CLIP);
      if (path === OLD) await fails(ctx); else await plays(ctx);
      el(ctx, path === OLD ? "btn-clip-convert" : "btn-clip-shrink").click();
      assert.ok(await ctx.until(() => ctx.said.some((each) => /(Converted|Made smaller) IMG_13\.mp4/.test(each))), ctx.said.join(" | "));
      const kept = JSON.parse(ctx.window.localStorage.getItem(key));
      const record = kept.photos[0];
      if (path === OLD) {
        assert.deepEqual([record.path, record.filename, record.mtime, record.size], [NEW, "IMG_13.mp4", end.mtime, end.size],
          "the kept scan holds the clip under a name no file has");
        assert.deepEqual(Object.keys(kept.suggestions), [NEW], "its suggestions stayed under the old name");
      } else {
        assert.deepEqual([record.path, record.filename, record.mtime, record.size], [NEW, "IMG_13.mp4", older.mtime, older.size],
          "a record with a stamp the file did not have took the conversion's");
        assert.deepEqual(Object.keys(kept.suggestions), [NEW]);
      }
    });
  }

  test("a stamp the clip no longer has (409 changed_on_disk): nothing converted, the clip read again and the owner told", async (t) => {
    const ctx = await viewWithAClip(t);
    await open(ctx, CLIP);
    await fails(ctx);
    ctx.server.first("/api/clip/convert", { success: false, error: "This video changed on disk.", changed_on_disk: true }, { status: 409 });
    const read = ctx.photosAsked.length;
    el(ctx, "btn-clip-convert").click();
    assert.ok(await ctx.until(() => /changed on disk since it was opened/.test(status(ctx))), `said (${status(ctx)})`);
    assert.ok(ctx.photosAsked.length > read, "the clip is read again");
    assert.equal(callsTo(ctx, "/api/clip/converted").length, 0, "no ticket is read");
    assert.equal(el(ctx, "btn-clip-convert").disabled, false);
  });
});

const PIXEL = "D:\\Library\\2026\\Ferry\\PXL_20261220_101500123.mp4";
const HEVC = "This video is HEVC: this browser shows its picture only where it can decode HEVC on the graphics card (in Chrome, "
  + "chrome://gpu shows whether it can).";
const COPY_OFFERED = "Make a playable copy to watch it here: the original stays as it is.";
const COPY_PLAYING = "Playing a copy of this video made for this browser: the original stays as it is.";
const NO_COPY = "There is no playable copy of this video yet: ask for one first.";
/** The copy's modified time, as /api/video-file's Last-Modified gives it (whole seconds), and as POST's `v` gives it. */
const COPY_MODIFIED = "Sun, 20 Dec 2026 10:15:00 GMT";
const COPY_V = 1797761700;
const VIEWER = { success: true, this_pc: false, role: "viewer", can: ["view"] };

/**
 * The view of eight photos, the third a Pixel's HEVC clip (.mp4) whose plan says `copy`. `ctx.copy.made` says whether
 * the server holds its playable copy (a byte of it answered 206 with its Last-Modified, else 404); `ctx.copy.answers`,
 * what POST /api/clip/playable-copy answers, in turn (the last one kept).
 */
async function viewWithAnHevcClip(t, { made = false, me } = {}) {
  const ctx = await viewWithAClip(t, { path: PIXEL, me,
    plan: { action: "NOTHING", sentence: HEVC, replaces: "Make smaller replaces the original.", copy: true } });
  ctx.copy = { made, answers: [{ under_way: true }] };
  ctx.server
    .first(/copy=playable/, () => (ctx.copy.made ? {} : ctx.copy.refused ? replied(400, { success: false, error: ctx.copy.refused }) : replied(404, { success: false, error: NO_COPY })),
      { status: 206, headers: { "Last-Modified": COPY_MODIFIED } })
    .first("/api/clip/playable-copy", () => {
      const next = ctx.copy.answers.length > 1 ? ctx.copy.answers.shift() : ctx.copy.answers[0];
      return typeof next === "function" ? next() : next;
    });
  return ctx;
}
const src = (ctx) => video(ctx).getAttribute("src") || "";
const fromItsCopy = (ctx, v) => src(ctx).endsWith(`/api/video-file?id=${CLIP}&v=${encodeURIComponent(v)}&copy=playable`);
const asks = (ctx) => callsTo(ctx, "/api/clip/playable-copy");

describe("an HEVC clip this browser does not decode plays from its playable copy", () => {
  test("no copy yet: offered to the admin with what the browser cannot decode; rapid clicks ask once, asked again while it is made, played only once it is ready", async (t) => {
    const ctx = await viewWithAnHevcClip(t);
    await open(ctx, CLIP);
    await plays(ctx, 0);                  // its sound, and no picture
    await ctx.settle(40);
    assert.equal(shown(ctx, "btn-clip-copy"), true, "Make a playable copy is offered");
    assert.equal(shown(ctx, "clip-help"), true, "and the Help's entry on why it does not play is linked");
    assert.deepEqual(["href", "target", "rel"].map((name) => el(ctx, "clip-help").getAttribute(name)),
      ["/help#video-will-not-play", "_blank", "noopener noreferrer"], "at the door's root, in a tab of its own");
    assert.equal(shown(ctx, "btn-clip-convert") || shown(ctx, "btn-clip-shrink"), false, "a phone's original is never offered to be replaced");
    assert.equal(status(ctx), `${HEVC} ${COPY_OFFERED}`);
    assert.equal(asks(ctx).length, 0, "nothing is made until the owner clicks");

    el(ctx, "btn-clip-copy").click();
    el(ctx, "btn-clip-copy").click();
    await ctx.settle(5);
    assert.deepEqual(asks(ctx).map((call) => call.body), [{ id: CLIP }], "two clicks: one ask, by the clip's id");
    assert.equal(el(ctx, "btn-clip-copy").disabled, true);
    assert.match(el(ctx, "clip-convert-note").textContent, /^Making a playable copy of this video\.\.\./);
    assert.equal(fromItsCopy(ctx, COPY_V), false, "the player is not pointed at a copy that is not there yet");
    assert.ok(src(ctx).includes(`id=${CLIP}&v=${encodeURIComponent(MTIME)}`) && !src(ctx).includes("copy="), "it plays the clip itself meanwhile");

    await ctx.settle(60);
    assert.ok(asks(ctx).length >= 2, "asked again while under way: each ask joins the making");
    ctx.copy.made = true;
    ctx.copy.answers = [{ ready: true, v: COPY_V }];
    assert.ok(await ctx.until(() => fromItsCopy(ctx, COPY_V)), `the copy plays once it is ready (${src(ctx)})`);
    const asked = asks(ctx).length;
    await plays(ctx, 320);
    await ctx.settle(100);
    assert.equal(asks(ctx).length, asked, "nothing is asked once it is ready");
    assert.ok(ctx.said.includes(COPY_PLAYING), "the owner is told it is a copy, the original kept");
    assert.equal(shown(ctx, "btn-clip-copy") || shown(ctx, "btn-clip-shrink") || shown(ctx, "clip-convert-note"), false,
      "the copy playing offers nothing: not another copy, not Make smaller of the original");
    assert.equal(shown(ctx, "clip-help"), false, "the copy plays: nothing to explain");
  });

  test("a copy made already (by another page) plays at once, nothing offered; shown again after another photo, it plays from it without asking", async (t) => {
    const ctx = await viewWithAnHevcClip(t, { made: true });
    await open(ctx, CLIP);
    await plays(ctx, 0);
    await ctx.settle(40);
    const v = Date.parse(COPY_MODIFIED) / 1000;
    assert.ok(fromItsCopy(ctx, v), `plays from its copy (${src(ctx)})`);
    assert.equal(asks(ctx).length, 0, "nothing made");
    assert.equal(shown(ctx, "btn-clip-copy"), false);
    assert.equal(shown(ctx, "clip-help"), false, "a clip playing from its copy links no help");
    assert.ok(!ctx.said.includes(`${HEVC} ${COPY_OFFERED}`), "no offer said of a clip that plays");

    await press(ctx, "ArrowRight");
    assert.equal(src(ctx), "", "another photo: the copy let go");
    await press(ctx, "ArrowLeft");
    assert.ok(fromItsCopy(ctx, v), "the clip shown again plays from its copy at once");
    assert.equal(callsTo(ctx, "/api/clip/convert-plan").length, 1, "its plan is not asked again");
  });

  test("a clip the library holds no document id of is said why no copy can be kept, not offered one it cannot keep", async (t) => {
    const NO_ID = "This video has no document id in the library, so no playable copy can be kept of it.";
    const ctx = await viewWithAnHevcClip(t);
    ctx.copy.refused = NO_ID;
    await open(ctx, CLIP);
    await plays(ctx, 0);
    await ctx.settle(40);
    assert.equal(shown(ctx, "btn-clip-copy"), false, "no button for a copy that can never be kept");
    assert.equal(status(ctx), `${HEVC} ${NO_ID}`);
    assert.equal(shown(ctx, "clip-help"), true, "the graphics card's fix still applies: the Help is linked");
  });

  test("a copy gone from the cache while the page keeps it: the clip plays from itself again and the offer shows its button", async (t) => {
    const ctx = await viewWithAnHevcClip(t, { made: true });
    await open(ctx, CLIP);
    await plays(ctx, 0);
    await ctx.settle(40);
    assert.ok(fromItsCopy(ctx, Date.parse(COPY_MODIFIED) / 1000), "plays from its copy");
    ctx.copy.made = false;
    await fails(ctx);
    Object.defineProperty(video(ctx), "error", { value: null, configurable: true });   // a new src clears the player's error
    await plays(ctx, 0);
    await ctx.settle(40);
    assert.ok(!src(ctx).includes("copy="), `back on the clip's own route (${src(ctx)})`);
    assert.equal(shown(ctx, "btn-clip-copy"), true, "the copy may be asked for again");
  });

  test("a viewer is told what this browser cannot decode, and is offered nothing it may not ask", async (t) => {
    const ctx = await viewWithAnHevcClip(t, { me: VIEWER });
    await open(ctx, CLIP);
    await plays(ctx, 0);
    await ctx.settle(40);
    assert.equal(status(ctx), HEVC, "the plan's sentence alone");
    assert.equal(ctx.document.documentElement.dataset.may, "view");
    assert.equal(el(ctx, "btn-clip-copy").dataset.needs, "admin", "the button is the admin's: the page's style hides it from a viewer");
    assert.equal(shown(ctx, "clip-help"), true, "the Help is linked to a viewer too: its fix is the viewer's own browser");
    assert.equal(el(ctx, "clip-help").dataset.needs, undefined, "nothing hides it from a viewer");
  });

  test("the Help's link follows the clip shown: gone on another photo, back with the clip, gone when its copy plays", async (t) => {
    const ctx = await viewWithAnHevcClip(t);
    await open(ctx, CLIP);
    await plays(ctx, 0);
    await ctx.settle(40);
    assert.equal(shown(ctx, "clip-help"), true);
    await press(ctx, "ArrowRight");
    assert.equal(shown(ctx, "clip-help"), false, "another photo links no help");
    await press(ctx, "ArrowLeft");
    await plays(ctx, 0);
    await ctx.settle(40);
    assert.equal(shown(ctx, "clip-help"), true, "the clip shown again, still without a picture: linked again");
    ctx.copy.answers = [{ ready: true, v: COPY_V }];
    ctx.copy.made = true;
    el(ctx, "btn-clip-copy").click();
    assert.ok(await ctx.until(() => fromItsCopy(ctx, COPY_V)), "its copy plays");
    assert.equal(shown(ctx, "clip-help"), false, "the copy plays: the link goes with the button");
  });

  for (const [code, error] of [[400, "This video has no document id in the library, so no playable copy can be kept of it."],
    [503, "This video was changed while its playable copy was made, so the copy was not kept: ask again."]]) {
    test(`a refusal (${code}) is said in its own sentence, and the copy may be asked for again`, async (t) => {
      const ctx = await viewWithAnHevcClip(t);
      await open(ctx, CLIP);
      await plays(ctx, 0);
      await ctx.settle(40);
      ctx.copy.answers = [replied(code, { success: false, error })];
      el(ctx, "btn-clip-copy").click();
      assert.ok(await ctx.until(() => status(ctx).includes(error)), `said (${status(ctx)})`);
      assert.equal(status(ctx), `No playable copy of this video was made. ${error}`);
      await ctx.settle(100);
      assert.equal(asks(ctx).length, 1, "the asking ends: an ask after a 503 would start the making again");
      assert.equal(el(ctx, "btn-clip-copy").disabled, false, "it may be asked for again");
      assert.equal(shown(ctx, "clip-convert-note"), false);
    });
  }

  test("another photo shown while its copy is made: a refusal says nothing of it; a copy made meanwhile plays when the clip is shown again", async (t) => {
    const ctx = await viewWithAnHevcClip(t);
    await open(ctx, CLIP);
    await plays(ctx, 0);
    await ctx.settle(40);
    el(ctx, "btn-clip-copy").click();
    await ctx.settle(5);
    await press(ctx, "ArrowRight");
    ctx.copy.answers = [replied(503, { success: false, error: "This video was not made ready: TagPup was updating. Ask again." })];
    await ctx.settle(100);
    assert.equal(ctx.state.clipConvert.copying[String(CLIP)], undefined, "the asking ended");
    assert.doesNotMatch(status(ctx), /No playable copy|updating/, "nothing said of the clip left");

    await press(ctx, "ArrowLeft");
    await plays(ctx, 0);
    await ctx.settle(40);
    ctx.copy.answers = [{ under_way: true }];
    el(ctx, "btn-clip-copy").click();
    await ctx.settle(5);
    await press(ctx, "ArrowRight");
    ctx.copy.made = true;
    ctx.copy.answers = [{ ready: true, v: COPY_V }];
    await ctx.settle(100);
    assert.equal(src(ctx), "", "the photo shown now is not given the copy");
    assert.ok(!ctx.said.includes(COPY_PLAYING), "nor told of it");
    await press(ctx, "ArrowLeft");
    assert.ok(fromItsCopy(ctx, COPY_V), `the clip shown again plays from the copy made meanwhile (${src(ctx)})`);
  });
});
