/**
 * V20: somebody takes tags off the open photo by its pills (owner, 2026-11-15: "when i remove, it seems to delay things until
 * that one tag is removed, can those be queued sort of how clicking on faces are queued"). Each pill's x is one write of the
 * photo in the page's write queue (web/tagpup/edits.js removePhotoTags: POST /api/photos/write op `tags`, by id or path),
 * asking nothing; the click is answered at once and the next pill can be clicked while the write is out. The pill stays
 * until its write answers (plan docs/plans/workbench-cut-4-one-bulk-edit-path.md, cut 4c: the per-file map that hid it at
 * the click, pending.js, is deleted): written, it goes, wherever the page shows or copies the photo's tags (the list, Ctrl+D
 * at its turn); failed, it stays, the status line says why, and the list of writes offers Retry and Dismiss while the next
 * removal still goes. A removal and a save around it go in the order clicked and neither undoes the other; another photo
 * chosen meanwhile shows only its own tags; a pill taken off by the keyboard leaves the focus on the next pill, or on the
 * add box when it was the last; the photo's Delete waits for its removal (#3203); a library photo renamed since the page read it
 * (a title saved in the Faces page, another tab's Smart Rename) is refused 409 `changed_on_disk`, read again by its id and the
 * removal sent again where it is now (photo-write.js readMoved, #3290), its Retry naming the photo as the click held it, even
 * after the owner moved on to another photo; one deleted elsewhere (another tab, the phone) since is read again, answered
 * 404, and settled as gone, as #3289 said it: its row says the photo is no longer in the library and offers no Retry, which
 * could only be refused again (#4099). A photo read from the library while its removal is out (a pill, right arrow, left
 * arrow within the write's second) is read again when the removal's reply lands first: the server may have read the file
 * before the write, and the pill would come back (#4101; was readHeld's, #3225, #3227). Gone with the
 * map: a photo read-only under a change waiting for it (#3204), a chunk never written against a record missing a change
 * clicked before it (#3210, the queue's order keeps it); a failure's words stay until
 * said over by the next (#3221).
 *
 * Every write is held until the test answers it, oldest first, as the routes answer it: the server keeps a model of each
 * file's tags, and a photos/write reply's `written` (a save's, op `set`: its `base`) is what the file holds after it.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import {
  loadApp, FakeServer, answer, photoRecord, flush, openFolder, closeAllApps, pageExports, PEOPLE_ROUTE, peopleRecordsOf,
  SAVE, saveCalls,
  saved, notSaved, savedPhoto, taggedAs, testClock, click, answerDialogs, LEAVE_OPEN, serverPeople,
} from "./harness.mjs";
import { loadViewPage, recordOf } from "./view-page.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const TAXONOMY = [
  { id: 1, tag: "People", name: "People", parent_id: null, has_face: 1 },
  { id: 2, tag: "People/Rowan Ashby", name: "Rowan Ashby", parent_id: 1, has_face: 1 },
  { id: 3, tag: "Cross Country", name: "Cross Country", parent_id: null, has_face: 0 },
  { id: 4, tag: "Harbourside", name: "Harbourside", parent_id: null, has_face: 0 },
  { id: 5, tag: "Kestrel Ridge", name: "Kestrel Ridge", parent_id: null, has_face: 0 },
  { id: 6, tag: "Places", name: "Places", parent_id: null, has_face: 0 },
  { id: 7, tag: "Places/Beach", name: "Beach", parent_id: 6, has_face: 0 },
];
const TAGS = ["Cross Country", "Harbourside", "Kestrel Ridge"];
const A = photoRecord({ filename: "a.jpg" });
const B = photoRecord({ filename: "b.jpg" });

/** What a write leaves in a file holding `tags`: a photos/write change `{add, remove}`. */
const changed = (tags, { add = [], remove = [] }) => [...tags.filter((t) => !remove.includes(t)), ...add.filter((t) => !tags.includes(t))];

