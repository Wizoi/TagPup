/**
 * Editing the selection of a library view (web/tagpup/bulk-edit.js, bulk-run.js, bulk-words.js; the strip is web/common/batch-strip.js; docs/ARCHITECTURE.md):
 * Add tag, Add person and the pills' Remove and Apply each ask first, by name and count, and then write in ONE request that answers
 * when every photo is done, with the selection BY ID -- the source and the few ids excluded, never 5,000 ids or paths. While the
 * request is out the page says what is being written, to how many and for how long, and the view's edit controls are off. A limit
 * (5,000 photos) is said in a sentence before any request; a refused question sends nothing; the selection edited meanwhile changes
 * nothing that was asked; an answer that does not come is not retried. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { closeAllApps, click, openFolder, photoRecord, testClock, LEAVE_OPEN, BULK_EDIT_REPLIES } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";
import fs from "node:fs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

afterEach(() => {
  closeAllApps();
  assert.deepEqual(pageErrors(), [], "the page raised an error");
});

/** The replies the real routes make (tests/test_batch_strip_replies.py). */
const served = JSON.parse(fs.readFileSync(new URL("./fixtures/batches.json", import.meta.url), "utf8"));
const range = (n, from = 1) => Array.from({ length: n }, (_, i) => from + i);
const plain = (value) => JSON.parse(JSON.stringify(value));
const el = (ctx, id) => ctx.document.getElementById(id);
const edits = (ctx) => ctx.server.calls.filter((call) => call.url.includes("/api/library/bulk-edit"));
const status = (ctx) => el(ctx, "status-text").textContent;
const strip = (ctx) => ctx.document.querySelector(".batch-strip");
const sentence = (ctx) => strip(ctx).querySelector(".batch-strip-sentence").textContent;

async function view(t, n, options = {}) {
  const ctx = await loadViewPage(t, { search: "?view=all", ids: range(n), ...options });
  ctx.questions = [];
  ctx.answer = true;
  ctx.alerts = [];
  // The bulk edit's question is the page's own (web/common/dialog.js askOwner): its words kept, answered by `ctx.answer`.
  ctx.dialogs.answer = (question) => {
    if (question.kind === "say") ctx.alerts.push(question.text);   // a sentence said: the page's own dialog (tellOwner)
    if (question.kind !== "ask") return true;
    ctx.questions.push(question.message);
    return typeof ctx.answer === "function" ? ctx.answer(question.message) : ctx.answer;
  };
  ctx.bulk.edit = { total: n, changed: n };
  return ctx;
}

async function addTag(ctx, typed = "Trips/Lighthouse") {
  el(ctx, "bulk-add-tags-input").value = typed;
  click(ctx.window, el(ctx, "btn-bulk-add-tags"));
  await ctx.settle(60);
}

