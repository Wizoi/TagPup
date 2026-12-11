/**
 * The Delete key presses the red Delete button that is showing, and is held to what a click is.
 *
 * It goes through the page's one document key handler (navigation.js), so the question the button asks, the busy rule
 * and Just look are the button's own. It does not act in a field (there it edits text), with a dialog open, with a
 * modifier, with the button hidden or disabled, or as a held key repeating.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, click, openFolder, closeAllApps, pageExports, answerDialogs, LEAVE_OPEN, DELETE_REPLIES, deletedAs, testClock } from "./harness.mjs";
import { loadViewPage } from "./view-page.mjs";

afterEach(() => closeAllApps());

function press(window, target, key, mods = {}) {
  const event = new window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mods });
  target.dispatchEvent(event);
  return event;
}

/**
 * TagPup on the second of three photos; `release` holds the deletes sent and not yet answered. Its questions (TagPup's own,
 * web/common/dialog.js) are answered `ctx.answer` and kept in `ctx.asked`; LEAVE_OPEN leaves one open for the test.
 */
async function onSecondPhoto(t, { answer = true } = {}) {
  const release = [];
  const server = new FakeServer()
    .on("/api/apps", { this: "tagpup", apps: {} })
    .on("/api/taxonomy/tree", [{ id: 2, tag: "Activity", name: "Activity", parent_id: null, has_face: 0, hidden_from_autocomplete: 0 }])
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/databases", { databases: ["photo_index"] })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", ["a", "b", "c"].map((n) => photoRecord({ filename: `${n}.jpg` })))
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/photo/delete", () => new Promise((resolve) => release.push(() => resolve({ ...DELETE_REPLIES.binned.reply }))));
  const ctx = await loadApp("tagpup", { t, server });
  const asked = [];
  ctx.answer = answer;
  ctx.dialogs = answerDialogs(ctx, (question) => { asked.push(question.message); return ctx.answer; });
  await openFolder(ctx, "D:/Library/2020", { settle: 6 });
  click(ctx.window, ctx.document.querySelectorAll(".photo-item-file")[1]);
  await flush(ctx.window, 6);
  ctx.asked = asked;
  ctx.release = release;
  ctx.sent = () => server.calls.filter((c) => c.url.includes("/api/photo/delete")).length;
  return ctx;
}

