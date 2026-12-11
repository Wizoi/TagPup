/**
 * Owner scenario (D12, the header Undo): somebody copies the tags of the photo before (Ctrl+D) or applies every suggestion
 * (Apply All), then presses Ctrl+Z or the header's Undo (web/tagpup/undo.js; docs/plans/workbench-cut-4-one-bulk-edit-path.md,
 * cut 4b). The write's reply named its journal change, and the undo is the journal's undo of it, through the History
 * page's route: one ask to apply it, which the server rehearses first (#4062). A refusal says the journal's sentence and
 * writes nothing; so does the server's error (a 409 while a root change holds the library, a 500), the Undo offered again
 * (#4061); a Retry's undo stopped at an earlier attempt says what it put back and offers no Undo of what is left (#4060);
 * an undo the server began and stopped part-way (`begun`: the roots changed by another process, an error) is followed as
 * made, saying what it put back and that History shows what is left; a refusal of a change no longer applied (undone
 * from History, or not finished: `not_applied`) offers the Undo no more, where a busy library's offers it again;
 * two presses are one undo; Ctrl+Z pressed while the copy's write is out waits for it and takes it back (#4063); an
 * answer that never came is said, and the folder read again; a folder opened between the copy and the undo does not
 * change which change it takes back; a folder the library does not hold is written to its files only and offers no
 * Undo, saying why. Afterwards the page reads its records again, never sets them by hand (#390), and stamps the other
 * pages (web/common/changed-elsewhere.js), reading what it shows once, through the follower of the History page's undo
 * (web/tagpup/follow.js): the window given the focus again afterwards reads nothing more (#4057). Lifted from apply-all-failure-undo.test.mjs (#391, #879) and
 * undo-from-reply.test.mjs (#390), deleted into it. Fictional names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, photoRecord, flush, click, openFolder, closeAllApps, pageExports, SAVE, saved, answer, answerDialogs, undoOffered } from "./harness.mjs";

afterEach(() => closeAllApps());

const FOLDER = "D:/Library/2020";
const OTHER = "D:/Library/2021";
const PHOTOS = [
  photoRecord({ filename: "a.jpg", tags: ["Trips/Coast"], people: [] }),
  photoRecord({ filename: "b.jpg", tags: [], people: [] }),
];
const OFFERED = ["Cross Country", "Harbourside"];
const SUGGESTIONS = {
  status: "completed",
  suggestions: Object.fromEntries(PHOTOS.map((p) => [p.path, { people: [], tags: OFFERED.map((tag) => ({ tag, score: 0.9 })) }])),
};

/** The undo route's answers, as tagpup.web.history_routes._answer makes them. */
const rehearsed = (change, n = 2) => ({ success: true, dry_run: true, change, attempted: n, changed: 0, refused: null,
  errors: [], differences: [], would_put_back: n, faces_left: 0, begun: false });
const undone = (change, n = 2) => ({ ...rehearsed(change, n), dry_run: false, changed: n, would_put_back: 0, begun: true });
const LATER = "Nothing was written: change 42 (add to all selected) wrote the same photos since; undo it first.";
const refused = (change, why = LATER) => ({ success: false, dry_run: true, change, attempted: 0, changed: 0, refused: why,
  errors: [], differences: [], would_put_back: 0, faces_left: 0, error: why, begun: false });
/** The server's error, as tagpup.web.responses.error makes it: a Conflict (409, responses.of) or an exception (500). */
const ROOTS = "The library's folders are being changed: try again when that is done.";
const failed = (status, error) => answer(status, { success: false, error });
/** An undo begun and stopped part-way, as file_changes.undo answers it: refused, `begun`, what it put back counted. */
const STOPPED = "The library's roots were changed by another process while this ran, so it stopped. Before it stopped at "
  + "least 1 file(s) were put back; the others are put back the next time the library is settled.";
const stopped = (change) => answer(400, { ...refused(change, STOPPED), dry_run: false, changed: 1, begun: true });

/**
 * The page on FOLDER, both photos selected, Apply All ready. `undo(id, apply)` answers each POST of the undo route (a
 * promise the test holds, or a rejection: no answer). Apply All's request waits for `ctx.applied(reply)`. A scan reads
 * `ctx.files`, what the files hold.
 */
