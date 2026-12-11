/**
 * Owner scenario: a folder the library holds, opened as a view from the Folders tab, is suggested for there, as a folder from
 * the disk is (docs/plans/workbench-cut-2-every-verb.md, cut 2c). A keyword, person or
 * date view does not offer it, and says why (Decided 1). Suggest's run is its folder's: the owner moves on to another view and
 * back while it runs, presses Suggest twice, opens a held folder with a new subfolder (Suggest only looks there, and the head
 * says so: Decided 7). The library is ridge-track, one of the libraries
 * holding a folder another also holds: every request carries the library the page is on. Fictional names only.
 */
import { test, describe, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { advance, loadApp, FakeServer, photoRecord, flush, click, pageExports, testClock, answerDialogs } from "./harness.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const FOLDER = "D:\\Pictures\\Regatta";
const POLL_MS = 1600;
const recordOf = (id) => photoRecord({ id, filename: `IMG_${id}.jpg`, path: `${FOLDER}\\IMG_${id}.jpg`, tags: [] });
const IDLE = { status: "idle" };
const RUNNING = { status: "running", completed: 1, total: 3 };
const DONE = {
  status: "completed", completed: 3, total: 3,
  suggestions: { [`${FOLDER}\\IMG_1.jpg`]: { tags: [{ tag: "Harbour", score: 0.9 }], people: [] } },
};
const HELD = { folder: FOLDER, photos: 3, photos_held: 3, photos_not_held: 0, folders_not_held: 0, first_not_held: null,
  ignored: false, mark: "held", suggest_looks: false };

/** The page on ridge-track at `search`; `status(url)` answers Suggest's polls. */
async function load(t, { search = `?view=folder&value=${encodeURIComponent(FOLDER)}`, status = () => IDLE, membership = HELD } = {}) {
  const server = new FakeServer()
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", [{ id: 1, tag: "Harbour", name: "Harbour", parent_id: null, has_face: 0 }])
    .on("/api/databases", { databases: ["ridge-track", "photo_index"], selected: "ridge-track" })
    .on("/api/folder/index-status", { status: "completed", percent: 100 })
    .on("/api/folder/membership", membership)
    .on("/api/photo-faces", { faces: [], total: 0, unmatched: 0 })
    .on("/api/library/ids", { source: {}, total: 3, ids: [1, 2, 3], videos: [], complete: true })
    .on("/api/library/cards", (url) => ({ cards: decodeURIComponent((url.match(/ids=([^&]+)/) || [])[1] || "")
      .split(",").map(Number).map((id) => ({ id, name: `IMG_${id}.jpg`, path: `${FOLDER}\\IMG_${id}.jpg` })) }))
    .on("/api/library/photo", (url) => ({ photo: recordOf(Number((url.match(/id=(\d+)/) || [])[1])) }))
    .on("/api/folder/suggest-status", (url) => status(url))
    .on("/api/folder/suggest-start", { success: true, status: "running", in_memory: false })
    .on("/api/folder/suggest-cancel", { success: true, cancelled: true });
  const ctx = await loadApp("tagpup", { t, url: `http://localhost:8090/ridge-track/${search}`, server });
  ctx.state = pageExports(ctx.window, "web/tagpup/state.js").state;
  await settle(ctx);
  return ctx;
}

const settle = async (ctx, ms = 200) => { await advance(ctx.window, ms); await flush(ctx.window, 8); };
const el = (ctx, id) => ctx.document.getElementById(id);
const calls = (ctx, part) => ctx.server.calls.filter((c) => c.url.includes(part));
const openView = async (ctx, spec) => {
  pageExports(ctx.window, "web/tagpup/library-view.js").openLibraryView(spec);
  await settle(ctx);
};
const folderView = { kind: "folder", value: FOLDER, recursive: false };

describe("Suggest in a held folder's view", () => {
  test("starts on the view's folder once however fast it is pressed; its progress is in the head, its suggestions on the open photo", async (t) => {
    const replies = [IDLE, RUNNING, DONE];
    const ctx = await load(t, { status: () => (replies.length > 1 ? replies.shift() : replies[0]) });
    const button = el(ctx, "btn-suggest-tags");
    assert.ok(!button.classList.contains("hidden") && !button.disabled, "a folder's view offers Suggest");
    click(ctx.window, button);
    click(ctx.window, button);    // a second press before the first is answered
    await settle(ctx);
    assert.equal(calls(ctx, "/api/folder/suggest-start").length, 1, "two runs were asked for");
    assert.deepEqual(ctx.server.lastBody("/api/folder/suggest-start"), { folder_path: FOLDER });
    assert.ok(calls(ctx, "/api/folder/suggest-start")[0].url.startsWith("/ridge-track/"), "asked of another library");
    assert.ok(!el(ctx, "suggest-progress-container").classList.contains("hidden"), "the run's progress shows");
    assert.ok(!el(ctx, "suggest-progress-container").closest("#folder-view-content"), "over the panel, not hidden by a photo open");
    assert.equal(button.disabled, true, "Suggest can be pressed again while its run goes");

    pageExports(ctx.window, "web/tagpup/photo.js").openLibraryPhoto(1);
    await settle(ctx, POLL_MS);
    const chips = [...ctx.document.querySelectorAll("#suggested-tags-container .suggestion-chip")].map((c) => c.textContent);
    assert.deepEqual(chips, ["Harbour · 90%"], "the view's photo shows its folder's suggestions");
    // Auto-Apply sends a folder's paths: in a view it is off and says why, never on and doing nothing.
    const autoApply = el(ctx, "btn-folder-auto-apply");
    assert.equal(autoApply.disabled, true, "Auto-Apply is on in a view, where its click does nothing");
    assert.match(autoApply.title, /folder opened from the disk/);
  });

  test("moving to a keyword view while it runs shows nothing of it there and stops nothing; back in the folder's view it shows again", async (t) => {
    let release;
    const late = new Promise((resolve) => { release = resolve; });
    let asked = 0;
    const ctx = await load(t, { status: () => { asked += 1; return asked === 1 ? RUNNING : asked === 2 ? late : RUNNING; } });
    assert.ok(!el(ctx, "suggest-progress-container").classList.contains("hidden"));
    await advance(ctx.window, POLL_MS);   // the folder's next poll is out
    await openView(ctx, { kind: "keyword", value: "Harbour" });
    release(DONE);
    await flush(ctx.window, 8);
    assert.ok(el(ctx, "suggest-progress-container").classList.contains("hidden"), "the folder's run shows in a keyword view");
    assert.equal(Object.keys(ctx.state.folderSuggestions).length, 0, "its suggestions are held for the keyword's photos");
    assert.equal(calls(ctx, "/api/folder/suggest-cancel").length, 0, "the run was stopped");
    const polled = calls(ctx, "/api/folder/suggest-status").length;
    await settle(ctx, POLL_MS);
    assert.equal(calls(ctx, "/api/folder/suggest-status").length, polled, "the keyword view polls the folder's run");

    await openView(ctx, folderView);
    assert.ok(!el(ctx, "suggest-progress-container").classList.contains("hidden"), "back in the folder's view, its run shows");
  });

  for (const onto of ["nothing", "a folder whose scan is slow", "a folder whose scan fails"]) {
    test(`the view closed onto ${onto} while its run goes: no progress and no Cancel left of it`, async (t) => {
      const ctx = await load(t, { status: () => RUNNING });
      assert.ok(!el(ctx, "suggest-progress-container").classList.contains("hidden"));
      if (onto.includes("slow")) ctx.server.first("/api/folder/scan", () => new Promise(() => {}));
      if (onto.includes("fails")) ctx.server.first("/api/folder/scan", { error: "The share did not answer" }, { status: 503 });
      pageExports(ctx.window, "web/tagpup/library-view.js").closeLibraryView(onto === "nothing" ? {} : { folder: "D:\\Pictures\\Other" });
      await settle(ctx);
      assert.ok(el(ctx, "suggest-progress-container").classList.contains("hidden"), "the view's run still shows");
      assert.equal(ctx.state.suggestRun, null);
    });
  }

  test("Suggest asked, then a keyword view opened before its answer: the status line is not left saying Suggesting", async (t) => {
    let release;
    const ctx = await load(t);
    ctx.server.first("/api/folder/suggest-start", () => new Promise((resolve) => { release = resolve; }));
    click(ctx.window, el(ctx, "btn-suggest-tags"));
    await settle(ctx);
    await openView(ctx, { kind: "keyword", value: "Harbour" });
    release({ success: true, status: "running", in_memory: false });
    await settle(ctx);
    assert.notEqual(el(ctx, "status-text").textContent, "Suggesting...");
  });

  test("Suggest asked, then another folder opened whose scan fails before the answer: the scan's sentence stays, not Ready (#4179)", async (t) => {
    let release;
    const ctx = await load(t);
    ctx.server.first("/api/folder/suggest-start", () => new Promise((resolve) => { release = resolve; }));
    click(ctx.window, el(ctx, "btn-suggest-tags"));
    await settle(ctx);
    ctx.server.first("/api/folder/scan", { error: "The share did not answer" }, { status: 503 });
    pageExports(ctx.window, "web/tagpup/library-view.js").closeLibraryView({ folder: "D:\\Pictures\\Other" });
    await settle(ctx);
    const said = el(ctx, "status-text").textContent;
    assert.notEqual(said, "Suggesting...", "the failed scan said nothing");
    release({ success: true, status: "running", in_memory: false });
    await settle(ctx);
    assert.equal(el(ctx, "status-text").textContent, said, "the start's late answer overwrote the newer sentence");
  });

  test("Suggest in the view's folder, another folder opened and Suggest pressed there before the first answers: it still says Suggesting", async (t) => {
    const releases = [];
    const ctx = await load(t);
    ctx.server.first("/api/folder/suggest-start", () => new Promise((resolve) => releases.push(resolve)));
    click(ctx.window, el(ctx, "btn-suggest-tags"));
    await settle(ctx);
    const OTHER = "D:\\Pictures\\Other";
    ctx.server.first("/api/folder/scan", [photoRecord({ filename: "c.jpg", path: `${OTHER}\\c.jpg` })]);
    pageExports(ctx.window, "web/tagpup/library-view.js").closeLibraryView({ folder: OTHER });
    await settle(ctx);
    click(ctx.window, el(ctx, "btn-suggest-tags"));
    await settle(ctx);
    assert.equal(releases.length, 2, "Suggest was not pressed in the second folder");
    releases[0]({ success: true, status: "running", in_memory: false });
    await settle(ctx);
    assert.equal(el(ctx, "status-text").textContent, "Suggesting...", "the first folder's late answer said Ready over the second's run");
  });

  test("Suggest refused in the folder open: the page's own dialog says why, and the run is not left held", async (t) => {
    const ctx = await load(t);
    const dialogs = answerDialogs(ctx, () => true);
    ctx.server.first("/api/folder/suggest-start", { error: "The graphics card is busy" }, { status: 503 });
    click(ctx.window, el(ctx, "btn-suggest-tags"));
    await settle(ctx);
    const said = dialogs.asked.filter((q) => q.kind === "say");
    assert.equal(said.length, 1);
    assert.match(said[0].text, /^Error starting suggestions: /);
    assert.equal(ctx.state.suggestRun, null, "the run was not cleared");
    assert.equal(el(ctx, "btn-suggest-tags").disabled, false, "Suggest cannot be pressed again");
    dialogs.stop();
  });

  test("Suggest refused after the owner opened another folder: nothing is said there (the sentence was for the folder left)", async (t) => {
    let refuse;
    const ctx = await load(t);
    const dialogs = answerDialogs(ctx, () => true);
    ctx.server.first("/api/folder/suggest-start", () => new Promise((_, reject) => { refuse = reject; }));
    click(ctx.window, el(ctx, "btn-suggest-tags"));
    await settle(ctx);
    await openView(ctx, { kind: "keyword", value: "Harbour" });
    refuse(new Error("The graphics card is busy"));
    await settle(ctx);
    assert.deepEqual(dialogs.asked.filter((q) => q.kind === "say"), []);
    dialogs.stop();
  });

  test("a held folder with a new subfolder: the head says Suggest only looks there", async (t) => {
    const ctx = await load(t, { membership: { ...HELD, photos: 5, photos_not_held: 2, folders_not_held: 1,
      first_not_held: `${FOLDER}\\New`, mark: "new_files", suggest_looks: true } });
    assert.match(el(ctx, "library-strip-status").textContent, /Suggest analyses the photos without adding them/);
  });
});

describe("a keyword, person or date view", () => {
  for (const search of ["?view=keyword&value=Harbour", "?view=person&value=Wren%20Halloway", "?view=year&value=2020"]) {
    test(`does not offer Suggest, and says why: ${search}`, async (t) => {
      const ctx = await load(t, { search });
      for (const id of ["btn-suggest-tags"]) {
        const button = el(ctx, id);
        assert.ok(!button.classList.contains("hidden") && button.disabled, `${id} is offered`);
        assert.match(button.title, /folder/, `${id} does not say why`);
      }
      assert.equal(calls(ctx, "/api/folder/suggest-status").length, 0, "a run of no folder was asked after");
    });
  }
});
