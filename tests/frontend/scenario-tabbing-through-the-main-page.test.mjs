/**
 * Somebody works TagPup's main page by the keyboard alone: Tab goes over the page's controls in the order they read,
 * reaches every control the mouse does, and nothing it cannot be seen on (the owner, 2026-11-15: "check the main screen
 * for the tab order over the buttons"). The order is computed as a browser does, from the page's own stylesheets
 * (tests/frontend/tab-order.mjs).
 *
 * How it failed: a closed dialog was only see-through (opacity 0), so after the page's last control Tab walked through
 * the Date Taken dialog, Add folder's two buttons and the tag editor's four controls unseen; every file of the Organize
 * list was a stop, a folder of 30 photos 30 Tabs between Refresh and the photo; the Folder View row, the file path, the
 * picture, the tag pills (a click is the only way to take a tag off), a keyword's suggestion and a face card were the
 * mouse's alone; the folder box and the Date Taken field took the focus with no sign of it. How it must not fail now:
 * the visibility that keeps a closed dialog out of the order must not keep an opened one from taking the focus, and
 * Escape still gives it back. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, closeAllApps, openFolder, click, flush, photoRecord, CLIP_WRITES, pageExports } from "./harness.mjs";
import {
  withStylesheets, recordClickTargets, tabOrder, tabStop, nameOf, invisibleStops, mouseOnly,
} from "./tab-order.mjs";

afterEach(() => closeAllApps());

const FOLDER = "D:\\Library\\2020";
const CLIP = photoRecord({ id: 99, filename: "CLIP_0001.mp4", media: "video", writes: CLIP_WRITES });
const photos = (n) => Array.from({ length: n }, (_, i) => photoRecord({
  id: i + 1, filename: `IMG_${String(i + 1).padStart(4, "0")}.jpg`, tags: ["Places/Harbour"],
}));

/** Shown with a click, no tabindex, on purpose: the reason each is not a stop of its own. */
const DELEGATED = {
  // The grid is ONE stop: the arrows move over its cards; a card's file name is renamed in place by a click, and
  // a stop for each would undo the one stop (the brief: no new thumbnail stops).
  "span.thumbnail-filename": "renamed in place from the grid, which is one stop",
  // The panel's note listens for a click on the one button it holds for a missing file (Open Manage folders), a stop
  // of its own; shown over a clip it says what is not edited there (its caption) and holds no button.
  "#photo-missing-note": "its click acts only on the button inside it, which Tab reaches",
  // The navigator's tree is one stop too: the current row has the Tab and the arrows move over the rows
  // (navigator-tree.js); the tree listens for its rows' clicks.
  "div.nav-tree": "its rows are the stop, one at a time; the tree listens for their clicks",
};

function server(list, { faces = [], suggestions = {}, suggesting = null } = {}) {
  return new FakeServer()
    .on("/api/folder/scan", list.map((p) => ({ ...p })))
    .on("/api/taxonomy/tree", [])
    .on("/api/people", [])
    .on("/api/tags", [])
    .on("/api/photo-faces", { faces, total: faces.length, unmatched: faces.filter((f) => !f.name).length })
    .on("/api/folder/suggest-status", suggesting || { status: "completed", suggestions })
    .on("/api/folder/suggest-cancel", { success: true, cancelled: true });
}

async function page(t, list = [], options = {}) {
  const ctx = await loadApp("tagpup", {
    server: server(list, options), t,
    before: (window) => { withStylesheets("tagpup")(window); recordClickTargets(window); },
  });
  return ctx;
}

const settle = (window, ms = 60) => new Promise((r) => window.setTimeout(r, ms));
const names = (ctx) => tabOrder(ctx.document).map(nameOf);
const key = (ctx, target, name) => {
  const event = new ctx.window.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true });
  target.dispatchEvent(event);
  return event;
};
const fileStops = (ctx) => tabOrder(ctx.document).filter((el) => el.classList.contains("photo-item-file"));

async function openPhoto(ctx, index = 0) {
  click(ctx.window, ctx.document.querySelectorAll(".photo-item-file")[index]);
  await settle(ctx.window);
}

function noHiddenOrMouseOnlyStops(ctx) {
  assert.deepEqual(invisibleStops(ctx.document).map(nameOf), [], "Tab reaches nothing nobody can see");
  const left = mouseOnly(ctx.window).map(nameOf).filter((name) => !(name in DELEGATED));
  assert.deepEqual(left, [], "every shown control a click acts on is reached by Tab");
  const positive = [...ctx.document.querySelectorAll("[tabindex]")].filter((el) => el.tabIndex > 0).map(nameOf);
  assert.deepEqual(positive, [], "no tabindex above 0: the order is the page's");
}

