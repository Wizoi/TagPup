/**
 * Owner scenario (V49): the owner publishes a collection as an album (docs/plans/albums.md, cut 2;
 * web/tagpup/album-editor.js). Publish as album on a collection's tile makes the album the owner's draft and opens the
 * editor: the title is checked as it is typed, a cover is changed from the album's photos, the header style switched,
 * the preview follows; rapid clicks on Publish make one request at a time, and Publish sends only what was changed, then
 * opens the album. A viewer opening an editor's address sees the album as family do. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, answerDialogs } from "./harness.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const card = (id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, mtime: 1, media: "photo", title: `Photo ${id}`, name: `IMG_${id}.jpg` });
const DRAFT = {
  id: 1, title: "Harbour summer", description: "", header_style: "full", header_y: 50, slideshow: true, people_shown: true,
  download: true, cover: 10, header: 10, count: 3, live: false, mine: true, visibility: "family", published: false,
  shelves: [], cover_moved: false, header_moved: false, more_people: 0, people: [],
  days: [{ day: "2025-06-12", ids: [10, 11, 12] }],
};
const asked = (url, name) => new URL(url, "http://localhost").searchParams.get(name);

async function open(t, { hash = "#collections", opened = DRAFT } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["birch-lane"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/albums/one", opened)
    .on("/api/albums/edit", { id: 1, changed: 1, published: false })
    .on(/\/api\/albums(\?|$)/, { shelves: [{ id: 4, name: "Trips", albums: [] }], more: [], drafts: [] })
    .on(/\/api\/collections(\?|$)/, { shared: [], collections: [{ id: 1, name: "Harbour summer", count: 3, cover: null }] })
    .on("/api/library/cards", (url) => ({ cards: asked(url, "ids").split(",").map(Number).map(card) }));
  const before = (window) => window.localStorage.setItem("tagpup.library", "birch-lane");
  const ctx = await loadApp("tagpup", { t, url: `http://localhost:8090/birch-lane/${hash}`, server, before });
  await flush(ctx.window, 10);
  const editor = ctx.document.getElementById("album-editor");
  return Object.assign(ctx, { editor,
    button: (words, within = editor) => [...within.querySelectorAll("button")].find((b) => b.textContent.trim() === words),
    press: async (element) => { click(ctx.window, element); await flush(ctx.window, 10); } });
}

describe("Publishing an album", () => {
  test("Publish as album on a collection makes the draft and opens the editor, its preview following the edits", async (t) => {
    const ctx = await open(t);
    const tile = [...ctx.document.querySelectorAll("#collections-list .recent-card")].find((c) => /Harbour summer/.test(c.textContent));
    await ctx.press(ctx.button("Publish as album", tile));
    assert.deepEqual(ctx.server.lastBody("/api/albums/edit"), { id: 1 }, "the album is made as the owner's draft");
    assert.equal(ctx.window.location.hash, "#album=1&edit");
    assert.equal(ctx.editor.hidden, false);
    const title = ctx.editor.querySelector("input.album-field");
    title.value = "   ";
    title.dispatchEvent(new ctx.window.Event("input"));
    assert.match(ctx.editor.querySelector(".album-problem").textContent, /title/i, "an empty title is said as it is typed");
    assert.ok(ctx.button("Publish").disabled);
    title.value = "<b>Pier</b> days";
    title.dispatchEvent(new ctx.window.Event("input"));
    assert.equal(ctx.button("Publish").disabled, false);
    assert.equal(ctx.editor.querySelector(".album-preview .album-title").textContent, "<b>Pier</b> days", "a title with markup is text");
    await ctx.press(ctx.button("Fade"));
    assert.ok(ctx.editor.querySelector(".album-preview .album-header").classList.contains("album-fade"));
    const dialogs = answerDialogs(ctx, () => "use");
    ctx.server.on("/api/albums/publish", { id: 1, changed: 2, published: true });
    const change = ctx.button("Change");
    const opened = ctx.press(change);
    await flush(ctx.window, 10);
    const pick = ctx.document.querySelectorAll(".album-change .album-choice")[2];
    if (pick) click(ctx.window, pick);
    await opened;
    assert.equal(dialogs.asked[0].title, "Change cover");
    await ctx.press(ctx.button("Publish"));
    const sent = ctx.server.lastBody("/api/albums/publish");
    assert.equal(sent.title, "<b>Pier</b> days");
    assert.equal(sent.header_style, "fade");
    assert.ok(!("download" in sent), "only what was changed is sent");
    assert.equal(ctx.window.location.hash, "#album=1", "Publish opens the album");
  });

  test("rapid clicks on Publish make one request at a time", async (t) => {
    const ctx = await open(t, { hash: "#album=1&edit" });
    let release;
    const slow = new Promise((resolve) => { release = resolve; });
    ctx.server.on("/api/albums/publish", () => slow.then(() => ({ id: 1, changed: 1, published: true })));
    const publish = ctx.button("Publish");
    await ctx.press(publish);
    await ctx.press(publish);
    await ctx.press(ctx.button("Save draft"));
    const sends = () => ctx.server.urls().filter((u) => /\/api\/albums\/(publish|edit)/.test(u)).length;
    assert.equal(sends(), 1, "a second request went while the first was out");
    release();
    await flush(ctx.window, 10);
    assert.equal(ctx.window.location.hash, "#album=1");
  });

  test("a viewer opening an editor's address sees the album as family do", async (t) => {
    const ctx = await open(t, { hash: "#album=1&edit", opened: { ...DRAFT, mine: false, published: undefined, visibility: undefined } });
    assert.equal(ctx.window.location.hash, "#album=1");
    await flush(ctx.window, 10);
    assert.equal(ctx.document.getElementById("album-view").hidden, false);
    assert.equal(ctx.document.querySelector("#album-view .album-owner"), null);
  });
});
