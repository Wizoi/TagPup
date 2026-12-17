/**
 * A photo's card says whether its faces are named (owner 2026-12-16, in place of the "AI" badge, which read as a picture
 * made by AI): a small people icon when every face is named, the same icon dotted while one waits for a name, nothing for
 * a photo with no faces. The server says which (`faces`, tagpup.services.faces.mark_of); the folder's grid and its list
 * of rows draw it (web/tagpup/face-mark.js). The owner names the last face of a photo and goes back to the grid: its card
 * says so at once, not only when the folder is read again. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, closeAllApps, openFolder, pageExports, PHOTO_WRITES, flush } from "./harness.mjs";

const FOLDER = "D:\\Pictures\\Regatta";
const record = (name, extra = {}) => ({
  path: `${FOLDER}\\${name}`, filename: name, tags: [], people: [], captions: [], title: "", mtime: 1000,
  media: "photo", writes: PHOTO_WRITES, ...extra,
});
const SCAN = [record("start.jpg", { faces: "named" }), record("finish.jpg", { faces: "unnamed" }), record("buoy.jpg")];
const ALL_NAMED = { faces: [{ id: 7, box: [0, 0, 9, 9], area: 81, name: "Rowan Thackeray", excluded: false }], total: 1, unmatched: 0 };

async function regatta(t, faces = { faces: [], total: 0, unmatched: 0 }) {
  const server = new FakeServer()
    .on("/api/folder/scan", SCAN.map((each) => ({ ...each })))
    .on("/api/taxonomy/tree", [])
    .on("/api/people", [])
    .on("/api/tags", [])
    .on("/api/photo-faces", faces)
    .on("/api/folder/suggest-status", { status: "idle" });
  const ctx = await loadApp("tagpup", { server, t });
  await openFolder(ctx, FOLDER);
  await flush(ctx.window, 30);
  return ctx;
}

const at = (name) => `${FOLDER}\\${name}`.replace(/\\/g, "\\\\");
const cardMark = (ctx, name) => ctx.document.querySelector(`#thumbnails-grid .thumbnail-card[data-path="${at(name)}"] .face-mark`);
const rowMark = (ctx, name) => ctx.document.querySelector(`li[data-path="${at(name)}"] .face-mark`);
const kind = (mark) => (mark ? [...mark.classList].find((c) => c.startsWith("face-mark-")) : null);

describe("a card says whether its faces are named", () => {
  afterEach(() => closeAllApps());

  test("all named, one waiting, and none: a people icon, a dotted one, and no mark; in the grid and in the list", async (t) => {
    const ctx = await regatta(t);
    assert.deepEqual(["start.jpg", "finish.jpg", "buoy.jpg"].map((n) => kind(cardMark(ctx, n))),
      ["face-mark-named", "face-mark-unnamed", null]);
    assert.deepEqual(["start.jpg", "finish.jpg", "buoy.jpg"].map((n) => kind(rowMark(ctx, n))),
      ["face-mark-named", "face-mark-unnamed", null]);
    assert.equal(cardMark(ctx, "finish.jpg").title, "A face in this photo needs a name");
    assert.ok(cardMark(ctx, "start.jpg").querySelector("svg.icon use").getAttribute("href").endsWith("#people"));
    assert.ok(![...ctx.document.querySelectorAll(".thumbnail-card, li[data-path]")].some((el) => /\bAI\b/.test(el.textContent)),
      "no card or row says AI");
  });

  test("the last face named on the open photo: its card and row say everyone is named, with no folder read again", async (t) => {
    const ctx = await regatta(t, ALL_NAMED);
    const scans = ctx.server.urls().filter((u) => u.includes("/api/folder/scan")).length;
    pageExports(ctx.window, "web/tagpup/photo.js").selectPhoto(`${FOLDER}\\finish.jpg`);
    await flush(ctx.window, 30);
    assert.equal(kind(rowMark(ctx, "finish.jpg")), "face-mark-named");
    pageExports(ctx.window, "web/tagpup/folder.js").openFolderView();
    await flush(ctx.window, 8);
    assert.equal(kind(cardMark(ctx, "finish.jpg")), "face-mark-named");
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/folder/scan")).length, scans, "the folder was read again");
  });
});
