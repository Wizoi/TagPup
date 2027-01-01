/**
 * A folder's clips in its grid and its panel (video, merge B2): the folder scan lists a clip beside the photos with
 * `media: "video"`, and a clip the index has recorded with its `id` and `thumb` (its poster by id). A clip's picture is
 * ONLY its poster through /api/photo-thumb -- /api/photo-file refuses a video -- and a clip the index has not recorded
 * is a grey card with the play mark, asking for nothing, until the folder is scanned again after the index records it.
 * A folder's card is selected by its path, a clip's too (a folder view's selection is by path, not by id, whatever
 * picture the card shows). Opening a recorded clip plays it from /api/video-file by its id, as a library view's does;
 * opening one not recorded -- a phone-sync folder organized before it is indexed -- plays it by its path, what it needs
 * asked by its path too, and Convert and Make smaller offered for it by its path (DECISIONS 2026-12-04): Make smaller
 * sends its path once however often it is clicked, and its record follows the MP4 it became. Two clips opened in
 * quick succession: the second takes the player, and the first's late answers say nothing. A folder's counts say its photos and its videos apart, and Smart
 * Rename's and Apply All's confirmations count what they will do, its photos and its videos (#2565; Suggest offers a clip
 * its tags, DECISIONS 2026-11-13). Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, closeAllApps, openFolder, pageExports, PHOTO_WRITES, CLIP_WRITES, advance, flush, testClock, answerDialogs }
  from "./harness.mjs";

const FOLDER = "D:\\Pictures\\Lighthouse";
const record = (name, extra = {}) => ({
  path: `${FOLDER}\\${name}`, filename: name, tags: [], people: [], captions: [], title: "", mtime: 1000,
  media: "photo", writes: extra.media === "video" ? CLIP_WRITES : PHOTO_WRITES, ...extra,
});
const SCAN = [
  record("dawn.jpg"),
  record("dusk.jpg"),
  // A clip of the same base name as a photo, recorded by the index: its poster by id.
  record("dusk.mp4", { media: "video", id: 41, thumb: "/api/photo-thumb?id=41&v=1000.0" }),
  // A clip the index has not recorded yet.
  record("noon.mov", { media: "video", size: 300 * 1024 * 1024 }),
];

async function folderWithClips(t, more = []) {
  const server = new FakeServer()
    .on("/api/folder/scan", [...SCAN, ...more].map((each) => ({ ...each })))
    .on("/api/taxonomy/tree", [])
    .on("/api/people", [])
    .on("/api/tags", [])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/folder/suggest-status", { status: "idle" });
  const ctx = await loadApp("tagpup", { server, t });
  ctx.window.HTMLMediaElement.prototype.pause = () => {};
  ctx.window.HTMLMediaElement.prototype.load = () => {};
  await openFolder(ctx, FOLDER);
  await flush(ctx.window, 30);
  ctx.server = server;
  return ctx;
}

const card = (ctx, name) => ctx.document.querySelector(
  `#thumbnails-grid .thumbnail-card[data-path="${CSS_PATH(`${FOLDER}\\${name}`)}"]`);
const CSS_PATH = (path) => path.replace(/\\/g, "\\\\");
const picture = (ctx, name) => card(ctx, name).querySelector(".thumbnail-img-wrapper img");
const asked = (img) => img.getAttribute("src") || img.dataset.src || "";
const wait = (ctx, ms = 60) => new Promise((r) => ctx.window.setTimeout(r, ms));

describe("a folder's clips in its grid", () => {
  afterEach(() => closeAllApps());

  test("a recorded clip is drawn by its poster by id, never through /api/photo-file", async (t) => {
    const ctx = await folderWithClips(t);
    const clip = picture(ctx, "dusk.mp4");
    assert.match(asked(clip), /\/api\/photo-thumb\?id=41&v=1000\.0$/, "the clip's poster, by its id");
    assert.ok(card(ctx, "dusk.mp4").querySelector(".thumbnail-play-mark"), "the clip's card carries the play mark");
    assert.match(asked(picture(ctx, "dusk.jpg")), /\/api\/photo-file\?/, "the photo of the same base name is its file");
    assert.equal(card(ctx, "dusk.jpg").querySelector(".thumbnail-play-mark"), null, "a photo has no play mark");
    const fileOfAClip = ctx.server.urls().filter((url) => url.includes("photo-file") && /\.(mp4|mov)/.test(decodeURIComponent(url)));
    assert.deepEqual(fileOfAClip, [], "no clip was asked of /api/photo-file");
  });

  test("a clip the index has not recorded is a placeholder with the play mark, asking for nothing", async (t) => {
    const ctx = await folderWithClips(t);
    assert.ok(card(ctx, "noon.mov").querySelector(".thumbnail-play-mark"), "the play mark");
    const img = picture(ctx, "noon.mov");
    assert.equal(asked(img), "", "no picture is asked for");
    assert.ok(img.classList.contains("failed"), "drawn as the grey card a picture that cannot be had is");
  });

  test("a folder's clip is selected by its path, as a folder's photo is", async (t) => {
    const ctx = await folderWithClips(t);
    const box = card(ctx, "dusk.mp4").querySelector(".thumbnail-checkbox");
    box.dispatchEvent(new ctx.window.MouseEvent("click", { bubbles: true }));
    await wait(ctx, 20);
    assert.equal(card(ctx, "dusk.mp4").dataset.id, undefined, "not a library card");
    assert.ok(card(ctx, "dusk.mp4").classList.contains("selected"), "the clip's card is selected");
    assert.deepEqual([...ctx.window.__pageModules["web/tagpup/state.js"].state.selectedThumbnails], [`${FOLDER}\\dusk.mp4`],
      "by its path");
  });
});

describe("a folder's clip in the panel", () => {
  afterEach(() => closeAllApps());

  const open = async (ctx, name) => {
    pageExports(ctx.window, "web/tagpup/photo.js").selectPhoto(`${FOLDER}\\${name}`);
    await wait(ctx);
  };

  test("a recorded clip plays from /api/video-file by its id", async (t) => {
    const ctx = await folderWithClips(t);
    await open(ctx, "dusk.mp4");
    const src = ctx.document.getElementById("main-video").getAttribute("src") || "";
    assert.match(src, /\/api\/video-file\?id=41&/, "played by its id");
    assert.equal(ctx.document.getElementById("main-image").getAttribute("src"), "", "the image asks for nothing");
  });

  const player = (ctx) => ctx.document.getElementById("main-video");
  const byPath = (name) => `/api/video-file?path=${encodeURIComponent(`${FOLDER}\\${name}`)}&v=1000`;
  const hidden = (ctx, id) => ctx.document.getElementById(id).classList.contains("hidden");
  const fail = (ctx, code) => {
    Object.defineProperty(player(ctx), "error", { value: { code }, configurable: true });
    player(ctx).dispatchEvent(new ctx.window.Event("error"));
  };
  const PLAN = "This video's picture is mpeg4, a format browsers do not play: it plays here once it is converted (Convert to play).";

  test("a clip the index has not recorded plays from /api/video-file by its path, Make smaller offered", async (t) => {
    const ctx = await folderWithClips(t);
    await open(ctx, "noon.mov");
    const src = player(ctx).getAttribute("src") || "";
    assert.ok(src.endsWith(byPath("noon.mov")), `played by its path (${src})`);
    assert.equal(hidden(ctx, "main-video"), false, "the player is shown");
    assert.equal(ctx.document.getElementById("main-image").getAttribute("src"), "", "never its file as a picture");
    assert.equal(hidden(ctx, "main-image"), true, "no broken image");
    assert.deepEqual(ctx.server.urls().filter((url) => url.includes("photo-file") && url.includes("noon")), []);
    Object.defineProperty(player(ctx), "videoWidth", { value: 160, configurable: true });
    player(ctx).dispatchEvent(new ctx.window.Event("loadeddata"));
    await wait(ctx, 20);
    assert.equal(hidden(ctx, "btn-clip-shrink"), false, "Make smaller is offered, by its path");
  });

  test("one that does not play is asked what it needs by its path: its sentence said, Convert offered (#3721)", async (t) => {
    const ctx = await folderWithClips(t);
    ctx.server.first("/api/video-file", {}, { status: 206 }).first("/api/clip/convert-plan", { action: "REENCODE", sentence: PLAN });
    await open(ctx, "noon.mov");
    fail(ctx, 4);
    await wait(ctx);
    assert.equal(ctx.document.getElementById("status-text").textContent, PLAN);
    const plans = ctx.server.urls().filter((url) => url.includes("/api/clip/convert-plan"));
    assert.equal(plans.length, 1);
    assert.ok(plans[0].endsWith(`/api/clip/convert-plan?path=${encodeURIComponent(`${FOLDER}\\noon.mov`)}`), plans[0]);
    assert.equal(hidden(ctx, "btn-clip-convert"), false, "Convert is offered, by its path");
  });

  test("two clips opened in quick succession: the second plays, the first's late answer says nothing", async (t) => {
    const ctx = await folderWithClips(t);
    let answer;
    ctx.server.first("/api/video-file", () => new Promise((resolve) => { answer = resolve; }), { status: 206 });
    await open(ctx, "noon.mov");
    assert.ok((player(ctx).getAttribute("src") || "").endsWith(byPath("noon.mov")), "the first is asked for");
    fail(ctx, 4);                       // it fails, and the server, asked which it was, is slow to say
    await open(ctx, "dusk.mp4");
    assert.match(player(ctx).getAttribute("src") || "", /\/api\/video-file\?id=41&/, "the second takes the player");
    answer({});
    await wait(ctx);
    assert.doesNotMatch(ctx.document.getElementById("status-text").textContent, /video|mpeg4/, "nothing said of the first");
    assert.equal(ctx.server.urls().filter((url) => url.includes("/api/clip/convert-plan")).length, 0);
  });

  test("a write while a clip no library holds plays: it plays on after it, and another such clip is not taken for it", async (t) => {
    const ctx = await folderWithClips(t, [record("tide.mov", { media: "video" })]);
    const media = pageExports(ctx.window, "web/tagpup/media.js");
    const playing = (at) => {
      Object.defineProperty(player(ctx), "paused", { value: false, configurable: true });
      Object.defineProperty(player(ctx), "readyState", { value: 1, configurable: true });
      Object.defineProperty(player(ctx), "currentTime", { value: at, writable: true, configurable: true });
      player(ctx).play = () => Promise.resolve();
    };
    await open(ctx, "noon.mov");
    playing(12);
    media.holdForWrite();
    await open(ctx, "tide.mov");
    playing(0);
    media.resumeAfterWrite();
    assert.equal(player(ctx).currentTime, 0, "another clip with no id is not sought to where the first was");
    await open(ctx, "noon.mov");
    playing(3);
    media.holdForWrite();
    player(ctx).currentTime = 0;        // the browser let go of the stream
    media.resumeAfterWrite();
    assert.equal(player(ctx).currentTime, 3, "the clip held plays on from where it was");
    assert.ok((player(ctx).getAttribute("src") || "").endsWith(byPath("noon.mov")));
  });
});

describe("a folder's clip no library holds, made smaller by its path", () => {
  beforeEach((t) => testClock(t));   // the ticket is read every 2 s: on the test's clock
  afterEach(() => closeAllApps());

  test("Make smaller sends its path once however often it is clicked, and its record follows the MP4 it became", async (t) => {
    const ctx = await folderWithClips(t);
    const MB = 1024 * 1024;
    const mov = `${FOLDER}\\noon.mov`;
    const mp4 = `${FOLDER}\\noon.mp4`;
    let ended = { done: false };
    const dialogs = answerDialogs(ctx, true);   // Make smaller's question, TagPup's own (dialog.js askYes)
    // The last route given is matched first: /api/clip/convert-plan before /api/clip/convert, which it begins with.
    ctx.server
      .first("/api/video-file", {}, { status: 206 })
      .first("/api/clip/convert", { success: true, ticket: 3, library: "photo_index" })
      .first("/api/clip/converted", () => ended)
      .first("/api/clip/convert-plan", { action: "NOTHING", sentence: "", replaces: "noon.mov is replaced by an MP4 of it." });
    pageExports(ctx.window, "web/tagpup/photo.js").selectPhoto(mov);
    await advance(ctx.window, 80);
    const player = ctx.document.getElementById("main-video");
    Object.defineProperty(player, "videoWidth", { value: 160, configurable: true });
    player.dispatchEvent(new ctx.window.Event("loadeddata"));
    await advance(ctx.window, 20);
    const shrink = ctx.document.getElementById("btn-clip-shrink");
    shrink.click();
    shrink.click();
    await advance(ctx.window, 50);
    const sent = ctx.server.calls.filter((call) => call.url.split("?")[0].endsWith("/api/clip/convert"));
    assert.deepEqual(sent.map((call) => call.body), [{ path: mov, mode: "shrink", stamp: { mtime: 1000, size: 300 * MB } }],
      "one request, naming the clip by its path");
    assert.deepEqual(dialogs.asked.map((question) => question.text), ["noon.mov is replaced by an MP4 of it."],
      "its plan asked by its path, its question once");
    ended = { done: true, success: true, new_path: mp4, renamed: true, size_before: 300 * MB, size_after: 40 * MB,
      mtime: 2000, size: 40 * MB };
    await advance(ctx.window, 2100);
    const state = pageExports(ctx.window, "web/tagpup/state.js").state;
    const record = state.folderPhotos.find((photo) => photo.filename === "noon.mp4");
    assert.deepEqual([record && record.path, record && record.mtime, record && record.id], [mp4, 2000, undefined],
      "its record at the MP4, with its stamp, still no library's");
    assert.equal(state.activePhotoPath, mp4, "the panel shows it under its new name");
    assert.ok((player.getAttribute("src") || "").includes(`path=${encodeURIComponent(mp4)}`), "played by its new path");
    assert.equal(ctx.document.getElementById("status-text").textContent, "Made smaller noon.mp4: 300 MB to 40.0 MB");
  });
});

describe("a folder's counts with clips in it", () => {
  afterEach(() => closeAllApps());

  const select = (ctx, names) => {
    pageExports(ctx.window, "web/tagpup/selected.js").setSelection(names.map((name) => `${FOLDER}\\${name}`));
    pageExports(ctx.window, "web/tagpup/selection.js").updateSelectedThumbnailsCount();   // as a click on a card does
  };
  // Apply All's question, TagPup's own (web/common/dialog.js askYes): its words, declined.
  const applyAllAsks = async (ctx) => {
    const dialogs = answerDialogs(ctx, false);
    pageExports(ctx.window, "web/tagpup/suggestions.js").applyFolderSuggestionsLevel();
    await flush(ctx.window, 4);
    dialogs.stop();
    return dialogs.asked.map((question) => question.text);
  };
  // Smart Rename's question, TagPup's own (web/common/dialog.js askYes): its words, each declined.
  const renameAsks = async (ctx) => {
    const dialogs = answerDialogs(ctx, false);
    ctx.document.getElementById("rename-grouping-input").value = "Lighthouse";
    ctx.document.getElementById("btn-apply-rename").click();
    await flush(ctx.window, 4);
    dialogs.stop();
    return dialogs.asked.map((question) => question.text);
  };

  test("the head and the grid's menu say the photos and the videos apart", async (t) => {
    const ctx = await folderWithClips(t);
    assert.equal(ctx.document.getElementById("library-strip-total").textContent, "2 photos, 2 videos");
    pageExports(ctx.window, "web/tagpup/grid.js").showGridContextMenu(10, 10, "");
    assert.equal(ctx.document.getElementById("context-menu-count").textContent,
      "Nothing selected (2 photos, 2 videos in folder)");
  });

  test("Smart Rename's confirmation counts the photos and the videos it renames together", async (t) => {
    const ctx = await folderWithClips(t);
    select(ctx, ["dawn.jpg", "dusk.jpg", "dusk.mp4"]);
    const asked = await renameAsks(ctx);
    assert.equal(asked.length, 1, "Smart Rename did not ask first");
    assert.match(asked[0], /smart-rename the 2 photos, 1 video selected\?$/);
  });

  test("Smart Rename of photos alone says photos, with nothing of videos", async (t) => {
    const ctx = await folderWithClips(t);
    select(ctx, ["dawn.jpg"]);
    const asked = await renameAsks(ctx);
    assert.match(asked[0], /smart-rename the 1 photo selected\?$/);
  });

  test("Apply All's confirmation counts the photos and the videos, which Suggest offers tags too", async (t) => {
    const ctx = await folderWithClips(t);
    select(ctx, ["dusk.jpg", "dusk.mp4", "noon.mov"]);
    const asked = await applyAllAsks(ctx);
    assert.match(asked[0], /^Auto-apply AI suggestions to the 1 photo, 2 videos selected\?/);
    assert.match(asked[0], /This writes keywords into the files\./);
  });

  test("with only videos selected, Smart Rename and Apply All both ask about the videos", async (t) => {
    const ctx = await folderWithClips(t);
    select(ctx, ["dusk.mp4", "noon.mov"]);
    const renaming = await renameAsks(ctx);
    const asked = await applyAllAsks(ctx);
    assert.equal(renaming.length + asked.length, 2, "each asks first");
    assert.match(renaming[0], /smart-rename the 2 videos selected\?$/);
    assert.match(asked[0], /^Auto-apply AI suggestions to the 2 videos selected\?/);
  });
});
