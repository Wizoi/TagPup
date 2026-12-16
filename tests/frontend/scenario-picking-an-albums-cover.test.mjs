/**
 * Owner scenario (V50): Picked for you in the album editor (docs/plans/albums.md, cut 3; web/tagpup/album-editor.js).
 * The editor is drawn before the suggestions arrive (one ask answers both), a title typed meanwhile keeping its place;
 * a cover and header not chosen are filled with the server's top suggestion, said under each with its reason, and sent
 * with Publish; Change lists the album's photos best first, the top three marked Suggested with why, and By date in the
 * album's order; Pick again pressed fast is one ask at a time and fills both; a chosen cover is kept; suggestions that
 * cannot be read leave the editor as it was. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock } from "./harness.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const card = (id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, mtime: 1, media: "photo", title: `Photo ${id}`, name: `IMG_${id}.jpg` });
const DRAFT = {
  id: 1, title: "Harbor summer", description: "", header_style: "full", header_y: 50, slideshow: true, people_shown: true,
  download: true, cover: 10, header: 10, count: 4, live: false, mine: true, visibility: "family", published: false,
  shelves: [], cover_moved: false, header_moved: false, cover_chosen: false, header_chosen: false, more_people: 0,
  collection: "Harbor summer", saved: false, people: [], days: [{ day: "2025-06-12", ids: [10, 11, 12, 13] }],
};
const PICKS = {
  cover: [{ id: 12, reason: "sharp · bright · 3 faces" }, { id: 11, reason: "sharp" }, { id: 13, reason: "" }, { id: 10, reason: "dark" }],
  header: [{ id: 13, reason: "sharp · wide" }, { id: 10, reason: "" }, { id: 11, reason: "" }, { id: 12, reason: "" }],
};
const asked = (url, name) => new URL(url, "http://localhost").searchParams.get(name);

async function open(t, { opened = DRAFT, suggest = () => ({ ...PICKS, scored: 4, count: 4 }), status = 200 } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["birch-lane"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/albums/one", opened)
    .on("/api/albums/suggest", (url) => suggest(url), { status })
    .on("/api/albums/publish", { id: 1, changed: 3, published: true })
    .on(/\/api\/albums(\?|$)/, { shelves: [], more: [], drafts: [] })
    .on("/api/library/cards", (url) => ({ cards: asked(url, "ids").split(",").map(Number).map(card) }));
  const before = (window) => { window.localStorage.setItem("tagpup.library", "birch-lane"); window.localStorage.setItem("tagpup.albums", "shown"); };
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/birch-lane/#albums?album=1&edit", server, before });
  await flush(ctx.window, 10);
  const editor = ctx.document.getElementById("album-editor");
  return Object.assign(ctx, { editor,
    button: (words, within = editor) => [...within.querySelectorAll("button")].find((b) => b.textContent.trim() === words),
    press: async (element) => { click(ctx.window, element); await flush(ctx.window, 10); } });
}

const pickedLines = (editor) => [...editor.querySelectorAll("[data-picked]")].map((p) => [p.dataset.picked, p.textContent]);

describe("Picking an album's cover", () => {
  test("a cover and header not chosen are filled with the top suggestion, said with why, and sent with Publish", async (t) => {
    const ctx = await open(t);
    assert.deepEqual(pickedLines(ctx.editor), [["cover", "Picked for you: sharp · bright · 3 faces"], ["header", "Picked for you: sharp · wide"]]);
    await ctx.press(ctx.button("Publish"));
    const sent = ctx.server.lastBody("/api/albums/publish");
    assert.deepEqual([sent.cover, sent.header], [12, 13], "the picks are saved as the album's choice");
  });

  test("Change lists best first, the top three marked Suggested with why, and By date in the album's order", async (t) => {
    const ctx = await open(t);
    const shown = ctx.press(ctx.button("Change"));
    await flush(ctx.window, 10);
    assert.equal(ctx.document.querySelector(".album-change .modal-header h2").textContent, "Change cover");
    const choices = () => [...ctx.document.querySelectorAll(".album-change .album-choice")];
    assert.deepEqual(choices().map((c) => c.querySelector("img").getAttribute("src").match(/id=(\d+)/)[1]), ["12", "11", "13", "10"]);
    assert.deepEqual(choices().map((c) => Boolean(c.querySelector(".album-suggested"))), [true, true, true, false]);
    assert.equal(choices()[0].querySelector(".album-why").textContent, "sharp · bright · 3 faces");
    click(ctx.window, ctx.button("By date", ctx.document.querySelector(".album-change")));
    await flush(ctx.window, 5);
    assert.deepEqual(choices().map((c) => c.querySelector("img").getAttribute("src").match(/id=(\d+)/)[1]), ["10", "11", "12", "13"]);
    assert.equal(ctx.document.querySelectorAll(".album-change .album-suggested").length, 0);
    click(ctx.window, ctx.document.querySelector('.album-change .modal-footer button[data-choice="cancel"]'));
    await shown;
  });

  test("Pick again pressed fast asks one at a time and fills both again", async (t) => {
    const ctx = await open(t, { opened: { ...DRAFT, cover_chosen: true, header_chosen: true, cover: 10, header: 11 } });
    assert.deepEqual(pickedLines(ctx.editor), [], "a cover and header chosen are kept");
    const before = ctx.server.urls().filter((u) => /\/api\/albums\/suggest/.test(u)).length;
    const again = ctx.button("Pick again");
    click(ctx.window, again);
    click(ctx.window, again);
    click(ctx.window, again);
    await flush(ctx.window, 10);
    assert.equal(ctx.server.urls().filter((u) => /\/api\/albums\/suggest/.test(u)).length - before, 1, "one ask for both, however fast");
    assert.deepEqual(pickedLines(ctx.editor).map(([which]) => which), ["cover", "header"]);
  });

  test("the editor is drawn before the suggestions arrive, and a title typed meanwhile keeps its place", async (t) => {
    let answer;
    const held = new Promise((resolve) => { answer = resolve; });
    const ctx = await open(t, { suggest: () => held });
    assert.ok(ctx.button("Publish"), "drawn while the suggestions are still asked");
    assert.deepEqual(pickedLines(ctx.editor), []);
    assert.equal(ctx.server.urls().filter((u) => /\/api\/albums\/suggest/.test(u)).length, 1, "one ask for cover and header");
    const title = ctx.editor.querySelector("input.album-field");
    title.focus();
    title.value = "Harbor summer days";
    title.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    title.setSelectionRange(6, 6);
    answer({ ...PICKS, scored: 4, count: 4 });
    await flush(ctx.window, 10);
    assert.deepEqual(pickedLines(ctx.editor).map(([which]) => which), ["cover", "header"], "filled when they arrive");
    const typing = ctx.document.activeElement;
    assert.equal(typing, ctx.editor.querySelector("input.album-field"), "the title still being typed in");
    assert.deepEqual([typing.value, typing.selectionStart], ["Harbor summer days", 6]);
  });

  test("suggestions that cannot be read leave the editor as it was", async (t) => {
    const ctx = await open(t, { suggest: () => ({ success: false, error: "The library is busy" }), status: 503 });
    assert.deepEqual(pickedLines(ctx.editor), []);
    assert.ok(ctx.button("Publish"), "the editor is drawn");
    assert.equal(ctx.document.querySelector(".album-problem[role=status]")?.textContent || "", "", "nothing said");
  });
});