async function page(t, { undo = (id) => undone(id), save = saved({}, { change: 7 }), me = null } = {}) {
  const files = {};
  const held = [];
  const server = new FakeServer();
  if (me) server.on("/api/me", me);   // a person signed in at the remote door (web/common/me.js); else this PC
  server
    .on("/api/tags", OFFERED)
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [])
    .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/folder/scan", () => PHOTOS.map((p) => ({ ...p, tags: [...(files[p.path] || p.tags)] })))
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on(SAVE, save)
    .on("/api/folder/auto-apply", () => new Promise((resolve) => held.push(resolve)))
    .on(/\/api\/history\/\d+\/undo/, (u, body) => undo(Number(u.match(/history\/(\d+)\/undo/)[1]), Boolean(body && body.apply)))
    .on("/api/folder/suggest-status", SUGGESTIONS);
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/photo_index/", server });
  answerDialogs(ctx, true);   // Apply All's question (dialog.js askYes), OK
  await openFolder(ctx, FOLDER);
  const $ = (id) => ctx.document.getElementById(id);
  ctx.files = files;
  ctx.selectAll = async () => {
    for (let i = 0; i < 50 && ctx.document.querySelectorAll(".thumbnail-checkbox").length < 2; i++) await flush(ctx.window, 2);
    for (const box of ctx.document.querySelectorAll(".thumbnail-checkbox")) if (!box.checked) click(ctx.window, box);
    for (let i = 0; i < 50 && $("btn-folder-auto-apply").disabled; i++) await new Promise((r) => ctx.window.setTimeout(r, 20));
  };
  ctx.applyAll = async (reply) => {
    await ctx.selectAll();
    $("btn-folder-auto-apply").click();
    await ctx.answerApply(reply);
  };
  ctx.answerApply = async (reply) => {
    await flush(ctx.window, 8);
    Object.assign(files, reply.written || {});
    held.shift()(reply);
    await flush(ctx.window, 10);
  };
  ctx.ctrlZ = async (times = 10) => {
    ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "z", ctrlKey: true, bubbles: true, cancelable: true }));
    await flush(ctx.window, times);
  };
  ctx.undoOffered = () => undoOffered(ctx);
  // Why Ctrl+Z cannot take the last write back, as it says when pressed (undo.js's record).
  ctx.noUndoWhy = () => (pageExports(ctx.window, "web/tagpup/state.js").state.lastUndoable || {}).why || "";
  ctx.status = () => $("status-text").textContent;
  // What the undo said: the status line, said again after the folder's read, and kept on its write queue entry.
  ctx.said = () => pageExports(ctx.window, "web/tagpup/state.js").state.writeQueue.entries.at(-1).label;
  ctx.posted = () => server.calls.filter((c) => /\/undo$/.test(c.url)).map((c) => [Number(c.url.match(/(\d+)\/undo/)[1]), c.body.apply]);
  ctx.scans = () => server.urls().filter((u) => u.includes("/api/folder/scan")).length;
  ctx.tagReads = () => server.urls().filter((u) => u.includes("/api/tags")).length;
  ctx.focus = async () => {
    ctx.window.dispatchEvent(new ctx.window.Event("focus"));
    await flush(ctx.window, 10);
  };
  ctx.stamped = () => /tagpup-changed-undone-photo_index=\d+/.test(ctx.document.cookie);
  ctx.records = () => pageExports(ctx.window, "web/tagpup/state.js").state.folderPhotos;
  return ctx;
}

const wroteBoth = (change, tags = ["Harbourside"]) => ({ success: true, change, file_only: 0, with_rows: 2,
  written: Object.fromEntries(PHOTOS.map((p) => [p.path, tags])) });