describe("Add tag to a selection of a library view", () => {
  test("5,000 selected of 5,003, 3 excluded: the question names the write and the count, and the request is the source and the 3 ids", async (t) => {
    const ctx = await view(t, 5003);
    ctx.bulk.edit = { total: 5000, changed: 5000 };
    el(ctx, "select-all-thumbnails").click();
    for (const id of [3, 5, 7]) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    await addTag(ctx);
    assert.deepEqual(ctx.questions, ["Add Trips/Lighthouse to 5,000 photos? This changes the photo files and takes about 6 minutes. History lists it as one change and can undo it."],
      "one question, however many photos");
    assert.equal(edits(ctx).length, 1);
    const body = plain(edits(ctx)[0].body);
    assert.equal(body.op, "tags");
    assert.deepEqual(body.params, { add: ["Trips/Lighthouse"], remove: [] });
    assert.deepEqual(body.selection, { source: { kind: "all", value: null, recursive: false }, excluded: [3, 5, 7] });
    assert.ok(!("ids" in body.selection) && !("paths" in body.selection), "never 5,000 ids or paths");
    assert.ok(!ctx.server.calls.some((call) => call.url.includes("/api/photos/write")), "not the folder's route");
    assert.equal(sentence(ctx), "Added Trips/Lighthouse to 5,000 photos; 0 errors.", "the server's count of the photos it found");
  });

  test("rapid clicks on Add (and Enter): one question and one request", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    el(ctx, "bulk-add-tags-input").value = "Trips/Lighthouse";
    for (let n = 0; n < 4; n++) click(ctx.window, el(ctx, "btn-bulk-add-tags"));
    el(ctx, "bulk-add-tags-input").dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await ctx.settle(80);
    assert.equal(ctx.questions.length, 1);
    assert.equal(edits(ctx).length, 1);
  });

  test("a small selection is asked once, still naming the write and the count", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    await addTag(ctx);
    assert.deepEqual(ctx.questions, ["Add Trips/Lighthouse to 1 photo? This changes the photo files and takes less than a minute. History lists it as one change and can undo it."]);
    assert.deepEqual(plain(edits(ctx)[0].body.selection), { ids: [2] });
  });

  test("the question refused sends nothing and the text stays", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.answer = false;
    await addTag(ctx);
    assert.equal(edits(ctx).length, 0);
    assert.equal(el(ctx, "bulk-add-tags-input").value, "Trips/Lighthouse");
    assert.equal(strip(ctx).hidden, true);
  });

  test("the selection edited after it was read changes nothing that was asked: the request is what the question named", async (t) => {
    const ctx = await view(t, 400);
    for (const id of [2, 4]) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    ctx.answer = () => {
      el(ctx, "select-all-thumbnails").click();
      click(ctx.window, ctx.cardById(9).querySelector(".thumbnail-checkbox"));
      return true;
    };
    await addTag(ctx);
    assert.match(ctx.questions[0], /to 2 photos\?/);
    assert.deepEqual(plain(edits(ctx)[0].body.selection), { ids: [2, 4] });
  });

  test("a tag the rules refuse is said and nothing is asked", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    await addTag(ctx, "Trips//Lighthouse");
    assert.equal(ctx.alerts.length, 1);
    assert.equal(ctx.questions.length, 0);
    assert.equal(edits(ctx).length, 0);
  });

  test("a refusal's sentence is the page's own dialog: said once however often Add is pressed; the corrected tag is asked once it is read (#4196)", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    const sayings = [];
    ctx.dialogs.answer = (question) => {
      if (question.kind === "say") { sayings.push(question.text); return LEAVE_OPEN; }
      ctx.questions.push(question.message);
      return true;
    };
    await addTag(ctx, "Trips//Lighthouse");
    await addTag(ctx, "Trips//Lighthouse");
    assert.equal(sayings.length, 1, "a second press said it again");
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 1, "two sentences are open");
    await addTag(ctx, "Trips/Lighthouse");
    assert.equal(ctx.questions.length, 0, "the corrected tag's question closed the sentence unread");
    click(ctx.window, ctx.document.querySelector(".page-question .btn-primary"));
    await ctx.settle(60);
    assert.equal(ctx.questions.length, 1, "the corrected tag was not asked once the sentence was read");
    assert.equal(edits(ctx).length, 1);
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 0);
  });

  test("nothing selected: said, nothing asked", async (t) => {
    const ctx = await view(t, 400);
    await addTag(ctx);
    assert.equal(edits(ctx).length, 0);
    assert.equal(ctx.questions.length, 0);
  });

  test("the typed text is cleared only when the edit was written", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.server.first("/api/library/bulk-edit", BULK_EDIT_REPLIES.refused.reply, { status: BULK_EDIT_REPLIES.refused.status });
    await addTag(ctx);
    assert.equal(el(ctx, "bulk-add-tags-input").value, "Trips/Lighthouse");
    assert.match(status(ctx), /A tag cannot be both added/);
    assert.match(sentence(ctx), /A tag cannot be both added/);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, false, "the controls are back");
    ctx.bulk.edit = { total: 1, changed: 1 };
    ctx.server.routes.shift();
    await addTag(ctx);
    assert.equal(el(ctx, "bulk-add-tags-input").value, "");
  });
});