async function open(t, { b = [], faces = { faces: [], total: 0, unmatched: 0 }, faceNames = {} } = {}) {
  const held = [];
  // Everyone in a photo as the server reads it after a write (harness.mjs serverPeople): whom its tags name among the
  // people the server lists, and the names its faces carry (`faceNames`, {path: [name]}), each once.
  const peopleIn = (path) => serverPeople(server, path, files.get(path));
  // The files as the server would hold them; a write changes its file when it is answered, in the order it was sent.
  const files = new Map([[A.path, TAGS.slice()], [B.path, b.slice()]]);
  // The request just made is the last call the server saw (FakeServer hands a route only its url).
  // A save's body is held as the photo it names (savedPhoto), the request as it was sent (`sent`).
  const hold = (kind) => (url, sent) => new Promise((resolve) => held.push({
    kind, body: kind === "save" ? savedPhoto(sent) : sent, reply: (made) => resolve(made(url, sent, server)), resolve }));
  const server = new FakeServer()
    .on("/api/tags", TAGS)
    .first(PEOPLE_ROUTE, peopleRecordsOf(TAXONOMY))
    .on("/api/taxonomy/tree", TAXONOMY)
    .on("/api/taxonomy/create", { success: true })
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/suggest-status", { status: "idle" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", [{ ...A, tags: TAGS.slice() }, { ...B, tags: b.slice() }])
    .on("/api/photo-faces", faces)
    .on("/api/photos/write", hold("bulk"))
    .on(SAVE, hold("save"));
  server.faceNames = faceNames;
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/", server });
  ctx.window.console.error = () => {};
  ctx.alerts = [];
  answerDialogs(ctx, (q) => { if (q.kind === "say") ctx.alerts.push(q.message); return q.kind === "say" ? true : LEAVE_OPEN; });
  await openFolder(ctx, "D:/Library/2020", { settle: 6 });
  const $ = (id) => ctx.document.getElementById(id);
  ctx.$ = $;
  ctx.file = (photo) => files.get(photo.path).slice().sort();
  ctx.bulks = () => server.calls.filter((c) => c.url.includes("photos/write") && !SAVE(c.url, c.body)).map((c) => c.body);
  ctx.saves = () => saveCalls(server).map((c) => c.body);
  ctx.order = () => server.calls.filter((c) => c.url.includes("photos/write")).map((c) => (SAVE(c.url, c.body) ? "save" : "bulk"));
  // Which photos each write named, in the order sent: "bulk:a,b", "save:b".
  const named = (path) => (path === A.path ? "a" : "b");
  ctx.writes = () => server.calls.filter((c) => c.url.includes("photos/write"))
    .map((c) => (SAVE(c.url, c.body) ? `save:${named(savedPhoto(c.body).path)}` : `bulk:${Object.keys(c.body.changes).map(named).join(",")}`));
  // Answer the oldest write still held: written, the file then holding what the route leaves in it; or refused with `error`.
  ctx.answer = async (error = null) => {
    const { kind, body, reply, resolve } = held.shift();
    if (error) {
      // A write that failed (the real reply, fixtures/tags_replies.json `not_written`: a share that stopped answering,
      // 400) answers each photo among its `errors`, nothing written; the fake's words in place of the real ones.
      if (kind === "bulk") resolve(taggedAs("not_written", undefined, error)("", body));
      else reply(notSaved(error));
    } else if (kind === "bulk") {
      const written = {};
      for (const [path, change] of Object.entries(body.changes)) {
        files.set(path, changed(files.get(path), change));
        written[path] = { tags: files.get(path).slice(), people: peopleIn(path) };
      }
      // The real reply (`written`, 200) for each photo sent, each its tags as the file holds them now and everyone in it.
      resolve(taggedAs("written", (path) => written[path])("", body));
    } else {
      // A save writes what it changed from the record it was made from (`base`) onto what the file holds.
      const was = body.base ? body.base.tags : files.get(body.path);
      files.set(body.path, changed(files.get(body.path), {
        add: body.tags.filter((t) => !was.includes(t)),
        remove: was.filter((t) => !body.tags.includes(t)),
      }));
      reply(saved({ base: { tags: files.get(body.path).slice(), title: body.title || "" } }));
    }
    await flush(ctx.window, 12);
  };
  ctx.unanswered = () => held.length;
  ctx.pills = () => Array.from(ctx.document.querySelectorAll("#detail-tags .tag-pill, #detail-people .tag-pill"))
    .map((each) => each.textContent);
  ctx.pill = (text) => Array.from(ctx.document.querySelectorAll(".tag-pill")).find((each) => each.textContent === text);
  ctx.takeOff = async (text) => {
    ctx.pill(text).click();
    await flush(ctx.window, 4);
  };
  ctx.status = () => $("status-text").textContent;
  ctx.retries = () => pageExports(ctx.window, "web/tagpup/state.js").state.writeQueue.entries.filter((e) => e.status === "failed" && (e.retry || e.cancel)).length;
  ctx.select = async (photo) => {
    ctx.document.querySelector(`li[data-path="${photo.path.replace(/\\/g, "\\\\")}"]`).click();
    await flush(ctx.window, 8);
  };
  ctx.active = () => {
    const row = ctx.document.querySelector(".photo-item-file.active");
    return row && row.getAttribute("data-path");
  };
  ctx.editable = () => !$("btn-edit-tags").hasAttribute("inert");
  ctx.tagCount = (photo) => {
    const count = ctx.document.querySelector(`li[data-path="${photo.path.replace(/\\/g, "\\\\")}"] .photo-item-tagcount`);
    return count ? count.textContent : "";
  };
  ctx.carry = async () => {
    ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "d", ctrlKey: true, bubbles: true, cancelable: true }));
    await flush(ctx.window, 8);
  };
  await ctx.select(A);
  return ctx;
}

const sorted = (list) => list.slice().sort();

afterEach(() => closeAllApps());