describe("Ctrl+Z after Apply All", () => {
  test("applies the change its reply named in one ask, reads the folder again and stamps the other pages (#390, #4062)", async (t) => {
    const ctx = await page(t);
    await ctx.applyAll(wroteBoth(41));
    assert.equal(ctx.undoOffered(), true);
    const scans = ctx.scans();
    // Another program put Places/Inland in each file since: the records are the files', read again, not the page's sum.
    for (const p of PHOTOS) ctx.files[p.path] = ["Places/Inland"];
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[41, true]], "the undo is not one ask to apply it: the server rehearses it first");
    assert.match(ctx.said(), /^Undone: auto-apply to 2 photo\(s\), 2 put back$/);
    assert.ok(ctx.scans() > scans, "the folder was not read again");
    assert.ok(ctx.stamped(), "the other pages were not told");
    for (const record of ctx.records()) assert.deepEqual(record.tags, ["Places/Inland"]);
    assert.equal(ctx.undoOffered(), false, "Undo is offered twice");
  });

  test("reads the folder and the tags again once: the window given the focus afterwards reads nothing more (#4057)", async (t) => {
    const ctx = await page(t);
    await ctx.applyAll(wroteBoth(41));
    const [scans, tagReads] = [ctx.scans(), ctx.tagReads()];
    await ctx.ctrlZ();
    assert.match(ctx.said(), /^Undone: auto-apply to 2 photo\(s\), 2 put back$/);
    assert.equal(ctx.scans(), scans + 1, "the undo read the folder other than once");
    assert.equal(ctx.tagReads(), tagReads + 1, "the undo read the tags other than once");
    await ctx.focus();
    assert.equal(ctx.scans(), scans + 1, "the focus after the undo read the folder again");
    assert.equal(ctx.tagReads(), tagReads + 1, "the focus after the undo read the tags again");
  });

  test("refused because a later change wrote the same photos: the journal says why, nothing is applied", async (t) => {
    const ctx = await page(t, { undo: (id) => refused(id) });
    await ctx.applyAll(wroteBoth(41));
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[41, true]]);
    assert.equal(ctx.status(), `Cannot undo auto-apply to 2 photo(s): ${LATER}`);
    assert.equal(ctx.stamped(), false, "a refusal was told to the other pages");
    assert.equal(ctx.undoOffered(), true, "the refused undo is offered no more");
  });

  test("a contributor at the remote door takes back their own Apply All, and a refusal says the journal's sentence", async (t) => {
    // Undo is a contributor's, of their own changes only (auth.NEEDS, tagpup.services.journal.why_not, NOT_YOURS).
    const CONTRIBUTOR = { success: true, this_pc: false, role: "contributor", can: ["view", "contribute"] };
    const ctx = await page(t, { me: CONTRIBUTOR });
    await ctx.applyAll(wroteBoth(41));
    assert.equal(ctx.undoOffered(), true, "Ctrl+Z is not offered to a contributor");
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[41, true]]);
    assert.match(ctx.said(), /^Undone: auto-apply to 2 photo\(s\), 2 put back$/);
    const NOT_YOURS = "only the admin or this PC can undo a change you did not make";
    const refusedTo = await page(t, { me: CONTRIBUTOR, undo: (id) => answer(400, refused(id, NOT_YOURS)) });
    await refusedTo.applyAll(wroteBoth(43));
    await refusedTo.ctrlZ();
    assert.equal(refusedTo.status(), `Cannot undo auto-apply to 2 photo(s): ${NOT_YOURS}`);
  });

  test("refused because it is undone already: says History holds it, and offers the Undo no more", async (t) => {
    const ctx = await page(t, { undo: (id) => answer(400, { ...refused(id, `change ${id} is undone`), not_applied: true }) });
    await ctx.applyAll(wroteBoth(41));
    await ctx.ctrlZ();
    assert.equal(ctx.status(), "Cannot undo auto-apply to 2 photo(s): change 41 is undone. History holds it.");
    assert.equal(ctx.stamped(), false, "a refusal was told to the other pages");
    assert.equal(ctx.undoOffered(), false, "an Undo is offered that every press refuses");
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[41, true]], "the refused undo was asked again");
    assert.equal(ctx.status(), "Nothing to undo");
  });

  for (const [status, error] of [[409, ROOTS], [500, "disk I/O error"]]) {
    test(`answered ${status}: not undone, said so, and the Undo offered again (#4061)`, async (t) => {
      // The first ask to apply it is answered with the error; the next is applied.
      let applies = 0;
      const ctx = await page(t, { undo: (id, apply) => (apply && !applies++ ? failed(status, error) : undone(id)) });
      await ctx.applyAll(wroteBoth(41));
      await ctx.ctrlZ();
      assert.equal(ctx.status(), `Cannot undo auto-apply to 2 photo(s): ${error}`);
      assert.equal(ctx.stamped(), false, "an undo not made was told to the other pages");
      assert.equal(ctx.undoOffered(), true, "the Undo of a change still applied is gone");
      await ctx.ctrlZ();
      assert.deepEqual(ctx.posted(), [[41, true], [41, true]], "the next Ctrl+Z did not ask again");
      assert.match(ctx.said(), /^Undone: auto-apply to 2 photo\(s\), 2 put back$/);
    });
  }

  test("begun and stopped part-way: followed as made, saying what it put back, and no Undo left", async (t) => {
    const ctx = await page(t, { undo: (id) => stopped(id) });
    await ctx.applyAll(wroteBoth(41));
    const scans = ctx.scans();
    await ctx.ctrlZ();
    assert.equal(ctx.said(), `Undone: auto-apply to 2 photo(s), 1 put back; then it stopped: ${STOPPED.replace(/\.$/, "")}. `
      + "History shows what is left.");
    assert.ok(ctx.scans() > scans, "the folder was not read again");
    assert.ok(ctx.stamped(), "what was put back was not told to the other pages");
    assert.equal(ctx.undoOffered(), false, "an Undo is offered of a change being undone");
  });

  test("applied with a file changed elsewhere since: the others put back, that one named, and no Undo left", async (t) => {
    const why = "not undone: no longer holds what the change left";
    const ctx = await page(t, { undo: (change) => ({ ...undone(change, 1), success: false, attempted: 2,
      errors: [{ what: "b.jpg", why }], error: why }) });
    await ctx.applyAll(wroteBoth(41));
    await ctx.ctrlZ();
    assert.equal(ctx.said(), `Undone: auto-apply to 2 photo(s), 1 put back; not undone: b.jpg: ${why}`);
    assert.ok(ctx.stamped());
    assert.equal(ctx.undoOffered(), false, "the change is undone, its Undo still offered");
  });

  test("pressed twice fast is one undo", async (t) => {
    let release;
    const ctx = await page(t, { undo: (id) => new Promise((resolve) => { release = () => resolve(undone(id)); }) });
    await ctx.applyAll(wroteBoth(41));
    await ctx.ctrlZ(2);
    await ctx.ctrlZ(2);
    await ctx.ctrlZ(2);
    release();
    await flush(ctx.window, 12);
    assert.deepEqual(ctx.posted(), [[41, true]]);
  });

  test("whose answer never came says it could not tell, reads the folder again and stamps", async (t) => {
    const ctx = await page(t, { undo: () => Promise.reject(new TypeError("Failed to fetch")) });
    ctx.window.console.error = () => {};
    await ctx.applyAll(wroteBoth(41));
    const scans = ctx.scans();
    await ctx.ctrlZ();
    assert.match(ctx.said(), /^Could not tell whether auto-apply to 2 photo\(s\) was undone: History shows/);
    assert.ok(ctx.scans() > scans, "the folder was not read again");
    assert.ok(ctx.stamped());
  });

  test("of a folder the library does not hold offers no Undo, and says why", async (t) => {
    const ctx = await page(t);
    await ctx.applyAll({ ...wroteBoth(null), file_only: 2, with_rows: 0 });
    assert.equal(ctx.undoOffered(), false);
    assert.match(ctx.noUndoWhy(), /^No Undo: auto-apply to 2 photo\(s\) was written to the files only/);
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), []);
    assert.match(ctx.status(), /^No Undo: /);
  });
});