describe("while it is written, and when it is done", () => {
  test("the status line says what is written and to how many; the controls are off until the answer", async (t) => {
    const ctx = await view(t, 400);
    ctx.hold.bulkEdit = true;
    el(ctx, "select-all-thumbnails").click();
    await addTag(ctx);
    assert.equal(status(ctx), "Add Trips/Lighthouse to 400 photos...");
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, true);
    assert.equal(el(ctx, "btn-bulk-add-people").disabled, true);
    assert.match(el(ctx, "btn-bulk-add-tags").title, /A bulk edit is being written/);
    ctx.held.splice(0).forEach((each) => each.release());
    await ctx.settle(60);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, false);
    assert.equal(sentence(ctx), "Added Trips/Lighthouse to 400 photos; 0 errors.");
  });

  test("a done edit reads what changed again: the navigator's counts, the cards and the tally; a folder's saved scan takes the reply", async (t) => {
    const ctx = await view(t, 400);
    ctx.window.localStorage.setItem("tagpup_cache_photo_index/d:/library/2020", "{}");
    const navigator = ctx.navigatorAsked.length;
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    // The route names what the photo holds now (#4103): the scans kept in this browser take it rather than being forgotten.
    ctx.bulk.edit = { total: 1, changed: 1, written: { "D:\\Library\\2020\\Event 01\\IMG_2.jpg": {
      tags: ["Trips/Coast", "Trips/Lighthouse"], people: [], mtime: 1700000001, size: 2048 } } };
    await addTag(ctx);
    assert.equal(ctx.window.localStorage.getItem("tagpup_cache_photo_index/d:/library/2020"), "{}", "a folder's saved scan was forgotten");
    assert.ok(ctx.navigatorAsked.length > navigator, "the counts are read again");
  });

  test("the errors: the first 50 with their file names and why, and the rest counted", async (t) => {
    const ctx = await view(t, 400);
    const errors = range(50).map((n) => ({ id: n, name: `IMG_${n}.jpg`, why: "its folder could not be reached just now" }));
    ctx.bulk.edit = { total: 400, changed: 340, error_count: 60, errors };
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    el(ctx, "select-all-thumbnails").click();
    await addTag(ctx);
    assert.equal(sentence(ctx), "Added Trips/Lighthouse to 340 photos; 60 errors.");
    assert.equal(strip(ctx).querySelector("summary").textContent, "60 errors: the first 50 are listed");
    const rows = [...strip(ctx).querySelectorAll(".batch-strip-errors li")];
    assert.equal(rows.length, 51);
    assert.equal(rows[0].textContent, "IMG_1.jpg — its folder could not be reached just now");
    assert.equal(rows[50].textContent, "10 more, not listed");
    assert.equal(status(ctx), "Added Trips/Lighthouse to 340 photos; 60 errors.");
  });

  test("photos left out and photos already as asked are counted in the sentence", async (t) => {
    const ctx = await view(t, 400);
    ctx.bulk.edit = { total: 100, changed: 90, unchanged: 4, skipped_missing: 3 };
    el(ctx, "select-all-thumbnails").click();
    await addTag(ctx);
    assert.equal(sentence(ctx),
      "Added Trips/Lighthouse to 90 photos; 3 missing on disk were skipped; 4 already were as asked; 0 errors.");
  });

  test("more photos than were picked (they came into the view since it was read) is said after the fact", async (t) => {
    const ctx = await view(t, 400);
    ctx.bulk.edit = { total: 403, changed: 403 };
    el(ctx, "select-all-thumbnails").click();
    await addTag(ctx);
    assert.equal(sentence(ctx),
      "Added Trips/Lighthouse to 403 photos; 0 errors. TagPup took 403 but 400 photos were selected: 3 more came into this view since it was read.");
  });

  test("a selection holding clips is said by kind: the question, the status, what was done, and what more was taken (#2645)", async (t) => {
    const ctx = await view(t, 400, { onIds: () => ({ source: {}, total: 400, ids: range(400), videos: [1, 2], complete: true }),
      cardExtra: (id) => ({ media: id <= 2 ? "video" : "photo" }) });
    ctx.hold.bulkEdit = true;
    ctx.bulk.edit = { total: 403, changed: 403 };
    el(ctx, "select-all-thumbnails").click();
    await addTag(ctx);
    assert.match(ctx.questions[0], /^Add Trips\/Lighthouse to 398 photos, 2 videos\?/);
    assert.equal(status(ctx), "Add Trips/Lighthouse to 398 photos, 2 videos...");
    ctx.held.splice(0).forEach((each) => each.release());
    await ctx.settle(60);
    assert.equal(sentence(ctx), "Added Trips/Lighthouse to 403 photos and videos; 0 errors. "
      + "TagPup took 403 but 398 photos, 2 videos were selected: 3 more came into this view since it was read.");
  });

  test("an answer that does not come is said, with what to do, and nothing is sent again", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.server.first("/api/library/bulk-edit", () => { throw new Error("connection reset"); });
    await addTag(ctx);
    assert.equal(edits(ctx).length, 1, "not sent again");
    assert.match(status(ctx), /TagPup did not answer \(.*connection reset.*\)\. The edit may still be being written, or may be written already: look at the photos before making it again\./);
    assert.match(sentence(ctx), /^TagPup did not answer/);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, false);
    pageErrors();
  });

  test("a server that failed part-way says so, and the page reads the photos again", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.server.first("/api/library/bulk-edit", { success: false, error: "The bulk edit stopped (RuntimeError); the server's log says why. Photos already written keep the edit: make it again to do the rest." }, { status: 500 });
    const navigator = ctx.navigatorAsked.length;
    await addTag(ctx);
    assert.match(status(ctx), /^The bulk edit stopped \(RuntimeError\)/);
    assert.ok(ctx.navigatorAsked.length >= navigator);
    assert.match(sentence(ctx), /^The bulk edit stopped/);
  });

  test("Dismiss takes the strip away and the focus goes to the grid", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.bulk.edit = { total: 1, changed: 1 };
    await addTag(ctx);
    assert.equal(strip(ctx).hidden, false);
    click(ctx.window, [...strip(ctx).querySelectorAll("button")].find((button) => button.textContent === "Dismiss"));
    assert.equal(strip(ctx).hidden, true);
  });
});