describe("V20: taking tags off the open photo, one write of it each", () => {
  test("a pill clicked: one write of the photo; the pill stays until it answers, then goes", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    assert.equal(ctx.unanswered(), 1, "the write was not sent");
    assert.deepEqual(ctx.bulks()[0].changes, { [A.path]: { id: null, add: [], remove: ["Cross Country"] } });
    assert.deepEqual(sorted(ctx.pills()), TAGS, "the pill went before its write answered");
    assert.ok(ctx.editable(), "the panel's own removal made it read-only");
    await ctx.answer();
    assert.deepEqual(sorted(ctx.pills()), ["Harbourside", "Kestrel Ridge"]);
    assert.equal(ctx.tagCount(A), "2");
    assert.equal(ctx.status(), "Took off Cross Country.");
  });

  test("a person's pill taken off a photo whose face is still named for them: the photo still has them, as the server reads it", async (t) => {
    const ctx = await open(t, { b: ["People/Rowan Ashby", "Harbourside"], faceNames: { [B.path]: ["Rowan Ashby"] } });
    await ctx.select(B);
    const record = () => pageExports(ctx.window, "web/tagpup/state.js").state.folderPhotos.find((each) => each.path === B.path);
    record().people = ["Rowan Ashby"];        // as the scan read it: the keyword and the face
    await ctx.takeOff("People/Rowan Ashby");
    await ctx.answer();
    assert.deepEqual(ctx.file(B), ["Harbourside"]);
    assert.deepEqual(record().people, ["Rowan Ashby"], "the page's own rule took them out of the photo its face names them in");
  });

  test("pills clicked quickly: one write each, one at a time in the order clicked; the file holds none of them", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    await ctx.takeOff("Harbourside");
    await ctx.takeOff("Kestrel Ridge");
    assert.equal(ctx.unanswered(), 1, "a second write went beside the first");
    while (ctx.unanswered()) await ctx.answer();
    assert.deepEqual(ctx.bulks().map((b) => b.changes[A.path].remove), [["Cross Country"], ["Harbourside"], ["Kestrel Ridge"]]);
    assert.deepEqual(ctx.file(A), []);
    assert.deepEqual(ctx.pills(), []);
  });

  test("a pill taken off while another removal is out, then typed back: written in the order clicked, the tag stays", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    await ctx.takeOff("Harbourside");
    ctx.$("input-add-tag").value = "Harbourside";
    ctx.$("btn-add-tag").click();
    await flush(ctx.window, 8);
    while (ctx.unanswered()) await ctx.answer();
    assert.deepEqual(ctx.order(), ["bulk", "bulk", "save"], "the save went ahead of the removal clicked before it");
    assert.deepEqual(ctx.file(A), ["Harbourside", "Kestrel Ridge"], "the removal clicked first undid the tag typed after it");
    assert.deepEqual(sorted(ctx.pills()), ["Harbourside", "Kestrel Ridge"]);
  });

  test("a removal and a save around it: neither undoes the other, and a title's save answered first keeps the pill until its removal", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    ctx.$("input-add-tag").value = "Places/Beach";
    ctx.$("btn-add-tag").click();
    await flush(ctx.window, 8);
    while (ctx.unanswered()) await ctx.answer();
    assert.deepEqual(ctx.order(), ["bulk", "save"]);
    assert.deepEqual(ctx.file(A), ["Harbourside", "Kestrel Ridge", "Places/Beach"]);
    assert.deepEqual(sorted(ctx.pills()), ["Harbourside", "Kestrel Ridge", "Places/Beach"]);

    ctx.$("input-photo-title").value = "Harbour run";
    ctx.$("btn-save-title").click();
    await flush(ctx.window, 8);
    await ctx.takeOff("Harbourside");
    await ctx.answer();
    assert.deepEqual(sorted(ctx.pills()), ["Harbourside", "Kestrel Ridge", "Places/Beach"], "the pill went before its removal answered");
    while (ctx.unanswered()) await ctx.answer();
    assert.equal(ctx.saves().at(-1).title, "Harbour run");
    assert.deepEqual(ctx.file(A), ["Kestrel Ridge", "Places/Beach"]);
    assert.deepEqual(sorted(ctx.pills()), ["Kestrel Ridge", "Places/Beach"]);
  });

  test("a write that fails: the pill stays, the status says why, Retry is offered, and the next removal still goes", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    await ctx.takeOff("Harbourside");
    await ctx.answer("The share did not answer");
    assert.ok(ctx.pill("Cross Country"), "the failed removal's pill went: the file still holds the tag");
    assert.equal(ctx.status(), "Not taken off Cross Country: The share did not answer");
    const row = pageExports(ctx.window, "web/tagpup/state.js").state.writeQueue.entries.find((e) => e.status === "failed");
    assert.equal(row && row.error, "The share did not answer", "the list of writes does not say the removal failed");
    assert.equal(ctx.retries(), 1, "the failed removal offers no Retry");
    assert.equal(ctx.unanswered(), 1, "the removal clicked behind the failed one did not go");
    await ctx.answer();
    assert.deepEqual(sorted(ctx.pills()), ["Cross Country", "Kestrel Ridge"]);
    assert.equal(ctx.status(), "Not taken off Cross Country: The share did not answer", "the next write said over the failure (#3221)");
    pageExports(ctx.window, "web/tagpup/write-queue.js").retryEntry(row);
    await flush(ctx.window, 8);
    await ctx.answer();
    assert.deepEqual(ctx.bulks().at(-1).changes[A.path], { id: null, add: [], remove: ["Cross Country"] }, "Retry sent another change");
    assert.deepEqual(ctx.file(A), ["Kestrel Ridge"]);
    assert.deepEqual(ctx.pills(), ["Kestrel Ridge"]);
  });

  test("a second failure replaces the first on the status line", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    await ctx.takeOff("Harbourside");
    await ctx.answer("The share did not answer");
    await ctx.answer("The file is locked");
    assert.equal(ctx.status(), "Not taken off Harbourside: The file is locked");
  });

  test("another photo chosen while a removal is out opens at once, with its own tags, waiting for nothing; the first, opened again, its tags as written", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    await ctx.select(B);
    // Moving on waits for no pill's removal (owner's V20, 2026-11-15; plan cut 4c, Decided 6): a share takes 1-4 s a pill.
    assert.equal(ctx.active(), B.path, "moving on waited for the pill's write");
    assert.equal(ctx.unanswered(), 1, "the removal was not left out");
    while (ctx.unanswered()) await ctx.answer();
    assert.equal(ctx.active(), B.path);
    assert.deepEqual(ctx.pills(), [], "the first photo's reply drew its tags on the second");
    await ctx.select(A);
    assert.deepEqual(sorted(ctx.pills()), ["Harbourside", "Kestrel Ridge"]);
    assert.deepEqual(ctx.file(A), ["Harbourside", "Kestrel Ridge"]);
  });

  test("a pill taken off by the keyboard leaves the focus on the next pill, the last one on the add box", async (t) => {
    const ctx = await open(t);
    const press = (element) => element.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    ctx.pill("Harbourside").focus();
    press(ctx.pill("Harbourside"));
    await flush(ctx.window, 4);
    assert.equal(ctx.document.activeElement.textContent, "Kestrel Ridge", "the focus left the pills");
    while (ctx.unanswered()) await ctx.answer();
    assert.equal(ctx.document.activeElement.textContent, "Kestrel Ridge", "the reply's redraw dropped the focus");
    press(ctx.document.activeElement);
    await flush(ctx.window, 4);
    assert.equal(ctx.document.activeElement.textContent, "Cross Country");
    while (ctx.unanswered()) await ctx.answer();
    press(ctx.document.activeElement);
    await flush(ctx.window, 4);
    assert.equal(ctx.document.activeElement.id, "input-add-tag");
    while (ctx.unanswered()) await ctx.answer();
    assert.deepEqual(ctx.file(A), []);
  });

  test("Ctrl+D on the next photo copies the tags the photo before holds once its removal is written", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    await ctx.select(B);
    while (ctx.unanswered()) await ctx.answer();
    await ctx.carry();
    while (ctx.unanswered()) await ctx.answer();
    assert.deepEqual(ctx.file(B), ["Harbourside", "Kestrel Ridge"], "the tag taken off the photo before was copied");
  });

  test("a pill whose removal is out cannot be clicked or pressed again; one whose removal failed can (B-7)", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    const pill = ctx.pill("Cross Country");
    assert.equal(pill.getAttribute("aria-disabled"), "true", "the pill is not marked while its removal is out");
    await ctx.takeOff("Cross Country");
    ctx.pill("Cross Country").dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await flush(ctx.window, 4);
    await ctx.answer("The share did not answer");
    assert.deepEqual(ctx.bulks().map((b) => b.changes[A.path].remove), [["Cross Country"]], "a second write of the same removal was queued");
    assert.equal(ctx.unanswered(), 0);
    assert.notEqual(ctx.pill("Cross Country").getAttribute("aria-disabled"), "true", "the failed pill stays inert");
    await ctx.takeOff("Cross Country");
    assert.equal(ctx.unanswered(), 1, "the failed pill cannot be clicked again");
  });

  test("the photo's Delete while its own removal is out is refused, naming the write (#3203), though moving on is not", async (t) => {
    const ctx = await open(t);
    await ctx.takeOff("Cross Country");
    ctx.$("btn-delete-photo").click();
    await flush(ctx.window, 4);
    assert.deepEqual(ctx.alerts, ["A save of this photo is not written yet: wait for it (the list of writes, bottom right), then delete."]);
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("/api/photo/delete")).length, 0);
  });
});

