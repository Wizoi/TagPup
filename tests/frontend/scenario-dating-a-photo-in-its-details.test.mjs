/**
 * The owner corrects when a photo was taken in its details (docs/plans/workbench-cut-5-inspector-and-dialogs.md, cut 5a):
 * the Date Taken is a field of the card, written by the one Save with the title (edits.js writeDetailEdits), no dialog of
 * its own. An undated photo's field starts empty, and left empty it writes nothing: a save of its title alone never dates
 * it (Decided 1; 84 undated photos in the libraries). A date typed is an unsaved edit as a title is: the arrows, another
 * folder and another library ask first, and a refresh of the photo keeps it. Enter in the field, the header's Save and
 * Ctrl+S write it; a second Enter while the first is out sends nothing more. A share that did not answer (503) is said and
 * offered again by the write line's Retry, which sends the date the save held. A date typed in part is refused, said.
 * The date sent when the file was dated meanwhile (a Time shift, another program): scenario-saving-while-the-index-writes.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import {
  loadApp, FakeServer, photoRecord, flush, click, openFolder, closeAllApps, pageExports, SAVE, saved, saveCalls, savedPhoto, answer,
} from "./harness.mjs";

afterEach(() => closeAllApps());

/** A date as the server writes it ("2021-05-06T07:08:09" is "2021:05:06 07:08:09"). */
const spelled = (date) => date.slice(0, 10).replace(/-/g, ":") + " " + date.slice(11);

/** The field's date to the second (jsdom answers ".000" after the seconds, a browser may not). */
const fieldOf = (ctx) => ctx.field.value.slice(0, 19);

/** The server's reply to a save: the date it sent, as the server spells it, when it sent one. */
const dated = (url, body) => {
  const sent = savedPhoto(body);
  return saved(sent.date_taken ? { taken: spelled(sent.date_taken), order: 1 } : {})(url, body);
};

/** TagPup on the first of two photos of a folder, `first` the open one's own fields. */
async function onAPhoto(t, first = {}) {
  const server = new FakeServer()
    .on("/api/taxonomy/tree", [])
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/databases", { databases: ["photo_index"] })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", [photoRecord({ filename: "a.jpg", taken: "2020:01:02 03:04:05", ...first }),
      photoRecord({ filename: "b.jpg", taken: "2019:07:08 09:10:11" })])
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on(SAVE, dated);
  const ctx = await loadApp("tagpup", { t, server });
  ctx.window.console.error = () => {};
  await openFolder(ctx, "D:/Library/2020", { settle: 6 });
  click(ctx.window, ctx.document.querySelectorAll(".photo-item-file")[0]);
  await flush(ctx.window, 6);
  ctx.field = ctx.document.getElementById("input-date-taken");
  ctx.shown = () => ctx.document.querySelector(".photo-item-file.active")?.getAttribute("data-path");
  ctx.status = () => ctx.document.getElementById("status-text").textContent;
  ctx.sent = () => saveCalls(server).map((call) => call.body);
  ctx.state = pageExports(ctx.window, "web/tagpup/state.js").state;
  ctx.asked = () => ctx.document.querySelector(".unsaved-edits-modal");
  return ctx;
}

function type(ctx, input, value) {
  input.value = value;
  input.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
}

function press(ctx, target, key, mods = {}) {
  const event = new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mods });
  target.dispatchEvent(event);
  return event;
}

