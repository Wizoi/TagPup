/**
 * Owner scenario (V49): the owner publishes a collection as an album (docs/plans/albums.md, cut 2;
 * web/tagpup/album-editor.js). Publish as album on a collection's tile opens the editor writing nothing, its fields in
 * the mockup's order, the preview showing People: the title is checked as it is typed, a cover is changed from the album's photos, the header style switched,
 * the preview follows; rapid clicks on Publish make one request at a time, and Publish sends only what was changed, then
 * opens the album. A viewer opening an editor's address sees the album as family do. Who can see it: Passcode shows a
 * passcode field checked as typed and sends it with Publish; a published Unlisted album shows its link with Copy, and
 * back to Family it is gone after the save. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, answerDialogs } from "./harness.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const card = (id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, mtime: 1, media: "photo", title: `Photo ${id}`, name: `IMG_${id}.jpg` });
const DRAFT = {
  id: 1, title: "Harbor summer", description: "", header_style: "full", header_y: 50, slideshow: true, people_shown: true,
  download: true, cover: 10, header: 10, count: 3, live: false, mine: true, visibility: "family", published: false,
  shelves: [], cover_moved: false, header_moved: false, more_people: 0, collection: "Harbor summer", saved: false,
  people: [{ name: "Tern Holloway", count: 2, person: "People/Tern Holloway", person_id: 5 }],
  days: [{ day: "2025-06-12", ids: [10, 11, 12] }],
};
const asked = (url, name) => new URL(url, "http://localhost").searchParams.get(name);

async function open(t, { hash = "#collections", opened = DRAFT, edit = () => ({ id: 1, changed: 1, published: false }), albums = true } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["birch-lane"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/albums/one", opened)
    .on("/api/albums/edit", () => edit())
    .on(/\/api\/albums(\?|$)/, { shelves: [{ id: 4, name: "Trips", albums: [] }], more: [], drafts: [] })
    .on(/\/api\/collections(\?|$)/, { shared: [], collections: [{ id: 1, name: "Harbor summer", count: 3, cover: null }] })
    .on("/api/library/cards", (url) => ({ cards: asked(url, "ids").split(",").map(Number).map(card) }));
  const before = (window) => { window.localStorage.setItem("tagpup.library", "birch-lane"); if (albums) window.localStorage.setItem("tagpup.albums", "shown"); };
  const ctx = await loadApp("tagpup", { t, url: `http://localhost:8090/birch-lane/${hash}`, server, before });
  await flush(ctx.window, 10);
  const editor = ctx.document.getElementById("album-editor");
  return Object.assign(ctx, { editor,
    button: (words, within = editor) => [...within.querySelectorAll("button")].find((b) => b.textContent.trim() === words),
    press: async (element) => { click(ctx.window, element); await flush(ctx.window, 10); } });
}

describe("Publishing an album", () => {
  test("a collection offers no Publish as album in a browser that has not turned Albums on", async (t) => {
    const ctx = await open(t, { albums: false });
    const tile = [...ctx.document.querySelectorAll("#collections-list .recent-card")].find((c) => /Harbor summer/.test(c.textContent));
    assert.ok(ctx.button("Share", tile), "the tile's own chips are drawn");
    assert.equal(ctx.button("Publish as album", tile), undefined);
  });

  test("Publish as album on a collection opens the editor writing nothing, its preview following the edits", async (t) => {
    const ctx = await open(t);
    const tile = [...ctx.document.querySelectorAll("#collections-list .recent-card")].find((c) => /Harbor summer/.test(c.textContent));
    await ctx.press(ctx.button("Publish as album", tile));
    assert.equal(ctx.server.urls().filter((u) => /\/api\/albums\/(edit|publish)/.test(u)).length, 0, "nothing written until saved");
    assert.equal(ctx.window.location.hash, "#albums?album=1&edit");
    assert.equal(ctx.document.querySelector('.rail [data-rail="albums"]').getAttribute("aria-current"), "page", "Albums is current in the editor");
    assert.deepEqual([...ctx.editor.querySelectorAll(".album-form-part > h2")].map((h) => h.firstChild.textContent),
      ["From", "Title", "Cover", "Header", "Header style", "Description", "Shelves", "Who can see it", "Show on the album"], "the mockup's order");
    assert.deepEqual([...ctx.editor.querySelectorAll(".album-seen input")].map((r) => [r.value, r.checked, r.disabled]),
      [["family", true, false], ["unlisted", false, false], ["passcode", false, false]]);
    assert.equal(ctx.editor.querySelector(".album-preview .album-person-name").textContent, "Tern Holloway", "the preview shows People");
    const header = ctx.editor.querySelector(".album-preview .album-header");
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
    assert.equal(ctx.editor.querySelector(".album-preview .album-header"), header, "a keystroke changed the words, not the whole preview");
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
    assert.equal(ctx.window.location.hash, "#albums?album=1", "Publish opens the album");
  });

  test("Passcode asks a passcode checked as typed and sends it with Publish", async (t) => {
    const ctx = await open(t, { hash: "#albums?album=1&edit" });
    assert.equal(ctx.editor.querySelector(".album-passcode"), null, "no field for a family album");
    const passcode = ctx.editor.querySelector('.album-seen input[value="passcode"]');
    passcode.checked = true;
    passcode.dispatchEvent(new ctx.window.Event("change"));
    await flush(ctx.window, 5);
    const field = ctx.editor.querySelector(".album-passcode");
    assert.ok(field, "Passcode shows its field");
    field.value = "tide";
    field.dispatchEvent(new ctx.window.Event("input"));
    assert.match(ctx.editor.querySelector(".album-passcode + .album-problem").textContent, /6 to 64/);
    assert.ok(ctx.button("Publish").disabled, "a short passcode holds Publish");
    field.value = "harbor-lights";
    field.dispatchEvent(new ctx.window.Event("input"));
    assert.equal(ctx.button("Publish").disabled, false);
    ctx.server.on("/api/albums/publish", { id: 1, changed: 2, published: true });
    await ctx.press(ctx.button("Publish"));
    const sent = ctx.server.lastBody("/api/albums/publish");
    assert.deepEqual([sent.visibility, sent.passcode], ["passcode", "harbor-lights"]);
  });

  test("a link showing fewer photos than the album says how many, and why", async (t) => {
    const link = { id: 9, path: "/s/QQQ", address: "https://pup.example.net/s/QQQ", note: null, count: 3, of: 1200 };
    const opened = { ...DRAFT, published: true, saved: true, visibility: "unlisted", link };
    const ctx = await open(t, { hash: "#albums?album=1&edit", opened: () => opened });
    assert.match(ctx.editor.querySelector(".album-link-fewer").textContent,
      /^The link shows 3 of 1,200: only photos you added\./);
  });

  test("a published Unlisted album shows its link with Copy, gone once saved back to Family", async (t) => {
    const link = { id: 9, path: "/s/QQQ", address: "https://pup.example.net/s/QQQ", note: null, count: 5, of: 5 };
    let opened = { ...DRAFT, published: true, saved: true, visibility: "unlisted", link };
    const ctx = await open(t, { hash: "#albums?album=1&edit", opened: () => opened });
    assert.equal(ctx.editor.querySelector(".share-address").value, "https://pup.example.net/s/QQQ");
    assert.equal(ctx.editor.querySelector(".album-link-fewer"), null, "the link shows all of the album: nothing said");
    assert.ok(ctx.button("Copy"), "Copy beside it");
    const family = ctx.editor.querySelector('.album-seen input[value="family"]');
    family.checked = true;
    family.dispatchEvent(new ctx.window.Event("change"));
    await flush(ctx.window, 5);
    assert.equal(ctx.editor.querySelector(".share-address"), null, "Family: no link shown");
    opened = { ...opened, visibility: "family", link: null };
    await ctx.press(ctx.button("Save changes"));
    assert.equal(ctx.server.lastBody("/api/albums/edit").visibility, "family");
    assert.equal(ctx.editor.querySelector(".share-address"), null, "the server's answer read again: no link");
  });

  test("Publish as Unlisted stays in the editor showing the new link, keeping a title typed while it was sent", async (t) => {
    const link = { id: 9, path: "/s/QQQ", address: "https://pup.example.net/s/QQQ", note: null };
    let opened = DRAFT;
    const ctx = await open(t, { hash: "#albums?album=1&edit", opened: () => opened });
    const unlisted = ctx.editor.querySelector('.album-seen input[value="unlisted"]');
    unlisted.checked = true;
    unlisted.dispatchEvent(new ctx.window.Event("change"));
    await flush(ctx.window, 5);
    let release;
    ctx.server.on("/api/albums/publish", () => new Promise((resolve) => { release = resolve; }));
    await ctx.press(ctx.button("Publish"));
    const title = ctx.editor.querySelector("input.album-field");
    title.value = "Pier days";
    title.dispatchEvent(new ctx.window.Event("input"));
    opened = { ...DRAFT, published: true, saved: true, visibility: "unlisted", link };
    release({ id: 1, changed: 2, published: true });
    await flush(ctx.window, 20);
    assert.equal(ctx.window.location.hash, "#albums?album=1&edit", "still in the editor");
    assert.equal(ctx.editor.querySelector(".share-address").value, "https://pup.example.net/s/QQQ", "the new link shown");
    assert.equal(ctx.editor.querySelector("input.album-field").value, "Pier days", "what was typed meanwhile kept");
    ctx.server.on("/api/albums/edit", { id: 1, changed: 1, published: true });
    await ctx.press(ctx.button("Save changes"));
    assert.equal(ctx.server.lastBody("/api/albums/edit").title, "Pier days", "and still to send");
  });

  test("rapid clicks on Publish make one request at a time", async (t) => {
    const ctx = await open(t, { hash: "#albums?album=1&edit" });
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
    assert.equal(ctx.window.location.hash, "#albums?album=1");
  });

  test("a title typed while Save draft is out stays to send; Unpublish keeps the edits on screen to send", async (t) => {
    let release;
    const replies = [() => new Promise((resolve) => { release = () => resolve({ id: 1, changed: 1, published: true }); }),
      () => ({ id: 1, changed: 1, published: false })];
    const ctx = await open(t, { hash: "#albums?album=1&edit", opened: { ...DRAFT, published: true, saved: true }, edit: () => replies.shift()() });
    const title = ctx.editor.querySelector("input.album-field");
    const type = (words) => { title.value = words; title.dispatchEvent(new ctx.window.Event("input")); };
    type("Pier days");
    await ctx.press(ctx.button("Save changes"));
    type("Pier weeks");
    release();
    await flush(ctx.window, 10);
    assert.equal(ctx.editor.querySelector("input.album-field"), title, "the form was drawn again under the caret");
    ctx.server.on("/api/albums/unpublish", { id: 1, changed: 1, published: false });
    await ctx.press(ctx.button("Unpublish"));
    assert.deepEqual(ctx.server.lastBody("/api/albums/unpublish"), { id: 1 });
    await ctx.press(ctx.button("Save draft"));
    assert.equal(ctx.server.lastBody("/api/albums/edit").title, "Pier weeks", "the later title was dropped");
  });

  test("a moved cover changed and saved is no longer Picked again", async (t) => {
    const ctx = await open(t, { hash: "#albums?album=1&edit", opened: { ...DRAFT, saved: true, cover_moved: true } });
    assert.match(ctx.editor.textContent, /Picked again: the cover/);
    answerDialogs(ctx, () => "use");
    await ctx.press(ctx.button("Change"));
    await ctx.press(ctx.button("Save draft"));
    assert.ok("cover" in ctx.server.lastBody("/api/albums/edit"), "the cover chosen was sent");
    assert.doesNotMatch(ctx.editor.textContent, /Picked again/);
  });

  test("a viewer opening an editor's address sees the album as family do", async (t) => {
    const ctx = await open(t, { hash: "#albums?album=1&edit", opened: { ...DRAFT, mine: false, published: undefined, visibility: undefined } });
    assert.equal(ctx.window.location.hash, "#albums?album=1");
    await flush(ctx.window, 10);
    assert.equal(ctx.document.getElementById("album-view").hidden, false);
    assert.equal(ctx.document.querySelector("#album-view .album-owner"), null);
  });
});