describe("V20: a library photo renamed since the page read it (#3289, #3290)", () => {
  const OLD = recordOf(11).path;
  const RENAMED = "D:\\Library\\2020\\Event 01\\IMG_11 Harbour run.jpg";
  const AGAIN = "D:\\Library\\2020\\Event 01\\IMG_11 Harbour run at dusk.jpg";

  async function view(t) {
    const files = new Map([[11, ["Cross Country", "Harbourside"]]]);
    const moved = new Map();     // photo id -> the path the library holds it at now
    const held = new Set();      // ids whose read is answered when the test says
    const reads = [];
    const failing = { reads: 0 };   // how many of the next reads the share does not answer
    const gone = new Set();      // ids the library no longer has (deleted in another tab, or from the phone)
    const onPhoto = (id) => {
      if (gone.has(id)) return answer(404, { error: "That photo is not in the library." });
      if (failing.reads > 0) {
        failing.reads -= 1;
        return answer(500, { error: "The share did not answer" });
      }
      const now = moved.has(id) ? { path: moved.get(id), filename: moved.get(id).split("\\").pop() } : {};
      const photo = recordOf(id, { tags: (files.get(id) || []).slice(), ...now });
      return held.has(id) ? new Promise((resolve) => reads.push(() => resolve({ photo }))) : { photo };
    };
    const ctx = await loadViewPage(t, { search: "?view=all", onPhoto });
    ctx.out = [];
    ctx.files = files;
    ctx.moved = moved;
    ctx.gone = gone;
    ctx.holdReads = (id) => held.add(id);
    ctx.failReads = (n) => { failing.reads = n; };
    ctx.answerReads = async () => {
      held.clear();
      reads.splice(0).forEach((each) => each());
      await ctx.settle(80);
    };
    ctx.server.first("/api/photos/write", () => new Promise((resolve) => ctx.out.push({ body: ctx.server.calls.at(-1).body, resolve })));
    ctx.sent = () => ctx.server.calls.filter((c) => c.url.includes("/api/photos/write")).map((c) => c.body);
    ctx.reads = (id) => ctx.server.calls.filter((c) => c.url.includes(`/api/library/photo?id=${id}`)).length;
    ctx.pills = () => Array.from(ctx.document.querySelectorAll("#detail-tags .tag-pill")).map((each) => each.textContent);
    ctx.state = pageExports(ctx.window, "web/tagpup/state.js").state;
    ctx.failedRows = () => [...ctx.state.writeQueue.entries].filter((e) => e.status === "failed");
    // The oldest write out answered as the real entry point does: written, or refused whole (409: not at the path it names).
    ctx.answerWrite = async () => {
      const { body, resolve } = ctx.out.shift();
      for (const change of Object.values(body.changes)) ctx.files.set(change.id, changed(ctx.files.get(change.id), change));
      resolve(taggedAs("written", (path, n) => ({ tags: ctx.files.get(Object.values(body.changes)[n].id).slice() }))("", body));
      await ctx.settle(40);
    };
    // The oldest write out failed, as a share that stopped answering fails it (400, nothing written).
    ctx.failWrite = async (why = "The share did not answer") => {
      const { body, resolve } = ctx.out.shift();
      resolve(taggedAs("not_written", undefined, why)("", body));
      await ctx.settle(40);
    };
    ctx.openPhoto = async (id) => {
      ctx.cardById(id).querySelector(".btn-thumbnail-detail").click();
      await ctx.settle(80);
    };
    ctx.refuseWrite = async () => {
      const { body, resolve } = ctx.out.shift();
      resolve(taggedAs("renamed_since")("", body));
      await ctx.settle(40);
    };
    ctx.takeOff = async (text) => {
      Array.from(ctx.document.querySelectorAll(".tag-pill")).find((each) => each.textContent === text).click();
      await ctx.settle(20);
    };
    ctx.press = async (key) => {
      ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
      await ctx.settle(80);
    };
    ctx.cardById(11).querySelector(".btn-thumbnail-detail").click();
    await ctx.settle(80);
    return ctx;
  }

  test("renamed while its removal was out: read again by its id, the removal sent to its new name and written", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    assert.deepEqual(Object.keys(ctx.sent()[0].changes), [OLD]);
    ctx.moved.set(11, RENAMED);   // a title saved in the Faces page, meanwhile
    const reads = ctx.reads(11);
    await ctx.refuseWrite();
    assert.equal(ctx.reads(11), reads + 1, "the photo was not read again by its id");
    assert.equal(ctx.out.length, 1, "the refused removal was not sent again");
    assert.deepEqual(ctx.sent()[1].changes, { [RENAMED]: { id: 11, add: [], remove: ["Cross Country"] } });
    assert.deepEqual(ctx.pills().sort(), ["Cross Country", "Harbourside"], "the pill went before its removal was written");
    await ctx.answerWrite();
    assert.deepEqual(ctx.files.get(11), ["Harbourside"]);
    assert.deepEqual(ctx.pills(), ["Harbourside"]);
    assert.equal(ctx.state.activePhotoPath, RENAMED, "the open photo is still named by the path it had");
    assert.deepEqual(ctx.failedRows(), [], "a photo read again and written was said as a failure");
  });

  test("two pills clicked fast on the renamed photo: both removals land at its new name, no failure", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    ctx.moved.set(11, RENAMED);
    ctx.holdReads(11);
    await ctx.refuseWrite();
    await ctx.takeOff("Harbourside");   // clicked while the photo is read again
    assert.equal(ctx.out.length, 0, "a second write went beside the one being read again");
    await ctx.answerReads();
    assert.deepEqual(ctx.sent()[1].changes, { [RENAMED]: { id: 11, add: [], remove: ["Cross Country"] } });
    await ctx.answerWrite();
    await ctx.settle(40);
    assert.deepEqual(ctx.sent()[2].changes, { [RENAMED]: { id: 11, add: [], remove: ["Harbourside"] } });
    await ctx.answerWrite();
    assert.deepEqual(ctx.files.get(11), []);
    assert.deepEqual(ctx.failedRows(), []);
    assert.deepEqual(Object.keys(ctx.state.removalsOut), [],"a removal out was left behind");
  });

  test("the read of its new path fails: the row says so, and its Retry reads the photo again and writes", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    ctx.moved.set(11, RENAMED);
    // The share does not answer the read again, nor the page's own read after the refusal.
    ctx.failReads(2);
    await ctx.refuseWrite();
    assert.equal(ctx.out.length, 0, "a removal was sent again without its photo read");
    const [row] = ctx.failedRows();
    assert.ok(row && row.retry, "the refused removal offers no Retry");
    assert.match(ctx.document.getElementById("status-text").textContent, /^Not taken off Cross Country: /);
    assert.deepEqual(ctx.pills().sort(), ["Cross Country", "Harbourside"], "the pill went though nothing was written");
    pageExports(ctx.window, "web/tagpup/write-queue.js").retryEntry(row);
    await ctx.settle(40);
    assert.equal(ctx.out.length, 1, "Retry sent nothing");
    await ctx.refuseWrite();
    assert.deepEqual(ctx.sent().at(-1).changes, { [RENAMED]: { id: 11, add: [], remove: ["Cross Country"] } }, "Retry's refusal was not followed");
    await ctx.answerWrite();
    assert.deepEqual(ctx.files.get(11), ["Harbourside"]);
    assert.deepEqual(ctx.failedRows(), []);
  });

  test("renamed again between the read and the send: a failure, and its Retry still finds the photo", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    ctx.moved.set(11, RENAMED);
    await ctx.refuseWrite();
    ctx.moved.set(11, AGAIN);   // renamed again between the read and the write
    await ctx.refuseWrite();
    assert.equal(ctx.out.length, 0, "a second refusal was sent again by itself");
    const [row] = ctx.failedRows();
    assert.ok(row && row.retry, "the second refusal is not a failure with a Retry");
    pageExports(ctx.window, "web/tagpup/write-queue.js").retryEntry(row);
    await ctx.settle(40);
    assert.equal(ctx.out.length, 1, "the Retry of a removal of a photo renamed meanwhile did nothing");
    await ctx.refuseWrite();   // Retry names the photo as the click held it, and follows it again
    assert.deepEqual(Object.keys(ctx.sent().at(-1).changes), [AGAIN]);
    await ctx.answerWrite();
    assert.deepEqual(ctx.files.get(11), ["Harbourside"]);
    assert.deepEqual(ctx.failedRows(), []);
  });

  test("a removal that fails after the owner moved on to another photo: its Retry sends it and it is written (second fix of the dead Retry)", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    await ctx.openPhoto(12);   // moving on waits for no removal (Decided 6): the library view now holds photo 12 alone
    await ctx.failWrite();
    const [row] = ctx.failedRows();
    assert.ok(row && row.retry, "the failed removal offers no Retry");
    pageExports(ctx.window, "web/tagpup/write-queue.js").retryEntry(row);
    await ctx.settle(40);
    assert.equal(ctx.out.length, 1, "Retry sent nothing: the photo is no longer held by the page");
    assert.deepEqual(ctx.sent().at(-1).changes, { [OLD]: { id: 11, add: [], remove: ["Cross Country"] } });
    await ctx.answerWrite();
    assert.deepEqual(ctx.files.get(11), ["Harbourside"]);
    assert.deepEqual(ctx.failedRows(), []);
    assert.deepEqual(Object.keys(ctx.state.removalsOut), [], "a removal out was left behind");
    assert.deepEqual(ctx.pills(), [], "the photo shown now got the first photo's tags");
  });

  test("deleted in another tab while its removal was out: settled as gone, its row says so and offers no Retry (#4099)", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    ctx.gone.add(11);   // deleted in another tab, or from the phone, meanwhile
    const reads = ctx.reads(11);
    await ctx.refuseWrite();   // 409: not the photo this page read (renamed, moved or deleted since)
    assert.equal(ctx.reads(11), reads + 1, "the photo was not read again by its id, or read twice");
    assert.equal(ctx.out.length, 0, "a removal of a photo the library no longer has was sent again");
    assert.deepEqual(ctx.failedRows(), [], "a photo gone was left as a failure whose Retry can only be refused again");
    const box = ctx.document.getElementById("write-queue");
    assert.match(box.querySelector(".write-queue-entry .write-queue-label").textContent, /no longer in the library/);
    assert.equal(box.querySelectorAll(".write-queue-retry").length, 0, "the row of a photo gone offers a Retry");
    assert.match(ctx.document.getElementById("status-text").textContent, /no longer in the library/);
    assert.equal(ctx.state.library.ids.includes(11), false, "the view still holds the photo the library no longer has");
    assert.deepEqual(Object.keys(ctx.state.removalsOut), [], "a removal out was left behind");
    assert.equal(ctx.state.removalTargets.size, 0, "the removal is still held for a Retry");
  });

  test("a pill clicked, right arrow, left arrow within the write's second: the photo read meanwhile does not bring the pill back (#4101)", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    await ctx.press("ArrowRight");   // moving on waits for nothing (Decided 6)
    assert.equal(ctx.state.library.activeId, 12);
    ctx.holdReads(11);
    await ctx.press("ArrowLeft");    // read while the removal is out: the server reads the file as it was before the write
    await ctx.answerWrite();         // the removal's reply lands first...
    await ctx.answerReads();         // ...then the read begun before it
    assert.equal(ctx.state.library.activeId, 11);
    assert.deepEqual(ctx.files.get(11), ["Harbourside"]);
    assert.deepEqual(ctx.pills(), ["Harbourside"], "the read begun before the write's reply brought the pill back");
    assert.deepEqual(ctx.state.folderPhotos[0].tags, ["Harbourside"], "the open photo's record holds the file as it was");
  });

  test("a selection's Add tag ends while the photo is read (an arrow pressed): the read begun before its reply is read again (#4226)", async (t) => {
    const ctx = await view(t);
    await ctx.press("ArrowRight");
    ctx.holdReads(11);
    await ctx.press("ArrowLeft");    // read while the edit is out: the server reads the file as it was before its last chunk
    ctx.files.set(11, ["Cross Country", "Harbourside", "Trips/Coast"]);
    ctx.bulk.edit = { op: "tags", total: 1, requested: 1, changed: 1,
      written: { [OLD]: { tags: ctx.files.get(11).slice(), people: [], mtime: 1700000000, size: 2048 } } };
    const reads = ctx.reads(11);
    await pageExports(ctx.window, "web/tagpup/bulk-run.js").runBulk({ op: "tags", selection: { ids: [11] },
      params: { add: ["Trips/Coast"], remove: [] }, picked: 1,
      desc: { op: "tags", verb: "Add", past: "Added", what: "Trips/Coast", prep: "to", kinds: null } });
    await ctx.answerReads();         // the read begun before the reply answers with the file as it was
    assert.ok(ctx.reads(11) > reads, "the read out when the edit ended was not read again");
    assert.equal(ctx.state.library.activeId, 11);
    assert.deepEqual(ctx.pills(), ["Cross Country", "Harbourside", "Trips/Coast"], "the photo shows the file as it was before the edit");
  });

  test("two pills of one photo out at once, the photo read between their replies: it shows what the last reply left (#4101)", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    await ctx.takeOff("Harbourside");
    await ctx.press("ArrowRight");
    ctx.holdReads(11);
    await ctx.press("ArrowLeft");
    await ctx.answerWrite();
    await ctx.answerReads();         // the first reply landed while it was out: read again, the second removal still out
    await ctx.answerWrite();
    assert.deepEqual(ctx.files.get(11), []);
    assert.deepEqual(ctx.pills(), [], "a removal's pill came back");
    assert.deepEqual(ctx.failedRows(), []);
  });

  test("a removal taken for a clip converted in place (its path changes, no photoRenamed): nothing is left out, a Delete is not refused", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    const { photosRenamed } = pageExports(ctx.window, "web/tagpup/edits.js");
    const { photosWritten } = pageExports(ctx.window, "web/tagpup/cache.js");
    const renames = { [OLD]: RENAMED };
    photosRenamed(renames);    // as clip-convert.js converted does
    photosWritten([OLD], (record) => { record.path = RENAMED; }, renames);
    await ctx.answerWrite();
    assert.deepEqual(Object.keys(ctx.state.removalsOut), [], "the click's key was left behind: every Delete is refused");
    assert.equal(pageExports(ctx.window, "web/tagpup/edits.js").deleteWaits(), false);
  });

  test("a record's path changed in place before the refusal: the photo is still followed to where the library holds it", async (t) => {
    const ctx = await view(t);
    await ctx.takeOff("Cross Country");
    const { photosRenamed } = pageExports(ctx.window, "web/tagpup/edits.js");
    ctx.state.folderPhotos[0].path = RENAMED;   // the page's record was moved in place meanwhile (photosRenamed's other writers)
    photosRenamed({ [OLD]: RENAMED });
    ctx.moved.set(11, RENAMED);
    await ctx.refuseWrite();   // the write sent named OLD: refused, the library holds it at RENAMED
    assert.equal(ctx.out.length, 1, "a write the library holds at the record's own path now was not sent again");
    assert.deepEqual(ctx.sent().at(-1).changes, { [RENAMED]: { id: 11, add: [], remove: ["Cross Country"] } });
    await ctx.answerWrite();
    assert.deepEqual(ctx.failedRows(), []);
  });
});