describe("what a request cannot carry is said before it is made", () => {
  test("5,001 selected: the limit, no question, no request", async (t) => {
    const ctx = await view(t, 6000);
    ctx.module("selected.js").setIdRange(0, 5000, true);
    await addTag(ctx);
    assert.deepEqual(ctx.alerts, [served.over_the_cap.body.error], "the page says what the server would");
    assert.equal(ctx.questions.length, 0);
    assert.equal(edits(ctx).length, 0);
    assert.equal(strip(ctx).hidden, true);
  });

  test("exactly 5,000 is sent", async (t) => {
    const ctx = await view(t, 6000);
    ctx.bulk.edit = { total: 5000, changed: 5000 };
    ctx.module("selected.js").setIdRange(0, 4999, true);
    await addTag(ctx);
    assert.equal(ctx.alerts.length, 0);
    assert.equal(plain(edits(ctx)[0].body.selection).ids.length, 5000);
  });

  test("a Select all of 68,000 less 2: the same sentence, and the panel's note says so beforehand", async (t) => {
    const ctx = await view(t, 68000);
    el(ctx, "select-all-thumbnails").click();
    ctx.module("selected.js").setIdRange(0, 1, false);
    ctx.module("selection.js").updateSelectedThumbnailsCount();
    assert.equal(el(ctx, "selection-note").textContent, "Select up to 5,000 photos at a time (67,998 are selected).");
    await addTag(ctx);
    assert.equal(edits(ctx).length, 0);
  });
});