describe("the Delete key where the red Delete button shows", () => {
  test("asks what the button asks, and deletes only on OK", async (t) => {
    const ctx = await onSecondPhoto(t, { answer: false });
    const event = press(ctx.window, ctx.document.body, "Delete");
    await flush(ctx.window, 6);
    assert.equal(ctx.asked.length, 1, "the key did not ask the button's question");
    assert.match(ctx.asked[0], /Are you sure you want to delete "b\.jpg"/);
    assert.equal(ctx.sent(), 0, "Delete deleted after Cancel");
    assert.ok(event.defaultPrevented);
    ctx.answer = true;
    press(ctx.window, ctx.document.body, "Delete");
    await flush(ctx.window, 6);
    assert.equal(ctx.sent(), 1, "Delete did not send after OK");
  });

  test("rapid double press and a held key delete once", async (t) => {
    const ctx = await onSecondPhoto(t);
    press(ctx.window, ctx.document.body, "Delete");
    press(ctx.window, ctx.document.body, "Delete");
    await flush(ctx.window, 6);
    for (let i = 0; i < 5; i++) press(ctx.window, ctx.document.body, "Delete", { repeat: true });
    await flush(ctx.window, 6);
    assert.equal(ctx.asked.length, 1, "a second press asked again while the first delete was written");
    assert.equal(ctx.sent(), 1, "more than one delete was sent");
  });

  test("a click or the key while its question is open asks nothing more, and OK deletes once", async (t) => {
    const ctx = await onSecondPhoto(t, { answer: LEAVE_OPEN });
    const { window, document } = ctx;
    click(window, document.getElementById("btn-delete-photo"));
    await flush(window, 4);
    const open = document.querySelectorAll(".page-question");
    assert.equal(open.length, 1, "the Delete did not ask in TagPup's own dialog");
    click(window, document.getElementById("btn-delete-photo"));
    press(window, document.body, "Delete");
    await flush(window, 4);
    assert.equal(document.querySelectorAll(".page-question").length, 1, "a second press asked again");
    assert.equal(ctx.sent(), 0, "a delete went before the answer");
    click(window, open[0].querySelector(".btn-primary"));
    await flush(window, 6);
    assert.equal(ctx.sent(), 1, "OK did not delete");
    click(window, document.getElementById("btn-delete-photo"));
    await flush(window, 4);
    assert.equal(ctx.asked.length, 1, "a press while the delete was out asked again");
    assert.equal(ctx.sent(), 1);
  });

  test("the photo deleted is the one asked about, whatever photo is open by the answer", async (t) => {
    const ctx = await onSecondPhoto(t, { answer: LEAVE_OPEN });
    const { window, document } = ctx;
    press(window, document.body, "Delete");
    await flush(window, 4);
    const question = document.querySelector(".page-question");
    assert.match(question.textContent, /"b\.jpg"/);
    // Another photo opened under the question (the browser's own Back reaches the page under a scrim).
    pageExports(window, "web/tagpup/photo.js").selectPhoto(photoRecord({ filename: "c.jpg" }).path);
    await flush(window, 6);
    click(window, question.querySelector(".btn-primary"));
    await flush(window, 6);
    const sent = ctx.server.calls.filter((c) => c.url.includes("/api/photo/delete")).map((c) => c.body.path);
    assert.deepEqual(sent, [photoRecord({ filename: "b.jpg" }).path], "the delete named another photo than the one asked about");
    ctx.release.shift()();
    await flush(window, 8);
    const { state } = pageExports(window, "web/tagpup/state.js");
    assert.equal(state.activePhotoPath, photoRecord({ filename: "c.jpg" }).path, "the photo opened meanwhile did not stay open");
    assert.deepEqual(state.folderPhotos.map((p) => p.filename), ["a.jpg", "c.jpg"], "the deleted photo stayed in the folder");
  });

  test("a held key does not start a delete", async (t) => {
    const ctx = await onSecondPhoto(t);
    press(ctx.window, ctx.document.body, "Delete", { repeat: true });
    await flush(ctx.window, 4);
    assert.equal(ctx.asked.length, 0);
  });

  test("in a text field it edits text and deletes nothing", async (t) => {
    const ctx = await onSecondPhoto(t);
    for (const id of ["input-photo-title", "input-add-tag", "input-add-person", "photo-search"]) {
      const box = ctx.document.getElementById(id);
      if (!box) continue;
      box.focus();
      press(ctx.window, box, "Delete");
    }
    await flush(ctx.window, 6);
    assert.equal(ctx.asked.length, 0, "Delete asked while a field had the focus");
    assert.equal(ctx.sent(), 0);
  });

  test("with a dialog open, a modifier, or the button hidden or disabled, it does nothing", async (t) => {
    const ctx = await onSecondPhoto(t);
    const { window, document } = ctx;
    for (const mods of [{ ctrlKey: true }, { metaKey: true }, { altKey: true }, { shiftKey: true }]) press(window, document.body, "Delete", mods);
    const button = document.getElementById("btn-delete-photo");
    button.disabled = true;
    press(window, document.body, "Delete");
    button.disabled = false;
    button.closest(".panel-content").classList.add("hidden");
    press(window, document.body, "Delete");
    button.closest(".panel-content").classList.remove("hidden");
    ctx.dialogs.stop();   // the person question stays open
    pageExports(window, "web/common/person-choice.js").choosePerson([
      { id: 7, name: "Sam", tag: "People/Friends/Sam" }, { id: 8, name: "Sam", tag: "Pets/Sam" }]);
    await flush(window, 4);
    const dialog = document.querySelector(".person-choice");
    assert.ok(dialog, "the question did not open");
    press(window, document.body, "Delete");
    press(window, dialog.querySelector("button"), "Delete");
    await flush(window, 6);
    assert.equal(ctx.asked.length, 0, "Delete asked where the button could not be pressed");
    assert.equal(ctx.sent(), 0);
  });

  test("with focus in a menu that owns its keys it deletes nothing", async (t) => {
    const ctx = await onSecondPhoto(t);
    const button = ctx.document.getElementById("nav-tab-people");
    button.focus();
    assert.equal(ctx.document.activeElement, button, "the menu button took no focus");
    const event = press(ctx.window, button, "Delete");
    await flush(ctx.window, 6);
    assert.equal(ctx.asked.length, 0, "Delete asked while a menu that owns its keys had the focus");
    assert.equal(ctx.sent(), 0);
    assert.equal(event.defaultPrevented, false);
  });
});

describe("in a library view, the photo deleted is the one asked about, and its neighbour opens only if it is still open (#4186)", () => {
  /** A view of six photos on the third, its Delete asked and left open; `meanwhile` runs under the question; then OK. */
  async function deleteThen(t, meanwhile) {
    testClock(t);
    const ctx = await loadViewPage(t, { search: "?view=all", ids: [1, 2, 3, 4, 5, 6] });
    ctx.dialogs.answer = () => LEAVE_OPEN;
    ctx.module("photo.js").openLibraryPhoto(3);
    await ctx.settle(60);
    click(ctx.window, ctx.document.getElementById("btn-delete-photo"));
    await ctx.settle(20);
    const question = ctx.document.querySelector(".page-question");
    assert.ok(question, "the Delete did not ask");
    await meanwhile(ctx);
    click(ctx.window, question.querySelector(".btn-primary"));
    await ctx.settle(100);
    return ctx;
  }
  const hidden = (ctx, id) => ctx.document.getElementById(id).classList.contains("hidden");

  test("Back to the grid under the question, OK: the photo goes and the grid stays the grid", async (t) => {
    const ctx = await deleteThen(t, async (c) => {
      click(c.window, c.document.getElementById("btn-photo-back"));
      await c.settle(100);
    });
    assert.ok(!ctx.state.library.ids.includes(3), "the photo stayed in the view");
    assert.equal(ctx.state.library.activeId, null, "a photo opened over the grid");
    assert.ok(!hidden(ctx, "folder-view-content") && hidden(ctx, "panel-content"), "the grid is not what is shown");
  });

  test("Forward onto another photo under the question, OK: that photo stays open", async (t) => {
    const ctx = await deleteThen(t, async (c) => {
      c.module("photo.js").openLibraryPhoto(5);
      await c.settle(60);
    });
    assert.ok(!ctx.state.library.ids.includes(3), "the photo stayed in the view");
    assert.equal(ctx.state.library.activeId, 5, "the photo opened meanwhile was replaced");
  });
});