describe("V20: a folder's photo, named by its path alone, when a Smart Rename hands its name to another photo", () => {
  const TAX = [
    { id: 3, tag: "Cross Country", name: "Cross Country", parent_id: null, has_face: 0 },
    { id: 4, tag: "Harbourside", name: "Harbourside", parent_id: null, has_face: 0 },
  ];

  // Two photos, a.jpg (photo 1: both tags) and b.jpg (photo 2: Cross Country). Smart Rename swaps their names. The model of
  // the files is the server's: a write is done to the file at the path it names when it is sent, whoever holds that name then.
  async function folder(t) {
    const held = [];
    const files = new Map([[A.path, ["Cross Country", "Harbourside"]], [B.path, ["Cross Country"]]]);
    const who = new Map([[A.path, "photo 1"], [B.path, "photo 2"]]);
    const writes = [];
    const server = new FakeServer()
      .on("/api/tags", TAGS)
      .first(PEOPLE_ROUTE, peopleRecordsOf(TAX))
      .on("/api/taxonomy/tree", TAX)
      .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
      .on("/api/folder/suggest-status", { status: "idle" })
      .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
      .on("/api/folder/scan", (url) => (url.includes("2021") ? [] : [{ ...A, tags: files.get(A.path).slice() }, { ...B, tags: files.get(B.path).slice() }]))
      .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
      .on("/api/folder/rename-photos", () => {
        const [fa, fb, wa, wb] = [files.get(A.path), files.get(B.path), who.get(A.path), who.get(B.path)];
        files.set(A.path, fb); files.set(B.path, fa); who.set(A.path, wb); who.set(B.path, wa);
        return answer(200, { success: true, file_only: 0, with_rows: 2, index_rows_moved: 2, index_skipped: 0,
          updated_paths: { [A.path]: B.path, [B.path]: A.path },
          updated_photos: [{ ...A, path: B.path, filename: "b.jpg", tags: fa.slice() }, { ...B, path: A.path, filename: "a.jpg", tags: fb.slice() }] });
      })
      .on("/api/photos/write", (url, sent) => new Promise((resolve) => held.push({
        // The file written is the one holding the name when the write is sent: its photo, wherever it is by the time of the reply.
        sent, resolve, owners: Object.fromEntries(Object.keys(sent.changes).map((path) => [path, who.get(path)])) })));
    const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/", server });
    ctx.window.console.error = () => {};
    ctx.alerts = [];
    answerDialogs(ctx, (question) => {
      if (question.kind === "say") ctx.alerts.push(question.message);
      return question.kind === "say" || question.choices.some(([value]) => value === "ok") ? true : LEAVE_OPEN;   // Smart Rename's question, OK
    });
    ctx.files = files; ctx.who = who; ctx.writes = writes; ctx.held = held;
    await openFolder(ctx, "D:/Library/2020", { settle: 6 });
    ctx.document.querySelector(`li[data-path="${A.path.replace(/\\/g, "\\\\")}"]`).click();
    await flush(ctx.window, 8);
    ctx.state = pageExports(ctx.window, "web/tagpup/state.js").state;
    // A write's reply is held until the test answers it, or fails it.
    ctx.settleHeld = async (error = null) => {
      const { sent, resolve, owners } = held.shift();
      if (error) {
        resolve(taggedAs("not_written", undefined, error)("", sent));
      } else {
        const out = {};
        for (const [path, change] of Object.entries(sent.changes)) {
          const at = [...who.keys()].find((where) => who.get(where) === owners[path]);
          writes.push(`${owners[path]} -${change.remove.join(",")}`);
          files.set(at, files.get(at).filter((tag) => !change.remove.includes(tag)));
          out[path] = files.get(at).slice();
        }
        resolve(taggedAs("written", (path) => ({ tags: out[path] }))("", sent));
      }
      await flush(ctx.window, 12);
    };
    ctx.pill = (text) => Array.from(ctx.document.querySelectorAll(".tag-pill")).find((each) => each.textContent === text);
    ctx.takeOff = async (text) => {
      ctx.pill(text).click();
      await flush(ctx.window, 4);
    };
    ctx.smartRename = async () => {
      for (const box of ctx.document.querySelectorAll(".thumbnail-card .thumbnail-checkbox")) click(ctx.window, box);
      ctx.document.getElementById("rename-grouping-input").value = "Harbour Day";
      const apply = ctx.document.getElementById("btn-apply-rename");
      apply.disabled = false;
      click(ctx.window, apply);
      await flush(ctx.window, 10);
      assert.equal(ctx.who.get(A.path), "photo 2", "the rename did not swap the names");
    };
    ctx.failedRow = () => ctx.state.writeQueue.entries.find((e) => e.status === "failed");
    ctx.retry = async (row) => {
      pageExports(ctx.window, "web/tagpup/write-queue.js").retryEntry(row);
      await flush(ctx.window, 8);
    };
    ctx.finish = async () => {
      while (ctx.held.length) await ctx.settleHeld();
      assert.deepEqual(Object.keys(ctx.state.removalsOut), [], "a removal out was left behind");
      assert.equal(pageExports(ctx.window, "web/tagpup/edits.js").deleteWaits(), false, "a Delete is refused for a write that is over");
    };
    return ctx;
  }

  test("a removal queued behind another while the names are swapped: the photo clicked loses the tag, not the other", async (t) => {
    const ctx = await folder(t);
    await ctx.takeOff("Harbourside");
    await ctx.takeOff("Cross Country");
    await ctx.smartRename();
    await ctx.finish();
    assert.deepEqual(ctx.writes, ["photo 1 -Harbourside", "photo 1 -Cross Country"], "a removal went to the photo that took the name");
    assert.deepEqual(ctx.files.get(A.path), ["Cross Country"], "the other photo lost the tag");
    assert.deepEqual(ctx.files.get(B.path), []);
  });

  test("Retry of a failed removal after the names are swapped: the photo clicked loses the tag, not the other", async (t) => {
    const ctx = await folder(t);
    await ctx.takeOff("Cross Country");
    await ctx.settleHeld("The share did not answer");
    const row = ctx.failedRow();
    assert.ok(row && row.retry, "the failed removal offers no Retry");
    await ctx.smartRename();
    await ctx.retry(row);
    await ctx.finish();
    assert.deepEqual(ctx.writes, ["photo 1 -Cross Country"], "Retry went to the photo that took the name");
    assert.deepEqual(ctx.files.get(A.path), ["Cross Country"]);
    assert.deepEqual(ctx.files.get(B.path), ["Harbourside"]);
  });

  test("Retry from another folder after the names are swapped: the same", async (t) => {
    const ctx = await folder(t);
    await ctx.takeOff("Cross Country");
    await ctx.settleHeld("The share did not answer");
    const row = ctx.failedRow();
    await ctx.smartRename();
    await openFolder(ctx, "D:/Library/2021", { settle: 6 });
    await ctx.retry(row);
    await ctx.finish();
    assert.deepEqual(ctx.writes, ["photo 1 -Cross Country"], "Retry from another folder went to the photo that took the name");
    assert.deepEqual(ctx.files.get(A.path), ["Cross Country"]);
  });
});