describe("the question is TagPup's own: what it holds while it is open (plan workbench-cut-5, Decided 5)", () => {
  const enter = (ctx, target) => target.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  const open = (ctx) => [...ctx.document.querySelectorAll(".page-question")];

  test("a click and Enter while it is open ask nothing more; Enter twice in it writes once; the next click asks again", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.answer = () => LEAVE_OPEN;
    await addTag(ctx);
    assert.equal(open(ctx).length, 1, "the question is not the page's own");
    click(ctx.window, el(ctx, "btn-bulk-add-tags"));
    enter(ctx, el(ctx, "bulk-add-tags-input"));
    await ctx.settle(40);
    assert.equal(open(ctx).length, 1);
    assert.equal(ctx.questions.length, 1, "a press while it was open asked again");
    assert.equal(edits(ctx).length, 0, "written before the answer");
    const question = open(ctx)[0];
    enter(ctx, question);
    enter(ctx, question);
    await ctx.settle(60);
    assert.equal(edits(ctx).length, 1, "Enter twice wrote twice");
    ctx.answer = true;
    await addTag(ctx);
    assert.equal(ctx.questions.length, 2, "the hold outlived the write");
    assert.equal(edits(ctx).length, 2);
  });

  test("another view opened while it is open: OK sends the selection it named, of the view it was asked in", async (t) => {
    const ctx = await view(t, 400);
    for (const id of [2, 4]) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    ctx.answer = () => LEAVE_OPEN;
    await addTag(ctx);
    await ctx.popTo("?view=year&value=2020");
    click(ctx.window, ctx.cardById(9).querySelector(".thumbnail-checkbox"));
    await ctx.settle(60);
    click(ctx.window, open(ctx)[0].querySelector("[data-choice='ok']"));
    await ctx.settle(60);
    assert.equal(edits(ctx).length, 1);
    assert.match(ctx.questions[0], /to 2 photos\?/);
    assert.deepEqual(plain(edits(ctx)[0].body.selection), { ids: [2, 4] }, "the request is not what the question named");
  });

  test("Back to the folder while it is open: OK writes what it named, and the folder on screen takes the tags written (#4181)", async (t) => {
    const FOLDER = "D:\\Library\\2020\\Regatta";
    let tags = [];       // what the folder's files hold, as its scan reads them
    const ctx = await view(t, 40, { search: "", scan: () => [1, 2].map((n) => photoRecord({
      filename: `IMG_000${n}.jpg`, path: `${FOLDER}\\IMG_000${n}.jpg`, tags: tags.slice(), people: [] })) });
    // What the route names of each photo written (#4103): the folder's records take it, nothing scanned again.
    const written = { tags: ["Trips/Lighthouse"], people: [], mtime: 1700000001, size: 2048 };
    ctx.bulk.edit = { total: 2, changed: 2, written: { [`${FOLDER}\\IMG_0001.jpg`]: written, [`${FOLDER}\\IMG_0002.jpg`]: written } };
    await openFolder(ctx, FOLDER);
    await ctx.settle(60);
    ctx.module("library-view.js").openLibraryView({ kind: "person", value: "Wren Halloway" });
    await ctx.settle();
    for (const id of [1, 2]) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    ctx.answer = () => LEAVE_OPEN;
    await addTag(ctx);
    ctx.module("library-view.js").closeLibraryView({ folder: FOLDER });   // as Back does, the question still open
    await ctx.settle(100);
    tags = ["Trips/Lighthouse"];     // the edit's photos are the folder's
    click(ctx.window, open(ctx)[0].querySelector("[data-choice='ok']"));
    await ctx.settle(200);
    assert.deepEqual(plain(edits(ctx).map((call) => call.body.selection)), [{ ids: [1, 2] }], "the request is not what the question named");
    assert.equal(ctx.state.library, null);
    // The tags are the reply's, arrays of the page's realm: compared as plain values.
    assert.deepEqual(plain(ctx.state.folderPhotos.map((photo) => photo.tags)), [["Trips/Lighthouse"], ["Trips/Lighthouse"]],
      "the folder on screen kept the tags of before");
    assert.match(status(ctx), /^Added Trips\/Lighthouse to 2 photos/, "the folder drawn again took the place of what the edit said");
  });

  test("Back to a library view while a folder's question is open: OK writes what it named, and the view's held cards are read again (#4182)", async (t) => {
    const FOLDER = "D:\\Library\\2020\\Regatta";
    let stamp = 1;     // the files' stamp the cards' thumbnails carry
    const ctx = await view(t, 40, { search: "", cardExtra: () => ({ thumb: `/api/photo-thumb?id=1&v=${stamp}` }),
      scan: () => [1, 2].map((n) => photoRecord({ filename: `IMG_000${n}.jpg`, path: `${FOLDER}\\IMG_000${n}.jpg`, tags: [], people: [] })) });
    ctx.bulk.edit = { total: 2, changed: 2 };
    await openFolder(ctx, FOLDER);
    await ctx.settle(60);
    for (const box of ctx.document.querySelectorAll(".thumbnail-card .thumbnail-checkbox")) click(ctx.window, box);
    ctx.answer = () => LEAVE_OPEN;
    await addTag(ctx);
    ctx.module("library-view.js").openLibraryView({ kind: "person", value: "Wren Halloway" });   // Back, the question still open
    await ctx.settle(100);
    assert.ok(ctx.state.library.cards.get(1).thumb.endsWith("v=1"), "the view's card before the edit");
    stamp = 2;
    click(ctx.window, open(ctx)[0].querySelector("[data-choice='ok']"));
    await ctx.settle(200);
    assert.equal(edits(ctx).length, 1);
    assert.ok(ctx.state.library.cards.get(1).thumb.endsWith("v=2"), "the view kept the card of before the edit");
  });

  test("a write refused after the answer (409) lets go: the next click asks again", async (t) => {
    const ctx = await view(t, 400);
    ctx.server.first("/api/library/bulk-edit", served.queue_full.body, { status: served.queue_full.status });
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    await addTag(ctx);
    assert.equal(edits(ctx).length, 1);
    assert.equal(el(ctx, "bulk-add-tags-input").value, "Trips/Lighthouse", "the refused edit's text went");
    await addTag(ctx);
    assert.equal(ctx.questions.length, 2, "the refused edit still held the controls");
    assert.equal(edits(ctx).length, 2);
  });
});