describe("the Date Taken in the photo's details", () => {
  test("an undated photo: its field is empty, and its title saved alone writes no date", async (t) => {
    const ctx = await onAPhoto(t, { taken: null });
    assert.equal(ctx.field.value, "", "an undated photo's field starts empty, never now");
    assert.equal(ctx.document.getElementById("btn-save-details").disabled, true, "nothing to save");
    type(ctx, ctx.document.getElementById("input-photo-title"), "Harbour Day");
    click(ctx.window, ctx.document.getElementById("btn-save-details"));
    await flush(ctx.window, 10);
    assert.equal(ctx.sent().length, 1);
    assert.equal(ctx.sent()[0].title, "Harbour Day");
    assert.ok(!("date_taken" in ctx.sent()[0]), "a title saved alone dated the photo");
    assert.equal(ctx.field.value, "");
  });

  test("a date typed and Enter: written once, however many Enters, and the field shows the server's date", async (t) => {
    const ctx = await onAPhoto(t);
    type(ctx, ctx.field, "2021-05-06T07:08:09");
    press(ctx, ctx.field, "Enter");
    press(ctx, ctx.field, "Enter");
    click(ctx.window, ctx.document.getElementById("btn-save-details"));
    await flush(ctx.window, 12);
    assert.equal(ctx.sent().length, 1, "sent more than once");
    assert.equal(ctx.sent()[0].date_taken, "2021-05-06T07:08:09");
    assert.equal(ctx.sent()[0].base.date_taken, "2020:01:02 03:04:05", "the save names the date the page read");
    assert.equal(ctx.state.folderPhotos[0].taken, "2021:05:06 07:08:09");
    assert.equal(fieldOf(ctx), "2021-05-06T07:08:09");
    assert.match(ctx.status(), /^Saved a\.jpg/);
    assert.equal(ctx.document.getElementById("btn-save-details").disabled, true, "still unsaved after the save");
  });

  test("a time on the minute is sent with its seconds; the photo's own date unchanged is no change", async (t) => {
    const ctx = await onAPhoto(t);
    type(ctx, ctx.field, "2020-01-02T03:04:05");
    assert.equal(ctx.document.getElementById("btn-save-details").disabled, true, "its own date is an edit");
    type(ctx, ctx.field, "2022-02-03T04:05");
    press(ctx, ctx.document.body, "s", { ctrlKey: true });
    await flush(ctx.window, 10);
    assert.equal(ctx.sent().length, 1, "Ctrl+S did not save the date");
    assert.equal(ctx.sent()[0].date_taken, "2022-02-03T04:05:00");
  });

  test("a date typed asks before the arrows, another folder or another library leave it; a refresh keeps it", async (t) => {
    const ctx = await onAPhoto(t);
    type(ctx, ctx.field, "2021-05-06T07:08:09");
    pageExports(ctx.window, "web/tagpup/photo.js").showPhoto(ctx.state.activePhotoPath);
    assert.equal(fieldOf(ctx), "2021-05-06T07:08:09", "the photo shown again wiped the date typed");

    ctx.field.blur();
    press(ctx, ctx.document.body, "ArrowDown");
    await flush(ctx.window, 6);
    assert.ok(ctx.asked(), "the arrow did not ask");
    assert.match(ctx.shown(), /a\.jpg$/, "the arrow left the date typed");
    click(ctx.window, ctx.asked().querySelector('[data-choice="cancel"]') || [...ctx.asked().querySelectorAll("button")].find((b) => b.textContent === "Cancel"));
    await flush(ctx.window, 6);

    let went = false;
    pageExports(ctx.window, "web/tagpup/edits.js").leaveThen(() => { went = true; }, () => {}, null);
    await flush(ctx.window, 6);
    assert.ok(ctx.asked(), "another library did not ask");
    click(ctx.window, [...ctx.asked().querySelectorAll("button")].find((b) => b.textContent === "Discard"));
    await flush(ctx.window, 6);
    assert.equal(went, true);
    assert.equal(ctx.field.value.slice(0, 16), "2020-01-02T03:04", "Discard put the photo's date back");
    assert.equal(ctx.sent().length, 0);

    type(ctx, ctx.field, "2021-05-06T07:08:09");
    await openFolder(ctx, "D:/Library/2022", { settle: 6 });
    assert.ok(ctx.asked(), "another folder did not ask");
    click(ctx.window, [...ctx.asked().querySelectorAll("button")].find((b) => b.textContent === "Save"));
    await flush(ctx.window, 12);
    assert.equal(ctx.sent().length, 1, "Save in the question wrote the date");
    assert.equal(ctx.sent()[0].date_taken, "2021-05-06T07:08:09");
  });

  test("Escape puts the photo's date back; a date typed in part is refused, said, and nothing sent", async (t) => {
    const ctx = await onAPhoto(t);
    type(ctx, ctx.field, "2021-05-06T07:08:09");
    press(ctx, ctx.field, "Escape");
    assert.equal(ctx.field.value.slice(0, 16), "2020-01-02T03:04");
    // A browser answers '' for a day with no time, and says so by the field's validity alone.
    Object.defineProperty(ctx.field, "validity", { value: { badInput: true }, configurable: true });
    ctx.field.value = "";
    press(ctx, ctx.field, "Enter");
    await flush(ctx.window, 6);
    assert.equal(ctx.sent().length, 0);
    assert.match(ctx.status(), /^Not saved: give the Date Taken whole/);
  });

  test("a share that did not answer (503): said, and the write line's Retry sends the date once more", async (t) => {
    const ctx = await onAPhoto(t);
    ctx.server.first(SAVE, () => {
      ctx.server.routes.shift();
      return answer(503, { success: false, error: "Could not reach the library's folder just now. Try again." });
    });
    type(ctx, ctx.field, "2021-05-06T07:08:09");
    press(ctx, ctx.field, "Enter");
    await flush(ctx.window, 10);
    assert.match(ctx.status(), /^Not saved: Could not reach the library's folder/);
    const failed = ctx.state.writeQueue.entries.find((entry) => entry.status === "failed");
    assert.ok(failed && failed.retry, "no Retry offered");
    type(ctx, ctx.field, "");    // the owner moved on in the field; the Retry writes what the save held
    failed.retry();
    await flush(ctx.window, 12);
    assert.equal(ctx.sent().length, 2);
    assert.equal(ctx.sent()[1].date_taken, "2021-05-06T07:08:09");
    assert.equal(ctx.state.folderPhotos[0].taken, "2021:05:06 07:08:09");
  });
});