describe("the main page by the keyboard", () => {
  test("before any folder is open, Tab reaches no photo control and no closed dialog", async (t) => {
    const ctx = await page(t);
    const stops = tabOrder(ctx.document);
    assert.ok(stops.length > 3, `the page has its header's stops: ${names(ctx)}`);
    const inside = stops.filter((el) => el.closest("#panel-content, .modal-overlay")).map(nameOf);
    assert.deepEqual(inside, [], "nothing of the photo panel, the Date Taken and Add folder dialogs");
    noHiddenOrMouseOnlyStops(ctx);
  });

  test("a folder of 30 photos costs the file list one Tab, the open photo's row with a photo open; the arrows take it along", async (t) => {
    const ctx = await page(t, photos(30));
    await openFolder(ctx, FOLDER);
    await settle(ctx.window);
    assert.equal(ctx.document.querySelectorAll(".photo-item-file").length, 30);
    assert.deepEqual(fileStops(ctx).map((el) => el.dataset.path), [`${FOLDER}\\IMG_0001.jpg`], "one stop for the list, not 30");
    noHiddenOrMouseOnlyStops(ctx);

    // The owner opens the folder's list and a photo from it: the list stays beside the photo, as the pane it replaced did.
    ctx.document.getElementById("folder-files").open = true;
    await openPhoto(ctx, 4);
    assert.ok(!ctx.document.getElementById("panel-content").classList.contains("hidden"), "the photo is open");
    const rows = fileStops(ctx);
    assert.deepEqual(rows.map((el) => el.dataset.path), [`${FOLDER}\\IMG_0005.jpg`], "one stop, the open photo's row");
    assert.ok(names(ctx).includes("#btn-photo-back"), "the way back to the grid is a stop");
    noHiddenOrMouseOnlyStops(ctx);

    // The arrow steps to the next photo, and the Tab goes with it.
    rows[0].focus();
    key(ctx, rows[0], "ArrowDown");
    await settle(ctx.window);
    assert.deepEqual(fileStops(ctx).map((el) => el.dataset.path), [`${FOLDER}\\IMG_0006.jpg`]);
    // The focus went with it: a Tab from it goes on past the list, not onto the open row a second time (#3047).
    assert.equal(ctx.document.activeElement, fileStops(ctx)[0], "the focus stayed on the row the arrow left");
  });

  // Suggest's start is in the head's row (cut 2c); its progress and Cancel are over the panel, so a photo open keeps them in reach.
  test("a photo open while Suggest runs: its progress and Cancel stay in reach, and Cancel stops it", async (t) => {
    const ctx = await page(t, photos(5), { suggesting: { status: "running", completed: 1, total: 5 } });
    await openFolder(ctx, FOLDER);
    await settle(ctx.window);
    const cancel = ctx.document.getElementById("btn-suggest-cancel");
    assert.ok(tabStop(cancel), "Suggest is under way, its Cancel reached with the grid shown");

    await openPhoto(ctx, 2);
    assert.ok(!ctx.document.getElementById("panel-content").classList.contains("hidden"), "the photo is open");
    assert.ok(tabStop(cancel), "and with the photo open: the progress is the panel's, not the grid's");
    assert.match(ctx.document.getElementById("suggest-progress-text").textContent, /\b1 \/ 5\b/, "the progress says how far");
    noHiddenOrMouseOnlyStops(ctx);

    cancel.focus();
    click(ctx.window, cancel);    // Enter on a button is its click
    await settle(ctx.window);
    assert.deepEqual(ctx.server.lastBody("/api/folder/suggest-cancel"), { folder_path: FOLDER }, "the folder's Suggest is asked to stop");
    // A poll answered after the cancel (every 1.5 s, here as on a slow machine) says it still: #4053.
    assert.match(ctx.document.getElementById("suggest-progress-text").textContent, /Cancelling\.\.\./);
  });

  test("a photo open, the head's Back is the way to the grid: a stop, and it opens the grid", async (t) => {
    const ctx = await page(t, photos(5));
    await openFolder(ctx, FOLDER);
    await openPhoto(ctx, 2);
    const back = ctx.document.getElementById("btn-photo-back");
    assert.ok(tabStop(back), "a stop while a photo is open: the way back to the grid");
    assert.ok(ctx.document.getElementById("folder-view-content").classList.contains("hidden"));
    back.focus();
    click(ctx.window, back);    // Enter on a button is its click
    await settle(ctx.window, 300);
    assert.ok(!ctx.document.getElementById("folder-view-content").classList.contains("hidden"), "the grid shows");
    assert.ok(ctx.document.getElementById("panel-content").classList.contains("hidden"), "the photo is left");
    assert.equal(fileStops(ctx).length, 1, "and the list in the head is one stop again");
  });

  test("a photo open: Date Taken, its title, people and keywords in reading order; pills, suggestions, faces and picture reached", async (t) => {
    const list = photos(3);
    const ctx = await page(t, list, {
      faces: [{ id: 1, box: [0, 0, 9, 9], area: 81, name: null, suggestion: "Ada Quill", similarity: 0.8, excluded: false }],
      suggestions: { [list[0].path]: { people: [{ name: "Ada Quill", score: 0.9 }], tags: [{ tag: "Cross Country", score: 0.9 }] } },
    });
    await openFolder(ctx, FOLDER);
    await openPhoto(ctx, 0);
    const order = names(ctx);
    const at = order.indexOf("#input-date-taken");
    assert.ok(at > 0, `the Date Taken field is a stop: ${order}`);
    assert.deepEqual(order.slice(at + 1, at + 6),
      ["#btn-edit-caption", "#input-photo-title", "#btn-save-title", "#btn-edit-people", "#btn-edit-tags"]);
    for (const name of ["#detail-folder", "#detail-file-name", "#btn-copy-path", "#main-image", "span.tag-pill", "span.suggestion-chip", "div.face-card"]) {
      assert.ok(order.includes(name), `${name} is a stop: ${order}`);
    }
    assert.equal(order.filter((name) => name === "span.suggestion-chip").length, 2, "the person's chip and the keyword's");
    noHiddenOrMouseOnlyStops(ctx);

    // The path's links are buttons (Enter and Space are the browser's); on each of the others they are its click. The
    // click is counted, not run: what a pill or a chip writes is other tests'.
    for (const id of ["detail-folder", "detail-file-name", "btn-copy-path"]) assert.equal(ctx.document.getElementById(id).tagName, "BUTTON");
    for (const selector of [".tag-pill", "#suggested-tags-container .suggestion-chip", "#suggested-people-container .suggestion-chip", ".face-card"]) {
      const el = ctx.document.querySelector(selector);
      assert.ok(el, selector);
      let clicks = 0;
      el.click = () => { clicks += 1; };
      el.focus();
      assert.ok(key(ctx, el, "Enter").defaultPrevented);
      assert.equal(clicks, 1, `Enter on ${selector} clicks it`);
      key(ctx, el, " ");
      assert.equal(clicks, 2, `Space on ${selector} clicks it`);
    }
  });

  test("Enter on the focused picture opens the zoom, and Escape closes it", async (t) => {
    const ctx = await page(t, photos(2));
    await openFolder(ctx, FOLDER);
    await openPhoto(ctx, 0);
    const image = ctx.document.getElementById("main-image");
    image.focus();
    key(ctx, image, "Enter");
    await flush(ctx.window);
    assert.ok(!ctx.document.getElementById("image-zoom").classList.contains("hidden"), "the zoom is open");
    key(ctx, ctx.document.activeElement || ctx.document.body, "Escape");
    await flush(ctx.window);
    assert.ok(ctx.document.getElementById("image-zoom").classList.contains("hidden"), "Escape closes it");
  });

  test("a clip open: its player is a stop and the hidden picture is not", async (t) => {
    const ctx = await page(t, [...photos(2), CLIP]);
    await openFolder(ctx, FOLDER);
    await openPhoto(ctx, 2);
    const order = names(ctx);
    assert.ok(order.includes("#main-video"), `the player is a stop: ${order}`);
    assert.ok(!order.includes("#main-image"));
    noHiddenOrMouseOnlyStops(ctx);
  });

  test("a dialog opened takes the focus inside it, Tab stays in it, and Escape gives the focus back", async (t) => {
    const ctx = await page(t, photos(2));
    await openFolder(ctx, FOLDER);
    await openPhoto(ctx, 0);
    const opener = ctx.document.getElementById("btn-copy-path");
    opener.focus();
    pageExports(ctx.window, "web/common/person-choice.js").choosePerson([
      { id: 7, name: "Sam", tag: "People/Friends/Sam" }, { id: 8, name: "Sam", tag: "Pets/Sam" }]);
    await settle(ctx.window);
    const modal = ctx.document.querySelector(".person-choice");
    assert.ok(modal, "the question did not open");
    const focused = ctx.document.activeElement;
    assert.ok(modal.contains(focused), `the focus is in the dialog: ${nameOf(focused)}`);
    assert.ok(tabStop(focused), "and on a control shown (visibility visible once open)");
    assert.ok(tabOrder(ctx.document).filter((el) => modal.contains(el)).length >= 2, "its controls are the stops");
    key(ctx, focused, "Escape");
    await settle(ctx.window);
    assert.equal(ctx.document.querySelector(".person-choice"), null);
    assert.equal(ctx.document.activeElement, opener, "the focus is back on what had it");
    // The tag editor is a page of its own now, the rail's Tags (web/workbench/tags.js): nothing of it is in this page.
  });
});