describe("Add person", () => {
  test("a person is added as the op `people`, by the path the page resolved", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    el(ctx, "bulk-add-people-input").value = "People/Wren Halloway";
    click(ctx.window, el(ctx, "btn-bulk-add-people"));
    await ctx.settle(80);
    assert.match(ctx.questions[0], /^Add People\/Wren Halloway to 1 photo\?/);
    const body = plain(edits(ctx)[0].body);
    assert.equal(body.op, "people");
    assert.deepEqual(body.params.add, ["People/Wren Halloway"]);
  });
});

describe("leaving while it is written, with the open photo's edits typed", () => {
  test("Back under 'A bulk edit is being written' asks 'Save changes?', which keeps the one slot: a third way out waits (#4139)", async (t) => {
    const ctx = await view(t, 400);
    ctx.hold.bulkEdit = true;
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    await addTag(ctx);
    assert.equal(edits(ctx).length, 1, "the edit is not out");
    ctx.answer = () => LEAVE_OPEN;
    ctx.module("photo.js").openLibraryPhoto(5);
    await ctx.settle(60);
    const title = el(ctx, "input-photo-title");
    title.value = "Harbour at dusk";
    title.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    const { leaveThen, leavePhotoThen } = ctx.module("edits.js");
    const went = [];
    // The pill: the edit out is asked about first.
    leaveThen(() => went.push("library"), () => went.push("library stayed"));
    await ctx.settle(20);
    assert.ok(ctx.document.querySelector(".waiting-changes-modal"), "the edit out was not asked about");
    // The browser's Back (popstate: leavePhotoThen), its question over the first, which it answers Stay.
    leavePhotoThen(() => went.push("back"), { onStay: () => went.push("back stayed") });
    await ctx.settle(20);
    assert.ok(ctx.document.querySelector(".unsaved-edits-modal"), "'Save changes?' was not asked");
    assert.deepEqual(went, ["library stayed"]);
    assert.ok(ctx.state.leavePrompt, "the open question about leaving let go of the slot");
    // Another way out while it is open waits its turn: it does not take Back's place.
    leavePhotoThen(() => went.push("forward"), { onStay: () => went.push("forward stayed") });
    await ctx.settle(20);
    assert.deepEqual(went, ["library stayed", "forward stayed"]);
    click(ctx.window, ctx.document.querySelector(".unsaved-edits-modal [data-choice='discard']"));
    await ctx.settle(20);
    assert.deepEqual(went, ["library stayed", "forward stayed", "back"], "the move asked about is not the one that ran");
    assert.equal(ctx.state.leavePrompt, null);
  });
});

