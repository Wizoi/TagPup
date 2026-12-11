/**
 * Owner scenario (P14): editing the tags on their page (web/workbench/tags.js; docs/plans/workbench-cut-3-the-rail.md,
 * cut 3e). The tag tree is the workbench's Tags view, reached by the rail from every page, on either app's port; Name
 * faces from tags for the whole library is in its header, and pressed twice starts one job. An edit under way goes on
 * while another view is shown, and leaving the page asks while it does. TagPup and TagTuner, whose lists of tags and
 * people an edit changes, read them again when they are looked at again after an edit made on the Tags page, in another
 * tab or a window beside it, on either port (web/common/changed-elsewhere.js); an alt-tab back or a focus with no edit
 * made reads nothing, a browser keeping no cookies follows nothing, and TagTuner never
 * reads its photos for it: a name half typed into a face card stays. The tree's own edits: tag-editor-in-place.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { CookieJar } from "jsdom";
import { REPO_ROOT, APPS as PAGES, loadApp, FakeServer, flush, click, closeAllApps, answerDialogs } from "./harness.mjs";

afterEach(() => closeAllApps());

const LIBRARY = "birch-lane";
const TREE = [
  { id: 1, tag: "People", name: "People", parent_id: null, has_face: 1, hidden_from_autocomplete: 0, usage_count: 0 },
  { id: 2, tag: "People/Wren Halloway", name: "Wren Halloway", parent_id: 1, has_face: 1, hidden_from_autocomplete: 0, usage_count: 3 },
  { id: 3, tag: "Places", name: "Places", parent_id: null, has_face: 0, hidden_from_autocomplete: 0, usage_count: 0 },
];
const APPS = { this: "tuner", apps: { tagpup: `http://localhost:8090/${LIBRARY}/`, tuner: `http://localhost:8080/${LIBRARY}/` } };

function server() {
  return new FakeServer()
    .on("/api/apps", APPS)
    .on("/api/databases", { databases: [LIBRARY] })
    .on("/api/taxonomy/tree", () => JSON.parse(JSON.stringify(TREE)))
    .on("/api/tags", []).on("/api/people", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" });
}

async function tagsPage(t, srv = server(), { port = 8080, cookieJar } = {}) {
  const ctx = await loadApp("workbench", { t, server: srv, url: `http://localhost:${port}/${LIBRARY}/workbench/#tags`, cookieJar });
  await flush(ctx.window, 6);
  return ctx;
}

/** A rename of the tag `id` to `name` on the Tags page `ctx`, answered and settled. */
async function renameOnTheTagsPage(ctx, id, name) {
  ctx.server.on("/api/taxonomy/rename", { success: true });
  const answers = answerDialogs(ctx, name);
  click(ctx.window, ctx.document.querySelector(`#tag-editor li[data-id="${id}"] > .taxonomy-node-content [data-control="rename"]`));
  await flush(ctx.window, 8);
  answers.stop();
  assert.equal(ctx.server.calls.filter((c) => c.url.endsWith("/api/taxonomy/rename")).length, 1, "the rename was not sent");
}

const PHOTO = "D:\\Meet\\120.jpg";

/** TagTuner on this library with a photo of Folder Matches open, and its unnamed face's card open to be named. */
async function tunerWithAFaceOpen(t, cookieJar) {
  const srv = server()
    .on("/api/people", [{ id: 1, name: "Wren Halloway", tag: "People/Wren Halloway" }])
    .on("/api/people-with-counts", [{ name: "Wren Halloway", count: 3 }])
    .on("/api/photos", () => [{ path: PHOTO, filename: "120.jpg", unmatched_count: 1, matched_count: 0, mtime: 1,
      year: "2026", folder: "D:\\Meet" }])
    .on("/api/photo-details", { path: PHOTO, filename: "120.jpg", year: "2026", caption: "", tags: [], people: [],
      faces: [{ id: 41, box: [10, 10, 40, 40], name: null, excluded: false, max_similarity: 0.4 }] })
    .on("/api/face-matches", []);
  const ctx = await loadApp("tagtuner", {
    t, server: srv, cookieJar, url: `http://localhost:8080/${LIBRARY}/?mode=folder-match&photo=${encodeURIComponent(PHOTO)}`,
  });
  await flush(ctx.window, 8);
  click(ctx.window, ctx.document.querySelector("#faces-grid .face-card .face-card-header"));
  await flush(ctx.window, 4);
  const typed = ctx.document.querySelector("#faces-grid .face-card .custom-match-input");
  assert.ok(typed, "the face's card has no name field");
  typed.value = "Wren Hal";
  return { ctx, typed };
}

const asked = (ctx, route) => ctx.server.urls().filter((u) => u.split("?")[0].endsWith(route)).length;
const names = (document) => [...document.querySelectorAll("#tag-editor .taxonomy-node-name")].map((n) => n.textContent);

/** The tab hidden, then shown again: what a switch to the Tags page's tab and back does. */
async function hideAndShow(window) {
  for (const state of ["hidden", "visible"]) {
    Object.defineProperty(window.document, "visibilityState", { value: state, configurable: true });
    window.document.dispatchEvent(new window.Event("visibilitychange"));
  }
  await flush(window, 6);
}