describe("an Apply All that fails part-way", () => {
  test("is what Ctrl+Z takes back, by the change its reply named (#391)", async (t) => {
    const ctx = await page(t);
    await ctx.applyAll(wroteBoth(41));
    await ctx.applyAll({ success: false, error: "The share went away.", change: 43, written: { [PHOTOS[0].path]: ["Cross Country"] } });
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[43, true]]);
  });

  test("that wrote nothing leaves the operation before it to Ctrl+Z", async (t) => {
    const ctx = await page(t);
    await ctx.applyAll(wroteBoth(41));
    await ctx.applyAll({ success: false, error: "The share went away.", change: null, written: {} });
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[41, true]]);
  });

  /** The page after an Apply All failed part-way (change 43) and its Retry wrote the rest (change 44). */
  async function retried(t, options) {
    const ctx = await page(t, options);
    await ctx.applyAll({ success: false, error: "The share went away.", change: 43, written: { [PHOTOS[0].path]: ["Cross Country"] } });
    const retry = ctx.document.querySelector(".write-queue-retry");
    assert.ok(retry, "no Retry offered");
    click(ctx.window, retry);
    await flush(ctx.window, 10);
    // The Retry's request waits like the first: answered as the server does, the first photo not written again.
    await ctx.answerApply({ success: true, change: 44, file_only: 0, with_rows: 1, written: { [PHOTOS[1].path]: ["Cross Country"] } });
    return ctx;
  }

  test("then retried: Ctrl+Z takes back both attempts, the Retry's first (#879)", async (t) => {
    const ctx = await retried(t);
    await ctx.ctrlZ(14);
    assert.deepEqual(ctx.posted(), [[44, true], [43, true]]);
  });

  test("then retried, the first attempt undone from History since: says what it put back, and offers no Undo of it (#4060)", async (t) => {
    const ctx = await retried(t, { undo: (id) => (id === 44 ? undone(id, 1) : refused(id, "change 43 is undone")) });
    await ctx.ctrlZ(14);
    assert.match(ctx.said(), /^Undone: auto-apply to \d photo\(s\), 1 put back; its earlier attempt was not undone: change 43 is undone\. History shows what is left\.$/);
    assert.deepEqual(ctx.posted(), [[44, true], [43, true]]);
    assert.ok(ctx.stamped(), "what was put back was not told to the other pages");
    assert.equal(ctx.undoOffered(), false, "an Undo is offered that every press refuses");
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[44, true], [43, true]], "the refused attempt was asked again");
  });
});