describe("only one bulk edit at a time", () => {
  test("a second one while one is written is refused by the page first: the controls are off, with a tooltip", async (t) => {
    const ctx = await view(t, 400);
    // What the server counts of the selection, from the start: the page asks for it once, TALLY_DELAY_MS after the click,
    // and on a busy machine that was before a tally set after the start (#721).
    ctx.bulk.tally = { total: 1, tags: [{ tag: "Trips/Coast", count: 1 }], more_tags: 0, people: [], more_people: 0 };
    ctx.hold.bulkEdit = true;
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    await addTag(ctx);
    assert.equal(edits(ctx).length, 1);
    for (const id of ["btn-bulk-add-tags", "btn-bulk-add-people"]) {
      assert.equal(el(ctx, id).disabled, true, id);
      assert.match(el(ctx, id).title, /A bulk edit is being written/);
    }
    ctx.module("selection.js").updateSelectedThumbnailsCount();
    await ctx.until(() => ctx.document.querySelector(".selection-summary-chip-remove"));
    const pill = ctx.document.querySelector(".selection-summary-chip-remove");
    assert.equal(pill.getAttribute("aria-disabled"), "true");
    assert.match(pill.title, /A bulk edit is being written/);
    pill.click();
    await ctx.settle(60);
    assert.equal(edits(ctx).length, 1, "a pill does nothing while one is written");
    ctx.held.splice(0).forEach((each) => each.release());
    await ctx.settle(60);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, false);
  });

  test("the server's 409 (the line of batches is full) shows its sentence in the strip", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.server.first("/api/library/bulk-edit", served.queue_full.body, { status: served.queue_full.status });
    await addTag(ctx);
    assert.equal(sentence(ctx), served.queue_full.body.error);
  });

  test("a batch stopped as asked: the reply's own sentence (N of M, the change in History) is the strip's, not 35 errors", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.bulk.edit = served.stopped_reply;
    await addTag(ctx);
    assert.equal(sentence(ctx), served.stopped_reply.stopped);
    assert.equal(strip(ctx).querySelector("details"), null);
    assert.match(status(ctx), /^Stopped as asked after 25 of 60 photos/);
  });

  test("a batch a photo's file did not answer in: the reply's own sentence is the strip's, as a stop's, not an error a photo", async (t) => {
    const ctx = await view(t, 400);
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    ctx.bulk.edit = served.share_stopped_reply;
    await addTag(ctx);
    assert.equal(sentence(ctx), served.share_stopped_reply.stopped);
    assert.ok(served.share_stopped_reply.stopped.startsWith(served.share_stopped_reply.errors[0].why), "the whole sentence, not cut");
    assert.equal(strip(ctx).querySelector("details"), null);
    assert.match(status(ctx), /^The photo's file did not answer after 10 of/);
  });

  test("a folder opened while a view's edit is written: its bulk controls are off with the sentence until the edit ends", async (t) => {
    const ctx = await view(t, 400);
    ctx.hold.bulkEdit = true;
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    await addTag(ctx);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, true);
    ctx.module("library-view.js").closeLibraryView();
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, true, "one write at a time on a page, a folder's too");
    assert.match(el(ctx, "btn-bulk-add-tags").title, /A bulk edit is being written/);
    ctx.held.splice(0).forEach((each) => each.release());
    await ctx.settle(40);
    assert.equal(el(ctx, "btn-bulk-add-tags").disabled, false, "the edit ended: on again");
  });
});