/** The window given the focus, never hidden: what a click back into a window beside the Tags page's does. */
async function focusBeside(window) {
  Object.defineProperty(window.document, "visibilityState", { value: "visible", configurable: true });
  window.dispatchEvent(new window.FocusEvent("focus"));
  await flush(window, 6);
}

describe("Editing the tags on their page", () => {
  test("the editor is the Tags page's alone: no app page carries its markup or links its look", () => {
    for (const app of Object.values(PAGES)) {
      const html = fs.readFileSync(path.join(REPO_ROOT, app.dir, "index.html"), "utf8");
      assert.ok(!/taxonomy-modal|taxonomy-tree-container/.test(html), `${app.dir}/index.html carries the editor's markup`);
      assert.doesNotMatch(html, /href="common\/tag-editor\.css"/, `${app.dir}/index.html links a look nothing on it uses`);
    }
    const workbench = fs.readFileSync(path.join(REPO_ROOT, "web", "workbench", "index.html"), "utf8");
    assert.match(workbench, /href="common\/tag-editor\.css"/, "the Tags page does not link the editor's look");
  });

  test("the Tags view on TagTuner's port: the tree of this library, the rail's Tags current, nothing but the title in its header", async (t) => {
    const ctx = await tagsPage(t);
    const { document } = ctx;
    assert.equal(document.title, "TagPup - Tags");
    assert.deepEqual(names(document), ["People", "Wren Halloway", "Places"]);
    assert.ok(ctx.server.urls().includes(`/${LIBRARY}/api/taxonomy/tree`), "the tree was not read from this library");
    assert.deepEqual([...document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail), ["tags"]);
    assert.equal(document.querySelector('.rail [data-rail="tags"]').getAttribute("href"), `/${LIBRARY}/workbench/#tags`);
    assert.equal(document.querySelector(".view-header h2").textContent, "Tags");
    assert.equal(document.getElementById("btn-name-faces-library"), null, "Name faces from tags is back on the Tags page");
  });

  test("a rename under way goes on while another view is shown; leaving the page asks until it is written", async (t) => {
    let release;
    const srv = server().on("/api/taxonomy/rename", () => new Promise((r) => { release = r; }));
    const ctx = await tagsPage(t, srv);
    const { window, document } = ctx;
    answerDialogs(ctx, "Venues");
    const leaving = () => !window.dispatchEvent(new window.Event("beforeunload", { cancelable: true }));
    click(window, document.querySelector('#tag-editor li[data-id="3"] > .taxonomy-node-content [data-control="rename"]'));
    window.location.hash = "#elsewhere";
    await flush(window, 4);
    assert.equal(document.getElementById("tag-editor"), null, "the Tags view is still shown");
    assert.equal(leaving(), true, "leaving the page (another library, the rail) did not ask with a rename under way");
    TREE[2].name = "Venues"; TREE[2].tag = "Venues";
    try {
      release({ success: true });
      await flush(window, 6);
      window.location.hash = "#tags";
      await flush(window, 6);
      assert.deepEqual(names(document), ["People", "Wren Halloway", "Venues"]);
      assert.equal(leaving(), false);
      assert.equal(ctx.server.calls.filter((c) => c.url.endsWith("/api/taxonomy/rename")).length, 1);
    } finally {
      TREE[2].name = "Places"; TREE[2].tag = "Places";
    }
  });
});