describe("Ctrl+Z after Ctrl+D", () => {
  test("with another folder opened between, still takes back the copy's change", async (t) => {
    const ctx = await page(t);
    const press = (key, mods = {}) => ctx.document.dispatchEvent(
      new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mods }));
    press("ArrowDown");
    press("ArrowDown");
    await flush(ctx.window, 6);
    press("d", { ctrlKey: true });
    await flush(ctx.window, 10);
    assert.equal(ctx.undoOffered(), true, "the copy is not undoable");
    await openFolder(ctx, OTHER);
    await ctx.ctrlZ();
    assert.deepEqual(ctx.posted(), [[7, true]]);
    assert.match(ctx.said(), /^Undone: carry 1 tag\(s\) from a\.jpg, 2 put back$/);
  });

  test("pressed at once, with nothing written before and the copy's write still out, waits for it and takes it back (#4063)", async (t) => {
    let release;
    const ctx = await page(t, { save: (url, body) => new Promise((resolve) => {
      release = () => resolve(saved({}, { change: 7 })(url, body));
    }) });
    const press = (key, mods = {}) => ctx.document.dispatchEvent(
      new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mods }));
    press("ArrowDown");
    press("ArrowDown");
    await flush(ctx.window, 6);
    assert.equal(ctx.undoOffered(), false, "something to undo before the copy");
    press("d", { ctrlKey: true });
    await flush(ctx.window, 4);
    assert.ok(release, "the copy's write was not sent");
    await ctx.ctrlZ(4);
    assert.notEqual(ctx.status(), "Nothing to undo", "Ctrl+Z did not wait for the copy's write");
    assert.deepEqual(ctx.posted(), [], "the undo was asked before the copy's write was answered");
    release();
    await flush(ctx.window, 14);
    assert.deepEqual(ctx.posted(), [[7, true]]);
    assert.match(ctx.said(), /^Undone: carry 1 tag\(s\) from a\.jpg, 2 put back$/);
  });

  test("of a photo of a folder the library does not hold offers no Undo", async (t) => {
    const ctx = await page(t, { save: saved({}, { change: null, file_only: 1, with_rows: 0 }) });
    const press = (key, mods = {}) => ctx.document.dispatchEvent(
      new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mods }));
    press("ArrowDown");
    press("ArrowDown");
    await flush(ctx.window, 6);
    press("d", { ctrlKey: true });
    await flush(ctx.window, 10);
    assert.equal(ctx.undoOffered(), false);
    assert.match(ctx.noUndoWhy(), /^No Undo: carry 1 tag\(s\) from a\.jpg was written to the files only/);
  });
});