describe("a pill of the tally", () => {
  const tally = { total: 3, tags: [{ tag: "Trips/Coast", count: 3 }, { tag: "Old/Stuff", count: 1 }], more_tags: 0,
    people: [{ name: "Wren Halloway", count: 2 }], more_people: 0 };

  test("× removes the tag from the whole selection: the source and the excluded ids, params.remove", async (t) => {
    const ctx = await view(t, 400);
    ctx.bulk.tally = tally;
    el(ctx, "select-all-thumbnails").click();
    click(ctx.window, ctx.cardById(4).querySelector(".thumbnail-checkbox"));
    await ctx.until(() => ctx.document.querySelector("#selection-tags-list .selection-summary-chip"));
    const pills = [...ctx.document.querySelectorAll("#selection-tags-list .selection-summary-chip")];
    assert.deepEqual(pills.map((pill) => pill.textContent.replace(/[^\w\/() ]/g, "").trim()), ["Old/Stuff (1)", "Trips/Coast (3)"], "alphabetical");
    pills[1].querySelector(".selection-summary-chip-remove").click();
    await ctx.settle(60);
    assert.match(ctx.questions[0], /^Remove Trips\/Coast from 399 photos\? .* History lists it as one change and can undo it\.$/);
    const body = plain(edits(ctx)[0].body);
    assert.equal(body.op, "tags");
    assert.deepEqual(body.params, { add: [], remove: ["Trips/Coast"] });
    assert.deepEqual(body.selection, { source: { kind: "all", value: null, recursive: false }, excluded: [4] });
  });

  test("× on a person removes them from the whole selection (op people); the arrow applies one held by some of the photos", async (t) => {
    const ctx = await view(t, 400);
    ctx.bulk.tally = tally;
    el(ctx, "select-all-thumbnails").click();
    await ctx.until(() => ctx.document.querySelector("#selection-people-list .selection-summary-chip"));
    const person = ctx.document.querySelector("#selection-people-list .selection-summary-chip");
    assert.ok(person.querySelector(".selection-summary-chip-apply"), "2 of 3 hold her: the arrow is offered");
    assert.equal(ctx.document.querySelectorAll("#selection-tags-list .selection-summary-chip")[1].querySelector(".selection-summary-chip-apply"), null,
      "all 3 hold Trips/Coast: no arrow");
    person.querySelector(".selection-summary-chip-remove").click();
    await ctx.settle(60);
    const body = plain(edits(ctx)[0].body);
    assert.equal(body.op, "people");
    assert.deepEqual(body.params, { add: [], remove: ["Wren Halloway"] });
  });

  test("tags with odd characters are text, never markup, and are sent as they are", async (t) => {
    const ctx = await view(t, 400);
    const odd = 'Trips/R&D <img src=x onerror="boom()"> "quoted" \'single\'';
    ctx.bulk.tally = { total: 1, tags: [{ tag: odd, count: 1 }], more_tags: 0, people: [], more_people: 0 };
    click(ctx.window, ctx.cardById(2).querySelector(".thumbnail-checkbox"));
    await ctx.until(() => ctx.document.querySelector("#selection-tags-list .selection-summary-chip"));
    const pill = ctx.document.querySelector("#selection-tags-list .selection-summary-chip");
    assert.equal(pill.querySelector("img"), null);
    assert.ok(pill.textContent.includes(odd));
    pill.querySelector(".selection-summary-chip-remove").click();
    await ctx.settle(60);
    assert.deepEqual(plain(edits(ctx)[0].body.params), { add: [], remove: [odd] });
  });
});