describe("The pages that show tags learn of an edit made on the Tags page when they are shown again", () => {
  const LISTS = ["/api/taxonomy/tree", "/api/tags", "/api/people"];

  test("TagPup: an alt-tab back reads nothing; after a rename on the Tags page of TagTuner's port, its tree, tags and people", async (t) => {
    const cookieJar = new CookieJar();
    const ctx = await loadApp("tagpup", { t, server: server(), cookieJar, url: `http://localhost:8090/${LIBRARY}/` });
    await flush(ctx.window, 6);
    const count = () => LISTS.map((route) => asked(ctx, route));
    const atStart = count();
    await hideAndShow(ctx.window);
    assert.deepEqual(count(), atStart, "shown again with no tag edit made, the page read its lists again");
    const tags = await tagsPage(t, server(), { port: 8080, cookieJar });
    await renameOnTheTagsPage(tags, 3, "Venues");
    await hideAndShow(ctx.window);
    const followed = count();
    assert.deepEqual(followed.map((n, i) => n > atStart[i]), [true, true, true], `read at start ${atStart}, after ${followed}`);
    await hideAndShow(ctx.window);
    assert.deepEqual(count(), followed, "an edit already followed was followed again");
  });

  test("TagTuner: a name half typed into a face card stays through an alt-tab, and through one after a rename", async (t) => {
    const cookieJar = new CookieJar();
    const { ctx, typed } = await tunerWithAFaceOpen(t, cookieJar);
    const photos = asked(ctx, "/api/photos");
    const details = asked(ctx, "/api/photo-details");
    const people = asked(ctx, "/api/people");
    await hideAndShow(ctx.window);
    assert.ok(typed.isConnected, "the face's card was drawn again");
    assert.equal(typed.value, "Wren Hal");
    assert.equal(asked(ctx, "/api/people"), people, "shown again with no tag edit made, the people were read again");

    const tags = await tagsPage(t, server(), { port: 8090, cookieJar });
    await renameOnTheTagsPage(tags, 2, "Wren Holloway");
    await hideAndShow(ctx.window);
    assert.equal(asked(ctx, "/api/people"), people + 2, "the people (all, and those offered) were not read again");
    assert.ok(typed.isConnected, "the face's card was drawn again");
    assert.equal(typed.value, "Wren Hal");
    assert.equal(asked(ctx, "/api/photos"), photos, "the photos listed were read again");
    assert.equal(asked(ctx, "/api/photo-details"), details, "the open photo was read again");
  });

  test("side by side: TagPup, never hidden, reads its lists when its window is given the focus after a rename; a focus with none reads nothing", async (t) => {
    const cookieJar = new CookieJar();
    const ctx = await loadApp("tagpup", { t, server: server(), cookieJar, url: `http://localhost:8090/${LIBRARY}/` });
    await flush(ctx.window, 6);
    const count = () => LISTS.map((route) => asked(ctx, route));
    const atStart = count();
    await focusBeside(ctx.window);
    assert.deepEqual(count(), atStart, "given the focus with no tag edit made, the page read its lists again");
    const tags = await tagsPage(t, server(), { port: 8080, cookieJar });
    await renameOnTheTagsPage(tags, 3, "Venues");
    await focusBeside(ctx.window);
    const followed = count();
    assert.deepEqual(followed.map((n, i) => n > atStart[i]), [true, true, true], `read at start ${atStart}, after ${followed}`);
    await focusBeside(ctx.window);
    await hideAndShow(ctx.window);
    assert.deepEqual(count(), followed, "an edit already followed was followed again");
  });

  test("TagPup switched back to while the rename's reply is held reads its lists once the reply comes, with no further focus (#4037)", async (t) => {
    const cookieJar = new CookieJar();
    const ctx = await loadApp("tagpup", { t, server: server(), cookieJar, url: `http://localhost:8090/${LIBRARY}/` });
    await flush(ctx.window, 6);
    const count = () => LISTS.map((route) => asked(ctx, route));
    const atStart = count();
    let release;
    const srv = server().on("/api/taxonomy/rename", () => new Promise((r) => { release = r; }));
    const tags = await tagsPage(t, srv, { port: 8080, cookieJar });
    answerDialogs(tags, "Venues");
    click(tags.window, tags.document.querySelector('#tag-editor li[data-id="3"] > .taxonomy-node-content [data-control="rename"]'));
    await flush(tags.window, 6);
    await focusBeside(ctx.window);
    assert.deepEqual(count(), atStart, "read before the change was written");
    release({ success: true });
    await flush(tags.window, 6);
    await new Promise((r) => setTimeout(r, 800));
    await flush(ctx.window, 6);
    const followed = count();
    assert.deepEqual(followed.map((n, i) => n > atStart[i]), [true, true, true], `read at start ${atStart}, after ${followed}`);
    await new Promise((r) => setTimeout(r, 800));
    assert.deepEqual(count(), followed, "the change was followed twice");
  });

  test("a browser that keeps no cookies: the rename is made, and TagPup shown again reads nothing", async (t) => {
    const cookieJar = new CookieJar();
    const ctx = await loadApp("tagpup", { t, server: server(), cookieJar, url: `http://localhost:8090/${LIBRARY}/` });
    await flush(ctx.window, 6);
    const count = () => LISTS.map((route) => asked(ctx, route));
    const atStart = count();
    const tags = await tagsPage(t, server(), { port: 8080, cookieJar });
    // What a browser blocking the site's cookies does: document.cookie reads empty and a write is dropped, nothing thrown.
    Object.defineProperty(tags.window.document, "cookie", { get: () => "", set: () => {}, configurable: true });
    await renameOnTheTagsPage(tags, 3, "Venues");
    assert.deepEqual(tags.consoleErrors, [], "the Tags page failed without its cookie");
    await hideAndShow(ctx.window);
    await focusBeside(ctx.window);
    assert.deepEqual(count(), atStart, "a change no cookie told was followed");
  });

  test("two tabs of the Tags page: an edit in either is followed", async (t) => {
    const cookieJar = new CookieJar();
    const ctx = await loadApp("tagpup", { t, server: server(), cookieJar, url: `http://localhost:8090/${LIBRARY}/` });
    await flush(ctx.window, 6);
    const first = await tagsPage(t, server(), { port: 8090, cookieJar });
    const second = await tagsPage(t, server(), { port: 8080, cookieJar });
    const before = asked(ctx, "/api/taxonomy/tree");
    await renameOnTheTagsPage(first, 3, "Venues");
    await hideAndShow(ctx.window);
    await renameOnTheTagsPage(second, 2, "Wren Holloway");
    await hideAndShow(ctx.window);
    assert.equal(asked(ctx, "/api/taxonomy/tree"), before + 2, "an edit in one of the two tabs was not followed");
  });
});
